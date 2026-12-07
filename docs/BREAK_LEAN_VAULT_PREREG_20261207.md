# Row 375: the 'with the break' lean on the 2010-2016 history (ONE look)

Registered 2026-12-07 17:00 ET, before any 2010-2016 bar is loaded. Family / claim `break_lean_vault_20261207`. Script `scripts/edge_plan/break_lean_vault.py`.

## 1. The user's go

2026-12-07 15:12 ET, after being told the odds (pooled, the look can see about $19 a trade or more; a clear pass about 1 in 4; the likeliest result positive but not clear): **"Do the look"**. The go covers this one look only.

## 2. What is tested

Three described leans from 2016-09-09..2025-05-16 (NQ). In each one, the fade of a tested edge lost, and the **same entry taken the other way** (with the break) made money. None was a counted test:

| Arm | Source | The entry | 2016-25, one micro at ADR 910.4 after costs |
|---|---|---|---|
| A1 | row 366 (`edge_retest.py`) | a tested known edge (5-day value, yesterday's value, overnight range, first-hour range), the 4th test on | +$19.85 on 1,207 |
| A2 | row 83 (`edge_balance.py`) | a later test after the other edge of the same range was tested and held that day | +$24.94 on 868 |
| A3 | row 369 (`single_print.py`) | a test of the far side of the range beside a same-day single print (P2x) | +$21.04 on 1,484 |

The entry, stop, target and costs are exactly those scripts' own: first passage 0.15 of ADR20 each way from the open of the bar after the reclaim, same bar = against, else the 15:59 open (A1, A2) / that trade date's clock exit (A3). The code is imported, not rewritten (hr-022). Population rules, the edges, the single-print strip and the test numbering are unchanged.

**POOLED (the one counted test):** A1, A2 and A3 together, one entry bar and side counted once (A1 keeps a shared entry, then A2, then A3).

## 3. Windows

- Check: 2016-09-09..2025-05-16 (already read by rows 366 / 83 / 369). Logs a 0-test look. The vault stage refuses to run unless the check passed on the exact same file (hash, cv-111).
- Vault: 2010-03-11..2016-09-08, `screen_lib.load(vault=True)`, thin-front days dropped as everywhere. Halves split at 2013-06-01. The look is logged before a vault bar is loaded.
- Nothing after 2025-05-16 is read.

## 4. Verdict (frozen)

On the pooled with-break trade, net of today's cost (1.5 points against ADR 910.4, the source rows' basis), one-sided, the larger of the day-block and month-block bootstrap p (`screen_lib.summary`, as the source rows used):

- **HELD ON 2010-2016**: mean > 0 AND p <= 0.05 AND both halves > 0.
- **POSITIVE, NOT CLEAR**: mean > 0 otherwise.
- **NOT SHOWN**: mean <= 0.

Described, no verdict: each arm, the eras 2010-11 / 2012-13 / 2014-16, cash vs Globex entries, long vs short, year by year, the fade itself, the result at that era's own cost (6 ticks against that day's ADR20; costs then were a far larger share of the range), and `validate.stationary_boot_p` on daily sums as a cross-check.

## 5. Power and odds (stated before the look)

The check stage writes the pooled 2016-25 figure and the vault's standard error (scaled by calendar length) to `scratch/edge_plan/break_lean_vault/check.json`. Section 7 adds them before the spend.

## 6. What follows

- HELD: the lean becomes a candidate. Its next check is data it was not found on (a log-only paper line, judged forward). No Sim1 change without the user.
- POSITIVE, NOT CLEAR: the lean stays a lean; a forward paper line is the only further check (2010-2016 is spent).
- NOT SHOWN: parked. A first powered null for the pooled with-break lean if the look could see the 2016-25 size.
- In every case: the 2010-2016 history is spent for these three families' with-break trades (tpo_value_edge_20261207, single_print_20261207). No re-cut of the arms on any window.

## 7. Distinctions

