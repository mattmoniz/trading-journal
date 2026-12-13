# Row 463: the departure entry ("the boat pulling away from shore"), whole setup as one conjunction

**Frozen 2026-12-11 16:31 EST (from `date`), before any departure outcome is read.** Counts-only dry runs (no P&L, no MFE) may be read before the look, to state power.

## The user's setup (2026-12-11, verbatim)
- "it might be a second, third, fourth push to see it going higher and higher or lower and lower. Don't get in until the order flow starts to show weakness on the opponent side. and then ride that sucker, tuck the stop away so you don't get stopped out from some weird wick"
- "You don't wanna get in in the middle of the fight. You wanna get in as the boat starts to pull away from shore."
- Targets: sized to the expected move left; a runner taking a first lot at about +12 to +20 (user about 16:28: "a runner idea that takes profit at 12 points to start ... based on what the expected move is").

## Population
- Fights at known levels: the row 457 episodes (`level_fight_hold.episodes`), LEARN 2023-04..2025-06, RTH and Globex. Minute bars from `tug_of_war.load_days()`, with aggressor buy / sell volume per minute.
- One trade per episode at most: the first qualifying fill. Identical fills (same day, minute, side) from overlapping episodes count once.

## The checklist (all causal, minute bars stamped at their start, cv-118)
1. **Fight at a known level:** the episode's zone, from its touch minute t. The search runs from t to t + 120 min, or the session cut minus 30 min, whichever is first.
2. **Swings:** `tug_of_war.zigzag` (causal; a swing counts only from the close of its confirming bar). The reversal size is r = max(3 pt, 0.03 x ADR20): half the fight model's R, so pushes inside a fight register.
3. **Staircase in direction d (long shown; short mirrored):**
   - two confirmed pushes H1 < H2;
   - pullback lows L1 (between H1 and H2) and L2 (after H2), with L2 > L1 (the pullbacks are defended);
   - L2 confirmed.
   - Recorded as NPUSH: the count of consecutive higher highs with higher lows that end at H2.
4. **The other side weakening on the latest pullback (H2 -> L2 compared with H1 -> L1):**
   - W1 shallower: depth (H2 - L2) < (H1 - L1).
   - W2 less of the other side's volume: sell aggressor volume over the H2 -> L2 bars < over the H1 -> L1 bars.
   - W3 less price per contract: depth / sell volume of the latest pullback < the same for the previous one.
   - WEAK = at least 2 of the 3. The score (0-3) is also reported.
