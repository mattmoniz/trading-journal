"""Register row 453: what breaks the back. Contested 20-min boxes (tight range on heavy clock-relative volume), a discrete-time competing-risks hazard
(multinomial logit, day-clustered SE) of which side the box breaks, a logit of whether a break follows through, and two frozen trades.
DISCOVER = NQ ticks 2023-03..2026-12 (scratch/msm/ticks); CONFIRM = NQ ticks 2016-09..2022-12 (scratch/stat_model/ticks, roll contracts), one look.
Prereg docs/BACK_BREAK_PREREG_20261211.md.
Usage: scratch/.venv/bin/python scripts/tape_state/back_break.py --phase selftest|discover|confirm [--workers 4] [--sym ES]  (discover / confirm log their look first, hr-023; --sym ES = row 469 build only, es_ files)"""
import os, sys, json, argparse, subprocess
import numpy as np, pandas as pd
from numba import njit
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store
import tug_of_war as T, pressure_lab as PL, bubbles as BU

FAMILY = 'back_break_20261211'; OUT = os.path.join(T.OUT, 'back_break'); TICK = 0.25; VER = 'v2'   # v1 = look 1212 (no bubbles; T1 score on every covariate)
NS, W, RNG_MULT, VOL_MULT, MIN_H, BUF, EXPIRE, EDGE_Z, TRAIL_US, RTH_SLOT = 1380, 20, 0.8, 1.0, 2.0, 0.25, 120, 0.2, 900_000_000, 930
SYM, PEER, PFX = 'NQ', 'ES', ''   # row 469: --sym ES swaps main / companion and prefixes outputs 'es_'; NQ output is unchanged
STORES = {'discover': os.path.join(ROOT, 'scratch', 'msm', 'ticks'), 'confirm': os.path.join(ROOT, 'scratch', 'stat_model', 'ticks')}
WINDOWS = {'discover': ('2023-03-07', '2026-12-10'), 'confirm': ('2016-09-08', '2022-12-30')}
SIGNED = ['OI_EP', 'IA15', 'HX15', 'FA15', 'RET15', 'POS', 'ROUNDS', 'EDGE', 'BIG', 'SWEEP', 'ES_REL', 'DAY', 'MOM60', 'BUB_IMB', 'BUB_TRAP', 'CARRY']
UNSIGNED = ['VPIN15', 'SQUEEZE', 'H_ADR', 'LOGT', 'LEVEL', 'BUB_N']
READ = ['ROUNDS', 'EDGE', 'OI_EP', 'IA15', 'BIG', 'SWEEP', 'ES_REL', 'BUB_IMB', 'BUB_TRAP', 'CARRY']   # v2 T1 score: the user's-read covariates only
COVS = SIGNED + UNSIGNED; COVS_B = COVS + ['BRK_VOL', 'BRK_RNG']


