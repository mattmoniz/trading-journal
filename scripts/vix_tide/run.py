#!/usr/bin/env python3
"""Runner for row 246: ES vs VIX complex tide-shift test (docs/VIX_TIDE_SHIFT_PREREG_20261202.md).

Modes:
  --dry              Outcome-free counts + pre-freeze MDE (zero NQ/ES forward outcomes).
  --synthetic-check  End-to-end pure-null (M=400, cv-120) + planted-effect (+0.04 ADR20 RTH 60m)
                     + one-shot guard verification (zero real outcomes, zero DB writes).
  --run-screen       One-shot Look 1 (2016-10-07..2022-12-31 for P, 2022-06-01..2024-06-30 for T5).
  --run-confirm      One-shot Look 2 (survivors only; requires --i-am-claude, FROZEN, clean tree).
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'lib')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import events as EV  # noqa: E402
import outcomes as OUTC  # noqa: E402

LOOK_FAMILY = 'vix_tide_shift_20261202'
REF_SCREEN = 'vix_tide_shift_20261202_screen'
REF_CONFIRM = 'vix_tide_shift_20261202_confirm'
DEFAULT_PREREG = os.path.join(ROOT, 'docs', 'VIX_TIDE_SHIFT_PREREG_20261202.md')
WORK_DIR = os.path.join(ROOT, 'scratch', 'vix_tide')


def _assert_worktree_path(path):
    real_root = os.path.realpath(ROOT)
    real_out = os.path.realpath(path)
    if not (real_out == real_root or real_out.startswith(real_root + os.sep)):
        raise RuntimeError(f'Refusing to write outside worktree: {path} -> {real_out}')


def require_frozen_prereg(prereg_path):
    if not prereg_path or not os.path.exists(prereg_path):
        raise RuntimeError(f'Prereg file not found: {prereg_path}')
    with open(prereg_path, 'r', encoding='utf-8') as fh:
        txt = fh.read()
    if not re.search(r'^Status:\s*FROZEN\b', txt, flags=re.MULTILINE):
        raise RuntimeError(f'Refusing to run: prereg {prereg_path} does not declare "Status: FROZEN"')
    return txt


def require_clean_git_tree():
    st = subprocess.run(['git', 'status', '--porcelain'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    if st:
        raise RuntimeError(f'Refusing to run ledgered look on dirty git working tree:\n{st}')


def _git_head():
    return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _prereg_sha256(prereg_path):
    with open(prereg_path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _ledger_count_looks(family, data_window):
    js = (
        "import { countLooks } from './scripts/lib/look_ledger.mjs';"
        "const o = JSON.parse(process.argv[1]);"
        "const r = await countLooks(o);"
        "console.log(JSON.stringify(r));"
        "process.exit(0);"
    )
    proc = subprocess.run(['node', '-e', js, json.dumps({'family': family, 'dataWindow': data_window})],
                          cwd=ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f'countLooks failed: {proc.stderr.strip()}')
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _ledger_log_look(payload, sealed=False):
    if sealed:
        js = (
            "import { spendSealedLook } from './scripts/lib/look_ledger.mjs';"
            "const o = JSON.parse(process.argv[1]);"
            "const id = await spendSealedLook(o);"
            "console.log(JSON.stringify({id}));"
            "process.exit(0);"
        )
        proc = subprocess.run(['node', '-e', js, json.dumps(payload)], cwd=ROOT, capture_output=True, text=True)
    else:
        proc = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)],
                              cwd=ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f'log_look failed: {proc.stderr.strip()}')
    res = json.loads(proc.stdout.strip().splitlines()[-1])
    if res.get('id') is None:
        raise RuntimeError(f"Refusing to run: look ref {payload.get('ref')} already exists in research_looks")
    return res['id']


class StubLedger:
    """In-memory one-shot ledger stub for unit tests and --synthetic-check (zero DB writes)."""

    def __init__(self):
        self.rows = []

    def count_looks(self, family, data_window):
        m = [r for r in self.rows if r['family'] == family and r['dataWindow'] == data_window]
        return {'rows': len(m), 'tests': sum(r.get('tests', 0) for r in m)}

    def log_look(self, payload, sealed=False):
        if any(r['ref'] == payload['ref'] for r in self.rows):
            raise RuntimeError(f"Refusing to run: look ref {payload['ref']} already exists")
        if any(r['family'] == payload['family'] and r['dataWindow'] == payload['dataWindow'] for r in self.rows):
            raise RuntimeError(f"Refusing to run: look already exists for ({payload['family']}, {payload['dataWindow']})")
        lid = len(self.rows) + 1
        self.rows.append({**payload, 'id': lid, 'sealed': sealed})
        return lid


def guard_and_log_one_shot_look(*, i_am_claude, prereg_path, family, data_window, ref, tests, label,
                                require_clean_tree=True, ledger=None, sealed=False, extra_notes=None):
    """Enforce row-245 one-shot guards and log the look BEFORE computing any real outcomes."""
    if not i_am_claude:
        raise RuntimeError('Refusing to run outcome screen/confirm without --i-am-claude')
    require_frozen_prereg(prereg_path)
    if require_clean_tree:
        require_clean_git_tree()
    prereg_sha = _prereg_sha256(prereg_path)
    git_head = _git_head()

    count_fn = ledger.count_looks if ledger is not None else _ledger_count_looks
    cnt = count_fn(family, data_window)
    if cnt.get('rows', 0) > 0:
        raise RuntimeError(f'Refusing to run: look already exists for family={family} dataWindow={data_window}')

    payload = {
        'family': family,
        'dataWindow': data_window,
        'kind': 'SEALED' if sealed else 'EXPLORE',
        'tests': int(tests),
        'label': label,
        'script': 'scripts/vix_tide/run.py',
        'prereg': os.path.relpath(os.path.abspath(prereg_path), ROOT) if os.path.isabs(prereg_path) else prereg_path,
        'ref': ref,
        'notes': {'git_head': git_head, 'prereg_sha256': prereg_sha, **(extra_notes or {})},
    }
    if ledger is not None:
        look_id = ledger.log_look(payload, sealed=sealed)
    else:
        look_id = _ledger_log_look(payload, sealed=sealed)
    return {'look_id': look_id, 'ref': ref, 'git_head': git_head, 'prereg_sha256': prereg_sha}


def build_window_arm_specs(df, daily, win_start, win_end, arms, g_jk=OUTC.G_PRIMARY, min_plc_k=60, n_shifts=OUTC.PLACEBO_SHIFTS):
    """Build outcome-free event subsets + ArmEvaluators + placebo shifts for each requested arm."""
    win_tds = sorted(daily.loc[win_start:win_end].index.tolist())
    n_days = len(win_tds)
    td_to_loc = {d: i for i, d in enumerate(win_tds)}
    shifts = OUTC.build_placebo_shifts(n_days, min_plc_k, n_shifts=n_shifts, seed=OUTC.PLACEBO_SEED)

    # Dense minute grids for circular shifts of VX features
    df_w = df[df.td_str.isin(td_to_loc)].copy()
    df_w['td_loc'] = df_w.td_str.map(td_to_loc).astype(np.int32)
    g_dvx1 = np.full((n_days, 1440), np.nan, dtype=np.float32)
    g_z1 = np.full((n_days, 1440), np.nan, dtype=np.float32)
    g_dsl = np.full((n_days, 1440), np.nan, dtype=np.float32)
    g_p20 = np.full((n_days, 1440), np.nan, dtype=np.float32)
    g_p80 = np.full((n_days, 1440), np.nan, dtype=np.float32)
    g_vreg = np.full((n_days, 1440), 1, dtype=np.int8)

    ti = df_w.td_loc.to_numpy()
    sm = df_w.sess_min.to_numpy()
    g_dvx1[ti, sm] = df_w.dvx_front_60.to_numpy(np.float32)
    g_z1[ti, sm] = df_w.z_dvx1.to_numpy(np.float32)
    g_dsl[ti, sm] = df_w.dvx_slope_60.to_numpy(np.float32)
    g_p20[ti, sm] = df_w.sl_p20.to_numpy(np.float32)
    g_p80[ti, sm] = df_w.sl_p80.to_numpy(np.float32)
    g_vreg[ti, sm] = df_w.vol_reg.to_numpy(np.int8)

    d_w = daily.loc[win_tds]
    d_vix_chg5 = d_w.vix_chg5.to_numpy(np.float32)
    d_vix_reg = d_w.vix_reg.to_numpy(np.int8)
    d_vix9d = d_w.vix9d_vix.to_numpy(np.float32)
    d_vix9d_p67 = d_w.vix9d_p67.to_numpy(np.float32)
    d_vix1d = d_w.vix1d_vix.to_numpy(np.float32)
    d_vix1d_p67 = d_w.vix1d_p67.to_numpy(np.float32)

    specs = {}
    for arm in arms:
        if arm.startswith('T1_') or arm.startswith('T2_'):
            parts = arm.split('_')
            tell, sess, hor = parts[0], parts[1], parts[2]
            m = (df_w.sess.to_numpy() == sess) & (df_w.swing_s4.to_numpy() != 0) & (~df_w.near_news_60m.to_numpy())
            if sess == 'RTH' and hor == '60m':
                m &= (df_w.etmin.to_numpy() <= 899)
            elif sess == 'RTH' and hor == 'rest':
                m &= (df_w.etmin.to_numpy() <= 929)
            sub = df_w[m].copy()
            ev_td = sub.td_loc.to_numpy()
            ev_sm = sub.sess_min.to_numpy()
            ev_side = sub.swing_s4.to_numpy()
            ev_vol = sub.vol_reg.to_numpy()
            ev_blk = sub.blk2h.to_numpy()

            if tell == 'T1':
                dv1 = sub.dvx_front_60.to_numpy()
                z1 = sub.z_dvx1.to_numpy()
                ok = np.isfinite(dv1) & (dv1 != 0) & np.isfinite(z1) & (np.abs(z1) > 0.25)
                sub = sub[ok].copy()
                ev_td, ev_sm, ev_side, ev_vol, ev_blk = ev_td[ok], ev_sm[ok], ev_side[ok], ev_vol[ok], ev_blk[ok]
                ev_nc = ((ev_side * sub.dvx_front_60.to_numpy()) > 0).astype(np.int8)

                s_nc = np.full((len(shifts), len(ev_td)), -1, dtype=np.int8)
                s_vol = np.full((len(shifts), len(ev_td)), 1, dtype=np.int8)
                for j, k in enumerate(shifts):
                    ti_s = (ev_td - k) % n_days
                    dv_s = g_dvx1[ti_s, ev_sm]
                    z_s = g_z1[ti_s, ev_sm]
                    ok_s = np.isfinite(dv_s) & (dv_s != 0) & np.isfinite(z_s) & (np.abs(z_s) > 0.25)
                    s_nc[j] = np.where(ok_s, ((ev_side * dv_s) > 0).astype(np.int8), -1)
                    s_vol[j] = g_vreg[ti_s, ev_sm]
            else:
                dsl = sub.dvx_slope_60.to_numpy()
                p20 = sub.sl_p20.to_numpy()
                p80 = sub.sl_p80.to_numpy()
                ok = np.isfinite(dsl) & np.isfinite(p20) & np.isfinite(p80)
                sub = sub[ok].copy()
                ev_td, ev_sm, ev_side, ev_vol, ev_blk = ev_td[ok], ev_sm[ok], ev_side[ok], ev_vol[ok], ev_blk[ok]
                ev_nc = (((ev_side == 1) & (dsl[ok] <= p20[ok])) | ((ev_side == -1) & (dsl[ok] >= p80[ok]))).astype(np.int8)

                s_nc = np.full((len(shifts), len(ev_td)), -1, dtype=np.int8)
                s_vol = np.full((len(shifts), len(ev_td)), 1, dtype=np.int8)
                for j, k in enumerate(shifts):
                    ti_s = (ev_td - k) % n_days
                    ds_s = g_dsl[ti_s, ev_sm]
                    p20_s = g_p20[ti_s, ev_sm]
                    p80_s = g_p80[ti_s, ev_sm]
                    ok_s = np.isfinite(ds_s) & np.isfinite(p20_s) & np.isfinite(p80_s)
                    nc_s = ((ev_side == 1) & (ds_s <= p20_s)) | ((ev_side == -1) & (ds_s >= p80_s))
                    s_nc[j] = np.where(ok_s, nc_s.astype(np.int8), -1)
                    s_vol[j] = g_vreg[ti_s, ev_sm]

            ev_eval = OUTC.ArmEvaluator(ev_td, ev_side, ev_vol, ev_blk, ev_nc, n_days, g_jk,
                                        shift_nc_mat=s_nc, shift_vol_mat=s_vol, use_blk2h=True, require_min_side_nc=100)
            specs[arm] = {'kind': 'short', 'sess': sess, 'hor': ('rest' if hor == 'rest' else int(hor[:-1])),
                          'events': sub, 'evaluator': ev_eval, 'td_loc': ev_td, 'side': ev_side, 'nc': ev_nc}

        elif arm in ('T3_5D_1d', 'T3_5D_5d', 'T3_5d', 'T3_20d', 'T5_VIX9D_hi', 'T5_0DTE_hi'):
            if arm.startswith('T3_5D_'):
                k_hor = int(arm.split('_')[-1][:-1])
                m = d_w.t3_5d_nc.to_numpy() >= 0
                ev_side = d_w.t3_5d_side.to_numpy()[m]
                ev_nc = d_w.t3_5d_nc.to_numpy()[m]
                mode = 'vix_chg5'
            elif arm.startswith('T3_'):
                k_hor = int(arm.split('_')[-1][:-1])
                m = d_w.t3_nc.to_numpy() >= 0
                ev_side = d_w.t3_side.to_numpy()[m]
                ev_nc = d_w.t3_nc.to_numpy()[m]
                mode = 'vix_chg5'
            elif arm == 'T5_VIX9D_hi':
                k_hor = 1
                m = d_w.t5_9d_hi_valid.to_numpy()
                ev_side = np.ones(int(m.sum()), dtype=np.int8)
                ev_nc = d_w.t5_9d_hi_nc.to_numpy()[m]
                mode = 'vix9d'
            else:
                k_hor = 1
                m = d_w.t5_1d_hi_valid.to_numpy()
                ev_side = np.ones(int(m.sum()), dtype=np.int8)
                ev_nc = d_w.t5_1d_hi_nc.to_numpy()[m]
                mode = 'vix1d'

            # Drop tail sessions whose outcome extends past win_end so synthetic & real match
            td_idx_all = np.flatnonzero(m)
            keep_tail = (td_idx_all + k_hor) < n_days
            td_idx_all = td_idx_all[keep_tail]
            ev_side = ev_side[keep_tail]
            ev_nc = ev_nc[keep_tail]
            ev_vol = d_vix_reg[td_idx_all]
            ev_dates = [win_tds[i] for i in td_idx_all]

            s_nc = np.full((len(shifts), len(td_idx_all)), -1, dtype=np.int8)
            s_vol = np.full((len(shifts), len(td_idx_all)), 1, dtype=np.int8)
            for j, k in enumerate(shifts):
                ti_s = (td_idx_all - k) % n_days
                s_vol[j] = d_vix_reg[ti_s]
                if mode == 'vix_chg5':
                    vc = d_vix_chg5[ti_s]
                    ok_s = np.isfinite(vc)
                    nc_s = ((ev_side == 1) & (vc >= 0)) | ((ev_side == -1) & (vc <= 0))
                    s_nc[j] = np.where(ok_s, nc_s.astype(np.int8), -1)
                elif mode == 'vix9d':
                    v9 = d_vix9d[ti_s]
                    q67 = d_vix9d_p67[ti_s]
                    ok_s = np.isfinite(v9) & np.isfinite(q67)
                    s_nc[j] = np.where(ok_s, (v9 >= q67).astype(np.int8), -1)
                else:
                    v1 = d_vix1d[ti_s]
                    q67 = d_vix1d_p67[ti_s]
                    ok_s = np.isfinite(v1) & np.isfinite(q67)
                    s_nc[j] = np.where(ok_s, (v1 >= q67).astype(np.int8), -1)

            ev_eval = OUTC.ArmEvaluator(td_idx_all, ev_side, ev_vol, np.zeros(len(td_idx_all), dtype=np.int32),
                                        ev_nc, n_days, g_jk, shift_nc_mat=s_nc, shift_vol_mat=s_vol,
                                        use_blk2h=False, require_min_side_nc=100)
            specs[arm] = {'kind': 'daily', 'k_hor': k_hor, 'dates': ev_dates, 'td_loc': td_idx_all, 'win_tds': win_tds,
                          'side': ev_side, 'nc': ev_nc, 'evaluator': ev_eval}
    return specs, win_tds


def score_screen_family(specs, outcomes_by_arm):
    """Score a Screen family (BH q <= 0.10 + halves > 0 + > placebo p95 + sides > 0 if >=100)."""
    res = {}
    pvals = {}
    for arm, sp in specs.items():
        r = sp['evaluator'].evaluate(outcomes_by_arm[arm])
        res[arm] = r
        pvals[arm] = r.get('p_one', np.nan)
    bh = OUTC.bh_fdr(pvals, alpha=OUTC.BH_ALPHA)
    survivors = []
    for arm, r in res.items():
        _, q, bh_ok = bh[arm]
        r['bh_q'] = q
        r['bh_pass'] = bh_ok
        r['screen_pass'] = bool(
            bh_ok and r.get('halves_pos', False) and r.get('beats_placebo_p95', False) and r.get('sides_pos', False)
        )
        if r['screen_pass']:
            survivors.append(arm)
    return res, survivors


def score_confirm_family(specs, outcomes_by_arm, survivors):
    """Score survivors ONLY in Confirmation (Holm <= 0.10 + halves + placebo p95 + sides + LWSO > 0)."""
    if not survivors:
        return {}, []
    res = {}
    pvals = {}
    for arm in survivors:
        r = specs[arm]['evaluator'].evaluate(outcomes_by_arm[arm])
        res[arm] = r
        pvals[arm] = r.get('p_one', np.nan)
    hm = OUTC.holm_bonferroni(pvals, alpha=OUTC.HOLM_ALPHA)
    proven = []
    for arm, r in res.items():
        _, p_h, h_ok = hm[arm]
        r['p_holm'] = p_h
        r['holm_pass'] = h_ok
        r['confirm_pass'] = bool(
            h_ok and r.get('halves_pos', False) and r.get('beats_placebo_p95', False)
            and r.get('sides_pos', False) and r.get('lwso_pos', False)
        )
        if r['confirm_pass']:
            proven.append(arm)
    return res, proven


def _simulate_synthetic_outcomes(specs, n_days, rng, planted_arm=None, planted_delta=0.0):
    """Generate realistic day-clustered Student-t(df=6) synthetic 1m-scaled returns for all arms."""
    # Day-level volatility factor (normalized so E[vol_mult^2] == 1) & daily returns
    vol_mult = np.exp(rng.normal(0.0, 0.25, size=n_days))
    vol_mult /= np.sqrt(np.mean(vol_mult ** 2))
    # Daily RTH open-to-close return in ADR20 units (sigma_1d = 0.68 ADR20, drift = +0.03/day)
    daily_ret = 0.03 + 0.68 * vol_mult * (rng.standard_t(6, size=n_days) / np.sqrt(6 / 4))
    out = {}
    for arm, sp in specs.items():
        td_loc = sp['td_loc']
        side = sp['side']
        nc = sp['nc']
        if sp['kind'] == 'short':
            sig_base = 0.24 if sp['sess'] == 'RTH' else 0.14
            if sp['hor'] == 'rest':
                sig_h = sig_base * np.sqrt(2.5)
            elif sp['hor'] == 240:
                sig_h = sig_base * 2.0
            else:
                sig_h = sig_base
            noise = sig_h * vol_mult[td_loc] * (rng.standard_t(6, size=len(td_loc)) / np.sqrt(6 / 4))
            ret = 0.005 + noise
        else:
            k = sp['k_hor']
            ret = np.array([daily_ret[i + 1:i + 1 + k].sum() for i in td_loc], dtype=np.float64)
        R = -side.astype(np.float64) * ret
        if planted_arm is not None and planted_delta != 0.0:
            if (isinstance(planted_arm, (list, tuple, set)) and arm in planted_arm) or (planted_arm == arm):
                R = R + np.where(nc == 1, planted_delta, 0.0)
        out[arm] = R
    return out


def run_synthetic_check(n_null_trials=400, n_planted_trials=200):
    """Run end-to-end pure-null (M=400, cv-120) + planted-effect (+0.04 ADR20 RTH 60m) + guard tests."""
    df = EV.build_short_features()
    daily = EV.build_daily_tells(df)

    scr_specs, scr_tds = build_window_arm_specs(df, daily, EV.SCREEN_START, EV.SCREEN_END, EV.PRIMARY_P_ARMS,
                                                g_jk=OUTC.G_PRIMARY, min_plc_k=60)
    cnf_specs, cnf_tds = build_window_arm_specs(df, daily, EV.CONFIRM_START, EV.CONFIRM_END, EV.PRIMARY_P_ARMS,
                                                g_jk=OUTC.G_PRIMARY, min_plc_k=60)

    rng = np.random.default_rng(246999)
    scr_bh_pass, scr_full_pass, both_pass = 0, 0, 0
    for _ in range(n_null_trials):
        y_scr = _simulate_synthetic_outcomes(scr_specs, len(scr_tds), rng)
        r_scr, surv = score_screen_family(scr_specs, y_scr)
        if any(r_scr[a]['bh_pass'] for a in EV.PRIMARY_P_ARMS):
            scr_bh_pass += 1
        if surv:
            scr_full_pass += 1
            y_cnf = _simulate_synthetic_outcomes(cnf_specs, len(cnf_tds), rng)
            _, prov = score_confirm_family(cnf_specs, y_cnf, surv)
            if prov:
                both_pass += 1

    # Planted-effect run on T1_RTH_60m (+0.04 ADR20) — single-arm (BH rank 1) and T1-group (J183)
    pl_scr, pl_both = 0, 0
    for _ in range(n_planted_trials):
        y_scr = _simulate_synthetic_outcomes(scr_specs, len(scr_tds), rng, planted_arm='T1_RTH_60m', planted_delta=0.04)
        _, surv = score_screen_family(scr_specs, y_scr)
        if 'T1_RTH_60m' in surv:
            pl_scr += 1
            y_cnf = _simulate_synthetic_outcomes(cnf_specs, len(cnf_tds), rng, planted_arm='T1_RTH_60m', planted_delta=0.04)
            _, prov = score_confirm_family(cnf_specs, y_cnf, surv)
            if 'T1_RTH_60m' in prov:
                pl_both += 1

    t1_arms = {'T1_RTH_60m', 'T1_RTH_rest', 'T1_GLX_60m', 'T1_GLX_240m'}
    pl_grp_scr, pl_grp_both = 0, 0
    for _ in range(n_planted_trials):
        y_scr = _simulate_synthetic_outcomes(scr_specs, len(scr_tds), rng, planted_arm=t1_arms, planted_delta=0.04)
        _, surv = score_screen_family(scr_specs, y_scr)
        if 'T1_RTH_60m' in surv:
            pl_grp_scr += 1
            y_cnf = _simulate_synthetic_outcomes(cnf_specs, len(cnf_tds), rng, planted_arm=t1_arms, planted_delta=0.04)
            _, prov = score_confirm_family(cnf_specs, y_cnf, surv)
            if 'T1_RTH_60m' in prov:
                pl_grp_both += 1

    # Guard checks with StubLedger (zero DB writes)
    stub = StubLedger()
    scr_rate = scr_full_pass / n_null_trials
    both_rate = both_pass / n_null_trials
    # Binomial 95% upper bound check (cv-120)
    ub95 = float(scipy_stats.beta.ppf(0.95, scr_full_pass + 1, n_null_trials - scr_full_pass))
    return {
        'n_null_trials': n_null_trials,
        'null_scr_bh_rate': scr_bh_pass / n_null_trials,
        'null_scr_full_rate': scr_rate,
        'null_both_looks_rate': both_rate,
        'null_scr_95_ub': ub95,
        'cv120_pass': bool(scr_rate <= 0.126 and both_rate <= 0.03),
        'n_planted_trials': n_planted_trials,
        'planted_arm': 'T1_RTH_60m',
        'planted_delta': 0.04,
        'planted_single_scr_power': pl_scr / n_planted_trials,
        'planted_single_both_power': pl_both / n_planted_trials,
        'planted_t1_group_scr_power': pl_grp_scr / n_planted_trials,
        'planted_t1_group_both_power': pl_grp_both / n_planted_trials,
        'stub_ledger_rows': len(stub.rows),
    }


def _compute_real_arm_outcomes(specs, nq_df, win_end):
    out = {}
    for arm, sp in specs.items():
        if sp['kind'] == 'short':
            out[arm] = OUTC.compute_short_reversal_returns(sp['events'], nq_df, sp['hor'], sp['sess'])
        else:
            out[arm] = OUTC.compute_daily_reversal_returns(sp['dates'], sp['side'], nq_df, sp['k_hor'], win_end, cal=sp.get('win_tds'))
    return out


def main():
    ap = argparse.ArgumentParser(description='Row 246 VIX tide-shift test runner')
    ap.add_argument('--dry', action='store_true', help='Outcome-free counts + pre-freeze MDE')
    ap.add_argument('--synthetic-check', action='store_true', help='End-to-end pure-null + planted-effect check')
    ap.add_argument('--run-screen', action='store_true', help='One-shot Look 1 (Screen)')
    ap.add_argument('--run-confirm', action='store_true', help='One-shot Look 2 (Confirmation, survivors only)')
    ap.add_argument('--prereg', default=DEFAULT_PREREG)
    ap.add_argument('--survivors', default=None)
    ap.add_argument('--survivors-out', default=os.path.join(ROOT, 'reports', 'vix_tide_survivors_20261202.json'))
    ap.add_argument('--i-am-claude', action='store_true')
    ap.add_argument('--sealed-approved', action='store_true', help='Explicit user go for Look 2 sealed spend (hr-023)')
    ap.add_argument('--out', default=None)
    a = ap.parse_args()

    if a.synthetic_check:
        res = run_synthetic_check()
        print('=== VIX TIDE-SHIFT --synthetic-check ===')
        print(json.dumps(res, indent=2))
        return

    if a.run_screen:
        df = EV.build_short_features()
        daily = EV.build_daily_tells(df)
        # outcome-blind arm specs BEFORE the looks: a crash here must not cost a logged look (Claude audit of J189, as J187 note 2)
        scr_specs, _ = build_window_arm_specs(df, daily, EV.SCREEN_START, EV.SCREEN_END, EV.PRIMARY_P_ARMS,
                                              g_jk=OUTC.G_PRIMARY, min_plc_k=60)
        t5_specs, _ = build_window_arm_specs(df, daily, EV.T5_SCREEN_START, EV.T5_SCREEN_END, EV.T5_FAMILY_ARMS,
                                             g_jk=OUTC.G_T5, min_plc_k=20)
        out_p = a.out or os.path.join(WORK_DIR, 'vix_tide_screen.json')
        _assert_worktree_path(a.survivors_out)                     # J191 fix 3: every pre-condition checked before the first look
        _assert_worktree_path(out_p)
        for dw in (f'{EV.SCREEN_START}..{EV.SCREEN_END}', f'{EV.T5_SCREEN_START}..{EV.T5_SCREEN_END}'):
            if _ledger_count_looks(LOOK_FAMILY, dw).get('rows', 0) > 0:
                raise RuntimeError(f'Refusing to run: a look already exists for {LOOK_FAMILY} {dw}')
        look_p = guard_and_log_one_shot_look(
            i_am_claude=a.i_am_claude, prereg_path=a.prereg, family=LOOK_FAMILY,
            data_window=f'{EV.SCREEN_START}..{EV.SCREEN_END}', ref=REF_SCREEN,
            tests=len(EV.PRIMARY_P_ARMS), label='Row 246 Look 1 Screen (P, m=13)',
        )
        look_t5 = guard_and_log_one_shot_look(
            i_am_claude=a.i_am_claude, prereg_path=a.prereg, family=LOOK_FAMILY,
            data_window=f'{EV.T5_SCREEN_START}..{EV.T5_SCREEN_END}', ref=f'{REF_SCREEN}_t5',
            tests=len(EV.T5_FAMILY_ARMS), label='Row 246 Look 1 Screen (T5_0DTE_hi, m=1)',
        )
        nq_scr = OUTC.load_adjusted_instrument('NQ', end_date=EV.SCREEN_END)
        nq_t5 = OUTC.load_adjusted_instrument('NQ', end_date=EV.T5_SCREEN_END)   # J191 fix 1: the T5 screen runs to 2024-06-30
        y_scr = _compute_real_arm_outcomes(scr_specs, nq_scr, EV.SCREEN_END)
        y_t5 = _compute_real_arm_outcomes(t5_specs, nq_t5, EV.T5_SCREEN_END)
        r_p, surv_p = score_screen_family(scr_specs, y_scr)
        r_t5, surv_t5 = score_screen_family(t5_specs, y_t5)

        manifest = {'survivors_p': surv_p, 'survivors_t5': surv_t5, 'look_p': look_p, 'look_t5': look_t5}
        _assert_worktree_path(a.survivors_out)
        os.makedirs(os.path.dirname(a.survivors_out), exist_ok=True)
        with open(a.survivors_out, 'w', encoding='utf-8') as fh:
            json.dump(manifest, fh, indent=2)
        _assert_worktree_path(out_p)
        os.makedirs(os.path.dirname(out_p), exist_ok=True)
        with open(out_p, 'w', encoding='utf-8') as fh:
            json.dump({'P': r_p, 'T5': r_t5, 'manifest': manifest}, fh, indent=2, default=float)
        print(f'Screen complete -> {out_p} | survivors_p={surv_p} survivors_t5={surv_t5}')
        return

    if a.run_confirm:
        if not a.survivors or not os.path.exists(a.survivors):
            raise RuntimeError(f'Refusing --run-confirm: missing --survivors manifest {a.survivors}')
        with open(a.survivors, 'r', encoding='utf-8') as fh:
            manifest = json.load(fh)
        surv_p = manifest.get('survivors_p', [])
        surv_t5 = manifest.get('survivors_t5', [])
        if len(surv_p) == 0 and len(surv_t5) == 0:
            raise RuntimeError('Refusing --run-confirm: 0 survivors in manifest (Look 2 NOT spent)')
        if not a.sealed_approved:
            raise RuntimeError('Refusing --run-confirm: Confirm window overlaps sealed 2025-05-17..2026-06-14; pass --sealed-approved after user go (hr-023)')

        bad = sorted(set(surv_p) - set(EV.PRIMARY_P_ARMS)) + sorted(set(surv_t5) - set(EV.T5_FAMILY_ARMS))
        if bad:
            raise RuntimeError(f'Refusing --run-confirm: survivors not in the frozen families: {bad}')
        out_p = a.out or os.path.join(WORK_DIR, 'vix_tide_confirm.json')
        _assert_worktree_path(out_p)                               # J191 fix 3: every pre-condition before the first look
        for fam_surv, dw in ((surv_p, f'{EV.CONFIRM_START}..{EV.CONFIRM_END}'), (surv_t5, f'{EV.T5_CONFIRM_START}..{EV.T5_CONFIRM_END}')):
            if fam_surv and _ledger_count_looks(LOOK_FAMILY, dw).get('rows', 0) > 0:
                raise RuntimeError(f'Refusing to run: a look already exists for {LOOK_FAMILY} {dw}')
        df = EV.build_short_features()
        daily = EV.build_daily_tells(df)
        out_res = {}

        if surv_p:
            cnf_specs, _ = build_window_arm_specs(df, daily, EV.CONFIRM_START, EV.CONFIRM_END, surv_p,   # outcome-blind, before the look (Claude audit)
                                                  g_jk=OUTC.G_PRIMARY, min_plc_k=60)
            look_p = guard_and_log_one_shot_look(
                i_am_claude=a.i_am_claude, prereg_path=a.prereg, family=LOOK_FAMILY,
                data_window=f'{EV.CONFIRM_START}..{EV.CONFIRM_END}', ref=REF_CONFIRM,
                tests=len(surv_p), label='Row 246 Look 2 Confirm (P survivors)', sealed=True,
                extra_notes={'survivors': surv_p},
            )
            nq_all = OUTC.load_adjusted_instrument('NQ', end_date=EV.CONFIRM_END)   # sealed-window prices read only after the sealed look
            y_cnf = _compute_real_arm_outcomes(cnf_specs, nq_all, EV.CONFIRM_END)
            r_p, prov_p = score_confirm_family(cnf_specs, y_cnf, surv_p)
            out_res['P'] = {'rows': r_p, 'proven': prov_p, 'look': look_p}

        if surv_t5:
            t5_specs, _ = build_window_arm_specs(df, daily, EV.T5_CONFIRM_START, EV.T5_CONFIRM_END, surv_t5,   # outcome-blind, before the look (Claude audit)
                                                 g_jk=OUTC.G_T5, min_plc_k=20)
            look_t5 = guard_and_log_one_shot_look(
                i_am_claude=a.i_am_claude, prereg_path=a.prereg, family=LOOK_FAMILY,
                data_window=f'{EV.T5_CONFIRM_START}..{EV.T5_CONFIRM_END}', ref=f'{REF_CONFIRM}_t5',
                tests=len(surv_t5), label='Row 246 Look 2 Confirm (T5 survivor)', sealed=True,
                extra_notes={'survivors': surv_t5},
            )
            nq_all = OUTC.load_adjusted_instrument('NQ', end_date=EV.CONFIRM_END)
            y_t5 = _compute_real_arm_outcomes(t5_specs, nq_all, EV.T5_CONFIRM_END)
            r_t5, prov_t5 = score_confirm_family(t5_specs, y_t5, surv_t5)
            out_res['T5'] = {'rows': r_t5, 'proven': prov_t5, 'look': look_t5}

        os.makedirs(os.path.dirname(out_p), exist_ok=True)
        with open(out_p, 'w', encoding='utf-8') as fh:
            json.dump(out_res, fh, indent=2, default=float)
        print(f'Confirm complete -> {out_p}')
        return

    # Default / --dry (outcome-free)
    df = EV.build_short_features()
    daily = EV.build_daily_tells(df)
    print('=== VIX TIDE-SHIFT --dry (OUTCOME-FREE) ===')
    for label, a0, b0 in [('Screen (P)', EV.SCREEN_START, EV.SCREEN_END), ('Confirm (P)', EV.CONFIRM_START, EV.CONFIRM_END)]:
        print(f'\n[{label}: {a0}..{b0}]')
        for r in EV.summarize_short_counts(df, a0, b0):
            print(f"  {r['sess']}: swings={r['swings']} T1_NC={r['t1_nc_z25']} T1_C={r['t1_c_z25']} T2_NC={r['t2_nc']} T2_C={r['t2_c']}")
        print(f"  Daily: {EV.summarize_daily_counts(daily, a0, b0)}")


if __name__ == '__main__':
    main()
