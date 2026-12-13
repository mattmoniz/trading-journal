// Order-path scenario tests against a fake broker and a scratch DB schema (Fable audit 2026-11-10: F01, F02, F04, F05; preconditions in
// scratch/fable_audit_designs_20261110.md 3.3). Run: ./scripts/setup_order_path_harness.sh && node scripts/test_order_path_harness.mjs
// Every scenario ends with the protection invariant: a non-zero broker position has exactly one working stop of the same size on the
// other side (or the app flattened it and halted). See scripts/lib/fakeDtc.mjs for what the fake does and does not model.
import assert from 'node:assert/strict';
import path from 'node:path';
import { REPO, SANDBOX_DIR, assertIsolated, resetHarnessTables } from './lib/orderPathHarnessEnv.mjs';
import { FakeDtc, protectionInvariant } from './lib/fakeDtc.mjs';
// Hermetic price source (2026-11-27, collar ON by default): never let a scenario read the LIVE :8906 detector price.
// A dead port makes the collar and drift guard see 'no price' and fail open to plain MARKET, as before the collar;
// collar scenarios point ENTRY_GUARD_PRICE_URL at their own local server or inject fetchLastTradeFn.
if (!process.env.ENTRY_GUARD_PRICE_URL) process.env.ENTRY_GUARD_PRICE_URL = 'http://127.0.0.1:9/health';

const { query } = await assertIsolated();
const imp = (p) => import(path.join(REPO, p));
const rec = await imp('server/services/sierraChart/reconciliation.js');
const prot = await imp('server/services/sierraChart/protection.js');
const { KillSwitch } = await imp('server/services/sierraChart/killSwitch.js');
const { killSwitch: realSwitch } = await imp('server/services/sierraChart/orderEligibility.js'); // sandboxed path, asserted above
const sweepMod = await imp('server/services/sierraChart/orderSweep.js');
void sweepMod;
// 2026-12-05 Sim1 trade roster (setupEligibility.SIM1_TRADE_ROSTER, register row 319): the scenarios below test the mechanics UNDER the roster, most of them with off-roster
// types as fixtures, so the harness runs with the roster off; the 'SIM1 TRADE ROSTER' scenarios turn it on (withRosterOn) and test the roster itself.
const { SIM1_TRADE_ROSTER: TRADE_ROSTER } = await imp('server/services/setupEligibility.js');
TRADE_ROSTER.enabled = false;
const withRosterOn = async (fn) => { TRADE_ROSTER.enabled = true; try { return await fn(); } finally { TRADE_ROSTER.enabled = false; } };

let passed = 0, failed = 0;
const failures = [];
async function scenario(name, fn) {
  await resetHarnessTables(query);
  prot._resetProtectionSweepStateForTests();
  realSwitch.arm('harness');
  const fake = new FakeDtc();
  const pending = [];
  fake.on('orderUpdate', (m) => { pending.push(rec.handleOrderUpdate(m, fake).catch((e) => console.error('  handler error:', e.message))); });
  const settle = async (ms = 60) => { for (let i = 0; i < 20; i++) { const n = pending.length; await Promise.all(pending); await new Promise((r) => setTimeout(r, ms)); if (pending.length === n) break; } };
  const t0 = Date.now();
  // track: re-attached handlers (resetSub) must register their promise or settle() is a bare 60 ms sleep (J261 6 flake, 12-08).
  const track = (p) => { pending.push(p); return p; };
  try { await fn({ fake, settle, track }); passed++; console.log(`PASS  ${name} (${Date.now() - t0} ms)`); }
  catch (e) { failed++; failures.push(name); console.log(`FAIL  ${name}\n      ${e.message.split('\n').join('\n      ')}`); }
}

// ---- helpers ---------------------------------------------------------------------------------------------------------------------
async function seedSetup({ stopLevel = 29990, entryLevel = 30000, type = 'HARNESS_TEST' } = {}) {   // type: a second setup in one scenario needs its own name (idx_as_unique_setup)
  const r = await query(`INSERT INTO active_setups (setup_type, fired_at, stop_level, entry_zone_low) VALUES ($3, now(), $1, $2) RETURNING id`, [stopLevel, entryLevel, type]);
  return r.rows[0].id;
}
const ACCT = { symbol: 'MNQZ26.CME', exchange: '', tradeAccount: 'TEST-ACCT', environmentService: 'harness' };
async function enterAndFill(ctx, { side = 'BUY', entryPx = 30000, stopLevel = 29990, fillPx = entryPx, fillEmit = true, type } = {}) {
  const id = await seedSetup({ stopLevel, entryLevel: entryPx, type });
  await rec.placeEntryOrder(ctx.fake, { setupId: id, entryPrice: entryPx, side, quantity: 1, ...ACCT });
  await ctx.settle();
  ctx.fake.fillWorking(`E${id}`, fillPx, fillEmit);
  await ctx.settle();
  return id;
}
const rows = async (id, purpose) => (await query(`SELECT client_order_id, status, side, quantity, price1::float AS price1, position_open, filled_quantity FROM order_placements WHERE setup_id=$1 AND purpose=$2 ORDER BY id`, [id, purpose])).rows;
const gates = async (name) => (await query(`SELECT gate_reason FROM gated_candidates WHERE gate_name=$1`, [name])).rows;
const backdate = (id, secs) => query(`UPDATE order_placements SET last_update_at = now() - make_interval(secs => $2), submitted_at = now() - make_interval(secs => $2) WHERE setup_id=$1`, [id, secs]);
const sweepOpts = () => ({ killSwitch: realSwitch, sendAlert: async () => ({}) });
const inv = (fake) => { const r = protectionInvariant(fake); assert.ok(r.ok, `invariant broken: ${r.why}`); };

// ---- pure: F02 status derivation ---------------------------------------------------------------------------------------------------
await scenario('F02 pure: the recorded 2026-11-09 cancel-reject (status 8, reason 9, filled 1, remaining 0) is FILLED', async () => {
  const msg = { OrderStatus: 8, OrderUpdateReason: 9, FilledQuantity: 1, RemainingQuantity: 0, OrderQuantity: 1, AverageFillPrice: 27950.75 };
  assert.equal(rec.effectiveIncomingStatus(msg, 1), 'FILLED');
  assert.equal(rec.effectiveIncomingStatus({ ...msg, OrderStatus: 9 }, 1), 'FILLED', 'REJECTED word with a full fill');
  assert.equal(rec.effectiveIncomingStatus({ ...msg, RemainingQuantity: 1e308 }, 1), 'FILLED', 'remaining unset, filled >= ordered');
  assert.equal(rec.effectiveIncomingStatus({ ...msg, FilledQuantity: 1, RemainingQuantity: 2, OrderQuantity: 3 }, 3), 'CANCELED', 'partial fill then cancel keeps its word');
  assert.equal(rec.effectiveIncomingStatus({ OrderStatus: 8, FilledQuantity: 0, RemainingQuantity: 1, OrderQuantity: 1 }, 1), 'CANCELED', 'plain cancel');
  assert.equal(rec.effectiveIncomingStatus({ OrderStatus: 8, FilledQuantity: 1e308, RemainingQuantity: 1e308 }, 1), 'CANCELED', 'sentinel quantities are not fills');
  assert.equal(rec.effectiveIncomingStatus({ OrderStatus: 4 }, 1), 'OPEN');
  assert.equal(rec.effectiveIncomingStatus({ OrderStatus: 99 }, 1), null);
});

await scenario('pure: classifyProtection, resolveStopPrice, nextStopClientOrderId', async () => {
  const e = { filled_quantity: 1, position_open: true };
  assert.equal(prot.classifyProtection({ entry: e, stops: [], exits: [], targets: [] }), 'UNPROTECTED');
  assert.equal(prot.classifyProtection({ entry: e, stops: [{ status: 'OPEN' }], exits: [], targets: [] }), 'PROTECTED');
  assert.equal(prot.classifyProtection({ entry: e, stops: [{ status: 'CANCELED' }], exits: [], targets: [] }), 'UNPROTECTED');
  assert.equal(prot.classifyProtection({ entry: e, stops: [{ status: 'CANCELED' }], exits: [{ status: 'SUBMITTED' }], targets: [] }), 'EXITING');
  assert.equal(prot.classifyProtection({ entry: e, stops: [{ status: 'CANCELED' }], exits: [{ status: 'REJECTED' }], targets: [] }), 'UNPROTECTED');
  assert.equal(prot.classifyProtection({ entry: e, stops: [{ status: 'FILLED' }], exits: [], targets: [] }), 'CLOSED');
  assert.equal(prot.classifyProtection({ entry: { ...e, position_open: false }, stops: [], exits: [], targets: [] }), 'NOT_OPEN');
  assert.equal(prot.classifyProtection({ entry: { ...e, filled_quantity: 0 }, stops: [], exits: [], targets: [] }), 'NOT_OPEN');
  assert.deepEqual(prot.resolveStopPrice({ entrySide: 'BUY', stopLevel: 29990, entryLevel: 30000, fillPx: 30000 }), { stopPrice: 29990, adjusted: false });
  const adj = prot.resolveStopPrice({ entrySide: 'BUY', stopLevel: 29990, entryLevel: 30000, fillPx: 29985 });
  assert.equal(adj.stopPrice, 29975); assert.equal(adj.adjusted, true);
  const adjS = prot.resolveStopPrice({ entrySide: 'SELL', stopLevel: 30010, entryLevel: 30000, fillPx: 30015 });
  assert.equal(adjS.stopPrice, 30025);
  assert.equal(prot.resolveStopPrice({ entrySide: 'BUY', stopLevel: null }).stopPrice, null);
  assert.equal(prot.nextStopClientOrderId(7, []), 'S7'); assert.equal(prot.nextStopClientOrderId(7, [{}]), 'S7R1'); assert.equal(prot.nextStopClientOrderId(7, [{}, {}]), 'S7R2');
});

// ---- baseline: the normal path must be unchanged -----------------------------------------------------------------------------------
await scenario('normal LIMIT fill places exactly one STOP at the planned level (regression: unchanged behaviour)', async (ctx) => {
  const id = await enterAndFill(ctx);
  const stops = await rows(id, 'STOP');
  assert.equal(stops.length, 1); assert.equal(stops[0].client_order_id, `S${id}`); assert.equal(stops[0].side, 'SELL'); assert.equal(stops[0].price1, 29990); assert.equal(stops[0].quantity, 1);
  assert.equal((await rows(id, 'ENTRY'))[0].status, 'FILLED');
  inv(ctx.fake);
  assert.equal((await gates('SIERRA_STOP_REPLACED')).length, 0, 'a first stop is not a replacement');
});

await scenario('normal SHORT fill: stop above, gap guard keeps the risk distance when the market fill is past the planned stop', async (ctx) => {
  const id = await enterAndFill(ctx, { side: 'SELL', entryPx: 30000, stopLevel: 30010, fillPx: 30015 });
  const stops = await rows(id, 'STOP');
  assert.equal(stops[0].side, 'BUY'); assert.equal(stops[0].price1, 30025);
  assert.equal((await gates('SIERRA_STOP_ADJUSTED')).length, 1);
  inv(ctx.fake);
});

await scenario('duplicate FILLED message does not place a second stop (lattice + live-stop index)', async (ctx) => {
  const id = await enterAndFill(ctx);
  const filledMsg = { ...ctx.fake._msg({ clientOrderId: `E${id}`, serverId: '1000', side: 'BUY', typeNum: 2, quantity: 1, filled: 1, avgFill: 30000 }, 7) };
  ctx.fake.emit('orderUpdate', filledMsg); ctx.fake.emit('orderUpdate', filledMsg);
  await ctx.settle();
  assert.equal((await rows(id, 'STOP')).length, 1); assert.equal(ctx.fake.workingStops().length, 1);
  inv(ctx.fake);
});

// ---- F02: the recorded failure end to end --------------------------------------------------------------------------------------------
await scenario('F02 end to end: the 11-09 cancel-reject carrying a full fill becomes FILLED, frees nothing wrongly, and the stop is placed', async (ctx) => {
  const id = await seedSetup();
  await rec.placeEntryOrder(ctx.fake, { setupId: id, entryPrice: 30000, side: 'BUY', quantity: 1, ...ACCT });
  await ctx.settle();
  ctx.fake.fillWorking(`E${id}`, 30000, false);                    // the broker filled; the app was told only through the cancel-reject below
  const o = { clientOrderId: `E${id}`, serverId: (await rows(id, 'ENTRY')).length ? '1000' : '1000', side: 'BUY', typeNum: 2, quantity: 1, filled: 1, avgFill: 30000 };
  ctx.fake.emit('orderUpdate', ctx.fake._msg(o, 8, { OrderUpdateReason: 9, InfoText: 'Order cancellation failed | Trading Evaluator (Order cancel reject). Info: Order with ServerOrderID does not exist' }));
  await ctx.settle();
  const e = (await rows(id, 'ENTRY'))[0];
  assert.equal(e.status, 'FILLED'); assert.equal(e.filled_quantity, 1); assert.equal(e.position_open, true);
  assert.equal((await rows(id, 'STOP')).length, 1);
  inv(ctx.fake);
});

await scenario('F02 regression: a plain CANCELED entry (no fill) still releases the position slot and places no stop', async (ctx) => {
  const id = await seedSetup();
  await rec.placeEntryOrder(ctx.fake, { setupId: id, entryPrice: 30000, side: 'BUY', quantity: 1, ...ACCT });
  await ctx.settle();
  ctx.fake.cancelOrder({ serverOrderId: '1000', clientOrderId: `E${id}` });
  await ctx.settle();
  const e = (await rows(id, 'ENTRY'))[0];
  assert.equal(e.status, 'CANCELED'); assert.equal(e.position_open, false); assert.equal((await rows(id, 'STOP')).length, 0);
});

// ---- F05: stop failures --------------------------------------------------------------------------------------------------------------
await scenario('F05 submit throws twice then works: stop placed by the retry, no flatten, no halt', async (ctx) => {
  let n = 0;
  ctx.fake.behaviours.push((p) => (p.orderType === 'STOP' && n++ < 2 ? 'THROW' : undefined));
  const id = await enterAndFill(ctx);
  await ctx.settle(300);
  const stops = await rows(id, 'STOP');
  assert.equal(stops.filter((s) => s.status !== 'ERROR').length, 1, JSON.stringify(stops));
  assert.ok(realSwitch.isArmed(), 'a recovered stop must not halt');
  inv(ctx.fake);
});

await scenario('F05 stop never placeable: alarm row now; past the deadline the sweep flattens and HALTS', async (ctx) => {
  ctx.fake.behaviours.push((p) => (p.orderType === 'STOP' ? 'THROW' : undefined));
  const id = await enterAndFill(ctx);
  await ctx.settle(300);
  assert.equal((await gates('SIERRA_STOP_FAILED')).length >= 1, true, 'alarm row written');
  assert.ok(realSwitch.isArmed(), 'inside the deadline the kill switch is not touched');
  assert.equal(ctx.fake.position, 1);
  await backdate(id, 120);                                            // the position has now been unprotected for 2 minutes
  const r = await prot.runProtectionSweep(ctx.fake, sweepOpts());
  await ctx.settle(300);
  assert.equal(realSwitch.isArmed(), false, 'kill switch halted'); assert.match(realSwitch.getState().haltedReason, /unprotected position/);
  assert.equal(ctx.fake.position, 0, `flattened: ${JSON.stringify(r)}`);
  assert.equal((await gates('SIERRA_UNPROTECTED_FLATTEN')).length >= 1, true);
  inv(ctx.fake);
});

await scenario('F05 filled entry with no stop level: flatten + halt immediately, alarm row', async (ctx) => {
  const id = await seedSetup({ stopLevel: null });
  await rec.placeEntryOrder(ctx.fake, { setupId: id, entryPrice: 30000, side: 'BUY', quantity: 1, ...ACCT });
  await ctx.settle();
  ctx.fake.fillWorking(`E${id}`, 30000, true);
  await ctx.settle(300);
  assert.equal(realSwitch.isArmed(), false); assert.equal(ctx.fake.position, 0);
  assert.equal((await gates('SIERRA_UNPROTECTED_FLATTEN')).length >= 1, true);
});

await scenario('F05 broker rejects the stop asynchronously: the sweep re-places it (S<id>R1) and the invariant holds', async (ctx) => {
  ctx.fake.rejectNext.push((p) => (p.orderType === 'STOP' ? 'REJECT' : undefined));
  const id = await enterAndFill(ctx);
  await ctx.settle(300);
  assert.equal((await rows(id, 'STOP'))[0].status, 'REJECTED'); assert.equal(ctx.fake.workingStops().length, 0);
  await backdate(id, 30);
  await prot.runProtectionSweep(ctx.fake, sweepOpts()); await ctx.settle(300);
  const stops = await rows(id, 'STOP');
  assert.deepEqual(stops.map((s) => s.client_order_id), [`S${id}`, `S${id}R1`]);
  inv(ctx.fake);
});

// ---- F04: rejected exit ----------------------------------------------------------------------------------------------------------------
await scenario('F04 exit rejected after the stop was cancelled: the stop is back at once, verified against the broker', async (ctx) => {
  const id = await enterAndFill(ctx);
  ctx.fake.rejectNext.push((p) => (p.orderType === 'MARKET' ? 'REJECT' : undefined));
  const out = await rec.placeExitOrder(ctx.fake, { setupId: id, ...ACCT });
  assert.equal(out.action, 'FLATTENED');
  await ctx.settle(300);
  const exit = (await rows(id, 'EXIT'))[0];
  assert.equal(exit.status, 'REJECTED');
  const stops = await rows(id, 'STOP');
  assert.equal(stops.length, 2, JSON.stringify(stops)); assert.equal(stops[0].status, 'CANCELED'); assert.equal(stops[1].client_order_id, `S${id}R1`);
  assert.equal(ctx.fake.position, 1, 'still long: the exit never executed');
  inv(ctx.fake);
  assert.equal((await gates('SIERRA_STOP_REPLACED')).length >= 1, true);
});

await scenario('F04 regression: an accepted exit flattens, leaves no stop, frees the slot, and the sweep then does nothing', async (ctx) => {
  const id = await enterAndFill(ctx);
  const out = await rec.placeExitOrder(ctx.fake, { setupId: id, ...ACCT });
  assert.equal(out.action, 'FLATTENED'); await ctx.settle(300);
  assert.equal(ctx.fake.position, 0); assert.equal((await rows(id, 'EXIT'))[0].status, 'FILLED');
  assert.equal((await rows(id, 'ENTRY'))[0].position_open, false);
  assert.equal((await rows(id, 'STOP')).length, 1, 'no replacement stop after a good exit');
  const r = await prot.runProtectionSweep(ctx.fake, sweepOpts());
  assert.equal(r.checked, 0); inv(ctx.fake);
});

// ---- F01: the protection sweep ---------------------------------------------------------------------------------------------------------
await scenario('F01 stop silently lost at the broker: the sweep notices (open-orders check), marks it CANCELED, places a replacement', async (ctx) => {
  const id = await enterAndFill(ctx);
  ctx.fake.vanish(`S${id}`);
  assert.equal(ctx.fake.workingStops().length, 0);
  await backdate(id, 30);
  const r = await prot.runProtectionSweep(ctx.fake, sweepOpts()); await ctx.settle(300);
  const stops = await rows(id, 'STOP');
  assert.equal(stops[0].status, 'CANCELED'); assert.equal(stops.length, 2, `${JSON.stringify(r)} ${JSON.stringify(stops)}`);
  assert.equal((await gates('SIERRA_STOP_LOST')).length, 1);
  inv(ctx.fake);
});

await scenario('F01 healthy position: the sweep verifies (one open-orders read) and changes nothing; then is rate limited', async (ctx) => {
  const id = await enterAndFill(ctx);
  await backdate(id, 30);
  const before = ctx.fake.sent.length;
  const r1 = await prot.runProtectionSweep(ctx.fake, sweepOpts()); await ctx.settle(300);
  assert.equal(ctx.fake.sent.length, before, 'no order sent'); assert.deepEqual(r1.results.map((x) => x.action), ['NOOP:PROTECTED']);
  const reads = ctx.fake.requestsOpenOrders;
  await prot.runProtectionSweep(ctx.fake, sweepOpts()); await ctx.settle(100);
  assert.equal(ctx.fake.requestsOpenOrders, reads, 'second sweep inside 60 s does not ask the broker again');
  inv(ctx.fake);
});

await scenario('F01 nothing open: the sweep touches neither the broker nor any order', async (ctx) => {
  const r = await prot.runProtectionSweep(ctx.fake, sweepOpts());
  assert.equal(r.checked, 0); assert.equal(ctx.fake.requestsOpenOrders + ctx.fake.requestsPositions + ctx.fake.sent.length, 0);
});

await scenario('F01 not connected: the sweep does nothing', async (ctx) => {
  const id = await enterAndFill(ctx); await backdate(id, 30); ctx.fake.setLive(false);
  const r = await prot.runProtectionSweep(ctx.fake, sweepOpts());
  assert.equal(r.skipped, 'not live');
});

await scenario('F01 fresh fill is left to the fill handler (inside the grace period the sweep does not act)', async (ctx) => {
  ctx.fake.behaviours.push((p) => (p.orderType === 'STOP' ? 'THROW' : undefined));
  await enterAndFill(ctx); await ctx.settle(300);
  const sent = ctx.fake.sent.length;
  const r = await prot.runProtectionSweep(ctx.fake, sweepOpts());
  assert.equal(r.checked, 0); assert.equal(ctx.fake.sent.length, sent);
});

await scenario('F01 broker is flat while the app believes it is open and unprotected: NO stop is placed (it would be a naked order), alarm row', async (ctx) => {
  const id = await enterAndFill(ctx);
  await query(`UPDATE order_placements SET status='CANCELED' WHERE setup_id=$1 AND purpose='STOP'`, [id]);
  ctx.fake.vanish(`S${id}`); ctx.fake.setPosition(0);                   // the position was closed outside the app
  await backdate(id, 30);
  const sent = ctx.fake.sent.length;
  const r = await prot.runProtectionSweep(ctx.fake, sweepOpts());
  assert.equal(r.results[0].action, 'BROKER_FLAT'); assert.equal(ctx.fake.sent.length, sent);
  assert.equal((await gates('SIERRA_UNPROTECTED_BROKER_FLAT')).length, 1); assert.equal(ctx.fake.workingStops().length, 0);
});

await scenario('F01 broker position unreadable (connection lost mid-read): no blind stop; flatten only past the deadline and only if readable', async (ctx) => {
  const id = await enterAndFill(ctx);
  await query(`UPDATE order_placements SET status='CANCELED' WHERE setup_id=$1 AND purpose='STOP'`, [id]); ctx.fake.vanish(`S${id}`);
  await backdate(id, 30);
  ctx.fake.requestCurrentPositions = () => { throw new Error('fake: not logged on'); };
  const sent = ctx.fake.sent.length;
  const r = await prot.runProtectionSweep(ctx.fake, sweepOpts());
  assert.equal(r.results[0].action, 'BROKER_UNKNOWN'); assert.equal(ctx.fake.sent.length, sent);
  assert.ok(realSwitch.isArmed());
});

await scenario('F01 two callers race to repair the same position: exactly one live stop results', async (ctx) => {
  const id = await enterAndFill(ctx);
  await query(`UPDATE order_placements SET status='CANCELED' WHERE setup_id=$1 AND purpose='STOP'`, [id]); ctx.fake.vanish(`S${id}`);
  await backdate(id, 30);
  const o = { killSwitch: realSwitch, sendAlert: async () => ({}) };
  const res = await Promise.all([prot.ensureProtected(ctx.fake, id, { ...o, reason: 'a' }), prot.ensureProtected(ctx.fake, id, { ...o, reason: 'b' })]);
  await ctx.settle(300);
  const live = (await rows(id, 'STOP')).filter((x) => !['CANCELED', 'REJECTED', 'ERROR'].includes(x.status));
  assert.equal(live.length, 1, JSON.stringify({ res, stops: await rows(id, 'STOP') }));
  inv(ctx.fake);
});

await scenario('known limit (documented): a fill the app never heard about is NOT repaired by the sweep (needs historical-fill replay); it is only visible as a broker/app mismatch', async (ctx) => {
  const id = await seedSetup();
  await rec.placeEntryOrder(ctx.fake, { setupId: id, entryPrice: 30000, side: 'BUY', quantity: 1, ...ACCT });
  await ctx.settle();
  ctx.fake.fillWorking(`E${id}`, 30000, false);                         // fill message dropped
  await backdate(id, 120);
  await prot.runProtectionSweep(ctx.fake, sweepOpts()); await ctx.settle(300);
  assert.equal((await rows(id, 'STOP')).length, 0, 'the sweep cannot attribute a position it has no fill record for (hr-066)');
  assert.equal(ctx.fake.position, 1);
});

// ---- entry drift guard (work plan step 2, docs/ENTRY_DRIFT_GUARD_PREREG_20261112.md) -------------------------------------------------
const guard = await imp('server/services/entryDriftGuard.js');
const SEED = { q: 0.95, window: 200, r: Array.from({ length: 200 }, (_, i) => 0.9 + i * 0.002), source: 'harness' };   // cut at q 0.95 = 0.9 + 189.05 x 0.002 = 1.2781
const health = (px, tick = '2099-01-01 00:00:00.000') => async () => ({ state: 'LIVE', lastPrice: px, lastTick: tick });
async function guardedRow({ entry = 30000, stop = 29990 } = {}) {
  const r = await query(`INSERT INTO active_setups (setup_type, fired_at, stop_level, entry_zone_low, status, origin_status) VALUES ('VACUUM_EXP_LONG', now(), $1, $2, 'ACTIVE', 'ACTIVE') RETURNING id, setup_type, fired_at::text AS fired_at, stop_level, entry_zone_low`, [stop, entry]);
  return r.rows[0];
}
const guardLog = async (id) => (await query(`SELECT mode, would_skip, stale, reason, r, cut FROM entry_drift_guard_log WHERE setup_id = $1`, [id])).rows;

await scenario('drift guard pure: quantile, risk inflation, decision, freshness', async () => {
  assert.equal(guard.quantile([1, 2, 3, 4], 0.5), 2.5); assert.equal(guard.quantile([5], 0.9), 5);
  assert.equal(guard.riskInflation({ direction: 'LONG', refPx: 30000, modelPx: 30000, stopPx: 29990 }), 1.025);
  assert.equal(guard.riskInflation({ direction: 'SHORT', refPx: 30010, modelPx: 30000, stopPx: 30010 }), 0.025);   // short ran up to its stop
  assert.equal(guard.riskInflation({ direction: 'LONG', refPx: 30000, modelPx: 29990, stopPx: 29990 }), null, 'zero planned risk');
  const thin = guard.guardDecision({ r: 9, history: [1, 2], q: 0.95, window: 200 }); assert.equal(thin.wouldSkip, false); assert.equal(thin.reason, 'DRIFT_THIN_HISTORY');
  const out = guard.guardDecision({ r: 1.3, history: SEED.r, q: 0.95, window: 200 }); assert.equal(out.wouldSkip, true); assert.ok(Math.abs(out.cut - 1.2781) < 1e-9);
  assert.equal(guard.guardDecision({ r: 1.2, history: SEED.r, q: 0.95, window: 200 }).wouldSkip, false);
  assert.equal(guard.guardDecision({ r: null, history: SEED.r, q: 0.95, window: 200 }).wouldSkip, true, 'no price fails closed');
  assert.equal(guard.priceFreshness(null, '2026-11-12 10:00:00').ok, false);
  assert.equal(guard.priceFreshness({ state: 'LIVE', lastPrice: 1, lastTick: '2026-11-12 09:59:59.999' }, '2026-11-12 10:00:00.000').ok, false, 'tick older than the signal');
  assert.equal(guard.priceFreshness({ state: 'LIVE', lastPrice: 1, lastTick: '2026-11-12 10:00:01.000000' }, '2026-11-12 10:00:00.000').ok, true);
  assert.equal(guard.priceFreshness({ state: 'IDLE', lastPrice: 1, lastTick: '2026-11-12 10:00:01' }, '2026-11-12 10:00:00').ok, false);
  assert.equal(guard.priceFreshness({ state: 'LIVE', lastPrice: null, lastTick: 'None' }, '2026-11-12 10:00:00').ok, false, 'no tick yet (lastPrice null, lastTick None)');
  assert.equal(guard.priceFreshness({ state: 'LIVE', lastPrice: '30000', lastTick: '2026-11-12 10:00:01' }, '2026-11-12 10:00:00').ok, false, 'a non-number price');
  assert.equal(guard.guardApplies('VACUUM_EXP_TURN_LONG'), true); assert.equal(guard.guardApplies('AMT_TELL_SHORT'), true); assert.equal(guard.guardApplies('PD_VAH_FADE_SHORT'), false);
});

await scenario('drift guard ENFORCE, inside the cut: order placed as today, exactly one stop, log row says inside', async (ctx) => {
  const row = await guardedRow();
  const g = await guard.evaluateEntryDriftGuard(row, 'LONG', { queryFn: query, fetchFn: health(30001), mode: 'ENFORCE', seed: SEED });   // r = 1.125
  assert.equal(g.action, 'PLACE'); assert.equal(g.reason, 'DRIFT_INSIDE');
  ctx.fake.lastPrice = 30001;   // the fake fills a MARKET order at once at its last price
  await rec.placeEntryOrder(ctx.fake, { setupId: row.id, entryPrice: 30000, marketEntry: true, side: 'BUY', quantity: 1, ...ACCT }); await ctx.settle();
  assert.equal((await rows(row.id, 'STOP')).length, 1); assert.equal(ctx.fake.workingStops().length, 1);
  const L = await guardLog(row.id); assert.equal(L.length, 1); assert.equal(L[0].would_skip, false); assert.equal(L[0].mode, 'ENFORCE');
  inv(ctx.fake);
});

await scenario('drift guard ENFORCE, beyond the cut: no order, row closed NOT_FILLED / DRIFT_SKIP, slot free, no working stop', async (ctx) => {
  const row = await guardedRow();
  const g = await guard.evaluateEntryDriftGuard(row, 'LONG', { queryFn: query, fetchFn: health(30010), mode: 'ENFORCE', seed: SEED });   // r = 2.025
  assert.equal(g.action, 'SKIP'); assert.equal(g.reason, 'DRIFT_BEYOND_CUT');
  await sweepMod.applyDriftSkip(row, g, query);
  assert.equal((await rows(row.id, 'ENTRY')).length, 0, 'no entry order'); assert.equal(ctx.fake.position, 0); assert.equal(ctx.fake.workingStops().length, 0);
  const a = (await query(`SELECT status, resolution, resolution_method, actual_pnl FROM active_setups WHERE id = $1`, [row.id])).rows[0];
  assert.deepEqual([a.status, a.resolution, a.resolution_method, a.actual_pnl], ['RESOLVED', 'NOT_FILLED', 'DRIFT_SKIP', null]);
  assert.equal((await query(`SELECT 1 FROM active_setups WHERE status = 'ACTIVE' AND setup_type LIKE 'VACUUM\\_EXP\\_%'`)).rows.length, 0, 'the slot is free');
  assert.equal((await gates('SIERRA_ENTRY_SKIP')).length, 1);
  inv(ctx.fake);
});

await scenario('drift guard ENFORCE, stale or unreadable price: no order (fail closed)', async (ctx) => {
  const row = await guardedRow();
  const g1 = await guard.evaluateEntryDriftGuard(row, 'LONG', { queryFn: query, fetchFn: async () => null, mode: 'ENFORCE', seed: SEED });
  assert.equal(g1.action, 'SKIP'); assert.equal(g1.reason, 'DRIFT_STALE_PRICE');
  const g2 = await guard.evaluateEntryDriftGuard(row, 'LONG', { queryFn: query, fetchFn: health(30000, '2000-01-01 00:00:00'), mode: 'ENFORCE', seed: SEED });
  assert.equal(g2.action, 'SKIP'); assert.equal(g2.reason, 'DRIFT_STALE_PRICE');
  await sweepMod.applyDriftSkip(row, g1, query);
  assert.equal((await rows(row.id, 'ENTRY')).length, 0); assert.equal(ctx.fake.position, 0);
  const L = await guardLog(row.id); assert.equal(L.length, 2); assert.ok(L.every((x) => x.stale === true && x.r === null));
  inv(ctx.fake);
});

await scenario('drift guard LOG_ONLY (the shipped default), beyond the cut and stale: action PLACE, would_skip logged, order and stop as today', async (ctx) => {
  const row = await guardedRow();
  const g = await guard.evaluateEntryDriftGuard(row, 'LONG', { queryFn: query, fetchFn: health(30010), mode: 'LOG_ONLY', seed: SEED });
  assert.equal(g.action, 'PLACE'); assert.equal(g.reason, 'DRIFT_BEYOND_CUT');
  const gs = await guard.evaluateEntryDriftGuard(row, 'LONG', { queryFn: query, fetchFn: async () => null, mode: 'LOG_ONLY', seed: SEED });
  assert.equal(gs.action, 'PLACE', 'log-only never blocks, even fail-closed cases');
  const ge = await guard.evaluateEntryDriftGuard(row, 'LONG', { queryFn: async () => { throw new Error('db down'); }, fetchFn: health(30000), mode: 'LOG_ONLY', seed: SEED });
  assert.equal(ge.action, 'PLACE', 'a guard error never blocks in log-only');
  ctx.fake.lastPrice = 30010;   // the fake fills a MARKET order at once at its last price
  await rec.placeEntryOrder(ctx.fake, { setupId: row.id, entryPrice: 30000, marketEntry: true, side: 'BUY', quantity: 1, ...ACCT }); await ctx.settle();
  assert.equal((await rows(row.id, 'STOP')).length, 1); assert.equal(ctx.fake.workingStops().length, 1);
  const L = await guardLog(row.id); assert.equal(L.length, 2); assert.equal(L.filter((x) => x.would_skip).length, 2);
  assert.equal(guard.guardMode(), 'LOG_ONLY', 'default mode with ENTRY_DRIFT_GUARD_MODE unset');
  inv(ctx.fake);
});

await scenario('drift guard ENFORCE active: an exit on an open guarded position is not blocked (the guard is entry-only)', async (ctx) => {
  const row = await guardedRow();
  const g = await guard.evaluateEntryDriftGuard(row, 'LONG', { queryFn: query, fetchFn: health(30001), mode: 'ENFORCE', seed: SEED }); assert.equal(g.action, 'PLACE');
  ctx.fake.lastPrice = 30001;   // the fake fills a MARKET order at once at its last price
  await rec.placeEntryOrder(ctx.fake, { setupId: row.id, entryPrice: 30000, marketEntry: true, side: 'BUY', quantity: 1, ...ACCT }); await ctx.settle();
  const out = await rec.placeExitOrder(ctx.fake, { setupId: row.id, ...ACCT });
  assert.equal(out.action, 'FLATTENED'); await ctx.settle(300);
  assert.equal(ctx.fake.position, 0); assert.equal((await rows(row.id, 'EXIT'))[0].status, 'FILLED'); assert.equal(ctx.fake.workingStops().length, 0);
  inv(ctx.fake);
});

// ---- same-direction stacking (user 2026-11-12: "If a trade is open and another fires in the same direction ... let the second trade fire") -----------------
const core = await imp('server/services/strategyOrderCore.js');
// Stacked positions keep ONE stop PER SETUP: the stops on the protective side must number the open setups and together cover the broker position exactly.
const invStacked = (fake, nOpen) => { const need = fake.position > 0 ? 'SELL' : 'BUY', st = fake.position === 0 ? fake.workingStops() : fake.workingStops(need), q = st.reduce((a, o) => a + o.quantity, 0);
  assert.ok(fake.position === 0 ? st.length === 0 : (st.length === nOpen && q === Math.abs(fake.position)), `stacked invariant: position ${fake.position}, ${st.length} stop(s) qty ${q}, open setups ${nOpen}`); };

await scenario('stacking busy rule: same-direction rows and positions do not block, opposite ones do, no direction keeps the old any-position rule', async (ctx) => {
  await query(`INSERT INTO active_setups (setup_type, fired_at, stop_level, entry_zone_low, status, origin_status) VALUES ('VACUUM_EXP_LONG', now(), 29990, 30000, 'ACTIVE', 'ACTIVE')`);
  assert.equal(await core.isBusyAcrossFamilies('LONG'), false, 'a long liquidity pull row does not block a long');
  assert.equal(await core.isBusyAcrossFamilies(1), false, 'numeric direction 1 = long');
  assert.equal(await core.isBusyAcrossFamilies('SHORT'), true, 'it blocks a short');
  assert.equal(await core.isBusyAcrossFamilies(), true, 'no direction = the original any-position rule');
  await query(`UPDATE active_setups SET status = 'RESOLVED'`);
  await enterAndFill(ctx, { side: 'BUY', entryPx: 30000, stopLevel: 29990 });   // an open BUY position from another setup
  assert.equal(await core.isBusyAcrossFamilies('LONG'), false, 'an open long position does not block a long');
  assert.equal(await core.isBusyAcrossFamilies(-1), true, 'an open long position blocks a short');
  inv(ctx.fake);
});

await scenario('stacking double-entry check (outside review 2026-11-15): a same-direction vacuum + turn pair stacks without a pause alarm, an opposite pair or an over-cap count still alarms, the tell stays strict', async () => {
  const svc = core.createStrategyService({ logName: 'harness-stack', cfg: { enabled: true, pollMs: 5000 }, pauseKindSql: `kind LIKE 'HARNESS\\_%'` });
  let seq = 0; const ins = (t) => query(`INSERT INTO active_setups (setup_type, fired_at, stop_level, entry_zone_low, status, origin_status) VALUES ($1, now() + ($2 || ' minutes')::interval, 29990, 30000, 'ACTIVE', 'ACTIVE')`, [t, String(++seq)]);
  await ins('VACUUM_EXP_LONG'); await ins('VACUUM_EXP_TURN_LONG');   // the unique index idx_as_unique_setup allows only one ACTIVE row per setup type per day, so a stack is a vacuum row plus a turn row
  await svc.checkDoubleEntry('VACUUM\\_EXP\\_%', 'HARNESS_DOUBLE', { allowSameDirection: true });
  assert.equal(svc.state.selfPaused, null, 'two same-direction rows must not self-pause');
  await svc.checkDoubleEntry('VACUUM\\_EXP\\_%', 'HARNESS_DOUBLE');
  assert.ok(svc.state.selfPaused, 'the strict (tell) rule still pauses on two rows');
  const svc2 = core.createStrategyService({ logName: 'harness-stack2', cfg: { enabled: true, pollMs: 5000 }, pauseKindSql: `kind LIKE 'HARNESS\\_%'` });
  await ins('VACUUM_EXP_SHORT');
  await svc2.checkDoubleEntry('VACUUM\\_EXP\\_%', 'HARNESS_DOUBLE', { allowSameDirection: true });
  assert.ok(svc2.state.selfPaused, 'a long and a short ACTIVE at once is a real double entry');
});

await scenario('stacking end to end: two same-side entries fill, each gets its own stop, the sweep changes nothing, one exits, the other stops out, flat with no stop left', async (ctx) => {
  const a = await enterAndFill(ctx, { side: 'BUY', entryPx: 30000, stopLevel: 29990 });
  const gate = await rec.checkEntryGates('BUY'); assert.equal(gate.blocked, false, 'the broker-side gate allows a second same-side position');
  const b = await enterAndFill(ctx, { side: 'BUY', entryPx: 30005, stopLevel: 29995, type: 'HARNESS_TEST_2' });
  assert.equal(ctx.fake.position, 2); assert.equal((await rows(a, 'STOP')).length, 1); assert.equal((await rows(b, 'STOP')).length, 1);
  invStacked(ctx.fake, 2);
  assert.equal((await rec.checkEntryGates('SELL')).blocked, true, 'an opposite entry is still blocked while longs are open');
  await prot.runProtectionSweep(ctx.fake, sweepOpts()); await ctx.settle(300);
  assert.equal(ctx.fake.position, 2); invStacked(ctx.fake, 2); assert.ok(realSwitch.isArmed(), 'a healthy stacked book does not halt');
  const out = await rec.placeExitOrder(ctx.fake, { setupId: a, ...ACCT }); assert.equal(out.action, 'FLATTENED'); await ctx.settle(300);
  assert.equal(ctx.fake.position, 1, 'only setup A was closed'); invStacked(ctx.fake, 1);
  assert.equal((await rows(b, 'STOP'))[0].status !== 'CANCELED', true, "setup B's stop is untouched");
  ctx.fake.fillWorking(`S${b}`, 29995, true); await ctx.settle(300);
  assert.equal(ctx.fake.position, 0); assert.equal(ctx.fake.workingStops().length, 0, 'flat, no naked stop left');
  await prot.runProtectionSweep(ctx.fake, sweepOpts()); await ctx.settle(200); assert.equal(ctx.fake.position, 0);
  inv(ctx.fake);
});

// ---- J29: execution-guard skip conversion (DLL / event blackout -> SHADOW counterfactual, never NOT_FILLED) -----------------------------
const { setQueryInterceptor } = await imp('server/db.js');
const { autoResolveMissingOrders } = await imp('server/services/missingOrderAutoResolve.js');
const { resolveSetupsByPrice } = await imp('server/services/resolveSetups.js');
const { structurallyInvalidateSetups } = await imp('server/services/setupExpiry.js');
const { decideExit: decideTellExit } = await imp('server/services/amtTellOrders.js');

async function withSyntheticBars(bars, fn) {
  setQueryInterceptor(async (sql, params, realQuery) => {
    if (/FROM price_bars_primary/i.test(sql)) return { rows: bars };
    if (/FROM (performance_audit|acd_daily_log|level_prices|developing_value_log|daily_logs)/i.test(sql)) return { rows: [] };
    if (/INSERT INTO trade_timeline_events/i.test(sql)) return { rows: [] };
    return realQuery(sql, params);
  });
  try { return await fn(); } finally { setQueryInterceptor(null); }
}

await scenario('J29 DLL-blocked entry: converted to SHADOW/GUARD_DLL in one txn, ignored by missing-order auto-resolve & structural invalidation, resolved with P&L', async (ctx) => {
  const savedDll = process.env.DTC_DLL_LIMIT_USD;
  const savedGbx = process.env.DTC_GLOBEX_TRADE_ACCOUNT;
  process.env.DTC_DLL_LIMIT_USD = '1000';
  process.env.DTC_GLOBEX_TRADE_ACCOUNT = 'TEST-ACCT';
  try {
    // Seed a prior filled trade today with broker_pnl = -1050 to trip the real evaluateDailyLossLimit('TEST-ACCT')
    const lossId = await seedSetup({ type: 'HARNESS_PRIOR_LOSS', stopLevel: 29990, entryLevel: 30000 });
    await query(`UPDATE active_setups SET trade_date = CURRENT_DATE, status = 'RESOLVED', origin_status = 'ACTIVE', broker_pnl = -1050, resolved_at = NOW() WHERE id = $1`, [lossId]);
    await query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, symbol, exchange, side, order_type, quantity, trade_account, status, filled_quantity, position_open)
                 VALUES ($1, 'ENTRY', $2, 'MNQZ26.CME', '', 'BUY', 'LIMIT', 1, 'TEST-ACCT', 'FILLED', 1, FALSE)`, [lossId, `E${lossId}`]);

    const r = await query(`
      INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level)
      VALUES (CURRENT_DATE, 'STOP_SWEEP_LONG', (NOW() AT TIME ZONE 'America/New_York') - interval '20 seconds',
              (NOW() AT TIME ZONE 'America/New_York') + interval '2 hours', 'ACTIVE', 'ACTIVE', 30000, 30000, 29990, 30020)
      RETURNING id
    `);
    const id = r.rows[0].id;
    ctx.fake.tradeAccount = 'TEST-ACCT';

    await sweepMod.sweepEntries(ctx.fake, {
      isOrderEligibleFn: async () => ({ eligible: true, reason: null }),
      eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
      entryFeedGateFn: async () => ({ ok: true }),
      checkEntryGatesFn: async () => ({ blocked: false }),
    });
    assert.equal((await rows(id, 'ENTRY')).length, 0, 'no ENTRY order placed');
    assert.equal(ctx.fake.sent.length, 0, 'nothing sent to broker');

    const afterSweep = (await query(`SELECT origin_status, status, suppression_reason, resolution, actual_pnl FROM active_setups WHERE id = $1`, [id])).rows[0];
    assert.deepEqual(afterSweep, { origin_status: 'SHADOW', status: 'ACTIVE', suppression_reason: 'GUARD_DLL', resolution: null, actual_pnl: null });
    const skipRows = await gates('SIERRA_ENTRY_SKIP');
    assert.equal(skipRows.length, 1);
    assert.match(skipRows[0].gate_reason, /daily loss limit:/);

    // Backdate past 3 min: autoResolveMissingOrders must NOT mark it NOT_FILLED
    await query(`UPDATE active_setups SET fired_at = (NOW() AT TIME ZONE 'America/New_York') - interval '10 minutes' WHERE id = $1`, [id]);
    const autoCount = await autoResolveMissingOrders(3);
    assert.equal(autoCount, 0, 'missing-order auto-resolve must leave converted row untouched');

    // Structural invalidation must NOT prematurely invalidate an origin_status='SHADOW' row
    const barTs = (await query(`SELECT ((NOW() AT TIME ZONE 'America/New_York') - interval '1 minute')::text AS ts`)).rows[0].ts;
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM acd_daily_log/i.test(sql)) return { rows: [{ or_high: 30050, or_low: 30000 }] };
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [{ ts: barTs, close: 29980, ib_high: 30050, ib_low: 30000 }] };
      if (/FROM level_prices/i.test(sql)) return { rows: [] };
      return realQuery(sql, params);
    });
    try {
      const invCount = await structurallyInvalidateSetups(null);
      assert.equal(invCount, 0, 'structurallyInvalidateSetups skips origin_status=SHADOW row');
    } finally {
      setQueryInterceptor(null);
    }

    // Normal price resolver bar-walks the converted row and records counterfactual P&L
    await withSyntheticBars([{ ts: barTs, open: 30001, high: 30025, low: 29999, close: 30021, bid_volume: 10, ask_volume: 20, mod: 600 }], async () => {
      const resolvedCount = await resolveSetupsByPrice(null);
      assert.equal(resolvedCount, 1);
    });
    const fin = (await query(`SELECT origin_status, status, suppression_reason, resolution, resolution_method, actual_pnl::float AS actual_pnl FROM active_setups WHERE id = $1`, [id])).rows[0];
    assert.deepEqual(fin, { origin_status: 'SHADOW', status: 'RESOLVED', suppression_reason: 'GUARD_DLL', resolution: 'TARGET_HIT', resolution_method: 'PRICE_CLEAN', actual_pnl: 38 });
    inv(ctx.fake);
  } finally {
    if (savedDll === undefined) delete process.env.DTC_DLL_LIMIT_USD;
    else process.env.DTC_DLL_LIMIT_USD = savedDll;
    if (savedGbx === undefined) delete process.env.DTC_GLOBEX_TRADE_ACCOUNT;
    else process.env.DTC_GLOBEX_TRADE_ACCOUNT = savedGbx;
  }
});

await scenario('J29 guard: a row WITH an order_placements ENTRY is never converted', async (ctx) => {
  const id = await enterAndFill(ctx, { side: 'BUY', entryPx: 30000, stopLevel: 29990 });
  await query(`UPDATE active_setups SET origin_status = 'ACTIVE', status = 'ACTIVE' WHERE id = $1`, [id]);
  const res = await sweepMod.convertGuardSkipToShadow({ id, setup_type: 'HARNESS_TEST' }, { suppressionReason: 'GUARD_DLL', skipReason: 'daily loss limit: test' });
  assert.equal(res.converted, false, 'row with ENTRY order must never convert');
  const row = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id = $1`, [id])).rows[0];
  assert.deepEqual(row, { origin_status: 'ACTIVE', status: 'ACTIVE', suppression_reason: null });
  assert.equal((await gates('SIERRA_ENTRY_SKIP')).length, 0);
  inv(ctx.fake);
});

await scenario('J29 event blackout: converted to SHADOW/GUARD_EVENT, never NOT_FILLED, resolved with P&L', async (ctx) => {
  const savedGbx = process.env.DTC_GLOBEX_TRADE_ACCOUNT;
  process.env.DTC_GLOBEX_TRADE_ACCOUNT = 'TEST-ACCT';
  try {
    const r = await query(`
      INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level)
      VALUES (CURRENT_DATE, 'OPEN_DRIVE_LONG', (NOW() AT TIME ZONE 'America/New_York') - interval '20 seconds',
              (NOW() AT TIME ZONE 'America/New_York') + interval '2 hours', 'ACTIVE', 'ACTIVE', 30000, 30000, 29990, 30020)
      RETURNING id
    `);
    const id = r.rows[0].id;
    ctx.fake.tradeAccount = 'TEST-ACCT';

    await sweepMod.sweepEntries(ctx.fake, {
      isOrderEligibleFn: async () => ({ eligible: true, reason: null }),
      evaluateDailyLossLimitFn: async () => ({ blocked: false, reason: 'within limit' }),
      eventBlackoutNowFn: async () => ({ blocked: true, wouldBlock: false, event: 'CPI', reason: 'scheduled CPI release 08:30 ET' }),
      entryFeedGateFn: async () => ({ ok: true }),
      checkEntryGatesFn: async () => ({ blocked: false }),
    });
    assert.equal((await rows(id, 'ENTRY')).length, 0);
    assert.equal(ctx.fake.sent.length, 0);

    const afterSweep = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id = $1`, [id])).rows[0];
    assert.deepEqual(afterSweep, { origin_status: 'SHADOW', status: 'ACTIVE', suppression_reason: 'GUARD_EVENT' });
    assert.match((await gates('SIERRA_ENTRY_SKIP'))[0].gate_reason, /event blackout:/);

    await query(`UPDATE active_setups SET fired_at = (NOW() AT TIME ZONE 'America/New_York') - interval '10 minutes' WHERE id = $1`, [id]);
    assert.equal(await autoResolveMissingOrders(3), 0);

    const barTs = (await query(`SELECT ((NOW() AT TIME ZONE 'America/New_York') - interval '1 minute')::text AS ts`)).rows[0].ts;
    await withSyntheticBars([{ ts: barTs, open: 29999, high: 30001, low: 29988, close: 29989, bid_volume: 20, ask_volume: 10, mod: 600 }], async () => {
      assert.equal(await resolveSetupsByPrice(null), 1);
    });
    const fin = (await query(`SELECT origin_status, status, suppression_reason, resolution, resolution_method, actual_pnl::float AS actual_pnl FROM active_setups WHERE id = $1`, [id])).rows[0];
    assert.deepEqual(fin, { origin_status: 'SHADOW', status: 'RESOLVED', suppression_reason: 'GUARD_EVENT', resolution: 'STOP_HIT', resolution_method: 'PRICE_CLEAN', actual_pnl: -22 });
    inv(ctx.fake);
  } finally {
    if (savedGbx === undefined) delete process.env.DTC_GLOBEX_TRADE_ACCOUNT;
    else process.env.DTC_GLOBEX_TRADE_ACCOUNT = savedGbx;
  }
});

await scenario('J29 tell guard-skip + A30 isolation: tell uses virtual result (never TELL_NO_FILL/PRIMARY_UNFILLED) and guard-skipped A30 fire stays out of broker-fill counts', async (ctx) => {
  const savedGbx = process.env.DTC_GLOBEX_TRADE_ACCOUNT;
  process.env.DTC_GLOBEX_TRADE_ACCOUNT = 'TEST-ACCT';
  try {
    const r = await query(`
      INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level)
      VALUES (CURRENT_DATE, 'AMT_TELL_LONG', (NOW() AT TIME ZONE 'America/New_York') - interval '20 seconds',
              (NOW() AT TIME ZONE 'America/New_York') + interval '2 hours', 'ACTIVE', 'ACTIVE', 30000, 30000, 29990, 35000)
      RETURNING id
    `);
    const tellId = r.rows[0].id;
    // Also seed an A30 stream fire (IB_HIGH_FADE_SHORT) blocked by DLL
    const a30 = await query(`
      INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level)
      VALUES (CURRENT_DATE, 'IB_HIGH_FADE_SHORT', (NOW() AT TIME ZONE 'America/New_York') - interval '20 seconds',
              (NOW() AT TIME ZONE 'America/New_York') + interval '2 hours', 'ACTIVE', 'ACTIVE', 30000, 30000, 30020, 29980)
      RETURNING id
    `);
    const a30Id = a30.rows[0].id;
    ctx.fake.tradeAccount = 'TEST-ACCT';

    await sweepMod.sweepEntries(ctx.fake, {
      isOrderEligibleFn: async () => ({ eligible: true, reason: null }),
      evaluateDailyLossLimitFn: async () => ({ blocked: true, reason: 'daily broker loss -1005.50 reached limit -1000' }),
      eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
      entryFeedGateFn: async () => ({ ok: true }),
      checkEntryGatesFn: async () => ({ blocked: false }),
    });

    await query(`UPDATE active_setups SET fired_at = (NOW() AT TIME ZONE 'America/New_York') - interval '10 minutes' WHERE id IN ($1, $2)`, [tellId, a30Id]);
    assert.equal(await autoResolveMissingOrders(3), 0, 'neither tell nor A30 guard-skip gets PRIMARY_UNFILLED');
    // Price resolver must NOT mark AMT_TELL_LONG PRIMARY_UNFILLED; with non-stop bars it leaves it for amtTellOrders
    const barTs = (await query(`SELECT ((NOW() AT TIME ZONE 'America/New_York') - interval '1 minute')::text AS ts`)).rows[0].ts;
    await withSyntheticBars([{ ts: barTs, open: 30001, high: 30010, low: 29995, close: 30005, bid_volume: 10, ask_volume: 10, mod: 600 }], async () => {
      await resolveSetupsByPrice(null);
    });
    const tellRow = (await query(`SELECT origin_status, status, suppression_reason, resolution FROM active_setups WHERE id = $1`, [tellId])).rows[0];
    assert.deepEqual(tellRow, { origin_status: 'SHADOW', status: 'ACTIVE', suppression_reason: 'GUARD_DLL', resolution: null });

    const dShadow = decideTellExit({ exit_reason: 'FADE', net_dollars: 152, entry_price: 30000, exit_points: 77, direction: 1 }, { entryFilled: false, avgFill: null, stopFilled: false, guardShadow: true });
    assert.deepEqual(dShadow, { resolution: 'TIME_EXPIRED', method: 'TELL_FADE', pnl: 152 });
    const dRealUnfilled = decideTellExit({ exit_reason: 'FADE', net_dollars: 152, entry_price: 30000, exit_points: 77, direction: 1 }, { entryFilled: false, avgFill: null, stopFilled: false, guardShadow: false });
    assert.deepEqual(dRealUnfilled, { resolution: 'NOT_FILLED', method: 'TELL_NO_FILL', pnl: null });

    // Resolve the A30 row via bar walk and verify simForwardTestSummary STREAM_SQL keeps it in shadowed and OUT of live / filled / resolved_filled / closed_without_fill
    await withSyntheticBars([{ ts: barTs, open: 30000, high: 30001, low: 29978, close: 29980, bid_volume: 10, ask_volume: 10, mod: 600 }], async () => {
      await resolveSetupsByPrice(null);
    });
    const a30Counts = (await query(`
      SELECT count(*)::int AS fires,
             count(*) FILTER (WHERE a.origin_status = 'ACTIVE')::int AS live,
             count(*) FILTER (WHERE a.origin_status = 'SHADOW')::int AS shadowed,
             count(*) FILTER (WHERE a.origin_status = 'ACTIVE' AND e.setup_id IS NOT NULL)::int AS filled,
             count(*) FILTER (WHERE a.origin_status = 'ACTIVE' AND e.setup_id IS NOT NULL AND a.status IN ('RESOLVED', 'EXPIRED'))::int AS resolved_filled,
             count(*) FILTER (WHERE a.origin_status = 'ACTIVE' AND e.setup_id IS NULL AND a.status IN ('RESOLVED', 'EXPIRED'))::int AS closed_without_fill
      FROM active_setups a
      LEFT JOIN (SELECT DISTINCT setup_id FROM order_placements WHERE purpose = 'ENTRY' AND status = 'FILLED') e ON e.setup_id = a.id
      WHERE a.setup_type = 'IB_HIGH_FADE_SHORT'
    `)).rows[0];
    assert.deepEqual(a30Counts, { fires: 1, live: 0, shadowed: 1, filled: 0, resolved_filled: 0, closed_without_fill: 0 });
    inv(ctx.fake);
  } finally {
    if (savedGbx === undefined) delete process.env.DTC_GLOBEX_TRADE_ACCOUNT;
    else process.env.DTC_GLOBEX_TRADE_ACCOUNT = savedGbx;
  }
});

// ---- ODTE_ORB (J77, hr-031 phase 2) ------------------------------------------------------------------------------------------------
const orbMod = await imp('server/services/odteOrbOrders.js');
const { expectedPriorTradingDate, _resetOdteOrbStateForTests, runOdteOrbOrdersOnce, expiresAtOf } = orbMod;

function makeHarnessIvRows(endDate = '2026-11-24', { flagged = true } = {}) {
  const rows = [];
  let d = endDate;
  for (let i = 0; i < 61; i++) {
    // newest row (i === 0) has highest ratio if flagged, lowest if unflagged
    const vix1d = i === 0 ? (flagged ? 22 : 12) : 16;
    rows.push({ trade_date: d, vix1d, vix: 20 });
    d = expectedPriorTradingDate(d);
  }
  return rows;
}

function makeHarnessOrBars(tradeDate, orLow = 25000, orHigh = 25050, contract = 'NQZ26') {
  const bars = [];
  for (let m = 30; m <= 59; m++) {
    bars.push({
      ts: `${tradeDate} 09:${String(m).padStart(2, '0')}:00`,
      contract,
      open: (orLow + orHigh) / 2,
      high: m === 30 ? orHigh : orHigh - 5,
      low: m === 30 ? orLow : orLow + 5,
      close: (orLow + orHigh) / 2,
    });
  }
  return bars;
}

async function withOrbEnv({ nowEt, ivRows, orBars, scanBars }, fn) {
  const savedSim = process.env.DTC_AUTO_REARM_SAFE;
  const savedAcct = process.env.DTC_SIM_TRADE_ACCOUNT;
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  process.env.DTC_SIM_TRADE_ACCOUNT = 'TEST-ACCT';
  _resetOdteOrbStateForTests({ nowEt });
  setQueryInterceptor(async (sql, params, realQuery) => {
    if (/FROM iv_daily_history/i.test(sql)) return { rows: ivRows };
    if (/FROM price_bars_primary/i.test(sql)) {
      if (/time '09:30'/.test(sql)) return { rows: orBars };
      if (/time '10:00'/.test(sql)) return { rows: scanBars };
      const last = scanBars[scanBars.length - 1] || orBars[orBars.length - 1];
      return { rows: last ? [last] : [] };
    }
    if (/FROM (acd_daily_log|event_calendar|trade_timeline_events|volatility_regime_history)/i.test(sql) || /INSERT INTO trade_timeline_events/i.test(sql)) return { rows: [] };
    if (/FROM active_setups[\s\S]*fired_at > \(NOW\(\)/i.test(sql)) {
      const patched = sql.replace(/fired_at > \(NOW\(\) AT TIME ZONE 'America\/New_York'\) - interval '[^']+'/i, 'TRUE');
      return realQuery(patched, params);
    }
    // Claude audit 2026-11-26: the stuck-ACTIVE check compares expires_at with the DB's REAL clock; scenarios pin 2026-11-25, so after 11-25 16:00 every
    // seeded row looked stuck and the service self-paused (ODTE_STUCK_ACTIVE). Neutralise only that clause in the harness; live code unchanged.
    if (/expires_at > \(NOW\(\) AT TIME ZONE 'America\/New_York'\)/.test(sql)) return realQuery(sql.replace(/\(?(?:[a-z]+\.)?expires_at IS NULL OR (?:[a-z]+\.)?expires_at > \(NOW\(\) AT TIME ZONE 'America\/New_York'\)\)?/gi, 'TRUE').replace(/(?:[a-z]+\.)?fired_at > NOW\(\) - make_interval\([^)]+\)/gi, '($1::int IS NOT NULL OR TRUE)'), params);
    if (/expires_at < NOW\(\)::timestamp - interval '3 minutes'/.test(sql)) return realQuery(sql.replace(/AND expires_at IS NOT NULL AND expires_at < NOW\(\)::timestamp - interval '3 minutes'/, 'AND FALSE'), params);
    // Claude 2026-11-26 (clock rot): sweepEntries' ACTIVE candidate query keeps rows fired within the last
    // ENTRY_LOOKBACK_MINUTES of the DB's REAL clock; these scenarios pin 2026-11-25, so once that date passed every
    // seeded row fell outside the window and no entry was placed (ODTE_ORB 1-4 passed 11-24, failed from 11-25 on).
    // Neutralise only that clause (keeps the $1 param bound); the "too old" visibility query is left as is. Live code unchanged.
    if (/FROM active_setups\s+WHERE origin_status = 'ACTIVE' AND status = 'ACTIVE'\s+AND fired_at > NOW\(\) - make_interval\(mins => \$1\)/.test(sql)) {
      return realQuery(sql.replace(/AND fired_at > NOW\(\) - make_interval\(mins => \$1\)/, 'AND ($1::int IS NOT NULL OR TRUE)'), params);
    }
    return realQuery(sql, params);
  });
  try {
    return await fn();
  } finally {
    setQueryInterceptor(null);
    _resetOdteOrbStateForTests(null);
    if (savedSim === undefined) delete process.env.DTC_AUTO_REARM_SAFE; else process.env.DTC_AUTO_REARM_SAFE = savedSim;
    if (savedAcct === undefined) delete process.env.DTC_SIM_TRADE_ACCOUNT; else process.env.DTC_SIM_TRADE_ACCOUNT = savedAcct;
  }
}

// Claude 2026-11-26 (clock rot): the fake broker stamps a fill with the REAL clock, and odteOrbOrders takes Try 1's stop
// time (order last_update_at) as the point after which Try 2 may break out. Scenarios pin 2026-11-25, so once that date
// passed the real stamp fell after every scripted bar and Try 2 never fired. Pin the stop fill to the scenario clock.
async function pinStopFillTime(setupId, ts) {
  await query(`UPDATE order_placements SET last_update_at = $2::timestamp WHERE setup_id = $1 AND purpose = 'STOP'`, [setupId, ts]);
}

async function sweepOrbEntries(fake) {
  await sweepMod.sweepEntries(fake, {
    isOrderEligibleFn: async () => ({ eligible: true, reason: null }),
    evaluateDailyLossLimitFn: async () => ({ blocked: false }),
    eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
    entryFeedGateFn: async () => ({ ok: true }),
    checkEntryGatesFn: async () => ({ blocked: false }),
  });
}

await scenario('ODTE_ORB 1: Try 1 stop -> Try 2 entry -> Try 3 never fires', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const tradeDate = '2026-11-25';
  const ivRows = makeHarnessIvRows('2026-11-24', { flagged: true });
  const orBars = makeHarnessOrBars(tradeDate, 25000, 25050);
  const scanBars = [{ ts: `${tradeDate} 10:05:00`, open: 25045, high: 25062, low: 25040, close: 25060 }];

  await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows, orBars, scanBars }, async () => {
    await runOdteOrbOrdersOnce();
    ctx.fake.lastPrice = 25060;
    await sweepOrbEntries(ctx.fake);
    await ctx.settle();
    const r1 = (await query(`SELECT id, setup_type, origin_status, stop_level::float FROM active_setups WHERE setup_type = 'ODTE_ORB_LONG'`)).rows[0];
    assert.ok(r1 && r1.origin_status === 'ACTIVE' && r1.stop_level === 25000);
    assert.equal((await rows(r1.id, 'STOP')).length, 1);
    inv(ctx.fake);

    // Fill Try 1 STOP at 25000 -> broker_pnl = -122
    ctx.fake.fillWorking(`S${r1.id}`, 25000, true);
    await ctx.settle();
    await pinStopFillTime(r1.id, `${tradeDate} 10:15:00`);
    await query(`UPDATE active_setups SET broker_pnl = -122 WHERE id = $1`, [r1.id]);

    // Try 2 breakout at 10:20 -> SHORT (-122 - 122 = -244 >= -500)
    scanBars.push({ ts: `${tradeDate} 10:20:00`, open: 25005, high: 25010, low: 24988, close: 24990 });
    _resetOdteOrbStateForTests({ nowEt: `${tradeDate} 10:21:10` });
    await runOdteOrbOrdersOnce();
    ctx.fake.lastPrice = 24990;
    await sweepOrbEntries(ctx.fake);
    await ctx.settle();
    const r2 = (await query(`SELECT id, setup_type, origin_status, stop_level::float FROM active_setups WHERE setup_type = 'ODTE_ORB_SHORT'`)).rows[0];
    assert.ok(r2 && r2.origin_status === 'ACTIVE' && r2.stop_level === 25050);
    inv(ctx.fake);

    // Stop Try 2 and verify Try 3 NEVER fires
    ctx.fake.fillWorking(`S${r2.id}`, 25050, true);
    await ctx.settle();
    await pinStopFillTime(r2.id, `${tradeDate} 10:30:00`);
    scanBars.push({ ts: `${tradeDate} 10:35:00`, open: 25045, high: 25065, low: 25040, close: 25062 });
    _resetOdteOrbStateForTests({ nowEt: `${tradeDate} 10:36:10` });
    await runOdteOrbOrdersOnce();
    const allRows = (await query(`SELECT id FROM active_setups WHERE setup_type LIKE 'ODTE_ORB_%'`)).rows;
    assert.equal(allRows.length, 2, 'Try 3 must never fire');
    inv(ctx.fake);
  });
});

await scenario('ODTE_ORB 2: $500 cap skip (SKIPPED_CAP) + wide OR > 249pt skips Try 1', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const tradeDate = '2026-11-25';
  const ivRows = makeHarnessIvRows('2026-11-24', { flagged: true });
  const orBars = makeHarnessOrBars(tradeDate, 25000, 25150);
  const scanBars = [{ ts: `${tradeDate} 10:05:00`, open: 25145, high: 25165, low: 25140, close: 25160 }];

  await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows, orBars, scanBars }, async () => {
    await runOdteOrbOrdersOnce();
    ctx.fake.lastPrice = 25160;
    await sweepOrbEntries(ctx.fake);
    await ctx.settle();
    const r1 = (await query(`SELECT id FROM active_setups WHERE setup_type = 'ODTE_ORB_LONG'`)).rows[0];
    ctx.fake.fillWorking(`S${r1.id}`, 25000, true);
    await ctx.settle();
    await pinStopFillTime(r1.id, `${tradeDate} 10:15:00`);
    await query(`UPDATE active_setups SET broker_pnl = -322 WHERE id = $1`, [r1.id]);

    scanBars.push({ ts: `${tradeDate} 10:20:00`, open: 25005, high: 25010, low: 24985, close: 24990 });
    _resetOdteOrbStateForTests({ nowEt: `${tradeDate} 10:21:10` });
    await runOdteOrbOrdersOnce();
    const r2 = (await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE setup_type = 'ODTE_ORB_SHORT'`)).rows[0];
    assert.deepEqual(r2, { origin_status: 'SHADOW', suppression_reason: 'SKIPPED_CAP' });
    assert.equal((await gates('ODTE_ORB_CAP_SKIP')).length, 1);
    inv(ctx.fake);
  });

  // Wide OR (260 pts -> $522 risk) skips Try 1 directly
  await resetHarnessTables(query);
  const sentBeforeWide = ctx.fake.sent.length;
  const wideOr = makeHarnessOrBars(tradeDate, 25000, 25260);
  const wideScan = [{ ts: `${tradeDate} 10:05:00`, open: 25255, high: 25275, low: 25250, close: 25270 }];
  await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows, orBars: wideOr, scanBars: wideScan }, async () => {
    await runOdteOrbOrdersOnce();
    const rWide = (await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE setup_type = 'ODTE_ORB_LONG'`)).rows[0];
    assert.deepEqual(rWide, { origin_status: 'SHADOW', suppression_reason: 'SKIPPED_CAP' });
    assert.equal(ctx.fake.sent.length, sentBeforeWide);
    inv(ctx.fake);
  });
});

await scenario('ODTE_ORB 3: timed exit at 15:55 ET (and early close 12:55 ET)', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  assert.equal(expiresAtOf('2026-11-27'), '2026-11-27 12:55:00', 'early close flatten 5 min before 13:00');
  const tradeDate = '2026-11-25';
  const ivRows = makeHarnessIvRows('2026-11-24', { flagged: true });
  const orBars = makeHarnessOrBars(tradeDate, 25000, 25050);
  const scanBars = [{ ts: `${tradeDate} 10:05:00`, open: 25045, high: 25062, low: 25040, close: 25060 }];

  await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows, orBars, scanBars }, async () => {
    await runOdteOrbOrdersOnce();
    ctx.fake.lastPrice = 25060;
    await sweepOrbEntries(ctx.fake);
    await ctx.settle();
    const r1 = (await query(`SELECT id FROM active_setups WHERE setup_type = 'ODTE_ORB_LONG'`)).rows[0];

    // Advance to 15:55:05 ET -> syncExits resolves TIME_EXPIRED / TIMEOUT_EXIT -> sweepExits flattens
    scanBars.push({ ts: `${tradeDate} 15:54:00`, open: 25080, high: 25090, low: 25075, close: 25085 });
    _resetOdteOrbStateForTests({ nowEt: `${tradeDate} 15:55:05` });
    await runOdteOrbOrdersOnce();
    const resRow = (await query(`SELECT status, resolution, resolution_method FROM active_setups WHERE id = $1`, [r1.id])).rows[0];
    assert.deepEqual(resRow, { status: 'RESOLVED', resolution: 'TIME_EXPIRED', resolution_method: 'TIMEOUT_EXIT' });
    ctx.fake.lastPrice = 25085;
    await sweepMod.sweepRealOrders(ctx.fake);
    await ctx.settle();
    const exits = await rows(r1.id, 'EXIT');
    assert.equal(exits.length, 1);
    assert.equal(exits[0].status, 'FILLED');
    inv(ctx.fake);
  });
});

await scenario('ODTE_ORB 4: restart mid-trade rebuilds state from DB with zero duplicates', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const tradeDate = '2026-11-25';
  const ivRows = makeHarnessIvRows('2026-11-24', { flagged: true });
  const orBars = makeHarnessOrBars(tradeDate, 25000, 25050);
  const scanBars = [{ ts: `${tradeDate} 10:05:00`, open: 25045, high: 25062, low: 25040, close: 25060 }];

  await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows, orBars, scanBars }, async () => {
    await runOdteOrbOrdersOnce();
    ctx.fake.lastPrice = 25060;
    await sweepOrbEntries(ctx.fake);
    await ctx.settle();
    const r1 = (await query(`SELECT id FROM active_setups WHERE setup_type = 'ODTE_ORB_LONG'`)).rows[0];
    const sentBefore = ctx.fake.sent.length;

    // Simulate process restart while Try 1 is open
    _resetOdteOrbStateForTests({ nowEt: `${tradeDate} 10:07:10` });
    await runOdteOrbOrdersOnce();
    assert.equal((await query(`SELECT id FROM active_setups WHERE setup_type LIKE 'ODTE_ORB_%'`)).rows.length, 1);
    assert.equal(ctx.fake.sent.length, sentBefore, 'zero duplicate orders after restart');

    // Fill STOP, restart again, and enter Try 2
    ctx.fake.fillWorking(`S${r1.id}`, 25000, true);
    await ctx.settle();
    await pinStopFillTime(r1.id, `${tradeDate} 10:15:00`);
    scanBars.push({ ts: `${tradeDate} 10:20:00`, open: 25005, high: 25010, low: 24988, close: 24990 });
    _resetOdteOrbStateForTests({ nowEt: `${tradeDate} 10:21:10` });
    await runOdteOrbOrdersOnce();
    ctx.fake.lastPrice = 24990;
    await sweepOrbEntries(ctx.fake);
    await ctx.settle();
    const r2 = (await query(`SELECT id, origin_status FROM active_setups WHERE setup_type = 'ODTE_ORB_SHORT'`)).rows[0];
    assert.equal(r2.origin_status, 'ACTIVE');
    inv(ctx.fake);
  });
});

await scenario('ODTE_ORB 5: missing VIX1D -> no trade + alarm/SERVER_ERROR; non-flagged -> SHADOW', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const tradeDate = '2026-11-25';
  const orBars = makeHarnessOrBars(tradeDate, 25000, 25050);
  const scanBars = [{ ts: `${tradeDate} 10:05:00`, open: 25045, high: 25062, low: 25040, close: 25060 }];

  // Missing 2026-11-24 row at 09:26 ET -> fail closed + alarm
  await withOrbEnv({ nowEt: `${tradeDate} 09:26:00`, ivRows: makeHarnessIvRows('2026-11-23', { flagged: true }), orBars, scanBars }, async () => {
    await runOdteOrbOrdersOnce();
    const alarms = (await query(`SELECT kind FROM amt_tell_alarms WHERE kind = 'ODTE_VIX1D_MISSING'`)).rows;
    assert.equal(alarms.length, 1);
    assert.equal((await query(`SELECT id FROM active_setups`)).rows.length, 0);
    assert.equal(ctx.fake.sent.length, 0);
    inv(ctx.fake);
  });

  // Non-flagged day -> SHADOW NON_FLAGGED_DAY, zero broker orders
  await resetHarnessTables(query);
  await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows: makeHarnessIvRows('2026-11-24', { flagged: false }), orBars, scanBars }, async () => {
    await runOdteOrbOrdersOnce();
    const row = (await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE setup_type = 'ODTE_ORB_LONG'`)).rows[0];
    assert.deepEqual(row, { origin_status: 'SHADOW', suppression_reason: 'NON_FLAGGED_DAY' });
    assert.equal(ctx.fake.sent.length, 0);
    inv(ctx.fake);
  });
});

await scenario('ODTE_ORB 6: opposite position open -> SHADOW OPPOSITE_POSITION_OPEN', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  await enterAndFill(ctx, { side: 'SELL', entryPx: 25050, stopLevel: 25070, type: 'AMT_TELL_SHORT' });
  const tradeDate = '2026-11-25';
  const ivRows = makeHarnessIvRows('2026-11-24', { flagged: true });
  const orBars = makeHarnessOrBars(tradeDate, 25000, 25050);
  const scanBars = [{ ts: `${tradeDate} 10:05:00`, open: 25045, high: 25062, low: 25040, close: 25060 }];
  const sentBefore = ctx.fake.sent.length;

  await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows, orBars, scanBars }, async () => {
    await runOdteOrbOrdersOnce();
    const row = (await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE setup_type = 'ODTE_ORB_LONG'`)).rows[0];
    assert.deepEqual(row, { origin_status: 'SHADOW', suppression_reason: 'OPPOSITE_POSITION_OPEN' });
    assert.equal(ctx.fake.sent.length, sentBefore, 'no broker order sent when opposite position open');
    inv(ctx.fake);
  });
});

// ---- ODTE regime gate (2026-11-29, Opus review S5): considerEntries with ODTE_EXPANSION_ONLY_GATE=true --------------------
async function withRegimeStub(answer, fn) {
  const efg = await imp('server/services/expansionFadeGate.js');
  const org = await imp('server/services/odteRegimeGate.js');
  efg._resetExpansionFadeGateForTests(); org._resetOdteRegimeGateForTests();
  const savedFetch = globalThis.fetch;
  const savedFlag = process.env.ODTE_EXPANSION_ONLY_GATE;
  let calls = 0;
  process.env.ODTE_EXPANSION_ONLY_GATE = 'true';
  globalThis.fetch = async (url, opts) => {
    if (String(url).includes('/regime?')) {
      calls++;
      if (answer === 'DOWN') throw new Error('connect ECONNREFUSED (harness sidecar down)');
      return { ok: true, json: async () => answer };
    }
    return savedFetch(url, opts);
  };
  try { await fn(() => calls); } finally {
    globalThis.fetch = savedFetch;
    if (savedFlag === undefined) delete process.env.ODTE_EXPANSION_ONLY_GATE; else process.env.ODTE_EXPANSION_ONLY_GATE = savedFlag;
    efg._resetExpansionFadeGateForTests(); org._resetOdteRegimeGateForTests();
  }
}

await scenario('ODTE_ORB 7: regime gate ON + BALANCE -> SHADOW GUARD_ODTE_BALANCE, 0 orders, 1 gated row, no new row next poll', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const tradeDate = '2026-11-25';
  const ivRows = makeHarnessIvRows('2026-11-24', { flagged: true });
  const orBars = makeHarnessOrBars(tradeDate, 25000, 25050);
  const scanBars = [{ ts: `${tradeDate} 10:05:00`, open: 25045, high: 25062, low: 25040, close: 25060 }];
  const sentBefore = ctx.fake.sent.length;
  await withRegimeStub({ ok: true, fresh: true, regime: 'BALANCE', sub: 'IN_PDVA_BALANCE', consec_above: 0, consec_below: 0 }, async (calls) => {
    await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows, orBars, scanBars }, async () => {
      await runOdteOrbOrdersOnce();
      ctx.fake.lastPrice = 25060;
      await sweepOrbEntries(ctx.fake);
      await ctx.settle();
      const r = (await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE setup_type LIKE 'ODTE_ORB_%'`)).rows;
      assert.deepEqual(r, [{ origin_status: 'SHADOW', suppression_reason: 'GUARD_ODTE_BALANCE' }]);
      assert.equal(ctx.fake.sent.length, sentBefore, 'no broker order for a BALANCE ODTE signal');
      assert.equal((await gates('ODTE_REGIME_GATE')).length, 1);
      assert.ok(calls() >= 1, 'the sidecar was asked');
      _resetOdteOrbStateForTests({ nowEt: `${tradeDate} 10:07:10` });
      await runOdteOrbOrdersOnce();
      assert.equal((await query(`SELECT id FROM active_setups WHERE setup_type LIKE 'ODTE_ORB_%'`)).rows.length, 1, 'refused Try 1 is not re-inserted');
      inv(ctx.fake);
    });
  });
});

await scenario('ODTE_ORB 9 (2026-12-05 Sim1 trade roster, prereg Amendment 4): roster ON + EXPANSION -> SHADOW GUARD_SIM1_ROSTER, 0 orders, counts as the try (no new row next poll); BALANCE keeps GUARD_ODTE_BALANCE', async (ctx) => withRosterOn(async () => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const tradeDate = '2026-11-25';
  const ivRows = makeHarnessIvRows('2026-11-24', { flagged: true });
  const orBars = makeHarnessOrBars(tradeDate, 25000, 25050);
  const scanBars = [{ ts: `${tradeDate} 10:05:00`, open: 25045, high: 25062, low: 25040, close: 25060 }];
  const sentBefore = ctx.fake.sent.length;
  await withRegimeStub({ ok: true, fresh: true, regime: 'EXPANSION', sub: 'ABOVE_PDVA', consec_above: 20, consec_below: 0 }, async () => {
    await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows, orBars, scanBars }, async () => {
      await runOdteOrbOrdersOnce();
      ctx.fake.lastPrice = 25060;
      await sweepOrbEntries(ctx.fake);
      await ctx.settle();
      assert.deepEqual((await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE setup_type LIKE 'ODTE_ORB_%'`)).rows, [{ origin_status: 'SHADOW', suppression_reason: 'GUARD_SIM1_ROSTER' }]);
      assert.equal(ctx.fake.sent.length, sentBefore, 'no broker order for an off-roster ODTE signal');
      _resetOdteOrbStateForTests({ nowEt: `${tradeDate} 10:07:10` });
      await runOdteOrbOrdersOnce();
      assert.equal((await query(`SELECT id FROM active_setups WHERE setup_type LIKE 'ODTE_ORB_%'`)).rows.length, 1, 'the roster-refused Try 1 is not re-inserted');
      inv(ctx.fake);
    });
  });
  await resetHarnessTables(query);
  await withRegimeStub({ ok: true, fresh: true, regime: 'BALANCE', sub: 'IN_PDVA_BALANCE', consec_above: 0, consec_below: 0 }, async () => {
    await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows, orBars, scanBars }, async () => {
      await runOdteOrbOrdersOnce();
      assert.deepEqual((await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE setup_type LIKE 'ODTE_ORB_%'`)).rows, [{ origin_status: 'SHADOW', suppression_reason: 'GUARD_ODTE_BALANCE' }], 'a BALANCE signal keeps the regime gate reason, so that gate keeps both arms of its own read');
    });
  });
}));

await scenario('ODTE_ORB 8: regime gate ON + sidecar DOWN -> waits while young, then FAIL-OPEN ACTIVE + order + FAIL_OPEN gated row', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const tradeDate = '2026-11-25';
  const ivRows = makeHarnessIvRows('2026-11-24', { flagged: true });
  const orBars = makeHarnessOrBars(tradeDate, 25000, 25050);
  const scanBars = [{ ts: `${tradeDate} 10:05:00`, open: 25045, high: 25062, low: 25040, close: 25060 }];
  await withRegimeStub('DOWN', async () => {
    await withOrbEnv({ nowEt: `${tradeDate} 10:06:10`, ivRows, orBars, scanBars }, async () => {
      await runOdteOrbOrdersOnce();   // signal 10 s old: retry later, insert nothing
      assert.equal((await query(`SELECT id FROM active_setups WHERE setup_type LIKE 'ODTE_ORB_%'`)).rows.length, 0, 'no row while retrying');
      const efg = await imp('server/services/expansionFadeGate.js');
      efg._resetExpansionFadeGateForTests();   // clear the 30 s breaker so the next poll asks again
      _resetOdteOrbStateForTests({ nowEt: `${tradeDate} 10:07:15` });   // 75 s old: past the 60 s retry window
      await runOdteOrbOrdersOnce();
      ctx.fake.lastPrice = 25060;
      await sweepOrbEntries(ctx.fake);
      await ctx.settle();
      const r = (await query(`SELECT id, origin_status FROM active_setups WHERE setup_type = 'ODTE_ORB_LONG'`)).rows;
      assert.equal(r.length, 1); assert.equal(r[0].origin_status, 'ACTIVE');
      assert.equal((await rows(r[0].id, 'ENTRY')).length, 1, 'fail-open sends the entry');
      assert.equal((await gates('ODTE_REGIME_GATE_FAIL_OPEN')).length, 1);
      inv(ctx.fake);
    });
  });
});

// ---- Sim1 Switch Gate (JOB J89, 2026-11-25) ---------------------------------------------------------------------------------
const swMod = await imp('server/services/sierraChart/sim1SwitchGate.js');
const eligMod = await imp('server/services/setupEligibility.js');
const fsNode = await import('node:fs');
const osNode = await import('node:os');
// Outside the switch-gate scenarios the gate still fails closed on fixture dates (for example 2026-12-24). Its alarm goes to a sandbox file,
// never to the real server-errors log: harness runs had written 11 false 'SIM1 switch gate fail-closed' lines there (2026-12-05 / 06).
const HARNESS_GATE_ERRORS = path.join(SANDBOX_DIR, 'server_errors_harness.log');
const gateAlarmsToSandbox = () => swMod.__setSim1SwitchConfigForTest({ serverErrorsPath: HARNESS_GATE_ERRORS });
gateAlarmsToSandbox();

async function withSwitchHarness({ sim1 = true, now = new Date('2026-11-25T15:30:00Z'), decisions = [], thresholds = null }, fn) {
  const savedSim = process.env.DTC_AUTO_REARM_SAFE;
  const savedGbx = process.env.DTC_GLOBEX_TRADE_ACCOUNT;
  if (sim1) process.env.DTC_AUTO_REARM_SAFE = 'true';
  else delete process.env.DTC_AUTO_REARM_SAFE;
  process.env.DTC_GLOBEX_TRADE_ACCOUNT = 'TEST-ACCT';

  const dir = fsNode.default.mkdtempSync(path.join(osNode.default.tmpdir(), 'harness-j89-'));
  const dPath = path.join(dir, 'decisions_by_direction.jsonl');
  const tPath = path.join(dir, 'sim1_switch_thresholds.json');
  const ePath = path.join(dir, 'server_errors.jsonl');

  if (decisions != null) {
    fsNode.default.writeFileSync(dPath, decisions.map((x) => JSON.stringify(x)).join('\n') + (decisions.length ? '\n' : ''));
  }
  if (thresholds != null) {
    fsNode.default.writeFileSync(tPath, JSON.stringify(thresholds));
  }

  swMod.__resetSim1SwitchForTest();
  swMod.__setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
  eligMod.__setLiveRosterForTest({ state: 'EMPTY', types: new Set(), runDate: '2026-11-25', ageDays: 0 });
  eligMod.__setSim1StepdownForTest([]);
  setQueryInterceptor(async (sql, params, realQuery) => {
    if (/FROM (performance_audit|setup_types)/i.test(sql)) return { rows: [] };
    if (/FROM active_setups[\s\S]*fired_at > NOW\(\) - make_interval/i.test(sql)) {
      const patched = sql.replace(/(?:[a-z]+\.)?fired_at > NOW\(\) - make_interval\([^)]+\)/gi, () => '($1::int IS NOT NULL OR TRUE)')
        // Claude audit 2026-11-26: the promotion query's expiry clause reads the DB's REAL clock while scenarios pin a fake clock; neutralise it here
        // (isPromotableShadowRow re-checks expires_at against the injected `now`, so expiry is still tested). Without this the J89 scenarios pass only before 2026-11-25 16:00.
        .replace(/\(?(?:[a-z]+\.)?expires_at IS NULL OR (?:[a-z]+\.)?expires_at > \(NOW\(\) AT TIME ZONE 'America\/New_York'\)\)?/gi, 'TRUE');
      return realQuery(patched, params);
    }
    return realQuery(sql, params);
  });

  try {
    return await fn({ now, dir, dPath, tPath, ePath });
  } finally {
    setQueryInterceptor(null);
    swMod.__resetSim1SwitchForTest();
    gateAlarmsToSandbox();
    eligMod.__resetSim1StepdownForTest();
    if (savedSim === undefined) delete process.env.DTC_AUTO_REARM_SAFE;
    else process.env.DTC_AUTO_REARM_SAFE = savedSim;
    if (savedGbx === undefined) delete process.env.DTC_GLOBEX_TRADE_ACCOUNT;
    else process.env.DTC_GLOBEX_TRADE_ACCOUNT = savedGbx;
    fsNode.default.rmSync(dir, { recursive: true, force: true });
  }
}

async function seedSwitchSetup({ setupType, originStatus = 'ACTIVE', status = originStatus, suppressionReason = null, stopLevel = 30030, entryLevel = 30000, t1Level = 29970, firedAt = '2026-11-25 10:20:00' }) {
  const r = await query(`
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, suppression_reason, is_cluster_primary, entry_zone_low, entry_zone_high, stop_level, t1_level, price_at_detection)
    VALUES ('2026-11-25', $1, $5::timestamp, '2026-11-25 16:00:00'::timestamp, $2, $3, $4, true, $6, $6, $7, $8, $6)
    RETURNING id
  `, [setupType, status, originStatus, suppressionReason, firedAt, entryLevel, stopLevel, t1Level]);
  return r.rows[0].id;
}

const DEFAULT_SWITCH_THR = {
  targetSession: '2026-11-25',
  pools: {
    'LEVEL|VALUE_FADE|RTH': { ro_p50_mfe_r: 0.45, ro_p33_dt_sec: 300, big_loss_usd: 150 },
    'MARKET_MECHANICS|RTH': { ro_p50_mfe_r: 0.45, ro_p33_dt_sec: 300, big_loss_usd: 150 },
  },
};

function runSwitchSweep(ctx, now) {
  return sweepMod.sweepEntries(ctx.fake, {
    evaluateDailyLossLimitFn: async () => ({ blocked: false, reason: 'within limit' }),
    eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
    entryFeedGateFn: async () => ({ ok: true }),
    checkEntryGatesFn: async () => ({ blocked: false }),
    now,
  });
}

await scenario('J89 1: benched unit ACTIVE row -> GUARD_SWITCH_BENCH SHADOW, no order', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const dec = [{ session_date: '2026-11-25', unit: 'OPEN_DRIVE|SHORT|RTH', state: 'BENCHED', rule: 'W5 C5 U7' }];
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    const id = await seedSwitchSetup({ setupType: 'OPEN_DRIVE_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    await runSwitchSweep(ctx, now);
    assert.equal((await rows(id, 'ENTRY')).length, 0, 'no ENTRY placed');
    assert.equal(ctx.fake.sent.length, 0, 'no broker order sent');
    const st = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [id])).rows[0];
    assert.deepEqual(st, { origin_status: 'SHADOW', status: 'ACTIVE', suppression_reason: 'GUARD_SWITCH_BENCH' });
    assert.ok((await gates('SIERRA_ENTRY_SKIP')).length >= 1 && (await gates('SIM1_SWITCH_GATE')).length >= 1);
    inv(ctx.fake);
  });
});

// 2026-12-05 fade log-only gate (setupEligibility.SIM1_FADE_LOG_ONLY, register row 316): scenarios that test OTHER mechanics with level-fade rows as fixtures
// (switch promotion, the early-close cutoff) run with the gate off; the scenario after J89 2 tests the gate itself.
const { SIM1_FADE_LOG_ONLY: FADE_GATE } = await import('../server/services/setupEligibility.js');
const withFadeGateOff = async (fn) => { const was = FADE_GATE.enabled; FADE_GATE.enabled = false; try { return await fn(); } finally { FADE_GATE.enabled = was; } };

await scenario('J89 2: ON unit SHADOW row -> promoted -> entry + one stop placed', async (ctx) => withFadeGateOff(async () => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const dec = [{ session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'ON', rule: 'W5 C5 U7' }];
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    const id = await seedSwitchSetup({ setupType: 'PD_VAH_FADE_SHORT', originStatus: 'SHADOW', status: 'SHADOW', suppressionReason: 'NOT_LIVE_ELIGIBLE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    await runSwitchSweep(ctx, now);
    await ctx.settle();
    const st = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [id])).rows[0];
    assert.deepEqual(st, { origin_status: 'ACTIVE', status: 'ACTIVE', suppression_reason: 'SWITCH_PROMOTED' });
    assert.equal((await rows(id, 'ENTRY')).length, 1, 'ENTRY order placed');
    ctx.fake.fillWorking(`E${id}`, 30000, true);
    await ctx.settle();
    assert.equal((await rows(id, 'STOP')).length, 1, 'one protective STOP placed');
    inv(ctx.fake);
  });
}));

await scenario('FADE LOG-ONLY (2026-12-05): an ON-unit SHADOW fade is not promoted, a native ACTIVE fade becomes SHADOW GUARD_FADE_LOG_ONLY, no order either way', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const dec = [{ session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'ON', rule: 'W5 C5 U7' }];
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    assert.equal(FADE_GATE.enabled, true, 'the gate is on by default');
    const sh = await seedSwitchSetup({ setupType: 'PD_VAH_FADE_SHORT', originStatus: 'SHADOW', status: 'SHADOW', suppressionReason: 'NOT_LIVE_ELIGIBLE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    const ac = await seedSwitchSetup({ setupType: 'OR5_HIGH_FADE_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970, firedAt: '2026-11-25 10:21:00' });
    await runSwitchSweep(ctx, now);
    await ctx.settle();
    const a = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [sh])).rows[0];
    assert.deepEqual(a, { origin_status: 'SHADOW', status: 'SHADOW', suppression_reason: 'NOT_LIVE_ELIGIBLE' }, 'the SHADOW fade row is left exactly as it was');
    const b = (await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id=$1`, [ac])).rows[0];
    assert.deepEqual(b, { origin_status: 'SHADOW', suppression_reason: 'GUARD_FADE_LOG_ONLY' }, 'the native ACTIVE fade row became a SHADOW row carrying the gate reason');
    assert.equal((await rows(sh, 'ENTRY')).length + (await rows(ac, 'ENTRY')).length, 0, 'no ENTRY order for either row');
    assert.equal(ctx.fake.sent.length, 0, 'no broker order sent');
    inv(ctx.fake);
  });
});

await scenario('SIM1 TRADE ROSTER 1 (2026-12-05, register row 319): an off-roster type never trades (a promotable ON-unit SHADOW row stays SHADOW; live rows of a switch-exempt forward-test type and of an ON-unit type become SHADOW GUARD_SIM1_ROSTER; a benched one keeps the bench reason); the same rows DO trade with the roster off; the real order gate refuses first', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT'; ctx.fake.lastPrice = 30000;
  const FL = 'RTH_FLUSH_SHORT', OD = 'OPEN_DRIVE_SHORT', BN = 'VWAP_RECLAIM_SHORT', FT = 'STOP_SWEEP_SHORT';   // all SHORT: an opposite live row would block the promotion on its own
  const dec = [FL, OD].map((t) => ({ session_date: '2026-11-25', unit: swMod.deriveSwitchUnit(t, true), state: 'ON', rule: 'W5 C5 U7' }))
    .concat([{ session_date: '2026-11-25', unit: swMod.deriveSwitchUnit(BN, true), state: 'BENCHED', rule: 'W5 C5 U7' }]);
  const fresh = async () => { await resetHarnessTables(query); ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.position = 0; };
  const sweep = (now) => sweepMod.sweepEntries(ctx.fake, {                       // isOrderEligibleFn is NOT injected: the real gate decides
    evaluateDailyLossLimitFn: async () => ({ blocked: false }), eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }), entryFeedGateFn: async () => ({ ok: true }),
    checkEntryGatesFn: async () => ({ blocked: false }), evaluateEntryDriftGuardFn: async () => ({ action: 'PLACE', reason: 'harness', r: 1, cut: 1.5 }), now,
  });
  const seedAll = async () => ({
    sh: await seedSwitchSetup({ setupType: FL, originStatus: 'SHADOW', status: 'SHADOW', suppressionReason: 'NOT_LIVE_ELIGIBLE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 }),
    ft: await seedSwitchSetup({ setupType: FT, originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970, firedAt: '2026-11-25 10:21:00' }),
    od: await seedSwitchSetup({ setupType: OD, originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970, firedAt: '2026-11-25 10:22:00' }),
    bn: await seedSwitchSetup({ setupType: BN, originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970, firedAt: '2026-11-25 10:23:00' }),
  });
  const state = async (id) => (await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id=$1`, [id])).rows[0];
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    // Control, roster OFF (the harness default): the same fixtures trade, so the roster checks below are not vacuous.
    assert.equal(TRADE_ROSTER.enabled, false);
    let id = await seedAll();
    await sweep(now); await ctx.settle();
    assert.equal((await rows(id.ft, 'ENTRY')).length, 1, 'roster off: the forward-test type gets its entry');
    assert.equal((await rows(id.od, 'ENTRY')).length, 1, 'roster off: the ON-unit live row gets its entry');
    assert.equal((await rows(id.sh, 'ENTRY')).length, 1, 'roster off: the ON-unit SHADOW row is promoted and gets its entry');
    assert.deepEqual(await state(id.bn), { origin_status: 'SHADOW', suppression_reason: 'GUARD_SWITCH_BENCH' }, 'roster off: the benched row is benched');
    await fresh();
    await withRosterOn(async () => {
      id = await seedAll();
      const sentBefore = ctx.fake.sent.length;
      await sweep(now); await ctx.settle();
      assert.deepEqual((await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [id.sh])).rows[0], { origin_status: 'SHADOW', status: 'SHADOW', suppression_reason: 'NOT_LIVE_ELIGIBLE' }, 'the SHADOW row is left exactly as it was (never promoted)');
      assert.deepEqual(await state(id.ft), { origin_status: 'SHADOW', suppression_reason: 'GUARD_SIM1_ROSTER' }, 'a live row of a switch-exempt forward-test type becomes a SHADOW row with the roster reason');
      assert.deepEqual(await state(id.od), { origin_status: 'SHADOW', suppression_reason: 'GUARD_SIM1_ROSTER' }, 'a live row of an ON-unit type becomes a SHADOW row with the roster reason');
      assert.deepEqual(await state(id.bn), { origin_status: 'SHADOW', suppression_reason: 'GUARD_SWITCH_BENCH' }, 'a benched row keeps the bench reason (the roster is the last block)');
      for (const k of ['sh', 'ft', 'od', 'bn']) assert.equal((await rows(id[k], 'ENTRY')).length, 0, `no ENTRY order for ${k}`);
      assert.equal(ctx.fake.sent.length, sentBefore, 'no broker order sent');
      assert.ok((await gates('SIM1_SWITCH_GATE')).some((g) => /ROSTER_LOG_ONLY/.test(g.gate_reason)), 'the refusal is on record');
      // The real order gate, kill switch ARMED: the roster refuses first; a roster type is not refused by it; off a simulated profile the roster says nothing.
      const { isOrderEligible } = await imp('server/services/sierraChart/orderEligibility.js');
      for (const t of [FT, OD, 'ODTE_ORB_LONG', 'AMT_TELL_SHORT', 'TRT_LONG', 'VWAP_MAGNET_SHORT', 'GLOBEX_VWAP_FADE_SHORT']) { const e = await isOrderEligible(t, null); assert.equal(e.eligible, false); assert.match(e.reason, /^GUARD_SIM1_ROSTER/, `${t}: ${e.reason}`); }
      for (const t of ['STRONG_OPEN_LONG', 'STRONG_OPEN_SHORT', 'BREAK_RUN_ON_LONG', 'BREAK_RUN_ON_SHORT', 'BREAK_RUN_IB_LONG', 'BREAK_RUN_IB_SHORT', 'GRIND_UP_LONG', 'VOL_CONTROL_CLOSE_LONG', 'VOL_CONTROL_CLOSE_SHORT', 'VOL_CONTROL_CLOSE_MES_LONG', 'VOL_CONTROL_CLOSE_MES_SHORT']) { const e = await isOrderEligible(t, null); assert.equal(e.eligible, true, `${t} is on the roster: ${e.reason}`); }
      const saved = process.env.DTC_AUTO_REARM_SAFE; delete process.env.DTC_AUTO_REARM_SAFE;
      try { const e = await isOrderEligible(FT, null); assert.ok(!/GUARD_SIM1_ROSTER/.test(String(e.reason)), 'off a simulated profile the roster does nothing'); } finally { process.env.DTC_AUTO_REARM_SAFE = saved; }
      inv(ctx.fake);
    });
  });
});

await scenario('SIM1 TRADE ROSTER 2: a roster type still trades with the roster on (BREAK_RUN_ON_SHORT live row: entry + exactly one stop); the Globex VWAP fade short, off the roster since its read on 2026-12-06, is logged and not ordered; row creation: an off-roster forward-test or market-mechanics type is no longer exempt from the empty live roster, a roster type still is', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT'; ctx.fake.lastPrice = 30000;
  await withSwitchHarness({ decisions: [], thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => withRosterOn(async () => {
    const gone = await seedSwitchSetup({ setupType: 'GLOBEX_VWAP_FADE_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    await sweepMod.sweepEntries(ctx.fake, { evaluateDailyLossLimitFn: async () => ({ blocked: false }), eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }), entryFeedGateFn: async () => ({ ok: true }), checkEntryGatesFn: async () => ({ blocked: false }), now });
    await ctx.settle();
    const g = (await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id=$1`, [gone])).rows[0];
    // The fade short is no longer switch-exempt (it left the forward test on its read, 2026-12-06). With no decision rows in this scenario the unavailable switch holds it first;
    // while it was exempt it skipped the switch and got its entry here. With an ON decision the roster refuses it (GUARD_SIM1_ROSTER: scenario 1 above and the order gate check).
    assert.deepEqual(g, { origin_status: 'SHADOW', suppression_reason: 'GUARD_SWITCH_UNAVAILABLE' }, 'the fade short is turned into a log row by the switch it is no longer exempt from');
    assert.equal((await rows(gone, 'ENTRY')).length, 0, 'no order for the fade short');
    const id = await seedSwitchSetup({ setupType: 'BREAK_RUN_ON_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    await sweepMod.sweepEntries(ctx.fake, { evaluateDailyLossLimitFn: async () => ({ blocked: false }), eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }), entryFeedGateFn: async () => ({ ok: true }), checkEntryGatesFn: async () => ({ blocked: false }), now });
    await ctx.settle();
    assert.deepEqual((await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [id])).rows[0], { origin_status: 'ACTIVE', status: 'ACTIVE', suppression_reason: null }, 'the roster type is untouched');
    const ent = await rows(id, 'ENTRY'); assert.equal(ent.length, 1, 'one entry'); assert.equal(ent[0].side, 'SELL');
    await ctx.settle();                                                          // a market entry (BREAK_RUN_ is collar-exempt): the fake fills it at once, so there is no working order to fill by hand
    assert.equal((await rows(id, 'STOP')).length, 1, 'exactly one stop after the fill');
    inv(ctx.fake);
    // Row creation (the stop sweep and the open drive used to be written live through these two exemptions).
    assert.equal(eligMod.isSimForwardTest('GLOBEX_VWAP_FADE_SHORT'), false); assert.equal((await eligMod.checkLiveRoster('GLOBEX_VWAP_FADE_SHORT')).blocked, true); assert.equal(eligMod.SIM_FORWARD_TEST.has('GLOBEX_VWAP_FADE_SHORT'), false, 'its read is done: it left the map');
    for (const t of ['STOP_SWEEP_LONG', 'STOP_SWEEP_SHORT', 'OPEN_DRIVE_LONG', 'IB_HIGH_FADE_SHORT', 'FLOOR_R1_FADE_SHORT_OVERNIGHT', 'PD_LOW_FADE_SHORT']) {
      assert.equal(eligMod.isSimForwardTest(t), false, `${t} no longer trades as a forward test`); assert.equal(eligMod.isMarketMechanicsSimExempt(t), false, `${t} not exempt as market mechanics`);
      assert.equal((await eligMod.checkLiveRoster(t)).blocked, true, `${t} is written SHADOW (empty live roster)`); assert.equal(eligMod.SIM_FORWARD_TEST.has(t), true, `${t} stays in the map, so its result stays hidden`);
    }
    for (const t of ['OPEN_DRIVE_SHORT', 'OPENING_DRIVE_15MIN_SHORT', 'RTH_FLUSH_LONG']) assert.equal(eligMod.isMarketMechanicsSimExempt(t), false, `${t} not exempt as market mechanics`);
    TRADE_ROSTER.enabled = false;
    try { assert.equal(eligMod.isSimForwardTest('STOP_SWEEP_LONG'), true, 'kill switch: back to the old behaviour'); assert.equal(eligMod.isMarketMechanicsSimExempt('OPEN_DRIVE_SHORT'), true); } finally { TRADE_ROSTER.enabled = true; }
  }));
});

await scenario('J89 3: 2 closed losses in unit -> next fire GUARD_SWITCH_OFFDAY', async (ctx) => withFadeGateOff(async () => {   // fade fixtures: gate off so the named mechanism is what runs (review 2026-12-05)
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const dec = [{ session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'ON', rule: 'W5 C5 U7' }];
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    // Seed 2 FAIR-FIGHT resolved taken trades (mfe_points=20/30=0.67 >= 0.45 so not RUN_OVER, -62 <= 150 not big loss)
    for (const [k, type] of [[1, 'PD_VAH_FADE_SHORT'], [2, 'OR5_HIGH_FADE_SHORT']]) {
      const lr = await query(`
        INSERT INTO active_setups (trade_date, setup_type, fired_at, resolved_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, price_at_detection, mfe_points, resolution, broker_pnl)
        VALUES ('2026-11-25', $1, '2026-11-25 10:00:00'::timestamp + ($2 * interval '5 minutes'), '2026-11-25 10:03:00'::timestamp + ($2 * interval '5 minutes'), '2026-11-25 16:00:00', 'RESOLVED', 'ACTIVE', 30000, 30000, 30030, 29970, 30000, 20, 'STOP_HIT', -62)
        RETURNING id
      `, [type, k]);
      const lid = lr.rows[0].id;
      await query(`
        INSERT INTO order_placements (setup_id, purpose, client_order_id, symbol, exchange, side, order_type, quantity, trade_account, status, filled_quantity, position_open, submitted_at)
        VALUES ($1, 'ENTRY', $2, 'MNQZ26.CME', '', 'SELL', 'LIMIT', 1, 'TEST-ACCT', 'FILLED', 1, FALSE, '2026-11-25 10:00:01'::timestamp + ($3 * interval '5 minutes'))
      `, [lid, `E${lid}`, k]);
    }

    const activeId = await seedSwitchSetup({ setupType: 'PD_POC_FADE_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    const shadowId = await seedSwitchSetup({ setupType: 'IB_MID_FADE_SHORT', originStatus: 'SHADOW', status: 'SHADOW', suppressionReason: 'NOT_LIVE_ELIGIBLE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    await runSwitchSweep(ctx, now);
    assert.equal(ctx.fake.sent.length, 0, 'no broker orders after 2 unit losses');
    const rA = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [activeId])).rows[0];
    const rS = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [shadowId])).rows[0];
    assert.deepEqual(rA, { origin_status: 'SHADOW', status: 'ACTIVE', suppression_reason: 'GUARD_SWITCH_OFFDAY' });
    assert.deepEqual(rS, { origin_status: 'SHADOW', status: 'SHADOW', suppression_reason: 'NOT_LIVE_ELIGIBLE' });
    inv(ctx.fake);
  });
}));

await scenario('J89 4: A30 / ODTE_ORB / AMT_TELL / VACUUM_EXP untouched by switch (even with BENCHED / missing decisions)', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  ctx.fake.lastPrice = 30000;
  // Deliberately BENCHED decisions for every unit: exempt setups must still be untouched.
  const dec = [
    { session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'BENCHED', rule: 'W5 C5 U7' },
    { session_date: '2026-11-25', unit: 'ODTE_ORB|LONG|RTH', state: 'BENCHED', rule: 'W5 C5 U7' },
    { session_date: '2026-11-25', unit: 'AMT_TELL|LONG|RTH', state: 'BENCHED', rule: 'W5 C5 U7' },
    { session_date: '2026-11-25', unit: 'VACUUM_EXP|SHORT|RTH', state: 'BENCHED', rule: 'W5 C5 U7' },
  ];
  const sweepExempt = (now) => sweepMod.sweepEntries(ctx.fake, {
    isOrderEligibleFn: async (st) => ({ eligible: st !== 'VACUUM_EXP_SHORT', reason: null }),
    evaluateDailyLossLimitFn: async () => ({ blocked: false }),
    eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
    entryFeedGateFn: async () => ({ ok: true }),
    checkEntryGatesFn: async () => ({ blocked: false }),
    evaluateEntryDriftGuardFn: async () => ({ action: 'PLACE', reason: 'harness', r: 1, cut: 1.5 }),
    now,
  });
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    // 4a: A30 ACTIVE + VACUUM_EXP SHADOW
    const a30Id = await seedSwitchSetup({ setupType: 'IB_HIGH_FADE_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    const vacShadowId = await seedSwitchSetup({ setupType: 'VACUUM_EXP_SHORT', originStatus: 'SHADOW', status: 'SHADOW', suppressionReason: 'NOT_LIVE_ELIGIBLE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    await sweepExempt(now);
    await ctx.settle();
    assert.deepEqual((await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id=$1`, [a30Id])).rows[0], { origin_status: 'ACTIVE', suppression_reason: null });
    assert.equal((await rows(a30Id, 'ENTRY')).length, 1, 'A30 ACTIVE placed ENTRY');
    assert.deepEqual((await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [vacShadowId])).rows[0], { origin_status: 'SHADOW', status: 'SHADOW', suppression_reason: 'NOT_LIVE_ELIGIBLE' }, 'VACUUM_EXP SHADOW never promoted');
    assert.equal((await rows(vacShadowId, 'ENTRY')).length, 0);
    inv(ctx.fake);

    // 4b: ODTE_ORB ACTIVE (fresh slot)
    await resetHarnessTables(query);
    ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.position = 0;
    const orbId = await seedSwitchSetup({ setupType: 'ODTE_ORB_LONG', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 29970, entryLevel: 30000, t1Level: 30050 });
    await sweepExempt(now);
    await ctx.settle();
    assert.deepEqual((await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id=$1`, [orbId])).rows[0], { origin_status: 'ACTIVE', suppression_reason: null });
    assert.equal((await rows(orbId, 'ENTRY')).length, 1, 'ODTE_ORB ACTIVE placed ENTRY');
    assert.equal((await rows(orbId, 'STOP')).length, 1, 'ODTE_ORB placed STOP');
    inv(ctx.fake);

    // 4c: AMT_TELL ACTIVE (fresh slot)
    await resetHarnessTables(query);
    ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.position = 0;
    const tellId = await seedSwitchSetup({ setupType: 'AMT_TELL_LONG', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 29970, entryLevel: 30000, t1Level: 35000 });
    await sweepExempt(now);
    await ctx.settle();
    assert.deepEqual((await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id=$1`, [tellId])).rows[0], { origin_status: 'ACTIVE', suppression_reason: null });
    assert.equal((await rows(tellId, 'ENTRY')).length, 1, 'AMT_TELL ACTIVE placed ENTRY');
    assert.equal((await rows(tellId, 'STOP')).length, 1, 'AMT_TELL placed STOP');
    inv(ctx.fake);
  });
});

await scenario('OPEN_HALF_HOUR (2026-12-05, register row 304): Sim1 only. On a simulated profile the REAL order gate lets the ACTIVE row through with the roster EMPTY and every unit BENCHED: market entry + exactly one stop; a resolved row (target / 11:59 timeout) is flattened, no stop left, slot free. Off a simulated profile: no order', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  ctx.fake.lastPrice = 27500;
  const dec = [{ session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'BENCHED', rule: 'W5 C5 U7' }];
  const sweep = (now) => sweepMod.sweepEntries(ctx.fake, {                       // isOrderEligibleFn is NOT injected: the real gate decides
    evaluateDailyLossLimitFn: async () => ({ blocked: false }),
    eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
    entryFeedGateFn: async () => ({ ok: true }),
    checkEntryGatesFn: async () => ({ blocked: false }),
    evaluateEntryDriftGuardFn: async () => ({ action: 'SKIP', reason: 'the drift guard must not apply to this type', r: 9, cut: 1 }),
    now,
  });
  const fresh = async () => { await resetHarnessTables(query); ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.position = 0; };
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    for (const [type, stop, t1, side, resolution, method] of [['STRONG_OPEN_LONG', 27254.25, 27745.75, 'SELL', 'TARGET_HIT', 'PRICE_CLEAN'], ['STRONG_OPEN_SHORT', 27745.75, 27254.25, 'BUY', 'TIME_EXPIRED', 'TIMEOUT_EXIT'],
      ['BREAK_RUN_ON_LONG', 27475.25, 27599, 'SELL', 'TARGET_HIT', 'PRICE_CLEAN'], ['BREAK_RUN_IB_SHORT', 27524.75, 27401, 'BUY', 'TIME_EXPIRED', 'TIMEOUT_EXIT'],   // BREAK_RUN_ (2026-12-05, register row 328): the same order path
      ['GRIND_UP_LONG', 27100, 32500, 'SELL', 'TIME_EXPIRED', 'TIMEOUT_EXIT'], ['GRIND_UP_LONG', 27100, 32500, 'SELL', 'STOP_HIT', 'PRICE_CLEAN'],   // GRIND_UP_ (2026-12-06, register row 336): the Sim1 trial, same path; far 4 U stop, placeholder target, out at the 15:55 timeout or on the stop
      ['VOL_CONTROL_CLOSE_LONG', 27368, 28380, 'SELL', 'TIME_EXPIRED', 'TIMEOUT_EXIT'], ['VOL_CONTROL_CLOSE_SHORT', 27632, 26620, 'BUY', 'STOP_HIT', 'PRICE_CLEAN']]) {   // VOL_CONTROL_CLOSE_ (2026-12-08, register row 400): same path; 0.15 ADR20 stop, 1.0 ADR20 far target, out at 16:00 timeout or on stop

      await fresh();
      const id = await seedSwitchSetup({ setupType: type, originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: stop, entryLevel: 27500, t1Level: t1, firedAt: '2026-11-25 09:59:00' });
      await sweep(now); await ctx.settle();
      assert.deepEqual((await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [id])).rows[0], { origin_status: 'ACTIVE', status: 'ACTIVE', suppression_reason: null }, `${type} untouched by the switch`);
      const ent = (await query(`SELECT order_type, status, side, quantity FROM order_placements WHERE setup_id=$1 AND purpose='ENTRY'`, [id])).rows;
      assert.equal(ent.length, 1, `${type} placed ONE entry`); assert.equal(ent[0].status, 'FILLED'); assert.equal(Number(ent[0].quantity), 1); assert.equal(ent[0].side, side === 'SELL' ? 'BUY' : 'SELL');
      assert.match(String(ent[0].order_type), /MARKET|^1$/, `${type} enters at market, not at a resting limit (got ${ent[0].order_type})`);
      const stops = await rows(id, 'STOP');
      assert.equal(stops.length, 1, `${type} exactly one stop`); assert.equal(stops[0].side, side); assert.equal(stops[0].price1, stop); assert.equal(stops[0].quantity, 1);
      inv(ctx.fake);
      await query(`UPDATE active_setups SET status='RESOLVED', resolution=$2, resolution_method=$3, resolved_at=now() WHERE id=$1`, [id, resolution, method]);   // as resolveSetups.js does on the target touch / at 11:59
      await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
      assert.equal(ctx.fake.position, 0, `${type} flat after ${resolution}`); assert.equal(ctx.fake.workingStops().length, 0, 'no stop left resting');
      assert.equal((await rows(id, 'EXIT'))[0].status, 'FILLED'); assert.equal((await rows(id, 'ENTRY'))[0].position_open, false);
      await sweepMod.sweepExits(ctx.fake); await ctx.settle();
      assert.equal((await rows(id, 'EXIT')).length, 1, 'no second exit on the next poll');
      inv(ctx.fake);
    }
  });
  await withSwitchHarness({ sim1: false, decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await fresh();
    const id = await seedSwitchSetup({ setupType: 'STRONG_OPEN_LONG', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 27254.25, entryLevel: 27500, t1Level: 27745.75, firedAt: '2026-11-25 09:59:00' });
    await sweep(now); await ctx.settle();
    assert.equal((await rows(id, 'ENTRY')).length, 0, 'off a simulated profile the order gate refuses it');
    assert.equal(ctx.fake.sent.length, 0); assert.equal(ctx.fake.position, 0);
    assert.ok((await gates('SIERRA_ENTRY_SKIP')).some((g) => /Sim1-only forward test/.test(g.gate_reason)), 'the refusal is on record with its reason');
    inv(ctx.fake);
    await fresh();                                                                                // GRIND_UP_ (2026-12-06, register row 336): the trial is refused off a simulated profile too
    const gid = await seedSwitchSetup({ setupType: 'GRIND_UP_LONG', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 27100, entryLevel: 27500, t1Level: 32500, firedAt: '2026-11-25 11:05:00' });
    await sweep(now); await ctx.settle();
    assert.equal((await rows(gid, 'ENTRY')).length, 0, 'GRIND_UP_LONG: off a simulated profile the order gate refuses it');
    assert.equal(ctx.fake.sent.length, 0); assert.equal(ctx.fake.position, 0);
    assert.ok((await gates('SIERRA_ENTRY_SKIP')).some((g) => /Sim1-only trial/.test(g.gate_reason)), 'the grind-up refusal is on record with its reason');
    inv(ctx.fake);
    await fresh();                                                                                // VOL_CONTROL_CLOSE_ (2026-12-08, register row 400): refused off a simulated profile too (NQ + MES)
    for (const [st, s, e, t1] of [['VOL_CONTROL_CLOSE_SHORT', 27632, 27500, 26620], ['VOL_CONTROL_CLOSE_MES_LONG', 7227.5, 7250, 7400]]) {
      const vid = await seedSwitchSetup({ setupType: st, originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: s, entryLevel: e, t1Level: t1, firedAt: '2026-11-25 15:50:00' });
      await sweep(now); await ctx.settle();
      assert.equal((await rows(vid, 'ENTRY')).length, 0, `${st}: off a simulated profile the order gate refuses it`);
      assert.equal(ctx.fake.sent.length, 0); assert.equal(ctx.fake.position, 0);
      assert.ok((await gates('SIERRA_ENTRY_SKIP')).some((g) => /volControlCloseOrders\.js/.test(g.gate_reason)), `${st}: the refusal is on record with its reason`);
      inv(ctx.fake);
    }
  });
});

await scenario('J89 5: evaluator profile (DTC_AUTO_REARM_SAFE unset) -> no promotion at all', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const dec = [{ session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'ON', rule: 'W5 C5 U7' }];
  await withSwitchHarness({ sim1: false, decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    const id = await seedSwitchSetup({ setupType: 'PD_VAH_FADE_SHORT', originStatus: 'SHADOW', status: 'SHADOW', suppressionReason: 'NOT_LIVE_ELIGIBLE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    await runSwitchSweep(ctx, now);
    const st = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [id])).rows[0];
    assert.deepEqual(st, { origin_status: 'SHADOW', status: 'SHADOW', suppression_reason: 'NOT_LIVE_ELIGIBLE' });
    assert.equal(ctx.fake.sent.length, 0);
    inv(ctx.fake);
  });
});

await scenario('J89 6: stale decisions file -> nothing promoted, ACTIVE closed, alarm written once', async (ctx) => withFadeGateOff(async () => {   // fade fixtures: gate off so the named mechanism is what runs (review 2026-12-05)
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const staleDec = [{ session_date: '2026-11-24', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'ON', rule: 'W5 C5 U7' }];
  await withSwitchHarness({ decisions: staleDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now, ePath }) => {
    const shadowId = await seedSwitchSetup({ setupType: 'PD_VAH_FADE_SHORT', originStatus: 'SHADOW', status: 'SHADOW', suppressionReason: 'NOT_LIVE_ELIGIBLE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    const activeId = await seedSwitchSetup({ setupType: 'OPEN_DRIVE_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    await runSwitchSweep(ctx, now);
    await runSwitchSweep(ctx, now); // repeat sweep to verify single alarm per session
    const rS = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [shadowId])).rows[0];
    const rA = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id=$1`, [activeId])).rows[0];
    assert.deepEqual(rS, { origin_status: 'SHADOW', status: 'SHADOW', suppression_reason: 'NOT_LIVE_ELIGIBLE' });
    assert.deepEqual(rA, { origin_status: 'SHADOW', status: 'ACTIVE', suppression_reason: 'GUARD_SWITCH_UNAVAILABLE' });
    assert.equal(ctx.fake.sent.length, 0);
    const lines = fsNode.default.readFileSync(ePath, 'utf8').trim().split('\n').filter(Boolean);
    assert.equal(lines.length, 1, 'SERVER_ERROR written once per session across repeated sweeps');
    inv(ctx.fake);
  });
}));

await scenario('J89 7: review fixes — broker-closed STOP counts for OFFDAY, expired SHADOW skipped, opposite-dir ACTIVE blocks SHADOW promotion', async (ctx) => withFadeGateOff(async () => {   // fade fixtures: gate off so the named mechanism is what runs (review 2026-12-05)
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const dec = [
    { session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'ON', rule: 'W5 C5 U7' },
    { session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|LONG|RTH', state: 'ON', rule: 'W5 C5 U7' },
  ];
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    // Seed 1 resolved loss + 1 broker-closed STOP loss whose active_setups row is still status='ACTIVE' (resolved_at IS NULL)
    const lr1 = await query(`
      INSERT INTO active_setups (trade_date, setup_type, fired_at, resolved_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, price_at_detection, mfe_points, resolution, broker_pnl)
      VALUES ('2026-11-25', 'PD_VAH_FADE_SHORT', '2026-11-25 10:00:00', '2026-11-25 10:03:00', '2026-11-25 16:00:00', 'RESOLVED', 'ACTIVE', 30000, 30000, 30030, 29970, 30000, 20, 'STOP_HIT', -62)
      RETURNING id
    `);
    await query(`
      INSERT INTO order_placements (setup_id, purpose, client_order_id, symbol, exchange, side, order_type, quantity, trade_account, status, filled_quantity, position_open, submitted_at)
      VALUES ($1, 'ENTRY', $2, 'MNQZ26.CME', '', 'SELL', 'LIMIT', 1, 'TEST-ACCT', 'FILLED', 1, FALSE, '2026-11-25 10:00:01')
    `, [lr1.rows[0].id, `E${lr1.rows[0].id}`]);

    const lr2 = await query(`
      INSERT INTO active_setups (trade_date, setup_type, fired_at, resolved_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, price_at_detection, broker_pnl)
      VALUES ('2026-11-25', 'OR5_HIGH_FADE_SHORT', '2026-11-25 10:05:00', NULL, '2026-11-25 16:00:00', 'ACTIVE', 'ACTIVE', 30000, 30000, 30030, 29970, 30000, -62)
      RETURNING id
    `);
    const lid2 = lr2.rows[0].id;
    await query(`
      INSERT INTO order_placements (setup_id, purpose, client_order_id, symbol, exchange, side, order_type, quantity, trade_account, status, filled_quantity, position_open, submitted_at)
      VALUES ($1, 'ENTRY', $2, 'MNQZ26.CME', '', 'SELL', 'LIMIT', 1, 'TEST-ACCT', 'FILLED', 1, FALSE, '2026-11-25 10:05:01'),
             ($1, 'STOP', $3, 'MNQZ26.CME', '', 'BUY', 'STOP', 1, 'TEST-ACCT', 'FILLED', 1, FALSE, '2026-11-25 10:05:02')
    `, [lid2, `E${lid2}`, `S${lid2}`]);
    await query(`UPDATE order_placements SET last_update_at = '2026-11-25 10:08:00'::timestamp WHERE setup_id = $1 AND purpose = 'STOP'`, [lid2]);

    // 7a: 3rd SHORT fire -> blocked by OFF_DAY because broker-closed STOP counted
    const shortId = await seedSwitchSetup({ setupType: 'PD_POC_FADE_SHORT', originStatus: 'SHADOW', status: 'SHADOW', suppressionReason: 'NOT_LIVE_ELIGIBLE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    // 7b: LONG SHADOW fire whose expires_at is already <= now -> must stay SHADOW
    const expRes = await query(`
      INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, suppression_reason, is_cluster_primary, entry_zone_low, entry_zone_high, stop_level, t1_level, price_at_detection)
      VALUES ('2026-11-25', 'PD_VAL_FADE_LONG', '2026-11-25 10:20:00', '2026-11-25 10:21:00', 'SHADOW', 'SHADOW', 'NOT_LIVE_ELIGIBLE', true, 30000, 30000, 29970, 30030, 30000)
      RETURNING id
    `);
    const expId = expRes.rows[0].id;
    // 7c: Unfilled ACTIVE SHORT (exempt A30) blocks opposite-direction LONG SHADOW via isOppositeDirectionOpen
    await seedSwitchSetup({ setupType: 'IB_HIGH_FADE_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    const oppLongId = await seedSwitchSetup({ setupType: 'OR5_LOW_FADE_LONG', originStatus: 'SHADOW', status: 'SHADOW', suppressionReason: 'NOT_LIVE_ELIGIBLE', stopLevel: 29970, entryLevel: 30000, t1Level: 30030 });

    await sweepMod.sweepEntries(ctx.fake, {
      isOrderEligibleFn: async () => ({ eligible: true, reason: null }),
      evaluateDailyLossLimitFn: async () => ({ blocked: false }),
      eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
      entryFeedGateFn: async () => ({ ok: true }),
      checkEntryGatesFn: async () => ({ blocked: false }),
      now,
    });
    const stShort = (await query(`SELECT origin_status, status FROM active_setups WHERE id=$1`, [shortId])).rows[0];
    const stExp = (await query(`SELECT origin_status, status FROM active_setups WHERE id=$1`, [expId])).rows[0];
    const stOpp = (await query(`SELECT origin_status, status FROM active_setups WHERE id=$1`, [oppLongId])).rows[0];
    assert.deepEqual(stShort, { origin_status: 'SHADOW', status: 'SHADOW' }, 'broker-closed STOP triggers OFF_DAY');
    assert.deepEqual(stExp, { origin_status: 'SHADOW', status: 'SHADOW' }, 'expired SHADOW row not promoted');
    assert.deepEqual(stOpp, { origin_status: 'SHADOW', status: 'SHADOW' }, 'opposite unfilled ACTIVE blocks SHADOW promotion');
    inv(ctx.fake);
  });
}));

await scenario('J100 amtTellOrders skips -> SHADOW row (GUARD_<STATE>), no broker order, isBusy ignores, one-working-stop invariant', async (ctx) => {
  const { buildInsert: buildTellInsert, decideExit: decideTellExit } = await imp('server/services/amtTellOrders.js');
  const { guardShadowSql, isBusyAcrossFamilies } = await imp('server/services/strategyOrderCore.js');
  ctx.fake.tradeAccount = 'TEST-ACCT';

  const skipCases = [
    ['SKIPPED_DEMOTED', 'SIM1_DEMOTED', 'GUARD_SIM1_DEMOTED'],
    ['SKIPPED_BUSY', 'SKIPPED_BUSY', 'GUARD_SKIPPED_BUSY'],
    ['SKIPPED_STALE', 'SKIPPED_STALE', 'GUARD_SKIPPED_STALE'],
    ['SKIPPED_PRICE', 'SKIPPED_PRICE', 'GUARD_SKIPPED_PRICE'],
    ['SKIPPED_LIQ', 'SKIPPED_LIQ', 'GUARD_SKIPPED_LIQ'],
    ['SKIPPED_DISARMED', 'SKIPPED_DISARMED', 'GUARD_SKIPPED_DISARMED'],
    ['SKIPPED_DISABLED', 'SKIPPED_DISABLED', 'GUARD_SKIPPED_DISABLED'],
    ['SKIPPED_LONG_OFF', 'SKIPPED_LONG_OFF', 'GUARD_SKIPPED_LONG_OFF'],
  ];

  const shadowIds = [];
  for (let i = 0; i < skipCases.length; i++) {
    const [, stateArg, expectedReason] = skipCases[i];
    const td = `2026-11-${String(10 + i).padStart(2, '0')}`;
    const b = buildTellInsert({
      trade_date: td, direction: 1,
      entry_at: `${td} 10:15:10`, entry_price: 30000, stop_price: 29990,
    }, null);
    const shadowSql = guardShadowSql(b.sql, stateArg);
    assert.ok(shadowSql, `guardShadowSql produced SQL for ${stateArg}`);
    const ins = await query(shadowSql, b.params);
    assert.equal(ins.rows.length, 1);
    const sid = ins.rows[0].id;
    shadowIds.push(sid);
    const row = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id = $1`, [sid])).rows[0];
    assert.deepEqual(row, { origin_status: 'SHADOW', status: 'ACTIVE', suppression_reason: expectedReason });
  }

  // Sweep must NEVER order any SHADOW row
  await sweepMod.sweepEntries(ctx.fake, { ...sweepOpts(), isOrderEligibleFn: async () => ({ eligible: true, reason: null }) });
  await ctx.settle();
  assert.equal(ctx.fake.sent.length, 0, 'no broker order sent for any SHADOW skip row');
  for (const sid of shadowIds) assert.equal((await rows(sid, 'ENTRY')).length, 0);

  // isBusyAcrossFamilies must ignore SHADOW rows
  assert.equal(await isBusyAcrossFamilies(), false, 'SHADOW rows never count in isBusy');

  // An ACTIVE row alongside SHADOW skip rows still enters, fills, and maintains one-working-stop invariant
  const activeId = await enterAndFill(ctx, { side: 'BUY', entryPx: 30000, stopLevel: 29990, type: 'AMT_TELL_SHORT' });
  assert.equal((await rows(activeId, 'STOP')).length, 1);
  inv(ctx.fake);

  // GuardShadow counterfactual exit resolves via virtual detector outcome (never TELL_NO_FILL)
  const d = decideTellExit({ exit_reason: 'FADE', net_dollars: 84, entry_price: 30000, exit_points: 43, direction: 1 }, { entryFilled: false, avgFill: null, stopFilled: false, guardShadow: true });
  assert.deepEqual(d, { resolution: 'TIME_EXPIRED', method: 'TELL_FADE', pnl: 84 });
});

await scenario('J100 strategyOrderCore skips (vacuum/turn) -> SHADOW row (GUARD_<STATE>), no broker order, isBusy ignores, one-working-stop invariant', async (ctx) => {
  const { buildInsert: buildVacInsert, decideExit: decideVacExit } = await imp('server/services/vacuumLiveOrders.js');
  const { buildInsert: buildTurnInsert, decideExit: decideTurnExit } = await imp('server/services/turnSignalOrders.js');
  const { guardShadowSql, isBusyAcrossFamilies } = await imp('server/services/strategyOrderCore.js');
  ctx.fake.tradeAccount = 'TEST-ACCT';

  const vacSkips = ['SKIPPED_BUSY', 'SKIPPED_PRICE', 'SKIPPED_STALE', 'SKIPPED_NOLEVEL', 'SKIPPED_EVENT', 'SKIPPED_DISABLED'];
  for (let i = 0; i < vacSkips.length; i++) {
    const st = vacSkips[i];
    const td = `2026-11-${String(10 + i).padStart(2, '0')}`;
    const b = buildVacInsert({ trade_date: td, track: 'GBX', direction: 1, fired_at: `${td} 03:10:20`, signal_close: 30000, etr: 4 }, null);
    const ins = await query(guardShadowSql(b.sql, st), b.params);
    assert.equal(ins.rows.length, 1);
    const row = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id = $1`, [ins.rows[0].id])).rows[0];
    assert.deepEqual(row, { origin_status: 'SHADOW', status: 'ACTIVE', suppression_reason: `GUARD_${st}` });
  }
  const turnB = buildTurnInsert({ trade_date: '2026-11-25', track: 'RTH', direction: -1, fired_at: '2026-11-25 10:20:05', signal_close: 30000, etr: 4 }, null);
  const turnIns = await query(guardShadowSql(turnB.sql, 'SKIPPED_BUSY'), turnB.params);
  assert.equal(turnIns.rows.length, 1);
  assert.deepEqual((await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id = $1`, [turnIns.rows[0].id])).rows[0], { origin_status: 'SHADOW', suppression_reason: 'GUARD_SKIPPED_BUSY' });

  await sweepMod.sweepEntries(ctx.fake, { ...sweepOpts(), isOrderEligibleFn: async () => ({ eligible: true, reason: null }) });
  await ctx.settle();
  assert.equal(ctx.fake.sent.length, 0, 'no broker order sent for vacuum/turn SHADOW skip rows');
  assert.equal(await isBusyAcrossFamilies(), false, 'SHADOW rows never count in isBusyAcrossFamilies');

  // Coexisting ACTIVE entry still fills and holds one-working-stop invariant
  await enterAndFill(ctx, { side: 'SELL', entryPx: 30000, stopLevel: 30010, type: 'VACUUM_EXP_SHORT' });
  inv(ctx.fake);

  const dv = decideVacExit({ direction: 1, entry_open: 30000, fwd30: 12, net_nostop: 10, net_stop25: 10, exit_note: 'hold' }, { entryFilled: false, guardShadow: true });
  assert.deepEqual(dv, { resolution: 'TIME_EXPIRED', method: 'VAC_HOLD30', pnl: 20, exitPx: 30012 });
  const dt = decideTurnExit({ direction: -1, entry_open: 30000, fwd30: 12, net_nostop: 10, net_stop25: 10, exit_note: 'hold' }, { entryFilled: false, guardShadow: true });
  assert.deepEqual(dt, { resolution: 'TIME_EXPIRED', method: 'TURN_HOLD30', pnl: 20, exitPx: 29988 });
});

// ---- J129 lock v2 (each scenario reproduces one J129 finding against the fixed lock; test hooks: injectable clock + pass fn) ----
function sweepLab() {
  let t = 1_000_000; const passes = []; const gates = [];
  const passFn = (client) => { const g = {}; g.p = new Promise((r) => { g.release = r; }); passes.push({ client, at: t }); gates.push(g); return g.p; };
  sweepMod._setSweepTestHooks({ clock: () => t, passFn });
  return { passes, gates, adv: (ms) => { t += ms; }, flush: () => new Promise((r) => setImmediate(r)) };
}

await scenario('J129 L1: overlapping calls coalesce into one follow-up pass that uses the NEWEST client (1D)', async () => {
  const L = sweepLab();
  try {
    const p1 = sweepMod.sweepRealOrders('c1');
    const p2 = sweepMod.sweepRealOrders('c2');
    const p3 = sweepMod.sweepRealOrders('c3');
    await L.flush(); assert.equal(L.passes.length, 1);
    L.gates[0].release(); await L.flush(); await L.flush();
    assert.equal(L.passes.length, 2, 'exactly one follow-up pass');
    assert.equal(L.passes[1].client, 'c3', 'follow-up uses the newest client');
    L.gates[1].release();
    assert.deepEqual(await Promise.all([p1, p2, p3]), [{ timedOut: false }, { timedOut: false }, { timedOut: false }]);
    assert.equal(sweepMod.isSweepInFlight(), false);
  } finally { sweepMod._setSweepTestHooks({}); }
});

await scenario('J129 L2: a superseded stalled run cannot steal the newer run follow-up (1A)', async () => {
  const L = sweepLab();
  try {
    sweepMod.sweepRealOrders('A');                       // run A pass 1 hangs
    await L.flush();
    L.adv(sweepMod.SWEEP_STALL_MS + 1);
    sweepMod.sweepRealOrders('B');                       // supersedes A: run B pass 1
    await L.flush(); assert.equal(L.passes.length, 2);
    sweepMod.sweepRealOrders('B2');                      // a tell insert during B: sets B's follow-up
    L.gates[0].release(); await L.flush(); await L.flush();   // A wakes: must NOT run a pass
    assert.equal(L.passes.length, 2, 'superseded run A did not loop');
    L.gates[1].release(); await L.flush(); await L.flush();
    assert.equal(L.passes.length, 3, 'run B ran its follow-up');
    assert.equal(L.passes[2].client, 'B2');
    L.gates[2].release(); await L.flush(); await L.flush();
    assert.equal(sweepMod.isSweepInFlight(), false);
  } finally { sweepMod._setSweepTestHooks({}); }
});

await scenario('J129 L3: a caller that joins a HUNG sweep is released at the bound (1C, no setupDetectionInFlight deadlock)', async () => {
  const L = sweepLab();
  try {
    const starter = sweepMod.sweepRealOrders('A', { timeoutMs: 40 });   // pass hangs forever (never released)
    await L.flush();
    L.adv(5000);
    const joiner = sweepMod.sweepRealOrders('poll', { timeoutMs: 40 });
    const t0 = Date.now();
    assert.deepEqual(await joiner, { timedOut: true }, 'joiner moves on instead of waiting forever');
    assert.deepEqual(await starter, { timedOut: true }, 'the starter is bounded too');
    assert.ok(Date.now() - t0 < 2000);
    L.adv(sweepMod.SWEEP_STALL_MS);
    const fresh = sweepMod.sweepRealOrders('poll2', { timeoutMs: 40 });  // past the bound: a fresh sweep starts
    await L.flush(); assert.equal(L.passes.length, 2);
    L.gates[1].release();
    assert.deepEqual(await fresh, { timedOut: false });
  } finally { sweepMod._setSweepTestHooks({}); }
});

await scenario('J129 L4: the stall clock restarts per pass, so a healthy 2-pass run is not called stalled (1B)', async () => {
  const L = sweepLab();
  try {
    sweepMod.sweepRealOrders('c1'); await L.flush();
    L.adv(10000); sweepMod.sweepRealOrders('c2');        // follow-up requested
    L.adv(35000); L.gates[0].release(); await L.flush(); await L.flush();   // pass 1 took 45 s; pass 2 starts now
    assert.equal(L.passes.length, 2);
    L.adv(16000);                                        // 61 s after the run began, 16 s into pass 2
    sweepMod.sweepRealOrders('c3'); await L.flush();
    assert.equal(L.passes.length, 2, 'coalesced into the healthy run, no SWEEP_STALLED fresh sweep');
    L.gates[1].release(); await L.flush(); await L.flush();
    assert.equal(L.passes.length, 3, 'one more follow-up for c3');
    L.gates[2].release(); await L.flush(); await L.flush();
    assert.equal(sweepMod.isSweepInFlight(), false);
  } finally { sweepMod._setSweepTestHooks({}); }
});

await scenario('J129 L5: a pass that throws releases the lock and the next call runs', async () => {
  let n = 0;
  sweepMod._setSweepTestHooks({ passFn: async () => { n++; if (n === 1) throw new Error('boom'); } });
  try {
    assert.deepEqual(await sweepMod.sweepRealOrders('x'), { timedOut: false });
    assert.equal(sweepMod.isSweepInFlight(), false);
    await sweepMod.sweepRealOrders('y');
    assert.equal(n, 2);
  } finally { sweepMod._setSweepTestHooks({}); }
});

await scenario('J128 2: tell immediateSweep is ON (user go 11-27), requests one sweep, never throws', async () => {
  const tell = await imp('server/services/amtTellOrders.js');
  assert.equal(tell.AMT_TELL_ORDERS.immediateSweep, true, 'ON since 2026-11-27 (user go after J130 SHIP)');
  let calls = 0;
  await tell.requestImmediateSweep(1, { sweepFn: async () => { calls++; }, clientFn: () => ({}) });
  assert.equal(calls, 1);
  await tell.requestImmediateSweep(2, { sweepFn: async () => { throw new Error('boom'); }, clientFn: () => ({}) });   // swallowed: the next poll places the order
});

// ---- J131: Marketable-LIMIT collar for market entries (shipped OFF) ---------------------------------------------------------------
const { etNaiveTimestampToMs } = await imp('server/services/acdShared.js');
const fmtEtText = (ms) => {
  const d = new Date(ms);
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  }).formatToParts(d).reduce((a, p) => { a[p.type] = p.value; return a; }, {});
  const frac = String(d.getUTCMilliseconds()).padStart(3, '0') + '000';
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}.${frac}`;
};

async function seedMarketSetup({ setupType = 'VACUUM_EXP_LONG', entryLevel = 30000, stopLevel = 29990, t1Level = 30030, firedOffsetSec = 5 } = {}) {
  const r = await query(`
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, price_at_detection)
    VALUES (CURRENT_DATE, $1, (NOW() AT TIME ZONE 'America/New_York') - make_interval(secs => $5),
            (NOW() AT TIME ZONE 'America/New_York') + interval '2 hours', 'ACTIVE', 'ACTIVE', $2, $2, $3, $4, $2)
    RETURNING id, setup_type, fired_at::text AS fired_at
  `, [setupType, entryLevel, stopLevel, t1Level, firedOffsetSec]);
  return r.rows[0];
}

function collarSweepOpts(overrides = {}) {
  return {
    isOrderEligibleFn: async () => ({ eligible: true, reason: null }),
    evaluateDailyLossLimitFn: async () => ({ blocked: false }),
    eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
    entryFeedGateFn: async () => ({ ok: true }),
    checkEntryGatesFn: async () => ({ blocked: false }),
    evaluateEntryDriftGuardFn: async () => ({ action: 'PLACE', reason: 'LOG_ONLY', r: 1.0, cut: 1.3 }),
    ...overrides,
  };
}

await scenario('J131 1: pure computeMarketEntryCollar — tick rounding, BUY/SELL symmetry, freshness gates', async () => {
  assert.equal(sweepMod.MARKET_ENTRY_COLLAR, true, 'ON by default since 2026-11-27 (user go)');
  assert.equal(sweepMod.MARKET_ENTRY_COLLAR_TICKS, 8, 'K=8 ticks per J128');
  const savedEnv = process.env.MARKET_ENTRY_COLLAR;
  delete process.env.MARKET_ENTRY_COLLAR;
  assert.equal(sweepMod.isMarketEntryCollarEnabled(), true);
  process.env.MARKET_ENTRY_COLLAR = 'true';
  assert.equal(sweepMod.isMarketEntryCollarEnabled(), true);
  process.env.MARKET_ENTRY_COLLAR = 'false';
  assert.equal(sweepMod.isMarketEntryCollarEnabled(), false);
  if (savedEnv === undefined) delete process.env.MARKET_ENTRY_COLLAR; else process.env.MARKET_ENTRY_COLLAR = savedEnv;

  const firedAt = '2026-11-27 10:00:00.000';
  const nowMs = etNaiveTimestampToMs('2026-11-27 10:00:02') + 250;
  const freshTick = '2026-11-27 10:00:01.500000';

  // Tick rounding + BUY/SELL symmetry
  const buyExact = sweepMod.computeMarketEntryCollar({ health: { state: 'LIVE', lastPrice: 30000.25, lastTick: freshTick }, firedAt, side: 'BUY', nowMs });
  assert.equal(buyExact.useCollar, true); assert.equal(buyExact.limitPrice, 30002.25);
  const sellExact = sweepMod.computeMarketEntryCollar({ health: { state: 'LIVE', lastPrice: 30000.25, lastTick: freshTick }, firedAt, side: 'SELL', nowMs });
  assert.equal(sellExact.useCollar, true); assert.equal(sellExact.limitPrice, 29998.25);

  const buyRound = sweepMod.computeMarketEntryCollar({ health: { state: 'LIVE', lastPrice: 30000.10, lastTick: freshTick }, firedAt, side: 'BUY', nowMs });
  assert.equal(buyRound.useCollar, true); assert.equal(buyRound.limitPrice, 30002.00, '30000.10 + 2.00 rounds to 30002.00');
  const sellRound = sweepMod.computeMarketEntryCollar({ health: { state: 'LIVE', lastPrice: 30000.37, lastTick: freshTick }, firedAt, side: 'SELL', nowMs });
  assert.equal(sellRound.useCollar, true); assert.equal(sellRound.limitPrice, 29998.25, '30000.37 - 2.00 rounds to 29998.25');

  // Missing / stale / future / pre-signal -> fail open to MARKET
  assert.equal(sweepMod.computeMarketEntryCollar({ health: null, firedAt, side: 'BUY', nowMs }).useCollar, false);
  assert.equal(sweepMod.computeMarketEntryCollar({ health: { state: 'IDLE', lastPrice: 30000, lastTick: freshTick }, firedAt, side: 'BUY', nowMs }).useCollar, false);
  assert.equal(sweepMod.computeMarketEntryCollar({ health: { state: 'LIVE', lastPrice: 30000, lastTick: '2026-11-27 09:59:59.500' }, firedAt, side: 'BUY', nowMs }).useCollar, false, 'pre-signal tick fails open');
  assert.equal(sweepMod.computeMarketEntryCollar({ health: { state: 'LIVE', lastPrice: 30000, lastTick: '2026-11-27 09:59:56.000' }, firedAt: '2026-11-27 09:59:50', side: 'BUY', nowMs }).useCollar, false, '>5s wall-clock stale fails open');
  assert.equal(sweepMod.computeMarketEntryCollar({ health: { state: 'LIVE', lastPrice: 30000, lastTick: '2026-11-27 10:00:10.000' }, firedAt, side: 'BUY', nowMs }).useCollar, false, '>2s future skew fails open');
});

await scenario('J131 2: collar OFF -> byte-for-byte identical order params & DB row to today', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  ctx.fake.lastPrice = 30004;
  const saved = process.env.MARKET_ENTRY_COLLAR;
  process.env.MARKET_ENTRY_COLLAR = 'false';   // the off switch (env) must restore today's exact behaviour
  try {
    let fetchCalls = 0;
    const s = await seedMarketSetup({ setupType: 'VACUUM_EXP_LONG', entryLevel: 30000, stopLevel: 29990 });
    await sweepMod.sweepEntries(ctx.fake, collarSweepOpts({
      fetchLastTradeFn: async () => { fetchCalls++; return { state: 'LIVE', lastPrice: 30004, lastTick: fmtEtText(Date.now()) }; },
    }));
    await ctx.settle();
    assert.equal(fetchCalls, 0, 'collar OFF never hits health endpoint');
    const sentEntry = ctx.fake.sent.find((o) => o.clientOrderId === `E${s.id}`);
    assert.ok(sentEntry, 'plain E<id> clientOrderId');
    assert.equal(sentEntry.orderType, 'MARKET');
    assert.equal(sentEntry.price1, 0, 'MARKET wire price1=0');
    assert.equal(sentEntry.freeFormText, `VACUUM_EXP_LONG #${s.id} ${s.fired_at.slice(11, 19)}`);
    const dbE = (await query(`SELECT client_order_id, order_type, price1::float AS price1, status FROM order_placements WHERE setup_id=$1 AND purpose='ENTRY'`, [s.id])).rows[0];
    assert.deepEqual(dbE, { client_order_id: `E${s.id}`, order_type: 'LIMIT'.replace('LIMIT', 'MARKET'), price1: null, status: 'FILLED' });
    inv(ctx.fake);
  } finally {
    if (saved === undefined) delete process.env.MARKET_ENTRY_COLLAR; else process.env.MARKET_ENTRY_COLLAR = saved;
  }
});

await scenario('J131 3: collar ON fresh price (BUY & SELL symmetry) -> LIMIT at last +/- 8 ticks, E<id>C marker, fills, stop placed', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const nowMs = Date.now();
  const sBuy = await seedMarketSetup({ setupType: 'VACUUM_EXP_LONG', entryLevel: 30000, stopLevel: 29990 });
  await sweepMod.sweepEntries(ctx.fake, collarSweepOpts({
    collarEnabled: true,
    collarNowMs: nowMs,
    fetchLastTradeFn: async () => ({ state: 'LIVE', lastPrice: 30003.50, lastTick: fmtEtText(nowMs - 500) }),
  }));
  await ctx.settle();

  const buyOrder = ctx.fake.sent.find((o) => o.clientOrderId === `E${sBuy.id}C`);
  assert.ok(buyOrder, 'BUY collared entry uses E<id>C');
  assert.equal(buyOrder.orderType, 'LIMIT');
  assert.equal(buyOrder.side, 'BUY');
  assert.equal(buyOrder.price1, 30005.50, 'BUY limit = 30003.50 + 8*0.25 = 30005.50');
  assert.match(buyOrder.freeFormText, /^COLLAR VACUUM_EXP_LONG/);
  const dbBuy = (await query(`SELECT client_order_id, order_type, price1::float AS price1, status FROM order_placements WHERE setup_id=$1 AND purpose='ENTRY'`, [sBuy.id])).rows[0];
  assert.deepEqual(dbBuy, { client_order_id: `E${sBuy.id}C`, order_type: 'LIMIT', price1: 30005.50, status: 'OPEN' });

  ctx.fake.fillWorking(`E${sBuy.id}C`, 30003.75, true);
  await ctx.settle();
  assert.equal((await rows(sBuy.id, 'ENTRY'))[0].status, 'FILLED');
  const buyStops = await rows(sBuy.id, 'STOP');
  assert.equal(buyStops.length, 1); assert.equal(buyStops[0].side, 'SELL'); assert.equal(buyStops[0].price1, 29990);
  inv(ctx.fake);

  // Close BUY via stop and test SELL symmetry
  ctx.fake.fillWorking(`S${sBuy.id}`, 29990, true);
  await ctx.settle();
  await resetHarnessTables(query);
  ctx.fake.sent.length = 0;

  const nowSell = Date.now();
  const sSell = await seedMarketSetup({ setupType: 'VACUUM_EXP_SHORT', entryLevel: 30000, stopLevel: 30010, t1Level: 29970 });
  await sweepMod.sweepEntries(ctx.fake, collarSweepOpts({
    collarEnabled: true,
    collarNowMs: nowSell,
    fetchLastTradeFn: async () => ({ state: 'LIVE', lastPrice: 29997.75, lastTick: fmtEtText(nowSell - 400) }),
  }));
  await ctx.settle();

  const sellOrder = ctx.fake.sent.find((o) => o.clientOrderId === `E${sSell.id}C`);
  assert.ok(sellOrder, 'SELL collared entry uses E<id>C');
  assert.equal(sellOrder.orderType, 'LIMIT');
  assert.equal(sellOrder.side, 'SELL');
  assert.equal(sellOrder.price1, 29995.75, 'SELL limit = 29997.75 - 8*0.25 = 29995.75');
  ctx.fake.fillWorking(`E${sSell.id}C`, 29997.50, true);
  await ctx.settle();
  const sellStops = await rows(sSell.id, 'STOP');
  assert.equal(sellStops.length, 1); assert.equal(sellStops[0].side, 'BUY'); assert.equal(sellStops[0].price1, 30010);
  inv(ctx.fake);
});

await scenario('COLLAR EXEMPTION (2026-12-05, register row 319): with the collar ON and a fresh price, STRONG_OPEN_ goes as a plain MARKET order (E<id>, no C) while another market type is collared; isCollarExempt covers only the listed prefixes', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const nowMs = Date.now();
  assert.equal(sweepMod.isCollarExempt('STRONG_OPEN_LONG'), true); assert.equal(sweepMod.isCollarExempt('STRONG_OPEN_SHORT'), true);
  for (const t of ['BREAK_RUN_ON_LONG', 'BREAK_RUN_ON_SHORT', 'BREAK_RUN_IB_LONG', 'BREAK_RUN_IB_SHORT']) assert.equal(sweepMod.isCollarExempt(t), true, t);   // 2026-12-05, register row 328
  for (const t of ['VOL_CONTROL_CLOSE_LONG', 'VOL_CONTROL_CLOSE_SHORT', 'VOL_CONTROL_CLOSE_MES_LONG', 'VOL_CONTROL_CLOSE_MES_SHORT']) assert.equal(sweepMod.isCollarExempt(t), true, t);   // 2026-12-08, register row 400
  for (const t of ['VACUUM_EXP_LONG', 'AMT_TELL_SHORT', 'ODTE_ORB_LONG', 'GLOBEX_VWAP_FADE_SHORT', 'GRIND_UP_LONG', '', null, undefined]) assert.equal(sweepMod.isCollarExempt(t), false, String(t));
  const so = await seedMarketSetup({ setupType: 'STRONG_OPEN_LONG', entryLevel: 30000, stopLevel: 29750, t1Level: 30250 });
  const ctl = await seedMarketSetup({ setupType: 'VACUUM_EXP_LONG', entryLevel: 30000, stopLevel: 29990 });
  await sweepMod.sweepEntries(ctx.fake, collarSweepOpts({ collarEnabled: true, collarNowMs: nowMs, fetchLastTradeFn: async () => ({ state: 'LIVE', lastPrice: 30003.50, lastTick: fmtEtText(nowMs - 500) }) }));
  await ctx.settle();
  const soOrder = ctx.fake.sent.find((o) => o.clientOrderId === `E${so.id}`);
  assert.ok(soOrder, 'the strong open entry is E<id> (no collar marker)'); assert.equal(soOrder.orderType, 'MARKET'); assert.ok(!/^COLLAR/.test(String(soOrder.freeFormText)));
  assert.ok(!ctx.fake.sent.some((o) => o.clientOrderId === `E${so.id}C`), 'no collared order for the strong open');
  const ctlOrder = ctx.fake.sent.find((o) => o.clientOrderId === `E${ctl.id}C`);
  assert.ok(ctlOrder, 'the control type is still collared'); assert.equal(ctlOrder.orderType, 'LIMIT'); assert.equal(ctlOrder.price1, 30005.50);
  const db = (await query(`SELECT order_type FROM order_placements WHERE setup_id=$1 AND purpose='ENTRY'`, [so.id])).rows[0];
  assert.match(String(db.order_type), /MARKET|^1$/, `stored as a market order (got ${db.order_type})`);
});

await scenario('J131 4: collar ON stale/missing price -> falls open to plain MARKET, fills, stop placed', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  ctx.fake.lastPrice = 30006;
  const nowMs = Date.now();
  const s1 = await seedMarketSetup({ setupType: 'STOP_SWEEP_LONG', entryLevel: 30000, stopLevel: 29990 });
  await sweepMod.sweepEntries(ctx.fake, collarSweepOpts({
    collarEnabled: true,
    collarNowMs: nowMs,
    fetchLastTradeFn: async () => null, // missing health
  }));
  await ctx.settle();
  const o1 = ctx.fake.sent.find((o) => o.clientOrderId === `E${s1.id}`);
  assert.ok(o1); assert.equal(o1.orderType, 'MARKET'); assert.equal(o1.price1, 0);
  assert.equal((await rows(s1.id, 'STOP')).length, 1);
  inv(ctx.fake);

  ctx.fake.fillWorking(`S${s1.id}`, 29990, true); await ctx.settle();
  await resetHarnessTables(query); ctx.fake.sent.length = 0;

  const s2 = await seedMarketSetup({ setupType: 'STOP_SWEEP_SHORT', entryLevel: 30000, stopLevel: 30010, t1Level: 29970, firedOffsetSec: 20 });
  ctx.fake.lastPrice = 29994;
  await sweepMod.sweepEntries(ctx.fake, collarSweepOpts({
    collarEnabled: true,
    collarNowMs: nowMs,
    fetchLastTradeFn: async () => ({ state: 'LIVE', lastPrice: 29995, lastTick: fmtEtText(nowMs - 8000) }), // >5s stale
  }));
  await ctx.settle();
  const o2 = ctx.fake.sent.find((o) => o.clientOrderId === `E${s2.id}`);
  assert.ok(o2); assert.equal(o2.orderType, 'MARKET'); assert.equal(o2.price1, 0);
  assert.equal((await rows(s2.id, 'STOP')).length, 1);
  inv(ctx.fake);
});

await scenario('J131 5: collar ON + price runs away -> rests, escalates at 90 s within 8 pt chase guard, or stays resting beyond 8 pt', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const nowMs = Date.now();
  const sEsc = await seedMarketSetup({ setupType: 'VACUUM_EXP_LONG', entryLevel: 30000, stopLevel: 29990 });
  await sweepMod.sweepEntries(ctx.fake, collarSweepOpts({
    collarEnabled: true,
    collarNowMs: nowMs,
    fetchLastTradeFn: async () => ({ state: 'LIVE', lastPrice: 30000, lastTick: fmtEtText(nowMs - 300) }),
  }));
  await ctx.settle();
  // Collar limit is 30002.00; price ran away -> unfilled & resting OPEN
  assert.equal((await rows(sEsc.id, 'ENTRY'))[0].status, 'OPEN');
  assert.equal(ctx.fake.workingOrders().length, 1);

  // Backdate > 90s; currentPrice = 30012 (> 8 pts above 30002) -> chase guard leaves E<id>C resting!
  await backdate(sEsc.id, 95);
  const barTsNow = fmtEtText(Date.now()).slice(0, 19);
  setQueryInterceptor(async (sql, params, realQuery) => {
    if (/FROM price_bars_primary/i.test(sql)) return { rows: [{ ts: barTsNow, close: 30012 }] };
    return realQuery(sql, params);
  });
  try {
    await sweepMod.sweepRealOrders(ctx.fake);
    await ctx.settle();
    assert.equal(ctx.fake.cancels.length, 0, 'beyond 8 pt chase guard: no cancel sent');
    assert.equal((await rows(sEsc.id, 'ENTRY'))[0].status, 'OPEN');
    assert.equal((await rows(sEsc.id, 'ENTRY'))[0].client_order_id, `E${sEsc.id}C`);
  } finally {
    setQueryInterceptor(null);
  }

  // Now price pulls back inside 8 pt chase guard (30006 -> +4 pts above 30002) -> cancels E<id>C, resubmits E<id>M MARKET
  setQueryInterceptor(async (sql, params, realQuery) => {
    if (/FROM price_bars_primary/i.test(sql)) return { rows: [{ ts: barTsNow, close: 30006 }] };
    return realQuery(sql, params);
  });
  try {
    ctx.fake.lastPrice = 30006;
    await sweepMod.sweepRealOrders(ctx.fake); // Step 1 cancels E<id>C -> FakeDtc emits CANCELED
    await ctx.settle();
    assert.equal(ctx.fake.cancels.length, 1, 'cancel sent for E<id>C within 8 pt');
    assert.equal((await rows(sEsc.id, 'ENTRY'))[0].status, 'CANCELED');

    await sweepMod.sweepRealOrders(ctx.fake); // Step 2 sees CANCELED + NOT LIKE '%M' -> resubmits E<id>M MARKET
    await ctx.settle();
    const eRow = (await rows(sEsc.id, 'ENTRY'))[0];
    assert.equal(eRow.client_order_id, `E${sEsc.id}M`);
    assert.equal(eRow.status, 'FILLED');
    assert.equal((await rows(sEsc.id, 'STOP')).length, 1);
    inv(ctx.fake);
  } finally {
    setQueryInterceptor(null);
  }
});

await scenario('J131 6: AMT_TELL immediateSweep end-to-end with collar ON + local health HTTP server', async (ctx) => {
  const http = await import('node:http');
  const tell = await imp('server/services/amtTellOrders.js');
  ctx.fake.tradeAccount = 'TEST-ACCT';

  let healthPayload = { state: 'LIVE', lastPrice: 30010.00, lastTick: fmtEtText(Date.now() - 300) };
  const srv = http.default.createServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(healthPayload));
  });
  await new Promise((resolve) => srv.listen(0, '127.0.0.1', resolve));
  const port = srv.address().port;

  const savedCollar = process.env.MARKET_ENTRY_COLLAR;
  const savedUrl = process.env.ENTRY_GUARD_PRICE_URL;
  const savedSim = process.env.DTC_AUTO_REARM_SAFE;
  const savedGbx = process.env.DTC_GLOBEX_TRADE_ACCOUNT;
  process.env.MARKET_ENTRY_COLLAR = 'true';
  process.env.ENTRY_GUARD_PRICE_URL = `http://127.0.0.1:${port}/health`;
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  process.env.DTC_GLOBEX_TRADE_ACCOUNT = 'TEST-ACCT';

  try {
    const s = await seedMarketSetup({ setupType: 'AMT_TELL_SHORT', entryLevel: 30010.00, stopLevel: 30030.00, t1Level: 25010.00, firedOffsetSec: 3 });
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM (performance_audit|setup_types)/i.test(sql)) return { rows: [] };
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [{ ts: fmtEtText(Date.now() - 60000).slice(0, 19), close: 30010 }] };
      return realQuery(sql, params);
    });
    await tell.requestImmediateSweep(s.id, { clientFn: () => ctx.fake });
    await ctx.settle();

    const sent = ctx.fake.sent.find((o) => o.clientOrderId === `E${s.id}C`);
    assert.ok(sent, 'immediateSweep with collar ON submitted collared E<id>C');
    assert.equal(sent.orderType, 'LIMIT');
    assert.equal(sent.side, 'SELL');
    assert.equal(sent.price1, 30008.00, '30010.00 - 8*0.25 = 30008.00');
    const lg = await guardLog(s.id);
    assert.equal(lg.length, 1, 'entry_drift_guard_log still recorded unchanged');

    ctx.fake.fillWorking(`E${s.id}C`, 30009.75, true);
    await ctx.settle();
    assert.equal((await rows(s.id, 'STOP')).length, 1);
    inv(ctx.fake);
  } finally {
    setQueryInterceptor(null);
    srv.close();
    if (savedCollar === undefined) delete process.env.MARKET_ENTRY_COLLAR; else process.env.MARKET_ENTRY_COLLAR = savedCollar;
    if (savedUrl === undefined) delete process.env.ENTRY_GUARD_PRICE_URL; else process.env.ENTRY_GUARD_PRICE_URL = savedUrl;
    if (savedSim === undefined) delete process.env.DTC_AUTO_REARM_SAFE; else process.env.DTC_AUTO_REARM_SAFE = savedSim;
    if (savedGbx === undefined) delete process.env.DTC_GLOBEX_TRADE_ACCOUNT; else process.env.DTC_GLOBEX_TRADE_ACCOUNT = savedGbx;
  }
});

// ---- J146: Live Sim1 OVN Profit Lock + OVN SHORT re-add ---------------------------------------------------------------------------
const ovnLock = await imp('server/services/sierraChart/ovnProfitLock.js');
const { isOrderEligible } = await imp('server/services/sierraChart/orderEligibility.js');
const { _resetPriceMultiplierCacheForTests } = await imp('server/services/sierraChart/priceMultiplier.js');
const { repairNullFillPrices } = await imp('server/services/sierraChart/fillPriceRepair.js');
const { validateVerifyPrice } = await imp('scripts/verify_sim1_cancel_replace.mjs');

async function seedOvnSetup({ setupType = 'OVERNIGHT_ORDERFLOW_SHORT', entryLevel = 26000, stopLevel = 26400, t1Level = 24500, originStatus = 'ACTIVE', firedOffsetMin = 60, expiresOffsetMin = 600 } = {}) {
  const r = await query(`
    INSERT INTO active_setups (
      trade_date, setup_type, fired_at, expires_at, status, origin_status,
      entry_zone_low, entry_zone_high, stop_level, t1_level, price_at_detection
    )
    VALUES (
      CURRENT_DATE, $1,
      (NOW() AT TIME ZONE 'America/New_York') - make_interval(mins => $5),
      (NOW() AT TIME ZONE 'America/New_York') + make_interval(mins => $6),
      'ACTIVE', $4, $2, $2, $3, $7, $2
    )
    RETURNING id, setup_type, trade_date::text AS trade_date, fired_at::text AS fired_at, expires_at::text AS expires_at
  `, [setupType, entryLevel, stopLevel, originStatus, firedOffsetMin, expiresOffsetMin, t1Level]);
  return r.rows[0];
}

async function enterAndFillOvn(ctx, { setupType = 'OVERNIGHT_ORDERFLOW_SHORT', side = 'SELL', entryPx = 26000, stopLevel = 26400, fillPx = entryPx } = {}) {
  const s = await seedOvnSetup({ setupType, entryLevel: entryPx, stopLevel, t1Level: side === 'SELL' ? entryPx - 1500 : entryPx + 1500 });
  await rec.placeEntryOrder(ctx.fake, { setupId: s.id, entryPrice: entryPx, side, quantity: 1, ...ACCT });
  await ctx.settle();
  ctx.fake.fillWorking(`E${s.id}`, fillPx, true);
  await ctx.settle();
  return s;
}

const etBarTs = (offsetMinFromNow) => fmtEtText(Date.now() + offsetMinFromNow * 60000).slice(0, 19);
const makeBar = (ts, close, o = close, h = close + 5, l = close - 5) => ({ ts, open: o, high: h, low: l, close });
const liveHealth = (px, ageMs = 300) => ({ state: 'LIVE', lastPrice: px, lastTick: fmtEtText(Date.now() - ageMs) });

function withOvnEnv(envVars, fn) {
  const saved = {};
  for (const [k, v] of Object.entries(envVars)) {
    saved[k] = process.env[k];
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  return Promise.resolve().then(fn).finally(() => {
    ovnLock._resetOvnLockAlarmsForTests();
    for (const [k, v] of Object.entries(saved)) {
      if (v === undefined) delete process.env[k];
      else process.env[k] = v;
    }
  });
}

await scenario('J146 1: OVN_PROFIT_LOCK OFF by default -> byte-identical to today (no lock action, stop fill does not auto-resolve active_setups)', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: undefined, OOB_PROFIT_LOCK: undefined }, async () => {
    assert.equal(ovnLock.OVN_PROFIT_LOCK_ENABLED, false);
    assert.equal(ovnLock.isOvnProfitLockEnabled(), false);
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    const r = await ovnLock.sweepOvnProfitLock(ctx.fake);
    assert.deepEqual(r, { skipped: 'disabled' });
    assert.equal(ctx.fake.cancels.length, 0);
    assert.equal(ctx.fake.cancelReplaces.length, 0);
    // Stop fills at initial stop -> active_setups stays ACTIVE (legacy resolver handles it when flag is OFF)
    ctx.fake.fillWorking(`S${s.id}`, 26400, true);
    await ctx.settle();
    const asRow = (await query(`SELECT status, resolution_method FROM active_setups WHERE id = $1`, [s.id])).rows[0];
    assert.equal(asRow.status, 'ACTIVE');
    assert.equal(asRow.resolution_method, null);
    inv(ctx.fake);
  });
});

await scenario('J146 2: ON + no trigger (<1.5R) -> no stop change, peak tracked', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    // +500 pt fav (trigger = 1.5 * 400 = 600 pt)
    const bars = [makeBar(etBarTs(-2), 25500)];
    await withSyntheticBars(bars, async () => {
      const r = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25510) });
      assert.equal(r.results[0].action, 'NOOP_NOT_TRIGGERED');
    });
    assert.equal(ctx.fake.cancels.length, 0);
    assert.equal(ctx.fake.workingStops('BUY')[0].price1, 26400);
    const lk = await ovnLock.getOvnLockState(s.id);
    assert.equal(lk.peak_fav_pts, 500);
    assert.equal(lk.lock_stop_price, null);
    inv(ctx.fake);
  });
});

await scenario('J146 3: ON -> trigger -> CANCEL+NEW move -> ratchet only -> repeated poll sends 0 orders', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    // Bar 1: +700 pt -> 25300 -> lock = 26000 - 0.75 * 700 = 25475
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-3), 25300)] };
      return realQuery(sql, params);
    });
    try {
      const r1 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      assert.equal(r1.results[0].action, 'CANCEL_SENT');
      await ctx.settle();
    } finally { setQueryInterceptor(null); }

    let stops = await rows(s.id, 'STOP');
    assert.equal(stops.length, 2, 'S<id> CANCELED + S<id>R1 OPEN');
    assert.equal(stops[0].status, 'CANCELED');
    assert.equal(stops[1].client_order_id, `S${s.id}R1`);
    assert.equal(stops[1].status, 'OPEN');
    assert.equal(stops[1].price1, 25475);
    assert.equal(ctx.fake.workingStops('BUY').length, 1);
    assert.equal(ctx.fake.workingStops('BUY')[0].price1, 25475);

    // Pullback bar (+600 pt, less than peak 700) + repeated poll -> ZERO orders sent
    const sentBefore = ctx.fake.sent.length;
    const cancelsBefore = ctx.fake.cancels.length;
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-2), 25400)] };
      return realQuery(sql, params);
    });
    try {
      const r2 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25400) });
      assert.equal(r2.results[0].action, 'NOOP_AT_LOCK');
      const r2b = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25400) });
      assert.equal(r2b.results[0].action, 'NOOP_AT_LOCK');
    } finally { setQueryInterceptor(null); }
    assert.equal(ctx.fake.sent.length, sentBefore, 'repeated/pullback polls send 0 new orders');
    assert.equal(ctx.fake.cancels.length, cancelsBefore);

    // New peak (+900 pt -> 25100) -> ratchets lock to 26000 - 0.75 * 900 = 25325
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-1), 25100)] };
      return realQuery(sql, params);
    });
    try {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25110) });
      await ctx.settle();
    } finally { setQueryInterceptor(null); }
    stops = await rows(s.id, 'STOP');
    assert.equal(stops.length, 3);
    assert.equal(stops[2].client_order_id, `S${s.id}R2`);
    assert.equal(stops[2].price1, 25325);
    inv(ctx.fake);
  });
});

await scenario('J146 4: CANCEL_REPLACE_ORDER complete (reason 7) and rejected (reason 10, status 9 or 4 -> old stop stays OPEN, no second stop)', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'true' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });

    // 4a: Cancel-replace complete -> updates S<id> in place
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-2), 25300)] };
      return realQuery(sql, params);
    });
    try {
      const r1 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      assert.equal(r1.results[0].action, 'CANCEL_REPLACE_SENT');
      await ctx.settle();
    } finally { setQueryInterceptor(null); }
    let stops = await rows(s.id, 'STOP');
    assert.equal(stops.length, 1, 'in-place modify creates 0 extra STOP rows');
    assert.equal(stops[0].status, 'OPEN');
    assert.equal(stops[0].price1, 25475);
    assert.equal(ctx.fake.workingStops('BUY').length, 1);
    assert.equal(ctx.fake.workingStops('BUY')[0].price1, 25475);

    // 4b: Cancel-replace rejected with OrderStatus=9 + OrderUpdateReason=10 -> snapshot confirms S<id> still open -> stays OPEN, NO S<id>R1!
    ctx.fake.rejectNext.push((p) => (p.action === 'CANCEL_REPLACE' ? 'REJECT_KEEP_OPEN' : undefined));
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-1), 25100)] };
      return realQuery(sql, params);
    });
    try {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25110) });
      await ctx.settle();
    } finally { setQueryInterceptor(null); }
    await prot.runProtectionSweep(ctx.fake, sweepOpts());
    await ctx.settle();
    stops = await rows(s.id, 'STOP');
    assert.equal(stops.length, 1, 'must NOT place a second stop when old stop is still working');
    assert.equal(stops[0].status, 'OPEN');
    assert.equal(stops[0].price1, 25475);
    assert.ok((await gates('SIERRA_STOP_MOVE_REJECTED')).length >= 1);
    inv(ctx.fake);
  });
});

await scenario('J146 5: CANCEL+NEW with stop FILL during PENDING_CANCEL (F02 race) -> resolves active_setups, places NO new stop', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    ctx.fake.rejectNext.push((p) => (p.action === 'CANCEL' ? 'FILL_ON_CANCEL' : undefined));

    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-1), 25300)] };
      return realQuery(sql, params);
    });
    try {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      await ctx.settle();
    } finally { setQueryInterceptor(null); }

    const stops = await rows(s.id, 'STOP');
    assert.equal(stops.length, 1);
    assert.equal(stops[0].status, 'FILLED');
    assert.equal((await rows(s.id, 'ENTRY'))[0].position_open, false);
    assert.equal(ctx.fake.position, 0);
    assert.equal(ctx.fake.workingStops().length, 0);
    const asRow = (await query(`SELECT status, resolution, resolution_method FROM active_setups WHERE id = $1`, [s.id])).rows[0];
    assert.equal(asRow.status, 'RESOLVED');
    assert.equal(asRow.resolution, 'STOP_HIT');
    inv(ctx.fake);
  });
});

await scenario('J146 6: protection repair after lock move uses ratcheted lock_stop_price (never loosens to -400pt)', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-2), 25300)] };
      return realQuery(sql, params);
    });
    try {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      await ctx.settle();
    } finally { setQueryInterceptor(null); }

    assert.equal(ctx.fake.workingStops('BUY')[0].price1, 25475);
    ctx.fake.vanish(`S${s.id}R1`);
    await backdate(s.id, 30);
    await prot.runProtectionSweep(ctx.fake, sweepOpts());
    await ctx.settle();
    const stops = await rows(s.id, 'STOP');
    assert.equal(stops[2].client_order_id, `S${s.id}R2`);
    assert.equal(stops[2].price1, 25475, 'repaired stop keeps ratcheted 25475, NOT 26400');
    inv(ctx.fake);
  });
});

await scenario('J146 7: stale bar feed (>5 min) -> no move, alarm logged once; NULL avg_fill_price & resting E<id>C -> no evaluation', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    // 7a: Stale bar (>5 min old while feed open) -> no move
    const s1 = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    // 2026-11-29: the clock must be a time the feed is EXPECTED OPEN (isPriceFeedExpectedOpen), else the stale branch is
    // skipped by design and the test failed every Sat/Sun/holiday ('DEFER_NO_FRESH_PRICE'). Walk back to the latest open weekday 11:00.
    let midDayMs = etNaiveTimestampToMs(`${new Date().toLocaleDateString('en-CA', { timeZone: 'America/New_York' })} 11:00:00`);
    const { isPriceFeedExpectedOpen } = await import('../server/services/feedFreshness.js');   // lazy: never load server modules before the harness env (top imports)
    for (let i = 0; i < 10 && !isPriceFeedExpectedOpen(midDayMs).open; i++) midDayMs -= 24 * 3600 * 1000;
    const staleTs = fmtEtText(midDayMs - 10 * 60000).slice(0, 19);
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(staleTs, 25100)] };
      return realQuery(sql, params);
    });
    try {
      const r1 = await ovnLock.sweepOvnProfitLock(ctx.fake, { nowMs: midDayMs, fetchLastTradeFn: async () => liveHealth(25110) });
      assert.equal(r1.results[0].action, 'NOOP_STALE_FEED');
      const r1b = await ovnLock.sweepOvnProfitLock(ctx.fake, { nowMs: midDayMs, fetchLastTradeFn: async () => liveHealth(25110) });
      assert.equal(r1b.results[0].action, 'NOOP_STALE_FEED');
    } finally { setQueryInterceptor(null); }
    assert.equal(ctx.fake.cancels.length, 0);
    const staleEv = (await query(`SELECT * FROM ovn_profit_lock_events WHERE setup_id=$1 AND event_type='STALE_FEED'`, [s1.id])).rows;
    assert.equal(staleEv.length, 1, 'stale feed logged once per episode');
    inv(ctx.fake);

    // Close s1 cleanly, then test 7b: NULL avg_fill_price & 7c: resting E<id>C
    ctx.fake.fillWorking(`S${s1.id}`, 26400, true); await ctx.settle();
    await resetHarnessTables(query); ctx.fake.cancels.length = 0;

    const s2 = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    await query(`UPDATE order_placements SET avg_fill_price = NULL WHERE setup_id = $1 AND purpose = 'ENTRY'`, [s2.id]);
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-1), 25100)] };
      return realQuery(sql, params);
    });
    try {
      const r2 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25110) });
      assert.equal(r2.results[0].action, 'SKIP_NULL_FILL_PRICE');
    } finally { setQueryInterceptor(null); }
    assert.equal(ctx.fake.cancels.length, 0);
    inv(ctx.fake);

    // 7c: Resting collared entry E<id>C (OPEN, filled_quantity=0, position_open=TRUE)
    ctx.fake.fillWorking(`S${s2.id}`, 26400, true); await ctx.settle();
    await resetHarnessTables(query);
    const s3 = await seedOvnSetup({ setupType: 'OVERNIGHT_ORDERFLOW_SHORT', entryLevel: 26000, stopLevel: 26400 });
    await rec.placeEntryOrder(ctx.fake, { setupId: s3.id, entryPrice: 25998, collaredMarketEntry: true, side: 'SELL', quantity: 1, ...ACCT });
    await ctx.settle();
    const r3 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25100) });
    assert.equal(r3.results[0].action, 'SKIP_NOT_FILLED_OPEN');
    assert.equal(ctx.fake.workingStops().length, 0);
  });
});

await scenario('J146 8: live/bar disagreement holds 1 poll + alarm; live price through lock -> cv-030 market exit via sweepExits', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    // Bar claims +800pt (25200), but live price is 25990 (diff = 790 > 0.25*400 = 100) -> hold 1 poll + alarm!
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-1), 25200)] };
      return realQuery(sql, params);
    });
    try {
      const rDis = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25990) });
      assert.equal(rDis.results[0].action, 'HOLD_LIVE_BAR_DISAGREE');
      assert.equal(await ovnLock.isOvnLockArmed(s.id), false, 'disagreement must not arm lock yet');
    } finally { setQueryInterceptor(null); }

    // Now bar & live confirm 25200 -> lock 25400, AND live price is already 25420 (through 25400 - 0.25 = 25399.75) -> cv-030 exit!
    ctx.fake.lastPrice = 25420;
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-1), 25200)] };
      return realQuery(sql, params);
    });
    try {
      const rCv1 = await ovnLock.sweepOvnProfitLock(ctx.fake, {
        fetchLastTradeFn: async () => liveHealth(25420),
        runExitSweep: true,
      });
      assert.equal(rCv1.results[0].action, 'CV030_EXIT');
      await ctx.settle();
    } finally { setQueryInterceptor(null); }
    assert.equal(ctx.fake.position, 0);
    inv(ctx.fake);
  });

  // Dedicated cv-030 end-to-end with injected fresh live price through lock + sweepExits
  await resetHarnessTables(query);
  ctx.fake = new FakeDtc();
  ctx.fake.on('orderUpdate', (m) => { ctx.track(rec.handleOrderUpdate(m, ctx.fake).catch(() => {})); });
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    ctx.fake.lastPrice = 25420; // market bounced to 25420 while bar closed at 25300 (lock = 25475; wait: for SHORT lock=25475, 25480 is through 25475 - 0.25!)
    ctx.fake.lastPrice = 25480;
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-1), 25300)] };
      return realQuery(sql, params);
    });
    try {
      const rCv = await ovnLock.sweepOvnProfitLock(ctx.fake, {
        fetchLastTradeFn: async () => liveHealth(25480),
        runExitSweep: true,
      });
      assert.equal(rCv.results[0].action, 'CV030_EXIT');
      await ctx.settle();
    } finally { setQueryInterceptor(null); }
    assert.equal(ctx.fake.position, 0, 'flattened by sweepExits');
    assert.equal(ctx.fake.workingStops().length, 0);
    const ex = (await rows(s.id, 'EXIT'))[0];
    assert.equal(ex.status, 'FILLED');
    const asRow = (await query(`SELECT status, resolution, resolution_method, actual_pnl::float AS actual_pnl, broker_pnl::float AS broker_pnl FROM active_setups WHERE id = $1`, [s.id])).rows[0];
    assert.equal(asRow.status, 'RESOLVED');
    assert.equal(asRow.resolution, 'TARGET_HIT');
    assert.equal(asRow.resolution_method, 'PROFIT_LOCK');
    assert.equal(asRow.actual_pnl, asRow.broker_pnl);
    inv(ctx.fake);
  });
});

await scenario('J146 9: restart mid-trade with killSwitch HALTED -> missed bars walked, peak restored, no duplicate stop', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    // Before restart: bar at t-4m hits 25300 (+700pt -> lock 25475). Not t-5m: a bar exactly 5 minutes old is past the stale-feed limit
    // (ovnProfitLock.js: latestAgeMin > staleBarMinutes, checked only while the futures feed is open), so this scenario failed whenever the
    // harness ran in market hours and passed at night and on weekends (found 2026-12-07 11:30 ET, two runs).
    const t5 = etBarTs(-4);
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(t5, 25300)] };
      return realQuery(sql, params);
    });
    try {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      await ctx.settle();
    } finally { setQueryInterceptor(null); }
    assert.equal(ctx.fake.workingStops('BUY')[0].price1, 25475);

    // Simulate process restart: killSwitch HALTED! During downtime bars t-3m (25200 = +800pt -> lock 25400) and t-1m (25350 = +650pt) closed.
    realSwitch.halt('boot-restart-test', 'system-boot');
    assert.equal(realSwitch.isArmed(), false);
    const t3 = etBarTs(-3), t1 = etBarTs(-1);
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(t3, 25200), makeBar(t1, 25350)] };
      return realQuery(sql, params);
    });
    try {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25340) });
      await ctx.settle();
    } finally { setQueryInterceptor(null); }
    const lk = await ovnLock.getOvnLockState(s.id);
    assert.equal(lk.peak_fav_pts, 800, 'peak restored across missed bars');
    assert.equal(lk.lock_stop_price, 25400, 'lock ratcheted to 25400 despite pullback to 25350');
    assert.equal(ctx.fake.workingStops('BUY').length, 1, 'no duplicate stop');
    assert.equal(ctx.fake.workingStops('BUY')[0].price1, 25400);
    inv(ctx.fake);
  });
});

await scenario('J146 10: LOGON reconcile during PENDING_CANCEL / PENDING_CANCEL_REPLACE -> no unknownToApp halt', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    ctx.fake.rejectNext.push((p) => (p.action === 'CANCEL' ? 'DELAY_CANCEL' : undefined));
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-1), 25300)] };
      return realQuery(sql, params);
    });
    try {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
    } finally { setQueryInterceptor(null); }
    assert.equal((await rows(s.id, 'STOP'))[0].status, 'PENDING_CANCEL');

    // placeExitOrder must defer 1 poll while stop move is pending
    const exDef = await rec.placeExitOrder(ctx.fake, { setupId: s.id, ...ACCT });
    assert.equal(exDef.action, 'DEFERRED_STOP_MOVE_PENDING');

    // LOGON reconcile sees stop open at broker and PENDING_CANCEL in DB -> clean, NO halt!
    const rLogon = await rec.runReconciliation(ctx.fake, realSwitch, ACCT.symbol, 'LOGON');
    assert.equal(rLogon.reconciliationReport.unknownToApp.length, 0);
    assert.equal(rLogon.reconciliationReport.clean, true);
    assert.equal(realSwitch.isArmed(), true, 'no false UNKNOWN-TO-APP halt');

    // Finish cancel -> S<id>R1 placed -> invariant holds
    ctx.fake.confirmCancel(`S${s.id}`);
    await ctx.settle();
    assert.equal(ctx.fake.workingStops('BUY')[0].price1, 25475);
    inv(ctx.fake);
  });
});

await scenario('J146 11: resolver ignores stale initial stop once lock armed, keeps 14:30 timeout, resolves PROFIT_LOCK on lock fill', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    // 11a: Lock armed -> resolver must NOT stop out against initial 26400 if a bar touches 26400, and keeps 14:30 timeout
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400, expiresOffsetMin: -1 });
    await query(`INSERT INTO ovn_profit_lock_state (setup_id, peak_fav_pts, triggered_at, lock_stop_price, last_bar_ts) VALUES ($1, 700, NOW()::timestamp, 25475, NOW()::timestamp)`, [s.id]);
    await query(`UPDATE order_placements SET price1 = 25475 WHERE setup_id = $1 AND purpose = 'STOP'`, [s.id]);
    // Set fired_at before expires_at and supply a bar at 25450 (or even an aberrant bar touching 26400) before expires_at
    const barTs = etBarTs(-2);
    await query(`UPDATE active_setups SET fired_at = $2::timestamp - interval '10 hours', expires_at = $2::timestamp + interval '1 minute' WHERE id = $1`, [s.id, barTs]);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '10 seconds' WHERE id = $1`, [s.id]);
    await withSyntheticBars([makeBar(barTs, 25450, 25450, 26410, 25440)], async () => {
      const n = await resolveSetupsByPrice(null);
      assert.equal(n, 1);
    });
    const rTimeout = (await query(`SELECT status, resolution, resolution_method FROM active_setups WHERE id = $1`, [s.id])).rows[0];
    assert.equal(rTimeout.status, 'RESOLVED');
    assert.equal(rTimeout.resolution, 'TIME_EXPIRED');
    assert.equal(rTimeout.resolution_method, 'TIMEOUT_EXIT');
    // Close via sweepExits
    await sweepMod.sweepRealOrders(ctx.fake);
    await ctx.settle();
    inv(ctx.fake);

    // 11b: Lock stop fills -> resolves active_setups immediately with PROFIT_LOCK & broker_pnl
    await resetHarnessTables(query);
    ctx.fake = new FakeDtc();
    ctx.fake.on('orderUpdate', (m) => { ctx.track(rec.handleOrderUpdate(m, ctx.fake).catch(() => {})); });
    const s2 = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-1), 25300)] };
      return realQuery(sql, params);
    });
    try {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      await ctx.settle();
    } finally { setQueryInterceptor(null); }
    ctx.fake.fillWorking(`S${s2.id}R1`, 25475, true);
    await ctx.settle();
    const as2 = (await query(`SELECT status, resolution, resolution_method, actual_pnl::float AS actual_pnl, broker_pnl::float AS broker_pnl FROM active_setups WHERE id = $1`, [s2.id])).rows[0];
    assert.equal(as2.status, 'RESOLVED');
    assert.equal(as2.resolution, 'TARGET_HIT');
    assert.equal(as2.resolution_method, 'PROFIT_LOCK');
    assert.equal(as2.broker_pnl, 1048);
    assert.equal(as2.actual_pnl, 1048);
    inv(ctx.fake);
  });
});

await scenario('J146 12: SHORT (default) vs config-enabled LONG symmetry + SIM1_STEPDOWN re-add eligibility', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false', DTC_AUTO_REARM_SAFE: 'true' }, async () => {
    // Default config ignores LONG
    const sLong = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_LONG', side: 'BUY', entryPx: 26000, stopLevel: 25600 });
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-2), 26700)] };
      return realQuery(sql, params);
    });
    try {
      const rDefault = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(26690) });
      assert.equal(rDefault.results[0].action, 'SKIP_DIRECTION_DISABLED');

      // With config-enabled LONG: moves stop UP to 26000 + 0.75 * 700 = 26525
      const rLong = await ovnLock.sweepOvnProfitLock(ctx.fake, {
        allowedDirections: new Set(['SHORT', 'LONG']),
        fetchLastTradeFn: async () => liveHealth(26690),
      });
      assert.equal(rLong.results[0].action, 'CANCEL_SENT');
      await ctx.settle();
    } finally { setQueryInterceptor(null); }
    assert.equal(ctx.fake.workingStops('SELL')[0].price1, 26525);
    inv(ctx.fake);

    // SIM1_STEPDOWN re-add check: SHORT lifted (INSUFFICIENT) -> eligible; LONG stays DEMOTED -> blocked
    eligMod.__setSim1StepdownForTest(['OVERNIGHT_ORDERFLOW_LONG']);
    try {
      assert.equal(eligMod.isMarketMechanicsSimExempt('OVERNIGHT_ORDERFLOW_SHORT'), true);
      assert.equal(eligMod.isMarketMechanicsSimExempt('OVERNIGHT_ORDERFLOW_LONG'), false);
      const eShort = await isOrderEligible('OVERNIGHT_ORDERFLOW_SHORT');
      const eLong = await isOrderEligible('OVERNIGHT_ORDERFLOW_LONG');
      assert.equal(eShort.eligible, true);
      assert.equal(eLong.eligible, false);
      assert.match(eLong.reason, /SIM1_STEPDOWN/);
    } finally {
      eligMod.__resetSim1StepdownForTest();
    }
  });
});

await scenario('J146 13: non-OVN open trade (AMT_TELL_SHORT) untouched + 14:30 timeout already resolved blocks duplicate cv-030', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const tellId = await enterAndFill(ctx, { type: 'AMT_TELL_SHORT', side: 'SELL', entryPx: 30000, stopLevel: 30020 });
    const r = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(29900) });
    assert.equal(r.checked, 0, 'non-OVN setups untouched by OVN profit lock');
    assert.equal(ctx.fake.workingStops('BUY')[0].price1, 30020);
    ctx.fake.fillWorking(`S${tellId}`, 30020, true);
    await ctx.settle();

    // 14:30 timeout resolved first -> sweepOvnProfitLock must NOT overwrite TIMEOUT_EXIT with PROFIT_LOCK
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    await query(`UPDATE active_setups SET status='RESOLVED', resolution='TIME_EXPIRED', resolution_method='TIMEOUT_EXIT', resolved_at=NOW()::timestamp WHERE id=$1`, [s.id]);
    const rAfterTimeout = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25300) });
    assert.equal(rAfterTimeout.checked, 0, 'already-resolved 14:30 timeout row is not touched by lock');
    const asRow = (await query(`SELECT resolution_method FROM active_setups WHERE id=$1`, [s.id])).rows[0];
    assert.equal(asRow.resolution_method, 'TIMEOUT_EXIT');
    await sweepMod.sweepRealOrders(ctx.fake);
    await ctx.settle();
    inv(ctx.fake);
  });
});

// ---- J151: F1–F4 and J149 Review Note Fixes -------------------------------------------------------------------------------------

await scenario('J151 F1a: OrderUpdateReason=7 with multiplier unavailable never stores unscaled Price1, keeps pending, confirms on retry', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'true' }, async () => {
    _resetPriceMultiplierCacheForTests();
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });

    // Simulate multiplier becoming unavailable right when OrderUpdateReason=7 arrives with x100 Price1 (2547500)
    _resetPriceMultiplierCacheForTests();
    ctx.fake.multiplier = null;
    ctx.fake.rejectNext.push((p) => (p.action === 'CANCEL_REPLACE' ? 'COMPLETE_RAW_SCALED' : undefined));

    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-2), 25300)] };
      return realQuery(sql, params);
    });
    try {
      const r1 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      assert.equal(r1.results[0].action, 'CANCEL_REPLACE_SENT');
      await ctx.settle();

      const stopsAfter1 = await rows(s.id, 'STOP');
      assert.equal(stopsAfter1[0].price1, 26400, 'must NOT store unscaled 2547500; old price1 preserved');
      assert.equal(stopsAfter1[0].status, 'PENDING_CANCEL_REPLACE', 'move kept pending until multiplier available');

      // Subsequent poll while multiplier still unavailable must NOT resend CANCEL_REPLACE in a loop
      const crCountBefore = ctx.fake.cancelReplaces.length;
      const r2 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      assert.equal(r2.results[0].action, 'DEFER_PENDING_CANCEL_REPLACE');
      assert.equal(ctx.fake.cancelReplaces.length, crCountBefore, 'zero duplicate cancel-replace resends');

      // Now multiplier recovers (0.01) -> retry confirms from cached reason=7 / snapshot without resending CANCEL_REPLACE!
      _resetPriceMultiplierCacheForTests();
      ctx.fake.multiplier = 0.01;
      const r3 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      assert.equal(r3.results[0].action, 'NOOP_AT_LOCK');
      assert.equal(ctx.fake.cancelReplaces.length, crCountBefore, 'resolved via retry/snapshot with 0 extra CANCEL_REPLACE');
      const stopsAfter3 = await rows(s.id, 'STOP');
      assert.equal(stopsAfter3[0].status, 'OPEN');
      assert.equal(stopsAfter3[0].price1, 25475);
    } finally {
      setQueryInterceptor(null);
      _resetPriceMultiplierCacheForTests();
    }
    inv(ctx.fake);
  });
});

await scenario('J151 F1b: OrderUpdateReason=7 with Price1<=0 preserves price1 (never null) and bounds re-sends with back-off', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'true' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    // Force broker snapshot Price1=0 too so snapshot confirm also sees 0
    ctx.fake.behaviours.push((p) => (p.action === 'CANCEL_REPLACE' ? 'COMPLETE_ZERO_PRICE' : undefined));
    const origReqOpen = ctx.fake.requestOpenOrders.bind(ctx.fake);
    ctx.fake.requestOpenOrders = () => {
      ctx.fake.requestsOpenOrders++;
      setImmediate(() => {
        for (const o of ctx.fake.book.values()) ctx.fake.emit('orderUpdate', ctx.fake._msg(o, 4, { OrderUpdateReason: 1, Price1: 0 }));
        ctx.fake.emit('orderUpdate', { Type: 301, OrderUpdateReason: 1, ServerOrderID: '', ClientOrderID: '', NoOrders: 1, OrderStatus: 0 });
      });
    };

    const baseNow = Date.now();
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-1), 25300)] };
      return realQuery(sql, params);
    });
    try {
      const liveAt = (t) => ({ state: 'LIVE', lastPrice: 25310, lastTick: fmtEtText(t - 300) });
      // Attempt 1
      const r1 = await ovnLock.sweepOvnProfitLock(ctx.fake, { nowMs: baseNow, fetchLastTradeFn: async () => liveAt(baseNow), moveBackoffBaseMs: 30000, maxMoveResends: 2 });
      assert.equal(r1.results[0].action, 'CANCEL_REPLACE_SENT');
      await ctx.settle();
      const st1 = (await rows(s.id, 'STOP'))[0];
      assert.equal(st1.price1, 26400, 'Price1<=0 must preserve old price1 (not null or 0)');

      // Immediate poll (within 30s back-off) -> deferred by back-off
      const rBackoff = await ovnLock.sweepOvnProfitLock(ctx.fake, { nowMs: baseNow + 15000, fetchLastTradeFn: async () => liveAt(baseNow + 15000), moveBackoffBaseMs: 30000, maxMoveResends: 2 });
      assert.equal(rBackoff.results[0].action, 'DEFER_MOVE_BACKOFF');
      assert.equal(ctx.fake.cancelReplaces.length, 1);

      // Past 30s back-off -> Attempt 2
      const r2 = await ovnLock.sweepOvnProfitLock(ctx.fake, { nowMs: baseNow + 31000, fetchLastTradeFn: async () => liveAt(baseNow + 31000), moveBackoffBaseMs: 30000, maxMoveResends: 2 });
      assert.equal(r2.results[0].action, 'CANCEL_REPLACE_SENT');
      await ctx.settle();
      assert.equal(ctx.fake.cancelReplaces.length, 2);

      // Past 60s back-off -> capped at maxMoveResends=2 -> NOOP_MOVE_MAX_RETRIES (never loops!)
      const rCap = await ovnLock.sweepOvnProfitLock(ctx.fake, { nowMs: baseNow + 200000, fetchLastTradeFn: async () => liveAt(baseNow + 200000), moveBackoffBaseMs: 30000, maxMoveResends: 2 });
      assert.equal(rCap.results[0].action, 'NOOP_MOVE_MAX_RETRIES');
      assert.equal(ctx.fake.cancelReplaces.length, 2);
    } finally {
      setQueryInterceptor(null);
      ctx.fake.requestOpenOrders = origReqOpen;
    }
    // Pure scaleReportedPrice1 checks
    assert.deepEqual(rec.scaleReportedPrice1(2547500, 26400, null), { ok: false, price1: null, reason: 'multiplier_unavailable' });
    assert.deepEqual(rec.scaleReportedPrice1(0, 26400, 0.01), { ok: false, price1: null, reason: 'non_positive_price1' });
    assert.deepEqual(rec.scaleReportedPrice1(2547500, 26400, 0.01), { ok: true, price1: 25475, reason: null });
    assert.deepEqual(rec.scaleReportedPrice1(25475, 26400, 0.01), { ok: true, price1: 25475, reason: null });
    inv(ctx.fake);
  });
});

await scenario('J151 F2: spike bar B0 then normal B1 one minute later -> B0 skipped permanently, NO lock, NO exit', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    const tB0 = etBarTs(-2);
    const tB1 = etBarTs(-1);

    // Poll 1: spike bar B0 (25200, +800pt) disagrees with live 25990 -> holds
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(tB0, 25200)] };
      return realQuery(sql, params);
    });
    try {
      const r1 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25990) });
      assert.equal(r1.results[0].action, 'HOLD_LIVE_BAR_DISAGREE');
      assert.equal(await ovnLock.isOvnLockArmed(s.id), false);
    } finally { setQueryInterceptor(null); }

    // Poll 2 (1 min later): barsQ returns [B0 (25200), B1 (25985)] while live is 25985.
    // Every bar in batch is checked -> B0 is skipped permanently (logged + alarm) and NEVER arms lock or fires cv-030!
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(tB0, 25200), makeBar(tB1, 25985)] };
      return realQuery(sql, params);
    });
    try {
      const r2 = await ovnLock.sweepOvnProfitLock(ctx.fake, {
        fetchLastTradeFn: async () => liveHealth(25985),
        runExitSweep: true,
      });
      assert.equal(r2.results[0].action, 'NOOP_NOT_TRIGGERED');
    } finally { setQueryInterceptor(null); }

    assert.equal(await ovnLock.isOvnLockArmed(s.id), false, 'spike B0 must never arm lock');
    assert.equal(ctx.fake.cancels.length, 0, 'no stop move sent');
    assert.equal((await rows(s.id, 'EXIT')).length, 0, 'no cv-030 exit sent');
    assert.equal(ctx.fake.workingStops('BUY')[0].price1, 26400);
    const lk = await ovnLock.getOvnLockState(s.id);
    assert.equal(lk.peak_fav_pts, 15, 'only normal B1 (26000-25985=15) walked');
    assert.equal(lk.lock_stop_price, null);
    assert.ok((await gates('OVN_LOCK_LIVE_BAR_DISAGREE')).length >= 1, 'disagree alarm persisted');
    const evs = (await query(`SELECT event_type FROM ovn_profit_lock_events WHERE setup_id=$1 AND event_type='LIVE_BAR_DISAGREE'`, [s.id])).rows;
    assert.ok(evs.length >= 2, 'hold and permanent skip events logged');

    // Interior spike in batch without live price -> also skipped via neighbour check
    await resetHarnessTables(query);
    ovnLock._resetOvnLockAlarmsForTests();
    ctx.fake = new FakeDtc();
    ctx.fake.on('orderUpdate', (m) => { ctx.track(rec.handleOrderUpdate(m, ctx.fake).catch(() => {})); });
    const s2 = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    const t0 = etBarTs(-3), t1 = etBarTs(-2), t2 = etBarTs(-1);
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(t0, 25990), makeBar(t1, 25200), makeBar(t2, 25985)] };
      return realQuery(sql, params);
    });
    try {
      const rBatch = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => null });
      assert.equal(rBatch.results[0].action, 'NOOP_NOT_TRIGGERED');
    } finally { setQueryInterceptor(null); }
    assert.equal(await ovnLock.isOvnLockArmed(s2.id), false);
    inv(ctx.fake);
  });
});

await scenario('J151 F3: fillPriceRepair sets last_update_at later -> bar-walk uses durable fill time, no bars skipped', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    _resetPriceMultiplierCacheForTests();
    ctx.fake.multiplier = null; // multiplier unavailable at entry fill time -> avg_fill_price stays NULL
    const s = await seedOvnSetup({ setupType: 'OVERNIGHT_ORDERFLOW_SHORT', entryLevel: 26000, stopLevel: 26400, firedOffsetMin: 60 });
    await rec.placeEntryOrder(ctx.fake, { setupId: s.id, entryPrice: 26000, side: 'SELL', quantity: 1, ...ACCT });
    await ctx.settle();
    ctx.fake.fillWorking(`E${s.id}`, 26000, true);
    await ctx.settle();

    assert.equal((await query(`SELECT avg_fill_price FROM order_placements WHERE setup_id=$1 AND purpose='ENTRY'`, [s.id])).rows[0].avg_fill_price, null);

    // Backdate entry submission and the FILLED order_placements_updates row to 10 minutes ago
    await query(`UPDATE order_placements SET submitted_at = (NOW() AT TIME ZONE 'America/New_York') - interval '10 minutes', last_update_at = (NOW() AT TIME ZONE 'America/New_York') - interval '10 minutes' WHERE setup_id=$1 AND purpose='ENTRY'`, [s.id]);
    await query(`UPDATE order_placements_updates SET received_at = (NOW() AT TIME ZONE 'America/New_York') - interval '10 minutes' WHERE client_order_id = $1`, [`E${s.id}`]);

    // Now fillPriceRepair repairs avg_fill_price at NOW(), updating order_placements.last_update_at = now()!
    _resetPriceMultiplierCacheForTests();
    ctx.fake.multiplier = 1;
    const rep = await repairNullFillPrices(ctx.fake);
    assert.equal(rep.repaired, 1);

    const t5 = etBarTs(-5);
    const t1 = etBarTs(-1);
    const allBars = [makeBar(t5, 25300), makeBar(t1, 25320)];
    // Enforce the SQL $1 (entryMinuteTs) filter in the mock, just like PostgreSQL!
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) {
        if (params && params.length >= 1) {
          const entryMin = String(params[0]).slice(0, 19);
          return { rows: allBars.filter((b) => b.ts >= entryMin) };
        }
        return { rows: [allBars[allBars.length - 1]] };
      }
      return realQuery(sql, params);
    });
    try {
      const r = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      assert.equal(r.results[0].action, 'CANCEL_SENT');
      await ctx.settle();
    } finally { setQueryInterceptor(null); }

    const lk = await ovnLock.getOvnLockState(s.id);
    assert.ok(lk && lk.peak_fav_pts === 700, 'bar at t-5m between fill (t-10m) and repair (t0) must NOT be skipped');
    assert.equal(lk.lock_stop_price, 25475);
  });
});

await scenario('J151 F4: OFF-path / NON-OVN setup behavior is unchanged (PENDING_CANCEL -> no halt, no exit defer, reconcile clean)', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'false' }, async () => {
    // 1) NON-OVN setup whose stop is stuck PENDING_CANCEL after a failed exit -> old UNPROTECTED behaviour, NO flattenAndHalt!
    const id = await enterAndFill(ctx, { type: 'HARNESS_TEST', side: 'BUY', entryPx: 30000, stopLevel: 29990 });
    await query(`UPDATE order_placements SET status = 'PENDING_CANCEL' WHERE setup_id = $1 AND purpose = 'STOP'`, [id]);
    await query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, symbol, exchange, side, order_type, quantity, trade_account, status)
                 VALUES ($1, 'EXIT', $2, 'MNQZ26.CME', '', 'SELL', 'MARKET', 1, 'TEST-ACCT', 'REJECTED')`, [id, `X${id}-fail`]);
    await backdate(id, 90);

    // Pure classifyProtection: PENDING_CANCEL without active OVN move -> UNPROTECTED (old behaviour)
    assert.equal(prot.classifyProtection({ entry: { filled_quantity: 1, position_open: true }, stops: [{ status: 'PENDING_CANCEL' }], exits: [{ status: 'REJECTED' }], targets: [] }), 'UNPROTECTED');
    assert.equal(prot.classifyProtection({ entry: { filled_quantity: 1, position_open: true }, stops: [{ status: 'PENDING_CANCEL' }], exits: [], targets: [], ovnLockMoveActive: true }), 'STOP_CANCELING');

    // runProtectionSweep (within verify interval, now=1000) must NOT flattenAndHalt (STOP_RACE_LOST on unique live stop index, kill switch remains ARMED)
    const sw = await prot.runProtectionSweep(ctx.fake, { ...sweepOpts(), now: () => 1000 });
    assert.equal(sw.results[0].action, 'STOP_RACE_LOST');
    assert.equal(realSwitch.isArmed(), true, 'non-OVN stuck PENDING_CANCEL must NOT halt kill switch');
    assert.equal((await gates('SIERRA_UNPROTECTED_FLATTEN')).length, 0);

    // 2) Reconciliation report with PENDING_CANCEL on NON-OVN setup -> no unknownToApp halt
    const recRes = await rec.runReconciliation(ctx.fake, realSwitch, ACCT.symbol, 'LOGON');
    assert.equal(recRes.reconciliationReport.unknownToApp.length, 0);
    assert.equal(recRes.reconciliationReport.clean, true);
    assert.equal(realSwitch.isArmed(), true);

    // 3) Exit placement on NON-OVN setup with STOP PENDING_CANCEL is NOT deferred
    const ex = await rec.placeExitOrder(ctx.fake, { setupId: id, ...ACCT });
    assert.notEqual(ex.action, 'DEFERRED_STOP_MOVE_PENDING');
    assert.equal(ex.action, 'FLATTENED');
    await ctx.settle();

    // 4) Even with OVN_PROFIT_LOCK=true, a NON-OVN setup with PENDING_CANCEL is still NOT deferred / NOT STOP_CANCELING!
    await resetHarnessTables(query);
    prot._resetProtectionSweepStateForTests();
    ctx.fake.book.clear();
    ctx.fake.setPosition(0);
    ctx.fake.sent.length = 0;
    ctx.fake.cancels.length = 0;
    await withOvnEnv({ OVN_PROFIT_LOCK: 'true' }, async () => {
      const id2 = await enterAndFill(ctx, { type: 'AMT_TELL_SHORT', side: 'SELL', entryPx: 30000, stopLevel: 30020 });
      await query(`UPDATE order_placements SET status = 'PENDING_CANCEL' WHERE setup_id = $1 AND purpose = 'STOP'`, [id2]);
      await backdate(id2, 90);
      const sw2 = await prot.runProtectionSweep(ctx.fake, { ...sweepOpts(), now: () => 1000 });
      assert.equal(sw2.results[0].action, 'STOP_RACE_LOST');
      assert.equal(realSwitch.isArmed(), true, 'non-OVN setup even when flag ON uses old behaviour');
      const ex2 = await rec.placeExitOrder(ctx.fake, { setupId: id2, ...ACCT });
      assert.equal(ex2.action, 'FLATTENED', 'non-OVN setup never gets DEFERRED_STOP_MOVE_PENDING');
      await ctx.settle();
    });
    inv(ctx.fake);
  });
});

await scenario('J151 Notes: broker_pnl NULL stop fill deferred to fillPriceRepair; reason=10 dead snapshot repairs immediately; verify price guard', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    // Note 1: Locked STOP fills while multiplier is NULL -> broker_pnl NULL -> row stays ACTIVE (not NULL actual_pnl), then fillPriceRepair resolves + syncs actual_pnl
    const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    setQueryInterceptor(async (sql, params, realQuery) => {
      if (/FROM price_bars_primary/i.test(sql)) return { rows: [makeBar(etBarTs(-2), 25300)] };
      return realQuery(sql, params);
    });
    try {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25310) });
      await ctx.settle();
    } finally { setQueryInterceptor(null); }

    _resetPriceMultiplierCacheForTests();
    ctx.fake.multiplier = null;
    ctx.fake.fillWorking(`S${s.id}R1`, 25475, true);
    await ctx.settle();

    // broker_pnl is NULL -> must NOT resolve with actual_pnl=NULL and wrong STOP_HIT
    const asBeforeRepair = (await query(`SELECT status, resolution, actual_pnl FROM active_setups WHERE id = $1`, [s.id])).rows[0];
    assert.equal(asBeforeRepair.status, 'ACTIVE');
    assert.equal(asBeforeRepair.actual_pnl, null);

    // resolveSetupsByPrice must leave it ACTIVE for repair (not overwrite with TIME_EXPIRED)
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '5 seconds' WHERE id = $1`, [s.id]);
    await withSyntheticBars([makeBar(etBarTs(-1), 25460)], async () => {
      await resolveSetupsByPrice(null);
    });
    assert.equal((await query(`SELECT status FROM active_setups WHERE id = $1`, [s.id])).rows[0].status, 'ACTIVE');

    // Now fillPriceRepair restores STOP avg_fill_price -> computes broker_pnl=1048 -> resolves PROFIT_LOCK/TARGET_HIT with actual_pnl=1048!
    _resetPriceMultiplierCacheForTests();
    ctx.fake.multiplier = 1;
    const rep = await repairNullFillPrices(ctx.fake);
    assert.equal(rep.repaired, 1);
    const asAfterRepair = (await query(`SELECT status, resolution, resolution_method, broker_pnl::float AS broker_pnl, actual_pnl::float AS actual_pnl FROM active_setups WHERE id = $1`, [s.id])).rows[0];
    assert.equal(asAfterRepair.status, 'RESOLVED');
    assert.equal(asAfterRepair.resolution, 'TARGET_HIT');
    assert.equal(asAfterRepair.resolution_method, 'PROFIT_LOCK');
    assert.equal(asAfterRepair.broker_pnl, 1048);
    assert.equal(asAfterRepair.actual_pnl, 1048);
    inv(ctx.fake);
  });

  // Note 2: OrderUpdateReason=10 with snapshotConfirmedDead=true -> repairProtection runs immediately
  await resetHarnessTables(query);
  ctx.fake = new FakeDtc();
  const pending2 = [];
  ctx.fake.on('orderUpdate', (m) => { pending2.push(rec.handleOrderUpdate(m, ctx.fake).catch((e) => console.error('  handler error:', e.message))); });
  const settle2 = async (ms = 60) => { for (let i = 0; i < 30; i++) { const n = pending2.length; await Promise.all(pending2); await new Promise((r) => setTimeout(r, ms)); if (pending2.length === n) break; } };
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'true' }, async () => {
    const s2 = await seedOvnSetup({ setupType: 'OVERNIGHT_ORDERFLOW_SHORT', entryLevel: 26000, stopLevel: 26400 });
    await rec.placeEntryOrder(ctx.fake, { setupId: s2.id, entryPrice: 26000, side: 'SELL', quantity: 1, ...ACCT });
    await settle2();
    ctx.fake.fillWorking(`E${s2.id}`, 26000, true);
    await settle2();
    await query(`INSERT INTO ovn_profit_lock_state (setup_id, peak_fav_pts, triggered_at, lock_stop_price, last_bar_ts) VALUES ($1, 700, NOW()::timestamp, 25475, NOW()::timestamp)`, [s2.id]);
    const stopRow = (await rows(s2.id, 'STOP'))[0];
    // Vanish stop from broker book, then emit OrderUpdateReason=10 OrderStatus=9 -> snapshotConfirmedDead=true -> immediate repair at 25475!
    ctx.fake.vanish(stopRow.client_order_id);
    ctx.fake.cancelReplaceOrder({ serverOrderId: '9999', clientOrderId: stopRow.client_order_id, price1: 25475, quantity: 0, tradeAccount: ACCT.tradeAccount });
    await settle2();
    const stops2 = await rows(s2.id, 'STOP');
    assert.equal(stops2.length, 2, 'repairProtection ran immediately without waiting for protection sweep');
    assert.equal(stops2[0].status, 'REJECTED');
    assert.equal(stops2[1].client_order_id, `S${s2.id}R1`);
    assert.equal(stops2[1].status, 'OPEN');
    assert.equal(stops2[1].price1, 25475);
    inv(ctx.fake);
  });

  // Note 3: verify_sim1_cancel_replace.mjs price guard rejects marketable or <2000pt prices
  assert.equal(validateVerifyPrice({ price1: 10000, lastPrice: 25000 }).ok, true);
  assert.throws(() => validateVerifyPrice({ price1: 25000, lastPrice: 25000 }), /Refusing marketable/);
  assert.throws(() => validateVerifyPrice({ price1: 23000, lastPrice: 25000 }), /< required 2000pt/);
  assert.throws(() => validateVerifyPrice({ price1: 10000, lastPrice: null }), /last trade price unavailable/);
});

// ---- J157: Early-close flatten & entry cutoff (Amendment 1, J156 Q5 1-8) ----------------------------------------------------------
const mcal = await imp('server/services/marketCalendar.js');
const ecf = await imp('server/services/earlyCloseFlatten.js');
const swGate = await imp('server/services/sierraChart/sim1SwitchGate.js');
const stratCore = await imp('server/services/strategyOrderCore.js');

async function withEarlyCloseEnv(val, fn) {
  const prev = process.env.EARLY_CLOSE_FLATTEN;
  if (val === undefined) delete process.env.EARLY_CLOSE_FLATTEN;
  else process.env.EARLY_CLOSE_FLATTEN = val;
  try { return await fn(); } finally {
    if (prev === undefined) delete process.env.EARLY_CLOSE_FLATTEN;
    else process.env.EARLY_CLOSE_FLATTEN = prev;
  }
}

await scenario('J157 1: calendar matrix (2026-12-24, 2026-07-03, 2026-09-07, 2026-07-02 normal, 2026-12-25 closed, normal weekday, 2027)', async () => {
  assert.equal(mcal.ENTRY_CUTOFF_BEFORE_CME_CLOSE_MIN, 15);
  assert.equal(mcal.PRE_FLATTEN_BEFORE_CME_CLOSE_MIN, 5);
  assert.deepEqual(mcal.getSessionCloseInfo('2026-12-24'), { rthCloseEtMin: 780, cmeCloseEtMin: 795, kind: 'EQUITY_EARLY' });
  assert.equal(mcal.entryCutoffEtMin('2026-12-24'), 780);
  assert.equal(mcal.flattenEtMin('2026-12-24'), 790);

  assert.deepEqual(mcal.getSessionCloseInfo('2026-07-03'), { rthCloseEtMin: null, cmeCloseEtMin: 780, kind: 'CME_HOLIDAY_HALT' });
  assert.equal(mcal.entryCutoffEtMin('2026-07-03'), 765);
  assert.equal(mcal.flattenEtMin('2026-07-03'), 775);

  assert.deepEqual(mcal.getSessionCloseInfo('2026-09-07'), { rthCloseEtMin: null, cmeCloseEtMin: 780, kind: 'CME_HOLIDAY_HALT' });
  assert.equal(mcal.entryCutoffEtMin('2026-09-07'), 765);
  assert.equal(mcal.flattenEtMin('2026-09-07'), 775);

  assert.deepEqual(mcal.getSessionCloseInfo('2026-07-02'), { rthCloseEtMin: 960, cmeCloseEtMin: 1020, kind: 'NORMAL' });
  assert.equal(mcal.entryCutoffEtMin('2026-07-02'), null);
  assert.equal(mcal.flattenEtMin('2026-07-02'), null);
  assert.equal(mcal.getEarlyCloseMinute('2026-07-02'), null);

  assert.deepEqual(mcal.getSessionCloseInfo('2026-12-25'), { rthCloseEtMin: null, cmeCloseEtMin: null, kind: 'FULL_CLOSED' });
  assert.equal(mcal.entryCutoffEtMin('2026-12-25'), null);
  assert.equal(mcal.flattenEtMin('2026-12-25'), null);

  assert.deepEqual(mcal.getSessionCloseInfo('2026-11-25'), { rthCloseEtMin: 960, cmeCloseEtMin: 1020, kind: 'NORMAL' });
  assert.equal(mcal.entryCutoffEtMin('2026-11-25'), null);
  assert.equal(mcal.flattenEtMin('2026-11-25'), null);

  // 2027 dates
  assert.deepEqual(mcal.getSessionCloseInfo('2027-07-02'), { rthCloseEtMin: 960, cmeCloseEtMin: 1020, kind: 'NORMAL' });
  assert.deepEqual(mcal.getSessionCloseInfo('2027-07-05'), { rthCloseEtMin: null, cmeCloseEtMin: 780, kind: 'CME_HOLIDAY_HALT' });
  assert.deepEqual(mcal.getSessionCloseInfo('2027-11-26'), { rthCloseEtMin: 780, cmeCloseEtMin: 795, kind: 'EQUITY_EARLY' });
  assert.deepEqual(mcal.getSessionCloseInfo('2027-12-24'), { rthCloseEtMin: null, cmeCloseEtMin: null, kind: 'FULL_CLOSED' });

  // Backward compatibility of getEarlyCloseMinute
  assert.equal(mcal.getEarlyCloseMinute('2026-11-27'), 780);
  assert.equal(mcal.getEarlyCloseMinute('2026-12-24'), 780);
  assert.equal(mcal.getEarlyCloseMinute('2026-07-03'), null);
});

await scenario('J157 2: entry cutoff gate (flag OFF vs ON, normal vs early close, sweepEntries + sim1SwitchGate + strategyOrderCore)', async (ctx) => withFadeGateOff(async () => {
  const earlyLate = new Date('2026-12-24T13:05:00-05:00');
  const normalLate = new Date('2026-11-25T13:05:00-05:00');
  const haltLate = new Date('2026-07-03T12:45:00-04:00');

  // Flag OFF (default): never blocks
  await withEarlyCloseEnv(undefined, async () => {
    assert.equal(ecf.isEarlyCloseEntryBlocked(earlyLate).blocked, false);
    const res = await ecf.preFlattenForEarlyClose(null, { now: new Date('2026-12-24T13:10:00-05:00') });
    assert.equal(res.skipped, 'disabled');
  });

  // Flag ON: normal day 13:05 proceeds; early-close 13:05 & halt 12:45 block
  await withEarlyCloseEnv('true', async () => {
    assert.equal(ecf.isEarlyCloseEntryBlocked(normalLate).blocked, false);
    assert.equal(ecf.isEarlyCloseEntryBlocked(earlyLate).blocked, true);
    assert.equal(ecf.isEarlyCloseEntryBlocked(haltLate).blocked, true);

    const gNorm = await swGate.passesSwitchHardSafetyGates({ setup_type: 'PD_VAH_FADE_SHORT', entry_zone_low: 30000, entry_zone_high: 30000, stop_level: 30020, t1_level: 29960, fired_at: '2026-11-25 13:05:00' }, { now: normalLate, refreshStepdown: false, checkLiveRiskGates: false });
    assert.equal(gNorm.passed, true, `unexpected block: ${gNorm.reason}`);

    const gEarly = await swGate.passesSwitchHardSafetyGates({ setup_type: 'PD_VAH_FADE_SHORT', entry_zone_low: 30000, entry_zone_high: 30000, stop_level: 30020, t1_level: 29960, fired_at: '2026-12-24 13:05:00' }, { now: earlyLate, refreshStepdown: false, checkLiveRiskGates: false });
    assert.equal(gEarly.passed, false);
    assert.equal(gEarly.reason, 'EARLY_CLOSE_ENTRY_CUTOFF');

    // sweepEntries blocks ACTIVE row at 13:05 on 2026-12-24 and places 0 orders
    const id = await seedSetup({ type: 'PD_VAH_FADE_SHORT', entryLevel: 30000, stopLevel: 30020 });
    await query(`UPDATE active_setups SET origin_status = 'ACTIVE', status = 'ACTIVE' WHERE id = $1`, [id]);
    await sweepMod.sweepEntries(ctx.fake, { now: earlyLate, checkEntryGatesFn: async () => ({ blocked: false }), evaluateDailyLossLimitFn: async () => ({ blocked: false }), eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }) });
    await ctx.settle();
    assert.equal((await rows(id, 'ENTRY')).length, 0);
    assert.equal((await gates('SIERRA_ENTRY_SKIP')).length, 1);
  });
  inv(ctx.fake);
}));

await scenario('J157 3: filled open Sim1 position flattened at flattenEtMin with zero post-close bars', async (ctx) => {
  await withEarlyCloseEnv('true', async () => {
    const id = await enterAndFill(ctx, { side: 'BUY', entryPx: 30000, stopLevel: 29990, type: 'PD_VAL_FADE_LONG' });
    await query(`UPDATE active_setups SET trade_date = '2026-12-24', origin_status = 'ACTIVE', status = 'ACTIVE' WHERE id = $1`, [id]);

    const pf = await ecf.preFlattenForEarlyClose(null, { now: new Date('2026-12-24T13:10:00-05:00'), currentPrice: 30015, dropToTimelineFn: async () => {} });
    assert.equal(pf.flattened, 1);
    assert.equal(pf.canceled, 0);

    const asRow = (await query(`SELECT status, resolution, resolution_method, actual_pnl::float AS actual_pnl, price_at_resolution::float AS price_at_resolution FROM active_setups WHERE id = $1`, [id])).rows[0];
    assert.equal(asRow.status, 'RESOLVED');
    assert.equal(asRow.resolution, 'TIME_EXPIRED');
    assert.equal(asRow.resolution_method, 'EARLY_CLOSE_FLAT');
    assert.equal(asRow.actual_pnl, 28); // (30015 - 30000) * $2 - $2 commission
    assert.equal(asRow.price_at_resolution, 30015);

    await sweepMod.sweepExits(ctx.fake);
    await ctx.settle();

    assert.equal(ctx.fake.position, 0);
    assert.equal(ctx.fake.workingStops().length, 0);
    assert.equal((await rows(id, 'EXIT')).length, 1);
    assert.equal((await rows(id, 'EXIT'))[0].status, 'FILLED');
    inv(ctx.fake);
  });
});

await scenario('J157 4: resting unfilled LIMIT + unfilled cluster sibling cleanup (cv-070)', async (ctx) => {
  await withEarlyCloseEnv('true', async () => {
    const id1 = await seedSetup({ type: 'PD_VAL_FADE_LONG', entryLevel: 29950, stopLevel: 29940 });
    await query(`UPDATE active_setups SET trade_date = '2026-12-24', origin_status = 'ACTIVE', status = 'ACTIVE' WHERE id = $1`, [id1]);
    await rec.placeEntryOrder(ctx.fake, { setupId: id1, entryPrice: 29950, side: 'BUY', quantity: 1, ...ACCT });
    await ctx.settle();

    const id2 = await seedSetup({ type: 'CAM_S3_FADE_LONG', entryLevel: 29940, stopLevel: 29930 });
    await query(`UPDATE active_setups SET trade_date = '2026-12-24', origin_status = 'ACTIVE', status = 'ACTIVE', is_cluster_primary = false WHERE id = $1`, [id2]);

    const pf = await ecf.preFlattenForEarlyClose(null, { now: new Date('2026-12-24T13:10:00-05:00'), currentPrice: 30000, dropToTimelineFn: async () => {} });
    assert.equal(pf.flattened, 0);
    assert.equal(pf.canceled, 2);

    for (const id of [id1, id2]) {
      const asRow = (await query(`SELECT status, resolution, resolution_method, actual_pnl FROM active_setups WHERE id = $1`, [id])).rows[0];
      assert.equal(asRow.status, 'EXPIRED');
      assert.equal(asRow.resolution, 'NOT_FILLED');
      assert.equal(asRow.resolution_method, 'EARLY_CLOSE_UNFILLED');
      assert.equal(asRow.actual_pnl, null);
    }

    await sweepMod.sweepExits(ctx.fake);
    await ctx.settle();
    assert.equal((await rows(id1, 'ENTRY'))[0].status, 'CANCELED');
    assert.equal(ctx.fake.book.size, 0);
    inv(ctx.fake);
  });
});

await scenario('J157 5: EARLY_CLOSE_FLAT / EARLY_CLOSE_UNFILLED never trip strategyOrderCore.checkGenericResolution', async (ctx) => {
  await withEarlyCloseEnv('true', async () => {
    const id1 = await enterAndFill(ctx, { side: 'SELL', entryPx: 30000, stopLevel: 30020, type: 'AMT_TELL_SHORT' });
    await query(`UPDATE active_setups SET trade_date = CURRENT_DATE, origin_status = 'ACTIVE', status = 'ACTIVE' WHERE id = $1`, [id1]);
    await ecf.preFlattenForEarlyClose(null, { now: new Date('2026-12-24T13:10:00-05:00'), currentPrice: 29990, dropToTimelineFn: async () => {} });
    await sweepMod.sweepExits(ctx.fake);
    await ctx.settle();

    const svc = stratCore.createStrategyService({
      logName: 'harness-amt',
      cfg: { enabled: true, pollMs: 5000 },
      pauseKindSql: "kind LIKE 'AMT\\_%'",
    });
    await svc.checkGenericResolution('AMT\\_TELL\\_%', 'AMT_GENERIC_RESOLUTION', { activeOriginOnly: true });
    assert.equal(svc.state.selfPaused, null);
    const alarms = (await query(`SELECT kind FROM amt_tell_alarms WHERE kind = 'AMT_GENERIC_RESOLUTION'`)).rows;
    assert.equal(alarms.length, 0);
    inv(ctx.fake);
  });
});

await scenario('J157 8 (Claude audit): windows END at the 18:00 Globex reopen; a filled cluster sibling is flattened with real P&L', async (ctx) => {
  await withEarlyCloseEnv('true', async () => {
    // CME holiday halt 2026-09-07 (Labor Day): 12:50 blocked, 18:05 the reopened evening session trades normally
    assert.equal(ecf.isEarlyCloseEntryBlocked(new Date('2026-09-07T12:50:00-04:00')).blocked, true);
    assert.equal(ecf.isEarlyCloseEntryBlocked(new Date('2026-09-07T18:05:00-04:00')).blocked, false);
    assert.equal(ecf.isEarlyCloseEntryBlocked(new Date('2026-09-07T23:30:00-04:00')).blocked, false);
    assert.equal(ecf.isOvnLockFrozenForEarlyClose(new Date('2026-09-07T12:54:00-04:00')), true);
    assert.equal(ecf.isOvnLockFrozenForEarlyClose(new Date('2026-09-07T18:05:00-04:00')), false);
    const ev = await ecf.preFlattenForEarlyClose(null, { now: new Date('2026-09-07T18:05:00-04:00'), currentPrice: 30000, dropToTimelineFn: async () => {} });
    assert.equal(ev.skipped, 'not_flatten_window');

    // J158 should-fix 2: a row inserted after the 13:00 cutoff (no ENTRY order) closes as EARLY_CLOSE_UNFILLED at 13:05, not via a 3-min PRIMARY_UNFILLED alert
    const late = await seedSetup({ type: 'PD_VAH_FADE_SHORT', entryLevel: 30000, stopLevel: 30020 });
    await query(`UPDATE active_setups SET trade_date = '2026-12-24', origin_status = 'ACTIVE', status = 'ACTIVE' WHERE id = $1`, [late]);
    const cw = await ecf.preFlattenForEarlyClose(null, { now: new Date('2026-12-24T13:05:00-05:00'), dropToTimelineFn: async () => {} });
    assert.equal(cw.skipped, 'cutoff_window');
    assert.equal(cw.expiredNoOrder, 1);
    const lr = (await query(`SELECT status, resolution_method, actual_pnl FROM active_setups WHERE id = $1`, [late])).rows[0];
    assert.equal(lr.status, 'EXPIRED');
    assert.equal(lr.resolution_method, 'EARLY_CLOSE_UNFILLED');
    assert.equal(lr.actual_pnl, null);

    // Filled NON-primary cluster sibling: its own entry traded, so it is a real position
    const id = await enterAndFill(ctx, { side: 'BUY', entryPx: 30000, stopLevel: 29990, type: 'PD_VAL_FADE_LONG' });
    await query(`UPDATE active_setups SET trade_date = '2026-12-24', origin_status = 'ACTIVE', status = 'ACTIVE', is_cluster_primary = false WHERE id = $1`, [id]);
    const pf = await ecf.preFlattenForEarlyClose(null, { now: new Date('2026-12-24T13:10:00-05:00'), currentPrice: 30010, dropToTimelineFn: async () => {} });
    assert.equal(pf.flattened, 1);
    assert.equal(pf.canceled, 0);
    const r = (await query(`SELECT status, resolution_method, actual_pnl::float AS actual_pnl FROM active_setups WHERE id = $1`, [id])).rows[0];
    assert.equal(r.status, 'RESOLVED');
    assert.equal(r.resolution_method, 'EARLY_CLOSE_FLAT');
    assert.equal(r.actual_pnl, 18); // (30010 - 30000) * $2 - $2
    await sweepMod.sweepExits(ctx.fake);
    await ctx.settle();
    assert.equal(ctx.fake.position, 0);
    assert.equal(ctx.fake.workingStops().length, 0);
    inv(ctx.fake);
  });
});

await scenario('J157 6 & 7: OVN_PROFIT_LOCK freeze at flattenEtMin-2, pending-stop-move override, and weekend idempotency', async (ctx) => {
  await withEarlyCloseEnv('true', async () => {
    assert.equal(ecf.isOvnLockFrozenForEarlyClose(new Date('2026-12-24T13:07:00-05:00')), false);
    assert.equal(ecf.isOvnLockFrozenForEarlyClose(new Date('2026-12-24T13:08:00-05:00')), true);

    await withOvnEnv({ OVN_PROFIT_LOCK: 'true', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'true' }, async () => {
      const frozenRes = await ovnLock.sweepOvnProfitLock(ctx.fake, { nowMs: new Date('2026-12-24T13:08:00-05:00').getTime() });
      assert.equal(frozenRes.skipped, 'early_close_freeze');

      const s = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
      await query(`UPDATE active_setups SET trade_date = '2026-12-24' WHERE id = $1`, [s.id]);
      await query(`UPDATE order_placements SET status = 'PENDING_CANCEL_REPLACE' WHERE setup_id = $1 AND purpose = 'STOP'`, [s.id]);

      const pf = await ecf.preFlattenForEarlyClose(null, { now: new Date('2026-12-24T13:10:00-05:00'), currentPrice: 25800, dropToTimelineFn: async () => {} });
      assert.equal(pf.flattened, 1);

      await sweepMod.sweepExits(ctx.fake);
      await ctx.settle();

      assert.equal(ctx.fake.position, 0);
      assert.equal(realSwitch.isArmed(), true, 'kill switch stays armed');
      assert.equal((await rows(s.id, 'EXIT')).length, 1);
      assert.equal((await rows(s.id, 'EXIT'))[0].status, 'FILLED');

      // Scenario 7: idempotent across subsequent polls through weekend
      for (const ts of ['2026-12-24T13:12:00-05:00', '2026-12-24T13:15:00-05:00', '2026-12-26T10:00:00-05:00']) {
        const pfAgain = await ecf.preFlattenForEarlyClose(null, { now: new Date(ts), currentPrice: 25800 });
        assert.equal(pfAgain.flattened || 0, 0);
        await sweepMod.sweepExits(ctx.fake);
        await ctx.settle();
      }
      assert.equal((await rows(s.id, 'EXIT')).length, 1, 'no duplicate EXIT across weekend polls');
    });
    inv(ctx.fake);
  });
});

// ---- BREAK_RETEST_ add-on (2026-12-08, user go: option 1, register row 387; docs/BREAK_RETEST_SIM1_DESIGN_20261208.md) -----------------------
const retestMod = await imp('server/services/breakRetest.js');
const RT = { stop: 27474.75, limit: 27499.75, t1: 27599.5, fired: '2026-11-25 09:59:00' };
async function retestBook(ctx) {   // the market break trade + its retest limit, both ACTIVE on a simulated profile through the REAL order gate
  ctx.fake.tradeAccount = 'TEST-ACCT'; ctx.fake.lastPrice = 27510;
  const dec = [{ session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'BENCHED', rule: 'W5 C5 U7' }];
  let mkt, rt;
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    mkt = await seedSwitchSetup({ setupType: 'BREAK_RUN_ON_LONG', stopLevel: 27475.25, entryLevel: 27510, t1Level: 27610, firedAt: RT.fired });
    rt = await seedSwitchSetup({ setupType: 'BREAK_RETEST_ON_LONG', stopLevel: RT.stop, entryLevel: RT.limit, t1Level: RT.t1, firedAt: RT.fired });
    await sweepMod.sweepEntries(ctx.fake, {
      evaluateDailyLossLimitFn: async () => ({ blocked: false }), eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
      entryFeedGateFn: async () => ({ ok: true }), checkEntryGatesFn: async () => ({ blocked: false }),
      evaluateEntryDriftGuardFn: async () => ({ action: 'SKIP', reason: 'the drift guard must not apply to this type', r: 9, cut: 1 }), now,
    });
    await ctx.settle();
  });
  const e = (await query(`SELECT order_type, status, side, price1::float AS price1 FROM order_placements WHERE setup_id=$1 AND purpose='ENTRY'`, [rt])).rows;
  assert.equal(e.length, 1, 'the retest placed ONE entry'); assert.equal(e[0].side, 'BUY'); assert.equal(e[0].price1, RT.limit);
  assert.match(String(e[0].order_type), /LIMIT|^2$/, `the retest rests as a LIMIT (got ${e[0].order_type})`); assert.equal(e[0].status, 'OPEN');
  assert.equal((await rows(mkt, 'ENTRY'))[0].status, 'FILLED'); assert.equal((await rows(mkt, 'STOP')).length, 1);
  assert.equal((await rows(rt, 'STOP')).length, 0, 'no stop before the retest fills'); assert.equal(ctx.fake.position, 1);
  invStacked(ctx.fake, 1);
  return { mkt, rt };
}
const bar = (ts, o, h, l, c) => ({ ts, open: o, high: h, low: l, close: c });

await scenario('BREAK_RETEST_ 1: beside the market break trade the retest rests as a LIMIT one tick through the high; 90 s+ unfilled it is NOT escalated to market (an ordinary limit is); filled -> two positions, two size-1 stops; its target closes only its own position', async (ctx) => {
  const { mkt, rt } = await retestBook(ctx);
  const ctl = await seedSetup({ type: 'HARNESS_TEST', stopLevel: 27490, entryLevel: 27505 });                // control: an ordinary resting limit, same age, same price distance
  await rec.placeEntryOrder(ctx.fake, { setupId: ctl, entryPrice: 27505, side: 'BUY', quantity: 1, ...ACCT }); await ctx.settle();
  await backdate(rt, 300); await backdate(ctl, 300);
  const nowEtTs = new Date().toLocaleString('sv-SE', { timeZone: 'America/New_York' }).slice(0, 19);   // getCurrentPrice refuses a stale bar: the price bar is stamped now
  await withSyntheticBars([bar(nowEtTs, 27506, 27508, 27504, 27506)], () => sweepMod.escalateUnfilledEntriesToMarket(ctx.fake, { now: new Date('2026-11-25T15:05:00Z') }));
  await ctx.settle();
  const cancelled = (id) => ctx.fake.cancels.some((c) => c.clientOrderId === `E${id}`);
  assert.equal(cancelled(ctl), true, 'control: an ordinary limit 1 pt away IS cancelled for the market chase (the test can fail)');
  assert.equal(cancelled(rt), false, 'the retest limit is never chased'); assert.equal((await rows(rt, 'ENTRY'))[0].status, 'OPEN');
  await query(`UPDATE active_setups SET status='EXPIRED' WHERE id=$1`, [ctl]); await ctx.settle();   // the control leaves the book
  ctx.fake.fillWorking(`E${rt}`, RT.limit); await ctx.settle();
  assert.equal(ctx.fake.position, 2, 'market trade + retest = 2 long');
  const st = await rows(rt, 'STOP'); assert.equal(st.length, 1); assert.equal(st[0].price1, RT.stop); assert.equal(st[0].quantity, 1);
  invStacked(ctx.fake, 2);
  // the retest's own resolver: fill minute from the broker's fill time, target on a later bar
  const row = (await query(`SELECT id, setup_type, status, origin_status, suppression_reason, fired_at::text AS fired_at, expires_at::text AS expires_at, trade_date::text AS trade_date, entry_zone_low, stop_level, t1_level FROM active_setups WHERE id=$1`, [rt])).rows[0];
  const fe = (await query(`SELECT (to_timestamp(latest_transaction_time) AT TIME ZONE 'America/New_York')::text AS t FROM order_placements WHERE setup_id=$1 AND purpose='ENTRY'`, [rt])).rows[0].t;
  const fm = retestMod.floorMinute(fe), next = retestMod.addMinEt(fm, 1);
  const n1 = await withSyntheticBars([bar(fm, 27500, 27601, 27499, 27590), bar(next, 27590, 27600, 27585, 27598)], () => retestMod.resolveBreakRetestRow(row, { nowEt: retestMod.addMinEt(fm, 2) }));
  assert.equal(n1, 1, 'resolved');
  const r1 = (await query(`SELECT status, resolution, actual_pnl::float AS pnl FROM active_setups WHERE id=$1`, [rt])).rows[0];
  assert.deepEqual(r1, { status: 'RESOLVED', resolution: 'TARGET_HIT', pnl: (RT.t1 - RT.limit) * 2 - 2 }, 'the fill-minute touch does not count on an intrabar fill; the next bar hits the target');
  await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
  assert.equal(ctx.fake.position, 1, 'only the retest position closed'); assert.equal((await rows(rt, 'EXIT'))[0].status, 'FILLED');
  assert.equal((await rows(mkt, 'STOP')).filter((o) => o.status === 'OPEN').length, 1, 'the market trade keeps its own stop');
  invStacked(ctx.fake, 1);
});

await scenario('BREAK_RETEST_ 2: never filled -> at fired_at + 30 min the resolver writes EXPIRED NOT_FILLED (RETEST_UNFILLED), sweepExits cancels the resting limit; no stop, no position, the market trade untouched', async (ctx) => {
  const { mkt, rt } = await retestBook(ctx);
  const row = (await query(`SELECT id, setup_type, status, origin_status, suppression_reason, fired_at::text AS fired_at, expires_at::text AS expires_at, trade_date::text AS trade_date, entry_zone_low, stop_level, t1_level FROM active_setups WHERE id=$1`, [rt])).rows[0];
  const bars = [bar('2026-11-25 09:59:00', 27505, 27520, 27501, 27515), bar('2026-11-25 10:10:00', 27515, 27530, 27510, 27525)];
  assert.equal(await withSyntheticBars(bars, () => retestMod.resolveBreakRetestRow(row, { nowEt: '2026-11-25 10:28:59' })), 0, 'before the deadline: still waiting');
  assert.equal(await withSyntheticBars(bars, () => retestMod.resolveBreakRetestRow(row, { nowEt: '2026-11-25 10:29:00' })), 1, 'at the deadline: expired');
  assert.deepEqual((await query(`SELECT status, resolution, resolution_method, actual_pnl FROM active_setups WHERE id=$1`, [rt])).rows[0], { status: 'EXPIRED', resolution: 'NOT_FILLED', resolution_method: 'RETEST_UNFILLED', actual_pnl: null });
  await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
  assert.ok(ctx.fake.cancels.some((c) => c.clientOrderId === `E${rt}`), 'the resting retest limit was cancelled');
  assert.equal(ctx.fake.workingOrders().filter((o) => o.clientOrderId === `E${rt}`).length, 0, 'nothing of the retest rests at the broker');
  assert.equal((await rows(rt, 'STOP')).length, 0); assert.equal((await rows(rt, 'EXIT')).length, 0, 'no exit order for a trade that never existed');
  assert.equal(ctx.fake.position, 1); assert.equal((await rows(mkt, 'STOP')).filter((o) => o.status === 'OPEN').length, 1);
  invStacked(ctx.fake, 1);
});

await scenario('BREAK_RETEST_ 3: the market break trade stops out first, then the retest fills -> one long with its own stop; the retest then stops out -> flat, no stop left', async (ctx) => {
  const { mkt, rt } = await retestBook(ctx);
  const mStop = (await rows(mkt, 'STOP'))[0];
  ctx.fake.fillWorking(mStop.client_order_id, 27475.25); await ctx.settle(300);
  assert.equal(ctx.fake.position, 0, 'the market trade stopped out');
  ctx.fake.fillWorking(`E${rt}`, RT.limit); await ctx.settle();
  assert.equal(ctx.fake.position, 1); const st = await rows(rt, 'STOP'); assert.equal(st.length, 1); assert.equal(st[0].price1, RT.stop);
  inv(ctx.fake);
  ctx.fake.fillWorking(st[0].client_order_id, RT.stop); await ctx.settle(300);
  assert.equal(ctx.fake.position, 0); assert.equal(ctx.fake.workingStops().length, 0);
  inv(ctx.fake);
});

await scenario('BREAK_RETEST_ 4 (J252): through the REAL resolver entry point resolveSetupsByPrice: an ACTIVE retest with no fill expires RETEST_UNFILLED after its 30 min; its SHADOW twin (GUARD_ reason) gets the simulated limit fill on the dip and resolves TARGET_HIT on a later bar, never on a pre-fill bar', async () => {
  const live = await seedSwitchSetup({ setupType: 'BREAK_RETEST_ON_LONG', stopLevel: RT.stop, entryLevel: RT.limit, t1Level: RT.t1, firedAt: RT.fired });
  const twin = await seedSwitchSetup({ setupType: 'BREAK_RETEST_IB_LONG', originStatus: 'SHADOW', status: 'ACTIVE', suppressionReason: 'GUARD_SKIPPED_PRIOR_CLOSE', stopLevel: RT.stop, entryLevel: RT.limit, t1Level: RT.t1, firedAt: RT.fired });
  const bars = [bar('2026-11-25 09:59:00', 27505, 27600, 27501, 27590),   // touches the target BEFORE any fill: must not count
    bar('2026-11-25 10:05:00', 27560, 27565, 27498, 27510),               // dips through the limit: the simulated fill, at the limit
    bar('2026-11-25 10:20:00', 27520, 27605, 27515, 27600)];              // target
  await withSyntheticBars(bars, () => resolveSetupsByPrice(null));
  const got = async (id) => (await query(`SELECT status, resolution, resolution_method, actual_pnl::float AS pnl FROM active_setups WHERE id=$1`, [id])).rows[0];
  assert.deepEqual(await got(live), { status: 'EXPIRED', resolution: 'NOT_FILLED', resolution_method: 'RETEST_UNFILLED', pnl: null });
  assert.deepEqual(await got(twin), { status: 'RESOLVED', resolution: 'TARGET_HIT', resolution_method: 'PRICE_CLEAN', pnl: (RT.t1 - RT.limit) * 2 - 2 });
});

// ---- J261: Break & Run RUNUP_BREAKEVEN stop lock (BRK family, shipped OFF) ------------------------------------------------------------
async function seedBrkSetup(ctx, { setupType = 'BREAK_RUN_ON_LONG', side = 'BUY', entryPx = 27500, stopLevel = 27480, t1Level = 27580, fillPx = entryPx, runupBig = true, rangeKind = 'ON', firedOffsetMin = 60, expiresOffsetMin = 300 } = {}) {
  const s = await seedOvnSetup({ setupType, entryLevel: entryPx, stopLevel, t1Level, firedOffsetMin, expiresOffsetMin });
  if (runupBig !== undefined) {
    await query(
      `INSERT INTO break_run_events (root, trade_date, range_kind, state, action, dir, setup_id, link_status, runup_reading, runup_cut, runup_big)
       VALUES ('NQ', CURRENT_DATE, $1, 'OK', $2, $3, $4, 'LINKED', $5, 0.25, $6)`,
      [rangeKind, side === 'BUY' ? 'LONG' : 'SHORT', side === 'BUY' ? 1 : -1, s.id, runupBig === true ? 0.35 : runupBig === false ? 0.15 : null, runupBig]
    );
  }
  await rec.placeEntryOrder(ctx.fake, { setupId: s.id, entryPrice: entryPx, side, quantity: 1, ...ACCT });
  await ctx.settle();
  ctx.fake.fillWorking(`E${s.id}`, fillPx, true);
  await ctx.settle();
  return s;
}

await scenario('J261 1: BRK_STOP_LOCK OFF by default -> byte-identical (no move even with big runup + >+1R)', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'false', BRK_STOP_LOCK: undefined, OOB_PROFIT_LOCK: undefined }, async () => {
    assert.equal(ovnLock.BRK_STOP_LOCK_MODE, 'OFF');
    assert.equal(ovnLock.isBrkStopLockEnabled(), false);
    const s = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_ON_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27480, t1Level: 27580, runupBig: true });
    await withSyntheticBars([makeBar(etBarTs(-1), 27530)], async () => {
      const r = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27530) });
      assert.deepEqual(r, { skipped: 'disabled' });
    });
    assert.equal(ctx.fake.workingStops('SELL')[0].price1, 27480);
    assert.equal(await ovnLock.isOvnLockArmed(s.id), false);
    inv(ctx.fake);
  });
});

await scenario('J261 2: BRK LONG & SHORT with big runup reach +1R close -> stop moves to fill; returns -> STOP_HIT / PROFIT_LOCK with broker_pnl=-2.00, flat, no stop left', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'false', BRK_STOP_LOCK: 'RUNUP_BREAKEVEN', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    // 2a: LONG (fill 27500, stop 27480 -> R=20, +1R=27520)
    const sLong = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_ON_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27480, t1Level: 27580, runupBig: true });
    await withSyntheticBars([makeBar(etBarTs(-1), 27520)], async () => {
      const r = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27520) });
      assert.equal(r.results[0].action, 'CANCEL_SENT');
    });
    await ctx.settle();
    const stLong = ctx.fake.workingStops('SELL');
    assert.equal(stLong.length, 1, 'exactly one stop');
    assert.equal(stLong[0].price1, 27500, 'stop moved to fill (breakeven)');

    // Price returns -> stop fills at 27500 (broker_pnl = -2.00) -> STOP_HIT / PROFIT_LOCK
    ctx.fake.fillWorking(stLong[0].clientOrderId, 27500, true);
    await ctx.settle();
    const asLong = (await query(`SELECT status, resolution, resolution_method, actual_pnl::float AS actual_pnl, broker_pnl::float AS broker_pnl FROM active_setups WHERE id = $1`, [sLong.id])).rows[0];
    assert.equal(asLong.status, 'RESOLVED');
    assert.equal(asLong.resolution, 'STOP_HIT', 'breakeven with broker_pnl=-2.00 resolves STOP_HIT');
    assert.equal(asLong.resolution_method, 'PROFIT_LOCK');
    assert.equal(asLong.actual_pnl, -2);
    assert.equal(asLong.broker_pnl, -2);
    assert.equal(ctx.fake.position, 0);
    assert.equal(ctx.fake.workingStops().length, 0);
    inv(ctx.fake);

    // 2b: SHORT (fill 27500, stop 27520 -> R=20, +1R=27480)
    await resetHarnessTables(query);
    ovnLock._resetOvnLockAlarmsForTests();
    ctx.fake = new FakeDtc();
    ctx.fake.on('orderUpdate', (m) => { ctx.track(rec.handleOrderUpdate(m, ctx.fake).catch(() => {})); });
    const sShort = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_IB_SHORT', side: 'SELL', entryPx: 27500, stopLevel: 27520, t1Level: 27420, runupBig: true, rangeKind: 'IB' });
    await withSyntheticBars([makeBar(etBarTs(-1), 27480)], async () => {
      const r = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27480) });
      assert.equal(r.results[0].action, 'CANCEL_SENT');
    });
    await ctx.settle();
    const stShort = ctx.fake.workingStops('BUY');
    assert.equal(stShort.length, 1);
    assert.equal(stShort[0].price1, 27500);
    ctx.fake.fillWorking(stShort[0].clientOrderId, 27500, true);
    await ctx.settle();
    const asShort = (await query(`SELECT status, resolution, resolution_method, actual_pnl::float AS actual_pnl FROM active_setups WHERE id = $1`, [sShort.id])).rows[0];
    assert.deepEqual(asShort, { status: 'RESOLVED', resolution: 'STOP_HIT', resolution_method: 'PROFIT_LOCK', actual_pnl: -2 });
    assert.equal(ctx.fake.position, 0);
    assert.equal(ctx.fake.workingStops().length, 0);
    inv(ctx.fake);
  });
});

await scenario('J261 3: NOT-big runup, NO runup reading, and wick-only +1R without close -> no move ever', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'false', BRK_STOP_LOCK: 'RUNUP_BREAKEVEN' }, async () => {
    const resetSub = async () => {
      await resetHarnessTables(query);
      ovnLock._resetOvnLockAlarmsForTests();
      ctx.fake = new FakeDtc();
      ctx.fake.on('orderUpdate', (m) => { ctx.track(rec.handleOrderUpdate(m, ctx.fake).catch(() => {})); });
    };

    const sNotBig = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_ON_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27480, runupBig: false });
    await withSyntheticBars([makeBar(etBarTs(-1), 27530)], async () => {
      const r1 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27530) });
      assert.equal(r1.results[0].action, 'SKIP_NO_BIG_RUNUP');
    });
    assert.equal(ctx.fake.cancels.length, 0);
    assert.equal(await ovnLock.isOvnLockArmed(sNotBig.id), false);

    await resetSub();
    const sNull = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_IB_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27480, runupBig: null, rangeKind: 'IB' });
    await withSyntheticBars([makeBar(etBarTs(-1), 27530)], async () => {
      const r2 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27530) });
      assert.equal(r2.results[0].action, 'SKIP_NO_BIG_RUNUP');
    });
    assert.equal(ctx.fake.cancels.length, 0);
    assert.equal(await ovnLock.isOvnLockArmed(sNull.id), false);

    await resetSub();
    const sWick = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_ON_SHORT', side: 'SELL', entryPx: 27500, stopLevel: 27520, runupBig: true });
    // Wicks through +1R (27470) but closes at 27490 (+0.5R) -> no move
    await withSyntheticBars([{ ts: etBarTs(-1), open: 27500, high: 27505, low: 27470, close: 27490 }], async () => {
      const r3 = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27490) });
      assert.equal(r3.results[0].action, 'NOOP_NOT_TRIGGERED');
    });
    assert.equal(ctx.fake.cancels.length, 0);
    assert.equal(await ovnLock.isOvnLockArmed(sWick.id), false);
    inv(ctx.fake);
  });
});

await scenario('J261 4: Target (qT1) after arming -> TARGET_HIT + stop cancelled; 16:00 TIMEOUT_EXIT after arming including during PENDING_CANCEL -> clean exit', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'false', BRK_STOP_LOCK: 'RUNUP_BREAKEVEN', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    // 4a: Target hit after arming
    const sTgt = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_ON_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27480, t1Level: 27580, runupBig: true });
    await withSyntheticBars([makeBar(etBarTs(-2), 27525)], async () => {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27525) });
    });
    await ctx.settle();
    assert.equal(ctx.fake.workingStops('SELL')[0].price1, 27500);

    // Price dips to 27480 (would hit stale stop_level if not skipped!) then hits target 27580
    await withSyntheticBars([
      { ts: etBarTs(-2), open: 27525, high: 27530, low: 27480, close: 27520 },
      { ts: etBarTs(-1), open: 27520, high: 27585, low: 27515, close: 27580 },
    ], () => resolveSetupsByPrice(null));
    const asTgt = (await query(`SELECT status, resolution, resolution_method FROM active_setups WHERE id = $1`, [sTgt.id])).rows[0];
    assert.deepEqual(asTgt, { status: 'RESOLVED', resolution: 'TARGET_HIT', resolution_method: 'PRICE_CLEAN' });
    await sweepMod.sweepExits(ctx.fake);
    await ctx.settle(300);
    assert.equal(ctx.fake.position, 0);
    assert.equal(ctx.fake.workingStops().length, 0);
    inv(ctx.fake);

    // 4b: 16:00 TIMEOUT_EXIT during PENDING_CANCEL -> defers cleanly, then flattens
    await resetHarnessTables(query);
    ovnLock._resetOvnLockAlarmsForTests();
    ctx.fake = new FakeDtc();
    ctx.fake.on('orderUpdate', (m) => { ctx.track(rec.handleOrderUpdate(m, ctx.fake).catch(() => {})); });
    const sExp = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_IB_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27480, t1Level: 27580, runupBig: true, rangeKind: 'IB', firedOffsetMin: 120, expiresOffsetMin: -1 });
    await query(`INSERT INTO ovn_profit_lock_state (setup_id, peak_fav_pts, triggered_at, lock_stop_price, last_bar_ts) VALUES ($1, 25, NOW() - interval '5 min', 27500, NOW() - interval '5 min')`, [sExp.id]);
    await query(`UPDATE order_placements SET status = 'PENDING_CANCEL' WHERE setup_id = $1 AND purpose = 'STOP'`, [sExp.id]);
    await withSyntheticBars([makeBar(etBarTs(-5), 27510)], () => resolveSetupsByPrice(null));
    const asExp = (await query(`SELECT status, resolution, resolution_method FROM active_setups WHERE id = $1`, [sExp.id])).rows[0];
    assert.deepEqual(asExp, { status: 'RESOLVED', resolution: 'TIME_EXPIRED', resolution_method: 'TIMEOUT_EXIT' });
    await sweepMod.sweepExits(ctx.fake);
    assert.equal((await rows(sExp.id, 'EXIT')).length, 0, 'deferred while PENDING_CANCEL');
    await query(`UPDATE order_placements SET status = 'OPEN' WHERE setup_id = $1 AND purpose = 'STOP'`, [sExp.id]);
    await sweepMod.sweepExits(ctx.fake);
    await ctx.settle(300);
    assert.equal(ctx.fake.position, 0);
    assert.equal(ctx.fake.workingStops().length, 0);
    inv(ctx.fake);
  });
});

await scenario('J261 5: Narrow range (R < 10pt, R=5pt) -> arms at true 1R (5pt), not 10pt', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'false', BRK_STOP_LOCK: 'RUNUP_BREAKEVEN', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_ON_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27495, t1Level: 27520, runupBig: true });
    await withSyntheticBars([makeBar(etBarTs(-1), 27505)], async () => {
      const r = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27505) });
      assert.equal(r.results[0].action, 'CANCEL_SENT');
    });
    await ctx.settle();
    assert.equal(ctx.fake.workingStops('SELL')[0].price1, 27500);
    assert.equal(await ovnLock.isOvnLockArmed(s.id), true);
    inv(ctx.fake);
  });
});

await scenario('J261 6: Per-family isolation (BRK ON + OVN ON; BRK ON + OVN OFF; fillPriceRepair late broker_pnl; BREAK_RETEST_ untouched)', async (ctx) => {
  const resetSub = async () => {
    await resetHarnessTables(query);
    ovnLock._resetOvnLockAlarmsForTests();
    ctx.fake = new FakeDtc();
    ctx.fake.on('orderUpdate', (m) => { ctx.track(rec.handleOrderUpdate(m, ctx.fake).catch(() => {})); });
  };

  // 6a: BRK ON + OVN OFF -> OVN ignores +2R, PENDING_CANCEL on OVN does not defer placeExitOrder
  await withOvnEnv({ OVN_PROFIT_LOCK: 'false', BRK_STOP_LOCK: 'RUNUP_BREAKEVEN' }, async () => {
    const sOvn = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    await withSyntheticBars([makeBar(etBarTs(-1), 25200)], async () => {
      const r = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25200) });
      assert.equal(r.results.length, 0, 'OVN row not even queried when OVN=OFF');
    });
    assert.equal(await ovnLock.isOvnLockArmed(sOvn.id), false);
    await query(`UPDATE order_placements SET status = 'PENDING_CANCEL' WHERE setup_id = $1 AND purpose = 'STOP'`, [sOvn.id]);
    assert.equal(await rec.isOvnStopMovePending(sOvn.id, { status: 'PENDING_CANCEL' }), false);

    // BREAK_RETEST_ untouched when BRK=RUNUP_BREAKEVEN
    await resetSub();
    const sRt = await seedBrkSetup(ctx, { setupType: 'BREAK_RETEST_ON_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27480, t1Level: 27580, runupBig: undefined });
    await withSyntheticBars([makeBar(etBarTs(-1), 27530)], async () => {
      const r = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27530) });
      assert.equal(r.results.length, 0, 'BREAK_RETEST_ not in BRK family');
    });
    assert.equal(await ovnLock.isOvnLockArmed(sRt.id), false);

    // fillPriceRepair resolves BRK stop fill whose broker_pnl arrived late
    await resetSub();
    const sBrk = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_ON_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27480, t1Level: 27580, runupBig: true });
    await withSyntheticBars([makeBar(etBarTs(-1), 27525)], async () => {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27525) });
    });
    await ctx.settle();
    const stBrk = ctx.fake.workingStops('SELL')[0];
    _resetPriceMultiplierCacheForTests();
    ctx.fake.multiplier = null;
    ctx.fake.fillWorking(stBrk.clientOrderId, 27500, true);
    await ctx.settle();
    let rowBrk = (await query(`SELECT status, broker_pnl FROM active_setups WHERE id = $1`, [sBrk.id])).rows[0];
    assert.equal(rowBrk.status, 'ACTIVE', 'deferred while broker_pnl null');
    _resetPriceMultiplierCacheForTests();
    ctx.fake.multiplier = 1;
    await repairNullFillPrices(ctx.fake);
    rowBrk = (await query(`SELECT status, resolution, resolution_method, actual_pnl::float AS pnl FROM active_setups WHERE id = $1`, [sBrk.id])).rows[0];
    assert.deepEqual(rowBrk, { status: 'RESOLVED', resolution: 'STOP_HIT', resolution_method: 'PROFIT_LOCK', pnl: -2 });
  });

  // 6b: OVN ON + BRK ON -> OVN row unaffected by BRK, BRK row unaffected by OVN
  await resetSub();
  await withOvnEnv({ OVN_PROFIT_LOCK: 'true', BRK_STOP_LOCK: 'RUNUP_BREAKEVEN', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const sBrk = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_ON_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27480, t1Level: 27580, runupBig: true });
    await withSyntheticBars([makeBar(etBarTs(-1), 27525)], async () => {
      await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27525) });
    });
    await ctx.settle();
    assert.equal(await ovnLock.isOvnLockArmed(sBrk.id), true);
    assert.equal(ctx.fake.workingStops('SELL')[0].price1, 27500);

    await resetSub();
    const sOvn = await enterAndFillOvn(ctx, { setupType: 'OVERNIGHT_ORDERFLOW_SHORT', side: 'SELL', entryPx: 26000, stopLevel: 26400 });
    // +1R (25600) arms BRK, must NOT arm OVN (needs 1.5R = 25400)
    await withSyntheticBars([makeBar(etBarTs(-1), 25600)], async () => {
      const r = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(25600) });
      assert.equal(r.results[0].action, 'NOOP_NOT_TRIGGERED');
    });
    assert.equal(await ovnLock.isOvnLockArmed(sOvn.id), false);
    assert.equal(ctx.fake.workingStops('BUY')[0].price1, 26400);
    inv(ctx.fake);
  });
});

await scenario('J261 7: Restart mid-trade resumes from durable state; stale live price never moves stop; sharp reversal through fill -> cv-030 exit', async (ctx) => {
  await withOvnEnv({ OVN_PROFIT_LOCK: 'false', BRK_STOP_LOCK: 'RUNUP_BREAKEVEN', OVN_PROFIT_LOCK_USE_CANCEL_REPLACE: 'false' }, async () => {
    const s = await seedBrkSetup(ctx, { setupType: 'BREAK_RUN_ON_LONG', side: 'BUY', entryPx: 27500, stopLevel: 27480, t1Level: 27580, runupBig: true });
    // Stale live price (null) even with bar <= 2m old must DEFER_NO_FRESH_PRICE, never move stop
    await withSyntheticBars([makeBar(etBarTs(-1), 27525)], async () => {
      const rStale = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => null });
      assert.equal(rStale.results[0].action, 'DEFER_NO_FRESH_PRICE');
    });
    assert.equal(ctx.fake.cancels.length, 0, 'no stop move on stale live price');

    // Simulate restart (reset in-memory maps) -> resumes from durable ovn_profit_lock_state & moves stop when live price is fresh
    ovnLock._resetOvnLockAlarmsForTests();
    await withSyntheticBars([makeBar(etBarTs(-1), 27525)], async () => {
      const rFresh = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27525) });
      assert.equal(rFresh.results[0].action, 'CANCEL_SENT');
    });
    await ctx.settle();
    assert.equal(ctx.fake.workingStops('SELL')[0].price1, 27500);

    // Sharp reversal through fill (bar=27525, live=27495 -> disagrees sharply AND through lock 27500) -> must take cv-030 exit, NOT stall!
    ctx.fake.lastPrice = 27495;
    await withSyntheticBars([makeBar(etBarTs(-1), 27525)], async () => {
      const rRev = await ovnLock.sweepOvnProfitLock(ctx.fake, { fetchLastTradeFn: async () => liveHealth(27495), runExitSweep: true });
      assert.equal(rRev.results[0].action, 'CV030_EXIT');
    });
    await ctx.settle();
    assert.equal(ctx.fake.position, 0);
    assert.equal(ctx.fake.workingStops().length, 0);
    inv(ctx.fake);
  });
});

await scenario('VOL_CONTROL_CLOSE_MES (2026-12-08, register row 400): simultaneous MNQ + MES positions on opposite sides, per-symbol isBusy/checkEntryGates/reconciliation, stop 0.15 ES ADR20 from entry fill, 16:00 clock flatten + $5/pt P&L, missing-fill flag, per-symbol invariant', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const { resolveMnqFrontMonthSymbolFromEnv, resolveMesFrontMonthSymbolFromEnv } = await imp('server/services/sierraChart/contractSymbol.js');
  const mnqOrderSym = resolveMnqFrontMonthSymbolFromEnv('2026-11-25').orderSymbol;
  const mesOrderSym = resolveMesFrontMonthSymbolFromEnv('2026-11-25').orderSymbol;
  const mnqBare = mnqOrderSym.replace(/\.CME$/, '');
  const mesBare = mesOrderSym.replace(/\.CME$/, '');
  ctx.fake.lastPrices.set(mnqBare, 27500);
  ctx.fake.lastPrices.set(mesBare, 7255);
  const core = await imp('server/services/strategyOrderCore.js');
  const resMod = await imp('server/services/resolveSetups.js');
  const dec = [{ session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'BENCHED', rule: 'W5 C5 U7' }];
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    const sweep = () => sweepMod.sweepEntries(ctx.fake, {
      evaluateDailyLossLimitFn: async () => ({ blocked: false }),
      eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
      entryFeedGateFn: async () => ({ ok: true }),
      evaluateEntryDriftGuardFn: async () => ({ action: 'SKIP', reason: 'drift guard must not apply', r: 9, cut: 1 }),
      now,
    });
    // 1. Seed MNQ BREAK_RUN_ON_LONG (BUY MNQ @ 27500) + fill it
    const mnqId = await seedSwitchSetup({ setupType: 'BREAK_RUN_ON_LONG', originStatus: 'ACTIVE', status: 'ACTIVE', entryLevel: 27500, stopLevel: 27475, t1Level: 27600, firedAt: '2026-11-25 10:30:00' });
    await sweep(); await ctx.settle();
    assert.equal(ctx.fake.getPosition(mnqBare), 1, 'MNQ LONG opened');
    assert.equal(ctx.fake.workingStops('SELL', mnqBare).length, 1, 'MNQ has 1 SELL stop');
    // MNQ LONG open must NOT make MES SHORT busy, while NQ SHORT IS busy
    assert.equal(await core.isBusyAcrossFamilies('SHORT', { root: 'ES' }), false, 'MNQ position must never make MES busy');
    assert.equal(await core.isBusyAcrossFamilies('SHORT', { root: 'NQ' }), true, 'MNQ LONG still blocks NQ SHORT');

    // 2. Seed VOL_CONTROL_CLOSE_MES_SHORT (ref px 7250, stop_level 7272.5 -> 22.5 = 0.15 x 150 ES ADR20; fill at 7255 -> stop must be 7277.5!)
    const mesId = await seedSwitchSetup({ setupType: 'VOL_CONTROL_CLOSE_MES_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', entryLevel: 7250, stopLevel: 7272.5, t1Level: 7100, firedAt: '2026-11-25 15:50:00' });
    await sweep(); await ctx.settle();
    assert.equal(ctx.fake.getPosition(mnqBare), 1, 'MNQ stays +1');
    assert.equal(ctx.fake.getPosition(mesBare), -1, 'MES enters -1 simultaneously (opposite side!)');
    const mesStops = ctx.fake.workingStops('BUY', mesBare);
    assert.equal(mesStops.length, 1, 'MES has 1 BUY stop');
    assert.equal(mesStops[0].price1, 7277.5, 'MES stop is 0.15 x ES ADR20 (22.5 pt) from ENTRY FILL 7255, not ref 7250');
    assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'ES' }), true, 'MES SHORT blocks MES LONG');
    inv(ctx.fake);

    // 3. Per-symbol reconciliation recognizes both MNQ and MES as known and clean
    const recRes = await rec.runReconciliation(ctx.fake, realSwitch, [mnqOrderSym, mesOrderSym], 'PERIODIC');
    assert.equal(recRes.reconciliationReport.unknownToApp.length, 0, 'neither MNQ nor MES order is unknown');
    assert.equal(recRes.invariantCheck.checked, true);
    assert.equal(recRes.invariantCheck.match, true);
    assert.equal(recRes.invariantCheck.bySymbol[mnqOrderSym].brokerNet, 1);
    assert.equal(recRes.invariantCheck.bySymbol[mesOrderSym].brokerNet, -1);
    assert.equal(realSwitch.isArmed(), true, 'kill switch stays armed');

    // 4. At 16:00 clock timeout (mesId 30s past expires_at; mnqId still unexpired): resolveSetupsByPrice must NOT walk NQ bars for MES; sweepExits flattens ONLY MES
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') + interval '1 hour' WHERE id = $1`, [mnqId]);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [mesId]);
    await withSyntheticBars([makeBar(etBarTs(-1), 27510)], () => resMod.resolveSetupsByPrice(null));
    const mesPre = (await query(`SELECT status, actual_pnl FROM active_setups WHERE id = $1`, [mesId])).rows[0];
    assert.equal(mesPre.status, 'ACTIVE', 'MES waits for clock flatten / broker fill, never walked on NQ bars');
    assert.equal(mesPre.actual_pnl, null);
    ctx.fake.lastPrices.set(mesBare, 7245); // favorable exit fill for SHORT @ 7245 -> +10 pts * $5 - $2 = $48
    await sweepMod.sweepExits(ctx.fake);
    await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(mesBare), 0, 'MES flattened at 16:00 timeout');
    assert.equal(ctx.fake.workingStops(undefined, mesBare).length, 0, 'no MES stop left resting');
    assert.equal(ctx.fake.getPosition(mnqBare), 1, 'MNQ position untouched while MES flattened');
    assert.equal(ctx.fake.workingStops('SELL', mnqBare).length, 1, 'MNQ stop still resting');
    const mesDone = (await query(`SELECT status, resolution, resolution_method, actual_pnl::float, broker_pnl::float, pnl_source, price_at_resolution::float FROM active_setups WHERE id = $1`, [mesId])).rows[0];
    assert.deepEqual(mesDone, { status: 'RESOLVED', resolution: 'TIME_EXPIRED', resolution_method: 'TIMEOUT_EXIT', actual_pnl: 48, broker_pnl: 48, pnl_source: 'BROKER', price_at_resolution: 7245 });
    assert.equal((await rows(mesId, 'ENTRY'))[0].position_open, false);
    inv(ctx.fake);

    // 5. Flatten MNQ too and verify both flat
    await query(`UPDATE active_setups SET status='RESOLVED', resolution='TIME_EXPIRED', resolution_method='TIMEOUT_EXIT', resolved_at=now() WHERE id=$1`, [mnqId]);
    await sweepMod.sweepExits(ctx.fake);
    await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(mnqBare), 0);
    assert.equal(ctx.fake.getPosition(mesBare), 0);
    inv(ctx.fake);
  });

  // 6. Missing exit fill past 3m grace -> flagged in gated_candidates (MES_MISSING_FILL), actual_pnl stays NULL (never priced off NQ)
  await resetHarnessTables(query); ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.positions.clear();
  ctx.fake.lastPrices.set(mesBare, 7255);
  await withSwitchHarness({ decisions: dec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    const missId = await seedSwitchSetup({ setupType: 'VOL_CONTROL_CLOSE_MES_LONG', originStatus: 'ACTIVE', status: 'ACTIVE', entryLevel: 7250, stopLevel: 7227.5, t1Level: 7400, firedAt: '2026-11-25 15:50:00' });
    await sweepMod.sweepEntries(ctx.fake, {
      evaluateDailyLossLimitFn: async () => ({ blocked: false }),
      eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
      entryFeedGateFn: async () => ({ ok: true }),
      evaluateEntryDriftGuardFn: async () => ({ action: 'SKIP', reason: 'drift guard must not apply', r: 9, cut: 1 }),
      now,
    });
    await ctx.settle();
    assert.equal(ctx.fake.getPosition(mesBare), 1);
    ctx.fake.silentFills = true; // broker fills exit silently with no update -> exit fill never arrives
    await sweepMod.sweepExits(ctx.fake);
    await ctx.settle(200);
    await withSyntheticBars([makeBar(etBarTs(-1), 27510)], () => resMod.resolveSetupsByPrice(null));
    const missRow = (await query(`SELECT status, resolution, resolution_method, actual_pnl FROM active_setups WHERE id = $1`, [missId])).rows[0];
    assert.deepEqual(missRow, { status: 'RESOLVED', resolution: 'TIME_EXPIRED', resolution_method: 'NO_PRICE_DATA', actual_pnl: null });
    assert.ok((await gates('MES_MISSING_FILL')).some((g) => g.gate_reason.includes(`setup_id=${missId}`)), 'missing exit fill flagged');
    ctx.fake.silentFills = false;
    ctx.fake.setPosition(0, mesBare); // cleanup fake position after silent exit fill
    inv(ctx.fake);
  });
});

// ---------------------------------------------------------------------------------------------------------------------------------
// GOLD_MONTH_ (2026-12-13, goldMonthOrders.js, MGC; step 2 of 3 of the gold-on-Sim1 build). The service ships enabled:false; these scenarios drive its order path with seeded rows.
// The fake DTC already models any symbol (bare-symbol keyed positions / stops); the MGC symbol comes from the real prep file scratch/gold_crude/live/2026-11-25.json (contract GCZ26 -> the MGC order symbol per DTC_SYMBOL_YEAR_DIGITS; never hardcode the year digits).
// ---------------------------------------------------------------------------------------------------------------------------------
const goldMod = await imp('server/services/goldMonthOrders.js');
const { INSTRUMENTS: GOLD_INSTR } = await imp('server/config/instruments.js');
const goldSymbols = async () => {
  const cs = await imp('server/services/sierraChart/contractSymbol.js');
  const mnq = cs.resolveMnqFrontMonthSymbolFromEnv('2026-11-25').orderSymbol, gold = cs.contractSymbolForSetupType('GOLD_MONTH_LONG', '2026-11-25').orderSymbol;
  return { mnq, gold, mnqBare: mnq.replace(/\.CME$/, ''), goldBare: gold.replace(/\.COMEX$/, '') };
};
const goldPnl = (entry, exit, long = true) => Math.round((((exit - entry) * (long ? 1 : -1)) * GOLD_INSTR.MGC.dollarsPerPoint - GOLD_INSTR.MGC.commissionPerRoundTrip) * 100) / 100;
const goldSweepEntries = (ctx, now, feedOk = false) => sweepMod.sweepEntries(ctx.fake, {
  evaluateDailyLossLimitFn: async () => ({ blocked: false }),
  eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
  entryFeedGateFn: async () => (feedOk ? { ok: true } : { ok: false, reason: 'FEED_STALE: NQ feed is dead (gold must not care)' }),   // a dead NQ feed must NOT block a gold entry (entryFeedGate reads NQ bars only)
  evaluateEntryDriftGuardFn: async () => ({ action: 'SKIP', reason: 'drift guard must not apply', r: 9, cut: 1 }),
  now,
});
const goldRow = (id) => query(`SELECT status, resolution, resolution_method, actual_pnl::float, broker_pnl::float, pnl_source, price_at_resolution::float FROM active_setups WHERE id = $1`, [id]).then((r) => r.rows[0]);
const goldSeed = (o) => seedSwitchSetup({ originStatus: 'ACTIVE', status: 'ACTIVE', firedAt: '2026-11-25 08:51:00', ...o });
const goldDec = [{ session_date: '2026-11-25', unit: 'LEVEL|VALUE_FADE|SHORT|RTH', state: 'BENCHED', rule: 'W5 C5 U7' }];

await scenario('GOLD_MONTH (2026-12-13, MGC): MARKET entry on the MGC symbol with a dead NQ feed, broker STOP from the x.30 fill on the 0.10 tick (0.75 x range distance kept), 13:29:50 clock flatten, broker P&L at the MGC dollars a point, never walked on NQ bars, one working stop per symbol', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await goldSymbols();
  assert.match(S.gold, /^MGCZ\d{1,2}\.COMEX$/); assert.equal(S.goldBare, S.gold.replace(/\.COMEX$/, ''));
  ctx.fake.lastPrices.set(S.goldBare, 4101.3);   // a fill 0.10 below the signal price 4101.4: x.30
  const resMod = await imp('server/services/resolveSetups.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    const id = await goldSeed({ setupType: 'GOLD_MONTH_LONG', entryLevel: 4101.4, stopLevel: 4015.4, t1Level: 5101.4 });   // placeholder target 1,000 pts away
    await goldSweepEntries(ctx, now); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.goldBare), 1, 'gold LONG opened');
    const sent = ctx.fake.sent.filter((p) => p.purpose === 'ENTRY' || p.orderType === 'MARKET');
    assert.ok(sent.some((p) => String(p.symbol).startsWith(S.goldBare) && p.orderType === 'MARKET'), 'the entry went out as a plain MARKET order on the MGC symbol (no collar)');
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'MNQ untouched');
    const st = ctx.fake.workingStops('SELL', S.goldBare);
    assert.equal(st.length, 1, 'one broker STOP');
    assert.equal(st[0].price1, 4015.3, 'stop = x.30 fill - the planned 86.0 pt distance, on the 0.10 grid (not an MNQ 0.25 price)');
    assert.equal(ctx.fake.workingOrders().filter((o) => o.orderType === 'LIMIT').length, 0, 'the placeholder target never became a broker order');
    inv(ctx.fake);
    // 13:29:50: syncExits marks the filled row RESOLVED; sweepExits flattens; the resolver never walks NQ bars for gold
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [id]);
    await withSyntheticBars([makeBar(etBarTs(-1), 27510)], () => resMod.resolveSetupsByPrice(null));
    assert.equal((await goldRow(id)).status, 'ACTIVE', 'gold waits for the clock flatten / the broker fill; never walked on NQ bars');
    ctx.fake.lastPrices.set(S.goldBare, 4120.1);
    await goldMod.syncExits({ refFn: async () => ({ close: 4120.1, age_sec: 2 }), sweepFn: () => {} });
    const mid = await goldRow(id);
    assert.deepEqual([mid.status, mid.resolution, mid.resolution_method, mid.price_at_resolution], ['RESOLVED', 'TIME_EXPIRED', 'TIMEOUT_EXIT', 4120.1]);
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.goldBare), 0, 'flattened at the clock exit');
    assert.equal(ctx.fake.workingStops(undefined, S.goldBare).length, 0, 'no stop left resting');
    await withSyntheticBars([makeBar(etBarTs(-1), 27510)], () => resMod.resolveSetupsByPrice(null));
    const done = await goldRow(id);
    assert.deepEqual(done, { status: 'RESOLVED', resolution: 'TIME_EXPIRED', resolution_method: 'TIMEOUT_EXIT', actual_pnl: goldPnl(4101.3, 4120.1), broker_pnl: goldPnl(4101.3, 4120.1), pnl_source: 'BROKER', price_at_resolution: 4120.1 });
    assert.equal((await rows(id, 'ENTRY'))[0].position_open, false);
    inv(ctx.fake);
  });
});

await scenario('GOLD_MONTH (2026-12-13, MGC): stop-outs at x.10 and x.30 fill prices (the 0.25-tick rounding bug the review found): the stop sits on the MGC grid and its fill is accepted, never refused', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await goldSymbols();
  const resMod = await imp('server/services/resolveSetups.js');
  const cases = [
    { name: 'LONG x.10 fill, stop fills AT the trigger', type: 'GOLD_MONTH_LONG', entry: 4101.4, stop: 4015.4, fill: 4101.1, wantStop: 4015.1, stopFill: 4015.1, long: true },
    { name: 'LONG x.30 fill, stop slips 0.2 through', type: 'GOLD_MONTH_LONG', entry: 4101.4, stop: 4015.4, fill: 4101.3, wantStop: 4015.3, stopFill: 4015.1, long: true },
    { name: 'SHORT x.30 fill, stop fills AT the trigger', type: 'GOLD_MONTH_SHORT', entry: 3949.3, stop: 4035.3, fill: 3949.3, wantStop: 4035.3, stopFill: 4035.3, long: false },
    { name: 'SHORT x.10 fill, stop slips 0.3 through', type: 'GOLD_MONTH_SHORT', entry: 3949.4, stop: 4035.4, fill: 3949.1, wantStop: 4035.1, stopFill: 4035.4, long: false },
  ];
  // one withSwitchHarness per case: withSyntheticBars (below) installs and then CLEARS the query interceptor, which would drop the harness's fired_at/expiry patch for the next case
  for (const c of cases) {
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.positions.clear();
      ctx.fake.lastPrices.set(S.goldBare, c.fill);
      const id = await goldSeed({ setupType: c.type, entryLevel: c.entry, stopLevel: c.stop, t1Level: c.long ? c.entry + 1000 : c.entry - 1000 });
      await goldSweepEntries(ctx, now); await ctx.settle();
      assert.equal(ctx.fake.getPosition(S.goldBare), c.long ? 1 : -1, `${c.name}: opened`);
      const stops = ctx.fake.workingStops(c.long ? 'SELL' : 'BUY', S.goldBare);
      assert.equal(stops.length, 1, `${c.name}: one stop`); assert.equal(stops[0].price1, c.wantStop, `${c.name}: stop price`);
      inv(ctx.fake);
      ctx.fake.fillWorking(stops[0].clientOrderId, c.stopFill, true); await ctx.settle(300);
      assert.equal(ctx.fake.getPosition(S.goldBare), 0, `${c.name}: stopped out`);
      const stopRow = (await rows(id, 'STOP'))[0];
      assert.equal(stopRow.status, 'FILLED', `${c.name}: the stop fill was accepted (status ${stopRow.status})`);
      await withSyntheticBars([makeBar(etBarTs(-1), 27510)], () => resMod.resolveSetupsByPrice(null));
      const done = await goldRow(id);
      assert.deepEqual([done.status, done.resolution, done.resolution_method, done.pnl_source], ['RESOLVED', 'STOP_HIT', 'PRICE_CLEAN', 'BROKER'], c.name);
      assert.equal(done.actual_pnl, goldPnl(c.fill, c.stopFill, c.long), `${c.name}: broker P&L at the MGC dollars a point`);
      assert.equal(done.price_at_resolution, c.stopFill);
      inv(ctx.fake);
    });
  }
});

await scenario('GOLD_MONTH (2026-12-13, MGC): an open gold LONG never blocks an MNQ SHORT entry and an open gold SHORT never blocks an MNQ LONG (per-root reconciliation direction gates), both stops rest, per-symbol reconciliation clean', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await goldSymbols();
  const core = await imp('server/services/strategyOrderCore.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    for (const [goldType, goldSide, gEntry, gStop, mnqType, mnqEntry, mnqStop, mnqT1] of [
      ['GOLD_MONTH_LONG', 1, 4101.4, 4015.4, 'BREAK_RUN_ON_SHORT', 27500, 27525, 27400],
      ['GOLD_MONTH_SHORT', -1, 3949.3, 4035.3, 'BREAK_RUN_ON_LONG', 27500, 27475, 27600],
    ]) {
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.positions.clear();
      ctx.fake.lastPrices.set(S.goldBare, gEntry); ctx.fake.lastPrices.set(S.mnqBare, mnqEntry);
      const gid = await goldSeed({ setupType: goldType, entryLevel: gEntry, stopLevel: gStop, t1Level: gEntry + goldSide * 1000 });
      await goldSweepEntries(ctx, now); await ctx.settle();
      assert.equal(ctx.fake.getPosition(S.goldBare), goldSide, `${goldType} opened`);
      assert.equal(await core.isBusyAcrossFamilies(goldSide === 1 ? 'SHORT' : 'LONG', { root: 'NQ' }), false, 'an open gold position never makes MNQ busy');
      const mid = await seedSwitchSetup({ setupType: mnqType, originStatus: 'ACTIVE', status: 'ACTIVE', entryLevel: mnqEntry, stopLevel: mnqStop, t1Level: mnqT1, firedAt: '2026-11-25 10:30:00' });
      await goldSweepEntries(ctx, now, true); await ctx.settle();   // the MNQ row needs a live NQ feed; gold never reads it
      assert.equal(ctx.fake.getPosition(S.mnqBare), -goldSide, `the opposite-side MNQ entry was NOT dropped by the gold position (${mnqType})`);
      assert.equal(ctx.fake.getPosition(S.goldBare), goldSide, 'gold untouched');
      assert.equal(ctx.fake.workingStops(goldSide === 1 ? 'SELL' : 'BUY', S.goldBare).length, 1, 'gold has its stop');
      assert.equal(ctx.fake.workingStops(goldSide === 1 ? 'BUY' : 'SELL', S.mnqBare).length, 1, 'MNQ has its stop');
      assert.equal(await core.isBusyAcrossFamilies(goldSide === 1 ? 'LONG' : 'SHORT', { root: 'MGC' }), false, 'same-side gold is not "busy" by position alone (the service adds its own one-at-a-time row check)');
      assert.equal(await core.isBusyAcrossFamilies(goldSide === 1 ? 'SHORT' : 'LONG', { root: 'MGC' }), true, 'an opposite-side gold entry would be blocked');
      inv(ctx.fake);
      const recRes = await rec.runReconciliation(ctx.fake, realSwitch, [S.mnq, S.gold], 'PERIODIC');
      assert.equal(recRes.reconciliationReport.unknownToApp.length, 0, 'neither symbol is unknown');
      assert.equal(recRes.invariantCheck.match, true);
      assert.equal(recRes.invariantCheck.bySymbol[S.gold].brokerNet, goldSide); assert.equal(recRes.invariantCheck.bySymbol[S.mnq].brokerNet, -goldSide);
      assert.equal(realSwitch.isArmed(), true, 'kill switch stays armed');
      await query(`UPDATE active_setups SET status='RESOLVED', resolution='TIME_EXPIRED', resolution_method='TIMEOUT_EXIT', resolved_at=now() WHERE id = ANY($1)`, [[gid, mid]]);
      await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
      assert.equal(ctx.fake.getPosition(S.goldBare), 0); assert.equal(ctx.fake.getPosition(S.mnqBare), 0);
      inv(ctx.fake);
    }
  });
});

await scenario('GOLD_MONTH (2026-12-13, MGC): the service ladder against the DB: a second OK event while one gold row is open becomes a GUARD_ SHADOW twin (never no row); NOT_FRESH marks the event only; disabled / not-sim write twins too; a free slot INSERTs', async () => {
  await query(`CREATE TABLE IF NOT EXISTS gold_month_events (LIKE public.gold_month_events)`);   // a harness-schema copy of the shape; search_path=harness, nothing in public is touched
  await query(`CREATE SEQUENCE IF NOT EXISTS gold_month_events_harness_seq`);
  await query(`ALTER TABLE gold_month_events ALTER COLUMN id SET DEFAULT nextval('gold_month_events_harness_seq')`);
  await query(`TRUNCATE gold_month_events`);
  const ev = (o) => query(`INSERT INTO gold_month_events (root, trade_date, contract, level_name, level_px, touch_min, touch_et, dir, fired_at, expires_at, state, action, px_ref, stop_px, stop_pts, adr20, ctx, why, rule_sha, detected_at)
    VALUES ('GC', CURRENT_DATE, 'GCZ26', $1, $2, 800, '08:20', $3, (NOW()::timestamp - make_interval(secs => $4)), (CURRENT_DATE + 1) + time '13:29:50', $5, $6, $7, $8, 86, 105, '{}'::jsonb, 'harness', 'harness0', NOW()::timestamp) RETURNING id`,   // expiry TOMORROW 13:29:50 (2026-12-13 fix): a same-day 13:29:50 made the ladder fail with SKIPPED_LATE whenever the harness ran after ~13:28 ET (noEntryBeforeExpirySec 120); the time-of-day the asserts read is unchanged
    [o.level, o.level_px ?? 4100, o.dir ?? 1, o.age ?? 5, o.state ?? 'OK', o.action ?? ((o.dir ?? 1) === 1 ? 'LONG' : 'SHORT'), o.px ?? 4101.4, o.stop === undefined ? ((o.dir ?? 1) === 1 ? 4015.4 : 4187.4) : o.stop]).then((r) => r.rows[0].id);
  const evRow = (id) => query(`SELECT link_status, setup_id FROM gold_month_events WHERE id = $1`, [id]).then((r) => r.rows[0]);
  const setupRow = (id) => query(`SELECT setup_type, status, origin_status, suppression_reason, t1_level::float, stop_level::float, entry_zone_low::float, day_type_at_fire, expires_at::text FROM active_setups WHERE id = $1`, [id]).then((r) => r.rows[0]);
  const deps = (o = {}) => ({ offFn: () => false, simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, refFn: async () => ({ close: 4101.5, age_sec: 3 }), sweepFn: () => {}, timelineFn: async () => {}, ...o });
  // 1. nothing open: an OK event INSERTs an ACTIVE / ACTIVE row with the placeholder target and NULL fire tags
  const e1 = await ev({ level: 'MR1' });
  await goldMod.considerEntries(deps());
  const l1 = await evRow(e1); assert.equal(l1.link_status, 'LINKED'); assert.ok(l1.setup_id);
  const r1 = await setupRow(l1.setup_id);
  assert.deepEqual([r1.setup_type, r1.status, r1.origin_status, r1.suppression_reason, r1.t1_level, r1.stop_level, r1.entry_zone_low, r1.day_type_at_fire], ['GOLD_MONTH_LONG', 'ACTIVE', 'ACTIVE', null, 5101.4, 4015.4, 4101.4, null]);
  assert.match(r1.expires_at, / 13:29:50/);
  // 2. one gold row is open: a second OK event, SAME side (the unique index would drop an ACTIVE insert) and the OPPOSITE side, both become GUARD SHADOW twins
  const e2 = await ev({ level: 'MP', level_px: 4090 }), e3 = await ev({ level: 'MS1', dir: -1, px: 4098.0, level_px: 4099 });
  await goldMod.considerEntries(deps());
  for (const [id, type, reason] of [[e2, 'GOLD_MONTH_LONG', 'GUARD_SKIPPED_BUSY'], [e3, 'GOLD_MONTH_SHORT', 'GUARD_SKIPPED_BUSY']]) {
    const l = await evRow(id); assert.equal(l.link_status, 'SKIPPED_BUSY'); assert.ok(l.setup_id, 'a twin row exists: never "no row" for an OK event');
    const r = await setupRow(l.setup_id);
    assert.deepEqual([r.setup_type, r.status, r.origin_status, r.suppression_reason], [type, 'ACTIVE', 'SHADOW', reason]);
  }
  assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups WHERE setup_type LIKE 'GOLD\\_MONTH\\_%' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows[0].n, 1, 'still exactly ONE live gold row');
  // 3. non-OK states: marked on the event, no row at all
  const before = (await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n;
  const nf = await ev({ level: 'PMH', state: 'NOT_FRESH', action: 'NONE', stop: null }), tl = await ev({ level: 'PML', state: 'TOO_LATE', action: 'NONE', stop: null }), ns = await ev({ level: 'MR2', state: 'NO_STOP', action: 'NONE', stop: null });
  await goldMod.considerEntries(deps());
  for (const [id, s] of [[nf, 'NOT_FRESH'], [tl, 'TOO_LATE'], [ns, 'NO_STOP']]) { const l = await evRow(id); assert.equal(l.link_status, s); assert.equal(l.setup_id, null); }
  assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n, before, 'no row for a non-OK event');
  // 4. the earlier rungs write twins as well: disabled, not sim, late, disarmed, price check; and a twin per rung state
  await query(`UPDATE active_setups SET status = 'RESOLVED' WHERE id = $1`, [l1.setup_id]);   // free the slot again
  const rungs = [['off', { offFn: () => true }, 'SKIPPED_DISABLED', 'GUARD_SKIPPED_DISABLED'], ['sim', { simFn: () => false }, 'SKIPPED_NOT_SIM', 'GUARD_SKIPPED_NOT_SIM'], ['disarm', { armedFn: () => false }, 'SKIPPED_DISARMED', 'GUARD_SKIPPED_DISARMED'],
    ['price', { refFn: async () => ({ close: 4300, age_sec: 3 }) }, 'SKIPPED_PRICE_CHECK', 'GUARD_SKIPPED_PRICE_CHECK'], ['stale-ref', { refFn: async () => null }, 'SKIPPED_PRICE_CHECK', 'GUARD_SKIPPED_PRICE_CHECK'], ['early', { earlyCloseFn: () => true }, 'SKIPPED_EARLY_CLOSE', 'GUARD_SKIPPED_EARLY_CLOSE']];
  let i = 0;
  for (const [nm, d, want, reason] of rungs) {
    const id = await ev({ level: `X${i++}`, level_px: 4000 + i });
    await goldMod.considerEntries(deps(d));
    const l = await evRow(id); assert.equal(l.link_status, want, nm); assert.ok(l.setup_id, `${nm}: a twin row`);
    const r = await setupRow(l.setup_id); assert.deepEqual([r.status, r.origin_status, r.suppression_reason], ['ACTIVE', 'SHADOW', reason], nm);
    assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups WHERE setup_type LIKE 'GOLD\\_MONTH\\_%' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows[0].n, 0, `${nm}: no live row was created`);
  }
  // 5. a stale event (age > 90 s) is SKIPPED_LATE as a twin; the default enabled:false config makes the real default path SKIPPED_DISABLED
  const late = await ev({ level: 'LATE', level_px: 3900, age: 200 });
  await goldMod.considerEntries(deps());
  assert.equal((await evRow(late)).link_status, 'SKIPPED_LATE'); assert.ok((await evRow(late)).setup_id);
  const dflt = await ev({ level: 'DFLT', level_px: 3800 });
  await goldMod.considerEntries({ simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, refFn: async () => ({ close: 4101.5, age_sec: 3 }), sweepFn: () => {}, timelineFn: async () => {} });
  assert.equal((await evRow(dflt)).link_status, 'SKIPPED_DISABLED', 'shipped enabled:false: the dress rehearsal writes SHADOW twins, never an order'); assert.ok((await evRow(dflt)).setup_id);
  assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups WHERE setup_type LIKE 'GOLD\\_MONTH\\_%' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows[0].n, 0);
});

await scenario('GOLD_MONTH (2026-12-13, MGC): reader alarms (stale GC feed, no scid, no prep, a failed prep) never pause the service; SIERRA_USE_OCO_BRACKET self-pauses it (the placeholder target would become a real order); a self-paused service writes twins only', async () => {
  const kinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind LIKE 'GOLD\\_%' ORDER BY kind`)).rows.map((r) => r.kind);
  const tue = new Date('2026-12-15T14:00:00Z');   // Tue 09:00 ET
  const cfg = { ...goldMod.GOLD_MONTH_ORDERS, scanEveryMs: 0 };
  const forcedPrep = [];
  for (const state of ['READER_STALE', 'NO_SCID', 'NO_PREP']) {
    await goldMod.maybeScan(tue, { cfg, readerFn: async () => ({ ok: state === 'NO_PREP' ? false : false, state, why: 'harness' }), prepFn: async (n, o) => { forcedPrep.push([state, !!o?.force]); } });
  }
  assert.deepEqual(forcedPrep, [['NO_PREP', true]], 'NO_PREP forces a prep, nothing else does');
  assert.deepEqual(await kinds(), ['GOLD_NO_PREP', 'GOLD_NO_SCID', 'GOLD_READER_STALE']);
  const prepFail = await goldMod.maybePrep(new Date('2026-12-16T13:00:00Z'), { readerFn: async () => { throw new Error('harness prep boom'); }, existsFn: () => false });
  assert.equal(prepFail, 'FAILED'); assert.ok((await kinds()).includes('GOLD_PREP'));
  assert.equal(goldMod.getGoldMonthOrdersStatus().selfPaused, null, 'reader alarms are non-pausing');
  assert.equal(await goldMod.guardOcoBracket({ SIERRA_USE_OCO_BRACKET: 'false' }), false); assert.equal(goldMod.getGoldMonthOrdersStatus().selfPaused, null);
  assert.equal(await goldMod.guardOcoBracket({ SIERRA_USE_OCO_BRACKET: 'true' }), true);
  assert.match(String(goldMod.getGoldMonthOrdersStatus().selfPaused), /GOLD_OCO_BRACKET/); assert.ok((await kinds()).includes('GOLD_OCO_BRACKET'));
});

// ---------------------------------------------------------------------------------------------------------------------------------
// EXPIRY_WEEK_AM_ / EXPIRY_FRIDAY_ (2026-12-13, expiryWeekOrders.js, register row 487; MNQ AND MES seats, all four shipped enabled:false). The service ships off; these scenarios drive its order path with seeded rows
// and its ladder against a harness-schema copy of expiry_week_events. Symbols come from contractSymbolForSetupType (never a hardcoded year digit).
// ---------------------------------------------------------------------------------------------------------------------------------
const expMod = await imp('server/services/expiryWeekOrders.js');
const { SIM1_TRADE_ROSTER: EXP_ROSTER } = await imp('server/services/setupEligibility.js');
const SIM1_ROSTER_REASON = EXP_ROSTER.reason;
const expSyms = async () => {
  const cs = await imp('server/services/sierraChart/contractSymbol.js');
  const mnq = cs.contractSymbolForSetupType('EXPIRY_WEEK_AM_LONG', '2026-11-25').orderSymbol, mes = cs.contractSymbolForSetupType('EXPIRY_WEEK_AM_MES_LONG', '2026-11-25').orderSymbol;
  assert.equal(cs.contractSymbolForSetupType('EXPIRY_FRIDAY_SHORT', '2026-11-25').orderSymbol, mnq); assert.equal(cs.contractSymbolForSetupType('EXPIRY_FRIDAY_MES_SHORT', '2026-11-25').orderSymbol, mes);
  assert.notEqual(mnq, mes); assert.match(mnq, /^MNQ/); assert.match(mes, /^MES/);
  return { mnq, mes, mnqBare: mnq.replace(/\.CME$/, ''), mesBare: mes.replace(/\.CME$/, '') };
};
const expPnl = (root, entry, exit, long) => Math.round((((exit - entry) * (long ? 1 : -1)) * GOLD_INSTR[root].dollarsPerPoint - GOLD_INSTR[root].commissionPerRoundTrip) * 100) / 100;
const expSeed = (o) => goldSeed({ firedAt: '2026-11-25 10:00:00', ...o });
const expRow = (id) => query(`SELECT status, resolution, resolution_method, actual_pnl::float, broker_pnl::float, pnl_source, price_at_resolution::float FROM active_setups WHERE id = $1`, [id]).then((r) => r.rows[0]);
// per-type fixtures: [type, root, long?, px_ref, stop_dist, fill, planned stop level (px_ref -/+ dist)]
const EXP_CASES = [
  ['EXPIRY_WEEK_AM_LONG', 'MNQ', true, 27500, 222.5, 27780],      // fill 280 above px_ref: the expiring-contract case
  ['EXPIRY_WEEK_AM_MES_LONG', 'MES', true, 7000, 80, 7060.25],    // fill 60.25 above px_ref
  ['EXPIRY_FRIDAY_SHORT', 'MNQ', false, 27500, 444.75, 27220],    // fill 280 below px_ref
  ['EXPIRY_FRIDAY_MES_SHORT', 'MES', false, 7000, 80, 6940.5],    // fill 59.5 below px_ref
];
const expLevels = ([, , long, px, dist]) => ({ entryLevel: px, stopLevel: long ? px - dist : px + dist, t1Level: px + (long ? 1000 : -1000) });

await scenario('EXPIRY (2026-12-13, row 487): MNQ morning long: plain MARKET entry (no collar), broker STOP 222.5 pts from the FILL (fill 280 above px_ref, not below px_ref), 11:30 clock flatten, broker P&L at MNQ $2/pt, never walked on NQ bars, no placeholder-target order', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await expSyms(), c = EXP_CASES[0];
  ctx.fake.lastPrices.set(S.mnqBare, c[5]);
  const resMod = await imp('server/services/resolveSetups.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    const id = await expSeed({ setupType: c[0], ...expLevels(c) });
    await goldSweepEntries(ctx, now, true); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.mnqBare), 1, 'MNQ expiry LONG opened');
    assert.equal(ctx.fake.getPosition(S.mesBare), 0, 'MES untouched');
    assert.ok(ctx.fake.sent.some((p) => String(p.symbol).startsWith(S.mnqBare) && p.orderType === 'MARKET'), 'the entry went out as a plain MARKET order on the MNQ symbol (collar-exempt)');
    const st = ctx.fake.workingStops('SELL', S.mnqBare);
    assert.equal(st.length, 1, 'one broker STOP'); assert.equal(st[0].price1, 27780 - 222.5, 'stop = FILL - 222.5 (the planned distance), NOT px_ref - 222.5 = 27277.5');
    assert.ok(st[0].price1 > c[3], 'a stop priced off px_ref would sit 500 pts from the fill');
    assert.equal(ctx.fake.workingOrders().filter((o) => o.orderType === 'LIMIT').length, 0, 'the placeholder target never became a broker order');
    inv(ctx.fake);
    // 11:30: never walked on NQ bars (a wild NQ bar must not resolve it), then the service's clock watcher marks it, sweepExits flattens, the broker's number is the P&L
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [id]);
    await withSyntheticBars([makeBar(etBarTs(-1), 20000)], () => resMod.resolveSetupsByPrice(null));
    assert.equal((await expRow(id)).status, 'ACTIVE', 'never walked on NQ bars, whatever the DB bars say');
    ctx.fake.lastPrices.set(S.mnqBare, 27800);
    await expMod.syncExits({ sweepFn: () => {} });
    const mid = await expRow(id);
    assert.deepEqual([mid.status, mid.resolution, mid.resolution_method, mid.price_at_resolution], ['RESOLVED', 'TIME_EXPIRED', 'TIMEOUT_EXIT', null], 'clock exit; price_at_resolution stays NULL (the broker fill is the truth)');
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'flattened at the clock exit'); assert.equal(ctx.fake.workingStops(undefined, S.mnqBare).length, 0, 'no stop left resting');
    await withSyntheticBars([makeBar(etBarTs(-1), 20000)], () => resMod.resolveSetupsByPrice(null));
    assert.deepEqual(await expRow(id), { status: 'RESOLVED', resolution: 'TIME_EXPIRED', resolution_method: 'TIMEOUT_EXIT', actual_pnl: expPnl('MNQ', 27780, 27800, true), broker_pnl: expPnl('MNQ', 27780, 27800, true), pnl_source: 'BROKER', price_at_resolution: 27800 });
    assert.equal((await rows(id, 'ENTRY'))[0].position_open, false);
    inv(ctx.fake);
  });
});

await scenario('EXPIRY (2026-12-13, row 487): MES Friday short: MARKET entry on the MES symbol, broker STOP 80 pts above the FILL (fill 59.5 below px_ref), 16:00 clock flatten, broker P&L at MES $5/pt, MNQ untouched, never walked on NQ bars', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await expSyms(), c = EXP_CASES[3];
  ctx.fake.lastPrices.set(S.mesBare, c[5]);
  const resMod = await imp('server/services/resolveSetups.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    const id = await expSeed({ setupType: c[0], ...expLevels(c) });
    await goldSweepEntries(ctx, now, true); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.mesBare), -1, 'MES expiry SHORT opened'); assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'MNQ untouched');
    assert.ok(ctx.fake.sent.some((p) => String(p.symbol).startsWith(S.mesBare) && p.orderType === 'MARKET'), 'MARKET entry on the MES symbol');
    const st = ctx.fake.workingStops('BUY', S.mesBare);
    assert.equal(st.length, 1); assert.equal(st[0].price1, 6940.5 + 80, 'stop = FILL + 80, not px_ref + 80 = 7080');
    assert.equal(ctx.fake.workingOrders().filter((o) => o.orderType === 'LIMIT').length, 0, 'no placeholder-target order');
    inv(ctx.fake);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [id]);
    await withSyntheticBars([makeBar(etBarTs(-1), 27510)], () => resMod.resolveSetupsByPrice(null));
    assert.equal((await expRow(id)).status, 'ACTIVE', 'never walked on NQ bars');
    ctx.fake.lastPrices.set(S.mesBare, 6930);
    await expMod.syncExits({ sweepFn: () => {} });
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mesBare), 0, 'flattened at 16:00'); assert.equal(ctx.fake.workingStops(undefined, S.mesBare).length, 0);
    await withSyntheticBars([makeBar(etBarTs(-1), 27510)], () => resMod.resolveSetupsByPrice(null));
    assert.deepEqual(await expRow(id), { status: 'RESOLVED', resolution: 'TIME_EXPIRED', resolution_method: 'TIMEOUT_EXIT', actual_pnl: expPnl('MES', 6940.5, 6930, false), broker_pnl: expPnl('MES', 6940.5, 6930, false), pnl_source: 'BROKER', price_at_resolution: 6930 });
    assert.equal(expPnl('MES', 6940.5, 6930, false), 50.5);
    inv(ctx.fake);
  });
});

await scenario('EXPIRY (2026-12-13, row 487): a dead NQ feed still refuses the MNQ seat (the NQ freshness check is kept for MNQ), no position and no order', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await expSyms(), c = EXP_CASES[0];
  ctx.fake.lastPrices.set(S.mnqBare, c[5]);
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await expSeed({ setupType: c[0], ...expLevels(c) });
    await goldSweepEntries(ctx, now, false); await ctx.settle();   // feedOk=false: FEED_STALE
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'no MNQ entry on a stale NQ feed'); assert.equal(ctx.fake.sent.length, 0, 'nothing was sent to the broker');
    inv(ctx.fake);
  });
});

await scenario('EXPIRY (2026-12-13, row 487): stop-outs for all four types (MNQ + MES, long + short): the stop sits FROM THE FILL on the 0.25 grid, its fill is accepted (never refused), P&L at the root own $/pt', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await expSyms();
  const resMod = await imp('server/services/resolveSetups.js');
  const cases = [
    { c: EXP_CASES[0], stopFill: 27557.5 },   // at the trigger
    { c: EXP_CASES[1], stopFill: 6980.0 },    // slips 0.25 through
    { c: EXP_CASES[2], stopFill: 27665.0 },   // slips 0.25 through
    { c: EXP_CASES[3], stopFill: 7020.5 },    // at the trigger
  ];
  for (const { c, stopFill } of cases) {
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {   // one per case: withSyntheticBars clears the query interceptor
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.positions.clear();
      const [type, root, long, , dist, fill] = c, bare = root === 'MNQ' ? S.mnqBare : S.mesBare;
      ctx.fake.lastPrices.set(bare, fill);
      const id = await expSeed({ setupType: type, ...expLevels(c) });
      await goldSweepEntries(ctx, now, true); await ctx.settle();
      assert.equal(ctx.fake.getPosition(bare), long ? 1 : -1, `${type}: opened`);
      const stops = ctx.fake.workingStops(long ? 'SELL' : 'BUY', bare);
      assert.equal(stops.length, 1, `${type}: one stop`); assert.equal(stops[0].price1, long ? fill - dist : fill + dist, `${type}: stop = fill -/+ ${dist}`);
      inv(ctx.fake);
      ctx.fake.fillWorking(stops[0].clientOrderId, stopFill, true); await ctx.settle(300);
      assert.equal(ctx.fake.getPosition(bare), 0, `${type}: stopped out`);
      assert.equal((await rows(id, 'STOP'))[0].status, 'FILLED', `${type}: the stop fill was accepted`);
      await withSyntheticBars([makeBar(etBarTs(-1), 27510)], () => resMod.resolveSetupsByPrice(null));
      const done = await expRow(id);
      assert.deepEqual([done.status, done.resolution, done.resolution_method, done.pnl_source], ['RESOLVED', 'STOP_HIT', 'PRICE_CLEAN', 'BROKER'], type);
      assert.equal(done.actual_pnl, expPnl(root, fill, stopFill, long), `${type}: broker P&L at the ${root} dollars a point`); assert.equal(done.price_at_resolution, stopFill);
      inv(ctx.fake);
    });
  }
});

await scenario('EXPIRY (2026-12-13, row 487): the MNQ and MES seats never block each other, in either order and either direction (per-root busy + per-symbol reconciliation); both stops rest, per-symbol reconciliation clean', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await expSyms();
  const core = await imp('server/services/strategyOrderCore.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    // [first, second] pairs: same-direction pairs (the real Mon-Thu / Friday pairs) and opposite-direction pairs (the literal "MES row does not block an MNQ entry and the reverse")
    const pairs = [[EXP_CASES[1], EXP_CASES[0]], [EXP_CASES[0], EXP_CASES[1]], [EXP_CASES[3], EXP_CASES[2]], [EXP_CASES[2], EXP_CASES[3]], [EXP_CASES[3], EXP_CASES[0]], [EXP_CASES[0], EXP_CASES[3]], [EXP_CASES[1], EXP_CASES[2]], [EXP_CASES[2], EXP_CASES[1]]];
    for (const [a, b] of pairs) {
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.positions.clear();
      const bareOf = (c) => (c[1] === 'MNQ' ? S.mnqBare : S.mesBare), rootOf = (c) => (c[1] === 'MNQ' ? 'NQ' : 'ES'), sideOf = (c) => (c[2] ? 1 : -1);
      for (const c of [a, b]) ctx.fake.lastPrices.set(bareOf(c), c[5]);
      const ida = await expSeed({ setupType: a[0], ...expLevels(a) });
      await goldSweepEntries(ctx, now, true); await ctx.settle();
      assert.equal(ctx.fake.getPosition(bareOf(a)), sideOf(a), `${a[0]} opened first`);
      assert.equal(await core.isBusyAcrossFamilies(sideOf(b) === 1 ? 'LONG' : 'SHORT', { root: rootOf(b) }), false, `an open ${a[0]} never makes the ${rootOf(b)} seat busy`);
      assert.equal(await core.isBusyAcrossFamilies(sideOf(b) === 1 ? 'SHORT' : 'LONG', { root: rootOf(b) }), false, `...not even for the opposite side`);
      const idb = await expSeed({ setupType: b[0], ...expLevels(b) });
      await goldSweepEntries(ctx, now, true); await ctx.settle();
      assert.equal(ctx.fake.getPosition(bareOf(b)), sideOf(b), `${b[0]} was NOT dropped by the open ${a[0]}`); assert.equal(ctx.fake.getPosition(bareOf(a)), sideOf(a), 'the first untouched');
      for (const c of [a, b]) assert.equal(ctx.fake.workingStops(c[2] ? 'SELL' : 'BUY', bareOf(c)).length, 1, `${c[0]} has its stop`);
      inv(ctx.fake);
      const recRes = await rec.runReconciliation(ctx.fake, realSwitch, [S.mnq, S.mes], 'PERIODIC');
      assert.equal(recRes.reconciliationReport.unknownToApp.length, 0, 'neither symbol is unknown'); assert.equal(recRes.invariantCheck.match, true);
      assert.equal(recRes.invariantCheck.bySymbol[a[1] === 'MNQ' ? S.mnq : S.mes].brokerNet, sideOf(a)); assert.equal(recRes.invariantCheck.bySymbol[b[1] === 'MNQ' ? S.mnq : S.mes].brokerNet, sideOf(b));
      assert.equal(realSwitch.isArmed(), true, 'kill switch stays armed');
      await query(`UPDATE active_setups SET status='RESOLVED', resolution='TIME_EXPIRED', resolution_method='TIMEOUT_EXIT', resolved_at=now() WHERE id = ANY($1)`, [[ida, idb]]);
      await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
      assert.equal(ctx.fake.getPosition(S.mnqBare), 0); assert.equal(ctx.fake.getPosition(S.mesBare), 0);
      inv(ctx.fake);
    }
  });
});

await scenario('EXPIRY (2026-12-13, row 487): the service ladder against the DB (harness copy of expiry_week_events): shipped off = SKIPPED_DISABLED twin; a free slot INSERTs and links; a busy slot / per-seat flags / every rung write GUARD twins (never no row); non-OK states mark the event only; expiring_contract alarms and still inserts', async () => {
  await query(`CREATE TABLE IF NOT EXISTS expiry_week_events (LIKE public.expiry_week_events)`);   // a harness-schema copy of the shape (no unique constraint copied); search_path=harness, nothing in public is touched
  await query(`CREATE SEQUENCE IF NOT EXISTS expiry_week_events_harness_seq`);
  await query(`ALTER TABLE expiry_week_events ALTER COLUMN id SET DEFAULT nextval('expiry_week_events_harness_seq')`);
  await query(`TRUNCATE expiry_week_events`);
  await resetHarnessTables(query);
  const TYPES = { EXPIRY_WEEK_AM_LONG: { root: 'NQ', dir: 1, arm: 'K1A', px: 27500, dist: 222.5, out: '11:30' }, EXPIRY_WEEK_AM_MES_LONG: { root: 'ES', dir: 1, arm: 'K1A', px: 7000, dist: 80, out: '11:30' },
    EXPIRY_FRIDAY_SHORT: { root: 'NQ', dir: -1, arm: 'K1B', px: 27500, dist: 444.75, out: '16:00' }, EXPIRY_FRIDAY_MES_SHORT: { root: 'ES', dir: -1, arm: 'K1B', px: 7000, dist: 80, out: '16:00' } };
  let n = 0;
  const ev = (type, o = {}) => { const t = TYPES[type], age = o.age ?? (5 + (n++)); return query(`INSERT INTO expiry_week_events (root, trade_date, arm, setup_type, contract, expiring_contract, adr20, stop_mult, stop_dist, fired_at, expires_at, state, action, dir, px_ref, stop_px, why, detected_at)
    VALUES ($1, CURRENT_DATE, $2, $3, 'NQZ26', $4, 500, 0.5, $5, (NOW()::timestamp - make_interval(secs => $6)), CURRENT_DATE + $7::time, $8, $9, $10, $11, $12, $13, NOW()::timestamp) RETURNING id`,
    [t.root, t.arm, type, o.expiring ?? false, o.dist ?? t.dist, age, t.out, o.state ?? 'OK', o.action ?? (t.dir === 1 ? 'LONG' : 'SHORT'), t.dir, o.px ?? t.px, o.stop === undefined ? t.px - t.dir * t.dist : o.stop, o.why ?? 'harness']).then((r) => r.rows[0].id); };
  const evRow = (id) => query(`SELECT link_status, setup_id FROM expiry_week_events WHERE id = $1`, [id]).then((r) => r.rows[0]);
  const setupRow = (id) => query(`SELECT setup_type, status, origin_status, suppression_reason, t1_level::float, stop_level::float, entry_zone_low::float, day_type_at_fire, expires_at::text, t1_label FROM active_setups WHERE id = $1`, [id]).then((r) => r.rows[0]);
  const live = async () => (await query(`SELECT count(*)::int AS n FROM active_setups WHERE setup_type LIKE 'EXPIRY\\_%' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows[0].n;
  const alarmKinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind LIKE 'EXP\\_%' ORDER BY kind`)).rows.map((r) => r.kind);
  const deps = (o = {}) => ({ simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, offFn: () => false, sweepFn: () => {}, timelineFn: async () => {}, alarmFn: async () => {}, ...o });
  const seats = expMod.EXPIRY_WEEK_ORDERS.seats;
  const saved = Object.fromEntries(Object.entries(seats).map(([k, v]) => [k, { ...v }]));
  const setSeats = (on, cap = null) => { for (const k of Object.keys(seats)) { seats[k].enabled = on.includes(k); seats[k].maxStopUsd = cap; } };
  try {
    // 0. SHIPPED CONFIG: every seat off -> every OK event is a SKIPPED_DISABLED twin, never a live row, never an order
    for (const k of Object.keys(saved)) assert.equal(saved[k].enabled, false, `${k} ships off`);
    const ids0 = []; for (const t of Object.keys(TYPES)) ids0.push([t, await ev(t)]);
    await expMod.considerEntries(deps());
    for (const [t, id] of ids0) {
      const l = await evRow(id); assert.equal(l.link_status, 'SKIPPED_DISABLED', t); assert.ok(l.setup_id, `${t}: a twin row`);
      const r = await setupRow(l.setup_id); assert.deepEqual([r.setup_type, r.status, r.origin_status, r.suppression_reason], [t, 'ACTIVE', 'SHADOW', 'GUARD_SKIPPED_DISABLED'], t);
    }
    assert.equal(await live(), 0, 'shipped off: no live row');
    // 1. seats on: a free slot INSERTs an ACTIVE/ACTIVE row with the placeholder target, the 11:30 / 16:00 expiry, NULL fire tags, and the label fits VARCHAR(100)
    await query(`DELETE FROM active_setups; DELETE FROM expiry_week_events`);
    setSeats(Object.keys(saved));
    const e1 = await ev('EXPIRY_WEEK_AM_LONG');
    await expMod.considerEntries(deps());
    const l1 = await evRow(e1); assert.equal(l1.link_status, 'LINKED'); assert.ok(l1.setup_id);
    const r1 = await setupRow(l1.setup_id);
    assert.deepEqual([r1.setup_type, r1.status, r1.origin_status, r1.suppression_reason, r1.t1_level, r1.stop_level, r1.entry_zone_low, r1.day_type_at_fire], ['EXPIRY_WEEK_AM_LONG', 'ACTIVE', 'ACTIVE', null, 28500, 27277.5, 27500, null]);
    assert.match(r1.expires_at, / 11:30:00/); assert.ok(r1.t1_label.length <= 100 && /EXPIRY WEEK AM LONG/.test(r1.t1_label));
    // 2. an NQ row is open: a 2nd OK event for the SAME type, and an OPPOSITE-side NQ event, are GUARD twins (the unique index would drop an ACTIVE insert); the ES seats are NOT blocked
    const e2 = await ev('EXPIRY_WEEK_AM_LONG'), e3 = await ev('EXPIRY_FRIDAY_SHORT'), e4 = await ev('EXPIRY_WEEK_AM_MES_LONG');
    await expMod.considerEntries(deps({ busyFn: async (dir, o) => o.root === 'NQ' }));   // the broker side is root-scoped: only NQ is busy
    for (const [id, type] of [[e2, 'EXPIRY_WEEK_AM_LONG'], [e3, 'EXPIRY_FRIDAY_SHORT']]) {
      const l = await evRow(id); assert.equal(l.link_status, 'SKIPPED_BUSY', type); assert.ok(l.setup_id, `${type}: a twin row exists: never "no row" for an OK event`);
      const r = await setupRow(l.setup_id); assert.deepEqual([r.setup_type, r.status, r.origin_status, r.suppression_reason], [type, 'ACTIVE', 'SHADOW', 'GUARD_SKIPPED_BUSY'], type);
    }
    const l4 = await evRow(e4); assert.equal(l4.link_status, 'LINKED', 'the MES long is not blocked by the NQ row / position'); assert.equal((await setupRow(l4.setup_id)).stop_level, 6920);
    assert.equal(await live(), 2, 'exactly one live NQ row and one live MES row');
    // 3. only the NQ seats on: the ES events are SKIPPED_DISABLED twins, NQ unaffected
    await query(`DELETE FROM active_setups; DELETE FROM expiry_week_events`);
    setSeats(['EXPIRY_WEEK_AM_LONG', 'EXPIRY_FRIDAY_SHORT']);
    const nq = await ev('EXPIRY_WEEK_AM_LONG'), es = await ev('EXPIRY_WEEK_AM_MES_LONG');
    await expMod.considerEntries(deps());
    assert.equal((await evRow(nq)).link_status, 'LINKED'); assert.equal((await evRow(es)).link_status, 'SKIPPED_DISABLED'); assert.ok((await evRow(es)).setup_id);
    assert.equal(await live(), 1);
    // 4. non-OK states: marked on the event, no row; STALE / NO_SCID / NO_SESSION / ADR_STALE alarm (non-pausing), NO_TRIGGER raises nothing
    await query(`DELETE FROM active_setups; DELETE FROM expiry_week_events`);
    const before = (await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n;
    const states = {}; let w = 0;
    for (const s of ['NO_TRIGGER', 'STALE', 'NO_SCID', 'NO_SESSION', 'ADR_STALE']) states[s] = await ev('EXPIRY_WEEK_AM_LONG', { state: s, action: 'NONE', stop: null, why: `harness ${s} ${w++}` });
    await expMod.considerEntries(deps({ alarmFn: undefined }));   // the REAL alarm path (the service's raiseAlarm into the harness amt_tell_alarms)
    for (const [s, id] of Object.entries(states)) { const l = await evRow(id); assert.equal(l.link_status, s); assert.equal(l.setup_id, null); }
    assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n, before, 'no row for a non-OK event');
    assert.deepEqual(await alarmKinds(), ['EXP_ADR_STALE', 'EXP_NO_SCID', 'EXP_NO_SESSION', 'EXP_STALE'], 'four alarms, none for NO_TRIGGER');
    assert.equal(expMod.getExpiryWeekOrdersStatus().selfPaused, null, 'feed alarms never pause the service');
    // 5. expiring_contract: alarms (non-pausing) and does not block
    const alarms = [];
    const ex = await ev('EXPIRY_FRIDAY_MES_SHORT', { expiring: true });
    await expMod.considerEntries(deps({ alarmFn: async (k, d, p) => { alarms.push([k, p]); } }));   // seats on only for NQ in this step
    assert.deepEqual(alarms, [['EXP_EXPIRING_CONTRACT', false]]); assert.equal((await evRow(ex)).link_status, 'SKIPPED_DISABLED', 'seat off here: the alarm only tells');
    setSeats(Object.keys(saved));
    const ex2 = await ev('EXPIRY_FRIDAY_MES_SHORT', { expiring: true });
    await expMod.considerEntries(deps({ alarmFn: async (k, d, p) => { alarms.push([k, p]); } }));
    assert.equal((await evRow(ex2)).link_status, 'LINKED', 'an expiring-contract event still becomes an order'); assert.deepEqual(alarms[1], ['EXP_EXPIRING_CONTRACT', false]);
    assert.equal(expMod.getExpiryWeekOrdersStatus().selfPaused, null);
    // 6. every earlier rung writes a twin; none creates a live row
    await query(`DELETE FROM active_setups; DELETE FROM expiry_week_events`);
    const rungs = [['off', { offFn: () => true }, 'SKIPPED_DISABLED', 'GUARD_SKIPPED_DISABLED'], ['sim', { simFn: () => false }, 'SKIPPED_NOT_SIM', 'GUARD_SKIPPED_NOT_SIM'], ['disarm', { armedFn: () => false }, 'SKIPPED_DISARMED', 'GUARD_SKIPPED_DISARMED'],
      ['early', { earlyCloseFn: () => true }, 'SKIPPED_EARLY_CLOSE', 'GUARD_SKIPPED_EARLY_CLOSE'], ['roster', { rosterFn: () => true }, SIM1_ROSTER_REASON, SIM1_ROSTER_REASON], ['busy-broker', { busyFn: async () => true }, 'SKIPPED_BUSY', 'GUARD_SKIPPED_BUSY']];
    for (const [nm, d, want, reason] of rungs) {
      const id = await ev('EXPIRY_WEEK_AM_MES_LONG');
      await expMod.considerEntries(deps(d));
      const l = await evRow(id); assert.equal(l.link_status, want.slice(0, 24), nm); assert.ok(l.setup_id, `${nm}: a twin row`);
      const r = await setupRow(l.setup_id); assert.deepEqual([r.status, r.origin_status, r.suppression_reason], ['ACTIVE', 'SHADOW', reason], nm);
      assert.equal(await live(), 0, `${nm}: no live row was created`);
      await query(`DELETE FROM active_setups`);   // free the twin slot: the next rung is a new event
    }
    const late = await ev('EXPIRY_WEEK_AM_MES_LONG', { age: 200 });
    await expMod.considerEntries(deps());
    assert.equal((await evRow(late)).link_status, 'SKIPPED_LATE'); assert.ok((await evRow(late)).setup_id); assert.equal(await live(), 0);
    // stop cap (the user's option 4): at the row's own $/pt (MNQ 222.5 x $2 = $445; MES 80 x $5 = $400)
    await query(`DELETE FROM active_setups`);
    setSeats(Object.keys(saved), 420);
    const capNq = await ev('EXPIRY_WEEK_AM_LONG'), capEs = await ev('EXPIRY_WEEK_AM_MES_LONG');
    await expMod.considerEntries(deps());
    assert.equal((await evRow(capNq)).link_status, 'SKIPPED_STOP_CAP', 'MNQ 222.5 pts x $2 = $445 > $420'); assert.ok((await evRow(capNq)).setup_id);
    assert.equal((await evRow(capEs)).link_status, 'LINKED', 'MES 80 pts x $5 = $400 <= $420');
    assert.equal(await live(), 1);
    // 7. a geometry-broken event (stop on the wrong side) is marked, never inserted
    await query(`DELETE FROM active_setups`); setSeats(Object.keys(saved));
    const bad = await ev('EXPIRY_WEEK_AM_LONG', { stop: 27600 });
    await expMod.considerEntries(deps());
    assert.equal((await evRow(bad)).link_status, 'SKIPPED_GEOMETRY'); assert.equal((await evRow(bad)).setup_id, null); assert.equal(await live(), 0);
  } finally {
    for (const [k, v] of Object.entries(saved)) Object.assign(seats[k], v);
  }
  for (const k of Object.keys(saved)) assert.equal(seats[k].enabled, false, `${k} restored to shipped off`);
});

await scenario('EXPIRY (2026-12-13, row 487): reader failures (a crash, an unusable answer) raise the non-pausing EXP_READER alarm and never pause the service; the reader of each root starts once per date', async () => {
  const kinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind = 'EXP_READER'`)).rows.map((r) => r.kind);
  const clock = { date: '2026-12-14', sec: 36000 };   // not 2026-12-15: the once-per-date check below uses that date
  assert.equal(await expMod.startReader(clock, 'NQ', { readerFn: async () => { throw new Error('harness reader boom'); } }), null);
  assert.deepEqual(await kinds(), ['EXP_READER']);
  const odd = await expMod.startReader({ ...clock, date: '2026-12-17' }, 'ES', { readerFn: async () => ({ foo: 1 }) });   // no state: unusable
  assert.deepEqual(odd, { foo: 1 });
  assert.equal(expMod.getExpiryWeekOrdersStatus().selfPaused, null, 'reader alarms are non-pausing');
  const ok = await expMod.startReader({ ...clock, date: '2026-12-18' }, 'ES', { readerFn: async () => ({ state: 'NO_TRIGGER' }) });
  assert.deepEqual(ok, { state: 'NO_TRIGGER' });
  // once per date and root: Tuesday 10:00:05 ET with no event yet -> both roots start; the same minute again -> none; before 10:00 -> none
  const tue = new Date('2026-12-15T15:00:05Z'), started = [], rf = async (root) => { started.push(root); return { state: 'NO_TRIGGER' }; };
  const opts = { q: query, readerFn: rf, simFn: () => true, shortFn: () => false, awaitReaders: true };
  assert.deepEqual((await expMod.maybeStartReaders(tue, opts)).sort(), ['ES', 'NQ']); assert.deepEqual(started.sort(), ['ES', 'NQ']);
  assert.deepEqual(await expMod.maybeStartReaders(tue, opts), [], 'once per ET date and root');
  assert.deepEqual(await expMod.maybeStartReaders(new Date('2026-12-16T14:59:00Z'), opts), [], 'not before 10:00:00 ET');
});

await scenario('EXPIRY (2026-12-13, row 487): SIERRA_USE_OCO_BRACKET self-pauses the service (the placeholder target would become a real order); a self-paused service writes twins only, even with every seat on', async () => {
  assert.equal(await expMod.guardOcoBracket({ SIERRA_USE_OCO_BRACKET: 'false' }), false); assert.equal(expMod.getExpiryWeekOrdersStatus().selfPaused, null);
  const seats = expMod.EXPIRY_WEEK_ORDERS.seats, saved = Object.fromEntries(Object.entries(seats).map(([k, v]) => [k, { ...v }]));
  try {
    assert.equal(await expMod.guardOcoBracket({ SIERRA_USE_OCO_BRACKET: 'true' }), true);
    assert.match(String(expMod.getExpiryWeekOrdersStatus().selfPaused), /EXP_OCO_BRACKET/);
    assert.ok((await query(`SELECT 1 FROM amt_tell_alarms WHERE kind = 'EXP_OCO_BRACKET'`)).rows.length >= 1);
    for (const k of Object.keys(seats)) seats[k].enabled = true;
    await query(`DELETE FROM active_setups; DELETE FROM expiry_week_events`);
    const id = await query(`INSERT INTO expiry_week_events (root, trade_date, arm, setup_type, contract, expiring_contract, stop_dist, fired_at, expires_at, state, action, dir, px_ref, stop_px, why, detected_at)
      VALUES ('NQ', CURRENT_DATE, 'K1A', 'EXPIRY_WEEK_AM_LONG', 'NQH27', false, 222.5, NOW()::timestamp - interval '5 seconds', CURRENT_DATE + time '11:30', 'OK', 'LONG', 1, 27500, 27277.5, 'harness', NOW()::timestamp) RETURNING id`).then((r) => r.rows[0].id);
    await expMod.considerEntries({ simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, sweepFn: () => {}, timelineFn: async () => {}, alarmFn: async () => {} });   // the REAL offFn (selfPaused)
    const l = (await query(`SELECT link_status, setup_id FROM expiry_week_events WHERE id = $1`, [id])).rows[0];
    assert.equal(l.link_status, 'SKIPPED_DISABLED'); assert.ok(l.setup_id);
    assert.deepEqual((await query(`SELECT status, origin_status, suppression_reason FROM active_setups WHERE id = $1`, [l.setup_id])).rows[0], { status: 'ACTIVE', origin_status: 'SHADOW', suppression_reason: 'GUARD_SKIPPED_DISABLED' });
  } finally { for (const [k, v] of Object.entries(saved)) Object.assign(seats[k], v); }
});

await scenario('EXPIRY (2026-12-13, row 487): reconcile raises the PAUSING alarms: EXP_DOUBLE_ENTRY is per ROOT (an NQ row + an ES row is fine, two NQ-root rows alarm), EXP_GENERIC_RESOLUTION (a mark-to-market close), EXP_UNFLATTENED (resolved, position still open)', async () => {
  const kinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind LIKE 'EXP\\_%' ORDER BY kind`)).rows.map((r) => r.kind);
  const run = async () => { for (let i = 0; i < 16; i++) await expMod.reconcileExpiryWeekOrders(); };   // outside 09:30-16:30 ET reconcile only runs every 15th tick: 16 calls always include one full run
  await resetHarnessTables(query);
  await query(`DELETE FROM amt_tell_alarms WHERE kind IN ('EXP_DOUBLE_ENTRY','EXP_GENERIC_RESOLUTION','EXP_UNFLATTENED')`);
  // NQ long + ES long open together: the per-root rule is satisfied
  await expSeed({ setupType: 'EXPIRY_WEEK_AM_LONG', ...expLevels(EXP_CASES[0]) }); await expSeed({ setupType: 'EXPIRY_WEEK_AM_MES_LONG', ...expLevels(EXP_CASES[1]) });
  await run();
  assert.ok(!(await kinds()).includes('EXP_DOUBLE_ENTRY'), 'an NQ row and an ES row open together is NOT a double entry');
  // two NQ-root rows (long + short) open together: the alarm
  const nqShort = await expSeed({ setupType: 'EXPIRY_FRIDAY_SHORT', ...expLevels(EXP_CASES[2]), firedAt: '2026-11-25 10:00:01' });
  await run();
  assert.ok((await kinds()).includes('EXP_DOUBLE_ENTRY'), 'two NQ-root rows are a double entry');
  // a generic close (mark-to-market) of an ACTIVE-origin expiry row
  await query(`UPDATE active_setups SET trade_date = CURRENT_DATE WHERE setup_type LIKE 'EXPIRY\\_%'`);
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'MARK_TO_MARKET', resolved_at = NOW()::timestamp WHERE setup_type = 'EXPIRY_WEEK_AM_MES_LONG'`);
  await run();
  assert.ok((await kinds()).includes('EXP_GENERIC_RESOLUTION'));
  // resolved 5 minutes ago, entry filled, broker position still open
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT', resolved_at = NOW()::timestamp - interval '5 minutes' WHERE id = $1`, [nqShort]);
  await query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, status, side, order_type, quantity, position_open, filled_quantity, symbol, exchange) VALUES ($1, 'ENTRY', $2, 'FILLED', 'SELL', 'MARKET', 1, TRUE, 1, 'MNQH7', 'CME')`, [nqShort, `HX${nqShort}`]);
  await run();
  assert.ok((await kinds()).includes('EXP_UNFLATTENED'));
  assert.match(String(expMod.getExpiryWeekOrdersStatus().selfPaused), /EXP_OCO_BRACKET/, 'the first pause wins: still the OCO reason from the scenario above');
});

console.log(`\n${passed} passed, ${failed} failed${failed ? ': ' + failures.join('; ') : ''}`);
process.exit(failed ? 1 : 0);
