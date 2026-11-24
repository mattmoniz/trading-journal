# Real-depth Ratio foundation plan: DRAFT for Hydrogen High critique (2026-11-24)

Status: **DRAFT, nothing frozen, no look logged, no outcome read.** Becomes a prereg only after the Hydrogen critique (job J62) is audited by Claude and the user says go.

## 1. Why this plan exists

The user likes the original 500V liquidity-vacuum indicator because it uses real market data (Sierra bid + ask depth):
`Ratio = EMA10(True Range) / EMA10(Bid depth + Ask depth)`, 50-bar SMA +- 1.5 sd bands (docs/ORIGINAL_NOTES_500V_LIQUIDITY_VACUUM_20261108.md).
The user's question: in its current form it does not make money; can research give it a foundation, and could a different numerator (delta, cumulative volume, volume profile, ...) say something about DIRECTION?

## 2. What is already known (do not re-test on the same windows)

| Test | Data | Result |
|---|---|---|
| Live liquidity pull (ROC10 z > 2 onset, 30-bar hold); the Ratio is logged but gates nothing; research ratio used a PROXY depth (trade count x ln(duration+1)) | Sim1 broker fills 11-09..11-24 | RTH about break-even (121 trades, -$51); register: parked 11-24 (claim/thread project_liquidity_pull_settled_parked_20261124) |
| J51 (look 483): REAL depth L1-5 over 2 min before onset (F1), depth asymmetry (F2), aggressor imbalance (F3), 500V pace (F4), onset ROC z (F5) | 2026-06-15..11-20, ~1,190 RTH / ~440 GBX onsets | No feature predicts direction or $/trade. F1 and F4 predict raw abs(move), BUT J52 review: the effect vanishes once abs(move) is divided by the onset's ETR (ambient volatility). So real depth adds nothing beyond recent volatility, at least in that construction |
| J53 (look 485): per-second book PULL into the move (B1), opposite-side refill (B2), aggressor flow (B3), relative-volume day | same window, RTH | NOT SHOWN on all 3 Holm tests; T2 (pull + lopsided flow) +$0.14/trade |
| MSM Head 2 Stage 1a (look 415): CKS order-flow imbalance, micro-price, queue imbalance, 0-15 s | 87 clean depth days | Powered null #1 (|IC| <= 0.008); a 2nd powered null on new depth days retires the family (co-025) |
| Delta absorption at levels (look 490) | explore + forward | FAIL, parked thin |
| Vacuum "clear air" confluence (look 496) | 2026 | NOT SHOWN |

