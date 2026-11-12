"""Prereg amendment A46 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md: the pasted 'MNQ/NQ 500V Stop Sweep' spec, Stage 1 (unconditional baseline) and Stage 2 (single-factor
terciles, first half vs second half), on explore 500V bars (trade dates <= 2025-05-16). Swing registry, Step A/B/C order, single-use consumption, outer wall, 1-bar / 2-bar reclaim FSM,
entry / stop / R targets / 20-bar time stop / same-bar stop-first exactly as written. All prices in integer ticks. 2 counted tests (RTH, Globex at 2R), Holm 0.10.
Stages: test | count (signals only, no outcome) | run (logs one look first).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/stop_sweep_500v.py <stage>"""
import os, sys, glob, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
L, D_MIN, B_RECLAIM, B_STOP, S_ENTRY, S_EXIT, MAX_AGE, TIME_STOP = 10, 1, 1, 2, 1, 1, 1000, 20
COMM_TICKS = 4                       # 2 dollars a round trip = 1 point = 4 ticks (server/config/instruments.js, hr-005)
RTH_START, RTH_FLAT, GBX_FLAT = 55800.0, 79080.0, 55790.0   # en clock (s since 18:00): 09:30, 15:58, 09:29:50
R_ARMS = (1.0, 1.5, 2.0, 3.0); LAST = '2025-05-16'; SEED = 20261112; DRAWS = 10000; OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')
tk = lambda x: int(round(float(x) / 0.25))


class Engine:
    """The spec's Sections 2-3 on a stream of closed bars (ticks). step(bar) returns a list of signal dicts at this bar's close. Never reads a later bar."""
    def __init__(self):
        self.H, self.Lo, self.O, self.C, self.ST, self.EN, self.DL = [], [], [], [], [], [], []
        self.highs, self.lows = [], []; self.ps = None; self.pl = None; self.nid = 0
    def reset_pending(self): self.ps = None; self.pl = None
    def _base(self, b):
        r = [max(1, self.H[k] - self.Lo[k]) for k in range(b - 20, b)]; d = [max(1e-3, self.EN[k] - self.ST[k]) for k in range(b - 20, b)]
        return max(1.0, float(np.median(r))), max(0.1, float(np.median(d)))
    def _feat(self, side, b, i, ref, ext, nlev, oldest):
        rmed, dmed = self._base(b); W = range(b, i + 1); hw, lw = max(self.H[k] for k in W), min(self.Lo[k] for k in W)
        exc = (ext - ref) if side == -1 else (ref - ext)
        roc = ((self.C[b - 1] - self.O[b - 5]) if side == -1 else (self.O[b - 5] - self.C[b - 1])) / (5 * rmed)
        clv = ((hw - self.C[i]) if side == -1 else (self.C[i] - lw)) / max(1, hw - lw)
        dproxy = sum(self.DL[k] for k in W) * (1 if side == -1 else -1)          # breakout-side aggression in the window (buyers above a high / sellers below a low)
        return dict(excursion_ticks=exc, excursion_norm=exc / rmed, pace_ratio=max(1e-3, self.EN[b] - self.ST[b]) / dmed, approach_roc_norm=roc, clv=clv,
                    level_age_bars=b - oldest, num_levels_swept=nlev, sweep_bars=i - b + 1, delta_proxy=dproxy)
    def step(self, h, l, o, c, st, en, delta):
        self.H.append(h); self.Lo.append(l); self.O.append(o); self.C.append(c); self.ST.append(st); self.EN.append(en); self.DL.append(delta); i = len(self.H) - 1; sig = []
        if i < 2 * L + 20: self._confirm(i); return sig
        self.highs = [x for x in self.highs if i - x[1] <= MAX_AGE]; self.lows = [x for x in self.lows if i - x[1] <= MAX_AGE]   # (price, pivot_idx)
        for side in (-1, 1):                                          # -1 = short sweep of highs, +1 = long sweep of lows
            act = self.highs if side == -1 else self.lows
            touched = [x for x in act if (h >= x[0] if side == -1 else l <= x[0])]
            breached = [x for x in touched if (h >= x[0] + D_MIN if side == -1 else l <= x[0] - D_MIN)]
            keep = [x for x in act if x not in touched]
            if side == -1: self.highs = keep
            else: self.lows = keep
            pend = self.ps if side == -1 else self.pl
            if pend is not None:
                pend['ext'] = max(pend['ext'], h) if side == -1 else min(pend['ext'], l)
                if breached:
                    outer = max(x[0] for x in breached) if side == -1 else min(x[0] for x in breached)
                    if (outer > pend['ref']) if side == -1 else (outer < pend['ref']):
                        pend['ref'] = outer; pend['nlev'] += len(breached); pend['oldest'] = min(pend['oldest'], min(x[1] for x in breached))
                if (c <= pend['ref'] - B_RECLAIM) if side == -1 else (c >= pend['ref'] + B_RECLAIM):
                    sig.append(dict(side=side, i=i, ref=pend['ref'], ext=pend['ext'], **self._feat(side, pend['b'], i, pend['ref'], pend['ext'], pend['nlev'], pend['oldest'])))
                if side == -1: self.ps = None
                else: self.pl = None
            elif breached:
                ref = max(x[0] for x in breached) if side == -1 else min(x[0] for x in breached); ext = h if side == -1 else l; oldest = min(x[1] for x in breached)
                if (c <= ref - B_RECLAIM) if side == -1 else (c >= ref + B_RECLAIM):
                    sig.append(dict(side=side, i=i, ref=ref, ext=ext, **self._feat(side, i, i, ref, ext, len(breached), oldest)))
                else:
                    p = dict(b=i, ref=ref, ext=ext, nlev=len(breached), oldest=oldest)
                    if side == -1: self.ps = p
                    else: self.pl = p
        self._confirm(i); return sig
    def _confirm(self, i):
        p = i - L
        if p - L < 0: return
        hp, lp = self.H[p], self.Lo[p]
        if all(hp > self.H[k] for k in range(p - L, p)) and all(hp > self.H[k] for k in range(p + 1, i + 1)): self.highs.append((hp, p))
        if all(lp < self.Lo[k] for k in range(p - L, p)) and all(lp < self.Lo[k] for k in range(p + 1, i + 1)): self.lows.append((lp, p))


