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
