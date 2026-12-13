"""Register row 457 STAGE 3: the LEARN fits (docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md, amendment D).
Three learners (tree = LightGBM, hazard / linear = multinomial per-minute hazard + linear quantile regression, sequence = GRU) x two input sets
(FULL, CONTEXT-ONLY) on two targets (WHO WINS at every fight minute, HOW FAR at the resolution), 5 blocked month folds; trailing-120-day baselines;
an episode-level label permutation; leave-one-group-out ablations P1-P4; the fake-zone placebo; THE TRADE described (judged only on CONFIRM).
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_models.py --phase selftest | cv [--learners tree,hazard,gru] | ablate | fake | freeze"""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import level_fight as F

OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight'); SEED = 457; NSLOT = F.NS
CTX = ['SESS', 'CLOCK', 'VIX_PCT', 'LOG_ADR', 'RANGE_RATIO', 'DRIFT_D', 'DRIFT_S', 'RVOL30', 'RVOL_S', 'BRK_ALIGN', 'BRK_STATUS', 'BRK_R']
LEVEL = ['F_PD', 'F_PW', 'F_PM', 'F_WO', 'F_ON', 'F_IB', 'F_RO', 'N_NAMES', 'ZONE_W', 'TOUCH_N', 'PRIOR_OUT', 'N_ZONES_NEAR', 'MIN_SINCE', 'CONT', 'CONT_AGE',
         'APPR_SPEED', 'APPR_DELTA', 'APPR_DIST']
FIGHT = ['LOGT', 'OI_EP', 'IA15', 'HX15', 'FA15', 'VPIN15', 'ROUNDS', 'SQUEEZE', 'PEN_BRK', 'PEN_REJ', 'POS', 'BOUNCE_PTS', 'BOUNCE_OI', 'PREV_BOUNCE_OI',
         'PREV_BOUNCE_PTS', 'ABSORB', 'ABS_NET', 'BIG_IMB', 'BIG_N', 'PAIRED', 'B70_IMB', 'VOL_EP', 'ES_REL']
FULL = CTX + LEVEL + FIGHT
GEOM = CTX + ['POS', 'PEN_BRK', 'PEN_REJ', 'LOGT']                              # amendment E: price position only
SETS = {'FULL': FULL, 'CTX': CTX, 'GEOM': GEOM}
GROUPS = {'P1': ['BOUNCE_OI', 'BOUNCE_PTS', 'PREV_BOUNCE_OI', 'PREV_BOUNCE_PTS'], 'P2': ['PAIRED', 'BIG_IMB', 'BIG_N', 'B70_IMB'], 'P3': ['CONT', 'CONT_AGE'],
          'P4': ['F_PD', 'F_PW', 'F_PM', 'F_WO', 'F_ON', 'F_IB', 'F_RO']}
NO_CONFIRM = ['VIX_PCT', 'B70_IMB']                                                     # amendment D: the CONFIRM copy is frozen without these
QS = np.round(np.arange(1, 10) / 10, 1); NFOLD = 5; BASE_DAYS, BASE_MIN = 120, 20
LGB = dict(num_leaves=15, max_depth=4, min_data_in_leaf=100, lambda_l2=10.0, learning_rate=0.03, feature_fraction=0.8, verbose=-1, seed=SEED,
           num_threads=4, deterministic=True, force_row_wise=True)


def log_look(label, tests):
    return F.log_look(label, 'NQ+ES ticks 2023-03-07..2025-06-30 (LEARN, blocked month CV)', tests)


# ---------------------------------------------------------------- data
def load(tag='learn'):
    H = pd.read_parquet(os.path.join(OUT, f'{tag}_hazard.parquet')); Rz = pd.read_parquet(os.path.join(OUT, f'{tag}_resolutions.parquet'))
    E = pd.read_parquet(os.path.join(OUT, f'{tag}_episodes.parquet'))
    H = H.merge(E[['td', 't', 'res']].rename(columns={'t': 'ep_t'}), on=['td', 'ep_t'], how='left', validate='many_to_one')
    for X in (H, Rz): X['eid'] = X['td'] + '#' + X['ep_t'].astype(int).astype(str)
    H['m'] = H['u'] - H['ep_t']
    return H, Rz, E


def who_rows(H):
    W = H[H.res.isin(['BREAK', 'REJECT'])].copy(); W['yb'] = (W.res == 'BREAK').astype(int)
    W['w'] = 1.0 / W.groupby('eid')['u'].transform('size'); return W


def far_rows(Rz):
    Fr = Rz[(Rz.to_cut_min >= 30) & (Rz.void.fillna(False) != True) & (Rz.duration >= 1) & Rz.mfe_adr.notna()].copy()      # noqa: E712
    Fr['WIN'] = (Fr.res == 'BREAK').astype(float); return Fr


def month_folds(td):
    """5 folds of contiguous whole calendar months."""
    ms = np.array(sorted(set(x[:7] for x in td))); fo = {m: i for i, ch in enumerate(np.array_split(ms, NFOLD)) for m in ch}
    return np.array([fo[x[:7]] for x in td])


def inner_valid(td):
    """Early-stopping rows: the last 20% of the training days, time-ordered."""
    ds = np.array(sorted(set(td))); cut = ds[int(len(ds) * 0.8)]; return np.asarray(td) >= cut


class Prep:
    """Standardise on the training rows; NaN -> training median (+ a missing flag for inputs > 5% missing in training)."""
    def __init__(self, X):
        X = np.asarray(X, float); self.med = np.nanmedian(X, 0); self.med = np.where(np.isfinite(self.med), self.med, 0.0)
        self.flag = np.flatnonzero(np.isnan(X).mean(0) > 0.05); Z = np.where(np.isnan(X), self.med, X)
        self.mu = Z.mean(0); self.sd = Z.std(0); self.sd[self.sd < 1e-9] = 1.0

    def __call__(self, X):
        X = np.asarray(X, float); Z = (np.where(np.isnan(X), self.med, X) - self.mu) / self.sd
        return np.hstack([Z, np.isnan(X[:, self.flag]).astype(float)]) if len(self.flag) else Z


