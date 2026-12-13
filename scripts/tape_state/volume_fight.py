"""Row 449: heavy clock-relative volume while price is stuck (a FIGHT) before a good NQ leg? Prereg docs/VOLUME_FIGHT_BEFORE_MOVE_PREREG_20261211.md.
Minute bars 2023-04..2026-12; VR15 / RR15 relative to the same session minutes of the prior 20 sessions; samples every 15 min; LEARN / CHECK as rows 446/448.
Usage: scratch/.venv/bin/python scripts/tape_state/volume_fight.py  (logs its look first, hr-023)"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import tug_of_war as T, leg_cadence as LC
FAMILY = 'volume_fight_before_move_20261211'; NS = 1380; W = 15; H = 30


def log_look():
    look = {'family': FAMILY, 'dataWindow': 'NQ minute bars 2023-04..2026-12 (LEARN 2/3, CHECK 1/3)', 'kind': 'EXPLORE', 'tests': 2,
            'label': 'Row 449 volume fight (VR15 high, RR15 low) -> good leg starts within 30 min, vs same hour; direction by fight delta',
            'script': 'scripts/tape_state/volume_fight.py', 'prereg': 'docs/VOLUME_FIGHT_BEFORE_MOVE_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def slots(D):
    s = (D['sec'] // 60).astype(int); keep = (s >= 0) & (s < NS)
    A = {k: np.full(NS, np.nan) for k in ('v', 'h', 'l', 'c', 'd')}
    for k, src in (('v', D['v']), ('h', D['h']), ('l', D['l']), ('c', D['c']), ('d', D['buy'] - D['sell'])): A[k][s[keep]] = src[keep]
    v = pd.Series(A['v']); A['vol15'] = v.rolling(W, min_periods=10).sum().to_numpy()
    A['rng15'] = (pd.Series(A['h']).rolling(W, min_periods=10).max() - pd.Series(A['l']).rolling(W, min_periods=10).min()).to_numpy()
    A['d15'] = pd.Series(A['d']).rolling(W, min_periods=10).sum().to_numpy()
    A['fh'] = pd.Series(A['h'][::-1]).rolling(H, min_periods=20).max().to_numpy()[::-1]; A['fl'] = pd.Series(A['l'][::-1]).rolling(H, min_periods=20).min().to_numpy()[::-1]
    return A


def day_t(s):
    s = pd.Series(s).dropna()
    if len(s) < 5: return {'days': int(len(s))}
    se = s.std(ddof=1) / np.sqrt(len(s)); return {'days': int(len(s)), 'mean': round(float(s.mean()), 4), 't': round(float(s.mean() / se), 2) if se > 0 else None}


def main():
    look = log_look(); print('look', look, flush=True)
    days, dl = T.load_days(); elig = [d for d in dl if not np.isnan(days[d]['adr'])]
    nL = int(round(len(elig) * 2 / 3)); learn = set(elig[:nL])
    S = {d: slots(days[d]) for d in dl}; V = np.vstack([S[d]['vol15'] for d in dl]); R = np.vstack([S[d]['rng15'] for d in dl]); pos = {d: i for i, d in enumerate(dl)}
    rows, prof = [], []
    for d in elig:
        k = pos[d]
        if k < 20: continue
        nv = np.nanmedian(V[k - 20:k], axis=0); nr = np.nanmedian(R[k - 20:k], axis=0); A = S[d]; D = days[d]; adr = D['adr']
        vr = A['vol15'] / nv; rr = A['rng15'] / nr
        legs = [x for x in LC.legs_of(D['h'], D['l'], D['c'], D['sec'], adr) if x['size'] >= T.L_FRAC]
        st = np.array([x['s0'] for x in legs]); dr = np.array([x['dir'] for x in legs])
        for s in range(W - 1, NS - H - 1, W):
            if np.isnan(vr[s]) or np.isnan(rr[s]) or np.isnan(A['fh'][s + 1]): continue
            t0 = (s + 1) * 60; m = (st >= t0) & (st < t0 + H * 60)
            c0 = A['c'][s]; cb = A['c'][s - W] if s - W >= 0 else np.nan
            rows.append({'td': d, 'part': 'LEARN' if d in learn else 'CHECK', 'sess': T.sess_of(t0), 'hour': int((t0 // 3600 + 18) % 24), 'vr': vr[s], 'rr': rr[s],
                         'd15': A['d15'][s], 'chg15': c0 - cb, 'leg': bool(m.any()), 'fwd_ret': (A['c'][s + H] - c0) / adr if not np.isnan(A['c'][s + H]) else np.nan, 'leg_dir': int(dr[m][0]) if m.any() else 0, 'fwd_rng': (A['fh'][s + 1] - A['fl'][s + 1]) / adr})
        for x in legs:          # event profile around good-leg starts
            s0 = x['s0'] // 60
            for off in (-60, -45, -30, -15, -1, 15, 30):
                j = s0 + off
                if 0 <= j < NS and not np.isnan(vr[j]): prof.append({'sess': T.sess_of(x['s0']), 'off': off, 'vr': vr[j], 'rr': rr[j]})
    df = pd.DataFrame(rows); L = df[df.part == 'LEARN']
    q = L.groupby('hour').agg(v80=('vr', lambda x: x.quantile(0.8)), v20=('vr', lambda x: x.quantile(0.2)), r50=('rr', 'median'))
    df = df.join(q, on='hour')
    df['cell'] = np.select([(df.vr >= df.v80) & (df.rr <= df.r50), (df.vr >= df.v80) & (df.rr > df.r50), df.vr <= df.v20], ['FIGHT', 'SPIKE', 'QUIET'], 'REST')
    res = {'look_id': look, 'samples': int(len(df)), 'learn': [elig[0], elig[nL - 1]], 'check': [elig[nL], elig[-1]]}
    pr = pd.DataFrame(prof); res['profile_median_vr_rr_by_offset_min'] = {s: {int(o): [round(float(x.vr.median()), 2), round(float(x.rr.median()), 2)] for o, x in g.groupby('off')} for s, g in pr.groupby('sess')}
    for part in ('LEARN', 'CHECK'):
        for sess in ('RTH', 'GLX'):
            x = df[(df.part == part) & (df.sess == sess)]; base = x[x.cell == 'REST'].groupby('hour').leg.mean(); baser = x[x.cell == 'REST'].groupby('hour').fwd_rng.mean()
            cells = {}
            for c in ('FIGHT', 'SPIKE', 'QUIET', 'REST'):
                y = x[x.cell == c].copy()
                if not len(y): continue
                y['ex'] = y.leg - y.hour.map(base); y['exr'] = y.fwd_rng - y.hour.map(baser)
                cells[c] = {'n': int(len(y)), 'p_leg_30m': round(float(y.leg.mean()), 3), 'p_leg_same_hour_rest': round(float(y.hour.map(base).mean()), 3),
                            'excess_by_day': day_t(y.groupby('td').ex.mean()), 'fwd_rng_adr': round(float(y.fwd_rng.mean()), 3), 'fwd_rng_excess_by_day': day_t(y.groupby('td').exr.mean())}
            for c in ('SPIKE', 'QUIET', 'REST'):
                g = x[(x.cell == c) & x.leg & (x.chg15 != 0)]
                if len(g):
                    hc = float((np.sign(g.chg15) == g.leg_dir).mean()); hd = float((np.sign(g.d15) == g.leg_dir).mean())
                    cells[c + '_direction'] = {'n': int(len(g)), 'leg_same_way_as_15m_price_change': round(hc, 3), 'z': round((hc - 0.5) / np.sqrt(0.25 / len(g)), 2),
                                               'leg_same_way_as_15m_delta': round(hd, 3), 'by_day': day_t(g.assign(h=(np.sign(g.chg15) == g.leg_dir).astype(float)).groupby('td').h.mean() - 0.5)}
            for c in ('SPIKE', 'FIGHT', 'QUIET', 'REST'):
                g = x[(x.cell == c) & (x.chg15 != 0)].dropna(subset=['fwd_ret'])
                if len(g):
                    g = g.assign(o=np.sign(g.chg15) * g.fwd_ret)
                    cells[c + '_causal_direction'] = {'n': int(len(g)), 'fwd30_same_way_pct': round(100 * float((g.o > 0).mean()), 1), 'oriented_fwd30_adr': round(float(g.o.mean()), 4),
                                                      'by_day': day_t(g.groupby('td').o.mean())}
            f = x[(x.cell == 'FIGHT') & x.leg & (x.d15 != 0)]
            if len(f):
                hit_d = float((np.sign(f.d15) == f.leg_dir).mean()); g = f[f.chg15 != 0]; hit_c = float((np.sign(g.chg15) == g.leg_dir).mean()) if len(g) else np.nan
                cells['FIGHT_direction'] = {'n': int(len(f)), 'leg_dir_matches_fight_delta': round(hit_d, 3), 'z_vs_50': round((hit_d - 0.5) / np.sqrt(0.25 / len(f)), 2),
                                            'leg_dir_matches_15m_price_change': round(hit_c, 3) if not np.isnan(hit_c) else None}
            res[f'{part}|{sess}'] = cells
    df.to_parquet(os.path.join(T.OUT, 'volume_fight_rows.parquet'))
    json.dump(res, open(os.path.join(T.OUT, 'volume_fight.json'), 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
