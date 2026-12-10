# Statistical Edge Model v3 — Pre-ES Code Review, DRY Round 2 Summary & HTF Prereg Critique

- **Date:** 2026-12-01 (~15:35 ET)
- **Scope:** Review-only audit prepared ahead of Opus xhigh review (6:00 PM ET reset). **Zero repo code edits. Zero ES outcomes/labels read. Zero server/Sierra/order touches.**
- **Preregs audited:**
  - `docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md` (row 237, FROZEN incl. sections 7 & 8)
  - `docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md` (row 238, DRAFT)
- **Files audited:** `scripts/stat_model/halt_calendar.py`, `labels_v2.py` (`--session ALL`), `features_htf.py`, `features_ticks.py`, `train_v3.py`, `train_v2.py`, `t5a_size.py`, `next_tests/t5_size.py`, `next_tests/v2_gateb_audit.py`, `v3_round2_probe.py`, `forward_model_v3.py`, `forward_shadow_v3.py`, `forward_shadow.py`, `forward_nightly.sh`, `scripts/msm/fire_sim.py` (`simulate_fire_anchored`), plus NQ synthetic outputs in `scratch/stat_model/v3/`.

---

## Part A — v3 Build Code & Leakage Audit

### Must-Fix / Actionable Bugs Before ES Look

#### 1. BLOCKER: `t5a_size.py` checks Round 1 `dry.json` instead of `dry_round2.json`
- **Where:** `scripts/stat_model/t5a_size.py:27-30`
- **Issue:** For `--root ES`, `t5a_size.py` reads only `scratch/stat_model/v3/dry.json` (`ACCEPT: false` from Round 1) and exits. By contrast, `train_v3.py:405-408` checks `dry_round2.json` first (`ACCEPT: true`).
- **Proposed patch:** Mirror `train_v3.py:405-406`:
  ```python
  dp = os.path.join(V3.OUT, 'dry_round2.json') if os.path.exists(os.path.join(V3.OUT, 'dry_round2.json')) else os.path.join(V3.OUT, 'dry.json')
  d = json.load(open(dp)) if os.path.exists(dp) else {}
  ```
- **Minor hygiene in same file (`t5a_size.py:37`):** Calls `V3.log_look(...)` which hardcodes `'script': 'scripts/stat_model/train_v3.py'` and `arm {STATE["arm"]}` in the look-ledger payload instead of `scripts/stat_model/t5a_size.py`.

#### 2. REAL FEATURE BUG: `features_htf.py:min_to_halt` ignores early closes on all 41 pre-2021-06-28 early-close sessions
- **Where:** `scripts/stat_model/features_htf.py:199-200`
- **Code:**
  ```python
  h1615 = np.array([HC.has_1615_halt(d) for d in td])
  nxt = np.where(h1615 & (m_rel < 16 * 60 + 15), 16 * 60 + 15, end_m)
  ```
- **Issue:** On any weekday prior to `2021-06-28` that was an early-close holiday or special session (13:00, 13:15, 2018-12-05 09:30, 2021-04-02 09:15), `h1615` is `True` and `m_rel < 975` is `True`, so `nxt` is forced to `16:15` instead of `min(16:15, end_m)`.
- **Verified impact (features only, no outcomes read):**
  - `NQ`: **325 events** across 41 pre-2021-06-28 early-close days; minimum `min_to_halt` on those days is `184.0` min (e.g. `2017-07-03` 13:15 close: at `12:51 ET`, `min_to_halt = 204.0` instead of `24.0`).
  - `ES`: **317 events** across 41 pre-2021-06-28 early-close days; minimum `min_to_halt` on those days is `180.0` min (e.g. `2016-11-25` 13:15 close: at `12:56 ET`, `min_to_halt = 199.0` instead of `19.0`).
- **Proposed patch:**
  ```python
  nxt = np.where(h1615 & (m_rel < 16 * 60 + 15), np.minimum(16 * 60 + 15, end_m), end_m)
  ```
