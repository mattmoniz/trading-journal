# Design (hr-031 phase 1): GRIND_UP_LONG as a SHADOW setup that the model can use

User, 2026-11-30: "Will the grind up forward log feed the model" -> "Yea create a shaddow setup". Research: register row 221,
prereg docs/GRIND_UP_PREREG_20261130.md, explore look 651 (+0.226 U rest-of-day excess, 377 entries) and the sealed spend
look 656 (+0.201 U, 186 entries; not passed at the CI bar, size replicated). NOT a validated edge: a forward candidate.
SHADOW only: no Sim1 orders. Any later order use goes through the tournament's promote rule, hr-031, hr-073 and the user's go.

**Section 6 (the revision after the design critique) supersedes sections 2-4 wherever they differ.**

## 1. What it does

At every 1-minute bar close T between 10:00 and 15:00 ET, a live detector runs the frozen research rule (scripts/grind_up/
build_events.py): an r = 0.5 zigzag swing low is confirmed that is a STRICT higher low (close-based swing above the previous
confirmed low AND its bar's wick above the previous low bar's wick), it is the 2nd+ such low in a row (k >= 2), and the tape
is QUIET (sigma at T's bar below the median of sigma at the same clock minute over the prior 20 sessions). Each such event
becomes one active_setups row GRIND_UP_LONG, origin_status SHADOW, so it joins the candidate set every model judges
(scripts/fire_sim/extract_fires.mjs reads ACTIVE + SHADOW rows).

## 2. Parts

1. Detector (Python, parity by construction, hr-022): the builder's loop is refactored into a reusable walker
   (scripts/grind_up/build_events.py `GrindWalker.step()` + `quiet_table`); the batch main() and the live sidecar both call it.
   The refactor must reproduce scratch/grind_up/events.parquet exactly (all columns, all rows).
2. Live sidecar scripts/grind_up/grind_live.py (systemd user unit grind-live.service, like vacuum-live.service; health on a local
   port): history = NQ_minutes.parquet + sigma_live.parquet (both rebuilt nightly by scripts/msm/nightly.sh) through the
   previous session, walked once per day; today = minute bars from the live Sierra .scid ticks with the tick store's own
   reader (as scripts/msm/sidecar.py), sigma from events.sigma_series over the last 2 history sessions + today (EWMA span 30
   minutes, so the seed is forgotten after a few hundred minutes; the "before" value, as the stored sigma). Each minute:
   copy the history walker, walk today's closed bars, emit unseen events. Writes grind_live_events (ON CONFLICT DO NOTHING
   on trade_date + t_sec), with detected_at and late_sec; fills the tested-rule outcome (hold to the RTH close, no stop) after
   16:00 for the forward read.
3. Server service server/services/grindUpShadow.js (poll 5 s): each new event -> one active_setups row: GRIND_UP_LONG, status
   ACTIVE, origin_status SHADOW, suppression_reason SHADOW_ONLY_RESEARCH, fired_at = T (= the entry bar's start), entry =
   the close at T (market), stop = the new swing low's wick - 1 tick (the defended low), t1 = an unreachable placeholder (no
   target), expires_at = 15:55 ET (13:10 on early closes), fire tags as every service. Rows stack (1.8 events per grind
   session in research); no one-at-a-time rule for SHADOW rows.
