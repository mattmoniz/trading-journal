# Markets agreeing: when NQ, ES and RTY move one way and VX the other, does NQ keep going?

Register row 320. Family / claim `markets_agreeing_20261205`. Runner `scripts/edge_plan/markets_agreeing.py`.
Drafted and committed 2026-12-05 17:50 ET (commit ffebaf40). User, about 17:42: "Ok do your suggestions" (after I proposed this test as the one new search outside the
setup library). Sections 1 to 8 are FROZEN at the commit that adds this file, before the script reads an outcome. Section 9
(the outcome-free counts and the cut they fix) is added and committed before the look. Results go in section 10.

## 1. The idea and why it could be real

A move in one index can be noise in that index. A move that the three US index futures share, with volatility futures moving
the opposite way, is more likely a broad flow (index funds, risk-parity and hedging flows) that takes hours to finish. The
question is whether NQ continues for the next two hours after such a moment. The idea came from the Gemini Neon review J217
(section E, test 2); its event counts and odds were its estimates and are not used here.

This is not another library setup. No intraday reading of ES / RTY / VX agreement has been scored in this project.

## 2. What has already been seen on these years (disclosed)

- The strong open (rows 295 to 309): NQ's one-sided opening half hour, entered at 09:59, +0.089 on 2016-2025 and +0.098 on
  2011-2016; weaker since May 2025. RTY, a first descriptive read, +0.050.
- Row 300: strong-open events entered at 11:59 for the afternoon, +0.045, NOT SHOWN; ordinary openings leaned the same way.
- Row 55: the last half hour's continuation was NOT SHOWN on NQ 2023-2025 (the data leaned to reversal). Row 59: a two-year
  variance-ratio map read continuation 09:30-11:00 and mild reversal 14:00-16:00. Both argue against the afternoon cell.
- Row 317: the 15-minute opening drive after 10:15 was flat on 2016-2025.
- The clocks, the cut list and the survivor rule below were written before any outcome of this test was read. The cut is fixed
  by event counts only (section 9).

## 3. Data

- Stitched one-minute bars for NQ, ES and RTY (`scratch/quant/roll/`, through `opening_half_hour_vault.frame(root, 'calib')`).
- VX: the front contract's own one-minute bars (`scratch/quant/bars_1m_all/VX*_FUT_CFE.parquet`); which contract is front on a
  date comes from the panel (`panel.load('VX', 'daily')`, which drops the held-back year and the vault).
