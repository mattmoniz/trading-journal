// BREAK_RUN_ON_LONG / _SHORT and BREAK_RUN_IB_LONG / _SHORT on Sim1 (2026-12-05, user: "Yea lets build it for sim 1"; register rows 325 and 328,
// docs/BREAK_RUN_SIM1_DESIGN_20261205.md). The cash-hours break trade that held on 2010-2016 (look 941) as REAL orders on the SIMULATED account.
// Zero new order-submission or flatten code: this service (1) finds the first break of the overnight range and of the first hour's range on completed one-minute
// bars and writes ONE event row per range per session (break_run_events: the live record, every state, no outcome) and (2) turns a fresh break into ONE ordinary
// active_setups row. orderSweep.js places the MARKET entry (BREAK_RUN_ is in MARKET_ENTRY_PREFIXES and COLLAR_EXEMPT_PREFIXES), reconciliation.js places the broker
// STOP after the fill, resolveSetups.js walks stop / target / the 16:00 timeout on bars (the QUIET_WAKEUP_ / STRONG_OPEN_ branch) and sweepExits() flattens.
//
// The trade (the tested one, scripts/edge_plan/range_traverse.py events + globex_break_run.py trades):
//   ON = high / low of 18:00-09:29 (at least 300 bars), watched from 09:30.  IB = high / low of 09:30-10:29 (all 60 bars), watched from 10:30.
//   Break = the first bar that trades a tick beyond an edge while the prior close was inside; before 15:00; a bar that does two things at once is not used.
//   Entry = the next bar's open, WITH the break. D = entry back to the far edge. Target = D beyond the entry, stop = 0.25 x D, both moved away from the entry to
//   the tick grid. Out at the close of the 15:59 bar (expires_at 16:00:00). The target is NOT a resting order: the resolver sees the touch on one-minute bars.
// The opening dead zone (09:30-09:34) is NOT applied: 749 of the 2,031 overnight-range breaks of 2016-2025 entered before 09:35 and are part of the tested trade.
//
// NOT the judged record: Sim1 fills are for seeing the trade. The judgment is the paper log through the frozen research functions (register row 328).
// A bar counts as complete once a later bar has arrived (or completeGraceSec after its minute ended), so a slow feed delays a fire, it does not invent one.
// The tested entry is the NEXT bar's open. The app's bar feed shows a minute only after it has ended (measured 2026-12-07: a finished minute arrives about 10 s
// later and the forming minute is never visible), so the entry bar itself cannot be seen inside maxAgeSec. Since 2026-12-07 (user: "Do the sim1 break trade fix";
// OPEN_DECISION break_run_sim1_no_order_feed_one_minute_late_20261207) an ORDER is therefore also sent when the BREAK bar has arrived and is complete and the
// entry bar has not (px_from BREAK_CLOSE, orderOnBreakBar): a MARKET order about 20 s after the tested entry, with stop and target measured from the break
// bar's close. The freshness rule is unchanged (SKIPPED_LATE past maxAgeSec). On a feed that shows the forming minute the entry bar arrives first and the
// original path (px_from NEXT_OPEN) runs as before. A range is final once the FEED has moved past its end (or rangeGraceSec by the clock), so a feed a few
// seconds behind cannot write a permanent THIN_NIGHT / IB_INCOMPLETE / NO_BREAK reading.
// Known differences from the research frame, accepted: thin-front sessions are not known live; a session whose bars carry two contracts is skipped
// (MIXED_CONTRACT); a holiday or half day on the market calendar is recorded as SHORT_SESSION and never traded (the tested sessions have a full cash session).
//
// Safety: fresh breaks only (maxAgeSec from the entry bar's start); the price must agree with the app's own latest bar; the kill switch must be armed; simulated
// profile only (isOrderEligible refuses it too); every skip leaves a SHADOW row (GUARD_ reason; cv-125 / cv-127) so the fire stays on record. The service pauses
// ITSELF for the day (no new entries; exits keep being managed) on a generic resolution, an unflattened resolved row or an opposite-direction pair.
// PRIOR-CLOSE FILTER on LONGS (2026-12-08, user: "Ok go"; register row 391, look 1058, docs/LONG_BREAKS_PRIOR_CLOSE_VAULT_PREREG_20261208.md): a LONG break is not
// ordered when its broken high sits at most longMinAbovePriorClose x ADR20 above the prior trade date's last close (2010-2016: -24.05 vs +66.49 a trade; 2016-2025:
// -6.48 vs +53.87). The cut-off is the tested one (the lowest third of 2016-2025, frozen before the 2010-2016 look); ADR20 = the mean full-session high-low of the 20
// trade dates before (quiet_wakeup.adr20). A trade date runs 18:00-16:59 ET. Fail-closed: no reading (fewer than 20 days, the prior day on another contract) = no
// long order. Shorts are unchanged. Every skip keeps its SHADOW row (GUARD_SKIPPED_PRIOR_CLOSE / GUARD_SKIPPED_NO_PRIOR_CLOSE). longPriorCloseFilter false + a restart: off.
// All timestamps are naive ET strings from the database.
import { query } from '../db.js';
import { computeFireTags, FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass, BREAK_RUN_PREFIX } from '../config/setupTypes.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from './setupEligibility.js';
import { createStrategyService, guardShadowSql, isBusyAcrossFamilies, requestImmediateSweep as coreImmediateSweep } from './strategyOrderCore.js';
import { isShortSession } from './marketCalendar.js';
import { etClock, isSimProfile } from './openHalfHourOrders.js';
import { cacheGet, cacheSet } from '../lib/cache.js';

