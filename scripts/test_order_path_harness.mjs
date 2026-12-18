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
  if (process.env.HARNESS_ONLY && !name.includes(process.env.HARNESS_ONLY)) return;   // dev filter: HARNESS_ONLY=NOISE_BAND runs just those scenarios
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
// 2026-12-17: the scenarios below were written for the one-position, 1-MNQ book. The shipped switches went ON 12-17 (stack onto winners, noise band
// 2 MNQ), so pin both to that baseline here; the STACK ONTO / NOISE BAND 2 MNQ scenarios at the end turn each on explicitly.
const pinStack = await imp('server/services/stackOntoWinners.js'), pinSize = await imp('server/services/sierraChart/propCushionSizing.js');
const SHIPPED_SWITCHES = { stack: pinStack.STACK_ONTO_WINNERS.enabled, nb2: pinSize.SEAT_FIXED_QTY.enabled };
pinStack.STACK_ONTO_WINNERS.enabled = false; pinSize.SEAT_FIXED_QTY.enabled = false;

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
    for (const t of ['IB_HIGH_FADE_SHORT', 'FLOOR_R1_FADE_SHORT_OVERNIGHT', 'PD_LOW_FADE_SHORT']) {   // left the forward test 2026-12-17 (user: level fades off)
      assert.equal(eligMod.SIM_FORWARD_TEST.has(t), false, `${t} left the map`); assert.equal(eligMod.isSimForwardTest(t), false, t); assert.equal((await eligMod.checkLiveRoster(t)).blocked, true, t);
    }
    for (const t of ['STOP_SWEEP_LONG', 'STOP_SWEEP_SHORT', 'OPEN_DRIVE_LONG']) {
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
    const a30Id = await seedSwitchSetup({ setupType: 'STOP_SWEEP_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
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
    // 7c: Unfilled ACTIVE SHORT (exempt A30) blocks opposite-direction LONG SHADOW via isOppositeDirectionOpen (STOP_SWEEP_SHORT: IB_HIGH_FADE_SHORT left the A30 map 2026-12-17)
    await seedSwitchSetup({ setupType: 'STOP_SWEEP_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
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
  // 5. a stale event (age > 90 s) is SKIPPED_LATE as a twin; the default enabled:true config inserts and links an ACTIVE row cleanly
  const late = await ev({ level: 'LATE', level_px: 3900, age: 200 });
  await goldMod.considerEntries(deps());
  assert.equal((await evRow(late)).link_status, 'SKIPPED_LATE'); assert.ok((await evRow(late)).setup_id);
  const dflt = await ev({ level: 'DFLT', level_px: 3800 });
  await goldMod.considerEntries({ simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, refFn: async () => ({ close: 4101.5, age_sec: 3 }), sweepFn: () => {}, timelineFn: async () => {} });
  assert.equal((await evRow(dflt)).link_status, 'LINKED', 'default enabled:true inserts an ACTIVE gold row cleanly'); assert.ok((await evRow(dflt)).setup_id);
  assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups WHERE setup_type LIKE 'GOLD\\_MONTH\\_%' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows[0].n, 1);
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

await scenario('GOLD_MONTH (2026-12-14, MGC vs EQUITY DLL): -$1,050 MGC loss blocks GOLD_MONTH_LONG (GUARD_DLL) without blocking OOB_ORB_LONG (MNQ), and -$1,050 MNQ loss blocks OOB_ORB_LONG without blocking GOLD_MONTH_LONG', async (ctx) => {
  const savedUsd = process.env.DTC_DLL_LIMIT_USD;
  const savedMgcUsd = process.env.DTC_DLL_LIMIT_MGC_USD;
  const savedGbx = process.env.DTC_GLOBEX_TRADE_ACCOUNT;
  process.env.DTC_DLL_LIMIT_USD = '1000';
  process.env.DTC_DLL_LIMIT_MGC_USD = '1000';
  process.env.DTC_GLOBEX_TRADE_ACCOUNT = 'TEST-ACCT';
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await goldSymbols();
  const seedPriorLoss = async ({ setupType, symbol, brokerPnl, firedAt }) => {
    const lid = await goldSeed({ setupType, originStatus: 'ACTIVE', status: 'ACTIVE', entryLevel: 4100, stopLevel: 4000, t1Level: 5100, firedAt });
    await query(`UPDATE active_setups SET trade_date = CURRENT_DATE, status = 'RESOLVED', origin_status = 'ACTIVE', broker_pnl = $2, resolved_at = NOW() WHERE id = $1`, [lid, brokerPnl]);
    await query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, symbol, exchange, side, order_type, quantity, trade_account, status, filled_quantity, position_open, submitted_at)
                 VALUES ($1, 'ENTRY', $2, $3, '', 'BUY', 'MARKET', 1, 'TEST-ACCT', 'FILLED', 1, FALSE, NOW())`, [lid, `E${lid}`, symbol]);
  };
  try {
    // Case A: -$1,050 on MGC blocks GOLD_MONTH_LONG -> GUARD_DLL, while OOB_ORB_LONG fills on MNQ
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness');
      ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.positions.clear();
      await seedPriorLoss({ setupType: 'GOLD_MONTH_SHORT', symbol: S.gold, brokerPnl: -1050, firedAt: '2026-11-25 08:25:00' });
      ctx.fake.lastPrices.set(S.goldBare, 4101.4);
      ctx.fake.lastPrices.set(S.mnqBare, 27500);
      const gid = await goldSeed({ setupType: 'GOLD_MONTH_LONG', entryLevel: 4101.4, stopLevel: 4015.4, t1Level: 5101.4, firedAt: '2026-11-25 08:51:00' });
      const mid = await goldSeed({ setupType: 'OOB_ORB_LONG', entryLevel: 27500, stopLevel: 27420, t1Level: 27660, firedAt: '2026-11-25 10:15:00' });
      await sweepMod.sweepEntries(ctx.fake, {
        eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
        entryFeedGateFn: async () => ({ ok: true }),
        entryContractGateFn: async () => ({ blocked: false, reason: null }),
        checkEntryGatesFn: async () => ({ blocked: false }),
        now,
      });
      await ctx.settle();
      const gRow = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id = $1`, [gid])).rows[0];
      assert.deepEqual(gRow, { origin_status: 'SHADOW', status: 'ACTIVE', suppression_reason: 'GUARD_DLL' }, 'MGC loss blocks GOLD_MONTH_LONG with GUARD_DLL');
      assert.equal(ctx.fake.sent.filter((p) => String(p.symbol).startsWith(S.goldBare)).length, 0, 'no MGC order sent');
      assert.equal(ctx.fake.getPosition(S.goldBare), 0, 'MGC stays flat');
      assert.equal(ctx.fake.getPosition(S.mnqBare), 1, 'MNQ OOB_ORB_LONG fills despite MGC DLL breach');
      assert.equal((await query(`SELECT origin_status FROM active_setups WHERE id = $1`, [mid])).rows[0].origin_status, 'ACTIVE');
    });

    // Case B: -$1,050 on MNQ blocks OOB_ORB_LONG -> GUARD_DLL, while GOLD_MONTH_LONG fills on MGC
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness');
      ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.positions.clear();
      await seedPriorLoss({ setupType: 'OOB_ORB_SHORT', symbol: S.mnq, brokerPnl: -1050, firedAt: '2026-11-25 10:05:00' });
      ctx.fake.lastPrices.set(S.goldBare, 4101.4);
      ctx.fake.lastPrices.set(S.mnqBare, 27500);
      const mid = await goldSeed({ setupType: 'OOB_ORB_LONG', entryLevel: 27500, stopLevel: 27420, t1Level: 27660, firedAt: '2026-11-25 10:15:00' });
      const gid = await goldSeed({ setupType: 'GOLD_MONTH_LONG', entryLevel: 4101.4, stopLevel: 4015.4, t1Level: 5101.4, firedAt: '2026-11-25 08:51:00' });
      await sweepMod.sweepEntries(ctx.fake, {
        eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }),
        entryFeedGateFn: async () => ({ ok: true }),
        entryContractGateFn: async () => ({ blocked: false, reason: null }),
        checkEntryGatesFn: async () => ({ blocked: false }),
        now,
      });
      await ctx.settle();
      const mRow = (await query(`SELECT origin_status, status, suppression_reason FROM active_setups WHERE id = $1`, [mid])).rows[0];
      assert.deepEqual(mRow, { origin_status: 'SHADOW', status: 'ACTIVE', suppression_reason: 'GUARD_DLL' }, 'MNQ loss blocks OOB_ORB_LONG with GUARD_DLL');
      assert.equal(ctx.fake.sent.filter((p) => String(p.symbol).startsWith(S.mnqBare)).length, 0, 'no MNQ order sent');
      assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'MNQ stays flat');
      assert.equal(ctx.fake.getPosition(S.goldBare), 1, 'MGC GOLD_MONTH_LONG fills despite MNQ DLL breach');
      assert.equal((await query(`SELECT origin_status FROM active_setups WHERE id = $1`, [gid])).rows[0].origin_status, 'ACTIVE');
    });
  } finally {
    if (savedUsd === undefined) delete process.env.DTC_DLL_LIMIT_USD; else process.env.DTC_DLL_LIMIT_USD = savedUsd;
    if (savedMgcUsd === undefined) delete process.env.DTC_DLL_LIMIT_MGC_USD; else process.env.DTC_DLL_LIMIT_MGC_USD = savedMgcUsd;
    if (savedGbx === undefined) delete process.env.DTC_GLOBEX_TRADE_ACCOUNT; else process.env.DTC_GLOBEX_TRADE_ACCOUNT = savedGbx;
  }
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
    // 0. EVERY SEAT OFF -> every OK event is a SKIPPED_DISABLED twin, never a live row, never an order. Since 2026-12-13 the config ships the two Friday shorts ON and the
    //    two morning longs OFF (the user's pick), so the shipped state is asserted, then all four are switched off for this step.
    for (const k of Object.keys(saved)) assert.equal(saved[k].enabled, k.startsWith('EXPIRY_FRIDAY_'), `${k} shipped state`);
    setSeats([]);
    const ids0 = []; for (const t of Object.keys(TYPES)) ids0.push([t, await ev(t)]);
    await expMod.considerEntries(deps());
    for (const [t, id] of ids0) {
      const l = await evRow(id); assert.equal(l.link_status, 'SKIPPED_DISABLED', t); assert.ok(l.setup_id, `${t}: a twin row`);
      const r = await setupRow(l.setup_id); assert.deepEqual([r.setup_type, r.status, r.origin_status, r.suppression_reason], [t, 'ACTIVE', 'SHADOW', 'GUARD_SKIPPED_DISABLED'], t);
    }
    assert.equal(await live(), 0, 'every seat off: no live row');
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
  for (const k of Object.keys(saved)) assert.equal(seats[k].enabled, k.startsWith('EXPIRY_FRIDAY_'), `${k} restored to its shipped state (Friday shorts on, morning longs off)`);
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

// ---------------------------------------------------------------------------------------------------------------------------------
// NOISE_BAND_ (2026-12-13, noiseBandOrders.js, registers rows 500 / 505; 1 MNQ, shipped enabled:false). Scenarios drive the order path with seeded rows (stop distance = 0.25 x the reader's adr20, kept from the row and
// re-measured from the FILL) and the service against a harness-schema copy of noise_band_events. Symbols come from contractSymbolForSetupType. Every scenario ends with the one-working-stop invariant (cv-115).
// ---------------------------------------------------------------------------------------------------------------------------------
const nbMod = await imp('server/services/noiseBandOrders.js');
const nbFresh = (tag) => import(`${path.join(REPO, 'server/services/noiseBandOrders.js')}?fresh=${tag}${Date.now()}`);   // a NEW module instance = a fresh process's in-memory state
const nbSyms = async () => {
  const cs = await imp('server/services/sierraChart/contractSymbol.js');
  const mnq = cs.contractSymbolForSetupType('NOISE_BAND_LONG', '2026-11-25').orderSymbol;
  assert.equal(cs.contractSymbolForSetupType('NOISE_BAND_SHORT', '2026-11-25').orderSymbol, mnq); assert.equal(mnq, cs.contractSymbolForSetupType('OOB_ORB_LONG', '2026-11-25').orderSymbol); assert.match(mnq, /^MNQ/);
  return { mnq, mnqBare: mnq.replace(/\.CME$/, '') };
};
const nbExpiryTs = '2026-11-25 10:00:00';
const nbSeed = (o) => goldSeed({ firedAt: nbExpiryTs, ...o });
const nbLevels = (px, dist, long) => ({ entryLevel: px, stopLevel: long ? px - dist : px + dist, t1Level: px + (long ? 1000 : -1000) });
const nbRow = (id) => query(`SELECT status, resolution, resolution_method, actual_pnl::float, broker_pnl::float, pnl_source, price_at_resolution::float, resolved_at IS NOT NULL AS has_resolved_at FROM active_setups WHERE id = $1`, [id]).then((r) => r.rows[0]);
const nbToday = (ids) => query(`UPDATE active_setups SET trade_date = CURRENT_DATE WHERE id = ANY($1)`, [ids]);   // the service reads CURRENT_DATE: seeded rows live on 2026-11-25 so the sweep's pinned clock applies
const nbBack = (id, ts = '2026-11-25 10:00:00') => query(`UPDATE active_setups SET trade_date = '2026-11-25', fired_at = $2, expires_at = '2026-11-25 16:00:00' WHERE id = $1`, [id, ts]);   // ... and a row the service wrote today goes back so the pinned-clock sweep places it
const nbDeps = (o = {}) => ({ simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, offFn: () => false, sweepFn: () => {}, timelineFn: async () => {}, alarmFn: async () => {}, ...o });
const nbOn = { ...nbMod.NOISE_BAND_ORDERS, enabled: true };
const nbPnl = (entry, exit, long) => expPnl('MNQ', entry, exit, long);
const nbResetBook = (ctx) => { ctx.fake.book.clear(); ctx.fake.sent.length = 0; ctx.fake.cancels.length = 0; ctx.fake.positions.clear(); ctx.fake.rejectNext.length = 0; };
const nbEventTable = async () => {
  await query(`CREATE TABLE IF NOT EXISTS noise_band_events (LIKE public.noise_band_events)`);   // a harness-schema copy of the shape; search_path=harness, nothing in public is touched
  await query(`CREATE SEQUENCE IF NOT EXISTS noise_band_events_harness_seq`);
  await query(`ALTER TABLE noise_band_events ALTER COLUMN id SET DEFAULT nextval('noise_band_events_harness_seq')`);
  await query(`ALTER TABLE noise_band_events ALTER COLUMN detected_at SET DEFAULT NOW()::timestamp`);   // LIKE does not copy defaults
  await query(`CREATE UNIQUE INDEX IF NOT EXISTS noise_band_events_harness_uq ON noise_band_events (root, trade_date, check_min)`);   // the LIKE copy has no constraint; insertEvent needs the conflict target
  await query(`TRUNCATE noise_band_events`);
};
const nbToday0 = async () => (await query(`SELECT CURRENT_DATE::text AS d`)).rows[0].d;
let nbEvN = 0;
// a pending event as processCheck would write it (seat mode); minutes = the check (600 = 10:00)
const nbEv = async (o = {}) => {
  const d = await nbToday0(), m = o.check ?? (600 + 30 * (nbEvN++ % 12)), at = `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
  const age = o.age ?? 5;
  return query(`INSERT INTO noise_band_events (root, trade_date, check_min, at_time, state, contract, price, adr20, stop_dist, seat_state, act_exit, act_dir, fired_at, expires_at, link_status, detected_at)
    VALUES ('NQ', CURRENT_DATE, $1, $2, $3, 'NQZ26', $4, $5, $6, 'flat', $7, $8, (NOW()::timestamp - make_interval(secs => $9)), CURRENT_DATE + time '16:00', $10, NOW()::timestamp) RETURNING id`,
  [m, at, o.state ?? 'OK', o.px ?? 27500, o.adr === undefined ? 624 : o.adr, o.dist === undefined ? 156 : o.dist, o.exit ?? false, o.dir === undefined ? 1 : o.dir, age, o.link ?? null]).then((r) => r.rows[0].id);
};
const nbEvRow = (id) => query(`SELECT link_status, setup_id, exit_setup_id FROM noise_band_events WHERE id = $1`, [id]).then((r) => r.rows[0]);
const nbAlarmKinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind LIKE 'NB\\_%' ORDER BY kind`)).rows.map((r) => r.kind);
const nbOpenLong = async (ctx, now, S, { long = true, px = 27500, adr = 624, fill = px + 280, firedAt = nbExpiryTs } = {}) => {   // seed + sweep: a filled position with its resting stop; returns { id, dist }
  const dist = nbMod.stopDistanceOf(adr);
  ctx.fake.lastPrices.set(S.mnqBare, fill);
  const id = await nbSeed({ setupType: long ? 'NOISE_BAND_LONG' : 'NOISE_BAND_SHORT', firedAt, ...nbLevels(px, dist, long) });
  await goldSweepEntries(ctx, now, true); await ctx.settle();
  return { id, dist, fill, long };
};

await scenario('NOISE_BAND (2026-12-13, rows 500 / 505): plain MARKET entry (no collar) with the broker STOP 0.25 x adr20 from the FILL for several adr20 values (fill 280 away from px_ref), long below / short above on the 0.25 grid, no placeholder-target order', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms();
  for (const [adr, long, fill] of [[624, true, 27780], [889.6, false, 27220], [1000, true, 27500.25], [453.37, false, 27499.75]]) {
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {   // one per case: withSyntheticBars would clear the interceptor
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
      const dist = nbMod.stopDistanceOf(adr), o = await nbOpenLong(ctx, now, S, { long, adr, fill });
      assert.equal(ctx.fake.getPosition(S.mnqBare), long ? 1 : -1, `adr20 ${adr}: opened`);
      assert.ok(ctx.fake.sent.some((p) => String(p.symbol).startsWith(S.mnqBare) && p.orderType === 'MARKET'), 'a plain MARKET entry on the MNQ symbol (collar-exempt)');
      const st = ctx.fake.workingStops(long ? 'SELL' : 'BUY', S.mnqBare);
      assert.equal(st.length, 1, `adr20 ${adr}: one broker STOP`); assert.equal(st[0].price1, long ? fill - dist : fill + dist, `adr20 ${adr}: stop = FILL -/+ ${dist} (0.25 x adr20 on the tick), not px_ref -/+ ${dist}`);
      assert.equal(Math.round(st[0].price1 / 0.25) * 0.25, st[0].price1, 'on the 0.25 grid'); assert.equal(Math.abs(fill - st[0].price1), dist);
      assert.equal(ctx.fake.workingOrders().filter((x) => x.orderType === 'LIMIT').length, 0, 'the placeholder target never became a broker order');
      inv(ctx.fake);
      assert.ok(o.id);
    });
  }
});

await scenario('NOISE_BAND (2026-12-13): 16:00:00 clock exit through the service watcher AND through the sweepExits expires_at clause alone; broker P&L at MNQ $2/pt; never walked on NQ bars', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms(), resMod = await imp('server/services/resolveSetups.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    const o = await nbOpenLong(ctx, now, S, { long: true, fill: 27780 });
    assert.equal(ctx.fake.getPosition(S.mnqBare), 1); inv(ctx.fake);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [o.id]);
    await withSyntheticBars([makeBar(etBarTs(-1), 20000)], () => resMod.resolveSetupsByPrice(null));
    assert.equal((await nbRow(o.id)).status, 'ACTIVE', 'never walked on NQ bars, whatever the DB bars say');
    ctx.fake.lastPrices.set(S.mnqBare, 27800);
    await nbToday([o.id]); await nbMod.syncExits({ sweepFn: () => {} });
    assert.deepEqual((await nbRow(o.id)).resolution_method, 'TIMEOUT_EXIT');
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'flattened'); assert.equal(ctx.fake.workingStops(undefined, S.mnqBare).length, 0, 'no stop left resting'); inv(ctx.fake);
    const done = await nbRow(o.id);
    assert.deepEqual([done.status, done.resolution, done.resolution_method, done.pnl_source, done.actual_pnl], ['RESOLVED', 'TIME_EXPIRED', 'TIMEOUT_EXIT', 'BROKER', nbPnl(27780, 27800, true)]);
    // the sweepExits expires_at clause alone (the service watcher stopped): an ACTIVE filled row past expires_at is flattened by sweepExits itself
  });
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {   // a fresh harness: withSyntheticBars above cleared the interceptor
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
    const o2 = await nbOpenLong(ctx, now, S, { long: false, fill: 27220 }); assert.equal(ctx.fake.getPosition(S.mnqBare), -1);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [o2.id]);
    ctx.fake.lastPrices.set(S.mnqBare, 27210);
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'sweepExits flattened it on its own expires_at clause'); assert.equal(ctx.fake.workingStops(undefined, S.mnqBare).length, 0); inv(ctx.fake);
  });
});

