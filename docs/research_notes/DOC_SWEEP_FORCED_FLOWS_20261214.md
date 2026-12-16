# Document sweep: forced, timed, signed flows (2026-12-14)
Scope note: thin sweep (9 searches, 3 successful page reads). S&P DJI pages returned 403 and the CME article timed out; I did not work around either. Nothing here is a finding, only candidates. The honest result: almost every dull document describes flows that are timed and large but NOT signed at the index level (index funds buy and sell the same dollars within the index). Only two candidates have a sign derivable in advance, and both have catches.

## Ranked candidates

### 1. NYSE / Nasdaq closing-auction imbalance (15:50 and 15:55 ET)  [NOT fetched; unverified here]
- Who: anyone with a market-on-close order must trade at the close; the exchanges publish the buy-minus-sell imbalance from 15:50 ET. I did not retrieve the exchange rulebook, so the URL and quote are missing. Next step: Nasdaq "Net Order Imbalance Indicator" and NYSE Closing Auction rules pages.
- Clock: every day, 15:50 to 16:00 ET.
- Direction: the sign of the published imbalance at 15:50 or 15:55 (buy imbalance = price pushed up into the close). Derivable from public information at that minute.
- Size: the Russell page below gives $102.5bn (Nasdaq) + $114.7bn (NYSE) at the close on one extreme day; ordinary days are far smaller. No figure for an ordinary day seen.
- Moves: MES / MNQ (M2K via the Russell 3000 constituents' imbalance).
- Test: 1-min NQ/ES/RTY, 15:50-16:00 return signed by imbalance. Needs the historical imbalance feed (paid / vendor data, not in the repo). Dates: every day, but the data list must be obtained.
- Register grep: "imbalance" gives only footprint / order-book rows (15, 92, 130, 255) and rows 409/410/411 (a stock-market jolt statistic at 15:50, not the exchanges' imbalance). The exchange imbalance itself looks untested. Close-minute rows 361, 409 are NOT SHOWN, so expect a modest prior.

### 2. S&P 500 Equal Weight index quarterly rebalance (RSP and followers): relative trade MNQ vs MES
- Who: Invesco S&P 500 Equal Weight ETF (RSP), "rebalanced quarterly" (Invesco product page, https://www.invesco.com/us/financial-products/etfs/product-detail?ticker=RSP). AUM reported about $104-106bn in Nov/Dec 2026 (P&I, ETF Central; sources disagree, TradingView shows $82bn).
- Clock: third Friday of Mar/Jun/Sep/Dec after the close (CME says third Friday; a 2024 S&P DJI notice, https://spglobal.com/spdji/en/documents/indexnews/announcements/20241202-1475776/1475776_constituent-weighting-reference-date-update-20241202.pdf, gives a weighting reference date earlier in the month: conflicting, UNRESOLVED; S&P FAQ page returned 403). Needs the methodology PDF read by the user.
- Direction: the fund must sell stocks whose weight grew above 1/500 and buy those that shrank. The big winners since the last rebalance are the mega-caps (NQ-heavy). So sell mega-cap tech / buy the rest: MNQ weak vs MES (or M2K) into the Friday close. Sign is computable in advance from the past quarter's relative return of the top-10 stocks vs the average stock.
- Size: $100bn fund, but the weekly turnover is only the drift (a few percent, so low single-digit $bn), on quad-witching day when everything else is noisy. Likely small against ES volume that day.
- Moves: a pair (long MES short MNQ or the reverse), one micro each; costs are two round trips.
- Test: 40 dates 2016-2025 (third Fridays of Mar/Jun/Sep/Dec, computable). Signed by trailing-quarter top-10 relative return; read NQ minus ES return 15:00-16:00 and the Monday after. N = 40 is above the N>=20 floor but weakly powered. Placebo: the same hour on the other Fridays.
- Register grep: "equal weight" hits 3 rows (one mentions RSP) but they are breadth statistics, not this rebalance. Looks untested.

### 3. Russell reconstitution close (June 2016-2025, December from 2026)
- Who: index funds and ETFs. "approximately $12.2 trillion in investor assets benchmarked to or invested in products based on the Russell US Indexes" (LSEG, https://www.lseg.com/en/media-centre/press-releases/ftse-russell/2026/ftse-russell-begins-june-2026-semi-annual-russell-us-indexes-reconstitution). 2026 June: 237 additions to the Russell 2000, 62 to the Russell 1000.
- Clock: "take effect after US equity markets close on Friday, June 26" 2026; December version "after the close of the second Friday in December" (https://www.lseg.com/en/insights/ftse-russell/more-key-facts-ahead-of-the-2026-russell-us-indexes-reconstitution). Before 2026 it was once a year, fourth Friday of June (computable: 10 dates 2016-2025, plus 2026-06-26 and 2026-12-11 outside the data window).
- Size: the same page: "a record $102.5bn was traded on the Nasdaq and $114.7bn on the NYSE" on the 2025 day; 2.5bn shares in the Nasdaq closing cross. A figure of $553.9bn at the June 2026 close came from a search summary only; I did not read the page.
- Direction: NOT derivable. In aggregate the index funds' buys and sells match inside the Russell 2000, so M2K as a whole has no known sign. Only stock-level and Russell 1000 / 2000 migration flows are signed. I found nothing in the documents giving a net index-level direction.
- Moves: M2K most; MES/MNQ slightly.
- Test: volume and range, not direction: M2K 15:30-16:00 range and the Monday-open gap vs ordinary Fridays (N=10, too few to say anything; only a two-sided "is it unusual" check). Treat as plumbing, not a trade.
- Register grep: "reconstitution" 0 hits in the register and candidate queue; OPEN_THREADS 12-13 17:00 lists it as "not tested". Honest rating: untestable as a trade on 10 events.

### 4. Oil funds' roll windows (USO / USL / BNO) on CL (sibling of row 515)
- Who: USCF funds. Prospectus wording seen only via search summaries: benchmark is the near-month contract except "within two weeks of expiration" (2009 and 2017 prospectuses, e.g. https://sec.gov/Archives/edgar/data/1327068/000119312512265421/d335842d424b3.htm); a 2020 filing reportedly moved the roll to 10 days before expiry (oilandgas360 article, not primary); etf.com says USCF publishes roll dates on each fund page. Current rule UNCONFIRMED.
- Clock: a multi-day window ahead of CL expiry (CL expiry computable).
- Direction: sell front month, buy second month: a calendar-spread move, not an outright CL move. MCL outright sign is not known.
- Size: unknown today (USO was several $bn in 2020); not checked.
- Test: needs CL second-month bars (not in the 1-min continuous set). Overlaps row 515 (GSCI roll) heavily. Low value.

### 5. Leveraged and inverse crude / gold ETFs close rebalance (UCO, SCO, UGL, GLL)
- Who: ProShares funds seeking 2x daily; a fund page says "2x the daily performance" of the Bloomberg Commodity Balanced WTI Crude Oil Index (https://www.proshares.com/our-etfs/leveraged-and-inverse/uco). I did not retrieve the rebalance-time wording.
- Direction: with the day's move, but only known once the commodity's settlement price prints, so the signal and the flow arrive together (same flaw that killed rows 259/361 on equities). Size: small funds vs CL / GC. Low.

## Checked and rejected
- Buffered / defined-outcome ETFs: about $80bn (Bloomberg-syndicated, March 2026), reset on each fund's own anniversary (Innovator monthly/quarterly series); dealers' hedge sign depends on positioning we cannot see. No written daily clock that matters.
- Covered-call ETFs (QYLD, XYLD, JEPI): call writing is the fund's trade; the forced hedge belongs to dealers, sign unknown. Not read in primary documents.
- Hedged-equity mutual funds with quarterly collar resets: dealer-hedge sign unknown, no source found.
- S&P 500 / Nasdaq-100 quarterly and annual reconstitutions (share and float changes): index funds' net trade is zero at index level; stock-level only. CME's "quarterly market ritual" article timed out.
- Equity index futures roll and ex-dividend dates: roll is spread, dividends are priced in the futures basis; no outright sign.
- VIX expiry (SOQ Wednesday morning): arbitrageurs' direction unknown; not read.
- GLD / IAU creations and redemptions: follow price, no written clock.
- FX option expiries at the 10:00 NY cut (6E): sign not derivable, size depends on strike clusters.
- Target-date / pension rebalances: no written dates beyond what rows 274 and 492 already tested.
- BCOM roll on gold and crude: same family as row 515 (spread, not outright).

## What I would do next (if only one thing)
Read the S&P equal-weight methodology PDF (user's browser; it refused the reader) to settle the rebalance and reference date, then run candidate 2 as a 40-event pair test; separately price the exchange closing imbalance history (candidate 1), the only one with a daily signed forced flow.
