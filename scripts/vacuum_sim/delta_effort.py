"""Delta effort behind a liquidity-pull move (prereg docs/DELTA_EFFORT_LIQUIDITY_PULL_PREREG_20261124.md; Hydrogen High J62 design).
Stages:  test                         synthetic checks of the feature / stats helpers (no outcomes)
         explore   (LOOK_ID=<id>)     stage A on explore 2023-04..2025-05-16, 4 counted tests
         forward   (LOOK_ID=<id>)     stage B on 2026-06-15..2026-11-13, only if stage A recorded a LEAD (refuses otherwise)
Onsets and exits are the live rule's own code (unified_exit_lock.session_onsets / sim_vac, hr-022)."""
import os, sys, glob, json, math, collections
import numpy as np
from scipy.stats import rankdata
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import unified_exit_lock as U
Fm, v2 = U.Fm, U.v2
ROOT = Fm.ROOT; OUT = os.path.join(ROOT, 'scratch', 'delta_effort_20261124'); os.makedirs(OUT, exist_ok=True)
K, PRIOR, MIN_POOL, TERC_N, B, SEED, PERM = 10, 20, 200, 600, 10000, 20261124, 1000
FWD_LO, FWD_HI, BOUNDARY = '2026-06-15', '2026-11-13', '2026-10-11'


def window_sum(x, k=K):
    cs = np.r_[0.0, np.cumsum(x, dtype=float)]; out = np.full(len(x), np.nan); out[k - 1:] = cs[k:] - cs[:-k]; return out


def effort_series(P, roc):
    """e_t = sign(roc_t) x sum(ask-bid) / sum(v) over t-9..t; NaN where roc is 0 / NaN or volume is 0."""
    d = window_sum(P['ask'] - P['bid']); v = window_sum(P['v']); sg = np.sign(np.nan_to_num(roc))
    e = np.where((v > 0) & (sg != 0), sg * d / np.where(v > 0, v, 1.0), np.nan); return e


def track_masks(en, n0, close):
    idx = np.arange(len(en)); cur = idx >= n0
    return {'GBX': cur & (en <= Fm.OPEN), 'RTH': cur & (en > Fm.OPEN) & (en <= close)}


def hours_near(h):
    return {(h - 1) % 24, h % 24, (h + 1) % 24}


def tod_z(val, hour, hist):
    """hist: list of (hours array, e array) for the prior sessions of the track."""
    if len(hist) < PRIOR: return None
    near = hours_near(hour); pool = np.concatenate([e[np.isin(hh, list(near))] for hh, e in hist[-PRIOR:]])
    pool = pool[~np.isnan(pool)]
    if len(pool) < MIN_POOL: return None
    sd = pool.std()
    return float((val - pool.mean()) / sd) if sd > 0 else None


def sessions_from(files):
    """explore_sessions() logic over an explicit file list (forward stage); same priors / continuous join / feats."""
    hist = {'RTH': [], 'GBX': []}; prevS = None
    for p in files:
        S = Fm.load_full(p)
        if S is None: continue
        tsp = Fm.track_split(S); close = Fm.EARLY_CLOSE if S['date'] in Fm.EARLY else Fm.CLOSE; prs = {}
        for name in ('RTH', 'GBX'):
            prev = hist[name][-Fm.K_PRIOR:]
            if len(prev) >= Fm.K_PRIOR: prs[name] = Fm.priors_of(prev)
        if len(prs) == 2:
            P, n0, reset = v2.continuous(prevS, S); Fm.L_ROC = 10; F = v2.feats(P, n0, reset, prs, close)
            yield dict(date=S['date'], P=P, n0=n0, reset=reset, F=F, close=close)
        for name, T in tsp.items(): hist[name].append(T)
        prevS = S


