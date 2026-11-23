# Pre-registration: 1-MNQ Promotion Ladder & Automatic Step-Down (2026-11-22)

Status: FROZEN at merge commit `ef7cfd6` (2026-11-22, audited by Claude; F_date = 2026-11-23); **ZERO post-freeze outcomes read prior to freeze**).
Supersedes: `scripts/hydrogen_queue/job_B_promotion_ladder.md` (draft brief; superseded in full by this document).
Starting structure: `scratch/model_v3/trade_lead_J10.md` item 6 and `scratch/model_v3/trade_lead_J10_validation.md` point 6.
Register row: `docs/IMPROVEMENT_REGISTER_20261104.md` row `132`.

> **A30 Continuity Rule (No Mid-Stream Edits):** The 12 existing `SIM_FORWARD_TEST` streams in `server/services/setupEligibility.js#L119-L131` (`A30`, `A30b`, `A30c`, `A30d`) continue untouched under their own pre-registered `readAt` (`60` or `30` resolved Sim1 broker rows). This prereg governs all **new** promotions and step-downs from `F_date` (`>= 2026-11-23`) onward.

---

## 1. Hypothesis

Enforcing a four-tier `1 MNQ` promotion ladder (**SHADOW -> Sim1 -> Evaluation Account -> Real Funded**) with explicit user approval (`go`) at every step up, **automatic step-down** (no user `go` required) on trailing deterioration or cushion breach, and evaluation of simulated stages strictly on the **`LIVE` (`live_band`) and `STRESS` delay bands** (plus broker truth once on Sim1/Eval) — **never** on the fast `15 s` `REALISTIC` band (`claim fire_sim_delay_sensitivity_20261122`) — prevents fast-fill illusions and unvetted setups from reaching evaluation/real capital while advancing genuine `MARKET_MECHANICS` edges.

Every threshold in this prereg is strictly one of:
1. an **external account/instrument rule** (`$2,000` EOD trailing drawdown, `$3,000` target, `$1,000` locked floor, `$2.00/pt`, `$2.00` RT commission, `1 MNQ` cap),
2. a **pre-registered statistical criterion** (house `N >= 20` / `G >= 20` floor, bootstrap CI, Holm step-down, `co-025` MDE), or
3. **derived from a named rolling distribution** (`hr-003`; `live_lag.json`, `VaR_hold`, `Q95_1m_buffer`, Sim1 `P95` slippage).

Zero bare numeric literals are used without an explicit source of one of those three types.

---

## 2. MDE Printed First (`co-025`)

- **House retirement bar (`co-025`, `CLAUDE.md`):** `0.015 * ADR20`.
  - Outcome-blind `NQ_minutes.parquet` full-session `ADR20` median over `2026-07-09..2026-11-20` = **`512.4 pt`** -> `0.015 * 512.4 = 7.7 pt = $15.4 / trade` on `1 MNQ` (note: DEV RTH/full reference in `docs/MSM_HEAD3_PREREG_20261118.md#L9` was `595 pt` -> `8.9 pt = $17.9 / trade`).
  - At every counted candidate read, `0.015 * median(ADR20)` over the counted forward sessions' `NQ_minutes.parquet` is computed and compared against the candidate's realized 80%-power MDE (`2.80 * SE_boot` for two-sided `alpha = 0.05`; `t_alpha_holm * SE_boot` at the realized Holm step).
- **Pre-read MDE `[GUESS]`:** For a `MARKET_MECHANICS` family with `trade_sd` in `$40–$80/trade` on `1 MNQ`, `N = 20..60` fires across `>= 20` days yields `SE ~ $6–$15/trade` and unadjusted 80%-power MDE `~ $17–$42/trade`, reaching `<= $15.4/trade` once `N >= 40–100` depending on per-trade SD and day-clustering.

---

## 3. Population & Blind Rules (Outcome-Blind)

