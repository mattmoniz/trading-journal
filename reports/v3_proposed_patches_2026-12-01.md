# Proposed Patches & 6:00 PM ET Checklist — Statistical Edge Model v3

- **Date:** 2026-12-01 (~16:02 ET)
- **Status:** REVIEW ONLY — **none of these patches have been applied to repo files**. Verified against current files on disk for Opus xhigh to review and apply before spending the one ES v3 look.
- **Why Priority 1 patches matter BEFORE the ES look (measured on NQ in `scratch/v3_review_20261201/nq_t5a_and_bug_impact.py`):**
  - `gap_adr` is the **#1 feature by gain** in both `v3 full` (`252.5`) and `v3 no_htf` (`287.3`); `cot_es_lev_chg` is **#3** (`181.7`); `min_to_halt` is **#2** (`261.3`) in `rolling_only`.
  - Fixing these bugs in memory on NQ changed `s_corr` to `0.958` (`trade_jaccard = 0.4008`) and improved **every** NQ metric (`ic_hour +0.0113 -> +0.0146`, `pA 0.1166 -> 0.0654`, `gain_fwd +0.0163 -> +0.0188`, `pB 0.0367 -> 0.0238`, `gain_fresh +0.0171 -> +0.0259`, `REALISTIC +0.0022 -> +0.0078`).

---

## Priority 1 — Apply Before Spending the ES v3 / T5A Look

### Patch 1: `scripts/stat_model/t5a_size.py` (Hard blocker: check `dry_round2.json` + log correct script name)
```diff
--- a/scripts/stat_model/t5a_size.py
+++ b/scripts/stat_model/t5a_size.py
@@ -25,8 +25,9 @@ def main():
     ap = argparse.ArgumentParser(); ap.add_argument('--root', required=True, choices=['ES', 'NQ'])
     ap.add_argument('--selftest', type=int, default=None); a = ap.parse_args()
     if a.root == 'ES' and a.selftest is None:
-        d = json.load(open(os.path.join(V3.OUT, 'dry.json'))) if os.path.exists(os.path.join(V3.OUT, 'dry.json')) else {}
+        dp = os.path.join(V3.OUT, 'dry_round2.json') if os.path.exists(os.path.join(V3.OUT, 'dry_round2.json')) else os.path.join(V3.OUT, 'dry.json')
+        d = json.load(open(dp)) if os.path.exists(dp) else {}
         if not d.get('ACCEPT') or not os.path.exists(os.path.join(V3.OUT, 't5a_selftest_ES.json')):
             sys.exit('T5A ES runs with the v3 ES look only: needs an ACCEPTED v3 DRY and the ES permutation selftest first')
     ev, F = V3.load(a.root)
@@ -34,7 +35,7 @@ def main():
         sys.exit('v3 columns differ from the frozen list')
     look = None
     if a.selftest is None:
-        look = V3.log_look(a.root, 'T5A size forecast (next-120-min range / ADR20) vs strong baseline', 1 if a.root == 'ES' else 0)
+        look = V3.log_look(a.root, 'T5A size forecast (next-120-min range / ADR20) vs strong baseline', 1 if a.root == 'ES' else 0, script='scripts/stat_model/t5a_size.py')
     Y = T5.build_targets(a.root, ev)
```
*(With corresponding optional `script='scripts/stat_model/train_v3.py'` parameter on `V3.log_look` in `train_v3.py:255`.)*

