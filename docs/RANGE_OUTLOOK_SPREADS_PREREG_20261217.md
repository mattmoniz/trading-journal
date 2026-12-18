# Row 683: do spreads improve the forecast of the next 1 to 3 months' daily range? (prereg, frozen 2026-12-17 before any result)

**The user (2026-12-17):** "A lot of institutional traders look at spreads. Is there anything to be gleaned by looking at spreads from a forecasting or from an intraday trading perspective? ... I worked at a bank we're always looking at different spreads to figure out yield curves" and, to fetching the credit and curve files: "And if it's beneficial here". This is check A of the 1 to 3 month outlook (`docs/EDGE_MACHINE_DESIGN_20261217.md` section 7c).

**Why it could work (the reason, before the data):** the options market prices the next month's turbulence directly (implied volatility), the volatility curve says whether stress is expected now or later, credit spreads widen when the same companies' default risk rises, and the yield curve marks the cycle. Each is a price set by people who must hedge or fund. The question is only whether they add to what recent range already says.

**Why it matters here:** every stop and target scales with the range while the prop floor is a fixed $2,000 (section 7c item 3). A better read of the range level 1 to 3 months out is a planning input. It forecasts SIZE, never direction.

## Frozen definitions

- **Family / claim:** `range_outlook_spreads_20261217`. Script `scripts/edge_plan/range_outlook_spreads.py` (stages `selftest`, `counts`, `run --look N`). Stats only from `scripts/quant/validate.py`; prices only through `scripts/quant/panel.py load()` (default: no sealed, no vault rows).
- **Window:** sessions 2016-09-09..2025-05-16 (end pinned, cv-021); every target ends on or before 2025-05-16. Nothing after 2025-05-16 is read.
- **Daily range:** (session high - session low) / session open, same contract.
- **Target, horizon h in {21, 63}:** log of the mean daily range over the NEXT h sessions (t+1..t+h).
- **Decision time:** after session t's close (17:00 ET). Inputs known then:
  - `a20`, `a63`: log of the mean daily range over the last 20 / 63 sessions (the baseline: recent range, short and long).
  - `imp`: log of the index's own implied volatility close on day t (VXN for NQ; VIX for ES; RVX for RTY). In a log model next to `a20` this is the same information as implied-minus-realized, so that spread is not a separate test.
  - `c9`: log(VIX9D / VIX) on day t. `vxc`: log(front VIX future / second) on day t (panel `vx_pair_valid` rows).
  - `cr`: Moody's Baa yield minus the 10-year Treasury (FRED `BAA10Y`), the PREVIOUS published day's value (one-day publication lag); `dcr`: its change over 20 published days.
  - `c2`, `c3`: 10-year minus 2-year, 10-year minus 3-month (FRED `T10Y2Y`, `T10Y3M`), previous published day.
  - Files: `scratch/macro_spreads/raw/` (fetched 2026-12-17 from fred.stlouisfed.org), `scratch/iv/`. A gap is filled forward at most 3 sessions (FRED: 5), else the row is dropped. The high-yield spread (`BAMLH0A0HYM2`) is NOT used: the public file now carries only 3 years.
- **Models (ordinary least squares, intercept):** M0 = a20 + a63. M1 = M0 + imp. M2 = M1 + c9 + vxc. M3 = M0 + cr + dcr. M4 = M0 + c2 + c3.
- **Out-of-sample only:** `validate.purged_walk_forward`, 12 folds in time order, expanding, a model is fitted only on rows whose target ended before the test block began, at least 500 training rows. All models scored on the same rows.
- **Loss:** squared error of the log target. For model against base, d = base loss - model loss per row.
- **Test:** one-sided stationary bootstrap p for mean(d) > 0 with mean block 2h (`stationary_boot_p`); the Diebold-Mariano t at lag h printed beside.
- **Counted tests (Holm over 8), NQ only:** M1 vs M0, M2 vs M1, M3 vs M0, M4 vs M0, at h = 21 and h = 63.
- **Reading:** **ADD** = Holm p < 0.10 and d > 0 in both halves of the scored rows. **LEAN** = own p < 0.10 and both halves, not Holm. Else **NOT SHOWN**.
- **Described beside, not counted:** ES and RTY on the same four comparisons; M0 against the simplest rule ("the next h sessions look like the last h"); credit and curve on top of M1; typical forecast error in percent.
- **Cash hours vs overnight (hr-002):** the target is the full session's range, a day-level quantity; the cash-hours range moves with it and is not a separate cell. Recorded, not tested apart.
- **Context splits (12-14 rule):** the test is itself about volatility; no further split.

