#!/usr/bin/env node
// Safety net for VOL_CONTROL_CLOSE_LONG / _SHORT Sim1 orders (server/services/volControlCloseOrders.js; docs/VOL_CONTROL_SIM1_DESIGN_20261208.md, register row 400).
// Writes NOTHING that persists: the INSERTs are dry-run against the real schema inside a transaction that is always rolled back (cv-076), the reader is a fake child
// process, and alarmFn is stubbed in considerEntries tests (alarms write to a live table).
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import {
  VOL_CONTROL_CLOSE_ORDERS, T1_LABEL, isSimProfile, considerEntries, setupTypeOf, etClock,
  shouldStartReader, buildInsert, decideEntry, startReader, getVolControlCloseOrdersStatus,
} from '../server/services/volControlCloseOrders.js';
import { guardShadowSql } from '../server/services/strategyOrderCore.js';
import { getClient } from '../server/db.js';
import { computeFireTags } from '../server/services/fireTags.js';
import { isOrderEligible } from '../server/services/sierraChart/orderEligibility.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import {
  isAmtTellSimExempt, isVolControlCloseType, isOpenHalfHourType,
  DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES, setupKind, resolveDirection,
} from '../server/config/setupTypes.js';
import { classifySimExitModel } from '../server/lib/simExitModel.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const long = { id: 1, root: 'NQ', trade_date: '2026-12-08', fired_at: '2026-12-08 15:50:00', expires_at: '2026-12-08 16:00:00', state: 'OK', action: 'LONG', dir: 1, adr20: 880, s: -0.09, q20: -0.025, q80: 0.024, late_sec: 2, age_sec: 5 };
const short = { ...long, action: 'SHORT', dir: -1, s: 0.05 };
const ok = { off: false, sim: true, armed: true, busy: false, lastClose: 27500, earlyClose: false, rosterLogOnly: false };

await t('type helpers: prefix, sim-only exemption, designed timeout, market entry + collar exempt, switch-exempt, NOT in step-down family, STOP_TARGET_EXPIRY', () => {
  assert.deepEqual([setupTypeOf(1), setupTypeOf(-1)], ['VOL_CONTROL_CLOSE_LONG', 'VOL_CONTROL_CLOSE_SHORT']);
  assert.ok(isVolControlCloseType('VOL_CONTROL_CLOSE_SHORT') && !isVolControlCloseType('STRONG_OPEN_LONG') && !isOpenHalfHourType('VOL_CONTROL_CLOSE_LONG'));
  assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.includes('VOL_CONTROL_CLOSE_'));
  assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => 'VOL_CONTROL_CLOSE_LONG'.startsWith(p)), 'must stay out of the nightly step-down family');
  assert.notEqual(setupKind('VOL_CONTROL_CLOSE_LONG'), 'MARKET_MECHANICS');
  process.env.DTC_AUTO_REARM_SAFE = 'false';
  assert.equal(isAmtTellSimExempt('VOL_CONTROL_CLOSE_LONG'), false, 'no exemption off a simulated profile');
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  assert.equal(isAmtTellSimExempt('VOL_CONTROL_CLOSE_LONG'), true);
  assert.equal(isSim1SwitchExempt('VOL_CONTROL_CLOSE_SHORT'), true);
  assert.equal(wantsMarketEntry({ setup_type: 'VOL_CONTROL_CLOSE_LONG' }), true);
  assert.equal(isCollarExempt('VOL_CONTROL_CLOSE_LONG'), true);
  assert.equal(isCollarExempt('VOL_CONTROL_CLOSE_SHORT'), true);
  assert.equal(classifySimExitModel({ setup_type: 'VOL_CONTROL_CLOSE_LONG', price_at_detection: 27500, entry_zone_low: 27500, entry_zone_high: 27500, t1_level: 28380 }), 'STOP_TARGET_EXPIRY');
  assert.equal(resolveDirection({ setup_type: 'VOL_CONTROL_CLOSE_SHORT', entry_zone_low: 100, entry_zone_high: 100, stop_level: 110, t1_level: 90 }), 'SHORT');
  assert.ok(T1_LABEL.length <= 100);
});

