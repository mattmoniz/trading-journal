# MSM Head 2 STAGE 1 (depth era): design map — DRAFT for Hydrogen High critique (no labels read)

Started 2026-11-17 ~18:35 ET on the user's go ("Shall we start phase2 now? begin the same way as we did with phase 1"; read as option A of OPEN_DECISION msm_head2_next_after_stage2_20261117). Same opening as Head 2 / phase 1: map against what exists, Hydrogen High design critique, data check, prereg draft, synthetic harness, freeze, ONE counted look, review-only pass.

## Why Stage 1 now
Stage 2 (tick-only direction, explore 2023-2025) NOT PASSED (docs/MSM_HEAD2_STAGE2_RESULT_20261117.md, look 412): the flow models lean positive at 60 minutes (+6.5 USD per trade) but inside noise; the 15-minute cell is a powered null. The blueprint's remaining information source is the ORDER BOOK: queue sizes at the best bid and ask, which the tick files do not have. Stage 1 tests whether book-derived inputs carry direction that trade-side flow did not.

## The question (draft)
Do causal book inputs (CKS order-flow imbalance, the user's Micro-Price Divergence) predict the signed price move over horizons of 15 s to 30 minutes, measured AFTER a 15 s execution delay, by more than trade-side flow and momentum already do, and is the gross move large enough (>= 2 USD per 1 MNQ round trip, the blueprint's kill rule) to matter?

## Map: what exists vs what Stage 1 needs
| Need | Exists | Gap |
|---|---|---|
| Valid book | depth_reader OrderBook; scratch/hydrogen_msm/head2/reconstruct_stage0.py (audited copy in scratch/msm/head2/stage0/); claim depth_book_valid_ms_resolution_20261117 (3 dates, 99.9-100% ms-window parity) | 119 selected dates (scratch/hydrogen_msm/head2/depth_selected.csv; RTH on 104, gap-free RTH 98) not yet built; pure Python ~2 min/date, numba extractor scripts/depth_stageb/extract_heatmap.py reusable |
| BBO + sizes per update | bbo_<date>.parquet / ofi_<date>.parquet on 5 pilot dates (07-15, 08-20, 09-22, 10-23, 11-13) | build all dates; job 14 guards: drop transient crossed / pre-open locked BBO, handle the 1-2 backwards timestamps in 25 files, mask stall intervals, stitch two UTC-date files per ET session, 1 ms jitter at second edges vs .scid, never order depth vs trades inside one millisecond |
| CKS OFI | per-second e_n in the pilot | windows 1/5/30/60 s, normalized by rolling depth (causal) |
| Micro-Price Divergence (user addendum, blueprint last section) | definitions written: mp_div_mid = (Qb - Qa)/(Qb + Qa); mp_div_last = (micro - last)/half-spread clipped to +-1; 1/5/30 s means and changes; mirror NEGATED | build |
| Trade-side controls | features_h2 (signed Hawkes, imbalance), features2 C3, momentum (MOM) | recompute on the depth-era tick store (2026-06+) at the same decision times |
| Decision times | CUSUM / RANDOM events (events_rth_live) and a fixed seconds grid | choose: event-time (comparable to Stage 2) vs a regular 1 s / 5 s grid (power for an IC test); both? |
| Labels | labels_h2 (H 15/60 minutes, k-boxes); USD per 1 MNQ after cost | short horizons (15 s .. 5 min) signed mid-price change after a 15 s delay; plus H15/H60 box P&L for continuity |
| Inference | A1 lesson: K-fold OOF CIs too narrow; walk-forward MDS basis valid (claim msm_kfold_oof_ci_too_narrow_20261117) | with ~100 dates, walk-forward needs a short warm-up (e.g. expanding from 20 dates) or a FIXED model (no fitting: raw signed OFI / micro-price IC, which needs no training at all); day-block bootstrap; noise + planted harness first |
| Sample hygiene (job 16) | depth era 2026-06-15..2026-11-17 = Head 1's forward window (activity labels read, look 405); direction labels there not yet read for Head 2 | Stage 1 spends 2026-06-15..2026-11-17 for direction; any later H60_k3 tick-only confirmation must use 2026-11-18+ prospectively or the sealed year |
| Sessions | RTH first (98 gap-free dates) | Globex separately (Globex coverage must be recomputed per ET session from two UTC files: job 12 caveat a) |
| Memory | guard.sh; WSL ~7 GB; sidecar 09:31-15:00 | builds at floor 2200 while the sidecar runs, else 1500; one heavy process at a time |

## Draft design choices (to be critiqued)
1. Primary = a TRAINING-FREE information coefficient: rank correlation of raw causal OFI_30s and mp_div (mirror-signed) with the signed mid move from t+15 s to t+15 s+T, T in {60 s, 5 min, 15 min}, on a regular RTH 5 s grid, day-block bootstrap. No model, so no fold covariance at all. Kill rule (blueprint): no IC at T >= 60 s or gross move < 2 USD.
2. Secondary (only if 1 shows IC): learned walk-forward model (ridge first) of book + trade-side inputs vs trade-side only, on the same grid, S1-style P&L under the 1:2 / 1:3 boxes.
3. Controls: the same IC for trade-side imbalance (f_imb) and momentum at the same times (does the book add anything?); a shifted-time placebo (book at t vs move from a random other day's t).
4. Harness: synthetic noise and planted outcomes through the exact pipeline before any label is read.
5. Counted tests: kept small (Holm over the registered cells).

## Open questions for the critique
- Grid vs event-time decision points; overlap of 5 s grid labels (heavy autocorrelation: day blocks enough?).
- Is a training-free IC the right primary given the 15 s order path, or does the 15 s delay already kill a book signal that decays in seconds (literature: top-of-book imbalance predicts over seconds)?
- How to normalize OFI across the June-November volatility change.
- MDE on ~98 RTH dates for an IC and for USD per trade.
- The 2 USD gross-move kill threshold: static (hr-003)? Derive from the cost distribution instead?
