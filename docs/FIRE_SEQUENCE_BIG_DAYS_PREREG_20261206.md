# Does the order of the fires, or the day or week before, raise the odds of a very good day? Plan written before any result (register row 342)

Written 2026-12-06, after 08:48 ET. Families `fire_sequence_big_days_20261206` (Parts A, A2, B) and `day_after_day_shape_10y_20261206`
(Part C). Script `scripts/fire_sim/fire_sequence_big_days.py`.

User, 2026-12-06, after row 341: "Even if there's a pattern along the way, where maybe one set up fires and then a particular second
set up fires and then a particular set up fires, we know there's a higher and higher probability of an extremely positive day?
Especially following another type of day, maybe or type of week, maybe"

## 1. What is asked

1. Within a day: once setup A has fired, then B, then C, are the odds of a very good day higher at each step?
2. Across days: does a very good day tend to follow a particular kind of day or week?

Said plainly before any number: row 341 already showed which sessions were best and worst, so nothing here is a blind test. Parts A
and B are searches on 107 sessions, each judged against a yardstick built for a search. Only Part C (10 years of bars) has real power.

## 2. Data

- Parts A, A2, B: the fire table saved by row 341 (`scratch/fire_sim/big_days_anatomy/fires_masked.parquet`, 10,660 real fires on 107
  sessions, 2026-07-09..2026-12-04, one MNQ, fire_sim dollars; blind forward streams are already without dollars) and its day table
  (`days.parquet`). No bar is read again for these parts.
- Part C: NQ stitched 1-minute bars 2016-09..2025-05-16 only (the held-back year, the months after it and 2010-2016 are not loaded),
  through the same day-shape function row 341 used (`big_days_anatomy.day_table`; hr-022).
