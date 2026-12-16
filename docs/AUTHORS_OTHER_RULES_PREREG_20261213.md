# Three more published rules by the noise-band authors, unchanged, on NQ (register row 503)

**Frozen 2026-12-13 18:37 ET, before any signed outcome.** Family / claim `authors_other_rules_20261213`. Script `scripts/edge_plan/authors_other_rules.py` (self-test 13/13). The user, 2026-12-13: "Might be worth tracking these guys as well if they have one good strategy, they probably have a few ... Zarattini, Aziz & Barbon".

## 1. Why

Row 500 (their noise-band rule) passed on 2016-2025 and came back NOT TOLD APART on the fresh months (row 502). The same authors have published other intraday rules with full rules. Three of them need only one market's minute bars, so they can be run as written. Each paper's text was read first-hand (extracted PDFs kept in the session scratchpad).

## 2. The rules (nothing tuned)

Common reading (cv-118, as in row 500): the price known at minute T is the close of the bar that starts at T - 1; an order fills at the open of the bar that starts at T. A stop fills at its price, or at the bar's open if the bar opens beyond it (cv-030); a target fills at its price; inside one bar the stop is taken first. Regular hours 09:30-16:00 New York. One contract, fixed.

- **T1, ORB5** (Zarattini & Aziz, "Can Day Trading Really Be Profitable?", 2023): the first 5-minute candle (09:30-09:35). Up candle: long at the open of the 09:35 bar; down candle: short; open = close: no trade. Stop at the first candle's low (long) or high (short). Target 10 x the risk. Otherwise out at the close of the 15:59 bar. No trade if the entry is already at or beyond the stop.
- **T2, VWAP** (Zarattini & Aziz, "Volume Weighted Average Price (VWAP) The Holy Grail for Day Trading Systems", 2023): session VWAP from 09:30 (typical price x volume). From 09:31: long while the last 1-minute close is above VWAP, short while below; reverse at the next bar's open when a 1-minute bar closes on the other side; a close exactly on VWAP changes nothing; flat at the close.
- **T3, BAND** (Zarattini & Pagani, "Improving Performance with Fast Alphas", Feb 2026, its baseline model after Kaufman): upper / lower band = the session open +- half the 14-day ATR (mean true range of the 14 full regular sessions before the day; the gap from the prior close counts unless the contract changed). Checks on the quarter hour, 09:45..15:45: flat -> long above the upper band, short below the lower; a long is closed when price is at or below the open, a short when at or above it (and the other side may be entered at the same check); flat at the close.

Not run here: the same note's execution overlay (wait for one opposite 5-minute bar before entering or leaving). It changes entry and exit prices only, so it needs an entry-price control (hr-042); it is a next step if T3 or row 500 earns it.

## 3. Counted

Three one-sided tests on **NQ, 1 MNQ: mean net dollars a session** (2 dollars a point, 2.00 a round trip = one tick a side + fees), Newey-West, Holm 0.10 across the three. Sessions = row 500's 2,148 tested sessions (2016-09-29..2025-05-16), a no-trade session counts as zero.
PASS = Holm p <= 0.10, mean above zero, both halves (split 2021-01-01) above zero. LEAN = raw p <= 0.10 with the same two conditions. Otherwise NOT SHOWN.

Beside, not counted: ES on 1 MES; the 5- and 15-minute versions of T2 (the paper says the rule can be run on 5-minute candles); ADR20 units by year; long / short; how trades ended; cost ladder including zero cost; the best 1% of sessions; for T1 the result in risk units (the paper sizes by risk) and the stop's size against ADR20; session correlations between the three and with row 500.

## 4. Unsigned counts and power (read before freezing; `scratch/edge_plan/authors_other_rules/counts.json`)

| Rule (NQ) | Trades a day | Median hold | Cost a day | Session sd | The test finds (4 in 5) |
|---|---|---|---|---|---|
| ORB5 | 0.99 | 26 min | 1.99 | 158 | 8.50 a session |
| VWAP | 16.43 | 3 min | 32.85 | 280 | 15.03 a session |
| BAND | 0.59 | 240 min | 1.18 | 168 | 9.03 a session |

ORB5's stop is 0.155 x ADR20 at the median (0.30 at the 90th percentile): about 138 points, 275 dollars on one MNQ at today's range. BAND's stop distance is half an ATR, about 0.56 x ADR20.

## 5. Limits known before the look

- All three papers used ETFs (QQQ / TQQQ / SPY) with commissions near zero and no slippage; one MNQ pays a point a round trip. T2 trades 16 times a day and pays about 33 dollars a day in costs: it must earn more than that gross.
- The years overlap the papers' samples (T1 2016-2023, T2 2018-2023, T3 2007-2026). A pass here is not a fresh-period pass; row 502 showed what that difference can be.
- T3 is a close cousin of row 500 (a band around the open, a trend held to the close); its session results will be correlated with it.
- The papers size by risk or by volatility; one fixed contract weights high-range years more.

