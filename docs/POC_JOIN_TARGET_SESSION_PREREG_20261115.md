# POC_ROTATION_JOIN: a data-derived target and an RTH / Globex split (pre-registration, 2026-11-15)

User 2026-11-15: "Is there anyway to make it a better shape or more fire more effectively? Ask Hydrogen High" then "Do Hydrogen's next step". Design by Gemini Hydrogen High (scratch/antigravity_response_20261115_21*.md), executed and audited by Claude. Register row 116. Written BEFORE any outcome of the arms below was computed.

**Question.** Can an ADD-ON to the unchanged rule (65-pt standard POC join, entry at the entry bar's open, 20-pt stop, 60-minute clock exit) improve its payoff shape: a real take-profit target derived from the setup's own recent favourable-excursion distribution? (Not a trail or profit-lock: those are closed by the user's stop-doing list, 2026-10-20.)

**Prior work, so nothing is repeated.** Fixed 10-pt-stop + mfe25/50/75/90 targets (August 2026, rotation-VBP construction, not this rule) were EV-negative; `backtest_poc_rotation_join_time60_mfe.mjs`: stop-outs reached a median 11-12 pts before reversing, survivors 44-54 pts. Context gates (VWAP, density, value edge, ML) failed. This exact target-on-the-20pt-stop-JOIN question has not been run.

**Data.** `scripts/lib/pocJoinLoader.mjs` (`buildEvents`, REAL `detectSignalEvents`, `withVolume: true`, roll weeks excluded). EXPLORE 2023-03-06..2025-05-16 is the primary. FORWARD-ERA 2026-06-15..2026-11-14 is reported separately and cannot rescue a failed explore. The sealed window is never read. Bars are stamped at their start; the walk starts at the bar AFTER the entry bar (cv-118).

**Arms (same events, same entries).**
- A0 unchanged: stop 20 pts (intrabar; a stop already beyond the market fills at the bar's open, cv-030), no target, exit at the close of the 60th bar after entry.
- T: A0 plus a take-profit at T(d) points. T(d) = the 75th percentile of the MFE of A0 trades over the previous 60 distinct trading dates with events, strictly before the event's date (needs >= 60 prior events, else the event is skipped in ALL arms). MFE = best favourable excursion before the exit (the stop bar excluded). Target fills at exactly T (no gap bonus); if stop and target are touched in one bar the stop wins. 50th and 85th percentile printed as sensitivity, never selected.
- F0 / FT: A0 / T with the direction inverted on the same entry bars (placebo, cv-029), same T(d).
Cost: pnl = points x 2 - 2 dollars (MNQ, hr-005).

**Sessions.** RTH = entry bar 09:30-15:59 ET, Globex = the rest; reported separately and each must pass (hr-002).

**Counted tests: 2** (T versus A0 in RTH and in Globex), Holm 0.10, day-blocked bootstrap (paired per-trade differences).

**PASS (per session, EXPLORE; all required).** N >= 100; mean(T) > 0; day-block 95% CI of mean(T - A0) above 0; day-block 95% CI of mean(T - FT) above 0; top-5 trades < 50 percent of a positive total. Reported also: median, win %, mean without the top 5, share by year half.

**Next-step tree (co-022).** PASS in both sessions: forward shadow log of T beside the live rule (no orders), read at 60 per session; nothing live. FAIL: stop all POC_ROTATION_JOIN target/exit engineering (Hydrogen's single stop rule); the idea that the rule needs a different SHAPE is parked, not retired (co-025); autopsy = which arm and which period failed.

**A0 sanity check (printed first).** A0 on explore should land near the earlier documented figures for this rule (win rate about 29-34 percent, EV a few dollars a trade); a large mismatch means the replay is wrong and nothing below is reported.
