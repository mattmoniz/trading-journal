# J227 (Gemini Hydrogen High): REVIEW ONLY, before a one-time look. The trader's stop + first target + runner on the TPO value-edge entries (register row 365)

The trader, after seeing pictures of row 364's trades: "Can we try making the stop 25 points or some ATR basis of points, and for these can we
consider using a runner and then once the first order fills or hits a target, the second order moves to break even and then the point to get out
is where it [sits] a lot of time at a certain point or reverting quite a bit and that's when you get out of the runner".

It has been turned into exact rules and ONE counted test on the same entries as row 364. The look at outcomes has NOT been run. Your job: find
anything that would make the result wrong or unfair BEFORE it is run.

Read these files, nothing else is needed:
- `docs/TPO_VALUE_EDGE_PREREG_20261207.md` section 11 (the plan, frozen) and section 10.4 (what is already known about these entries)
- `scripts/edge_plan/tpo_value_edge_managed.py` (the code)
- `scripts/edge_plan/grind_shakeout.py` (only `_exit` and the constants) and `scripts/edge_plan/screen_lib.py` (`summary`, `diff_boot`, `verdict`)

Answer each question in at most 110 words. Cite function names and line numbers. Say "None found" when that is the answer.

1. **The walk** (`managed`): any path where the result uses information not yet known at that bar, or where a fill is better than a real
   order could get (stop, gap through the stop, target, breakeven, the trailing stop, the stall exit, the 15:59 exit)?
2. **Same-bar handling.** A bar that touches stop and target counts as the stop; a bar that sets the runner's stop and also trades down to
   it counts as stopped there. Is this fair, too harsh, or too kind, at a stop of 0.15 of the 20-day average daily range when one minute's
   median range is 0.039 of it? (On exact random walks the plan read +0.005 R over 32 seeds; at a 0.07 stop it read -0.18 R, so that size
   is not scored.)
3. **Fidelity.** Is "first contract out at one stop-distance; runner to breakeven, then trailing one stop-distance behind its best; out
   after 30 minutes with no new best; else the close" a fair computable reading of the trader's words? What would a veteran change, and
   would the change make the test unfairly EASY or unfairly HARD? Is taking "25 points" as 0.15 of the 20-day average daily range (its
   median share on these trade days) fair, given 25 points is 2.7% of today's range?
4. **The baseline** (`evaluate`: `mirror`; `stats`: `excess`): is "the same plan taken the other way at the same entry" a fair placebo for
   a plan with a stop, a target and a runner? Any reason it would differ from zero with no real effect?
5. **Statistics** (`one`, `stats`): do the counted test, the Holm step (x3: the family's third counted test) and the verdict match section
   11.5 of the plan? Is money for TWO contracts with TWO contracts' costs handled consistently?
6. **The second method** (`_second`, `audit_frame`): is it independent enough of `managed` to catch an error in it? Name any rule both
   could share by mistake.
7. **Crashes after the look is logged** (`run` from `L.log_look` onward, `stats`, `shape`, `show`).

Finish with exactly one line: `ROW 365: SAFE TO SPEND` or `ROW 365: DO NOT SPEND`, then (if any) a numbered list of REQUIRED fixes.

## Rules

- READ ONLY. You may run `scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tpo_value_edge_managed.py selftest` (made-up data only).
- Do NOT run the stages `null`, `dryrun`, `run` or `audit`. Do NOT query the database. Do NOT open any parquet or data file, anything under
  `scratch/edge_plan/`, `scratch/onoff_journal/`, `reports/sim_forward_reads/` or `public/`.
- Do NOT edit any file in the repository. Write ONE file only: `scratch/hydrogen_queue_reports/J227.md`. Do not start other agents or jobs.
- Length cap: 900 words in total.
