# Row 433: three VWAP ideas, each tested separately (frozen 2026-12-09 night, before any look)

Family / claim `vwap_three_ideas_20261209`. User 2026-12-09: 'Nothing vwap related huh?', 'All three vwaps separately?', '3 vwap ideas
you presented'. Mechanism (why VWAP and not a pattern): large institutions benchmark their fills to VWAP, so on one-way days it is
defended on pullbacks and on balanced days price is pulled back to it. Script (to build) `scripts/edge_plan/vwap_three_ideas.py`,
reusing row 429's time-ordered minute cache and trade walk (`next_move_seq.py`), row 430's difference tests / Holm
(`squeeze_flip_cvd.py`) and the session VWAP of `context_model.py` (hr-022, no re-implementation).

## Common rules
- NQ minute bars 2011-01..2020-12 (2010 has no usable history for the references); nothing after 2020-12-31 is read. Explore only.
- VWAP = cumulative sum(hlc3 x volume) / cumulative volume, updated each closed minute (minute bars stamped at their START, cv-118).
  RTH VWAP starts 09:30 ET; Globex VWAP starts 18:00 ET and is used only for signals 18:00-09:29.
- Entry = the next minute's open after the signal minute closes. Exit (all three, symmetric, so no placebo trap, cv-029): stop 1 x
  ATR14 of 15-minute bars, target 1 x the same, time exit after 12 fifteen-minute bars; flat 15:50 for 09:30-15:50 entries, else 16:59.
  1 MNQ, $2 a point, $4.00 a round trip ($7 stressed reported). One position at a time per test.
- Cutoffs are rolling percentiles of the measure's own prior sessions (hr-003). RTH and Globex are separate tests (hr-002, hr-039).
- Stats via scripts/quant/validate.py: one-sided day-block bootstrap p on mean net $ a trade; by year, by halves.

## V1: trend-day pullback to VWAP (with the trend)
- One-way so far: at least 90 minutes since the VWAP start, >= 90% of the closed minutes so far on ONE side of VWAP, and price has been
  >= 1.0 x 15m ATR away from VWAP at some point on that side.
- Signal: the first minute whose low (up day) / high (down day) comes within 0.10 x 15m ATR of VWAP. Trade WITH the day's side.
  At most one signal a session per VWAP. Counted tests: V1-RTH, V1-Globex.

## V2: stretch from VWAP (back toward it)
- Stretch z = (close - VWAP) / the volume-weighted standard deviation of price around VWAP so far (the chart's VWAP bands), on closed
  15-minute bars, from 30 minutes after the VWAP start.
- Signal: |z| >= the 95th percentile of |z| at the same 15-minute clock slot over the prior 60 sessions. Trade TOWARD VWAP (fade).
  At most one signal per side a session. Reported, no test: how often price reaches VWAP before the session's flat time.
  Counted tests: V2-RTH, V2-Globex.

## V3: anchored VWAP (does price respect it at a touch)
- Two anchors, updated each closed minute: W = from the week's open (Sunday 18:00 ET; the chart study, not the app's stored
  WEEKLY_VWAP level, cv-013); X = from the minute of the PRIOR session's RTH high (as resistance when price is below it) and of its
  RTH low (as support when price is above it).
- Touch = first minute within 0.10 x 15m ATR of the anchored VWAP after price has been >= 1.0 x 15m ATR away from it on that side
  (a new touch needs a new >= 1 ATR excursion). Trade the bounce (away from the anchor, back the way price came).
- Baseline reported beside each: the same touch rule on the session VWAP (RTH), no test. Counted tests: V3-W, V3-X (all hours;
  RTH / Globex split reported).

## Verdict
6 counted tests, Holm at 0.10. PASS per test = Holm-adjusted p < 0.10 AND positive mean net in both halves of 2011-2020 AND >= 0.5
trades a week. A pass earns ONE look on 2021-01..2025-05-16 (user's go). Pass or not, each idea enters the tracking tournament (row
431) as its own entry (T7 pullback, T8 stretch, T9 anchored), forward only. NOT SHOWN parks under co-025, with what failed stated
(e.g. 'pullbacks held but not after costs').

## Addendum 1 (frozen 2026-12-09 22:18 ET, before the look): the builder's calls, accepted as built
Script built by a Sonnet worker, audited by Claude (selftest 35/35 rerun by Claude; kernels read line by line; the dry stage is
outcome-free). Where the plan left room, the code does this (each marked `AMBIG:` in `scripts/edge_plan/vwap_three_ideas.py`):
1. Excursions and touches use the minute's high / low, not its close; a touch that goes through VWAP counts (low <= VWAP + 0.10 ATR).
2. V1 judges minute t on the state of the closed minutes before t; ">= 90 minutes" = at least 90 closed minutes; the one-way share
   counts every minute of the run (a close exactly on VWAP counts for neither side).
3. VWAP and its SD use the minute's hlc3. Globex VWAP starts at the session's first minute, RTH at 09:30 (no 09:30 minute, no RTH VWAP).
4. RTH-VWAP signals: entries 09:30-15:49. Globex-VWAP signals: through 09:29. V1 / V2 never fire 15:50-16:59; V3 is all hours
   (entries to 16:58).
5. V2: first eligible 15-minute bar closes 30 minutes after the VWAP start; the percentile needs at least 30 of the prior 60 sessions
   (hr-072) and is strictly prior; a bar closing by 09:30 uses the Globex VWAP, later bars the RTH VWAP.
6. V3 touch: the minute's range meets VWAP +- 0.10 ATR while armed; a touch resets both arms and does not itself re-arm; a minute
   wholly beyond the band disarms the far side (a gap through); both armed -> the previous close says where price came from.
7. V3-W: the week starts at its first session in the data (holiday-Monday weeks included) and is cut before a contract change.
8. V3-X: prior session = the previous cache row, same contract, at most 4 days back (roll days skipped); the anchor is the first
   minute of the RTH high / low; the high anchor is resistance (short only), the low anchor support (long only), the plan's literal
   reading. Either role from either side is REPORTED ONLY (`V3_X_BOTH`), never counted.
9. Baseline `V3_BASE` (same touch rule on the RTH session VWAP) is reported once. V2's reach-VWAP rate uses the regime's evolving
   VWAP until the flat clock.
10. Halves = 2011-2015 and 2016-2020. Signals dated 2011-01-01 or later; references may reach back to 2010-10.
Outcome-free facts known before the look: dry counts V1_RTH 761, V1_GLOBEX 851, V2_RTH 1,816, V2_GLOBEX 3,181, V3_W 11,418,
V3_X 15,168 signals (possible trades a week 1.5 to 12.3, no test below 0.5 a week on count alone). Minute volume checked by year
(Claude): no inflated year; 2018-2020 volume is about 1.7x 2011-2017; overnight minutes with zero volume fall from 14% (2011) to
2% (2018-2020), so the early Globex VWAPs rest on thinner volume. The 15m ATR14 runs across session breaks (row 429's convention),
which widens the stop and target for the first bars after a gap. The run waits for the row 430 review fixes to
`squeeze_flip_cvd.py`, whose walker and statistics this script imports.
