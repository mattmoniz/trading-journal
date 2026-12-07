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

## RESULT of part A (row 298): the held-back data, ONE look (sealed look 888 + post-sealed look 889, 2026-12-05 10:07 ET; audit look 890; written 10:10)

User go: "Open the back held data". Amendment A1 was committed at 10:07:02 (git 0ae2a4fd), the check was re-run as a separate command
(equality with the frozen full-window rule on 383 explore sessions, both forms, NQ and ES), then the look ran at 10:07:06.

382 sessions with a reading, 2025-05-19 to 2026-12-04; 164 events (the plan said about 165). ADR20 median 441 points.

| NQ events, held-back data | Events | Target / stop / neither | Targets minus stops (90%) | Chance of this if there were no effect | Chance its history's effect is still inside | Dollars a trade, 1 MNQ: as traded / ADR20 638 / 910 | ES | ZONE |
|---|---|---|---|---|---|---|---|---|
| **Primary: registered +-0.25** | 164 | 62 / 57 / 45 | **+0.030** (-0.079, +0.140) | p 0.36 | 0.21 (history +0.0925) | +1.33 / +12.24 / +18.32 | +0.043 (163) | **CONSISTENT WITH ITS HISTORY** |
| Secondary: most one-sided tenth | 93 | 34 / 30 / 29 | +0.043 (-0.097, +0.183) | p 0.35 | 0.29 | +11.66 / +24.08 / +35.22 | +0.140 (93) | CONSISTENT WITH ITS HISTORY |
| **Tight +-0.10 (amendment A1)** | 164 | 82 / 82 / 0 | **0.000** (-0.134, +0.122) | p 0.53 | 0.039 (history +0.139) | -5.57 / -2.00 / -2.00 | +0.098 (163) | **WEAKER THAN ITS HISTORY** |

Also: next tenth +0.014 (71); middle three fifths -0.073 (218); long +0.012 (82) / short +0.049 (82); always long -0.018;
a coin-flip direction does as well or better 37% of the time.

**The two parts.** The sealed year (to 2026-06-14): registered +0.080 on 113 (45 / 36 / 32, +14.52 USD a trade as traded), tight
+0.009 (57 / 56). The months after it (2026-06-15 to 12-04): registered **-0.078** on 51 (17 / 21 / 13, **-27.88 USD a trade as
traded**), tight -0.020 (25 / 26). By quarter the registered form reads +0.20 (10), +0.06, 0.00, +0.21, -0.16, -0.09, +0.21 (14):
no trend, a flat mix.

**Reading, by the rules written before the look.**
1. **Registered form: CONSISTENT WITH ITS HISTORY. This is not a pass.** A3 said so in advance: this zone is almost as likely
   with no effect (about 45%) as with the full effect (about 52%). The point estimate is a third of the history's and is the
   kind of number "no effect" produces most often. The history's +0.0925 is still inside the interval. A4: nothing new is
   learned about today's market; the 2011-2016 confirmation stands; the paper log carries the question; any evaluation plan
   would be using the history's numbers with this caveat.
2. **Tight form: WEAKER THAN ITS HISTORY** (stated beforehand: about 5% if its edge were intact, about 56% if there were none).
   Amendment A1: **the tight form is dropped as an evaluation candidate; the registered barrier is the only form.** Row 306's
   confirmation on 2011-2016 stands as a fact about that history; it did not carry to the last 18 months.
3. Read together: what is missing in the last 18 months is mostly the FAST part. The tight trade lives in the first minutes
   after 10:00 and scored exactly zero; the registered trade kept a small positive from the rest of the two hours. Whether the
   10:00:00 push in the opening's direction has gone is the autopsy A4 names; it needs the held-back bars read again, so it
   waits for the user's go.

