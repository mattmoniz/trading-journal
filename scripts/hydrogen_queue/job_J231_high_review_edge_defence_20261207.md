# J231 (Gemini Hydrogen High): REVIEW ONLY, before a one-time look. The trader's "how is the edge defended, with or against the larger direction, and the break out of the channel" (register row 368)

This morning's test (row 366) found that fading the 2nd, 3rd or later test of a known edge lost, and that the attackers' share of the volume did not
sort it. The trader answered:

> "at the point where it's coming back a second and third time, is it making higher lows or lower lows? How is it being defended? ... it's not going to
> be defended every day ... After the market has expanded one day, you should probably expect it to expand a little bit more either up or down. So trying
> to play defended values against the larger market direction, the four-hour chart or the one-day chart ... doesn't make sense ... maybe even consider
> getting in at the break of the new level. So if a certain level is being supported, but it's kind of in a channel, once it breaks to the upside of that
> channel, it's probably gonna run. So hopping on right as it breaks, if it's possible to tell at that moment if there's a jolt of some kind that's
> bigger than the previous two or three jolts in that channel ... the third or fourth time that the volume has greatly increased or ... the delta
> cumulative tick has sort of increased gradually to one direction"

It has been turned into exact rules and THREE counted tests. The look at outcomes has NOT been run. Your job: find anything that would make the result
wrong, unfair to the idea, or unfairly easy, BEFORE it is run. You are also the trade thinker here: say where a veteran would read this differently.

Rules for you: read only; do not run anything that reads market outcomes; no database; do not open any file under `scratch/` (your own report is the
only file you write there); do not open any forward-test result; no edits to the repository; no sub-agents. Report at most 900 words.

Read these files, nothing else is needed:
- `docs/TPO_VALUE_EDGE_PREREG_20261207.md` section 14 (the plan, frozen) and section 12.10 (what row 366 showed)
- `scripts/edge_plan/edge_defence.py` (the code, about 410 lines)
- `scripts/edge_plan/edge_retest.py` (only `tests`, `find_all`, `uniq`, `thirds`, `score`, `audit_frame`, `desc`) and `scripts/edge_plan/screen_lib.py` (only `summary`, `diff_boot`)

Answer each question in at most 110 words. Cite function names and line numbers. Say "None found" when that is the answer.

1. **Higher low / lower low** (`visit_low`, `add_readings`): the lowest tick of a later test (poke bar through reclaim bar) against the lowest tick of
   the previous numbered test of the same edge that day. Is that a fair computable reading of "is it making higher lows or lower lows"? Is anything in it
   not yet known when the entry bar opens? Would a veteran compare something else (all lows so far, the swing lows between tests) and would that make the
   test unfairly EASY?
2. **The larger direction** (`day_context`, `context_table`): sign of yesterday's cash close minus the cash close 5 sessions before it; a floor defence
   after an up reading is WITH. The trader named the 4-hour, 12-hour and daily charts. Is one horizon of 5 daily closes a fair single reading? Is the
   "each side's own mean taken out" step in `stats` (`g_side`) a sound way to keep the market's drift out of the with / against gap? Any lookahead in
   `day_context` or `rolling_third` (off-by-one on the day index)?
3. **The channel break** (`channel_break`, `find_breaks`): after 2 held tests, the first minute that closes above every high since the first test's
   reclaim bar, while no poke has been left unreclaimed for 30 minutes; a minute that belongs to a poke is never the break bar; entry at the next
   minute's open. Is that a fair reading of "once it breaks to the upside of that channel"? Note there is no cap on how far the channel top is from the
   edge (described by height). Any path where the break bar, the count of tests `n`, or the top uses a bar at or after the entry?
4. **The read-outs at the break** (`tick_readings`, `add_ticks`): jolt = the break bar's open-to-close move bigger than every earlier minute's in the
   channel (and a 30-second form on trades); cumulative delta = aggressor contracts with the break minus against over all, through the channel; volume
   surge = the break minute's contracts over the channel's contracts a minute. They are described only (324 jolt cases are too few for a verdict). Fair
   readings of the trader's words? Does any of them read a trade at or after the entry bar's open?
5. **Selection and the no-skill check**: channel breaks exist only on days when the edge held twice and price then made a new high. Can that
   conditioning alone push the result away from zero with no real effect? The measured answer is the random-walk check in section 14.9; say whether it
   covers the concern.
6. **Statistics** (`_arm`, `_gap`, `stats`): do Q1, Q2, Q3, the x8 family step and the verdict words match section 14.5? Is `diff_boot` used with the
   right order of arguments for a one-sided "a minus b above zero"? Is anything double counted (the same entry bar on two kinds of edge; a test and a
   break on the same day)?
7. **The second method** (`_break_second`, `_context_second`, `_ticks_second`, the raw-bar check inside `add_readings`): independent enough to catch an
   error? Name any rule both methods could share by mistake.
8. **Crashes after the look is logged** (`run` from `L.log_look` onward, `_score`, `adverse`, `stats`, `_desc`, `_eras`, `show`): any path that can fail
   on real data (empty groups, NaN readings in a boolean mask, a group under 20, None in halves, a column lost by the parquet round trip)?

Finish with exactly one line: `ROW 368: SAFE TO SPEND` or `ROW 368: DO NOT SPEND`, then (if any) a numbered list of REQUIRED fixes, then optional ones.
Write the report to `scratch/hydrogen_queue_reports/J231.md`.
