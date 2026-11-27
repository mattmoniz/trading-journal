# Wave ride: when a large move is flagged underway, same-direction trades from OTHER setups ride it (one-time target override) - prereg DRAFT (2026-11-27)

Family `wave_ride_20261127`, register row 208. Status: DRAFT, awaiting Hydrogen High design critique (J147). No outcome read.

## The user's idea (verbatim)
"If we also have other trades that happen beyond that would benefit from the larger move that's now been sort of flagged but are triggering under different circumstances, can we bring them along for the ride for an increase profit and hijack those stops and targets just on a one-time basis because they're catching the larger wave."

## Context (cite)
- Large-move forecast that holds up: prior-close VIX1D/VIX top tercile -> NQ day range +25-35% (claim iv_0dte_vix1d_nq_20261124).
- Amendment 7 (docs/PROFIT_CAPTURE_PREREG_20261127.md): OVN run-ups reverse on high-VIX1D/VIX nights (lock helps), trend on calmer nights (descriptive, 11 trades).
- Wider target when velocity is fast: live recheck +$4.69/trade on N=419 (claim velocity_fast_wider_target_positive_provisional and the 2026-09-13 recheck) = regime-conditional target extension has worked before.
- Dropping targets on EVERY trade hurt (J139 / J143 TAKEOVER); exits overall are not the edge. So the override must be conditional on a causal wave flag, not general.

## Draft design (for critique; nothing frozen)
- WAVE FLAG (causal at each minute, cv-118): (F1) an open big-run trade (OVN, or any timed-hold B0 trade) has passed its 1.5R trigger and is still open; (F2) NQ has moved >= q x ADR20(t-1) in one direction since the session open / since a defined anchor, q from a data-derived frozen grid; (F3) F2 on a high-tercile VIX1D/VIX day. Direction of the wave = the direction of that move.
- RIDERS: any B0 fire (other setups) in the SAME direction while the flag is on, entered normally. Override (one time, that trade only): the fixed target is replaced by a trailing lock (arm at its original target or at k x risk, lock f of the peak, floor-preserving), its stop unchanged (variant: stop to breakeven once the original target is reached); a cap at the end of the wave session.
- Comparisons on the combined B0 replay (hr-073): riders as designed vs riders with the override vs the same override on same-direction fires with NO flag (does the flag matter?) vs random-flag placebo; capacity / DLL / opposite-direction interactions reported; RTH and Globex separately (hr-002, hr-039).
- Next-step tree: explore -> forward log -> live only with the user's go after the combined replay.