## Power, stated before the look

Overlapping targets leave few independent blocks: about 65 at h = 21 and about 22 at h = 63 in the scored rows (exact counts from stage `counts`). The selftest plants an input that truly knows the range level and a persistent input that knows nothing, at the real sample size, and prints the detection and false-add rates. Expectation written now: the implied-volatility input (M1) has a fair chance at h = 21; the credit and curve inputs move slowly and h = 63 has little power, so NOT SHOWN there would mean "cannot tell on 8 years", not "no effect".

## Next step, whatever the result

- ADD: the input enters the outlook's range forecast; the monthly outlook is then graded forward against M0 (section 7c).
- LEAN: described on the weekly page only, re-read after 12 more months of scored rows.
- NOT SHOWN: the input stays out. Two properly powered nulls would retire it (co-025); an under-powered null parks it.
- Nothing here gates a trade. Any use beyond the range forecast needs its own test.

## Result (2026-12-17 night; look 1799, second-method audit look 1800)

Selftest PASS (planted input found 60/60 at 21 sessions, 52/60 at 63; junk input passed 1/60 and 2/60). Scored rows: NQ 1,615 at 21 sessions (2019-01..2025-04, about 76 independent blocks), 1,408 at 63 (about 22 blocks).

| Added input (NQ, counted) | 21 sessions | 63 sessions | Reading |
|---|---|---|---|
| Implied volatility (VXN) on recent range | error 9.1% lower, p 0.056, Holm 0.45, both halves positive | 7.3% lower, p 0.108, second half negative | **LEAN** at 21; NOT SHOWN at 63 |
| Volatility curve on top of implied vol | +0.0%, p 0.50 | -6.2% | NOT SHOWN |
| Credit spread (Baa minus 10-year) | -16.2% (worse) | -40.9% (worse) | NOT SHOWN |
| Yield curve (10y-2y, 10y-3m) | -18.7% (worse) | -56.4% (worse) | NOT SHOWN |

Described: implied vol on ES +11.5% (p 0.018) and RTY +23.2% (p 0.015) at 21 sessions, same sign, second halves small; the three indices share their days, so this is not three confirmations. Fitted baseline against "next = last": NQ +4.2% (p 0.10) / +10.8%; RTY loses to it (-11% / -35%: fitted on calm 2017-19, scored from March 2020).

Second method (independent monthly refit): implied vol +9.9% / +7.4%; credit -13.9% / -35.5%; curve -10.0% / -35.0%: agrees. Without the scored rows of 2020-02..06: implied vol +5.7% / +3.5%, credit -0.9% / -12.3%, curve -4.8% / -17.2%. In 2022-25: implied vol +4.1% / -2.4%, credit +1.9% / -0.4%, curve -4.2% / -19.1%.

**Reading.** Implied volatility helps the 1-month range forecast a little, in the same direction on all three indices, most of it in the 2020 shock; it does not clear the bar for 8 tests, so it is a lean. The volatility curve adds nothing to it. The credit spread adds nothing (its damage was the 2020 shock). The yield curve makes the forecast worse in every cut. The forecast is loose either way: a typical miss of about 33% at 1 month and 38% at 3 months. At 63 sessions there are about 22 independent blocks, so "not shown" there is under-powered, not a proof of nothing.

**Next (as written above):** the monthly outlook uses recent range + implied vol and is graded forward against "next = last"; credit and curve stay out, parked; re-read after 12 more months of scored rows. Nothing gates a trade.
