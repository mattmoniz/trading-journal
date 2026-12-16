// Live detector for GLOBEX_FLUSH_LONG/SHORT and GLOBEX_FLUSH_REVERSAL_LONG/SHORT --
// docs/LIQUIDITY_ZONES_DEFENDED_LEVELS_SPEC.md sec 4.8/4.18.
//
// Trigger: at ANY point from RTH close (4:00 PM ET) through 9:30 AM ET the next day, has price
// closed beyond yesterday's value area (below PD_VAL or above PD_VAH)? If so, that departure bar
// is the trigger -- no magnitude filter needed, unlike the abandoned "first 60 minutes of session
// open" design this replaced. WIDENED 2026-09-01 (was ONLY the first 30 minutes after close, 4:00-
// 4:30 PM ET -- found, via a real ~530pt overnight move that broke value at ~3:00 AM and was never
// caught at all, to structurally miss any departure developing later in the evening; see
// findDeparture()'s own header for the full incident). The SAME balance/resolution/structural-stop
// mechanism used by RTH_FLUSH then watches CONTINUOUSLY from whichever bar actually departed
// through now for balance + resolution (no fixed window) until it resolves or the watch closes at
// the next RTH open.
//
// MODE-AWARE, per-mode pace + volume-building tiered target (2026-08-28, user-requested review
// after a first pooled-by-resolution-direction version hid a real, much stronger effect):
// pooling all resolutions by direction alone erased the pace/volume signal (correlation only
// 0.04-0.14). Splitting by MODE -- does the departure direction AGREE with the eventual
// resolution direction (CONTINUATION) or DISAGREE (REVERSAL) -- reveals a real, tercile-clean
// effect within each mode. Each of the 4 (departure x resolution) combinations gets its own
// setup_type and its own pace/volume-building 3-tier combined score (sec 4.13's exact design:
// count of {NOT-fast pace, building volume}, each score 0/1/2 targeted at its OWN p75 MFE),
// calibrated separately by scripts/backtest_flush_patterns.mjs. Reversal types are classified
// MEAN_REVERSION in bet_class (server/config/setupTypes.js) -- they trade a reversion back
// toward/through value, not a continuation of the departure.
//
// Volume-building window is capped at the ENTRY bar (departure exclusive through entry
// inclusive) -- no lookahead, unlike the original (pre-redesign) design's bug where the
// measurement window could extend past the entry bar.
import { tagRotation65ptGateShadow } from './rotation65ptGateShadow.js';
import { query } from '../db.js';
import { dropToTimeline } from './acdShared.js';
import { computeFireTags, FIRE_TAG_COLS, fireTagValues } from './fireTags.js';  // F33 (2026-11-11): from the defining modules, not the route file (broke a services -> route import cycle)
import { getBetClass } from '../config/setupTypes.js';
import { computeBalanceAndResolution, RESOLUTION_THRESHOLD } from './flushMechanics.js';
import { checkStandardLiveGates } from './detectorLiveGates.js';

const DEPARTURE_CHECK_START_MOD = 959; // 4:00 PM ET, RTH close -- departure watch begins here
const WATCH_END_ET_MIN = 565;          // 9:25 AM ET -- flat before RTH open
const PREMKT_START_ET_MIN = 420;       // 7:00 AM ET -- clock split (<07:00 REV only, 07:00-09:25 CONT only)
const THRESH_ADR = 0.08;               // volatility-scaled breakout threshold (0.08 x causal NQ ADR20)
const MIN_REV_SPEED_30M_ADR = 0.13;    // fast 30m snap filter for overnight REV (<07:00 ET)
const REV_HOLD_MINUTES = 240;          // 4h time-exit sweet spot for REV (capped at 09:25 ET)
const T1_PLACEHOLDER_DIST = 1000;      // unreachable placeholder so resolveSetupsByPrice() exits at stop or expires_at
const BENCHED_SHADOW_REASON = 'BENCHED_CLOCK_SPLIT_SHADOW';
const ALL_SETUP_TYPES = ['GLOBEX_FLUSH_LONG', 'GLOBEX_FLUSH_SHORT', 'GLOBEX_FLUSH_REVERSAL_LONG', 'GLOBEX_FLUSH_REVERSAL_SHORT'];

