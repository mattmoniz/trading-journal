# Five forced-trader ideas: plan and prereg (DRAFT until Hydrogen High review)

Written 2026-12-08 about 19:00 ET, before any outcome is read. The user (2026-12-08): "lets test the next 5 but once you have a plan have hydrogen review". Register row 404, family `forced_trader_five_20261208`. These count as the user's picks (no monthly cap).

## Common frame
- Market NQ (1 MNQ, 2 dollars a point, 3 dollars round-trip costs and slippage). Dollars quoted at NQ's ADR20 through 2026-12-07 (941.4 points), as row 400.
- Window: explore 2016-10-01..2025-05-16 only (stitched minutes `scratch/quant/roll`, nothing before 2016-10 since the vault rows live there, nothing after 2025-05-16). Outcomes are returns in ADR20 units (points / the prior-20-session mean RTH range, causal).
- Ideas 1-4 are one family: one-sided tests in the stated direction, day-blocked (episode-blocked where events cluster) bootstrap, Holm over 4 at 0.05. Idea 5 is separate (see its section).
- Stages per script: `count` (outcome-blind: events, episodes, by year, the minimum effect detectable at 80 percent power, written to the result file BEFORE any outcome) then `run` (look logged first via `log_look.mjs`, then outcomes).
- Verdicts: SHOWN (Holm p < 0.05 and both halves the stated sign), LEAD (raw p < 0.10 or mean the stated sign but not shown), NOT SHOWN. A SHOWN result is still only a lead until a fresh-window check (held-back on a new go, or a forward paper log). No variant after reading; anything else is a new registration.
- hr-002: ideas 1-3 are daily / calendar triggers and are scored on the RTH window named; Globex is recorded as not tested for each (they are about cash-close flows). Idea 4 is a 13:00 ET event, RTH by construction.
- hr-020: every trigger uses only information known before the entry minute (stated per idea).