### Patch 2: `scripts/stat_model/features_bars.py` (Mask roll gaps on `gap_adr`, `open_vs_prior_value`, `vwap_sess_slope_15` + 2023 ION COT delay)
```diff
--- a/scripts/stat_model/features_bars.py
+++ b/scripts/stat_model/features_bars.py
@@ -145,16 +145,17 @@ def f_levels(st):
     f['on_range_adr'] = ((on_hi - on_lo) / a).where(~on)
     f['d_sess_high'] = (c - g['high'].cummax()) / a
     f['d_sess_low'] = (c - g['low'].cummin()) / a
-    f['gap_adr'] = ((L.rth_open - L.pd_rth_close) / a).where(st.rth)
+    f['gap_adr'] = ((L.rth_open - L.pd_rth_close) / a).where(st.rth & same_pd)
     f['open_vs_prior_value'] = np.select([L.rth_open > L.pd_vah, L.rth_open < L.pd_val], [1.0, -1.0], 0.0)
-    f.loc[~st.rth, 'open_vs_prior_value'] = np.nan
+    f.loc[~(st.rth & same_pd), 'open_vs_prior_value'] = np.nan
     f['d_rth_open'] = ((c - L.rth_open) / a).where(st.rth)
     sess_open = g['open'].transform('first')
     f['d_sess_open'] = (c - sess_open) / a
     w, sd = vwap(st, st.trade_date.ne(st.trade_date.shift()))
     f['d_vwap_sess'] = (c - w) / a
     f['z_vwap_sess'] = (c - w) / (sd + EPS)
-    f['vwap_sess_slope_15'] = (w - w.shift(15)) / a
+    same_s15 = st.trade_date.eq(st.trade_date.shift(15)) & st.contract.eq(st.contract.shift(15))
+    f['vwap_sess_slope_15'] = ((w - w.shift(15)) / a).where(same_s15)
     rth_start = st.rth & ~st.rth.shift(fill_value=False)
     wr, sdr = vwap(st, rth_start | (st.trade_date.ne(st.trade_date.shift())))
```
And in `f_cot` (`features_bars.py:387`):
```diff
@@ -384,7 +385,8 @@ def f_cot(ev):
         for k in ('lev', 'lev_pct', 'am_pct', 'dl_pct', 'lev_chg'):
             out[f'cot_{tag}_{k}'] = m[k].to_numpy()
     d = ev.trade_date.reset_index(drop=True)
-    shut = ((d >= '2018-12-22') & (d <= '2019-03-22')) | ((d >= '2025-10-01') & (d <= '2026-01-13'))   # S1: shutdown + 8 weeks, catch-up dates not fetched
+    # S1: shutdowns + 8 weeks, plus Feb-Mar 2023 ION Markets ransomware COT delay (2023-01-31..2023-03-24)
+    shut = ((d >= '2018-12-22') & (d <= '2019-03-22')) | ((d >= '2023-01-31') & (d <= '2023-03-24')) | ((d >= '2025-10-01') & (d <= '2026-01-13'))
     out.loc[shut.to_numpy(), :] = np.nan
     return out
```

### Patch 3: `scripts/stat_model/fetch_cot.py` (Add 2023 ION Markets cyberattack delay window)
```diff
--- a/scripts/stat_model/fetch_cot.py
+++ b/scripts/stat_model/fetch_cot.py
@@ -27,7 +27,7 @@ SM = os.path.join(ROOT, 'scratch', 'stat_model')
 OUT = os.path.join(SM, 'cot_tff_2016_2026.parquet')
 URL = 'https://www.cftc.gov/files/dea/history/fut_fin_txt_{y}.zip'
 SERIES = {'20974+': 'NQ_CONSOL', '209742': 'NQ_EMINI', '209747': 'NQ_MICRO', '13874+': 'ES_CONSOL', '13874A': 'ES_EMINI', '13874U': 'ES_MICRO', '1170E1': 'VX'}
-SHUTDOWNS = [('2018-12-22', '2019-01-25'), ('2025-10-01', '2025-11-12')]
+SHUTDOWNS = [('2018-12-22', '2019-01-25'), ('2023-01-31', '2023-02-24'), ('2025-10-01', '2025-11-12')]
 API = 'https://publicreporting.cftc.gov/resource/gpe5-46if.json'
```

