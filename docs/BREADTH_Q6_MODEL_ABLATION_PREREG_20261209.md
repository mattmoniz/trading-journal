# Breadth question 6: does Nasdaq breadth make the market-state model better? (DRAFT prereg, 2026-12-09 07:04 ET)

Register row 405. Family `breadth_q6_model_ablation_20261209`. Parent plan `docs/BREADTH_HISTORY_PLAN_20261208.md` (Amendment 1 = Hydrogen J269:
question 6 first). User go: 2026-12-09 'start building the new market data idea'. Status: DRAFT until Hydrogen High critique + this doc's
freeze commit; no outcome is read before the freeze except the power check in section 6 (its own look, tests = 0).

## 1. The question in plain words
The model already sees NQ's own price, volume, order flow, ES, bonds and VIX. Breadth shows what the other ~95 Nasdaq-100 stocks are doing
(equal weight) while NQ's price is driven by a handful of giants (cap weight). Question: added as ONE group, do the breadth readings make the
model's forecasts measurably better on days it never trained on? One question, one group, so the many readings cost one test, not thirty.

## 2. Inputs (frozen at the freeze commit)
- Features: `scratch/breadth/features_minute.parquet` built by `scripts/edge_plan/breadth_features.py` (version 1; manifest
  `features_manifest.json` lists the 36 columns + NaN shares; lookahead self-test `features_selftest.json` must say ok). Families: TICK-NQ (cumulative
  TICK, same-clock z, KAMA + slope, efficiency ratio 10/30, rolling-cutoff hysteresis trend state, extreme-print counts, agitation), TICK-NYSE core,
  TRIN-NQ (log), NISS-NQ (advance-decline change, slope, range position), cap-vs-breadth dispersion (NQ move z minus NISS z / TICK z), NYSE minus
  Nasdaq TICK. Raw levels that are not comparable across years (`t_cum`, `t_kama`, `y_cum`, `y_cum_slope15`) are DROPPED from the model group (only their z / slope /
  ratio forms enter); the final list is written into this doc at the freeze.
- Join: `breadth_features.asof_join()` at each event's decision time (row known at minute start + 1 min; cv-118). Different trade date -> NaN.
- Events: the v3 NQ events (`scratch/stat_model/events_NQ.parquet`) whose decision time is inside the cash session (09:31 to the XNYS close of that
  date) and trade date 2016-10-03..2025-05-16. Breadth does not exist overnight, so Globex events are out of this question.
- Base model: v3 `no_htf` arm (the best documented NQ arm, reports/v3_nq_diagnostics_2026-12-01.md), same labels (`all_w040h120`, STRESS band),
  same LightGBM settings, same walk-forward folds (Dec 14 .. Dec 13 test years, purge on label end, one-session embargo), same seeds.

## 3. Arms (all fitted in the SAME pass, hr-041)
- **BASE**: no_htf columns, RTH-event population above.
- **BASE+B**: BASE + the breadth group.
- **PLACEBO**: BASE + the breadth group taken from a DIFFERENT session at the same clock minute (sessions permuted within 20-session blocks,
  seed fixed). Same column count, same distributions, no same-day information. Controls for 'more columns changes the trees' and for slow
  regime information leaking through the breadth levels.

