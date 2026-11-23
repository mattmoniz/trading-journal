# Claude Handoff — 2+ Year NQ+ES+IV Mining (`T-IV1`) & 5 Low-Frequency Setup Audit

**Date:** `2026-11-23`  
**Author:** Antigravity (Gemini)  
**Compliance:** Read-only PostgreSQL (`conn.set_session(readonly=True)`), zero route/production edits made, sealed window `2025-05-17..2026-06-14` strictly untouched (`assert_no_sealed` enforced on all SQL/Parquet reads). Look ledger entries logged BEFORE reading outcomes: `id = 466` (`2023–2025` explore) and `id = 467` (`2026` OOS validation).

---

## 1. Track 1 — `OPENING_DRIVE_15MIN` & `MAJOR_PIVOT_DEFENDED_BREAK` Fixes + 3 Low-ROI Prunes

Funnel and DB lag audit script: `scratch/audit_5_slow_detectors_funnel.mjs` (outcome-blind, `2026-06-15..2026-11-20`, `115` RTH sessions).  
*(Note: `RTH_FLUSH` and `MOMENTUM_CHASE` were excluded because `J31` already tested and rejected `k×ATR20` / `HIGH` GARCH loosening on 2026-11-23, look `id=465`, `scratch/hydrogen_queue_reports/J31.md`.)*

### A. Actionable Fixes (Keep & Repair)

1. **`OPENING_DRIVE_15MIN_LONG/SHORT` — 8/19 Qualifying Days Silently Dropped (`2026-08-11..11-20`)**
   - **Evidence:** Across `74` RTH sessions since the `2026-08-11` launch, `20` sessions classified `OPEN_DRIVE` (`15m OR`), and **`19`** qualified (`12` immediate `driveMag >= 0.479` at `10:15`, `7` exact pullback touches). Yet `active_setups` only contains **`11`** rows (`5` LONG resolved, `5` SHORT resolved, `1` SHORT expired).
   - **Missing immediate days (`mag >= 0.479`):** `2026-08-13` (`0.80`), `2026-09-23` (`1.46`), `2026-11-05` (`0.65`), `2026-11-10` (`0.51`) — plus `4` pullback days (`09-09`, `09-28`, `10-02`, `10-28`). Zero rows exist for these days in `gated_candidates` or `active_setups.selected_over`.
   - **Code pointers:**
     - `server/services/acdCandidateBuilder.js#L641-L725` (`odAlreadyFiredToday`, `allRthBarsRow` / `odConfirmCloseBar`, immediate vs pullback `-15..+5 pt` static band at `#L702-L704`)
     - `server/routes/acd.js#L5425` & `server/services/shadowPersister.js#L182-L215` (silent `.catch(() => ({ rows: [] }))` on INSERT or `if (!shadow || shadow.type === active?.type)` / upstream `acd.js` poll skipping)
   - **Suggested fix:** Trace why `2026-11-05` (`390` clean RTH bars in DB, other setups fired all day) produced zero `OPENING_DRIVE_15MIN` rows and zero `gated_candidates` traces; remove `.catch(() => ({ rows: [] }))` silent swallow or log skipped immediate drives; optionally replace static `-15..+5 pt` pullback band with causal ATR scaling in a separate prereg.