// enabled = the kill switch of this service (false + a restart: no new entries; open rows keep being managed; breaks are still recorded). maxAgeSec: a break whose
// entry bar started more than this long ago is not entered. minutes are of the ET day: the watch runs 09:30 (ON) / 10:30 (IB) to the 15:00 cutoff.
// 2026-12-12 user go (prop-mirror Sim1): BREAK_RUN / BREAK_RETEST paused on Sim1 (enabled: false); open rows keep being managed, no new entries.
// 2026-12-17 user ('Yes, put it back on Sim trading only after down weeks'): enabled again with downWeekOnly (register rows 342 / 644 / 647 / 648 / 649).
// DOWN-WEEK ONLY: a break is ordered only when the prior ISO week (4+ trade dates) closed lower, same-contract close to close (a roll day counts its own
// session), exactly break_down_week_vault.week_flag. 2016-25: +$32.58 a trade after a down week vs +$8.02 after an up week; 2010-16 the same direction, p 0.12
// (row 644, NOT CONFIRMED); the reason (cash days run more one-way after a down week) CONFIRMED on 2010-16 (row 647). No shape of the down week beats plain
// 'down week' (row 648, family p 0.78). Fail-closed: no reading = SKIPPED_NO_WEEK; an up week = SKIPPED_UP_WEEK; both keep their SHADOW row (GUARD_ reason),
// so the up-week trades stay on record. downWeekOnly false + a restart: every week again.
// ONE MNQ POSITION (2026-12-17, user: 'Fine switch it to one position rule'; rows 579 / 650): like every other equity seat since 12-14, a break is not ordered while Sim1
// holds ANY MNQ position, either side (SKIPPED_BUSY), and the retest add-on (a second MNQ) is logged SHADOW GUARD_SKIPPED_ONE_POSITION instead of resting.
// allowSameDirectionStack true + a restart: the old same-side stacking.
export const BREAK_RUN_ORDERS = { enabled: true, downWeekOnly: true, allowSameDirectionStack: false, stackOntoWinners: true, pollMs: 2000, root: 'NQ', maxAgeSec: 30, completeGraceSec: 20, rangeGraceSec: 300, stopFrac: 0.25, minWidth: 1.0, minNightBars: 300, ibBars: 60,
  cashOpenMin: 570, ibEndMin: 630, cutoffMin: 900, exitHms: '16:00:00', lastCloseMaxAgeMin: 5, maxPriceGapFrac: 0.5, immediateSweep: true,
  orderOnBreakBar: true, retestAddOn: true, longPriorCloseFilter: true, longMinAbovePriorClose: 0.16829074858764467, adrDays: 20,
  runupLookbackMin: 30, runupWindowBreaks: 250, runupMinPriorBreaks: 100, runupQuantile: 2 / 3, runupHistoryDays: 320 };   // row 391: the frozen 2016-2025 lowest-third cut-off (power.json q1)   // false + a restart: back to 'an order needs the entry bar' (every break on the after-the-minute feed is then logged, not ordered)
export const T1_LABEL = 'WITH THE BREAK: target = range distance, stop 1/4, out 16:00 (breakRunOrders.js)';
// retestAddOn (2026-12-08, user: option 1, the ADD-ON; docs/BREAK_RETEST_SIM1_DESIGN_20261208.md): on every LONG break, beside the market entry, a BREAK_RETEST_<ON|IB>_LONG row:
// a LIMIT buy one tick through the broken high, resting 30 minutes from the entry bar's start (breakRetest.js resolves it), its own stop / target from the limit price.
// It takes break and run's decision unchanged (ordered when the market trade is ordered, the same SHADOW reason when it is skipped). false + a restart: no retest rows.
export const RETEST_T1_LABEL = 'RETEST ADD-ON: limit 1 tick through the high, 30 min; target = range, stop 1/4, out 16:00';   // t1_label is VARCHAR(100) (cv-071)
export const retestTypeOf = (kind) => `BREAK_RETEST_${kind}_LONG`;
export const TICK = 0.25;
export const RANGE_KINDS = ['ON', 'IB'];
export const setupTypeOf = (kind, dir) => `${BREAK_RUN_PREFIX}${kind}_${Number(dir) === 1 ? 'LONG' : 'SHORT'}`;
const TYPE_LIKE = 'BREAK\\_RUN\\_%';
const FAMILY_LIKE = 'BREAK\\_R%';   // 2026-12-08: BREAK_RUN_ + BREAK_RETEST_ (the add-on) for the reconcile checks

const tsSec = (ts) => Date.UTC(+ts.slice(0, 4), +ts.slice(5, 7) - 1, +ts.slice(8, 10), +ts.slice(11, 13), +ts.slice(14, 16), +(ts.slice(17, 19) || 0)) / 1000;
const minOf = (ts) => +ts.slice(11, 13) * 60 + +ts.slice(14, 16);
const hms = (min) => `${String(Math.floor(min / 60)).padStart(2, '0')}:${String(min % 60).padStart(2, '0')}:00`;
/** Pure: a naive 'YYYY-MM-DD HH:MM:SS' string plus whole minutes. */
export const addMin = (ts, n) => new Date((tsSec(ts) + 60 * n) * 1000).toISOString().slice(0, 19).replace('T', ' ');
/** Pure: a price moved to the tick grid, up or down (globex_break_run.grid). */
export const grid = (x, up) => { const k = x / TICK; return TICK * (up ? Math.ceil(k - 1e-9) : Math.floor(k + 1e-9)); };

/** Pure: the first bar that crosses an edge of [L, H]; pc = the prior bar's close (p0 before the first bar). Mirrors range_traverse.first_cross / plain_first:
 * a break (BO) needs the prior close inside, a re-entry (RE) needs it outside. Returns null, or { j, kind } with kind = ['BO' | 'RE', 'H' | 'L'], null when one bar does two. */
export function firstCross(bars, H, L, p0) {
  let pc = p0;
  for (let j = 0; j < bars.length; j++) {
    const b = bars[j], inside = pc >= L && pc <= H, hits = [];
    if (inside && b.high >= H + TICK) hits.push(['BO', 'H']);
    if (inside && b.low <= L - TICK) hits.push(['BO', 'L']);
    if (pc > H && b.low <= H - TICK) hits.push(['RE', 'H']);
    if (pc < L && b.high >= L + TICK) hits.push(['RE', 'L']);
    if (hits.length) return { j, kind: hits.length === 1 ? hits[0] : null };
    pc = b.close;
  }
  return null;
}

/** Pure: target and stop of the with-the-break trade from the entry reference (globex_break_run.trades): D = entry back to the far edge; null when D is not positive. */
export function geometry(entry, dir, H, L, cfg = BREAK_RUN_ORDERS) {
  const D = dir === 1 ? entry - L : H - entry;
  if (!(D > 0)) return null;
  return { dist: D, target: grid(entry + dir * D, dir === 1), stop: grid(entry - dir * cfg.stopFrac * D, dir !== 1) };
}

/** Pure: what the session's bars say for each range. bars = this session's one-minute bars in time order, prior day 18:00 up to now, the forming bar included
 * ({ ts, contract, open, high, low, close }). Returns { ON, IB }: null = nothing to record yet; otherwise { state, ... } where state OK is a break to trade and every
 * other state is a final no-trade reading (THIN_NIGHT, IB_INCOMPLETE, NARROW, MIXED_CONTRACT, TWO_AT_ONCE, RE_FIRST, NO_GEOMETRY, NO_BREAK). */
