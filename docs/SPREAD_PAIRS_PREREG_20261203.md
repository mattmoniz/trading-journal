# Relative-value spreads: distance-method pairs NQ/ES and NQ/RTY, held for days. Prereg FROZEN (2026-12-03 14:03 ET)

Family `spread_pairs_20261203`: quant toolkit plan section 14, J213 addition 7 ("Cointegration / Kalman spreads (ES / NQ, NQ / RTY,
ES / ZN), multi-day, drift-neutral: PERSONAL"). Bucket: PERSONAL (multi-day holds). The user chose it 2026-12-03 after
F3 ("Yea lets try the spreads"). Gemini is paused, so the critique is Claude's own (section 8). Runner `scripts/quant/spread_pairs.py`,
selftest 8/8 (`scratch/quant/spreads/selftest.log`).

## 1. Why
- Pairs trading (Gatev, Goetzmann & Rouwenhorst 2006, RFS): when two closely related prices drift apart by more than two historical
  standard deviations, betting on them coming back together earned excess returns on US stocks 1962-2002. Mechanism: temporary
  relative mispricing / liquidity provision, which arbitrage closes. Later work (e.g. Do & Faff 2010) finds it weaker after ~2002.
- Different from everything tested today: long one market and short a related one, so the common market move mostly cancels.
  F1 (trend), busy-down, F2 (pre-FOMC) and F3 (VX carry) were all one-market direction or carry bets.
- The honest prior is a likely null: equity index futures are among the most arbitraged prices there are.

## 2. Speed check that changed the form (outcome-blind, 12-03)
The plan names the COINTEGRATION form first. Its gate (Engle-Granger p < 0.05 on the 252-session formation window, statsmodels `coint`)
passes in modern NQ/ES 13 of 95 windows, NQ/RTY 2 of 86, ES/ZN 2 of 95; vault NQ/ES 1 of 68, ES/ZN 9 of 68. About 5% would pass by chance
alone, so apart from NQ/ES these spreads show no more mean reversion within a year than random walks. It would trade ~35 times in 14
years: undecidable. These counts read price LEVELS only, no return after any decision. The test therefore uses the distance method
(the original pairs rule, which has no cointegration gate). Kalman-filter spreads were not chosen: their noise settings are tuned per
market (published defaults are for ETF prices in dollars), which would make this a tuned test. EG pass counts stay reported only.

## 3. The rule (fixed; nothing tuned)
- Pairs: A/B = NQ/ES, NQ/RTY. The plan's third pair, ES/ZN, was DROPPED before the freeze (user's choice 12-03 after the DeepSeek review): at
  $1 / $1 ES moves ~3x ZN, so it is mostly an ES bet, and the distance method's own selection (closest normalized prices) would never pair
  them; stock-bond is the plan's separate family (J213 addition 4). Prices: the panel's same-contract chained index `px_ratio`
  (`scripts/quant/panel.py`; rolls never jump it), 16:00 ET marks; days are the inner join of both legs' sessions.
- From the paper (confirmed via secondary sources, 12-03; the NBER copy is a scanned PDF this machine cannot read): 12-month formation,
  6-month trading; open when the normalized price difference exceeds 2 standard deviations of that difference over the formation period;
  close when the prices next cross; $1 long / $1 short.
- Implementation choices (stated, not confirmed from the paper text): 252 / 126 sessions; a new portfolio every 21 sessions (6
  overlapping portfolios, 1/6 each, as in the common replications); formation prices normalized to 1 at its first day; trading prices
  RE-BASED to 1 at the last formation mark (the spread starts at 0); a pair may reopen after a close; forced flat at the trading period's
  end; weights held constant daily (not buy-and-hold drift inside a trade).
- Timing: decided on day t's marks, executed at day t+1's marks, earning t+1 -> t+2. The paper used a one-day wait as a robustness check;
  here it is the rule (stricter).
