# Row 430: Bollinger squeeze, delta flip, CVD divergence: on price alone and at levels / with setups (frozen 2026-12-09 night, before any look)

Family / claim `squeeze_flip_cvd_20261209`. User 2026-12-09: 'Could the bolinger squeeze be a setup?'; 'I want to use it with our setups
and without just off of price'; on Neon's studies: 'Delta and the others'. The delta-flip stars are the user's own tool ('nice to use
them against market levels with a delta flip'; 'the stars are delta flips ... when the delta flips from positive to negative or vice
versa'). Script (to build) `scripts/edge_plan/squeeze_flip_cvd.py`, reusing row 429's bar cache / trade walk (next_move_seq.py) and row
428's touch episodes (level_touch_measures.py, level_absorb_blind_stats.py). hr-022: no re-implementation.

## Common rules
- NQ, all hours unless stated; costs $4.00 (and $7 stressed) a round trip, 1 MNQ, $2/pt; entry = next minute's open after the signal
  bar closes (cv-118); flat 15:50 for 09:30-15:50 entries, else 16:59 (prop flat).
- Exit (all parts, symmetric so no placebo trap, cv-029): stop 1 x ATR14 of the signal timeframe, target 1 x ATR14, time exit after 12
  bars of that timeframe. Also reported (no test): a 2 ATR target / 1 ATR stop arm with its random-direction placebo.
- Thresholds are rolling percentiles of each series' own recent past (hr-003), never fixed numbers, except the textbook band settings.
- One position at a time per part and timeframe. Day-block bootstrap one-sided p via scripts/quant/validate.py; RTH and Globex
  reported separately for every part (hr-002).
- Windows: explore only; nothing after 2020-12-31 is read. A pass earns ONE look on 2021-01..2025-05-16 (user's go) and a forward slot
  in the tracking tournament; never the app first. Everything goes into the tracking tournament regardless (user: 'I just want to track it').

## Part S: Bollinger squeeze (price only), 4h / 1h / 15m, 2011-01..2020-12 (minute bars, row 429 cache)
- Squeeze ON: Bollinger(20, 2.0 SD) entirely inside Keltner(20, 1.5 x ATR20) (the textbook TTM definition), AND band width in the
  bottom 20% of its own prior 250 bars. A squeeze must last >= 6 bars.
- Fire: the first bar within 10 bars after the squeeze ends whose CLOSE is outside a Bollinger band; direction = that side.
  S1 plain; S2 confirmed: the breakout bar's volume z (same clock slot, prior 20 sessions) >= its own 70th percentile of the prior 250
  breakout bars (rolling). Counted tests: 3 timeframes x 2 = 6.

## Part G: squeeze as a gate on our setups (with setups), 2016-10..2020-12
- The setups' own historical rule replays (break and run, row 325; strong open, row 304), never live / forward rows (blind streams:
  counts only). The 2010-2016 vault is CLOSED to break-and-run filters (row 391), so 2016-10..2020-12 only.
- Gate: the setup's signal bar is within 10 bars after a 15m squeeze ended (Part S definition). Test: mean net $ of gated trades minus
  ungated trades > 0 (same trades, split; hr-041/042). Counted tests: 2.