5. **Departure entry:**
   - a buy-stop 1 tick above max(H2, the zone's top edge + tol), working from the bar after L2 is confirmed;
   - it is cancelled if price trades below L2 first, or after 30 minutes;
   - fill: the trigger price, or the bar's open if it gaps above, plus 0.25 slip.
6. **Stop tucked past wick reach:** L2 - 0.068 x ADR20 (the q90 skid, row 457 amendment K). The q80 tuck (0.033 ADR) is a described variant.

## Exits (one walk; the stop is checked first in each bar and a gap fills at the open, cv-030; costs 1.0 fee + 0.25 exit slip)
- **HOLD** (primary): to the stop or the session cut (RTH 15:58, Globex 09:29).
- **ROOM:** a target at the expected move left in the trade's direction:
  - for a long, the day's low so far (from 18:00) + ADR20, minus the entry; mirrored for shorts;
  - the target is at least 12 points.
- **HALF_ROOM:** half that distance, at least 12 points.
- **Fixed targets for the reach table:** +12, +20, +50 and +100.
- **Runners, per lot:** lot A at +12 or +20, lot B on HOLD; lot A at +12, lot B on ROOM.

## Arms and controls
- **DEP (the setup):** staircase + WEAK + departure fill.
- **C1 (same staircase, no weakening):** staircase with a weakness score of 0-1, the same entry rule. This isolates the user's "wait for the other side to weaken".
- **C2 (random direction):** at each DEP fill, a coin-flip side (seed 463), entry at the fill price, the same stop distance, the same exits. Fixed targets on a coin flip net about minus costs (row 462), so this is the bar.
- **Reference:** the row 460 resolution entries (HOLD -0.27, RTH +0.44).

## Tests (LEARN, one look; RTH and Globex separately, hr-002; Holm over the 2 x 2 = 4 below)
- **D1:** DEP HOLD net per trade > 0 (day-blocked, stationary bootstrap, mean block 5 days; one-sided p).
- **D3:** DEP HOLD minus C2 HOLD > 0, paired by trade.
- **Described, not in Holm:**
  - D2 DEP minus C1 (resampled by day);
  - the ROOM / HALF_ROOM / runner nets;
  - the reach table versus the break-even reach at +12 / +20 / +50 / +100;
  - by NPUSH (2 / 3 / 4+) and by weakness score;
  - by halves.

## Pass marks
- **A session passes** if all of these hold:
  - D1 and D3 both have Holm p < 0.10 with a positive mean;
  - D2 > 0;
  - both chronological halves are > 0.
- **The gate:** one look on CHECK 2025-07..2026-12-10 (reused, declared so) for each passing session. It needs HOLD net > 0 and DEP minus C2 > 0.
- **If nothing passes:** report the reach rate versus break-even and the MDE. Per co-025 the idea is not retired on one null. Next layers are:
  - the tick version (trapped big orders, from the row 457 Q tools);
  - the book days (2026-07 on).

## Priors and what would change my mind
- **A priori against:**
  - Row 453 found that, holding the 15-min return fixed, a steady staircase leans the OTHER way at a contested box.
  - Row 457 amendment O found that shrinking recoils are mostly price position.
  - So a staircase on its own is not expected to pay. The test is whether the weakening on the last pullback plus the departure fill adds direction.
- **If C1 does as well as DEP:** the weakening adds nothing, and the user's eye uses something these three bar measures don't capture.
- **If C2 does as well as DEP:** there's no direction, only the bracket.

## Power (counts-only dry run, about 16:33 EST, no outcome read)
- LEARN fills:
  - DEP: 4,362 RTH and 1,714 Globex;
  - C1: 3,801 RTH and 1,436 Globex;
  - over 559 days.
- Median stop: DEP 37.0 pt, C1 40.8 pt. Pushes: 2 = 4,971; 3 = 964; 4+ = 141.
- The weakness rule (2 of 3) keeps about half of the staircases, so it is a mild filter, not a rare one.
- With a per-trade SD of about 45 pt and a day-clustering design effect of about 2, the SE is about 1.0 pt (RTH). The MDE (80%, one-sided 0.10 after Holm) is **about 2.5 pt a trade**. Globex is about 4 pt.
- Code fix before the look: an order never works into the last 10 min before the session cut (`i_cap`).

## Results
(appended below after the run, never edited above this line)

### Result, look 1286 (2026-12-11 16:36 EST): NOT SHOWN, no gate spent
- **Overall:**

| | DEP (setup) | Coin-flip side, same fills | C1 (staircase, no weakening) |
|---|---|---|---|
| RTH HOLD per trade | +1.17 (CI -2.55 to +5.25) | +1.37 | -0.56 |
| Globex HOLD per trade | -2.45 | -1.87 | -3.21 |

- **D1 / D3, all Holm 1.0:**
  - RTH DEP minus random: -0.21 (CI -2.42 to +2.18).
  - D2 (DEP minus C1): RTH +1.73 (CI -1.77 to +5.31); Globex +0.76.
  - RTH halves: -2.05 / +4.77. Nothing passes.
- **Reach vs break-even (RTH DEP):** +12 74.9% vs 78.5%; +20 64.9% vs 67.4%; +50 40.5% vs 41.8%; +100 21.0% vs 21.6%. Still under at every size, but closer than row 462 (the +50 gap is 1.3 points, vs 2.1).
- **Exits, RTH DEP:**
  - ROOM (expected move left) -0.82; HALF_ROOM -1.47.
  - Runner A12 + B HOLD -0.32; A20 + B HOLD -0.14.
  - q80 tuck HOLD -0.34 (the q90 tuck is better).
- **Described (same look, from the saved trades): every positive cell is the first half of 2025.**
  - NPUSH 3+ RTH: +6.24 (N 818). By year: 2023 -0.85, 2024 -0.09, 2025 +37.84. The top 5 days are 156% of the total.
  - All DEP RTH by year: 2023 -1.18, 2024 -1.79, 2025 +12.17.
  - **Expected day size** (ADR20 / its trailing-250-day median, causal):
    - wide RTH +5.84 (2023 -0.74, 2024 -0.18, 2025 +14.95), with random on the same days +3.32;
    - wide Globex -7.12 (CI -12.6 to -0.6): overnight departures on wide days lose (hr-039 pattern).
- **Reading:**
  - The departure entry adds no direction over a coin flip in 2023-24.
  - The 2025 H1 crash months carry every positive number, and a coin-flip side with the same wide stop also made money then.
  - The weakening rule (2 of 3 bar measures) is a mild filter and moved RTH only +1.7 vs C1, inside noise.
- **Next layers (co-025, not retired):**
  - the regime-riding version (the setup switched on by its own recent results, CUSUM off), per the user's 12-02 'a regime pocket is edge if a causal rule detects it';
  - the tick layer (trapped big orders, absorption on the last pullback).

### Erratum (2026-12-11 evening, from the outside reviews `scratch/review_20261211/gemini.md` and `claude_fresh.md`)
- **The random arm reused the real fill, slip included.** A flipped trade therefore entered 0.25 pt in its favour, so r_HOLD was overstated by about 0.25 pt on average. Fixed in the code (`pr`); not re-run.
- **Corrected:** DEP minus random is about +0.04 instead of -0.21. The verdict is unchanged.
- **The coin-flip arm shares its side with the real trade half the time.** Real minus random is therefore half of real minus opposite. Future work reports the opposite-side arm.
- **2025-04-09 alone is 123% of DEP RTH's total.** Without the top 5 days, DEP RTH is -2.06.
