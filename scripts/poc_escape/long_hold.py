"""Bar POC escape on 15- / 60-minute bars with 60- / 240-minute holds. Prereg docs/POC_ESCAPE_LONG_HOLD_PREREG_20261124.md (family poc_escape_long_hold_20261124).
  scratch/.venv/bin/python scripts/poc_escape/long_hold.py --signals-only [--window explore|sealed]   counts only, no outcome
  scratch/.venv/bin/python scripts/poc_escape/long_hold.py --check     EXPLORE pipeline check (tests 0 look); prints pass / fail only
  scratch/.venv/bin/python scripts/poc_escape/long_hold.py --run       spendSealedLook() first, then the report (run ONCE)
Bars from build_bars_5m.py --minutes {15,60,1}; entry / exit from the tick-built 1-minute bars."""
import os, sys, json, glob, argparse, subprocess, zlib
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
FAMILY = 'poc_escape_long_hold_20261124'; PREREG = 'docs/POC_ESCAPE_LONG_HOLD_PREREG_20261124.md'; SCRIPT = 'scripts/poc_escape/long_hold.py'
STITCH = os.path.join(ROOT, 'scripts', 'lib', 'data', 'nq_roll_stitches.json')
WINDOWS = {'explore': ('2023-04-10', '2025-05-16', '2023-03-07'), 'sealed': ('2025-05-17', '2026-06-14', '2025-04-01')}   # signal from, to, load-from (seed)
COST, COST_SENS, DPP = 2.0, 3.0, 2.0
PRIOR, MIN_PRIOR, HALF = 20, 15, 1
PCT = {15: (95, 5), 60: (85, 15)}
# cells: (arm, bar minutes, hold minutes) -> (first signal-bar close, last signal-bar close) as minutes from the session anchor (RTH 09:30, Globex 18:00)
CELLS = {('RTH', 15, 60): (15, 325), ('RTH', 15, 240): (15, 145), ('RTH', 60, 60): (60, 300), ('RTH', 60, 240): (60, 145), ('GLX', 60, 240): (120, 660), ('GLX', 60, 60): (120, 870)}
COUNTED = [('RTH', 15, 60), ('RTH', 60, 60)]          # amendment 1: only the 60-minute-hold RTH cells are counted (4 tests with both sides)
RANGE_PCT = (20, 95)                                  # amendment 1: not-exhausted gate, rolling percentiles of (H - L) / TR_ref
ITERS, DRAWS, SEED, ALPHA = 10000, 1000, 20261124, 0.10


def shift_day(d, n): return (pd.Timestamp(d) + pd.Timedelta(days=n)).strftime('%Y-%m-%d')


def load_bars(minutes, frm, to):
    fs = [f for f in sorted(glob.glob(os.path.join(ROOT, 'scratch', 'poc_escape', f'bars{minutes}m', '*.parquet'))) if frm <= os.path.basename(f)[:10] <= to]
    return pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True).drop_duplicates('bar').sort_values('bar').reset_index(drop=True)


