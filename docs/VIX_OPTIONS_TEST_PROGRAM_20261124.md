# VIX / options-market test program for NQ (merged plan, 2026-11-24)

Sources: Hydrogen High J68 (`scratch/hydrogen_queue_reports/J68.md`) and Claude's independent design written before reading it (`scratch/vix_options_plan_claude_20261124.md`). Claude audited J68's claims. User framing: VIX "tells us when its ready to boogie"; "its played with based on the options that derive it"; VIX "spikes before a move, or when a move finishes"; VIX depth drying up in one direction. User asked for thorough and prudent, many angles.

## Rules every test carries (both reviewers agreed)
1. Beat plain VIX: every signal is controlled for the prior VIX close and NQ trailing volatility (row 161 lesson). Raw numbers are reported, never decide.
2. Same-day or matched controls where possible (row 160 caveat), plus hour-of-day fixed effects.
3. Magnitude before direction (power). Direction questions only where the MDE is below the co-025 bar (~7 pts).
4. Lag 15 (the user's delayed feed) primary; lag 0 secondary (answers only "is real-time worth $12/mo").
5. Volatility-normalised outcomes as primary, raw points alongside, with top-5-days share and chronological thirds.
6. One family per door, own Holm 0.10. GATEKEEPER before any sealed spend (J68): Holm pass, thirds agree, top-5-days share < 0.45, practically meaningful effect (>= 0.10x median range or >= $5 / trade).
7. Daily doors (2, 3, 4A, 6) share ONE joint sealed confirm on 2025-05-17..2026-06-14: all explore survivors in one model, so the doors also test whether they are independent of each other (J68).
8. Every trigger gets a day-block label-permutation placebo (cv-007).

## Doors in run order
| # | Door | Origin | Data | Window | Primaries |
|---|---|---|---|---|---|
| 1a | 'Ready to boogie' expansion re-check: boogie vs SAME-DAY quiet normal-VX minutes, + prior VIX, vol5, hour FE, + scheduled-event tag (CPI / jobs 08:30, 10:00 data, FOMC 14:00) reported with and without event windows | user; row 160 | VX ticks + NQ 1-min | explore 2026-06-15..11-24; sealed 2026-01-27..06-14 if gatekeeper passes | 2 (RTH, GLX) |
| 1b | Boogie -> fade vs follow routing on real fires (ACTIVE+SHADOW, cluster primary, blind A30 streams excluded after addedDate), outcome = one shared exit simulator (fire_sim LIVE band) + recorded P&L secondary; interaction (follow - fade) x boogie | user; both | active_setups 2026-07-09..11-11 | explore; confirm FORWARD only (boogie tags added to fire_vx_tags) | 4 (J68 list) |
| 2 | 0DTE demand VIX1D / VIX (and VIX9D / VIX secondary), prior close, trailing-60 percentile; controls + 1-day VIX change | user ('options derive VIX'); both | iv_daily_history (VIX1D from 2022-05) | explore 2022-12-14..2025-05-16 + 2026-06-15..now; joint sealed | 3 (O1 RTH range, O3 Globex range, O2 follow-the-first-hour) |
| 3 | OPEX pin / release: post-OPEX Mon-Wed vs matched control weeks; OPEX week Mon-Thu vs control; VIX-expiry Tue-Wed secondary; outcomes range + directional efficiency | established (strike pinning literature); both | NQ 1-min + calendar | as 2 | 4 |
| 4A | Nasdaq vs S&P fear VXN / VIX, and VVIX / VIX | Claude + J68 | iv_daily_history | as 2 | 4 |
| 6 | VIX spike reversal at the DAILY horizon (prior-close VIX stretched vs its trailing distribution; inversion VIX9D > VIX as the stress state) -> NQ next 1 / 3 / 5 sessions | user ('spike when a move finishes'); established practitioner horizon; Claude addendum, J68 missed it | iv_daily_history + NQ daily | as 2 (overlapping multi-day outcomes: block bootstrap by 20 days) | 3 |
| 4B | Beta-residual VX surprise: VX 30-min change minus the trailing spot-vol beta times the NQ move = options repricing beyond the mechanical link; predicts expansion and signed vol-normalised return | J68 ('what Claude is missing') | VX ticks + NQ | explore 2026-06-15..11-24 | 2 |
| 5A | VIX thin side, trade proxy, redesigned per J68 section 3 (min side volume, data-derived epsilon, 1-min impact, ctl2 controls, vol-normalised outcome) PLUS Claude's interaction: VX buying x thin offers (swept) vs thick offers (absorbed) | user; both | VX ticks + NQ | explore; sealed only via gatekeeper | 2 + interaction 2 |
| 5B | Real VIX book: BOOK_IMBAL_Z (current near-touch thinness vs trailing median) primary, 15-min change secondary, total depth control, WALL-PULL feature (size >= trailing P95 within 1 pt that vanishes without trades; the 11-20 case) | user; both | VX .depth (from 2026-11-19, exchange-time stamps) | ~20 sessions (~12-17): outcome-blind plumbing + collinearity + one range check ONLY; >= 60 forward sessions (~late Feb 2027): one frozen directional test | 2 at 60 sessions |


## Added 2026-11-24 evening: the user's Ratio + Bollinger band as an in / out point (user: "check on the ratio and if it jumps out of the bollinger band as a point to jump in or out")
Ratio = EMA10(True Range) / EMA10(bid + ask depth), bands 50-bar SMA +- 1.5 sd (docs/ORIGINAL_NOTES_500V_LIQUIDITY_VACUUM_20261108.md). Already answered on NQ, NOT re-run:
- Upper-band break as the entry (with ROC10 for direction) = the liquidity pull: parked 11-24 (entries have no direction edge after costs).
- Ratio above band as an entry filter (A18, look 297, 68 real-depth sessions): NOT SHOWN.
- Ratio back inside the band as the EXIT (book refill, A18): +$2.03 / trade, CI -0.45..+4.47, mostly a few days, hurts overnight. Forward re-read with an ETR-only control arm on depth sessions from 2026-11-24 (~60 sessions, ~late Feb 2027; DEPTH_RATIO_FOUNDATION plan H2).
NEW (untested), added as door R1: the LOWER band (the user's 'absorption wall: breakouts here have zero EV'). Hypothesis: while the NQ Ratio sits below its lower band, fade setups do better and follow-through setups worse (interaction, real fires, same sample rules as door 1b). Mandatory control: an ETR-only ratio (no depth) in the same model, because TR / depth double-counts volatility (J52; Andersen & Bondarenko 2014): R1 passes only if the depth version beats the volatility-only version. Data: real NQ depth 2026-06-15..now; explore only, confirm forward.
NEW, folded into door 5B: the same Ratio + band computed on the VIX book (the VXZ26 chart's Ratio pane reads 0.000 because the study references NQ studies; Claude computes it from the VX .depth files). Upper / lower band breaks on VIX as features, judged with 5B at >= 60 sessions.


## Added 2026-11-24 evening: ROC as a unit of MOMENTUM, never direction (user: "roc might be good as a unit of momentum but not direction")
ROC_AGAINST = (how far ROC10 sits outside its own 50-bar band, in sd) measured AGAINST the setup's own direction (0 when ROC is with the setup or inside the band). Added as a second gauge in doors 1b and R1 next to BOOGIE (VIX) and the Ratio band (book): one model per door with all three gauges, so the test shows which gauge separates good fades from bad ones and whether they are redundant. Prior evidence: hr-039 (momentum against a fade hurts fades in RTH, REVERSES in Globex, 5+ confirmations), so RTH and Globex are judged separately with the Globex sign expected to flip. No test in this program uses ROC (or anything else from NQ's own price) to choose direction; direction comes from the setups.

## Where the reviewers disagreed (and the call)
- J68 called the 11-19 'S1 VX2 - VX1 routing +$22.61 / trade, Holm 0.000' proof that conditioning setups works. Claude audit: NOT reliable. The 11-22 audit found that suite read 79 blind forward rows and its routing was not out of sample; J26 (11-23) found no VX regime rule survives out of sample; the 2-year history test (11-23) did not replicate. Door 1b therefore stands on the row 160 expansion lead alone, not on S1.
- J68 ranked the user's depth question last (5); Claude keeps it last for running order (power) but not for importance: Part B is the only test that sees pulled walls.
- J68 put the Part B directional verdict at 60 sessions; Claude had 20. Adopted 60 (MDE at 20 sessions ~14-20 pts/SD cannot clear co-025).
- Claude added door 6 (daily-horizon spike reversal) and the scheduled-event control on 1a; J68 added 4B, VVIX / VIX, the joint sealed confirm, vol-normalised outcomes, the gatekeeper, and .depth stub-price hygiene (prices outside 0-200 seen in the files).

## Skipped (both reviewers)
Paid strike-level options data (until a free door passes); SpotGamma scraping (optional 20-second manual log only); more 5-30 min clock-grid VX flow / divergence / spike variants (answered by rows 158-159); ES depth before VXF27 depth.

## User actions in Sierra (now)
1. Before ~12-10: open a VXF27_FUT_CFE chart with market depth recording on (VXZ26 expires 12-16). VXG27 before mid-January.
2. If the feed carries them: 1-min charts of spot VIX, VIX1D, VIX9D, VXN (cash indices) so intraday options-derived values are recorded (would unlock an intraday version of doors 2 and 4A).
3. Keep the VXZ26 chart open.

## Data note
`iv_daily_history` was at 2026-11-20 on 11-24 evening; a manual `scripts/ingest_cboe_iv.py --db` brought it to 2026-11-23 (the nightly runs it; CBOE posts with a lag).
