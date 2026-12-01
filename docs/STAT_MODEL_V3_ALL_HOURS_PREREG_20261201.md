# DRAFT pre-registration: Statistical Edge Model v3, ONE all-hours model (written 2026-12-01 ~13:30 ET, before any v3 outcome exists)

Status: DRAFT for the user's OK and an Opus xhigh critique; nothing is built or run on outcomes until both. Register row 237, family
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
