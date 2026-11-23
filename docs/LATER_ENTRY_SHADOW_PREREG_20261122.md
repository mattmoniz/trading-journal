# Pre-registration: Forward-Only Later-Entry Shadow Variants — `AMT_TELL` (90 s) & `VACUUM_EXP` (60 s) vs Live Lag (2026-11-22)

Status: FROZEN at merge commit `ef7cfd6` (2026-11-22, audited by Claude; F_date = 2026-11-23); **ZERO post-freeze outcomes read prior to freeze**).
Register row: `docs/IMPROVEMENT_REGISTER_20261104.md` row `133`.
Ledger family (at read time only): `later_entry_shadow_confirm_20261123` (`kind = 'CONFIRM'`, `tests = 2`).

---

## 0. Prior-Look Origin & Confirmatory Status

- **Origin (`EXPLORE` Look `452`):** This test originates from `scripts/fire_sim/delay_sensitivity.py` (`family = 'fire_sim_delay_sensitivity_20261122'`, `kind = 'EXPLORE'`, `tests = 0`, `2026-07-09..2026-11-20`, report `scratch/hydrogen_queue_reports/J9.md`). Look 452 scanned 7 delay values (`15, 45, 60, 75, 90, 120 s` and `LIVE`) across `19` `MARKET_MECHANICS` families (`114+` post-hoc cells) and observed:
  - `AMT_TELL` (`n = 73`, `12` days): `LIVE` (`12.83 s`) `-$4.23` (`80% CI [-22.91, +18.64]`) vs `90 s` `+$16.01` (`80% CI [-5.76, +41.83]`).
  - `VACUUM_EXP` (`n = 144`, `9` days): `LIVE` (`11.63 s`) `+$3.18` (`80% CI [-6.11, +12.12]`) vs `60 s` `+$9.10` (`80% CI [+0.94, +17.05]`).
- **Why this prereg is required:** Because both delays (`90 s` and `60 s`) were spotted post hoc inside a multi-family, multi-delay scan, Look 452 is strictly hypothesis-generating. This prereg tests **only those two frozen variants forward-only (`>= 2026-11-23`)** as a **confirmatory (`CONFIRM`)** paired test.
- **Live order status (`AMT_TELL_LONG` paused):** `AMT_TELL_ORDERS.longOrdersPaused.enabled = true` (`server/services/amtTellOrders.js#L33-L36`, `addedDate: '2026-11-22'`). Both variants in this prereg are **SHADOW ONLY** — no live order behavior changes, and both `AMT_TELL` directions (`LONG` and `SHORT`) and `VACUUM_EXP` continue logging fires normally.

---

## 1. Hypothesis

On new fires on or after **`2026-11-23`**, delaying market entry while keeping identical stop and exit rules improves `1 MNQ` net dollars/fire relative to each setup's own measured live-submit lag (`scratch/fire_sim/live_lag.json`, `fills.live_band`):
- **`H1 (AMT_TELL 90 s)`:** Entering `AMT_TELL` (`LONG` and `SHORT` pooled) at `fired_at + 90.0 s` outperforms entering at its live lag (`12.83 s` from `live_lag.json`) under `TIMED_STOP_120M` (`scripts/msm/fire_sim.py#L308-L328`).
- **`H2 (VACUUM_EXP 60 s)`:** Entering `VACUUM_EXP` (`LONG` and `SHORT` pooled) at `fired_at + 60.0 s` outperforms entering at its live lag (`11.63 s` from `live_lag.json`) under `TIMED_VOLBAR_30` (`scripts/msm/fire_sim.py#L330-L346`).

---

## 2. MDE Printed First (`co-025`)

- **House retirement bar (`co-025`):** `0.015 * ADR20`.
  - Outcome-blind `NQ_minutes.parquet` (`2026-07-09..2026-11-20`): RTH-only `ADR20` median = `340.5 pt` (`0.015 * 340.5 = 5.1 pt = $10.2 / trade` on `1 MNQ`); full-session `ADR20` median = `512.4 pt` (`0.015 * 512.4 = 7.7 pt = $15.4 / trade`).
  - `AMT_TELL` (RTH-only) is benchmarked against RTH `0.015 * ADR20` (and full-session reported); `VACUUM_EXP` (RTH + Globex) is benchmarked against full-session `0.015 * ADR20`. Realized `0.015 * median(ADR20)` over the counted forward sessions will be computed at read time.
