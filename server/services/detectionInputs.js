// Detection-pass inputs (Fable audit F32 step 3, 2026-11-12): the reads of runDetectionCycle() in server/routes/acd.js move here one group at a time, VERBATIM
// (same SQL, same parameters, same order, same per-query .catch, same day-stable memo), and each group returns a NAMED object instead of a positional
// Promise.all array (cv-088). Reads stay lazy: a group is called exactly where the cycle called it before, so the read set of a pass is unchanged
// (golden replay, cv-117). A later step can swap these functions for a historical provider (F32 step 8).
import { query } from '../db.js';
import { getCached, setCached, DAY_CACHE_TTL } from './acdShared.js';
import { computeVolumeProfileForRange } from './developingValueService.js';
import { getLatestBars } from './priceRetrieval.js';

/** Rolling composite level inputs of the RTH level-fade block (moved from acd.js ~3761-3864). Returns the ten query results by name plus the two cache reads the caller reconciles. */
export async function loadLevelInputs({ todayET, etMinNow }) {
  // Day-stable memo (2026-10-19, query profiler): these values cannot change once formed, yet each was re-queried against the
  // price-bar view on EVERY detection poll (pdIbQ ~3.3 s, ib10Q ~2.5 s, ibTodayQ/or*Q ~2.3 s each) -- the bulk of a ~10 s pass.
  // `minEt` = earliest ET minute at which the value is safely FINAL: cached only from there on, so a call made in the few
  // seconds before the window's last bar is ingested can never freeze a value that is missing that bar for the rest of the day.
  // An empty/failed result is never cached (the original per-query .catch(() => ({ rows: [] })) behaviour is unchanged).
  const stableOfDay = async (name, run, minEt = 0) => {
    const hit = etMinNow >= minEt ? getCached(todayET, 'stable:' + name, DAY_CACHE_TTL) : null;
    if (hit != null) return hit;
    const r = await run();
    return (etMinNow >= minEt && r?.rows?.length) ? setCached(todayET, 'stable:' + name, r) : r;
  };
  const cachedLP = getCached(todayET, 'lpAll');
  const cached2DPOC = getCached(todayET, '2dPOC', DAY_CACHE_TTL);
  const [or5Q, pdIbQ, pdOrQ, ib10Q, ibTodayQ, or10Q, or15Q, or30Q, lpQ, poc2Q] = await Promise.all([
    query(`SELECT MAX(orh) as hi, MIN(orl) as lo FROM (SELECT or_high::float as orh, or_low::float as orl FROM acd_daily_log WHERE trade_date < $1 AND or_high IS NOT NULL ORDER BY trade_date DESC LIMIT 5) t`, [todayET]).catch(() => ({ rows: [] })),
    // Bounded lower end (2026-07-15, matches the same fix applied elsewhere this
    // session) — an unbounded ts::date < $1 lookback in the inner MAX(ts::date)
    // subquery forces price_bars_primary's dedup view to consider far more history
    // than needed before it can find the max; 288ms -> 126ms, identical result.
    // BETWEEN 570 AND 629 (not 630) — found 2026-07-16 via Gemini + independently
    // verified: this fallback used to include bar 630 (10:30:00-10:30:59, one
    // minute PAST the true 60-min IB close), while scripts/compute_levels.js's
    // canonical PD_IB_MID (the value level_prices actually gets populated with)
    // correctly stops at 629. The mismatch meant this live fallback's pdIbMid could
    // differ slightly from the real level, and when level_prices.PD_IB_MID loaded
    // mid-session and superseded the fallback (lp.PD_IB_MID ?? pdIbMid, ~line 4825),
    // the level value could shift, firing what looked like a "new" setup with a
    // fake 50-60min retroactive detection lag (root cause of PD_IB_MID_FADE_SHORT's
    // recurring lag in docs/OPEN_THREADS.md's execution-quality thread).
    stableOfDay('pdIbQ', () => query(`SELECT MAX(high)::float as ibh, MIN(low)::float as ibl FROM price_bars_primary WHERE symbol='NQ' AND ts::date = (SELECT MAX(ts::date) FROM price_bars_primary WHERE symbol='NQ' AND ts::date < $1 AND ts::date >= $1::date - 30 AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 629) AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 629`, [todayET]).catch(() => ({ rows: [] }))),
    query(`SELECT or_high::float, or_low::float FROM acd_daily_log WHERE trade_date < $1 ORDER BY trade_date DESC LIMIT 1`, [todayET]).catch(() => ({ rows: [] })),
    // Bounded lower end (2026-07-15, same fix as pdIbQ above) — unbounded
    // ts::date < $1 in the inner DISTINCT lookback forces a full historical scan
    // before the ORDER BY...LIMIT 10 can apply.
    stableOfDay('ib10Q', () => query(`
      SELECT AVG((ibh + ibl) / 2.0)::float as mid FROM (
        SELECT MAX(high)::float as ibh, MIN(low)::float as ibl
        FROM price_bars_primary
        WHERE symbol='NQ' AND ts::date IN (
          SELECT DISTINCT ts::date FROM price_bars_primary
          WHERE symbol='NQ' AND ts::date < $1 AND ts::date >= $1::date - 30
            AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 629
          ORDER BY ts::date DESC LIMIT 10
        ) AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 629
        GROUP BY ts::date
      ) t
    `, [todayET]).catch(() => ({ rows: [] }))),
    // Today's IB high/low — only valid after IB closes at 10:30 (etMinNow >= 630)
    etMinNow >= 630 ? stableOfDay('ibTodayQ', () => query(`
      SELECT MAX(high)::float as ibh, MIN(low)::float as ibl
      FROM price_bars_primary
      WHERE symbol='NQ' AND ts >= $1::date AND ts < $1::date + 1
        AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 629
    `, [todayET]).catch(() => ({ rows: [] })), 632) : Promise.resolve({ rows: [] }),
    // Today's OR10/OR15/OR30 high/low, each self-gated to its own formation window
    // (bars 570..570+N-1, available at 570+N) — added 2026-08-12 alongside the OR5
    // rename, per docs/OR_LENGTH_SEASONALITY_SPEC.md. Mirrors ibTodayQ's pattern
    // exactly (real-time bar query, not level_prices, since these same-day-forming
    // windows may not have a level_prices row yet mid-session).
    etMinNow >= 580 ? stableOfDay('or10Q', () => query(`
      SELECT MAX(high)::float as orh, MIN(low)::float as orl
      FROM price_bars_primary
      WHERE symbol='NQ' AND ts >= $1::date AND ts < $1::date + 1
        AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 579
    `, [todayET]).catch(() => ({ rows: [] })), 582) : Promise.resolve({ rows: [] }),
    etMinNow >= 585 ? stableOfDay('or15Q', () => query(`
      SELECT MAX(high)::float as orh, MIN(low)::float as orl
      FROM price_bars_primary
      WHERE symbol='NQ' AND ts >= $1::date AND ts < $1::date + 1
        AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 584
    `, [todayET]).catch(() => ({ rows: [] })), 587) : Promise.resolve({ rows: [] }),
    etMinNow >= 600 ? stableOfDay('or30Q', () => query(`
      SELECT MAX(high)::float as orh, MIN(low)::float as orl
      FROM price_bars_primary
      WHERE symbol='NQ' AND ts >= $1::date AND ts < $1::date + 1
        AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 599
    `, [todayET]).catch(() => ({ rows: [] })), 602) : Promise.resolve({ rows: [] }),
    // All static levels from level_prices — single batch query, cached daily.
    // Replaces individual PW_HIGH/PW_LOW, PM_VAH, etc. queries.
    // OR5_HIGH/OR5_LOW/IB_HIGH/IB_LOW/IB_MID/OR5_MID stay as real-time bar values
    // because compute_levels.js may not have run yet during the live session.
    cachedLP ? Promise.resolve(null) : query(
      `SELECT level_name, price::float FROM level_prices WHERE trade_date=$1`,
      [todayET]
    ).catch(() => ({ rows: [] })),
    // 2-day composite POC (POC of combined last-2-session RTH volume profile)
    // Fixed 2026-09-05 (finding #0, see getGlobalCalib's header near line 113) --
    // getCached returns null on a miss, never undefined, so `!== undefined` always
    // skipped this query. `!= null` here AND at the reconciliation below (~line
    // 8033) correctly treats a miss as a miss -- both must agree since they read
    // the same `cached2DPOC` value at two points around the same Promise.all.
    cached2DPOC != null ? Promise.resolve(null) : (async () => {
      const last2Q = await query(`
        SELECT DISTINCT ts::date::text as d FROM price_bars_primary
        WHERE symbol='NQ' AND ts::date < $1
          AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 959
        ORDER BY d DESC LIMIT 2
      `, [todayET]);
      const dates = last2Q.rows.map(r => r.d);
      if (dates.length < 2) return { rows: [] };
      const profile = await computeVolumeProfileForRange(query, { startDate: dates[dates.length - 1], endDate: dates[0] });
      return { rows: profile ? [{ poc: profile.poc }] : [] };
    })().catch(() => ({ rows: [] })),
  ]);
  return { or5Q, pdIbQ, pdOrQ, ib10Q, ibTodayQ, or10Q, or15Q, or30Q, lpQ, poc2Q, cachedLP, cached2DPOC };
}