- P&L per $1 of each leg: a x (r_A - r_B) - costs. Cost per side = (PERSONAL micro fee / 2 + 1 tick) / micro notional (MNQ, MES, M2K:
  `evaluate.instrument`), on every change of exposure, and 2 sides per leg rolled while held. Pooled daily return = sum of the two pairs.

## 4. Data and counts (outcome-blind, 12-03; `scratch/quant/spreads/counts.json`)
| Stage | Pair | Joined days | First decision | Entries | Median hold (sessions) | Days in a trade (of trading days) |
|---|---|---|---|---|---|---|
| Modern | NQ/ES | 2,238 | 2017-09-01 | 51 | 61 | 1,171 / 1,986 |
| Modern | NQ/RTY | 2,047 | 2018-05-31 | 46 | 54.5 | 955 / 1,795 |
| Vault | NQ/ES | 1,678 | 2011-03-02 | 38 | 42 | 766 / 1,426 |
RTY has no vault (CME RTY starts 2017-06-08), so the vault is NQ/ES only. Formation never reaches outside its stage (the modern stage does not borrow vault prices;
the sealed year 2025-05-17..2026-06-14 is never loaded, asserted). Next-day returns missing: 8-10 per pair (reported; gross counted as 0, the cost still charged).

## 5. Stages (each opened once; look logged before any return)
| Stage | Dates | Role |
|---|---|---|
| Modern | 2016-09-09 .. 2025-05-16 | opened at the freeze; FLOOR below |
| Vault | 2010-03-11 .. 2016-09-08 | user's go per use; only if the floor passes |
| Sealed | 2025-05-17 .. 2026-06-14 | not used |
FLOOR / futility: STOP, NOT SHOWN, vault closed, unless the modern mean pooled daily net > 0 AND its stationary bootstrap p <= 0.20.

## 6. PASS rule (ONE test, modern + vault pooled, pooled daily net return)
1. stationary bootstrap p(mean net > 0) <= 0.05 (`validate.stationary_boot_p`, Politis-White block length);
2. joint circular-shift placebo p <= 0.05: each pair's (A, B) exposure rotated TOGETHER within its stage (5,000 draws; keeps the long /
   short / flat shares and persistence), pooled gross sums: the spread signal must TIME the trade, not just ride a drifting spread;
3. the modern floor passed.
Power (selftest: synthetic pairs, fat-tailed t(3) common factor + leg noise, log spread AR(1) with coefficient phi; modern 2 pairs of
1,986 / 1,795 days + vault 1 pair of 1,426; full rule incl. floor, bootstrap and placebo): phi 0.985 (modern annual Sharpe ~1.1) passes
1.00; phi 0.995 (~0.4) 0.34; phi 1 (no reversion, with an NQ-like drift) 0.03 false pass. Placebo calibration on the drifting null:
p <= 0.05 in 4 of 60. Decidable at an annual Sharpe of ~1; an effect of ~0.4 is mostly missed.

## 7. Reported, never gating
- Per pair: net, placebo p, round-trip spells, share of days exposed, cost. EG pass counts (section 2).
- PERSONAL risk in dollars at full exposure, sized as 1 micro of the A leg and the same dollars of B ($1 / $1): max drawdown, worst day, worst 10 days, by year; correlation with ES.
- Deflated Sharpe at n_trials 1 and at the nq_es_10y_2016_2025 domain look count.

## 8. Claude's own critique (Gemini paused) and what changed
1. Form switch after counts: the cointegration gate's pass counts measure mean reversion in-sample, so they are mildly informative; but
   they point toward a NULL (weak reversion), so switching to the distance method cannot manufacture a pass. Stated in section 2.
2. Drifting spreads (NQ outperformed ES / RTY most years): a reversion rule fights the drift; the placebo keeps the exact shares, so a
   pass must come from timing, and the selftest's null includes a drift.
3. ES/ZN is not drift-neutral at $1 / $1 (ES moves ~3x ZN): it is mostly an ES bet against its own relative run. DeepSeek's day review
   (12-03) ranked this the top pre-freeze issue; the user chose to DROP the pair (section 3). NQ / ES / RTY have similar volatility
   (NQ ~1.2x), so $1 / $1 is close to risk-balanced for the two pairs kept.
