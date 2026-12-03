# Busy down days: short the last half hour (15:30-16:00 ET). Confirmation prereg DRAFT (2026-12-03 ~12:30 ET)

Family `busy_down_close_short_20261203` (confirmation of row 259's post-hoc lead; quant toolkit plan section 5 F4 "busy down days" in its
intraday form). Bucket: PROP (Lucid; intraday, flat by 16:00). Status: DRAFT for the user (user 12-03 ~12:30: "Yea write it up"), to go
to a Hydrogen High critique first (the user's routine before a freeze). NOTHING is frozen, no outcome of the fresh windows has been read,
and no look is logged.

## 1. Why
- Row 259 (frozen, look 811, screen 2016-09..2022) found no survivor. The REPORTED slice "rule B on BIG days, SHORT side" made
  +$9.70 per trade net (1 MNQ, $2 commission + 1 tick each side; n 305, p 0.014), against the LONG side's +$2.09 (n 210). By year,
  B paid in the sell-off years (2018, 2020, 2022).
- Mechanism (Baltussen, Da, Lammers, Martens 2021): option dealers who are short gamma, and leveraged ETFs, hedge in the direction of
  the day's move near the close, and the push is strongest when the day is volatile. The user's own read: "downs are fast".
- It is a post-hoc slice: picked after seeing 4 slices (2 arms x 2 sides), so expect it to shrink. Only fresh data can confirm it.

## 2. The rule (frozen as row 259 defined it; nothing re-tuned)
Row 259's code is reused, not re-implemented (hr-022): `scripts/edge_plan/intraday_momentum.py` `day_table()` and `trades()`, reading
the stitched 1-minute series built for this test (section 3).
- Price at T = close of the last bar stamped in [T-5 min, T-1 min] (cv-118). Eligible day: all prices exist, not a roll session, the
  same contract at 16:00 the day before and at 15:30 / entry / exit, and a full RTH day (a 15:59 bar; half days drop out).
- BUSY (row 259's BIG): activity = sqrt(sum of squared 1-minute log returns, bars 09:30..15:29 ET). Its rank among the prior 60
  eligible sessions is >= 2/3, with at least 40 prior sessions.
- DOWN: P(15:30, D) < P(16:00, D-1) (row 259's B sign = -1).
- TRADE: on a BUSY and DOWN day, short 1 MNQ at the open of the first bar in [15:30, 15:32] and cover at the open of the first bar in
  [16:00, 16:02].

## 3. Data (outcome-blind build first)
- One continuous front-month 1-minute series per root (NQ, ES), 2010-2026, from the ONE causal roll (scripts/stat_model/roll.py)
  through `scripts/quant/roll_full.py` with a new keep-stitched option. Written ONLY to scratch/quant/roll/, never to scratch/stat_model
  (the nightly job and live T5A read that folder; wl-131). The front contract per day matches the live roll's from 2016-09 onward
  (overlap check; the only difference is the 2016 seam day).
- Before any per-day computation, the minute frame is CUT at the window's last date. The rank and the prior close need only earlier
  sessions; the sealed year 2025-05-17..2026-06-14 and later dates are never loaded.
- Outcome-blind counts at build time: eligible, BUSY and BUSY-DOWN days per window. Counting needs the 15:30 price vs the prior close
  and the activity; no 15:30-16:00 return is computed.

## 4. Windows (fresh for this question; each opened once)
| Window | Dates | Role | BUSY-DOWN days (estimate; counted at build) |
|---|---|---|---|
| Confirm | 2023-01-03 .. 2025-05-16 | never opened by row 259 (it had no survivor) | ~115 |
| Vault | 2010-03-11 .. 2016-09-08 | 2010-2016 vault, user's go per use | ~310 |
| Screen 2016-09..2022 | already read by row 259 | where the lead came from: NOT in the verdict | |
| Sealed | 2025-05-17 .. 2026-06-14 | not used | |
Order: Confirm, then Vault (the vault needs the user's go). Futility: if Confirm's mean (primary unit below) is negative with
t <= -1.0, stop: NOT SHOWN, and the vault stays unopened for this family.

## 5. Primary unit, test and PASS rule (ONE test: both fresh windows pooled)
- Era-neutral unit: NQ was ~2,000 in 2012 and ~27,000 now, so points are not comparable across eras. Per trade, the gross move is
  in units of the day's ADR20: g = (entry - exit) / ADR20(D), with ADR20 = the mean RTH high-low range of the prior 20 sessions
  (row 259's `adr20`, causal).
- Cost hurdle at TODAY's economics, because the question is whether this pays as a prop trade now:
  h = cost in points / today's NQ RTH ADR20. Lucid MNQ is $0.50 per side ($1 round trip, contract_specs.json prop_lucid) plus 1 tick
  slippage each side, i.e. $2 = 1.0 point. Today's NQ RTH ADR20 = 688.5 points (20 full RTH sessions to 2026-12-02, computed 12:30 ET
  from scratch/stat_model/stitched_1m_NQ.parquet). So h = 1.0 / 688.5 = 0.00145 ADR20. Frozen as a number.
- x = g - h per trade. PASS requires ALL of:
  1. one-sided moving-block bootstrap p(mean x > 0) <= 0.05 (blocks of 20 consecutive trades, 10,000 resamples; row 259's `block_p`),
     pooled over Confirm + Vault;
  2. random-direction placebo: the mean g beats the 95th percentile of the same days traded with random sides (2,000 draws), pooled;
  3. mean x > 0 in BOTH windows;
  4. ES: the same rule on ES's own BUSY-DOWN days has mean gross g > 0, pooled.
- Dollars at today's prices (reported): mean x x 688.5 points x $2 per point, per trade and per year (about 48 trades a year).

## 6. Power (normal approximation from the screen's numbers; no fresh data)
Screen: +$9.70 net per trade, n 305, one-sided p 0.014 (z ~2.2). With ~425 fresh trades the z at the same true effect is ~2.6:
power ~0.8 if the lead holds at full size, and ~0.35 if the true effect is half (the usual post-hoc shrink). The conjunction (both
windows positive, placebo, ES) costs a little more. Read a NOT SHOWN as "not as big as it looked", not as "no effect".

## 7. Reported, never gating
- Era dollars: net $ with full-size NQ costs before MNQ existed (2019-05) and MNQ costs after, by year.
- The rest of row 259's rule: BUSY and UP days, long (the other side). Also all DOWN days, busy or not, short.
- STRESS: entry from 15:31 and exit from 16:01, 3 ticks each side.
- The house $2 commission (hurdle 1.5 points).
- By year and by window.
- PROP pass odds (scripts/quant/evaluate.py prop_race): per day, net $ at today's prices on trade days and 0 on others. The dip is
  taken from the 15:30-16:00 bars' high (it is a short).
- ES in points and ADR20 units.

## 8. Next-step tree
- PASS: a forward SHADOW log of the frozen rule (counts only to the user, blind stream). Then the sealed year as a further look (user's
  go). A Sim1 / prop trial only through hr-031 + the combined B0 replay (hr-073) + the user's go. Once a PROP rule has a real edge, the
  plan's step 5 (the adverse-move tail gate) becomes worth testing on it.
- Futility stop or NOT SHOWN: park with the stated detectable size. A 2nd pre-registered null (the sealed year or forward) retires the
  busy-down close short (co-025 spirit).

## 9. Design critique (Claude, before any outcome)
1. Post-hoc slice: one of 4 seen. Handled by testing only fresh windows. The screen window is excluded from the verdict, not pooled.
2. Era change: before 2019 the trade would have been full-size NQ; MNQ did not exist. The verdict uses the era-neutral unit and today's
   cost, and era dollars are reported, so a 2012 cost structure neither sinks nor flatters it.
3. Shorting into a rising market: over 30 minutes the drift is tiny. The random-direction placebo, and the long side on up days, show
   whether 'short' or 'with the day's move' carries it.
4. The 16:15 halt (to 2021-06) and the 16:00 cash close: the exit is the 16:00 bar's open in every era (the futures trade on); the
   mechanism is the cash close.
5. Clustering: about one trade every 5 sessions, clustered in sell-off months. The 20-trade blocks cover that; results by year show it.
6. Not repeated: row 259's own arms are not re-tested; this is its slice's confirmation, under a new family.
