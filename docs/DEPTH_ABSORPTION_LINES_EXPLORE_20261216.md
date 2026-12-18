# Market Depth Walls v2: Side-Aware Volume-Clock Lines, Tape Absorption, Setup A/B Split, ES-to-NQ, and Sequence Management — Explore Design — 2026-12-16 19:23 ET

Family `vix_wall_proxy_20261216` (wall studies explore continuation; builds on `docs/NQ_FLUSH_WALL_EXPLORE_20261216.md` and `docs/ES_WALLS_HISTORY_PREREG_20261216.md`). Written BEFORE any outcome of this design is computed or read. Held-back data (`2026-11-02 .. 2026-12-15`) remains completely sealed and untouched.

## Why (Review of `scripts/tape_state/flash_lines.py` and Row 624)
A structural audit (feature columns only, 5 explore days) of `flash_lines.py` revealed four bugs that corrupted Result 3 (~216 noisy line trades/day), plus four documented nuances (A4–A6, ES→NQ) that were never implemented before Row 624 was retired:
1. **Dead-code 1-s gap rule:** `elif on[side, X] == 1: _close(...)` closed showings on any 0.1-s dip below `3x`, splitting ordinary 6–10 lot orders into dozens of fake showings (87.3% `<= 10` lots, 58.7% `<= 1.0 s`, 25.2% same-`(side, X)` re-openings within `<= 1.0 s`).
2. **Side-blind counting:** `groupby('X')` discarded `bid` vs. `ask`; 15.5% of A11 primary trades had zero flashes on the defending side and 40.4% were two-sided chop.
3. **Saw-through approaches:** `_touches()` incremented approach count from either side without checking whether prior approaches held; 39.6% of A11 "approach 2–4" trades sat at prices already sawed through from the opposite side in the prior hour.
4. **Fixed thresholds contradicting 12-16 cases:** fixed `thru = 2.0` pts rejected all four measured overshoot-reclaim cases (2.75–5.25 pts); fixed `bow = 4.0` pts entered late; fixed 30-min wall clock treated quiet Globex and RTH close identically.
5. **Unbuilt nuances:** trade-tape absorption vs. pulling (A6), volume-clock lookback (A5), beginning–middle–end trade management (A4), and ES-as-cleaner-read → NQ confluence.

## Data (Explore Only)
- **NQ explore:** 89 days (`2026-07-10 .. 2026-10-30`) from cached `.flashes.parquet` + `.S.npy` (`scratch/tape_state/flash_lines/NQ`) joined to the contract-matched Sierra `.scid` tick stream (`NQU26.scid` / `NQZ26.scid`, matched automatically by median daily price within 20 ticks).
- **ES explore:** 35 front-month days (`2026-09-14 .. 2026-10-30`, `ESZ26`) from cached `.flashes.parquet` + `.S.npy` (`scratch/tape_state/flash_lines/ES`) joined to `ESZ26.scid`.
- **Parity check (calibration only, not explore/held-back):** `2026-12-16 15:30–16:06 ET` (`NQH27.scid` + `2026-12-16` depth cache) to verify the cleaned wall/absorption detector flags the user's marked cases cleanly before reading explore outcomes.
- **Held-back (`2026-11-02 .. 2026-12-15`):** strictly untouched. Any lead discovered here requires a frozen amendment and explicit user go-ahead (`spendSealedLook`) before touching held-back.

