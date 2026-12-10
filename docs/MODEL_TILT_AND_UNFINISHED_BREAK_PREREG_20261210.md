# Two inputs for the proven trades: a 4-hour-model size tilt, and break-and-run longs through an unfinished high (register row 436)

**FROZEN 2026-12-10 07:25 ET, before any code exists and before any outcome of this question is read.** Family / claim `model_tilt_unfinished_break_20261210`. Script (to be built): `scripts/edge_plan/tilt_unfinished_break.py`.

## Where this comes from

The user, 2026-12-10, after rows 429 / 432 / 435 were NOT SHOWN: the price-only models were not successful on their own, but some cells had positive expectancy; could they be inputs or gates for the live setups? Claude's answer: as a block they would mostly throw away trades at random; as a size nudge (no trade lost) or where a mechanism lines up with an existing trade, one cheap test is worth it. The user: "Im interested in both these". Claude's stated prior: about 1 in 4 that a real effect shows at this power.

## Population (both tests use the research replays the live trades were built from; nothing live is read)

- **Break and run:** the row 322 / 323 replay as row 430 Part G loads it (`squeeze_flip_cvd.g_build` / `g_run`: `globex_break_run.trades`, cells ON_BO and IB_BO, cash hours, its own entries, stops, targets and exits; replay check against the saved runs must be equal).
- **Strong open:** the opening-half-hour replay as row 430 Part G loads it (`opening_half_hour_vault.rule_events`, rule IN_BEFORE, fifth-bar trades).
- 1 MNQ, $2 a point, $4 a round trip ($7 stress). Nothing after 2020-12-31 is read.

## Test 1, TILT_4H: add a contract when the 4-hour model agrees

- **Model (fixed now):** row 429 learner B (the small sequence net), 4h cell, the tracking tournament's T5 design. For each test year Y in 2017, 2018, 2019, 2020 the fold-Y model (trained and calibrated on data before Y, row 429's own `run_fold` with the bug-fixed cache) gives a calibrated direction for every 4h bar of year Y. Out of sample by construction: a trade in year Y is read only by the fold-Y model.
- **Agreement (causal, cv-118):** the model's direction on the LAST 4h bar that CLOSED at or before the trade's entry time (same research bar stamps as row 429), equal to the trade's side. No confidence threshold (the top-5% fires are about one a week, far too rare to tilt on). A trade with no closed 4h bar in the model's test year is excluded and counted.
- **Window:** trades entered 2017-01-01..2020-12-31.
- **Counted statistic:** mean net a trade of the AGREE trades minus mean net of the DISAGREE trades, break and run and strong open pooled, one-sided (agree higher), day-block bootstrap (`validate.py` kit, the repo's `diff_stats` form). Why this and not "tilted P&L minus flat P&L": adding a contract to any subset of trades that already make money looks good; the fair question is whether the model picks BETTER trades than a random subset of the same size.
- **Reported, not counted:** each setup on its own; the agree share (if it is outside 25%-75% of trades, say so); the same test with row 429 learner A 4h and row 432's 4h NQ tree (other models, explore colour only); the tilt's own dollars (1 contract always, 2 when the model agrees) against 1 contract always; and its eval fit: worst end-of-day trailing drawdown against Lucid's $2,000 trailing limit, by year (row 347's loss-room frame).

## Test 2, BRK_UNF: break-and-run longs through an unfinished high

- **Mechanism (footprint):** a high whose top price traded on both bid and ask is an auction that did not run out of buyers; a break through it should run more often than a break through a one-sided ("finished") high. Row 435's reported-only line (RTH unfinished highs revisited 1.5 points more often, p about 0.05, both halves positive) is the reason for asking; it is a post-look subgroup, so this test is the honest check.
- **Population:** break-and-run LONG trades (upside breaks of the ON or IB range) 2016-10-03..2020-12-31.
- **Label (causal):** the range high's bar = the LAST 500-volume bar before the break bar, on the range's own span (ON = the overnight range bars, IB = the initial-balance bars), whose high equals the range high (within half a tick). UNFINISHED if bid volume > 0 and ask volume > 0 at that bar's high (row 435's cached `bar_extremes.parquet`, same extraction); else FINISHED. A trade whose range high cannot be matched to a 500V bar is excluded and counted (must be under 2%, else refused before the look).
- **Counted statistic:** mean net a trade UNFINISHED minus FINISHED, one-sided (unfinished higher), day-block bootstrap.
- **Reported, not counted:** ON and IB separately; break-and-run SHORTS through an unfinished low (the mirror; row 435 showed nothing for lows); the threshold-5 label (both sides at least 5 contracts).

## Verdict (written now)

