# The opening half hour entered at 09:59: the held-back data (part A) and the forward paper log (part B)

Register rows 298 (part A) and 297 (part B). Family `opening_half_hour_20261204` (the same idea as rows 295 and 296).
Claims `opening_half_hour_sealed_20261204` and `opening_half_hour_forward_20261204`.
Runners `scripts/edge_plan/opening_half_hour_sealed.py` and `scripts/edge_plan/opening_half_hour_forward.py`
(read schedule in `scripts/edge_plan/opening_half_hour_forward_rules.json`).
Drafted 2026-12-04 22:27 ET. FROZEN at the commit that adds this file.

**Nothing in this document has been run on held-back or forward data.**

- Part A waits for the user's explicit go. No bar of the held-back data has been loaded, not even for a count.
- Part B is built and tested but not started. Its nightly hook changes a scheduled job, so it also waits for the user's go.

The user (2026-12-04, about 22:05 ET, after row 296's report): "You see that this is something right?" Row 296's report had offered
the held-back check and a nightly paper log. Neither has been answered, so this file only prepares both.

## 0. What is fixed for both parts

- **The rule** is `rules.IN_BEFORE` of `scripts/edge_plan/opening_half_hour_vault_rules.json`, the rule row 296 confirmed on
  2011-2016 (look 865). It is read from that file and run through the same functions (`opening_half_hour_vault.table` and `rides`;
  hr-022). Nothing is re-fitted.
  - Reading at 09:59:00 ET on the one-minute bars 09:30 to 09:58: the user's ratio, `log((rise / contracts at the ask) / (fall / contracts at the bid))`.
  - Its percentile among the prior 60 sessions' readings (at least 30).
  - Event: top fifth (long) or bottom fifth (short). Enter at the first trade of 09:59.
  - Stop and target 0.25 x ADR20 away; out after 120 minutes.
- **The yardstick** is targets minus stops as a share of trades ("ride": +1 target, -1 stop, 0 neither).
- **The history's effect** is +0.0925: the same rule on 2011-02..2025-05, 1,525 trades, 636 targets, 495 stops, 394 neither
  (2016-2025 look 864: 926 trades, +0.0886; 2011-2016 look 865: 599 trades, +0.0985). One trade's ride has a standard deviation of 0.856.
- **Bucket:** PROP. One trade a day at most, flat by 11:59.
- **Overnight (hr-002):** the rule is about the 09:30 open. Row 295 tested the same reading at the 18:00 reopen: +0.004 on 680
  events, not shown. It does not apply overnight.

## The four zones (the same in both parts)

A small sample cannot give pass or fail, so every read lands in one of four pre-set zones. They are computed from the day-block and
month-block bootstrap of the mean ride (the frozen test's own bootstrap; the harder of the two is used each time).

| Zone | Rule |
|---|---|
| CONFIRMED | one-sided p of "no effect" under the read's alpha, effect at least +0.05, ES positive, dollars positive |
| CONSISTENT WITH ITS HISTORY (forward: TRACKING) | not confirmed, point estimate above zero, the history's +0.0925 still inside the interval |
| UNDECIDED | point estimate at or below zero, the history's +0.0925 still inside the interval |
| WEAKER THAN ITS HISTORY | the whole 90% interval is below +0.0925 |
| NEGATIVE | the whole 90% interval is below zero (a stronger form of WEAKER) |

## Part A. The held-back data (row 298): one look, on the user's go

### A1. Data

- The sealed year 2025-05-17..2026-06-14 plus the months after it through 2026-12-04. The end is pinned (cv-021); the forward log starts 2026-12-07.
- Bars are loaded from 2025-01-01. Sessions before 2025-05-17 give reference readings only; no outcome is computed for them.
- NQ is the test. ES is a condition of CONFIRMED and is reported.
- Two ledger rows are written before anything is loaded: the sealed look (`spendSealedLook`, one per family) and a look for the months after it.

### A2. Tests (2, fixed sequence)

1. **Primary:** the registered events (top and bottom fifth). Alpha 0.05, one-sided.
2. **Secondary:** only the most one-sided tenth (`|percentile - 0.5| >= 0.4`), a band named in rows 295 and 296. It can be called
   CONFIRMED only if the primary is. Otherwise its zone is reported as descriptive.

Reported without a verdict: the next tenth, the middle three fifths, the sealed year and the months after it side by side, long and
short, always-long, the coin-flip placebo.

### A3. Power, stated before the look

About 390 sessions, so about 155 to 175 events. At 165 events the standard error is about 0.067.

| Zone | If the effect is still +0.0925 | If there is no effect |
|---|---|---|
| CONFIRMED ON ITS OWN | about 40% | about 5% |
| CONSISTENT WITH ITS HISTORY | about 52% | about 45% |
| UNDECIDED | about 3% | about 10% |
| WEAKER THAN ITS HISTORY (NEGATIVE inside it) | about 5% | about 40% |

So the look is decisive a bit less than half the time. CONFIRMED and WEAKER are strong evidence (about 8 to 1 each way). CONSISTENT
is almost as likely with no effect as with the full effect: it settles nothing and must not be reported as a pass.
The smallest effect this look would detect 80% of the time is about +0.17.

### A4. Next-step tree (co-022)

- **CONFIRMED ON ITS OWN:** the rule is confirmed on two untouched histories. Next: the paper log (part B), then, on the user's go, a
  Sim1 order form and the evaluation plan (`docs/OPENING_HALF_HOUR_VAULT_PREREG_20261204.md` section 8).
- **CONSISTENT WITH ITS HISTORY:** nothing new is learned about today's market. The 2011-2016 confirmation stands; the paper log
  carries the question. Any evaluation plan uses the history's numbers with that caveat stated.
- **UNDECIDED:** as CONSISTENT, with the plain statement that the last 18 months were flat or down.
- **WEAKER THAN ITS HISTORY or NEGATIVE:** no evaluation plan and no Sim1 form. Autopsy first: is the jump at 10:00:00 smaller
  since 2025 (trade-level, look 863's method), and is it the entry minute or the two hours after that failed? The paper log keeps
  running. The idea is parked, not retired (co-025).

### A5. Guards

- `check` (cv-111) ran the spend's own code path end to end on explore rows 2023-10-25..2025-05-16 as a separate command (look 868):
  383 sessions on NQ and on ES, every column equal to the frozen full-window rule. The script hash is recorded; `run` refuses if any
  of the five code files changed since.
- `run` refuses without `--user-go "<the user's words>"`, and refuses if a result file exists.
- Selftest 4/4 (synthetic): outcomes only inside the window; noise is not called confirmed; a planted effect is; the check path
  cannot load the held-back year.

## Part B. The forward paper log (row 297)

### B1. What is logged

- Every completed session from 2026-12-07 that has a reading, for NQ (the test), ES and RTY (reported).
- Table `open_half_hour_forward`, one row per root per session: the decision columns (reading, percentile, side, event, outer
  tenth, ADR20, entry price), then the outcome (ride, points, the 09:59 bar's high, low and close).
- A row is frozen at its first insert (`ON CONFLICT DO NOTHING`).
- A session is logged only once its two hours are complete in the bars.
- Bars are loaded from 2026-07-01 at the earliest, never the held-back year. Before 2026-12-07 only readings are computed.
- No order, no setup row. Nothing live reads the table.

**Blind rule:** counts only (sessions, events, long, short, outer tenth) go to `public/forward_shadow_counts.json` key `openHalfHour`.
The writer refuses any other field. No outcome is summarised before a read.

### B2. Reads

Each read uses exactly the first N NQ events, logs a FORWARD look first, and can be run once (`... opening_half_hour_forward.py read N`).

| Read | Events | About when | What it can say |
|---|---|---|---|
| Tracking | 40 | 4 to 5 months | TRACKING, UNDECIDED, WEAKER or NEGATIVE only. No confirmation. |
| Full 1 | 107 | 1 year | all zones; CONFIRMED needs one-sided p under 0.005 |
| Full 2 | 214 | 2 years | all zones; p under 0.015 |
| Full 3 | 428 | 4 years | all zones; p under 0.03 |

The three confirmation alphas add to 0.05. The WEAKER alarm is checked at 0.05 at every read, so over four reads it has roughly a
1 in 6 chance of ringing once with the edge intact. It is an alarm, not a verdict.

### B3. Power, stated before the first forward day

- **Forward confirmation alone is slow.** If the effect is still +0.0925, the chance of CONFIRMED is about 7% at 107 events, about
  28% at 214 and about 64% at 428 (selftest S4: 72% on synthetic events). No forward log of this rule can settle it in weeks.
- **A losing stretch is normal.** With the full effect, about one six-week stretch in three ends down (12 events) and about one year
  in eight (107 events). The history's own longest run of stops is 6.
- **The tracking read is a weak detector.** At 40 events WEAKER rings 5% of the time with the edge intact and about 17% with no
  effect.

So the log's jobs are: prove the rule runs clean on live bars, catch a collapse, and build the out-of-sample record. It is not a
six-week pass or fail.

### B4. Next-step tree (co-022) and failure autopsy

- **TRACKING at 40:** continue. With part A not WEAKER, this is the bar proposed to the user for "passed forward" (Option 1): the
  evaluation plan and a Sim1 order form become the user's decision.
- **UNDECIDED at 40:** continue to 107. No new plan starts on it.
- **WEAKER or NEGATIVE at any read:** stop any real-money plan. Autopsy: event rate against the history's 40% of sessions; the entry
  minute against the two hours after; the 10:00:00 jump on trade data; the outer tenth against the rest. Parked, not retired (co-025).
- **CONFIRMED at a full read:** the rule is confirmed forward as well as on two histories.
- **Operations failure** (a night with bars and no row, or an event rate far from 40% after 50 sessions): fix the logger. Rows
  already written stay.
- **Retire rule:** two pre-registered nulls with MDE at most 0.015 ADR20-equivalent (co-025). A small-sample miss is not one.

### B5. Status at the freeze

- Built: the script, the frozen read schedule, the table (empty), the counts key (all zeros).
- Selftest 5/5. Parity (look 866): on the last 60 explore sessions the windowed load gives the frozen full-window rule's rows
  exactly, NQ and ES.
- Dry run 2026-12-04 22:15 ET: bars through 2026-12-04, 91 sessions with a reading in the window, 0 forward sessions.
- **Not started:** the nightly step is not in `scripts/run_daily_calibration.sh`. The Leads card, the research board and the blind
  registry's row map are not wired either.
- Nothing is lost by waiting. The log is computed from completed bars, so sessions from 2026-12-07 are logged whenever the hook is
  added, with the rule frozen at this commit.

Wiring on the user's go:

1. `scripts/run_daily_calibration.sh`, after `scripts/lab/refresh_prices.sh`: the `log` stage (non-fatal), then a second
   `learning_monitor_build.mjs` so the card shows the same night's count.
2. `scripts/lib/blindRegistry.mjs` `STREAM_ROWS`: `openHalfHour: [297]`.
3. `scripts/lib/researchBoard.mjs`: a green item reading `openHalfHour.n` against `openHalfHour.target`.
4. `scripts/lib/leadsWatch.mjs`: the lead's counts and next read.

### B6. Selftests (synthetic only)

1. A 120-day window gives the frozen full-history rule's rows exactly; no row before the first forward day.
2. A session whose two hours are not complete is not logged; the entry bar is the 09:59 bar.
3. Zones and the read schedule: confirmation only at a full read; the three alphas add to 0.05.
4. 428 synthetic events, 40 runs each: the history's effect is CONFIRMED in 72% and WEAKER in 3%; no effect is WEAKER in 78% and
   CONFIRMED in 0%; an effect of -0.20 is NEGATIVE in 100%.
5. Database rows are well formed; the counts merge keeps other keys and refuses any outcome field.

## Amendment A1 to part A (row 298): the tight form is scored in the same look (written 2026-12-05 10:06 ET, before the look; no bar of the held-back data has been loaded)

The user (2026-12-05 ~10:03 ET): "Open the back held data". That is the go for part A. It was given after being told: "its plan
covers the regular form only. If the tight form is a candidate for an evaluation, it should be scored in the same look. I'd add it
in writing before anything is read."

**Why.** Row 306 (look 883, today) confirmed the tight stop and target (+-0.10 ADR20) on 2011-2016. The held-back data can be opened
once. If it is spent on the registered barrier alone, the form the user may take to an evaluation has no reading on today's market.

**What is added (nothing in A1 to A5 changes; the primary and the secondary are computed by the same code as before).**
- **Third reading, the tight form:** the same events and entry (the registered fifth), scored with 0.10 x ADR20, 120 minutes.
- Its zones use its own history: **+0.1390** (minute bars, 2016-2025 +0.1339 on 926 events, look 882; 2011-2016 +0.1469 on 599, look 883).
- It can be called CONFIRMED only if the primary is, and at **alpha 0.025** (half, because it is an added test). Otherwise its
  zone is reported as the secondary's is. WEAKER and NEGATIVE use the same 90% interval rule.
- The look is logged with 3 tests.

**Power, stated before the look.** About 165 events; one tight trade's score has a standard deviation of about 0.99, so the
standard error is about 0.077.

| Tight form's zone | If its effect is still +0.139 | If there is no effect |
|---|---|---|
| CONFIRMED (needs the primary confirmed too) | about 30% (about 44% counting the tight form alone) | about 1 to 2% |
| CONSISTENT or UNDECIDED | about 65% | about 42% |
| WEAKER THAN ITS HISTORY (NEGATIVE inside it) | about 5% | about 56% |

**What each outcome means.**
- Primary WEAKER or NEGATIVE: A4 applies as written (no evaluation plan; autopsy first). The Sim1 orders (row 304, switched on
  after A4 was written) are then put to the user to switch off; the paper log keeps running.
- Tight WEAKER or NEGATIVE while the primary is not: the tight form is dropped as an evaluation candidate; the registered barrier
  stays the only form.
- Tight CONFIRMED: both forms have a reading on today's market; the choice between them is the user's (fee type, time).
- Anything else: nothing new is learned about the tight form; the forward log's bars score it at each read.

Guard: the runner changed, so `check` is re-run as a separate command (cv-111) and the equality check now covers the tight rows too.

