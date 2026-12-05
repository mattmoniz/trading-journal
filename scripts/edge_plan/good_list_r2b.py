"""The good list, round 2, batch B2 (register row 318; FROZEN prereg docs/GOOD_LIST_R2B_PREREG_20261205.md; family / claim
good_list_r2b_20261205). Row 317's recipe on the setups it left without a verdict. POC_JOIN runs the LIVE signal function through
r2b_js_events.mjs; FSR is a port of the live evaluateSweepReversal, checked against it in the self-test.
Stages: selftest | screenB2a (logs its look first).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/good_list_r2b.py <stage>"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import good_list as G  # noqa: E402
import good_list_r2 as R2  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402

Q = V.Q; FAMILY = CLAIM = 'good_list_r2b_20261205'; PREREG = 'docs/GOOD_LIST_R2B_PREREG_20261205.md'; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'good_list_r2b')
JS = os.path.join(HERE, 'r2b_js_events.mjs'); POC_R, POC_MODE, THETA_N = 0.0022, 'pct', 60
PRIORITY = ['ONL', 'ONH', 'PD_LOW', 'PD_HIGH', 'IB_LOW', 'IB_HIGH', 'PD_POC', 'PD_VAH', 'PD_VAL', 'FLOOR_PIVOT', 'FLOOR_R1', 'FLOOR_S1', 'OR5_HIGH', 'OR5_LOW']
POKE, LOOK, DRIVE, MIN_DRIVE, IB_MIN, PCTL, TRAIL, TRAIL_MIN = 0.006, 10, 60, 30, 631, 80, 250, 50
CELLS_A = ['POC_JOIN', 'FSR']


# ---------------------------------------------------------------- the sweep rule (port of sweepReversalMerged.evaluateSweepReversal)
def drive_units(hi, lo, ei, is_long, ext, atr):
    if not atr > 0:
        return None
    a = max(0, ei - DRIVE)
    if ei - a < MIN_DRIVE:
        return None
    return float((hi[a:ei].max() - ext) / atr) if is_long else float((ext - lo[a:ei].min()) / atr)


def sweep_eval(levels, hi, lo, price, atr, et_min, blocked, cutoff, tight, poke):
    """bars = arrays ending at the current bar. Returns (level name, 'LONG' / 'SHORT', drive) of the first priority level that triggers, or None."""
    n = len(hi)
    if n < LOOK + MIN_DRIVE or not price > 0:
        return None
    a = n - LOOK; li = a + int(np.argmin(lo[a:])); hj = a + int(np.argmax(hi[a:])); lov, hiv = lo[li], hi[hj]
    for name in PRIORITY:
        p = levels.get(name)
        if p is None or (name in ('IB_LOW', 'IB_HIGH') and et_min < IB_MIN):
            continue
        d = 'LONG' if (lov < p - poke and price > p) else 'SHORT' if (hiv > p + poke and price < p) else None
        if d is None or d in blocked:
            continue
        is_long = d == 'LONG'; ext, ei = (lov, li) if is_long else (hiv, hj); drive = drive_units(hi, lo, ei, is_long, ext, atr)
        if drive is None or (tight and not (cutoff is not None and drive >= cutoff)):
            continue
        return name, d, drive
    return None


def sweep_day(levels, mn, hi, lo, cl, atr, cutoff, tight):
    """One cash session, minute by minute, at most one a direction: [(bar index, side, drive)]."""
    out = []; blocked = set(); poke = POKE * atr
    for t in range(LOOK + MIN_DRIVE - 1, len(mn)):
        a = max(0, t - (LOOK + DRIVE) + 1); lv = levels if mn[t] >= 575 else {k: v for k, v in levels.items() if not k.startswith('OR5')}
        r = sweep_eval(lv, hi[a:t + 1], lo[a:t + 1], cl[t], atr, int(mn[t]) + 1, blocked, cutoff, tight, poke)       # the poll after the bar closes: its minute + 1
        if r:
            out.append((t, 1 if r[1] == 'LONG' else -1, r[2])); blocked.add(r[1])
            if len(blocked) == 2:
                break
    return out


def fsr_events(B):
    sm, Ss = G.sessions(B); P, W, wk = G.profiles(B, Ss); ns = B.ns.to_numpy(); h, l, c = (B[x].to_numpy(float) for x in ('high', 'low', 'close'))
    adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); days = []; ren = {'PDH': 'PD_HIGH', 'PDL': 'PD_LOW'}
    for i, s in enumerate(Ss):
        A = adr.get(s['td'], np.nan); r, on = s['r'], s['on']
        if not (s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and len(r) >= 60):
            continue
        lv = {ren.get(nm, nm): float(L) for nm, _, L in G.levels_for(i, Ss, P, W, wk, h, l, c) if ren.get(nm, nm) in PRIORITY}; mr = sm[r]; o2 = on[sm[on] < 570]
        if len(o2):
            lv['ONL'], lv['ONH'] = float(l[o2].min()), float(h[o2].max())
        ib, o5 = r[mr < 630], r[mr < 575]
        if len(ib) == 60:
            lv['IB_LOW'], lv['IB_HIGH'] = float(l[ib].min()), float(h[ib].max())
        if len(o5) == 5:
            lv['OR5_LOW'], lv['OR5_HIGH'] = float(l[o5].min()), float(h[o5].max())
        days.append((pd.Timestamp(s['td']), A, lv, mr, h[r], l[r], c[r], ns[r]))
    loose = [[d for _, _, d in sweep_day(lv, mr, hh, ll, cc, A, None, False)] for _, A, lv, mr, hh, ll, cc, _ in days]; hist = []; rows = []
    for (td, A, lv, mr, hh, ll, cc, nn), cand in zip(days, loose):
        cut = float(np.percentile(hist[-TRAIL:], PCTL)) if len(hist) >= TRAIL_MIN else None
        if cut is not None:
            rows += [dict(cell='FSR', ns=int(nn[t]), trade_date=td, adr=A, s=sd, mag=dr) for t, sd, dr in sweep_day(lv, mr, hh, ll, cc, A, cut, True)]
        hist += cand
    print(f'FSR: sessions {len(days)}, loose candidates {sum(len(x) for x in loose)}, events {len(rows)}', flush=True)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- the POC rotation join (the live function, through node)
def poc_events(B):
    sm, Ss = G.sessions(B); ns = B.ns.to_numpy(); o, h, l, c, v = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close', 'volume')); adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float)))
    med = [float(np.median(h[s['a']:s['b']] - l[s['a']:s['b']])) for s in Ss]; os.makedirs(OUT, exist_ok=True); fin, fout = os.path.join(OUT, 'poc_in.jsonl'), os.path.join(OUT, 'poc_out.jsonl'); keep = {}
    with open(fin, 'w') as fh:
        for i, s in enumerate(Ss):
            A = adr.get(s['td'], np.nan)
            if not (s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and i >= 20):
                continue
            a, b = s['a'], s['b']; th = max(0.25, float(np.median(med[max(0, i - THETA_N):i]))); t = str(pd.Timestamp(s['td']).date()); keep[t] = (a, pd.Timestamp(s['td']), A)
            fh.write(json.dumps(dict(t=t, R=POC_R, mode=POC_MODE, theta=th, o=np.round(o[a:b], 2).tolist(), h=np.round(h[a:b], 2).tolist(), l=np.round(l[a:b], 2).tolist(), c=np.round(c[a:b], 2).tolist(), v=v[a:b].tolist())) + '\n')
    r = subprocess.run(['node', JS, 'poc', fin, fout], cwd=V.ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('node worker failed: ' + r.stderr[-400:])
    rows = []
    for line in open(fout):
        e = json.loads(line); a, td, A = keep[e['t']]; j = a + int(e['i']); m = int(sm[j])
        rows.append(dict(cell='POC_JOIN', ns=int(ns[j]), trade_date=td, adr=A, s=1 if e['d'] == 'UP' else -1, mag=1.0 if 570 <= m < 960 else 0.0))
    os.remove(fin); print(f'POC_JOIN: sessions {len(keep)}, events {len(rows)} ({r.stdout.strip().splitlines()[-1]})', flush=True)
    return pd.DataFrame(rows)


def live_exit(B, E, stop=0.04, minutes=60):
    """The POC join's live exit shape (described): stop `stop` x ADR20 from the next bar's open, else out at the close `minutes` bars later. Mean USD per MNQ at ADR 637.9."""
    ns = B.ns.to_numpy(); o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); i = np.searchsorted(ns, E.ns.to_numpy()) + 1; out = []
    for j, s, A in zip(i, E.s.to_numpy(), E.adr.to_numpy(float)):
        if j + minutes >= len(ns) or ns[j + minutes] - ns[j] != minutes * V.NS:
            continue
        e = o[j]; seg_adv = (e - l[j:j + minutes]) if s > 0 else (h[j:j + minutes] - e); hit = seg_adv >= stop * A
        out.append((-stop * A if hit.any() else s * (c[j + minutes - 1] - e)) / A)
    x = np.array(out); return len(x), float(2 * (x.mean() * R2.ADRS[0] - Q.COST)) if len(x) else np.nan


def screen_a():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_screenB2a.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ stitched 1-min bars', kind='EXPLORE', tests=len(CELLS_A), label='Row 318 screen B2a: POC rotation join (the live function) and the failed sweep reversal, two-sided, BH 0.10',
                                                 script='scripts/edge_plan/good_list_r2b.py', prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_screenB2a1', notes=dict(k=R2.K, horizon=R2.HZ, poc_R=POC_R)))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    B = V.frame('NQ', 'calib'); E = pd.concat([poc_events(B), fsr_events(B)], ignore_index=True); E.to_parquet(os.path.join(OUT, 'events_B2a.parquet')); res = {}
    for cn in CELLS_A:
        Z = V.rides(B, E[E.cell == cn].sort_values('ns').reset_index(drop=True), 0, R2.K, R2.HZ); Z.to_parquet(os.path.join(OUT, f'rides_{cn}.parquet')); res[cn] = R2.stat(Z)
    for cn, q in zip(CELLS_A, R2.bh([res[c]['p'] for c in CELLS_A])):
        r = res[cn]; r['q'] = q; r['survives'] = bool(q < R2.QMAX and abs(r['effect']) >= R2.FLOOR and r['halves'][0] * r['halves'][1] > 0 and r['usd']['637.9'] > 0); r['verdict'] = 'SURVIVES the screen' if r['survives'] else 'does not survive'; R2.show(cn, r)
        Z = pd.read_parquet(os.path.join(OUT, f'rides_{cn}.parquet')); print(f"   {cn} by direction (described): long n {int((Z.s == 1).sum())}, {Z[Z.s == 1].ride.mean():+.3f}; short n {int((Z.s == -1).sum())}, {Z[Z.s == -1].ride.mean():+.3f}")
    Z = pd.read_parquet(os.path.join(OUT, 'rides_POC_JOIN.parquet')); n, usd = live_exit(B, E[E.cell == 'POC_JOIN'])
    print(f"   POC_JOIN cash n {int((Z.mag == 1).sum())}, {Z[Z.mag == 1].ride.mean():+.3f}; overnight n {int((Z.mag == 0).sum())}, {Z[Z.mag == 0].ride.mean():+.3f} | live exit shape (stop 0.04 ADR20, out at 60 min): n {n}, ${usd:+.2f} per MNQ at ADR 637.9")
    json.dump(res, open(os.path.join(OUT, 'screen_B2a.json'), 'w'), indent=1, default=float)


def selftest():
    rng = np.random.default_rng(11); cases = []; mine = []
    for k in range(400):
        n = int(rng.integers(35, 90)); px = 20000 + np.cumsum(rng.normal(0, 6, n)); hi = px + rng.uniform(0.5, 6, n); lo = px - rng.uniform(0.5, 6, n); price = float(px[-1] + rng.normal(0, 3)); atr = float(rng.uniform(150, 600))
        lv = {nm: float(px[-1] + rng.normal(0, 12)) for nm in PRIORITY if rng.random() < 0.6}; et = int(rng.integers(600, 700)); blocked = [d for d in ('LONG', 'SHORT') if rng.random() < 0.15]; tight = bool(rng.random() < 0.5); cut = float(rng.uniform(0.05, 0.3)) if rng.random() < 0.8 else None
        cases.append(dict(levels=lv, bars=[dict(high=float(a), low=float(b)) for a, b in zip(hi, lo)], price=price, atr20=atr, etMin=et, blocked=blocked, cutoff=cut, tight=tight))
        r = sweep_eval(lv, hi, lo, price, atr, et, set(blocked), cut, tight, 3.0); mine.append([r[0], r[1], r[2]] if r else None)
    os.makedirs(OUT, exist_ok=True); fi, fo = os.path.join(OUT, 'fsr_cases.json'), os.path.join(OUT, 'fsr_js.json'); json.dump(cases, open(fi, 'w'))
    r = subprocess.run(['node', JS, 'fsr', fi, fo], cwd=V.ROOT, capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]; js = json.load(open(fo)); os.remove(fi); os.remove(fo)
    same = sum((a is None and b is None) or (a is not None and b is not None and a[0] == b[0] and a[1] == b[1] and abs(a[2] - b[2]) < 1e-9) for a, b in zip(mine, js)); fired = sum(x is not None for x in js)
    assert same == len(cases) and fired > 40, (same, fired)
    print(f'selftest ok: the sweep port equals the live evaluateSweepReversal on {same} of {len(cases)} random cases ({fired} of them fire)')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    selftest() if st == 'selftest' else screen_a()
