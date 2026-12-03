# After a high-Brk break, does a drift reading pick the breaks that follow through? Prereg FROZEN (2026-12-03 16:56 ET)

Family `brk_follow_20261203`, register row 270. Row 269 (look 823) found that after a Brk >= 95% reading, a stop entry at the broken edge is a
coin flip on follow-through (NQ +0.32 pts net, half end back inside). The user pasted Gemini's direction ideas (first-passage drift, order-flow
imbalance / VPIN, micro-price, Hawkes) and asked whether they would help when seen through the break-chance lens; Claude proposed testing them on
the row 269 trades; the user: "Go on the follow through". Runner `scripts/edge_plan/brk_follow.py`, selftest 4/4
(`scratch/edge_plan/brk_follow_selftest.log`). Gemini paused: the critique is Claude's own (section 6).

## 1. Question
Which side breaks is already mostly known (the nearer edge goes first 86% RTH / 91% Globex, row 249). The open question is whether the break
CARRIES ON. Does a drift reading taken before the Brk reading separate the breaks that run from the ones that fail?

## 2. Data and definitions (fixed)
- Trades = row 269's frozen list `scratch/edge_plan/brk_run_trades_{NQ,ES}.parquet` (sha256/16 NQ da3b8b1aa0dac6db, ES dad09c4d5a88584a):
  5,777 NQ / 5,508 ES trades, 2021-2026 without the sealed year; c = net points in the break direction / ADR20 (~60-min hold, slippage +
  commission). This look reads those c values again (row 269 read them for the all-trades mean only).
- Drift readings from 1-minute bars that CLOSED by the Brk reading (bar start <= decision - 1 min, cv-118), signed by the break side s:
  D1 order flow (Gemini's OFI / VPIN sign): s x (ask volume - bid volume) / volume over the 30 bars before the reading. Sierra's at-ask / at-bid
  split; bid + ask = volume on every bar 2020-2026 (checked).
  D2 first-passage drift (Gemini's mu / sigma): s x (60-min price change) / (sd of 1-min changes x sqrt(60)).
  A window must sit inside one contract and have >= 20 (D1) / >= 40 (D2) bars.
- Not testable here: micro-price, book depth, Hawkes on the book (only ~100 days of depth; already NOT SHOWN for direction in rows 92 / 130 / 255).

## 3. Counts (outcome-blind: readings and break side only; `scratch/edge_plan/brk_follow_counts.json`)
NQ: D1 on all 5,777 trades, D2 on 5,692; the reading points WITH the break on 86% (D1) and 92% (D2) of trades; Spearman D1 vs D2 0.39. ES: 83% /
90%, 0.36. Change after the counts, before any look: the first draft compared aligned vs opposed SIGN; with 86-92% aligned that split cannot
separate anything (the aligned group is nearly all trades). The test is now on STRENGTH.

## 4. Tests (ONE look; Holm m = 2 on NQ; one-sided)
- Each trade is put in the bottom / middle / top third of its reading by cutoffs from EARLIER trades only (>= 300 earlier readings; the first
  300 are not scored), as a live rule would have to.
- diff = mean c of the TOP third (strongest drift with the break) - mean c of the BOTTOM third; stationary bootstrap over the scored trades in
  time order.
- PASS per reading: Holm p <= 0.05 AND NQ top-third mean c >= 0.010 ADR20 (~3-4 NQ pts net per trade, i.e. tradable on its own) AND ES diff > 0.
- Power (selftest, 5,500 synthetic trades): a planted effect with the top third at ~+0.013 ADR20 passes 0.89; false pass at zero 0.00 / 100.
- Reported, never gating: the sign split; thirds by RTH / Globex / 10:00-11:59; top-third points and win rate; by year; D1-D2 correlation.

## 5. Next-step tree
- PASS: a display line beside Brk on the phone ("drift with the break: strong / weak; historically N pts net"), from the result file (hr-019);
  a forward SHADOW count; no Sim1 orders without the user's go and the trade-prevention review (hr-073).
- NOT SHOWN: Gemini's drift formulas add nothing to follow-through even in the break-chance lens; that is the second null on "does a high-Brk
  break carry on" (row 269 was the first). PARKED, or RETIRED if co-025's MDE condition is met (reported).

## 6. Claude's own critique
1. Momentum before a break is mostly WHY the break happens (86-92% aligned), so the readings partly measure "how hard price hit the edge". That is
   the honest version of the question, not a flaw: does hitting harder mean carrying further?
2. The user distrusts ROC for direction (11-24). D2 is a momentum reading by construction (Gemini's mu / sigma); it is tested because the user
   asked for Gemini's formulas, not as a new ROC idea, and it only ranks breaks that already happened.
3. Sierra's at-ask / at-bid split on 1-minute bars is the tape's version of OFI; the book-based OFI (Cont-Kukanov-Stoikov) needs depth data this
   test does not have. Row 130 tested that version on ~87 days.
4. Two readings, Holm m = 2; the thirds use only earlier cutoffs, so no future distribution leaks in.

## 7. Change log
- 16:56 ET (commit f784ae7f; first typed as 16:57): FROZEN on the user's "Go on the follow through" after the 4/4 selftest, the outcome-blind counts (which changed the sign split to
  strength thirds) and a smoke test of the result code on fake data. No outcome read before the freeze.

## 8. Result (post-freeze; nothing above was changed except the freeze time typo, 16:57 -> 16:56 per `date` / the commit)
- Look 824, `scratch/edge_plan/brk_follow.json`. NOT SHOWN: 0 of 2 pass (Holm 1.0 both: both point the wrong way or nowhere).
- D1 order flow, NQ (3,661 scored): top third -0.0047 ADR20 (-1.7 pts, 43.9% winners), middle +0.0016, bottom +0.0066 (+1.7 pts); diff -0.011.
  This is composition, not a reversal: the top third is 94% Globex (thin overnight volume gives big imbalance shares), and Globex breaks follow
  through worse than RTH ones. Inside RTH: top +0.0088 vs bottom +0.0099; inside Globex: -0.0056 vs -0.0063. No difference within either part.
  ES diff -0.0025.
- D2 first-passage drift, NQ (3,544 scored): top -0.0008, middle +0.0026, bottom +0.0018; diff -0.0027. ES +0.0034 (all thirds negative).
- Sign split (reported): NQ D1 aligned +0.0011 vs opposed +0.0023 (813 opposed); D2 aligned +0.0027 vs opposed -0.0173 (397 opposed).
- Lead only: D2's top third inside NQ RTH +0.0097 ADR20 (+3.2 pts net, 50.2% winners, n 636) vs bottom +0.0007; ES RTH top -0.0081 vs bottom
  -0.0126 (same order, still a loss). Under the floor, post-hoc split, ES does not pay: not a finding.
- Plain terms: how hard price was pushing (order flow or price drift) before a high Brk tells you nothing about whether the break carries on.
  Gemini's drift formulas add nothing here either. PARKED; second null on "does a high-Brk break carry on" (row 269 first). Row 269's MDE
  (~0.006 ADR20) meets co-025; this test's (~0.014 D1 / ~0.017 D2) is borderline, so retirement is left to the user.
