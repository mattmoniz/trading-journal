# Box break by LOCATION: vetted level, prior pivot or nowhere (register row 456)

Written 2026-12-11 about 08:48 ET (the first stamp, 08:52, was typed before `date` was run; corrected from `date` at 08:52), before any outcome was split by location. Family `box_break_location_20261211`.

## Why

The user, about row 453: "only 40-43% follow through ... but are you checking it against vetted market levels, or in the middle of nowhere? or against prior pivots?"
Row 453 had only one crude flag, LEVEL (prior-day RTH high/low/close, plus overnight high/low and the RTH open in RTH). Its follow-through (FT) logit coefficient
was near zero (z -1.5 / -0.8 RTH, -0.8 / -1.3 GLX). That flag pooled every kind of level and never said whether the break went THROUGH the level or AWAY from it.
That is the missing piece.

Note on the 40-43% figure: the FT label targets +H (box height) from the entry. Its stop is the box middle, about 0.75 H away. Break-even before costs is therefore about 43%,
not 50%. "Coin flip" was the wrong frame. The money is judged by the trades below, not by the FT rate.

## Population (unchanged from row 453 v2; nothing is rebuilt)

The stored break rows are `scratch/tape_state/back_break/{discover,confirm}_v2_breaks.parquet`:
- DISCOVER: NQ 2023-03..2026-12, 6,900 breaks.
- CONFIRM: NQ 2016-09..2022-12, 11,489 breaks.

The same box, break, FT label and trades are used.

## Levels (causal: known before the box window started, unless stated)

A new tick pass computes per-day minute o/h/l/c/v and price x size per minute. The RTH profile uses `audit_value_area.compute_profile` (the JS `computeProfile` port, volume
spread over the high-low ticks, hr-021/hr-022).

