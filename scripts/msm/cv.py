"""Shared, corrected cross-validation and model fitting for the market-state model from step 2 on (fixes of Hydrogen High's review of step 1, docs/MSM_HEAD1_RESULT_20261116.md 'Review').
- Folds are contiguous DATE blocks; a 1-session embargo after each test block (labels end inside their session, so purging = removing test dates).
- Every hyperparameter, the number of boosting rounds and the MODEL CLASS are chosen by an inner date-grouped CV INSIDE the training fold (contiguous date blocks, 1-session embargo), with preprocessing
  (median imputation, standardisation) fitted on the inner training part only and WEIGHTED inner losses. The outer test fold is never seen by any choice.
- Classes: 'ridge' (ridge / logistic on all inputs), 'lgb' (LightGBM, leaf size scaled to the sample), 'hybrid' (ridge / logistic on the BASE inputs, LightGBM boosted from that prediction on all inputs).
Losses: squared error ('reg') or log-loss ('clf')."""
import numpy as np
import lightgbm as lgb
from sklearn.linear_model import Ridge, LogisticRegression
SEED = 20261116
ALPHAS_REG = [0.1, 1, 10, 100, 1000]; CS_CLF = [0.01, 0.1, 1, 10]
LGB_BASE = dict(num_leaves=15, learning_rate=0.03, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=10.0, verbose=-1, seed=SEED, num_threads=8)


def date_blocks(dates, k):
    return [list(b) for b in np.array_split(np.array(sorted(dates)), k)]


def outer_folds(dates, k=6):
    blocks = date_blocks(dates, k); out = []
    for i, tb in enumerate(blocks):
        emb = set(blocks[i + 1][:1]) if i + 1 < k else set()
        out.append((set(tb), emb))
    return out


def loss(y, p, kind):
    if kind == 'reg': return (p - y) ** 2
    p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


class Prep:
    def fit(self, X):
        self.med = np.nanmedian(X, axis=0); self.med = np.where(np.isnan(self.med), 0.0, self.med)
        Z = np.where(np.isnan(X), self.med, X); self.mu = Z.mean(0); self.sd = Z.std(0) + 1e-12; return self

    def tr(self, X):
        return (np.where(np.isnan(X), self.med, X) - self.mu) / self.sd


def _lin(kind, a):
    return Ridge(alpha=a) if kind == 'reg' else LogisticRegression(C=a, max_iter=3000)


def _lin_pred(m, Z, kind):
    return m.predict(Z) if kind == 'reg' else m.predict_proba(Z)[:, 1]


def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6); return np.log(p / (1 - p))


def inner_splits(df, k=3):
    dates = sorted(df.date.unique()); out = []
    for test, emb in outer_folds(dates, k):
        te = df.date.isin(test).values; trn = ~df.date.isin(test | emb).values
        out.append((trn, te))
    return out


def fit_linear_fixed(X, y, w, kind, a):
    P = Prep().fit(X); m = _lin(kind, a).fit(P.tr(X), y, sample_weight=w); return lambda Xn: _lin_pred(m, P.tr(Xn), kind)


def choose_linear(df, cols, ycol, wcol, kind, splits):
    best = None
    for a in (ALPHAS_REG if kind == 'reg' else CS_CLF):
        L = 0.0; W = 0.0
        for trn, te in splits:
            f = fit_linear_fixed(df[cols].values[trn], df[ycol].values[trn], df[wcol].values[trn], kind, a)
            L += np.sum(loss(df[ycol].values[te], f(df[cols].values[te]), kind) * df[wcol].values[te]); W += df[wcol].values[te].sum()
        if best is None or L / W < best[0]: best = (L / W, a)
    return best


def _lgb_params(kind, n):
    return dict(LGB_BASE, objective='regression' if kind == 'reg' else 'binary', min_data_in_leaf=max(20, int(round(n / 250))))


def _lgb_train(X, y, w, kind, rounds, init=None, valid=None):
    ds = lgb.Dataset(X, y, weight=w, init_score=init)
    if valid is None: return lgb.train(_lgb_params(kind, len(y)), ds, rounds)
    Xv, yv, wv, iv = valid; dv = lgb.Dataset(Xv, yv, weight=wv, init_score=iv, reference=ds)
    return lgb.train(_lgb_params(kind, len(y)), ds, rounds, valid_sets=[dv], callbacks=[lgb.early_stopping(100, verbose=False)])


