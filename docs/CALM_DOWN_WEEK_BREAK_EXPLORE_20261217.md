# Break and run after CALM vs PANICKY down weeks (2026-12-17, register row 658; explore, ONE counted test)

**Asked:** the user 12-17 'No 1 sounds good and continue' (hunch 1 after row 657).
**Lead:** row 657 (described only): inside down weeks, days after a CALM decline (implied vol fell over the week) were the most one-way (0.529, 429 days) vs after a panicky one (vol rose: 0.494, 1,417 days). Same years, so this is explore on a lead the data already suggested.

**Data:** row 644's explore book exactly (`break_down_week_vault`: house break book `older_years_checks.book`, NQ and ES 'calib' 2016-09..2025-05, `week_flag`, `diff()`), only trades after a DOWN week; calm = the prior ISO week's last VXN (NQ) / VIX (ES) close below the week before (row 657's `vol_up_by_week`).
**Frozen reading (ONE counted test):** row 644's `diff()` with calm as the flag: calm minus panicky dollars a trade (side and market taken out, whole ISO weeks resampled 4,000). **PASS** = one-sided p <= 0.05 and both halves > 0. Described: the four cells (down / up week x calm / vol-rising), NQ and ES apart.
**If PASS:** break and run's gate could prefer calm down weeks; a 2010-2016 one-look only on the user's go. **If NOT SHOWN:** the gate stays the plain down week.
