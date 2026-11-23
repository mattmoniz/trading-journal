// Shared rigor diagnostic: day-clustering + 3-way chronological sign-stability.
//
// Written independently three times on 2026-07-14 (backtest_setup_status.mjs,
// mine_minutebar_conditions.mjs, patternScannerService.js's mineLevelFades()) before being
// centralized here — the exact kind of inconsistency this module exists to prevent. Any new
// pattern-mining or setup-calibration script should import this rather than reimplementing it.
//
// What it catches (both found in real discoveries this session, not hypothetical):
//   - Day-clustering: N inflated by a handful of sessions (the CAM_R4/CAM_S3 bug — a "sample"
//     that's really 5-10 sessions sliced many times, not independent instances).
//   - Sign instability: EV/hit-rate flips across chronological thirds of its own history — can
//     mean genuinely degrading OR genuinely improving, this only flags that the average may not
//     be a persistent number, it does not diagnose which direction.
//
// Deliberately informational only — callers should NEVER let this feed an ACTIVE/SUPPRESS or
// promote/demote decision automatically. Surface it (a color dot, a status tag, a notes field),
// let a human or a separate classification step (like backtest_setup_status.mjs's
// classifyTrend()) decide what a flip actually means.
//
// events: array of arbitrary objects, each representing one instance (a trade, a touch, a
// day-level observation — whatever the caller's unit of analysis is).
// options.dateField: property name holding a per-event date string, for the clustering check.
// options.pnlFn: (event) => number. Sign of this value is what the stability check tracks —
// pass real dollar/point PnL where there is one; for a pure hit-rate claim with no $ concept
// (e.g. TOD_PATTERN's "closes up X% of days"), pass a +1/-1 hit/miss proxy instead.
// options.filterFn: optional (event) => boolean. If provided, only events passing the filter
// are evaluated (e.g. for regime-conditioned chronological stability).
export function computeRigor(rawEvents, { dateField = 'date', pnlFn, filterFn } = {}) {
  const events = filterFn ? rawEvents.filter(filterFn) : rawEvents;
  if (!events.length) return { distinctDates: 0, top5DayPct: null, stable: null, thirds: null, boundaryStraddle: null, clustered: false, clean: null, zScores: null, zTrend: null };

  const perDay = new Map();
  for (const e of events) {
    const d = e[dateField];
    perDay.set(d, (perDay.get(d) || 0) + 1);
  }
  const counts = [...perDay.values()].sort((a, b) => b - a);
  const top5DayPct = +(100 * counts.slice(0, 5).reduce((a, b) => a + b, 0) / events.length).toFixed(1);
  const clustered = top5DayPct > 50;

  const third = Math.floor(events.length / 3);
  let stable = null, thirds = null, boundaryStraddle = null, zScores = null, zTrend = null;
  if (third >= 5) {
    const g1 = events.slice(0, third), g2 = events.slice(third, 2 * third), g3 = events.slice(2 * third);
    const evOf = g => g.reduce((s, e) => s + pnlFn(e), 0) / g.length;
    const ev1 = evOf(g1), ev2 = evOf(g2), ev3 = evOf(g3);
    const overallSign = Math.sign(events.reduce((s, e) => s + pnlFn(e), 0));
    stable = [ev1, ev2, ev3].every(v => Math.sign(v) === overallSign);
    thirds = { ev1: +ev1.toFixed(2), ev2: +ev2.toFixed(2), ev3: +ev3.toFixed(2) };

    // 2026-08-04 (OPEN_DECISION add_z_score_trend_to_rigor_stability_gate): `stable`
    // collapses each third to a boolean same-sign check, so two setup_types that both pass
    // it identically can still have very different underlying trajectories -- one genuinely
    // strengthening (GLOBEX_VWAP_MAGNET_LONG's real per-third z-score went 1.49->2.84->3.02),
    // the other eroding toward noise (its RTH sibling went 2.46->1.78->0.94) -- both "stable",
    // neither distinguishable from the boolean alone. z-score here is each third's mean
    // divided by its own standard error (mean / (stdDev / sqrt(n))) -- a standard one-sample
    // z/t-stat, capturing both magnitude AND sample confidence, not just EV's raw point value.
    // Informational only, matching this module's own convention -- never feeds `clean`.
    const zOf = g => {
      const vals = g.map(pnlFn);
      const n = vals.length;
      const mean = vals.reduce((a, b) => a + b, 0) / n;
      if (n < 2) return null;
      const variance = vals.reduce((s, v) => s + (v - mean) ** 2, 0) / (n - 1);
      const sd = Math.sqrt(variance);
      if (!sd) return null; // zero variance -- z undefined, not zero
      return mean / (sd / Math.sqrt(n));
    };
    const z1 = zOf(g1), z2 = zOf(g2), z3 = zOf(g3);
    zScores = {
      z1: z1 != null ? +z1.toFixed(2) : null,
      z2: z2 != null ? +z2.toFixed(2) : null,
      z3: z3 != null ? +z3.toFixed(2) : null,
    };
    if (z1 != null && z2 != null && z3 != null) {
      zTrend = z3 > z2 && z2 > z1 ? 'STRENGTHENING' : z3 < z2 && z2 < z1 ? 'DECAYING' : 'MIXED';
    }

    // 2026-08-17 (OPEN_DECISION computerigor_stable_clustered_independence_gap): the
    // clustered check (top5DayPct, by DAY) and stable check (sign consistency, by EVENT
    // POSITION) operate at different granularities and aren't independent -- a single
    // dominant dateField entity holding ~33-50% of events is chronologically contiguous
    // enough to straddle a third-boundary, propping up two adjacent thirds' sign at once
    // while staying under the 50% clustering bar (clustered=false). Informational only --
    // does NOT feed `clean` in this pass (see below). Finds the dominant (by count)
    // dateField entity and checks whether its event indices span more than one third.
    // One-entity check: can miss a co-dominant pair where neither is individually dominant
    // but each straddles a different boundary -- acceptable for an informational flag,
    // revisit if this is ever wired into `clean`.
    const idxByDate = new Map();
    events.forEach((e, i) => {
      const d = e[dateField];
      if (!idxByDate.has(d)) idxByDate.set(d, []);
      idxByDate.get(d).push(i);
    });
    let dominantIdxs = null, dominantCount = 0;
    for (const idxs of idxByDate.values()) {
      if (idxs.length > dominantCount) { dominantIdxs = idxs; dominantCount = idxs.length; }
    }
    const bucketsTouched = new Set(dominantIdxs.map(i => (i < third ? 0 : i < 2 * third ? 1 : 2)));
    boundaryStraddle = bucketsTouched.size > 1;
  }

  return {
    distinctDates: perDay.size,
    top5DayPct,
    clustered,
    stable,
    thirds,
    boundaryStraddle,
    zScores,
    zTrend,
    clean: stable === true && !clustered, // the single "trust this" bit — both checks must pass
    // deliberately NOT: clean = stable === true && !clustered && !boundaryStraddle. Not yet
    // wired -- see the OPEN_DECISION above. Tightening `clean` here would ripple into every
    // current consumer (including the SETUP_STATUS_DOW gate fixed 2026-08-17) and needs its
    // own dedicated audit before gating anything. zTrend is even further out from `clean` --
    // purely descriptive (emerging vs. decaying), never a gate input.
  };
}

