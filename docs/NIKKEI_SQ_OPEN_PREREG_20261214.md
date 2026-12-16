# NQ over the Tokyo opening auction on Nikkei 225 SQ days (register row 549)

Frozen 2026-12-14, before any outcome is read. Family / claim `nikkei_sq_open_20261214`. Script `scripts/edge_plan/nikkei_sq_open.py`. Scan item 2 of `docs/OVERNIGHT_FORCED_CLOCKS_SCAN_20261214.md`.

## Mechanism (primary source)
- JPX Nikkei 225 futures page (https://www.jpx.co.jp/english/derivatives/products/domestic/225futures/01.html, read 2026-12-14): last trading day = the business day preceding the second Friday of the contract month (second Friday a non-business day: the preceding business day). SQ day = the business day following the last trading day. The SQ is calculated from the opening prices of the 225 stocks on SQ day.
- Holders of expiring futures / options and index arbitrageurs unwind into the 09:00 Tokyo opening auction. Forced flow, written rule.
- No Nikkei futures files here, so the test runs on NQ at the same clock: does the auction leave a footprint on US index futures in thin Asian trading? A null does not rule out the Nikkei itself.
- Slot: overnight NQ, empty. 09:00 JST = 19:00 ET winter / 20:00 ET US summer (Japan has no daylight time).

## Dates
- SQ day = the XTKS session after the last trading day, where last trading day = the XTKS session before the second Friday (if the second Friday is not an XTKS session, before the XTKS session preceding it). Normal month: the second Friday. Second Friday a holiday: the Thursday before it. Reading of the holiday clause is ambiguous in the JPX text; this is the literal one, flagged.
- Control: every other XTKS Friday (SQ days removed).
- Sessions with no CME session / ADR (Good Friday SQs, 2017-04-14 and 2020-04-10) drop out of both sets.

## Measure (one counted test)
- y = (P[09:30 JST] - P[09:00 JST]) / ADR20 on NQ. P[T] is the close of the bar that started at T-1 (`clock_step.table`, Asia/Tokyo clock). ADR20 is `gold_clock_times.adr20`, earlier sessions only.
- PICK 2016-09-12..2020-12-31, described: D = sign(mean y on SQ days minus mean y on other Fridays).
- CHECK 2021-01-01..2025-05-16, counted: D x (mean_SQ - mean_control) > 0 with a one-sided Welch p <= 0.05. One test.
- The difference is counted, not the raw SQ mean: whatever NQ does at this clock on every Friday is taken out.

## Beside (described, never counted)
- The trade: 1 MNQ in direction D on SQ days, 09:00 -> 09:30 JST, dollars net of $2.00.
- Quarterly SQ (Mar / Jun / Sep / Dec) vs the other months.
- 09:30 -> 11:00 JST, same split. ES the same way. By year. Context splits: stress, iv (VXN), relative volume.

## Verdict, next steps
- PASS: Leads card + paper log; ask the user for Nikkei futures (NK / NIY) bars for the direct read; a Sim1 seat only on the user's word.
- NOT SHOWN: no NQ footprint; the Nikkei itself stays untested.
- MDE (from counts below) decides whether a null counts under co-025.

## Counts (unsigned, before the look)
- Pick: 49 SQ days / 158 other Fridays. Check: 53 / 162. sd about 0.064 ADR20 (check). Counted MDE (80% power, one-sided 0.05) = 0.025 ADR20 (pick 0.027). Median NQ ADR20 in the check window 274 points, so MDE is about 7 points: a weak null by co-025's 0.015 bar.
- Quarterly SQ: 17 in each window.

## RESULT 2026-12-14 14:23 ET (look 1470): NOT SHOWN
- Pick: +0.0138 (t 1.25), so D = up. Check: +0.0006 (53 vs 162, p 0.48; MDE 0.025).
- Quarterly SQ +0.005 vs others -0.014. ES -0.0025.
- No footprint on US index futures. Parked.
