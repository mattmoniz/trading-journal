# Expiry-week trades on Sim1: design (2026-12-13)

**Status:** design. Build target: live by Tuesday 12-15 10:00 at the latest, Monday 12-14 10:00 if the build and the review-only pass finish before a flat restart. The judged record is NOT Sim1: it stays the row 485 forward paper log (docs/EXPIRY_WEEK_PACKAGE_FORWARD_PREREG_20261213.md).

## 1. What the user asked (2026-12-13)

- "wire it into sierra chart to fire". Memory: 'wire it in Sierra' means real Sim1 orders like the roster.
- On the Mon-Thu morning longs: "fire in sim1".
- Entry: "is it possible to wait for some confirmation its moving up and then fire".
- Stop: "whatever stop works for you".
- Names: "add MES to the name if its an MES related trade".
- Earlier: "NQ and ES should be separate ... they shouldn't interfere with each other".

The user's word overrides the row 484 prereg's "no Sim1 offer from a lean". The evidence, stated to the user:
- The Friday short held up in both periods: LEAN on the untouched 2010-15 years, 14 of 16 years.
- The morning long was NOT SHOWN on 2010-15 (row 486). The confirmed long was about zero there, and it lost in the last 6 expiry weeks.

## 2. The four setup types (two per market, separate seats)

| setup_type | Root / contract | When | Rule |
|---|---|---|---|
| `EXPIRY_WEEK_AM_LONG` | NQ, 1 MNQ | Mon-Thu of expiry week | at 10:00:00, if the 09:59 bar closed ABOVE the 09:30 open: MARKET long; stop 0.25 x NQ ADR20 below the entry FILL; flat at 11:30:00 |
| `EXPIRY_WEEK_AM_MES_LONG` | ES, 1 MES | same | same rule on ES bars; stop 0.50 x ES ADR20 below the entry FILL |
| `EXPIRY_FRIDAY_SHORT` | NQ, 1 MNQ | the expiry Friday | at 10:00:00, if the 09:59 bar closed BELOW the 09:30 open: MARKET short; stop 0.50 x NQ ADR20 above the entry FILL; flat at 16:00:00 |
| `EXPIRY_FRIDAY_MES_SHORT` | ES, 1 MES | same | same on ES; stop 0.50 x ES ADR20 above the entry FILL |

**Rules common to all four:**
- **Calendar:** `expiry_week_forward.expiry_friday_of()`, the frozen rule. A weekday whose Mon-Fri week ends on a Friday dated the 15th to the 21st. If that Friday is an exchange holiday, there is no Friday trade.
- **Confirmation:** row 485 arms K1A / K1B, exactly `expiry_week_forward.legs_for('K1A' | 'K1B')` (hr-022). Equal closes mean no trade. The 10:00 entry sits outside the 09:30-09:34 dead zone (cv-057), so the user's 9:35 bypass is not needed for these rules.
- **Separate seats:** NQ and ES are independent trades. Each has its own reader, entry, stop, exit, busy check, pause and enable flag. An MNQ position never makes the MES seat busy, and the reverse (`isBusyAcrossFamilies` per root, as for VOL_CONTROL_CLOSE / OOB_ORB). **All four seats ship OFF** (13:08 change, section 2b). Switch-on is the user's call: which seats, and whether they run inside or outside the prop mirror.

**Stops:** a disaster guard, not an edge lever. They were picked on row 485's own confirmed-entry history, 2016-01..2025-05-16 (already read; looks 1361 + 1362, `scripts/mining/expiry_stop_calib.py`, claim `expiry_trades_sim1_stops_20261213`).

A first cut kept about 90% of past winners: 0.25 for the longs, 0.35 for the shorts. Look 1362 then checked the average trade under each stop. Except for the NQ morning long, a tight stop cut a third to a half of the average, because it closed trades that would have come back. The rule became: **the stop that gives up the least of the average trade while still capping the worst day.**

Net ADR20 per trade, shown as mean / worst:

| Trade | n | No stop | 0.25 | 0.35 | 0.50 | **Chosen** |
|---|---|---|---|---|---|---|
| Morning long, NQ | 229 | +0.049 / -0.88 | +0.053 / -0.25 (24% stopped) | +0.050 / -0.35 | +0.049 / -0.50 | **0.25**: costs nothing, worst day cut to about a quarter |
| Morning long, ES | 228 | +0.038 / -1.05 | +0.016 / -0.26 | +0.029 / -0.36 | +0.040 / -0.51 (5% stopped) | **0.50**: the tighter ones cost a quarter to half |
| Friday short, NQ | 69 | +0.144 / -0.83 | +0.101 / -0.25 | +0.098 / -0.35 | +0.113 / -0.50 (12% stopped) | **0.50**: every stop costs some; this costs least |
| Friday short, ES | 63 | +0.073 / -0.94 | +0.029 / -0.26 | +0.025 / -0.36 | +0.040 / -0.51 (13% stopped) | **0.50**: same |

