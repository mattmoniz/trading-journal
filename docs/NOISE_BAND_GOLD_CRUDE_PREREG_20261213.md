# Row 510: the published whole-day trend rule, unchanged, on gold (1 MGC) and crude oil (1 MCL), pit hours

FROZEN 2026-12-13 23:38 ET, before any outcome on these markets under this rule was read. Family / claim `noise_band_gold_crude_20261213`. Script `scripts/edge_plan/noise_band_gold_crude.py` (to be built from this text; stages `selftest | counts | run | confirm`).

## 1. Why

- The 3-month evaluation challenge. Row 509's lesson: against a 2,000-dollar limit a seat helps only if its money comes on different days from the NQ trend seat's. Gold and crude are other markets, their micros carry natural stops well under 200 dollars, and both are allowed on the evaluation (MGC, MCL).
- The user's 12-13 direction: stop tweaking working trades; test WHOLE setups on other markets. The trend rule (row 500) is the one whole setup that passed in-sample on NQ.
- Honest prior, stated before the look: **most likely NOT SHOWN.** There is no named all-day forced trader in gold or crude (the equity rule leans on option hedging and leveraged-fund flows through the whole cash session); the published commodity evidence is a last-half-hour effect into the settlement; and row 392 stage C found that half-hour direction does not carry by anything near the cost in these markets (84 cells, discovery years). Claude's odds: LEAN or better about 1 in 5 for gold, about 1 in 7 for crude. It is run anyway because a prior is not a test (co-025) and the port is cheap.
- Design critique (Gemini Hydrogen Medium, read-only, saved `scratch/antigravity_response_20261213_2332_gold_crude_trend_critique.md`): the session mapping, the three controls and the kill criteria below come from it; its literature claims are unverified and are not relied on.

## 2. The rule (structure exactly as `scripts/edge_plan/noise_band_momentum.py`; only the session clock changes)