### Patch 4: `scripts/stat_model/features_htf.py` (`min_to_halt` on pre-`2021-06-28` early-close days)
```diff
--- a/scripts/stat_model/features_htf.py
+++ b/scripts/stat_model/features_htf.py
@@ -197,7 +197,8 @@ def min_to_halt(ev, root):
     end_m = np.array([int(x[:2]) * 60 + int(x[3:]) + 1 for x in e])            # last bar start + 1 min
     m_rel = np.where(m >= 18 * 60, m - 24 * 60, m)                                 # evening minutes belong to the next trade date
     h1615 = np.array([HC.has_1615_halt(d) for d in td])
-    nxt = np.where(h1615 & (m_rel < 16 * 60 + 15), 16 * 60 + 15, end_m)
+    end_rel = np.where(end_m >= 18 * 60, end_m - 24 * 60, end_m)
+    nxt = np.where(h1615 & (m_rel < 16 * 60 + 15), np.minimum(16 * 60 + 15, end_rel), end_rel)
     return (nxt - m_rel).astype('float32')
```

### Patch 5: `scripts/stat_model/train_v3.py` (Fix `--rwcheck` crash under `demean` + `sd > 1e-12` guard + `log_look` script arg)
```diff
--- a/scripts/stat_model/train_v3.py
+++ b/scripts/stat_model/train_v3.py
@@ -197,10 +197,11 @@ def ms_threshold(Q, sessions):
     z = np.abs(s / sd)
     lo_all = np.searchsorted(sidx, sidx - V.TRAIL_SESSIONS, side='left')
     thr = np.full(len(s), np.nan)
     for i in range(len(s)):
         w = z[lo_all[i]:i]
         w = w[np.isfinite(w)]
-        if len(w) >= 200 and np.isfinite(sd[i]):
+        if len(w) >= 200 and np.isfinite(sd[i]) and sd[i] > 1e-12:
             thr[i] = np.quantile(w, 1 - V.FIRE_RATE) * sd[i]
     return pd.Series(thr, index=Q.index)
@@ -252,9 +253,9 @@ def evaluate(P, L, F, T):
     return T, r
 
 
-def log_look(root, phase, tests):
+def log_look(root, phase, tests, script='scripts/stat_model/train_v3.py'):
     payload = {'family': FAMILY, 'dataWindow': f'2019-12-14..2026-11-30 {root} all hours out-of-sample', 'kind': 'EXPLORE', 'tests': tests,
-               'label': f'Stat model v3 all-hours {root}, {phase} (arm {STATE["arm"]})', 'script': 'scripts/stat_model/train_v3.py', 'prereg': PREREG,
+               'label': f'Stat model v3 all-hours {root}, {phase} (arm {STATE["arm"]})', 'script': script, 'prereg': PREREG,
                'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=V.ROOT, capture_output=True, text=True).stdout.strip()}
     r = subprocess.run(['node', os.path.join(V.ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=V.ROOT, capture_output=True, text=True)
@@ -310,6 +311,7 @@ def rwcheck(seeds=10, sessions=700, per=46):
             td = pd.Timestamp('2010-01-04') + pd.to_timedelta(idx // M, unit='D')
             eid = np.arange(len(idx))
             Q = pd.DataFrame(dict(eid=eid, trade_date=td, decision_ts=dts, s=s, is_test=td >= td[0] + pd.Timedelta(days=120), fold='rw'))
+            STATE['pos'] = pd.Series(idx, index=eid)
             STATE['rv'] = pd.Series(rv, index=eid); STATE['rvF'] = pd.DataFrame(dict(trade_date=td, rv_60=rv))
             Q['thr'] = ms_threshold(Q, np.array(sorted(np.unique(td))))
```

---

## Priority 2 — Apply Before Starting the Dec 2 v3 Forward Shadow (BOTH REQUIRED FOR PARITY!)

