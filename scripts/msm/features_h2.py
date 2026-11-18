"""Head 2 (direction) additions to the feature library (docs/MSM_NEXT_PHASE_DIRECTION_BLUEPRINT_20261117.md, design critique round 1). ONE implementation for research and live (hr-022).
Reads no outcome. Every input uses only ticks with sec < t of the decision's own session plus COMPLETED prior sessions of the SAME contract.

Signed Hawkes (the blueprint's 'Hawkes arrival rates of market buys vs sells', split by exchange aggressor side; decays fixed, no live MLE):
  lam_buy(t, tau) = sum over buyer-aggressor prints i with t_i < t of exp(-(t - t_i) / tau); lam_sell likewise.
  h_lr{tau}  = log((lam_buy + 1) / (lam_sell + 1))                    (count-weighted)
  hv_lr{tau} = log((lam_buy_v + 1) / (lam_sell_v + 1)), lam_*_v weighting each print by its size
  tau in {10, 60, 300} s; prints older than 10 tau are ignored (< 5e-5 each), as features2.hawkes.

Causal KDE of volume at price (the blueprint's 'spatial friction'; the 0.5-1.5 clamp is replaced by learned inputs, critique section 4):
  profile = exact tick volume at price over the prior N completed sessions of the same contract (full 18:00-17:00 sessions) PLUS today's session so far (prints with sec < t).
  f(p) = sum_i v_i phi((p - x_i) / h) / (h sum_i v_i), Gaussian kernel, evaluated at the decision price p (the last print before t, as the events file's close).
  k_d{N}_{h} = f(p) x U       (share of the profile's volume per sigma-60 unit around p: scale-free density)
  k_g{N}_{h} = f'(p) x U^2    (density slope per sigma-60 unit; > 0 = more volume ABOVE p: HVN above / LVN below)
  U = p x sigma_t x sqrt(60) points (the features2 'sigma-60 unit'); N in {1, 5, 20}; h in {0.5, 1.25, 2.5, 5.0, 10, 20} points. After a roll fewer than N same-contract sessions exist: the profile then
  uses all that exist (k_nprior = their number, capped at 20); NaN only when there is none (the first session of a contract).
  Only prices within 6 h of p enter the sums (the Gaussian tail beyond is < 1.6e-8 of the peak).
  The directional friction 'side x k_g' is formed by the evaluator's two-row stacking, not here.

Usage (research build over an events file): scratch/.venv/bin/python scripts/msm/features_h2.py [--workers 2] [--tag ''] -> scratch/msm/head2/features_h2_rth{tag}.parquet"""
import os, sys, argparse
from multiprocessing import Pool
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store
ROOT = store.ROOT; TICK = 0.25
TAUS = (10, 60, 300); NS = (1, 5, 20); HS = (0.5, 1.25, 2.5, 5.0, 10.0, 20.0)   # 10 / 20 added 2026-11-17 after job 13: profile-scale HVN/LVN (U ~ 40-60 pts), not only micro-ledges
HS_U = (0.01, 0.025, 0.05, 0.10, 0.20, 0.40)                                     # scale-free KDE bandwidths as fractions of U = price * sigma * sqrt(60)
HAWKES_COLS = [f'h_lr{t}' for t in TAUS] + [f'hv_lr{t}' for t in TAUS]
KDE_COLS = [f'k_{a}{n}_{str(h).replace(".", "p")}' for n in NS for h in HS for a in ('d', 'g')]
KDE_U_COLS = [f'k_{a}{n}_u{str(hu).replace(".", "p")}' for n in NS for hu in HS_U for a in ('d', 'g')]
ALL = HAWKES_COLS + KDE_COLS + ['k_nprior']
ALL_U = HAWKES_COLS + KDE_U_COLS + ['k_nprior']
OUT_DIR = os.path.join(ROOT, 'scratch', 'msm', 'head2')
VAP_DIR = os.path.join(OUT_DIR, 'vap')


def signed_hawkes(sec, side, size, t, tau):
    """(count log-ratio, size log-ratio) of buyer vs seller aggressor decayed arrivals strictly before t."""
    i1 = np.searchsorted(sec, t, side='left'); i0 = np.searchsorted(sec, t - 10 * tau, side='left')
    w = np.exp(-(t - sec[i0:i1]) / tau); sd = side[i0:i1]; sz = size[i0:i1].astype(float)
    b, s = w[sd > 0].sum(), w[sd < 0].sum(); bv, sv = (w * sz)[sd > 0].sum(), (w * sz)[sd < 0].sum()
    return float(np.log((b + 1) / (s + 1))), float(np.log((bv + 1) / (sv + 1)))


