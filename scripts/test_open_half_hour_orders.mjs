#!/usr/bin/env node
// Safety net for STRONG_OPEN_LONG / _SHORT Sim1 orders (server/services/openHalfHourOrders.js; docs/OPENING_HALF_HOUR_SIM1_DESIGN_20261205.md, register row 304).
// Writes NOTHING that persists: the INSERTs are dry-run against the real schema inside a transaction that is always rolled back (cv-076), the reader is a fake child
// process, and no alarm path is exercised (alarms write to a live table).
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { STRONG_OPEN_ORDERS, T1_LABEL, isSimProfile, considerEntries, setupTypeOf, etClock, shouldStartReader, buildInsert, priceMismatch, decideEntry, startReader, getOpenHalfHourOrdersStatus } from '../server/services/openHalfHourOrders.js';
import { guardShadowSql } from '../server/services/strategyOrderCore.js';
import { getClient } from '../server/db.js';
import { computeFireTags } from '../server/services/fireTags.js';
import { isOrderEligible } from '../server/services/sierraChart/orderEligibility.js';
import { wantsMarketEntry } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isAmtTellSimExempt, isOpenHalfHourType, isOdteOrbType, DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES, setupKind, resolveDirection } from '../server/config/setupTypes.js';
import { classifySimExitModel } from '../server/lib/simExitModel.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const long = { id: 1, root: 'NQ', trade_date: '2026-12-03', fired_at: '2026-12-03 09:59:00', expires_at: '2026-12-03 11:59:00', state: 'OK', action: 'LONG', dir: 1, px_ref: 27502.25, stop_px: 27256.5, target_px: 27748, late_sec: 5, age_sec: 7 };
const short = { ...long, action: 'SHORT', dir: -1, stop_px: 27748, target_px: 27256.5 };
const ok = { off: false, sim: true, armed: true, busy: false, lastClose: 27510, earlyClose: false };