let _cache = { departureDay: null, adr20: null };

async function getCausalAdr20(departureDay) {
  const { rows } = await query(`
    SELECT AVG(rng)::float AS adr20, COUNT(*)::int AS days FROM (
      SELECT ts::date AS d, MAX(high::float) - MIN(low::float) AS rng
      FROM price_bars_primary
      WHERE symbol = 'NQ' AND ts::date < $1
        AND EXTRACT(hour FROM ts)*60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 959
      GROUP BY ts::date
      HAVING COUNT(*) >= 180
      ORDER BY d DESC
      LIMIT 20
    ) t
  `, [departureDay]);
  const r = rows[0];
  return (r && r.days >= 10 && Number.isFinite(r.adr20) && r.adr20 > 0) ? r.adr20 : null;
}

function formatNaiveEt(dt) {
  return dt.toISOString().slice(0, 16).replace('T', ' ') + ':00';
}

// The ET calendar date whose 4:00-4:30 PM RTH close is relevant to the CURRENT poll moment --
// "today" while it's still that same afternoon/evening, "yesterday" once past midnight and before
// the next RTH open (totalMins < WATCH_END_ET_MIN). Pure function of the clock, no state.
function resolveDepartureDay(todayET, totalMins) {
  if (totalMins >= WATCH_END_ET_MIN) return todayET;
  const d = new Date(todayET + 'T12:00:00Z');
  d.setUTCDate(d.getUTCDate() - 1);
  return d.toISOString().slice(0, 10);
}

