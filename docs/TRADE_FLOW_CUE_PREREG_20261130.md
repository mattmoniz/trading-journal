# Pre-registration (EXPLORE; written 2026-11-30 before any cue outcome is read): the tell / long pull as the cue, the trade-flow wake-up in the last pullback pause as the side

User, 2026-11-30: "Maybe using the tell as a cue"; "you can check it against the long liquidity pull too as a trigger";
then, after the order-book version proved too thin to read (row 220, DRY 68 tell calls / 31 pull takes, no look spent),
"Yes continue with the trade flow version". Family `trade_flow_cue_20261130`, register row 223. Builds on look 652
(pause anatomy, row 222): resumed pullback pauses show buyers stepping up in the pause (F2), the flow flipping from the
descent (F3), more volume (F4) and faster trading (F7), all Holm < 0.05; the pause-time call alone was flat in money. The
order-book version (row 220) is not read; it continues as a forward watch design. Results go to OPEN_THREADS, the claim and
the register row, not into this file.

## 1. Question

At a tell fire (timing), does the side of the most recent still-defended pullback pause whose trade flow has woken up make
money over the next 60 minutes, and beat the tell's own side? At a long liquidity pull, does the same wake-up (in an
up-trend pause) separate the pulls worth taking from the rest?

## 2. Data (built outcome-blind: scripts/trade_flow_cue/build_cues.py, scripts/pause_anatomy/build_events.py)

- Tell fires: the 1,760 research V1 tell fires 2023-04-04..2025-05-16 (scripts/amt_vbars/trades_V1_explore.csv; the live
  code was parity-tested against this research on 34 days). Decision columns only. Decision time t_e = the entry bar's
  start, entry = its open (the 500-volume research bars).
- Long liquidity pulls: every RTH onset of the live detector's research chain (scripts/vacuum_sim capitulation_replay_lib
  .build_events), with the live `taken` rule (one position at a time per track, 30-bar hold). Population: taken LONG onsets
  with t_e in 10:00-15:00 (pauses exist only from 10:00). t_e = the signal bar's end, entry = the next bar's open. Parity of
  the taken rule against the live taken fires (2026 overlap) reported by the builder.
- Pauses: scratch/pause_anatomy/events_2023-03-07_2025-05-16.parquet (look 652's frozen build; both sides; F1-F7 from ticks
  before P).
- EXPLORE 2023-04-04..2025-05-16. The sealed year 2025-05-17..2026-06-14 is unspent for this family.

## 3. The wake-up and the call (causal at t_e)

- WAKE score of a pause = the mean of the rolling percentiles of F2 (with-trend aggression in the pause), F3 (the flip from
  the descent), F4 (volume ratio), F7 (pace ratio), each ranked within the same side's pauses of the prior 20 sessions (at
  least 10; pause_anatomy/read.py rolling_pct, the look-652 code). NaN if any of the four is missing.
- WOKEN = the score is at or above the median of the same side's scores over the prior 20 sessions (at least 10 sessions).
- DEFENDED at t_e: no 1-minute bar that started at or after P and closed by t_e traded beyond the pullback extreme (below
  the low for an up-trend pause, above the high for a down-trend pause).
- STRUCTURE = the side of the most recent defended pause of the same session with P <= t_e and t_e - P <= 3600 s (0 if none).
- CALL = STRUCTURE if that pause is WOKEN, 0 (no call) if not, NaN (excluded) if its flag is NaN (warm-up or missing feature).
- Long pulls: TAKE = the most recent defended pause is an up-trend pause (side +1) and WOKEN; SKIP = anything else with a
  defined flag (no pause, a down-trend pause, or an up-trend pause not woken); NaN flag -> excluded.

## 4. Outcomes (read only after the ledger look)

M60 = side x (the last RTH 1-minute close at or before t_e + 3600, capped at the RTH close - entry) / U, U = close x sigma x
sqrt(60) at the last 1-minute bar closed before t_e (msm sigma). Rest-of-RTH version reported. USD per fire = side x points x
$2 - $2 round trip - one tick of entry slippage ($0.50).

