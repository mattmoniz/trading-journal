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