2. **`MAJOR_PIVOT_DEFENDED_BREAK` — `42%` Expiry Rate (`4` `SESSION_CLOSED`, `4` `NOT_FILLED`, `6` `TIME_EXPIRED`, 1 `36.92m` Outlier)**
   - **Constraint (`hr-023`):** **`MAJOR_PIVOT_DEFENDED_BREAK_SHORT` is currently in `SIM_FORWARD_TEST` (`prereg A30c`, `readAt: 30`, `server/services/setupEligibility.js#L126`) with `10` resolved rows so far — do NOT modify `ZIGZAG_THRESHOLD = 1.5` or exit rules until `A30c` reaches 30.**
   - **Audited DB evidence (`active_setups`, `>= 2026-06-15`):** `33` rows total (`19` resolved, `14` expired, `avg_zone_diff = 0.00`):
     - `EXPIRED` breakdown (`14` rows): `4` `SESSION_CLOSED` (`0.52–1.15 min` lag), `4` `NOT_FILLED` (`0.65–2.86 min` lag), `6` `TIME_EXPIRED` (`1.86, 2.74, 3.32, 36.92 min`, etc.). The earlier `4.08 min` / `5.70 min` mean lag was skewed by a single **`36.92 min` outlier on `2026-10-14`**; Nov rows consistently insert at `0.15–1.15 min` lag.
   - **Code pointers:** `server/services/majorPivotDefendedBreakDetector.js#L76-L80`, `#L123-L148`, `#L266-L276`.
   - **Suggested action:** After `A30c` reaches `30`, check what caused the `2026-10-14` `36.92 min` spike and `NOT_FILLED` zone misses rather than assuming a uniform 4-minute lag.

### B. Prune / Archive Candidates (`< 10` rows since Sep launch)

| Setup | DB Rows (`>= 2026-06-15`) | Funnel (`115d`) | Root Cause & Recommendation |
|---|---:|---:|---|
| **`MINOR_DEFENDED_LEVEL`** | `9` (`4` res, `5` exp, `0` SHORT res) | `16` (`from 2,496 denials`) | `1,162` `0.25×` pivots -> `2,496` denials collapsed **99.4%** (`-> 16`) by 5 stacked `1m` push-bar order-flow AND-gates (`#L254-L282`). Also detects on `5m` bar close (`#L225`) while stamping `fired_at` to an earlier `1m` push bar (`#L285`) + `90s` cache -> **`4.0–8.4 min` lag**, causing `5/9` expiries. **Drop/archive** unless re-tested with `5m`-close timestamps and relaxed order-flow cuts. |
| **`STALL_DEFENDED_LEVEL`** | `3` (`3` SHORT res, `0` LONG) | `39` (`132` at `SWING=15`) | Stacked intersection: `11,077` RTH windows -> `862` quiet `p10` -> `494` near `level_prices`, but `SWING_WIDTH = 40` (~6.75 hr fractal pivot within 24h & `±0.02× ATR20`) cut `862 -> 63` (`39` with levels). Stamps `5m` bucket *start* (`#L323`) + `4m` cache -> up to `15.15 min` lag. **Drop/archive** unless rebuilt cleanly around `SWING_WIDTH = 15`. |
| **`IB_LOW_PNR_SHORT`** | `3` (`2` res, `1` exp) | `5` (`14` at `Z=2.0`) | Pure tail rarity: `Z_THRESHOLD = 3.0` (`#L52`) while `close < ibLow` occurred on only `5/115` days (`~1/month`, zero hidden early-break bug: `any_z3 = 5`, `first_z3 = 5`). **Drop/archive**, or re-test `Z = 2.0` (`14` fires) on `2023–2025` explore first. |

---

## 2. Track 2 — `2+` Year `NQ + ES + CBOE IV` Mining & `2026` OOS Validation

- **Explore script & report (`2023-03-09..2025-05-16`, Look `id=466`, `545` clean days):** `scratch/explore_nq_es_iv_mine.py` -> `reports/nq_es_iv_explore_mining_2026-11-23.json`
- **2026 OOS validation script & report (`2026-08-05..2026-11-20`, Look `id=467`, `76` unseen OOS days):** `scratch/t_iv1_2026_validation.py` -> `reports/t_iv1_2026_validation_2026-11-23.json`

