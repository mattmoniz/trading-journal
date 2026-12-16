# Published forced flows, batch 2: the Threshold rebalancing signal (T) and month-end Treasury buying (M). Prereg FROZEN (2026-12-13, written right after the 16:07 ET self-test)

Family `published_flows_20261213`, register row 492. Two tests of FORCED flows (money that must move by rule, not by opinion), both taken
from published papers and neither tested here before. Origin: the user 2026-12-13, restating the prop challenge: "my challenge to you was
trying to find out and scour around for [edge] yourself ... either in the data or in research online, anything". Claude ran three
literature sweeps (dealer gamma, equity-index flows, other futures), mapped every hit to the register, and these two are what was left
that is (a) published with a named forced trader, (b) untested here, (c) testable on bars already on disk.
Runner `scripts/quant/flow_threshold.py` (imports the frozen row-274 kit: `flow_calendar.py` score / placebo / calendar, `f2_pre_fomc.py`
sigma20 / summ / sha / stages, `evaluate.py`, `validate.py`, `panel.py`; hr-022). Self-test 15/15 (`scratch/quant/pubflows/selftest.log`).

## 1. Why
- **T.** Harvey, Mazzoleni & Melone (2025, NBER w33554; full text read by Claude). Pension, target-date and balanced funds hold a roughly
  60/40 stock / bond mix inside a tolerance band. When stocks beat bonds enough to breach the band, the fund must sell stocks and buy bonds
  over the next day. Their Threshold signal (Appendix B eq. B.1, eq. 2) predicts the next day's S&P-minus-10-year-note futures return:
  Table 1 coefficient -0.41 (se 0.11), S&P alone -0.33; 1997-09 .. 2023-03; the effect is gone within about two weeks; stronger when the
  signal is large. Row 274 tested the paper's OTHER signal (Calendar, month-end): absent on our 2016-23 data (regression -0.008, t -0.05,
  against the paper's -0.30). Row 274's result line: "Threshold signal untested". This is that test.
- **M.** Hartley & Schwarz (month-end Treasury flows, 1990-2018): bond index funds must buy longer bonds at month-end, when the index's
  duration extends. 10-year futures rose +0.14% over the month's last 2 sessions, +0.17% over the last 3, +0.22% over the last 5; a
  Sharpe ratio near 1 after costs. No published check on 2019-2026. The index's month-end pricing time moved from 15:00 to 16:00 ET on
  2021-01-14. Register checked 12-13: no "Hartley", "duration extension" or month-end Treasury row.
- Honest prior (Claude, before any result): T about 1 in 4 to pass the whole rule (its sibling signal was absent here); M about 1 in 3
  (a 2018 paper on a well-known flow, likely front-run since). T matters for the prop bucket (ES is on Lucid); M can only ever be a
  personal-account trade (ZN is not on Lucid, and there is no micro ZN).

## 2. The rules (copied from the papers; one translation choice, section 9)
- **T signal.** 26 copies of a 60/40 portfolio, one per band delta = 0%, 0.1%, ... 2.5%. Each drifts with the day's ES and ZN futures
  returns (16:00 / 15:00 ET marks, both known by the 16:00 decision): d = w(1+R_ES) / (w(1+R_ES) + (1-w)(1+R_ZN)); that band's signal for
  the day = d - 60%; its weight after the day = 60% when its weight BEFORE the day was at least delta from 60% (it rebalanced during the
  day), else d (eq. B.1, literally). Threshold signal_t = the simple mean of the 26 (eq. 2). Every band starts at 60% on the stage's
  first row; the first 63 sessions are a warm-up (the widest band rebalances about once a quarter) and are never traded.
- **T trade.** Each session t after the warm-up: hold sign(-c_t) x 1 MES from t's 16:00 ET mark to the next row's mark, where c_t =
  signal_t minus the mean of its own prior 252 values (`validate.causal_demean`, prior rows only). Stocks more overweight than usual ->
  short. Always in the market; closed on the stage's last row. Daily x_t = the day's net $ (`evaluate.pnl_from_positions`, PERSONAL MES
  fee + 1 tick per side on every change, rolls charged) / (1 MES notional at the entry mark x sigma20 known at entry).
