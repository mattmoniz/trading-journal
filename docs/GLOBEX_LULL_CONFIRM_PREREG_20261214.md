# Globex lull after a down run: frozen confirm (register row 531)

Frozen 2026-12-14 10:38 ET, before any outcome on 2016-09-12..2024-12-31 is read. Script `scripts/tape_state/globex_lull_confirm.py` (sha recorded at freeze: 278b0f868f03658a), family / claim `globex_lull_confirm_20261214`, one EXPLORE look, tests = 2.

## The question
Row 441's replay found that in Globex, after price has run DOWN for an hour, a lull (3+ consecutive slow 500-volume bars, speed at or below the 25th percentile of the same 30-minute slot over the prior 10 sessions) is followed by more down: H20 +14.71 pt lull-minus-baseline (t 3.74, 88 days). Does it hold on 8 unread years of tick-built bars, and can it be traded?

## Lookahead found while building (hr-020): the counted test changed BEFORE the look
The lead's event bar is the lull's LAST slow bar. That bar is known to be the last only once the NEXT bar has closed fast, yet the lead enters at that next bar's OPEN. So the lead used one bar it could not have seen. The counted tests are therefore on the **CAUSAL** variant: the event is the lull's **3rd** slow bar (known when it closes), the entry is the next bar's open. The lead as found is reported beside, so the share of the 14.7 pt that was hindsight is visible.

## Counted tests (2, Holm at 0.10, one-sided)
1. `COUNTED_CAUSAL_DOWN_H20`: per trade day, mean H20 forward move of the CAUSAL down-run lull events minus the mean of the same day's non-lull baseline bars (same tag, same measure); test the mean of the per-day differences > 0 (HAC p, day-blocked CI).
2. `COUNTED_CAUSAL_SHORT_NET_H20`: per trade day, the mean net $ of the tradeable short (1 MNQ, entry next bar open, close H20, $2 / point, $2 round trip); mean > 0.

PASS = Holm p <= 0.10, overall mean > 0 and both halves (split 2021-01-01) > 0. LEAN = raw p <= 0.10 with the same sign checks. Else NOT SHOWN.

## Beside (described, not counted)
- The LEAD as found (H20 and H10), the CAUSAL and LEAD up-run cells, H10 cells.
- Trade net for both variants; a random-direction placebo on LEAD and CAUSAL.
- Context splits (standing rule, user 2026-12-14), on CAUSAL and on LEAD: stress = VIX9D/VIX at the prior close vs its trailing 250-day median; iv = VXN at the prior close vs its trailing 250-day median; rel_volume = volume in the session before the lull vs the same window's 20-session median. Imported from `zn_auction_concession.py` (hr-022). Described only, never counted; a split that looks good goes to the forward log, not to a verdict.

## Unsigned counts (read before freezing; no means)
- 2,141 days read, 27 roll / missing-evening days without events.
- CAUSAL down events 6,162 on 1,850 nights (median 3 a night), 1,846 days in the statistic.
- Per-day difference SD 16.2 pt; design MDE 0.80 pt (80% power, one-sided 0.10), i.e. $1.60. Halves: 0.93 / 1.29 pt. The lead claimed 14.7 pt, about 18 times the MDE.
- Cost is 1.0 pt a round trip, so test 2 needs about a point of gross move per trade before it can be positive.
- Context cells (CAUSAL down): stress 3,083 / 3,079; iv about 3,000 / 3,100; rel_volume about 2,200 / 3,900.

## Power and the odds of each outcome
If the lead is real at even a fifth of its size (about 3 pt), test 1 passes with near-certainty. If it was all lookahead, test 1 sits near 0 and test 2 near −$2 (the cost). A pass of test 1 with a fail of test 2 means the effect is real but smaller than the cost, as with the clock give-backs.

## What happens next
- PASS on both: forward paper log for the overnight slot the same session (no orders), Sim1 seat design only on the user's word.
- PASS on 1 only: a LEAN on the Leads card; no seat.
- NOT SHOWN: the overnight lull family is closed for the challenge, and row 441's lead is marked as lookahead.

## RESULT (2026-12-14 10:42 ET, look 1444, script sha 278b0f868f03658a, `scratch/tape_state/globex_lull_confirm/result.json`)
- **Test 1 (relative): PASS.** After a 1-hour down run, the 20 bars after a lull's 3rd bar rise 2.16 pt LESS than after the day's other down-run bars (1,846 days, CI 1.55 to 2.77, t 5.7; halves +1.72 / +2.58).
- **Test 2 (the short): NOT SHOWN.** −$4.57 a day net (CI −6.00 to −3.22). The short loses BEFORE cost: −1.29 pt a trade gross, hit 46%, random-direction placebo p 1.0.
- **What it means.** Price keeps RISING after a Globex down run, lull or not; the lull only slows the bounce. Row 441's "continues down" compared the lull with the other bars; it was never a short trade.
- **Lookahead share.** The lead as found gives +2.48 vs +2.16 causal, so the lookahead was a small part. Most of row 441's 14.7 pt was its 88-day replay sample (selection).
- **Up runs.** Nothing: +0.16 as found / +0.34 causal, not significant.
- **Context (described).** The short loses in every cell. Per trade: stress high −$4.18 / low −$2.79; VXN high −$2.83 / low −$4.12; relative volume high −$3.69 / low −$3.37.
- **Deviation from "What happens next".** The plan said "PASS on 1 only: a LEAN on the Leads card". That branch assumed the short is positive before cost and only too small. It is negative before cost, so there is no short trade to watch and nothing goes on the Leads card. The overnight lull family is closed for the challenge (null 1).
- **The bounce itself is not a new lead.** A long against an overnight run was already tested in rows 36 / 37 / 40 (Globex run reversal gross +0.8 to +1.6 pt vs a 2 pt cost at the time, NOT SHOWN at every run length 1..20). This result agrees with them: real, under the cost.
