"""Row 332: ONE look at the 2010-2016 break trades with three named tests (prereg docs/BREAK_RULE_OLDER_YEARS_PREREG_20261205.md;
family break_rule_older_years_20261205). PREPARED ONLY: the vault stage refuses without the user's own words.
  T1 the plain rule (row 329): NQ, rule-true minus rule-false above zero.
  T2 the frozen picker (row 327): NQ, TAKEN minus SKIPPED above zero.
  T3 speed into the break (row 331's lead): NQ + ES rule-true trades, run5 above 0.05 ADR minus the rest, market-and-side means taken out, above zero.
Holm 0.05 across the three. ES for T1 / T2, sides, years, halves and the rule-by-speed table are described.
Stages: check (2016-2025, already-read years: the code path must reproduce rows 329 / 331 exactly) | vault --user-go "<the user's words>" (once) | recount
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_rule_older_years.py <stage>"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import older_years_checks as OYC  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import signal_bench_b2 as B2  # noqa: E402
import stacked_picker as SP  # noqa: E402
import stacked_score as SS  # noqa: E402

FAMILY = CLAIM = 'break_rule_older_years_20261205'; PREREG = 'docs/BREAK_RULE_OLDER_YEARS_PREREG_20261205.md'; SCRIPT = 'scripts/edge_plan/break_rule_older_years.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'break_rule_older_years'); COLS = SS.FEATS + SS.EXTRA; CUT, ALPHA, ROOTS = 0.05, 0.05, ('NQ', 'ES')
SAVED_RULE = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'stacked_picker_checks', 'rule.json'); SAVED_B2 = B2.TABLE
HASHED = ('break_rule_older_years.py', 'signal_bench_b2.py', 'signal_bench.py', 'stacked_score.py', 'stacked_picker.py', 'stacked_picker_frozen.json', 'older_years_checks.py')


def code_hash():
    h = hashlib.sha256()
    for f in HASHED:
        h.update(open(os.path.join(HERE, f), 'rb').read())
    return h.hexdigest()


def look(name, tests, window, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def from_bars(B):
    """stacked_score.load with the period as an argument (that script is pinned by the paper log's rule hash, so it is not edited), plus row 325's trades from the same bars."""
    T = SS.BN.days_table(B); days = pd.DatetimeIndex(np.sort(B.trade_date.unique())); D = SS.dense(B, days); D['days'] = days
    D['adr'] = SS.Q.adr20(B).reindex(days).to_numpy(float); D['thin'] = B.groupby('trade_date', sort=True).thin.first().to_numpy(bool)
    j = days.get_indexer(pd.DatetimeIndex(T.trade_date)); D['rank'] = np.full(len(days), np.nan); D['rank'][j] = T['rank'].to_numpy(float); D['elig'] = np.zeros(len(days), bool); D['elig'][j] = True
    assert np.allclose(D['adr'][j], T.adr.to_numpy(float)), 'ADR20 differs from the session table'
    _, Z, _, _, _ = OYC.book(B); del B; return SS.finish(D), Z


def load(root, stage):
    return from_bars(V.frame(root, stage))


def tables_from(DN, ZN, DE, ZE):
    SS.link(DN, DE); SS.link(DE, DN); out = {}; jp = COLS.index('p_pd')
    for root, D, Z in (('NQ', DN, ZN), ('ES', DE, ZE)):
        Tr, X, y = SS.t2_table(D, Z); r5 = B2.new_inputs(D, Tr).run5.to_numpy(float)
        out[root] = pd.DataFrame(dict(root=root, trade_date=pd.to_datetime(Tr.trade_date.to_numpy()), ns=Tr.ns.to_numpy(), m=Tr.m.to_numpy(int), side=Tr.side.to_numpy(float), cell=Tr.cell.to_numpy(), y=y,
                                      p_pd=X[:, jp], taken=SP.taken(X), fc=SP.forecast(X), run5=r5))
    return out


def tables(stage):
    DN, ZN = load('NQ', stage); DE, ZE = load('ES', stage); return tables_from(DN, ZN, DE, ZE)


def gap(y, a, days):
    return SS.diff_one(np.asarray(y, float), np.asarray(a, bool), ~np.asarray(a, bool), days)


def plain(y, a):
    y, a = np.asarray(y, float), np.asarray(a, bool); return float(SS.usd(y[a]) - SS.usd(y[~a])) if a.any() and (~a).any() else float('nan')


def extra(r, y, a, d, side, half):
    y, a, side = np.asarray(y, float), np.asarray(a, bool), np.asarray(side, float); d = pd.DatetimeIndex(d); yr = d.year.to_numpy(); h = np.asarray(d < pd.Timestamp(half))
    r.update(halves=[plain(y[h], a[h]), plain(y[~h], a[~h])], by_side={k: [SS.usd(y[(side == v) & a]), SS.usd(y[(side == v) & ~a]), int(((side == v) & ~a).sum())] for k, v in (('long', 1.0), ('short', -1.0))},
             by_year={int(v): [round(SS.usd(y[(yr == v) & a]), 1), round(SS.usd(y[(yr == v) & ~a]), 1)] for v in np.unique(yr)})
    r['years_ahead'] = [sum(1 for v in r['by_year'].values() if v[0] > v[1]), len(r['by_year'])]; return r


def speed(T, half):
    """Row 332's speed test: rule-true NQ + ES trades, fast against slow into the break, each market-and-side's mean taken out."""
    P = pd.concat([T[r] for r in ROOTS], ignore_index=True); R = P[np.isfinite(P.p_pd) & (P.p_pd > 0)].reset_index(drop=True); fast = R.run5.to_numpy() > CUT; key = R.root + np.where(R.side > 0, 'L', 'S')
    adj = R.y - R.groupby(key).y.transform('mean'); r = gap(adj, fast, R.trade_date); r.update(raw=[SS.usd(R.y.to_numpy()[fast]), SS.usd(R.y.to_numpy()[~fast])], share_fast=float(fast.mean()))
    r['by_market'] = {k: [plain(adj[(R.root == k).to_numpy()], fast[(R.root == k).to_numpy()]), int((R.root == k).sum())] for k in ROOTS}
    r['by_side_gap'] = {k: plain(adj[(R.side == v).to_numpy()], fast[(R.side == v).to_numpy()]) for k, v in (('long', 1.0), ('short', -1.0))}; return extra(r, adj, fast, R.trade_date, R.side, half)


def stats(T, stage):
    a0, b0 = (pd.Timestamp(x) for x in V.WINDOWS[stage]); half = V.HALVES_AT.get(stage) if isinstance(V.HALVES_AT, dict) and V.HALVES_AT.get(stage) else str((a0 + (b0 - a0) / 2).date()); res = dict(stage=stage, half=half, rule={}, picker={})
    for root in ROOTS:
        F = T[root]; ok = np.isfinite(F.p_pd.to_numpy()); G = F[ok]; a = G.p_pd.to_numpy() > 0; r = extra(gap(G.y, a, G.trade_date), G.y, a, G.trade_date, G.side, half)
        band = np.digitize(G.p_pd.to_numpy(), [-0.5, 0.0, 0.5]); r['bands'] = {nm: [int((band == k).sum()), SS.usd(G.y.to_numpy()[band == k])] for k, nm in enumerate(('beyond the far side', 'far half', 'near half', 'beyond the near side'))}; res['rule'][root] = r
        res['picker'][root] = extra(gap(F.y, F.taken, F.trade_date), F.y, F.taken, F.trade_date, F.side, half)
    res['speed'] = speed(T, half)
    N = T['NQ']; nr = np.isfinite(N.p_pd.to_numpy()) & (N.p_pd.to_numpy() > 0); nf = N.run5.to_numpy() > CUT; yy = N.y.to_numpy()
    res['nq_table'] = {'rule-true, fast': [int((nr & nf).sum()), SS.usd(yy[nr & nf])], 'rule-true, slow': [int((nr & ~nf).sum()), SS.usd(yy[nr & ~nf])], 'rule-false': [int((~nr).sum()), SS.usd(yy[~nr])], 'all': [int(len(yy)), SS.usd(yy)]}
    ps = {'rule': res['rule']['NQ']['p_one'], 'picker': res['picker']['NQ']['p_one'], 'speed': res['speed']['p_one']}; order = sorted(ps, key=ps.get); alive = True; res['holm'] = {}
    for k, name in enumerate(order):
        alive = alive and ps[name] <= ALPHA / (len(order) - k); res['holm'][name] = bool(alive)
    g = {'rule': res['rule']['NQ']['diff_usd'], 'picker': res['picker']['NQ']['diff_usd'], 'speed': res['speed']['diff_usd']}
    res['labels'] = {k: ('CONFIRMED' if res['holm'][k] else ('LEANS THE SAME WAY' if g[k] > 0 else 'NOT CONFIRMED')) for k in ps}; return res


def show(res, tag):
    f = lambda r: f"{r['taken_usd']:+.2f} (n {r['n'][0]}) vs {r['skipped_usd']:+.2f} (n {r['n'][1]}); gap {r['diff_usd']:+.2f} [{r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] p {r['p_one']:.4f}; halves {r['halves'][0]:+.1f} / {r['halves'][1]:+.1f}; ahead {r['years_ahead'][0]} of {r['years_ahead'][1]} years"   # noqa: E731
    for root in ROOTS:
        print(f"{tag} {root} rule-true vs rule-false: {f(res['rule'][root])}", flush=True)
        print(f"   long true / false / n-false {' / '.join(str(round(v, 1)) for v in res['rule'][root]['by_side']['long'])} | short {' / '.join(str(round(v, 1)) for v in res['rule'][root]['by_side']['short'])} | bands " + '; '.join(f'{k} {v[0]}, {v[1]:+.1f}' for k, v in res['rule'][root]['bands'].items()), flush=True)
        print(f"{tag} {root} picker TAKEN vs SKIPPED: {f(res['picker'][root])}", flush=True)
    s = res['speed']; print(f"{tag} NQ + ES rule-true, fast vs slow into the break (market-and-side means out): gap {s['diff_usd']:+.2f} [{s['ci90'][0]:+.2f}, {s['ci90'][1]:+.2f}] p {s['p_one']:.4f} (n {s['n'][0]} / {s['n'][1]}); raw {s['raw'][0]:+.2f} vs {s['raw'][1]:+.2f}; "
                            f"NQ {s['by_market']['NQ'][0]:+.1f}, ES {s['by_market']['ES'][0]:+.1f}; longs {s['by_side_gap']['long']:+.1f}, shorts {s['by_side_gap']['short']:+.1f}; halves {s['halves'][0]:+.1f} / {s['halves'][1]:+.1f}; ahead {s['years_ahead'][0]} of {s['years_ahead'][1]} years", flush=True)
    print(f"{tag} NQ table (n, dollars a trade): " + '; '.join(f'{k} {v[0]}, {v[1]:+.1f}' for k, v in res['nq_table'].items()), flush=True)


def check():
    """The look's code path on 2016-2025 (already-read years). It must rebuild row 329's rule figures and row 331's run5 exactly before the older years may be opened."""
    a, b = V.WINDOWS['calib']; va, vb = V.WINDOWS['vault']; look('check', 0, f'{a}..{b} NQ + ES stitched 1-min bars', 'Row 332 check (no verdict): the older-years code path on 2016-2025 reproduces the saved figures of rows 329 and 331', dict(stage='check'))
    T = tables('calib'); res = stats(T, 'calib'); show(res, '2016-2025'); S0 = json.load(open(SAVED_RULE))['markets']; ok = True
    for root in ROOTS:
        r, s = res['rule'][root], S0[root]; same = r['n'] == s['n'] and abs(r['taken_usd'] - s['taken_usd']) < 1e-6 and abs(r['skipped_usd'] - s['skipped_usd']) < 1e-6; ok &= same; print(f'  {root} rule figures equal to row 329: {same}')
    Q = pd.read_parquet(SAVED_B2, columns=['root', 'ns', 'cell', 'run5', 'p_pd']); M = pd.concat([T[r] for r in ROOTS]).merge(Q, on=['root', 'ns', 'cell'], suffixes=('', '_b2'), validate='one_to_one')
    d5 = float(np.nanmax(np.abs(M.run5 - M.run5_b2))); dp = float(np.nanmax(np.abs(M.p_pd - M.p_pd_b2))); same = len(M) == sum(len(T[r]) for r in ROOTS) and d5 < 1e-12 and dp < 1e-12; ok &= same
    print(f'  run5 and the rule reading equal to row 331\'s table on {len(M)} trades: {same} (largest differences {d5:.1e}, {dp:.1e})')
    se = {}
    days_ratio = (pd.Timestamp(vb) - pd.Timestamp(va)).days / (pd.Timestamp(b) - pd.Timestamp(a)).days
    for k, r in (('rule', res['rule']['NQ']), ('picker', res['picker']['NQ']), ('speed', res['speed'])):
        se[k] = (r['ci90'][1] - r['ci90'][0]) / 3.29 / np.sqrt(days_ratio)
    print(f'  expected in 2010-2016 (same trade rate, {days_ratio:.2f} of the days): standard error of the gap: ' + ', '.join(f'{k} {v:.1f}' for k, v in se.items()))
    for k, eff in (('rule', (64, 32)), ('picker', (33, 17)), ('speed', (32, 16))):
        print(f'    {k}: chance to find a true gap of ' + ', '.join(f"{e}: {OYC.power(se[k], [e])[str(round(e, 2))]:.0%} at 0.05, {_pw(se[k], e, 2.128):.0%} at the strictest Holm bar" for e in eff))
    print('check', 'PASS: the saved figures are reproduced' if ok else 'FAIL', flush=True)
    if ok:
        open(os.path.join(OUT, 'check.json'), 'w').write(SS.jd(dict(hash=code_hash(), reference=res, se_expected=se)))
    sys.exit(0 if ok else 1)


def _pw(se, e, z):
    from math import erf, sqrt
    return 0.5 * (1 + erf((e / se - z) / sqrt(2)))


def vault(user_go):
    rp = os.path.join(OUT, 'vault_result.json'); chk = os.path.join(OUT, 'check.json'); a, b = V.WINDOWS['vault']
    if os.path.exists(rp):
        sys.exit('2010-2016 was already opened for this family (' + rp + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(chk)) if os.path.exists(chk) else {}).get('hash') != code_hash():
        sys.exit('refused: run the separate `check` stage on this exact code first (cv-111)')
    lk = look('vault', 3, f'VAULT {a}..{b} NQ + ES 1-min bars (full-history stitched series)', 'Row 332, the ONE look at the older years: the plain rule, the frozen picker and speed into the break on the 2010-2016 break trades, Holm 0.05', {'user_go': user_go, 'vault': True})
    T = tables('vault'); res = stats(T, 'vault'); show(res, '2010-2016'); pd.concat([T[r] for r in ROOTS]).to_parquet(os.path.join(OUT, 'vault_table.parquet'))
    for k in ('rule', 'picker', 'speed'):
        print(f"VERDICT {k}: {res['labels'][k]}", flush=True)
    res.update(look=lk, user_go=user_go); open(rp, 'w').write(SS.jd(res))


