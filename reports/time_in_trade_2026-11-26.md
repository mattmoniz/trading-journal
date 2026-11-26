# J113: Time-in-Trade Deep Dive — Causal Landmark Analysis

**Window:** `2026-07-09..2026-11-25` (`100` sessions, `9759` clean non-blind fires, `B0` `1221` trades / `$-5153.70`; non-`AMT_TELL` filled `1114`, `AMT_TELL` isolated `64`)  
**B0 Parity:** `0` mismatches vs `tournament.simulate_book(DEFAULT_CHAMPION_SPEC)`; prop eval parity diff `$0.0`  
**Prereg / Look:** [docs/TIME_IN_TRADE_PREREG_20261126.md](../docs/TIME_IN_TRADE_PREREG_20261126.md) · Look `#563` (`time_in_trade_20261126`, `14` primary tests) · Register row `193`

## Q1 — Descriptive Value of Holding at Each Landmark (`hold - close_now`)

| Landmark | Scope | Open N | % B0 Filled | Mean Value of Holding | Total ($) | Day-Blocked CI80 (Mean) | JK Drop Best / Worst | % Hold > Close |
|---:|---|---:|---:|---:|---:|---|---:|---:|
| 5m | POOLED | 729 | 65.4% | $-2.85/tr | $-2080.70 | [-14.3, 8.35] | $-5214.00 / $-750.70 | 45.1% |
| 5m | RTH | 448 | 57.4% | $-2.38/tr | $-1065.80 | [-10.24, 6.49] | $-2257.80 / $+47.20 | 47.1% |
| 5m | GLX | 281 | 84.1% | $-3.61/tr | $-1014.90 | [-28.63, 21.83] | $-4488.40 / $+161.10 | 42.0% |
| 5m | AMT_TELL | 30 | 46.9% | $+14.27/tr | $+428.00 | [-63.52, 96.33] | $-789.00 / $+1199.50 | 30.0% |
| 15m | POOLED | 489 | 43.9% | $-2.43/tr | $-1187.50 | [-18.28, 13.74] | $-4142.50 / $+254.50 | 44.4% |
| 15m | RTH | 270 | 34.6% | $-1.75/tr | $-473.10 | [-13.06, 11.33] | $-1556.10 / $+678.90 | 45.6% |
| 15m | GLX | 219 | 65.6% | $-3.26/tr | $-714.40 | [-33.74, 27.22] | $-4075.90 / $+595.10 | 42.9% |
| 15m | AMT_TELL | 23 | 35.9% | $-50.93/tr | $-1171.50 | [-146.63, 62.53] | $-2142.50 / $+290.00 | 26.1% |
| 30m | POOLED | 344 | 30.9% | $+0.78/tr | $+270.00 | [-20.57, 22.85] | $-2830.50 / $+1424.50 | 43.6% |
| 30m | RTH | 169 | 21.7% | $+4.16/tr | $+702.40 | [-13.48, 23.8] | $-274.60 / $+1673.90 | 44.4% |
| 30m | GLX | 175 | 52.4% | $-2.47/tr | $-432.40 | [-39.65, 37.9] | $-3532.90 / $+751.10 | 42.9% |
| 30m | AMT_TELL | 21 | 32.8% | $-88.98/tr | $-1868.50 | [-193.23, 30.6] | $-2593.50 / $-372.00 | 33.3% |
| 60m | POOLED | 208 | 18.7% | $-1.78/tr | $-370.40 | [-36.03, 32.47] | $-3375.40 / $+673.10 | 40.9% |
| 60m | RTH | 92 | 11.8% | $-11.32/tr | $-1041.50 | [-35.9, 15.63] | $-1743.00 / $-240.50 | 45.7% |
| 60m | GLX | 116 | 34.7% | $+5.79/tr | $+671.10 | [-51.97, 63.89] | $-2333.90 / $+1714.60 | 37.1% |
| 60m | AMT_TELL (thin N<20) | 18 | 28.1% | $-3.06/tr | $-55.00 | [-70.11, 74.43] | $-430.00 / $+611.00 | 38.9% |
| 120m | POOLED | 122 | 11.0% | $-15.10/tr | $-1842.00 | [-65.64, 41.46] | $-4608.00 / $-377.50 | 33.6% |
| 120m | RTH | 46 | 5.9% | $-36.47/tr | $-1677.50 | [-61.45, -9.46] | $-2000.00 / $-1192.50 | 30.4% |
| 120m | GLX | 76 | 22.8% | $-2.16/tr | $-164.50 | [-81.18, 83.5] | $-2930.50 / $+1300.00 | 35.5% |
| 120m | AMT_TELL | 0 | 0.0% | - | - | - | - | - |

## Q2 — Causal State Splits (`N >= 20` cells, selected key splits at 15m/30m/60m)

