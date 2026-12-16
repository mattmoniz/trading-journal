// Owns the ONE long-lived DtcClient instance for this server process. Every consumer
// (routes, the order sweep, the dashboard) reads through this module's getClient()/
// getStatus() rather than constructing its own DtcClient -- a second independent
// connection would mean two different ClientOrderID sequences and two different views
// of "is this order live," which this app's whole design assumes never happens.
//
// Host/port/credentials are read from env vars here (DTC_HOST/DTC_PORT/DTC_USERNAME/
// DTC_PASSWORD/DTC_TRADE_ACCOUNT), matching this build's standing "keep it nimble, it
// might get moved" requirement (docs/OPEN_THREADS.md, 2026-09-28) -- never hardcoded.
// If DTC_HOST isn't set, this module simply never connects (getStatus() reports
// 'NOT_CONFIGURED') -- the rest of the app must keep working with Sierra Chart wiring
// absent entirely, same as before this build existed.

import { DtcClient } from './dtcClient.js';
import { killSwitch } from './orderEligibility.js';
import { handleOrderUpdate, runReconciliation, extractPositionForSymbol, getBrokerSnapshot } from './reconciliation.js';
import { resolveMnqFrontMonthSymbolFromEnv, resolveMesFrontMonthSymbolFromEnv, resolveMgcSymbolsAnyFromEnv, liveQuarterlyOrderSymbols, liveM2kOrderSymbols, resolveM2kFrontMonthSymbolFromEnv } from './contractSymbol.js';
import { knownMclSymbols, unlistedPositions } from './mclSymbols.js';

// MGC (gold, 2026-12-13): the contract month comes from gold's own prep file (scratch/gold_crude/live/<date>.json), which exists only on a trading day after 07:30 ET. Until then the resolver
// throws, and that must NEVER break the connection, the multiplier warm-up, the position sample or a reconciliation: gold is simply left out. Returns the order symbol or null.
// 2026-12-14: the gold auction seat (05:25 ET) has its own contract file; mgcSymbolsAny() = every MGC order symbol known for the date (month seat's prep file and the auction seat's file), [] when neither exists.
function mgcSymbolsAny(dateStr) {
  return resolveMgcSymbolsAnyFromEnv(dateStr).map((r) => r.orderSymbol);
}
import { query } from '../../db.js';
import { getPriceMultiplier } from './priceMultiplier.js';
import { runProtectionSweep } from './protection.js';
import { sendAlert } from '../alertNotifier.js';
import { runBootSelfTest, markBootSelfTestCrashed, bootSelfTestAllowsRearm } from './bootSelfTest.js';
import { readRearmHold, rearmBlockReason } from './rearmHold.js';
import { getFeedContractHealth } from '../feedContractHealth.js';

let client = null;
let lastReconciliationReport = null;
let rearmSuppressedLogged = false; // log the self-test suppression once per boot, not on every reconcile
let lastRearmBlock = null;        // why the automatic re-arm is waiting right now (rearmHold.js), or null; shown by getStatus() and the summary
let lastRearmBlockLogged = '';    // log a hold once per distinct reason, not on every reconcile
// Resolve to `fallback` after `ms`: the feed check reads the DB and lists the Sierra folder (a /mnt/c path), and neither may stall a reconciliation pass.
const withTimeout = (p, ms, fallback) => new Promise((resolve) => { const tm = setTimeout(() => resolve(fallback), ms); p.then((v) => { clearTimeout(tm); resolve(v); }, () => { clearTimeout(tm); resolve(fallback); }); });
const FEED_READ_TIMEOUT_MS = 5000;
let lastInvariantCheck = null;
let reconnectTimer = null;
let periodicReconcileTimer = null;
let bootHaltDone = false;

const RECONNECT_DELAY_MS = 10000;
// Periodic reconciliation backstop (docs/OPEN_THREADS.md's 2026-09-29 "Item 1" spec) --
// covers a quiet night with zero real order activity at all, where the event-driven
// (terminal-transition-triggered) path below would otherwise never fire.
const PERIODIC_RECONCILE_MS = 15 * 60 * 1000;