def _raw_to_pred(raw, kind):
    return raw if kind == 'reg' else 1 / (1 + np.exp(-raw))


def choose_lgb(df, cols, ycol, wcol, kind, splits, base_cols=None, base_alpha=None):
    """Inner CV for the round count (mean early-stopped best iteration, rescaled to the full training size). With base_cols: the HYBRID (boost from the linear base prediction)."""
    L = 0.0; W = 0.0; its = []
    for trn, te in splits:
        X, y, w = df[cols].values, df[ycol].values, df[wcol].values
        init_tr = init_te = None
        if base_cols is not None:
            f = fit_linear_fixed(df[base_cols].values[trn], y[trn], w[trn], kind, base_alpha); bt, be = f(df[base_cols].values[trn]), f(df[base_cols].values[te])
            init_tr, init_te = (bt, be) if kind == 'reg' else (_logit(bt), _logit(be))
        # early stopping on the LAST 20% of the inner training dates (never on te), then the stopped model is scored on te (fix of Hydrogen's step-2 design critique)
        td = sorted(df.date.values[trn]); cut = td[int(len(td) * 0.8)]; fit_m = trn & (df.date.values < cut); val_m = trn & (df.date.values >= cut)
        itv = None
        if base_cols is not None:
            itv = (bt[(df.date.values[trn] >= cut)]); init_fit = bt[(df.date.values[trn] < cut)]
            if kind == 'clf': itv, init_fit = _logit(itv), _logit(init_fit)
        else: init_fit = None
        m = _lgb_train(X[fit_m], y[fit_m], w[fit_m], kind, 3000, init_fit, (X[val_m], y[val_m], w[val_m], itv))
        best = m.best_iteration or 3000
        m2 = _lgb_train(X[trn], y[trn], w[trn], kind, best, init_tr)          # refit on the whole inner training part at the stopped size, then score te
        raw = m2.predict(X[te], raw_score=True) + (init_te if init_te is not None else 0.0)
        L += np.sum(loss(y[te], _raw_to_pred(raw, kind), kind) * w[te]); W += w[te].sum(); its.append(best)
    return L / W, int(round(np.mean(its)))                                   # no size rescaling (Hydrogen: min_data_in_leaf already scales with n)


class LinearFit:
    """A fitted ridge / logistic with its fold-local preprocessing (picklable; replaces the closure of fit_linear_fixed for saved models)."""
    def __init__(self, X, y, w, kind, a):
        self.kind = kind; self.P = Prep().fit(X); self.m = _lin(kind, a).fit(self.P.tr(X), y, sample_weight=w)

    def __call__(self, Xn):
        return _lin_pred(self.m, self.P.tr(Xn), self.kind)


class FittedModel:
    """Everything fit_predict chose and fitted on T, saveable (pickle) for frozen live use: predict(S) and base_predict(S) give exactly fit_predict's outputs."""
    def __init__(self, T, base_cols, all_cols, ycol, wcol, kind, classes=('ridge', 'lgb', 'hybrid')):
        self.base_cols, self.all_cols, self.kind = list(base_cols), list(all_cols), kind
        splits = inner_splits(T)
        bl, ba = choose_linear(T, base_cols, ycol, wcol, kind, splits)
        y, w = T[ycol].values, T[wcol].values
        self.base = LinearFit(T[base_cols].values, y, w, kind, ba)
        inner = {}
        if 'ridge' in classes: inner['ridge'] = choose_linear(T, all_cols, ycol, wcol, kind, splits)
        if 'lgb' in classes: inner['lgb'] = choose_lgb(T, all_cols, ycol, wcol, kind, splits)
        if 'hybrid' in classes: inner['hybrid'] = choose_lgb(T, all_cols, ycol, wcol, kind, splits, base_cols, ba)
        self.cls = min(inner, key=lambda c: inner[c][0]); self.inner = {c: float(v[0]) for c, v in inner.items()}; X = T[all_cols].values
        self.lin = self.booster = None
        if self.cls == 'ridge': self.lin = LinearFit(X, y, w, kind, inner['ridge'][1])
        elif self.cls == 'lgb': self.booster = _lgb_train(X, y, w, kind, inner['lgb'][1]).model_to_string()
        else:
            bt = self.base(T[base_cols].values); it = bt if kind == 'reg' else _logit(bt)
            self.booster = _lgb_train(X, y, w, kind, inner['hybrid'][1], it).model_to_string()

    def base_predict(self, S):
        return self.base(S[self.base_cols].values)

    def predict(self, S):
        if self.cls == 'ridge': return self.lin(S[self.all_cols].values)
        b = lgb.Booster(model_str=self.booster); raw = b.predict(S[self.all_cols].values, raw_score=True)
        if self.cls == 'hybrid':
            bs = self.base_predict(S); raw = raw + (bs if self.kind == 'reg' else _logit(bs))
        return _raw_to_pred(raw, self.kind)