### Landmark 15m
**a_open_sign** (`N >= 20` only):
- `GLX | UNDERWATER`: N=116 (69d), mean `$-13.89/tr` (total `$-1611.80`), CI80 `[-45.71, 16.79]`, top5-day `0.367`, thirds `T1=1.18, T2=-35.38, T3=-10.83` (`same_sign=False`)
- `RTH | FLAT_OR_PROFIT`: N=144 (66d), mean `$-7.40/tr` (total `$-1066.10`), CI80 `[-24.29, 9.78]`, top5-day `0.304`, thirds `T1=2.54, T2=-9.01, T3=-15.59` (`same_sign=False`)
- `RTH | UNDERWATER`: N=126 (58d), mean `$+4.71/tr` (total `$+593.00`), CI80 `[-10.65, 21.92]`, top5-day `0.306`, thirds `T1=-1.25, T2=-3.29, T3=34.27` (`same_sign=False`)
- `GLX | FLAT_OR_PROFIT`: N=103 (61d), mean `$+8.71/tr` (total `$+897.40`), CI80 `[-42.18, 62.29]`, top5-day `0.418`, thirds `T1=10.05, T2=-17.31, T3=27.5` (`same_sign=False`)
**a_r_open_bucket** (`N >= 20` only):
- `GLX | STRONG_PROFIT_GE_P050`: N=27 (25d), mean `$-53.07/tr` (total `$-1433.00`), CI80 `[-75.73, -31.51]`, top5-day `0.489`, thirds `T1=-58.83, T2=-35.31, T3=-88.9` (`same_sign=True`)
- `RTH | STRONG_PROFIT_GE_P050`: N=41 (30d), mean `$-11.22/tr` (total `$-460.00`), CI80 `[-54.9, 35.29]`, top5-day `0.559`, thirds `T1=-36.0, T2=-2.56, T3=-6.43` (`same_sign=True`)
- `RTH | MOD_LOSS_N050_N010`: N=75 (41d), mean `$-9.93/tr` (total `$-745.00`), CI80 `[-26.01, 8.07]`, top5-day `0.284`, thirds `T1=-17.02, T2=-13.1, T3=12.82` (`same_sign=False`)
- `RTH | MOD_PROFIT_P010_P050`: N=76 (48d), mean `$-6.79/tr` (total `$-516.10`), CI80 `[-22.1, 10.1]`, top5-day `0.331`, thirds `T1=21.57, T2=-17.04, T3=-26.13` (`same_sign=False`)
- `GLX | MOD_LOSS_N050_N010`: N=64 (44d), mean `$+0.77/tr` (total `$+49.50`), CI80 `[-34.83, 39.41]`, top5-day `0.512`, thirds `T1=7.61, T2=-49.13, T3=43.19` (`same_sign=False`)
- `RTH | FLAT_N010_P010`: N=50 (35d), mean `$+1.99/tr` (total `$+99.50`), CI80 `[-18.6, 25.08]`, top5-day `0.345`, thirds `T1=-18.44, T2=14.0, T3=10.73` (`same_sign=False`)
- `GLX | MOD_PROFIT_P010_P050`: N=49 (41d), mean `$+8.51/tr` (total `$+417.05`), CI80 `[-50.28, 75.17]`, top5-day `0.466`, thirds `T1=22.44, T2=16.43, T3=-7.2` (`same_sign=False`)
- `GLX | FLAT_N010_P010`: N=61 (51d), mean `$+13.35/tr` (total `$+814.05`), CI80 `[-64.69, 92.62]`, top5-day `0.438`, thirds `T1=26.3, T2=-28.08, T3=30.1` (`same_sign=False`)
- `RTH | DEEP_LOSS_LE_N050`: N=28 (19d), mean `$+41.02/tr` (total `$+1148.50`), CI80 `[4.32, 84.35]`, top5-day `0.711`, thirds `T1=65.68, T2=6.62, T3=85.0` (`same_sign=True`)
**b_progress_bucket** (`N >= 20` only):
- `RTH | NEAR_TARGET_GE_P050`: N=23 (17d), mean `$-25.81/tr` (total `$-593.60`), CI80 `[-58.35, 3.77]`, top5-day `0.639`, thirds `T1=-48.8, T2=-20.68, T3=-17.44` (`same_sign=True`)
- `GLX | TOWARD_TARGET_0_P050`: N=57 (43d), mean `$-12.59/tr` (total `$-717.65`), CI80 `[-49.38, 24.25]`, top5-day `0.351`, thirds `T1=22.71, T2=-26.97, T3=-51.81` (`same_sign=False`)
- `GLX | TOWARD_STOP_N050_0`: N=80 (51d), mean `$-8.89/tr` (total `$-711.30`), CI80 `[-26.16, 8.68]`, top5-day `0.28`, thirds `T1=8.18, T2=-47.44, T3=17.89` (`same_sign=False`)
- `RTH | TOWARD_STOP_N050_0`: N=97 (50d), mean `$-5.51/tr` (total `$-534.50`), CI80 `[-22.69, 11.33]`, top5-day `0.289`, thirds `T1=-19.21, T2=-6.38, T3=24.12` (`same_sign=False`)
- `GLX | NEAR_TARGET_GE_P050`: N=20 (18d), mean `$-4.27/tr` (total `$-85.45`), CI80 `[-29.17, 18.15]`, top5-day `0.612`, thirds `T1=-15.25, T2=-0.62, T3=38.43` (`same_sign=False`)
- `RTH | TOWARD_TARGET_0_P050`: N=111 (57d), mean `$+4.11/tr` (total `$+456.50`), CI80 `[-14.95, 24.36]`, top5-day `0.316`, thirds `T1=9.87, T2=-10.99, T3=25.4` (`same_sign=False`)
- `GLX | NO_TARGET`: N=45 (36d), mean `$+29.46/tr` (total `$+1325.50`), CI80 `[-93.17, 162.98]`, top5-day `0.475`, thirds `T1=None, T2=-4.7, T3=46.53` (`same_sign=False`)
- `RTH | NEAR_STOP_LE_N050`: N=27 (19d), mean `$+40.41/tr` (total `$+1091.00`), CI80 `[2.84, 83.06]`, top5-day `0.703`, thirds `T1=65.68, T2=2.38, T3=85.0` (`same_sign=True`)
**c_mfe_any** (`N >= 20` only):
- `RTH | ANY_FAV_GT0`: N=261 (81d), mean `$-1.09/tr` (total `$-283.60`), CI80 `[-12.77, 11.07]`, top5-day `0.261`, thirds `T1=4.64, T2=-7.59, T3=3.33` (`same_sign=False`)
- `GLX | ANY_FAV_GT0`: N=210 (85d), mean `$+0.08/tr` (total `$+17.10`), CI80 `[-31.4, 32.11]`, top5-day `0.334`, thirds `T1=3.59, T2=-25.51, T3=17.39` (`same_sign=False`)
**c_mfe_bucket** (`N >= 20` only):
- `GLX | STRONG_FAV_GE050`: N=64 (45d), mean `$-41.56/tr` (total `$-2659.65`), CI80 `[-64.76, -16.78]`, top5-day `0.437`, thirds `T1=-7.07, T2=-15.87, T3=-97.0` (`same_sign=True`)
- `RTH | NO_FAV_LT010`: N=39 (29d), mean `$-34.10/tr` (total `$-1330.00`), CI80 `[-66.23, 0.91]`, top5-day `0.504`, thirds `T1=-60.0, T2=-27.38, T3=-11.2` (`same_sign=True`)
- `GLX | NO_FAV_LT010`: N=49 (41d), mean `$-4.83/tr` (total `$-236.90`), CI80 `[-110.09, 101.11]`, top5-day `0.509`, thirds `T1=-1.39, T2=-94.0, T3=48.22` (`same_sign=False`)
- `RTH | STRONG_FAV_GE050`: N=110 (49d), mean `$-4.67/tr` (total `$-513.50`), CI80 `[-23.9, 16.21]`, top5-day `0.441`, thirds `T1=-4.26, T2=-1.92, T3=-9.84` (`same_sign=True`)
- `RTH | MOD_FAV_025_050`: N=70 (44d), mean `$-2.54/tr` (total `$-177.60`), CI80 `[-22.51, 15.91]`, top5-day `0.343`, thirds `T1=21.34, T2=-23.3, T3=-2.96` (`same_sign=False`)
- `GLX | MOD_FAV_025_050`: N=44 (36d), mean `$+5.98/tr` (total `$+262.95`), CI80 `[-26.48, 36.18]`, top5-day `0.429`, thirds `T1=31.51, T2=53.41, T3=-61.26` (`same_sign=False`)
- `RTH | SMALL_FAV_010_025`: N=51 (35d), mean `$+30.35/tr` (total `$+1548.00`), CI80 `[4.78, 57.55]`, top5-day `0.364`, thirds `T1=17.55, T2=23.48, T3=70.4` (`same_sign=True`)
- `GLX | SMALL_FAV_010_025`: N=62 (43d), mean `$+30.95/tr` (total `$+1919.20`), CI80 `[-23.75, 88.88]`, top5-day `0.531`, thirds `T1=-4.11, T2=-35.85, T3=157.38` (`same_sign=False`)
**d_session** (`N >= 20` only):
- `GLX | ALL`: N=219 (88d), mean `$-3.26/tr` (total `$-714.40`), CI80 `[-32.98, 29.06]`, top5-day `0.324`, thirds `T1=5.35, T2=-27.48, T3=8.33` (`same_sign=False`)
- `RTH | ALL`: N=270 (81d), mean `$-1.75/tr` (total `$-473.10`), CI80 `[-13.96, 10.67]`, top5-day `0.255`, thirds `T1=0.4, T2=-6.61, T3=4.69` (`same_sign=False`)
**d_style_group** (`N >= 20` only):
- `GLX | CONT`: N=86 (48d), mean `$-5.63/tr` (total `$-484.00`), CI80 `[-79.73, 72.73]`, top5-day `0.392`, thirds `T1=None, T2=-34.03, T3=9.59` (`same_sign=False`)
- `RTH | CONT`: N=178 (75d), mean `$-5.45/tr` (total `$-970.10`), CI80 `[-21.01, 10.84]`, top5-day `0.226`, thirds `T1=-3.7, T2=-8.94, T3=-2.06` (`same_sign=True`)
- `GLX | FADE`: N=133 (54d), mean `$-1.73/tr` (total `$-230.40`), CI80 `[-13.84, 9.49]`, top5-day `0.302`, thirds `T1=5.35, T2=-21.69, T3=3.94` (`same_sign=False`)
- `RTH | FADE`: N=92 (32d), mean `$+5.40/tr` (total `$+497.00`), CI80 `[-11.78, 25.59]`, top5-day `0.52`, thirds `T1=17.25, T2=-3.28, T3=13.88` (`same_sign=False`)
**d_family** (`N >= 20` only):
- `RTH | FAILED_SWEEP_REVERSAL`: N=20 (12d), mean `$-66.47/tr` (total `$-1329.50`), CI80 `[-98.93, -33.79]`, top5-day `0.664`, thirds `T1=-32.13, T2=-143.38, T3=-274.0` (`same_sign=False`)
- `GLX | GLOBEX_FLUSH`: N=23 (23d), mean `$-25.00/tr` (total `$-575.00`), CI80 `[-99.64, 54.25]`, top5-day `0.407`, thirds `T1=None, T2=-77.82, T3=23.42` (`same_sign=False`)
- `RTH | STACK_VOL_BREAK`: N=22 (17d), mean `$-19.50/tr` (total `$-429.00`), CI80 `[-43.79, 6.0]`, top5-day `0.514`, thirds `T1=-48.28, T2=-6.2, T3=22.5` (`same_sign=True`)
- `GLX | LEVEL|GLOBEX_LEVEL`: N=24 (14d), mean `$-14.95/tr` (total `$-358.90`), CI80 `[-56.41, 30.99]`, top5-day `0.683`, thirds `T1=-14.8, T2=None, T3=-15.75` (`same_sign=False`)
- `RTH | LEVEL|VALUE_FADE`: N=27 (10d), mean `$-10.89/tr` (total `$-294.00`), CI80 `[-23.36, 4.4]`, top5-day `0.753`, thirds `T1=-50.0, T2=-6.67, T3=-10.57` (`same_sign=True`)
- `GLX | LEVEL|VALUE_FADE`: N=109 (50d), mean `$+1.18/tr` (total `$+128.50`), CI80 `[-9.95, 11.89]`, top5-day `0.281`, thirds `T1=11.75, T2=-21.69, T3=10.5` (`same_sign=False`)
- `RTH | LEVEL|GLOBEX_LEVEL`: N=45 (21d), mean `$+4.06/tr` (total `$+182.50`), CI80 `[-7.38, 17.5]`, top5-day `0.472`, thirds `T1=22.18, T2=5.76, T3=-16.14` (`same_sign=False`)
- `RTH | RTH_FLUSH`: N=20 (20d), mean `$+10.17/tr` (total `$+203.40`), CI80 `[-41.85, 61.51]`, top5-day `0.467`, thirds `T1=None, T2=-79.28, T3=83.35` (`same_sign=False`)
- `RTH | STOP_SWEEP`: N=24 (20d), mean `$+10.69/tr` (total `$+256.50`), CI80 `[-4.66, 25.64]`, top5-day `0.542`, thirds `T1=19.41, T2=-0.14, T3=7.33` (`same_sign=False`)
- `GLX | POC_ROTATION_JOIN`: N=31 (22d), mean `$+13.00/tr` (total `$+403.00`), CI80 `[-71.09, 113.04]`, top5-day `0.788`, thirds `T1=None, T2=-4.7, T3=29.59` (`same_sign=False`)
- `RTH | STRUCTURE|CONTINUATION_LEGACY`: N=24 (14d), mean `$+23.52/tr` (total `$+564.50`), CI80 `[-33.78, 88.31]`, top5-day `0.67`, thirds `T1=19.03, T2=32.5, T3=None` (`same_sign=True`)
- `RTH | STRUCTURE|VALUE_FADE`: N=20 (11d), mean `$+30.43/tr` (total `$+608.50`), CI80 `[-40.65, 125.07]`, top5-day `0.82`, thirds `T1=50.0, T2=-9.89, T3=161.75` (`same_sign=False`)
**d_tod_bucket** (`N >= 20` only):
- `GLX | GLX_EUROPE`: N=28 (19d), mean `$-16.96/tr` (total `$-474.75`), CI80 `[-91.76, 71.07]`, top5-day `0.678`, thirds `T1=-63.96, T2=-63.78, T3=37.15` (`same_sign=False`)
- `RTH | RTH_MID_AM`: N=112 (60d), mean `$-11.51/tr` (total `$-1289.00`), CI80 `[-32.92, 9.26]`, top5-day `0.271`, thirds `T1=14.69, T2=-26.49, T3=-31.64` (`same_sign=False`)
- `RTH | RTH_PM`: N=53 (31d), mean `$-11.20/tr` (total `$-593.50`), CI80 `[-25.31, 2.29]`, top5-day `0.415`, thirds `T1=-26.5, T2=13.65, T3=-43.44` (`same_sign=False`)
- `RTH | RTH_OPEN_IB`: N=28 (19d), mean `$-1.65/tr` (total `$-46.10`), CI80 `[-28.82, 33.46]`, top5-day `0.526`, thirds `T1=-15.67, T2=2.47, T3=-6.23` (`same_sign=False`)
- `GLX | GLX_ASIA`: N=184 (85d), mean `$-1.16/tr` (total `$-214.15`), CI80 `[-35.66, 35.77]`, top5-day `0.344`, thirds `T1=12.01, T2=-23.36, T3=2.37` (`same_sign=False`)
- `RTH | RTH_MIDDAY`: N=77 (43d), mean `$+18.90/tr` (total `$+1455.50`), CI80 `[-3.77, 44.36]`, top5-day `0.462`, thirds `T1=-0.69, T2=7.4, T3=51.24` (`same_sign=False`)
**e_range_so_far_z** (`N >= 20` only):
- `GLX | NORMAL`: N=93 (49d), mean `$-20.68/tr` (total `$-1923.25`), CI80 `[-61.32, 23.28]`, top5-day `0.475`, thirds `T1=16.07, T2=-46.34, T3=-20.96` (`same_sign=False`)
- `RTH | LOW_LT_N05`: N=149 (32d), mean `$-14.42/tr` (total `$-2148.00`), CI80 `[-24.04, -4.01]`, top5-day `0.402`, thirds `T1=-17.2, T2=-13.22, T3=-9.85` (`same_sign=True`)
- `GLX | LOW_LT_N05`: N=68 (31d), mean `$-7.68/tr` (total `$-522.30`), CI80 `[-32.73, 18.88]`, top5-day `0.528`, thirds `T1=-20.92, T2=-1.99, T3=51.38` (`same_sign=False`)
- `RTH | NORMAL`: N=70 (28d), mean `$+11.92/tr` (total `$+834.50`), CI80 `[-14.4, 38.06]`, top5-day `0.484`, thirds `T1=43.23, T2=19.81, T3=-56.43` (`same_sign=False`)
- `RTH | HIGH_GT_P05`: N=51 (26d), mean `$+16.48/tr` (total `$+840.40`), CI80 `[-26.57, 71.19]`, top5-day `0.528`, thirds `T1=40.7, T2=-26.66, T3=62.07` (`same_sign=False`)
- `GLX | HIGH_GT_P05`: N=58 (36d), mean `$+29.85/tr` (total `$+1731.15`), CI80 `[-47.68, 107.23]`, top5-day `0.521`, thirds `T1=59.87, T2=-11.48, T3=31.81` (`same_sign=False`)
**a_open_sign_pooled** (`N >= 20` only):
- `POOLED | UNDERWATER`: N=242 (85d), mean `$-4.21/tr` (total `$-1018.80`), CI80 `[-20.58, 12.75]`, top5-day `0.264`, thirds `T1=-0.14, T2=-16.72, T3=7.21` (`same_sign=False`)
- `POOLED | FLAT_OR_PROFIT`: N=247 (83d), mean `$-0.68/tr` (total `$-168.70`), CI80 `[-22.69, 22.61]`, top5-day `0.284`, thirds `T1=6.25, T2=-11.41, T3=6.26` (`same_sign=False`)
**a_r_open_bucket_pooled** (`N >= 20` only):
- `POOLED | STRONG_PROFIT_GE_P050`: N=68 (47d), mean `$-27.84/tr` (total `$-1893.00`), CI80 `[-58.0, 3.69]`, top5-day `0.427`, thirds `T1=-47.42, T2=-16.29, T3=-28.13` (`same_sign=True`)
- `POOLED | MOD_LOSS_N050_N010`: N=139 (68d), mean `$-5.00/tr` (total `$-695.50`), CI80 `[-25.92, 15.99]`, top5-day `0.328`, thirds `T1=-5.75, T2=-27.36, T3=29.91` (`same_sign=False`)
- `POOLED | MOD_PROFIT_P010_P050`: N=125 (72d), mean `$-0.79/tr` (total `$-99.05`), CI80 `[-27.68, 26.25]`, top5-day `0.338`, thirds `T1=21.95, T2=-10.47, T3=-14.08` (`same_sign=False`)
- `POOLED | FLAT_N010_P010`: N=111 (67d), mean `$+8.23/tr` (total `$+913.55`), CI80 `[-33.96, 53.81]`, top5-day `0.391`, thirds `T1=7.75, T2=-5.8, T3=22.03` (`same_sign=False`)
- `POOLED | DEEP_LOSS_LE_N050`: N=46 (33d), mean `$+12.75/tr` (total `$+586.50`), CI80 `[-10.7, 39.55]`, top5-day `0.521`, thirds `T1=28.47, T2=0.26, T3=11.45` (`same_sign=True`)
**b_progress_bucket_pooled** (`N >= 20` only):
- `POOLED | NEAR_TARGET_GE_P050`: N=43 (33d), mean `$-15.79/tr` (total `$-679.05`), CI80 `[-38.4, 4.71]`, top5-day `0.486`, thirds `T1=-24.57, T2=-15.33, T3=-0.68` (`same_sign=True`)
- `POOLED | TOWARD_STOP_N050_0`: N=177 (73d), mean `$-7.04/tr` (total `$-1245.80`), CI80 `[-18.09, 5.05]`, top5-day `0.232`, thirds `T1=-5.86, T2=-23.97, T3=21.56` (`same_sign=False`)
- `POOLED | TOWARD_TARGET_0_P050`: N=168 (73d), mean `$-1.55/tr` (total `$-261.15`), CI80 `[-20.03, 16.9]`, top5-day `0.258`, thirds `T1=15.34, T2=-14.08, T3=-7.2` (`same_sign=False`)
- `POOLED | NO_TARGET`: N=57 (41d), mean `$+7.60/tr` (total `$+433.00`), CI80 `[-92.19, 106.36]`, top5-day `0.434`, thirds `T1=None, T2=4.84, T3=9.75` (`same_sign=True`)
- `POOLED | NEAR_STOP_LE_N050`: N=44 (32d), mean `$+12.85/tr` (total `$+565.50`), CI80 `[-10.35, 41.31]`, top5-day `0.518`, thirds `T1=28.47, T2=-2.92, T3=16.25` (`same_sign=False`)
**c_mfe_any_pooled** (`N >= 20` only):
- `POOLED | ANY_FAV_GT0`: N=471 (93d), mean `$-0.57/tr` (total `$-266.50`), CI80 `[-15.14, 14.63]`, top5-day `0.246`, thirds `T1=4.14, T2=-13.63, T3=11.07` (`same_sign=False`)
**c_mfe_bucket_pooled** (`N >= 20` only):
- `POOLED | STRONG_FAV_GE050`: N=174 (71d), mean `$-18.24/tr` (total `$-3173.15`), CI80 `[-33.87, -1.76]`, top5-day `0.347`, thirds `T1=-5.22, T2=-6.69, T3=-47.44` (`same_sign=True`)
- `POOLED | NO_FAV_LT010`: N=88 (59d), mean `$-17.81/tr` (total `$-1566.90`), CI80 `[-74.98, 44.77]`, top5-day `0.415`, thirds `T1=-25.97, T2=-55.93, T3=27.73` (`same_sign=False`)
- `POOLED | MOD_FAV_025_050`: N=114 (64d), mean `$+0.75/tr` (total `$+85.35`), CI80 `[-17.47, 18.28]`, top5-day `0.277`, thirds `T1=25.82, T2=-7.95, T3=-36.97` (`same_sign=False`)
- `POOLED | SMALL_FAV_010_025`: N=113 (61d), mean `$+30.68/tr` (total `$+3467.20`), CI80 `[-1.19, 65.64]`, top5-day `0.404`, thirds `T1=5.11, T2=-3.91, T3=125.17` (`same_sign=False`)
**e_range_so_far_z_pooled** (`N >= 20` only):
- `POOLED | LOW_LT_N05`: N=217 (46d), mean `$-12.31/tr` (total `$-2670.30`), CI80 `[-23.21, -1.42]`, top5-day `0.366`, thirds `T1=-18.68, T2=-10.74, T3=5.45` (`same_sign=False`)
- `POOLED | NORMAL`: N=163 (62d), mean `$-6.68/tr` (total `$-1088.75`), CI80 `[-32.6, 20.88]`, top5-day `0.356`, thirds `T1=29.06, T2=-13.26, T3=-31.09` (`same_sign=False`)
- `POOLED | HIGH_GT_P05`: N=109 (47d), mean `$+23.59/tr` (total `$+2571.55`), CI80 `[-20.75, 74.54]`, top5-day `0.436`, thirds `T1=55.3, T2=-21.47, T3=44.52` (`same_sign=False`)