// Position sampler (2026-10-18, user-approved): the app only read the broker's position on order events and
// every 15 min, so Friday's silent close was only bracketed to an 86-second window. This asks for POSITIONS
// ONLY every 15s (never open orders -- those replies would be replayed through handleOrderUpdate() and
// appended to the order-message log every tick) and writes a reconciliation-log row only when the net
// CHANGES, so the log stays small while the time a position changed is known to ~15s. It never halts,
// places, or cancels anything; brokerPnlResolver.js reads these rows as extra broker readings.
const POSITION_SAMPLE_MS = 15 * 1000;
let positionSampleTimer = null;
let lastSampledNet;

// Protection sweep (Fable audit F01/F04/F05, 2026-11-10): every open filled entry must have a working broker-side stop. The stop used to be
// placed only inside the fill handler, so a missed fill message, a rejected exit or a failed submit left a position unprotected until a human
// noticed (2026-11-09: ~15 min). 20 s is well under the 60 s flatten deadline in protection.js; the sweep is one indexed query when nothing is open.
const PROTECTION_SWEEP_MS = 20 * 1000;
let protectionSweepTimer = null;
let protectionSweepRunning = false;
async function protectionSweepTick() {
  if (protectionSweepRunning || !client || !client.isLive()) return;
  protectionSweepRunning = true;
  try {
    const r = await runProtectionSweep(client, { killSwitch, sendAlert });
    const acted = (r.results || []).filter((x) => !String(x.action).startsWith('NOOP'));
    if (acted.length) console.log('[sierraChart.connectionManager] protection sweep acted:', JSON.stringify(acted));
  } catch (err) { console.error('[sierraChart.connectionManager] protection sweep failed:', err.message); }
  finally { protectionSweepRunning = false; }
}
function stopProtectionSweep() { if (protectionSweepTimer) { clearInterval(protectionSweepTimer); protectionSweepTimer = null; } }

// Prevention (2026-10-19): learn each contract's price multiplier BEFORE the first fill needs it. A lookup that
// first happens at fill time can time out and leave that fill unpriced (the 2026-10-18 roll incident). Warms the
// current front month and the next quarterly (so a roll never starts cold). Runs every sampler tick: a cached
// answer costs nothing, a failed one is retried by getPriceMultiplier()'s own short retry window.
async function warmPriceMultipliers(today) {
  const ahead = new Date(`${today}T12:00:00Z`); ahead.setUTCDate(ahead.getUTCDate() + 21);
  const aheadStr = ahead.toISOString().slice(0, 10);
  const symbols = new Set([
    resolveMnqFrontMonthSymbolFromEnv(today).orderSymbol,
    resolveMnqFrontMonthSymbolFromEnv(aheadStr).orderSymbol,
    resolveMesFrontMonthSymbolFromEnv(today).orderSymbol,
    resolveMesFrontMonthSymbolFromEnv(aheadStr).orderSymbol,
  ]);
  // M2K (2026-12-15, register row 593): the Russell micro's multiplier is known before the 08:35 fill -- ONLY while the payrolls M2K leg can order
  // (review 2026-12-15: the user started the seat with MNQ and MES only, the M2K symbol is unconfirmed on Sim1, and a failing lookup is retried every sampler tick).
  if (String(process.env.PAYROLLS_AM_M2K_ORDERS ?? 'false').toLowerCase() === 'true') { symbols.add(resolveM2kFrontMonthSymbolFromEnv(today).orderSymbol); symbols.add(resolveM2kFrontMonthSymbolFromEnv(aheadStr).orderSymbol); }
  for (const d of [today, aheadStr]) for (const g of mgcSymbolsAny(d)) symbols.add(g);   // gold: today's prepared contract (a prep file for a future day does not exist yet)
  for (const m of await knownMclSymbols()) symbols.add(m);   // crude (2026-12-14): the Wednesday-keyed file and any MCL order row, so the multiplier is known before the 18:05 fill and the 10:25 exit
  for (const sym of symbols) {
    const had = await getPriceMultiplier(client, sym).catch(() => null);
    if (had == null && !warnedWarmFailure.has(sym)) {
      warnedWarmFailure.add(sym);
      console.error(`[sierraChart.connectionManager] could not learn the price multiplier for ${sym} yet -- will keep retrying; fills on it would be stored unpriced until it is known (fillPriceRepair.js fixes them afterwards).`);
    } else if (had != null) warnedWarmFailure.delete(sym);
  }
}
const warnedWarmFailure = new Set();
const lastSampledNetBySymbol = new Map();
// 2026-12-14 (crude seat, design 9.3): a broker position in a symbol the app does not list (not MNQ / MES / MGC / MCL as known) is raised, never silently ignored. Kept for the health card.
let lastUnlistedPositions = { at: null, rows: [] };
const unlistedAlerted = new Map();
export function getUnlistedPositions() { return lastUnlistedPositions; }

