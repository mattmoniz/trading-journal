# Expiry-week package: forward paper log (register row 485)

**FROZEN 2026-12-13 12:00 ET, before any forward session exists.** The first session it can record is Monday 2026-12-14. That week is an expiry week: Friday 12-18 is the third Friday. Nothing in sections 2-5 changes after this stamp. A change means a new prereg and a new row.

## 1. Why

The user said three things on 2026-12-13:

- "we got a few trades we can consider there on options expiry week"
- "I'm not looking a hold on for the whole week ... I am looking to enter daily at certain points ... get in and get out as needed, but not hold overnight"
- "You can bypass that 9:35 rule for this"

The package is two trades, both decided on years that were already read:

- **The expiry-Friday short.** This is row 484 T1. It came out LEAN on the untouched 2010-15 years (look 1349): +0.140 ADR20 a trade, Holm 0.058, 14 of 16 years. The row 484 prereg says a LEAN result gets a paper log offered.
- **The Monday-Thursday morning long in expiry week.** This is the map in claim `expiry_week_morning_map_20261213` (looks 1352-1353). It is a hypothesis: the block edges were fixed before the cells were read, but after the day totals had been seen. It is also FADING: 4 of the last 5 years were flat or negative.

This log is the "does it work NOW" test (memory: edges fade, every verdict carries its period). It is not a proof. Section 5 shows it has little power. The proof test for the morning trade is a vault look at 2010-15. That needs the user's go, and its power is 0.72 at the mined size.

## 2. Frozen rules

NQ and ES are logged separately. Neither one reads the other.

| | Rule |
|---|---|
| **Expiry week** | A weekday whose own calendar week (Mon-Fri) ends on a Friday dated the 15th to the 21st. This is the calendar rule, so Monday is known before the Friday happens. If that Friday is an exchange holiday, Mon-Thu still count for arm A, and arm B has no trade that week (logged `NO_SESSION`). |
| **Arm A: morning long** (Mon, Tue, Wed, Thu of expiry week) | Buy at the 09:30 bar's open. Sell at the close of the 11:29 bar (11:30:00). Equals the sum of half-hours hh00..hh03 in `deepseek_pack.day_table()`. No stop, no target, never held past 11:30. |
| **Arm B: expiry-Friday short** (the Friday dated 15-21) | Sell at the 09:30 bar's open. Buy back at the close of the 15:59 bar (16:00:00). Equals `open_to_close_adr`. No stop, no target, flat at the close. |
| **Price source** | The stat book's nightly front-month minute cache (`scratch/statbook/min_<ROOT>.parquet`, `build_minutes.py`), on the contract the panel's causal roll calendar names for that day. It is read through `scripts/statbook/days.py load()`, the same loader that `deepseek_pack.day_table()` (the mined history) is built on (hr-022). *Clarified 12:04, before any forward session:* the script reads `load()` directly, so it gets exact prices and not day_table's rounded half-hours. `expiry_week_forward.py check` (look 1354) showed the two paths agree within 0.00016 ADR20 on 2024-01..2025-05-16. |
| **Eligible session** | The stat book's own `full` set: at least 90% of RTH minute bars, at least 80% of overnight bars, and a prior session with at least 90%. A calendar expiry-week day outside that set is still written to the log, never silently dropped (hr-001). It gets status `NO_SESSION` (no RTH bars that day) or `INCOMPLETE` (some bars, not full) and is not scored. |
| **Costs** | Points net = side x (exit - entry) - 1.5 NQ pts / 0.9 ES pts (the row 484 cost, prereg section 4). ADR20 net = points net / that day's ADR20. Dollars = points net x $2 (MNQ) / $5 (MES), one contract. |
| **Entry time** | 09:30:00, the user's bypass of the 09:30:00-09:34:59 dead zone (cv-057), for these trades only. See section 6. |

**Described arms.** These are logged but never counted. They answer the user's question "a point in the day ... add more size".

- **C1, Friday first half hour.** Short at the 09:30 open, out at the 09:59 close. That half hour held 44% of the mined Friday drop.
- **C2, Friday add-on.** If arm B is in profit at the 10:29 close, add a second short at that close and hold it to the 16:00 close. Logged only on days it triggers.

## 3. What is written

`scripts/mining/expiry_week_forward.py nightly` runs every night inside the stat book step of `run_daily_calibration.sh`. Each run rebuilds the log from the bars, so a bar repair flows through. It writes two files:

