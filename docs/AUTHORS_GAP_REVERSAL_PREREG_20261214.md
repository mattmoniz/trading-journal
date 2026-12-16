# The authors' overnight-gap reversal, unchanged, on NQ and the S&P micro (register row 519)

**Frozen 2026-12-14 08:55 ET, before any signed outcome.** Family / claim `authors_gap_reversal_20261214`. Script `scripts/edge_plan/authors_gap_reversal.py` (sha256 prefix 47ba627669588aa8, self-test 13/13). The challenge; the user 2026-12-14 06:34 'Ok keep trying challenge dont stop'.

## 1. Why

The noise-band authors (Zarattini et al.) published one more stand-alone single-market intraday rule, on their code page "...WithNightGapReversal" (2024, read first-hand; catalogue `scratch/authors_catalogue/CATALOGUE.md` item A). It is the last rule of theirs not yet run here (rows 500, 503 ran the others). Mechanism: the opening auction clears all the overnight orders in one print; after a big gap that print is stretched and partly gives back in the first half hour. It trades 09:30-10:00, before the trend seat's first check, so a pass could add to the trend seat without colliding with it.

## 2. The rule (their code, nothing tuned)

`overnight_move = open / prev_close - 1; signal = -sign(overnight_move) * (|overnight_move| > 0.02); pnl = signal * (exit - open)`, exit = close of the bar at 30 minutes from the open.

Here: open = the 09:30 bar's open; prev_close = the previous regular session's last close (the 15:59 bar, the 16:00 price), same contract only. A roll between the two sessions skips the day (34 days per market); so does a previous session more than 4 calendar days earlier (0). Exit = close of the bar that starts 09:59 (bars stamped at their start, cv-118). No stop. 1 MNQ ($2 a point) / 1 MES ($5), round-trip cost from the spec (one tick a side + fees). Sessions: row 503's, 2016-09-29..2025-05-16 (2,148 per market); nothing later is read.

## 3. Counted (3 one-sided tests, mean net dollars a TRADE, Newey-West, Holm 0.10)

- **T1** NQ on 1 MNQ, |gap| > 2% (their rule).
- **T2** ES on 1 MES, |gap| > 2% (their rule; their market is SPY).
- **T3** NQ on 1 MNQ, gap scaled to the day's range: |gap points| / ADR20 (prior 20 sessions) above its own 95th percentile over the previous 250 sessions (this one excluded; at least 120). Added after the unsigned counts showed T1's trades are few and a third sit in 2020 (house rule hr-003: no fixed cutoff); same direction and window.

PASS = Holm p <= 0.10, mean > 0, both halves (split 2021-01-01) > 0. LEAN = raw p <= 0.10 with the same two conditions. Else NOT SHOWN.

Beside, not counted: the 09:35 entry (the live system takes no entry 09:30:00-09:34:59, cv-057; a pass that dies at 09:35 is not tradeable as the system stands); exits 09:45 / 10:01 / 10:30; thresholds 1%, 1.5%, 3%; 0.25 x ADR20; a small-gap control (0.5-1%); a random-side placebo (2,000 draws); long vs short; by year; cost ladder; best 1% share; correlation with the noise-band seat.

## 4. Unsigned counts and power (`scratch/edge_plan/authors_gap_reversal/counts.json`)

| Test | Trades | Spread of a trade | Finds (4 in 5) |
|---|---|---|---|
| T1 NQ 2% | 68 (2020: 26) | 193 dollars | 58 dollars a trade |
| T2 ES 2% | 38 (2020: 21) | 123 dollars | 50 dollars a trade |
| T3 NQ top 5% of gap / range | 120 (8-21 a year) | 159 dollars | 36 dollars a trade |

Claude's odds before the look: T1 shows about 1 in 5, T3 about 1 in 5, anything passes about 3 in 10. T1 and T2 are badly powered; T3 is the fair one.

## 5. Limits known before the look

- Their sample (SPY 2016-2024) overlaps these years: not a fresh-period test.
- The rule enters at the 09:30 open; the live system blocks 09:30-09:35 entries, so the 09:35 column decides tradeability.
- No stop: a gap that keeps running loses the whole half hour's move.
- Globex: not applicable, it is a cash-open rule (hr-002 recorded).

## 6. Next steps

- PASS or LEAN on any test: the Leads to watch card and a forward paper log the same session; the held-back months (2025-05-17 on) only on the user's go; no Sim1 seat from this look alone.
- NOT SHOWN: parked with an autopsy in the register (null 1, co-025).

## 7. Forward paper log (register row 520; frozen 2026-12-14 08:58 ET, before any forward session is logged)

Script `scripts/edge_plan/authors_gap_forward.py` (row 519's own functions, hr-022), nightly from `scripts/run_daily_calibration.sh`. Every completed NQ and ES session from 2026-12-14: T1, T2, T3 paper trades, each also with the 09:35 entry beside. No orders, no setup rows; only blind counts (`public/forward_shadow_counts.json` key `gapReversalPaper`) until the one read.
The one read: T3 (NQ, range-sized) at 30 paper trades or 2027-12-31, whichever is first; a FORWARD look is logged first; a second read is refused. Judged on mean net dollars a trade at the 09:30 entry, 09:35 printed beside: above zero with one-sided p <= 0.10 = CONFIRMED; mean below -30 dollars a trade = NEGATIVE (autopsy in the register); otherwise NOT TOLD APART. Power stated now: at the in-sample +33.52 and spread 159, 30 trades confirm about 1 time in 2.

### 7a. Amendment before any forward session was logged (2026-12-14 09:17 ET): the cut's warm-up

The range-sized cut needs at least 120 prior sessions, and the only recent history is the held-back months (2025-05-17..2026-09-30), which stay unread. So, for the paper log AND the Sim1 seat alike: until 120 usable sessions from 2026-10-01 on exist, the cut is FROZEN at its value on the last research day, **1.1429** (|gap points| / ADR20; the ratio already scales with the range); from then on, row 519's trailing rule (95th percentile of the previous up to 250 sessions, all from 2026-10-01 on). The 2% rule (T1 / T2) needs no history and runs from day one. The NEGATIVE line of the one read stays as frozen in section 7: a mean below -30 dollars a trade (not -100).
