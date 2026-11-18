"""Tests for scripts/msm/forward_h60.py.

Prints PASS / FAIL for each of (a)-(e):
  (a) Determinism: two --freeze fits give identical predictions on 200 explore events.
  (b) Live/batch parity: build_day_inputs on 3 explore dates reproduces batch Stage 2
      input rows (head1_rth, step2_rth, features_h2_rth) and frozen scores match.
  (c) Fire rule on warmup_scores.parquet reproduces a hand-computed rolling P90/P10 slice.
  (d) Antisymmetry: score(x) = -score(mirror(x)) to 1e-9.
  (e) Sample hygiene: no label column is read or present for 2025-05-17..2026-11-17.
"""
import json
import os
import sys
import tempfile

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import eval_head1 as E1
import eval_head2 as E2
import forward_h60 as FH60
import store

ROOT = store.ROOT


def load_explore_sample(n=200):
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet'))
    ev = ev[(ev.date >= FH60.EXPLORE_FROM) & (ev.date <= FH60.EXPLORE_TO) & (ev.kind == 'CUSUM')]
    bad, unsafe, roll, thin = E1.exclusions(mn)
    ev = ev[~ev.date.isin(bad | unsafe | roll | thin)].sort_values(['date', 'dec_sec'])
    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet'))
    f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth.parquet'))
    fh = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'head2', 'features_h2_rth.parquet'))
    df = (
        ev[['date', 'dec_sec', 'kind', 'close']]
        .merge(f1, on=['date', 'dec_sec', 'kind'])
        .merge(f2, on=['date', 'dec_sec'])
        .merge(fh, on=['date', 'dec_sec'])
        .sort_values(['date', 'dec_sec'])
        .head(n)
        .reset_index(drop=True)
    )
    assert len(df) == n, f'expected {n} explore rows, got {len(df)}'
    return df


def test_a_determinism():
    df200 = load_explore_sample(200)
    bundle_saved, _ = FH60.load_frozen()
    _, s_saved = FH60.score_events(bundle_saved, df200)

    fit1 = FH60.fit_explore_h60_k3(log_ledger=False)
    fit2 = FH60.fit_explore_h60_k3(log_ledger=False)
    b1 = {'model': fit1['model'], 'scale': fit1['scale']}
    b2 = {'model': fit2['model'], 'scale': fit2['scale']}
    _, s1 = FH60.score_events(b1, df200)
    _, s2 = FH60.score_events(b2, df200)

    diff_12 = float(np.max(np.abs(s1 - s2)))
    diff_saved = float(np.max(np.abs(s1 - s_saved)))
    ok = (
        fit1['model'].cls == fit2['model'].cls
        and fit1['h'] == fit2['h']
        and diff_12 < 1e-12
        and diff_saved < 1e-12
    )
    print(
        f"{'PASS' if ok else 'FAIL'} (a) determinism: cls={fit1['model'].cls}/{fit2['model'].cls} "
        f"h={fit1['h']}/{fit2['h']} max|s1-s2|={diff_12:.2e} max|s1-saved|={diff_saved:.2e}"
    )
    return ok