Holm over the 2 counted tests at family alpha 0.10. A test PASSES when its Holm p < 0.10 AND the difference is positive in both halves of its window (split at the middle trading day) AND the favoured arm itself is positive after $4.
- **TILT_4H passes:** a paper shadow tilt on the tracking tournament board (no live size change); a live change needs the user's go and a row 347 loss-room check. A 2021-2025 confirmation needs the models retrained on later years, which needs the user's go first.
- **BRK_UNF passes:** a paper flag on live break-and-run longs (unfinished / finished logged at each fire), judged forward; a 2021-2025 confirmation look needs the user's go.
- **Otherwise NOT SHOWN,** stating which part failed. Under co-025 a powered null parks the idea.

## Power (printed by the outcome-free `dry` stage before the look)

`dry` prints, per test, the arm sizes, trading days, the agree / unfinished shares, and the smallest detectable difference at 80% power (one-sided 0.05), using each trade's stop distance in dollars as the per-trade spread (an outcome-free proxy; the realised spread can only be read after the look). Claude's rough estimate now: Test 1 about 1,400 trades split near half and half, detectable difference about $9 a trade; Test 2 a few hundred longs with perhaps one in six unfinished, detectable difference about $20 a trade. A test whose detectable difference is above $15 a trade is labelled UNDERPOWERED, and a null there is not evidence against the idea.

## Next steps (co-022)

As in the verdict; a failure autopsy names the arm sizes, the difference and its interval.

## Addendum 1 (frozen 2026-12-10 07:33 ET, after the outcome-free dry run, before the look)

Built by Gemini (J283) as `scripts/edge_plan/tilt_unfinished_break.py`; audited by Claude (selftest 10/10 rerun; replay check equal 1,980 / 446; fold-2020 model reproduces row 429: tau 0.4809, 43 fires). No outcome was read. Two changes by Claude, both before any look:

- **Range-high bar cutoff:** the matched 500V bar must close by the break bar's CLOSE (was: its open). The entry comes after that close, so the label is still known before entry. With the old cutoff 22 breaks whose high was made inside the break minute were unmatched (2.26%, over the 2% refusal); now 15 of 1,108 (1.35%).
- **Power proxy (Claude's error in the prereg):** break and run risks 0.25 D to make D, so a trade's spread is about the binary-geometry SD sqrt(p(1-p)) x (stop + target) at p = 0.2, i.e. 2 x the stop, not the stop. Factor 2 applied to every trade (strong open included, an assumption).
- **Dry counts:** TILT_4H 2,304 trades 2017-2020 (break and run 1,870, strong open 434), agree share 47.7% (43.9%-49.6% by year), detectable difference $11.32 a trade: POWERED. BRK_UNF 1,093 longs, unfinished 183 (16.7%; 2020 only 9.4%), detectable $17.53: UNDERPOWERED (a null is not evidence against the idea).
- **Builder's call accepted:** a 500V bar counts for a range if it overlaps the range's span (it may start inside and close just across the boundary).

## Addendum 2 (07:34 ET, during the look, no result seen)

The first `run` (look 1181) crashed inside the reported-only alternative-model check, after the look was logged and before any result was printed or written: the builder's code for row 432's 4h tree called `context_model` names that do not exist. That reported-only line is dropped (not rebuilt); learner A's 4h line stays. The run is repeated under the same pending look 1181; nothing counted changes.

## Addendum 3 (frozen 2026-12-10 07:40 ET, after the look, the user: "Let's wire these in. Let's go, kid"): the forward paper flag for BRK_UNF

BRK_UNF was underpowered with the right sign in both halves, so it gets the free next step: a forward paper flag. TILT_4H is parked and gets nothing.

- **What is logged:** every break-and-run paper trade of break_run_forward's own book (the same replay rules as the research) in completed cash sessions from 2026-12-11 on, longs and shorts: date, range (ON / IB), side, entry time, the range extreme, the matched 500V bar, UNFINISHED / FINISHED / UNMATCHED, the threshold-5 label. The label is computed from that day's tick file with the same extraction (`footprint_unfinished.extract_bar_extremes`) and the same match rule (addendum 1), using only ticks before the entry.
- **Paper only.** No order, no Sim1 change, no gate, no size change. Break and run is a blind stream, so the board shows counts only (unfinished / finished by side), never dollars, until the read.
- **The read (one, written now):** when 40 UNFINISHED longs are logged or after 52 weeks, whichever comes first. Test: unfinished longs' mean net minus finished longs' mean net, one-sided, day-block bootstrap; a pass needs p < 0.10 and the unfinished arm positive after $4. Reported beside it, not counted: the pooled history (2016-10..2020-12) plus forward difference, and the shorts. Expected pace: about 0.8 unfinished longs a week, so the read is likely at 52 weeks with about 40; at that size only a large effect can show, and the log is evidence-gathering, not a quick verdict.
- **Next steps (co-022):** pass -> the user decides on a paper size tilt or a gate for break-and-run longs (with the row 347 loss-room check); fail -> parked (co-025, with history); the 2021-2025 history look stays available on the user's go at any time.
