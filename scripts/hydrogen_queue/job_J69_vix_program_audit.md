(Hydrogen HIGH) JOB J69: REVIEW-ONLY AUDIT of today's VIX / options tests. Claude 2026-11-24. Under 75 minutes. No worktree: write only the report. Do NOT compute any NQ outcome on any window and do NOT touch the sealed windows; reading code, preregs and JSON reports is fine.

## The user's request (verbatim)
"Have hydrogen check what you just tested and if you tested it correctly or appropriately."
And their challenges to Claude, which you must answer on the merits:
- "What makes you think that the Vicks level is gonna predict the next 30 minutes? Why 30 minutes? That seems like a weird arbitrary number, and it might not be a Vicks level; it might be an expansion that or spike or something that is the signal not necessarily where the number stands today or at this very moment."
- Earlier: VIX "tells us when its ready to boogie"; "its played with based on the options that derive it"; VIX "spikes before a move happens, or when a move finishes".

## What was tested (register rows 158-169 in docs/IMPROVEMENT_REGISTER_20261104.md; program docs/VIX_OPTIONS_TEST_PROGRAM_20261124.md; code scripts/vx_flow/)
| Row | Test | Prereg | Report | Verdict |
|---|---|---|---|---|
| 158 | VX aggressor trade flow -> NQ 30-min | docs/VX_FLOW_LEAD_NQ_PREREG_20261124.md | reports/vx_flow_lead_nq_* | explore pass, sealed flipped: NOT CONFIRMED |
| 159 | VIX divergence (NQ 60-min extreme w/o VX confirm) + VX 30-min spike fade -> NQ 30-min | docs/VX_TRIGGERS_NQ_PREREG_20261124.md | reports/vx_triggers_nq_explore_2026-11-24.json | NOT SHOWN |
| 160/162 | 'ready to boogie' (VX 30-min rise >= P90 while NQ quiet) -> next-hour range; 1a same-day control | docs/VX_BOOGIE_BREAKOUT_PREREG_20261124.md, docs/VX_BOOGIE_1A_SAMEDAY_PREREG_20261124.md | reports/vx_boogie_* | cross-day +10%, same-day ~0: DAY-level only |
| 161 | SqueezeMetrics GEX terciles -> NQ range / trend | docs/GEX_REGIME_NQ_PREREG_20261124.md | reports/gex_regime_nq_explore_2026-11-24.json | raw yes, controlled for VIX no |
| 163 | VIX1D / VIX (prior close) -> next RTH range and Globex night | docs/DAILY_OPTIONS_DOORS_PREREG_20261124.md | reports/daily_door2_* | CONFIRMED (explore +25% / +31%, sealed +31% / +37%) |
| 164 | OPEX pin / release | same | reports/daily_door3_explore_2026-11-24.json | NOT SHOWN |
| 165 | VXN / VIX, VVIX / VIX | same | reports/daily_door4A_explore_2026-11-24.json | NOT SHOWN |
| 166 | VIX 20-day stretch -> NQ 1 / 3 / 5 sessions | same | reports/daily_door6_explore_2026-11-24.json | NOT SHOWN |
| 167 | route fade vs follow fires by VIX1D / VIX tercile (+ 1-min ROC strength) | docs/VIX1D_ROUTING_FIRES_PREREG_20261124.md | reports/vix1d_routing_fires_explore_2026-11-24.json | NOT SHOWN (pooled RTH +9 = period mix) |
| 168 | VIX thin side, trade proxy (+ flow x thin) | docs/VX_THIN_SIDE_NQ_PREREG_20261124.md | reports/vx_5A_explore_2026-11-24.json | NOT SHOWN |
| 169 | beta-residual VX surprise | docs/VX_BETA_RESIDUAL_4B_PREREG_20261124.md | reports/vx_4B_explore_2026-11-24.json | NOT SHOWN |
Your earlier reviews today: scratch/hydrogen_queue_reports/J67.md, J68.md.

## What to deliver (/home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J69.md)
1. Plain-English verdict for the user first (6-8 lines).
2. CORRECTNESS: per row, any code bug, lookahead, misalignment, wrong filter, wrong normalisation, or a statistic that does not test the stated hypothesis. Cite file:line. Say clearly 'no defect found' where that is the case.
3. APPROPRIATENESS, answering the user's challenges directly:
   a. Horizons: 30 min was used for rows 158, 159, 168, 169 and 60 min for 160 / 162 / 169-O1. Was that arbitrary? What horizon(s) would the user's mechanism imply (VIX spike -> expansion / exhaustion), and how should a test cover several horizons WITHOUT fishing (e.g. one pre-registered event-study curve 5..240 min + rest of session + next day judged by a single joint statistic)?
   b. Signal definition: which tests used the VIX LEVEL vs a CHANGE / EXPANSION / SPIKE? (Claude's own reading: intraday tests used changes over fixed 15 / 30-min windows; daily tests used the level as a control and VIX1D / VIX as a ratio.) Is a fixed-window change the same as the user's 'expansion or spike'? Propose a definition of a VIX expansion / spike EVENT that matches the user's words (e.g. VX breaking out of its own band / Bollinger, VX realized range expansion vs its own trailing range, a VIX9D or VIX1D jump), causal and threshold-free (trailing distributions only).
   c. 'Spike before a move vs when a move finishes': design one test that separates the two (event study of NQ before and after the VIX event: did NQ already move, does it continue, does it reverse) with the right controls (same-day / matched non-events, VIX level, event calendar).
4. Anything else Claude got wrong or missed today, and whether any parked row deserves a rerun under a better design (say which, and why it is not fishing).
5. A short ranked list of the next 3 tests you would run.
