"""POC escape scaled by RESTING depth, tail events only. Prereg docs/POC_ESCAPE_DEPTH_PREREG_20261124.md (family poc_escape_depth_20261124).
  scratch/.venv/bin/python scripts/poc_escape/depth_signals.py --signals-only   counts only, no outcome
  scratch/.venv/bin/python scripts/poc_escape/depth_signals.py --run            logs the FORWARD look first (tests 6), then the report
Reuses scripts/poc_escape/signals.py (bars, sessions, unsafe rule, bootstrap, Holm) unchanged."""
import os, sys, glob, json, argparse
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import signals as B

FAMILY = 'poc_escape_depth_20261124'
DEPTH = os.path.join(B.ROOT, 'scratch', 'poc_escape', 'depth5m')
LOAD_FROM, WIN_FROM, WIN_TO = '2026-05-01', '2026-06-15', '2026-11-23'
PRIOR, MIN_DEPTH_PRIOR, MIN_PRIOR, HALF = 20, 10, 15, 1
P_HI, P_LO, P_COMP = 97.5, 2.5, 60
HS = [3, 12]
WINDOWS = {('RTH', 3): (4, 71), ('RTH', 12): (4, 62), ('GLX', 12): (6, 160)}   # bar-start index: RTH 09:50..15:25 / ..14:40; GLX 18:30..07:25
SCORES = ['S', 'S0', 'SX', 'SSNAP']


def load_depth():
    ok, frames = set(), []
    for m in glob.glob(os.path.join(DEPTH, '*.meta.json')):
        j = json.load(open(m))
        if j.get('ok'): ok.add(j['date']); frames.append(pd.read_parquet(os.path.join(DEPTH, f"{j['date']}.parquet")))
    d = pd.concat(frames, ignore_index=True).drop_duplicates('bar', keep='last')
    d.loc[d.crossed, ['bid10', 'ask10']] = np.nan
    d.loc[~(d.n_tw >= 150), ['bid10_tw', 'ask10_tw']] = np.nan   # addendum 1: a bar needs >= half its seconds as valid book samples
    return d.set_index('bar'), ok


def attach(sessions, dep, ok_dates):
    """Per session: bid10 / ask10 at each bar START (NaN when missing or crossed); depth session = its date file(s) passed the checks."""
    for arm, S in sessions.items():
        for s in S:
            for f in ['bid10', 'ask10', 'bid10_tw', 'ask10_tw']: s[f] = np.full(s['L'], np.nan)
            for t, ts in s['ts'].items():
                if ts in dep.index:
                    for f in ['bid10', 'ask10', 'bid10_tw', 'ask10_tw']: s[f][t] = dep.at[ts, f]
            need = {s['key']} if arm == 'RTH' else {s['key'], B.shift_day(s['key'], 1)}
            s['has_depth'] = bool(need & ok_dates) and np.isfinite(s['bid10_tw']).sum() > 0.8 * len(s['ts'])
            s['comp'] = 1 - (s['vah'] - s['val']) / np.maximum(s['h'] - s['l'], 0.25)


def win(arr_list, t):
    v = [a[max(0, t - HALF):t + HALF + 1] for a in arr_list]; v = [x[np.isfinite(x)] for x in v]
    return [x for x in v if len(x)]


def compute(sessions):
    """Score arrays per session; every reference uses strictly earlier sessions only."""
    for arm, S in sessions.items():
        dep_idx = [i for i, s in enumerate(S) if s['has_depth']]
        for si, s in enumerate(S):
            L = s['L']; s.update({k: np.full(L, np.nan) for k in ['TRREF', 'S', 'S0', 'SX', 'SSNAP', 'COMPCUT']})
            if not s['has_depth']: continue
            prev_all = S[max(0, si - PRIOR):si]; prev_dep = [S[i] for i in dep_idx if i < si][-PRIOR:]
            for t in range(L):
                if not np.isfinite(s['c'][t]): continue
                w = win([p['tr'] for p in prev_all], t)
                if len(w) < MIN_PRIOR: continue
                trref = float(np.median(np.concatenate(w))); s['TRREF'][t] = trref
                wc = win([p['comp'] for p in prev_all], t)
                if len(wc) >= MIN_PRIOR: s['COMPCUT'][t] = np.percentile(np.concatenate(wc), P_COMP)
                esc = s['c'][t] - s['poc'][t]
                s['S0'][t] = esc / trref
                if esc == 0: s['S'][t] = 0.0; s['SX'][t] = 0.0; s['SSNAP'][t] = 0.0; continue
                side_d, side_v, side_s = ('ask10_tw', 'av', 'ask10') if esc > 0 else ('bid10_tw', 'bv', 'bid10')
                ws = win([p[side_s] for p in prev_dep], t)
                if len(ws) >= MIN_DEPTH_PRIOR and np.isfinite(s[side_s][t]) and s[side_s][t] > 0: s['SSNAP'][t] = esc / trref * float(np.median(np.concatenate(ws))) / s[side_s][t]
                wd = win([p[side_d] for p in prev_dep], t); wv = win([p[side_v] for p in prev_dep], t)
                dopp, vopp = s[side_d][t], s[side_v][t]
                if len(wd) >= MIN_DEPTH_PRIOR and np.isfinite(dopp) and dopp > 0: s['S'][t] = esc / trref * float(np.median(np.concatenate(wd))) / dopp
                if len(wv) >= MIN_DEPTH_PRIOR and vopp > 0: s['SX'][t] = esc / trref * float(np.median(np.concatenate(wv))) / vopp
    return sessions


