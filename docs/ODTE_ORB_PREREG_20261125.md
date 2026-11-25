# Trade the 0DTE big-day flag: opening-range breakout on high-0DTE days (prereg, 2026-11-25)

Family: `odte_orb_20261125`. Script: `scripts/vx_flow/odte_orb.py`. User 2026-11-25: "I want to use it? Can we trade off this and not just watch it". Row 163 (CONFIRMED) says high VIX1D / VIX at the prior close -> a ~25-37% bigger NQ day, no direction. A futures trade needs a direction: the price breakout supplies it, the 0DTE flag decides WHICH days to trade.

## Rule (fixed before any outcome is read)
- Day D is a TRADE day when VIX1D / VIX at the prior close is in the top third of its trailing 60 dates (row 163 definition, causal).
- RTH: opening range = high / low of 1-min bars 09:30-09:59. From 10:00, the first 1-min CLOSE above the OR high -> long at the NEXT bar's open (below the OR low -> short). Stop = the other side of the OR, checked on bar high / low; a bar that opens beyond the stop fills at its open (cv-030). Otherwise exit at the 15:55 close. One trade per day. Cost 2.0 NQ points per trade (conservative: $2 commission = 1 pt on MNQ + slippage).
- Bars: `price_bars_primary` 1-min OHLC; a day whose bars span a contract change is dropped.
- Windows: explore 2022-12-14..2025-05-16 + 2026-06-15..2026-11-24; sealed 2025-05-17..2026-06-14 (one look, frozen cell, gatekeeper first).

## Tests (both must pass to call it tradeable; no Holm needed for an intersection of two required conditions)
P1 absolute edge: mean net points per TRADE day > 0 (90% block bootstrap, 5-day blocks, lower bound > 0).
P2 the flag adds value: mean on TRADE days minus mean on the other days (same ORB rule) > 0 (lower bound > 0), and a placebo: the same number of days drawn at random 2,000 times; centred p <= 0.10.
Plus: thirds all > 0, top-5-days share < 0.45, long and short legs reported.
Secondary (reported, not counted): ORB on all days (baseline); a Globex analog (range 18:00-18:59 of the session, breakout until 08:00, exit 09:25 close; flag from the prior close, known before 18:00) per hr-002.

## Next-step tree
P1 + P2 pass in explore -> Hydrogen check -> one frozen sealed run -> if confirmed, a Sim1 FROZEN forward test with real Sim1 orders (user go at that point, flat deploy, setup wired in all FIVE places, cv-076). Fail -> the flag stays a readout.

## Result (look 540): NOT SHOWN
RTH: trade days +6.08 pts / day net (CI90 -14.40..28.25, 221 days), other days +5.62; difference +0.46 (CI90 -22.71..24.77), placebo p 0.95; thirds -3.71 / -1.53 / +23.73; longs +13.98, shorts -1.09; win rate 44%. Globex analog: +6.76 vs +5.89, difference +0.87, placebo p 0.94. Neither P1 nor P2. Sealed not spent.

## Amendment 1 (user 2026-11-25, before reading any re-entry outcome): INCREMENTAL RE-ENTRY ('brick by brick')
User: "it keeps putting on a position until eventually the big one breaks one way or the other ... couple losses, but then you get the big win". Rule: same ORB, but after a STOP the next 1-min close beyond the OR high / low (either side) re-enters at the next bar open, same stop rule (other side of the OR), up to MAX_ATTEMPTS = 3 per day; after a non-stop exit (15:55 close) the day ends. Cost 2.0 pts per attempt. Same P1 / P2 / placebo / thirds / top-5 rules; also reported: attempts per day, P&L by attempt number (does attempt 2-3 catch the move?), worst day, share of days hitting the 3-attempt cap. Explore only; sealed only after a Hydrogen check. Logged as its own look.
Amendment 1 result (look 541, max 3 attempts): RTH flagged +12.63 pts / day (CI90 -15.78..43.22), other days +4.72, diff +7.90 (CI90 -23.86..40.52, placebo p 0.56), thirds -15.34 / +1.51 / +52.25; flagged by attempt #1 +6.17 (218) / #2 +24.36 (82) / #3 -27.54 (20); other days #2 -2.99 (104); worst flagged day -699 pts; cap hit 4.5%. Globex flagged -2.84 / day (diff -5.83), worst -960.8, cap hit 20%. NOT SHOWN. Parity: --reentry 1 reproduces look 540 exactly.