async function samplePosition() {
  if (!client || !client.isLive()) return;
  try {
    const todayQ = await query(`SELECT CURRENT_DATE::text as today`);
    const today = todayQ.rows[0].today;
    await warmPriceMultipliers(today).catch((e) => console.error('[sierraChart.connectionManager] multiplier warm-up failed:', e.message));
    // 2026-12-14: session-date contracts (orders switch at the 18:00 open on roll eve); `live.all` also carries the calendar day's when they differ.
    const live = liveQuarterlyOrderSymbols();
    const mnqSymbol = live.mnq;
    const mesSymbol = live.mes;
    // Through getBrokerSnapshot() so it is serialized with every other snapshot (2026-10-19, DeepSeek review L3): a private listener could
    // capture a reply meant for an overlapping request and misread another account's flat as this one's.
    const snap = await getBrokerSnapshot(client, { collectWindowMs: 1500 });
    if (snap.failed) return;
    const positionMessages = snap.positionMessages;
    // broker_net = the MNQ position summed over every live MNQ contract (review fix 2026-12-14: at the switch the session symbol's net is 0 while a
    // position may still sit in the old contract; brokerPnlResolver reads this column as 'the MNQ position'). Null only if no MNQ symbol answered.
    const mnqNets = live.mnqAll.map((sym) => extractPositionForSymbol(positionMessages, sym, client.tradeAccount)).filter((x) => x != null);
    const net = mnqNets.length ? mnqNets.reduce((a, b) => a + b, 0) : null;
    if (net != null && net !== lastSampledNet) {
      lastSampledNet = net;
      await query(`INSERT INTO sierra_chart_reconciliation_log (trigger, report, broker_net) VALUES ('POSITION_SAMPLE', '{}'::jsonb, $1)`, [net]);
    }
    const mesNet = extractPositionForSymbol(positionMessages, mesSymbol, client.tradeAccount);
    if (mesNet != null && mesNet !== lastSampledNetBySymbol.get(mesSymbol)) {
      lastSampledNetBySymbol.set(mesSymbol, mesNet);
      // broker_net stays NULL (2026-12-08 J268): brokerPnlResolver's gatherEvidence / estimateFlatCloseRange read that column as the MNQ position.
      await query(`INSERT INTO sierra_chart_reconciliation_log (trigger, report, broker_net) VALUES ('POSITION_SAMPLE', $1::jsonb, NULL)`, [JSON.stringify({ symbol: mesSymbol, brokerNet: mesNet })]);
    }
    // For a week after a switch: also sample the OLD MES contract, jsonb form like MES (old MNQ is already summed into broker_net above).
    for (const extra of live.all.filter((x) => x !== mnqSymbol && x !== mesSymbol && !x.startsWith('MNQ'))) {
      const xNet = extractPositionForSymbol(positionMessages, extra, client.tradeAccount);
      if (xNet != null && xNet !== lastSampledNetBySymbol.get(extra)) {
        lastSampledNetBySymbol.set(extra, xNet);
        await query(`INSERT INTO sierra_chart_reconciliation_log (trigger, report, broker_net) VALUES ('POSITION_SAMPLE', $1::jsonb, NULL)`, [JSON.stringify({ symbol: extra, brokerNet: xNet })]);
      }
    }
    const m2kList = liveM2kOrderSymbols();   // M2K (2026-12-15, register row 593): sampled in the jsonb form like MES, and part of the known list below so an M2K position is never an 'unlisted' one
    for (const m2kSym of m2kList) {
      const m2kNet = extractPositionForSymbol(positionMessages, m2kSym, client.tradeAccount);
      if (m2kNet != null && m2kNet !== lastSampledNetBySymbol.get(m2kSym)) {
        lastSampledNetBySymbol.set(m2kSym, m2kNet);
        await query(`INSERT INTO sierra_chart_reconciliation_log (trigger, report, broker_net) VALUES ('POSITION_SAMPLE', $1::jsonb, NULL)`, [JSON.stringify({ symbol: m2kSym, brokerNet: m2kNet })]);   // broker_net stays NULL: read as the MNQ position elsewhere
      }
    }
    const mclList = await knownMclSymbols();   // crude (2026-12-14, design 9.3): files of the calendar AND session date plus every MCL order row's symbol, so a position held past midnight is listed
    for (const mclSym of mclList) {
      const mclNet = extractPositionForSymbol(positionMessages, mclSym, client.tradeAccount);
      if (mclNet != null && mclNet !== lastSampledNetBySymbol.get(mclSym)) {
        lastSampledNetBySymbol.set(mclSym, mclNet);
        await query(`INSERT INTO sierra_chart_reconciliation_log (trigger, report, broker_net) VALUES ('POSITION_SAMPLE', $1::jsonb, NULL)`, [JSON.stringify({ symbol: mclSym, brokerNet: mclNet })]);   // broker_net stays NULL: read as the MNQ position elsewhere
      }
    }
    try {   // a position in ANY symbol this list does not know: alarm (rate-limited per symbol, 10 min), never silently ignored
      const known = [...live.all, ...m2kList, ...mgcSymbolsAny(today), ...mclList];
      const unl = unlistedPositions(positionMessages, known, client.tradeAccount);
      lastUnlistedPositions = { at: new Date().toISOString(), rows: unl };
      for (const u of unl) {
        if (Date.now() - (unlistedAlerted.get(u.symbol) ?? 0) < 10 * 60 * 1000) continue;
        unlistedAlerted.set(u.symbol, Date.now());
        console.error(`[sierraChart.connectionManager] UNLISTED BROKER POSITION ${u.symbol} qty ${u.quantity}: not in the reconciled symbol list`);
        await sendAlert('Unlisted broker position', `${u.symbol} qty ${u.quantity} is not in the reconciliation symbol list (MNQ / MES / M2K / MGC / MCL as known). Check Sierra.`).catch(() => {});
      }
    } catch (err) { console.error('[sierraChart.connectionManager] unlisted-position check failed:', err.message); }
    for (const mgcSym of mgcSymbolsAny(today)) {   // every known MGC symbol (month seat and auction seat files; usually the same month)
      const mgcNet = extractPositionForSymbol(positionMessages, mgcSym, client.tradeAccount);
      if (mgcNet != null && mgcNet !== lastSampledNetBySymbol.get(mgcSym)) {
        lastSampledNetBySymbol.set(mgcSym, mgcNet);
        // broker_net stays NULL like MES: that column is read as the MNQ position by brokerPnlResolver's gatherEvidence / estimateFlatCloseRange.
        await query(`INSERT INTO sierra_chart_reconciliation_log (trigger, report, broker_net) VALUES ('POSITION_SAMPLE', $1::jsonb, NULL)`, [JSON.stringify({ symbol: mgcSym, brokerNet: mgcNet })]);
      }
    }
  } catch (err) {
    console.error('[sierraChart.connectionManager] position sample failed:', err.message);
  }
}

