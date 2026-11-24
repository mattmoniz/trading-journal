"""Lookahead tests for scripts/poc_escape/depth_signals.py (prereg docs/POC_ESCAPE_DEPTH_PREREG_20261124.md step 1). Signals compared clean vs poisoned; no outcome computed.
Run alone before --run: scratch/.venv/bin/python scripts/poc_escape/test_depth_signals.py"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import signals as B, depth_signals as D

fails = 0
def ok(name, cond, extra=''):
    global fails; print(('PASS' if cond else 'FAIL'), name, extra); fails += 0 if cond else 1

bars = B.load(D.LOAD_FROM, '2026-09-30'); dep, okd = D.load_depth(); rg = np.random.default_rng(11)
def make(bdf, ddf):
    s = B.build_sessions(bdf); D.attach(s, ddf, okd); D.compute(s); return s
def pois_bars(df, mask):
    df = df.copy(); n = int(mask.sum())
    for f in ['o', 'h', 'l', 'c', 'poc', 'vah', 'val']: df.loc[mask, f] = df.loc[mask, f] * (0.97 + 0.06 * rg.random(n))
    for f in ['v', 'av', 'bv']: df.loc[mask, f] = (df.loc[mask, f] * (0.1 + 5 * rg.random(n))).round()
    return df
def pois_dep(d, mask):
    d = d.copy(); n = int(mask.sum())
    for f in ['bid10', 'ask10', 'bid10_tw', 'ask10_tw']: d.loc[mask, f] = (d.loc[mask, f] * (0.1 + 5 * rg.random(n))).round()
    return d
key = lambda sg: [(g['score'], g['arm'], g['h'], g['key'], g['t'], g['side']) for g in sg]
clean = make(bars, dep); uns = B.unsafe_keys(clean)
def sigs(sess, frm, to, keep=lambda g: True):
    return [k for sc in D.SCORES for (a, h) in D.WINDOWS for k in key([g for g in D.detect(sess, sc, a, h, uns, frm=frm, to=to)[0] if keep(g)])]

# 1) future poison (bars AND depth) from 2026-09-01: signals in sessions keyed <= 2026-08-28 unchanged
pz = make(pois_bars(bars, bars.bar.str.slice(0, 10) >= '2026-09-01'), pois_dep(dep, dep.index.str.slice(0, 10) >= '2026-09-01'))
a, b = sigs(clean, '2026-06-15', '2026-08-28'), sigs(pz, '2026-06-15', '2026-08-28')
ok('future poison (bars + depth): signals unchanged', a == b, f'({len(a)})'); ok('not vacuous', len(a) >= 30, f'({len(a)})')

# 2) same-session poison: on ONE session at a time, RTH bars and depth at bar index >= 40 poisoned; that session's RTH signals with t <= 38 unchanged.
#    (Poisoning ALL sessions would also move earlier sessions' reference values, which legitimately feed later dates; that is not lookahead.)
mb = bars.bar.str.slice(11, 13).astype(int) * 60 + bars.bar.str.slice(14, 16).astype(int)
md = dep.index.str.slice(11, 13).astype(int) * 60 + dep.index.str.slice(14, 16).astype(int)
tot2, same = 0, True
for d in ['2026-07-29', '2026-08-12', '2026-08-26', '2026-09-09', '2026-09-23']:
    pz2 = make(pois_bars(bars, (bars.bar.str.slice(0, 10) == d) & (mb >= 570 + 200) & (mb < 960)), pois_dep(dep, (dep.index.str.slice(0, 10) == d) & (md >= 570 + 200) & (md < 960)))
    keep = lambda g: g['arm'] == 'RTH' and g['t'] <= 38
    a, b = sigs(clean, d, d, keep), sigs(pz2, d, d, keep); tot2 += len(a); same = same and a == b
ok('same-session poison on 5 dates (bars + depth, t>=40): RTH t<=38 unchanged', same, f'({tot2})')

# 3) later sessions removed: the first RTH date after 2026-08-10 that has signals; its signals identical with every later bar and depth row dropped
dd = sorted({g['key'] for sc in D.SCORES for g in D.detect(clean, sc, 'RTH', 3, uns, frm='2026-08-10', to='2026-09-30')[0]})[0]
cut = make(bars[bars.bar.str.slice(0, 10) <= dd], dep[dep.index.str.slice(0, 10) <= dd])
a, b = sigs(clean, dd, dd, lambda g: g['arm'] == 'RTH'), sigs(cut, dd, dd, lambda g: g['arm'] == 'RTH')
ok(f'later sessions removed: {dd} RTH identical', a == b and len(a) > 0, f'({len(a)})')

# 4) de-overlap per horizon, and side agrees with the sign of C - POC
for (a_, h) in D.WINDOWS:
    sg = D.detect(clean, 'S', a_, h, uns)[0]
    bad = sum(1 for x, y in zip(sg, sg[1:]) if x['key'] == y['key'] and y['t'] - x['t'] < h)
    sgn = all(np.sign(clean[a_][g['si']]['c'][g['t']] - clean[a_][g['si']]['poc'][g['t']]) == g['side'] for g in sg)
    ok(f'S {a_} h{h}: de-overlap and side == sign(C - POC)', bad == 0 and sgn, f'({len(sg)})')
print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
