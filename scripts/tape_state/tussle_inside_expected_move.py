"""Register row 473: inside-the-tussle entries on big vs small expected-move days (prereg docs/TUSSLE_INSIDE_EXPECTED_MOVE_PREREG_20261212.md).
IV  = prior session's VXN (NQ) / VIX (ES) close / its median over the prior 250 sessions.
ADR = the trade's ADR20 / the median ADR20 over the prior 250 sessions.
Sealed days never used; >= 150 reference sessions within 400 calendar days, else the trade is left out.
Tests: high minus low third on NQ (two-sided, Holm 0.05), ES same sign. Look 1320 logged at registration.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_inside_expected_move.py [--selftest]"""
import os, sys, json, argparse, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'msm')): sys.path.insert(0, p)
import tussle_10am_es as X, tussle_inside_busy_day as BD  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_inside_expected_move'); LOOK_ID = 1320
NREF, MINREF, SPAN = 250, 150, 400; IVSYM = {'NQ': 'VXN', 'ES': 'VIX'}


def rel_to_past(series, td, prior_only=True):
    """series: pd.Series indexed by date str (sorted, sealed removed). Value of the last date < td (prior session) / median of the NREF dates before it."""
    idx = series.index; i = idx.searchsorted(td) - (1 if prior_only else 0)
    if not prior_only:
        if i >= len(idx) or idx[i] != td: return np.nan
    if i < MINREF: return np.nan
    ref = series.iloc[max(0, i - NREF):i]
    if len(ref) < MINREF or (datetime.date.fromisoformat(td) - datetime.date.fromisoformat(ref.index[0])).days > SPAN: return np.nan
    m = np.median(ref.to_numpy(float))
    return float(series.iloc[i] / m) if m > 0 else np.nan


def iv_series(mkt):
    s = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', f'iv_daily_{IVSYM[mkt]}.csv'))
    s = s[~s.trade_date.map(BD.sealed)].drop_duplicates('trade_date').set_index('trade_date').close.sort_index()
    return s[s > 0]


def adr_series(mkt):
    H = pd.concat([pd.read_parquet(X.path(mkt, w, 'hazard'), columns=['td', 'adr']).drop_duplicates('td') for w in X.BE.WINS])
    H = H[~H.td.map(BD.sealed)].drop_duplicates('td').set_index('td').adr.sort_index()
    return H[H > 0]


def readings(A, mkt):
    iv, ad = iv_series(mkt), adr_series(mkt)
    A = A.copy(); A['IV'] = [rel_to_past(iv, td, True) for td in A.td]; A['ADRR'] = [rel_to_past(ad, td, False) for td in A.td]
    return A


def analyze(A, unit, test):
    res = {'n_trades': int(len(A)), 'n_with_both': int((A.IV.notna() & A.ADRR.notna()).sum()), 'corr_iv_adr': float(A[['IV', 'ADRR']].corr().iloc[0, 1])}
    for col in ('IV', 'ADRR'):
        A[col + '_3'] = BD.thirds(A[col])
        res[col] = {'cuts': [float(v) for v in A[col].quantile([1 / 3, 2 / 3])],
                    'thirds': {t: {**BD.desc(A[A[col + '_3'] == t], unit), 'tgt_rate': float((A[A[col + '_3'] == t].why == 'TGT').mean()) if 'why' in A else None} for t in ('low', 'mid', 'high')},
                    'gap_high_minus_low': BD.gap(A, col, unit),
                    'by_window': {w: {t: BD.desc(g[g[col + '_3'] == t], unit) for t in ('low', 'mid', 'high')} for w, g in A.groupby('win')},
                    'hour10': {t: BD.desc(A[(A[col + '_3'] == t) & (A.em >= 600) & (A.em < 660)], unit) for t in ('low', 'mid', 'high')}}
    res['iv_by_adr'] = {f'IV {a} / ADR {b}': BD.desc(A[(A.IV_3 == a) & (A.ADRR_3 == b)], unit) for a in ('low', 'mid', 'high') for b in ('low', 'mid', 'high')}
    if test:
        ps = [res['IV']['gap_high_minus_low']['p_two_sided'], res['ADRR']['gap_high_minus_low']['p_two_sided']]; h = BD.holm2(ps)
        res['IV']['pass_holm'], res['ADRR']['pass_holm'] = h[0], h[1]
    return res