def vap(s):
    """Volume at price of a session frame: (price ticks as int64, volume) sorted by price."""
    k = np.round(s.price.values / TICK).astype(np.int64); u, inv = np.unique(k, return_inverse=True)
    return u, np.bincount(inv, weights=s['size'].values.astype(float))


def vap_cached(d, sym='NQ'):
    """Per-session VAP, cached on disk (a completed session never changes). Returns (ticks, vol, code) or None."""
    f = os.path.join(VAP_DIR, f'{sym}_{d}.npz')
    if os.path.exists(f):
        z = np.load(f, allow_pickle=False); return z['k'], z['v'], str(z['code'])
    s = store.load_session(d, sym)
    if s is None or not len(s): return None
    k, v = vap(s); code = s.attrs.get('code') or ''
    os.makedirs(VAP_DIR, exist_ok=True); tmp = f + '.tmp.npz'; np.savez(tmp, k=k, v=v, code=np.array(code)); os.replace(tmp, f)
    return k, v, code


def merge_vap(parts):
    if not parts: return np.array([], dtype=np.int64), np.array([])
    k = np.concatenate([p[0] for p in parts]); v = np.concatenate([p[1] for p in parts]); u, inv = np.unique(k, return_inverse=True)
    return u, np.bincount(inv, weights=v)


def kde_at(k, v, vtot, p, h):
    """f(p) and f'(p) of the Gaussian KDE of volume at price (k in ticks, v volumes, vtot the profile's total volume)."""
    if vtot <= 0: return np.nan, np.nan
    lo, hi = np.searchsorted(k, (p - 6 * h) / TICK, side='left'), np.searchsorted(k, (p + 6 * h) / TICK, side='right')
    x = k[lo:hi] * TICK; w = v[lo:hi]; z = (p - x) / h; phi = np.exp(-0.5 * z * z) / np.sqrt(2 * np.pi)
    f = float((w * phi).sum() / (h * vtot)); fp = float((w * phi * (-z)).sum() / (h * h * vtot))     # d/dp phi((p-x)/h)/h = -z phi / h^2
    return f, fp


def session_rows(args):
    """Head 2 inputs for one trade date's events. args = (d, [(t, price, sigma)], prior_dates_same_contract[, include_u, only_u])."""
    if len(args) == 3:
        d, evs, prior = args; include_u = False; only_u = False
    else:
        d, evs, prior, include_u, only_u = args
    s = store.load_session(d)
    if s is None or len(s) == 0: return []
    sec, side, size, px = s.sec.values, s.side.values, s['size'].values, s.price.values
    kt = np.round(px / TICK).astype(np.int64)
    P = {}
    for n in NS:
        if len(prior) >= 1:
            parts = [vap_cached(x) for x in prior[-n:]]
            P[n] = merge_vap([p[:2] for p in parts if p is not None]) if all(p is not None for p in parts) else None
        else: P[n] = None
    out = []
    for t, price, sigma in evs:
        row = dict(date=d, dec_sec=t, k_nprior=len(prior))
        for tau in TAUS:
            a, b = signed_hawkes(sec, side, size, t, tau); row[f'h_lr{tau}'] = a; row[f'hv_lr{tau}'] = b
        U = price * sigma * np.sqrt(60)
        h_eff_max = max(max(HS) if not only_u else 0.0, (max(HS_U) * U) if (include_u or only_u) and np.isfinite(U) and U > 0 else 0.0)
        i1 = np.searchsorted(sec, t, side='left'); tk = kt[:i1]; tv = size[:i1].astype(float)
        near = np.abs(tk * TICK - price) <= 6 * h_eff_max + TICK
        tu, tinv = np.unique(tk[near], return_inverse=True); tvol = np.bincount(tinv, weights=tv[near]) if len(tu) else np.array([]); today_tot = float(tv.sum())
        for n in NS:
            if P[n] is not None: pk, pv = P[n]; k, v = merge_vap([(pk, pv), (tu, tvol)]); vtot = float(pv.sum()) + today_tot
            if not only_u:
                for h in HS:
                    key = str(h).replace('.', 'p')
                    if P[n] is None: row[f'k_d{n}_{key}'] = np.nan; row[f'k_g{n}_{key}'] = np.nan; continue
                    f, fp = kde_at(k, v, vtot, price, h); row[f'k_d{n}_{key}'] = f * U; row[f'k_g{n}_{key}'] = fp * U * U
            if include_u or only_u:
                for hu in HS_U:
                    key = 'u' + str(hu).replace('.', 'p')
                    if P[n] is None or not (np.isfinite(U) and U > 0): row[f'k_d{n}_{key}'] = np.nan; row[f'k_g{n}_{key}'] = np.nan; continue
                    f, fp = kde_at(k, v, vtot, price, hu * U); row[f'k_d{n}_{key}'] = f * U; row[f'k_g{n}_{key}'] = fp * U * U
        out.append(row)
    return out


