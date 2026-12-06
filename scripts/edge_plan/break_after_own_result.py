"""Register row 351: break and run the session after its own winning day (docs/BREAK_AFTER_OWN_RESULT_PREREG_20261206.md).

Stages: selftest | run | audit
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import opening_half_hour_vault as V  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import older_years_checks as OYC  # noqa: E402
import roster_priority as RP  # noqa: E402
import size_on_proven as SP  # noqa: E402
import target_extender as TE  # noqa: E402

FAMILY = CLAIM = 'break_after_own_result_20261206'; PREREG = 'docs/BREAK_AFTER_OWN_RESULT_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/break_after_own_result.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_after_own_result'); LO, HI, HALF, LATE, ADR_NOW, COST, ALPHA, U = TE.LO, TE.HI, '2021-01-01', '2023-01-01', RP.ADR_NOW, RP.COST, 0.05, 2 * RP.ADR_NOW


def sessions(Z):
    """Break trades -> one row a session: dollars (one MNQ, after cost), trades."""
    Z = Z.copy(); Z['day'] = pd.to_datetime(Z.trade_date); Z = Z[(Z.day >= LO) & (Z.day <= HI)]; Z['usd'] = 2.0 * (Z.gross.astype(float) / Z.adr.astype(float) * ADR_NOW - COST)
    return Z.groupby('day').agg(usd=('usd', 'sum'), n=('usd', 'size')).sort_index()


def diff_of(x, A):
    return float(x[~A].mean() - x[A].mean())


def study(Dy, n_shuf=4000, seed=351):
    x = Dy.usd.to_numpy(float)[1:]; prev = Dy.usd.to_numpy(float)[:-1]; nt = Dy.n.to_numpy(float)[1:]; days = Dy.index.to_numpy()[1:]; d = pd.to_datetime(pd.Series(days)); A = prev > 0
    w = np.where(A, -1.0 / A.mean(), 1.0 / (~A).mean()); r = OYC.one(x * w / U, days, HALF); g = np.where(A, -x, 0.0); rg = OYC.one(g / U, days, HALF)
    h = (d < pd.Timestamp(HALF)).to_numpy(); late = (d >= pd.Timestamp(LATE)).to_numpy(); yr = d.dt.year.to_numpy(); rng = np.random.default_rng(seed); full = Dy.usd.to_numpy(float); sh = np.empty(n_shuf)
    for i in range(n_shuf):
        p = rng.permutation(full); sh[i] = diff_of(p[1:], p[:-1] > 0)
    win_sizes = pd.Series(np.where(prev > 0, prev, np.nan)); med = win_sizes.shift(1).rolling(400, min_periods=1).apply(lambda v: np.nanmedian(v[~np.isnan(v)][-60:]) if (~np.isnan(v)).sum() >= 20 else np.nan, raw=True).to_numpy()
    big = A & (prev >= med); small = A & ~(prev >= med) & ~np.isnan(med)
    book = lambda v: dict(usd_session=float(v.mean()), usd_year=float(252 * v.mean()), ratio=float(v.mean() / v.std() * np.sqrt(252)), deepest=float(SP.deepest(v)))  # noqa: E731
    return dict(sessions=int(len(x)), after_win=dict(n=int(A.sum()), usd=float(x[A].mean()), usd_trade=float(x[A].sum() / nt[A].sum()), win_share=float((x[A] > 0).mean())),
                after_loss=dict(n=int((~A).sum()), usd=float(x[~A].mean()), usd_trade=float(x[~A].sum() / nt[~A].sum()), win_share=float((x[~A] > 0).mean())),
                diff=dict(usd=diff_of(x, A), ci90=r['ci90'], p_one=r['p_one'], p_shuffle=float((sh >= diff_of(x, A)).mean()), halves=[diff_of(x[h], A[h]), diff_of(x[~h], A[~h])], late=diff_of(x[late], A[late]),
                          by_year={int(y): [int((yr == y).sum()), round(diff_of(x[yr == y], A[yr == y]), 1)] for y in sorted(set(yr))}),
                skip=dict(usd=rg['usd'], ci90=rg['ci90'], p_one=rg['p_one'], halves=rg['halves'], late=float(g[late].mean()), share_skipped=float(A.mean())),
                three=dict(losing=[int((~A).sum()), float(x[~A].mean())], small_win=[int(small.sum()), float(x[small].mean()) if small.any() else None], big_win=[int(big.sum()), float(x[big].mean()) if big.any() else None]),
                book_as_is=book(x), book_skip=book(np.where(A, 0.0, x)))


def verdict(r, hp):
    d = r['p_one'] < ALPHA and r['halves'][0] > 0 and r['halves'][1] > 0
    return 'SHOWN' if (hp < ALPHA and d) else ('LEAN' if d else 'NOT SHOWN')


def show(tag, R):
    a, b, d, s = R['after_win'], R['after_loss'], R['diff'], R['skip']
    print(f"{tag}: {R['sessions']} sessions. After a winning day: {a['n']} sessions, {a['usd']:+.1f} a session ({a['usd_trade']:+.1f} a trade, {100 * a['win_share']:.0f}% of them up). After a losing day: {b['n']}, {b['usd']:+.1f} ({b['usd_trade']:+.1f} a trade, {100 * b['win_share']:.0f}% up).")
    print(f"   difference {d['usd']:+.1f} a session (90% {d['ci90'][0]:+.0f} to {d['ci90'][1]:+.0f}), p {d['p_one']:.4f} (shuffled order {d['p_shuffle']:.4f}), halves {d['halves'][0]:+.0f} / {d['halves'][1]:+.0f}, 2023-25 {d['late']:+.0f}")
    print('   by year (sessions, difference):', d['by_year'])
    print(f"   skip rule gain {s['usd']:+.1f} a session (90% {s['ci90'][0]:+.0f} to {s['ci90'][1]:+.0f}), p {s['p_one']:.4f}, halves {s['halves'][0]:+.1f} / {s['halves'][1]:+.1f}, 2023-25 {s['late']:+.1f}; sessions skipped {100 * s['share_skipped']:.0f}%")
    print('   three groups (sessions, $ a session):', R['three'])
    for k in ('book_as_is', 'book_skip'):
        q = R[k]; print(f"   {k}: {q['usd_session']:+.1f} a session, {q['usd_year']:,.0f} a year, reward per swing {q['ratio']:.2f}, deepest {q['deepest']:,.0f}")


def books():
    nq = pd.read_parquet(RP.BR_BOOK); B = V.frame('ES', 'calib').sort_values('ns').reset_index(drop=True); es = OYC.book(B)[1]; return sessions(nq), sessions(es)


def run():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{LO}..{HI} NQ saved break book + ES break book rebuilt (session P&L)', kind='EXPLORE', tests=4, label='row 351: break and run the session after its own winning day (difference + skip rule, NQ and ES)',
                                                 script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes='NQ is the window the lead was found on (look 995): in-sample; ES is the screen'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); nq, es = books(); res = {'NQ': study(nq), 'ES': study(es)}; ps = [res[m][k]['p_one'] for m in ('NQ', 'ES') for k in ('diff', 'skip')]; hp = TE.holm(ps); i = 0
    for m in ('NQ', 'ES'):
        for k in ('diff', 'skip'):
            res[m][k]['holm_p'] = float(hp[i]); res[m][k]['verdict'] = verdict(res[m][k], hp[i]); i += 1
        show(m, res[m]); print(f"   verdicts: difference {res[m]['diff']['verdict']} (Holm {res[m]['diff']['holm_p']:.3f}), skip rule {res[m]['skip']['verdict']} (Holm {res[m]['skip']['holm_p']:.3f})", flush=True)
    d = res['NQ']['diff']; yrs = [v[1] for y, v in d['by_year'].items() if 2017 <= int(y) <= 2024]; e = res['ES']['diff']
    bar = dict(nq_p=d['p_one'] < 0.05, nq_halves=min(d['halves']) > 0, nq_late=d['late'] > 0, nq_years=sum(v > 0 for v in yrs) >= 6, es=e['usd'] > 0 and e['p_one'] < 0.10); res['bar'] = bar; res['bar_met'] = all(bar.values())
    print('bar for asking to open 2010-2016:', bar, '->', 'MET' if res['bar_met'] else 'NOT MET', f"(NQ years above zero {sum(v > 0 for v in yrs)} of {len(yrs)})", flush=True)
    nq.to_parquet(os.path.join(OUT, 'sessions_NQ.parquet')); es.to_parquet(os.path.join(OUT, 'sessions_ES.parquet')); json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)


def audit():
    """A plain recount: session sums from the trades, the states and the two means by a loop."""
    R = json.load(open(os.path.join(OUT, 'result.json'))); ok = True
    Z = pd.read_parquet(RP.BR_BOOK); tot = {}; cnt = {}
    for r in Z.itertuples():
        dkey = str(r.trade_date)[:10]
        if LO <= dkey <= HI:
            tot[dkey] = tot.get(dkey, 0.0) + 2.0 * (float(r.gross) / float(r.adr) * ADR_NOW - COST); cnt[dkey] = cnt.get(dkey, 0) + 1
    keys = sorted(tot); aw = []; al = []
    for i in range(1, len(keys)):
        (aw if tot[keys[i - 1]] > 0 else al).append(tot[keys[i]])
    a, b = R['NQ']['after_win'], R['NQ']['after_loss']; chk = [('sessions', len(keys) - 1 == R['NQ']['sessions']), ('after a winning day', len(aw) == a['n'] and abs(sum(aw) / len(aw) - a['usd']) < 1e-6),
                                                             ('after a losing day', len(al) == b['n'] and abs(sum(al) / len(al) - b['usd']) < 1e-6), ('trades', sum(cnt.values()) == 4007)]
    for nme, good in chk:
        print('PASS' if good else 'FAIL', nme); ok &= good
    print('audit', 'clean' if ok else 'FAILED', flush=True)


def selftest():
    rng = np.random.default_rng(5); idx = pd.bdate_range('2017-01-02', periods=2000); ok = []
    e = rng.standard_normal(2001) * 700; flat = pd.DataFrame({'usd': e[1:] + 40, 'n': 2}, index=idx); R = study(flat, n_shuf=400); ok.append(('independent sessions: no difference', abs(R['diff']['usd']) < 2.5 * 32 and R['diff']['p_one'] > 0.01))
    pull = pd.DataFrame({'usd': e[1:] - 0.3 * e[:-1] + 40, 'n': 2}, index=idx); R = study(pull, n_shuf=400); ok.append(('a built-in pull-back is found', R['diff']['usd'] > 100 and R['diff']['p_one'] < 0.01 and R['diff']['p_shuffle'] < 0.01))
    t = pd.DataFrame({'usd': [10.0, -5, 7, 3, -2, -1, 4] * 30, 'n': 1}, index=idx[:210]); R = study(t, n_shuf=50); x = t.usd.to_numpy(); A = x[:-1] > 0
    ok.append(('hand count of the two means', abs(R['after_win']['usd'] - x[1:][A].mean()) < 1e-9 and abs(R['after_loss']['usd'] - x[1:][~A].mean()) < 1e-9 and R['after_win']['n'] == int(A.sum())))
    ok.append(('skip gain = minus the skipped sessions', abs(R['skip']['usd'] - float(np.where(A, -x[1:], 0).mean())) < 1e-6))
    ok.append(('book with the rule', abs(R['book_skip']['usd_session'] - float(np.where(A, 0, x[1:]).mean())) < 1e-9))
    for nme, good in ok:
        print('PASS' if good else 'FAIL', nme)
    print(f'self-test {sum(g for _, g in ok)} of {len(ok)}', flush=True)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'run': run, 'audit': audit}.get(st, lambda: sys.exit('stages: selftest | run | audit'))()
