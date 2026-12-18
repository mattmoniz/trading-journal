#!/usr/bin/env node
// Tests for edge machine layer B (scripts/edge_machine/plumbingWatch.mjs). Pure functions only, plus one optional replay against the DB (--db):
// the 2026-12-10 / 12-11 roll-week mismatch (orders on H27, signals priced on Z26) must be caught as basis FAULTs.
import assert from 'assert';
import { classifyReason, medMad, fillGapPts, gapOutlier, contractCode, basisMatch, geometryBroken, summariseSeat, seatNotes, applyAcks } from './edge_machine/plumbingWatch.mjs';

let n = 0; const t = (name, fn) => { fn(); n += 1; console.log('PASS', name); };

t('reason kinds', () => {
  assert.deepStrictEqual(classifyReason(null), { kind: 'ORDERED', code: null });
  assert.strictEqual(classifyReason('GUARD_SKIPPED_BUSY').kind, 'DESIGN');
  assert.strictEqual(classifyReason('GUARD_SHADOW_ONLY').kind, 'DESIGN');
  assert.strictEqual(classifyReason('GUARD_SIM1_DEMOTED').kind, 'DESIGN');
  assert.strictEqual(classifyReason('GUARD_SKIPPED_STOP_CAP').kind, 'CAP');
  assert.strictEqual(classifyReason('GUARD_SKIPPED_NO_NEXT_BAR').kind, 'PLUMBING');
  assert.strictEqual(classifyReason('GUARD_SKIPPED_LEVEL_UNKNOWN').kind, 'PLUMBING');
  assert.strictEqual(classifyReason('GUARD_SKIPPED_SOMETHING_NEW').kind, 'UNKNOWN');
});
t('median / MAD', () => { const s = medMad([1, 2, 3, 4, 100]); assert.strictEqual(s.median, 3); assert.ok(Math.abs(s.mad - 1.4826) < 1e-9); assert.strictEqual(medMad([]), null); });
t('fill gap sign: + = worse for the side', () => {
  assert.strictEqual(fillGapPts('LONG', 100, 101), 1); assert.strictEqual(fillGapPts('SHORT', 100, 99), 1); assert.strictEqual(fillGapPts('SHORT', 100, 101), -1);
  assert.strictEqual(fillGapPts('LONG', null, 101), null); assert.strictEqual(fillGapPts('LONG', 100, null), null);   // Number(null) is 0: never a perfect fill
});
t('gap outlier needs its own history', () => {
  assert.strictEqual(gapOutlier([1, 1, 1], 50).judged, false);
  const o = gapOutlier([0, 0.25, 0.5, 0, 0.25, 0.5, 0, 0.25], 10); assert.ok(o.judged && o.out);
  assert.strictEqual(gapOutlier([0, 0.25, 0.5, 0, 0.25, 0.5, 0, 0.25], 0.5).out, false);
});
t('contract codes', () => {
  assert.strictEqual(contractCode('MNQH27.CME'), 'H27'); assert.strictEqual(contractCode('NQZ26'), 'Z26'); assert.strictEqual(contractCode('MESH27.CME'), 'H27');
  assert.strictEqual(contractCode(null), null); assert.strictEqual(basisMatch('MNQH27.CME', 'NQZ26'), false); assert.strictEqual(basisMatch('MNQH27.CME', 'NQH27'), true);
  assert.strictEqual(basisMatch('MESH27.CME', null), null);
});
t('geometry: a fill past the own stop distance is a basis fault', () => {
  assert.strictEqual(geometryBroken(36, 7014, 7037.75), true); assert.strictEqual(geometryBroken(10.75, 26320.75, 26540.25), false);
  assert.strictEqual(geometryBroken(5, 100, null), false); assert.strictEqual(geometryBroken(5, 100, 100), false);
});
t('seat summary: kinds, unfilled market entry, basis fault', () => {
  const rows = [
    { day: 'd1', reason: null, side: 'LONG', trigger: 100, stop: 90, entry_status: 'FILLED', order_type: 'MARKET', fill_px: 100.5, lag_sec: 8, order_symbol: 'MNQH27.CME', bar_contract: 'NQH27' },
    { day: 'd2', reason: null, side: 'LONG', trigger: 100, stop: 90, entry_status: 'CANCELED', order_type: 'MARKET', fill_px: null, lag_sec: 9, order_symbol: 'MNQH27.CME', bar_contract: 'NQH27' },
    { day: 'd3', reason: null, side: 'LONG', trigger: 100, stop: 90, entry_status: 'FILLED', order_type: 'MARKET', fill_px: 380, lag_sec: 9, order_symbol: 'MNQH27.CME', bar_contract: 'NQZ26' },
    { day: 'd4', reason: 'GUARD_SKIPPED_BUSY' }, { day: 'd5', reason: 'GUARD_SKIPPED_STOP_CAP' }, { day: 'd6', reason: 'GUARD_SKIPPED_LATE' }, { day: 'd7', reason: 'GUARD_WHAT' }];
  const s = summariseSeat('X_LONG', rows);
  assert.deepStrictEqual(s.by, { ORDERED: 3, DESIGN: 1, CAP: 1, PLUMBING: 1, UNKNOWN: 1 });
  assert.strictEqual(s.orders, 3); assert.strictEqual(s.filled, 2); assert.strictEqual(s.mktUnfilled, 1); assert.strictEqual(s.basisBad, 1);
  assert.strictEqual(s.issues.filter((i) => i.level === 'FAULT').length, 4);   // unfilled market, basis, plumbing skip, unknown reason
  assert.strictEqual(s.gapMedianPts, 0.5);                                       // the mismatched fill is kept out of the gap stats
  const notes = seatNotes(s, { sessions: 10 }); assert.ok(notes.some((x) => x.level === 'WARN' && /stop cap/.test(x.text)));
});
t('seat notes: silent seat and switched-off seat', () => {
  assert.ok(seatNotes({ type: 'A', fires: 0, by: { CAP: 0 } }, { sessions: 10 })[0].text.includes('no fire'));
  const s = summariseSeat('G_LONG', [{ day: 'd1', reason: 'GUARD_SHADOW_ONLY' }, { day: 'd2', reason: 'GUARD_SHADOW_ONLY' }]);
  assert.ok(seatNotes(s, { sessions: 10 }).some((x) => /switch/.test(x.text)));
});

