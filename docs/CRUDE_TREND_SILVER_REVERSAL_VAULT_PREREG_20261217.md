# ONE 2010-2016 LOOK: crude WITH its trend, silver AGAINST its trend (FROZEN 2026-12-17, before any vault price is read)

- **User go:** "Yea run it" (2026-12-17, ~18:05 ET), after Claude offered the one look with power stated (crude ~60% / silver quoted ~80%, corrected to ~40% before the read; see the explore reference line).
- **Source:** two described cells inside register row 676's scan (look 1788, docs/CTA_TREND_FLIP_FLOW_EXPLORE_20261217.md). Found, not tested: this is their first fresh-data read. Family / claim `crude_trend_silver_rev_vault_20261217`; register row 677; script `scripts/edge_plan/crude_trend_silver_rev_vault.py`.
- **Window:** VAULT 2010-03-11 .. 2016-09-08. Crude data from 2010-03, silver from 2011-05 (stitched files); signals warm up INSIDE the window (blend needs 250 sessions, so crude trades start ~2011-03; silver's 60-session sign ~2011-08).
- **Lead 1, crude (CL):** every day the MOP blend (sign of the mean of the 20 / 60 / 120 / 250-session trend signs, all four present) is non-zero and did not flip that day: trade WITH it. Entry = first 1m bar at/after 14:30 ET on day t; exit = the same clock 3 sessions later, same contract (a hold across a roll is dropped). Cost 0.03 pt.
- **Lead 2, silver (SI):** every day the 60-session sign is non-zero and did not flip: trade AGAINST it, 13:30 ET clock, 3 sessions, cost 0.0132 pt.
- **R** = (points - cost) / ADR20 (prior 20 sessions' high-low). Daily trades overlap, so p = centred stationary bootstrap (validate.stationary_boot_p, Politis-White block), Holm over the 2 leads.
- **Verdicts (per lead):** HELD ON 2010-2016 = mean R > 0 and Holm p <= 0.05; LEAN = mean > 0, p > 0.05; NOT SHOWN = mean <= 0.
- **Described:** halves, by year, long vs short side, 90% block CI.
- **What a HELD means:** a candidate for a forward paper log (multi-day holds: Sim1 / personal, not the prop). An intraday (prop) version would be its own test.
- **Explore reference (look 1788, re-derived by the check stage, look 1789):** crude +0.1036 R (N 1,330, bootstrap p 0.035); silver against-trend **+0.0811 R** (N 1,882, p 0.033). CORRECTION (before the vault read): Claude quoted silver as +0.140 R to the user; that was the with-trend cell's size with the sign flipped, but the cost is paid on both sides (against = -with - 2 x cost/ADR), so the true against-trend figure is +0.081 R. Silver's power at the explore size is therefore about 40% (about 15% at half), not 80%.

## Result (look 1791, 2026-12-17; check look 1789 reproduced both explore cells; count look 1790): BOTH NOT SHOWN
- **Crude WITH its blend trend:** N 873 (2011-03..2016-09), **-0.0091 R** (bootstrap p 0.56, Holm 1.0), 90% CI [-0.123, +0.103]; halves -0.066 / +0.048; by year 2011 -0.30, 2012 -0.05, 2013 +0.10, 2014 +0.18, 2015 +0.06, 2016 -0.21; long side -0.095, short side +0.050.
- **Silver AGAINST its 60-session trend:** N 1,139 (2011-08..2016-09), **-0.0022 R** (p 0.52, Holm 1.0), 90% CI [-0.092, +0.093]; halves -0.019 / +0.014; long side -0.072, short side +0.091.
- Read: neither lead carries to the years it was not found on; both were artifacts of 2016-2025. Power was low (counts came in below the estimate: about 25-35% each after Holm at the explore size), but both point estimates sit at zero, not at a smaller positive. Leads dropped (retire rule of row 677).