### Patch 6: `scripts/stat_model/forward_model_v3.py` (**HARD BLOCKER**: compare raw `s` against `D.s_raw` under `demean`)
- **Verified failure without patch:** `forward_model_v3.build('NQ', '2026')` hard-fails with `PARITY FAILED NQ 2026: s_corr = 0.794, side_agree = 71.6%; no model saved` because `v3_preds_*.parquet` stores demeaned scores in `D.s` and raw scores in `D.s_raw`.
- **Verified with patch:** `s_corr = 1.000000`, `side_agree = 1.000000`, `max_abs_diff = 1.39e-17`.
```diff
--- a/scripts/stat_model/forward_model_v3.py
+++ b/scripts/stat_model/forward_model_v3.py
@@ -56,9 +56,10 @@ def build(root, name=None):
         if len(D):
             X = F.set_index('eid').loc[D.eid, cols]
             s = (models[1].predict(X) - models[-1].predict(X)) / 2.0
-            par = {'events': int(len(D)), 's_corr': float(np.corrcoef(s, D.s.to_numpy())[0, 1]),
-                   'side_agree': float((np.sign(s) == np.sign(D.s.to_numpy())).mean()), 'max_abs_diff_s': float(np.abs(s - D.s.to_numpy()).max())}
+            ref = D.s_raw.to_numpy() if 's_raw' in D.columns else D.s.to_numpy()
+            par = {'events': int(len(D)), 's_corr': float(np.corrcoef(s, ref)[0, 1]),
+                   'side_agree': float((np.sign(s) == np.sign(ref)).mean()), 'max_abs_diff_s': float(np.abs(s - ref).max())}
             if not (par['s_corr'] >= PARITY_CORR and par['side_agree'] >= PARITY_SIDE):
                 sys.exit(f'PARITY FAILED {root} {name}: {par}; no model saved')
```

### Patch 7: `scripts/stat_model/forward_shadow_v3.py` (**CRITICAL PARITY BUG**: `121`-session lookback + `EID DRIFT` + `DATA WARNING` + `eid`-based tick merge)
- **Verified bug without patch (`i - V.TRAIL_SESSIONS` = 60 sessions):** `ms_threshold` runs a two-stage 60-session rolling calculation (`sd` needs 60 prior sessions, then `z` quantile needs 60 prior sessions of finite `sd`). Pulling only 60 sessions drops ~half of the `z` window to `NaN`, degrading replay parity over `2026-09-01..2026-11-27` to **`thr_max_diff = 0.0155`, `139 / 175` trades matched (`trade_jaccard = 0.6985`)** even though `s` matched to `0.0`.
- **Verified with `2 * V.TRAIL_SESSIONS + 1` (`121` sessions):** **`s_max_diff = 2.72e-15`, `thr_max_diff = 3.41e-15`, `crossing_agree = 1.00000`, `175 / 175` exact trades matched (`trade_jaccard = 1.00000`)** — bit-for-bit machine-epsilon parity!
```diff
--- a/scripts/stat_model/forward_shadow_v3.py
+++ b/scripts/stat_model/forward_shadow_v3.py
@@ -25,6 +25,7 @@ import train_v3 as V3  # noqa: E402
 import forward_model as FM  # noqa: E402
+import forward_shadow as FS2  # noqa: E402
 import features_ticks as FT  # noqa: E402
 import labels_v2 as LV  # noqa: E402
 V = V3.V
@@ -67,6 +68,11 @@ def session_labels_ticks(root, ds, evd):
 def run(root, start, end, log_path, live):
     ev, X = inputs(root)
     V3.STATE['pos'] = V3.bar_positions(root, ev)
+    ref_p = os.path.join(V3.OUT, f'v3_preds_{root}_{"describe" if root == "NQ" else "skill"}_full.parquet')
+    if os.path.exists(ref_p):
+        Pr = pd.read_parquet(ref_p, columns=['eid', 'decision_ts'])
+        if (ev.decision_ts.reindex(Pr.eid).to_numpy() != Pr.decision_ts.to_numpy()).any():
+            sys.exit(f'EID DRIFT {root}: events_{root} no longer matches walk-forward events by eid; tick features would misalign')
     tk_hist = pd.read_parquet(os.path.join(V.SM, f'features_ticks_{root}.parquet'))
     tk_hist = tk_hist.assign(decision_ts=ev.decision_ts.reindex(tk_hist.eid).to_numpy()).drop(columns='eid')
@@ -93,11 +99,11 @@ def run(root, start, end, log_path, live):
         cols = meta['features']
         adr = ev.set_index('eid').adr20
         lab = V3.net_R(lab.assign(adr20=adr.reindex(lab.eid).to_numpy()), root, meta['adr_cost']) if len(lab) else lab
-        tkn = tk.assign(decision_ts=evd.decision_ts.to_numpy()).drop(columns='eid')
+        tkn = tk.merge(evd[['eid', 'decision_ts']], on='eid', how='inner').drop(columns='eid')
         TK = pd.concat([TK.reset_index(), tkn], ignore_index=True).drop_duplicates('decision_ts', keep='last').set_index('decision_ts').astype('float32')
         tk_fwd = pd.concat([tk_fwd, tkn], ignore_index=True).drop_duplicates('decision_ts', keep='last')
         i = int(np.searchsorted(sessions_all, np.datetime64(d)))
-        hist = ev[(ev.trade_date >= sessions_all[max(0, i - V.TRAIL_SESSIONS)]) & (ev.trade_date <= d)]
+        hist = ev[(ev.trade_date >= sessions_all[max(0, i - 2 * V.TRAIL_SESSIONS - 1)]) & (ev.trade_date <= d)]
         H = Xts.loc[hist.decision_ts].join(TK, how='left')
         s = (M[1].predict(H[cols]) - M[-1].predict(H[cols])) / 2.0
@@ -144,6 +150,7 @@ def summarise(root, log):
                total_R_STRESS=float(f.R_STRESS.sum()) if n else 0.0, kill=bool(n >= KILL_N and f.R_STRESS.mean() < KILL_R),
                kill_rule=f'stop at {KILL_N} trades if mean net R < {KILL_R}', skipped_sessions=list(getattr(run, 'skipped', [])),
+               data_warnings=FS2.data_health(),
                full_read='ONE read at 2 years (prereg 7 F): forward Gate A IC (ET-hour cells) > 0 at p < 0.05 on each root AND NQ 90% lower bound '
                          'of mean net R > -0.03; forward Gate B (forward pool) reported')
@@ -168,6 +175,8 @@ def main():
     for root in ([a.root] if a.root else ['NQ', 'ES']):
         log = run(root, FORWARD_START, last, os.path.join(FWD, f'{root}_forward_log.parquet'), live=True)
         S = summarise(root, log)
+        for w in S['data_warnings']:
+            print(f'DATA WARNING {root}:', w, flush=True)
         json.dump(S, open(os.path.join(FWD, f'{root}_forward_summary.json'), 'w'), indent=1, default=float)
```

