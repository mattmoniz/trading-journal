# Pre-registration: six next tests for the Statistical Edge Model (written 2026-12-01 ~08:30 ET, before any outcome of these tests was read)

Family `stat_model_next_20261201`. Register rows 229-234. User, 2026-12-01: "I wanna keep the useful models, so let's keep V2 still training as well.
Let's proceed ... test the two ideas you just came up with, but also test the ideas you had earlier of A, B, and C." Origin of the reassess idea
(user): "a model that when it started to make losing trades in a day, it can reassess and start making winning decisions because it's running off of
math and statistics." v2 (row 228) is untouched: its NQ forward shadow and its Dec-14 retrain continue as frozen.

Status of the data: every year 2016-2026 has already been read by v1 (row 226) and v2 (row 228); there is NO unseen hold-out left for these tests.
A PASS here therefore means "worth a forward shadow", never "proven"; nothing below places an order or changes a live gate. Every script logs a
FORWARD-family ledger look before it reads an outcome (hr-023). Results go to OPEN_THREADS, the claims and the register rows, not into this file
(append-only amendments only).

## Shared conventions

- R and fills: v2's units (net R per trade, STRESS and REALISTIC fill bands, `labels_v2.py` / `train_v2.py`), unless a test says otherwise.
- Day blocks: every CI is a day-block bootstrap (5,000 draws, seed 1201) over `trade_date`; one-sided 90 percent bounds unless stated.
- Multiple testing: the PRIMARY statistics of T1, T2, T3, T4 and T5 (six p-values: T1, T2 x2, T3, T4, T5) are Holm-corrected at 0.10 as one family.
  T6 is conditional on T1 and carries its own single test.
- Reuse the real code (hr-022): v2 thresholding = `train_v2.rolling_threshold` / `fire` with only `FIRE_RATE` changed; v2 labels = `labels_v2.py`
  with only the bracket parameters changed; the stat model features = the frozen v2 feature lists.
- Reported for every test: N, mean, day-block CI, both chronological halves, top-5-day share, with and without 2018 where 2018 is in the window.

## T1 REASSESS PART 1: does a losing start carry information about the rest of the session? (row 229)

Populations, analysed separately (never pooled), in this order of weight:
- P1: v1 walk-forward out-of-sample trades, `trades_discovery.parquet` + `trades_seen.parquet` (6,911 trades, 2017-2026), per (trade_date, session).
- P2: v2 trades, `v2_trades_ES_skill.parquet` (1,546) and `v2_trades_NQ_describe.parquet` (1,488), per trade_date (Globex only).
- P3 (descriptive only, too short to test): the real setup fires B0 took, `fire_sim_outcomes.parquet` LIVE band 2026-07-09..2026-11-30, per session.

Order within a session = decision time. A BAD START = the first two trades of the session both lost (R < 0). "Later trades" = every trade after the
second one in that session.
- H1 (stop helps): mean R of later trades after a bad start minus the mean R of later trades in sessions WITHOUT a bad start (same population).
- H2 (switch helps; PRIMARY): mean R of the FLIPPED later trades after a bad start (v1 `R_placebo`, v2 `R_flipped`: the same entry and time with the
  opposite side, same fills), i.e. "would trading the other way after a losing start have won".