function stopPositionSampler() {
  if (positionSampleTimer) { clearInterval(positionSampleTimer); positionSampleTimer = null; }
}

function buildClient() {
  const host = process.env.DTC_HOST;
  const port = process.env.DTC_PORT ? parseInt(process.env.DTC_PORT, 10) : null;
  if (!host || !port) return null;
  return new DtcClient({
    host, port,
    username: process.env.DTC_USERNAME || '',
    password: process.env.DTC_PASSWORD || '',
    tradeAccount: process.env.DTC_TRADE_ACCOUNT || '',
    clientName: 'trading-journal-server',
  });
}

/**
 * Call once at server startup. Forces the kill switch to HALTED unconditionally
 * (fail-closed-on-restart guarantee -- see killSwitch.js) BEFORE attempting to connect,
 * so a crash/restart can never silently resume armed state regardless of connection
 * timing. If DTC_HOST/DTC_PORT aren't set, this is a no-op beyond the halt (no
 * connection attempted) -- Sierra Chart wiring is entirely optional infrastructure.
 */
export async function startConnectionManager() {
  killSwitch.forceHaltOnBoot('process restart (fail-closed default)');
  bootHaltDone = true;
  // G0 boot self-test (2026-11-02): runs to completion BEFORE the first connect/reconcile, because that reconcile is what can
  // auto-rearm. A failure or a throw leaves no passing result, and maybeAutoRearmAfterReconcile() fails closed on that.
  await runBootSelfTest().catch((err) => markBootSelfTestCrashed(err).catch((e2) => console.error('[BOOT_SELFTEST_FAILED] could not record the crash:', e2.message)));
  await connectOnce();
}

