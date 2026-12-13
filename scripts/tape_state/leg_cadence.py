"""Row 448 (describe only): is there a cadence to the day's good moves? Real NQ minute days vs the same days with bars permuted within each clock
hour (keeps the intraday volatility clock, destroys sequence / timing). Prereg docs/LEG_CADENCE_PREREG_20261211.md. Logs its look first (hr-023).
Usage: scratch/.venv/bin/python scripts/tape_state/leg_cadence.py"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import tug_of_war as T
FAMILY = 'leg_cadence_20261211'; NPERM = 3


def log_look():
    look = {'family': FAMILY, 'dataWindow': 'NQ minute bars 2023-04..2026-12 (938 days), hour-permutation null', 'kind': 'EXPLORE', 'tests': 0,
            'label': 'Row 448 leg cadence: gaps, same-way odds, retrace, clock, duration vs an hour-permutation null (describe only)',
            'script': 'scripts/tape_state/leg_cadence.py', 'prereg': 'docs/LEG_CADENCE_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def legs_of(h, l, c, sec, adr):
    sw = T.zigzag(h, l, c, T.R_LEG * adr); pts = [(k, p, xi) for k, p, xi, _ in sw]
    all_legs = []
    for a, b in zip(pts[:-1], pts[1:]):
        all_legs.append({'dir': 1 if b[1] > a[1] else -1, 'size': abs(b[1] - a[1]) / adr, 's0': int(sec[a[2]]), 's1': int(sec[b[2]])})
    return all_legs


def permuted(D, rng):
    o, h, l, c, sec = D['o'], D['h'], D['l'], D['c'], D['sec']; hr = sec // 3600; idx = np.arange(len(sec))
    for g in np.unique(hr):
        m = np.nonzero(hr == g)[0]; idx[m] = rng.permutation(m)
    dh, dl_, dc = (h - o)[idx], (l - o)[idx], (c - o)[idx]
    oo = np.empty(len(sec)); oo[0] = o[0]
    for i in range(1, len(sec)): oo[i] = oo[i - 1] + dc[i - 1]
    return oo + dh, oo + dl_, oo + dc


def describe(legs_by_day):
    gaps, rests, same, retr, starts, durs, first_vs_rest = [], [], [], [], [], [], []
    for d, L in legs_by_day.items():
        good = [k for k, x in enumerate(L) if x['size'] >= T.L_FRAC]
        for a, b in zip(good[:-1], good[1:]):
            gaps.append((L[b]['s0'] - L[a]['s0']) / 60); rests.append((L[b]['s0'] - L[a]['s1']) / 60); same.append(L[b]['dir'] == L[a]['dir'])
        for k in good:
            if k + 1 < len(L): retr.append(L[k + 1]['size'] / L[k]['size'])
            durs.append((L[k]['s1'] - L[k]['s0']) / 60)
            if T.RTH0 <= L[k]['s0'] < T.RTH1: starts.append((L[k]['s0'] - T.RTH0) // 1800)
        rth_good = [L[k] for k in good if T.RTH0 <= L[k]['s0'] < T.RTH1]
        if rth_good: first_vs_rest.append((rth_good[0]['size'], len(rth_good) - 1))
    g = np.array(gaps); r = np.array(rests); rt = np.array(retr); du = np.array(durs)
    fv = pd.DataFrame(first_vs_rest, columns=['first', 'after'])
    out = {'n_good_legs': int(len(du)), 'gap_min': {'median': float(np.median(g)), 'p25': float(np.percentile(g, 25)), 'p75': float(np.percentile(g, 75)), 'cv': float(g.std() / g.mean())},
           'rest_min': {'median': float(np.median(r)), 'p25': float(np.percentile(r, 25)), 'p75': float(np.percentile(r, 75))},
           'p_next_same_way': float(np.mean(same)),
           'retrace': {'median': float(np.median(rt)), 'p25': float(np.percentile(rt, 25)), 'p75': float(np.percentile(rt, 75)),
                       'lt_0382': float(np.mean(rt < 0.382)), 'lt_05': float(np.mean(rt < 0.5)), 'lt_0618': float(np.mean(rt < 0.618)), 'gt_1': float(np.mean(rt > 1))},
           'duration_min': {'median': float(np.median(du)), 'p25': float(np.percentile(du, 25)), 'p75': float(np.percentile(du, 75))},
           'rth_start_halfhour_share': (pd.Series(starts).value_counts(normalize=True).sort_index()).round(4).to_dict(),
           'after_first_rth_leg': {'first_big (top half)': float(fv[fv['first'] >= fv['first'].median()].after.mean()), 'first_small': float(fv[fv['first'] < fv['first'].median()].after.mean())}}
    return out


def main():
    look = log_look(); print('look', look, flush=True)
    days, dl = T.load_days(); elig = [d for d in dl if not np.isnan(days[d]['adr'])]
    real = {d: legs_of(days[d]['h'], days[d]['l'], days[d]['c'], days[d]['sec'], days[d]['adr']) for d in elig}
    res = {'look_id': look, 'days': len(elig), 'real': describe(real), 'null': []}
    for p in range(NPERM):
        rng = np.random.default_rng(1000 + p); nl = {}
        for d in elig:
            h, l, c = permuted(days[d], rng); nl[d] = legs_of(h, l, c, days[d]['sec'], days[d]['adr'])
        res['null'].append(describe(nl)); print('perm', p, flush=True)
    json.dump(res, open(os.path.join(T.OUT, 'leg_cadence.json'), 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
