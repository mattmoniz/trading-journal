"""Lookahead tests for scripts/poc_escape/signals.py (prereg docs/POC_ESCAPE_RATIO_PREREG_20261124.md step 2). Signals are only COMPARED clean vs poisoned; no outcome is computed.
Run alone, before --run: scratch/.venv/bin/python scripts/poc_escape/test_signals.py"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import signals as S

fails = 0
def ok(name, cond, extra=''):
    global fails; print(('PASS' if cond else 'FAIL'), name, extra); fails += 0 if cond else 1

df = S.load('2023-03-07', '2023-08-15')
clean = S.build_sessions(df); uns = S.unsafe_keys(clean)
rg = np.random.default_rng(7)
def poison(d, mask):
    d = d.copy(); n = int(mask.sum())
    for f in ['o', 'h', 'l', 'c', 'poc', 'vah', 'val']: d.loc[mask, f] = d.loc[mask, f] * (0.9 + 0.2 * rg.random(n))
    for f in ['v', 'av', 'bv']: d.loc[mask, f] = (d.loc[mask, f] * (0.1 + 5 * rg.random(n))).round()
    return d
key = lambda sg: [(g['score'], g['arm'], g['key'], g['t'], g['side']) for g in sg]

# 1) poison every bar from 2023-07-03 on; signals in sessions keyed up to 2023-06-29 must not change
pz = S.build_sessions(poison(df, df.bar.str.slice(0, 10) >= '2023-07-03'))
tot = 0
for sc in S.SCORES:
    for arm in ['RTH', 'GLX']:
        a = key(S.detect(clean, sc, arm, frm='2023-04-10', to='2023-06-29', unsafe=uns)[0]); b = key(S.detect(pz, sc, arm, frm='2023-04-10', to='2023-06-29', unsafe=uns)[0])
        tot += len(a); ok(f'future poison: {sc} {arm} unchanged', a == b, f'({len(a)})')
ok('not vacuous', tot > 100, f'({tot})')

# 2) same-session poison: RTH bars at index >= 40 (12:50 on) poisoned; RTH signals with t <= 39 - 1 unchanged
m = df.bar.str.slice(11, 13).astype(int) * 60 + df.bar.str.slice(14, 16).astype(int)
pz2 = S.build_sessions(poison(df, (m >= 570 + 40 * 5) & (m < 960)))
for sc in S.SCORES:
    a = [k for k in key(S.detect(clean, sc, 'RTH', unsafe=uns)[0]) if k[3] <= 38]; b = [k for k in key(S.detect(pz2, sc, 'RTH', unsafe=uns)[0]) if k[3] <= 38]
    ok(f'same-session poison: {sc} RTH t<=38 unchanged', a == b, f'({len(a)})')

# 3) all sessions after 2023-05-15 removed: that day's signals identical
cut = S.build_sessions(df[df.bar.str.slice(0, 10) <= '2023-05-15'])
for sc in S.SCORES:
    a = key(S.detect(clean, sc, 'RTH', frm='2023-05-15', to='2023-05-15', unsafe=uns)[0]); b = key(S.detect(cut, sc, 'RTH', frm='2023-05-15', to='2023-05-15', unsafe=uns)[0])
    ok(f'later sessions removed: {sc} RTH 2023-05-15 identical', a == b, f'({len(a)})')

# 4) de-overlap and EMA seed
for sc in ['V']:
    for arm in ['RTH', 'GLX']:
        sg = S.detect(clean, sc, arm, unsafe=uns)[0]
        bad = sum(1 for x, y in zip(sg, sg[1:]) if x['key'] == y['key'] and y['t'] - x['t'] < S.H)
        ok(f'de-overlap {sc} {arm}', bad == 0, f'({len(sg)})')
e = S.ema(np.array([1, 2, 3, 4, 5, 6.0]), 5)
ok('EMA5 seeded at SMA of first 5 then EMA', np.isnan(e[3]) and e[4] == 3.0 and abs(e[5] - (6 * (2 / 6) + 3 * (4 / 6))) < 1e-12)
ok('cost 2.0 points', S.COST == 2.0)
print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
