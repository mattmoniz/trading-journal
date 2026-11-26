# Setup Priority, Same-Touch Conflicts, One-Position Blocking & Situation Scorecard (J108)

**Date:** 2026-11-26  
**Window:** `2026-07-09..2026-11-25` (history only, `fire_sim` `dollars_LIVE`, 1 MNQ, `$2/pt`, `$2.00` round-trip commission)  
**Population:** `12,587` clean simulable real `ACTIVE + SHADOW` fires (`9,759` cluster primary, `2,828` cluster siblings; `163` blind-masked `SIM_FORWARD_TEST`/`ODTE_ORB_*` rows excluded; `2` non-simulable dropped; `cv-051` post-close flood excluded; `0` sealed dates `2025-05-17..2026-06-14`).  
**Look / Claim / Prereg:** Look `#558` (`setup_priority_20261126`, 10 tests) · Claim `setup_priority_conflicts_20261126` · [SETUP_PRIORITY_CONFLICTS_PREREG_20261126.md](../docs/SETUP_PRIORITY_CONFLICTS_PREREG_20261126.md) · [setup_priority_conflicts_2026-11-26.json](./setup_priority_conflicts_2026-11-26.json)

---

## Plain-English Summary (Biggest Money at Stake First)

1. **The biggest single dollar leak (`-$13,233` in RTH, `-$5,376` in GLX across all 9,759 baseline primary fires) is NOT cluster tie-breaking or 1-position queue priority — it is letting negative-EV setups and hostile regimes fire at all.** In particular:
   - `LEVEL|VALUE_FADE|LONG|RTH` lost **`-$10,951.00`** across `2,754` fires (`-$3.98/tr`, consistent across all 3 thirds),
   - High-0DTE-demand RTH days (`vix1d_vix_pct = HIGH_GT67`, prior close) lost **`-$9,865.30`** across `2,102` RTH fires (`-$4.69/tr`, `CI80 [-$7.25, -$2.23]`, all 3 thirds negative),
   - `LEVEL|GLOBEX_LEVEL|LONG|GLX` lost **`-$3,968.00`** (`347` fires), `AMT_TELL|LONG|RTH` lost **`-$3,340.50`** (`49` fires), and `POC_ROTATION_JOIN|LONG|GLX` lost **`-$2,606.00`** (`103` fires).