await scenario('NOISE_BAND (2026-12-13): a RULE exit at a check (no timeout, before expires_at): the service marks the row RESOLVED / RULE_EXIT, sweepExits flattens and cancels the stop, actual_pnl comes from the two broker fills in the closing path, never MARK_TO_MARKET, no pausing alarm', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms(), resMod = await imp('server/services/resolveSetups.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await query(`DELETE FROM amt_tell_alarms`);
    const o = await nbOpenLong(ctx, now, S, { long: true, fill: 27780 });
    assert.equal(ctx.fake.getPosition(S.mnqBare), 1); assert.equal(ctx.fake.workingStops('SELL', S.mnqBare).length, 1); inv(ctx.fake);
    await nbToday([o.id]);
    ctx.fake.lastPrices.set(S.mnqBare, 27755.5);
    const closed = await nbMod.markRuleExits({ sweepFn: () => {} });
    assert.deepEqual(closed, [o.id]); const mid = await nbRow(o.id);
    assert.deepEqual([mid.status, mid.resolution, mid.resolution_method, mid.has_resolved_at], ['RESOLVED', 'TIME_EXPIRED', 'RULE_EXIT', true], 'marked, resolved_at set, its own label');
    assert.deepEqual(await nbMod.markRuleExits({ sweepFn: () => {} }), [], 'a second poll cannot double-resolve');
    inv(ctx.fake);   // still one working stop while the flatten is pending
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'flattened at the rule exit'); assert.equal(ctx.fake.workingStops(undefined, S.mnqBare).length, 0, 'the stop was cancelled'); inv(ctx.fake);
    const done = await nbRow(o.id);
    assert.deepEqual([done.status, done.resolution_method, done.pnl_source, done.actual_pnl, done.broker_pnl, done.price_at_resolution], ['RESOLVED', 'RULE_EXIT', 'BROKER', nbPnl(27780, 27755.5, true), nbPnl(27780, 27755.5, true), 27755.5], 'real actual_pnl from the broker fills; the label is kept');
    assert.ok(done.actual_pnl < 0); assert.equal((await rows(o.id, 'ENTRY'))[0].position_open, false);
    await withSyntheticBars([makeBar(etBarTs(-1), 20000)], () => resMod.resolveSetupsByPrice(null));
    assert.deepEqual(await nbRow(o.id), done, 'the resolver leaves a rule-exited row alone');
    for (let i = 0; i < 16; i++) await nbMod.reconcileNoiseBandOrders();
    assert.deepEqual(await nbAlarmKinds(), [], 'a RULE_EXIT close is no generic-resolution / unflattened / double-entry misfire');
    assert.equal(nbMod.getNoiseBandOrdersStatus().selfPaused, null); inv(ctx.fake);
  });
});

await scenario('NOISE_BAND (2026-12-13): REVERSAL long -> short: old row RULE_EXIT + immediate flat first (one working stop at every instant), the short row is inserted ONLY once the position is flat, then enters with its stop from its own fill', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms();
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await nbEventTable();
    const o = await nbOpenLong(ctx, now, S, { long: true, fill: 27520 }); await nbToday([o.id]);
    assert.equal(ctx.fake.getPosition(S.mnqBare), 1); inv(ctx.fake);
    const e = await nbEv({ exit: true, dir: -1, px: 27500 });
    await nbMod.considerEntries(nbDeps({ cfg: nbOn }));
    assert.equal((await nbRow(o.id)).resolution_method, 'RULE_EXIT'); assert.equal((await nbEvRow(e)).link_status, 'AWAIT_FLAT'); assert.equal((await nbEvRow(e)).exit_setup_id, o.id);
    assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups WHERE setup_type = 'NOISE_BAND_SHORT'`)).rows[0].n, 0, 'no short row while the long position is open');
    assert.equal(ctx.fake.getPosition(S.mnqBare), 1); inv(ctx.fake);
    await nbMod.considerEntries(nbDeps({ cfg: nbOn }));   // a second poll before the flatten: still nothing
    assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups WHERE setup_type = 'NOISE_BAND_SHORT'`)).rows[0].n, 0);
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0); assert.equal(ctx.fake.workingStops(undefined, S.mnqBare).length, 0); inv(ctx.fake);
    await nbMod.considerEntries(nbDeps({ cfg: nbOn }));   // the REAL busy helper: flat, nothing open
    const ev = await nbEvRow(e); assert.equal(ev.link_status, 'LINKED'); const nr = (await query(`SELECT id, setup_type, stop_level::float, t1_level::float FROM active_setups WHERE id = $1`, [ev.setup_id])).rows[0];
    assert.deepEqual([nr.setup_type, nr.stop_level, nr.t1_level], ['NOISE_BAND_SHORT', 27656, 26500]);
    await nbBack(nr.id); ctx.fake.lastPrices.set(S.mnqBare, 27490.25);
    await goldSweepEntries(ctx, now, true); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.mnqBare), -1, 'short entered'); const st = ctx.fake.workingStops(undefined, S.mnqBare);
    assert.equal(st.length, 1); assert.equal(st[0].side, 'BUY'); assert.equal(st[0].price1, 27490.25 + 156, 'stop from the short row own fill'); inv(ctx.fake);
  });
});

await scenario('NOISE_BAND (2026-12-13): an exit still IN FLIGHT at the next check: the seat reads FLAT, the entry leg waits as AWAIT_FLAT and is a SKIPPED_NOT_FLAT twin past the age limit; no entry is ever inserted while a position is open (one working stop throughout)', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms();
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await nbEventTable();
    const o = await nbOpenLong(ctx, now, S, { long: true, fill: 27500 }); await nbToday([o.id]);
    await nbMod.markRuleExits({ sweepFn: () => {} });   // exit marked, the flatten has NOT gone out yet
    assert.equal((await nbMod.readSeatState()).state, 'flattening');
    const states = []; const d = await nbToday0();
    await nbMod.processCheck({ date: d }, 660, { q: query, readerFn: async (r, at, st) => { states.push(st); return { status: 'OK', transition: 'enter', target_position: 1, seat_state: st, seat_target: 1, seat_transition: 'enter', adr20: 624, price: 27510 }; }, alarmFn: async () => {}, sweepFn: () => {}, cfg: nbOn });
    assert.deepEqual(states, ['flat'], 'an exiting seat is read as flat');
    const ev = (await query(`SELECT id, act_dir FROM noise_band_events WHERE check_min = 660`)).rows[0]; assert.equal(ev.act_dir, 1);
    await query(`UPDATE noise_band_events SET fired_at = NOW()::timestamp - interval '5 seconds' WHERE id = $1`, [ev.id]);
    await nbMod.considerEntries(nbDeps({ cfg: nbOn })); assert.equal((await nbEvRow(ev.id)).link_status, 'AWAIT_FLAT');
    assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups WHERE setup_type = 'NOISE_BAND_LONG' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows[0].n, 0); inv(ctx.fake);
    await query(`UPDATE noise_band_events SET fired_at = NOW()::timestamp - interval '120 seconds' WHERE id = $1`, [ev.id]);   // still not flat after the age limit
    await nbMod.considerEntries(nbDeps({ cfg: nbOn }));
    const l = await nbEvRow(ev.id); assert.equal(l.link_status, 'SKIPPED_NOT_FLAT'); assert.ok(l.setup_id);
    assert.deepEqual((await query(`SELECT status, origin_status, suppression_reason FROM active_setups WHERE id = $1`, [l.setup_id])).rows[0], { status: 'ACTIVE', origin_status: 'SHADOW', suppression_reason: 'GUARD_SKIPPED_NOT_FLAT' });
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300); assert.equal(ctx.fake.getPosition(S.mnqBare), 0); inv(ctx.fake);
  });
});