/** performance_audit reads behind liveStats of the RTH level-fade block, made on a day-cache miss only (moved from acd.js ~3859-3957). Named result (cv-088). */
export async function loadLevelFadeStatsInputs() {
  const [statsQ, monQ, optStopQ, dtaQ, setupStatusQ, confluencePairQ, exhaustionCalibQ] = await Promise.all([
    query(`
      SELECT DISTINCT ON (signal_name) signal_name,
        sample_size, win_rate::float, ev_per_trade::float,
        p50_mae::float, p75_mae::float, p50_mfe::float, p75_mfe::float, notes
      FROM performance_audit
      WHERE signal_type = 'UNIFIED_BACKTEST'
        AND window_days = 9999
      ORDER BY signal_name, run_date DESC
    `).catch(() => ({ rows: [] })),
    query(`
      SELECT DISTINCT ON (signal_name) signal_name,
        sample_size, win_rate::float, ev_per_trade::float
      FROM performance_audit
      WHERE signal_type = 'MON_BACKTEST'
      ORDER BY signal_name, run_date DESC
    `).catch(() => ({ rows: [] })),
    // Directional optimal stops derived from active_setups MAE backfill.
    // Keyed by full setup_type (e.g. 'OR5_HIGH_FADE_SHORT'). Updated weekly.
    // FIXED 2026-08-03 (OPEN_DECISION live_opt_stop_reads_percentiles_not_ev_sweep):
    // this query read the raw p75_mae/p50_mfe percentile columns -- the ORIGINAL
    // calibration method from this query's creation (2026-07-05, commit a04b2fd) --
    // instead of the real EV-swept optimal_stop/optimal_target columns added 4 days
    // later (2026-07-09, de3e407, "EV-sweep targets") when update_optimal_stops.mjs
    // was upgraded. This query was never migrated, so the ENTIRE RTH level-fade
    // engine (keepLevelsAll, IB_BEARISH/BULLISH, OPEN_DRIVE, VALUE_AREA_RESPONSIVE,
    // BRACKET_BREAKOUT, FAILED_AUCTION, VWAP_MAGNET's RTH paths -- everything except
    // detectGlobexSetup(), whose separate widerOptMap query ~line 938 was already
    // correct) has been live-firing with raw MAE-p75/MFE-p50 stop/target instead of
    // the properly EV-optimized, thin-tail-guardrailed sweep result for ~1 month.
    // Confirmed live via test_invariants.mjs check [8] (real fired trades' stop
    // distances matched p75_mae, not optimal_stop) and independently verified via
    // Gemini before fixing: computeEvAtStopTarget() (imported, not reimplemented)
    // against every setup_type's real resolved trades showed 77 improve / 39 degrade
    // under the fix -- the degradations are NOT a reason to revert: they're mostly
    // low-N setups where the bug was accidentally bypassing sweepOptimalStopAndTarget's
    // thin-tail gate (a deliberate anti-overfitting guardrail) by feeding the live
    // engine a wide, in-sample-lucky percentile stop instead of the properly
    // constrained swept one. COALESCE fallback: 0 of 124 current OPTIMAL_STOP rows
    // have a NULL optimal_stop/optimal_target as of this fix, but kept as a safety
    // net for any future setup_type inserted before its first calibration run.
    query(`
      SELECT DISTINCT ON (signal_name) signal_name,
        COALESCE(optimal_stop, p75_mae)::float AS opt_stop,
        COALESCE(optimal_target, p50_mfe)::float AS opt_target
      FROM performance_audit
      WHERE signal_type = 'OPTIMAL_STOP'
      ORDER BY signal_name, run_date DESC
    `).catch(() => ({ rows: [] })),
    // Day-type × setup_type significance matrix.
    // Keyed by `{setup_type}-{day_type}`. Updated weekly by backtest_day_type_alpha.js.
    // Only non-NEUTRAL rows are actionable (N≥20, z≥1.5). Others stored for data completeness.
    query(`
      SELECT DISTINCT ON (signal_name) signal_name,
        sample_size, win_rate::float, ev_per_trade::float, recommendation, notes
      FROM performance_audit
      WHERE signal_type = 'DAY_TYPE_ALPHA'
      ORDER BY signal_name, run_date DESC
    `).catch(() => ({ rows: [] })),
    // Setup-level suppression: N≥20, EV<-$5/trade. No WR gate — catches high-WR structural losers.
    // Promoted back when recent 90-day WR≥52% and EV>$0. Updated weekly by backtest_setup_status.mjs.
    // sample_size/win_rate/ev_per_trade added 2026-07-17 — this query previously only selected
    // recommendation, so every live "EDGE: ... WR (N=...)" description string had no real source
    // to read from and several were hand-typed literals instead (some for setup types with ZERO
    // real fired trades — a direct "never fabricate a stat" violation). See liveStats._setupStats
    // below and docs/OPEN_THREADS.md for the full incident writeup.
    query(`
      SELECT DISTINCT ON (signal_name) signal_name, recommendation,
        sample_size, win_rate::float, ev_per_trade::float, notes
      FROM performance_audit
      WHERE signal_type = 'SETUP_STATUS'
      ORDER BY signal_name, run_date DESC
    `).catch(() => ({ rows: [] })),
    // Real level-pair confluence bonus data, computed weekly (full ~1.7yr level_prices
    // history, not a rolling window) by backtest_confluence.js from a genuine bar
    // simulation (not active_setups BACKFILL data). recommendation='VALIDATED_PAIR' is
    // the single source of truth for "safe to use live" -- that script already requires
    // distinctDays>=20 (the real unit of independent evidence for two static levels'
    // convergence, not touch count -- see its PAIR_MIN_DISTINCT_DAYS comment), real
    // per-pair proximity calibration (excludes VWAP/DEV_POC developing-level pairs, a
    // confirmed confound), chronological stability, and positive EV, all in one place --
    // do not re-derive or duplicate that filter logic here.
    query(`
      SELECT DISTINCT ON (signal_name) signal_name, ev_per_trade::float, sample_size, recommendation
      FROM performance_audit
      WHERE signal_type = 'CONFLUENCE_AUDIT' AND signal_name LIKE 'PAIR:%'
      ORDER BY signal_name, run_date DESC
    `).catch(() => ({ rows: [] })),
    // Live volRatio/rangeRatio cutoffs for the confluence+exhaustion interaction
    // signal — informational only (see liveStats._exhaustionCutoffs below and
    // scripts/backtest_confluence_exhaustion_interaction.mjs). RESEARCH_CLAIM
    // confluence_exhaustion_interaction is still PROVISIONAL, not a validated
    // live edge — do not use this to gate sizing/suppression.
    query(`
      SELECT notes FROM performance_audit
      WHERE signal_type = 'EXHAUSTION_SIGNAL_CALIB' AND signal_name = 'LIVE_CUTOFFS'
      ORDER BY run_date DESC LIMIT 1
    `).catch(() => ({ rows: [] })),
  ]);
  return { statsQ, monQ, optStopQ, dtaQ, setupStatusQ, confluencePairQ, exhaustionCalibQ };
}

