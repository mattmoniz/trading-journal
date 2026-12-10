# Row 427: Neon's level-absorption reversal (`L-ABSORB-500V` v2.0), frozen before any look

Frozen 2026-12-09 about 16:00 ET, before any outcome is read. Family / claim `level_absorb_500v_20261209`.
Source: Neon's spec "Production & Rigor Audit Specification v2.0" (pasted by the user 2026-12-09, "can you try and build this
model that neon recommended"). The user chose the window: "Older years, then paper" (no sealed or held-back data).

## Related past work (disclosed, not a reason to skip)

Row 144 (500V delta-absorption sweep reversal at 10 RTH levels, NQ 2023-03..2025-05) was NOT SHOWN (-$3.59 a trade, parked thin);
row 145 (its variant search) parked, shorts only a thin lead. This spec differs: a 20-bar volume-normalised rolling delta that must
first reach an exhaustion extreme and then cross zero, sigma (1-minute ATR) scaled geometry, its own level set (IB, VWAPs, PD mid,
prior-week value area), a tempo gate and a 1.75R bracket. The sealed window below overlaps row 144's years (2023-03..2025-05);
that is a related family's look at a different rule, stated here so the reader can discount for it.

## The rule (Neon's sections 3-5, frozen as written, with the deviations listed next)

- Bars: 500-volume NQ bars built from the 10-year tick store (`scratch/tape_burst/bars500.parquet`, `tape_burst.day_bars`);
  ask volume = buyer-initiated volume (`buy`), bid volume = 500 - buy. RTH bar index m resets at the first bar starting at or after 09:30.
- Features: D~(t,N) = sum of (ask - bid) over the last N bars / sum of their volume; tempo z of ln(bar seconds, floor 0.1) over the
  last min(m,100) RTH bars; sigma = 14-bar simple ATR of 1-minute bars, using only the last 1-minute bar whose CLOSE (start + 60 s)
  is at or before the 500V bar's end (cv-118). rho = 10,000 x sigma / close.
- Levels, priority high to low: IB high / low (only when the bar ends at or after 10:30; IB = 09:30:00-10:29:59), PD high / low
  (prior RTH session, same contract), prior completed week's value area high / low (70%, all sessions of the prior week, each
  1-minute bar's volume spread across its high-low range, hr-021), RTH VWAP (from 09:30), daily VWAP (from the 18:00 session open),
  PD mid = round to tick of (PD high + PD low) / 2. Tie at equal priority: nearest to the close.
- Gates: m >= 50; bar end 09:35:00-15:40:00; not in a blackout; rho in [5, 45] bps; tempo z in [-1.50, +1.25].
- Long: sweep low min(L_t, L_t-1) within [L* - 0.50 sigma, L* + 0.15 sigma]; min of D~ over the prior 8 bars <= -theta;
  D~(t) > D~(t-1) and D~(t) > 0; close > open and L* < close <= L* + 0.40 sigma. Short = exact mirror. Long and short on one
  bar: both rejected (logged CONFLICT_DUAL_SIGNAL).
- Exit: stop = sweep extreme -/+ 0.40 sigma (tick-rounded); reject if R < 0.35 sigma or R > 1.25 sigma; target 1.75 R; flat
  15:50:00. One position at a time; max 3 trades a day; stop after 2 losses in a row; daily loss cap -$450 (on 1 contract it never
  binds before the 2-loss stop, kept for the sized run); 10-bar cool-down after each exit.
- Entry: marketable limit on the next tick after bar end + latency, limit = close +/- 0.35 sigma; no fill if the price is beyond the
  limit (IOC_CANCEL_CHASE). Latency 250 ms / 2 s / 10 s; **2 s is the primary**. Same-bar stop and target: stop first unless the
  ticks show the target traded first (we have ticks, so the walk is done on ticks). A stop the market is already beyond fills at
  that price, not the stop (cv-030); the target is a resting limit and fills at the target.
- Parameters frozen at Neon's primary cell: N = 20, K = 8, theta = 0.05.

## Deviations from Neon's spec (hr-035: diagnosis taken, house convention applied)

