# Style tide, step 1 (premise): does the style that pays persist from day to day? Pre-registration (row 256, mining C4)

Status: FROZEN 2026-12-02 23:15 ET (J208 build audited; no real style return computed before this line). Was DRAFT. RESULT (look 799): P2 RTH passed Holm m=4, BUT CORRECTED same night (J210 + Claude re-check): it is mostly volatility / activity persistence leaking through the linear control -> NOT SHOWN beyond volatility; C4 PARKED.
Family: `style_tide_20261202`. Registry: `mining_candidates` slug `c4_style_tide_premise` (cohort 2027-Q1, class B).
Why: the user's standing view that a regime pocket IS edge if a causal rule detects it, rides it and stops it (memory 12-02), and Opus's
mining design C4. Before building any router, test the PREMISE: if style returns do not persist, no router can ride them.
User 2026-12-02 night: "Models then this" (model work first, then pull / stack).

## 1. Data
- 1-minute stitched bars, NQ, ES, RTY, 2016-09..2022-12 (the Sierra 10-year set; RTY never read; NQ / ES never asked this question;
  row 250 read NQ / ES breakouts 2021-24, which only affects style S2's novelty, stated). Never 2025-05-17..2026-06-14 (sealed).
- Both sessions: RTH styles S1-S6 below; Globex for S1, S2, S4 (where defined), reported separately (hr-002).

## 2. Six mechanical styles (geometry fixed here, in ADR20 units, written before any data; entries at the next bar OPEN after the signal
bar closes, cv-118; one position per style at a time; returns GROSS in ADR20 units, since the premise is about persistence, not profit)
- **S1 fade extension:** close beyond the prior 60-minute high (low) by >= 0.05 ADR20 -> short (long); stop 0.15 ADR20, target 0.15 ADR20,
  time exit 30 minutes.
- **S2 follow break:** first close beyond the session part's high (low) so far, from 10:30 (RTH) / 18:30 (Globex) -> long (short); stop
  0.15, target 0.30, time exit 60 minutes.
- **S3 opening range follow (RTH):** first close beyond the 09:30-10:00 range -> follow; stop at the other side of the range or 0.20 ADR20
  (nearer), exit 12:00.
- **S4 VWAP reversion:** price >= 0.25 ADR20 from the session-part VWAP -> fade toward VWAP; exit at the VWAP touch or 60 minutes; stop 0.15.
- **S5 gap fade (RTH):** at 09:31, if |open - prior RTH close| >= 0.10 ADR20, trade toward the prior close; exit at the fill or 11:00;
  stop 0.15 beyond the open.
- **S6 close momentum (RTH):** at 15:30 follow the sign of the 09:30-15:30 return; exit 16:00 (published intraday-momentum style; look 88
  found no profit, used here only as a style series).
- Daily style return r[style, root, day] = sum of that day's trade returns (0 if no trade; days with no trade flagged).

## 3. Market-direction control
For each style x root: regress r on the same day's index return (open-to-close, ADR20 units) and its absolute value (direction and day
size) using only the prior 250 days (rolling, causal); the residual e is the style's return beyond market direction and size.

## 4. Tests (m = 4: P1 and P2 for RTH and for Globex, one Holm family at 0.10, one-sided > 0; set 2026-12-02 at the J208 audit, before any real return)
- **P1 (day to day):** pooled lag-1 autocorrelation of e across all style x root series with a non-zero trade on both days (series fixed
  effects; Fisher-z of the pooled correlation).
- **P2 (week to week):** the same on non-overlapping 5-session sums of e.
- Inference: a joint block bootstrap over DATES (all series resampled together, 20-session blocks), 3,000 resamples, so the cross-series
  and cross-root dependence is kept.
- Descriptive (0 tests): per style, per root, per session; halves (2016-19 / 2020-22); lag 2-5; the share of style pairs whose sign
  persists.
- Power (Opus appendix A, independent unit-days: rho 0.03 needs 8,711; ~1,550 days x up to 18 series give more than that, but the
  series are correlated, so the bootstrap is the judge). A null with MDE rho <= 0.03 is a powered null.

## 5. Decision
- P1 or P2 passes -> step 2: a state router (T5A size rank, VIX1D / VIX tercile, 10-session variance ratio of 5-minute returns) picks
  tomorrow's style; its own prereg; judged on history once then FORWARD (needs the free slot).
- Both fail with MDE rho <= 0.03 -> C4 parked as a powered null (no router built); otherwise parked, not powered.

