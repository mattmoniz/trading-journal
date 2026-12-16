"""Row 603: cross-market reads on announcement days. Prereg docs/RELEASE_CROSS_PREREG_20261215.md (frozen 2026-12-15 ~20:55 ET).
Part A (counted): signal from a rates / FX / metals / crude market (ZN 6E 6J GC SI CL), trade in NQ / ES / RTY, 5 signal windows x 17 reports = 1,530 cells,
run through release_windows.run_all UNCHANGED (its per-cell values swapped for cross-market ones built with the real window_values / xs, hr-022).
Part B (descriptive): overlap (correlation of per-date net $) among the 146 paper cells -> independent bets.
  selftest   synthetic check of the cross construction
  run        Part A (needs RELEASE_CROSS_LOOK_ID)
  overlap    Part B (needs RELEASE_CROSS_OVERLAP_LOOK_ID)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_cross.py <stage>"""
import json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan'))
import release_grid as RG  # noqa: E402
import release_windows as RW  # noqa: E402
import release_ism as RI  # noqa: E402
import release_more as RM  # noqa: E402   registers FOMC_MIN / PHILLY clocks (Part B only)

SIG = ['ZN', '6E', '6J', 'GC', 'SI', 'CL']; TGT = ['NQ', 'ES', 'RTY']; WIN = ['UNWIND', 'AFTER_1H', 'AFTER_2H', 'REST_OF_DAY', 'NEXT_DAY']
REAL_MARKETS = list(RG.MARKETS); AX = RG.AX


def raw_values(roots, clocks):
    """V[(root, clock, window)] = (sig, en, ex, adr) on AX, from the real release_windows.window_values (same sessions / days as collect)."""
    V = {}
    for root in roots:
        df = RG.load_bars(root, ['open', 'high', 'low', 'close']); A = RG.adr20(df); B = RG.Bars(df)
        sess = pd.DatetimeIndex(sorted(df.trade_date.unique())); sess = sess[sess.dayofweek < 5]
        for clock in clocks:
            for w, arrs in RW.window_values(B, A, sess, clock, sess).items():
                V[(root, clock, w)] = tuple(pd.Series(a, index=sess).reindex(AX).to_numpy(float) for a in arrs)
        del df, B; print('loaded', root, flush=True)
    return V


def cross(V, a, b, clock, w):
    sig = V[(a, clock, w)][0]; _, en, ex, adr = V[(b, clock, w)]; return RW.xs(sig, en, ex, adr)


