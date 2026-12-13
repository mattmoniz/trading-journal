# NQ inside-the-tussle entry, 10:00-10:59, no news spike in the hour before: paper forward log (prereg, row 471)

**Frozen 2026-12-12 08:33 EST**, before any session from 2026-12-14 on exists. Paper only: no orders.

## The user's words
- "So why don't we just trade it on days where there's no news, like that is still edge" then "[paper] log this for 10 AM for NQ? and do you hold to the close or do you hold to some other point" (2026-12-12).

## What is known before this freeze (all from 2016-2026 history, so none of it counts as proof)
- NQ inside entries 10:00-10:59: 53 trades, +21.0 pts a trade (the best of 7 hours, so biased up).
- The same hour with no news-shock minute in the prior 60 min (row 470's flag): 48 trades, +29.1 a trade. This is the 53 minus 5 losers that row 470 flagged, so it is the same evidence, not new evidence.
- ES 10:00 hour (row 469): +0.003 ADR a trade, not shown. NQ has to show it on its own.
- How the 53 exited (look 1316): target 43% (avg +76.3), stop 42% (avg -33.6), held to 15:58 15% (avg +12.3). Median risk 34.5 pts, median target 60.6 pts.

## The trade (frozen; every piece is the tested one)
- **Box**: the row-453 v2 contested box, built each night from that day's NQ ticks with `back_break.day_basics / contexts / day_rows` (context from the prior 30 store dates, as row 454/468's logs do).
- **Signal**: the first in-box RTH minute where `OI_EP`, `ROUNDS` and `EDGE` agree in sign and each |value| is at or above its frozen 2/3 quantile. The quantiles are frozen in `scratch/tape_state/tussle_10am_forward/quantiles.json`, computed at registration exactly as row 467 did (2016-2026 in-box rows, sealed window out).
- **Entry**: next minute's open, on the read side, only if that open is still inside the box. **Clock: the entry minute starts 10:00-10:59 ET.**
- **No news**: skip the trade if a news-shock minute (a :00/:30 RTH minute whose NQ volume is in the top 5% of that clock minute over the prior 250 sessions) ended within the 60 minutes before the signal minute and started no earlier than the box's first minute minus 30 (row 470's flag, unchanged). Forward volume comes from the tick store's minute bars (front contract), appended to the stamp-checked history cache.
- **Exit**: stop past the far side of the box (by 0.25 x box height); target 0.30 x ADR20 from entry; otherwise out at the 15:58 bar. Stop checked first in a bar; a bar opening past a level fills at its open (`tussle_losers_export.walk_idx`, the walk every row-466/467 number used).
- **Costs**: 1 tick in + 1.0 pt (MNQ $2 round trip). Scored in $ at 1 MNQ.
- **Placebo**: the opposite side from the same entry, the same stop distance, the same target and hold.
- **Code**: `scripts/tape_state/tussle_10am_forward.py`, trades from `tussle_10am_es.trades_from` (the function that reproduced the 313 / 53 / +21.0 history exactly).

## Scoring
- Anytime-valid outcome gate (`scripts/mining/outcome_gate.py`): per-session $ sums (0 on a session with no trade), `symmetric_or_right`, **bar 20, placebo bar 5, park at 2,500 sessions** (about 10 years). One FORWARD look, logged at registration.
- The board shows counts and the verdict only (house convention for forward logs, as row 468).
- **Also logged, described only**: every RTH inside entry at any hour, with its news flag, P&L and placebo, so later context work (time of day, first tussle of the day, quiet tape) has forward data.

## Power (simulated before the freeze; 200 runs per cell, fire rate 48 / 2,547 sessions, sd 55 pts a trade)

| True edge a trade | PASS within 5 years (1,250 sessions) | PASS within 10 years (2,500) |
|---|---|---|
| +29 pts (the biased history figure) | 30% | 50% |
| +15 pts | 6% | 10% |
| 0 | 0% | 1% |

This log **cannot prove the trade in any useful time**: about 5 trades a year. It is a free watch on the exact rule. The faster route to an answer is a broader inside-entry rule with more trades a year, tested in a separate prereg.

## What each outcome means
- **PASSED**: propose Sim1 at 1 MNQ (user's call).
- **PARKED at 2,500 sessions**: no edge of about +29 pts a trade or more.
- **Earlier**: a broader context rule (separate row) may replace this log. This log is then kept running as described data, never judged early.

## Amendment log
- (none)
