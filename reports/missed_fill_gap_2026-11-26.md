# J122: Missed-Fill Gap & Implementation Shortfall on Sim1 (2026-10-12..2026-11-26)

- **Generated:** 2026-11-27T01:59:16+00:00
- **Look ID:** #572 (`missed_fill_gap_20261126`, `EXPLORE`, `5` tests)
- **Scope:** Explore, read-only. Sealed (`2025-05-17..2026-06-14`) & `>= 2026-11-27` excluded. Blind `SIM_FORWARD_TEST` / `ODTE_ORB` rows masked (counts/fill rates ONLY in Q1; excluded from Q2-Q4 $).

## Q1: Entry Funnel (All Sim1 ACTIVE Intents)
- Total ACTIVE intents: **914** (`831` non-blind, `83` blind)
- Filled: **607** (66.4%) | Placed Unfilled: **32** | Not Placed: **275**

### NOT_PLACED Causes
| Cause | N | Market | Limit | RTH | Globex | Blind |
|---|---:|---:|---:|---:|---:|---:|
| `DLL_MISSING_PNL_OPEN_OR_UNRESOLVED` | 99 | 49 | 50 | 66 | 33 | 0 |
| `UNLOGGED_PRE_FIX_OUTAGE_OR_DISARMED` | 71 | 31 | 40 | 68 | 3 | 0 |
| `GATE_OPPOSITE_DIRECTION` | 28 | 8 | 20 | 7 | 21 | 1 |
| `DLL_DAILY_LOSS_LIMIT` | 25 | 25 | 0 | 25 | 0 | 1 |
| `KILL_SWITCH_DISARMED` | 18 | 7 | 11 | 15 | 3 | 0 |
| `TOO_OLD_3MIN_WINDOW` | 16 | 10 | 6 | 16 | 0 | 2 |
| `DLL_MISSING_PNL_EXIT_RETIRED` | 8 | 8 | 0 | 0 | 8 | 8 |
| `GATE_ANOTHER_POSITION_OPEN` | 6 | 4 | 2 | 6 | 0 | 0 |
| `TOO_OLD_UNLOGGED_LAG_GT3M` | 4 | 3 | 1 | 1 | 3 | 0 |

## Q2: Adverse Selection (Non-Blind Only, `dollars_R`)
- **All Missed (`N=288`):** mean `10.7` (CI80 `[-3.25, 23.78]`, CI95 `[-11.27, 31.12]`, WR `0.4236`)
- **Filled (`N=523`):** mean `-1.38` (CI80 `[-8.07, 6.4]`, WR `0.3805`)
- **Pooled Diff (Missed - Filled):** `12.08` (CI80 `[-4.29, 26.25]`, p=`0.362`)
- **Setup-Matched Diff (`setup_type`):** `70.32` (N_missed=`240`, CI80 `[-23.52, 106.45]`, p=`0.565`)
- **Placed Unfilled (`N=27`):** mean `31.19` vs matched filled diff `50.94` (CI80 `[-10.66, 125.54]`)
- **Not Placed (`N=261`):** mean `8.58` vs matched filled diff `72.38` (CI80 `[-34.74, 109.09]`)

## Q3: Implementation Shortfall Decomposition (Non-Blind Only, `dollars_R`)
- **Sim1 as filled (closed paired broker):** `$+7148.50` (`N=534`)
- **Sim1 if filled like sim (`fire_sim` R):** `$+2360.40` (`N=811`)
- **Net Gap (Broker - Sim):** **`$+4788.10`**
  - **(a) Never placed:** `$-2239.54`
  - **(b) Placed but unfilled:** `$-842.00`
  - **(c) Execution & management on filled trades (`N=519`):** `$+5378.64` (`c1` entry diff: `$-3056.89`, `c2` exit/mgmt diff: `$+8435.53`)
  - **(d) Reconciliation residual (`broker_only=15`, `unpaired=4`):** `$+2491.00`
  - **Closure check:** error = `$0.00`

## Q4: Fixable Levers (Non-Blind LEADs Only)
- **L1 `DLL_MISSING_PNL`:** `N=98`, sim R sum=`$2286.41`, mean=`$23.33` (CI80 `[-27.73, 87.17]`) | vs real DLL breach `N=23` sum=`$-593.5`
- **L2 `TOO_OLD` 3m lookback:** `N=18`, sim R sum=`$-768.0`, mean=`$-42.67`
- **L3 `PLACED_UNFILLED` limits:** `N=27`, sim R sum=`$842.0`, mean=`$31.19` | `%M` escalations `N=24` sim=`$-182.0` / broker=`$-25.0`
- **L4 Other gates:** OppDir `N=27` sum=`$2187.74`; KillSwitch `N=18` sum=`$-202.11`; FeedStale `N=0` sum=`$0.0`
- **L5 Drift Guard (`LOG_ONLY`):** `would_skip` `N=7` sim=`$27.5` / broker=`$521.0`
