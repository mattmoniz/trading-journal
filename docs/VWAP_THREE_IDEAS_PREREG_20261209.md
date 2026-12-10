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
