# Stat book, report days: how big the first minutes and the next hour are

Built 2026-12-15 from `scratch/edge_plan/release_grid/size.json` (register row 592, look 1597; `scripts/edge_plan/release_grid.py size`). Described, not a counted test.

- Days counted: report dates from each market's first usable date (late 2016; Russell mid-2017) to 2025-05-16 on which the release minute showed in S&P volume (so quiet, ignored releases are left out).
- "Ordinary" = the same clock on days with no listed report.
- Sizes are shares of the market's 20-day average full-session range. "x" columns are report day divided by ordinary day (medians).
- "Extreme holds" = the high (after an up move) or low (after a down move) of the first five minutes is not passed in the next 60 / 120 minutes.

## CPI (08:30)

| Market | Days | First 5 min (share of range) | vs ordinary | Next 60 min | vs ordinary | Extreme holds 60 min (ordinary) | Extreme holds 120 min (ordinary) |
|---|---|---|---|---|---|---|---|
| NQ | 83 | 0.31 | x6.9 | 0.32 | x1.5 | 34% (13%) | 18% (5%) |
| S&P | 83 | 0.31 | x6.7 | 0.30 | x1.6 | 32% (15%) | 19% (7%) |
| Russell | 78 | 0.32 | x7.1 | 0.37 | x1.5 | 29% (11%) | 17% (4%) |
| 10-year note | 83 | 0.66 | x7.5 | 0.48 | x1.9 | 34% (19%) | 28% (13%) |
| euro | 83 | 0.51 | x7.7 | 0.50 | x2.1 | 29% (13%) | 24% (8%) |
| yen | 82 | 0.47 | x8.0 | 0.42 | x2.0 | 34% (16%) | 24% (11%) |
| gold | 82 | 0.43 | x5.3 | 0.46 | x1.8 | 34% (13%) | 28% (8%) |
| silver | 82 | 0.37 | x4.1 | 0.44 | x1.5 | 25% (14%) | 22% (9%) |
| crude | 82 | 0.11 | x1.8 | 0.32 | x1.1 | 16% (11%) | 12% (8%) |

## Payrolls (08:30)

| Market | Days | First 5 min (share of range) | vs ordinary | Next 60 min | vs ordinary | Extreme holds 60 min (ordinary) | Extreme holds 120 min (ordinary) |
|---|---|---|---|---|---|---|---|
| NQ | 104 | 0.27 | x6.0 | 0.33 | x1.6 | 35% (13%) | 21% (5%) |
| S&P | 104 | 0.30 | x6.4 | 0.35 | x1.8 | 39% (15%) | 25% (7%) |
| Russell | 95 | 0.27 | x6.1 | 0.36 | x1.4 | 36% (11%) | 17% (4%) |
| 10-year note | 104 | 0.68 | x7.8 | 0.58 | x2.2 | 47% (19%) | 37% (13%) |
| euro | 104 | 0.48 | x7.3 | 0.50 | x2.1 | 40% (13%) | 32% (8%) |
| yen | 103 | 0.49 | x8.5 | 0.47 | x2.3 | 42% (16%) | 30% (11%) |
| gold | 101 | 0.51 | x6.3 | 0.55 | x2.2 | 37% (13%) | 27% (8%) |
| silver | 101 | 0.44 | x4.9 | 0.53 | x1.8 | 38% (14%) | 29% (9%) |
| crude | 101 | 0.14 | x2.3 | 0.37 | x1.3 | 17% (11%) | 8% (8%) |

## Fed decision (14:00)

| Market | Days | First 5 min (share of range) | vs ordinary | Next 60 min | vs ordinary | Extreme holds 60 min (ordinary) | Extreme holds 120 min (ordinary) |
|---|---|---|---|---|---|---|---|
| NQ | 55 | 0.36 | x5.3 | 0.63 | x3.0 | 7% (12%) | 2% (8%) |
| S&P | 55 | 0.41 | x5.6 | 0.64 | x2.9 | 13% (14%) | 11% (9%) |
| Russell | 51 | 0.30 | x4.7 | 0.59 | x2.9 | 8% (12%) | 8% (8%) |
| 10-year note | 55 | 0.59 | x9.6 | 0.73 | x4.1 | 28% (23%) | 25% (16%) |
| euro | 55 | 0.59 | x13.8 | 0.73 | x5.5 | 16% (17%) | 13% (12%) |
| yen | 55 | 0.44 | x11.8 | 0.67 | x5.4 | 22% (18%) | 18% (14%) |
| gold | 55 | 0.46 | x10.9 | 0.73 | x5.6 | 16% (17%) | 15% (12%) |
| silver | 55 | 0.39 | x9.9 | 0.64 | x5.1 | 17% (17%) | 15% (13%) |

## PPI (08:30)

| Market | Days | First 5 min (share of range) | vs ordinary | Next 60 min | vs ordinary | Extreme holds 60 min (ordinary) | Extreme holds 120 min (ordinary) |
|---|---|---|---|---|---|---|---|
| NQ | 69 | 0.15 | x3.4 | 0.25 | x1.2 | 29% (13%) | 16% (5%) |
| S&P | 69 | 0.18 | x3.8 | 0.25 | x1.3 | 29% (15%) | 12% (7%) |
| Russell | 65 | 0.17 | x3.8 | 0.31 | x1.2 | 38% (11%) | 13% (4%) |
| 10-year note | 69 | 0.28 | x3.2 | 0.37 | x1.4 | 27% (19%) | 24% (13%) |
| euro | 69 | 0.20 | x3.1 | 0.35 | x1.5 | 31% (13%) | 22% (8%) |
| yen | 69 | 0.22 | x3.8 | 0.29 | x1.4 | 34% (16%) | 28% (11%) |
| gold | 69 | 0.21 | x2.6 | 0.31 | x1.2 | 30% (13%) | 20% (8%) |
| silver | 69 | 0.19 | x2.1 | 0.33 | x1.1 | 33% (14%) | 20% (9%) |

