# Gold's last five minutes before the London morning auction: forward paper log (register row 514)

FROZEN 2026-12-14 04:06 ET, before the first forward session's 10:25 London (05:25 New York on 12-14). Family / claim `gold_auction_last5_forward_20261214`. Script `scripts/gold_crude/gold_auction_forward.py`. **Paper only: no order, no setup row, nothing live reads it. Never the prop account.**

## 1. Where it comes from, said plainly
- Row 497 (look 1380, 2011-03..2018-12, 2,020 days): the 5-minute step ending at the 10:30 London gold auction was down 0.00458 of ADR20 (t -6.34).
- Row 513 (look 1414, the reserved years 2019-01..2025-05-16, 1,645 days): the same step was down 0.00443 of ADR20 (t -5.42). The pre-listed described item "the last 10 minutes" was down 0.0042 (t 3.36, both halves: 0.0053 / 0.0031).
- Row 513's COUNTED test was the 30-minute slip, and it failed (+0.0003, t 0.12): in 2019-25 the 25 minutes before the last step drifted up, where in 2011-18 they drifted down. So this is NOT a confirmed rule. It is one step of a profile, picked after both looks, that had nearly the same size in two periods that share no day. That is a watch-bar lean (the user 2026-12-09: a fair bar, never a lie; 2026-12-13: "If you find positive setups, save them regardless").
- Who trades then: the London morning auction (the benchmark price, 10:30 London) is where producers, refiners, funds and banks with benchmark orders transact, and dealers hedge the expected imbalance in futures just before it. The direction (down) is an observation, not something the auction's rules require; the 15:00 auction shows nothing steady (30-minute slip +0.0032, t 0.69, halves of opposite sign), which weakens a pure "auction" story.
- Not tested overnight versus day (hr-002): the event is one clock (05:25 New York); there is no day-session version.

## 2. The trade (fixed now; no change after today)
- Every gold session from **2026-12-14** on: SHORT one micro gold (MGC) at 10:25 London, buy it back at 10:30 London. Five minutes, flat after.
- Prices as in row 497, function `gold_clock_times.table()` unchanged: last trade before the instant, at most 5 minutes old, on 1-minute bars (a bar's close is known one minute after its start); a day is kept only if every 5-minute offset from -60 to +60 has a price. ADR20 = `gold_clock_times.adr20()` (mean range of the 20 prior sessions).
- Counted value: x = (price at 10:25 - price at 10:30) / ADR20; positive = gold slipped.
- Logged beside it, never counted: the 10-minute version (10:20 -> 10:30).
- Dollars on one MGC: points x 10, minus (a) the house cost 3.60 (`stage_ab.spec('GC')`), and (b) the day's own cost = the median bid-ask spread (in ticks of 0.10, from the trade records of the front gold contract's tick file, 10:25-10:30 London) x 1 dollar + 1 dollar slippage + 1.60 fees. If the tick file has no usable prints for the day, (b) is empty for that day.

## 3. Size today (described; ranges and quotes only, no outcome read)
- Gold's ADR20 for the next session: 108.8 points (rule function on the study's gold bar store, which ends 2026-12-08; the forward bar store, read by the logger's no-outcome wiring check after freezing, gives 112.4 entering 12-11: same picture); the confirm years' median was 25.7.
- Spread in the live gold tick file (GCG27), 10:25-10:30 London, 17 recent sessions: median 3 ticks, mean 2.6; about 150 trades in the five minutes. The micro's own quotes are not on disk and are usually wider.
- If the share of the range held: 0.0044 x 108.8 = 0.48 points = 4.8 dollars a trade on one MGC, against a cost of 3 + 1 + 1.60 = 5.60 at the measured spread: **about minus 0.8 dollars**. On the full-size contract: 48 dollars against 44.60.
- The 10-minute version by the share of row 513's high-range third (0.0089): 9.7 dollars against 5.60 = about plus 4 dollars a trade. The all-years share (0.0042) gives minus 1.
- **So: real in two periods, and at today's range about the size of a market order's cost.** It pays only if the share grew with the range, or with a resting entry. Its spread per trade is about 0.033 of ADR20 (3.6 points, 36 dollars on one MGC).

## 4. The one read (fixed now)
- **At 250 counted trades or on 2027-12-17, whichever comes first.** A FORWARD look is logged first; a second read is refused. Until then the log shows counts only (blind).
- Bar: mean of x above zero with a one-sided stationary-bootstrap p <= 0.10 (house kit `validate.py`). Reported beside it: dollars after cost (a) and (b), the 10-minute version, halves.
- Power said now: at 250 trades the standard error is 0.0021 of ADR20; if the share is still 0.0044 the read passes about 79 times in 100; at half that, about 41.
- Under the bar = NEGATIVE, with an autopsy in the register row.

## 5. The quick check is not this log
The held-back months (2025-05-17..2026-12-11, about 400 sessions, the big-range regime) would answer in one look what the log needs a year for: standard error 0.0017, power about 0.85 at one-sided 0.05 if the share held. That look is the user's to call (decision `gold_auction_last5_held_back_go_20261214`). If given: ONE counted test (x mean above zero, one-sided, bootstrap p <= 0.05), dollars after the measured cost described, its own plan frozen first.

## 6. What happens next (fixed now)
- Held-back look passes AND dollars after the measured cost are positive there: design note for a Sim1 gold seat (one MGC, time exit at 10:30 London, hard stop), critique, review, the user's word before any order.
- Held-back look passes but under the cost: parked as "real, still under the cost"; the paper log runs to its read.
- Held-back look fails: parked; the paper log runs to its read; two pre-registered nulls would retire it (co-025).
- No held-back look: the paper log runs to its read.
- Limits said now: 1-minute bars cannot say what a market order at 10:25:00 would have got; the cost (b) is from the full-size contract's quotes; 05:25 New York is a thin hour; five minutes around an auction can gap on news.

## 7. Build record (2026-12-14 04:13 ET; no outcome read)
Logger built by a Sonnet worker (it ran only the synthetic self-test and the no-outcome wiring check), audited line by line by Claude. Four fixes from the audit: the first nights with no complete session crashed the store step; a missing 10:24 bar lost the contract and stopped the log (now the newest earlier bar of the day; no contract = empty spread, the log goes on); the bar store is read while the build lock is held; a late read uses the first 250 sessions only. Self-test 15 of 15. First `log` run 04:12 ET: 0 sessions (Monday's is not complete yet), bars through 12-14. Wired into the nightly job and the leads card the same session.