**Audit (look 890; from the saved rides of the look, no held-back bar read again).**
- **Flat stretches this long are part of the rule's own history.** In 2011-2025, of the 1,362 runs of 164 events in a row, 11.5%
  scored at or below +0.030 for the registered form (lowest -0.018, Dec 2022 to Jun 2024) and 12.6% at or below zero for the tight
  form (lowest -0.073, Nov 2015 to Aug 2017). So about 1 stretch in 8 looked like this inside a history that still netted
  +0.0925 and +0.139. For the registered form that is no more than chance alone gives at this sample size (about 1 in 6);
  for the tight form chance alone gives about 1 in 28, so the tight form's results come in lumps.
- The last months' -0.078 on 51 events: 4% of the history's 51-event runs were that low or lower (lowest -0.176).
- Registered against tight on the same 164 days: both won 42, both lost 39, 38 opposite, 45 where the registered trade timed out.
- Before costs the registered form made +0.011 of a day's range a trade; the tight form 0.000.

**Where this leaves it.** The rule is confirmed on 2011-2016 and unproven on today's market: the last 18 months neither confirm
nor reject the registered form, and they reject the tight form's size. No evaluation is supported by this look. The forward paper
log (row 297, on since today) and the Sim1 orders (row 304, registered barrier, simulated money) continue; neither changes.
The bar proposed in B4 for "passed forward" ("part A not WEAKER" plus TRACKING at 40) is formally still open for the registered
form, but after this result TRACKING at 40 is too easy a bar to spend money on (with no effect it happens about 4 times in 10);
the full read at 107 events is the first one that can tell. That choice is the user's.

## Autopsy of part A: is the 10:00 push still there? Plan (written 2026-12-05 10:36 ET, before the held-back trades are read)

User (about 10:35 ET, after the recommendation): "Go". This reads the held-back period a SECOND time, from the raw trades. The one clean
look is spent (888 / 889), so this is a diagnosis, post hoc by construction: it cannot confirm or reject the rule. It can say which
of two stories the last 18 months fit.

**What is measured, the same way on both periods** (functions of `opening_half_hour_why.py`, look 863's method; the registered
minute-bar events on both sides):
- History: 2016-09 to 2025-05, from the per-second grids look 863 saved (no trade file is read again).
- Held-back: 2025-05-19 to 2026-12-04, the per-second grid 09:40 to 10:35 and the exact trade-level rides, one day at a time.

1. **Primary: the first second after 10:00:00 on event days.** Share of days it goes the opening's way among days it moves;
   mean signed move as a share of ADR20.
2. The signed path from just before 10:00:00 to 1 s, 60 s, 120 s, 10 min, 35 min; and the 09:59 minute itself.
3. Exact-fill rides entered at 09:59:00, 10:00:00, 10:01, 10:02, both barriers: is it the entry minute or the later hours?
4. Whether a burst of trades still lands in the 10:00:00 second, and the first second by year 2016 to 2026 (trend or sudden stop).

**Reading, fixed now.** With p_hist = the history's share on event days and a 90% interval for the held-back share:
- **INTACT:** the interval contains p_hist and excludes one half. The mechanism is alive; the last 18 months are a flat stretch
  in the two hours after it.
- **GONE:** the interval contains one half and excludes p_hist. The fast part of the edge has stopped.
- **IN BETWEEN:** anything else (weakened, or too noisy to call).

**Power.** About 164 event days; if the share is still about 0.7 the standard error is about 0.04, so 0.7 and 0.5 are about five
standard errors apart: INTACT and GONE are told apart about 19 times in 20.

**What each reading leads to.** INTACT: keep the rule on Sim1 and the paper log; the user's bar for any evaluation becomes
execution on Sim1 plus the paper log not WEAKER (their call). GONE: the rule stays on the paper log only as a record; it is no
longer an evaluation candidate; the next search avoids clock quirks. IN BETWEEN: treated as GONE for money, as INTACT for logging.

## Autopsy RESULT: on NQ the 10:00 push is INTACT (look 891, 2026-12-05 10:37 ET, a second read of the held-back trades; written 10:39)