- **Decision for Opus:** Only ~0.25% of events are affected (all pre-2021-06-28, mostly in burn-in training and 2020–2021 folds). Decide whether to patch + rebuild `features_htf_*.parquet` before the ES look (and whether a tiny 0.25% feature fix needs re-checking DRY Round 2 or is safe without re-running DRY).
- **Related note on `halt_calendar.py:61-70`:** `halt_calendar.py --write` derives `EARLY_CLOSE` from each session's realized last 1-minute bar (`g.m.iloc[-1]`). Verified on all 94 rows in both `halt_calendar_NQ.csv` and `halt_calendar_ES.csv`: all 93 historical early closes (`<= 2026-11-30`) are genuine holiday/special closes (`12:59`, `13:14`, `13:00`, `09:29`, `09:14`); only the incomplete current day `2026-12-01` (`02:44` NQ / `02:34` ES) is an odd partial-session time. In `forward_nightly.sh` (runs at `16:20 ET`, before the `17:00 ET` close), today's partial session will be tagged `EARLY_CLOSE`, which is harmless for `forward_shadow_v3.py` (only scores sessions `<= today - 1`, rebuilt the next day) unless a past session ever ended early due to an unscheduled Sierra feed outage. Also `end_m` in `features_htf.py:197` does not subtract `24*60` if an anomalous partial session ended `>= 18:00 ET`.

#### 3. BUG: `train_v3.py --rwcheck` crashes once `fire_rule.json` sets `"rule": "demean"`
- **Where:** `scripts/stat_model/train_v3.py:85, 313-314, 393-399`
- **Issue:** `main()` loads `fire_rule.json` (`STATE['rule'] = 'demean'`) before dispatching `--rwcheck`. Inside `rwcheck()`, `ms_threshold(Q, ...)` calls `demean_s(Q)`, which executes `STATE['pos'].reindex(Q.eid)` while `STATE['pos']` is still `None` (`AttributeError`).
- **Context:** `scratch/stat_model/v3/rwcheck.json` still contains the Round 1 (`ms_z`) run (`13:49 ET`). Claude's standalone `demean` random-walk check (`b2qr8l2en.output`) passed cleanly at `drift = 0.0` (all four scores within `±0.0004 R` and within `2 SE`) and under strong constant drift (`drift = 0.02`) showed `fade20 = -0.0025 ± 0.0008`, `mom20 = +0.0025 ± 0.0008`, `noise = +0.0004 ± 0.0005`, `trendfollow1d = -0.0009 ± 0.0006` (all `< 0.004 R`, though `fade20`/`mom20` are `~3.1 SE` from 0 under nonzero drift).
- **Proposed patch:** Set `STATE['pos'] = pd.Series(idx, index=eid)` inside `rwcheck()` (and include `trendfollow1d` if desired) so `--rwcheck` runs reproducibly under `demean`.

---

### Medium Findings & Forward-Shadow Parity Watchpoints

#### 4. `v2_gateb_audit.py:forward_pool` `MIN_N = 50` fallback triggers on ~9.5% of trades (overnight hours)
- **Where:** `scripts/stat_model/next_tests/v2_gateb_audit.py:44-46`
- **Observed data (event counts only, no outcomes read):**
  - Over test sessions (`2019-12-14..2026-11-30`), average events per 63 sessions are `< 50` in hours `00` (`37.4` NQ / `38.2` ES), `22` (`47.1` / `49.1`), and `23` (`35.9` / `38.9`), and hover near `50–56` in hours `01`, `18`, `19`.
  - On NQ DRY Round 2 `shuffle_s327`, **415 of 4,361 trades (`9.5%`)** triggered `n < 50`, concentrated in hours `00, 01, 18, 19, 20, 21, 22, 23`.
- **Behavior:** Lines 44–46 add `cs[e]` (ALL events in the entire history `0 .. k - 61`), which swamps the ~35–45 local forward events by ~10:1. Note this **does** match the literal text of prereg 7 A (*"if fewer than 50, add events more than 61 sessions before"*), so do NOT silently change it post-freeze without an explicit amendment — just be aware that ~10% of overnight trades effectively compare against a multi-year historical average rather than a local 63-session forward pool.

