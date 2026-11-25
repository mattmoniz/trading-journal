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

## FROZEN SPEC (2026-11-25, after Hydrogen J72 critique, audited by Claude; supersedes the draft sections above where they differ)
Adopted from J72 section 5 with these calls: Arm A primary uses h = 15..60 (equal-weight mean of G(15), G(30), G(60)), 60-min separation; Arm B is SECONDARY (its MDE ~22-68 pts cannot test a 2-pt edge) but is reported prominently with a structural bar of >= 0.25 x median range; collapse onsets secondary.
- Windows: explore session dates 2026-06-15..2026-11-24, all statistics (floors, P95, medians, terciles) warmed up ONLY on data >= 2026-06-15 (a session is scored once 20 prior sessions of its type exist); zero sealed-window reads. VX front `vx_front(confirm_days=2)`, closes forward-filled <= 30 min. L = 15 primary, L = 0 secondary.
- Decision minutes: RTH 10:00..14:59 (Arm A) / 10:00..13:59 (Arm B); Globex 18:30..08:29 (Arm A) / 18:30..07:29 (Arm B). NQ contract constant over [t-31, t+hmax-1]; VX contract constant over [t-61-L, t-1-L].
- Onset: z = (VX close[t-1-L] - mean of the 60 closes ending there) / max(sd of those 60, trailing-20-session median sd for the session type); k95 = trailing-20-session P95 of z; fire when z_t >= k95, z_{t-1} < k95, VX close[t-1-L] > close[t-2-L], >= 10 traded minutes in the 60, a trade in the last 5 minutes; 60-min cooldown per session-day.
- Rng_pre = NQ close range [t-31, t-1] / trailing median of the same at that (session type, clock hour); R_pre = signed version. G(h), S(h) = NQ close range / signed move over [t-1, t+h-1] normalised by the trailing (session type, hour) median of the h-range; h = 5, 15, 30, 60, 120, 240 + rest of session (descriptive).
- ARM A (PRIMARY, 'spike before a move'): onsets with Rng_pre <= trailing P50. y = mean(G15, G30, G60). Controls same day: Rng_pre <= P50, |z| <= trailing P50(|z|), >= 60 min from ANY onset (both sides), 60-min control cooldown. Statistic: mean over days of (mean onset y - mean control y). Primary cells: RTH, Globex at L15; Holm 0.10.
- ARM B (SECONDARY, 'spike when a move finishes'): onsets with R_pre <= trailing P20. y = mean(S30, S60, S120) (long NQ = rebound). Controls: R_pre <= P20, no onset in [t-60, t], z < k95, >= 120 min from any onset, 60-min cooldown; strata session x prior-VIX tercile x R_pre tail sub-bin (P0-7, P7-13, P13-20). Statistic: onset-weighted stratum difference; R_pre balance printed.
- Inference: day bootstrap 90% CI; PLACEBO (deviation from J72's day-label permutation, which has no meaning for a same-day paired design, hr-035): pseudo-onsets drawn from each day's own control pool, same count per day, 2,000 draws, centred p. Thirds, top-5-days share (only when the total is > 0), event-day split (CPI / NFP / FOMC).
- Gatekeeper before the single sealed look: Holm pass + placebo p <= 0.10 + all thirds > 0 + top-5 share < 0.45 + Arm A effect >= 0.10.

## First run (look 538): no primary passed (Arm A RTH +0.048 p 0.55, Globex +0.019 p 0.66). Secondary cells (Arm B negative, collapse RTH +0.106) flagged by Hydrogen J74 as artifacts.
## Amendment 1 (Hydrogen J74 review, 2026-11-25): (1) control exclusion around onsets was symmetric, i.e. it dropped controls that came BEFORE a future onset = conditioning on the future (spec flaw from J72, implemented as written); now causal only (exclude controls within the previous 60 / 120 min of an onset). (2) Arm A controls were not cleared of collapse onsets; now they are. (3) Trailing thresholds use 20 prior days that HAVE values (no partial warm-up on 1-19 days). (4) Globex window end 08:29 / 07:29 inclusive. Rerun on the same explore window as its own look.

## Amendment 1 result (look 539)
Primaries (Arm A, spike BEFORE a move, same-day): RTH -0.066 (CI90 -0.21..0.06, p 0.42), Globex +0.018 (-0.06..0.10, p 0.70): NOT SHOWN. Collapse onsets: RTH -0.022, Globex -0.047 (the first run's +0.106 was the overlap artifact J74 found). Arm B (spike WHEN a move finishes, secondary, structural bar 0.25): RTH +0.067 (p 0.74); Globex +0.303 (CI90 0.114..0.485, p 0.008). Caliper diagnostic on the same look (`scripts/vx_flow/vx_spike_onset_armb_caliper.py`: each onset vs controls in the same prior-VIX tercile with |dR_pre| <= 0.25, other days): Globex L15 +0.308 (day-block CI90 0.141..0.471, p 0.003, 109 / 116 onsets matched, R_pre -1.278 vs -1.228 balanced); Globex L0 +0.106 (p 0.23); RTH L15 +0.025, L0 +0.008.

## Amendment 2 (2026-11-25): FROZEN sealed confirm of ONE cell, written before any sealed data is read; Hydrogen J75 checks rule + code BEFORE the spend
Cell: Arm B, Globex, L = 15, causal controls (amendment 1), caliper-matched statistic exactly as `vx_spike_onset_armb_caliper.py --window sealed --frozen`: window 2026-01-27..2026-06-14 (all trailing statistics warmed up inside it; nothing from the explore window), VX `vx_front(confirm_days=2)`. PASS = mean caliper difference > 0 with day-block CI90 lower bound > 0 AND >= 0.25 x median (the prereg's structural bar). Anything else = NOT CONFIRMED (park: VIX intraday timing closed). If PASS: forward SHADOW tag on live Globex fires / a Globex 'long after a VIX-spike drop' shadow trigger prereg; nothing live without the user's go.

## Pre-spend check (Hydrogen J75): sealed look NOT spent; family CLOSED
J75 (explore-only checks): after a Globex VIX-spike drop NQ is flat (onset yB +0.044, raw S60 +3.1 pts); the +0.308 caliper gap is driven by matched controls falling (-0.264, -18.7 pts); the caliper bootstrap resampled only onset days (resampling all onset + control days: CI90 0.030..0.524, p 0.056); matches used future days (prior-day-only +0.19); one control day (2026-11-04) moves the estimate 0.31 -> 0.21; top-5 share 0.51; middle VIX tercile -0.21; the L15 > L0 gap comes from 13% of L15 controls that had an unseen live spike. Amendment 2's pass rule also lacked an absolute-long-edge condition. Decision (Claude, agreeing with J75): do not spend the sealed window; close intraday VIX timing for NQ.
