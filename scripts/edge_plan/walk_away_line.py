"""Row 347 addendum 2 (docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md section 12): a walk-away line for the break trade. Planning arithmetic."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'mining'), HERE):
    sys.path.insert(0, _p)
import evidence as EV  # noqa: E402                  cusum_vs_zero(), first_crossing()
import roster_priority as RP  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import target_extender as TE  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'size_on_proven'); FAMILY = 'size_on_proven_20261206'; PATHS, YEAR, YEARS, BLOCK = 4000, 470, 5, 38


def trades():
    Z = pd.read_parquet(RP.BR_BOOK).sort_values('ns'); d = pd.to_datetime(Z.trade_date); Z = Z[(d >= TE.LO) & (d <= TE.HI)]
    return (2.0 * (Z.gross.astype(float) / Z.adr.astype(float) * RP.ADR_NOW - RP.COST)).to_numpy()


def paths(u, rng):
    n = YEAR * YEARS; nb = -(-n // BLOCK); st = rng.integers(0, len(u) - BLOCK + 1, (PATHS, nb)); return u[(st[:, :, None] + np.arange(BLOCK)[None, None, :]).reshape(PATHS, -1)[:, :n]]


def under(X):
    eq = np.cumsum(X, axis=1); return np.maximum.accumulate(np.maximum(eq, 0.0), axis=1) - eq


def first(hit):
    return np.where(hit.any(axis=1), hit.argmax(axis=1), -1)


def report(tag, stop, U):
    """stop[kind] = first stop index a path (-1 none); U[kind] = dollars under the high."""
    months = lambda t: 12.0 * (t + 1) / YEAR  # noqa: E731
    a, d, h = stop['alive'], stop['dead'], stop['half']; got = d >= 0; back = U['dead'][np.arange(PATHS)[got], d[got]]
    r = dict(alive_stopped={f'{y}y': float(((a >= 0) & (a < y * YEAR)).mean()) for y in (1, 3, 5)}, dead_stopped={f'{m}m': float(((d >= 0) & (d < m * YEAR // 12)).mean()) for m in (6, 12, 24)},
             dead_median_months=float(np.median(np.where(got, months(d), 99.0))), dead_given_back=[float(np.median(back)), float(np.quantile(back, 0.9))], half_stopped={f'{y}y': float(((h >= 0) & (h < y * YEAR)).mean()) for y in (2, 5)})
    print(f"{tag}: healthy book stopped by mistake within 1 / 3 / 5 years {100 * r['alive_stopped']['1y']:.0f}% / {100 * r['alive_stopped']['3y']:.0f}% / {100 * r['alive_stopped']['5y']:.0f}%; "
          f"dead edge stopped within 6 / 12 / 24 months {100 * r['dead_stopped']['6m']:.0f}% / {100 * r['dead_stopped']['12m']:.0f}% / {100 * r['dead_stopped']['24m']:.0f}%, median {r['dead_median_months']:.0f} months, "
          f"given back from the high at the stop {r['dead_given_back'][0]:,.0f} (9 in 10 under {r['dead_given_back'][1]:,.0f}); half the edge stopped within 2 / 5 years {100 * r['half_stopped']['2y']:.0f}% / {100 * r['half_stopped']['5y']:.0f}%", flush=True)
    return r


def main():
    mk = os.path.join(OUT, 'look_walk_away.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{TE.LO}..{TE.HI} NQ, the saved break book (trade P&L in order)', kind='EXPLORE', tests=0, label='row 347 addendum 2: a walk-away line for the break trade (planning arithmetic, no significance claim)',
                                                 script='scripts/edge_plan/walk_away_line.py', prereg='docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md', claimSlug=FAMILY, ref=f'{FAMILY}_walk_away', notes='drawdown line and the house CUSUM, alive / dead / half paths'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); u = trades(); mu = float(u.mean()); rng = np.random.default_rng(3472); X = paths(u, rng); K = {'alive': X, 'dead': X - mu, 'half': X - mu / 2}
    print(f'{len(u)} trades, mean {mu:+.2f}, spread a trade {u.std():.0f}; {PATHS} paths of {YEARS} years', flush=True); U = {k: under(v) for k, v in K.items()}; first_year = U['alive'][:, :YEAR].max(axis=1); res = dict(mean=mu, lines={})
    print('worst drop of a healthy book inside its first year: median %s, 90th %s, 95th %s, 99th %s' % tuple(f'{np.quantile(first_year, q):,.0f}' for q in (0.5, 0.9, 0.95, 0.99)), flush=True)
    for q in (0.95, 0.99):
        L = float(np.quantile(first_year, q)); res['lines'][f'dollar_{int(100 * q)}'] = dict(L=L, **report(f'dollar line {L:,.0f} ({int(100 * q)}th)', {k: first(U[k] >= L) for k in K}, U))
    Sp = {k: EV.cusum_vs_zero(v, mu, np.inf)[0] for k, v in K.items()}; h = float(np.quantile(Sp['alive'][:, :YEAR].max(axis=1), 0.95))
    res['lines']['cusum_95'] = dict(h=h, **report(f'statistical stop (bar {h:.1f}, 5% false stops in year one)', {k: EV.first_crossing(Sp[k], h) for k in K}, U)); json.dump(res, open(os.path.join(OUT, 'walk_away.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