All 382 NQ and 384 ES held-back sessions had a usable trade file. History side: the saved grids of look 863 with the registered
minute-bar events (923 NQ event days; exact fills at 09:59:00 give +0.088 and +0.139 for the two barriers, the same as the bars).

| Event days | First second after 10:00:00: with / against / flat | Share with the opening (90%) | Mean move, % of ADR20 |
|---|---|---|---|
| NQ history 2016-09 to 2025-05 | 620 / 251 / 52 | 0.712 (0.686, 0.736) | +0.66 |
| **NQ held-back 2025-05 to 2026-12** | **110 / 49 / 5** | **0.692 (0.629, 0.748)** | **+0.67** (se 0.16) |
| ES history | 519 / 199 / 200 | 0.723 (0.695, 0.749) | +0.61 |
| ES held-back | 86 / 57 / 20 | 0.601 (0.533, 0.666) | +0.30 (se 0.17) |

**Reading by the rule fixed beforehand: NQ INTACT** (the interval contains the history's 0.712 and excludes one half).
ES, reported: IN BETWEEN.

- **The push is the same size and as frequent as it was.** Ordinary (non-event) days are near a coin flip on both periods
  (0.546 history, 0.522 held-back), so the push still belongs to one-sided openings. A burst of trades still lands in the
  10:00:00 second (median 8 times a normal second; 6.6 in the history).
- **By year it is softer in 2026.** NQ share with: 2021 0.85, 2022 0.81, 2023 0.75, 2024 0.66, 2025 to May 0.65, 2025 held-back
  part 0.79 (53 / 14), **2026 0.62 (57 / 35; 90% 0.53 to 0.70)**, about where 2017 and 2018 were (0.61, 0.62). ES 2026 is
  0.47 (38 / 43): a coin flip this year. Watch this, it is the earliest warning available.
- **Where the last 18 months differ from the history (NQ event days, % of ADR20 from just before 10:00:00; held-back se):**
  1 s +0.67 (0.16) against +0.66; 2 min +0.88 (0.54) against +1.21; 10 min -0.39 (0.88) against +1.03; 35 min +1.10 (1.54)
  against +2.53. The 09:59 minute itself: +0.53 (0.24) against -0.01. So the follow-through after the first two minutes was
  lower, but no figure is more than about 1.6 standard errors from its history: lower, not distinguishable from an ordinary
  flat stretch. A little of the move now arrives in the minute before 10:00 (about 2 standard errors), which an entry at
  09:59:00 still holds.
- **Exact fills by entry time, held-back (history):** +-0.25: 09:59:00 +0.030 (+0.088), 10:00:00 +0.018 (+0.109), 10:01 -0.030
  (+0.076), 10:02 -0.037 (+0.037). +-0.10: 0.000 (+0.139), -0.030 (+0.145), -0.024 (+0.083), +0.037 (+0.050).

**Correction to the result section above.** Item 3 there said "what is missing in the last 18 months is mostly the FAST part".
The trades say otherwise: the first second is intact and the first two minutes are close to the history. What was lower is the
follow-through from about two minutes out, within noise. The tight form scored zero because its trades (5 to 7 minutes) end
inside that stretch, not because the 10:00 push stopped.

**What it leads to (fixed beforehand, INTACT).** The mechanism is alive; the last 18 months fit a flat stretch in the two hours
after it. The rule stays on Sim1 and the paper log. The bar for any evaluation becomes execution on Sim1 plus the paper log not
WEAKER: the user's call, not made here. The tight form stays dropped (its WEAKER zone is a pre-registered result; this diagnosis
does not reverse it). This is a post hoc diagnosis: it does not confirm the rule on today's market.

**A faster health check than profit, offered to the user:** count, on each event day, whether the first second after 10:00:00
went the opening's way. About 40 event days (four to five months) tell 0.7 from a coin flip; profit needs years. It would be a
new nightly step, so it needs the user's go.

## Part C. The 10:00 push health count (row 309; written 2026-12-05 10:52 ET; user: "Yes on both")