def test_b_live_batch_parity():
    bundle, cfg = FH60.load_frozen()
    cols = cfg['feature_list']
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ev_path = os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet')
    ev = pd.read_parquet(ev_path)
    ev = ev[(ev.date >= FH60.EXPLORE_FROM) & (ev.date <= FH60.EXPLORE_TO) & (ev.kind == 'CUSUM')]
    bad, unsafe, roll, thin = E1.exclusions(mn)
    ev = ev[~ev.date.isin(bad | unsafe | roll | thin)]
    dates = sorted(ev.date.unique())
    test_dates = [dates[60], dates[len(dates) // 2], dates[-5]]

    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet'))
    f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth.parquet'))
    fh = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'head2', 'features_h2_rth.parquet'))

    max_feat_diff = 0.0
    max_score_diff = 0.0
    for d in test_dates:
        batch = (
            ev[ev.date == d][['date', 'dec_sec', 'kind', 'close']]
            .merge(f1, on=['date', 'dec_sec', 'kind'])
            .merge(f2, on=['date', 'dec_sec'])
            .merge(fh, on=['date', 'dec_sec'])
            .sort_values(['date', 'dec_sec'])
            .reset_index(drop=True)
        )
        live = FH60.build_day_inputs(d, events_path=ev_path, from_scratch=True)
        assert len(live) == len(batch), f'len mismatch on {d}: {len(live)} vs {len(batch)}'
        b_vals = batch[cols].values.astype(float)
        l_vals = live[cols].values.astype(float)
        assert np.allclose(b_vals, l_vals, rtol=1e-12, atol=1e-12, equal_nan=True), f'feature mismatch on {d}'
        diff_f = float(np.nanmax(np.abs(b_vals - l_vals)))
        max_feat_diff = max(max_feat_diff, diff_f)

        _, sb = FH60.score_events(bundle, batch)
        _, sl = FH60.score_events(bundle, live)
        diff_s = float(np.max(np.abs(sb - sl)))
        max_score_diff = max(max_score_diff, diff_s)

    ok = max_feat_diff < 1e-12 and max_score_diff < 1e-12
    print(
        f"{'PASS' if ok else 'FAIL'} (b) live/batch parity on {test_dates}: "
        f"max_feat_diff={max_feat_diff:.2e} max_score_diff={max_score_diff:.2e}"
    )
    return ok


def test_c_fire_rule_warmup():
    ws = pd.read_parquet(FH60.WARMUP_SCORES_PATH)
    dates = sorted(ws.date.unique())
    assert len(dates) > 70, f'expected > 70 warmup dates, got {len(dates)}'
    slice_dates = dates[65:75]
    max_th_err = 0.0
    side_mismatches = 0
    for d in slice_dates:
        idx = dates.index(d)
        prev60 = dates[idx - 60:idx]
        hist_scores = ws.loc[ws.date.isin(prev60), 'norm_score'].values
        hist_scores = hist_scores[np.isfinite(hist_scores)]
        hand_p10 = float(np.percentile(hist_scores, 10))
        hand_p90 = float(np.percentile(hist_scores, 90))

        sub = ws[ws.date == d]
        max_th_err = max(
            max_th_err,
            float(np.max(np.abs(sub.p10.values - hand_p10))),
            float(np.max(np.abs(sub.p90.values - hand_p90))),
        )
        hand_side = np.where(sub.norm_score.values >= hand_p90, 1, np.where(sub.norm_score.values <= hand_p10, -1, 0))
        side_mismatches += int(np.sum(hand_side != sub.side.values))

    ok = max_th_err < 1e-12 and side_mismatches == 0
    print(
        f"{'PASS' if ok else 'FAIL'} (c) fire rule vs hand P90/P10 on 10-day slice: "
        f"max_th_err={max_th_err:.2e} side_mismatches={side_mismatches}"
    )
    return ok


def test_d_antisymmetry():
    df200 = load_explore_sample(200)
    bundle, _ = FH60.load_frozen()
    _, s = FH60.score_events(bundle, df200)
    _, sm = FH60.score_events(bundle, E2.mirror(df200))
    err = float(np.max(np.abs(s + sm)))
    ok = err < 1e-9
    print(f"{'PASS' if ok else 'FAIL'} (d) antisymmetry: max|score(x)+score(mirror x)|={err:.2e}")
    return ok


def test_e_no_labels_warmup():
    ws = pd.read_parquet(FH60.WARMUP_SCORES_PATH)
    FH60.assert_no_label_cols(ws, 'warmup_scores.parquet')
    fh_w = pd.read_parquet(FH60.WARMUP_FH2_PATH)
    FH60.assert_no_label_cols(fh_w, 'features_h2_warmup.parquet')

    bad_df = pd.DataFrame({'date': ['2026-01-01'], 'd_R60_3L': [10.0]})
    raised = False
    try:
        FH60.assert_no_label_cols(bad_df, 'synthetic_bad')
    except AssertionError:
        raised = True

    day_rejected = False
    try:
        FH60.cmd_day('2026-11-17', dry_run=False)
    except ValueError:
        day_rejected = True

    ok = raised and day_rejected
    print(
        f"{'PASS' if ok else 'FAIL'} (e) no-label hygiene 2025-05-17..2026-11-17: "
        f"guard_raised={raised} non_forward_day_rejected={day_rejected}"
    )
    return ok