await t('shouldStartReader: once per weekday, inside 15:49:00-15:49:40 ET only', () => {
  const c = (sec, dow = 2) => ({ date: '2026-12-08', sec, dow }), base = { startedDate: null, hasEvent: false, enabled: true };
  assert.equal(shouldStartReader({ ...base, clock: c(15 * 3600 + 48 * 60 + 59) }), false);
  assert.equal(shouldStartReader({ ...base, clock: c(15 * 3600 + 49 * 60) }), true);
  assert.equal(shouldStartReader({ ...base, clock: c(15 * 3600 + 49 * 60 + 40) }), true);
  assert.equal(shouldStartReader({ ...base, clock: c(15 * 3600 + 49 * 60 + 41) }), false);
  assert.equal(shouldStartReader({ ...base, clock: c(15 * 3600 + 49 * 60 + 10, 0) }), false);
  assert.equal(shouldStartReader({ ...base, clock: c(15 * 3600 + 49 * 60 + 10), startedDate: '2026-12-08' }), false);
  assert.equal(shouldStartReader({ ...base, clock: c(15 * 3600 + 49 * 60 + 10), hasEvent: true }), false);
  assert.equal(shouldStartReader({ ...base, clock: c(15 * 3600 + 49 * 60 + 10), enabled: false }), false);
});

await t('buildInsert: stop = 0.15 x ADR20, far target = 1.0 x ADR20 from lastClose; ACTIVE/ACTIVE and SHADOW twin', () => {
  const b = buildInsert(long, 27500, {});
  assert.match(b.sql, /'ACTIVE','ACTIVE'/);
  assert.deepEqual([b.setupType, b.entry, b.stop, b.t1, b.params[2], b.params[3], b.params[7]],
    ['VOL_CONTROL_CLOSE_LONG', 27500, 27368, 28380, '2026-12-08 15:50:00', '2026-12-08 16:00:00', T1_LABEL]);
  const bs = buildInsert(short, 27500.13, {});
  assert.deepEqual([bs.setupType, bs.entry, bs.stop, bs.t1], ['VOL_CONTROL_CLOSE_SHORT', 27500.25, 27632.25, 26620.25]);
  assert.equal(buildInsert(long, null, {}), null);
  assert.equal(buildInsert({ ...long, adr20: null }, 27500, {}), null);
  assert.equal(buildInsert({ ...long, dir: 0 }, 27500, {}), null);
  const tw = guardShadowSql(b.sql, 'SKIPPED_BUSY');
  assert.ok(tw && /'ACTIVE','SHADOW'/.test(tw) && /'GUARD_SKIPPED_BUSY'/.test(tw) && !/'ACTIVE','ACTIVE'/.test(tw));
});

await t('decideEntry: every branch; every state fits link_status varchar(24)', () => {
  const st = (e, c) => { const d = decideEntry(e, c); assert.ok(!d.state || d.state.length <= 24, d.state); return `${d.action}:${d.state ?? ''}`; };
  assert.equal(st(long, ok), 'INSERT:');
  assert.equal(st(short, ok), 'INSERT:');
  assert.equal(st({ ...long, action: 'FLAT', dir: null }, ok), 'NONE:FLAT');
  assert.equal(st({ ...long, state: 'STALE', action: 'FLAT', dir: null }, ok), 'NONE:READER_STALE');
  assert.equal(st({ ...long, state: 'NO_SESSION', action: 'FLAT', dir: null }, ok), 'NONE:READER_NO_SESSION');
  assert.equal(st({ ...long, adr20: 0 }, ok), 'NONE:SKIPPED_GEOMETRY');
  assert.equal(st(long, { ...ok, off: true }), 'SKIP:SKIPPED_DISABLED');
  assert.equal(st(long, { ...ok, sim: false }), 'SKIP:SKIPPED_NOT_SIM');
  assert.equal(st(long, { ...ok, sim: undefined }), 'SKIP:SKIPPED_NOT_SIM');
  assert.equal(st({ ...long, age_sec: 31 }, ok), 'SKIP:SKIPPED_LATE');
  assert.equal(st({ ...long, late_sec: 31 }, ok), 'SKIP:SKIPPED_LATE');
  assert.equal(st({ ...long, late_sec: null }, ok), 'SKIP:SKIPPED_LATE');
  assert.equal(st(long, { ...ok, earlyClose: true }), 'SKIP:SKIPPED_EARLY_CLOSE');
  assert.equal(st(long, { ...ok, armed: false }), 'SKIP:SKIPPED_DISARMED');
  assert.equal(st(long, { ...ok, lastClose: null }), 'SKIP:SKIPPED_PRICE_CHECK');
  assert.equal(st(long, { ...ok, busy: true }), 'SKIP:SKIPPED_BUSY');
  assert.equal(st(long, { ...ok, rosterLogOnly: true }), 'SKIP:GUARD_SIM1_ROSTER');
  assert.equal(VOL_CONTROL_CLOSE_ORDERS.maxAgeSec, 30);
  assert.equal(VOL_CONTROL_CLOSE_ORDERS.lastCloseMaxAgeMin, 2);
});

