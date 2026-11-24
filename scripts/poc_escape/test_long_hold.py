"""Lookahead tests for scripts/poc_escape/long_hold.py (prereg docs/POC_ESCAPE_LONG_HOLD_PREREG_20261124.md section 8 step 2). Signals only (mins=None): no outcome is computed.
Run alone before --check / --run: scratch/.venv/bin/python scripts/poc_escape/test_long_hold.py"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import long_hold as LH

fails = 0
def ok(name, cond, extra=''):
    global fails; print(('PASS' if cond else 'FAIL'), name, extra); fails += 0 if cond else 1

rg = np.random.default_rng(3)
def poison(df, mask):
    df = df.copy(); n = int(mask.sum())
    for f in ['o', 'h', 'l', 'c', 'poc', 'vah', 'val']: df.loc[mask, f] = df.loc[mask, f] * (0.97 + 0.06 * rg.random(n))
    return df
def sigs(df, N, frm, to, keep=lambda g: True):
    S = LH.sessions(df, N); LH.prepare(S); u = LH.unsafe(S); out = []
    for (arm, n, hold) in LH.CELLS:
        if n != N: continue
        for sc in ['E', 'E1']:
            out += [(sc, arm, hold, g['key'], g['t'], g['side']) for g in LH.detect(S, sc, arm, N, hold, frm, to, u, None)[0] if keep(g)]
    return out

for N in [15, 60]:
    df = LH.load_bars(N, '2023-03-07', '2023-12-31')
    # 1) future poison from 2023-09-01: signals in sessions keyed <= 2023-08-30 unchanged
    a = sigs(df, N, '2023-04-10', '2023-08-30'); b = sigs(poison(df, df.bar.str.slice(0, 10) >= '2023-09-01'), N, '2023-04-10', '2023-08-30')
    ok(f'{N}m future poison: signals unchanged', a == b and len(a) > 20, f'({len(a)})')
    # 2) same-session poison on single dates: RTH bars starting >= 12:30 poisoned; that date's RTH signals on bars closing <= 12:30 unchanged
    m = pd.to_datetime(df.bar); mm = m.dt.hour * 60 + m.dt.minute; same, tot = True, 0
    for d in ['2023-06-14', '2023-07-19', '2023-08-16', '2023-10-11', '2023-11-15']:
        keep = lambda g: g['arm'] == 'RTH' and g['t'] * N + N <= 180
        a = sigs(df, N, d, d, keep); b = sigs(poison(df, (df.bar.str.slice(0, 10) == d) & (mm >= 750) & (mm < 960)), N, d, d, keep)
        same = same and a == b; tot += len(a)
    ok(f'{N}m same-session poison (5 dates): early RTH signals unchanged', same, f'({tot})')
    # 3) later sessions removed: first date >= 2023-08-01 with RTH signals
    allk = sigs(df, N, '2023-08-01', '2023-12-31', lambda g: g['arm'] == 'RTH'); d0 = sorted({x[3] for x in allk})[0]
    a = sigs(df, N, d0, d0, lambda g: g['arm'] == 'RTH'); b = sigs(df[df.bar.str.slice(0, 10) <= d0], N, d0, d0, lambda g: g['arm'] == 'RTH')
    ok(f'{N}m later sessions removed ({d0})', a == b and len(a) > 0, f'({len(a)})')

# 4) entry / exit helpers: entry is at or after the signal close, exit ends by entry + hold
mins = LH.Minutes('2023-06-14', '2023-06-15')
et, eo = mins.entry(pd.Timestamp('2023-06-14 10:30'))
x = mins.exit(et, 60)
ok('entry at or after the close, within 5 minutes', et is not None and np.datetime64('2023-06-14T10:30') <= et <= np.datetime64('2023-06-14T10:35'))
i = np.searchsorted(mins.t, et + np.timedelta64(60, 'm') - np.timedelta64(1, 'm'), side='right') - 1
ok('exit = close of the last minute starting before entry + hold', x == mins.c[i] and mins.t[i] < et + np.timedelta64(60, 'm'))
print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
