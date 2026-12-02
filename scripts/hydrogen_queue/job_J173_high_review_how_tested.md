(Hydrogen HIGH) JOB J173: REVIEW ONLY. A critique of HOW Claude tested things on 2026-12-02. The user asked for it verbatim: "Have hydrogen high critique how you tested it". No repo edits, no commits, no worktree needed. Write the report to /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J173.md. Under 120 minutes. FOREGROUND only.

HARD RULES: read-only.
- If you re-read any outcome (setup $ / B0 P&L), log a tests = 0 look first (scripts/stat_model/next_tests/common.log_look with the family of the item reviewed).
- Do not run any row's one look again (row 241 --look is SPENT: look 767).
- Do not run row 243's candidate-rule evaluation.
- Blind SIM_FORWARD_TEST streams: counts only.

REVIEW THESE, in order. Be adversarial: hunt for anything that could make a result wrong or a conclusion overstated.

1. ROW 241, "Does the Move-Size Forecast tell which of the user's setup fires pay?" (the main item).
   - Files:
     - docs/SETUP_SIZE_FORECAST_HISTORY_PREREG_20261202.md (sections 1-6, then Opus amendments 7 A-K and 8 A-G);
     - scripts/stat_model/next_tests/setup_size_forecast.py;
     - scratch/stat_model/next_tests/setup_size_forecast_calibration.json (look 766) and setup_size_forecast_look.json (look 767);
     - scratch/hydrogen_queue_reports/J171.md, J172.md;
     - the claim setup_size_forecast_filter_not_shown_20261202 (node scripts/record_claim.mjs --list | grep -A3 setup_size).
   - Questions:
     a. Process. The first calibration (bootstrap) FAILED; Claude then had Opus switch the inference to a delete-a-block jackknife BEFORE the look. Was that legitimate, or a forking path? (No real dollar had been read; check the ledger: looks 765, 766, 767 and their order.)
     b. Is the jackknife right for this statistic?
        - With G = 20 blocks over 101 sessions, does dropping strata with an arm in the deleted block bias SE?
        - Is t(19) right?
        - The MDE came out $5.97, far below the $20 predicted from T4's per-fire SD. Is the claim "co-025 POWERED NULL" justified? Check how mde_usd and the 0.015 x ADR20 threshold were computed.
     c. The ORACLE control (realized next-2h range also separates nothing, -$0.27, p 0.91) underpins the headline "setup P&L does not depend on next-2h size".
        - Is the oracle built right? It uses the matched EVENT's realized y, up to 120 min before the fire, not the fire's own next 2 hours.
        - Is the headline overstated?
     d. Population and join: B0 universe, drops, blind = 0, as-of forecast, event-hour pct_hour, month strata. Any lookahead, leakage or survivorship?
     e. The reported CONTINUATION slice (-$31.8, p 0.02). Was it handled correctly as a lead (pre-registered forward in docs/SETUP_FIRES_V3_T5A_TAG_PREREG_20261201.md section 5)?
2. THE B0 DRAWDOWN ANALYSIS (descriptive, no prereg). The numbers are in OPEN_DECISION b0_drawdown_continuation_and_2k_rule_20261202 (node scripts/flag_decision.mjs --list).
   - Claude's claims:
     - B0 -$1,303 over 805 trades, 2026-07-09..12-01;
     - max drawdown -$10,048 (Jul 29 -> Nov 4);
     - a $2k EOD trailing breach on 08-17;
     - CONTINUATION -$4,637 / 224 (CI -$46..+$2);
     - trades with risk > $400 net +$3,205.
   - Re-derive the key figures independently from scratch/onoff_journal/unified_account.json and unified_account.build (cv-020).
   - Is "the replay applies TODAY's rules to past months" fairly caveated (hr-063 roster changes; L1 applied before it went live)? Is attributing the drawdown to CONTINUATION fair, or confounded by month / regime / roster?
3. ROWS 242 and 243 (DRAFT preregs, under Opus critique in parallel; give your own independent view):
   - docs/B0_CONTINUATION_STANDDOWN_FORWARD_PREREG_20261202.md;
   - docs/B0_RISK_OF_RUIN_2K_PREREG_20261202.md.
   Design flaws, power, the group-sequential boundaries, the bootstrap of path-dependent rules, and overfitting the choice rule to the read window.

REPORT:
- First line: OVERALL VERDICT (sound / sound with corrections / flawed).
- Then per item: CONFIRMED / CORRECTION NEEDED / WRONG, each with the evidence: file:line or a re-derived number with its command.
- Then a ranked list of what Claude should change (records, claims, prereg amendments) and what the user should be told differently.