- **Ladder scope (`SHADOW -> Sim1`):** `setupKind(setup_type) === 'MARKET_MECHANICS'` (`server/config/setupTypes.js#L771-L783`), excluding approximate setups (`family` in `APPROXIMATE_FAMILIES`, `scripts/fire_sim/leaderboard.py#L46-L52`, e.g., `POC_ROTATION_JOIN`, parity corr `0.464`). `VALUE_FADE` and `GLOBEX_LEVEL` remain in `MONITOR_ONLY_BET_CLASSES` (`scripts/calibrate_live_roster.mjs#L25`) and do not enter this ladder.
- **Clean fire filter (reusing `scripts/fire_sim/leaderboard.py#L10-L13`):** `is_cluster_primary == True`, `REAL_TRADE_FILTER` (`pass_real == True`), `create_lag_min <= 5` (or null), `valid_geometry == True`, `sim_exit_model IN SIMULABLE_MODELS`, and `16:00–18:00 ET` excluded (`cv-051`).
- **Forward start:** Counted strictly on fires with `session_date >= F_date` (`>= 2026-11-23`, or freeze date if later). No pre-freeze fire may be used to pass a post-freeze promotion step.
- **Blind rules:**
  - Sealed window `2025-05-17..2026-06-14` is never read.
  - Blind `SIM_FORWARD_TEST` streams after `addedDate`, H60 watch log P&L, and U1 remain blind and masked (`leaderboard.py#L14-L15`) until their own pre-registered reads complete.
  - Counts only (`n`, `days`, fill counts) may be inspected nightly to check readiness; outcome reads happen ONLY at triggered checkpoints with one ledger look logged via `scripts/msm/log_look.mjs`.

---

## 4. Exact Metrics & Tier-by-Tier Promotion Rules

### Tier 1: `SHADOW -> Sim1` (`SIM_FORWARD_TEST`, `1 MNQ`)
Evaluated per `MARKET_MECHANICS` family (or specific setup_type if direction-split) once post-freeze count reaches **`n >= 20` clean cluster-primary fires AND `days >= 20` distinct sessions** (`ANTIGRAVITY_CONSTRAINTS.md#L46` `N >= 20` floor + `G >= 20` day-cluster minimum):
1. **Band requirement (never `REALISTIC`):** Scored on **`LIVE` band** (`scripts/msm/fills.py#L29-L37`, `live_band(resolve_live_delay(...))` from causal `live_lag.json`) **AND** **`STRESS` band** (`fills.py#L25`). `REALISTIC` (`15 s`) is informational only and never gates.
2. **Positive EV & CI:** `LIVE` empirical-Bayes `shrunk_mean > $0` AND 80% CI lower bound (`Z_80 = 1.2816`, `leaderboard.py#L43,242`) `> $0` on **both** `LIVE` and `STRESS`.
3. **Multiplicity (`Holm`):** Across all `m` `MARKET_MECHANICS` families reaching `n >= 20, days >= 20` at that batch read, one-sided day-block bootstrap `p`-values (`B = 10,000`, seed `20261123`) on `LIVE` must clear **Holm step-down at family-wise `alpha = 0.10`** (matching `ROSTER_CORRECTION.alpha = 0.10` in `scripts/calibrate_live_roster.mjs#L40`).
4. **Stability:** Both chronological halves (`h1 > $0` and `h2 > $0`, `calibrate_live_roster.mjs#L68-L70`) AND leave-best-day-out `LIVE` mean `> $0` (`calibrate_live_roster.mjs#L72-L78`).
5. **Evaluation-rule survival (`EvaluationAccount`):** Simulate day-block resampled `1,000` attempts (`250`-session cap) through `EvaluationAccount` (`scripts/fire_sim/model_r_shadow.py#L63-L68,404-523`) using `LIVE`-band MTM paths under external rules (`+$3,000` target before `best_eod - $2,000` trailing floor, `$1,000` locked floor): `P(pass)` must **strictly exceed the zero-mean centered-return `EvaluationAccount` null `P_null(pass)`** (the exact null pass rate for that family's centered payoff distribution, anchored near the `$2k / ($2k + $3k) = 40.0%` symmetric gambler's-ruin baseline).
6. **Gate:** Flag candidate to user; **user explicit `go` required** to add to `SIM_FORWARD_TEST` (`server/services/setupEligibility.js#L119`) or re-enable in `MARKET_MECHANICS_SIM1`.

