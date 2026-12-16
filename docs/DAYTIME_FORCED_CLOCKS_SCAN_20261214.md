# Daytime forced-trader clocks (09:30-14:30 New York), ES / NQ / gold / crude
Desk research 2026-12-14, read-only. Ranked by mechanism clarity x frequency x data in hand.
Register check: grepped docs/IMPROVEMENT_REGISTER_20261104.md for SOQ, VIX settle/expir, AM-settle, NY cut, BXM, USO, GSCI, buyback, RRP, ETF creation. No row for items 1-3 as a WINDOW test. Row 164 (VIX-expiry null) is day-level only; rows 484-487 (expiry-Friday) are whole-day 09:30-16:00 shorts and Monday-Thursday morning longs, not the settlement window itself.
Honest finding: the 09:30-14:30 span is already thin on S&P-specific forced flows; most big ones (closing auction, 0DTE, MOC, ETF rebalances, index changes) sit at 16:00 or after. Only 1-3 are real S&P-specific clocks. 4-6 are weak or unverified.
Direction is unknown for all: pick the side on early years (2016-20), confirm later; raw move vs same-clock non-event days first; repo dead zone 09:30-09:34:59 means the opening minutes are measurable but not enterable.

## 1. VIX derivatives final settlement (SOQ from SPX option OPENING prices), Wednesday morning
- Who: holders of expiring VIX futures/options are cash-settled at the SOQ; VIX arbitrageurs and option market makers trade the SPX/SPXW strip at the open to lock the settlement value (Griffin & Shams, "Manipulation in the VIX?", RFS 2018, is the published test; not fetched).
- Primary: Cboe VIX FAQ https://markets.cboe.com/tradable_products/vix/faqs ; Cboe SOQ methodology https://cdn.cboe.com/api/global/us_indices/governance/SOQ-Settlement-of-Standard-AM-Settled-Index-Futures-and-Options.pdf ; circular https://cdn.cboe.com/resources/regulation/circulars/regulatory/RG18-015.pdf
- Verified from search text: expiry usually Wednesday, 30 days before the next-month SPX expiry; final value = SOQ of the VIX using opening trade prices of the SPX options (bid/ask midpoint if no opening trade); expiring futures stop trading 08:00 Chicago = 09:00 New York (the 9:00 figure came from the search summary; confirm on the fact sheet https://cdn.cboe.com/resources/vix_options/VIX_fact_sheet.pdf).
- Clock: SOQ built from the 09:30 opening rotation, finished when all constituents open; usually by ~09:45. US DST: both sides are US, so no shift. Holiday Wednesday moves to Tuesday.
- Frequency: monthly standard series 12 a year (~118 events 2016-2025). Weekly VIX options (Wednesday) since 2015 would add ~450 but their SOQ inputs (SPX vs SPXW strip) were NOT verified.
- Market: ES/NQ range and drift 09:35-10:30 on settlement Wednesdays vs other Wednesdays; likely a size effect first, sign unknown.
- Data: NQ/ES 1-min in hand; dates computable (Wednesday 30 days before the third Friday) or from Cboe expiration calendar https://cdn.cboe.com/resources/aboutcboe/Cboe2021FUTURESCalendar.pdf (one year; later years on the same site).
- Overlap warning: row 164 read VIX-expiry at the daily level only. Window test is new.

## 2. Third-Friday SPX / NDX / RUT AM settlement + quarterly ES / NQ / RTY futures final settlement (SOQ)
- Who: holders of monthly AM-settled SPX/NDX/RUT options and (quarterly Mar/Jun/Sep/Dec) E-mini futures: final settlement = special quotation from the OPENING prices of the index stocks on the third Friday; arbitrageurs and market-on-open participants trade the NYSE/Nasdaq opening auctions against it.
- Primary: CME final settlement procedures https://www.cmegroup.com/trading/equity-index/settlement.html (fetch timed out; content seen via search), CME rulebook ch. 358 https://www.cmegroup.com/rulebook/CME/IV/350/358.pdf, CME SOQ explainer https://www.cmegroup.com/education/articles-and-reports/understanding-the-special-opening-quotation-soq , Cboe SOQ methodology (above), Cboe AM-settled notice https://www.cboe.com/notices/content/?id=61537
- Verified from search text: settlement is a special quotation built from component opening prices; finalized when all stocks have opened or at close. UNVERIFIED: ES last trade 08:30 Chicago (09:30 New York); read ch. 358.
- Clock: 09:30 New York open; SOQ resolves roughly 09:30-09:45. No DST shift.
- Frequency: 12 a year options, 4 a year futures (~120 / ~40 events 2016-2025). Compare quarterly (futures also expire, stronger) vs the 8 option-only months as the built-in control.
- Market: next-contract ES/NQ/RTY 09:35-10:30. Direction unknown.
- Data: in hand; expiry dates already used by rows 484-487 (reuse their list). Beware stitched-contract roll at this exact date: use the new front contract bars.
- Overlap warning: expiry-Friday whole-day short (rows 484-486) and 09:30 Monday-Thursday morning long exist. This isolates the first hour and the settlement mechanism, and asks only "is the settlement hour different", so it is a new window but partly inside an existing trade. Rank accordingly.

## 3. Option-writing benchmark indexes (BXM, PUT, WPUT, BXN, PPUT): the sale price is a VWAP/TWAP over a fixed midday window
- Who: nobody must trade (these are benchmarks), but funds tracking them and dealers who quote them transact around the window. Weakest "forced" claim of the three; included because the clock is written down.
- Primary: Cboe BXM methodology https://cdn.cboe.com/api/global/us_indices/governance/BXM_Methodology.pdf (PDF text could not be read here); PPUT https://cdn.cboe.com/api/global/us_indices/governance/PPUT_Methodology.pdf ; PutWrite https://cdn.cboe.com/resources/indices/governance/Cboe_SP_500_PutWrite_Indices_Methodology.pdf ; BXN https://indexes.NASDAQomx.com/docs/BXN_Methodology.pdf
- From search summaries only (UNVERIFIED, re-read before any prereg): old BXM sold the new call at a VWAP excluding trades 10:30-11:00 Chicago (= 11:30-12:00 New York); PPUT uses a VWAP 11:30-12:00 New York; BXN uses a two-hour period starting 11:30 New York; PUT index uses a time-weighted average price.
- Clock: 11:30-12:00 New York (no DST shift, all US). Roll day = third Friday monthly (WPUT weekly, Friday per search).
- Frequency: monthly 12 a year (~120 events); weekly ~520.
- Market: ES 11:30-12:00 raw move on roll Fridays vs other Fridays; expected near zero; the interest is that Friday also overlaps item 2 (control by quarter-vs-non-quarter and by non-expiry Fridays).
- Data: in hand. Dates: third Fridays.
- Rank low: no identified party must trade.

## 4. FX 10:00 New York option cut (6E)
- Who: holders of large EUR/USD vanilla options expiring at the New York 10:00 cut (hedgers delta-hedge and defend strikes); daily, large expiries known only from DTCC / dealer notes.
- Primary: NOT FOUND this pass. Convention is described in broker research, not a rulebook; CME EUR futures do not settle on it. Treat as UNVERIFIED mechanism.
- Clock: 10:00 New York year-round (US DST only matters for the London 4pm fix, row 530, not this).
- Frequency: daily ~2,500 events; the "large expiry" subset needs paid data, so only an all-days test is possible.
- Market: 6E 09:45-10:15, direction unknown; note 10:00 US macro releases overlap (row 112 footprint), so remove release days.
- Data: 6E 1-min in hand. Low rank: weak documentation, confounded by data releases.

## 5. Gold on GSCI / Bloomberg Commodity roll days (gold leg)
- Who: index funds and swaps rolling GC from expiring to next contract over the index's roll window (GSCI business days 5-9 per row 515's cited method; BCOM 6-10 is UNVERIFIED).
- Primary: S&P GSCI methodology (S&P DJI, already cited by row 515's prereg docs/CRUDE_INDEX_ROLL_PREREG_20261214.md). Gold's roll months differ from crude's.
- Clock: valued at settlement (13:30 gold), so the window 10:00-13:30 sits just outside the excluded 13:30 settlement clock but is the same mechanism.
- Frequency: roll in gold's index months, ~6 a year x 5 days = ~300 days 2016-2025.
- Market: GC front vs second spread; outright effect unlikely. Spread must be built from two contracts (check the repo has non-front GC bars; likely not).
- Rank low: row 515 (crude) already came before; verify its verdict first (read the claim result before building).

## 6. USO / other crude ETF roll window
- Who: USO and similar funds roll front to next month.
- Verified from search text only: roll length has changed (4 days in 2009, 10 days from May 2020, later an active blend). A time of day was NOT found. Do not build; the clock is not written down and the schedule changed during the sample.
- Source: https://www.sec.gov/Archives/edgar/data/1327068/000110465921134823/uso-20210930x10q.htm (10-Q mentions the changes).
- Rank last: no clock.

## Considered and dropped
- Treasury bill auctions at 10:30 / 11:30 (not S&P-linked; 13:00 coupons already excluded).
- Fed standing repo / ON RRP windows (about 12:45-13:15 and morning/afternoon SRF slots): not tied to S&P flow.
- Cboe weekly AM-settled SPX (SPXO, launched 2026-11-09): no history before Nov 2026.
- Roundhill-style daily 0DTE option-income ETFs: no history before 2024.
- London PM gold auction 15:00 London = 10:00 New York: already pending, excluded.
- ES quarterly roll week (spread trade, no outright direction).

## Suggested order if the user picks one
1. Item 1 (VIX SOQ Wednesday, 09:35-10:30): clearest written mechanism, ~118 events, never tested at window level. Include weekly Wednesdays only after the SOQ input is verified.
2. Item 2, quarterly vs option-only-month design, to isolate the settlement hour from rows 484-487.
3. Fold item 3 in as a control Friday set, not as its own test.
Caveats: Holm across the family; minute bars stamped at START (use ts <= floor(t)-1min); the first minutes are inside the repo dead zone, so judge from 09:35.
