# Second look at everything we closed: missed angles, hints and leads (2026-12-04)

The user (12-04, after row 277): "go back and review every test and model ... that you've shut down ... maybe there were some edge ...
or some hints or leads that we possibly missed ... give it a second look." Claude's own review. **Reading only: no data window was opened,
no look logged, nothing re-run.** Anything below that needs numbers re-computed is a proposal for a new prereg.

## 1. What was reviewed, and how
- All 276 register rows (`docs/IMPROVEMENT_REGISTER_20261104.md`): 185 closed (NOT SHOWN / PARKED / RETIRED / FAILED), 66 open or
  watching, 25 positive. Every closed row's result column was read; 62 flagged by a script for hint words (lead, thin, MDE, post hoc, p
  0.05-0.2, same sign, by family) were read in full.
- All ~1,617 recorded claims (`node scripts/record_claim.mjs --list`); the 60 closed claims with p <= 0.10 or lead / thin / MDE wording
  were read in full (most are the Aug-Nov setup-era work the register does not cover).
- Questions asked of each: was it closed on a real powered null, or on too little data? Did the sign repeat in a second window or market?
  Was it killed by cost or execution rather than by having no signal? Did a split (side, session, family) differ? Was the tool that judged
  it later found to be wrong?

## 2. Bottom line
Most closures hold up: the order book, the tell, the liquidity pull / vacuum family, VIX as a direction trigger, calendar / COT / carry /
spreads / trend, breakout follow-through and the setup-selection / on-off machinery were each closed on adequately powered nulls, often
twice. **Three threads were closed on "too small to tell" or "skill about the size of the cost", not on "nothing there"**, and one of them is
the most consistent direction evidence the program has ever produced. None is an edge yet; each has a specific, cheap next step.

## 3. Tier A: real signal, closed for a reason that can be worked on

> **Update 12-04 09:05 (row 278, look 836): A1 step 1 done, WEAK.** Entry speed is not the lever (gross skill flat from 2 s to 90 s); at the Lucid cost v2 ES Globex nets +$1.92 per MES trade (p 0.13), mostly from longs. A1 is closed as WEAK. A2 is the remaining Tier A lead.

