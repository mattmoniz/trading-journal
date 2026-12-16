# NQ into the 09:55 Tokyo fix on gotobi days (register row 548)

Frozen 2026-12-14 14:19 ET, before any outcome is read. Family / claim `gotobi_tokyo_fix_nq_20261214`. Script `scripts/edge_plan/gotobi_tokyo_fix.py`.

## Mechanism (primary sources)
- Japanese importers settle their dollar needs at the banks' 09:55 Tokyo reference rate. They are forced buyers of dollars on the "gotobi" settlement days: the 5th, 10th, 15th, 20th, 25th and the month-end.
- Order flow before the fix leans to buying dollars (Ito & Yamada, NBER w21518; LSEG 09:55 Tokyo fix configuration).
- We have no yen futures (6J) files, so the test runs on NQ in the same hour. It asks whether the dollar-buying hour leaves a footprint on US index futures in thin Asian trading (weaker yen, risk-on).
- The link to NQ is indirect, said honestly. This test can only show a footprint. A null does not rule out the yen effect itself.
- Slot: overnight NQ, empty. 09:00-09:55 Tokyo is 19:00-19:55 New York in winter and 20:00-20:55 in US summer (Japan has no daylight time).

## Dates
- Gotobi target days: 5, 10, 15, 20, 25, and the 30th (or the month's last calendar day if shorter).
- A target that is not a Tokyo exchange session (`exchange_calendars` XTKS) moves to the previous XTKS session. Duplicates are merged.
- Non-gotobi: every other XTKS session. This is the control.

## Measure (one counted test)
- y = (P[09:55 JST] - P[09:00 JST]) / ADR20 on NQ. P[T] is the close of the bar that started at T-1 (`clock_step.table`, Asia/Tokyo clock). ADR20 is the CME session's own (`gold_clock_times.adr20`, earlier sessions only).
- PICK 2016-09-12..2020-12-31, described: D = sign(mean y on gotobi minus mean y on non-gotobi).
- CHECK 2021-01-01..2025-05-16, counted: D x (mean_gotobi - mean_non) > 0, with a one-sided Welch p <= 0.05.
- The difference is counted, not the raw gotobi mean. Whatever NQ does every evening at this hour is taken out.

## Beside (described, never counted)
- The trade: 1 MNQ in direction D on gotobi days, 09:00 -> 09:55 JST, dollars net of $2.00.
- After the fix: 09:55 -> 11:00 JST (the documented give-back), same split.
- Month-end gotobi vs the others. The 5th/10th vs later days.
- ES the same way.
- By year. Context splits: stress, iv (VXN), relative volume.

## Verdict, next steps
- PASS: Leads card + paper log. Ask the user to load 6J (yen) bars for the direct read. A Sim1 seat only on the user's word.
- NOT SHOWN: no NQ footprint. Gotobi stays open for 6J if the user loads it (the yen is where the mechanism lives).

## Counts (unsigned, before the look)
- Pick: 295 gotobi / 727 other Tokyo sessions.
- Check: 307 / 754. sd about 0.085 ADR20. Counted MDE 0.014: strong; a null here qualifies under co-025.

## RESULT 2026-12-14 14:19 ET (look 1469): NOT SHOWN, a clean null
- Pick: +0.0008 (t 0.12), so D = up.
- Check: -0.0013 (307 vs 754 nights, t -0.23, p 0.59; MDE 0.014). ES +0.0007.
- After the fix: -0.0075. The trade: -$6 net a micro.
- No footprint of the Tokyo fix on US index futures. The yen itself (6J) is untested: no files.