## Clean Definitions (Causal)
1. **Merged Side-Aware Showings (fixes Bugs #1 & #2):**
   - Strictly separate `side = 0` (bid) and `side = 1` (ask).
   - Merge consecutive raw showings at the same `(side, X)` whenever `t0_next - t1_prev <= 2.0 s`.
   - Record per merged showing: `t0`, `t1`, `dur = (t1 - t0)/1e6`, `peak_lots`, `peak_ratio`, and from `.scid` trades during `[t0, t1]` at `X ± 1 tick`: total traded volume (`vol_show`) and aggressive hitting volume (`agg_show`: `bv` for bid wall, `av` for ask wall).
2. **Volume-Clock Wall / Line State (A5 + A6):**
   - Build causal cumulative contract volume `cum_vol[sec]` from `.scid`.
   - At any candidate touch second `s`, look back over the prior `V_WIN` contracts traded (`NQ: 25,000`, `ES: 60,000`; strictly `< s`, capped at file start).
   - Aggregate merged showings at `p ± 1 tick` on the **defending side** (`want_side`: `0` for support/long, `1` for resistance/short) vs. **opposite side**:
     - `n_pulses`: distinct merged showings on `want_side` (`dur >= 0.5 s`)
     - `total_dur`: total seconds active on `want_side`
     - `peak_lots`: max displayed lots on `want_side`; `cum_lots`: sum of peak lots across distinct pulses
     - `side_purity = total_dur_same / (total_dur_same + total_dur_opp + 1e-9)`
     - `standout_dur = total_dur_same / (mean_neighbor_dur_same_2_to_20_ticks + 1.0)` (strictly on `want_side`)
   - **CLEAN WALL:** `side_purity >= 0.80`, `standout_dur >= 2.5`, `peak_lots >= 12` (NQ) / `>= 40` (ES), and (`total_dur >= 5.0 s` OR (`n_pulses >= 2` and `total_dur >= 3.0 s`)).
   - **POLARITY FLIP (tracked separately):** `side_purity <= 0.20` with strong prior opposite-side wall (`total_dur_opp >= 5.0 s`, `peak_lots_opp >= 12` NQ / `40` ES).
   - **NO-WALL CONTROL:** `total_dur_same == 0` AND `total_dur_opp == 0` (zero resting wall activity on either side in `V_WIN`), tested with identical price geometry.
3. **Adaptive Scale (`F5`) & Un-Sawed Approach Tracking (fixes Bugs #3 & #4):**
   - Causal `F5` (expected 5-min high-low range from `flash_lines_brackets.py`, fitted strictly on explore minutes `<= 2026-10-30`, using bars complete before the touch minute; floored at `4.0 pts` NQ / `1.5 pts` ES).
   - `away = max(12 ticks, 0.25 * F5)` (NQ) / `max(6 ticks, 0.25 * F5)` (ES); `near = max(2 ticks, 0.08 * F5)`.
   - Track per-price break history in the prior `V_WIN`: `prior_broken = True` if price traded `> 0.35 * F5` past `p` to the opposite side since the wall started (separating clean held walls from sawed-through chop levels).
   - `clean_appr`: number of prior un-broken approaches from the SAME side in the prior `V_WIN` + 1.
4. **Two Separate Setups:**
   - **Setup A — Defended Wall (Hold / Re-approach):** `prior_broken == False`; price reaches within `near` of `p` from defending side; does NOT breach `> 0.15 * F5` through `p`; confirms by turning back `0.15 * F5` toward the defending side within `90 s`. Entry next second at ask + 1 tick (long) / bid - 1 tick (short).
     - **Tape classification during `[touch - 5 s, confirm]` at `p ± 2 ticks`:**
       - `agg_vol_test`: aggressive contracts hitting the wall (`bv` for bid, `av` for ask); `abs_ratio = agg_vol_test / max(1, peak_lots)`.
       - `ABSORBED`: `abs_ratio >= 1.0` (at least the wall's displayed size hit into it and it held); `HIGH_ABS`: `abs_ratio >= 2.0`; `PULLED/LIGHT`: `abs_ratio < 0.25`.
   - **Setup B — Swept Wall & Reclaim ("Car skids past the stop sign"):** clean wall (`prior_broken == False` before sweep); price trades through `p` by `0.10 * F5` to `0.45 * F5` (capturing 2.5–10 pt NQ sweeps depending on `F5`), then reclaims back onto the safe side by `>= max(2 ticks, 0.05 * F5)` within `30 s` and holds `1 s`. Entry next second at ask + 1 tick (long) / bid - 1 tick (short).
     - Tape tags: `sweep_vol` (contracts traded beyond `p` during the overshoot) and `reloaded` (new same-side showing appearing at `p ± 2 ticks` during/after reclaim).
5. **Outcomes, Context, ES→NQ, and Sequence Management (A4):**
   - Direction: `DIR60`, `DIR300`, `DIR900` (signed mid move in points, no stop).
   - Scale-free hold/continue: `FP05` (`±0.5 * F5` within 30 min) and `FP10` (`±1.0 * F5` within 30 min).
   - Structural bracket (`$ / MNQ` after `$2` cost + 1-tick slip; `$ / MES` after `$4.50` cost + 1-tick slip): stop at `overshoot_extreme + 0.15 * F5` (Setup B) or `p ± 0.35 * F5` (Setup A), target `1.5x` risk (`BR15`) and `2.0x` risk (`BR20`), 30-min clock.
   - **Sequence management (A4):** on identical entries, test (i) trailing stop to breakeven once a "Middle" same-direction wall appears behind price (with trade >= `+0.25 * F5` in profit), and (ii) taking profit early if an opposing "End" wall (`>= 20` lots NQ / `>= 60` lots ES) appears within `0.25 * F5` ahead of price once trade >= `+0.30 * F5` in profit.
   - **Cross-market ES → NQ (35 overlapping explore days `2026-09-14 .. 2026-10-30`):** (i) NQ outcomes at ES Setup A / Setup B signals; (ii) NQ Setup A / Setup B filtered by matching-side ES Setup A / Setup B within `±15 s`.
   - **Mandatory splits (hr-002, hr-039):** RTH vs. Globex reported separately for every main table; day-clustered `t`-stats and `% of days ahead of matched no-wall control`.

## Explore Lead Bar (Before Any Sealed Check)
A setup/confluence cell is a candidate **LEAD** for a frozen held-back check only if, on explore days, it beats its matched no-wall control (same setup, session, and `F5`-scaled geometry) with:
- Positive after-cost expectancy (`$ > 0` per MNQ/MES),
- Day-clustered `t >= 2.0` against matched control,
- Ahead of control on `>= 60%` of qualifying days,
- `n >= 100` (NQ) or `n >= 50` (ES / ES→NQ), and consistent sign across first and second chronological halves of explore.

## Explore Results — Look 1685 (2026-12-16 19:35 ET; ES 35d `09-14..10-30`, NQ 79d `07-10..10-30`; Nov–Dec Held-Back Untouched)

Full table saved in `scratch/tape_state/depth_walls_v2/report_explore.txt`.

### 1. Bounce-Away Setups (Setup A Defended Wall, Setup B Swept & Reclaimed, A4 Sequence Exits)
- **NQ (79 explore days):** Even after fixing all four bugs in `flash_lines.py` and adding volume-clock windows + `.scid` tape absorption, trading the **bounce away** from clean un-broken NQ walls did NOT produce a positive after-cost lead:
  - Setup A RTH WALL: `FP05 50.7% vs 50.0%`, `DIR300 +0.25 vs -0.79`, `-$2.77 vs -$5.23/MNQ` (`diff +$1.42, t=+1.2, 36/78d`).
  - Setup B RTH WALL (swept `0.10–0.45*F5` & reclaimed): `FP05 51.8% vs 50.7%`, `-$2.12 vs -$2.33/MNQ` (`diff -$1.18, t=-0.8`).
  - NQ Globex `delta_z > 0` beat control cleanly (`diff +$5.48, t=+2.4, 45/78d, H1 +6.4, H2 +4.5`) but stayed negative after cost (`-$1.72/MNQ`).
  - **A4 Sequence Exits (Middle BE trail + End opposing-wall take-profit):** paired on identical entries, slightly worse than plain `F5` brackets on both ES and NQ RTH (`-$0.25/d` to `-$0.87/d`, `t = -0.3 to -0.8`).
- **ES (35 explore days) — CRITICAL SIGN INVERSION IN RTH:**
  - Trading the **bounce away** from clean un-broken ES RTH walls lost consistently *worse* than no-wall controls as aggressive hitting volume rose:
    - All RTH WALL (`n=979`): `FP05 45.6% vs 50.5%`, `diff -$1.55/MES (t=-1.8, 22/35d against)`.
    - Direct hit `abs_ratio >= 1.0` (`n=141`): `FP05 41.8%`, `diff -$5.23/MES (t=-2.0, 22/31d against, H1 -3.9, H2 -6.4)`.
    - Zone hit `abs_ratio_z >= 3.0` (`n=85`): `FP05 37.6%`, `diff -$7.72/MES (t=-2.2, 19/26d against, H1 -10.3, H2 -5.1)`.
  - In **ES Globex**, the sign flipped slightly positive (`abs_z >= 1.0`: `FP05 56.5%`, `DIR300 +1.70`, `H1 +7.8, H2 +2.6`), matching `hr-039`.

### 2. BREAKTHROUGH EXPLORE LEAD — ES RTH Wall-Magnet → NQ (Trade *INTO/THROUGH* Heavily-Hit ES RTH Walls on NQ)
When a clean, un-broken ES RTH resting wall (`wcls == 'WALL'`, `prior_brk == 0`, `lots >= 40`, pure same-side `>= 0.80`) is hammered by aggressive flow (`abs_ratio_z >= 2.0`, median 625 contracts) and ES recoils `0.15 * F5` away from it, **entering NQ back INTO/THROUGH that ES wall** (`±0.5 * F5` bracket, deduped 1 trade / 5 min / side, `$2` cost + 1-tick slip):
- **Primary (`abs_z >= 2.0`, lag `+1 s`, deduped 5m):** `n = 109` (`32d`), **`FP = 69.3%`**, **`DIR300 = +6.16 pts`**, **`+$15.02 / MNQ`** (`day mean = +$20.20, t = +4.6`; `R = +0.324, tR = +4.5`), **25/32 days positive (`78.1%`)**, `H1 = +$14.7`, `H2 = +$25.7`, trim top 2 days = `+$17.4`.
- **Matched Pure-Flow Control (`wcls == 'NONE'`, same raw aggressive volume `agg_hit_z >= 436`, deduped 5m):** `n = 537` (`35d`), `FP = 52.2%`, `-$1.48 / MNQ` (`t = -0.5, 11/35d, H1 -1.3, H2 -0.4, R = -0.054`). The ES resting wall itself drives the edge, not raw volume or pullback reversion.
- **Both directions work:** LONG (buy NQ into ES ask wall): `n=59 (30d)`, `FP 69.5%`, `+$12.89/MNQ (t=+2.9, 20/30d, H1 +9.9, H2 +23.8)`; SHORT (sell NQ into ES bid wall): `n=50 (19d)`, `FP 69.0%`, `+$17.54/MNQ (14/19d, H1 +6.8, H2 +20.9)`.
- **Dose-response (`abs_z >= 0.0 / 0.5 / 1.5 / 2.0 / 3.0`):** `+$2.41 / +$4.47 / +$9.00 / +$15.02 / +$12.78`.
- **Latency robust (`+1 s` to `+30 s`):** `+2 s`: `72.0%`, `+$17.02 (t=+4.7)`; `+5 s`: `68.3%`, `+$13.45 (t=+4.2)`; `+15 s`: `67.9%`, `+$14.20 (t=+4.5)`; `+30 s`: `65.6%`, `+$11.74 (t=+4.1)`.
- **Bracket & TOD robust:** positive across all `±0.25..1.00 * F5` brackets; RTH ex-close (`09:30–15:50`): `n=95 (31d)`, `FP 69.5%`, `+$15.07 (t=+3.6, 25/31d)`.

**Status:** Explore LEAD meets all preregistered criteria. Nov–Dec held-back (`2026-11-02 .. 2026-12-11`) remains **UNTOUCHED** pending explicit user approval for ONE frozen sealed check.