> **Update 12-04 09:25 (row 279, look 837): A2 PASSED on 2013-12..2019-12 (never scored, vault on the user's go).** Pooled rank IC +0.042 (p 0.020), both markets positive; 2018-19 negative. Real but small (~0.02 ADR20/day); money is the next question (PROP-form prereg).

### A1. The stat models pick Globex direction better than chance, four times over (rows 218, 226-231, 237)
| Read | Window | Result vs random timing | Why closed |
|---|---|---|---|
| Stat edge model v1, discovery | 2017-12..2022-12 OOS | Globex trees beat same-direction random and flipped | net R at STRESS fills <= 0 |
| v1 SEEN (frozen tau) | 2022-12..2026-11 | Globex 628 trades +0.008 R; vs random p 0.059, vs flipped p 0.060 | "edge about the size of the cost" |
| D-GLX direction model, Gate A | explore 2023-09..2025-05 | +0.064 risk units (p 0.027), random-clock +0.113 (p 0.002); beats momentum | PASSED; then sealed |
| D-GLX, sealed Gate S | 2025-05..2026-06 | +0.068 (CI -0.04..+0.17), placebo p 0.097; halves +0.14 / +0.01 | NOT PASSED (same sign, not significant) |
| v2, ES Globex | 2019-12..2026-11 OOS | +0.033 R per trade vs hour-matched random (p 0.016), hour-cell IC +0.045 (p 0.001) | **PASS on skill; STRESS net -0.043 R, REALISTIC +0.002 R: "skill, not profit"** |
| v2 strongest 10% (ES) | same | skill vs random +0.048 (p 0.006) | STRESS net -0.029 R |

**What may have been missed: execution, not signal.** Every money verdict used the STRESS fill (entry 90 seconds after the bar close, with
trade-through; `docs/STAT_MODEL_ENGINE_PREREG_20261130.md` line 39). On ES the STRESS-to-REALISTIC gap (~0.045 R) is larger than the whole
skill (~0.033 R): **the model's edge is decided by how fast and how cheaply it gets in.** No test asked how much of the skill survives at
the delay a model that fires on its own could actually achieve, or with a resting limit entry. v1's own unblock text already names this
("cut cost per trade, e.g. REALISTIC fills / wider barriers / meta-labelling to fire less").
Also noted: the NQ v2 strongest-5% shape (+0.092 R at STRESS, halves +0.126 / +0.066) was development data, not a test; its forward arm
(row 228) reads only after **2 years**. D-GLX's sealed gain was mostly long calls (+0.140 vs -0.020): part of it may be the market's drift.
**Next step (proposed):** (1) a descriptive fill-sensitivity table on the already-read OOS trades (entry delay 0 / 15 / 30 / 90 s, market vs
limit at the decision price), which needs a look logged but opens no new window; (2) if the skill clears cost at a delay the live stack can
meet, a frozen forward SHADOW arm with live-speed entries, judged on a horizon shorter than 2 years (its own prereg).

### A2. The bigger-picture daily lean (row 238): positive every year, closed as underpowered
4-hour / multi-day inputs, next-day move. NQ (described first) +0.025 ADR20/day (p 0.038), IC +0.045 (p 0.015); ES (the test) +0.0145
(p 0.14), IC +0.034 (p 0.060), **positive in every year 2020-2026**, both halves, no decay, unchanged with a one-bar-later entry. Closed
as "below the DRY detection edge: NOT SHOWN, not absent". Its forward shadow (NQ + ES) started 12-02, judged at 4 years.
**What may have been missed:** the model is price-only (returns, VWAP distance, ranges, swing structure), so it can be walk-forward
trained from 2010 and scored on **2013-2019, which this model has never been scored on**: 2016-09..2019 so far served only as training
data for the 2020+ forecasts (never scored), and the 2010-16 vault is untouched. That is roughly 1,700 more days, enough for a real verdict
instead of waiting 4 years. Size if real: 0.025 ADR20 is ~15 NQ points/day at today's ~630-point ADR (~$30 per MNQ
before the $2 cost), traded as one position a day (fits PROP if the 18:00 re-entry holds; the user's Lucid rules unconfirmed).
**Next step (proposed):** one prereg, walk-forward from 2010 (train 2010-12, score 2013 onward, refit yearly), NQ + ES, scored
2013-2019; the vault years need the user's go (without them: train 2010-16 is not possible either, so the test shrinks to roughly
2017-2019 with a shorter training history).

### A3. The reversed regime switch (row 277): a weak null at the hinted size
Already reported 12-04: NQ gross +0.0076 ADR20 per event on the never-read window (the hint was +0.008) but power 0.20; ES did not repeat
the cell pattern. Open options: sealed-year prereg, or forward shadow; closed unless the user revives.

## 4. Positives already in forward (not shut down; easy to forget)
- **Swing10 tight-wall fade filter** (rows 117-119): the only setup filter that passed a confound control (stratified +$15.25 / trade,
  CI 5.87..24.03, day-block p 0.003; not inside-range, level proximity or clock). Silent forward tag since 11-16: 14 days, 595 fires;
  checkpoints at 40 and 100 days.
- **ODTE_ORB only in EXPANSION** (row 211): passed its SEALED confirmation (+$65 / trade on 40 vs -$41 on 48, both sides, both halves);
  on Sim1 as a frozen forward test (blind stream: counts only until its read).
- **Size, confirmed several times:** T5A 2-hour forecast (rows 233, 267), VIX1D / VIX next-day range (row 163), VX rising -> bigger next hour
  (p 0.011), low dealer gamma -> bigger ranges (explained by VIX). Real, on the phone, but size alone has not paid without options
  (brackets, stops, targets, filters all null: rows 170, 171, 241).
