# FOMC afternoon: does the press conference take back the statement move? (register row 533)

**Frozen 2026-12-14 10:34 ET, before any signed outcome.** Family / claim `fomc_afternoon_20261214`. Script `scripts/edge_plan/fomc_afternoon.py` (sha256 prefix fe7da2fbc371d023, self-test 22/22; Sonnet worker, audited by Claude). The user 2026-12-14: keep scouting; a portfolio of trades each owning a slice of the day, rare and frequent; check volatility and volume in every test, above all on equities.

## 1. Why

On Fed days the statement lands at 14:00 and machines trade its words in seconds. From 14:30 the Chair's press conference re-prices it, often against the first reaction. The forced flow is the first-reaction traders unwinding, plus hedges reset once the tone is clear. Row 115 read only the first 1-5 minutes (2023-25); nothing here read the press-conference re-pricing. The moves are large (spread of a trade $297 on 1 MNQ), so a real effect clears cost easily.

## 2. Rule (fixed now)

- **Events:** scheduled 14:00 ET decisions, 2016-09-12..2025-05-16. That is 69 events: 60 with a press conference (every meeting from 2019, the SEP meetings before) and 9 without.
- **Signal:** the move = 14:30 price - 14:00 price (closes of the bars starting 14:29 and 13:59).
- **Trade:** AGAINST it. Entry at the 14:30 bar's open, exit at the 15:49 bar's close, no stop. 1 MNQ ($2 cost) / 1 MES ($3.50).

## 3. Counted

- **Two tests:** NQ and ES, one-sided HAC on mean net $ a trade, Holm 0.10.
- **PASS:** Holm <= 0.10, mean > 0, both halves (2021-01-01) > 0.
- **LEAN:** raw p <= 0.10 with the same two conditions.
- Else NOT SHOWN.
- **Shown beside:** the WITH side; exits at 15:00 and 15:15; press conference vs not; |move| / ADR20 terciles (whole-sample cut points, described only); by year; a random-side placebo; ordinary days with the same clock rule (control) and the difference.
- **Context splits (described only; the user's standing ask):**
  - VIX9D / VIX at the prior close vs its trailing median. Lopsided, because the meeting sits inside VIX9D's window: NQ 57 high / 11 low.
  - VXN (NQ) / VIX (ES) level vs its trailing median: 32 / 36.
  - Statement-window volume vs the previous 20 Fed days: 34 / 26, 8 too early.
  - VIX1D (2022-05 on) exists only as daily closes, so it cannot be read intraday at 14:30. Recorded as not used.

## 4. Unsigned counts

- **NQ:** 68 tradeable. Spread $297 a trade, so a true $90 a trade would be found 80% of the time.
- **ES:** 67 tradeable. Spread $180, finds $55.

Only a large, consistent re-pricing would show at this sample size. Claude's odds before the look: about 15%.

## 5. Next

- **PASS / LEAN:** Leads card plus a forward paper log in the same session (about 8 a year), then pass odds. A Sim1 seat only on the user's word.
- **NOT SHOWN:** parked with an autopsy (null 1, co-025).

## 6. RESULT (look 1443, run 2026-12-14 10:34 ET, exit 0): NOT SHOWN on both

- **NQ:** +$17.40 net a trade (n 68, t 0.51, halves +16.0 / +18.7). **ES:** +$9.47 (n 67, t 0.49). Holm 0.61 each; placebo 0.30 / 0.31.
- **Exits:** at 15:00 / 15:15 near zero (NQ +1.79 / +5.29). The WITH side: NQ -21.40, ES -16.47.
- **By year:** dominated by 2022 (NQ +374 a trade) and 2021 (-143). One year carries it.
- **Context (described only, the user's standing ask), NQ against the statement move:**

  | Context | high | low |
  |---|---|---|
  | VXN above its median | +$77.0 (n 32) | -$35.6 (n 36) |
  | Stress | +$44.1 (n 57) | -$121.2 (n 11) |
  | Statement-window volume | +$54.5 (n 34) | -$20.5 (n 26) |

  ES has the same order on stress (+23.8 / -63.3) but a weak IV split. Each split is about t 1.5 at most, found after the fact, with about 4 high-IV events a year: a hint, not a lead.
- **Autopsy:** the press conference takes back the statement move on average, but too little and too unevenly to trade: the sign depends on a year or two of big Fed days. Null 1 (co-025). The high-implied-vol hint is noted on the forward log of Fed afternoons (described, about 4 a year), not traded.
