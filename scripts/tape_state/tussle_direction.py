"""Register row 459: THE TUSSLE DIRECTION MODEL (step 3 of the user's probabilistic tussle plan, 2026-12-11).
One calibrated model at the resolution minute of each level fight: P(the winner's 1R comes before its stop). The top tier follows or fades.
Prereg docs/TUSSLE_DIRECTION_MODEL_PREREG_20261211.md (frozen before this model read any outcome).
Inputs: row 457 FULL (learn_resolutions.parquet, built at the close of minute u = t_res) + D, the day-so-far inputs built here from minute bars
through u only (entry is at u+1's open; bars are stamped at their start, cv-118).
Usage: scratch/.venv/bin/python scripts/tape_state/tussle_direction.py --build | --selftest | --fit
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T                                           # noqa: E402
import level_fight_models as M                                   # noqa: E402
import validate as V                                             # noqa: E402
FAMILY = 'tussle_direction_model_20261211'
LF = os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight'); OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_dir')
RTH0 = T.RTH0; COST = 1.0; TIER_Q = 0.80; NPERM = 20; SEED = 459
D_COLS = ['D_VWAP', 'D_POSDAY', 'D_ROOM', 'D_LEFT', 'D_SLOPE60', 'D_DELTA', 'D_PDC', 'D_GAP', 'D_F15', 'D_F60', 'D_FIGHTS', 'D_LAST']


def log_look(label, tests):
    look = {'family': FAMILY, 'dataWindow': 'NQ ticks/minutes LEARN 2023-04..2025-06 (row 457 S trades)', 'kind': 'EXPLORE', 'tests': tests, 'label': label,
            'script': 'scripts/tape_state/tussle_direction.py', 'prereg': 'docs/TUSSLE_DIRECTION_MODEL_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def day_feats(D, u, wd, adr, fights):
    """D inputs at the close of minute u (minutes from 18:00), signed toward wd. fights = [(t_res, win_dir)] of OTHER fights that day."""
    sec = D['sec']; i = int(np.searchsorted(sec, u * 60))
    if i >= len(sec) or sec[i] != u * 60: return None
    s0 = RTH0 if u * 60 >= RTH0 else 0; a = int(np.searchsorted(sec, s0)); z = i + 1
    h, l, c, v = D['h'][a:z], D['l'][a:z], D['c'][a:z], D['v'][a:z]
    cu = D['c'][i]; hi, lo = h.max(), l.min(); vs = v.sum()
    tp = (h + l + c) / 3; vwap = (tp * v).sum() / vs if vs > 0 else cu
    r = {'D_VWAP': wd * (cu - vwap) / adr, 'D_POSDAY': wd * (((cu - lo) / (hi - lo) if hi > lo else 0.5) - 0.5),
         'D_ROOM': ((hi - cu) if wd > 0 else (cu - lo)) / adr, 'D_LEFT': (adr - (hi - lo)) / adr}
    j = int(np.searchsorted(sec, u * 60 - 3600)); r['D_SLOPE60'] = wd * (cu - D['o'][j]) / adr if j < i else 0.0
    bs = (D['buy'][a:z] - D['sell'][a:z]).sum(); r['D_DELTA'] = wd * bs / vs if vs > 0 else 0.0
    pdc = D['lv_prior'][2] if len(D['lv_prior']) > 2 else np.nan; r['D_PDC'] = wd * (cu - pdc) / adr
    r['D_GAP'] = r['D_F15'] = r['D_F60'] = 0.0
    if s0 == RTH0:
        o930 = D['o'][a]; r['D_GAP'] = wd * (o930 - pdc) / adr
        for key, m in (('D_F15', 15), ('D_F60', 60)):
            k = int(np.searchsorted(sec, RTH0 + m * 60 - 60))
            if u * 60 >= RTH0 + m * 60 - 60 and k <= i and sec[k] == RTH0 + m * 60 - 60: r[key] = float(wd * np.sign(D['c'][k] - o930))
    prior = sorted((t, w) for t, w in fights if t < u)
    r['D_FIGHTS'] = float(sum(wd * w for _, w in prior)); r['D_LAST'] = float(wd * prior[-1][1]) if prior else 0.0
    return r


def load_trades():
    H = pd.read_parquet(os.path.join(LF, 'hold_learn.parquet'), columns=['eid', 'td', 'X_T1', 'X_T1_kind', 'sess', 'adr', 'win_dir', 'stop_pts'])
    R = pd.read_parquet(os.path.join(LF, 'learn_resolutions.parquet')); R['eid'] = R.td + '#' + R.ep_t.astype(int).astype(str)
    R = R.drop(columns=[c for c in ('td', 'sess', 'adr', 'win_dir', 'stop_pts') if c in R.columns])
    return H.merge(R, on='eid', how='inner', validate='one_to_one')


def build():
    X = load_trades(); E = pd.read_parquet(os.path.join(LF, 'learn_episodes.parquet'))
    E = E[E.res.isin(['BREAK', 'REJECT']) & E.t_res.notna()]; fights = {d: list(zip(g.t_res.astype(int), g.win_dir.astype(int), g.t.astype(int))) for d, g in E.groupby('td')}
    days, _ = T.load_days(); rows = []
    for r in X[['eid', 'td', 'u', 'win_dir', 'adr', 'ep_t']].itertuples():
        D = days.get(r.td); f = None
        if D is not None:
            f = day_feats(D, int(r.u), int(r.win_dir), float(r.adr), [(t, w) for t, w, t0 in fights.get(r.td, []) if t0 != int(r.ep_t)])
        rows.append({'eid': r.eid, **(f or {k: np.nan for k in D_COLS})})
    F = pd.DataFrame(rows); os.makedirs(OUT, exist_ok=True); F.to_parquet(os.path.join(OUT, 'day_feats.parquet'))
    print('built', len(F), 'missing rows', int(F.D_VWAP.isna().sum())); print(F[D_COLS].describe().T[['mean', 'std', 'min', 'max']].round(3).to_string())


def selftest():
    """Prefix invariance: scrambling every bar after minute u never changes the D inputs at u; sign flips with wd."""
    days, dl = T.load_days(); rng = np.random.default_rng(1); ok = bad = 0
    for d in [dl[50], dl[300], dl[600]]:
        D = days[d]; sec = D['sec']
        for u in (int(sec[len(sec) // 3] // 60), int(RTH0 // 60 + 75), int(RTH0 // 60 + 200)):
            fl = [(u - 30, 1), (u - 10, -1), (u + 5, 1)]
            a = day_feats(D, u, 1, float(D['adr']) if np.isfinite(D['adr']) else 300.0, fl)
            D2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in D.items()}; i = int(np.searchsorted(sec, u * 60))
            for k in ('o', 'h', 'l', 'c', 'v', 'buy', 'sell'): D2[k][i + 1:] = rng.uniform(1, 9e4, len(D2[k]) - i - 1)
            b = day_feats(D2, u, 1, float(D['adr']) if np.isfinite(D['adr']) else 300.0, fl)
            if a is None or b is None: continue
            same = all(np.isclose(a[k], b[k], equal_nan=True) for k in D_COLS); bad += not same; ok += same
            c_ = day_feats(D, u, -1, float(D['adr']) if np.isfinite(D['adr']) else 300.0, fl)
            ok += np.isclose(c_['D_VWAP'], -a['D_VWAP']) and np.isclose(c_['D_LEFT'], a['D_LEFT']) and a['D_FIGHTS'] == 0.0 and a['D_LAST'] == -1.0
    print(f'selftest prefix/sign checks ok {ok} bad {bad}'); return bad == 0 and ok >= 10


def frame(all_rows=False):
    """all_rows=True keeps the 1R-cap trades (yb NaN): they are never trained on, but scored (amendment W NOTE: dropping them used the future)."""
    X = load_trades().merge(pd.read_parquet(os.path.join(OUT, 'day_feats.parquet')), on='eid', how='inner', validate='one_to_one')
    if not all_rows: X = X[X.X_T1_kind.isin(['TARGET', 'STOP'])].copy()
    X = X.copy(); X['yb'] = np.where(X.X_T1_kind == 'TARGET', 1.0, np.where(X.X_T1_kind == 'STOP', 0.0, np.nan)); X['w'] = 1.0
    X['WIN_BRK'] = (X.res == 'BREAK').astype(float)
    Fd = pd.read_parquet(os.path.join(OUT, 'fade_ticks.parquet')); X = X.merge(Fd, on='eid', how='inner', validate='one_to_one')
    X['fade_net'] = X.F_T1                                                       # NOTE 2: tick-exact fade (own entry, stop, target)
    X['t_order'] = X.u.astype(int); return X.sort_values(['td', 't_order']).reset_index(drop=True)


def circ_shift(y, rng):
    n = len(y); k = int(rng.integers(int(0.1 * n), int(0.9 * n))); return np.roll(y, k)


def oof(X, cols, perm_seed=None):
    months = sorted(set(X.td.str[:7])); f = M.fold_of(X.td.to_numpy(), months); p = np.full(len(X), np.nan); thr = np.full(len(X), np.nan)
    for k in range(M.NFOLD):
        tr, te = X[(f != k) & X.yb.notna().to_numpy()].copy(), X[f == k]
        if perm_seed is not None: tr['yb'] = circ_shift(tr.yb.to_numpy(), np.random.default_rng(perm_seed * 10 + k))
        pt, m = M.tree_who(tr, te, cols); pin = m.predict(tr[cols].to_numpy(float), num_iteration=m.best_iteration)
        p[f == k] = pt; thr[f == k] = np.quantile(np.abs(pin - 0.5), TIER_Q)
    return p, thr


def tier_net(X, p, thr):
    top = np.abs(p - 0.5) >= thr; fol = p > 0.5
    net = np.where(fol, X.X_T1.to_numpy(), X.fade_net.to_numpy()); hit = np.where(fol, X.yb.to_numpy(), 1 - X.yb.to_numpy())
    return top, fol, net, hit


def boot(x):
    x = np.asarray(x, float)
    return [round(float(x.mean()), 3), *[round(float(v), 3) for v in V.block_ci(x, mean_block=5)], round(float(V.stationary_boot_p(x, mean_block=5)), 4)]


def fit():
    X = frame(); feat_full = M.FULL + ['WIN_BRK']; sets = {'M1': feat_full + D_COLS, 'M_GEOM': M.GEOM + ['WIN_BRK'], 'M_D': M.CTX + ['WIN_BRK'] + D_COLS}
    print('look', log_look('Row 459 tussle direction model RE-SCORE (prereg NOTE 2): same OOF fits and permutations, fades simulated on ticks (look 1271 fade net was biased)', 2), flush=True)
    res = {'n': len(X), 'base_hit': round(float(X.yb.mean()), 4), 'follow_all_net': round(float(X.X_T1.mean()), 3), 'fade_all_net': round(float(X.fade_net.mean()), 3),
           'fade_kinds': X.F_T1_kind.value_counts().to_dict()}; P = {}
    for name, cols in sets.items():
        p, thr = oof(X, cols); P[name] = p; top, fol, net, hit = tier_net(X, p, thr)
        res[name] = {'tier_n': int(top.sum()), 'tier_net': boot(net[top]), 'tier_hit': round(float(hit[top].mean()), 4),
                     'tier_follow_n': int((top & fol).sum()), 'tier_fade_n': int((top & ~fol).sum()),
                     'tier_follow_net': round(float(net[top & fol].mean()), 3) if (top & fol).any() else None,
                     'tier_fade_net': round(float(net[top & ~fol].mean()), 3) if (top & ~fol).any() else None,
                     'logloss': round(float(M.logloss(X.yb.to_numpy(), p).mean()), 5)}
        for s in ('RTH', 'GLX'):
            k = top & (X.sess == s).to_numpy(); res[name][f'tier_{s}'] = [int(k.sum()), round(float(net[k].mean()), 3) if k.any() else None, round(float(hit[k].mean()), 4) if k.any() else None]
        half = X.td.to_numpy() <= sorted(X.td.unique())[len(X.td.unique()) // 2]
        res[name]['tier_halves'] = [round(float(net[top & half].mean()), 3), round(float(net[top & ~half].mean()), 3)]
        print(name, json.dumps(res[name]), flush=True)
    y = X.yb.to_numpy(); td = X.td.to_numpy(); w = np.ones(len(X))
    for a, b in (('M1', 'M_GEOM'), ('M1', 'M_D'), ('M_D', 'M_GEOM')):
        d_, La, Wd = M.day_sums(td, M.logloss(y, P[a]), w); _, Lb, _ = M.day_sums(td, M.logloss(y, P[b]), w); res[f'{a}_vs_{b}'] = M.block_ci(La, Lb, Wd)
    dec = pd.qcut(P['M1'], 10, labels=False, duplicates='drop'); res['M1_calibration'] = [[round(float(P['M1'][dec == q].mean()), 3), round(float(y[dec == q].mean()), 3), int((dec == q).sum())] for q in sorted(set(dec))]
    perm = []
    for s in range(NPERM):
        p, thr = oof(X, sets['M1'], perm_seed=SEED + s); top, _, net, _ = tier_net(X, p, thr); perm.append(float(net[top].mean())); print('perm', s, round(perm[-1], 3), flush=True)
    res['perm_tier_net'] = [round(x, 3) for x in perm]; res['perm_q90'] = round(float(np.quantile(perm, 0.9)), 3)
    res['V1_pass'] = bool(res['M1']['tier_net'][3] < 0.10 and res['M1']['tier_net'][0] > 0); res['V2_pass'] = bool(res['M1']['tier_net'][0] > res['perm_q90'])
    json.dump(res, open(os.path.join(OUT, 'fit.json'), 'w'), indent=1); pd.DataFrame({'eid': X.eid, **{f'p_{k}': v for k, v in P.items()}}).to_parquet(os.path.join(OUT, 'oof.parquet'))
    print(json.dumps({k: res[k] for k in ('n', 'base_hit', 'follow_all_net', 'M1_vs_M_GEOM', 'M1_vs_M_D', 'M_D_vs_M_GEOM', 'M1_calibration', 'perm_q90', 'V1_pass', 'V2_pass')}, indent=1))


# ---------------------------------------------------------------- tick-exact fade (NOTE 2 of the prereg): its own entry, stop and target
def _fade_day(arg):
    import level_fight_hold as H, store
    d, eps = arg; s = store.load_session(d)
    if s is None or len(s) < 1000: return []
    ts, px = s['ts_us'].to_numpy(np.int64), s['price'].to_numpy(float); t0 = store.session_open_utc_us(d); out = []
    for e in eps:
        e_us, cap_us = t0 + int(e['entry_s']) * 1_000_000, t0 + int(e['cap_s']) * 1_000_000
        a = int(np.searchsorted(ts, e_us, 'left')); z = int(np.searchsorted(ts, cap_us, 'right'))
        if z - a < 2: continue
        wd = -int(e['win_dir']); fe = float(e['entry']) + wd * 2 * H.TICK            # follow entry = open + 1 tick toward the winner; fade = open + 1 tick the other way
        fs = fe - wd * float(e['stop_pts'])
        ex, _ = H.sim_exits(ts[a:z], px[a:z], wd, fe, fs, float(e['stop_pts']), {})
        out.append({'eid': e['eid'], 'F_T1': ex['X_T1'][0], 'F_T1_kind': ex['X_T1'][2]})
    return out


def fadebuild():
    import level_fight_hold as H
    from multiprocessing import Pool
    E = H.episodes(); keep = set(pd.read_parquet(os.path.join(LF, 'hold_learn.parquet'), columns=['eid']).eid); E = E[E.eid.isin(keep)]
    cols = ['eid', 'entry_s', 'cap_s', 'win_dir', 'entry', 'stop_pts']; args = [(d, g[cols].to_dict('records')) for d, g in E.groupby('td')]; rows = []
    with Pool(4, initializer=H.L._init, initargs=(H.TPATH,)) as P:
        for n, r in enumerate(P.imap(_fade_day, args, chunksize=2)):
            rows += r
            if n % 100 == 0: print('days', n, 'rows', len(rows), flush=True)
    F_ = pd.DataFrame(rows); F_.to_parquet(os.path.join(OUT, 'fade_ticks.parquet')); print('saved', len(F_))


# ---------------------------------------------------------------- AMENDMENT W: wider day-sized symmetric bracket, follow and fade on ticks
WS = (0.10, 0.15, 0.25)


def _wide_day(arg):
    import level_fight_hold as H, store
    d, eps = arg; s = store.load_session(d)
    if s is None or len(s) < 1000: return []
    ts, px = s['ts_us'].to_numpy(np.int64), s['price'].to_numpy(float); t0 = store.session_open_utc_us(d); out = []
    for e in eps:
        e_us, cap_us = t0 + int(e['entry_s']) * 1_000_000, t0 + int(e['cap_s']) * 1_000_000
        a = int(np.searchsorted(ts, e_us, 'left')); z = int(np.searchsorted(ts, cap_us, 'right'))
        if z - a < 2: continue
        r = {'eid': e['eid']}
        for w in WS:
            W = w * float(e['adr'])
            for tag, wd, ent in (('fol', int(e['win_dir']), float(e['entry'])), ('fad', -int(e['win_dir']), float(e['entry']) - int(e['win_dir']) * 2 * H.TICK)):
                ex, _ = H.sim_exits(ts[a:z], px[a:z], wd, ent, ent - wd * W, W, {})
                r[f'{tag}_{w}'] = ex['X_T1'][0]; r[f'{tag}_{w}_kind'] = ex['X_T1'][2]
        out.append(r)
    return out


def widebuild():
    import level_fight_hold as H
    from multiprocessing import Pool
    E = H.episodes(); keep = set(pd.read_parquet(os.path.join(LF, 'hold_learn.parquet'), columns=['eid']).eid); E = E[E.eid.isin(keep)]
    cols = ['eid', 'entry_s', 'cap_s', 'win_dir', 'entry', 'adr']; args = [(d, g[cols].to_dict('records')) for d, g in E.groupby('td')]; rows = []
    with Pool(4, initializer=H.L._init, initargs=(H.TPATH,)) as P:
        for n, r in enumerate(P.imap(_wide_day, args, chunksize=2)):
            rows += r
            if n % 100 == 0: print('days', n, 'rows', len(rows), flush=True)
    pd.DataFrame(rows).to_parquet(os.path.join(OUT, 'wide_ticks.parquet')); print('saved', len(rows))


def widefit():
    X = frame(all_rows=True).merge(pd.read_parquet(os.path.join(OUT, 'wide_ticks.parquet')), on='eid', how='inner', validate='one_to_one')
    cols = M.FULL + ['WIN_BRK'] + D_COLS
    print('look', log_look('Row 459 amendment W RE-SCORE on ALL trades (look 1273 dropped the 1R-cap trades = future info): M1 tier (look 1272 fits, same seeds) scored on a symmetric +-W ADR20 bracket, follow and fade on ticks; W1 net > 0 at W 0.15, W2 vs 20 permutation tiers', 2), flush=True)
    p, thr = oof(X, cols); top = np.abs(p - 0.5) >= thr; fol = p > 0.5
    perms = []
    for s_ in range(NPERM):
        pp, tt = oof(X, cols, perm_seed=SEED + s_); perms.append((np.abs(pp - 0.5) >= tt, pp > 0.5))
    res = {'n': len(X), 'tier_n': int(top.sum()), 'tier_fade_share': round(float((top & ~fol).sum() / top.sum()), 3)}
    for w in WS:
        net = np.where(fol, X[f'fol_{w}'], X[f'fad_{w}']); kind = np.where(fol, X[f'fol_{w}_kind'], X[f'fad_{w}_kind'])
        r = {'tier_net': boot(net[top]), 'tier_hit': round(float((kind[top] == 'TARGET').mean()), 4), 'tier_stop': round(float((kind[top] == 'STOP').mean()), 4),
             'tier_cap': round(float((kind[top] == 'CAP').mean()), 4), 'follow_all': round(float(X[f'fol_{w}'].mean()), 3), 'fade_all': round(float(X[f'fad_{w}'].mean()), 3)}
        for s in ('RTH', 'GLX'):
            k = top & (X.sess == s).to_numpy(); r[f'tier_{s}'] = [int(k.sum()), round(float(net[k].mean()), 3)]
        half = X.td.to_numpy() <= sorted(X.td.unique())[len(X.td.unique()) // 2]; r['tier_halves'] = [round(float(net[top & half].mean()), 3), round(float(net[top & ~half].mean()), 3)]
        pm = [float(np.where(pf, X[f'fol_{w}'], X[f'fad_{w}'])[pt].mean()) for pt, pf in perms]; r['perm_q90'] = round(float(np.quantile(pm, 0.9)), 3); r['perm'] = [round(x, 2) for x in pm]
        res[f'W{w}'] = r; print(w, json.dumps(r), flush=True)
    r = res['W0.15']; res['W1_pass'] = bool(r['tier_net'][0] > 0 and r['tier_net'][3] < 0.10); res['W2_pass'] = bool(r['tier_net'][0] > r['perm_q90'])
    json.dump(res, open(os.path.join(OUT, 'wide_fit_all.json'), 'w'), indent=1); print('W1', res['W1_pass'], 'W2', res['W2_pass'])


# ---------------------------------------------------------------- gate: freeze M1 + tier + W 0.15 on LEARN, then ONE score on 2025-07..2026-12
FREEZE = os.path.join(OUT, 'frozen_m1.json'); FREEZE_MODEL = os.path.join(OUT, 'frozen_m1.lgb'); W_FROZEN = 0.15


def freeze():
    import hashlib
    X = frame(); cols = M.FULL + ['WIN_BRK'] + D_COLS
    m = M._lgb_fit(X[cols].to_numpy(float), X.yb.to_numpy(), X.w.to_numpy(), M.inner_valid(X.td.to_numpy()), {'objective': 'binary'})
    pin = m.predict(X[cols].to_numpy(float), num_iteration=m.best_iteration); thr = float(np.quantile(np.abs(pin - 0.5), TIER_Q))
    m.save_model(FREEZE_MODEL, num_iteration=m.best_iteration)
    meta = {'frozen_at': pd.Timestamp.now(tz='America/New_York').isoformat(), 'cols': cols, 'tier_thr': thr, 'tier_q': TIER_Q, 'W': W_FROZEN, 'best_iter': int(m.best_iteration),
            'rule': 'follow if p > 0.5 else fade; trade only |p - 0.5| >= tier_thr; symmetric +-W ADR20 bracket, 90-min cap, ticks', 'n_learn': len(X),
            'model_sha256': hashlib.sha256(open(FREEZE_MODEL, 'rb').read()).hexdigest()}
    json.dump(meta, open(FREEZE, 'w'), indent=1); print(json.dumps({k: meta[k] for k in ('tier_thr', 'best_iter', 'model_sha256', 'n_learn')}))


def gate(tag='check', dry=False):
    """Amendment G: ONE look. Frozen M1 + tier + W 0.15 on every 2025-07..2026-12-10 trade (same S filters via level_fight_hold.episodes('check'))."""
    import lightgbm as lgb, hashlib, level_fight_hold as H
    from multiprocessing import Pool
    meta = json.load(open(FREEZE)); assert hashlib.sha256(open(FREEZE_MODEL, 'rb').read()).hexdigest() == meta['model_sha256']
    if not dry: print('look', log_look('Row 459 amendment G: ONE gate look, frozen M1 + tier + W 0.15 on all 2025-07..2026-12-10 S trades (ticks)', 1), flush=True)
    E = H.episodes(tag); Rz = pd.read_parquet(os.path.join(LF, f'{tag}_resolutions.parquet'))
    Rz['eid'] = Rz.td + '#' + Rz.ep_t.astype(int).astype(str)
    if dry: E = E[E.td.isin(sorted(E.td.unique())[:20])]
    Rz = Rz[[c for c in Rz.columns if c == 'eid' or c not in E.columns]]
    X = E.merge(Rz, on='eid', how='inner', validate='one_to_one'); Ea = pd.read_parquet(os.path.join(LF, f'{tag}_episodes.parquet'))
    Ea = Ea[Ea.res.isin(['BREAK', 'REJECT']) & Ea.t_res.notna()]; fights = {d: list(zip(g.t_res.astype(int), g.win_dir.astype(int), g.t.astype(int))) for d, g in Ea.groupby('td')}
    days, _ = T.load_days(); rows = []
    for r in X[['eid', 'td', 'u', 'win_dir', 'adr', 't']].itertuples():
        D = days.get(r.td); f = day_feats(D, int(r.u), int(r.win_dir), float(r.adr), [(t, w) for t, w, t0 in fights.get(r.td, []) if t0 != int(r.t)]) if D is not None else None
        rows.append({'eid': r.eid, **(f or {k: np.nan for k in D_COLS})})
    X = X.merge(pd.DataFrame(rows), on='eid', how='inner', validate='one_to_one'); X['WIN_BRK'] = (X.res == 'BREAK').astype(float)
    cols = ['eid', 'entry_s', 'cap_s', 'win_dir', 'entry', 'adr']; args = [(d, g[cols].to_dict('records')) for d, g in X.groupby('td')]; wr = []
    with Pool(4, initializer=H.L._init, initargs=(H.TPATH,)) as P:
        for r in P.imap(_wide_day, args, chunksize=2): wr += r
    X = X.merge(pd.DataFrame(wr), on='eid', how='inner', validate='one_to_one').sort_values(['td', 'u']).reset_index(drop=True)
    m = lgb.Booster(model_file=FREEZE_MODEL); p = m.predict(X[meta['cols']].to_numpy(float)); top = np.abs(p - 0.5) >= meta['tier_thr']; fol = p > 0.5
    if dry:
        print('DRY (counts only, no outcome statistic):', len(X), 'trades', X.td.nunique(), 'days, tier', int(top.sum()), 'missing inputs', int(X[meta['cols']].isna().all(axis=1).sum()), 'wide cols', [c for c in X.columns if c.startswith('fol_')]); return
    w = meta['W']; net = np.where(fol, X[f'fol_{w}'], X[f'fad_{w}']); kind = np.where(fol, X[f'fol_{w}_kind'], X[f'fad_{w}_kind'])
    half = X.td.to_numpy() <= sorted(X.td.unique())[len(X.td.unique()) // 2]
    res = {'n_trades': len(X), 'days': int(X.td.nunique()), 'tier_n': int(top.sum()), 'tier_fade_share': round(float((top & ~fol).sum() / max(top.sum(), 1)), 3),
           'G1_tier_net': boot(net[top]), 'tier_hit': round(float((kind[top] == 'TARGET').mean()), 4), 'tier_stop': round(float((kind[top] == 'STOP').mean()), 4),
           'tier_cap': round(float((kind[top] == 'CAP').mean()), 4), 'follow_all': round(float(X[f'fol_{w}'].mean()), 3), 'fade_all': round(float(X[f'fad_{w}'].mean()), 3),
           'tier_halves': [round(float(net[top & half].mean()), 3), round(float(net[top & ~half].mean()), 3)],
           'tier_RTH': [int((top & (X.sess == 'RTH')).sum()), round(float(net[top & (X.sess == 'RTH').to_numpy()].mean()), 3)],
           'tier_GLX': [int((top & (X.sess == 'GLX')).sum()), round(float(net[top & (X.sess == 'GLX').to_numpy()].mean()), 3)],
           'described_W': {str(x): round(float(np.where(fol, X[f'fol_{x}'], X[f'fad_{x}'])[top].mean()), 3) for x in WS}}
    res['G1_pass'] = bool(res['G1_tier_net'][0] > 0 and res['G1_tier_net'][3] < 0.10)
    json.dump(res, open(os.path.join(OUT, 'gate.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    if '--selftest' in sys.argv: sys.exit(0 if selftest() else 1)
    if '--build' in sys.argv: build()
    if '--fit' in sys.argv: fit()
    if '--fadebuild' in sys.argv: fadebuild()
    if '--widebuild' in sys.argv: widebuild()
    if '--widefit' in sys.argv: widefit()
    if '--freeze' in sys.argv: freeze()
    if '--gate' in sys.argv: gate()
    if '--gate-dry' in sys.argv: gate('learn', dry=True)
