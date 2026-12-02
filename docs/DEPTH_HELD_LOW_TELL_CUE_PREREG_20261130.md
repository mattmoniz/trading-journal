# Pre-registration (EXPLORE; written 2026-11-30 before any tell outcome is read): the tell as the cue, the order book + the held low as the side

User, 2026-11-30, after the depth-held-low read (look 647, not shown): "Maybe using the tell as a cue". Family
`depth_held_low_tell_cue_20261130`, register row 220. Builds on: the tell's timing is an expansion detector with a coin-flip
side (scripts/amt_vbars/PREREG_EXPANSION.md; user 2026-10-31 "the timing is very good but the direction is opposite"; 10
direction tests from trade flow, none passed); scripts/amt_vbars/PREREG_DIRECTION.md left the order-book version of the
user's idea for when depth data existed. Results go to OPEN_THREADS, the claim and the register row, not into this file.

## 1. Question

At a live-code tell fire, does the side of the most recent held low / high where resting orders grew make money over the
tell's own 60-minute horizon, and does it beat the tell's own side on the same fires?

## 2. Data (built outcome-blind)

- Tell fires: the LIVE tell code replayed (scripts/depth_held_low/tell_replay.py: bootstrap.build_sessions -> core.replay,
  split bars, book V1 = the book Sim1 trades), 20-session validated baseline as live; decision fields only.
  Replay fidelity is checked against the live amt_tell_trades rows 2026-10-28..11-27 (signal bar, direction, entry)
  before the read.
- Held-low events: scratch/depth_held_low/events.parquet (frozen builder, look 647's population), r = 0.5, strict holds.
- EXPLORE window 2026-06-15..2026-11-17 (RTH per-second book). This era was read by look 647 (same family of idea), so a
  result here is a lead at most; the verdict is forward sessions from 2026-11-18.

## 3. The call (causal at the tell's entry)

t_e = the tell trade's entry-bar start (entry_start_sec), entry price = the tell's entry. Among strict-HOLD approaches of
the same session (either side) whose HOLD confirmation T <= t_e and t_e - T <= 3600 s, take the most recent. If its G is
at or above the median of the same side's G over the prior 20 sessions' strict holds (at least 10 sessions; causal,
hr-003): CALL = that hold's side (+1 after a held low, -1 after a held high). Otherwise NO CALL (the fire is not used).
STRUCTURE arm (context): the same most-recent strict hold without the G condition.

## 4. Outcomes (read only after the ledger look)

M60 = side x (last RTH 1-minute close at or before t_e + 3600 - price at entry) / U, U = close x sigma x sqrt(60) at the
entry minute (sigma_live); if t_e + 3600 passes 16:00, the RTH close. USD per fire (MNQ, $2 / pt, $2 round trip) reported.
Rest-of-RTH version reported.

## 5. Tests (one EXPLORE look, tests 1)

PRIMARY: mean M60 of the CALL side over called fires > 0, with the 1-day block bootstrap 95 percent CI (5,000 draws, seed
642) above 0 AND above the shifted-book placebo's 95th percentile (book size series shifted 30-90 min within the session,
G and calls rebuilt, 1,000 draws). LEAD iff that holds AND the mean is > 0 in both chronological halves AND on long and
short calls separately.
Reported, not gating: CALL minus the tell's own side on the same fires (paired, block bootstrap), and on the fires where
they disagree; the STRUCTURE arm; the tell's own side on all fires; rest-of-day; USD per fire; up / down sessions.
Resolution: stated from a DRY run (random-walk outcomes) before the read.

## 6. Next-step tree

- Lead -> forward prereg on 2026-11-18+ (a watch-only CALL log on live tell fires; harm read at 30 sessions, decision at
  60-120), then a Sim1 proposal only through hr-031 and the user's go (hr-073: judged inside B0 with every gate).
- No lead -> parked with the resolution (co-025); Globex book extraction (hr-002) stays queued for both variants.
