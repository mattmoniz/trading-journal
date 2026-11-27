# Order-Book Resilience — Refill Speed After Sweeps (J124, Explore)

- **Look ID:** #574 (`book_refill_20261126`, `EXPLORE`, `tests=14`)
- **Prereg:** `docs/BOOK_REFILL_PREREG_20261126.md`
- **Sample:** `87` clean explore sessions `2026-07-10..2026-11-16` (Discovery H1: `2026-07-10..2026-09-10 (42 sessions)`; Confirm H2: `2026-09-11..2026-11-16 (45 sessions)`). Sealed `2025-05-17..2026-06-14` and forward `>= 2026-11-17` never read.
- **Summary Verdict:** **0 / 14 primary cells cleared LEAD bar** (explore-era only -> LEAD for future forward test, never live).

## 14 Primary Registered Cells (1-Day Block Bootstrap + Holm-Bonferroni)
| Cell | Days | N_A / N_B | Mean Diff | 95% CI (1-day) | 5-day CI | H1 (Disc) | H2 (Conf) | Holm p | P1 RandTS % | P2 TOD % | Verdict |
|---|---:|---:|---:|---|---|---|---|---:|---:|---:|---|
| `Q0_asymmetry_bid_minus_ask_RTH` | 87 | 676207 / 680209 | 0.0084 | [-0.0034, 0.0208] | [-0.0054, 0.0223] | 0.0141 | 0.003 | 1.0 | - | - | **NOT_SHOWN** |
| `Q0_asymmetry_bid_minus_ask_Globex` | 87 | 298420 / 300061 | -0.0032 | [-0.0231, 0.0175] | [-0.0276, 0.0196] | -0.0122 | 0.0052 | 1.0 | - | - | **NOT_SHOWN** |
| `Q_a_cont_30s_slow_minus_fast_RTH` | 87 | 328029 / 371890 | -0.044 | [-0.0924, 0.0025] | [-0.0859, 0.0047] | -0.0508 | -0.0377 | 0.78 | 94.0 | 94.0 | **NOT_SHOWN** |
| `Q_a_cont_30s_slow_minus_fast_Globex` | 87 | 130890 / 154410 | -0.02 | [-0.0673, 0.03] | [-0.077, 0.0416] | -0.0198 | -0.0203 | 1.0 | 63.0 | 59.0 | **NOT_SHOWN** |
| `Q_a_cont_120s_slow_minus_fast_RTH` | 87 | 325915 / 369947 | -0.0809 | [-0.1743, 0.0119] | [-0.1785, 0.0097] | -0.1098 | -0.054 | 0.97 | 92.0 | 89.0 | **NOT_SHOWN** |
| `Q_a_cont_120s_slow_minus_fast_Globex` | 87 | 130039 / 153401 | -0.0269 | [-0.1105, 0.058] | [-0.1129, 0.0665] | -0.0524 | -0.0032 | 1.0 | 41.0 | 43.0 | **NOT_SHOWN** |
| `Q_a_cont_300s_slow_minus_fast_RTH` | 87 | 322619 / 366319 | -0.1381 | [-0.2836, 0.0091] | [-0.2943, 0.0133] | -0.1838 | -0.0955 | 0.78 | 94.0 | 86.0 | **NOT_SHOWN** |
| `Q_a_cont_300s_slow_minus_fast_Globex` | 87 | 128482 / 151720 | -0.0758 | [-0.2339, 0.0804] | [-0.2223, 0.084] | -0.2023 | 0.0423 | 1.0 | 80.0 | 71.0 | **NOT_SHOWN** |
| `Q_b_range_15m_excess_slow_minus_fast_RTH` | 86 | 310718 / 352610 | -0.5875 | [-1.2664, -0.0823] | [-1.2674, -0.0175] | 0.0263 | -1.1468 | 0.168 | 100.0 | 88.0 | **NOT_SHOWN** |
| `Q_b_range_15m_excess_slow_minus_fast_Globex` | 86 | 123840 / 146390 | 0.5159 | [0.0646, 1.0219] | [0.1046, 1.0209] | 0.1897 | 0.8131 | 0.403 | 100.0 | 96.0 | **NOT_SHOWN** |
| `Q_c_setups_2m_with_sweep_slow_minus_fast_RTH` | 79 | 672 / 832 | -0.3968 | [-13.3205, 12.3482] | [-14.1359, 13.1635] | 3.3651 | -3.2392 | 1.0 | - | - | **NOT_SHOWN** |
| `Q_c_setups_2m_with_sweep_slow_minus_fast_Globex` | 58 | 239 / 248 | 2.4332 | [-25.7778, 29.8059] | [-23.9603, 30.7725] | -1.4096 | 4.0266 | 1.0 | - | - | **NOT_SHOWN** |
| `Q_c_setups_2m_against_sweep_slow_minus_fast_RTH` | 81 | 767 / 837 | -9.7214 | [-23.5027, 3.4299] | [-25.9429, 3.25] | -19.939 | -1.1293 | 1.0 | - | - | **NOT_SHOWN** |
| `Q_c_setups_2m_against_sweep_slow_minus_fast_Globex` | 65 | 247 / 295 | 6.3818 | [-16.3861, 29.5464] | [-14.9999, 25.324] | 21.365 | -0.2774 | 1.0 | - | - | **NOT_SHOWN** |