def test_f_exclusions():
    """Verify excluded dates (bad/unsafe/roll/thin) are skipped by cmd_day and never mutate state/ledger."""
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    bad, unsafe, roll, thin = E1.exclusions(mn)
    excl = sorted(bad | unsafe | roll | thin)
    assert len(excl) > 0, 'expected at least one excluded date'
    sample_excl = excl[-1]

    with tempfile.TemporaryDirectory() as tmp:
        orig_out_sf = FH60.OUT_DIR_SF
        FH60.OUT_DIR_SF = tmp
        try:
            state_path = os.path.join(tmp, 'threshold_state.json')
            init_state = {'lookback': 60, 'min_dates': 20, 'last_date': '2026-11-17', 'history': []}
            with open(state_path, 'w') as f:
                json.dump(init_state, f)

            # Temporarily allow sample_excl to pass FORWARD_FROM check via dry_run=True
            # and verify cmd_day skips it without error or state change
            FH60.cmd_day(sample_excl, dry_run=True, model_mode='sf')
            after_state = json.load(open(state_path))
            ok_state = after_state == init_state
            ok_no_ledger = not os.path.exists(os.path.join(tmp, 'ledger.parquet'))
        finally:
            FH60.OUT_DIR_SF = orig_out_sf

    ok = ok_state and ok_no_ledger
    print(
        f"{'PASS' if ok else 'FAIL'} (f) exclusions: date={sample_excl} "
        f"state_unchanged={ok_state} no_ledger={ok_no_ledger}"
    )
    return ok


def test_g_blind_count():
    """Verify cmd_count writes blind msmH60Forward counts (zero P&L/outcome fields)."""
    with tempfile.TemporaryDirectory() as tmp:
        orig_out_sf = FH60.OUT_DIR_SF
        FH60.OUT_DIR_SF = tmp
        try:
            ledger = pd.DataFrame({
                'date': ['2026-11-18', '2026-11-18', '2026-11-18', '2026-11-19', '2026-11-19'],
                'kind': ['CUSUM', 'CUSUM', 'RANDOM', 'CUSUM', 'RANDOM'],
                'fired': [True, False, False, True, False],
                'side': [1, 0, 0, -1, 0],
                'labeled_at': ['2026-11-18T17:10:00', '2026-11-18T17:10:00', '2026-11-18T17:10:00', None, None],
            })
            ledger.to_parquet(os.path.join(tmp, 'ledger.parquet'))
            counts_file = os.path.join(tmp, 'counts.json')
            entry = FH60.cmd_count(model_mode='sf', counts_path=counts_file)
            saved = json.load(open(counts_file))['msmH60Forward']
            forbidden = {'usd_realistic', 'usd_stress', 'mean_usd_realistic', 'cum_pnl_realistic', 'S1'}
            ok_blind = not (set(saved.keys()) & forbidden)
            ok_vals = (
                saved['sessions'] == 2
                and saved['labeled_sessions'] == 1
                and saved['events_cusum'] == 3
                and saved['events_random'] == 2
                and saved['fires'] == 2
                and saved['long_fires'] == 1
                and saved['short_fires'] == 1
                and saved['checkpoints'] == [60, 120, 250]
            )
        finally:
            FH60.OUT_DIR_SF = orig_out_sf

    ok = ok_blind and ok_vals
    print(
        f"{'PASS' if ok else 'FAIL'} (g) blind_count: blind={ok_blind} vals={ok_vals} "
        f"sessions={entry['sessions']} fires={entry['fires']}"
    )
    return ok


if __name__ == '__main__':
    results = [
        test_a_determinism(),
        test_b_live_batch_parity(),
        test_c_fire_rule_warmup(),
        test_d_antisymmetry(),
        test_e_no_labels_warmup(),
        test_f_exclusions(),
        test_g_blind_count(),
    ]
    sys.exit(0 if all(results) else 1)
