# Six-week calendar cap on Sim1 forward tests (amendment, 2026-11-23)

**Why.** User, 2026-11-23: "I'm also wondering if we wait 3-6 months for no specific reason. I'm thinking six weeks tops since we're not firing live anyway. What's the point of the wait." The read points in the frozen preregs are fill counts (30 / 60 resolved fills), not dates. For the slow setups (0-1 fill a day), a fill count means months. Sim1 is fake money. A Sim1 decision (keep it on the order list or take it off) is cheap and reversible, so it doesn't need the full fill count. A real-money decision does.

**Fixed now, before any result is seen.** Every Hidden-Result Sim1 stream (A30 / A30b / A30c / A30d) is still blind on this date. Nobody has seen any stream's P&L. So adding a calendar stop now is a legitimate amendment, not a peek. The later-entry, Hold-Winners, Tighter-Stop and Skip-in-Calm-VX shadow tests are counts-only too, and the same reasoning applies.

## The rule

1. **Cap date: Monday 2027-01-04** (six weeks from 2026-11-23). A test that reaches its own frozen read point earlier is read then, as before. The early-stop (futility) checks of J25 also stay as they are.
2. **At the cap, every test still running is read with the fills it has**, using its own frozen test statistic and its frozen halves / Holm rules. Nothing about the test changes except when it is read.
3. **Sorting at the cap:**
   - **20 or more resolved fills:** normal verdict. A pass at a short read is labelled **PROVISIONAL PASS (short read, n = X of the planned Y)**. The setup stays on Sim1 and keeps counting toward its original planned N.
   - **A fail at 20 or more fills:** off the Sim1 order list (back to shadow logging), recorded as a claim. It counts as one powered null for co-025 only if its MDE meets the co-025 bound.
   - **Fewer than 20 resolved fills:** **TOO RARE TO JUDGE IN SIX WEEKS**. Off the Sim1 order list, still logged in shadow. This is not a retirement null (co-025 needs powered nulls). A setup that can't produce 20 fills in six weeks adds little P&L either way.
4. **Real money is unchanged.** Moving any setup toward real money (promotion ladder, docs/PROMOTION_LADDER_PREREG_20261122.md) still needs its full original planned N, both halves, and the user's go. The cap only speeds up Sim1 decisions.

## Covered tests

| Plain name | Identifier | Planned read | Resolved fills 2026-11-23 (counts only) |
|---|---|---|---|
| Hidden-Result Sim1 Tests | A30 / A30b / A30c / A30d (12 streams, `SIM_FORWARD_TEST` in server/services/setupEligibility.js) | 30 or 60 fills | GLOBEX_VWAP_FADE_SHORT 32, MAJOR_PIVOT_DEFENDED_BREAK_SHORT 9, FLOOR_R1_FADE_SHORT_OVERNIGHT 5, STOP_SWEEP_LONG 5, FLOOR_PIVOT_FADE_SHORT_OVERNIGHT 4, IB_HIGH_FADE_SHORT 2, STOP_SWEEP_SHORT 2, OPEN_DRIVE_LONG 1, PD_SESSION_MID_FADE_SHORT_OVERNIGHT 1, others 0 |
| Wait-to-Enter Test | docs/LATER_ENTRY_SHADOW_PREREG_20261122.md | frozen N | see forward_variants_counts.json |
| Hold-Winners Test | docs/TRUN_EXIT_PREREG_20261122.md | frozen N | same |
| Tighter-Stop Test (Liquidity Pull) | docs/VACUUM_TIGHT_STOP_SHADOW_PREREG_20261122.md | frozen N | same |
| Skip-in-Calm-VX Test (Failed Sweep Reversal) | docs/FSR_CONTANGO_SKIP_SHADOW_PREREG_20261123.md | frozen N | same |
| 60-Min Move Watch | H60 | its own gates | counts only |

Fill counts above are `active_setups` origin_status ACTIVE, cluster-primary, RESOLVED or EXPIRED, since each stream's addedDate. The read itself uses each prereg's own population definition.

## Wiring

- Due-date flag: `flag_decision.mjs` slug `forward_test_six_week_cap_read_20270104`.
- The read on 2027-01-04 unblinds each stream once, through its normal read script (ledger look first, hr-023).
