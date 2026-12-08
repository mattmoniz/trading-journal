# J246 (Hydrogen Medium, worker build): gold and crude stage G, levels the market made itself. Build, run, report. Described only.

Plan: docs/GOLD_CRUDE_STUDY_SCOPE_20261208.md, section 11 (stage G: G1, G2) is the frozen definition, plus G4 below (added after stage D, section 12). G3 is NOT in this job. Do not add cuts, do not drop any. Claude audits every number. IMPORT from your audited `scripts/gold_crude/stage_d.py` (`find_touch`, `touch_flow`, `assign_thirds`, `round_tick`, `summarize_series`, `summarize_diff`, `flat_row`, `ROUND_STEP`, `FLOW_START`) and `stage_c.py` / `stage_ab.py` as stage D does; do not copy, do not edit existing files.

## Hard rules: identical to J244 (DISCOVERY only through `stage_c.load_bars`, touches on trade dates 2011-03-01..2018-12-31, no tick files, guard.sh 2000 foreground one run at a time, no database / network / git / agents / `--help`), with `assert os.path.exists('scratch/gold_crude/stage_g_look.txt')` at the start of `run` and its content stored as `look`. 90% ranges only through `stage_c.ci90` on per-trade-date series. If something cannot be done as written or looks wrong, say so; do not guess.

## Levels for a usable trade date d (prior trade date: same contract, at least 300 bars, as in stage D)
- `PDH`, `PDL`: the prior trade date's high and low (minutes 0..1379). `PSET`: the prior date's close of the last bar starting before the settlement time (GC 13:30, CL 14:30 ET).
- `ONH`, `ONL`: high and low of date d's own minutes 0 .. pit0-1 (at least 60 bars there, else none).
- `IBH`, `IBL`: high and low of minutes pit0 .. pit0+59 of date d.
Pit block as in stage C (GC 08:20-13:30, CL 09:00-14:30). Touch scan window: `PDH`, `PDL`, `PSET`, `ONH`, `ONL` from pit0 to pit1; `IBH`, `IBL` from pit0+60 to pit1. Touch rule, approach side s, decision at the touch minute's close, `touched_before_pit` flag (for the three prior-day levels), `rej_h = -s * (P[k+h] - P[k])` for h in (5, 15, 30, 60): exactly as stage D (`find_touch` with the scan window passed in).

## Pseudo-levels
For each date and each real level, 10 copies shifted by `sign * u * adr20[d]`, u uniform in [0.12, 0.45], from `np.random.default_rng(int(YYYYMMDD) * 100 + 10 * level_index + j)`; rounded to the tick; dropped if within `0.06 * adr20[d]` of ANY of the day's seven real levels, or within 3 ticks of a round number (`ROUND_STEP`). Each pseudo-level keeps its parent's scan window and kind. Excess = real minus the mean of pseudo touches of the SAME KIND GROUP (prior-day = PDH / PDL / PSET; overnight = ONH / ONL; first-hour = IBH / IBL) in the same (ET clock hour, approach side) cell; a cell under 30 pseudo touches: drop the real touch, count it.

## Tables per market (every row: events, trade dates, mean dollars gross on one micro, share > 0, 90% range, the two halves' means; beside each excess row the raw real mean and raw pseudo mean)
- **G1 fade:** excess `rej_h` at 5 / 15 / 30 / 60 for each of the seven levels, and for each level by approach side at h = 15 and 30.
- **G2 break:** after a touch at minute k with side s, the first minute m in k .. k+30 (inside the scan window) that has a bar and closes beyond the level by at least one tick in the approach direction (`s * (P[m] - X) >= tick`); entry `P[m]`; `brk_h = s * (P[m+h] - P[m])` for h in (15, 30, 60); drop if m+60 > 1379. Excess over pseudo breaks (same kind group, hour of m, side). Per level: touches, share with a break, mean minutes from touch to break, and the excess rows.
- **G4 flow before the touch (added after stage D):** `flow_pre` (5 minutes before the touch minute, signed with the approach, `touch_flow`; GC dates from 2012, CL from 2013), thirds by `assign_thirds` within kind (real with real, pseudo with pseudo, all seven levels pooled): mean `rej_15`, `rej_30` in the top and bottom third, and top minus bottom (per-date means on dates having both), real and pseudo; the same for each kind group, real only.
- Counts: dates with levels, touches per level, pseudo kept / dropped by reason, real touches dropped for thin cells.

## Write
- `scripts/gold_crude/stage_g.py` (`selftest`, `run`; under 340 lines). `selftest`: the seven levels on a hand-made two-day series (overnight and first-hour windows end where they should); an `IBH` touch cannot occur before pit0+60; the break rule (a close exactly at the level is not a break; one tick beyond is); `brk_h` sign; no bar after m+h changes `brk_h`; a pseudo-level too close to any real level is dropped.
- `reports/gold_crude_stage_g_2026-12-08.json` (every number, `look`) and `.md` (tables; at most 250 words of prose; no word on tradability).

## Report back (at most 250 words)
Paths; selftest; counts; the 8 rows with the largest |mean| / half-width with their dollars and both halves; anything wrong, unsure or not done. About 110 rows: about 11 will exclude zero by chance; call nothing a finding.
