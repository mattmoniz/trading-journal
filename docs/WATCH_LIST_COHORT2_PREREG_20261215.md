# Watch list scoreboard, cohort 2 (register row 578, phase B)

**Frozen 2026-12-15, before any member's forward session exists (the first counted session is dated 2026-12-16 or later).** Forward logger `scripts/edge_plan/watch_list_c2_forward.py` (selftest 29/29); scoreboard `scripts/edge_plan/watch_list_scoreboard.py` (selftest 24/24, cohort 1 output byte-identical, see section 6). Family per member `watchlist_<key>`, one FORWARD look each, ref `watchlist_<key>_c2`, logged by `register --cohort 2` (Claude runs it after the audit; the worker did not).
The user, 2026-12-14: "a bigger watch list is good too". Paper only: no order, no seat, no setup row. Promotion stays on the user's word. Cohort 1 (docs/WATCH_LIST_SCOREBOARD_PREREG_20261215.md) is frozen and untouched.

## 1. Frozen design choices

1. **Cohort 2** is the seven members below, fixed at registration. q = 0.10, equal weights, K = 7, so each member's bar is K / (q w_i) = 7 / 0.10 = **70** (`evidence.cohort_bars`). The family-wise error holds under any dependence; the three NQ report-day members overlap on the same days and stay three members anyway. A lead added later goes to a NEW cohort. `log` refuses to run if the code's member list differs from `members_c2.json`; `register` refuses a second run per cohort.
2. **Unit, shape, ledger, flag, blindness:** exactly cohort 1's (its prereg sections 1, 3, 4): one value per EVENT SESSION = the counted outcome in net dollars on one contract after the lead's own house cost, fires of one session summed (cv-025); shape `symmetric_or_right` for every member; no placebo; one FORWARD look per member at registration; the first night a member's verdict is PASSED a HIGH `flag_decision` is written once (slug `watchlist_crossed_<key>`, text names cohort 2 and this prereg). A crossing = a HIGH decision to the user. Nothing else happens: no seat, no order, no size change. Only sessions, fires, status and verdict leave the scoreboard (never a P&L, mean, t, win rate or e-value).
3. **Shape, one line per member:** all seven are `symmetric_or_right`. None has a fixed profit target smaller than its stop (`payoff_shape_from_exit` would not return `left`): the four report-day members and the two gold members exit on a clock with a 0.25 ADR20 stop and no target; the after-hours member has no stop and a clock exit; VWAP15 exits on a reversal or the close with no target.
4. **n_max (sessions)** = 24 months x the member's own study event rate (the study's counted windows 2016-10..2025-05, about 8.65 years), floor 20 (hr-008). These trackers have no pre-registered forward read of their own, so cohort 1's "the lead's own read N" does not exist; n_max only decides PARKED and does not change the bar.
5. **Forward only:** the logger counts only sessions dated 2026-12-16 or later and asserts it. Bars before 2026-10-01 are never read (warm-up only from 2026-10-01; the explore years and the held-back months stay closed, as in every forward log).
6. **A missing event date is NO_DATA, never a guess; a missing bar source is NO_SOURCE (printed, never downloaded).** An event day is stored only once the bars reach its exit time; a stored session is never rewritten (frozen at first insert); `log` is idempotent.

## 2. The seven members (frozen definitions, word for word from the brief)

