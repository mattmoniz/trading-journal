SIM1 ROSTER REVIEW, week 2026-11-29 18:00 to 2026-12-04 17:00 ET
Verdict: ALL CLEAR. No action. Nothing joins or leaves the roster from this report (rules: docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 5).

FLAGS
  [WATCH] Sim1 is DISARMED now (process restart (fail-closed default)): no roster setup can trade until the Sierra order link is back and it re-arms.

1. WHAT TRADED (Sim1 entry orders this week)
  GLOBEX_VWAP_FADE_SHORT: 24 orders, 24 filled
  STOP_SWEEP_SHORT: 18 orders, 18 filled   <-- NOT ON THE ROSTER
  AMT_TELL_SHORT: 10 orders, 10 filled   <-- NOT ON THE ROSTER
  FLOOR_R1_FADE_SHORT_OVERNIGHT: 6 orders, 6 filled   <-- NOT ON THE ROSTER
  PD_VAH_FADE_SHORT: 5 orders, 5 filled   <-- NOT ON THE ROSTER
  PD_POC_FADE_SHORT: 3 orders, 3 filled   <-- NOT ON THE ROSTER
  IB_HIGH_FADE_SHORT: 2 orders, 2 filled   <-- NOT ON THE ROSTER
  OPEN_DRIVE_SHORT: 2 orders, 2 filled   <-- NOT ON THE ROSTER
  MONTHLY_VWAP_FADE_SHORT_OVERNIGHT: 2 orders, 2 filled   <-- NOT ON THE ROSTER
  OPEN_DRIVE_LONG: 1 order, 1 filled   <-- NOT ON THE ROSTER
  MONTHLY_OPEN_FADE_LONG_OVERNIGHT: 1 order, 1 filled   <-- NOT ON THE ROSTER
  ODTE_ORB_SHORT: 1 order, 1 filled   <-- NOT ON THE ROSTER
  OPENING_DRIVE_15MIN_SHORT: 1 order, 1 filled   <-- NOT ON THE ROSTER
  FLOOR_R2_FADE_SHORT_OVERNIGHT: 1 order, 1 filled   <-- NOT ON THE ROSTER
  OVERNIGHT_ORDERFLOW_SHORT: 1 order, 1 filled   <-- NOT ON THE ROSTER

2. THE ROSTER
  STRONG_OPEN_LONG: 0 triggers, 0 orders, 0 filled
      trades because: held on history it was not chosen on (register rows 295 to 309). Leaves when: paper log WEAKER or NEGATIVE, or the 10:00 push count GONE.
  STRONG_OPEN_SHORT: 0 triggers, 0 orders, 0 filled
      trades because: held on history it was not chosen on (register rows 295 to 309). Leaves when: paper log WEAKER or NEGATIVE, or the 10:00 push count GONE.
  GLOBEX_VWAP_FADE_SHORT: 32 triggers, 22 orders, 22 filled; not traded: 2 x POST_WIN_OPP_FAMILY_REV, 7 x NO_ACTIVE_SLOT_PERSIST, 1 x CROSS_DIRECTION_FAST_FLIP_5min
      trades because: finishing its one registered read (hidden-result forward test A30b); no edge shown on history. Leaves when: its read at 60 filled entries: kept or dropped by the frozen rule.

3. THE STRONG OPEN, EXECUTION
  sessions 0, reader records 0 (0 signals, 0 no-trade); clean trades in a row 0 of 10 (0 trades since it went live)

4. STILL WORTH TRADING? (each setup's own frozen monitor; no result is read here)
  Strong open: paper log: 0 of 40, NO READ YET
  Strong open: 10:00 push count: 0 of 40, NO READ YET
  Globex VWAP fade short: fills toward its one read: 58 of 60, COUNTING

5. THE BENCH: 856 log-only fires from 148 setups (most: VACUUM_EXP_SHORT 56, VACUUM_EXP_LONG 53, GLOBEX_VWAP_FADE_LONG 41, STOP_SWEEP_SHORT 36, POC_ROTATION_JOIN_LONG 22, AMT_TELL_SHORT 21, POC_ROTATION_JOIN_SHORT 17, FLOOR_R2_FADE_SHORT 15)
  hidden-result tests off the roster (counts frozen, sorted on 2027-01-04): IB high fade short 4, Stop sweep (long + short) 29, Floor pivot fade short (overnight) 4, Major pivot defended break short 7, Open drive long 4, Floor R1 fade short (overnight) 12, Value area responsive short 0, PD session mid fade short (overnight) 1, Cam S1 fade long 0, Floor R3 fade short 0, PD low fade short 0

6. THE ACCOUNT: no total is printed. With one or two hidden-result setups trading, the week's total would be their own result; the balance is in Sierra.

Sim1 armed now: NO. Roster: on since 2026-12-05.
