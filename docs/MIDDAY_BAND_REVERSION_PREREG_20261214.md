# Midday, inside the noise band, back toward the open (register row 522)

**Frozen 2026-12-14 09:19 ET, before any signed outcome.** Family / claim `midday_band_reversion_20261214`. Script `scripts/edge_plan/midday_band_reversion.py` (sha256 prefix 038fcef8c3bf2f10, self-test 16/16). The challenge; the user 2026-12-14 about 09:20: "finding trades that fit sort of different portions of the day and they all kind of have their own place".

## 1. Why

The midday slot (11:00-14:30) is empty on the slot map. The trend seat (row 500) trades only when price leaves its noise band around the open; inside the band, by its own definition, there is no one-way flow, and liquidity providers pull price back toward the open. The user (12-11): big mornings are done by 11:00-11:30, then a small channel. When the band breaks, this trade's stop is hit and the trend seat takes over: the two fit together.

## 2. Rule (nothing tuned; row 500's sessions, band and walk)

At each half-hour check 11:00..14:30 where row 500's seat holds no position (its own walk), and the price (close of the bar before the check) is strictly inside the band and not at the open: trade toward the open (above the open -> short, below -> long), 1 MNQ / 1 MES, entry at the open of the check bar. Target = the open (limit); stop = the far band edge (a bar opening beyond fills at its open, cv-030; stop first inside a bar); else out at the close of the bar before the next check (29 minutes). Cost from the spec (MNQ 2.00, MES 3.50 a round trip). Sessions 2016-09-29..2025-05-16.

## 3. Counted

Two one-sided tests, mean net dollars a SESSION (no-trade sessions = 0), Newey-West, Holm 0.10: T1 NQ on 1 MNQ, T2 ES on 1 MES. PASS = Holm <= 0.10, mean > 0, both halves (split 2021-01-01) > 0; LEAN = raw p <= 0.10 with the same two; else NOT SHOWN.

Beside: per trade; by check time; by exit kind; random-side placebo (2,000 draws); the mirror (away from the open, same distances) as a control; trend-seat-traded days vs not; correlation with the trend seat's daily net; cost ladder incl. zero; by year.

## 4. Unsigned counts and power (`scratch/edge_plan/midday_band_reversion/counts.json`)

| | NQ | ES |
|---|---|---|
| Trades | 12,087 (5.6 a day) | 12,074 (5.6 a day) |
| Sessions with a trade | 87% | 88% |
| Cost a day | 11.25 | 19.67 |
| Spread of a session's net | 122 | 73 |
| The test finds (4 in 5) | 6.57 a session | 3.94 a session |

Well powered. The trade must earn its cost: about 2 dollars a trade gross on NQ (1 point), 3.50 on ES.

Claude's odds before the look: NQ shows about 3 in 10, ES about 2 in 10. Intraday pull-back-to-the-open trades on index futures are usually real but small, and costs at 5-6 trades a day are the hurdle.

## 5. Limits

In-sample years for row 500's band; the band itself came from a published rule, the midday use of it did not. The 29-minute time exit is the check spacing, not tuned. Globex: not applicable (the band is a cash-session object; hr-002 recorded).

## 6. Next

PASS / LEAN: Leads card + paper log the same session, pass-odds check against the book (row 509 model), Sim1 seat on the user's word. NOT SHOWN: parked with an autopsy (null 1, co-025).

## 7. RESULT (look 1432, run 2026-12-14 09:20 ET, exit 0): NOT SHOWN on both

| | Net a session | t | Halves | Trades | Cost a day | Gross a day | Random-side placebo |
|---|---|---|---|---|---|---|---|
| NQ, 1 MNQ | -11.85 | -4.33 | -10.46 / -13.20 | 12,087 | 11.25 | about -0.6 | -9.99 (77% of draws at or above the real trade) |
| ES, 1 MES | -20.34 | -11.29 | -20.98 / -19.72 | 12,074 | 19.67 | about -0.7 | -19.09 (80%) |

Every check time from 11:00 to 14:30 sits at zero gross a trade; the mirror (away from the open) also loses just its cost; every year is negative after cost except NQ 2024. **Autopsy:** inside the band at midday, NQ and ES move like a coin: there is no pull back to the open to sell, and 5-6 trades a day pay 11-20 dollars of costs. Null 1 for this idea (co-025). Claim `midday_band_reversion_20261214` NOT_SHOWN.