- `scratch/calendar_vault/forward/expiry_week_log.csv`, one row per (market, arm, date). Columns: status, entry, exit, pts_gross, pts_net, adr20, adr_net, usd_net, dow.
- `scratch/calendar_vault/forward/expiry_week_summary.json`. For each arm and market: n, mean (points, ADR20, dollars), win rate, sum, worst. Also the last data date and a stale flag, set when the data is more than 4 calendar days behind the run date.

When rows are added it logs a FORWARD look (tests 0) in the ledger (hr-023, the same pattern as `statbook/outlook.py grade`).

## 4. Reading rules

- **Monthly WATCH summary**, from the summary JSON. It gives only n, mean, sum, win rate and worst. It gives no p-value and no verdict before the formal read: a significance test re-run every month is optional stopping (cv-006). The words allowed are "nothing yet", "running with the history" and "running against the history".
- **The formal read comes once, after 24 expiry weeks with data**, about December 2028. A month is counted when arm B has a scored Friday or arm A has at least 2 scored mornings that week.
  - Counted tests are A-NQ and B-NQ. Each is a one-sided `stationary_boot_p` (`scripts/quant/validate.py`) for mean net ADR20 > 0, Holm over the 2.
  - A-ES and B-ES are described: a same-sign check only.

| Formal-read verdict | Needs |
|---|---|
| WORKS NOW | Holm < 0.05, the mean > 0, and the ES twin has the same sign |
| LEAN | raw p < 0.10 and the mean > 0 |
| NOT SHOWN | otherwise |

- **Early "against" flag.** Not a verdict. Once an arm has at least 12 scored trades with a negative sum, the monthly summary says so plainly. At that point the arm needs a look at why (co-004), not a silent wait.

## 5. Power

The planning standard deviations are the mined NQ morning 0.379 and ES 0.330 ADR20 (look 1353), and the vault Friday NQ 0.589 and ES 0.532 (look 1349). About 3.9 scored mornings per expiry week.

| At the formal read (24 weeks) | n | Power at the mined size (one-sided 5%) | at half | at Holm 2 (alpha 0.025), mined size | MDE (ADR20) |
|---|---|---|---|---|---|
| A-NQ morning | ~94 | 0.37 | 0.16 | 0.26 | 0.097 |
| B-NQ Friday | 24 | 0.31 | 0.14 | 0.21 | 0.299 |
| A-ES (described) | ~94 | 0.38 | 0.16 | n/a | 0.085 |
| B-ES (described) | 24 | 0.24 | 0.12 | n/a | 0.270 |

**Plainly:** two years of forward data will most likely NOT prove either trade, even if both are real. The paper log can show three things:

- the pattern still has the right sign now;
- how the trades feel day to day;
- a pattern that has died (sum against the history).

A NOT SHOWN here is not a retirement count under co-025, because the MDE is far above 0.015 ADR20. It parks the trade with the next step below.

## 6. If these are ever built as orders (not part of this log)