| key | row | rule (as studied) | study script it imports from |
|---|---|---|---|
| `nq_after_hours_against` | 546 | On the study's own event days (a big 15:59->16:58 reaction, `AH.events`), 1 MNQ AGAINST that move, in at the 18:05 open, out at the 09:24 close of the next session. | `scripts/edge_plan/nq_after_hours_overnight.py` (its `table(..., side_mode='against')`, `AH.*`) |
| `vwap15_nq` | 571 / 503 | The authors' 15-minute VWAP trend rule, 1 MNQ, unchanged as in row 503. | `scripts/edge_plan/authors_other_rules.py` (`vwap_trend(g, idx, 15)`); prereg `docs/AUTHORS_OTHER_RULES_PREREG_20261213.md` |
| `gold_ppi_0930` | 573 | PPI days: 1 MGC WITH gold's own 08:30-08:35 reaction, in 08:36, stop 0.25 ADR20, out at the 09:30 close (the 09:30-exit variant). | `scripts/gold_crude/gold_ppi_reaction.py` |
| `gold_cpi_against` | 573 | CPI days: 1 MGC AGAINST the 08:30-08:35 reaction, in 08:36, stop 0.25 ADR20, out 10:30. | same script, CPI dates |
| `nq_news_reject` | 575 | The REJECT arm: CPI / NFP / PPI days; a move that left the 08:00-08:29 range and is back inside at 08:45 -> AGAINST it, in 08:46, stop 0.25 ADR20, out 10:30. | `scripts/edge_plan/nq_release_acceptance.py` |
| `nq_news_out0925_against` | 576 | The OUT0925 arm turned AGAINST (row 576 found 'with' at -$31.98, t -2.11): price outside the 08:00-08:29 range at 09:25 -> AGAINST it, in 09:26, stop 0.25 ADR20, out 10:30. | `scripts/edge_plan/nq_release_pro_acceptance.py` |
| `nq_news_on_range_against` | look 1522 | Report move broke the overnight range during 08:30-09:29 and is still beyond it at the 09:34 close -> AGAINST at 09:35, stop 0.25 ADR20, out 10:30; non-gap days only. | `scripts/edge_plan/nq_news_on_range_audit.py` (`trades`) |

Dollars (cohort 1's convention, `pts x $/pt - cost`, each constant read from the study's own module): NQ after-hours `AH.spec()` ($2 / pt, cost 2.00); VWAP15 `NB.spec('NQ')` ($2 / pt, 2.00 a trade); gold `PR.USD_PT` x `PR.COST` ($10 / pt, 3.60, MGC); the three report-day members `NA.USD_PT` x `NA.COST` ($2 / pt, 2.00). pts = the points of the trade AS TAKEN (positive = profit); a logged row stores day, side, entry, exit (= entry + side x pts, the stop price or the clock price), pts, gross, cost, net, counted, status, `rule_sha`.

## 3. Data sources, event dates, status per member

| key | bars | event days | status when frozen (2026-12-15) | n_max |
|---|---|---|---|---|
| `nq_after_hours_against` | nightly NQ store `scratch/quant/roll/stitched_1m_NQ.parquet` from 2026-10-01 | the study's own `AH.events` (range of 16:00-16:14 above the 90th percentile of the previous 250 usable sessions, at least 120) | **WARMING: 51 usable sessions of 120.** `AH.events` has no threshold before 120 usable sessions, so there are NO event days until about late March 2027. Not NO_SOURCE (the bars are there); a consequence of the 2026-10-01 rule (section 5, call 1). | 56 (28 a year) |
| `vwap15_nq` | nightly NQ store through row 501's grid loader (`noise_band_forward.load_window`) | every full NQ session (a session counts once it is over) | OK; first counted session 2026-12-16 | 500 sessions (two years x ~250); one row per trade, summed per session |
| `gold_ppi_0930` | forward gold store (`gold_month_forward.build()` under the shared flock, as `gold_auction_forward`) | PPI dates `scripts/gold_crude/data/ppi_release_dates.csv` | **NO_DATA: the file ends 2026-12-15; zero PPI dates on file for 2027.** No date is guessed. The csv is read fresh each run: when the BLS 2027 dates are added (release 08:30 ET) they are picked up. | 24 (12 a year) |
| `gold_cpi_against` | forward gold store | CPI in DB `event_calendar` | OK: 12 forward dates on file, first 2027-01-13, 2027-02-11, 2027-03-10 (last 2027-12-10) | 24 (12 a year) |
| `nq_news_reject` | nightly NQ store from 2026-10-01 | CPI + NFP from DB `event_calendar` (first 2027-01-08, 2027-01-13, 2027-02-05, 2027-02-11, 2027-03-05, 2027-03-10) + PPI csv | OK on CPI + NFP only (24 forward dates); PPI part NO_DATA as above | 20 (study 8.3 a year x 2 = 17, floor 20) |
| `nq_news_out0925_against` | same | same | same | 55 (27 a year) |
| `nq_news_on_range_against` | same | same | same | 28 (14 a year) |

