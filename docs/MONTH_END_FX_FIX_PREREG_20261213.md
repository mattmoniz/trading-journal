# The month-end currency fix on the euro future: prereg (register row 498)

Frozen 2026-12-13 17:42 ET, before any signed outcome was read. Family / claim `month_end_fx_fix_20261213`. Script `scripts/edge_plan/month_end_fx_fix.py` (self-test 9/9).

## 1. Why (who is forced to trade, when)
Funds outside the US hold US stocks with the dollar hedged. The hedge is resized to the month-end value of the holdings, on the last business day of the month, at the 16:00 London benchmark (WM/Reuters). After a month in which US stocks rose the hedge is too small: they sell dollars into the fix (euro up). After a fall they buy dollars (euro down). Source: Melvin & Prins 2015, "Equity hedging and exchange rates at the London 4 p.m. fix" (Journal of Financial Markets), from memory of the paper, not re-read today. Never tested here (row 360 tested only the every-day fade after the fix).

## 2. Rule
- Signal: the sign of the ES month-to-date return through the PRIOR session's close.
- P1: one 6E WITH the signal (long after an up month so far, short after a down one), 11:00 London to 16:00 London on the last weekday of the month. Entry / exit at the open of the first bar from each clock.
- P2: AGAINST the signal, 16:00 to 18:00 London, same day (the give-back).
- Cost: row 360's, one tick a side + the Lucid fee = 2.768 ticks = 17.30 USD on the full-size 6E (the only euro contract the prop account allows).

## 3. Counted
Two one-sided tests on the mean move after costs (share of ADR20), Holm 0.10. PASS = Holm p <= 0.10, positive after costs, both halves (split 2021-01-01) positive before costs. LEAN = the raw p instead. Else NOT SHOWN. Beside, counted 0: the same rule on ordinary days, the day before, large vs small signal, quarter ends, up vs down months, the slope, years.

## 4. Unsigned counts and power (read before freezing)
Data 2016-09-16..2025-05-16. 103 month-ends, 100 usable (71 after an up month so far, 29 after a down one). Median ADR20 148 ticks; median move 11:00-16:00 London on those days 41.5 ticks, 16:00-18:00 21.5 ticks. Cost share 0.019. The test finds an average of 0.127 ADR20 = about 19 ticks = 117 USD for P1 (0.061 for P2) 80% of the time. Thin: one trade a month. Stated odds before the look: PASS or LEAN about 1 in 4; a real but smaller effect would read NOT SHOWN here.

## 5. Next steps
- PASS / LEAN: second-method re-derivation, then a forward paper log (12 trades a year); money only on the user's word. The 71 / 29 imbalance means the up-month and down-month sides are shown separately so a plain "euro up on the last day" drift cannot pass as the mechanism.
- NOT SHOWN: parked (co-025: one null, not a retirement; MDE far above 0.015). A sharper signal (US vs European stocks, month-end only for the largest moves) is the named next variant, not run without a new prereg.

## 6. Result (2026-12-13 17:43 ET, look 1382; second method look 1383)
- **P1, with the stock month into the fix: NOT SHOWN.** +7.2 ticks a trade before costs (t 1.0), +28 USD after, halves +0.127 / -0.026 ADR20: no agreement. After an up month so far +2 ticks (71), after a down one +20 ticks (29, t 2.1): that is a plain slip of the euro on the last day (-0.045 ADR20 whatever the signal), not the hedge signal.
- **P2, the 16:00-18:00 London move against the signal: LEAN by the frozen rule, but the audit says it is not the signal.** +8.6 ticks before costs (t 2.36), +36 USD after on one 6E, p 0.057, Holm 0.114, 54% wins, halves +0.082 / +0.035. Ordinary days: nothing (-0.3 ticks, 846 days). Second method (raw file, own London clock): +8.55 ticks, t 2.34: equal.
- **What the audit found (after the fact, 0 counted tests):** the euro falls 16:00-18:00 London on the last weekday of the month whatever the stock month did (t -2.77, 60% of days). Split by signal: after up months the "against" trade earns (t +2.96, 71); after down months it LOSES slightly (t -0.41, 29). So P2 is "short the euro for two hours after the month-end fix", not a give-back of a hedging push. Without the 3 best months t 1.70. Trading against the day's own 11:00-16:00 move: nothing (t -0.03).
- Neighbouring days (after the fact): the day before, the with-signal 11:00-16:00 move is +12.6 ticks (t 2.4, both halves); two days before, the euro rises 16:00-18:00 (t +3.7). About a dozen cuts were read, so these are leads to describe, not finds.
- **Verdict: P1 NOT SHOWN; P2 a thin LEAN whose mechanism reading failed its own split.** 12 trades a year, about 430 USD a year on one 6E if real. Not worth a forward log on its own.
- Next step tree: (a) the one clean way to settle it is the 6E years before 2016-09-16 (a held-out set, about 75 more month-ends if the file reaches 2010), with the question frozen as "short the euro 16:00-18:00 London on the last weekday", one look, on the user's go; (b) no go: parked.

## 7. Forward paper log (register row 507; frozen 2026-12-13 19:11 ET)
- **Rule as implemented** (`scripts/edge_plan/month_end_fx_fix_forward.py`, self-test 18/18): section 2's P2 only, through row 498's own functions (`mtd_signal`, `last_weekdays`, `table`): one full-size 6E AGAINST the sign of the ES month so far (through the prior close), in at the open of the first bar from 16:00 London, out at the open of the first bar from 18:00 London, on the last weekday of each month from 2026-12-31. A month with no side or no usable session is a frozen no-trade month. Cost 2.768 ticks, 6.25 dollars a tick.
- **Blind counts:** `public/forward_shadow_counts.json` key `monthEndEuroPaper` (counts only). No order, no setup row. The audit in section 6 (P2 is 'short the euro for two hours after the fix') is not a second rule here; the log follows the frozen P2 and counts long (after a down month) and short (after an up month) apart.
- **Read rule:** ONE read at 24 monthly paper trades or on 2028-12-31, whichever is first; a FORWARD look is logged first, a second read is refused. **NEGATIVE** = the mean under -40 dollars a trade after cost (about one standard error).
- **What each outcome leads to:** NEGATIVE -> autopsy in the register, the lead marked down, the log keeps running. Otherwise CONTINUE: it keeps logging. No order from this alone.
- **Known limits:** WAITING on fresh bars: Sierra stopped writing 6E on 2026-12-03 (stitched store and panel end 2026-12-02), and only the by-hand loader refreshes it; the log reports the month as waiting until the full session is in the file. Section 6 already calls P2 not worth a forward log on its own; 12 trades a year; 24 trades only catch a breakdown.
