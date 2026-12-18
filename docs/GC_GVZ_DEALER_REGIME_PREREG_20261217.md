# Gold vol (GVZ) as the dealer-hedging regime: does the big-moment ride pay when gold's option vol moves WITH price? (row 682, FROZEN 2026-12-17 evening, before any outcome)

- **The user (12-17):** 'What about using gold vol?' and earlier 'maybe we can start spotting ... when dealers are hedging and mechanics that way'.
- **Mechanism (a hypothesis, stated as one):** when gold's implied vol (CBOE GVZ) rises as gold rises (and falls as it falls), option buyers are paying up for moves in the direction price is going, and the dealers who sold them those options hedge by trading WITH the move. Moves then carry. When vol and price move opposite ways, the hedging leans against moves. Row 679 rode every big moment and it averaged about zero; this asks whether it pays in the 'vol moves with price' regime.
- **Data:** `scratch/iv/iv_daily_GVZ.csv` (daily close, 2009-2026), `iv_daily_OVX.csv` for crude (described). Regime known before the pit opens: the correlation of daily GVZ changes with daily gold pit-close changes over the 20 sessions ending the PREVIOUS day (GVZ's close is after the gold pit close, so day d uses days up to d-1). 'WITH' regime = correlation > 0.
- **Trade:** row 679's big-moment ride, unchanged (`gc_cl_big_moment_ride.market`), entry with the burst, stop at the burst's start, out at the pit close, cost 0.36 pt MGC.
- **Window:** 2019-01-01 .. 2025-05-16 (row 679 read 2011-2018; its own confirm look is not spent because it read NOT SHOWN; these years are used here for this new question). Nothing later.
- **The ONE counted test:** gold, net R a trade in the WITH regime > 0, centred stationary bootstrap p <= 0.05, AND above the opposite regime's mean. PASS (explore) needs both halves (2019-2021 / 2022-2025-05) > 0. LEAN = mean > 0 and p <= 0.10. Otherwise NOT SHOWN.
- **Described:** the opposite regime; all days; GVZ level vs its 60-day median (high / low); crude with OVX the same way.
- **Power, stated before:** about 320 gold moments in the window, about half in each regime: ~160 trades, at 0.5 R a trade spread an effect of +0.08 R is found about 1 time in 2, +0.05 R about 1 in 4.
- **Prior:** Claude's odds of PASS / LEAN about 1 in 5.

## Result (look 1798, run once 2026-12-17 ~19:20 ET): NOT SHOWN

- Gold, WITH regime (GVZ moving with gold over the prior 20 days): +0.014 R a trade (242, p 0.36, halves +0.024 / +0.005, +$2.24 a MGC). OPPOSITE regime: +0.068 (104, p 0.15, halves +0.146 / -0.011): the guess about direction of the effect was not borne out either way. All gold moments in these years: +0.030 R (row 679 read -0.027 on 2011-2018). GVZ above its 60-day median +0.002, below +0.056.
- Crude (OVX, described): WITH +0.020 (65, halves +0.448 / -0.024: a handful of 2019-21 days), OPPOSITE -0.017 (284); all -0.010.
- **Reading:** the spot-vol regime from the daily vol index does not pick the days a big moment carries; nor does the vol level. If dealer hedging drives gold's intraday moves, a daily correlation of GVZ and price is too blunt to see it.