### Tier 2: `Sim1 -> Evaluation Account` (`1 MNQ`, `$3k` target / `$2k` EOD trailing floor)
Evaluated per Sim1-active setup family once post-freeze Sim1 filled broker rows reach **`n >= 60` fills** (matching the house `A30` read sample in `setupEligibility.js#L117`) **OR** (`n >= 20`, `days >= 20`, and realized 95% CI MDE `2.80 * SE <= 0.015 * ADR20`):
1. **Broker truth P&L:** Computed from `order_placements` + `trades` CumPL diff / `brokerPnlResolver.js`, strictly net of `$2.00` RT commission (`server/config/instruments.js`).
2. **Net CI & Multiplicity:** **95% day-block bootstrap CI lower bound `> $0`** (`B = 10,000`, two-sided `alpha = 0.05`, equivalent to one-sided `p < 0.025`), clearing **Holm step-down at `alpha = 0.05`** across candidates evaluated for evaluation promotion.
3. **Stability & Simulator Agreement:** Both chronological halves `> $0`, leave-best-day-out **95% CI lower bound `> $0`** (`calibrate_live_roster.mjs#L72-L78`), AND `LIVE`-band `fire_sim` mean over the same fires agrees in sign (`> $0`).
4. **Evaluation Drawdown Fit (no bare dollar cap):** Run the observed Sim1 fill sequence + `1,000` day-block resampled attempts through `EvaluationAccount` (`model_r_shadow.py#L404-L523`):
   - **0 breaches** on the observed post-freeze Sim1 sequence;
   - Observed max intraday drawdown `< $2,000 - Q95_1m_buffer` (where `Q95_1m_buffer = compute_kill_buffer_per_contract()` over the trailing `60` clean sessions, `model_r_shadow.py#L75,143-162`, a rolling-distribution safety margin rather than an arbitrary dollar cap);
   - Resampled `P(pass)` beats `P_null(pass)` with **95% bootstrap CI lower bound `> P_null(pass)`**.
5. **Gate:** User explicit `go` required; **order preference:** `STOP_SWEEP` first (pending A30 pass), `OPEN_DRIVE` second.

### Tier 3: `Evaluation Account -> Real Funded` (`1 MNQ` base, `orderSweep.js#L333`)
1. **External rule:** Pass the evaluation (`+$3,000` realized equity before touching the `$2,000` EOD trailing floor, `MODEL_SPEC_V3` §5.1).
2. **Execution parity (`hr-003`):** Evaluation realized single-trade slippage (`median(eval_slip)`) stays within the **trailing-60-session `P95` of Sim1 slippage** (`order_placements` / `trades`), and evaluation broker fills (`n >= 20`, `days >= 20`) keep combined Sim1 + Eval 95% day-block CI `> $0`.
3. **Gate:** User explicit `go` required. Scaling `> 1 MNQ` stays gated separately behind `MODEL_SPEC_V3` §5.4 (`K_shadow >= 2` majority on forward fires, forward `P(pass)` beating `1 MNQ`, explicit user code edit to `orderSweep.js#L333`).

### Tier 4: Automatic Step-Down (NO User `go` Required)
Per `feedback_halt_vs_arm_asymmetric_permission`, risk reduction and halts are **automatic**; only promotion / re-arming requires user `go`:
1. **Setup Demotion (`Eval/Real -> Sim1`, or `Sim1 -> SHADOW`):** Demote immediately when ANY holds:
   - Trailing **`20` resolved broker fills** (`N >= 20` house floor, `ANTIGRAVITY_CONSTRAINTS.md#L46`) have **90% day-block bootstrap CI upper bound `< $0`** (one-sided `alpha = 0.05` evidence of negative EV);
   - `SETUP_STATUS` flips to `SUPPRESS` (`orderEligibility.js#L72-L74`);
   - `model_r_shadow.py` triggers `VAR_VETO` with `reason = 'ev_non_positive'` (`shrunk_mean <= 0`, `model_r_shadow.py#L344-L352`).
