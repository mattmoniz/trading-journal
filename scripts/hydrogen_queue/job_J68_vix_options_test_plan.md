(Hydrogen HIGH) JOB J68: DESIGN A TEST PLAN (critique + plan only; no builds, no outcome reads). Claude 2026-11-24. Under 60 minutes. No worktree: write only the report.

## The user's ask (verbatim): "ask hydrogen how to test all this"
Today the user has been pushing on VIX / options-market ideas for NQ. Their framing, in their words:
- "It also tells us when its ready to boogie" (VIX tells WHEN NQ moves).
- "Its not an isolated instrument. Its played with based on the options that derive it."
- "i want to know if theres anything to be said for vix depth drying up in a certain direction and where the market goes"
- After the first null: "I think you're too rigorous with this testing" (your J67 answer: not too strict, but the wrong data was tested; see scratch/hydrogen_queue_reports/J67.md).
The user wants a coherent plan for testing ALL of this, not one-off tests.

## What has been done today (read the files; all results are Claude-audited)
- Row 158 VX aggressor trade-flow lead: explore pass, SEALED confirm flipped sign -> NOT CONFIRMED. docs/VX_FLOW_LEAD_NQ_PREREG_20261124.md, reports/vx_flow_lead_nq_*.
- Row 159 VIX divergence (NQ new 60-min extreme without VX confirmation) + VIX spike fade: NOT SHOWN (explore only). docs/VX_TRIGGERS_NQ_PREREG_20261124.md, reports/vx_triggers_nq_explore_2026-11-24.json.
- Row 160 'ready to boogie' (VX 30-min rise >= trailing P90 while NQ 30-min range <= median): next-hour NQ range ~10% bigger than quiet + normal-VX control (delayed feed; RTH p 0.011, Globex p 0.0005); naive 30-min bracket breakout loses in both arms. Caveat: control is not same-day. docs/VX_BOOGIE_BREAKOUT_PREREG_20261124.md.
- Row 161 SqueezeMetrics S&P GEX (free daily CSV, data/external/squeezemetrics_DIX.csv, 2011..2026-11-23): low gamma = bigger NQ range raw (p 0.001) but zero once prior VIX + recent vol are controlled; GEX pct vs VIX Spearman -0.72. 26 negative-GEX days look like big trend days (thin). docs/GEX_REGIME_NQ_PREREG_20261124.md.
- DRAFTED, NOT RUN (looks 518/519 logged, no outcome read yet; you may redesign it): docs/VX_THIN_SIDE_NQ_PREREG_20261124.md. Part A = trade proxy for a thin side of the VX book (directional price impact per contract, 12 months of ticks); Part B = real VX book thin-above from .depth (only ~5 sessions, 3 RTH, from 2026-11-19 15:33 ET; ~20 by mid-December).
- Earlier (not today): VX contango gate on 2 years (no), VX / VIX1D liquidity-pull filters (no), VX level predicts NQ range (yes), NQ book depth asymmetry for direction (no, ~100 sessions; depth mostly echoed recent volatility, J52).

## Data available
VX front-month ticks with bid/ask volume 2025-11-27..now (VXF26..VXF27 .scid, causal volume-cross roll; code scripts/vx_flow/vx_flow_lead_explore.py). VX .depth from 2026-11-19 (exchange timestamps; feed is 15-min delayed for live use, so history can test lag 0 and lag 15). NQ 1-min bars 2022-12-14..now (price_bars_primary), NQ .depth ~100 sessions, ES 1-min (price_bars_es). CBOE daily VIX, VXN, VIX1D (2022-05..), VIX9D, VVIX (iv_daily_history). SqueezeMetrics S&P GEX/DIX daily. Real fires: active_setups (ACTIVE/SHADOW rows; hr-006/007 filters; fade vs follow setup families), fire_vx_tags (VX tag per fire since 2026-11-23). NO strike-level options data (SpotGamma shows today's levels free, no history; CBOE DataShop paid).
House windows: sealed 2025-05-17..2026-06-14 (one look per family); explore before 2025-05-17 (NQ only) and 2026-06-15..now. Ledger, Holm 0.10, day-block CIs, co-025 retire rule (2 powered nulls, MDE <= 0.015 ADR20).

## Candidate doors still open
1. VIX thin side (Part A proxy now, Part B real book at ~20 sessions).
2. Row 160 follow-up 'door 2': route fade vs follow-through setups by boogie state on real fires.
3. Monthly OPEX (3rd Friday) and VIX expiration (Wednesday before) roll-off: pinning before, release after.
4. 0DTE demand: VIX1D / VIX ratio as a same-day expansion / trend signal beyond VIX.
5. Strike-level gamma (zero-gamma level, call / put walls) as NQ levels: forward recording from SpotGamma's free daily chart?
6. VXN vs VIX (Nasdaq-specific fear vs S&P fear).
7. Anything you think Claude is missing given the user's 'options derive VIX' point.

## What to deliver (/home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J68.md)
1. Plain-English summary for the user first (6-8 lines): the plan in order and why.
2. A ranked plan: for each door worth testing, the exact hypothesis (mechanism, expected sign), the cleanest test design (signal, outcome, control arm, causality / lag, sessions RTH + Globex, windows explore vs sealed), the counted tests, a power estimate (events and MDE vs the 2-pt MNQ round trip), and the kill / promote rule. Say which doors to SKIP and why.
3. Your redesign (or OK) of docs/VX_THIN_SIDE_NQ_PREREG_20261124.md Parts A and B before any outcome is read.
4. How to make the doors work together without fishing: one family per door or a shared budget? Which ones should share the 2026-01-27..06-14 sealed window and which must be forward-only?
5. Anything the user can record or do in Sierra starting now so later tests have data (e.g. VXF27 depth before the 12-16 roll, VXN, ES depth, SpotGamma levels).
Read code and JSON reports freely; do NOT compute any NQ outcome on any window. Claude audits your plan, then runs it.