// Convenience for building the JSONB `context`/`notes` payload consistently across callers.
export function rigorContext(rigor) {
  return {
    distinct_dates: rigor.distinctDates,
    top5_day_pct: rigor.top5DayPct,
    three_way_stable: rigor.stable,
    thirds: rigor.thirds,
    boundary_straddle: rigor.boundaryStraddle,
    z_scores: rigor.zScores,
    z_trend: rigor.zTrend,
    clean: rigor.clean,
  };
}

// Held-out replication check for "top-K selected from a sweep, then rigor-checked"
// findings -- a DIFFERENT failure mode from computeRigor()'s day-clustering/chronological
// checks, which only look INSIDE the selected bucket and cannot see that the bucket
// itself was cherry-picked from a wider surface. computeRigor() checking a selected
// bucket's own internal stability says nothing about whether picking the biggest mover
// out of 48 candidates was itself the whole "effect."
//
// Origin: Opus Audit #4 (2026-07-21, docs/OPUS_AUDIT_PROMPT_4.md /
// scratch/opus_audit_4_results.md), built after the exact failure it's meant to catch
// happened for real the same day -- `volume_confirmed_candle_pattern_low_vol_trap`
// selected the 6 largest-effect-size setup_types out of 48, found a clean +$25/trade
// signal, and it reversed under held-out replication (-$10.26 on the remaining 42).
// That manual check (scratch/fair_test_volconf.mjs) is the pattern this generalizes --
// this is the second time that exact check was hand-written (also done ad hoc for
// regime_c_persistence_debunked_placebo_test and globex_large_moves_start_near_pit_safe_levels)
// before being centralized here, same "written 3x, then shared" precedent as computeRigor()
// itself.
//
// units: the FULL population a selection was drawn from (e.g. all 64 setup_types), one
// entry per unit. Each unit needs a stable identifying key.
// options.idFn: (unit) => id. Must match the ids in `selectedIds`.
// options.metricFn: (unit) => { n, value } | null. `value`'s SIGN is what's being tested
// for replication (an EV delta, a WR difference -- whatever the original finding's
// headline number was); `n` is that unit's sample size for pooling weight. Return null
// for a unit that can't be scored (e.g. N too thin) -- it's excluded from both pools.
// selectedIds: the ids that were selected for the original finding (e.g. the top-K by
// effect size) -- NOT recomputed here, pass in exactly what was actually used.
//
// Returns pooled (N-weighted) selected vs. held-out stats, the held-out favorable
// fraction (what share of the NON-selected units still point the claimed direction),
// and a single `replicates` boolean (same sign pooled AND held-out favorable
// fraction >= 50%) -- deliberately a stricter bar than computeRigor()'s `clean`, since
// this is checking for a coincidence of selection, not measurement noise.
// Economic breakeven win rate: (stopPts + 1) / (stopPts + targetPts). The "+1" is the $2
// round-trip commission expressed in point-equivalents at MNQ's $2/pt (see CLAUDE.md's MNQ
// commission hard rule) -- a win rate below this means the setup is losing money even though
// it's "winning" more often than not, since commission eats the edge. Extracted from
// backtest_day_type_alpha.js 2026-09-13 (its own first consumer) so a second calibration
// script needing the same real-money-breakeven test doesn't reimplement it by hand --
// matches this file's own "written independently, then centralized" precedent above.
export function breakevenWr(stopPts, targetPts) { return (stopPts + 1) / (stopPts + targetPts); }