def collect(sess_iter):
    hist = {'RTH': [], 'GBX': []}; rows = []; dropped = collections.Counter(); nsess = 0
    for X in sess_iter:
        nsess += 1; P, n0, F, close = X['P'], X['n0'], X['F'], X['close']; roc = F['roc']
        e = effort_series(P, roc); dsum = window_sum(P['ask'] - P['bid']); vsum = window_sum(P['v']); hr = Fm.hour_et(P['en'])
        cumd = np.cumsum(np.where(np.arange(len(e)) >= n0, P['ask'] - P['bid'], 0.0))
        for o in U.session_onsets(X['date'], P, n0, F, close):
            a, s, tr = o['a'], o['s'], o['pop'][2:]
            if not (vsum[a] > 0): dropped['no_volume'] += 1; continue
            eff = s * dsum[a] / vsum[a]; z = tod_z(eff, int(hr[a]), hist[tr])
            if z is None: dropped[f'no_prior_{tr}'] += 1; continue
            O, H, L, C = o['o'], o['h'], o['l'], o['c']; net = U.sim_vac(O, H, L, C, o['ei'], o['last'], s, o['sd'])[0]
            extra = {}
            for Hh in (10, 60):
                extra[f'net_h{Hh}'] = 2.0 * U.sim_vac(O, H, L, C, o['ei'], min(a + Hh, o['flat']), s, o['sd'])[0]
            rows.append(dict(date=X['date'], track=tr, a=int(a), s=s, effort=float(eff), z=z, net=2.0 * net, with_day=bool(s * cumd[a] > 0), **extra))
        m = track_masks(P['en'], n0, close)
        for tr in ('RTH', 'GBX'):
            hist[tr].append((hr[m[tr]], e[m[tr]])); hist[tr] = hist[tr][-PRIOR:]
        if nsess % 50 == 0: print(f'  {nsess} sessions, {len(rows)} onsets', flush=True)
    return rows, dropped, nsess


def terciles(rows):
    """causal: cutoffs from the previous TERC_N onsets of the same track; rows in time order."""
    for tr in ('RTH', 'GBX'):
        R = [r for r in rows if r['track'] == tr]
        for i, r in enumerate(R):
            if i < TERC_N: r['terc'] = None; continue
            prev = np.array([x['z'] for x in R[i - TERC_N:i]]); q1, q2 = np.quantile(prev, [1 / 3, 2 / 3])
            r['terc'] = 0 if r['z'] <= q1 else (2 if r['z'] > q2 else 1)


def spearman(x, y):
    if len(x) < 3: return np.nan
    return float(np.corrcoef(rankdata(x), rankdata(y))[0, 1])


def t2_stat(R):
    lo = [r['net'] for r in R if r['terc'] == 0]; hi = [r['net'] for r in R if r['terc'] == 2]
    return (sum(lo) / len(lo) - sum(hi) / len(hi)) if lo and hi else np.nan


def boot(R, fn, rng):
    by = collections.defaultdict(list)
    for r in R: by[r['date']].append(r)
    days = list(by); vals = np.empty(B)
    for b in range(B):
        pick = rng.integers(0, len(days), len(days)); vals[b] = fn([x for i in pick for x in by[days[i]]])
    vals = vals[~np.isnan(vals)]; return vals


def perm(R, key, fn, rng):
    by = collections.defaultdict(list)
    for r in R: by[r['date']].append(r)
    out = np.empty(PERM)
    for b in range(PERM):
        S = []
        for d, g in by.items():
            lab = [x[key] for x in g]; rng.shuffle(lab); S += [{**x, key: l} for x, l in zip(g, lab)]
        out[b] = fn(S)
    return out[~np.isnan(out)]


