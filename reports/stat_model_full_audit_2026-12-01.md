# Statistical Edge Model (Nov 30 – Dec 1) — Full End-to-End Code, Data & Methodology Audit

- **Date:** 2026-12-01 (~15:46 ET)
- **Scope:** Full review-only audit of the entire Statistical Edge Model pipeline built across `2026-11-30` and `2026-12-01` (ingest, roll, events, bar/tick/HTF/COT/calendar features, v1, v2, v2 forward shadow, T1–T8 next tests, v3 all-hours build, DRY Round 2, and HTF Direction draft).
- **Guardrails honored:** **Zero repo code edits. Zero unread v3 ES outcomes/labels touched. Zero server/Sierra/order touches.**
- **Companion v3-specific report:** `reports/v3_pre_es_review_2026-12-01.md`

---

## 1. Bugs & Data Defects Found Across the Entire Pipeline (Ordered by Severity)

### A. Hard Blocker Before v3 ES Look
1. **`scripts/stat_model/t5a_size.py:27-30` — checks Round 1 `dry.json` instead of `dry_round2.json`**
   - `t5a_size.py --root ES` reads `scratch/stat_model/v3/dry.json` (`ACCEPT: false`) and exits, instead of checking `dry_round2.json` (`ACCEPT: true`) first like `train_v3.py:405-408`.
   - Minor hygiene (`t5a_size.py:37`): logs `'script': 'scripts/stat_model/train_v3.py'` instead of `t5a_size.py`.

### B. Real Feature / Causality Bugs Missed by Prior Opus Reviews
2. **`scripts/stat_model/features_bars.py:148-150` — Roll-day corruption in `gap_adr` and `open_vs_prior_value` (Opus M5 missed these two!)**
   - Lines `132-134` mask `d_pd_rth_*` on roll days using `same_pd = (L.pd_rth_contract == st.contract)`, but `gap_adr` (`(rth_open - pd_rth_close) / adr20`) and `open_vs_prior_value` (`rth_open` vs `pd_vah`/`pd_val`) were **not masked by `same_pd`**.
   - **Verified impact:**
     - `NQ`: On roll days (`n = 1,168` events), `p95 |gap_adr|` jumps **2.4×** (`2.29` vs `0.97` on non-roll days), and `open_vs_prior_value` is skewed `+1.0` on **68.6%** (`801 / 1,168`) vs `-1.0` on **13.9%** (`162`) because contango shifts the new contract above the old contract's VAH.
     - `ES`: On roll days (`n = 1,101` events), `p95 |gap_adr|` jumps **2.0×** (`2.32` vs `1.14`), and `open_vs_prior_value` is `+1.0` on **65.9%** (`726 / 1,101`) vs `-1.0` on **13.4%** (`147`).
   - **Scope:** Did not affect v2 Globex (these columns are `NaN` in Globex), **but DOES affect v1 RTH, T8, and v3 all-hours** (which includes both columns in its 149 frozen features).
   - **Proposed fix:** Gate both `gap_adr` and `open_vs_prior_value` with `.where(same_pd)` / `~same_pd -> NaN`.

3. **`scripts/stat_model/features_bars.py:157` — `vwap_sess_slope_15` crosses session opens and contract rolls**
   - `f['vwap_sess_slope_15'] = (w - w.shift(15)) / a` has no same-session or same-contract guard.
   - **Verified impact:** For `msess >= 15`, `max |vwap_sess_slope_15|` is `0.56` (NQ) / `0.76` (ES); during the first 15 minutes of a session (`msess < 15`, `588` NQ / `700` ES events), it spikes up to **`2.39`** (NQ) / **`2.56`** (ES) by subtracting the previous session's (and on roll days, previous contract's) VWAP.
   - **Scope:** Affects **v1, v2, T1–T8, and v3**.
   - **Proposed fix:** Mask with `st.trade_date.eq(st.trade_date.shift(15)) & st.contract.eq(st.contract.shift(15))`.

4. **`scripts/stat_model/features_htf.py:199-200` — `min_to_halt` ignores early closes on all 41 pre-`2021-06-28` early-close days**
   - `nxt = np.where(h1615 & (m_rel < 16 * 60 + 15), 16 * 60 + 15, end_m)` overrides `end_m` (`13:00` / `13:15` / `09:30` / `09:15`) with `16:15`.
   - **Verified impact:** **325 NQ** and **317 ES** events (~0.25% of dataset), e.g. `2017-07-03` (13:15 close) reports `204.0` min at `12:51 ET` instead of `24.0` min.
   - **Proposed fix:** `np.minimum(16 * 60 + 15, end_m)`.

