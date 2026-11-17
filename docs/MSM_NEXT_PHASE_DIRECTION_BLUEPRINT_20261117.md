# MSM next phase: direction engine blueprint (QUEUED; starts after the Head 1 project wraps)

Status: QUEUED 2026-11-17 by the user ("after we wrap this project up ... this will be the next phase that will help with direction but ignore my setups all together but fit nicely into what you're currently building"). Not started. Same discipline as Head 1: Hydrogen High design critique first, prereg + frozen hashes, Hydrogen Medium worker jobs audited, sealed look spent once, forward read.

It becomes **Head 2 (direction / payoff)** of docs/MARKET_STATE_MODEL_PLAN_20261116.md, run on the same engine (tick store, labels, purged CV, ledger), ignoring the user's setups (no active_setups inputs or populations).

## The user's blueprint (verbatim, from a Gemini conversation)

Role: Senior Quantitative Developer ... mid-frequency algorithmic trading system for NQ/MNQ futures. Beelink mini PC; Sierra Chart (Package 11 standard depth/volume) via DTC. No retail indicators; edge from microstructure, continuous order-flow pressure, spatial liquidity density, statistical rigor.
1. Continuous Alpha Score in [-1, 1] from: Order Flow Imbalance (Cont-Kukanov "Puhle" 2014: net change of passive limit orders at best bid/ask); cross-asset ES-NQ order-flow micro-divergence ("rubber band"); Hawkes exponential-decay arrival rates of market buys vs sells (stop cascades).
2. Spatial friction via KDE of volume-at-price; gradient at live price; multiplier 0.5-1.5 that penalizes moving into high positive gradient (HVN) and amplifies into negative gradient (LVN).
3. FFD fractional differencing, minimum d passing ADF.
4. Triple barrier with EWMA-sized barriers; both barriers in the same window -> stop (-1).
5. Meta-labeling: primary = spatially adjusted alpha crosses its 90th/10th percentile; secondary XGBoost predicts true/false positive only (probability filter + position sizer).
6. Purged walk-forward CV, embargo = vertical barrier length, scaler fit on train only / rolling i-1.
7. asyncio FSM to the DTC socket: Idle (alpha + HMM regime) -> Armed (XGB prob > threshold) -> Execution (quote best bid/ask, requote every 400 ms, give up after 3 ticks adverse) -> Managing (fills/cancels, lockout until flat).

## First map against what exists (Claude, 2026-11-17; to be challenged by Hydrogen High)

