# The old 1.5x target extender on the two proven trades: plan written before any result (register row 348)

Written 2026-12-06, after 12:29 ET. Family `target_extender_20261206`. Script `scripts/edge_plan/target_extender.py`.

User, 2026-12-06, after seeing the two trades' stops and targets: "My other thought was if we could apply the old t1.5 target extender
if the trade picks up momentum".

## 1. The old extender, as the code has it

`server/services/widerTargetWalker.js` (level fades, 2026-08): when a trade reached its first target FAST (within 4 one-minute bars),
it was not banked there. The target moved out to 1.5 times the first target's distance from the entry, and the ORIGINAL stop stayed
where it was. A later gate (2026-08-24) used buying / selling pressure on the bar that touched the target.

## 2. Question

Does that rule add money to the strong open and to break and run? Both cap their winners: the strong open at 0.25 of ADR20 (1 to 1),
break and run at one range distance D (1 to 4). A trade that reaches its target fast is the user's "picks up momentum".

## 3. The rule here (frozen)

For every trade of the two saved NQ books that reached its target (the books row 337 read, 2016-11-18..2025-05-16):

- **Momentum = pace to the target.** Pace = the target's distance as a share of ADR20, divided by the minutes from the entry bar to the
  bar that touched the target. FAST = pace at or above the median pace of that trade's own previous 60 target touches (at least 20
  needed; earlier touches are left unclassified). This is the old "within 4 bars" translated to trades whose targets are several times
  further away; the cut comes from the trade's own recent past, never from the whole sample (hr-003).
- **Extension (the old shape):** on a FAST touch the trade is not closed. New target = 1.5 x the first target's distance from the
  entry (break and run: on the tick grid, away from the entry). The original stop stays. The trade's own time exit stays (11:59 for
  the strong open, the 15:59 close for break and run). Fills as in the books: the barrier, or the bar's open when it opened beyond it;
  stop and extended target inside one bar = the stop. If the touching bar itself reaches the extended target, it is filled there.
- **What is measured:** the extension leg = the final exit minus the price that would have been banked at the first target, with the
  trade, as a share of ADR20, in dollars on one MNQ at ADR20 910.4. No extra cost (it is the same trade). Above zero = extending paid.

## 4. Data

`opening_half_hour_vault.frame('NQ', 'calib')` minute bars (refuses the held-back year) and the two saved books. Nothing after
2025-05-16 and no 2010-2016 file is opened. This is the window both trades were chosen on.

## 5. Tests (one EXPLORE look, ledger tests = 2)

Two counted tests: the mean extension leg of FAST touches is above zero, one-sided, house p (`p_one`: the larger of the day-block and
month-block bootstrap), for (1) the strong open and (2) break and run. Holm across the two.

- **PASS:** Holm p < 0.05, both halves of the window above zero, 2023-01..2025-05 above zero.
- **LEAN:** raw p < 0.05 and both halves above zero, but not a pass.
- **NOT SHOWN:** anything else.

Reported, not gating: all touches and slow touches (does speed matter at all); how extended trades end (extended target / stop / time);
what the rule adds per trade over ALL trades of the book; the pressure split on the touching bar (ask minus bid volume with the trade,
against its own previous 60); a floor form (cv-035: from the bar after the touch the stop sits at the entry, realistic fills); "no
cap" (no extended target, original stop, to the time exit); by year; without the best 20; worst leg.

## 6. Power and odds, said before the read

On file: 374 strong-open trades and 626 break trades reached the target, so about 175 and 300 FAST touches. The extension risks a
lot to gain a little: the strong open gains 228 dollars at the extended target and gives back 910 if it falls to the stop; break and
run gains about 420 and gives back about 1,055 (typical D). Ignoring time exits, the extended target must be reached about 80% of
the time (strong open) and 71% (break and run) just to break even. With those shapes the standard error is near 35 to 40 dollars an
extended trade, so the test finds an effect 4 times in 5 only at about +100 dollars an extended trade. Real counts go in section 8.

Earlier exit work, for scale: the exit audit of 2026-10-25 (breakeven stop, T1-floor runner, step trail: none passed under realistic
fills), the landmark study of 2026-11-26 (0 of 14 exit rules), and row 300 (holding the strong open into the afternoon: not shown).
On the other side: long-held trades were the winners, and every early exit tested on the grind-up was worse than holding. The break
trade's history has had 80 sorting inputs and three extra trades tried (rows 327-335, 345, 346); this is the first test of its exit.

My odds: strong open passes about 1 in 8; break and run about 1 in 6; a lean on at least one about 1 in 4; nothing about 3 in 5.
A pass here is on the window the trades were chosen on: a lead that met its bar, to be confirmed on bars it has not seen.

## 7. What each outcome means (next-step tree)

- **PASS:** put to the user: one look at 2011-2016 with this exact rule (their explicit go; power stated first), or a tagged, hidden
  column on the trade's paper log. Sim1's exit changes only after one of those holds, on the user's go.
- **LEAN:** recorded with its size; the paper log tag only on the user's go.
- **NOT SHOWN:** parked (co-025) with the autopsy: which part failed (reaching 1.5x too rarely, or the give-back too large) and by how
  much. No other multiplier and no other pace cut on these years.

## 8. Amendment log

