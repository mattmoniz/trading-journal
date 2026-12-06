# The signal bench, batch 4: yesterday's value area, and the bond and currency moves before the open (register row 334)

Registered 2026-12-06 02:36 ET, before any of the 16 inputs was set against an outcome.
Family / claim `signal_bench_b4_20261206`. Script `scripts/edge_plan/signal_bench_b4.py`. Method: `docs/SIGNAL_BENCH_B2_PREREG_20261205.md`
section 4 (controls and split), unchanged.

## 1. Why this batch

The plan after row 332 named it: information the first three batches did not hold. Batch 1 was the calendar and the bigger picture, batch 2
the break bar and the path into it, batch 3 the user's weather / news / season ideas. Two things are left that a trader would look at before
taking a break: where price sits against **yesterday's value area** (the user reads the market by Market Profile), and what **bonds and the
euro** did before the cash open. Tick-level flow at the break, the third item on that plan, needs the tick store and is left for batch 5.

## 2. The trades

Batch 1's table: row 325's break trades on NQ, ES and RTY, 2016-09-09..2025-05-16; the test uses the 8,697 rule-true trades. No bar after
2025-05-16 and none of 2010-2016 is opened.

## 3. The 16 inputs (frozen)

"Turned to the side" = multiplied by +1 for a long, -1 for a short. px = the break bar's close; ADR = the session's 20-day average range.

**Yesterday's value area (9).** Value area high / low and POC of the prior session's 09:30-15:59 minutes by the app's own `computeProfile`
(each bar's volume spread over its range; RTY prices put on the 0.25 grid first so one tick is one bucket).

| Input | Definition |
|---|---|
| `p_vaS` | px against the middle of the value area, in value-area widths (capped at 2), turned to the side |
| `out_vaS` | 1 when px is beyond the value area on the trade's side (above the high for a long, below the low for a short) |
| `p_pocS` | px minus yesterday's POC, in ADR, turned to the side |
| `open_in_va` | 1 when the 09:30 open was inside yesterday's value area |
| `open_outS` | +1 when the open was outside value and the trade goes further away from value, -1 when it goes back toward value, 0 for an open inside |
| `va_width` | the value area's width in ADR |
| `poc_skew`, `poc_skewS` | where the POC sat in yesterday's cash range (-0.5 at the low, +0.5 at the high), plain and turned to the side |
| `va_migS` | yesterday's value-area middle minus the day before's, in ADR, turned to the side (value moving the trade's way) |

**Bond and currency moves (7).** 10-year note (ZN) and euro (6E) futures, hourly bars of `scripts/quant/panel.py`, roll-safe same-contract
points. "Night" = from the prior session's 16:00 ET to the last full hour known at 09:30 ET (it ends 09:00); "five days" = the five sessions
ending at that 16:00. Each is divided by its own spread over the prior 60 sessions (at least 20), so every value is known at 09:30. A reading
needs a bar no more than two hours old.

| Input | Definition |
|---|---|
| `zn_nightS`, `eur_nightS` | the night move, turned to the side (the note up = yields down) |
| `zn_abs`, `eur_abs` | the size of the night move either way |
| `zn_agree` | +1 when the note and the trade's own market moved the same way overnight, -1 when opposite |
| `zn_d5S`, `eur_d5S` | the five-day move, turned to the side |

## 4. The test (one, frozen)

Exactly batch 2's: pooled rule-true trades, 9 walk-forward blocks; side, market, side-by-market and the picker's 31 inputs taken out of the
outcome and of every input in each training set; row 327's ridge recipe; HIGH / LOW split at the training median inside each market-and-side
cell; statistic = mean outcome of HIGH minus LOW; one-sided p with days (then months) resampled whole.

Labels: **ADDS TO THE RULE** (gap above zero, p <= 0.05), **LEANS** (above zero, p > 0.05), **NOT SHOWN** (not above zero). The run stage
refuses a second run.

## 5. Described beside it (no verdicts)

The usual breakdowns, the sized-book figure, each group alone, weights, placebo; and fourteen direct readings fixed here: the break bar closes
beyond yesterday's value area on the trade's side; it closes inside value; the open was inside value; the open was outside value and the trade
goes further away / back toward value; value moved the trade's way; bonds moved the trade's way; a big bond move (1.5 spreads or more) with /
against the trade; the euro moved the trade's way; a big euro move with / against; bonds and the market moved the same way; a big bond move
either way. Flags are not joined after the run (batch 3's lesson).

## 6. Power and odds

The value-area inputs differ trade by trade (error of the gap near 11); the bond and euro inputs are the same all day (near 16). A true gap of
about 22 is found half the time and about 33 four times in five.

My odds before the run: ADDS about 1 in 10, LEANS about 1 in 2, NOT SHOWN about 2 in 5. This is the fourth batch-level test on these years;
luck alone passes at least one of four about 1 time in 5.

## 7. What each outcome means

- **ADDS:** a lead only. For break-trade filters the only clean data is forward trades, the held-back bars after 2025-05-16 or, for inputs
  never read there, 2010-2016; each needs the user's go.
- **LEANS / NOT SHOWN:** parked for the break trade. Batch 5 would take tick-level flow at the break.

Retire rule: a batch is not re-run with changed definitions on 2016-2025; the bench stops only on the user's word.

## 8. Limits known before the run

- The picker's inputs already hold px against yesterday's whole range and close (`p_pd`, `out_pd`, `p_pdc`) and the night's own move; the
  value-area inputs are judged on what they add beyond those, and the plain rule itself is "px in the half of yesterday's range on the
  trade's side".
- Yesterday's levels are taken from the session row before, as the picker's are; across a contract roll they carry the roll gap.
- The bond night ends at 09:00 ET, so it holds the first half hour after an 08:30 release.

## 9. Build checks, written 2026-12-06 02:38 ET before the run (look 970)

- Table: 11,592 pooled trades, 8,697 rule-true. Sessions with a value area: NQ 2,185 of 2,238, ES 2,183 of 2,238, RTY 1,987 of 2,047.
- Share of rule-true trades with a reading: value-area inputs 97.8% (`va_migS` 95.1%), bond night 96.8%, euro night 97.7%, five-day moves
  93.1% / 94.9%. A missing reading takes the training mean (batch 2's rule).
- Counts (rule-true trades): the break bar closes beyond yesterday's value on the trade's side 6,692, inside value 1,799; the open inside
  value 3,208, outside with the trade going further away 4,384, outside with the trade going back toward value 910; a big bond move with the
  trade 524, against 605; a big euro move with 678, against 470. The bond night and the euro night are linked +0.14.
- **Value areas against the app's own stored levels (NQ, `level_prices`, no outcome involved):** 556 dates in both; on the 528 whose
  prior-day high matches to the cent (the others sit on a different contract), VAH agrees within one tick on 99.8%, VAL and POC on 100%.
- Wrecked-bars checks: value area (the entry bar and every later bar of the session set to 9e9, yesterday's profile rebuilt alone, 120
  trades) largest change 0; bonds and euro (every hourly bar known after 09:30 of the date set to 9e9, 40 dates) largest change 0.
- One fix after registration, to the check only: its first pass rebuilt a profile for a thin session that the build skips, and stopped on the
  mismatch. No input definition changed; the table was written before the check and is the same.
