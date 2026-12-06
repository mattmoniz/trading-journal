"""Register row 352: break and run the session after its own winning day, the ONE look at 2010-2016
(docs/BREAK_AFTER_OWN_RESULT_OLDER_YEARS_PREREG_20261206.md).

Stages: check (the same code on 2016-2025 must reproduce row 351's saved figures; cv-111) | vault --user-go '<words>' | recount
"""
import contextlib
import hashlib
import json
import os
import sys
from statistics import NormalDist

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import opening_half_hour_vault as V  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import older_years_checks as OYC  # noqa: E402
import target_extender as TE  # noqa: E402            holm()
import size_on_proven as SP  # noqa: E402             deepest()
import break_after_own_result as BA  # noqa: E402     row 351's own sessions(), study(), show()
import target_ratio_vault as TRV  # noqa: E402        frame_book(): bars -> the house break book of one window

FAMILY = CLAIM = 'break_after_own_result_older_years_20261206'; PREREG = 'docs/BREAK_AFTER_OWN_RESULT_OLDER_YEARS_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/break_after_own_result_vault.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_after_own_result_vault'); SAVED = os.path.join(OYC.OUT, 'vault_trades_NQ.parquet'); REF = os.path.join(BA.OUT, 'result.json')
ALPHA, LATE_V = 0.05, '2015-01-01'


def code_hash():
    return hashlib.sha256(b''.join(open(p, 'rb').read() for p in (os.path.abspath(__file__), os.path.abspath(BA.__file__)))).hexdigest()


@contextlib.contextmanager
def window(stage):
    """Row 351's functions take their dates from module constants: point them at one window, then put them back."""
    keep = (BA.LO, BA.HI, BA.HALF, BA.LATE)
    if stage == 'vault':
        BA.LO, BA.HI = V.WINDOWS['vault']; BA.HALF, BA.LATE = OYC.HALF['vault'], LATE_V
    try:
        yield
    finally:
        BA.LO, BA.HI, BA.HALF, BA.LATE = keep


def verdict(r, hp):
    ok = hp < ALPHA and r['usd'] > 0 and min(r['halves']) > 0
    return 'CONFIRMED' if ok else ('NOT SUPPORTED' if not r['usd'] > 0 else 'SAME DIRECTION, UNDER THE BAR')


def two_series(Dy):
    """The session series behind the two books: as it is, and with the skip rule."""
    u = Dy.usd.to_numpy(float); x = u[1:]; A = u[:-1] > 0
    return x, np.where(A, 0.0, x)


def book(v):
    return dict(sessions=int(len(v)), usd_session=float(v.mean()), usd_year=float(252 * v.mean()), ratio=float(v.mean() / v.std() * np.sqrt(252)), deepest=float(SP.deepest(v)))


