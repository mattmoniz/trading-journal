# The first evening break on NQ, traded against and held to 09:30 (register row 512)

FROZEN 2026-12-14 01:58 ET, before the untouched years are opened (drafted 01:54; the Gemini Hydrogen design critique and the Sonnet code review are folded in, section 8).
Family / claim `night_first_break_20261214`. Script `scripts/edge_plan/noise_band_night_first_break.py` (stage `confirm`, added after the freeze).

## 1. Where this came from
- Row 511 (the trend rule on the NQ night session) read NOT SHOWN on both sides. One of its controls showed that the FIRST break of the night is undone by the morning (p 0.001). The described read of that lead (look 1410, `docs/NOISE_BAND_NIGHT_PREREG_20261214.md` sections 9 and 9a) met its reading rule, fixed beforehand: so it becomes this rule, run once on years it has never seen.
- Why it matters for the challenge: one trade a night, flat by 09:30, before any day seat starts. Its money comes at other hours than the trend seat's.

## 2. Who would be trading (the mechanism, said honestly)
- After the 17:00 to 18:00 break the book is at its thinnest. A push in the first hours of the evening is made on little size and is often undone when Asia, then Europe, then the US pre-market bring size back. The reversal showed on both sides against the night's own drift.
- No named party is forced to trade here at a known time. That is weaker ground than the close rule's or the expiry trades' and is said plainly; it is why the rule gets ONE run on untouched years before anything else.
- On the long side the night's upward drift of those years is added to the reversal; on the short side it cancels it. So the long side may be partly "NQ rose at night in 2016 to 2021", and the test has to stand in 2022, a falling year.

## 3. The rule, frozen from the discovery years (2016-09 to 2021-12)
- **Session and band:** row 511's, unchanged (`noise_band_night.py`): night = 18:00 to 09:30 New York; a check every half hour from 18:30 to 09:00; the band around the 18:00 open and the last daytime close, widened by the usual move at that time of night over the last 14 nights; minute floor 0.90 of the 930 minutes.
- **Entry:** at the FIRST check of the night where the price is outside the band, trade AGAINST the break at the open of that check's bar: below the band -> buy one MNQ; above the band -> sell one MNQ. One trade a night; nothing after it. If that minute has no bar (no real fill), the night is not traded.
- **Exit:** the close of the 09:29 bar, or the stop.
- **Stop:** 1.00 of the night's 20-night range from the fill (the reading rule's pick), resting from the fill; a bar that opens beyond it fills at that open; every stopped exit pays one extra tick (0.25 point). The range is the mean high-to-low of the usable nights among the 20 nights before (at least 15 needed), so it is known before the entry. Every traded night must have one (the script stops if not).
- **Cost:** 3.00 dollars a round trip (1.5 points; assumed, as rows 506 and 511); 4 and 6 shown.
- **Years:** trade dates 2022-01-01 to 2025-05-16 (bars from 2021-10-01 only to warm up the band and the range). Nothing after 2025-05-16 is read.

