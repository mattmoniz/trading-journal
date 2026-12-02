# Does the Move-Size Forecast tell which of YOUR setup fires pay? One historical test (register row 241)

Status: **DRAFT 2026-12-02**, written before any setup dollar has been read against the forecast. Next: an Opus xhigh critique, then
freeze, then a Hydrogen build, then ONE look run by Claude. Family `setup_size_forecast_20261202`. Nothing here places an order.

## Why
- The user asked for this on 2026-12-02: "Lets do 1 design it and get it reviewed and have hydrogen build it".
- The Move-Size Forecast (T5 / T5A) predicts how big the next 2 hours will be. It replicated on never-read ES day-session data (look 710;
  PROVISIONAL until forward).
- It has never been tested against the user's own setups.
- The fastest honest answer comes from the setup fires that already happened, with one rule fixed now.
- Row 240 collects the same tag forward, from 2026-12-02; its read is on 2027-06-01. This row is the historical counterpart.
- Facts so far (counts only, no dollars read):
  - 10,173 B0 fires 2026-07-09..12-01 (RTH 7,881, Globex 2,292).
  - 95 % have a forecast within 120 minutes (RTH 98 %, Globex 86 %); median age 7 minutes.
  - No blind-stream fire falls after its blind start date in this universe.

## 1. Population (fixed now)
**Source:** the B0 fire universe of the account card's own engine, `scripts/fire_sim/unified_account.build('2026-12-01')` (hr-022), as T4 uses it
(row 232).
**Kept:**
- Both sessions (hr-002).
- direction LONG / SHORT.
- Fires dated 2026-07-09 .. 2026-11-30 (the last forecast is 11-30).
**Dropped:**
- `b0_reason == 'DEMOTED'`.
- Fires at 16:00-17:59 ET (cv-058 no-entry window; cv-051 post-close flood rows).
- Blind SIM_FORWARD_TEST streams after their blind start date. The code asserts the count; expected 0.
**Outcome:** the card's LIVE-band dollars per fire (column `pnl`, 1 MNQ), as T4.

## 2. The forecast at the fire (causal)
- f = the as-of T5A NQ forecast (`t5a_preds_NQ.parquet` pred_model) of the latest v3 NQ event with decision_ts <= the fire's minute floor
  (cv-010 / cv-118). The event must be within 120 minutes and on the same trade date. Otherwise the fire is "no forecast": counted and
  reported, never in the test.
- **PRIMARY ranking, hour-relative:**
  - pct_hour = the share of reference forecasts strictly below f.
  - Reference = the forecasts of all v3 NQ events in the SAME ET hour over the 60 completed sessions before the fire's session (as-of).
  - BIG = pct_hour >= 0.5; QUIET = pct_hour < 0.5.
  - Why: the raw forecast is mostly a clock (ET hour explains about half its variance, Opus look 716). Ranking within the hour asks "is
    this a bigger-than-usual moment for this time of day?", not "is this the morning?".
- **Reported:** the pooled pct60 (the row 239 / 240 definition), which mixes in the clock.

## 3. The one test
- **PRIMARY:** stratified BIG minus QUIET mean dollars per fire.
  - Strata: setup_type x direction x session.
  - Strata weighted by the harmonic mean of their two counts; strata missing an arm are dropped (T4's statistic, hr-022).
  - 5-day moving-block bootstrap over session dates; TWO-sided p.
  - PASS = p < 0.05. Its sign says which rule is usable: positive = skip QUIET fires; negative = skip BIG fires.
- **Reported, never gating:**
  - the raw split;
  - by strategy_family (MEAN_REVERSION vs CONTINUATION), with the mechanism stated in advance: bigger forecast moves should help
    continuation and hurt fades with fixed brackets;
  - by session;
  - ACTIVE vs SHADOW origin;
  - halves at the hr-061 confound boundary (<= 2026-10-10 / >= 2026-10-13);
  - terciles of pct_hour (monotonic?);
  - top-5-day share;
  - dollars per point of initial risk;
  - the pooled-pct60 version.
- **Total-dollar translation (reported):**
  - total P&L of all fires vs total P&L after the PASS rule removes the losing half;
  - the change in trade count.
- **Power (stated before the look):** about 9,600 scored fires. T4's interval on 1,194 Globex fires was about +-$15. The full set should
  give about +-$5-6, so the detectable difference is roughly $8 per fire.

## 4. Honesty notes
- The setups' own P&L over these months has been read many times. B0's roster was chosen on it. This interaction (setup P&L x size
  forecast) has never been read. Selection on the setups' LEVEL does not by itself create a BIG-vs-QUIET difference.
- T4 (row 232) found no help from v2 DIRECTION on Globex fires. This is a different question: size, both sessions.
- One look. No re-cut after seeing the result. Any rule that passes needs forward confirmation (row 240 collects it), then hr-031 and
  hr-073 and the user's go before Sim1.

## 5. Next steps
- **PASS:**
  - Freeze the rule as a forward-confirmation prereg, judged on row 240's tags at a fixed early date (a group-sequential plan written
    before any forward read).
  - Then a Sim1 proposal through hr-031 and hr-073.
- **FAIL:** park with the stated detectable size. Row 240 keeps logging. Size stays a forecast for brackets, not a filter.

## 6. Build (Hydrogen, after the freeze)
`scripts/stat_model/next_tests/setup_size_forecast.py`, reusing t4_judge's load / stratified code.
- **--dry:** coverage and counts only; no dollars.
- **--selftest SEED:** BIG / QUIET labels permuted within setup_type x direction x session x date. It must not reject at a rate above 5 %
  over 200 seeds. Outcome dollars are read only inside the permutation, never printed per arm. Logged tests = 0.
- **The look:** logs tests = 1 first, then reads dollars. Claude runs it after auditing the build.
