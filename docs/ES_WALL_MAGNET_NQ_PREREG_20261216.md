# ES RTH Wall-Magnet → NQ (and ES): Sealed Held-Back Check — Pre-Registration — 2026-12-16 19:53 ET

Family `vix_wall_proxy_20261216` (builds on `docs/DEPTH_ABSORPTION_LINES_EXPLORE_20261216.md`, explore look `1685`). Written and frozen BEFORE any held-back day (`2026-11-02 .. 2026-12-11`) is replayed or read for outcomes. User explicitly approved spending the held-back check on ES & NQ (2026-12-16 19:51 ET).

## Hypothesis & Mechanism
In RTH (`09:30–16:10 ET`), when a clean, persistent, un-broken ES resting depth wall (`>= 40` contracts, pure same-side `>= 0.80`, `standout >= 2.5`) is hammered by aggressive ES trade flow (`abs_ratio_z >= 2.0`, i.e. aggressive contracts hitting the wall zone `>= 2×` the wall's peak displayed size) and ES recoils briefly (`0.15 × F5_ES`) away from the wall, institutional flow is actively consuming a known liquidity pool rather than being repelled by it. Price tends to return INTO and THROUGH the ES wall, dragging the thinner, higher-beta **NQ** in that direction.

## Explore Basis (Look 1685, `2026-09-14 .. 2026-10-30`, 35 ESZ26 + NQZ26 days)
- **Primary (`ES WALL abs_ratio_z >= 2.0` → NQ `±0.50 × F5_NQ`, lag `+1 s`, deduped 5 min/side):** `n = 109` (`32d`), `FP = 69.3%`, `+$15.02 / MNQ` (`day mean = +$20.20, t = +4.6`; `R = +0.324, tR = +4.5`), `25/32` days positive (`H1 +$14.7, H2 +$25.7`).
- **Matched Pure-Flow Control (`wcls == 'NONE'`, `agg_hit_z >= 436`):** `n = 537` (`35d`), `FP = 52.2%`, `-$1.48 / MNQ` (`t = -0.5, 11/35d`).
- **Both sides:** LONG `69.5%`, `+$12.89/MNQ (t=+2.9)`; SHORT `69.0%`, `+$17.54/MNQ`. Latency-robust through `+30 s`.

## Frozen Rules (Zero Tuning Permitted on Held-Back)
- **Held-back window:** ALL matched ESZ26 (`>= 100 MB`) + NQZ26 (`>= 20 MB`) depth days in **`2026-11-02 .. 2026-12-11`** (`30` trading days).
- **F5 model coefficients:** Strictly frozen from explore minutes (`2026-07-10 .. 2026-10-30`) — NEVER refitted on held-back. `F5` at each entry minute uses only prior-20-session same-clock medians and bars strictly complete before the entry minute (causal).
- **Signal detector:** Exact `scripts/tape_state/depth_walls_v2.py` logic (`FL.replay` for ES `.depth`, exact 0.1-s book replay with intra-second `bb_min`/`ba_max` for NQ `.depth`, `.scid` matched by mid-day trade price, `2.0 s` chatter merge, `>= 0.5 s` min showing, `v_win = 60,000` contracts, `wcls == 'WALL'`, `setup == 1`, `prior_brk == 0`, `sess != 'globex'`, `abs_ratio_z >= 2.0`).
- **Primary Trade (ONE counted primary test):**
  - Instrument: **MNQ** (`$2/pt`, `$2.00` round-trip commission, 1-tick slip on entry and stop).
  - Direction: **INTO/THROUGH the ES wall** (`sg_rev = -sg`: BUY NQ when ES ask wall hammered; SELL NQ when ES bid wall hammered).
  - Entry: `entry_sec + 1 s` at NQ `ask + 1 tick` (long) / `bid - 1 tick` (short).
  - Deduplication: max 1 trade per `300 s` (5 min) per direction (`sg_rev`).
  - Exit: symmetric `±0.50 × F5_NQ` bracket (`stop` checked first each second using intra-second `bb_min`/`ba_max`), 30-min clock exit at mid if unresolved.
- **Matched Pure-Flow Control (same pass, identical geometry):** `wcls == 'NONE'`, `agg_hit_z >= 436` (frozen explore 25th percentile), deduped 5 min/side.
- **Rehearsal Gate:** Script MUST reproduce the exact explore numbers (`n = 109`, `FP = 69.3%`, `+$15.02/MNQ`, `day$ = +$20.20`, `t = +4.6`) with 0 mismatches BEFORE spending the sealed look.

## Pass / Fail Verdict Rule (Frozen)
Judged ONCE on the 30 held-back days (`spendSealedLook`):
- **CONFIRMED:** (1) trade-weighted AND day-mean after-cost `$/MNQ > 0`, (2) day-clustered one-sided `p <= 0.05` (`t > 0`) against 0 AND `WALL - Control > 0` (paired day-level), AND (3) `FP > 50%` on overall and consistent (not driven by one direction collapsing).
- **LEAN:** after-cost `$/MNQ > 0`, ahead of control, and one-sided `p <= 0.10`.
- **NOT CONFIRMED:** otherwise (no paper log, per user's 12-16 rule).

## Reported-Only Diagnostics (NOT Part of Primary Pass/Fail)
Reported beside on the same 30 held-back days for transparency:
1. Same ES wall-magnet signal traded on **ES (`MES`, `$5/pt`, `$4.50` cost + 1-tick slip)** (`FP` and `$/MES`).
2. `LONG` vs. `SHORT` separately; `RTH ex-close` vs. `Close`; `lag = +2 s, +5 s, +15 s`; `abs_ratio_z >= 1.5` and `>= 1.0` dose curve; chronological first half vs. second half of Nov–Dec; trimming top 2 days.

## Result — Look 1688 (Sealed Check, 2026-12-16 20:04 ET, `2026-11-02 .. 2026-12-11`, 30 days)
**VERDICT: NOT CONFIRMED (claim `es_wall_magnet_nq_20261216` recorded REFUTED; no paper log).**
Full printout saved in `scratch/tape_state/depth_walls_v2/sealed_check_1688.txt`.
- **Rehearsal (`2026-09-14 .. 2026-10-30`, 35d):** exact 0-mismatch reproduction (`n=109, 32d, FP 69.3%, +$15.02/MNQ, day$ +$20.20, t=+4.57`).
- **Primary Sealed Check (`2026-11-02 .. 2026-12-11`, 30d):**
  - `ES WALL abs_z >= 2.0 -> NQ`: `n = 196` (`29d`), `FP = 53.6%`, `DIR300 = -0.37 pts`, **`-$0.01 / MNQ`** (`day$ = -$0.14, t = -0.02, p1 = 0.5081, 16/29d, H1 +1.1 / H2 -1.3, R = -0.016`).
  - `Matched Pure-Flow Control (NONE agg >= 436)`: `n = 453` (`29d`), `FP = 51.8%`, `-$1.60 / MNQ` (`t = -0.11, 14/29d`).
  - `Paired day diff (WALL - CTRL)`: `+$0.35 / day` (`t = +0.05, p1 = 0.4808, 15/29d`).
  - `On ES itself (MES)`: `FP = 54.1%` vs. `54.5%` control (`-$5.94` vs. `-$5.33 / MES`).
  - `LONG` (`n=86`): `54.7%`, `+$2.04/MNQ (t=+0.78)`; `SHORT` (`n=110`): `52.7%`, `-$1.61/MNQ (t=-0.35)`; dose curve flat across `abs_z = 0.5..2.5`; lags `+2/+5/+15 s` flat (`+$0.18 / -$5.56 / +$2.00`).
- **Reported-Only VWAP & Market Level Alignment (`ESZ26.scid` exact prices, zero roll offset):**
  - **VWAP (`<= 2 pts`):** walls rarely sit on VWAP (`1.5%` held-back vs. `6.6%` ctrl; `9.2%` explore vs. `10.8%` ctrl).
  - **25/50-pt round numbers (`<= 1 pt`):** walls cluster heavily (`21.4%` vs. `8.8%` ctrl held-back; `15.6%` vs. `6.7%` explore), near flat (`+$1.47/MNQ` held-back, `+$0.92` explore).
  - **Prior-Day / Overnight levels (`PDH/PDL/PDC/ONH/ONL <= 2 pts`):** ONLY slice that held across both windows — explore `n=23 (14d), FP 69.6%, +$14.86, R=+0.428 (tR=+2.03)` and held-back `n=16 (13d), FP 75.0%, +$30.90, R=+0.468 (tR=+1.76, 9/13d, trim2 +$11.6)` — while **open-air** collapsed from `71.1% / +$17.65` to `51.1% / -$1.89`. Tiny N and post-hoc diagnostic (NOT confirmed); any future test requires a fresh frozen forward rule on `2026-12-17+`.