## 4. Counted tests: 2, each one-sided, Holm at 0.10
- **(a) Both directions** (the rule as the reading rule left it): mean dollars a night after costs over all tested nights, above zero.
- **(b) The long side only** (buy after a down break; the up breaks are not traded): the same measure. Registered because the discovery read showed the short side earns nothing; charged as a second test.
- All numbers of both tests are taken WITH the stop.
- **CONFIRMED** (per test): mean above zero, Holm p at or under 0.10, above zero at 6 dollars, both halves of the window above zero (split at 2023-09-01), AND two guards against "NQ just rose at night":
  - the reversal gap (the night's move from the entry to 09:30 after a down break, minus the same after an up break, no stop) above zero in both halves;
  - the test's own placebo at or under 0.10: for (a), the same nights with the sides shuffled across nights, each side with its own stop; for (b), a long with the same stop on a random set of traded nights of the same size.
  - A test that meets the first four but fails a guard reads LEAN at most.
- **LEAN:** mean above zero, raw one-sided p at or under 0.20, both halves above zero. Otherwise **NOT CONFIRMED**.

## 5. Shown beside, counted 0
- A long at every first break whichever way it broke, with the same stop (what plain night drift would have paid on the same nights and fills).
- By year (2022 is the falling year: it is the one to look at); each direction apart; the plain move from the same entry to 09:30 on all traded nights (the drift) and the gap "rise after a down break minus rise after an up break"; without the largest 1% of nights each way; no stop / 0.50 / 0.75; the measure as a share of the night's range; the share of fills that fall back to the last traded price; ES on 1 MES.
- For the challenge, only if a test reads CONFIRMED or LEAN: the night-by-night link with the trend seat's saved paper days and the two-seat evaluation race (planning arithmetic, its own ledger line).

## 6. Power and the odds, said before the look
- About 850 nights. The discovery spread of a night was 126 dollars at an NQ near 8,500; the index and its night range were about twice that in 2022 to 2025, so the spread is likely near 250 dollars a night and the test would find about 18 dollars a night 4 times in 5 (to be replaced by the counted figure from the outcome-free counts stage before the run).
- If the effect kept its discovery size as a share of the range it would be about 12 to 14 dollars a night: the test would confirm that roughly 1 time in 2. A real but smaller effect will most likely read LEAN or NOT CONFIRMED.
- **Counted, 2026-12-14 01:59 ET, no signed outcome read** (`first_break_confirm_counts.json`; script sha256 5aaab8b6343e7396): 847 nights (2022-01-03 to 2025-05-16), 750 traded (366 buys after a down break, 384 sells after an up break), 0 dropped for a missing entry bar. Spread of a night: 195.7 dollars for (a), 131.7 for (b); the tests find 16.75 and 11.27 dollars a night 4 times in 5. The night's range is typically 160.9 points here against 73 in discovery, so an effect that kept its size as a share of the range would be about 13 to 15 dollars a night on (a) and about 19 on (b): (b) would be seen most of the time, (a) about 2 times in 3.
- Claude's odds: CONFIRMED on at least one test about 20 in 100; LEAN about 25; NOT CONFIRMED about 55.

## 7. What each outcome leads to
- **CONFIRMED:** Leads card and a nightly paper log the same session; the two-seat race; a Sim1 night-seat design (the app has no night seat yet; orders only on the user's word). The held-back months after 2025-05-16 stay closed without the user's go.
- **LEAN:** Leads card and the nightly paper log (the user's standing rule: save every positive setup); no seat design until the paper log has 60 nights.
- **NOT CONFIRMED:** parked with the by-year table; the discovery result stays on file as "there in 2016 to 2021, not shown after". Not retired on one read (co-025).

## 8. Critique and code review before the freeze, and what was done with them
- **Gemini Hydrogen (medium), design critique** (`scratch/antigravity_response_20261214_0156_night_first_break_critique.md`; the first two parts of its answer, on the window and on the choice of tests, were lost to a write collision and are not relied on): FREEZE AFTER EDITS. Taken: the reversal-gap guard on CONFIRMED; a same-stop placebo for each test and the "long at every first break with the same stop" line; all counted numbers taken with the stop; every traded night must have a range. Its checks of the stop walk and of the range found no lookahead.
- **Sonnet (medium), review-only pass of the script** (no file changed, no data stage run): no bug that makes a number wrong. Taken into the script before the confirm stage was written: the first entry is taken as a whole row; a night whose entry minute has no bar is not traded; a stopped exit pays one extra tick; the confirm stage has its own window, ledger line and output files; the second-route check stops the run if any compared price differs. Left as known limits: a night counts only if at least 0.90 of its minutes have a bar, which is only known at the end of the night (1.6% of nights fail it); the drift line is over traded nights, not all nights.
- **Claude's own view of the window:** the years 2022 to 2025-05 were read at night once before, for a long at fixed hours (row 506), which is a different rule; its by-year table showed that hour flat to negative in those years. Nothing about the first evening break in those years has been seen.

## 9. Result (post-freeze; nothing above was changed)
Look 1412, 2026-12-14 02:00 ET (`scratch/edge_plan/noise_band_night/first_break_confirm.json`; script sha256 5aaab8b6343e7396; self-test 17 of 17). NQ nights 2022-01-03 to 2025-05-16: 847 tested, 750 traded (366 buys after a down break, 384 sells after an up break). The fills and the 09:29 prices re-read straight from the bar file agree on 750 of 750.

**NOT CONFIRMED on both tests. The reversal found on 2016 to 2021 is not there on 2022 to 2025; it turned around.**
- **(a) Both directions:** -9.22 dollars a night after costs (t -1.38), halves +6.01 / -24.12, placebo p 0.87. By year: 2022 +3,325; 2023 -1,616; 2024 -5,598; 2025 to May -3,919.
- **(b) Long side only:** -4.77 dollars a night (t -1.09), halves -1.30 / -8.16, placebo p 0.91. By year: +64; -1,263; -1,193; -1,646.
- **The guard that was built for this:** the reversal gap is +6.85 points in the first half and -32.73 in the second. After a down break the night went on DOWN (-5.72 points to 09:30); after an up break it went on UP (+7.28). On 2016 to 2021 it was the other way round (+10.77 / -1.61).
- A long at every first break with the same stop: -0.31 dollars a night (the night's drift from those fills was about zero here: +0.93 points). Without the largest 1% of nights each way: -10.37. Other stops, (a) / (b): none -14.20 / -6.24; 0.50 -11.68 / -8.96; 0.75 -10.88 / -7.88.
- ES on 1 MES (counted 0): -15.49 and -8.44 a night, negative every year.
- Against the odds said before: NOT CONFIRMED was given about 55 in 100.

**After the fact, described only (look 1413; the same fills with the side turned, stop 1.00):** trading WITH the first break made +6.34 dollars a night over the whole window (t 0.90: not shown): 2022 -13.73, 2023 -0.48, 2024 +28.41 (t 1.93), 2025 to May +19.29. So the first evening break has tended to carry on since 2024 and reversed before 2022. A sign that changes with the period is not a rule; it is recorded with its dates and nothing is traded or logged on it.

**Next step:** PARKED (one pre-registered non-confirmation; not retired, co-025). No Leads card entry and no paper log: it read neither CONFIRMED nor LEAN. A reopening would need a named reason for the change of sign around 2023 (for example a new group of night traders) written down first, and data it has not seen: the months after 2025-05-16 only on the user's go.