def rcs(x, knots):
    """Restricted (natural) cubic spline basis, Harrell: x plus len(knots) - 2 non-linear terms."""
    x = np.asarray(x, float); k = np.asarray(knots, float); n = len(k); s = (k[-1] - k[0]) ** 2; cols = [x]
    p = lambda v: np.maximum(v, 0.0) ** 3
    for j in range(n - 2):
        cols.append((p(x - k[j]) - p(x - k[n - 2]) * (k[n - 1] - k[j]) / (k[n - 1] - k[n - 2]) + p(x - k[n - 1]) * (k[n - 2] - k[j]) / (k[n - 1] - k[n - 2])) / s)
    return np.column_stack(cols)


def pinball(y, Q):
    """Mean pinball over the 9 quantiles, per row."""
    d = y[:, None] - Q; return np.mean(np.maximum(QS * d, (QS - 1) * d), 1)


def logloss(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


# ---------------------------------------------------------------- baselines (trailing 120 trading days, strictly before the row's day, >= 20 days)
def base_who(W):
    """Trailing session BREAK share (episode-weighted) for every WHO row; NaN with < 20 prior days."""
    ep = W.groupby('eid').agg(td=('td', 'first'), sess=('sess', 'first'), yb=('yb', 'first')).reset_index()
    days = np.array(sorted(ep.td.unique())); out = {}
    for i, d in enumerate(days):
        if i < BASE_MIN: continue
        pr = ep[ep.td.isin(days[max(0, i - BASE_DAYS):i])]
        for s, g in pr.groupby('sess'): out[(d, s)] = g.yb.mean()
    return np.array([out.get((d, s), np.nan) for d, s in zip(W.td, W.sess)])


def base_far(Fr):
    days = np.array(sorted(Fr.td.unique())); out = {}
    for i, d in enumerate(days):
        if i < BASE_MIN: continue
        pr = Fr[Fr.td.isin(days[max(0, i - BASE_DAYS):i])]
        for (s, w), g in pr.groupby(['sess', 'WIN']): out[(d, s, w)] = np.quantile(g.mfe_adr, QS)
    nan9 = np.full(9, np.nan); return np.vstack([out.get(k, nan9) for k in zip(Fr.td, Fr.sess, Fr.WIN)])


# ---------------------------------------------------------------- learner 1: the tree
def _lgb_fit(Xa, ya, wa, va, params):
    import lightgbm as lgb
    dt = lgb.Dataset(Xa[~va], ya[~va], weight=None if wa is None else wa[~va]); dv = lgb.Dataset(Xa[va], ya[va], weight=None if wa is None else wa[va], reference=dt)
    return lgb.train({**LGB, **params}, dt, 1000, valid_sets=[dv], callbacks=[lgb.early_stopping(50, verbose=False)])


def tree_who(tr, te, cols):
    m = _lgb_fit(tr[cols].to_numpy(float), tr.yb.to_numpy(), tr.w.to_numpy(), inner_valid(tr.td.to_numpy()), {'objective': 'binary'})
    return m.predict(te[cols].to_numpy(float), num_iteration=m.best_iteration), m


def tree_far(tr, te, cols):
    Xa, ya, va = tr[cols].to_numpy(float), tr.mfe_adr.to_numpy(), inner_valid(tr.td.to_numpy()); P, M = [], []
    for q in QS:
        m = _lgb_fit(Xa, ya, None, va, {'objective': 'quantile', 'alpha': float(q), 'metric': 'quantile'}); M.append(m)
        P.append(m.predict(te[cols].to_numpy(float), num_iteration=m.best_iteration))
    return np.sort(np.column_stack(P), 1), M


# ---------------------------------------------------------------- learner 2: the hazard (WHO) and linear quantile regression (HOW FAR)
def hazard_fit(Htr, cols):
    from sklearn.linear_model import LogisticRegression
    cols = [c for c in cols if c != 'LOGT']; knots = np.unique(np.quantile(Htr.m, [0.05, 0.275, 0.5, 0.725, 0.95]))
    pp = Prep(Htr[cols].to_numpy(float)); X = np.hstack([pp(Htr[cols].to_numpy(float)), rcs(Htr.m.to_numpy(), knots)])
    lr = LogisticRegression(C=1.0 / (0.01 * len(X)), max_iter=2000).fit(X, Htr.y.to_numpy())
    assert list(lr.classes_) == [0, 1, 2]
    return lr, pp, knots, cols


def hazard_who(model, te):
    """Eventual P(BREAK first | resolved) holding the minute-u inputs fixed over the minutes left to 90 (constant-covariate cumulative incidence)."""
    lr, pp, knots, cols = model; Z = pp(te[cols].to_numpy(float)); p = Z.shape[1]; Wc = lr.coef_
    base = Z @ Wc[:, :p].T + lr.intercept_; SP = rcs(np.arange(F.HOLD, dtype=float), knots) @ Wc[:, p:].T
    m0 = te.m.to_numpy(); n = len(Z); S = np.ones(n); Pb = np.zeros(n); Pr = np.zeros(n)
    for k in range(F.HOLD):
        a = k >= m0
        if not a.any(): continue
        Lg = base[a] + SP[k]; Lg -= Lg.max(1, keepdims=True); e = np.exp(Lg); pr = e / e.sum(1, keepdims=True)
        Pb[a] += S[a] * pr[:, 1]; Pr[a] += S[a] * pr[:, 2]; S[a] *= pr[:, 0]
    return Pb / np.maximum(Pb + Pr, 1e-12)


def linear_far(tr, te, cols):
    import statsmodels.api as sm
    pp = Prep(tr[cols].to_numpy(float)); Xa = sm.add_constant(pp(tr[cols].to_numpy(float)), has_constant='add')
    Xb = sm.add_constant(pp(te[cols].to_numpy(float)), has_constant='add'); P = []
    for q in QS: P.append(Xb @ sm.QuantReg(tr.mfe_adr.to_numpy(), Xa).fit(q=float(q), max_iter=5000).params)
    return np.sort(np.column_stack(P), 1)


# ---------------------------------------------------------------- learner 3: the sequence net (GRU over the fight's minute vectors)
def _seqs(df, cols, pp, extra=None):
    """Episodes (sorted by eid then u) -> padded tensor (n_ep, T, d), lengths, eid order."""
    import torch
    df = df.sort_values(['eid', 'u']); Z = pp(df[cols].to_numpy(float))
    if extra is not None: Z = np.hstack([Z, df[extra].to_numpy(float)])
    eids, idx = np.unique(df.eid.to_numpy(), return_index=True); order = np.argsort(idx); eids, idx = eids[order], idx[order]
    ends = np.r_[idx[1:], len(df)]; lens = ends - idx; T_ = int(lens.max()); X = np.zeros((len(eids), T_, Z.shape[1]), np.float32)
    for i, (a, b) in enumerate(zip(idx, ends)): X[i, :b - a] = Z[a:b]
    return torch.tensor(X), torch.tensor(lens), eids, df


def _gru_train(Xtr, Ltr, Ytr, Xva, Lva, Yva, out_dim, loss_fn):
    import torch, torch.nn as nn
    torch.manual_seed(SEED); torch.set_num_threads(4)

    class Net(nn.Module):
        def __init__(s, d):
            super().__init__(); s.g = nn.GRU(d, 32, batch_first=True); s.dr = nn.Dropout(0.2); s.o = nn.Linear(32, out_dim)

        def forward(s, x): h, _ = s.g(x); return s.o(s.dr(h))
    net = Net(Xtr.shape[2]); opt = torch.optim.Adam(net.parameters(), lr=1e-3); best, bs, bad = np.inf, None, 0
    g = torch.Generator().manual_seed(SEED)
    for ep in range(30):
        net.train(); perm = torch.randperm(len(Xtr), generator=g)
        for i in range(0, len(perm), 128):
            j = perm[i:i + 128]; opt.zero_grad(); loss = loss_fn(net(Xtr[j]), Ltr[j], Ytr[j]); loss.backward(); opt.step()
        net.eval()
        with torch.no_grad(): v = float(loss_fn(net(Xva), Lva, Yva))
        if v < best - 1e-5: best, bs, bad = v, {k: x.clone() for k, x in net.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= 3: break
    net.load_state_dict(bs); net.eval(); return net


def _mask(L, T_):
    import torch
    return (torch.arange(T_)[None, :] < L[:, None]).float()


def gru_who(tr, te, cols):
    import torch
    pp = Prep(tr[cols].to_numpy(float)); va_days = inner_valid(tr.td.to_numpy())
    def lossf(out, L, Y):
        M = _mask(L, out.shape[1]); ll = torch.nn.functional.binary_cross_entropy_with_logits(out[..., 0], Y[:, None].expand_as(M), reduction='none')
        return ((ll * M).sum(1) / M.sum(1)).mean()                                     # each episode weight 1
    def ys(df, eids): return torch.tensor(df.groupby('eid').yb.first().reindex(eids).to_numpy(np.float32))
    a, b = tr[~va_days], tr[va_days]; Xa, La, Ea, _ = _seqs(a, cols, pp); Xb, Lb, Eb, _ = _seqs(b, cols, pp)
    net = _gru_train(Xa, La, ys(a, Ea), Xb, Lb, ys(b, Eb), 1, lossf)
    Xt, Lt, Et, dft = _seqs(te, cols, pp)
    with torch.no_grad(): P = torch.sigmoid(net(Xt)[..., 0]).numpy()
    pred = np.concatenate([P[i, :int(Lt[i])] for i in range(len(Et))])                  # in (eid, u) order
    return pd.Series(pred, index=dft.index).reindex(te.index).to_numpy()


def gru_far(trF, teF, Htr, Hte, cols):
    """Sequence = the episode's fight minutes (hazard rows, u < resolution) then the resolution row; 9 monotone quantiles at the last step."""
    import torch
    cw = cols + ['WIN']
    def build(Fp, Hp):
        Hs = Hp[Hp.eid.isin(Fp.eid)][['eid', 'u', 'td'] + cols].merge(Fp[['eid', 'WIN']], on='eid'); return pd.concat([Hs, Fp[['eid', 'u', 'td'] + cw]], ignore_index=True)
    A = build(trF, Htr); pp = Prep(A[cw].to_numpy(float)); va_days = inner_valid(A.td.to_numpy()); qs = torch.tensor(QS, dtype=torch.float32)
    def head(out, L):
        last = out[torch.arange(len(L)), L - 1]; return torch.cumsum(torch.cat([last[:, :1], torch.nn.functional.softplus(last[:, 1:])], 1), 1)
    def lossf(out, L, Y):
        d = Y[:, None] - head(out, L); return torch.maximum(qs * d, (qs - 1) * d).mean()
    def ys(Fp, eids): return torch.tensor(Fp.set_index('eid').mfe_adr.reindex(eids).to_numpy(np.float32))
    a, b = A[~va_days], A[va_days]; Xa, La, Ea, _ = _seqs(a, cw, pp); Xb, Lb, Eb, _ = _seqs(b, cw, pp)
    net = _gru_train(Xa, La, ys(trF, Ea), Xb, Lb, ys(trF, Eb), 9, lossf)
    Xt, Lt, Et, _ = _seqs(build(teF, Hte), cw, pp)
    with torch.no_grad(): Q = head(net(Xt), Lt).numpy()
    return pd.DataFrame(Q, index=Et).reindex(teF.eid.to_numpy()).to_numpy()


# ---------------------------------------------------------------- day-block bootstrap
def day_sums(td, loss, w):
    d = pd.DataFrame({'td': td, 'l': loss * w, 'w': w}).groupby('td')[['l', 'w']].sum(); return d.index.to_numpy(), d.l.to_numpy(), d.w.to_numpy()


def block_ci(La, Lb, Wd, block=5, n=2000, seed=SEED):
    """Skill 1 - sum(La) / sum(Lb) and the difference per unit weight, 95% CI from 5-day blocks of consecutive days."""
    rng = np.random.default_rng(seed); nd = len(Wd); starts = np.arange(0, nd, block); sk, df = [], []
    for _ in range(n):
        s = rng.choice(starts, len(starts)); ix = np.concatenate([np.arange(x, min(x + block, nd)) for x in s])
        sk.append(1 - La[ix].sum() / Lb[ix].sum()); df.append((Lb[ix].sum() - La[ix].sum()) / Wd[ix].sum())
    return {'skill': float(1 - La.sum() / Lb.sum()), 'skill_ci': [float(np.percentile(sk, 2.5)), float(np.percentile(sk, 97.5))],
            'gain_per_w': float((Lb.sum() - La.sum()) / Wd.sum()), 'gain_ci': [float(np.percentile(df, 2.5)), float(np.percentile(df, 97.5))], 'days': int(nd)}


# ---------------------------------------------------------------- cross-validation driver
def fold_of(td, months_all):
    fo = {m: i for i, ch in enumerate(np.array_split(np.array(sorted(months_all)), NFOLD)) for m in ch}; return np.array([fo[x[:7]] for x in td])


def permute_eps(df, col, seed):
    """Episode-level label permutation: every episode gets another episode's label (all its minutes alike)."""
    ep = df.groupby('eid')[col].first(); rng = np.random.default_rng(seed); sh = pd.Series(rng.permutation(ep.to_numpy()), index=ep.index)
    out = df.copy(); out[col] = sh.reindex(out.eid).to_numpy(); return out


def permute_hazard(Htr, seed):
    """Hazard rows: the resolved episodes' BREAK / REJECT type is permuted among them (timing and unresolved episodes unchanged)."""
    last = Htr.groupby('eid').y.transform('max'); ep = Htr[last > 0].groupby('eid').y.max(); rng = np.random.default_rng(seed)
    sh = pd.Series(rng.permutation(ep.to_numpy()), index=ep.index); out = Htr.copy(); k = out.y > 0
    out.loc[k, 'y'] = sh.reindex(out.loc[k, 'eid']).to_numpy(); return out


def oof_who(lrn, H, W, cols, months, perm=False):
    fW, fH = fold_of(W.td.to_numpy(), months), fold_of(H.td.to_numpy(), months); oof = np.full(len(W), np.nan)
    for k in range(NFOLD):
        tr, te = W[fW != k], W[fW == k]
        if perm: tr = permute_eps(tr, 'yb', SEED + k)
        if lrn == 'tree': p, _ = tree_who(tr, te, cols)
        elif lrn == 'hazard':
            Htr = H[fH != k]; p = hazard_who(hazard_fit(permute_hazard(Htr, SEED + k) if perm else Htr, cols), te)
        else: p = gru_who(tr, te, cols)
        oof[fW == k] = p
        print(f'  who {lrn} fold {k} done', flush=True)
    return oof


def oof_far(lrn, H, Fr, cols, months, perm=False):
    fF, fH = fold_of(Fr.td.to_numpy(), months), fold_of(H.td.to_numpy(), months); oof = np.full((len(Fr), 9), np.nan); cw = cols + ['WIN']
    for k in range(NFOLD):
        tr, te = Fr[fF != k], Fr[fF == k]
        if perm: tr = tr.copy(); tr['mfe_adr'] = np.random.default_rng(SEED + k).permutation(tr.mfe_adr.to_numpy())
        if lrn == 'tree': Q, _ = tree_far(tr, te, cw)
        elif lrn == 'hazard': Q = linear_far(tr, te, cw)
        else: Q = gru_far(tr, te, H[fH != k], H[fH == k], cols)
        oof[fF == k] = Q
        print(f'  far {lrn} fold {k} done', flush=True)
    return oof


def cv(learners, tag='learn'):
    print('look', log_look(f'Row 457 stage 3 LEARN CV ({tag}): {"/".join(learners)} x FULL / CONTEXT-ONLY on WHO WINS + HOW FAR, baselines, label permutation (amendment D)', 0), flush=True)
    H, Rz, _ = load(tag); W, Fr = who_rows(H), far_rows(Rz); months = sorted(set(x[:7] for x in H.td))
    PW = W[['td', 'eid', 'u', 'sess', 'yb', 'w']].copy(); PF = Fr[['td', 'eid', 'u', 'sess', 'WIN', 'mfe_adr', 'mfe_end', 'stop_pts', 'adr', 'entry', 'stop', 'win_dir', 'res']].copy()
    fw, ff = os.path.join(OUT, f'{tag}_oof_who.parquet'), os.path.join(OUT, f'{tag}_oof_far.parquet')
    if os.path.exists(fw) and os.path.exists(ff):                                        # add learners to an earlier run (rows must align exactly)
        PW0, PF0 = pd.read_parquet(fw), pd.read_parquet(ff)
        assert (PW0.eid.to_numpy() == PW.eid.to_numpy()).all() and (PW0.u.to_numpy() == PW.u.to_numpy()).all() and (PF0.eid.to_numpy() == PF.eid.to_numpy()).all()
        PW, PF = PW0, PF0
    else:
        PW['base'] = base_who(W); bq = base_far(Fr)
        for i, q in enumerate(QS): PF[f'base_q{i + 1}'] = bq[:, i]
    for lrn in learners:
        for nm, cols in (('FULL', FULL), ('CTX', CTX)):
            print(lrn, nm, flush=True); PW[f'{lrn}_{nm}'] = oof_who(lrn, H, W, cols, months); Q = oof_far(lrn, H, Fr, cols, months)
            for i in range(9): PF[f'{lrn}_{nm}_q{i + 1}'] = Q[:, i]
        PW[f'{lrn}_PERM'] = oof_who(lrn, H, W, FULL, months, perm=True); Q = oof_far(lrn, H, Fr, FULL, months, perm=True)
        for i in range(9): PF[f'{lrn}_PERM_q{i + 1}'] = Q[:, i]
        PW.to_parquet(os.path.join(OUT, f'{tag}_oof_who.parquet')); PF.to_parquet(os.path.join(OUT, f'{tag}_oof_far.parquet'))
    return summarize(tag, [l for l in ('tree', 'hazard', 'gru') if f'{l}_PERM' in PW.columns])


def qcols(PF, name): return PF[[f'{name}_q{i + 1}' for i in range(9)]].to_numpy()


def summarize(tag, learners):
    PW = pd.read_parquet(os.path.join(OUT, f'{tag}_oof_who.parquet')); PF = pd.read_parquet(os.path.join(OUT, f'{tag}_oof_far.parquet'))
    y, w = PW.yb.to_numpy(), PW.w.to_numpy(); yf = PF.mfe_adr.to_numpy(); S = {'who': {}, 'far': {}, 'n': {}}
    S['n'] = {'who_rows': int(len(PW)), 'who_episodes': int(PW.eid.nunique()), 'who_days': int(PW.td.nunique()), 'far_rows': int(len(PF)),
              'far_cut_share': float((PF.mfe_end == 'CUT').mean()), 'break_share': float(PW.groupby('eid').yb.first().mean())}
    okw, okf = np.isfinite(PW.base.to_numpy()), np.isfinite(qcols(PF, 'base')).all(1)
    for lrn in learners:
        for nm in ('FULL', 'CTX', 'PERM'):
            p = PW[f'{lrn}_{nm}'].to_numpy(); ll = logloss(y, p); Q = qcols(PF, f'{lrn}_{nm}'); pb = pinball(yf, Q)
            _, La, Wd = day_sums(PW.td[okw], ll[okw], w[okw]); _, Lb, _ = day_sums(PW.td[okw], logloss(y[okw], PW.base.to_numpy()[okw]), w[okw])
            _, Fa, Wf = day_sums(PF.td[okf], pb[okf], np.ones(okf.sum())); _, Fb, _ = day_sums(PF.td[okf], pinball(yf[okf], qcols(PF, 'base')[okf]), np.ones(okf.sum()))
            S['who'][f'{lrn}_{nm}'] = {'logloss': float((ll * w).sum() / w.sum()), 'vs_base': block_ci(La, Lb, Wd)}
            S['far'][f'{lrn}_{nm}'] = {'pinball': float(pb.mean()), 'vs_base': block_ci(Fa, Fb, Wf),
                                       'cover_q10_q90': float(((yf >= Q[:, 0]) & (yf <= Q[:, 8])).mean())}
        _, La, Wd = day_sums(PW.td, logloss(y, PW[f'{lrn}_FULL'].to_numpy()), w); _, Lb, _ = day_sums(PW.td, logloss(y, PW[f'{lrn}_CTX'].to_numpy()), w)
        S['who'][f'{lrn}_FULL_vs_CTX'] = block_ci(La, Lb, Wd)
        _, Fa, Wf = day_sums(PF.td, pinball(yf, qcols(PF, f'{lrn}_FULL')), np.ones(len(PF))); _, Fb, _ = day_sums(PF.td, pinball(yf, qcols(PF, f'{lrn}_CTX')), np.ones(len(PF)))
        S['far'][f'{lrn}_FULL_vs_CTX'] = block_ci(Fa, Fb, Wf)
    S['winner'] = {'who': min(learners, key=lambda l: S['who'][f'{l}_FULL']['logloss']), 'far': min(learners, key=lambda l: S['far'][f'{l}_FULL']['pinball'])}
    json.dump(S, open(os.path.join(OUT, f'{tag}_cv_summary.json'), 'w'), indent=1); return S


# ---------------------------------------------------------------- ablations, fake zones, the trade (LEARN, development only)
def ablate(lw, lf, tag='learn'):
    """Leave one pattern group out of FULL (winner learners lw / lf); gain = loss without the group minus loss with it (positive = the group helps)."""
    print('look', log_look(f'Row 457 stage 3 LEARN ablations P1-P4 (leave one group out of FULL; WHO {lw}, HOW FAR {lf})', 8), flush=True)
    H, Rz, _ = load(tag); W, Fr = who_rows(H), far_rows(Rz); months = sorted(set(x[:7] for x in H.td))
    PW = pd.read_parquet(os.path.join(OUT, f'{tag}_oof_who.parquet')); PF = pd.read_parquet(os.path.join(OUT, f'{tag}_oof_far.parquet')); out = {}
    y, w, yf = PW.yb.to_numpy(), PW.w.to_numpy(), PF.mfe_adr.to_numpy()
    _, La, Wd = day_sums(PW.td, logloss(y, PW[f'{lw}_FULL'].to_numpy()), w); _, Fa, Wf = day_sums(PF.td, pinball(yf, qcols(PF, f'{lf}_FULL')), np.ones(len(PF)))
    for g, gc in GROUPS.items():
        cols = [c for c in FULL if c not in gc]; p = oof_who(lw, H, W, cols, months); Q = oof_far(lf, H, Fr, cols, months)
        PW[f'{lw}_no{g}'] = p
        for i in range(9): PF[f'{lf}_no{g}_q{i + 1}'] = Q[:, i]
        _, Lb, _ = day_sums(PW.td, logloss(y, p), w); _, Fb, _ = day_sums(PF.td, pinball(yf, Q), np.ones(len(PF)))
        out[g] = {'inputs': gc, 'who': block_ci(La, Lb, Wd), 'far': block_ci(Fa, Fb, Wf)}; print(g, json.dumps(out[g]), flush=True)
    PW.to_parquet(os.path.join(OUT, f'{tag}_oof_who.parquet')); PF.to_parquet(os.path.join(OUT, f'{tag}_oof_far.parquet'))
    json.dump(out, open(os.path.join(OUT, f'{tag}_ablations.json'), 'w'), indent=1); return out


def fake(lw, lf, tag='learn'):
    """Fake zones (+-0.37 ADR20): the same FULL vs CONTEXT-ONLY skill; the real gain must exceed it (difference CI on shared 5-day blocks)."""
    print('look', log_look(f'Row 457 stage 3 LEARN fake-zone placebo (+-0.37 ADR20; WHO {lw}, HOW FAR {lf}, FULL vs CONTEXT-ONLY)', 2), flush=True)
    Hs, Rs = [], []
    for sh in ('+0.37', '-0.37'):
        H_, R_, _ = load(f'{tag}_fake{sh}')
        for X in (H_, R_): X['eid'] = sh + '|' + X['eid']
        Hs.append(H_); Rs.append(R_)
    H, Rz = pd.concat(Hs, ignore_index=True), pd.concat(Rs, ignore_index=True); W, Fr = who_rows(H), far_rows(Rz); months = sorted(set(x[:7] for x in H.td))
    pw = {nm: oof_who(lw, H, W, cols, months) for nm, cols in (('FULL', FULL), ('CTX', CTX))}
    pf = {nm: oof_far(lf, H, Fr, cols, months) for nm, cols in (('FULL', FULL), ('CTX', CTX))}
    PW = pd.read_parquet(os.path.join(OUT, f'{tag}_oof_who.parquet')); PF = pd.read_parquet(os.path.join(OUT, f'{tag}_oof_far.parquet')); out = {}
    days = np.array(sorted(set(PW.td) | set(W.td)))
    def per_day(td, loss, wt):
        d = pd.DataFrame({'td': td, 'l': loss * wt}).groupby('td').l.sum(); return d.reindex(days).fillna(0).to_numpy()
    for tgt in ('who', 'far'):
        if tgt == 'who':
            rA = per_day(PW.td, logloss(PW.yb.to_numpy(), PW[f'{lw}_FULL'].to_numpy()), PW.w.to_numpy()); rB = per_day(PW.td, logloss(PW.yb.to_numpy(), PW[f'{lw}_CTX'].to_numpy()), PW.w.to_numpy())
            fA = per_day(W.td, logloss(W.yb.to_numpy(), pw['FULL']), W.w.to_numpy()); fB = per_day(W.td, logloss(W.yb.to_numpy(), pw['CTX']), W.w.to_numpy())
        else:
            yr, yf_ = PF.mfe_adr.to_numpy(), Fr.mfe_adr.to_numpy(); one = lambda n: np.ones(n)
            rA = per_day(PF.td, pinball(yr, qcols(PF, f'{lf}_FULL')), one(len(PF))); rB = per_day(PF.td, pinball(yr, qcols(PF, f'{lf}_CTX')), one(len(PF)))
            fA = per_day(Fr.td, pinball(yf_, pf['FULL']), one(len(Fr))); fB = per_day(Fr.td, pinball(yf_, pf['CTX']), one(len(Fr)))
        rng = np.random.default_rng(SEED); nd = len(days); st = np.arange(0, nd, 5); bs = []
        for _ in range(2000):
            ix = np.concatenate([np.arange(x, min(x + 5, nd)) for x in rng.choice(st, len(st))])
            bs.append((1 - rA[ix].sum() / rB[ix].sum()) - (1 - fA[ix].sum() / fB[ix].sum()))
        out[tgt] = {'real_skill': float(1 - rA.sum() / rB.sum()), 'fake_skill': float(1 - fA.sum() / fB.sum()), 'diff': float((1 - rA.sum() / rB.sum()) - (1 - fA.sum() / fB.sum())),
                    'diff_ci': [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], 'fake_episodes': int(W.eid.nunique()), 'fake_far_rows': int(len(Fr))}
        print(tgt, json.dumps(out[tgt]), flush=True)
    json.dump(out, open(os.path.join(OUT, f'{tag}_fake.json'), 'w'), indent=1); return out


def walk(o, h, l, c, e, last, d, entry, stop, tgt):
    """Minute walk from the entry bar e to `last` (time exit at its close): stop first on a shared bar, a gap through the stop fills at the open (cv-030)."""
    for v in range(e, last + 1):
        if not np.isfinite(h[v]): continue
        if (l[v] <= stop) if d > 0 else (h[v] >= stop): return d * (((min(o[v], stop) if d > 0 else max(o[v], stop)) if v > e else stop) - entry)
        if (h[v] >= tgt) if d > 0 else (l[v] <= tgt): return d * (tgt - entry)
    cc = c[e:last + 1]; cc = cc[np.isfinite(cc)]; return d * (cc[-1] - entry) if len(cc) else 0.0


def trade(lf, tag='learn'):
    """THE TRADE on LEARN out-of-fold forecasts (described; judged only on CONFIRM): trade when q50 >= 1.5 x stop, target q50, 90 min / session-cut exit.
    Controls: every row with a fixed 1.5 x stop target, random skip at the same rate (own q50 target, floored at 1.5 x stop), shuffled targets, the opposite side."""
    print('look', log_look(f'Row 457 stage 3 LEARN trade description (HOW FAR {lf} out-of-fold; controls; not a test)', 0), flush=True)
    PF = pd.read_parquet(os.path.join(OUT, f'{tag}_oof_far.parquet')); M = pd.read_parquet(os.path.join(OUT, f'{tag}_minutes.parquet'))
    Rz = pd.read_parquet(os.path.join(OUT, f'{tag}_resolutions.parquet')); Rz['eid'] = Rz['td'] + '#' + Rz['ep_t'].astype(int).astype(str)
    PF = PF.merge(Rz[['eid', 'to_cut_min']], on='eid', how='left'); bars = {d: g.sort_values('slot') for d, g in M.groupby('td')}
    q50 = PF[f'{lf}_FULL_q5'].to_numpy() * PF.adr.to_numpy(); stp = PF.stop_pts.to_numpy(); rng = np.random.default_rng(SEED)
    take = q50 >= 1.5 * stp; rand = np.zeros(len(PF), bool); rand[rng.choice(len(PF), int(take.sum()), replace=False)] = True
    shuf = q50.copy(); shuf[take] = rng.permutation(q50[take])
    arms = {'MODEL': (take, q50, 1), 'ALL_1.5x': (np.ones(len(PF), bool), 1.5 * stp, 1), 'RANDOM_SKIP': (rand, np.maximum(q50, 1.5 * stp), 1),
            'SHUFFLED_TARGET': (take, shuf, 1), 'OPPOSITE': (take, q50, -1)}
    rows = []
    for i, r in enumerate(PF.itertuples()):
        g = bars.get(r.td)
        if g is None: continue
        o, h, l, c = (g[x].to_numpy() for x in ('o', 'h', 'l', 'c')); e = int(r.u) + 1; last = min(NSLOT - 1, e + min(F.HOLD, int(r.to_cut_min)) - 1)
        for nm, (mask, tg, sgn) in arms.items():
            if not mask[i]: continue
            d = int(r.win_dir) * sgn; en = o[e] + d * F.TICK if sgn < 0 else r.entry
            pts = walk(o, h, l, c, e, last, d, en, en - d * r.stop_pts, en + d * tg[i]); rows.append({'arm': nm, 'td': r.td, 'pts': pts})
    T_ = pd.DataFrame(rows); T_['usd'] = 2 * T_.pts - 2; T_['usd4'] = 2 * T_.pts - 4; half = sorted(PF.td.unique())[len(PF.td.unique()) // 2]; out = {}
    for nm, g in T_.groupby('arm'):
        dd = g.groupby('td').usd.sum(); t = dd.mean() / dd.std(ddof=1) * np.sqrt(len(dd)) if len(dd) > 2 else np.nan
        out[nm] = {'n': int(len(g)), 'usd_per_trade': float(g.usd.mean()), 'usd4_per_trade': float(g.usd4.mean()), 'win_rate': float((g.pts > 0).mean()),
                   'by_day_t': float(t), 'half1_usd': float(g[g.td < half].usd.mean()), 'half2_usd': float(g[g.td >= half].usd.mean())}
        print(nm, json.dumps(out[nm]), flush=True)
    json.dump(out, open(os.path.join(OUT, f'{tag}_trade.json'), 'w'), indent=1); return out


def extra(lrn, setname, tag='learn'):
    """Amendment E: out-of-fold predictions of one more input set for one learner, added to the OOF files."""
    print('look', log_look(f'Row 457 amendment E: {lrn} {setname} out-of-fold (WHO + HOW FAR)', 0), flush=True)
    H, Rz, _ = load(tag); W, Fr = who_rows(H), far_rows(Rz); months = sorted(set(x[:7] for x in H.td))
    fw, ff = os.path.join(OUT, f'{tag}_oof_who.parquet'), os.path.join(OUT, f'{tag}_oof_far.parquet'); PW, PF = pd.read_parquet(fw), pd.read_parquet(ff)
    assert (PW.eid.to_numpy() == W.eid.to_numpy()).all() and (PW.u.to_numpy() == W.u.to_numpy()).all() and (PF.eid.to_numpy() == Fr.eid.to_numpy()).all()
    PW[f'{lrn}_{setname}'] = oof_who(lrn, H, W, SETS[setname], months); Q = oof_far(lrn, H, Fr, SETS[setname], months)
    for i in range(9): PF[f'{lrn}_{setname}_q{i + 1}'] = Q[:, i]
    PW.to_parquet(fw); PF.to_parquet(ff)


def minute_split(lrn, a='FULL', b='GEOM', tag='learn'):
    """Amendment E: WHO skill of a over b by fight minute m (day-block CIs)."""
    PW = pd.read_parquet(os.path.join(OUT, f'{tag}_oof_who.parquet')); PW['m'] = PW.u - PW.eid.str.split('#').str[1].astype(int); out = {}
    for nm, lo, hi in (('m0', 0, 0), ('m1-2', 1, 2), ('m3-5', 3, 5), ('m6-15', 6, 15), ('m16+', 16, 999), ('all', 0, 999)):
        g = PW[(PW.m >= lo) & (PW.m <= hi)]; y = g.yb.to_numpy(); w = np.ones(len(g))                   # every episode alive at that minute counts once per minute
        _, La, Wd = day_sums(g.td, logloss(y, g[f'{lrn}_{a}'].to_numpy()), w); _, Lb, _ = day_sums(g.td, logloss(y, g[f'{lrn}_{b}'].to_numpy()), w)
        _, Lc, _ = day_sums(g.td, logloss(y, np.full(len(g), y.mean())), w)
        out[nm] = {'rows': int(len(g)), 'break_share': float(y.mean()), f'{a}_vs_{b}': block_ci(La, Lb, Wd), f'{b}_vs_const': block_ci(Lb, Lc, Wd)}
        print(nm, len(g), 'break', round(y.mean(), 3), f'{a} vs {b} skill', round(out[nm][f'{a}_vs_{b}']['skill'], 4), [round(x, 4) for x in out[nm][f'{a}_vs_{b}']['skill_ci']],
              f'| {b} vs constant', round(out[nm][f'{b}_vs_const']['skill'], 4), flush=True)
    json.dump(out, open(os.path.join(OUT, f'{tag}_minute_split_{lrn}.json'), 'w'), indent=1); return out


# ---------------------------------------------------------------- selftest (synthetic)
def selftest():
    ok = []; rng = np.random.default_rng(1)
    B = rcs(np.linspace(0, 100, 201), [2, 10, 30, 60, 90]); lin = B[181:, 1:]                                  # x > 90 = beyond the last knot: every term is linear in x
    ok.append(('restricted cubic spline: 4 columns, linear beyond the last knot', B.shape[1] == 4 and np.allclose(np.diff(lin, 2, axis=0), 0, atol=1e-6)))
    y = np.array([1.0, 2.0]); Q = np.tile(np.arange(1, 10) / 10 * 3, (2, 1))
    ok.append(('pinball: hand value', abs(pinball(y, Q)[0] - np.mean([max(q * (1 - x), (q - 1) * (1 - x)) for q, x in zip(QS, Q[0])])) < 1e-12))
    X = np.array([[1.0, np.nan], [3.0, np.nan], [5.0, 2.0]]); pp = Prep(X); Z = pp(X)
    ok.append(('Prep: NaN -> median, flag column for a > 5% missing input, standardised', Z.shape == (3, 3) and abs(Z[:, 0].mean()) < 1e-12 and Z[0, 2] == 1 and Z[2, 2] == 0))
    a = rng.random(100) + 1; ci = block_ci(a, a, np.ones(100))
    ok.append(('block CI of identical losses = 0 skill, 0 width', ci['skill'] == 0 and ci['skill_ci'] == [0.0, 0.0]))

    class Fake:                                                                      # constant hazards 0.1 BREAK / 0.3 REJECT -> P(BREAK first) = 0.25
        classes_ = np.array([0, 1, 2]); coef_ = np.zeros((3, 5)); intercept_ = np.log(np.array([0.6, 0.1, 0.3]))
    te = pd.DataFrame({'X1': [0.0, 1.0, 2.0], 'm': [0, 40, 89]}); fpp = Prep(np.array([[0.0], [1.0], [2.0]]))
    ok.append(('hazard: constant-covariate cumulative incidence = h_b / (h_b + h_r) at any minute', np.allclose(hazard_who((Fake(), fpp, [1, 5, 10, 20, 40], ['X1']), te), 0.25)))
    # learnability on synthetic episodes: the label follows one fight input; every learner must beat a coin (CV log loss < 0.6)
    n_ep = 1200; rows = []
    for e in range(n_ep):
        sig = rng.normal(); yb = int(rng.random() < 1 / (1 + np.exp(-2.5 * sig))); d = f'2024-{1 + e % 12:02d}-{1 + (e // 12) % 28:02d}'
        for u in range(int(rng.integers(2, 8))):
            r = {c: rng.normal() for c in FULL}; r.update(OI_EP=sig + rng.normal() * 0.3, td=d, eid=f'{d}#{e}', u=u, m=u, ep_t=0, sess='RTH', yb=yb,
                                                        y=(1 if yb else 2) if u == 0 else 0)
            rows.append(r)
    W = pd.DataFrame(rows); W['w'] = 1.0 / W.groupby('eid').u.transform('size'); months = sorted(set(x[:7] for x in W.td))
    H = W.copy(); H['y'] = 0; lastu = H.groupby('eid').u.transform('max'); H.loc[H.u == lastu, 'y'] = np.where(H.loc[H.u == lastu, 'yb'] == 1, 1, 2)
    for lrn in ('tree', 'hazard', 'gru'):
        p = oof_who(lrn, H, W, FULL, months); ll = float((logloss(W.yb.to_numpy(), p) * W.w).sum() / W.w.sum())
        pp_ = oof_who(lrn, H, W, FULL, months, perm=True); lp = float((logloss(W.yb.to_numpy(), pp_) * W.w).sum() / W.w.sum())
        ok.append((f'{lrn}: learns a planted signal (CV log loss {ll:.3f} < 0.6) and the label permutation does not ({lp:.3f} > 0.68)', ll < 0.6 and lp > 0.68))
    for nm, v in ok: print('PASS' if v else 'FAIL', nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'cv', 'summary', 'ablate', 'fake', 'trade', 'extra', 'minutes'])
    ap.add_argument('--learners', default='tree,hazard,gru'); ap.add_argument('--who'); ap.add_argument('--far'); ap.add_argument('--set', default='GEOM'); a = ap.parse_args(); L_ = a.learners.split(',')
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    if a.phase == 'extra': extra(L_[0], a.set); sys.exit(0)
    if a.phase == 'minutes': minute_split(L_[0]); sys.exit(0)
    if a.phase in ('ablate', 'fake', 'trade'):
        S = json.load(open(os.path.join(OUT, 'learn_cv_summary.json'))); lw, lf = a.who or S['winner']['who'], a.far or S['winner']['far']
        S = ablate(lw, lf) if a.phase == 'ablate' else fake(lw, lf) if a.phase == 'fake' else trade(lf)
    else: S = cv(L_) if a.phase == 'cv' else summarize('learn', L_)
    print(json.dumps(S, indent=1))
