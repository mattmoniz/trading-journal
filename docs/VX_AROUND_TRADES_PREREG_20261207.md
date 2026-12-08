# Row 385: VIX futures before, during and after winning and losing trades (described only)

Registered 2026-12-07 evening, before the saved books were read for this question. Family / claim `vx_around_trades_20261207`, ZERO counted tests (a description; anything it suggests needs its own registered test on other years). Script `scripts/edge_plan/vx_around_trades.py`.

## 1. The question (the user's, 2026-12-07)

"Have you also checked where this VIX gamma metric stands at each one of our winning trade set-ups versus our losing trade set-ups? What does it look like before, during and after a winning set-up? ... a losing set-up? Does it come ahead? Is it late to the party? Does it forecast anything at that very moment? Does it look different for a winning set-up versus a losing set-up? Are there certain times of day that it tends to be a little more on-point?"

## 2. Data

- Intraday VIX1D and spot VIX do not exist here (the Sierra spot VIX file is empty); dealer gamma is daily only. The intraday gauge is the **VIX future, front month** (tick files 2016-2025, rolled when the next contract out-trades it two cash sessions running).
- Trades: row 381's 56 saved books, NQ 2016-10-07..2025-05-16, with each trade's side from its own book. No rule is re-run; 2010-2016 and the held-back year are not read.

## 3. What is computed (fixed now)

- Windows: 30 and 5 minutes before entry; entry to exit (exit = entry + 120 minutes where a book has no exit); 30 minutes after exit.
- Each VX move is signed so POSITIVE = VX moved the way that AGREES with the trade (down for a long, up for a short). Raw, and as a RESIDUAL: the VX move minus beta x NQ's move over the same window (beta per calendar quarter from 1-minute changes), i.e. the part NQ did not already do.
- Readings at time t use the minute that started at floor(t) - 1 minute (bars stamped at their start, cv-118); a reading more than 5 minutes stale, or a window crossing a contract roll, is dropped.
- A. Winners (gross > 0) against losers, by family and window, raw and residual, with 90% ranges from resampling whole days.
- B. The average residual path from 30 minutes before entry to 60 minutes after, winners against losers (comes ahead, or late).
- C. "Forecast at that moment": trades split by their pre-entry residual (5 and 30 minutes) into thirds; result per trade (in the rule's own spread, and dollars on one MNQ at today's range after 3 dollars) top third against bottom third.
- D. C and A's pre-entry difference by the five New York time-of-day blocks.

## 4. Said first

- The raw during / after numbers WILL differ between winners and losers: VIX moves against NQ minute for minute, so they mirror the trade's own result. Only the residual and the before windows can carry information of their own.
- Already known: VX futures move the same minute as NQ or about a minute after (look 531); fixed 15 / 30-minute VX changes did not predict NQ (rows 158-169).
- Odds, my estimate: about 1 in 8 that the before window separates winners from losers in a usable way. Many cuts are shown; one that looks good by chance is expected. Nothing here changes Sim1; a promising cut would get its own registered test on 2010-2016 or the held-back year, with the user's go.

## 5. Before the look: the user's focus

The user, before anything was read: "I mean the brk btw". Added before the look: every cut is also shown for the break books (BRK, seven cells) and for the two cells Sim1's break and run trades (BRK:IB_BO and BRK:ON_BO, about 4,060 trades); the path (B) and the time-of-day cuts (D) are shown for all trades, all break books and the Sim1 two. Overnight breaks (GBX) are shown as their own group in A and C.

## 6. Result (run once 2026-12-07, look 1051; described only, 0 counted tests)

127,953 trades; VX readable for 117,502 (30 minutes before), 117,171 (during), 107,154 (30 minutes after). Units: VIX points, signed so + = VIX moved the way that agrees with the trade; residual = beyond NQ's own move (beta per quarter, median -0.0054 VIX points per NQ point).

- **Before entry, winners and losers look the same.** All trades, 30 minutes before, residual: winners -0.006, losers -0.006 (difference +0.000, 90% -0.003..+0.004); 5 minutes before +0.000. The break books and Sim1's two break cells: the same (differences inside +-0.013). The raw before-window difference (-0.011 all trades) is NQ's own run-up before entry, not VIX.
- **During, the raw numbers mirror the result** (all trades +0.20 winners against -0.18 losers), as said first. Beyond NQ's move, winning breaks show VIX LAGGING: Sim1's two cells -0.081 winners against -0.023 losers (difference -0.059, 90% -0.096..-0.022). The path: equal before entry (-0.016 / -0.019 at 30 minutes before, -0.011 / -0.010 at 5 before), then winners drift to -0.021 at +5 minutes, -0.035 at +15, -0.045 at +30 against losers near -0.004. VIX follows NQ on these moves but under-reacts; it is late, not ahead.
- **"Forecast at that moment" (thirds of the 5-minute pre-entry residual):** the break books paid LESS when VIX had already moved the trade's way beyond NQ: all break books +1.91 dollars a trade (top third) against +24.09 (bottom third), rule-spread gap -0.050 (90% -0.097..-0.005); Sim1's two cells +13.21 against +43.29 (-0.062, 90% -0.132..+0.009); with the move -0.030. Win rates equal (27-29%): the difference is in how far winners run. 30-minute version the same sign, weaker (-0.023).
- **By time of day:** of about 40 cuts in C and D, five have a 90% range excluding zero, about what chance gives (four expected). Sim1's two cells, cash morning, 5-minute: +10.55 against +47.25 (-0.076, 90% -0.147..-0.004). All trades: cash morning top third worse (-0.037 / -0.047), afternoon 30-minute top third better (+0.064, +15.43 against -8.27 dollars). Midday and afternoon break cuts rest on 36 to 450 trades.

Reading (mine): VIX futures carry no warning ahead of a winning or losing trade on average and lag NQ during winners. One lead, found among many cuts on the years the break trades were picked on: a break where VIX has ALREADY moved hard its way in the 5 minutes before entry runs less far. Not a trade. Cheapest honest check: one registered look on 2010-2016 break books (VX from 2011; the user's go; power about 1 in 2 if the effect is as large as here, less if it shrinks as leads usually do: overall odds about 1 in 5).

Run-in check (same look, added after reading the lead; VX and NQ only plus the same outcomes): the lead is not NQ's own run into the break. The 5-minute VIX residual barely moves with NQ's 5-minute run-in on break trades (correlation +0.05; run-in 13.1 / 9.1 / 15.0 points in the top / middle / bottom third). Inside each third of NQ run-in the sign holds: small run-in -0.016 (top -12.41 against bottom +0.74 dollars), middle -0.046 (+22.48 against +33.37), big run-in -0.075 (-6.71 against +29.92, 90% -0.161..+0.002). Script for this check: kept in the session scratchpad only; it re-uses `vx_around_trades.py`'s own functions.
