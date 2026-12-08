# Gold and crude oil: stage I3, heavy one-second delta from ticks (2011-03-01..2018-12-31, DISCOVERY)

Look `1064`. Described only, zero counted tests. Heavy seconds defined from 2012-01-01 (GC) and 2013-01-01 (CL); plain per-event means and halves.

## GC

### Parity & Context (I3c)

```json
{
  "parity": {
    "sessions_read": 1754,
    "sessions_ge_99pct": 1754,
    "share_sessions_ge_99pct": 1.0,
    "minutes_agree": 2420520,
    "minutes_total": 2420520,
    "share_minutes_agree": 1.0
  },
  "i3c": {
    "touches_total": 6370,
    "touches_with_heavy_rot_reading": 5513,
    "touches_with_heavy_60_reading": 5636,
    "touches_ge1_heavy_rot": 5504,
    "touches_ge1_heavy_60": 5021,
    "n_heavy_rot_quartiles": [
      18.0,
      32.0,
      53.0
    ],
    "heavy_rot_vol_share_quartiles": [
      0.12372873828662788,
      0.16390765347784128,
      0.21024089507934696
    ]
  }
}
```

### Heavy Threshold Quartiles by Year (|nd| contracts)

| year | sessions | p25 | p50 | p75 |
|---|---|---|---|---|
| 2012 | 248 | 36 | 40 | 43.3 |
| 2013 | 248 | 35 | 36 | 41 |
| 2014 | 245 | 37 | 40 | 41 |
| 2015 | 247 | 37 | 40 | 41 |
| 2016 | 249 | 38 | 40 | 43 |
| 2017 | 247 | 43 | 45 | 49 |
| 2018 | 250 | 44 | 46 | 48 |

### I3a: Outcomes by Heavy Delta Thirds (raw USD, plain top minus bottom)

