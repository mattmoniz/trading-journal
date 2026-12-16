# The overnight drift on NQ: long around the European open, and only after a sold close (register row 506)

Frozen 2026-12-13 19:09 ET, before any signed outcome was read. Family / claim `overnight_drift_20261213`. Script `scripts/edge_plan/overnight_drift.py` (built by a Sonnet agent from this document, audited and run by Claude).

## 1. Source and mechanism (read first-hand)

Boyarchenko, Larsen and Whelan, "The Overnight Drift", Federal Reserve Bank of New York Staff Report 917 (Feb 2020, revised Aug 2022; Review of Financial Studies 36(9), 2023). Read from the staff report's PDF text on 2026-12-13.

- What they report, S&P 500 e-mini, Jan 1998 to Dec 2020: the largest positive returns of the 24-hour day fall between 02:00 and 03:00 New York, "the opening of European markets", averaging 1.48 basis points a night (3.7% a year); positive in 20 of 23 years; significant on every weekday.
- Who is forced to trade, and when: dealers who absorbed net selling into the US close hold unwanted long inventory overnight and sell it down when European traders arrive. So the rise is larger after a sold close: "market selloffs generate robust positive overnight reversals, while reversals following market rallies are much more modest". Their closing imbalance: relative signed volume (buys minus sells over total volume) sampled 15:15 to 16:15.
- Their trading results, 2004 to 2020: long 02:00 to 03:00 has a Sharpe ratio of 1.1 before costs and -0.5 after the bid-ask spread; long 01:30 to 03:30 is 1.3 before and 0.3 after; long 01:30 to 03:30 only after a negative closing imbalance (about half the nights) is 1.8 before and 1.1 after.
- Why test it here: on the S&P future one tick is about as large as the whole nightly edge, which is why it dies after the spread. On the Nasdaq future one tick is about a tenth of that as a share of price. The authors report nothing for Nasdaq futures. It is not in the register (row 307 tested the strong-open recipe at the European open; row 323 an overnight range break: different trades).

## 2. The two trades, exactly as published

- **OD.** Long 02:00 to 03:00 New York every night.
- **BtD.** Long 01:30 to 03:30 New York, only when the previous US close was sold: relative signed volume below zero, where relative signed volume = sum(ask_volume - bid_volume) / sum(volume) over the 1-minute bars that start 15:15 to 16:14 New York on the previous trading day of the same market (Friday for a Monday night). No trade when that hour has no volume.
- Entry = the open of the first bar that starts within 4 minutes after the entry clock; exit = the open of the first bar that starts within 4 minutes after the exit clock. A night with either bar missing is skipped. No stop, no target (raw move first).
- A night belongs to the trade date of its 02:00 bar. Nights on which the contract changes between the signal hour and the exit, and thin-front sessions, are dropped the way the kit drops them.

## 3. Data, cost, measure

- NQ is judged (the prop bucket trades MNQ). ES is run beside it (the paper's own market), counted 0.
- Explore years only: the kit's window, 2016-09 to 2025-05-16. The 2010 to 2016 vault and the held-back months 2025-05-17 onward are not read.
- Measure: the move as a share of ADR20 of that night's session (the kit's unit), after costs.
- Cost, stated in today's terms and applied to every night: 2.00 dollars a round trip on one MNQ plus one tick a side = 1.5 points, as a share of the stat book's ADR20 for the next session (`scratch/calendar_vault/forward/adr20_next.json`, read by the script, never typed). ES: 3.50 dollars on one MES plus one tick a side = 1.2 points over the ES ADR20 from the same file. Cost ladder beside: 0, 1.0, 1.5, 2.5, 4.0 points (NQ).

## 4. Tests