def prior_same_contract(dates, i, code, codes, nmax=max(NS)):
    """The up-to-nmax most recent COMPLETED sessions before dates[i] with the same contract code (most recent last); stops at the first other-contract session (no back-adjustment)."""
    out = []
    for j in range(i - 1, -1, -1):
        if codes.get(dates[j]) != code: break
        out.append(dates[j])
        if len(out) >= nmax: break
    return out[::-1]


def session_calendar():
    """(trade dates, {date: contract}) of every NYSE trading day with a stored NQ tick file (prior sessions include non-event days; Sundays and exchange holidays, whose 18:00-17:00 session is
    empty or partial, are not sessions)."""
    import glob
    files = sorted(os.path.basename(f)[:10] for f in glob.glob(os.path.join(store.TICKS, 'NQ', '*.parquet')))
    codes = {}
    for x in store.trading_days(files[0], files[-1]):
        m = store.day_meta(x)
        if m and not m.get('missing') and os.path.exists(os.path.join(store.TICKS, 'NQ', x + '.parquet')): codes[x] = m.get('code')
    return sorted(codes), codes


def build(ev, workers=2, include_u=False, only_u=False):
    """Head 2 inputs for events ev (date, dec_sec, sigma, close)."""
    dates, codes = session_calendar(); idx = {x: i for i, x in enumerate(dates)}
    jobs = []
    for d, g in ev.groupby('date'):
        if d not in idx: continue
        evs_d = list(zip(g.dec_sec.astype(float), g.close.astype(float), g.sigma.astype(float)))
        pr = prior_same_contract(dates, idx[d], codes[d], codes)
        jobs.append((d, evs_d, pr, include_u, only_u) if (include_u or only_u) else (d, evs_d, pr))
    need = sorted({x for job in jobs for x in job[2]})                  # warm the VAP cache first (one session load each)
    if workers > 1:
        with Pool(workers) as pool: list(pool.imap_unordered(vap_cached, need, chunksize=4)); rows = [r for rr in pool.imap(session_rows, jobs) for r in rr]
    else:
        for x in need: vap_cached(x)
        rows = [r for rr in map(session_rows, jobs) for r in rr]
    return pd.DataFrame(rows).drop_duplicates(['date', 'dec_sec'])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--workers', type=int, default=2); ap.add_argument('--tag', default=os.environ.get('MSM_TAG', '')); ap.add_argument('--dates', default=None); ap.add_argument('--scalefree', action='store_true')
    A = ap.parse_args()
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', f'events_rth{A.tag}.parquet'))
    if A.dates: lo, hi = A.dates.split(':'); ev = ev[(ev.date >= lo) & (ev.date <= hi)]
    out = build(ev, workers=A.workers, only_u=A.scalefree); os.makedirs(OUT_DIR, exist_ok=True)
    stem = 'features_h2_sf_rth' if A.scalefree else 'features_h2_rth'
    cols = ALL_U if A.scalefree else ALL
    fn = os.path.join(OUT_DIR, f'{stem}{A.tag}' + (f'_{A.dates.replace(":", "_")}' if A.dates else '') + '.parquet')
    store.atomic_write(fn, lambda t: out.to_parquet(t))
    print('rows', len(out), 'dates', out.date.nunique(), '->', fn); print('missing share:'); print(out[cols].isna().mean().round(3).to_string())