export function detectBreaks(bars, { tradeDate, nowEt, shortSession = false }, cfg = BREAK_RUN_ORDERS) {
  const out = { ON: null, IB: null };
  if (!Array.isArray(bars) || !bars.length) return out;
  const nowSec = tsSec(nowEt), last = bars[bars.length - 1], at = (min) => `${tradeDate} ${hms(min)}`;
  const isComplete = (b) => b.ts < last.ts || nowSec >= tsSec(b.ts) + 60 + cfg.completeGraceSec;         // a later bar has arrived, or the grace after its minute has passed
  const passed = (min) => last.ts >= at(min) || nowSec >= tsSec(at(min)) + cfg.rangeGraceSec;           // the feed has moved past the start of that minute (or, feed behind, the long clock grace)
  const cash = bars.filter((b) => b.ts >= at(cfg.cashOpenMin)), night = bars.filter((b) => b.ts < at(cfg.cashOpenMin));
  const mixed = new Set(bars.map((b) => b.contract)).size > 1;
  for (const kind of RANGE_KINDS) {
    const from = kind === 'ON' ? cfg.cashOpenMin : cfg.ibEndMin;
    if (!passed(from)) continue;                                                                          // the range is not final yet
    if (shortSession) { out[kind] = { state: 'SHORT_SESSION' }; continue; }                               // a holiday or half day: never in the tested sessions (they need a full cash session)
    const rng = kind === 'ON' ? night : cash.filter((b) => minOf(b.ts) < cfg.ibEndMin);
    if (mixed) { out[kind] = { state: 'MIXED_CONTRACT', n: rng.length }; continue; }
    if (kind === 'ON' ? rng.length < cfg.minNightBars : rng.length !== cfg.ibBars) { out[kind] = { state: kind === 'ON' ? 'THIN_NIGHT' : 'IB_INCOMPLETE', n: rng.length }; continue; }
    const H = Math.max(...rng.map((b) => b.high)), L = Math.min(...rng.map((b) => b.low));
    if (!(H - L >= cfg.minWidth)) { out[kind] = { state: 'NARROW', H, L, n: rng.length }; continue; }
    const w = cash.filter((b) => minOf(b.ts) >= from), wDone = w.filter((b) => isComplete(b) && minOf(b.ts) < cfg.cutoffMin);
    const p0 = rng[rng.length - 1].close, fc = firstCross(wDone, H, L, p0);
    if (!fc) { if (passed(cfg.cutoffMin) && w.filter((b) => minOf(b.ts) < cfg.cutoffMin).every(isComplete)) out[kind] = { state: 'NO_BREAK', H, L, n: rng.length }; continue; }
    const b = wDone[fc.j], base = { H, L, n: rng.length, breakTs: b.ts, contract: b.contract };
    if (!fc.kind) { out[kind] = { state: 'TWO_AT_ONCE', ...base }; continue; }
    if (fc.kind[0] !== 'BO') { out[kind] = { state: 'RE_FIRST', ...base, edge: fc.kind[1] }; continue; }
    const dir = fc.kind[1] === 'H' ? 1 : -1, next = w[w.indexOf(b) + 1] || null, entry = next ? next.open : b.close, g = geometry(entry, dir, H, L, cfg);
    if (!g) { out[kind] = { state: 'NO_GEOMETRY', ...base, edge: fc.kind[1], dir }; continue; }
    out[kind] = { state: 'OK', ...base, edge: fc.kind[1], dir, action: dir === 1 ? 'LONG' : 'SHORT', firedAt: addMin(b.ts, 1), expiresAt: `${tradeDate} ${cfg.exitHms}`, pxRef: entry,
      pxFrom: next ? 'NEXT_OPEN' : 'BREAK_CLOSE', dist: g.dist, stop: g.stop, target: g.target };
  }
  return out;
}

/** Pure: the break_run_events INSERT for one range's reading (one row per root, session and range, whatever the state). */
export function buildEventInsert(kind, r, { root, tradeDate, runup = null, includeRunup = false }) {
  if (includeRunup) {
    const sql = `INSERT INTO break_run_events (root, trade_date, range_kind, state, action, dir, edge, break_ts, fired_at, expires_at, range_high, range_low, px_ref, px_from, dist, stop_px, target_px, contract, n_range_bars, runup_reading, runup_cut, runup_big)
      VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22) ON CONFLICT (root, trade_date, range_kind) DO NOTHING RETURNING id`;
    return { sql, params: [root, tradeDate, kind, r.state, r.action ?? 'NONE', r.dir ?? null, r.edge ?? null, r.breakTs ?? null, r.firedAt ?? null, r.expiresAt ?? null, r.H ?? null, r.L ?? null,
      r.pxRef ?? null, r.pxFrom ?? null, r.dist ?? null, r.stop ?? null, r.target ?? null, r.contract ?? null, r.n ?? null,
      runup?.reading ?? null, runup?.cut ?? null, runup?.big ?? null] };
  }
  const sql = `INSERT INTO break_run_events (root, trade_date, range_kind, state, action, dir, edge, break_ts, fired_at, expires_at, range_high, range_low, px_ref, px_from, dist, stop_px, target_px, contract, n_range_bars)
    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19) ON CONFLICT (root, trade_date, range_kind) DO NOTHING RETURNING id`;
  return { sql, params: [root, tradeDate, kind, r.state, r.action ?? 'NONE', r.dir ?? null, r.edge ?? null, r.breakTs ?? null, r.firedAt ?? null, r.expiresAt ?? null, r.H ?? null, r.L ?? null,
    r.pxRef ?? null, r.pxFrom ?? null, r.dist ?? null, r.stop ?? null, r.target ?? null, r.contract ?? null, r.n ?? null] };
}

/** Pure: the active_setups INSERT (same shape as openHalfHourOrders.buildInsert, so strategyOrderCore.guardShadowSql can turn it into its SHADOW twin). */
export function buildInsert(e, fireTags = null) {
  const dir = Number(e.dir), entry = Number(e.px_ref), stop = Number(e.stop_px), t1 = Number(e.target_px);
  if (!(dir === 1 || dir === -1) || !RANGE_KINDS.includes(e.range_kind) || e.px_ref == null || e.stop_px == null || e.target_px == null || !(entry > 0)) return null;
  if (dir === 1 ? !(stop < entry && t1 > entry) : !(stop > entry && t1 < entry)) return null;       // geometry must match the direction
  const setupType = setupTypeOf(e.range_kind, dir);
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, setupType, e.fired_at, e.expires_at, entry, stop, t1, T1_LABEL, ...fireTagValues(fireTags || {}), getBetClass(setupType)];
  return { sql, params, setupType, entry, stop, t1 };
}