- 2026-12-06, before the run, counts-only step (`probe`; no extension leg walked). Self-test 13 of 13 on made-up bars (each fill rule
  by hand, the short mirror, FAST uses only earlier touches, and a driftless tick walk on which the extender earns nothing: +1.16
  ticks on 1,974 made-up trades, -0.10 and +0.34 on two more runs of about 8,000). Strong open: 926 trades, 374 reached the target (to
  2022 262, 2023-25 112); the rebuilt outcome equals the saved book on 926 of 926. Break and run: 4,007 trades, 615 reached the target
  (441 / 174); the touching bar reaches the target on 615 of 615. About 177 and 297 FAST touches after the first 20 of each are left
  unclassified. Power and odds of section 6 unchanged.

## 9. Result (look 991, 2026-12-06 after 12:54 ET; `scratch/edge_plan/target_extender/result.json`, `run.log`, `touches_*.parquet`)

By the frozen rule: **break and run PASS** (Holm p 0.018); **strong open NOT SHOWN** (Holm p 0.240). The pass is on the window the
trade was chosen on: a lead that met its bar, not a confirmed change.

Dollars an extended trade on one MNQ at ADR20 910.4 (the extension leg: final exit minus the price banked at the first target):

| | Touches | $ an extended trade (90% band) | p | First half / second half | 2023-25 | Ends: 1.5x target / stop / time |
|---|---|---|---|---|---|---|
| **Break and run, FAST (counted)** | 281 | +82.5 (+26 to +136) | 0.009 | +77 / +87 | +81 | 62% / 15% / 23% |
| Break and run, slow | 314 | +49.2 (+13 to +84) | 0.018 | +28 / +68 | +71 | 37% / 5% / 58% |
| Break and run, every touch | 615 | +64.8 (+33 to +96) | 0.001 | +52 / +77 | +76 | |
| **Strong open, FAST (counted)** | 177 | +19.9 (-28 to +66) | 0.240 | +41 / +6 | +27 | 73% / 9% / 18% |
| Strong open, slow | 177 | +39.5 (+10 to +67) | 0.015 | +18 / +58 | +81 | 44% / 0% / 56% |
| Strong open, every touch | 374 | +29.8 (+2 to +56) | 0.037 | +29 / +30 | +51 | |

- **Break and run.** 69% of FAST extension legs end above the banked price (average gain 399, average loss 623). 7 of 9 years
  (2020 -76, 2025 -216 on 8 trades); longs +98 (95), shorts +75 (186); without the best 20 legs +27; best 5 legs are 23% of the total;
  worst leg -2,069 (a trade that had its target and fell back to its stop). Minutes to the target: fast 39, slow 186 (medians).
- **Momentum is not what carries it.** Slow touches pay too (+49, p 0.018). Extending EVERY touch adds more over the whole book
  (+9.95 a trade against +5.79 for fast only) because it acts on twice as many trades.
- **What it does to the book (described, not in the plan):** break and run +24.66 -> +30.44 a trade with fast only, +34.60 with every
  touch; reward per unit of swing a year 1.04 -> 1.18 / 1.28 (2023-25: 0.71 -> 0.88 / 1.05); spread a session 714 -> 778 / 813;
  deepest drawdown on the history 9,784 -> 11,776 / 11,405. More money and a better ratio, with deeper dips.
- **Strong open.** FAST adds nothing that can be told from zero, and the second half is +6. Slow touches did better than fast ones,
  the reverse of the idea. Every touch: +29.8 (p 0.037, described), +48.30 -> +60.34 a trade; not a counted test.
- **Pressure on the touching bar (the old extender's later gate; described, not counted):** break and run with pressure +102.0
  (293, p under 0.001, both halves, 8 of 9 years, without the best 20 +60) against +29.0 without (302, p 0.17); strong open +52.9
  (163, p 0.011) against +9.9. Same direction as the 2026-08 finding (pressure, not speed). A split inside a lead.
- **Floor form** (stop to the entry from the bar after the touch), FAST: break and run +85.7 (p 0.006; ends 61% / 20% / 19%); strong
  open +16.2 (p 0.24). About the same as keeping the original stop. **No cap**, FAST: break and run +101.8 (p 0.026) but -54 without
  the best 20 legs: a few very large days carry it.
- **Audit.** 374 of 374 and 615 of 615 extension legs equal a rewrite written from this document; every level and every FAST flag
  recomputes. Harsher fills (the extended target must trade one tick through; one more tick on every stop exit): break and run FAST
  +75.5, every touch +61.5. No extended target was filled on the touching bar itself for break and run (3 for the strong open).
  The driftless walk earns nothing under the same code.

Limits. The window is the one the break trade was chosen on, though the extender's own numbers (1.5x, the pace cut) were fixed
before the run. The rule that passed is FAST; "every touch" and "pressure" look better and were not counted. Deeper drawdowns matter
inside a small loss limit.

Next (section 7, PASS for break and run): put to the user.
1. One look at 2010-2016 with this exact rule (their explicit go). On about 215 FAST touches there: if the true effect is what was seen
   (+82) it is confirmed about 7 times in 10; if half of it, about 3 in 10. Every touch (about 455): about 9 in 10 and 4 in 10.
   My odds that FAST holds: about even.
2. Or a hidden tag on the paper log (about 9 touches by 2027-01-18: far too few to judge; years to a read).
3. Sim1's exit is unchanged until one of those holds and the user says go.
Strong open: NOT SHOWN, parked (co-025); no other multiplier and no other pace cut on these years.