### Patch 8: `scripts/stat_model/forward_nightly.sh` (**LIVE CRON FAILURE CAUGHT AT 16:20 ET**: use `$PY` instead of `python3 -I`)
- **Verified live failure (`scratch/stat_model/forward/nightly.log`, `2026-12-01 16:20 ET`):** Day 1 of v2's nightly forward shadow failed on every single contract (`ESZ26`, `NQH27`, `NQZ26`, `VXF27`, `VXG27`, `VXZ26`, `ZNH27`, ...) with `ModuleNotFoundError: No module named 'numpy'` because lines 23 and 26 call system `python3 -I` (isolated mode ignores user site-packages and has no `numpy`/`pandas`/`pyarrow`) instead of `$PY` (`nice -n 10 scratch/.venv/bin/python`, defined on line 8 and used everywhere else in the script).
- **Sierra contract check (`16:21 ET`):** Confirmed `ESH27.scid`, `NQH27.scid`, and `VXG27_FUT_CFE.scid` are all actively recording in `/mnt/c/SierraChart-DTC/Data/`.
```diff
--- a/scripts/stat_model/forward_nightly.sh
+++ b/scripts/stat_model/forward_nightly.sh
@@ -20,10 +20,10 @@ timeout 600 $PY scripts/stat_model/fetch_cot.py | tail -3 || echo "cot fetch FAI
 # 1. contracts Sierra wrote in the last 6 hours (the live ones) (front + next of NQ / ES / ZN, VX months): snapshot, then ingest (ingest skips files < 120 s old)
 for f in $(find "$D" -maxdepth 1 -mmin -360 \( -name 'NQ[HMUZ][0-9][0-9].scid' -o -name 'ES[HMUZ][0-9][0-9].scid' -o -name 'ZN[HMUZ][0-9][0-9].scid' -o -name 'VX[FGHJKMNQUVXZ][0-9][0-9]_FUT_CFE.scid' \)); do
   b=$(basename "$f"); cp "$f" "$SM/snap/$b" && touch -d '10 minutes ago' "$SM/snap/$b"
-  timeout 900 python3 -I scripts/stat_model/ingest_scid.py "$SM/snap/$b" | cut -c1-200 || echo "ingest $b FAILED"
+  timeout 900 $PY scripts/stat_model/ingest_scid.py "$SM/snap/$b" | cut -c1-200 || echo "ingest $b FAILED"
 done
 # 2. rolls, events, v2 bar features (full rebuild: deterministic, causal)
-timeout 900 python3 -I scripts/stat_model/roll.py --root NQ --root ES --root ZN | cut -c1-200 || { echo "roll FAILED"; exit 1; }
+timeout 900 $PY scripts/stat_model/roll.py --root NQ --root ES --root ZN | cut -c1-200 || { echo "roll FAILED"; exit 1; }
 timeout 900 $PY scripts/stat_model/events.py --root NQ || { echo "events FAILED"; exit 1; }
 timeout 1800 $PY scripts/stat_model/features_bars.py --root NQ > /dev/null || { echo "features_bars FAILED"; exit 1; }
```

