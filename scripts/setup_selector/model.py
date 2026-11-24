"""Setup selector, the scorer (prereg docs/SETUP_SELECTOR_WALKFORWARD_PREREG_20261124.md section 4). One exported function per arm; a later live decider must import
these unchanged (hr-022). Training rows must already be restricted to fires RESOLVED before the cutoff by the caller (walk_forward does this)."""
import numpy as np, pandas as pd

MU0 = -4.0                       # zero skill: gross 0 minus the $4 friction
ALPHAS = [0.1, 1.0, 10.0, 100.0, 1000.0]
TAU2_FLOOR = 1e-6


def winsor(y):
    lo, hi = np.percentile(y, [1, 99]); return np.clip(y, lo, hi)


def fit_eb(train):
    """Arm A: empirical-Bayes shrinkage of each cell's mean net toward MU0. kappa = sigma2_within / tau2 by method of moments."""
    if len(train) < 2: return {'cells': {}, 'kappa': np.inf}
    y = winsor(train.net.values); t = train.assign(y=y)
    g = t.groupby('cell').y; n = g.size(); m = g.mean(); v = g.var(ddof=1)
    sig2 = float(np.nansum(v * (n - 1)) / max(1, np.nansum(n - 1)))          # pooled within-cell variance
    tau2 = max(float(np.mean((m - MU0) ** 2 - sig2 / n)), TAU2_FLOOR)
    kappa = sig2 / tau2
    pred = MU0 + n / (n + kappa) * (m - MU0)
    return {'cells': pred.to_dict(), 'n': n.to_dict(), 'kappa': kappa, 'sig2': sig2, 'tau2': tau2}


def predict_eb(model, rows):
    return rows.cell.map(model['cells']).fillna(MU0).astype(float).values


def design(rows, pa, med):
    """Ridge design: Arm A prediction + group indicators + group x 4 context features (missing -> training median)."""
    X = [pa]
    for g in ['CONT', 'FADE', 'OTHER']:
        ind = (rows.group.values == g).astype(float); X.append(ind)
        for f in ['er60', 'volx', 'esc', 'comp']:
            X.append(ind * np.where(np.isfinite(rows[f].values), rows[f].values, med[f]))
    return np.column_stack(X)


def _ridge(X, y, alpha):
    mu, sd = X.mean(0), X.std(0); sd[sd == 0] = 1; Z = (X - mu) / sd; ym = y.mean()
    w = np.linalg.solve(Z.T @ Z + alpha * np.eye(Z.shape[1]), Z.T @ (y - ym))
    return lambda X2: ym + ((X2 - mu) / sd) @ w


def fit_ridge(train, pa_train):
    """Arm B: ridge on the as-of Arm A prediction + context; alpha by time-ordered 5-fold forward-chaining CV inside the training set."""
    med = {f: float(np.nanmedian(train[f].values)) if np.isfinite(train[f].values).any() else 0.0 for f in ['er60', 'volx', 'esc', 'comp']}
    X = design(train, pa_train, med); y = winsor(train.net.values)
    order = np.argsort(train.fired_at.values, kind='stable'); X, y = X[order], y[order]
    folds = np.array_split(np.arange(len(y)), 6)
    best, best_err = ALPHAS[-1], np.inf
    for a in ALPHAS:
        errs = []
        for k in range(1, 6):
            tr = np.concatenate(folds[:k]); te = folds[k]
            if len(tr) < 50 or len(te) == 0: continue
            f = _ridge(X[tr], y[tr], a); errs.append(np.mean((f(X[te]) - y[te]) ** 2))
        if errs and np.mean(errs) < best_err: best, best_err = a, np.mean(errs)
    return {'f': _ridge(X, y, best), 'alpha': best, 'med': med}


def predict_ridge(model, rows, pa):
    return model['f'](design(rows, pa, model['med']))
