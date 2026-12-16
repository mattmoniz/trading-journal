# The weekly reset of a bank volatility-target index: does NQ move with it 15:50-16:00 on the week's last session? (register row 494)

Frozen 2026-12-13 16:52 ET, before any signed outcome was read. Script `scripts/edge_plan/merqube_friday_reset.py` (sha256 a2a439af657dc24a, self-test 16 of 16).
Family / claim `weekly_vol_reset_20261213`. One look, history only (2016-10..2025-05-16); nothing later is opened.

## 1. Where this came from
The user, 2026-12-13: "I find that most edge tends to be hidden in nondescript. They don't try advertise the edge." Claude then searched unadvertised primary documents.
This is the best find of the rulebook search: an index rulebook that spells out who must trade NQ futures, on which day, in which ten minutes, and in which direction.

## 2. The mechanism (who is forced to trade, and when)
Source, read first-hand by Claude: "MerQube Vol Advantage Indices" methodology, MerQube, April 2022 (17 pages).
- **What:** the MerQube US Tech+ Vol Advantage Index (E-mini Nasdaq-100 futures; Bloomberg MQUSTVA; launched 2021-06-22). J.P. Morgan sells notes on it; the bank hedges by holding the futures.
- **When:** "A Scheduled Index Rebalance Day means the last Potential Index Rebalance Day of every week when both the Primary Option Market and the Futures Market are scheduled to be open." Normally Friday.
- **How much:** Leverage = 35% / max(one-week implied volatility, 35% / 5). The implied volatility is read "from and including 2:30pm EST to and excluding 3:00pm EST" on that day, from options expiring at the next reset.
- **At what price:** the futures' time-weighted average, "Regular Trading Session 3:50PM EST 4:00PM EST" on and after 2020-10-26 (4:05-4:15 PM before; that date is when CME moved its settlement to 16:00).
- **Between resets** the number of futures units is fixed: Index = Index_last x (1 + Leverage_last x (F / F_last - 1)), less 6% a year.
- So at each reset the hedger must change its futures units by the share G = (L_new / L_old) x (1 + L_old r - 0.06 days / 365) / (1 + r) - 1, r = the future's move since the last reset. G > 0 is a buy, G < 0 a sell, all inside 15:50-16:00.
- **Size (the weak point):** Structured Retail Products, 2022-02-16: about 196 million dollars of notes sold in the first seven months, exclusive to J.P. Morgan since mid-July 2021. No later figure found; SEC filings show notes still being issued in 2024-2026. Leverage runs 0.4x to 3.3x, and the typical reset is 7% of the position (quartiles 4% / 7% / 13%). Whether that is enough to move NQ in ten minutes is exactly what the test asks.
- A sister index on E-mini S&P 500 futures (established 2022-02-11) follows the same rule; described only.

## 3. Relation to what is already live
The live Sim1 trade VOL_CONTROL_CLOSE (row 400) trades the same ten minutes from a different signal: the jump in ES 20-day realized volatility over the 3 prior sessions, every day. This test is a NEW signal (the week's change in implied volatility, on the reset day only). It is not a filter or a tweak on that trade. Their overlap is measured in the same pass (section 6).

## 4. The signal, frozen
- **Bars:** NQ 1-minute, `V.frame('NQ','calib')` cut at 2025-05-16 (the stitched store row 400 uses); only NYSE sessions; day-to-day returns same contract, roll days from the daily panel.
- **Reset day:** each week's last NYSE session (406 Fridays, 12 Thursdays).
- **Implied volatility proxy:** VXN (Cboe, 30-day, daily closes in `scratch/iv/`). We do not have one-week QQQ option prices. The 14:45 reading is nowcast from what is known then: yesterday's VXN close x exp(beta x the future's log move from 16:15 yesterday to 14:45 today), beta = the slope of VXN's daily log change on the future's daily log return over the PRIOR 252 sessions. (Median beta -3.4; the nowcast's daily change correlates 0.71 with VXN's real change that day.)
- **Dose G:** the formula of section 2, with the old leverage from the last reset's nowcast and r measured to 15:49 today. Nothing from 15:49 on, and nothing from today's VXN close, enters (self-test).
- **Typical size:** the median |G| of the previous 52 resets (known before the day). Weight w = G / typical size, held to [-2, +2].
- **Live years:** resets from 2021-07-16 (the licence) to 2025-05-16: 197 resets.

