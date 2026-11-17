# Scheduled-release windows: how the system approaches them (2026-11-15)

User: "I want the system to be aware of these dates in case of volatile events; trades minutes before or after an announcement can blow up quickly" and "the volatility is welcome as it provides edge but we need to know how to approach it".

## Built (all inert until a restart; default mode LOG)
- `scripts/event_window_profile.mjs --write` -> `event_window_profile`: per event type, the contiguous minute offsets where NQ 1-minute range beats a placebo 95th percentile (same clock minute, non-event days; outside the sealed window). 2026-11-15 result: CPI -2..+46 min, NFP -3..+54, FOMC -1..+119 (to the close). Release-minute range 7-12x normal.
- `server/services/eventBlackout.js`: `EVENT_BLACKOUT.mode` = LOG (default; records would-have-blocked rows in `gated_candidates`, gate `EVENT_WINDOW_LOG`, blocks nothing) or BLOCK (refuses NEW entries in the window). Hooked into the level-setup sweep (`orderSweep.js`) and the vacuum/turn entry loop (`strategyOrderCore.js`). Tell orders are paused and not hooked.
- `scripts/test_event_blackout.mjs`; calendar = `event_calendar` (CPI, NFP, FOMC only; PPI/PCE/ISM not loaded).

## Approach (decide from data, not from fear)
1. Watch which of our setups fire in the windows and how they do (`scripts/event_window_outcomes.mjs`, descriptive, look logged).
2. Per-setup or per-offset rule only if a clear split shows: size (not block), delay entry until the first minutes pass, or block only the pre-release minutes (positions held THROUGH a release carry the gap risk).
3. Open positions and resting limit entries at the release are separate decisions (stops can slip in a 12x minute); not touched.

## 2026-11-17 evidence from the market-state model (claim msm_news_timing_lead_20261117; explore, uncounted; pre-registered as a reported check of the sealed spend)
Against a realized-variance activity forecast, on the 15 explore FOMC days: an entry decided 13:00-13:59 ET holds INTO about 2.2x the forecast next-hour range (the current FOMC window starts only 1 minute before the release); the morning before 13:00 runs about 0.86x (quieter than forecast on 15 of 15 days: vol-scaled stops and targets are oversized then); 14:00-14:59 about 1.6x. NFP mornings carry about 1.15x into 09:30-10:30. These inform step 2 of the approach above (size / delay / block pre-release minutes) once the sealed check reads; no live change from this.