/** Pure: the retest add-on's active_setups INSERT for a LONG break event (null for a short or a bad geometry). Same shape as buildInsert (guardShadowSql works on it). */
export function buildRetestInsert(e, fireTags = null, cfg = BREAK_RUN_ORDERS) {
  if (Number(e.dir) !== 1 || !RANGE_KINDS.includes(e.range_kind) || e.range_high == null || e.range_low == null) return null;
  const H = Number(e.range_high), L = Number(e.range_low), limit = H - TICK, g = geometry(limit, 1, H, L, cfg);
  if (!g || !(g.stop < limit && g.target > limit)) return null;
  const setupType = retestTypeOf(e.range_kind);
  const ins = buildInsert({ ...e, px_ref: limit, stop_px: g.stop, target_px: g.target }, fireTags);
  if (!ins) return null;
  const params = ins.params.slice(); params[1] = setupType; params[7] = RETEST_T1_LABEL; params[params.length - 1] = getBetClass(setupType);
  return { sql: ins.sql, params, setupType, entry: limit, stop: g.stop, t1: g.target };
}

/** Pure: the event's reference price must agree with the app's own latest bar close within maxPriceGapFrac of the stop distance; null close = cannot verify = mismatch. */
export function priceMismatch(e, lastClose, cfg = BREAK_RUN_ORDERS) {
  if (lastClose == null || !Number.isFinite(Number(lastClose))) return true;
  return Math.abs(Number(e.px_ref) - Number(lastClose)) > cfg.maxPriceGapFrac * Math.abs(Number(e.px_ref) - Number(e.stop_px));
}

/** Pure: the prior-close reading of a LONG break (row 391): (range high - prior close) / ADR20; null when the reference is missing or on another contract. */
export function priorClosePlace(e, ref) {
  if (!ref || !(Number(ref.adr) > 0) || !Number.isFinite(Number(ref.prevClose)) || e.range_high == null || !Number.isFinite(Number(e.range_high))) return null;
  if (ref.contract && e.contract && ref.contract !== e.contract) return null;              // a roll between the prior day and today: the two prices are not comparable
  return (Number(e.range_high) - Number(ref.prevClose)) / Number(ref.adr);
}

/** Pure: the reference from the latest trade dates BEFORE today, newest first ({ td, h, l, c, contract }): ADR20 over the 20 before today, the close of the last one. */
export function priorCloseRef(days, cfg = BREAK_RUN_ORDERS) {
  if (!Array.isArray(days) || days.length < cfg.adrDays) return null;
  const use = days.slice(0, cfg.adrDays), adr = use.reduce((a, d) => a + (Number(d.h) - Number(d.l)), 0) / use.length;
  return { adr, prevClose: Number(days[0].c), prevDate: days[0].td, contract: days[0].contract };
}

/** Pure: the ISO week of a 'YYYY-MM-DD' trade date as 'GGGG-VV' (pandas strftime('%G-%V')). */
export function isoWeekOf(td) {
  const d = new Date(`${String(td).slice(0, 10)}T12:00:00Z`), thu = new Date(d.getTime() + (3 - ((d.getUTCDay() + 6) % 7)) * 86400000), y = thu.getUTCFullYear();
  return `${y}-${String(1 + Math.floor((thu.getTime() - Date.UTC(y, 0, 1)) / (7 * 86400000))).padStart(2, '0')}`;
}

/** Pure: did the prior ISO week close lower? segs = priorDaySegments() rows ({ td, contract, o, c, t1 }: one per trade date AND contract, in time order), all BEFORE
 * tradeDate. The DB switches contract at MIDNIGHT inside a roll session, so a day is summed over its contract pieces: a piece on the same contract as the piece
 * before it = its close minus that close; a new contract = its close minus its own first open (the roll spread is never counted). This is the whole session's move,
 * as break_down_week_vault.week_flag reads it on the stitched file (rows 644 / 647; review J-2026-12-17 finding 1). The prior week must be the ISO week of
 * tradeDate - 7 days (a week missing from the DB = no reading, finding 2), with 4+ trade dates, each complete (last bar at 16:55 or later unless shortFn(td):
 * a half day; finding 3), and the day before its first day present. Anything else, or a net of exactly 0 = null (fail-closed).
 * Parity with week_flag on the stitched file, 81 weeks 2025-06..2026-12 (scratchpad js_weeks2 / py_weeks2, 2026-12-17): same answer in 77; 3 are this function failing
 * closed (a week missing from the DB, a cut-short day, Good Friday 2026-04-03), 1 a near-flat roll week (+5.25 vs -18.00). Roll weeks keep a residual: where the DB
 * starts the new contract at a session start, the gap INTO that session is skipped (the stitched file skips the next day's instead): 2026-25 +456 vs +661, same sign. */
export function priorWeekDown(segs, tradeDate, shortFn = () => false) {
  const none = (week = null, n = 0) => ({ down: null, week, n, net: null });
  if (!Array.isArray(segs) || !segs.length) return none();
  const asc = segs.filter((x) => String(x.td) < String(tradeDate)).sort((a, b) => (a.td < b.td ? -1 : a.td > b.td ? 1 : String(a.t0 ?? '') < String(b.t0 ?? '') ? -1 : 1));
  const week = isoWeekOf(shiftIsoDays(tradeDate, -7)), first = asc.findIndex((x) => isoWeekOf(x.td) === week);
  if (first < 1) return none(week);                                                       // no piece of the week, or no day before it
  const days = new Map();
  for (let i = first; i < asc.length; i++) {
    const x = asc[i]; if (isoWeekOf(x.td) !== week) continue;
    const p = asc[i - 1], mv = p.contract === x.contract ? Number(x.c) - Number(p.c) : Number(x.c) - Number(x.o);
    if (!Number.isFinite(mv)) return none(week);
    const d = days.get(x.td) ?? { mv: 0, t1: '' }; d.mv += mv; if (String(x.t1) > d.t1) d.t1 = String(x.t1); days.set(x.td, d);
  }
  for (const [td, d] of days) if (!(d.t1.slice(0, 10) === td && d.t1.slice(11, 16) >= '16:55') && !shortFn(td)) return none(week, days.size);   // a cut-short day: its close is not the close
  const n = days.size, net = [...days.values()].reduce((a, d) => a + d.mv, 0);
  return { down: n < 4 || net === 0 ? null : net < 0, week, n, net };
}
const shiftIsoDays = (td, k) => new Date(Date.parse(`${String(td).slice(0, 10)}T12:00:00Z`) + k * 86400000).toISOString().slice(0, 10);

/** Per trade date AND contract (the DB rolls at midnight inside a session), in time order: first / last bar time, first open, last close. Both ts bounds (cv-009). */
export async function priorDaySegments(tradeDate, q = query) {
  return (await q(`WITH b AS (SELECT ts, contract, open::float AS open, close::float AS close, (ts + interval '6 hours')::date AS td FROM price_bars_primary
      WHERE symbol = 'NQ' AND ts >= ($1::date - 30 + time '18:00') AND ts < ($1::date - 1 + time '18:00'))
    SELECT td::text AS td, contract, min(ts)::text AS t0, max(ts)::text AS t1, (array_agg(open ORDER BY ts))[1] AS o, (array_agg(close ORDER BY ts DESC))[1] AS c, count(*)::int AS n
    FROM b WHERE extract(isodow FROM td) < 6 GROUP BY td, contract ORDER BY min(ts)`, [tradeDate])).rows;
}

