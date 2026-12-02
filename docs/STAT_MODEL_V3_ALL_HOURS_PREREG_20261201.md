# DRAFT pre-registration: Statistical Edge Model v3, ONE all-hours model (written 2026-12-01 ~13:30 ET, before any v3 outcome exists)

Status: FROZEN 2026-12-01 (user OK "You have my ok"; Opus xhigh critique applied as section 7). Inputs frozen: 149 columns per root
(123 v2 + 19 htf_* + 6 roll_* + min_to_halt), scratch/stat_model/feature_list_v3_<root>_frozen.json; code scripts/stat_model/train_v3.py;
7 A random-walk check ACCEPT (scratch/stat_model/v3/rwcheck.json). Amendments from here are appended, never edited in. Register row 237, family
`stat_edge_model_v3_20261201`.

User, 2026-12-01: "I want this model to consider both [RTH and Globex]"; "I want the market to dictate when this thing fires, not my setups";
"it doesn't have to be a cut off of Globex at 8:30 ... or 9:30 ... It can just be a rolling timeframe based on volume and all the other factors
we like to consider, and volatility and price action ... I don't want time to be a cut-off in this model. I want it to be based on what it sees
in the market at the moment."

## What changes from v2 (row 228) and why

v2 was Globex-only (v1's only lead was overnight); the RTH-only re-run (T8, row 236) could not detect a planted +0.03 R edge in its DRY (0/5).
v3 is ONE model for every hour the market trades. No session or clock boundary decides anything; the only stops are the times the market is
closed (the 17:00-18:00 ET daily halt and the weekend). v2 keeps running as its own forward shadow, unchanged.

## 1. When it can fire

Candidate moments = the existing CUSUM events (price-move triggered, `events_<root>.parquet`) at ANY hour: about 129,500 ES and 121,900 NQ
since 2016-10 (57 percent in the day session, 43 percent overnight). No time filter, no dead zone in the research model (the live 09:30-09:35 and
16:00-18:00 no-new-entry rules of Sim1 are live trading rules; they would apply only if v3 ever traded, which needs the user's go). A decision
whose bracket cannot fill before the 17:00 halt simply has no label.

## 2. What it predicts (the label)

One bracket, as v2: stop and target at W = 0.40 x ADR20 from the FILL print, time barrier 120 minutes, cut ONLY at the 17:00 halt (a day-session
trade is never cut at 16:00). Fills, slippage and costs use the band of the moment the order fills (day-session slippage for fills 09:30-16:00 ET,
overnight slippage otherwise), STRESS and REALISTIC as v2. Labels built blind (`labels_v2.py`, new all-hours mode, tagged file with its shape).

## 3. What it sees (inputs)

- All 123 frozen v2 inputs, rebuilt for every hour (the bar / tick feature code already covers both sessions).
- NEW rolling inputs, so the model is never forced to think in sessions: rolling 60 / 240-minute range / ADR20, distance to a rolling 240-minute
  volume-weighted price (z-score), rolling 60 / 240-minute aggressor delta, rolling 240-minute high / low distance, minutes since the rolling
  240-minute high / low. Causal (bars with ts <= decision - 1 min, cv-118).
- NEW higher-timeframe inputs (user, 2026-12-01: "consider multiple days on a bigger time frame ... like a four hour timeframe ... how the
  market has moved, where it is today, is it getting ready to move in a different direction"). v2's 123 inputs see only today, the prior day,
  the prior week's high / low and the week / month open; nothing describes the multi-day trend. Added, all ROLLING (windows end at the decision
  minute, never clock-aligned 4-hour bars), in ADR20 units, causal as above:
  - trend: return over the last 4 h, 1, 3, 5 and 20 trading days; slope of a rolling 20-day volume-weighted price; up / down closes in a row
    of rolling 4-hour bars;
  - structure: the last 6 rolling 4-hour bars making higher highs / higher lows or lower highs / lower lows (counts), and where price sits in
    the 5-day and 20-day high-low range (0 = at the low, 1 = at the high), minutes since the 5-day / 20-day high and low;
  - stretch (ready to turn?): distance from the 20-day volume-weighted price (z-score); 4-hour and 1-day move versus its own 60-day spread;
  - coiling (ready to move?): 5-day range / 20-day range, and the last 4-hour range / the 60-day median 4-hour range.
  An arm WITHOUT this group is reported next to the full model (does the bigger picture help?), descriptive, not gating.
- Clock inputs (minutes into the trading day, phase, weekday) stay as INPUTS the model may weigh, never as filters; an arm without them is
  reported (does the model need the clock at all?).
- Feature list frozen before any training.

## 4. How it decides

Two LightGBM regressors (long, short) on gross R, 400 trees, v2's settings; score s = (pred_long - pred_short) / 2; it fires on the top 15 percent
of |s| over the trailing 60 trading days of ALL hours pooled (no per-hour or per-session threshold); one position at a time; walk-forward folds
Dec 14 to Dec 13 with a 3-year burn-in (first test year 2019-12-14), purge and embargo as v2.

## 4b. Build choices fixed before the DRY (from the Opus xhigh RTH review, 2026-12-01 ~14:00 ET; next-tests Addendum G)

- Events: a new `ALL` session in train_v2 keeps every CUSUM event, including 16:00-17:00 ET; no 09:35 / 14:00 limits.
- Label cap: each day's actual last trade before the CME halt + 1 s (generalising `rth_close_s`), NOT a nominal 17:00 (an early-halt day
  would otherwise run hours past the last trade). New `ALL` session column, asserted by `load_labels`.
- Costs: entry slippage by each fill's own time (day-session band 09:30-16:00 ET, overnight otherwise); exit slippage by the exit's time.
- Inputs: a new frozen ALL feature list. The nine day-session-only inputs (opening range, RTH open, RTH VWAP ...) are missing overnight and
  stay missing (the trees handle it); the clock inputs stay, with the no-clock arm reported.
- Firing threshold: ONE pooled top-15 percent over all hours (scores are in R units, so hours with bigger expected moves may earn more
  fires: that is the market deciding). The fire share by ET hour is reported.
- Gate A: ET-hour cells (as v2). The RTH review found day-constant inputs add day-level noise that dilutes this gate; the pooled all-hours
  sample has about 2.3x the RTH-only events, which the DRY must show is enough. If the DRY fails, the first redesign candidate is removing
  the day-level part of the score before the threshold (review option c), with a fresh DRY.
- Forward: an all-hours forward population of its own (the v2 forward shadow is Globex-only) with a parity replay before it starts.
- Live dead zones (09:30-09:35, 16:00-18:00 no new entries) do not apply to the research model; they are the user's call if v3 ever trades.

## 5. The tests (ES = the honest skill test; NQ = description)

- DRY first, on NQ (spent): 10 label shuffles (<= 2 may pass) and 5 planted +0.03 R edges (>= 4 must pass). If the DRY fails, v3 is redesigned
  before ES is touched.
- ONE ES look: Gate A = rank IC on ET-hour cells (p < 0.05); Gate B = beats hour-matched random timing (p < 0.10). PASS = both. Net R at STRESS and
  REALISTIC, both calendar halves, by test year with the decay check, and the Addendum E slice table (hour, weekday, week of month, month,
  volatility / pace / volume terciles) all REPORTED, never gating (the user does not want time to decide; the slices show where it works).
- Size forecast all-hours (T5A): the passed T5 design (strong baseline, DM-HAC 20, >= 2 percent MSE, >= 0.01 IC, both halves) on all-hours
  events, ES primary.
- Holm across v3's ES gate and T5A (m = 2, alpha 0.10).

## 6. Next-step tree

- PASS -> NQ v3 forward shadow next to v2 (no orders, nightly), the comparison chart's v3 line, forward read after 2 years / kill at 100 trades
  below -0.10 R; any Sim1 use only through hr-031, hr-073 and the user's go.
- Skill without profit (Gate A / B pass, net <= 0) -> v3 + the size forecast as a sizing / bracket layer (the T5 lead), tested separately.
- FAIL -> park with the DRY and ES numbers (co-025); the rolling-input arm and the no-clock arm say what to try next.

## 7. Critique amendments (2026-12-01 ~15:00 ET, Opus xhigh critique `opus_critique_v3_prereg.md` in the session scratchpad; BINDING, they supersede the text above wherever they conflict; still before any v3 outcome)

Claude verified the two largest findings independently before adopting them (cv-020): (i) on a driftless random walk with zero edge
(own script, 2 + 4 seeds), a "fade the 20-day range position" score "beat" the same-calendar-month random pool by +0.019 to +0.029 R
while a forward pool gave +0.002 / -0.002 R; (ii) the bars have NO trading in 16:15-16:29 ET on weekdays before trade date 2021-06-28
(3 NQ / 7 ES sessions with any bar there, vs 1,352 after).

**A. Gate B (MF1).** Gate B = fired trades beat a FORWARD random pool: per trade, the mean STRESS net R of all events with the same ET hour
and side whose decision is more than 120 min after the trade's decision and within the next 63 sessions (if fewer than 50, add events more
than 61 sessions before). One-sided, 5-day blocks, p < 0.10. The v2 calendar-month pool and a far pool are REPORTED, never gate. Before the
DRY, a random-walk check (synthetic) runs fade / momentum / noise scores through v3's fire rule and this Gate B over 10 seeds; accepted only
if |mean(gain - own mean R)| < 0.004 R and within 2 SE of 0 for every score. Every timing read (forward too) uses this pool.