await t('type helpers: prefix, sim-only exemption, designed timeout, market entry, switch-exempt, NOT in the step-down family, STOP_TARGET_EXPIRY in fire_sim', () => {
  assert.deepEqual([setupTypeOf(1), setupTypeOf(-1)], ['STRONG_OPEN_LONG', 'STRONG_OPEN_SHORT']);
  assert.ok(isOpenHalfHourType('STRONG_OPEN_SHORT') && !isOpenHalfHourType('OPEN_DRIVE_LONG') && !isOdteOrbType('STRONG_OPEN_LONG'));
  assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.includes('STRONG_OPEN_'));
  assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => 'STRONG_OPEN_LONG'.startsWith(p)), 'must stay out of the nightly step-down family');
  assert.notEqual(setupKind('STRONG_OPEN_LONG'), 'MARKET_MECHANICS');
  process.env.DTC_AUTO_REARM_SAFE = 'false';
  assert.equal(isAmtTellSimExempt('STRONG_OPEN_LONG'), false, 'no exemption off a simulated profile');
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  assert.equal(isAmtTellSimExempt('STRONG_OPEN_LONG'), true);
  assert.equal(isSim1SwitchExempt('STRONG_OPEN_SHORT'), true);
  assert.equal(wantsMarketEntry({ setup_type: 'STRONG_OPEN_LONG' }), true);
  assert.equal(classifySimExitModel({ setup_type: 'STRONG_OPEN_LONG', price_at_detection: 27502.25, entry_zone_low: 27502.25, entry_zone_high: 27502.25, t1_level: 27748 }), 'STOP_TARGET_EXPIRY');
  assert.equal(resolveDirection({ setup_type: 'STRONG_OPEN_SHORT', entry_zone_low: 100, entry_zone_high: 100, stop_level: 110, t1_level: 90 }), 'SHORT');
  assert.ok(T1_LABEL.length <= 100);
});
await t('etClock: New York wall clock in winter and summer time; shouldStartReader: once, weekdays, inside 09:58:30-09:59:40 only', () => {
  assert.deepEqual(etClock(new Date('2026-12-07T14:58:30Z')), { date: '2026-12-07', sec: 35910, dow: 1 });
  assert.deepEqual(etClock(new Date('2026-07-06T13:58:30Z')), { date: '2026-07-06', sec: 35910, dow: 1 });
  assert.equal(etClock(new Date('2026-12-06T04:30:00Z')).dow, 6);                              // Saturday 23:30 New York
  const c = (sec, dow = 1) => ({ date: '2026-12-07', sec, dow }), base = { startedDate: null, hasEvent: false, enabled: true };
  assert.equal(shouldStartReader({ ...base, clock: c(35909) }), false);
  assert.equal(shouldStartReader({ ...base, clock: c(35910) }), true);
  assert.equal(shouldStartReader({ ...base, clock: c(35980) }), true);
  assert.equal(shouldStartReader({ ...base, clock: c(35981) }), false);
  assert.equal(shouldStartReader({ ...base, clock: c(35950, 6) }), false);
  assert.equal(shouldStartReader({ ...base, clock: c(35950), startedDate: '2026-12-07' }), false);
  assert.equal(shouldStartReader({ ...base, clock: c(35950), startedDate: '2026-12-04' }), true);
  assert.equal(shouldStartReader({ ...base, clock: c(35950), hasEvent: true }), false);
  assert.equal(shouldStartReader({ ...base, clock: c(35950), enabled: false }), false);
});
await t('buildInsert: ACTIVE / ACTIVE, no suppression, stop and target on the right sides; wrong geometry refused; the SHADOW twin exists', () => {
  const b = buildInsert(long, {});
  assert.match(b.sql, /'ACTIVE','ACTIVE'/);
  assert.deepEqual([b.setupType, b.entry, b.stop, b.t1, b.params[2], b.params[3], b.params[7]], ['STRONG_OPEN_LONG', 27502.25, 27256.5, 27748, '2026-12-03 09:59:00', '2026-12-03 11:59:00', T1_LABEL]);
  assert.equal(buildInsert(short, {}).setupType, 'STRONG_OPEN_SHORT');
  assert.equal(buildInsert({ ...long, stop_px: 27600 }, {}), null);
  assert.equal(buildInsert({ ...short, target_px: 27800 }, {}), null);
  assert.equal(buildInsert({ ...long, px_ref: null }, {}), null);
  assert.equal(buildInsert({ ...long, dir: 0 }, {}), null);
  const tw = guardShadowSql(b.sql, 'SKIPPED_BUSY');
  assert.ok(tw && /'ACTIVE','SHADOW'/.test(tw) && /'GUARD_SKIPPED_BUSY'/.test(tw) && !/'ACTIVE','ACTIVE'/.test(tw));
});
await t('priceMismatch: half the stop distance; an unknown price is a mismatch', () => {
  assert.equal(priceMismatch(long, 27502.25 + 122), false);        // stop distance 245.75: 122.875 allowed
  assert.equal(priceMismatch(long, 27502.25 - 123), true);
  assert.equal(priceMismatch(long, null), true);
  assert.equal(priceMismatch(long, 27770), true);                  // a wrong contract is hundreds of points off
});
await t('decideEntry: every branch; every state fits link_status varchar(24)', () => {
  const st = (e, c) => { const d = decideEntry(e, c); assert.ok(!d.state || d.state.length <= 24, d.state); return `${d.action}:${d.state ?? ''}`; };
  assert.equal(st(long, ok), 'INSERT:');
  assert.equal(st(short, ok), 'INSERT:');
  assert.equal(st({ ...long, action: 'NO TRADE', dir: null, stop_px: null, target_px: null }, ok), 'NONE:NO_TRADE');
  assert.equal(st({ ...long, state: 'THIN_OPEN', action: 'NO TRADE' }, ok), 'NONE:READER_THIN_OPEN');
  assert.equal(st({ ...long, state: 'NO_SESSION_TODAY', action: 'NO TRADE' }, ok), 'NONE:READER_NO_SESSION_TODAY');
  assert.equal(st({ ...long, stop_px: 27600 }, ok), 'NONE:SKIPPED_GEOMETRY');
  assert.equal(st(long, { ...ok, off: true }), 'SKIP:SKIPPED_DISABLED');
  assert.equal(st(long, { ...ok, sim: false }), 'SKIP:SKIPPED_NOT_SIM');
  assert.equal(st(long, { ...ok, sim: undefined }), 'SKIP:SKIPPED_NOT_SIM');
  assert.equal(st({ ...long, age_sec: 46 }, ok), 'SKIP:SKIPPED_LATE');
  assert.equal(st({ ...long, late_sec: 50, age_sec: 51 }, ok), 'SKIP:SKIPPED_LATE');
  assert.equal(st({ ...long, late_sec: null }, ok), 'SKIP:SKIPPED_LATE');
  assert.equal(st(long, { ...ok, earlyClose: true }), 'SKIP:SKIPPED_EARLY_CLOSE');
  assert.equal(st(long, { ...ok, armed: false }), 'SKIP:SKIPPED_DISARMED');
  assert.equal(st(long, { ...ok, lastClose: null }), 'SKIP:SKIPPED_PRICE_CHECK');
  assert.equal(st(long, { ...ok, lastClose: 27100 }), 'SKIP:SKIPPED_PRICE_CHECK');
  assert.equal(st(long, { ...ok, busy: true }), 'SKIP:SKIPPED_BUSY');
  assert.equal(STRONG_OPEN_ORDERS.maxAgeSec, 45);
});
await t('isOrderEligible: refused outright off a simulated profile; on one, never refused by the roster, SETUP_STATUS, the Sim1 switch or the step-down (only the kill switch may refuse)', async () => {
  for (const v of ['false', undefined]) {
    if (v === undefined) delete process.env.DTC_AUTO_REARM_SAFE; else process.env.DTC_AUTO_REARM_SAFE = v;
    assert.equal(isSimProfile(), false);
    for (const st of ['STRONG_OPEN_LONG', 'STRONG_OPEN_SHORT']) { const r = await isOrderEligible(st, null); assert.equal(r.eligible, false); assert.match(r.reason, /Sim1-only forward test/); }
  }
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  assert.equal(isSimProfile(), true);
  for (const st of ['STRONG_OPEN_LONG', 'STRONG_OPEN_SHORT']) {
    const r = await isOrderEligible(st, null);
    assert.ok(r.eligible === true || r.reason === 'kill switch not armed', `${st}: ${r.reason}`);
  }
});
await t('startReader: starts the reader with the frozen script in fire mode, records its exit, never blocks', async () => {
  const child = new EventEmitter(); child.stdout = new EventEmitter(); child.stderr = new EventEmitter(); child.pid = 4242; child.kill = () => {};
  let seen = null;
  const got = startReader({ date: '2026-12-07', sec: 35910, dow: 1 }, { spawnFn: (bin, args, opts) => { seen = { bin, args, opts }; return child; } });
  assert.equal(got, child);
  assert.ok(seen.bin.endsWith('scratch/.venv/bin/python') && seen.args.includes('fire') && seen.args.includes('--root') && seen.args.includes('NQ') && seen.args[0] === '-I' && seen.args.some((a) => a.endsWith('scripts/edge_plan/opening_half_hour_live.py')));
  assert.equal(getOpenHalfHourOrdersStatus().reader.running, true);
  child.stdout.emit('data', Buffer.from('{"state": "OK", "action": "NO TRADE"}\n')); child.emit('exit', 0, null);
  const rd = getOpenHalfHourOrdersStatus().reader;
  assert.deepEqual([rd.running, rd.lastExit, rd.startedDate], [false, 'code 0', '2026-12-07']);
  assert.match(rd.lastLine, /NO TRADE/);
});
await t('INSERT dry-run against the real schema (rolled back): the ACTIVE row, a duplicate refused, the SHADOW twin, an event row and the entry query', async () => {
  const c = await getClient();
  try {
    await c.query('BEGIN');
    const d = '2026-12-06', e = { ...long, trade_date: d, fired_at: `${d} 09:59:00`, expires_at: `${d} 11:59:00` };          // a Sunday: no real row can exist
    const tags = await computeFireTags(d, 'RTH', 599);
    const b = buildInsert(e, tags);
    const r = await c.query(b.sql, b.params);
    assert.equal(r.rows.length, 1);
    const row = (await c.query('SELECT setup_type, status, origin_status, suppression_reason, stop_level::float AS s, t1_level::float AS t, entry_zone_low::float AS e, fired_at::text AS f, expires_at::text AS x, t1_label FROM active_setups WHERE id = $1', [r.rows[0].id])).rows[0];
    assert.deepEqual([row.setup_type, row.status, row.origin_status, row.suppression_reason, row.s, row.t, row.e, row.f, row.x, row.t1_label],
      ['STRONG_OPEN_LONG', 'ACTIVE', 'ACTIVE', null, 27256.5, 27748, 27502.25, `${d} 09:59:00`, `${d} 11:59:00`, T1_LABEL]);
    assert.equal((await c.query(b.sql, b.params)).rows.length, 0, 'a second row for the same session and type must be refused');
    const s2 = buildInsert({ ...short, trade_date: d, fired_at: `${d} 09:59:00`, expires_at: `${d} 11:59:00` }, tags);
    const tw = await c.query(guardShadowSql(s2.sql, 'SKIPPED_BUSY'), s2.params);
    const twRow = (await c.query('SELECT status, origin_status, suppression_reason FROM active_setups WHERE id = $1', [tw.rows[0].id])).rows[0];
    assert.deepEqual([twRow.status, twRow.origin_status, twRow.suppression_reason], ['ACTIVE', 'SHADOW', 'GUARD_SKIPPED_BUSY']);
    await c.query(`INSERT INTO open_half_hour_events (root, trade_date, fired_at, expires_at, state, action, dir, px_ref, stop_px, target_px, detected_at) VALUES ('NQ', $1, $2, $3, 'OK', 'LONG', 1, 27502.25, 27256.5, 27748, $2::timestamp + interval '5 seconds')`, [d, e.fired_at, e.expires_at]);
    const q = (await c.query(`SELECT id, state, action, dir, px_ref::float AS px_ref, stop_px::float AS stop_px, target_px::float AS target_px, fired_at::text AS fired_at, expires_at::text AS expires_at, trade_date::text AS trade_date,
        (EXTRACT(EPOCH FROM (detected_at - fired_at)))::float AS late_sec, (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec FROM open_half_hour_events WHERE root = 'NQ' AND trade_date = $1 AND setup_id IS NULL AND link_status IS NULL`, [d])).rows;
    assert.equal(q.length, 1);
    assert.equal(q[0].late_sec, 5);
    assert.equal(decideEntry({ ...q[0], age_sec: 7 }, ok).action, 'INSERT');
    await assert.rejects(c.query(`INSERT INTO open_half_hour_events (root, trade_date, fired_at, expires_at, state, action) VALUES ('NQ', $1, $2, $3, 'OK', 'NO TRADE')`, [d, e.fired_at, e.expires_at]), /duplicate key/);
  } finally {
    await c.query('ROLLBACK');
    c.release();
  }
});
await t('the WHOLE entry loop on the real schema (rolled back): a fresh event -> ONE ACTIVE row, linked, one sweep requested; idempotent; NO TRADE, late, busy, disarmed, off-sim and old events never order', async () => {
  const c = await getClient();
  try {
    await c.query('BEGIN');
    const q = c.query.bind(c); let sweeps = 0, timeline = 0;
    const deps = (over = {}) => ({ q, lastCloseFn: async () => 27510, busyFn: async () => false, earlyCloseFn: () => false, armedFn: () => true, simFn: () => true, offFn: () => false,
      fireTagsFn: async () => ({}), sweepFn: () => { sweeps++; }, timelineFn: async () => { timeline++; }, ...over });
    const ev = (over = {}) => q(`INSERT INTO open_half_hour_events (root, trade_date, fired_at, expires_at, state, action, dir, px_ref, stop_px, target_px, detected_at)
        VALUES ('NQ', ${over.day ?? 'CURRENT_DATE'}, NOW()::timestamp - make_interval(secs => $1), NOW()::timestamp + interval '2 hours', $2, $3, $4, 27502.25, $5, $6, NOW()::timestamp - make_interval(secs => $1) + interval '4 seconds') RETURNING id`,
      [over.age ?? 6, over.state ?? 'OK', over.action ?? 'LONG', over.action === 'NO TRADE' ? null : (over.dir ?? 1), over.action === 'NO TRADE' ? null : (over.dir === -1 ? 27748 : 27256.5), over.action === 'NO TRADE' ? null : (over.dir === -1 ? 27256.5 : 27748)]);
    const evRow = async (id) => (await q('SELECT link_status, setup_id FROM open_half_hour_events WHERE id = $1', [id])).rows[0];
    const setup = async (id) => (await q('SELECT setup_type, status, origin_status, suppression_reason FROM active_setups WHERE id = $1', [id])).rows[0];
    const mine = async () => Number((await q(`SELECT count(*) AS n FROM active_setups WHERE setup_type LIKE 'STRONG\\_OPEN\\_%' AND trade_date >= CURRENT_DATE - 5`)).rows[0].n);
    const wipe = async () => { await q(`DELETE FROM active_setups WHERE setup_type LIKE 'STRONG\\_OPEN\\_%' AND trade_date >= CURRENT_DATE - 5`); await q(`DELETE FROM open_half_hour_events WHERE root = 'NQ' AND trade_date >= CURRENT_DATE - 5`); };
    assert.equal(await mine(), 0, 'no real row of this type may exist yet');
    await q(`DELETE FROM open_half_hour_events WHERE root = 'NQ' AND trade_date >= CURRENT_DATE - 5`);   // 2026-12-08: after 10:00 ET the day's REAL event row made the first insert below fail on (root, trade_date); the same rolled-back delete wipe() does in step 3
    // 1. a fresh LONG event is ordered once
    let id = (await ev()).rows[0].id; await considerEntries(deps());
    let r = await evRow(id); assert.equal(r.link_status, 'LINKED');
    assert.deepEqual(await setup(r.setup_id), { setup_type: 'STRONG_OPEN_LONG', status: 'ACTIVE', origin_status: 'ACTIVE', suppression_reason: null });
    assert.deepEqual([sweeps, timeline, await mine()], [1, 1, 1]);
    await considerEntries(deps()); assert.deepEqual([sweeps, await mine()], [1, 1], 'a second pass does nothing');
    // 2. a crash between the insert and the link: the event is re-linked to the existing row, never duplicated
    await q('UPDATE open_half_hour_events SET link_status = NULL, setup_id = NULL WHERE id = $1', [id]); await considerEntries(deps());
    assert.deepEqual([(await evRow(id)).link_status, (await evRow(id)).setup_id, await mine(), sweeps], ['LINKED', r.setup_id, 1, 1]);
    // 3. every non-order path: [event, deps, expected link_status, SHADOW twin expected]
    for (const [over, d, want, twin] of [
      [{ action: 'NO TRADE' }, {}, 'NO_TRADE', false], [{ state: 'THIN_OPEN', action: 'NO TRADE' }, {}, 'READER_THIN_OPEN', false],
      [{ age: 60 }, {}, 'SKIPPED_LATE', true], [{ dir: -1, action: 'SHORT' }, { busyFn: async () => true }, 'SKIPPED_BUSY', true], [{}, { armedFn: () => false }, 'SKIPPED_DISARMED', true],
      [{}, { simFn: () => false }, 'SKIPPED_NOT_SIM', true], [{}, { offFn: () => true }, 'SKIPPED_DISABLED', true], [{}, { lastCloseFn: async () => null }, 'SKIPPED_PRICE_CHECK', true],
      [{}, { earlyCloseFn: () => true }, 'SKIPPED_EARLY_CLOSE', true], [{ day: 'CURRENT_DATE - 3' }, {}, 'SKIPPED_LATE', false]]) {
      await wipe(); const before = sweeps;
      id = (await ev(over)).rows[0].id; await considerEntries(deps(d)); r = await evRow(id);
      assert.equal(r.link_status, want, JSON.stringify(over));
      assert.equal(sweeps, before, `${want}: no sweep may be requested`);
      if (twin) assert.deepEqual([(await setup(r.setup_id)).status, (await setup(r.setup_id)).origin_status, (await setup(r.setup_id)).suppression_reason], ['ACTIVE', 'SHADOW', `GUARD_${want}`]);
      else assert.deepEqual([r.setup_id, await mine()], [null, 0], `${want}: no row at all`);
    }
  } finally {
    await c.query('ROLLBACK');
    c.release();
  }
});
console.log(`test_open_half_hour_orders: ${n} passed`);
process.exit(0);