1. **Windows.** Build window 2016-10-03..2020-12-31 (Neon's in-sample role; nothing is tuned there, it only reports and runs the
   harness checks). **Sealed check 2021-01-01..2025-05-16, read once.** Then a forward paper log from 2026-12-10. Neon's
   2025-01..2026-12 window holds the sealed year and the held-back months; the user chose not to spend them.
2. **Costs.** MNQ $2.00 a point, commission $2.00 round trip (hr-005, `server/config/instruments.js`), not $1.24. Slippage on top:
   baseline 2 ticks a side ($2.00 a round trip), stressed 5 ticks a side ($5.00). So baseline $4.00, stressed $7.00 a contract.
3. **Size.** The counted test is one MNQ a trade (the user trades 1). Neon's Q sizing ($180 budget, cap 4) is reported in the prop
   simulation only.
4. **News blackout.** No dated 10:00 release list exists in the repo, so every day blocks 09:55-10:05 (stricter than Neon). FOMC
   days block 13:55-14:05 (release minute from `scripts/quant/data/fomc_scheduled_2010_2025.csv`) and flatten any open trade at
   13:58. 08:30 releases fall before the entry window.
5. **Sierra parity (Neon 7.1.3).** Our delta comes from the tick store, not Sierra's study. Parity against Sierra's exported bars is
   owed before any live wiring, not before this research test (recent exports sit in held-back months).
6. **Synthetic null.** 1,000 nulls on the build window only: each session's 500V bar returns are block-permuted (blocks of 20 bars)
   with signs flipped per block, volumes and durations kept; levels are recomputed from the synthetic path. The harness passes if the
   share of nulls with a one-sided p < 0.05 is at most 0.05 + its binomial bound (cv-120: at most 66 of 1,000).
7. **The user's depth Ratio + Bollinger band (Neon's study row 9, 'Shadow Telemetry Only').** Not logged on history: it needs
   order-book depth, which exists only from 2026-07 (live `.depth` feed). It was never part of the signal in Neon's spec, so the test
   is unchanged. If the rule reaches the paper log, the Ratio and its band (50, 1.5) are logged on every live signal as Neon intended.
   (Added 2026-12-09 evening after the user asked; omitted from this list by oversight at freeze time, before any outcome was read.)

## Counted tests (judged on the sealed window only)

**Primary (one counted test).** Net dollars a trade on 1 MNQ at baseline cost and 2 s latency, above zero, one-sided, p = larger of
day-block and month-block bootstrap (10,000 draws, seed 20261209) via `scripts/quant/validate.py`.

**PASS needs all of:**
- primary p < 0.05;
- net dollars a trade > 0 at stressed cost and 2 s latency, and > 0 at baseline cost and 10 s latency;
- the 9-cell neighbourhood N in {15, 20, 25} x theta in {0.04, 0.05, 0.06}: same sign as the primary in at least 7 of 9 cells, and
  Benjamini-Hochberg q < 0.10 for the primary cell among the 9;
- both chronological halves of the sealed window (2021-01..2023-02, 2023-03..2025-05-16) above zero;
- prop simulation pass rate >= 60% at every block length (below);
- the synthetic-null harness passed on the build window.

Otherwise NOT SHOWN, with the reason. Deflated Sharpe (M = 9) is reported, not gated (it duplicates the BH check). Power is stated
before the run from the build window's trade count and spread (feedback 12-04): the minimum detectable effect at 80% power.

**Prop simulation (reported, part of the gate).** Circular block bootstrap of whole trading days, block 5 / 10 / 20 days, 10,000
paths each: +$3,000 target before a -$2,000 end-of-day trailing floor that locks at $0 once the end-of-day high reaches +$2,000.
Run at 1 MNQ and at Neon's Q sizing. Report pass rate, median days to pass, 95th / 99th percentile drawdown, and the slippage
(ticks a side) at which dollars a trade reach zero.

**Also reported (no verdict):** the same rule in Globex hours is not in Neon's spec; hr-002 asks for both sessions, so the Globex
read is recorded as "not tested: spec is RTH-only, Globex levels differ" and parked, not silently skipped.

## Ledger

Build window run = one EXPLORE look; sealed check = one CONFIRM look (tests = 1 counted, the gate parts reported). The full audit
table of every level touch (triggered and each filter reason) is written as parquet to `scratch/edge_plan/level_absorb/`.

## Next-step tree

