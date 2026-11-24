# Pre-registration: "don't buy here" warning: skip long level fades right after a downside delta-absorption pattern (2026-11-24)

Status: FROZEN 2026-11-24 before any outcome is read. User: "run the test". Origin: the delta-absorption Phase 1 (look 490) showed fading DOWN-pushes (longs) at -9.14 / trade vs shorts +2.52 (descriptive, post hoc). This asks a different question: does the pattern carry information for the system's EXISTING long level fades?

## Definitions
WARNING: any candidate from the audited detector scripts/delta_absorption_p0.py#detect_session_triggers, side LONG (price pushed down through one of the 10 levels with heavy selling delta <= P15, stalled, pace <= P33, snapped back with buying delta), its own cooldown disabled, the 0.12 ADR20 stop cap kept (C4 fallback variant, unchanged). Causal: the warning is known at the END of its snap bar m (en[m]) and stays active for 30 minutes. Any level.
POPULATION: active_setups rows, setup_type ~ '_FADE_LONG', is_rth, is_cluster_primary, actual_pnl not null, fired_at inside a session where the detector has its 20-session warm-up. A row is WARNED if some warning has en[m] <= fired_at (as stamped, cv-121) < en[m] + 30 min. Rows keyed by id (cv-023).
  Explore (screen, synthetic): origin_status BACKFILL, 2023-04-12..2025-05-16, the REAL_TRADE_FILTER basis exclusions (stale / bad bars / stale levels / late fill / MTM v2) with BACKFILL in place of ACTIVE/SHADOW.
  Forward (confirmation, real): REAL_TRADE_FILTER (scripts/backtest_setup_status.mjs), 2026-06-15..2026-11-13 (500V bars end 11-13; detection starts after 20 warm-up sessions).
Sealed 2025-05-17..2026-06-14 never read.

## Statistic and pass rule
diff = mean actual_pnl(WARNED) - mean actual_pnl(UNWARNED); day-block bootstrap (B 10,000, seed 20261124; days resampled, both groups together); one-sided p = share of draws with diff >= 0. Skip value per trade of the whole book = -sum(WARNED pnl) / N (hr-062: sum / N, bootstrap only for the CI).
PASS (decided on the FORWARD read only): forward WARNED mean < 0 AND forward diff < 0 with one-sided p < 0.05 AND the explore diff < 0 (sign). Explore and forward are each read once (looks logged before the export).
Reported, not gating: N warned per window, MDE80 of diff, the mirror placebo (SHORT-side warnings applied to the same long fades: expected no effect), ACTIVE vs SHADOW split, before / after 2026-10-11 (hr-061), same-level-only warnings.
Next-step tree (co-022): PASS -> a log-only shadow tag on live long fades, then a Sim1 skip on the user's go. FAIL -> parked with the numbers; no re-tuning of the window or thresholds.

## RESULT (2026-11-24, looks 493 / 494, claim absorption_warning_long_fade_skip_20261124, scratch/delta_absorption_20261124/absorption_warning_result.json)
FAIL. The warning is rare: 33 of 896 explore BACKFILL long fades (12 days) and 22 of 2,286 forward real long fades (8 days) (rows outside a warmed-up detector session: 249 / 95, excluded).
Explore: warned -21.63 vs unwarned -18.32, diff -3.31 [-75.0, +53.8], p 0.45. Forward: warned -14.50 vs -1.35, diff -13.15 [-56.9, +25.6], p 0.23, MDE80 about 46: NOT SHOWN, too thin.
Not specific: the mirror placebo (UP-push absorption warnings applied to the same long fades) is as strong forward (-19.01 on N 59, p 0.08), and the forward sign flips across the 2026-10-11 boundary (-40.92 on N 13 before, +23.67 on N 9 after). Best case the skip saves about +0.14 per book trade. Parked; no re-tuning (prereg).
