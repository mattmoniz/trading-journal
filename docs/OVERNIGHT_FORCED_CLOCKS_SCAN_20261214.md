# Overnight forced-trader clocks (18:00-09:30 New York), NQ / ES / GC / CL
Read-only desk research 2026-12-14. Ranked by mechanism clarity x frequency x data in hand.
Register check (docs/IMPROVEMENT_REGISTER_20261104.md, OPEN_THREADS.md): none of the 8 below has a row.
Only prior trace: OPEN_THREADS.md line ~645 names the Tokyo fix on gotobi days as "best untested", blocked on missing 6J files.
Each "direction" below is unknown unless stated: pick the side on early years (2016-20), confirm on later ones, raw move vs baseline first.
Verification level is stated per item; items marked UNVERIFIED need the primary doc read before a prereg.

## 1. Tokyo 09:55 fix on gotobi days (Japanese importers buy dollars)
- Who: Japanese importers/banks settle dollar needs at the bank-set 09:55 Tokyo reference rate (TTM). Ito & Yamada: order flow before the fix is biased to the dollar and the fixing is biased to dollar strength.
- Clock: 09:55 JST = 19:55 ET in winter, 20:55 ET in US summer (Japan has no DST). Flow builds roughly 09:00-09:55 JST = 19:00-19:55 ET (winter) / 20:00-20:55 (summer).
- Dates: gotobi = 5th, 10th, 15th, 20th, 25th, 30th (month-end in short months). Weekend/holiday handling is a detail to settle from the source: use the Japanese business-day calendar.
- Frequency: ~6 per month, ~70 a year, ~650-700 events 2016-2025.
- Market: USDJPY up into the fix. We have no 6J files, but NQ/ES can be tested directly in the same window (yen-weak / risk-on co-move is plausible, sign unknown, take it from 2016-20). Likely tiny (a point or two on NQ), so cost matters: test as raw move vs non-gotobi same-clock days.
- Data in hand: NQ, ES 1-min 2010+. No 6J, no USDJPY (ask the user to load 6J for a clean read). Calendar is computable, no event_calendar needed.
- Sources: https://www.nber.org/papers/w21518.pdf (Ito & Yamada, "Puzzles in the Tokyo Fixing"); https://www.lseg.com/content/dam/ftse-russell/en_us/documents/policy-documents/0955-tokyo-fix-configuration.pdf (the fix definition, LSEG/FTSE Russell). Gotobi list: https://research.titanfx.com/glossary/gotobi-japan-forex-flow (trading site, weaker; weight the papers).

## 2. Nikkei 225 futures/options SQ (special quotation from the OPENING auction)
- Who: holders of expiring Nikkei 225 futures/options and index arbitrageurs: positions settle at the SQ, built from the opening prices of the 225 constituents on the day after the last trading day. Arbitrage unwinds and market-on-open orders hit the 09:00 Tokyo opening auction.
- Clock: SQ day is the second Friday of the month; opening auction 09:00 JST Friday = 19:00 ET Thursday (winter) / 20:00 ET Thursday (US summer). Window of interest ~19:00-19:30 ET (winter).
- Frequency: monthly, 12 a year (March/June/Sept/Dec are the big quarterly ones, 4 a year), ~120 events 2016-2025 (40 quarterly).
- Market: Tokyo equity open pressure; NQ/ES overnight reaction direction unknown. Test also the shape of NQ 19:00-19:30 vs ordinary Thursday nights.
- Data: NQ/ES 1-min in hand. Dates: JPX SQ calendar (verify "second Friday" on the JPX page; the search summary did not state it, it said the SQ is the business day after the last trading day).
- Sources: https://www.jpx.co.jp/english/derivatives/products/domestic/225futures/01.html ; contingency plan https://www.jpx.co.jp/jscc/en/company/rkra7f00000001kl-att/ContingencyPlanforSpecialQuotationsandFinalSettlementPricesforFuturesandOptionsContracts_20260413.pdf
- Status: SQ mechanics confirmed by JPX; "second Friday" and exact time not read from the page.

