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

## 10. Result, 2026-12-06 02:40 ET (looks 971 the run, 972 audit)

Dollars a trade on one MNQ at ADR20 910.4. Period 2017-09..2025-05 for the test (7,730 rule-true NQ / ES / RTY break trades with a forecast),
2016-10..2025-05 for the direct readings (8,697). No bar after 2025-05-16 and none of 2010-2016 was opened.

### 10.1 The test: NOT SHOWN, and backwards

HIGH +3.25 (n 3,883) vs LOW +42.17 (n 3,847): **gap -38.91 [-62.35, -15.00], one-sided p 0.9958.** NQ -45.3, ES -20.4, RTY -50.8; inside longs
-30.0, inside shorts -49.4; halves -27.4 / -46.0; **2023-25 -45.5**; ahead in 2 of 8 years. Placebo: mean +6.9, largest +27.5 (all 20 above
the real gap).

Fourth batch-level test on these years, none passed (p 0.29, 0.088, 0.059, 0.996).

### 10.2 Groups alone (described)

| Group | Gap HIGH - LOW | 2023-25 | Years ahead |
|---|---|---|---|
| Yesterday's value area (9) | -8.16 [-30.92, +15.07] | -10.2 | 2 of 8 |
| Bond and currency moves (7) | -31.56 [-56.96, -6.45] | +0.6 | 3 of 8 |

### 10.3 Why backwards: audit (look 972)

A model that sorts trades the wrong way this firmly is as suspect as one that sorts them too well, so the build was re-checked before the
reading. No fault found: the value areas agree with the app's stored levels to the tick (section 9), both wrecked-bars checks are clean, and
the fitting code is batch 2's and 3's, unchanged.

What the numbers say instead:
- **No input carries a steady link.** Each input alone through the same walk-forward gives a gap between -27.0 and +10.4. The sign a link had
  in the training years was the wrong sign in the next block in 75 of 128 input-by-block cases (59%; a coin gives 50%).
- **The model said so itself.** It chose the heaviest penalty in 6 of 8 blocks, and its forecasts spread only 6 to 15 dollars a trade (29 in
  one block) against outcomes that spread about 490. HIGH against LOW was a split on almost nothing, and the little it held was stale.
- **Bond days changed character.** A big bond move before the open (1.5 spreads or more, either way) went with better break trades in
  2016-2019 and 2021-2022 (for example 2019: +122 against +10) and with worse ones in 2020, 2023 and 2025 (2023: -31 against +13). A model
  taught on the first kind bets the wrong way on the second.

Reading: these inputs do not sort break trades, and what link they show in one stretch does not last into the next. The backwards gap is not
offered as a finding to trade in reverse: reversing a failed forecast after the fact is a new, unregistered idea.

### 10.4 Direct readings (flagged trades against the rest; none stands)

| Reading | Flagged | The rest | Gap | 2023-25 flagged |
|---|---|---|---|---|
| Break bar closes beyond yesterday's value on the trade's side | +26.1 (n 6,692) | +21.9 | +4.2 [-20.4, +28.4] | -3.8 |
| Break bar closes inside yesterday's value | +30.3 (n 1,799) | +23.8 | +6.6 [-17.9, +31.8] | +28.8 |
| The open was inside yesterday's value | +25.3 (n 3,208) | +25.0 | +0.4 [-21.6, +23.5] | +15.0 |
| Open outside value, trade goes further away | +24.2 (n 4,384) | +26.1 | -1.9 [-26.1, +21.5] | -8.6 |
| Open outside value, trade goes back toward value | +47.0 (n 910) | +22.6 | +24.4 [-17.2, +66.8] | +17.5 |
| Value moved the trade's way | +23.8 (n 4,580) | +26.6 | -2.8 [-26.1, +20.7] | +10.6 |
| Bonds moved the trade's way before the open | +36.5 (n 3,937) | +15.7 | +20.8 [-4.4, +45.6] | +21.7 |
| A big bond move with the trade | +37.8 (n 524) | +24.3 | +13.5 [-38.2, +66.2] | -71.9 |
| A big bond move against the trade | +35.8 (n 605) | +24.3 | +11.5 [-52.6, +74.3] | -25.2 |
| The euro moved the trade's way | +25.8 (n 4,497) | +24.4 | +1.5 [-23.7, +26.7] | +4.3 |
| A big euro move with the trade | +41.6 (n 678) | +23.7 | +17.8 [-36.8, +73.6] | -34.5 |
| A big euro move against the trade | +16.1 (n 470) | +25.6 | -9.5 [-73.2, +56.1] | +22.7 |
| Bonds and the market moved the same way overnight | +26.7 (n 3,750) | +24.0 | +2.7 [-20.9, +26.3] | +9.4 |
| A big bond move either way | +36.7 (n 1,129) | +23.4 | +13.3 [-29.0, +57.2] | -50.9 |

"Bonds moved the trade's way" by year: +80, -38, +73, -8, -3, +27, +11, +54, -23, +152 (2016 to 2025): six of ten, no steady sign.
The Market Profile question (open in value or out of it; break out of value or inside it) makes no difference to this trade.

### 10.5 What follows

- Label NOT SHOWN: by section 7 these inputs are parked for the break trade. Nothing is frozen, logged or gated; Sim1 is unchanged.
- **The bench after four batches (67 inputs beyond the picker's 31): no batch passed.** The two things that leaned on clean data are still the
  near-half rule and speed into the break (row 332). The base break trade carries the money.
- Batch 5, if the bench goes on: tick-level flow at the break (needs the tick store; NQ first).