## 6. Next steps

- PASS or LEAN: saved the same session to the Leads to watch card and a forward paper log (the user's standing rule); a held-back look only on the user's go; no Sim1 seat from this look alone.
- NOT SHOWN: parked with the autopsy in the register (co-025: this is null 1 for each rule).

## 7. Result (2026-12-13 18:41 ET; look 1392; second method + controls look 1393)

Output: `scratch/edge_plan/authors_other_rules/result.json` (+ trades and daily files per rule). NQ, 1 MNQ, 2,148 sessions 2016-09-29..2025-05-16.

| Rule | Verdict | A session after costs | t / Holm p | Halves | Trades | Wins | Deepest fall | Best 1% of sessions |
|---|---|---|---|---|---|---|---|---|
| T3 BAND (ATR-band breakout) | **PASS** | +9.97 | 2.68 / 0.011 | +1.33 / +18.35 | 1,266 | 54% | 2,763 | 87% of the total (+1.30 a session without them) |
| T1 ORB5 (5-minute opening range) | **PASS, thin** | +5.36 | 1.72 / 0.085 | +2.84 / +7.80 | 2,134 | 24% | 3,393 | 159% of the total (-3.18 without them) |
| T2 VWAP (1-minute) | **NOT SHOWN** | -3.94 | -0.76 / 0.78 | -13.77 / +5.59 | 35,283 | 17% | 18,931 | |

- **BAND:** +9.46 points a trade, longs +6.58, shorts +12.47; ADR20 units +0.0287 a session (t 3.42), 9 of 10 years above zero; Sharpe 0.94; worst session -994; since 2023 +19.88 a session. Its session results correlate **0.70** with row 500's rule: it is largely the same trade (a move away from the open held to the close). ES beside: +3.97 a session (t 1.70).
- **ORB5:** win +109.1 / loss -29.1 points, 2.3% of trades reach the 10 x target, 75% are stopped; in risk units +0.087 R a trade (t 1.79); ADR20 units +0.0286 (t 3.46), every year above zero; Sharpe 0.54; under water for up to 445 sessions. **Direction control (cv-029):** with the first candle +3.60 points a trade, against it +0.26, a random side +1.95 on average; a random side matched the real result in 4.9% of runs; with minus against, paired, +3.34 points (t 1.65). So about half of the result is the stop / target structure and the first candle's direction adds only weakly. By the stop's size (thirds, described): small stops (0.093 x ADR20) earn nothing (+0.010 R); the result sits in the middle and large stops. ES beside: -1.36 a session.
- **VWAP:** before costs it earns +28.92 a session (ADR20 +0.085, t 6.74, every year above zero): price on one side of VWAP does keep going. But 16 trades a day cost 33 dollars. Beside, not counted: on 5-minute closes +2.79 a session (t 0.56); on 15-minute closes +10.98 (t 2.22, halves +5.56 / +16.22, deepest fall 6,082, worst session -2,426). The 15-minute figure is one of three versions looked at after the fact; it is a lead for its own test, not a result.
- **Second method (look 1393):** independent code on the other bar store reproduced every trade of both passing rules (ORB5 2,134 of 2,134, BAND 1,266 of 1,266; daily difference 0.00). Weekly-sum t: BAND 2.73, ORB5 1.74.
- **Honest limits:** the years overlap the papers' samples; row 502 showed the cousin rule at a quarter of its history on the fresh months, and BAND is 0.70 correlated with it; both passes lean on a few big one-way days; neither has a stop that fits a 200-dollar prop cap at today's range (ORB5 median stop about 275 dollars, and its small-stop days have no edge; BAND's stop is about half an ATR).
- **Held-back look: not asked for now.** Power on the 389 fresh sessions would be about 43% for either rule even if its edge were exactly as measured (ADR20 units), so a miss would say little. The forward paper log below runs instead.

## 8. The forward paper log (register row 504; frozen 2026-12-13 18:41 ET, before any forward session exists)

Family / claim `authors_rules_forward_20261213`; script `scripts/edge_plan/authors_rules_forward.py` (self-test 6/6); nightly from `scripts/run_daily_calibration.sh` after row 501's step.

- ORB5 and BAND through row 503's own functions (`authors_other_rules.orb5` / `atr_band`) on every completed NQ and ES session from 2026-12-14. A session is frozen at its first insert. No orders, no setup rows.
- Blind counts only (`public/forward_shadow_counts.json` keys `orb5Paper`, `atrBandPaper`) until each rule's ONE read: at 60 NQ paper trades or on 2027-03-31, whichever is first; one MNQ after the 2.00 cost.
- **NEGATIVE** = the mean under -100 dollars a trade: autopsy in the register, the lead marked down. Otherwise **CONTINUE**. Sixty trades can only catch a breakdown, not confirm an edge.
- T2 VWAP is not logged (not shown). The 15-minute version is not logged either: it needs its own frozen test first.
