# J233 (Gemini Hydrogen High): REVIEW ONLY, before a one-time look. Single prints as a zone defended the same day, and the range beside them (register row 369)

The trader's idea (their words are quoted in the plan, section 1): on a 4-hour chart a bar "breaks away" and leaves a gap, a single print; "very
often on that day the single print is going to be defended"; and this morning rallies up to the bottom of that gap "have been forced down. Those would
also be good places to short from. Because not only is it the top part of a range, an arbitrary range, it now has a single print above it and it's been
defended to a three times".

It has been turned into exact causal rules on one-minute bars, all hours, and TWO counted tests: P1 (fade tests of the zone's own edge) and P2 (fade
tests of the standing top of the range that forms under the zone, the trader's own example; section 3 of the plan walks through it). The look at
outcomes has NOT been run. Your job: find anything that would make the result wrong, unfair to the idea, or unfairly easy, BEFORE it is run. You are
also the trade thinker: say where a veteran would read this situation differently AT THE MOMENT OF THE TRADE.

Rules for you: read only; do not run anything that reads market outcomes; no database; do not open any file under `scratch/` (your own report is the
only file you write there); do not open any forward-test result; no edits to the repository; no sub-agents. Report at most 900 words.

Read these files, nothing else is needed:
- `docs/SINGLE_PRINT_PREREG_20261207.md` (the plan, frozen)
- `scripts/edge_plan/single_print.py` (the code, about 270 lines)
- `scripts/edge_plan/edge_retest.py` (only `tests`, `_tests_second`, `_exit_second`), `scripts/edge_plan/grind_shakeout.py` (only `_exit`),
  `scripts/edge_plan/edge_defence.py` (only `_arm`, `_gap`, `_desc`, `_eras`, `adverse`)

Answer each question in at most 100 words. Cite function names and line numbers. Say "None found" when that is the answer.

1. **The strip** (`strips`, `_strips_second`): prices that neither the 8 half-hour letters before a fast letter nor the 2 letters after it traded, at
   least 0.05 of ADR20 tall, known at the first bar after the second letter after. Fair, causal reading of a single print seen on a 4-hour chart? Is
   any bar at or after `i_known` used to define the strip or its edge? Off-by-one in the letter windows (`p - back : p`, `p + 1 : p + after + 1`,
   `start[p + after + 1]`)?
2. **Time handling** (`rel_min`, `find_all`, `score`): evening minutes are made negative so that the shared `ER.tests` (reclaim within 30 minutes,
   poke window to 15:00) and `GS._exit` (exit at the 15:59 open) work on all-hours bars. Any way a Globex entry exits at the wrong bar, crosses a
   trade date, or a reclaim window is mis-measured across midnight?
3. **P1** (`seq('P1', ...)`): tests of the strip's edge from the bar it is known. Lookahead? Is ending the sequence at an unreclaimed poke (the strip
   is being filled) fair to the idea, or does it remove exactly the losing cases? (Note the entry only ever follows a reclaim that is already known.)
4. **P2 and the standing top** (`standing`, `_standing_second`, `seq('P2', ...)`): the first standing extreme after the strip is known, confirmed by
   a 0.10 ADR20 pullback on a later bar; tests of it while the strip is untouched (`strip[0][strip[1]:ie].min() <= strip[2]` ends it). Lookahead in
   the confirmation, the "untouched" check (it reads bars up to `ie - 1`), or the test sequence? Fair reading of "the top part of a range ... a single
   print above it ... defended three times"?
5. **P2x and the described gap**: the same rule at the range's other side as the yardstick for "does the strip add anything to an arbitrary range".
   It is confounded with the direction of the fast move by design (said in the plan). Is there a cleaner yardstick that needs no new data pass?
6. **Counting** (`uniq`, `stats`): one entry bar and side once, P1 before P2 before P2x. Any double counting across strips or kinds? Do P1, P2, the x2
   step and the verdict words match section 7?
7. **The second methods** (`_strips_second`, `_standing_second`, `ER._tests_second`, `audit_frame`): independent enough? Name any rule both methods
   could share by mistake.
8. **Crashes after the look is logged** (`run` from `L.log_look` onward, `score`, `stats`, `show`): any path that can fail on real data (NaN
   `gap_adr` on P1 rows, empty groups, dtypes after the parquet round trip, `ED.adverse` on the all-hours frame)?

Finish with exactly one line: `ROW 369: SAFE TO SPEND` or `ROW 369: DO NOT SPEND`, then (if any) a numbered list of REQUIRED fixes, then optional ones.
Write the report to `scratch/hydrogen_queue_reports/J233.md`.