## Part F: delta flip, 2016-10..2020-12 (500V bars from ticks)
- Two definitions (the user's Sierra formula is not yet known; if the user names it, only that one is reported as primary): F-bar = the
  500V bar's own delta changes sign vs the previous bar's; F-20 = the 20-bar rolling delta (the user's Sierra setting: rolling 20, reset
  at the trading-day start, sessions separate) crosses zero.
- At levels: row 428's touch episodes (entry levels of round 3, 09:35-15:40). Flip = a flip in the bounce direction within the 3 bars
  after the touch bar. Outcome = +1 x 15m ATR in the bounce direction before -1 x 15m ATR (bigger than row 428's 1-minute ATR), trade at
  $4. Test: flip touches' mean net $ > no-flip touches' (same episodes). Counted: 2.
- Price only: every F-20 flip anywhere, all hours, trade in the flip's direction, 15m ATR exit. Counted: 1 (F-bar anywhere is too
  frequent to trade; reported only).

## Part C: CVD divergence, 2016-10..2020-12
- CVD reset at 09:30 (the user's Sierra chart) for RTH; at 18:00 for Globex.
- At levels: at a touch from below (resistance), price at the touch is above its highest high of the prior 30 bars while CVD is below
  its value at that prior high (bearish divergence); mirrored at support. Trade the bounce direction, 15m ATR exit. Test: divergent
  touches net $ > 0 AND > non-divergent touches. Counted: 1.
- Price only: same divergence at any new 60-bar high / low (500V), trade the divergence direction. Counted: 1.

## Verdict
13 counted tests, Holm at 0.10. A part PASSES with a Holm-adjusted p < 0.10 AND a positive mean in both halves of its window AND
>= 0.5 trades a week. Per part, the report says what failed (e.g. 'squeeze breaks went the right way but not after costs'). NOT
SHOWN parts park under co-025 and still enter the tracking tournament as forward entries.

## Addendum 1 (2026-12-09 night, before any look; Neon's review `scratch/neon_models/neon_review_raw.md`, audited by Claude)
Neon said the definitions did not match how traders use the tools; accepted where its reason is mechanical:
- Part S: the textbook TTM entry is the RELEASE, not a later band close. Squeeze ON = Bollinger(20, 2) inside Keltner(20, 1.5 ATR20) for
  >= 3 bars (the extra bottom-20% width filter and the 6-bar minimum are dropped: over-stacked). Fire = the first bar the squeeze turns
  OFF; direction = sign of (close - the 20-bar midline) on that bar (TTM momentum sign). S1 = release; S2 = release + the volume
  confirmation as before. Still 6 counted tests.
- Part G: the setup's signal must come while a 15m squeeze is ON or within 2 bars (30 min) after its release (not 10 bars).
- Part F: F-20 = the 20-bar rolling delta crosses zero AND the signal bar's own delta has the new sign (so a big bar rolling off the
  window cannot make a flip alone). F-bar stays the pure sign change (the user's description of the stars).
- 500V-signal entries (Parts F, C) = 2 s after the signal bar's end on ticks (as row 427), not the next minute's open.
- Part C: the lookback stays inside the current CVD session (no comparison across a reset). Divergence is against a COMPLETED swing
  pivot (a high with 3 lower highs each side) within the session's last 60 bars; entry only when, within 3 bars of the new extreme, a
  bar closes back beyond that pivot (the reversal confirmation). At levels: the pivot may be anywhere in that 60-bar window.
- Not adopted: purging the 12-bar label overlap at row 429's fold edges (it can only touch calibration, not the test; noted there).

## Addendum 2 (2026-12-09 night, after the outcome-free dry counts, before any look): the builder's calls, accepted as built
Dry (no outcomes): S 4h S1 0.36 / S2 0.09 a week and G strong-open gated 0.14 a week will fail the >= 0.5 rate rule by count; S 1h S2
0.67; the rest 0.8-12 a week. Level parts are RTH only (episodes 09:35-15:40). Accepted unchanged: BB population SD; G = squeeze ON >= 3
bars or release + 2 bars on the latest closed 15m bar, replay gross at $4 / $7, no sequencing; level F arms both enter 2 s after bar
i+3; C at levels uses the highest qualifying pivot in the window, the rest arm enters after the flagged median confirmation delay; F / C
exits on the 15m ATR14 with a 180-minute time exit; halves split at the window's date midpoint; no extra divergence floor (the prereg
has none; loose definitions are judged as written). Setup replays matched their saved runs (break 1980/1980, strong open 446/446).

## Addendum 3 (frozen 2026-12-09 22:18 ET, before the rerun): bug-fix rerun and the code-review fixes
Why a rerun: look 1174 ran on a minute cache laid out in four contract blocks instead of date order (found 2026-12-09 night, fixed
at the source in `next_move_seq.order_sessions`, caches rebuilt and verified time-ordered). About 70% of the level-touch episodes
lost their 15m ATR and never became signals (21,380 of 71,784), and the gated counts were a fraction of the real ones (break gate
164 -> 566, open gate 30 -> 121). Look 1174's numbers are superseded; the file is kept as `result_prefix_20261209.json`.
The rerun is logged as a NEW look labelled "bug-fix rerun of look 1174". Same 13 counted tests, same Holm 0.10, same windows.
Regression check: Part S1 never crossed a contract block, so its counts (179 / 1,154 / 5,046) and results must reproduce exactly.
An independent code review (Sonnet, outcome-free, 2026-12-09 night) found no lookahead in any signal, entry, ATR or gate. Its
fixes, with Claude's decisions:
1. C_LEVEL comparison arm (a defect): touch bars with an UNCONFIRMED bounce-direction extreme were put in the rest arm using bars
   after their own entry. They now leave the rest arm and are reported as their own arm. The rest arm is entered at each delay
   0-3 bars and weighted by the flagged arm's own delay shares (entry-timing control, hr-042); the counted "above rest" leg uses
   that delay-matched rest, both arms recomputed inside each day-block resample (hr-041). The old delay-0 rest is reported.
2. C "new extreme" (definition vs plan): the code counted any bar beyond the pivot. A divergence needs a NEW high or low, so the
   bar's high must exceed every high since the pivot (mirror for lows), in the price-only and the level form. The old loose
   definition is reported beside it, not counted.
   Items 1 and 2 change what the two C tests measure and were decided AFTER look 1174's C numbers were seen (neither C test
   passed there). They follow the plan text and a control-arm defect, not those numbers; both old forms stay visible.