### Landmark 30m
**a_open_sign** (`N >= 20` only):
- `GLX | UNDERWATER`: N=78 (54d), mean `$-15.24/tr` (total `$-1188.70`), CI80 `[-57.54, 26.53]`, top5-day `0.38`, thirds `T1=6.93, T2=-32.54, T3=-23.64` (`same_sign=False`)
- `RTH | FLAT_OR_PROFIT`: N=79 (51d), mean `$-12.08/tr` (total `$-954.10`), CI80 `[-39.05, 16.1]`, top5-day `0.325`, thirds `T1=-25.69, T2=-25.06, T3=36.26` (`same_sign=False`)
- `GLX | FLAT_OR_PROFIT`: N=97 (61d), mean `$+7.80/tr` (total `$+756.30`), CI80 `[-48.06, 68.1]`, top5-day `0.436`, thirds `T1=-8.63, T2=-11.29, T3=40.51` (`same_sign=False`)
- `RTH | UNDERWATER`: N=90 (53d), mean `$+18.41/tr` (total `$+1656.50`), CI80 `[-1.86, 39.0]`, top5-day `0.324`, thirds `T1=1.63, T2=4.49, T3=59.77` (`same_sign=True`)
**a_r_open_bucket** (`N >= 20` only):
- `GLX | STRONG_PROFIT_GE_P050`: N=30 (24d), mean `$-55.41/tr` (total `$-1662.40`), CI80 `[-102.22, -8.59]`, top5-day `0.64`, thirds `T1=0.3, T2=20.12, T3=-173.27` (`same_sign=False`)
- `RTH | FLAT_N010_P010`: N=25 (21d), mean `$-31.80/tr` (total `$-795.00`), CI80 `[-81.78, 19.28]`, top5-day `0.596`, thirds `T1=20.62, T2=-30.85, T3=-93.07` (`same_sign=False`)
- `RTH | MOD_PROFIT_P010_P050`: N=37 (31d), mean `$-5.16/tr` (total `$-191.10`), CI80 `[-43.58, 31.2]`, top5-day `0.458`, thirds `T1=1.03, T2=-38.81, T3=69.07` (`same_sign=False`)
- `GLX | FLAT_N010_P010`: N=34 (28d), mean `$-4.34/tr` (total `$-147.45`), CI80 `[-113.7, 118.48]`, top5-day `0.565`, thirds `T1=13.53, T2=-47.15, T3=22.82` (`same_sign=False`)
- `GLX | MOD_LOSS_N050_N010`: N=46 (36d), mean `$-2.46/tr` (total `$-112.95`), CI80 `[-50.37, 44.68]`, top5-day `0.521`, thirds `T1=4.91, T2=-37.38, T3=16.15` (`same_sign=False`)
- `RTH | MOD_LOSS_N050_N010`: N=56 (37d), mean `$-0.37/tr` (total `$-20.50`), CI80 `[-22.22, 24.01]`, top5-day `0.326`, thirds `T1=-37.92, T2=1.71, T3=24.16` (`same_sign=False`)
- `RTH | STRONG_PROFIT_GE_P050`: N=30 (22d), mean `$+10.60/tr` (total `$+318.00`), CI80 `[-34.9, 63.12]`, top5-day `0.61`, thirds `T1=-43.56, T2=6.71, T3=88.0` (`same_sign=False`)
- `GLX | MOD_PROFIT_P010_P050`: N=48 (40d), mean `$+34.51/tr` (total `$+1656.40`), CI80 `[-43.01, 129.22]`, top5-day `0.567`, thirds `T1=-19.95, T2=-15.82, T3=140.85` (`same_sign=False`)
- `RTH | DEEP_LOSS_LE_N050`: N=21 (19d), mean `$+66.24/tr` (total `$+1391.00`), CI80 `[17.61, 124.97]`, top5-day `0.7`, thirds `T1=1.72, T2=12.86, T3=257.1` (`same_sign=True`)
**b_progress_bucket** (`N >= 20` only):
- `GLX | TOWARD_STOP_N050_0`: N=46 (35d), mean `$-15.04/tr` (total `$-691.70`), CI80 `[-42.14, 12.66]`, top5-day `0.399`, thirds `T1=3.11, T2=-37.89, T3=-25.86` (`same_sign=False`)
- `GLX | TOWARD_TARGET_0_P050`: N=52 (41d), mean `$-10.96/tr` (total `$-569.70`), CI80 `[-49.3, 25.32]`, top5-day `0.344`, thirds `T1=11.29, T2=-37.67, T3=-15.11` (`same_sign=False`)
- `RTH | TOWARD_TARGET_0_P050`: N=56 (43d), mean `$-6.35/tr` (total `$-355.60`), CI80 `[-42.12, 29.24]`, top5-day `0.361`, thirds `T1=1.38, T2=-44.48, T3=49.22` (`same_sign=False`)
- `RTH | TOWARD_STOP_N050_0`: N=67 (41d), mean `$+3.29/tr` (total `$+220.50`), CI80 `[-19.81, 27.37]`, top5-day `0.33`, thirds `T1=1.59, T2=1.44, T3=7.84` (`same_sign=True`)
- `GLX | NO_TARGET`: N=42 (35d), mean `$+31.75/tr` (total `$+1333.50`), CI80 `[-102.21, 175.52]`, top5-day `0.481`, thirds `T1=None, T2=4.19, T3=44.1` (`same_sign=True`)
- `RTH | NEAR_STOP_LE_N050`: N=21 (19d), mean `$+66.24/tr` (total `$+1391.00`), CI80 `[15.66, 125.02]`, top5-day `0.7`, thirds `T1=1.72, T2=12.86, T3=257.1` (`same_sign=True`)
**c_mfe_any** (`N >= 20` only):
- `GLX | ANY_FAV_GT0`: N=172 (80d), mean `$+2.27/tr` (total `$+390.60`), CI80 `[-35.26, 39.51]`, top5-day `0.34`, thirds `T1=0.59, T2=-21.73, T3=27.28` (`same_sign=False`)
- `RTH | ANY_FAV_GT0`: N=167 (74d), mean `$+3.77/tr` (total `$+629.90`), CI80 `[-13.78, 24.24]`, top5-day `0.294`, thirds `T1=-11.7, T2=-10.98, T3=50.02` (`same_sign=False`)
**c_mfe_bucket** (`N >= 20` only):
- `GLX | STRONG_FAV_GE050`: N=65 (46d), mean `$-37.66/tr` (total `$-2447.80`), CI80 `[-65.05, -10.14]`, top5-day `0.433`, thirds `T1=-12.44, T2=-3.14, T3=-93.82` (`same_sign=True`)
- `GLX | MOD_FAV_025_050`: N=47 (36d), mean `$-22.34/tr` (total `$-1050.15`), CI80 `[-55.72, 12.84]`, top5-day `0.323`, thirds `T1=-9.65, T2=-7.02, T3=-57.36` (`same_sign=True`)
- `RTH | NO_FAV_LT010`: N=25 (21d), mean `$-20.90/tr` (total `$-522.50`), CI80 `[-76.73, 40.14]`, top5-day `0.633`, thirds `T1=-77.5, T2=-55.09, T3=68.56` (`same_sign=False`)
- `GLX | NO_FAV_LT010`: N=23 (23d), mean `$-10.56/tr` (total `$-242.90`), CI80 `[-144.56, 115.35]`, top5-day `0.51`, thirds `T1=2.6, T2=-64.58, T3=10.97` (`same_sign=False`)
- `RTH | STRONG_FAV_GE050`: N=74 (42d), mean `$+2.35/tr` (total `$+174.00`), CI80 `[-21.15, 27.68]`, top5-day `0.421`, thirds `T1=-11.45, T2=-5.07, T3=38.03` (`same_sign=False`)
- `RTH | MOD_FAV_025_050`: N=43 (34d), mean `$+9.63/tr` (total `$+413.90`), CI80 `[-24.09, 40.72]`, top5-day `0.364`, thirds `T1=4.58, T2=8.56, T3=23.24` (`same_sign=True`)
- `RTH | SMALL_FAV_010_025`: N=27 (25d), mean `$+23.59/tr` (total `$+637.00`), CI80 `[-11.73, 57.37]`, top5-day `0.441`, thirds `T1=-2.36, T2=-4.95, T3=78.67` (`same_sign=False`)
- `GLX | SMALL_FAV_010_025`: N=40 (29d), mean `$+82.71/tr` (total `$+3308.45`), CI80 `[-31.77, 211.08]`, top5-day `0.641`, thirds `T1=21.7, T2=-42.95, T3=400.61` (`same_sign=False`)
**d_session** (`N >= 20` only):
- `GLX | ALL`: N=175 (82d), mean `$-2.47/tr` (total `$-432.40`), CI80 `[-39.11, 35.3]`, top5-day `0.33`, thirds `T1=-1.47, T2=-21.34, T3=14.62` (`same_sign=False`)
- `RTH | ALL`: N=169 (74d), mean `$+4.16/tr` (total `$+702.40`), CI80 `[-13.42, 23.21]`, top5-day `0.29`, thirds `T1=-12.28, T2=-9.3, T3=50.02` (`same_sign=False`)
**d_style_group** (`N >= 20` only):
- `GLX | FADE`: N=96 (46d), mean `$-7.00/tr` (total `$-671.90`), CI80 `[-20.58, 6.35]`, top5-day `0.329`, thirds `T1=-1.47, T2=-18.11, T3=-15.08` (`same_sign=True`)
- `RTH | CONT`: N=115 (64d), mean `$-6.10/tr` (total `$-701.60`), CI80 `[-27.39, 17.81]`, top5-day `0.283`, thirds `T1=-24.6, T2=-19.97, T3=54.79` (`same_sign=False`)
- `GLX | CONT`: N=79 (46d), mean `$+3.03/tr` (total `$+239.50`), CI80 `[-77.15, 85.97]`, top5-day `0.392`, thirds `T1=None, T2=-24.45, T3=18.12` (`same_sign=False`)
- `RTH | FADE`: N=54 (25d), mean `$+26.00/tr` (total `$+1404.00`), CI80 `[2.46, 56.21]`, top5-day `0.617`, thirds `T1=40.7, T2=9.67, T3=43.29` (`same_sign=True`)
**d_family** (`N >= 20` only):
- `GLX | LEVEL|VALUE_FADE`: N=79 (41d), mean `$-0.95/tr` (total `$-75.00`), CI80 `[-14.27, 13.82]`, top5-day `0.326`, thirds `T1=11.78, T2=-18.11, T3=-27.9` (`same_sign=False`)
- `GLX | GLOBEX_FLUSH`: N=21 (21d), mean `$+2.40/tr` (total `$+50.50`), CI80 `[-82.15, 85.39]`, top5-day `0.428`, thirds `T1=None, T2=-56.86, T3=67.6` (`same_sign=False`)
- `GLX | POC_ROTATION_JOIN`: N=28 (21d), mean `$+7.64/tr` (total `$+214.00`), CI80 `[-82.26, 106.16]`, top5-day `0.83`, thirds `T1=None, T2=4.19, T3=10.63` (`same_sign=True`)
- `RTH | LEVEL|GLOBEX_LEVEL`: N=25 (15d), mean `$+9.04/tr` (total `$+226.00`), CI80 `[-5.09, 21.98]`, top5-day `0.622`, thirds `T1=8.75, T2=28.0, T3=-7.56` (`same_sign=False`)
- `RTH | STRUCTURE|VALUE_FADE`: N=20 (11d), mean `$+60.58/tr` (total `$+1211.50`), CI80 `[-1.76, 148.09]`, top5-day `0.87`, thirds `T1=168.5, T2=10.11, T3=183.25` (`same_sign=False`)
**d_tod_bucket** (`N >= 20` only):
- `RTH | RTH_MID_AM`: N=69 (51d), mean `$-18.91/tr` (total `$-1305.10`), CI80 `[-49.46, 10.5]`, top5-day `0.267`, thirds `T1=-12.07, T2=-28.64, T3=-7.94` (`same_sign=True`)
- `RTH | RTH_PM`: N=33 (26d), mean `$-17.02/tr` (total `$-561.50`), CI80 `[-36.53, 1.61]`, top5-day `0.498`, thirds `T1=-39.96, T2=12.13, T3=-44.0` (`same_sign=False`)
- `GLX | GLX_EUROPE`: N=23 (19d), mean `$-10.41/tr` (total `$-239.50`), CI80 `[-93.92, 93.29]`, top5-day `0.663`, thirds `T1=-43.3, T2=-47.36, T3=28.05` (`same_sign=False`)
- `GLX | GLX_ASIA`: N=149 (79d), mean `$-1.27/tr` (total `$-189.40`), CI80 `[-41.08, 41.15]`, top5-day `0.34`, thirds `T1=2.45, T2=-18.12, T3=11.41` (`same_sign=False`)
- `RTH | RTH_MIDDAY`: N=62 (40d), mean `$+28.60/tr` (total `$+1773.00`), CI80 `[4.15, 55.52]`, top5-day `0.435`, thirds `T1=5.89, T2=8.06, T3=80.97` (`same_sign=True`)
**e_range_so_far_z** (`N >= 20` only):
- `RTH | LOW_LT_N05`: N=81 (30d), mean `$-12.32/tr` (total `$-998.00`), CI80 `[-28.24, 4.31]`, top5-day `0.442`, thirds `T1=-32.16, T2=1.97, T3=2.17` (`same_sign=False`)
- `GLX | LOW_LT_N05`: N=53 (27d), mean `$-12.15/tr` (total `$-644.05`), CI80 `[-47.17, 21.0]`, top5-day `0.566`, thirds `T1=-23.74, T2=-7.46, T3=94.17` (`same_sign=True`)
- `GLX | NORMAL`: N=77 (44d), mean `$-10.67/tr` (total `$-821.40`), CI80 `[-57.85, 43.39]`, top5-day `0.497`, thirds `T1=4.4, T2=-37.81, T3=10.1` (`same_sign=False`)
- `RTH | NORMAL`: N=48 (23d), mean `$+2.32/tr` (total `$+111.50`), CI80 `[-30.83, 38.19]`, top5-day `0.479`, thirds `T1=1.4, T2=11.67, T3=-17.8` (`same_sign=False`)
- `GLX | HIGH_GT_P05`: N=45 (32d), mean `$+22.96/tr` (total `$+1033.05`), CI80 `[-73.99, 123.54]`, top5-day `0.507`, thirds `T1=69.65, T2=14.73, T3=10.3` (`same_sign=True`)
- `RTH | HIGH_GT_P05`: N=40 (24d), mean `$+39.72/tr` (total `$+1588.90`), CI80 `[-18.77, 105.01]`, top5-day `0.584`, thirds `T1=105.38, T2=-51.45, T3=137.28` (`same_sign=False`)
**a_open_sign_pooled** (`N >= 20` only):
- `POOLED | FLAT_OR_PROFIT`: N=176 (77d), mean `$-1.12/tr` (total `$-197.80`), CI80 `[-32.62, 35.07]`, top5-day `0.329`, thirds `T1=-16.18, T2=-18.82, T3=39.09` (`same_sign=False`)
- `POOLED | UNDERWATER`: N=168 (80d), mean `$+2.78/tr` (total `$+467.80`), CI80 `[-19.29, 24.91]`, top5-day `0.269`, thirds `T1=4.43, T2=-10.1, T3=18.95` (`same_sign=False`)
**a_r_open_bucket_pooled** (`N >= 20` only):
- `POOLED | STRONG_PROFIT_GE_P050`: N=60 (37d), mean `$-22.41/tr` (total `$-1344.40`), CI80 `[-54.96, 12.66]`, top5-day `0.537`, thirds `T1=-24.37, T2=12.9, T3=-71.67` (`same_sign=False`)
- `POOLED | FLAT_N010_P010`: N=59 (44d), mean `$-15.97/tr` (total `$-942.45`), CI80 `[-84.9, 57.72]`, top5-day `0.438`, thirds `T1=16.87, T2=-39.74, T3=-17.75` (`same_sign=False`)
- `POOLED | MOD_LOSS_N050_N010`: N=102 (60d), mean `$-1.31/tr` (total `$-133.45`), CI80 `[-25.08, 22.82]`, top5-day `0.307`, thirds `T1=-11.67, T2=-10.01, T3=20.28` (`same_sign=False`)
- `POOLED | MOD_PROFIT_P010_P050`: N=85 (57d), mean `$+17.24/tr` (total `$+1465.30`), CI80 `[-31.49, 71.37]`, top5-day `0.437`, thirds `T1=-11.45, T2=-29.97, T3=121.27` (`same_sign=False`)
- `POOLED | DEEP_LOSS_LE_N050`: N=38 (32d), mean `$+32.24/tr` (total `$+1225.00`), CI80 `[1.91, 66.35]`, top5-day `0.489`, thirds `T1=9.67, T2=-9.53, T3=176.07` (`same_sign=False`)
**b_progress_bucket_pooled** (`N >= 20` only):
- `POOLED | NEAR_TARGET_GE_P050`: N=35 (26d), mean `$-22.01/tr` (total `$-770.50`), CI80 `[-46.17, 4.43]`, top5-day `0.605`, thirds `T1=-62.58, T2=17.91, T3=71.0` (`same_sign=False`)
- `POOLED | TOWARD_TARGET_0_P050`: N=108 (61d), mean `$-8.57/tr` (total `$-925.30`), CI80 `[-34.27, 19.54]`, top5-day `0.274`, thirds `T1=6.45, T2=-41.79, T3=13.73` (`same_sign=False`)
- `POOLED | TOWARD_STOP_N050_0`: N=113 (63d), mean `$-4.17/tr` (total `$-471.20`), CI80 `[-22.37, 12.63]`, top5-day `0.258`, thirds `T1=2.46, T2=-10.8, T3=-2.99` (`same_sign=False`)
- `POOLED | NO_TARGET`: N=50 (38d), mean `$+24.24/tr` (total `$+1212.00`), CI80 `[-92.42, 140.74]`, top5-day `0.469`, thirds `T1=None, T2=7.92, T3=35.12` (`same_sign=True`)
- `POOLED | NEAR_STOP_LE_N050`: N=38 (32d), mean `$+32.24/tr` (total `$+1225.00`), CI80 `[2.8, 65.22]`, top5-day `0.489`, thirds `T1=9.67, T2=-9.53, T3=176.07` (`same_sign=False`)
**c_mfe_any_pooled** (`N >= 20` only):
- `POOLED | ANY_FAV_GT0`: N=339 (93d), mean `$+3.01/tr` (total `$+1020.50`), CI80 `[-18.02, 25.97]`, top5-day `0.272`, thirds `T1=-5.02, T2=-15.52, T3=36.89` (`same_sign=False`)
**c_mfe_bucket_pooled** (`N >= 20` only):
- `POOLED | STRONG_FAV_GE050`: N=139 (65d), mean `$-16.36/tr` (total `$-2273.80`), CI80 `[-34.98, 2.69]`, top5-day `0.322`, thirds `T1=-11.88, T2=-4.28, T3=-39.73` (`same_sign=True`)
- `POOLED | NO_FAV_LT010`: N=48 (40d), mean `$-15.95/tr` (total `$-765.40`), CI80 `[-79.58, 43.81]`, top5-day `0.4`, thirds `T1=-41.09, T2=-58.44, T3=34.0` (`same_sign=False`)
- `POOLED | MOD_FAV_025_050`: N=90 (59d), mean `$-7.07/tr` (total `$-636.25`), CI80 `[-32.92, 16.3]`, top5-day `0.235`, thirds `T1=-3.69, T2=3.17, T3=-26.66` (`same_sign=False`)
- `POOLED | SMALL_FAV_010_025`: N=67 (47d), mean `$+58.89/tr` (total `$+3945.45`), CI80 `[-8.46, 138.1]`, top5-day `0.539`, thirds `T1=14.38, T2=-26.88, T3=239.64` (`same_sign=False`)
**e_range_so_far_z_pooled** (`N >= 20` only):
- `POOLED | LOW_LT_N05`: N=134 (44d), mean `$-12.25/tr` (total `$-1642.05`), CI80 `[-28.63, 4.41]`, top5-day `0.43`, thirds `T1=-27.95, T2=-1.17, T3=17.5` (`same_sign=False`)
- `POOLED | NORMAL`: N=125 (58d), mean `$-5.68/tr` (total `$-709.90`), CI80 `[-38.46, 30.66]`, top5-day `0.37`, thirds `T1=3.11, T2=-16.73, T3=2.35` (`same_sign=False`)
- `POOLED | HIGH_GT_P05`: N=85 (44d), mean `$+30.85/tr` (total `$+2621.95`), CI80 `[-26.39, 89.67]`, top5-day `0.446`, thirds `T1=80.64, T2=-32.54, T3=56.47` (`same_sign=False`)