def selftest():
    ok = []; d = pd.date_range('2019-01-01', periods=400, freq='D').strftime('%Y-%m-%d'); s = pd.Series(np.r_[np.full(399, 10.0), 20.0], index=d)
    ok.append(('rel_to_past prior session: day after the spike = 2.0', rel_to_past(s, '2020-02-05', True) == 2.0))
    ok.append(('rel_to_past same day: the spike day itself = 2.0, the day before = 1.0', rel_to_past(s, d[-1], False) == 2.0 and rel_to_past(s, d[-2], False) == 1.0))
    ok.append(('too few reference sessions -> NaN', np.isnan(rel_to_past(s, d[100], True))))
    gap_s = pd.Series(np.full(300, 10.0), index=pd.date_range('2015-01-01', periods=300, freq='D').strftime('%Y-%m-%d'))
    ok.append(('references older than 400 days -> NaN', np.isnan(rel_to_past(gap_s, '2020-01-01', True))))
    for n, v in ok: print('PASS' if v else 'FAIL', n)
    print(f'{sum(v for _, v in ok)}/{len(ok)}'); return all(v for _, v in ok)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--selftest', action='store_true'); a = ap.parse_args()
    if not selftest() or a.selftest: return
    os.makedirs(OUT, exist_ok=True); resf = os.path.join(OUT, 'result.json')
    if os.path.exists(resf): sys.exit('result.json exists: the one look (1320) is spent')
    rp = X.BE.picker_days(); res = {'look': LOOK_ID}
    for mkt, unit, test in (('NQ', 'pts', True), ('ES', 'adr', False)):
        A = readings(X.trades(mkt, X.quantiles(mkt), rp), mkt)
        if mkt == 'NQ':
            assert len(A) == 313 and abs(A.net.mean() - 2.958) < 0.01, 'NQ trades do not match the published set'
            res['NQ_adr_units'] = {c: analyze(A.copy(), 'adr', False)[c]['gap_high_minus_low'] for c in ('IV', 'ADRR')}
            D = A[A.win == 'discover'].copy(); D['pts3'] = BD.thirds(D.adr)
            res['NQ_2023_26_by_adr20_points'] = {'cuts_pts': [float(v) for v in D.adr.quantile([1 / 3, 2 / 3])],
                                                 'thirds': {t: {**BD.desc(D[D.pts3 == t], 'pts'), 'adr_range': [float(D[D.pts3 == t].adr.min()), float(D[D.pts3 == t].adr.max())]} for t in ('low', 'mid', 'high')}}
        A.to_parquet(os.path.join(OUT, f'{mkt.lower()}_trades.parquet')); res[mkt] = analyze(A, unit, test); print(mkt, 'done', len(A), flush=True)
    parts = []
    for w in X.BE.WINS:
        K, _ = X.BE.breakout_rows(w); K = K[~K.td.isin(rp)]; parts.append(pd.DataFrame({'win': w, 'td': K.td, 'em': 0, 'net': K.ref, 'adr': K.adr}))
    Bk = readings(pd.concat(parts, ignore_index=True), 'NQ')
    res['NQ_breakout_described'] = {c: v for c, v in analyze(Bk, 'pts', False).items() if c in ('IV', 'ADRR', 'n_trades')}
    for c in ('IV', 'ADRR'):
        nq, es = res['NQ'][c]['gap_high_minus_low']['diff'], res['ES'][c]['gap_high_minus_low']['diff']
        res[c + '_verdict'] = 'SHOWN' if res['NQ'][c]['pass_holm'] and np.sign(nq) == np.sign(es) else ('NQ PASS, ES DISAGREES' if res['NQ'][c]['pass_holm'] else 'NOT SHOWN')
    json.dump(res, open(resf, 'w'), indent=1, default=float); print(json.dumps({k: res[k] for k in ('IV_verdict', 'ADRR_verdict')}))


if __name__ == '__main__':
    main()