def sessions(df, N):
    """{arm: [session dicts]} with arrays indexed by bar-of-session (offset from the anchor // N)."""
    st = pd.to_datetime(df.bar); m = st.dt.hour * 60 + st.dt.minute; d = st.dt.strftime('%Y-%m-%d')
    rth = (m >= 570) & (m < 960); glx = (m >= 1080) | (m < 570)
    df = df.assign(arm=np.where(rth, 'RTH', np.where(glx, 'GLX', '')), key=np.where(glx & (m < 570), d.map(lambda x: shift_day(x, -1)), d),
                   off=np.where(rth, m - 570, (m - 1080) % 1440), start=st)
    out = {'RTH': [], 'GLX': []}
    for (a, k), g in df[df.arm != ''].groupby(['arm', 'key'], sort=True):
        L = (390 if a == 'RTH' else 930) // N + 1; s = {'arm': a, 'key': k, 'L': L, 'N': N}
        idx = (g.off // N).to_numpy()
        for f in ['o', 'h', 'l', 'c', 'poc', 'vah', 'val']:
            arr = np.full(L, np.nan); arr[idx] = g[f].to_numpy(float); s[f] = arr
        s['start'] = dict(zip(idx, g.start)); s['contract'] = g.contract.mode().iat[0]
        pc = np.concatenate([[np.nan], s['c'][:-1]])
        s['tr'] = np.where(np.isfinite(pc), np.maximum.reduce([s['h'] - s['l'], np.abs(s['h'] - pc), np.abs(s['l'] - pc)]), s['h'] - s['l'])
        out[a].append(s)
    return out


def unsafe(S):
    bad = {x['date'] for x in json.load(open(STITCH))['bad_dates']}; out = set()
    for a, L in S.items():
        for i, s in enumerate(L):
            ds = {s['key']} if a == 'RTH' else {s['key'], shift_day(s['key'], 1)}
            if ds & bad or (i and L[i - 1]['contract'] != s['contract']): out.add((a, s['key']))
    return out


def ref_pool(L, si, arr, lo, hi, N):
    """Amendment 1: every eligible bar (signal-bar close inside the cell window) of the previous 20 same-arm sessions, pooled. None if < 15 sessions."""
    v = []
    for p in L[max(0, si - PRIOR):si]:
        ts = [t for t in range(p['L']) if lo <= t * N + N <= hi]
        x = p[arr][ts]; x = x[np.isfinite(x)]
        if len(x): v.append(x)
    return np.concatenate(v) if len(v) >= MIN_PRIOR else None


def prepare(S):
    """TR_ref, E (POC escape) and E1 (open-anchored control) per bar; references use strictly earlier same-arm sessions."""
    for a, L in S.items():
        for si, s in enumerate(L):
            s['TRREF'] = np.full(s['L'], np.nan)
            for t in range(s['L']):
                prior = [p['tr'][t] for p in L[max(0, si - PRIOR):si] if np.isfinite(p['tr'][t])]
                if len(prior) >= MIN_PRIOR: s['TRREF'][t] = np.median(prior)
            with np.errstate(invalid='ignore', divide='ignore'):
                den = np.maximum(s['vah'] - s['val'], 0.25 * s['TRREF'])         # amendment 1: value-area width
                s['E'] = (s['c'] - s['poc']) / den; s['E1'] = (s['c'] - s['o']) / den
                s['RR'] = (s['h'] - s['l']) / s['TRREF']


class Minutes:
    """Tick-built 1-minute bars: entry = open of the first minute at or after the signal close (within 5 min); exit = close of the last minute that ENDS by entry + hold."""
    def __init__(self, frm, to):
        b = load_bars(1, frm, to); self.t = pd.to_datetime(b.bar).values; self.o = b.o.values; self.c = b.c.values
    def entry(self, ts):
        i = np.searchsorted(self.t, np.datetime64(ts))
        return (self.t[i], self.o[i]) if i < len(self.t) and self.t[i] - np.datetime64(ts) <= np.timedelta64(5, 'm') else (None, None)
    def exit(self, entry_t, hold):
        end = entry_t + np.timedelta64(hold, 'm'); i = np.searchsorted(self.t, end - np.timedelta64(1, 'm'), side='right') - 1
        return self.c[i] if i >= 0 and self.t[i] >= entry_t else None


def detect(S, score, arm, N, hold, frm, to, uns, mins):
    """Signals of one cell family (both sides), one position at a time (blocked until the exit time)."""
    lo, hi = CELLS[(arm, N, hold)]; p_hi, p_lo = PCT[N]; L = S[arm]; out = []; cnt = dict(warmup=0, gate=0, roll=0, noentry=0, signals=0); cache = {}
    for si, s in enumerate(L):
        if not (frm <= s['key'] <= to): continue
        busy = None
        for t in range(s['L']):
            close_off = t * N + N
            if close_off < lo or close_off > hi or t not in s['start']: continue
            close_ts = s['start'][t] + pd.Timedelta(minutes=N)
            if busy is not None and close_ts < busy: continue
            x = s[score][t]
            if not np.isfinite(x): cnt['warmup'] += 1; continue
            if si not in cache:
                cache[si] = (ref_pool(L, si, score, lo, hi, N), ref_pool(L, si, 'RR', lo, hi, N))
            ref, rr = cache[si]
            if ref is None or rr is None: cnt['warmup'] += 1; continue
            r_lo, r_hi = np.percentile(rr, RANGE_PCT[0]), np.percentile(rr, RANGE_PCT[1])
            if not (r_lo <= s['RR'][t] <= r_hi): cnt['gate'] += 1; continue
            up, dn = np.percentile(ref, p_hi), np.percentile(ref, p_lo)
            side = 1 if (x >= up and x > 0) else (-1 if (x <= dn and x < 0) else 0)
            if not side: continue
            if (arm, s['key']) in uns: cnt['roll'] += 1; continue
            et, eo = mins.entry(close_ts) if mins else (np.datetime64(close_ts), np.nan)
            if et is None: cnt['noentry'] += 1; continue
            busy = pd.Timestamp(et) + pd.Timedelta(minutes=hold); cnt['signals'] += 1
            out.append(dict(arm=arm, N=N, hold=hold, score=score, key=s['key'], t=t, side=side, close=str(close_ts), entry_t=et, entry=eo,
                            beyond_va=bool((side > 0 and s['c'][t] > s['vah'][t]) or (side < 0 and s['c'][t] < s['val'][t]))))
    return out, cnt


def all_signals(frm, to, load_from, mins):
    res = {}
    for N in [15, 60]:
        S = sessions(load_bars(N, load_from, to), N); prepare(S); uns = unsafe(S)
        for (arm, n, hold) in CELLS:
            if n != N: continue
            for sc in ['E', 'E1']:
                res[(arm, N, hold, sc)] = detect(S, sc, arm, N, hold, frm, to, uns, mins)
    return res


def outcomes(sigs, mins, cost=COST):
    out = []
    for g in sigs:
        x = mins.exit(g['entry_t'], g['hold'])
        if x is None or not np.isfinite(g['entry']): continue
        gross = g['side'] * (x - g['entry']); out.append(dict(g, gross=gross, net=gross - cost))
    return out


def rng(label): return np.random.default_rng(SEED + zlib.crc32(label.encode()))


def boot(ev, label):
    days = {}
    for e in ev: days.setdefault(e['key'], []).append(e['net'])
    s = np.array([sum(v) for v in days.values()]); n = np.array([len(v) for v in days.values()])
    idx = rng(label).integers(0, len(n), size=(ITERS, len(n))); m = s[idx].sum(1) / n[idx].sum(1)
    return dict(p=(np.sum(m <= 0) + 1) / (ITERS + 1), ci=np.percentile(m, [2.5, 97.5]), mde=2.123 * m.std())


def holm(ps):
    o = np.argsort(ps); m = len(ps); rej = [False] * m; ok = True
    for k, i in enumerate(o): ok = ok and ps[i] <= ALPHA / (m - k); rej[i] = ok
    return rej


def fmt(x, d=2): return 'n/a' if x is None or not np.isfinite(x) else f'{x:.{d}f}'


def report(res, mins):
    cells = []
    for (arm, N, hold) in CELLS:
        for side in [1, -1]:
            ev = outcomes([g for g in res[(arm, N, hold, 'E')][0] if g['side'] == side], mins)
            c1 = outcomes([g for g in res[(arm, N, hold, 'E1')][0] if g['side'] == side], mins)
            lab = f"{arm} {N}m bars, {hold}m hold, {'long' if side > 0 else 'short'}"
            cells.append(dict(lab=lab, cell=(arm, N, hold), ev=ev, c1=c1, b=boot(ev, lab) if len(ev) >= 2 else None))
    cnt_idx = [i for i, c in enumerate(cells) if c['cell'] in COUNTED]
    rc = holm([cells[i]['b']['p'] if cells[i]['b'] else 1.0 for i in cnt_idx]); rej = [False] * len(cells)
    for i, r in zip(cnt_idx, rc): rej[i] = r
    for i, (c, hj) in enumerate(zip(cells, rej)):
        counted = c['cell'] in COUNTED
        ev, b = c['ev'], c['b']; N_ = len(ev); print(f"\n=== {c['lab']} ({'COUNTED' if counted else 'descriptive, uncounted'}) ===  N {N_}  days {len({e['key'] for e in ev})}")
        if not b: print('VERDICT NOT SHOWN (N < 2)'); continue
        print(f"MDE {fmt(b['mde'])} pts ({'powered' if b['mde'] <= 7 else 'UNDERPOWERED'})")
        net = np.array([e['net'] for e in ev]); srt = sorted(ev, key=lambda e: e['close']); k = N_ // 2
        halves = [np.mean([e['net'] for e in part]) if part else np.nan for part in (srt[:k], srt[k:])]
        days = {}
        for e in ev: days[e['key']] = days.get(e['key'], 0) + e['net']
        best = set(sorted(days, key=lambda d: -days[d])[:5]); rest = [e['net'] for e in ev if e['key'] not in best]
        r = rng('placebo|' + c['lab']); gross = np.array([e['gross'] for e in ev])
        plb = np.percentile((r.choice([-1.0, 1.0], size=(DRAWS, N_)) * gross - COST).mean(1), 95)
        m1 = np.mean([e['net'] for e in c['c1']]) if c['c1'] else np.nan
        print(f"net {fmt(net.mean())} pts = ${fmt(net.mean() * DPP)}/trade (median {fmt(np.median(net))}); gross {fmt(gross.mean())} pts; cost-3 net {fmt(gross.mean() - COST_SENS)}")
        print(f"CI pts [{fmt(b['ci'][0])}, {fmt(b['ci'][1])}] p {fmt(b['p'], 4)} Holm {'REJECT' if hj else 'no'}; halves {fmt(halves[0])} / {fmt(halves[1])}; ex-5-best-days {fmt(np.mean(rest) if rest else np.nan)}; placebo95 {fmt(plb)}")
        va = [e['net'] for e in ev if e['beyond_va']]
        print(f"control C1 (open-anchored): N {len(c['c1'])} net {fmt(m1)} pts; close beyond value area: N {len(va)} net {fmt(np.mean(va) if va else np.nan)}")
        lead = counted and N_ >= 20 and len(days) >= 10 and hj and b['ci'][0] > 0 and all(h > 0 for h in halves) and rest and np.mean(rest) > 0 and net.mean() > plb and net.mean() > m1
        print('VERDICT', 'LEAD' if lead else 'NOT SHOWN')


def log(kind, window, tests, label, ref):
    js = json.dumps(dict(family=FAMILY, dataWindow=window, kind=kind, tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=FAMILY, ref=ref))
    if kind == 'SEALED':
        code = "import { spendSealedLook } from './scripts/lib/look_ledger.mjs'; const a = JSON.parse(process.argv[1]); delete a.kind; const id = await spendSealedLook(a); console.log(id); process.exit(id == null ? 1 : 0);"
        p = subprocess.run(['node', '--input-type=module', '-e', code, js], capture_output=True, text=True, cwd=ROOT)
    else:
        p = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'poc_escape', 'log_look.mjs'), js], capture_output=True, text=True, cwd=ROOT)
    if p.returncode != 0: raise SystemExit(f'ledger {kind} look FAILED, no outcome read: ' + p.stderr[-400:])
    print(f'ledger {kind} look id', p.stdout.strip().splitlines()[-1])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--signals-only', action='store_true'); ap.add_argument('--check', action='store_true'); ap.add_argument('--run', action='store_true')
    ap.add_argument('--window', default='sealed'); a = ap.parse_args()
    if not (a.signals_only or a.check or a.run): raise SystemExit('usage: --signals-only [--window explore|sealed] | --check | --run')
    w = 'explore' if a.check else ('sealed' if a.run else a.window); frm, to, lf = WINDOWS[w]
    mins = Minutes(lf, shift_day(to, 1))
    res = all_signals(frm, to, lf, mins)
    for k, (sg, cnt) in res.items():
        print(f"{w} {k}: signals {len(sg)} (long {sum(1 for g in sg if g['side'] > 0)}, short {sum(1 for g in sg if g['side'] < 0)}) days {len({g['key'] for g in sg})} skips {cnt}")
    if a.signals_only: sys.exit(0)
    if a.check:
        log('EXPLORE', f'{frm}..{to}', 0, 'pipeline check only (cv-111): long-hold POC escape on explore, numbers not read for decisions', f'{FAMILY}|explore|check1')
        bad = []
        for k, (sg, _c) in res.items():
            ev = outcomes(sg, mins)
            if not ev or any(not np.isfinite(e['net']) for e in ev): bad.append(k)
        print('CHECK', 'PASSED (every cell non-empty, no NaN outcome)' if not bad else f'FAILED {bad}'); sys.exit(1 if bad else 0)
    log('SEALED', f'{frm}..{to}', 4, 'bar POC escape (value-area width score) 15m/60m bars, 60m hold, 4 counted cells Holm 0.10; 240m and Globex descriptive', f'{FAMILY}|sealed|run1')
    report(res, mins)
