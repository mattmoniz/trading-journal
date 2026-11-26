# Pre-registration: AMT tell bar-speed skip, forward shadow log (2026-11-26)

Written 2026-11-26 ~14:40 ET by Claude, after the user's go ("Yes it should") on OPEN_DECISION
`tell_bar_duration_skip_shadow_test`, BEFORE any forward session (first forward session 2026-11-27).
Log only: no order, stop, size or roster change. The live tell (frozen forward test, split bars, book V1)
is untouched; this only records what the skip WOULD have done.

## Origin (explore evidence, already spent)

- User idea 2026-11-26: 500-contract bar duration (how fast bars form, and whether they are speeding up).
- J107 (Hydrogen, look 556, register row 189, prereg `docs/BAR_DURATION_FEATURES_PREREG_20261126.md`):
  on the 2-year explore tell (`scripts/amt_vbars/trades_V1_explore.csv`, 2023-04-04..2025-05-16, 1,760 trades)
  the pre-specified PRIMARY rule skipped 112 trades and improved net by +$2,233.50.
- Claude independent recompute from raw bars (`scripts/fire_sim/recheck_tell_bar_duration_gate.py`):
  same 112 skips, +$2,224.50, day-block CI95 [+$527, +$3,872], 98th pct vs random skip, both halves and
  both directions positive. Recent 2026-07-09..11-25: 3 flagged tell fires, all losers (-$96) -> not counted
  here (outcomes already seen).

## Frozen rule (no tuning, ever, in this test)

Skip flag for a tell fire = `dur_z <= -1.5` AND `dur_accel_3 < 0`, where for the fire's signal bar `sig_idx`
(book V1, split bars, `scratch/amt_tell_live/<date>.split.bars.tsv`):
- `dur_z` = z-score of log(bar duration) of the last closed 500V bar at decision time vs the trailing 20 prior
  sessions' closed bars in the same (session, 15-min time-of-day) bucket (>= 10 prior sessions, else no flag);
- `dur_accel_3` = log(dur[k]) - log(dur[k-3]) (< 0 = speeding up);
- decision time = close of the signal bar (`t_dec_sec` = its end second; the tell enters on the next bar).
Computed by the shared functions `bar_duration_features.compute_features_for_events(..., strict_less_than_bar_end=False)`
and `evaluate_stress_gate(params={speed_col: dur_z, k_fast: 1.5, accel_mode: accel3_lt_0, bp_mode: none, fades_only: false})`
(hr-022; same call as the J107 P2 run). Missing features -> not flagged (never skip on missing data).

## Population

`amt_tell_trades` rows with `bar_rule = 'split'` AND `book = 'V1'` AND `trade_date >= 2026-11-27`
(the Sim1 tell's own book). Tags are written nightly by `scripts/amt_tell_live/bar_speed_shadow_tag.py`
from data available at the signal bar's close only. The tagger reads NO outcome column.

## Blindness

Until the read: counts only (tagged fires, flagged fires, sessions) in `public/forward_shadow_counts.json`
key `tellBarSpeed` and on the Monitor research board. No P&L of flagged or unflagged fires is shown.

## Read (once)

Trigger: 40 flagged fires OR 2027-09-30, whichever first (flag rate on explore ~6.4% of tell trades,
~0.23 per session -> 40 takes roughly 8 months; the cap stops it running for ever).
The read logs ONE FORWARD ledger look (family `tell_bar_speed_forward_20261126`, tests = 1) BEFORE joining
outcomes (`net_dollars` of the same `amt_tell_trades` rows).

- PASS (candidate for a live skip, user decides): flagged fires' total net < 0 AND one-sided day-block
  bootstrap p < 0.10 that the flagged mean >= 0 AND the skip gain is positive in both chronological halves.
- NOT SHOWN: anything else. Report the realized MDE (per-fire $) vs the explore effect (-$19.86 per flagged fire).
  Park with a next step (co-025): a powered rerun only if the MDE was larger than the explore effect.
- Power note (stated up front): at 40 flagged fires and a per-fire SD near $100, the SE of the mean is about
  $16, so the explore effect of about -$20 is near the edge of what 40 fires can show. A null here is weak
  evidence against the idea and must be reported that way (cv-034 / co-025), never as 'dead'.

## Next-step tree

- PASS -> user decides whether the live tell skips flagged fires (a change to a frozen test: needs its own
  amendment and a SHADOW-first week).
- NOT SHOWN with MDE > explore effect -> keep logging to a second read at 80 flagged fires (pre-registered here).
- NOT SHOWN with MDE <= explore effect -> park; failure autopsy in the improvement register.

## Clarification (2026-11-26, before the first forward session; J109 review finding 4)

When two consecutive split bars share the same end second (one print split across bars), the shared feature function picks the LAST of them at that second as "the last closed bar", which can be a zero-duration split artifact (seen in 1 of 23 live bar files, 2 pairs). The 2-year explore result (J107 P2) was computed by the SAME function with the SAME cutoff, so the forward log keeps this behaviour unchanged for parity: the forward test must replicate exactly the rule that was tested. Logged here so a read cannot be second-guessed for it.