| Family | Levels | When available |
|---|---|---|
| EXTREME | PD_H, PD_L (prior RTH); PW_H, PW_L (prior week, all hours); ON_H, ON_L (today 18:00-09:29); IB_H, IB_L (09:30-10:29) | ON only in RTH; IB only for boxes that start at or after 10:30 |
| VALUE | PD_VAH, PD_VAL, PD_POC (prior RTH profile); PW_VAH, PW_VAL, PW_POC (prior week profile, all hours) | always |
| REF | PD_C (prior RTH close), D_OPEN (18:00 open), W_OPEN (the week's first session open), RTH_OPEN, VWAP_S (session VWAP), VWAP_R (RTH VWAP) | RTH_OPEN and VWAP_R only in RTH; the VWAPs are read at the box start minute |
| PIVOT | Causal zigzag swings (`tug_of_war.zigzag`, reversal ADR20/6) over the prior session plus today | extreme formed before the box window, confirmed by the break minute |

Prior-day and prior-week levels, and prior-session pivots, are dropped across a contract change (`attrs.code` differs). A GLX break on a day with
`evening_other_contract` is left unclassified.

**At the box:** a level x with lo - b <= x <= hi + b (b = 0.25 H, the row 453 buffer).
**THROUGH:** x on the broken half (x >= mid for an up break). **AWAY:** x on the other half (the box sat on the level and broke away from it).
**Primary class** (exclusive, first match wins): EXTREME, VALUE, REF, PIVOT, then NOWHERE. Each of the first four is split THROUGH / AWAY, giving 9 classes.

Each break also gets a ROOM: the distance from the broken edge to the nearest level or pivot beyond it in the break direction, in units of H.

## Outcomes (the row 453 definitions, unchanged)

- **FT:** from the open after the break minute, does +H come before the box middle (90 min, minute walk, stop first on a shared bar)?
- **BREAK trade:** the break side, stop at the box middle, 1:1, 90 min, +1 tick entry, $2/pt, $2 RT.
- **FADE trade:** the opposite side, same distance, 1:1 (row 453's placebo).

## Placebo (geometry control, cv-094 / cv-137)

Every level and pivot is shifted by +0.37 x ADR20 and -0.37 x ADR20, then each break is reclassified. A location effect must beat the placebo's own contrast.
If "at a shifted level" shows the same gap, the effect is about how many lines sit near the box, not about the level.

## Tests

**Primary**, per session (RTH, GLX): each of the 4 contrasts (any-level THROUGH, any-level AWAY, PIVOT THROUGH, PIVOT AWAY), each against NOWHERE, on the FT rate.
That is 8 contrasts. Any-level = EXTREME, VALUE or REF.
- Estimator: a logit FT ~ class dummies with day-clustered SE, reference NOWHERE.
- DISCOVER: Holm over the 8.
- A contrast goes forward only if all three hold:
  - Holm p < 0.05;
  - its z beats the mean placebo z by at least 2 in the same direction;
  - N >= 100 breaks in the class.
- CONFIRM (2016-2022, one look): forwarded contrasts only, same sign, one-sided p < 0.05 with Holm over the forwarded set.

**Money:** for each class with a confirmed contrast, the BREAK or FADE trade (whichever DISCOVER sign says) must have:
- by-day t >= 2 in CONFIRM;
- both halves > 0;
- a mean above the other side's mean.

Only then is it a lead for a forward log. Otherwise it is a WATCH at most.

**Descriptive** (not tested):
- the full 9-class x 2-session table (N, days, FT, BREAK $, FADE $) for each era and the placebo;
- FT by ROOM tercile (< 1 H vs >= 1 H);
- the per-family flag logit.

## Power

- DISCOVER has about 2,900 RTH and 4,000 GLX breaks.
- A class of 300 breaks against NOWHERE of about 1,500 detects an FT gap of about 8 to 9 points (80% power, alpha 0.05, cluster inflation 1.2).
- CONFIRM is 1.7x larger, so about 6 to 7 points.
- Smaller gaps cannot be shown here.

## What each result means (next-step tree, co-022)

- **CONFIRMED location contrast and money PASS:** frozen forward log of that class (like row 454), with Sim1 only after the forward bar.
- **CONFIRMED contrast, money fails:** location changes the odds but not enough to pay after costs. Feed it as a covariate to the tug-of-war and break reads, not as a trade.
- **Nothing beats the placebo:** location as defined here (these levels, a box of +-0.25 H) does not change follow-through. That is what could not be shown.
  - Next: the user's own level picks in the replay picker (row 455) and the at-levels TapeLens plan, which reads the fight AT the level, not just the location.

## AMENDMENT 1 (2026-12-11 08:53 ET, before any outcome was read; the outcome-blind level pass was still running)

The user, 08:52: "Fights happen around levels, so that's the 1st trigger point. It almost always happens at a level, unless it's a continuation of a fight from earlier in
the day (a few minutes, an hour or two). You might have a fight in the middle of nowhere because the original fight happened at a level, and this is just a fight for
continuation, which happens often, especially when the market goes down. When the market drifts up it might be a few fights at a level, then it just continues on."

Change: a CONTINUATION class between PIVOT and NOWHERE, so the exclusive order is EXTREME, VALUE, REF, PIVOT, CONTINUATION, NOWHERE.

A break is CONTINUATION if it is not at a level or pivot and all of the following hold:
- an earlier break on the same day was AT A LEVEL (EXTREME, VALUE or REF);
- that earlier break resolved before this box's window began, at most 120 minutes before;
- this box's middle lies beyond that earlier box in that break's direction (price travelled on from the level fight).

The most recent qualifying earlier break is used. CONT_WITH means this break goes the same way as the level break; CONT_AGAINST means it goes the other way.
Under the placebo, the earlier break's own placebo class is used, so it is shifted consistently. NOWHERE now means TRUE nowhere: no level, no pivot, no earlier level fight
to continue.

Tests: the primary contrasts become 6 per session, each vs NOWHERE: LVL_THRU, LVL_AWAY, PIV_THRU, PIV_AWAY, CONT_WITH, CONT_AGAINST. That is 12 in all, with Holm
over the 12. The forward and CONFIRM rules are unchanged.

New descriptive: every class split by break direction (up vs down). This is the user's asymmetry: down moves fight on through the middle of nowhere, up moves drift on
from a level.

## DISCOVER result (look 1217, 08:55) and AMENDMENT 2 (08:56, before CONFIRM was run)

DISCOVER: none of the 12 contrasts was forwarded (every Holm p >= 0.98).

Structural reason:
- In RTH a median of 20 levels and about 18 pivots exist, so only 150 of about 1,870 RTH breaks are NOWHERE. At +-0.25 H almost every box sits near some line.
- The shifted placebo classifies about as many breaks "at a level" as the real levels do.

The broad level set does not discriminate. That is a finding about THIS level definition, not about the user's "good level known throughout the market".

Two Globex patterns are descriptive and post hoc, picked after looking:
- CONT_WITH + CONT_AGAINST: FT 0.48 vs NOWHERE 0.44; break trade +$3.91 (CONT_WITH, by-day t 2.0).
- EXTREME + VALUE breaks: FT 0.40-0.41 vs NOWHERE 0.44.

AMENDMENT 2 runs two declared post-hoc checks on CONFIRM, Globex only, Holm over 2, one-sided:
- **(a)** CONT (WITH and AGAINST pooled) FT > NOWHERE.
- **(b)** EXTREME and VALUE (THRU and AWAY pooled) FT < NOWHERE.

A pass is at most a WATCH lead for a properly designed level-first test. It cannot be a PASS under this prereg. The CONFIRM primary rule is unchanged, and has nothing to test.

## RESULT (CONFIRM look 1218, 2016-09..2022-12, 11,482 classified breaks): NOT SHOWN

**Primary:** nothing was forwarded from DISCOVER, so there is no confirm test.

**Post-hoc amendment 2** (Globex):
- (a) CONT pooled vs NOWHERE: FT 0.433 vs 0.439, z -0.28, Holm p 0.61. The DISCOVER continuation pattern did NOT replicate.
- (b) EXTREME + VALUE vs NOWHERE: FT 0.411 vs 0.439, z -1.90, Holm p 0.057. Just short.

**Consistent across both eras, descriptive:** breaks AT levels follow through a little LESS than breaks in nowhere.
- LVL_THRU z: RTH -0.99 (DISCOVER) / -2.57 (CONFIRM); GLX -1.28 / -1.46.
- The gap is 2 to 8 FT points. Levels defend a little more often.
- The money does not move: break and fade both lose about the costs ($2-4 a trade) in every class, both eras. The odds shift is too small to pay either way.

**What could not be shown**, at about 6-9 FT points of MDE: that a box break's follow-through depends on whether it happens at a level, at a pivot, as a continuation of an earlier level fight, or in nowhere. That applies with THIS level set: about 20 lines plus about 18 pivots, matched at +-0.25 H. So nearly every RTH box counts as "at a level", and the shifted placebo matches it.

**Why this does not answer the user's point:**
- The unit was a tight 20-min box found anywhere, later labelled by location.
- The user's read is level FIRST: price comes to a good, widely known level, a fight forms there, one side wins.
- **Next:** flip the unit to touches of a short list of major levels, then read the fight at the touch (the TapeLens-at-levels plan). Use the causal level builders from this script (hr-022).

## AMENDMENT 3 (2026-12-11 08:58 ET): per-level breakdown (user: "did some of the levels have a higher success rate that we can build off?")

Written before any per-level outcome was computed. The level pass is re-run to record WHICH named levels sat at each box (lo - b .. hi + b). Each one is marked THRU or AWAY,
and the record is non-exclusive: a box at both PD_H and ON_H counts for both. Pivots are recorded as one name, PIVOT. A per-level placebo shifts each level by +-0.37 ADR20.

Cells are (session, level, THRU/AWAY). Each cell is scored two ways: the BREAK trade, and the FADE trade (the level holds), both by-day.

**DISCOVER pick (2023-26):** a cell is a candidate if it has n >= 60 breaks and the better of its BREAK / FADE trades has a by-day t >= 2.0.

**CONFIRM (2016-22):** each candidate is tested on the SAME side.
- One-sided by-day test.
- Holm over all candidates.
- PASS needs all of:
  - Holm p < 0.05;
  - mean > 0 in both halves;
  - the cell beats its own shifted placebo's mean.

Cells that fail are reported, never dropped. Only a PASS is something to build on. Everything else is a description: about 20 levels x 2 sessions x 2 sides x 2 trades means about 10 cells will reach t >= 2 in DISCOVER by luck alone.

## AMENDMENT 4 (2026-12-11 09:03 ET, before any per-level outcome was computed): Globex vs RTH level horizons + VIX1D big-move days

The user, 09:00: "Compare it on the days where there's expectations of a high move via our VIX1D, and also score Globex differently than RTH. Globex is a little wonkier:
the volume, the fights, the levels it trades off of. It trades off longer-term levels better than intraday levels (prior day, prior week, prior month type things), and
intraday trades off more frequent levels."

**1. Prior-month levels added:** PM_H, PM_L and PM_VAH / PM_VAL / PM_POC.
- They come from the prior calendar month, all hours, built with `compute_profile` over the month's minutes.
- They are used only if every day of that month is the same contract and the month has at least 15 sessions.
- The level pass now loads 50 earlier sessions.

**2. Level horizon groups:**
- **LONG:** PD_H, PD_L, PD_C, PD_VAH, PD_VAL, PD_POC, PW_H, PW_L, PW_VAH, PW_VAL, PW_POC, W_OPEN, PM_H, PM_L, PM_VAH, PM_VAL, PM_POC.
- **INTRA:** ON_H, ON_L, IB_H, IB_L, VWAP_S, VWAP_R, D_OPEN, RTH_OPEN, PIVOT.

Each box is LONG_ONLY, INTRA_ONLY, BOTH or NONE, from the named levels at the box.

**3. The "trade WITH the level" score**, for LONG_ONLY and INTRA_ONLY boxes:
- If every level of that group at the box is THRU (the break went through it), WITH = the FADE trade: the level holds and the break fails.
- If every one is AWAY (the box sat on the level and broke away from it), WITH = the BREAK trade: the bounce off the level runs.
- Mixed boxes are excluded.
- The matching "level works" rate is FT = 0 for THRU and FT = 1 for AWAY.

**4. Primary tests:** 2 per era, one-sided, OLS of WITH $ on a LONG dummy with day-clustered SE.
- **H_GLX:** in Globex, WITH $ is higher at LONG_ONLY boxes than at INTRA_ONLY boxes.
- **H_RTH:** in RTH, WITH $ is higher at INTRA_ONLY boxes than at LONG_ONLY boxes.
- **SUPPORTED** needs DISCOVER p < 0.10 AND CONFIRM p < 0.05 (Holm over 2 in CONFIRM).
- Money: is the favoured group's WITH $ itself above 0, by-day t >= 2 in CONFIRM? That is reported, and only that counts as something to trade.

**5. VIX1D big-move days**, DISCOVER only. VIX1D starts 2023-04, so CONFIRM cannot be split; this part is descriptive and forward-only.
- The flag reuses `intraday_brakes.load_vix1d_vix_top_tercile_dates()`: prior-close VIX1D / VIX in the top third of the trailing 60 (row 163, CONFIRMED).
- Every horizon-group number and every amendment 3 per-level candidate is reported for HIGH vs NORMAL days.
- A clear HIGH-day difference becomes a forward-log split, not a finding.

The amendment 3 per-level rule is unchanged and now includes the PM levels.

Note: rerunning the level pass also changes the row 456 class labels slightly (PM levels join EXTREME / VALUE). The reported row 456 primary result stays the one from looks 1217/1218, with copies in `*_loc_r1.parquet`.

## RESULT, AMENDMENTS 3 + 4 (look 1219, run 09:07; the first run crashed on a JSON key before any output and was re-run under the same look)

**Per level (amendment 3): no level has a higher success rate.**
- Of 56 DISCOVER cells (session x level x THRU/AWAY, n >= 60), 1 reached t >= 2. About 2.6 would get there by luck.
- That one was RTH PD_C AWAY (bounce off the prior close): +$13.68, n 122, t 2.52 in DISCOVER. In CONFIRM it reversed: -$9.64, n 211, t -2.11; Holm 0.98.
- No PASS.

**Globex long-term vs RTH intraday levels (amendment 4): NOT SUPPORTED in either era.**
- **GLX**, trade WITH the level:
  - DISCOVER: LONG_ONLY -$2.82 (works 51.0%) vs INTRA_ONLY -$1.14 (52.3%), diff -$1.68, one-sided p 0.80.
  - CONFIRM: LONG_ONLY -$1.74 (50.4%) vs INTRA_ONLY -$2.52 (51.2%), diff +$0.78, Holm 0.40.
- **RTH**, INTRA_ONLY vs LONG_ONLY:
  - DISCOVER: +$1.09, p 0.45.
  - CONFIRM: +$0.82, Holm 0.42.
  - RTH LONG_ONLY boxes are rare (78 / 132). In RTH, almost every box near a long-term level is also near an intraday one.
- In every group, the level "works" (holds on a THRU, bounces on an AWAY) about 44-52% of the time, and the trade with the level loses about the costs.

**VIX1D big-move days (DISCOVER, 266 HIGH vs 515 NORMAL days): no difference.**
- GLX LONG_ONLY with-level: -$3.72 HIGH vs -$3.13 NORMAL.
- GLX INTRA_ONLY: -$0.26 vs -$1.48.
- RTH: thin (21 to 186 per cell); every cell is |t| < 1.

**Prior-month levels:** available on 46% of days (one-contract months only), near a box on 3.6% of breaks. Too thin to judge alone.

**What could not be shown:** that, for a contested 20-min box that later breaks, the kind of level it sits at, its horizon (long-term vs intraday, by session) or a big-move day changes whether the level holds or breaks enough to matter. The MDE is about $5-6 a trade per group in CONFIRM.

This is the box-first unit. The level-first unit (touch of a level, then the fight) is the next test.

**Rank persistence** (descriptive, same look 1219). For per-level cells with n >= 60 in both eras, the Spearman correlation of the DISCOVER rank with the CONFIRM rank:

| Session | Cells | FT | FADE $ | BREAK $ |
|---|---|---|---|---|
| GLX | 25 | 0.38 (p 0.06) | 0.12 | 0.13 |
| RTH | 33 | -0.23 | -0.32 (p 0.07) | -0.33 (p 0.06) |

- In Globex, which levels tend to get broken vs hold is weakly stable across eras. The money ranking is not.
- In RTH the money ranking tends to REVERSE: a level that paid in one era paid less in the other.
- A "best levels" list picked from one period would not have carried into the other.
