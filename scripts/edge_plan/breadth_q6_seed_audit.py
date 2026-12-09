"""Row 405 audit (cv-020: a second method for E2, the size endpoint; logs its look). After the frozen run only.
The run's E2 gain (breadth lowers the T5A squared error by 0.67%) comes from ONE LightGBM seed with row / column subsampling. This re-fits
BASE and BASE+breadth with other seeds through the runner's own loaders / folds (hr-022), and judges the paired daily gain with a
5-session block bootstrap instead of the run's Diebold-Mariano HAC statistic. It also reports how far two BASE fits with different seeds
are apart (pure seed noise), which the gain has to beat to mean anything.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_q6_seed_audit.py"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_q6 as Q  # noqa: E402

V, V3, BF, T5 = Q.V, Q.V3, Q.BF, Q.T5
AUDIT_SEEDS = (101, 202, 303)


def boot(d, rng, n=2000, block=5):
    """One-sided p that the mean daily gain is <= 0, resampling blocks of `block` consecutive sessions."""
    k = len(d) // block; B = d[:k * block].reshape(k, block).mean(axis=1); m = np.array([B[rng.integers(0, k, k)].mean() for _ in range(n)])
    return float((m <= 0).mean()), float(m.std())


def main():
    look = Q.log_look(3, 'Row 405 audit: E2 re-fitted with three other LightGBM seeds, block-bootstrap p, seed noise of the base model (descriptive)')
    ev, F = Q.load_capped(); Fb = pd.read_parquet(BF.OUT, columns=['minute_et', 'avail_et', 'trade_date', 'clock'] + BF.MODEL_GROUP)
    base = V3.columns(F); bcols = [f'b_{c}' for c in BF.MODEL_GROUP]; Y = T5._build_grid_features(Q.ROOT, ev, include_y=True, max_date=Q.CAP)
    Fx = pd.concat([F, Q.breadth_cols(F, Fb).set_axis(bcols, axis=1)], axis=1)
    D = Fx.merge(Y, on='eid', how='inner'); D = D[np.isfinite(D.y) & np.isfinite(D.x1) & np.isfinite(D.x2)].reset_index(drop=True)
    rng = np.random.default_rng(7); out, preds = [], {}
    for sd in AUDIT_SEEDS:
        V.LGB['random_state'] = sd
        pb = Q.e2_fit(D, base + ['x1', 'x2']); pB = Q.e2_fit(D, base + bcols + ['x1', 'x2']); assert pb.index.equals(pB.index)
        M = pd.DataFrame({'trade_date': D.trade_date[pb.index].to_numpy(), 'y': D.y[pb.index].to_numpy(), 'base': pb.to_numpy(), 'b': pB.to_numpy()})
        M['se_base'], M['se_b'] = (M.y - M.base) ** 2, (M.y - M.b) ** 2; preds[sd] = M
        g = (M.se_base - M.se_b).groupby(M.trade_date).mean().sort_index().to_numpy(); p, se = boot(g, rng); a = M.trade_date < Q.SPLIT
        r = dict(seed=sd, n=len(M), rel_mse_reduction_pct=100 * (1 - M.se_b.mean() / M.se_base.mean()), first_pct=100 * (1 - M.se_b[a].mean() / M.se_base[a].mean()),
                 second_pct=100 * (1 - M.se_b[~a].mean() / M.se_base[~a].mean()), boot_p=p, boot_z=float(g.mean() / se)); out.append(r); print(json.dumps(r, default=float), flush=True)
    s = AUDIT_SEEDS; noise = [100 * (1 - preds[s[i]].se_base.mean() / preds[s[j]].se_base.mean()) for i in range(3) for j in range(3) if i < j]
    ens_b = np.mean([preds[k].base for k in s], axis=0); ens_B = np.mean([preds[k].b for k in s], axis=0); y = preds[s[0]].y.to_numpy()
    res = dict(look=look, seeds=out, base_seed_noise_pct=noise, mean_gain_pct=float(np.mean([r['rel_mse_reduction_pct'] for r in out])),
               ensemble_gain_pct=float(100 * (1 - ((y - ens_B) ** 2).mean() / ((y - ens_b) ** 2).mean())))
    g = pd.Series((y - ens_b) ** 2 - (y - ens_B) ** 2).groupby(preds[s[0]].trade_date.to_numpy()).mean().sort_index().to_numpy(); res['ensemble_boot_p'], _ = boot(g, rng)
    json.dump(res, open(os.path.join(Q.OUTD, 'seed_audit.json'), 'w'), indent=1, default=float); print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