- PASS -> forward paper log from the next session (counts only until 40 trades), then Sierra parity + a Sim1 design (hr-031).
- NOT SHOWN -> forward paper log is NOT started; record the exact failing gate with numbers; parked, not retired (co-025).
- Harness fails -> fix the simulator before any sealed read; the sealed look is not spent.

## Addendum, frozen 2026-12-09 evening before any call is made: Neon Medium blind calls on 30 of the rule's signals

User 2026-12-09: Neon 'was able to understand a little bit more of that gray area of the setup ... calling the shots beforehand',
then 'Try neon medium'. Question: does a discretionary read (Neon, Gemini 4 Neon Medium) beat the coded rule on the same moments?

- Moments: 30 of the rule's SIGNAL bars on the build window 2016-10..2020-12 (one per date, random_state 20261209), picked from
  the outcome-free dry audit table. Builder `scripts/edge_plan/level_absorb_blind_sheet.py`.
- Blinding: two charts per moment end at the signal bar's close; no date, year or weekday; every price shifted by one random
  offset per moment (multiple of 0.25 in [-3000, +3000]); the rule's side is not shown. Neon gets only the chart folder
  (`scratch/neon_blind/`), never the repo; the key sits outside the repo.
- Neon's answer per moment: LONG / SHORT / PASS, a stop and a target in the shown prices, one line of reasoning. Answers are
  saved before any scoring.
- Scoring (same machinery as the rule): un-shift; entry at the first tick 2 s after the signal bar's end (market, no chase cap);
  stop / target walked on ticks, a gapped stop fills at the tick; flat 15:50 (13:58 on FOMC days); 1 MNQ, $4.00 a round trip.
  A stop or target on the wrong side of the entry = that call is scored as PASS and counted as malformed.
- Reported, NO verdict (30 moments cannot decide anything; the minimum detectable difference is stated next to the numbers):
  Neon net $ total and a trade, calls taken vs passed, side agreement with the rule, the rule's own net on the same 30 (and on the
  ones Neon passed), per-moment table. Logged as one EXPLORE look, family `level_absorb_500v_20261209`.
- Next step: if Neon's net on its taken calls is clearly above the rule's on the same moments, a larger locked set (100+) with its
  own prereg; otherwise recorded and parked.

## Addendum 2, frozen 2026-12-09 about 16:45 ET before any call: Neon Medium applies ITS OWN SPEC to 40 fresh level touches