// ---- moved from acd.js ~1150-1369 (F32 step 3, 2026-11-12, verbatim): the top-of-cycle loader (decomposition Pass 1, 2026-09-06) and its day-cached helper.
// Day-cached (strictly prior days: `ts::date < todayET`, cannot change within the day). The row object is cached whole because
// getCached() returns null on a miss and the caller reads `.rows`.
async function getPriorFiveBracketRows(todayET) {
  const hit = getCached(todayET, 'priorFiveBrackets', DAY_CACHE_TTL);
  if (hit != null) return hit;
  const r = await query(`
      WITH dates AS (
        SELECT DISTINCT ts::date as dt FROM price_bars_primary
        WHERE symbol='NQ' AND ts::date < $1
        ORDER BY dt DESC LIMIT 5
      )
      SELECT ts::date::text as trade_date,
             MAX(high)::float as or_high,
             MIN(low)::float as or_low
      FROM price_bars_primary
      WHERE symbol='NQ' AND ts::date IN (SELECT dt FROM dates)
        AND EXTRACT(hour FROM ts)*60 + EXTRACT(minute FROM ts) BETWEEN 570 AND 960
      GROUP BY ts::date
      ORDER BY trade_date DESC
    `, [todayET]);
  // F17 (2026-11-10): an empty result (a failed or not-yet-loaded read) must not be frozen for 12 h; return it uncached so the next poll retries.
  return r.rows.length > 0 ? setCached(todayET, 'priorFiveBrackets', r) : r;
}

