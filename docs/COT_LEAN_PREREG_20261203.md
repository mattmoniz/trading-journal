# COT lean for PROP: leveraged-fund positioning extremes as a weekly lean, traded inside the regular session, ES 1 MES. Prereg FROZEN (2026-12-03 19:29 ET)

Family `cot_lean_20261203`, register row 275. The user asked "can we use the traders futures report somehow?", then "Ignore the 4k im not
trading personal anytime soon" and "Go on COT". Bucket **PROP** (Lucid: intraday, flat by 16:59; MES traded, MNQ reported). Runner
`scripts/quant/cot_lean.py` (reuses the stat model's `features_v3_fix.f_cot_v3`, F2's px_at / sigma20 / summ, F2b's NYSE calendar, panel.py,
evaluate.py, validate.py; hr-022). Selftest 8/8 (`scratch/quant/cotlean/selftest.log`). Gemini paused: the critique is Claude's own (section 8).

## 1. Why
- The CFTC Traders in Financial Futures report (weekly, Tuesday positions, released Friday 15:30 ET) splits S&P 500 futures holders into dealers,
  asset managers and leveraged funds (hedge funds, CTAs). The project already reads it: 15 inputs of the stat model (v1-v3, HTF), and in the
  row 235 ablation removing COT / VIX / FLOW hurt most. It has never been tested on its own.
- Literature on the SIGN disagrees. The classic "COT index" reading (positioning at a multi-year extreme -> fade it) is contrarian. Wang (2003,
  Journal of Futures Markets) found large speculators' sentiment is a CONTINUATION signal and hedgers' contrarian. Leveraged funds in equity
  index futures also hold the short leg of cash-futures basis trades, so part of their net short is financing, not a view. Out-of-sample studies
  find little (one: R-squared ~0.02 at 4 weeks). So the primary test is TWO-SIDED; a pass in either direction names the direction, and both
  stages must agree on it.

## 2. The rule (fixed before any look; nothing tuned)
- lev = (leveraged-fund long - short) / open interest, S&P 500 Consolidated report (CFTC code 13874+); lev_pct = share of the previous 155
  reports below the current one (a rolling 3-year rank; at least 52 reports): exactly the stat model's `cot_es_lev_pct` (f_cot_v3), with its
  availability rule (as_of + 7 days 18:00 ET, conservative vs the Friday release; the 2023 ION-delay dates; shutdown windows -> no value).
- Lean for a session = the value known at 09:30 ET: **+1 (long) when lev_pct <= 0.20** (funds among the most short of their last 3 years),
  **-1 (short) when >= 0.80**, else 0 (no trade). Labelled "contrarian"; a negative result means "follow the funds".
- On a lean session: 1 MES in the lean direction from 09:35 ET (price = close of the 09:34 bar; the 09:30-09:34 dead zone, cv-057) to the NYSE
  close (16:00; 13:00 on early closes), same contract at entry and exit. Flat every night (PROP).
- x = (lean x log return - round-trip cost) / sigma20 (the daily sd known at entry, F2.sigma20). Cost = Lucid MES fee $0.50 x 2 + 1 tick per
  side ($3.50 a session). Raw $ per session reported.

## 3. Data and counts (outcome-blind: lean and prices only; `scratch/quant/cotlean/counts.json`)
Stitched ES / NQ minutes (sealed year 2025-05-17..2026-06-14 never loads, asserted in F2.load_minutes). Modern 2016-09-09..2025-05-16: 2,184
sessions; lev_pct from 2017-01-04 (52-report warm-up from 2016-01). ES: 1,046 lean sessions (492 long, 554 short), all eligible, in 45 runs
(median 10 sessions). Lean is lumpy by year: short 2017-18 (174, 182 sessions), long 2019-20 (97, 106), both in 2021-22, long 2023 (110).
NQ (reported, its own NQ Consolidated rank): 896 (698 long, 198 short), 50 runs.
Vault 2010-2016: NO COT file before 2016 on disk. TFF starts 2006-06; the 2009-2016 history comes only from the CFTC public reporting API (the
source the user approved 12-01, positions only), fetched ONLY if the modern floor passes and the user says go.

