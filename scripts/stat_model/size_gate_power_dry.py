"""Synthetic power DRY for row 239 (docs/STAT_MODEL_V3_SIZE_GATE_FORWARD_PREREG_20261201.md section 9 H).
Uses NQ walk-forward candidates 2019-12..2026-11, as-of T5A forecasts (t5a_preds_NQ.pred_model),
and labels ONLY through train_v3.shuffle_within_hour (logged tests = 0). Never runs the frozen rule on real spent outcomes.

Three non-overlapping 500-session blocks x 10 seeds per level:
  N0: shuffle only
  N1: size-independent +a R on sign(s) so U's REALISTIC net = +0.02 R
  M1-M4: mechanism swap plant (with prob eps per event, v3's side gets the better of the two sides' R in all bands);
         eps set so U's gross gain = +0.015 R (x1), then x2, x3, x4.

Writes scratch/stat_model/v3/size_gate_power_dry.json.
Usage: scratch/.venv/bin/python scripts/stat_model/size_gate_power_dry.py"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'next_tests'))
import train_v3 as V3  # noqa: E402
import forward_shadow_v3 as FSV3  # noqa: E402
import common as NC  # noqa: E402

V = V3.V
N_SEEDS = 10
N_C_DRAWS = 200
BLOCK_LEN = 500
SEED_BASE = 1201
SEED_C = 23991


def _compute_pct60_and_c_probs(P):
    """Compute causal pct60 and trailing-60-session hour-matched C keep probabilities on walk-forward events."""
    P = P.sort_values(['trade_date', 'decision_ts']).reset_index(drop=True)
    sessions = np.array(sorted(P.trade_date.astype(str).unique()))
    td_str = P.trade_date.astype(str).to_numpy()
    sidx = np.searchsorted(sessions, td_str)
    lo_all = np.searchsorted(sidx, sidx - V.TRAIL_SESSIONS, side='left')

    fc = P.pred_model.to_numpy(float)
    n = len(P)
    pct60 = np.full(n, np.nan, float)
    for j in range(n):
        if not np.isfinite(fc[j]):
            continue
        w = fc[lo_all[j]:j]
        w = w[np.isfinite(w)]
        if len(w) > 0:
            pct60[j] = float(np.sum(w < fc[j]) / len(w))

    et_ts = pd.to_datetime(P.decision_ts, utc=True).dt.tz_convert('America/New_York')
    hm = (et_ts.dt.hour * 60 + et_ts.dt.minute).to_numpy(int)
    hr = et_ts.dt.hour.to_numpy(int)
    is_struct = ((hm >= 900) & (hm < 1020)) | ((hm >= 1080) & (hm < 1110))
    is_cand = np.isfinite(P.thr.to_numpy(float)) & (np.abs(P.s.to_numpy(float)) >= P.thr.to_numpy(float))
    keep_G = np.isfinite(fc) & np.isfinite(pct60) & (pct60 >= 0.5)

    n_sess = len(sessions)
    cand_sh = np.zeros((n_sess, 24), dtype=float)
    gate_sh = np.zeros((n_sess, 24), dtype=float)
    for i in range(n):
        if is_cand[i]:
            cand_sh[sidx[i], hr[i]] += 1.0
            if keep_G[i]:
                gate_sh[sidx[i], hr[i]] += 1.0
    cand_cs = np.vstack([np.zeros((1, 24)), np.cumsum(cand_sh, axis=0)])
    gate_cs = np.vstack([np.zeros((1, 24)), np.cumsum(gate_sh, axis=0)])

    c_probs = np.zeros(n, dtype=float)
    for i in range(n):
        if is_struct[i] or not is_cand[i]:
            continue
        si = sidx[i]
        s_lo = max(0, si - V.TRAIL_SESSIONS)
        cc = cand_cs[si, hr[i]] - cand_cs[s_lo, hr[i]]
        gc = gate_cs[si, hr[i]] - gate_cs[s_lo, hr[i]]
        if cc > 0:
            c_probs[i] = gc / cc
        else:
            ct = cand_cs[si].sum() - cand_cs[s_lo].sum()
            gt = gate_cs[si].sum() - gate_cs[s_lo].sum()
            c_probs[i] = (gt / ct) if ct > 0 else 0.5

    P['pct60'] = pct60
    P['keep_G'] = keep_G
    P['c_prob'] = c_probs
    P['is_cand'] = is_cand
    return P, sessions


def _eval_one_block(cand_df, r_real_long, r_real_short, r_gross_long, r_gross_short, ex_long, ex_short, rng_c):
    """Run G, U, U*, and 200 C draws on a candidate-filtered 500-session block."""
    n = len(cand_df)
    dec_us = cand_df.dec_us.to_numpy(np.int64)
    s_arr = cand_df.s.to_numpy(float)
    thr_arr = cand_df.thr.to_numpy(float)
    td_arr = cand_df.td_str.to_numpy()
    keep_g = cand_df.keep_G.to_numpy(bool)
    has_fc = np.isfinite(cand_df.pct60.to_numpy(float))
    c_prob = cand_df.c_prob.to_numpy(float)
    v3_side = np.where(s_arr >= 0, 1, -1)

    # Build fast (dec_us, side) -> t_exit_us dict and aligned outcome arrays
    exits = {}
    r_real_v3 = np.where(v3_side == 1, r_real_long, r_real_short)
    r_gross_v3 = np.where(v3_side == 1, r_gross_long, r_gross_short)
    for i in range(n):
        d = int(dec_us[i])
        if np.isfinite(ex_long[i]):
            exits[(d, 1)] = int(ex_long[i])
        if np.isfinite(ex_short[i]):
            exits[(d, -1)] = int(ex_short[i])

    f_u, _, _ = FSV3.run_stream(dec_us, s_arr, thr_arr, np.ones(n, dtype=bool), exits)
    f_u_star = f_u & has_fc
    f_g, _, _ = FSV3.run_stream(dec_us, s_arr, thr_arr, keep_g, exits)

    r_g = r_real_v3[f_g]
    d_g = td_arr[f_g]
    r_us = r_real_v3[f_u_star]
    d_us = td_arr[f_u_star]
    r_u = r_real_v3[f_u]

    ci_i = NC.mean_ci(r_g, d_g, block=5, n=5000, seed=1201)
    diff_ii = NC.diff_ci((r_g, d_g, None), (r_us, d_us, None), block=5, n=5000, seed=1201)

    c_means = np.empty(N_C_DRAWS, dtype=float)
    for k in range(N_C_DRAWS):
        km = rng_c.random(n) < c_prob
        f_c, _, _ = FSV3.run_stream(dec_us, s_arr, thr_arr, km, exits)
        c_means[k] = float(np.nanmean(r_real_v3[f_c])) if f_c.any() else np.nan

    g_mean = float(ci_i['mean'])
    u_mean = float(np.nanmean(r_u)) if f_u.any() else np.nan
    u_gross = float(np.nanmean(r_gross_v3[f_u])) if f_u.any() else np.nan
    c_med = float(np.nanmedian(c_means))
    p_i = float(ci_i['p'])
    diff_val = float(diff_ii['diff'])

    return {
        'n_G': int(f_g.sum()),
        'n_U': int(f_u.sum()),
        'mean_G': g_mean,
        'mean_U': u_mean,
        'u_gross': u_gross,
        'g_minus_u': g_mean - u_mean,
        'diff_G_Ustar': diff_val,
        'p_i': p_i,
        'pass_i': bool(np.isfinite(p_i) and p_i < 0.10),
        'pass_ii': bool(np.isfinite(diff_val) and diff_val > 0),
        'PASS': bool(np.isfinite(p_i) and p_i < 0.10 and np.isfinite(diff_val) and diff_val > 0),
        'SIZE': bool(np.isfinite(c_med) and g_mean > c_med),
    }


def main():
    look = V3.log_look('NQ', 'size_gate_v3 synthetic power DRY (9 H)', 0, script='scripts/stat_model/size_gate_power_dry.py')
    ev, F = V3.load('NQ')
    L = V3.load_labels('NQ', ev, V.adr_cost(ev))

    v3p = pd.read_parquet(os.path.join(V3.OUT, 'v3_preds_NQ_describe_full.parquet'),
                          columns=['eid', 'trade_date', 'decision_ts', 's', 'thr'])
    t5p = pd.read_parquet(os.path.join(V3.OUT, 't5a_preds_NQ.parquet'), columns=['eid', 'pred_model'])
    P = v3p.merge(t5p, on='eid', how='left')
    P, sessions = _compute_pct60_and_c_probs(P)

    # Three non-overlapping 500-session blocks (after 60-session warm-up)
    assert len(sessions) >= 60 + 3 * BLOCK_LEN, f'not enough sessions: {len(sessions)}'
    start_idx = len(sessions) - 3 * BLOCK_LEN
    blocks = [sessions[start_idx + k * BLOCK_LEN: start_idx + (k + 1) * BLOCK_LEN] for k in range(3)]
    block_sets = [set(b) for b in blocks]

    cand = P[P.is_cand].copy()
    cand['td_str'] = cand.trade_date.astype(str)
    cand['dec_us'] = pd.DatetimeIndex(cand.decision_ts).as_unit('us').asi8

    # Generate 10 shuffled label datasets via train_v3.shuffle_within_hour
    shuffled = []
    for si in range(N_SEEDS):
        Ls = V3.shuffle_within_hour(L, F, plant=0.0, seed=SEED_BASE + si)
        # Index by (eid, side, band) for fast lookup on candidates
        cand_eids = set(cand.eid.to_numpy(np.int64))
        Ls = Ls[Ls.eid.isin(cand_eids)].copy()
        lr = Ls[Ls.band == 'REALISTIC']
        ls = Ls[Ls.band == 'STRESS']
        lr1 = lr[lr.side == 1].set_index('eid')
        lr_1 = lr[lr.side == -1].set_index('eid')
        ls1 = ls[ls.side == 1].set_index('eid')
        ls_1 = ls[ls.side == -1].set_index('eid')
        eids = cand.eid.to_numpy(np.int64)
        shuffled.append({
            'r_real_1': lr1.R.reindex(eids).to_numpy(float),
            'r_real_m1': lr_1.R.reindex(eids).to_numpy(float),
            'r_gross_1': lr1.R_gross.reindex(eids).to_numpy(float),
            'r_gross_m1': lr_1.R_gross.reindex(eids).to_numpy(float),
            'ex_1': ls1.t_exit_us.reindex(eids).to_numpy(float),
            'ex_m1': ls_1.t_exit_us.reindex(eids).to_numpy(float),
        })

    # Calibrate N1 (+a R on sign(s)) and M1 (eps for +0.015 R gross gain on U) from N0
    n0_u_means = []
    swap_gains = []
    v3_side_cand = np.where(cand.s.to_numpy(float) >= 0, 1, -1)
    for sh in shuffled:
        r_v3 = np.where(v3_side_cand == 1, sh['r_real_1'], sh['r_real_m1'])
        rg_v3 = np.where(v3_side_cand == 1, sh['r_gross_1'], sh['r_gross_m1'])
        rg_best = np.maximum(sh['r_gross_1'], sh['r_gross_m1'])
        for bset in block_sets:
            m = cand.td_str.isin(bset).to_numpy()
            cb = cand[m].reset_index(drop=True)
            exits = {}
            d_arr = cb.dec_us.to_numpy(np.int64)
            ex1, exm1 = sh['ex_1'][m], sh['ex_m1'][m]
            for i in range(len(cb)):
                if np.isfinite(ex1[i]):
                    exits[(int(d_arr[i]), 1)] = int(ex1[i])
                if np.isfinite(exm1[i]):
                    exits[(int(d_arr[i]), -1)] = int(exm1[i])
            fu, _, _ = FSV3.run_stream(d_arr, cb.s.to_numpy(float), cb.thr.to_numpy(float), np.ones(len(cb), dtype=bool), exits)
            n0_u_means.append(float(np.nanmean(r_v3[m][fu])))
            swap_gains.append(float(np.nanmean((rg_best[m] - rg_v3[m])[fu])))

    a_n1 = 0.02 - float(np.mean(n0_u_means))
    eps_m1 = 0.015 / float(np.mean(swap_gains))

    levels = [
        ('N0', 'shuffle', 0.0, 0.0),
        ('N1', 'size_indep', a_n1, 0.0),
        ('M1', 'mech_x1', 0.0, min(1.0, 1.0 * eps_m1)),
        ('M2', 'mech_x2', 0.0, min(1.0, 2.0 * eps_m1)),
        ('M3', 'mech_x3', 0.0, min(1.0, 3.0 * eps_m1)),
        ('M4', 'mech_x4', 0.0, min(1.0, 4.0 * eps_m1)),
    ]

    summary_rows = []
    for lname, lkind, a_add, eps_swap in levels:
        runs = []
        for si, sh in enumerate(shuffled):
            r1 = sh['r_real_1'].copy()
            rm1 = sh['r_real_m1'].copy()
            rg1 = sh['r_gross_1'].copy()
            rgm1 = sh['r_gross_m1'].copy()
            ex1 = sh['ex_1'].copy()
            exm1 = sh['ex_m1'].copy()

            if a_add != 0.0:
                r1 = np.where(v3_side_cand == 1, r1 + a_add, r1)
                rm1 = np.where(v3_side_cand == -1, rm1 + a_add, rm1)

            if eps_swap > 0.0:
                rng_sw = np.random.default_rng(SEED_BASE + 5000 + si)
                sw = rng_sw.random(len(cand)) < eps_swap
                # Swap sides where v3's side had the worse gross R (so v3's side gets the better R in all bands)
                worse_long = (v3_side_cand == 1) & (rgm1 > rg1)
                worse_short = (v3_side_cand == -1) & (rg1 > rgm1)
                do_sw = sw & (worse_long | worse_short)
                r1_n = np.where(do_sw, rm1, r1)
                rm1_n = np.where(do_sw, r1, rm1)
                rg1_n = np.where(do_sw, rgm1, rg1)
                rgm1_n = np.where(do_sw, rg1, rgm1)
                ex1_n = np.where(do_sw, exm1, ex1)
                exm1_n = np.where(do_sw, ex1, exm1)
                r1, rm1, rg1, rgm1, ex1, exm1 = r1_n, rm1_n, rg1_n, rgm1_n, ex1_n, exm1_n

            for bi, bset in enumerate(block_sets):
                m = cand.td_str.isin(bset).to_numpy()
                cb = cand[m].reset_index(drop=True)
                rng_c = np.random.default_rng(SEED_C + si * 10 + bi)
                runs.append(_eval_one_block(cb, r1[m], rm1[m], rg1[m], rgm1[m], ex1[m], exm1[m], rng_c))

        df_r = pd.DataFrame(runs)
        row = {
            'level': lname,
            'kind': lkind,
            'a_R': round(a_add, 5),
            'eps_swap': round(eps_swap, 5),
            'runs': len(df_r),
            'P_i': round(float(df_r.pass_i.mean()), 4),
            'P_ii': round(float(df_r.pass_ii.mean()), 4),
            'P_PASS': round(float(df_r.PASS.mean()), 4),
            'P_SIZE': round(float(df_r.SIZE.mean()), 4),
            'mean_N_G': round(float(df_r.n_G.mean()), 1),
            'mean_G_minus_U': round(float(df_r.g_minus_u.mean()), 5),
            'mean_U': round(float(df_r.mean_U.mean()), 5),
            'mean_U_gross': round(float(df_r.u_gross.mean()), 5),
        }
        summary_rows.append(row)
        print(json.dumps(row), flush=True)

    mde_mult = None
    for idx_m, r in enumerate([x for x in summary_rows if x['level'].startswith('M')], 1):
        if r['P_PASS'] >= 0.8:
            mde_mult = idx_m
            break

    m1_p_pass = next(x['P_PASS'] for x in summary_rows if x['level'] == 'M1')
    out = {
        'look': look,
        'prereg': 'docs/STAT_MODEL_V3_SIZE_GATE_FORWARD_PREREG_20261201.md',
        'register_row': 239,
        'blocks': [[str(b[0])[:10], str(b[-1])[:10], len(b)] for b in blocks],
        'seeds_per_block': N_SEEDS,
        'calibration': {'a_N1': a_n1, 'eps_M1': eps_m1, 'n0_mean_U': float(np.mean(n0_u_means)), 'mean_swap_gain': float(np.mean(swap_gains))},
        'MDE_multiple': mde_mult,
        'upgrade_to_test': bool(m1_p_pass >= 0.5),
        'levels': summary_rows,
    }
    out_p = os.path.join(V3.OUT, 'size_gate_power_dry.json')
    assert not os.path.islink(out_p), f'refusing to write through symlink: {out_p}'
    with open(out_p + '.tmp', 'w') as fh:
        json.dump(out, fh, indent=1)
    os.replace(out_p + '.tmp', out_p)
    print(json.dumps({'MDE_multiple': mde_mult, 'upgrade_to_test': out['upgrade_to_test'], 'out': out_p}))


if __name__ == '__main__':
    main()