def simulate(side, entry_close, ext, H, Lo, C, EN, i, flat):
    """Spec 5.1-5.2 in ticks. Returns {arm: net ticks} and the risk. Entry at the close of bar i (signal), evaluated from i + 1."""
    d = side; entry = entry_close + d * S_ENTRY; stop = ext - B_STOP if d == 1 else ext + B_STOP; risk = (entry - stop) * d
    out = {}
    for R in R_ARMS:
        tgt = entry + d * R * risk; res = None; last = i
        for m in range(i + 1, min(i + TIME_STOP, len(H) - 1) + 1):
            if EN[m] > flat: break
            last = m; hit_s = (Lo[m] <= stop) if d == 1 else (H[m] >= stop); hit_t = (H[m] >= tgt) if d == 1 else (Lo[m] <= tgt)
            if hit_s: res = (stop - entry) * d - S_EXIT; break           # same-bar ambiguity: stop first
            if hit_t: res = R * risk; break
        if res is None: res = (C[last] - entry) * d - S_EXIT              # time stop / flatten at the last bar's close
        out[R] = res - COMM_TICKS
    return out, risk

def run_tests():
    import random
    rnd = random.Random(7); bars = []; p = 20000
    for k in range(400):
        o = p; c = o + rnd.randint(-12, 12); h = max(o, c) + rnd.randint(0, 6); l = min(o, c) - rnd.randint(0, 6); bars.append((h, l, o, c, k * 30.0, k * 30.0 + 25, rnd.randint(-50, 50))); p = c
    full = Engine(); s_full = [s for b in bars for s in full.step(*b)]
    for cut in (150, 260, 399):                                       # zero-lookahead: truncating the data at bar i gives identical signals up to i
        e = Engine(); s_cut = [s for b in bars[:cut + 1] for s in e.step(*b)]
        assert [(s['i'], s['side'], s['ref']) for s in s_cut] == [(s['i'], s['side'], s['ref']) for s in s_full if s['i'] <= cut]
    e = Engine(); flat = [(100, 96, 98, 98, k * 10.0, k * 10.0 + 5, 0) for k in range(60)]   # 2-bar rollover: a swing high at 110, breach bar closes above, next bar closes back below
    flat[45] = (110, 96, 98, 98, 450.0, 455.0, 0)
    for b in flat[:58]: e.step(*b)
    assert any(x[0] == 110 for x in e.highs), 'swing high 110 confirmed after L bars'
    s1 = e.step(114, 105, 106, 112, 580.0, 585.0, 40); assert s1 == [] and e.ps is not None and e.ps['ref'] == 110
    s2 = e.step(113, 104, 112, 108, 590.0, 595.0, -30); assert len(s2) == 1 and s2[0]['side'] == -1 and s2[0]['sweep_bars'] == 2 and s2[0]['ext'] == 114 and s2[0]['delta_proxy'] == 10
    assert not any(x[0] == 110 for x in e.highs), 'single use: the level is consumed'
    assert e.step(115, 104, 108, 108, 600.0, 605.0, 0) == [], 'the consumed level never fires again'
    H = [0, 112, 112]; Lo = [0, 90, 90]; C = [100, 100, 100]; EN = [0, 1, 2]
    o, risk = simulate(-1, 100, 110, H, Lo, C, EN, 0, 10); assert risk == 13 and o[1.0] == -13 - S_EXIT - COMM_TICKS, (o, risk)   # stop and target in one bar: stop first
    side = -1; risk = 13; po, pr = simulate(-side, 100, 100 + side * (risk - S_ENTRY - B_STOP), [0, 101], [0, 99], [100, 100], [0, 1], 0, 10); assert pr == risk, pr   # placebo keeps the same risk
    print('unit tests: all pass')