### Key Data Hygiene Catches (Verified in `scratch/explore_nq_es_iv_audit.py`)
1. **`price_bars_es` vs `price_bars_es_front`:** Raw `price_bars_es` mixes overlapping quarterly contracts (`ESM3+ESU3`, `ESM5+ESU5`), inflating RTH counts to `415..780` and corrupting `1m` NQ–ES correlation to `-0.095`. Always use canonical view `price_bars_es_front` (`max_es_rth_bars = 390`, median `corr_1m = 0.9068`, min `0.7131`).
2. **`nq_roll_stitches.json` timestamps:** Stitches have `"ts"` keys at `00:00:00` or `18:00:00` (`176–210+ pt` step_pts); both NQ stitches and `es_front_calendar` contract flips must be excluded when computing overnight returns/ranges (`10` roll sessions in `2023–2025`).
3. **Post-holiday IV rows (`iv_daily_history`):** On `13` post-holiday sessions, `VIX` had a holiday-date row without `VXN/VIX1D/VIX9D/VVIX`; reuse `scripts/lib/iv_features.py` (which ignores VIX-only holiday rows) or `.ffill()` prior closes per symbol.

### Verified Findings (Post-Audit, see `scratch/audit_findings_checks.py`)
1. **Frozen `2023–2025` Ridge Range Model (`16` causal pre-09:30 IV + Globex features, zero refit) vs `ADR20 + VXN` OOS on `2026`:**
   - Explore WF OOF (`311` days `2024-02..2025-05`): `R² = 0.4684` (`MAE = 0.475%`) vs `ADR20 + VXN` baseline `R² = 0.3458` (`MAE = 0.530%`).
   - Unseen `2026` OOS (`76` days `2026-08-05..2026-11-20`): raw `R² = 0.3094` vs baseline `-0.0533` — **audit caveat:** most of that `R²` gap was **level bias** (`baseline mean log bias = +0.318` vs `ridge +0.078`). After removing constant mean offset, `R²` is **`0.331` vs `0.318`** and Spearman rank correlation is **`0.552` vs `0.482`** (better level calibration + modest `+0.07` rank gain).
   - Note per `docs/KNOWN_ISSUES.md`: pre-2025 NQ 1m history from `2023-03-03..2025-05-26` was rebuilt from Sierra `.scid` ticks on `2026-10-19` (`price_bars_nq_history_rebuild_backup_20261019`); pre-`2023-03-03` remains daily placeholder rows.
   - **RTH Trend/Chop (`|Close-Open|/Range`) is NOT predictable pre-open:** `OOF R² = -0.0351`.
2. **`T-IV1` (`VIX1D / VIX >= rolling P75`) Verdict (`MODEL_SPEC_V3` §6):**
   - Stand-alone on `2026` (`76`d): `>= P75` (`N = 23`) = `1.952%` range (`1.330×` ADR20) vs `< P75` (`N = 53`) = `1.178%` (`0.960×` ADR20). Confirmed under **Newey-West HAC (5 lags)**: Explore `t_HAC = 4.92` (`p < 0.0001`, `N = 520`), `2026` OOS `t_HAC = 2.57` (`p = 0.0102`, `N = 76`).
   - **Incremental check over `ADR20` + `09:30` delayed `VX1` (`N = 76`):** **`t = 1.244, p = 0.218`** (continuous `log(VIX1D/VIX)`: `t = 1.315, p = 0.193`). *(Audit note: the `Head 1` `p = 0.682` control from `features_head3_rth.parquet` was invalid because `features_head3_rth.parquet` rows occur at `15:35–18:49 ET`, mean `15.77h`, NOT `09:30` — test directly against morning `Head 1` before deciding `sigma_IV_floor`, though `VX1 + ADR20` alone already absorbs `p = 0.218`.)*
3. **Clean `MARKET_MECHANICS` Portfolio (`headline_sim1_active`, `773` fires, `LIVE` lag band, blind excluded):**
   - `RTH` on `VIX1D/VIX >= P75` (`N = 242`): `+$14.02/fire` (`+$3,391.90`, `t = +1.52`) vs `< P75` (`N = 450`): `+$1.93/fire` (`t = +0.36`).
   - **`Globex × T-IV1` FAILS half-split & concentration audit (do NOT use as a gate):** In H1, `GBX_IV_HI` (`n=5`) was `+$81.02/fire` vs `GBX_IV_LO` (`n=17`) `-$59.10/fire`; in H2, it flipped (`GBX_IV_HI` `n=34` `-$136.27/fire`, 5 days = `153%` of loss; `GBX_IV_LO` `n=25` `+$194.74/fire`, 5 days = `147%` of gain).
