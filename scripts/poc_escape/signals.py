"""POC-escape ratio test, prereg docs/POC_ESCAPE_RATIO_PREREG_20261124.md (family poc_escape_ratio_20261124).
  scratch/.venv/bin/python scripts/poc_escape/signals.py --signals-only   counts only (no outcome computed)
  scratch/.venv/bin/python scripts/poc_escape/signals.py --run            logs the EXPLORE look FIRST (tests 8), then the report
Input: scratch/poc_escape/bars5m/<date>.parquet (build_bars_5m.py). Bars stamped at START; a signal at bar t is known at its close and enters at O[t+1]."""
import os, sys, glob, json, subprocess, argparse, zlib
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
BARS = os.path.join(ROOT, 'scratch', 'poc_escape', 'bars5m')
STITCH = os.path.join(ROOT, 'scripts', 'lib', 'data', 'nq_roll_stitches.json')
FAMILY = 'poc_escape_ratio_20261124'
LOAD_FROM, EXPLORE_FROM, EXPLORE_TO = '2023-03-07', '2023-04-10', '2025-05-16'
DPP, COMMISSION, SLIP = 2.0, 2.0, 1.0            # MNQ $/pt and round-trip commission (server/config/instruments.js), assumed slippage 1 pt
COST, COST_SENS = COMMISSION / DPP + SLIP, 3.0     # 2.0 points
H, HORIZONS = 3, [1, 2, 3, 6, 12]
ARM = {'RTH': dict(L=78, first=4, last=71), 'GLX': dict(L=186, first=6, last=173)}
PRIOR, MIN_PRIOR, TOD_HALF, P_HI, P_LO = 20, 15, 1, 80, 20
SCORES = ['V', 'C1', 'C2', 'C3']                 # V = POC escape ratio; C1 open-anchored; C2 ClosePos; C3 delta share
F = ['o', 'h', 'l', 'c', 'v', 'av', 'bv', 'poc', 'vah', 'val']


def shift_day(d, n):
    return (pd.Timestamp(d) + pd.Timedelta(days=n)).strftime('%Y-%m-%d')


def load(frm, to):
    fs = [f for f in sorted(glob.glob(os.path.join(BARS, '*.parquet'))) if frm <= os.path.basename(f)[:10] <= to]
    return pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)