User 2026-12-09: 'I want neon to review the spec and be tested on the spec that I originally sent you, and ask the same questions';
delta panels kept on the charts (user's answer). Round 1 (30 of the coded rule's fires) is spent and not reused.
- Moments: 40 random level touches on the build window 2016-10..2020-12, one per date, dates not used in round 1, any touch that
  passed the warm-up, time-window, blackout and feature gates (so most are NOT the coded rule's fires), random_state 20261209 + 2,
  from the outcome-free dry audit table. Same blinding and chart builder (`SHEET=touch`), ids T01..T40, folder `scratch/neon_blind2/`.
- Neon gets its own spec (`NEON_SPEC_v2.md`), the charts and facts only; it decides per moment LONG / SHORT / PASS with a stop and
  target, as the spec's discretionary executor, then answers a short spec review.
- Scoring exactly as addendum 1 (2 s market entry, ticks, flat 15:50 / 13:58 FOMC, 1 MNQ, $4.00). Reported, no verdict: Neon's net
  total and a trade, taken / passed, and next to it the coded rule on the same days (its fires that day, if any) and a coin-flip
  placebo (same moments, same stop / target distances as Neon's, random side, 2,000 draws). One EXPLORE look.

## Addendum 3, frozen 2026-12-09 evening before any call: Neon Medium, 100 blind moments with its own brief and requested studies

User 2026-12-09: 'If it's fine with making decisions now ... and they're blind, then let's just give it the hundred charts'.
- Rulebook: Neon's spec + its own trader's brief (`scratch/edge_plan/level_absorb/neon/setup_brief_20261209.md`).
- Charts add what Neon asked for (Neon reply 2026-12-09): levels overnight high / low, prior-day VAH / VAL, IB extensions 1.5x / 2x
  (entries); prior-day POC, IB mid, prior-day RTH close (settlement proxy) marked as targets; a footprint inset (buy / sell volume
  by price for the last ~12 bars); developing RTH volume profile + prior-day profile on the wide chart; cumulative delta reset at
  09:30. Nothing removed. All from ticks and 1-minute bars, causal to the moment.
- Moments: 100 level touches on the build window 2016-10..2020-12 (dates not used in rounds 1-2), one per date, in the spec's
  window / warm-up / blackout gates, at any entry level above, PRE-FILTERED to touches where the 20-bar delta reached +/-0.05
  INTO the level within the prior 8 bars (Neon's checklist item 4), so Neon sees candidates, not random tape; seed 20261209 + 3.
  Builder `scripts/edge_plan/level_absorb_blind_sheet3.py`; folder `scratch/neon_blind3/`; key outside the repo. 4 runs of 25.
- Scoring exactly as addendum 2 (2 s market entry, ticks, flat 15:50 / 13:58 FOMC, 1 MNQ, $4.00) + coin-flip placebo (same stop /
  target distances, random side, 2,000 draws). Power stated before the run: trades are expected at about 25-35; with about $30 a
  trade of spread, 80% power only for about +$15 a trade or more. Reported, NO verdict; EXPLORE look. Even a strong result is on
  years the coded rule already read, so any lead goes to a sealed 2021-2025 round or a forward paper log, never straight to Sim1.

### Addendum 3b, frozen before any call: a statistics table per moment (user: 'more statistical measures ... something with math behind it'; Neon's picks)
Per moment, `stats.json` beside facts.json, every number causal (data before the moment; history-based rates from earlier sessions only):
1. Context base rate: for the touched level type, over the prior 250 sessions (window starts 2016-10, so early moments have fewer),
   share of touches that rejected (1 ATR away on the rejection side before 1 ATR through, same session), conditioned on approach-speed
   tercile, prior touches of that level today (0 / 1+), and time bucket (open / mid / late); with n and a 90% Wilson interval.
2. Volatility percentile: 1-min ATR vs the same clock time over the prior 20 sessions (the 2-hour size forecast only if a causal
   historical series exists for those years; otherwise 'not available').
3. Delta z-scores: D~20 and the signal bar's delta vs their distribution at the same clock hour over the prior 20 sessions.
4. Price location: z vs RTH VWAP (session sd of 1-minute closes around VWAP), distance to the level in ATR, % of ADR20 used, position
   in today's range (0-100%).
5. Touches of the level today and minutes since the last.
6. Neon's extra measures: (a) absorption ratio log(lambda_away / lambda_into), lambda = |price change| / |net aggressor volume| on the
   approach bars (last 5 before the signal bar) vs the signal bar, with its percentile vs the prior 20 sessions' touches; (b) variance
   ratio VR(5) of the last 60 closed 1-minute returns; (c) level acceptance: share of seconds and of volume traded beyond the level in
   the current test episode, max overshoot in ATR; (d) large-print skew: share of aggressive volume in trades >= the prior 20 sessions'
   90th-percentile trade size, flip side vs trapped side, over the test bars.
The base rates read outcome labels of earlier sessions (causal); the build is logged as an EXPLORE look before it runs.

## Addendum 4, frozen 2026-12-09 evening before any outcome of it is read: Neon's scan spec, mechanical and as a feed for Neon

User 2026-12-09: 'Picky is good as long as we can learn and trade off of it. Tell it to show you which charts it wants.' Neon wrote a
scan spec (verbatim: `docs/LEVEL_ABSORB_NEON_SCAN_SPEC_20261209.md`), conditions 1-10, before seeing any round-3 outcome.
- Code: `scripts/edge_plan/level_absorb_scan.py`, reusing level_absorb / sheet3 / stats code; the spec's numbers as written (they are
  Neon's, not tuned on outcomes). Stage `dry` = fire counts per week on 2016-10..2020-12, no outcomes.
- Test A (mechanical): every scan fire on 2016-10..2020-12 traded by the spec's exit (stop as in condition 10, 1.75 R target, 2 s market
  entry on ticks, 15:50 flat, 1 MNQ, $4.00), dedup by condition 10, max 3 a day / 2-loss lockout / 10-bar cool-down as the spec.
  Reported: $ a trade, n, day-block CI; compared with the coded rule's -$2.91. EXPLORE (the build window is read), no verdict.
- Test B (Neon on the scan): 60 scan fires on dates not used in rounds 1-3 (one per date, seed 20261209 + 4), charts and stats exactly
  as round 3, Neon Medium calls them blind (3 batches of 20); scored as round 3 with the coin-flip placebo; the mechanical result on
  the SAME 60 beside it (does Neon's yes / no add to the scan?).
- Next: if A or B is clearly positive with n >= 40 trades, the sealed 2021-01..2025-05-16 window gets ONE pre-registered look of that
  exact procedure; else park with the numbers.

## Addendum 5 (frozen 2026-12-09 evening, before any outcome of the revised scan): Neon's scan v2
The v1 scan fired 8 times in 4 years (C8, the 20-bar delta zero-cross on the rejection bar, made C6+C7+C8 near-exclusive). Neon was shown
ONLY the outcome-free funnel counts and asked to revise to its own 1-3 a week, keeping what defines the setup. Its revision (verbatim:
`docs/LEVEL_ABSORB_NEON_SCAN_SPEC_V2_20261209.md`) changes three conditions, the rest unchanged:
- C4: RTH / day VWAP allowed up to 2 earlier episodes (as the static levels).
- C8: short = bar delta < 0 AND (5-bar delta falling on bar t OR bar-delta clock-hour z <= -0.50); long mirrored.
- C9: log lambda ratio >= -0.25 OR large-print bounce-minus-push >= -0.15.
- Coded as `level_absorb_scan.py` with env SCAN_V2=1 (v1 kept, its outputs untouched); dry counts (no outcomes) first. Test A and
  Test B exactly as addendum 4 on the v2 fires (Test B picks: dates unused in rounds 1-3). If the v2 dry count is outside 0.5-5 a
  week, Neon is NOT asked again; the counts are reported and the scan parked as written.
- v2 dry (outcome-free, 2026-12-09): 296 fires on 242 days, 1.33 a week (median 1; 40% of weeks none, max 8); by year 2016 Q4 5,
  2017 31, 2018 111, 2019 61, 2020 88 (quiet 2017 mostly fails C3's volatility band); short 147 / long 149. Inside 0.5-5 a week, so
  it goes forward. Test A waits for Neon's answer on what it needs (asked the same evening); any exit change it asks for is frozen
  here BEFORE Test A is run, never after.

## Addendum 6 (frozen 2026-12-09 evening, before Test A on v2): Neon's needs answer (verbatim: scratch/edge_plan/level_absorb/neon/needs_raw.md)
- Neon: the 2 s entry is acceptable only with an IOC cap (already in the code: 0.35 sigma chase); target stays 1.75 R; small stops are
  crushed by a fixed $4 / $7 cost. Audit: its cost math is right (at R 6.25 pts, the v2 median, break-even win rate 48% vs 36% before
  cost); its sigma claim (1.5-3 pts) understates the fires' real sigma (median 3.9 pts 2017 to 11.3 pts 2020).
- No minimum-R floor is added to Test A (an 8-pt floor keeps 86 of 296 fires and would bias toward 2020's volatility). Instead Test A
  ALSO reports, with no new test: gross R a trade before costs (the era-free edge), by-year, and by stop-size tercile. The $4 net stays
  the headline.
- Test B (Neon blind) switches to Neon's requested packet: 12 per batch, 1-minute wide chart (prior RTH + overnight + today) with
  profiles, close 500V chart of the last 60-80 bars with bar delta / 20-bar delta / bar seconds, footprint of the last 8-10 bars, levels
  only in range, and its numbers table (R in pts and sigma, cost-to-R at $4 / $7, distance in R to the nearest opposing major level,
  VR(5), the scan's measures). Built and frozen before any Test B call.

## Stopped 2026-12-09 (user): Test B not run
After Test A on scan v2 (look 1170, -$2.73 a trade, gross +0.02 R) the user stopped the line: Neon's feedback on each single item is
useful, but assembled into one whole setup it mixes the pieces. Parked with the numbers above; the sealed window stays unread; the
individual measures continue in row 428 (`docs/LEVEL_TOUCH_MEASURES_PREREG_20261209.md`).