/** Pure: what to do with an event row. e = break_run_events row (+ late_sec, age_sec); ctx = { off, sim, armed, busy, lastClose, earlyClose, rosterLogOnly, place, weekDown }.
 * NONE = nothing to trade (a no-trade reading); SKIP = a break that is not ordered (SHADOW twin with a GUARD_ reason); INSERT = order it.
 * The roster check is last: a break another guard holds keeps that guard's reason (setupEligibility.js SIM1_TRADE_ROSTER). */
export function decideEntry(e, ctx, cfg = BREAK_RUN_ORDERS) {
  if (e.state !== 'OK' || !(e.action === 'LONG' || e.action === 'SHORT')) return { action: 'NONE', state: String(e.state).slice(0, 24) };
  if (!buildInsert(e)) return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  if (ctx.off) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
  if (ctx.sim !== true) return { action: 'SKIP', state: 'SKIPPED_NOT_SIM' };              // simulated account only: never an order on an evaluation or live profile
  if (e.late_sec == null || e.age_sec == null || !(Number(e.late_sec) <= cfg.maxAgeSec) || !(Number(e.age_sec) <= cfg.maxAgeSec)) return { action: 'SKIP', state: 'SKIPPED_LATE' };   // not at the next bar's open = not the tested trade
  // the reference is the entry bar's open, or (orderOnBreakBar) the complete break bar's close when the feed shows a minute only after it ends; anything else is not ordered
  if (e.px_from !== 'NEXT_OPEN' && !(cfg.orderOnBreakBar === true && e.px_from === 'BREAK_CLOSE')) return { action: 'SKIP', state: 'SKIPPED_NO_NEXT_BAR' };
  if (ctx.earlyClose) return { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };          // kill switch off: no order can go out, so no ACTIVE row either
  if (priceMismatch(e, ctx.lastClose, cfg)) return { action: 'SKIP', state: 'SKIPPED_PRICE_CHECK' };
  if (ctx.busy) return { action: 'SKIP', state: 'SKIPPED_BUSY' };                          // Sim1 holds the other side: the entry sweep would refuse the order
  if (cfg.downWeekOnly === true) {                                                        // 2026-12-17: only the week after a down week (rows 644 / 647)
    if (ctx.weekDown == null) return { action: 'SKIP', state: 'SKIPPED_NO_WEEK' };
    if (ctx.weekDown !== true) return { action: 'SKIP', state: 'SKIPPED_UP_WEEK' };
  }
  if (cfg.longPriorCloseFilter === true && e.action === 'LONG') {                          // row 391: a long break not clearly above yesterday's close is not ordered
    if (ctx.place == null || !Number.isFinite(Number(ctx.place))) return { action: 'SKIP', state: 'SKIPPED_NO_PRIOR_CLOSE' };
    if (Number(ctx.place) <= cfg.longMinAbovePriorClose) return { action: 'SKIP', state: 'SKIPPED_PRIOR_CLOSE' };
  }
  if (ctx.rosterLogOnly) return { action: 'SKIP', state: SIM1_TRADE_ROSTER.reason };       // off the Sim1 roster: logged, not ordered
  return { action: 'INSERT' };
}

const svc = createStrategyService({ logName: 'breakRunOrders', cfg: BREAK_RUN_ORDERS, pauseKindSql: "kind LIKE 'BRK\\_%'", statusExtra: () => ({ watch }) });
const { state, raiseAlarm } = svc;
const watch = { date: null, recorded: new Set(), lastError: null, lastScanAt: null };

/** Fire-and-forget: one coalesced order sweep right after the row exists (as openHalfHourOrders.requestImmediateSweep). Never throws. */
export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('breakRunOrders', setupId, deps); }

/** Pure: scan now? Weekdays, from a range's own watch start (ON 09:30, IB 10:30) to the cutoff plus the long clock grace, and only while that range has no event row yet
 * (so no bar query runs between the overnight range's reading and 10:30). */
export function shouldScan({ clock, recorded }, cfg = BREAK_RUN_ORDERS) {
  if (clock.dow === 0 || clock.dow === 6) return false;
  if (clock.sec > cfg.cutoffMin * 60 + cfg.rangeGraceSec + 60) return false;
  return RANGE_KINDS.some((k) => !recorded.has(k) && clock.sec >= (k === 'ON' ? cfg.cashOpenMin : cfg.ibEndMin) * 60);
}

/** A holiday or half day on the app's market calendar: the tested sessions have a full cash session, so these are recorded and not traded (marketCalendar.isShortSession). */
export { isShortSession };

export async function sessionBars(tradeDate, q = query) {
  return (await q(`SELECT ts::text AS ts, contract, open::float AS open, high::float AS high, low::float AS low, close::float AS close FROM price_bars_primary
    WHERE symbol = 'NQ' AND ts >= ($1::date - 1 + time '18:00') AND ts < ($1::date + time '16:00') AND ts <= NOW()::timestamp ORDER BY ts`, [tradeDate])).rows;
}

/** Pure: pre-break 30-min run-up reading (trade_path_map_factors.py pre30_range_adr):
 * (max high - min low of 1-min bars with start in [breakTs - 30m, breakTs), same session) / ADR20. */
export function computeRunupReading(bars, breakTs, adr, cfg = BREAK_RUN_ORDERS) {
  if (!Array.isArray(bars) || !bars.length || !breakTs || !(Number(adr) > 0)) return null;
  const tLo = addMin(breakTs, -cfg.runupLookbackMin);
  let hi = -Infinity, lo = Infinity, n = 0;
  for (const b of bars) {
    if (b.ts >= tLo && b.ts < breakTs) {
      const bh = Number(b.high), bl = Number(b.low);
      if (Number.isFinite(bh) && Number.isFinite(bl)) {
        if (bh > hi) hi = bh;
        if (bl < lo) lo = bl;
        n++;
      }
    }
  }
  if (n === 0 || !Number.isFinite(hi) || !Number.isFinite(lo)) return null;
  return (hi - lo) / Number(adr);
}

/** Pure: linear-interpolation quantile (matches numpy.quantile / pandas.Series.quantile). */
export function quantile(values, q) {
  if (!Array.isArray(values) || values.length === 0) return null;
  const s = [...values].sort((a, b) => a - b);
  const pos = (s.length - 1) * q;
  const lo = Math.floor(pos), hi = Math.ceil(pos), frac = pos - lo;
  return s[lo] * (1 - frac) + s[hi] * frac;
}

