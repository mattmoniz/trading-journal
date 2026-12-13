"""Register row 456: do box breaks follow through differently AT a vetted level, AT a prior pivot, or in the middle of nowhere (and THROUGH the level vs AWAY from it)?
Reuses row 453's stored v2 breaks (scratch/tape_state/back_break/*_v2_breaks.parquet), labels, trades; adds causal levels from a new tick pass + a shifted-level placebo.
Prereg docs/BOX_BREAK_LOCATION_PREREG_20261211.md.
Usage: scratch/.venv/bin/python scripts/tape_state/box_break_location.py --phase selftest | levels --era discover|confirm | discover | confirm  [--workers 4]
       (levels is outcome-blind; discover / confirm log their look first, hr-023)"""
import os, sys, json, argparse, subprocess, datetime
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store
import tug_of_war as T, back_break as BB
from audit_value_area import compute_profile

FAMILY = 'box_break_location_20261211'; OUT = os.path.join(BB.OUT, 'location'); NS, RS, W = BB.NS, BB.RTH_SLOT, BB.W
IB_END, RTH_END, SHIFT, PIV_R = RS + 60, RS + 390, 0.37, 1 / 6
FAMS = ('EXTREME', 'VALUE', 'REF')
CLASSES = ['EXTREME_THRU', 'EXTREME_AWAY', 'VALUE_THRU', 'VALUE_AWAY', 'REF_THRU', 'REF_AWAY', 'PIVOT_THRU', 'PIVOT_AWAY', 'CONT_WITH', 'CONT_AGAINST', 'NOWHERE']
CONTRASTS = ['LVL_THRU', 'LVL_AWAY', 'PIV_THRU', 'PIV_AWAY', 'CONT_WITH', 'CONT_AGAINST']     # amendment 1: + continuation of an earlier level fight
CONT_MAX = 120


