# Work spec for Sonnet, written 2026-11-11 (evening)

You are a Sonnet model working in `/home/mmoniz/trading-journal`. This file is the whole brief. Every design decision has already been made and is written down here or in the pre-registration it points to. If something is not decided here, stop and report; do not choose.

Read first, in this order: `CLAUDE.md` (the rules index), then this file, then amendments A15 to A20 and A18b at the end of `docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md`. Those amendments are the binding definition of every test below. Where this file and an amendment differ, the amendment wins and you report the difference.

## 1. What this work is

The system trades one MNQ contract (2 USD a point, 2 points of cost per round trip in every simulation). One live rule is called **the liquidity pull** by the user. In code it is always "vacuum" (`vacuum_live_events`, `VACUUM_EXP_LONG`, `scripts/vacuum_live/`, `scripts/vacuum_sim/`). Never rename an identifier. In anything a person reads, write "liquidity pull".

The live rule: on 500-contract volume bars, when the 10-bar price change (ROC10) breaks 2 standard deviations from its 50-bar mean, enter at the next bar's open in that direction, stop 2.5 x ETR (ETR = 10-bar EMA of true range), exit after 30 bars. One position per track (RTH, Globex).

It loses about the cost of trading. Every gate tried so far at the moment of the trigger found nothing to select. The tasks here test the remaining ideas (several from an outside reviewer, Argon, relayed by the user), and build two pieces of logging.

## 2. Rules that apply to every task

1. **Never do these.** Restart the server or the detector (`./restart.sh`, `./start.sh`, `systemctl`, `scripts/vacuum_live/run.sh stop|start`). Commit or push. Touch anything under `server/services/sierraChart/` or any order-placement code. Edit `server/routes/acd.js`. Read data dated 2025-05-17 to 2026-06-14 (sealed). Compute any price outcome on data dated 2026-10-12 or later.
2. **You do not judge results.** For a research task you run the script once and report the printed numbers. You do not write "works", "fails", "edge", "confirmed", and you do not call `recordClaim()`, add register rows, or edit `docs/OPEN_THREADS.md`, `docs/IMPROVEMENT_REGISTER_20261104.md` or the pre-registration. Claude (the Fable session) does those after auditing your output.
3. **One look per test.** A research script has three stages: `test` (unit tests, synthetic data), `count` (how many events per group, no outcome computed), `run`. Before `run`, log the look (section 3.4). Run `run` exactly once. If you then find a bug: rename the output to `<name>.INVALID_<reason>.out`, log a second look that says so (template `scripts/fable_review_20261111/log_look_side_lock_rerun.mjs`), fix, rerun with the same seed, and report both outputs. Never tune anything after seeing an outcome.
4. **Do not execute** `scripts/fable_review_20261111/vacuum_period_hold.py` or `vacuum_side_lock.py`. They run their whole analysis at import. Rerunning them is a new look at outcomes.
5. **Two-session trap.** `v2.continuous(prev, cur)` joins the previous and the current session into one array. Bar times (`en`, seconds since 18:00 ET; 09:30 = 55800, 10:30 = 59400, 16:00 = 79200) are NOT offset, so they repeat. `n0` is the index where the current session starts. Every per-session computation must restrict to `idx >= n0`. A test earlier today was invalid because of exactly this. Every function you write that takes these arrays takes `n0`, and has a unit test built on a two-session array.
6. **No lookahead.** A value stored or used at bar `a` may read bars up to `a` only.
7. **No typed thresholds.** Use only the numbers written in the amendments. Do not add a cutoff, a minimum, or a tolerance of your own.
8. **Reuse, do not re-implement** (CLAUDE.md hr-022). Onsets come from the shared onset function, results from `sim_vac`, depth from `depth_arrays` and `real_ratio`. If you need a variant, add a parameter to the shared function and prove the default output is unchanged.
9. **Memory.** This machine has about 7 GB. Start every Python run with `ulimit -v 5500000;`. Process one session at a time; never hold all sessions' arrays in a list.
10. **Shell.** Never put a literal dollar sign inside `node -e "..."` or any double-quoted shell string; write a file and run it. Never write a file of more than 400 lines in one Write call. Clock times in any file come from the `date` command.
11. **Long runs.** A full pass over the explore sessions takes minutes. Start it in the background and wait for the completion notice. Do not poll with `pgrep -f`.
12. **After each task, stop and write the report** (section 5) to `scratch/sonnet_20261111/REPORT_<task>.md`. Do the tasks in the order given. Do not start a task whose "needs" line is not met.

