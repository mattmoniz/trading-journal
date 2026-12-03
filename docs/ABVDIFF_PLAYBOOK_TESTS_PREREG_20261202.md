# The "ABVDIFF playbook" (normalisation, effort vs result, stocks vs futures delta, trend vs balance), tested: pre-registration (row 254)

Status: FROZEN 2026-12-02 (written before any of these outcomes was computed). RESULT: all 7 NOT SHOWN (look 798).
Family: `abvdiff_playbook_20261202`. Claim: `abvdiff_playbook_20261202`.
User (2026-12-02): pasted a generic ABVDIFF playbook (an AI answer) and said "Yea test it all statistically".

## 1. Honest framing
- The source gives confident rules with no evidence; each rule becomes ONE pre-defined test here. Its fixed thresholds (z +-1.5 to 2.0,
  ADD +-500 / +1,000 / +1,500) are replaced by rolling terciles (hr-003). The ES / NYSE version cannot be tested (only the NASDAQ-100
  series `ABVDIFF-NQ`, `NISS-NQ` are recorded; NISS-NQ is the NASDAQ-100 advance-decline, the playbook's "ADD").
- Data: the SAME 6 months already looked at 4 times tonight (looks 792 / 793 / 795 / 796), RTH 2026-06-15..2026-11-30 (outside the sealed
  year). This is EXPLORE: anything that passes goes to a FORWARD prereg (fresh days from 2026-12-03); nothing here is an edge by itself.
- Globex: does not apply overnight (no cash-stock trading 18:00-04:00 ET); recorded (hr-002).

## 2. Common definitions (all causal: last print / completed bar strictly before the decision t; bars stamped at START, cv-118)
- Decisions: v3 / T5A RTH event times (`events_NQ.parquet`, session RTH), as rows 252 T3 / 253.
- S = 15-minute change of ABVDIFF-NQ (same ET day). D = NQ's own 15-minute delta (ask - bid volume). R30 = NQ log return over the prior
  30 minutes / (ADR20 / price).
- TIME-OF-DAY z (idea 1): zS = (S - mean) / SD of S at decisions in the SAME 30-minute ET bucket over the prior 20 sessions (>= 15
  values, else missing); zD likewise.
- Rolling terciles: of zS, zD (and of the other inputs below) against the prior 20 sessions' decision-time values.
- Outcome Y60 = NQ log return from the decision close to the close 60 minutes later / (ADR20 / price); dropped if it would cross 16:00 ET.
- Each test needs >= 100 decisions in every group it uses, else it is reported "not testable" (counts as p = 1 in Holm).

## 3. Tests (m = 7, Holm at 0.10; 5-session block bootstrap, 3,000 resamples; one-sided unless stated)
- **T1 (idea 1, time-of-day-normalised continuation, TWO-sided):** OLS coefficient of zS on Y60 with zD and R30 in the regression.
- **T2 (idea 3, "hidden cash accumulation" / stocks lead, futures lag):** zS in its top tercile AND zD not top (or mirror: zS bottom, zD
  not bottom). Signed outcome sign(zS) x Y60 > 0 (futures catch up toward the stocks).
- **T3 (idea 3, "futures-led squeeze"):** zD top AND zS not top (or mirror). Signed outcome -sign(zD) x Y60 > 0 (futures pulled back).
- **T4 (idea 3, "alignment"):** zS and zD both top tercile (or both bottom). Signed outcome sign(zS) x Y60 > 0 (continuation).
- **T5 (idea 2, effort vs result):** NQ's last completed bar makes a new 30-minute low (its low <= the lowest low of the 30 bars before
  it) while zS >= its median (stock aggression not confirming), or the mirror at a new 30-minute high with zS <= median. Signed outcome
  = reversal: -(direction of the new extreme) x Y60 > 0.
- **T6 (idea 4, trend vs balance day sorter):** TREND = |NISS| top tercile AND the linear-fit R^2 of ABVDIFF over the prior 30 minutes top
  tercile ("steady slope"); BALANCE = |NISS| bottom tercile AND that R^2 bottom tercile. Continuation outcome C = sign(R30) x Y60. Test:
  mean C in TREND minus mean C in BALANCE > 0 (moves continue on trend days, fade on balance days).
- **T7 (practical tip, ABVDIFF vs its own intraday average):** A = sign of (ABVDIFF now - its running mean since 09:30 ET). Signed outcome
  A x Y60 > 0.
- Descriptive (0 tests): every test at 30 and 120 minutes; chronological halves; group Ns and means.

## 4. Decision
- A test that passes Holm with the same sign in both halves -> its own FORWARD prereg (fresh days, one read 2027-06-03), as an INPUT
  candidate (lean / context), never an order by itself; it would need the one free forward slot.
- Otherwise NOT SHOWN with its MDE; parked (co-025 needs two powered nulls to retire).

## 5. Ledger
One EXPLORE look (tests 7) before any outcome is computed. Script `scripts/stat_model/next_tests/abvdiff_playbook.py`.

## 6. Result (look 798; dry group counts checked first without outcomes)
All 7 NOT SHOWN at Holm 0.10 (Y60, ADR20 log units; MDE ~ 2.5 x bootstrap SE):
| Test | N | Effect (claimed sign > 0) | p | Holm p | MDE |
|---|---|---|---|---|---|
| T1 time-of-day-z ABVDIFF -> direction (two-sided) | 2,006 | -0.008 per z | 0.10 | 0.73 | 0.013 |
| T2 stocks lead, futures lag -> catch-up | 646 | -0.019 | 0.92 | 1.0 | 0.033 |
| T3 futures-led squeeze -> pullback | 628 | -0.016 | 0.89 | 1.0 | 0.033 |
| T4 alignment -> continuation | 694 | +0.001 | 0.45 | 1.0 | 0.035 |
| T5 effort vs result -> reversal | 262 | -0.030 | 0.93 | 1.0 | 0.047 |
| T6 trend minus balance continuation | 244 / 279 | -0.014 | 0.69 | 1.0 | 0.073 |
| T7 ABVDIFF vs its intraday mean | 2,389 | +0.011 | 0.15 | 0.91 | 0.026 |
Halves disagree on most; 30 / 120 minutes show nothing either. T1 is a POWERED null for ABVDIFF direction (MDE 0.013 <= 0.015 ADR20,
co-025); with row 253 (not powered) that is one powered null on the direction question. Descriptive only, NOT a finding: T2 and T3 both
lean the opposite way (when stock and futures flow disagree, NQ tended to follow its OWN futures flow, not the stocks) - untested, noted.
Conclusion: in these 6 months ABVDIFF carries size information (row 252 T3, forward) but none of the playbook's direction rules.
