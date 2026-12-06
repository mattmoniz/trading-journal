# Pre-registration (FORWARD; written 2026-11-30 before any forward outcome exists): the grind-up rule on live sessions

Family `grind_up_20261130`, register row 221. The research rule (docs/GRIND_UP_PREREG_20261130.md, frozen) gave +0.226 U
(explore, look 651) and +0.201 U (sealed, look 656) rest-of-day excess over the same-clock long baseline: the size replicated
but neither window cleared its CI bar, and the sealed year is now spent. Forward live sessions are the only new evidence.
The live detector is scripts/grind_up/grind_live.py (SHADOW only; docs/GRIND_UP_SHADOW_SETUP_DESIGN_20261130.md). Results go
to OPEN_THREADS, the claim and the register row, not into this file.

## 1. Population

Every grind_live_events row from 2026-11-30 on (the LIVE detector's decisions, including events whose active_setups row was
skipped as late), on NYSE sessions. Sessions whose nightly audit failed (grind_live_days.audit_ok false) are reported and the
read is run with and without them; the primary keeps them (the live decision is what the model would have seen).

## 2. Outcome and statistic (the research's, unchanged)

M_day = (RTH close - close at T) / u_T (grind_live_events.m_day). EXCESS = M_day minus the same-clock baseline = the mean of
the same quantity from that clock minute over ALL forward RTH sessions in the window (computed by scripts/grind_up/read.py
from NQ_minutes + sigma_live, never from grind_live_events alone). 1-day block bootstrap, 5,000 draws, seed 642. Reported:
USD per entry on the tested rule (usd_no_stop), the shadow row's own resolution (catastrophic 4 U stop, 15:55 exit), the
wick-stop variant (wick_stop_hit), 60-minute excess, events per session, top-5-day share.

## 3. Reads (each logs a FORWARD ledger look first, hr-023)

- HARM CHECK at 60 events: informational only (no decision on the edge). If the mean excess is below -0.20 U AND its 80
  percent CI upper bound is below 0, tell the user (the setup stays SHADOW; nothing trades it).
- DECISION READ at 120 events or on 2027-06-30, whichever comes first: PASS iff the mean excess > 0 with the one-sided 90
  percent bootstrap bound above 0 AND > 0 in both chronological halves AND USD per entry > 0. (One-sided 90 percent because
  the direction and size were stated twice before; the earlier windows are NOT pooled into the test.) Reported, not
  gating: the inverse-variance pool of explore, sealed and forward.
- No other look at forward outcomes before these reads (cv-006). Status reports give event COUNTS only until the read.

## 4. Next-step tree

- PASS -> the tournament challenger `grind_up_candidate` gets its engine support (candidate_add layer) and competes under the
  promote rule; any Sim1 use only through hr-031, hr-073 and the user's go.
- NOT PASSED -> parked with all three windows reported (co-025: a powered null needs MDE <= 0.015 ADR20; this is not one).
- Harm flag -> the user decides whether the shadow log continues.

## 5. Facts before any forward data

Expected rate about 0.7 events per session, lower until late January (the quiet reference has no 13:00-15:00 flag for 20
sessions after the 11-27 and 12-24 half days). At SE about 0.2 U for 120 events, the decision read detects about 0.26 U at
80 percent power (one-sided 90 percent): roughly the research size. Live detector started 2026-11-30 10:21 ET.

## Amendment 1 (2026-12-01 07:10 ET, the user's go on flag grind_quiet_early_close_bug_fix_20261130; appended, the text above is unchanged)

Written before any forward outcome was read: the forward log had 0 events (11-30: 0 live, 0 replay, audit ok), no forward look exists.

- **Quiet flag fixed.** `build_events.quiet_table` required all 20 prior sessions to have a sigma at the same minute (`min_periods=20`), so
  every half day (no 13:00-15:00 minutes) blanked the afternoon quiet flag for the next 20 sessions. Measured outcome-blind on 829 sessions
  (2023-03..2026-06): no flag on 22.3% of traded 10:00-15:00 minutes and 50.4% of 13:00-15:00 minutes. The rule is now `min_periods=10`
  (at least 10 of the 20 prior sessions): 1.2% / 1.2% (the remainder is the first 20 sessions of history). The fewest sessions with
  13:00-15:00 values in any 20-session window is 13, so 10 never blanks the flag after a half day. The median itself, the 20-session
  window and every other part of the rule are unchanged. Section 5's "lower until late January" no longer holds.
- **Population restarts.** The forward population is every grind_live_events row from **2026-12-01** on (the live detector was restarted
  on the fixed code at 07:05:47 ET, before the 10:00 window; the nightly audit replays with the same code). 11-30 is excluded: its live decision was 0 events, but its one k >= 2 candidate (13:19) had no quiet flag, so under the fixed rule it might have been an entry; it is left out rather than re-decided after the fact (its outcome was not looked at).
- **Not comparable without saying so.** The explore (look 651) and sealed (look 656) numbers were computed under the old flag, which dropped
  about half of afternoon entries. The reported-only inverse-variance pool in section 3 therefore mixes two definitions; it is reported with
  that note, and the forward DECISION READ (forward rows only) is unaffected. `scripts/grind_up/es_context.py` (row 225, ES) shares the
  function: any re-run after today uses the fixed flag and must say so.
- Reads, thresholds, statistic and next-step tree: unchanged.

## Amendment 2 (2026-12-06 06:48 ET: Sim1 orders as a trial; written before any forward outcome is read; the text above is unchanged)

State when written: 9 signals logged in 5 sessions (2026-11-30 to 2026-12-04); no forward outcome has been read by
anyone (counts only). The user, 2026-12-06 ~06:40: "Can we try this out?", then chose to put the grind-up on Sim1 as a
trial. Section 4 said any Sim1 use comes only after a PASS, through the tournament challenger. That line is amended on
the user's word:

- `GRIND_UP_LONG` sends one MNQ market order on the SIMULATED account for the day's first on-time signal (design
  `docs/GRIND_UP_SIM1_TRIAL_DESIGN_20261206.md`, register row 336). It is a trial, not a promotion: the rule has not
  passed a test.
- **Nothing about the judgment changes.** The detector, the event log (`grind_live_events`), the outcome, the statistic,
  the harm check at 60 signals and the decision read at 120 signals or 2027-06-30 are as written above. The read uses the
  event log and the minute bars, never the Sim1 fills, so no order can change it.
- Sim1 results of the type stay hidden like the log's: counts, entry time and fill gap only.
- The trial seat ends at the six-week cap (2027-01-18) unless the user keeps it. No result is read at the cap.
- The PASS and NOT PASSED branches of section 4 are unchanged, except that on NOT PASSED the Sim1 orders stop too.
