# The stat book (register row 475): PREREG

FROZEN 2026-12-12 20:38 ET (stamp from `date`), before any outcome was read. The only reads before this were coverage checks
(front-month minute build, breadth file columns, VIX file dates).

## 0. The ask

User, 2026-12-12 evening, after a list of popular trader stats: "let's build a stat book in similar vein, but validated. I'm not looking
to hold this the most stringent academic quantitative thing and disprove all of them ... a stat book that gets updated every day in the
app and that maybe we can use in our setups or in our outlook for the market. First ... give me a summary of what you find from the
validation. Go back 2010 on all the data for all the markets NQ RTY ES VIX ... I'm looking for insight, not disprove everything."
Then: "Gather stats on zn too also use tick trin and the rest too if there's something there."

So: a DESCRIPTIVE book. Every stat shows the rate traders quote, the rate random movement would give with the same distance, day size
and clock, and the gap. Nothing here is a trade test; a stat with a real gap may later become one under its own prereg.

## 1. Data and windows

- Front-month 1-minute bars: NQ, ES from 2010; RTY from 2017-06 (CME Russell launch); ZN from 2010. `scripts/statbook/build_minutes.py`
  (the panel's own contract files and causal latched roll; prior-day levels from the SAME contract, so no roll gap).
- VIX (and VXN, VIX1D) daily: `scratch/iv/iv_daily_*.csv`. Used as a condition (prior close percentile over the trailing 252 closes)
  and for the implied-move stat.
- Internals (TICK-NYSE, TICK-NQ, TRIN-NYSE, TRIN-NQ, NISS-NQ advance-decline) minute files `scratch/breadth/minutes_*.parquet`,
  2016-04-05 .. 2025-05-16.
- VAULT (before 2016-09 for NQ/ES/ZN): used on the user's go of 2026-12-12 ("Go back 2010 on all the data"), this one use.
- SEALED 2025-05-17 .. 2026-06-14: LEFT OUT of every count (the hold-out is not spent on a descriptive book). Days after 2026-06-14 count.
- Days: full sessions only (RTH bar count >= 90 % of the root's full session; half days and outage days out).
- Eras for stability: E1 2010-2016, E2 2017-2022, E3 2023-today (minus sealed).

## 2. Sessions (ET clock, bars stamped at their START, cv-118)

| Root | RTH | IB (first hour) | Overnight (ON) | Asia | London |
|---|---|---|---|---|---|
| NQ ES RTY | 09:30-15:59 | 09:30-10:29 | 18:00-09:29 | 18:00-01:59 | 02:00-08:29 |
| ZN | 08:20-14:59 | 08:20-09:19 | 18:00-08:19 | 18:00-01:59 | 02:00-08:19 |

ADR20 = mean full-session (18:00-17:00) high-low of the prior 20 sessions. Prior-day value area / POC: the prior RTH volume profile with
each minute's volume spread evenly over its high-low on the root's tick grid (hr-021; a vectorised port of
`scripts/msm/audit_value_area.py compute_profile`, parity-checked on sampled days before use), 70 % value area.

## 3. The random-day baseline ("same distance, same day size, same clock, random movement")

For an event on day d decided at minute t (using bars through t-1 only), every level is held as a distance from the decision price P.
Donor days: 40 random full sessions of the same root, within +/- 2 calendar years of d, d excluded, seed fixed. Each donor's path from
the same clock minute t to the session end, measured from the donor's own close at t-1, scaled by ADR20(d) / ADR20(donor), is laid on
P and scored by exactly the same outcome rule. Baseline rate = mean over events and donors. It keeps volatility, era drift and time of
day; it removes anything specific to the condition. Gap = real rate - baseline rate.

Interval: 90 % day-block bootstrap of the per-event (real - donor mean) differences (`scripts/quant/validate.py block_ci`), 2000 reps.

Stats with no level geometry (range sizes, time of the high / low, weekday of the weekly extreme) use the matching null named on their
line: the unconditional distribution (condition vs all days), or a within-day shuffle of minute returns (time-of-extreme).

## 4. Verdict words (lenient on purpose: insight, not disproof)

- **HOLDS**: gap >= 3 percentage points (or >= 0.05 ADR20 / 10 % ratio for size stats), 90 % CI excludes 0, same sign in every era with
  >= 100 events.
- **PARTLY**: CI excludes 0 but the gap is small (< 3 points) or one era disagrees in sign.
- **DISTANCE ONLY** (or "AS RANDOM"): CI includes 0: the quoted rate is what random movement gives at that distance.
- **REFERENCE**: a descriptive number (a band, a time, a size) with its era-by-era values; "stable" when every era is within 20 % of
  the pooled value.
Multiplicity, said plainly: about 30 stats x 4 roots x splits. At 90 % about 1 in 10 null lines will show a CI that misses 0 by
chance; the every-era sign rule removes most of those. The book reports all lines, kept and not.

## 5. The stats (frozen list)

IB family (RTH; decided at IB end; outcome by RTH end):
- S01 IB break type: none / one side / both sides. Baseline: donor.
- S02 IB close above (below) its midpoint -> the high (low) breaks first. Baseline: donor.
- S03 IB extensions: reach 0.5x / 1x / 1.5x / 2x the IB width beyond either edge. Baseline: donor. Also split: first break before 11:30
  vs later (time-split description).
- S04 Narrow IB (IB width / ADR20 in the bottom third of its trailing 252 days) -> reaches 1x extension. Baseline: donor (narrow IB puts
  the extension close, which the donor already credits).
- S05 RTH open inside yesterday's IB -> today's post-IB extension (max beyond IB / ADR20) vs open-outside days (size, unconditional null)
  and S01 both-sides rate vs donor.
- S06 IB high breaks first -> IB low also breaks by the close (mirror for low first). Decision at the first-break minute. Baseline: donor.
- S07 (Globex analog, hr-002) Asia first hour (18:00-18:59) range: break type by 09:29 (NQ ES RTY) / 08:19 (ZN). Baseline: donor.

Overnight family:
- S08 RTH open inside the ON range -> touches ONH or ONL in RTH (the "98 %"); and both. Baseline: donor.
- S09 ONH touched first in RTH -> ONL also touched (mirror). Decision at first touch. Baseline: donor.
- S10 ON range / ADR20 tercile (trailing 252) -> RTH range / ADR20 (size, unconditional null).
- S11 Asia high / low and London high / low touched in RTH, given the open is inside them. Baseline: donor.

Prior day family:
- S12 Inside day yesterday -> today's RTH breaks yesterday's RTH high or low (and both). Baseline: donor.
- S13 RTH open above yesterday's RTH high -> trades back to it (mirror below the low). Baseline: donor.
- S14 Gap fill: touches yesterday's RTH close, by gap size (|gap| / ADR20: < 0.1, 0.1-0.25, 0.25-0.5, > 0.5). Baseline: donor.
- S15 The 80 % rule: open outside yesterday's value area, then two consecutive 30-min periods trading inside it -> touches the far side
  by the close. Decision at the end of the second period. Baseline: donor.
- S16 Yesterday's POC touched in RTH, open inside vs outside yesterday's value area. Baseline: donor.
- S17 Poor high (low): yesterday's RTH high (low) printed in 2+ different 30-min periods within 1 tick -> traded through within the next
  1 / 3 sessions (same contract), vs not-poor extremes (unconditional null) and donor (1 session).
- S18 Single prints: a zone of yesterday's RTH profile >= 0.05 ADR20 tall touched by only one 30-min period, not at an extreme ->
  fully traded through in the next RTH. Baseline: donor.

Range and timing:
- S19 Daily range 1 SD: today's RTH range vs the trailing-20 mean +/- 1 SD band: share above / inside / below (REFERENCE; normal
  would be about 16 / 68 / 16).
- S20 "Is the day done": once the RTH range reaches the trailing mean + 1 SD, does it add another 0.25 ADR20 by the close?
  Baseline: donor from the minute it got there.
- S21 IB width 1 SD: share of IBs above the trailing mean + 1 SD, and the RTH range on those days (size, unconditional null).
- S22 Where today's RTH high and low land versus yesterday's RTH range, in 25 % bands (REFERENCE).
- S23 Time of the RTH high / low: share set in the first hour, and in the last hour. Null: within-day shuffle of minute returns.
- S24 Opening range 5 / 15 / 30 min: break type by the close. Baseline: donor.
- S25 Weekday of the weekly high and low (REFERENCE; null 20 % each).

VIX:
- S26 Implied move: |close-to-close| of ES vs VIX/sqrt(252), NQ vs VXN/sqrt(252) (prior closes): share inside 1 SD (normal 68 %);
  same-day VIX1D vs the RTH open-to-close from 2022-05.
- S27 VIX close up >= trailing-252 95th percentile of its daily % change -> next-day RTH range / ADR20 and the next RTH direction share
  (unconditional null).
- Every geometry stat is also split by VIX prior-close tercile (trailing 252).

Internals (NQ and ES, RTH, 2016-04 .. 2025-05-16):
- I01 TICK-NYSE minute high >= its trailing-60-session 99th percentile (low <= 1st): NQ / ES move over the next 15 and 30 min in
  ADR20 units and the reversal share, vs all minutes at the same clock hour (unconditional null).
- I02 Cumulative TICK-NYSE since 09:30 at 10:30 (sign) -> 10:30-16:00 direction share (null: the first-hour price direction's own share,
  so the gap is what TICK adds over price).
- I03 TRIN-NYSE closing value >= its trailing-252 95th percentile (<= 5th) -> next RTH direction and size (unconditional null).
- I04 NISS-NQ advance-decline change since the open at 10:30 agreeing vs disagreeing with the first-hour price direction ->
  10:30-16:00 direction share.
- I05 TICK-NYSE above zero in >= 80 % of minutes by 11:00 -> trend day (RTH close in the top / bottom 20 % of the RTH range; null:
  all days with the same first-90-min direction).

## 6. Outputs

`scratch/statbook/results.json` (every line: root, stat, split, n events, real rate, baseline rate, gap, CI, per-era gap, verdict),
`reports/statbook_summary_20261212.md`. ONE ledger look (family `statbook_20261212`, kind EXPLORE, tests = number of lines
reported), ONE claim `statbook_20261212`. The daily in-app book (step 2) is built after the user reads the summary.