/**
 * Auto-rearm-on-simulation, upgraded 2026-10-11 to also gate on a clean post-reconnect
 * reconciliation (matches docs/DTC_AUTO_REARM_ON_BOOT_SPEC.md's original 2026-10-08 design),
 * then upgraded AGAIN 2026-10-13 (user directive: "permanently armed until otherwise stated
 * ... too many variables in the air ... trading simulation money") to also clear a MID-SESSION
 * halt, not just a boot-time one -- previously this only ever re-armed after the one specific
 * 'system-boot' halt reason, deliberately leaving any OTHER halt (a real-looking mismatch found
 * while live) requiring a manual re-arm. That distinction mattered less once
 * checkPositionInvariant() (reconciliation.js) gained its own retry-before-halt fix the same
 * day -- the halts THIS function now also auto-clears already survived one fresh recheck before
 * ever halting in the first place, so by the time this function gets a chance to look again,
 * it's checking a genuinely independent, later snapshot, not just retrying the same race twice.
 * Two independent gates, both still required:
 *  1. SCOPE: DTC_AUTO_REARM_SAFE=true, an explicit per-profile opt-in flag
 *     (config/dtc-accounts/*.env) -- not an inference from the account name/number. A future
 *     real-money profile must not carry this flag, same standing rule as before.
 *  2. HEALTH: only re-arms once a FRESH reconciliation (whatever trigger: LOGON, PERIODIC,
 *     TERMINAL_TRANSITION -- see every triggerReconciliation() call site below) comes back
 *     clean. No longer restricted to haltedBy==='system-boot' -- ANY halt reason clears once a
 *     fresh check confirms the broker and this app's own records agree again. The halt event
 *     itself stays fully visible either way (haltedReason/haltedAt/haltedBy are never erased,
 *     only armed/haltedAt update on a successful auto-rearm) -- this removes the requirement to
 *     manually re-arm, not the visibility into what tripped and when.
 */
