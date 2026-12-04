# The bigger-picture daily lean (row 238) on 2013-12..2019-12, never scored: vault 2010-16 + 2016-19. Prereg FROZEN (2026-12-04 09:19 ET)

Family `htf_vault_test_20261204`, register row 279. Lead A2 of `docs/SECOND_LOOK_REVIEW_20261204.md`. The user (12-04): "Set it up", then
chose **option B: use the vault (2010-16) + a CFTC COT 2009-16 fetch** (their explicit go for this family's vault use and the fetch).
Runner `scripts/stat_model/htf_vault_test.py`: every piece is row 238's code (`htf_direction.py`: block grid, 55 frozen inputs, targets,
causal centring, s_lean, `walk_forward` with the frozen LightGBM `LGB_HTF`, the gates; `features_v3_fix.f_cot_v3`; `fetch_cot` API path;
hr-022). Only the data directory and the fold list change. Selftest in `scratch/stat_model/htf_vault/selftest.log`.

## 1. Why
Row 238 (looks 733 / 734): NQ +0.025 ADR20/day (p 0.038), IC +0.045 (p 0.015); ES +0.0145 (p 0.14), IC +0.034 (p 0.060); positive in every
year 2020-2026, no decay; closed as "below the detection edge: not shown, not absent", forward shadow judged at 4 years. A real verdict
needs more independent days; the model has never been scored before 2019-12-14.
Correction to the review (12-04): the model is NOT price-only (15 COT and 8 VIX-family inputs of 55), hence the COT fetch.

## 2. Data (outcome-free prep; `scratch/stat_model/htf_vault/`)
- Minutes: the 10-year Sierra stitched file (`scratch/quant/roll`), ONE source for 2010-03..2019-12-31 (cut: nothing from 2020 on and none
  of the sealed year loads; asserted). On 2016-09..12 it equals the stat model's own file on ~99% of minutes (roll-week contract choice
  differs), so 2017-19 inputs are close to, not identical with, row 238's. Roll offsets come from the 10-year per-contract minutes
  (`scratch/quant/bars_1m_all`, identical to the stat model's own on overlap: NQH17 95,830 / 95,830 minutes): all 39 rolls of 2010-19
  measured (a first build without them zeroed every roll gap: caught by the counts, rebuilt before any outcome).
- Outcome-free counts: NQ 13,208 blocks / ES 13,994 on 2,530 sessions; **test 2013-12-14..2019-12-13: 1,546 days (NQ 8,283 blocks,
  ES 8,557)**; COT inputs complete from 2012 (55% missing in 2010, 18% in 2011, the 2019 shutdown mask 22%). Selftest 11/11: inputs agree
  with row 238's on shared 2017-19 blocks (price 97-98%, VIX 100%, COT 100% from 2019-04; 60% in 2017-18 because row 238's COT history
  began in 2016, so its 3-year percentiles were shorter by construction).
- COT: CFTC public reporting API rows before 2016 (3,445 shared reports identical to our file on the 7 positions columns; added from
  2009 / mid-2010 for the consolidated series) + the existing file; availability = fetch_cot's rule (as_of + 7 d 18:00 ET) with the
  October 2013 shutdown added (reports dated 09-24..10-15 available from 2013-12-11 18:00). VIX-family from scratch/iv (VIX9D from 2011:
  missing in 2010, handled by LightGBM as in row 238's 2016 rows).

## 3. The test (fixed now)
- Walk-forward, refit every 14 Dec, training on all earlier blocks (purge + one-session embargo as row 238): test folds 2013-12-14 ..
  2019-12-13 (six years; the first fit trains on 2010-03..2013-12, >= 3 years as row 238's burn-in). Score = s_lean (prediction minus its
  own mean over the previous 60 sessions), target y_c (next ~1,380 traded minutes / ADR20, causally centred), per row 238.
- **PRIMARY (pooled ranking):** the hour-cell rank IC of s_lean vs y_c, averaged over NQ and ES per day; one-sided 20-day moving-block
  bootstrap p. **PASS iff pooled IC > 0 at p < 0.05 AND IC_NQ > 0 AND IC_ES > 0 AND the pooled daily return (sign(s_lean) x y_c) > 0.**
  Chosen before any look because it is the more powerful of row 238's two gates and it asks the right first question (does the score
  rank tomorrow's moves on independent years?); money comes after.
- Reported, never gating: row 238's own PRIMARY gates per root; daily return by year and per fold IC; always-long; long share; the
  one-position-a-day tradable form (REALISTIC / STRESS costs).
- Power (approximate, from row 238's spent z-scores scaled to ~1,500 test days, NQ / ES daily IC correlation assumed 0.6): about 0.6 if
  the true lean equals 2020-26's estimate, about 0.4 if it is 30% smaller (winner's curse). Stated, not simulated.

## 4. Next-step tree
- PASS: the lean is real on independent years. Then (a) a PROP form prereg (one position a day, 18:00 -> 16:59 if the user confirms the
  Lucid re-entry rule; MES / MNQ; costs), judged on the forward shadow already running since 12-02 at a shorter horizon than 4 years;
  (b) no Sim1 change without the user's go.
- NOT SHOWN: powered null #1 for the daily lean (if the observed IC CI excludes the 2020-26 size) or "still can't tell" (if not);
  the forward shadow continues either way.

## 5. Critique (Claude's own)
1. 2016-09..2019 labels trained row 238's 2020+ models (never scored); here they are scored by models trained only on earlier years.
2. Different bar file for 2016-19 than row 238 (roll weeks); disclosed, measured in the selftest.
3. Pre-2012 COT percentiles warm up (52 reports): the first folds' COT inputs are partly missing; LightGBM handles missing as in 2016.
4. One pooled primary across two correlated markets; per-root results reported so a one-market effect is visible.
5. Spent-window power estimate is optimistic (winner's curse).

## 6. Change log
- 09:19 ET: frozen on the user's option B after the outcome-free prep, counts and selftest; no target of 2010-2019 computed before
  the look.
