# F2b calendar long: turn of the month + pre-holiday, long ES in those windows only. Prereg FROZEN (2026-12-03 18:14 ET)

Family `f2b_calendar_20261203`, register row 272: quant toolkit family F2, the half row 264 deferred. Bucket PERSONAL (held overnight),
1 MES; NQ reported. Claude's idea #1 after the user asked for "good ideas that you've come up with"; the user: "Do it". Runner
`scripts/quant/f2b_calendar.py` (imports the frozen F2 functions load_minutes / px_at / sigma20 / summ, hr-022), selftest 6/6
(`scratch/quant/f2b/selftest.log`). Gemini paused: the critique is Claude's own (section 8).

## 1. Why
- Turn of the month: Lakonishok & Smidt (1988); McConnell & Xu (2008, Financial Analysts Journal): from 1926 to 2005 essentially all of the
  US equity premium came in the 4 days from the last trading day of a month to the third of the next, in 30+ countries, not explained by
  month-end flows they could see. Pre-holiday: Ariel (1990) and later work, the day before an exchange holiday rose several times the normal day.
- Both are among the most replicated calendar effects; both are reported weaker in recent decades (decay after publication). Neither was
  tested here (row 264 ran pre-FOMC only and deferred turn-of-month on power).
- No intraday direction call: the rule is a calendar, decided years ahead.

## 2. The rule (fixed from the papers; nothing tuned)
- Long days: the last NYSE session of each month (-1) and the first three of the next (+1, +2, +3); and the last NYSE session before a
  weekday NYSE holiday (exchange_calendars XNYS). A long day d = hold from the close of the session before d to the close of d.
- Consecutive long days merge into ONE window (e.g. New Year: Dec 31 is both -1 and pre-holiday; Thanksgiving: the Wednesday pre-holiday
  runs into the month end). Entry at the close of the session before the window, exit at the close of its last day, one round-trip cost.
- Close = the NYSE session close (16:00 ET; 13:00 on early closes). Price at a clock = close of the last minute bar stamped in [clock-5,
  clock-1] (F2's px_at, cv-118). Same contract at entry and exit, else ineligible.
- x = (log return - round-trip cost) / (sigma20 x sqrt(window days)); cost = PERSONAL MES commission + 1 tick each side
  (`evaluate.instrument('ES', 'PERSONAL')`); sigma20 = F2's trailing 20-session sd known at entry. Raw % and era dollars reported.

## 3. Data and counts (outcome-blind: bar presence and contract only; `scratch/quant/f2b/counts.json`)
`scratch/quant/roll/stitched_1m_{ES,NQ}.parquet` via F2.load_minutes (sealed year 2025-05-17..2026-06-14 never loads, asserted).
Modern 2016-09-09..2025-05-16: 153 windows (152 eligible ES; 71 turn-of-month only, 49 pre-holiday only, 33 both), 470 days held (~22%
of sessions). Vault 2010-03-11..2016-09-08: 107 windows (107 eligible). Placebo pools: ~3,000 modern / ~2,300 vault candidate windows.

## 4. Stages (each opened once; look logged before any return), exactly as F2
| Stage | Dates | Windows | Role |
|---|---|---|---|
| Modern | 2016-09-09 .. 2025-05-16 | 152 | opened at the freeze; FLOOR below |
| Vault | 2010-03-11 .. 2016-09-08 | 107 | the user's go per use; only if the floor passes |
| Sealed | 2025-05-17 .. 2026-06-14 | - | not used |
FLOOR: STOP, NOT SHOWN, vault closed, unless the modern mean x > 0 AND its bootstrap p <= 0.20.

## 5. PASS rule (ONE test, ES, modern + vault pooled, ~259 windows)
1. stationary bootstrap p(mean x > 0) <= 0.05 (mean block 1);
2. matched placebo p <= 0.05: each real window replaced by a random NON-calendar window of the same length starting on the same weekday
   within +-63 sessions, no day of it a long day or next to one (10,000 draws, pooled sums): a pass beats the ordinary drift of the era;
3. the modern floor passed.
Power (selftest, synthetic sessions, the full rule incl. floor): 0.97 at 0.25 sigma per window, 0.65 at 0.15, **0.37 at 0.11** (the
likely size: ~0.25% per 4-day window at ES's ~1.1% daily sd); false pass 0.047 at zero (600 runs; 150 runs once gave 0.087 by chance).
So a null here is weak evidence: it says the effect is not large, not that it is gone.

## 6. Reported, never gating
NQ (same rule, own placebo); by kind (turn-of-month only / pre-holiday only / both); by era (2010-11, 2012-15, 2016-19, 2020-25); raw %;
era dollars per MES window; placebo mean x; deflated Sharpe at n_trials 1 and at the nq_es_10y_2016_2025 domain look count.

## 7. Next-step tree
- PASS: a forward SHADOW log of the frozen calendar (about 18 windows a year: counts to the user, scored with e-values); a PERSONAL $4k check
  of size and drawdown (1 MES ~ $30k notional; a 2-sigma 4-day window ~ $1,300); no live orders without the user's go.
- Floor STOP or pooled NOT SHOWN: PARKED with the power stated (co-025 needs a second powered null to retire; this one is not powered at
  the likely size). The sealed year is not spent.

## 8. Claude's own critique (Gemini paused)
1. Power is the weak point (0.37 at the likely size); stated up front so a null is not over-read. Merging the two effects into one rule is
   the one lever used (more windows, one test).
2. Drift confound (stocks rose 2010-2025; long 22% of days) -> matched same-length, same-weekday placebo windows, not mean > 0 alone.
3. Published-sample overlap: McConnell & Xu end in 2005, Ariel earlier; 2010+ is out of sample for both.
4. Early closes (13:00) and holidays from the exchange calendar, checked on New Year 2020 and Thanksgiving 2019 in the selftest.
5. Volatility regimes -> x scaled by sigma20 known at entry and by sqrt(days); raw % reported.
6. Multiplicity -> ONE primary (ES); NQ and the two halves reported only; the family joins the nq_es_10y_2016_2025 domain group.

## 9. Change log
- 18:14 ET: FROZEN on the user's "Do it" after the 6/6 selftest and the outcome-blind counts. No return of any window read before the
  freeze. The vault needs the user's separate go.

## 10. Result (post-freeze; nothing above was changed)
- Modern (look 829, 18:14): ES 151 windows, mean x +0.050 sigma per window (bootstrap p 0.31; 90% CI -0.107..+0.204), raw +0.16% per window,
  60% of windows up, about $20 per MES window in era dollars. FLOOR FAILED (p > 0.20) -> STOP: NOT SHOWN, the vault stays closed, the sealed
  year is not spent.
- The matched placebo shows why: ordinary same-length, same-weekday windows in the same era averaged +0.022 sigma (stocks rose 2016-2025),
  placebo p 0.26. Most of the raw gain is the general drift, not the calendar.
- Split (reported): turn-of-month-only windows -0.026 sigma (n 71: no turn-of-month effect here); pre-holiday-only +0.112 (n 48); both +0.122
  (n 33). 2016-19 -0.05, 2020-25 +0.11. NQ (reported): +0.091 (p 0.16, placebo p 0.23); pre-holiday +0.18.
- Plain terms: the famous turn-of-the-month effect did not show up in ES / NQ futures since 2016. The pre-holiday day looks better, but on
  48 windows that is a lead, not a finding. Underpowered at the likely size (0.37), so "not large", not "proven gone".