4. Integer contracts: 1/6 exposure steps are not tradeable at $4k; this tests the signal. On a PASS, the next step is a whole-contract
   form and a sizing review before anything else.
5. Lookahead: formation strictly before trading (selftest), one-day execution lag (selftest), chained index has no roll jumps.
6. Long holds (median 1-2 months) make the daily series persistent: the stationary bootstrap and the shift placebo both keep that.
7. Multiplicity: ONE primary (pooled); pairs reported only; the family joins the nq_es_10y_2016_2025 domain group.

## 9. Next-step tree
- PASS: forward SHADOW log of the frozen rule (counts only to the user); whole-contract version + sizing review at $4k; no live orders
  without the user's go.
- NOT SHOWN (floor or pooled): PARKED with the detectable size; the sealed year is not spent (co-025). ES/ZN, the cointegration and the Kalman
  forms stay untested (the first is undecidable here; the second needs tuning).

## 10. Change log
- DRAFT 2026-12-03, written between 13:30 and 13:41 ET (per `date`); selftest fix before any freeze (rerun started 13:42): two test EXPECTATIONS were wrong, not the rule (the toy path read the
  summed exposure, which a 2nd overlapping portfolio entered; the cost toy forgot the one-day lag); fixed to read portfolio 0 alone and the
  lagged sides; 8/8.
- 13:53-14:02 ET: user-requested DeepSeek day review (`scratch/deepseek_response_20261203_135307.md`, Claude-audited). Accepted: unpriced
  days still pay their cost; dollar scale stated as 1 micro of A + the same dollars of B; ES/ZN DROPPED (user's choice). Not accepted:
  "the risk dollars scale both legs by ES" (at $1 / $1 one leg's notional sizes both, by construction). Selftest rerun on 2 pairs 8/8.
- 14:03 ET: FROZEN by Claude on the user's go ("Yea lets try the spreads"; ES/ZN dropped and the guard choices answered between 13:54 and 13:59 ET (per `date`) in the
  same exchange), after the 8/8 selftest on the two-pair design and the outcome-blind counts. No return of any window read before the freeze.
  The vault still needs the user's go.

## 11. Result (post-freeze; nothing above was changed)
- Modern (look 820, 14:03): pooled 1,985 days, net -1.56 bp / day, annual Sharpe -0.42, boot p 0.88; joint circular-shift placebo p 0.90
  (random timing with the same shares: median -0.07 gross; the rule: -0.30). FLOOR STOP: NOT SHOWN; the vault was NOT opened.
- Per pair: NQ/ES -0.62 bp / day (Sharpe -0.40, placebo p 0.93; 12 exposure spells, 67% won but the losers were bigger); NQ/RTY -1.04
  (Sharpe -0.38, placebo p 0.76; 10 spells, 60% won). Costs were small (57 and 68 bp in total over ~8 years).
- Where it loses: shorting NQ after it ran ahead of ES / RTY (NQ/ES -1,420 bp over 791 days; NQ/RTY -2,527 over 693): NQ kept running.
  Buying NQ when it lagged earned a little (+194 / +657). By year ($, 1 micro A + the same dollars of B): 2020 -5,018 and 2023 -3,698;
  2024 +5,047. Max drawdown -$10,124; correlation with ES daily 0.04.
- Post-look check (no new window, `scratch/quant/spreads/integrity.py`): each leg's return equals the panel's own next-day same-contract
  return on all 1,789-1,980 compared days (max difference 1e-16); B = -A on every day; 3 and 5 unpriced days.
- Reported only, NOT a finding: the losses sit on the side that bets against NQ's relative run, i.e. relative momentum would have done the
  opposite. That reading is post-hoc and would be a new frozen family.
- PARKED as the 1st null (co-025); the sealed year is not spent.