// Calendar-date-only +1 day (no wall-clock/timezone conversion involved, unlike the naive-
// timestamp-vs-UTC-epoch footgun documented in CLAUDE.md -- this only ever adds a whole day to
// a YYYY-MM-DD string, so UTC-noon-anchored arithmetic is safe and DST-proof). Same idiom as
// resolveDepartureDay() above, just +1 instead of -1.
function addOneCalendarDay(dateStr) {
  const d = new Date(dateStr + 'T12:00:00Z');
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

// FIXED 2026-09-01 (real overnight incident: a genuine ~530pt move on 2026-08-31/09-01 was
// never caught at all -- root-caused, AFTER first wrongly suspecting the restart-fragility bug
// above, to a structural design gap: the departure check used to look ONLY in a 30-minute window
// right at RTH close (4:00-4:30 PM ET). That night's real value-area break didn't happen until
// ~3:00 AM ET, ~11 hours after that window closed -- structurally invisible to the old design no
// matter how stable the server was). Widened to check the ENTIRE overnight watch period (4:00 PM
// departureDay through 9:30 AM the next day) for the FIRST bar that closes beyond PD_VAL/PD_VAH,
// not just the first 30 minutes. Still re-derived fresh every poll (never cached) -- restart-safe
// by construction, exactly like RTH's own trigger detection. Returns { dir, price, ts } or null.
//
// FIXED 2026-09-14 (docs/KNOWN_ISSUES.md item 18, found live investigating a real trade that
// reported capturing only 43% of a 315pt "MFE"): the level lookup used to be `trade_date <= $1
// ORDER BY trade_date DESC` -- "the nearest PRECEDING checkpoint." level_prices' own convention
// is that a row's trade_date is the day it APPLIES TO (describes the session immediately
// BEFORE it), so on any normal weekday `departureDay` always has its own exact-match row and
// `<=`/DESC correctly resolves to it. But on a Saturday or Sunday `departureDay` (a real
// calendar date `resolveDepartureDay()` can return, e.g. Sunday evening's Globex reopen),
// level_prices has NO row at all -- there's no RTH session on a weekend to have one -- so the
// `<=` comparison silently fell back to the LAST row that DOES exist (Friday's own trade_date),
// which under the same convention describes THURSDAY's session, not Friday's. The row that
// correctly describes Friday's close (needed for a Sunday-evening departure check) lives one
// step further FORWARD, under trade_date=Monday (the next real trading day) -- unreachable by a
// `<=` comparison while departureDay is stuck on the weekend date. Fixed by flipping the
// comparison to `trade_date >= $1 ORDER BY trade_date ASC` -- "the nearest FOLLOWING-OR-EQUAL
// checkpoint." On a normal weekday this returns the exact same row as before (an exact match on
// `>=` is identical to an exact match on `<=`), so no calibrated weekday behavior changes; on a
// weekend/holiday gap it now correctly reaches forward to the row describing the most recently-
// closed real session, instead of silently using a session further stale. Verified directly
// against real data for the 2026-09-13 incident (see KNOWN_ISSUES item 18): this fix changes
// nothing about that night's own departure detection (price had already gapped past both the
// old-wrong and new-correct level on the very first bar), but would have mattered for a smaller
// weekend gap that only crossed the correct level.
async function findDeparture(departureDay) {
  const levelsQ = await query(`
    SELECT DISTINCT ON (level_name) level_name, price::float FROM level_prices
    WHERE trade_date >= $1 AND level_name IN ('PD_VAL','PD_VAH')
    ORDER BY level_name, trade_date ASC
  `, [departureDay]);
  const val = levelsQ.rows.find(r => r.level_name === 'PD_VAL')?.price;
  const vah = levelsQ.rows.find(r => r.level_name === 'PD_VAH')?.price;
  if (val == null || vah == null) return null;
  const closeBarsQ = await query(`
    SELECT ts, close::float FROM price_bars_primary
    WHERE symbol='NQ'
      AND ((ts::date = $1::date AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) >= ${DEPARTURE_CHECK_START_MOD})
        OR (ts::date = $1::date + 1 AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) < ${WATCH_END_ET_MIN}))
    ORDER BY ts ASC
  `, [departureDay]);
  for (const b of closeBarsQ.rows) {
    if (b.close < val) return { dir: 'DOWN', price: b.close, ts: b.ts };
    if (b.close > vah) return { dir: 'UP', price: b.close, ts: b.ts };
  }
  return null;
}

async function getCalibration() {
  const { rows } = await query(`
    SELECT signal_name, notes
    FROM performance_audit
    WHERE signal_type='OPTIMAL_STOP' AND signal_name = ANY($1::text[])
      AND run_date = (SELECT MAX(run_date) FROM performance_audit WHERE signal_type='OPTIMAL_STOP' AND signal_name = ANY($1::text[]))
  `, [ALL_SETUP_TYPES]);
  if (!rows.length) return null;
  const out = {};
  for (const r of rows) {
    let notes = {};
    try { notes = JSON.parse(r.notes || '{}'); } catch (_) {}
    if (notes.tierTargets == null || notes.paceCutoffPtsPerMin == null || notes.avgVolZMedian == null || notes.volZTrendMedian == null) continue;
    out[r.signal_name] = notes;
  }
  return Object.keys(out).length ? out : null;
}

async function getLiveStatus(setupType) {
  // origin_status filter added 2026-09-04 (found while verifying an unrelated SETUP_STATUS
  // promotion this same session): this is the REAL live gate for GLOBEX_FLUSH_LONG/SHORT (per
  // this file's own design, decoupled from backtest_flush_patterns.mjs's informational
  // SETUP_STATUS row), so it needs the same origin_status IN ('ACTIVE','SHADOW') scoping every
  // other real-N gate in this codebase uses -- without it, any future BACKFILL/UNKNOWN-origin
  // reconstruction for this setup_type would silently count toward live eligibility. Currently a
  // latent gap, not an active bug: real n for both flush types is 1-3 today, all SHADOW-origin.
  const { rows } = await query(`
    SELECT COUNT(*) as n, AVG(actual_pnl)::float as ev
    FROM active_setups
    WHERE setup_type = $1 AND origin_status IN ('ACTIVE','SHADOW')
      AND resolution IN ('TARGET_HIT','STOP_HIT','TIME_EXPIRED') AND actual_pnl IS NOT NULL
  `, [setupType]);
  const n = +rows[0].n, ev = rows[0].ev != null ? +rows[0].ev : null;
  if (n < 20) return { status: 'SHADOW', reason: 'NEW_SIGNAL_UNDER_LIVE_EVALUATION', liveN: n, liveEv: ev };
  if (ev != null && ev < -5) return { status: 'SHADOW', reason: 'PERFORMANCE_BELOW_THRESHOLD', liveN: n, liveEv: ev };
  // Globex pause REMOVED 2026-09-28 (see detectGlobexSetup()'s own GLOBEX_PAUSED removal in
  // acd.js for the full reasoning -- this was the companion override for this file's separate
  // GLOBEX_FLUSH_LONG/SHORT/REVERSAL_* insert path, added by DeepSeek code review 2026-09-16
  // the same day the main pause shipped, since detectGlobexSetup()'s pause never touched this
  // file's own candidates loop).
  return { status: 'ACTIVE', reason: null, liveN: n, liveEv: ev };
}

export async function detectGlobexFlush(io) {
  try {
    const nowET = new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' }));
    const totalMins = nowET.getHours() * 60 + nowET.getMinutes();
    const todayET = nowET.toLocaleDateString('en-CA', { timeZone: 'America/New_York' });

    // Active window: 4:00 PM ET through 9:30 AM ET the next day (nearly the whole non-RTH
    // period) -- the departure check itself only fires right at close, but the continuous watch
    // afterward needs to keep running all night.
    const inWindow = totalMins >= DEPARTURE_CHECK_START_MOD || totalMins < WATCH_END_ET_MIN;
    if (!inWindow) return;

    const departureDay = resolveDepartureDay(todayET, totalMins);
    if (_cache.departureDay !== departureDay) {
      _cache = { departureDay, adr20: await getCausalAdr20(departureDay) };
    }
    const adr20 = _cache.adr20;
    const resolutionThreshold = adr20 != null ? THRESH_ADR * adr20 : RESOLUTION_THRESHOLD;

    // Cheap existence check FIRST -- has any GLOBEX_FLUSH*/GLOBEX_FLUSH_REVERSAL* row already
    // fired for this departure day? If so, tonight is done, skip the (relatively) more expensive
    // departure/balance/resolution re-derivation below. This replaces the old in-memory
    // firedForDeparture flag with a real DB check -- restart-safe, and ON CONFLICT DO NOTHING
    // below remains a second safety net regardless.
    const alreadyFired = await query(
      `SELECT 1 FROM active_setups WHERE trade_date=$1 AND setup_type = ANY($2::text[]) LIMIT 1`,
      [departureDay, ALL_SETUP_TYPES]
    );
    if (alreadyFired.rows.length) return;

    // Re-derived fresh every poll, never cached -- restart-safe by construction, matching
    // rthFlushDetector.js's own trigger-detection design exactly (see the header comment above).
    const departure = await findDeparture(departureDay);
    if (!departure) return;

    // Step 2: watch continuously from the departure bar through now for balance + resolution.
    const barsQ = await query(`
      SELECT ts, open::float, high::float, low::float, close::float,
             COALESCE(bid_volume,0)+COALESCE(ask_volume,0) as volume,
             (EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts))::int as mod
      FROM price_bars_primary WHERE symbol='NQ' AND ts > $1
        AND (EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) < 570 OR EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) > 959)
      ORDER BY ts ASC
    `, [departure.ts]);
    const postBars = barsQ.rows;
    if (postBars.length < 31) return;

    const res = computeBalanceAndResolution(postBars, resolutionThreshold);
    if (!res) return;

    const long = res.resolutionDir === 'UP';
    const mode = departure.dir === res.resolutionDir ? 'CONTINUATION' : 'REVERSAL';
    const setupType = mode === 'CONTINUATION' ? `GLOBEX_FLUSH_${long ? 'LONG' : 'SHORT'}` : `GLOBEX_FLUSH_REVERSAL_${long ? 'LONG' : 'SHORT'}`;

    const resolutionBar = postBars[res.resolutionIdx];
    const resolutionMod = resolutionBar.ts.getUTCHours() * 60 + resolutionBar.ts.getUTCMinutes();
    const isPremkt = resolutionMod >= PREMKT_START_ET_MIN && resolutionMod < WATCH_END_ET_MIN;

    // 2026-12-15 clock-split rule (Look 1571):
    //   - Before 07:00 ET (Asia/London): REV only + fast 30m snap (>= 0.13 ADR20), 240m hold
    //   - 07:00-09:25 ET (US Pre-Market): CONT only, hold to 09:25 ET
    if (isPremkt && mode !== 'CONTINUATION') return;
    if (!isPremkt && mode !== 'REVERSAL') return;

    if (!isPremkt && adr20 != null) {
      const winStart = Math.max(0, res.resolutionIdx - 30);
      let hi30 = -Infinity, lo30 = Infinity;
      for (let i = winStart; i <= res.resolutionIdx; i++) {
        hi30 = Math.max(hi30, postBars[i].high);
        lo30 = Math.min(lo30, postBars[i].low);
      }
      if ((hi30 - lo30) < MIN_REV_SPEED_30M_ADR * adr20) return;
    }

    const entry = res.entryPrice;
    const stop = res.stopPrice;
    const target = long ? entry + T1_PLACEHOLDER_DIST : entry - T1_PLACEHOLDER_DIST;
    const firedAt = formatNaiveEt(resolutionBar.ts);

    const capDate = new Date(`${addOneCalendarDay(departureDay)}T09:25:00Z`);
    const exitDate = isPremkt
      ? capDate
      : new Date(Math.min(resolutionBar.ts.getTime() + REV_HOLD_MINUTES * 60000, capDate.getTime()));
    const expiresAt = formatNaiveEt(exitDate);

    // Benched (2026-12-15): keep strictly SHADOW (zero live orders / never ACTIVE).
    const live = { status: 'SHADOW', reason: BENCHED_SHADOW_REASON };
    const gateResult = await checkStandardLiveGates({ direction: long ? 'LONG' : 'SHORT', setupType });
    if (gateResult.forceShadow && gateResult.reason) {
      live.reason = gateResult.reason;
    }
    const label = isPremkt
      ? `value-departure (${departure.dir}) premkt CONT (>=07:00 ET, 0.08 ADR), hold 09:25`
      : `value-departure (${departure.dir}) overnight REV (<07:00 ET, fast>=0.13 ADR), 240m hold`;
    const fireTags = await computeFireTags(departureDay, 'GLOBEX', totalMins);
    const ins = await query(`
      INSERT INTO active_setups (
        trade_date, setup_type, fired_at, expires_at, status, origin_status,
        entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label,
        price_at_detection, suppression_reason, ${FIRE_TAG_COLS.join(', ')}, bet_class
      ) VALUES ($1,$2,$3,$9,$6,$6,$4,$4,$5,$8,$10,$4,$7,
        ${FIRE_TAG_COLS.map((_, i) => `$${11 + i}`).join(', ')},
        $${11 + FIRE_TAG_COLS.length})
      ON CONFLICT DO NOTHING
      RETURNING id, trade_date, fired_at::text as fired_at, entry_zone_low, stop_level, t1_level, t1_label
    `, [departureDay, setupType, firedAt, entry, stop, live.status, live.reason, target, expiresAt,
        label, ...fireTagValues(fireTags), getBetClass(setupType)]);

    if (ins.rows[0]) {
      try { await tagRotation65ptGateShadow(ins.rows[0].id, long ? 'LONG' : 'SHORT'); } catch (_) {}
      try { await dropToTimeline(ins.rows[0]); } catch (_) {}
    }
  } catch (err) {
    console.error('[globexFlushDetector] error:', err.message);
  }
}
