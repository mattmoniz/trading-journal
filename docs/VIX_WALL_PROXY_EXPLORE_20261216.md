# VIX futures depth walls as a pointer for NQ / ES, plus ES walls at 250V — explore design — 2026-12-16 16:08 ET

Family `vix_wall_proxy_20261216`. Builds on rows 620-622 (docs/WALL_AGE_PIVOT_EXPLORE_20261216.md, docs/WALL_RETEST_FORWARD_PREREG_20261216.md,
docs/WALL_ANY_TIMEFRAME_EXPLORE_20261216.md). Written BEFORE any outcome of this design is read (no VX-to-NQ or ES outcome has been computed in any form).

## Why (the user, 2026-12-16)
Two VIX futures depth screenshots (front and back month): a bid zone ~21.6-22.0 on 12-14 where VX based, an offer zone ~24.0-24.4 on 12-15/16 where VX topped.
"vix is a tricky one. we cant trade it but we can use it as a proxy for es and nq. backmonth shows it too". Then an ESH27 250-volume depth chart (12-16 ~11:20-13:45 ET) with
boxes where price sat above lasting bid lines and later lifted: "ES is there at 250v. a little more scalpy to both sides but it might help in catching some bangers".

## Data on disk (no download)
- VX depth, `_FUT_CFE` feed (real prices, tick 0.05): VXF27 (January, the back month until today's December expiry) 12 full days 2026-11-20 .. 12-15 (built);
  VXZ26 (December, the front month) 18 days 11-20 .. 12-11 (building). Thin days (< ~5 MB) skipped as before.
- NQ outcome: the NQ v3 1-s best bid / ask (scratch/tape_state/wall_age/v3/NQ) for the same dates. ES outcome: stitched 1-min bars (scratch/stat_model/stitched_1m_ES.parquet).
- ES depth: ESH27 only 2026-12-11 .. 12-16 (6 files, today's partial); no ESZ26 depth on disk. ES walls are a redraw + a description, ~4 usable days.

## Design A — VX walls pointing NQ / ES (described, no verdict)
- VX walls exactly as row 622 (wall_any_tf.py, A1): a price SHOWS on a 5-min / 30-min redraw when its bar-max size > 10% of the visible max (prior 150 bars) for >= 3 bars
  in a row; speed unit U = the median 30-min VX high-low over the prior 48 half-hours; near 0.25 U, push away 0.5 U (the A3 entry: approach, then a push off the closest
  point, wall still live); numbered by test; mirror ghost control (same distance on the other side of price, no wall there on either timeframe).
- Signal = a VX entry. VX pushing DOWN off an offer wall -> NQ / ES LONG; VX pushing UP off a bid wall -> NQ / ES SHORT (VIX moves against stocks).
- NQ outcome from the NQ 1-s mid at the VX entry second: first passage +/- 0.75 U_NQ within 2 h (U_NQ = NQ's own median 30-min range, prior 48 half-hours of stitched 1-min
  bars), in the long/short direction above; $ per MNQ after cost. ES the same from 1-min bars entering at the next bar's open (bars are stamped at their start, cv-118);
  a bar touching both sides counts as 0.
- Read: wall vs ghost (the ghost also had a VX push of 0.5 U, so the excess is what the WALL adds beyond "VX moved"); test 1 / 2 / 3+; 5-only / 30-only / both;
  front (VXZ26) vs back (VXF27) and entries where BOTH months show a wall at the same price (the user: "backmonth shows it too"). Also VX's own first passage beside.
- Overlap: VX entries cluster (several walls at once); a second count keeps the first entry per 30 min per direction.
- ~12-18 days: a description; any lead gets its own frozen forward rule on NEW recorded days (as rows 621 / 622), never judged on these days.

## Design B — ES walls at 250V (redraw + description)
- Redraw the user's ESH27 250-volume chart for 12-16 11:15-13:50 ET from the 10-s grid and the ESH27 .scid volume bars, and compare lines to their boxes.
- Run the same any-timeframe walls on ES (5 / 30-min, plus 250V bars) with the A3 entry and ghost: described only, ~4 days. ES walls also enter the forward plan only
  as a frozen rule written before new days are read.

## Not done here
No orders, no paper log, no verdict on these days. VX itself is not traded.

## Result A — VX walls pointing NQ / ES (2026-12-16 16:10 ET, look 1670; described)
U needs a day of VX history, so 7 days per month, 10 distinct days. fp +1 = the stock move went 0.75 U its way first (2 h). Wall vs ghost:
- Pooled: NQ -0.010 (1,935) vs ghost -0.041 (195); ES -0.017 vs +0.021. First entry per 30 min: NQ +0.021 (570) vs -0.123, ES +0.007.
- Back month (VXF27) NQ +0.066 (843), front (VXZ26) -0.069 (1,092): the months disagree. Both months agreeing within 10 min: NQ +0.006 (884).
- Later tests are worse, not better (NQ test 1 +0.065, test 2 -0.036, test 3+ -0.068). VX itself drifted back toward its wall after the push (-0.091).
- "Bid wall -> stocks short" +0.065 vs "offer wall -> stocks long" -0.076 matches NQ falling over the window, not the walls.
- The ghost control is thin here: the VX book is deep at nearly every price, so few mirror levels are free of a wall (195 ghosts).
- NOT SHOWN in this form. The user's own boxes were multi-hour 30-min zones at turning points (12-14 base, 12-15/16 top), a rarer event than these push-away entries;
  any revival is a zone-at-turn design written before new days are read.

## Result B — ES walls (2026-12-16 16:11 ET, look 1671 / script look 1672; described)
Redraw of the user's 12-16 250V chart matches their lines (bright 7005 offer 11:48-11:58, 6970 bid 11:18, dim lasting bids under the 12:00-13:35 boxes).
3 recorded days (12-14 .. 12-16, today partial; ES depth exists only from 12-11): all +0.136 (455) vs ghost +0.167 (174), ahead 1/3 days; 1st test -0.071 vs +0.052;
2nd test +0.500 (90) vs +0.386 (44); 3rd+ +0.543 (70) vs +0.212 (33); 5-min walls at 2nd+ test +0.556 (151) vs +0.312 (77). Today trended up. No verdict.

## Forward rule E (frozen 2026-12-16 16:12 ET, before any new day is recorded)
ES walls showing on the 5-min redraw (alone or with 30-min; wall_any_tf.py rules A1, depth-based speed unit), 2nd+ test, push-away entry, +/-0.75 U first passage in 2 h,
vs mirror ghosts at 2nd+ test. Market-days from 2026-12-17 with both; judged ONCE at >= 20 days by `vix_wall_proxy.py --es-forward`: per-day paired excess, one-sided t;
CONFIRMED if excess > 0, p <= 0.05 and $/MES > 0 after $4.50 cost; LEAN if excess > 0 and p <= 0.10; else NOT CONFIRMED. Nightly `--es-count` builds new days, counts only.
Separate from rows 621 / 622 (no shared multiple-test correction: a different market and question; noted).