await scenario('NOISE_BAND (2026-12-13): stop-out then RE-ENTRY at a later check (either side), the stop-out count from stored rows, the 2nd stop-out writes the SKIPPED_DAILY_CAP twin, and the count survives a fresh module instance', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms();
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await nbEventTable(); const dist = nbMod.stopDistanceOf(624);
    const stopOut = async (id, long, fill) => {   // fill the broker stop; the closing path writes the row
      const stops = ctx.fake.workingStops(long ? 'SELL' : 'BUY', S.mnqBare); assert.equal(stops.length, 1);
      ctx.fake.fillWorking(stops[0].clientOrderId, long ? fill - dist : fill + dist, true); await ctx.settle(300);
      assert.equal(ctx.fake.getPosition(S.mnqBare), 0); const r = await nbRow(id); assert.equal(r.status, 'RESOLVED', 'the stop fill closes the row'); assert.equal(r.resolution, 'STOP_HIT'); assert.equal(r.actual_pnl, nbPnl(fill, long ? fill - dist : fill + dist, long)); inv(ctx.fake);
    };
    const o1 = await nbOpenLong(ctx, now, S, { long: true, fill: 27500 }); await nbToday([o1.id]); await stopOut(o1.id, true, 27500);
    assert.equal(await nbMod.countStopOutsToday(), 1);
    // re-entry at a later check, SAME side (long again): the first row is RESOLVED, so the unique-slot index allows it
    const e1 = await nbEv({ dir: 1, check: 630 }); await nbMod.considerEntries(nbDeps({ cfg: nbOn })); const l1 = await nbEvRow(e1); assert.equal(l1.link_status, 'LINKED');
    await nbBack(l1.setup_id, '2026-11-25 10:30:00'); ctx.fake.lastPrices.set(S.mnqBare, 27400); await goldSweepEntries(ctx, now, true); await ctx.settle(); assert.equal(ctx.fake.getPosition(S.mnqBare), 1); inv(ctx.fake);
    await nbToday([l1.setup_id]); await stopOut(l1.setup_id, true, 27400);
    assert.equal(await nbMod.countStopOutsToday(), 2);
    // the 2nd stop-out benches the rest of the session; the count is the same in a FRESH module instance (a restart)
    const F = await nbFresh('cap'); assert.equal(await F.countStopOutsToday(), 2);
    const e2 = await nbEv({ dir: -1, check: 660 }); await F.considerEntries(nbDeps({ cfg: { ...F.NOISE_BAND_ORDERS, enabled: true } }));
    const l2 = await nbEvRow(e2); assert.equal(l2.link_status, 'SKIPPED_DAILY_CAP'); assert.deepEqual((await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id = $1`, [l2.setup_id])).rows[0], { origin_status: 'SHADOW', suppression_reason: 'GUARD_SKIPPED_DAILY_CAP' });
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0); inv(ctx.fake);
  });
  // re-entry on the OTHER side after one stop-out
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx); await nbEventTable();
    const o = await nbOpenLong(ctx, now, S, { long: false, fill: 27500 }); await nbToday([o.id]);
    const st = ctx.fake.workingStops('BUY', S.mnqBare); ctx.fake.fillWorking(st[0].clientOrderId, 27500 + o.dist, true); await ctx.settle(300);
    const e = await nbEv({ dir: 1, check: 690 }); await nbMod.considerEntries(nbDeps({ cfg: nbOn }));
    const l = await nbEvRow(e); assert.equal(l.link_status, 'LINKED'); assert.equal((await query(`SELECT setup_type FROM active_setups WHERE id = $1`, [l.setup_id])).rows[0].setup_type, 'NOISE_BAND_LONG'); inv(ctx.fake);
  });
});

await scenario('NOISE_BAND (2026-12-13): fail closed: a bad adr20 never trades (state on the event, no row); a FAILED reader check while the seat holds a position touches nothing (row ACTIVE, stop resting) and raises a non-pausing alarm (Q3)', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms();
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await nbEventTable(); await query(`DELETE FROM amt_tell_alarms`); const d = await nbToday0();
    for (const bad of [null, 0, -3]) {
      await query(`DELETE FROM noise_band_events; DELETE FROM active_setups`);
      await nbMod.processCheck({ date: d }, 600, { q: query, readerFn: async () => ({ status: 'OK', transition: 'enter', target_position: 1, seat_state: 'flat', seat_target: 1, seat_transition: 'enter', adr20: bad, price: 27500 }), alarmFn: async () => {}, sweepFn: () => {}, cfg: nbOn });
      const ev = (await query(`SELECT id, stop_dist FROM noise_band_events`)).rows[0]; assert.equal(ev.stop_dist, null);
      await query(`UPDATE noise_band_events SET fired_at = NOW()::timestamp - interval '5 seconds' WHERE id = $1`, [ev.id]);
      await nbMod.considerEntries(nbDeps({ cfg: nbOn })); assert.equal((await nbEvRow(ev.id)).link_status, 'BAD_ADR20', `adr20 ${bad}`);
      assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n, 0, 'no row, no twin');
    }
    await query(`DELETE FROM noise_band_events; DELETE FROM active_setups`);
    const o = await nbOpenLong(ctx, now, S, { long: true, fill: 27500 }); await nbToday([o.id]);
    for (const status of ['STALE', 'NO_SCID', 'BANDS_STALE']) {
      await query(`DELETE FROM noise_band_events`);
      await nbMod.processCheck({ date: d }, 690, { q: query, readerFn: async () => ({ status, why: 'harness', seat_state: 'long', seat_transition: 'exit', seat_target: 0, transition: 'exit' }), alarmFn: undefined, sweepFn: () => {}, cfg: nbOn });
      assert.equal((await query(`SELECT state, link_status, act_exit FROM noise_band_events`)).rows[0].link_status, status);
      await nbMod.considerEntries(nbDeps({ cfg: nbOn }));
      assert.equal((await nbRow(o.id)).status, 'ACTIVE', `${status}: the held row is untouched`); assert.equal(ctx.fake.getPosition(S.mnqBare), 1); assert.equal(ctx.fake.workingStops('SELL', S.mnqBare).length, 1); inv(ctx.fake);
    }
    assert.deepEqual(await nbAlarmKinds(), ['NB_BANDS_STALE', 'NB_NO_SCID', 'NB_STALE']); assert.equal(nbMod.getNoiseBandOrdersStatus().selfPaused, null, 'reader alarms never pause');
  });
});

await scenario('NOISE_BAND (2026-12-13): Q4: an ACTIVE row whose market entry never filled (entry rejected) is closed at the NEXT check through the resolver unfilled shape (EXPIRED / NOT_FILLED / PRIMARY_UNFILLED, no pnl) and stops holding the seat busy; a FILLED row is never touched', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms(), core = await imp('server/services/strategyOrderCore.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await nbEventTable(); const d = await nbToday0();
    ctx.fake.rejectNext.push((p) => (p.orderType === 'MARKET' ? 'REJECT' : undefined));
    const o = await nbOpenLong(ctx, now, S, { long: true, fill: 27500 });
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'the entry never filled'); assert.equal((await nbRow(o.id)).status, 'ACTIVE'); await nbToday([o.id]);
    assert.equal(await core.isBusyAcrossFamilies('SHORT', { root: 'NQ' }), true, 'the unfilled ACTIVE row holds the MNQ busy list (NB is on it)');
    await nbMod.processCheck({ date: d }, 930, { q: query, readerFn: async () => ({ status: 'OK', transition: null, target_position: 0, seat_state: 'flat', adr20: 600 }), alarmFn: async () => {}, sweepFn: () => {}, cfg: nbOn });
    const r = (await query(`SELECT status, resolution, resolution_method, actual_outcome, actual_pnl FROM active_setups WHERE id = $1`, [o.id])).rows[0];
    assert.deepEqual(r, { status: 'EXPIRED', resolution: 'NOT_FILLED', resolution_method: 'PRIMARY_UNFILLED', actual_outcome: 'NOT_FILLED', actual_pnl: null });
    assert.equal(await core.isBusyAcrossFamilies('SHORT', { root: 'NQ' }), false, 'no longer busy'); await sweepMod.sweepExits(ctx.fake); await ctx.settle(100); assert.equal(ctx.fake.getPosition(S.mnqBare), 0); inv(ctx.fake);
    // a filled row of an earlier check is NOT closed as unfilled
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
    const f = await nbOpenLong(ctx, now, S, { long: true, fill: 27500 }); await nbToday([f.id]);
    assert.deepEqual(await nbMod.closeUnfilledEntries(930, { sweepFn: () => {} }), []); assert.equal((await nbRow(f.id)).status, 'ACTIVE'); inv(ctx.fake);
  });
});

await scenario('NOISE_BAND (2026-12-13): overlap policy + no same-side stacking via isBusyAcrossFamilies: NB/STRONG_OPEN/VOL_CONTROL_CLOSE/EXPIRY_ are all on MNQ/MES busy lists; allowSameDirection:false blocks same-side stacking with GUARD_SKIPPED_BUSY; opt-in allowSameDirectionStack:true stacks; MES and MGC never block MNQ; GUARD twins never count', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const core = await imp('server/services/strategyOrderCore.js');
  await nbEventTable(); await query(`DELETE FROM active_setups`);
  const nb = await nbSeed({ setupType: 'NOISE_BAND_LONG', ...nbLevels(27500, 156, true) });
  assert.equal(await core.isBusyAcrossFamilies('SHORT', { root: 'NQ' }), true, 'another seat wanting the opposite side sees the NB row');
  assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'NQ' }), false, 'legacy default allowSameDirection:true still permits same-side');
  assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'NQ', allowSameDirection: false }), true, 'allowSameDirection:false blocks same-side stacking on MNQ');
  assert.equal(await core.isBusyAcrossFamilies('SHORT', { root: 'ES' }), false, 'MES never blocked by an MNQ row');
  assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'ES', allowSameDirection: false }), false, 'MES never blocked by an MNQ row even with allowSameDirection:false');

  // Verify STRONG_OPEN, VOL_CONTROL_CLOSE, EXPIRY_FRIDAY on MNQ vs MES/MGC isolation
  for (const mnqType of ['STRONG_OPEN_LONG', 'VOL_CONTROL_CLOSE_LONG', 'EXPIRY_FRIDAY_SHORT']) {
    await query(`DELETE FROM active_setups`);
    await seedSwitchSetup({ setupType: mnqType, originStatus: 'ACTIVE', status: 'ACTIVE' });
    assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'NQ', allowSameDirection: false }), true, `${mnqType} visible on MNQ busy list`);
    assert.equal(await core.isBusyAcrossFamilies('SHORT', { root: 'NQ', allowSameDirection: false }), true, `${mnqType} blocks either direction on MNQ when allowSameDirection:false`);
    assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'ES', allowSameDirection: false }), false, `${mnqType} never blocks MES`);
    assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'MGC', allowSameDirection: false }), false, `${mnqType} never blocks MGC`);
  }
  for (const mesType of ['EXPIRY_FRIDAY_MES_SHORT', 'VOL_CONTROL_CLOSE_MES_LONG']) {
    await query(`DELETE FROM active_setups`);
    await seedSwitchSetup({ setupType: mesType, originStatus: 'ACTIVE', status: 'ACTIVE' });
    assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'ES', allowSameDirection: false }), true, `${mesType} visible on MES busy list`);
    assert.equal(await core.isBusyAcrossFamilies('SHORT', { root: 'NQ', allowSameDirection: false }), false, `${mesType} never blocks MNQ`);
    assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'MGC', allowSameDirection: false }), false, `${mesType} never blocks MGC`);
  }

  await query(`DELETE FROM active_setups`);
  await seedSwitchSetup({ setupType: 'NOISE_BAND_LONG', originStatus: 'SHADOW', status: 'ACTIVE', suppressionReason: 'GUARD_SKIPPED_BUSY' });
  assert.equal(await core.isBusyAcrossFamilies('SHORT', { root: 'NQ', allowSameDirection: false }), false, 'a GUARD twin is not a position');

  // Open OOB_ORB_LONG on MNQ blocks BOTH short AND long NOISE_BAND arrivals with GUARD_SKIPPED_BUSY twins under default allowSameDirectionStack:false
  await query(`DELETE FROM active_setups`);
  await seedSwitchSetup({ setupType: 'OOB_ORB_LONG', originStatus: 'ACTIVE', status: 'ACTIVE' });
  const eS = await nbEv({ dir: -1, check: 600 }), eL = await nbEv({ dir: 1, check: 630 });
  await nbMod.considerEntries(nbDeps({ cfg: nbOn, busyFn: core.isBusyAcrossFamilies }));
  const ls = await nbEvRow(eS), ll = await nbEvRow(eL);
  assert.equal(ls.link_status, 'SKIPPED_BUSY'); assert.deepEqual((await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id = $1`, [ls.setup_id])).rows[0], { origin_status: 'SHADOW', suppression_reason: 'GUARD_SKIPPED_BUSY' });
  assert.equal(ll.link_status, 'SKIPPED_BUSY', 'same-side NB yields under allowSameDirectionStack:false'); assert.deepEqual((await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id = $1`, [ll.setup_id])).rows[0], { origin_status: 'SHADOW', suppression_reason: 'GUARD_SKIPPED_BUSY' });

  // Explicit opt-in override allowSameDirectionStack:true restores same-side stacking
  const eLStack = await nbEv({ dir: 1, check: 660 });
  await nbMod.considerEntries(nbDeps({ cfg: { ...nbOn, allowSameDirectionStack: true }, busyFn: core.isBusyAcrossFamilies }));
  assert.equal((await nbEvRow(eLStack)).link_status, 'LINKED', 'explicit allowSameDirectionStack:true permits same-side stack');

  // Open MES or MGC rows never block NOISE_BAND on MNQ
  await query(`DELETE FROM active_setups`);
  await seedSwitchSetup({ setupType: 'OOB_ORB_MES_LONG', originStatus: 'ACTIVE', status: 'ACTIVE' });
  await seedSwitchSetup({ setupType: 'GOLD_MONTH_LONG', originStatus: 'ACTIVE', status: 'ACTIVE' });
  const eFree = await nbEv({ dir: 1, check: 690 });
  await nbMod.considerEntries(nbDeps({ cfg: nbOn, busyFn: core.isBusyAcrossFamilies }));
  assert.equal((await nbEvRow(eFree)).link_status, 'LINKED', 'open MES + MGC rows do not block MNQ NOISE_BAND'); assert.ok(nb);
  inv(ctx.fake);
});

await scenario('NOISE_BAND (2026-12-13): shipped OFF = the dress rehearsal: each check writes its event and every would-be entry a SKIPPED_DISABLED twin that follows the PUBLISHED rule (reader called with no --state); no order, no live row; a dead NQ feed also refuses a live NB entry', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms();
  await nbEventTable(); await query(`DELETE FROM active_setups`); const d = await nbToday0(), states = [];
  assert.equal(nbMod.NOISE_BAND_ORDERS.scanWhenDisabled, true);
  const OFF = { ...nbMod.NOISE_BAND_ORDERS, enabled: false };   // 2026-12-14: the live config is ON (user); this scenario keeps testing the OFF rehearsal explicitly
  const reading = (tr, tgt) => async (r, at, st) => { states.push(st); return { status: 'OK', transition: tr, target_position: tgt, prior_position: 0, seat_state: null, adr20: 624, price: 27500 }; };
  await nbMod.processCheck({ date: d }, 600, { q: query, readerFn: reading('enter', 1), alarmFn: async () => {}, sweepFn: () => {}, cfg: OFF });
  await nbMod.processCheck({ date: d }, 630, { q: query, readerFn: reading(null, 1), alarmFn: async () => {}, sweepFn: () => {}, cfg: OFF });
  await nbMod.processCheck({ date: d }, 660, { q: query, readerFn: reading('exit', 0), alarmFn: async () => {}, sweepFn: () => {}, cfg: OFF });
  assert.deepEqual(states, [null, null, null], 'the published rule is read while OFF');
  await query(`UPDATE noise_band_events SET fired_at = NOW()::timestamp - interval '5 seconds'`);
  await nbMod.considerEntries({ simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, sweepFn: () => {}, timelineFn: async () => {}, cfg: OFF });   // the OFF config (rehearsal) and the real offFn
  const evs = (await query(`SELECT check_min, link_status, setup_id FROM noise_band_events ORDER BY check_min`)).rows;
  assert.deepEqual(evs.map((e) => e.link_status), ['SKIPPED_DISABLED', 'HOLD', 'EXIT_NO_ROW']); assert.ok(evs[0].setup_id && !evs[1].setup_id);
  assert.deepEqual((await query(`SELECT status, origin_status, suppression_reason FROM active_setups`)).rows, [{ status: 'ACTIVE', origin_status: 'SHADOW', suppression_reason: 'GUARD_SKIPPED_DISABLED' }]);
  assert.equal(ctx.fake.sent.length, 0, 'no order'); assert.equal((await query(`SELECT count(*)::int AS n FROM order_placements`)).rows[0].n, 0);
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
    ctx.fake.lastPrices.set(S.mnqBare, 27500); await nbSeed({ setupType: 'NOISE_BAND_LONG', ...nbLevels(27500, 156, true) });
    await goldSweepEntries(ctx, now, false); await ctx.settle(); assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'no NB entry on a stale NQ feed'); assert.equal(ctx.fake.sent.length, 0); inv(ctx.fake);
  });
});

await scenario('NOISE_BAND (2026-12-13): reader failures raise the non-pausing NB_READER alarm and write a READER_ERROR event; the reader starts once per (date, check); SIERRA_USE_OCO_BRACKET self-pauses and a paused service writes twins only; reconcile raises the PAUSING alarms for double entry, a mark-to-market close and an unflattened position', async (ctx) => {
  await nbEventTable(); await query(`DELETE FROM amt_tell_alarms; DELETE FROM active_setups`);
  const F = await nbFresh('rd'), calls = [];
  const opts = { q: query, readerFn: async (root, at, st) => { calls.push([at, st]); return { status: 'OK', transition: null, target_position: 0, adr20: 600, seat_state: st }; }, simFn: () => true, shortFn: () => false, awaitReader: true, alarmFn: async () => {}, sweepFn: () => {} };
  const tue = new Date('2026-12-15T15:00:05Z');   // Tue 10:00:05 ET
  assert.equal(await F.maybeStartReader(tue, opts), 600); assert.equal(await F.maybeStartReader(tue, opts), null, 'once per (date, check)'); assert.equal(await F.maybeStartReader(new Date('2026-12-15T14:59:00Z'), opts), null);
  assert.equal(await F.maybeStartReader(new Date('2026-12-15T15:30:06Z'), opts), 630, 'the next check starts again'); assert.equal(await F.maybeStartReader(new Date('2026-12-19T15:00:05Z'), opts), null, 'Saturday');
  assert.equal(await F.maybeStartReader(new Date('2026-12-16T15:00:05Z'), { ...opts, simFn: () => false }), null); assert.equal(await F.maybeStartReader(new Date('2026-12-16T15:00:05Z'), { ...opts, shortFn: () => true }), null);
  assert.deepEqual(calls.map((c) => c[0]), ['10:00', '10:30']); assert.equal((await query(`SELECT count(*)::int AS n FROM noise_band_events WHERE trade_date = '2026-12-15'`)).rows[0].n, 2);
  await F.maybeStartReader(new Date('2026-12-17T15:00:05Z'), { ...opts, readerFn: async () => { throw new Error('harness reader boom'); }, alarmFn: undefined });
  const bad = (await query(`SELECT state, link_status FROM noise_band_events WHERE trade_date = '2026-12-17'`)).rows[0]; assert.deepEqual(bad, { state: 'READER_ERROR', link_status: 'READER_ERROR' });
  assert.deepEqual(await nbAlarmKinds(), ['NB_READER']); assert.equal(F.getNoiseBandOrdersStatus().selfPaused, null);
  // OCO guard: self-pause, then twins only even with the seat on
  const G = await nbFresh('oco'); assert.equal(await G.guardOcoBracket({ SIERRA_USE_OCO_BRACKET: 'false' }), false); assert.equal(await G.guardOcoBracket({ SIERRA_USE_OCO_BRACKET: 'true' }), true);
  assert.match(String(G.getNoiseBandOrdersStatus().selfPaused), /NB_OCO_BRACKET/);
  await query(`DELETE FROM noise_band_events; DELETE FROM active_setups`); const e = await nbEv({ dir: 1, check: 600 });
  await G.considerEntries({ cfg: { ...G.NOISE_BAND_ORDERS, enabled: true }, simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, sweepFn: () => {}, timelineFn: async () => {} });
  assert.equal((await nbEvRow(e)).link_status, 'SKIPPED_DISABLED');
  // reconcile (a fresh instance so the pause above is not inherited)
  await query(`DELETE FROM amt_tell_alarms; DELETE FROM active_setups`); const R = await nbFresh('rec'), kinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind LIKE 'NB\\_%'`)).rows.map((r) => r.kind).sort();
  const run = async () => { for (let i = 0; i < 16; i++) await R.reconcileNoiseBandOrders(); };
  const a = await nbSeed({ setupType: 'NOISE_BAND_LONG', ...nbLevels(27500, 156, true) }); await nbToday([a]); await run(); assert.deepEqual(await kinds(), [], 'one ACTIVE row is fine');
  const b = await nbSeed({ setupType: 'NOISE_BAND_SHORT', firedAt: '2026-11-25 10:30:00', ...nbLevels(27500, 156, false) }); await nbToday([b]); await run(); assert.ok((await kinds()).includes('NB_DOUBLE_ENTRY'), 'more than one ACTIVE row pauses');
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'MARK_TO_MARKET', resolved_at = NOW()::timestamp WHERE id = $1`, [a]); await run(); assert.ok((await kinds()).includes('NB_GENERIC_RESOLUTION'));
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'RULE_EXIT', resolved_at = NOW()::timestamp - interval '5 minutes' WHERE id = $1`, [b]);
  await query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, status, side, order_type, quantity, position_open, filled_quantity, symbol, exchange) VALUES ($1, 'ENTRY', $2, 'FILLED', 'SELL', 'MARKET', 1, TRUE, 1, 'MNQH7', 'CME')`, [b, `HN${b}`]);
  await run(); assert.ok((await kinds()).includes('NB_UNFLATTENED'));
  inv(ctx.fake);
});

// ---- roll-week process (2026-12-14, docs/ROLL_WEEK_PROCESS.md; the user's go 'Do it') ------------------------------------------------------------------------
const ROLL_SWEEP = (extra = {}) => ({ evaluateDailyLossLimitFn: async () => ({ blocked: false }), eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }), entryFeedGateFn: async () => ({ ok: true }), checkEntryGatesFn: async () => ({ blocked: false }), ...extra });
await scenario('ROLL 1: a fresh bar feed on a different contract blocks a new MNQ entry (GUARD_CONTRACT_MISMATCH skip, no order); the same row enters on the next sweep once the feed matches, with exactly one stop', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT'; ctx.fake.lastPrice = 30000;
  await withSwitchHarness({ decisions: [], thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => withRosterOn(async () => {
    const id = await seedSwitchSetup({ setupType: 'BREAK_RUN_ON_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', stopLevel: 30030, entryLevel: 30000, t1Level: 29970 });
    const asked = [];
    await sweepMod.sweepEntries(ctx.fake, ROLL_SWEEP({ now, entryContractGateFn: async (sym) => { asked.push(sym); return { blocked: true, reason: `GUARD_CONTRACT_MISMATCH: NQ bars NQZ26 vs order ${sym}` }; } }));
    await ctx.settle();
    assert.equal((await rows(id, 'ENTRY')).length, 0, 'no entry while the feed is on another contract');
    assert.ok((await gates('SIERRA_ENTRY_SKIP')).some((g) => g.gate_reason.includes(`setup_id=${id} GUARD_CONTRACT_MISMATCH`)), 'the skip is recorded with its reason');
    assert.equal(asked.length, 1, 'the gate was asked once'); assert.ok(/^MNQ/.test(asked[0]), `asked about the MNQ order symbol (${asked[0]})`);
    assert.deepEqual((await query(`SELECT status, origin_status FROM active_setups WHERE id=$1`, [id])).rows[0], { status: 'ACTIVE', origin_status: 'ACTIVE' }, 'the row is left ACTIVE (retried), not converted');
    inv(ctx.fake);
    await sweepMod.sweepEntries(ctx.fake, ROLL_SWEEP({ now, entryContractGateFn: async () => ({ blocked: false, reason: null }) }));
    await ctx.settle();
    const ent = await rows(id, 'ENTRY'); assert.equal(ent.length, 1, 'enters once the feed matches'); assert.equal(ent[0].side, 'SELL');
    await ctx.settle();
    assert.equal((await rows(id, 'STOP')).length, 1, 'exactly one stop after the fill');
    inv(ctx.fake);
  }));
});
await scenario('ROLL 2: on the switch evening (Sunday after roll Thursday) a Globex row fired 18:04 ET with trade_date = the calendar day orders the NEW contract (session date), and the contract gate is asked about that symbol; roll Thursday itself still orders the OLD one', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT'; ctx.fake.lastPrice = 30000;
  const cs = await imp('server/services/sierraChart/contractSymbol.js');
  const oldSym = cs.resolveMnqFrontMonthSymbolFromEnv('2026-12-13').orderSymbol, newSym = cs.resolveMnqFrontMonthSymbolFromEnv('2026-12-14').orderSymbol;
  assert.notEqual(oldSym, newSym, 'fixture: Sunday 12-13 and Monday 12-14 resolve to different contracts');
  assert.equal(cs.resolveMnqFrontMonthSymbolFromEnv('2026-12-10').orderSymbol, oldSym, 'roll Thursday stays on the old contract (volume crosses on the Monday)');
  await withSwitchHarness({ decisions: [], thresholds: DEFAULT_SWITCH_THR, now: new Date('2026-12-13T23:05:00Z') }, async ({ now }) => withRosterOn(async () => {
    const id = (await query(`
      INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, is_cluster_primary, entry_zone_low, entry_zone_high, stop_level, t1_level, price_at_detection)
      VALUES ('2026-12-13', 'BREAK_RUN_ON_SHORT', '2026-12-13 18:04:00'::timestamp, '2026-12-14 16:00:00'::timestamp, 'ACTIVE', 'ACTIVE', true, 30000, 30000, 30030, 29970, 30000) RETURNING id`)).rows[0].id;
    const asked = [];
    await sweepMod.sweepEntries(ctx.fake, ROLL_SWEEP({ now, entryContractGateFn: async (sym) => { asked.push(sym); return { blocked: false, reason: null }; } }));
    await ctx.settle();
    const ent = (await query(`SELECT symbol FROM order_placements WHERE setup_id=$1 AND purpose='ENTRY'`, [id])).rows;
    assert.equal(ent.length, 1, 'one entry'); assert.equal(ent[0].symbol, newSym, `entry goes to the new contract ${newSym}, not ${oldSym}`);
    assert.deepEqual(asked, [newSym], 'the gate judged the new contract');
    await ctx.settle();
    const stops = (await query(`SELECT symbol FROM order_placements WHERE setup_id=$1 AND purpose='STOP'`, [id])).rows;
    assert.equal(stops.length, 1, 'exactly one stop'); assert.equal(stops[0].symbol, newSym, 'the stop rides the entry contract');
    inv(ctx.fake);
  }));
});

// ---------------------------------------------------------------------------------------------------------------------------------
// GAP_REVERSAL_ (2026-12-14, gapReversalOrders.js, registers rows 519 / 521; 1 MNQ, ENABLED). The entry is a 09:30:00 MARKET order (inside the 09:30-09:35 dead zone by the user's exception), the stop is 0.75 x cash-hours
// ADR20 from the FILL, the exit is the 10:00:00 clock. Scenarios drive the order path with seeded rows and the service against a harness-schema copy of gap_reversal_events. Every one ends with the one-working-stop invariant (cv-115).
// ---------------------------------------------------------------------------------------------------------------------------------
const gapMod = await imp('server/services/gapReversalOrders.js');
const gapFresh = (tag) => import(`${path.join(REPO, 'server/services/gapReversalOrders.js')}?fresh=${tag}${Date.now()}`);
const gapNow = new Date('2026-11-25T14:30:05Z');   // 09:30:05 ET: the sweep runs just after the open
const gapSyms = async () => {
  const cs = await imp('server/services/sierraChart/contractSymbol.js');
  const mnq = cs.contractSymbolForSetupType('GAP_REVERSAL_LONG', '2026-11-25').orderSymbol;
  assert.equal(cs.contractSymbolForSetupType('GAP_REVERSAL_SHORT', '2026-11-25').orderSymbol, mnq); assert.match(mnq, /^MNQ/);
  return { mnq, mnqBare: mnq.replace(/\.CME$/, '') };
};
const gapSeed = async (o) => { const id = await seedSwitchSetup({ originStatus: 'ACTIVE', status: 'ACTIVE', firedAt: '2026-11-25 09:30:00', ...o }); await query(`UPDATE active_setups SET expires_at = '2026-11-25 10:00:00' WHERE id = $1`, [id]); return id; };
const gapOpen = async (ctx, S, { long = true, px = 27500, dist = 488.25, fill = px + 6 } = {}) => {   // seed + sweep at 09:30:05: a filled position with its resting stop
  ctx.fake.lastPrices.set(S.mnqBare, fill);
  const id = await gapSeed({ setupType: long ? 'GAP_REVERSAL_LONG' : 'GAP_REVERSAL_SHORT', ...nbLevels(px, dist, long) });
  await goldSweepEntries(ctx, gapNow, true); await ctx.settle();
  return { id, dist, fill, long };
};
const gapEventTable = async () => {
  await query(`CREATE TABLE IF NOT EXISTS gap_reversal_events (LIKE public.gap_reversal_events)`);   // a harness-schema copy of the shape; nothing in public is touched
  await query(`CREATE SEQUENCE IF NOT EXISTS gap_reversal_events_harness_seq`);
  await query(`ALTER TABLE gap_reversal_events ALTER COLUMN id SET DEFAULT nextval('gap_reversal_events_harness_seq')`);
  await query(`ALTER TABLE gap_reversal_events ALTER COLUMN detected_at SET DEFAULT NOW()::timestamp`);
  await query(`TRUNCATE gap_reversal_events`);
};
// an event as the reader writes it; ageSec = seconds since fired_at (09:30:00): negative = not yet due
const gapEv = async (o = {}) => query(`INSERT INTO gap_reversal_events (root, trade_date, contract, prior_contract, prior_close, live_price, price_age_s, gap, ratio, cut, cut_source, n_hist_sessions, adr20_cash, adr20_full, rule_fired, side, reason, stop_points, fired_at, expires_at, why, link_status)
    VALUES ('NQ', CURRENT_DATE, 'NQZ26', 'NQZ26', 27300, $1, 4, 0.0073, 1.9, 1.1429, 'frozen', 40, 651.16, 889.6, 'T3', $2, $3, $4, (NOW()::timestamp - make_interval(secs => $5)), CURRENT_DATE + time '10:00', 'harness', NULL) RETURNING id`,
  [o.px ?? 27500, o.side ?? 'SHORT', o.reason ?? null, o.dist === undefined ? 488.25 : o.dist, o.age ?? 3]).then((r) => r.rows[0].id);
const gapEvRow = (id) => query(`SELECT link_status, setup_id FROM gap_reversal_events WHERE id = $1`, [id]).then((r) => r.rows[0]);
const gapDeps = (o = {}) => ({ simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, offFn: () => false, sweepFn: () => {}, timelineFn: async () => {}, alarmFn: async () => {}, ...o });

await scenario('GAP 1 (2026-12-14, rows 519 / 521): the 09:30:05 entry goes out as a plain MARKET order (no collar, inside the 09:30-09:35 dead zone), the broker STOP is 0.75 x ADR20 FROM THE FILL for long and short fills off px_ref, on the 0.25 grid, no placeholder-target order, one stop', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await gapSyms();
  for (const [dist, long, fill] of [[488.25, true, 27506], [488.25, false, 27494], [666.5, true, 27500.25], [391.75, false, 27499.75]]) {
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: gapNow }, async () => {
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
      const o = await gapOpen(ctx, S, { long, dist, fill });
      assert.equal(ctx.fake.getPosition(S.mnqBare), long ? 1 : -1, `dist ${dist}: opened at 09:30:05`);
      assert.ok(ctx.fake.sent.some((p) => String(p.symbol).startsWith(S.mnqBare) && p.orderType === 'MARKET'), 'a plain MARKET entry on the MNQ symbol (collar-exempt)');
      const st = ctx.fake.workingStops(long ? 'SELL' : 'BUY', S.mnqBare);
      assert.equal(st.length, 1, `dist ${dist}: one broker STOP`); assert.equal(st[0].price1, long ? fill - dist : fill + dist, `stop = FILL -/+ ${dist}, not px_ref -/+ ${dist}`);
      assert.equal(Math.round(st[0].price1 / 0.25) * 0.25, st[0].price1, 'on the 0.25 grid');
      assert.equal(ctx.fake.workingOrders().filter((x) => x.orderType === 'LIMIT').length, 0, 'the placeholder target never became a broker order');
      assert.ok(o.id); inv(ctx.fake);
    });
  }
});

await scenario('GAP 2: 10:00:00 clock exit through the service watcher AND through the sweepExits expires_at clause alone; broker P&L at MNQ $2/pt; never walked on NQ bars', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await gapSyms(), resMod = await imp('server/services/resolveSetups.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: gapNow }, async () => {
    const o = await gapOpen(ctx, S, { long: false, px: 27500, fill: 27494 });
    assert.equal(ctx.fake.getPosition(S.mnqBare), -1); inv(ctx.fake);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [o.id]);   // 10:00:00 has just passed (inside the resolver's 3-minute grace)
    await withSyntheticBars([makeBar(etBarTs(-1), 20000)], () => resMod.resolveSetupsByPrice(null));
    assert.equal((await nbRow(o.id)).status, 'ACTIVE', 'never walked on NQ bars, whatever the DB bars say');
    ctx.fake.lastPrices.set(S.mnqBare, 27470);
    await gapMod.syncExits({ sweepFn: () => {} });
    assert.equal((await nbRow(o.id)).resolution_method, 'TIMEOUT_EXIT');
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'flattened'); assert.equal(ctx.fake.workingStops(undefined, S.mnqBare).length, 0, 'no stop left resting'); inv(ctx.fake);
    const done = await nbRow(o.id);
    assert.deepEqual([done.status, done.resolution, done.resolution_method, done.pnl_source, done.actual_pnl], ['RESOLVED', 'TIME_EXPIRED', 'TIMEOUT_EXIT', 'BROKER', nbPnl(27494, 27470, false)]);
  });
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: gapNow }, async () => {
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
    const o2 = await gapOpen(ctx, S, { long: true, fill: 27506 }); assert.equal(ctx.fake.getPosition(S.mnqBare), 1);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [o2.id]);
    ctx.fake.lastPrices.set(S.mnqBare, 27520);
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'sweepExits flattened it on its own expires_at clause (the GAP_REVERSAL_ entry of the sweepExits type list)'); assert.equal(ctx.fake.workingStops(undefined, S.mnqBare).length, 0); inv(ctx.fake);
  });
});

await scenario('GAP 3: the service ladder against the DB: an ACTIVE event becomes ONE ACTIVE row, linked; every skip (disabled / not-sim / late / disarmed / early close / busy) writes a GUARD SHADOW twin with no order; FLAT / STALE events and a not-yet-due event write nothing; a duplicate is SKIPPED_DUP', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await gapSyms(); await gapEventTable(); await query(`DELETE FROM active_setups`); nbResetBook(ctx);
  const D = (deps = {}) => gapDeps(deps);
  // 1. a good event -> one ACTIVE row, linked
  const e1 = await gapEv({ side: 'SHORT' }); await gapMod.considerEntries(D({ busyFn: async () => false }));
  const l1 = await gapEvRow(e1); assert.equal(l1.link_status, 'LINKED'); const r1 = (await query(`SELECT setup_type, status, origin_status, entry_zone_low::float AS e, stop_level::float AS s, t1_level::float AS t, suppression_reason FROM active_setups WHERE id = $1`, [l1.setup_id])).rows[0];
  assert.deepEqual([r1.setup_type, r1.status, r1.origin_status, r1.e, r1.s, r1.t, r1.suppression_reason], ['GAP_REVERSAL_SHORT', 'ACTIVE', 'ACTIVE', 27500, 27988.25, 26500, null]);
  // 2. a second event of the same type the same day: the unique index makes the INSERT vanish -> busy twin (BUSY_ROW_SQL) never an ACTIVE duplicate
  const e2 = await gapEv({ side: 'SHORT' }); await query(`UPDATE gap_reversal_events SET fired_at = fired_at + interval '1 second' WHERE id = $1`, [e2]); await gapMod.considerEntries(D({ busyFn: async () => false }));
  const l2 = await gapEvRow(e2); assert.equal(l2.link_status, 'SKIPPED_BUSY'); assert.equal((await query(`SELECT origin_status, suppression_reason FROM active_setups WHERE id = $1`, [l2.setup_id])).rows[0].suppression_reason, 'GUARD_SKIPPED_BUSY');
  assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups WHERE setup_type LIKE 'GAP\\_REVERSAL\\_%' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows[0].n, 1, 'still exactly one live row');
  // 3. every other skip -> a twin
  const cases = [['SKIPPED_DISABLED', { offFn: () => true }, {}], ['SKIPPED_NOT_SIM', { simFn: () => false }, {}], ['SKIPPED_LATE', {}, { age: 45 }], ['SKIPPED_DISARMED', { armedFn: () => false }, {}], ['SKIPPED_EARLY_CLOSE', { earlyCloseFn: () => true }, {}]];
  for (const [want, deps, evo] of cases) {
    await query(`DELETE FROM active_setups`);
    const e = await gapEv({ side: 'LONG', ...evo }); await gapMod.considerEntries(D(deps)); const l = await gapEvRow(e);
    assert.equal(l.link_status, want, want); const tw = (await query(`SELECT setup_type, status, origin_status, suppression_reason FROM active_setups WHERE id = $1`, [l.setup_id])).rows[0];
    assert.deepEqual([tw.setup_type, tw.origin_status, tw.suppression_reason], ['GAP_REVERSAL_LONG', 'SHADOW', `GUARD_${want}`], `${want}: a SHADOW twin, never no row`);
    assert.equal((await query(`SELECT count(*)::int AS n FROM order_placements`)).rows[0].n, 0, `${want}: no order`);
  }
  // 4. an open position of another MNQ seat blocks (busy broker/family list) -> twin
  await query(`DELETE FROM active_setups`); await seedSwitchSetup({ setupType: 'OOB_ORB_LONG', originStatus: 'ACTIVE', status: 'ACTIVE' });
  const e4 = await gapEv({ side: 'SHORT' }); await gapMod.considerEntries(D({ busyFn: (await imp('server/services/strategyOrderCore.js')).isBusyAcrossFamilies })); assert.equal((await gapEvRow(e4)).link_status, 'SKIPPED_BUSY');
  // 5. FLAT / STALE: marked, no row; a not-yet-due LONG / SHORT (age -20 s) is left alone
  await query(`DELETE FROM active_setups`); const before = (await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n;
  const ef = await gapEv({ side: 'FLAT', reason: 'NO_TRIGGER', dist: null }), es = await gapEv({ side: 'STALE', reason: 'PRICE_STALE', dist: null }), ed = await gapEv({ side: 'SHORT', age: -20 });
  const alarmed = []; await gapMod.considerEntries(D({ alarmFn: async (k) => { alarmed.push(k); } }));
  assert.equal((await gapEvRow(ef)).link_status, 'FLAT'); assert.equal((await gapEvRow(es)).link_status, 'STALE'); assert.equal((await gapEvRow(ed)).link_status, null, 'not due until 09:30:00');
  assert.deepEqual(alarmed, ['GAP_STALE']); assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n, before, 'no row for FLAT / STALE / not-due');
  inv(ctx.fake);
});

await scenario('GAP 4: a service-written row enters on the NEXT sweep with the stop from its fill; a skipped twin never orders; the entry sweep and the exit watcher together leave one working stop and a flat book at 10:00', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await gapSyms();
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: gapNow }, async () => {
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx); await gapEventTable();
    await gapEv({ side: 'LONG', px: 27500 }); await gapMod.considerEntries(gapDeps());
    const row = (await query(`SELECT id FROM active_setups WHERE setup_type = 'GAP_REVERSAL_LONG' AND origin_status = 'ACTIVE'`)).rows[0];
    await query(`UPDATE active_setups SET trade_date = '2026-11-25', fired_at = '2026-11-25 09:30:00', expires_at = '2026-11-25 10:00:00' WHERE id = $1`, [row.id]);   // the pinned-clock sweep places a row of its own date
    ctx.fake.lastPrices.set(S.mnqBare, 27503); await goldSweepEntries(ctx, gapNow, true); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.mnqBare), 1); const st = ctx.fake.workingStops('SELL', S.mnqBare); assert.equal(st.length, 1); assert.equal(st[0].price1, 27503 - 488.25); inv(ctx.fake);
    await gapMod.syncExits({ sweepFn: () => {} }); await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0); assert.equal(ctx.fake.workingStops(undefined, S.mnqBare).length, 0); inv(ctx.fake);
  });
});

await scenario('GAP 5: reconcile alarms (a fresh module instance): one ACTIVE row is fine, two ACTIVE rows self-pause (GAP_DOUBLE_ENTRY), a MARK_TO_MARKET close is GAP_GENERIC_RESOLUTION, a resolved row still holding a position is GAP_UNFLATTENED; the paused service writes SKIPPED_DISABLED twins', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  await query(`DELETE FROM amt_tell_alarms; DELETE FROM active_setups`); const R = await gapFresh('rec');
  const kinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind LIKE 'GAP\\_%'`)).rows.map((r) => r.kind).sort();
  const run = async () => { for (let i = 0; i < 16; i++) await R.reconcileGapReversalOrders(); };
  const a = await gapSeed({ setupType: 'GAP_REVERSAL_LONG', ...nbLevels(27500, 488.25, true) }); await query(`UPDATE active_setups SET trade_date = CURRENT_DATE WHERE id = $1`, [a]); await run(); assert.deepEqual(await kinds(), [], 'one ACTIVE row is fine');
  const b = await gapSeed({ setupType: 'GAP_REVERSAL_SHORT', ...nbLevels(27500, 488.25, false) }); await query(`UPDATE active_setups SET trade_date = CURRENT_DATE WHERE id = $1`, [b]); await run(); assert.ok((await kinds()).includes('GAP_DOUBLE_ENTRY'), 'more than one ACTIVE row pauses');
  assert.match(String(R.getGapReversalOrdersStatus().selfPaused), /GAP_DOUBLE_ENTRY/);
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'MARK_TO_MARKET', resolved_at = NOW()::timestamp WHERE id = $1`, [a]); await run(); assert.ok((await kinds()).includes('GAP_GENERIC_RESOLUTION'));
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT', resolved_at = NOW()::timestamp - interval '5 minutes' WHERE id = $1`, [b]);
  await query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, status, side, order_type, quantity, position_open, filled_quantity, symbol, exchange) VALUES ($1, 'ENTRY', $2, 'FILLED', 'SELL', 'MARKET', 1, TRUE, 1, 'MNQH7', 'CME')`, [b, `HG${b}`]);
  await run(); assert.ok((await kinds()).includes('GAP_UNFLATTENED'));
  await gapEventTable(); const e = await gapEv({ side: 'SHORT' }); await R.considerEntries(gapDeps({ offFn: undefined }));   // the paused instance's own self-pause turns the entry into a disabled twin
  assert.equal((await gapEvRow(e)).link_status, 'SKIPPED_DISABLED');
  inv(ctx.fake);
});

await scenario('GAP 6 (review 2026-12-14): a gap row the sweep first reaches 45 s after its 09:30:00 signal is NOT entered late (GAP_REVERSAL_ENTRY_MAX_AGE_SEC), one SIERRA_ENTRY_SKIP is recorded, and a second sweep neither orders nor records it again', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await gapSyms(); const late = new Date('2026-11-25T14:30:45Z');   // 09:30:45 ET
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: late }, async () => {
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
    ctx.fake.lastPrices.set(S.mnqBare, 27506);
    const id = await gapSeed({ setupType: 'GAP_REVERSAL_LONG', ...nbLevels(27500, 488.25, true) });
    await goldSweepEntries(ctx, late, true); await ctx.settle();
    await goldSweepEntries(ctx, late, true); await ctx.settle();
    assert.equal(ctx.fake.sent.filter((p) => String(p.symbol).startsWith(S.mnqBare)).length, 0, 'no order of any kind after the 30 s window');
    assert.equal(ctx.fake.getPosition(S.mnqBare), 0);
    const sk = (await gates('SIERRA_ENTRY_SKIP')).filter((g) => String(g.gate_reason).startsWith(`setup_id=${id} gap-seat entry older than`));
    assert.equal(sk.length, 1, 'one recorded skip, not one per sweep');
    inv(ctx.fake);
  });
});

// ---------------------------------------------------------------------------------------------------------------------------------
// GOLD_AUCTION_ (2026-12-14, goldAuctionOrders.js, register rows 514 / 536; 1 MGC, ENABLED). SHORT at 10:25:00 London MARKET, hard stop 0.10 x ADR20 FROM THE FILL, flat by the 10:29:55 London clock. In
// November London = New York + 5 h, so the seeded rows sit at 05:25:00 / 05:29:55 ET on 2026-11-25. The MGC symbol comes from the seat's OWN file scratch/gold_crude/live_auction/<date>.json (never the month seat's).
// ---------------------------------------------------------------------------------------------------------------------------------
import fsAuc from 'node:fs';
const aucMod = await imp('server/services/goldAuctionOrders.js');
const aucFresh = (tag) => import(`${path.join(REPO, 'server/services/goldAuctionOrders.js')}?fresh=${tag}${Date.now()}`);
const aucCsMod = await imp('server/services/sierraChart/contractSymbol.js');
const aucDir = aucCsMod.GOLD_AUCTION_LIVE_DIR;
const aucMadeFiles = [];
for (const d of ['2026-11-25']) {   // a scratch file the harness itself owns; removed again at the end
  const f = path.join(aucDir, `${d}.json`);
  if (!fsAuc.existsSync(f)) { fsAuc.mkdirSync(aucDir, { recursive: true }); fsAuc.writeFileSync(f, JSON.stringify({ date: d, contract: 'GCZ26', adr20: 115, stop_pts: 11.5, harness: true })); aucMadeFiles.push(f); }
}
const aucNow = new Date('2026-11-25T10:25:05Z');   // 05:25:05 ET = 10:25:05 London (GMT)
const aucSyms = async () => {
  const gold = aucCsMod.contractSymbolForSetupType('GOLD_AUCTION_SHORT', '2026-11-25').orderSymbol;
  assert.match(gold, /^MGCZ\d{1,2}\.COMEX$/); return { gold, goldBare: gold.replace(/\.COMEX$/, '') };
};
const aucSeed = async (o) => { const id = await seedSwitchSetup({ originStatus: 'ACTIVE', status: 'ACTIVE', firedAt: '2026-11-25 05:25:00', setupType: 'GOLD_AUCTION_SHORT', ...o }); await query(`UPDATE active_setups SET expires_at = '2026-11-25 05:29:55' WHERE id = $1`, [id]); return id; };
const aucOpen = async (ctx, S, { px = 3900, dist = 11.5, fill = 3900.3 } = {}) => {
  ctx.fake.lastPrices.set(S.goldBare, fill);
  const id = await aucSeed({ ...nbLevels(px, dist, false) });
  await goldSweepEntries(ctx, aucNow, false); await ctx.settle();   // a DEAD NQ feed must not matter: gold never reads it
  return { id, dist, fill };
};
const aucEventTable = async () => {
  // explicit DDL, the same columns as scripts/migrate_gold_auction_events_20261214.mjs (the unit test cross-checks them), so the harness runs before and after the migration; search_path=harness, nothing in public is touched
  await query(`CREATE TABLE IF NOT EXISTS gold_auction_events (id integer PRIMARY KEY, root varchar(4) NOT NULL DEFAULT 'GC', trade_date date NOT NULL, contract varchar(16), state varchar(10) NOT NULL, side varchar(10), reason varchar(24),
    live_price double precision, price_age_s double precision, adr20 double precision, stop_mult double precision, stop_points double precision, store_through date, fired_at timestamp, expires_at timestamp, why text, rule_sha varchar(16),
    detected_at timestamp NOT NULL DEFAULT (NOW()::timestamp), setup_id integer, link_status varchar(24), linked_at timestamp, UNIQUE (root, trade_date))`);
  await query(`CREATE SEQUENCE IF NOT EXISTS gold_auction_events_harness_seq`);
  await query(`ALTER TABLE gold_auction_events ALTER COLUMN id SET DEFAULT nextval('gold_auction_events_harness_seq')`);
  await query(`ALTER TABLE gold_auction_events ALTER COLUMN detected_at SET DEFAULT NOW()::timestamp`);
  await query(`TRUNCATE gold_auction_events`);
};
let aucPin = null;   // the service's SQL NOW() is pinned to firedAt + age so an event 3 s or 45 s old is reproducible at any wall-clock time
const aucQ = (sql, p) => query(aucPin ? String(sql).replaceAll('NOW()::timestamp', `TIMESTAMP '${aucPin}'`) : sql, p);
const aucEv = async (o = {}) => {
  const today = (await query(`SELECT CURRENT_DATE::text AS d`)).rows[0].d; const want = aucMod.expectedTimes(today);
  const firedAt = o.firedAt ?? want.firedAt, expiresAt = o.expiresAt ?? want.expiresAt;
  aucPin = (await query(`SELECT (TIMESTAMP '${firedAt}' + make_interval(secs => $1))::text AS t`, [o.age ?? 3])).rows[0].t;
  return (await query(`INSERT INTO gold_auction_events (root, trade_date, contract, state, side, reason, live_price, price_age_s, adr20, stop_mult, stop_points, store_through, fired_at, expires_at, why)
    VALUES ('GC', $1::date, 'GCZ26', $2, $3, $4, $5, 4, 115, 0.1, $6, $1::date - 3, $7, $8, 'harness') RETURNING id`,
  [today, o.state ?? 'FIRE', o.side ?? 'SHORT', o.reason ?? null, o.px ?? 3900, o.dist === undefined ? 11.5 : o.dist, firedAt, expiresAt])).rows[0].id;
};
const aucEvRow = (id) => query(`SELECT link_status, setup_id FROM gold_auction_events WHERE id = $1`, [id]).then((r) => r.rows[0]);
const aucDeps = (o = {}) => ({ q: aucQ, simFn: () => true, accountFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, offFn: () => false, sweepFn: () => {}, timelineFn: async () => {}, alarmFn: async () => {}, busyFn: async () => false, ...o });
const aucStopOk = (got, want) => assert.ok(Math.abs(got - want) < 1e-6, `stop ${got} vs ${want}`);

await scenario('GOLD AUCTION 1 (2026-12-14, rows 514 / 536): the 10:25:05 London entry goes out as a plain SHORT MARKET order on the MGC symbol (own symbol file, no collar, dead NQ feed), the broker STOP is 0.10 x ADR20 ABOVE THE FILL on the 0.10 grid, no placeholder-target order, one stop', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await aucSyms();
  for (const [dist, fill] of [[11.5, 3900.3], [11.5, 3899.7], [8.9, 3900.1], [14.2, 3899.9]]) {
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: aucNow }, async () => {
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
      const o = await aucOpen(ctx, S, { dist, fill });
      assert.equal(ctx.fake.getPosition(S.goldBare), -1, `dist ${dist}: short opened at 10:25:05 London`);
      assert.ok(ctx.fake.sent.some((p) => String(p.symbol).startsWith(S.goldBare) && p.orderType === 'MARKET'), 'a plain MARKET entry on the MGC symbol');
      const st = ctx.fake.workingStops('BUY', S.goldBare);
      assert.equal(st.length, 1, `dist ${dist}: one broker STOP`); aucStopOk(st[0].price1, fill + dist);
      assert.equal(Math.round(st[0].price1 / 0.1) * 0.1 > 0, true); assert.ok(Math.abs(st[0].price1 * 10 - Math.round(st[0].price1 * 10)) < 1e-6, 'on the MGC 0.10 grid');
      assert.equal(ctx.fake.workingOrders().filter((x) => x.orderType === 'LIMIT').length, 0, 'the placeholder target never became a broker order');
      assert.ok(o.id); inv(ctx.fake);
    });
  }
});

await scenario('GOLD AUCTION 2: 10:29:55 London clock exit through the service watcher AND through the sweepExits expires_at clause alone; broker P&L at MGC dollars a point; never walked on NQ bars', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await aucSyms(), resMod = await imp('server/services/resolveSetups.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: aucNow }, async () => {
    const o = await aucOpen(ctx, S, { fill: 3900.3 });
    assert.equal(ctx.fake.getPosition(S.goldBare), -1); inv(ctx.fake);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [o.id]);
    await withSyntheticBars([makeBar(etBarTs(-1), 20000)], () => resMod.resolveSetupsByPrice(null));
    assert.equal((await nbRow(o.id)).status, 'ACTIVE', 'never walked on NQ bars');
    ctx.fake.lastPrices.set(S.goldBare, 3896.1);
    await aucMod.syncExits({ sweepFn: () => {} });
    assert.equal((await nbRow(o.id)).resolution_method, 'TIMEOUT_EXIT');
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.goldBare), 0, 'flattened'); assert.equal(ctx.fake.workingStops(undefined, S.goldBare).length, 0, 'no stop left resting'); inv(ctx.fake);
    const done = await nbRow(o.id);
    assert.deepEqual([done.status, done.resolution, done.resolution_method, done.pnl_source, done.actual_pnl], ['RESOLVED', 'TIME_EXPIRED', 'TIMEOUT_EXIT', 'BROKER', goldPnl(3900.3, 3896.1, false)]);
  });
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: aucNow }, async () => {
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
    const o2 = await aucOpen(ctx, S, { fill: 3899.9 }); assert.equal(ctx.fake.getPosition(S.goldBare), -1);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [o2.id]);
    ctx.fake.lastPrices.set(S.goldBare, 3902.4);
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.goldBare), 0, 'sweepExits flattened it on its own expires_at clause (the GOLD_AUCTION_ entry of the sweepExits list)'); assert.equal(ctx.fake.workingStops(undefined, S.goldBare).length, 0); inv(ctx.fake);
  });
});

await scenario('GOLD AUCTION 3: the service ladder against the DB: a FIRE event becomes ONE ACTIVE row, linked; every skip (disabled / not-sim / late / clock / disarmed / early close / busy) writes a GUARD SHADOW twin with no order; NO_FIRE / STALE events and a not-yet-due event write nothing; a duplicate is SKIPPED_BUSY', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  await aucEventTable(); await query(`DELETE FROM active_setups`); nbResetBook(ctx);
  const D = (deps = {}) => aucDeps(deps);
  const e1 = await aucEv({ side: 'SHORT' }); await aucMod.considerEntries(D());
  const l1 = await aucEvRow(e1); assert.equal(l1.link_status, 'LINKED'); const r1 = (await query(`SELECT setup_type, status, origin_status, entry_zone_low::float AS e, stop_level::float AS s, t1_level::float AS t, suppression_reason FROM active_setups WHERE id = $1`, [l1.setup_id])).rows[0];
  assert.deepEqual([r1.setup_type, r1.status, r1.origin_status, r1.e, r1.s, r1.t, r1.suppression_reason], ['GOLD_AUCTION_SHORT', 'ACTIVE', 'ACTIVE', 3900, 3911.5, 2900, null]);
  await assert.rejects(() => aucEv({ side: 'SHORT' }), /gold_auction_events_root_trade_date_key/, 'one event per (root, trade_date): the table itself refuses a second one');
  const cases = [['SKIPPED_DISABLED', { offFn: () => true }, {}], ['SKIPPED_NOT_SIM', { simFn: () => false }, {}], ['SKIPPED_LATE', {}, { age: 45 }], ['SKIPPED_CLOCK', {}, { firedAt: '2026-12-14 04:25:00', expiresAt: '2026-12-14 04:29:55' }],
    ['SKIPPED_DISARMED', { armedFn: () => false }, {}], ['SKIPPED_EARLY_CLOSE', { earlyCloseFn: () => true }, {}], ['SKIPPED_BUSY', { busyFn: async () => true }, {}],
    ['SKIPPED_ACCOUNT', { accountFn: () => false }, {}], ['SKIPPED_STOP_MULT', {}, { dist: 40 }]];   // review 2026-12-14: the overnight account check and a multiplier drift both write twins
  for (const [want, deps, evo] of cases) {
    await query(`DELETE FROM active_setups`); await query(`TRUNCATE gold_auction_events`);
    const e = await aucEv({ side: 'SHORT', ...evo }); await aucMod.considerEntries(D(deps)); const l = await aucEvRow(e);
    assert.equal(l.link_status, want, want); const tw = (await query(`SELECT setup_type, status, origin_status, suppression_reason FROM active_setups WHERE id = $1`, [l.setup_id])).rows[0];
    assert.deepEqual([tw.setup_type, tw.origin_status, tw.suppression_reason], ['GOLD_AUCTION_SHORT', 'SHADOW', `GUARD_${want}`], `${want}: a SHADOW twin, never no row`);
    assert.equal((await query(`SELECT count(*)::int AS n FROM order_placements`)).rows[0].n, 0, `${want}: no order`);
  }
  // an open MGC row of the month seat blocks (real busy list, either side)
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE gold_auction_events`); await seedSwitchSetup({ setupType: 'GOLD_MONTH_LONG', originStatus: 'ACTIVE', status: 'ACTIVE' });
  const e4 = await aucEv({ side: 'SHORT' }); await aucMod.considerEntries(D({ busyFn: (await imp('server/services/strategyOrderCore.js')).isBusyAcrossFamilies })); assert.equal((await aucEvRow(e4)).link_status, 'SKIPPED_BUSY');
  // NO_FIRE (London holiday) / STALE / NO_SESSION: marked, no row; a not-yet-due FIRE (age -20 s) is left alone
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE gold_auction_events`); const before = (await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n;
  const alarmed = [];
  for (const [st, rs] of [['NO_FIRE', 'LONDON_HOLIDAY'], ['STALE', 'PRICE_STALE'], ['NO_SESSION', 'WEEKEND']]) {
    await query(`TRUNCATE gold_auction_events`); const ev = await aucEv({ state: st, side: null, reason: rs, dist: null });
    await aucMod.considerEntries(D({ alarmFn: async (k) => { alarmed.push(k); } })); assert.equal((await aucEvRow(ev)).link_status, st, st);
  }
  assert.deepEqual(alarmed, ['AUCTION_STALE'], 'only the failed read alarms; a London holiday / weekend is normal');
  await query(`TRUNCATE gold_auction_events`); const ed = await aucEv({ side: 'SHORT', age: -20 }); await aucMod.considerEntries(D());
  assert.equal((await aucEvRow(ed)).link_status, null, 'not due until 10:25:00 London'); assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n, before, 'no row for NO_FIRE / STALE / not-due');
  aucPin = null; inv(ctx.fake);
});

await scenario('GOLD AUCTION 4: a service-written row enters on the NEXT sweep with the stop from its fill; a skipped twin never orders; the entry sweep and the exit watcher together leave one working stop and a flat book at 10:29:55', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await aucSyms();
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: aucNow }, async () => {
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx); await aucEventTable();
    await aucEv({ side: 'SHORT', px: 3900 }); await aucMod.considerEntries(aucDeps()); aucPin = null;
    const row = (await query(`SELECT id FROM active_setups WHERE setup_type = 'GOLD_AUCTION_SHORT' AND origin_status = 'ACTIVE'`)).rows[0];
    await query(`UPDATE active_setups SET trade_date = '2026-11-25', fired_at = '2026-11-25 05:25:00', expires_at = '2026-11-25 05:29:55' WHERE id = $1`, [row.id]);
    ctx.fake.lastPrices.set(S.goldBare, 3900.4); await goldSweepEntries(ctx, aucNow, false); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.goldBare), -1); const st = ctx.fake.workingStops('BUY', S.goldBare); assert.equal(st.length, 1); aucStopOk(st[0].price1, 3900.4 + 11.5); inv(ctx.fake);
    await aucMod.syncExits({ sweepFn: () => {} }); await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.goldBare), 0); assert.equal(ctx.fake.workingStops(undefined, S.goldBare).length, 0); inv(ctx.fake);
  });
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: aucNow }, async () => {
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx); await aucEventTable();
    await aucEv({ side: 'SHORT' }); await aucMod.considerEntries(aucDeps({ offFn: () => true })); aucPin = null;
    await query(`UPDATE active_setups SET trade_date = '2026-11-25', fired_at = '2026-11-25 05:25:00', expires_at = '2026-11-25 05:29:55' WHERE setup_type = 'GOLD_AUCTION_SHORT'`);
    ctx.fake.lastPrices.set(S.goldBare, 3900.4); await goldSweepEntries(ctx, aucNow, false); await ctx.settle();
    assert.equal(ctx.fake.sent.filter((p) => String(p.symbol).startsWith(S.goldBare)).length, 0, 'a SHADOW twin never orders'); inv(ctx.fake);
  });
});

await scenario('GOLD AUCTION 5: reconcile alarms (a fresh module instance): one ACTIVE row is fine, two ACTIVE rows self-pause (AUCTION_DOUBLE_ENTRY), a MARK_TO_MARKET close is AUCTION_GENERIC_RESOLUTION, a resolved row still holding a position is AUCTION_UNFLATTENED; the paused service writes SKIPPED_DISABLED twins', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  await query(`DELETE FROM amt_tell_alarms; DELETE FROM active_setups`); const R = await aucFresh('rec');
  const kinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind LIKE 'AUCTION\\_%'`)).rows.map((r) => r.kind).sort();
  const run = async () => { for (let i = 0; i < 16; i++) await R.reconcileGoldAuctionOrders(); };
  const a = await aucSeed({ ...nbLevels(3900, 11.5, false) }); await query(`UPDATE active_setups SET trade_date = CURRENT_DATE WHERE id = $1`, [a]); await run(); assert.deepEqual(await kinds(), [], 'one ACTIVE row is fine');
  const b = await seedSwitchSetup({ setupType: 'GOLD_AUCTION_SHORT', originStatus: 'ACTIVE', status: 'ACTIVE', firedAt: '2026-11-24 05:25:00', ...nbLevels(3900, 11.5, false) }); await query(`UPDATE active_setups SET trade_date = '2026-11-24', expires_at = '2026-11-24 05:29:55' WHERE id = $1`, [b]); await run(); assert.ok((await kinds()).includes('AUCTION_DOUBLE_ENTRY'), 'more than one ACTIVE row pauses');   // an older date: the unique index allows one ACTIVE row per type per day
  assert.match(String(R.getGoldAuctionOrdersStatus().selfPaused), /AUCTION_DOUBLE_ENTRY/);
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'MARK_TO_MARKET', resolved_at = NOW()::timestamp WHERE id = $1`, [a]); await run(); assert.ok((await kinds()).includes('AUCTION_GENERIC_RESOLUTION'));
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT', resolved_at = NOW()::timestamp - interval '5 minutes' WHERE id = $1`, [b]);
  await query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, status, side, order_type, quantity, position_open, filled_quantity, symbol, exchange) VALUES ($1, 'ENTRY', $2, 'FILLED', 'SELL', 'MARKET', 1, TRUE, 1, 'MGCZ6', 'COMEX')`, [b, `HA${b}`]);
  await run(); assert.ok((await kinds()).includes('AUCTION_UNFLATTENED'));
  await aucEventTable(); const e = await aucEv({ side: 'SHORT' }); await R.considerEntries(aucDeps({ offFn: undefined })); aucPin = null;
  assert.equal((await aucEvRow(e)).link_status, 'SKIPPED_DISABLED');
  inv(ctx.fake);
});

await scenario('GOLD AUCTION 6: an auction row the sweep first reaches 45 s after its 10:25:00 London signal is NOT entered late (GOLD_AUCTION_ENTRY_MAX_AGE_SEC), one SIERRA_ENTRY_SKIP is recorded, and a second sweep neither orders nor records it again', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await aucSyms(); const late = new Date('2026-11-25T10:25:45Z');   // 10:25:45 London
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: late }, async () => {
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
    ctx.fake.lastPrices.set(S.goldBare, 3900.3);
    const id = await aucSeed({ ...nbLevels(3900, 11.5, false) });
    await goldSweepEntries(ctx, late, false); await ctx.settle();
    await goldSweepEntries(ctx, late, false); await ctx.settle();
    assert.equal(ctx.fake.sent.filter((p) => String(p.symbol).startsWith(S.goldBare)).length, 0, 'no order of any kind after the 30 s window');
    assert.equal(ctx.fake.getPosition(S.goldBare), 0);
    const sk = (await gates('SIERRA_ENTRY_SKIP')).filter((g) => String(g.gate_reason).startsWith(`setup_id=${id}`));
    assert.equal(sk.length, 1, 'one recorded skip, not one per sweep');
    inv(ctx.fake);
  });
});
for (const f of aucMadeFiles) { try { fsAuc.unlinkSync(f); } catch { /* already gone */ } }

// ---------------------------------------------------------------------------------------------------------------------------------
// CRUDE_API_ (2026-12-14, crudeApiOrders.js, register row 542; 1 MCL, a NEW ROOT, ENABLED). LONG / SHORT MARKET at 18:05:00 ET Tuesday, hard stop 0.60 x ADR20 FROM THE FILL on the MCL 0.01 tick, flat by the
// Wednesday 10:25:00 ET clock. The row's trade_date is the WEDNESDAY session (2026-11-25), fired_at the Tuesday evening (2026-11-24 18:05:00): every scenario crosses midnight. The MCL symbol comes from the
// seat's OWN file scratch/gold_crude/live_crude/<Wednesday date>.json.
// ---------------------------------------------------------------------------------------------------------------------------------
const crMod = await imp('server/services/crudeApiOrders.js');
const crFresh = (tag) => import(`${path.join(REPO, 'server/services/crudeApiOrders.js')}?fresh=${tag}${Date.now()}`);
const crCs = await imp('server/services/sierraChart/contractSymbol.js');
const crCore = await imp('server/services/strategyOrderCore.js');
const crMcl = await imp('server/services/sierraChart/mclSymbols.js');
const crDir = crCs.CRUDE_API_LIVE_DIR;
const crMadeFiles = [];
for (const d of ['2026-11-25']) {   // a scratch file the harness itself owns; removed again at the end
  const f = path.join(crDir, `${d}.json`);
  if (!fsAuc.existsSync(f)) { fsAuc.mkdirSync(crDir, { recursive: true }); fsAuc.writeFileSync(f, JSON.stringify({ date: d, event_date: '2026-11-24', contract: 'CLZ26', adr20: 3.27, stop_pts: 1.96, harness: true })); crMadeFiles.push(f); }
}
const crNow = new Date('2026-11-24T23:05:05Z');   // Tuesday 18:05:05 ET (EST)
const crSyms = async () => {
  const m = crCs.contractSymbolForSetupType('CRUDE_API_LONG', '2026-11-25').orderSymbol;
  assert.match(m, /^MCLZ\d{1,2}\.NYMEX$/); return { mcl: m, mclBare: m.replace(/\.NYMEX$/, '') };
};
const crSeed = async (o) => {   // the row as the service writes it: trade_date = the Wednesday session, fired_at Tuesday 18:05:00, expires Wednesday 10:25:00
  const id = await seedSwitchSetup({ originStatus: 'ACTIVE', status: 'ACTIVE', firedAt: '2026-11-24 18:05:00', setupType: 'CRUDE_API_LONG', ...o });
  await query(`UPDATE active_setups SET trade_date = '2026-11-25', expires_at = '2026-11-25 10:25:00' WHERE id = $1`, [id]); return id;
};
const crLevels = (px, dist, long) => ({ entryLevel: px, stopLevel: long ? px - dist : px + dist, t1Level: long ? px * 1.5 : px * 0.5 });
const crOpen = async (ctx, S, { long = true, px = 78.27, dist = 1.96, fill = 78.31, type } = {}) => {
  ctx.fake.lastPrices.set(S.mclBare, fill);
  const id = await crSeed({ setupType: type ?? (long ? 'CRUDE_API_LONG' : 'CRUDE_API_SHORT'), ...crLevels(px, dist, long) });
  await goldSweepEntries(ctx, crNow, false); await ctx.settle();   // a DEAD NQ feed must not matter: crude never reads it
  return { id, dist, fill };
};
const crOkPx = (got, want) => assert.ok(Math.abs(got - want) < 1e-6, `price ${got} vs ${want}`);
const crOnTick = (px) => assert.ok(Math.abs(px * 100 - Math.round(px * 100)) < 1e-6, `${px} is on the MCL 0.01 grid`);
const crFlatReset = async (ctx) => { await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx); };

await scenario('CRUDE API 1 (2026-12-14, row 542): the 18:05:05 entry goes out as a plain MARKET order on the MCL symbol (own symbol file, no collar, dead NQ feed), LONG and SHORT, and the broker STOP is 0.60 x ADR20 FROM THE FILL on the 0.01 grid (never rounded to 0.25), no placeholder-target order, one stop', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await crSyms();
  for (const [long, dist, fill] of [[true, 1.96, 78.31], [true, 1.96, 78.23], [false, 1.96, 78.21], [false, 2.35, 78.37], [true, 0.83, 78.3149 + 0.0051]]) {
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: crNow }, async () => {
      await crFlatReset(ctx);
      const o = await crOpen(ctx, S, { long, dist, fill });
      assert.equal(ctx.fake.getPosition(S.mclBare), long ? 1 : -1, `${long ? 'LONG' : 'SHORT'} opened at 18:05:05 ET`);
      assert.ok(ctx.fake.sent.some((p) => String(p.symbol).startsWith(S.mclBare) && p.orderType === 'MARKET'), 'a plain MARKET entry on the MCL symbol');
      const st = ctx.fake.workingStops(long ? 'SELL' : 'BUY', S.mclBare);
      assert.equal(st.length, 1, `dist ${dist}: one broker STOP`); crOkPx(st[0].price1, Math.round((fill + (long ? -dist : dist)) * 100) / 100); crOnTick(st[0].price1);
      assert.notEqual(Math.round(st[0].price1 * 4) / 4, st[0].price1, `the stop ${st[0].price1} was not snapped to a 0.25 grid`);
      assert.equal(ctx.fake.workingOrders().filter((x) => x.orderType === 'LIMIT').length, 0, 'the placeholder target never became a broker order');
      assert.ok(o.id); inv(ctx.fake);
    });
  }
});

await scenario('CRUDE API 2: MIDNIGHT CROSSING: an overnight row (fired Tuesday 18:05, trade_date Wednesday): after midnight the busy check, the symbol lists and the clock exit still see it; the Wednesday 10:25 exit goes through the service watcher AND through the sweepExits expires_at clause alone; broker P&L at MCL $100 a point; never walked on NQ bars', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await crSyms(), resMod = await imp('server/services/resolveSetups.js');
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: crNow }, async () => {
    const o = await crOpen(ctx, S, { fill: 78.31 });
    assert.equal(ctx.fake.getPosition(S.mclBare), 1); inv(ctx.fake);
    // after midnight: the Wednesday-keyed file and the open order_placements both name the symbol; a position in it is NOT unlisted; the busy check sees an open MCL position and no NQ one
    for (const iso of ['2026-11-25T04:30:00Z', '2026-11-25T07:00:00Z', '2026-11-25T14:00:00Z']) {
      const known = await crMcl.knownMclSymbols({ instant: new Date(iso) }); assert.ok(known.some((x) => String(x).startsWith(S.mclBare)), `${iso}: the open MCL symbol is in the reconciled list (${known.join(',')})`);
      assert.deepEqual(crMcl.unlistedPositions([{ Symbol: S.mcl, Quantity: 1, TradeAccount: 'TEST-ACCT' }], known, 'TEST-ACCT'), [], `${iso}: not an unlisted position`);
    }
    assert.equal(await crCore.isBusyAcrossFamilies(1, { root: 'MCL', allowSameDirection: false }), true, 'an open MCL position blocks another MCL entry after midnight');
    assert.equal(await crCore.isBusyAcrossFamilies(1, { root: 'NQ', allowSameDirection: false }), false, 'and never blocks an NQ entry');
    assert.equal(await crCore.isBusyAcrossFamilies(-1, { root: 'MGC', allowSameDirection: false }), false);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [o.id]);
    await withSyntheticBars([makeBar(etBarTs(-1), 20000)], () => resMod.resolveSetupsByPrice(null));
    assert.equal((await nbRow(o.id)).status, 'ACTIVE', 'never walked on NQ bars');
    ctx.fake.lastPrices.set(S.mclBare, 79.12);
    await crMod.syncExits({ sweepFn: () => {} });
    assert.equal((await nbRow(o.id)).resolution_method, 'TIMEOUT_EXIT');
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mclBare), 0, 'flattened'); assert.equal(ctx.fake.workingStops(undefined, S.mclBare).length, 0, 'no stop left resting'); inv(ctx.fake);
    await withSyntheticBars([makeBar(etBarTs(-1), 20000)], () => resMod.resolveSetupsByPrice(null));
    const done = await nbRow(o.id);
    assert.deepEqual([done.status, done.resolution, done.resolution_method, done.pnl_source, done.actual_pnl], ['RESOLVED', 'TIME_EXPIRED', 'TIMEOUT_EXIT', 'BROKER', expPnl('MCL', 78.31, 79.12, true)]);
    assert.equal(await crCore.isBusyAcrossFamilies(1, { root: 'MCL', allowSameDirection: false }), false, 'flat: the MCL root is free again');
  });
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: crNow }, async () => {
    await crFlatReset(ctx);
    const o2 = await crOpen(ctx, S, { long: false, px: 78.27, fill: 78.19 }); assert.equal(ctx.fake.getPosition(S.mclBare), -1);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [o2.id]);
    ctx.fake.lastPrices.set(S.mclBare, 77.64);
    await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mclBare), 0, 'sweepExits flattened it on its own expires_at clause (the CRUDE_API_ entry of the sweepExits list)'); assert.equal(ctx.fake.workingStops(undefined, S.mclBare).length, 0); inv(ctx.fake);
  });
});

await scenario('CRUDE API 3: busy BOTH WAYS: an MCL position open while an NQ entry fires (the NQ trade enters, its own stop, the MCL stop untouched), and an MNQ position open while the MCL entry fires; one working stop per symbol at every step', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await crSyms(), X = await expSyms(), c = EXP_CASES[0];
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: crNow }, async () => {
    await crFlatReset(ctx);
    const o = await crOpen(ctx, S, { fill: 78.31 }); assert.equal(ctx.fake.getPosition(S.mclBare), 1); inv(ctx.fake);
    ctx.fake.lastPrices.set(X.mnqBare, c[5]);
    const nq = await expSeed({ setupType: c[0], ...expLevels(c) });
    await goldSweepEntries(ctx, new Date('2026-11-25T15:30:00Z'), true); await ctx.settle();
    assert.equal(ctx.fake.getPosition(X.mnqBare), 1, 'the NQ entry fired while an MCL position was open'); assert.equal(ctx.fake.getPosition(S.mclBare), 1, 'the MCL position is untouched');
    assert.equal(ctx.fake.workingStops('SELL', X.mnqBare).length, 1); assert.equal(ctx.fake.workingStops('SELL', S.mclBare).length, 1); crOkPx(ctx.fake.workingStops('SELL', S.mclBare)[0].price1, 78.31 - 1.96);
    assert.equal(await crCore.isBusyAcrossFamilies(1, { root: 'NQ', allowSameDirection: false }), true); assert.equal(await crCore.isBusyAcrossFamilies(1, { root: 'MCL', allowSameDirection: false }), true);
    assert.ok(nq && o.id); inv(ctx.fake);
  });
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: crNow }, async () => {
    await crFlatReset(ctx);
    ctx.fake.lastPrices.set(X.mnqBare, c[5]);
    await expSeed({ setupType: c[0], ...expLevels(c) });
    await goldSweepEntries(ctx, new Date('2026-11-25T15:30:00Z'), true); await ctx.settle(); assert.equal(ctx.fake.getPosition(X.mnqBare), 1);
    assert.equal(await crCore.isBusyAcrossFamilies(1, { root: 'MCL', allowSameDirection: false }), false, 'an open MNQ position does not block the MCL root');
    const o = await crOpen(ctx, S, { fill: 78.31 });
    assert.equal(ctx.fake.getPosition(S.mclBare), 1, 'the MCL entry fired while an MNQ position was open'); assert.equal(ctx.fake.getPosition(X.mnqBare), 1);
    assert.equal(ctx.fake.workingStops('SELL', S.mclBare).length, 1); assert.equal(ctx.fake.workingStops('SELL', X.mnqBare).length, 1); assert.ok(o.id); inv(ctx.fake);
  });
});

await scenario('CRUDE API 4: the exit is NOT blocked by a HALTED kill switch (the entry is): the Wednesday 10:25 flatten goes out with the switch halted, the position is flat and no stop is left; a fresh entry with the switch halted is refused', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await crSyms();
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: crNow }, async () => {
    const o = await crOpen(ctx, S, { fill: 78.31 }); assert.equal(ctx.fake.getPosition(S.mclBare), 1); inv(ctx.fake);
    realSwitch.halt('crude-exit-test', 'harness'); assert.equal(realSwitch.isArmed(), false);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [o.id]);
    ctx.fake.lastPrices.set(S.mclBare, 78.9);
    await crMod.syncExits({ sweepFn: () => {} }); await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mclBare), 0, 'flat with the kill switch HALTED: placeExitOrder / sweepExits are not gated by it'); assert.equal(ctx.fake.workingStops(undefined, S.mclBare).length, 0); inv(ctx.fake);
    assert.deepEqual([(await nbRow(o.id)).resolution_method], ['TIMEOUT_EXIT']);
  });
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: crNow }, async () => {
    await crFlatReset(ctx); realSwitch.halt('crude-entry-test', 'harness');
    const before = ctx.fake.sent.length; await crOpen(ctx, S, { fill: 78.31 });
    assert.equal(ctx.fake.getPosition(S.mclBare), 0, 'a halted switch refuses the ENTRY'); assert.equal(ctx.fake.sent.length, before, 'nothing sent'); realSwitch.arm('harness'); inv(ctx.fake);
  });
});

const crEventTable = async () => {
  // explicit DDL, the same columns as scripts/migrate_crude_api_events_20261214.mjs (the unit test cross-checks them); search_path=harness, nothing in public is touched
  await query(`CREATE TABLE IF NOT EXISTS crude_api_events (id integer PRIMARY KEY, root varchar(4) NOT NULL DEFAULT 'CL', trade_date date NOT NULL, attempt integer NOT NULL DEFAULT 1, session_date date, state varchar(16) NOT NULL, side varchar(10), reason varchar(24),
    r double precision, p_1630 double precision, p_1700 double precision, adr20 double precision, stop_mult double precision, stop_points double precision, cl_contract varchar(8), order_contract varchar(8), mcl_symbol varchar(12), ltd date, sessions_to_ltd integer,
    newest_record_et timestamp, delayed_feed boolean NOT NULL DEFAULT FALSE, fired_at timestamp, expires_at timestamp, why text, rule_sha varchar(16), tape_1805 double precision, tape_1025 double precision,
    detected_at timestamp NOT NULL DEFAULT (NOW()::timestamp), setup_id integer, link_status varchar(24), linked_at timestamp, UNIQUE (root, trade_date, attempt))`);
  await query(`CREATE SEQUENCE IF NOT EXISTS crude_api_events_harness_seq`);
  await query(`ALTER TABLE crude_api_events ALTER COLUMN id SET DEFAULT nextval('crude_api_events_harness_seq')`);
  await query(`TRUNCATE crude_api_events`);
};
let crPin = null;   // the service's SQL NOW() is pinned to fired_at + age so an event 3 s or 45 s old is reproducible at any wall-clock time
const crQ = (sql, p) => query(crPin ? String(sql).replaceAll('NOW()::timestamp', `TIMESTAMP '${crPin}'`) : sql, p);
const crEv = async (o = {}) => {
  const want = crMod.expectedTimes('2026-11-24', '2026-11-25'), firedAt = o.firedAt ?? want.firedAt, expiresAt = o.expiresAt ?? want.expiresAt;
  crPin = (await query(`SELECT (TIMESTAMP '${firedAt}' + make_interval(secs => $1))::text AS t`, [o.age ?? 3])).rows[0].t;
  return (await query(`INSERT INTO crude_api_events (root, trade_date, session_date, state, side, reason, p_1630, p_1700, adr20, stop_mult, stop_points, cl_contract, order_contract, fired_at, expires_at, why, attempt)
    VALUES ('CL', '2026-11-24', '2026-11-25', $1, $2, $3, 77.9, $4, 3.27, 0.6, $5, 'CLF27', 'CLF27', $6, $7, 'harness', $8) RETURNING id`,
  [o.state ?? 'FIRE', o.side ?? 'LONG', o.reason ?? null, o.px ?? 78.27, o.dist === undefined ? 1.96 : o.dist, firedAt, expiresAt, o.attempt ?? 1])).rows[0].id;
};
const crEvRow = (id) => query(`SELECT link_status, setup_id FROM crude_api_events WHERE id = $1`, [id]).then((r) => r.rows[0]);
const crDeps = (o = {}) => ({ q: crQ, simFn: () => true, accountFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, offFn: () => false, symbolFn: async () => ({ ok: true }), sweepFn: () => {}, timelineFn: async () => {}, alarmFn: async () => {}, busyFn: async () => false, ...o });

await scenario('CRUDE API 5: the service ladder against the DB: a FIRE event becomes ONE ACTIVE row on the WEDNESDAY session, linked; every skip (disabled / not-sim / late / clock / disarmed / early close / busy / account / stop multiple / symbol / near expiry) writes a GUARD SHADOW twin with no order; NO_EVENT / STALE / ERROR events and a not-yet-due FIRE write no row', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  await crEventTable(); await query(`DELETE FROM active_setups`); nbResetBook(ctx);
  const e1 = await crEv({ side: 'LONG' }); await crMod.considerEntries(crDeps());
  const l1 = await crEvRow(e1); assert.equal(l1.link_status, 'LINKED');
  const r1 = (await query(`SELECT setup_type, status, origin_status, trade_date::text AS td, fired_at::text AS fa, expires_at::text AS ea, entry_zone_low::float AS e, stop_level::float AS s, suppression_reason FROM active_setups WHERE id = $1`, [l1.setup_id])).rows[0];
  assert.deepEqual([r1.setup_type, r1.status, r1.origin_status, r1.td, r1.fa.slice(0, 19), r1.ea.slice(0, 19), r1.e, r1.suppression_reason], ['CRUDE_API_LONG', 'ACTIVE', 'ACTIVE', '2026-11-25', '2026-11-24 18:05:00', '2026-11-25 10:25:00', 78.27, null]);
  crOkPx(r1.s, 78.27 - 1.96);
  const cases = [['SKIPPED_DISABLED', { offFn: () => true }, {}], ['SKIPPED_NOT_SIM', { simFn: () => false }, {}], ['SKIPPED_LATE', {}, { age: 400 }], ['SKIPPED_CLOCK', {}, { firedAt: '2026-11-24 04:25:00', expiresAt: '2026-11-25 04:29:55' }],
    ['SKIPPED_DISARMED', { armedFn: () => false }, {}], ['SKIPPED_EARLY_CLOSE', { earlyCloseFn: () => true }, {}], ['SKIPPED_BUSY', { busyFn: async () => true }, {}], ['SKIPPED_ACCOUNT', { accountFn: () => false }, {}],
    ['SKIPPED_STOP_MULT', {}, { dist: 0.5 }], ['SKIPPED_SYMBOL', { symbolFn: async () => ({ ok: false }) }, {}], ['SKIPPED_NEAR_EXPIRY', {}, { state: 'NEAR_EXPIRY' }]];
  for (const [want, deps, evo] of cases) {
    await query(`DELETE FROM active_setups`); await query(`TRUNCATE crude_api_events`);
    const e = await crEv({ side: 'SHORT', ...evo }); await crMod.considerEntries(crDeps(deps)); const l = await crEvRow(e);
    assert.equal(l.link_status, want, want); const tw = (await query(`SELECT setup_type, status, origin_status, suppression_reason FROM active_setups WHERE id = $1`, [l.setup_id])).rows[0];
    assert.deepEqual([tw.setup_type, tw.origin_status, tw.suppression_reason], ['CRUDE_API_SHORT', 'SHADOW', `GUARD_${want}`], `${want}: a SHADOW twin, never no row`);
    assert.equal((await query(`SELECT count(*)::int AS n FROM order_placements`)).rows[0].n, 0, `${want}: no order`);
  }
  // an open MCL row of the SAME seat blocks (the real busy list); a crude row never blocks an NQ type
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE crude_api_events`); await seedSwitchSetup({ setupType: 'CRUDE_API_LONG', originStatus: 'ACTIVE', status: 'ACTIVE' });
  const e4 = await crEv({ side: 'SHORT', attempt: 1 }); await crMod.considerEntries(crDeps({ busyFn: crCore.isBusyAcrossFamilies })); assert.equal((await crEvRow(e4)).link_status, 'SKIPPED_BUSY');
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE crude_api_events`); const before = (await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n;
  const alarmed = [];
  for (const [st, rs] of [['NO_EVENT', 'NOT_TUESDAY'], ['STALE', 'PRICE_STALE'], ['ERROR', 'BUILD_FAILED']]) {
    await query(`TRUNCATE crude_api_events`); const ev = await crEv({ state: st, side: null, reason: rs, dist: null });
    await crMod.considerEntries(crDeps({ alarmFn: async (k) => { alarmed.push(k); } })); assert.equal((await crEvRow(ev)).link_status, st, st);
  }
  assert.ok(!alarmed.includes('CRUDE_GEOMETRY'), 'a no-trade event is not a geometry alarm');
  await query(`TRUNCATE crude_api_events`); const ed = await crEv({ side: 'LONG', age: -20 }); await crMod.considerEntries(crDeps());
  assert.equal((await crEvRow(ed)).link_status, null, 'not due until 18:05:00 ET'); assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n, before, 'no row for NO_EVENT / STALE / ERROR / not-due');
  crPin = null; inv(ctx.fake);
});

await scenario('CRUDE API 6: a service-written row enters on the NEXT sweep with the stop from its fill; a skipped twin never orders; the entry sweep and the exit watcher together leave one working stop and a flat book at Wednesday 10:25', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await crSyms();
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: crNow }, async () => {
    await crFlatReset(ctx); await crEventTable();
    await crEv({ side: 'LONG', px: 78.27 }); await crMod.considerEntries(crDeps()); crPin = null;
    ctx.fake.lastPrices.set(S.mclBare, 78.31); await goldSweepEntries(ctx, crNow, false); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.mclBare), 1); const st = ctx.fake.workingStops('SELL', S.mclBare); assert.equal(st.length, 1); crOkPx(st[0].price1, 78.31 - 1.96); inv(ctx.fake);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE setup_type = 'CRUDE_API_LONG'`);
    await crMod.syncExits({ sweepFn: () => {} }); await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.mclBare), 0); assert.equal(ctx.fake.workingStops(undefined, S.mclBare).length, 0); inv(ctx.fake);
  });
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: crNow }, async () => {
    await crFlatReset(ctx); await crEventTable();
    await crEv({ side: 'LONG' }); await crMod.considerEntries(crDeps({ offFn: () => true })); crPin = null;
    ctx.fake.lastPrices.set(S.mclBare, 78.31); await goldSweepEntries(ctx, crNow, false); await ctx.settle();
    assert.equal(ctx.fake.sent.filter((p) => String(p.symbol).startsWith(S.mclBare)).length, 0, 'a SHADOW twin never orders'); inv(ctx.fake);
  });
});