- **Pre-read paired MDE `[GUESS]`:** Because both arms are evaluated on the **exact same fire** (`t_dec + delay_variant` vs `t_dec + delay_live`), paired variance comes only from the `~48–77 s` entry-window price change and occasional stop/expiry flips:
  - `AMT_TELL` (`n >= 120`, `>= 25` days): paired `SE` `[GUESS]` `~ $2.5–$4.5 / fire` -> 80%-power Holm MDE `~ $7.6–$13.7 / fire` (`3.05 * SE` at Holm step 1, `alpha/2 = 0.025`).
  - `VACUUM_EXP` (`n >= 200`, `>= 25` days): paired `SE` `[GUESS]` `~ $1.5–$3.0 / fire` -> 80%-power Holm MDE `~ $4.6–$9.2 / fire`.

---

## 3. Population & Blind Rules (Outcome-Blind)

- **Window:** Strictly new fires with **`session_date >= '2026-11-23'`** (`0` overlap with Look 452, which ended `2026-11-20`). Sealed window `2025-05-17..2026-06-14` untouched; blind `SIM_FORWARD_TEST` streams, H60 watch P&L, and U1 untouched (`VACUUM_EXP` and `AMT_TELL` are not in `SIM_FORWARD_TEST`).
- **Arm 1 (`AMT_TELL`):** `setup_type IN ('AMT_TELL_LONG', 'AMT_TELL_SHORT')` (`RTH`, `sim_exit_model = 'TIMED_STOP_120M'`), passing clean filters (`is_cluster_primary == True`, `pass_real == True`, `create_lag_min <= 5` or null, valid geometry). Note: `AMT_TELL_LONG` fires are logged in `amt_tell_trades` / `active_setups` as shadow/skipped (`SKIPPED_LONG_OFF`) while `longOrdersPaused` is true; both `ACTIVE` and `SHADOW` clean rows enter the simulator equally (`origin_status IN ('ACTIVE', 'SHADOW')`).
- **Arm 2 (`VACUUM_EXP`):** `setup_type IN ('VACUUM_EXP_LONG', 'VACUUM_EXP_SHORT')` (`RTH + Globex`, `sim_exit_model = 'TIMED_VOLBAR_30'`), passing the same clean filters (`VACUUM_EXP_TURN_*` excluded if `sim_exit_model != 'TIMED_VOLBAR_30'` or separate prefix).
- **Counts only until read:** Only nightly fire counts and session counts may be inspected prior to the read; **zero outcome queries** until the read trigger is reached.

---

## 4. Simulation Protocol & Frozen Delays (`fire_sim`)

Both baseline and delayed variants are simulated identically on `store.py` NQ session ticks via `scripts/fire_sim/simulate_fires.py#L79-L87` (`simulate_fire_by_model`) and `scripts/msm/fills.py#L29-L37` (`live_band`):
- **Slippage / Fill parameters (`Band`, `fills.py#L13-L37`):** `1` tick RTH / `1` tick Globex slippage, `1` tick target/limit trade-through (`REALISTIC` friction), `1 MNQ = $2.00/pt - $2.00 RT commission`.
- **Baseline delays (frozen from `scratch/fire_sim/live_lag.json`, generated `2026-11-22`):**
  - `AMT_TELL`: `live_band(12.83)` (`n = 62`, `source = 'sidecar'`, `fallback = false`).
  - `VACUUM_EXP`: `live_band(11.63)` (`n = 128`, `source = 'sidecar'`, `fallback = false`).
  - *(Sensitivity only, non-gating: re-run baseline with `--as-of <read_date>` recomputed `live_lag.json` `p50` to verify sidecar latency did not shift materially.)*
- **Delayed variant delays (frozen):**
  - `AMT_TELL`: `Band('LATER_90', 90.0, 1, 1, 1)` (`fired_at + 90.0 s`).
  - `VACUUM_EXP`: `Band('LATER_60', 60.0, 1, 1, 1)` (`fired_at + 60.0 s`).
- **Same stop & exit rules:**
  - `AMT_TELL`: `simulate_timed_fire(..., min(t_close, t_dec + 7200.0), ..., stop_level, ...)` — exact same `stop_level` and `t_dec + 120 min` (capped at `16:00 ET`) expiry as baseline.
  - `VACUUM_EXP`: `simulate_volbar_timed_fire(..., vol_per_bar=500, hold_bars=30, stop_level, ...)` — exact same `stop_level` and `volbar_end_sec` (`30 x 500V` bars from `t_dec`) as baseline.
  - Note on early stops/unfilled at delayed entry: if `t_ent >= t_close`, `_resolve_entry` marks the delayed trade `UNFILLED` (`$0.0`, `fire_sim.py#L44-L45`). Both arms enter unconditionally at `t_dec + delay_s` inside `fire_sim` so simulator parity is exact.