/** The 2/3-quantile run-up cut-off from the previous 250 breaks (both ranges, both sides) over price_bars_primary,
 * cached per trade date (cv-044). Fewer than 100 prior readings -> { cut: null, n } (fail-closed). */
export async function priorRunupCutFor(tradeDate, q = query, cfg = BREAK_RUN_ORDERS) {
  const cacheKey = `brk_runup_cut:${tradeDate}`;
  if (q === query) {
    const cached = cacheGet(cacheKey);
    if (cached) return cached;
  }
  const rows = (await q(`
    SELECT ts::text AS ts, contract, open::float AS open, high::float AS high, low::float AS low, close::float AS close,
           ((ts + interval '6 hours')::date)::text AS td
    FROM price_bars_primary
    WHERE symbol = 'NQ'
      AND ts >= ($1::date - $2::int + time '18:00')
      AND ts < ($1::date - 1 + time '18:00')
    ORDER BY ts ASC
  `, [tradeDate, cfg.runupHistoryDays])).rows;

  const byDay = new Map(), fullDay = new Map();                                         // fullDay: the whole 18:00-16:59 session, the ADR20 definition of priorCloseRefFor (J262 nit)
  for (const b of rows) {
    let f = fullDay.get(b.td);
    if (!f) { f = []; fullDay.set(b.td, f); }
    f.push(b);
    if (b.ts >= `${b.td} ${cfg.exitHms}`) continue;
    let arr = byDay.get(b.td);
    if (!arr) { arr = []; byDay.set(b.td, arr); }
    arr.push(b);
  }

  const tds = [...byDay.keys()].sort();
  const priorDaysList = [];
  const readings = [];
  let nDay = 0;
  for (const td of tds) {
    if (++nDay % 10 === 0) await new Promise((r) => setImmediate(r));               // J262: yield to the event loop so a build never stalls the order polls
    const dow = new Date(`${td}T12:00:00Z`).getUTCDay();
    if (dow === 0 || dow === 6) continue;
    const dayBars = byDay.get(td);
    const byCt = new Map();
    for (const b of fullDay.get(td)) {
      let g = byCt.get(b.contract);
      if (!g) { g = { contract: b.contract, h: -Infinity, l: Infinity, c: b.close, n: 0 }; byCt.set(b.contract, g); }
      if (b.high > g.h) g.h = b.high;
      if (b.low < g.l) g.l = b.low;
      g.c = b.close;
      g.n++;
    }
    let dom = null;
    for (const g of byCt.values()) if (!dom || g.n > dom.n) dom = g;
    if (!dom) continue;

    if (priorDaysList.length >= cfg.adrDays) {
      const use = priorDaysList.slice(-cfg.adrDays);
      const adr = use.reduce((a, d) => a + (d.h - d.l), 0) / use.length;
      if (adr > 0) {
        const res = detectBreaks(dayBars, { tradeDate: td, nowEt: `${td} 16:05:00`, shortSession: isShortSession(td) }, cfg);
        const day = [];
        for (const kind of RANGE_KINDS) {
          if (res[kind]?.state === 'OK') {
            const r = computeRunupReading(dayBars, res[kind].breakTs, adr, cfg);
            if (r != null && Number.isFinite(r)) day.push({ t: res[kind].breakTs, r });
          }
        }
        day.sort((x, y) => (x.t < y.t ? -1 : x.t > y.t ? 1 : 0)).forEach((x) => readings.push(x.r));   // J262 nit: in break order
      }
    }
    priorDaysList.push({ td, contract: dom.contract, h: dom.h, l: dom.l, c: dom.c });
  }

  const win = readings.slice(-cfg.runupWindowBreaks);
  const out = win.length < cfg.runupMinPriorBreaks
    ? { cut: null, n: win.length }
    : { cut: quantile(win, cfg.runupQuantile), n: win.length };
  if (q === query) cacheSet(cacheKey, out, 24 * 60 * 60 * 1000);
  return out;
}

/** Cache-only run-up cut for the detection step: never blocks a break's order on the history build. A miss starts ONE background build (the in-flight promise is
 * kept so concurrent polls do not refire it, cv-097 / cv-122) and returns { cut: null } for now (fail-closed: no leash on that break). */
const runupWarm = new Map(); let runupFailAt = 0;
export function cachedRunupCut(tradeDate) {
  const hit = cacheGet(`brk_runup_cut:${tradeDate}`);
  if (hit != null) return hit;
  if (!runupWarm.has(tradeDate) && Date.now() - runupFailAt > 5 * 60 * 1000) {             // J262 nit: retried from every poll, at most every 5 minutes after a failure
    const p = priorRunupCutFor(tradeDate).catch((err) => { runupFailAt = Date.now(); console.error(`[breakRunOrders] run-up cut build failed for ${tradeDate}:`, err.message); return null; });
    runupWarm.set(tradeDate, p);
    p.finally(() => runupWarm.delete(tradeDate));
  }
  return { cut: null, n: 0, warming: true };
}

/** The detection step: record each range's reading once (break_run_events). Runs whatever the order switches say, so the live record has no holes.
 * deps are injectable for scripts/test_break_run_orders.mjs (q = a rolled-back transaction's query, barsFn / now stubbed). */
