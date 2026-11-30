# Pre-registration (FORWARD; written 2026-11-30 before any forward session): the tell + trade-flow call on live tell fires

User, 2026-11-30: "1 and 2 yes do both" (2 = start a forward watch-only log of the trade-flow call at live tell fires). Family
`trade_flow_cue_20261130`, register row 223. Explore result (look 654, docs/TRADE_FLOW_CUE_PREREG_20261130.md): at research V1
tell fires, the side of the most recent still-defended pullback pause whose trade flow woke up made +0.060 U over 60 minutes on
375 calls (+14.68 USD per call vs the tell's own side -2.13; positive in both halves, on long and short calls; not passed:
CI -0.095..+0.207, placebo p 0.049 vs the 97.5 percent bar). Watch-only: no orders, no change to the tell or Sim1. Results go
to OPEN_THREADS, the claim and the register row, not into this file.

## 1. Population and the call (frozen)

Every LIVE traded tell fire (amt_tell_trades, book V1, bar_rule split, the book Sim1 trades) on NYSE sessions from 2026-12-01,
logged nightly by scripts/trade_flow_cue/forward_log.py into tell_flow_calls (forward = true). The call is look 654's rule
unchanged, through the same functions (scripts/trade_flow_cue/read.py wake_flags / recent_pause / calls_from) on pauses from the
same builder (scripts/pause_anatomy/build_events.py, a 60-session window through the day; checked equal to the full build on
every wake feature). Decision time = the fire's entry time; entry = its entry price.

## 2. Outcomes

M60 = side x move60_u (the last RTH 1-minute close at or before entry + 60 minutes, capped at the close, minus the entry, in U
at the last closed bar before the entry). CALL arm: the call side on called fires. TELL arm: the tell's own side on the same
fires. Rest of day reported. USD per fire (MNQ $2 / pt, $2 round trip, one tick of slippage) reported.

## 3. Reads (each logs a FORWARD ledger look first, hr-023; nothing else is summarised before them)

- HARM CHECK at 50 called fires: informational. If the CALL arm's mean M60 is below -0.20 U AND its 80 percent block-bootstrap
  upper bound is below 0, tell the user.
- DECISION READ at 150 called fires or on 2027-06-30, whichever first: PASS iff the CALL arm's mean M60 > 0 with the one-sided 90
  percent bound above 0 AND the paired CALL minus TELL difference on the same fires > 0. Reported: both halves, long / short
  calls, the disagreement subset, rest of day, USD, the explore + forward pool (context only).
- Expected rate: about 1 in 5 live tell fires gets a call (explore: 375 of 1,760), so roughly 10-20 calls a month; 150 calls
  is likely the 2027-06-30 date, not the count. At ~0.07 U SE per 150 calls the read detects roughly 0.15 U at 80 percent
  power: larger than the explore lean (0.06 U), so a pass needs the effect to be bigger live than in explore. Stated now.

## 4. Next-step tree

- PASS -> a tournament challenger for the tell's side (a flip-guide layer) under the promote rule; any Sim1 use only through
  hr-031, hr-073 and the user's go.
- NOT PASSED -> parked with explore + forward reported (co-025: not a powered null).
- Harm flag -> the user decides whether the log continues.

## 5. Facts before any forward data

Pre-forward test rows (forward = false, 2026-11-18..11-27) exist only to check the pipeline; they are not in either read.