def sessions():
    import features as Fm
    files = sorted(p for p in glob.glob(os.path.join(Fm.BARS, '*.bars.tsv')) if os.path.basename(p)[:10] <= LAST)
    for p in files:
        S = Fm.load_full(p)
        if S is not None: yield S

def collect(with_outcome):
    E = Engine(); rows = []
    for S in sessions():
        E.reset_pending(); start = len(E.H); n = len(S['c'])
        H = [tk(x) for x in S['h']]; Lo = [tk(x) for x in S['l']]; O = [tk(x) for x in S['o']]; C = [tk(x) for x in S['c']]; EN = [float(x) for x in S['en']]
        for k in range(n):
            for s in E.step(H[k], Lo[k], O[k], C[k], float(S['st'][k]), EN[k], int(S['ask'][k] - S['bid'][k])):
                en = EN[k]; sess = 'RTH' if RTH_START <= en < RTH_FLAT else ('GBX' if en < GBX_FLAT else None)
                if sess is None: continue
                r = dict(date=S['date'], session=sess, k=k, **{x: s[x] for x in s if x not in ('i',)})
                if with_outcome:
                    o, risk = simulate(s['side'], C[k], s['ext'], H, Lo, C, EN, k, RTH_FLAT if sess == 'RTH' else GBX_FLAT)
                    po, _ = simulate(-s['side'], C[k], C[k] + s['side'] * (risk - S_ENTRY - B_STOP), H, Lo, C, EN, k, RTH_FLAT if sess == 'RTH' else GBX_FLAT)   # placebo: WITH the breakout, same entry and stop distance
                    r.update(risk=risk, **{f'net_{R}': o[R] / 4.0 for R in R_ARMS}, **{f'plc_{R}': po[R] / 4.0 for R in R_ARMS})
                rows.append(r)
    return pd.DataFrame(rows)