def recount(n=300):
    """After the look: the stored rule reading of the older years against a plain recount from the raw NQ bars."""
    P = pd.read_parquet(os.path.join(OUT, 'vault_table.parquet')); P = P[(P.root == 'NQ') & np.isfinite(P.p_pd)].reset_index(drop=True); B = V.frame('NQ', 'vault')
    cash = B[(B.clock >= 571) & (B.clock <= 960)].groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); cash.index = pd.DatetimeIndex(cash.index); days = cash.index.sort_values(); prev = dict(zip(days[1:], days[:-1]))
    cl = B.drop_duplicates('ns').set_index('ns').close; del B; rng = np.random.default_rng(332_001); same = k = 0
    for j in rng.choice(len(P), min(n, len(P)), replace=False):
        pj = prev.get(pd.Timestamp(P.trade_date.iloc[j]))
        if pj is None or int(P.ns.iloc[j]) not in cl.index:
            continue
        mine = (float(cl[int(P.ns.iloc[j])]) - (cash.h[pj] + cash.l[pj]) / 2) * P.side.iloc[j] > 0; k += 1; same += int(mine == bool(P.p_pd.iloc[j] > 0))
    print(f'recount from the raw 2010-2016 NQ bars: {same} of {k} trades give the same rule reading', flush=True)


if __name__ == '__main__':
    st = sys.argv[1]
    if st == 'check':
        check()
    elif st == 'vault':
        vault(sys.argv[sys.argv.index('--user-go') + 1] if '--user-go' in sys.argv else None)
    elif st == 'recount':
        recount()
    else:
        sys.exit('stages: check | vault --user-go "<words>" | recount')