| feature | kind_group | outcome | third | events | dates | mean_usd | share_pos | ci90_lo | ci90_hi | h1_usd | h2_usd | mean_adr |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| heavy_rot | all | rej_15 | top | 1849 | 983 | 0.333 | 0.549 | -0.00623 | 2.79 | 0.663 | 0.091 | 0.00189 |
| heavy_rot | all | rej_15 | mid | 1763 | 1048 | -0.864 | 0.529 | -2.31 | 0.16 | -0.173 | -1.4 | -0.00498 |
| heavy_rot | all | rej_15 | bot | 1861 | 1055 | -0.959 | 0.529 | -2.36 | 0.33 | -1.48 | -0.576 | -0.00478 |
| heavy_rot | all | rej_15 | top_minus_bot_plain |  |  | 1.29 |  |  |  | 2.14 | 0.667 |  |
| heavy_rot | all | rej_30 | top | 1849 | 983 | 0.346 | 0.551 | 0.494 | 3.7 | 0.696 | 0.0882 | 0.00161 |
| heavy_rot | all | rej_30 | mid | 1763 | 1048 | -0.5 | 0.526 | -2.75 | 0.489 | 0.441 | -1.23 | -0.00418 |
| heavy_rot | all | rej_30 | bot | 1861 | 1055 | -1.07 | 0.525 | -2.65 | 0.608 | -1.09 | -1.05 | -0.00613 |
| heavy_rot | all | rej_30 | top_minus_bot_plain |  |  | 1.41 |  |  |  | 1.79 | 1.13 |  |
| heavy_rot | all | rej_60 | top | 1849 | 983 | -0.708 | 0.532 | -0.36 | 3.85 | -0.649 | -0.752 | -0.00328 |
| heavy_rot | all | rej_60 | mid | 1763 | 1048 | -0.333 | 0.535 | -3.19 | 1.22 | 0.0404 | -0.621 | -0.00247 |
| heavy_rot | all | rej_60 | bot | 1861 | 1055 | -1.92 | 0.528 | -3.36 | 0.806 | -1.73 | -2.06 | -0.0105 |
| heavy_rot | all | rej_60 | top_minus_bot_plain |  |  | 1.21 |  |  |  | 1.08 | 1.3 |  |
| heavy_rot | all | brk_15 | top | 1537 | 887 | -0.395 | 0.409 | -3.6 | -0.635 | -0.641 | -0.216 | -0.00228 |
| heavy_rot | all | brk_15 | mid | 1399 | 908 | 1.58 | 0.458 | 0.195 | 2.91 | 1.47 | 1.66 | 0.00865 |
| heavy_rot | all | brk_15 | bot | 1432 | 919 | 1.51 | 0.435 | -0.298 | 2.64 | 2.02 | 1.13 | 0.00762 |
| heavy_rot | all | brk_15 | top_minus_bot_plain |  |  | -1.91 |  |  |  | -2.66 | -1.34 |  |
| heavy_rot | all | brk_30 | top | 1537 | 887 | -0.421 | 0.435 | -4.39 | -0.671 | -0.437 | -0.409 | -0.00265 |
| heavy_rot | all | brk_30 | mid | 1399 | 908 | 1.78 | 0.456 | 0.295 | 3.99 | 1.57 | 1.95 | 0.0104 |
| heavy_rot | all | brk_30 | bot | 1432 | 919 | 1.64 | 0.452 | -0.601 | 2.88 | 1.17 | 2 | 0.00978 |
| heavy_rot | all | brk_30 | top_minus_bot_plain |  |  | -2.06 |  |  |  | -1.6 | -2.41 |  |
| heavy_rot | all | brk_60 | top | 1537 | 887 | 0.234 | 0.448 | -4.97 | -0.0426 | 0.981 | -0.309 | 0.000881 |
| heavy_rot | all | brk_60 | mid | 1399 | 908 | 0.827 | 0.452 | -1.56 | 3.3 | 1.81 | 0.0864 | 0.00292 |
| heavy_rot | all | brk_60 | bot | 1432 | 919 | 2.79 | 0.474 | -0.874 | 3.82 | 3.37 | 2.36 | 0.0142 |
| heavy_rot | all | brk_60 | top_minus_bot_plain |  |  | -2.56 |  |  |  | -2.39 | -2.66 |  |
| heavy_rot | prior_day | rej_15 | top | 661 | 541 | -0.522 | 0.53 | -1.36 | 3.22 | 0.946 | -1.59 | -0.00312 |
| heavy_rot | prior_day | rej_15 | mid | 522 | 455 | 0.51 | 0.542 | -1.25 | 2.56 | 2.17 | -0.798 | 0.00295 |
| heavy_rot | prior_day | rej_15 | bot | 608 | 534 | -1.44 | 0.518 | -3.69 | 0.527 | -2.7 | -0.449 | -0.00636 |
| heavy_rot | prior_day | rej_15 | top_minus_bot_plain |  |  | 0.916 |  |  |  | 3.65 | -1.15 |  |
| heavy_rot | prior_day | rej_30 | top | 661 | 541 | -1.2 | 0.539 | -1.64 | 3.44 | -1.16 | -1.23 | -0.00627 |
| heavy_rot | prior_day | rej_30 | mid | 522 | 455 | 1.6 | 0.548 | -0.888 | 4.26 | 3.62 | 0.0137 | 0.00591 |
| heavy_rot | prior_day | rej_30 | bot | 608 | 534 | -2.49 | 0.516 | -5.15 | -0.299 | -3.32 | -1.84 | -0.0122 |
| heavy_rot | prior_day | rej_30 | top_minus_bot_plain |  |  | 1.29 |  |  |  | 2.16 | 0.612 |  |
| heavy_rot | prior_day | rej_60 | top | 661 | 541 | -2.32 | 0.528 | -3.82 | 3.02 | -2.32 | -2.32 | -0.0106 |
| heavy_rot | prior_day | rej_60 | mid | 522 | 455 | 4.34 | 0.546 | 1.18 | 7.9 | 8.64 | 0.945 | 0.0191 |
| heavy_rot | prior_day | rej_60 | bot | 608 | 534 | -3.27 | 0.51 | -5.64 | 0.592 | -2.53 | -3.84 | -0.0166 |
| heavy_rot | prior_day | rej_60 | top_minus_bot_plain |  |  | 0.95 |  |  |  | 0.217 | 1.53 |  |
| heavy_rot | prior_day | brk_15 | top | 550 | 460 | 0.565 | 0.418 | -3.67 | 1.78 | -0.153 | 1.1 | 0.00245 |
| heavy_rot | prior_day | brk_15 | mid | 410 | 366 | -0.122 | 0.454 | -2.59 | 1.33 | -0.698 | 0.325 | -0.00123 |
| heavy_rot | prior_day | brk_15 | bot | 467 | 424 | 2.94 | 0.473 | 0.653 | 5.5 | 4.38 | 1.82 | 0.0144 |
| heavy_rot | prior_day | brk_15 | top_minus_bot_plain |  |  | -2.38 |  |  |  | -4.53 | -0.723 |  |
| heavy_rot | prior_day | brk_30 | top | 550 | 460 | 0.687 | 0.442 | -4.2 | 1.75 | 1.17 | 0.33 | 0.00247 |
| heavy_rot | prior_day | brk_30 | mid | 410 | 366 | -0.534 | 0.441 | -3.83 | 1.88 | -1.59 | 0.286 | 3.48e-05 |
| heavy_rot | prior_day | brk_30 | bot | 467 | 424 | 3.65 | 0.493 | 0.933 | 6.59 | 3.93 | 3.43 | 0.0187 |
| heavy_rot | prior_day | brk_30 | top_minus_bot_plain |  |  | -2.96 |  |  |  | -2.76 | -3.1 |  |
| heavy_rot | prior_day | brk_60 | top | 550 | 460 | 1.45 | 0.449 | -4.31 | 3.46 | 1.82 | 1.17 | 0.00612 |
| heavy_rot | prior_day | brk_60 | mid | 410 | 366 | -4.22 | 0.441 | -9.14 | -1.23 | -5.32 | -3.37 | -0.0225 |
| heavy_rot | prior_day | brk_60 | bot | 467 | 424 | 4.88 | 0.505 | 0.652 | 8.53 | 6.02 | 3.99 | 0.0233 |
| heavy_rot | prior_day | brk_60 | top_minus_bot_plain |  |  | -3.43 |  |  |  | -4.2 | -2.82 |  |
| heavy_rot | overnight | rej_15 | top | 686 | 645 | 0.844 | 0.552 | -1.6 | 2.79 | 1.43 | 0.374 | 0.00326 |
| heavy_rot | overnight | rej_15 | mid | 557 | 536 | -0.474 | 0.542 | -2.37 | 1.4 | 1.55 | -1.99 | -0.00358 |
| heavy_rot | overnight | rej_15 | bot | 374 | 367 | -1.59 | 0.548 | -4.46 | 0.707 | -2.68 | -0.856 | -0.00763 |
| heavy_rot | overnight | rej_15 | top_minus_bot_plain |  |  | 2.43 |  |  |  | 4.1 | 1.23 |  |
| heavy_rot | overnight | rej_30 | top | 686 | 645 | 0.748 | 0.554 | -2.2 | 2.87 | 1.11 | 0.455 | 0.00305 |
| heavy_rot | overnight | rej_30 | mid | 557 | 536 | 0.133 | 0.535 | -2.31 | 2.37 | 2.56 | -1.69 | -0.00125 |
| heavy_rot | overnight | rej_30 | bot | 374 | 367 | -1.65 | 0.529 | -4.94 | 0.942 | -1.91 | -1.47 | -0.00926 |
| heavy_rot | overnight | rej_30 | top_minus_bot_plain |  |  | 2.39 |  |  |  | 3.02 | 1.93 |  |
| heavy_rot | overnight | rej_60 | top | 686 | 645 | -0.538 | 0.528 | -4.34 | 1.93 | -1.13 | -0.0606 | -0.00287 |
| heavy_rot | overnight | rej_60 | mid | 557 | 536 | 0.813 | 0.558 | -2.69 | 3.33 | 2.79 | -0.673 | 0.00413 |
| heavy_rot | overnight | rej_60 | bot | 374 | 367 | -2.39 | 0.524 | -6.63 | 0.781 | -4.3 | -1.09 | -0.0118 |
| heavy_rot | overnight | rej_60 | top_minus_bot_plain |  |  | 1.85 |  |  |  | 3.17 | 1.03 |  |
| heavy_rot | overnight | brk_15 | top | 560 | 539 | -0.97 | 0.416 | -3.04 | 1.57 | -1.69 | -0.42 | -0.00357 |
| heavy_rot | overnight | brk_15 | mid | 411 | 403 | 2.72 | 0.448 | 0.316 | 4.92 | 0.713 | 4.09 | 0.0157 |
| heavy_rot | overnight | brk_15 | bot | 279 | 278 | 2.17 | 0.423 | -0.947 | 5.49 | 6.22 | -0.386 | 0.00926 |
| heavy_rot | overnight | brk_15 | top_minus_bot_plain |  |  | -3.14 |  |  |  | -7.91 | -0.0335 |  |
| heavy_rot | overnight | brk_30 | top | 560 | 539 | -0.559 | 0.438 | -3.08 | 2.67 | -0.14 | -0.88 | -0.0025 |
| heavy_rot | overnight | brk_30 | mid | 411 | 403 | 2.53 | 0.45 | -0.131 | 5.29 | 0.0897 | 4.2 | 0.0142 |
| heavy_rot | overnight | brk_30 | bot | 279 | 278 | 2.47 | 0.427 | -1.31 | 6.43 | 5.8 | 0.374 | 0.0116 |
| heavy_rot | overnight | brk_30 | top_minus_bot_plain |  |  | -3.03 |  |  |  | -5.94 | -1.25 |  |
| heavy_rot | overnight | brk_60 | top | 560 | 539 | 0.0875 | 0.45 | -2.8 | 4.34 | 2.54 | -1.79 | -5.91e-05 |
| heavy_rot | overnight | brk_60 | mid | 411 | 403 | 0.725 | 0.433 | -2.59 | 4.63 | -1.63 | 2.34 | 0.00214 |
| heavy_rot | overnight | brk_60 | bot | 279 | 278 | 3.76 | 0.48 | -0.795 | 8.55 | 12 | -1.43 | 0.016 |
| heavy_rot | overnight | brk_60 | top_minus_bot_plain |  |  | -3.67 |  |  |  | -9.44 | -0.362 |  |
| heavy_rot | first_hour | rej_15 | top | 502 | 479 | 0.761 | 0.572 | -1.27 | 2.11 | -0.919 | 1.86 | 0.0066 |
| heavy_rot | first_hour | rej_15 | mid | 684 | 638 | -2.23 | 0.507 | -4.06 | -0.977 | -3.35 | -1.36 | -0.0122 |
| heavy_rot | first_hour | rej_15 | bot | 879 | 787 | -0.359 | 0.528 | -2.03 | 0.53 | -0.118 | -0.538 | -0.00246 |
| heavy_rot | first_hour | rej_15 | top_minus_bot_plain |  |  | 1.12 |  |  |  | -0.801 | 2.39 |  |
| heavy_rot | first_hour | rej_30 | top | 502 | 479 | 1.83 | 0.562 | -1.42 | 3.14 | 2.67 | 1.29 | 0.01 |
| heavy_rot | first_hour | rej_30 | mid | 684 | 638 | -2.62 | 0.501 | -5.32 | -1.3 | -3.7 | -1.78 | -0.0143 |
| heavy_rot | first_hour | rej_30 | bot | 879 | 787 | 0.167 | 0.529 | -2.2 | 1.21 | 0.828 | -0.32 | -0.000596 |
| heavy_rot | first_hour | rej_30 | top_minus_bot_plain |  |  | 1.67 |  |  |  | 1.84 | 1.61 |  |
| heavy_rot | first_hour | rej_60 | top | 502 | 479 | 1.18 | 0.544 | -3.53 | 2.79 | 2.44 | 0.352 | 0.00586 |
| heavy_rot | first_hour | rej_60 | mid | 684 | 638 | -4.83 | 0.507 | -8.86 | -2.91 | -8.77 | -1.77 | -0.0243 |
| heavy_rot | first_hour | rej_60 | bot | 879 | 787 | -0.78 | 0.542 | -4.39 | 0.071 | -0.107 | -1.28 | -0.0058 |
| heavy_rot | first_hour | rej_60 | top_minus_bot_plain |  |  | 1.96 |  |  |  | 2.55 | 1.63 |  |
| heavy_rot | first_hour | brk_15 | top | 427 | 415 | -0.878 | 0.389 | -2.7 | 0.972 | 0.183 | -1.57 | -0.00667 |
| heavy_rot | first_hour | brk_15 | mid | 578 | 552 | 1.98 | 0.469 | 0.562 | 3.99 | 3.49 | 0.783 | 0.0106 |
| heavy_rot | first_hour | brk_15 | bot | 686 | 648 | 0.267 | 0.414 | -1 | 1.82 | -1.09 | 1.33 | 0.00236 |
| heavy_rot | first_hour | brk_15 | top_minus_bot_plain |  |  | -1.14 |  |  |  | 1.27 | -2.9 |  |
| heavy_rot | first_hour | brk_30 | top | 427 | 415 | -1.67 | 0.424 | -3.6 | 1.26 | -3.09 | -0.733 | -0.00944 |
| heavy_rot | first_hour | brk_30 | mid | 578 | 552 | 2.9 | 0.471 | 1.08 | 5.7 | 4.76 | 1.43 | 0.015 |
| heavy_rot | first_hour | brk_30 | bot | 686 | 648 | -0.0642 | 0.434 | -1.42 | 2.3 | -2.38 | 1.74 | 0.00294 |
| heavy_rot | first_hour | brk_30 | top_minus_bot_plain |  |  | -1.6 |  |  |  | -0.719 | -2.48 |  |
| heavy_rot | first_hour | brk_60 | top | 427 | 415 | -1.14 | 0.443 | -3.66 | 3.06 | -2.43 | -0.291 | -0.00464 |
| heavy_rot | first_hour | brk_60 | mid | 578 | 552 | 4.48 | 0.474 | 2.36 | 8.63 | 9.07 | 0.858 | 0.0215 |
| heavy_rot | first_hour | brk_60 | bot | 686 | 648 | 0.975 | 0.45 | -0.74 | 4.09 | -1.52 | 2.92 | 0.00717 |
| heavy_rot | first_hour | brk_60 | top_minus_bot_plain |  |  | -2.11 |  |  |  | -0.908 | -3.22 |  |
| heavy_60 | all | rej_15 | top | 1871 | 1119 | -0.323 | 0.532 | -1.67 | 0.647 | 2.23 | -2.18 | -0.00495 |
| heavy_60 | all | rej_15 | mid | 1798 | 1081 | -0.14 | 0.539 | -1.54 | 0.965 | -0.617 | 0.223 | 1.43e-05 |
| heavy_60 | all | rej_15 | bot | 1926 | 1209 | -0.894 | 0.529 | -2.31 | 0.0242 | -2.45 | 0.269 | -0.00254 |
| heavy_60 | all | rej_15 | top_minus_bot_plain |  |  | 0.57 |  |  |  | 4.68 | -2.45 |  |
| heavy_60 | all | rej_30 | top | 1871 | 1119 | 0.102 | 0.533 | -1.42 | 1.67 | 2.37 | -1.55 | -0.00252 |
| heavy_60 | all | rej_30 | mid | 1798 | 1081 | 0.0545 | 0.535 | -2.37 | 0.954 | 0.272 | -0.111 | 0.000478 |
| heavy_60 | all | rej_30 | bot | 1926 | 1209 | -0.873 | 0.533 | -2.67 | 0.259 | -1.86 | -0.135 | -0.00441 |
| heavy_60 | all | rej_30 | top_minus_bot_plain |  |  | 0.975 |  |  |  | 4.23 | -1.42 |  |
| heavy_60 | all | rej_60 | top | 1871 | 1119 | -0.0791 | 0.537 | -1.97 | 1.82 | 2.5 | -1.96 | -0.00503 |
| heavy_60 | all | rej_60 | mid | 1798 | 1081 | -1.14 | 0.525 | -3.74 | 0.678 | -3.01 | 0.273 | -0.00245 |
| heavy_60 | all | rej_60 | bot | 1926 | 1209 | -1.14 | 0.529 | -3.99 | -0.383 | -1.35 | -0.992 | -0.00629 |
| heavy_60 | all | rej_60 | top_minus_bot_plain |  |  | 1.06 |  |  |  | 3.85 | -0.967 |  |
| heavy_60 | all | brk_15 | top | 1604 | 1029 | 0.458 | 0.43 | -1.42 | 1.02 | -2.04 | 2.3 | 0.00502 |
| heavy_60 | all | brk_15 | mid | 1427 | 930 | 0.584 | 0.434 | -1.46 | 1.61 | 1.96 | -0.435 | 0.00237 |
| heavy_60 | all | brk_15 | bot | 1434 | 1009 | 1.56 | 0.442 | 0.0456 | 2.76 | 3.22 | 0.317 | 0.00584 |
| heavy_60 | all | brk_15 | top_minus_bot_plain |  |  | -1.1 |  |  |  | -5.26 | 1.98 |  |
| heavy_60 | all | brk_30 | top | 1604 | 1029 | 0.142 | 0.452 | -1.93 | 1.08 | -2.61 | 2.17 | 0.00372 |
| heavy_60 | all | brk_30 | mid | 1427 | 930 | 0.553 | 0.451 | -1.41 | 2.47 | 1.65 | -0.257 | 0.00224 |
| heavy_60 | all | brk_30 | bot | 1434 | 1009 | 1.72 | 0.437 | 0.0246 | 3.26 | 2.77 | 0.933 | 0.00824 |
| heavy_60 | all | brk_30 | top_minus_bot_plain |  |  | -1.58 |  |  |  | -5.37 | 1.24 |  |
| heavy_60 | all | brk_60 | top | 1604 | 1029 | 0.0443 | 0.455 | -2.49 | 1.4 | -2 | 1.55 | 0.00361 |
| heavy_60 | all | brk_60 | mid | 1427 | 930 | 1.56 | 0.467 | -0.932 | 3.7 | 5.28 | -1.18 | 0.0032 |
| heavy_60 | all | brk_60 | bot | 1434 | 1009 | 1.62 | 0.456 | 0.303 | 4.48 | 2.89 | 0.676 | 0.00792 |
| heavy_60 | all | brk_60 | top_minus_bot_plain |  |  | -1.58 |  |  |  | -4.88 | 0.874 |  |
| heavy_60 | prior_day | rej_15 | top | 605 | 526 | -0.0413 | 0.542 | -2.22 | 1.86 | 4.22 | -2.96 | -0.00497 |
| heavy_60 | prior_day | rej_15 | mid | 589 | 515 | 0.0119 | 0.514 | -1.54 | 2.54 | -0.0429 | 0.054 | 0.00235 |
| heavy_60 | prior_day | rej_15 | bot | 679 | 612 | -1.75 | 0.513 | -4.02 | 0.0486 | -3.4 | -0.419 | -0.00739 |
| heavy_60 | prior_day | rej_15 | top_minus_bot_plain |  |  | 1.71 |  |  |  | 7.62 | -2.54 |  |
| heavy_60 | prior_day | rej_30 | top | 605 | 526 | 0.127 | 0.552 | -1.77 | 2.82 | 2.88 | -1.76 | -0.00325 |
| heavy_60 | prior_day | rej_30 | mid | 589 | 515 | 0.618 | 0.54 | -2.03 | 3.24 | 1.37 | 0.042 | 0.00502 |
| heavy_60 | prior_day | rej_30 | bot | 679 | 612 | -2.74 | 0.505 | -5.1 | -0.554 | -4.17 | -1.58 | -0.0154 |
| heavy_60 | prior_day | rej_30 | top_minus_bot_plain |  |  | 2.87 |  |  |  | 7.05 | -0.179 |  |
| heavy_60 | prior_day | rej_60 | top | 605 | 526 | -0.0396 | 0.532 | -2.92 | 3.19 | 3.34 | -2.36 | -0.00569 |
| heavy_60 | prior_day | rej_60 | mid | 589 | 515 | 0.129 | 0.53 | -4.4 | 2.88 | 0.0625 | 0.18 | 0.00476 |
| heavy_60 | prior_day | rej_60 | bot | 679 | 612 | -1.74 | 0.507 | -4.98 | 0.866 | -0.322 | -2.9 | -0.011 |
| heavy_60 | prior_day | rej_60 | top_minus_bot_plain |  |  | 1.7 |  |  |  | 3.66 | 0.539 |  |
| heavy_60 | prior_day | brk_15 | top | 504 | 449 | 0.23 | 0.423 | -2.38 | 2.13 | -2.99 | 2.53 | 0.00468 |
| heavy_60 | prior_day | brk_15 | mid | 465 | 412 | 0.557 | 0.452 | -1.8 | 2.98 | 0.886 | 0.304 | 0.00109 |
| heavy_60 | prior_day | brk_15 | bot | 522 | 484 | 3.22 | 0.477 | 0.781 | 5.59 | 5.65 | 1.28 | 0.0141 |
| heavy_60 | prior_day | brk_15 | top_minus_bot_plain |  |  | -2.99 |  |  |  | -8.63 | 1.25 |  |
| heavy_60 | prior_day | brk_30 | top | 504 | 449 | 0.329 | 0.456 | -2.7 | 2.29 | -2.27 | 2.19 | 0.00569 |
| heavy_60 | prior_day | brk_30 | mid | 465 | 412 | -0.751 | 0.449 | -3.35 | 3.44 | -0.965 | -0.586 | -0.00579 |
| heavy_60 | prior_day | brk_30 | bot | 522 | 484 | 4.18 | 0.473 | 1.52 | 6.9 | 5.96 | 2.75 | 0.0218 |
| heavy_60 | prior_day | brk_30 | top_minus_bot_plain |  |  | -3.85 |  |  |  | -8.23 | -0.565 |  |
| heavy_60 | prior_day | brk_60 | top | 504 | 449 | -0.0179 | 0.474 | -3.93 | 2.6 | -2.61 | 1.84 | 0.0043 |
| heavy_60 | prior_day | brk_60 | mid | 465 | 412 | -0.206 | 0.462 | -2.89 | 6.59 | 1.13 | -1.23 | -0.00711 |
| heavy_60 | prior_day | brk_60 | bot | 522 | 484 | 3.01 | 0.475 | -0.158 | 6.5 | 5.14 | 1.31 | 0.0145 |
| heavy_60 | prior_day | brk_60 | top_minus_bot_plain |  |  | -3.03 |  |  |  | -7.75 | 0.53 |  |
| heavy_60 | overnight | rej_15 | top | 599 | 570 | -0.04 | 0.536 | -2.4 | 1.73 | 3.87 | -2.77 | -0.00588 |
| heavy_60 | overnight | rej_15 | mid | 601 | 570 | -1.06 | 0.551 | -3.93 | 0.475 | -1.47 | -0.759 | -0.00504 |
| heavy_60 | overnight | rej_15 | bot | 451 | 436 | 1.39 | 0.559 | -1.53 | 3.74 | -0.391 | 2.97 | 0.012 |
| heavy_60 | overnight | rej_15 | top_minus_bot_plain |  |  | -1.43 |  |  |  | 4.27 | -5.73 |  |
| heavy_60 | overnight | rej_30 | top | 599 | 570 | -0.11 | 0.533 | -3.12 | 1.64 | 2.91 | -2.21 | -0.00564 |
| heavy_60 | overnight | rej_30 | mid | 601 | 570 | -0.111 | 0.541 | -3.52 | 1.58 | 1.06 | -0.963 | -0.00186 |
| heavy_60 | overnight | rej_30 | bot | 451 | 436 | 1.44 | 0.559 | -2.09 | 4.15 | 0.0991 | 2.62 | 0.012 |
| heavy_60 | overnight | rej_30 | top_minus_bot_plain |  |  | -1.55 |  |  |  | 2.81 | -4.84 |  |
| heavy_60 | overnight | rej_60 | top | 599 | 570 | -0.19 | 0.543 | -3.94 | 1.91 | 2.52 | -2.08 | -0.00805 |
| heavy_60 | overnight | rej_60 | mid | 601 | 570 | -0.291 | 0.527 | -4.91 | 1.77 | -0.881 | 0.138 | 0.00245 |
| heavy_60 | overnight | rej_60 | bot | 451 | 436 | 0.368 | 0.548 | -3.94 | 3.36 | -2.13 | 2.58 | 0.0064 |
| heavy_60 | overnight | rej_60 | top_minus_bot_plain |  |  | -0.558 |  |  |  | 4.65 | -4.66 |  |
| heavy_60 | overnight | brk_15 | top | 509 | 493 | 0.635 | 0.428 | -1.7 | 2.85 | -3.62 | 3.52 | 0.00872 |
| heavy_60 | overnight | brk_15 | mid | 462 | 443 | 1.64 | 0.442 | -0.413 | 4.68 | 3.71 | 0.25 | 0.00806 |
| heavy_60 | overnight | brk_15 | bot | 306 | 301 | -0.471 | 0.412 | -3.6 | 2.72 | 2.73 | -3.14 | -0.0084 |
| heavy_60 | overnight | brk_15 | top_minus_bot_plain |  |  | 1.11 |  |  |  | -6.35 | 6.66 |  |
| heavy_60 | overnight | brk_30 | top | 509 | 493 | 0.798 | 0.446 | -1.55 | 3.42 | -3.31 | 3.59 | 0.00876 |
| heavy_60 | overnight | brk_30 | mid | 462 | 443 | 0.703 | 0.459 | -1.44 | 4.51 | 1.46 | 0.196 | 0.00375 |
| heavy_60 | overnight | brk_30 | bot | 306 | 301 | 0.248 | 0.386 | -3.33 | 4.06 | 4.82 | -3.56 | -0.00601 |
| heavy_60 | overnight | brk_30 | top_minus_bot_plain |  |  | 0.549 |  |  |  | -8.13 | 7.15 |  |
| heavy_60 | overnight | brk_60 | top | 509 | 493 | 0.605 | 0.456 | -2.3 | 4.03 | -1.39 | 1.96 | 0.00907 |
| heavy_60 | overnight | brk_60 | mid | 462 | 443 | 0.898 | 0.459 | -1.85 | 6.05 | 5.34 | -2.1 | -0.0028 |
| heavy_60 | overnight | brk_60 | bot | 306 | 301 | -0.229 | 0.425 | -4.57 | 5.44 | 4.4 | -4.08 | -0.00608 |
| heavy_60 | overnight | brk_60 | top_minus_bot_plain |  |  | 0.834 |  |  |  | -5.78 | 6.04 |  |
| heavy_60 | first_hour | rej_15 | top | 667 | 620 | -0.834 | 0.52 | -2.7 | 0.201 | -0.784 | -0.873 | -0.00409 |
| heavy_60 | first_hour | rej_15 | mid | 608 | 561 | 0.622 | 0.553 | -1.37 | 2.15 | -0.36 | 1.39 | 0.00275 |
| heavy_60 | first_hour | rej_15 | bot | 796 | 728 | -1.45 | 0.526 | -3.34 | -0.461 | -2.93 | -0.523 | -0.00666 |
| heavy_60 | first_hour | rej_15 | top_minus_bot_plain |  |  | 0.619 |  |  |  | 2.14 | -0.351 |  |
| heavy_60 | first_hour | rej_30 | top | 667 | 620 | 0.27 | 0.516 | -2.35 | 1.6 | 1.51 | -0.72 | 0.000961 |
| heavy_60 | first_hour | rej_30 | mid | 608 | 561 | -0.327 | 0.525 | -3.12 | 1.03 | -1.52 | 0.61 | -0.00161 |
| heavy_60 | first_hour | rej_30 | bot | 796 | 728 | -0.589 | 0.541 | -3.31 | 0.375 | -0.925 | -0.377 | -0.00431 |
| heavy_60 | first_hour | rej_30 | top_minus_bot_plain |  |  | 0.859 |  |  |  | 2.44 | -0.343 |  |
| heavy_60 | first_hour | rej_60 | top | 667 | 620 | -0.015 | 0.537 | -3.77 | 1.73 | 1.79 | -1.46 | -0.00171 |
| heavy_60 | first_hour | rej_60 | mid | 608 | 561 | -3.22 | 0.518 | -7.7 | -1.64 | -7.98 | 0.501 | -0.0143 |
| heavy_60 | first_hour | rej_60 | bot | 796 | 728 | -1.49 | 0.536 | -4.98 | -0.296 | -1.82 | -1.28 | -0.00948 |
| heavy_60 | first_hour | rej_60 | top_minus_bot_plain |  |  | 1.47 |  |  |  | 3.61 | -0.18 |  |
| heavy_60 | first_hour | brk_15 | top | 591 | 558 | 0.501 | 0.437 | -0.756 | 2.49 | -0.0566 | 0.954 | 0.00211 |
| heavy_60 | first_hour | brk_15 | mid | 500 | 470 | -0.37 | 0.41 | -1.96 | 1.73 | 1.47 | -1.79 | -0.0017 |
| heavy_60 | first_hour | brk_15 | bot | 606 | 582 | 1.16 | 0.427 | -0.248 | 2.98 | 1.19 | 1.14 | 0.00594 |
| heavy_60 | first_hour | brk_15 | top_minus_bot_plain |  |  | -0.659 |  |  |  | -1.25 | -0.186 |  |
| heavy_60 | first_hour | brk_30 | top | 591 | 558 | -0.584 | 0.453 | -2.1 | 2.29 | -2.33 | 0.834 | -0.0023 |
| heavy_60 | first_hour | brk_30 | mid | 500 | 470 | 1.63 | 0.446 | -0.232 | 4.81 | 4.24 | -0.394 | 0.00831 |
| heavy_60 | first_hour | brk_30 | bot | 606 | 582 | 0.34 | 0.432 | -1.55 | 2.79 | -1.46 | 1.55 | 0.00377 |
| heavy_60 | first_hour | brk_30 | top_minus_bot_plain |  |  | -0.924 |  |  |  | -0.867 | -0.711 |  |
| heavy_60 | first_hour | brk_60 | top | 591 | 558 | -0.386 | 0.438 | -2.33 | 3.47 | -1.98 | 0.908 | -0.00168 |
| heavy_60 | first_hour | brk_60 | mid | 500 | 470 | 3.82 | 0.478 | 1.47 | 8.73 | 9.08 | -0.241 | 0.0183 |
| heavy_60 | first_hour | brk_60 | bot | 606 | 582 | 1.36 | 0.455 | -0.912 | 4.58 | -0.128 | 2.36 | 0.00932 |
| heavy_60 | first_hour | brk_60 | top_minus_bot_plain |  |  | -1.75 |  |  |  | -1.85 | -1.45 |  |

