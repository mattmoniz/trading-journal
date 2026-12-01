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
- Clock inputs (minutes into the trading day, phase, weekday) stay as INPUTS the model may weigh, never as filters; an arm without them is
  reported (does the model need the clock at all?).
- Feature list frozen before any training.

## 4. How it decides

Two LightGBM regressors (long, short) on gross R, 400 trees, v2's settings; score s = (pred_long - pred_short) / 2; it fires on the top 15 percent
of |s| over the trailing 60 trading days of ALL hours pooled (no per-hour or per-session threshold); one position at a time; walk-forward folds
Dec 14 to Dec 13 with a 3-year burn-in (first test year 2019-12-14), purge and embargo as v2.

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