// Deterministic string hash -> uint32 seed (mulberry32), so a bootstrap using it is
// reproducible run-to-run given identical underlying data. Also extracted from
// backtest_day_type_alpha.js 2026-09-13 (DeepSeek code review: an unseeded Math.random()
// let a cell's CI, and therefore its live recommendation, flip between NEUTRAL/SIZE_DOWN/
// SUPPRESS week-to-week from pure Monte Carlo noise alone, with no actual change in the
// underlying trades).
export function hashSeed(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
export function mulberry32(seed) {
  let a = seed;
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Collapses correlated confluence-cluster siblings into ONE representative event each, before
// any confidence-interval math runs -- added 2026-09-22 (OPEN_DECISION
// ml_silo_deepseek_followup_review_parked_20260921, DeepSeek's #1-ranked finding, user
// decision: keep every sibling firing and scoring individually with its own real P&L -- ONLY
// fix how confident the CI math claims to be, don't touch training/scoring). Real, measured
// risk: sibling rows sharing a cluster_touch_id agree on win/loss 85.7% of the time (vs. 50%
// if independent) -- treating each sibling as its own independent event in a confidence
// calculation overstates how much real, independent evidence actually exists.
//
// Day-blocking (dayBlockedBootstrapCI below) alone does NOT fix this: it protects against
// cross-day serial correlation (a trending day affecting several UNRELATED trades), but a
// day's own contribution to the resampled mean is still weighted by its raw row count, so a
// day containing one big correlated cluster (say, 7 siblings) still casts 7 votes instead of
// the ~1 real independent event it actually represents. This function fixes that specific gap
// by collapsing each cluster to its own mean PnL (one row) BEFORE day-blocking runs, so the
// two correlation sources (day-level, cluster-level) are each corrected by the mechanism built
// for it, not just the one that happens to be handled already.
//
// events: array of {[dateField]: string, pnl: number, clusterField?: string|null}. A null/
// undefined clusterField is treated as its own singleton, not merged with other nulls.
export function collapseClusterSiblings(events, { dateField = 'date', clusterField = 'cluster_touch_id' } = {}) {
  const byCluster = new Map();
  const singletons = [];
  for (const e of events) {
    const c = e[clusterField];
    if (c == null) { singletons.push(e); continue; }
    if (!byCluster.has(c)) byCluster.set(c, []);
    byCluster.get(c).push(e);
  }
  const collapsed = singletons.map((e) => ({ [dateField]: e[dateField], pnl: e.pnl }));
  for (const group of byCluster.values()) {
    const meanPnl = group.reduce((s, e) => s + e.pnl, 0) / group.length;
    collapsed.push({ [dateField]: group[0][dateField], pnl: meanPnl });
  }
  return collapsed;
}

// Day-blocked bootstrap 95% CI on mean PnL: resamples whole trading DAYS with replacement
// (not individual trades), correctly handling day-clustering/correlated trades within a
// session -- a naive per-trade bootstrap treats same-day trades as independent, which they
// are not (this codebase's own dry-runs found day-clustering is rampant even at N=50-170).
// events: array of {[dateField]: string, pnl: number}. seedKey: a string identifying this
// specific population (e.g. a signal_name) -- combined with the actual dates/pnls so the
// seed changes if the underlying trades change but stays fixed for an unchanged population
// (order-independent: pnls are sorted before hashing).
export function dayBlockedBootstrapCI(events, seedKey, { dateField = 'date', iters = 2000, level = 0.95 } = {}) {
  // 2026-11-23: skip events without a finite pnl (a null crashed the nightly ML walk-forward rigor step at .toFixed); identical output when every pnl is finite.
  events = (events || []).filter((e) => e != null && e.pnl != null && Number.isFinite(Number(e.pnl)));
  const byDate = new Map();
  for (const e of events) { const d = e[dateField]; if (!byDate.has(d)) byDate.set(d, []); byDate.get(d).push(e.pnl); }
  const dateGroups = [...byDate.values()];
  const sortedPnls = events.map(e => e.pnl).sort((a, b) => a - b).map(p => p.toFixed(2)).join(',');
  const rand = mulberry32(hashSeed(`${seedKey}|${dateGroups.length}|${sortedPnls}`));
  const means = [];
  for (let i = 0; i < iters; i++) {
    const resampled = [];
    for (let k = 0; k < dateGroups.length; k++) resampled.push(...dateGroups[Math.floor(rand() * dateGroups.length)]);
    means.push(resampled.reduce((a, c) => a + c, 0) / resampled.length);
  }
  means.sort((a, b) => a - b);
  const alpha = (1 - level) / 2;
  const loIdx = Math.max(0, Math.floor(Math.round(iters * alpha * 1e9) / 1e9));
  const hiIdx = Math.min(iters - 1, Math.floor(Math.round(iters * (1 - alpha) * 1e9) / 1e9));
  return { lo: means[loIdx], hi: means[hiIdx] };
}

// Day-blocked bootstrap 95% CI on the DIFFERENCE between two groups' mean PnL (e.g. a
// tercile spread, a signed-vs-unsigned feature comparison) -- added 2026-09-24 per Opus
// Audit #14's illustrative tercile check (scratch/opus_audit_14_ml_strategy_results.md
// section 2.3), generalized here rather than hand-rolled once, since the audit itself
// flags this exact shape ("terciles of a signed feature, T3-T1, day-blocked CI") as a
// pattern worth reusing for future feature-signing checks, not a one-off.
//
// Resamples whole trading DAYS with replacement (same day-clustering correction as
// dayBlockedBootstrapCI above), and on each iteration recomputes mean(groupB) -
// mean(groupA) using whichever group-A/group-B trades happen to fall on the resampled
// days -- this preserves real day-level correlation for BOTH groups jointly, unlike
// bootstrapping each group's CI independently and subtracting (which would overstate
// the delta's precision by ignoring shared-day correlation between the two groups).
// events: array of {[dateField]: string, [groupField]: any, pnl: number}.
export function dayBlockedBootstrapDeltaCI(events, seedKey, {
  dateField = 'date', groupField = 'group', groupA, groupB, iters = 2000,
} = {}) {
  const byDate = new Map();
  for (const e of events) {
    const d = e[dateField];
    if (!byDate.has(d)) byDate.set(d, []);
    byDate.get(d).push(e);
  }
  const dateGroups = [...byDate.values()];
  const sortedPnls = events.map(e => e.pnl).sort((a, b) => a - b).map(p => p.toFixed(2)).join(',');
  const rand = mulberry32(hashSeed(`${seedKey}|delta|${dateGroups.length}|${sortedPnls}`));
  const deltas = [];
  for (let i = 0; i < iters; i++) {
    const aVals = [];
    const bVals = [];
    for (let k = 0; k < dateGroups.length; k++) {
      const day = dateGroups[Math.floor(rand() * dateGroups.length)];
      for (const e of day) {
        if (e[groupField] === groupA) aVals.push(e.pnl);
        else if (e[groupField] === groupB) bVals.push(e.pnl);
      }
    }
    if (aVals.length === 0 || bVals.length === 0) continue;
    const meanA = aVals.reduce((s, v) => s + v, 0) / aVals.length;
    const meanB = bVals.reduce((s, v) => s + v, 0) / bVals.length;
    deltas.push(meanB - meanA);
  }
  deltas.sort((a, b) => a - b);
  if (deltas.length < iters * 0.5) return { lo: null, hi: null, n_valid_iters: deltas.length };
  return {
    lo: deltas[Math.floor(deltas.length * 0.025)],
    hi: deltas[Math.floor(deltas.length * 0.975)],
    n_valid_iters: deltas.length,
  };
}

// Rigor-checked marginal-EV confirmation for a binary flag/gate-type shadow mechanism (added
// 2026-09-29, DeepSeek design-critique audit of the loss-prevention shadow-tag family) --
// wraps dayBlockedBootstrapDeltaCI just above with the specific "is a flagged-vs-unflagged
// split real" question this codebase's `loss-prevention-summary` endpoint needs. A POINT-
// ESTIMATE marginal (evFlagged - evUnflagged) is still just a number that could be noise on a
// given slice -- this is the same "computeRigor's tercile check can mislead on thin data, prefer
// dayBlockedBootstrapCI" lesson CLAUDE.md already documents, applied to a two-group split
// instead of a one-group trend.
//
// rows: array of {trade_date, actual_pnl} (or any object exposing a date field and a numeric
// pnl field via dateField/pnlField). flagCheck: (row) => boolean. Returns 'too_thin' below
// MIN_GROUP_N per side; otherwise 'confirmed' (flagged robustly worse -- the hypothesis every
// current mechanism in this family is built on), 'reversed' (flagged robustly BETTER -- a real,
// actionable finding, the EntryFlow-L shape, reported distinctly from plain noise), or
// 'unconfirmed' (CI straddles zero, can't yet distinguish from noise).
const MIN_GROUP_N_FOR_CONFIRMATION = 20;
export function gateSignalConfirmation(rows, flagCheck, seedKey, { dateField = 'trade_date', pnlField = 'actual_pnl' } = {}) {
  const flagged = rows.filter(flagCheck);
  const unflagged = rows.filter(r => !flagCheck(r));
  const distinctDates = new Set(rows.map(r => r[dateField])).size;
  if (flagged.length < MIN_GROUP_N_FOR_CONFIRMATION || unflagged.length < MIN_GROUP_N_FOR_CONFIRMATION) {
    return { status: 'too_thin', marginalCiLo: null, marginalCiHi: null, distinctDates };
  }
  const events = [
    ...flagged.map(r => ({ date: r[dateField], group: 'flagged', pnl: r[pnlField] })),
    ...unflagged.map(r => ({ date: r[dateField], group: 'unflagged', pnl: r[pnlField] })),
  ];
  const ci = dayBlockedBootstrapDeltaCI(events, seedKey, { dateField: 'date', groupField: 'group', groupA: 'unflagged', groupB: 'flagged', iters: 2000 });
  if (ci.lo == null) return { status: 'too_thin', marginalCiLo: null, marginalCiHi: null, distinctDates };
  let status;
  if (ci.hi < 0) status = 'confirmed';
  else if (ci.lo > 0) status = 'reversed';
  else status = 'unconfirmed';
  return { status, marginalCiLo: +ci.lo.toFixed(2), marginalCiHi: +ci.hi.toFixed(2), distinctDates };
}

export function computeReplication(units, { idFn, metricFn, selectedIds }) {
  const selectedSet = new Set(selectedIds);
  const scored = units.map(u => ({ id: idFn(u), metric: metricFn(u) })).filter(x => x.metric && Number.isFinite(x.metric.value) && x.metric.n > 0);
  const selected = scored.filter(x => selectedSet.has(x.id));
  const heldOut = scored.filter(x => !selectedSet.has(x.id));

  function pool(list) {
    const totalN = list.reduce((s, x) => s + x.metric.n, 0);
    if (totalN === 0) return { n: 0, value: null };
    const weighted = list.reduce((s, x) => s + x.metric.n * x.metric.value, 0) / totalN;
    return { n: totalN, value: +weighted.toFixed(2) };
  }

  const selectedPooled = pool(selected);
  const heldOutPooled = pool(heldOut);
  const heldOutFavorable = heldOut.filter(x => x.metric.value > 0).length;
  const heldOutFavorableFrac = heldOut.length ? +(heldOutFavorable / heldOut.length).toFixed(2) : null;

  const sameSign = selectedPooled.value != null && heldOutPooled.value != null
    && Math.sign(selectedPooled.value) === Math.sign(heldOutPooled.value) && selectedPooled.value !== 0;

  return {
    selectedPooled,
    heldOutPooled,
    heldOutN: heldOut.length,
    heldOutFavorableCount: heldOutFavorable,
    heldOutFavorableFrac,
    replicates: sameSign && heldOutFavorableFrac !== null && heldOutFavorableFrac >= 0.5,
  };
}
