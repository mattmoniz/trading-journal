# F3 VIX futures basis (carry): short / long 1 VXM by the daily roll. Prereg FROZEN (2026-12-03 13:27 ET)

Family `f3_vx_carry_20261203`: quant toolkit plan family F3 in its VX roll / carry form (docs/QUANT_TOOLKIT_DESIGN_20261203.md sections 5,
12.3, 13; J213 addition 4). Bucket: PERSONAL only (VX is not Lucid-approved). The user chose it 2026-12-03 ("Lets do f3") after F2.
Gemini is paused, so the critique is Claude's own (section 8). Runner `scripts/quant/f3_vx_carry.py`, selftest 7/7
(`scratch/quant/f3/selftest.log`).

## 1. Why
- Simon & Campasano (2014, J. Derivatives, "The VIX Futures Basis: Evidence and Trading Strategies"): the VIX futures basis does not
  predict spot VIX; it predicts the FUTURES price change. Shorting when the futures sit well above spot (contango) and buying when well
  below (backwardation) earned money 2006-2011. Mechanism: a volatility risk premium paid to sellers of volatility insurance.
- Not covered by earlier rows: 245 / 246 used the VX complex as a SIGNAL for NQ / ES; this trades VX itself on its own basis.
- The plan rule (J212 drift trap): it must beat the SAME long / short / flat mix at random times, so a pass is timing, not just
  "short volatility usually pays".

## 2. The rule (fixed from the paper; nothing tuned)
- Daily roll DR(t) = (F(t) - VIX(t)) / business days from t to F's final settlement. F = the front VX future's 16:00 ET settlement, or the
  second month's when the front has fewer than 10 business days left (the paper's rule). VIX(t) = the Cboe 16:15 close
  (`scripts/quant/data/vix_close_1990_20250516.csv`, exported from `iv_daily_history`; identical to Cboe's file downloaded 12-03 on all
  8,929 days). Settlement dates: `panel.vx_expiry()` on the XCBF calendar.
- Stance decided on day t: SHORT 1 VXM if DR > +0.10, LONG if DR < -0.10, else flat. Traded at day t+1's settlement and held to t+2
  (one-day execution lag: no lookahead from the 16:15 VIX close).
- P&L in VX points per contract (x $100 = 1 VXM). Cost: PERSONAL VXM $2 round trip + 1 tick ($5) each side = 0.06 point per side,
  charged on every change of position or contract.

## 3. Data
- VX daily panel (`scripts/quant/panel.py load('VX')`; front + second month settlements). The front series is the true front month only
  from 2012-04-19 (before that a stub VXK12), so the vault stage starts there. The sealed year is never loaded (asserted).
- Outcome-blind counts (12-03): modern 2,241 days (signal 2,183: short 649, long 144, flat 1,448; second month used 43%); vault 1,123 days
  (short 323, long 33, flat 767). About 2.5% of days lack a settlement (a held day with no next price is unpriced, reported).

## 4. Stages (each opened once; look logged before any return)
| Stage | Dates | Role |
|---|---|---|
| Modern | 2016-09-09 .. 2025-05-16 | opened at the freeze; FLOOR below |
| Vault | 2012-04-19 .. 2016-09-08 | user's go per use; only if the floor passes |
| Sealed | 2025-05-17 .. 2026-06-14 | not used |
FLOOR / futility: STOP, NOT SHOWN, vault closed, unless the modern mean net > 0 AND its stationary bootstrap p <= 0.20.

## 5. PASS rule (ONE test, modern + vault pooled, daily net P&L)
1. stationary bootstrap p(mean net > 0) <= 0.05 (`validate.stationary_boot_p`, Politis-White block length);
2. circular-shift placebo p <= 0.05: the held position rotated within each stage (5,000 draws; keeps the long / short / flat shares and
   persistence), pooled gross sums: the basis must TIME the trade;
3. the modern floor passed.
Power (selftest, fat-tailed t(3) noise, 2,170 + 1,100 days, full rule incl. floor): 0.96 at a timing effect worth annual Sharpe ~1.1,
0.68 at ~0.6, 0.33 at ~0.35; false pass 0.01.

## 6. Reported, never gating
- Always-short-VXM benchmark (the plain volatility premium) with its drawdown. Shares long / short / flat.
- PERSONAL risk at 1 VXM: max drawdown $, worst day, worst 10 days, against the user's $4k (max loss $1k, PROVISIONAL).
- By year; correlation with ES daily returns; deflated Sharpe at n_trials 1 and at the nq_es_10y_2016_2025 domain look count.

## 7. Next-step tree
- PASS: forward SHADOW log of the frozen rule (counts only to the user); a sizing review against the $4k budget BEFORE anything else
  (one VX spike can exceed $1k on 1 VXM); no live orders without the user's go.
- NOT SHOWN (floor or pooled): PARKED with the detectable size; the sealed year is not spent (co-025).

## 8. Claude's own critique (Gemini paused) and what changed
1. Short-vol crash risk (2018-02, 2020-03): the test is on mean P&L, so a pass could hide a ruinous tail -> drawdown, worst day and
   worst 10 days reported in dollars at 1 VXM, and the PASS next step is a sizing review first.
2. "Short VX usually pays" is not timing -> the circular-shift placebo keeps the exact shares; always-short reported beside it.
3. Lookahead: VIX closes 16:15, after the 16:00 settlement -> one-day execution lag (selftest: a same-day-perfect signal earns ~0).
4. Expiry handling -> the paper's 10-business-day switch to the second month; contract looked up by name, never a stitched jump; a
   contract switch while held costs 2 sides.
5. Published sample 2006-2011 does not overlap ours (2012-2025).
6. Heavy tails cut power -> stated: decidable at annual Sharpe ~1, not at ~0.35.
7. Multiplicity: ONE primary; the family joins the nq_es_10y_2016_2025 domain group.

## 9. Change log
- 13:27 ET: drafted and FROZEN by Claude on the user's go ("Lets do f3"), after the 7/7 selftest and outcome-blind counts. No VX return of any window
  read before the freeze. The vault still needs the user's go. (Selftest fix before the freeze: the lookahead check now compares GROSS
  P&L; the first version compared net, so the cost of a daily-flipping signal failed it.)

## 10. Result (post-freeze; nothing above was changed)
- Modern (look 819, 13:28): 2,197 priced days; net -0.018 pt / day (-$1.76 per VXM-day), annual Sharpe -0.32, boot p 0.85; circular-shift
  placebo p 0.89 (random timing with the same shares: median +23 pts gross; the rule: -12). FLOOR STOP: NOT SHOWN; the vault was NOT opened.
- Where it loses: short days (607) ~0 per day; LONG days in backwardation (143) -0.18 pt per day; max drawdown -$8,131 at 1 VXM,
  worst day -$960, worst 10 days -$1,880. By year: + in 2016-17, 2020, 2023, 2025; - in 2018-19, 2021-22, 2024.
- Post-look checks (no new window): the price change used equals the panel's own next-day change on all 1,206 front-contract days; 44
  held days had no next settlement (unpriced, spread 1-9 per year).
- Reported only, NOT a finding: always-short 1 VXM +$4.56 per day (Sharpe 0.61, p 0.026) with a -$5,866 drawdown, larger than the $4k
  budget. It is the plain volatility premium, not this rule; a test of it would be a new family, and at $4k it fails the budget anyway.
- PARKED as the 1st null (co-025); the sealed year is not spent.