## 4. Stages (each opened once; look logged before any return is read)
| Stage | Dates | Lean sessions | Role |
|---|---|---|---|
| Modern | 2016-09-09 .. 2025-05-16 | 1,046 | opened at the freeze; FLOOR |
| Vault | 2010-03-11 .. 2016-09-08 | ~700-800 (est.) | the user's go + the TFF 2009-2016 fetch; only if the floor passes |
| Sealed | 2025-05-17 .. 2026-06-14 | - | not used here (spendSealedLook, the user's explicit go, only after a pooled PASS) |
FLOOR: STOP, NOT SHOWN, vault closed, unless the modern two-sided bootstrap p <= 0.20 (either sign).

## 5. PASS rule (ONE primary: ES, modern + vault pooled)
1. two-sided stationary bootstrap p (mean x != 0; mean block 5 sessions = a lean week; 10,000 draws) <= 0.05;
2. two-sided placebo p <= 0.05: the lean series rotated in time over each stage's sessions (all offsets; long / short / flat shares and the
   lean's persistence kept, timing broken), pooled numerators / denominators, 10,000 draws. This is the drift control: a lean that is long
   mostly in rising years cannot pass it;
3. the same sign in modern, vault and pooled; 4. the modern floor passed.
**Power (selftest: the real modern lean series, the vault lean = it rotated, fat-tailed session moves with sd 0.8 sigma, the full rule):
0.99 at 0.10 sigma per lean session, 0.91 at 0.07, 0.62 at 0.05, 0.24 at 0.03. False pass at zero 0.027 (300 runs).** At ES ~3,500 and a
1.1% daily sd, 1 sigma is ~$190 on 1 MES: 0.05 sigma is ~$10 a session. The literature's size is likely at or below 0.03, so a null says
"no lean worth ~$10+ a session", not "COT is useless".
Calibration (selftest, 400 runs): placebo 0.04 at 0.05 with drift on; bootstrap 0.0475 at zero. Found while building: the kit's default
rotation (skipping offsets within a tenth of the series) rejected a true null 8.5-9.9% of the time for this persistent lean (1,000 runs); all
offsets 5.7%, exact enumeration 4.7%. This runner uses all offsets.

## 6. Reported, never gating
NQ (MNQ, its own rank); bootstrap p at blocks 1 and 20; by lean side; by era and by year; raw $ per session; the HOLD form (lean known at the
previous close, close-to-close; for PERSONAL, which the user is not trading) and its OVERNIGHT part (previous close -> 09:35) so an effect that
lives only overnight is visible (hr-002: Globex reported); placebo median; deflated Sharpe at n_trials 1 and at the nq_es_10y_2016_2025 count.

## 7. Next-step tree
- Floor STOP or pooled NOT SHOWN: PARKED with the power stated. COT stays a stat-model input (unchanged). If only the overnight / hold form
  shows anything, that is recorded as a PERSONAL lead.
- Floor passes: ask the user for the vault go; fetch TFF 2009-2016 (API, positions only), then the pooled verdict.
- PASS: (a) a forward SHADOW line each Friday (this week's lean, then the RTH result), counts on the phone, scored with e-values; (b) the
  second test: does the lean improve the system's own intraday setups (take with-lean, skip against), on setup records (hr-057), its own prereg;
  (c) the sealed year only on the user's explicit go. No live orders or gates without the user's go.

## 8. Claude's own critique (Gemini paused)
1. The stat model already read this history with COT inside it (v1-v3, HTF): a pass is weaker than it looks; deflated Sharpe at the domain
   look count is reported, and the vault (never read with COT) plus forward decide.
2. Lumpy lean: 45 runs, whole years on one side (short 2017-18 into a rising market). The rotation placebo keeps that structure, so drift
   cannot pass; but with ~45 independent spells the result is close to "45 opinions", and one era can dominate: the by-year table is reported.
3. Two-sided costs power (a one-sided 0.025) for honesty about the sign; the sign must repeat in the vault.
4. RTH only: much of the index's drift arrives overnight; the hold and overnight forms are reported so a real-but-overnight effect is seen.
5. Consolidated report: micro contracts joined it in 2019 (at 1/10 weight); the rank uses the ratio to open interest and a rolling 3 years,
   which absorbs a level shift within ~3 years; disclosed, not corrected.
6. The 0.20 / 0.80 extremes are the classic fifths, set before any look; no other cutoffs are run.

## 9. Change log
- 19:29 ET: FROZEN on the user's "Go on COT" after the 8/8 selftest (one fix before freeze: the rotation placebo uses all offsets, section 5) and
  the outcome-blind counts. No return of any session read before the freeze. The vault needs the user's separate go and the TFF 2009-2016 fetch.

## 10. Result (post-freeze; nothing above was changed)
- Modern (look 833, 19:30; `scratch/quant/cotlean/modern.json`): **FLOOR STOP: NOT SHOWN, vault not opened (no TFF 2009-2016 fetch), sealed year
  not spent.**
- ES, 1,046 lean sessions 2017-01..2025-05: mean x **+0.0002 sigma** (two-sided p 0.999; 90% CI -0.045..+0.047; p 0.996 / 0.995 at blocks
  1 / 20), +$1.48 per session after PROP costs (+$1,546 over 8 years), 49% of sessions up. Rotation placebo: real +0.0002 vs placebo median
  -0.031, two-sided p 0.11. Long-lean sessions +0.030 (n 492, +$4.34), short-lean -0.026 (n 554, -$1.06). By year: 2017 -0.11, 2018 +0.05,
  2019 +0.08, 2020 -0.04, 2021 -0.07, 2022 -0.00, 2023 +0.13, 2024 -0.04, 2025 -0.01: no stable sign. Eras 2016-19 -0.004, 2020-25 +0.004.
- NQ (reported, MNQ, its own rank): -0.024 (p 0.37), -$14.84 per session.
- Hold form (reported; lean known at the previous close): ES close-to-close -0.030, overnight part -0.036; NQ close-to-close +0.029, overnight
  +0.055 (one-sided p 0.003 unadjusted). Checked after the look (same data, same look): the NQ lean is 78% long and NQ's overnight drift is
  positive (+0.044 on all sessions); the rotation placebo median is +0.024, two-sided p 0.16. ES overnight -0.036 vs placebo +0.002, p 0.23.
  Opposite signs in the two markets, both inside their placebos: drift, not a lead.
- Audit (Claude): the signal equals an independent loop re-derivation from the raw parquet (selftest, max difference 0); entry / exit prices
  on 2018-03-14, 2022-09-13, 2023-06-02 equal the raw 09:34 / 15:59 bar closes and the $ by hand; mean x re-read from the saved sessions.
- Plain terms: when hedge funds were at a 3-year positioning extreme in S&P futures, the next regular sessions moved no differently from any
  others, in either direction; the test could have seen a lean worth ~$13 a session 9 times in 10. COT stays where it is, one input among many in
  the stat model. PARKED.
- Found while building (flag `kit_rotation_placebo_default_20261203`): the kit's rotation placebo default is anticonservative for persistent
  signals; earlier users of it (rows 262-266, 273) were all NOT SHOWN, so no verdict changes.
