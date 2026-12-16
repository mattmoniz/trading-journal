# Does ZN sag into the 13:00 Treasury auction and recover after it? (register row 528)

**Frozen 2026-12-14 09:42 ET, before any signed outcome.** Family / claim `zn_auction_concession_20261214`. Script `scripts/edge_plan/zn_auction_concession.py` (sha256 prefix f968b3041678ee48, self-test 15/15; built by a Sonnet worker, audited by Claude, context splits added by Claude before this freeze). Personal bucket only: ZN / MTN are not on the prop firm's list. The challenge; the user 2026-12-14: a portfolio of reliable trades, each in its own part of the day (NQ / ES or other); the midday slot is empty.

## 1. Why

Primary dealers must take down the new 10 / 20 / 30-year supply at the 13:00 ET auction close. Published auction-cycle studies find Treasury prices weaken into auctions and recover afterwards, because dealers sell ahead of the supply to make room for it. This is a forced party at a written clock, on the market it hits. Row 404 read NQ on these days (NOT SHOWN, p 0.64); ZN itself was never read (OPEN_THREADS 12-08 / 12-13, named as next).

## 2. Rule (fixed now)

- **Days:** nominal 10 / 20 / 30-year auctions closing 01:00 PM, from the Treasury's own auctions_query data already on disk (row 404's download): 272 days, 2016-09-12 .. 2025-05-16. Nothing later is read.
- **INTO (short):** entry at the OPEN of the ZN 1-minute bar starting 10:00 ET; exit at the CLOSE of the bar starting 12:58 ET.
- **AFTER (long):** entry at the OPEN of the bar starting 13:05 ET; exit at the CLOSE of the bar starting 14:59 ET (the 15:00 price).
- Bars stamped at their start (cv-118); ET by tz-aware conversion. A missing bar or a contract change drops the trade.
- **Size and cost:** a tenth of a ZN ($100 a point; the MTN-sized unit the month-end ZN paper log uses), cost = the $2 fee plus one tick each way = $5.125 a trade (evaluate.instrument + f2_pre_fomc.SLIP_TICKS).
- **Control:** every other weekday in the window, same windows and sides.

## 3. Counted

- **Two tests:** INTO and AFTER, one-sided, on the mean net $ a trade on auction days (Newey-West), Holm 0.10.
- **PASS:** Holm <= 0.10, mean > 0, both halves (split 2021-01-01) > 0, and the auction-day gross mean above the control days' gross mean.
- **LEAN:** raw p <= 0.10 with the same three conditions.
- Else NOT SHOWN.
- **Shown beside, not counted:** by term, by year, a 2,000-draw random-side placebo, the control days' means and a Welch t for the difference.
- **Context splits, described only (added at the user's ask, 2026-12-14):** auction-day net $ a trade, high vs low, on three readings known before the entry:
  - VIX9D / VIX at the prior close against its own trailing 250-day median (near-term stress).
  - VIX at the prior close against its trailing median (the implied-volatility level).
  - Relative volume: the 60 minutes before the entry against the same window's median over the prior 20 sessions. For AFTER this window contains the auction itself, so it reads high on 230 of 272 days.

  These carry no verdict. Any split that looks large goes to the row 529 context pass, with fresh data, never straight to a seat.

## 4. Unsigned counts (counts.json)

- 272 tradeable auction days on each leg, 0 dropped (10-Year 106, 20-Year 61, 30-Year 105); 8 to 37 a year.
- Control days: 1,958 (INTO) and 1,893 (AFTER).
- The spread of a trade: $18.40 (INTO) and $14.31 (AFTER). A true $2.78 / $2.16 a trade net would be found 80% of the time.
- Context flags on auction days, high / low: stress 150 / 122, VIX 123 / 149, relative volume 152 / 118 (INTO) and 230 / 40 (AFTER).

The test is well powered, but the cost ($5.13) is about a third of a trade's spread, so the effect must be roughly 0.08 points gross (about 5 ticks) a trade. Claude's odds before the look: about 2 in 10 for a PASS on either leg.

## 5. Next

- **PASS / LEAN:** Leads card plus a forward paper log in the same session (personal bucket, no orders), then the row 529 context pass.
- **NOT SHOWN:** parked with an autopsy (null 1, co-025).

## 6. RESULT (look 1439, run 2026-12-14 09:42 ET, exit 0): NOT SHOWN on both

- **INTO (short 10:00-12:59):** -2.57 net a trade (n 272, t -2.19; halves -1.53 / -3.31). Before cost about +2.56 a trade against +0.14 on other days (difference +2.42, Welch t 2.03; random-side placebo 0.0095). So the sag into the auction is REAL, but it is about 1.6 ZN ticks on a tenth of a ZN, under the $5.13 cost.
- **AFTER (long 13:05-15:00):** -6.21 (t -7.55). Before cost about -1.1 against -0.27 on other days. There is no recovery after the auction on the same day.
- **Context (described only):**
  - The sag is bigger when near-term stress is high: VIX9D / VIX above its median gives -1.10 net (about +4.0 gross, n 150) against -4.37 (about +0.8 gross, n 122) when low.
  - The VIX level and relative volume split it by less than a dollar.
  - Not counted. It goes to the row 529 context pass as a candidate, still under cost even on the stressed side.
- **Autopsy:** the dealers' concession exists and the market prices it in a 3-hour window, but it is smaller than one round trip on the smallest contract. The recovery the papers describe happens over days, not in the same afternoon. Null 1 (co-025).
