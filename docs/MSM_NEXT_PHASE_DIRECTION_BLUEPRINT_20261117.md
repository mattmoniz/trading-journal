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
