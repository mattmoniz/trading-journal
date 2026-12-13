SIM1 ROSTER REVIEW, week 2026-12-06 18:00 to 2026-12-11 17:00 ET
Verdict: ALL CLEAR. No action. Nothing joins or leaves the roster from this report (rules: docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 5).

1. WHAT TRADED (Sim1 entry orders this week)
  BREAK_RUN_IB_SHORT: 4 orders, 4 filled
  GLOBEX_VWAP_FADE_SHORT: 3 orders, 3 filled   (left the roster 2026-12-06 22:16; all sent before it left)
  STRONG_OPEN_LONG: 2 orders, 2 filled
  BREAK_RUN_ON_LONG: 2 orders, 2 filled
  VOL_CONTROL_CLOSE_MES_LONG: 1 order, 1 filled
  BREAK_RETEST_IB_LONG: 1 order, 0 filled
  VOL_CONTROL_CLOSE_MES_SHORT: 1 order, 1 filled
  BREAK_RETEST_ON_LONG: 1 order, 0 filled
  BREAK_RUN_IB_LONG: 1 order, 1 filled
  BREAK_RUN_ON_SHORT: 1 order, 1 filled

2. THE ROSTER
  STRONG_OPEN_LONG: 2 triggers, 2 orders, 2 filled
      trades because: held on history it was not chosen on (register rows 295 to 309). Leaves when: paper log WEAKER or NEGATIVE, or the 10:00 push count GONE.
  STRONG_OPEN_SHORT: 0 triggers, 0 orders, 0 filled
      trades because: held on history it was not chosen on (register rows 295 to 309). Leaves when: paper log WEAKER or NEGATIVE, or the 10:00 push count GONE.
  VOL_CONTROL_CLOSE_LONG: 1 trigger, 0 orders, 0 filled; not traded: 1 x GUARD_SKIPPED_BUSY
      trades because: a Sim1 TRIAL on the user's word (register row 400; vol-control close rule). Leaves when: its paper log read at sixty NQ trades (vol_control_forward.py), or the user's word.
  VOL_CONTROL_CLOSE_SHORT: 0 triggers, 0 orders, 0 filled
      trades because: a Sim1 TRIAL on the user's word (register row 400; vol-control close rule). Leaves when: its paper log read at sixty NQ trades (vol_control_forward.py), or the user's word.
  VOL_CONTROL_CLOSE_MES_LONG: 1 trigger, 1 order, 1 filled
      trades because: a Sim1 TRIAL on the user's word (register row 400; vol-control close rule, MES seat). Leaves when: its paper log read at sixty NQ trades (vol_control_forward.py), or the user's word.
  VOL_CONTROL_CLOSE_MES_SHORT: 1 trigger, 1 order, 1 filled
      trades because: a Sim1 TRIAL on the user's word (register row 400; vol-control close rule, MES seat). Leaves when: its paper log read at sixty NQ trades (vol_control_forward.py), or the user's word.
  BREAK_RUN_ON_LONG: 3 triggers, 2 orders, 2 filled; not traded: 1 x GUARD_SKIPPED_PRIOR_CLOSE
      trades because: held on history it was not chosen on (register row 325, the 2010-2016 look). Leaves when: paper log WEAKER or NEGATIVE at a registered read, or the six-week cap.
  BREAK_RUN_ON_SHORT: 2 triggers, 1 order, 1 filled; not traded: 1 x GUARD_SKIPPED_NO_NEXT_BAR
      trades because: held on history it was not chosen on (register row 325, the 2010-2016 look). Leaves when: paper log WEAKER or NEGATIVE at a registered read, or the six-week cap.
  BREAK_RUN_IB_LONG: 1 trigger, 1 order, 1 filled
      trades because: held on history it was not chosen on (register row 325, the 2010-2016 look). Leaves when: paper log WEAKER or NEGATIVE at a registered read, or the six-week cap.
  BREAK_RUN_IB_SHORT: 4 triggers, 4 orders, 4 filled
      trades because: held on history it was not chosen on (register row 325, the 2010-2016 look). Leaves when: paper log WEAKER or NEGATIVE at a registered read, or the six-week cap.
  BREAK_RETEST_ON_LONG: 2 triggers, 1 order, 0 filled; not traded: 1 x GUARD_SKIPPED_PRIOR_CLOSE
      trades because: the user's word (2026-12-08, option 1): an ADD-ON beside break and run's long market entry so the retest can be seen firing; on history the retest arm alone earned less than the market entry (row 386) but more than nothing on longs. Leaves when: break and run leaves the roster, the user's word, or row 387's six-week check (2027-01-19).
  BREAK_RETEST_IB_LONG: 1 trigger, 1 order, 0 filled
      trades because: the user's word (2026-12-08, option 1): an ADD-ON beside break and run's long market entry so the retest can be seen firing; on history the retest arm alone earned less than the market entry (row 386) but more than nothing on longs. Leaves when: break and run leaves the roster, the user's word, or row 387's six-week check (2027-01-19).
  GRIND_UP_LONG: 4 triggers, 0 orders, 0 filled; not traded: 4 x GUARD_SHADOW_ONLY
      trades because: a TRIAL on the user's word (2026-12-06); its ORDERS ARE OFF since that evening, again on the user's word after an outside review, so it only logs (GRIND_UP_SHADOW.orders); it has not passed a test (register rows 221, 225, 247). Leaves when: its registered decision read NOT PASSED, a harm flag plus the user's word, or the six-week cap unless the user keeps it.