| Phase | Already built / known | Gap or issue to resolve |
|---|---|---|
| 1 OFI | — | True OFI (Cont, Kukanov & Stoikov 2014, "The Price Impact of Order Book Events"; the blueprint's "Puhle" is a misattribution) needs best bid/ask QUEUE SIZES. The .scid tick files have trade side and bid/ask prices, not queue sizes. Sizes exist only in the .depth files: ~190 NQ files on disk (June 2026 on), so OFI rests on ~100 sessions, not the 2023-2025 explore years. Design decision: OFI-on-depth window vs a trade-side proxy on the full history. |
| 1 ES-NQ divergence | C6 ES divergence in features2 (state, minute level) | Sub-minute lead-lag as a trigger was ruled untradable with a ~15 s order path (plan v2 "not taken" #2); re-check that latency for a Python path. |
| 1 Hawkes | Hawkes decays in C3 (features2) | Split buy vs sell intensity explicitly. |
| 1 combining into one score | — | The weights must be LEARNED (inside CV), not hand-set; a hand-weighted composite is a static threshold (hr-003). |
| 2 KDE spatial | C4 structure levels; computeProfile rule hr-021 | Tick data gives exact volume at price; KDE bandwidth must be chosen in CV; the 0.5-1.5 multiplier mapping must be learned or tested against the un-multiplied score. |
| 3 FFD | Built and tested in step 2: added nothing (-0.13%, look 397) | Re-test in the direction setting as an ablation, do not assume. |
| 4 Triple barrier | labels.py trade_label, stop-first ties, REALISTIC/STRESS fills | Done; reuse. |
| 5 Meta-label | Head 3 design; cv.py model classes (ridge/LightGBM) | XGBoost vs LightGBM is an implementation choice; primary threshold percentiles must be rolling. |
| 6 Purged WF CV | cv.py purged date blocks + embargo, train-only Prep | Done; reuse. |
| 7 Execution FSM | Real DTC order path already exists in server/services/sierraChart (kill switch, reconciliation, fill sanity, harness cv-115) | A second, Python order path would duplicate it (one source of truth): route approved signals through the existing path. 400 ms requote chasing with 1 MNQ and $2 RT needs its own fill-model test first. "HMM regime" is undefined in the blueprint. Any live wiring = three-phase review (hr-031) and the user's go. |

Prior evidence to face honestly (plan line 7): direction from order flow has failed repeatedly here (7 claims) and book depth too (3 claims). The new phase must state what is DIFFERENT (continuous score + spatial map + meta-label, learned weights, tick-exact labels) and test that difference, not re-run the old tests.

## First steps when it starts
1. Hydrogen High design critique of this blueprint + the map above.
2. Data check: .depth coverage per date, queue-size fields, OFI computable per second; ES depth?
3. Prereg v1 (Head 2) with the read rule, then build on scripts/msm/.

## Design critique round 1 — Hydrogen High, 2026-11-17 12:53 (scratch/hydrogen_msm_head2_design_review_20261117.md)
Claude audit: sealed-window claim checked (plan section 2 line 25: one sealed spend per head for Heads 1-2; Head 1's spend, look 402, read activity labels only); cv.py / features2 names exist; box arithmetic (1u stop / 2u target has zero gross EV under a martingale, SD 1.41u) correct.

**Taken:** composite weights learned inside cv.py (two rows per event, side-aligned signed inputs, alpha = E[USD|long] - E[USD|short]); true CKS OFI from .depth only, with the CLEAR_BOOK 10-minute re-snapshots excluded from the deltas; trade-side imbalance is NOT called OFI (it would re-run 7 failed tests); signed Hawkes split by aggressor at 10/60/300 s; causal KDE (prior 1/5/20 same-contract sessions + today so far), bandwidth chosen in inner CV, the KDE gradient enters as a learned side-aligned interaction; triple barrier + purged CV reused; Head 1's forecast as an input, not as the barrier size (R1 calibration drift); the primary must beat a random-direction placebo, momentum+vol and a no-flow/no-KDE model BEFORE any meta-label is fitted; RTH and Globex separate from Stage 1; splits: tick-only explore 2023-03-07..2025-05-16, sealed 2025-05-17..2026-06-14 (Head 2's one spend), depth-OFI explore = 2026-06-15..2026-11-17 with a fresh 60-session forward read; execution only through the existing Node DTC path.

**Kept as tested ablations rather than cut (user blueprint items are tested, not assumed — feedback_rigor_must_not_rewrite_idea):** the 0.5-1.5 KDE multiplier = the learned KDE interaction (M_spatial vs M_flow_es); FFD = one ablation slot; "HMM regime" = one causal (forward-filtered, never Viterbi) 2-state HMM on 1-min returns as an ablation input in Stage 2; the 400 ms maker requote loop = tested in a .depth+.scid FIFO queue simulator (Stage 5) against REALISTIC market entry before any wiring.

**Staged plan (adopted, MDEs and odds are Hydrogen's guesses):** 0 data & parity (no labels) -> 1 depth-OFI decay, one look, OOF IC after a 15 s delay, kill if no IC at T >= 60 s or gross move < USD 2 -> 2 tick-only primary on explore (prereg v1), kill vs placebo / momentum+vol / STRESS / halves -> 3 meta-label only if 2 passes -> 4 sealed spend -> 5 fill sim + 60-session forward. Overall odds of a live profitable 1-MNQ directional edge: ~5-10% (GUESS).

## User addendum 2026-11-17 ~14:35 ET: Micro-Price Divergence (fourth Phase 1 alpha input; user: "Please add this to your phase2 idea we have tabled")
User's text (from a Gemini conversation, condensed verbatim): "add a fourth metric to Phase 1: The Continuous Alpha Signal ... Micro-Price Divergence to measure the gravitational pull of resting liquidity. Micro-Price = (Best_Bid_Price * Best_Ask_Size + Best_Ask_Price * Best_Bid_Size) / (Best_Bid_Size + Best_Ask_Size). Calculate the continuous divergence between the actual Last Traded Price (or standard Mid-Price) and this Micro-Price. Normalize this divergence into a -1.0 to 1.0 oscillator. If the Micro-Price is significantly higher than the traded price (heavy bid liquidity), it should exert positive (Long) pressure. If lower, negative (Short) pressure. Update the aggregation formula for the Continuous_Alpha score to include this alongside OFI, Lead-Lag, and the Hawkes process." Rationale given: the meta-model should learn that when price tries to drop but the micro-price refuses to (bid held), a short is a trap and is vetoed.

**Where it fits (Claude):**
- DATA: needs best bid / ask QUEUE SIZES. .scid has none (its BidVolume / AskVolume are traded volume by aggressor), so this is a DEPTH-ERA input (2026-06-15 on, ~119 usable dates, job 12 inventory), built in **Stage 1 next to CKS OFI** from the validated book (claim depth_book_valid_ms_resolution_20261117; scratch/msm/head2/stage0/bbo_<date>.parquet already holds bid_px, bid_qty, ask_px, ask_qty per BBO change). It cannot enter the tick-only Stage 2 run (2023-2025 has no queue sizes); it joins the combined direction model in the depth era (Stage 1 read, then the combined model with its own prereg and the fresh 60-session forward read).
- DEFINITIONS (exactly the user's formula; normalization is scale-free, no fixed constant, hr-003):
  - micro = (Pb Qa + Pa Qb) / (Qb + Qa); mid = (Pb + Pa) / 2; half-spread s = (Pa - Pb) / 2.
  - mp_div_mid = (micro - mid) / s = (Qb - Qa) / (Qb + Qa): already a -1..+1 oscillator (it is the top-of-book queue imbalance), + = heavy bid = long pressure, as the user specified.
  - mp_div_last = (micro - last) / s, clipped to [-1, 1] (last = last trade price before t): the user's "vs Last Traded Price" variant; captures "price printed down but the book did not follow".
  - Time aggregation (learned weights, not hand-set): value at t, mean over the last 1 / 5 / 30 s (time-weighted over BBO states), and its change over 5 / 30 s ("stubbornness": price moved but micro did not).
  - Stoikov's (2018) refined micro-price (expected mid conditional on imbalance and spread) = a tested ablation slot, not the main input (the user's formula is the registered one).
- AGGREGATION: enters the Continuous Alpha as LEARNED inputs inside cv.py (round-1 critique: weights learned, never a hand-weighted composite). Mirror class: NEGATED (reflecting price swaps bid and ask, so imbalance changes sign). The "trap veto" is a Stage 3 meta-label question (secondary model on the primary's fires), registered there.
- CAUSALITY: state strictly before the decision second (depth stamps are millisecond-only, so use states with ts < floor(t) - 1 ms margin); exclude transient crossed / pre-open locked states, snapshot rebuilds and stall intervals (job 14 guards); stitch two UTC-date files per ET session.
- HONEST PRIORS to test against, not assume: top-of-book imbalance is among the best-documented short-horizon predictors in the literature (seconds), but on NQ the effect may decay faster than our ~15 s order path; Stage 1's decay check (IC by horizon after a 15 s delay, kill if none at T >= 60 s) applies to it exactly as to OFI. It overlaps OFI (both read the touch queues): report it alone, OFI alone, and both, so the result says which carries the information.