5. **`scripts/stat_model/fetch_cot.py:30` — Missed the Feb–Mar 2023 ION Markets cyberattack COT delay**
   - `SHUTDOWNS` handles the 2018-12 and 2025-10 government shutdowns, but CFTC also suspended COT releases from `2023-02-03` through `2023-02-24` (gradual catch-up through mid-March 2023) following the ION Markets ransomware attack.
   - **Verified impact:** `cot_tff_2016_2026.parquet` marks `as_of_date = 2023-01-31` through `2023-02-21` as available on normal `as_of + 7d` (`2023-02-07` through `2023-02-28`), ~2–3 weeks before actual publication. Small window (~4 weeks out of 7 test years), worth noting because T7 showed COT is one of v2's top 3 feature groups.

6. **`scripts/stat_model/train_v3.py:85, 313-314, 393-399` — `--rwcheck` crashes under `fire_rule.json = "demean"`**
   - `main()` loads `STATE['rule'] = 'demean'` before calling `rwcheck()`, which calls `ms_threshold` → `demean_s` while `STATE['pos']` is `None` (`AttributeError`).

### C. Subtle Boundary, Operational & Parity Gaps
7. **`scripts/stat_model/events.py:55-57` — Session boundary uses `bar_ts` instead of `decision_ts`**
   - Bar `09:29` (`decision_ts = 09:30:00 ET`, entering `09:30:15–09:31:30 ET` inside RTH) is tagged **`GLOBEX`** (`143` NQ / `167` ES events entered v2 Globex and paid Globex slippage).
   - Bar `15:59` (`decision_ts = 16:00:00 ET`, entering post-RTH) is tagged **`RTH`** (`393` NQ / `591` ES events).

