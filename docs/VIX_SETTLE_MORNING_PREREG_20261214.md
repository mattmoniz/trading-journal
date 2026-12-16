# The S&P in the hour after the VIX settlement auction (register row 551)

Frozen 2026-12-14 14:30 ET, before any outcome is read. Family / claim `vix_settle_morning_20261214`. Script `scripts/edge_plan/vix_settle_morning.py`.

## Mechanism
- Monthly VIX futures and options settle on a Special Opening Quotation (SOQ), built from S&P 500 index options traded in the 09:30 opening rotation on the settlement Wednesday.
- Traders holding the expiring VIX positions, and their dealers, have to trade the S&P options at the open. The dealers' S&P hedges against those positions come off once the settlement is set (Cboe settlement rules; Griffin & Shams 2018 document the settlement-day option volume).
- Tested: does the S&P move differently in the hour after the settlement auction than on other Wednesdays?
- Row 164 found nothing for VIX expiry at day level on NQ. This tests the hour right after the auction, on ES.
- Source: `docs/DAYTIME_FORCED_CLOCKS_SCAN_20261214.md`, item 1.

## Dates
- The VIX settlement Wednesday: 30 days before the third Friday of the following month. If that Friday is not an XNYS session, use 30 days before the session before it. If the Wednesday is not an XNYS session, use the session before it.
- Control: the other XNYS Wednesdays.

## Measure (one counted test)
- y = (P[10:30] - P[09:35]) / ADR20 on ES (P = close of the bar that started a minute earlier; `clock_step.table`, New York clock; ADR20 = `gold_clock_times.adr20`).
- PICK 2016-09-12..2020-12-31, described: D = sign(mean event minus mean control).
- CHECK 2021-01-01..2025-05-16, counted: D x (mean event - mean control) > 0, one-sided Welch p <= 0.05.

## Beside (described, never counted)
- The auction itself, 09:30 -> 09:45 (opening print to SOQ resolution).
- 10:30 -> 12:00.
- NQ the same way.
- The trade in dollars per MES / MNQ.
- By year. Context splits: stress, iv (VIX), relative volume.

## Verdict, next steps
- PASS: Leads card + paper log; a seat only on the user's word.
- NOT SHOWN: parked. With row 164, VIX expiry has 2 nulls; co-025 retirement only if the MDE is <= 0.015.

## Counts (unsigned, before the look)
- Pick: 50 events / 167 other Wednesdays. Check: 52 / 176.
- sd about 0.20-0.24 ADR20. Counted MDE 0.083: a weak test that only sees a large effect. A null does not count toward co-025.

## RESULT 2026-12-14 14:30 ET (look 1472): NOT SHOWN, the side flipped
- Pick: events -0.032 below the other Wednesdays, so D = down.
- Check: events +0.045 above, so the counted D x diff is -0.045 (t -1.34, p 0.91; MDE 0.083).
- Beside: the auction 09:30 -> 09:45 +0.014; 10:30 -> 12:00 +0.041; NQ -0.012.
- Parked. 2nd VIX-expiry null (with row 164), but neither meets the co-025 MDE, so it is not retired.
