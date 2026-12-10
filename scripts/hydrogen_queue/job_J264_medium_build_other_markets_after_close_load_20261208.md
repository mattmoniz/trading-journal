# J264 (Hydrogen Medium, worker build): an after-close BY-HAND loader for the other markets (RTY, 6E, ZN, GC, CL). Build, run, report.

The user (2026-12-08) wants every market tagged each day (post-market day cards, `scripts/edge_plan/day_cards.py nightly`). Today only NQ / ES / ZN / VX are loaded each night (`scripts/stat_model/forward_nightly.sh` step 1-2, 17:05 timer). RTY, 6E, GC, CL have no daily load; ZN's Sierra file stopped updating on 12-03 (the user is checking Sierra; do not guess why).

Read first: `scripts/stat_model/forward_nightly.sh` (steps 1-2: snapshot copy, `ingest_scid.py`, `roll.py`), `scripts/stat_model/ingest_scid.py`, `scripts/stat_model/roll.py` (GC / CL need `--skip-thin-prior`, see its usage line), `scripts/quant/roll_full.py`, `scripts/edge_plan/day_cards.py` (`MARKETS`: NQ / ES / RTY / ZN / 6E read `scratch/quant/roll/stitched_1m_<ROOT>.parquet`, GC / CL read `scratch/stat_model/stitched_1m_<ROOT>.parquet`).

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`; Python `scratch/.venv/bin/python -I -W ignore`; data runs via `scripts/msm/guard.sh 2000 ...`. No other agents, no background jobs, never `--help` on a repo script (read its argv code). Commit in your worktree with exact `git add` paths (never `-a`), message ending `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.
- Never touch the live Sierra files in place: copy to a snapshot folder first (as forward_nightly.sh does). Never edit `forward_nightly.sh`, systemd units or crontab (scheduling is the user's call). Never write to DB tables.
- The live T5A scorer and the 17:05 job read `scratch/stat_model/stitched_1m_NQ/ES/ZN.parquet`: your script must leave NQ / ES unchanged and may refresh ZN only through the SAME `roll.py` call the nightly uses.
- No outcome labels, no research reads; this is plumbing. Do not read `.depth` files. Vault contracts (2010-2016, `scratch/stat_model/bars_1m_vault/`) must not be newly read by anything you add, except through `roll_full.py` exactly as it already works.

## Build
`scripts/edge_plan/load_other_markets.sh` (by hand, after the close; idempotent):
1. Snapshot + `ingest_scid.py` every RTY / 6E / ZN / GC / CL `.scid` in `/mnt/c/SierraChart-DTC/Data` modified in the last 72 h (front and next contracts; use the same name patterns style as forward_nightly.sh; GC / CL month codes are all 12 months).
2. `roll.py` for RTY, 6E, GC, CL (GC / CL with `--skip-thin-prior`), and ZN.
3. Refresh `scratch/quant/roll/stitched_1m_<ROOT>.parquet` for NQ, ES, RTY, ZN, 6E so the day cards see the new days (find how those stitched files were made, probably `roll_full.py --keep-stitched`; reuse it, never re-implement, hr-022).
4. Print per root: last bar time, last trade_date, and a STALE warning when the newest Sierra file for that root is older than 24 h (name it, so the user sees which feed is down).
5. Then run `scripts/edge_plan/day_cards.py nightly` and print its summary.

## Checks (print all)
- Before / after: for each root, the stitched file's row count and the front contract per trade_date for 2025-01..2025-05-16 must be IDENTICAL before and after the run (history unchanged).
- NQ / ES `scratch/stat_model/stitched_1m_*.parquet` sha256 unchanged.
- A second run adds nothing (idempotent).
- GC / CL: last trade_date now 2026-12-08 (their Sierra files update); RTY / 6E / ZN: report the last date honestly (expected 12-02 / 12-03 with a STALE warning).

## Report (stdout, at most 400 words)
Files added, each check's line, per-root last dates and STALE warnings, run time, anything that looked wrong or could not be done as written.