await scenario('CRUDE API 7: reconcile alarms (a fresh module instance): one ACTIVE row is fine, two ACTIVE rows self-pause (CRUDE_DOUBLE_ENTRY), a MARK_TO_MARKET close is CRUDE_GENERIC_RESOLUTION, a resolved row still holding a position is CRUDE_UNFLATTENED; the paused service writes SKIPPED_DISABLED twins', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  await crEventTable(); await query(`DELETE FROM amt_tell_alarms; DELETE FROM active_setups`); const R = await crFresh('rec');
  const kinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind LIKE 'CRUDE\\_%'`)).rows.map((r) => r.kind).sort();
  const run = async () => { for (let i = 0; i < 16; i++) await R.reconcileCrudeApiOrders(); };
  const a = await crSeed({ ...crLevels(78.27, 1.96, true) }); await query(`UPDATE active_setups SET trade_date = CURRENT_DATE WHERE id = $1`, [a]); await run(); assert.deepEqual(await kinds(), [], 'one ACTIVE row is fine');
  const b = await seedSwitchSetup({ setupType: 'CRUDE_API_LONG', originStatus: 'ACTIVE', status: 'ACTIVE', firedAt: '2026-11-23 18:05:00', ...crLevels(78.27, 1.96, true) }); await query(`UPDATE active_setups SET trade_date = '2026-11-24', expires_at = '2026-11-24 10:25:00' WHERE id = $1`, [b]); await run(); assert.ok((await kinds()).includes('CRUDE_DOUBLE_ENTRY'), 'more than one ACTIVE row pauses');
  assert.match(String(R.getCrudeApiOrdersStatus().selfPaused), /CRUDE_DOUBLE_ENTRY/);
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'MARK_TO_MARKET', resolved_at = NOW()::timestamp WHERE id = $1`, [a]); await run(); assert.ok((await kinds()).includes('CRUDE_GENERIC_RESOLUTION'));
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT', resolved_at = NOW()::timestamp - interval '5 minutes' WHERE id = $1`, [b]);
  await query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, status, side, order_type, quantity, position_open, filled_quantity, symbol, exchange) VALUES ($1, 'ENTRY', $2, 'FILLED', 'BUY', 'MARKET', 1, TRUE, 1, 'MCLZ6', 'NYMEX')`, [b, `HC${b}`]);
  await run(); assert.ok((await kinds()).includes('CRUDE_UNFLATTENED'));
  await crEventTable(); const e = await crEv({ side: 'LONG' }); await R.considerEntries(crDeps({ offFn: undefined })); crPin = null;
  assert.equal((await crEvRow(e)).link_status, 'SKIPPED_DISABLED');
  inv(ctx.fake);
});

await scenario('CRUDE API 8: a crude row the sweep first reaches 400 s after its 18:05:00 signal is NOT entered late (CRUDE_API_ENTRY_MAX_AGE_SEC 300), one SIERRA_ENTRY_SKIP is recorded, and a second sweep neither orders nor records it again; a row reached at 20 s enters', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await crSyms(); const late = new Date('2026-11-24T23:11:45Z');   // 18:11:45 ET
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: late }, async () => {
    await crFlatReset(ctx);
    ctx.fake.lastPrices.set(S.mclBare, 78.3);
    const id = await crSeed({ ...crLevels(78.27, 1.96, true) });
    await goldSweepEntries(ctx, late, false); await ctx.settle();
    await goldSweepEntries(ctx, late, false); await ctx.settle();
    assert.equal(ctx.fake.sent.filter((p) => String(p.symbol).startsWith(S.mclBare)).length, 0, 'no order of any kind after the 300 s window');
    assert.equal(ctx.fake.getPosition(S.mclBare), 0);
    const sk = (await gates('SIERRA_ENTRY_SKIP')).filter((g) => String(g.gate_reason).startsWith(`setup_id=${id}`));
    assert.equal(sk.length, 1, 'one recorded skip, not one per sweep');
    inv(ctx.fake);
  });
  const ontime = new Date('2026-11-24T23:05:20Z');   // 18:05:20 ET
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: ontime }, async () => {
    await crFlatReset(ctx); ctx.fake.lastPrices.set(S.mclBare, 78.3);
    await crSeed({ ...crLevels(78.27, 1.96, true) }); await goldSweepEntries(ctx, ontime, false); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.mclBare), 1, 'an on-time row still enters'); inv(ctx.fake);
  });
});
for (const f of crMadeFiles) { try { fsAuc.unlinkSync(f); } catch { /* already gone */ } }
// ---------------------------------------------------------------------------------------------------------------------------------
// PAYROLLS_AM_ (2026-12-15, payrollsAmOrders.js, register row 593; 1 MNQ / 1 MES / 1 M2K, a TRIAL seat built OFF; scenarios run the ON ladder through the injectable cfg). The entry is an 08:35:00 MARKET order, the stop is
// 0.25 x full-session ADR20 from the FILL on each market's own tick (0.25 / 0.25 / 0.10), the exit is the clock (09:30:00 NQ / RTY, 10:30:00 ES). Uses an explicit-DDL harness copy of payrolls_am_events (the live table is created by
// scripts/migrate_payrolls_am_events_20261215.mjs, which the owner applies), so the harness runs before and after that migration. Every scenario ends with the one-working-stop invariant (cv-115).
// ---------------------------------------------------------------------------------------------------------------------------------
const payMod = await imp('server/services/payrollsAmOrders.js');
const { PAYROLLS_AM_EVENTS_DDL, PAYROLLS_AM_EVENTS_INDEX } = await import(path.join(REPO, 'scripts/migrate_payrolls_am_events_20261215.mjs'));
const payFresh = (tag) => import(`${path.join(REPO, 'server/services/payrollsAmOrders.js')}?fresh=${tag}${Date.now()}`);
const payNow = new Date('2026-11-25T13:35:05Z');   // 08:35:05 ET (EST): the sweep runs just after the entry minute
const payOn = { ...payMod.PAYROLLS_AM_ORDERS, enabled: true, rootsOn: ['NQ', 'ES', 'RTY'] };   // every market, so the M2K plumbing stays tested (the live default is NQ / ES only)
const PAY = { NQ: { stype: 'PAYROLLS_AM_NQ', micro: 'MNQ', tick: 0.25, px: 27500, dist: 227, exp: '09:30:00' }, ES: { stype: 'PAYROLLS_AM_MES', micro: 'MES', tick: 0.25, px: 6900, dist: 41, exp: '10:30:00' }, RTY: { stype: 'PAYROLLS_AM_M2K', micro: 'M2K', tick: 0.10, px: 2450.3, dist: 14.6, exp: '09:30:00' } };
const paySyms = async () => {
  const cs = await imp('server/services/sierraChart/contractSymbol.js'), out = {};
  for (const [root, m] of Object.entries(PAY)) { const o = cs.contractSymbolForSetupType(`${m.stype}_LONG`, '2026-11-25').orderSymbol; assert.equal(cs.contractSymbolForSetupType(`${m.stype}_SHORT`, '2026-11-25').orderSymbol, o); assert.match(o, new RegExp(`^${m.micro}`)); out[root] = o.replace(/\.CME$/, ''); }
  return out;
};
const paySeed = async (root, long, o = {}) => {
  const m = PAY[root], id = await seedSwitchSetup({ originStatus: 'ACTIVE', status: 'ACTIVE', firedAt: '2026-11-25 08:35:00', setupType: `${m.stype}_${long ? 'LONG' : 'SHORT'}`, ...nbLevels(o.px ?? m.px, o.dist ?? m.dist, long) });
  await query(`UPDATE active_setups SET expires_at = '2026-11-25 ${m.exp}' WHERE id = $1`, [id]); return id;
};
const payOpen = async (ctx, S, root, long, fillOff) => {   // seed + sweep at 08:35:05: a filled position with its resting stop
  ctx.fake.lastPrices.set(S[root], PAY[root].px + fillOff); const id = await paySeed(root, long);
  await goldSweepEntries(ctx, payNow, true); await ctx.settle(); return id;
};
const payFlat = async (ctx) => { await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx); };
const payEventTable = async () => { await query(PAYROLLS_AM_EVENTS_DDL); await query(PAYROLLS_AM_EVENTS_INDEX); await query(`TRUNCATE payrolls_am_events RESTART IDENTITY`); };
const payEv = async (o = {}) => { const m = PAY[o.root ?? 'NQ']; return query(`INSERT INTO payrolls_am_events (root, trade_date, contract, p0, p5, reaction, live_price, price_age_s, adr20_full, adr20_cash, adr20_book, n_adr_sessions, adr_source, side, reason, stop_points, fired_at, expires_at, why, link_status)
    VALUES ($6, CURRENT_DATE, 'X', 1, 2, 3, $1, 4, 900, 650, 900, 20, 'harness', $2, $3, $4, (NOW()::timestamp - make_interval(secs => $5)), CURRENT_DATE + time '${m.exp}', 'harness', NULL) RETURNING id`,
  [o.px ?? m.px, o.side ?? 'SHORT', o.reason ?? null, o.dist === undefined ? m.dist : o.dist, o.age ?? 3, o.root ?? 'NQ']).then((r) => r.rows[0].id); };
const payEvRow = (id) => query(`SELECT link_status, setup_id FROM payrolls_am_events WHERE id = $1`, [id]).then((r) => r.rows[0]);
const payDeps = (o = {}) => ({ cfg: payOn, simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, offFn: () => false, sweepFn: () => {}, timelineFn: async () => {}, alarmFn: async () => {}, ...o });

await scenario('PAYROLLS 1 (2026-12-15, row 593): the 08:35:05 entry goes out as a plain MARKET order per market (MNQ, MES, M2K), the broker STOP is the stored distance FROM THE FILL on that market\'s own tick for long and short fills off px_ref, no placeholder-target order, one stop', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await paySyms();
  for (const root of Object.keys(PAY)) for (const [long, off] of [[true, 6 * PAY[root].tick], [false, -6 * PAY[root].tick], [true, 0.5 * PAY[root].tick * 0 + PAY[root].tick]]) {
    const m = PAY[root];
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: payNow }, async () => {
      await payFlat(ctx); const fill = Math.round((m.px + off) / m.tick) * m.tick;
      await payOpen(ctx, S, root, long, fill - m.px);
      assert.equal(ctx.fake.getPosition(S[root]), long ? 1 : -1, `${root}: opened at 08:35:05`);
      assert.ok(ctx.fake.sent.some((p) => String(p.symbol).startsWith(S[root]) && p.orderType === 'MARKET'), `${root}: a plain MARKET entry (collar-exempt)`);
      const st = ctx.fake.workingStops(long ? 'SELL' : 'BUY', S[root]); assert.equal(st.length, 1, `${root}: one broker STOP`);
      const want = long ? fill - m.dist : fill + m.dist; assert.ok(Math.abs(st[0].price1 - want) < 1e-6, `${root}: stop ${st[0].price1} = FILL -/+ ${m.dist} (${want}), not px_ref -/+ dist`);
      assert.ok(Math.abs(Math.round(st[0].price1 / m.tick) * m.tick - st[0].price1) < 1e-6, `${root}: on the ${m.tick} grid`);
      assert.equal(ctx.fake.workingOrders().filter((x) => x.orderType === 'LIMIT').length, 0, 'the placeholder target never became a broker order'); inv(ctx.fake);
    });
  }
});

await scenario('PAYROLLS 2: clock exit through the service watcher AND through the sweepExits expires_at clause alone, per market; broker P&L at the market\'s own $/pt (MNQ 2 / MES 5 / M2K 5); never walked on NQ bars', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await paySyms(), resMod = await imp('server/services/resolveSetups.js');
  for (const root of Object.keys(PAY)) {
    const m = PAY[root], exit = Math.round((m.px - 30 * m.tick) / m.tick) * m.tick;
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: payNow }, async () => {
      await payFlat(ctx); const id = await payOpen(ctx, S, root, false, 0); assert.equal(ctx.fake.getPosition(S[root]), -1); inv(ctx.fake);
      await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [id]);
      await withSyntheticBars([makeBar(etBarTs(-1), 20000)], () => resMod.resolveSetupsByPrice(null));
      assert.equal((await nbRow(id)).status, 'ACTIVE', `${root}: never walked on NQ bars, whatever the DB bars say`);
      ctx.fake.lastPrices.set(S[root], exit); await payMod.syncExits({ sweepFn: () => {} });
      assert.equal((await nbRow(id)).resolution_method, 'TIMEOUT_EXIT');
      await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
      assert.equal(ctx.fake.getPosition(S[root]), 0, `${root}: flattened`); assert.equal(ctx.fake.workingStops(undefined, S[root]).length, 0, 'no stop left resting'); inv(ctx.fake);
      const done = await nbRow(id);
      assert.deepEqual([done.status, done.resolution, done.resolution_method, done.pnl_source, done.actual_pnl], ['RESOLVED', 'TIME_EXPIRED', 'TIMEOUT_EXIT', 'BROKER', expPnl(m.micro, m.px, exit, false)], `${root} broker P&L`);
    });
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: payNow }, async () => {   // the sweepExits clause alone
      await payFlat(ctx); const id2 = await payOpen(ctx, S, root, true, 6 * m.tick); assert.equal(ctx.fake.getPosition(S[root]), 1);
      await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [id2]);
      ctx.fake.lastPrices.set(S[root], m.px + 10 * m.tick); await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
      assert.equal(ctx.fake.getPosition(S[root]), 0, `${root}: sweepExits flattened it on its own expires_at clause (the PAYROLLS_AM_ entry of its type list)`); assert.equal(ctx.fake.workingStops(undefined, S[root]).length, 0); inv(ctx.fake);
    });
  }
});

await scenario('PAYROLLS 3: the service ladder against the DB: an ACTIVE event becomes ONE ACTIVE row, linked; every skip writes a GUARD SHADOW twin with no order; FLAT / STALE events and a not-yet-due event write nothing; a duplicate is SKIPPED_BUSY; the three markets never block each other', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  await payEventTable(); await query(`DELETE FROM active_setups`); nbResetBook(ctx);
  const core = await imp('server/services/strategyOrderCore.js');
  const e1 = await payEv({ root: 'NQ', side: 'SHORT' }); await payMod.considerEntries(payDeps({ busyFn: async () => false }));
  const l1 = await payEvRow(e1); assert.equal(l1.link_status, 'LINKED'); const r1 = (await query(`SELECT setup_type, status, origin_status, entry_zone_low::float AS e, stop_level::float AS s, t1_level::float AS t, suppression_reason FROM active_setups WHERE id = $1`, [l1.setup_id])).rows[0];
  assert.deepEqual([r1.setup_type, r1.status, r1.origin_status, r1.e, r1.s, r1.t, r1.suppression_reason], ['PAYROLLS_AM_NQ_SHORT', 'ACTIVE', 'ACTIVE', 27500, 27727, 26500, null]);
  const e2 = await payEv({ root: 'NQ', side: 'SHORT' }).catch((e) => e.code);   // UNIQUE (root, trade_date): a second event for the same market the same day cannot exist
  assert.equal(e2, '23505', 'one event per market per day');
  const cases = [['SKIPPED_DISABLED', { offFn: () => true }, {}], ['SKIPPED_NOT_SIM', { simFn: () => false }, {}], ['SKIPPED_LATE', {}, { age: 75 }], ['SKIPPED_DISARMED', { armedFn: () => false }, {}], ['SKIPPED_EARLY_CLOSE', { earlyCloseFn: () => true }, {}]];
  for (const [root, stype] of [['NQ', 'PAYROLLS_AM_NQ'], ['ES', 'PAYROLLS_AM_MES'], ['RTY', 'PAYROLLS_AM_M2K']]) for (const [want, deps, evo] of cases) {
    await query(`DELETE FROM active_setups`); await query(`DELETE FROM payrolls_am_events WHERE root = $1`, [root]);
    const e = await payEv({ root, side: 'LONG', ...evo }); await payMod.considerEntries(payDeps(deps)); const l = await payEvRow(e);
    assert.equal(l.link_status, want, `${root} ${want}`); const tw = (await query(`SELECT setup_type, status, origin_status, suppression_reason FROM active_setups WHERE id = $1`, [l.setup_id])).rows[0];
    assert.deepEqual([tw.setup_type, tw.origin_status, tw.suppression_reason], [`${stype}_LONG`, 'SHADOW', `GUARD_${want}`], `${root} ${want}: a SHADOW twin, never no row`);
    assert.equal((await query(`SELECT count(*)::int AS n FROM order_placements`)).rows[0].n, 0, `${want}: no order`);
  }
  // a same-day ACTIVE row of the SAME type: BUSY_ROW_SQL makes it a busy twin (the unique index would eat the insert)
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE payrolls_am_events RESTART IDENTITY`);
  const eb = await payEv({ root: 'NQ', side: 'SHORT' }); const pre = await paySeed('NQ', false); await query(`UPDATE active_setups SET trade_date = CURRENT_DATE WHERE id = $1`, [pre]);
  await payMod.considerEntries(payDeps({ busyFn: async () => false })); assert.equal((await payEvRow(eb)).link_status, 'SKIPPED_BUSY');
  // an open OOB_ORB MNQ row blocks MNQ (busy family) but NOT MES / M2K (their own roots)
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE payrolls_am_events RESTART IDENTITY`); await seedSwitchSetup({ setupType: 'OOB_ORB_LONG', originStatus: 'ACTIVE', status: 'ACTIVE' });
  const [en, ee, er] = [await payEv({ root: 'NQ', side: 'SHORT' }), await payEv({ root: 'ES', side: 'SHORT' }), await payEv({ root: 'RTY', side: 'SHORT' })];
  await payMod.considerEntries(payDeps({ busyFn: core.isBusyAcrossFamilies }));
  assert.equal((await payEvRow(en)).link_status, 'SKIPPED_BUSY'); assert.equal((await payEvRow(ee)).link_status, 'LINKED'); assert.equal((await payEvRow(er)).link_status, 'LINKED');
  // FLAT / STALE: marked, no row; a not-yet-due LONG / SHORT (age -20 s) is left alone
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE payrolls_am_events RESTART IDENTITY`); const before = (await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n;
  const ef = await payEv({ root: 'NQ', side: 'FLAT', reason: 'ZERO_REACTION', dist: null }), es = await payEv({ root: 'ES', side: 'STALE', reason: 'PRICE_STALE', dist: null }), ed = await payEv({ root: 'RTY', side: 'SHORT', age: -20 });
  const alarmed = []; await payMod.considerEntries(payDeps({ alarmFn: async (k) => { alarmed.push(k); } }));
  assert.equal((await payEvRow(ef)).link_status, 'FLAT'); assert.equal((await payEvRow(es)).link_status, 'STALE'); assert.equal((await payEvRow(ed)).link_status, null, 'not due until 08:35:00');
  assert.deepEqual(alarmed, ['PAY_STALE']); assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n, before, 'no row for FLAT / STALE / not-due');
  inv(ctx.fake);
});