def detect(sessions, score, arm, h, unsafe, frm=WIN_FROM, to=WIN_TO):
    S = sessions[arm]; lo, hi = WINDOWS[(arm, h)]; out = []; cnt = dict(warmup=0, missing=0, roll=0, gate=0, signals=0)
    dep_idx = [i for i, s in enumerate(S) if s['has_depth']]
    for si, s in enumerate(S):
        if not (s['has_depth'] and frm <= s['key'] <= to): continue
        prev_dep = [S[i] for i in dep_idx if i < si][-PRIOR:]; blocked = -1
        for t in range(lo, hi + 1):
            if t < blocked: continue
            x = s[score][t]
            if not np.isfinite(x) or not np.isfinite(s['TRREF'][t]): cnt['missing'] += 1; continue
            w = win([p[score] for p in prev_dep], t)
            if len(w) < MIN_DEPTH_PRIOR: cnt['warmup'] += 1; continue
            ref = np.concatenate(w); up, dn = np.percentile(ref, P_HI), np.percentile(ref, P_LO)
            side = 1 if x >= up and x > 0 else (-1 if x <= dn and x < 0 else 0)
            if not side: continue
            if not (np.isfinite(s['COMPCUT'][t]) and s['comp'][t] >= s['COMPCUT'][t]): cnt['gate'] += 1; continue
            if t + h >= s['L'] or not (np.isfinite(s['o'][t + 1]) and np.isfinite(s['c'][t + h])): cnt['missing'] += 1; continue
            if (arm, s['key']) in unsafe: cnt['roll'] += 1; continue
            blocked = t + h; cnt['signals'] += 1
            out.append(dict(arm=arm, key=s['key'], si=si, t=t, side=side, score=score, h=h, ts=s['ts'].get(t)))
    return out, cnt


def outcome(sessions, g, h=None, cost=B.COST):
    s = sessions[g['arm']][g['si']]; t = g['t']; h = h or g['h']
    if t + h >= s['L'] or not (np.isfinite(s['o'][t + 1]) and np.isfinite(s['c'][t + h])): return None
    R = s['TRREF'][t]; gross = g['side'] * (s['c'][t + h] - s['o'][t + 1]); net = gross - cost
    return dict(gross=gross, net=net, r=net / R, R=R, usd=net * B.DPP, key=g['key'], t=t, side=g['side'], ts=g['ts'])


def build(frm=LOAD_FROM, to=WIN_TO):
    sessions = B.build_sessions(B.load(frm, to)); dep, ok = load_depth(); attach(sessions, dep, ok); compute(sessions)
    return sessions, B.unsafe_keys(sessions)


CELLS = [('RTH', 3, 1), ('RTH', 3, -1), ('RTH', 12, 1), ('RTH', 12, -1), ('GLX', 12, 1), ('GLX', 12, -1)]
fmt = B.fmt


