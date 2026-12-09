# Breadth 'X-ray' at decision points: does breadth tell a real break from a hollow one, and when the fuel is gone? (DRAFT prereg, 2026-12-09 07:17 ET)

Register row 406. Family `breadth_xray_20261209`. Parent plan `docs/BREADTH_HISTORY_PLAN_20261208.md`; features `scripts/edge_plan/breadth_features.py`
(version 2, lookahead self-test PASS at 5 cuts incl. 09:35, 15:58 and a half day). User 2026-12-09: 'does any of this help us determine if this
is a true entry point or exit point ... an x-ray into what's really happening'. Status: DRAFT until Hydrogen High critique + freeze commit; the
only read before the freeze is a label-free event COUNT (section 6).

## 1. The question in plain words
At the moments a trader actually decides (price breaking the day's high or low, price pushing far in one direction), does the breadth of the
index underneath say whether the move is real? A break with the whole index behind it should run further than a break carried by a few giant
stocks; a climax burst should mark the end; a trend whose breadth fuel fades should stall before price shows it. Raw NQ prices only (hr-057):
no setup, no active_setups row, no live trade is read. This is a market-behaviour question, NOT a filter tuned for break and run or the strong
open (their 2016-2025 mining is closed; any later use as their filter is judged on forward days only).

## 2. Window and data
Cash session (09:45 to 30 min before the XNYS close) on trade dates 2016-10-03..2025-05-16; NQ stitched 1-minute bars (opening contract only);
breadth features via `asof_join()` (row known at minute start + 1 min, cv-118). The months after 2025-05-16 stay held back for one
confirmation look with the user's go.

## 3. Events (causal; decided on the bar that closes the condition, acted on at the next bar's open)
- **E-BREAK**: the first 1-minute CLOSE beyond the session's running RTH high (or low) when that extreme is at least 30 minutes old (a held
  extreme, not a creeping new high every minute). One event per side per 30 minutes. Entry = next bar open, in the break direction.
- **E-PUSH** (exit question): a minute where NQ is at least 0.5 x ADR20 from the RTH open, in the direction of a 60-minute run whose efficiency
  ratio (price, 30 min) is above its prior-20-session median. One event per session per side (the first).

## 4. Breadth class at the event (from rolling, prior-session cut-offs only; hr-003)
For E-BREAK, side-signed so 'with' means on the break's side:
- **BROAD**: NISS-NQ range position in its top fifth on the break side AND cumulative TICK same-clock z on the break side >= its prior-20-session 60th
  percentile.
- **HOLLOW**: NISS-NQ range position NOT above its own middle (<= 0.5 signed) OR NQ-minus-NISS divergence z above its prior-20-session 80th
  percentile (NQ carried by a few names).
- **CLIMAX**: longest extreme TICK sweep in the last 15 min on the break side above its prior-20-session 90th percentile.
- Everything else = MIXED. Classes are not exclusive for CLIMAX; BROAD and HOLLOW are.
For E-PUSH: **FUEL GONE** = cumulative-TICK 15-min slope against the push AND TICK-NQ efficiency ratio (30) below its prior-20-session median;
else **FUEL ON**.

## 5. Outcomes (fixed now) and the comparison
- E-BREAK: (a) RUN = price reaches 0.25 x ADR20 beyond the entry before returning 0.15 x ADR20 against it, within 90 minutes (first-touch on
  1-minute high/low; a bar touching both counts as a FAIL, conservative); (b) the 60-minute move from entry in ADR20 units, break-signed.
- E-PUSH: the 60-minute move after the event, push-signed (negative = the push stalled / reversed).
- Primary tests (Holm over 3, alpha 0.05, one-sided as stated; day-blocked bootstrap, events in the same session collapsed to their mean first, cv-025):
  T1 RUN rate BROAD minus HOLLOW > 0; T2 60-min move CLIMAX minus all other breaks < 0 (climax = exhaustion); T3 E-PUSH 60-min move FUEL GONE
  minus FUEL ON < 0.
- Controls, both required for a PASS: (i) the same difference with breadth taken from a different session at the same clock minute (5 seeds,
  permuted within 20-session blocks) must be near zero and below the real one (p < 0.10); (ii) the difference must survive matching on NQ's own
  state: within strata of NQ's 15-min move z and rv_60 tercile (breadth must add something price already did not show). Both calendar halves
  (split 2021-01-01) same sign.
- Money translation (reported, not gated): 1 MNQ, $2/pt, $2 round trip + 1 tick slip each way at the next-bar open, the RUN / FAIL bracket
  above; BROAD-only vs all breaks.

## 6. Power (before the freeze, label-free)
`scripts/edge_plan/breadth_xray.py count` counts events and class sizes per year with NO price after the event read. With the counts and
an assumed RUN-rate SD from a binomial at 0.45, it states the smallest BROAD-minus-HOLLOW difference detectable with 80% power at the Holm
level after day clustering, and the same for T2 / T3 in ADR units. If the detectable difference is above 6 percentage points the doc says so
before any outcome is read.