export async function detectStep(deps = {}) {
  const cfg = BREAK_RUN_ORDERS, { q = query, now = new Date(), barsFn = sessionBars, shortFn = isShortSession, priorRefFn = priorCloseRefFor, runupCutFn = null } = deps, clock = etClock(now);
  if (watch.date !== clock.date) {                                                         // a new day (or a restart): read what is already recorded
    const have = (await q(`SELECT range_kind FROM break_run_events WHERE root = $1 AND trade_date = $2::date`, [cfg.root, clock.date])).rows.map((r) => r.range_kind);
    watch.date = clock.date; watch.recorded = new Set(have);
  }
  if (!runupCutFn) cachedRunupCut(clock.date);                                          // warm the run-up cut in the background (cache-only read below; never awaited)
  if (!shouldScan({ clock, recorded: watch.recorded }, cfg)) return 0;
  const nowEt = now.toLocaleString('sv-SE', { timeZone: 'America/New_York' }).slice(0, 19);
  const bars = await barsFn(clock.date, q);
  const res = detectBreaks(bars, { tradeDate: clock.date, nowEt, shortSession: shortFn(clock.date) }, cfg);
  watch.lastScanAt = nowEt; let wrote = 0;
  let hasRunupCols = null;
  for (const kind of RANGE_KINDS) {
    if (!res[kind] || watch.recorded.has(kind)) continue;
    let runup = null;
    if (res[kind].state === 'OK') {
      const ref = await priorRefFn(clock.date, q).catch(() => null);
      const reading = ref?.adr ? computeRunupReading(bars, res[kind].breakTs, ref.adr, cfg) : null;
      const cutInfo = reading == null ? { cut: null, n: 0 } : runupCutFn ? await runupCutFn(clock.date, q, cfg).catch(() => ({ cut: null, n: 0 })) : cachedRunupCut(clock.date);
      const cut = cutInfo?.cut ?? null;
      const big = (reading != null && cut != null) ? reading > cut : null;
      runup = { reading, cut, big };
      console.log(`[breakRunOrders] ${clock.date} ${kind}: run-up reading ${reading != null ? reading.toFixed(4) : 'null'} (cut ${cut != null ? cut.toFixed(4) : 'null'}, big=${big == null ? 'null' : big ? 'YES' : 'NO'}, n=${cutInfo?.n ?? 0})`);
    }
    if (hasRunupCols === null) {
      const colQ = await q(`SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = 'break_run_events' AND column_name = 'runup_reading'`).catch(() => ({ rows: [] }));
      hasRunupCols = colQ.rows.length > 0;
    }
    const ins = buildEventInsert(kind, res[kind], { root: cfg.root, tradeDate: clock.date, runup, includeRunup: hasRunupCols }); const r = await q(ins.sql, ins.params);
    watch.recorded.add(kind); wrote += r.rows.length;
    if (r.rows.length) console.log(`[breakRunOrders] ${clock.date} ${kind}: ${res[kind].state}${res[kind].state === 'OK' ? ` ${res[kind].action} break of ${res[kind].edge === 'H' ? res[kind].H : res[kind].L} at ${res[kind].breakTs}, entry ~${res[kind].pxRef}, stop ${res[kind].stop}, target ${res[kind].target}` : ''} (event #${r.rows[0].id})`);
  }
  return wrote;
}

/** The 21 latest trade dates before tradeDate (18:00-16:59 ET), one row each on the contract with the most bars that day, newest first. Both ts bounds (cv-009). */
export async function priorDays(tradeDate, q = query) {
  return (await q(`WITH b AS (SELECT ts, contract, high::float AS high, low::float AS low, close::float AS close, (ts + interval '6 hours')::date AS td FROM price_bars_primary
      WHERE symbol = 'NQ' AND ts >= ($1::date - 45 + time '18:00') AND ts < ($1::date - 1 + time '18:00')),
    g AS (SELECT td, contract, max(high) AS h, min(low) AS l, (array_agg(close ORDER BY ts DESC))[1] AS c, count(*) AS n FROM b WHERE extract(isodow FROM td) < 6 GROUP BY td, contract),
    r AS (SELECT DISTINCT ON (td) td::text AS td, contract, h, l, c, n FROM g ORDER BY td, n DESC)
    SELECT * FROM r ORDER BY td DESC LIMIT 21`, [tradeDate])).rows;
}
const refCache = { date: null, ref: null };
/** The day's prior-close reference, cached per trade date (day-stable, cv-044); a failed read is not cached. */
export async function priorCloseRefFor(tradeDate, q = query) {
  if (refCache.date === tradeDate) return refCache.ref;
  const ref = priorCloseRef(await priorDays(tradeDate, q)); if (ref) { refCache.date = tradeDate; refCache.ref = ref; }
  return ref;
}

const weekCache = { date: null, wk: null };
/** The day's prior-week reading, cached per trade date (day-stable, cv-044); a missing reading is not cached (re-read next poll). */
export async function priorWeekDownFor(tradeDate, q = query) {
  if (weekCache.date === tradeDate) return weekCache.wk;
  const wk = priorWeekDown(await priorDaySegments(tradeDate, q), tradeDate, isShortSession); if (wk.down != null) { weekCache.date = tradeDate; weekCache.wk = wk; }
  return wk;
}

async function lastBarClose(cfg = BREAK_RUN_ORDERS) {
  const r = await query(`SELECT close::float AS c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= NOW()::timestamp - make_interval(mins => $1) AND ts <= NOW()::timestamp ORDER BY ts DESC LIMIT 1`, [cfg.lastCloseMaxAgeMin]);
  return r.rows[0]?.c ?? null;
}

/** The entry loop (openHalfHourOrders.considerEntries, on break_run_events). deps are injectable so the test can run the WHOLE loop against the real schema inside a
 * rolled-back transaction with the market-dependent reads stubbed. In the server every dep is the real one. */
