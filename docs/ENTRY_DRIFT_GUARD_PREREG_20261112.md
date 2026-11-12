# Entry drift guard: pre-registration of the log-only period (2026-11-12)

Work plan step 2 of `docs/STRATEGY_REVIEW_V31_ANSWER_20261111.md` (blueprint B, D4.3). Written 2026-11-12 07:14 ET from `date`, BEFORE the guard has logged any live entry. Register row 75. Claim `entry_drift_guard_log_only_20261112`.

## What it is

At the moment a MARKET entry of the tell (`AMT_TELL_*`), the liquidity pull (`VACUUM_EXP_LONG/SHORT`) or the turn signal (`VACUUM_EXP_TURN_*`) is about to be submitted (`sweepEntries()` in `server/services/sierraChart/orderSweep.js`, one call site), `server/services/entryDriftGuard.js` measures

- **r (risk inflation)** = d x (last trade + d x 1 tick - planned stop) / planned risk, where planned risk = |model price (`entry_zone_low`) - planned stop (`stop_level`)|. r = 1 means the stop is where it was planned; r = 3 means the real risk is three planned risks.
- **the cut** = the q-quantile of r over the previous 200 entries. The history starts as the last 200 explore tell entries of the A22 replay at measured live delays (`server/config/entryDriftGuardSeed.json`); every live check appends its r. q is the level frozen by the A22 replay (T16a), written into the seed file. No typed threshold (hr-003).
- **the price** = the last trade of the NQ tick file, read from the liquidity pull detector's health endpoint (`127.0.0.1:8906/health`, fields `lastPrice`, `lastTick`). Fresh = the detector is LIVE and the last trade is at or after the signal's fire time. Otherwise the check is STALE (fail closed when enforcing).

Every check writes one row to `entry_drift_guard_log` (mode, reference price and its tick time, model price, stop, r, cut, q, history size, would_skip, stale, reason).

## Modes

- `LOG_ONLY` (shipped, default, `ENTRY_DRIFT_GUARD_MODE` unset): the order ALWAYS goes, exactly as before. A guard error never blocks an order.
- `ENFORCE` (needs the user's go): beyond the cut, stale, or a guard error: no order; the row is closed `RESOLVED / NOT_FILLED / DRIFT_SKIP` with `actual_pnl` NULL (the turn service's no-fill convention), the slot is freed at once, a `SIERRA_ENTRY_SKIP` note is written; the detector's own event row keeps scoring the signal. The guard never touches exits, stops or flattening.

Harness: six scenarios in `scripts/test_order_path_harness.mjs` (pure; enforce inside; enforce beyond; enforce stale; log-only beyond, stale and error; exit while enforcing), each ending with the one-working-stop invariant. 28 of 28 pass (2026-11-12 07:13 ET).

## The read (once, at 30 live market entries with a guard row and a filled entry)

Population: guard rows in `LOG_ONLY` mode whose setup has a FILLED entry order. For each: the fill miss in points = d x (avg fill - model price) and as a share of planned risk; the trade's real result (`actual_pnl`, broker fill).

- **Large miss** = a fill whose miss exceeds half the planned risk (the A5 definition; 3.9 percent of explore tells at 12 s).
- **ENFORCE is recommended to the user only if BOTH**: (1) the would-skip set contains every large miss among the 30 (or, if there is no large miss in the 30, the read is CONTINUE to 60, since nothing could be tested); and (2) the would-skip set's mean `actual_pnl` is not better than the kept set's by more than 1 dollar per signal.
- Printed beside it, not decisive: the stale share (if above 0, why), r of each would-skip entry, the cut at each check.

## Next-step tree (co-022)

- **CONFIRM** (both conditions): ask the user for the ENFORCE go; after it, the guard skips live; the 30-entry read is repeated at 100 enforced entries on the same rule.
- **CONTINUE** (no large miss in the 30): read again at 60, same rule.
- **FAIL** (a large miss was NOT flagged, or the skipped set did better by more than 1 dollar): stays LOG_ONLY; failure autopsy below; the quantile level is not re-tuned on these 30 (that would be fitting to the read).

## Failure autopsy to write if it fails

Which large misses passed the cut and why (the r at the check vs the fill: did price run AFTER the check, between submit and fill?), whether the 8906 price lagged the broker (tick time vs fill time), and whether the explore seed (tells only) is the wrong reference for liquidity pull entries (their planned risk is 2.5 x ETR, so r is smaller for the same miss in points). The fix to try first is a per-family history, registered as its own amendment before any re-read.

## What this is NOT

Not a new signal, not an edge claim, not a change to exits. It only decides whether an entry far from its model price is sent.

## What the explore replay already says (A22, look 296, before any live row)

Frozen level q 0.90 (cut at start r 1.50). On 1,750 explore tells at the measured delays the guard did not cut the worst 1 percent (1.9 percent; the tail is wide stops, not drift), and the 83 large misses averaged +9.50 dollars, better than the rest. So condition (2) of the read is the likely failure point. The log-only period still runs: the live motivation is the 2026-11-05 fills (r about 3.9), which explore at our delays almost never produces.