def log_look(phase, tests):
    win = 'NQ ticks 2016-09..2026-12 (both eras; row 453 v2 breaks)' if phase == 'perlevel' else f'NQ ticks {BB.WINDOWS[phase][0]}..{BB.WINDOWS[phase][1]} ({phase.upper()}; row 453 v2 breaks)'
    lab = ('Row 456 amendment 3 per-level: break / fade by named level x THRU/AWAY x session, DISCOVER pick, CONFIRM Holm, per-level shifted placebo' if phase == 'perlevel'
           else f'Row 456 box break location {phase}: FT / break / fade by vetted level vs prior pivot vs nowhere, THROUGH vs AWAY, shifted-level placebo')
    look = {'family': FAMILY, 'dataWindow': win, 'kind': 'EXPLORE', 'tests': tests, 'label': lab,
            'script': 'scripts/tape_state/box_break_location.py', 'prereg': 'docs/BOX_BREAK_LOCATION_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


# ---------------------------------------------------------------- pure classification (unit-tested)
def classify(lo, hi, b, d, fam_levels, pivots):
    """fam_levels: {'EXTREME': [...], 'VALUE': [...], 'REF': [...]}; pivots: [...]; d = break direction (+1 / -1).
    Returns (class, room): first family (EXTREME, VALUE, REF, PIVOT) with a price in [lo - b, hi + b], THROUGH if that price is on the broken half, else AWAY;
    room = distance from the broken edge to the nearest level / pivot strictly beyond edge + b in the break direction, in box heights (inf if none)."""
    mid, H = (lo + hi) / 2, hi - lo; cls = 'NOWHERE'
    for fam, xs in list(fam_levels.items()) + [('PIVOT', pivots)]:
        near = [x for x in xs if lo - b <= x <= hi + b]
        if near:
            thru = any((x >= mid) if d > 0 else (x <= mid) for x in near)
            cls = f'{fam}_{"THRU" if thru else "AWAY"}'; break
    allx = [x for xs in fam_levels.values() for x in xs] + list(pivots)
    beyond = [(x - hi) if d > 0 else (lo - x) for x in allx if ((x > hi + b) if d > 0 else (x < lo - b))]
    return cls, (min(beyond) / H if beyond and H > 0 else np.inf)


def flags(lo, hi, b, d, fam_levels, pivots):
    """Non-exclusive per-family THROUGH / AWAY flags (descriptive logit)."""
    mid = (lo + hi) / 2; out = {}
    for fam, xs in list(fam_levels.items()) + [('PIVOT', pivots)]:
        near = [x for x in xs if lo - b <= x <= hi + b]; th = [x for x in near if ((x >= mid) if d > 0 else (x <= mid))]
        out[f'F_{fam}_THRU'] = float(bool(th)); out[f'F_{fam}_AWAY'] = float(len(near) > len(th))
    return out


def add_continuation(D, col):
    """Amendment 1: a NOWHERE break becomes CONT_WITH / CONT_AGAINST when an earlier same-day break was AT A LEVEL (EXTREME / VALUE / REF under `col`), resolved before
    this box's window began and at most CONT_MAX minutes before it, and this box's middle lies beyond that earlier box in its break direction (the most recent one wins).
    Uses only box geometry, break minutes and directions: no outcomes."""
    out = D[col].copy()
    for td, g in D.groupby('td', sort=False):
        lv = g[g[col].fillna('').str.match(r'^(EXTREME|VALUE|REF)_')]
        if not len(lv): continue
        for i, r in g[g[col] == 'NOWHERE'].iterrows():
            mid = (r.lo + r.hi) / 2
            c = lv[(lv.j < r.ws) & (r.ws - lv.j <= CONT_MAX) & np.where(lv.dir > 0, mid > lv.hi, mid < lv.lo)]
            if len(c):
                k = c.loc[c.j.idxmax()]; out.at[i] = 'CONT_WITH' if r.dir == k.dir else 'CONT_AGAINST'
    return out


def contrast_of(cls):
    if cls in ('NOWHERE', 'CONT_WITH', 'CONT_AGAINST'): return cls
    if cls is None: return None
    fam, side = cls.split('_')
    return ('PIV_' if fam == 'PIVOT' else 'LVL_') + side


# ---------------------------------------------------------------- pass 1: per-day arrays from ticks (outcome-blind)
def _init(path): store.TICKS = path


def day_pass(d):
    s = store.load_session(d)
    if s is None or len(s) < 1000: return None
    A = BB.slot_bars(s); sl = (s['sec'].to_numpy() // 60).astype(np.int64); k = (sl >= 0) & (sl < NS)
    pv = np.bincount(sl[k], weights=(s['price'] * s['size']).to_numpy()[k], minlength=NS)[:NS]; vv = np.bincount(sl[k], weights=s['size'].to_numpy()[k], minlength=NS)[:NS]
    return {'d': d, 'code': s.attrs.get('code'), 'eoc': bool(s.attrs.get('evening_other_contract')), 'o': A['o'], 'h': A['h'], 'l': A['l'], 'c': A['c'], 'v': A['v'],
            'cpv': np.cumsum(pv), 'cv': np.cumsum(vv), 'cpv_r': np.cumsum(np.where(np.arange(NS) >= RS, pv, 0.0)), 'cv_r': np.cumsum(np.where(np.arange(NS) >= RS, vv, 0.0))}


def prof(h, l, v):
    k = np.isfinite(h) & np.isfinite(l) & np.isfinite(v)
    return compute_profile(h[k], l[k], v[k]) if k.sum() >= 3 else None


def week_start(d):
    x = datetime.date.fromisoformat(d); return (x - datetime.timedelta(days=x.weekday())).isoformat()


def day_levels(B):
    """Static per-day levels from PRIOR days / the current week's first open (same contract only)."""
    out = {}; wk = {}
    for b in B: wk.setdefault(week_start(b['d']), []).append(b)
    weeks = sorted(wk); mo = {}; pm_prof = {}
    for b in B: mo.setdefault(b['d'][:7], []).append(b)
    months = sorted(mo)
    for k, b in enumerate(B):
        L = {}; p = B[k - 1] if k else None
        if p is not None and p['code'] == b['code']:
            r = slice(RS, RTH_END); hh, ll, cc = p['h'][r], p['l'][r], p['c'][r]
            if np.isfinite(cc).any():
                L.update(PD_H=np.nanmax(hh), PD_L=np.nanmin(ll), PD_C=cc[np.isfinite(cc)][-1]); pf = prof(hh, ll, p['v'][r])
                if pf: L.update(PD_POC=pf[0], PD_VAH=pf[1], PD_VAL=pf[2])
        wi = weeks.index(week_start(b['d']))
        if wi > 0:
            P = wk[weeks[wi - 1]]
            if all(x['code'] == b['code'] for x in P):
                L.update(PW_H=max(np.nanmax(x['h']) for x in P), PW_L=min(np.nanmin(x['l']) for x in P))
                pf = prof(np.concatenate([x['h'] for x in P]), np.concatenate([x['l'] for x in P]), np.concatenate([x['v'] for x in P]))
                if pf: L.update(PW_POC=pf[0], PW_VAH=pf[1], PW_VAL=pf[2])
        mi = months.index(b['d'][:7])
        if mi > 0:
            P = mo[months[mi - 1]]
            if len(P) >= 15 and all(x['code'] == b['code'] for x in P):      # amendment 4: prior calendar month, one contract, >= 15 sessions
                L.update(PM_H=max(np.nanmax(x['h']) for x in P), PM_L=min(np.nanmin(x['l']) for x in P))
                if b['d'][:7] not in pm_prof: pm_prof[b['d'][:7]] = prof(np.concatenate([x['h'] for x in P]), np.concatenate([x['l'] for x in P]), np.concatenate([x['v'] for x in P]))
                pf = pm_prof[b['d'][:7]]
                if pf: L.update(PM_POC=pf[0], PM_VAH=pf[1], PM_VAL=pf[2])
        f = wk[week_start(b['d'])][0]; fo = np.flatnonzero(np.isfinite(f['o']))
        if f['code'] == b['code'] and len(fo): L['W_OPEN'] = f['o'][fo[0]]
        fo = np.flatnonzero(np.isfinite(b['o']))
        if len(fo): L['D_OPEN'] = b['o'][fo[0]]
        out[b['d']] = {kk: float(vv) for kk, vv in L.items() if np.isfinite(vv)}
    return out


FAM_OF = {'PD_H': 'EXTREME', 'PD_L': 'EXTREME', 'PW_H': 'EXTREME', 'PW_L': 'EXTREME', 'ON_H': 'EXTREME', 'ON_L': 'EXTREME', 'IB_H': 'EXTREME', 'IB_L': 'EXTREME',
          'PM_H': 'EXTREME', 'PM_L': 'EXTREME', 'PM_VAH': 'VALUE', 'PM_VAL': 'VALUE', 'PM_POC': 'VALUE',
          'PD_VAH': 'VALUE', 'PD_VAL': 'VALUE', 'PD_POC': 'VALUE', 'PW_VAH': 'VALUE', 'PW_VAL': 'VALUE', 'PW_POC': 'VALUE',
          'PD_C': 'REF', 'D_OPEN': 'REF', 'W_OPEN': 'REF', 'RTH_OPEN': 'REF', 'VWAP_S': 'REF', 'VWAP_R': 'REF'}


def levels_at(b, L, ws, sess):
    """All levels known at the box start minute ws, by family."""
    X = named_levels(b, L, ws, sess); fam = {f: [] for f in FAMS}
    for k, x in X.items(): fam[FAM_OF[k]].append(x)
    return fam, sorted(X)


def near_names(X, pivots, lo, hi, b, d, sh=0.0):
    """Amendment 3: every named level (and PIVOT) within [lo - b, hi + b] after a shift sh, as NAME|THRU or NAME|AWAY (non-exclusive)."""
    mid = (lo + hi) / 2; out = set()
    for k, x in list(X.items()) + [('PIVOT', p) for p in pivots]:
        x = x + sh
        if lo - b <= x <= hi + b: out.add(f'{k}|{"THRU" if ((x >= mid) if d > 0 else (x <= mid)) else "AWAY"}')
    return ';'.join(sorted(out))


def named_levels(b, L, ws, sess):
    """All named levels known at the box start minute ws (VWAPs through the bar before ws)."""
    X = dict(L)
    if ws >= 1 and b['cv'][ws - 1] > 0: X['VWAP_S'] = b['cpv'][ws - 1] / b['cv'][ws - 1]
    if sess == 'RTH':
        if np.isfinite(b['h'][:RS]).any(): X.update(ON_H=np.nanmax(b['h'][:RS]), ON_L=np.nanmin(b['l'][:RS]))
        if np.isfinite(b['o'][RS]): X['RTH_OPEN'] = b['o'][RS]
        if ws > RS and b['cv_r'][ws - 1] > 0: X['VWAP_R'] = b['cpv_r'][ws - 1] / b['cv_r'][ws - 1]
        if ws >= IB_END and np.isfinite(b['h'][RS:IB_END]).any(): X.update(IB_H=np.nanmax(b['h'][RS:IB_END]), IB_L=np.nanmin(b['l'][RS:IB_END]))
    return {k: float(x) for k, x in X.items() if np.isfinite(x)}


def day_pivots(prev, b, adr):
    """Causal zigzag over prior session (same contract) + today; returns [(price, ext_idx_today, conf_idx_today)] with indices relative to today's slot 0."""
    parts = ([prev] if prev is not None and prev['code'] == b['code'] else []) + [b]
    c = pd.Series(np.concatenate([x['c'] for x in parts])).ffill().bfill().to_numpy()
    h = np.where(np.isfinite(np.concatenate([x['h'] for x in parts])), np.concatenate([x['h'] for x in parts]), c)
    l = np.where(np.isfinite(np.concatenate([x['l'] for x in parts])), np.concatenate([x['l'] for x in parts]), c)
    off = NS * (len(parts) - 1)
    return [(float(px), ei - off, ci - off) for _, px, ei, ci in T.zigzag(h, l, c, PIV_R * adr)]


def build_levels(era, workers):
    path = BB.STORES[era]; K = pd.read_parquet(os.path.join(BB.OUT, f'{era}_v2_breaks.parquet'))
    t0 = pd.read_parquet(os.path.join(BB.OUT, f'{era}_v2_hazard.parquet'), columns=['ep', 't']).groupby('ep').t.min(); K['ws'] = K.ep.map(t0) - W + 1
    need = sorted(K.td.unique()); allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    i0 = max(0, allx.index(need[0]) - 50); dates = allx[i0:allx.index(need[-1]) + 1]     # 50 earlier sessions so prior-day / week / month levels exist (amendment 4)
    with Pool(workers, initializer=_init, initargs=(path,)) as P: B = [x for x in P.map(day_pass, dates, chunksize=4) if x is not None]
    B.sort(key=lambda x: x['d']); idx = {b['d']: i for i, b in enumerate(B)}; Ls = day_levels(B); print('days', len(B), flush=True)
    rows = []; piv_cache = {}
    for r in K.itertuples():
        if r.td not in idx: rows.append({'ep': r.ep}); continue
        i = idx[r.td]; b = B[i]
        if r.sess == 'GLX' and b['eoc']: rows.append({'ep': r.ep, 'skip': 'evening_other_contract'}); continue
        if r.td not in piv_cache: piv_cache[r.td] = day_pivots(B[i - 1] if i else None, b, r.adr)
        fam, names = levels_at(b, Ls[r.td], int(r.ws), r.sess)
        pv = [px for px, ei, ci in piv_cache[r.td] if ei < r.ws and ci <= r.j]
        o = {'ep': r.ep, 'levels': ','.join(names), 'n_levels': sum(len(v) for v in fam.values()), 'n_piv': len(pv)}
        o['cls'], o['room'] = classify(r.lo, r.hi, r.b, r.dir, fam, pv); o.update(flags(r.lo, r.hi, r.b, r.dir, fam, pv))
        X = named_levels(b, Ls[r.td], int(r.ws), r.sess); o['near'] = near_names(X, pv, r.lo, r.hi, r.b, r.dir)
        o['near_p'] = near_names(X, pv, r.lo, r.hi, r.b, r.dir, SHIFT * r.adr); o['near_m'] = near_names(X, pv, r.lo, r.hi, r.b, r.dir, -SHIFT * r.adr)
        for tag, sg in (('p', 1), ('m', -1)):
            sh = sg * SHIFT * r.adr
            o[f'cls_{tag}'], o[f'room_{tag}'] = classify(r.lo, r.hi, r.b, r.dir, {f: [x + sh for x in v] for f, v in fam.items()}, [x + sh for x in pv])
        rows.append(o)
    os.makedirs(OUT, exist_ok=True); D = K[['td', 'ep', 'sess', 'lo', 'hi', 'H', 'b', 'adr', 'j', 'dir', 'ws']].merge(pd.DataFrame(rows), on='ep', how='left')
    D.to_parquet(os.path.join(OUT, f'{era}_loc.parquet')); print(D.cls.value_counts(dropna=False).to_string()); return D


# ---------------------------------------------------------------- outcomes (row 453 definitions) and judging
def outcomes(era):
    D = pd.read_parquet(os.path.join(OUT, f'{era}_loc.parquet')); M = pd.read_parquet(os.path.join(BB.OUT, f'{era}_v2_minutes.parquet')); Dd = BB.mk_days(M)
    D = D[D.td.isin(Dd)].reset_index(drop=True); D['FT'] = BB.ft_label(Dd, D); brk, fad = [], []
    for r in D.itertuples():
        X = Dd[r.td]; e = r.j + 1; mid = (r.lo + r.hi) / 2
        if e >= NS: brk.append(np.nan); fad.append(np.nan); continue
        a = BB.trade(X, e, r.dir, mid); f = BB.trade(X, e, -r.dir, X['o'][e] + r.dir * abs(X['o'][e] - mid))
        brk.append(np.nan if a is None else a); fad.append(np.nan if f is None else f)
    D['BRK'], D['FADE'] = brk, fad
    for c in ('cls', 'cls_p', 'cls_m'): D[c] = add_continuation(D, c)
    for c in ('cls', 'cls_p', 'cls_m'): D['con' + c[3:]] = D[c].map(lambda x: contrast_of(x) if isinstance(x, str) else None)
    return D, sorted(M.td.unique())


def fit_contrasts(K, col):
    import statsmodels.api as sm
    from scipy.stats import norm
    k = K[K[col].notna() & K.FT.notna()]; X = pd.DataFrame({c: (k[col] == c).astype(float) for c in CONTRASTS}, index=k.index)
    keep = [c for c in CONTRASTS if X[c].sum() >= 20]; X = sm.add_constant(X[keep], has_constant='add')
    res = sm.Logit(k.FT.to_numpy(), X).fit(disp=0, maxiter=100, cov_type='cluster', cov_kwds={'groups': pd.factorize(k.td)[0]})
    out = {'NOWHERE': {'n': int((k[col] == 'NOWHERE').sum()), 'ft': round(float(k.FT[k[col] == 'NOWHERE'].mean()), 3)}}
    for c in keep:
        z = float(res.tvalues[c]); out[c] = {'n': int(X[c].sum()), 'ft': round(float(k.FT[k[col] == c].mean()), 3), 'coef': round(float(res.params[c]), 4), 'z': round(z, 2), 'p': float(2 * norm.sf(abs(z)))}
    return out


def posthoc(K):
    """Amendment 2 (declared before CONFIRM): GLX only, (a) CONT pooled FT > NOWHERE, (b) EXTREME+VALUE pooled FT < NOWHERE; one-sided, Holm over 2."""
    import statsmodels.api as sm
    from scipy.stats import norm
    from statsmodels.stats.multitest import multipletests
    g = K[(K.sess == 'GLX') & K.FT.notna() & K.cls.notna()].copy()
    g['ph'] = np.where(g.cls.str.startswith('CONT_'), 'CONT', np.where(g.cls.str.match(r'^(EXTREME|VALUE)_'), 'EV', np.where(g.cls == 'NOWHERE', 'NOWHERE', None)))
    g = g[g.ph.notna()]; X = sm.add_constant(pd.DataFrame({'CONT': (g.ph == 'CONT').astype(float), 'EV': (g.ph == 'EV').astype(float)}), has_constant='add')
    res = sm.Logit(g.FT.to_numpy(), X).fit(disp=0, cov_type='cluster', cov_kwds={'groups': pd.factorize(g.td)[0]})
    p = [float(norm.sf(res.tvalues['CONT'])), float(norm.cdf(res.tvalues['EV']))]; hp = multipletests(p, method='holm')[1]
    ft = g.groupby('ph').FT.agg(['mean', 'size']).round(3).to_dict('index')
    return {'ft': ft, 'a_CONT_gt_NOWHERE': {'z': round(float(res.tvalues['CONT']), 2), 'holm_p': round(float(hp[0]), 4)},
            'b_EV_lt_NOWHERE': {'z': round(float(res.tvalues['EV']), 2), 'holm_p': round(float(hp[1]), 4)}}


def money(x, dates):
    mid = dates[len(dates) // 2]; o = {}
    for s in ('BRK', 'FADE'):
        g = x.dropna(subset=[s])
        if not len(g): o[s] = {'n': 0}; continue
        o[s] = {'n': int(len(g)), 'usd': round(float(g[s].mean()), 2), 'by_day': T.day_t(g.groupby('td')[s].mean()),
                'h1': round(float(g[g.td < mid][s].mean()), 2) if (g.td < mid).any() else None, 'h2': round(float(g[g.td >= mid][s].mean()), 2) if (g.td >= mid).any() else None}
    return o


def table(K, col, dates):
    out = {}
    for (s, c), g in K[K[col].notna()].groupby(['sess', col]):
        m = money(g, dates); out[f'{s}|{c}'] = {'n': int(len(g)), 'days': int(g.td.nunique()), 'ft': round(float(g.FT.mean()), 3),
                                                'brk_usd': m['BRK'].get('usd'), 'brk_t': m['BRK'].get('by_day', {}).get('t'), 'fade_usd': m['FADE'].get('usd'), 'fade_t': m['FADE'].get('by_day', {}).get('t')}
    return out


def table_dir(K, dates):
    out = {}
    for (s, c, d), g in K[K.cls.notna()].groupby(['sess', 'cls', 'dir']):
        m = money(g, dates); out[f'{s}|{c}|{"UP" if d > 0 else "DOWN"}'] = {'n': int(len(g)), 'ft': round(float(g.FT.mean()), 3), 'brk_usd': m['BRK'].get('usd'),
                                                                            'brk_t': m['BRK'].get('by_day', {}).get('t'), 'fade_usd': m['FADE'].get('usd')}
    return out


def flag_logit(Ks):
    import statsmodels.api as sm
    cols = [c for c in Ks.columns if c.startswith('F_')]; k = Ks[Ks.FT.notna()].dropna(subset=cols); X = sm.add_constant(k[cols], has_constant='add')
    res = sm.Logit(k.FT.to_numpy(), X).fit(disp=0, maxiter=100, cov_type='cluster', cov_kwds={'groups': pd.factorize(k.td)[0]})
    return {c: {'coef': round(float(res.params[c]), 4), 'z': round(float(res.tvalues[c]), 2), 'n_on': int(k[c].sum())} for c in cols}


def room_table(Ks):
    out = {}
    for lab, m in (('room<1H', Ks.room < 1), ('room>=1H', Ks.room >= 1)):
        g = Ks[m & Ks.FT.notna()]; out[lab] = {'n': int(len(g)), 'ft': round(float(g.FT.mean()), 3) if len(g) else None, 'brk_usd': round(float(g.BRK.mean()), 2) if len(g) else None}
    return out


def analyze(phase):
    from scipy.stats import norm
    from statsmodels.stats.multitest import multipletests
    K, dates = outcomes(phase); res = {'phase': phase, 'days': len(dates), 'window': [dates[0], dates[-1]], 'breaks': int(len(K)), 'classified': int(K.cls.notna().sum()),
                                       'skipped': K.get('skip', pd.Series(dtype=object)).value_counts().to_dict()}
    for s in ('RTH', 'GLX'):
        Ks = K[K.sess == s]; o = {'real': fit_contrasts(Ks, 'con'), 'placebo_plus': fit_contrasts(Ks, 'con_p'), 'placebo_minus': fit_contrasts(Ks, 'con_m'),
                                  'room': room_table(Ks), 'flags': flag_logit(Ks), 'all_ft': round(float(Ks.FT.mean()), 3), 'all_money': money(Ks, dates)}
        o['median_levels_near_box'] = float(Ks.n_levels.median()); res[s] = o
    res['table'] = table(K, 'cls', dates); res['table_placebo_plus'] = table(K, 'cls_p', dates); res['table_contrast'] = table(K, 'con', dates); res['table_by_direction'] = table_dir(K, dates)
    keys = [(s, c) for s in ('RTH', 'GLX') for c in CONTRASTS if c in res[s]['real']]
    if phase == 'discover':
        hp = multipletests([res[s]['real'][c]['p'] for s, c in keys], method='holm')[1]; fwd = []
        for (s, c), p in zip(keys, hp):
            x = res[s]['real'][c]; zpl = np.mean([res[s][pl][c]['z'] for pl in ('placebo_plus', 'placebo_minus') if c in res[s][pl]] or [0.0])
            sg = np.sign(x['z']); x['holm_p'] = round(float(p), 4); x['placebo_z'] = round(float(zpl), 2)
            x['forward'] = bool(p < 0.05 and sg * (x['z'] - zpl) >= 2 and x['n'] >= 100)
            if x['forward']:
                m = res['table_contrast'][f'{s}|{c}']; side = 'BRK' if (m['brk_usd'] or -1e9) >= (m['fade_usd'] or -1e9) else 'FADE'
                fwd.append({'sess': s, 'contrast': c, 'sign': int(sg), 'side': side})
        res['forwarded'] = fwd
    else:
        dv = json.load(open(os.path.join(OUT, 'discover.json'))); fwd = dv.get('forwarded', []); pv = []
        for f in fwd:
            x = res[f['sess']]['real'].get(f['contrast']); pv.append(float(norm.sf(f['sign'] * x['z'])) if x else 1.0)
        res['posthoc_amendment2'] = posthoc(K)
        hp = multipletests(pv, method='holm')[1] if pv else []; res['confirm'] = []
        for f, p in zip(fwd, hp):
            g = K[(K.sess == f['sess']) & (K.con == f['contrast'])]; m = money(g, dates); oth = 'FADE' if f['side'] == 'BRK' else 'BRK'; ms = m[f['side']]
            okc = bool(p < 0.05); okm = bool(okc and ms.get('by_day', {}).get('t') is not None and ms['by_day']['t'] >= 2 and (ms['h1'] or 0) > 0 and (ms['h2'] or 0) > 0 and ms['usd'] > (m[oth].get('usd') or -1e9))
            res['confirm'].append({**f, 'one_sided_holm_p': round(float(p), 4), 'contrast_confirmed': okc, 'money': m, 'money_pass': okm})
    res['look_id'] = LOOK
    json.dump(res, open(os.path.join(OUT, f'{phase}.json'), 'w'), indent=1, default=float); print(json.dumps(res, indent=1, default=float)); return res


LOOK = None
LONG = {'PD_H', 'PD_L', 'PD_C', 'PD_VAH', 'PD_VAL', 'PD_POC', 'PW_H', 'PW_L', 'PW_VAH', 'PW_VAL', 'PW_POC', 'W_OPEN', 'PM_H', 'PM_L', 'PM_VAH', 'PM_VAL', 'PM_POC'}
INTRA = {'ON_H', 'ON_L', 'IB_H', 'IB_L', 'VWAP_S', 'VWAP_R', 'D_OPEN', 'RTH_OPEN', 'PIVOT'}


def vix_days():
    """Amendment 4: row 163 flag (prior-close VIX1D / VIX, top tercile of trailing 60), via the same daily_doors functions intraday_brakes uses. Returns {date: 'HIGH'|'NORMAL'}."""
    sys.path[:0] = [os.path.join(ROOT, 'scripts', 'fire_sim'), os.path.join(ROOT, 'scripts', 'vx_flow')]
    import daily_doors as dd, intraday_brakes as IB
    x = dd.prepare(); r = x['VIX1D'] / x['VIX']; pct = dd.pct_trailing(r, n=IB.TRAILING_SESSIONS).dropna()
    hi = IB.load_vix1d_vix_top_tercile_dates(); out = {d.strftime('%Y-%m-%d'): ('HIGH' if v >= 2 / 3 else 'NORMAL') for d, v in pct.items()}
    assert {d for d, v in out.items() if v == 'HIGH'} == hi, 'vix flag differs from intraday_brakes'
    return out


def horizon(K):
    """Amendment 4: LONG_ONLY / INTRA_ONLY / BOTH / NONE per box, and the trade WITH the level (FADE if all that group's levels are THRU, BREAK if all AWAY)."""
    grp, side = [], []
    for nr in K.near.fillna(''):
        it = [x.split('|') for x in nr.split(';') if x]; lg = [sd for nm, sd in it if nm in LONG]; ig = [sd for nm, sd in it if nm in INTRA]
        g = 'BOTH' if lg and ig else 'LONG_ONLY' if lg else 'INTRA_ONLY' if ig else 'NONE'; grp.append(g)
        ss = set(lg if g == 'LONG_ONLY' else ig if g == 'INTRA_ONLY' else [])
        side.append(ss.pop() if len(ss) == 1 else None)
    K = K.copy(); K['hgrp'], K['hside'] = grp, side
    K['WITH'] = np.where(K.hside == 'THRU', K.FADE, np.where(K.hside == 'AWAY', K.BRK, np.nan))
    K['WORKS'] = np.where(K.hside == 'THRU', 1 - K.FT, np.where(K.hside == 'AWAY', K.FT, np.nan))
    return K


def horizon_test(K, dates, sess, favour):
    import statsmodels.api as sm
    from scipy.stats import norm
    g = K[(K.sess == sess) & K.hgrp.isin(['LONG_ONLY', 'INTRA_ONLY']) & K.WITH.notna()]
    x = (g.hgrp == favour).astype(float); X = sm.add_constant(x.rename('FAV'), has_constant='add')
    res = sm.OLS(g.WITH.to_numpy(), X).fit(cov_type='cluster', cov_kwds={'groups': pd.factorize(g.td)[0]}); z = float(res.tvalues['FAV'])
    out = {'favoured': favour, 'diff_usd': round(float(res.params['FAV']), 2), 'z': round(z, 2), 'p_one_sided': round(float(norm.sf(z)), 4)}
    for h in ('LONG_ONLY', 'INTRA_ONLY'):
        q = g[g.hgrp == h]; m = money(q.assign(BRK=q.WITH), dates)['BRK']
        out[h] = {'n': int(len(q)), 'works_rate': round(float(q.WORKS.mean()), 3), 'with_usd': m.get('usd'), 'with_t': m.get('by_day', {}).get('t'), 'h1': m.get('h1'), 'h2': m.get('h2'),
                  'thru_n': int((q.hside == 'THRU').sum()), 'away_n': int((q.hside == 'AWAY').sum())}
    return out


def perlevel_cells(K, dates, era):
    rows = []
    for col in ('near', 'near_p', 'near_m'):
        E = K[['td', 'sess', 'FT', 'BRK', 'FADE', col]].copy(); E[col] = E[col].fillna('').str.split(';'); E = E.explode(col); E = E[E[col] != '']
        for (sess, cell), g in E.groupby(['sess', col]):
            m = money(g, dates); r = {'era': era, 'kind': col, 'sess': sess, 'cell': cell, 'n': int(len(g)), 'ft': round(float(g.FT.mean()), 3)}
            for sd, k in (('BRK', 'brk'), ('FADE', 'fade')):
                x = m[sd]; bd = x.get('by_day', {})
                r.update({k: x.get('usd'), f'{k}_t': bd.get('t'), f'{k}_days': bd.get('days'), f'{k}_h1': x.get('h1'), f'{k}_h2': x.get('h2')})
            rows.append(r)
    for sess, g in K[K.cls == 'NOWHERE'].groupby('sess'):
        m = money(g, dates); rows.append({'era': era, 'kind': 'near', 'sess': sess, 'cell': 'NOWHERE', 'n': int(len(g)), 'ft': round(float(g.FT.mean()), 3),
                                          'brk': m['BRK'].get('usd'), 'brk_t': m['BRK'].get('by_day', {}).get('t'), 'fade': m['FADE'].get('usd'), 'fade_t': m['FADE'].get('by_day', {}).get('t')})
    return rows


def perlevel():
    """Amendment 3: per named level x THRU/AWAY x session, BREAK and FADE trades; DISCOVER picks (n >= 60, better side by-day t >= 2), CONFIRM tests that side, Holm."""
    from scipy.stats import t as tdist
    from statsmodels.stats.multitest import multipletests
    rows = []; HZ = {}; VX = vix_days(); KD = None
    for era in ('discover', 'confirm'):
        K, dates = outcomes(era); rows += perlevel_cells(K, dates, era); K = horizon(K)
        HZ[era] = {'GLX': horizon_test(K, dates, 'GLX', 'LONG_ONLY'), 'RTH': horizon_test(K, dates, 'RTH', 'INTRA_ONLY'),
                   'groups': {f'{a}|{b}': int(n) for (a, b), n in K.groupby(['sess', 'hgrp']).size().items()}}
        if era == 'discover':
            K['vix'] = K.td.map(VX); KD = (K, dates)
            HZ['discover_by_vix'] = {v: {'GLX': horizon_test(K[K.vix == v], dates, 'GLX', 'LONG_ONLY'), 'RTH': horizon_test(K[K.vix == v], dates, 'RTH', 'INTRA_ONLY'),
                                         'days': int(K[K.vix == v].td.nunique())} for v in ('HIGH', 'NORMAL')}
            HZ['discover_vix_unflagged_days'] = int(K[K.vix.isna()].td.nunique())
    from scipy.stats import norm as _n
    from statsmodels.stats.multitest import multipletests as _mt
    hp = _mt([HZ['confirm'][s_]['p_one_sided'] for s_ in ('GLX', 'RTH')], method='holm')[1]
    for s_, h in zip(('GLX', 'RTH'), hp):
        c = HZ['confirm'][s_]; c['holm_p'] = round(float(h), 4); fav = c['favoured']
        c['SUPPORTED'] = bool(HZ['discover'][s_]['p_one_sided'] < 0.10 and h < 0.05)
        c['MONEY'] = bool(c[fav]['with_usd'] is not None and c[fav]['with_usd'] > 0 and (c[fav]['with_t'] or 0) >= 2)
    Tb = pd.DataFrame(rows); Tb.to_csv(os.path.join(OUT, 'perlevel_cells.csv'), index=False)
    D = Tb[(Tb.era == 'discover') & (Tb.kind == 'near') & (Tb.cell != 'NOWHERE') & (Tb.n >= 60)].copy()
    D['side'] = np.where(D.brk_t.fillna(-9) >= D.fade_t.fillna(-9), 'brk', 'fade'); D['best_t'] = np.where(D.side == 'brk', D.brk_t, D.fade_t)
    cand = D[D.best_t >= 2.0]; C = Tb[Tb.era == 'confirm'].set_index(['kind', 'sess', 'cell']); res = []
    for r in cand.itertuples():
        k = r.side; c = C.loc[('near', r.sess, r.cell)] if ('near', r.sess, r.cell) in C.index else None
        if c is None or c[f'{k}_t'] is None or not np.isfinite(c[f'{k}_t']): res.append({'sess': r.sess, 'cell': r.cell, 'side': k, 'p': 1.0}); continue
        pl = [C.loc[(pk, r.sess, r.cell)][k] for pk in ('near_p', 'near_m') if (pk, r.sess, r.cell) in C.index]
        res.append({'sess': r.sess, 'cell': r.cell, 'side': k, 'discover_n': int(r.n), 'discover_usd': getattr(r, k), 'discover_t': r.best_t,
                    'confirm_n': int(c.n), 'confirm_usd': c[k], 'confirm_t': c[f'{k}_t'], 'confirm_h1': c[f'{k}_h1'], 'confirm_h2': c[f'{k}_h2'],
                    'confirm_placebo_usd': round(float(np.nanmean(pl)), 2) if pl else None, 'p': float(tdist.sf(c[f'{k}_t'], c[f'{k}_days'] - 1))})
    hp = multipletests([x['p'] for x in res], method='holm')[1] if res else []
    for x, h in zip(res, hp):
        x['holm_p'] = round(float(h), 4)
        x['PASS'] = bool(h < 0.05 and (x.get('confirm_h1') or 0) > 0 and (x.get('confirm_h2') or 0) > 0 and x.get('confirm_usd', 0) > (x.get('confirm_placebo_usd') if x.get('confirm_placebo_usd') is not None else -1e9))
    K, dates = KD
    for x in res:
        E = K[K.near.fillna('').str.split(';').map(lambda L_: x['cell'] in L_) & (K.sess == x['sess'])]; col = 'BRK' if x['side'] == 'brk' else 'FADE'
        x['discover_by_vix'] = {v: {'n': int((E.vix == v).sum()), 'usd': round(float(E[E.vix == v][col].mean()), 2) if (E.vix == v).any() else None} for v in ('HIGH', 'NORMAL')}
    out = {'look_id': LOOK, 'horizon': HZ, 'n_cells_screened': int(len(D)), 'n_candidates': int(len(cand)), 'candidates': res}
    json.dump(out, open(os.path.join(OUT, 'perlevel.json'), 'w'), indent=1, default=float); print(json.dumps(out, indent=1, default=float)); return out


def selftest():
    ok = []; F = lambda e=(), v=(), r=(): {'EXTREME': list(e), 'VALUE': list(v), 'REF': list(r)}
    ok.append(('up break, level just above hi -> EXTREME_THRU', classify(100, 110, 2.5, 1, F(e=[111]), [])[0] == 'EXTREME_THRU'))
    ok.append(('up break, level at lo -> AWAY', classify(100, 110, 2.5, 1, F(v=[100.5]), [])[0] == 'VALUE_AWAY'))
    ok.append(('down break, level at lo -> THRU', classify(100, 110, 2.5, -1, F(r=[99]), [])[0] == 'REF_THRU'))
    ok.append(('family order: EXTREME beats VALUE', classify(100, 110, 2.5, 1, F(e=[100], v=[110]), [])[0] == 'EXTREME_AWAY'))
    ok.append(('pivot only -> PIVOT; none -> NOWHERE', classify(100, 110, 2.5, 1, F(), [109])[0] == 'PIVOT_THRU' and classify(100, 110, 2.5, 1, F(e=[150]), [80])[0] == 'NOWHERE'))
    ok.append(('room = nearest beyond edge + b in H', abs(classify(100, 110, 2.5, 1, F(e=[140, 125]), [113])[1] - 0.3) < 1e-9 and abs(classify(100, 110, 2.5, 1, F(e=[140, 125]), [])[1] - 1.5) < 1e-9 and classify(100, 110, 2.5, -1, F(e=[140]), [])[1] == np.inf))
    ok.append(('contrast map', contrast_of('VALUE_THRU') == 'LVL_THRU' and contrast_of('PIVOT_AWAY') == 'PIV_AWAY' and contrast_of('NOWHERE') == 'NOWHERE'))
    # levels_at causality: VWAP read through ws-1 only; IB only for ws >= 10:30; ON / RTH levels only in RTH
    n = np.arange(NS, dtype=float); b = {'o': 100 + n * 0, 'h': 101 + n * 0, 'l': 99 + n * 0, 'cpv': np.cumsum(np.where(n < 1000, 100.0, 200.0)), 'cv': np.cumsum(np.ones(NS)),
                                         'cpv_r': np.cumsum(np.where(n >= RS, np.where(n < 1000, 100.0, 200.0), 0.0)), 'cv_r': np.cumsum((n >= RS).astype(float))}
    fam, names = levels_at(b, {}, 1000, 'RTH')
    ok.append(('VWAP at ws=1000 ignores bars >= ws', abs([x for x in fam['REF'] if abs(x - 100) < 1e-9].__len__() - 3) == 0 and 'IB_H' in names and 'ON_H' in names))
    _, n2 = levels_at(b, {}, 980, 'RTH'); _, n3 = levels_at(b, {}, 400, 'GLX')
    ok.append(('no IB before 10:30, no ON / RTH levels in GLX', 'IB_H' not in n2 and not ({'ON_H', 'RTH_OPEN', 'VWAP_R', 'IB_H'} & set(n3))))
    ok.append(('flags non-exclusive', flags(100, 110, 2.5, 1, F(e=[100], v=[110]), [])['F_VALUE_THRU'] == 1.0 and flags(100, 110, 2.5, 1, F(e=[100], v=[110]), [])['F_EXTREME_AWAY'] == 1.0))
    # contrast logit finds a planted FT lift in LVL_THRU and nothing in PIV_AWAY
    rng = np.random.default_rng(3); m = 20000; con = rng.choice(['NOWHERE'] + CONTRASTS, m, p=[.4] + [.1] * 6)
    K = pd.DataFrame({'con': con, 'td': rng.integers(0, 500, m).astype(str)}); K['FT'] = (rng.uniform(size=m) < np.where(con == 'LVL_THRU', 0.55, 0.42)).astype(float)
    r = fit_contrasts(K, 'con'); ok.append(('logit finds planted LVL_THRU lift, not PIV_AWAY', r['LVL_THRU']['z'] > 6 and abs(r['PIV_AWAY']['z']) < 3.5))
    # continuation: NOWHERE box above an earlier up-break at a level (within 120 min) -> CONT_WITH (up) / CONT_AGAINST (down); too late or not beyond -> stays NOWHERE
    C = pd.DataFrame({'td': ['d'] * 5, 'lo': [100, 120, 120, 120, 104], 'hi': [110, 128, 128, 128, 109], 'j': [500, 560, 900, 700, 600], 'ws': [480, 540, 800, 560, 560],
                      'dir': [1, 1, 1, -1, 1], 'c': ['VALUE_THRU', 'NOWHERE', 'NOWHERE', 'NOWHERE', 'NOWHERE']})
    cc = add_continuation(C, 'c').tolist()
    ok.append(('continuation with / against / too late / not beyond', cc == ['VALUE_THRU', 'CONT_WITH', 'NOWHERE', 'CONT_AGAINST', 'NOWHERE']))
    Kh = pd.DataFrame({'near': ['PD_H|THRU', 'ON_H|AWAY;PIVOT|AWAY', 'PD_H|THRU;ON_H|AWAY', 'PW_L|THRU;PD_C|AWAY', ''], 'FT': [0.0, 1.0, 1.0, 0.0, 1.0], 'BRK': [-5.0, 7.0, 1, 1, 1], 'FADE': [3.0, -9.0, 1, 1, 1]})
    Hh = horizon(Kh)
    ok.append(('horizon groups + WITH side', Hh.hgrp.tolist() == ['LONG_ONLY', 'INTRA_ONLY', 'BOTH', 'LONG_ONLY', 'NONE'] and Hh.WITH.tolist()[:2] == [3.0, 7.0]
               and np.isnan(Hh.WITH.iloc[3]) and Hh.WORKS.tolist()[:2] == [1.0, 1.0]))
    nn = near_names({'PD_H': 111.0, 'PD_L': 100.0, 'ON_H': 150.0}, [109.0], 100, 110, 2.5, 1)
    ok.append(('near_names: up break, PD_H THRU, PD_L AWAY, PIVOT THRU, far ON_H absent', nn == 'PD_H|THRU;PD_L|AWAY;PIVOT|THRU'))
    for nm, v in ok: print('PASS' if v else 'FAIL', nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


def main():
    global LOOK
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'levels', 'discover', 'confirm', 'perlevel']); ap.add_argument('--era', choices=['discover', 'confirm'])
    ap.add_argument('--workers', type=int, default=4); ap.add_argument('--look', help='reuse a look id whose run crashed before any output (perlevel only)'); a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    if a.phase == 'levels': build_levels(a.era, a.workers); return
    if a.phase == 'perlevel':
        LOOK = a.look or log_look('perlevel', 82); print('look', LOOK, flush=True); perlevel(); return
    if a.phase == 'confirm' and not os.path.exists(os.path.join(OUT, 'discover.json')): sys.exit('discover.json missing')
    LOOK = log_look(a.phase, 12 if a.phase == 'discover' else 2); print('look', LOOK, flush=True); analyze(a.phase)


if __name__ == '__main__':
    main()
