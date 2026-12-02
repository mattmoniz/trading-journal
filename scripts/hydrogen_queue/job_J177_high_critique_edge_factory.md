(Hydrogen HIGH) JOB J177: REVIEW ONLY. Critique the design docs/EDGE_FACTORY_DESIGN_20261202.md (register row 244). The user asked for it verbatim on 2026-12-02: "Design it and have hydrogen check it first, hydrogen high". No repo edits, no commits. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J177.md. Under 90 minutes. FOREGROUND only.

Context:
- The user wants a perpetual loop that finds, rides and retires edges, including cross-market confirmation and regime riding with a statistical stop (memory feedback_regime_riding_is_edge_20261202).
- Tonight's evidence:
  - B0's results swing with market direction (the tell / order-flow shorts +$5k and longs -$5.8k, mostly November);
  - the causal step-down removed 8 trades worth +$1,327;
  - the card was fixed to mirror Sim1 (J174);
  - row 241: the size forecast gives no uniform setup filter.
- Existing pieces to reuse: the card engine (scripts/fire_sim/unified_account.py, j146), the S2 day switch, the tournament, the forward shadows, the ledger, docs/CANDIDATE_QUEUE.md (co-024), the TRADE_PREVENTION_REGISTER (hr-073).

HARD RULES: read-only. Read no outcome unless needed; then log a tests = 0 look first (scripts/stat_model/next_tests/common.log_look with a family name 'edge_factory_20261202'). Blind streams: counts only.

Critique, adversarially:
1. Is the architecture sound and honest? (History screens only filter; new data decides.) Where can it still fool itself? Think about: the incumbent S2 already being an F1 variant; arms interacting with each other and with live gates; regime-rule overfitting; multiplicity across families over time (alpha spending across quarters); survivorship in "slots refill".
2. F1 "what's paying": the fire universe only starts 2026-07-08, so F1 / F3 go straight to forward. Is that right? Do they have power at 60 / 120 sessions (estimate from B0's daily SD ~$600)? Could the 10-year bar history substitute (e.g. a simulated setup universe), or is that a different object?
3. F2 cross-market: the best target and horizon given the prior evidence (row 238 NQ lean +0.025 ADR20/day, ES not shown; v2 / v3 skill about 0 net), and how F2 turns into a setup on/off stance without double counting the stat model.
4. The forward statistic (paired daily diff vs the incumbent), the LD-OBF reads, the harm stop, the CUSUM stop parameters (hr-003, no fixed numbers), and the max of 8 arms: correct and implementable?
5. What is missing to make it actually useful to the user (who wants to see edges grow), versus another slow research loop? Be concrete: what to build first, and in what order.

REPORT:
- First line: VERDICT (build as designed / build with changes / redesign).
- MUST-FIX, SHOULD-FIX.
- A proposed build order.
- An exact amendment text block Claude can append as section 8.