## 7. What a result means (decided now)
- PASS -> the readings become a decision aid candidate: one confirmation on the held-back months (user's go), then a phone label at the
  moment a setup fires ('broad', 'hollow', 'climax', 'fuel gone'), logged forward; any use as a filter on a live trade is judged forward only
  and goes through the combined gate replay (hr-073).
- FAIL -> NOT SHOWN with the detectable difference; two powered nulls retire the question (co-025).
- Charts of real examples (a broad break that ran, a hollow one that failed) are produced either way, for learning, from the explore window.

## 8. What could fool us
Same-day clustering of breaks (collapsed per session), NQ's own momentum (stratified control), the class cut-offs being tuned (fixed above,
rolling only), late-day windows (events stop 30 min before the close), half days (cut at the XNYS close), spent data (this window was mined
for break and run; this question uses breadth, never read there, and the placebo arm protects it).

## 9. Ledger
Register row 406; claim `breadth_xray_20261209` via recordClaim; looks: count (tests 0), run (tests 3). Runner `scripts/edge_plan/breadth_xray.py`
(`count`, `run`), refusing `run` unless this doc's freeze hash matches.

## Amendment 1 (after Hydrogen High J271 = IMPROVE; Claude re-checked three of its claims on the feature file, 2026-12-09 07:21 ET)
Re-checked: `t_er30` is NaN for every 09:30-09:59 minute (0% after 10:00); the extreme-sweep reading `t_ext_hi_run15` doubles after Sierra's
April 2019 change (mean 1.27 s before, 2.73 s after; the Step 0 'no 2019 shift' finding was about TICK LEVELS only); its 90th percentile rises
through the day (1 s in the 09:xx hour, 4 s at 10:xx, 7 s from 13:00). All 7 changes taken:
1. BROAD = the section 4 rule AND NOT HOLLOW (16-24% of BROAD minutes also met HOLLOW). The divergence cut-off is side-signed: for an up-break,
   NQ-minus-NISS z above its prior-20-session same-clock 80th percentile; for a down-break, below the 20th.
2. Entries stop 90 minutes before the XNYS close (14:30, 11:30 on half days), so every 60-min move and 90-min bracket ends inside the cash session.
3. Events start at 10:00 (E-BREAK) and 10:30 (E-PUSH); 'in the direction of a 60-minute run' = sign(60-min NQ move) == sign(move since the
   open); an event whose breadth row is missing (feed gap, `asof_join` NaN) is DROPPED, never put in MIXED / FUEL ON; count reported.
4. CLIMAX uses SAME-CLOCK prior-20-session 90th percentiles of the sweep length (side-signed), AND requires the break NOT to be BROAD and
   TRIN-NQ same-clock z on the churn side (>= 0 for an up-break, <= 0 for a down-break). Rolling same-clock cut-offs also absorb the April 2019 shift.
5. Placebo: 500 within-20-session-block permutations (5 seeds could not resolve p < 0.10).
6. NQ-state strata: side-signed 15-min NQ move (above / below its same-clock median) x rv_60 tercile computed on RTH bars only (3 x 2 cells);
   a cell with fewer than 10 events in either class is dropped before inverse-variance pooling; dropped counts reported.
7. Every percentile cut-off in sections 3-4 is SAME-CLOCK over the prior 20 sessions (no pooled all-day quantiles).
Also taken: report same-bar both-touched counts; money translation uses 2 ticks of slippage each way (Hydrogen: breakout market orders slip
2-4 ticks), with 4 ticks as a stress line. Live-use conditions added to section 7: (a) the 2026-09-03 Sierra TICK change reversed the 2019
change, so any sweep-based reading must be re-checked on post-2026-09-03 live data before use; (b) live breadth must be read from Sierra's
real-time study state or with one extra bar of lag, and the lag is measured before any phone label; (c) NDX concentration drift means a pass is
re-checked yearly. Hydrogen's power estimate (to be replaced by the count): T1 detectable difference about 7-10 points of run rate (above the
6-point flag, so stated as under-powered for a small effect), T2 / T3 about 0.07-0.10 ADR20; pass odds T1 15-25%, T2 10-15%, T3 10-15%.

## Amendment 2 (user 'Yes' 2026-12-09 07:26 ET, after the label-free count, look 1108; NO outcome read)
The count gave 2,209 held-extreme breaks (BROAD 781, HOLLOW 750, MIXED 676, CLIMAX 111) and 1,366 pushes (FUEL GONE 163); T1's detectable
run-rate difference was 8.5 points (under-powered against a realistic 3-6). Decided blind, to raise power:
1. E-BREAK also includes the FIRST 1-minute close beyond each of yesterday's RTH high / low (PDH / PDL) and tonight's overnight high / low
   (ONH / ONL: Globex bars of the same trade date before 09:30), 10:00 to 90 min before the close, entry next bar open, in the break direction.
   A level already exceeded before 10:00 is not an event that day. PDH / PDL are skipped when yesterday's RTH was a different contract (roll).
2. Breaks of different levels in the same direction within 5 minutes of each other are ONE event (the first); the event keeps a `kind` tag
   (HELD / PD / ON) for reporting only. The tests pool all kinds; per-kind results are reported, not gated.
3. Everything else (classes, outcomes, controls, Holm over 3, placebo, strata, halves) unchanged. The run is the family's ONE explore look.
FREEZE: this amendment's commit is the freeze; `breadth_xray.py run` refuses unless the doc's sha256 matches the hash it records.