**Why.** Profit cannot prove an edge this size for years (B3). The autopsy (look 891) found a much sharper thing to watch: on
event days the first second after 10:00:00 goes the opening's way about 71 times in 100 (620 / 251 on 2016-2025; 110 / 49 on the
held-back period). If that stops, the fast part of the rule has stopped, long before the profit numbers could say so. The user:
"Edges always fade and need to be consistently looked for".

**What is counted.** On each forward event day of the paper log (NQ; ES reported), from the raw trades with look 863's own
function: the move from the price just before 10:00:00 to the price just before 10:00:01, signed by the opening's side: WITH,
AGAINST or FLAT. Table `open_half_hour_push`, one row per root per event day, frozen at its first insert. Only the paper log's
decision columns are read (date, side, ADR20, entry time), never its outcome columns. The with / against counts are visible
(research board, Leads card); they are a health reading, not the trade's result.

**Readings.** One reading at 40 NQ event days (about four to five months), then every 40, each run once and logged as a look
(`... opening_half_hour_push.py read N`). The autopsy's rule, with the history's share read from look 891's result file:
INTACT (the 90% interval contains the history's share and excludes one half), GONE (contains one half, excludes the history's),
otherwise IN BETWEEN. No verdict is drawn from the running counts between readings (cv-006).

**Power at 40 days.** If the share is still 0.70: INTACT about 81%, GONE about 6%. If it is a coin flip: GONE about 87%, INTACT about 4%.

**Next-step tree (co-022).** INTACT: the rule keeps its place on Sim1 and the paper log. GONE: the rule is taken off any
evaluation plan and the Sim1 orders are put to the user to switch off; the paper log keeps running as a record. IN BETWEEN:
no evaluation money until the next reading. Operations failure (an event day with a trade file and no row after two nights):
fix the logger; rows already written stay. Retire rule: none (a monitor); it ends when the rule is retired.

**Status.** Selftest 4/4. Parity: the 115 NQ event days of 2024 equal look 863's saved grids on all 115. Nightly step added to
`scripts/run_daily_calibration.sh` after the paper log (the raw trades of the day are written at 17:15 by msm-nightly); the
first rows arrive the evening of the first forward event day.

## The practical bar for an evaluation (user 2026-12-05: "Yes on both"; the count is still being settled)

Agreed in principle, replacing "passed forward" for this rule (which profit cannot meet for years): **a run of clean Sim1 trades
plus the paper log not WEAKER and the push count not GONE.** "Clean", per trade, all of: the 09:59 decision row written by
09:59:10; the entry filled before 10:00:00; one working stop at the planned level; the exit by the rule (stop, target touch or
11:59) with no hand intervention and no reconcile alarm; that night's `opening_half_hour_live.py check` equal to the nightly rule.
The entry fill gap against the 09:59 open is recorded, not judged. Proposed count: 20; the user asked "Why 20 and not 5 or 10?"
and the answer given is that 10 is enough as a first gate (every exit type seen with about 93% chance; a late-fill rate above
about 26% would have shown), restarted after any fault; 5 is too few (59%; 45%). The user's choice is recorded when made.
Before any purchase: the Lucid plan, fee type and trailing rule as the user sees them. The purchase itself is the user's.

**CHANGED 2026-12-06 21:41 ET (the user: 'Go', after the outside review J218).** The bar to PAY for an evaluation is no longer 10 clean trades. It is: (1) 40 live Sim1 strong open trades (reviewed at 40; if a condition is unmet, again at 60); (2) the real cost per trade measured on those fills (entry gap, exit gap, fees) and the trade's history re-figured at that cost still above zero; (3) the nightly paper log not WEAKER; (4) the push count not GONE. The 10 clean trades in a row stay as the plumbing check and decide nothing about money. Why: ten trades have a standard error near 140 dollars against an edge of 48, so a dead trade passes that bar routinely; and the trade's held-back read was weak (+1.33 dollars a trade as traded on 164 trades after 2025-05-16). At about two trades in five sessions, 40 trades is about four to five months (April to May 2027) and 60 about seven. Said plainly: 40 to 60 trades still cannot prove the edge (standard error 55 to 70 dollars); they pin down the real costs and the plumbing. Tracked in the weekly review (`LIVE_TARGET` / `LIVE_CAP` in `scripts/lib/sim1RosterReview.mjs`) and on the phone's Sim1 roster card. Owed before the review at 40: the exit gap as ONE number over all trades with no split by how a trade ended, so the hidden result stays hidden (the entry gap is measured today).

