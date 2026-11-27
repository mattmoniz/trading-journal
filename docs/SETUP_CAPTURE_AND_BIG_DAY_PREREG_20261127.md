# Setup capture report card + big-move-day factors + "arming" rules: prereg DRAFT (2026-11-27)

Family `setup_capture_big_day_20261127`, register row 209. Status: DRAFT, awaiting Hydrogen High design critique (J152). No outcome read for this family.

## The user's idea (verbatim)
"Is there a way ... to check every setup we have against where it's fired in history and in shadow and see if it caught most of the whole move or how much of the total move it caught and what are the factors that are common on the bigger move days versus smaller move days and see if there's something there to help us arm setups. I feel we know a lot more now than we did way back when."

## Prior art (reuse, do not duplicate)
- J125 situation discovery (docs/SITUATION_DISCOVERY_PREREG_20261126.md): per-minute market-mechanics features on non-sealed tick history 2023-03..2025-05-16 + 2026-06-15..11-25, discovery/confirm date split.
- J123 univariate mechanics map (bar speed, acceleration, 30-min velocity z, relative volume) on fire_sim fires.
- Shadow fires by day type (docs/SHADOW_FIRES_BY_DAY_TYPE_PREREG_20261103.md): final day shape D / P / b / multi-hump (hindsight, descriptive).
- Confirmed day-level forecast: prior-close VIX1D/VIX top tercile -> bigger NQ day (claim iv_0dte_vix1d_nq_20261124).
- Today's results: OVN lock VIX split (Amendment 7), relative volume / bar-rate splits (descriptive), OVN run-ups peak just after the RTH open, major pivot / ODTE_ORB win alone and dislike locks (J142/J139), exits overall are not the edge (row 175 / J110-J115).

## Draft design (for critique; nothing frozen)
Part 1 CAPTURE REPORT CARD (descriptive): every fire_sim fire 2026-07-09..11-25 (real ACTIVE and SHADOW separately; blind streams masked; cluster primaries; cv-051) plus the setups with a validated long replay (OVN J119, MAJOR_PIVOT J142, ODTE_ORB recon) on non-sealed history. Per fire: available favourable move (a) within its designed horizon and (b) to the session end; captured $ ; capture % ; giveback (peak open profit minus banked). Per setup x session: median capture, share of fires catching >= 50% of the available move, left-on-table vs giveback profile.
Part 2 BIG-MOVE vs SMALL-MOVE DAYS: day label = realized session range / ADR20(t-1) (hindsight label is fine for the target). Candidate PRE-SESSION / EARLY-SESSION factors only (causal at a fixed decision time): VIX1D/VIX tercile (v2), VX term-structure regime, overnight range and relative volume, gap vs prior close / value area, prior day type, opening-range size by 10:00, early bar rate (time-of-day normalized), economic event days (event_calendar), day of week. Fit on the older half of non-sealed days, evaluate on the newer half (J125 split), report which factors separate big vs small days beyond VIX1D/VIX alone.
Part 3 ARMING (only after 1-2): for setups whose capture is low on big days and high on small days (or the reverse), test pre-registered management switches on the combined B0 replay (hr-073): predicted-big day -> trail instead of fixed target (post-target, cv-035) for setups that left money on big days; predicted-small day -> quicker target / stand down for setups that gave back on small days. Controls: same switch on random days; same switch always on; placebos; RTH / Globex separate.
Traps: no outcome-derived arming (the day label is only the target); no targets from the same fires' MFE (cv-022); real vs shadow separate; sealed window never read; Holm over counted cells.
