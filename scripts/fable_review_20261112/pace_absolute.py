"""Prereg amendment A42 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12: "the same reason the liquidity pull struggled on slow days is the same reason it struggles
in Globex too"; the user revives the retired pace idea in a new form): ABSOLUTE tape speed at the trigger (median seconds of the last 10 bars), FAST / SLOW by the rolling tercile of the
previous 300 onsets of both tracks pooled. 2 counted tests, Holm 0.10. Explore only (<= 2025-05-16). Stages: test | count (speeds only, no outcome) | run (logs one look first).
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/pace_absolute.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
SEED = 20261112; DRAWS = 10000; WIN = 300; K = 10; LAST = '2025-05-16'; OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')


def speed(dur, a, k=K):
    """median duration (s) of the k bars ending at the signal bar a (known at the trigger)."""
    return float(np.median(dur[max(0, a - k + 1):a + 1]))

def rolling_class(sp, win=WIN):
    """'FAST' below the rolling 1/3 quantile of the previous win values, 'SLOW' above the 2/3 quantile, 'MID' between, None in warm-up."""
    out = [None] * len(sp)
    for i in range(win, len(sp)):
        lo, hi = np.quantile(sp[i - win:i], [1 / 3, 2 / 3]); out[i] = 'FAST' if sp[i] < lo else ('SLOW' if sp[i] > hi else 'MID')
    return out

def boot(dates, v, draws=DRAWS, seed=SEED):
    ud = np.array(sorted(set(dates))); k = np.searchsorted(ud, dates); s = np.bincount(k, weights=v, minlength=len(ud)); n = np.bincount(k, minlength=len(ud)).astype(float)
    pick = np.random.default_rng(seed).integers(0, len(ud), (draws, len(ud))); return s[pick].sum(1) / n[pick].sum(1)

def run_tests():
    d = np.array([5, 5, 5, 100, 1, 2, 3, 4, 5, 6, 7.0]); assert speed(d, 10, 3) == 6.0 and speed(d, 1, 10) == 5.0
    sp = np.r_[np.arange(300, dtype=float), [10.0, 150.0, 290.0]]; c = rolling_class(sp)
    assert c[299] is None and c[300] == 'FAST' and c[301] == 'MID' and c[302] == 'SLOW', c[300:]
    print('unit tests: all pass')

def collect(with_outcome):
    import unified_exit_lock as U
    rows = []
    for e in U.vacuum_onsets():
        if e['date'] > LAST: continue
        r = dict(date=e['date'], track=e['pop'][2:], s=e['s'], en=float(e['en'][e['a']]), sp=speed(e['dur'], e['a']))
        if with_outcome: r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0]
        rows.append(r)
    D = pd.DataFrame(rows).sort_values(['date', 'track', 'en'], kind='stable')
    D['abs_t'] = pd.to_datetime(D.date) - pd.Timedelta(hours=6) + pd.to_timedelta(D.en, unit='s')   # bar end on one clock (18:00 of the previous day + en)
    D = D.sort_values('abs_t', kind='stable').reset_index(drop=True); D['cls'] = rolling_class(D.sp.values); return D

def holm(ps):
    o = np.argsort(ps); adj = np.empty(len(ps)); mx = 0.0
    for r_, i in enumerate(o): mx = max(mx, min(1.0, ps[i] * (len(ps) - r_))); adj[i] = mx
    return adj

def nb5(df, v):
    best = pd.Series(v).groupby(df.date.values).sum().sort_values(ascending=False).index[:5]; return v[~df.date.isin(best).values]

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    D = collect(st == 'run'); S = D[D.cls.notna()]
    print(f'onsets {len(D)} (scored {len(S)}) | RTH {int((D.track == "RTH").sum())}, GBX {int((D.track == "GBX").sum())} | median speed RTH {D[D.track == "RTH"].sp.median():.1f} s, GBX {D[D.track == "GBX"].sp.median():.1f} s')
    print('  class share by track (FAST / MID / SLOW): ' + ', '.join(f"{t} " + '/'.join(str(int(((S.track == t) & (S.cls == c)).sum())) for c in ('FAST', 'MID', 'SLOW')) for t in ('RTH', 'GBX')))
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'pace_absolute_20261112', dataWindow: '2023-04..2025-05-16 explore', kind: 'EXPLORE', tests: 2, label: 'A42 absolute tape speed: FAST minus SLOW pooled (T33a), Globex FAST net (T33b)', script: 'scripts/fable_review_20261112/pace_absolute.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A42', claimSlug: 'fable_pace_absolute_20261112', ref: 'pace_absolute_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D.to_csv(os.path.join(OUT, 'pace_absolute_events.csv'), index=False)
    F, Sl = S[S.cls == 'FAST'], S[S.cls == 'SLOW']; GF = F[F.track == 'GBX']; ud = sorted(S.date.unique()); mid = ud[len(ud) // 2]
    ma = boot(F.date.values, F.net.values) - boot(Sl.date.values, Sl.net.values, seed=SEED + 1); pa = float(np.mean(ma <= 0))
    mb = boot(GF.date.values, GF.net.values); pb = float(np.mean(mb <= 0)); adj = holm(np.array([pa, pb]))
    ha = [F[F.date < mid].net.mean() - Sl[Sl.date < mid].net.mean(), F[F.date >= mid].net.mean() - Sl[Sl.date >= mid].net.mean()]; na = nb5(F, F.net.values).mean() - Sl.net.mean()
    hb = [GF[GF.date < mid].net.mean(), GF[GF.date >= mid].net.mean()]; nbb = nb5(GF, GF.net.values).mean()
    print(f'\nCOUNTED T33a (FAST minus SLOW, both tracks, points): {F.net.mean() - Sl.net.mean():+.2f} [90%: {np.percentile(ma, 5):+.2f}, {np.percentile(ma, 95):+.2f}] p {pa:.4f} Holm {adj[0]:.4f} | FAST {F.net.mean():+.2f} (N {len(F)}), SLOW {Sl.net.mean():+.2f} (N {len(Sl)}) | halves {ha[0]:+.2f} / {ha[1]:+.2f} | FAST without its 5 best days minus SLOW {na:+.2f} | MDE {2.12 * ma.std():.2f} | LEAD {bool(adj[0] < 0.10 and min(ha) > 0 and na > 0)}')
    print(f'COUNTED T33b (Globex FAST mean net, points): {GF.net.mean():+.2f} [90%: {np.percentile(mb, 5):+.2f}, {np.percentile(mb, 95):+.2f}] (N {len(GF)} on {GF.date.nunique()} nights) p {pb:.4f} Holm {adj[1]:.4f} | halves {hb[0]:+.2f} / {hb[1]:+.2f} | without 5 best nights {nbb:+.2f} | MDE {2.12 * mb.std():.2f} | LEAD {bool(adj[1] < 0.10 and min(hb) > 0 and nbb > 0)}')
    q = np.quantile(S.sp, [0.2, 0.4, 0.6, 0.8]); S = S.assign(qn=np.searchsorted(q, S.sp.values) + 1)
    print('\nDESCRIPTIVE net by pooled speed quintile (1 = fastest; cuts ' + ', '.join(f'{x:.0f}' for x in q) + ' s):')
    for t in ('RTH', 'GBX'):
        print(f'  {t}: ' + ', '.join(f'Q{k} {S[(S.track == t) & (S.qn == k)].net.mean():+.2f} ({int(((S.track == t) & (S.qn == k)).sum())})' for k in range(1, 6)))
    print('  Globex minus RTH inside each quintile: ' + ', '.join(f'Q{k} {S[(S.track == "GBX") & (S.qn == k)].net.mean() - S[(S.track == "RTH") & (S.qn == k)].net.mean():+.2f}' for k in range(1, 6)) + f' | overall {S[S.track == "GBX"].net.mean() - S[S.track == "RTH"].net.mean():+.2f}')
    for t in ('RTH', 'GBX'):
        print(f'  {t} FAST / MID / SLOW: ' + ' / '.join(f'{S[(S.track == t) & (S.cls == c)].net.mean():+.2f}' for c in ('FAST', 'MID', 'SLOW')))

if __name__ == '__main__': main()