- The Friday rows are thin (n 63-69). The gaps between stops there are about one standard error, so they are not decisive (hr-008).
- The stops were picked on read years, so they are optimistic (cv-022). The paper log judges them forward (section 8).
- Sizes for Mon 12-14. These use the stat book's ADR20 for the next session: the mean of the last 20 full-session ranges, NQ 889.6 / ES 159.9 (based on 12-11). The 628 / 95 in calendar_vault.TODAY_ADR is the 2026-06-15..12-11 MEAN, not today's.
  - NQ 0.25 = ~222 pts (~$445 per MNQ);
  - NQ 0.50 = ~445 pts (~$890 per MNQ);
  - ES 0.50 = ~80 pts (~$400 per MES).
  - The stops grow and shrink with the 20-day range.
- The multiple is a per-seat constant in the service config, applied to the rolling ADR20. Recalibration point: row 485's formal read (hr-003).

- **Stop placement:** distance from the ENTRY FILL, never from a bar close. The app's NQ DB bars are still NQZ26 while orders go to MNQH27 (OPEN_DECISION `nq_db_bars_still_z26_after_roll_20261212`), about 280 pts apart. A stop priced off a bar would sit in the wrong place.
- **Exit:** clock only. The long goes RESOLVED / TIME_EXPIRED at 11:30:00, the short at 16:00:00. `sweepExits()` flattens (cv-078). The broker stop is the only price exit. **No price walk on NQ bars** for any of the four: `resolveSetups.js` must skip them, as it does for MES. P&L comes from broker fills ($2/pt MNQ, $5/pt MES, $2 round trip), in the closing transaction (cv-069 / cv-124).

## 2b. Sim1 is now a prop-account mirror: the conflict (13:08, the user's decision)

On 2026-12-12 the user set Sim1 to copy their LucidPro 50K evaluation (`docs/SIM1_PROP_MIRROR_DESIGN_20261212.md`):
- only OOB_ORB, VOL_CONTROL_CLOSE (MNQ) and STRONG_OPEN (MNQ) fire;
- each is capped at a **$200 stop**;
- cushion sizing starts fresh **Mon 12-14**;
- the account's limit is a -$2,000 end-of-day trailing drawdown.

Grind-up was paused for the same reason the expiry trades would clash: its median stop was $640.

At Monday's ADR20 (NQ 889.6, ES 159.9), the expiry stops are:

| Seat | Stop |
|---|---|
| NQ morning long | ~$445 |
| NQ Friday short | ~$890 |
| Each ES seat | ~$400 |

They also share time windows with the mirror's trades:
- STRONG_OPEN MNQ holds 09:59-11:59.
- OOB_ORB enters 10:00-11:29 and holds until 15:55, on MNQ or MES.
- VOL_CONTROL_CLOSE MNQ runs 15:50-16:00.