2. **Account-Level Contract Step-Down & Halt (`model_r_shadow.py#L274-L473`):**
   - When `K_shadow = floor(f_risk * cushion / VaR_hold) < K_cap` (`model_r_shadow.py#L359-L375`, with rolling `VaR_hold = Q95(mae_pts / sigma) * sigma_eff * $2 + Q95(exit_slip) + $2`), `K_cap` steps down automatically (`K_taken = min(K_shadow, K_cap)`).
   - **Intraday kill (`_check_breach_and_kill`, `model_r_shadow.py#L454-L473`):** Flatten all positions if intraday equity `<= floor + Q95_1m_buffer * n_open_contracts` (rolling 60-session `Q95` 1-minute bar range x `$2/pt`).
   - **`EVALUATION_HALT` (`model_r_shadow.py#L324-L332`):** Halt all new entries if `cushion < VaR_hold` (unrecoverable under trailing floor); requires manual user reset (`--reset-session` / re-arm).
   - **Daily Loss Limit (`orderSweep.js#L273-L274`, `dllGate.js`):** External daily loss cap halts new entries for the session.

---

## 5. Placebos (`cv-029` / `cv-007`)

1. **Randomized-direction placebo (`cv-029`):** For every candidate passing `SHADOW -> Sim1` or `Sim1 -> Eval`, replay the exact entry timestamps, stop distances, and expiry horizons with randomized/flipped direction (`-side`) in `scripts/msm/fire_sim.py` on `LIVE` band (`200` draws). Real direction must beat the randomized-direction 95th percentile (prevents asymmetric stop/target drift from passing).
2. **Centered-return `EvaluationAccount` permutation (`cv-007`):** Day-block resample (`1,000` attempts) of each setup's zero-mean-centered returns inside `EvaluationAccount` to define the exact empirical `P_null(pass)` threshold for that setup's payoff skewness and variance.

---

## 6. Code Hooks (`file:line`, No Code Edited Here)

| Ladder Step | Code Hook (`file:line`) | Role |
|---|---|---|
| `SHADOW -> Sim1` eligibility | `server/services/setupEligibility.js#L119-L147` (`SIM_FORWARD_TEST`, `MARKET_MECHANICS_SIM1`, `MARKET_MECHANICS_SIM1_EXCLUDED`) | Controls Sim1 roster exemption (user `go` only) |
| `SHADOW -> Sim1` scoring | `scripts/fire_sim/simulate_fires.py#L129-L260` (`--bands R,S,LIVE`), `scripts/msm/fills.py#L29-L52`, `scripts/fire_sim/leaderboard.py#L1-L250` | Computes `LIVE` & `STRESS` `shrunk_mean`, `ci80`, `trade_sd` |
| Live roster gate | `scripts/calibrate_live_roster.mjs#L25-L127`, `server/services/setupEligibility.js#L115,150-183` | Keeps `MONITOR_ONLY_BET_CLASSES` shadowed; enforces roster for Eval/Real |
| `Sim1 -> Eval -> Real` switch | `server/services/setupEligibility.js#L133-L147` (`DTC_AUTO_REARM_SAFE`), `server/services/sierraChart/orderSweep.js#L266,333` | Drops Sim1 exemptions on non-sim profiles; enforces `quantity: 1` |
| Automatic step-down / halt | `server/services/sierraChart/orderEligibility.js#L63-L78`, `orderSweep.js#L273-L274`, `scripts/fire_sim/model_r_shadow.py#L274-L473` | Kill switch, `SETUP_STATUS`, `DLL`, `VAR_VETO`, `EVALUATION_HALT`, `_check_breach_and_kill` |

