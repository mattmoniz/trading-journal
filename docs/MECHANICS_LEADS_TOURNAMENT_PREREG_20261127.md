# Mechanics leads -> tournament challengers (pre-registration, 2026-11-27)

User go 2026-11-27 ("Yea lets do 5-8", item 6: turn the J123 / J125 mechanics leads into tournament challengers).
Written BEFORE any replay outcome of these exact rules is read. One EXPLORE look, family `mechanics_leads_20261127`, tests = 3.
Population: the tournament replay window (B0 champion book, fire_sim LIVE band on the CORRECTED simulator, commit 508b71df:
market entries fill at market). Blind forward-test fires masked (tournament.compute_blind_mask). Sealed window never read.

## Where the leads came from (descriptive, already seen; not evidence for the rules below)
- J123 scorecard re-run on the corrected sim (look 577): RTH fires on FAST 500V bars (dur_z <= -1) -$8.77/trade (N=876, CI80
  [-12.37, -5.23], same sign all three thirds); Globex fast bars +$2.71/trade (N=439, CI80 spans 0). Low participation
  (volume_rel_z < -0.5) and low 30-min velocity (velocity_30m_z < -0.5) bled on fades in both sessions.
- J107 (already queued, separate rule): skip fades when dur_min30_z <= -1.5 AND big-print share z >= 1 (+$317 replay).

## Rules (frozen)
- **C1 `rth_fast_bar_fade_skip`** (signal_skip layer, model bar_duration_stress): skip a FADE fire (bet_class VALUE_FADE or
  GLOBEX_LEVEL) in RTH when the last CLOSED 500V bar's dur_z <= -1.0 (scratch/fire_sim/bar_duration_features.parquet, J107
  causal definition, trailing 20 sessions same session + 15-min time-of-day). params: speed_col dur_z, k_fast 1.0,
  accel_mode none, bp_mode none, fades_only true, session RTH. Missing feature = never skip.
- **C1g `glx_fast_bar_fade_skip`** (hr-002 / hr-039 check, NOT a candidate for promotion unless it independently passes):
  identical but session GLX. Expected: no gain (Globex fast bars were not bad in J123).
- **C2 `low_participation_velocity_fade_skip`** (replay only until nightly features exist): skip a FADE fire when the J123
  causal bucket volume_rel_z == VOL_LOW_LT_N05 OR velocity_30m_z == VEL_LOW_LT_N05 (setup_priority_conflicts.
  assign_causal_situations, exported per fire to scratch/fire_sim/mechanics_dims.parquet). Both sessions. UNKNOWN = never skip.

## How each is judged (same as every tournament challenger)
tournament.score_challenger_vs_champion on the replay window: delta vs B0 on disagreed fires, day-blocked CI80, jackknife,
Holm across the 3 tests here. Verdict words: WORKS ON REPLAY (CI80 > 0 and jackknife > 0) -> enters the tournament queue as a
forward challenger (replay is context only; promotion needs forward disagreed sessions per the tournament prereg);
CAN'T TELL YET (CI80 spans 0 with positive point and jackknife) -> queued at the back, slow clock; DOESN'T WORK (point <= 0) ->
parked with a next step (co-025: one null parks, never retires). C1g is reported only. Nothing here changes live orders.

## Result (2026-11-27, look 578; tournament.py on a temporary queue, replay vs B0, corrected sim)
| Rule | disagreed fires | delta vs B0 | CI80 | jackknife | Holm p | verdict |
|---|---|---|---|---|---|---|
| C1 RTH fast-bar fade skip | 48 | -$141.00 | [-$732, +$460] | -$391.50 | 1.0 | DOESN'T WORK (parked) |
| C1g Globex check | 61 | -$1,249.65 | [-$2,635, +$126] | -$1,760.15 | 1.0 | hurts, as hr-039 predicts (report only) |
| C2 low participation / velocity fade skip | 266 | +$1,758.25 | [+$88, +$3,377] | +$1,331.25 | 0.36 | WORKS ON REPLAY -> queued (slow clock) |

C1: fast-bar fades lose as a group (J123 -$8.77/trade over all fires), but B0's existing layers already keep most of them
out; on B0's taken fires the extra skip adds nothing. Next step (co-025 park): re-test inside a book WITHOUT the day switch
(tier_select challenger) if that challenger is promoted. C2: queued in scripts/fire_sim/tournament_queue.json
(model mechanics_dims); its features are built nightly (scripts/msm/nightly.sh, setup_priority_conflicts.py --dims-only).