## 3. Eurex EURO STOXX 50 (and DAX / STOXX) final settlement window, third Friday
- Who: holders of expiring index futures and options at Eurex: final settlement is the AVERAGE of index values calculated 11:50-12:00 CET on the third Friday (trading in the expiring futures closes 12:00 CET). Arbitrage/hedge unwinds concentrate in that window.
- Clock: 11:50-12:00 CET = 05:50-06:00 ET normally; in the 1-3 weeks when the US is on DST and Europe is not (March, late Oct/early Nov) it is 06:50-07:00 ET. Use the Eurex calendar for each date, not a fixed ET clock.
- Frequency: quarterly futures 4 a year (40 events), monthly options expiry the same Friday every month (120 events). Quarterly dates coincide with the US triple-witching Friday, so the US-expiry-Friday work (rows 484-487) is a confound: control with ordinary-month expiries.
- Market: ES (and NQ) in the 10-minute window; direction unknown. Likely a volatility/volume effect first (raw move 05:50->06:00 vs same clock other days).
- Data: ES/NQ 1-min in hand. Dates: third Fridays, adjusted for exchange holidays.
- Source: https://www.eurex.com/ex-en/markets/idx/stx/euro-stoxx-50-derivatives/products/EURO-STOXX-50-Index-Futures-34652 (read via search summary: final settlement day, 12:00 CET close, 11:50-12:00 average).
- Status: mechanism confirmed from Eurex contract text; DAX settlement differs (Xetra auction), check before including.

## 4. Platts Dubai / Oman crude Market-on-Close, 16:30 Singapore
- Who: traders and refiners with partials and Dubai swap / Oman-linked exposure, plus price-reporting-agency participants: Platts assesses Dubai and Oman on a MOC basis at 16:30:00 Singapore, extension rule triggered by price moves or rebids in the last 10 seconds. Mirror image of the London Brent window already tested (row 540, 16:25-16:30 London).
- Clock: 16:30 Singapore = 03:30 ET (winter) / 04:30 ET (US summer), Singapore has no DST. Window start (16:00 vs later) NOT confirmed: Platts cut-off notices changed over time (2018 notice); read the current Dubai methodology.
- Frequency: every Singapore business day, ~250 a year, ~2,500 events.
- Market: CL (and RB/HO via complex); NYMEX CL is thin and quiet at this hour; direction unknown. The edge, if any, is a reversion after the window or a pre-window push. Test raw move 03:00-03:30 and 03:30-04:00 vs baseline.
- Data: CL 1-min 2010+ in hand. Singapore holidays are a public calendar.
- Sources: https://www.spglobal.com/platts/en/our-methodology/price-assessments/oil/dubai-crude-oil-price-assessments ; https://www.spglobal.com/energy/en/pricing-benchmarks/our-methodology/subscriber-notes/101812-platts-removes-final-freeze-in-mid-east-crude-partials ; https://www.spglobal.com/platts/plattscontent/_assets/_files/en/our-methodology/methodology-specifications/benchmark-statements/dubai-mo01.pdf

## 5. KOSPI 200 options / futures expiry close (Korea)
- Who: holders of expiring KOSPI 200 options (second Thursday) and arbitrageurs: final settlement against the KOSPI 200 close; on expiry day the options session ends 15:20 KST instead of 15:45, with a closing call auction. Samsung / SK Hynix weight links it, loosely, to NQ semis.
- Clock: 15:20 KST = 01:20 ET (winter) / 02:20 ET (US summer). The auction start time was not found: read KRX trading hours.
- Frequency: monthly options 12 a year, ~120 events; futures quarterly 40.
- Market: NQ at 01:00-02:30 ET, thin; direction unknown, expect noise. Weak transmission, low prior.
- Data: NQ 1-min in hand. Dates: KRX calendar.
- Sources: https://global.krx.co.kr/contents/GLB/02/0201/0201040202/GLB0201040202.jsp ; https://global.krx.co.kr/contents/GLB/02/0201/0201040201/GLB0201040201.jsp
- Status: partly verified (15:20 expiry-day close); closing-auction times UNVERIFIED.

