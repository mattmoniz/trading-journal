"""Style tide premise test (row 256 / mining C4): control, P1/P2 tests, bootstrap, Holm, descriptives.

Prereg: docs/STYLE_TIDE_PREMISE_PREREG_20261202.md (sections 3-6).
- Causal 250-day rolling OLS control on same-day index return (ADR20) and |index return|.
- P1: pooled lag-1 autocorrelation of residuals e (series fixed effects, Fisher-z, both-trade days).
- P2: same on non-overlapping 5-session sums of e.
- Joint 20-session date-block bootstrap (3,000 resamples), Holm m=2 at alpha=0.10 (one-sided > 0).
- --synthetic mode: never logs a look and never reads real bars.
- --real mode: logs ONE EXPLORE look via scripts/msm/log_look.mjs BEFORE computing any real return.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from typing import Any

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(HERE, '..', '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import styles as S  # noqa: E402

FAMILY = 'style_tide_20261202'
PREREG_PATH = 'docs/STYLE_TIDE_PREMISE_PREREG_20261202.md'
LOG_LOOK_JS = os.path.join(ROOT_DIR, 'scripts', 'msm', 'log_look.mjs')


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def log_explore_look(data_window: str = '2016-09-01..2022-12-31') -> int:
    """Log ONE EXPLORE look via scripts/msm/log_look.mjs BEFORE computing any real return."""
    payload = {
        'family': FAMILY,
        'dataWindow': data_window,
        'kind': 'EXPLORE',
        'tests': 4,
        'label': 'row 256 C4 style-tide premise P1/P2 (RTH + Globex)',
        'script': 'scripts/style_tide/premise.py',
        'prereg': PREREG_PATH,
    }
    proc = subprocess.run(
        ['node', LOG_LOOK_JS, json.dumps(payload)],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed ({proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}')
    out = json.loads(proc.stdout.strip().splitlines()[-1])   # log_look.mjs prints a 'Connected' line first (crash fixed 12-02)
    return int(out['id'])


def rolling_market_control(df: pd.DataFrame, window: int = 250) -> pd.DataFrame:
    """Section 3: for each (style, root, session), regress r on [1, mkt_ret, |mkt_ret|] over prior 250 days."""
    out_parts = []
    for (style, root, session), g in df.groupby(['style', 'root', 'session'], sort=True):
        g = g.sort_values('trade_date').copy()
        y = g['ret_adr'].to_numpy(dtype=float)
        x1 = g['mkt_ret_adr'].to_numpy(dtype=float)
        x2 = np.abs(x1)
        n = len(g)
        resid = np.full(n, np.nan, dtype=float)

        for t in range(window, n):
            yw = y[t - window : t]
            x1w = x1[t - window : t]
            x2w = x2[t - window : t]
            ok = np.isfinite(yw) & np.isfinite(x1w) & np.isfinite(x2w)
            if ok.sum() < max(30, window // 2):
                continue
            if not (np.isfinite(y[t]) and np.isfinite(x1[t]) and np.isfinite(x2[t])):
                continue
            X = np.column_stack([np.ones(ok.sum()), x1w[ok], x2w[ok]])
            beta, *_ = np.linalg.lstsq(X, yw[ok], rcond=None)
            pred = beta[0] + beta[1] * x1[t] + beta[2] * x2[t]
            resid[t] = y[t] - pred

        g['resid'] = resid
        out_parts.append(g)

    if not out_parts:
        return df.assign(resid=np.nan)
    return pd.concat(out_parts, ignore_index=True)


def _panel_matrices(df: pd.DataFrame, session_filter: str | None = None):
    """Pivot residuals and has_trade into aligned (T, K) arrays ordered by trade_date."""
    sub = df if session_filter is None else df[df['session'] == session_filter]
    sub = sub[sub['resid'].notna()].copy()
    if sub.empty:
        return np.array([]), [], np.empty((0, 0)), np.empty((0, 0), dtype=bool)
    sub['series_id'] = sub['style'] + '|' + sub['root'] + '|' + sub['session']
    piv_e = sub.pivot(index='trade_date', columns='series_id', values='resid').sort_index()
    piv_t = sub.pivot(index='trade_date', columns='series_id', values='has_trade').sort_index().fillna(False)
    dates = piv_e.index.to_numpy()
    cols = list(piv_e.columns)
    E = piv_e.to_numpy(dtype=float)
    T = piv_t.to_numpy(dtype=bool)
    return dates, cols, E, T


def _pooled_fe_lag_corr_pairs(u_list: list[np.ndarray], v_list: list[np.ndarray]) -> tuple[float, float, int]:
    """Pooled lag correlation with series fixed effects across aligned pair lists per series."""
    num = 0.0
    den_u = 0.0
    den_v = 0.0
    n_pairs = 0
    for u, v in zip(u_list, v_list):
        if len(u) < 2:
            continue
        uc = u - np.mean(u)
        vc = v - np.mean(v)
        num += float(np.dot(uc, vc))
        den_u += float(np.dot(uc, uc))
        den_v += float(np.dot(vc, vc))
        n_pairs += len(u)
    if den_u <= 0.0 or den_v <= 0.0 or n_pairs < 3:
        return 0.0, 0.0, n_pairs
    rho = float(np.clip(num / math.sqrt(den_u * den_v), -0.999999, 0.999999))
    z = float(np.arctanh(rho))
    return rho, z, n_pairs


def compute_p1_from_arrays(E: np.ndarray, T: np.ndarray, lag: int = 1) -> tuple[float, float, int]:
    """P1: pooled lag-k autocorrelation of e with series FE on both-trade days."""
    if E.shape[0] <= lag or E.shape[1] == 0:
        return 0.0, 0.0, 0
    K = E.shape[1]
    u_list, v_list = [], []
    for k in range(K):
        ek = E[:, k]
        tk = T[:, k]
        ok = np.isfinite(ek[:-lag]) & np.isfinite(ek[lag:]) & tk[:-lag] & tk[lag:]
        if np.any(ok):
            u_list.append(ek[:-lag][ok])
            v_list.append(ek[lag:][ok])
    return _pooled_fe_lag_corr_pairs(u_list, v_list)


def compute_p2_from_arrays(E: np.ndarray, T: np.ndarray, week_len: int = 5) -> tuple[float, float, int]:
    """P2: pooled lag-1 autocorrelation on non-overlapping 5-session sums of e."""
    n_days, K = E.shape
    n_weeks = n_days // week_len
    if n_weeks < 2 or K == 0:
        return 0.0, 0.0, 0
    n_use = n_weeks * week_len
    Ew = E[:n_use].reshape(n_weeks, week_len, K)
    Tw = T[:n_use].reshape(n_weeks, week_len, K)
    # Sum finite residuals in each 5-day block; require at least 1 finite day and >=1 trade
    valid_day = np.isfinite(Ew)
    has_fin = np.any(valid_day, axis=1)
    has_tr = np.any(Tw & valid_day, axis=1)
    W = np.where(has_fin, np.nansum(Ew, axis=1), np.nan)

    u_list, v_list = [], []
    for k in range(K):
        wk = W[:, k]
        tk = has_tr[:, k]
        ok = np.isfinite(wk[:-1]) & np.isfinite(wk[1:]) & tk[:-1] & tk[1:]
        if np.any(ok):
            u_list.append(wk[:-1][ok])
            v_list.append(wk[1:][ok])
    return _pooled_fe_lag_corr_pairs(u_list, v_list)


def joint_block_bootstrap(
    E: np.ndarray,
    T: np.ndarray,
    block_len: int = 20,
    n_boot: int = 3000,
    seed: int = 20261202,
) -> dict[str, Any]:
    """Joint 20-session date-block bootstrap keeping intra-block lag structure."""
    n_days, K = E.shape
    if n_days < block_len or K == 0:
        raise ValueError(f'Not enough days ({n_days}) for block_len={block_len}')

    rho1_obs, z1_obs, n1 = compute_p1_from_arrays(E, T, lag=1)
    rho2_obs, z2_obs, n2 = compute_p2_from_arrays(E, T, week_len=5)

    # Non-overlapping 20-session blocks (moving blocks of length 20 also valid; moving blocks use all start indices)
    max_start = n_days - block_len
    n_blocks = int(math.ceil(n_days / block_len))
    rng = np.random.default_rng(seed)

    # Precompute week sums inside each candidate block of length 20 (4 weeks of 5 days)
    n_subweeks = block_len // 5  # 4

    z1_boot = np.empty(n_boot, dtype=float)
    z2_boot = np.empty(n_boot, dtype=float)

    for b in range(n_boot):
        starts = rng.integers(0, max_start + 1, size=n_blocks)
        # P1: collect intra-block lag-1 pairs across all sampled blocks
        u1_all = [[] for _ in range(K)]
        v1_all = [[] for _ in range(K)]
        # P2: collect intra-block lag-1 week pairs across all sampled blocks
        u2_all = [[] for _ in range(K)]
        v2_all = [[] for _ in range(K)]

        for s0 in starts:
            Eb = E[s0 : s0 + block_len]
            Tb = T[s0 : s0 + block_len]
            # P1 intra-block pairs
            ok1 = np.isfinite(Eb[:-1]) & np.isfinite(Eb[1:]) & Tb[:-1] & Tb[1:]
            # P2 intra-block week sums
            Ebw = Eb[: n_subweeks * 5].reshape(n_subweeks, 5, K)
            Tbw = Tb[: n_subweeks * 5].reshape(n_subweeks, 5, K)
            fin_bw = np.isfinite(Ebw)
            has_fin_w = np.any(fin_bw, axis=1)
            has_tr_w = np.any(Tbw & fin_bw, axis=1)
            Wb = np.where(has_fin_w, np.nansum(Ebw, axis=1), np.nan)
            ok2 = np.isfinite(Wb[:-1]) & np.isfinite(Wb[1:]) & has_tr_w[:-1] & has_tr_w[1:]

            for k in range(K):
                m1 = ok1[:, k]
                if np.any(m1):
                    u1_all[k].append(Eb[:-1, k][m1])
                    v1_all[k].append(Eb[1:, k][m1])
                m2 = ok2[:, k]
                if np.any(m2):
                    u2_all[k].append(Wb[:-1, k][m2])
                    v2_all[k].append(Wb[1:, k][m2])

        u1_cat = [np.concatenate(x) if x else np.empty(0) for x in u1_all]
        v1_cat = [np.concatenate(x) if x else np.empty(0) for x in v1_all]
        _, z1_boot[b], _ = _pooled_fe_lag_corr_pairs(u1_cat, v1_cat)

        u2_cat = [np.concatenate(x) if x else np.empty(0) for x in u2_all]
        v2_cat = [np.concatenate(x) if x else np.empty(0) for x in v2_all]
        _, z2_boot[b], _ = _pooled_fe_lag_corr_pairs(u2_cat, v2_cat)

    se1 = float(np.std(z1_boot, ddof=1))
    se2 = float(np.std(z2_boot, ddof=1))
    p1 = 1.0 - norm_cdf(z1_obs / se1) if se1 > 0 else 1.0
    p2 = 1.0 - norm_cdf(z2_obs / se2) if se2 > 0 else 1.0

    # Holm step-down for m = 2 (one-sided alpha = 0.10)
    if p1 <= p2:
        p1_h = min(1.0, 2.0 * p1)
        p2_h = min(1.0, max(p1_h, p2))
    else:
        p2_h = min(1.0, 2.0 * p2)
        p1_h = min(1.0, max(p2_h, p1))

    # MDE at 80% power, one-sided alpha=0.05 (z_alpha=1.645, z_beta=0.842 -> 2.487 * se)
    mde1 = float(np.tanh(2.487 * se1)) if se1 > 0 else 1.0
    mde2 = float(np.tanh(2.487 * se2)) if se2 > 0 else 1.0

    return {
        'n_days': int(n_days),
        'n_series': int(K),
        'P1': {
            'rho': rho1_obs,
            'fisher_z': z1_obs,
            'boot_se_z': se1,
            'p_raw': p1,
            'p_holm': p1_h,
            'pass_010': bool(p1_h < 0.10),
            'n_pairs': n1,
            'mde_rho_80': mde1,
        },
        'P2': {
            'rho': rho2_obs,
            'fisher_z': z2_obs,
            'boot_se_z': se2,
            'p_raw': p2,
            'p_holm': p2_h,
            'pass_010': bool(p2_h < 0.10),
            'n_pairs': n2,
            'mde_rho_80': mde2,
        },
    }


def compute_descriptives(df: pd.DataFrame) -> dict[str, Any]:
    """Section 4 descriptives (0 tests): per style, per root, per session, halves, lag 2-5, sign persistence."""
    sub = df[df['resid'].notna()].copy()
    if sub.empty:
        return {}

    def _lag1_sign_persist(g: pd.DataFrame) -> dict[str, Any]:
        _, _, E, T = _panel_matrices(g)
        rho1, z1, n1 = compute_p1_from_arrays(E, T, lag=1)
        # Sign persistence share on both-trade days
        same_sign = 0
        tot_sign = 0
        for k in range(E.shape[1]):
            ok = np.isfinite(E[:-1, k]) & np.isfinite(E[1:, k]) & T[:-1, k] & T[1:, k]
            if np.any(ok):
                s0 = np.sign(E[:-1, k][ok])
                s1 = np.sign(E[1:, k][ok])
                nz = (s0 != 0) & (s1 != 0)
                same_sign += int(np.sum(s0[nz] == s1[nz]))
                tot_sign += int(np.sum(nz))
        return {
            'rho1': rho1,
            'n_pairs': n1,
            'sign_persist_share': (same_sign / tot_sign) if tot_sign > 0 else np.nan,
        }

    desc: dict[str, Any] = {
        'by_session': {s: _lag1_sign_persist(g) for s, g in sub.groupby('session')},
        'by_style': {s: _lag1_sign_persist(g) for s, g in sub.groupby('style')},
        'by_root': {r: _lag1_sign_persist(g) for r, g in sub.groupby('root')},
        'halves': {
            '2016_2019': _lag1_sign_persist(sub[sub['trade_date'] <= '2019-12-31']),
            '2020_2022': _lag1_sign_persist(sub[sub['trade_date'] >= '2020-01-01']),
        },
        'lags_2_to_5': {},
    }
    _, _, E_all, T_all = _panel_matrices(sub)
    for lag in (2, 3, 4, 5):
        rho_k, _, n_k = compute_p1_from_arrays(E_all, T_all, lag=lag)
        desc['lags_2_to_5'][f'lag_{lag}'] = {'rho': rho_k, 'n_pairs': n_k}
    return desc


def generate_synthetic_bars(
    n_days: int = 600,
    seed: int = 42,
    phi_s1: float = 0.0,
    sigma_bar: float = 0.0005,
    base_px: float = 10000.0,
) -> pd.DataFrame:
    """Generate synthetic 1m RTH bars (09:30-15:59 ET) for validation (no real bars touched).

    When phi_s1 == 0.0: pure i.i.d. Gaussian random-walk 1m returns.
    When phi_s1 > 0.0: plants a persistent AR(1) regime (phi = phi_s1) in daily
    mean-reversion strength so S1 (fade extension) has persistent daily profitability.
    """
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range('2017-01-02', periods=n_days)
    bars_per_day = 390  # 09:30..15:59 ET

    # Daily AR(1) mean-reversion state for planted persistence test
    mr_state = np.zeros(n_days, dtype=float)
    if phi_s1 != 0.0:
        eps_state = rng.normal(0.0, 1.0, size=n_days)
        for d in range(1, n_days):
            mr_state[d] = phi_s1 * mr_state[d - 1] + eps_state[d]

    all_ts = []
    all_o = []
    all_h = []
    all_l = []
    all_c = []
    all_v = []
    all_td = []

    px = base_px
    for d_idx, td in enumerate(dates):
        t0 = pd.Timestamp(td.strftime('%Y-%m-%d 09:30:00'), tz='America/New_York').tz_convert('UTC')
        ts_day = pd.date_range(t0, periods=bars_per_day, freq='1min')

        r = rng.normal(0.0, sigma_bar, size=bars_per_day)
        if phi_s1 != 0.0:
            # Planted AR(1) phi=phi_s1 regime on 60m mean-reversion:
            # when mr_state[d] > 0, extensions from the 60m mean revert (S1 pays);
            # when mr_state[d] < 0, extensions continue (S1 loses).
            log_p = np.empty(bars_per_day, dtype=float)
            cur_lp = 0.0
            scale_60 = sigma_bar * math.sqrt(60.0)
            beta_mr = 0.25 * mr_state[d_idx]
            for i in range(bars_per_day):
                if i >= 60:
                    mean_60 = float(np.mean(log_p[i - 60 : i]))
                    z_60 = np.clip((cur_lp - mean_60) / scale_60, -4.0, 4.0)
                    r[i] = r[i] - beta_mr * sigma_bar * z_60
                cur_lp += r[i]
                log_p[i] = cur_lp

        c_day = px * np.exp(np.cumsum(r))
        o_day = np.empty(bars_per_day, dtype=float)
        o_day[0] = px
        o_day[1:] = c_day[:-1]
        wick = np.abs(rng.normal(0.0, sigma_bar * 0.4, size=bars_per_day)) * o_day
        h_day = np.maximum(o_day, c_day) + wick
        l_day = np.minimum(o_day, c_day) - wick
        v_day = rng.integers(100, 1000, size=bars_per_day)
        px = float(c_day[-1])

        all_ts.append(ts_day)
        all_o.append(o_day)
        all_h.append(h_day)
        all_l.append(l_day)
        all_c.append(c_day)
        all_v.append(v_day)
        all_td.append(np.full(bars_per_day, td.to_datetime64(), dtype='datetime64[us]'))

    idx = pd.DatetimeIndex(np.concatenate(all_ts), name='ts_utc')
    df = pd.DataFrame(
        {
            'open': np.concatenate(all_o),
            'high': np.concatenate(all_h),
            'low': np.concatenate(all_l),
            'close': np.concatenate(all_c),
            'volume': np.concatenate(all_v),
            'trade_date': np.concatenate(all_td),
            'contract': 'SYNTH',
            'roll': False,
        },
        index=idx,
    )
    adr = S.adr20_by_session(df)
    df = df.join(adr, on='trade_date')
    df = df[df['adr20'].notna() & (df['adr20'] > 0)].copy()
    et = df.index.tz_convert('America/New_York')
    m = (et.hour * 60 + et.minute).to_numpy(dtype=np.int16)
    df['et_min'] = m
    df['session'] = 'RTH'
    return df


def run_premise(df_styles: pd.DataFrame, n_boot: int = 3000, seed: int = 20261202) -> dict[str, Any]:
    """Run rolling 250-day control, P1/P2 bootstrap tests (per session), and descriptives."""
    ctrl = rolling_market_control(df_styles, window=250)
    results: dict[str, Any] = {'sessions': {}, 'descriptives': compute_descriptives(ctrl)}
    for sess in sorted(ctrl['session'].unique()):
        _, _, E, T = _panel_matrices(ctrl, session_filter=sess)
        if E.shape[0] >= 20 and E.shape[1] > 0:
            results['sessions'][sess] = joint_block_bootstrap(E, T, block_len=20, n_boot=n_boot, seed=seed)
    # Claude audit (J208 open question 1): ONE Holm family m = 4 across {P1, P2} x {RTH, GLOBEX} at 0.10 (stricter than per-session m = 2;
    # Globex is a full test, hr-002). The per-session 'p_holm' fields from joint_block_bootstrap are superseded by 'p_holm_m4'.
    raw = [(sess, t, results['sessions'][sess][t]['p_raw']) for sess in results['sessions'] for t in ('P1', 'P2')]
    order = sorted(range(len(raw)), key=lambda i: raw[i][2])
    m, run = len(raw), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * raw[i][2]))
        sess, t, _ = raw[i]
        results['sessions'][sess][t]['p_holm_m4'] = run
        results['sessions'][sess][t]['pass_holm_m4_010'] = bool(run <= 0.10)
    results['holm_family'] = f'm = {m} across P1/P2 x sessions, alpha 0.10 one-sided'
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--synthetic', action='store_true', help='Run on synthetic random-walk bars (never logs a look, never reads real bars)')
    mode.add_argument('--real', action='store_true', help='Run preregistered explore test on real 2016-2022 bars (logs ONE explore look first)')
    ap.add_argument('--n-days', type=int, default=700, help='Days for --synthetic')
    ap.add_argument('--phi', type=float, default=0.0, help='Planted AR(1) phi for --synthetic')
    ap.add_argument('--n-boot', type=int, default=3000, help='Bootstrap resamples')
    ap.add_argument('--seed', type=int, default=20261202)
    ap.add_argument('--out', type=str, default=None)
    ap.add_argument('--reuse-look-id', type=int, default=None, help='Reuse an already-logged look of this family (crash before any outcome)')
    args = ap.parse_args()

    if args.synthetic:
        dfs = []
        for idx_r, root in enumerate(S.ALL_ROOTS):
            syn = generate_synthetic_bars(n_days=args.n_days, seed=args.seed + idx_r, phi_s1=args.phi)
            dfs.append(S.compute_styles_for_bars(syn, root=root, count_only=False))
        df_styles = pd.concat(dfs, ignore_index=True)
        res = run_premise(df_styles, n_boot=args.n_boot, seed=args.seed)
        res['mode'] = 'synthetic'
        res['phi'] = args.phi
    else:
        if args.reuse_look_id:
            # the first --real run logged look 799 and crashed parsing its id BEFORE loading any real bar; reuse it, never log twice
            import subprocess as _sp
            env = dict(os.environ)
            for line in open(os.path.join(ROOT_DIR, '.env')):
                if line.startswith('DB_PASSWORD='):
                    env['PGPASSWORD'] = line.strip().split('=', 1)[1]
            r = _sp.run(['psql', '-h', 'localhost', '-U', 'trader', '-d', 'trading_journal', '-At', '-c',
                         f"SELECT family, tests FROM research_looks WHERE id = {int(args.reuse_look_id)}"], capture_output=True, text=True, env=env)
            if r.stdout.strip() != 'style_tide_20261202|4':
                raise SystemExit(f'REFUSED: look {args.reuse_look_id} is not this family with tests=4 ({r.stdout.strip()!r})')
            look_id = int(args.reuse_look_id)
        else:
            look_id = log_explore_look()
        dfs = []
        for root in S.ALL_ROOTS:
            bars = S.load_root_bars(root, S.DEFAULT_DATE_FROM, S.DEFAULT_DATE_TO)
            dfs.append(S.compute_styles_for_bars(bars, root=root, count_only=False))
            del bars
        df_styles = pd.concat(dfs, ignore_index=True)
        res = run_premise(df_styles, n_boot=args.n_boot, seed=args.seed)
        res['mode'] = 'real'
        res['look_id'] = look_id

    txt = json.dumps(res, indent=2, default=str)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, 'w') as f:
            f.write(txt + '\n')
    print(txt)


if __name__ == '__main__':
    main()