- **M trade.** Long ZN from the 15:00 ET mark of the 4th-to-last NYSE session of the month to the mark of the last session (the last 3
  sessions' returns). One window per month. x = net $ / (notional at entry x sigma20 x sqrt(3)), `flow_calendar.score` with the PERSONAL
  ZN entry of `contract_specs.json` ($100 a point, one tenth of a ZN, fee $2 + 1 tick per side: costs per point are a little higher than
  a full ZN's, so the test is conservative; $ figures are per one tenth of a ZN).

## 3. Data and counts (outcome-blind; `scratch/quant/pubflows/counts.json`)
Panel daily ES / NQ / ZN (the sealed year 2025-05-17..2026-06-14 never loads). Modern 2016-09-09..2025-05-16: T 2,175 trade days
(2016-12-07 .. 2025-05-16), 370 position flips, short on 60% of days; M 104 windows (2016-09-27 .. 2025-04-30), placebo pool 1,661.
Vault 2010-03-11..2016-09-08 (calendar count only, no vault price read): about 1,574 trade days, 78 windows.
Signal parity with the paper's Table C.1 (signal only, no next-day return): our annualized sd 0.078 (paper 0.08), lag-1 autocorrelation
0.74 (paper 0.61, on 1997-2023), mean +0.30% (paper's +0.19%: stocks out-ran bonds harder in 2016-25).

## 4. Stages (per test; each opened once; look logged before any return is read), as row 274
| Stage | Dates | T days / M windows | Role |
|---|---|---|---|
| Modern | 2016-09-09 .. 2025-05-16 | 2,175 / 104 | opened at the freeze; FLOOR per test |
| Vault | 2010-03-11 .. 2016-09-08 | ~1,574 / ~78 | the user's go per use; only tests that passed their floor |
| Sealed | 2025-05-17 .. 2026-06-14 | - | not used here (the "does it work now" check, section 7) |
FLOOR per test: STOP, NOT SHOWN, vault closed for that test, unless modern mean x > 0 AND bootstrap p <= 0.20.

## 5. PASS rule per test (pooled modern + vault)
1. stationary bootstrap p(mean x > 0), Holm-adjusted over the 2 tests (a test stopped at its floor counts p = 1) <= 0.05. T: daily x,
   Politis-White block (the position is persistent); M: mean block 1 (windows a month apart);
2. placebo p <= 0.05 (pooled sums, 10,000 draws): T = the same position series rotated in time by a random offset of at least a tenth of
   the stage (`validate.circular_shift_placebo`: keeps the long / short mix and the persistence, breaks the timing); M = the same 3-session
   long anchored on a random session whose held days touch no month's last 3, within +-63 NYSE sessions;
3. its modern floor passed.
**Power (self-test, the full rule with Holm m = 2, 200 runs each): T 0.74 at the paper's size (a per-day x of 0.046 = the paper's t of
about 3.6-4 spread over its 25 years), 0.36 at two thirds of it, 0.10 at a third. M 0.97 at a window x of 0.30 (about the paper's +0.17%
on a 3-day sd near 0.6%), 0.76 at 0.20, 0.20 at 0.10. False pass at zero 0.01 (T) and 0.02 (M).**
Odds of each outcome, stated before the look: T clears its floor about 40%, passes everything about 25%; M clears its floor about 50%,
passes everything about 33%. A null on T at 74% power says the published size is probably not in 2016-25 ES; it does not rule out a
third of it.

## 6. Reported, never gating
- T: NQ (same signal, NQ traded); the paper's own regression on our rows (next-day return on the raw signal with an intercept, White
  standard errors: index minus ZN, index, ZN; inside the paper's sample to 2023-03-17 and after it); the raw sign(-signal) rule; the trade
  split by the centred signal's size (top third of its own trailing year vs the rest); long days vs short days; flips, $ per day and per
  year on 1 MES, by year; Newey-West t as a second method; placebo mean.
- M: the last-2 and last-5 session versions; by era (inside the paper's sample to 2018; 2019 to 2021-01-13; from 2021-01-14, after the
  pricing time moved to 16:00); by year; the raw day map (ZN return / sigma20 for each session from 5 before to 3 after the month's last
  session, against all other sessions: where the buying shows and whether it reverses); placebo pool mean.

## 7. Next-step tree
- T PASS: most of 2010-2023 is inside the paper's sample, so a pass is a REPLICATION with our costs. Then: (1) the prop form on hourly
  bars (enter at the 18:00 ET reopen, out by 16:00: Lucid allows no hold across the 17:00 break), (2) the sealed year 2025-05-17..2026-06-14
  (spendSealedLook, the user's explicit go), (3) a forward paper log of the frozen rule (one line a day), (4) Sim1 only on the user's go.
- T floor passed, pooled NOT SHOWN: LEAN; forward paper log only.
- T floor STOP: PARKED with the power stated. If the paper's regression on our rows is also flat, both of the paper's signals are absent
  in 2016-25 futures and the family is done here (retire needs two pre-registered nulls at the co-025 size: row 274 is one).
- M PASS: personal bucket only; check the 16:00 exit on hourly bars for 2021+; forward paper log (one line a month). No order path exists
  for ZN on Sim1; that would be the user's call. M floor STOP: PARKED with the era table (a flow that died after publication is the likely
  reading if 2016-18 is positive and 2019-25 is not).

## 8. Claude's own critique (no outside reviewer on this one)
1. In-sample overlap. T: the paper's sample ends 2023-03-17, so only about 2 of the modern years are after it; reported separately. M: the
   paper's sample ends 2018, so 2019-25 (about 76 windows) is after it; reported separately.
2. T trades one leg. The paper's return is S&P minus the 10-year note; the bond leg carries part of the effect (+0.084 of the -0.41).
3. T's echo day. Under eq. B.1 as printed, a band that breaches keeps its large signal on the rebalancing day too. Implemented as printed;
   the annualized sd matching the paper's (0.078 vs 0.08) supports that reading.
4. T's residual short bias (60% of days) is the signal's own skew; the rotation placebo keeps it, so drift cannot pass condition 2, and a
   short-biased trade in a rising market is handicapped on condition 1 (conservative).
5. M's exit is our 15:00 mark. From 2021-01-14 the index prices at 16:00, so the last hour of forced buying on the last day is missed
   in the latest era (the era table shows whether that era is weaker); the hourly check is in the next-step tree, not in this test.
6. M is long-only in a period that includes the 2021-23 bond sell-off; the matched placebo (same months, non-month-end days) answers
   "better than an ordinary 3 days", the floor answers "made money".
7. Multiplicity: two primaries, Holm m = 2; the family joins the nq_es_10y_2016_2025 domain group (deflated Sharpe reported at the
   pooled stage).
8. Stamps: ES mark 16:00 ET, ZN mark 15:00 ET (house convention, `contract_specs.json`); the signal on day t uses both through day t;
   self-test has a causal check (changing later returns leaves earlier signals unchanged).

## 9. Change log
- Before the freeze, on the outcome-blind counts only: the first draft traded sign(-signal_t) as row 274 did. The counts showed that rule
  short on 79% of 2016-25 days (the signal's mean is +0.30% because stocks out-ran bonds), which makes it mostly a bet against the
  market's drift. The paper's regression carries an intercept and its strategy weights by signal size, so a small positive signal is a
  small short there; a whole-contract rule needs a centre. Changed to the signal minus its own trailing-year mean (the kit's
  `causal_demean` defaults, nothing fitted): short on 60% of days, 370 flips. The raw sign rule is reported. No return of any day or
  window had been read.
- 16:07 ET self-test 15/15 and counts; frozen. The vault needs the user's separate go.

## 10. Result (post-freeze; nothing above was changed)
Modern stage, look 1372, 2026-12-13 16:09 ET (`scratch/quant/pubflows/modern.json`). Headline numbers re-derived by Claude with a second
script on a different code path (returns instead of points, its own signal loop and calendar): T gross x +0.006 (script net -0.001, the
gap is costs), same 370 flips and 60% short share, identical regression slopes; M gross x +0.258 on 103 windows (script net +0.139 on
104; costs take about 0.11 at the one-tenth-ZN spec).

- **T (Threshold rebalancing, ES 1 MES): FLOOR STOP. NOT SHOWN as a trade. Vault closed for T.** 2,175 days: mean x -0.0007 a day
  (bootstrap p 0.50; 90% CI -0.040..+0.038; Newey-West t -0.03), rotation placebo p 0.27. Simply holding ES long every day earned +0.057
  a day in the same units. Long days +0.069, short days -0.047: that is the market's drift, not timing. $ on 1 MES: +$7,942 over 8.4
  years, nearly all of it 2022 (+$6,757); 5 of 10 calendar years (two of them part years) positive. NQ: mean x +0.009 (p 0.37), placebo p 0.15. The raw
  sign(-signal) rule: -0.013 (p 0.69).
  - The paper's own regression on our rows (next-day return on the raw signal, White standard errors): ES minus ZN -0.24 (t -1.85);
    inside the paper's sample (to 2023-03-17) -0.29 (t -1.87) against the published -0.41; in the two years after it -0.06 (t -0.35).
    ES alone -0.21 (t -1.75), after the sample +0.005 (t 0.03). NQ minus ZN -0.34 (t -2.63), after the sample -0.11 (t -0.56).
    With ordinary (not White) standard errors the t is about -4.4: the fit leans on a few extreme days.
  - Reading: a weaker copy of the published effect is in 2016-2023 (about 70% of its size, borderline), it does not show in 2023-03 ..
    2025-05 (555 days: the published size is about 2 standard errors away from what those days give), and a one-contract daily rule
    cannot harvest it at all, because it lives in a handful of very large deviations (crash and rebound days) while the rule sits in
    the market every day against a rising index. Top third of the centred signal by size: +0.030 (t 0.65; NQ +0.052, t 1.18): not
    enough to build on, and a size filter picked after the fact would need its own prereg.
  - Autopsy: (1) the forced flow is real in the paper's years but small next to daily noise; (2) it is concentrated in rare large
    breaches; (3) whole-contract trading every day pays costs and drift for nothing on the other ~95% of days; (4) no sign of it after
    the paper's sample. With row 274 (the paper's Calendar signal: absent), both of the paper's signals fail as tradeable rules here.
    PARKED. Next step if ever reopened: an event version (trade only on the day after a large band breach), pre-registered, on the
    2010-16 vault with the user's go; probably a handful to a dozen events a year (not counted yet).
- **M (month-end Treasury long, ZN): FLOOR PASSED (mean x > 0, p <= 0.20). The vault stage needs the user's go.** 104 windows: mean x
  +0.139 (t 1.30, bootstrap p 0.094; 90% CI -0.04..+0.31), 57% of windows up, +$11.50 a window per one tenth of a ZN (about +$115 a month
  per full ZN contract after the test's costs; $1,196 per tenth over 8.6 years). **Placebo p 0.0014**: ordinary 3-session windows in the
  same months averaged -0.19 (bonds fell on ordinary days), so month-end beat an ordinary 3 days by about a third of a 3-day sd.
  - Raw move (second script, gross): ZN +0.152% over the month's last 3 sessions against -0.057% for an ordinary 3 sessions. The paper's
    1990-2018 figure was +0.17%: the published size is still there in 2016-2025.
  - By era, month-end minus ordinary (gross x, second script): 2016-18 +0.43 (27 windows), 2019 to 2021-01-13 +0.47 (24), from 2021-01-14
    +0.29 (52). The lift is present in all three, including the 6+ years after the paper's sample. As an outright long, net: +0.155 /
    +0.382 / +0.019: flat since 2021 because bonds were falling, so the flow only offset the slide.
  - Day map (ZN return / sigma20; all other sessions average -0.07): the buying shows two sessions before the last (+0.28, t 2.7) and on
    the last session (+0.19, t 2.1); the session between is flat (-0.04); no clear reversal on the next three sessions (-0.01, +0.11,
    -0.11). Last-5 version +0.132 (p 0.09), last-2 version -0.039 (costs outweigh one good day).
  - By year (mean x): 2017 -0.13, 2018 +0.51, 2019 +0.29, 2020 +0.47, 2021 -0.43, 2022 +0.27, 2023 -0.08, 2024 +0.16; 6 of 10 calendar
    years (incl. two part years) positive.
  - Status: **LEAN, not confirmed.** The flow is real against ordinary days (condition 2 already met on the modern years); as a
    stand-alone long it made a little money (p 0.09) and the pooled rule needs Holm p <= 0.025 with T counted as failed. The 2010-16 vault
    (about 78 windows, inside the paper's own sample) decides the formal verdict: decision `published_flows_m_vault_go_20261213`.
  - Limits: ZN is not on Lucid (this cannot help the prop evaluation); there is no micro ZN, and one full ZN contract moves about $735
    over 3 days at one sd, large for a $4k account. Costs at the tested spec take almost half of the gross.

## 11. Forward paper log of test M (register row 507; frozen 2026-12-13 19:11 ET)
- **Rule as implemented** (`scripts/edge_plan/month_end_zn_forward.py`, self-test 18/18): section 2's M trade through row 492's own functions (`flow_threshold.m_windows`, `flow_calendar.score`, `f2_pre_fomc.sigma20`): long ZN from the 15:00 ET mark of the 4th-to-last NYSE session of the month to the mark of the last session, one window a month from the one ending 2026-12-31 (entry 2026-12-28). Prices only through the daily panel (`P.load('ZN','daily')`). Dollars per tenth of a ZN, the study's spec (no roll surcharge).
- **Blind counts:** `public/forward_shadow_counts.json` key `monthEndZnPaper` (counts only). No order, no setup row (there is no ZN order path on Sim1; ZN is not on Lucid).
- **Read rule:** ONE read at 24 windows or on 2028-12-31, whichever is first; a FORWARD look is logged first, a second read is refused. **NEGATIVE** = the mean under -15 dollars a window per tenth of a ZN after cost (about one standard error).
- **What each outcome leads to:** NEGATIVE -> autopsy in the register, the lead marked down, the log keeps running. Otherwise CONTINUE: it keeps logging. No order from this alone; the vault stage (decision `published_flows_m_vault_go_20261213`) is separate.
- **Known limits:** WAITING on fresh bars: Sierra stopped writing ZN on 2026-12-03 (stitched store and panel end 2026-12-03), and ZN reaches the panel only if Sierra writes its file or the by-hand loader runs; a window whose entry or exit mark or any held row is missing is left waiting. The mark is 15:00 ET although the index has priced at 16:00 since 2021-01-14 (section 8, point 5). 24 windows can only catch a breakdown.
