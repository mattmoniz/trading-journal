# J229 (Gemini Hydrogen High): REVIEW ONLY, before a one-time look. The trader's "wait for the second or third test, and read the volume" idea (register row 366)

The trader, after two tests of fading a multi-day value edge on its FIRST test came out as coin flips (rows 364 and 365):

> "maybe not putting the runner on with the initial order, maybe you add one as a runner if it comes back again? ... sometimes it comes back once, twice,
> three times, and if you're not getting in on the first time, but you're waiting for a second or the third time to support it and then if volume ... is
> disappearing on one side versus the other, or there's some elements there at the tick level that you can spot something that a human eye would be able to
> spot that would allow us to gain conviction and where to enter becomes more nuanced"

It has been turned into exact rules and TWO counted tests. The look at outcomes has NOT been run. Your job: find anything that would make the result wrong,
unfair to the idea, or unfairly easy, BEFORE it is run. You are also the trade thinker here: say where a veteran would read this differently.

Read these files, nothing else is needed:
- `docs/TPO_VALUE_EDGE_PREREG_20261207.md` section 12 (the plan, frozen) and section 11.10 (what the first tests showed)
- `scripts/edge_plan/edge_retest.py` (the code, about 390 lines)
- `scripts/edge_plan/grind_shakeout.py` (only `_exit`) and `scripts/edge_plan/screen_lib.py` (only `summary`, `diff_boot`)

Answer each question in at most 110 words. Cite function names and line numbers. Say "None found" when that is the answer.

1. **The test sequence and the edges** (`tests`, `edge_list`, `find_all`, `uniq`): four kinds of known edge are pooled (the 5-session value range,
   yesterday's value area, the overnight range 09:30-09:59, the first-hour range from 10:30), one entry bar and side counted once. Is the pooling fair
   to an idea the trader formed on value-edge charts? Is "a new test needs price to have left the edge by 10% of the 20-day average daily range since the last visit
   ended; the sequence ends at a poke not reclaimed within 30 minutes" a fair computable reading of "it comes back once, twice, three times"? Any path
   where a test's number or its entry uses information not yet known at the entry?
2. **The tick reading** (`flow_of`, `add_flow`, `with_prev`): the attackers' share of aggressive volume over the approach and the visit (from 5 minutes
   before the poke bar, not earlier than the previous test's entry, up to this entry). DRIED UP = a clear drop against the previous test of the same edge: the change sits in the bottom third of the changes seen on
   EARLIER dates (`thirds`; no fixed cutoff, nothing from the same or a later date). Is `thirds` causal as written?
   (The visit alone lasts one minute at the median, so a visit-only share is one minute's flow; it is kept as a described reading.) Is this a fair reading of "volume disappearing on one side versus the other"? Is a share (not a raw volume)
   the right guard against the ordinary fall in volume through the morning? Anything in the window that leaks the outcome? What single different reading
   would a veteran prefer, and would it make the test unfairly EASY?
3. **The outcome** (`score`): first passage to 0.15 of the average daily range either way from the entry, a bar touching both counts against, else the
   15:59 open. Fair as a first screen of "is this entry right more often than not"? Note the same-bar rule's cost on exact random walks is reported in
   section 12.8.
4. **Selection.** Later tests exist only on days when the earlier test held and price came back. Can that conditioning by itself push the later tests'
   result away from zero when there is no real effect? (The random-walk check in 12.8 is the measured answer; say whether it covers the concern.)
5. **Statistics** (`stats`): do T1, T2, the x5 family step and the verdict words match section 12.5? Is the "same entry taken the other way" baseline
   handled consistently? Is anything double counted across the two sides of one day?
6. **The second method** (`_tests_second`, `_exit_second`, `flow_second`, `audit_frame`, `audit`): independent enough to catch an error? Name any rule both
   could share by mistake.
7. **Crashes after the look is logged** (`run` from `L.log_look` onward, `score`, `stats`, `groups`, `desc`, `show`): any path that can fail on real data
   (empty groups, missing readings, a group under 20, None in halves)?

Finish with exactly one line: `ROW 366: SAFE TO SPEND` or `ROW 366: DO NOT SPEND`, then (if any) a numbered list of REQUIRED fixes, then optional ones.

## Rules

- READ ONLY. You may run `scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_retest.py selftest` (made-up data only).
- Do NOT run the stages `count`, `flow`, `power`, `null`, `dryrun`, `run` or `audit`. Do NOT query the database. Do NOT open any parquet or data file,
  anything under `scratch/edge_plan/`, `scratch/stat_model/`, `scratch/onoff_journal/`, `reports/sim_forward_reads/` or `public/`.
- Do NOT edit any file in the repository. Write ONE file only: `scratch/hydrogen_queue_reports/J229.md`. Do not start other agents or jobs.
- Length cap: 900 words in total.
