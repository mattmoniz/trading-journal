# L1 live gate on Sim1: no level fades while price holds outside value (design, 2026-11-27 ~20:45 ET)

User direction (2026-11-27): "I want one to reflect all the best updated version of the model in live" = Sim1 runs the best current B0, and the B0 chart shows exactly what Sim1 trades. Go for L1 on Sim1 (L2 stays forward-tracked: it cost -$872 in Oct-Nov).

Evidence (EXPLORE, post hoc, look 619, verified live-like engine, every live gate on, 2026-07-09..11-25): book -1,519.95 -> -200.45 (+1,319.50), H1 +447.50 / H2 +872.00, drop-best-day +973.50, Oct-Nov +576.50, max DD 11,038 -> 9,658, trades 890 -> 771. A lead, not a confirmed edge; the forward read (prereg Amendment 4) still decides whether it stays.

## Rule (frozen = prereg Amendment 4 L1)
Refuse the Sim1 order for a fire whose bet_class is VALUE_FADE or GLOBEX_LEVEL with sim_exit_model STOP_TARGET_EXPIRY when the causal va_ib regime at the fire is EXPANSION (either direction). The row stays a shadow row with suppression_reason GUARD_EXPANSION_FADE (21 chars; cv-071 check the column width) so the app shows every blocked fade and its outcome.

## One implementation (hr-022)
The regime comes from the SAME Python function the research uses (setup_capture_landing.compute_causal_va_ib) via a small local sidecar (pattern: tellContextServiceManager.js), not a Node rewrite. Endpoint: regime at (fired_at, session) from DB bars ts < floor(fired_at) (cv-118, both bounds cv-009) and the prior RTH value area (developing_value_log). Fail-OPEN on sidecar error / stale bars (the trade goes ahead, an alarm is logged): this gate is an improvement, not a safety stop.
Pre-req fix found while reading: for RTH fires the consecutive-close count runs back past 09:30 into the prior evening's Globex closes; restrict the RTH count to bars at or after 09:30 in the shared function, then re-run the L1 replay (new look) before going live.

## Wiring
- sim1SwitchGate (the shared entry chokepoint, after the day switch and off-for-the-day), behind env SIM1_EXPANSION_FADE_GATE (default false); add GUARD_EXPANSION_FADE to the guard reason set.
- bet_class + sim_exit_model in Node from the SAME mapping fire_sim uses (extract_fires.mjs / setupTypes): import it, do not copy.
- docs/TRADE_PREVENTION_REGISTER.md row (hr-073), MODEL_CHANGELOG, ARCHITECTURE.
- B0 parity: tournament / unified_account apply the same gate (same Python predicate) when the live flag is on, and the card moves onto the verified live-like engine (opposite-direction block), so chart == Sim1.

## Tests
Unit: predicate on hand-built rows; sidecar regime == research function on 50 historical fires (parity, hr-040); fail-open path. Order-path harness: a GUARD_EXPANSION_FADE fire places no order and writes its shadow row; non-fade and BALANCE fires unchanged; flag OFF byte-identical. Review: Opus (effort xhigh; Hydrogen out of quota). Then flat restart with the user's go before Sunday 2026-11-29 18:00 ET.