def build_sessions(df):
    """Arrays per session (RTH 09:30 anchor / Globex 18:00 anchor), bar index = minutes since anchor // 5."""
    m = df.bar.str.slice(11, 13).astype(int) * 60 + df.bar.str.slice(14, 16).astype(int)
    date = df.bar.str.slice(0, 10)
    arm = np.where((m >= 570) & (m < 960), 'RTH', np.where((m >= 1080) | (m < 570), 'GLX', ''))
    key = np.where(m < 570, date.map(lambda d: shift_day(d, -1)), date)
    idx = np.where(arm == 'RTH', (m - 570) // 5, np.where(m >= 1080, (m - 1080) // 5, (m + 360) // 5))
    df = df.assign(arm=arm, key=key, idx=idx)
    out = {'RTH': [], 'GLX': []}
    for (a, k), g in df[df.arm != ''].groupby(['arm', 'key'], sort=True):
        L = ARM[a]['L']; s = {'arm': a, 'key': k, 'L': L}
        g = g[g.idx < L]
        for f in F:
            arr = np.full(L, np.nan); arr[g.idx.to_numpy()] = g[f].to_numpy(dtype=float); s[f] = arr
        s['contract'] = g.contract.mode().iat[0] if len(g) else None
        s['ts'] = dict(zip(g.idx.to_numpy(), g.bar.to_numpy()))
        prepare(s); out[a].append(s)
    return out


def ema(x, n):
    """EMA(n), SMA-seeded at the n-th valid value, carried over missing bars, NaN before the seed."""
    out = np.full(len(x), np.nan); a = 2.0 / (n + 1); cnt = 0; acc = 0.0; e = np.nan
    for i, v in enumerate(x):
        if np.isfinite(v):
            cnt += 1
            if cnt < n: acc += v
            elif cnt == n: acc += v; e = acc / n
            else: e = a * v + (1 - a) * e
        out[i] = e
    return out


def prepare(s):
    o, h, l, c = s['o'], s['h'], s['l'], s['c']
    prevc = np.concatenate([[np.nan], c[:-1]])
    tr = np.where(np.isfinite(prevc), np.maximum.reduce([h - l, np.abs(h - prevc), np.abs(l - prevc)]), h - l)
    s['tr'] = tr
    ev, eav, ebv = ema(s['v'], 5), ema(s['av'], 5), ema(s['bv'], 5)
    floor = np.maximum(0.1 * ev, 1.0)
    def ratio(anchor):
        up, dn = np.maximum(0, c - anchor), np.maximum(0, anchor - c)
        mu_up = ema(up, 5) / np.maximum(eav, floor); mu_dn = ema(dn, 5) / np.maximum(ebv, floor)
        tot = mu_up + mu_dn
        with np.errstate(invalid='ignore', divide='ignore'):
            return np.where(tot > 0, (mu_up - mu_dn) / tot, np.where(np.isfinite(tot), 0.0, np.nan))
    s['V'] = ratio(s['poc'])
    s['C1'] = ratio(o)
    with np.errstate(invalid='ignore', divide='ignore'):
        s['C2'] = np.where(h > l, (c - l) / (h - l), 0.5)
        s['C3'] = np.where(s['v'] > 0, (s['av'] - s['bv']) / s['v'], np.nan)
    s['C2'] = np.where(np.isfinite(c), s['C2'], np.nan)


def cutoffs(S, si, score, t):
    """80th / 20th percentile of the score at bar t +/- 1 over the previous 20 same-arm sessions (strictly earlier)."""
    vals, nses = [], 0
    for p in S[max(0, si - PRIOR):si]:
        w = p[score][max(0, t - TOD_HALF):t + TOD_HALF + 1]; w = w[np.isfinite(w)]
        if len(w): vals.append(w); nses += 1
    if nses < MIN_PRIOR: return None
    allv = np.concatenate(vals)
    return np.percentile(allv, P_HI), np.percentile(allv, P_LO)


def unsafe_keys(sessions):
    """Roll sessions (contract differs from the previous same-arm session) and bad-bar dates (the session date or, for Globex, the next date)."""
    bad = {x['date'] for x in json.load(open(STITCH))['bad_dates']}
    out = set()
    for a, S in sessions.items():
        for i, s in enumerate(S):
            dates = {s['key']} if a == 'RTH' else {s['key'], shift_day(s['key'], 1)}
            if dates & bad or (i > 0 and S[i - 1]['contract'] != s['contract']): out.add((a, s['key']))
    return out


def detect(sessions, score, arm, frm=EXPLORE_FROM, to=EXPLORE_TO, unsafe=None):
    S, W = sessions[arm], ARM[arm]; sig, cnt = [], dict(warmup=0, missing=0, roll=0, signals=0)
    unsafe = unsafe if unsafe is not None else unsafe_keys(sessions)
    for si, s in enumerate(S):
        if not (frm <= s['key'] <= to): continue
        blocked = -1
        for t in range(W['first'], W['last'] + 1):
            if t < blocked: continue
            x = s[score][t]
            if not np.isfinite(x): cnt['missing'] += 1; continue
            if s.get('norm', {}).get(t) is None: s.setdefault('norm', {})[t] = tr_norm(S, si, t)
            if not (s['norm'][t] or 0) > 0: cnt['warmup'] += 1; continue
            co = cutoffs(S, si, score, t)
            if co is None: cnt['warmup'] += 1; continue
            side = 1 if x >= co[0] else (-1 if x <= co[1] else 0)
            if not side: continue
            if not (np.isfinite(s['o'][t + 1]) and np.isfinite(s['c'][t + H])): cnt['missing'] += 1; continue
            if (arm, s['key']) in unsafe: cnt['roll'] += 1; continue
            blocked = t + H; cnt['signals'] += 1
            sig.append(dict(arm=arm, key=s['key'], si=si, t=t, side=side, score=score, ts=s['ts'].get(t)))
    return sig, cnt


def tr_norm(S, si, t):
    """Return scale (addendum 1, written before any outcome): median 5-minute true range at bar t +/- 1 over the previous 20 same-arm sessions (strictly earlier). Replaces the in-session ATR14, which is undefined before bar 14."""
    vals = [p['tr'][max(0, t - TOD_HALF):t + TOD_HALF + 1] for p in S[max(0, si - PRIOR):si]]
    vals = [v[np.isfinite(v)] for v in vals]; vals = [v for v in vals if len(v)]
    return float(np.median(np.concatenate(vals))) if len(vals) >= MIN_PRIOR else None


def outcome(sessions, g, h=H, cost=COST):
    s = sessions[g['arm']][g['si']]; t = g['t']
    if t + h >= s['L'] or not (np.isfinite(s['o'][t + 1]) and np.isfinite(s['c'][t + h])): return None
    gross = g['side'] * (s['c'][t + h] - s['o'][t + 1]); net = gross - cost
    return dict(gross=gross, net=net, r=net / s['norm'][t], R=s['norm'][t], usd=net * DPP, key=g['key'], t=t, side=g['side'], ts=g['ts'])


def rng_for(label):
    return np.random.default_rng(20261124 + zlib.crc32(label.encode()))


def day_groups(ev):
    d = {}
    for e in ev: d.setdefault(e['key'], []).append(e)
    return d


def boot(ev, label, iters=10000):
    g = day_groups(ev); keys = list(g)
    n = np.array([len(g[k]) for k in keys]); sr = np.array([sum(e['r'] for e in g[k]) for k in keys]); sp = np.array([sum(e['net'] for e in g[k]) for k in keys])
    idx = rng_for(label).integers(0, len(keys), size=(iters, len(keys)))
    mr = sr[idx].sum(1) / n[idx].sum(1); mp = sp[idx].sum(1) / n[idx].sum(1)
    return dict(p=(np.sum(mr <= 0) + 1) / (iters + 1), ciR=np.percentile(mr, [2.5, 97.5]), ciP=np.percentile(mp, [2.5, 97.5]), mdeR=2.123 * mr.std(), mdeP=2.123 * mp.std())


def boot_diff(evA, evB, label, iters=10000):
    """Day-block bootstrap of mean(A) - mean(B), days resampled jointly for both arms."""
    ga, gb = day_groups(evA), day_groups(evB); keys = sorted(set(ga) | set(gb))
    na = np.array([len(ga.get(k, [])) for k in keys]); ra = np.array([sum(e['r'] for e in ga.get(k, [])) for k in keys])
    nb = np.array([len(gb.get(k, [])) for k in keys]); rb = np.array([sum(e['r'] for e in gb.get(k, [])) for k in keys])
    idx = rng_for(label).integers(0, len(keys), size=(iters, len(keys)))
    with np.errstate(invalid='ignore', divide='ignore'):
        d = ra[idx].sum(1) / na[idx].sum(1) - rb[idx].sum(1) / nb[idx].sum(1)
    d = d[np.isfinite(d)]
    return dict(p=(np.sum(d <= 0) + 1) / (len(d) + 1), ci=np.percentile(d, [2.5, 97.5]))


def placebo95(ev, label, draws=1000):
    rg = rng_for('placebo|' + label); gross = np.array([e['gross'] for e in ev]); atr = np.array([e['R'] for e in ev])
    sg = rg.choice([-1.0, 1.0], size=(draws, len(ev)))
    return float(np.percentile(((sg * gross - COST) / atr).mean(1), 95))


def holm(ps, alpha=0.10):
    order = np.argsort(ps); m = len(ps); rej = [False] * m; ok = True
    for k, i in enumerate(order):
        ok = ok and ps[i] <= alpha / (m - k); rej[i] = ok
    return rej


def log_look():
    js = json.dumps(dict(family=FAMILY, dataWindow=f'{EXPLORE_FROM}..{EXPLORE_TO}', kind='EXPLORE', tests=8, label='POC-escape ratio V: 4 cells vs zero + 4 cells vs ClosePos, Holm 0.10',
                         script='scripts/poc_escape/signals.py', prereg='docs/POC_ESCAPE_RATIO_PREREG_20261124.md', claimSlug=FAMILY, ref=f'{FAMILY}|explore|run1'))
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'poc_escape', 'log_look.mjs'), js], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0: raise SystemExit('ledger look FAILED, no outcome computed: ' + r.stderr[-500:])
    print('ledger look id', r.stdout.strip().splitlines()[-1])


