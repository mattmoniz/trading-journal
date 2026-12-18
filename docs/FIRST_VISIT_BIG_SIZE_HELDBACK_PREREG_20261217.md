# Row 632: first visit to a big resting size goes THROUGH it, ONE frozen check on held-back NQ depth days (prereg, frozen 2026-12-17 09:26 ET)

The user's word, 2026-12-17: "If you think it's worth it, do it" (after the rule was laid out to them).
Source leads (both explore, neither proven): row 624 A18 (docs/NQ_FLUSH_WALL_EXPLORE_20261216.md Result 9, look 1692): first approach, cash hours, the bigger the resting
size at the line, the more price goes through: size Q5-Q1 -3.46 pts over 5 minutes per day (t -2.1, 81 days). Row 631 (look 1707): overnight, unusually much size in front
of a leg -> the leg went on more (fw p 0.088). Use if it holds: a FILTER (do not buy at a big bid / short at a big offer on the first visit), not a trade.

## The rule (frozen; the code is the A18 code, unchanged: flash_lines.scan_day -> wall_numbers.scan_day)
- Touch = a flash_lines retest of a line price (the stored scan's events), cash hours (sess 'rth', 09:30-15:50), FIRST approach (appr == 1: no touch of that price in the past hour).
- Size = q, the committed resting lots at the line +- 1 tick on the side facing price at the end of the touch second.
- BIG = q >= 16 lots (the explore 80th percentile of first-approach cash-hours touches; 20.5% of them). SMALL = q == 0 (the explore 20th percentile is 0; 31.6%).
  Absolute cutoffs frozen from explore; the held-back shares are printed, not used.
- Outcome = dir300: the 5-minute mid move from the touch, signed so + = away from the line (it held) and - = through it, in points.
- Statistic: per day, mean dir300 of BIG touches minus mean of SMALL touches (days with both); t over days.

## Window
NQ .depth days 2026-11-02..2026-12-16 (39 usable files >= 20 MB; the largest NQ contract file each date, so NQH27 from 12-15). Never read for this question before;
explore ended 2026-10-30. The look is logged BEFORE the scan (the scan writes outcome columns).

## Bar
- PASS: mean per-day difference < 0 with one-sided p <= 0.05 (t <= -1.69 at ~38 days) and BIG's mean dir300 < SMALL's in the pooled touches too.
- LEAN: same sign, one-sided p <= 0.10.
- NOT CONFIRMED: anything else. Fewer than 20 days with both = TOO FEW.
- Described beside (not counted): Globex first approach, the same split; approach 2+; shares of BIG / SMALL in the window; the VIX9D/VIX split.

## Power (stated before)
Explore per-day sd about 14.8 pts. At 39 days: expected t about -1.5 if the explore size is true (PASS about 40%), about -0.7 at half size (PASS about 12%); 5% false PASS
if nothing. The explore number was the best of correlated size measures, so it is likely inflated.

## Next step tree
PASS -> a standing note on the card ("first visit to big size: do not stand in front of it") + forward count, no orders. LEAN -> forward count only.
NOT CONFIRMED -> stays a described lean; no paper log.

## Result (2026-12-17 09:55 ET, look 1709; one run; resumed once under the same look after a stale cached 12-16 scan without its .S.npy stopped the book stage
before any outcome was computed: that file was moved to scratch/tape_state/flash_lines/aside_20261217/ and 12-16 rescanned with the same code)
- Cash hours, first approach: 15,517 touches on 39 days, 33 days with both kinds. BIG (>= 16 lots) 694 touches, mean 5-min move +4.21 pts (AWAY from the line, i.e. held);
  SMALL (0 lots) 6,779, -0.20. Per day big minus small -0.65 pts, t -0.13, one-sided p 0.45, 17 of 33 days below. VERDICT: NOT CONFIRMED.
- The book thinned a lot: BIG was 20.5% of first-visit touches on explore days and only 4.5% here (Nov-Dec ranges much wider). The frozen absolute cutoff therefore
  picked a rarer group; no re-cut on these days (it would be a second, post-hoc look).
- Described: Globex first approach per day +4.56 (t +1.5, the wrong way for the rule); repeat visits cash hours +0.33 (t 0.6).
- Read: "big size on the first visit gets run through" did not carry into Nov-Dec. It stays an explore lean (A18) with no paper log.
