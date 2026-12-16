# Row 602 prereg: three more scheduled releases on rule-built dates (FOMC minutes, Conference Board confidence, Philly Fed)

Frozen 2026-12-15 20:22 ET, before any price outcome of these dates is read. Register row 602; family / claim `release_more_20261215`; script `scripts/edge_plan/release_more.py`.

## Why

On 2026-12-15 the user said that many more important dates should be checked, Fed and FOMC among them, and pointed to the St. Louis Fed release calendar. Fed decisions (FOMC) were already in rows 592-601: 81 cells, no pass, 9 trial cells paper-logged. Three widely watched releases are still missing. Their dates follow a published rule, so they can be built without a new download. The St. Louis Fed site reset every direct download this evening.

## Releases and rule dates (New York clocks)

| Code | Release | Rule | Clock |
|---|---|---|---|
| FOMC_MIN | Minutes of the FOMC meeting | scheduled decision date (calendar.csv FOMC rows) + 21 days | 14:00 |
| CONFBOARD | Conference Board consumer confidence | last Tuesday of the month | 10:00 |
| PHILLY | Philadelphia Fed manufacturing survey | 3rd Thursday of the month | 08:30 |

A rule date that is wrong (holiday shift, an early-December release) only dilutes the effect, which biases toward a null.

## Calendar and control days

- Base calendar: `release_ism.calendar()` (rows 592-596 reports plus ISM), with CLAIMS rows REMOVED and the three new codes added. The ordinary-day pool for each report is the same-weekday days with no listed report at its clock.
- Philly Fed always lands on a jobless-claims Thursday. Removing CLAIMS makes PHILLY's control the other Thursdays, which carry claims too. PHILLY therefore measures the Philly Thursday over and above an ordinary claims Thursday.
- Dropping CLAIMS touches only the 08:30 pools, and PHILLY is the only 08:30 report in this run.

## Step A: volume check (no prices)

`release_more.py check`: the ES 1-minute volume ratio at the release minute on rule dates vs ordinary days, and for PHILLY vs other claims Thursdays.

Frozen keep rule: a code stays in the counted test if its median ratio is at least 1.20 x the control median. Any code that fails is dropped and reported, never rescued.

## Step B: the counted test

Machinery: `release_windows.run_all`, unchanged (row 595 rules, hr-022), with `seed_tag` 602.
- Windows: the row 595 eight (WINDOWS_ALL) plus OVERNIGHT (row 601): 9 windows.
- Markets: the nine.
- Data to 2025-05-16 only. PICK runs to 2021-12-31, CHECK from 2022-01-01 to 2025-05-16.
- Verdicts: PASS = CHECK t above the null's q90 of the family max (K random-date masks), both halves > 0 and $ > 0. LEAN = the t >= 2 count is above the null's q90. Otherwise NOT SHOWN.
- Trial cells ($ > 0, both halves > 0, t >= 1) are frozen to `scripts/edge_plan/data/release_more_trial_cells_20261215.json` and added to the nightly paper log (`release_windows_forward.py`).
- The held-back window (2025-05-17 onward) stays unread without the user's go.

## Context splits (standing user rule)

The volatility and relative-volume context splits are described beside the result, never counted, and judged only on forward data.