3. THE STRONG OPEN, EXECUTION
  sessions 4, reader records 5 (2 signals, 3 no-trade); clean trades in a row 2 of 10 (the plumbing check only)
  live trades toward the evaluation bar: 2 of 40 (bar: 40 to 60 live trades with measured costs, paper log not WEAKER, push not GONE)
  2026-12-09 LONG: filled 09:59:07, gap -1 pt vs the 09:58 close, stops 1: clean
  2026-12-10 LONG: filled 09:59:08, gap +279.75 pt vs the 09:58 close, stops 1: clean
  fill gap since it went live: middle 279.75 pt, worst 279.75 pt (plain market order, no collar)

3b. BREAK AND RUN, THE SERVICE'S RECORD (counts only; judged by its paper log, one read)
  sessions 4, readings 10 (10 x OK); breaks to trade 10: 8 ordered, not ordered: 1 x SKIPPED_NO_NEXT_BAR, 1 x SKIPPED_PRIOR_CLOSE; long breaks since the retest add-on 3, with their retest row 3

4. STILL WORTH TRADING? (each setup's own frozen monitor; no result is read here)
  Strong open: paper log: 2 of 40, NO READ YET
  Strong open: 10:00 push count: 2 of 40, NO READ YET
  Globex VWAP fade short: fills toward its one read: 60 of 60, BACK TO SHADOW

5. THE BENCH: 1099 log-only fires from 167 setups (most: FAILED_AUCTION_LONG 107, BRACKET_BREAKOUT_SHORT 87, VACUUM_EXP_LONG 51, VACUUM_EXP_SHORT 46, GLOBEX_VWAP_FADE_SHORT 31, GLOBEX_VWAP_FADE_LONG 24, WS1_FADE_LONG 20, POC_ROTATION_JOIN_SHORT 19)
  hidden-result tests off the roster (counts frozen, sorted on 2027-01-04): IB high fade short 4, Stop sweep (long + short) 29, Floor pivot fade short (overnight) 4, Major pivot defended break short 7, Open drive long 4, Floor R1 fade short (overnight) 12, Value area responsive short 0, PD session mid fade short (overnight) 1, Cam S1 fade long 0, Floor R3 fade short 0, PD low fade short 0

6. THE ACCOUNT: no total is printed. With one or two hidden-result setups trading, the week's total would be their own result; the balance is in Sierra.

Sim1 armed now: yes. Roster: on since 2026-12-05.
