# Level fades after a down week (2026-12-17, register row 662; explore, ONE counted test; later window held back)

**Asked:** the user 12-17 'What else should we check thats shadow that could benefit from these rules'.
**Lead:** row 647 (CONFIRMED on held-back 2010-16): cash days after a DOWN week are more one-way; rows 652 / 661: with-the-move trades earn more then. A level fade bets AGAINST the move at a level, so the same mechanism says fades should earn LESS after a down week (and more after an up week: row 659's lean, bigger up weeks choppier).

**Data:** this system's own RTH level-fade rows (`setup_type ~ '_FADE'`, `is_rth`, `origin_status = 'BACKFILL'`, `is_cluster_primary`), `actual_pnl` dollars, trade dates 2023-11-16..2025-05-16 ONLY (the export stops there; 2025-05-17..2026-07-28 is held back unread for one later look on the user's go). Week flag = row 647's `down_week_one_way_vault.days('NQ','calib')` (prior ISO week, same contract, >= 4 sessions). No blind-listed types are fades.
**Frozen reading (ONE counted test):** dollars a trade after DOWN weeks minus after UP weeks, pooled, whole ISO weeks resampled 3,000. **PASS** = < 0, one-sided p <= 0.05, both halves (split at 2024-08-01) < 0.
**Described:** long vs short fades; by family (top 10 by N); after big up weeks (row 659's cut) vs other up weeks.
**If PASS:** propose a down-week SKIP (or up-week only) gate for level fades -> one held-back look at 2025-05-17..2026-07-28 on the user's go, then the B0 replay (hr-073: fades sit behind the trade-prevention family). **If NOT SHOWN:** the week does not move the fades.