## 3. Shared facts

### 3.1 Commands

- Python: `ulimit -v 5500000; ./venv/bin/python3 <script> <stage>` from the repo root.
- Database: `set -a; . ./.env; set +a; export PGPASSWORD=$DB_PASSWORD; psql -h localhost -U trader -d trading_journal -At -c "<sql>"`.
- Output of a research run: `scratch/fable_review_20261111/<script name>.out` (redirect stdout), event table as `<short name>_events.csv` in the same folder.

### 3.2 Code you build on

| What | Where | Notes |
|---|---|---|
| Features | `scripts/vacuum_sim/features.py` (imported as `Fm`) | `L_EMA, L_BB, L_ROC = 10, 50, 10`; `Z_RATIO, Z_ROC = 1.5, 2.0`; `OPEN, CLOSE, EARLY_CLOSE = 55800, 79200, 69300`; `LAST_EXPLORE = '2025-05-16'`; `Fm.load_full`, `Fm.track_split`, `Fm.priors_of`, `Fm.ema`, `Fm.sma_sd` |
| Session join and features | `scripts/vacuum_sim/v2.py` | `continuous(prev, cur)` returns `(P, n0, reset)`; `feats(P, n0, reset, prs, close)` returns a dict with `tr, ratio, zr, roc, zroc, dur, pace, user_fast, ...` (`ratio` and `zr` here are the trade-count PROXY for depth, not real depth) |
| Explore onsets and simulator | `scripts/vacuum_sim/unified_exit_lock.py` (imported as `U`) | `vacuum_onsets(apply_lock=True)` yields one dict per fire: `date, pop ('V_RTH' or 'V_GBX'), a, s, ei, last, etr_a, sd, lim, flat, ok, etr, n, n0, en, o, h, l, c, pace_win, dur_win`. `sim_vac(o, h, l, c, ei, last, s, stop_dist)` returns `(net, stopped, acted)`. `python3 scripts/vacuum_sim/unified_exit_lock.py test` runs its unit tests. This file has uncommitted edits: keep them. |
| Real depth | `scripts/vacuum_sim/depth_tell2.py` | `depth_arrays(en, cache)`, `real_ratio(F, depth)` returns `(ratio, z, rs)` or None, `ffill`. Its `main()` lines 72 to 97 show how a depth session is loaded (file sources, `LO, HI = '2026-06-15', '2026-10-09'`, cache folder `scratch/vacuum_sim_20261108/depth_cache2/DATE.npz`, joining the previous session's depth). Do not run `main()`. |
| Period structure (today's tests) | `scripts/fable_review_20261111/vacuum_period_hold.py`: `session_ctx`, `sim_ph`, `struct_stop`, `TICK = 0.25`, `K = 2`. `scripts/fable_review_20261111/vacuum_side_lock.py`: `side_ctx`, `classify`, `OPEN`, `IB_END`. | Moved to a shared module in task S0 |
| Bootstrap and Holm printing | `scripts/fable_review_20261111/vacuum_side_lock.py` lines 47 to 62 | Copy this pattern: day-block resampling, one-sided p = share of draws at or below 0, 90 percent interval, halves, `boot se`, `MDE = 2.12 x se`, Holm over the counted tests |
| Prior-day value levels | `scripts/vacuum_sim/vacuum_location.py` line 32 and its loader; cached at `scratch/vacuum_ml_20261110/pd_levels.csv` | `PD_VAH`, `PD_VAL`, `PD_POC` per trade date from `level_prices` |
| Live detector | `scripts/vacuum_live/shadow.py` (running; do not restart) | `_load(name, path)` loads sibling modules; `analyse()` returns `dict(P, F, n0, etr, ev, close, S, reset)`; `fill_bar6()` is the pattern for a forward flag |

### 3.3 Windows

- Explore: 2023-04 to 2025-05-16. Results there are leads, never verdicts.
- Sealed: 2025-05-17 to 2026-06-14. Never read.
- Real-depth sessions: 2026-06-15 to 2026-10-09, 68 files. Thin: about 700 RTH fires.
- 2026-10-12 onward: forward. No outcome computed there except by the live detector's own logging.

### 3.4 Logging a look

Copy `scripts/fable_review_20261111/log_look_side_lock.mjs` to a new file per test and change only the fields. Run it with `node <file>` after `count` and before `run`; put the printed look id in your report.

| Task | file | family | dataWindow | tests | prereg label |
|---|---|---|---|---|---|
| S3 | `log_look_pullback.mjs` | `fable_review_vacuum_pullback_20261111` | `explore_2023-04-04..2025-05-16` | 3 | `A15 T13 pullback entry + first-in-run` |
| S4 | `log_look_refill.mjs` | `fable_review_vacuum_refill_20261111` | `depth_era_explore_2026-06-15..2026-10-09` | 3 | `A18 T14 Ratio veto + refill exits, real depth` |
| S5 | `log_look_openair_fast.mjs` | `fable_review_vacuum_openair_fast_20261111` | `explore_2023-04-04..2025-05-16` | 2 | `A19 T15 open air + VWAP side + fast tape` |

`kind: 'EXPLORE'`, `prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md'`, `script:` the Python file. S2 reads no outcome and gets no look.

## 4. Tasks

### S0. Shared modules (no outcome is read)

**Goal.** Put the functions the later tasks share in one place, without changing any result.

**S0a. `scripts/vacuum_sim/period_structure.py`** (new, imports numpy only, because the live detector loads it with `-I` through `_load`).
- Move verbatim from `vacuum_period_hold.py`: `TICK`, `K`, `session_ctx`, `sim_ph`, `struct_stop`. Move verbatim from `vacuum_side_lock.py`: `OPEN`, `IB_END`, `side_ctx`, `classify`.
- Add `rth_vwap(en, h, l, c, a, n0)`: mean of `(h + l + c) / 3` over bars with index in `n0..a` whose START time is at or after `OPEN` (start time as in `side_ctx`: `st = np.r_[-1.0, en[:-1]]; st[n0] = -1.0`); `None` if no such bar.
- Add `side_class(s, px, ibh, ibl, vw)`: `'WITH'` if `classify` gives ABOVE and `s == 1` or BELOW and `s == -1`; `'COUNTER'` if ABOVE and `s == -1` or BELOW and `s == 1`; else `'MIDDLE'`.
- Add `otf_class(s, state)`: `'WITH'` if `state == s`, `'AGAINST'` if `state == -s`, `'NONE'` if `state == 0`.
- In the two research scripts replace the moved definitions by `from period_structure import ...` (their `sys.path` already includes `scripts/vacuum_sim`). Change nothing else in them. Check them with `./venv/bin/python3 -m py_compile` only.
- New `scripts/vacuum_sim/test_period_structure.py`: the bodies of both scripts' `unit_tests()` (9 and 6 tests) adapted to import from the new module, plus tests for the three new functions, each including a two-session array where ignoring `n0` gives a different answer. Exit code 0 only if all pass.

**S0b. `scripts/vacuum_sim/unified_exit_lock.py`.** Split `vacuum_onsets` into:
- `explore_sessions()`: the outer loop (files, history, priors, `v2.continuous`, `Fm.L_ROC = 10`, `v2.feats`), yielding `dict(date, P, n0, reset, F, close)` for every session where `len(prs) == 2`, and doing the `hist` / `prevS` bookkeeping exactly as now;
- `session_onsets(date, P, n0, F, close, apply_lock=True)`: the per-session part from `etr = Fm.ema(F['tr'])` to the `yield`, yielding the same dict plus three new keys holding the full arrays: `roc=F['roc']`, `zroc=F['zroc']`, `dur=F['dur']`;
- `vacuum_onsets(apply_lock=True)` = loop over `explore_sessions()` and `yield from session_onsets(...)`.

**Checks.**
1. BEFORE editing `unified_exit_lock.py`, write `scratch/sonnet_20261111/onset_fingerprint.py`: it iterates `vacuum_onsets()` and `vacuum_onsets(apply_lock=False)` and prints the count and the SHA-1 of the list of `(date, pop, a, s, ei, last, round(sd, 6), flat)`. It calls no simulator. Save the output. After the edit, the output must be byte-identical.
2. `./venv/bin/python3 scripts/vacuum_sim/unified_exit_lock.py test` passes; `test_period_structure.py` passes.
3. `git diff --stat` shows only the files named here.

### S1. Forward log of day structure on live liquidity pull rows (amendment A17)

**Goal.** Store, on every live fire, what kind of day it was when it fired, and later what a "hang on" exit would have made, so the question "would holding in a one-way day have paid" can be read once on forward data. Logging only. No order code reads these columns. Nobody prints the hang-on result before the read (rule: BLIND).

**Needs.** S0 done.

**Steps.**
1. Read `docs/DB_MIGRATION_PROTOCOL.md`. Write `scripts/migrate_vacuum_structure_20261111.mjs` on the model of `scripts/migrate_vacuum_bar6_20261110.mjs` (ADD COLUMN IF NOT EXISTS, nullable, no default). Columns on `vacuum_live_events`:

   | column | type | meaning |
   |---|---|---|
   | `otf_state` | smallint | `session_ctx(...)['st'][2][a]`: 1, -1 or 0 |
   | `otf_class` | varchar(8) | `otf_class(direction, otf_state)`: WITH, AGAINST, NONE |
   | `side_class` | varchar(8) | RTH track only: WITH, COUNTER, MIDDLE from `side_ctx` + `side_class` on the signal close; `PRE_IB` when `side_ctx` returns None; NULL on the Globex track |
   | `ib_high`, `ib_low`, `sess_vwap` | numeric(10,2) | the three values `side_ctx` returned, else NULL |
   | `ctx_src` | varchar(8) | `LIVE` or `BACKFILL` |
   | `ctx_at` | timestamp | when the class columns were written |
   | `sh_stop` | numeric(10,2) | `struct_stop(entry, s, sd, q[a], lowP, highP)` |
   | `sh_net` | numeric(9,2) | net points of `sim_ph(..., stop_px=sh_stop)` |
   | `sh_exit_bar` | integer | exit bar index minus `n0` |
   | `sh_held_min` | numeric(7,1) | minutes from the entry bar's end time to the exit bar's end time |
   | `sh_stopped` | boolean | |
   | `sh_at` | timestamp | when the outcome was written |

   Run it. Then regenerate `server/schema.sql` with the command in `ARCHITECTURE.md` (section "Schema source of truth").
2. In `shadow.py`: load the module (`PS = _load('vac_period_structure', .../scripts/vacuum_sim/period_structure.py)`), record `self.t0` (ET, naive) in `__init__`, and add `fill_structure(self, r, nowet)`, called right after `fill_bar6` inside its own `try/except` that mirrors the bar-6 one (`STATUS['structErrors']`, `STATUS['structLastError']`, log tag `STRUCT_ERROR`). A failure here must never stop the detector. It does nothing when `self.dry_out` is set. Two parts, each "fill once":
   - **Classes.** For rows of `self.d` with `otf_class IS NULL`: `a = n0 + bar_idx`; compute the columns with the arrays in `r['P']` and `n0`; `ctx_src = 'LIVE'` if the row's `detected_at >= self.t0`, else `'BACKFILL'`.
   - **Outcome.** Only when the current session has a bar with `en > lim` at an index after `n0` (`lim = 55790.0` on the Globex track, `close - 300.0` on RTH: the same limits `fill_bar6` uses), for rows of `self.d` with `ctx_src = 'LIVE' AND outcome_at IS NOT NULL AND sh_at IS NULL AND exit_note NOT LIKE 'no-entry%'`: `flat` = the last index at or after `n0` with `en <= lim`; `ei = a + 1`; `sd = 2.5 * etr[a]`; `entry = o[ei]`; then `struct_stop` and `sim_ph(o, h, l, c, q, lowP, highP, ei, flat, s, sd, stop_px=sh_stop)`. Skip the row if `ei > flat`.
3. `scripts/vacuum_live/backfill_structure_20261111.py` on the model of `backfill_bar6_20261110.py`: for existing rows, the class columns only, `ctx_src = 'BACKFILL'`, never an `sh_*` column. Default is a dry print; `--write` writes.
4. Unit tests `scripts/vacuum_live/test_structure_fill.py` for the column computation as a pure function (put the computation in a function that takes arrays and returns a dict, and have both `fill_structure` and the backfill call it).
5. Monitor card. In `scripts/lib/vacuumLiveSummary.mjs` add a key `structureLog` to the returned object: counts of rows by `otf_class` and by `side_class`, split LIVE / BACKFILL; `finalWithRth` = number of rows with `track = 'RTH' AND taken AND otf_class = 'WITH' AND sh_at IS NOT NULL`; `target: 60`; and the three next-step lines from A17 (CONFIRM, FAIL, CONTINUE) as strings. It must not select, sum or average `sh_net`. Show it as a sub-block of the liquidity pull card in `server/public/quick-check.html` (function `vacuumLiveBox()`, near line 3622) and in `src/components/dashboard/VacuumLiveSection.jsx`, following the ROC3 sub-block added in commit `5efc051` (`git show 5efc051`). The block renders nothing when `structureLog` is absent. Text at least 11 px, no colour darker than `#94a3b8` for small text.
6. Add one row to the tables in `ARCHITECTURE.md` for the new columns and module.

**Checks.**
1. All unit tests pass. `./venv/bin/python3 -I -m py_compile scripts/vacuum_live/shadow.py` passes.
2. Backfill dry print for 2026-11-11: the RTH shorts fired at 11:02, 12:06, 13:02, 13:56 and 14:58 ET (row ids 100, 105, 106, 108, 111; signal closes 28511.75 to 28663.75) show `ib_high = 28426.00` and `side_class = COUNTER`, and the nine RTH fires before 10:30 (ids 91 to 99) show `PRE_IB`. If any differs, stop and report the row with its three values; do not write.
3. After `--write`: read the rows back and paste the count by `otf_class`, `side_class`, `ctx_src`. No `sh_*` column is non-null.
4. `node scripts/learning_monitor_build.mjs` runs; `npm run lint:frontend` and `npm run build` pass; `node scripts/check_research_organized.mjs` prints all clear (if it asks for a card entry, add the entry it names).
5. Report that the new detector code is on disk and NOT running. The detector restart is the user's decision.

### S2. Does the real-depth Ratio move before the trigger? (amendment A16, no outcome read)

**Goal.** Count how often the Ratio breaks its upper band shortly before an ROC10 onset, against how often an onset follows any bar. Three depth definitions (all levels, top 10, top 5) plus the proxy and the duration flag.

**Needs.** S0 done.

**Script.** `scripts/fable_review_20261111/ratio_lead.py`, stages `test` and `run`. Implement A16 exactly. Notes:
- Part 1 loads depth sessions with the loop of `depth_tell2.main()` lines 72 to 97 (copy the loading logic; assert every date is between `2026-06-15` and `2026-10-09`). For each variant build the joined previous + current depth series as line 95 does, then `real_ratio(F, series)`; its second return value is z.
- Part 2 loops `U.explore_sessions()`.
- O = the bars `a` yielded by `U.session_onsets(..., apply_lock=False)`.
- The script must not read `o`, `h`, `l`, `c` after computing the features, and must not call any simulator.

**Checks.** Unit tests on synthetic series (a hand-built case where HIT, CLEAN HIT, BASE and COVER are known). The output lists sessions used and skipped. Report the tables as printed.

### S3. Pullback entry and first-in-run (amendment A15, 3 counted tests)

**Needs.** S0 done. **Script.** `scripts/fable_review_20261111/vacuum_pullback.py`, stages `test`, `count`, `run`. Events from `U.vacuum_onsets()`; ROC10 is the new `roc` key. Implement A15 exactly.

Unit tests must cover: cool then bounce found; cool but no bounce in the window (not filled); the wait cut by the flat bar; a short; FIRST / LATER labelling across a side change and across a session change; the delay control never entering after `flat - 1`.

`count` prints: signals, fills, fill share, FIRST and LATER counts, per track. No net is computed in `count`.

### S4. Ratio veto and refill exits on real depth (amendment A18, 3 counted tests)

**DONE by Claude on 2026-11-12 07:22 ET (user: no Sonnet). Look 297, claim `fable_vacuum_refill_20261111`, register rows 71 and 73, result line `A18 + A18b RESULT` in the prereg. NOT SHOWN x3; A18b lead recorded in row 73. Nothing left here.**

**Needs.** S0 done. **Script.** `scripts/fable_review_20261111/vacuum_refill.py`, stages `test`, `count`, `run`. Sessions loaded as in S2 Part 1; fires from `U.session_onsets(date, P, n0, F, close)` called BEFORE `F['ratio']`, `F['zr']` are replaced by real-depth values (the onset code reads only `roc`, `zroc`, `tr`). Implement A18 and A18b exactly; A18b's level state comes from `scripts/vacuum_sim/level_state.py` (task S8, which must be done first).

Add to `unified_exit_lock.py` a function `sim_exit_at(o, h, l, c, ei, last, s, stop_dist, exit_bar=None, cost=2.0)`: identical to `sim_vac` with `gate=None`, except that when `exit_bar` is not None and no stop was hit on bars `ei..exit_bar`, the trade exits at `o[exit_bar + 1]` (if `exit_bar + 1 > last`, at `c[last]`). Unit tests: with `exit_bar=None` it equals `sim_vac` on 200 random synthetic paths; a stop on the exit bar wins over the exit; a gap through the stop fills at the open.

Parity check inside `run`, before any group result is printed: for every fire, `sim_exit_at(..., exit_bar=None)` equals `sim_vac(...)`; abort if the largest difference is above 1e-9.

### S5. Open air + VWAP side + fast tape (amendment A19, 2 counted tests)

**Needs.** S0 done. **Script.** `scripts/fable_review_20261111/vacuum_openair_fast.py`, stages `test`, `count`, `run`. Events from `U.vacuum_onsets()`, RTH only; VWAP from `period_structure.rth_vwap`; durations from the new `dur` key; previous-session RTH bars are those with index below `n0`, start time at or after `Fm.OPEN` and end time at or below `Fm.CLOSE`. Implement A19 exactly. `count` prints N and days for state A, state B and each unclassified reason.

### S8. When can a day-level gate flip? (amendment A20, no outcome read; added 20:38 ET, run it before S4)

**Goal.** The user asked when a "grind day" gate should flip: at the first bar the state appears, the tenth, or by some other measure. This task measures how long the low-Ratio state lasts once it appears and how early in the day it is settled. No price outcome is read.

**Needs.** S0 done.

**S8a. `scripts/vacuum_sim/level_state.py`** (new, numpy only) with unit tests in `scripts/vacuum_sim/test_level_state.py`:
- `hour_ref(prev)`: `prev` is a list with one `(hours, values)` pair of arrays per prior session (window bars only). Returns a dict hour -> median of the finite values of all the sessions pooled in that hour.
- `rel_level(values, hours, ref)`: `values / ref[hour]` per bar; NaN where the hour has no reference or the value is not finite.
- `run_length(state)`: for a boolean array, the number of consecutive True bars ending at each index (0 where False).
- `stay_share(state, valid, t, k)`: the share of valid bars in `t+1 .. t+k` where `state` is True; None if fewer than `k` valid bars remain.

**S8b. `scripts/fable_review_20261111/gate_flip_timing.py`**, stages `test` and `run`. Implement A20 exactly. Part 1 loads depth sessions as S2 does; Part 2 loops `U.explore_sessions()`. Hours come from `Fm.hour_et(en)`. RTH window = index at or after `n0`, `en >= 56100` and `en <= close - 600`; Globex window = index at or after `n0` and `en <= 55500`. Keep, per variable and track, only the last 20 sessions' `(hours, values)` pairs in memory. The script must not read `o`, `h`, `l`, `c` after the features are computed and must not call a simulator.

**Checks.** Unit tests include a hand-built case where the run length, STAY30 and the hour reference are known, and a two-session array. Output lists sessions scored, reference-only and skipped. Report the tables as printed.

### S6. Execution ledger on the Monitor and Learning page (no outcome read)

**Goal.** A standing record of how late and how far off every market entry is.

**Steps.**
1. Read `scripts/fable_review_20261111/tell_exec.sql`, `exec_latency.py` and `scratch/fable_review_20261111/exec_latency.out`. They are the hand computation this task turns into a standing one.
2. `scripts/lib/execLedgerSummary.mjs` exporting `execLedgerSummary()`. It runs the two SELECTs of `tell_exec.sql` (without `\copy`) through `server/db.js` `query`. The turn signal is left out: `turn_signal_events` has the column `active_setup_id` but no row has it set (0 of 137 on 2026-11-11), so there is no order to measure. The module returns `turn: null`; do not write a query for it.
3. Per signal it returns: `n`; for each of `fire_to_detect`, `detect_to_submit`, `fire_to_submit`, `submit_to_fill` (seconds) and `gap_pts` (direction x (fill price - model price)): the median and 90th percentile over all entries and over the last 30 entries; `gap_share_of_risk` median and 90th percentile (tell: `gap_pts / risk_points`; liquidity pull: `gap_pts / (2.5 x etr)`); the last 10 entries (time, side, the five numbers); and `flaggedDays`: a day is flagged when its median absolute gap is above the 90th percentile of that signal's earlier daily medians, and is `null` ("not enough history") until 10 earlier days exist.
4. `scripts/learning_monitor_build.mjs`: `out.execLedger = await execLedgerSummary()` wrapped so that a failure leaves the key absent and the build continues.
5. Display: a new section "Execution ledger" in the Monitor tab of `server/public/quick-check.html` and a new `src/components/dashboard/ExecLedgerSection.jsx` mounted in the Learning view beside `VacuumLiveSection` (find its mount with `grep -rn VacuumLiveSection src`). Every field tolerates being absent. Every `fetch()` in `quick-check.html` passes `{ cache: 'no-store' }`. Do not add a tab or menu entry.
6. Next-step lines (CLAUDE.md co-022). The module returns `next`, an array of exactly these three strings, and both displays render them under the table: "Not enough history: keep logging until a signal has 10 earlier days." / "A flagged day: Claude reads that day's entries and writes the cause (our delay, the gap, or the broker) in OPEN_THREADS." / "This ledger is the input of the entry drift guard (strategy review work plan step 2), which Claude builds." Card id in `quick-check.html`: `el-box`. In `scripts/check_research_organized.mjs` add to `COVERED`: `'el-box': 'execLedger (the card renders its own Next lines from the execLedger payload, scripts/lib/execLedgerSummary.mjs; docs/STRATEGY_REVIEW_V31_ANSWER_20261111.md work plan step 1)'`.
7. `ARCHITECTURE.md`: one row for the module and the section.

**Checks.** Restricted to the entry ids present in `scratch/fable_review_20261111/tell_exec.csv` and `vac_exec.csv`, the module's all-entries medians equal the figures in `exec_latency.out` (tell `fire_to_submit` median 11.84 s over 49 entries; the liquidity pull figure as printed there). Paste both. Then `npm run lint:frontend`, `npm run build`, `node scripts/check_research_organized.mjs`.

### S7. Only after the user says the server restart is done

**DONE by Claude on 2026-11-12 03:03 ET (restart 02:59 ET, one process, re-armed, both files deleted). Nothing left here.**

Follow `docs/HANDOFF_20261111_F26_F32_NEXT_SESSION.md` steps for after the restart: confirm exactly one `node server/index.js` with `ps -ef`, paste `/api/sierra-chart/status`, then delete `server/routes/acd_golden.js` and `server/routes/acd_prevF06.js`. If anything in that check differs from the handoff's expected state, stop and report; delete nothing.

## 5. Report format (one file per task)

1. What you changed: file list with one line each, and `git diff --stat`.
2. Checks: each check of the task, the command, and the pasted output.
3. For a research task: the look id, the path of the output file, and the output pasted in full. No interpretation.
4. Anything in this spec or an amendment that was ambiguous, wrong or impossible, and what you did (the only allowed answer is "stopped").
5. Anything you noticed outside the task. Do not fix it.

## 6. Not in this spec

Kept by Claude (judgement calls or order-path code): the entry drift guard, the tell replay with delayed entries, excursions against random-time entries, the race simulator, ES-shared against NQ-only thrusts (contract rolls and clock alignment), the F32 detection refactor steps 3 to 8, every pre-registration, every verdict, claim and register row, and the audit of each report above.

Only the user: server or detector restart, arming, commits, any sealed window.