await scenario('PAYROLLS 4: three service-written rows enter on the NEXT sweep together (MNQ + MES + M2K, each its own stop from its fill, opposite sides allowed); a skipped twin never orders; the clock exits leave a flat book and no stop (the 09:30 pair first, MES to 10:30)', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await paySyms();
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: payNow }, async () => {
    await payFlat(ctx); await payEventTable();
    for (const [root, side, off] of [['NQ', 'LONG', 3], ['ES', 'SHORT', -2], ['RTY', 'LONG', 0.5]]) { await payEv({ root, side }); ctx.fake.lastPrices.set(S[root], PAY[root].px + off); }
    await payMod.considerEntries(payDeps());
    const rows = (await query(`SELECT id, setup_type FROM active_setups WHERE setup_type LIKE 'PAYROLLS\\_AM\\_%' AND origin_status = 'ACTIVE' ORDER BY id`)).rows; assert.equal(rows.length, 3);
    for (const r of rows) await query(`UPDATE active_setups SET trade_date = '2026-11-25', fired_at = '2026-11-25 08:35:00', expires_at = '2026-11-25 ${r.setup_type.includes('_MES_') ? '10:30:00' : '09:30:00'}' WHERE id = $1`, [r.id]);
    await goldSweepEntries(ctx, payNow, true); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.NQ), 1); assert.equal(ctx.fake.getPosition(S.ES), -1); assert.equal(ctx.fake.getPosition(S.RTY), 1);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') + interval '1 hour' WHERE id = ANY($1)`, [rows.map((r) => r.id)]);   // the pinned 2026-11-25 clock is in the past of the real NOW(): hold every row open until the scenario moves its clock
    const sNq = ctx.fake.workingStops('SELL', S.NQ), sEs = ctx.fake.workingStops('BUY', S.ES), sRty = ctx.fake.workingStops('SELL', S.RTY);
    assert.deepEqual([sNq.length, sEs.length, sRty.length], [1, 1, 1]); assert.ok(Math.abs(sNq[0].price1 - (27503 - 227)) < 1e-6); assert.ok(Math.abs(sEs[0].price1 - (6898 + 41)) < 1e-6); assert.ok(Math.abs(sRty[0].price1 - (2450.8 - 14.6)) < 1e-6); inv(ctx.fake);
    for (const r of rows.filter((x) => !x.setup_type.includes('_MES_'))) await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [r.id]);   // 09:30:00 passes: NQ + RTY out, ES stays
    await payMod.syncExits({ sweepFn: () => {} }); await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.NQ), 0); assert.equal(ctx.fake.getPosition(S.RTY), 0); assert.equal(ctx.fake.getPosition(S.ES), -1, 'the ES seat is held to 10:30'); assert.equal(ctx.fake.workingStops('BUY', S.ES).length, 1); inv(ctx.fake);
    const mes = rows.find((x) => x.setup_type.includes('_MES_')); await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [mes.id]);
    await payMod.syncExits({ sweepFn: () => {} }); await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.ES), 0); assert.equal(ctx.fake.workingStops(undefined, S.ES).length, 0); inv(ctx.fake);
  });
});