- Open-noise-band breakout held to the close (row 139, forward tracker), grind-up (rows 221 / 225 / 247: explore +0.23 U and sealed +0.20 U
  but the 2016-22 history only +0.05: looks like the 2023-26 market; forward shadow decides).

## 5. Hints reviewed and left closed (why)
- Capitulation exit on level fades (row 30, A10.3): passed on replication (+$67 / row, p 0.007) but a matched static target did the same
  (H - T +$0.5): the gain is where the target sits, not the capitulation; level fades are secondary (user, 11-18). Worth one line in the
  level-fade target review if that ever reopens.
- Capitulation speed (row 44): explore +10.4 pt, sealed +7.9 (p 0.077), second half flat: an exit signal; needs ~210 sessions forward.
- MSM H60 (+$7.68 / trade, p 0.046) failed the halves rule (-1.86 / +15.60, top-5 days 78%): watch-only log continues.
- Pre-FOMC (+0.153 modern, -0.09 vault): the published effect faded after 2015, as the literature says. Pre-holiday +0.11 sigma (n 48): too
  few events for a test.
- Trade-flow cue (p 0.049, short of the 97.5% bar), depth-held low (+0.16 U, CI wide), value fade V2 exits (raw p 0.037, Holm 0.22),
  delta-absorption shorts (+$13 on 15 forward trades): each one window, no repeat; nothing new to test them on cheaply.
- Volatility-managed long ES (row 273): cuts drawdowns in both periods but not Sharpe; useful as a risk rule only if a long-hold
  strategy is ever run.

## 6. Systematic angles checked across all tests
1. **Cost is fixed in points, edges scale with volatility.** NQ's ADR20 is ~630 points now vs ~200-300 in most test years, so the Lucid
   cost (1 point) is ~0.0016 ADR20 today vs 0.003-0.005 then. This rescues nothing whose GROSS was <= 0 (most closures), but it matters for
   the "gross small-positive, net ~0" results: A1 (whose money verdict used today's ADR for cost, so its problem is the fill delay),
   rows 276/277, row 269 (+0.32 pt net / trade). Tests are reported in ADR units, so none was wrongly priced; the point is that small
   edges are cheaper to trade in today's market than in the years they were measured.
2. **Execution delay** (A1): the one place a verdict hinged on a fill assumption rather than on the signal.
3. **The long-side tilt.** Long calls carried D-GLX, grind-up, the COT NQ overnight form and several setup families. That is mostly the
   market's upward drift, which a long-only overnight hold captures directly (the shelved option 2).
4. **Underpowered vs powered nulls.** "Not shown" with an MDE above ~0.015 ADR20 is not evidence of absence: rows 17, 52-53, 144-145, 206,
   232, 238, 241, 250, 277. Everything else closed was powered.
5. **Tools later found wrong.** The 11-23 simulator fix (market entries treated as limits) was re-checked for the market-mechanics candidates
   (row 138, still null); the 11-12 lookahead fixes lowered results (rows 77, 79, 107), never raised them; the kit's rotation placebo default
   (12-03) errs toward false PASSES, not false nulls. No closure found that a known bug could have caused.

## 7. Correction
The `coreFadeTargets` forward log (74 of 60) was reported 12-03 as "read may be due". It was already read on 12-02 (row 114 A, look 782:
NOT SHOWN, final minus as-traded -$13.31 / trade). Nothing is due there.

## 8. Recommended order (each needs the user's go; none changes Sim1)
1. A1 step 1: the fill-sensitivity table on the stat models' already-read Globex trades (cheap; decides whether A1 is alive).
2. A2: the 2013-2019 walk-forward test of the daily lean (needs the vault go for 2010-16 as training).
3. Leave A3, the forward positives (section 4) and section 5 as they are.
