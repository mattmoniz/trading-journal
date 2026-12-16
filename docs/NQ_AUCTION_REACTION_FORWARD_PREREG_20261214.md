# Forward paper log: NQ with its first 15-minute reaction to the 13:00 Treasury auction result (register row 544)

FROZEN 2026-12-14, before any forward bar was read. Family / claim `nq_auction_reaction_forward_20261214`. Script `scripts/edge_plan/nq_auction_forward.py`. The rule is the one found in `docs/NQ_AUCTION_REACTION_PREREG_20261214.md` (look 1465). No orders, no setup row, nothing live reads this log.

## 0. Status of the lead, said plainly
- A POST-HOC lead, not a pass. The study's counted test (2020-01-01..2025-05-16) went the other way from its 2016-19 pick: the pick chose AGAINST the reaction, and the counted test then found WITH the reaction positive (about +0.056 ADR20 a trade, t 2.37, 191 auction days, positive in every year 2020-25).
- Going WITH the reaction in 2016-19 was negative (about -0.047, 78 trades). So the sign is not stable across the whole history.
- The reason offered (stocks have traded with rates since 2020-22) came after the numbers. This log is the first test on data nobody has looked at.

## 1. What is logged
- Forward from 2026-12-15. An auction day = a day a 10-, 20- or 30-year nominal Treasury Note / Bond auction closes at 13:00 New York (not inflation-indexed, not floating).
- Reaction r = P[13:15] - P[13:00] on NQ. Side = sign(r), WITH the reaction. One micro (MNQ), entry P[13:16], exit P[15:49]. r = 0 is stored, not counted.
- Counted value x = sign(r) x (P[15:49] - P[13:16]) / ADR20. Positive = the trade made money before cost.
- Prices, ADR20, the price table and the outcome are the study's own functions (`nq_auction_reaction.table`, `outcome`; `gold_clock_times.price_at`, `adr20` through `clock_step`; hr-022), on the nightly stitched bars (`scratch/quant/roll`, rebuilt by `scripts/lab/refresh_prices.sh`). The same bars as the study store through 2026-12-11 (adr20 identical on the last five auction days).

## 2. The auction dates (outcome-blind)
- The study's calendar came from fiscaldata.treasury.gov `auctions_query`. That feed currently ends 2026-10-29 (checked 2026-12-14: no row after it), so it cannot list any forward auction. The forward calendar reads it AND TreasuryDirect's own lists (`/TA_WS/securities/upcoming`, `announced?type=Note`, `announced?type=Bond`): same issuer, same fields, current to this week. Plain HTTPS GET, a generic client name, nothing sent.
- Filter: Note / Bond, not inflation-indexed, not floating, original term 10 / 20 / 30-year (a reopening such as '19-Year 11-Month' is the 20-year), close time 01:00 PM (a row whose close time is not published yet is taken as 01:00 PM: these three always close then).
- Parity (dates only): on 2016-09-12..2025-05-16 TreasuryDirect lists no date the study's calendar lacks; the study has 75 dates TreasuryDirect lacks, all on or before 2022-10-12, because the Note list is capped at the latest 250 rows (it starts 2022-10-25). No effect on the forward window.
- Every date ever seen is kept in `scratch/edge_plan/nq_auction_forward/dates.json` (never shrinks). A date is public before its auction and does not depend on any return.
- Auctions are announced about a week ahead, so the log learns each date only a few days early. A date missed by the nightly job is still picked up later and logged once the bars exist (the date set does not depend on the outcome).

## 3. Beside each trade, never counted
- ES the same way (its own reaction, its own x).
- The 14:00 and 15:00 exits.
- Dollars per MNQ after the cost from `stage_ab.spec('NQ')`.
- The placebo: non-auction weekdays at the same clocks, WITH the reaction, over the same date span (computed at the read only).
- Whether the held position crosses a contract change.

## 4. Freezing and counts
- An auction day is complete once the bars reach the 15:48 bar. It is frozen at its first insert and never rewritten. A frozen row is never rewritten.
- Blind counts under key `nqAuctionPaper` in `public/forward_shadow_counts.json`: n, n_zero_reaction, dates_known, next_date, target, read_by, bars_through, first, read_done, updated. No mean, no dollars, no side. The merge keeps every other key (cv-130).

## 5. The ONE read
- At 60 counted trades or on 2028-12-31, whichever comes first. A second read is refused. A FORWARD look is logged to the ledger first (`scripts/msm/log_look.mjs`, family above, 1 counted test). The read uses the first 60 counted trades only.
- WATCH bar: mean x > 0.
- MONEY bar: one-sided stationary-bootstrap p <= 0.05 (the study's own `clock_step.stat`), with the mean above zero.
- Below the WATCH bar = NEGATIVE, with an autopsy in the register. Between the bars = a LEAN that stays on paper.
- Printed beside, no verdict: ES, the 14:00 / 15:00 exits, dollars per MNQ after cost, the non-auction-day placebo.

## 6. Power, stated before the read
- Study WITH mean +0.056, sd about 0.34. At n = 60 the expected t is 0.056 / 0.34 x sqrt(60) = 1.3, so the one-sided 0.05 MONEY bar has about 36% power if the study mean is the truth. The read is mostly a check that the sign did not reverse again.
- 2016-19 pointed the other way and the 2020-25 mean is the favourable end of a pick-then-check study, so the forward mean is expected to be smaller than +0.056.
- About 36 auction days a year (3 a month): 60 trades take about 20 months, so the read lands around late 2028 and the 2028-12-31 date is a real limit.

## 7. Next steps
- MONEY bar passed: the held-back months (2025-05-17 on) and a Sim1 seat design are the user's call; no order before the user's word.
- LEAN: keep logging on paper only if the user wants; otherwise park.
- NEGATIVE: autopsy in the register, retire per the house rule (co-025).
- The held-back look (decision `nq_auction_reaction_with_held_back_go_20261214`) belongs to the user.
