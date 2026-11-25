# Preregistration: OVERNIGHT_ORDERFLOW_* 200-pt ($400) vs 400-pt ($800) Stop (EXPLORE)

- **Date:** 2026-11-25
- **Job:** Hydrogen J102 (Part A)
- **Kind:** EXPLORE (1 ledger look)
- **Family:** `overnight_orderflow_stop_200pt`
- **Register Row:** 185
- **Claim Slug:** `ovn_orderflow_200pt_stop_20261125`
- **Script:** `scripts/test_ovn_orderflow_200pt_stop.mjs`

## Question
The user asked for a $400 max loss (200-pt stop at $2/pt on 1 MNQ) on `OVERNIGHT_ORDERFLOW_LONG` / `OVERNIGHT_ORDERFLOW_SHORT`. Does a 200-pt stop preserve the edge while cutting tail risk compared to the data-calibrated ~400-pt stop (`exitTime = 14:30` ET from `OVERNIGHT_9PM_ENTRY_CALIB`)?

## Frozen Rules & Data Window
- **Non-sealed window only:** `2023-03-01 .. 2025-05-16` (pre-seal) and `2026-06-15 .. 2026-11-24` (post-seal). The sealed window `2025-05-17 .. 2026-06-14` is strictly excluded and never queried.
- **Population & Signal:** Identical to `scripts/calibrate_overnight_orderflow_entry.mjs` / `server/services/overnightOrderflowEntryDetector.js`:
  - Exclude NQ roll-week dates (`getNqRollWeekDates`).
  - Require >= 100 valid overnight bars and >= 300 RTH bars.
  - `detectRotationLegs(bars12am).length >= 6` (Globex 18:00 ET through 00:00 ET).
  - Direction from 18:00-21:00 ET cumulative `ask_volume / (ask_volume + bid_volume) > 0.5 ? LONG : SHORT`.
  - Entry at 00:00 ET (`after12am[0].open`), timed exit at `14:30` ET.
- **Arms:**
  - **Control (Calibrated):** 400-pt stop ($800 risk).
  - **Treatment (User cap):** 200-pt stop ($400 risk).
- **Cost & Sizing:** 1 MNQ, $2.00/pt, $2.00 round-trip commission (`hr-005`).

## Metrics & Decision Criteria (3 Buckets)
Report: `N`, `net $`, `$/trade`, `win rate`, `worst trade ($)`, `max DD ($)`, `stopped %`, `H1 / H2` halves, `pre-seal / post-seal` split, and **day-block bootstrap CI90** (5-day blocks, 5000 resamples) of the paired difference `(200 pt - 400 pt)` in `$/trade`.
- **WORKS:** 200-pt stop has positive net $/trade AND `(200 pt - 400 pt)` CI90 lower bound > 0 (or non-negative net with CI90 strictly above 0), consistent across halves, while reducing max DD / worst trade.
- **DOESN'T WORK:** 200-pt stop has negative net $/trade OR `(200 pt - 400 pt)` CI90 upper bound < 0 (clearly destroys the edge).
- **CAN'T TELL YET:** CI90 of `(200 pt - 400 pt)` straddles 0 and/or halves disagree.
