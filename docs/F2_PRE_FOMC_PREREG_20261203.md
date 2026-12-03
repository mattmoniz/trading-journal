# F2 pre-FOMC drift: long ES in the 24 hours before a scheduled Fed decision. Prereg FROZEN (2026-12-03 13:09 ET)

Family `f2_pre_fomc_20261203`: quant toolkit plan family F2 (docs/QUANT_TOOLKIT_DESIGN_20261203.md sections 5, 12.3, 13). Bucket:
PERSONAL (held through the 17:00 halt, 1 MES); a same-day PROP form is reported only. The user said after the busy-down stop (12-03):
"You can start a new test if there's one for you to do". Gemini is paused (memory feedback_pause_gemini), so the critique is Claude's own
(section 8). Runner `scripts/quant/f2_pre_fomc.py`, selftest 7/7 (`scratch/quant/f2/selftest.log`).

## 1. Why
- Lucca & Moench (2015, J. Finance): US stocks rose ~0.49% on average in the 24 hours before scheduled FOMC announcements (1994-2011),
  about 80% of the equity premium over the period. Mechanism: risk resolution / positioning before the release.
- Later work reports it weaker or gone after ~2015 (e.g. Kurov, Wolfe and Gilbert 2021). The honest prior is a likely null; the
  test is cheap and decides it on our data, after costs, against the ordinary drift of the same hours.
- Plan status: F2 was deferred (fails the speed check on 2016-2025 alone). With the 2010-2016 vault it is decidable (section 5).

## 2. The rule (fixed from the paper; nothing tuned)
- Events: SCHEDULED FOMC decisions only (`scripts/quant/data/fomc_scheduled_2010_2025.csv`, 122 rows 2010-2025-05: Fed historical pages
  2010-2015 fetched 12-03, `scripts/stat_model/data/event_calendar_2016_2022.csv`, `event_calendar` 2023+). Unscheduled calls excluded.
- Release clock: 2013+ 14:00 ET; before 2013 14:15, or 12:30 on press-conference days (Fed practice). Checked outcome-blind on 12-03
  by the ES release-minute VOLUME spike (no prices read): 2013+ spike at 14:00, 2010 at 14:15, 2011-12 press days at 12:31-12:33.
  The 2011-2012 bars stamp the spike 1-3 minutes late (one at 12:28): a 15-minute buffer makes that irrelevant.
- TRADE: long 1 MES at (release - 15 min) on the session before the decision day, exit at (release - 15 min) on the decision day.
  Price at clock t = close of the last bar stamped in [t-5, t-1] (cv-118). Same contract at entry and exit, else ineligible.
- x = (log return - round-trip cost) / sigma20. Cost: PERSONAL MES round-trip commission + 1 tick each side
  (`scripts/quant/evaluate.py instrument('ES', 'PERSONAL')`). sigma20 = sd of the 20 daily ES returns (panel, roll-adjusted) ending the
  session before entry: known at entry. Raw % and era dollars reported beside it.

## 3. Data
- Stitched front-month minutes `scratch/quant/roll/stitched_1m_ES.parquet` (roll_full.py, weekend / holiday prints removed, J215), loaded
  only up to the stage's last date (parquet filter): the sealed year 2025-05-17..2026-06-14 never loads (asserted).
- Outcome-blind counts (12-03): modern 69 events (69 eligible ES; NQ 67, 2 with a roll inside); vault 52 (52 / 52).

## 4. Stages (each opened once; look logged before any return)
| Stage | Dates | Events | Role |
|---|---|---|---|
| Modern | 2016-09-09 .. 2025-05-16 | 69 | opened at the freeze; FLOOR below |
| Vault | 2010-03-11 .. 2016-09-08 | 52 | user's go per use; only if the floor passes |
| Sealed | 2025-05-17 .. 2026-06-14 | - | not used |
FLOOR / futility (lesson of row 263, where a ~0 modern window still left the vault open): STOP, NOT SHOWN, vault closed, unless the
modern mean x > 0 AND its bootstrap p <= 0.20. So a pass can never rest on 2010-2016 alone.

