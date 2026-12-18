#!/usr/bin/env python3
"""The miner's ONE history screen, stage M3 (docs/EDGE_MINER_PROTOCOL_20261217.md sections 3.2-3.4 and 5). A pass makes a candidate a LEAD, nothing more.

screen_cell(T, ...) judges one cell; whole_scan(cells, ...) is the section 3.2 gate over a declared grid (the real best cell must beat the best cell
of the same grid under a shared day-block sign shuffle, same pass, hr-041); a grid that fails it yields NO candidate. Neither runs without a look id
(hr-023: the look is logged in its own call BEFORE any outcome is read). Section 5, in order, per cell:
  1. before cost: mean gross > 0 AND above the 95th percentile of the placebo means (placebo = the caller's same-timing random-direction re-walk, one
     row per seed, cv-029; a directional rule's placebo is never just -gross, because brackets are asymmetric)
  2. after cost at the LIVE band, charged here on every trade whatever its side (the 12-17 silver error: never flip a cost-netted number); a caller's
     own net column must equal gross - cost on both sides or the cell is refused (the planted-cost self-test)
  3. the DAY is the unit: per-session sums (same-moment fires are already one event when the caller collapses them, cv-025); p and CI from the
     stationary bootstrap of scripts/quant/validate.py on day sums
  4. same sign in both halves (split date fixed in the run file); positive without its best day; positive on up days and on down days (12-15)
  5. entry-price-only control: required when the caller says the entry differs from its comparison (hr-042); refused if missing
  6. context splits DESCRIBED beside, never counted (12-14)
  7. too clean (100% / 0% wins, zero spread): held as a bug (co-004)
Usage: scratch/.venv/bin/python -I -W ignore scripts/mining/screen_m3.py selftest   (synthetic only)"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import validate as QV  # noqa: E402

ALPHA = 0.05
STRESS_COST = 1.5            # stress cost multiple: reported, not gating (section 5.2)


def day_sums(T, col):
    return T.groupby('trade_date')[col].sum().sort_index()


def screen_cell(T, cost_usd, split_date, look_id, placebo_gross=None, up_days=None, net_col=None, needs_entry_control=False,
                entry_control_net=None, context=None):
    """T: one row per trade with trade_date, side, gross_usd (cost-free, the side actually traded). cost_usd: the live round-trip cost per trade.
    placebo_gross: array (seeds x trades) of the same-timing random-direction gross. up_days: set of dates the market closed up. Returns dict."""
    assert look_id, 'refused: no look id (log the look in its own call first, hr-023)'
    T = T.copy(); T['trade_date'] = pd.to_datetime(T.trade_date); why = []
    T['net_usd'] = T.gross_usd - cost_usd
    if net_col is not None:                                                  # a caller's own net must be gross - cost on BOTH sides
        bad = ~np.isclose(T[net_col].to_numpy(float), T.net_usd.to_numpy(float), atol=1e-6)
        if bad.any():
            sides = sorted(set(T.side[bad].astype(int)))
            return dict(ok=False, verdict='REFUSED', why=[f'cost error: the given net differs from gross - cost on {int(bad.sum())} trades (sides {sides})'])
    g = T.gross_usd.to_numpy(float); res = dict(n_trades=int(len(T)), n_days=int(T.trade_date.nunique()), mean_gross=float(g.mean()) if len(g) else None)
    # 1. before cost vs placebo
    if placebo_gross is None: why.append('no placebo (cv-029)'); res['placebo_p95'] = None
    else:
        pm = np.asarray(placebo_gross, float).mean(axis=1); res['placebo_p95'] = float(np.quantile(pm, 0.95))
        if not (g.mean() > 0 and g.mean() > res['placebo_p95']): why.append('before cost: not above zero and the placebo 95th percentile')
    # 2. after cost (live band) + stress
    res['mean_net'] = float(T.net_usd.mean()); res['mean_net_stress'] = float((T.gross_usd - STRESS_COST * cost_usd).mean())
    if res['mean_net'] <= 0: why.append('after cost: not above zero')
    # 3. the day unit
    D = day_sums(T, 'net_usd'); x = D.to_numpy(float)
    res['day_mean'] = float(x.mean()) if len(x) else None; res['p'] = QV.stationary_boot_p(x) if len(x) >= 10 else float('nan'); res['ci90'] = QV.block_ci(x) if len(x) >= 10 else None
    if not (res['p'] == res['p'] and res['p'] <= ALPHA): why.append(f"day-unit p {res['p']:.3f} > {ALPHA}" if res['p'] == res['p'] else 'fewer than 10 days')
    # 4. halves, best day, up / down days
    h1 = D.index < pd.Timestamp(split_date); res['halves'] = [float(x[h1].mean()) if h1.any() else None, float(x[~h1].mean()) if (~h1).any() else None]
    if not all(v is not None and v > 0 for v in res['halves']): why.append('not positive in both halves')
    res['without_best_day'] = float(np.delete(x, np.argmax(x)).mean()) if len(x) > 1 else None
    if not (res['without_best_day'] or 0) > 0: why.append('not positive without its best day')
    if up_days is not None:
        u = D.index.isin(pd.to_datetime(list(up_days))); res['up_down'] = [float(x[u].mean()) if u.any() else None, float(x[~u].mean()) if (~u).any() else None]
        if not all(v is not None and v > 0 for v in res['up_down']): why.append('not positive on both up and down days')
    else: why.append('no up / down day split given (12-15)')
    # 5. entry-price-only control (hr-042)
    if needs_entry_control:
        if entry_control_net is None: why.append('entry differs from its comparison but no entry-price-only control (hr-042)')
        else: res['vs_entry_control'] = float(T.net_usd.mean() - np.mean(entry_control_net))
    # 6. described splits
    res['context'] = {k: float(T.net_usd[np.asarray(m, bool)].mean()) for k, m in (context or {}).items() if np.asarray(m, bool).any()}
    # 7. too clean
    w = (T.net_usd > 0).mean() if len(T) else 0
    if len(T) and (w in (0.0, 1.0) or np.std(T.net_usd) == 0): why.append('too clean (all wins / all losses / no spread): held as a bug (co-004)')
    res.update(ok=not why, why=why, verdict='LEAD' if not why else 'NOT SHOWN', look_id=look_id)
    return res


def whole_scan(cells, look_id, reps=2000, block=5, seed=18):
    """cells: {name: Series of NET day sums indexed by trade_date}. The real best t vs the best t of the same grid with ONE sign per day block shared by every cell
    (keeps the cells' dependence on each other, the repo's day-block label idea, cv-007). Returns dict(ok, real_best, p95_shuffled, p)."""
    assert look_id, 'refused: no look id (hr-023)'
    days = sorted(set().union(*[set(s.index) for s in cells.values()])); M = pd.DataFrame({k: s.reindex(days) for k, s in cells.items()})
    def tstats(X):
        m = np.nanmean(X, axis=0); sd = np.nanstd(X, axis=0, ddof=1); n = np.sum(~np.isnan(X), axis=0)
        return m / np.where(sd > 0, sd, np.inf) * np.sqrt(n)
    X = M.to_numpy(float); real = tstats(X); rng = np.random.default_rng(seed); nb = int(np.ceil(len(days) / block)); best = np.empty(reps)
    for r in range(reps):
        s = np.repeat(rng.choice([-1.0, 1.0], nb), block)[:len(days)][:, None]; best[r] = np.nanmax(tstats(X * s))
    rb = float(np.nanmax(real)); p95 = float(np.quantile(best, 0.95))
    return dict(ok=rb > p95, real_best=rb, best_cell=str(M.columns[int(np.nanargmax(real))]), p95_shuffled=p95, p=float((1 + np.sum(best >= rb)) / (reps + 1)), cells=len(cells), look_id=look_id)


# ---------------------------------------------------------------- selftest (synthetic only; feeds scripts/mining/selftest.py planted_cost)
def _synth(rng, n_days=500, fires=2, edge=0.0, sd=80.0):
    d = pd.bdate_range('2018-01-01', periods=n_days); rows = []
    for day in d:
        for _ in range(rng.poisson(fires)):
            s = rng.choice([-1, 1]); rows.append((day, s, rng.normal(edge, sd)))
    return pd.DataFrame(rows, columns=['trade_date', 'side', 'gross_usd'])


def planted_cost_caught(seed=3):
    rng = np.random.default_rng(seed); T = _synth(rng, edge=10.0); cost = 3.0
    T['net_wrong'] = np.where(T.side > 0, T.gross_usd - cost, T.gross_usd)          # cost dropped on the short side
    r = screen_cell(T, cost, '2019-01-01', look_id=-1, net_col='net_wrong')
    T['net_right'] = T.gross_usd - cost; r2 = screen_cell(T, cost, '2019-01-01', look_id=-1, net_col='net_right', placebo_gross=np.zeros((20, len(T))))
    return bool(r['verdict'] == 'REFUSED' and r2['verdict'] != 'REFUSED')


def selftest():
    ok = True; chk = lambda c, m: print(('ok   ' if c else 'FAIL ') + m) or c
    rng = np.random.default_rng(11); split = '2019-01-01'
    try: screen_cell(_synth(rng), 3.0, split, look_id=None); ok &= chk(False, 'no look id is refused')
    except AssertionError: ok &= chk(True, 'no look id is refused')
    up = set(pd.bdate_range('2018-01-01', periods=500)[::2])
    passes = 0
    for i in range(60):
        T = _synth(np.random.default_rng(100 + i)); pl = np.random.default_rng(200 + i).normal(0, 80, (50, len(T)))
        passes += screen_cell(T, 3.0, split, -1, placebo_gross=pl, up_days=up)['ok']
    ok &= chk(passes <= 6, f'pure noise: {passes} of 60 cells pass (alpha 0.05 one-sided + the other gates; allowed <= 6)')
    found = 0
    for i in range(20):
        T = _synth(np.random.default_rng(300 + i), edge=15.0); pl = np.random.default_rng(400 + i).normal(0, 80, (50, len(T)))
        found += screen_cell(T, 3.0, split, -1, placebo_gross=pl, up_days=up)['ok']
    ok &= chk(found >= 16, f'planted edge at the generator MDE ($15 a trade, sd 80, ~1,000 trades): found {found} of 20 (need >= 16)')
    ok &= chk(planted_cost_caught(), 'planted cost error (cost dropped on shorts) is refused; a correct net passes the check')
    T = _synth(rng); T['gross_usd'] = 50.0; ok &= chk('too clean' in ' '.join(screen_cell(T, 3.0, split, -1, placebo_gross=np.zeros((5, len(T))), up_days=up)['why']), 'too-clean result held')
    r = screen_cell(_synth(rng, edge=40.0), 3.0, split, -1, placebo_gross=np.zeros((5, 1)), up_days=up, needs_entry_control=True)
    ok &= chk(any('hr-042' in w for w in r['why']), 'missing entry-price-only control refused')
    cells = {f'c{i}': day_sums(_synth(np.random.default_rng(500 + i)).assign(net_usd=lambda d: d.gross_usd), 'net_usd') for i in range(8)}
    ws = whole_scan(cells, -1, reps=400); ok &= chk(not ws['ok'], f"whole scan on 8 noise cells: real best t {ws['real_best']:.2f} vs shuffled p95 {ws['p95_shuffled']:.2f} -> no candidate")
    cells['c0'] = day_sums(_synth(np.random.default_rng(600), edge=40.0).assign(net_usd=lambda d: d.gross_usd), 'net_usd')
    ws = whole_scan(cells, -1, reps=400); ok &= chk(ws['ok'] and ws['best_cell'] == 'c0', f"whole scan with one planted cell: best {ws['best_cell']} t {ws['real_best']:.2f} > p95 {ws['p95_shuffled']:.2f}")
    print('SELFTEST', 'PASS' if ok else 'FAIL'); return ok


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'selftest': sys.exit(0 if selftest() else 1)
    sys.exit(__doc__)