---

## 5. Exact Metrics, Sample Size, Read Trigger & Statistical Tests

- **Primary metric (per arm):** Paired mean dollar difference per clean fire (`1 MNQ`, including `$0` for unfilled):
  $$\bar{\Delta}_k = \frac{1}{N_k} \sum_{i=1}^{N_k} \left(\text{dollars}_{i,\text{delayed}} - \text{dollars}_{i,\text{live\_baseline}}\right)$$
- **Secondary / co-reported diagnostics:** Absolute mean `dollars_delayed`, absolute mean `dollars_live_baseline`, fill rates, directional split (`AMT_TELL_LONG` vs `AMT_TELL_SHORT`; `VACUUM_EXP_LONG` vs `VACUUM_EXP_SHORT` and `RTH` vs `Globex`), `STRESS`-slip (`3` ticks RTH / `4` ticks Globex) sensitivity, and entry-price vs stop-avoidance decomposition (`hr-042`: how much of $\bar{\Delta}$ comes from better entry prices vs avoided stops on the same stop level).
- **Read trigger (single read, no interim outcome peeks):**
  - Wait until the first session **`>= 2027-01-08`** where **BOTH** `AMT_TELL` (`n >= 120` fires, `days >= 25` distinct sessions) **AND** `VACUUM_EXP` (`n >= 200` fires, `days >= 25` distinct sessions) are satisfied, OR **`60` clean trading sessions** from `2026-11-23` (~`2027-02-20`) provided each arm has `n >= 60` and `days >= 20`.
  - Outcome-blind reference cadence (`2026-07-09..2026-11-20`): `AMT_TELL` `73` fires / `12` active days (`~6.1/day`); `VACUUM_EXP` `144` fires / `9` active days (`~16.0/day`).
- **Bootstrap & Holm (`m = 2`):**
  - **1-day circular/day-block bootstrap (`B = 10,000`, seed `20261123`)** AND **5-day contiguous day-block bootstrap (`B = 10,000`, seed `20261124`)** on paired per-fire $\Delta_i$.
  - One-sided `p`-values ($H_1: \bar{\Delta} > 0$) adjusted across `{AMT_TELL_90s, VACUUM_EXP_60s}` via **Holm step-down at family-wise `alpha = 0.05`**.
- **Placebos (`cv-029` / `cv-007`):**
  1. **Randomized-direction / sign-flipped placebo (`cv-029`):** Simulate `dollars(-side, delay_variant) - dollars(-side, delay_live)` on the exact same fires (`200` day-random-sign draws). Real-direction $\bar{\Delta}$ must exceed the flipped-direction placebo mean `+ 2 SD` (rules out pure bid-ask bounce / directional-drift bias from waiting `60–90 s`).
  2. **Across-day label permutation (`cv-007`):** Permute `(delayed - baseline)` vs `0` sign-flips by day block (`2,000` draws) as secondary p-value check.

---

## 6. Pass / Fail / Continue Tree (`co-022`) & Retire Rule (`co-025`)

An arm **PASSES** iff ALL of the following hold:
1. Holm-adjusted one-sided 1-day block `p < 0.05` AND **both** 1-day and 5-day block 95% CI lower bounds of $\bar{\Delta}$ are `> $0`;
2. Chronological halves (`H1`, `H2`) both have $\bar{\Delta} > 0$;
3. Clears the randomized-direction placebo (`cv-029`) and holds positive sign under `STRESS` slippage;
4. **Tradeability gate:** Absolute mean `dollars_delayed` is **`> $0`** (net of `$2` RT commission).

**Decision Tree (`co-022`):**
- **PASS + absolute `mean_delayed > $0`:** Candidate for a **separate live-wiring Sim1 proposal** (user `go` required; for `AMT_TELL`, specifically require `AMT_TELL_LONG` `mean_90s > $0` before proposing to lift `amtTellOrders.js` `longOrdersPaused`; `SHORT` evaluated separately in the directional breakdown).
- **PASS on $\bar{\Delta} > 0$ BUT `mean_delayed <= $0` (less-bad loss):** Informative mechanism confirmation (later entry saves bleed), **keep orders paused / do not promote**; park with next step (e.g., pair with Model G / regime skip rather than trading a negative-EV setup).
- **FAIL (`p_holm >= 0.05` or CI spans 0):**
  - If realized Holm MDE `<= 0.015 * ADR20`: log as **powered null #1** (`co-025`; Look 452 was `EXPLORE`, so this confirmatory test is null #1) and park the delayed-entry variant for that setup; a second pre-registered powered null retires delayed entry for that setup (`co-025`, user revives only).
  - If realized MDE `> 0.015 * ADR20`: underpowered null — continue shadow count accumulation only if user requests an extended read, else park with MDE recorded.

