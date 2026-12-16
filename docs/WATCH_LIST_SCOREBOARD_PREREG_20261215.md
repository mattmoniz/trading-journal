# Watch list scoreboard, phase A (register row 578)

**Frozen 2026-12-15, before any member's outcome was scored.** Script `scripts/edge_plan/watch_list_scoreboard.py` (selftest 15/15). Family per member `watchlist_<key>`; one FORWARD look each, ref `watchlist_<key>_c1`, logged by `register` through `scripts/msm/log_look.mjs`.
The user, 2026-12-14: "a bigger watch list is good too". Paper only: no order, no seat, no setup row. Promotion stays on the user's word.

## 1. Frozen design choices

1. **Cohort 1** is the member table below, fixed at registration. q = 0.10, equal weights, so each member's bar is K / (q w_i) = 18 / 0.10 = **180** (`evidence.cohort_bars`). A lead added later goes to a NEW cohort with its own q, never into cohort 1. `log` refuses to run if the code's member list differs from `members.json`.
2. **Unit:** one value per EVENT SESSION = the lead's counted outcome in net dollars on one contract after the lead's OWN house cost, as its own forward script defines it. Several fires in one session are summed (cv-025). Sessions with no event are NOT zeros (they do not appear).
3. **Shape:** `symmetric_or_right` for every member. No member's prereg gives a fixed target smaller than its stop, so `payoff_shape_from_exit` would not return `left` for any; ORB5's target is wider than its stop.
4. **n_max_sessions** per member = the event count of the lead's own pre-registered read (table). Where the read is stated in another unit or has several tiers it is noted there.
5. **No placebo** in phase A (`placebo: none` for every member).
6. **Ledger:** ONE FORWARD look per member at registration (tests 1). Nightly runs reuse the look ids stored in `members.json`; no new look per night.
7. **Flag:** the first night a member's verdict is PASSED, `node scripts/flag_decision.mjs --add` once (slug `watchlist_crossed_<key>`, priority HIGH, text: which lead, how many sessions, "paper only; promotion is the user's call"). `scratch/edge_plan/watch_list/flagged.json` keeps a member from being flagged twice; a flag that failed to write is retried the next night.
8. **Data:** each member's outcomes come ONLY from that lead's own stored forward log, read-only. The lead's rule is never recomputed here (hr-022). Every dollar conversion is read from the lead's own module constant. A log that is missing or empty is NO_DATA, never a guess; an exception in one member is `ERROR:<type>` and never stops the others.
9. **Anytime validity:** the e-process is valid however often it is checked (nightly is not optional stopping, cv-006). e-BH over all K arms (including empty ones, e = 1) is reported beside as a count only (`ebh_rejections`).

## 2. Members of cohort 1 (18)

