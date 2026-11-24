# Door 7: route fade vs follow fires by 0DTE demand (VIX1D / VIX), with ROC strength as a second gauge (prereg, 2026-11-24)

Family: `vix1d_routing_fires_20261124`. Script: `scripts/vx_flow/vix1d_routing.py`. Program: docs/VIX_OPTIONS_TEST_PROGRAM_20261124.md (replaces intraday door 1b, whose premise failed in 1a; uses the CONFIRMED row 163 signal).
Hypothesis: on high-0DTE days (VIX1D / VIX top tercile at the prior close, same definition as row 163) NQ moves more, so fade (MEAN_REVERSION) fires do worse and follow (CONTINUATION) fires do better than on low-0DTE days.

## Sample
`scratch/fire_sim/fire_sim_outcomes.parquet` (fire_sim_v1, LIVE fill band, one shared simulator for every fire): is_cluster_primary, pass_real, valid_geometry, filled_LIVE; strategy_family CONTINUATION vs MEAN_REVERSION (UNCLASSIFIED dropped); blind streams excluded (is_sim_forward rows fired on/after sim_forward_added_date); cv-051 16:00-18:00 rows excluded for 2026-07-09..09-16. Window 2026-07-09..2026-11-23 (explore; there is no sealed window for real fires; confirmation is FORWARD). hr-061: halves H1 07-09..10-10 and H2 10-13..11-23 reported separately.
Signal per fire: r1d tercile for its session_date (prior-close VIX1D / VIX, trailing-60 percentile, exactly row 163).
Outcome: dollars_LIVE per fire.

## Tests (Holm 0.10 over 4 primaries)
Per session (RTH, Globex): (1) INTERACTION = [(follow - fade) on HIGH days] - [(follow - fade) on LOW days]; (2) FADE HIGH - LOW. Expected: interaction > 0, fade HIGH - LOW < 0. Day-block bootstrap (session_date), 90% CI; halves.
Secondary: follow HIGH - LOW per session; ROC strength (1-min proxy, NOT the user's 500V ROC): ROC10 on 1-min closes before floor(fired_at), 50-bar SMA +- 2 sd band; STRONG_AGAINST = ROC beyond the band against the fire's direction; fade STRONG_AGAINST minus not, per session (hr-039 expects RTH < 0, Globex sign may flip). Ledger tests 8.
The user's exact 500V ROC + depth Ratio band version is door R1 (separate run, needs the 500V / depth pipeline).

## Next-step tree
Primary passes (Holm, both halves agree) -> forward SHADOW logger: tag every live fire with its r1d tercile (counts only on the Monitor page), read at >= 60 sessions; any live gating needs the user's go. Nothing -> row 163 stays a size / exit-width input only.

## Amendment 1 (2026-11-24, written while the first run was still computing, BEFORE any output was read)
User concern: "Thats alot of fires. Hopefully good signal doesn't get drowned out." Per cv-033 a pooled verdict is a question. Pre-registered breakdown, run whatever the pooled result is: the FADE HIGH - LOW contrast per natural structural subgroup = bet_class (VALUE_FADE, GLOBEX_LEVEL, FAILED_SWEEP_REVERSAL) x session, and FOLLOW HIGH - LOW for CONTINUATION_LEGACY x session; only subgroups with >= 20 fires in BOTH HIGH and LOW are reported. Counted as 1 extra test per subgroup (logged as its own look); Holm within the breakdown; a subgroup hit is a LEAD (forward confirmation only), never a gate by itself. Also reported: the share of each tercile's fires that come from the 5 busiest days (concentration).

## Result (looks 526, 528): NOT SHOWN
Implementation fixes before the first readable output (no outcome had been printed): timestamp parsing (format='mixed'); a column named `T` collided with pandas' transpose and crashed the run; bootstrap rewritten as day-weight resampling (same estimator).
Primaries (Holm: none): RTH interaction +9.02 (CI90 -13.35..32.29, p 0.50), fade HIGH-LOW -1.49 (-5.47..2.16); Globex interaction +35.99 (-24.7..92.6, p 0.32), fade HIGH-LOW +3.86 (-5.6..13.5). RTH interaction by half: +0.26 / +0.24 (re-derived independently by a groupby): the pooled +9 is composition (H2 holds most HIGH days). Breakdown (6 subgroups, look 528): none passes (best Globex CONTINUATION_LEGACY +39.9, p 0.27, 59 days). Top-5-days share HIGH 0.24, LOW 0.39. 1-min ROC strength against fades: RTH -3.24 (p 0.27), Globex -5.21 (p 0.46).