- Sim1 orders need the user's own explicit go and a separate build and design (memory: never change Sim1 or the roster without it). This log places no order.
- The 09:30 entry is the user's directive, 2026-12-13: "You can bypass that 9:35 rule for this". It exempts these package trades only from `isInRthOpenDeadZone()` (cv-057). No other setup is exempted. The build must add the exemption to `docs/TRADE_PREVENTION_REGISTER.md` and judge it on the combined replay (hr-073).
- NQ (MNQ) and ES (MES) are separate orders. Neither one's fill, pause or loss limit touches the other (user, 2026-12-13).
- Same-day only. The morning trade is flat by 11:30 and the Friday trade by the 16:00 close. Nothing is held overnight (user, 2026-12-13).
- The log skips some days: a holiday half session (MLK Day, Presidents' Day, Juneteenth) and the normal session right after it. This is the stat book's `full` rule, the same one the mined history used, and it costs about 3 mornings a year. An order build must decide explicitly whether to trade those days.

## 7. Next-step tree (co-022)

- **WORKS NOW:** offer Sim1 orders for that arm. That needs the user's word and the section 6 build. It also goes into the mining registry (class B) and gets a quarterly recheck.
- **LEAN:** keep the paper log running and offer the vault look for the morning arm, if it was not taken already.
- **NOT SHOWN:** park the arm with its MDE. If ES has the same sign, ask whether the two markets should be pooled in a new prereg. That would be a new row, decided before reading anything new.
- **Continue:** the monthly WATCH line goes into the Saturday review.
- **Autopsy on failure:** check the by-year sign (the morning arm was already fading in 2021-25), the roll (the expiry-Friday contract must be the new front), and whether the 09:30 open print was a real fill price.

## 8. Addendum A, 2026-12-13 12:15 ET, before any forward session (described arms only)

At 12:15 no forward session exists yet. The counted tests (A-NQ, B-NQ), the formal read and the reading rules are unchanged. This addendum only adds three logged-and-described arms, for two reasons the user gave at about 12:10: "not looking to buy blindly at the open, but wait for the market to sort of show that it wants to go long" and "don't forget to check overnight for both ES and NQ".

| Arm | Rule (NQ and ES separately) |
|---|---|
| **K1A**: confirmed morning long | Mon-Thu of expiry week. Only if the 09:30-10:00 half hour closes ABOVE the open: long at the 09:59 close, out at the 11:29 close. Otherwise `NO_TRIGGER`. |
| **K1B**: confirmed Friday short | Expiry Friday. Only if the 09:30-10:00 half hour closes BELOW the open: short at the 09:59 close, out at the 15:59 close. |
| **ONT**: Monday-night long | The Globex session into the Tuesday of expiry week. Long at the 18:00 bar close, out at the 01:59 bar close. In and out inside the night; nothing is carried into RTH. |

All three were chosen from a map of years already read, `scripts/mining/expiry_week_confirm_map.py` (look 1355, claim `expiry_week_confirm_overnight_map_20261213`). K1 was the simplest of the three pre-declared confirmations (K1 half-hour vote, K2 15-minute range break, K3 dip bought). Its pattern was the same as the other two:

- **About the same edge per trade as the blind open entry.** NQ 2016-25 expiry week: +0.049 vs +0.046 ADR20, win 60% vs 55%.
- **On about half the days.**
- **Nothing in other weeks** (-0.002), so the edge is the calendar, not the confirmation.

ONT is the only overnight piece that showed in expiry week. NQ 18:00-02:00 on Monday night: +0.048 ADR20, t 2.93; ES +0.034, t 1.85. Other weeks' Monday nights: NQ +0.025. It was against in the 6 recent expiry weeks.

`expiry_week_forward.py check` now also proves the new arms on the already-read years. K1A matches day_table's half-hours. ONT matches the raw minute file's 18:00 and 01:59 closes, with 0 mismatches in 2024-01..2025-05-16.

## 9. Addendum B, 2026-12-13 13:02 ET, before any forward session (described arms only)

The user asked for the expiry trades as real Sim1 orders (register row 487, `docs/EXPIRY_TRADES_SIM1_DESIGN_20261213.md`): confirmed entries at 10:00 and a safety stop measured from the entry fill. Sim1 rows are a blind stream, so this log adds the exact Sim1 rules as two more **described** arms. That gives them a forward record that is not blind. The counted tests (A-NQ, B-NQ, Holm 2), the formal read and every other rule above are unchanged.

| Arm | Rule |
|---|---|
| **K1A_S** | K1A plus a stop of `server/config/expiryWeekTrades.json` x ADR20 below the entry (NQ 0.25, ES 0.50). |
| **K1B_S** | K1B plus a stop of that x ADR20 above the entry (0.50 in both markets). |

- The stop is checked on the bars after the 09:59 entry bar, through the exit bar. It counts as hit when a bar's low (for the long) or high (for the short) reaches it, and it fills at the stop.
- ADR20 is the stat book's value for that day: the mean of the 20 prior full-session ranges.
- The paper log and the Sim1 service read the same config file, so the two cannot drift. `expiry_week_forward.stopped_legs()` holds the rule; its unit tests are in `selftest`.
- The multiples come from looks 1361 + 1362 on already-read 2016-01..2025-05-16 (claim `expiry_trades_sim1_stops_20261213`). Mean net ADR20 a trade with these stops: NQ morning +0.053, ES morning +0.040, NQ Friday +0.113, ES Friday +0.040.
- A code parity check (look 1363) reproduced all four numbers from this log's own `build_rows()`.
- They were picked on read years, so they are optimistic (cv-022). The forward record is the test.
- The nightly also writes `scratch/calendar_vault/forward/adr20_next.json`, the ADR20 for the next session, which the Sim1 service reads.