// Fetches the 10 parallel data-source queries plus the 5 day-cached derived values
// (prior-day VA, floor pivots, PD-2 VA, prior-month VA + month-open, NL30 state) that
// runSetupDetection needs before it can do anything else. One-directional: reads inputs,
// returns a bundle, mutates nothing (the getCached/setCached calls inside are the existing
// day-cache convention, not a mutation of anything the caller owns).
export async function fetchDetectionInputs(todayET) {
  const [acdRow, arRow, ltRow, ibBarsRow, latestBarRow, volumeCtxRow, timelineRow, sessionHiLoRow, first15Row, allRthBarsRow] = await Promise.all([
    // Today's OR levels + ACD/C state
    query(`SELECT or_high::float, or_low::float, a_up_fired, a_up_level::float, c_up_confirmed, a_down_fired, a_down_level::float, c_down_confirmed FROM acd_daily_log WHERE trade_date=$1`, [todayET]),
    // Auction reads for today
    query(`SELECT opening_call_type, open_vs_prior_value FROM auction_reads WHERE trade_date=$1`, [todayET]),
    // Prior 5 bracket states using actual session High/Low (9:30–16:00). Strictly prior days => day-cached (2026-10-19: ran every poll, ~1.8 s each).
    getPriorFiveBracketRows(todayET),
    // IB bars (9:30–10:30, the real 60-min Initial Balance, matching ibHighToday/
    // ibLowToday's own BETWEEN 570 AND 629 elsewhere in this file) with bid/ask
    // volume, fed to computeIbBullBear() for the IB_BULLISH/IB_BEARISH read.
    // FIXED 2026-08-12: this previously queried BETWEEN 570 AND 599 (only the
    // first 30 min) with a comment mislabeling it "30-min OR period" — conflating
    // IB with the separate, genuinely-30-min Opening Range concept (acd_daily_log.
    // or_high/or_low). A direct test (scratch/backtest_ib_window_30v60.mjs,
    // RESEARCH_CLAIM ib_bullbear_30min_vs_60min_window_test) found the 30-min vs
    // 60-min window disagrees on bullish/bearish/neither 51% of the time (12% is an
    // outright opposite call), and the correct 60-min window produces more signals
    // at a better raw EV. See docs/OPEN_THREADS.md for the recalibration follow-up
    // this fix requires (existing SETUP_STATUS/OPTIMAL_STOP rows for IB_BULLISH/
    // IB_BEARISH were calibrated under the old, buggy 30-min classification).
    query(`
      SELECT high::float, low::float, close::float, open::float,
             COALESCE(ask_volume,0)::int as ask_vol, COALESCE(bid_volume,0)::int as bid_vol, volume::int
      FROM price_bars_primary WHERE symbol='NQ' AND ts >= $1::date AND ts < $1::date + 1
        AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 629
      ORDER BY ts
    `, [todayET]),
    // Current price + volume + bar timestamp
    getLatestBars('NQ', { limit: 1, columns: 'close::float, volume::int' }, 'runSetupDetection.latestBar').then(rows => ({
      // Reconstruct the same "UTC-labeled Date whose UTC fields equal the naive ET digits"
      // shape the raw pg driver used to hand back for this un-cast `ts` select -- downstream
      // consumers (~line 9325) call .toISOString()/.getUTCHours() on this expecting exactly
      // that naive-passthrough convention, not a true UTC instant. getLatestBars returns
      // ts::text specifically so its OWN freshness check can use etNaiveTimestampToMs()
      // correctly; this reconstructs the pre-existing Date shape from that same text.
      rows: rows.map(r => ({ ...r, ts: new Date(r.ts.replace(' ', 'T') + 'Z') })),
    })),
    // 20-bar average volume (last 20 RTH bars)
    query(`
      SELECT AVG(volume)::float as avg_vol
      FROM (SELECT volume FROM price_bars_primary WHERE symbol='NQ' AND ts >= $1::date AND ts < $1::date + 1
            AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) >= 575 ORDER BY ts DESC LIMIT 20) v
    `, [todayET]),
    // Live timeline events
    query(`SELECT setup_type, fired_time FROM acd_setup_events WHERE trade_date=$1 ORDER BY fired_time`, [todayET]),
    // Session high/low so far today (for TRT stop calculation)
    query(`SELECT MAX(high)::float as h, MIN(low)::float as l FROM price_bars_primary WHERE symbol='NQ' AND ts >= $1::date AND ts < $1::date + 1 AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 959`, [todayET]),
    // First 15 min of bars (9:30-9:45) for live opening-type classification
    query(`
      SELECT high::float, low::float, close::float, open::float
      FROM price_bars_primary WHERE symbol='NQ' AND ts >= $1::date AND ts < $1::date + 1
        AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 585
      ORDER BY ts
    `, [todayET]),
    query(`
      SELECT (EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts))::int as et_min,
             high::float, low::float, close::float, open::float, COALESCE(volume,0)::int as volume,
             COALESCE(ask_volume,0)::int as ask_vol, COALESCE(bid_volume,0)::int as bid_vol
      FROM price_bars_primary WHERE symbol='NQ' AND ts >= $1::date AND ts < $1::date + 1
        AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 959
      ORDER BY ts
    `, [todayET]),
  ]);

  // Prior day value area — cached (changes only between days)
  let pdVAH = null, pdVAL = null, pdPOC = null;
  // F10/F17 (2026-11-10): prior-day VA is day-stable (strictly prior days) so it takes the day TTL instead of re-running every 60 s; an all-null result (developing_value_log not yet written) is a miss, never a frozen value.
  const _pdVaRaw = getCached(todayET, 'pdVA', DAY_CACHE_TTL);
  const cachedPdVA = _pdVaRaw && _pdVaRaw.pdVAH != null ? _pdVaRaw : null;
  if (cachedPdVA) {
    ({ pdVAH, pdVAL, pdPOC } = cachedPdVA);
  } else {
    const priorDayQ = await query(`SELECT MAX(ts::date)::text as d FROM price_bars_primary WHERE symbol='NQ' AND ts::date < $1 AND EXTRACT(hour FROM ts) BETWEEN 9 AND 16`, [todayET]);
    const priorDay = priorDayQ.rows[0]?.d;
    if (priorDay) {
      const vaQ = await query(`
        SELECT poc::float as poc, vah::float as vah, val::float as val
        FROM developing_value_log
        WHERE trade_date = $1
      `, [priorDay]);
      if (vaQ.rows[0]) {
        pdVAH = vaQ.rows[0].vah;
        pdVAL = vaQ.rows[0].val;
        pdPOC = vaQ.rows[0].poc;
      } else {
        // fallback
        const fallbackProfile = await computeVolumeProfileForRange(query, { startDate: priorDay, endDate: priorDay });
        if (fallbackProfile) {
          pdVAH = fallbackProfile.vah;
          pdVAL = fallbackProfile.val;
          pdPOC = fallbackProfile.poc;
        }
      }
    }
    setCached(todayET, 'pdVA', { pdVAH, pdVAL, pdPOC });
  }

  // Floor pivots from prior day VA — cached
  let floorP = null, floorR1 = null, floorS1 = null;
  const cachedFloor = getCached(todayET, 'floorPivots', DAY_CACHE_TTL); // F10 (2026-11-10): derived from the day-stable prior-day VA; only ever stored when complete
  if (cachedFloor) {
    ({ floorP, floorR1, floorS1 } = cachedFloor);
  } else if (pdVAH && pdVAL && pdPOC) {
    const pdDvRes = await query(`SELECT session_high::float as hi, session_low::float as lo, session_close::float as cl FROM developing_value_log WHERE trade_date < $1 ORDER BY trade_date DESC LIMIT 1`, [todayET]);
    const pdDv = pdDvRes.rows[0];
    if (pdDv) {
      floorP = (pdDv.hi + pdDv.lo + pdDv.cl) / 3;
      floorR1 = 2 * floorP - pdDv.lo;
      floorS1 = 2 * floorP - pdDv.hi;
    }
    setCached(todayET, 'floorPivots', { floorP, floorR1, floorS1 });
  }

  // PD-2 VA levels (2-day-prior value area) — strong confluence filter
  let pd2VAH = null, pd2VAL = null;
  const _pd2Raw = getCached(todayET, 'pd2VA', DAY_CACHE_TTL); // F10/F17 (2026-11-10): day TTL, all-null is a miss
  const cachedPD2 = _pd2Raw && _pd2Raw.pd2VAH != null ? _pd2Raw : null;
  if (cachedPD2) {
    ({ pd2VAH, pd2VAL } = cachedPD2);
  } else {
    const pd2Q = await query(`
      SELECT vah::float, val::float FROM developing_value_log
      WHERE trade_date < (SELECT MAX(trade_date) FROM developing_value_log WHERE trade_date < $1)
      ORDER BY trade_date DESC LIMIT 1
    `, [todayET]);
    if (pd2Q.rows[0]) { pd2VAH = pd2Q.rows[0].vah; pd2VAL = pd2Q.rows[0].val; }
    setCached(todayET, 'pd2VA', { pd2VAH, pd2VAL });
  }

  // Prior-month VA + month open — cached (changes only between months)
  let pmVAH = null, pmVAL = null, pmPOC = null, monthOpen = null;
  // DAY_CACHE_TTL (2026-10-19): prior-month VA + this month's open cannot change within a day, but the 60 s default recomputed it (~2 s) every
  // minute. A result still missing the month open or the prior-month VA (e.g. first trading day of a month before the 9:30 bar) is treated as a
  // miss, so a not-yet-available value can never stick for the whole day.
  const _pmCached = getCached(todayET, 'pmVA', DAY_CACHE_TTL);
  const cachedPmVA = _pmCached && _pmCached.monthOpen != null && _pmCached.pmVAH != null ? _pmCached : null;
  if (cachedPmVA) {
    ({ pmVAH, pmVAL, pmPOC, monthOpen } = cachedPmVA);
  } else {
    try {
      const pmMonthBoundsQ = await query(`SELECT (date_trunc('month', CURRENT_DATE) - INTERVAL '1 month')::date::text as s, (date_trunc('month', CURRENT_DATE) - INTERVAL '1 day')::date::text as e`);
      const pmProfile = await computeVolumeProfileForRange(query, { startDate: pmMonthBoundsQ.rows[0].s, endDate: pmMonthBoundsQ.rows[0].e });
      if (pmProfile) { pmVAH = pmProfile.vah; pmVAL = pmProfile.val; pmPOC = pmProfile.poc; }
      const moQ = await query(`
        SELECT open::float as mo FROM price_bars_primary
        WHERE symbol='NQ' AND ts::date = (
          SELECT MIN(ts::date) FROM price_bars_primary
          WHERE symbol='NQ' AND date_trunc('month', ts) = date_trunc('month', CURRENT_DATE)
            AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 960
        ) ORDER BY ts LIMIT 1
      `);
      monthOpen = moQ.rows[0]?.mo || null;
    } catch (_) {}
    setCached(todayET, 'pmVA', { pmVAH, pmVAL, pmPOC, monthOpen });
  }

  // NL30 state — cached
  let nl30, nl30State, isMahBull, isMahBear;
  const cachedNL = getCached(todayET, 'nl30');
  if (cachedNL) {
    ({ nl30, nl30State, isMahBull, isMahBear } = cachedNL);
  } else {
    const nlQ = await query(`SELECT SUM(daily_score) OVER (ORDER BY trade_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW) as nl30 FROM acd_daily_log WHERE daily_score IS NOT NULL ORDER BY trade_date DESC LIMIT 1`);
    nl30 = parseInt(nlQ.rows[0]?.nl30) || 0;
    nl30State = nl30 > 9 ? 'BULLISH' : nl30 < -9 ? 'BEARISH' : 'RANGING';
    const mahQ = await query(`
      WITH nl AS (
        SELECT trade_date,
               SUM(daily_score) OVER (ORDER BY trade_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW) as nl30_val,
               ROW_NUMBER() OVER (ORDER BY trade_date DESC) as rn
        FROM acd_daily_log WHERE daily_score IS NOT NULL AND trade_date <= $1
      )
      SELECT
        SUM(CASE WHEN nl30_val > 9  THEN 1 ELSE 0 END) as bull_sessions,
        SUM(CASE WHEN nl30_val < -9 THEN 1 ELSE 0 END) as bear_sessions
      FROM nl WHERE rn <= 10
    `, [todayET]);
    isMahBull = nl30 > 15 && parseInt(mahQ.rows[0]?.bull_sessions || 0) >= 10;
    isMahBear = nl30 < -15 && parseInt(mahQ.rows[0]?.bear_sessions || 0) >= 10;
    setCached(todayET, 'nl30', { nl30, nl30State, isMahBull, isMahBear });
  }

  return {
    acdRow, arRow, ltRow, ibBarsRow, latestBarRow, volumeCtxRow, timelineRow, sessionHiLoRow, first15Row, allRthBarsRow,
    pdVAH, pdVAL, pdPOC, floorP, floorR1, floorS1, pd2VAH, pd2VAL,
    pmVAH, pmVAL, pmPOC, monthOpen, nl30, nl30State, isMahBull, isMahBear,
  };
}