def run_tests(rows, label):
    res = {}; rng = np.random.default_rng(SEED)
    for tr in ('RTH', 'GBX'):
        R = [r for r in rows if r['track'] == tr]; Rt = [r for r in R if r['terc'] is not None]
        if not R: res[tr] = {'n': 0}; continue
        dates = sorted({r['date'] for r in R}); mid = dates[len(dates) // 2]
        f1 = lambda S: spearman([x['z'] for x in S], [x['net'] for x in S]); f2 = t2_stat
        out = {'n': len(R), 'days': len(dates), 'n_tercile_classified': len(Rt), 'mean_all': round(float(np.mean([r['net'] for r in R])), 2)}
        for name, fn, pop, key in (('T1_spearman', f1, R, 'z'), ('T2_free_minus_heavy', f2, Rt, 'terc')):
            est = fn(pop); bt = boot(pop, fn, rng); se = float(bt.std())
            p = float(2 * min(np.mean(bt <= 0), np.mean(bt >= 0)))
            hA = fn([x for x in pop if x['date'] < mid]); hB = fn([x for x in pop if x['date'] >= mid])
            pl = perm(pop, key, fn, rng)
            out[name] = {'est': round(est, 4 if name.startswith('T1') else 2), 'mde80': round(2.80 * se, 4 if name.startswith('T1') else 2),
                         'ci95': [round(float(np.percentile(bt, 2.5)), 4), round(float(np.percentile(bt, 97.5)), 4)], 'p_two': round(p, 4),
                         'halfA': round(hA, 4), 'halfB': round(hB, 4), 'placebo_abs_p95': round(float(np.percentile(np.abs(pl), 95)), 4)}
        T = {k: [r for r in Rt if r['terc'] == k] for k in (0, 1, 2)}
        byday = lambda S: collections.Counter({d: 0 for d in []})
        terc = {}
        for k, nm in ((0, 'free_running'), (1, 'middle'), (2, 'heavy_effort')):
            S = T[k]
            if not S: continue
            pn = np.array([x['net'] for x in S]); dd = collections.defaultdict(float)
            for x in S: dd[x['date']] += x['net']
            top5 = sum(sorted(dd.values(), reverse=True)[:5]); tot = pn.sum()
            terc[nm] = {'n': len(S), 'mean': round(float(pn.mean()), 2), 'median': round(float(np.median(pn)), 2), 'wr': round(float((pn > 0).mean()), 3),
                        'hold10_mean': round(float(np.mean([x['net_h10'] for x in S])), 2), 'hold60_mean': round(float(np.mean([x['net_h60'] for x in S])), 2),
                        'top5_days_share': round(top5 / tot, 2) if tot > 0 else None,
                        'with_day_mean': round(float(np.mean([x['net'] for x in S if x['with_day']])), 2) if any(x['with_day'] for x in S) else None,
                        'against_day_mean': round(float(np.mean([x['net'] for x in S if not x['with_day']])), 2) if any(not x['with_day'] for x in S) else None}
        out['terciles_descriptive'] = terc
        wd = [r['net'] for r in R if r['with_day']]; ad = [r['net'] for r in R if not r['with_day']]
        out['session_context_descriptive'] = {'with_day_n': len(wd), 'with_day_mean': round(float(np.mean(wd)), 2) if wd else None, 'against_day_n': len(ad), 'against_day_mean': round(float(np.mean(ad)), 2) if ad else None}
        res[tr] = out
    # Holm across the 4 counted tests
    ps = [(tr, t, res[tr][t]['p_two']) for tr in ('RTH', 'GBX') if res[tr].get('n') for t in ('T1_spearman', 'T2_free_minus_heavy')]
    ps.sort(key=lambda x: x[2]); m = len(ps); prev = 0.0
    for i, (tr, t, p) in enumerate(ps):
        adj = min(1.0, max(prev, (m - i) * p)); prev = adj; res[tr][t]['holm_p'] = round(adj, 4)
    for tr in ('RTH', 'GBX'):
        if not res[tr].get('n'): continue
        for t in ('T1_spearman', 'T2_free_minus_heavy'):
            x = res[tr][t]; same = (x['halfA'] > 0) == (x['halfB'] > 0) == (x['est'] > 0)
            tc = res[tr]['terciles_descriptive']; better = (tc.get('free_running', {}).get('mean', -1) if x['est'] > 0 else tc.get('heavy_effort', {}).get('mean', -1))
            x['LEAD'] = bool(x['holm_p'] < 0.10 and same and abs(x['est']) > x['placebo_abs_p95'] and better > 0)
    res['label'] = label; return res


def unit_tests():
    x = np.arange(1.0, 13.0); ws = window_sum(x, 10); assert np.isnan(ws[8]) and ws[9] == 55.0 and ws[11] == 75.0
    P = {'ask': np.full(12, 400.0), 'bid': np.full(12, 100.0), 'v': np.full(12, 500.0)}; roc = np.full(12, 5.0); roc[-1] = -5.0
    e = effort_series(P, roc); assert abs(e[10] - 0.6) < 1e-12 and abs(e[11] + 0.6) < 1e-12 and np.isnan(e[5])
    hist = [(np.array([10, 10, 11, 14]), np.array([0.0, 0.2, 0.4, 9.0]))] * PRIOR
    assert tod_z(0.2, 10, hist[:5]) is None
    globals()['MIN_POOL'] = 10; z = tod_z(0.4, 10, hist); pool = np.tile([0.0, 0.2, 0.4], PRIOR); assert abs(z - (0.4 - pool.mean()) / pool.std()) < 1e-12; globals()['MIN_POOL'] = 200
    assert abs(spearman([1, 2, 3, 4], [10, 20, 30, 40]) - 1) < 1e-12
    R = [dict(terc=0, net=10.0), dict(terc=0, net=20.0), dict(terc=2, net=-5.0), dict(terc=1, net=99.0)]; assert t2_stat(R) == 20.0
    print('UNIT TESTS: ALL PASS')


def main(stage):
    if stage == 'test': return unit_tests()
    assert os.environ.get('LOOK_ID'), 'log the look first (hr-023)'
    if stage == 'explore':
        rows, dropped, ns = collect(U.explore_sessions()); assert all(r['date'] <= Fm.LAST_EXPLORE for r in rows)
    else:
        prev = json.load(open(os.path.join(OUT, 'explore_result.json')))
        leads = [(tr, t) for tr in ('RTH', 'GBX') for t in ('T1_spearman', 'T2_free_minus_heavy') if prev.get(tr, {}).get(t, {}).get('LEAD')]
        assert leads, 'stage A recorded no LEAD: no forward read (prereg)'
        src = {}
        for pat in ('scratch/volbars500_holdout_20261103/*.bars.tsv', 'scratch/amt_tell_live/*.split.bars.tsv', 'scratch/argon_vacuum_live/priors/*.bars.tsv'):
            for p in glob.glob(os.path.join(ROOT, pat)):
                d = os.path.basename(p)[:10]
                if FWD_LO <= d <= FWD_HI and d != '2026-11-06': src.setdefault(d, p)
        assert min(src) >= FWD_LO, 'sealed window guard'
        rows, dropped, ns = collect(sessions_from([src[d] for d in sorted(src)]))
    terciles(rows)
    res = run_tests(rows, stage); res.update(look_id=int(os.environ['LOOK_ID']), sessions=ns, dropped=dict(dropped))
    if stage == 'forward':
        res['periods'] = {}
        for nm, f in (('before_' + BOUNDARY, lambda r: r['date'] < BOUNDARY), ('after_' + BOUNDARY, lambda r: r['date'] > BOUNDARY)):
            sub = [r for r in rows if f(r)]
            res['periods'][nm] = {tr: {'n': len([r for r in sub if r['track'] == tr]), 'T2': t2_stat([r for r in sub if r['track'] == tr and r['terc'] is not None]),
                                       'spearman': spearman([r['z'] for r in sub if r['track'] == tr], [r['net'] for r in sub if r['track'] == tr])} for tr in ('RTH', 'GBX')}
    json.dump(rows, open(os.path.join(OUT, f'{stage}_rows.json'), 'w'))
    json.dump(res, open(os.path.join(OUT, f'{stage}_result.json'), 'w'), indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x))
    print(json.dumps(res, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))


if __name__ == '__main__':
    main(sys.argv[1])