def fit_predict(T, S, base_cols, all_cols, ycol, wcol, kind, classes=('ridge', 'lgb', 'hybrid')):
    """Chooses the class (and its settings) by inner CV on T only; returns (prediction on S, chosen class, inner losses, the baseline prediction on S).
    The BASELINE (always reported) is the linear model on base_cols with its own inner-CV alpha. Implemented through FittedModel (one implementation for research and saved models)."""
    m = FittedModel(T, base_cols, all_cols, ycol, wcol, kind, classes)
    return m.predict(S), m.cls, m.inner, m.base_predict(S)


def run_outer(df, base_cols, all_cols, ycol, wcol, kind, classes=('ridge', 'lgb', 'hybrid'), k=6):
    pb = np.full(len(df), np.nan); pm = np.full(len(df), np.nan); chosen = []
    for test, emb in outer_folds(sorted(df.date.unique()), k):
        te = df.date.isin(test).values; tr = ~df.date.isin(test | emb).values
        p, cls, inner, b = fit_predict(df[tr], df[te], base_cols, all_cols, ycol, wcol, kind, classes); pm[te] = p; pb[te] = b; chosen.append(cls)
    return pb, pm, chosen


def walk_forward(df, base_cols, all_cols, ycol, wcol, kind, start='2023-09', classes=('ridge', 'lgb', 'hybrid')):
    """Expanding monthly walk-forward; every choice made inside each expanding training window (no information from later months). Returns (gain, baseline predictions, model predictions; NaN before start)."""
    pb = np.full(len(df), np.nan); pm = np.full(len(df), np.nan)
    for mo in sorted(m for m in df.date.str[:7].unique() if m >= start):
        te = (df.date.str[:7] == mo).values; tr = (df.date < mo + '-01').values
        if df[tr].date.nunique() < 60: continue
        p, cls, inner, b = fit_predict(df[tr], df[te], base_cols, all_cols, ycol, wcol, kind, classes); pm[te] = p; pb[te] = b
    ok = ~np.isnan(pb)
    return float(1 - np.sum(loss(df[ycol].values[ok], pm[ok], kind) * df[wcol].values[ok]) / np.sum(loss(df[ycol].values[ok], pb[ok], kind) * df[wcol].values[ok])), pb, pm


def gain_ci(df, y, pb, pm, kind, w, nb=10000, block_days=1, seed=SEED):
    """Gain = 1 - weighted loss(model) / weighted loss(baseline); CI by a (circular) block bootstrap over trade dates; block_days 1 = the day-blocked bootstrap."""
    g = df.assign(lb=loss(y, pb, kind) * w, lm=loss(y, pm, kind) * w).groupby('date')[['lb', 'lm']].sum().values
    obs = 1 - g[:, 1].sum() / g[:, 0].sum(); n = len(g); rng = np.random.default_rng(seed); bs = np.empty(nb); nblk = int(np.ceil(n / block_days))
    for i in range(nb):
        st = rng.integers(0, n, nblk); idx = (st[:, None] + np.arange(block_days)[None, :]).ravel()[:n] % n
        s = g[idx].sum(0); bs[i] = 1 - s[1] / s[0]
    return float(obs), [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], float(((bs <= 0).sum() + 1) / (nb + 1))      # one-sided p (H1: gain > 0), +1 smoothing


def uniqueness(df, H):
    w = np.ones(len(df)); pos = {ix: k for k, ix in enumerate(df.index)}
    for d, g in df.groupby('date'):
        a = (g.dec_sec.values // 60).astype(int); b = a + H; lo = a.min(); c = np.zeros(b.max() - lo + 1)
        for x, y in zip(a, b): c[x - lo:y - lo] += 1
        for ix, x, y in zip(g.index, a, b): w[pos[ix]] = np.mean(1.0 / c[x - lo:y - lo])
    return w
