"""Tussle studio scenario sets (docs/TUSSLE_STUDIO_SCENARIOS_20261212.md, frozen 10:01 before any draw): 6 practice sets of 30 NQ RTH boxes, drawn only from
PRACTICE months, disjoint by day (also from the first 10:00 set), clock-stratified (09:45-10:59 / 11:00-12:29 / 12:30-14:30 by box set time), <= 4 per year.
Every cut-off is a trailing-252-box-day percentile (unsealed rows, before the box's own day). Writes scratch/tape_state/tussle_studio/data/<sid>/t<n>.json
(same format as the 10:00 set, built by tussle_studio_export.build_one) + data/scenarios.json. Display only: one ledger look, tests 0.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_studio_scenarios.py [--selftest]"""
import os, sys, json, hashlib, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'msm')): sys.path.insert(0, p)
import tussle_studio_export as TE, tussle_10am_es as X, tussle_inside_flow as TI, tussle_inside_looser as LO, tussle_scaled_bracket as TS  # noqa: E402
import tussle_inside_expected_move as EM  # noqa: E402  (iv_series: VXN closes, sealed days dropped)
OUT = os.path.join(TE.OUT, 'data'); SEED = 20261212; N_PER = 10; YEAR_CAP = 4; TRAIL, MINREF = 252, 40
STRATA = [(945, 1080), (1080, 1170), (1170, 1231)]                    # box set slot: 09:45-10:59, 11:00-12:29, 12:30-14:30 (slot 930 = 09:30)
SETS = [('base', 'Any box (control)'), ('level', 'Level fight'), ('open', 'Middle of nowhere'), ('fresh', 'Fresh move'), ('late', 'Stretched day'), ('vxn', 'Wide expected day')]
DESC = {'base': 'Any box that set between 9:45 and 14:30. No filter: the yardstick for the others.',
        'level': 'A prior-day high, low or close, an overnight high or low, or the 9:30 open sits in or right next to the box.',
        'open': 'No known level near the box, and price moved hard in the hour before it (the fight is a carry-on from somewhere else).',
        'fresh': 'Early in the day: little of a normal day\'s range used yet when the box set, and price not far from the 18:00 open.',
        'late': 'End of a move: most of a normal day\'s range already used when the box set.',
        'vxn': 'A day the options market expected to be wide: the prior day\'s Nasdaq volatility index in its top 30% of the past year.'}


def practice_month(td):
    return int(hashlib.md5(('tstudio-20261212|' + td[:7]).encode()).hexdigest(), 16) % 2 == 0


def trailing_pct(days, vals, q, groups=None):
    """For each row, the q-quantile of vals over rows whose day is among the TRAIL distinct days strictly before its own (same group if given); NaN if < MINREF."""
    days = np.asarray(days); vals = np.asarray(vals, float); g = np.zeros(len(days), int) if groups is None else np.asarray(groups)
    ud = np.unique(days); pos = {d: i for i, d in enumerate(ud)}; di = np.array([pos[d] for d in days]); out = np.full(len(days), np.nan)
    for gg in np.unique(g):
        m = np.flatnonzero(g == gg); order = m[np.argsort(di[m], kind='stable')]; dd = di[order]
        for i in np.unique(dd):
            lo = np.searchsorted(dd, i - TRAIL); hi = np.searchsorted(dd, i); ref = vals[order[lo:hi]]; ref = ref[np.isfinite(ref)]
            if len(ref) >= MINREF: out[order[dd == i]] = np.quantile(ref, q)
    return out


def box_table(MALL, tds, rp):
    """One row per RTH box at its set minute t0 with the scenario measures (all known at t0)."""
    rows = []
    for w in X.BE.WINS:
        H = X.unsealed(pd.read_parquet(X.path('NQ', w, 'hazard'), columns=['td', 'ep', 'sess', 'lo', 'hi', 'b', 'adr', 't', 'DAY', 'MOM60']))
        H = H[H.sess == 'RTH']; S = H.sort_values('t').groupby('ep').head(1)
        for r in S.itertuples():
            g = MALL.get(r.td); i = tds.index(r.td) if r.td in MALL else -1
            if g is None or i < 1: continue
            t0 = int(r.t); pg = MALL[tds[i - 1]]; h, l = g.h.to_numpy(), g.l.to_numpy(); sl = g.slot.to_numpy()
            ses = (sl <= t0); rng = (np.nanmax(h[ses]) - np.nanmin(l[ses])) / r.adr
            pr = pg[(pg.slot >= 930) & (pg.slot < 1320)]; on = g[g.slot < 930]
            lv = [pr.h.max(), pr.l.min(), pr.c.iloc[-1] if len(pr) else np.nan, on.h.max(), on.l.min(), g[g.slot == 930].o.iloc[0]]
            near = any(np.isfinite(x) and r.lo - r.b <= x <= r.hi + r.b for x in lv)
            rows.append({'win': w, 'td': r.td, 'ep': r.ep, 't0': t0, 'rng': rng, 'aday': abs(r.DAY), 'amom': abs(r.MOM60), 'level': near})
    B = pd.DataFrame(rows).sort_values(['td', 't0']).reset_index(drop=True); bucket = (B.t0 - 930) // 30
    B['rng35'] = trailing_pct(B.td, B.rng, 0.35, bucket); B['rng75'] = trailing_pct(B.td, B.rng, 0.75, bucket); B['day50'] = trailing_pct(B.td, B.aday, 0.50, bucket)
    B['mom60'] = trailing_pct(B.td, B.amom, 0.60)
    iv = EM.iv_series('NQ'); ivd = iv.index.to_numpy(); ivv = iv.to_numpy(); prev_iv, iv70 = [], []
    for td in B.td:
        k = np.searchsorted(ivd, td) - 1                                    # prior trading day's close (known before 09:30)
        if k < MINREF: prev_iv.append(np.nan); iv70.append(np.nan); continue
        prev_iv.append(ivv[k]); iv70.append(np.quantile(ivv[max(0, k - TRAIL):k], 0.70))   # its trailing 252 closes before it
    B['iv'] = prev_iv; B['iv70'] = iv70
    B['practice'] = B.td.map(practice_month); B = B[~B.td.isin(rp)]
    return B


