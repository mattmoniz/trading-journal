# The other side of the stat book: two whole trades on NQ and ES (register row 483), FROZEN 2026-12-13

## 1. Why (the user's words)
- 2026-12-13: "I challenge you try and think if the statistic says this, then what about the other side of the coin and how we can trade to that? Mostly NQ and ES."
- Later the same day: "Also what about the equities statistics and looking at those opposite."
- Claude offered ideas 1 and 2 below as the strongest, because both markets agree on them and neither has been tested as a trade.

## 2. The two trades (mechanism first: who is forced to trade)
**T1. The range isn't "used up" (stat book S20).**
- **Crowd belief:** once the day's range is bigger than usual, the move is done, so trade against the extreme.
- **The stat book (row 475):** once the RTH range-so-far reaches its trailing-20 mean + 1 SD, it adds another 0.25 ADR20 by the close 50% of the time, against ~29% for the geometry baseline. NQ 0.498 vs 0.287, ES 0.496 vs 0.292, holding in E3.
- **Who is forced:** traders who took the other side of a stretched range get stopped as it keeps expanding.
- **Trade:**
  - The event is exactly stat book S20 (`stats.py` S19_S23): the first RTH minute `tr` whose range-so-far is at least `rr_m20 + rr_s20`, and not in the last 16 minutes.
  - Side = the extreme set at minute `tr`: a new high means long, a new low means short. Both in the same minute means no trade.
  - Entry is `tr`'s close; the decision is at `tr`'s end (cv-118).
  - Exit at the RTH close (the 15:59 bar's close). No stop, no target: a pure time exit, so no bracket geometry.

**T2. Down opens get bought back (stat book S13).**
- **Crowd belief:** an open below yesterday's low is a breakdown.
- **The stat book:** an open below yesterday's RTH low trades back to it 66.5% of the time on NQ (baseline 58.7%) and 66.7% on ES (58.0%). An open ABOVE yesterday's high shows nothing (NQ 65.7 vs 65.7).
- **Who is forced:** overnight sellers and breakdown shorts cover into the RTH session, and dip buyers step in.
- **Trade:**
  - Event: RTH open below yesterday's RTH low (stat book S13's own condition, `o < pd_l`).
  - The app's RTH-open dead zone (cv-057, 09:30:00-09:34:59) forbids entries, so entry is the 09:34 bar's close (decision 09:35:00), and only if that price is still below yesterday's low.
  - Long. Target = yesterday's low. Stop = the same distance below the entry (1:1, a far-side stop per cv-137). If neither is hit, exit at the 15:59 close.
  - Same-minute target and stop counts as the stop.

## 3. The counted tests (2, Holm 0.05)
- **Unit:** each trade's NET result in ADR20 units of its own day. Net = points minus the frozen cost: NQ 1.5 pts (MNQ $3.00 / $2 a pt), ES 0.9 pts (MES $4.50 / $5 a pt), the row 482 costs.
- **Pooling:** NQ and ES are pooled per trade into a DAY series (mean of the two markets' nets when both trade that day). Each test is one-sided, mean > 0, using `validate.stationary_boot_p`.
- **Holm** over T1 and T2 at 0.05. A trade is CONFIRMED only if its Holm p < 0.05, its net mean is > 0 on BOTH markets separately, and both chronological halves are > 0.
- **Window:**
  - 2016-01-01 .. 2025-05-16 and 2026-06-15 .. 2026-12-11.
  - The sealed 2025-05-17 .. 2026-06-14 is left out (the Days loader drops it).
  - Pre-2016 (the vault) is NOT used: it needs the user's go.
- **Honesty note:** the reach stats behind both ideas were seen on these years (row 475). The trades' dollar results were never computed, so this is a first look at the payoff, not an independent confirmation. A pass earns a confirm on the vault (with the user's go) and a forward paper log before any Sim1 talk.

## 4. Described beside the test (never instead of it)
- **Geometry / drift baseline** (the stat book's own donor method, `stats.Engine.donors`): the same trade, same clock minute and same side, on 40 random other days within +/- 2 years (stats.K), scaled by ADR20. The test's real minus base says whether the stat adds anything beyond drift and distance.
- **Per market:** net in points and dollars on one micro (MNQ $2/pt, MES $5/pt), win share, median, worst, by year, longs vs shorts (T1).
- **T2 contrast:** open ABOVE yesterday's high, short back to it, same rule (the stat says there's nothing there).
- **Power:** the MDE (80% power, one-sided 5%) from the day series' own sd, in ADR20 and NQ points at today's ADR20.

## 5. What happens next (written before the run)
- **CONFIRMED:**
  - a vault confirm (2010-2015, with the user's go) under its own prereg;
  - then a forward paper log;
  - Sim1 only on the user's word.
- **NOT SHOWN:**
  - parked with its MDE (co-025: retired only after 2 pre-registered nulls, each with MDE <= 0.015 ADR20);
  - idea 3 (quiet days stay quiet) and idea 4 (NQ vs ES disagreeing) are next in the queue.
- **Either way:** the stat lines keep their place in the stat book; this test is about trading them, not about whether they're true.