function maybeAutoRearmAfterReconcile(feed = null) {
  if (process.env.DTC_AUTO_REARM_SAFE !== 'true') return;
  const state = killSwitch.getState();
  if (state.armed) { lastRearmBlock = null; return; }
  // Auto re-arm hold (2026-12-14, rearmHold.js): a hold file in force, or a CONFIRMED bar-contract / order-contract mismatch, makes the automatic re-arm wait.
  // It halts nothing and the manual Arm button still arms. Checked before everything else so the reason is visible even when the self-test also suppresses.
  const block = rearmBlockReason({ hold: readRearmHold(), feed });
  if (block.blocked) {
    const nowIso = new Date().toISOString();
    lastRearmBlock = { why: block.why, detail: block.detail, since: lastRearmBlock?.detail === block.detail ? lastRearmBlock.since : nowIso, checkedAt: nowIso };
    if (lastRearmBlockLogged !== block.detail) { lastRearmBlockLogged = block.detail; console.log(`[sierraChart.connectionManager] auto-rearm WAITING (${block.why}): ${block.detail}`); }
    return;
  }
  lastRearmBlock = null; lastRearmBlockLogged = '';
  if (!bootSelfTestAllowsRearm()) {
    if (!rearmSuppressedLogged) { rearmSuppressedLogged = true; console.error('[sierraChart.connectionManager] auto-rearm SUPPRESSED: this boot\'s self-test did not pass (see live_attestations check boot_selftest). Arm manually after investigating.'); }
    return;
  }
  if (!lastReconciliationReport || !lastReconciliationReport.clean) return;
  // The open-orders report being clean is not enough: a position-invariant mismatch halts in the SAME pass, and with no resting orders the
  // report is clean, so the halt was undone immediately (2026-10-19, DeepSeek review C1). `checked:false` (no position message at all,
  // which is what a flat broker sends) is unknown, not a mismatch, and still allowed -- a failed snapshot already makes the report unclean.
  if (lastInvariantCheck && (lastInvariantCheck.match === false || lastInvariantCheck.otherAccountsMismatch === true)) return;
  const previousHaltReason = state.haltedReason;
  killSwitch.arm('auto-rearm-on-simulation-boot');
  console.log(`[sierraChart.connectionManager] DTC_AUTO_REARM_SAFE=true for trade account "${process.env.DTC_TRADE_ACCOUNT}" and a fresh reconciliation came back clean -- auto-armed (was halted: ${previousHaltReason || '(no reason recorded)'}).`);
}

// While the switch is halted by a SYSTEM check (a reconciliation / position-invariant mismatch, never the user's own Stop button) on a
// sim-safe profile, look again in 45 s instead of waiting for the next 15-minute periodic tick (2026-10-19: a benign snapshot-lag halt at
// 10:32:53 kept real entries off until 10:43:30). Logged as 'PERIODIC' (the trigger column is a CHECK list); a recheck that is still
// mismatched halts again and schedules the next one, a clean one re-arms through the existing maybeAutoRearmAfterReconcile() gate.
let haltRecheckTimer = null;
function scheduleHaltRecheckIfNeeded() {
  if (process.env.DTC_AUTO_REARM_SAFE !== 'true' || haltRecheckTimer) return;
  const st = killSwitch.getState();
  if (st.armed || st.haltedBy === 'user') return;
  // While the automatic re-arm is waiting on a hold or a contract mismatch (rearmHold.js) a clean recheck cannot re-arm, so the 45 s recheck would repeat forever
  // (a broker snapshot and two log rows each time). The 15-minute tick is enough until the wait ends.
  if (lastRearmBlock) return;
  haltRecheckTimer = setTimeout(() => { haltRecheckTimer = null; triggerReconciliation('PERIODIC'); }, 45 * 1000);
}

/**
 * The one place this module actually runs a reconciliation pass -- resolves today's
 * front-month symbol and delegates to reconciliation.js's runReconciliation() (which
 * owns the single broker snapshot, the single-flight guard, persistence, and the
 * unknownToApp halt). Updates the module-level `lastReconciliationReport`/
 * `lastInvariantCheck` the dashboard reads via getStatus() -- same two variables as
 * before this build, just now also written from 3 more triggers than just logon.
 */