def members(B, sid):
    if sid == 'base': return np.ones(len(B), bool)
    if sid == 'level': return B.level.to_numpy()
    if sid == 'open': return (~B.level & (B.amom >= B.mom60)).to_numpy()
    if sid == 'fresh': return ((B.rng <= B.rng35) & (B.aday <= B.day50)).to_numpy()
    if sid == 'late': return (B.rng >= B.rng75).to_numpy()
    if sid == 'vxn': return (B.iv >= B.iv70).to_numpy()
    raise ValueError(sid)


def draw(B, used_days):
    picks = {}
    for si, (sid, _) in enumerate(SETS):
        rng = np.random.default_rng(SEED + si); C = B[members(B, sid) & B.practice.to_numpy() & B.t0.between(STRATA[0][0], STRATA[-1][1] - 1).to_numpy()]
        C = C.iloc[rng.permutation(len(C))]; got = []; peryear = {}
        for a, z in STRATA:
            n = 0
            for r in C[(C.t0 >= a) & (C.t0 < z)].itertuples():
                if n >= N_PER: break
                if r.td in used_days or peryear.get(r.td[:4], 0) >= YEAR_CAP: continue
                got.append(r); used_days.add(r.td); peryear[r.td[:4]] = peryear.get(r.td[:4], 0) + 1; n += 1
        picks[sid] = got; print(sid, 'pool', len(C), 'drawn', len(got), flush=True)
    return picks


def selftest():
    ok = []
    d = np.array(['a'] * 50 + ['b'] * 50 + ['c'] * 10); v = np.r_[np.arange(50), np.arange(50) + 100, np.zeros(10)]
    p = trailing_pct(d, v, 0.5); ok.append(('day a has no history -> NaN', np.isnan(p[:50]).all()))
    ok.append(('day b uses only day a (median 24.5)', np.allclose(p[50:100], 24.5)))
    ok.append(('day c uses days a and b', np.allclose(p[100:], np.quantile(v[:100], 0.5))))
    ok.append(('month split is deterministic and about half', abs(np.mean([practice_month(f'{y}-{m:02d}-01') for y in range(2016, 2027) for m in range(1, 13)]) - 0.5) < 0.15))
    for nm, x in ok: print('PASS' if x else 'FAIL', nm)
    return all(x for _, x in ok)


def main():
    if not selftest(): sys.exit(1)
    look = {'family': 'tussle_inside_flow_20261211', 'dataWindow': 'row-453 v2 NQ RTH boxes 2016-10..2026-12 minus sealed, minus picker days, PRACTICE months only', 'kind': 'EXPLORE', 'tests': 0,
            'label': 'Tussle studio scenario sets: 6 x 30 practice boxes (base, level fight, middle of nowhere, fresh move, stretched day, wide expected day); display only, practice/test month split frozen in the design note',
            'script': 'scripts/tape_state/tussle_studio_scenarios.py', 'prereg': 'docs/TUSSLE_STUDIO_SCENARIOS_20261212.md', 'claimSlug': 'tussle_inside_flow_20261211'}
    print('look', subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1], flush=True)
    rp = X.BE.picker_days(); qt = LO.qtabs('NQ'); MALL = {}
    for w in X.BE.WINS: MALL.update({td: g.sort_values('slot') for td, g in pd.read_parquet(X.path('NQ', w, 'minutes')).groupby('td')})
    tds = sorted(MALL); B = box_table(MALL, tds, rp); print('boxes', len(B), 'practice', int(B.practice.sum()), flush=True)
    S = json.load(open(TE.SHOWN)); used = set(S.get('ten', [])); assert len(used) == 30, 'run tussle_studio_export.py first (10:00 set days)'
    picks = draw(B, used); cache = {}; meta = []
    for sid, name in SETS:
        os.makedirs(os.path.join(OUT, sid), exist_ok=True); days = []
        for n, r in enumerate(picks[sid], 1):
            if r.win not in cache:
                H = X.unsealed(pd.read_parquet(X.path('NQ', r.win, 'hazard'), columns=['td', 'ep', 'sess', 'lo', 'hi', 'H', 'b', 'adr', 't', 'y'] + TI.FL))
                K = pd.read_parquet(X.path('NQ', r.win, 'breaks'), columns=['ep', 'j', 'dir']); M = pd.read_parquet(X.path('NQ', r.win, 'minutes')); cache[r.win] = (H, K, M)
            H, K, M = cache[r.win]; Dd = TS.mk_days(M[M.td == r.td])
            it, _ = TE.build_one(r.ep, H, K, qt, Dd, rp, MALL, tds); it['n'] = n; days.append(r.td)
            json.dump(it, open(os.path.join(OUT, sid, f't{n}.json'), 'w'), separators=(',', ':'))
        TE.record_shown(sid, days); meta.append({'id': sid, 'name': name, 'desc': DESC[sid], 'n': len(days)}); print(sid, 'written', len(days), flush=True)
    json.dump({'sets': [{'id': 'ten', 'name': '10:00 hour (first set)', 'desc': 'The first set: random boxes live between 10:00 and 10:59.', 'n': 30}] + meta}, open(os.path.join(OUT, 'scenarios.json'), 'w'), indent=1)


if __name__ == '__main__':
    selftest() if '--selftest' in sys.argv else main()