### Landmark 60m
**a_open_sign** (`N >= 20` only):
- `GLX | UNDERWATER`: N=63 (48d), mean `$-14.02/tr` (total `$-883.40`), CI80 `[-65.34, 37.35]`, top5-day `0.38`, thirds `T1=-0.87, T2=-49.53, T3=-0.93` (`same_sign=True`)
- `RTH | FLAT_OR_PROFIT`: N=50 (35d), mean `$-12.95/tr` (total `$-647.50`), CI80 `[-47.95, 24.22]`, top5-day `0.427`, thirds `T1=-21.42, T2=-24.76, T3=19.17` (`same_sign=False`)
- `RTH | UNDERWATER`: N=42 (35d), mean `$-9.38/tr` (total `$-394.00`), CI80 `[-38.43, 22.19]`, top5-day `0.434`, thirds `T1=-51.29, T2=-30.68, T3=76.86` (`same_sign=False`)
- `GLX | FLAT_OR_PROFIT`: N=53 (39d), mean `$+29.33/tr` (total `$+1554.50`), CI80 `[-73.12, 133.92]`, top5-day `0.517`, thirds `T1=11.86, T2=-63.79, T3=79.77` (`same_sign=False`)
**a_r_open_bucket** (`N >= 20` only):
- `RTH | MOD_PROFIT_P010_P050`: N=21 (17d), mean `$-51.55/tr` (total `$-1082.50`), CI80 `[-97.52, -1.25]`, top5-day `0.58`, thirds `T1=-61.1, T2=-27.23, T3=-95.5` (`same_sign=True`)
- `GLX | MOD_PROFIT_P010_P050`: N=33 (26d), mean `$-35.89/tr` (total `$-1184.50`), CI80 `[-176.71, 106.37]`, top5-day `0.628`, thirds `T1=-23.39, T2=-93.55, T3=-22.93` (`same_sign=True`)
- `GLX | MOD_LOSS_N050_N010`: N=35 (30d), mean `$+0.85/tr` (total `$+29.75`), CI80 `[-77.24, 78.28]`, top5-day `0.53`, thirds `T1=-26.31, T2=-53.78, T3=44.15` (`same_sign=False`)
- `RTH | MOD_LOSS_N050_N010`: N=22 (20d), mean `$+5.34/tr` (total `$+117.50`), CI80 `[-48.24, 62.47]`, top5-day `0.596`, thirds `T1=-64.81, T2=-45.08, T3=113.31` (`same_sign=False`)
- `RTH | STRONG_PROFIT_GE_P050`: N=20 (17d), mean `$+26.60/tr` (total `$+532.00`), CI80 `[-37.58, 91.87]`, top5-day `0.678`, thirds `T1=43.3, T2=-84.2, T3=104.0` (`same_sign=False`)
- `GLX | FLAT_N010_P010`: N=21 (19d), mean `$+57.39/tr` (total `$+1205.15`), CI80 `[-71.43, 205.37]`, top5-day `0.712`, thirds `T1=-34.72, T2=-82.17, T3=282.27` (`same_sign=False`)
**b_progress_bucket** (`N >= 20` only):
- `GLX | TOWARD_STOP_N050_0`: N=36 (28d), mean `$-33.26/tr` (total `$-1197.40`), CI80 `[-72.9, 10.59]`, top5-day `0.477`, thirds `T1=-34.39, T2=-54.0, T3=-1.54` (`same_sign=True`)
- `RTH | TOWARD_STOP_N050_0`: N=30 (26d), mean `$-13.55/tr` (total `$-406.50`), CI80 `[-54.19, 29.17]`, top5-day `0.512`, thirds `T1=-68.55, T2=-62.09, T3=106.89` (`same_sign=False`)
- `RTH | TOWARD_TARGET_0_P050`: N=41 (29d), mean `$-6.49/tr` (total `$-266.00`), CI80 `[-46.08, 33.32]`, top5-day `0.433`, thirds `T1=-21.5, T2=-32.21, T3=58.25` (`same_sign=False`)
- `GLX | TOWARD_TARGET_0_P050`: N=34 (30d), mean `$+9.97/tr` (total `$+339.00`), CI80 `[-39.18, 59.73]`, top5-day `0.421`, thirds `T1=54.51, T2=-72.5, T3=45.49` (`same_sign=False`)
- `GLX | NO_TARGET`: N=28 (22d), mean `$+55.54/tr` (total `$+1555.00`), CI80 `[-134.38, 260.14]`, top5-day `0.511`, thirds `T1=None, T2=None, T3=55.54` (`same_sign=False`)
**c_mfe_any** (`N >= 20` only):
- `RTH | ANY_FAV_GT0`: N=90 (55d), mean `$-12.05/tr` (total `$-1084.50`), CI80 `[-38.37, 14.27]`, top5-day `0.344`, thirds `T1=-33.95, T2=-30.67, T3=46.76` (`same_sign=False`)
- `GLX | ANY_FAV_GT0`: N=114 (68d), mean `$+11.47/tr` (total `$+1307.60`), CI80 `[-43.42, 69.02]`, top5-day `0.346`, thirds `T1=6.32, T2=-55.43, T3=54.85` (`same_sign=False`)
**c_mfe_bucket** (`N >= 20` only):
- `RTH | MOD_FAV_025_050`: N=21 (19d), mean `$-20.67/tr` (total `$-434.00`), CI80 `[-68.29, 28.36]`, top5-day `0.611`, thirds `T1=-132.0, T2=43.94, T3=-6.25` (`same_sign=False`)
- `GLX | STRONG_FAV_GE050`: N=41 (29d), mean `$-20.40/tr` (total `$-836.30`), CI80 `[-66.48, 29.88]`, top5-day `0.493`, thirds `T1=29.26, T2=-13.0, T3=-47.57` (`same_sign=False`)
- `RTH | STRONG_FAV_GE050`: N=45 (33d), mean `$-12.84/tr` (total `$-578.00`), CI80 `[-47.52, 23.76]`, top5-day `0.406`, thirds `T1=-16.35, T2=-39.71, T3=53.0` (`same_sign=False`)
- `GLX | MOD_FAV_025_050`: N=38 (32d), mean `$+7.24/tr` (total `$+275.05`), CI80 `[-53.15, 72.44]`, top5-day `0.455`, thirds `T1=-31.68, T2=-66.5, T3=100.83` (`same_sign=False`)
- `GLX | SMALL_FAV_010_025`: N=21 (17d), mean `$+153.51/tr` (total `$+3223.75`), CI80 `[-53.62, 392.04]`, top5-day `0.814`, thirds `T1=83.04, T2=-79.44, T3=546.33` (`same_sign=False`)
**d_session** (`N >= 20` only):
- `RTH | ALL`: N=92 (57d), mean `$-11.32/tr` (total `$-1041.50`), CI80 `[-36.83, 13.18]`, top5-day `0.34`, thirds `T1=-34.09, T2=-27.56, T3=46.76` (`same_sign=False`)
- `GLX | ALL`: N=116 (69d), mean `$+5.79/tr` (total `$+671.10`), CI80 `[-45.9, 61.61]`, top5-day `0.337`, thirds `T1=3.95, T2=-55.43, T3=42.65` (`same_sign=False`)
**d_style_group** (`N >= 20` only):
- `RTH | CONT`: N=73 (49d), mean `$-25.47/tr` (total `$-1859.00`), CI80 `[-52.63, 4.34]`, top5-day `0.335`, thirds `T1=-33.45, T2=-51.54, T3=32.38` (`same_sign=False`)
- `GLX | FADE`: N=61 (37d), mean `$-10.13/tr` (total `$-617.90`), CI80 `[-29.07, 8.29]`, top5-day `0.302`, thirds `T1=3.95, T2=-39.53, T3=-8.75` (`same_sign=False`)
- `GLX | CONT`: N=55 (40d), mean `$+23.44/tr` (total `$+1289.00`), CI80 `[-90.93, 137.49]`, top5-day `0.392`, thirds `T1=None, T2=-81.45, T3=49.66` (`same_sign=False`)
**d_family** (`N >= 20` only):
- `GLX | LEVEL|VALUE_FADE`: N=52 (32d), mean `$-7.22/tr` (total `$-375.50`), CI80 `[-26.85, 13.51]`, top5-day `0.347`, thirds `T1=15.24, T2=-39.53, T3=-21.2` (`same_sign=False`)
**d_tod_bucket** (`N >= 20` only):
- `GLX | GLX_EUROPE`: N=21 (17d), mean `$-58.81/tr` (total `$-1235.00`), CI80 `[-104.75, -6.85]`, top5-day `0.661`, thirds `T1=32.9, T2=-34.0, T3=-111.77` (`same_sign=False`)
- `RTH | RTH_MID_AM`: N=26 (23d), mean `$-31.13/tr` (total `$-809.50`), CI80 `[-87.5, 28.04]`, top5-day `0.447`, thirds `T1=-114.58, T2=-54.96, T3=67.19` (`same_sign=False`)
- `RTH | RTH_PM`: N=22 (20d), mean `$-6.43/tr` (total `$-141.50`), CI80 `[-34.53, 24.35]`, top5-day `0.549`, thirds `T1=-51.06, T2=18.5, T3=37.88` (`same_sign=False`)
- `RTH | RTH_MIDDAY`: N=44 (36d), mean `$-2.06/tr` (total `$-90.50`), CI80 `[-35.39, 30.94]`, top5-day `0.41`, thirds `T1=1.22, T2=-33.27, T3=35.14` (`same_sign=False`)
- `GLX | GLX_ASIA`: N=93 (65d), mean `$+6.02/tr` (total `$+559.60`), CI80 `[-56.69, 73.61]`, top5-day `0.365`, thirds `T1=-0.58, T2=-59.9, T3=54.47` (`same_sign=False`)
**e_range_so_far_z** (`N >= 20` only):
- `RTH | LOW_LT_N05`: N=41 (24d), mean `$-34.57/tr` (total `$-1417.50`), CI80 `[-59.14, -8.76]`, top5-day `0.606`, thirds `T1=-55.5, T2=-16.75, T3=-10.43` (`same_sign=True`)
- `RTH | NORMAL`: N=32 (19d), mean `$-18.08/tr` (total `$-578.50`), CI80 `[-53.86, 15.65]`, top5-day `0.601`, thirds `T1=5.92, T2=-16.9, T3=-79.2` (`same_sign=False`)
- `GLX | NORMAL`: N=52 (34d), mean `$-5.01/tr` (total `$-260.40`), CI80 `[-72.89, 68.06]`, top5-day `0.514`, thirds `T1=16.17, T2=-49.32, T3=19.28` (`same_sign=False`)
- `GLX | LOW_LT_N05`: N=34 (21d), mean `$+14.29/tr` (total `$+485.75`), CI80 `[-55.19, 93.56]`, top5-day `0.659`, thirds `T1=-15.47, T2=-76.21, T3=271.9` (`same_sign=False`)
- `GLX | HIGH_GT_P05`: N=30 (25d), mean `$+14.86/tr` (total `$+445.75`), CI80 `[-124.17, 167.18]`, top5-day `0.574`, thirds `T1=56.81, T2=-46.55, T3=14.56` (`same_sign=True`)
**a_open_sign_pooled** (`N >= 20` only):
- `POOLED | UNDERWATER`: N=105 (66d), mean `$-12.17/tr` (total `$-1277.40`), CI80 `[-44.45, 23.5]`, top5-day `0.323`, thirds `T1=-19.95, T2=-40.1, T3=24.24` (`same_sign=False`)
- `POOLED | FLAT_OR_PROFIT`: N=103 (58d), mean `$+8.81/tr` (total `$+907.00`), CI80 `[-45.85, 68.68]`, top5-day `0.405`, thirds `T1=-7.3, T2=-39.87, T3=61.13` (`same_sign=False`)
**a_r_open_bucket_pooled** (`N >= 20` only):
- `POOLED | MOD_PROFIT_P010_P050`: N=54 (39d), mean `$-41.98/tr` (total `$-2267.00`), CI80 `[-132.31, 50.46]`, top5-day `0.502`, thirds `T1=-36.86, T2=-50.64, T3=-38.7` (`same_sign=True`)
- `POOLED | DEEP_LOSS_LE_N050`: N=27 (24d), mean `$-3.57/tr` (total `$-96.50`), CI80 `[-34.3, 27.81]`, top5-day `0.46`, thirds `T1=33.0, T2=2.15, T3=-136.75` (`same_sign=True`)
- `POOLED | MOD_LOSS_N050_N010`: N=57 (43d), mean `$+2.58/tr` (total `$+147.25`), CI80 `[-47.33, 52.89]`, top5-day `0.442`, thirds `T1=-44.43, T2=-50.3, T3=66.28` (`same_sign=False`)
- `POOLED | FLAT_N010_P010`: N=38 (30d), mean `$+15.37/tr` (total `$+584.15`), CI80 `[-56.51, 101.23]`, top5-day `0.59`, thirds `T1=-69.95, T2=-46.82, T3=221.89` (`same_sign=False`)
- `POOLED | STRONG_PROFIT_GE_P050`: N=32 (25d), mean `$+39.43/tr` (total `$+1261.70`), CI80 `[-18.1, 94.92]`, top5-day `0.456`, thirds `T1=70.22, T2=-38.91, T3=69.94` (`same_sign=False`)
**b_progress_bucket_pooled** (`N >= 20` only):
- `POOLED | TOWARD_STOP_N050_0`: N=66 (46d), mean `$-24.30/tr` (total `$-1603.90`), CI80 `[-52.11, 6.26]`, top5-day `0.359`, thirds `T1=-48.62, T2=-57.71, T3=52.67` (`same_sign=False`)
- `POOLED | TOWARD_TARGET_0_P050`: N=75 (49d), mean `$+0.97/tr` (total `$+73.00`), CI80 `[-30.97, 33.66]`, top5-day `0.319`, thirds `T1=10.17, T2=-48.04, T3=51.04` (`same_sign=False`)
- `POOLED | NEAR_STOP_LE_N050`: N=25 (23d), mean `$+13.36/tr` (total `$+334.00`), CI80 `[-13.4, 39.69]`, top5-day `0.466`, thirds `T1=33.0, T2=2.15, T3=-58.25` (`same_sign=True`)
- `POOLED | NO_TARGET`: N=30 (24d), mean `$+36.37/tr` (total `$+1091.00`), CI80 `[-147.43, 241.48]`, top5-day `0.496`, thirds `T1=None, T2=-61.0, T3=39.72` (`same_sign=False`)
**c_mfe_any_pooled** (`N >= 20` only):
- `POOLED | ANY_FAV_GT0`: N=204 (85d), mean `$+1.09/tr` (total `$+223.10`), CI80 `[-32.14, 35.55]`, top5-day `0.288`, thirds `T1=-12.63, T2=-41.89, T3=52.26` (`same_sign=False`)
**c_mfe_bucket_pooled** (`N >= 20` only):
- `POOLED | NO_FAV_LT010`: N=31 (27d), mean `$-79.17/tr` (total `$-2454.40`), CI80 `[-146.12, -16.29]`, top5-day `0.457`, thirds `T1=-17.42, T2=-95.82, T3=-92.56` (`same_sign=True`)
- `POOLED | STRONG_FAV_GE050`: N=86 (49d), mean `$-16.45/tr` (total `$-1414.30`), CI80 `[-44.88, 13.0]`, top5-day `0.315`, thirds `T1=-1.15, T2=-29.81, T3=-19.82` (`same_sign=True`)
- `POOLED | MOD_FAV_025_050`: N=59 (45d), mean `$-2.69/tr` (total `$-158.95`), CI80 `[-50.17, 48.24]`, top5-day `0.418`, thirds `T1=-56.76, T2=-4.38, T3=67.02` (`same_sign=False`)
- `POOLED | SMALL_FAV_010_025`: N=32 (27d), mean `$+114.29/tr` (total `$+3657.25`), CI80 `[-22.66, 266.47]`, top5-day `0.684`, thirds `T1=52.23, T2=-60.95, T3=345.95` (`same_sign=False`)
**e_range_so_far_z_pooled** (`N >= 20` only):
- `POOLED | LOW_LT_N05`: N=75 (39d), mean `$-12.42/tr` (total `$-931.75`), CI80 `[-48.35, 24.66]`, top5-day `0.545`, thirds `T1=-34.53, T2=-36.57, T3=107.21` (`same_sign=False`)
- `POOLED | NORMAL`: N=84 (48d), mean `$-9.99/tr` (total `$-838.90`), CI80 `[-55.03, 35.35]`, top5-day `0.423`, thirds `T1=10.31, T2=-34.58, T3=2.86` (`same_sign=False`)
- `POOLED | HIGH_GT_P05`: N=49 (31d), mean `$+28.58/tr` (total `$+1400.25`), CI80 `[-68.16, 133.65]`, top5-day `0.52`, thirds `T1=36.41, T2=-62.75, T3=59.21` (`same_sign=False`)