#### 5. `forward_shadow_v3.py` parity & operational gaps (before Dec 2 launch)
- **Missing `EID DRIFT` guard (`forward_shadow_v3.py:70-71`):** Unlike v2's `forward_shadow.py:89-90`, `forward_shadow_v3.py` maps `tk_hist.eid` onto `ev.decision_ts` without asserting that nightly-rebuilt `events_{root}.parquet` still preserves historical `eid -> decision_ts` alignment.
- **Missing `DATA WARNING` feed-health checks (`forward_shadow_v3.py` vs `forward_nightly.sh:52`):** `forward_nightly.sh:52` greps `forward_shadow_v3.py` output for `DATA WARNING`, but `forward_shadow_v3.py` only emits `DATA WARNING` for `low_label_cover`, never for stale VIX/COT/bar inputs (unlike v2's `forward_shadow.py:102`).
- **Two minor `demean_s` warm-up parity differences vs `train_v3.py`:**
  1. In `train_v2.run_folds:185`, `Q` is `te | warm` and **omits the 1-session embargo day `emb`**, so on `s0` (Dec 14 of each fold) `demean_s` sees a 1-day gap (`n = 0` → undemeaned on Dec 14), whereas `forward_shadow_v3.py:100` includes `emb` in `hist`.
  2. In `forward_shadow_v3.py:100`, `hist` starts at `i - 60` (`V.TRAIL_SESSIONS`), so the oldest day of `hist` (`i - 60`) has `n = 0` in `demean_s` on every scored session; pulling `i - 61` (one extra session solely as `demean_s` warm-up before computing `ms_threshold`) eliminates that edge discrepancy.
- **Nightly cron activation hook (`forward_nightly.sh:41, 49-51`):** As soon as `scratch/stat_model/v3/forward/model_NQ_*_long.txt` exists, `forward_nightly.sh` activates v3 nightly for **both** NQ and ES (auto-running `forward_model_v3.py --root ES` if missing). Do not save the NQ forward model before ready for both roots.
- **Minor `--arm raw_s` semantic note (`train_v3.py:172-177`):** With `fire_rule.json = "demean"`, running `--arm raw_s` still demeans `Q.s` first and then applies `RAW_THR` on the demeaned score (not undemeaned `s_raw`). Clarify if `--arm raw_s` is meant to compare against undemeaned `raw_s`.
- **Minor defensive hygiene (`train_v3.py:197, 203`):** Guard `sd[i] > 1e-12` in `ms_threshold` (avoids `0/0` or `thr = 0.0` if 30+ identical scores ever occurred). In `forward_shadow_v3.py:96`, join `tk` to `evd` by `eid` instead of positional `evd.decision_ts.to_numpy()` (currently safe because `features_ticks.session_features` returns all `evd.eid` in order even on missing tick files, verified in `features_ticks.py:35-52`).

---

### Verified Clean Checks
- **Causality (`features_htf.py`):** `roll_offsets` uses `j <= st.index[i - 1]` (40/40 NQ and 40/40 ES switches matched with `0` zeroed gaps); `htf_range_4h_rel` shifts the hourly 60-day median by 1; `bars_since_extreme` uses `<= i`; `adr20` is prior sessions only (`events.adr20_by_session`).
- **`bar_positions` timestamp alignment (`train_v3.py:76-79`):** Both `st.index` and `ev.bar_ts` are `datetime64[ms, UTC]`; exact match rate = **`1.000000`**, strictly monotone on both NQ (`3,587,619` bars) and ES (`3,594,904` bars).
- **All-hours labels & halt caps (`labels_v2.py` ALL mode, verified on NQ):** All 34 `17:00:00 ET` events have `0` rows in `labels_v2_NQ_all_w040h120.parquet`; `0 / 485,786` instant exits (`t_exit_us == t_entry_us`); `0 / 485,786` exits past `cap_us`.
- **Costs & units (`train_v3.py:112-126`):** `TICK = 0.25`, `COMMISSION_RT = $2.00` (MNQ rule `hr-005`), `STRESS` slip `0.75` RTH / `1.0` GBX, `REALISTIC` slip `0.25` RTH / `0.25` GBX, keyed to `rth_entry` and `rth_exit`.
- **`t5a_size.py` inputs & controls:** `0` NaNs and `0` non-positive values in `XSTRONG` (`rv_15`, `rv_60`, `range_sess_adr`, `vix`, `phase`) across both NQ (121,907) and ES (129,539); strict purge (`D.trade_date < emb & D.t_end_us < s_us`); both permutation selftests (`t5a_selftest_NQ.json`, `t5a_selftest_ES.json`) returned `PASS: false` (`p = 1.000`).
- **Walk-forward `ms_threshold` & `demean` consistency:** Strictly causal (`s[idx[lo[p_]:p_]]` and `z[lo_all[i]:i]` exclude `i`); `rv_60` deciles cut strictly on `trade_date < start` in both `train_v3.py` and `forward_model_v3.py`; both `train_v3.py` and `forward_shadow_v3.py` evaluate Gate A and firing on the same demeaned `s`.

---

## Part B — DRY Round 2 Diagnostics Summary (NQ Synthetic Only)

Source: `scratch/stat_model/v3/dry_round2.json` (`look 692`, completed `2026-12-01 14:56 ET`, rule = `demean`, **`ACCEPT: true`**).

| Batch | PASS (A & B) | Gate A Pass | Gate B Pass | Mean `ic_hour` (fresh) | Mean `gain_fwd` (fresh) | Mean `between_var` | Mean Trades |
|---|---:|---:|---:|---:|---:|---:|---:|
| `shuffle` (10) | **0 / 10** | 0 / 10 | 2 / 10 | -0.0013 (+0.0009) | -0.0003 (+0.0051) | 0.259 | 4,571 |
| `plant` +0.03 R `delta_15` (5) | **5 / 5** | 5 / 5 | 5 / 5 | +0.0479 (+0.0401) | +0.0232 (+0.0210) | 0.184 | 5,246 |
| `plant05` +0.05 R `delta_15` (5) | **5 / 5** | 5 / 5 | 5 / 5 | +0.1031 (+0.0914) | +0.0438 (+0.0421) | 0.120 | 5,427 |
| `slowplant` +0.03 R `htf_ret_5d` (5) | **0 / 5** | 0 / 5 | 0 / 5 | +0.0057 (+0.0014) | +0.0051 (+0.0018) | 0.283 | 4,511 |

- **Fire share by ET hour (shuffles vs plants):** RTH (`09–15 ET`) accounts for `51.6%` of shuffle fires vs `49.7%` of plant fires (`09 ET`: `16.18%` vs `13.05%`; `10 ET`: `9.23%` vs `10.09%`; `08 ET`: `6.54%` vs `6.10%`; `16 ET`: `2.37%` vs `2.49%`). Balanced across sessions; no single-hour collapse.
- **Calibration watchpoint (`NQ_dry_r2_shuffle_s327`):** One null shuffle (`s327`) had `p_gateB = 0.0008` (`gain_fwd = +0.0290`, `p_gateA = 0.0810`, so rejected by Gate A), and `s333` had `p_gateB = 0.0873` (`gain_fwd = +0.0118`). Across all 10 null shuffles, empirical `gain_fwd` mean is `-0.0003 R` with SD `0.0130 R` (`SE = 0.0041`), whereas `block_p`'s internal 5-day block bootstrap SE is `~0.0085 R` — mild under-dispersion of Gate B's bootstrap p-value (likely because 5-day block resampling of `R_STRESS - R_random_fwd` ignores cross-block variance from the shared 63-session forward pool). The conjunction Gate A (`p < 0.05`) + Gate B (`p < 0.10`) remained well-calibrated (`0/10` shuffles, `5/5` plants).

---

## Part C — Sceptical Quant Critique of HTF Direction Draft Prereg (Row 238)

Target doc: `docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md` (DRAFT — requires user OK + Opus xhigh critique before any build or run).

### Must-Fixes (MF)

1. **MF1 — Positive equity drift breaks Gate B without an Always-Long (+1) baseline:**
   - NQ and ES have strong positive drift over 2019–2026 (`htf_ret_20d` mean `+0.77` ADR20 on NQ, `+0.64` on ES).
   - Section 4 baselines are `(a) sign(htf_ret_20d)`, `(b) -sign(htf_ret_5d)`, `(c) zero`; Gate B tests beating `(a)` and `(b)` on `sign(pred) * y`.
   - A LightGBM regressor trained on raw next-day return naturally learns the positive intercept `E[y] > 0` and can predict `> 0` almost every day. An always-long (+1) strategy trivially crushes `(b)` (which shorts after every 5-day rally, fighting drift) and can beat `(a)` whenever 20-day momentum turns short on brief pullbacks.
   - **Fix:** Add **`(d) ALWAYS LONG (+1)`** as a mandatory Gate B baseline (and/or test demeaned/excess directional skill), and report `% long` vs `% short` predictions so a 95%-long model cannot masquerade as a two-sided reversal/lean detector.

2. **MF2 — Severe 5.75× target overlap + over-parameterized LightGBM (`v2` 400 trees / 15 leaves on ~750 days):**
   - Adjacent 240-min blocks share **83% of the same 1,380-min next-day target** (~5.75 blocks/day). Three years of burn-in training has only **~750 independent daily outcomes**, not 4,300 independent samples.
   - Reusing `train_v2.LGB` (`400` trees, `num_leaves=15`, `min_child_samples=300`, `subsample=0.7`) without uniqueness weights is severely mismatched:
     - `min_child_samples=300` is only ~52 trading days per leaf; 400 boosting rounds on ~750 days of slow, near-day-constant features will overfit regime noise.
     - `subsample=0.7` samples *individual 4h blocks*, not *days*, so each tree still sees `1 - 0.3^5.75 ≈ 99.9%` of training days — defeating bagging.
   - **Fix:** Apply uniqueness weights (`~1 / 5.75` or exact overlap weights), group-subsample by trading day (or train on 1 non-overlapping decision/day per fold or heavily regularized shallow trees, e.g. `num_leaves <= 7`, fewer trees, stronger L2/min_child_samples), and include a simple regularized linear/ridge baseline alongside LightGBM.

3. **MF3 — `bar_index % 240` grid is fragile to missing bars and early closes:**
   - Counting every 240 traded minutes from the very first bar of 2016-10 means every early close (e.g., 13:15 ET) or any single missing 1-minute bar permanently phase-shifts ALL subsequent block timestamps.
   - In live/forward shadowing, any historical bar backfill or 1-minute data gap shifts future decision times and breaks walk-forward/forward parity.
   - **Fix:** Specify a deterministic market-time anchor/grid rule that survives missing bars (or resets cleanly at a market boundary such as the weekly Sunday 18:00 ET reopen) and verify minimum cell counts per ET hour for Gate A.

4. **MF4 — DRY power, asymmetric plants, missing shuffle block length, and missing RW check:**
   - **Power at `+0.05 ADR20`:** Next-day move SD is `~0.75–0.85 ADR20`, so the daily SE over `~1,750` test days is `~0.019 ADR20`. A `+0.05 ADR20` planted lean is only `~2.6σ` for an *oracle* before LightGBM estimation noise and before paired baseline subtraction — high risk of an underpowered DRY unless checked first.
   - **Asymmetric plant vs baselines:** Planting `+0.05 ADR20` on `+sign(htf_ret_5d)` directly hurts baseline `(b)` (`-sign(htf_ret_5d)`, creating an artificial `+0.10` spread vs `(b)`) while partially helping baseline `(a)` (`+sign(htf_ret_20d)`). Use a plant orthogonal to `(a)`/`(b)` (or test both signs / report power against each baseline separately).
   - **Shuffle block length unspecified:** Section 5 says *"10 day-block label shuffles"* without naming the block length. Must use **20-day blocks** (matching the 20-day bootstrap) to preserve multi-day autocorrelation; 1-day or 5-day shuffles underestimate null variance.
   - **Add a synthetic random-walk check (like v3's 7 A):** Verify Gate A (ET-hour cells) and Gate B have zero bias on both zero-drift and positive-drift random walks before running the DRY.

5. **MF5 — Feature rebuild & causality on the 240-min grid:**
   - `d_week_open`, `d_month_open`, `d_pw_high`, `d_pw_low`, `adr_regime`, VIX, and COT currently exist only on CUSUM-event timestamps (`features_bars_*_v2.parquet`), not a 240-min grid. Must explicitly compute them causally on the 240-min grid from `stitched_1m`, verify COT Friday `15:30 ET` release causality (never leaking into earlier Friday 4h blocks), assert target normalization uses `adr20` at decision time `i` (never `i + 1380`), and assert all `roll_offsets` are non-None.

### Should-Fixes (S)

- **S1 — Always-in `sign(pred)` vs selective conviction:** `sign(pred)` forces a directional bet on every single day, even when `pred ≈ 0` (noise). Consider evaluating a top-X% `|pred|` conviction filter (matching the user's *"sometimes it's easy to say from a higher time frame"*) or magnitude-weighted daily return, frozen before the DRY.
- **S2 — Explicit purge timestamp check:** Specify `target_end_ts < fold_start_open_ts` in UTC (matching `train_v2`/`t5a_size`), not only `trade_date < emb`, since a 1,380-min target from a session before `emb` can cross into `emb`.
- **S3 — Lock down reporting vs gating & forward criteria:** Explicitly state that the 4-hour target is reported-only (never gates), state the look-ledger `tests` count (`EXPLORE`), and pre-specify forward-shadow kill and 2-year read rules (like v3's 7 F).
- **S4 — Concrete tradable translation:** Specify exact entry/exit convention, stress/realistic slippage + `$2.00` MNQ round-trip commission, and overnight/halt/roll handling for the *"one position per day"* dollar translation.