await t('isOrderEligible: refused outright off a simulated profile; allowed on a simulated profile (only kill switch may refuse)', async () => {
  for (const v of ['false', undefined]) {
    if (v === undefined) delete process.env.DTC_AUTO_REARM_SAFE; else process.env.DTC_AUTO_REARM_SAFE = v;
    assert.equal(isSimProfile(), false);
    for (const st of ['VOL_CONTROL_CLOSE_LONG', 'VOL_CONTROL_CLOSE_SHORT']) {
      const r = await isOrderEligible(st, null);
      assert.equal(r.eligible, false);
      assert.match(r.reason, /Sim1-only forward test/);
    }
  }
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  assert.equal(isSimProfile(), true);
  for (const st of ['VOL_CONTROL_CLOSE_LONG', 'VOL_CONTROL_CLOSE_SHORT']) {
    const r = await isOrderEligible(st, null);
    assert.ok(r.eligible === true || r.reason === 'kill switch not armed', `${st}: ${r.reason}`);
  }
});

await t('startReader: starts vol_control_live.py in fire mode, records exit, never blocks', async () => {
  const child = new EventEmitter(); child.stdout = new EventEmitter(); child.stderr = new EventEmitter(); child.pid = 4343; child.kill = () => {};
  let seen = null;
  const got = startReader({ date: '2026-12-08', sec: 15 * 3600 + 49 * 60 + 5, dow: 2 }, { spawnFn: (bin, args, opts) => { seen = { bin, args, opts }; return child; } });
  assert.equal(got, child);
  assert.ok(seen.bin.endsWith('scratch/.venv/bin/python') && seen.args.includes('fire') && seen.args.includes('--root') && seen.args.includes('NQ') && seen.args[0] === '-I' && seen.args.some((a) => a.endsWith('scripts/edge_plan/vol_control_live.py')));
  assert.equal(getVolControlCloseOrdersStatus().reader.running, true);
  child.stdout.emit('data', Buffer.from('{"state": "OK", "action": "FLAT"}\n')); child.emit('exit', 0, null);
  const rd = getVolControlCloseOrdersStatus().reader;
  assert.deepEqual([rd.running, rd.lastExit, rd.startedDate], [false, 'code 0', '2026-12-08']);
  assert.match(rd.lastLine, /FLAT/);
});