### Landmark 120m
**a_open_sign** (`N >= 20` only):
- `RTH | FLAT_OR_PROFIT`: N=24 (21d), mean `$-80.48/tr` (total `$-1931.50`), CI80 `[-115.0, -47.23]`, top5-day `0.503`, thirds `T1=-70.36, T2=-67.95, T3=-115.25` (`same_sign=True`)
- `GLX | FLAT_OR_PROFIT`: N=40 (34d), mean `$-28.99/tr` (total `$-1159.50`), CI80 `[-143.2, 83.99]`, top5-day `0.463`, thirds `T1=-101.92, T2=-87.83, T3=23.0` (`same_sign=False`)
- `RTH | UNDERWATER`: N=22 (21d), mean `$+11.55/tr` (total `$+254.00`), CI80 `[-22.48, 47.72]`, top5-day `0.533`, thirds `T1=-36.83, T2=-12.78, T3=175.12` (`same_sign=True`)
- `GLX | UNDERWATER`: N=36 (32d), mean `$+27.64/tr` (total `$+995.00`), CI80 `[-78.99, 146.3]`, top5-day `0.572`, thirds `T1=26.18, T2=-75.67, T3=61.11` (`same_sign=False`)
**b_progress_bucket** (`N >= 20` only):
- `RTH | TOWARD_TARGET_0_P050`: N=20 (18d), mean `$-62.40/tr` (total `$-1248.00`), CI80 `[-100.11, -28.75]`, top5-day `0.541`, thirds `T1=-11.9, T2=-59.5, T3=-118.7` (`same_sign=True`)
- `GLX | TOWARD_TARGET_0_P050`: N=21 (19d), mean `$-29.31/tr` (total `$-615.50`), CI80 `[-108.17, 48.85]`, top5-day `0.581`, thirds `T1=-86.62, T2=-129.78, T3=112.38` (`same_sign=False`)
- `GLX | NO_TARGET`: N=28 (22d), mean `$+53.25/tr` (total `$+1491.00`), CI80 `[-148.81, 281.71]`, top5-day `0.524`, thirds `T1=None, T2=None, T3=53.25` (`same_sign=False`)
**c_mfe_any** (`N >= 20` only):
- `RTH | ANY_FAV_GT0`: N=46 (38d), mean `$-36.47/tr` (total `$-1677.50`), CI80 `[-60.66, -10.77]`, top5-day `0.357`, thirds `T1=-51.5, T2=-43.12, T3=0.9` (`same_sign=False`)
- `GLX | ANY_FAV_GT0`: N=75 (53d), mean `$+3.91/tr` (total `$+293.50`), CI80 `[-74.19, 87.25]`, top5-day `0.39`, thirds `T1=-19.03, T2=-83.78, T3=53.13` (`same_sign=False`)
**c_mfe_bucket** (`N >= 20` only):
- `GLX | STRONG_FAV_GE050`: N=32 (26d), mean `$-119.15/tr` (total `$-3812.90`), CI80 `[-191.89, -46.94]`, top5-day `0.511`, thirds `T1=-100.5, T2=-87.35, T3=-140.97` (`same_sign=True`)
- `RTH | STRONG_FAV_GE050`: N=24 (23d), mean `$-68.23/tr` (total `$-1637.50`), CI80 `[-105.92, -33.15]`, top5-day `0.465`, thirds `T1=-46.81, T2=-57.15, T3=-115.25` (`same_sign=True`)
**d_session** (`N >= 20` only):
- `RTH | ALL`: N=46 (38d), mean `$-36.47/tr` (total `$-1677.50`), CI80 `[-62.06, -10.48]`, top5-day `0.357`, thirds `T1=-51.5, T2=-43.12, T3=0.9` (`same_sign=False`)
- `GLX | ALL`: N=76 (54d), mean `$-2.16/tr` (total `$-164.50`), CI80 `[-85.15, 76.57]`, top5-day `0.382`, thirds `T1=-19.03, T2=-83.78, T3=40.66` (`same_sign=False`)
**d_style_group** (`N >= 20` only):
- `RTH | CONT`: N=43 (36d), mean `$-41.15/tr` (total `$-1769.50`), CI80 `[-67.93, -13.46]`, top5-day `0.364`, thirds `T1=-51.5, T2=-56.15, T3=0.9` (`same_sign=False`)
- `GLX | FADE`: N=26 (19d), mean `$-32.52/tr` (total `$-845.50`), CI80 `[-64.29, -5.4]`, top5-day `0.438`, thirds `T1=-19.03, T2=-61.06, T3=-33.5` (`same_sign=True`)
- `GLX | CONT`: N=50 (38d), mean `$+13.62/tr` (total `$+681.00`), CI80 `[-107.95, 141.05]`, top5-day `0.422`, thirds `T1=None, T2=-101.95, T3=42.51` (`same_sign=False`)
**d_family** (`N >= 20` only):
- `GLX | LEVEL|VALUE_FADE`: N=24 (17d), mean `$-20.88/tr` (total `$-501.00`), CI80 `[-50.85, 7.76]`, top5-day `0.472`, thirds `T1=1.4, T2=-61.06, T3=-33.5` (`same_sign=False`)
**d_tod_bucket** (`N >= 20` only):
- `GLX | GLX_ASIA`: N=46 (37d), mean `$-31.24/tr` (total `$-1437.20`), CI80 `[-76.26, 15.08]`, top5-day `0.379`, thirds `T1=-26.09, T2=-105.51, T3=37.53` (`same_sign=False`)
- `RTH | RTH_MIDDAY`: N=31 (27d), mean `$-30.50/tr` (total `$-945.50`), CI80 `[-67.12, 5.76]`, top5-day `0.434`, thirds `T1=-63.1, T2=-42.93, T3=54.92` (`same_sign=False`)
- `GLX | GLX_EUROPE`: N=27 (25d), mean `$+3.29/tr` (total `$+88.70`), CI80 `[-193.08, 217.33]`, top5-day `0.546`, thirds `T1=94.0, T2=24.9, T3=-3.48` (`same_sign=False`)
**e_range_so_far_z** (`N >= 20` only):
- `GLX | HIGH_GT_P05`: N=22 (19d), mean `$-90.56/tr` (total `$-1992.40`), CI80 `[-280.83, 135.22]`, top5-day `0.613`, thirds `T1=None, T2=-96.73, T3=-89.59` (`same_sign=False`)
- `GLX | LOW_LT_N05`: N=30 (21d), mean `$-4.20/tr` (total `$-126.00`), CI80 `[-74.3, 68.24]`, top5-day `0.639`, thirds `T1=-18.57, T2=-65.82, T3=219.12` (`same_sign=True`)
- `GLX | NORMAL`: N=24 (19d), mean `$+81.41/tr` (total `$+1953.90`), CI80 `[-52.39, 214.26]`, top5-day `0.695`, thirds `T1=-22.5, T2=-123.45, T3=138.48` (`same_sign=False`)
**a_open_sign_pooled** (`N >= 20` only):
- `POOLED | FLAT_OR_PROFIT`: N=64 (45d), mean `$-48.30/tr` (total `$-3091.00`), CI80 `[-120.29, 24.59]`, top5-day `0.401`, thirds `T1=-84.92, T2=-78.33, T3=-6.62` (`same_sign=True`)
- `POOLED | UNDERWATER`: N=58 (46d), mean `$+21.53/tr` (total `$+1249.00`), CI80 `[-47.74, 101.15]`, top5-day `0.508`, thirds `T1=-2.17, T2=-37.93, T3=80.93` (`same_sign=False`)
**a_r_open_bucket_pooled** (`N >= 20` only):
- `POOLED | STRONG_PROFIT_GE_P050`: N=24 (21d), mean `$-116.78/tr` (total `$-2802.70`), CI80 `[-217.55, -32.71]`, top5-day `0.59`, thirds `T1=-83.21, T2=-45.58, T3=-176.97` (`same_sign=True`)
- `POOLED | MOD_PROFIT_P010_P050`: N=26 (21d), mean `$-16.60/tr` (total `$-431.70`), CI80 `[-118.66, 90.05]`, top5-day `0.651`, thirds `T1=-119.75, T2=-102.77, T3=153.7` (`same_sign=False`)
- `POOLED | MOD_LOSS_N050_N010`: N=33 (28d), mean `$+20.09/tr` (total `$+663.00`), CI80 `[-33.32, 67.71]`, top5-day `0.499`, thirds `T1=-6.25, T2=-19.44, T3=82.36` (`same_sign=False`)
- `POOLED | FLAT_N010_P010`: N=22 (20d), mean `$+71.36/tr` (total `$+1569.90`), CI80 `[-149.85, 317.71]`, top5-day `0.68`, thirds `T1=-21.25, T2=-55.0, T3=153.65` (`same_sign=False`)
**b_progress_bucket_pooled** (`N >= 20` only):
- `POOLED | TOWARD_TARGET_0_P050`: N=41 (31d), mean `$-45.45/tr` (total `$-1863.50`), CI80 `[-90.53, -2.61]`, top5-day `0.449`, thirds `T1=-45.11, T2=-92.79, T3=23.5` (`same_sign=False`)
- `POOLED | TOWARD_STOP_N050_0`: N=31 (28d), mean `$-8.76/tr` (total `$-271.50`), CI80 `[-40.2, 25.49]`, top5-day `0.367`, thirds `T1=-6.25, T2=-31.68, T3=27.42` (`same_sign=False`)
- `POOLED | NO_TARGET`: N=30 (24d), mean `$+41.35/tr` (total `$+1240.50`), CI80 `[-149.07, 252.82]`, top5-day `0.516`, thirds `T1=None, T2=-152.5, T3=48.03` (`same_sign=False`)
**c_mfe_any_pooled** (`N >= 20` only):
- `POOLED | ANY_FAV_GT0`: N=121 (71d), mean `$-11.44/tr` (total `$-1384.00`), CI80 `[-63.53, 40.38]`, top5-day `0.358`, thirds `T1=-34.77, T2=-62.38, T3=42.68` (`same_sign=False`)
**c_mfe_bucket_pooled** (`N >= 20` only):
- `POOLED | STRONG_FAV_GE050`: N=56 (39d), mean `$-97.33/tr` (total `$-5450.40`), CI80 `[-143.74, -52.34]`, top5-day `0.421`, thirds `T1=-64.71, T2=-72.25, T3=-134.54` (`same_sign=True`)
- `POOLED | MOD_FAV_025_050`: N=31 (25d), mean `$+41.70/tr` (total `$+1292.80`), CI80 `[-36.89, 120.9]`, top5-day `0.636`, thirds `T1=-23.5, T2=-10.5, T3=190.98` (`same_sign=False`)
**e_range_so_far_z_pooled** (`N >= 20` only):
- `POOLED | HIGH_GT_P05`: N=34 (25d), mean `$-64.91/tr` (total `$-2206.90`), CI80 `[-202.6, 86.18]`, top5-day `0.572`, thirds `T1=-117.5, T2=-63.15, T3=-63.37` (`same_sign=True`)
- `POOLED | LOW_LT_N05`: N=49 (30d), mean `$-27.57/tr` (total `$-1351.00`), CI80 `[-73.82, 25.67]`, top5-day `0.563`, thirds `T1=-41.83, T2=-58.88, T3=155.9` (`same_sign=False`)
- `POOLED | NORMAL`: N=39 (29d), mean `$+44.00/tr` (total `$+1715.90`), CI80 `[-41.56, 129.33]`, top5-day `0.625`, thirds `T1=19.9, T2=-66.48, T3=118.13` (`same_sign=False`)

