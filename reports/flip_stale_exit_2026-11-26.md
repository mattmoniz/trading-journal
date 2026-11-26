# J110: Flip-on-Opposite-Fire & Causal Stale-Trade Exit Study

**Window:** `2026-07-09..2026-11-25` (`100` sessions, `9759` clean simulable primary non-blind fires, `fire_sim` `LIVE` fills, `1 MNQ`, `$2/pt`, `$2.00` RT)  
**B0 Parity Check:** `0` mismatches vs `tournament.simulate_book(DEFAULT_CHAMPION_SPEC)` (`1221` trades, `$-5153.70` net)  
**Prereg / Look:** [docs/FLIP_AND_STALE_EXIT_PREREG_20261126.md](../docs/FLIP_AND_STALE_EXIT_PREREG_20261126.md) · Look `#561` (`flip_stale_exit_20261126`, `9` primary tests) · Register row `192`

## Plain-English Summary

- **Test 1 `F1` (FLIP_IF_UNDERWATER):** **DOESN'T WORK** — `402` exits / `370` flips (`299` added beyond B0), delta **`$-3396.90`** vs B0 (`CI80 [-11083.5, 4158.33]`, `jk -4741.4`, `RTH $+58.50` / `GLX $-3455.40`, `H1 $+926.00` / `H2 $-2780.40`), `1.0th` pct vs 200-seed placebo (`median $+4013.45`). Per-flip split: exit `$-4.51` (`$-1813.00`), new entry vs B0 `$-2.32` (`$-930.90`).
- **Test 1 `F2` (FLIP_ALWAYS):** **DOESN'T WORK** — `846` exits / `755` flips (`630` added beyond B0), delta **`$-1494.20`** vs B0 (`CI80 [-9831.51, 6478.8]`, `jk -3512.2`, `RTH $-1001.70` / `GLX $-492.50`, `H1 $+1273.50` / `H2 $-1232.20`), `4.5th` pct vs 200-seed placebo (`median $+3253.87`). Per-flip split: exit `$-0.48` (`$-402.80`), new entry vs B0 `$-2.78` (`$-2351.40`).
- **Test 1 `F3` (CLOSE_ONLY_IF_UNDERWATER):** **DOESN'T WORK** — `309` exits / `0` flips (`0` added beyond B0), delta **`$-1506.90`** vs B0 (`CI80 [-8098.4, 5545.68]`, `jk -2808.9`, `RTH $+1020.50` / `GLX $-2527.40`, `H1 $+1125.00` / `H2 $-1309.40`), `5.0th` pct vs 200-seed placebo (`median $+3081.05`). Per-flip split: exit `$-5.48` (`$-1692.90`), new entry vs B0 `$+0.00` (`$+0.00`).
- **Test 2 `T1_q50`:** **DOESN'T WORK** — `536` stale exits, delta **`$+1811.65`** vs B0 (`CI80 [-5226.97, 8722.89]`, `jk 119.15`, `p_holm6=1.0`, `RTH $+2241.00` / `GLX $-429.35`, `H1 $+4102.65` / `H2 $-1077.00`), `47.5th` pct vs 200-seed placebo (`median $+1936.20`), avg hold saved `88.69m`, later winners cut `246` (`-$29865.85`).
- **Test 2 `T1_q75`:** **CAN'T TELL YET** — `327` stale exits, delta **`$+2107.45`** vs B0 (`CI80 [-4689.66, 9196.92]`, `jk 552.95`, `p_holm6=1.0`, `RTH $+1309.50` / `GLX $+797.95`, `H1 $+4619.65` / `H2 $-1313.20`), `93.5th` pct vs 200-seed placebo (`median $+661.87`), avg hold saved `111.21m`, later winners cut `149` (`-$20940.55`).
- **Test 2 `T1_q90`:** **DOESN'T WORK** — `173` stale exits, delta **`$+185.50`** vs B0 (`CI80 [-6256.53, 6149.81]`, `jk -1764.0`, `p_holm6=1.0`, `RTH $+860.00` / `GLX $-674.50`, `H1 $+1569.90` / `H2 $-79.90`), `36.0th` pct vs 200-seed placebo (`median $+532.80`), avg hold saved `115.1m`, later winners cut `79` (`-$11907.50`).
- **Test 2 `T2_q50`:** **DOESN'T WORK** — `256` stale exits, delta **`$+2136.95`** vs B0 (`CI80 [-1430.7, 5579.76]`, `jk 1303.45`, `p_holm6=1.0`, `RTH $-65.00` / `GLX $+2201.95`, `H1 $+2183.25` / `H2 $+582.20`), `45.0th` pct vs 200-seed placebo (`median $+2340.25`), avg hold saved `79.76m`, later winners cut `85` (`-$11452.05`).
- **Test 2 `T2_q75`:** **DOESN'T WORK** — `152` stale exits, delta **`$-238.70`** vs B0 (`CI80 [-4946.37, 4277.03]`, `jk -1005.2`, `p_holm6=1.0`, `RTH $+980.50` / `GLX $-1219.20`, `H1 $+2646.30` / `H2 $-2198.50`), `35.0th` pct vs 200-seed placebo (`median $+305.65`), avg hold saved `94.58m`, later winners cut `42` (`-$10198.70`).
- **Test 2 `T2_q90`:** **DOESN'T WORK** — `88` stale exits, delta **`$-1806.00`** vs B0 (`CI80 [-5824.5, 1911.7]`, `jk -2450.5`, `p_holm6=1.0`, `RTH $+33.00` / `GLX $-1839.00`, `H1 $+282.50` / `H2 $-1405.00`), `59.0th` pct vs 200-seed placebo (`median $-2257.80`), avg hold saved `81.03m`, later winners cut `26` (`-$5746.00`).