def fmt(x, d=3):
    return 'n/a' if x is None or not np.isfinite(x) else f'{x:.{d}f}'


def report(sessions, sigs):
    cells, ev = [], {}
    for sc in SCORES:
        for arm in ['RTH', 'GLX']:
            for side in [1, -1]:
                ev[(sc, arm, side)] = [o for o in (outcome(sessions, g) for g in sigs[(sc, arm)] if g['side'] == side) if o]
    for arm in ['RTH', 'GLX']:
        for side in [1, -1]:
            lab = f"{arm}|{'long' if side > 0 else 'short'}"; e = ev[('V', arm, side)]; c2 = ev[('C2', arm, side)]
            b = boot(e, 'V|' + lab) if e else None; bd = boot_diff(e, c2, 'VvC2|' + lab) if e and c2 else None
            cells.append(dict(lab=lab, arm=arm, side=side, e=e, b=b, bd=bd))
    ps = [c['b']['p'] if c['b'] else 1.0 for c in cells] + [c['bd']['p'] if c['bd'] else 1.0 for c in cells]
    rej = holm(ps)
    for i, c in enumerate(cells):
        c['h0'], c['h1'] = rej[i], rej[i + 4]
    for c in cells:
        e, b = c['e'], c['b']; N = len(e)
        print(f"\n=== V {c['lab']} ===  N {N}")
        if not N: continue
        days = day_groups(e); r = np.array([x['r'] for x in e])
        srt = sorted(e, key=lambda x: (x['key'], x['t'])); k = N // 3
        terc = [np.mean([x['r'] for x in part]) if part else np.nan for part in (srt[:k], srt[k:2 * k], srt[2 * k:])]
        best = set(sorted(days, key=lambda d: -sum(x['r'] for x in days[d]))[:5]); rest = [x['r'] for x in e if x['key'] not in best]
        top5 = sum(sorted((len(v) for v in days.values()), reverse=True)[:5]) / N
        plb = placebo95(e, c['lab'])
        print(f"days {len(days)} /day {N / len(days):.2f} top5-days share {top5:.2f}; MDE {fmt(b['mdeR'])} ATR / {fmt(b['mdeP'], 2)} pts ({'powered' if b['mdeP'] <= 7 else 'UNDERPOWERED'})")
        print(f"net {fmt(r.mean())} ATR (median {fmt(np.median(r))}) = {fmt(np.mean([x['net'] for x in e]), 2)} pts = ${fmt(np.mean([x['usd'] for x in e]), 2)}/trade; gross {fmt(np.mean([x['gross'] for x in e]), 2)} pts")
        print(f"CI ATR [{fmt(b['ciR'][0])}, {fmt(b['ciR'][1])}] pts [{fmt(b['ciP'][0], 2)}, {fmt(b['ciP'][1], 2)}] p {fmt(b['p'], 4)} Holm {'REJECT' if c['h0'] else 'no'}")
        print(f"V minus ClosePos: CI [{fmt(c['bd']['ci'][0])}, {fmt(c['bd']['ci'][1])}] p {fmt(c['bd']['p'], 4)} Holm {'REJECT' if c['h1'] else 'no'}")
        print(f"terciles {' / '.join(fmt(x) for x in terc)} ex-top5 {fmt(np.mean(rest) if rest else np.nan)} placebo95 {fmt(plb)}")
        lead = N >= 20 and len(days) >= 10 and c['h0'] and c['h1'] and b['ciR'][0] > 0 and all(x > 0 for x in terc) and rest and np.mean(rest) > 0 and r.mean() > plb
        print('VERDICT', 'LEAD' if lead else ('NOT SHOWN (beats zero but not ClosePos: direction from the close, not the POC)' if c['h0'] and not c['h1'] else 'NOT SHOWN'))
        for sc in ['C1', 'C2', 'C3']:
            ce = ev[(sc, c['arm'], c['side'])]
            print(f"  control {sc}: N {len(ce)} net {fmt(np.mean([x['r'] for x in ce]) if ce else np.nan)} ATR, gross {fmt(np.mean([x['gross'] for x in ce]) if ce else np.nan, 2)} pts")
        dec = []
        for hh in HORIZONS:
            oo = [outcome(sessions, g, hh) for g in sigs[('V', c['arm'])] if g['side'] == c['side']]; oo = [o['r'] for o in oo if o]
            dec.append(f"h{hh} {fmt(np.mean(oo) if oo else np.nan)}")
        print('  decay (net ATR):', '  '.join(dec))
        sess = sessions[c['arm']]; out_va = [x for x in e if (sess_val(sess, x, c['side']))]
        print(f"  close beyond VA in signal direction: N {len(out_va)} net {fmt(np.mean([x['r'] for x in out_va]) if out_va else np.nan)}; cost-3 net {fmt(np.mean([(x['gross'] - COST_SENS) / x['R'] for x in e]))}")
    return cells


def sess_val(sess_list, x, side):
    for s in sess_list:
        if s['key'] == x['key']:
            t = x['t']; return (s['c'][t] > s['vah'][t]) if side > 0 else (s['c'][t] < s['val'][t])
    return False


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--signals-only', action='store_true'); ap.add_argument('--run', action='store_true'); a = ap.parse_args()
    if not (a.signals_only or a.run): raise SystemExit('usage: --signals-only | --run')
    sessions = build_sessions(load(LOAD_FROM, EXPLORE_TO)); uns = unsafe_keys(sessions)
    print(f"sessions RTH {len(sessions['RTH'])} GLX {len(sessions['GLX'])}; unsafe (roll / bad date) {len(uns)}")
    sigs = {}
    for sc in SCORES:
        for arm in ['RTH', 'GLX']:
            sg, cnt = detect(sessions, sc, arm, unsafe=uns); sigs[(sc, arm)] = sg
            L = sum(1 for g in sg if g['side'] > 0)
            print(f"{sc} {arm}: signals {len(sg)} (long {L}, short {len(sg) - L}) days {len({g['key'] for g in sg})} skips {cnt}")
    if a.signals_only: sys.exit(0)
    log_look()
    report(sessions, sigs)