8. **`scripts/stat_model/roll.py:69-71` + `events.py:49` — `thin_front` uses same-day EOD volume**
   - Drops `71` NQ / `72` ES sessions whose full-day volume `< 0.25 * prior_20d_median` (mostly holiday early closes, plus today's partial `2026-12-01`).
   - Historically a mild ex-post filter on holidays; operationally, a slow session temporarily flagged `thin_front` during the `16:20 ET` nightly run could be omitted today and re-inserted tomorrow once 16:20–17:00 volume arrives (shifting future `eid`s).

9. **`scripts/stat_model/forward_shadow_v3.py` vs `forward_shadow.py` & `forward_nightly.sh`**
   - Missing v2's `EID DRIFT` assertion (`forward_shadow_v3.py:70-71`) and `data_health()` / stale-feed `DATA WARNING` checks (even though `forward_nightly.sh:52` greps for `DATA WARNING`).
   - Minor `demean_s` boundary mismatch: `train_v2.run_folds:185` omits the 1-session embargo day `emb` from `Q` (leaving Dec 14 undemeaned in walk-forward), while `forward_shadow_v3.py:100` includes `emb` and starts `hist` at `i - 60` (leaving day `i - 60` undemeaned; `i - 61` fixes this).
   - `forward_nightly.sh:41, 49-51` auto-activates both NQ and ES v3 shadows as soon as `v3/forward/model_NQ_*_long.txt` exists.

10. **`scripts/stat_model/next_tests/v2_gateb_audit.py:44-46` — `forward_pool` `MIN_N = 50` fallback**
    - Overnight hours `00, 22, 23` average `< 50` events per 63 sessions (`01, 18, 19` dip below 50 in quiet regimes), triggering fallback on **`9.5%` (415 / 4,361)** of trades in `shuffle_s327` and pulling full history `0..k-61`. Matches literal prereg 7 A wording; noted for awareness.

11. **`scratch/stat_model/next_tests/family.json` is stale**
    - Written `Dec 1 09:41` (`1` min before `t3_wide_ES.json` finished at `09:42`), so it still marks `T3` as `present: false`. Does not change the Holm verdict (`T3` `p = 0.96`, `T7` `p = 1.0`; `T5` remains the sole Holm reject).

---

## 2. Deep Verification of the T5 "Big Winner" (`12.1%` ES / `10.5%` NQ MSE, `z = 8.4` / `10.8`)

- **Causality & negative control — VERIFIED CLEAN:**
  - `t5_size.py` `minute_grid`, `ref_median` (`shift(1)`), `back_n` (`shift(1)`), and walk-forward purge (`D.trade_date < emb & D.t_end_us < s_us`) have **zero lookahead**.
  - `t5_selftest_ES.json` (permuted target): `rel_mse = -0.69%`, `z = -5.50`, `p = 1.000` (completely clean).
  - Positive across **all 7 ES folds** (`+4.4%` to `+19.0%`) and **6 of 7 NQ folds** (`2020` was `-7.8%` on NQ vs `+4.4%` on ES, consistent with tree leaf-clipping during the March 2020 volatility spike vs linear OLS extrapolation).
  - **Outside `08:00–09:59 ET` (`n = 25,647` NQ events across 14 overnight hours):** LightGBM STILL achieves **`+5.77%` relative MSE reduction** (`13 of 14` hours positive: `+5.7%` Asia, `+8.5%` London, `+6.7%` Europe). **The move-size edge is genuinely real.**

- **Important Methodology Caveat (Why the Headline Gain Jumps to `10.5%–12.1%`):**
  - Over half of the headline MSE gain is concentrated in **`08:00–09:30 ET`** (`+32.8%` at 08 ET, `+28.5%` at 09 ET; `+40.9%` on non-release `08:30–08:44`!).
  - **Cause:** `XSTRONG` fits **one single global linear OLS** across all of Globex (`18:00–09:30`). When the 120-minute forward window starts absorbing the `09:30 ET` RTH open, `XSTRONG` exhibits severe phase-boundary bias:
    - `08:00–08:14` (phase 2): `mean(y) = -0.695` vs `mean(base) = -0.824` (`-0.129` under-prediction)
    - `08:15–08:29` (phase 2): `mean(y) = -0.618` vs `mean(base) = -0.781` (`-0.163` under-prediction)
    - `08:30–08:44` (phase 3): `mean(y) = -0.558` vs `mean(base) = -0.454` (`+0.104` over-prediction)
  - **Implication for `T5A` (all-hours):** Pooling Globex + RTH into one global linear `XSTRONG` OLS will amplify this same nonlinearity/interaction advantage. To distinguish *"nonlinearity in the 8 baseline inputs"* from *"new alpha from the 149 features"*, report a diagnostic arm comparing LightGBM on all 149 features against **LightGBM on the 8 `XSTRONG` inputs alone**.

---

## 3. Verified Clean Components (No Issues Found)

- **`ingest_scid.py`:** Proper 40-byte SCID parsing, price-scale plausibility guard, UTC start-minute stamping (minor negligible note: `orphan_last` across 5M-record chunk boundary).
- **`features_bars.py` (all other families):** `f_vix_daily` (causal `shift(1)` + Opus MF-B `late` fix; 1-day stale on US cash holidays, conservative), `f_calendar` (complete `12` CPI / `12` NFP / `8+` FOMC every year 2016–2027; 2025's `11` CPI / `11` NFP reflects the real Oct–Nov 2025 shutdown disruption; `FOMC_UNSCHED` excluded from `min_to_fomc`), `f_shape` (block-level `cv-118` clean), `f_levels` (`rth_open`, `ib_high/low`, `on_high/low`, `pw_high/low` all strictly causal), `vx_term_structure` (public `vx_expiry` schedule, strictly causal).
- **`features_ticks.py`:** Strictly `< decision_ts` (`searchsorted(..., 'left')`) for ticks, 500-contract bars, and minute extremes; preserves `evd.eid` order even on missing tick files.
- **`labels_v2.py` ALL mode & `features_htf.py` causality:** `40/40` roll offsets matched on both NQ & ES (`0` zeroed gaps); `bar_positions` `1.000000` exact timestamp match; `0` hour-17 labels, `0` instant exits, `0` exits past `cap_us`; `$2.00` MNQ RT commission (`hr-005`) and RTH/GBX entry/exit slippage verified.
- **`T1`, `T2`, `T3`, `T4`, `T7`, `T8` scripts & `common.py`:** Clean block-bootstrap math, strict `eid`/`decision_ts` alignment assertions (`slice_table`, `T2` parity gates, `T7` SHAP additivity `< 1e-6`), honest negative controls (`T8` DRY and `v3` DRY Round 1 properly blocked ES looks).
- **v2 Live Forward Shadow (`forward_shadow.py`):** Replay parity clean (`57` sessions, `97` trades), `data_health()` active — **action item:** add `NQH27`, `ESH27`, `VXG27` in Sierra before the roll.
- **v3 DRY Round 2 (`dry_round2.json`, finished `14:56 ET`) & HTF Direction Draft (`row 238`):** Full details in `reports/v3_pre_es_review_2026-12-01.md` (DRY R2 `ACCEPT: true`: `0/10` shuffles, `5/5` `+0.03 R` plants, `5/5` `+0.05 R` plants, `0/5` slow plants; HTF draft has 5 must-fixes before build).
