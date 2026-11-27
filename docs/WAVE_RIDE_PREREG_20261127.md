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

## Amendment 1 (2026-11-27 ~14:55 ET, after Hydrogen High J147 critique FREEZE WITH AMENDMENTS; no outcome read)
All J147 amendments accepted (scratch/hydrogen_queue_reports/J147.md):
1. FLAG: F1 dropped as primary (2 OVN riders; descriptive only). PRIMARY flag F2 = instantaneous |close(t_last) - 18:00 ET Globex open| >= q x ADR20(t-1) in the wave direction (cv-118 close, causal prior-day ADR20 via profit_capture.compute_causal_adr20_map), q in {0.75, 1.00} (frozen); F3 = F2 on prior-close VIX1D/VIX top-tercile sessions (tournament.vix1d_high_latest_by_session, v2) as the counted split. 09:30-anchor variant descriptive.
2. RIDERS: B0-TAKEN STOP_TARGET_EXPIRY fires in the wave direction while the flag is on at their entry. Override arms ONLY when the original t1 is reached (never before; stop unchanged before t1): from t1 a trailing lock (lock f of the peak, f in {0.50, 0.75}, plus a strict T1-floor variant: the stop snaps to t1 and trails from there, cv-035), cv-030 gap fills, cap at min(expires_at, session end); hr-044 floors (>= 10 pt, 0.05 x ADR20). Report per family; STACK_VOL_BREAK_LIVE_* (own extendTarget), MAJOR_PIVOT (J142) and RTH_FLUSH (0.37R target) flagged in the table.
3. CONTROLS: riders as designed; the same override with NO flag (F2 false); matched-count random-flag placebo (>= 200) and a counter-direction wave placebo; identical-entry parity; bars_to_T1 <= 4 vs > 4 reported separately (overlap with velocity_fast_wider_target).
4. REPLAY: combined B0 via flip_stale_engine.simulate_session (hr-073), reporting B0 as-is AND a live-like sensitivity with no opposite-direction stacking + max 10 concurrent; same-direction concurrency, DLL hits, OFF_FOR_DAY / DAY_BENCHED overlap, pass race.
5. RTH primary (2 counted cells per q x f... list them at run time); Globex descriptive (N 15 / 6, hr-039).
6. CONFIRMATION: no sealed B0 corpus exists for this family; forward shadow log gated on N_acted (riders whose t1 is touched while flagged) >= 40, interim harm check at 20; MDE ~$30-50 per rider at 40-50.
