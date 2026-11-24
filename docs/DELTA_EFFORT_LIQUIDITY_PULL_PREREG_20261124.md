# Delta effort behind a liquidity-pull move (prereg, written 2026-11-24 10:47 ET from `date`, BEFORE the script exists or any outcome is read)

Origin: user 2026-11-24 ("compare [the Ratio] to other indicators ... delta ... to see if the data tells us anything about direction"; "Yea run it"). Design = H3a of docs/DEPTH_RATIO_FOUNDATION_PLAN_DRAFT_20261124.md as changed by Hydrogen High J62 (scratch/hydrogen_queue_reports/J62.md), plus descriptive additions from the literature check (2026-11-24 chat). Family `delta_effort_vacuum_20261124`.

## Question in plain words
When the liquidity pull fires (a 10-bar 500V burst, |Z ROC10| > 2), was the move made with heavy one-sided aggression (buyers lifting offers on an up move) or did price run with little aggression ("free-running": the book gave way, the vacuum signature per Cont, Kukanov, Stoikov 2014)? Does that split which fires make money?
Competing predictions, both written down now, test two-sided: (a) free-running continues better (trade-driven impact is partly transient: Hasbrouck 1991, Bouchaud et al. 2004); (b) heavy effort continues better (order imbalance persists: Chordia & Subrahmanyam 2004, Lillo & Farmer 2004).

## Population (frozen)
Every TAKEN live-rule onset (30-bar lock per track) from `unified_exit_lock.explore_sessions()` + `session_onsets()` (same code as the live detector research, hr-022). RTH and Globex apart (hr-002, hr-039).

## Feature (frozen; k = 10, no other window tried)
- `effort_10[a] = s x sum_{j=a-9..a}(ask_j - bid_j) / sum_{j=a-9..a} v_j` (aggressor volume, bounded [-1, +1]; s = the onset direction). Uses bars up to and including the signal bar a (its close = the decision time; entry = Open[a+1]), so causal.
- Time-of-day norm (causal): the same quantity at EVERY bar t of the prior 20 sessions of the same track, `e_t = sign(roc_t) x sum(ask - bid) / sum(v)` over t-9..t (roc = the detector's gap-masked ROC10; bars with roc 0 skipped), pooled over clock hours within +-1 h of the onset's hour; `effort_z = (effort_10 - mean) / sd`. Onsets with fewer than 20 prior sessions or fewer than 200 pooled bars are dropped (counted).
- Terciles (causal): cutoffs = 1/3 and 2/3 quantiles of effort_z over the previous 600 onsets of the same track (expanding window not allowed); onsets before 600 prior onsets are unclassified (counted, excluded from T2).

## Outcome (frozen)
Live exit: `sim_vac` (Open[a+1] entry, stop 2.5 x EMA10(TR), 30-bar hold clamped at the hard flat, family cost 2.0 points), $ = points x 2. Day-block bootstrap B 10,000, seed 20261124.

## Counted tests: 4 (Holm alpha 0.10)
Per track (RTH, GBX): T1 day-block Spearman(effort_z, net $), two-sided; T2 bottom tercile (free-running) minus top tercile (heavy effort) $/trade, two-sided.
EXPLORE LEAD (stage A, explore 2023-04..2025-05-16) requires: Holm-adjusted p < 0.10, same sign in both chronological halves (split at the median date), beats the placebo (within-day permutation of effort_z across that day's onsets, 1,000 draws, cv-007: real |stat| above the 95th percentile), and the better tercile's own mean $/trade > 0.
MDE80 printed first for every test (2.80 x bootstrap SE).

## Stage B (forward, only if stage A shows a LEAD in some track/test; one-sided in stage A's direction)
Window 2026-06-15..2026-11-13 from the 500V bar files (dates < 2026-06-15 are NOT loaded, so the first ~20 forward sessions are warm-up only; sealed 2025-05-17..2026-06-14 never read). Only the leading track/test is counted (1 test); reported separately before / after 2026-10-11 (hr-061). PASS = p < 0.05 one-sided, same sign both sub-periods, better tercile > 0. Its own look is logged before it runs. No lead in stage A -> no stage B, and the family is parked under co-025 if its MDE is <= 0.015 ADR20 (about $14 / trade), else parked thin.

## Descriptive only (0 tests, printed, not judged)
- Hold 10 and 60 bars (same stop / entry) by effort tercile: transient vs permanent impact (does heavy effort look better early and give it back?).
- Session context: sign of s x cumulative delta from the session's first bar to a ("with the day's aggression" vs against), mean $ / trade each, crossed with effort tercile.
- Win rate, median, top-5-days share per tercile.

## What happens next (co-022)
LEAD + forward PASS -> a written filter proposal for the live liquidity pull (skip the losing tercile), Sim1 only on the user's go. LEAD + forward fail -> parked thin with the numbers. No lead -> park; the depth-for-direction line closes, depth stays only in the H2 exit forward test (read about late February 2027).

## RESULT (stage A, look 497, run 2026-11-24 ~11:00 ET by Claude; output scratch/delta_effort_20261124/explore_result.json; claim delta_effort_vacuum_20261124): NO LEAD, no stage B
Population check: 6,832 RTH + 1,930 GBX scored + 354 dropped (no 20-session prior) = 9,116, the known locked explore population; RTH mean -4.27 USD/trade as expected.
| Track | T1 Spearman | T2 free-running minus heavy USD/trade | MDE80 | Holm p | Halves (T2) |
|---|---|---|---|---|---|
| RTH | +0.019 [-0.005, +0.042] | -3.15 [-7.16, +0.63] | 0.034 / 5.55 | 0.36 / 0.36 | +2.38 / -8.33 |
| GBX | +0.024 [-0.021, +0.067] | -9.94 [-21.9, +1.3] | 0.063 / 16.6 | 0.36 / 0.36 | -3.75 / -12.68 |
Terciles (mean USD/trade, causal cutoffs): RTH free-running -6.19, middle -4.10, heavy -3.04; GBX -9.20 / -0.70 / +0.74 (heavy: top-5-days share 7.6, i.e. a few days). Cross-check with in-sample and raw-effort terciles: same ordering. Holds 10 / 60 bars: same picture (GBX heavy +1.57 / +4.44, not tested). Session context: with the day's aggression -4.82 vs against -3.78 (RTH), -2.04 vs -5.80 (GBX).
Reading: the 'free-running' (vacuum) signature is, if anything, the WORST third; heavy effort leans better in both tracks, which is the order-flow-persistence prediction (b), but it is not significant and everything stays negative after costs. RTH = powered null #1 under co-025 (MDE 5.55 <= ~14); GBX parked thin. Depth-for-direction line closes; depth stays only in the H2 exit forward test (~late Feb 2027). Feeds Plan B (flow persistence, J63) as a lean only.
