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

## Hydrogen High job 17 critique: AUDITED and ADOPTED (2026-11-17 18:48 ET)
Critique: scratch/hydrogen_msm_head2_stage1_design_critique_20261117.md, verdict PROCEED WITH CHANGES. Claude re-checked 6 claims (hr-034); no outcome was read.

| Claim | Check | Result |
|---|---|---|
| depth_reader divides every price by 100, but newer DTC files store real points | pilot bbo_2026-11-13 RTH median bid 278.98; detect on NQZ26.2026-10-23 (DTC) and 11-13 = real points, NQZ6.CME.2026-09-22 (SierraChart) = x100; scripts/depth_stageb/extract_heatmap.py already detected it (comment: newest files real points) | CONFIRMED. The pilot 10-23 looked fine only because it came from the other install |
| locked 726-909 / crossed 262-739 RTH BBO updates on the pilots, admitted into OFI | recount on the 5 pilot tables | CONFIRMED exactly (07-15 726/739, 08-20 730/348, 09-22 909/262, 10-23 789/515, 11-13 822/482) |
| NQ RTH spread median 2-4 ticks | event and time-weighted medians on the pilots | CONFIRMED (2-3 ticks time-weighted; 1 tick only 0.1-7.6 percent of RTH time) |
| 89 clean RTH dates, not 98 | depth_selected.csv: 104 has_rth, 98 gap-free, minus 6 with >60 s missing at open/close (5 weekend files + 11-17 cut at 14:12), minus 3 roll/stitch exclusions | CONFIRMED (89; 90 once 11-17 is rebuilt from the complete file) |
| look 52 already read imb_best (= instantaneous mp_div_mid) vs 1-30 min moves on 77 dates: null | claim event_snapshot_allmoments_depth_tiny_untradable_20261102 | CONFIRMED; Stage 1 is depth-era EXPLORE, not a clean first read |
| scale problem also in the MSM tick store? (Claude's own follow-up) | tick store median price 2026-10-23..11-17 = 29,159 / 28,310 / 27,973 / 27,019 | NOT affected: tick_store uses extract_cells price_scale(); only depth_reader lacked detection |

Decisions:
- MUST 1 (scale): FIXED in scripts/depth_absorption/depth_reader.py: detect_price_scale() per file from the first 50k records, threshold 1e5 (not extract_heatmap's 1e6, which would misread an ES x100 file at ~6e5). read_depth_records(path, price_scale=None) detects by default. Users checked repo-wide: 2 research scripts + the scratch Stage 0 copies, no live code. The Stage 1 build also cross-checks every date against the tick store's median trade price (independent reference, within 2 percent, else scale_check=FAIL). STILL TO DO: the ms-window .scid parity on one real-scale DTC date (the Stage 0 parity script divides .scid by 100 unconditionally; use the tick store instead).
- MUST 2 (guards): diagnosis adopted. REMEDY DEVIATES (hr-035): no new numba book replay. The audited pure-Python replay (re-run tonight on 2026-09-22: exact match on all 12 columns vs the Stage 0 output) writes the RAW BBO-per-change table for all 118 dates overnight (scratch/msm/head2/stage1/run_build.sh, one guarded process per date); every guard (bb < ba, reset after an invalid state, stall >= 5 s reset + mask [gap_start, gap_end + W], backwards-timestamp clamp, dense 1 s calendar grid) is applied DOWNSTREAM in one vectorized feature script that must first reproduce the Stage 0 per-second OFI exactly with the guards off. Reason: one reconstruction code path (hr-022); overnight runtime is acceptable and disk is not a constraint (844 GB free). The per-second ofi_<date>.parquet written by the build carries the unguarded bugs: DO NOT use it.
- MUST 3 (sample): adopted: 89 clean dates, depth-era explore label, pre / post 2026-10-20 split, look 52 and the stageb looks disclosed in the prereg; any promotion needs a fresh 2026-11-18+ forward read.
- MUST 4 (cost): diagnosis adopted (a static 2 USD violates hr-003). DEVIATION: the cost is MNQ's, not NQ's: the NQ book spread is not what 1 MNQ pays. C_cost = 2 USD commission (server/config/instruments.js) + the MNQ quoted spread distribution over the same dates (from MNQ .scid bid / ask, to be checked) x 2 USD/pt; NQ spread reported alongside.
- MUST 5 (normalization, controls): adopted: OFI_W divided by a causal trailing 20-session same-clock MAD (fallback trailing 60-minute MAD); partial IC after trailing momentum and trade-side imbalance on the same grid; circular within-day shift placebo (offset >= 30 min) next to the other-day shift.
- SHOULD 1-5: adopted (decay curve {0, 1, 5, 15, 60 s} descriptive, gate on the 15 s delay only; OFI_30s, mp_mid_30s, mp_last_30s separately under Holm; pooled + equal-weight daily-mean Spearman, 1- and 5-day blocks, top-5-day share, scale and 10-20 splits; Stage 1b only if 1a passes).

Next steps: (1) build finishes overnight (log scratch/msm/head2/stage1/build.log; check every build_<date>.json has scale_check OK); (2) downstream guarded 1 s feature script + Stage 0 OFI parity; (3) .scid ms-window parity on a real-scale DTC date; (4) MNQ spread source; (5) prereg draft (Stage 1a), noise + planted harness, freeze, ONE counted look, review-only pass.

### Contract check (Claude, 2026-11-17 18:58 ET): 86 clean RTH dates, not 89
The selected depth files for 2026-06-14..06-18 are NQM6 (SierraChart-DTC), the EXPIRING June contract after the roll, while the tick store (front month by volume) is NQU6 on those dates; no NQU6 depth exists before 2026-07-10. Their book mid sits ~1 percent below the traded price (the calendar spread), which passed the 2 percent scale test. The build now also requires depth contract == tick-store contract (scale_check = CONTRACT_MISMATCH otherwise; built JSONs re-marked). Clean RTH dates: 89 minus 06-16, 06-17, 06-18 (06-15 was already a roll exclusion) = 86, so the depth era for Stage 1 effectively starts 2026-07-10. Neither job 12's inventory nor job 17 caught this. Earlier depth studies that used June 2026 depth (look 52 starts 2026-06-15) may have read the back-month book on those days: to check.

## Gemini's "Phase 2: Spatial Friction KDE Map" (user relay 2026-11-17): Hydrogen High job 19, audited, ADOPTED = PARK
scratch/hydrogen_msm_head2_kde_phase2_critique_job19_20261117.md. The KDE density + gradient is already in Head 2 (features_h2.py) and added nothing in Stage 2 (+6.58 vs +6.47). Untested: the multiplicative form, the motion-signed gradient, meta-labeling. Claude re-checked: walk-forward M_full class picks (H60_k2 10 hybrid / 7 lgb / 4 ridge; H60_k3 13 / 4 / 4; H15_k2 8 / 12 / 1), hybrid = base prediction as an init_score offset (cv.py), DSR 0.018 over 69 trials, live size fixed at 1 MNQ (orderSweep.js): all confirmed. Decision: NOT inside Stage 1a (it would test 0 x friction if the book signal dies within 15 s); parked with a reopen gate (OPEN_DECISION kde_friction_multiplier_parked_20261117): one registered interaction slot in Stage 1b / Stage 3 only if Stage 1a passes or the H60_k3 lead confirms forward.

## Hydrogen Medium job 18 (guarded 1 s features): AUDITED, ADOPTED (2026-11-17 19:03 ET)
scripts/msm/features_s1.py + scripts/msm/test_features_s1.py; report scratch/hydrogen_msm_head2_stage1_features_job18_20261117.md. Claude re-ran synthetic, OFI parity (2026-09-22), mirror and prefix tests: all PASS. Independent re-derivation (cv-020: a plain per-record loop, 2026-07-10 10:00-10:10 ET): guarded OFI equal in 600 / 600 seconds (sum -177 both), end-of-second BBO and mp_mid_end equal in 600 / 600. micro = (bid x Qa + ask x Qb) / (Qb + Qa) as the user defined it; mp_div_last uses the last trade stamped < second end - 1 ms. RTH inter-change gaps on 07-10 / 07-13: max 1.66 s, none >= 2 s, so the 5 s stall rule never binds on clean days. mp_div_last saturates at +-1 in 43-46 percent of seconds (thin NQ touch, median depth ~3 contracts): its instantaneous form is close to a sign; the prereg should use time averages. Features for every built date run automatically after the build (scratch/msm/head2/stage1/run_features_after_build.sh, log features.log).

### MNQ cost source (19:05 ET)
No MNQ quote data exists locally (only 2024 .dly daily files; no 2026 MNQ .scid or .depth in either Sierra install), so the MUST 4 cost floor cannot use a measured MNQ spread. Options for the prereg: (a) realized Sim1 market-order slippage of real MNQ orders from the order log (execution truth, small N); (b) the NQ book spread as a conservative stand-in (MNQ's quoted spread is not verified to be tighter); (c) the user enables MNQ tick / depth recording in Sierra so a prospective MNQ spread exists for the forward read. Decide at the prereg draft; ask the user about (c).