### I3b: Outcomes by Heavy Delta Sign Split (pooled, raw USD)

| feature | sign | outcome | events | dates | mean_usd | share_pos | ci90_lo | ci90_hi | h1_usd | h2_usd | mean_adr |
|---|---|---|---|---|---|---|---|---|---|---|---|
| heavy_rot | with | rej_15 | 5161 | 1706 | -0.285 | 0.537 | -0.828 | 0.787 | 0.148 | -0.614 | -0.00179 |
| heavy_rot | none | rej_15 | 10 | 10 | -5.7 | 0.4 | -13.8 | 1.7 | -7.4 | -4 | -0.0381 |
| heavy_rot | against | rej_15 | 342 | 267 | -2.47 | 0.52 | -5.83 | -0.236 | -5.08 | -0.451 | -0.0105 |
| heavy_rot | with | rej_30 | 5161 | 1706 | -0.0682 | 0.537 | -0.888 | 1.06 | 0.69 | -0.644 | -0.00155 |
| heavy_rot | none | rej_30 | 10 | 10 | -7.2 | 0.3 | -12.5 | -1.89 | -8.6 | -5.8 | -0.0336 |
| heavy_rot | against | rej_30 | 342 | 267 | -4.14 | 0.5 | -7.1 | 0.169 | -7.3 | -1.69 | -0.0185 |
| heavy_rot | with | rej_60 | 5161 | 1706 | -0.68 | 0.534 | -2.08 | 0.439 | -0.19 | -1.05 | -0.0042 |
| heavy_rot | none | rej_60 | 10 | 10 | -3.5 | 0.3 | -18.3 | 12.5 | 6.6 | -13.6 | -0.0306 |
| heavy_rot | against | rej_60 | 342 | 267 | -3.94 | 0.506 | -8.82 | 0.925 | -5.89 | -2.43 | -0.0187 |
| heavy_rot | with | brk_15 | 4127 | 1644 | 0.573 | 0.43 | -1.29 | 0.555 | 0.378 | 0.719 | 0.00325 |
| heavy_rot | none | brk_15 | 9 | 9 | 6.89 | 0.556 |  |  | 14.2 | 1 | 0.0395 |
| heavy_rot | against | brk_15 | 261 | 214 | 4.95 | 0.487 | 1.58 | 7.63 | 7.99 | 2.48 | 0.0215 |
| heavy_rot | with | brk_30 | 4127 | 1644 | 0.585 | 0.446 | -1.38 | 0.842 | 0.112 | 0.94 | 0.00388 |
| heavy_rot | none | brk_30 | 9 | 9 | 6.22 | 0.667 |  |  | 10.7 | 2.6 | 0.0246 |
| heavy_rot | against | brk_30 | 261 | 214 | 6.12 | 0.467 | 1.52 | 8.99 | 8.58 | 4.12 | 0.0302 |
| heavy_rot | with | brk_60 | 4127 | 1644 | 0.842 | 0.456 | -1.16 | 1.71 | 1.33 | 0.473 | 0.00394 |
| heavy_rot | none | brk_60 | 9 | 9 | 1 | 0.556 |  |  | -14.8 | 13.6 | 0.02 |
| heavy_rot | against | brk_60 | 261 | 214 | 5.99 | 0.479 | 0.478 | 11.5 | 8.77 | 3.74 | 0.0307 |
| heavy_60 | with | rej_15 | 4759 | 1672 | -0.597 | 0.535 | -1.58 | 0.0304 | -0.297 | -0.832 | -0.00339 |
| heavy_60 | none | rej_15 | 621 | 512 | 0.332 | 0.519 | -0.782 | 2.08 | -0.636 | 0.95 | 0.00101 |
| heavy_60 | against | rej_15 | 256 | 235 | 1.66 | 0.551 | -2.08 | 4.66 | 4.26 | 0.124 | 0.00969 |
| heavy_60 | with | rej_30 | 4759 | 1672 | -0.346 | 0.533 | -1.71 | 0.366 | 0.234 | -0.802 | -0.00286 |
| heavy_60 | none | rej_30 | 621 | 512 | 1.21 | 0.53 | -0.285 | 3.24 | 1.38 | 1.11 | 0.00399 |
| heavy_60 | against | rej_30 | 256 | 235 | -0.281 | 0.559 | -5.84 | 3.8 | 1.58 | -1.38 | -5.07e-05 |
| heavy_60 | with | rej_60 | 4759 | 1672 | -0.891 | 0.531 | -2.78 | -0.191 | -0.576 | -1.14 | -0.00513 |
| heavy_60 | none | rej_60 | 621 | 512 | 0.786 | 0.522 | -1.49 | 3.62 | -0.124 | 1.37 | 0.00186 |
| heavy_60 | against | rej_60 | 256 | 235 | 0.0664 | 0.543 | -5.42 | 4.18 | 4.56 | -2.58 | -0.00298 |
| heavy_60 | with | brk_15 | 3875 | 1602 | 0.986 | 0.436 | -0.703 | 0.997 | 0.954 | 1.01 | 0.00526 |
| heavy_60 | none | brk_15 | 449 | 389 | -0.374 | 0.43 | -2.06 | 1.3 | 0.922 | -1.24 | -0.00205 |
| heavy_60 | against | brk_15 | 171 | 162 | 0.316 | 0.427 | -4.09 | 5.4 | -1.64 | 1.35 | 0.000525 |
| heavy_60 | with | brk_30 | 3875 | 1602 | 0.787 | 0.448 | -0.915 | 1.25 | 0.569 | 0.956 | 0.00448 |
| heavy_60 | none | brk_30 | 449 | 389 | -0.41 | 0.441 | -2.5 | 1.78 | -1.84 | 0.546 | 0.00153 |
| heavy_60 | against | brk_30 | 171 | 162 | 2.6 | 0.45 | -3.49 | 9.06 | 2.03 | 2.89 | 0.0147 |
| heavy_60 | with | brk_60 | 3875 | 1602 | 1.12 | 0.456 | -0.718 | 2.02 | 1.91 | 0.505 | 0.00506 |
| heavy_60 | none | brk_60 | 449 | 389 | -0.795 | 0.479 | -3.69 | 2.11 | -1.16 | -0.55 | -0.000792 |
| heavy_60 | against | brk_60 | 171 | 162 | 0.556 | 0.45 | -6.06 | 8.47 | 0.627 | 0.518 | 0.00527 |