4. Wiring (cv-076, the five places + one more): (1) resolveSetups.js: early-continue + the bar-walk stop / TIMEOUT_EXIT
   branch with tsCmp '>=' (fired_at is the entry bar's start); (2) setupExpiry.js structural-invalidation skip; (3)
   DESIGNED_TIMEOUT_EXIT_PREFIXES; (4) MARKET_ENTRY_PREFIXES (orderSweep) AND the fire_sim market-entry list, so the
   simulator fills at market, not as a resting limit (cv-126); (5) eligibility: never order-eligible (explicit SHADOW-only
   rule, not an accident of a missing status row); (6) scripts/fire_sim/tournament.py is_demoted_setup + b0_live_parity:
   'GRIND_UP_' demoted, so B0 keeps mirroring what Sim1 trades. Invariant in test_invariants.mjs that fails if any piece is
   dropped (copy of [26]).
5. Feeding the model: a tournament challenger "B0 + GRIND_UP_LONG" (the demotion lifted for this type only) queued in
   scripts/fire_sim/tournament_queue.json, scored forward on disagreed fires under the existing promote rule (including
   passes_both_directions). MODEL_CHANGELOG row (SHADOW + QUEUED challenger).
6. Forward read (frozen now): the tested rule (hold to close, no stop) and the shadow row (pullback-low stop, 15:55 exit) both
   logged; harm check at 60 events, read at 120 events or 6 months, whichever first; no peeking decisions before then
   (cv-006).

## 3. Known deviations from the tested rule (stated before any forward data)

- The shadow row has a protective stop at the new swing low's wick (the research held to the close with no stop) and exits
  at 15:55, not the 16:00 close. The no-stop outcome is logged beside it, so the forward read can use the tested rule.
- Live minute bars come from Sierra ticks, the research bars from the tick store built from the same files; the parity
  replay (below) measures any difference.

## 4. Checks before shipping (hr-031 phase 3 review-only pass after these)

- Refactor parity: events.parquet reproduced exactly.
- Live parity replay: the sidecar run minute by minute on stored ticks for at least 10 past sessions (cut at each t) must emit
  exactly the batch events of those sessions (T, k, quiet, swing, wick, u).
- Rolled-back INSERT dry run against the real schema; unit tests of buildInsert / expiresAt / the resolver branch; the
  invariant passes; the harness (cv-115) shows no order path for GRIND_UP_ rows.
- B0 replay before/after the demotion entry: identical (no new candidate taken by B0).
- Then: the user's go for the restart (server) and for enabling grind-live.service.

## 5. Open questions for the design critique

- Is the SHADOW origin + demotion + challenger the right way to make it "feed the model" without changing Sim1?
- Stop at the swing-low wick vs no stop: which should the shadow row carry for the tournament?
- Sigma / bar source parity risks (live ticks vs the nightly tick store; the nightly NQ_minutes being a day stale on Monday
  mornings or after a missed nightly run: the detector should fail closed, i.e. log nothing, if the history's last session
  is not the previous trading day).

## 6. Revision after the design critique (Opus xhigh review-only pass, 2026-11-30; applied before shipping)

The critique verified that no path turns a GRIND_UP_ row into an order: the entry sweep takes origin ACTIVE + status ACTIVE
only; the switch gate's SHADOW -> ACTIVE promotion skips `GUARD_%` reasons (and isPromotableShadowRow refuses GUARD_);
isOrderEligible now refuses GRIND_UP_ first, before both paths. It also confirmed that the B0 demotion is required, that
tsCmp '>=' is right, and that the stored sigma is the "before" value. Changes made:

1. Row shape: status SHADOW, origin SHADOW, suppression_reason GUARD_SHADOW_ONLY (not ACTIVE / SHADOW_ONLY_RESEARCH): the
   partial unique index on (trade_date, setup_type, status) exempts GUARD_% SHADOW rows, so a 2nd event of the day is not
   dropped (tested), and the row never shows as the dashboard's active setup or gets the 17:00 SESSION_CLOSED update.
2. Market entry: GRIND_UP_ added to orderSweep MARKET_ENTRY_PREFIXES (the one list extract_fires reads; no second list), so
   fire_sim fills it at market like the research entry (cv-126). The order path never sees the row (isOrderEligible).
3. The trade carries the TESTED rule: hold to the close, with only a CATASTROPHIC stop at entry - 4 U (outcome-blind
   random-walk touch rate before 15:55 on the 563 research entries' clocks: 3.7 percent; 2 U would be 27 percent). The
   swing-low wick stop (median 0.63 U from the entry; the lowest-close bar's wick sits above the pullback's true low in 61
   percent of entries) would stop most rows out and score an untested trade; it is logged as a VARIANT only
   (grind_live_events.min_low_to_close / wick_stop_hit, filled after the close).
4. Challenger: `grind_up_candidate` stays implemented=false. The engine cannot express it today (an unknown replaces_layer
   raises; allow_demoted is one boolean that would also lift VACUUM_EXP_ / OVN LONG / AMT_TELL_LONG). Before it can run: a
   `candidate_add` layer with a per-type allow list, counted as its own layer under the promote rule. GRIND_UP_ is not
   blind-masked (MASKED_BLIND is checked before DEMOTED and would hide it from the challenger too); whether its forward P&L is
   shown before the frozen read is a user decision (flag_decision).
5. Late events: an event detected or reaching the service more than 150 s after its bar closed gets NO active_setups row
   (grind_live_events.link_status SKIPPED_LATE), so fire_sim never treats it as on time (hr-013 / hr-016). It stays in
   grind_live_events for the forward read.
6. Resolver: for GRIND_UP_ the bar walk is bounded at expires_at (bars with ts < 15:55), so a resolve after an outage
   neither counts a stop after the exit nor takes a later bar's close.
7. fire_sim: GRIND_UP_ added to simExitModel TIMED_STOP_EXPIRY and to lag_classify SIDECAR_PREFIXES.
8. Live gates untouched: the post-win opposite-family reset and the same-type refire reset (acdRiskGates.js) exclude
   GRIND_UP_ rows, so Sim1's gates behave exactly as before.
9. Traces and audits (hr-001): grind_live_days holds one row per trade date (LOADED / DETECTING / DONE / NO_TICKS /
   STALE_HISTORY / ERROR); the msm nightly runs `grind_live.py --audit <date>` (live decisions vs a replay of the stored
   ticks with the same code), writing grind_live_days.audit_ok and scratch/grind_up/audit_latest.json, which
   detectorHealth.js shows (WARN on a mismatch). The sidecar's health port 8908 is in detectorHealth too.
10. Parity: (a) store replay, 12 sessions minute by minute: 15 / 15 events identical, none changed after emission, no false
    events on 3 quiet days; (b) replay through the LIVE reader (sidecar.live_session over Sierra .scid, the sidecar's contract
    rule), including the September roll week: see OPEN_THREADS / register row 221 for the result.
11. Labels: missed_fill_gap.py no longer counts GRIND rows as Sim1 order attempts; the phone page shows them as
    "SHADOW · RESEARCH ONLY". Invariant [26]'s accepted TIMEOUT_EXIT types now come from DESIGNED_TIMEOUT_EXIT_PREFIXES
    (it failed before this change on correct ODTE_ORB_ / OVN / VACUUM_EXP_ rows).

Stated deviations and expectations (before any forward data):
- RTH only; Globex untested (hr-002). Holiday CME sessions with NYSE closed are skipped live (10 of the 563 research entries).
- The quiet reference needs the same clock minute in all 20 prior sessions (rolling 20, min_periods 20), so after a half day
  the 13:00-15:00 minutes have no quiet flag for 20 sessions (51 percent of research 13:00-15:00 confirmations had none).
  After 11-27 and 12-24, expect almost no 13:00-15:00 events until late January; the event rate will look low.
- Exit 15:55 (13:10 on early closes) vs the research's 16:00 close; the tested outcome (to the RTH close) is logged.
- The weekly backtest_setup_status will write a display-only SETUP_STATUS row for the type; its switch unit
  (OTHER|UNCLASSIFIED|LONG|RTH) is unique today and would need its own family before any live use. Not in
  MARKET_MECHANICS_PREFIXES (that would make it roster-exempt and pull it into the Sim1 stepdown).
- Forward read: docs/GRIND_UP_FORWARD_PREREG_20261130.md.