async function triggerReconciliation(trigger) {
  if (!client || !client.isLive()) return; // nothing to check against without a live connection
  try {
    const todayQ = await query(`SELECT CURRENT_DATE::text as today`);
    const today = todayQ.rows[0].today;
    // 2026-12-14: session-date MNQ / MES contracts plus, on roll eve 18:00-24:00, the calendar day's (a position opened before the switch stays visible).
    const live = liveQuarterlyOrderSymbols();
    const result = await runReconciliation(client, killSwitch, [...live.all, ...liveM2kOrderSymbols(), ...mgcSymbolsAny(today), ...(await knownMclSymbols())], trigger);   // crude (2026-12-14): the MCL symbols too, else an overnight MCL position is an unknown broker position (hr-069)   // [] until a gold prep file (month seat 07:30 ET, auction seat 05:25 ET) exists
    lastReconciliationReport = result.reconciliationReport;
    lastInvariantCheck = result.invariantCheck;
    if (!result.reconciliationReport.clean) {
      console.error(`[sierraChart.connectionManager] RECONCILIATION MISMATCH (${trigger}):`, JSON.stringify(result.reconciliationReport));
    }
    // Called from EVERY trigger (2026-10-13), not just LOGON -- a mid-session halt now gets
    // a chance to auto-clear on the very next TERMINAL_TRANSITION (an order reaching a real
    // terminal state, so typically within seconds of real activity) or PERIODIC tick, not
    // just on the next full reconnect. See this function's own header for the full reasoning
    // and the DTC_AUTO_REARM_SAFE scope gate that still fully applies here.
    // The bar-feed contract check is read here (async, cached 60 s, alarm-only code): only on a sim-safe profile, only while disarmed, at most 5 s.
    // An error, a timeout or no reading is passed as null = not a block (only a CONFIRMED mismatch makes the re-arm wait).
    const feed = (process.env.DTC_AUTO_REARM_SAFE === 'true' && !killSwitch.isArmed()) ? await withTimeout(getFeedContractHealth(), FEED_READ_TIMEOUT_MS, null) : null;
    maybeAutoRearmAfterReconcile(feed);
    scheduleHaltRecheckIfNeeded();
    // After the app closed out a trade the broker had already closed, re-check right away so app and broker
    // are seen agreeing and the existing sim auto-rearm gate can act within seconds, not on the next tick.
    // One follow-up only (never chains from itself).
    if (result.silentCloseResult?.attempted && trigger !== 'POST_SILENT_CLOSE') {
      setTimeout(() => triggerReconciliation('POST_SILENT_CLOSE'), 2000);
    }
  } catch (err) {
    console.error(`[sierraChart.connectionManager] runReconciliation (${trigger}) failed:`, err);
  }
}

function stopPeriodicReconcile() {
  if (periodicReconcileTimer) { clearInterval(periodicReconcileTimer); periodicReconcileTimer = null; }
}

