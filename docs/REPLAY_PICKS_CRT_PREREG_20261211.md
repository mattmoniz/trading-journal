# Your eye vs matched passes: a permutation test of the user's blind replay picks (row 455): pre-registration

- Family / claim: `replay_picks_crt_20261211`.
- Scorer: `scripts/tape_state/replay_picks_crt.py`.
- Page: `scratch/tape_state/replay_picker/` (built by `scripts/tape_state/export_replay_picker.py`).
- Frozen 2026-12-11 08:45 ET, before any pick exists.

## Why
- The mechanical versions of the user's tug-of-war read are retired (rows 446 + 447, co-025).
- Row 453 showed the break side is partly predictable but not money.
- Both Gemini reviews (J290, J291) said the untested thing is the user's OWN selection: 1-3 fights a day, read from the book and the tape, at levels.
- This tests that directly. Do the user's picks beat what the same structure would have earned at moments they passed over, on the same day?

## The data the user makes
- **The page:**
  - TapeLens 500-volume bars on the book days 2026-07-24..12-09, in shuffled order;
  - opaque day ids, prices shifted by a secret per-day constant;
  - bars revealed one at a time, so no future bar is drawn or used for scaling.
- **A PICK** = side + stop price at the last visible bar, plus optional chips. A PASS = "I see a fight but pass".
- A pick is locked once the next bar is revealed.
- Stored in the artifact's db. Exported to `scratch/tape_state/replay_picker/picks.json` by Claude.

## Outcome of a pick (ticks, `tick_fight.walk_ticks`, reused)
- Entry = the first NQ trade >= 250 ms after the end of the pick's bar, +1 tick against us.
- Stop = the user's stop (real price = disguised + the day's offset). Target = 1:1 from the entry.
- Out after 90 minutes or at the session cut (`tug_of_war.cut_sec`).
- MNQ $2/pt, $2 round trip.
- A pick whose entry is already at or beyond its stop is void (counted and reported).

## Matched passes (the comparison set), per pick
- Every other 500-volume bar end of the SAME day, the SAME session (RTH / Globex), and within 90 minutes of the pick.
- Excluded: bars within 5 minutes of any of the user's picks or passes that day.
- Each gets the SAME side and the SAME stop distance in points, scored the same way.
- **Primary statistic:** S = the mean over picks of (pick net $ - the mean net $ of its matched passes).

## Tests (one read)
1. **Timing skill (primary).**
   - A conditional randomization test: B = 10,000 draws.
   - In each draw, every pick is replaced by one of its own matched passes, uniformly at random. p = (1 + #{S_draw >= S}) / (B + 1).
2. **Side skill.** The pick vs the same entry with the opposite side, same distance (placebo), paired: mean difference, day-clustered t.
3. **Money.** The mean pick net $ with a day-blocked CI (`validate.block_ci`, mean_block = 1).

**PASS:** p_CRT <= 0.05 AND the mean pick net $ > 0 AND the side test's mean > 0 with t >= 2.
- A PASS means the user's eye beats matched timing and side on these days. Next: an inverse model (an L1 logistic of picks vs passes on the causal row 453 / TapeLens features) to name the cues; then a forward check on live days.

**FAIL:** p_CRT > 0.15 or mean net <= 0 with at least 80 picks.
- That is one powered null for "the user's eye on replayed book days". Stop building mechanical triggers from this read.
- In between: report as a lean, with the number of picks.

## When the read happens
- ONE read, logged as a look, when the user has made >= 60 picks or says they are done, whichever is first. With fewer than 30 picks, report counts only.
- Before the read, only counts (picks, passes, days touched) are shown.
- **Power:** pick-minus-pass differences with sd about $45 (row 453 trade sd $46). With 60 / 80 picks, the minimum detectable effect is about 2.8 x 45 / sqrt(n), so $16 / $14 a trade.

## Known limits
- The days are 2026-07-24..12-09: the user watched some live. The shuffling, opaque ids and price shift reduce recall but do not remove it.
- Recall would inflate picks. A recall check: picks on days the user marks "I remember this day" are reported separately.
- The target fill is a touch (`walk_ticks`), slightly generous; the passes get the same rule.
- The stop distance is the user's own, so the passes inherit their risk choice.

## Amendment log
- (none)