def log_look(phase, tests):
    look = {'family': FAMILY, 'dataWindow': f'NQ+ES ticks {WINDOWS[phase][0]}..{WINDOWS[phase][1]} ({phase.upper()})', 'kind': 'EXPLORE', 'tests': tests,
            'label': f'Row 453 back break {VER} {phase}: contested-box competing-risks hazard (which side breaks) + break follow-through logit + 2 frozen trades',
            'script': 'scripts/tape_state/back_break.py', 'prereg': 'docs/BACK_BREAK_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


# ---------------------------------------------------------------- pass 1: minute bars, ranges, thresholds, levels (no outcome)
def slot_bars(s):
    m = store.minute_bars(s); A = {k: np.full(NS, np.nan) for k in ('o', 'h', 'l', 'c', 'v')}
    sl = (m.index.to_numpy() // 60).astype(int); k = (sl >= 0) & (sl < NS)
    for c in A: A[c][sl[k]] = m[c].to_numpy(float)[k]
    return A


def day_basics(d):
    s = store.load_session(d, SYM)
    if s is None or len(s) < 1000: return None
    A = slot_bars(s); out = {'d': d, 'ev_miss': bool(s.attrs.get('evening_missing')), 'rng': float(np.nanmax(A['h']) - np.nanmin(A['l'])), **A,
                             'p99_size': float(np.quantile(s['size'], 0.99)), 'p99_nsub': float(np.quantile(s['nsub'], 0.99))}
    r = slice(RTH_SLOT, RTH_SLOT + 390)
    out['rth_hlc'] = [float(np.nanmax(A['h'][r])), float(np.nanmin(A['l'][r])), float(A['c'][r][~np.isnan(A['c'][r])][-1])] if np.isfinite(A['c'][r]).any() else []
    e = store.load_session(d, PEER)
    if e is not None and len(e) > 1000:
        B = slot_bars(e); out['es_o'], out['es_c'] = B['o'], B['c']; out['es_rng'] = float(np.nanmax(B['h']) - np.nanmin(B['l']))
    return out


def roll20(x, f):
    out = np.full(NS, np.nan)
    for t in range(W - 1, NS):
        w = x[t - W + 1:t + 1]
        if not np.isnan(w).any(): out[t] = f(w)
    return out


def contexts(B):
    """Per-day causal context from prior days only: ADR20 (NQ, ES), same-slot 20-min range / volume references, prior-day p99 size / nsub, levels."""
    dl = [b['d'] for b in B]; R20 = np.vstack([roll20(b['h'], np.max) - roll20(b['l'], np.min) for b in B]); V20 = np.vstack([roll20(b['v'], np.sum) for b in B])
    ctx = {}
    for k, b in enumerate(B):
        pr = [x['rng'] for x in B[:k] if not x['ev_miss']][-20:]; pe = [x['es_rng'] for x in B[:k] if not x['ev_miss'] and 'es_rng' in x][-20:]
        if len(pr) < 20 or k < 20: continue
        with np.errstate(all='ignore'):
            rr = np.nanmedian(R20[k - 20:k], axis=0); vv = np.nanmedian(V20[k - 20:k], axis=0)
            okn = (np.isfinite(R20[k - 20:k]).sum(0) >= 10)
        rr[~okn] = np.nan; vv[~okn] = np.nan
        ctx[b['d']] = {'adr': float(np.mean(pr)), 'es_adr': float(np.mean(pe)) if len(pe) == 20 else np.nan, 'ref_r': rr, 'ref_v': vv, 'r20': R20[k], 'v20': V20[k],
                       'p99_size': B[k - 1]['p99_size'], 'p99_nsub': B[k - 1]['p99_nsub'], 'prior_hlc': B[k - 1]['rth_hlc']}
    return ctx


# ---------------------------------------------------------------- episodes (pure function on minute arrays; unit-tested in selftest)
def find_episodes(h, l, c, r20, v20, ref_r, ref_v, min_h=MIN_H):
    eps = []; t = W - 1; last_end = -1
    while t < NS - 1:
        dec = (t + 1) * 60; ws = t - W + 1
        fight = (ws > last_end and np.isfinite(r20[t]) and np.isfinite(ref_r[t]) and np.isfinite(ref_v[t]) and r20[t] <= RNG_MULT * ref_r[t]
                 and v20[t] >= VOL_MULT * ref_v[t] and r20[t] >= min_h and T.sess_of(ws * 60) == T.sess_of(dec) and (t + 1) * 60 <= T.cut_sec(dec))
        if not fight: t += 1; continue
        lo, hi = float(np.min(l[ws:t + 1])), float(np.max(h[ws:t + 1])); H = hi - lo; b = BUF * H; cut = T.cut_sec(dec)
        ep = {'t0': t, 'ws': ws, 'lo': lo, 'hi': hi, 'H': H, 'b': b, 'sess': T.sess_of(dec), 'mins': [], 'dir': 0, 'j': -1}
        u = t
        while True:
            ep['mins'].append(u); j = u + 1
            if j >= NS or j * 60 > cut or (j - t) > EXPIRE: last_end = u; break
            cj = c[j]
            if np.isfinite(cj) and cj > hi + b: ep['dir'] = 1
            elif np.isfinite(cj) and cj < lo - b: ep['dir'] = -1
            if ep['dir']: ep['j'] = j; last_end = j; break
            u = j
        eps.append(ep); t = last_end + 1
    return eps


@njit(cache=True)
def edge_cum(px, sz, sd, a, z, top, bot):
    n = z - a; eb = np.zeros(n + 1); es = np.zeros(n + 1); vv = np.zeros(n + 1)
    for i in range(n):
        k = a + i; eb[i + 1] = eb[i]; es[i + 1] = es[i]; vv[i + 1] = vv[i] + sz[k]
        if sd[k] > 0 and px[k] >= top: eb[i + 1] += sz[k]
        elif sd[k] < 0 and px[k] <= bot: es[i + 1] += sz[k]
    return eb, es, vv


def slope15(y):
    x = np.arange(15.0) - 7.0
    return float((x * (y - y.mean())).sum() / (x * x).sum())


# ---------------------------------------------------------------- pass 2: hazard rows and break rows with covariates (ticks with ts < decision time)
def day_rows(arg):
    d, b, cx = arg
    s = store.load_session(d, SYM)
    if s is None or len(s) < 1000: return [], []
    ts = s['ts_us'].to_numpy(np.int64); px = s['price'].to_numpy(float); sz = s['size'].to_numpy(float); sd = s['side'].to_numpy(np.int64); nb = s['nsub'].to_numpy(float)
    t_open = store.session_open_utc_us(d); adr, es_adr = cx['adr'], cx['es_adr']; h, l, c, o, v = b['h'], b['l'], b['c'], b['o'], b['v']
    eo, ec = b.get('es_o'), b.get('es_c')
    cum = lambda m: np.concatenate([[0.0], np.cumsum(np.where(m, sz, 0.0))])
    cb, cs = cum(sd > 0), cum(sd < 0); big, swp = sz >= cx['p99_size'], nb >= cx['p99_nsub']
    cbb, cbs, csb, css = cum(big & (sd > 0)), cum(big & (sd < 0)), cum(swp & (sd > 0)), cum(swp & (sd < 0))
    a0, a1, osd, oq, ovw = BU.orders(ts, px, sz, sd); kb = (oq >= BU.BUBBLE) & (osd != 0)
    bt, bsd, bq, bvw = ts[a1[kb]], osd[kb], oq[kb], ovw[kb]                       # bubble end time, side, size, vwap
    b60 = px[np.maximum(np.searchsorted(ts, bt + 60_000_000) - 1, 0)]            # last trade 60 s after each bubble ended
    fo = np.flatnonzero(np.isfinite(o)); sess_open = o[fo[0]] if len(fo) else np.nan
    on = np.isfinite(h[:RTH_SLOT]).any(); rth_lv = ([np.nanmax(h[:RTH_SLOT]), np.nanmin(l[:RTH_SLOT])] if on else []) + ([o[RTH_SLOT]] if np.isfinite(o[RTH_SLOT]) else [])
    min_h = MIN_H if SYM == 'NQ' else MIN_H * adr / es_adr          # row 469: NQ points scaled by the prior-20-day main / NQ range ratio
    if not np.isfinite(min_h): return [], []
    eps = find_episodes(h, l, c, cx['r20'], cx['v20'], cx['ref_r'], cx['ref_v'], min_h); rows, brks = [], []
    for ei, ep in enumerate(eps):
        lo, hi, H, bb, ws = ep['lo'], ep['hi'], ep['H'], ep['b'], ep['ws']
        aw = int(np.searchsorted(ts, t_open + ws * 60_000_000)); last = (ep['j'] if ep['dir'] else max(ep['mins'])) + 1
        ze = int(np.searchsorted(ts, t_open + last * 60_000_000))
        if ze <= aw: continue
        eb, es_, vv = edge_cum(px, sz, sd, aw, ze, hi - EDGE_Z * H, lo + EDGE_Z * H)
        lvls = [x for x in list(cx['prior_hlc']) + (rth_lv if ep['sess'] == 'RTH' else []) if np.isfinite(x)]
        LEVEL = float(any(lo - bb <= x <= hi + bb for x in lvls))
        m0 = c[ws - 61] if ws >= 61 else sess_open; mom = (c[ws - 1] - m0) / adr if ws >= 1 else np.nan

        tw = t_open + ws * 60_000_000; i0 = int(np.searchsorted(bt, tw))

        def bub(dec, close):
            i1 = int(np.searchsorted(bt, dec)); q, sd_, vw = bq[i0:i1], bsd[i0:i1], bvw[i0:i1]; tot = q.sum() + BU.BUBBLE
            g = bt[i0:i1] + 60_000_000 < dec; mv = (b60[i0:i1] - vw) / H
            cb_ = mv[g & (sd_ > 0)]; cs_ = -mv[g & (sd_ < 0)]
            return {'BUB_N': np.log1p(len(q)), 'BUB_IMB': (q[sd_ > 0].sum() - q[sd_ < 0].sum()) / tot,
                    'BUB_TRAP': (q[(sd_ < 0) & (vw < close)].sum() - q[(sd_ > 0) & (vw > close)].sum()) / tot,
                    'CARRY': (cb_.mean() if len(cb_) else 0.0) - (cs_.mean() if len(cs_) else 0.0)}

        def cov(t):
            dec = t_open + (t + 1) * 60_000_000; z = min(int(np.searchsorted(ts, dec)), ze); a15 = int(np.searchsorted(ts, dec - TRAIL_US))
            m = PL.measures(ts, px, sz, sd, a15, z, dec); k = z - aw; vol = vv[k]
            lw, hg = l[t - 14:t + 1], h[t - 14:t + 1]; okr = np.isfinite(lw).all() and np.isfinite(hg).all()
            sl, sh = (slope15(lw), slope15(hg)) if okr else (np.nan, np.nan)
            return {'OI_EP': ((cb[z] - cb[aw]) - (cs[z] - cs[aw])) / vol if vol > 0 else np.nan, 'IA15': m[0], 'HX15': m[3], 'FA15': m[4], 'VPIN15': m[8],
                    'RET15': (c[t] - c[t - 15]) / H, 'POS': (c[t] - lo) / H - 0.5, 'ROUNDS': (sl + sh) * 15 / H, 'SQUEEZE': (sl - sh) * 15 / H,
                    'EDGE': (eb[k] - es_[k]) / vol if vol > 0 else np.nan,
                    'BIG': ((cbb[z] - cbb[aw]) - (cbs[z] - cbs[aw])) / ((cbb[z] - cbb[aw]) + (cbs[z] - cbs[aw]) + 1),
                    'SWEEP': ((csb[z] - csb[aw]) - (css[z] - css[aw])) / ((csb[z] - csb[aw]) + (css[z] - css[aw]) + 1),
                    'ES_REL': ((ec[t] - eo[ws]) / es_adr - (c[t] - o[ws]) / adr) if ec is not None else np.nan,
                    'DAY': (c[t] - sess_open) / adr, 'MOM60': mom, 'H_ADR': H / adr, 'LOGT': np.log1p(t - ep['t0']), 'LEVEL': LEVEL, **bub(dec, c[t])}
        base = {'td': d, 'ep': f'{d}#{ei}', 'sess': ep['sess'], 'lo': lo, 'hi': hi, 'H': H, 'b': bb, 'adr': adr}
        for t in ep['mins']:
            y = (1 if ep['dir'] > 0 else 2) if ep['dir'] and t + 1 == ep['j'] else 0
            rows.append({**base, 't': t, 'y': y, **cov(t)})
        if ep['dir']:
            j = ep['j']; r = cov(j)
            for k_ in SIGNED: r[k_] = r[k_] * ep['dir']
            r['BRK_VOL'] = v[j] / np.nanmean(v[ws:j]) if np.isfinite(v[ws:j]).any() else np.nan; r['BRK_RNG'] = (h[j] - l[j]) / H
            brks.append({**base, 'j': j, 'dir': ep['dir'], **r})
    return rows, brks


def minutes_frame(B):
    out = []
    for b in B:
        cc = pd.Series(b['c']).ffill().to_numpy(); fill = lambda x: np.where(np.isfinite(x), x, cc)
        out.append(pd.DataFrame({'td': b['d'], 'slot': np.arange(NS), 'o': fill(b['o']), 'h': fill(b['h']), 'l': fill(b['l']), 'c': cc}))
    return pd.concat(out, ignore_index=True)


def build(phase, workers):
    store.TICKS = STORES[phase]; a, z = WINDOWS[phase]
    dates = sorted(f[:-8] for f in os.listdir(os.path.join(STORES[phase], SYM)) if f.endswith('.parquet') and a <= f[:-8] <= z and f[:4].isdigit())
    with Pool(workers) as P: B = [x for x in P.map(day_basics, dates, chunksize=4) if x is not None]
    B.sort(key=lambda x: x['d']); ctx = contexts(B); print('pass1 days', len(B), 'with context', len(ctx), flush=True)
    args = [(b['d'], {k: b.get(k) for k in ('o', 'h', 'l', 'c', 'v', 'es_o', 'es_c')}, ctx[b['d']]) for b in B if b['d'] in ctx]
    rows, brks = [], []
    with Pool(workers) as P:
        for n, (r, k) in enumerate(P.imap(day_rows, args, chunksize=4)):
            rows += r; brks += k
            if n % 100 == 0: print('pass2', n, len(rows), len(brks), flush=True)
    os.makedirs(OUT, exist_ok=True)
    R, K, M = pd.DataFrame(rows), pd.DataFrame(brks), minutes_frame([b for b in B if b['d'] in ctx])
    R.to_parquet(os.path.join(OUT, f'{PFX}{phase}_{VER}_hazard.parquet')); K.to_parquet(os.path.join(OUT, f'{PFX}{phase}_{VER}_breaks.parquet')); M.to_parquet(os.path.join(OUT, f'{PFX}{phase}_{VER}_minutes.parquet'))
    return R, K, M


# ---------------------------------------------------------------- models, trades, judging
def scaler(X):
    lo, hi = X.quantile(0.01), X.quantile(0.99); Xc = X.clip(lo, hi, axis=1)
    return {'lo': lo.to_dict(), 'hi': hi.to_dict(), 'mu': Xc.mean().to_dict(), 'sd': Xc.std().replace(0, 1).to_dict()}


def zfy(X, sc, cols):
    S = lambda k: pd.Series(sc[k])[cols]
    return (X[cols].clip(S('lo'), S('hi'), axis=1) - S('mu')) / S('sd')


def fit_a(df, sc):
    import statsmodels.api as sm
    from statsmodels.stats.multitest import multipletests
    Z = zfy(df, sc, COVS); ok = Z.notna().all(axis=1); X = sm.add_constant(Z[ok], has_constant='add'); y = df.y[ok].to_numpy()
    res = sm.MNLogit(y, X).fit(method='newton', maxiter=100, disp=0, cov_type='cluster', cov_kwds={'groups': pd.factorize(df.td[ok])[0]})
    P = np.asarray(res.params); C = np.asarray(res.cov_params()); k = P.shape[0]; names = list(X.columns); tab = {}
    for i, v in enumerate(names):
        if v == 'const': continue
        dlt = P[i, 0] - P[i, 1]; var = C[i, i] + C[k + i, k + i] - 2 * C[i, k + i]; z = dlt / np.sqrt(var)
        zb = (P[i, 0] + P[i, 1]) / 2 / np.sqrt((C[i, i] + C[k + i, k + i] + 2 * C[i, k + i]) / 4)
        tab[v] = {'delta_up_minus_down': round(float(dlt), 4), 'z': round(float(z), 2), 'any_break_z': round(float(zb), 2)}
    sg = [v for v in SIGNED if v in tab]; from scipy.stats import norm
    pv = [2 * norm.sf(abs(tab[v]['z'])) for v in sg]; hp = multipletests(pv, method='holm')[1]
    for v, p in zip(sg, hp): tab[v]['holm_p'] = round(float(p), 4)
    return {'n_rows': int(ok.sum()), 'n_events': int((y > 0).sum()), 'n_days': int(df.td[ok].nunique()), 'table': tab}, {'names': names, 'P': P.tolist()}


def score_a(df, sc, frozen, only=None):
    import statsmodels.api as sm
    X = sm.add_constant(zfy(df, sc, COVS), has_constant='add')[frozen['names']]; P = np.asarray(frozen['P']); w = P[:, 0] - P[:, 1]
    if only is not None: w = np.where(np.isin(frozen['names'], only), w, 0.0)
    return pd.Series(X.to_numpy() @ w, index=df.index)


def mk_days(M):
    return {td: {'o': g.o.to_numpy(), 'h': g.h.to_numpy(), 'l': g.l.to_numpy(), 'c': g.c.to_numpy(), 'sec': (g.slot.to_numpy() * 60).astype(np.int64)} for td, g in M.groupby('td')}


def trade(D, e, side, stop):
    if e >= NS: return None
    entry = D['o'][e]
    if not np.isfinite(entry) or (side > 0 and entry <= stop) or (side < 0 and entry >= stop): return None
    x, _ = T.walk(D, e, side, entry, stop, entry + side * abs(entry - stop))
    return side * (x - (entry + side * TICK)) * T.USD_PT - T.RT


def ft_label(Dd, K):
    out = []
    for r in K.itertuples():
        D = Dd[r.td]; e = r.j + 1; mid = (r.lo + r.hi) / 2
        if e >= NS or not r.dir * (D['o'][e] - mid) > 0: out.append(np.nan); continue
        _, why = T.walk(D, e, r.dir, D['o'][e], mid, D['o'][e] + r.dir * r.H); out.append(1.0 if why == 'TGT' else 0.0)
    return pd.Series(out, index=K.index)


def fit_b(K, sc):
    import statsmodels.api as sm
    Z = zfy(K, sc, COVS_B); ok = Z.notna().all(axis=1) & K.FT.notna(); X = sm.add_constant(Z[ok], has_constant='add')
    res = sm.Logit(K.FT[ok].to_numpy(), X).fit(disp=0, maxiter=100, cov_type='cluster', cov_kwds={'groups': pd.factorize(K.td[ok])[0]})
    tab = {v: {'coef': round(float(res.params[v]), 4), 'z': round(float(res.tvalues[v]), 2)} for v in X.columns if v != 'const'}
    return {'n': int(ok.sum()), 'ft_rate': round(float(K.FT[ok].mean()), 3), 'table': tab}, {'names': list(X.columns), 'b': res.params.tolist()}


def prob_b(K, sc, frozen):
    import statsmodels.api as sm
    X = sm.add_constant(zfy(K, sc, COVS_B), has_constant='add')[frozen['names']]
    return pd.Series(1 / (1 + np.exp(-(X.to_numpy() @ np.asarray(frozen['b'])))), index=K.index)


def t1_trades(R, Dd, theta):
    out = []
    for ep, g in R.dropna(subset=['score']).sort_values('t').groupby('ep', sort=False):
        hit = g[g.score.abs() >= theta]
        if not len(hit): continue
        r = hit.iloc[0]; side = int(np.sign(r.score)); D = Dd[r.td]; stop = lambda sd_: r.lo - r.b if sd_ > 0 else r.hi + r.b
        out.append({'td': r.td, 'usd': trade(D, int(r.t) + 1, side, stop(side)), 'placebo': trade(D, int(r.t) + 1, -side, stop(-side))})
    return pd.DataFrame(out)


def t2_trades(K, Dd, q):
    out = []
    for r in K[K.p >= q].itertuples():
        D = Dd[r.td]; e = r.j + 1; mid = (r.lo + r.hi) / 2
        if e >= NS: continue
        out.append({'td': r.td, 'usd': trade(D, e, r.dir, mid), 'placebo': trade(D, e, -r.dir, D['o'][e] + r.dir * abs(D['o'][e] - mid))})
    return pd.DataFrame(out)


def summ(X, dates):
    X = X.dropna(subset=['usd'])
    if not len(X): return {'n': 0}
    mid = dates[len(dates) // 2]; byd = X.groupby('td').usd.mean()
    return {'n': int(len(X)), 'days': int(X.td.nunique()), 'per_day': round(len(X) / len(dates), 2), 'usd': round(float(X.usd.mean()), 2),
            'by_day': T.day_t(byd), 'h1': round(float(X[X.td < mid].usd.mean()), 2), 'h2': round(float(X[X.td >= mid].usd.mean()), 2),
            'placebo_usd': round(float(X.placebo.dropna().mean()), 2), 'hit_pct': round(100 * float((X.usd > 0).mean()), 1), 'sd_daymean': float(byd.std(ddof=1))}


def analyze(phase, R, K, M):
    from scipy.stats import t as tdist
    from statsmodels.stats.multitest import multipletests
    dates = sorted(M.td.unique()); Dd = mk_days(M); K = K.copy(); K['FT'] = ft_label(Dd, K); fz_path = os.path.join(OUT, f'frozen_{VER}.json')
    frozen = json.load(open(fz_path)) if phase == 'confirm' else {}; res = {'phase': phase, 'days': len(dates), 'window': [dates[0], dates[-1]], 'hazard_rows': len(R), 'breaks': len(K)}
    for s in ('RTH', 'GLX'):
        Rs, Ks = R[R.sess == s].copy(), K[K.sess == s].copy(); o = {'episodes': int(Rs.ep.nunique()), 'resolved_up': int((Rs.y == 1).sum()), 'resolved_down': int((Rs.y == 2).sum())}
        if phase == 'discover':
            scA = scaler(Rs[COVS]); scB = scaler(Ks[COVS_B]); o['modelA'], fA = fit_a(Rs, scA); o['modelB'], fB = fit_b(Ks, scB)
            Rs['score'] = score_a(Rs, scA, fA, READ); theta = float(Rs.score.abs().quantile(0.9)); Ks['p'] = prob_b(Ks, scB, fB); q = float(Ks.p.quantile(2 / 3))
            frozen[s] = {'scA': scA, 'A': fA, 'theta': theta, 'scB': scB, 'B': fB, 'q': q}
        else:
            f = frozen[s]; Rs['score'] = score_a(Rs, f['scA'], f['A'], READ); Ks['p'] = prob_b(Ks, f['scB'], f['B']); theta, q = f['theta'], f['q']
            o['modelA_refit'], _ = fit_a(Rs, f['scA']); o['modelB_refit'], _ = fit_b(Ks, f['scB'])
        T1, T2 = t1_trades(Rs, Dd, theta), t2_trades(Ks, Dd, q); o['T1'], o['T2'] = summ(T1, dates), summ(T2, dates)
        Kd = Ks[Ks.FT.notna()]; o['all_breaks_ft_rate'] = round(float(Kd.FT.mean()), 3) if len(Kd) else None
        o['T1_direction_right_pct'] = None
        if len(Rs):
            first = Rs.dropna(subset=['score'])[lambda x: x.score.abs() >= theta].sort_values('t').groupby('ep').head(1)
            ends = Rs.groupby('ep').y.max(); fr = first[first.ep.map(ends) > 0]
            if len(fr): o['T1_direction_right_pct'] = round(100 * float(((fr.score > 0) == (fr.ep.map(ends) == 1)).mean()), 1)
        res[s] = o
    if phase == 'discover':
        json.dump(frozen, open(fz_path, 'w'), default=float)
        a, z = WINDOWS['confirm']; nconf = len([f for f in os.listdir(os.path.join(STORES['confirm'], 'NQ')) if f.endswith('.parquet') and a <= f[:-8] <= z]) - 20
        res['power'] = {}
        for s in ('RTH', 'GLX'):
            for tn in ('T1', 'T2'):
                x = res[s][tn]
                if x.get('n'): exp_days = nconf * x['days'] / len(dates); res['power'][f'{tn}|{s}'] = {'confirm_days_expected': int(exp_days), 'mde_usd': round(2.8 * x['sd_daymean'] / np.sqrt(exp_days), 2)}
    else:
        keys, pv = [], []; dv = json.load(open(os.path.join(OUT, f'discover_{VER}.json')))
        for s in ('RTH', 'GLX'):
            for tn in ('T1', 'T2'):
                bd = res[s][tn].get('by_day', {}); db = dv[s][tn].get('by_day', {})
                eligible = db.get('t') is not None and db['t'] >= 1 and db['mean'] > 0      # amendment v2: CONFIRM only trades with DISCOVER by-day mean > 0, t >= 1
                res[s][tn]['confirm_test'] = bool(eligible)
                if eligible and bd.get('t') is not None: keys.append((s, tn)); pv.append(2 * tdist.sf(abs(bd['t']), bd['days'] - 1))
        hp = multipletests(pv, method='holm')[1] if pv else []
        for (s, tn), p in zip(keys, hp):
            x = res[s][tn]; bd = x['by_day']
            x['holm_p'] = round(float(p), 4)
            x['MONEY_PASS'] = bool(x['usd'] > 0 and bd['t'] >= 2 and p < 0.05 and x['h1'] > 0 and x['h2'] > 0 and x['usd'] > x['placebo_usd'])
            x['WATCH'] = bool(x['usd'] > 0 and bd['t'] >= 1.5 and x['h1'] > 0 and x['h2'] > 0)
        for s in ('RTH', 'GLX'):
            d0 = json.load(open(os.path.join(OUT, f'discover_{VER}.json')))[s]['modelA']['table']; d1 = res[s]['modelA_refit']['table']
            cand = [v for v in SIGNED if d0.get(v, {}).get('holm_p', 1) < 0.05]
            pv = [2 * __import__('scipy.stats', fromlist=['norm']).norm.sf(abs(d1[v]['z'])) if np.sign(d1[v]['z']) == np.sign(d0[v]['z']) else 1.0 for v in cand]
            hp = multipletests(pv, method='holm')[1] if pv else []
            res[s]['replicated'] = {v: {'discover_z': d0[v]['z'], 'confirm_z': d1[v]['z'], 'holm_p': round(float(p), 4), 'replicates': bool(p < 0.05)} for v, p in zip(cand, hp)}
    json.dump(res, open(os.path.join(OUT, f'{phase}_{VER}.json'), 'w'), indent=1, default=float); print(json.dumps(res, indent=1, default=float))
    return res


def selftest():
    ok = []; rng = np.random.default_rng(7)
    # 1) episode detection: wide random walk, a tight box at slots 1000-1040 (RTH), then a close above hi + b at slot 1045
    c = 20000 + np.cumsum(rng.normal(0, 3, NS)); c[1000:1045] = 20000 + rng.uniform(-2, 2, 45); c[1045:] = 20020 + np.cumsum(rng.normal(0, 3, NS - 1045))
    h, l = c + 1.0, c - 1.0; r20 = roll20(h, np.max) - roll20(l, np.min); v20 = np.full(NS, 100.0); ref_r = np.full(NS, 20.0); ref_v = np.full(NS, 100.0)
    eps = [e for e in find_episodes(h, l, c, r20, v20, ref_r, ref_v) if 990 <= e['t0'] <= 1045]
    e = eps[0] if eps else {}
    ok.append(('episode opens at 1019 (first all-box window), resolves UP at 1045', e.get('t0') == 1019 and e.get('dir') == 1 and e.get('j') == 1045 and e.get('mins', [0])[-1] == 1044))
    ok.append(('no new episode until a window starts after the break', all(x['ws'] > 1045 for x in find_episodes(h, l, c, r20, v20, ref_r, ref_v) if x['t0'] > 1045)))
    # 2) expiry: a box that never breaks ends after EXPIRE minutes
    c2 = np.full(NS, 20000.0) + rng.uniform(-1, 1, NS); h2, l2 = c2 + 0.5, c2 - 0.5; r2 = roll20(h2, np.max) - roll20(l2, np.min)
    e2 = [x for x in find_episodes(h2, l2, c2, r2, v20, ref_r, ref_v) if x['sess'] == 'RTH']
    ok.append(('unbroken box expires at 120 min', bool(e2) and e2[0]['dir'] == 0 and len(e2[0]['mins']) == EXPIRE + 1))
    # 3) edge_cum, slope15
    px = np.array([10.0, 10.0, 11.9, 12.0, 8.0, 8.1]); sz = np.ones(6); sd = np.array([1, -1, 1, 1, -1, 1])
    eb, es_, vv = edge_cum(px, sz, sd, 0, 6, 11.5, 8.5)
    ok.append(('edge_cum counts top buys / bottom sells', eb[-1] == 2 and es_[-1] == 1 and vv[-1] == 6))
    ok.append(('slope15 of a line', abs(slope15(np.arange(15) * 2.0 + 5) - 2.0) < 1e-9))
    # 4) MNLogit contrast on synthetic hazard rows with a known effect (EDGE pushes UP, everything else noise)
    n = 30000; df = pd.DataFrame(rng.normal(size=(n, len(COVS))), columns=COVS); df['td'] = np.repeat(np.arange(300), n // 300).astype(str)
    lu, ld = -3 + 0.8 * df.EDGE, -3 - 0.8 * df.EDGE; pu, pd_ = np.exp(lu), np.exp(ld); den = 1 + pu + pd_; u = rng.uniform(size=n)
    df['y'] = np.where(u < pu / den, 1, np.where(u < (pu + pd_) / den, 2, 0))
    tab, fz = fit_a(df, scaler(df[COVS]))
    ok.append(('hazard contrast finds EDGE (delta ~1.6, big z) and not RET15', abs(tab['table']['EDGE']['delta_up_minus_down'] - 1.6) < 0.25 and tab['table']['EDGE']['z'] > 8 and abs(tab['table']['RET15']['z']) < 3.5))
    sc = score_a(df, scaler(df[COVS]), fz); ok.append(('score sign follows EDGE', np.corrcoef(sc, df.EDGE)[0, 1] > 0.9))
    # 5) trade(): long with stop below, 1:1 target hit
    D = {'o': np.full(NS, 100.0), 'h': np.full(NS, 100.5), 'l': np.full(NS, 99.5), 'c': np.full(NS, 100.0), 'sec': np.arange(NS) * 60}
    D['h'][1003] = 106.0; ok.append(('trade 1:1 target pays (5 - 0.25) x 2 - 2', abs(trade(D, 1001, 1, 95.0) - ((5 - 0.25) * 2 - 2)) < 1e-9))
    ok.append(('trade refuses entry at / beyond the stop', trade(D, 1001, 1, 100.0) is None))
    for name, v in ok: print('PASS' if v else 'FAIL', name)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'discover', 'confirm']); ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--sym', default='NQ', choices=['NQ', 'ES'], help='ES = row 469 build only (ES main, NQ companion, es_ files; look 1314 logged by tussle_10am_es.py, no row-453 analysis)')
    a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    if a.sym == 'ES':
        global SYM, PEER, PFX
        SYM, PEER, PFX = 'ES', 'NQ', 'es_'; build(a.phase, a.workers); return
    if a.phase == 'confirm' and not os.path.exists(os.path.join(OUT, f'frozen_{VER}.json')): sys.exit('frozen.json missing: run discover first')
    look = log_look(a.phase, 2 * (len(SIGNED) + 2)); print('look', look, flush=True)
    R, K, M = build(a.phase, a.workers); res = analyze(a.phase, R, K, M); res['look_id'] = look
    json.dump(res, open(os.path.join(OUT, f'{a.phase}_{VER}.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
