# Setup scoring: clock exits counted when taken at the row's own expiry (V2), 2026-11-13

Written 2026-11-13 01:30 ET from `date`. User 2026-11-12/13: "Can you check scoring on all setups. And fix."

## What was wrong
`REAL_TRADE_FILTER` (`scripts/backtest_setup_status.mjs`) dropped every MARK_TO_MARKET / RECOVERY_MTM exit (hr-012). That was built for stale force-closes, but most clock exits are the exit live trading takes: `sweepExits()` flattens a row at its own expiry. Audit of the real primary rows: 1,431 clock exits, 1,183 marked at or before the row's expires_at (average +4.0 dollars), 69 late (5-60+ minutes), 5 RECOVERY_MTM. 29 setup types had at least a quarter of their trades end on the clock; dropping them biased the score BOTH ways, e.g. MAJOR_PIVOT_DEFENDED_BREAK_SHORT -235.8 scored vs +118.4 all exits, FAILED_SWEEP_REVERSAL_LONG -70.8 vs -6.8, C_PAIRED_LONG -24.5 vs +28.1, but TRT_SHORT +51.6 vs -32.7, RTH_FLUSH_SHORT +121.7 vs +53.8, IB_HIGH_FADE_SHORT +16.4 vs +11.7.

## Fix
`MTM_CLAUSE_V2`: a MARK_TO_MARKET exit counts when `resolved_at <= expires_at + 5 minutes` (5 minutes = resolver plumbing: 15 s poll, 60 s backstop, not a trading threshold). Still excluded: RECOVERY_MTM, MARK_TO_MARKET with no expires_at, late marks. Default since 2026-11-13 01:30 ET; `SETUP_STATUS_MTM=v1` restores the old rule for a comparison. The `real_setups` / `real_primary_setups` views are rebuilt from the imported filter (`scripts/migrate_real_setup_views_v2_20261113.mjs`); `scripts/test_real_views.mjs` passes.

## Effect (dry runs of both rules, nothing written, then the real run)
283 setup types: 2 status changes, both ACTIVE -> SUPPRESS on clearly negative real EV (CAM_S1_FADE_SHORT real N 47, -35.69; OR5_MID_FADE_SHORT N 118, -10.50, CI entirely below zero). THIN_N (DOW) 285 -> 263. Real N / EV move for every clock-exit-heavy type (major pivot long -145.93 on 6 -> -36.66 on 10; short -235.82 on 3 -> +118.38 on 8).

## Correction of a claim made in chat on 2026-11-12
The LIVE_ROSTER (`scripts/calibrate_live_roster.mjs`) never dropped clock exits; the claim that this 'alone keeps major pivot off the roster' was wrong. The roster is empty for every type: each candidate fails the Holm multiplicity correction across ~200 types (e.g. OPEN_DRIVE_LONG p 0.004 held back). Flush and defended setups are bet class CONTINUATION_LEGACY / UNCLASSIFIED (not monitor-only).

## Not changed here
The hand-copied MTM strings in older analysis scripts and the ML dataset (14 files) are historical tools, not the live score; any of them rerun later should import `REAL_TRADE_FILTER`. Unreachable targets are a separate fix (see OPEN_THREADS).

## Targets (written 2026-11-13 01:34 ET)
Target audit on real primary rows (share of trades whose favourable excursion reached the target): placeholder targets by design (liquidity pull, tell, POC rotation: clock exits) left alone. MAJOR_PIVOT_DEFENDED_BREAK (target 2.5 / 1.5 x ATR20, about 700-750 points, never hit) left alone on purpose: the 2026-10-19 exit recalibration (claim `major_pivot_exit_recalibration_trail_20261019`, the user's 'home-run' framing) tested trails and nearer targets and the walk-forward pick kept the far target with a long hold; its only problem was the scoring, fixed above. FAILED_SWEEP_REVERSAL_LONG/SHORT (250-point seed target reached by 3-4 percent of 184 real trades): `stage1-bar-history-seed` added to `PLACEHOLDER_STOP_METHODS` (server/services/setupEligibility.js), so the circuit breaker accepted the first real calibration: LONG stop 74 / target 40 (EV-sweep-real, still -71 dollars a trade at its best cell: the setup loses at any target, stays SUPPRESS; flagged for an implausible 1.85x skew), SHORT stop 71 / target 40 (corrected-resim, +15). OPENING_DRIVE_15MIN_LONG/SHORT carry the same seed but have too few real trades to calibrate; they wait. OPEN_DRIVE_SHORT is not a target problem (median favourable move 2 points). test_invariants: the same 189 standing FAILs with and without the change (no regression).
OPEN: the circuit breaker currently freezes about 60 setups' calibrations (pct_change_exceeded / implausible skew), e.g. IB_HIGH_FADE_SHORT attempted target 125.8 vs frozen 50, MONTHLY_VWAP_FADE_LONG/SHORT frozen at 100 vs attempted 41 / 60. Whether to re-baseline is a separate decision.
