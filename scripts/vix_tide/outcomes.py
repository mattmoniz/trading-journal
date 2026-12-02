#!/usr/bin/env python3
"""Outcome computation, stratified jackknife, placebo, and multiplicity for row 246.

WARNING: Real-data outcome functions here must ONLY be called inside a ledger-logged
look (--run-screen / --run-confirm) or on synthetic returns (--synthetic-check).
Reuses scripts/lib/jackknife.jackknife_from_loo (hr-022) and features_htf.adjusted.
"""
import os
import sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (
    HERE,
    os.path.join(ROOT, 'scripts', 'lib'),
    os.path.join(ROOT, 'scripts', 'stat_model'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import events as EV  # noqa: E402
import features_htf as HTF  # noqa: E402
import jackknife as JK  # noqa: E402

BH_ALPHA = 0.10
HOLM_ALPHA = 0.10
PLACEBO_SHIFTS = 200
PLACEBO_SEED = 246001
G_PRIMARY = 20
G_T5 = 10


def bh_fdr(pvals, alpha=BH_ALPHA):
    """Benjamini-Hochberg step-up FDR across a dict {arm: p_one}; missing/NaN -> 1.0."""
    clean = {k: (1.0 if v is None or not np.isfinite(v) else float(v)) for k, v in pvals.items()}
    m = len(clean)
    if m == 0:
        return {}
    order = sorted(clean.items(), key=lambda kv: kv[1])
    q_vals = np.empty(m, dtype=np.float64)
    running_min = 1.0
    for i in range(m - 1, -1, -1):
        rank = i + 1
        q = min(1.0, order[i][1] * m / rank)
        running_min = min(running_min, q)
        q_vals[i] = running_min
    return {order[i][0]: (order[i][1], float(q_vals[i]), bool(q_vals[i] <= alpha)) for i in range(m)}


def holm_bonferroni(pvals, alpha=HOLM_ALPHA):
    """Holm step-down across a dict {arm: p_one}; missing/NaN -> 1.0."""
    clean = {k: (1.0 if v is None or not np.isfinite(v) else float(v)) for k, v in pvals.items()}
    m = len(clean)
    if m == 0:
        return {}
    order = sorted(clean.items(), key=lambda kv: kv[1])
    out = {}
    running_max = 0.0
    for i, (k, p) in enumerate(order):
        adj = min(1.0, max(running_max, (m - i) * p))
        running_max = adj
        out[k] = (p, float(adj), bool(adj <= alpha))
    return out


class ArmEvaluator:
    """Linear weight evaluator for stratified contrast, LOO jackknife, halves, sides, and placebo."""

    def __init__(self, ev_td_local, ev_side, ev_vol, ev_blk2h, ev_nc, n_days_win, G_jk,
                 shift_nc_mat=None, shift_vol_mat=None, use_blk2h=True, require_min_side_nc=100):
        self._init_args = dict(ev_td_local=ev_td_local, ev_side=ev_side, ev_vol=ev_vol, ev_blk2h=ev_blk2h, ev_nc=ev_nc, n_days_win=n_days_win,
                               G_jk=G_jk, shift_nc_mat=shift_nc_mat, shift_vol_mat=shift_vol_mat, use_blk2h=use_blk2h,
                               require_min_side_nc=require_min_side_nc)
        self.E = len(ev_td_local)
        self.ev_td_local = np.asarray(ev_td_local, dtype=np.int32)
        self.ev_side = np.asarray(ev_side, dtype=np.int8)
        self.ev_vol = np.asarray(ev_vol, dtype=np.int8)
        self.ev_blk2h = np.asarray(ev_blk2h, dtype=np.int32)
        self.ev_nc = np.asarray(ev_nc, dtype=np.int8)
        self.n_days_win = int(n_days_win)
        self.G_jk = int(G_jk)
        self.use_blk2h = bool(use_blk2h)
        self.require_min_side_nc = int(require_min_side_nc)

        if self.E == 0:
            self.valid = False
            return

        b0 = self.ev_blk2h if self.use_blk2h else np.zeros(self.E, dtype=np.int32)
        self._sk0 = ((self.ev_side == 1).astype(np.int32) * 1000) + (self.ev_vol.astype(np.int32) * 100) + b0

        self.w_obs, self.n_nc_tot = self._make_weights(np.ones(self.E, dtype=bool), self.ev_nc, self.ev_vol)
        self.valid = self.n_nc_tot > 0

        self.base_n_nc = {}
        for s_val in np.unique(self._sk0):
            m_s = self._sk0 == s_val
            n1 = int((m_s & (self.ev_nc == 1)).sum())
            n0 = int((m_s & (self.ev_nc == 0)).sum())
            if n1 >= 1 and n0 >= 1:
                self.base_n_nc[int(s_val)] = float(n1)

        blocks = JK.jackknife_blocks(self.n_days_win, self.G_jk)
        self.w_loo = np.zeros((self.G_jk, self.E), dtype=np.float64)
        self.loo_ok = np.zeros(self.G_jk, dtype=bool)
        for g, blk in enumerate(blocks):
            keep = ~np.isin(self.ev_td_local, blk)
            wg = self._make_weights_fixed(keep, self.ev_nc, self.ev_vol)
            self.w_loo[g] = wg
            self.loo_ok[g] = np.any(wg != 0)

        mid = self.n_days_win // 2
        self.w_h1, _ = self._make_weights(self.ev_td_local < mid, self.ev_nc, self.ev_vol)
        self.w_h2, _ = self._make_weights(self.ev_td_local >= mid, self.ev_nc, self.ev_vol)

        self.w_hi, self.n_nc_hi = self._make_weights(self.ev_side == 1, self.ev_nc, self.ev_vol)
        self.w_lo, self.n_nc_lo = self._make_weights(self.ev_side == -1, self.ev_nc, self.ev_vol)

        self.unique_ev_days = np.unique(self.ev_td_local)
        self.w_leave_one_day = np.zeros((len(self.unique_ev_days), self.E), dtype=np.float64)
        for i, d in enumerate(self.unique_ev_days):
            self.w_leave_one_day[i] = self._make_weights_fixed(self.ev_td_local != d, self.ev_nc, self.ev_vol)

        if shift_nc_mat is not None:
            K = shift_nc_mat.shape[0]
            self.w_plc = np.zeros((K, self.E), dtype=np.float64)
            all_true = np.ones(self.E, dtype=bool)
            for k in range(K):
                vk = shift_vol_mat[k] if shift_vol_mat is not None else self.ev_vol
                self.w_plc[k], _ = self._make_weights(all_true, shift_nc_mat[k], vk)
        else:
            self.w_plc = None

    def _make_weights(self, mask, nc_arr, vol_arr):
        w = np.zeros(self.E, dtype=np.float64)
        b = self.ev_blk2h if self.use_blk2h else np.zeros(self.E, dtype=np.int32)
        sk = ((self.ev_side == 1).astype(np.int32) * 1000) + (vol_arr.astype(np.int32) * 100) + b
        valid_idx = np.flatnonzero(mask & (nc_arr >= 0))
        if len(valid_idx) == 0:
            return w, 0
        sk_v = sk[valid_idx]
        nc_v = nc_arr[valid_idx]
        uniq_s, inv = np.unique(sk_v, return_inverse=True)
        n_nc = np.bincount(inv, weights=(nc_v == 1), minlength=len(uniq_s))
        n_c = np.bincount(inv, weights=(nc_v == 0), minlength=len(uniq_s))
        ok_s = (n_nc >= 1) & (n_c >= 1)
        tot_nc = float(n_nc[ok_s].sum())
        if tot_nc <= 0:
            return w, 0
        s_ok = ok_s[inv]
        idx_ok = valid_idx[s_ok]
        inv_ok = inv[s_ok]
        nc_ok = nc_v[s_ok]
        w[idx_ok] = np.where(nc_ok == 1, 1.0 / tot_nc, -(n_nc[inv_ok] / n_c[inv_ok]) / tot_nc)
        return w, int(tot_nc)

    def _make_weights_fixed(self, mask, nc_arr, vol_arr):
        w = np.zeros(self.E, dtype=np.float64)
        b = self.ev_blk2h if self.use_blk2h else np.zeros(self.E, dtype=np.int32)
        sk = ((self.ev_side == 1).astype(np.int32) * 1000) + (vol_arr.astype(np.int32) * 100) + b
        valid_idx = np.flatnonzero(mask & (nc_arr >= 0))
        if len(valid_idx) == 0:
            return w
        sk_v = sk[valid_idx]
        nc_v = nc_arr[valid_idx]
        uniq_s, inv = np.unique(sk_v, return_inverse=True)
        n_nc_loo = np.bincount(inv, weights=(nc_v == 1), minlength=len(uniq_s))
        n_c_loo = np.bincount(inv, weights=(nc_v == 0), minlength=len(uniq_s))
        w_s = np.array([self.base_n_nc.get(int(s), 0.0) for s in uniq_s], dtype=np.float64)
        ok_s = (n_nc_loo >= 1) & (n_c_loo >= 1) & (w_s > 0)
        tot_w = float(w_s[ok_s].sum())
        if tot_w <= 0:
            return w
        s_ok = ok_s[inv]
        idx_ok = valid_idx[s_ok]
        inv_ok = inv[s_ok]
        nc_ok = nc_v[s_ok]
        w[idx_ok] = np.where(nc_ok == 1, (w_s[inv_ok] / n_nc_loo[inv_ok]) / tot_w,
                             -(w_s[inv_ok] / n_c_loo[inv_ok]) / tot_w)
        return w

    def subset(self, keep):
        """A new evaluator on the events where keep is True (weights, strata, jackknife and placebo rebuilt from the stored outcome-blind inputs)."""
        a = dict(self._init_args)
        keep = np.asarray(keep, dtype=bool)
        for k in ('ev_td_local', 'ev_side', 'ev_vol', 'ev_blk2h', 'ev_nc'):
            a[k] = np.asarray(a[k])[keep]
        for k in ('shift_nc_mat', 'shift_vol_mat'):
            if a[k] is not None:
                a[k] = np.asarray(a[k])[:, keep]
        return ArmEvaluator(**a)

    def evaluate(self, R):
        """Evaluate stratified contrast, jackknife t/p_one, halves, sides, placebo, and LWSO on R.
        Events whose NQ outcome is missing (thin_front days, Globex entry gaps, a calendar skip) are dropped and the arm is re-weighted on the rest
        (J191 fix 2: one NaN used to turn every weighted sum into NaN, i.e. NOT_SHOWN after a spent look); the drop count is reported."""
        if not self.valid:
            return {'status': 'NOT_SHOWN', 'obs': np.nan, 'p_one': np.nan}
        R = np.asarray(R, dtype=np.float64)
        fin = np.isfinite(R)
        if not fin.all():
            sub = self.subset(fin)
            out = sub.evaluate(R[fin]) if sub.valid else {'status': 'NOT_SHOWN', 'obs': np.nan, 'p_one': np.nan}
            out['n_dropped_missing_outcome'] = int((~fin).sum())
            return out
        obs = float(self.w_obs @ R)
        t_loo = self.w_loo[self.loo_ok] @ R
        g_eff = int(self.loo_ok.sum())
        jk = JK.jackknife_from_loo(obs, t_loo, g_eff, require_min_g=min(8, self.G_jk))
        h1 = float(self.w_h1 @ R) if np.any(self.w_h1 != 0) else np.nan
        h2 = float(self.w_h2 @ R) if np.any(self.w_h2 != 0) else np.nan
        hi = float(self.w_hi @ R) if np.any(self.w_hi != 0) else np.nan
        lo = float(self.w_lo @ R) if np.any(self.w_lo != 0) else np.nan

        lwso = float(np.min(self.w_leave_one_day @ R)) if len(self.unique_ev_days) > 1 else obs
        plc_p95 = np.nan
        beats_plc = True
        if self.w_plc is not None and len(self.w_plc) > 0:
            plc_vals = self.w_plc @ R
            plc_p95 = float(np.nanquantile(plc_vals, 0.95))
            beats_plc = bool(obs > plc_p95)

        halves_pos = bool(np.isfinite(h1) and np.isfinite(h2) and (h1 > 0) and (h2 > 0))
        if min(self.n_nc_hi, self.n_nc_lo) >= self.require_min_side_nc:
            sides_pos = bool(np.isfinite(hi) and np.isfinite(lo) and (hi > 0) and (lo > 0))
        else:
            sides_pos = True

        return {
            'status': jk['status'],
            'obs': obs,
            'se': jk['se'],
            't': jk['t'],
            'p_one': jk['p_one_pos'],
            'mde': jk['mde'],
            'G': jk['G'],
            'n_nc': self.n_nc_tot,
            'n_nc_hi': self.n_nc_hi,
            'n_nc_lo': self.n_nc_lo,
            'half1': h1,
            'half2': h2,
            'halves_pos': halves_pos,
            'hi_diff': hi,
            'lo_diff': lo,
            'sides_pos': sides_pos,
            'placebo_p95': plc_p95,
            'beats_placebo_p95': beats_plc,
            'leave_worst_session_out': lwso,
            'lwso_pos': bool(np.isfinite(lwso) and lwso > 0),
        }


def load_adjusted_instrument(sym, end_date=None):
    """Load causally roll-adjusted 1m bars + causal adr20 for NQ or ES."""
    st_path = os.path.join(EV.SM, f'stitched_1m_{sym}.parquet')
    roll_path = os.path.join(EV.SM, f'roll_{sym}.parquet')
    st = pd.read_parquet(st_path, columns=['open', 'high', 'low', 'close', 'trade_date', 'contract'])
    cal = pd.read_parquet(roll_path, columns=['trade_date', 'thin_front'])
    rng = st.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'))
    adr20 = (rng.h - rng.l).shift(1).rolling(20, min_periods=20).mean().rename('adr20')
    st = st.join(adr20, on='trade_date')
    valid_tds = set(cal.trade_date[~cal.thin_front])
    st = st[st.trade_date.isin(valid_tds) & st.adr20.notna()].copy()
    if end_date:
        st = st[st.trade_date.dt.strftime('%Y-%m-%d') <= end_date].copy()
    offsets = HTF.roll_offsets(st)
    adj_c, adj_h, adj_l = HTF.adjusted(st, offsets)
    off = st.close.to_numpy(float) - adj_c
    st['adj_open'] = st.open.to_numpy(float) - off
    st['adj_close'] = adj_c
    et = st.index.tz_convert(EV.ET)
    st['etmin'] = et.hour * 60 + et.minute
    st['td_str'] = st.trade_date.dt.strftime('%Y-%m-%d')
    st['ts_s'] = st.index.tz_convert('UTC').as_unit('ns').astype('int64').to_numpy() // 1_000_000_000
    return st


def compute_short_reversal_returns(ev_df, inst_df, horizon_min, sess):
    """Compute R = -side * (exit_adj_close - entry_next_min_adj_open) / adr20 for short events."""
    ts_all = inst_df.ts_s.to_numpy()
    op_all = inst_df.adj_open.to_numpy()
    cl_all = inst_df.adj_close.to_numpy()
    td_all = inst_df.td_str.to_numpy()
    et_all = inst_df.etmin.to_numpy()
    adr_map = inst_df.groupby('td_str')['adr20'].first().to_dict()

    # Precompute session-end close index for RTH (15:59) and GLX (09:29)
    if sess == 'RTH':
        m_sess = (et_all >= 570) & (et_all < 960)
    else:
        m_sess = (et_all >= 1110) | (et_all < 570)
    sess_last_idx = {}
    for idx in np.flatnonzero(m_sess):
        sess_last_idx[td_all[idx]] = idx

    ev_ts = ev_df.ts_s.to_numpy()
    ev_td = ev_df.td_str.to_numpy()
    ev_side = ev_df.swing_s4.to_numpy()
    R = np.full(len(ev_df), np.nan, dtype=np.float64)

    for i in range(len(ev_df)):
        td = ev_td[i]
        adr = adr_map.get(td, np.nan)
        if not np.isfinite(adr) or adr <= 0:
            continue
        t0 = ev_ts[i] + 60  # next minute's open (no lookahead)
        p_entry = np.searchsorted(ts_all, t0, side='left')
        last_i = sess_last_idx.get(td, -1)
        if p_entry >= len(ts_all) or p_entry > last_i or ts_all[p_entry] > t0 + 120:
            continue
        entry_px = op_all[p_entry]
        if horizon_min == 'rest':
            exit_px = cl_all[last_i]
        else:
            t_exit = ev_ts[i] + int(horizon_min) * 60
            p_exit = np.searchsorted(ts_all, t_exit, side='right') - 1
            p_exit = min(p_exit, last_i)
            if p_exit < p_entry:
                continue
            exit_px = cl_all[p_exit]
        R[i] = -float(ev_side[i]) * (exit_px - entry_px) / adr
    return R


def compute_daily_reversal_returns(daily_dates, sides, inst_df, k_sessions, window_end, cal=None):
    """Compute R = -side * (close_{d+k} - open_{d+1}) / adr20_d with outcome_end <= window_end. cal: the ES window session calendar; an event
    whose NQ d+1 / d+k sessions are not the calendar's (NQ missing a session ES has) gets NaN instead of a silently longer window."""
    cal_pos = {d: i for i, d in enumerate(cal)} if cal is not None else None
    rth = inst_df[(inst_df.etmin >= 570) & (inst_df.etmin < 960)]
    rth_agg = rth.groupby('td_str').agg(
        open_px=('adj_open', 'first'),
        close_px=('adj_close', 'last'),
        adr20=('adr20', 'first'),
    ).sort_index()
    tds = rth_agg.index.to_numpy()
    td_pos = {d: i for i, d in enumerate(tds)}
    opens = rth_agg.open_px.to_numpy()
    closes = rth_agg.close_px.to_numpy()
    adrs = rth_agg.adr20.to_numpy()

    R = np.full(len(daily_dates), np.nan, dtype=np.float64)
    for i, (d, s) in enumerate(zip(daily_dates, sides)):
        if d not in td_pos or s == 0:
            continue
        p = td_pos[d]
        p_ent = p + 1
        p_ext = p + int(k_sessions)
        if p_ext >= len(tds) or tds[p_ext] > window_end:
            continue
        if not np.isfinite(adrs[p]) or adrs[p] <= 0:
            continue
        if cal_pos is not None:                                   # NQ must hold the same sessions as the ES window calendar between d and d+k (J191 fix 2)
            ic = cal_pos.get(d)
            if ic is None or ic + int(k_sessions) >= len(cal) or tds[p_ent] != cal[ic + 1] or tds[p_ext] != cal[ic + int(k_sessions)]:
                continue
        R[i] = -float(s) * (closes[p_ext] - opens[p_ent]) / adrs[p]
    return R


def build_placebo_shifts(n_days, min_k, n_shifts=PLACEBO_SHIFTS, seed=PLACEBO_SEED):
    """Deterministic circular session shifts k in [min_k, n_days - min_k]."""
    rng = np.random.default_rng(seed)
    hi = n_days - min_k
    if hi < min_k:
        raise ValueError(f'n_days={n_days} too small for min_k={min_k}')
    return rng.integers(min_k, hi + 1, size=n_shifts)