await scenario('PAYROLLS 5: reconcile alarms (a fresh module instance): one ACTIVE row per market is fine (three markets may be live together), two ACTIVE rows of ONE market self-pause (PAY_DOUBLE_ENTRY), a MARK_TO_MARKET close is PAY_GENERIC_RESOLUTION, a resolved row still holding a position is PAY_UNFLATTENED; the paused service writes SKIPPED_DISABLED twins', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  await query(`DELETE FROM amt_tell_alarms; DELETE FROM active_setups`); const R = await payFresh('rec');
  const kinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind LIKE 'PAY\\_%'`)).rows.map((r) => r.kind).sort();
  const run = async () => { for (let i = 0; i < 16; i++) await R.reconcilePayrollsAmOrders(); };
  const today = (id) => query(`UPDATE active_setups SET trade_date = CURRENT_DATE WHERE id = $1`, [id]);
  const a = await paySeed('NQ', true); const c = await paySeed('ES', true); const d = await paySeed('RTY', false); for (const x of [a, c, d]) await today(x);
  await run(); assert.deepEqual(await kinds(), [], 'one ACTIVE row per market, three markets live together, is fine');
  const b = await paySeed('NQ', false); await today(b); await run(); assert.ok((await kinds()).includes('PAY_DOUBLE_ENTRY'), 'two ACTIVE rows of one market pause');
  assert.match(String(R.getPayrollsAmOrdersStatus().selfPaused), /PAY_DOUBLE_ENTRY/);
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'MARK_TO_MARKET', resolved_at = NOW()::timestamp WHERE id = $1`, [a]); await run(); assert.ok((await kinds()).includes('PAY_GENERIC_RESOLUTION'));
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT', resolved_at = NOW()::timestamp - interval '5 minutes' WHERE id = $1`, [b]);
  await query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, status, side, order_type, quantity, position_open, filled_quantity, symbol, exchange) VALUES ($1, 'ENTRY', $2, 'FILLED', 'SELL', 'MARKET', 1, TRUE, 1, 'MNQH7', 'CME')`, [b, `HP${b}`]);
  await run(); assert.ok((await kinds()).includes('PAY_UNFLATTENED'));
  await payEventTable(); const e = await payEv({ root: 'NQ', side: 'SHORT' }); await R.considerEntries({ ...payDeps({ offFn: undefined }), cfg: { ...R.PAYROLLS_AM_ORDERS, enabled: true } });
  assert.equal((await payEvRow(e)).link_status, 'SKIPPED_DISABLED'); inv(ctx.fake);
});

await scenario('PAYROLLS 6: a row the sweep first reaches 75 s after its 08:35:00 signal is NOT entered late (PAYROLLS_AM_ENTRY_MAX_AGE_SEC 60), one SIERRA_ENTRY_SKIP is recorded, and a second sweep neither orders nor records it again; an on-time row still enters', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await paySyms(); const late = new Date('2026-11-25T13:36:15Z');   // 08:36:15 ET
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: late }, async () => {
    await payFlat(ctx); ctx.fake.lastPrices.set(S.RTY, PAY.RTY.px + 0.6);
    const id = await paySeed('RTY', true);
    await goldSweepEntries(ctx, late, true); await ctx.settle(); await goldSweepEntries(ctx, late, true); await ctx.settle();
    assert.equal(ctx.fake.sent.filter((p) => String(p.symbol).startsWith(S.RTY)).length, 0, 'no order of any kind after the 60 s window'); assert.equal(ctx.fake.getPosition(S.RTY), 0);
    const sk = (await gates('SIERRA_ENTRY_SKIP')).filter((g) => String(g.gate_reason).startsWith(`setup_id=${id} `)); assert.equal(sk.length, 1, 'one recorded skip, not one per sweep');
    inv(ctx.fake);
  });
  const ontime = new Date('2026-11-25T13:35:50Z');   // 08:35:50 ET: still inside the 60 s window
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: ontime }, async () => {
    await payFlat(ctx); ctx.fake.lastPrices.set(S.ES, PAY.ES.px + 0.5); await paySeed('ES', false);
    await goldSweepEntries(ctx, ontime, true); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.ES), -1, 'an on-time row still enters'); inv(ctx.fake);
  });
});

// ---------------------------------------------------------------------------------------------------------------------------------
// RETAIL_EVE_ (2026-12-15, retailEveOrders.js, register rows 595 / 598; LONG 1 MES, 1 MNQ only when switched on, a TRIAL seat built OFF; scenarios run the ON ladder through the injectable cfg). The entry is a 09:30:00 MARKET order
// (INSIDE the RTH-open dead zone by design, the same named exception as GAP_REVERSAL_: nothing in the sweep path reads a time window), the stop is 0.50 x full-session ADR20 from the FILL on the market's own tick (0.25), the exit is
// the clock 15:55:00. Uses an explicit-DDL harness copy of retail_eve_events (the live table is created by scripts/migrate_retail_eve_events_20261215.mjs, which the owner applies). Every scenario ends with the one-working-stop invariant (cv-115).
// ---------------------------------------------------------------------------------------------------------------------------------
const retMod = await imp('server/services/retailEveOrders.js');
const { RETAIL_EVE_EVENTS_DDL, RETAIL_EVE_EVENTS_INDEX } = await import(path.join(REPO, 'scripts/migrate_retail_eve_events_20261215.mjs'));
const retFresh = (tag) => import(`${path.join(REPO, 'server/services/retailEveOrders.js')}?fresh=${tag}${Date.now()}`);
const retNow = new Date('2026-11-25T14:30:05Z');   // 09:30:05 ET (EST): the sweep runs just after the entry second
const retOn = { ...retMod.RETAIL_EVE_ORDERS, enabled: true, rootsOn: ['ES', 'NQ'] };   // both legs, so the MNQ plumbing stays tested (the live default is ES only)
const RET = { NQ: { stype: 'RETAIL_EVE_NQ', micro: 'MNQ', tick: 0.25, px: 27500, dist: 450, exp: '15:55:00' }, ES: { stype: 'RETAIL_EVE_MES', micro: 'MES', tick: 0.25, px: 6900, dist: 40, exp: '15:55:00' } };
const retSyms = async () => {
  const cs = await imp('server/services/sierraChart/contractSymbol.js'), out = {};
  for (const [root, m] of Object.entries(RET)) { const o = cs.contractSymbolForSetupType(`${m.stype}_LONG`, '2026-11-25').orderSymbol; assert.match(o, new RegExp(`^${m.micro}`)); out[root] = o.replace(/\.CME$/, ''); }
  return out;
};
const retSeed = async (root, o = {}) => {
  const m = RET[root], id = await seedSwitchSetup({ originStatus: 'ACTIVE', status: 'ACTIVE', firedAt: '2026-11-25 09:30:00', setupType: o.type ?? `${m.stype}_LONG`, ...nbLevels(o.px ?? m.px, o.dist ?? m.dist, o.long ?? true) });
  await query(`UPDATE active_setups SET expires_at = '2026-11-25 ${m.exp}' WHERE id = $1`, [id]); return id;
};
const retOpen = async (ctx, S, root, fillOff) => {   // seed + sweep at 09:30:05: a filled position with its resting stop
  ctx.fake.lastPrices.set(S[root], RET[root].px + fillOff); const id = await retSeed(root);
  await goldSweepEntries(ctx, retNow, true); await ctx.settle(); return id;
};
const retFlat = async (ctx) => { await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx); };
const retEventTable = async () => { await query(RETAIL_EVE_EVENTS_DDL); await query(RETAIL_EVE_EVENTS_INDEX); await query(`TRUNCATE retail_eve_events RESTART IDENTITY`); };
const retEv = async (o = {}) => { const m = RET[o.root ?? 'ES']; return query(`INSERT INTO retail_eve_events (root, trade_date, report_date, contract, p_ref, live_price, price_age_s, adr20_full, adr20_cash, adr20_book, n_adr_sessions, adr_source, side, reason, stop_points, fired_at, expires_at, why, link_status)
    VALUES ($6, CURRENT_DATE, CURRENT_DATE + 1, 'X', $1, $1, 4, 900, 650, 900, 20, 'harness', $2, $3, $4, (NOW()::timestamp - make_interval(secs => $5)), CURRENT_DATE + time '${m.exp}', 'harness', NULL) RETURNING id`,
  [o.px ?? m.px, o.side ?? 'LONG', o.reason ?? null, o.dist === undefined ? m.dist : o.dist, o.age ?? 3, o.root ?? 'ES']).then((r) => r.rows[0].id); };
const retEvRow = (id) => query(`SELECT link_status, setup_id FROM retail_eve_events WHERE id = $1`, [id]).then((r) => r.rows[0]);
const retDeps = (o = {}) => ({ cfg: retOn, simFn: () => true, armedFn: () => true, earlyCloseFn: () => false, rosterFn: () => false, offFn: () => false, sweepFn: () => {}, timelineFn: async () => {}, alarmFn: async () => {}, ...o });

await scenario('RETAIL 1 (2026-12-15, row 598): the 09:30:05 entry (inside the RTH-open dead zone by design) goes out as a plain MARKET order per market (MES, MNQ), the broker STOP is the stored 0.50 x ADR20 distance FROM THE FILL on the 0.25 tick for fills off px_ref, no placeholder-target order, one stop', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await retSyms();
  for (const root of Object.keys(RET)) for (const off of [6 * RET[root].tick, -6 * RET[root].tick, RET[root].tick]) {
    const m = RET[root];
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: retNow }, async () => {
      await retFlat(ctx); const fill = Math.round((m.px + off) / m.tick) * m.tick;
      await retOpen(ctx, S, root, fill - m.px);
      assert.equal(ctx.fake.getPosition(S[root]), 1, `${root}: LONG opened at 09:30:05 (no dead-zone gate in the sweep path)`);
      assert.ok(ctx.fake.sent.some((p) => String(p.symbol).startsWith(S[root]) && p.orderType === 'MARKET'), `${root}: a plain MARKET entry (collar-exempt)`);
      const st = ctx.fake.workingStops('SELL', S[root]); assert.equal(st.length, 1, `${root}: one broker STOP`);
      const want = fill - m.dist; assert.ok(Math.abs(st[0].price1 - want) < 1e-6, `${root}: stop ${st[0].price1} = FILL - ${m.dist} (${want}), not px_ref - dist`);
      assert.ok(Math.abs(Math.round(st[0].price1 / m.tick) * m.tick - st[0].price1) < 1e-6, `${root}: on the ${m.tick} grid`);
      assert.equal(ctx.fake.workingOrders().filter((x) => x.orderType === 'LIMIT').length, 0, 'the placeholder target never became a broker order'); inv(ctx.fake);
    });
  }
});

await scenario('RETAIL 2: clock exit 15:55:00 through the service watcher AND through the sweepExits expires_at clause alone, per market; broker P&L at the market\'s own $/pt (MNQ 2 / MES 5); never walked on NQ bars', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await retSyms(), resMod = await imp('server/services/resolveSetups.js');
  for (const root of Object.keys(RET)) {
    const m = RET[root], exit = Math.round((m.px + 30 * m.tick) / m.tick) * m.tick;
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: retNow }, async () => {
      await retFlat(ctx); const id = await retOpen(ctx, S, root, 0); assert.equal(ctx.fake.getPosition(S[root]), 1); inv(ctx.fake);
      await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [id]);
      await withSyntheticBars([makeBar(etBarTs(-1), 20000)], () => resMod.resolveSetupsByPrice(null));
      assert.equal((await nbRow(id)).status, 'ACTIVE', `${root}: never walked on NQ bars, whatever the DB bars say`);
      ctx.fake.lastPrices.set(S[root], exit); await retMod.syncExits({ sweepFn: () => {} });
      assert.equal((await nbRow(id)).resolution_method, 'TIMEOUT_EXIT');
      await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
      assert.equal(ctx.fake.getPosition(S[root]), 0, `${root}: flattened`); assert.equal(ctx.fake.workingStops(undefined, S[root]).length, 0, 'no stop left resting'); inv(ctx.fake);
      const done = await nbRow(id);
      assert.deepEqual([done.status, done.resolution, done.resolution_method, done.pnl_source, done.actual_pnl], ['RESOLVED', 'TIME_EXPIRED', 'TIMEOUT_EXIT', 'BROKER', expPnl(m.micro, m.px, exit, true)], `${root} broker P&L`);
    });
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: retNow }, async () => {   // the sweepExits clause alone
      await retFlat(ctx); const id2 = await retOpen(ctx, S, root, 6 * m.tick); assert.equal(ctx.fake.getPosition(S[root]), 1);
      await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [id2]);
      ctx.fake.lastPrices.set(S[root], m.px + 10 * m.tick); await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
      assert.equal(ctx.fake.getPosition(S[root]), 0, `${root}: sweepExits flattened it on its own expires_at clause (the RETAIL_EVE_ entry of its type list)`); assert.equal(ctx.fake.workingStops(undefined, S[root]).length, 0); inv(ctx.fake);
    });
  }
});

await scenario('RETAIL 3: the service ladder against the DB: an ACTIVE LONG event becomes ONE ACTIVE row, linked; every skip writes a GUARD SHADOW twin with no order; the default config (ES only) writes the MNQ event as a SKIPPED_ROOT_OFF twin; FLAT / STALE / NO_SESSION events and a not-yet-due event write nothing; a duplicate is SKIPPED_BUSY; an open OOB_ORB MNQ row blocks MNQ but not MES', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  await retEventTable(); await query(`DELETE FROM active_setups`); nbResetBook(ctx);
  const core = await imp('server/services/strategyOrderCore.js');
  const e1 = await retEv({ root: 'ES' }); await retMod.considerEntries(retDeps({ busyFn: async () => false }));
  const l1 = await retEvRow(e1); assert.equal(l1.link_status, 'LINKED'); const r1 = (await query(`SELECT setup_type, status, origin_status, entry_zone_low::float AS e, stop_level::float AS s, t1_level::float AS t, suppression_reason FROM active_setups WHERE id = $1`, [l1.setup_id])).rows[0];
  assert.deepEqual([r1.setup_type, r1.status, r1.origin_status, r1.e, r1.s, r1.t, r1.suppression_reason], ['RETAIL_EVE_MES_LONG', 'ACTIVE', 'ACTIVE', 6900, 6860, 7900, null]);
  const e2 = await retEv({ root: 'ES' }).catch((e) => e.code);   // UNIQUE (root, trade_date): a second event for the same market the same day cannot exist
  assert.equal(e2, '23505', 'one event per market per day');
  const cases = [['SKIPPED_DISABLED', { offFn: () => true }, {}], ['SKIPPED_NOT_SIM', { simFn: () => false }, {}], ['SKIPPED_LATE', {}, { age: 75 }], ['SKIPPED_DISARMED', { armedFn: () => false }, {}], ['SKIPPED_EARLY_CLOSE', { earlyCloseFn: () => true }, {}]];
  for (const [root, stype] of [['ES', 'RETAIL_EVE_MES'], ['NQ', 'RETAIL_EVE_NQ']]) for (const [want, deps, evo] of cases) {
    await query(`DELETE FROM active_setups`); await query(`DELETE FROM retail_eve_events WHERE root = $1`, [root]);
    const e = await retEv({ root, ...evo }); await retMod.considerEntries(retDeps(deps)); const l = await retEvRow(e);
    assert.equal(l.link_status, want, `${root} ${want}`); const tw = (await query(`SELECT setup_type, status, origin_status, suppression_reason FROM active_setups WHERE id = $1`, [l.setup_id])).rows[0];
    assert.deepEqual([tw.setup_type, tw.origin_status, tw.suppression_reason], [`${stype}_LONG`, 'SHADOW', `GUARD_${want}`], `${root} ${want}: a SHADOW twin, never no row`);
    assert.equal((await query(`SELECT count(*)::int AS n FROM order_placements`)).rows[0].n, 0, `${want}: no order`);
  }
  // the DEFAULT config orders MES only: the MNQ event is a SKIPPED_ROOT_OFF twin (a rehearsal record), the ES one a live row
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE retail_eve_events RESTART IDENTITY`);
  const dn = await retEv({ root: 'NQ' }), de = await retEv({ root: 'ES' }); await retMod.considerEntries(retDeps({ cfg: { ...retMod.RETAIL_EVE_ORDERS, enabled: true, rootsOn: ['ES'] } }));
  assert.equal((await retEvRow(dn)).link_status, 'SKIPPED_ROOT_OFF'); assert.equal((await retEvRow(de)).link_status, 'LINKED');
  const twn = (await query(`SELECT setup_type, origin_status, suppression_reason FROM active_setups WHERE id = $1`, [(await retEvRow(dn)).setup_id])).rows[0]; assert.deepEqual([twn.setup_type, twn.origin_status, twn.suppression_reason], ['RETAIL_EVE_NQ_LONG', 'SHADOW', 'GUARD_SKIPPED_ROOT_OFF']);
  // a same-day ACTIVE row of the SAME type: BUSY_ROW_SQL makes it a busy twin (the unique index would eat the insert)
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE retail_eve_events RESTART IDENTITY`);
  const eb = await retEv({ root: 'ES' }); const pre = await retSeed('ES'); await query(`UPDATE active_setups SET trade_date = CURRENT_DATE WHERE id = $1`, [pre]);
  await retMod.considerEntries(retDeps({ busyFn: async () => false })); assert.equal((await retEvRow(eb)).link_status, 'SKIPPED_BUSY');
  // an open OOB_ORB MNQ row blocks MNQ (busy family) but NOT MES (its own root)
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE retail_eve_events RESTART IDENTITY`); await seedSwitchSetup({ setupType: 'OOB_ORB_LONG', originStatus: 'ACTIVE', status: 'ACTIVE' });
  const [en, ee] = [await retEv({ root: 'NQ' }), await retEv({ root: 'ES' })];
  await retMod.considerEntries(retDeps({ busyFn: core.isBusyAcrossFamilies }));
  assert.equal((await retEvRow(en)).link_status, 'SKIPPED_BUSY'); assert.equal((await retEvRow(ee)).link_status, 'LINKED');
  // FLAT / STALE / NO_SESSION: marked, no row; a not-yet-due LONG (age -20 s) is left alone
  await query(`DELETE FROM active_setups`); await query(`TRUNCATE retail_eve_events RESTART IDENTITY`); const before = (await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n;
  const ef = await retEv({ root: 'NQ', side: 'FLAT', reason: 'HALF_DAY', dist: null }), es = await retEv({ root: 'ES', side: 'STALE', reason: 'EARLY_DECISION', dist: null });
  const alarmed = []; await retMod.considerEntries(retDeps({ alarmFn: async (k) => { alarmed.push(k); } }));
  assert.equal((await retEvRow(ef)).link_status, 'FLAT'); assert.equal((await retEvRow(es)).link_status, 'STALE');
  await query(`TRUNCATE retail_eve_events RESTART IDENTITY`); const ed = await retEv({ root: 'ES', age: -20 }), en2 = await retEv({ root: 'NQ', side: 'NO_SESSION', reason: 'NOT_TRADING_DAY', dist: null });
  await retMod.considerEntries(retDeps({ alarmFn: async (k) => { alarmed.push(k); } })); assert.equal((await retEvRow(ed)).link_status, null, 'not due until 09:30:00'); assert.equal((await retEvRow(en2)).link_status, 'NO_SESSION');
  assert.deepEqual(alarmed, ['RET_STALE']); assert.equal((await query(`SELECT count(*)::int AS n FROM active_setups`)).rows[0].n, before, 'no row for FLAT / STALE / NO_SESSION / not-due');
  inv(ctx.fake);
});

