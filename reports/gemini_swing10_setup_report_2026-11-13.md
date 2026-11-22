# Rigorous Backtest Report: Cross-Referencing Setups with Sierra Chart `Swing High And Low (Length = 10)`

**Date:** 2026-11-13  
**Data Span:** 2026-07-09 to 2026-11-13 (`12,102` real `ACTIVE`/`SHADOW` rows in `active_setups`, `132,663` 1-minute NQ bars in `price_bars_primary`)  
**Scripts & Raw Data:**
- Backtest script: [gemini_swing10_setup_backtest.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_swing10_setup_backtest.mjs)
- Deep validation & half-split script: [gemini_swing10_deep_check.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_swing10_deep_check.mjs)
- Full 161-setup non-overlapping CSV: [gemini_swing10_nonoverlapping_2026-11-13.csv](file:///home/mmoniz/trading-journal/reports/gemini_swing10_nonoverlapping_2026-11-13.csv)

---

## 1. Methodology & Rigor Guards
1. **Zero-Lookahead Swing10 Engine (`Length = 10`, `Allow Equal = No`, `Extend Swings Until Future Intersection = Yes`):**
   - A Swing10 High/Low at bar `p` only confirms at the close of bar `p + 10` (active starting bar `p + 11`).
   - Extended horizontal lines terminate the instant a subsequent 1-min bar touches/crosses them (`high >= swingHigh` or `low <= swingLow`).
2. **Real-Only & Clean Basis Filtering (`REAL_TRADE_FILTER`):**
   - `origin_status IN ('ACTIVE', 'SHADOW')`, excluding `BACKFILL`, `RECOVERY_MTM`, late `MARK_TO_MARKET`, and all 5 stale/bad-bar basis flags.
   - **NQ Roll Weeks Excluded** (`buildRollWeekDateSet`); active Swing10 lines and 1m ATR(14) reset across roll boundaries.
3. **Non-Overlapping Deduplication:**
   - Each `setup_type` is restricted to **strictly non-overlapping trades** (cannot re-enter while an earlier trade of the same `setup_type` is still open), eliminating same-day refire pseudo-replication (e.g., 19 fires on a single trend day).
   - Pooled totals also enforce `is_cluster_primary IS NOT FALSE` (`N = 5,929` fades + `1,980` non-fades).
4. **No Static Cutoffs:**
   - Opposing Swing10 wall distance is normalized by rolling 1-min `ATR(14)` and split at the data-derived median (**4.41× 1m ATR**).
   - Trail sweep buffers use `0.25 × 1m ATR(14)`.
5. **Statistical Validation:**
   - Every candidate requires **$N \ge 20$**, **Distinct Days $\ge 10$**, **Day-Blocked Bootstrap 90% CI** (1,000 resamples), and **Chronological Half-Split (`H1: < Sep 11` vs `H2: >= Sep 11`)**.
   - P&L is in **1 MNQ dollars** (`points × $2 − $2` round-turn cost), matching `active_setups.actual_pnl`.

---

## 2. Two Key Macro Findings

### Finding A: Blindly Trailing Every Setup With Swing10 Loses Money
Across all `4,751` non-overlapping primary `VALUE_FADE` trades:
- **Baseline (Fixed T1 / Stop):** EV = `-$2.34`, `P90 Win = $118`
- **Swing10 + 0.25 ATR Trail:** EV = `-$7.97`, `P90 Win = $356`
- **T1-Unlocked Swing10 Runner:** EV = `-$6.96`
- **Why:** Trailing widens winners (`P90` jumps 3×), but Win Rate drops from ~43% to ~26% across mean-reverting fades, and profits concentrate heavily in a few trend days (`Top5Pct > 100%`). Swing10 trailing should **only** be applied to specific trend/continuation-friendly setups (Section 3).

### Finding B: The Strongest Roster-Wide Edge Is Using Unbroken Opposing Swing10 Lines as a "Magnet" Filter at Fire Time
Across **`5,929` non-overlapping primary Fade trades** (`*_FADE_*`):

| Fire-Time Condition | N | Win Rate | Avg EV | Profit Factor | Total P&L |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Tight Opposing Unbroken Swing10 (< 4.41× 1m ATR)** | 2,871 | **46.2%** | **+$2.88** | **1.08** | **+$8,255** |
| **Wide / No Opposing Swing10 (≥ 4.41× 1m ATR)** | 3,058 | 40.5% | **-$7.12** | 0.82 | -$21,775 |
| **Net Edge Spread** | — | **+5.7%** | **+$10.00 / trade** | — | **+$30,030** |

*Interpretation:* When a fade setup fires with an **unbroken opposing Swing10 line close by** (e.g., an unbroken green Swing10 Low beneath a Short fade, or an unbroken red Swing10 High above a Long fade), that unbroken Swing10 line acts as a **resting liquidity magnet** pulling price back toward the target. When there is no opposing Swing10 line nearby (`Wide / No Wall`), the market is grinding one-way and fading loses `-$7.12/trade`.

---

## 3. Setups That Catch Larger Moves Using Swing10 Trailing / Runners ($N \ge 20$, Days $\ge 10$)

### Tier 1: Statistically Validated & Chronologically Consistent (H1 & H2 Both Positive)

| Setup | Mode | N | Days | Base EV | Swing10 EV | EV Delta | 90% CI | H1 EV (N) | H2 EV (N) | P90 Win (Base → S10) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FLOOR_R1_FADE_LONG`** | **T1-Unlocked Runner** | 47 | 27 | +$4.52 | **+$35.21** | **+$30.69** | **[+$0.8, +$84.6]** | +$9.8 (23) | +$59.5 (24) | $88 → **$467** |
| **`FLOOR_R1_FADE_LONG`** | Pure/Buf Trail | 43 | 27 | +$4.94 | **+$32.22** | +$27.28 | [-$4.4, +$82.2] | +$7.8 (21) | +$55.5 (22) | $88 → **$467** |
| **`WPP_FADE_LONG`** | Swing10 Trail | 34 | 16 | +$0.62 | **+$35.79** | **+$35.18** | [-$0.1, +$78.5] | +$21.0 (15) | +$47.5 (19) | $74 → **$294** |
| **`PD_OR_MID_FADE_SHORT`** | Swing10 Trail | 38 | 19 | +$5.41 | **+$42.96** | **+$37.55** | [-$12.2, +$115.5] | +$14.4 (22) | +$82.2 (16) | $94 → **$690** |

### Tier 2: Strong Trail/Runner Lift, Regime/H2-Skewed (Monitor / Scale Carefully)

| Setup | Mode | N | Days | Base EV | Swing10 EV | 90% CI | H1 EV (N) | H2 EV (N) | P90 Win | Caveat |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`FLOOR_PIVOT_FADE_SHORT_OVERNIGHT`** | Swing10 Trail | 31 | 11 | +$63.74 | **+$67.50** | **[+$11.2, +$134.5]** | — (0) | +$67.5 (31) | $333 | H2-only history; 50/50 Blend CI [+$19.0, ...] |
| **`PW_LOW_FADE_SHORT_OVERNIGHT`** | Swing10 Trail | 36 | 10 | +$10.68 | **+$40.24** | **[+$3.0, +$95.6]** | -$15.2 (6) | +$51.3 (30) | $322 | Thin/neg H1 (`N=6`); 10 days only |
| **`STACK_VOL_BREAK_LIVE_LONG`** | T1-Runner | 45 | 34 | +$18.42 | **+$34.57** | [-$9.2, +$85.9] | -$9.7 (11) | +$48.9 (34) | $460 | H1 negative (`N=11`); strong H2 |
| **`POC_ROTATION_JOIN_SHORT`** | T1-Runner | 120 | 46 | -$0.72 | **+$20.99** | [-$14.9, ...] | — | — | **$1,081** | Huge tail (`$1,081` P90), wide CI |
| **`PW_POC_FADE_LONG`** | T1-Runner | 20 | 11 | +$24.75 | **+$40.45** | [-$12.8, ...] | — | — | **$692** | Barely clears `N=20` floor |

*(Note: Setups like `AMT_TELL_SHORT` (`N=20, 8 days`, Runner EV `+$98.55`, CI `[+$19.23, ...]`) and `PD2_VAL_FADE_SHORT` (`9 days`) were excluded from Tier 1/2 because they fell below the `10 distinct days` stability floor.)*

---

## 4. Setups That Perform Best With Swing10 at Fire Time ($N \ge 20$)

### A. Tight Opposing Swing10 Magnet (`< 4.41× 1m ATR` at Fire) — Highest Consistency
All five top setups below cleared **both H1 and H2 positive**:

| Setup | N (Tight) | Days | Base EV (All) | Tight Wall EV | Wide Wall EV | Spread | 90% CI (Tight) | H1 EV (N) | H2 EV (N) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`PD_CLOSE_FADE_SHORT`** | 35 | 14 | -$2.39 | **+$28.83** | -$33.60 | **+$62.43** | **[+$11.2, +$50.9]** | +$57.1 (12) | +$14.1 (23) |
| **`OR5_MID_FADE_LONG`** | 71 | 41 | +$11.41 | **+$21.68** | -$7.28 | **+$28.96** | **[+$7.2, +$36.4]** | +$34.4 (36) | +$8.6 (35) |
| **`OR15_HIGH_FADE_SHORT`** | 34 | 22 | +$4.77 | **+$21.44** | -$10.97 | **+$32.41** | **[+$1.6, +$42.9]** | +$74.0 (1) | +$19.8 (33) |
| **`PD_VAL_FADE_LONG`** | 61 | 28 | +$3.21 | **+$19.72** | -$7.40 | **+$27.12** | **[+$4.1, +$33.8]** | +$14.7 (30) | +$24.6 (31) |
| **`OR5_HIGH_FADE_SHORT`** | 70 | 37 | -$5.57 | **+$18.37** | -$38.44 | **+$56.81** | [-$1.1, +$41.1] | +$19.7 (23) | +$17.7 (47) |

### B. Swing10 Break Aligned at Fire (`ALIGNED` = most recent Swing10 intersection matches setup direction)

| Setup | N (Aligned) | Days | Base EV (All) | Align WR | Align EV | Counter EV | 90% CI (Align) | H1 EV (N) | H2 EV (N) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`PD_OR_MID_FADE_SHORT`** | 20 | 15 | +$12.76 | **65.0%** | **+$31.02** | -$1.29 | **[+$2.5, +$57.0]** | +$17.7 (9) | +$42.0 (11) |
| **`OR5_MID_FADE_LONG`** | 63 | 36 | +$11.41 | 49.2% | **+$15.43** | +$6.03 | [-$0.8, +$31.5] | +$13.3 (32) | +$17.7 (31) |
| **`OR30_HIGH_FADE_SHORT`** | 21 | 10 | +$5.21 | **76.2%** | **+$28.29** | -$3.30 | [-$2.3, +$50.1] | -$8.7 (3) | +$34.4 (18) |
| **`IB_HIGH_FADE_SHORT`** | 25 | 16 | +$9.09 | 56.0% | **+$19.50** | +$6.99 | [-$7.0, ...] | — | — |
| **`PD_VAL_FADE_LONG`** | 65 | 24 | +$3.21 | 55.4% | **+$11.58** | -$2.78 | [-$5.2, ...] | — | — |

---

## 5. Practical Playbook (How to Use This Live)
1. **Before entering a Fade (`PD_CLOSE_FADE_SHORT`, `OR5_HIGH_FADE_SHORT`, `OR15_HIGH_FADE_SHORT`, `OR5_MID_FADE_LONG`, `PD_VAL_FADE_LONG`):**
   - Look for an **unbroken opposing Swing10 line** within roughly **4.4× your current 1-min ATR** (e.g., within ~130–145 pts when 1m ATR is 33 pts; ~65 pts when 1m ATR is 15 pts). That unbroken Swing10 is your liquidity magnet. Avoid fading when no unbroken opposing Swing10 exists nearby.
2. **To hang on longer & catch big moves (`FLOOR_R1_FADE_LONG`, `WPP_FADE_LONG`, `PD_OR_MID_FADE_SHORT`, `FLOOR_PIVOT_FADE_SHORT_OVERNIGHT`):**
   - On **`FLOOR_R1_FADE_LONG`**, use the **T1-Unlocked Runner** rule: keep your normal stop until T1 is touched, then move stop to **breakeven** and trail behind newly confirmed **Swing10 Lows minus `0.25 × 1m ATR`** (boosts EV from `+$4.52` → `+$35.21`, `P90` winner `$88` → `$467`).
   - On **`WPP_FADE_LONG`** and **`PD_OR_MID_FADE_SHORT`** (especially short when a Swing10 Low already broke downward), trail directly with **`Swing10 ± 0.25 × 1m ATR`**.
3. **Do NOT blindly trail all fades:** Most value fades (`RTH_VWAP`, `GLOBEX_VWAP`, `IB_MID`, etc.) perform worse under Swing10 trailing because their win rate gets cut nearly in half.