## Retail sales (08:30)

| Market | Days | First 5 min (share of range) | vs ordinary | Next 60 min | vs ordinary | Extreme holds 60 min (ordinary) | Extreme holds 120 min (ordinary) |
|---|---|---|---|---|---|---|---|
| NQ | 81 | 0.13 | x2.9 | 0.26 | x1.2 | 27% (13%) | 12% (5%) |
| S&P | 81 | 0.14 | x3.0 | 0.26 | x1.3 | 30% (15%) | 14% (7%) |
| Russell | 75 | 0.15 | x3.2 | 0.31 | x1.3 | 35% (11%) | 15% (4%) |
| 10-year note | 81 | 0.36 | x4.1 | 0.39 | x1.5 | 30% (19%) | 22% (13%) |
| euro | 81 | 0.26 | x3.9 | 0.34 | x1.5 | 31% (13%) | 16% (8%) |
| yen | 81 | 0.27 | x4.6 | 0.32 | x1.5 | 30% (16%) | 23% (11%) |
| gold | 81 | 0.24 | x2.9 | 0.37 | x1.4 | 31% (13%) | 22% (8%) |
| silver | 81 | 0.19 | x2.2 | 0.34 | x1.2 | 28% (14%) | 19% (9%) |

## GDP (08:30)

| Market | Days | First 5 min (share of range) | vs ordinary | Next 60 min | vs ordinary | Extreme holds 60 min (ordinary) | Extreme holds 120 min (ordinary) |
|---|---|---|---|---|---|---|---|
| NQ | 63 | 0.14 | x3.2 | 0.28 | x1.3 | 21% (13%) | 6% (5%) |
| S&P | 63 | 0.15 | x3.2 | 0.25 | x1.3 | 28% (15%) | 10% (7%) |
| Russell | 59 | 0.16 | x3.5 | 0.32 | x1.3 | 26% (11%) | 9% (4%) |
| 10-year note | 63 | 0.32 | x3.7 | 0.38 | x1.5 | 31% (19%) | 27% (13%) |
| euro | 63 | 0.21 | x3.2 | 0.33 | x1.4 | 29% (13%) | 24% (8%) |
| yen | 63 | 0.27 | x4.6 | 0.33 | x1.6 | 34% (16%) | 26% (11%) |
| gold | 63 | 0.23 | x2.8 | 0.33 | x1.3 | 34% (13%) | 24% (8%) |
| silver | 63 | 0.19 | x2.1 | 0.39 | x1.4 | 30% (14%) | 23% (9%) |

## Jobless claims (08:30)

| Market | Days | First 5 min (share of range) | vs ordinary | Next 60 min | vs ordinary | Extreme holds 60 min (ordinary) | Extreme holds 120 min (ordinary) |
|---|---|---|---|---|---|---|---|
| NQ | 181 | 0.15 | x3.3 | 0.28 | x1.3 | 28% (13%) | 12% (5%) |
| S&P | 181 | 0.15 | x3.3 | 0.26 | x1.3 | 26% (15%) | 11% (7%) |
| Russell | 176 | 0.15 | x3.4 | 0.31 | x1.2 | 28% (11%) | 8% (4%) |
| 10-year note | 181 | 0.29 | x3.3 | 0.36 | x1.4 | 29% (19%) | 22% (13%) |
| euro | 181 | 0.21 | x3.2 | 0.35 | x1.5 | 26% (13%) | 18% (8%) |
| yen | 181 | 0.23 | x4.0 | 0.30 | x1.5 | 36% (16%) | 27% (11%) |
| gold | 181 | 0.20 | x2.4 | 0.35 | x1.4 | 26% (13%) | 13% (8%) |
| silver | 181 | 0.18 | x2.1 | 0.33 | x1.2 | 25% (14%) | 14% (9%) |

## ADP jobs (08:15)

| Market | Days | First 5 min (share of range) | vs ordinary | Next 60 min | vs ordinary | Extreme holds 60 min (ordinary) | Extreme holds 120 min (ordinary) |
|---|---|---|---|---|---|---|---|
| NQ | 66 | 0.10 | x2.6 | 0.19 | x1.2 | 26% (10%) | 11% (4%) |
| S&P | 66 | 0.10 | x2.5 | 0.23 | x1.3 | 21% (12%) | 10% (5%) |
| Russell | 60 | 0.10 | x2.7 | 0.19 | x1.1 | 19% (10%) | 7% (4%) |
| 10-year note | 66 | 0.20 | x2.6 | 0.38 | x1.2 | 25% (16%) | 21% (11%) |
| euro | 66 | 0.16 | x2.6 | 0.31 | x1.2 | 27% (11%) | 19% (7%) |
| yen | 66 | 0.18 | x3.7 | 0.25 | x1.0 | 29% (12%) | 23% (7%) |
| gold | 66 | 0.19 | x3.0 | 0.33 | x1.1 | 30% (11%) | 23% (8%) |
| silver | 66 | 0.17 | x2.7 | 0.35 | x1.1 | 25% (12%) | 14% (8%) |

## Not on this page

PCE, housing starts, industrial production, job openings, consumer sentiment, new home sales and factory orders: the release minute showed in volume on too few dates to count (see `clock.json`). Crude is listed only for CPI, payrolls where its own volume woke up.