4. **Generic `2023–2025` Cross-Asset/ORB Exploration:** `9` standalone setups (`GLX_NQ_ES_DIV`, `15m_ES_NQ`, `ONH/ONL_SWEEP`, `ORB15`) all failed `t >= 2.0` after `$2.00` RT comm + `1t/2t` slippage.

### Recommended Spec/Integration Next Steps for Claude
1. Treat the frozen `2023–2025` `IV + Globex` Ridge model as a **level-calibrated pre-open range baseline (`Spearman = 0.552` vs `0.482`)**, and keep `sigma_IV_floor` OFF pending a proper morning-`Head 1` + `VX1` incremental prereg (`ADR20 + 09:30 VX1` alone gave `p = 0.218`).
2. Do **NOT** gate Globex trades on `VIX1D/VIX >= P75` (sign-flipped across H1/H2 and 5-day concentrated).
3. Diagnose `OPENING_DRIVE_15MIN` silent drops (`8/19` post-`08-11`), wait for `MAJOR_PIVOT_DEFENDED_BREAK_SHORT` (`A30c`, `readAt: 30`) before touching `MAJOR_PIVOT`, and confirm archiving `STALL_DEFENDED_LEVEL`, `IB_LOW_PNR_SHORT`, and `MINOR_DEFENDED_LEVEL`.

---

## 3. Track 3 — Fade vs. Market Mechanics Regime Routing & `VACUUM_EXP` Test (Look `id=468`)

- **Script & full report (`2026-07-09..2026-11-20`):** `scratch/test_fade_vs_mm_regime_routing.py` -> `reports/fade_vs_mm_regime_routing_2026-11-23.json`
- **Live event check (`2026-11-23` `08:55` move):** Observed `vacuum_live_events` `id=462` (`08:55 ET`, `26,080`, `direction=+1`, `fwd30=+422.5 pts`, `net_stop25=+420.5 pts`) stamped **`SKIPPED_NOLEVEL`** due to `server/services/vacuumLiveOrders.js#L21` (`gbxRequireOpenLevel: true`, `levelClasses: ['GLOBEX_LEVEL', 'VALUE_FADE']`), while `amtTellOrders.js#L37,49` blocks `< 10:00 ET` and pauses `AMT_TELL_LONG`.

### Key Findings (`LIVE` lag band, blind `SIM_FORWARD_TEST` excluded)
1. **Broad `FADES_EX_DEMOTED` (`VALUE_FADE + GLOBEX_LEVEL`, `N = 7,313`, `97d`) loses across *all* volatility regimes — cannot anchor a "low-vol Fade / high-vol MM" switcher:**
   - Overall: `-$1.95/fire` (`-$14,286.90`, `t = -2.03`; `dollars_R -$1.55/fire`, `t = -1.67`; negative in both `H1 -$1.69` and `H2 -$2.49`).
   - Negative across every `VX` state (`STRESS -$2.84 t=-2.12`, `NEUTRAL -$0.24`, `CONTANGO -$0.98`), every `ADR20` tercile (`LOW -$1.80`, `MID -$2.24`, `HIGH -$2.41`), every `VX1` tercile (`-$1.03` to `-$2.28`), and `T-IV1` (`NORMAL -$1.36`, `HI_P75 -$2.95`).
   - Out-of-sample `H1 -> H2` routing: `H2` `MM_HEADLINE` alone made **`+$8,536.60`** (`+$22.06/fire`, `N=387`); running broad Fades alongside wiped it out to `+$124.10` (`FADES` `-$8,412.50`, `t=-2.10`). Only the curated `A30/A30b/A30d` fades belong in calm regimes, never the broad fade pool.