---

## Clean 6:00 PM ET Execution Order for Opus xhigh / Claude

1. **Fix live v2 nightly cron first (Patch 8 — `forward_nightly.sh:23,26`)** and re-run `forward_nightly.sh` once so Day 1 (`2026-12-01`) of v2's forward shadow scores cleanly (all 3 contracts `ESH27`, `NQH27`, `VXG27` are now recording in Sierra).
2. **Review reports:** Read `reports/stat_model_full_audit_2026-12-01.md`, `reports/v3_pre_es_review_2026-12-01.md`, `reports/v3_nq_diagnostics_2026-12-01.md`, and this patch file.
3. **Apply Priority 1 patches** (`t5a_size.py` mandatory; strongly recommended to also apply `features_bars.py`, `features_htf.py`, `fetch_cot.py`, `train_v3.py` given `gap_adr` is #1 feature and `cot_es_lev_chg` is #3 — and our patched DRY spot-check already passed **`0/5` shuffles, `5/5` `+0.03 R` plants**!).
   - If `features_bars.py` / `features_htf.py` / `fetch_cot.py` are patched: rebuild `features_bars_{NQ,ES}_v2.parquet` and `features_htf_{NQ,ES}.parquet`, run `train_v3.py --rwcheck` (confirm `demean` RW check passes), and confirm DRY / NQ `describe` before touching ES.
   - *(Note on v2 parity: changing `vwap_sess_slope_15` / `cot` 2023 in `features_bars_NQ_v2.parquet` is small — confirm `forward_model.py` v2 parity still passes `corr >= 0.95`, or gate the `features_bars.py` fix to v3's build if preserving bit-exact v2 inputs is preferred.)*
4. **Run the ONE pre-registered ES look (`full` arm only per prereg 7 I, never cherry-pick `no_htf` onto ES):**
   - `train_v3.py --root ES --phase skill`
   - `t5a_size.py --root ES`
   - Compute Holm (`m = 2, alpha = 0.10`) across `{v3 ES, T5A ES}` and update register row 237 + `results_page.py --publish`.
5. **Apply Priority 2 patches (Patch 6 `forward_model_v3.py` & Patch 7 `forward_shadow_v3.py`), build both NQ & ES 2026 forward models (`forward_model_v3.py`), and verify `--replay` parity** (verified bit-for-bit `175/175` trades on NQ with `121`-session lookback; remember `forward_nightly.sh:41` enables both roots as soon as `model_NQ_*` exists).
6. **Review `reports/htf_prereg_proposed_revision_2026-12-01.md` with the user** (synthetic DRY verified **`0/10` nulls, `4/5` at `+0.08`, `5/5` at `+0.10`** with drift-centered `s_lean`) to finalize row 238 before writing any HTF code.
7. **Housekeeping:** Re-run `scripts/stat_model/next_tests/family.py` so `family.json` picks up `t3_wide_ES.json`.