## Q0: Bid vs Ask Refill Profile
- **RTH (`87` days):** Bid N=676207 (med `0.022 s`, >5s `5.92%`) vs Ask N=680209 (med `0.021 s`, >5s `5.98%`); pair Bid-Ask log-ms `0.0087` CI95 `[-0.0037, 0.0211]`.
- **Globex (`87` days):** Bid N=298420 (med `0.05 s`, >5s `12.31%`) vs Ask N=300061 (med `0.0475 s`, >5s `12.27%`); pair Bid-Ask log-ms `-0.0063` CI95 `[-0.0259, 0.014]`.

## Diagnostics: `r_during`-Controlled Continuation, Heavy Sweeps & Continuous Correlation
- **`RTH_30s`:** resid_on_r_during `-0.0169` [-0.0647, 0.0286] | heavy_only `0.0074` [-0.1285, 0.148] (N=70636/50949) | spearman `-0.0019` [-0.0038, -0.0002]
- **`Globex_30s`:** resid_on_r_during `0.0122` [-0.0404, 0.0614] | heavy_only `-0.0233` [-0.1379, 0.1014] (N=26306/20261) | spearman `-0.0027` [-0.0055, -0.0001]
- **`RTH_120s`:** resid_on_r_during `-0.0472` [-0.1355, 0.0418] | heavy_only `-0.2412` [-0.5022, 0.0185] (N=70020/50602) | spearman `-0.0018` [-0.0034, -0.0001]
- **`Globex_120s`:** resid_on_r_during `0.0155` [-0.0744, 0.1003] | heavy_only `-0.0288` [-0.2788, 0.2145] (N=26115/20130) | spearman `-0.0007` [-0.0031, 0.0017]
- **`RTH_300s`:** resid_on_r_during `-0.0978` [-0.2433, 0.0478] | heavy_only `-0.2882` [-0.6557, 0.0664] (N=69321/50113) | spearman `-0.0019` [-0.0034, -0.0002]
- **`Globex_300s`:** resid_on_r_during `-0.0313` [-0.2009, 0.1256] | heavy_only `-0.1355` [-0.4789, 0.1969] (N=25806/19914) | spearman `-0.0013` [-0.004, 0.0015]

## Diagnostics: Setups Within 2 min After Sweep (`fire_sim LIVE`, `ACTIVE+SHADOW`)
- **`with_sweep_RTH`:** matched=3047 | Slow N=680 (ACTIVE 116, mean `$-1.29`, WR 42.2%) vs Fast N=837 (ACTIVE 101, mean `$-0.79`, WR 39.8%)
- **`with_sweep_Globex`:** matched=986 | Slow N=258 (ACTIVE 72, mean `$0.62`, WR 41.5%) vs Fast N=270 (ACTIVE 47, mean `$-5.8`, WR 37.8%)
- **`against_sweep_RTH`:** matched=3067 | Slow N=774 (ACTIVE 116, mean `$-3.97`, WR 40.7%) vs Fast N=838 (ACTIVE 133, mean `$-0.04`, WR 40.9%)
- **`against_sweep_Globex`:** matched=970 | Slow N=250 (ACTIVE 49, mean `$-4.45`, WR 38.8%) vs Fast N=305 (ACTIVE 64, mean `$-3.33`, WR 42.0%)
