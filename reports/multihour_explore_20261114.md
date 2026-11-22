# Multi-Hour Structural Auction Exploration (`2023-03-07 .. 2025-05-16`)

- **Strict Explore Bound:** `<= 2025-05-16` (zero contact with sealed windows; zero DB writes)
- **Zero Static Thresholds (`hr-003`):** Trailing 20-session rolling quantiles + `ADR20` scaling only
- **Strict Causality:** Decision at bar `k` close, entry at `Open[k+1]`, stop-first tie-break, `60m` trail effective strictly `t+1`, causal forward-only random placebo (`rk > k`), `2.00 pt` R/T MNQ cost

| Track | Arm | N | Days | MedHold(m) | EV | 95% CI | p_raw | p_holm10 | Drop5 EV | Ev Thirds | Date Thirds | OppDelta | FwdRandDelta | FwdSymDelta | Clean3 | CleanHolm10 |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---|---|---:|---:|---:|:---:|:---:|
| RTH | `RTH_GAP_ACCEPT_HOLD` | 125 | 125 | 281 | +12.94 | [-2.72, +30.33] | 0.0626 | 0.6260 | +3.42 | 18.55/26.25/-5.11 | 16.74/28.45/-6.86 | +22.82 | +8.72 | +21.73 | FAIL | FAIL |
| RTH | `RTH_MORN_PB_60M_TRAIL` | 198 | 198 | 101 | +5.28 | [-6.71, +18.54] | 0.2026 | 1.0000 | -3.71 | -3.2/6.73/12.31 | -3.2/6.73/12.31 | +13.99 | +4.86 | +5.61 | FAIL | FAIL |
| GBX | `GBX_1800_VALUE_DRIFT_928` | 115 | 115 | 329 | +2.30 | [-14.31, +20.64] | 0.4005 | 1.0000 | -10.90 | -6.26/-8.19/20.87 | -4.61/-11.33/23.03 | +7.64 | -0.20 | +4.72 | FAIL | FAIL |
| RTH | `RTH_VALUE_SHIFT_TREND` | 120 | 120 | 201 | -0.57 | [-18.00, +15.96] | 0.5332 | 1.0000 | -10.81 | 2.34/-10.09/6.03 | 2.34/-10.09/6.03 | +1.30 | +5.34 | +6.38 | FAIL | FAIL |
| GBX | `GBX_ASIA_LONDON_BREAK_928` | 257 | 257 | 209 | -0.75 | [-8.76, +7.65] | 0.5871 | 1.0000 | -5.67 | -0.46/-4.4/2.54 | 0.44/-4.42/1.77 | -2.44 | -0.05 | -0.35 | FAIL | FAIL |
| RTH | `RTH_LUNCH_COIL_BREAK` | 145 | 145 | 131 | -1.77 | [-15.70, +13.44] | 0.6038 | 1.0000 | -11.91 | -0.88/-6.1/1.6 | -2.29/-6.7/3.69 | +1.53 | +4.19 | +0.65 | FAIL | FAIL |
| RTH | `CROSS_GBX_COIL_TO_RTH_EOD` | 169 | 169 | 266 | -2.92 | [-17.50, +11.53] | 0.6521 | 1.0000 | -11.45 | -3.32/-18.8/13.08 | -3.03/-18.72/13.0 | -2.19 | +2.12 | +3.34 | FAIL | FAIL |
| GBX | `GBX_LONDON_FAILED_EXP_NY` | 160 | 160 | 102 | -3.41 | [-11.82, +5.36] | 0.7987 | 1.0000 | -9.01 | -7.06/-5.62/2.34 | -7.24/-5.21/2.29 | -3.78 | +0.34 | -3.28 | FAIL | FAIL |
| RTH | `RTH_IB_BREAK_ACCEPT_EOD` | 255 | 255 | 210 | -4.01 | [-14.58, +7.58] | 0.7481 | 1.0000 | -10.19 | -6.44/6.29/-11.88 | -6.44/6.29/-11.88 | -1.78 | +2.89 | -0.55 | FAIL | FAIL |
| RTH | `RTH_IB_FAILED_BREAK_CROSS` | 174 | 174 | 142 | -6.34 | [-19.71, +7.99] | 0.8137 | 1.0000 | -16.20 | -10.37/-3.87/-4.79 | -10.37/-3.87/-4.79 | -15.18 | +1.00 | -7.86 | FAIL | FAIL |
