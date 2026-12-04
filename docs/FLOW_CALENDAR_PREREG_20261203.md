# Flow calendar: month-end rebalancing (R) and option-expiration week (X), ES 1 MES. Prereg FROZEN (2026-12-03 19:03 ET)

Family `flow_calendar_20261203`, register row 274: two tests of FORCED flows (money that must move by rule, not by opinion). Claude's ideas
1 and 2 after row 273; the user: "Yea lets try them". Bucket PERSONAL (held overnight), 1 MES; NQ reported. Runner
`scripts/quant/flow_calendar.py` (imports the frozen F2 sigma20 / summ / sha, F2b's NYSE calendar, panel.py, evaluate.py, validate.py;
hr-022), selftest 10/10 (`scratch/quant/flowcal/selftest.log`). Gemini paused: the critique is Claude's own (section 8).

## 1. Why
- **R.** Harvey, Mazzoleni & Melone (2025, NBER w33554, read in full by Claude for this prereg): pension, target-date and balanced funds
  rebalance a roughly 60/40 stock / bond mix back to target at month-end. When stocks beat bonds during the month they must sell stocks,
  in the last ~5 sessions (pension funds sell at least 4 business days before month-end to pay benefits). Their Calendar signal (Appendix B,
  eq. B.2) predicts next-day S&P-minus-10-year-note futures returns in the last week of the month (Table 1: coefficient -0.30, t about -3.8;
  one sd of the signal = 19 bp the next day), with a reversal over the following days (Figure 4); 1997-09 .. 2023-03. Their front-running
  strategy (Threshold + Calendar, Section 4) had a Sharpe ratio of 1.11. It may also explain row 272: turn-of-the-month was ~0 on average
  because this flow's direction flips with the month.
- **X.** Stivers & Sun (2010 working paper; 2013 Journal of Banking & Finance on S&P 100 stocks): returns are high in the monthly
  option-expiration week and weak the week after (S&P 500 1996-2008: the week after averaged -0.03% vs +0.18% for other weeks). Mechanism:
  option dealers' hedging. Index evidence is weak and reported as fading since about 2021. The weaker of the two by design.
- Neither tested here before (register checked 12-03: no rebalancing, pension, expiration-week rows).

## 2. The rules (copied from the papers; nothing tuned)
- **R.** A 60/40 portfolio drifts with daily ES and ZN futures returns (16:00 / 15:00 ET marks, both known by the 16:00 decision):
  w <- w(1+R_ES) / (w(1+R_ES) + (1-w)(1+R_ZN)); signal_t = w_t - 60% after day t's returns; reset to 60% after the close of the last
  NYSE session of each month (B.2). On each of the month's last 5 NYSE sessions t: hold sign(-signal_t) x 1 MES from t's close to the next
  NYSE close (stocks overweight -> short). On the first NYSE session of the new month: hold sign(signal at the 4th-to-last session)
  (Section 4's reversal day). Then flat. CME-only sessions inside a window keep the last decision. One window per month, 6 sessions.
  The paper trades S&P minus 10-year notes; there is no micro 10-year note (contract_specs.json), so the TRADED test is the ES leg; the
  paper's own spread form is reported (raw).
- **X.** Long 1 MES from the close of the last NYSE session before the expiration week's Monday to the close of expiration day (third
  Friday; the session before when that Friday is an NYSE holiday, e.g. Good Friday 2022-04-15 -> 04-14), then short 1 MES to the close of
  the last NYSE session of the following week. One window per month, 9-10 sessions. Long one week, short the next: the market's drift cancels.
- Both: window x = net $ (evaluate.pnl_from_positions, PERSONAL MES fee + 1 tick per side on every change, rolls charged) / (1 MES
  notional at entry x sigma20 at entry x sqrt(NYSE sessions held)). Raw $ per window reported.

## 3. Data and counts (outcome-blind: windows and sessions only; `scratch/quant/flowcal/counts.json`)
Panel daily ES / NQ / ZN (sealed year 2025-05-17..2026-06-14 never loads). Modern 2016-09-09..2025-05-16: R 103 windows (2016-10-25 ..
2025-05-02), X 104 windows (68 of 10 sessions, 36 of 9), X placebo pool 348. Vault 2010-03-11..2016-09-08: R 77, X 78, pool 259.

## 4. Stages (per test; each opened once; look logged before any return is read), as F2 / F2b
| Stage | Dates | Windows R / X | Role |
|---|---|---|---|
| Modern | 2016-09-09 .. 2025-05-16 | 103 / 104 | opened at the freeze; FLOOR per test |
| Vault | 2010-03-11 .. 2016-09-08 | 77 / 78 | the user's go per use; only tests that passed their floor |
| Sealed | 2025-05-17 .. 2026-06-14 | - | not used here (the true out-of-sample check for R, see section 7) |
FLOOR per test: STOP, NOT SHOWN, vault closed for that test, unless modern mean x > 0 AND bootstrap p <= 0.20.

## 5. PASS rule per test (pooled modern + vault)
1. stationary bootstrap p(mean x > 0) (mean block 1, windows a month apart), Holm-adjusted over the 2 tests (a test stopped at its floor
   counts p = 1) <= 0.05;
2. placebo p <= 0.05 (pooled sums, 10,000 draws): R = each month's 6 signs replaced by another month's signs (keeps the long / short mix,
   breaks the link to the signal); X = the same two-week trade anchored on a random NON-expiration Friday within +-63 NYSE sessions;