## 6. Build and validation before freeze (Hydrogen Medium, outcome-blind)
The style generator is validated on SYNTHETIC bars before it ever sees real bars: (a) a planted persistent style (an AR(1) phi 0.2 regime
in which S1 pays) is detected by P1; (b) i.i.d. random-walk bars give P1 / P2 false-pass rates within binomial bounds at 0.05;
(c) entries use the next bar's open only (a unit test that shifts the signal bar's close breaks nothing). Counts of trades per style /
root / day on REAL bars may be reported (no returns). Then FREEZE, then ONE EXPLORE look (tests 2) run by Claude.

## 7. Built and validated (J208, merged; Claude audit)
- scripts/style_tide/{styles.py, premise.py, validate_synthetic.py, real_counts.py}. ADR20 identical to events.py; next-open entries unit-tested;
  hard date guards (<= 2022-12-31, never the sealed year). Real-bar trade counts only (no returns): 1,009-6,293 trades per style / root / session.
- Null calibration: J208's 200 short (600-day, 1-root) histories gave P1 9.0% / P2 7.5% at 0.05 (inside its loose 99% band); Claude re-ran
  400 histories at the REAL size (1,500 days x 18 correlated, t(4), gapped series): P1 4.0%, P2 2.2% -> valid (slightly conservative).
- Planted AR(1) phi 0.2 persistence detected (pooled RTH p_raw 0.03 at 800 days).
- Holm family set to m = 4 (P1 / P2 x RTH / Globex) at the audit; the look declares tests = 4.

## 8. Result (look 799; the first --real run logged 799 and crashed parsing the id BEFORE loading any real bar; rerun under the same look)
| Session | Test | rho | p raw | Holm m=4 | pass | MDE rho |
|---|---|---|---|---|---|---|
| RTH | P1 day to day | -0.025 | 0.98 | 1.0 | no | 0.032 |
| RTH | **P2 week to week** | **+0.061** | **0.021** | **0.084** | **YES** | 0.074 |
| Globex | P1 | -0.017 | 0.72 | 1.0 | no | 0.072 |
| Globex | P2 | +0.033 | 0.23 | 0.69 | no | 0.110 |
Descriptive P2 breakdown (RTH, same look, 0 tests; scratch/style_tide/p2_breakdown.json): S4 VWAP reversion +0.175 (p 0.0004) carries it;
fade styles S1 / S4 / S5 together +0.103 (p 0.004); follow styles S2 / S3 / S6 +0.015 (nothing); roots NQ +0.070 / ES +0.041 / RTY +0.052
(RTY never read before, same sign); halves 2016-19 +0.072 / 2020-22 +0.036 (same sign, weaker lately). Daily persistence: none (all
styles near zero or negative; lags 2-5 ~0).
Reading: the style that pays does NOT persist day to day, but whether FADING BACK TO VWAP is working this week carries into next week (a
balance-vs-trend week regime). EXPLORE result (persistence of gross residual style returns, not profit).
Next (section 5): step 2 = its own prereg: a weekly router that runs fade styles (VWAP reversion first) only in weeks after they worked,
judged on NET P&L vs always-on with a history screen on the not-yet-read 2023-2024 era? (2023+ is read DB-era data: state it) then FORWARD;
needs the free slot. P1 is close to a powered null (MDE 0.032 vs the 0.03 bar): daily style rotation is not worth pursuing.

## 9. Correction (same night, before any new data was read): the P2 pass is mostly volatility leakage
J210 (Hydrogen High design critique of the step-2 router) found, and Claude re-derived on the same already-read 2016-22 panel (look 799,
descriptive): the section-3 control (linear in the day's return and |return|) does not remove S4's curved response to day size or the
zero-trade days, so a 'positive residual week' is mostly a BUSY week (corr of weekly residual with weekly trades 0.31, with weekly |market
return| 0.28). Controlling the weekly residual for weekly |market return|, its square and trade count drops S4's calendar-week persistence
from 0.127 to 0.045. And the step-2 router (ON after a positive residual week) picks WORSE weeks: S4 gross -0.118 ADR20 / week ON vs
-0.056 OFF (ES -0.153 vs -0.088, NQ -0.161 vs -0.111, RTY -0.028 vs +0.045). S4 is also gross-negative (about -$2.69 / trade on NQ),
far below the $15 Gate Zero floor.
Verdict: weekly style persistence beyond volatility is NOT SHOWN; what persisted is activity (busy weeks follow busy weeks), which the T5A
size model already captures. Row 257 (router) is NOT run. C4 is PARKED. Design lesson for any future style / regime test: the market
control must include day size non-linearly and activity (|ret|, |ret|^2, intraday range, trades), fitted on trade days only.