- Source rule: Zarattini, Aziz & Barbon (row 500). 14 prior sessions, band multiplier 1, checks on the clock half hour, exit at the band or the session VWAP, flat at the session close, one contract, no stop order.
- **Session = New York pit hours, taken from the exchange's own open and settlement times, fixed here:**
  - Gold: 08:20 to 13:30 ET (310 minutes). Checks at 09:00, 09:30 ... 13:00 (9 checks).
  - Crude: 09:00 to 14:30 ET (330 minutes). Checks at 09:30, 10:00 ... 14:00 (10 checks).
  - Rule for the checks, set once: every clock half hour that is at least 30 minutes after the session open and at least 30 minutes before its close (the published rule's own 10:00 .. 15:30 pattern).
- Open = the open of the session's first minute bar. Yesterday's close = the last pit-hours bar close of the prior session of the SAME contract (no gap term across a contract change, as in the module).
- Price at a check T = the close of the bar that starts at T minus 1 minute (cv-118). Orders fill at the open of the bar that starts at T. Anything open at the end is closed at the close of the session's last bar (starts 13:29 gold, 14:29 crude).
- move, sigma, UB, LB, VWAP (typical price, from the session open), the walk (flat -> long above UB, short below LB; a long reverses below LB, else exits below max(UB, VWAP); the short mirrors): the module's own functions, not re-written (hr-022).
- A session is usable with at least 97% of its minutes present (gold 301 of 310, crude 321 of 330) and a finite open. Sessions the roll file marks thin-front or without front bars are dropped. Roll days stay (no gap term).
- Prices are snapped to the tick before use (cv-142: gold 0.10, crude 0.01).
- Cost: the gold / crude study's own (`stage_ab.spec`): 2 ticks plus the evaluation firm's fees = 3.60 dollars a round trip on MGC, 3.00 on MCL. Reported beside: 6 and 9 dollars.
- Full-size GC / CL bars stand in for the micros (MCL did not exist before July 2021): spreads on the micros may be wider; the 6 and 9 dollar rows are the guard.

## 3. Data

- `scratch/stat_model/stitched_1m_GC.parquet`, `stitched_1m_CL.parquet` and their roll files. Nothing after 2025-05-16 is read by any stage.
- **Discovery 2011-03-01..2018-12-31** (`run`). **Confirm 2019-01-01..2025-05-16** (`confirm`): a separate command and a separate look, spent only for a market that reads PASS or LEAN in discovery, same code, only the dates differ. 2025-05-17 onward is held back and needs the user's go.
- Halves of discovery: 2011-03..2014-12 and 2015-01..2018-12.

## 4. Stages

- `selftest`: synthetic checks only (session grids for both clocks; the module's functions give the same answers on a synthetic day when its clock constants are set to the pit session; the exit minute is the session close; tick snap; controls behave on built days).
- `counts`: no signed outcome. Sessions, usable, tested, trades a session, share of sessions with a trade, long share, the spread (sd) of a session's net dollars, and from it the mean a session this test can find 80% of the time. Printed and read BEFORE `run`.
- `run`: logs its look first (EXPLORE, 2 tests), then discovery.
- `confirm`: refuses unless `run` wrote PASS or LEAN for that market; logs its own look.

## 5. Counted tests (2, Holm at 0.10)

- For each market: mean net dollars a session on one micro at the base cost over every tested discovery session (no-trade sessions count as zero), one-sided, `validate.hac_mean_test`.
- **PASS** = Holm p <= 0.10, mean > 0, both halves > 0, the mean at the 6-dollar cost > 0, and it beats the controls (section 6).
- **LEAN** = raw p <= 0.10, mean > 0, both halves > 0.
- Otherwise **NOT SHOWN**.
- Confirm reading (added right after the 23:38 freeze, before the script existed or any outcome was read; section 3 named the confirm look but not its bar): **CONFIRMED** = mean > 0 with one-sided p <= 0.10 (Holm over the markets sent to confirm) and a positive mean at the 6-dollar cost; otherwise NOT CONFIRMED. Halves of confirm (split 2022-03-01) and crude with and without 2020-03..05 (the low-price months) are shown, not gated.

## 6. Controls (reported for both markets; the first two gate a PASS)

- **Side shuffle.** The first entry of each traded session held to the session close with no exit rule; then the same holds with the sides shuffled across those sessions (2,000 shuffles, seed fixed). Gate: shuffle p <= 0.10 (the side the band picks must matter).
- **Always long / always short with the same exit.** Enter at the first check every tested session and apply the rule's own exit for that side (no re-entry), same cost. Gate: the rule's mean a session must exceed both. (Gold rose over parts of these years; a trailing exit on a rising market pays without any band.)
- **Flat band (described, no gate).** The same rule with each session's sigma replaced by its mean across the day's checks (no clock shape).

## 7. Described beside (not counted)

- By year, by exit reason, by entry check, long and short separately, worst session, deepest fall, share of the total carried by the best 1% of sessions.
- The mechanism-named window (the approved 'forced-flow windows' item of row 392, in its simplest form): the move over the last 30 minutes before the session close, signed by the move from yesterday's close to 30 minutes before the close; gross dollars on one micro, both halves, against the cost. If it is above twice the cost in both halves it gets its own registered row; nothing is concluded from it here.
- Correlation of the rule's session dollars with the NQ trend seat's session dollars is NOT computed here (it needs the NQ file's days; only if a market passes).

## 8. Kill and next-step tree

- NOT SHOWN in a market: parked for that market with the number; no second look at other session mappings (that would be picking a clock after seeing the result).
- LEAN or PASS: the confirm look; then, if it holds, the Leads card and a forward paper log the same session (no orders), and the correlation with the NQ trend seat.
- Either way the last-30-minutes line is kept in the register row as a lead or a null with its number.
- Retire rule: none from this row alone (one pre-registered null does not retire; co-025).

## 9. Result

Appended 2026-12-13 23:47 ET. Script built by a Sonnet (medium) worker, read line by line by Claude (file fingerprint 79861337d53b915f checked before every stage); self-test 21 of 21 on Claude's own run; the session grid checked a second way against the raw bars (no pit bar on the wrong trade date, no duplicate minute, 40 of 40 random sessions match on first open, last close, first minute and contract, in each market); `counts` read first; then ONE discovery run (look 1405). The counted means re-add from the per-exit trade table to the cent.

**Both markets NOT SHOWN. No confirm look was spent** (neither market read PASS or LEAN).

- **Counts (read before the run).** Gold: 1,983 sessions, 1,935 tested (2011-03-21..2018-12-31), 1,421 trades (0.73 a session; a trade on 53% of sessions), a session's dollars spread 51; the test finds a mean of 2.89 a session 80% of the time. Crude: 1,958 sessions, 1,913 tested, 1,747 trades (0.91 a session; 64% of sessions), spread 51.5; finds 2.93.
- **Gold, 1 MGC (cost 3.60):** mean **+0.22 dollars a session** (t 0.19, one-sided p 0.42, Holm 0.42; 90% range -1.61..+2.12); halves +2.67 / -2.10; at a 6-dollar cost -1.54. By year: 2011-2014 positive (+531, +918, +543, +525 dollars), 2015 -17, 2016 -957, 2017 -1,291, 2018 +182. Worst session -245, deepest fall 2,644.
  - Controls: the side the band picks matters (first entry held to the session close: +0.65 points a trade on 1,021 sessions, shuffle p 0.008). Always long -3.94 a session, always short -2.70 (the rule is above both). Flat band +0.05.
  - By exit: held to the close 510 trades +4.54 points; stopped at a check 908 trades -1.91 points. Long +0.25 points on 695, short +0.53 on 726.
- **Crude, 1 MCL (cost 3.00):** mean **+1.48 dollars a session** (t 1.22, one-sided p 0.112, Holm 0.22; 90% range -0.43..+3.42); halves +1.66 / +1.31; at a 6-dollar cost -1.26. Every year 2011-2018 is positive in net dollars (+815, +146, +111, +468, +30, +257, +465, +538). Worst session -227, deepest fall 1,303.
  - Controls: shuffle p 0.043 (first entry held to the close: +0.043 points = 4.29 dollars gross a trade on 1,225 sessions); always long -3.98, always short -0.40; flat band +1.16.
  - It misses LEAN by the frozen bar (p 0.112 against 0.10) and is negative at 6 dollars. Even read generously it is about 370 dollars a year on one micro (yearly reward-to-swing 0.46): too small to move the evaluation race.
- **What it shows.** In both markets the band does pick the side better than chance (gross, in units of the pit-hours range: gold +0.021 a session, t 2.6; crude +0.032, t 3.9), but what it earns on one micro is about the size of the cost. The same shape as row 392 stage C and row 497: real, cost-sized.
- **The forced-flow window (described): the last 30 minutes before the settlement, signed by the day's move.** Gold +1.90 dollars gross a session on 1,910 (t 3.69; halves +3.29 / +0.55): net -1.70 after cost. Crude +1.31 gross on 1,830 (t 1.69; halves +1.71 / +0.92): net -1.69. Real in gold, under the cost in both, far from twice the cost: no row of its own. A market order cannot keep it.
- **Verdict by section 5 and 8.** NOT SHOWN in gold and in crude; both parked with these numbers; no second session mapping, no exit variants (that would be choosing after the result). Not retired (one pre-registered null; co-025).
- **Next-step tree.** (1) Nothing further on these two markets from this rule. (2) The under-cost effects of rows 497 and 510 (gold into its settlement and auctions, the last 30 minutes) would only pay a resting order; that is an execution study, parked because the user does not trade on speed. (3) The hunt goes back to the lesson of row 509: a daily seat that is unrelated to the NQ trend day and has a named forced trader.