def boot(dates, v, draws=DRAWS, seed=SEED):
    ud = np.array(sorted(set(dates))); k = np.searchsorted(ud, dates); s = np.bincount(k, weights=v, minlength=len(ud)); n = np.bincount(k, minlength=len(ud)).astype(float)
    pick = np.random.default_rng(seed).integers(0, len(ud), (draws, len(ud))); return s[pick].sum(1) / n[pick].sum(1)

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    D = collect(st == 'run')
    for s in ('RTH', 'GBX'):
        X = D[D.session == s]; print(f'{s}: signals {len(X)} on {X.date.nunique()} days | 1-bar {int((X.sweep_bars == 1).sum())}, 2-bar {int((X.sweep_bars == 2).sum())} | short {int((X.side == -1).sum())}, long {int((X.side == 1).sum())}')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'stop_sweep_500v_20261112', dataWindow: '2023-04..2025-05-16 explore', kind: 'EXPLORE', tests: 2, label: 'A46 500V swing stop-sweep spec, Stage 1 + 2 (T36a RTH, T36b Globex at 2R)', script: 'scripts/fable_review_20261112/stop_sweep_500v.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A46', claimSlug: 'fable_stop_sweep_500v_20261112', ref: 'stop_sweep_500v_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D.to_csv(os.path.join(OUT, 'stop_sweep_500v_events.csv'), index=False); ps = []
    print('\nSTAGE 1 (points per trade, net of 1 tick entry + 1 tick exit slippage and 2 dollars commission; gross adds 1 point back):')
    for s in ('RTH', 'GBX'):
        X = D[D.session == s]
        for lab, Y in (('all', X), ('1-bar', X[X.sweep_bars == 1]), ('2-bar', X[X.sweep_bars == 2])):
            if not len(Y): continue
            line = ', '.join(f"{R}R win {100 * (Y[f'net_{R}'] > 0).mean():.0f}% net {Y[f'net_{R}'].mean():+.2f} ({Y[f'net_{R}'].mean() / (Y.risk.mean() / 4):+.3f} R) PF {Y[f'net_{R}'][Y[f'net_{R}'] > 0].sum() / max(1e-9, -Y[f'net_{R}'][Y[f'net_{R}'] < 0].sum()):.2f}" for R in R_ARMS)
            print(f'  {s} {lab:5s} N {len(Y):5d} median stop {Y.risk.median() / 4:.2f} pt | {line}')
        v = X['net_2.0'].values; m = boot(X.date.values, v); p = float(np.mean(m <= 0)); ps.append(p); ud = sorted(X.date.unique()); h = X.date.values < ud[len(ud) // 2]
        best = pd.Series(v).groupby(X.date.values).sum().sort_values(ascending=False).index[:5]; nb = v[~X.date.isin(best).values].mean()
        print(f'  COUNTED {s} 2R: {v.mean():+.3f} points [90%: {np.percentile(m, 5):+.3f}, {np.percentile(m, 95):+.3f}] p {p:.4f} | halves {v[h].mean():+.3f} / {v[~h].mean():+.3f} | without 5 best days {nb:+.3f} | MDE {2.12 * m.std():.3f} | placebo (with the breakout) 2R {X["plc_2.0"].mean():+.3f}')
    o = np.argsort(ps); adj = np.empty(2); mx = 0.0
    for r_, i in enumerate(o): mx = max(mx, min(1.0, ps[i] * (2 - r_))); adj[i] = mx
    print(f'  Holm p RTH {adj[0]:.4f}, GBX {adj[1]:.4f}')
    print('\nSTAGE 2 (2R net points per tercile, low / mid / high; first half | second half):')
    for s in ('RTH', 'GBX'):
        X = D[D.session == s].copy(); ud = sorted(X.date.unique()); X['half'] = np.where(X.date < ud[len(ud) // 2], 1, 2)
        for f in ('excursion_norm', 'pace_ratio', 'approach_roc_norm', 'level_age_bars', 'num_levels_swept', 'clv', 'sweep_bars', 'delta_proxy'):
            if X[f].nunique() < 3: cats = X[f].astype(int).astype(str)
            else: cats = pd.qcut(X[f].rank(method='first'), 3, labels=['low', 'mid', 'high']).astype(str)
            X['b'] = cats; g = X.groupby(['b', 'half'])['net_2.0'].mean().unstack()
            print(f'  {s} {f:18s} ' + ' | '.join(f"{b}: {g.loc[b, 1]:+.2f} / {g.loc[b, 2]:+.2f}" for b in g.index))

if __name__ == '__main__': main()
