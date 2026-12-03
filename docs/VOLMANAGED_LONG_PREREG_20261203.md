# Volatility-managed long ES: hold less when recent volatility is high (size DOWN only). Prereg FROZEN (2026-12-03 18:42 ET)

Family `volmanaged_long_20261203`, register row 273: the "sizing" idea of the quant toolkit design (docs/QUANT_TOOLKIT_DESIGN_20261203.md
section 4; section 12.5: no leverage-up). Bucket PERSONAL (held overnight), MES; NQ reported. Claude's idea #2 of the 12-03 shortlist; the
user: "Go". Runner `scripts/quant/volman_long.py` (imports the frozen F2 sigma20 / sha / STAGES, the kit's validate.py and evaluate.py,
hr-022), selftest 7/7 (`scratch/quant/volman/selftest.log`). Gemini paused: the critique is Claude's own (section 8).

## 1. Why
- Moreira & Muir (2017, Journal of Finance, "Volatility-Managed Portfolios"): scaling the US stock market's exposure by 1 / last month's
  realized variance raised its Sharpe ratio (about 0.42 -> 0.52 over 1926-2015) because expected returns do not rise with recent volatility
  the way risk does. Later work (Cederburg et al. 2020; Liu, Tang & Zhou 2019) finds the gain is weaker out of sample and mostly comes
  from leaving the market in high-volatility spells.
- It uses the one skill this project has confirmed: volatility is forecastable (rows 163, 267). It needs no direction call.
- Not tested here before (the design doc lists it as a planned sizing idea only).

## 2. The rule (from the paper; nothing tuned)
- s_t = sd of the last 20 same-contract daily returns (16:00 ET marks) ending at session t: f2_pre_fomc.sigma20 (asserted equal on the
  real data). Known at t's 16:00 mark (cv-118).
- m_t = median of s over the last 252 sessions ending at t (at least 120 values): a rolling reference, no fixed threshold (hr-003).
- Exposure held from t's mark to t+1's mark: e_t = min(1, (m_t / s_t)^2). Full size (1 unit) whenever volatility is at or below its
  past-year median; cut in proportion to 1 / variance above it. Never above 1 (no leverage, design doc 12.5).
- Benchmark: buy-and-hold, e = 1 on the same days.
- Costs, both arms (evaluate.pnl_from_positions model, PERSONAL MES): fee / 2 + 1 tick per side on every exposure change, a round trip on
  every roll held through, in return units (selftest: whole-contract exposure reproduces the evaluator's dollars to 1e-11).

## 3. Data and counts (outcome-blind: row and price-availability masks only; `scratch/quant/volman/counts.json`)
Panel `scripts/quant/panel.py` daily ES / NQ (sealed year 2025-05-17..2026-06-14 never loads). Modern 2016-09-09..2025-05-16: 2,238
sessions, first exposure 2017-03-17 after warm-up, ~2,104 scored days, 35 rolls. Vault 2010-03-11..2016-09-08: 1,678 sessions, first
exposure 2010-09-16, ~1,543 scored days. VIX previous close on every session; VIX1D only on 775 modern sessions (from 2022-05).

## 4. Stages (each opened once; look logged before any return is read), as F2 / F2b
| Stage | Dates | Days | Role |
|---|---|---|---|
| Modern | 2016-09-09 .. 2025-05-16 | ~2,104 | opened at the freeze; FLOOR below |
| Vault | 2010-03-11 .. 2016-09-08 | ~1,543 | the user's go per use; only if the floor passes |
| Sealed | 2025-05-17 .. 2026-06-14 | - | not used |
FLOOR: STOP, NOT SHOWN, vault closed, unless modern dSR > 0 AND its bootstrap p <= 0.20.

## 5. PASS rule (ONE test, ES, modern + vault pooled, ~3,650 days)
dSR = annualized Sharpe(managed) - Sharpe(buy-and-hold), same days, net of costs.
1. centred stationary bootstrap of paired days (mean block 20 sessions, 10,000 draws): one-sided p(dSR > 0) <= 0.05;
2. placebo p <= 0.05: the same exposure series rotated in time (validate.circular_shift_placebo, 2,000 draws, pooled moments) never beats
   the real managed Sharpe in more than 5% of draws (the timing, not just holding less, does the work);
3. the modern floor passed.
**Power (selftest, GARCH synthetic market, the full rule): 0.12 if the paper's world holds (mean return flat in volatility; population
dSR about +0.10 a year), 0.05 at half that; false pass 0.03 at the null boundary (600 runs; single-stage test 0.03).** About +0.1 Sharpe
needs far more than 15 years to prove. A null here says almost nothing; a pass would be real evidence. Stated before any look.

## 6. Reported, never gating
NQ (same rule); bootstrap p at mean blocks 5 and 60; by era (2010-11, 2012-15, 2016-19, 2020-25); each arm's annual return, volatility,
max drawdown and return per unit of drawdown; mean exposure and share of days at full size; variants: 1 / sd (vol targeting), VIX previous
close and VIX1D previous close in place of s (VIX closes 16:15, after the 16:00 mark, so the close of the session BEFORE is used);
the $4k form: 1 MES when e >= 0.5 else flat vs 1 MES always (evaluate.personal_eval: dollars, max drawdown, the day a $1,000 loss limit is
first hit, return per drawdown); deflated Sharpe of the managed arm at n_trials 1 and at the nq_es_10y_2016_2025 domain look count.

## 7. Next-step tree
- PASS: a forward SHADOW log of the frozen exposure (one line a day: the exposure for tonight), scored with e-values; a PERSONAL $4k
  size / drawdown check; no live orders without the user's go.
- Floor STOP or pooled NOT SHOWN: PARKED, power stated (0.12): not evidence against the paper. The $4k drawdown table still informs
  how to hold MES if the user ever holds it (a risk choice, not an edge claim). The sealed year is not spent.

## 8. Claude's own critique (Gemini paused)
1. Power is the weak point (0.12): this is a small effect on a short history. Run anyway because it is cheap (the modern look is on a
   domain already looked at; the vault opens only on a floor pass) and a pass would matter.
2. Variance risk premium: high implied volatility predicts HIGHER later returns (Bollerslev, Tauchen & Zhou 2009), which works against
   cutting size in fear; realized volatility (the paper's input) is the primary, VIX variants reported only.
3. V-shaped crashes (2020): the rule cuts after volatility rises and misses fast rebounds; slow bears (2022) are where it helps. Era table
   reported so one episode cannot hide.
4. The placebo is a weak bar here (a randomly timed exposure usually loses Sharpe by adding noise); the dSR test against buy-and-hold is
   the real bar. Both must pass.
5. Daily fractional rebalancing is not tradable at $4k (1 MES is ~$30k notional); the 1-or-0 MES form is reported with real costs.
6. Multiplicity: ONE primary (ES, variance form); variants, NQ, eras reported only; the family joins the nq_es_10y_2016_2025 domain group.

## 9. Change log
- 18:42 ET: FROZEN on the user's "Go" after the 7/7 selftest and the outcome-blind counts. No return of any session read before the
  freeze (the selftest and power use synthetic data only). The vault needs the user's separate go.