await scenario('RETAIL 4: both service-written rows enter on the NEXT sweep together (MES + MNQ, each its own stop from its fill); a skipped twin never orders; the clock exit leaves a flat book and no stop', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await retSyms();
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: retNow }, async () => {
    await retFlat(ctx); await retEventTable();
    for (const [root, off] of [['NQ', 3], ['ES', -2]]) { await retEv({ root }); ctx.fake.lastPrices.set(S[root], RET[root].px + off); }
    await retMod.considerEntries(retDeps());
    const rows = (await query(`SELECT id, setup_type FROM active_setups WHERE setup_type LIKE 'RETAIL\\_EVE\\_%' AND origin_status = 'ACTIVE' ORDER BY id`)).rows; assert.equal(rows.length, 2);
    for (const r of rows) await query(`UPDATE active_setups SET trade_date = '2026-11-25', fired_at = '2026-11-25 09:30:00', expires_at = '2026-11-25 15:55:00' WHERE id = $1`, [r.id]);
    await goldSweepEntries(ctx, retNow, true); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.NQ), 1); assert.equal(ctx.fake.getPosition(S.ES), 1);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') + interval '1 hour' WHERE id = ANY($1)`, [rows.map((r) => r.id)]);   // the pinned 2026-11-25 clock is in the past of the real NOW(): hold every row open until the scenario moves its clock
    const sNq = ctx.fake.workingStops('SELL', S.NQ), sEs = ctx.fake.workingStops('SELL', S.ES);
    assert.deepEqual([sNq.length, sEs.length], [1, 1]); assert.ok(Math.abs(sNq[0].price1 - (27503 - 450)) < 1e-6); assert.ok(Math.abs(sEs[0].price1 - (6898 - 40)) < 1e-6); inv(ctx.fake);
    await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = ANY($1)`, [rows.map((r) => r.id)]);   // 15:55:00 passes: both out
    await retMod.syncExits({ sweepFn: () => {} }); await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
    assert.equal(ctx.fake.getPosition(S.NQ), 0); assert.equal(ctx.fake.getPosition(S.ES), 0); assert.equal(ctx.fake.workingStops(undefined, S.ES).length + ctx.fake.workingStops(undefined, S.NQ).length, 0); inv(ctx.fake);
  });
});

await scenario('RETAIL 5: reconcile alarms (a fresh module instance): one ACTIVE row per market is fine, two ACTIVE rows of ONE market self-pause (RET_DOUBLE_ENTRY), a MARK_TO_MARKET close is RET_GENERIC_RESOLUTION, a resolved row still holding a position is RET_UNFLATTENED; the paused service writes SKIPPED_DISABLED twins', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  await query(`DELETE FROM amt_tell_alarms; DELETE FROM active_setups`); const R = await retFresh('rec');
  const kinds = async () => (await query(`SELECT DISTINCT kind FROM amt_tell_alarms WHERE kind LIKE 'RET\\_%'`)).rows.map((r) => r.kind).sort();
  const run = async () => { for (let i = 0; i < 16; i++) await R.reconcileRetailEveOrders(); };
  const today = (id) => query(`UPDATE active_setups SET trade_date = CURRENT_DATE WHERE id = $1`, [id]);
  const a = await retSeed('NQ'); const c = await retSeed('ES'); for (const x of [a, c]) await today(x);
  await run(); assert.deepEqual(await kinds(), [], 'one ACTIVE row per market, two markets live together, is fine');
  const b = await retSeed('NQ', { type: 'RETAIL_EVE_NQ_SHORT', long: false }); await today(b); await run();   // the unique index forbids two ACTIVE rows of one type, so the stray second row is the other side's type assert.ok((await kinds()).includes('RET_DOUBLE_ENTRY'), 'two ACTIVE rows of one market pause');
  assert.match(String(R.getRetailEveOrdersStatus().selfPaused), /RET_DOUBLE_ENTRY/);
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'MARK_TO_MARKET', resolved_at = NOW()::timestamp WHERE id = $1`, [a]); await run(); assert.ok((await kinds()).includes('RET_GENERIC_RESOLUTION'));
  await query(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT', resolved_at = NOW()::timestamp - interval '5 minutes' WHERE id = $1`, [b]);
  await query(`INSERT INTO order_placements (setup_id, purpose, client_order_id, status, side, order_type, quantity, position_open, filled_quantity, symbol, exchange) VALUES ($1, 'ENTRY', $2, 'FILLED', 'BUY', 'MARKET', 1, TRUE, 1, 'MNQH7', 'CME')`, [b, `HR${b}`]);
  await run(); assert.ok((await kinds()).includes('RET_UNFLATTENED'));
  await retEventTable(); const e = await retEv({ root: 'ES' }); await R.considerEntries({ ...retDeps({ offFn: undefined }), cfg: { ...R.RETAIL_EVE_ORDERS, enabled: true } });
  assert.equal((await retEvRow(e)).link_status, 'SKIPPED_DISABLED'); inv(ctx.fake);
});