**SUPERSEDED BY THE ENTRY ABOVE AS THE BAR TO PAY; DECIDED 2026-12-05 10:59 ET (user: "10 is good, lucid is a one time fee").**
- **The count is 10 clean Sim1 trades in a row.** Any fault (a late or missing entry, no stop, an exit outside the rule, a
  reconcile alarm, a nightly check that differs) is fixed and the count starts again. At about two trades in five sessions that
  is about five weeks of trading.
- **Lucid's evaluation fee is one-time** (the user's statement; not checked against Lucid's pages). So time costs nothing in
  fees: there is no reason to hurry the 10 trades, and the registered form's speed is not an argument either way. Expected cost
  by the pass odds as modelled (looks 873 / 874, 50K plan, ADR20 910): about 1.8 fees if the edge is as it was (about 1 pass in
  2 attempts), about 4 to 5 fees if there is none (a coin flip passes about 1 time in 4 to 5).
- **Still needed before any purchase:** which plan and size, and the loss limit as Lucid shows it (end-of-day or intraday
  trailing, the amount, whether it locks). The odds above assume 2,000 USD end-of-day trailing and a 3,000 USD target; an
  intraday trailing limit would make them worse.
- Next build, after the first real Sim1 fire (so it can be checked against a real trade): a counts-only execution scorecard
  for the 10-trade run (entry time, fill gap, stop present, exit by the rule; never P&L). Until then each trade is checked
  against the list above by hand.

**Plan size (user 2026-12-05 about 11:00: "I can buy any plan size, but I would base it around the highest, most probable
success rate with what we'd be trading ... if the setups can survive a 25K, or if they need 200K"; look 894, written 11:03).**
The answer depends on how alive the edge is. One MNQ, ADR20 910 (one stop 457 USD), plan numbers from Lucid's help pages (25K to
150K; unconfirmed by the user; end-of-day trailing assumed; no 200K on those pages). Pass odds, main estimate (the cautious
bound is 5 to 15 points lower):

| Plan (loss limit / target) | Stops inside the limit | Edge as in 2011-2025 (look 874) | Edge as in the last 18 months (look 894, 164 trades resampled) | No edge (look 874) | Typical time to pass |
|---|---|---|---|---|---|
| 25K (1,000 / 1,250) | 2.2 | 51-54% | 41-43% | 37% | about 1 month |
| 50K (2,000 / 3,000) | 4.4 | 55-57% | 33-37% | 25% | about 3 months |
| 100K (3,000 / 6,000) | 6.6 | 58% | 23-30% | 15% | about 8 months |
| 150K (4,500 / 9,000) | 9.8 | 74-75% | 21-36% | 14% | about 15 months |

- A large plan wins only if the edge is alive: its target is far away, so a real edge gets there and a weak one mostly does not.
- With a weak edge the ranking turns over: the large plans are the worst.
- The 25K is close to a coin flip whatever the edge is, and once funded it would hold only two stops: not a plan for this rule.
- The look-894 column resamples 164 trades, so its two methods differ by up to 15 points on the large plans: a rough "if the next
  stretch looks like the last one", not an estimate.
- Not known: each plan's fee (expected cost = fee / pass odds), the funded stage's rules, any size above 150K.
**Recommendation recorded:** choose the size after the 10 clean Sim1 trades and with the push count in hand, not now; 150K if
the push stays intact (the only size where passing reflects the edge and where the funded account has room for it), nothing if
it does not; not the 25K.

