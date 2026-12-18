# Row 630: LONG after a big overnight fall in a real sell-off, ONE frozen check (prereg, frozen 2026-12-17 08:58 ET)

Source: row 629 A1 (docs/FALL_REGIME_SPLIT_EXPLORE_20261217.md, look 1701). The user's word for this check, 2026-12-17: "Sure, check it, but I'm also cautious because
it seems like a market reaction kind of thing, and it might have to be selected more selective than what you're doing, but let's see". No filter is added before this check.

## The trade (frozen, from the explore definitions; code shared with the explore by import)
- Day qualifies when BOTH hold, read at the 09:29 bar's close:
  1. a big overnight fall: ON = (09:29 close - 18:00 open) / ADR20 <= -0.2279 (the explore's 20% quantile, frozen; ADR20 = mean full-session range of the prior 20 sessions);
  2. a real sell-off: the PRIOR cash close (15:59 bar) is >= 10% below the highest prior cash close of the last 252 sessions (chained roll-free index, `fall_regime_split.chained_index` + `dd_from_high`).
- LONG 1 MNQ at the 10:00 bar's open, out at the 15:59 bar's close. Outcome R2 = (15:59 close - 10:00 open) / ADR20; dollars per MNQ = points x $2 - $2 round trip.
- No stop in the verdict (the explore had none); a safety stop is described only.

## Windows
- PRIMARY (blind): the 2010-2016 history (NQ vault, trade dates before 2016-09-09) via screen_lib.load(vault=True), thin-front roll days dropped by that loader. The 252-session
  lookback needs 200 prior sessions, so the first usable day is about 10 months after the first vault session. Sessions there may start before 18:00 (the old 16:30 reopen):
  bars from 16:30 up to 18:00 that already belong to the NEXT trade date are dropped so every session starts at 18:00 as in the explore; the count of sessions kept per year is printed BEFORE any outcome and the run
  stops (no outcome computed) if fewer than 85% of a year's sessions survive.
- SECONDARY (described, NOT blind): 2026-06-15..2026-12-16 from the stitched bars. Not blind because the row 628 reverse-gate look (1699) already showed the live book's cash
  shorts paying on Jul-Dec 2026 big-fall days. The sealed window 2025-05-17..2026-06-14 is NOT read (not even as a lookback), so here the "1-year high" is the highest close
  since 2026-06-15: a day it picks is truly >= 10% below a high; it may miss days whose true high is older. ADR20 needs 15 prior sessions, so days start about 2026-07-07.
- Disclosure: the row 629 map (look 1700) ran to 2025-12-31 and so read 154 sealed-window sessions (27 big falls) by mistake; A1's sell-off cell had 0 sessions there.
  This check reads no sealed session.

## Check note (about 09:00 ET, before the vault look; cv-111 check look 1703, explore rows only)
The vault code path reproduces every explore price exactly (18:00 open, 09:29 close, 10:00 open, 15:59 close, high, low: 0 mismatches on 2,137 sessions) and the same
qualifying days (99.95% agreement from 2018; 106 vs 107). ADR20 differs on about half the days (median 3% among those, p99 11%) because screen_lib.load drops thin-front roll days from the rolling 20-session window;
the vault can only be read through that loader, so this is accepted. The check's pass rule is therefore prices identical + qualifying days >= 95% agreement.

## Bar (on the PRIMARY window only; days are the unit, one trade a day)
- PASS: mean R2 > 0 AND the 90% stationary-block bootstrap CI (validate.block_ci) of R2 has its lower bound > 0 AND dollars per MNQ after cost > 0.
- LEAN: mean R2 > 0 and the Newey-West one-sided p (validate.hac_mean_test) <= 0.10.
- NOT CONFIRMED: anything else. Fewer than 20 qualifying days = TOO FEW (described, no verdict).
- Described beside: points and $/MNQ at today's ADR20, share down, the per-stretch list, the 15% cut, every-day (no sell-off filter) big-fall baseline on the same window,
  the context splits (VIX9D/VIX, VXN/VIX where available) as description only. 2026 described the same way, its own line.

## Power (stated before the run)
Explore: mean +0.139 ADR20, per-day sd about 0.52 (t 2.9 on 107 days). If the vault has ~50 qualifying days: expected t about 1.9 if the explore size is true (PASS about 50-60%),
about 0.95 if it is half (PASS about 15-20%), and a 5% false PASS if there is nothing. A NOT CONFIRMED here does not retire the idea alone (co-025 needs 2 nulls with a small MDE).

## Next step tree
- PASS: forward paper watch (no orders) on live days, judged at 20 qualifying days; Sim1 only on the user's word; the user's "more selective" idea is tested on explore + forward only.
- LEAN: forward paper watch only.
- NOT CONFIRMED: closed for the vault; the user's selective version is a new explore map; no paper log.

## Result (2026-12-17 09:02 ET; vault look 1705, recent look 1706; check look 1703)
- Sessions kept per year (printed before any outcome): 2010 0.85 (partial first year), 2011-2016 0.96-1.00. The run went on.
- PRIMARY, vault 2010-01..2016-09: only 65 sell-off sessions (NQ >= 10% below its 1-year high: Aug-Oct 2011, autumn 2015, Jan-Feb 2016; the 2010 flash crash sits
  inside the 252-session warm-up) and 9 qualifying days. VERDICT TOO FEW (bar needs 20). Described: R2 +0.22 ADR20, median +0.08, 5 of 9 up, 90% block CI [-0.05, +0.49],
  NW p 0.14. By stretch: 2011-08 three days, all down (-0.39); 2015-10 one day (+1.33); 2016-01..02 five days (+0.36, 1 down). Big falls on all days: -0.02 (289 days, flat).
- The power statement in this prereg was wrong: it assumed ~50 vault days; sell-offs of 10% were far rarer in 2010-2016 than in 2018-2023. The qualifying days should have
  been counted (no outcome needed) before the look was spent. Lesson kept.
- SECONDARY, 2026-06-15..12-16 (described, NOT blind): 8 qualifying days, all in 2026-11-10..12-10; 7 of 8 down; R2 -0.35 ADR20, 90% block CI [-0.63, -0.06];
  -2,363 points in total (11-20 -1,304; 12-10 -925; 11-25 the one winner +645), about -$4,740 on one MNQ. Big falls on all 2026 days: -0.125 (37 days, 62% down).
- VERDICT: NOT CONFIRMED. The blind history is too thin to decide, and the current sell-off does the opposite of the explore (falls kept going). Parked with no paper log;
  the only next step is a NEW explore map of the user's "more selective" version: what separates a keeps-falling big-fall day from a bounce day.