## 5. PASS rule (ONE test, ES, modern + vault pooled; 121 events)
1. stationary bootstrap p(mean x > 0) <= 0.05 (`validate.stationary_boot_p`, mean block 1: events are ~6 weeks apart);
2. matched placebo p <= 0.05: each event is replaced by a random NON-event session with the same weekday and clock, within +-63 sessions,
   not adjacent to a decision (10,000 draws, pooled sums). So a pass beats the ordinary drift of the same hours in the same era;
3. the modern floor (section 4) passed.
Power (selftest, t(5) noise, 73 + 50 events, full rule incl. floor): 0.99 at the published 0.45 sigma, 0.74 at half, 0.27 at a
quarter; false pass 0.03 at zero.

## 6. Reported, never gating
- NQ, same rule, with its own placebo p. PROP form: MES 09:35 -> release-15 on the decision day (Lucid-legal), with its placebo p.
- By era: 2010-11 (inside the paper's sample), 2012-15, 2016-19, 2020-25; pooled ex-2010-11. Raw %; era dollars per MES trade.
- Deflated Sharpe at n_trials 1 and at the nq_es_10y_2016_2025 domain look count.

## 7. Next-step tree
- PASS: a forward SHADOW log of the frozen rule (8 events a year: counts only to the user, scored with e-values); a PERSONAL-bucket
  check of size and drawdown at $4k (1 MES ~ $30k notional: a 2-sigma window move is ~$600); no live orders without the user's go.
- NOT SHOWN (floor or pooled): PARKED with the detectable size; the sealed year is not spent (co-025: a 2nd pre-registered null retires).
- Turn-of-month (the other F2 half) stays DEFERRED: ~180 events, minimum detectable ~0.37% per 4-day window vs a likely 0.2-0.3%.

## 8. Claude's own critique (Gemini paused) and what changed
1. Published-sample overlap: 2010-11 is inside Lucca-Moench's sample -> by-era and ex-2010-11 reported; the modern floor carries weight.
2. Decay literature -> stated prior; the floor stops at the modern window if it is gone (vault not spent).
3. Drift confound (stocks rose 2010-2025) -> matched same-hours placebo, not mean > 0 alone.
4. Release times not stated on the Fed pages -> volume-spike check + 15-min buffer; the 2011-12 stamp lag is inside the buffer.
5. Volatility regimes (2020, 2022) -> x scaled by sigma20 known at entry; raw % reported.
6. Rolls -> same contract required (0 ES events lost).
7. Multiplicity -> ONE primary (ES, PERSONAL); NQ and PROP forms reported only; the family joins the nq_es_10y_2016_2025 domain group.
8. Turn-of-month not bundled (fails the speed check), so it adds no hidden test.

## 9. Change log
- 13:09 ET: drafted and FROZEN by Claude under the user's standing go ("You can start a new test if there's one for you to do"), after
  the 7/7 selftest and the outcome-blind counts. No return of any window read before the freeze. The vault still needs the user's go.

## 10. Result (post-freeze; nothing above was changed)
- Modern (look 817, 13:10): ES 68 events, mean x +0.153 sigma (boot p 0.050), raw +0.22% / event; matched placebo p 0.23; 2016-19 ~0,
  2020-25 +0.25. Floor passed.
- Vault (look 818, 13:17, user "Open it"): ES 51 events, mean x -0.092 (p 0.83), raw -0.007% / event, win 37%; 2010-11 (inside the
  paper's sample) -0.24 on 15, 2012-15 -0.08.
- POOLED VERDICT: NOT SHOWN. 119 events, mean x +0.048 sigma (boot p 0.25), matched same-hours placebo p 0.39; ex-2010-11 +0.086
  (p 0.11). Reported: NQ modern +0.31 / vault -0.15; PROP same-day form negative in both stages.
- Post-look checks (no new outcome): all 242 entry / exit prices lie inside the independent daily panel's session high-low on the same
  contract (scratch/quant/f2/integrity.py). The deflated Sharpe printed NaN (one event per stage has no sigma20: the panel starts days
  before it); recomputed on the 119 valid events: 0.75 at n_trials 1, 0.03 at the 105 domain looks. The frozen runner is not edited.
- 1st powered null (the test detected ~0.23 sigma, ~0.25% per event, 74% of the time). PARKED; the sealed year is not spent (co-025).

