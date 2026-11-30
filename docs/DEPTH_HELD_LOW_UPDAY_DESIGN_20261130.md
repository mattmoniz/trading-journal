# Pre-registration (EXPLORE, FROZEN 2026-11-30 before any outcome read): buy orders that show up and stop price short of the last low — does the day go up?

Status: sections 1-6 are the design; section 7 is the frozen explore protocol and overrides them where they differ.
Results go to OPEN_THREADS, the claim and register row 219, never into this file.

User, 2026-11-30: "We need a subtler way to recognize days that ultimately go up and it might involve depth appearing to
prevent it from going as low as the last previous low." Family `depth_held_low_20261130` (registered at the freeze).

## 1. Why this, and how it differs from what was tested

B0's known gap is up days (look 640: both recent live changes lose on up days; B0 tracks NQ's daily move at about
-0.48). The order book has been tested only in generic forms, all null: pull / stack flips every 30 s (looks 92 / 93),
OFI and micro-price at 0-15 s horizons (look 415, powered null #1, family parked), persistent-absorption marks
(2026-10-29). None asked the user's question: at ONE structural moment (price falling back toward the previous swing
low), do resting bids grow, does price turn before reaching that low, and does the DAY then go up?

## 2. Data

- RTH per-second book summary `scratch/depth_persec_20261021/<date>.<code>.tsv` (depth_persec_20261021.mjs, nightly):
  second of day, best bid / ask, size at the best bid / ask, b10 / a10 = bid / ask size within 10 ticks (2.5 pt) of the
  touch, b40 / a40 = within 40 ticks (10 pt). RTH only (09:30-16:00). Roll-overlap dates carry two contracts: use the
  tick store's front contract for that date.
- EXPLORE: 2026-06-15..2026-11-17 (about 98 usable sessions). This era is spent for order-book direction at second
  horizons (look 415) and was used by earlier depth studies, so any result here is a lead, not a verdict.
- VERDICT: forward sessions from 2026-11-18 (8 recorded so far; recording continues). Globex needs a new extraction from
  the raw .depth files (18:00-09:30); planned as step 2 (hr-002), not skipped.

## 3. Events (causal; built and counted before any outcome is read)

- Swings: features_dir.Zigzag on 1-minute closes (the direction models' C10 swings, hr-022), reversal threshold r x U,
  U = close x sigma_t x sqrt(60) (sigma = the msm EWMA). r = 0.5 primary, 1.5 secondary.
- APPROACH (long side): after a confirmed swing low L1 and a later confirmed swing high H1, the first 1-minute close at or
  below L1 + 0.5 (H1 - L1) (price has given back half the leg). The approach ends in HOLD (the zigzag confirms a new swing
  low L2 > L1, decision time T = that confirmation) or BREAK (any second whose best bid trades at or below L1 first).
- Mirror (short side): lower high H2 < H1 after an approach to the prior swing high; ask depth.
- Depth growth G (long side): log( mean b40 over the 60 s ending at the approach's lowest second / mean b40 over the
  300 s before the approach started ). Also reported: the same with b10, and the bid share b40 / (b40 + a40) change.
  G is ranked against the G of the prior 20 sessions' HOLD events (rolling, hr-003) -> terciles, no fixed cutoff.

## 4. Outcomes (read only after a ledger look, hr-023)

Primary: signed rest-of-RTH move from T, M = side x (RTH close - price at T) / U_T. Secondary: the share of events where
the RTH close is beyond the price at T in the event's direction; the day label (close vs open) for context only.

## 5. Tests (explore, one look)

1. Main: mean M of top-tercile-G HOLD events minus bottom-tercile-G HOLD events, collapsed to one value per session
   (cv-025), 1-day block bootstrap CI; long and short pooled by sign and reported separately; up and down sessions
   reported separately (the both-directions rule).
2. Placebo: G recomputed with the depth series shifted by a random 30-90 min within the session (same depth levels,
   timing broken), 1,000 draws; the real difference must beat the placebo's 95th percentile.
3. Secondary: does G separate HOLD from BREAK (share of approaches that hold, top vs bottom tercile)?
4. Context: HOLD alone (no depth) vs all approaches, so the depth part is judged beyond the higher low itself
   (hr-041 / hr-042).

## 6. Next-step tree

- Explore lead (test 1 beats the placebo, same sign long and short, both halves) -> freeze a forward prereg on
  2026-11-18+ sessions (a watch-only log of HOLD events with G; read at 60 sessions, decision at 120) and add Globex.
- No lead -> park with the measured resolution (co-025: not a retirement); next cheapest variant = the precise zone
  depth between L1 and price from a full book replay (depth_reader), which this per-second summary approximates.
- Either way: G becomes a candidate C7 input for the forward direction models (forward-only; no depth before 06-15).

## 7. Frozen explore protocol (code: scripts/depth_held_low/build_events.py, explore_read.py at the freeze commit)

- Events (blind build, counts printed only): r = 0.5 primary. The approach's trigger bar must START at 09:35 or later
  (an approach triggered earlier is skipped, never re-dated); the order-book window for the extreme starts at the
  trigger bar's start (a hand check found the first build missed the low inside the trigger bar; fixed before any
  outcome read). Alignment check: at held lows the book's lowest bid sits a median 4.75 pt below the swing-low close
  (the wick), at held highs the highest ask a median 4.25 pt above: contract and clock agree.
- PRIMARY population: STRICT holds (user's words: price did not go AS LOW as the last low): the zigzag HOLD AND the
  approach's lowest 1-minute low (bars trigger..T) above the 1-minute low of the L1 bar (mirror for highs).
  459 of 504 explore close-based holds are strict. Close-based holds are a reported sensitivity.
- G tercile: ranked against the same side's G in the prior 20 sessions with events (at least 10; earlier sessions are
  warm-up), causal (hr-003).
- Test (one EXPLORE look, family depth_held_low_20261130, tests 1, logged by explore_read.py before any price after T is
  read): diff = mean M (top G tercile) - mean M (bottom), M = side x (RTH close - price at T) / U_T; 1-day block
  bootstrap 5,000 draws (seed 642); placebo = the order-book size series shifted 30-90 min within the session
  (circular, random sign), price extremes kept, 1,000 draws.
- LEAD iff all: diff > 0; bootstrap 95 percent CI above 0; diff > the placebo's 95th percentile; diff > 0 on the long
  side AND the short side; diff > 0 in both chronological halves. Reported, not gating: up / down sessions, the 60-minute
  version (M60), the close-based sensitivity, mean M of all strict holds.
- Resolution, measured before the read (DRY, random-walk outcomes at each event's own remaining-time scale):
  378 strict holds with depth, 91 sessions, 327 ranked (bottom 117 / middle 105 / top 105); bootstrap SE of diff
  0.195 U, so the minimum detectable difference at 80 percent power is about 0.49 U (U = one hour's typical move at the
  event: median 82 NQ points over the explore events, 55-128 by month); placebo 95th percentile on noise 0.37 U. A smaller real effect will read as "not shown".
  (The placebo path's own k = 0 G differs from the stored G by at most 0.0025 in log size, from forward-filling
  seconds with no book update; immaterial.)
- Next steps exactly as section 6; a lead also needs a forward prereg on 2026-11-18+ sessions (53 strict-or-close holds
  in the first 8 forward sessions) before anything is called real.
