(Hydrogen HIGH) JOB J186: REVIEW ONLY. Critique the DRAFT prereg docs/GRIND_UP_10Y_HISTORY_PREREG_20261202.md (row 247): the frozen grind-up rule on the never-read 2016-2022 rebuild (events from scripts/grind_up/history_10y.py, which you cross-checked in J185). Also read docs/GRIND_UP_PREREG_20261130.md, docs/GRIND_UP_SEALED_SPEND_20261130.md and scripts/grind_up/read.py. No repo edits, no commits, NO outcome computation (no forward returns after any entry, no M_day, no USD). Counts-only checks and a random-walk DRY are allowed. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J186.md. Under 90 minutes. FOREGROUND only.

Answer with exact amendment text where you find a flaw:
1. Is this the SAME test as explore / sealed (statistic, baseline, CI, halves, USD), so a pass really confirms the lead? Is using the current min_periods-10 rule (not 20) acceptable and correctly disclosed?
2. Outcome hygiene on the stitched minutes: roll days, half days, the RTH close definition, entries whose session spans a contract switch, the px_T counted-path check.
3. 2016-2019: NQ was ~5x smaller and thinner (fewer trades); does U-scaling make the years comparable, and are the quiet / sigma definitions stable across that change? Should the primary be stratified or weighted by era?
4. The baseline: same-clock long drift over ALL RTH sessions of the window. NQ rose a lot 2016-2022; does the baseline fully remove drift for a long-only entry, or should it be the same-clock baseline on matched days?
5. Secondary S1-S3: well specified, causal, and small enough? Is VIX9D / VIX a sensible stand-in for VIX1D / VIX pre-2022? Is S3's daily-unit CUSUM well defined when many days have no grind entry?
6. Power: check the MDE claim with a DRY on the real 1,563 entries.
7. Anything that could make it pass by construction or hide a real effect.
First line: READY TO FREEZE / AMEND (list) / REWORK. Hard rules: COMMON.md; read-only.