def check():
    """The vault code path on 2016-2025 (already-read years): it must reproduce row 351's saved figures before the older years are opened."""
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{BA.LO}..{BA.HI} NQ break book rebuilt (years already read; end-to-end check of the older-years code path)', kind='EXPLORE', tests=0,
                                                 label='Row 352 check (cv-111): the older-years code path on 2016-2025 must reproduce row 351 (look 996); no new statistic', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                                                 ref=f'{FAMILY}_check', notes='reproduction only'))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    with window('calib'):
        B, Z = TRV.frame_book('calib'); Dy = BA.sessions(Z); R = BA.study(Dy)
    BA.show('2016-2025 (check)', R); ref = json.load(open(REF))['NQ']; old = pd.read_parquet(os.path.join(BA.OUT, 'sessions_NQ.parquet')); d, rd, s, rs = R['diff'], ref['diff'], R['skip'], ref['skip']
    same = len(old) == len(Dy) and bool((old.index == Dy.index).all()) and bool(np.allclose(old.usd.to_numpy(float), Dy.usd.to_numpy(float)))
    near = lambda a, b, tol: abs(a - b) < tol  # noqa: E731
    tests = [('4,007 trades', len(Z) == 4007 and int(Dy.n.sum()) == 4007), ('session file equals row 351 row for row', same), ('sessions', R['sessions'] == ref['sessions']),
             ('after a winning day', R['after_win']['n'] == ref['after_win']['n'] and near(R['after_win']['usd'], ref['after_win']['usd'], 1e-6)),
             ('after a losing day', R['after_loss']['n'] == ref['after_loss']['n'] and near(R['after_loss']['usd'], ref['after_loss']['usd'], 1e-6)),
             ('difference', near(d['usd'], rd['usd'], 1e-6)), ('band', near(d['ci90'][0], rd['ci90'][0], 3) and near(d['ci90'][1], rd['ci90'][1], 3)), ('p', near(d['p_one'], rd['p_one'], 0.003)),
             ('halves', max(abs(a - b) for a, b in zip(d['halves'], rd['halves'])) < 1e-6), ('skip gain and its p', near(s['usd'], rs['usd'], 1e-6) and near(s['p_one'], rs['p_one'], 0.003)),
             ('both books', all(near(R[k][f], ref[k][f], 1e-6) for k in ('book_as_is', 'book_skip') for f in ('usd_year', 'ratio', 'deepest')))]
    for name, ok in tests:
        print('PASS' if ok else 'FAIL', name)
    n_v = int(pd.read_parquet(SAVED, columns=['trade_date']).trade_date.astype(str).str[:10].nunique()) - 1; se = (d['ci90'][1] - d['ci90'][0]) / 3.29; se_v = se * np.sqrt(R['sessions'] / n_v); nd = NormalDist()
    pw = {f'{z:g}': {f'{f:.2f}': float(1 - nd.cdf(z - f * d['usd'] / se_v)) for f in (1.0, 0.5, 1 / 3)} for z in (1.645, 1.96)}
    print(f"older years: {n_v} sessions with a break trade on file (a count, no result), expected se of the difference {se_v:.1f}; found at one-sided 5%: as seen {100 * pw['1.645']['1.00']:.0f}%, half {100 * pw['1.645']['0.50']:.0f}%, "
          f"a third {100 * pw['1.645']['0.33']:.0f}%; at 2.5% (Holm's harder step): {100 * pw['1.96']['1.00']:.0f}% / {100 * pw['1.96']['0.50']:.0f}% / {100 * pw['1.96']['0.33']:.0f}%")
    if all(ok for _, ok in tests):
        json.dump(dict(hash=code_hash(), n_vault_sessions=n_v, se_expected=float(se_v), power=pw), open(os.path.join(OUT, 'check.json'), 'w'), indent=1, default=float)
    print('check', 'PASSED' if all(ok for _, ok in tests) else 'FAILED', flush=True)