2. **`MM_HEADLINE` (`N = 847`, `86d`, `+$6.78/fire`, `+$5,739.30`; `MM_RTH` `+$7.97/fire t=+1.73`) thrives in active/mid-to-high volatility and bleeds in dead low-vol states:**
   - Positive in **both `H1` and `H2`** under **`VX STRESS`** (`+$5.32/fire`, `H1 +$0.58`, `H2 +$9.50`) and **`VX NEUTRAL`** (`+$45.39/fire`, `H1 +$6.50`, `H2 +$116.04`), while `CONTANGO` was `-$0.80/fire` (`H1 -$14.57`).
   - Monotonic across pre-open range: `GLX_LOW -$3.25` -> `GLX_MID +$2.58` -> `GLX_HIGH +$11.76`; `ADR_LOW -$7.57` -> `ADR_MID +$1.97` -> `ADR_HIGH +$26.68`; `RIDGE_LOW -$2.20` -> `RIDGE_HIGH +$11.94`.
   - **Takeaway:** Volatility/range gating works best as a **throttle on `MARKET_MECHANICS` (avoid `ADR_LOW / GLX_LOW / CONTANGO` chop)** paired with the **curated `A30` fades** — not broad `VALUE_FADE` routing.
3. **`VACUUM_EXP` (`2026-11-09..2026-11-20`, `N = 224` taken events):**
   - `RTH` (`N = 166`) earned **`+$12.28/trade` (`+$2,038.40`)** on its 30-bar hold; adding a `2.0× ETR` all-day runner trail degraded `RTH` to **`-$2.75/trade` (`-$457.20`)** and overall to `-$7.25/trade`.
   - `Globex` (`N = 58`) lost **`-$29.99/trade` (`-$1,709.50`)**, and removing `OPEN_LEVEL` alone did not rescue Globex (`SKIPPED_NOLEVEL` `N = 14`, `-$54.99/trade`, insufficient sample `< 20`; `LINKED` `N = 20`, `-$31.71/trade`). By `VX`, `VACUUM_EXP` lost in `STRESS` (`N = 93`, `-$13.91/trade`) and earned in `CONTANGO` (`N = 117`, `+$13.65/trade`).
   - **Takeaway:** `VACUUM_EXP` works best in `RTH` + `CONTANGO` with its 30-bar hold; rather than blindly removing `gbxRequireOpenLevel` in Globex, pause/re-evaluate Globex `VACUUM_EXP` vs non-fade `RTH` volatility filters.

---

## 4. Track 4 — Live Post-Shock Machine-Gunning (`2026-11-23` Morning) & Cooldown Calibration Request

### A. What Happened Live Today (`2026-11-23 08:55–10:31 ET`)
- `08:55 ET`: NQ surged `+950` pts (`25,873 -> 26,825`, peaking `27,137` at `09:30` before dumping `-687` pts to `26,450`). `VACUUM_EXP_LONG` (`id=462`, `26,080`, `fwd30=+422.5 pts`, `net_stop25=+420.5 pts`) triggered cleanly at `08:55` but was skipped (`SKIPPED_NOLEVEL` via `gbxRequireOpenLevel`).
- `09:36–10:31 ET`: Once RTH opened into post-spike chop, `ACTIVE` setups suffered `-$862.50` across 6 straight broker `STOP_HIT`s (`177016` `VACUUM_EXP_LONG -$198`, `177058` `VACUUM_EXP_SHORT -$87.50`, `177061` `AMT_TELL_SHORT -$207`, `177063` `VACUUM_EXP_SHORT -$103`, `177073` `VACUUM_EXP_SHORT -$153`, `177127` `VACUUM_EXP_SHORT -$114`), plus `177128` `AMT_TELL_SHORT` (`10:30:54`) still open (`10:21` winning `VACUUM_EXP_LONG` `id=475` `+$162` was `SKIPPED_BUSY`).
- **Four structural causes observed:**
  1. `VACUUM_EXP` (`strategyOrderCore.js#L29-L38, #L108-L120`, `vacuumLiveOrders.js#L53-L68`) has **zero post-stop cooldown and zero consecutive-stop brake** — firing `3` `VACUUM_EXP_SHORT` stopouts in `10` minutes (`09:59`, `10:03`, `10:09`) plus `10:28`.
  2. `2.5 × ETR` stops (`51–57` pts from `500V` `EMA10(TR)`) sit inside `100–150` pt post-shock `1m` swings.
  3. `AMT_TELL` is currently asymmetric (`amtTellOrders.js#L37` `longOrdersPaused: true` while `AMT_TELL_SHORT` + Book-C flips stayed active into a `+1,600`-pt rally day).
  4. **Time-based stops check (`vacuum_live_events`, `11-09..11-20` + today):** Pure `30`-bar time hold (`net_nostop`) would have worsened today's 5 linked stops (`-$939` vs `-$661`), while Bar-6 early exit (`b6_net_b`, `scripts/vacuum_live/bar6_status.py`) cut `10:28` (`-$105.90 -> -$33.00`) and trimmed `Globex` bleed (`-$29.99 -> -$11.05/tr`), **but** missed `09:59/10:03/10:09` (stopped before bar 6, `b6_status=NA`) and halved `RTH` profit (`+$12.28 -> +$5.75/tr`). Time-based stops alone do not stop rapid post-stop re-entries.