- Window: 2017-06-08 (RTY's first session) to 2025-05-16. Percentiles need 30 prior sessions, so events start in July 2017.
- Not read: anything after 2025-05-16; 2010-2016 (RTY and VX minutes do not exist there, so this test has no vault).

## 4. The reading and the event

At a decision clock T, for each market: **move** = the close of the last bar before T divided by the open of the 09:30 bar,
minus one (same contract). **Rank** = the share of that market's previous 60 sessions (at least 30) whose move at the same
clock was lower (`opening_half_hour.prior_pct`). Bars are stamped at their start; only bars that have closed by T are used.

- Index markets need a 09:30-09:34 first bar; NQ needs its bar closing exactly at T (it is the entry reference); ES and RTY a
  bar closing within 5 minutes of T. VX needs at least 10 bars in the window, a first bar by 09:39 and a last bar within 10
  minutes of T. A session missing any reading has no event. NQ thin-front (roll) sessions are left out, as in the strong open.
- **LONG event:** NQ, ES and RTY each moved up with a rank at or above the cut c, and VX moved down with a rank at or below
  1 - c. **SHORT event:** the mirror image.
- **The cut c** is the highest of 0.80, 0.70, 0.60 that leaves at least 60 afternoon events a year (counts only, section 9).

## 5. The trade and the cells

NQ, one MNQ: enter at the open of the bar after the decision bar, in the event's direction; stop and target 0.25 x ADR20 away;
out after 120 minutes at the latest; 1.0 point of costs (`opening_half_hour_vault.rides`, the family recipe of rows 296 to 318).

| Cell | Clock | Events | Counted? |
|---|---|---|---|
| **PM** | 14:00 (bars 09:30-13:59, in at the 14:00 open, out by the 15:59 close) | every agreement event | yes |
| **AM_NEW** | 09:59 (bars 09:30-09:58, in at the 09:59 open) | agreement events on sessions where the strong open did not fire in that direction | yes if it has 300 or more events, otherwise described |

AM_NEW asks for trades the strong open does not already take. An agreement event on a strong-open day in the same direction is
the same trade and proves nothing new.

## 6. Verdict rule

Statistic: targets minus stops as a share of trades. One-sided p for "above zero" = the larger of the day-block and
month-block bootstraps (`opening_half_hour_vault.p_one`); Holm across the counted cells (`validate.holm`).

**SURVIVES THE SCREEN** = Holm p under 0.05 AND effect at least +0.05 AND both halves positive (split 2021-06-01) AND
2023-01..2025-05 positive AND dollars per MNQ at today's range (ADR20 637.9) positive. Anything else is **NOT SHOWN**.

A survivor is a LEAD on the years it was screened on, nothing more. There is no older history to confirm it on.

Reported without a verdict: NQ moving alone (NQ's own condition true, the others not agreeing) and the difference from it;
every agreement event at 09:59 and the ones inside the strong open; strong-open events with and without agreement; long and
short events against "always long" in the same two hours; a coin-flip direction on the same events; by year; ES and RTY rides on
the same events (targets minus stops only).

## 7. Power and odds, stated before the look

Per-trade spread is about 0.85 (row 300: standard error 0.028 at 917 events). With N events the standard error is about
0.85 / sqrt(N); with two counted cells a true effect of 2.8 standard errors is found 80% of the time. Section 9 gives the
numbers for the real counts.

My odds, before any outcome: about 20 to 30% that a cell survives the screen. Lower for PM alone (rows 55 and 59). A survivor
would then face a held-back read that is short (about 19 months): a real effect the size of the strong open's would be found
there roughly one time in three, so a survivor mostly earns a forward paper log, not an order path.

## 8. Next-step tree (co-022)

- **A cell SURVIVES:** LEAD. Offer the user (a) one held-back look, 2025-05-17 to now, with its power stated; (b) a nightly
  paper log at that clock (a scheduled job, the user's call). No Sim1 orders: the roster takes a setup only after a test that
  holds on a period it was not chosen on (`docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md` section 5).
- **No cell survives and the 90% interval excludes +0.09:** NOT SHOWN at a size worth trading. Parked. Not re-run at other
  clocks, cuts, barriers or holds on these years (that would be a grid search on seen data).
- **No cell survives but the interval includes +0.09:** cannot tell. Parked; the only honest next read is new data.
- **Retire rule (co-025):** a second pre-registered null at a detectable effect of 0.015 ADR20 or tighter. One null parks it.
- **Autopsy on a null** goes in the register row: which part failed (no continuation at all, or continuation no better than
  NQ alone), and whether the described rows point anywhere.

Selftests (synthetic only, `markets_agreeing.py selftest`): a planted continuation after agreement is found; no plant gives
about zero; changing bars at or after the decision clock leaves every reading unchanged (no lookahead, hr-020); ranks use
earlier sessions only; the mirror event is symmetric.

## 9. Outcome-free counts and the cut they fix (describe stage, 2026-12-05 17:50 ET; no ride or later price was read)

Sessions with every reading: 1,970 at 09:59 (from 2017-07-20) and 1,949 at 14:00 (from 2017-07-24), to 2025-05-16.

| Cut | 14:00 events | a year | long / short | 09:59 events | of them inside the strong open | AM_NEW |
|---|---|---|---|---|---|---|
| 0.80 | 314 | 41 | 132 / 182 | 242 | 214 | 28 |
| **0.70** | **507** | **66** | 233 / 274 | 434 | 325 | 109 |
| 0.60 | 770 | 100 | 387 / 383 | 685 | 443 | 242 |

- **The cut is 0.70** (the highest that leaves 60 or more afternoon events a year).
- **Counted cells: PM only.** AM_NEW has 109 events, under the 300 floor, so it is described without a verdict. With one counted
  cell Holm changes nothing.
- At 09:59 three agreement events in four are already strong-open events in the same direction, and 325 of the 857 strong-open
  events have agreement. So at the open this reading mostly re-finds the strong open.
- **Power for PM:** 507 events, standard error about 0.038. A true effect of +0.094 is found 80% of the time; a true +0.05 about
  37% of the time. The floor for a survivor is +0.05, so a small real effect can be missed here.
- NQ moving alone (its own rank past the cut, the others not agreeing): 697 afternoon sessions, 794 at the open.

## 10. RESULT (look 928, run and audited 2026-12-05 17:51 to 17:53 ET): NOT SHOWN, and agreement adds nothing to NQ's own move

NQ 2017-07-24..2025-05-16, cut 0.70. Output `scratch/edge_plan/markets_agreeing/`.

| | N | Targets minus stops | 90% interval | One-sided p | Targets / stops / neither | $ a trade today | Halves | 2023-25 | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| **PM, agreement at 14:00 (the test)** | 507 | **+0.024** | -0.034, +0.079 | **0.25** | 158 / 146 / 203 | +$9 | +0.028 / +0.020 | 0.000 (n 140) | **NOT SHOWN** |
| NQ moving alone at 14:00 (described) | 697 | +0.047 | +0.004, +0.090 | 0.057 | 184 / 151 / 362 | +$17 | +0.024 / +0.069 | +0.090 (n 223) | not a test |
| AM_NEW, agreement at 09:59 outside the strong open (described) | 109 | +0.028 | -0.110, +0.165 | 0.40 | 44 / 41 / 24 | -$3 | 0.000 / +0.059 | +0.074 (n 27) | not a test |
| Strong open with agreement (described) | 325 | +0.086 | +0.006, +0.166 | 0.045 | 140 / 112 / 73 | +$40 | +0.114 / +0.057 | +0.013 (n 76) | not a test |
| Strong open without agreement (described) | 532 | +0.100 | +0.041, +0.158 | 0.002 | 211 / 158 / 163 | +$33 | +0.054 / +0.142 | +0.137 (n 182) | not a test |

Differences (described, 90% day-block intervals): agreement minus NQ alone at 14:00 **-0.024** (-0.095, +0.047); at 09:59
+0.016 (-0.069, +0.101); strong open with minus without agreement **-0.013** (-0.116, +0.087). Always long in the same two
hours: -0.022 at 14:00, -0.038 at 09:59. PM by side: long +0.064 (n 233), short -0.011 (n 274). The same PM events on ES +0.002
and on RTY +0.061; a coin-flip direction on the PM events reaches +0.024 in 27% of draws.

**What it says.**
1. The test did not pass, and the top of its interval (+0.079) is under +0.09. By section 8 this is NOT SHOWN at a size worth
   trading. Parked. It is not re-run at other clocks, cuts, barriers or holds on these years.
2. The idea behind it is not supported. NQ moving on its own continued at least as well as NQ moving with ES, RTY and VX, at
   both clocks and inside the strong open. Agreement across markets is not the ingredient.
3. What is there is small and already known: NQ's own move at 14:00 leans to continue by about +0.04 (1,204 sessions with or
   without agreement, pooled +0.037), the size row 300 found (+0.045). It is under the +0.05 floor both times and both reads are
   on the same years, so it counts once. It is worth about $9 to $17 a trade on one MNQ, before any slippage.
4. The strong open on this window: 857 events, +0.095 pooled, the same as its known +0.089, and it does not need the other
   markets to agree. In 2023-25 the group without agreement did better (+0.137 on 182 against +0.013 on 76); that gap is about
   one standard error and was found by looking, so it is not a finding and no filter is taken from it.

**Audit (outcome-free, same evening).** NQ's moves recomputed from the raw stitched file match on all 1,949 sessions (largest
difference 0.0). Ranks recomputed by brute force match on all 1,949 once roll sessions are left out of the reference, as the
script does. The 507 events recount exactly (233 long, 274 short). Every decision bar starts at 13:59 and every entry bar at
14:00. Moves correlate as they should (NQ-ES 0.91, NQ-RTY 0.69, ES-VX -0.75). Nothing after 2025-05-16 was read.

**One slip, disclosed.** The first run of the screen stopped after logging look 928 and printing the ES / RTY lines: the script
asked for a cell named `PM` where the events are stored as `PM_ALL`. One line fixed, rerun under the same look, no setting
changed.

**Autopsy (co-022).** The part that failed: agreement does not improve on NQ's own move; if anything the agreed events were
weaker. Salvageable: nothing new. The afternoon lean of about +0.04 is real-looking but under the floor, and a held-back read of
it would have about 245 events (standard error about 0.054), which can only see +0.13 or more, so I do not recommend spending a
look on it. Retire rule: this null's detectable effect (+0.094 of a quarter-range ride, about 0.023 ADR20) is wider than the
0.015 the rule needs, so the idea is parked, not retired.
