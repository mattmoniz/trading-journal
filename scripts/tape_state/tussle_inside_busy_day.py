"""Register row 472: inside-the-tussle entries on faster / busier days (prereg docs/TUSSLE_INSIDE_BUSY_DAY_PREREG_20261212.md).
VOL  = RTH high - low from 09:30 through the end of the signal minute / median of the same at that clock minute over the prior 20 sessions.
PART = RTH volume (all contracts summed) through the end of the signal minute / the same median.
Reference: 20 prior non-sealed sessions, all within 45 calendar days (else the trade is left out); at least 10 must have that minute.
Tests: high minus low third, NQ (two-sided, Holm 0.05 over VOL / PART); ES must agree in sign (ADR units). Look 1319 logged at registration.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_inside_busy_day.py [--selftest]"""
import os, sys, json, argparse, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'msm')): sys.path.insert(0, p)
import tussle_10am_es as X, tussle_news_minute as TN, tussle_scaled_bracket as TS  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_inside_busy_day'); LOOK_ID = 1319; SEED = 20261212
NREF, SPAN_DAYS, MIN_OK, NK = 20, 45, 10, 390     # RTH minutes 09:30..15:59 -> index 0..389


def sealed(d): return TS.SEALED[0] <= d <= TS.SEALED[1]


def session_arrays(mkt):
    """Per session: cumulative RTH range and cumulative RTH volume through each RTH minute (index 0 = 09:30)."""
    M = pd.concat([pd.read_parquet(X.path(mkt, w, 'minutes')) for w in X.BE.WINS], ignore_index=True)
    M = M[(M.slot >= 930) & (M.slot < 930 + NK)]; M = M[~M.td.map(sealed)]
    R = {}
    for td, g in M.groupby('td'):
        g = g.sort_values('slot'); h = np.full(NK, np.nan); l = np.full(NK, np.nan); k = g.slot.to_numpy() - 930
        h[k] = g.h.to_numpy(); l[k] = g.l.to_numpy()
        R[td] = np.fmax.accumulate(h) - np.fmin.accumulate(l)
    Vol = TN.load_volume(mkt); Vol = Vol[(Vol['mod'] >= 570) & (Vol['mod'] < 960) & Vol.td.isin(set(R))]
    P = {}
    for td, g in Vol.groupby('td'):
        v = np.full(NK, np.nan); v[g['mod'].to_numpy() - 570] = g.v.to_numpy(float)
        P[td] = np.nancumsum(np.nan_to_num(v)) * np.where(np.isfinite(v), 1, np.nan)   # cumulative; NaN where that minute is missing (half days)
    return R, P


def ratio(arrs, sess, td, k):
    """today's value at minute k / median of the prior NREF sessions' values at k (span and count rules)."""
    if td not in arrs or k < 0 or k >= NK: return np.nan
    i = sess.index(td) if td in sess else -1
    if i < NREF: return np.nan
    prior = sess[i - NREF:i]
    if (datetime.date.fromisoformat(td) - datetime.date.fromisoformat(prior[0])).days > SPAN_DAYS: return np.nan
    ref = np.array([arrs[d][k] for d in prior if d in arrs]); ref = ref[np.isfinite(ref)]
    x = arrs[td][k]
    if len(ref) < MIN_OK or not np.isfinite(x) or np.median(ref) <= 0: return np.nan
    return float(x / np.median(ref))


def add_readings(A, R, P):
    sess_r, sess_p = sorted(R), sorted(P)
    k = (TN.et_mod(A.t.to_numpy() * 60) - 570).astype(int)
    A = A.assign(k=k)
    A['VOL'] = [ratio(R, sess_r, td, kk) for td, kk in zip(A.td, A.k)]
    A['PART'] = [ratio(P, sess_p, td, kk) for td, kk in zip(A.td, A.k)]
    return A


def thirds(x):
    x = pd.Series(x); q1, q2 = x.quantile([1 / 3, 2 / 3])
    return np.where(x.isna(), None, np.where(x <= q1, 'low', np.where(x <= q2, 'mid', 'high')))


def desc(g, unit):
    x = (g.net / g.adr) if unit == 'adr' else g.net
    return {'n': int(len(g)), 'mean': float(x.mean()) if len(g) else None, 'win': float((g.net > 0).mean()) if len(g) else None}


def gap(A, col, unit):
    B = A[A[col + '_3'].isin(['high', 'low'])]; x = (B.net / B.adr) if unit == 'adr' else B.net
    r = TN.boot_diff(B.td, x, B[col + '_3'] == 'high'); p1 = r['p_one_sided']
    return {**r, 'p_two_sided': float(min(1.0, 2 * min(p1, 1 - p1)))}


def holm2(p):
    o = np.argsort(p); ok = [False, False]
    if p[o[0]] <= 0.025:
        ok[o[0]] = True
        if p[o[1]] <= 0.05: ok[o[1]] = True
    return ok