async function connectOnce() {
  const c = buildClient();
  if (!c) { console.log('[sierraChart.connectionManager] DTC_HOST/DTC_PORT not set -- Sierra Chart connection not attempted.'); return; }
  // 2026-10-19: the default order path sends the LOGON account on the wire regardless of the per-session label (submitAndRecord never forwards
  // tradeAccount), so a different DTC_GLOBEX_TRADE_ACCOUNT makes the recorded account fictional and breaks account-scoped exits/invariants
  // (the 2026-10-18 stranded short). Say so loudly at boot; applyOrderUpdate also flags any live mismatch.
  if (process.env.DTC_GLOBEX_TRADE_ACCOUNT && process.env.DTC_GLOBEX_TRADE_ACCOUNT !== process.env.DTC_TRADE_ACCOUNT) {
    console.error(`[sierraChart.connectionManager] WARNING: DTC_GLOBEX_TRADE_ACCOUNT (${process.env.DTC_GLOBEX_TRADE_ACCOUNT}) != DTC_TRADE_ACCOUNT (${process.env.DTC_TRADE_ACCOUNT}) but orders are always sent under the logon account -- Globex-session order rows will carry a label the broker does not honor. Set them equal unless per-order account routing has been implemented and verified.`);
  }
  client = c;
  client.on('error', (err) => console.error('[sierraChart.connectionManager] DTC error:', err.message));
  // handleOrderUpdate() returns whether this update just applied a REAL terminal-state
  // transition (newly FILLED, or newly CANCELED/REJECTED) -- that's the event-driven
  // reconciliation trigger (docs/OPEN_THREADS.md's 2026-09-29 "Item 1"), deliberately NOT
  // firing on every message (an ordinary working-state update shouldn't trigger a full
  // broker round trip).
  client.on('orderUpdate', (msg) => {
    handleOrderUpdate(msg, client)
      .then((becameTerminal) => { if (becameTerminal) triggerReconciliation('TERMINAL_TRANSITION'); })
      .catch((err) => console.error('[sierraChart.connectionManager] handleOrderUpdate failed:', err));
  });
  client.on('disconnected', (reason) => {
    console.error(`[sierraChart.connectionManager] disconnected: ${reason} -- reconnecting in ${RECONNECT_DELAY_MS / 1000}s`);
    stopPeriodicReconcile();
    stopPositionSampler();
    stopProtectionSweep();
    scheduleReconnect();
  });
  client.on('logon', async (msg) => {
    if (msg.Result !== 1) { console.error('[sierraChart.connectionManager] logon failed:', msg.ResultText); return; }
    console.log(`[sierraChart.connectionManager] logged on. Service=${msg.Service || '(none)'}`);
    // Reconcile against the broker's own truth every time a connection is (re)established
    // -- closes the "must reconcile on restart, not assume flat" gap (docs/OPEN_THREADS.md).
    // Also fail-closed halts on a position-invariant mismatch (see reconciliation.js's
    // header), and the auto-rearm check (see that function's own header) -- all 3 folded
    // into the one triggerReconciliation() call below, same as every other trigger.
    await triggerReconciliation('LOGON');
    // Periodic backstop for a quiet night with zero real order activity at all -- restart
    // it fresh on every (re)logon so a reconnect never ends up with two overlapping timers.
    stopPeriodicReconcile();
    periodicReconcileTimer = setInterval(() => triggerReconciliation('PERIODIC'), PERIODIC_RECONCILE_MS);
    stopPositionSampler();
    lastSampledNet = undefined;
    positionSampleTimer = setInterval(samplePosition, POSITION_SAMPLE_MS);
    // After the logon reconcile (so the broker's state was just compared), repair any unprotected position at once, then keep sweeping.
    stopProtectionSweep();
    protectionSweepTick();
    protectionSweepTimer = setInterval(protectionSweepTick, PROTECTION_SWEEP_MS);
  });
  try { await client.connect(); }
  catch (err) { console.error('[sierraChart.connectionManager] connect failed:', err.message); scheduleReconnect(); }
}

function scheduleReconnect() {
  if (reconnectTimer) return;
  reconnectTimer = setTimeout(() => { reconnectTimer = null; connectOnce(); }, RECONNECT_DELAY_MS);
}

/** The shared client, or null if never configured/connected. Callers must check isLive(). */
export function getClient() { return client; }

export function getStatus() {
  if (!bootHaltDone) return { configured: false, state: 'NOT_STARTED' };
  if (!client) return { configured: !!process.env.DTC_HOST, state: 'NOT_CONFIGURED' };
  return {
    configured: true,
    state: client.isLive() ? 'LIVE' : client.isLoggedOn ? 'LOGGED_ON_STALE' : client.isConnected ? 'CONNECTED_NOT_LOGGED_ON' : 'DISCONNECTED',
    connectionHealth: client.getConnectionHealth(),
    service: client.lastKnownService,
    tradeAccount: client.tradeAccount,
    lastReconciliationReport,
    lastInvariantCheck,
    killSwitch: killSwitch.getState(),
    rearmWaiting: killSwitch.isArmed() ? null : lastRearmBlock,
  };
}