- This is not a break-and-run variant (row 358's break trade spent its 2010-2016 look on 2026-12-05). These entries come after the edge was poked and **reclaimed**, so price is back inside. The trade bets that the defence fails next. Break and run enters on the first clean break of a range.
- A1 and A2 overlap: every A2 entry is a later test, and many are 4th tests. The pooled test counts each entry bar and side once.

## 8. Check stage result and power (look 1034, 0 tests, 2026-12-07 by 17:02, BEFORE the vault)

- The vault code path rebuilt all three saved sets row for row: A1 1,207 (+$19.85), A2 868 (+$24.94), A3 1,484 (+$21.04), all identical. Second method: 34,750 results rebuilt, 0 mismatches.
- Pooled on 2016-25 (one entry once): 3,328 trades on 1,201 days, **+$18.77** a trade (90% +9.13 to +28.42), p 0.004, halves +12.62 / +24.63. Eras +28.15 / +5.61 / +24.87; 2020 the one losing year (-29.61). Longs +33.60, shorts +7.55; cash hours +20.29, Globex +5.25 (338).
- **At the cost as it was then** (6 ticks against that day's ADR20): -$2.53 pooled on 2016-25. The lean pays only when the cost is small against the day's range, as it is today. In 2010-2016 the range was much smaller, so the cost then will look far worse. That figure is described, not judged.
- Power on the vault (standard error scaled by calendar length, about $6.79): the look sees about $17 a trade or more 80% of the time. If the 2016-25 size is real, the chance of p <= 0.05 is about 87 in 100; if half that size, about 40 in 100. The halves rule makes HELD a little less likely than these figures. (Earlier today the odds were given to the user as "a clear pass about 1 in 4", which allowed for leads shrinking on fresh years.)

## 9. Review J235 (Gemini Hydrogen High, 17:04): SAFE TO SPEND, no required fixes

Audited by Claude. Known difference noted before the look: `TV.bucket_for` floors a TPO price row at 1 tick, so when ADR20 was under 125 ticks (parts of 2010-14) the profile rows were slightly coarser than 0.4% of ADR20 (affects A1 / A2's 5-day and yesterday's value edges only). Optional points taken in the write-up, not in the code (an edit would void the check hash): the cost-then figure is reported beside the headline. A crash inside `build` stops before any outcome is printed and reuses the same look.

## 10. RESULT (look 1035, run 2026-12-07 17:05; user go "Do the look" 15:12): POSITIVE, NOT CLEAR

Second method: 23,096 results rebuilt, 0 mismatches. Pooling recounted by a set walk, identical.

| 2010-03..2016-09, one micro at ADR 910.4, today's cost | Trades | With the break | Fade |
|---|---|---|---|
| **Pooled** | 2,014 on 826 days | **+$10.48** (90% -1.97 to +23.10), p 0.087 | |
| Halves (to / from 2013-06-01) | | +17.88 / +4.63 | |
| 2010-11 / 2012-13 / 2014-16 | 480 / 569 / 965 | +20.02 / +16.99 / +1.90 | -26.02 / -22.99 / -8.46 |
| A1 row 366, 4th test on | 640 | +21.90 | -27.90 |
| A2 row 83, after the other edge held | 589 | +12.68 | -18.68 |
| A3 row 369, far side beside a single print | 902 | +4.07 | -10.67 |
| Cash hours / Globex | 1,848 / 166 | +11.10 / +3.65 | |
| Short / long | 1,102 / 912 | +10.52 / +10.43 | |

By year: 2010 +11, 2011 +25, 2012 +29, 2013 +6, 2014 -3, 2015 +10, 2016 -1. With the break won 51.5 in 100 (lost 46.6).

**At the cost as it was then: -$63.81 a trade.** The range was small against a 6-tick cost, so this was never a money trade in those years.

Reading: on years never opened for these trades, the same direction showed up again: the fade of a repeatedly tested edge lost, and going with the break made money. It was about half the 2016-25 size, not clear at p 0.05, and faded through 2014-16. Strongest for the 4th-test-on arm (A1), weakest for the single-print arm (A3). Per section 6: it stays a lean. 2010-2016 is now spent for these with-break trades; the only further check is a log-only forward paper line, on the user's go.

## 11. The forward check (register row 376; the user 2026-12-07: "Yes, set it up"), fixed before any forward entry exists

- **It replaces** row 367's single forward read (`docs/TPO_VALUE_EDGE_PREREG_20261207.md` 13.4: the 4th-test-on alone at 670 on-time tests, about 4.8 years). Nothing had been scored: the log held 3 rows, all of 2026-12-07 and all late. Row 367's 13.4 read is withdrawn; this read covers it (A1 is one of its arms) and is the only scored forward read of these trades.
- **Entries** from trade date 2026-12-08 on (`scripts/edge_plan/break_lean_forward.py`): A1 = logged TEST rows, number 4 or more; A2 = logged TEST rows, number 2 or more, when a test of the other side of the same edge was reclaimed earlier that day (a late row counts for that condition, since lateness does not change what happened); both on time (`late_min` at most 3), on days with state OK, at least 300 cash bars and no rebuild mismatch. A3 = row 369's P2x entries rebuilt from the nightly stitched minutes with single_print's own functions (not logged live: their timing is not tested). The trade = the entry bar's open WITH the break, first passage 0.15 of ADR20 each way, cost FB.COST_NOW. One entry bar and side once (A1, A2, A3).
- **Counts only** until the read: the research board item (row 376) shows the logged part (A1 + A2) against 520 (about 56 in 100 of the pool in 2016-25); `break_lean_forward.py counts` gives the whole pool at Saturday reviews. No outcome is computed before the read.
- **ONE read at 930 pooled entries** (about 2.4 years at about 1.5 a day, the 2016-25 pace): family `break_lean_forward_20261207`, a FORWARD look logged first, tests 1. Power: 930 entries find the 2016-25 size (+$18.77) 80% of the time at one-sided 0.10 (per-trade spread about $270), before allowing for same-day clustering; at the 2010-16 size (+$10.48) the chance is about 46 in 100.
- **Verdict:** HELD FORWARD = mean after costs > 0, one-sided p (day- and month-block, the larger) at most 0.10, both halves > 0. NOT SHOWN otherwise. Described: each arm, the fade of the same entries, cash vs Globex.
- **Next steps:** HELD -> a Sim1 candidate (the user's go). NOT SHOWN -> the lean is dropped; a second pre-registered null is not needed to stop watching (it is a lean, not a retired idea). **Before the read**, whether to give it a Sim1 slot on the strength of the two history periods is the user's call (raised for the Saturday roster review, 2026-12-12). Switch off: `EDGE_TEST_WATCH.enabled = false` + a flat restart stops A1 / A2.
- **Failure autopsy, checked at each Saturday review without outcomes:** entries a day far from about 1.5 (logged part about 0.85); late or bad-day rows; rebuild mismatches on edge_test_days; the stitched file not advancing (A3 cannot be rebuilt).
