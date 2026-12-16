# Context pass: do stress, implied volatility and relative volume change today's three clock trades? (register row 529)

**Frozen 2026-12-14 10:20 ET, before any signed outcome of these splits.** Family / claim `context_pass_20261214`. Script `scripts/edge_plan/context_pass.py` (sha256 prefix a79d0ae71da6bc01, self-test 17/17; built by a Sonnet worker, audited by Claude). Ask: the user 2026-12-14, "I hope you're not just blindly checking price" (implied vol, the one-day forecast, VIX9D, relative volume), and "Then do it" to the smaller pass on the three trades with a real raw move.

## 1. Trades (each from its own script, hr-022)

- **GAP:** NQ gap reversal, the seat's own read. The gap is read on the 09:29 bar close (`book(T=570)`); entry at the 09:30 open, exit at the 09:59 close, 1 MNQ. T3 (119) and T1 (67) pooled by day: 147 trades. (Row 521's 120 / 66 read one bar earlier; erratum in its prereg.)
- **ZN:** ZN short into the 13:00 Treasury auction (row 528 INTO), a tenth of a ZN: 272 trades.
- **SGE:** COMEX gold against the push into the Shanghai morning auction (row 527 AM), 1 MGC: 563 trades.

## 2. Contexts (0 / 1, known before the entry)

- **stress:** VIX9D / VIX at the last close before the entry, above its trailing 250-close median.
- **iv_level:** the implied-vol level at that close (VXN for GAP, VIX for ZN and SGE), above its trailing median.
- **rel_volume:** volume in the window before the signal (GAP 09:00-09:29, ZN 09:00-09:59, SGE the 15 minutes before the auction) above the same window's median over the previous 20 sessions.

The one-day forecast (VIX1D) only starts in 2022-05. It is recorded on the forward logs, not tested here.

## 3. Counted

- **Nine tests (3 trades × 3 contexts):** the high-minus-low mean net $ a trade, Welch t, two-sided normal p, Holm 0.10.
- **SURVIVES:** Holm <= 0.10 and the same sign of the difference in both halves (split 2021-01-01).
- Else NOT SHOWN.

**This is a new EXPLORE look on windows already read.** A surviving split is a LEAD for fresh data (forward logs split by that context; the gap seat's event row records the context). It never changes a seat on its own.

**Already seen, disclosed:** the ZN stress split was printed, described only, in row 528's result (-1.10 vs -4.37 a trade). That one test is therefore not blind.

## 4. Unsigned counts (counts.json)

| Trade | n | sd a trade | stress high / low | iv_level high / low | rel_volume high / low | detectable difference (80%) |
|---|---|---|---|---|---|---|
| GAP | 147 | $152.6 | 106 / 41 | 95 / 52 | 127 / 20 | $66-91 |
| ZN | 272 | $18.4 | 150 / 122 | 123 / 149 | 152 / 118 | $5.6 |
| SGE | 563 | $31.7 | 323 / 240 | 331 / 232 | 406 / 157 | $6.7-7.4 |

**Power is weak for GAP:** only a split worth about half of the trade's whole edge would be seen. ZN and SGE can see differences about twice their before-cost effects. Claude's odds before the look: about 1 in 10 that any split survives.

## 5. Next

- **Survivor:** a forward paper log split by that context, and the gap seat's event row gets the context column.
- **None:** the contexts stay described on the forward logs (they cost nothing to record), and the search goes back to whole setups.

## 6. RESULT (look 1440, run 2026-12-14 10:20 ET, exit 0): NONE OF THE 9 SURVIVES (every Holm p = 1.0)

| Trade | stress high / low | iv_level high / low | rel_volume high / low |
|---|---|---|---|
| GAP ($ a trade) | +31.8 / +28.4 (p 0.90) | +33.4 / +26.1 (p 0.76) | +36.8 (127) / -7.2 (20) (p 0.22) |
| ZN | -1.10 / -4.37 (p 0.13) | -2.72 / -2.44 | -3.08 / -2.30 |
| SGE | -1.26 / -1.30 | +0.13 / -3.29 (p 0.16) | -1.28 / -1.26 |

- **The useful finding is a robustness one.** The gap reversal pays in every context: high and low stress, high and low implied vol. It is not a calm-day-only or panic-day-only trade.
- The one thin hint is the gap on LOW pre-open volume: 20 days, -7.2 a trade, negative only from 2021. It is too thin to act on. The forward log should record pre-open relative volume.
- ZN on stressed days and gold on high-implied-vol days stay below their costs in both groups.
- **Autopsy:** these three contexts do not separate winners from losers in these trades at this sample size. The contexts stay described on the forward logs. Null 1 for the context idea on these trades (co-025).