## Idea 1: vol-control BUY-BACK about a month after a shock
- Mechanism: a fund targeting volatility cut on the shock day; when that day's return drops out of its 20-day window, measured volatility falls and it must buy back, on a date known 20 sessions ahead.
- Trigger: shock day s = ES session whose X (row 400's 1 - sd20 before / sd20 including the day) is above the prior 250 sessions' 95th percentile. Buy-back days = sessions s+20, s+21, s+22 (the drop-out day and two after). Overlapping buy-back days from shocks within 5 sessions are one episode.
- Trade: LONG NQ 15:00-15:59 (open of the 15:00 bar to close of the 15:59 bar) on buy-back days.
- Primary: mean hour return on buy-back days minus the mean on all other days, one-sided > 0.
- Secondary (reported, not tested): the same on days the live row-400 rule is FLAT (the part the live rule does not already hold), and last10 only.
- Honesty note: row 400's description (look 1085 output) printed this buy-back hour once (+0.016 vs -0.002 ADR). This primary is therefore semi-seen; a pass here needs a fresh-window check before any use.

## Idea 2: trend-fund (CTA) flips
- Mechanism: trend-following funds hold positions sized by a trend score; when the score changes sign they must reverse, and they trade over the following sessions near the close.
- Score at day t's 15:50 price (so it is known before entry): mean of sign(NQ return over 21, 63, 252 sessions), contract-change adjusted through the stitched closes. Flip day t = sign of the score differs from day t-1's.
- Trade: in the NEW direction, from the 15:59 close of day t to the 15:59 close of t+3 (three sessions).
- Primary: mean signed 3-session return on flip days minus the mean of the same score-signed 3-session return on non-flip days (strips plain trend drift), one-sided > 0.
- Expected power is low (a few dozen flips); the count stage states the detectable effect before reading.

## Idea 3: buyback blackout before mega-cap earnings
- Mechanism: companies stop buying their own stock from about two weeks before quarter end until just after they report; the steadiest buyer of NQ's biggest names steps away.
- Blackout calendar (proxy, known in advance): calendar days from 14 days before each quarter end (Mar / Jun / Sep / Dec) through 30 days after it. Every other day is open.
- Trade: NQ RTH 09:30-15:59 daily return, blackout vs open.
- Primary: mean daily RTH return in blackout minus open, one-sided < 0.
- Sensitivity (reported): excluding the last 2 and first 3 sessions of each month (month-turn flows, row 274), and the overnight return.
- A real earnings-date calendar (AAPL, MSFT, NVDA, AMZN, GOOGL, META) would be better than the proxy; if the reviewer insists, it is fetched from a public source before the run and the proxy becomes the sensitivity.

## Idea 4: Treasury auction days at 13:00 ET
- Mechanism: dealers must absorb new long-dated supply; yields tend to rise into the 13:00 ET result and ease after (the auction-cycle pattern). Equities, which price off yields, should be weaker into 13:00 and firmer after.
- Calendar: 10-year and 30-year auction dates 2016-10..2025-05 from the US Treasury's public auction data (fiscaldata.treasury.gov), fetched before the run (calendar only, no prices). Announced about a week ahead, so known before entry.
- Primary: on auction days, NQ return 13:00-13:59 minus NQ return 12:00-12:59, compared with the same difference on non-auction days, one-sided > 0. One test.
- Reported: each half hour separately; 2/5/7-year auction days as a separate description.

## Idea 5: opening bounce after a big down close
- Found while reading row 403 (look 1101): after a big down close near the low, NQ BOUNCED in the first half hour instead of falling further. Found in 2016-2025, so it cannot be tested there again.
- Fresh-data options: (a) the vault 2010-2016 (one look, needs the user's go), (b) a forward paper log from 2026-12-09 (no go needed, slow: a handful of triggers a year at row 403's rate).
- Rule frozen as found: trigger = row 403's trigger (RTH close z <= rolling 5th percentile and close location <= 0.2); trade LONG NQ 09:30-09:59 next session; one-sided > 0, day-blocked bootstrap.
- Default without a go: start (b) only.

## After the run
- Results go to register row 404 and one claim; Holm across ideas 1-4. Any SHOWN or LEAD idea gets a forward paper log (counts-only rules do not apply unless the user puts it on Sim1).

## Amendment 1 (after Hydrogen High review J266 = FIX; written before any count or outcome)
Claude checked the review: the TIPS point was verified (72 of 283 auction days were inflation-linked), the buy-back timing point verified (sd20 on day s+20 still drops s only at that close), the idea-3 proxy bias accepted, the power points accepted. Changes:
1. **Idea 1 leaves the test family.** It was half-seen (look 1085 printed the hour) and has little power. On 2016-2025 it is described only: shock days = row 400 design 1's ES trigger (`vol_control_selling.es_table`), buy-back days s+21..s+23, windows 15:00-15:49 and 15:50-15:59, all days and row-400-FLAT days. It is tested only on fresh data later.
2. **Idea 2 (trend-fund flips)** rebuilt: daily same-contract log returns (a contract change day counts as 0, no back adjustment); score at day t = mean sign of the 21 / 63 / 252-session returns ending at the OPEN of day t's 15:50 bar (the 15:50:00 price). Flip = score sign differs from day t-1's. A flip within 5 sessions of an earlier flip is dropped (whipsaw), and the count says how many. Outcome = mean NQ 15:00-15:59 return (ADR20) over t+1..t+3, signed by the new side, minus the explore-window mean of that outcome (removes plain drift); baseline = the same, signed by the score, on non-flip days. Flips are their own episodes; baseline block bootstrap of 10 days (`vol_control_selling.boot_diff`).
3. **Idea 3 uses REAL earnings dates**: SEC EDGAR filings for AAPL, MSFT, NVDA, AMZN, GOOGL, META (fiscal period ends from 10-Q / 10-K report dates; earnings = the first 8-K with item 2.02 after each period end), built outcome-blind to `scratch/edge_plan/forced_trader_five/earnings_calendar.json`. A company is in blackout from 14 calendar days before its period end through the session after its earnings date. Day groups: HIGH = 4+ of 6 in blackout, LOW = 0-1 of 6. Primary: NQ RTH 09:30-15:59 return (ADR20), HIGH minus LOW, paired within calendar quarter (quarters missing either group drop), bootstrap over quarters, one-sided < 0. Sensitivity: excluding the last 2 and first 3 sessions of each month and quarterly option-expiry days.
4. **Idea 4 nominal only**: 10-year and 30-year nominal auctions closing 13:00 ET (TIPS removed; 211 days; auction date, not issue date). Auction days within 5 sessions form one episode. Statistic unchanged (13:00-13:59 minus 12:00-12:59 on auction days vs other days). Sensitivity: excluding FOMC decision days (Fed calendar pages); 20-year auctions described separately.
5. **Power gate before reading, one-sided p coded explicitly.** The count stage reads only predictors plus the all-days standard deviation of each outcome window (not split by any trigger) and prints the effect detectable at 80 percent power (one-sided 0.05). An idea keeps its Holm slot only if that effect is at most: idea 2: 0.06 ADR20 a trade (about 110 dollars, already larger than any close-flow effect we have seen); idea 3: 0.03 ADR20 a day; idea 4: always kept (it is the best-powered). Ideas that fail the gate are described, not tested, and parked with the next step (longer history: the vault on a go). Holm runs over the surviving slots only. p one-sided = share of the zero-centred bootstrap at or beyond the observed value in the stated direction.
6. **Idea 5's statistic**: trigger-day 09:30-09:59 return minus non-trigger days (ADR20), as row 403, one-sided > 0. At row 403's rate (about 8 triggers, 5 episodes a year) a forward log alone needs 2.5-3 years to reach 20; the vault 2010-2016 (about 50 triggers) needs the user's go.

## Amendment 2: ONE vault look for ideas 1, 3, 5 (the user 2026-12-08 about 18:55 ET: "Do them"; written before any vault bar is loaded)
- Data: NQ and ES 1-minute bars 2010-03-11..2016-09-08 via `screen_lib.load(..., vault=True)` (thin-front days dropped as in every vault look). ONE look, three counted tests, Holm at 0.05. Look logged before any vault bar is read; a check stage first runs the same code path end to end on 2016-09-09..2025-05-16 (cv-111).
- Idea 1 (frozen as the ORIGINAL primary, with Amendment 1's timing; the row-400-FLAT slice that looked best on 2016-2025 is NOT chosen as primary because it was picked after seeing it): shocks = `vol_control_selling.es_table` trigger on vault ES closes (same code); buy-back days s+21..s+23; NQ 15:00-15:59 return (ADR20) on buy-back days minus other days; one-sided > 0; shock-episode bootstrap (`boot_diff`). Reported: row-400-FLAT slice and 15:00-15:49 / last10.
- Idea 3: real earnings dates for 2009-06..2016-12 from SEC filings (`earnings_calendar_vault.json`; Google Inc and Alphabet as one name; META only from its 2012 listing, so 5 names before that). HIGH = 4+ names in blackout, LOW = 0-1, as Amendment 1. NQ RTH 09:30-15:59 return, HIGH minus LOW paired within quarter, bootstrap over quarters, one-sided < 0. Reported: excluding month turns and quarterly expiry.
- Idea 5: `margin_call_morning.daily` trigger (same code) on vault NQ; next session 09:30-09:59 return, trigger minus non-trigger, one-sided > 0, trigger-episode bootstrap.
- Verdict per idea: HELD ON 2010-2016 = Holm p < 0.05 and both halves the stated sign; RIGHT WAY, NOT CLEAR = mean the stated sign otherwise; NOT SHOWN = wrong sign. The vault is then spent for all three (no variant, no second look). HELD still means paper first, not Sim1.