**`AMT_TELL` Isolated (Frozen Rules):** `65` B0 trades (`$-321.50`; RTH `65` `$-321.50`, GLX `0` `$+0.00`), `0` modified. Never mixed into pooled verdict.

## Test 1 — The Flip (B0 Primary + Diagnostics)

| Rule | Flips (Exits) | Added Entries | Delta vs B0 | DD Diff | Exit Part | New Entry (vs B0) | CI80 | JK Delta | H1 / H2 | RTH / GLX | Placebo Pct (Med) | p_holm (9) | Verdict |
|---|---:|---:|---:|---:|---:|---:|---|---:|---|---|---:|---:|---|
| `F1` (FLIP_IF_UNDERWATER) | 370 (402) | 299 | $-3396.90 | $-576.70 | $-1813.00 ($-4.51) | $-930.90 | [-11083.5, 4158.33] | -4741.4 | $+926.00 / $-2780.40 | $+58.50 / $-3455.40 | 1.0% ($+4013.45) | 1.0 | **DOESN'T WORK** |
| `F2` (FLIP_ALWAYS) | 755 (846) | 630 | $-1494.20 | $-181.75 | $-402.80 ($-0.48) | $-2351.40 | [-9831.51, 6478.8] | -3512.2 | $+1273.50 / $-1232.20 | $-1001.70 / $-492.50 | 4.5% ($+3253.87) | 1.0 | **DOESN'T WORK** |
| `F3` (CLOSE_ONLY_IF_UNDERWATER) | 0 (309) | 0 | $-1506.90 | $-1334.20 | $-1692.90 ($-5.48) | $+0.00 | [-8098.4, 5545.68] | -2808.9 | $+1125.00 / $-1309.40 | $+1020.50 / $-2527.40 | 5.0% ($+3081.05) | 1.0 | **DOESN'T WORK** |

### Test 1 Secondary Context (`B0_NO_OPP` & `ALL_ELIGIBLE`)

| Rule | vs `B0_NO_OPP` Delta (Exits) | `B0_NO_OPP` RTH / GLX | vs `ALL_ELIGIBLE` Delta (Exits) | `ALL_ELIGIBLE` RTH / GLX |
|---|---:|---|---:|---|
| `F1` | $-4447.90 (368) | $-1424.50 / $-3023.40 | $-5439.10 (1709) | $-3026.60 / $-2412.50 |
| `F2` | $-2610.95 (835) | $-1685.70 / $-925.25 | $-5232.55 (3418) | $-6206.05 / $+973.50 |
| `F3` | $-2574.90 (272) | $-169.00 / $-2405.90 | $-5439.10 (1709) | $-3026.60 / $-2412.50 |

## Test 2 — Causal Stale-Trade Exit (`T1` Unconditional vs `T2` MTM <= 0)

