# VIX spike ONSET event study: does VIX spike BEFORE NQ moves, or WHEN a move finishes? (DRAFT prereg, 2026-11-25)

Status: DRAFT for Hydrogen High design critique (J72). No look logged, no outcome read. Becomes frozen after the critique is audited.
Family: `vx_spike_onset_20261125`. Script (to build): `scripts/vx_flow/vx_spike_onset.py`. Program: docs/VIX_OPTIONS_TEST_PROGRAM_20261124.md (J69 rank 2).
Origin (user, 2026-11-24): "it might be an expansion or spike or something that is the signal, not where the number stands"; "volatility tends to spike before a move happens, or when a move finishes"; "Why 30 minutes? That seems like a weird arbitrary number."
Already known (do not re-test): VX futures move WITH or ~1 min AFTER NQ on average (look 531); fixed 15/30-min VX changes, divergence, spike fade, flow, residual: null (rows 158-169); VIX1D / VIX predicts bigger DAYS (row 163).

## Data
VX front 1-min (ticks VXF26..VXF27, `vx_front(confirm_days=2)`: Juneteenth roll glitch fixed), NQ 1-min `price_bars_primary` (start-stamped, cv-118), `event_calendar` (CPI / NFP / FOMC). Explore 2026-06-15..2026-11-24. Sealed 2026-01-27..2026-06-14 (one look for this family, gatekeeper first). VX lag L = 15 (the user's delayed feed) primary, L = 0 secondary.

## Spike ONSET event (threshold-free, onset only)
z_t = (VX close - mean of the prior 60 VX 1-min closes) / sd of the same 60 closes, at minute t-1-L. k = trailing-20-session P95 of z for the same session type. ONSET at decision minute t when z_{t-1-L} >= k and z_{t-2-L} < k; 60-min cooldown; same VX contract over the whole window. (Mirror 'VIX collapse' onsets at P5: secondary.)

## Outcomes (one curve, not one horizon)
NQ path from t-1 (the last closed bar), vol-normalised by the trailing-20-session median of the same-length NQ close range at that clock hour: signed move S(h) and range G(h) for h = 5, 15, 30, 60, 120, 240 min, rest of session, next session. Before-the-event: R_pre = NQ close[t-1] - close[t-31], same normalisation.

## The two stories, tested together
- ARM A, 'spike BEFORE a move': onsets with a QUIET prior 30 min (|R_pre| <= trailing P50). Statistic: area under the excess-range curve G(h) over h = 15..120 min versus same-day non-overlapping QUIET control minutes with normal VX (|z| <= trailing P50, at least 120 min from any onset). Expect > 0.
- ARM B, 'spike WHEN a move finishes': onsets after NQ already dropped (R_pre <= trailing P20). Statistic: area under the signed rebound curve S(h) (long NQ) over h = 30..120 min versus matched NQ drops of the same R_pre quintile WITHOUT a VX onset (|z| <= P50), matched on session and VIX level tercile. > 0 = exhaustion (rebound), < 0 = continuation, ~0 = VIX adds nothing.
- Each arm: one statistic per session (RTH, Globex) = 4 primaries, Holm 0.10. The full curves (5 min .. next session) are reported descriptively so the user sees WHERE any effect sits.
- Inference: day-block bootstrap; centred day-label permutation placebo (block of 5 days, rule 8); thirds; top-5-days share (only meaningful when the total is clearly non-zero); event-day split (CPI / NFP / FOMC vs not).

## Questions for the critique
1. Is z over 60 min with a trailing P95 the right onset definition for 'spike / expansion', or should it be VX range expansion vs its own trailing range? One definition only (no fishing).
2. Are the arm controls right (same-day quiet controls for A; matched drops without VX onsets for B)?
3. Power: expected onsets per session type and the MDE of each AUC statistic.
4. Should 'VIX collapse' onsets (fear leaving) be a primary for the mirror story (NQ rally finishing)?