## 5. The one counted test and the verdict rule
- **Primary:** the mean of w x (NQ move from the 15:50 bar's open to the 15:59 bar's close, as a share of ADR20) over the 197 live resets, one-sided (with the dose), stationary bootstrap.
- **Money read (not a second test):** one MNQ with the dose, 15:50 market entry, out at 16:00, on the resets of at least typical size (98 trades: 52 long, 46 short), 3 dollars a round trip.
- **SHOWN:** primary p <= 0.05, both halves of the live years positive, and the money read above zero after cost. **LEAN:** p <= 0.20, mean positive, money read above zero. Otherwise **NOT SHOWN**.

## 6. Described beside it (same pass, same code; none of these is a test)
- The same measure on resets BEFORE the product existed (2017-03..2021-06-18, 218 resets): if it is as strong there, the effect is not this product's.
- The same measure on the OTHER weekdays of the live years (each day scored as if it were a reset against 5 sessions earlier): if it is as strong there, it is the general vol-control effect of row 400, not the weekly reset.
- Reset minus other weekdays, and live minus before (bootstrap differences).
- By size of dose (thirds), by year, buys and sells apart, the stale-volatility version (no nowcast), the week's direction alone.
- 15:30-15:50 before and 16:00-16:14 after (does the push come early, does it give back).
- Against the live vol-control trade on the same days: its side flat / same / opposite, and its own result on reset days against other days.
- ES with VIX, live from 2022-02-11.