## CL

### Parity & Context (I3c)

```json
{
  "parity": {
    "sessions_read": 1448,
    "sessions_ge_99pct": 1448,
    "share_sessions_ge_99pct": 1.0,
    "minutes_agree": 1998240,
    "minutes_total": 1998240,
    "share_minutes_agree": 1.0
  },
  "i3c": {
    "touches_total": 6955,
    "touches_with_heavy_rot_reading": 5240,
    "touches_with_heavy_60_reading": 5346,
    "touches_ge1_heavy_rot": 5238,
    "touches_ge1_heavy_60": 5095,
    "n_heavy_rot_quartiles": [
      25.0,
      45.0,
      73.0
    ],
    "heavy_rot_vol_share_quartiles": [
      0.13569809212568024,
      0.16670119521143925,
      0.19943936997182338
    ]
  }
}
```

### Heavy Threshold Quartiles by Year (|nd| contracts)

| year | sessions | p25 | p50 | p75 |
|---|---|---|---|---|
| 2013 | 233 | 51 | 52 | 54 |
| 2014 | 236 | 53 | 57 | 59 |
| 2015 | 238 | 58 | 61 | 62 |
| 2016 | 241 | 73 | 76 | 85 |
| 2017 | 238 | 86 | 89 | 91 |
| 2018 | 242 | 57 | 67 | 75 |

