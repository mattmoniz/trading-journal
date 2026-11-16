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