3. C_LEVEL PASS also needs the flagged arm's own net positive in both halves, not only the difference.
4. The bootstrap day list is the union of the minute-cache sessions and the 500V dates (15 dates were missing from it).
5. Guards: strictly-increasing keys asserted before every as-of lookup; the dry stage fails if fewer than 99% of level episodes
   resolve an ATR, so the cache-order failure cannot recur silently.
6. F-bar carries the sign through an exactly-zero-delta bar (+, 0, - is a flip), as F-20 already did.
7. Selftest lines that could not fail are replaced by ones that can.
Reading notes for the write-up (no rule change): $4 is 0.44 R on the 15m squeeze at the 2011-2017 point scale, so "right way
before costs" there is largely scale (gross R is the scale-free number); the 4h time exit is never reached (the flat clock ends
every 4h trade first); about half of all level "touches" are not approaches from the labelled side (row 428 review), so the level
tests cover the pooled population.

## Addendum 4 (frozen 2026-12-10 03:05 ET, after the fixed script's outcome-free dry run, before the rerun): the fix builder's calls, accepted as built

The Addendum 3 fixes are in `scripts/edge_plan/squeeze_flip_cvd.py` (selftest 59/59, rerun by Claude; `_pivot_div`, the C level sets, the delay-matched bootstrap and the look-reuse code read by Claude). No outcome was read between Addendum 3 and this note.

- **Dry counts (outcome-free):** S1 unchanged at 179 / 1,154 / 5,046. C at levels under the strict new-extreme rule: flagged 2,821 signals (1,216 trades possible, 5.60 a week), unconfirmed extremes 2,987 (own reported arm, in no comparison), rest 65,976. C anywhere 21,748 signals (4,641 possible, 21.39 a week). F-bar anywhere 384,447 (zero-carry rule). Every signal set resolves above the 99% floor. The P-window day list is 1,085 days (was 1,070: 15 500V dates that are not minute-cache sessions are now included), which changes the per-week denominators of parts G, F and C.
- **Delay weights:** the shares of the flagged arm's TAKEN trades (after its own one-position sequencing), recomputed inside every resample and inside each half. Each of the four rest-delay arms is sequenced on its own.
- **C at levels counted p:** the larger of (flagged net > 0) and (flagged > delay-matched rest). Four halves must be positive: the matched difference and the flagged arm's own mean, each in both halves.
- **Reported only, outside the 13 tests and outside Holm:** the old loose-extreme sets (`C_ANY_LOOSE`, `C_LEVEL_LOOSE`), the unconfirmed-extreme arm, each rest delay, flagged against rest at delay 0, flagged against the old rest arm.
- **F-bar:** the carried sign restarts each trading day; a zero bar itself never flips.
- **Look rule:** `run` refuses when `result.json` exists unless `--rerun-look <label>` is given; the old result is copied to `result_prefix_20261209.json` and a new look is logged before any outcome is read. Refusals (ordering, resolution floor, day lists) happen before the look is logged.
- **Not exercised before the rerun:** `run_stage`, `g_run`, `c_level_eval` and the tick walk on real data (synthetic selftests only).
- **Tracking tournament:** T3 now uses the strict divergence and T4 the zero-carry rule; both change forward-only (no forward day has been logged yet).