2. **Part A (Same-Touch Conflicts): The live selection rule already works; causal replacements do not.** Across `1,257` multi-member `cluster_touch_id` groups (`3,154` rows), the live `is_cluster_primary=true` pick earned **`+$2,570.44`** (`+$2.04/touch`; `RTH +$2,677.94`, `GLX -$107.50`), beating **`>90%`** of random member picks (200-seed placebo median `+$907.18`, `P90 +$2,497.17`). Replacing it with `CAUSAL_MEAN_60D` (`-$1,791.70`, `46.5th` pct), `CAUSAL_BT` Bradley-Terry (`-$4,813.98`, `4.5th` pct), or `HIGHEST_RR` (`-$1,798.28`, `46.0th` pct) all **lost money**.
3. **Part B (One-Position Blocking): Replacing open trades by `$/min held` looks good raw (`+$5,304`) ONLY until compared to a random replacement placebo (`+$10,976` median, `8.5th` pct) — it does NOT work.** Simply cutting trades early at market frees the 1-position slot for more trades; the `$/min` priority score actually performed worse than random preemption. Blocking low-`$/min` trades upfront also failed (`-$7,770.75`, `52.5th` pct). Meanwhile, the empirical `NO_ACTIVE_SLOT_PERSIST` blocks (`459` fires, `180` matched to an open `ACTIVE` blocker) favored keeping the open trade (`-$15.63/fire` vs open trade's remaining P&L), whereas on `28` `SIERRA_ENTRY_SKIP_OPPOSITE` blocks, the blocked opposite fire earned `+$2,169.74` while the open trade lost `-$2,714.00` remaining (a thin `N=28` lead to study separately).

---

## Part A: Same-Touch Conflicts (1,257 Clusters, 3,154 Rows)

### How Live Primary Selection Works (`acd.js`, `acdShared.js`, `shadowPersister.js`)
- **RTH (`nearLevels` within 15pt, `acd.js:4099-4283`):** Candidates on the valid side of price are ranked descending by `directionalEv()`, which uses real `ACTIVE/SHADOW` `SETUP_STATUS` EV (`liveStats._setupStats[candType].realEv`) when `realN >= 20`, falling back to `UNIFIED_BACKTEST` EV (`liveStats[base][dir].ev`) or `cand.ev` when `realN < 20`. The top eligible, unsuppressed, non-cooldown candidate becomes the primary row (`is_cluster_primary=true`); other co-located candidates without a refire cooldown or `_TRAIL` conflict are persisted as `CLUSTER_SIBLING_TOUCH_CREDIT` `SHADOW` rows anchored at their own `cand.level` (`is_cluster_primary=false`) sharing `cluster_touch_id` (or `CLUSTER_ALREADY_FIRED` if an anchor already existed).
- **Globex (`acd.js:696-722`, `1057-1064`):** Candidates are **not** EV-sorted. They iterate in a fixed array order (PD fades -> wider-window levels -> VWAP fade/magnet -> sweep reversals), and the first candidate whose DB `INSERT` succeeds claims `is_cluster_primary=true` via `claimClusterRole()` while subsequent co-located inserts get `is_cluster_primary=false` under the shared `cluster_touch_id`.

### Part A Verdicts

#### WORKS
- **Live Primary Selection (`ACTUAL_PRIMARY`):** Earned **`+$2,570.44`** across `1,257` multi-member clusters (`+$2.04/touch`; `RTH +$2,677.94` on `1,124` clusters, `GLX -$107.50` on `133` clusters), beating the 200-seed random-member placebo (`+$907.18` median, P10–P90 `[-$1,012.79, +$2,497.17]`) above the 90th percentile.

#### DOESN'T WORK
| Rule | Disagreed (Days) | Delta vs Actual | $/Disagreed | CI80 | Jackknife | H1 / H2 Delta | RTH / GLX Delta | Placebo Pct | Verdict |
|---|---:|---:|---:|---|---|---|---:|---:|---|
| `CAUSAL_MEAN_60D` | 604 (58d) | -$1,791.70 | -$2.97 | [-$4,222.72, +$594.68] | -$2,352.20 (FAIL) | -$1,434.03 / -$432.67 | -$308.70 / -$1,483.00 | 46.5th | DOESN'T WORK |
| `CAUSAL_BT` (Bradley-Terry) | 605 (59d) | -$4,813.98 | -$7.96 | [-$7,019.62, -$2,589.68] | -$5,251.48 (FAIL) | -$1,814.25 / -$3,081.24 | -$4,533.48 / -$280.50 | 4.5th | DOESN'T WORK |
| `HIGHEST_RR` (planned target/stop) | 469 (57d) | -$1,798.28 | -$3.83 | [-$4,062.17, +$492.75] | -$2,482.28 (FAIL) | -$2,275.77 / +$543.49 | -$1,012.78 / -$785.50 | 46.0th | DOESN'T WORK |

#### CAN'T TELL YET
- **Pairwise Setup Comparisons (`N >= 20` shared touches):** `14` pairs cleared `N >= 20` (all in `RTH`, `0` in `GLX`).
  - Only `1` pair had day-blocked `CI80` excluding zero: `OR15_LOW_FADE_SHORT` outperformed `OR10_LOW_FADE_SHORT` (`N=28` shared touches, `15` days, `+$6.57/touch`, `+$184.00` total, `CI80 [-$12.73, -$0.24]` for `OR10 - OR15`, `p_boot = 0.9115`, `CI95 [-$16.58, +$1.81]`).
  - The other `13` pairs (`OR10_HIGH_FADE_SHORT` vs `OR5_HIGH_FADE_SHORT` `N=33` `-$413.00`; `OR10_HIGH_FADE_LONG` vs `OR5_HIGH_FADE_LONG` `N=23` `+$219.50`; `A_UP_STRONG` vs `C_PAIRED_LONG` `N=51` `49` ties `-$25.00`, etc.) all had `CI80` straddling zero.

---

## Part B: One-Position Blocking & Occupancy Cost

### Empirical Blocking Census (`776` Clean Blocked Fires; `475` Matched to an Open Active Blocker)
| Reason Category | Clean Blocked N | Matched Open Blocker | Blocked Total $ (Mean) | Blocker Remaining Mean $ | Blocked − Blocker Rem Mean |
|---|---:|---:|---:|---:|---:|
| `NO_ACTIVE_SLOT_PERSIST` | 459 | 180 | +$772.50 (+$1.68) | +$14.96 | -$15.63 |
| `OPPOSITE_DIRECTION_OPEN` | 283 | 264 | -$1,157.50 (-$4.09) | -$47.58 | +$47.64 |
| `SIERRA_ENTRY_SKIP_OPPOSITE` | 28 | 25 | +$2,169.74 (+$77.49) | -$108.56 | +$217.11 |
| `SIERRA_ENTRY_SKIP_BUSY` (thin `N<20`) | 6 | 6 | -$88.50 (-$14.75) | +$5.83 | -$20.58 |
| **ALL_BLOCKED** | **776** | **475** | **+$1,696.24 (+$2.19)** | **-$25.44** | **+$30.99** |

### Occupancy Cost Extremes (`$/min held`, `N >= 20`)
- **Fastest / Highest `$/min` (RTH):** `FLOOR_S3_FADE_LONG` (`N=35`, `6.75m` avg hold, `+$31.21/tr`, **`+$4.762/min`**), `CAM_R1_FADE_SHORT` (`N=39`, `3.76m`, `+$16.90/tr`, **`+$4.611/min`**), `PD_OR_MID_FADE_SHORT` (`N=26`, `10.69m`, `+$41.33/tr`, **`+$4.022/min`**), `VALUE_AREA_RESPONSIVE_SHORT` (`N=21`, `16.03m`, `+$37.00/tr`, **`+$2.308/min`**), `AMT_TELL_SHORT` (`N=30`, `49.26m`, `+$90.47/tr`, **`+$1.900/min`**).
- **Lowest `$/min` (RTH):** `CAM_S1_FADE_SHORT` (`N=33`, `6.20m`, `-$29.70/tr`, `-$4.788/min`), `OR30_MID_FADE_SHORT` (`N=26`, `4.32m`, `-$13.04/tr`, `-$3.142/min`), `AMT_TELL_LONG` (`N=49`, `25.42m`, `-$68.17/tr`, `-$2.682/min`).
- **Highest / Lowest `$/min` (GLX):** `FLOOR_PIVOT_FADE_SHORT_OVERNIGHT` (`N=30`, `33.21m`, `+$54.28/tr`, **`+$1.634/min`**), `FLOOR_R1_FADE_SHORT_OVERNIGHT` (`N=20`, `48.09m`, `+$51.92/tr`, **`+$1.080/min`**) vs `MONTHLY_VWAP_FADE_SHORT_OVERNIGHT` (`N=28`, `69.87m`, `-$39.86/tr`, `-$0.570/min`) and `POC_ROTATION_JOIN_LONG` (`N=103`, `53.55m`, `-$25.30/tr`, `-$0.502/min`).

### Part B Verdicts (Causal 1-Position Simulator, `$1,000` DLL)
- **Simulator Parity:** Unrestricted `simulate_one_pos(..., max_positions=None)` reproduces `tournament.simulate_book(DEFAULT_CHAMPION_SPEC)` (`1,338` trades) with **`0` mismatches**. Under `1POS`, `FCFS_1POS` vs `actual_sim1_filled` (`2026-10-13..11-25`, `453` fills) has `616` mismatches and vs `ACTIVE` (`1,560` rows) has `3,092` mismatches because live Sim1 allows same-direction stacking (up to `10` positions since `2026-10-13`).

#### DOESN'T WORK
- **`PRIO_EVPM_REPLACE` (`ALL_ELIGIBLE`):** `+$14,300.60` net (`DD $3,350.90`, `3,045` trades, `544` replacements) = `+$5,304.35` vs `FCFS_1POS` (`+$8,996.25`, `DD $3,770.70`), `CI80 [-$300.66, +$10,351.04]`, `jk +$3,936.85`, **but ranks ONLY `8.5th` percentile vs 200-seed random replacement** (random replacement median `+$10,975.65`!). On `B0_GATED_POOL`: `-$1,083.40` vs `FCFS_1POS` (`12.0th` pct, placebo median `+$1,842.72`). Early bar-close exit unlocks slot turnover regardless of priority score; `$/min` priority adds negative value over random replacement.
- **`PRIO_EVPM_BLOCK_LOW` (`ALL_ELIGIBLE`):** `-$7,770.75` vs `FCFS_1POS` (`+$1,225.50` net, `DD $6,757.70`, `52.5th` pct vs matched random skip `-$8,110.95`). On `B0_GATED_POOL`: `-$2,667.00` vs `FCFS_1POS` (`21.0th` pct).

#### CAN'T TELL YET
- **`SIERRA_ENTRY_SKIP_OPPOSITE` (`N=28`, `25` matched):** Blocked opposite-direction trades earned `+$2,169.74` (`+$77.49/fire`) while the open position lost `-$2,714.00` remaining (`-$108.56/fire`), whereas upstream `OPPOSITE_DIRECTION_OPEN` (`N=283`) lost `-$4.09/fire` on blocked fires too. Small live `N=28` lead; warrants separate investigation only if paired with an underwater-exit rule.

---

## Part C: Setup Scorecard by Causal Situation (`9,759` Primary Fires, `N >= 20`)

### Biggest Money at Stake (Baseline `unit_dir` Scorecard)
| `unit_dir` | N | Net $ | $/trade | WR | p95 Loss | Max DD | Avg Hold | $/min | Top-5-Days Abs Share | 3rds Same Sign | CI80 Mean |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `LEVEL\|VALUE_FADE\|SHORT\|GLX` | 663 | +$3,026.00 | +$4.56 | 42.2% | $96.50 | $2,220.50 | 48.4m | +$0.095 | 0.198 | No | [-$0.95, +$10.26] |
| `AMT_TELL\|SHORT\|RTH` | 30 | +$2,714.00 | +$90.47 | 26.7% | $204.50 | $523.00 | 49.3m | +$1.900 | 0.776 | No | [+$11.79, +$197.73] |
| `POC_ROTATION_JOIN\|SHORT\|GLX` | 115 | +$2,088.50 | +$18.16 | 22.6% | $202.50 | $1,473.50 | 97.0m | +$0.201 | 0.544 | Yes | [-$5.90, +$44.87] |
| `LEVEL\|GLOBEX_LEVEL\|LONG\|RTH` | 233 | +$1,563.00 | +$6.71 | 50.6% | $97.95 | $366.50 | 7.9m | +$0.859 | 0.268 | Yes | [+$2.37, +$12.10] |
| `GLOBEX_FLUSH\|SHORT\|GLX` | 25 | +$1,499.50 | +$59.98 | 44.0% | $402.32* | $873.50 | 259.1m | +$0.232 | 0.355 | No | [-$25.60, +$146.68] |
| `STRUCTURE\|VALUE_FADE\|LONG\|RTH` | 37 | +$1,206.50 | +$32.61 | 64.9% | $259.70 | $489.50 | 45.3m | +$0.784 | 0.918 | Yes | [-$10.02, +$93.27] |
| `VALUE_AREA_RESPONSIVE\|SHORT\|RTH` | 21 | +$777.00 | +$37.00 | 66.7% | $69.05 | $59.00 | 16.0m | +$2.308 | 0.828 | No | [+$19.79, +$59.33] |
| `STOP_SWEEP\|LONG\|RTH` | 62 | +$661.50 | +$10.67 | 58.1% | $146.75 | $332.50 | 10.1m | +$1.107 | 0.454 | Yes | [+$2.24, +$17.45] |
| `LEVEL\|VALUE_FADE\|SHORT\|RTH` | 2,610 | -$2,177.50 | -$0.83 | 37.6% | $86.50 | $5,335.50 | 12.6m | -$0.068 | 0.152 | No | [-$2.86, +$1.25] |
| `POC_ROTATION_JOIN\|LONG\|GLX` | 103 | -$2,606.00 | -$25.30 | 20.4% | $202.50 | $2,993.50 | 53.6m | -$0.502 | 0.412 | Yes | [-$38.05, -$12.21] |
| `AMT_TELL\|LONG\|RTH` | 49 | -$3,340.50 | -$68.17 | 8.2% | $272.60 | $3,340.50 | 25.4m | -$2.682 | 0.781 | No | [-$85.37, -$46.74] |
| `LEVEL\|GLOBEX_LEVEL\|LONG\|GLX` | 347 | -$3,968.00 | -$11.44 | 48.1% | $101.00 | $4,820.50 | 36.5m | -$0.316 | 0.225 | Yes | [-$16.93, -$5.45] |
| `LEVEL\|VALUE_FADE\|LONG\|RTH` | 2,754 | -$10,951.00 | -$3.98 | 36.5% | $88.50 | $11,305.50 | 11.1m | -$0.368 | 0.203 | Yes | [-$6.45, -$1.85] |

*\*Prop-risk flag (`p95_loss > $400` vs user's `$2k` trailing / `$3k` target account): `C_PAIRED_SHORT` (`p95 $513.00`, worst `-$606.50`), `RTH_FLUSH_LONG` (`p95 $491.60`, worst `-$595.00`), `GLOBEX_FLUSH|LONG|GLX` (`p95 $564.80`), `GLOBEX_FLUSH|SHORT|GLX` (`p95 $402.32`).*

### Part C Verdicts (Causal Situations, RTH & GLX Separate)

#### WORKS (Consistent Positive Units & Clean Causal Situational Cells on Explore)
- `LEVEL|GLOBEX_LEVEL|LONG|RTH` (`N=233`, `+$1,563.00`, `CI80 [+$2.37, +$12.10]`, `thirds_same_sign=True`, `top5_abs=0.268`), peaking in `RTH_MIDDAY` (`N=64`, `+$13.65/tr`) and after `BALANCE` prior days (`N=150`, `+$9.63/tr`).
- `STOP_SWEEP|LONG|RTH` (`N=62`, `+$661.50`, `+$10.67/tr`, `CI80 [+$2.24, +$17.45]`, `thirds_same_sign=True`, `top5_abs=0.454`).
- `LEVEL|VALUE_FADE|SHORT|GLX` when `range_so_far_z = HIGH_GT_P05` (`N=202`, `+$2,376.25`, `+$11.76/tr`, `CI80 [+$2.00, +$22.20]`, `thirds_same_sign=True`, `top5_abs=0.345`).
- `LEVEL|VALUE_FADE|LONG|GLX` when `prior_day_type = TREND` (`N=91`, `+$2,081.00`, `+$22.87/tr`, `CI80 [+$7.47, +$32.11]`, `thirds_same_sign=True`, `top5_abs=0.680`).

#### DOESN'T WORK (Unconditional Bleeders & Hostile RTH Regime)
- **Unconditional `LEVEL|VALUE_FADE|LONG|RTH`** (`-$10,951.00`), **`LEVEL|GLOBEX_LEVEL|LONG|GLX`** (`-$3,968.00`), **`POC_ROTATION_JOIN|LONG|GLX`** (`-$2,606.00`), **`AMT_TELL|LONG|RTH`** (`-$3,340.50`).
- **RTH High-0DTE-Demand Days (`vix1d_vix_pct = HIGH_GT67`):** `-$9,865.30` across `2,102` fires (`-$4.69/tr`, `CI80 [-$7.25, -$2.23]`, `thirds_same_sign=True`), `-$0.547/min`, vs `-$301.80` (`-$0.10/tr`) in `MID_33_67` and `-$3,065.75` (`-$1.19/tr`) in `LOW_LT33`.
- **RTH Afternoon (`RTH_PM`, 14:00–16:00 ET):** `-$4,502.00` (`N=1,693`, `-$2.66/tr`, `CI80 [-$4.65, -$0.73]`, `thirds_same_sign=True`).
- **GLX Normal-Range Sessions (`range_so_far_z = NORMAL`):** `-$6,411.85` (`N=975`, `-$6.58/tr`, `CI80 [-$12.46, -$0.59]`).

#### CAN'T TELL YET (High-Magnitude Situational Leads Needing Separate Prereg / Forward Read)
- **RTH `vix1d_vix_pct = HIGH_GT67` Contrast:** While level fades bled on `HIGH_GT67`, `STACK_VOL_BREAK_LIVE_LONG` (`N=27`, `+$1,277.00`, `+$47.30/tr`, `CI80 [+$17.02, +$75.30]`, `top5_abs=0.763`) and `AMT_TELL_SHORT` (`N=21`, `+$2,088.00`, `+$99.43/tr`, `CI80 [-$0.54, +$250.26]`, `top5_abs=0.946`) profited; directional/day-clustered (`thirds_same_sign=False`).
- **GLX `range_so_far_z = HIGH_GT_P05` (`+$3,288.25`, `N=666`, `thirds_same_sign=True`, `CI80 [-$2.53, +$12.98]`)** and **GLX `prior_day_type = TURBULENT` (`+$2,786.65`, `N=321`, `CI80 [-$6.01, +$26.07]`)**: positive directional leads, `CI80` straddles zero.
- **High-EV Day-Clustered Units (`top5_abs >= 0.75`):** `AMT_TELL|SHORT|RTH`, `VALUE_AREA_RESPONSIVE|SHORT|RTH`, `STRUCTURE|VALUE_FADE|LONG|RTH`, `FLOOR_PIVOT_FADE_SHORT_OVERNIGHT`, `FLOOR_R1_FADE_SHORT_OVERNIGHT`.

---

## Verbatim Test Output

```text
test_causal_ranking_lookahead_poison (scripts.fire_sim.test_setup_priority_conflicts.TestSetupPriorityConflicts.test_causal_ranking_lookahead_poison) ... ok
test_causal_situations_no_lookahead (scripts.fire_sim.test_setup_priority_conflicts.TestSetupPriorityConflicts.test_causal_situations_no_lookahead) ... ok
test_one_pos_simulator_parity_and_non_overlap (scripts.fire_sim.test_setup_priority_conflicts.TestSetupPriorityConflicts.test_one_pos_simulator_parity_and_non_overlap) ... ok
test_part_b_evpm_lookahead_poison_and_preemption (scripts.fire_sim.test_setup_priority_conflicts.TestSetupPriorityConflicts.test_part_b_evpm_lookahead_poison_and_preemption) ... ok
test_placebo_reproducibility (scripts.fire_sim.test_setup_priority_conflicts.TestSetupPriorityConflicts.test_placebo_reproducibility) ... ok

----------------------------------------------------------------------
Ran 5 tests in 0.310s

OK
```
