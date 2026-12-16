# Gold after the 08:30 PPI release: go WITH gold's first reaction and hold to 10:30 ET (pre-registration)

Frozen 2026-12-15 09:12 ET before any gold price around a PPI release was read for this question. The user, about 09:05 ET, after gold dropped on the hot PPI: "Could we have forecast this and a short based on news to let it hang on?", then "Run the gold PPI test now".

## Mechanism
A hot inflation number means higher rates for longer, which weighs on gold; a cold one, the reverse. Big holders reprice over hours, not seconds, so gold's first reaction may keep going. Forecasting the number itself is out: consensus is priced and we hold no consensus data. So gold's own first move after 08:30 stands in for the surprise.

## Data
- Gold: `stitched_1m_GC.parquet` through `gold_clock_times.price_at` (causal: a bar's close is known one minute after its start; at most 5 minutes old) and `adr20` (prior 20 sessions), reused unchanged (hr-022).
- PPI dates: `scripts/gold_crude/data/ppi_release_dates.csv`, from the BLS release archive, fetched 2026-12-15. Release time 08:30 ET.
- CPI / NFP / FOMC dates: `scripts/stat_model/data/event_calendar_2016_2022.csv` plus DB `event_calendar` (2023+). These are used only to build the control days and the CPI description.

## Rule (fixed by the mechanism, not by any data)
- Reaction r = P(08:35) - P(08:30), meaning the last price known at each instant. Side s = sign(r); a day with r = 0 is skipped.
- Entry: P(08:36), the close of the 08:35 bar, i.e. a market order just after.
- Stop: 0.25 x ADR20 from the entry. Minute bars are walked from the 08:36 bar; if a bar's high / low reaches the stop, the exit is AT the stop price (no open in this frame, so this is the optimistic case; noted).
- Exit: P(10:30) ET if not stopped.
- Outcome: x = s * (exit - entry) / ADR20. Dollars on 1 MGC = x * ADR20 * $10 - $3.60 (house cost).

## Windows
- Look A (described, first): 2011-03-01..2018-12-31.
- Look B (COUNTED, one look): 2019-01-01..2025-05-16.
- 2025-05-17 onward is NOT read here; a held-back look needs the user's go.

## Counted test (ONE)
On Look B, the mean of x on PPI days is greater than 0: HAC mean test (`validate.hac_mean_test`), one-sided p < 0.05.

The baseline is built in the same pass (hr-041): the same rule at the same clock on CONTROL days. Control days are weekdays with none of PPI / CPI / NFP / FOMC; for 2011-15, where CPI / NFP dates are not on file, only PPI and FOMC-free days are excluded, and this is noted. A PASS also needs PPI-day mean > control-day mean, otherwise it is a clock drift, not a news effect.

Verdicts:
- PASS = both conditions.
- LEAN = same sign but p >= 0.05.
- NOT SHOWN = otherwise.

## Described beside (not counted)
- Exits at 09:30 and 13:30.
- CPI days, same rule, 2016+.
- Halves of each window.
- Dollars after cost.
- The share of days stopped.
- Today 2026-12-15 as one live example, never used to tune the rule.
- Power (minimum detectable effect at 80% power) from Look A's spread, printed BEFORE Look B is computed.

## After
- PASS or LEAN: paper log only (gold stays on paper until a real-time COMEX feed, user 2026-12-15).
- NOT SHOWN: parked with one null.