### I3a: Outcomes by Heavy Delta Thirds (raw USD, plain top minus bottom)

| feature | kind_group | outcome | third | events | dates | mean_usd | share_pos | ci90_lo | ci90_hi | h1_usd | h2_usd | mean_adr |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| heavy_rot | all | rej_15 | top | 1761 | 870 | -0.217 | 0.519 | -0.519 | 1.74 | -0.46 | -0.102 | -0.000828 |
| heavy_rot | all | rej_15 | mid | 1624 | 934 | -0.459 | 0.509 | -0.862 | 0.931 | -0.039 | -0.653 | -0.00271 |
| heavy_rot | all | rej_15 | bot | 1815 | 948 | 0.0667 | 0.518 | -1.27 | 0.631 | 1.53 | -0.601 | 0.00215 |
| heavy_rot | all | rej_15 | top_minus_bot_plain |  |  | -0.284 |  |  |  | -1.99 | 0.499 |  |
| heavy_rot | all | rej_30 | top | 1761 | 870 | 0.873 | 0.538 | 0.578 | 3.24 | 1.21 | 0.715 | 0.00526 |
| heavy_rot | all | rej_30 | mid | 1624 | 934 | -1.36 | 0.502 | -0.989 | 1.76 | -0.037 | -1.98 | -0.00812 |
| heavy_rot | all | rej_30 | bot | 1815 | 948 | 0.15 | 0.511 | -1.68 | 0.97 | 1.4 | -0.421 | 0.00348 |
| heavy_rot | all | rej_30 | top_minus_bot_plain |  |  | 0.723 |  |  |  | -0.192 | 1.14 |  |
| heavy_rot | all | rej_60 | top | 1761 | 870 | 0.888 | 0.524 | 0.126 | 3.8 | 1.79 | 0.46 | 0.00413 |
| heavy_rot | all | rej_60 | mid | 1624 | 934 | -1.82 | 0.509 | -1.73 | 2.44 | 0.423 | -2.85 | -0.0104 |
| heavy_rot | all | rej_60 | bot | 1815 | 948 | -0.0154 | 0.506 | -2.5 | 1.35 | 0.548 | -0.273 | 0.00311 |
| heavy_rot | all | rej_60 | top_minus_bot_plain |  |  | 0.903 |  |  |  | 1.24 | 0.733 |  |
| heavy_rot | all | brk_15 | top | 1506 | 801 | 0.535 | 0.459 | -1.89 | 0.28 | 0.613 | 0.498 | 0.00335 |
| heavy_rot | all | brk_15 | mid | 1366 | 839 | 1.18 | 0.48 | -0.786 | 1.07 | 0.468 | 1.51 | 0.00658 |
| heavy_rot | all | brk_15 | bot | 1498 | 869 | -0.198 | 0.463 | -1.02 | 0.906 | -1.14 | 0.226 | -0.00295 |
| heavy_rot | all | brk_15 | top_minus_bot_plain |  |  | 0.732 |  |  |  | 1.76 | 0.271 |  |
| heavy_rot | all | brk_30 | top | 1506 | 801 | -0.877 | 0.441 | -3.8 | -1.16 | -1.12 | -0.761 | -0.0052 |
| heavy_rot | all | brk_30 | mid | 1366 | 839 | 1.65 | 0.478 | -2.24 | 0.761 | 0.177 | 2.35 | 0.00884 |
| heavy_rot | all | brk_30 | bot | 1498 | 869 | -0.621 | 0.469 | -2.09 | 0.688 | -0.866 | -0.511 | -0.00659 |
| heavy_rot | all | brk_30 | top_minus_bot_plain |  |  | -0.256 |  |  |  | -0.259 | -0.25 |  |
| heavy_rot | all | brk_60 | top | 1506 | 801 | -0.552 | 0.47 | -4.33 | -0.44 | -1.83 | 0.0458 | -0.0016 |
| heavy_rot | all | brk_60 | mid | 1366 | 839 | 1.88 | 0.483 | -2.98 | 1.4 | 0.0206 | 2.75 | 0.0104 |
| heavy_rot | all | brk_60 | bot | 1498 | 869 | -0.796 | 0.466 | -3.06 | 0.88 | -0.726 | -0.828 | -0.00698 |
| heavy_rot | all | brk_60 | top_minus_bot_plain |  |  | 0.244 |  |  |  | -1.1 | 0.874 |  |
| heavy_rot | prior_day | rej_15 | top | 603 | 479 | -0.224 | 0.529 | -0.741 | 2.49 | -0.768 | 0.0342 | -0.00134 |
| heavy_rot | prior_day | rej_15 | mid | 504 | 427 | -1.62 | 0.498 | -3.06 | 0.612 | -1.32 | -1.77 | -0.00833 |
| heavy_rot | prior_day | rej_15 | bot | 568 | 474 | 0.0352 | 0.514 | -1.35 | 1.6 | 0.933 | -0.329 | 0.00362 |
| heavy_rot | prior_day | rej_15 | top_minus_bot_plain |  |  | -0.259 |  |  |  | -1.7 | 0.363 |  |
| heavy_rot | prior_day | rej_30 | top | 603 | 479 | 0.862 | 0.544 | 0.0271 | 4.24 | 0.376 | 1.09 | 0.0056 |
| heavy_rot | prior_day | rej_30 | mid | 504 | 427 | -2.62 | 0.496 | -4.08 | 0.802 | 0.423 | -4.08 | -0.0134 |
| heavy_rot | prior_day | rej_30 | bot | 568 | 474 | 0.44 | 0.518 | -1.22 | 2.69 | 1.85 | -0.131 | 0.00743 |
| heavy_rot | prior_day | rej_30 | top_minus_bot_plain |  |  | 0.422 |  |  |  | -1.47 | 1.22 |  |
| heavy_rot | prior_day | rej_60 | top | 603 | 479 | 1.07 | 0.532 | -0.143 | 5.41 | 0.747 | 1.22 | 0.00669 |
| heavy_rot | prior_day | rej_60 | mid | 504 | 427 | -3.96 | 0.474 | -5.91 | 1.12 | -0.571 | -5.57 | -0.0201 |
| heavy_rot | prior_day | rej_60 | bot | 568 | 474 | 0.685 | 0.526 | -2.06 | 3.62 | 4.29 | -0.78 | 0.0104 |
| heavy_rot | prior_day | rej_60 | top_minus_bot_plain |  |  | 0.383 |  |  |  | -3.55 | 2 |  |
| heavy_rot | prior_day | brk_15 | top | 518 | 420 | -0.413 | 0.438 | -2.87 | 0.459 | 0.234 | -0.721 | -0.00293 |
| heavy_rot | prior_day | brk_15 | mid | 426 | 362 | 2.56 | 0.493 | 0.197 | 4.72 | 0.0662 | 3.73 | 0.0135 |
| heavy_rot | prior_day | brk_15 | bot | 477 | 412 | -0.315 | 0.453 | -2.13 | 1.03 | -1.67 | 0.199 | -0.00522 |
| heavy_rot | prior_day | brk_15 | top_minus_bot_plain |  |  | -0.0986 |  |  |  | 1.91 | -0.92 |  |
| heavy_rot | prior_day | brk_30 | top | 518 | 420 | -1.15 | 0.425 | -4.4 | 0.0161 | 0.251 | -1.81 | -0.00749 |
| heavy_rot | prior_day | brk_30 | mid | 426 | 362 | 4.67 | 0.516 | 0.726 | 6.85 | 0.346 | 6.7 | 0.0241 |
| heavy_rot | prior_day | brk_30 | bot | 477 | 412 | -1.16 | 0.451 | -3.63 | 0.731 | -1.72 | -0.945 | -0.0115 |
| heavy_rot | prior_day | brk_30 | top_minus_bot_plain |  |  | 0.0105 |  |  |  | 1.97 | -0.867 |  |
| heavy_rot | prior_day | brk_60 | top | 518 | 420 | -0.506 | 0.477 | -4.87 | 1.07 | -0.904 | -0.316 | -0.00418 |
| heavy_rot | prior_day | brk_60 | mid | 426 | 362 | 5.45 | 0.521 | 0.373 | 8.1 | 1.69 | 7.21 | 0.0284 |
| heavy_rot | prior_day | brk_60 | bot | 477 | 412 | -1.74 | 0.447 | -5.08 | 1.03 | -5.2 | -0.425 | -0.0154 |
| heavy_rot | prior_day | brk_60 | top_minus_bot_plain |  |  | 1.23 |  |  |  | 4.29 | 0.109 |  |
| heavy_rot | overnight | rej_15 | top | 627 | 572 | -0.769 | 0.493 | -2.87 | 0.0159 | 0.0628 | -1.18 | -0.00366 |
| heavy_rot | overnight | rej_15 | mid | 536 | 507 | -0.0728 | 0.504 | -1.79 | 1.14 | 1.4 | -0.749 | -0.0023 |
| heavy_rot | overnight | rej_15 | bot | 471 | 451 | -0.123 | 0.512 | -2.03 | 1.52 | 0.966 | -0.622 | -7.02e-05 |
| heavy_rot | overnight | rej_15 | top_minus_bot_plain |  |  | -0.646 |  |  |  | -0.903 | -0.556 |  |
| heavy_rot | overnight | rej_30 | top | 627 | 572 | 0.743 | 0.526 | -1.88 | 1.65 | 1.29 | 0.471 | 0.00398 |
| heavy_rot | overnight | rej_30 | mid | 536 | 507 | 0.0989 | 0.511 | -2.14 | 1.94 | 2.9 | -1.19 | -0.00176 |
| heavy_rot | overnight | rej_30 | bot | 471 | 451 | 0.176 | 0.522 | -1.87 | 2.12 | 0.764 | -0.0929 | 0.0023 |
| heavy_rot | overnight | rej_30 | top_minus_bot_plain |  |  | 0.567 |  |  |  | 0.531 | 0.564 |  |
| heavy_rot | overnight | rej_60 | top | 627 | 572 | 1.33 | 0.526 | -2.95 | 1.87 | 2.49 | 0.755 | 0.00684 |
| heavy_rot | overnight | rej_60 | mid | 536 | 507 | -0.119 | 0.532 | -3.45 | 2.37 | 5.34 | -2.63 | -0.00156 |
| heavy_rot | overnight | rej_60 | bot | 471 | 451 | -0.0892 | 0.48 | -3.53 | 2.24 | -3.91 | 1.66 | 0.0014 |
| heavy_rot | overnight | rej_60 | top_minus_bot_plain |  |  | 1.42 |  |  |  | 6.4 | -0.908 |  |
| heavy_rot | overnight | brk_15 | top | 530 | 500 | 1.75 | 0.481 | 0.702 | 3.72 | 0.663 | 2.28 | 0.011 |
| heavy_rot | overnight | brk_15 | mid | 451 | 430 | -0.426 | 0.472 | -1.68 | 1.31 | -1.08 | -0.123 | -0.00034 |
| heavy_rot | overnight | brk_15 | bot | 368 | 359 | -0.185 | 0.473 | -1.71 | 1.31 | -0.76 | 0.0971 | -0.00199 |
| heavy_rot | overnight | brk_15 | top_minus_bot_plain |  |  | 1.94 |  |  |  | 1.42 | 2.18 |  |
| heavy_rot | overnight | brk_30 | top | 530 | 500 | -0.592 | 0.447 | -1.14 | 1.46 | -2.02 | 0.095 | -0.00289 |
| heavy_rot | overnight | brk_30 | mid | 451 | 430 | -1.12 | 0.439 | -3.08 | 1.44 | -4.01 | 0.227 | -0.00478 |
| heavy_rot | overnight | brk_30 | bot | 368 | 359 | -0.0462 | 0.465 | -2.26 | 1.95 | -0.141 | -2.63e-05 | -0.00234 |
| heavy_rot | overnight | brk_30 | top_minus_bot_plain |  |  | -0.546 |  |  |  | -1.88 | 0.095 |  |
| heavy_rot | overnight | brk_60 | top | 530 | 500 | -0.251 | 0.47 | -1.65 | 3.56 | -1.31 | 0.26 | 0.000817 |
| heavy_rot | overnight | brk_60 | mid | 451 | 430 | -0.47 | 0.463 | -3.18 | 3.07 | -6 | 2.1 | -0.00167 |
| heavy_rot | overnight | brk_60 | bot | 368 | 359 | -0.198 | 0.492 | -3.05 | 3.23 | 4.09 | -2.3 | -0.00247 |
| heavy_rot | overnight | brk_60 | top_minus_bot_plain |  |  | -0.0526 |  |  |  | -5.4 | 2.56 |  |
| heavy_rot | first_hour | rej_15 | top | 531 | 488 | 0.443 | 0.539 | -1.88 | 1.89 | -0.756 | 0.978 | 0.0031 |
| heavy_rot | first_hour | rej_15 | mid | 584 | 540 | 0.188 | 0.522 | -1.66 | 1.24 | -0.227 | 0.375 | 0.00176 |
| heavy_rot | first_hour | rej_15 | bot | 776 | 701 | 0.205 | 0.524 | -1.54 | 0.916 | 2.23 | -0.8 | 0.00242 |
| heavy_rot | first_hour | rej_15 | top_minus_bot_plain |  |  | 0.238 |  |  |  | -2.99 | 1.78 |  |
| heavy_rot | first_hour | rej_30 | top | 531 | 488 | 1.04 | 0.546 | -2.23 | 2.34 | 2.09 | 0.572 | 0.00639 |
| heavy_rot | first_hour | rej_30 | mid | 584 | 540 | -1.62 | 0.5 | -4.5 | -0.00951 | -3.19 | -0.918 | -0.00939 |
| heavy_rot | first_hour | rej_30 | bot | 776 | 701 | -0.0773 | 0.5 | -2.72 | 0.793 | 1.48 | -0.85 | 0.00131 |
| heavy_rot | first_hour | rej_30 | top_minus_bot_plain |  |  | 1.12 |  |  |  | 0.603 | 1.42 |  |
| heavy_rot | first_hour | rej_60 | top | 531 | 488 | 0.164 | 0.512 | -4.08 | 1.62 | 2.15 | -0.725 | -0.00199 |
| heavy_rot | first_hour | rej_60 | mid | 584 | 540 | -1.53 | 0.517 | -5.16 | 0.714 | -3.28 | -0.739 | -0.0102 |
| heavy_rot | first_hour | rej_60 | bot | 776 | 701 | -0.483 | 0.508 | -4.25 | 0.455 | 0.728 | -1.08 | -0.00121 |
| heavy_rot | first_hour | rej_60 | top_minus_bot_plain |  |  | 0.647 |  |  |  | 1.42 | 0.358 |  |
| heavy_rot | first_hour | brk_15 | top | 458 | 425 | 0.194 | 0.456 | -1.25 | 2.58 | 1 | -0.168 | 0.00156 |
| heavy_rot | first_hour | brk_15 | mid | 489 | 466 | 1.45 | 0.476 | 0.13 | 3.12 | 2.22 | 1.09 | 0.00694 |
| heavy_rot | first_hour | brk_15 | bot | 653 | 606 | -0.119 | 0.464 | -1.01 | 1.65 | -1.04 | 0.319 | -0.00183 |
| heavy_rot | first_hour | brk_15 | top_minus_bot_plain |  |  | 0.314 |  |  |  | 2.04 | -0.487 |  |
| heavy_rot | first_hour | brk_30 | top | 458 | 425 | -0.902 | 0.452 | -2.15 | 2.33 | -1.65 | -0.563 | -0.00528 |
| heavy_rot | first_hour | brk_30 | mid | 489 | 466 | 1.58 | 0.481 | -0.445 | 4.55 | 3.85 | 0.512 | 0.00809 |
| heavy_rot | first_hour | brk_30 | bot | 653 | 606 | -0.553 | 0.485 | -1.62 | 2.14 | -0.754 | -0.457 | -0.00542 |
| heavy_rot | first_hour | brk_30 | top_minus_bot_plain |  |  | -0.349 |  |  |  | -0.901 | -0.106 |  |
| heavy_rot | first_hour | brk_60 | top | 458 | 425 | -0.954 | 0.463 | -2.6 | 3.42 | -3.54 | 0.206 | -0.00149 |
| heavy_rot | first_hour | brk_60 | mid | 489 | 466 | 0.941 | 0.468 | -1.8 | 4.86 | 4.06 | -0.533 | 0.00575 |
| heavy_rot | first_hour | brk_60 | bot | 653 | 606 | -0.447 | 0.466 | -1.64 | 3.63 | -0.711 | -0.321 | -0.00338 |
| heavy_rot | first_hour | brk_60 | top_minus_bot_plain |  |  | -0.507 |  |  |  | -2.82 | 0.527 |  |
| heavy_60 | all | rej_15 | top | 1795 | 1040 | -1.47 | 0.48 | -2.61 | -0.635 | -0.895 | -1.73 | -0.00793 |
| heavy_60 | all | rej_15 | mid | 1714 | 991 | 0.369 | 0.525 | -0.583 | 1.52 | 0.847 | 0.146 | 0.00286 |
| heavy_60 | all | rej_15 | bot | 1797 | 1032 | 0.671 | 0.541 | -0.465 | 1.49 | 0.849 | 0.59 | 0.0047 |
| heavy_60 | all | rej_15 | top_minus_bot_plain |  |  | -2.14 |  |  |  | -1.74 | -2.32 |  |
| heavy_60 | all | rej_30 | top | 1795 | 1040 | -1.13 | 0.494 | -2.85 | -0.0574 | 0.0807 | -1.69 | -0.00681 |
| heavy_60 | all | rej_30 | mid | 1714 | 991 | 0.375 | 0.538 | -1.23 | 1.44 | -0.645 | 0.85 | 0.00474 |
| heavy_60 | all | rej_30 | bot | 1797 | 1032 | 0.524 | 0.518 | -1.42 | 1.04 | 2.38 | -0.309 | 0.00329 |
| heavy_60 | all | rej_30 | top_minus_bot_plain |  |  | -1.65 |  |  |  | -2.3 | -1.38 |  |
| heavy_60 | all | rej_60 | top | 1795 | 1040 | -0.397 | 0.501 | -2.87 | 0.642 | 1.17 | -1.13 | -0.00417 |
| heavy_60 | all | rej_60 | mid | 1714 | 991 | -0.911 | 0.513 | -3.27 | 0.427 | -2.24 | -0.292 | -0.00184 |
| heavy_60 | all | rej_60 | bot | 1797 | 1032 | 0.613 | 0.523 | -2.05 | 1.46 | 3.04 | -0.478 | 0.00431 |
| heavy_60 | all | rej_60 | top_minus_bot_plain |  |  | -1.01 |  |  |  | -1.87 | -0.649 |  |
| heavy_60 | all | brk_15 | top | 1641 | 997 | 1.44 | 0.483 | 0.416 | 2.33 | 0.569 | 1.84 | 0.00759 |
| heavy_60 | all | brk_15 | mid | 1448 | 893 | 0.751 | 0.471 | -0.72 | 1.4 | 0.666 | 0.791 | 0.00375 |
| heavy_60 | all | brk_15 | bot | 1359 | 882 | -0.823 | 0.449 | -1.85 | 0.0938 | -0.931 | -0.775 | -0.00485 |
| heavy_60 | all | brk_15 | top_minus_bot_plain |  |  | 2.26 |  |  |  | 1.5 | 2.62 |  |
| heavy_60 | all | brk_30 | top | 1641 | 997 | 0.584 | 0.47 | -0.874 | 1.84 | -0.498 | 1.09 | 0.00318 |
| heavy_60 | all | brk_30 | mid | 1448 | 893 | 0.213 | 0.451 | -1.4 | 1.42 | 2 | -0.613 | -0.00177 |
| heavy_60 | all | brk_30 | bot | 1359 | 882 | -0.638 | 0.474 | -2.13 | 0.693 | -2.72 | 0.288 | -0.00382 |
| heavy_60 | all | brk_30 | top_minus_bot_plain |  |  | 1.22 |  |  |  | 2.22 | 0.803 |  |
| heavy_60 | all | brk_60 | top | 1641 | 997 | -0.0884 | 0.473 | -1.71 | 1.95 | -1.78 | 0.705 | 0.0018 |
| heavy_60 | all | brk_60 | mid | 1448 | 893 | 1.35 | 0.48 | -0.467 | 3.5 | 2.99 | 0.599 | 0.00402 |
| heavy_60 | all | brk_60 | bot | 1359 | 882 | -0.657 | 0.472 | -2.66 | 1.38 | -3.04 | 0.402 | -0.00344 |
| heavy_60 | all | brk_60 | top_minus_bot_plain |  |  | 0.569 |  |  |  | 1.26 | 0.303 |  |
| heavy_60 | prior_day | rej_15 | top | 575 | 507 | -2.59 | 0.454 | -4.04 | -0.98 | -3.62 | -2.13 | -0.0139 |
| heavy_60 | prior_day | rej_15 | mid | 537 | 467 | -0.294 | 0.529 | -1.98 | 1.14 | -0.0723 | -0.394 | 4.2e-05 |
| heavy_60 | prior_day | rej_15 | bot | 626 | 555 | 1.44 | 0.556 | 0.162 | 3.14 | 1.46 | 1.43 | 0.00972 |
| heavy_60 | prior_day | rej_15 | top_minus_bot_plain |  |  | -4.04 |  |  |  | -5.08 | -3.56 |  |
| heavy_60 | prior_day | rej_30 | top | 575 | 507 | -2.25 | 0.48 | -3.94 | -0.00199 | -1.43 | -2.62 | -0.0123 |
| heavy_60 | prior_day | rej_30 | mid | 537 | 467 | -0.138 | 0.559 | -2.78 | 1.83 | -2.2 | 0.784 | 0.00304 |
| heavy_60 | prior_day | rej_30 | bot | 626 | 555 | 1.04 | 0.519 | -0.409 | 3.28 | 3.25 | 0.0256 | 0.00817 |
| heavy_60 | prior_day | rej_30 | top_minus_bot_plain |  |  | -3.29 |  |  |  | -4.68 | -2.65 |  |
| heavy_60 | prior_day | rej_60 | top | 575 | 507 | -2.47 | 0.461 | -5.16 | 0.323 | 1.25 | -4.16 | -0.015 |
| heavy_60 | prior_day | rej_60 | mid | 537 | 467 | -0.996 | 0.531 | -4.33 | 2.01 | -4.25 | 0.458 | 0.00015 |
| heavy_60 | prior_day | rej_60 | bot | 626 | 555 | 1.48 | 0.534 | -1.44 | 4.04 | 4.32 | 0.184 | 0.0126 |
| heavy_60 | prior_day | rej_60 | top_minus_bot_plain |  |  | -3.95 |  |  |  | -3.07 | -4.34 |  |
| heavy_60 | prior_day | brk_15 | top | 529 | 471 | 2.69 | 0.505 | 1.34 | 4.34 | 2.16 | 2.93 | 0.0137 |
| heavy_60 | prior_day | brk_15 | mid | 456 | 404 | 0.702 | 0.45 | -1.02 | 2.75 | 0.0426 | 0.997 | 0.00289 |
| heavy_60 | prior_day | brk_15 | bot | 486 | 439 | -2.2 | 0.426 | -3.9 | -0.555 | -2.17 | -2.21 | -0.0141 |
| heavy_60 | prior_day | brk_15 | top_minus_bot_plain |  |  | 4.89 |  |  |  | 4.33 | 5.14 |  |
| heavy_60 | prior_day | brk_30 | top | 529 | 471 | 2.11 | 0.497 | 0.104 | 4.09 | 0.0719 | 3.05 | 0.0109 |
| heavy_60 | prior_day | brk_30 | mid | 456 | 404 | 0.548 | 0.425 | -2.14 | 3.37 | 3.67 | -0.851 | -0.00124 |
| heavy_60 | prior_day | brk_30 | bot | 486 | 439 | -0.654 | 0.473 | -3.08 | 1.35 | -2.15 | -0.0176 | -0.00516 |
| heavy_60 | prior_day | brk_30 | top_minus_bot_plain |  |  | 2.77 |  |  |  | 2.22 | 3.07 |  |
| heavy_60 | prior_day | brk_60 | top | 529 | 471 | 2.37 | 0.52 | -0.513 | 5.03 | -2.23 | 4.49 | 0.0144 |
| heavy_60 | prior_day | brk_60 | mid | 456 | 404 | 1.54 | 0.463 | -1.92 | 4.83 | 5.27 | -0.133 | 0.00241 |
| heavy_60 | prior_day | brk_60 | bot | 486 | 439 | -0.99 | 0.469 | -3.84 | 2.59 | -4.4 | 0.46 | -0.00877 |
| heavy_60 | prior_day | brk_60 | top_minus_bot_plain |  |  | 3.36 |  |  |  | 2.17 | 4.03 |  |
| heavy_60 | overnight | rej_15 | top | 582 | 550 | -1.86 | 0.467 | -3.43 | -0.653 | -1.05 | -2.18 | -0.0118 |
| heavy_60 | overnight | rej_15 | mid | 571 | 538 | 0.704 | 0.508 | -1.15 | 1.93 | 2.77 | -0.34 | 0.00487 |
| heavy_60 | overnight | rej_15 | bot | 493 | 471 | 0.219 | 0.538 | -1.89 | 1.35 | 0.208 | 0.225 | 0.00077 |
| heavy_60 | overnight | rej_15 | top_minus_bot_plain |  |  | -2.08 |  |  |  | -1.26 | -2.41 |  |
| heavy_60 | overnight | rej_30 | top | 582 | 550 | -0.911 | 0.498 | -3.04 | 0.679 | 1.56 | -1.89 | -0.00806 |
| heavy_60 | overnight | rej_30 | mid | 571 | 538 | 1.07 | 0.536 | -1.45 | 2.52 | 2.18 | 0.507 | 0.00815 |
| heavy_60 | overnight | rej_30 | bot | 493 | 471 | 0.917 | 0.523 | -1.65 | 2.33 | 1.15 | 0.794 | 0.00424 |
| heavy_60 | overnight | rej_30 | top_minus_bot_plain |  |  | -1.83 |  |  |  | 0.403 | -2.68 |  |
| heavy_60 | overnight | rej_60 | top | 582 | 550 | 0.979 | 0.526 | -2.63 | 2.42 | 3.74 | -0.113 | 0.00275 |
| heavy_60 | overnight | rej_60 | mid | 571 | 538 | -0.629 | 0.508 | -4.18 | 1.19 | -1.27 | -0.306 | -0.00174 |
| heavy_60 | overnight | rej_60 | bot | 493 | 471 | 1.12 | 0.513 | -2.53 | 3.01 | 2.86 | 0.215 | 0.00717 |
| heavy_60 | overnight | rej_60 | top_minus_bot_plain |  |  | -0.136 |  |  |  | 0.882 | -0.328 |  |
| heavy_60 | overnight | brk_15 | top | 530 | 504 | 1.57 | 0.481 | 0.372 | 3.24 | 0.222 | 2.11 | 0.0104 |
| heavy_60 | overnight | brk_15 | mid | 477 | 457 | 0.44 | 0.493 | -0.932 | 2.15 | -0.605 | 0.978 | 0.00327 |
| heavy_60 | overnight | brk_15 | bot | 349 | 339 | -0.805 | 0.447 | -2.5 | 1.13 | -0.562 | -0.934 | -0.0042 |
| heavy_60 | overnight | brk_15 | top_minus_bot_plain |  |  | 2.37 |  |  |  | 0.784 | 3.05 |  |
| heavy_60 | overnight | brk_30 | top | 530 | 504 | -0.0189 | 0.453 | -1.69 | 2.26 | -2.43 | 0.96 | 0.00201 |
| heavy_60 | overnight | brk_30 | mid | 477 | 457 | -0.864 | 0.444 | -2.47 | 1.4 | -1.18 | -0.702 | -0.00589 |
| heavy_60 | overnight | brk_30 | bot | 349 | 339 | -0.805 | 0.456 | -2.87 | 1.67 | -3.11 | 0.417 | -0.00537 |
| heavy_60 | overnight | brk_30 | top_minus_bot_plain |  |  | 0.786 |  |  |  | 0.676 | 0.544 |  |
| heavy_60 | overnight | brk_60 | top | 530 | 504 | -1.35 | 0.457 | -3.17 | 2.42 | -4.81 | 0.0504 | -0.00474 |
| heavy_60 | overnight | brk_60 | mid | 477 | 457 | 0.352 | 0.486 | -1.69 | 3.99 | 2.24 | -0.619 | 0.00163 |
| heavy_60 | overnight | brk_60 | bot | 349 | 339 | 0.851 | 0.484 | -2.26 | 4.21 | -1.79 | 2.25 | 0.00453 |
| heavy_60 | overnight | brk_60 | top_minus_bot_plain |  |  | -2.2 |  |  |  | -3.03 | -2.2 |  |
| heavy_60 | first_hour | rej_15 | top | 638 | 586 | -0.0925 | 0.514 | -1.9 | 1.26 | 1.4 | -0.903 | 0.000948 |
| heavy_60 | first_hour | rej_15 | mid | 606 | 544 | 0.64 | 0.536 | -1.59 | 1.68 | -0.312 | 1.06 | 0.00345 |
| heavy_60 | first_hour | rej_15 | bot | 678 | 599 | 0.286 | 0.529 | -1.86 | 0.985 | 0.788 | 0.0866 | 0.00293 |
| heavy_60 | first_hour | rej_15 | top_minus_bot_plain |  |  | -0.379 |  |  |  | 0.608 | -0.99 |  |
| heavy_60 | first_hour | rej_30 | top | 638 | 586 | -0.315 | 0.502 | -3.19 | 1.16 | 0.209 | -0.6 | -0.000679 |
| heavy_60 | first_hour | rej_30 | mid | 606 | 544 | 0.175 | 0.521 | -3.19 | 0.708 | -2.18 | 1.22 | 0.00303 |
| heavy_60 | first_hour | rej_30 | bot | 678 | 599 | -0.233 | 0.513 | -3.41 | 0.644 | 2.56 | -1.34 | -0.00191 |
| heavy_60 | first_hour | rej_30 | top_minus_bot_plain |  |  | -0.082 |  |  |  | -2.35 | 0.744 |  |
| heavy_60 | first_hour | rej_60 | top | 638 | 586 | 0.212 | 0.516 | -3.74 | 1.73 | -0.773 | 0.748 | -0.00073 |
| heavy_60 | first_hour | rej_60 | mid | 606 | 544 | -1.1 | 0.502 | -5.78 | -0.557 | -1.46 | -0.943 | -0.00371 |
| heavy_60 | first_hour | rej_60 | bot | 678 | 599 | -0.552 | 0.519 | -4.31 | 1.12 | 1.91 | -1.53 | -0.00545 |
| heavy_60 | first_hour | rej_60 | top_minus_bot_plain |  |  | 0.763 |  |  |  | -2.68 | 2.28 |  |
| heavy_60 | first_hour | brk_15 | top | 582 | 541 | 0.18 | 0.464 | -0.969 | 2 | -0.476 | 0.534 | -0.000484 |
| heavy_60 | first_hour | brk_15 | mid | 515 | 470 | 1.08 | 0.47 | 0.37 | 3.74 | 2.56 | 0.447 | 0.00496 |
| heavy_60 | first_hour | brk_15 | bot | 524 | 483 | 0.443 | 0.471 | -0.498 | 2.57 | -0.0395 | 0.64 | 0.00329 |
| heavy_60 | first_hour | brk_15 | top_minus_bot_plain |  |  | -0.262 |  |  |  | -0.436 | -0.105 |  |
| heavy_60 | first_hour | brk_30 | top | 582 | 541 | -0.256 | 0.462 | -1.72 | 2.81 | 0.485 | -0.656 | -0.00276 |
| heavy_60 | first_hour | brk_30 | mid | 515 | 470 | 0.915 | 0.48 | 0.391 | 4.4 | 3.8 | -0.328 | 0.00156 |
| heavy_60 | first_hour | brk_30 | bot | 524 | 483 | -0.511 | 0.487 | -1.85 | 2.66 | -2.96 | 0.489 | -0.00155 |
| heavy_60 | first_hour | brk_30 | top_minus_bot_plain |  |  | 0.255 |  |  |  | 3.45 | -1.15 |  |
| heavy_60 | first_hour | brk_60 | top | 582 | 541 | -1.17 | 0.445 | -2.78 | 2.88 | 0.868 | -2.27 | -0.00371 |
| heavy_60 | first_hour | brk_60 | mid | 515 | 470 | 2.12 | 0.489 | 1.48 | 7.33 | 1.69 | 2.31 | 0.00767 |
| heavy_60 | first_hour | brk_60 | bot | 524 | 483 | -1.35 | 0.468 | -3.59 | 3.03 | -2.74 | -0.785 | -0.00382 |
| heavy_60 | first_hour | brk_60 | top_minus_bot_plain |  |  | 0.183 |  |  |  | 3.61 | -1.48 |  |

