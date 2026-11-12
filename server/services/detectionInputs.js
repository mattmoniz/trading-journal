// Detection-pass inputs (Fable audit F32 step 3, 2026-11-12): the reads of runDetectionCycle() in server/routes/acd.js move here one group at a time, VERBATIM
// (same SQL, same parameters, same order, same per-query .catch, same day-stable memo), and each group returns a NAMED object instead of a positional
// Promise.all array (cv-088). Reads stay lazy: a group is called exactly where the cycle called it before, so the read set of a pass is unchanged
// (golden replay, cv-117). A later step can swap these functions for a historical provider (F32 step 8).
import { query } from '../db.js';
import { getCached, setCached, DAY_CACHE_TTL } from './acdShared.js';
import { computeVolumeProfileForRange } from './developingValueService.js';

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