def analyze(A, unit, test):
    res = {'n_trades': int(len(A)), 'n_with_both': int((A.VOL.notna() & A.PART.notna()).sum()), 'corr_vol_part': float(A[['VOL', 'PART']].corr().iloc[0, 1])}
    for col in ('VOL', 'PART'):
        A[col + '_3'] = thirds(A[col])
        res[col] = {'cuts': [float(v) for v in A[col].quantile([1 / 3, 2 / 3])], 'thirds': {t: desc(A[A[col + '_3'] == t], unit) for t in ('low', 'mid', 'high')},
                    'gap_high_minus_low': gap(A, col, unit),
                    'by_window': {w: {t: desc(g[g[col + '_3'] == t], unit) for t in ('low', 'mid', 'high')} for w, g in A.groupby('win')},
                    'hour10': {t: desc(A[(A[col + '_3'] == t) & (A.em >= 600) & (A.em < 660)], unit) for t in ('low', 'mid', 'high')}}
    res['vol_by_part'] = {f'VOL {a} / PART {b}': desc(A[(A.VOL_3 == a) & (A.PART_3 == b)], unit) for a in ('low', 'mid', 'high') for b in ('low', 'mid', 'high')}
    if test:
        ps = [res['VOL']['gap_high_minus_low']['p_two_sided'], res['PART']['gap_high_minus_low']['p_two_sided']]; h = holm2(ps)
        res['VOL']['pass_holm'], res['PART']['pass_holm'] = h[0], h[1]
    return res


def selftest():
    ok = []
    arr = {f'2020-01-{d:02d}': np.full(NK, 10.0) for d in range(1, 31)}; arr['2020-01-30'] = np.full(NK, 20.0); s = sorted(arr)
    ok.append(('ratio: today 20 vs prior median 10 = 2', ratio(arr, s, '2020-01-30', 5) == 2.0))
    ok.append(('ratio: fewer than 20 prior sessions -> NaN', np.isnan(ratio(arr, s, '2020-01-10', 5))))
    arr2 = {**{f'2019-10-{d:02d}': np.full(NK, 10.0) for d in range(1, 21)}, '2020-01-30': np.full(NK, 20.0)}
    ok.append(('ratio: references older than 45 days -> NaN', np.isnan(ratio(arr2, sorted(arr2), '2020-01-30', 5))))
    ok.append(('thirds split', list(thirds([1, 2, 3, 4, 5, 6])) == ['low', 'low', 'mid', 'mid', 'high', 'high']))
    ok.append(('holm two tests', holm2([0.01, 0.04]) == [True, True] and holm2([0.03, 0.04]) == [False, False] and holm2([0.01, 0.2]) == [True, False]))
    ok.append(('signal minute 09:30 -> index 0', int(TN.et_mod(930 * 60)) - 570 == 0))
    for n, v in ok: print('PASS' if v else 'FAIL', n)
    print(f'{sum(v for _, v in ok)}/{len(ok)}'); return all(v for _, v in ok)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--selftest', action='store_true'); a = ap.parse_args()
    if not selftest() or a.selftest: return
    os.makedirs(OUT, exist_ok=True); resf = os.path.join(OUT, 'result.json')
    if os.path.exists(resf): sys.exit('result.json exists: the one look (1319) is spent')
    rp = X.BE.picker_days(); res = {'look': LOOK_ID}
    for mkt, unit, test in (('NQ', 'pts', True), ('ES', 'adr', False)):
        R, P = session_arrays(mkt); A = add_readings(X.trades(mkt, X.quantiles(mkt), rp), R, P)
        if mkt == 'NQ':
            assert len(A) == 313 and abs(A.net.mean() - 2.958) < 0.01, 'NQ trades do not match the published set'
            res['NQ_adr'] = {c: analyze(A.copy(), 'adr', False)[c]['gap_high_minus_low'] for c in ('VOL', 'PART')}
        A.to_parquet(os.path.join(OUT, f'{mkt.lower()}_trades.parquet')); res[mkt] = analyze(A, unit, test)
        print(mkt, 'done', len(A), flush=True)
    R, P = session_arrays('NQ'); parts = []
    for w in X.BE.WINS:
        K, _ = X.BE.breakout_rows(w); K = K[~K.td.isin(rp)]; parts.append(pd.DataFrame({'win': w, 'td': K.td, 't': K.e - 1, 'net': K.ref, 'adr': K.adr}))
    Bk = pd.concat(parts, ignore_index=True); Bk['em'] = TN.et_mod((Bk.t + 1) * 60)
    Bk = add_readings(Bk, R, P); res['NQ_breakout_described'] = {c: v for c, v in analyze(Bk, 'pts', False).items() if c in ('VOL', 'PART', 'n_trades', 'n_with_both')}
    for c in ('VOL', 'PART'):
        nq, es = res['NQ'][c]['gap_high_minus_low']['diff'], res['ES'][c]['gap_high_minus_low']['diff']
        res[c + '_verdict'] = 'SHOWN' if res['NQ'][c]['pass_holm'] and np.sign(nq) == np.sign(es) else ('NQ PASS, ES DISAGREES' if res['NQ'][c]['pass_holm'] else 'NOT SHOWN')
    json.dump(res, open(resf, 'w'), indent=1, default=float)
    print(json.dumps({k: res[k] for k in ('VOL_verdict', 'PART_verdict')}))


if __name__ == '__main__':
    main()
