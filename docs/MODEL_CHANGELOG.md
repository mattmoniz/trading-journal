# Model changelog: every modification, its status and its evidence

User 2026-11-26: "lets keep track of all these modifications and use them when [they] help". One row per modification to the
trading model (live switch stack on Sim1 + the shadow tournament). The tournament (scripts/fire_sim/tournament.py,
docs/SHADOW_TOURNAMENT_PREREG_20261125.md) is the mechanism that USES a modification when it helps: a challenger replaces
the champion's layer only after it beats it on forward disagreed fires; a decaying champion layer is replaced the same way.
Status: LIVE (in the Sim1 champion) | CHALLENGER (tournament slot, forward-scored) | QUEUED (waits for a free slot) |
SHADOW (runs, not a layer) | PARKED (failed, may return) | REJECTED (tested, kept the current rule). Update this file in the
same commit as any status change.

| Date | Modification | Status | Evidence (replay is context only) | Where |
|---|---|---|---|---|
| 2026-11-26 | Day switch, S2 rate-scaled floors (k 0.75, cap 15/20) | LIVE | J95/J98: replay -$3,657 vs old W5/C5/U7 -$7,354 vs always-on -$17,980; 58.6th pct vs random (can't tell yet) | sim1SwitchGate.js, switch_day_replay.py |
| 2026-11-25 | Off for the day (1 run-over / 2 losses / 1 big loss, closed losses only) | LIVE + tested by challenger B3 | with $1k DLL: -$3,066 vs -$4,087 without, DD $10.5k vs $12.7k; without DLL a wash (39 vs 37 days) | sim1SwitchGate.js, first_two_tell.py |
| 2026-11-25 | $1,000 daily loss limit (DLL) | LIVE (pre-existing guard) | part of champion B0 | dllGate.js |
| 2026-11-26 | Champion WITHOUT off-for-the-day | CHALLENGER B3 (forward from 11-27) | replay -$1,021 vs champion on 1,574 disagreed fires (CI80 -4,849..+2,781) | tournament B3 |
| 2026-11-26 | Refire cooldown (1 taken fire per unit per median hold time) | CHALLENGER B4 | replay -$814 on 245 disagreed fires (CI80 straddles 0); motivated by the 27x FAILED_AUCTION_LONG burst | tournament B4 |
| 2026-11-25 | Environment all-clear E1 (wait for suitable conditions before turning back on) | CHALLENGER B5 (slow slot) | J96: tell +$600 (CI>0), all setups +$643 (CI straddles 0), 63-79th pct | env_allclear.py, tournament B5 |
| 2026-11-26 | Zero-tuition start (bench until shadow proves it) | SHADOW book B1 | replay -$4,228, DD $6,298 (lower DD, lower net) | tournament B1 |
| 2026-11-26 | Prop-sized core ($400 p95 single-loss cap, business choice) | CHALLENGER B2 (fast slot) | replay -$3,187, DD $6,298 (promoted from benchmark to challenger slot per J105/J106) | tournament B2 |
| 2026-11-25 | Phase 2 per-signal skip model (GBM) | QUEUED (after B2/B3/B4/B5) | J88: +$5,312 vs always-on but +$502 stacked on off-for-day (71st pct); tags in signal_skip_tags.jsonl | signal_skip_ml.py, tournament_queue.json |
| 2026-11-25 | Day-level ML (logistic / GBM) | SHADOW | J86: logistic doesn't work; GBM +$6,239, behind the simple rule | engine_b_ml.py |
| 2026-11-25 | Exit model: VIX1D/VIX exit width (2C), target widen (2D) | SHADOW chip (history only) | both failed prereg (looks 535/536); +$819 / +$447 on paper | unified card Exit model |
| 2026-11-25 | Probation re-entry (comeback in best conditions only) | PARKED | J96: worse than plain comeback on both datasets (-$1,038 tell, -$1,062 all) | env_allclear.py E4 |
| 2026-11-25 | Faster forgiveness in good environments (E2) | PARKED | J96: -$2,770 vs E0 on all setups | env_allclear.py E2 |
| 2026-11-25 | Per-trade Bayes / Thompson / CUSUM switches | PARKED | J95: whipsaw, 0.6-22.5th pct vs random | adaptive_switch.py |
| 2026-11-25 | Tell under the switch | REJECTED (tell keeps frozen rules; read at 150 trades / 30 days) | J94: switch starved the tell; tell always-on +$3,400 over 2023-25 | amtTellOrders.js |
| 2026-11-26 | ODTE tighter stop on wide days (midpoint / half-ATR) | REJECTED (keep designed stop + $500 cap) | J102: designed +$1,485 vs -$4,333 / -$5,409 on 221 flagged days | odteOrbOrders.js |
| 2026-11-26 | Overnight orderflow 200-pt ($400) stop | REJECTED (keep 400-pt; Tier 2 Sim1-only) | J102: +$6,881 vs +$12,564, same DD | overnightOrderflowEntryDetector.js |
| 2026-11-25 | Head 2 order-book tape (self-retraining) | SHADOW forward (read ~60 sessions) | Stage 1a powered null #1; 2nd null retires | head2_forward.py |
| 2026-11-26 | Bar-duration + large-trade inputs (500V `dur_min30_z <= -1.5 & big_print_share5_z >= 1.0` WF fade skip; causal parquet + nightly) | QUEUED (behind `phase2_signal_skip_gbm`; P1 level fades DOESN'T WORK on `dur_z`/`dur_min10_z`, WF CAN'T TELL YET; P2 2yr `AMT_TELL` explore `+$2,233.50` p=0.0095) | J107 (look 556, row 189): P1 replay on B0 `PRIMARY` `-$1,233.85` (28th pct; flat fades `+$3.73/tr`), `WF H1->H2` (`dur_min30_z<=-1.5 & bp5>=1`) `+$317.00` (CI80 `[-$78, +$722]`, 85th pct, H2 N=6); P2 2yr `AMT_TELL` `+$2,233.50` (95th pct, `p=0.0095`); P3 2yr BACKFILL fades `+$491.86` (45.5th pct) | `bar_duration_features.py`, `tournament_queue.json`, `nightly.sh` |
| 2026-11-26 | Tournament v2 (Amendment 1): B0 Sim1 parity (AMT_TELL exempt, VACUUM_EXP demoted), reason codes + cascades, B_ALLON/B_RAND/B_PROP_EVAL, 4 slots, jackknife + Holm + >=10 dis days | CHALLENGER / SHADOW | J105/J106 before 1st forward session; unified_account.py = B0. MERGED 11-26 (Claude audit: totals re-derived, B1=B3 -$5,798.70 tie is coincidence, paths differ). Audit finding: B0 2.8th pct vs DAY-level matched random (fire-level B_RAND 1.5th is too narrow); claim b0_s2_day_timing_worse_than_matched_random_replay. B_PROP_EVAL checks each trade MAE alone (overlapping trades undercount busts). | tournament.py, SHADOW_TOURNAMENT_PREREG_20261125.md |
| 2026-11-26 | Slow setup choice, no day timing (`tier_select_slow_units`): unit ON while its causal 60-day tier is 1-2; replaces S2 day timing | QUEUED (2nd in tournament queue) | Replay ctx only: +$2,405.8 vs B0 on 1,198 dis fires / 99 days, jackknife +$773.8, thirds +$1,139/+$553/+$713; prereg Amendment 2 | tournament.py, audit_b0_day_timing_placebo.py |
| 2026-11-26 | B_RAND placebo by DAY (keeps per-unit ON-day count + per-day takes) instead of by fire | LIVE on card (benchmark only) | B0 4.0th pct day-level (was 1.5th fire-level) | tournament.py |
| 2026-11-26 | AMT tell bar-speed skip (signal 500V bar dur_z <= -1.5 AND speeding up): log-only forward tag on every Sim1 tell fire | SHADOW (from 2026-11-27) | Explore +$2,224.50 on 112 skips (CI95 > 0, independent recompute); read at 40 flagged or 2027-09-30; register row 190 | bar_speed_shadow_tag.py, TELL_BAR_SPEED_SKIP_FORWARD_PREREG_20261126.md |