## 5. Tests (one EXPLORE look, tests 2, Bonferroni: 97.5 percent CIs; 1-day block bootstrap, 5,000 draws, seed 642)

- T1 tell: mean M60 of the CALL side over called fires > 0 with the 97.5 percent CI above 0 AND above the placebo's 97.5th
  percentile. LEAD iff that holds AND the mean is > 0 in both chronological halves AND on long calls and short calls
  separately.
- T2 long pulls: TAKE minus SKIP mean M60 > 0 with the 97.5 percent CI above 0 AND above the placebo's 97.5th percentile.
  LEAD iff that holds AND the TAKE mean M60 > 0 AND TAKE minus SKIP > 0 in both chronological halves.
- PLACEBO (1,000 draws, seed 642): each side's WOKEN flags circularly shifted along that side's pause sequence (date, P
  order) by a random offset of at least 200 pauses (about 40 sessions); calls / takes rebuilt; outcomes fixed. It keeps the
  flag rate and its clustering and breaks the link between a pause's own flow and its flag.
- Reported, not gating: CALL minus the tell's own side (paired, same fires) and on the fires where they disagree; the
  STRUCTURE arm (no wake condition); the tell's own side on all fires; rest-of-day; USD; up / down sessions; long calls'
  excess over the same-clock long baseline (grind_up's); all long pulls; TAKE excess over the same-clock baseline.
- Resolution: stated from a DRY run (random-walk outcomes) before the read (section 7).

Caveat stated before the read: the four wake features were picked by look 652 on this same window, and a pause's resume path
overlaps the cue's 60-minute path, so an explore lead is partly in-sample. The verdict is the sealed year.

## 6. Next-step tree

- A lead (T1 or T2) -> freeze the rule and code, build the sealed inputs blind (pauses 2025-05-17..2026-06-14 from ticks; tell
  fires from the live-code replay, scripts/depth_held_low/tell_replay.py, parity-checked against the research fires on
  explore dates; pull onsets by the same research chain on the sealed bar files), ONE sealed spend (spendSealedLook), then
  a forward watch-only log on live cues with the order-book layer (row 220's design), any Sim1 use only through hr-031,
  hr-073 and the user's go.
- No lead -> parked with the resolution (co-025); the second-test-of-the-low variant (row 222 NEXT) and the book version
  forward log stay queued.

## 7. Frozen facts before the read (blind build + DRY, 2026-11-30)

- Build (counts only): 1,760 tell fires / 488 sessions 2023-04-04..2025-05-16, all at 10:00-14:30, 51 percent long. RTH pull
  onsets (explore) 13,959; taken 7,118; taken long 3,321; taken long at 10:00-15:00: 2,506 on 506 sessions. The taken rule
  reproduces the live taken fires 582 / 582 on the 52 overlapping 2026 dates (time within 1 s, same side).
- Pauses 5,282: WOKEN 2,583, not woken 2,541, flag NaN 158 (warm-up / a missing feature).
- Tell: 694 fires have a defended pause within 60 minutes; 375 are CALLED (192 long, 183 short) on 237 sessions; the call
  agrees with the tell's own side on 181 (48 percent), so it is a different read, not a copy. No flag NaN.
- Pulls: 583 follow a defended up-trend pause; TAKE 310, SKIP 2,194, flag NaN 2.
- DRY (random outcomes): T1 SE 0.049 U, so the minimum detectable called-fire mean at 80 percent power with the 97.5 percent
  bar is about 0.15 U; placebo SD 0.039 U. T2 SE of TAKE minus SKIP about 0.064 U, MDE about 0.20 U.
- Blind hand check (4 random sessions, pre-decision bars only): the most recent defended pause and the defended test by hand
  match the code on every fire shown (2024-07-30 13:33: three newer down-trend pauses broken above, the 13:33 pause is used;
  2025-03-10 12:29: all three up-trend pauses' lows broken, no call).