## 4. Endpoints (Holm over the two, alpha 0.05 one-sided; BH q 0.10 across the breadth family's questions)
- **E1 direction skill**: ET-hour-cell rank IC of s (v3's Gate A statistic) on test events, BASE+B minus BASE, paired, 5-session block bootstrap
  (2,000 resamples). PASS needs ALL of: p < Holm level; BASE+B minus PLACEBO also > 0 with p < 0.10; same sign in both calendar halves of the
  test period (split 2022-12-14); not more than 40% of the IC gain from any single test year.
- **E2 move size (T5A)**: the T5A size forecast (target = log next-120-min range / ADR20, `scripts/stat_model/t5a_size.py` machinery, hr-022) with
  vs without the breadth group, on the same RTH events: DM-HAC (lag 20) p on squared-error differences, MSE reduction >= 2% AND IC gain >= 0.01
  (T5's own criteria), both halves, and beats PLACEBO.
- Reported, not gated: E1 per hour of day (does breadth help the open or the afternoon?), top breadth features by gain, net R of v3's fire rule
  with and without breadth (STRESS / REALISTIC), share of the gain on the 12-month windows after 2023.

## 5. What a result means (decided now)
- PASS on E1 or E2 -> a CANDIDATE input only. Next: one confirmation on the held-back months 2025-05-17 .. 2026-12-08 (needs the user's go; the
  sealed year inside it needs `spendSealedLook`), then the live breadth feed has to exist (Sierra TICK-NQ / NISS-NQ / TRIN-NQ / TICK-NYSE
  recorded live) and a forward shadow before any order. A PASS is not an edge and is never called one.
- FAIL -> NOT SHOWN, reported with the minimum detectable effect from section 6. Question 3 (early breadth -> rest-of-day regime) still runs:
  it asks a different thing. Two powered nulls on this question (MDE <= the section 6 level) retire it (co-025).
- PLACEBO beating BASE by as much as BASE+B -> 'more columns' effect, recorded NOT SHOWN.

## 6. Power (computed BEFORE the freeze; its own look, tests = 0)
From the v3 `no_htf` NQ out-of-sample predictions already saved (spent data, no breadth read): per-session hour-cell IC dispersion on the RTH
test events -> standard error of a paired IC difference under the measured correlation between arms (assumed 0.8-0.95, both ends reported) ->
the IC gain detectable with 80% power at the Holm level; same for E2 from T5A's saved squared errors. Stated in plain numbers before the freeze
(for scale: v3 no_htf's own all-hours IC is +0.023). If the detectable IC gain is above +0.01 the test is under-powered for the gain we could
realistically expect and the doc says so before it runs.

## 7. What could fool us (and the guard)
- Lookahead in a breadth reading -> the truncation self-test (`breadth_features.py selftest`) must pass at the freeze commit.
- Half days: breadth prints near-frozen values after a 13:00 close -> cut at the XNYS close (built in).
- Sierra calculation changes (April 2019 checked: no level shift; 2026-09-03 is outside the window). Same-clock z and rolling cutoffs absorb slow
  level drift; raw levels are dropped.
- Nasdaq-100 membership changes (survivorship): breadth is the live membership at each time, which is what a live reader would see. Not a bias.
- Spent data: the v3 test years 2019-12..2025-05 were read by earlier v3 looks. The BASE model was tuned there, but the breadth increment has never
  been read; the PLACEBO arm and the held-back confirmation are the protection.
- Multiple testing: one group, two endpoints, Holm; every breadth question counts in one family trial count.

## 8. Ledger
Register row 405 at registration; claim `breadth_q6_model_ablation_20261209` via recordClaim; looks: power check (tests 0), the run (tests 2).
Runner: `scripts/edge_plan/breadth_q6.py` (stages `power`, `run`), refusing to run `run` unless this doc's freeze hash matches.

## Amendment 1 (after Hydrogen High J270 = IMPROVE; Claude re-checked its correlation and roll-day claims on the feature file, 2026-12-09 07:12 ET)
All 8 changes taken except 3c (below). Feature file now version 2 (`breadth_features.py` VERSION 2, `MODEL_GROUP` = the 30-column candidate group).
1. NQ-only columns (`q_*`) are OUT of the group; they enter only inside the `d_*` dispersion readings.
2. Group pruned: raw levels, `t_ext_net15` (exact difference), `r_last` (r 0.96 with `r_mean15`), both hysteresis states (step functions of
   ER30, r 0.79-0.80), raw `n_chg_open` and `t_mean` (kept as their same-clock z). The hysteresis states stay in the file for the user-facing
   readings and question 3, not this model test.
3. Added: longest extreme sweep in the last 15 min (`t_ext_hi_run15` / `t_ext_lo_run15`), short-horizon divergence (NQ 15-min move z minus
   NISS 15-min slope z / cumulative-TICK 15-min slope z), and top-100 vs all-Nasdaq advance-decline (`d_ndx_minus_nasdaq_ad`). NOT added: implied
   up/down volume from NISS + TRIN (needs the issue count per date, which the feed does not carry; an approximate count would be a guess).
4. `nq_family` keeps the opening contract BEFORE the range (0 multi-contract RTH days in the window, checked); `asof_join` takes tz-aware times
   and treats a breadth row older than 3 minutes as missing.
5. Self-test adds fixed cuts at 09:35, 15:58 and inside the 2024-12-24 half day, resets the close cache, uses try/finally, and checks
   `asof_join` timing (a 10:00:30 decision gets the 09:59 row; 09:30:20 gets nothing) including UTC input. Hysteresis warm-up is NaN, not 0.
6. PLACEBO: sessions permuted within 20-session blocks INSIDE each fold's train side and test side separately (never across a fold edge),
   5 seeds, the placebo arm's metric = the mean over the 5 seeds.
7. E2 gate replaced: DM-HAC (lag 20) p below its Holm level, beats PLACEBO (p < 0.10), MSE gain > 0 in both halves split at 2022-12-14.
   T5's 2% MSE / 0.01 IC hurdle was built for LightGBM vs a 10-input OLS, not for adding a group to a 125-input LightGBM; %MSE and IC gain
   are reported. E2 also reports 09:31-14:00 vs 14:01-close (late windows run into the close). E1's single-year cap becomes 'at least 4 of the
   6 test years positive' (a 40% cap fails on noise when the total gain is small).
8. `breadth_q6.py` hard-caps the folds at 2025-05-16 (train_v2's FREEZE defaults to 2026-11-30) and the section 6 power uses the 5-session
   block variance of the per-session IC contributions, arm correlation 0.80-0.90 (0.95 reported as the optimistic end); joint power with
   the extra gates is reported below the single-test figure.
Hydrogen's own rough numbers (to be replaced by section 6's measured ones): detectable IC gain about +0.012 / +0.017 / +0.024 at arm
correlation 0.95 / 0.90 / 0.80, against a realistic breadth gain of +0.003 to +0.008. E1 is therefore LIKELY UNDER-POWERED (pass odds 10-15%);
E2 (size) 20-30% with the corrected gate. If section 6 confirms an MDE above +0.010, E1 still runs and is reported, but the family's Holm set becomes E2 alone (m = 1) and E1
is a diagnostic (decided now, before the power number is seen).

## Amendment 2 and FREEZE (2026-12-09 08:35 ET; user go 2026-12-09: "You can do row 405")
1. Feature file: `breadth_features.py` VERSION 3 (TRIN-NYSE and all-Nasdaq columns were added for row 407). `MODEL_GROUP` is unchanged: the
   same 30 columns; the truncation self-test passes on version 3.
2. Population measured (`breadth_q6.py check`, outcome-blind): 62,024 cash-session NQ events on 2,163 sessions 2016-10-07..2025-05-16; 124
   base (no_htf) columns + 30 breadth; a breadth row is found for 99.93% of events; six test folds 2020..2025 (the last ends 2025-05-16).
3. Power measured (look 1123, saved predictions only, no breadth read). E1: the saved no_htf model's hour-cell IC on these events is +0.033
   (SE 0.014); detectable gain +0.018 at arm correlation 0.90 (+0.012 at 0.95, +0.025 at 0.80), alpha 0.025. That is above +0.010, so as
   decided in Amendment 1 the Holm set is **E2 alone (m = 1, alpha 0.05) and E1 is a diagnostic**. E2: detectable squared-error
   reduction 1.0% / 1.6% / 2.3% at arm correlation 0.98 / 0.95 / 0.90.
4. Implementation fixed now: PLACEBO = each session takes the breadth of a DIFFERENT session of its own 20-session block (random cyclic
   shift; never itself, never across a fold edge: checked 0 / 0), 5 seeds. E1 = per-session contributions of `train_v2.rank_ic` (asserted
   equal to it), 2,000 resamples of 5-session blocks. E2 = LightGBM (v3 settings) on the base columns + x1, x2 with against without the
   group, the T5A folds, Diebold-Mariano with HAC lag 20 on the daily mean squared-error difference; gates as Amendment 1 item 7.
5. Dropped from 'reported, not gated': the fire rule's net R with and without breadth (it needs the forward random pool and is not an
   endpoint). Kept: E1 by hour, by half and by test year; the largest inputs; E2 09:31-14:00 against 14:01-close.
6. Loader: `train_v3.load`'s merge with the cap applied before its tick re-check, so no session after 2025-05-16 is recomputed.
7. Before `run --go`: one shuffled-label dry run of the whole pipeline (labels permuted within the hour, size target permuted; no look).
Status: FROZEN at this commit (hash in `scratch/breadth/q6/freeze_hash.txt`, written by `breadth_q6.py freeze` after the commit).

## Result (the frozen run, look 1127, 2026-12-09 about 08:47 ET; audit look 1129; period: test years 2020-01..2025-05-16, history only)
Before the run: one shuffled-label dry run of the whole pipeline came back null as it should (E1 gain -0.001, p 0.60; E2 z -0.57, p 0.72).
The first dry run had crashed on v3's firing state (`STATE['rvF']`); the runner now sets it exactly as `train_v3` does, and so uses v3's
demeaned score for its crossings (the endpoints below do not depend on the crossings). 62,024 events, 39,285 in the six test years.

**E2, SIZE (the one test in the Holm set): PASS, and small.**
- With the breadth group the two-hour move-size forecast (T5A) has a 0.67% lower squared error than without it: Diebold-Mariano z +2.46,
  p 0.007 (needed 0.05). Gates: beats the placebo arm p 0.032 (needed 0.10); gain positive in both halves, 1.05% before 2022-12-14 and
  0.17% after. Rank-correlation gain +0.002. Morning to 14:00 0.76%, after 14:00 0.24%.
- The placebo arm (breadth taken from a DIFFERENT session of the same 20-session block) already gives 0.46% over the base. So about
  two thirds of the gain is slow background that a neighbouring day carries as well (the volatility regime); the same-day part is about
  0.2%.
- Audit, second method (`breadth_q6_seed_audit.py`, look 1129): both arms re-fitted with three other LightGBM seeds, paired daily gain by
  5-session block bootstrap: 0.50% / 0.52% / 0.45% (p 0.0005 / 0.006 / 0.11), later half 0.26% / 0.23% / 0.38%; three-seed average model
  0.50% (p 0.001). Two base fits that differ only in the seed are 0.13-0.28% apart. So the gain is real and closer to **0.5%** than to the
  frozen run's 0.67% (its seed was on the high side).
- In the DIRECTION model (the importance the runner saves), breadth columns take 10.7% of the split gain (30 of 154 columns = 19% by
  count); the highest breadth column is 24th (`b_t_cum_zc`, cumulative Nasdaq TICK against its usual level for that clock time).

**E1, DIRECTION (diagnostic, not in the Holm set): no gain.** Hour-cell rank IC: base +0.016, with breadth +0.011, gain -0.005
(block-bootstrap p 0.76, SE 0.007); against the placebo -0.001; first half -0.020, second +0.015; 3 of 6 test years positive. A gain
above about +0.007 is ruled out at 95% (-0.005 + 1.645 x 0.007); the pre-stated detectable gain was +0.018, so this was never a powered
test and is reported as a description. Open caveat: the base IC of this capped re-fit is +0.016, the saved no_htf model's on the same
events was +0.033 (power step); the cause was not investigated, and both arms here share the same fit conditions.

**Verdict.** Breadth makes the model's SIZE forecast a little better (about half a percent of squared error, fading in the later half) and
does nothing for DIRECTION. This is the third independent read that says the same thing (rows 406 / 407: size about 0.1% beyond NQ's own
last minutes, direction not shown). It is a candidate input for the move-size forecast and nothing a trade can be built on.

**Next step (tree: PASS -> candidate input -> held-back confirmation on the user's go -> live feed + forward shadow).** Claude's
recommendation: do NOT spend a held-back look on it. On the about 390 held-back sessions the expected z is about 1.3 at the full-period
gain (power about 37%) and about 0.5-0.8 at the later half's gain (power 15-20%): the look would most likely say 'not shown' about an
effect that is real and too small to matter. Instead the breadth group can ride in a forward shadow of T5A once the live breadth feed
has enough sessions (row 252 feed), judged there. Question 3 of the parent plan (breadth as a state label) is unaffected.
Globex: does not apply (cash-session breadth; hr-002 recorded).
