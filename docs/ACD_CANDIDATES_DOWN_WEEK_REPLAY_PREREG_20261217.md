# Open drive + bracket breakout after a down week, on a replay of the REAL candidate code (2026-12-17, register row 664; explore, ONE counted test; frozen before any trade is simulated)

**Asked:** the user 12-17 'Yeah, let's do that' (the faster route after row 663: replay the detectors on past bars instead of waiting a forward year).
**Lead:** rows 647 / 652 / 661: with-the-move intraday trades earn more after a DOWN week.

**Replay (outcome-blind build):** `scripts/edge_plan/acd_candidates_replay.mjs` rebuilds, minute by minute on completed bars only (cv-118), the inputs the OPEN_DRIVE and BRACKET_BREAKOUT branches read, and calls the REAL `buildAllCandidates()` (server/services/acdCandidateBuilder.js; no copy of its rules, hr-022), then applies the live path from candidate to row (gates, dead zones, fire-once). It must first match the live rows of 2026-07..2026-12 (parity table in its report) before any historical run counts. No live file is changed. STACK_VOL_BREAK_LIVE is NOT in this row (inline in the live route; needs an extraction + golden replay first; later row).
**Window:** NQ RTH sessions 2023-03-06..2025-05-16 (explore). 2025-05-17 on is held back unread.
**Trade:** each replayed event enters at its candidate entry (the completed bar's close), with the candidate's own stop / target and the live expiry rule for its type; 1-min bars after entry; a bar touching both = stop first; a stop already passed fills at the bar open (cv-030); MNQ $2 / point, $2 round trip (hr-005).
**Week label:** `down_week_one_way_vault.days('NQ','calib')` (row 647's flag, the same definition as the live `priorWeekDownFor`).
**Frozen reading (ONE counted test):** pooled over both setups, dollars a trade after DOWN weeks minus after UP weeks, whole ISO weeks resampled 3,000. **PASS** = > 0, one-sided p <= 0.05, both halves (split 2024-04-01) > 0.
**Described:** each setup apart; long / short; the four week x side cells.
**Caveat, stated before:** both rules use fixed-point distances (15 pt near the opening range, 5 pt beyond the bracket, fixed stop / target points) written for today's NQ; at 2023 prices (range ~1/2.5 of today) they fire and pay differently, so the level of P&L says little; the down-minus-up difference is the question.
**If PASS:** one held-back look (2025-05-17..2026-06-14) on the user's go, then a down-week gate proposal for whichever is live. **If NOT SHOWN:** row 663's forward log keeps running.

## Result 2026-12-17 15:22 (look 1758): NOT SHOWN, the wrong way round
- Replay (worker build, real buildAllCandidates): parity clean from 2026-11-12 (OPEN_DRIVE_LONG 7/0/0, OPEN_DRIVE_SHORT 22/8/0, BRACKET_BREAKOUT_SHORT 90/9/3 matched / replay-only / live-only; extras are re-fires after a row closed); earlier live rows depended on a live-only active-slot gate (fixed F06 2026-11-11), so they cannot be matched. Explore events 1,198 (343 first of the day, 855 re-fires).
- COUNTED: after DOWN weeks +$2.98 a trade (745) vs after UP weeks +$9.98; difference **-$7.00** (90% -14.7..+0.3), p 0.94; halves +0.1 / -11.6. 1,190 trades, 108 weeks.
- Each setup: bracket breakout -$0.49 down vs +$24.62 up (541); open drive +$8.10 vs +$5.90 (649, +$2.2, nothing). First trade of the day only (described): -$12.1 (342); bracket breakout -$12.7 vs +$31.9 (47), open drive +$4.3 vs +$11.3 (295).
- Read: the down-week lift seen in break and run / ODTE (rows 647, 652, 661) does not carry to these two detectors; bracket breakout leans the OTHER way. Caveats as stated before: 2023-25 prices with today's fixed-point stops / targets; the replay's own close-timing walk sets re-fires.
- Then: no down-week gate for either. Row 663's forward log keeps running.