await t('the WHOLE entry loop on the real schema (rolled back): LONG, SHORT, FLAT, STALE (+ alarm), late, not-sim, disarmed, busy, price check, early close, duplicate re-link', async () => {
  const c = await getClient();
  try {
    await c.query('BEGIN');
    const q = c.query.bind(c);
    let sweeps = 0, timeline = 0;
    const alarms = [];
    const deps = (over = {}) => ({
      q,
      lastCloseFn: async () => 27500,
      busyFn: async () => false,
      earlyCloseFn: () => false,
      armedFn: () => true,
      simFn: () => true,
      offFn: () => false,
      rosterFn: () => false,
      fireTagsFn: async () => ({}),
      sweepFn: () => { sweeps++; },
      timelineFn: async () => { timeline++; },
      alarmFn: async (kind, detail, pause) => { alarms.push({ kind, detail, pause }); },
      ...over,
    });
    const ev = (over = {}) => q(`INSERT INTO vol_control_events (root, trade_date, fired_at, expires_at, state, action, dir, adr20, s, q20, q80, es_last_date, why, detected_at)
        VALUES ('NQ', ${over.day ?? 'CURRENT_DATE'}, NOW()::timestamp - make_interval(secs => $1), NOW()::timestamp + interval '10 minutes', $2, $3, $4, $5, $6, -0.025, 0.024, CURRENT_DATE - 1, $7, NOW()::timestamp - make_interval(secs => $1) + interval '2 seconds') RETURNING id`,
      [over.age ?? 5, over.state ?? 'OK', over.action ?? 'LONG',
        (over.action === 'FLAT' || over.state === 'STALE') ? null : (over.dir ?? 1),
        over.adr20 === null ? null : (over.adr20 ?? 880),
        over.s ?? -0.09, over.why ?? null]);
    const evRow = async (id) => (await q('SELECT link_status, setup_id FROM vol_control_events WHERE id = $1', [id])).rows[0];
    const setup = async (id) => (await q('SELECT setup_type, status, origin_status, suppression_reason, stop_level::float AS s, t1_level::float AS t, entry_zone_low::float AS e FROM active_setups WHERE id = $1', [id])).rows[0];
    const mine = async () => Number((await q(`SELECT count(*) AS n FROM active_setups WHERE setup_type LIKE 'VOL\\_CONTROL\\_CLOSE\\_%' AND trade_date >= CURRENT_DATE - 5`)).rows[0].n);
    const wipe = async () => {
      await q(`DELETE FROM active_setups WHERE setup_type LIKE 'VOL\\_CONTROL\\_CLOSE\\_%' AND trade_date >= CURRENT_DATE - 5`);
      await q(`DELETE FROM vol_control_events WHERE root = 'NQ' AND trade_date >= CURRENT_DATE - 5`);
    };
    await wipe();
    assert.equal(await mine(), 0, 'no real row of this type may exist');

    // 1. LONG: ordered once, 0.15 ADR20 stop (132 pts), 1.0 ADR20 far target (880 pts), idempotent on second pass
    let id = (await ev()).rows[0].id;
    await considerEntries(deps());
    let r = await evRow(id);
    assert.equal(r.link_status, 'LINKED');
    assert.deepEqual(await setup(r.setup_id), { setup_type: 'VOL_CONTROL_CLOSE_LONG', status: 'ACTIVE', origin_status: 'ACTIVE', suppression_reason: null, s: 27368, t: 28380, e: 27500 });
    assert.deepEqual([sweeps, timeline, await mine()], [1, 1, 1]);
    await considerEntries(deps());
    assert.deepEqual([sweeps, await mine()], [1, 1], 'second pass does nothing');

    // 2. duplicate re-link: crash between insert and link re-links without duplicating
    await q('UPDATE vol_control_events SET link_status = NULL, setup_id = NULL WHERE id = $1', [id]);
    await considerEntries(deps());
    assert.deepEqual([(await evRow(id)).link_status, (await evRow(id)).setup_id, await mine(), sweeps], ['LINKED', r.setup_id, 1, 1]);

    // 3. SHORT: ordered once with stop above and far target below
    await wipe();
    id = (await ev({ action: 'SHORT', dir: -1, s: 0.05 })).rows[0].id;
    await considerEntries(deps());
    r = await evRow(id);
    assert.equal(r.link_status, 'LINKED');
    assert.deepEqual(await setup(r.setup_id), { setup_type: 'VOL_CONTROL_CLOSE_SHORT', status: 'ACTIVE', origin_status: 'ACTIVE', suppression_reason: null, s: 27632, t: 26620, e: 27500 });
    assert.equal(sweeps, 2);

    // 4. duplicate event refused by UNIQUE (root, trade_date) (inside savepoint so transaction stays healthy)
    await q('SAVEPOINT sp_dup');
    await assert.rejects(ev({ action: 'FLAT' }), /duplicate key/);
    await q('ROLLBACK TO SAVEPOINT sp_dup');

    // 5. FLAT, STALE (+ alarm), late, not-sim, disarmed, busy, price check, early close, old event
    for (const [over, d, want, twin, expectAlarm] of [
      [{ action: 'FLAT', s: 0.01 }, {}, 'FLAT', false, false],
      [{ state: 'STALE', action: 'FLAT', why: 'ES behind' }, {}, 'READER_STALE', false, true],
      [{ age: 40 }, {}, 'SKIPPED_LATE', true, false],
      [{}, { simFn: () => false }, 'SKIPPED_NOT_SIM', true, false],
      [{}, { armedFn: () => false }, 'SKIPPED_DISARMED', true, false],
      [{ dir: -1, action: 'SHORT' }, { busyFn: async () => true }, 'SKIPPED_BUSY', true, false],
      [{}, { lastCloseFn: async () => null }, 'SKIPPED_PRICE_CHECK', false, false],
      [{}, { earlyCloseFn: () => true }, 'SKIPPED_EARLY_CLOSE', true, false],
      [{ day: 'CURRENT_DATE - 3' }, {}, 'SKIPPED_LATE', false, false],
    ]) {
      await wipe();
      const beforeSweeps = sweeps, beforeAlarms = alarms.length;
      id = (await ev(over)).rows[0].id;
      await considerEntries(deps(d));
      r = await evRow(id);
      assert.equal(r.link_status, want, JSON.stringify(over));
      assert.equal(sweeps, beforeSweeps, `${want}: no sweep may be requested`);
      if (expectAlarm) {
        assert.equal(alarms.length, beforeAlarms + 1);
        assert.equal(alarms[alarms.length - 1].kind, 'VCR_STALE');
        assert.equal(alarms[alarms.length - 1].pause, false);
      }
      if (twin) {
        const sr = await setup(r.setup_id);
        assert.deepEqual([sr.status, sr.origin_status, sr.suppression_reason], ['ACTIVE', 'SHADOW', `GUARD_${want}`]);
      } else {
        assert.deepEqual([r.setup_id, await mine()], [null, 0], `${want}: no setup row`);
      }
    }
  } finally {
    await c.query('ROLLBACK');
    c.release();
  }
});

console.log(`test_vol_control_close_orders: ${n} passed`);
process.exit(0);