Literature (for the critique to check, not as evidence): Farmer, Gillemot, Lillo, Mike, Sen 2004 (large price changes come from gaps in the book, not big orders); Weber & Rosenow 2006; Kyle 1985 lambda / Amihud 2002 (price impact per unit liquidity = the user's Ratio is an impact measure); Cont, Kukanov, Stoikov 2014 (OFI, seconds horizon); Gould & Bonart 2016 (queue imbalance, one tick ahead); Stoikov 2018 (micro-price); Kolm, Turiel, Westray 2023 (multi-level OFI, alpha decays within about a minute); Easley, Lopez de Prado, O'Hara 2012 VPIN on volume bars (and its critique, Andersen & Bondarenko 2014); Bouchaud, Bonart, Donier, Gould 2018 (Trades, Quotes and Prices).
The consensus reading: book depth predicts SIZE / speed of moves; book-based DIRECTION is a seconds-scale effect.

## 3. Data windows

- Real depth exists 2026-06-15 onward (.depth files, recorded daily; nightly Google Drive copy). 2026-06-15..11-20 is SPENT for book-direction and onset-feature questions (J51, J53, Stage 1a). 11-23's 08:55 onset was used as a case study.
- **Clean forward depth = sessions from 2026-11-24 onward** (about 2 by today; ~60 needed, about late February 2027).
- Tick / 500V history without depth: 2023-03-07..2025-05-16 explore; 2025-05-17..2026-06-14 SEALED (never read except via spendSealedLook); 2026-06-15..2026-11-13 forward (already used by many reads).

## 4. Proposed hypotheses (critique each: keep, change, drop)

**H1, the user's exact indicator as an entry gate (never tested exactly).** On live-rule liquidity-pull onsets (ROC10 z > 2, same detector), compare onsets where the REAL-depth Ratio (exact formula above, depth = top-N bid + ask resting size sampled at each 500V bar close; N to be fixed in the critique) is above its +1.5 sd band vs all other onsets, $/trade on the live exit. Expected null given J51/J52; included because it is the user's exact indicator and J51 tested depth alone, not TR / depth with the user's bands.

**H2, the Ratio for EXITS (magnitude, where the literature is strongest).** Same onsets, same entries. Arm A = live 30-bar hold. Arm B = hold while the real-depth Ratio stays above its middle band, exit when it falls back inside (the user's own 'climax exhaustion: resting orders refilling' exit, notes line 33), with a cap of 60 bars. Entry-only control per hr-042. Caveat to address: J52 says depth adds nothing beyond ETR; so Arm C = the same rule driven by an ETR-only ratio (no depth), and H2 passes only if B beats C.

**H3, signed numerator ideas for direction (no depth needed; testable on years of tick data).**
- H3a delta efficiency: price change over the last k 500V bars / cumulative delta over the same bars. Large same-sign value = price moving freely with little aggression (continuation); the absorption side (big delta, no move) already failed at levels (look 490), the free-running side is untested.
- H3b candidates the critique may prefer instead: price change / volume (signed Amihud), cumulative delta divergence vs price, delta / depth on the side being hit (needs depth -> forward only).
Explore window 2023-03-07..2025-05-16 for development, one counted read on 2026-06-15..11-13 (bars only), sealed untouched.

**H4, depth withdrawal (the literal 'liquidity pull'), forward only.** Top-N resting size on the side price moves into drops by > X sd (same-TOD like-for-like windows, as J53 fixed) in the w seconds before a 500V onset. J53 tested this before ROC onsets in RTH and found nothing; propose it only if the critique sees a materially different construction (e.g., at levels, or Globex), otherwise drop it.

## 5. House rules that apply

Pre-register before any look (co-023, hr-023, hr-024); MDE first; day-block bootstrap with cluster siblings collapsed (cv-025); Holm across the family; both halves; placebos (random-direction / random-time, same structure; cv-029, cv-007); bars before floor(fired_at) only (cv-118); $2/pt MNQ, $2 round trip (hr-005); RTH and Globex both evaluated or a recorded reason (hr-002, hr-039); powered-null retirement rule (co-025); nothing live without the user's go.

## 6. Questions for the critique

1. Given J51/J52/J53/Stage 1a, is H1 worth a counted test at all, or should it be a descriptive-only check? If kept, the exact depth construction (levels, sampling, units across the 100x / 1x DTC scale; DEPTH_BUG_IMPACT_AUDIT_20261117).
2. H2: is 'Ratio back inside its band' a fair exit, and is Arm C (ETR-only) the right control to separate depth from volatility?
3. H3: which signed numerator has the best prior (literature + our nulls), and how to avoid a grid search (one frozen construction, k fixed)?
4. Power: with ~60 forward depth sessions, what MDE can H1/H2 reach? If it cannot reach co-025's 0.015 ADR20, say so and propose the minimum session count.
5. Anything in the repo's earlier depth work (docs/DEPTH_*, docs/BOOKMAP_STAGE_B_DEPTH_PREREG_20261102.md, docs/STOP_RUN_DEPTH_PREREG_20261021.md, docs/TRADE_GEOMETRY_SWEEP_DEPTH_PREREG_20261027.md, docs/VX_NOWCAST_AND_DEPTH_HEDGE_PREREG_20261119.md) that already answers H1-H4.
6. The honest overall verdict: is there a version of this idea with a real chance, and which one first?

## 7. Hydrogen High critique (J62, 2026-11-24 10:29 ET; scratch/hydrogen_queue_reports/J62.md), audited by Claude

Claude verified the key claim: the user's real-depth Ratio WAS already tested exactly, as an entry veto and as the refill exit (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md A18, look 297, 68 depth sessions, NOT SHOWN x3; the refill exit only trimmed losers, -5.46 -> -3.43 pt). Section 4's "never tested exactly" was wrong.
Decisions: H1 DROP (done, A18). H4 DROP (J53, looks 54 / 87). H3b DROP (on 500V bars, price change / volume is ROC itself; delta divergence done in look 53).
H2 CHANGE: forward only on depth from 2026-11-24, with Arm C (volatility-only ratio) AND Arm D (fixed hold at Arm B's median length, hr-042); depth = top-10 or within-10-pt sums with detect_price_scale (100x / 1x files), Globex needs two-UTC-file stitching. Hydrogen's MDE: RTH paired exit MDE80 about $9/trade at 60 sessions (clears co-025); Globex needs ~112 sessions.
H3a CHANGE, RUN FIRST if the user says go: effort_10 = d x (sum of ask - bid over the last 10 bars) / 5000, bounded [-1, +1], k = 10 frozen, explore 2023-04-10..2025-05-16 (~9,100 locked onsets), 2 tests per track, Holm 0.10, one counted read on 2026-06-15..10-11 and 10-12..11-13 reported apart (hr-061). Hydrogen's prior odds: 15-20%.
Literature correction: the Ratio is not Kyle's lambda / Amihud (those divide price change by SIGNED or DOLLAR volume); TR / depth double-counts volatility, which is the J52 confound. Andersen & Bondarenko 2014 is the published precedent for that confound.