| Cell | Exits | Delta vs B0 | DD Diff | CI80 | JK Delta | H1 / H2 | RTH / GLX | Placebo Pct (Med) | Avg Min Saved | Winners Cut ($) | p_holm (6) | Verdict |
|---|---:|---:|---:|---|---:|---|---|---:|---:|---|---:|---|
| `T1_q50` | 536 | $+1811.65 | $-5229.75 | [-5226.97, 8722.89] | 119.15 | $+4102.65 / $-1077.00 | $+2241.00 / $-429.35 | 47.5% ($+1936.20) | 88.69m | 246 (-$29865.85) | 1.0 | **DOESN'T WORK** |
| `T1_q75` | 327 | $+2107.45 | $-5611.05 | [-4689.66, 9196.92] | 552.95 | $+4619.65 / $-1313.20 | $+1309.50 / $+797.95 | 93.5% ($+661.87) | 111.21m | 149 (-$20940.55) | 1.0 | **CAN'T TELL YET** |
| `T1_q90` | 173 | $+185.50 | $-1499.35 | [-6256.53, 6149.81] | -1764.0 | $+1569.90 / $-79.90 | $+860.00 / $-674.50 | 36.0% ($+532.80) | 115.1m | 79 (-$11907.50) | 1.0 | **DOESN'T WORK** |
| `T2_q50` | 256 | $+2136.95 | $-3644.25 | [-1430.7, 5579.76] | 1303.45 | $+2183.25 / $+582.20 | $-65.00 / $+2201.95 | 45.0% ($+2340.25) | 79.76m | 85 (-$11452.05) | 1.0 | **DOESN'T WORK** |
| `T2_q75` | 152 | $-238.70 | $-1172.25 | [-4946.37, 4277.03] | -1005.2 | $+2646.30 / $-2198.50 | $+980.50 / $-1219.20 | 35.0% ($+305.65) | 94.58m | 42 (-$10198.70) | 1.0 | **DOESN'T WORK** |
| `T2_q90` | 88 | $-1806.00 | $-182.30 | [-5824.5, 1911.7] | -2450.5 | $+282.50 / $-1405.00 | $+33.00 / $-1839.00 | 59.0% ($-2257.80) | 81.03m | 26 (-$5746.00) | 1.0 | **DOESN'T WORK** |

**Test 2 Walk-Forward (H1 Pick -> Frozen H2):** Overall H1 best `T1_q75` (`H1 $+4619.65` -> `H2 $-1313.20`, `CI80 [-7369.65, 4813.31]`); `T1` H1 best `T1_q75` (`H2 $-1313.20`); `T2` H1 best `T2_q75` (`H2 $-2198.50`).

**Combined Gate:** `Both Test 1 and Test 2 must individually pass (WORKS) to run combined Flip + Stale Exit.` (Test 1 WORKS: `[]`, Test 2 WORKS: `[]`).

## Closed-Trade Family Breakdown (Top Families)

