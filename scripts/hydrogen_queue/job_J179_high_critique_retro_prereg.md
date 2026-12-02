(Hydrogen HIGH) JOB J179: REVIEW ONLY. Critique the DRAFT prereg docs/EDGE_FACTORY_RETRO_PREREG_20261202.md (row 245) against the design docs/EDGE_FACTORY_DESIGN_20261202.md (sections 8-10 binding) and the J178 build (scripts/edge_factory/*, scripts/fire_sim/seq_scorer.py; your J178 report scratch/hydrogen_queue_reports/J178.md). No repo edits, no commits, NO outcome computation of any kind (no real P&L, no F2 targets on real data). Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J179.md. Under 90 minutes. FOREGROUND only.

Answer each, with a concrete amendment (exact text) where you find a flaw:
1. Multiplicity: is one BH family over 19 arms (screen) then Holm 0.10 over survivors (confirmation) right? Should the LEAD-only arms (old inputs) and the fresh-input arms (RTY / DX) be separate families?
2. The S2 baseline: is S2 the right incumbent for every arm (F2 / F3 vetoes as well as F1 day switches), or should F2 / F3 be scored against always-on? Any way an arm can beat S2 by construction?
3. Jackknife G = 8 at N ~ 1,550 / 970 (blocks of ~190 / ~120 sessions): power cost vs calibration. Is the calibration gate at those N sufficient (cv-120)?
4. The circular-shift placebo: does it preserve what it should (state persistence) and break what it should (timing)? Any leakage through the F1 masks, which depend on the fires' own P&L?
5. Coil-surge exclusion: right call? Any other detector with a static threshold that acts as a regime dummy (check sim_universe.mjs / backtest_unified.js)?
6. Arms 18-19 (direct F2 target tests): is the hit-rate-minus-0.5 day score sensible given compute_f2_targets' asymmetry threshold (asym_thresh_adr 0.50) and NEUTRAL handling?
7. RTY / DX: sign conventions (RTY outperforming NQ = BULL; falling DX = BULL) as priors, the 90% coverage gate, roll handling. Should 6E be an arm?
8. Lookahead: any causal hole in F1 (z_t reference window), F3 (exit < now), the merge_asof F2 alignment, the 17:55 Globex decision vs fires?
9. Section 7 code obligations: anything missing for the two looks to be one-shot and ledgered (hr-023)?
10. Anything the user's direction (section 10: combined arms, episodes, ride into now) needs that this prereg misses.

First line of the report: READY TO FREEZE / AMEND (list) / REWORK. Hard rules: COMMON.md; read-only.
