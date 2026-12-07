"""Register row 374 (DESCRIBE ONLY; the user 2026-12-07: "do single prints tend to happen overnight and get the defended during the day, or do they tend to
happen right at open and get defended somewhere else?"). For every strip of row 369 (same list, imported), what happens to it for the rest of its trade date:
  NEVER CAME BACK  price never trades back to the strip's edge;
  CAME BACK, HELD  price trades back to the edge but never through the whole strip (its far side);
  FILLED           price trades through the whole strip.
By when the strip formed (overnight = the fast half-hour before 09:30; the open = 09:30 to 10:59; later). For overnight strips, the same inside the cash
session alone (09:30 to 15:59). Yardstick: the same count on random walks with no memory. NO counted test, no verdict word, no trade (look logged with 0 tests,
family single_print_20261207). Plan: docs/SINGLE_PRINT_PREREG_20261207.md section 14. Stages: selftest | walks [n] | run"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import single_print as SP  # noqa: E402

ER, TV, FB, L, M = SP.ER, SP.TV, SP.FB, SP.L, SP.M
OUT = os.path.join(SP.OUT, 'fate')
WHEN = {0: 'overnight (before 09:30)', 1: 'the open (09:30-10:59)', 2: 'later in the day'}


def fate(m, FL, known_m, edge, far):
    """Pure. m = minutes of one trade date in time order; FL = each bar's low in the strip's own frame (the strip is BELOW price: edge its top, far its bottom).
    From the first bar at or after known_m. Returns dict(all = 0 never came back / 1 came back, held / 2 filled; first_touch_m; cash = the same code inside
    09:30-15:59 for bars after the strip is known (None when no such bar); touched_before_cash)."""
    k = int(np.searchsorted(m, known_m)); code = lambda x: None if not len(x) else (2 if x.min() <= far else 1 if x.min() <= edge else 0)
    a = FL[k:]; t = np.flatnonzero(a <= edge); c = (m[k:] >= FB.C0) & (m[k:] <= FB.C1); pre = a[m[k:] < FB.C0]
    return dict(all=code(a), first_touch_m=(int(m[k + t[0]]) if len(t) else None), cash=code(a[c]), touched_before_cash=bool(len(pre) and pre.min() <= edge))


def table(B, S):
    m_all = SP.rel_min(B.et.to_numpy()); td = pd.to_datetime(B.trade_date).to_numpy(); hi, lo = B.high.to_numpy(), B.low.to_numpy(); first = pd.Series(np.arange(len(td)), index=td).groupby(level=0).agg(['first', 'last']); rows = []
    for r in S.itertuples():
        a, b = int(first.loc[pd.Timestamp(r.trade_date), 'first']), int(first.loc[pd.Timestamp(r.trade_date), 'last']) + 1; f = int(r.strip_f); FL = lo[a:b] if f == 1 else -hi[a:b]
        d = fate(m_all[a:b], FL, r.known_m, r.edge, r.edge - r.height_adr * r.adr); d.update(p=int(r.p), when=0 if r.p < 31 else 1 if r.p <= 33 else 2, side=f, height_adr=float(r.height_adr)); rows.append(d)
    return pd.DataFrame(rows)


def describe(X):
    X = X.assign(**{'all': pd.to_numeric(X['all']), 'cash': pd.to_numeric(X['cash']), 'first_touch_m': pd.to_numeric(X['first_touch_m'])})
    sh = lambda g, col: {n: round(100 * float((g[col] == c).mean()), 1) for c, n in ((0, 'never came back'), (1, 'came back, held'), (2, 'filled'))} | dict(n=int(len(g)))
    res = {'all strips, rest of the trade date': sh(X.dropna(subset=['all']), 'all')}
    for w, name in WHEN.items():
        res[name] = sh(X[(X.when == w)].dropna(subset=['all']), 'all')
    O = X[(X.when == 0) & X.cash.notna()]; res['overnight strips: already traded back to before 09:30, in 100'] = round(100 * float(O.touched_before_cash.mean()), 1)
    res['overnight strips, inside the cash session'] = sh(O, 'cash'); res['overnight strips still untouched at 09:30, inside the cash session'] = sh(O[~O.touched_before_cash], 'cash')
    T = X[(X['all'] > 0) & X.first_touch_m.notna()]; res['when price first came back (of strips that were traded back to)'] = {WHEN[w]: {'in Globex': round(100 * float(((g.first_touch_m < FB.C0) | (g.first_touch_m > FB.C1)).mean()), 1), 'in cash hours': round(100 * float(((g.first_touch_m >= FB.C0) & (g.first_touch_m <= FB.C1)).mean()), 1), 'n': int(len(g))} for w, g in T.groupby('when')}
    res['by side (rest of the trade date)'] = {('left by a pop (zone below price)' if s == 1 else 'left by a drop (zone above price)'): sh(g.dropna(subset=['all']), 'all') for s, g in X.groupby('side')}
    return res


def show(res):
    for k, v in res.items():
        print(k + ':', json.dumps(v))


def walks(n=20):
    Xs = []
    for seed in range(900, 900 + n):
        B = M._fine(seed).reset_index(drop=True); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); S = SP.find_all(B, T, check=False)[0]; Xs.append(table(B, S))
    res = describe(pd.concat(Xs, ignore_index=True)); os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'walks.json'), 'w'), indent=1); print('WALKS', n); show(res)


def run():
    os.makedirs(OUT, exist_ok=True); lk = os.path.join(OUT, 'look.txt'); assert not os.path.exists(os.path.join(OUT, 'result.json')), 'the look is spent'; assert os.path.exists(os.path.join(OUT, 'walks.json')), 'run the walks first'
    B, T = SP._load(); S = pd.read_parquet(os.path.join(SP.OUT, 'strips.parquet')); assert pd.to_datetime(S.trade_date).max() <= pd.Timestamp(TV.HI)
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family='single_print_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=0,
                           label='row 374 (describe only): what happens to a same-day single-print strip for the rest of its trade date (never came back, came back and held, filled), by when it formed, against random walks',
                           script='scripts/edge_plan/single_print_fate.py', prereg='docs/SINGLE_PRINT_PREREG_20261207.md', claimSlug='single_print_fate_20261207', ref='register row 374'))
    assert look is not None, 'the look was not logged: nothing is read'; open(lk, 'w').write(str(look)); print('look', look, flush=True)
    X = table(B, S); X.to_parquet(os.path.join(OUT, 'fate.parquet')); res = describe(X); res['look'] = int(look); json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); show({k: v for k, v in res.items() if k != 'look'})
    chk = bad = 0                                                                  # second method on a seeded sample: plain DataFrame windows
    m_all = SP.rel_min(B.et.to_numpy()); F = pd.DataFrame(dict(td=pd.to_datetime(B.trade_date), m=m_all, h=B.high, l=B.low))
    for i in np.random.default_rng(374).choice(len(S), size=200, replace=False):
        r = S.iloc[int(i)]; D = F[(F.td == pd.Timestamp(r.trade_date)) & (F.m >= r.known_m)]; far = r.edge - r.height_adr * r.adr; x = D.l.min() if r.strip_f == 1 else -D.h.max()
        chk += 1; bad += int((2 if x <= far else 1 if x <= r.edge else 0) != X['all'].iloc[int(i)])
    print('second method: strips rebuilt', chk, 'mismatches', bad); assert bad == 0


def selftest():
    m = np.arange(-360, 1020); FL = np.full(len(m), 150.); f = lambda fl: fate(m, fl, 300, 140., 110.)                                           # known 05:00; strip 110..140 below price
    r = f(FL); assert r['all'] == 0 and r['cash'] == 0 and r['first_touch_m'] is None and r['touched_before_cash'] is False                       # 1 never came back
    a = FL.copy(); a[m == 400] = 139; r = f(a); assert r['all'] == 1 and r['cash'] == 0 and r['first_touch_m'] == 400 and r['touched_before_cash'] is True   # 2 a touch at 06:40, before the cash session; held
    b = FL.copy(); b[m == 700] = 105; r = f(b); assert r['all'] == 2 and r['cash'] == 2 and r['first_touch_m'] == 700 and r['touched_before_cash'] is False  # 3 filled at 11:40 in cash hours
    c = FL.copy(); c[m == 299] = 100; c[m == 980] = 140; r = f(c); assert r['all'] == 1 and r['cash'] == 0 and r['first_touch_m'] == 980          # 4 a low before it is known does not count; a touch at 16:20 is after the cash session; the edge itself counts as a touch
    assert fate(m[:500], FL[:500], 900, 140., 110.)['all'] is None                                                                                 # 5 no bar after it is known: not judged
    print('selftest: 5 cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    {'selftest': selftest, 'walks': lambda: walks(int(sys.argv[2]) if len(sys.argv) > 2 else 20), 'run': run}[st]()
