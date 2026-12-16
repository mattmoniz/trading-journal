# The gap reversal entered before 09:30: does an earlier entry improve it? (register row 521)

**Frozen 2026-12-14 09:01 ET, before any outcome of an early entry was computed.** Family / claim `authors_gap_preopen_20261214`. Script `scripts/edge_plan/authors_gap_preopen.py` (sha256 prefix 665520d298c83724, self-test 5/5). Builds on row 519 (`docs/AUTHORS_GAP_REVERSAL_PREREG_20261214.md`), whose own functions it imports (hr-022).

The user, 2026-12-14 about 09:00 ET: "You can fire at 930 if you want. You can fire before 930 if that improves results ... if the pattern is there that you look for at 930 but exist before 930, you can just watch for it and see if that improves your results, or if it's just a 930 thing, then just wire that."

## 1. The question

Row 519 found most of the gain in 09:30-09:35. If the stretched price already exists before the open (NQ trades all night), entering a few minutes earlier might catch more of the give-back, or might catch a pre-open run that keeps going into the open.

## 2. What is compared (entry-price-only control, hr-042)

For an entry time T: the gap is measured with the close of the bar that starts at T - 1 minute (known at T, cv-118) against the prior 16:00 close (same contract). The signal is row 519's T3 (NQ, |gap points| / ADR20 above its trailing 250-session 95th percentile, row 519's own cut). Side = against that gap. Entry = the open of the bar that starts at T; exit unchanged (the 10:00 price).

Counted per T, on the days the T-signal fires: **the improvement = side x (09:30 open - T open) x 2 dollars**, i.e. the early trade minus the 09:30 trade with the same side and the same exit. Positive = entering early is better.

## 3. Counted

Three one-sided tests (mean improvement > 0), T = 09:15, 09:25, 09:29, NQ on 1 MNQ, Newey-West, Holm 0.10. An entry is BETTER if Holm p <= 0.10, mean > 0 and both halves (split 2021-01-01) > 0.

**Decision, fixed now:** wire the EARLIEST BETTER entry; if none is BETTER, wire 09:30 (the user's 'if it's just a 930 thing, then just wire that'). Window 2016-09-29..2025-05-16, the same sessions as row 519.

Beside, not counted: T = 09:00 and 09:20; the early trade's own net per trade and the 09:30 trade's on the same days; row 519's T1 (2% rule) at each T; ES on 1 MES.

## 4. Limits known before the look

- Same years as row 519 (in-sample for the rule itself).
- An entry before 09:30 trades the night book; NQ is liquid then, cost taken as the same one tick a side.
- 09:29 is almost the 09:30 entry; the improvement there will be small either way.

## 5. Next

The winning entry goes into the Sim1 seat build (real Sim1 orders on the user's word; never the prop account), with tests, review and a flat restart. Result appended below.

## 6. RESULT (look 1429, run 2026-12-14 09:03 ET, exit 0): NOT BETTER at any time; wire 09:30

Paired improvement, early entry minus the 09:30 entry (same side, same exit), NQ range-sized signal, dollars a trade on 1 MNQ:

| Entry | n | improvement | t | Holm | early trade net | 09:30 trade, same days |
|---|---|---|---|---|---|---|
| 09:15 | 105 | -4.24 | -1.03 | 1.00 | +21.46 | +25.70 |
| 09:25 | 116 | -7.84 | -2.31 | 1.00 | +19.73 | +27.57 |
| 09:29 | 120 | -0.12 | -0.09 | 1.00 | +27.77 | +27.89 |

Beside: 09:00 -2.45, 09:20 -7.35; the 2% rule -1.33 to -20.39 at every time; ES about zero. The gap tends to stretch further into the open, so entering early buys a worse price. **Decision as frozen: the seat enters at 09:30.** The live-realistic version (gap read on the 09:29 close, entry at the 09:30 open, out at 10:00): NQ range-sized +27.89 a trade (n 120, halves +27.61 / +27.90), NQ 2% rule +72.31 (n 66). Claim `authors_gap_preopen_20261214`.

## 7. Addendum, describe only (look 1430 or the id in `scratch/edge_plan/authors_gap_stop/result.json`): the seat's safety stop

The order path needs one working broker stop; row 519 had none. On the live-realistic book (NQ range-sized, gap read on the 09:29 close, entry at the 09:30 open, out at 10:00; 119 trades), a stop k x ADR20 (cash hours, prior 20 sessions) from the entry, walked bar by bar (cv-030 fills, +1 tick):

| Stop | Stopped | Net a trade | Worst trade |
|---|---|---|---|
| none | 0 | +30.84 | -259 |
| 0.25 x ADR20 | 53 | +12.39 | -232 |
| 0.35 x ADR20 | 36 | +10.14 | -287 |
| 0.50 x ADR20 | 18 | +16.30 | -408 |
| 0.75 x ADR20 | 5 | +29.34 | -300 |

The trade often goes against the entry first and then gives the gap back, so a tight stop throws most of the edge away. **Seat stop: 0.75 x cash-hours ADR20 from the fill** (a disaster stop: hit 5 times in 119, costs about 1.50 a trade). Not a counted test; describes the chosen protection only.

## ERRATUM (2026-12-14 10:20 ET, found by the row 529 build)

The "live-realistic" figures quoted from this result (+27.89 a trade on 120 T3 trades, +72.31 on 66 T1 trades) are the `09:29` row of `book()`. That row reads the gap on the CLOSE OF THE 09:28 BAR (09:29:00) and uses the 09:30-entry dollars on those days. The Sim1 seat reads at 09:29:50, which is the close of the 09:29 bar (`T=570`), and that rule picks 119 T3 and 67 T1 days. The two day sets differ by a handful of days, so the conclusion is unchanged. From row 529 on, the seat's own read (`T=570`) is the reference.
