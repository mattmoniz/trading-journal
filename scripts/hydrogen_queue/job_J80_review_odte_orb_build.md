(Hydrogen HIGH) JOB J80: REVIEW-ONLY pass of the ODTE_ORB Sim1 build before deploy (hr-031 phase 3). Claude 2026-11-25. Under 50 minutes. No edits, no merge, no restart, DB read-only.
Branch hydrogen/J77-odte-orb (worktree /home/mmoniz/tj-hydrogen-J77); your J76 design; prereg docs/ODTE_ORB_SIM1_FORWARD_PREREG_20261125.md (+ amendments 1-2, Claude audit notes); J77 report.
Claude already verified: unit 34/34, harness 41/41 (rerun), invariants show only pre-existing failures. Focus on what can go WRONG LIVE:
1. Any path where an ACTIVE row could produce two entries, an entry with no stop, a stop with no position, or a position left open past the flatten time (incl. early close 2026-11-27 and the bar-walk vs broker-stop race).
2. Cap math in dollars (MNQ $2 / pt, $2 RT, server/config/instruments.js) and the 'try 2 only after a LIVE stop' rule; restart mid-day; the 09:25 VIX1D gate vs the 08:45 / 09:05 ingest (does ingest_cboe_iv.py --db actually have the prior close at 08:45? check its source URLs / timing comments).
3. Interaction with other Sim1 streams (MAX_CONCURRENT_POSITIONS, isBusyOpposite, checkEntryGates, SIM1_STEPDOWN, fire_sim blind masking from 2026-11-25).
4. Verdict first line: SHIP / SHIP WITH FIXES (list exact edits) / DO NOT SHIP. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J80.md.
