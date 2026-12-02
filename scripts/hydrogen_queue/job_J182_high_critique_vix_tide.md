(Hydrogen HIGH) JOB J182: REVIEW ONLY. Critique the DRAFT prereg docs/VIX_TIDE_SHIFT_PREREG_20261202.md (row 246, family vix_tide_shift_20261202). The user asked for this test 2026-12-02 (verbatim in the doc). No repo edits, no commits, NO outcome computation (no forward NQ / ES returns after any event). Counts-only checks on real data are allowed (event counts per tell x session x year, VX coverage per year from features_bars.vx_term_structure()). Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J182.md. Under 90 minutes. FOREGROUND only.

Answer, with exact amendment text where you find a flaw:
1. Are the tells a fair, causal encoding of the user's idea (ES vs front-month vs back-month VIX "and some amalgamation thereof over time", 0DTE for the short term)? Anything obviously missing or mis-specified (e.g. VIX9D vs VIX as the short end, the front-second roll handling, VX's thin Globex liquidity)?
2. Lookahead: the swing definitions, vx_term_structure's forward-fill (limit 30) and roll switch, the 60-min VX change at the event minute, the daily VIX timing, the outcome start.
3. The contrast (non-confirmed minus confirmed at the same scale / session / side): does it control drift and volatility well enough? Does non-confirmation simply mark high-volatility moments where any move reverses more (should the contrast be matched or stratified by VX level / ADR)?
4. Multiplicity, windows, the placebo (shifting VX against ES by whole sessions), G = 20 for these N, T4's rarity and T5's short window: right calls? Counts-only: give the expected event counts per test so the MDE can be stated.
5. Is the 60-min / 20-day choice defensible, or should a second scale be pre-registered now rather than tried later (no re-mining after the look)?
6. What would make this pass by construction or hide a real effect?
First line: READY TO FREEZE / AMEND (list) / REWORK. Hard rules: COMMON.md; read-only.