t('acks: only matching, dated, unexpired faults', () => {
  const r = { issues: [{ level: 'FAULT', day: 'd1', text: 'A d1: x (roll basis mismatch)' }, { level: 'FAULT', day: 'd2', text: 'A d2: x (roll basis mismatch)' }, { level: 'WARN', day: 'd1', text: 'w (roll basis mismatch)' }], counts: {} };
  const acks = [{ match: '(roll basis mismatch)', days: ['d1'], until: '2027-01-15', why: 'known' }];
  const a = applyAcks(r, acks, '2026-12-17'); assert.strictEqual(a.counts.faults, 1); assert.strictEqual(a.counts.acked, 1); assert.strictEqual(a.status, 'DIVERGENCE');
  assert.strictEqual(a.issues[2].level, 'WARN');
  assert.strictEqual(applyAcks(r, acks, '2027-01-16').counts.acked, 0);   // expired ack: the fault counts again
});

{
  const { heartbeat, seatBuckets } = await import('./edge_machine/weekly_page.mjs');
  t('weekly heartbeat: missing only after the check started', () => {
    const h = heartbeat([{ check_name: 'c', trade_date: '2026-12-17', status: 'OK' }], ['2026-12-15', '2026-12-16', '2026-12-17', '2026-12-18'], [{ name: 'c', since: '2026-12-17' }]);
    assert.deepStrictEqual(h[0].missing, ['2026-12-18']); assert.strictEqual(h[0].sessions, 2); assert.deepStrictEqual(h[0].statuses, { OK: 1 });
  });
  t('weekly seat buckets', () => {
    const b = seatBuckets({ seats: [{ type: 'a', fires: 2, orders: 1 }, { type: 'b', fires: 3, orders: 0 }, { type: 'c', fires: 0, orders: 0 }] });
    assert.deepStrictEqual(b, { ordering: ['a'], paperOnly: ['b'], silent: ['c'] });
  });
}

if (process.argv.includes('--db')) {
  const { plumbingWatch } = await import('./edge_machine/plumbingWatch.mjs');
  const { SIM1_TRADE_ROSTER } = await import('../server/services/setupEligibility.js');
  const r = await plumbingWatch({ types: [...SIM1_TRADE_ROSTER.types.keys()], to: '2026-12-12', sessions: 10 });
  const roll = r.issues.filter((i) => /roll basis mismatch/.test(i.text) && /2026-12-1[01]/.test(i.text));
  assert.ok(roll.length >= 7, `roll-week replay: expected >= 7 basis faults on 12-10 / 12-11, got ${roll.length}`); n += 1; console.log('PASS roll-week replay catches', roll.length, 'basis faults');
}
console.log(`ALL ${n} PASSED`); process.exit(0);