## 7. Power and the odds, said before the look
- The ten minutes are noisy: sd 0.12 of ADR20 (about 34 points at the era's median range of 285).
- **Primary:** finds a true effect of 0.018 of ADR20 per typical-size reset (5 points; 10 dollars a trade before cost then, about 31 dollars at today's range of 890) 4 times in 5. That is about the size of the live vol-control trade's effect (0.015).
- **Money read alone:** would need 0.030 (9 points) to be seen 4 times in 5; it is weak on 98 trades and is not the test.
- **Claude's odds:** SHOWN about 15 in 100, LEAN about 20, NOT SHOWN about 65. The rule is exact but the product's size is unknown, and one-directional flows of a few percent of ten minutes' volume often leave no trace.

## 8. Limits
- VXN is a 30-day proxy for a one-week reading; the dose's sign equals the stale version's on 96% of trade days, so the sign is robust, the size less so.
- The hedger need not trade exactly inside the window; others can trade ahead of it (the 15:30-15:50 read looks for that).
- 2025-05-17 onward is not read. The product is probably largest there.

## 9. What each outcome leads to
- **SHOWN:** offer the user the one look at 2025-05-17..2026-12-11 (about 80 resets) with its power stated; if it holds, a paper log and then a Friday seat proposal that shares the 15:50 entry with VOL_CONTROL_CLOSE (one position, sides netted).
- **LEAN:** the same held-back look offered, plainly marked as a lean; no seat.
- **NOT SHOWN:** parked (co-025: not a powered null, the test finds 0.018 not 0.015). The rulebook stays as documentary support for why the live trade's window is 15:50-16:00. No further cut of these years.

## 10. Change log before the freeze (no outcome had been read)
- The first draft counted only the sign rule on the 98 larger resets. The power stage (spread only) showed it needs 0.030 to be seen; the dose-weighted measure on all 197 resets finds 0.018. The primary was switched to the weighted measure and the sign rule kept as the money read. Reason: power, decided on spreads alone.

## 11. Result (post-freeze; nothing above was changed)
Look 1374, 2026-12-13 about 16:54 ET (`scratch/edge_plan/merqube_friday_reset/result.json`). Re-derived by Claude with independent code (look 1375: the other bar loader,
the daily panel for every day-to-day return, explicit loops): primary +0.0146 against +0.0139, doses correlated 0.995 (same sign on 97% of resets), the ten-minute points
identical, the rule +9.09 dollars on 100 trades against +9.20 on 98.

**LEAN by the frozen rule. Not a clear find.**
- **Primary** (dose-weighted, 197 live resets 2021-07-16..2025-05-16): +0.0139 of ADR20 (t 1.19, one-sided p 0.111, 90% -0.005 to +0.034). Halves +0.0155 / +0.0123. 61% of resets went the dose's way.
- **Money read** (one MNQ on the 98 larger resets): +6.1 points, +9.20 dollars a trade after cost at the range of the time (about +23 at today's range), 63% winners, total +902; without the best three, +2.17. About 25 trades a year.
- The size found (0.014 per typical reset) is the size of the live vol-control close trade's effect (0.015). The test could reliably see 0.018; this is under that.

**Described beside it (not tests):**
- **Not told apart from the general effect.** Other weekdays of the live years, same measure: +0.0064 (t 1.12); reset minus other weekdays +0.0075 (p 0.27). Resets before the product existed: +0.0068 (t 0.49); live minus before +0.0071 (p 0.35).
- **All of it is on the buy side.** Resets where the rule says the hedger buys: +0.029 (t 2.67, 99 resets). Resets where it sells: -0.001. Part of that is a plain drift: on the week's last session NQ rose in these ten minutes whatever the dose (+0.011, t 1.5; other weekdays +0.004). With that drift taken out, the dose's own slope is +0.008 per typical reset (t 1.1). Buys minus sells: +0.028 in the live years (t 1.9) against +0.009 before the product.
- **Not the week's direction alone:** the week's move as the signal gives +0.005 (t 0.4); the change in implied volatility carries it. The no-nowcast version (yesterday's volatility close) is stronger: +0.020 (t 1.8).
- **No early push and no clear give-back:** 15:30-15:50 with the dose +0.004 (t 0.4); 16:00-16:14 -0.003 (t -0.6).
- **By year:** 2021 (24 resets) -0.030, 2022 +0.032, 2023 +0.029, 2024 +0.000, 2025 (20) +0.017.
- **By size of dose (sign rule, thirds):** smallest +0.023 (t 2.5), middle +0.005, largest +0.015 (t 0.9). No rise with size; the large doses come in the noisiest weeks.
- **Against the live vol-control trade (after the fact, three cells; a lead, not a result):** on resets when that trade has no signal (118), the reset dose +0.034 (t 3.15); when it has a signal, same side (48) -0.015, opposite side (31) -0.019, both inside their noise. That trade's own result on reset days is +0.003 (79 trades, t 0.2) against +0.016 on the other days (313, t 2.3). A split into calm and stormy weeks by the volatility index itself shows no such gap (+0.012 / +0.017), so "calm weeks" does not explain it.
- **ES** (VIX proxy, live from 2022-02-11, 168 resets): +0.009 (t 0.6); before the product +0.001. Same direction, weaker.

**Against the odds said before:** LEAN was given about 20 in 100.

**What this is worth in money, plainly:** about 25 trades a year at roughly 23 dollars a trade at today's range is under 600 dollars a year on one MNQ. Even if real, it is a small add to the same ten minutes the live trade already uses, not a new source of income.

**Next step (section 9, LEAN):** the one held-back look (2025-05-17..2026-12-11, about 80 resets) is offered on the user's go, decision `weekly_vol_reset_held_back_go_20261213`. Its power, said before: at the size found here it would come out clear (p <= 0.05) about 1 time in 3; if the true effect is zero, about 1 in 20. Claude's recommendation: do not spend it now. No seat, no filter on the live trade. The rulebook stays as documentary support for why the live trade's window is 15:50-16:00, and the reset-day lead is watched in the live trade's forward log (its reset-day trades against its other days), no new look.

## 12. Forward paper log (register row 507; frozen 2026-12-13 19:11 ET)
- **Rule as implemented** (`scripts/edge_plan/weekly_vol_reset_forward.py`, self-test 18/18): the section 5 money read, through row 494's own functions (`merqube_friday_reset.build`, imported, not copied): NQ, each week's last NYSE session from 2026-12-14, one MNQ with the dose side, in at the open of the 15:50 bar, out at the close of the 15:59 bar, only when the dose is at least the trailing typical size; 3 dollars a round trip. A reset day is frozen at its first insert (a no-trade reset day too); nothing is rewritten.
- **Blind counts:** `public/forward_shadow_counts.json` key `weeklyVolResetPaper` (counts only, no points or dollars). No order, no setup row.
- **Read rule:** ONE read at 40 NQ paper trades or on 2029-03-31, whichever is first; a FORWARD look is logged first and a second read is refused. **NEGATIVE** = the mean under -50 dollars a trade after cost.
- **What each outcome leads to:** NEGATIVE -> autopsy in the register, the lead marked down, the log keeps running. Otherwise CONTINUE: it keeps logging. No order and no Sim1 seat from this alone.
- **Known limits:** the log is UNARMED until about 2027-06: the dose needs the trailing 252-session beta of VXN (minimum 120) and the median size of the previous 52 resets (minimum 26), and the sealed window 2025-05-17..2026-06-14 is not read, so warm-up starts 2026-06-15. Until then it freezes nothing and counts `unarmed_resets`. Arming earlier needs the user's word to use sealed-month prices as dose-only warm-up (outcome never computed there). The VXN file runs one session behind (CBOE publishes after 17:05); a reset waits until the real close of the previous session is in the file. About 25 trades a year once armed.