## 6. TAIEX futures / options final settlement (Taiwan, third Wednesday)
- Who: expiring TAIFEX contract holders: final settlement = simple arithmetic mean of the TAIEX index over the last 30 minutes before the TWSE close on the third Wednesday. TSMC is a large index weight and a NQ semiconductor peer.
- Clock: window ~13:00-13:30 Taipei = 00:00-00:30 ET (winter) / 01:00-01:30 ET (US summer). Taiwan has no DST.
- Frequency: monthly, 12 a year, ~120 events.
- Market: NQ (semis) at 00:00-01:30 ET; direction unknown; weak link. Low prior but cheap to run alongside item 5 as the same family of Asian expiry windows.
- Data: NQ in hand. Dates: TAIFEX calendar.
- Source: https://www.taifex.com.tw/enl/eng5/formulaIndex (confirmed via search summary).

## 7. CME gold (GC) delivery notice cycle, evening of intent day
- Who: shorts issuing notices of intent to deliver and longs who must take or roll before the first intent day: CME's precious-metals delivery guide has the clearing member issuing the notice of intent at 18:00 CT (19:00 ET) with assignments at 20:15-20:30 CT (21:15-21:30 ET). First intent day = 2 business days before the first business day of the delivery month.
- Frequency: roughly 6 gold delivery months a year active (Feb, Apr, Jun, Aug, Oct, Dec) plus first-notice days: ~10-12 relevant evenings a year, ~100-120 events.
- Market: GC outright is dominated by the roll, which longs do days earlier; the evening clock probably moves spreads, not outright. Low prior.
- Data: GC 1-min in hand (single front month, mind the roll stitching); CME notice dates are public.
- Sources: https://www.cmegroup.com/trading/metals/files/precious-metals-physical-delivery-process-2025.pdf ; rulebook https://www.cmegroup.com/notices/ser/2024/02/SER-9330.pdf (older rule text mentions a 1:00 p.m. intent deadline: CONFLICT, UNVERIFIED which is current).

## 8. ECB rate decisions: 14:15 CET release, 08:15 ET (and the 14:45 press conference at 08:45 ET)
- Who: not a forced trader, a scheduled-information clock inside the 18:00-09:30 window, with euro-hedgers and rates desks repositioning around it. Included because clock and dates are certain.
- Clock: 14:15 CET = 08:15 ET normally; 09:15 ET in the 1-3 weeks when the US is on DST and Europe is not. Press-conference time (14:45) NOT confirmed by the search; read the ECB calendar.
- Frequency: 8 a year, ~80 events 2016-2025 (event_calendar starts 2023, so dates must come from the ECB archive).
- Market: ES/NQ and 6E; direction by surprise only; mostly a volatility/size read. CPI/NFP first minutes already tested, pre-open 08:30 clock in row 307. Lowest rank.
- Data: ES/NQ/6E in hand. Source: https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html (2026 meeting dates confirmed: 9-10 Sep, 28-29 Oct, 16-17 Dec).

## Ranking logic and notes
1. Gotobi: clearest documented forced flow (academic papers), ~650 events, calendar computable.
2. Nikkei SQ: written settlement rule, 120 events, clean opening-auction clock; nights are thin so cost bites.
3. Eurex settlement window: written average-window rule, but only 40 quarterly events and the US triple-witching confound.
4. Platts Dubai/Oman MOC: most events (2,500) but weakest link to the instrument and window start unconfirmed.
5-6. KOSPI / TAIEX: Asian expiry windows, weak transmission to NQ, run as one family (Holm over the two).
7-8. GC delivery, ECB: low prior.
- Common caveats: Asian clocks drift 1 hour against ET with US DST (Asia has none); Globex 19:00-04:00 ET is thin so test net of the $2 round trip and slippage; bars are stamped at START (use ts <= floor(t)-1min); Holm across the family; seal early years for side picking.
- Not proposed (already done or no data): Shanghai gold, London auctions, Platts London, API/EIA, euro hours, Tokyo open recipe, FX 4pm fix. Also considered and skipped: PBoC LPR/USDCNY fix (no instrument link, no data), ASX SPI expiry (not read), Cboe extended-hours SPX options (no history before 2022).
