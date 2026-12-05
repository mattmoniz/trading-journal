# Trade-prevention register (one family, judged together)

Started 2026-11-27 on the user's instruction: every mechanism that stops, benches, skips or delays a trade is ONE family. A change to any one of them is judged with all the others in place, so fixing one cannot quietly undo another. User, 2026-11-27: "I don't want to implement one thing, think it's fine, but we're being myopic in how we're assessing the implications of the decision."

## The rule for any change in this family

1. **Read this register first.** List every other gate that sees the same candidates (same setup family, same session, same time of day).
2. **Judge the change on the combined book, not alone.** Re-run the B0 Sim1-parity replay (`scripts/fire_sim/unified_account.py`, the tournament's champion) with every LIVE gate below in place, once with the change and once without. Report what the change removes or adds AND which of those trades another gate already removed (overlap), plus the net effect on P&L, drawdown and trade count.
3. **Check order and precedence** (hr-064, hr-065): a later block silently wins over an earlier allow. Say where in the order the change sits.
4. **Check starvation:** count floors must scale with each unit's own fire rate (hr-072). A gate stacked on other gates can bench a stream for good (J94: the day switch starved the tell, so the tell was exempted).
5. **Update this register in the same commit**, and log the change in `docs/MODEL_CHANGELOG.md`.

## Evaluation order (live, Sim1), as of 2026-11-27

Verified in code on 2026-11-27 unless marked (doc).

### A. At signal time (the detector decides whether the row is written ACTIVE or SHADOW)
| Gate | Where | What it blocks | Status |
|---|---|---|---|
| Dead zones: RTH open 9:30-9:34:59, no new entries 16:00-18:00, Globex first 30 min, WEEKLY_OPEN Sunday-Monday window | `acd.js`, `acdShared.js` (cv-055..058) | any new entry in those windows | LIVE |
| Setup suppression / SHADOW lists | `backtest_setup_status.mjs` -> `performance_audit` SETUP_STATUS (cv-081) | setup types that lost in calibration | LIVE (on Sim1 the switch layer below replaces most of it) |
| ML live veto | `mlLiveVetoGate.js` | candidates the frozen ML verdict rejects | RETIRED 2026-11-15 (`ML_VETO_GATE = { enabled: false }`; its TAKE picks lost money) |
| Opening-drive counter-trade gate | `openingDriveGate.js` | 9:31-10:00 fades against a big opening drive | LIVE force-SHADOW (frozen p70) |
| Entry lookback window | `orderSweep.js` `ENTRY_LOOKBACK_MINUTES` | rows written too long after their signal (restart, bar delay) | LIVE |
| Early-close entry cutoff | `earlyCloseFlatten.js` (`entryCutoffEtMin`: `cmeCloseEtMin - 15` = 13:00 on `EQUITY_EARLY`, 12:45 on `CME_HOLIDAY_HALT`) enforced at `orderSweep.sweepEntries`, `orderSweep.escalateUnfilledEntriesToMarket`, `sim1SwitchGate.passesSwitchHardSafetyGates`, `strategyOrderCore.considerEventEntries` | new Sim1 entries and limit-to-market escalations from `entryCutoffEtMin` through close | **BUILT OFF** (`EARLY_CLOSE_FLATTEN=false` default; J157). Precedence: runs before `processEntryCandidate` / `switch` / `decideEntry`; overlaps `ODTE_ORB` (12:30 cutoff), `AMT_TELL` (14:30 capped), and `PD_VAL_FADE_LONG` (13:00–16:00). Zero effect on normal days or when flag is OFF. |

### B. Sim1 switch layer (decides which rows may trade today), `server/services/sierraChart/sim1SwitchGate.js`
| Gate | What it blocks | Status |
|---|---|---|
| Day switch S2 (W5/C5/U7, k 0.75, cap 15/20) | benches a family x direction x session for the day (`GUARD_SWITCH_BENCH`) | LIVE since 2026-11-26 |
| Off for the day | after 2 losses, or a run-over / big loss, in the first 2 resolved signals of a unit-session (`GUARD_SWITCH_OFFDAY`) | LIVE since 2026-11-25 |
| Auto-demote losers (Sim1 step-down) | demoted setup types (`SIM1_STEPDOWN`, `orderEligibility.js`) | LIVE |
| Market-mechanics exclusions / capital-exposure overrides | listed types (`MARKET_MECHANICS_SIM1_EXCLUDED`, `CAPITAL_EXPOSURE_OVERRIDE`) | LIVE |
| Risk-discipline hard gates | cross-direction fast flip, post-win opposite-family reversal, opposite direction already open, same-type refire, opening-drive counter, live time windows | LIVE |
| B0 replay parity | the champion replay demotes OVERNIGHT_ORDERFLOW_LONG and runs OVERNIGHT_ORDERFLOW_SHORT through the live lock (b0_live_parity.py) so the B0 card mirrors live Sim1 | LIVE 2026-11-27 (replay only; guard test_b0_live_parity.py checks the constants vs ovnProfitLock.js) |
| B0 replay Sim1-refusal parity (SIM1_REFUSED, bit 128) | the card refuses every type Sim1's order path refuses: SIM1_STEPDOWN-demoted, MARKET_MECHANICS_SIM1_EXCLUDED (BRACKET_BREAKOUT_*), CAPITAL_EXPOSURE_OVERRIDE (IB_BULLISH, GLOBEX_VWAP_FADE_LONG), SIM_FORWARD_TEST sim1:false; list exported from the live code (scripts/fire_sim/export_sim1_refusals.mjs, hr-022); refused fires never occupy the book; the day switch still sees all fires (as live). Main line = today's refusals over the window; 'as-of' line = each refusal from its effective date. Nightly card-vs-Sim1 ENTRY-order parity (check_b0_sim1_parity.mjs) shown on phone + app (cv-103) | LIVE on the card 2026-12-02 (J174; replay only, no order-path change) |
| Session day key (half-day policy, user go 2026-11-27) | the day switch, off-for-the-day, the decisions producer (`onoff_shadow_journal.py`), the $1k DLL and the replay all use ONE day per CME session (18:00 ET open); a CME holiday halt session (Thanksgiving, MLK, Labor Day...) is its own day; only FULL_CLOSED dates (`marketCalendar.fullClosedDates()`) are skipped. Before: switch + producer merged holiday sessions into the next day (with a hardcoded, inconsistent list), replay + DLL did not | LIVE from the 2026-11-27 ~19:50 restart |
| L1 no level fades in expansion, GLOBEX only (2026-11-27, user go; behind `SIM1_EXPANSION_FADE_GATE`; SIM_FORWARD_TEST setups exempt, they skip the whole switch) | `sim1SwitchGate.evaluateSwitchDecision` (after the day switch and off-for-the-day) -> `server/services/expansionFadeGate.js` (Globex fires only, fail-open, 30 s circuit breaker) -> regime sidecar `scripts/regime_live/regime_sidecar.py` on the shared `scripts/fire_sim/va_ib_regime.py` | Globex VALUE_FADE / GLOBEX_LEVEL STOP_TARGET_EXPIRY fires while price has held >= 15 completed 1-min closes outside the prior RTH value area; a native ACTIVE row becomes SHADOW `GUARD_EXPANSION_FADE`; a blocked SHADOW promotion keeps its row's reason and is logged in `gated_candidates` as `BLOCK_SHADOW_GUARD_EXPANSION_FADE` | verified live-like replay 07-09..11-25 with every live gate (tell longs paused): +857.55 -> +2,017.55 (Globex L1 +1,160, both halves +; looks 622/623); Opus xhigh review SHIP WITH FIXES (fixes applied) |
| Level fades log-only (2026-12-05, user go 'Push ahead'; `setupEligibility.SIM1_FADE_LOG_ONLY`, kill switch `enabled:false`; the 13 `SIM_FORWARD_TEST` types exempt, they skip the whole switch) | every `_FADE` setup type: `sim1SwitchGate.isPromotableShadowRow` (a SHADOW fade is never promoted, silently), `evaluateSwitchDecision` (LAST check, after the day switch, off-for-the-day and L1: a native ACTIVE fade that would trade becomes SHADOW `GUARD_FADE_LOG_ONLY`; a fade another gate holds keeps that gate's reason), `passesSwitchHardSafetyGates` and `orderEligibility.isOrderEligible` (defence in depth). Rows still insert and resolve. Overlap measured on the combined replay (row 316, look 917): 97% of fade fires were already held by the day switch / off-for-the-day / L1 / refusals; the gate itself removes about two trades a session; 26 other fires became trades and 3 stopped. While it is on, L1 has nothing left to block except forward-test-exempt types (which it never saw). B0 card: `export_sim1_refusals.mjs` marks the same types SIM1_REFUSED. | LIVE from the 2026-12-05 restart  **Review note 2026-12-05 (Opus, checked):** the refusal is SILENT on the path that actually runs (a SHADOW fade is simply not promoted; its reason is not rewritten), so count its effect with `fade_log_only_replay.py`, not by the reason string; 'lowest precedence' applies only to native ACTIVE rows; of the 13 forward-test types 7 trade on Sim1 (4 of the 8 fades), and the exemption also covers the four fades with `sim1: false` (kept off only by the empty roster; flagged). |
| ODTE only in EXPANSION (2026-11-29, user go; behind `ODTE_EXPANSION_ONLY_GATE`) | `odteOrbOrders.considerEntries` -> `decideEntry` (LAST check before ACTIVE, after every other skip reason incl. the risk cap) -> `server/services/odteRegimeGate.js` (same sidecar client + 30 s breaker as L1, RTH regime at the breakout bar close, fail-open) | ODTE_ORB_LONG/SHORT on a flagged day while va_ib is BALANCE: the row is written SHADOW `GUARD_ODTE_BALANCE` (counts as Try 1) and logged in `gated_candidates` as `ODTE_REGIME_GATE`; outcomes keep being scored | sealed look 628 same direction but NOT significant (J162: z ~1.24; EXPANSION +65.03/trade N 40 vs BALANCE -41.43 N 48; explore 248 trades +65.85 vs -29.83); combined B0 replay look 631: ODTE is outside the B0 replay universe (blind-masked forward stream) so the book is unchanged (+1,883.55); interaction = only fewer ODTE positions (opposite-block / DLL) |
| Exemptions | AMT_TELL is exempt from the switch (J94; user confirmed 2026-11-27: stays exempt; retest tell-under-S2 vs exempt on the combined replay at the tell's 150-trade read); frozen forward-test streams keep their own rules | LIVE |

### C. Order time (`orderSweep.processEntryCandidate`, in this order)
| Gate | What it blocks | Status |
|---|---|---|
| Kill switch / order eligibility | everything when disarmed; demoted types | LIVE |
| Daily loss limit ($1k, CME-session window) | new entries after realized loss (`GUARD_DLL`) | LIVE (session window since 2026-11-26) |
| Event blackout | entries around scheduled events (`GUARD_EVENT`) | LIVE |
| Entry feed freshness (G0) | market entries when the price feed is stale | LIVE |
| Capacity and direction (`checkEntryGates`) | over 10 concurrent positions; opposite-direction stacking | LIVE |
| Entry drift guard | market entries whose price drifted past the cut before submit | **LOG_ONLY** (read 1 FAILED 2026-11-15; user 2026-11-27: keep logging) |
| Market-entry collar | not a block: caps the fill 2 pt through the last trade, falls back to MARKET | **LIVE 2026-11-27** (user go). Combined check: runs after every other gate and removed 0 of 288 trades in the J131/J133 replay (0 misses at K=8), so it cannot undo another gate; its only neighbour is the drift guard (LOG_ONLY, shares its price read). Watch: non-fill / 90 s escalation count, `client_order_id LIKE 'E%C'`. |

### D. Strategy-specific skips
| Gate | What it blocks | Status |
|---|---|---|
| Tell order skips (`amtTellOrders.js`) | SKIPPED_LONG_OFF, _DEMOTED, _BUSY, _PRICE, _STALE, _WINDOW, _DUP, _LIQ, _DISARMED, _DISABLED, _BOOKDONE | LIVE |
| Tell flip override | trades the opposite side on AGAINST fires, max 2 flips/day | LIVE (user kept it 2026-11-27; review at 20 flips) |
| Tell LONG pause | tell long orders (`SKIPPED_LONG_OFF`); checked on the direction AFTER any flip, so a flipped long still trades as a short | LIVE since 2026-11-22 (user go). Review 2026-11-27 (look 585, split V1 book): longs before the pause -$4,719 on 89 (8 wins, -$53/trade); since the pause -$610 on 17 (1 win, the +$1,011 that was flipped anyway); shorts +$2,013 on 47 before. The shadow day switch and the B-ML GBM both BENCHED tell longs on both sessions they scored (11-25, 11-27). |
| ODTE_ORB B5 stand-down | no ODTE trade on high VIX1D/VIX days | LIVE |
| Liquidity pull | demoted to SHADOW, no orders | user 2026-11-24 |
| OVERNIGHT_ORDERFLOW_SHORT re-add + profit lock | SHORT re-added to Sim1 (append-only SIM1_STEPDOWN row 1132711, INSUFFICIENT); LONG stays DEMOTED. Live lock moves the broker STOP to lock 75% of the peak once open profit >= 1.5 x risk (ratchet only, fail-closed on stale data) | **LIVE 2026-11-27 15:53 ET** (OVN_PROFIT_LOCK=true in .env, flat restart; J145 critique -> J146 -> J149 review -> J151 fixes). Combined live-like replay: -$4,658 -> -$1,520 (gain concentrated in 2026-11-25). Interactions: an open OVN short blocks opposite-direction entries for up to ~14 h (lock exits free them earlier); an $802 OVN stop uses most of the $1k DLL. Turn off: OVN_PROFIT_LOCK=false + restart; re-demote SHORT via sim1_demote_manual. |

### E. Shadow / forward-only (log what they WOULD block; not live yet)
| Candidate | Would block | Status |
|---|---|---|
| Level lock (Engine A / L2: stop trading a level after it is blown through) | further fires at a broken level | SHADOW journal + random-skip arm (from 2026-11-24); no live server code found 2026-11-27 |
| Tell bar-speed skip | tell fires on a fast, speeding-up 500V bar | SHADOW tag from 2026-11-27 (row 190) |
| High VIX1D/VIX stand-down (B5) | every new non-exempt fire on sessions after a top-third VIX1D/VIX close (same flag as the live ODTE stand-down) | CHALLENGER (slow slot B5) scored forward from 2026-11-27; replay +$3,932 vs B0 but CI80 [-1,975, +9,683] crosses zero (claim b0_loses_on_high_vix1d_vix_days_replay) |
| C2 mechanics skip | fades when participation / 30-min velocity is >0.5 sigma below norm | QUEUED in the tournament |
| ~~Falling-knife skip (row 282)~~ | ~~fires right after a fast 15-min move against them~~ | WITHDRAWN 2026-12-04 before any look (user: not off the level fades); the market version is V3 of row 283, a market question, not a gate |
| Engine B-ML v2 day switch | ML version of the day switch | SHADOW forward logging from 2026-11-27 (J132) |

## Known interactions (add every new one here)

- **Opening half hour on Sim1 vs everything else, 09:59-11:59 (2026-12-05, register row 304; accepted by the user: 'Lets do it sim1 for now').** `STRONG_OPEN_LONG` / `_SHORT` is not a gate, but it holds a position, and Sim1 blocks opposite-direction entries while a position is open (`reconciliation.checkEntryGates`; same-direction entries stack). On a fire day (about 1 day in 3 lately) it is on first, at 09:59, and blocks the main model's opposite-direction entries until its stop, target or 11:59. Bound from decisions and Sim1's own order records (no outcome of the rule): on the 14 fire days since 2026-10-06 Sim1 made 53 entries on the OTHER side between 09:59 and 11:59 (about 4 a fire day; the main model mostly fades that window) and 21 on the same side. Up to those 53 would not have been placed. It is itself skipped (`SKIPPED_BUSY`, SHADOW row) when Sim1 already holds the other side at 09:59 (4 of the last 22 days). Its real fills count toward the account's daily loss limit and loss-streak gates like any other Sim1 trade. So on fire days Sim1 is NOT a clean copy of B0; the tournament ignores the type (demoted), so B0's own record is unaffected. Exempt from the roster, the Sim1 day switch and the nightly step-down; refused off a simulated profile. To undo: `STRONG_OPEN_ORDERS.enabled = false` + a restart.
- **Day switch vs tell (J94):** the switch starved the tell (benched most days), so the tell was exempted and keeps its own frozen rules.
- **Off-for-the-day vs DLL:** with the $1k DLL, off-for-the-day helped (-$3,066 vs -$4,087); without the DLL it was a wash. The two overlap.
- **Drift guard vs collar:** both target entry slippage. The guard checks BEFORE submit (missed the large misses, which happen after submit); the collar caps the fill itself. The collar now reuses the guard's price read (J133). Enforcing the guard on top of the collar would block trades whose risk the collar already caps.
- **Tell long pause vs flip override:** the pause reads the direction after the flip, so the flip can turn a paused long fire into a traded short (3 of the 17 post-pause long fires were flipped and traded). Changing either one changes what the other lets through.
- **Order matters (hr-064):** a later force-SHADOW or pause silently wins over an earlier allow.