def report(sessions, sigs):
    ev = {(sc, a, h, sd): [o for o in (outcome(sessions, g) for g in sigs[(sc, a, h)] if g['side'] == sd) if o] for sc in SCORES for (a, h, sd) in CELLS}
    res = []
    for (a, h, sd) in CELLS:
        e = ev[('S', a, h, sd)]; lab = f"{a}|h{h}|{'long' if sd > 0 else 'short'}"
        res.append(dict(lab=lab, a=a, h=h, sd=sd, e=e, b=B.boot(e, 'S|' + lab) if len(e) >= 2 else None))
    rej = B.holm([r['b']['p'] if r['b'] else 1.0 for r in res])
    for r, hj in zip(res, rej):
        e, b = r['e'], r['b']; N = len(e)
        print(f"\n=== S {r['lab']} ===  N {N}  days {len({x['key'] for x in e})}")
        if not b: print('VERDICT NOT SHOWN (N < 2)'); continue
        rr = np.array([x['r'] for x in e]); srt = sorted(e, key=lambda x: (x['key'], x['t'])); k = N // 2
        halves = [np.mean([x['r'] for x in part]) if part else np.nan for part in (srt[:k], srt[k:])]
        days = B.day_groups(e); best = set(sorted(days, key=lambda d: -sum(x['r'] for x in days[d]))[:3]); rest = [x['r'] for x in e if x['key'] not in best]
        e0 = ev[('S0', r['a'], r['h'], r['sd'])]; ex = ev[('SX', r['a'], r['h'], r['sd'])]
        d0 = B.boot_diff(e, e0, 'SvS0|' + r['lab']) if e0 else None
        plb = B.placebo95(e, r['lab'])
        print(f"net {fmt(rr.mean())} TR (median {fmt(np.median(rr))}) = {fmt(np.mean([x['net'] for x in e]), 2)} pts = ${fmt(np.mean([x['usd'] for x in e]), 2)}/trade; gross {fmt(np.mean([x['gross'] for x in e]), 2)} pts")
        print(f"CI TR [{fmt(b['ciR'][0])}, {fmt(b['ciR'][1])}] pts [{fmt(b['ciP'][0], 2)}, {fmt(b['ciP'][1], 2)}] p {fmt(b['p'], 4)} Holm {'REJECT' if hj else 'no'}  MDE {fmt(b['mdeP'], 2)} pts ({'powered' if b['mdeP'] <= 7 else 'UNDERPOWERED'})")
        print(f"halves {fmt(halves[0])} / {fmt(halves[1])}  ex-3-best-days {fmt(np.mean(rest) if rest else np.nan)}  placebo95 {fmt(plb)}")
        m0 = np.mean([x['r'] for x in e0]) if e0 else np.nan; mx = np.mean([x['r'] for x in ex]) if ex else np.nan
        print(f"control S0 (no depth): N {len(e0)} net {fmt(m0)} TR gross {fmt(np.mean([x['gross'] for x in e0]) if e0 else np.nan, 2)} pts; S minus S0 CI [{fmt(d0['ci'][0]) if d0 else 'n/a'}, {fmt(d0['ci'][1]) if d0 else 'n/a'}]")
        es = ev[('SSNAP', r['a'], r['h'], r['sd'])]
        print(f"sensitivity SSNAP (bar-start snapshot depth): N {len(es)} net {fmt(np.mean([x['r'] for x in es]) if es else np.nan)} TR")
        print(f"control SX (executed volume): N {len(ex)} net {fmt(mx)} TR gross {fmt(np.mean([x['gross'] for x in ex]) if ex else np.nan, 2)} pts; cost-3 net {fmt(np.mean([(x['gross'] - B.COST_SENS) / x['R'] for x in e]))} TR")
        lead = N >= 20 and len(days) >= 10 and hj and b['ciR'][0] > 0 and all(x > 0 for x in halves) and rest and np.mean(rest) > 0 and rr.mean() > plb and rr.mean() > m0
        print('VERDICT', 'LEAD' if lead else 'NOT SHOWN')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--signals-only', action='store_true'); ap.add_argument('--run', action='store_true'); a = ap.parse_args()
    if not (a.signals_only or a.run): raise SystemExit('usage: --signals-only | --run')
    sessions, uns = build()
    for arm in ['RTH', 'GLX']:
        dd = [s['key'] for s in sessions[arm] if s['has_depth'] and WIN_FROM <= s['key'] <= WIN_TO]
        print(f"{arm}: depth sessions in window {len(dd)} ({dd[0] if dd else '-'}..{dd[-1] if dd else '-'})")
    sigs = {}
    for sc in SCORES:
        for (arm, h) in WINDOWS:
            sg, cnt = detect(sessions, sc, arm, h, uns); sigs[(sc, arm, h)] = sg
            print(f"{sc} {arm} h{h}: signals {len(sg)} (long {sum(1 for g in sg if g['side'] > 0)}, short {sum(1 for g in sg if g['side'] < 0)}) days {len({g['key'] for g in sg})} skips {cnt}")
    if a.signals_only: sys.exit(0)
    import subprocess
    js = json.dumps(dict(family=FAMILY, dataWindow=f'{WIN_FROM}..{WIN_TO}', kind='FORWARD', tests=6, label='POC escape x resting depth, tail 97.5/2.5 + compaction gate, 6 cells Holm 0.10',
                         script='scripts/poc_escape/depth_signals.py', prereg='docs/POC_ESCAPE_DEPTH_PREREG_20261124.md', claimSlug=FAMILY, ref=f'{FAMILY}|forward|run1'))
    r = subprocess.run(['node', os.path.join(B.ROOT, 'scripts', 'poc_escape', 'log_look.mjs'), js], capture_output=True, text=True, cwd=B.ROOT)
    if r.returncode != 0: raise SystemExit('ledger look FAILED, no outcome computed: ' + r.stderr[-400:])
    print('ledger look id', r.stdout.strip().splitlines()[-1])
    report(sessions, sigs)
