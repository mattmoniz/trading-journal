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
- 2026-12-06, at the run: the first run stopped in Part C on a loader call (it returns two values) before any figure was printed or
  saved; fixed and rerun. Both looks were logged once (984, 985).

## 10. Result (looks 984 and 985, 2026-12-06 about 09:00 ET; `scratch/fire_sim/fire_sequence/result.json`, `audit.json`)

By the frozen rules: Part A NOT PASSED (a lean), Part A2 NOT SHOWN, Part B nothing passes, Part C two splits pass Holm and neither is
large enough to be USEFUL.

### Part A: fire sequences (10,493 chains: 50 one-step, 974 two-step, 9,469 three-step)

- Best chain: `GLOBEX:S > OR15:S > FAILED:S`, T 3.99 on 20 sessions (rest of the day in its month's top fifth 50% against 18%
  expected, bottom fifth 5%). Search-wide p 0.057 with outcomes swapped inside the month (bar 4.02) and 0.45 with session signs flipped
  (bar 5.36). The stricter decides: not passed.
- Worst chain: `PW:L > RTH:L > FLOOR:L`, T -4.65 on 21 sessions (bottom fifth 57% against 19%, top fifth 14%). Search-wide p 0.003
  (swap) and 0.17 (flip).
- Both ends move together: 110 chains at T of 2.5 or more and 115 at -2.5 or less, against medians of 25 and 26 under the swap
  (95th percentile 119 and 137) and 81 and 78 under the flip (95th percentile 959 and 912). The chains overlap heavily: 31 sessions
  are behind the best 8 chains and 40 behind the worst 5.
- "Higher and higher": of the 9,469 three-step chains, 2,714 rise at each step and 1,734 fall at each step (difference p 0.18 swap,
  0.34 flip; 300 shuffles each, added after the read). Not beyond luck.

| The two cores (brute-force recount agrees) | Sessions | Rest of the day, top fifth | Bottom fifth | Rest of the day against the month's same clock | Whole day top / bottom fifth |
|---|---|---|---|---|---|
| OR15 short fires | 39 | 33% | 15% | +$92 against -$113 | 26% / 13% |
| ... then a FAILED short | 22 | 45% | 9% | +$385 against -$134 | 32% / 14% |
| ... then an IB short | 17 | 59% | 12% | +$360 against -$133 | 35% / 18% |
| Mirror image (OR15 long, FAILED long, IB long) | 21 | 29% | 29% | -$132 against -$134 | 24% / 24% |
| RTH long then FLOOR long | 43 | 26% | 33% | -$235 against -$99 | 12% / 28% |
| PW long, then RTH long, then FLOOR long | 21 | 14% | 57% | -$483 against -$67 | 5% / 43% |
| Mirror image (PW short, RTH short, FLOOR short) | 11 | 18% | 27% | -$70 against -$131 | 18% / 18% |

- Good core: after it the rest of the day paid on both sides (long fires +$204, short fires +$181 a session). Its sessions opened lower
  55% of the time (all sessions 34%), which is row 341's lead again; they were not more one-way (0.46 against 0.44). Top-fifth share
  2 of 9 before 2026-10-12 and 8 of 13 after. The mirror image shows a busy day (33% top, 21% bottom after two steps), not a good one.
- Bad core: long fades stacking at lower supports by midday; the loss afterwards is from long fires (-$427 of -$483). Bottom-fifth
  share 8 of 12 before 2026-10-12 and 4 of 9 after. Its sessions opened HIGHER 57% of the time (all sessions 32%). The mirror image
  (shorts stacking into a rise, 11 sessions) shows nothing. This fits the account's whole period (longs -$20,865, shorts -$1,523).

### Part A2: the staircase

Not shown. With a lean of 1/3 or more (959 fires, 82 sessions): fires on the side of the lean +$3.0 a fire, against it +$4.0,
difference -$0.9 (p 0.54, 90% band -16 to +13). The 2/3 state: +$15.9 on 74 fires (p 0.24). Counting levels reached does not tell
which side the rest of the day pays.