await scenario('RETAIL 6: a row the sweep first reaches 75 s after its 09:30:00 signal is NOT entered late (RETAIL_EVE_ENTRY_MAX_AGE_SEC 60), one SIERRA_ENTRY_SKIP is recorded, and a second sweep neither orders nor records it again; an on-time row still enters', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await retSyms(); const late = new Date('2026-11-25T14:31:15Z');   // 09:31:15 ET
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: late }, async () => {
    await retFlat(ctx); ctx.fake.lastPrices.set(S.ES, RET.ES.px + 0.5);
    const id = await retSeed('ES');
    await goldSweepEntries(ctx, late, true); await ctx.settle(); await goldSweepEntries(ctx, late, true); await ctx.settle();
    assert.equal(ctx.fake.sent.filter((p) => String(p.symbol).startsWith(S.ES)).length, 0, 'no order of any kind after the 60 s window'); assert.equal(ctx.fake.getPosition(S.ES), 0);
    const sk = (await gates('SIERRA_ENTRY_SKIP')).filter((g) => String(g.gate_reason).startsWith(`setup_id=${id} `)); assert.equal(sk.length, 1, 'one recorded skip, not one per sweep');
    inv(ctx.fake);
  });
  const ontime = new Date('2026-11-25T14:30:50Z');   // 09:30:50 ET: still inside the 60 s window
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR, now: ontime }, async () => {
    await retFlat(ctx); ctx.fake.lastPrices.set(S.ES, RET.ES.px + 0.5); await retSeed('ES');
    await goldSweepEntries(ctx, ontime, true); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.ES), 1, 'an on-time row still enters'); inv(ctx.fake);
  });
});

// STACK ONTO WINNERS (2026-12-17, register row 651, server/services/stackOntoWinners.js): the orderSweep hook (stackStopFn) right before sizing. A winning NB long is open;
// a STRONG_OPEN_LONG then enters: switch ON = its stop moves to 0.10 x ADR20 from its entry level (never looser), stack_entry records the decision, the broker STOP rests at the
// tightened level; switch OFF (the shipped default) = the row's own stop, no record. One working stop per position throughout.
const stackMod = await imp('server/services/stackOntoWinners.js');
const stackSweep = (ctx, now, stackStopFn) => sweepMod.sweepEntries(ctx.fake, {
  evaluateDailyLossLimitFn: async () => ({ blocked: false }), eventBlackoutNowFn: async () => ({ blocked: false, wouldBlock: false }), entryFeedGateFn: async () => ({ ok: true }),
  evaluateEntryDriftGuardFn: async () => ({ action: 'SKIP', reason: 'drift guard must not apply', r: 9, cut: 1 }), now, ...(stackStopFn ? { stackStopFn } : {}) });
await scenario('STACK ONTO WINNERS (2026-12-17, row 651): a same-side add onto a WINNING open MNQ long gets the tight stop (0.10 x ADR20 from its entry level) at the broker, stack_entry records it; switch off = own stop, no record', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms(), ADR = 624, ON = { ...stackMod.STACK_ONTO_WINNERS, enabled: true };
  for (const enabled of [true, false]) {
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
      const nb = await nbOpenLong(ctx, now, S, { long: true, adr: ADR, px: 27500, fill: 27780 });   // holder: filled 27780, stop 156 below
      assert.equal(ctx.fake.getPosition(S.mnqBare), 1, 'holder open');
      ctx.fake.lastPrices.set(S.mnqBare, 27900);   // holder up 120 >= 0.10 x 624 = 62.4
      const id = await nbSeed({ setupType: 'STRONG_OPEN_LONG', entryLevel: 27900, stopLevel: 27500, t1Level: 28900 });
      let seen = null;
      const hook = (row) => stackMod.applyStackTightStop(row, { cfg: enabled ? ON : stackMod.STACK_ONTO_WINNERS,
        checkFn: (dir, o) => { seen = dir; return stackMod.stackCheck(dir, { ...o, priceFn: async () => ({ price: 27900, ts: 'harness' }), adrFn: async () => ({ adr: ADR, source: 'HARNESS' }) }); } });
      await stackSweep(ctx, now, hook); await ctx.settle();
      assert.equal(ctx.fake.getPosition(S.mnqBare), 2, `enabled=${enabled}: the add entered beside the holder`);
      const row = (await query(`SELECT stop_level::float AS stop, stack_entry FROM active_setups WHERE id = $1`, [id])).rows[0];
      const stops = ctx.fake.workingStops('SELL', S.mnqBare).map((o) => o.price1).sort((a, b) => a - b);
      if (enabled) {
        assert.equal(seen, 'LONG');
        assert.equal(row.stop, 27837.5, 'stop = 27900 - 62.4 on the tick');
        assert.deepEqual([row.stack_entry.reason, row.stack_entry.stop_before, row.stack_entry.stop_after, row.stack_entry.holders[0].setup_id, row.stack_entry.adr20_source], ['STACK_TIGHT', 27500, 27837.5, nb.id, 'HARNESS']);
        assert.deepEqual(stops, [27624, 27837.5], 'the holder keeps its own stop; the add rests at the tightened stop');
      } else {
        assert.equal(seen, null, 'switch off: no stack check at all');
        assert.deepEqual([row.stop, row.stack_entry], [27500, null]);
        assert.deepEqual(stops, [27500, 27624], 'switch off: the add keeps its own stop');
      }
      const allStops = ctx.fake.workingStops(undefined, S.mnqBare);   // the stacked invariant (one stop PER open setup, together covering the position), per symbol
      assert.ok(allStops.length === 2 && allStops.every((o) => o.side === 'SELL') && allStops.reduce((a, o) => a + o.quantity, 0) === 2, `stacked invariant: ${allStops.length} stop(s)`);
    });
  }
});

await scenario('STACK ONTO WINNERS (review 12-17): the order-time re-check REFUSES an add whose holder is no longer winning: the row becomes SHADOW GUARD_STACK_RECHECK, no entry, the holder keeps its one stop; isBusyAcrossFamilies with the switch ON: flat = free, an open holder with no fresh price = busy (fail closed)', async (ctx) => {
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms(), ADR = 624, ON = { ...stackMod.STACK_ONTO_WINNERS, enabled: true };
  await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
    await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
    const saved = stackMod.STACK_ONTO_WINNERS.enabled; let nb;
    try {
      stackMod.STACK_ONTO_WINNERS.enabled = true;
      assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'NQ', allowSameDirection: false, stackOntoWinners: true }), false, 'switch ON, flat book: free');
      nb = await nbOpenLong(ctx, now, S, { long: true, adr: ADR, px: 27500, fill: 27780 });
      assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'NQ', allowSameDirection: false, stackOntoWinners: true }), true, 'switch ON, holder open, no NQ bars in the harness schema = busy (fail closed)');
      assert.equal(await core.isBusyAcrossFamilies('LONG', { root: 'NQ', allowSameDirection: false }), true, 'a seat that did not opt in keeps the one-position rule');
    } finally { stackMod.STACK_ONTO_WINNERS.enabled = saved; }
    ctx.fake.lastPrices.set(S.mnqBare, 27700);   // holder now 80 BEHIND its 27780 fill
    const id = await nbSeed({ setupType: 'STRONG_OPEN_LONG', entryLevel: 27700, stopLevel: 27300, t1Level: 28700 });
    const hook = (row) => stackMod.applyStackTightStop(row, { cfg: ON, checkFn: (dir, o) => stackMod.stackCheck(dir, { ...o, priceFn: async () => ({ price: 27700, ts: 'harness' }), adrFn: async () => ({ adr: ADR, source: 'HARNESS' }) }) });
    await stackSweep(ctx, now, hook); await ctx.settle();
    assert.equal(ctx.fake.getPosition(S.mnqBare), 1, 'no add while the holder is behind');
    const row = (await query(`SELECT origin_status, suppression_reason, stop_level::float AS stop, stack_entry FROM active_setups WHERE id = $1`, [id])).rows[0];
    assert.deepEqual([row.origin_status, row.suppression_reason, row.stop, row.stack_entry], ['SHADOW', 'GUARD_STACK_RECHECK', 27300, null]);
    assert.equal((await query(`SELECT count(*)::int AS n FROM order_placements WHERE setup_id = $1`, [id])).rows[0].n, 0, 'no order for the refused add');
    assert.ok(nb.id); inv(ctx.fake);
  });
});

await scenario('NOISE BAND 2 MNQ (2026-12-17, row 654): with SEAT_FIXED_QTY on, the noise band entry goes for 2 MNQ, ONE broker stop for 2 from the fill, and the 16:00 clock exit flattens both; the shipped switches are ON', async (ctx) => {
  assert.deepEqual(SHIPPED_SWITCHES, { stack: true, nb2: true }, 'shipped: stack onto winners ON, noise band 2 MNQ ON');
  ctx.fake.tradeAccount = 'TEST-ACCT';
  const S = await nbSyms();
  pinSize.SEAT_FIXED_QTY.enabled = true;
  try {
    await withSwitchHarness({ decisions: goldDec, thresholds: DEFAULT_SWITCH_THR }, async ({ now }) => {
      await resetHarnessTables(query); prot._resetProtectionSweepStateForTests(); realSwitch.arm('harness'); nbResetBook(ctx);
      const dist = nbMod.stopDistanceOf(624), o = await nbOpenLong(ctx, now, S, { long: true, adr: 624, fill: 27780 });
      assert.equal(ctx.fake.getPosition(S.mnqBare), 2, 'opened 2 MNQ');
      const st = ctx.fake.workingStops('SELL', S.mnqBare);
      assert.equal(st.length, 1, 'one broker stop'); assert.equal(Number(st[0].quantity), 2, 'the stop covers both contracts'); assert.equal(st[0].price1, 27780 - dist, 'stop from the fill');
      inv(ctx.fake);
      await query(`UPDATE active_setups SET expires_at = (NOW() AT TIME ZONE 'America/New_York') - interval '30 seconds' WHERE id = $1`, [o.id]);
      ctx.fake.lastPrices.set(S.mnqBare, 27800);
      await nbToday([o.id]); await nbMod.syncExits({ sweepFn: () => {} });
      await sweepMod.sweepExits(ctx.fake); await ctx.settle(300);
      assert.equal(ctx.fake.getPosition(S.mnqBare), 0, 'flattened both'); assert.equal(ctx.fake.workingStops(undefined, S.mnqBare).length, 0, 'no stop left'); inv(ctx.fake);
    });
  } finally { pinSize.SEAT_FIXED_QTY.enabled = false; }
});

console.log(`\n${passed} passed, ${failed} failed${failed ? ': ' + failures.join('; ') : ''}`);
process.exit(failed ? 1 : 0);