So an expiry trade either takes the MNQ seat first (and the mirror's trade is skipped as busy, or refused as opposite) or is skipped itself. Its losses also count against the shared $1,000 daily loss limit.

**Options put to the user:**
1. **Outside the mirror, like gold:** own stops, not in cushion sizing. It can bump mirror trades on expiry days. The mirror's record then contains non-mirror trades.
2. **ES seats only, outside the mirror:** this leaves the MNQ mirror trades alone, but can still collide with OOB_ORB_MES.
3. **Paper only for now:** the paper log records these exact rules from Monday (K1A_S / K1B_S, visible P&L, not blind). Revisit when the mirror ends or the range shrinks.
4. **Inside the mirror with the $200 cap:** at today's range every NQ and ES seat would be skipped (it needs NQ ADR20 under ~400).

**13:15, the user: "i need them to pass prop eval, some of these stops are big".** Look 1365 (`expiry_stop_calib.py --prop`) tests the trades with a stop at the $200 cap. At Monday's range that is 0.112 ADR20 on 1 MNQ and 0.250 on 1 MES. Today's dollars per trade:

| Trade | No stop | Tested stop | $200-capped stop | Stopped at the cap |
|---|---|---|---|---|
| NQ morning long | $88 | $93 | $50 | 57% |
| NQ Friday short | $256 | $201 | $182 | 62% |
| ES morning long | $31 | $32 | $13 | 28% |
| ES Friday short | $58 | $32 | $23 | 51% |

- Frequency: the NQ morning long fires about twice a month, the Friday short about 7 times a year.
- At the cap, the NQ trades lose about 6 times in 10 and add roughly $200 a month in expectation. The ES versions add almost nothing.

The build goes ahead in every case except 3 (seats OFF, shadow rehearsal). OPEN_DECISION `expiry_sim1_vs_prop_mirror_20261213`.

## 3. Data path (independent of the DB bar feed)

The reader is a new `scripts/mining/expiry_week_live.py`. It reuses `scripts/edge_plan/oob_orb_live.py` `find_active_scid()` + `read_rth_1m_window()` (hr-022). Those pick the contract file with the most ticks that day, so the roll is handled.

| Mode | When | What it does |
|---|---|---|
| `fire --root NQ\|ES [--write]` | at 10:00:00-10:00:40 ET (it waits for 10:00:03 itself) | Reads the 09:30 open and the completed 09:59 bar close. Needs the 09:30 bar, at least 25 of the 30 bars in 09:30-09:59, and a last tick within 120 s. It decides with `legs_for()` and writes ONE row to `expiry_week_events` (`sql/expiry_week_events_20261213.sql`, created 13:06), UNIQUE (root, trade_date). Prints the event as one JSON line. A run takes ~1.3 s and peaks at ~200 MB. |
| `selftest` | | Self-test |
| `replay --date D` | | Parity |

- **ADR20:** exactly the stat book's definition (`days.py`): the mean of the last 20 completed sessions' full-session high-low on the front contract.
  - The nightly `expiry_week_forward.py` step already loads `days.load()` for both roots. It writes `scratch/calendar_vault/forward/adr20_next.json` = {root: {for_date, adr20, last_session}}.
  - The live service refuses to trade if `for_date` != today, or if the file is missing (GUARD_ADR_STALE).
- **Fail closed:** STALE (no tick in 120 s, or too few bars), NO_SCID, a wrong contract (the chosen file's last tick is not today) and a missing ADR all mean no trade. Each leaves a SHADOW row with a GUARD_ reason and raises an alarm.
- **Known blocker, the USER's to fix:** the SierraChart-DTC instance records only NQZ26 / ESZ26. NQH27.scid and ESH27.scid were last written 12-03, and the other instance has had no NQ since 10-24. Until March charts are open, the reader reads December. That is fine for the direction read Mon-Thu, because only the direction is used. On Fri 12-18 at 09:30 December stops, so the Friday trade (and the whole roster) has no data unless the charts are on H27. The reader must alarm when the chosen contract is the one expiring this week.

## 4. Order path (zero new order-submission code, cv-078)

- **The new service:** `server/services/expiryWeekOrders.js`, on `createStrategyService()` (strategyOrderCore.js), modelled on `volControlCloseOrders.js`, which already has NQ + MES seats, ADR20 stops and a clock exit. Builder: read it first.
- **Each tick:**
  - at 10:00:00 on an expiry-week day (or the expiry Friday), start the reader for each enabled seat (`fire`);
  - turn each event into ONE ordinary `active_setups` row, ACTIVE / ACTIVE, `expires_at` 11:30:00 or 16:00:00;
  - otherwise leave a SHADOW twin through `guardShadowSql()` (cv-125 / cv-127).
- **The decideEntry ladder, in order:** disabled seat, not sim profile, not an expiry day, late (`maxAgeSec` 60 from 10:00:00), early close, disarmed, ADR stale, reader stale, busy (per root), roster log-only.
- **Five-place wiring (cv-076):** grep repo-wide for every site where `VOL_CONTROL_CLOSE_` / `VOL_CONTROL_CLOSE_MES_` / `OOB_ORB_MES_` appear (cv-107) and add the new prefixes alongside:
  - `setupTypes.js`: prefixes, `DESIGNED_TIMEOUT_EXIT_PREFIXES`, `getBetClass`, `isAmtTellSimExempt`, `rootOfSetupType` / `isMesSetupType` for the two MES names;
  - `orderSweep.js`: `MARKET_ENTRY_PREFIXES`, `COLLAR_EXEMPT_PREFIXES`;
  - `protection.js`: stop from the fill, for MNQ too;
  - `resolveSetups.js`: skip the price walk;
  - `setupExpiry.js`: clock exit;
  - `setupEligibility.js`: `SIM1_TRADE_ROSTER` as trials;
  - `sim1SwitchGate.js`: exempt on a sim profile only;
  - reconciliation checks `checkGenericResolution` / `checkUnflattened` / `checkDoubleEntry` on `EXPIRY\_%`;
  - `brokerPnlResolver` / `brokerPnlWriter`: broker fills;
  - `earlyCloseFlatten.js`;
  - `instruments.js` `instrumentForSetupType`;
  - `contractSymbol.js` `contractSymbolForSetupType`;
  - `server/index.js` start.
- **NOT in `MARKET_MECHANICS_PREFIXES`.** The nightly step-down never evaluates them.
- **Blind (SIM_FORWARD_TEST):**
  - `tournament.py` `is_demoted_setup` + `compute_blind_mask` (from 2026-12-14);
  - `scripts/lib/blindRegistry.mjs` (row 485, "its own paper log");
  - unified_account / leaderboard masks wherever GOLD_MONTH_ was added today.
  - Counts, entry time and fill gap only; never P&L.
- **Gates (hr-073):** read `docs/TRADE_PREVENTION_REGISTER.md`. New rows: GUARD_ADR_STALE, the reader STALE / NO_SCID / EXPIRING_CONTRACT cases, SKIPPED_BUSY. Shared gates: kill switch, sim profile, early close, roster log-only. The 09:30 dead zone does not apply (10:00 entry). The 16:00-18:00 zone does not apply (the entry is at 10:00; the 16:00 exit is a flatten, not an entry).
- **Interference with the NQ roster:**
  - Sim1 refuses an entry against an open position on the same account (docs/BREAK_RUN_SIM1_DESIGN_20261205.md line 45; docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md counts 43 such refusals).
  - A Friday short open 10:00-16:00 blocks every other MNQ roster long that day (break and run, grind-up, OOB ORB, the vol-control close). The 10:00-11:30 long blocks MNQ roster shorts in that window. The MES seats block only MES roster trades. The main model is on paper, so it is not affected.
  - This must be said to the user before switch-on.

## 5. hr-002 (RTH and Globex)

All four are RTH by construction (10:00 entry). The only Globex piece, the expiry-week Monday-night long (row 485 arm ONT), stays paper only. Recorded, not an untested gap.

## 6. Tests

- **Unit:** the calendar (12-14..17 long days, 12-18 Friday, 12-21 none), the decideEntry ladder, stop geometry from the fill (long below, short above, tick-rounded), seat isolation (an MNQ position does not block MES), ES seats off means no row at all and no reader start.
- **Order-path harness (cv-115):** entry fill, then the stop from the fill, then the 11:30 / 16:00 flatten; a stop-out; disarmed and busy skips. Every scenario ends with the one-working-stop invariant.
- **Reader parity:** `expiry_week_live.py replay` over the expiry weeks the Z26 .scid files cover (2026-10-12..16, 11-16..20) must match `expiry_week_forward.legs_for('K1A'/'K1B')` on the stat book bars (fire / no fire, the same direction). Entry prices within the bar-vs-tick tolerance.
- **Existing suites stay green:** test_order_path_harness, test_sim1_trade_roster, test_gold_month_orders, test_contract_symbol, test_replay_golden (no acd.js change expected).

## 7. Rollout

1. Build with ALL FOUR seats' enable flags OFF (`enabled: false`, `scanWhenDisabled: true`). The reader still runs on expiry days and every OK event becomes a `SKIPPED_DISABLED` SHADOW twin: a dress rehearsal.
2. Unit, harness and parity green.
3. My audit.
4. A review-only pass (hr-031 phase 3).
5. A restart only when truly flat, with the user's OK.
6. Confirm the first live order's symbol (MNQH27 / MESH27) and its fill. Watch the first stop placement from the fill.

**2026-12-13 15:23, steps 4-5 done for the Friday seats.** Review-only pass (Sonnet, read-only): no blocking defect. Taken: F1, the live reader no longer decides on a forward-filled close (a missing 09:59 bar = STALE, no order; replay keeps the paper log's forward fill). Recorded, not changed: the NQ feed gate also covers the MES seats (fail-closed), expiry rows are read by the main model's shared gates, the clock exit writes its P&L from the exit fill a moment later (same as gold), a zero / tiny ADR has no plausibility floor, one transient reader failure loses the day (fail-closed). The user's pick (decision `expiry_sim1_vs_prop_mirror_20261213`): **Friday short seats ON (MNQ + MES), outside the prop mirror; morning long seats OFF (paper only).** Step 6 is owed on Fri 2026-12-18 at 10:00 ET, and needs the SierraChart-DTC charts on NQH27 / ESH27 first.

## 8. The paper log mirrors Sim1

Row 485 already logs K1A / K1B with no stop. Before the first forward session, Addendum B adds the stopped versions as described arms:
- `K1A_S`: the seat's stop (NQ 0.25, ES 0.50 ADR20);
- `K1B_S`: 0.50 ADR20 stop (both markets).

A stop counts as hit when a bar's high or low reaches it. The fill is at the stop, or at that bar's open if the bar opened beyond it (cv-030). So the exact Sim1 rules also get a forward record that is not blind.