## Claude audit note (2026-11-22, at freeze)
Accepted as written: baseline lags pinned to live_lag.json of 2026-11-22 (AMT_TELL 12.83 s, VACUUM_EXP 11.63 s); an --as-of recomputed lag is a non-gating sensitivity only.

## Amendment A1 (Claude, 2026-11-22 ~20:00 ET, before any post-freeze outcome exists)
Correction to section 3 Arm 1: the note "AMT_TELL_LONG fires are logged in active_setups as shadow / skipped while longOrdersPaused is true" is FALSE in the live code. A tell gets an active_setups row only when an order is placed (amtTellOrders.js considerEntries: a SKIP writes amt_tell_trades.order_state and never inserts; verified 2026-11-22: every AMT_TELL active_setups row since 2026-10-18 is origin_status ACTIVE, 49 LONG / 24 SHORT). With long orders paused, the Arm 1 population drawn from active_setups would silently become SHORT-only.
Amended Arm 1 population: every tell in amt_tell_trades for the order service's own bar_rule / book (AMT_TELL_ORDERS.barRule / .book) with session_date >= 2026-11-23 and an order_state meaning "would have been ordered by the current rules except the long pause": LINKED, LINKED_B, LINKED_C (direction and stop of the book actually ordered) and SKIPPED_LONG_OFF (the tell as fired, book A). Every other SKIPPED_* state is excluded, as before. Geometry from amt_tell_trades (entry_at, direction, stop_price; exit model TIMED_STOP_120M as fire_sim simulates it). Baseline and +90 s arms are unchanged. Long and short are reported separately as well as pooled. Arm 2 (VACUUM_EXP) is unchanged: both arms see the same ordered fires, so the comparison stays like-for-like; skipped vacuum events (taken but no active_setups row) are reported as a count only.
Implemented as Hydrogen job J15b before the first nightly run that sees a post-freeze tell.

---

## Amendment: interim futility (J25, 2026-11-23, pre-outcome)

Added before any post-freeze outcome exists (`scratch/fire_sim/forward_variants_counts.json` at `2026-11-23T06:16:20+00:00` confirms `0` fires across all arms; `watermark: null`).

1. **Interim look schedule (fixed fractions; paired difference ONLY):**
   Each arm is monitored independently on its own forward stream (`session_date >= '2026-11-23'`) at two fixed checkpoints of the planned sample, inspecting **ONLY** the paired per-fire dollar difference $\Delta_i = \text{dollars}_{i,\text{delayed}} - \text{dollars}_{i,\text{live\_baseline}}$ (zero directional splits, zero placebos, zero `STRESS` runs, and zero absolute arm means inspected at interim looks):
   - **Arm 1 (`AMT_TELL` `90 s` vs `12.83 s`, planned `n = 120`, `days >= 25`):**
     - **Look 1 ($t_1 = 1/3$):** first ended session where `n >= 40` paired fires AND `days >= 10` distinct active sessions.
     - **Look 2 ($t_2 = 2/3$):** first ended session where `n >= 80` paired fires AND `days >= 18` distinct active sessions.
   - **Arm 2 (`VACUUM_EXP` `60 s` vs `11.63 s`, planned `n = 200`, `days >= 25`):**
     - **Look 1 ($t_1 = 1/3$):** first ended session where `n >= 67` (`ceil(200/3)`) paired fires AND `days >= 10` distinct active sessions (the 10-day floor prevents a short high-frequency burst from triggering a premature 4-day bootstrap).
     - **Look 2 ($t_2 = 2/3$):** first ended session where `n >= 134` (`ceil(400/3)`) paired fires AND `days >= 20` distinct active sessions.
   - If one arm stops early for futility, that arm terminates immediately while the remaining arm continues to its own checkpoints / final read.