3. its modern floor passed.
**Power (selftest, the full rule with Holm m = 2): R 1.00 at the paper's size (a per-day edge of ~0.135 daily sd: window x ~0.33), 0.70 at
60% of it, 0.30 at a third. X 0.98 / 0.50 / 0.10 at window x 0.33 / 0.15 / 0.06 (the likely size from the papers is ~0.06: X is
underpowered). False pass at zero 0.015 (R) and 0.01 (X), 400 runs each.**

## 6. Reported, never gating
NQ (same windows, NQ traded); by era (2010-11, 2012-15, 2016-19, 2020-25); raw $ per window; R: last-week part vs reversal-day part, share
of months short, the paper's spread form (sign x (ES - ZN) return, raw); X: long-week part vs short-week part; placebo mean x; deflated
Sharpe at n_trials 1 and the nq_es_10y_2016_2025 domain look count.

## 7. Next-step tree
- R PASS: most of 2010-2023 is inside the paper's own sample, so a pass is a REPLICATION with our costs, not new evidence. The decider is
  out of sample: the sealed year (2025-05-17..2026-06-14, ~13 windows; spendSealedLook, the user's explicit go) plus a forward SHADOW log
  of the frozen rule (one line a month-end), scored with e-values. No live orders without the user's go.
- X PASS: forward SHADOW log the same way.
- Floor STOP or pooled NOT SHOWN: PARKED with the power stated; for R, a null at power ~1.0 at the paper's size would say the published
  size is not in ES alone after costs (it may live in the bond leg or have decayed).

## 8. Claude's own critique (Gemini paused)
1. In-sample overlap (R): the paper's sample ends 2023-03-17; 2010-2023 here is a replication. The post-paper data (2023-03..2025-05, ~26
   windows) is reported inside the era table (2020-25) and is too short alone; the sealed year and forward are the real test.
2. One leg (R): the paper's spread includes the bond leg (predicted up when stocks are overweight). The ES leg alone carries most of the
   variance, so it should carry most of the effect, but not all of it.
3. Short bias (R): stocks beat bonds in most months, so R is short more often than long; the sign-shuffle placebo keeps that mix, so
   drift cannot pass it.
4. X is underpowered at its likely size (0.10): a null says little; included because the user asked for both and it costs one more test
   in the Holm family.
5. The ZN mark is 15:00, ES 16:00: the signal uses both through day t, known by 16:00; no lookahead (selftest: causal check).
6. Multiplicity: two primaries, Holm m = 2; the family joins the nq_es_10y_2016_2025 domain group (deflated Sharpe reported).

## 9. Change log
- 19:03 ET: FROZEN on the user's "Yea lets try them" after the 10/10 selftest (two fixes before freeze: the selftest's own signal case put
  the +10% on the reset day; the placebo was vectorized, same law) and the outcome-blind counts. No return of any window read before the
  freeze. The vault needs the user's separate go.

## 10. Result (post-freeze; nothing above was changed)
- Modern (look 832, 19:04; `scratch/quant/flowcal/modern.json`): **BOTH TESTS STOP AT THEIR FLOOR: NOT SHOWN, vaults closed, sealed year
  not spent.**
- R (month-end rebalancing), ES 103 windows: mean x +0.013 (bootstrap p 0.45; 90% CI -0.17..+0.21), $9 per MES window, 44% of windows up;
  placebo p 0.24. Short in 66% of months. Last-week part +0.024, reversal-day part +0.024. 2016-19 -0.13, 2020-25 +0.10. The paper's own
  form (sign x (ES - ZN) return, raw): +0.04% per window, t 0.15. NQ -0.03.
- X (expiration week), ES 103 scored windows: mean x -0.10 (p 0.83), -$115 per window; long expiry-week part +0.02, short next-week part
  -0.10 (the week after expiry ROSE, the opposite of the paper). NQ -0.10.
- Audit (Claude, after the look, same data): the signal equals a closed-form re-derivation (max difference 7e-16). The paper's own
  regression (next-day ES-minus-ZN return on signal x last-week dummy, HC1) on our data: 2016-09..2023-03 (inside the paper's sample)
  coefficient -0.008, t -0.05 (paper 1997-2023: -0.30, t ~ -3.8); 2023-03..2025-05 (after it) +0.19, t 0.97 (wrong sign). The paper's
  effect is not in 2016-2025 ES / ZN futures; its full-sample result must come from earlier years. Univariate (no momentum / Threshold
  controls), so attenuation by the omitted momentum control is possible, but the traded rule is the paper's own univariate Calendar leg.
- Disclosed: X's first window (2016-09, entry on the panel's first day) and some placebo anchors near the stage start have no sigma20
  (NaN x); F2.summ drops the NaN window (103 of 104 scored) and the X placebo p (0.43) is biased toward passing by the NaN draws. Neither
  can change the verdict (both floors fail on the bootstrap).
- Not tested: the paper's Threshold signal (intra-month, any day, stronger in their Table 1: -0.41). A separate rule; it would need its own
  prereg.
- Plain terms: month-end pension rebalancing did not move ES in a way a trader could use in 2016-2025 (the test could see the published
  size almost surely), and the expiration-week pattern ran backwards. PARKED.
