# J259 (Hydrogen HIGH, statistical / code review, READ-ONLY): gold and crude stage E, BEFORE its one confirm look is spent

A one-shot look on a held-out window is about to be spent. Review the plan and the code that will spend it. Nothing has been read from the confirm window.

Read:
- the plan: `docs/GOLD_CRUDE_STAGE_E_PREREG_20261208.md`
- the code: `scripts/gold_crude/stage_e.py` (new), which calls `scripts/gold_crude/stage_h.py` `process_market` (your J247 build) with a capture hook, and `stage_c.py` / `stage_d.py` / `stage_ab.py` underneath
- the lead it confirms: `docs/GOLD_CRUDE_STUDY_SCOPE_20261208.md` section 15 (and section 13 for stage H's frozen definition)
- the check already run on DISCOVERY (2011-03-01..2018-12-31, years already read): it reproduced stage H's saved rows exactly (gold 242 / 130 trades, +16.975 / +32.931; crude 332 / 182, +4.735 / +14.912) and passed.

Rules: READ-ONLY. No edits, no git, no database writes, no network, no other agents, no background jobs. Never run a repo script with `--help`. **Do NOT run `stage_e.py run` and do not read any bar, roll row or file content dated after 2018-12-31 for GC or CL** (you may run `stage_e.py selftest`; do not run `check` again, it logs a ledger look). Always start shell commands with `cd /home/mmoniz/trading-journal &&`.

Answer, each with file:line evidence, at most 700 words, ranked BLOCKER / SHOULD-FIX / NIT:
1. **Lookahead or leakage in the confirm path.** With `confirm=True` the script swaps `stage_c.D0`, `stage_c.D1`, `stage_h.D_REP` and `stage_h.load_contracts_daily`. Does any other constant, default or cached value in `stage_h.process_market` and what it calls still carry discovery dates (e.g. `stage_ab.CUT`, `HALVES`, `sessions()`'s per-year median, `build_grid`'s 20-day range, `period_hlc`'s prior month, the contract-year assertion) in a way that would change which trades exist, or read a bar after 2025-05-16? Can a monthly level or the `tbp` ("already traded this month") flag use any bar at or after the touch minute?
2. **Is the trade the one the plan describes?** `to_trades`: with the move = `-rej_close`; fresh = `~tbp`; entry at the touch minute's close, exit at the last pit minute's close; dollars and cost from `spec()`. Any case where the entry price is not tradable at that time, or the same event is counted twice (two contracts in one month, several levels on a day)?
3. **Is the test sound and is it the frozen one?** `test()` / `evaluate()`: day sums over event days, `stationary_boot_p`, `block_ci`, Holm over the two markets at 0.10, the FRAGILE rule. Is a stationary bootstrap over event days (irregularly spaced, weeks apart) a fair way to get the one-sided p here; is there a case (few event days, one giant day such as crude in April 2020) where it is badly anti-conservative? Say what you would report beside it, not instead of it: the test is frozen.
4. **The one-shot guard.** `run()`: can it read the confirm window without a passing `check` of the same code, spend twice, or leave a spent look with no saved result (a crash after the ledger row)? Is the code hash covering every file whose change could alter the result?
5. **The power statement** (plan section 5 against the check's printout: gold expects about 92 event days, standard error 11.4 on a day-sum mean of 33.7; crude about 139 days, 7.0 on 12.7). Is the normal approximation misleading given the discovery tails, and is the plan's "gold 1 in 3, crude 1 in 5" a defensible prior for the best row of about 700?
6. Anything in the plan's next-step tree that would let a failed look be rescued by a variant.

End with one line: SAFE TO SPEND / FIX FIRST (and which items).
