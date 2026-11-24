# Six-week calendar cap on Sim1 forward tests (amendment, 2026-11-23)

**Why.** User, 2026-11-23: "I'm also wondering if we wait 3-6 months for no specific reason. I'm thinking six weeks tops since we're not firing live anyway. What's the point of the wait." The read points in the frozen preregs are fill counts (30 / 60 resolved fills), not dates. For the slow setups (0-1 fill a day), a fill count means months. Sim1 is fake money. A Sim1 decision (keep it on the order list or take it off) is cheap and reversible, so it doesn't need the full fill count. A real-money decision does.

**Fixed now, before any result is seen.** Every Hidden-Result Sim1 stream (A30 / A30b / A30c / A30d) is still blind on this date. Nobody has seen any stream's P&L. So adding a calendar stop now is a legitimate amendment, not a peek. The later-entry, Hold-Winners, Tighter-Stop and Skip-in-Calm-VX shadow tests are counts-only too, and the same reasoning applies.

## The rule

1. **Cap date: Monday 2027-01-04** (six weeks from 2026-11-23). A test that reaches its own frozen read point earlier is read then, as before. The early-stop (futility) checks of J25 also stay as they are.
2. **At the cap, every test still running gets the sorting below.** Nothing else about the test changes. Its frozen statistic, halves and Holm rules still apply at its own planned read.
3. **Sorting at the cap (REVISED 2026-11-23 after the Hydrogen J32 review, before any data was seen):** the cap read does NOT unblind a passing stream, so there is no second look on a stream picked for lucky early noise.
   - **Fewer than 20 broker-filled entries:** decided on the COUNT alone (no P&L read). **TOO RARE TO JUDGE IN SIX WEEKS**: off the Sim1 order list, still logged in shadow, not a retirement null (co-025 needs powered nulls).
   - **20 or more broker-filled entries:** a **futility-only** check with the same boundary and machinery as the J25 early-stop checks (one-sided, no early success). It runs as a blind computation that prints only CONTINUE or STOPPED FOR FUTILITY. STOPPED: off Sim1, recorded as a claim, and a co-025 powered null only if its MDE meets the bound. CONTINUE: stays on Sim1, **still blind**, until its original planned read.
   - Any J25 futility look that falls before the cap runs on its own schedule. A stream already stopped by J25 is not re-read at the cap.
4. **Real money is unchanged.** Moving any setup toward real money (promotion ladder, docs/PROMOTION_LADDER_PREREG_20261122.md) still needs its full original planned N, both halves, and the user's go. The cap only speeds up Sim1 decisions.

## Covered tests

| Plain name | Identifier | Planned read | Resolved fills 2026-11-23 (counts only) |
|---|---|---|---|
| Hidden-Result Sim1 Tests | A30 / A30b / A30c / A30d (12 streams, `SIM_FORWARD_TEST` in server/services/setupEligibility.js) | 30 or 60 fills | broker-FILLED entries (scripts/lib/simForwardTestSummary.mjs definition): GLOBEX_VWAP_FADE_SHORT 20 (32 incl. 12 unfilled expiries), MAJOR_PIVOT_DEFENDED_BREAK_SHORT 7 (9 incl. 2 unfilled), FLOOR_R1_FADE_SHORT_OVERNIGHT 5, STOP_SWEEP_LONG 5, FLOOR_PIVOT_FADE_SHORT_OVERNIGHT 4, IB_HIGH_FADE_SHORT 2, STOP_SWEEP_SHORT 2, OPEN_DRIVE_LONG 1, PD_SESSION_MID_FADE_SHORT_OVERNIGHT 1, others 0 |
| Wait-to-Enter Test | docs/LATER_ENTRY_SHADOW_PREREG_20261122.md | frozen N | see forward_variants_counts.json |
| Hold-Winners Test | docs/TRUN_EXIT_PREREG_20261122.md | frozen N | same |
| Tighter-Stop Test (Liquidity Pull) | docs/VACUUM_TIGHT_STOP_SHADOW_PREREG_20261122.md | frozen N | same |
| Skip-in-Calm-VX Test (Failed Sweep Reversal) | docs/FSR_CONTANGO_SKIP_SHADOW_PREREG_20261123.md | frozen N | same |
| 60-Min Move Watch | H60 | its own gates | counts only |

The 20-fill threshold counts broker-FILLED entries since deploy, as scripts/lib/simForwardTestSummary.mjs does (corrected per J32; the first draft wrongly counted unfilled expiries). The shadow tests (later-entry, Hold-Winners, Tighter-Stop, Skip-in-Calm-VX) keep their own 60-session / 2027-01-08 frozen caps from their preregs; this cap only moves their futility-only read earlier, to 2027-01-04.

## Wiring

- Due-date flag: `flag_decision.mjs` slug `forward_test_six_week_cap_read_20270104`.
- The 2027-01-04 step unblinds nothing: counts plus a blind futility computation that prints only CONTINUE / STOPPED (ledger look first, hr-023). Each stream unblinds once, at its original planned read.

## Note 2026-11-23 ~21:10 ET (user keep-list: "Remove extras from live sim1")
Six streams switched OFF Sim1 early (`sim1: false` in SIM_FORWARD_TEST; still in the map, so their results stay blind): FLOOR_PIVOT_FADE_SHORT_OVERNIGHT, MAJOR_PIVOT_DEFENDED_BREAK_SHORT, VALUE_AREA_RESPONSIVE_SHORT, PD_SESSION_MID_FADE_SHORT_OVERNIGHT, CAM_S1_FADE_LONG, FLOOR_R3_FADE_SHORT. They are read at the 2027-01-04 cap with the fills they have (most will be TOO RARE). Kept on Sim1: IB_HIGH_FADE_SHORT, STOP_SWEEP_LONG / SHORT, GLOBEX_VWAP_FADE_SHORT, OPEN_DRIVE_LONG, FLOOR_R1_FADE_SHORT_OVERNIGHT. Added: PD_LOW_FADE_SHORT (A30e, read at 30, counted from the 21:05 ET restart).
