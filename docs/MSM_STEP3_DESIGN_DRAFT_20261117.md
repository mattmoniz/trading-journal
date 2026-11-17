# Market-state model STEP 3 (Head 3: does the activity forecast make the EXISTING setups pay better?) — DESIGN DRAFT 2026-11-17, before Hydrogen High's critique; no outcome read

Plan docs/MARKET_STATE_MODEL_PLAN_20261116.md section 6 (Head 3) and 10 step 3. Head 1 status: the realized-variance activity forecast is confirmed out of sample three times; the wider library's +3% is confirmed on the sealed year, unresolved on the forward replay; the frozen boosted layer over-forecasts in calm markets (bias correction being designed, Hydrogen Medium job 8). Guardrails from Hydrogen's post-spend review: judge in DOLLARS against both ridge(B + sigma) and no-Head-1 baselines; report ex-FOMC / NFP and ES-missing splits; bars strictly before floor(fired_at) (cv-010, cv-118); $2 round trip; 1 MNQ.

## Data (inventory 2026-11-17, cluster primaries only)
| era | BACKFILL (proxy, re-implemented detectors) RTH | days | real fires (ACTIVE + SHADOW) RTH |
|---|---|---|---|
| explore 2023-03..2025-05-16 | 3,541 (127 setup types) | 126 of ~535 | — |
| sealed 2025-05-17..2026-06-14 | 7,660 (128 types) | 267 | — (setup results there were mined by Gemini looks 337-340: consistency check only) |
| forward 2026-06-15.. | 544 | 29 | 6,759 on 93 days (ACTIVE 1,031 + SHADOW 5,728) |
Globex: BACKFILL 350 / 3,420 / 362, real 3,055 (separate model later; RTH first, hr-002).
BACKFILL rows come from older backtest scripts that RE-IMPLEMENT detectors (scripts/backfill_unified_levels.mjs and others; cv-067 / cv-068 record they can differ from live), so they are a PROXY of the action menu, not the live menu. The golden replay (scripts/replay/) runs the real route but cannot time-travel the database (SQL NOW / CURRENT_DATE), so it cannot regenerate history. Therefore: DESIGN and TRAIN on BACKFILL, JUDGE only on the forward REAL fires.

## Three candidate uses of Head 1, each a separately counted question
U1 SKIP / SIZE: skip (or halve) a fire when the forecast says the next hour's range is too small for the setup's own target to be reached (ratio target distance / forecast range above a cutoff learned on BACKFILL), or too large for its stop (stop distance / forecast range below a cutoff).
U2 STOP / TARGET SCALE: replace the recorded stop / target with ones scaled to the forecast range u (the payoff-shape thread's V2 / V3 / VR arms used the 60-minute RANGE; this uses the confirmed forecast instead), judged with scripts/lib/exitSim.mjs (the one exit simulator, hr-022).
U3 META-LABEL: a model predicting the fire's own dollar outcome from Head 1's outputs + setup family + the C1-C6 library, take / skip by expected dollars after costs (the old meta-labeler failed: its lessons — monotone quintiles, unseen-trade value — are gates here).
Event windows (FOMC / NFP, docs/EVENT_WINDOW_PLAN_20261115.md) enter as a split of every use, and as one candidate rule of U1.

## Evaluation sketch (for the critique)
Head 1 forecasts at each fire's time computed by the SAME code (features at floor(fired_at), the deployed learning-policy track, bias-corrected if job 8 adopts it). Cutoffs / models chosen on BACKFILL explore + sealed with purged CV by date; one frozen rule per use; the verdict = ONE read on forward real fires (ACTIVE + SHADOW, REALISTIC fills, day-blocked CI, paired vs the recorded behaviour of the same fires), each use its own counted test (3, Holm 0.10), with power stated beforehand (about 93 days now; the read waits until the forward era reaches a pre-stated N if the MDE is too large). The Read-2 date of the payoff-shape thread (2027-01-08) overlaps U2: coordinate so the same forward fires are not judged twice by different frozen rules without a family count.

## Open questions for Hydrogen High
1. Is BACKFILL usable at all for training (proxy mismatch), or should cutoffs be set from first principles (e.g. the setup's own target vs the forecast range) with NO outcome-based tuning, and judged forward only?
2. Which of U1 / U2 / U3 first (one test at a time, Hydrogen's focus advice of 11-16)?
3. ACTIVE vs SHADOW: pool, or judge on ACTIVE only (real orders) with SHADOW as support?
4. The minimum forward N for a meaningful read and whether to wait.
