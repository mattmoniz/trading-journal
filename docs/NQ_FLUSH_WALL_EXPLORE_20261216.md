# NQ: a big resting bid / offer at the end of a fast flush — explore design — 2026-12-16 17:20 ET

Family `vix_wall_proxy_20261216` (wall studies, row 623 family). Written BEFORE any outcome over the NQ depth history is read.

## The case that started it (the user, 2026-12-16, NQH27 5-volume depth chart, zoomed in)
NQ dropped ~180 pts from 15:58 to 16:01 (26,589 -> 26,451). In the recorded book (raw NQH27.2026-12-16.depth, scratchpad nqflash/):
- 26450.00 bid: 26-36 lots against 2-3 lots at the levels around it (10-15x). Showed 16:00:05-16:00:20, gone 16:00:25-16:00:45 (the flash), back 16:00:50-16:02:15,
  flickered, gone by 16:02:50 with price 30+ pts away. Low 26451.00 (16:01:41), 4 ticks above it. NQ +100 pts by 16:10.
- 26460.25 bid (21 lots) traded through at 16:01:08 (low 26459.25); a 44-lot bid showed at 26462.00 at once and held 4 s; price bounced to 26471 ("run over but still held").
Seen on this one case only; it is the hypothesis, not evidence.

## Design (described on the NQ depth on disk, about 5 months; no verdict on it)
- Flush = NQ falls (or rises) >= F in <= 3 minutes, F = the 95th percentile of 3-min moves over the prior 20 sessions (causal, own-session clock); one event per 15 min per side.
- Wall at the end = a bid (for a drop; offer for a rise) within 8 ticks beyond the flush's running extreme, >= 8x the median non-empty level within 20 ticks, present >= 20 s in
  total (gaps allowed: flashes counted) during the 2 minutes after the extreme was first set.
