# Gold month-level rule on Sim1: design (2026-12-13)

Status: DESIGN. Nothing built. Next step: reviewer critique (hr-031 phase 1), then build shipped OFF.

## 1. Why, and what the user said

- Row 392 stage E (confirmed): gold's monthly levels, first fresh touch in the pit window, trade with the move, out at 13:30 ET. 110 trades, +$19.31 a trade on 1 MGC, Holm 0.047, ~18 a year. Row 482 (12-13) showed the rule is gold's own: NQ / ES / RTY / ZN / 6E not confirmed.
- User, 12-13: "I meant that I wanted to see the trade fire in Sim one, Sierra, like our other live trades." That is the go for real Sim1 orders through the app, not a chart study. (The display-only Sierra study `GoldMonthLevel.cpp` stays as an optional chart aid.)
- User, 12-13: "Sure, try that stop." Safety stop = 0.75 x gold's 20-day average daily range (look 1343: 5 of 110 trades stopped, +18.51 vs +19.31 a trade, p 0.028, worst trade -257 vs -284 in history units).
- User, 12-13: "nothing here is static ... it just starts firing and I forget about it." Answered: levels, stop size and contract roll adapt every month on their own. The RULE stays frozen (no re-optimising: that would refit on the forward data). A health alarm watches it.
- User, 12-13: "account for gold volatility and equity volatility ... currency volatility too." Look 1344: no filter (gold's own busiest volatility third was flat, -1.9 vs +23 / +37, a watch item; VIX nothing; dollar mild). Log all three per fire so the alarm can watch them forward.

## 2. Open decisions before the build

1. **RESOLVED 2026-12-13 10:17: gold runs OUTSIDE the prop-mirror portfolio** (user: "Yes let gold run outside of it"). No $200 cap, its own 0.75 x stop, not in the cushion equity, no high-vol guard. The original question follows. **$200 stop cap (`gold_sim1_stop_cap_vs_prop_mirror_20261213`).** The 12-12 prop-mirror lineup caps STRONG_OPEN and VOL_CONTROL_CLOSE at a $200 stop. Gold's 0.75 x stop is ~86 pts = ~$860 per MGC at today's range (114.6 pts, about 4x the history average). Recommendation: gold runs Sim1-only OUTSIDE the prop-mirror portfolio. MGC isn't a Lucid prop instrument, and `propCushionSizing.js` reads only OOB_ORB / STRONG_OPEN / VOL_CONTROL_CLOSE P&L, so gold can't move the cushion sizing. Capping at $200 (~0.17-0.2 x the range) stops about half the trades: ~+$9 a trade (look 1342).
2. **Health alarm action (`gold_sim1_health_alarm_action_20261213`).** Auto-pause and tell, or tell only.
3. **Daily loss limit (found in the phase-1 review, `gold_sim1_daily_loss_limit_20261213`).** `DTC_DLL_LIMIT_USD=1000` is set in .env and in all 3 profile files. It covers the whole trade account for the session, in dollars. One gold stop at today's range (~$860) plus any small NQ loss would block the whole NQ / ES roster for the rest of the day. Open positions aren't counted (`dllGate.js` counts resolved or flat trades only), and `dllGate.js:83` values an unpriced non-MES loss at $2/pt (5x low for MGC). Recommendation: a per-root loss limit. Gold gets its own cap (one stop's worth) and is left out of the NQ / ES $1,000. This changes a safety mechanism, so it's the user's call.

## 3. The rule, exactly (frozen; source of truth = the research code)

- Contract: front gold (GC bars for signals, MGC for orders). Gold lists G / J / M / Q / V / Z. The roll follows `scripts/lib/roll.py` as the paper log does.
- Levels, built once a month from the prior calendar month of the front contract: MP = (H+L+C)/3, MR1 = 2P-L, MS1 = 2P-H, MR2 = P+(H-L), MS2 = P-(H-L), PMH, PML.
  - Only days with at least 300 one-minute bars count, and the month needs at least 12 such days.
  - C = the last close before 13:30 ET. Levels are tick-rounded (0.10).
- Fresh: a level counts only if no bar earlier in the month (any hour, Globex included) traded it.
- Touch: the first minute in 08:20-13:30 ET whose range holds the level while the prior minute's close is not on it. Prices are snapped to the 0.10 tick first (cv-142: GC bars are float32 off-grid).
- Side: with the move into the level. Price coming down into the level means short; coming up means long. Same side as stage E's `scan_touches`.
- Entry: MARKET, as soon as the touch minute has CLOSED (cv-118: a bar is stamped at its start, so the earliest decision time is ts + 60 s).
- Exit: flatten at the last minute before 13:30 ET, or at the safety stop. No target.
- Stop: 0.75 x the 20-day average daily range, causal (prior 20 complete sessions of 300+ bars), measured from the fill and tick-rounded. A broker STOP order rests from entry.
- Overlap (checked 12-13 on `scratch/gold_crude/stage_e/trades_GC.parquet`): stage E held every fresh first touch as its own trade. 110 trades fell on 103 days. On 7 days a second level fired while the first was open, and it was always on the SAME side (0 days with both sides). First-of-day trades made +18.60 (103); the 7 second trades made +29.69. The counted test was the mean of DAY-summed net, so the tested rule holds 2 MGC on those days. Faithful build: a second same-side fresh touch opens its own row and its own stop, max 2 gold rows. An opposite-side touch (never seen) or a third row is SHADOW `SKIPPED_BUSY`. `checkDoubleEntry` must allow 2 same-side gold rows. The simpler alternative is one at a time: drop the 7, +18.60 a trade on 103. The reviewer weighs the two.
  - **DECIDED after the phase-1 review: one at a time.** The unique index `idx_as_unique_setup` (confirmed in `pg_indexes` 12-13) allows one ACTIVE row per (trade_date, setup_type), exempting only GUARD_ SHADOW twins. A second same-side row would need a second setup-type name across all the wiring, plus a max-2 cap, the stacked harness invariant, and double the loss-limit exposure. Instead a second fresh touch while gold is open writes a GUARD SHADOW twin (`GUARD_GOLD_BUSY`), so it's still logged and scored. The paper log keeps scoring all fresh touches, so the 7 dropped trades stay visible. Recorded deviation from stage E: live = first-of-day-while-flat, +18.60 on 103 in history.

**Reuse, never re-implement (hr-022).** The live reader is a new mode of `scripts/gold_crude/gold_month_forward.py`, which already composes `stage_ab` / `stage_c` / `stage_h` + `ingest_scid` + `roll` and carries `rule_sha()`. The live mode calls the same `month_levels()` / `first_touches()` and adds only an intraday scan of today's closed minutes. `gold_month_level_port.py` (the C++ study's twin) stays a cross-check, not the source: it matched 106 of 110 stage E trades. Those 4 misses are why it isn't the source.

## 4. Data path

- Signals read live GC ticks from `SIERRA_DATA_PATH/GC<code>.scid` (today GCG27.scid, last written Fri 12-11 17:10). That file only updates while the exporting Sierra instance has GC open in a chart or quote board (hr-018). The reader checks freshness: a last record older than 120 s in the pit window means no fire, state `READER_STALE`, an alarm, and a phone line.
- Large-file rule (hr-028): the reader seeks into the .scid by date and never loads whole years. Levels and the fresh set are computed ONCE per day (at the first poll after 08:00 ET) and cached to `scratch/gold_crude/live/<date>.json`. Each 15 s scan then reads only today's minutes since 08:00.
- Python reader called from Node with `execFile` as in `oobOrbOrders.js` (`scripts/edge_plan/oob_orb_live.py` is the template). Events go to a new table `gold_month_events` (same shape as `oob_orb_events`: root, trade_date, level_name, level_px, fired_at, detected_at, state, action, dir, px_ref, stop_px, ctx JSON, setup_id, link_status, linked_at). Append-only per hr-068.
- **Context logged per fire (look 1344 forward watch):** gold's 20-day range / its 250-day median, VIX prior close, the 6E 20-day trend, plus the level name and how far the open was from it. These go into the event's `ctx` JSON and into the active_setups fire tags where a column exists.

## 5. Order path (zero new order-submission code, cv-078)

New service `server/services/goldMonthOrders.js`, a copy of the `oobOrbOrders.js` pattern on `createStrategyService()`:
- `considerEntries()`: every unlinked event goes through `decideEntry()` with the same ladder: disabled, not-sim, late (`maxAgeSec` 90), early close, disarmed, price check against the live GC close, busy, roster log-only. INSERT means one ordinary `active_setups` row (`GOLD_MONTH_LONG` / `GOLD_MONTH_SHORT`, ACTIVE / ACTIVE, `expires_at` = 13:29:00 ET). SKIP means a SHADOW twin through `guardShadowSql()`, never no row (cv-125 / cv-127).
- orderSweep.js submits the MARKET entry: add `GOLD_MONTH_` to `MARKET_ENTRY_PREFIXES` and `COLLAR_EXEMPT_PREFIXES`.
- protection.js places the broker STOP from the fill (MES branch template).
- `syncExits()` watches live GC ticks: at `expires_at` it marks RESOLVED / TIME_EXPIRED and requests a sweep, so `sweepExits()` flattens. The stop is the broker's resting order. No price walk on NQ bars: resolveSetups.js must skip GOLD_MONTH_, as it does for MES.
- Reconcile: `checkGenericResolution` / `checkUnflattened` / `checkDoubleEntry` on `GOLD\_MONTH\_%`.

### 5a. The binary MES-vs-MNQ split becomes a root lookup (the real work)

Today about 12 places ask "is this MES?" and treat everything else as MNQ. An MGC row would be treated as MNQ: wrong $/pt, wrong order symbol, and wrong busy checks. The current MNQ busy check counts `symbol NOT LIKE 'MES%'`, so an open MGC position would block every MNQ entry. Fix once (cv-079): add `instrumentRootForSetupType(setupType)` returning 'MNQ' | 'MES' | 'MGC' to `server/config/setupTypes.js`. Then rewire each site to read the root:

| Site | Today | Change |
|---|---|---|
| `server/config/instruments.js` | MES and MNQ only; `instrumentForSymbol` / `instrumentForSetupType` binary | add `MGC: $10/pt`, commission from the Sim1 fill (check the AMP spec page before typing it, reference_amp_futures_contract_specs); both lookups by root |
| `contractSymbol.js` `contractSymbolForSetupType` | MES or MNQ quarterly | MGC bi-monthly resolver (G J M Q V Z, roll per `roll.py`); symbol confirmed on the first Sim1 order (likely `MGCG27.COMEX`), 1 vs 2 year digits from the profile env (cv-106) |
| `connectionManager.js` 76-97, 220 | subscribes MNQ + MES symbols | add the MGC symbol (today + ahead) |
| `strategyOrderCore.js` `isBusyAcrossFamilies` | ES vs not-ES | per-root type list AND `order_placements.symbol LIKE '<root>%'`; MNQ, MES and MGC never block each other |
| `protection.js` 38 | MES stop branch | MGC branch (stop from fill, 0.10 tick) |
| `resolveSetups.js` 435 | skip MES price walk | skip MGC too |
| `setupExpiry.js` 103 | MES branch | MGC branch; GOLD_MONTH_ in `DESIGNED_TIMEOUT_EXIT_PREFIXES` |
| `earlyCloseFlatten.js` 173 | isMes | root lookup (gold's 13:30 exit sits before any early close, but the lookup must not call it MNQ) |
| `brokerPnlResolver.js` / `brokerPnlWriter.js` | isMes, so no NQ range estimate | MGC is the same as MES: broker P&L only, $10/pt |
| `sim1SwitchGate.js` 533 | skips MES | skip MGC |
| `reconciliation.js` 1798 | MES, so no NQ flat-close estimate | same for MGC |
| `routes/sierraChart.js` 21 / 141 | reports MNQ + MES contracts | add MGC |

`grep -rn` repo-wide for `isMesSetupType`, `startsWith('MES')`, `'MES%'` and `OOB_ORB_MES` before calling the sweep done (cv-107). The five-place setup-type wiring (cv-076) is covered by the table plus `setupTypes.js` and `setupEligibility.js`.

## 6. Gates (hr-073, read docs/TRADE_PREVENTION_REGISTER.md first)

- Gold trades in a different market at a different time (08:20-13:30 ET), so it doesn't compete with the NQ / ES roster for a seat. The only shared gates are the kill switch (armed), Sim profile, early-close entry block, and the roster log-only switch. No prop-mirror cushion or high-vol guard applies (decision 1 pending).
- RTH-open dead zone (cv-057) and the 16:00-18:00 no-entry zone (cv-058) are NQ rules. They don't apply inside gold's 08:20-13:30 window, and the reviewer should confirm nothing generic blocks it.
- New prevention rows go into the register in the same commit: GOLD_READER_STALE and SKIPPED_BUSY.

## 7. hr-002 (RTH and Globex)

The rule is pit-hours only by construction (stage E tested the pit window; Globex touches only matter as "used up the level"). Recorded: no Globex trading. That matches the tested rule, so it isn't an untested gap.

## 8. Blind stream and monitoring

- `GOLD_MONTH_*` Sim1 rows join the SIM_FORWARD_TEST blind list: counts, entry time and fill gap only, never P&L to Claude's summaries until the review date.
- Health alarm (decision 2): the frozen rule's forward trades are compared with stage E's mean, using the house CUSUM / e-value tool (`outcome_gate`). It trips on a pre-set loss of edge, not a hand-picked number. Its next-step tree and failure autopsy go on the card (co-022).
- The paper log (`gold_month_forward.py log`) moves into the nightly job, so it never misses sessions again (a 3-session gap happened by hand). Live fires and the paper log must agree; a mismatch alarms.
- Phone: a Models card "Gold month levels (Sim1)". It shows this month's 7 levels and which are fresh, today's fires, the reader freshness, and the context per fire. Blind rules apply to its P&L line.
- Register row, prereg (forward judge: N, dates, pay bar), ledger look, claim at the start (co-023).

## 9. Tests

- Unit: `decideEntry()` ladder, `buildInsert()` geometry, root lookup for every site in 5a, busy isolation (an MGC position blocks neither MNQ nor MES, and the reverse).
- Order-path harness (cv-115): MGC entry, stop from fill, 13:29 flatten, a stop-out, disarmed and busy skips; every scenario ends with the one-working-stop invariant.
- Parity: the live mode run over December 2026 and the last 3 months must match `gold_month_forward.py log` fire for fire.
- Golden replay (cv-117) is unaffected (no acd.js detection change), but re-run it.

## 10. Rollout

Build shipped `enabled: false` -> unit + harness + parity green -> review-only pass (hr-031 phase 3) -> switch on with the user's OK, only when truly flat -> confirm the first live Sim1 order's symbol and fill, then mark the symbol confirmed. Target: before the first January 2027 session. December's levels are 300+ pts from the price, so December is unlikely to fire.

## 11. Phase-1 review (2026-12-13): findings and how each is handled

Reviewer: a fresh Claude subagent (Gemini's quota ran out at 10:00, so co-010 applied). It got the code, not my conclusions. I re-checked 5 of its HIGH claims myself (direction gate, tick rounding, OR-break invalidation, the unique index, the loss limit): all true.

**HIGH, all fixed in the build:**
- **Order-level direction gate:** `reconciliation.js:172 / 365 / 1281` do `CASE WHEN sym LIKE 'MES%' ... ELSE symbol NOT LIKE 'MES%'`, so a gold LONG entry is silently dropped while any MNQ SHORT is open. Fix: one shared `rootOfSymbol()` / `rootOfSetupType()` used at every `'MES%'` site (with `strategyOrderCore.js:53-62`, `odteOrbOrders.js:432`, `acdRiskGates.isOppositeDirectionOpen` 280-287, `dllGate.js:72-83`).
- **Every broker price rounded to the MNQ 0.25 tick:** `toTickPrice(value, tick = MNQ_TICK)` (`priceMultiplier.js:137`) is called with no tick at `reconciliation.js:844 / 847 / 1011 / 1838` and `fillPriceRepair.js:44`. MGC fills would be off by up to 0.125 pt, and the stop-fill check would REFUSE about half of the stop-outs. Fix: `tickFor(symbol)` passed at every call; the harness gets an x.10 / x.30 fill case.
- **OR-break invalidation:** `structurallyInvalidateSetups` (`setupExpiry.js` ~236) would INVALIDATE a gold row whenever NQ breaks its opening range, marking it to NQ price x $2. Fix: GOLD_MONTH_ in that skip list. That was cv-076 item 2, which the first draft missed.
- **Two rows:** blocked by the index. Decided one at a time (section 3).
- **Loss limit:** decision 3 (section 2).

**MEDIUM:**
- 17:00 hard close `acd.js:3074` marks open rows to the NQ close: add GOLD_MONTH_ to its skip (a hot-path file, so the perf guard applies after the restart).
- `isOppositeDirectionOpen`: rows from other roots must not force-SHADOW NQ candidates (`detectorLiveGates.js:61`, `pocRotationJoinDetector.js:189`, `sim1SwitchGate.js:695`). It also misses OOB_ORB_MES today; fix that in the same change.
- Early close is NOT after 13:30. `preFlattenForEarlyClose` flattens at 12:55 / 13:10, with entry cutoffs at 12:45 / 13:00. Rule: gold skips short sessions entirely (template `oobOrbOrders.js:135`), and the paper log skips them too, so parity holds.
- Snapping: `gold_month_forward.py` / `ingest_scid` do NOT snap (only stage_m's audit did). Rule: snap to 0.10 in BOTH live and the paper log (cv-142). The paper log's rule_sha changes before any December fire, so no forward record is lost. The confirmed stage E was unsnapped; the snapped audit gave 109 trades, +19.89.
- Contract month: add a `contract` column to `gold_month_events` and derive the MGC order month from the signal's GC contract (roll.py latch), not from a calendar rule in `contractSymbol.js`.
- Sim1 switch gate: explicit `isSim1SwitchExempt` entry (`sim1SwitchGate.js:138-152`), otherwise every gold row turns SHADOW as UNMAPPED. Blind listing through `unified_account.json` `blindTypes` (cv-129), not the NQ-centric SIM_FORWARD_TEST map.
- No target: `resolveDirection` returns null when t1 is NULL (`setupTypes.js:77`), so orderSweep would never place the order. Write a far placeholder t1 on the correct side (IB_LOW_PNR pattern). It becomes a real broker order only if `SIERRA_USE_OCO_BRACKET` is on (unset today), and the build asserts that.
- resolveSetups: the gold branch goes before every generic branch, calls `recordBrokerPnlForSetup` as the MES branch does, and closes GUARD SHADOW twins NOT_FILLED at expiry.

**LOW:**
- `orderSweep.js:937`: add GOLD_MONTH_ to the clock-flatten clause, so 13:29 doesn't depend only on `syncExits`.
- `quick-check.html` `openPnlEstimate` prices every open row at NQ x $2: make it per root (this fixes MES too).
- `connectionManager.js:107-111`: MGC position sample keeps `broker_net` NULL.
- Timing: `expires_at` 13:29:50 (research exits at the 13:29 bar close = 13:30:00). No entry within 120 s of `expires_at`. `fired_at` = decision time (touch bar + 60 s), as `oob_orb_live.py` does.
- Feed gate: `entryFeedGate` checks NQ bars only, so gold must check GC freshness instead.
- Fire tags: skip the NQ `computeFireTags` for gold; gold context goes in the event `ctx`.
- `is_rth` is false for 08:20-09:29, so those fires take the Globex-account branch. That's safe only while `DTC_GLOBEX_TRADE_ACCOUNT` equals the logon account; the build asserts it on sim1.
- Invariant: copy test_invariants [26] for the gold wiring. Harness: 2-MGC is out of scope (one at a time).
- Reader: never call `build()` per scan (it re-ingests whole files, hr-028). The level / fresh cache is keyed by date + front contract.

## 12. Review-only pass (hr-031 phase 3), 2026-12-13 ~11:50 ET: findings and what was done
A fresh Claude reviewer (read-only) went over steps 1 and 2. Its verdict: nothing blocks the restart. With `enabled = false` no gold order can be placed, and the MNQ / MES order path behaves the same as before. Claude re-checked each item and acted:
- **F1, real, FIXED:** the rehearsal's SHADOW twins would have entered fire_sim, the B0 paper account and the tournaments priced on NQ ticks, and unblinded.
  - `scripts/fire_sim/tournament.py` now has `GOLD_MONTH_` in `is_demoted_setup` and in `compute_blind_mask` (from 2026-12-13).
  - `scripts/lib/blindRegistry.mjs` has `sim_roster:GOLD_MONTH_LONG / _SHORT` (row 392).
  - `test_b0_live_parity.py` passes.
- **F2, real, FIXED (it would have mattered once enabled):** `gold_month_live.py` failed open on missing data.
  - `scan` now returns READER_GAP (nothing fires) if more than 10 closed minutes have no GC tick, or any run of more than 5 does. The store shows 1,378-1,380 of 1,380 per session.
  - `prep` returns PREP_STALE (no prep file, so nothing fires) if the GC .scid holds a COMPLETE session (a tick at or after 13:30 ET, the store's own test) that the forward store skipped.
  - Verified on real data:
    - Fri -> Mon passes; a store two sessions short is caught;
    - the Thanksgiving sessions are complete in both the store and the scid, so no false alarm after the holiday;
    - selftest 11/11;
    - the 11-12 parity replay still matches.
- **F3, FIXED:** `syncExits` now marks the row RESOLVED and requests the sweep BEFORE the ~4 s python `ref`. The price is filled in afterwards, only if it is still NULL.
- **F6b, FIXED:** the no-entry-within-120-s-of-the-exit rule is checked again at INSERT time (`to_expiry_sec`, `noEntryBeforeExpirySec`), with new test lines.
- **F4, OPEN, known assumption:** MGC `commissionPerRoundTrip` 2 in instruments.js is an assumption, like `DTC_MGC_EXCHANGE` COMEX. Confirm both on the first Sim1 MGC fill.
- **F5, left as is:** rehearsal twins resolve NOT_FILLED / `NO_GC_FEED` with no P&L. The nightly paper log is the rehearsal's scorecard, not the twins.
- **F6a, left as is:** with no prep file, `ref` falls back to the farthest contract. It is diagnostic only: orders fail closed in `resolveMgcSymbolFromLiveFile`.
- **INFO for the switch-on:**
  - Step 1 also CORRECTS OOB_ORB_MES in earlyCloseFlatten / sim1SwitchGate / brokerPnlResolver, which used to fall through to MNQ.
  - A manual or foreign MGC position on Sim1 halts the whole roster (strict mode, hr-069): keep Sim1 clear of hand-placed MGC.
  - On the first fill, confirm the Sierra MGC price multiplier and that the position message's symbol matches the resolved one.
  - The 07:30 prep peaks around 1.9 GB.
- **Follow-up (not done):** an invariant that every Sim1 roster prefix is in `tournament.is_demoted_setup` / `compute_blind_mask`. F1 slipped past the cv-076 wiring list because fire_sim is not on it.