export async function considerEntries(deps = {}) {
  const cfg = BREAK_RUN_ORDERS;
  const { q = query, lastCloseFn = lastBarClose, busyFn = isBusyAcrossFamilies, earlyCloseFn = () => isEarlyCloseEntryBlocked().blocked, armedFn = () => killSwitch.isArmed(), simFn = isSimProfile,
    offFn = () => !!state.selfPaused || !cfg.enabled, rosterFn = isSim1RosterLogOnly, fireTagsFn = computeFireTags, sweepFn = requestImmediateSweep, timelineFn = dropToTimeline, priorRefFn = priorCloseRefFor,
    weekFn = priorWeekDownFor } = deps;
  const rows = (await q(`SELECT id, root, trade_date::text AS trade_date, range_kind, fired_at::text AS fired_at, expires_at::text AS expires_at, state, action, dir, px_from, px_ref::float AS px_ref, stop_px::float AS stop_px,
      target_px::float AS target_px, range_high::float AS range_high, range_low::float AS range_low, contract, (EXTRACT(EPOCH FROM (detected_at - fired_at)))::float AS late_sec, (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec, (trade_date < CURRENT_DATE - 1) AS is_old
    FROM break_run_events WHERE root = $1 AND setup_id IS NULL AND link_status IS NULL ORDER BY detected_at, id`, [cfg.root])).rows;
  const idOf = async (e, setupType) => (await q(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, setupType])).rows[0]?.id ?? null;
  for (const e of rows) {
    const mark = (status, setupId = null) => q(`UPDATE break_run_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`, [e.id, String(status).slice(0, 24), setupId]);
    const tradeable = e.state === 'OK' && (e.action === 'LONG' || e.action === 'SHORT');
    if (e.is_old) { await mark(tradeable ? 'SKIPPED_LATE' : e.state); continue; }          // never act on an old row (and never write a row for it)
    if (tradeable) {                                                                       // a crash between insert and link: re-link, never duplicate
      const existing = await idOf(e, setupTypeOf(e.range_kind, e.dir));
      if (existing) { await mark('LINKED', existing); state.linked++; continue; }
    }
    const off = offFn(), needsCtx = tradeable && !off, setupType = tradeable ? setupTypeOf(e.range_kind, e.dir) : null;
    let place = null;
    if (needsCtx && e.action === 'LONG' && cfg.longPriorCloseFilter === true) { try { place = priorClosePlace(e, await priorRefFn(e.trade_date, q)); } catch (err) { place = null; console.warn(`[breakRunOrders] prior-close read failed: ${err.message}`); } }
    let wk = null;
    if (needsCtx && cfg.downWeekOnly === true) { try { wk = await weekFn(e.trade_date, q); } catch (err) { wk = null; console.warn(`[breakRunOrders] prior-week read failed: ${err.message}`); } }
    const decision = decideEntry(e, { off, sim: simFn(), armed: armedFn(), earlyClose: needsCtx ? earlyCloseFn() : false, lastClose: needsCtx ? await lastCloseFn() : null,
      busy: needsCtx ? await busyFn(e.dir, { root: cfg.root, allowSameDirection: !!cfg.allowSameDirectionStack , stackOntoWinners: cfg.stackOntoWinners === true }) : false, rosterLogOnly: tradeable ? rosterFn(setupType) : false, place, weekDown: wk ? wk.down : null });
    if (wk) console.log(`[breakRunOrders] ${setupType} prior week ${wk.week}: ${wk.n} days, net ${wk.net == null ? 'n/a' : wk.net.toFixed(2)} -> ${wk.down == null ? 'no reading' : wk.down ? 'DOWN' : 'UP'} (${decision.action === 'INSERT' ? 'ordered' : decision.state}, event #${e.id})`);
    if (place != null) console.log(`[breakRunOrders] ${setupType} prior-close reading ${place.toFixed(3)} ADR20 (cut-off ${cfg.longMinAbovePriorClose.toFixed(3)}) -> ${decision.action === 'INSERT' ? 'ordered' : decision.state} (event #${e.id})`);
    if (decision.action === 'NONE') { await mark(decision.state); continue; }
    const fireTags = await fireTagsFn(e.trade_date, 'RTH', minOf(e.fired_at));
    const ins = buildInsert(e, fireTags);
    if (decision.action === 'SKIP') {
      const shadowSql = guardShadowSql(ins.sql, decision.state);
      let sid = null;
      if (shadowSql) { const sIns = await q(shadowSql, ins.params); sid = sIns.rows[0]?.id ?? await idOf(e, ins.setupType); }
      await mark(decision.state, sid); state.skipped++;
      await addRetest(e, decision, fireTags, { q, sweepFn });   // 2026-12-08: the retest add-on's SHADOW twin, same reason (LONG breaks only)
      console.log(`[breakRunOrders] ${ins.setupType} ${decision.state} -> ${sid ? `SHADOW row setup_id=${sid}` : 'no row'} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      continue;
    }
    const r = await q(ins.sql, ins.params);
    const id = r.rows[0]?.id ?? await idOf(e, ins.setupType);
    if (!id) { await mark('SKIPPED_DUP'); continue; }
    await mark('LINKED', id); state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    await addRetest(e, decision, fireTags, { q, sweepFn });   // 2026-12-08: the retest add-on AFTER the market entry (LONG breaks only)
    console.log(`[breakRunOrders] ${ins.setupType} setup_id=${id} entry ~${ins.entry} stop ${ins.stop} target ${ins.t1} out ${e.expires_at} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
    try { await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABEL, resolution: null, historical_win_rate: null }); } catch { /* timeline is display only */ }
  }
}

/** The retest add-on row for one event (LONG only, cfg.retestAddOn): ACTIVE + an immediate sweep when break and run's own decision is INSERT, its SHADOW twin with the
 * same GUARD_ reason when it is SKIP. Idempotent (ON CONFLICT DO NOTHING + a lookup), so a restart between the two inserts never duplicates it. deps as considerEntries. */
export async function addRetest(e, decision, fireTags, deps = {}) {
  const cfg = BREAK_RUN_ORDERS, { q = query, sweepFn = requestImmediateSweep } = deps;
  if (!cfg.retestAddOn || Number(e.dir) !== 1) return null;
  const ins = buildRetestInsert(e, fireTags, cfg);
  if (!ins) { console.warn(`[breakRunOrders] retest add-on: no geometry for event #${e.id}`); return null; }
  const have = (await q(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, ins.setupType])).rows[0]?.id;
  if (have) return have;
  if (decision.action === 'INSERT' && cfg.allowSameDirectionStack !== true) decision = { action: 'SKIP', state: 'SKIPPED_ONE_POSITION' };   // one MNQ position: no second contract
  const sql = decision.action === 'INSERT' ? ins.sql : guardShadowSql(ins.sql, decision.state);
  if (!sql) return null;
  const r = await q(sql, ins.params), id = r.rows[0]?.id ?? (await q(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, ins.setupType])).rows[0]?.id ?? null;
  console.log(`[breakRunOrders] ${ins.setupType} ${decision.action === 'INSERT' ? 'ACTIVE' : `SHADOW (${decision.state})`} setup_id=${id} limit ${ins.entry} stop ${ins.stop} target ${ins.t1}, rests 30 min (event #${e.id})`);
  if (id && decision.action === 'INSERT' && cfg.immediateSweep) sweepFn(id);
  return id;
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 9 * 3600 + 25 * 60 && sec <= 16 * 3600 + 10 * 60;   // the trade lives 09:31-16:00: check every poll then, every 15th poll (30 s) otherwise
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await svc.checkGenericResolution(FAMILY_LIKE, 'BRK_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(FAMILY_LIKE, 'BRK_UNFLATTENED');
  await svc.checkDoubleEntry(FAMILY_LIKE, 'BRK_DOUBLE_ENTRY', { allowSameDirection: true });   // the overnight-range and first-hour trades may be open together in one direction (the tested book)
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}
async function syncExits() { /* exits are the broker stop, and the resolver's target / 16:00 timeout (resolveSetups.js) flattened by sweepExits(): nothing to write here */ }
async function entriesStep() {
  try { await detectStep(); watch.lastError = null; } catch (err) { watch.lastError = String(err.message).slice(0, 200); raiseAlarm('BRK_DETECT', { error: watch.lastError }, false); }
  await considerEntries();
}

export async function runBreakRunOrdersOnce() { return svc.runOnce({ reconcile, syncExits, considerEntries: entriesStep }); }
export function startBreakRunOrders() { svc.start(runBreakRunOrdersOnce); console.log(`[breakRunOrders] started (poll ${BREAK_RUN_ORDERS.pollMs} ms; Sim1 orders for the cash-hours break trade, enabled=${BREAK_RUN_ORDERS.enabled})`); }
export function stopBreakRunOrders() { svc.stop(); }
export function getBreakRunOrdersStatus() { return svc.status(); }