| key | row | forward script | log | counted (conversion) | read N = n_max |
|---|---|---|---|---|---|
| noise_band | 500 | noise_band_forward.py | scratch/edge_plan/noise_band_forward/log.parquet, root NQ | pts x 2 - 2.00 (NB.spec NQ) | 60 NQ trades |
| noise_band_vix9d | 505 | noise_band_vix9d_forward.py | .../noise_band_vix9d_forward/sessions.parquet | net_usd_tilted, sessions with n_trades > 0 | 60 sessions |
| authors_orb5_nq | 504 | authors_rules_forward.py | .../authors_rules_forward/log.parquet, root NQ:ORB5 | pts x 2 - 2.00 | 60 NQ trades |
| authors_band_nq | 504 | same | root NQ:BAND | pts x 2 - 2.00 | 60 |
| authors_orb5_es | 504 | same | root ES:ORB5 | pts x 5 - 3.50 (NB.spec ES, one MES) | none stated for ES: default 60 |
| authors_band_es | 504 | same | root ES:BAND | pts x 5 - 3.50 | default 60 |
| authors_gap_t3 | 519 | authors_gap_forward.py | .../authors_gap_forward/log.parquet, root NQ:T3 | pts x 2 - 2.00 | 30 T3 trades |
| weekly_vol_reset | 494 | weekly_vol_reset_forward.py | .../weekly_vol_reset_forward/log.parquet | pts x 2.0 - 3.00 (merqube_friday_reset) | 40 NQ trades |
| month_end_fx_fix | 498 | month_end_fx_fix_forward.py | .../month_end_fx_fix_forward/log.parquet | (ticks - 2.768) x 6.25, one full-size 6E (month_end_fx_fix) | 24 monthly trades |
| month_end_zn | 492 | month_end_zn_forward.py | .../month_end_zn_forward/log.parquet | usd_per_window, per tenth of a ZN | 24 windows |
| gold_auction | 514 | gold_crude/gold_auction_forward.py | scratch/gold_crude/auction_forward/log.parquet | net_house (MGC, cost 3.60) | 250 sessions |
| silver_auction | 557/568 | gold_crude/silver_auction_forward.py | scratch/gold_crude/silver_auction_forward/log.parquet | net_house (SIL, cost 11.60) | 250 days |
| silver_month | 560 | gold_crude/silver_month_forward.py | scratch/gold_crude/silver_month_forward/log.parquet | net_usd where counted (cost 11.60) | 40 counted trades |
| crude_index_roll | 515 | gold_crude/crude_index_roll_forward.py | scratch/gold_crude/index_roll/forward/t1.parquet | x30 - 4.00 (crude_index_roll.COST), T1 roll days | 36 months x ~5 roll days = 180 (derived: the read is in months) |
| crude_api | 542 | gold_crude/crude_api_forward.py | scratch/gold_crude/api_forward/log.parquet | net_usd where counted (MCL, cost 3.00) | 84 counted trades |
| nq_auction | 544 | nq_auction_forward.py | .../nq_auction_forward/log.parquet | net_usd where counted | 60 counted trades |
| opening_half_hour | 297 | opening_half_hour_forward.py | DB table open_half_hour_forward (forward, is_event, root NQ) | 2 x (gross_pts - 1.0) (OHF.Q.COST) | 107 (first full read; 40 is tracking only) |
| break_run | 328 | break_run_forward.py | DB table break_run_forward (forward, root NQ) | 2 x (gross_pts - 1.0) (BR.USD_PT, BR.COST_PTS) | 60 paper trades |

Look ids are written into `scratch/edge_plan/watch_list/members.json` by `register` (not yet run when this was written).

### Dropped candidates

- **unfinished_break (row 436):** its log stores labels only and the script forbids storing break-and-run dollars; there is no counted money column.
- **close_auction (row 409):** its log file does not exist and no scheduler runs `close_auction_forward.py log`.
- **vol_control (row 400):** its log was last written 2026-12-08 and no scheduler runs `vol_control_forward.py log`.
- The last two are candidates for cohort 2 once their `log` stage is scheduled.

### Known caveats (stated, not fixed here)

- gold_auction and silver_auction own reads count the ADR20-unit value x, not dollars; the scoreboard uses the stored net dollars, so a member can differ from its own read's verdict.
- The ES authors arms have no pre-registered ES read; their n_max is the default 60.
- noise_band, noise_band_vix9d, authors BAND and ORB5 are partly the same trade (row 503: BAND correlates 0.70 with noise_band); the cohort rule holds under any dependence, but the members are not independent bets.
- Cohort size 18 makes the bar 180 for every member; a weak real edge may take long to cross. That is the price of the false-discovery control.

## 3. What is NOT shown, and why

The forward logs are blind until their own pre-registered reads. The script prints and writes only key, row, name, sessions, fires, status, verdict, cohort size, q, bar, an e-BH rejection COUNT and the date. No P&L, mean, t, win rate, e-value or per-member e-BH flag is printed, logged or stored. Each member's e-path goes to `scratch/mining/hidden/watchlist_<key>.json` (chmod 600) through `outcome_gate.score_arm`. The selftest asserts that a planted outcome number never reaches stdout or the JSON.

## 4. Flag rule and outputs

- Verdicts (`outcome_gate`): PASSED when the member's e-process reached 180; PARKED when its sessions reached n_max without crossing; NOT_DECIDED otherwise; NO_DATA when the log is missing or empty.
- A PASSED member is flagged once (item 7). Nothing else happens: no seat, no order, no size change.
- `log` writes `public/watch_list.json`. It is NOT wired into `scripts/run_daily_calibration.sh` or the crontab here; that follows an audit.