### Part B: the day before and the week before, on the account

Nothing passes Holm at 0.10. Prior session kept going vs came back: z -0.20 vs +0.11 (p 0.22); up vs down +0.11 vs -0.09 (p 0.36);
large vs small range p 0.84; balanced vs lopsided p 0.29; the account's own prior session p 0.67; after a top-fifth session p 0.65;
after a bottom-fifth session -0.25 vs +0.06 (p 0.30). Prior week up vs down: +0.19 vs -0.30 (raw p 0.011, Holm 0.12; bottom-fifth
sessions 11% vs 31%; 11 and 9 weeks). The account's own prior week up vs down: -0.21 vs +0.24 (raw p 0.020, Holm 0.20). With 11 splits
about one raw p under 0.05 is expected by luck every other time. Description: after the 9 down weeks the sessions were less one-way
(0.40 against 0.48) and the account lost $474 a session against $47 after up weeks.

### Part C: 10 years of bars (2,168 NYSE sessions, 2016-10-03..2025-05-16)

| One-way score of the day | Pooled | 2016-2022 | 2023-2025 | Top-fifth one-way days |
|---|---|---|---|---|
| After a DOWN week vs after an up week | 0.514 vs 0.461 (p 0.001, Holm 0.007) | 0.512 vs 0.462 (p 0.001) | 0.518 vs 0.459 (p 0.008) | 22% vs 18% (2023-25: 25% vs 16%) |
| After a day that kept going vs one that came back | 0.462 vs 0.500 (p 0.006, Holm 0.036) | 0.454 vs 0.501 (p 0.005) | 0.481 vs 0.496 (p 0.57) | 17% vs 22% |

- After a down week the day's move is also about a quarter larger (0.61 against 0.49 of the usual range). A second method (daily bars
  cut straight from the stitched file by New York time, week direction in points) gives the same means and the same sign in 10 of
  10 calendar years.
- After a one-way day the next day is slightly less one-way; the slid calendar shows nothing (+0.012, p 0.39), so it is the day
  before and not a slow regime. It is gone in 2023-2025 (8 of 10 years by the second method; 2023 and 2025 flat).
- Prior day's direction, range and shape, the prior week's one-way share and its ranges: nothing (Holm 1.0).
- USEFUL bar (top-fifth share to 27% or 13% in both periods): not met by any split.

### What could not be shown, and what the data could have seen

- A chain needed a mean z of about 1.2 on 20 sessions to clear the stricter bar; the best had 0.89. Five months cannot separate "this
  chain marks a good day" from "this chain marks a busy day" for an effect of this size.
- Part B could only see a difference of about 0.6 of a session's usual spread (thirds) or about 1.0 (weeks).
- Part C could see 0.04 in the one-way score and found 0.05: real and small.

### Autopsy and next steps (parked, not retired)

- The idea as asked (a sequence that raises the odds step by step) is not shown and not ruled out. What the read adds: the good
  sequence is short-side fires early in the day on a day that opened lower; the bad one is long fades stacking at lower supports.
- FORWARD COUNT, FROZEN NOW (no build, nothing live): the two cores are read once more on the paper account's sessions after
  2026-12-04. Good core (`OR15:S > FAILED:S`): at 12 new completions it HELD if 5 or more rest-of-days are in their month's top
  fifth at that clock time (6 in 100 by luck; 70 in 100 if the 45% is real; about 28 in 100 if the true share is 30%). Bad core
  (`PW:L > RTH:L > FLOOR:L`): at 12 new completions it HELD if 5 or more are in the bottom fifth. Count checked at the end of
  January 2027; run by hand with this script on a rebuilt fire table (blind types dropped as before).
- If the good core holds: a log-only tag on the Models card (the user's go), then a size rule test. If the bad core holds: a
  "no more long fades today" test on the paper account, judged with the other trade-prevention gates (hr-073).
- Part C next test: whether "last week was down" adds to the existing move-size forecast on the 10-year bars (its own registered row).