def vault(user_go):
    res_p = os.path.join(OUT, 'vault_result.json'); chk = os.path.join(OUT, 'check.json'); mk = os.path.join(OUT, 'look_vault.txt'); a, b = V.WINDOWS['vault']
    if os.path.exists(res_p):
        sys.exit('2010-2016 was already opened for this family (' + res_p + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(chk)) if os.path.exists(chk) else {}).get('hash') != code_hash():
        sys.exit('refused: run the separate `check` stage on this exact script first (cv-111)')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'VAULT {a}..{b} NQ 1-min bars (full-history stitched series): session P&L of the break book', kind='EXPLORE', tests=2,
                                                 label='Row 352, the ONE look at the older years: break and run the session after its own winning day (the difference + the skip rule)', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                                                 ref=f'{FAMILY}_vault', notes={'user_go': user_go, 'vault': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True); B, Z = TRV.frame_book('vault'); saved = pd.read_parquet(SAVED).sort_values('ns').reset_index(drop=True)
    if len(Z) != len(saved) or not np.allclose(Z.gross.to_numpy(float), saved.gross.to_numpy(float)) or not np.array_equal(Z.ns.to_numpy(), saved.ns.to_numpy()):
        sys.exit(f'stopped before any result: the rebuilt book ({len(Z)}) is not the saved 2010-2016 book ({len(saved)})')
    with window('vault'):
        Dy = BA.sessions(Z)
        if int(Dy.n.sum()) != len(Z):
            sys.exit(f'stopped before any result: {int(Dy.n.sum())} trades fell inside the window, the book has {len(Z)}')
        print(f'book rebuilt = saved on {len(Z)} trades; {len(Dy)} sessions with a break trade', flush=True); R = BA.study(Dy)
    hp = TE.holm([R['diff']['p_one'], R['skip']['p_one']])
    for k, h in zip(('diff', 'skip'), hp):
        R[k]['holm_p'] = float(h); R[k]['verdict'] = verdict(R[k], float(h))
    BA.show('2010-2016', R); print(f"   (the '2023-25' field above is the last 20 months here, from {LATE_V}; halves split {OYC.HALF['vault']})")
    print(f"   VERDICTS: difference {R['diff']['verdict']} (Holm p {R['diff']['holm_p']:.4f}); skip rule {R['skip']['verdict']} (Holm p {R['skip']['holm_p']:.4f})", flush=True)
    old = pd.read_parquet(os.path.join(BA.OUT, 'sessions_NQ.parquet')); xa, xs = two_series(Dy); ya, ys = two_series(old); R['stacked'] = dict(as_is=book(np.concatenate([xa, ya])), skip=book(np.concatenate([xs, ys])))
    for k, q in R['stacked'].items():
        print(f"   both windows stacked, {k}: {q['sessions']} sessions, {q['usd_session']:+.1f} a session, {q['usd_year']:,.0f} a year, reward per swing {q['ratio']:.2f}, deepest {q['deepest']:,.0f}")
    Dy.to_parquet(os.path.join(OUT, 'vault_sessions_NQ.parquet')); R['look'] = open(mk).read().strip(); R['user_go'] = user_go; R['trades'] = int(len(Z)); json.dump(R, open(res_p, 'w'), indent=1, default=float); print('saved', res_p, flush=True)


def recount():
    """After the look: session sums, the two groups and their means by a plain loop over the saved trades."""
    R = json.load(open(os.path.join(OUT, 'vault_result.json'))); Z = pd.read_parquet(SAVED); a, b = V.WINDOWS['vault']; tot = {}; cnt = {}
    for r in Z.itertuples():
        k = str(r.trade_date)[:10]
        if a <= k <= b:
            tot[k] = tot.get(k, 0.0) + 2.0 * (float(r.gross) / float(r.adr) * BA.ADR_NOW - BA.COST); cnt[k] = cnt.get(k, 0) + 1
    keys = sorted(tot); aw = []; al = []
    for i in range(1, len(keys)):
        (aw if tot[keys[i - 1]] > 0 else al).append(tot[keys[i]])
    w, l = R['after_win'], R['after_loss']; skip = -sum(aw) / (len(aw) + len(al))
    chk = [('trades', sum(cnt.values()) == R['trades']), ('sessions', len(keys) - 1 == R['sessions']), ('after a winning day', len(aw) == w['n'] and abs(sum(aw) / len(aw) - w['usd']) < 1e-6),
           ('after a losing day', len(al) == l['n'] and abs(sum(al) / len(al) - l['usd']) < 1e-6), ('difference', abs(sum(al) / len(al) - sum(aw) / len(aw) - R['diff']['usd']) < 1e-6), ('skip gain', abs(skip - R['skip']['usd']) < 1e-4)]
    for name, ok in chk:
        print('PASS' if ok else 'FAIL', name)
    print('recount', 'clean' if all(ok for _, ok in chk) else 'FAILED', flush=True)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'check':
        check()
    elif st == 'vault':
        vault(sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == '--user-go' else '')
    elif st == 'recount':
        recount()
    else:
        sys.exit('stages: check | vault --user-go "<words>" | recount')
