# Sim1 frozen forward test: 0DTE 'brick by brick' opening-range breakout (prereg, 2026-11-25)

Owner decision: user 2026-11-25 "Lets wire it in" + choices: 2 tries per day, $500 daily loss cap. History (register row 174, looks 540-541): NOT SHOWN as an edge (RTH flagged days +12.6 pts / day, CI90 -16..43; the 2nd-try pattern +24 vs -3 on normal days is post-hoc); this is an experiment on fake money, judged ONLY on its forward Sim1 fills.

## Frozen rules (setup types `ODTE_ORB_LONG` / `ODTE_ORB_SHORT`; nothing below changes after go-live)
- Trade day: VIX1D / VIX at the PRIOR close in the top third of its trailing 60 dates (row 163 definition, from `iv_daily_history`). If the prior close is missing at 09:25 ET -> no trade that day + a SERVER_ERROR alert (fail closed, hr-001 / hr-014 spirit).
- RTH only. Opening range = high / low of 1-min bars 09:30-09:59 ET. From 10:00 to 15:30 ET: first completed 1-min bar CLOSE above the OR high -> MARKET buy (below the OR low -> MARKET sell), 1 MNQ. Stop order at the other side of the OR. Timed exit (flatten) at 15:55 ET.
- Try 2: only after try 1 is STOPPED; the next completed 1-min close beyond the OR high or low (either side) re-enters with the same stop rule. Max 2 tries per day; a non-stop exit ends the day.
- Daily loss cap $500 (broker-truth realized P&L of this setup today + the next try's stop risk, both in dollars at $2 / NQ pt for MNQ, hr-005): a try whose stop risk would take the day past -$500 is skipped (logged SKIPPED_CAP).
- Uses the existing kill switch, orderEligibility (roster exemption like the vacuum / tell sidecars, Sim1 profile only via DTC_AUTO_REARM_SAFE), orderSweep / reconciliation exits (cv-078), one-working-stop invariant.

## Read (forward only)
Blind running record on the Monitor page (counts only until the read). Read at 30 trade DAYS or the six-week cap 2027-01-04 (docs/FORWARD_TEST_SIX_WEEK_CAP_AMENDMENT_20261123.md), whichever first: broker-truth $ per trade day, by try number, worst day, vs the same rule's paper result on non-flagged days (logged in SHADOW, no orders). Keep on Sim1 if $ / trade day > 0 with the 2nd-try pattern present; otherwise remove (step-down applies too). No prop / real-money use without a separate user decision.

## Amendment 1 (2026-11-25, after Hydrogen J76 design critique; Claude decisions on plumbing, no change to the user's rules)
- Early-close days flatten 5 minutes before the early close (marketCalendar getEarlyCloseMinute), not at 15:55 (2026-11-27 is an early close).
- The VIX1D / VIX prior close is fetched by a pre-market CBOE ingest at 08:45 ET with a 09:05 retry (the 17:15 nightly runs before CBOE posts); the 09:25 freshness gate uses the expected prior trading date from the market calendar (holidays).
- Cap wording made explicit: a try whose stop distance from the signal close x $2 / pt would take the day past -$500 is skipped, including try 1 when the opening range is wider than ~249 pts.
- Try 2 is live only after a LIVE (origin_status ACTIVE) try 1 was stopped; a paper try 1 (e.g. server down) cannot unlock a live try 2.
- fired_at = the signal bar's CLOSE time (bar start + 1 min, cv-118), max age 150 s inside orderSweep's 180 s window; opposite-direction positions from other Sim1 setups -> SHADOW row (no order); ODTE_ORB P&L masked on Monitor artifacts until the read (blind).

## Amendment 2 (2026-11-25, Claude audit of the J77 build; documents behaviour, no rule change)
- The house-wide event blackout (eventBlackout.js, CPI / NFP / FOMC windows) applies: a breakout inside a blackout window is logged SHADOW 'SKIPPED_EVENT' and COUNTS as that try (as do SKIPPED_DISARMED / SKIPPED_STALE / SIM1_STEPDOWN / OPPOSITE_POSITION_OPEN / SKIPPED_CAP); after a non-live try 1, no live try 2 (amendment 1).
- Stop-hit resolution on ACTIVE rows can come from either the broker stop fill (odteOrbOrders syncExits) or the resolver's bar-walk backstop (same pattern as the tell and the liquidity pull); sweepExits flattens via the existing broker-truth path.
- Claude audit: module read line by line against the rules; unit tests 34 / 34 and order-path harness 41 / 41 (6 ODTE scenarios) re-run by Claude in the worktree; test_invariants failures are all pre-existing on main (157 vs 155 lines; [26] mapping and [27] regex staleness), none introduced.