## Q3 — Walk-Forward Landmark Rules (`H1 <= 2026-10-10` Pick -> Frozen `H2 >= 2026-10-13`)

- **H1 Pooled Pick:** `L15_NO_FAV_010` · **H1 RTH Pick:** `L60_UNDERWATER` (`RTH_H1_PICK`) · **H1 GLX Pick:** `L15_NO_FAV_025` (`GLX_H1_PICK`)
- **Rules Passing `WORKS` Gate:** `[]`

| Rule | Exits (H1 / H2) | H1 Delta ($) | H2 Delta ($) | H2 CI80 | H2 JK | H2 Placebo Pct (Med) | Holm p (14) | DD Diff All | H2 Verdict |
|---|---:|---:|---:|---|---:|---:|---:|---:|---|
| `L15_NO_FAV_010` | 88 (59 / 28) | $+2200.00 | $-1042.10 | [-6612.35, 3802.19] | -1890.1 | 24.5% ($+398.95) | 1.0 | $-2252.70 | **DOESN'T WORK** |
| `L15_NO_FAV_025` | 201 (142 / 56) | $+1947.80 | $-2505.10 | [-8965.04, 3708.4] | -3745.1 | 14.5% ($+280.95) | 1.0 | $-198.25 | **DOESN'T WORK** |
| `L15_UNDERWATER` | 236 (177 / 55) | $+893.30 | $+1191.00 | [-2088.75, 4331.65] | -98.0 | 63.5% ($+487.60) | 1.0 | $-1096.80 | **CAN'T TELL YET** |
| `L30_NO_FAV_010` | 48 (28 / 20) | $+1290.00 | $-657.10 | [-3473.19, 2347.86] | -1381.1 | 45.0% ($-190.25) | 1.0 | $-1173.90 | **DOESN'T WORK** |
| `L30_NO_FAV_025` | 113 (76 / 35) | $+1317.55 | $-3713.10 | [-9637.67, 2016.73] | -5061.1 | 9.0% ($-425.55) | 1.0 | $+240.70 | **DOESN'T WORK** |
| `L30_UNDERWATER` | 165 (121 / 40) | $+147.00 | $-117.30 | [-3470.97, 2714.73] | -1025.8 | 49.5% ($-66.70) | 1.0 | $-207.75 | **DOESN'T WORK** |
| `L60_NO_FAV_010` | 31 (17 / 14) | $+1158.50 | $+1347.90 | [-593.3, 3379.71] | 737.9 | 77.5% ($-90.65) | 1.0 | $-2082.90 | **CAN'T TELL YET** |
| `L60_NO_FAV_025` | 63 (38 / 23) | $+1306.75 | $-1256.60 | [-6415.93, 3738.04] | -2658.6 | 41.5% ($-848.20) | 1.0 | $-689.00 | **DOESN'T WORK** |
| `L60_UNDERWATER` | 105 (71 / 32) | $+2113.50 | $+130.90 | [-3364.05, 3396.6] | -479.1 | 62.0% ($-942.35) | 1.0 | $-1275.15 | **CAN'T TELL YET** |
| `L120_NO_FAV_010` | 16 (7 / 9) | $+345.50 | $+1414.90 | [-468.28, 3294.16] | 676.4 | 75.5% ($+267.50) | 1.0 | $-775.90 | **CAN'T TELL YET** |
| `L120_NO_FAV_025` | 35 (17 / 16) | $+870.50 | $-2414.60 | [-7463.8, 2141.81] | -3229.1 | 19.0% ($-10.85) | 1.0 | $-298.20 | **DOESN'T WORK** |
| `L120_UNDERWATER` | 58 (35 / 21) | $+629.50 | $-901.00 | [-5374.95, 2953.8] | -1639.5 | 42.5% ($-358.65) | 1.0 | $-47.60 | **DOESN'T WORK** |
| `RTH_H1_PICK` | 42 (32 / 9) | $+1201.00 | $-648.50 | [-1707.5, 458.5] | -1134.5 | 42.0% ($-502.50) | 1.0 | $-1680.00 | **DOESN'T WORK** |
| `GLX_H1_PICK` | 108 (73 / 33) | $+1847.80 | $-2345.10 | [-8536.44, 3358.15] | -3193.1 | 16.5% ($+820.55) | 1.0 | $-167.00 | **DOESN'T WORK** |