**B. Freshness and PASS (MF2, S10).** In ES's test window 35,008 of 87,453 events (40 percent) are v2's population (outcomes read by looks
665, 667, 675, 679, 684; 683 at 0.80/240; 677 size). The other 52,445 (FRESH: day session + 16:00-17:00 decisions, split by v2's own
population rule) were touched only by look 687 (direction-free). The split only labels which outcomes are fresh; it never decides firing.
The ES look is kind EXPLORE (tests = 2). v3 ES PASS ("worth a forward test", never "confirmed") = all-hours Gate A p < 0.05 AND all-hours
Gate B p < 0.10 AND fresh-events Gate A IC > 0 AND fresh-events Gate B gain > 0; a pass whose fresh part is <= 0 is NOT SHOWN ("carried by
already-read data"). Reported: the share of the Gate B gain from v2-population trades. Confirmation is forward only.

**C. Holm (MF3).** Holm over {v3, T5A}, m = 2, alpha 0.10. v3's p = max(all-hours Gate A p, Gate B p) (both must hold); PASS also needs
Gate A p < 0.05 alone and B's fresh conditions. T5A's p = DM-HAC (lag 20) on ES FRESH day-session events with a full 120-min window only
(T5's already-read Globex PASS would decide an all-hours T5A by construction); T5A PASS = T5's criteria on those events (>= 2 percent MSE,
>= 0.01 IC gain, both calendar halves). All-hours and Globex numbers reported. T5A's permutation selftest runs on NQ and ES day-session
events before the ES look.

**D. DRY (MF4).** On NQ (spent), before the ES look. Shuffle: labels move between permuted 5-day blocks WITHIN the same ET hour, both sides
together. Acceptance (v2's rule): 10 shuffles (fresh seeds) and 5 plants at +0.03 R on sign(delta_15); ACCEPT iff <= 2 of 10 shuffles and
>= 4 of 5 plants pass both all-hours gates (Gate B per A). Reported only: 5 plants at +0.05 R; 5 SLOW plants at +0.03 R on sign(htf_ret_5d);
the fresh-events statistics; between-session share of var(score) for full and no-HTF models; fire share by ET hour in shuffles vs plants.
The A random-walk check passes first. Expected P(ACCEPT) about 15-60 percent: a first failure is not a surprise. At most 2 DRY rounds;
round 2 may change only items from E, chosen and written here before it runs, fresh seeds. If round 2 fails: no historical ES look; v3
goes straight to the forward test (F) with its measured detectable size stated.

**E. If the DRY fails (MF6; replaces the 4b redesign sentence).** Round 2 may use only, in order: (1) the market-state score of G as the
firing score if not already used, else raw |s|; (2) subtract from s the running mean of s over the events of the previous 1,380 traded
minutes, excluding the current event (causal). If (2) is used, v3's gates do not answer the higher-timeframe question (its signal is mostly
day-level); that gets its own prereg. Gate A always uses ET-hour cells; within-session and month x hour cells are never used (random walk:
+0.30..+0.35 and +0.06..+0.10 IC with zero edge).

**F. Forward (S5).** ES AND NQ all-hours forward shadows, no orders, scored from the first session after the freeze. Kill check at 100 trades
per root: mean net R < -0.10. ONE read at 2 years: forward Gate A IC > 0 at p < 0.05 on each root AND the 90 percent lower bound of NQ mean
net R > -0.03; forward Gate B (pool A) reported. The comparison chart decides nothing in between (cv-006).

**G. Firing score (S2).** Under no edge a tree's prediction spread grows with label spread (day session ~1.4x overnight), so a raw pooled
top-15 percent would hand fires to the noisier hours. The firing score is z = s / (trailing-60-session sd of s among events in the same
rv_60 decile; deciles cut on training years): a market-state scale, no clock. Raw pooled |s| is reported as an arm, with fire shares by ET
hour (real run and DRY shuffles).

**H. Halts (MF5; supersedes "the only stops are 17:00-18:00 and the weekend" in sections 1, 2, 4b).** CME equity futures also halted
16:15-16:30 ET every weekday until trade date 2021-06-28, at 13:00 / 13:15 ET on holiday and early-close sessions, and at 09:30 on
2018-12-05 and 09:15 on 2021-04-02. `halt_calendar.csv`, built from these rules and asserted against the bars, lists every halt. A label is
cut at the FIRST halt after its fill (last trade before it + 1 s), never holds through one, and stores the cap used. New causal input:
minutes to the next scheduled halt (public in advance). CUSUM resets and ADR20 are anchored at the 18:00 reopen: a market boundary, not a
clock cut-off (N7).

**I. Arms (MF7).** Computed on NQ only (spent), before the ES look, as diagnostics; they never select anything for ES; a v4 chosen from them
is judged on forward data only. (a) no-HTF: without the htf_* inputs, and a second version also without d_week_open, d_month_open, d_pw_high,
d_pw_low; (b) no-clock: without msess, min_since_rth_open, dow, phase (stated: the session stays visible through the day-session-only
inputs' missingness and the same-minute ratios); (c) rolling-only: without the session-anchored inputs (list frozen with the feature list).

**J. Inputs (S3, S4).** The HTF group is frozen by name at freeze time from `features_htf.py`. htf_ret_4h_z and htf_ret_1d_z are dropped
(rank-identical to htf_ret_4h / htf_ret_1d). The section 3 rolling inputs ARE built (roll_*: 240-min VWAP z, 60 / 240-min delta, 240-min
high / low distance and minutes since). The 3- to 20-day inputs are 84-98 percent day-constant, so the between-session share of var(score)
is expected above v2's 0.62-0.69. Roll back-adjustment keeps the real halt / weekend gap at a roll (offset measured between the two contracts
at the same minute from bars_1m), not zeroed.

**K. Hygiene and reporting (S6-S9, N3-N4).** v3 looks log family `stat_edge_model_v3_20261201` and this prereg (train_v2 variant mode fixed
to take them); --freeze writes this prereg; ALL branches in feature_list_path / load / labels_v2.build (session = ALL); the features_htf merge
asserts decision_ts alignment. Entry slip by entry time, exit slip by exit time. Reported separately: 16:00-17:00 decisions (untradeable live,
cv-058; composition changed 2021-06-28), 18:00-18:05, 08:30-08:35, 09:30-09:35, 14:00 on FOMC days; decisions at exactly 17:00 are
unlabelled; each fold's warm-up threshold. co-025: a v3 FAIL counts as a powered null only if the DRY was ACCEPTED at +0.03 R; a result
resting on the fresh events alone (MDE ~0.06-0.08 R) does not.

**L. v2 audit first (S1).** v2's ES Gate B (+0.033 R, p 0.016, look 665) used the month pool and v2 is a partial fader. It is re-scored
with pool A on the spent v2 ES trades, post hoc, logged tests = 0, before v3's ES look; the result goes on register row 228 and the chart
note, whatever it shows.

## 8. DRY round 1 result and the round-2 choice (2026-12-01 ~14:40 ET, BEFORE round 2 runs; no real outcome statistic was read)

Round 1 (NQ, synthetic labels; scratch/stat_model/v3/dry.json): shuffles 0/10 pass, +0.03 R plants on sign(delta_15) 3/5 (needed 4), reported
+0.05 R plants 5/5, slow +0.03 R plants on sign(htf_ret_5d) 3/5. NOT ACCEPTED. Every plant passed Gate A (p 0.0001); the two failures were Gate B
(p 0.15 / 0.17: planted capture +0.009 R vs noise ~0.01 R).
Probe (scripts/stat_model/v3_round2_probe.py, round2_probe.json): round 1's saved scores re-fired under each 7 E option (no retraining,
thresholds from test rows only, the round-1 rule re-scored the same way for reference):

| option | shuffles pass | +0.03 plants pass | slow plants pass |
|---|---|---|---|
| round-1 rule (reference) | 0/10 | 4/5 | 3/5 |
| (1) raw pooled abs(s) | 0/10 | 3/5 | 3/5 |
| (2) s minus the running mean of s over the previous 1,380 traded minutes | 0/10 | 5/5 | 1/5 |

**Round 2 = option (2) (day-level demeaning), with the market-state threshold of 7 G on the demeaned score.** Fresh seeds 326-350, same
plan (10 shuffles, 5 + 5 + 5 plants), same acceptance rule. Stated cost, as 7 E requires: with (2), v3's gates no longer answer the
higher-timeframe question (slow multi-day plants 1/5): the HTF inputs stay in the model and may shape intraday timing, but a day-level
"which way is the bigger picture leaning" edge is removed from the score. That question gets its OWN pre-registered day-level test
(row 238, written next), judged in days rather than trades. If round 2 fails, no historical ES look; v3 goes to the forward test (7 F) with
its measured detectable size.

## 9. Pre-ES input bug fixes (2026-12-01 ~19:10 ET, written BEFORE any re-verification run; no ES outcome read)

Found by Gemini Neon, verified by Claude and the Opus xhigh build review (scratchpad opus_review_v3_build_and_htf.md, Part C). Decided on
CORRECTNESS, not on NQ results (Gemini's "NQ improved" numbers are not a reason and are disregarded). Input-value bugs on ~3-4% of events:
- gap_adr and open_vs_prior_value lack the same-contract mask on roll days; vwap_sess_slope_15 lacks a same-session/contract mask;
- min_to_halt ignores early closes before 2021-06-28;
- COT: reports dated 2023-01-31..2023-03-14 (ION incident) were released late (CFTC special announcements: 2/24, 3/3, 3/8, 3/10, 3/14, 3/16,
  3/21); availability uses those actual release dates (per-report overrides).
Fixes go into a v3-ONLY features file (features_bars_<root>_v3.parquet; v2's frozen inputs and its forward shadow are untouched); same 149
columns. Also: eid / decision_ts alignment asserts for tick features and labels; forward history 122 sessions; parity on pred_long/pred_short.
RE-VERIFICATION (not a third round): DRY round 2 re-run on the fixed inputs with the SAME seeds 326-350 and the same acceptance rule.
FALLBACK fixed now: if the re-run does not ACCEPT, the ES look uses the ORIGINAL (pre-fix) inputs that passed round 2, and the fixes apply
only to the forward test. The ES look runs before any v3 forward model is saved.

Section 9 RESULT (2026-12-01 ~19:45 ET, before the ES look): the fixes were applied by Hydrogen J164 (merged 190d3ce7 after an Opus xhigh
review, verdict MERGE AS IS). Same-seed DRY round 2 on the FIXED inputs (look 705): shuffles 0/10, +0.03 plants 5/5, +0.05 plants 5/5,
slow 0/5 -> ACCEPT (scratch/stat_model/v3/dry_round2_reverify_fixed_inputs.json); random-walk check under demean ACCEPT in 4 synthetic set-ups
(rwcheck_demean.json). So the fallback is NOT used: the ES look uses the FIXED inputs (features_bars_ES_v3 sha256 fc667fb4..., features_htf_ES
36da9c47...). Main-tree rebuilds byte-identical to the reviewed files; outcome-free alignment preflight passed for NQ and ES.

## 10. Forward read: what it REPORTS (appended 2026-12-01 19:37 EST, after the ES look 709, BEFORE any forward session is scored; Opus xhigh result review S7)
The 7 F forward read (NQ primary, ES reported; 2-year read, kill at 100 trades < -0.10 R) is unchanged: its gate is the whole fired
population. The ES look's post-hoc slices (looks 712/713) are leads to REPORT, never filters, never gates, never a reason to stop early
(cv-006). The forward read will report, beside the primary:
  (a) timing gain and net R by session index within the model window: sessions 1-60 / 61-120 / 121+ after each Dec 14 retrain;
  (b) the live-tradeable subset: minus 09:30-09:35 ET (cv-057) and 16:00-18:00 ET (cv-058);
  (c) ET hours 08:00-11:59 vs all other hours;
  (d) the Addendum E slice table (weekday, week of month, month, volatility / pace / volume terciles), which was NOT produced for look 709.
The combination with the size forecast (section 6 "skill without profit" branch) is a SEPARATE forward-only prereg with its own register row.