Checked 2026-12-15 (`watch_list_c2_forward.py dates`): CPI 12 and NFP 12 forward dates on file (2027-01 / 02 / 03 present for both); PPI 0. No member is NO_SOURCE: the NQ store and the gold store both exist on this machine and both were read by the dry run.

## 4. How AGAINST is computed without re-implementing a study

Three study functions already trade AGAINST (`nq_after_hours_overnight.table(side_mode='against')`, the REJECT arm of `nq_release_acceptance.trades`, `nq_news_on_range_audit.trades`) and are called as they are. Two study functions only trade WITH the move (`gold_ppi_reaction.trades` for gold CPI, `nq_release_pro_acceptance.trades` for OUT0925). Rows 573 / 576 described "against" as the negative of the WITH outcome, with the WITH stop on the wrong side. The frozen definitions above say AGAINST with the stop 0.25 ADR20 against the position, so the logger runs the SAME study function on the path REFLECTED about the entry price (`reflect()`: every bar from the entry bar to 16:00 ET goes p -> 2 pe - p, high <-> low; everything the study reads before the entry, including `pe` itself, is untouched). The study's with-trade on the reflected path equals the against trade on the real one, its stop lands on the correct side, and no rule is copied. The selftest checks it against hand-walked against trades (no stop, stopped, gives back; and OUT0925 the same).

## 5. Judgment calls beyond the brief (stated, not hidden)

1. **Warm-up from 2026-10-01 only.** `AH.events` needs 120 usable sessions of the 16:00-16:14 range to have a threshold; 51 exist from 2026-10-01. The after-hours member therefore produces no event until about late March 2027. A range-only warm-up from the held-back months (2025-05-17 onward) would start it at once, but it reads the closed months; that needs the user's go and was not done.
2. **PPI has no 2027 dates**, so `gold_ppi_0930` is NO_DATA and the three NQ report-day members run on CPI + NFP only until the PPI dates are added. Nothing guessed.
3. **Reflection** for the two WITH-only study functions (section 4) instead of editing a frozen study script.
4. **Rows:** a "no trade" day (the study function did not trade it, the other arm traded it, a gap day for the 1522 member, a contract change, a missing bar) is stored with `counted = False` and a status, so it is frozen once and never a zero. VWAP15 stores one row per trade (a reversal is a trade), summed per session by the scoreboard.
5. **Entry price of the 1522 member** is read with the study's own `P(d, 09:35)` (its `trades()` returns no entry); the points come from the study's own `x1030`.
6. **n_max rule** (section 1, point 4): 24 months at the study's own event rate with a floor of 20. The 1522 member's "row" in the board is its look id (1522), not a register row.
7. **No counts file** (`public/forward_shadow_counts.json`) is written for cohort 2: the board `public/watch_list_c2.json` is the one blind output.

## 6. Verification at hand-over

- `watch_list_c2_forward.py selftest`: 29 of 29 (synthetic only). `watch_list_scoreboard.py selftest`: 24 of 24 (15 old checks unchanged).
- Cohort 1 unchanged: `dry --cohort 1` is byte-identical to the pre-edit `dry`; the full cohort-1 board JSON (real loaders and look ids, scratch hidden dir, fixed date) is byte-identical before and after the edit.
- `dry` and `log` ran on the real stores: every member prints its counts and status only (7 members, 0 sessions, as expected on 2026-12-15).
- Not done by the worker, by instruction: `register --cohort 2`, any commit, any look, any wiring into the nightly job.

## 7. Flag rule and outputs

- Verdicts (`outcome_gate`): PASSED when the member's e-process reached 70; PARKED when its sessions reached n_max without crossing; NOT_DECIDED otherwise; NO_DATA when the log is missing or empty.
- `log` writes `public/watch_list_c2.json` (a plain `log` runs every registered cohort). Nightly wiring of `watch_list_c2_forward.py log` (before the scoreboard) is Claude's step after the audit.
