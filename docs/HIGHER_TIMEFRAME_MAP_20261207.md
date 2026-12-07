# NQ at 15 / 30 / 60-minute decisions: what has been tested, what has not (2026-12-07)

The user (2026-12-07, after Gemini's suggestion that the 1-minute level is too crowded): "You can try 15 minute as well. Put a list together and run it by Gemini."
Scope: NQ; the decision made on 15-, 30- or 60-minute bars; held from about 30 minutes to the close; flat by 16:59 (the prop account's rule). Multi-day holds only for the personal account.

## Why go up: cost against the typical move (NQ cash hours, 2024-01..2025-05, 346 sessions)

| Hold | Typical move | 1.5 pt cost | + 1 pt slippage each side |
|---|---|---|---|
| 1 min | 4.5 pts | 33% | 78% |
| 15 min | 17.8 | 8% | 20% |
| 30 min | 26 | 6% | 14% |
| 60 min | 37 | 4% | 10% |
| 2 hours | 52 | 3% | 7% |
| 4 hours | 92 | 2% | 4% |

## A. Already tested at these scales (register rows)

**Held up or leaning**
- 295-298, 304: the strong open. Read at 09:59 (30-minute reading), held two hours. Confirmed on 2010-2016. Weaker after 2025-05 (+$1.33 a trade on 164).
- 325 / 358: break and run (first-hour and overnight range breaks, held hours). Confirmed on 2010-2016; 2025-05..2026-12 -$7.21 on 715.
- 279: the bigger-picture daily lean (hour-cell rank IC from 4-hour / multi-day inputs). PASSED on 2010-2016 (IC +0.042, p 0.020). Money not shown: one position a day lost about $1.75 at 2014-19 ranges. The intraday (prop) form is NOT built.
- 267: the two-hour move-size forecast. PASS, but it is size, not direction (row 356: no use inside the two trades).
- 249: will the next two hours break today's high / low. Shown on history; a forward log reads at 1,000.
- 59: variance-ratio map. Continuation 09:30-11:00 at 15 minutes (1.26) and 08:00-09:30 at 60 minutes (1.24); mild reversal 14:00-16:00 at 30 minutes (0.90, interval touches 1).
- 94: an open outside overnight value trends more (efficiency), not reliably away from value. LEAD.
- 139: noise-band breakout 09:30-11:00 held to 15:55. Lead in 2026 only.
- 300: the afternoon with a stop and target after a one-sided opening: +$19, p 0.062, but ordinary openings scored the same (+0.040 ADR20). A general afternoon lean, untested as its own question.
- 221 / 247 / 336: grind-up long (rest of day). Size replicated, never cleared the bar.
- 345: the break trade after a down week. A lean.

**Not shown**
- 63 opening-drive continuation; 56 displacement from the open; 55 end-of-day continuation 15:30-15:55 (leaned to REVERSAL, tail-driven); 64 session hand-offs (Asia to Europe, Europe to 08:00, pre-open to cash, cash to last hour: none).
- 307 the strong-open recipe at the European open, 08:30 pre-open, last hour and Tokyo open: no clock survives.
- 299 the afternoon / evening / next day after a one-sided opening; 322 range traverse; 323 overnight first break; 361 the last ten minutes; 263 busy down days 15:30-16:00; 259 intraday momentum on big days.
- 262 trend 1-12 months (5 markets); 238 4-hour / multi-day inputs on ES (not passed alone); 276 regime switch at CUSUM events; 292 slow build-up ratio; 272 turn of the month / pre-holiday (pre-holiday a small lead); 274 month-end rebalancing; 164 option-expiry pin (parked).
- 364 / 366 / 83 / 369 / 372 / 373 (today): value edges, retests, single prints, multi-day builds. Fading lost; "with the break" a lean (rows 375 / 376).
- 76 library entries against random minutes at 30 minutes: volatility, not direction.

## B. Untested candidates (mechanism first; each one registered test, raw move against the same clock on ordinary days, after costs)

1. **Row 279's daily lean as an intraday trade (prop form).** A signal that already passed on unseen years, with no money form yet. Decision at the open (or each hour, from its hour cells), held to 15:55, flat daily. Mechanism: slow money (multi-day positioning) leaves a daily drift that a one-day hold can collect once costs are small next to the range.
2. **The day's direction at midday, held to the close: continuation or reversal (two-sided).** Decision on 30-minute bars at 12:00 or 13:00. Mechanism: trend days close near their extreme, while day traders square up into the close. The priors disagree: row 300's general afternoon lean is positive; row 55 and the variance-ratio map lean to reversal after 14:00.
3. **The London close (11:30 New York): does the morning's move continue or reverse when Europe goes home?** Decision on 15- or 30-minute bars at 11:30, held to 13:30. Mechanism: European desks flatten at their close; the variance-ratio map shows continuation ending around 11:00. Not in row 64's hand-offs, and not in row 307's clocks.
4. **NQ against ES in the first hour: does relative strength carry into the afternoon?** Decision on 60-minute bars at 10:30, the NQ leg held to 15:55 (or the spread for the personal account). Mechanism: sector rotation (tech in or out of favour) is executed over hours. Row 196 tested lead-lag at the second level only.
5. **15-minute continuation 10:00-11:00 after the strong-open window.** Overlaps rows 63 and 307 (a re-cut risk); listed only because the variance-ratio map shows its strongest continuation at 15 minutes.

## C. Constraints
- 2016-09..2025-05 has been mined hard (agreed 2026-12-06: mechanism first, about two new ideas a month). 2010-2016 is still unopened for candidates 2-5 (one look each, the user's go). The held-back year 2025-05-17..2026-06-14 needs the user's go.
- Fewer trades at higher timeframes (one a day or less) means slower answers, history and forward.

## D. Gemini's critique (J236, Hydrogen High, 2026-12-07; `scratch/hydrogen_queue_reports/J236.md`) and Claude's audit

Gemini: FIRST TWO = 3 (the London close) and 4 (NQ against ES in the first hour). Candidate 1 third (its signal has spent both history windows, so its prop form can only be judged forward). Candidates 2 and 5 not worth a test (re-cuts of mined windows: rows 63, 296, 300, 307, 320). Missing ideas offered: ZN-to-NQ at 60 minutes after a yield shock (10:30-13:30, hold 1-2 hours); Friday afternoon weekend squaring (14:00 Friday to 15:55); a multi-day pullback in trend (personal account).

Audit (register re-read):
- TRUE: 11:30 New York is in neither row 64 nor row 307; row 196 tested NQ / ES lead-lag at 1-15 seconds only, row 266 pairs over days; no register row tests a Friday afternoon; row 315 tested ZN at one minute around releases only, and row 334 the bond move before the open (backwards). Row 314 does show the 10:00:00 clock push. Row 320 described NQ's own move at 14:00 (+0.047 ADR20 on 697), so the midday pool is indeed mined. Row 300's standard error 0.029 matches its 90% band.
- NOT SUPPORTED: "row 327 earned nothing from noon". Row 327 is the stacked score (+$28.56 a session), not a noon test. The conclusion on candidate 2 stands on rows 300 / 320 / 55 without it.
- ADDED by Claude: the London cash close is 16:30 London, which is 11:30 New York except in the weeks when the US and UK clocks change on different dates (then 12:30 New York; never 10:30, corrected 2026-12-07 17:40). Candidate 3 must use London's own clock.
