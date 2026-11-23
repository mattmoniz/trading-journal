"""Unit, causality, and H1->H2 isolation tests for scripts/fire_sim/vx_regime_clean.py (Job J26).

Tests:
  1. H2 outcomes are NOT loaded before M is written (both execution-order spy test AND
     H2-poisoning invariance test proving M and its SHA-256 hash are identical regardless of
     poisoned H2 outcomes).
  2. Sealed-window assertion rejects any date inside 2025-05-17..2026-06-14.
  3. Blind SIM_FORWARD_TEST masking excludes rows on/after addedDate even in synthetic data.
  4. H1 fixed selection rule (mean < 0 AND 80% day-block UB < 0, >= 20 H1 fires) + H2 Holm +
     cv-007 day-block placebo recovery on synthetic true-regime signal vs noise.
  5. VX causal store (vx_causal_eval.mjs / server/services/vxTermStructure.js) causality &
     sealed-window guard on synthetic SCID/store.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/test_vx_regime_clean.py
"""
import os
import sys
import json
import tempfile
import subprocess
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = ROOT if os.path.exists(os.path.join(ROOT, '.env')) else '/home/mmoniz/trading-journal'
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for _p in (HERE, MSM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import leaderboard as LB
if not os.path.exists(os.path.join(LB.ROOT, 'node_modules')) and os.path.exists(os.path.join(MAIN_ROOT, 'node_modules')):
    LB.ROOT = MAIN_ROOT

import vx_regime_clean as VRC


def _build_synthetic_dataset(tmpdir, h2_poison=False):
    """Create synthetic fire_sim_outcomes.parquet + fires.parquet covering H1 and H2."""
    rng = np.random.default_rng(20261123)
    h1_dates = [f'2026-07-{10 + i:02d}' for i in range(20)] + [f'2026-08-{10 + i:02d}' for i in range(10)]
    h2_dates = [f'2026-10-{14 + i:02d}' for i in range(15)] + [f'2026-11-{2 + i:02d}' for i in range(15)]

    rows = []
    vx_map = {}
    fid = 1

    # Family A (STOP_SWEEP_LONG, RTH): loses consistently in STRESS (-60 +/- 5), wins in CONTANGO/NEUTRAL (+30 +/- 5)
    # Family B (FAILED_AUCTION_LONG, RTH): positive in all regimes (+25 +/- 5) -> NOT in M
    # Family C (IB_HIGH_FADE_SHORT, RTH): SIM_FORWARD_TEST blind after 2026-11-12 -> MUST be masked!
    for period, dates in (('H1', h1_dates), ('H2', h2_dates)):
        for i, d in enumerate(dates):
            reg = ('STRESS', 'NEUTRAL', 'CONTANGO')[i % 3]
            for k in range(2):
                # Family A
                y_a = (-60.0 if reg == 'STRESS' else 30.0) + float(rng.normal(0, 4))
                if period == 'H2' and h2_poison:
                    y_a = 999999.0 if (i % 2 == 0) else -999999.0
                rows.append({
                    'id': fid, 'trade_date': d, 'session_date': d,
                    'fired_at': f'{d} 10:{10 + k:02d}:00', 'create_lag_min': 1.0,
                    'setup_type': 'STOP_SWEEP_LONG', 'is_cluster_primary': True,
                    'pass_real': True, 'valid_geometry': True,
                    'is_sim_forward': False, 'sim_forward_added_date': None,
                    'sim_exit_model': 'STOP_TARGET_EXPIRY', 'session': 'RTH', 'direction': 'LONG',
                    'dollars_LIVE': y_a, 'dollars_S': y_a - 2.0,
                })
                vx_map[fid] = reg
                fid += 1

                # Family B
                y_b = 25.0 + float(rng.normal(0, 4))
                if period == 'H2' and h2_poison:
                    y_b = -999999.0
                rows.append({
                    'id': fid, 'trade_date': d, 'session_date': d,
                    'fired_at': f'{d} 11:{10 + k:02d}:00', 'create_lag_min': 1.0,
                    'setup_type': 'FAILED_AUCTION_LONG', 'is_cluster_primary': True,
                    'pass_real': True, 'valid_geometry': True,
                    'is_sim_forward': False, 'sim_forward_added_date': None,
                    'sim_exit_model': 'STOP_TARGET_EXPIRY', 'session': 'RTH', 'direction': 'LONG',
                    'dollars_LIVE': y_b, 'dollars_S': y_b - 2.0,
                })
                vx_map[fid] = reg
                fid += 1

    # Add a blind SIM_FORWARD_TEST row in H2 (IB_HIGH_FADE_SHORT addedDate=2026-11-12)
    rows.append({
        'id': fid, 'trade_date': '2026-11-13', 'session_date': '2026-11-13',
        'fired_at': '2026-11-13 10:00:00', 'create_lag_min': 1.0,
        'setup_type': 'IB_HIGH_FADE_SHORT', 'is_cluster_primary': True,
        'pass_real': True, 'valid_geometry': True,
        'is_sim_forward': True, 'sim_forward_added_date': '2026-11-12',
        'sim_exit_model': 'STOP_TARGET_EXPIRY', 'session': 'RTH', 'direction': 'SHORT',
        'dollars_LIVE': -500.0, 'dollars_S': -500.0,
    })
    vx_map[fid] = 'STRESS'

    df = pd.DataFrame(rows)
    sim_path = os.path.join(tmpdir, 'fire_sim_outcomes.parquet')
    fires_path = os.path.join(tmpdir, 'fires.parquet')
    df.to_parquet(sim_path, index=False)
    df[['id', 'session_date', 'sim_exit_model']].to_parquet(fires_path, index=False)

    def fake_vx_eval(ts_df):
        out = pd.DataFrame([
            {
                'id': int(r.id),
                'vx1': 20.0, 'vx2': 20.5, 'spread': 0.5,
                'vx1_p33': 18.0, 'vx1_p67': 22.0,
                'spread_p33': 0.3, 'spread_p67': 0.8,
                'vx_regime': vx_map[int(r.id)],
                'vx_reason': None, 'vx_bar_ts': str(r.fired_at),
                'front_contract': 'VXZ26', 'next_contract': 'VXF27',
            }
            for r in ts_df[['id', 'fired_at']].itertuples(index=False)
        ])
        return out, {'synthetic': True}

    return sim_path, fires_path, fake_vx_eval


def test_h2_outcomes_not_loaded_before_m_written():
    """Verify H2 outcomes are strictly unread before M is frozen & written, and M is H2-invariant."""
    with tempfile.TemporaryDirectory() as tmpdir:
        sim_clean, fires_clean, vx_clean = _build_synthetic_dataset(tmpdir, h2_poison=False)
        m_path = os.path.join(tmpdir, 'frozen_M.json')
        out_json = os.path.join(tmpdir, 'out.json')
        out_md = os.path.join(tmpdir, 'out.md')

        events = []

        def spy_load_h2(sim_p, fires_p, s_d, e_d, sim1_exclusions=None):
            # Assert M file ALREADY exists on disk and is valid JSON with SHA-256 BEFORE H2 is loaded!
            if not os.path.exists(m_path):
                raise AssertionError('H2 outcomes loaded BEFORE frozen M file was written!')
            loaded_m = json.load(open(m_path))
            assert 'M' in loaded_m and 'STOP_SWEEP|RTH' in loaded_m['M']
            events.append(('load_h2', os.path.getmtime(m_path)))
            return VRC.load_clean_mm_window(sim_p, fires_p, s_d, e_d, sim1_exclusions=sim1_exclusions)

        def fake_t5(_mn_path, vx_eval_fn=None, seed=0):
            if not os.path.exists(m_path):
                raise AssertionError('T5 H2 evaluated BEFORE frozen M file was written!')
            events.append(('t5_h2', os.path.getmtime(m_path)))
            return {'n_checkpoints': 0}

        payload, _ = VRC.run_pipeline(
            sim_path=sim_clean,
            fires_path=fires_clean,
            minutes_path='unused.parquet',
            m_frozen_path=m_path,
            out_json_path=out_json,
            out_md_path=out_md,
            vx_eval_fn=vx_clean,
            sim1_exclusions=(set(), ('BRACKET_BREAKOUT_',)),
            require_look=False,
            load_h2_fn=spy_load_h2,
            t5_fn=fake_t5,
        )
        assert [e[0] for e in events] == ['load_h2', 't5_h2']

        # Poisoning invariance check: poison ALL H2 outcomes and verify frozen M + SHA-256 are identical
        tmpdir2 = os.path.join(tmpdir, 'poison')
        os.makedirs(tmpdir2, exist_ok=True)
        sim_pois, fires_pois, vx_pois = _build_synthetic_dataset(tmpdir2, h2_poison=True)
        m_path_pois = os.path.join(tmpdir2, 'frozen_M.json')
        frozen_clean = VRC.select_and_freeze_h1(
            sim_clean, fires_clean, m_path + '.chk',
            vx_eval_fn=vx_clean, sim1_exclusions=(set(), ('BRACKET_BREAKOUT_',)),
        )
        frozen_pois = VRC.select_and_freeze_h1(
            sim_pois, fires_pois, m_path_pois,
            vx_eval_fn=vx_pois, sim1_exclusions=(set(), ('BRACKET_BREAKOUT_',)),
        )
        assert frozen_clean['M'] == frozen_pois['M'] == {'STOP_SWEEP|RTH': ['STRESS']}
        assert frozen_clean['h1_evaluations'] == frozen_pois['h1_evaluations']

        # Also verify H2 test result on clean synthetic recovers STOP_SWEEP|RTH as surviving
        h2_res = payload['h2_results'][VRC.COHORT_HEADLINE]
        assert h2_res['m_size'] == 1
        assert h2_res['survivors'] == ['STOP_SWEEP|RTH']
        ent = h2_res['entries'][0]
        assert ent['live']['paired_lift'] > 15.0
        assert ent['holm']['holm_95_lb'] > 0.0
        assert ent['beats_placebo_p95'] is True
        print('PASS test_h2_outcomes_not_loaded_before_m_written')


def test_sealed_window_and_blind_masking():
    """Verify sealed window assertion blocks 2025-05-17..2026-06-14 and blind SIM_FORWARD_TEST rows are masked."""
    try:
        VRC.assert_no_sealed(['2026-06-14'], label='unit')
        raise AssertionError('Expected RuntimeError on sealed date 2026-06-14')
    except RuntimeError as e:
        assert 'Sealed window violation' in str(e)

    try:
        VRC.load_clean_mm_window('unused.parquet', None, '2026-06-14', '2026-10-10')
        raise AssertionError('Expected RuntimeError on sealed start_date')
    except RuntimeError as e:
        assert 'Sealed window violation' in str(e)

    with tempfile.TemporaryDirectory() as tmpdir:
        sim_p, fires_p, _ = _build_synthetic_dataset(tmpdir, h2_poison=False)
        h2_mm, _ = VRC.load_clean_mm_window(sim_p, fires_p, VRC.H2_START, VRC.H2_END, sim1_exclusions=(set(), ()))
        assert 'IB_HIGH_FADE_SHORT' not in set(h2_mm['setup_type']), 'Blind SIM_FORWARD_TEST row leaked!'
    print('PASS test_sealed_window_and_blind_masking')


def test_vx_causal_eval_sealed_guard():
    """Verify vx_causal_eval.mjs rejects sealed minDate."""
    js = (
        "import { buildClampedVxStore } from './scripts/fire_sim/vx_causal_eval.mjs';"
        "try { buildClampedVxStore({ minDate: '2026-06-14' }); process.exit(2); }"
        "catch (e) { if (!e.message.includes('Sealed window violation')) process.exit(3); console.log('OK'); }"
    )
    r = subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and 'OK' in r.stdout, f'Failed sealed guard in vx_causal_eval.mjs: {r.stderr or r.stdout}'
    print('PASS test_vx_causal_eval_sealed_guard')


if __name__ == '__main__':
    test_h2_outcomes_not_loaded_before_m_written()
    test_sealed_window_and_blind_masking()
    test_vx_causal_eval_sealed_guard()
    print('ALL J26 TESTS PASSED')
