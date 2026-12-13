# Tussle studio scenarios: practice sets and the practice / test split (written 2026-12-12 10:01 ET, before any set was drawn)

Not a test. This note fixes how the replay studio's practice sets are drawn, so a later formal test of the user's marks or of a scenario never reuses a box or day the user has practised on.

Sources:
- the user's ask: "select the scenario the studio works from" and "OK" to Neon's plan;
- Neon (Medium) design answer: `scratch/tape_state/tussle_studio_h/neon_scenarios_20261212.md`.
- Artifact: claude.ai "Tussle studio" (slug ce5c74c6-9bb2-4d7e-83d0-7a39d0f29aee).
- Scripts: `scripts/tape_state/tussle_studio_export.py` (10:00 set, page data) and `scripts/tape_state/tussle_studio_scenarios.py` (scenario sets).

## Practice / test split (frozen now)
- **Days in scope:** NQ RTH row-453 v2 boxes, 2016-10 to 2026-12. Two kinds of day are never used:
  - the sealed window (2025-05-17 .. 2026-06-14);
  - the 97 replay-picker days.
- **Split by calendar month:** a month is PRACTICE when `int(md5('tstudio-20261212|' + 'YYYY-MM').hexdigest(), 16) % 2 == 0`, else TEST. Whole months keep a day's neighbours together.
- **Scenario sets** draw only from PRACTICE months.
- **The first 10:00 set** (30 boxes, drawn 2026-12-12 09:36 before this split) drew from all months. Its days are written to `scratch/tape_state/tussle_studio/shown_days_private.json` and are excluded from any later test, whatever month they fall in.
- **Every day any set shows** is appended to that file. A later formal test uses TEST months only, minus every shown day.

## Scenarios (all NQ RTH; box set time t0 = window start + 19 min)
- **Clock window and stratification.** Scenarios 1-6 use boxes that set between 09:45 and 14:30 ET. Each set has 10 boxes from each of three strata: 09:45-10:59, 11:00-12:29 and 12:30-14:30.
- **Draw rules.** At most 1 box per day across ALL sets (sets are disjoint by day) and at most 4 boxes per calendar year per set. Order is random with seed 20261212 + set index.
- **No lookahead.** Every cut-off is a percentile over the trailing 252 distinct box-days before the box's own day (unsealed rows only), with at least 40 reference values. Nothing after t0 is used.

| id | name | rule at t0 |
|---|---|---|
| base | Any box (control) | no filter |
| level | Level fight | a prior-RTH high/low/close, overnight high/low (18:00-09:29) or the 09:30 open lies in [lo - b, hi + b] |
| open | Middle of nowhere | none of those levels in [lo - b, hi + b], and abs(MOM60) >= trailing 60th percentile |
| fresh | Fresh move | session range so far / ADR20 <= trailing 35th percentile for the same 30-min clock bucket, and abs(DAY) <= that bucket's 50th percentile |
| late | Stretched day | session range so far / ADR20 >= trailing 75th percentile for the same 30-min clock bucket |
| vxn | Wide expected day | prior-day VXN close >= its trailing 252-day 70th percentile |

The first set stays in the studio as "10:00 hour (first set)".

Notes on the measures:
- Session range so far is the full session from 18:00 to t0, matching ADR20, which is the 20-day mean full-session range.
- Thin walls are volume-profile shelf edges: `level_fight_shelves.day_levels`, the same function as the replay picker.
  - Prior RTH profile (PD) edges are shown from the first bar.
  - Overnight profile (ON) edges are shown only from 09:30.
  - ADR20 is passed from the box file, a documented deviation from `picker_lasthere.adr20`: same definition, but evening-missing days are excluded.

## Reading the marks
30 boxes per set is practice only.
- **A scenario comparison** needs a pre-registered test on TEST months with at least 60 taken marks per arm (Neon), on boxes never shown in practice.
- **No scenario leaderboard** is shown with a win rate.