---

## 7. Next-Step Tree (`co-022`) & Retire Rule (`co-025`)

- **PASS at a tier:** Present the full `LIVE` + `STRESS` / broker scorecard and `EvaluationAccount` `P(pass)` vs `P_null(pass)` to the user for a single explicit `go` decision to promote to the next tier.
- **CONTINUE (thin or below trigger):** Keep accumulating counts only (`n < 20` or `days < 20`, or MDE `> 0.015 ADR20` with `LIVE` CI spanning 0 and point `> 0`); no rule edits.
- **FAIL (`SHADOW -> Sim1` or `Sim1 -> Eval`):** Keep/return setup to `SHADOW`.
  - If failed with realized MDE `<= 0.015 * ADR20`: record as **powered null #1** (`co-025`) and park with autopsy (family, `LIVE` vs `REALISTIC` lag gap, regime split). A **second** pre-registered powered null retires the setup (`co-025`, user revives only).
  - If failed with MDE `> 0.015 * ADR20`: uninformative/underpowered null — park (`co-022`) unless user approves continuing forward count accumulation.
- **Ledger discipline (`co-023`):** Log zero looks now; log one `CONFIRM` ledger look via `scripts/msm/log_look.mjs` and record a `RESEARCH_CLAIM` (`scripts/record_claim.mjs`) ONLY when a candidate's post-freeze outcomes are first read.

## Claude audit note (2026-11-22, at freeze)
Accepted as written: P(pass) is judged against P_null(pass) from the same EvaluationAccount on zero-mean-centred day-block resamples of the same setup (replaces the bare 50 % literal, hr-003).

## Amendment A1 (Claude, 2026-11-22 ~19:40 ET, before any post-freeze outcome exists)
Tier 4 item 1, third bullet (demote when VAR_VETO ev_non_positive / shrunk_mean <= 0) is made LOG-ONLY: it is computed nightly and reported as a "would demote" list, never enforced automatically. Reason: enforced, it would immediately pull most MARKET_MECHANICS_SIM1 types off Sim1 on their historical simulated posteriors, which is the full switch-off the user and Hydrogen J11 rejected the same evening (decision sim1_mm_exemption_narrow_20261122). The user decides on that list. Also made explicit: the automatic step-down applies only to MARKET_MECHANICS_SIM1-exempt types; the 12 SIM_FORWARD_TEST (A30*) streams are excluded (blind until their own read, per this document's A30 Continuity Rule); only Sim1 fills with fired_at >= 2026-11-23 count; re-promotion is never automatic. Built as Hydrogen job J16.

## Amendment A2 (Claude, 2026-11-22 ~20:00 ET, user go "get a move on it" after Hydrogen recommended cutting the list now)
Criterion (c) applied ONCE by the user's go: the 24 types listed by node scripts/sim1_stepdown.mjs --dry-run as would_demote_ev=true on 2026-11-22 were DEMOTED (scripts/sim1_demote_manual.mjs, reason recorded in performance_audit notes; sticky). Going forward criterion (c) stays log-only for NEW types (user decides each time). Re-promotion: node scripts/sim1_demote_manual.mjs --rearm TYPE --reason "..." (user go). A30 streams unaffected (the tool refuses them).

## Note: Interim Futility Scope (J25, 2026-11-23)
The pre-registered interim futility amendments added in `J25` apply **only** to the three forward shadow variant preregs (`docs/LATER_ENTRY_SHADOW_PREREG_20261122.md`, `docs/TRUN_EXIT_PREREG_20261122.md`, `docs/VACUUM_TIGHT_STOP_SHADOW_PREREG_20261122.md`). All `A30` / `SIM_FORWARD_TEST` continuity rules (`A30`, `A30b`, `A30c`, `A30d` — no mid-stream edits prior to each stream's `readAt`) and all Tier 4 automatic step-down / halt rules in this document are **unchanged**.