### I3b: Outcomes by Heavy Delta Sign Split (pooled, raw USD)

| feature | sign | outcome | events | dates | mean_usd | share_pos | ci90_lo | ci90_hi | h1_usd | h2_usd | mean_adr |
|---|---|---|---|---|---|---|---|---|---|---|---|
| heavy_rot | with | rej_15 | 5115 | 1425 | -0.175 | 0.515 | -0.872 | 0.303 | 0.39 | -0.446 | -0.000407 |
| heavy_rot | none | rej_15 | 2 | 2 | 2 | 1 |  |  | 3 | 1 | 0.0146 |
| heavy_rot | against | rej_15 | 123 | 103 | -0.35 | 0.545 | -2.18 | 3.37 | 0.483 | -0.606 | 0.00472 |
| heavy_rot | with | rej_30 | 5115 | 1425 | -0.153 | 0.514 | -1.39 | 0.311 | 0.804 | -0.612 | -0.000209 |
| heavy_rot | none | rej_30 | 2 | 2 | -5 | 0.5 |  |  | -13 | 3 | -0.0319 |
| heavy_rot | against | rej_30 | 123 | 103 | 2.94 | 0.65 | -0.277 | 6.93 | 4 | 2.62 | 0.0274 |
| heavy_rot | with | rej_60 | 5115 | 1425 | -0.316 | 0.513 | -2.61 | -0.301 | 0.854 | -0.877 | -0.00151 |
| heavy_rot | none | rej_60 | 2 | 2 | -26.5 | 0 |  |  | -53 | 0 | -0.182 |
| heavy_rot | against | rej_60 | 123 | 103 | 0.211 | 0.512 | -4.83 | 7.3 | -1.69 | 0.798 | 0.0209 |
| heavy_rot | with | brk_15 | 4305 | 1408 | 0.485 | 0.468 | -0.496 | 0.761 | -0.0468 | 0.738 | 0.00233 |
| heavy_rot | none | brk_15 | 2 | 2 | -5.5 | 0 |  |  | -3 | -8 | -0.0446 |
| heavy_rot | against | brk_15 | 96 | 81 | 0.0521 | 0.448 | -3.41 | 2.78 | -0.13 | 0.11 | -0.00635 |
| heavy_rot | with | brk_30 | 4305 | 1408 | 0.0474 | 0.464 | -1.18 | 0.618 | -0.567 | 0.34 | -0.000843 |
| heavy_rot | none | brk_30 | 2 | 2 | -0.000191 | 0.5 |  |  | 13 | -13 | -0.011 |
| heavy_rot | against | brk_30 | 96 | 81 | -2.02 | 0.417 | -6.16 | 3.34 | -3.91 | -1.42 | -0.0204 |
| heavy_rot | with | brk_60 | 4305 | 1408 | 0.134 | 0.472 | -0.925 | 1.51 | -0.784 | 0.572 | 0.000694 |
| heavy_rot | none | brk_60 | 2 | 2 | 23 | 0.5 |  |  | 53 | -7 | 0.152 |
| heavy_rot | against | brk_60 | 96 | 81 | 0.958 | 0.531 | -6.72 | 8.45 | 0.174 | 1.21 | -0.00891 |
| heavy_60 | with | rej_15 | 4895 | 1423 | -0.185 | 0.511 | -0.943 | 0.305 | 0.181 | -0.358 | -0.000503 |
| heavy_60 | none | rej_15 | 251 | 214 | 0.534 | 0.546 | -1.65 | 2.03 | 1.71 | -0.0175 | 0.00349 |
| heavy_60 | against | rej_15 | 200 | 184 | 0.25 | 0.57 | -2.54 | 2.93 | 1.17 | -0.193 | 0.00593 |
| heavy_60 | with | rej_30 | 4895 | 1423 | -0.158 | 0.518 | -1.33 | 0.37 | 0.452 | -0.445 | -0.000383 |
| heavy_60 | none | rej_30 | 251 | 214 | -0.713 | 0.474 | -3.45 | 1.81 | 1.22 | -1.62 | -0.00205 |
| heavy_60 | against | rej_30 | 200 | 184 | 2.44 | 0.52 | -1.61 | 5.32 | 2.91 | 2.21 | 0.0202 |
| heavy_60 | with | rej_60 | 4895 | 1423 | -0.511 | 0.509 | -2.72 | -0.321 | 0.254 | -0.871 | -0.00265 |
| heavy_60 | none | rej_60 | 251 | 214 | 0.271 | 0.53 | -3.99 | 3.42 | -0.0625 | 0.427 | 0.00479 |
| heavy_60 | against | rej_60 | 200 | 184 | 5.17 | 0.54 | -0.131 | 8.83 | 8.03 | 3.79 | 0.0367 |
| heavy_60 | with | brk_15 | 4165 | 1400 | 0.646 | 0.471 | -0.305 | 0.971 | 0.22 | 0.848 | 0.00328 |
| heavy_60 | none | brk_15 | 190 | 169 | -0.816 | 0.458 | -2.5 | 1.82 | -0.712 | -0.863 | -0.00476 |
| heavy_60 | against | brk_15 | 126 | 122 | -1.98 | 0.421 | -4.32 | 0.886 | -2.11 | -1.93 | -0.0138 |
| heavy_60 | with | brk_30 | 4165 | 1400 | 0.253 | 0.467 | -0.869 | 0.924 | -0.177 | 0.456 | 0.000481 |
| heavy_60 | none | brk_30 | 190 | 169 | -0.763 | 0.484 | -3.34 | 2.79 | -0.881 | -0.71 | -0.00736 |
| heavy_60 | against | brk_30 | 126 | 122 | -4.02 | 0.405 | -7.85 | 0.128 | -5.22 | -3.52 | -0.0249 |
| heavy_60 | with | brk_60 | 4165 | 1400 | 0.412 | 0.475 | -0.676 | 1.88 | -0.366 | 0.78 | 0.00213 |
| heavy_60 | none | brk_60 | 190 | 169 | 0.389 | 0.516 | -2.9 | 5.36 | 1.86 | -0.275 | 0.00139 |
| heavy_60 | against | brk_60 | 126 | 122 | -5.52 | 0.437 | -11.4 | -0.688 | -7.62 | -4.64 | -0.0309 |