- Outcome (from the moment the wall condition is met, causal): first passage +/- 0.75 U within 30 min (U = NQ's median 30-min range, prior 48 half-hours), entry on the turn side;
  compared with flushes of the same size WITHOUT such a wall (the control) and with flushes where the wall was traded through.
- Split RTH / Globex (hr-002, hr-039) and drop / rise. Size of the wall vs neighbours in terciles. Described; any lead gets a frozen forward or held-back check.
- Note for the user: the walls live 1-3 minutes; a trade from them has to be an automatic order, not a hand entry.

## Amendment A1 (2026-12-16 17:24 ET, the user's third screenshot, before any outcome)
The user's short side: during the same drop (16:00:02-16:00:05, three seconds on 5-volume bars), a bright 26520.00 OFFER flashed 6-14 pts above price while NQ fell
26513 -> 26503. So two variants are described side by side:
- (a) TURN: a wall at the far end of the flush (bid under a drop / offer over a rise), entry on the turn side (the 26450 bid case).
- (b) PUSH: a wall BEHIND the move (offer above a drop / bid under a rise) within 8-60 ticks of price, flashing (>= 2 appearances) while price moves away; entry with the move.
Also split by the minutes around the 16:00 cash close (15:50-16:10) vs the rest: this case is the close itself, the busiest minute of the day, and may be its own thing.

## Amendment A2 (2026-12-16 17:26 ET, cases measured at 0.1 s from the raw file, before any outcome over the history)
Measured (scratchpad nqflash/ask_flash*.py), so the user's short-side boxes are described by size, not screen brightness:
- 26590.00 offer (the user's 15:58:59-15:59:10 box): price poked to 26591.50 at 15:58:58 and the asks 26589-26590.5 were taken out; at 15:59:00.3, with price back at
  26584, 18-21 lots appeared at 26590.00 (asks around it ~5: about 4x) and stayed past 15:59:11. The retest at 15:59:02.1 stopped 5 ticks under it (ask 26588.75; the offer dipped
  19 -> 14 and refilled to 20). NQ then fell ~90 pts into the close.
- 26520.00 offer: 10-14 lots vs 6-8 (~2x), 15:59:52-16:00:07; vanished at 16:00:00.6 as price reached it, reloaded at 16:00:01.2 once price fell back.
- 26507.50 offer: 14-18 lots vs 6-7 (~2-3x) for under one second (15:59:57.0-57.8).
- 26450.00 bid (the long side): 26-36 lots vs 2-3 (10-15x), about two minutes.
Brightness on the user's chart is scaled to the VISIBLE bars, so zooming to seconds lights up ordinary 10-18 lot orders. The short-side orders were 2-4x their neighbours, not 8x.
Added variant (c) PARKED OFFER / BID AFTER A POKE: price pokes through a price X by >= 2 ticks, falls back, and within 5 s an order >= 3x the median non-empty level within
20 ticks appears AT X on the poke side and stays >= 5 s; a retest that stops short of X (within 8 ticks, not trading through) -> entry away from X at the retest's turn.
Also (d) PULL-AND-RELOAD: a >= 2x order that vanishes when price comes within 2 ticks and reappears within 3 s after price leaves, >= 2 cycles. Both need a 0.1-s replay
of the raw depth around each flush (the 10-s grid cannot see them); (a)/(b) keep their 8x rule unchanged.

## Amendment A3 (2026-12-16 17:32 ET, two more user cases measured, before any outcome over the history)
- 26630.00 offer, 15:36-15:54: 46 lots vs 3-5 (10-14x), found blind (the longest-standing big offer 26620-26700, 15:30-15:56). Stalls 2 ticks under (15:39, then -40 pts)
  and 8 ticks under (15:53); taken out 15:54:39, poke to 26635.25, back under within 4 s; retest at 15:54:48 stops at 26630 with the order gone; -26 pts to 26604 by 15:55:00.
- 26598.00 offer: price poked to 26597.75 ask (15:50:18-20) and fell back; a 13-16 lot offer (vs ~3, ~5x) parked at 26598.00 at 15:50:24 and stayed to 15:51:04; taken /
  pulled as price arrived 15:51:06, poke to 26601.75, back to 26585 by 15:51:12; retest 15:51:36 stopped at 26596.50.
- 26584.00 bid: 13-15 lots (vs 2-4, ~4-5x) 15:50:08-15:50:24; consumed / pulled as price fell to 26580.50 (3.5 pts through, 15:50:28-38), reloaded 8-10 lots at 15:50:40 as
  price came back over it; +17 pts to 26601.75 by 15:51:06.
Added variant (e) OVERSHOOT-AND-RECLAIM ('car skids past the stop sign', the user 12-11): a >= 4x order at price X disappears as price trades through X; price overshoots by
1-6 pts and within 15 s trades back through X the other way -> entry back away from X at that reclaim, stop beyond the overshoot extreme. Includes the 'wall broken, retest
stalls at X' entry (the 26630 15:54:48 case). Control: the same overshoot-and-reclaim at prices that had NO >= 4x order (so the order's part is separated from the move's).
All cases so far are 15:36-16:02; the close window is reported on its own.

## Amendment A4 (2026-12-16 17:36 ET, the user's read, before any outcome over the history)
The user: "NQ is a totally different animal, but it's there. There's not a solid wall. ES shows a little bit better ... you gotta watch the beginning, middle, and ends,
or at least the beginning and the middle, and then get the end." Tested as ONE sequence (the whole setup, not single pieces):
- BEGINNING: a parked order after a poke or a failed retest at a >= 4x order (variants c / e) -> entry with the new move (26590, 26598, 26630 cases: short).
- MIDDLE: while in the trade, orders >= 2x keep appearing or reloading BEHIND price (8-60 ticks, the 26618 / 26520 / 26507.5 offers over the 15:57-16:00 slide) = hold.
- END: a >= 8x order on the far side within 8 ticks of the running extreme (the 26450 bid) = exit; the turn trade from (a) is taken only when a beginning was seen.
Arms described side by side: (1) sequence-managed: enter at the beginning, hold while the middle keeps showing, exit at the end wall or when no middle order shows for 30 s;
(2) the same entries with a fixed first-passage exit (+/-0.75 U, 30 min); (3) end-wall turns with vs without a beginning seen in the prior 10 min.
ES is mapped the same way beside NQ (ESZ26 depth downloaded 2026-12-16, about 70 full days; the user: ES walls look more solid).

## Amendment A5 (2026-12-16 17:38 ET, the user: "It's just a matter of finding the signatures ... ES ... might stay between 5 and 20 volumes per bar")
The user's zoom translated for the scanner: their graph scales brightness to the visible bars, so "big" on a 5-20 volume chart = big against the largest orders seen over
the last (bars on screen x volume per bar) contracts traded: about 600 bars x 5-20 = 3,000-12,000 contracts (a VOLUME clock: about 1-3 minutes of RTH ES, longer overnight).
Each variant is run with TWO size references side by side: (i) x the median of the neighbours (as written) and (ii) as a share of the largest same-side order within 20 ticks
over the last 3,000 / 12,000 contracts traded (ES and NQ; NQ at 5-10 volume bars, the user's NQ zoom). Signature thresholds per reference: Range 2 (>= 60%) and Range 3 (>= 90%).

## Amendment A6 (2026-12-16 17:45 ET, after a blind flash-detector check on 15:30-16:05 ET, no outcome read)
Blind check (scratchpad nqflash/flash_detect.py; an order >= 3x its neighbours that shows, goes, shows again at the same price): 290 flashing prices in 35 minutes, top of the
list mostly round numbers. User marks: 26630 #6, 26590 #8, 26450 #19, 26584 #21, 26462 #25, 26629.75 #39; 26598 / 26618 / 26520 / 26507.5 / 26514 not flagged (steady, then gone
once: not flashing). So: (1) steady AND flashing orders both count; (2) flashing alone is common, the situation (beginning / middle / end, poke, overshoot) must do the filtering.
The user: "the size is going to be smaller because we're watching it in a much more frequent pulsing." So a pulsing order is also sized by what it ADDS UP to: total lots shown
across its showings (refills) and lots TRADED at that price while it was there (traded > shown = hidden / refilled size), beside its peak displayed size. Round vs non-round
prices reported separately (most flashing prices end in 0 or 5).

## Amendment A7 (2026-12-16 17:51 ET, before any outcome): explore / held-back split for NQ
As ES (docs/ES_WALLS_HISTORY_PREREG_20261216.md): NQ EXPLORE = depth days up to and including 2026-10-30 (July 10 - Oct 30); HELD BACK = 2026-11-02 .. 2026-12-15,
not read for outcomes until ONE check with the user's word. First run = the 10-s grid version of (a) TURN / (b) PUSH at 8x as written (scripts/tape_state/nq_flush_wall.py);
the 0.1-s variants (c)-(e) and the sequence (A4) follow in a separate event-level scanner, checked first on the user's 2026-12-16 cases.

## Result 1 — 10-s grid, (a) TURN / (b) PUSH at 8x, explore days only (2026-12-16 17:53 ET, look 1676)
89 explore days (79 with flush thresholds), 3,822 flushes (F median 110 ticks = 27.5 pts in 3 min; the user's 12-16 case was ~180 pts, so most of these are far milder).
fp = +1 the move went 0.75 U (median 230 ticks) the trade's way first within 30 min.
- TURN wall -0.036 (137) vs no wall -0.009 (3,685); by wall size small -0.161 (56), mid +0.108 (37), large +0.000 (44); days wall ahead 26/57. Drops -0.115 (78), rises +0.068 (59).
- PUSH wall -0.023 (172) vs no wall +0.012 (3,650); other RTH +0.110 (82) vs +0.004, Globex -0.119 (84) vs +0.018 (opposite signs).
- The 15:50-16:10 close window: 5 turn / 6 push walls in 89 days: nothing to read.
NOT SHOWN at the minute scale with these rules. Not a verdict on the fast signatures (c)-(e) or the sequence (A4), which this grid cannot see; also the flush rule caught
mostly small moves. Next: the 0.1-s event scanner, checked on the user's 12-16 cases first.

## Amendment A8 (2026-12-16 18:10 ET): the 0.1-s event engine, calibrated on the user's 12-16 cases, FROZEN before any explore day is read
scripts/tape_state/book_signatures.py replays each depth file event by event (CLEAR batches committed at end-of-batch), reads the book every 0.1 s. BIG = size >= R x the
median non-empty level within 20 ticks on its side. Signals (ask side -> short, bid side -> long), with controls at the prior 15-120 s high / low carrying no >= 3x order:
c park after poke (R 3), e overshoot-and-reclaim (R 4 at the order's PEAK while it showed, shown >= 5 s, big now or gone <= 2 s before the trade-through, overshoot <= 24 ticks,
reclaim within 16 s that HOLDS 1 s), d pull-and-reload (R 2, 2nd reload within 3 s, no control). Stops 1 tick past the poke / overshoot extreme (d: 4 ticks past X).
Entry at the signal snapshot's bid / ask + 1 tick slip; P&L in points at 60 / 300 / 900 s or at the stop (1 tick slip); $ per MNQ = points x 2 - $2.
Calibration on 2026-12-16 15:30-16:06 (look 1678; the user's cases, not explore / held-back): three fixes made there, and only there: (1) size at the order's peak while it
showed, (2) the reclaim must hold 1 s, (3) an order eaten / pulled within 2 s before the trade-through still counts. After them the engine fires on 5 of the 6 marked setups:
26584 reclaim long +41.5 pts at 300 s, 26629.75 reclaim short +164.9, 26590 park short +88.1, 26598 reclaim short -1.5 (stopped, fired a leg early), 26630 reclaim short -8.25
(stopped); 26462 only as a control. ~4,800 real signals on a full day (2026-10-15 counts only).
EXPLORE READ (no verdict, NQ days <= 2026-10-30): by type x real / control: n, mean points at 60 / 300 / 900 s, share > 0, mean risk, $ / MNQ; days real ahead of control
(c, e); session (15:50-16:10 close / other RTH / Globex); long / short; size (ratio) terciles; round (price ending .00 / .50 in points of 5) vs other. A cell is a LEAD only if
it is ahead of its control by >= 1 point at 300 s with n >= 200 and on >= 60% of days; then frozen for the ONE held-back check (Nov 2 - Dec 15) with the user's word.

## Result 2 — the frozen 0.1-s engine on NQ explore days (2026-12-16 18:26 ET, looks 1679 / 1680; scratch drift + dig scripts are explore-only maps)
89 NQ days 2026-07-10..10-30, 433,445 signals (230,189 real, 203,256 no-order controls; ~4,900 a day). With the A8 stop (1 tick past the poke / overshoot):
- park after poke: real -1.06 pts at 300 s (25,388), control -1.11 (86,383), 42/89 days ahead; close window -0.46 (900) vs -0.83.
- overshoot-reclaim: real -1.05 (41,287), control -1.15 (116,873), 49/89 days ahead; close -1.18 vs -1.41.
- pull-reload: -1.17 (163,514), no control. Every type: ~89% stopped (median -3 pts), top 5% +17 pts; the mean loss is about the entry / exit cost.
No stop, direction only (mid from the second after the signal): every type and session within +-0.3 pts at 300 s; real minus control at 300 s from -1.10 (t -1.2) to +0.77 (t +0.5),
38-49 % of days ahead. Bigger orders (top 2% / 0.5%, 24-46x nearby size) are no better. After a 10/20/40-pt 2-min run into the price, real vs control within noise; the best of ~30
dig cells (overshoot-reclaim after a 20+ pt run with a top-10% order: +0.44 pts raw, +1.81 over control, t +1.5, 55/89 days) is what ~30 cells give by chance and below cost.
Pivot map (look 1680): at real 20-pt turns the signatures appear ~1.6-1.9x more often than at random seconds, but the no-order controls do too (RTH x1.31-1.43 both,
Globex x1.67-1.73 vs x1.64-1.86): the price retesting its recent high / low is what marks the turn, not the order.
VERDICT (NQ explore): NOT SHOWN; no cell meets the A8 LEAD bar, and the row 624 retire rule is met for NQ. The user's marked cases were real (engine found 5 of 6, three big
winners) but the same picture appears ~5,000 times a day without the turn. ES (ESZ26 front month 09-14..10-30, look 1681) is scanned with the same frozen engine before row 624 closes.

## Amendment A9 (2026-12-16 18:30 ET): FLASH LINES, the user's correction, written before any line / retest outcome is computed
The user (18:28): "we weren't just looking for a flash every time; we were looking for several flashes ... at certain lines that hold ... a place to retest the wall as support and
resistance or come close to it ... if it tends to be flashing at known market levels, that's another good confluence ... we're looking for lines, not singular flashes".
Script scripts/tape_state/flash_lines.py (same depth replay as book_signatures.py; NQ explore days <= 2026-10-30, ES = ESZ26 front month 09-14..10-30; held back untouched).
- FLASH: at each 0.1-s read, a price within 60 ticks of the best on its side is BIG when its size >= 3x the median non-empty level within 20 ticks on that side (the blind
  detector that ranked the user's 12-16 marks). A SHOWING = the price BIG continuously >= 0.3 s (a > 1 s gap starts a new showing). Stored: start, end, price, side, peak.
- LINE at time t: a price p with >= 3 showings at p +- 1 tick (either side) that STARTED in [t - 30 min, t). Dose bins by that count: 0, 1-2, 3-5, 6-11, 12+.
- KNOWN LEVEL (fixed list, only once known): PD_HIGH/LOW/CLOSE/VAH/VAL/POC, PD_IB_HIGH/LOW, PW_HIGH/LOW/VAH/VAL/POC, PM_HIGH/LOW/VAH/VAL/POC, 3M_/PY_ POC/VAH/VAL,
  WEEKLY_OPEN, MONTHLY_OPEN (whole session); ONH/ONL, DAILY_OPEN (from 09:30); OR5 (09:35), OR15 (09:45), OR30 (10:00) HIGH/LOW; IB_HIGH/LOW (10:30). Trade date = ET date
  of (time + 6 h). Confluence = a known level within 4 ticks of p.
- RETEST: price has been >= 20 ticks (NQ, 5 pts; ES 8 ticks, 2 pts) away from p on one side, then comes within 2 ticks (from below: best ask >= p - 2 ticks; from above: best
  bid <= p + 2 ticks). One retest per away-cycle per price. Candidates: every price with >= 1 showing in the prior 30 min, every known level in effect, and 300 random prices a
  day inside the day's range (0-flash control). Touches at the same second within 4 ticks of each other are ONE event, labelled by the most flashes among them.
  From below = resistance -> SHORT; from above = support -> LONG.
- OUTCOMES: HOLD = mid goes 10 pts (ES 3) back to the approach side of p before 10 pts (ES 3) through p, within 30 min; DIR = points with the side at 300 s from the mid of the
  second after the touch (no stop); $ = bracket from that mid +- 1 tick slip, target and stop 10 pts (ES 3) from entry, 30-min clock: $ / MNQ = pts x 2 - 2, $ / MES = pts x 5 - 4.50.
- EXPLORE READ: HOLD / DIR / $ by flash bin x known level (2 x 5) x session (15:50-16:10 close, other RTH, Globex) x side; days ahead of the 0-flash, same known-level, same-session
  cell; count of earlier HELD retests of the same line that day (a line that has held). LEAD only if 3+ flash lines beat the 0-flash retests in the same known-level cell by
  >= 5 points of HOLD rate AND >= 1 pt DIR (ES 0.25) with n >= 200 and on >= 60% of days; then frozen for ONE held-back check (Nov 2 - Dec 15) with the user's word.

## Amendment A10 (2026-12-16 18:35 ET, written before any explore-day line outcome): LINE = a standout price, calibrated on the user's 12-16 marks only (structure, not outcomes)
On 12-16 at 3x almost every price flashes (median retested price: 15 showings in 30 min; 72% have >= 3), so A9's '>= 3 showings' does not pick out a line. The user's lines are
prices that flash far MORE than the prices around them: STANDOUT = showings at p +- 1 tick / (3 x mean showings per price 2-20 ticks away, same 30 min) + 1. The user's marks:
26584 3.4-3.7, 26590 3.5, 26630 / 26629.75 early 2.8-3.1, 26462 2.7-2.9, 26520 5.9 (the one-off fast shorts 26598 0.5 and 26507.5 0: single flashes, not lines). Day median 0.96.
LINE (frozen) = >= 3 showings AND standout >= 2.5. Control = retests of background prices (standout < 1), same session x known-level cell. Bins: < 1, 1-2.5, 2.5-4, 4-6, 6+.
Dedupe changed to non-max suppression (strongest touch kept; any other on the same side within 4 ticks and 10 s dropped). Everything else as A9, LEAD bar unchanged.

## Amendment A11 (2026-12-16 18:37 ET): the TRADE is the re-approach + bow-away, the user's correction; written before any explore line outcome (the A10 scan was stopped unread)
The user (18:36): the line IS the wall; "we're taking the trade once price reapproaches the wall, two or three or four times, not the first time out ... a flash and we're on watch
for the next flash and seeing what price does ... if price bows away from that and starts to create downward momentum, it's something to get in on"; the flash comes and goes
(gaps of seconds to a minute are normal); size of the flash matters ("huge volume dictates a move more than small"); context: volume, relative volume, volatility, speed;
known levels should include every 50- and 100-point number.
- LINE: as A10 (>= 3 showings in 30 min at p +- 1 tick, standout >= 2.5; on/off showings count, gaps are normal).
- APPROACH NUMBER: retests of p in the prior 60 min that day + 1 (A9 retest rule). PRIMARY = approaches 2-4; approach 1 and 5+ described.
- ENTRY (bow-away): after the retest, within 120 s, the mid moves >= BOW (NQ 4 pts, ES 1 pt) back to the approach side of p before it goes > THRU (NQ 2 pts, ES 0.5) through p;
  entry the next second at ask + 1 tick (long) / bid - 1 tick (short). No bow-away = no trade.
- EXITS: (s) scalp bracket 10 / 10 pts (ES 3 / 3) from entry; (b) structure: stop 3 pts (ES 0.75) through the line, target 2x that risk; both on a 30-min clock; DIR300 (no stop).
  $ / MNQ = pts x 2 - 2; $ / MES = pts x 5 - 4.50.
- CONTROL: background prices (standout < 1) with the SAME approach number and the SAME bow-away entry and exits (the placebo for the asymmetric (b)).
- SIZE: the biggest showing at the line in the 30 min (peak lots) and its peak ratio; terciles within session.
- LEVELS: structural list (A9) / a 100-point number / a 50-point number (ES: 50 / 25) within 4 ticks / none.
- CONTEXT (described only, known before the entry): speed = |mid move| over the prior 60 s; relative volume = the last 15 complete minutes' volume / its same-clock median over the
  prior 20 sessions (stitched 1-min bars, bars stamped at start); relative range = 30-min high-low / same-clock 20-session median; VIX9D / VIX and VXN (ES: VIX) at the prior
  close above their 250-day medians; re-flash (a showing at the line between the retest and the entry).
- LEAD (explore): approach 2-4 line bow-away entries beat the background bow-away entries (same approach numbers) by >= 1 pt DIR300 (ES 0.25) with $ > 0 after cost on (s) or (b),
  n >= 200, ahead on >= 60% of days. Then frozen for ONE held-back check (Nov 2 - Dec 15) with the user's word. Context / size / level splits are maps, not verdicts.
A11 addendum (before results; the user asked whether volatility / speed sets where price goes from the line): every context split also reports the SIZE of the move after the entry
(mean |points| at 5 min). Earlier work (row 267, T5A) found volatility forecasts move size, not direction; here speed / relative volume / range are read as a target-size question
(scalp vs bigger trade), the line + bow-away as the direction question.
Result 2 addendum (pivot map, all 89 days, look 1680): at 20-pt turns, signatures appear 2.0x (park, overshoot) vs random seconds; controls 1.6-1.8x. Precision: of the real
signals, 26-29% sit at a 20-pt turn (extreme 60 s before .. 30 s after) vs 17-22% for the no-order controls (overshoot-reclaim 26.5% vs 16.7%): the order IS somewhat more often at
a real turn than the same price move without it, but that did not turn into points at 1 / 5 / 15 min (Result 2). Superseded as the main question by A9-A11 (lines, not single flashes).

## Amendment A12 (2026-12-16 18:43 ET, written before any line outcome): stops and targets from a NEXT-MINUTES move forecast (the user, ~18:42)
The user: VIX1D gives the whole day's move; what is needed is how far price will go in the next few minutes, at the line: "this line creates support / resistance, that gives the
direction; volatility can tell us stops and targets".
- FORECAST (scripts/tape_state/flash_lines_brackets.py, stitched 1-min bars, causal: only bars complete before the entry minute and prior sessions):
  F5 = expected 5-min high-low = exp(a + b1 log(same-clock 20-session median of the 5-min range) + b2 log(last 15 complete minutes' range / its same-clock 20-session median));
  F15 the same for 15 min. a, b1, b2 fitted by least squares on explore minutes only (<= 2026-10-30; held back untouched), reported with fit (R2) against the clock-only forecast.
- BRACKETS sized by the forecast (all from the A11 bow-away entry, the next second's ask / bid +- 1 tick; stop checked first each second):
  F-scalp: target 1.0 x F5, stop 1.0 x F5 from entry, 15-min clock.   F-structure: stop 0.5 x F5 through the line, target 2 x that risk, 30-min clock.
  F-runner: stop 0.5 x F15 through the line, target 1.0 x F15 from entry, 60-min clock.  Fixed 10 / 10 (A11) kept for comparison. Same rules on the background control.
- READ: as A11 (lines vs background, approach 2-4, day-level, n >= 200, >= 60% of days, $ > 0 after cost); plus whether F5 predicts the size of the move after the entry.

## Result 3 — flash LINES, re-approach 2-4 + bow-away, forecast-sized exits (2026-12-16 19:08 ET, looks 1682 / 1683; explore only, held back untouched)
NQ 89 days (1.04 M retests, 507 k bow-away entries), ES 35 days (ESZ26 front month).
- PRIMARY (A11, NQ, approach 2-4): lines (>= 3 showings, standout >= 2.5; 19,231 trades, ~216 a day) vs background (48,553): DIR300 +0.41 vs +0.24 (+0.29 / day, t +1.5, 50/89 days);
  fixed 10/10 -$3.71 vs -$3.95 per MNQ (t +1.2, 52/89); structure -$3.99 vs -$4.17. Approach 1 and 5+ no better. Sessions / sides within noise. NOT SHOWN (bar: >= 1 pt, >= 60% days, $ > 0).
- Size: bigger flashes are NOT better (lots terciles <=10 / 10-17 / >17: DIR300 +0.75 / +0.55 / -0.07; top 5% >= 45 lots -0.07). Levels: known +0.02, 100-pt +0.73, 50-pt +1.04,
  none +0.40 (no control split; small). Re-flash +0.32 vs none +0.45. Speed, relative volume (lines > 1: +0.64 vs bg +0.33), relative range, VIX9D/VIX, VXN: all within ~0.5 pt,
  every cell negative after cost. Speed / relative volume / VXN set the SIZE of the move after entry (|5-min move| 13.6 slow vs 21.8 fast), not its direction.
- NEXT-MINUTES FORECAST (A12): F5 (5-min high-low) R2 0.50 vs clock-only 0.34 on explore minutes (NQ; ES 0.54 vs 0.38), 51% realized under forecast; after the line entries
  corr(log F5, log realized 5-min range) 0.73, realized / F5 1.09. Forecast-sized brackets (F-scalp, F-structure, F-runner): lines = background (all |t| <= 1.6), all negative.
- DIG (not frozen, ~10 cuts looked at): brightest lines (standout >= 10, ~5.6 a day): DIR300 +2.07 vs +0.24 (t +2.1, 43/79 days = 54%), 10/10 -$1.99 vs -$3.95, forecast brackets
  worse (runner -$18.47); entered AT the line instead: HOLD 55.0% vs 54.6%, $ -2.84. ES brightest +0.20 vs +0.01. Does not meet the bar, does not replicate on ES.
- ES (A11): lines vs background all within noise (approach 2-4 3/3 bracket -$8.11 vs -$7.62 per MES; 13/35 days).
VERDICT: NOT SHOWN on NQ and ES. Row 624's retire rule (no cell ahead of its control on >= 60% of days) is met for the order-book signatures AND the flash lines as defined here.
What stands: the depth replay finds the user's lines (5 of 6 marks; standout 2.7-5.9); the next-minutes forecast is a working stop / target sizing tool (corr 0.73 after entries).

## Amendment A13 (2026-12-16 19:20 ET, written before any CL / GC line outcome): the same frozen flash-line engine on crude and gold (the user: "continue on with the other instruments")
Engine, line definition, trade and read exactly as A10-A12 (flash >= 3x, line >= 3 showings + standout >= 2.5, approach 2-4, bow-away entry, fixed + forecast-sized brackets,
line vs background standout < 1). Book-structure settings stay in TICKS (60-tick window, 20-tick neighbourhood). Price-path distances are NQ's scaled by the median realized
5-min range on explore minutes (NQ 22.25 pts; CL 0.180 -> x0.00809; GC 3.90 -> x0.1753), rounded to ticks (min 1):
  CL: away 4, near 1, scalp H 8, bow 3, thru 2, structure 2 ticks;  GC: away 9, near 1, H 18, bow 7, thru 4, structure 5 ticks.
FRONT MONTH ONLY (the stitched 1-min bars' contract for the trade date; depth file of that contract >= 50 MB): GC = GCZ26 2026-07-30..10-30, 67 explore days (held back 11-02..12-15:
20 days); CL = CLQ26 06-18..07-20 + CLZ26 late Oct, 28 explore days (CLU26 / CLV26 / CLX26 depth was never pulled; back-month files are not used); held back CLF27 18 days.
$ per micro: MCL $100 / pt, MGC $10 / pt, $2 round-trip commission + the sim's 1-tick slips. Levels: round numbers only (CL $1.00 / $0.50; GC $50 / $25); no structural level
table for CL / GC. Context: OVX (CL) / GVZ (GC) instead of VXN, VIX9D / VIX, relative volume / range, speed, as A11. Same LEAD bar (DIR300 >= the line's own 0.045 x F5-scaled
1 pt NQ equivalent: CL 0.01 / GC 0.18, n >= 200, >= 60% of days, $ > 0 after cost); ONE held-back check only with the user's word.

## Result 4 — A13 crude and gold (2026-12-16 19:32 ET, look 1684; explore only, front month only, held back untouched)
- GC (GCZ26, 67 days; 8,478 line trades approach 2-4 vs 32,529 background): DIR300 +0.09 vs -0.02 (+0.10 / day, t +1.3, 38/67) — bar 0.18 not met. Fixed bracket -$5.59 vs -$5.83 / MGC.
  Forecast-sized brackets: lines lose LESS than background: F-scalp -$4.32 vs -$5.69 (+1.41 / day, t +2.0, 43/67 = 64%), F-structure -$4.42 vs -$5.84 (t +2.0, 57%), F-runner
  -$3.71 vs -$6.51 (+2.66, t +2.4, 63%); every cell still negative after cost (the background bow-away entry itself loses ~$2.5 before cost in gold). Close window (15:50-16:10)
  +0.74 vs -0.06 (t 2.4, n 91, 18/32 days; not gold's settlement window). Size, round $50 / $25, re-flash, speed, rel volume / range, VIX9D/VIX, GVZ: no split above ~0.25 pt.
  Brightest lines (standout >= 10, 16 a day): +0.07 vs -0.02.
- CL (28 days: CLQ26 June-July + CLZ26 late Oct): lines = background on every exit (approach 2-4 1,348 vs 8,507; 14-15 / 28 days). CLU26 / CLV26 / CLX26 depth was never pulled.
- Forecast (A12) carries over: F5 R2 CL 0.45 / GC 0.41 (clock only 0.32 / 0.29); after entries corr 0.57 (CL) / 0.66 (GC), realized / F5 1.02 / 1.12.
VERDICT: NOT SHOWN on CL and GC (no cell meets the A13 bar; all $ < 0). The one consistent pattern: gold lines lose less than gold background with forecast-sized exits.

## Amendment A14 (2026-12-16 19:33 ET, written before any outcome under this definition): the WALL = the brightest price on the screen (the user: "a crazy amount of volume relative to the rest")
BRIGHTNESS at p = sum over showings (A9 flashes) at p +- 1 tick that started in the prior 30 min of peak lots x seconds shown (what the heatmap integrates). Rank among every
price within 100 ticks (NQ 25 pts; ticks for all markets, as A13) by the same 3-tick sum. Calibration on the user's 12-16 marks only (structure): 26630 / 26629.75 offer rank 1,
40x / 111x the median lit price; 26450 bid rank 1, 41x; 26520 offer rank 1, 23-31x; the 'buried' / fast ones 26584 / 26590 / 26507.5 / 26598 rank 18-75, 2-13x.
WALL (frozen) = rank 1 AND >= 20x the median lit price within 100 ticks. Trade, exits, control and bar exactly as A11 / A12 / A13 (approach 2-4, bow-away entry; fixed + forecast
brackets; background standout < 1; NQ >= 1 pt DIR300, ES 0.25, GC 0.18, CL 0.01, $ > 0, n >= 200, >= 60% of days). Walls at approach 1 / 5+ and rank 1 at 10-20x described.
Explore days only (NQ <= 10-30, ESZ26 09-14..10-30, GC / CL front month); script scripts/tape_state/flash_walls_bright.py on the stored scans.

## Result 5 — A14 brightest walls (rank 1 on the screen, >= 20x the median lit price), all four markets (2026-12-16 19:36 ET, look 1686; explore only)
- NQ (88 days, 1,982 approach-2-4 bow-away trades, ~22 a day): DIR300 -0.17 vs background +0.24 (t +0.4); every exit within noise. Close window n 24 (+5.9 pts, too few).
- ES (28 days, 129): -0.01 vs +0.01; fixed / forecast exits within noise.   CL (20 days, 87): 0.00 vs 0.00.
- GC (67 days, 1,296 trades, ~19 a day): DIR300 +0.34 vs -0.02 (+0.35 / day, t +2.6, ahead 45/67 = 67%) — both halves (+0.40 / +0.29), both sides (bid -> long +0.29,
  offer -> short +0.40). $ / MGC after cost: F-scalp -$0.79 vs -$5.69 (t +3.2, 45/67), F-runner -$0.73 vs -$6.51, F-structure -$2.39; before the $2 commission F-scalp +$1.21.
  RTH (336) F-scalp +$1.58 / F-runner +$4.57, Globex (948) -$1.63 / -$2.59; first half F-scalp +$0.52, second half -$2.14. Entered AT the touch (every approach 2-4, no
  bow-away conditioning): HOLD 57.6% vs 56.9%, -$4.84: the information is in the move AWAY from the wall, not in the wall holding.
VERDICT: GC brightest walls meet the direction parts of the bar (>= 0.18, >= 60% of days, n >= 200) but NOT $ > 0 after cost -> not a LEAD; no held-back check proposed.
NQ / ES / CL: NOT SHOWN. Recorded as the strongest pattern of the wall work: gold, brightest wall, 2nd-4th re-approach, bow-away.

## Amendment A15 (2026-12-16 19:57 ET, before any outcome under this definition): the wall on the VOLUME CLOCK (the user: "did you look at NQ from a 250V bar level?")
On a 250-volume chart a wall's brightness grows with the VOLUME that trades while it sits, not the seconds. VOLUME-CLOCK BRIGHTNESS at p = sum over showings (A9) at p +- 1 tick
of peak lots x contracts traded in the whole contract during the showing; lookback = showings that started within the last 25,000 contracts (NQ; ~100 bars of 250V; ES 60,000 ~
the same share of its volume) before the touch. Rank among prices within 100 ticks; WALL250 = rank 1 AND >= 20x the median lit price (A14 thresholds, unchanged).
Trade volume from the chart contract's own Sierra .scid (NQU26 / NQZ26 by the depth file's contract; ESZ26). Calibrated on the user's 12-16 marks (structure only) before any
explore outcome; trade, exits, control and bar exactly as A11-A14. Script scripts/tape_state/flash_walls_vol.py. Explore days only.

## Result 6 — A15 volume-clock walls (2026-12-16 20:02 ET, look 1687; explore only)
Calibration: the user's 12-16 marks on the volume clock: 26630 rank 1 (20.5x), 26450 rank 1 (26x), 26629.75 rank 2 (53x), 26520 rank 4 (20x); 26590 / 26584 / 26598 / 26507.5 rank 24-88.
- NQ (89 days; 1,017 approach-2-4 walls on 84 days): DIR300 +0.52 vs background +0.24 (+0.79 / day, t +0.7, 46/82 = 56%); F-runner +$1.89 / MNQ vs -$3.78 (t +1.5, 41/84),
  F-scalp -$3.16 vs -$3.00, fixed -$3.46. Offer wall -> short +1.82 pts / F-runner +$5.12 (486); bid wall -> long -0.68 / -$1.05 (531). RTH +1.12 vs +0.28 (392), Globex +0.75
  vs +0.08 (603). Halves +0.83 / +0.09. Top-3 (described): -0.16. NOT a LEAD (DIR < 1 pt, < 60% of days).
- ES (35 days; 154 walls): +0.65 vs +0.01 (t +0.8, 19/32); F-scalp -$1.75 vs -$7.24 / MES; RTH (69) F-scalp +$1.91, F-runner +$3.64. n < 200: described.
Pattern across A14 / A15 (described, not tested): offer walls -> short run ahead of bid walls -> long in NQ, ES and GC.

## Amendment A16 (2026-12-16 20:08 ET, before any outcome under it): the same volume-clock wall at 10V (the user: "So try 10v")
As A15 with the screen = the last 100 bars of 10V: NQ 1,000 contracts, ES 2,400 (A15's ES/NQ volume ratio). Because the window is short, a showing counts if it OVERLAPS the
window (not only if it started in it), weighted by peak lots x contracts traded inside the window while it showed. WALL10 = rank 1 within 100 ticks AND >= 20x the median lit
price. Calibration on the user's 12-16 marks (their screenshots were 5-10V) before any explore outcome; trade, exits, control and bar as A11-A15. Explore days only.
A16 calibration (20:10, structure): with minute-level mark times only, 26450 rank 1 (25x), 26629.75 rank 1 (7x), 26584 rank 2 (12x), 26520 rank 7 (8x), 26630 at 15:52 not lit in
that 1,000-contract window. Rule kept (rank 1, >= 20x); DESCRIBED only (not a verdict): rank 1 at >= 5x.

## Result 7 — A16 10V volume-clock walls (2026-12-16 20:11 ET, look 1689; explore only)
- NQ (89 days; 1,472 approach-2-4 walls, ~17 a day): DIR300 +0.07 vs background +0.24 (t +0.5, 41/88); every exit within noise (F-runner -$1.43 vs -$3.78, t +1.2). Halves -0.58 / +0.84.
  Described: rank 1 at >= 5x (2,921): +0.75 vs +0.24 (t -0.2 per day); approach 5+ walls (2,877): +1.16 vs +0.07 (t +2.0, 55/87 = 63%), F-structure -$1.23 vs -$4.04 (t +2.2):
  a side cut, every exit negative after cost.
- ES: 26 walls in 35 days (13 at approach 2-4): a 2,400-contract window rarely lets one ES price reach 20x; nothing to read.
VERDICT: NOT SHOWN at 10V. Across A14-A16 the time clock, 250V and 10V give the same answer on NQ: the brightest wall's bow-away does not beat an ordinary price's.
Result 7 addendum (approach number, described on looks 1686/1687/1689 data; the user 20:1x: "don't take it on first approach and get run over"): NQ bow-away trades at the
brightest wall by approach number, time clock / 250V / 10V vs ordinary prices: 1st -0.84 / -1.79 / -0.80 vs +0.72 (A14 t -2.4, A16 t -2.2, A15 t -1.6 per day); 2nd -0.65 /
-0.74 / +0.29 vs +0.45; 7-9 +0.56 / +0.31 / +1.86 and 10+ +0.98 / +0.30 / +1.42 vs ~+0.07. The user's rule holds: the first approach to a bright wall is the worst trade
(run over). Approach 7+ leans the right way (+0.30..+1.56, t ~1.3, 53/89 days) but exits are negative after cost except 10V F-structure +$0.25 (t 1.9): not a lead.

## A17 + Result 8 — time held without a cross-through (2026-12-16 20:17 ET, look 1690; explore only; the user: "what if you give it a certain amount of time without crossing the line")
Same NQ bright walls (time clock / 250V / 10V, rank 1 >= 20x) and ordinary prices as A14-A16. "Crossed" = the mid more than 2 pts (thru) on the far side of the line.
(a) Age = seconds since the line was last crossed, at the touch; bow-away entry, 5-min points. (b) Wait T (30 s / 60 s / 2 min / 5 min) after the touch; enter at T only if
price has not crossed in T; exits 5-min points, fixed 10/10, stop 3 pts through the line with a 2R target ($ per MNQ after $2).
- (a) No steady pattern: held 10-60 min leans with the wall (+1.5..+2.6 vs ~0, t up to 1.9) but held 60 min+ is negative (-0.17 / +0.04 / -0.64 vs +0.50, t -1.6 / -0.4
  / -1.8) and a FIRST approach to a line held 30 min+ is still run over (-0.99 / -2.05 / -0.68 vs +0.59, t -2.1 / -1.3 / -1.9).
- (b) A wall survives the wait no more often than an ordinary price (60 s: 66% / 64% / 70% vs 65%; 5 min: 33% / 32% / 36% vs 32%). Waiting does make the wall trade
  lose less than an ordinary price's (time clock, 60 s: stop-through-line -$2.94 vs -$4.46, t +2.4, 52/89; 2 min fixed 10/10 -$3.22 vs -$4.14, t +3.2) but EVERY wall
  exit is negative after cost (about -$2 to -$4.4 a trade; about -$1 to -$2.4 before cost). Wait 60 s + approach 2+: +0.51 / +0.83 / +0.61 pts vs +0.03 (t 2.0 / 0.7 / 1.8);
  halves mixed (250V +1.53 / -0.06; 10V +0.91 / +0.23); first approach after a 60-s wait still negative (-0.58 / -2.13 / -0.41 vs +0.12).
VERDICT: NOT SHOWN. Time held adds nothing the approach count does not already say: walls do not hold price better than ordinary prices over the next minute, and the
wait-then-enter trade loses money after cost on every exit. Held-back untouched.

## Amendment A18 (2026-12-16 20:54 ET, written before any outcome under it): the book NUMBERS at the touch — MAP, explore only (look 1692)
The user: "Maybe it's the numbers ... the aggregate resting orders or the size of those resting orders or some standard deviation thereof ... It might just be the size of the orders."
scripts/tape_state/wall_numbers.py re-reads each explore day's depth and, at the end of every stored flash_lines touch second, records on the side facing price: size at the line
(p +- 1 tick), order count there (Sierra NumOrders), average order size (size / orders), size vs the median non-empty level within 20 ticks, size as a z-score within the
day / session (log size; same-day pooled: a map, not a tradeable rule), and wall-side vs other-side resting total within 20 ticks of the best (imbalance).
Quintiles within session (RTH / Globex; the close excluded) vs DIR300 from the touch (all touches) and the bow-away entry's 5-min points; approach 2+ and approach 1
separately; Q5-Q1 per day. A MAP: anything that shows gets one frozen check of its own, written before it is run.

## Result 9 — A18 book numbers at the touch (2026-12-16 21:02 ET, look 1692; explore only; 89 days, 1,015,359 touches; quintile ties broken at random after a first pass
where row-order ties piled one quintile onto early days)
- Approach 2+ (repeat visits), RTH: bigger numbers lean slightly toward the line holding: size Q5-Q1 +0.36 pts per day (t +1.4, 42/81), average order size +0.33 (t +1.5, 46/81),
  size vs nearby median +0.38 (t +1.6, 45/81); order count +0.21 (t 0.8); z-score -0.04. Globex: nothing (all |t| <= 0.9). Imbalance (wall side vs other side total): no help (t -1.1 / -0.8).
- Approach 1 (first visit), RTH: the BIGGER the size, the more price goes through: size Q5-Q1 -3.46 pts (t -2.1), average order size -3.13 (t -2.2), z-score -3.06 (t -1.8), size vs
  median -2.56 (t -1.8); Globex same sign, weaker (t -0.6..-1.1); Globex imbalance -3.66 (t -2.1). The size measures are correlated (one finding, not four).
- 24 cells: a couple of |t| ~2 is about what chance gives; the first-approach sign is the same in every size measure and both sessions, and matches Result 7 (first approach run over).
VERDICT (map): the raw numbers do not make a trade on their own. Repeat-visit leans < 0.5 pt. First visit: big resting size draws price through it (fits the user's rule:
do not take the first approach). Nothing tuned or checked on held-back; any rule from this gets its own frozen check, written first.