- The pool of setups grew from about 33 to about 150 fires a session (hr-063). Every comparison is therefore made inside the same
  calendar month (December's 4 sessions join November): a fire sequence that only exists late in the window gets no credit for the
  larger dollars of late sessions.

## 3. Part A: fire sequences (a search)

- A fire's name is its level family and side (for example `PD:S`, `IB:L`). A chain is 1, 2 or 3 different names in strict time order;
  it is complete at the earliest fire that completes it. Kept: chains complete on at least 15 sessions in at least 3 of the 5 months.
- Outcome a trader could still act on: the dollars of every fire from the completing fire on, to the end of the session ("rest of the
  day"). Score z = that sum against the same clock time on the other sessions of the same month (their mean and spread; capped at 3).
  Also counted: rest of the day in the top fifth, and in the bottom fifth, of the month at that clock time (both ends, always).
- A chain's strength T = mean z times the square root of its sessions.
- Yardstick for a search: (1) outcomes swapped among sessions inside the month, 1,000 times; (2) every session's sign flipped at
  random, 1,000 times (keeps "this chain marks a busy day", removes direction). Each time the largest T over all chains is kept. The
  stricter of the two decides.
- PASS: the best chain's T is above the 95th percentile of the largest T under the stricter yardstick. Reported beside it: how many
  chains have T of 2.5 or more against the same count under the yardsticks; the same on the losing side; for the best five 3-step
  chains the ladder A, A then B, A then B then C (sessions, z, top-fifth and bottom-fifth share); whole-day top-fifth share; the
  split before and after 2026-10-12 (hr-061).

## 4. Part A2: the staircase (one test, written from row 341's finding that one-way days pay the side going with the day)

- A fire's travel direction is the way price moved to reach it: against the trade side for a fade, with it otherwise.
- Before each fire (earlier fires only): levels reached going up and going down so far in the session. Lean = (up - down) / (up + down),
  read once at least 5 different levels have been reached. One-sided = lean of 2/3 or more either way; mixed = under 1/3.
- Test (one-sided): in the one-sided state, dollars a fire on the side of the lean minus dollars a fire against it is above zero.
  Sessions are the unit (sessions resampled in blocks, the kit's stationary index). p < 0.05 passes.
- Reported: the same by state (mixed, leaning, one-sided), for fades and other fires apart, before and after 2026-10-12.

## 5. Part B: the day before and the week before (paper account, 107 sessions, 21 weeks)

Outcome: the session's dollars against the other sessions of its month (z), and the share of top-fifth sessions (20 of 107).
Eleven listed splits, two-sided, Holm at 0.10:
- prior session: kept going (top third of the one-way score) vs came back (bottom third); up vs down; large vs small range (thirds);
  balanced shape (D) vs lopsided (P or b); the account's own prior session up vs down; after a top-fifth session vs the rest; after a
  bottom-fifth session vs the rest.
- prior calendar week (at least 4 sessions): up vs down; one-way week (net move over the sum of daily moves, top half) vs back and
  forth; large vs small daily ranges (halves); the account's own prior week up vs down. Weeks are the unit for these four.

## 6. Part C: 10 years of bars: what kind of day or week comes before a one-way day (7 tests, Holm at 0.10)

Row 341: the paper account's best days are one-way days (the range hardly matters). So the powered form of question 2 is whether a
one-way day follows a particular kind of day or week. Outcome: the session's one-way score (close minus open over the range, cash
hours), NYSE sessions 2016-10..2025-05-16. Splits: the first four prior-session splits and the first three prior-week splits of Part B.
Read pooled, with 2016-2022 and 2023-2025 side by side. Reported, not gating: the size of the day's move as a second outcome; the
top-fifth one-way share in each group; a slid-calendar placebo (the session 21 sessions earlier in place of the prior one).
USEFUL means: passes Holm AND the top-fifth one-way share moves from 20% to 27% or more, or to 13% or less, in both periods.

## 7. Power and odds, said before the read

- Part A: with 15 to 40 sessions a chain, the search-wide bar sits near T of 3.5 to 4, so a chain needs a mean z near 0.7 or more.
  PASS about 1 in 10.
- Part A2: one test on a few thousand fires, sessions the unit. PASS about 1 in 4.
- Part B: thirds of about 35 sessions resolve only a difference of about 0.6 of a session's usual spread; halves of 10 weeks resolve
  about 1.0. With 11 splits, one raw p under 0.05 is expected by luck about 4 times in 10. A Holm PASS about 1 in 10.
- Part C: about 2,150 sessions; thirds resolve a difference of about 0.04 in the one-way score. A Holm pass about 1 in 2 (the market
  has slow regimes); USEFUL about 1 in 6.

## 8. What each outcome means (next-step tree)

- A chain PASSES: it is a lead, not a rule. Next: the same chain on the sessions from 2026-12-07 on, read once at 30 completions,
  counted in the paper log only. No Sim1 change.
- Staircase PASSES: next is the same staircase built from price and levels on the 10-year bars (its own registered row), because fires
  only exist for five months.
- Part B or C USEFUL: a day-before flag on the Models card (log only, built on the user's go), read forward.
- Nothing passes: the write-up says for each part what could not be shown and how large an effect the data could have seen. The idea
  is parked, not retired (co-025); it comes back with a new kind of sequence from the user or with a year of fires.
- Autopsy if it fails: which yardstick the best chain fell short of and by how much; whether both ends moved together (a busy-day
  marker) or one end only.

## 9. Amendment log

- 2026-12-06, after 08:48 ET, counts-only step (no dollar figure read): 107 sessions, 10,660 fires, 50 fire names kept; 98,528 chains
  seen, 10,493 kept (50 one-step, 974 two-step, 9,469 three-step; 242,414 completions). Staircase: the one-sided state (lean of 2/3 or
  more) holds only 74 fires on 15 sessions, because most sessions reach levels from both directions. The Part A2 test therefore reads
  a lean of 1/3 or more either way (959 fires on about 80 sessions: 402 on the side of the lean, 557 against). Odds restated: staircase
  PASS about 1 in 6. Nothing else changes.