### B. Multi-Fire Cooldown Audit Across `MM_HEADLINE` (`2026-07-09..2026-11-20`, `N = 847`, Look `id=468`)
- `1st_fire` (`N = 391`): **`+$11.79/fire`** (`+$4,609.75`) vs `2nd+_fire` (`N = 456`): **`+$2.48/fire`** (`+$1,129.50`).
- **Time-gap decay on repeat fires (`N = 456`):**
  - `< 30 min` (`N = 224`): **`-$2.90/fire`** (`-$649.50`)
  - `30–60 min` (`N = 90`): **`+$19.06/fire`** (`+$1,715.50`)
  - `>= 60 min` (`N = 142`): `+$0.45/fire` (`+$63.50`)
- **Repeat-fire bleeders missing from `REFIRE_COOLDOWN_MINUTES` (`server/services/acdRiskGates.js#L75-L84`):**
  - `FAILED_SWEEP_REVERSAL_LONG` (`26` repeat fires: **`-$80.15/fire`**, `-$2,084.00`)
  - `FAILED_AUCTION_LONG` (`120` repeat fires: `-$4.85/fire`, `-$582.50`)
  - `STACK_VOL_BREAK_LIVE_LONG` (`31` repeat fires: `-$11.60/fire`, `-$359.50`)
  - `VALUE_AREA_RESPONSIVE_LONG` (`20` repeat fires: `-$12.68/fire`, `-$253.50`)
  - Plus `VACUUM_EXP_*` & `AMT_TELL_*` (`strategyOrderCore.js` never checks `REFIRE_COOLDOWN_MINUTES`), and `STOP_SWEEP_SHORT` (omitted while `STOP_SWEEP_LONG: 30` is present). Meanwhile `VACUUM_EXP_LONG/SHORT` repeat fires were net positive overall (`+$11.38` / `+$7.16`), so a blind cooldown after *winning* trades could clip trend follow-ups.

### C. Request to Claude (Calibrate Per `hr-003` — No Arbitrary Literals)
1. **Calibrate post-stop cooldowns (`H1 -> H2` split, conditioning specifically on prior `STOP_HIT` vs `TARGET_HIT`)** across `VACUUM_EXP`, `AMT_TELL`, and the uncovered `REFIRE_COOLDOWN_MINUTES` repeat-fire setups (`FAILED_SWEEP_REVERSAL_*`, `FAILED_AUCTION_*`, `STACK_VOL_BREAK_LIVE_*`, `VALUE_AREA_RESPONSIVE_*`, `STOP_SWEEP_SHORT`) — e.g. testing rolling hold-duration multiples or causal minute/bar buckets (`15m/30m/60m`) rather than guessing a fixed constant.
2. **Test a data-derived consecutive-stop daily halt & extreme post-shock volatility brake** for `VACUUM_EXP` / `AMT_TELL` (plus pausing `Globex VACUUM_EXP` vs `RTH`-only, and reviewing `AMT_TELL` one-sidedness while `longOrdersPaused` is on).