- **Counted: 2**, both NQ after costs, one-sided, Holm at 0.10: T1 = OD, T2 = BtD.
- Verdict by `screen_lib.verdict` (row 360's frozen order): PASS needs the Holm p, a positive excess over the clock baseline with its own p, and both halves positive; LEAN needs the raw p, a positive excess and both halves; otherwise NOT SHOWN.
- Clock baseline: the same hold (1 hour for OD, 2 hours for BtD on the same conditioned nights) started at every other overnight clock hour from 18:00 to 07:00 New York.
- Described, counted 0: both trades before costs; long 01:30 to 03:30 every night; both windows on nights after a bought close (the asymmetry the paper reports); the hour-by-hour overnight map; by year; halves; the cost ladder; ES; in dollars on one MNQ at today's index level (return x last NQ close in the store x 2 dollars, minus 3.00); the share of nights traded; worst night; correlation of the nightly result with the same date's 09:30 to 16:00 move.
- Second method before any verdict is trusted (cv-020): a separate re-derivation of both trade lists from the other bar store.

## 5. Power and odds, said before the read

The `power` stage (no signed outcome) reports the nightly spread of each hold and the smallest average the two tests can find; that line is appended here before the run. Odds given now: the rise is visible on NQ before costs about 50% (it is published through 2020 on the S&P; persistence since, and on Nasdaq, unknown); LEAN after costs about 15%; PASS about 20%.

## 6. What each outcome leads to

- PASS or LEAN on either trade: saved the same session (the user's standing rule): Leads to watch card plus a nightly forward paper log, no orders. Then, on the user's word only, one look at 2010 to 2016 NQ. If that holds, a Sim1 seat candidate: it fires at night, is flat by 03:30, and does not overlap any day-session trade.
- Visible before costs but not after: PARKED as "flow real, cost too high on a market order"; next step a resting-order entry test, on the user's word.
- NOT SHOWN before costs: parked with the by-year table; not retired on one read (co-025).
- This is a Globex-only trade by construction; it has no cash-hours form (hr-002 recorded).

### 5.1 Power line (from the `power` stage, no signed outcome; appended 2026-12-13 before the run)

Script built by a Sonnet agent, self-test 12/12; Claude read its guard, signal, trade-building, statistics and run code before the run. NQ: 2,170 nights for OD (first 2016-09-30), nightly spread 0.093 of ADR20; the test finds an average of 0.0056 of ADR20 (about 5 points at today's 889.6) 80% of the time. BtD: 1,110 nights (53% of nights follow a sold close), spread 0.153; finds 0.0129 (about 11.5 points today). Cost 1.5 points = 0.0017 of ADR20. ES: OD finds 0.0061, BtD 0.0144; cost 0.0075. For scale, the published 1.48 basis points is about 0.004 to 0.009 of ADR20 depending on how wide the range is relative to price, so the every-night test has roughly even odds of seeing an effect of the published size and the after-a-sold-close test depends on that version being the stronger one, as published.
Implementation notes accepted: the ADR20 on both sides (move and cost) is the kit's full-session one, the same definition as the stat book's; the clock baseline for the 2-hour hold uses the 8 hourly starts that do not overlap 01:30 to 03:30; "previous trading day" is the previous date of the roll calendar, and a missing or volume-less signal hour means no trade; the dollars-at-today's-level line is recomputed by Claude after the run from the saved trades and the current index level (the script's guard cannot read past 2025-05-16).

## 7. Result (2026-12-13 19:20 ET; looks 1398 run, 1399 audit; `scratch/edge_plan/overnight_drift/result.json`)

**NOT SHOWN on both counted tests.** NQ, explore years, moves as a share of the full-session ADR20:

- **T1, long 02:00 to 03:00 every night (2,170 nights):** +0.0020 before costs (p 0.157), +0.0003 after the 1.5-point cost (p 0.445, Holm 0.654; 90% band -0.0030 to +0.0036). Halves +0.0035 / -0.0028. Excess over the other overnight hours +0.0005 (p 0.42): the hour does not stand out.
- **T2, long 01:30 to 03:30 after a sold close (1,110 nights, 51%):** +0.0038 before costs (p 0.204), +0.0021 after (p 0.327, Holm 0.654). Halves +0.0087 / -0.0037. Excess over the clock baseline +0.0013 (p 0.42).
- **By year, 02:00 to 03:00 before costs, in thousandths of ADR20.** NQ: 2016 +18.3, 2017 +4.2, 2018 +9.2, 2019 -6.3, 2020 +10.3, 2021 +1.7, 2022 +0.2, 2023 -7.9, 2024 +1.2, 2025 -0.4. ES (the paper's own market): 2016 +25.3, 2017 +8.8, 2018 +10.8, 2019 -6.1, 2020 +9.5, 2021 -1.1, 2022 -1.2, 2023 -10.9, 2024 -1.8, 2025 -4.7. The published rise is visible through 2020, the last year of the paper's sample, and absent in every year since.
- **ES beside:** 02:00 to 03:00 +0.0015 before costs, -0.0060 after (the paper's own finding: it dies after the spread). After a sold close +0.0093 before costs (p 0.040), +0.0018 after, halves +0.0141 / -0.0084.
- **Described:** the asymmetry the paper reports does not hold on NQ here (after a BOUGHT close the 01:30 to 03:30 hold is +0.0079 before costs, larger than after a sold close); in the hour map the 23:00, 00:00 and 01:00 hours each show about +0.0025 (plain t about 2) and 02:00 does not; both are after-the-fact readings of a 13-hour map and are not followed up.
- **Checks:** Claude's second derivation (other bar store, written before seeing the first script) matched entry and exit prices on every night in both lists (NQ 2,170 of 2,170 and 1,107 of 1,107; ES 2,168 and 983) and the closing imbalance on all of them. Differences in membership: the first 15 nights of September 2016 (the first script needs 15 prior sessions for ADR20) and 3 nights after a market holiday (which previous day supplies the signal).
- **What it means.** The mechanism was real in its sample and has not paid since the paper came out; the Nasdaq's small tick did not rescue it because there is nothing left before costs. PARKED (not retired: one read). No paper log (no PASS / LEAN). No look at 2010 to 2016 is asked for: those years sit inside the paper's own sample and would not say whether it works now.