### Test 1 (`F1`/`F2`/`F3`)
- `F1`: GLX `OVERNIGHT_ORDERFLOW` N=11 ($-2788.5, thin N<20); GLX `POC_ROTATION_JOIN` N=19 ($-1412.0, thin N<20); RTH `FAILED_SWEEP_REVERSAL` N=23 ($1129.5, N>=20); RTH `OPEN_DRIVE` N=8 ($-878.0, thin N<20); RTH `LEVEL|VALUE_FADE` N=75 ($623.5, N>=20); RTH `STACK_VOL_BREAK` N=18 ($614.0, thin N<20); RTH `STRUCTURE|CONTINUATION_LEGACY` N=25 ($489.0, N>=20); RTH `STRUCTURE|VALUE_FADE` N=18 ($458.5, thin N<20)
- `F2`: GLX `POC_ROTATION_JOIN` N=29 ($-2022.0, N>=20); RTH `FAILED_SWEEP_REVERSAL` N=32 ($1583.5, N>=20); RTH `OPEN_DRIVE` N=13 ($-974.5, thin N<20); RTH `LEVEL|GLOBEX_LEVEL` N=76 ($-965.5, N>=20); RTH `LEVEL|VALUE_FADE` N=263 ($846.0, N>=20); GLX `MAJOR_PIVOT_DEFENDED_BREAK` N=10 ($727.0, thin N<20); RTH `STRUCTURE|CONTINUATION_LEGACY` N=32 ($653.5, N>=20); RTH `STRUCTURE|VALUE_FADE` N=29 ($-644.0, N>=20)
- `F3`: GLX `OVERNIGHT_ORDERFLOW` N=11 ($-2788.5, thin N<20); GLX `POC_ROTATION_JOIN` N=17 ($-1368.5, thin N<20); RTH `FAILED_SWEEP_REVERSAL` N=16 ($1192.0, thin N<20); RTH `OPEN_DRIVE` N=8 ($-878.0, thin N<20); RTH `LEVEL|VALUE_FADE` N=30 ($673.5, N>=20); RTH `STACK_VOL_BREAK` N=15 ($540.5, thin N<20); RTH `STRUCTURE|VALUE_FADE` N=16 ($406.5, thin N<20); RTH `MAJOR_PIVOT_DEFENDED_BREAK` N=6 ($376.0, thin N<20)
### Test 2 (`T1`/`T2`)
- `T1_q50`: RTH `IB_LOW_PNR` N=3 ($1198.5, thin N<20); RTH `OPEN_DRIVE` N=8 ($-1189.0, thin N<20); RTH `FAILED_SWEEP_REVERSAL` N=22 ($1078.5, N>=20); GLX `OVERNIGHT_ORDERFLOW` N=14 ($-1059.0, thin N<20); RTH `STRUCTURE|CONTINUATION_LEGACY` N=29 ($790.5, N>=20); RTH `LEVEL|VALUE_FADE` N=55 ($612.0, N>=20); RTH `STACK_VOL_BREAK` N=23 ($608.5, N>=20); RTH `RTH_FLUSH` N=20 ($-600.5, N>=20)
- `T1_q75`: GLX `OVERNIGHT_ORDERFLOW` N=13 ($-1733.5, thin N<20); GLX `MAJOR_PIVOT_DEFENDED_BREAK` N=5 ($1068.5, thin N<20); GLX `LEVEL|GLOBEX_LEVEL` N=10 ($984.4, thin N<20); RTH `STRUCTURE|VALUE_FADE` N=21 ($-911.0, N>=20); GLX `LEVEL|VALUE_FADE` N=46 ($847.25, N>=20); RTH `MAJOR_PIVOT_DEFENDED_BREAK` N=8 ($724.5, thin N<20); RTH `OPEN_DRIVE` N=2 ($-724.5, thin N<20); GLX `POC_ROTATION_JOIN` N=21 ($-553.0, N>=20)
- `T1_q90`: GLX `OVERNIGHT_ORDERFLOW` N=12 ($-1035.0, thin N<20); RTH `OPENING_DRIVE_15MIN` N=3 ($490.0, thin N<20); RTH `FAILED_SWEEP_REVERSAL` N=8 ($449.5, thin N<20); RTH `RTH_FLUSH` N=6 ($374.5, thin N<20); GLX `LEVEL|GLOBEX_LEVEL` N=6 ($344.4, thin N<20); RTH `IB_LOW_PNR` N=2 ($337.0, thin N<20); GLX `LEVEL|VALUE_FADE` N=25 ($323.5, N>=20); RTH `LEVEL|VALUE_FADE` N=7 ($-320.5, thin N<20)
- `T2_q50`: GLX `OVERNIGHT_ORDERFLOW` N=8 ($2000.5, thin N<20); RTH `RTH_FLUSH` N=10 ($-846.0, thin N<20); RTH `OPEN_DRIVE` N=4 ($-737.5, thin N<20); RTH `FAILED_SWEEP_REVERSAL` N=10 ($691.5, thin N<20); RTH `STRUCTURE|CONTINUATION_LEGACY` N=18 ($480.0, thin N<20); RTH `LEVEL|VALUE_FADE` N=27 ($444.0, N>=20); RTH `LEVEL|GLOBEX_LEVEL` N=31 ($-439.0, N>=20); GLX `GLOBEX_FLUSH` N=10 ($420.7, thin N<20)
- `T2_q75`: GLX `POC_ROTATION_JOIN` N=7 ($-1501.0, thin N<20); GLX `OVERNIGHT_ORDERFLOW` N=5 ($-1205.0, thin N<20); RTH `OPEN_DRIVE` N=2 ($-724.5, thin N<20); RTH `RTH_FLUSH` N=8 ($-713.5, thin N<20); GLX `GLOBEX_FLUSH` N=8 ($666.8, thin N<20); GLX `LEVEL|GLOBEX_LEVEL` N=6 ($601.0, thin N<20); RTH `MAJOR_PIVOT_DEFENDED_BREAK` N=2 ($481.0, thin N<20); RTH `LEVEL|VALUE_FADE` N=11 ($443.0, thin N<20)
- `T2_q90`: GLX `OVERNIGHT_ORDERFLOW` N=5 ($-1548.0, thin N<20); GLX `POC_ROTATION_JOIN` N=3 ($-456.0, thin N<20); GLX `LEVEL|GLOBEX_LEVEL` N=4 ($246.0, thin N<20); RTH `STOP_SWEEP` N=9 ($-235.0, thin N<20); RTH `OPENING_DRIVE_15MIN` N=1 ($221.0, thin N<20); RTH `RTH_FLUSH` N=4 ($189.5, thin N<20); RTH `LEVEL|VALUE_FADE` N=4 ($-184.5, thin N<20); RTH `STRUCTURE|CONTINUATION_LEGACY` N=3 ($170.5, thin N<20)