- PRIMARY test: H2 on P1, one-sided, mean > 0. PASS iff Holm-adjusted p < 0.10 AND > 0 in both chronological halves AND P2 (ES and NQ) has the same
  sign. H1 on P1 is reported with its CI (it decides whether "stop" is the better response, Sim1's existing in-day rule).
- Also reported (no decision): k = 1 and k = 3 instead of 2; RTH and Globex separately for P1; the day shape so far (range of the session up to the
  second trade's exit / ADR20, terciles) for the bad-start sessions.
- Next step: PASS (H2) -> T6 with "switch" as the hypothesis; H1 negative-and-clear but H2 fails -> T6 with "stand down" and a check that Sim1's
  in-day rule captures it; both null -> the reassess idea gets a powered-null check before parking (co-025).

## T2 A-LITE: v2 trading only its strongest scores (row 230)

v2's existing walk-forward predictions (`v2_preds_ES_skill`, `v2_preds_NQ_describe`), `FIRE_RATE` 0.05 and 0.10 instead of 0.15; everything else in
`fire` unchanged (one position at a time, STRESS / REALISTIC fills). Primary: ES mean net R at STRESS fills, one-sided > 0, for each rate (two
p-values in the Holm family). PASS iff Holm p < 0.10, > 0 in both halves, and NQ the same sign. Reported: trades per year, REALISTIC, vs the 0.15 result.
Next step: PASS -> forward shadow arm next to v2 (same nightly job, the rate as the only difference); FAIL -> the fixed bracket is the limit, go to T3.

## T3 A-FULL: aim at bigger moves (row 231)

New labels with `labels_v2.py` at W = 0.80 ADR20, H = 240 min (v2: 0.40 / 120), NQ and ES, built blind (no outcome summary read before training).
Retrain the v2 model on the new labels with the frozen v2 feature lists, the same walk-forward folds and the same fire rule (15 percent). ES is the
skill test, NQ the description, exactly as v2. Primary: ES mean net R at STRESS fills, one-sided > 0 (one Holm p-value). PASS also needs both halves
> 0 and Gate B (beats hour-matched random) at p < 0.10. Next step: PASS -> forward shadow arm; FAIL -> park with T2's result (both widths reported).

## T4 B: v2's score as a judge of the real setup fires (row 232)

Fires: the B0-eligible Globex fires in `fire_sim_outcomes.parquet` LIVE band, 2026-07-09..2026-11-30, cluster primaries only (hr-007), blind
SIM_FORWARD_TEST streams excluded from any P&L shown (counts only). Score: the v2 walk-forward `s` of the latest scored event at or before the fire
time within the same session and at most 15 minutes earlier (causal; no event -> 'unscored', reported). AGREE = sign(s) equals the fire's side.
Primary: mean LIVE-band dollars of AGREE fires minus DISAGREE fires (day-block, one-sided > 0; one Holm p-value). The window is short (about five
months), so this is a FIRST LOOK: PASS means a forward shadow tag on every Globex fire, never a gate. Reported: the share of fires that get a score,
|s| terciles, and the same split on the R band.

## T5 C: predict how big the move will be, not which way (row 233)

Target: the high-low range of the next 120 minutes after each v2 event, divided by ADR20 (log scale), from `stitched_1m_<root>.parquet` bars with
ts strictly after the decision time (cv-118). Model: LightGBM regression on the frozen v2 feature lists, v2's walk-forward folds. Baseline to beat
(persistence + clock, KNOWN to be hard to beat, 11-02 forecast arc): a per-fold linear regression of the log target on (i) the log median of the same
quantity at the same ET clock time over the prior 20 sessions and (ii) the log range of the last 60 minutes over its own same-clock 20-session
median. Primary: ES, the paired per-day difference in mean squared error (baseline minus model), one-sided > 0 (one Holm p-value). PASS also needs
both halves > 0 and NQ the same sign. Reported: out-of-sample R^2 and rank IC of both, by session phase. Next step: PASS -> a forward shadow forecast
next to v2 and a test of forecast-scaled stops / targets on the setup fires; FAIL -> persistence + clock stays the forecast (second null after 11-02).

## T6 REASSESS PART 2: give the model "how today has gone so far" (row 234; only after T1)

Added inputs (all causal at the decision time): the number of v2 trades already closed this session and their summed net R, the session range so far
/ ADR20, and the share of the session's minutes so far spent inside the opening hour's range. Retrain v2 with the frozen feature list plus these
four, same folds, same fire rule; ES skill test. Primary: ES mean net R at STRESS fills of the new model minus v2's on the SAME events (paired by
event, day-block), one-sided > 0, alpha 0.10 (its own family of one, run only if T1 gives H1 or H2 a clear sign). Next step: PASS -> forward shadow
arm; FAIL -> the stand-down rule (Sim1's in-day rule) stays the answer.

## Order and timing

T1, T2, T4 today; T5 today or tonight; T3 overnight (labels + retraining are hours of compute); T6 after T1. Design critique by an Opus xhigh agent
before any outcome is read (user 11-29: Hydrogen's review jobs go to Opus xhigh while its quota is out); its must-fixes are applied as an amendment
before the first look.

## Addendum A (2026-12-01 ~08:45 ET, user, before any outcome of T1-T8 was read): T7, T8 and the comparison chart

User: "is there any benefit to ... adding and removing each one of the variables, one at a time, to see if something improves"; "in V2, why
isn't there RTH version?"; "I would like to see a chart with all the models as we go ... toggle certain ones on and off"; "Design all the tests and
have Opus extra critique and review them before running the test. All of them."

### T7 WHICH INPUT GROUPS CARRY v2's SKILL (row 235)

One-variable-at-a-time removal over 123 inputs is NOT run: 123 looks on the same data would make about 6 'improvements' by chance at p 0.05,
and gradient boosting already ignores most weak inputs. Instead, GROUP ablation, diagnostic first:
- Groups (fixed now, from the frozen v2 feature list by name prefix; the mapping is written to scratch/stat_model/next_tests/t7_groups.json
  before any run): volatility / range, VIX family, order flow and trade size (ticks), cross-market (ES / ZN for NQ, NQ / ZN for ES), COT
  positioning, calendar and news, time of day / session phase, levels and profile. Every input belongs to exactly one group.
- For each group: retrain v2 WITHOUT it (same folds, settings, fire rule) on NQ (the description set, already spent); measure the change in
  hour-cell rank IC and in mean STRESS R vs full v2 on the SAME events (paired by day). Diagnostic only: no group is dropped on NQ evidence.
- A group is a CANDIDATE TO DROP only if removing it raises NQ IC with a 90 percent day-block bound above 0; at most ONE candidate is then
  confirmed with ONE ES look (paired vs v2 on ES, one-sided 0.10); a confirmed drop becomes a v2 variant (forward shadow arm), never a silent
  edit of v2. Reported for every group: its share of v2's split gain.

### T8 v2 ON RTH (row 236)

Why it was not run: v1 (RTH + Globex) failed; the only lead was Globex (trees beat random and flipped in both windows), so v2 was built for
Globex first. T8 runs v2's exact design on RTH events: same W 0.40 ADR / H 120 bracket (capped at the 16:00 close, no entry in the
09:30-09:34:59 dead zone, cv-057), RTH labels built blind with labels_v2.py (session RTH), RTH feature list frozen before training,
3-year burn-in, the same walk-forward folds and fire rule. ES is the skill test, NQ the description (as v2). PASS = v2's own Gates (hour-cell
rank IC p < 0.05 and beats hour-matched random p < 0.10) on ES; net R at STRESS and REALISTIC reported. Next step: PASS -> RTH forward
shadow arm; FAIL -> RTH stays without a stat model (v1's RTH result and T8 reported together).

T7's ES confirmation and T8's ES gate join the Holm family (now eight primary p-values).

### Why the results start in late 2017 / 2020, not 2016 (answer recorded)

The 10-year data starts Sep / Oct 2016. Walk-forward testing never scores a year with a model that saw it, so the first years only TRAIN:
v1 trained on 2016-10..2017-12 and scored from 2017-12-14; v2 required at least 3 years of training (Opus item 7) and scores from
2019-12-14. T3, T7 and T8 keep v2's burn-in.

### The comparison chart (all models, toggles)

A 'Model comparison' view on the Statistical Edge Model card (Models > History, phone and app): one cumulative net-R line per model or arm
(v1, v2 ES, v2 NQ, T2 5% / 10%, T3, T6, T7 variant, T8 RTH, and the v2 forward shadow), each a chip that toggles the line on and off and shows
N, mean R, CI and PASS / NOT PASSED / RUNNING beside it. Lines appear as each test is read; a chip with no data yet is disabled with the reason
(feedback: every chip must visibly change the view). Verified with a Playwright click matrix on phone and app.

## Addendum B (2026-12-01 ~08:55 ET, user, before any outcome was read): T7 heat maps

User: "a sort of a heat map with every single variable in and out, added and removed, and seeing where things compared against the rest
improve versus do not improve". Added to T7 as DIAGNOSTICS (they select nothing by themselves):
- **Map 1, variable x year (all 123 inputs, no retraining):** for each fold model on its own test year, permutation importance = drop in
  hour-cell rank IC when ONE input is shuffled within (trade_date) blocks of that test year (5 repeats, seed 1201); rows = inputs grouped by
  the T7 groups, columns = test years 2020..2026 per root (NQ, ES; later T3 / T8 models). Reported with the null band from shuffling a pure-noise
  input added to the same models (a cell inside the noise band is 'nothing').
- **Map 2, group in / out (retraining):** T7's group ablations laid out as group x test year (and per model), cell = paired change in IC and in
  mean STRESS R vs full v2.
- Expected false positives are stated on the maps (about 1 in 20 cells past p 0.05 by chance). Any input or group CHOSEN from the maps goes
  through T7's single ES confirmation and then a forward shadow arm; it never edits v2. The maps are published as a page / card view for the user.

## Addendum C (2026-12-01 ~09:00 ET, before any outcome was read): Map 1 becomes SHAP by group and year

User: "You don't need a heat map ... Is this the best way to do it, or is there a better way?" Map 1 (single-input permutation importance) is
REPLACED by TreeSHAP attributions: for each fold model on its own test year, the mean |SHAP| of every input (exact, no retraining), summed by T7
group, reported as group x test year per root with each group's share of the total and its year-to-year stability (share in every year vs
concentrated). Reason: inputs are highly correlated (several volatility and VIX measures), and single-input shuffling lets look-alikes mask each
other. Map 2 (group retrain in / out) stays as the in / out answer. Output is a plain-words summary plus a small table, not a 123-row map; the
guardrails of Addendum B (no selection from the diagnostics without T7's ES confirmation and a forward arm) are unchanged.

## Amendment 1 (2026-12-01 ~10:10 ET): the Opus xhigh design + code critique applied (before any outcome of T1-T8 was read)

Critique: scratchpad `opus_critique_next_tests_prereg.md` (15 must-fixes, 15 should-fixes). Claude re-checked its structural facts from non-outcome
columns (fold 2018 = 4,099 of 6,911 v1 trades; one session with 61 trades; `deciles_STRESS` already in the v2 reports; `range_sess_adr` already a
v2 input; no walk-forward fold model saved, only forward/model_2026_*). Everything below REPLACES the matching text above; the rest stands.
Statistics: 5-day block bootstraps over trade dates everywhere (v2's convention), 20-day blocks for T5; halves are fixed CALENDAR splits; ledger
looks are kind EXPLORE (spent data) under `stat_model_next_20261201` (S15).

**Holm family (M14), fixed now, m = 6, alpha 0.10, a missing p counts as 1; `scripts/stat_model/next_tests/family.py` reads these keys:**
T1 `t1_reassess.json: primary.p` | T3 `t3_wide_ES.json: primary.p` | T4 `t4_judge.json: primary.p` | T5 `t5_size_ES.json: primary.p` |
T7 `t7_es_confirm.json: primary.p` (1 if no candidate) | T8 `t8_rth_ES.json: primary.p`. T2 is OUT (M5); T6 is fixed-sequence behind T1 (M9).

**T1 (M1-M4, S1-S3, S11-S12).**
- Primary population: v2 ES and NQ, sessions as units, ES and NQ resampled TOGETHER by trade date (they share nights). v1 (P1) is a replication
  with fold '2018' excluded BY FOLD from every gate (reported separately), its 16:00-17:00 trades dropped, and also reported in `usd_today`.
  P3 (B0 fires) is DROPPED: B0's taken fires are post-brake, and the question was pre-registered on that data (INTRADAY_BRAKES_PREREG_20261125, B2/B3).
- 'Later' = every later threshold CROSSING (|s| >= thr, v2 preds) whose decision time is at or after the k-th trade's exit, scored with both-side
  labels from `labels_v2_<root>.parquet` (STRESS net R at the 250-session ADR, train_v2.load_labels); every session with >= k trades counts.
- Estimator: session-weighted (the mean over sessions of each session's mean later R).
- PRIMARY (Holm key): the information contrast = mean FLIPPED later R after a bad start minus mean FLIPPED later R without one, one-sided > 0.
  PASS for "switch" also needs the flipped later mean after a bad start > 0 (switch beats stop), reported with its 90 percent bound, and the same
  sign in both calendar halves (2020-2022 / 2023-2026). Identity stated: with symmetric fill-anchored brackets R_flipped ~ -R - 2c, so "flip > 0"
  means "later trades after a bad start lose more than about twice the cost".
- Controls reported: the contrast on R minus R_random_hour (hour mix, S1); with the model's trailing 5-session mean R as a covariate (S2: day
  vs slow regime); P1 also without trades whose fill print lay beyond a barrier (S3); k = 1 / 3 reported only.
- MDE at 80 percent power (critique table): about 0.16-0.25 R per later trade on v2. A FAIL reads "not detectable at that size", not "no effect".

**T2 (M5, S9).** Descriptive only, OUT of the Holm family: the 10 percent rate is about the already-published top decile. The forward shadow arm
is the only judge. Parity gate before any trade is computed: the retrained 15 percent arm vs saved v2 s, corr >= 0.99 and side agreement >= 0.95,
else halt. Each fold's warm-up threshold rests on in-sample training scores (stated). Crossing rate per fold reported.

**T3 / T8 (M6, M15, S6, S7).** train_v2 and labels_v2 take one parameter set (W, H, session, label tag, output tag, family) with a mandatory tag
whenever anything differs from v2, and REFUSE to write any v2 filename then; label files carry `w_adr`, `h_min`, `session` columns that training
asserts; the shape goes to label workers in the task tuple (not module globals). T3: before training, the pooled both-sides outcome-type mix
(direction-free) and the TIME-exit share are printed; ES at 0.40/120 was read on the same paths, so T3's ES is not fresh (stated); the P&L share
of exits after 09:30 is reported. T8: RTH session filter; time cap at the actual RTH close of the date (early closes included); RTH slippage in the
fill simulation and in cost_pts; a separate frozen RTH feature list; no fire before 09:35:00 ET; last decision 14:00 ET (decisions after 14:00
are dropped, as v2 dropped 16:00-17:00 Globex; S7); Gate A on ET-HOUR cells only; the random-hour pool from the same eligible events; a DRY on NQ
RTH (1 shuffle + 2 plants at a = 0.03) before the one ES RTH look.

**T4 (M7, S5).** Fires from `leaderboard.load_clean_sim_data` plus the card's B0-eligibility rule (hr-022), Globex only, 16:00-17:00 excluded.
PRIMARY: a STRATIFIED difference, AGREE minus DISAGREE within each setup_type x direction, strata weighted by the harmonic mean of their two counts,
strata missing an arm dropped, one block bootstrap over all strata. Reported: the raw split, AGREE / DISAGREE shares by strategy_family, dollars
per point of initial risk, halves at the hr-061 boundary, the monthly setup mix. MDE about $11-15 per fire. v2's score exists only after the
nightly batch, so a PASS earns an after-the-fact tag; any live use would need a live sidecar plus parity first.

**T5 (M8, S10).** Baseline = OLS on x1, x2, log rv_15, log rv_60, log range_sess_adr, log vix (prior close), a CPI / NFP / FOMC release inside
the 120-minute window, and session-phase dummies; the LightGBM gets x1 and x2 too (nested). PASS needs ALL: Diebold-Mariano with Newey-West (lag 20
trading days) on the daily mean loss difference at the Holm level, a relative MSE reduction >= 2 percent, a rank-IC gain >= 0.01, and both
holding in both halves. The 2-regressor baseline is a reported reference. The target uses bars STARTING at or after decision_ts (the code; the
earlier 'strictly after' wording was wrong). A PASS's next step must say what is new against the 11-02 arc ('forecast-sized brackets not shown').

**T6 (M9, S13).** Inputs replaced by MODEL-FREE causal session state, identical in training and test: counts and net of the fade-side 0.40-ADR
barrier resolutions of all CUSUM events closed before the decision this session; the signed session return since 18:00 / ADR20; up minus down
CUSUM events so far (range_sess_adr dropped: already a v2 input). PRIMARY: the paired per-day difference of daily STRESS net R sums (T6 minus
v2), plus the paired hour-cell IC difference on all events; both arms on 3 seeds. Fixed sequence: T6 is tested only if T1's primary rejects at
its Holm level, then at that same alpha; otherwise it is not run.

**T7 / Addenda B-C (M10-M13, S8, N9).** Groups = the explicit 10-group name dictionary of the critique (VOL_RANGE 12, VIX 12, FLOW 8,
ACTIVITY_SIZE_PACE 12, MOMENTUM_STRUCTURE 9, LEVELS_PROFILE 28, CROSS 10, COT 15, CALENDAR_NEWS 13, CLOCK 4; asserted against both frozen lists),
saved to `t7_groups.json`. Every arm (full and each ablation) on 3 seeds, s averaged across seeds; a seed-noise floor from full vs full on
disjoint seeds. A group is a NQ candidate only if ALL hold: pooled paired hour-cell IC gain with a 90 percent 5-day-block bound > 0, gain > the
95th percentile of the noise floor, same sign in >= 5 of 7 test years; the pick = the largest pooled gain. `t7_selection.json` is committed
BEFORE the ES look and its git hash goes into the look payload; the ES script refuses to run without it. ES statistic: paired hour-cell rank-IC
difference (ablated minus full), 5-day blocks, one-sided. Before that look ES gets only label-free diagnostics (SHAP shares); Map 2's ES column is
computed only afterwards and marked so. SHAP: phi_s = (phi_long - phi_short) / 2 per event (LightGBM pred_contrib), group value = mean over events
of |sum of phi_s in the group|, per year, path-dependent TreeSHAP; fold models are RETRAINED for it (with M5's parity gate); SHAP shares never
nominate a drop. Map cells: fixed row order and colour scale, greyed unless the pooled rule passes, BH-q marked, expected false cells stated.
A second candidate wanted after seeing the maps is a NEW prereg and a NEW look.

**Comparison chart (S14).** Lines move to dollars per 1 MNQ-equivalent at STRESS (R differs by model); history and forward shadow are separated;
v1 fold 2018 and T2 are flagged.

**Run order.** Code changes, then an Opus xhigh REVIEW-ONLY pass of the revised code (user: "have Opus extra critique and review them before running
the test. All of them"), then: T1 -> T2 (descriptive) -> T4 -> T5 -> T3 -> T7 -> T8 (DRY first) -> T6 (only if T1 rejects).

## Addendum D (2026-12-01 ~11:00 ET, user, before any outcome was read): year-by-year view and a decay check, REPORTED ONLY

User: "Will you be comparing things like year 1 to year 8?" Every test's output adds (no gate changes; nothing below enters the Holm family):
- a per-test-year table of its main quantity (T1: the information contrast and the flipped later mean per year; T2 / T3 / T8: mean STRESS net R
  per year; T4: per month (five months only); T5: relative MSE reduction and IC gain per fold; T7: per-year IC gains, already in);
- a DECAY check: the slope of the yearly values on the year index (OLS, years equally weighted) with a 90 percent bound from the same
  5-day-block bootstrap where the test has one, otherwise reported as a point estimate; a negative slope whose bound excludes 0 is flagged
  'fading' on the card next to the line.

## Addendum E (2026-12-01 ~11:15 ET, user, before any outcome was read): "where does the edge live" slice tables, REPORTED ONLY

User: "comparing fluctuations in price vs pace vs volume vs volatility vs time of day vs day of week vs week of month vs month of year". For
every trading arm read in this family (v2 ES / NQ as references, T2, T3, T8; T1 for its flipped later trades) a slice table of mean STRESS net R
and N by: ET hour of the decision; day of week; week of month (day 1-7 / 8-14 / 15-21 / 22+); month of year; and terciles (cut on the
TRAINING years' distribution of the same input, causal) of rv_60 (volatility), vb_speed_5_20 (pace) and rvol_60 (volume). Each slice cell gets a
one-sided block-bootstrap p and a Benjamini-Hochberg q over ALL cells of that arm's table; the table states the expected number of chance cells.
Nothing here gates anything or enters the Holm family; a slice that looks strong becomes a NEW pre-registered forward check, never a rule taken
from history (month of year has about 10 occurrences per month in 10 years and is shown for description only).

## Amendment 2 (2026-12-01 ~09:45 ET): the Opus xhigh CODE review applied (before any real run)

Report: scratchpad `opus_code_review_next_tests.md` (4 must-fixes, all applied). MF1: `labels_v2.label_session` again accepts the forward shadow's
2-argument call with v2's shape (the 3-argument change would have crashed stat-forward); replay parity 2026-09-01..11-19: 97 / 97 trades,
R difference 0. MF2: T7 SHAP keeps each event's out-of-sample fold attribution only and asserts additivity (sum phi_s + base = s); v2's own seed.
MF3: `family.py` sets PASS per test with every pre-registered condition (a Holm reject is necessary, not sufficient); T8's PASS needs Gate A
p < 0.05 itself. MF4: the Addendum D 'fading' flag needs the 90 percent block-bootstrap UPPER bound of the slope below 0 (null rate 5 percent),
years = test folds, folds with < 20 rows skipped. Decisions on the should-fixes: T2 NQ parity gate = v2's documented retrain tolerance
(corr >= 0.95, side >= 0.85; ES keeps 0.99 / 0.95); T8 DRY = v2's own rule (10 shuffles, <= 2 pass; 5 plants at +0.03, >= 4 pass); a 20-day-block p
is reported beside T1's switch test and T3's primary; T1 reports its primary split into a direction part (gross flipped R) and a cost part;
T4 reports fill rates and the filled-only stratified difference and a monthly table; T3's precheck logs a tests=0 look; train_v2 refuses a
tagged non-v2 shape without `--labels-tag` and refuses to re-freeze the v2 list; slice tables assert eid / decision alignment; T7 reports the
paired mean-R change (single seed); the T7 group map and selection files are force-added to git (scratch/ is ignored).

## Addendum F (2026-12-01 ~10:20 ET, user, before any RTH outcome was read): BOTH sessions for every model test; no setup-dependent tests

User: "why are we only looking at Globex and not RTH? ... I want this model to consider both" and "why are we looking at setups? I want the market
to dictate when this thing fires, not my setups." (CLAUDE.md hr-002: every new signal is evaluated for RTH AND Globex.)
- The stat model fires from the MARKET only (its own CUSUM events + score); no further test in this family uses setup fires. T4 (the only
  setup-dependent test) is read and closed (NOT SHOWN).
- RTH arms, each built exactly as its Globex arm with train_v2's RTH variant mode (decisions 09:35-14:00 ET, labels capped at the actual RTH close,
  RTH slippage, its own frozen RTH feature list from T8's --freeze, ET-hour Gate A, 3-year burn-in):
  - **T8** v2 on RTH (already registered; runs next).
  - **T5R** the move-size forecast on RTH events (same target / baselines / criteria as T5; ES primary; DM-HAC p).
  - **T3R** bigger moves on RTH: W 0.80 ADR20, H 240 min capped at the actual close (in practice hold toward the close), blind labels
    `labels_v2_<root>_rth_w080h240.parquet`; ES primary as T3.
  - T2-style stricter fire rates on RTH are reported descriptively from T8's retrain (out of the family, like T2).
- Holm family grows to m = 8 (T1, T3, T3R, T4, T5, T5R, T7, T8); keys `t3_wide_rth_ES.json: primary.p`, `t5_size_ES_RTH.json: primary.p`.
  Already-read T1 / T4 / T5 results are re-adjusted at m = 8 (T5's p < 0.0001 is unaffected).
- The comparison chart shows each model's Globex and RTH lines separately.

## Addendum G (2026-12-01 ~14:00 ET, before any ES RTH outcome was read): the RTH-only arms T8, T3R and T5R close WITHOUT an ES look

Opus xhigh review of the RTH additions (scratchpad `opus_review_rth_additions.md`; it read synthetic DRY outputs and one direction-free
count of RTH exits at the 16:00 cap, logged as a T3R look) found no pipeline bug. The T8 DRY failed (0/5 plants) on POWER: RTH 120-min
windows hit the bracket more often (per-trade sd 0.64 R vs 0.46 R Globex), one position at a time in a 4.4-hour window halves the trades
(~1,250 vs ~2,350), and day-constant inputs add day-level noise to the score. Planted signal / noise per run is about 0.8 (Globex ~2.1).
The smallest edge RTH-only could detect is about +0.07-0.08 R. T3R (0.80 ADR / 240 min held to the close) has even less power.
The user's direction since Addendum F is ONE all-hours model with no session cut-offs (`docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md`,
row 237), which pools RTH and Globex events and so recovers the power.
- T8, T3R and T5R are CLOSED as UNDERPOWERED / SUPERSEDED by v3 (row 237), with no ES RTH look spent. Their Holm keys stay at p = 1
  (m = 8 unchanged; conservative). T5R's question (size forecast in the day session) is answered inside v3's T5A, whose slice table reports
  the day-session hours.
- `t3_wide.py --rth --run` is now refused in code unless an RTH DRY was accepted (review MF1), so no ES RTH look can be spent by accident.