2. **Binding futility rule (Conditional Power `< 10%`):**
   At Look $k \in \{1, 2\}$, run the pre-registered 1-day day-block bootstrap (`B = 10,000`, seed `20261123`) on $\Delta_1, \dots, \Delta_{n_k}$ to obtain $\bar{\Delta}_k$, bootstrap standard error $\text{SE}_k$, and $Z_k = \bar{\Delta}_k / \text{SE}_k$ (if $\text{SE}_k = 0$ and $\bar{\Delta}_k \le 0$, set $Z_k = -\infty$). Using fixed information fractions $t_1 = 1/3, t_2 = 2/3$ and the final 95%-CI / Holm step-1 critical value $z_{\text{final}} = 1.960$ ($\alpha/2 = 0.025$), compute one-sided conditional power assuming the observed paired trend continues (Lan & Wittes 1988):
   $$\text{CP}_{\text{obs}}(Z_k, t_k) = \Phi\!\left(\frac{Z_k / \sqrt{t_k} - 1.960}{\sqrt{1 - t_k}}\right)$$
   - **Stop for futility iff $\text{CP}_{\text{obs}}(Z_k, t_k) < 0.10$**, which equals **$Z_1 < 0.527$** at Look 1 ($t_1 = 1/3$) and **$Z_2 < 0.996$** at Look 2 ($t_2 = 2/3$).
   - **Justification (why `CP_obs < 10%` rather than `UB_80 < 0.015 * ADR20`):** Both arms have tight paired SEs (`$1.5–$4.5/fire` expected at final read), well below the house `co-025` retirement bar (`$10.2` RTH / `$15.4` full-session), and their Section 6 pass gate is $\bar{\Delta} > \$0$ (`p_holm < 0.05` and 95% CI `> $0`). In Look 452 (`J9`), `VACUUM_EXP 60 s` outperformed `LIVE` by `+$5.92/fire` (`< $15.4`), so requiring `UB_80 < 0.015 * ADR20` would wrongly abort a real `+$5–$8/fire` paired improvement. `CP_obs < 10%` adapts directly to each arm's realized paired `SE_k` with zero static dollar cutoffs (`hr-003`).
   - **Why Type-I error cannot inflate:** Because there is no early-success stop, the futility-monitored rejection event is $R_{\text{futility}} = C_1 \cap C_2 \cap R_{\text{fixed}} \subseteq R_{\text{fixed}}$ (where $C_k$ is continuation at Look $k$). Under any null $H_0$, $P_{H_0}(R_{\text{futility}}) \le P_{H_0}(R_{\text{fixed}}) \le \alpha$. Futility-only stopping can only *reduce* false positives; Holm `m = 2` (retained at `m = 2` even if the other arm stopped early) and family-wise $\alpha = 0.05$ at the final read stay unchanged without $\alpha$-spending adjustment. References: Jennison & Turnbull (2000), *Group Sequential Methods with Applications to Clinical Trials*, Ch. 3 (§3.3) & Ch. 10; Lan & Wittes (1988), *Biometrics* 44(2):579–585; Proschan, Lan & Wittes (2006), *Statistical Monitoring of Clinical Trials*, §3.2.

3. **No early-success stop:**
   An interim look can never declare `PASS`. Even if $\text{CP}_{\text{obs}}$ is high, the arm continues to the Section 5 final read trigger (`>= 2027-01-08` and full sample/days, or 60-session cap), which remains the sole place a pass can be declared ($\alpha = 0.05$ unchanged).

4. **Monitor page disclosure (strictly blind):**
   Until an arm ends, the Monitor & Learning page (`SimForwardTestSection.jsx` / `quick-check.html` fed by `forward_variants_counts.json`) may display **only** blind counts (`fires`, `days`, `sessions`) and the categorical interim state per arm: `PENDING` (before Look 1), `CONTINUE` (passed Look $k$), or `STOPPED FOR FUTILITY at look k` (`k in {1, 2}`). **Never** display $\bar{\Delta}_k$, $Z_k$, $\text{CP}_{\text{obs}}$, CIs, `p`-values, or arm P&L on the Monitor page before the test ends.

5. **`co-025` bookkeeping on a futility stop:**
   When an arm stops at Look $k$, log one closing `CONFIRM` look (`scripts/msm/log_look.mjs`), record the claim (`recordClaim()`), and compute realized Holm 80%-power MDE = `3.05 * SE_k` against realized `0.015 * median(ADR20_forward_to_k) * $2/pt` (RTH `ADR20` for `AMT_TELL`; full-session `ADR20` for `VACUUM_EXP`):
   - If `3.05 * SE_k <= 0.015 * ADR20`: record as **one powered null (`co-025` count #1)** in `docs/IMPROVEMENT_REGISTER_20261104.md` with autopsy and reopen trigger (`co-022`).
   - Otherwise (`3.05 * SE_k > 0.015 * ADR20`): record as **"not shown, stopped early"** (does **not** increment the `co-025` powered-null counter; park with realized MDE and `co-022` salvage/next-step note).