## Q4 — Cost Side & Prop Eval View (`$2k` Trailing DD / `$3k` Target)

- **B0 Prop Eval Baseline:** net `$-3274.20`, max DD `$2169.00`, passes `2`, busts `8`, prop_score `$-6527.70`

| Rule | Winners Cut ($) | Losers Saved ($) | Avg Min Saved | Max DD Diff | Prop Net Diff | Prop DD Diff | Prop Passes / Busts |
|---|---:|---:|---:|---:|---:|---:|---:|
| `L15_NO_FAV_010` | 25 (-$8409.60) | 63 (+$9946.00) | 189.42m | $-2252.70 | $+476.90 | $-39.65 | 0 / 5 |
| `L15_NO_FAV_025` | 84 (-$18618.30) | 117 (+$16794.00) | 161.73m | $-198.25 | $-3580.30 | $+236.00 | 0 / 6 |
| `L15_UNDERWATER` | 81 (-$13703.70) | 155 (+$14485.50) | 107.37m | $-1096.80 | $-425.10 | $+120.00 | 1 / 6 |
| `L30_NO_FAV_010` | 13 (-$5255.60) | 35 (+$6125.00) | 226.17m | $-1173.90 | $-1233.60 | $+120.00 | 1 / 7 |
| `L30_NO_FAV_025` | 44 (-$14417.05) | 69 (+$11259.00) | 201.87m | $+240.70 | $-4905.55 | $+450.50 | 0 / 7 |
| `L30_UNDERWATER` | 57 (-$11375.30) | 108 (+$11007.50) | 115.33m | $-207.75 | $-3091.30 | $+90.50 | 0 / 6 |
| `L60_NO_FAV_010` | 5 (-$2046.10) | 26 (+$4500.50) | 260.06m | $-2082.90 | $+2379.40 | $+120.00 | 1 / 6 |
| `L60_NO_FAV_025` | 18 (-$9069.85) | 45 (+$7867.00) | 234.36m | $-689.00 | $-2192.35 | $+210.50 | 0 / 6 |
| `L60_UNDERWATER` | 23 (-$7214.10) | 82 (+$8419.50) | 153.5m | $-1275.15 | $+1531.90 | $-7.50 | 2 / 6 |
| `L120_NO_FAV_010` | 3 (-$1303.60) | 13 (+$3129.00) | 363.96m | $-775.90 | $+2123.60 | $+0.00 | 2 / 7 |
| `L120_NO_FAV_025` | 9 (-$7243.10) | 26 (+$4927.50) | 307.08m | $-298.20 | $-3974.10 | $+0.00 | 0 / 7 |
| `L120_UNDERWATER` | 15 (-$6029.00) | 43 (+$4780.00) | 193.63m | $-47.60 | $-3250.80 | $+38.35 | 1 / 8 |
| `RTH_H1_PICK` | 8 (-$1843.00) | 34 (+$2237.00) | 82.04m | $-1680.00 | $-135.50 | $-46.00 | 2 / 8 |
| `GLX_H1_PICK` | 42 (-$13605.30) | 66 (+$11882.50) | 236.02m | $-167.00 | $-2194.30 | $+77.50 | 0 / 5 |