def selftest():
    ok = []
    def chk(n, c): ok.append(bool(c)); print('PASS' if c else 'FAIL', n)
    nan = np.nan
    V = {('ZN', '08:30', 'AFTER_1H'): (np.array([1.0, -2.0, 0.0, nan]), np.zeros(4), np.zeros(4), np.ones(4)),
         ('NQ', '08:30', 'AFTER_1H'): (np.array([-5.0, -5.0, -5.0, 1.0]), np.array([100.0, 100, 100, 100]), np.array([110.0, 110, 110, 110]), np.array([10.0, 10, 10, 10]))}
    x, p = cross(V, 'ZN', 'NQ', '08:30', 'AFTER_1H')
    chk('trade side follows the SIGNAL market (ZN up -> NQ +10 pts; ZN down -> -10)', p[0] == 10 and p[1] == -10)
    chk('a zero or missing signal is no trade (NaN)', np.isnan(p[2]) and np.isnan(p[3]))
    chk('x = pts / the TRADED market ADR', x[0] == 1.0)
    chk('1,530 cells', 17 * len(SIG) * len(TGT) * len(WIN) == 1530)
    print(f'selftest: {sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


def run():
    look = os.environ.get('RELEASE_CROSS_LOOK_ID') or sys.exit('refused: RELEASE_CROSS_LOOK_ID not set')
    reports = list(RG.REPORTS) + ['ISM_M', 'ISM_S']; clocks = sorted({RG.CLOCK[r] for r in reports})
    V = raw_values(SIG + TGT, clocks)
    pseudo = [f'{b}<{a}' for b in TGT for a in SIG]
    for p in pseudo: RG.SPECS[p] = RG.SPECS[p.split('<')[0]]   # dollars and cost of the TRADED market

    def cross_collect(cells, clk):
        X = {}
        for r in reports:
            c = RG.CLOCK[r]
            for b in TGT:
                for a in SIG:
                    for w in WIN: X[(r, f'{b}<{a}', w)] = cross(V, a, b, c, w)
            s, en, ex, adr = V[('ES', c, 'PRE_2H')]; X[(r, 'ES', 'PRE_2H')] = RW.xs(s, en, ex, adr)   # run_all's ES-data guard for the null pool
        return X
    RW.collect = cross_collect; RG.MARKETS = pseudo
    try:
        RW.run_all(cal=RI.calendar(), reports=reports, out_name='release_cross', seed_tag=603, look=look, windows=WIN)
    finally:
        RG.MARKETS = REAL_MARKETS


def overlap():
    look = os.environ.get('RELEASE_CROSS_OVERLAP_LOOK_ID') or sys.exit('refused: RELEASE_CROSS_OVERLAP_LOOK_ID not set')
    cells = []
    for f in ('release_windows_trial_cells_20261215', 'release_ism_trial_cells_20261215', 'release_overnight_trial_cells_20261215', 'release_more_trial_cells_20261215'):
        cells += json.load(open(os.path.join(ROOT, 'scripts', 'edge_plan', 'data', f + '.json')))['cells']
    calA, calB = RI.calendar(), RM.calendar(); clocks = sorted({RG.CLOCK[c['report']] for c in cells})
    V = raw_values(sorted({c['root'] for c in cells}), clocks); chk_per = AX > RG.PICK_END; S = {}
    for c in cells:
        cal = calB if c['report'] in RM.NEW else calA; dates = set(pd.to_datetime(cal.date[cal.report == c['report']]))
        rep = AX.isin(list(dates)) & chk_per; s, en, ex, adr = V[(c['root'], RG.CLOCK[c['report']], c['window'])]
        d = 1.0 if c['dir'] in ('LONG', 'WITH') else -1.0; _, pts = RW.xs(s, en, ex, adr); sp = RG.SPECS[c['root']]
        usd = np.where(rep, d * pts * sp['usd'] - sp['cost'], np.nan); S[c['key']] = usd
        if abs(np.nanmean(usd) - c['usd_trade']) > 0.02: print('MISMATCH vs frozen $', c['key'], round(np.nanmean(usd), 2), c['usd_trade'])
    keys = list(S); M = np.vstack([S[k] for k in keys]); parent = list(range(len(keys))); pairs = []
    def find(i):
        while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            m = np.isfinite(M[i]) & np.isfinite(M[j])
            if m.sum() < 15 or np.std(M[i][m]) == 0 or np.std(M[j][m]) == 0: continue
            r = float(np.corrcoef(M[i][m], M[j][m])[0, 1]); pairs.append((keys[i], keys[j], round(r, 3), int(m.sum())))
            if r >= 0.6: parent[find(i)] = find(j)
    groups = {}
    for i, k in enumerate(keys): groups.setdefault(find(i), []).append(k)
    gl = sorted(groups.values(), key=len, reverse=True); prop = [g for g in gl if any(k.split('/')[1] in TGT for k in g)]
    out = dict(look_id=look, n_cells=len(keys), n_pairs=len(pairs), n_pairs_ge_06=sum(p[2] >= 0.6 for p in pairs), n_pairs_le_m06=sum(p[2] <= -0.6 for p in pairs),
               independent_bets=len(gl), groups_multi=[g for g in gl if len(g) > 1], prop_groups=len(prop), top_pairs=sorted(pairs, key=lambda p: -abs(p[2]))[:40])
    od = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_cross'); os.makedirs(od, exist_ok=True); json.dump(out, open(os.path.join(od, 'overlap.json'), 'w'), indent=1)
    print(f"cells {len(keys)}; pairs with >= 15 shared dates {len(pairs)}; r >= 0.6: {out['n_pairs_ge_06']}; r <= -0.6: {out['n_pairs_le_m06']}")
    print(f"independent bets (r >= 0.6 merged): {len(gl)}; groups holding a prop-instrument cell: {len(prop)}")
    for g in out['groups_multi']: print('  group', g)
    print('top pairs:'); [print('  ', p) for p in out['top_pairs'][:20]]


if __name__ == '__main__':
    {'selftest': selftest, 'run': run, 'overlap': overlap}[sys.argv[1]]()
