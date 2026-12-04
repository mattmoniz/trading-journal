"""Row 279: the bigger-picture daily lean (row 238's frozen recipe) on 2013-12..2019-12, a window the model has never been scored on
(prereg docs/HTF_VAULT_TEST_PREREG_20261204.md; family htf_vault_test_20261204). The user (12-04) chose option B: the 2010-16 vault + a CFTC COT
2009-16 fetch. Everything is row 238's code (htf_direction: block grid, inputs, targets, centring, s_lean, walk_forward with LGB_HTF, gates;
features_v3_fix.f_cot_v3; fetch_cot's API path; hr-022); only the data directory and the fold list change.
Data: the 10-year Sierra stitched minutes (scratch/quant/roll, one source for 2010-2019, cut at 2019-12-31: nothing from 2020 on, and none of
the sealed year, ever loads); COT = CFTC API rows before 2016 (parity-checked against our 2016+ file) + the existing file.
--prep (bars, COT fetch, blocks; outcome-free) | --counts | --selftest | --run --user-go "<words>"."""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import features_bars as FB  # noqa: E402
import htf_direction as HD  # noqa: E402
import features_htf as HTF  # noqa: E402
import fetch_cot as FC  # noqa: E402
import train_v2 as V2  # noqa: E402

FAMILY = 'htf_vault_test_20261204'
PREREG = 'docs/HTF_VAULT_TEST_PREREG_20261204.md'
VD = os.path.join(ROOT, 'scratch', 'stat_model', 'htf_vault')
SRC = os.path.join(ROOT, 'scratch', 'quant', 'roll')
CUT = pd.Timestamp('2019-12-31')
FOLDS = [(str(y + 1), pd.Timestamp(f'{y}-12-14'), pd.Timestamp(f'{y + 1}-12-13')) for y in range(2013, 2019)]   # test 2013-12-14..2019-12-13
SHUT_2013 = ('2013-10-01', '2013-10-16')
ROOTS = ('NQ', 'ES')
FROZEN = json.load(open(os.path.join(FB.SM, 'htf_dir', 'feature_list_frozen.json')))['columns']
ORIG_SM = FB.SM


def use_vault():
    FB.SM = VD                                         # load_stitched + f_cot_v3 read from the vault directory
    HD.OUT = VD
    V2.folds = lambda: FOLDS


def prep_bars():
    os.makedirs(VD, exist_ok=True)
    link = os.path.join(VD, 'bars_1m')                # per-contract minutes for HTF.roll_offsets (2010-19 contracts; identical files on overlap)
    if not os.path.exists(link):
        os.symlink(os.path.join(ROOT, 'scratch', 'quant', 'bars_1m_all'), link)
    for r in ('NQ', 'ES', 'ZN'):
        st = pd.read_parquet(os.path.join(SRC, f'stitched_1m_{r}.parquet'), filters=[('trade_date', '<=', CUT)])
        assert st.trade_date.max() <= CUT and st.trade_date.min() < pd.Timestamp('2010-04-01')
        st.to_parquet(os.path.join(VD, f'stitched_1m_{r}.parquet'))
        print(r, 'bars', len(st), str(st.trade_date.min())[:10], '..', str(st.trade_date.max())[:10], flush=True)


def prep_cot():
    old = pd.read_parquet(os.path.join(ORIG_SM, 'cot_tff_2016_2026.parquet'))
    cols = list(old.columns)
    api = FC.api_frame(cols, since='2009-01-01')
    n_shared, n_bad = FC.api_parity(old, api)
    if n_shared < 100 or n_bad:
        sys.exit(f'COT API parity FAILED: {n_bad} of {n_shared} shared rows differ on {FC.CORE}')
    new = api[(api.as_of_date < old.as_of_date.min()) & api.series.notna()].copy()
    asof = pd.to_datetime(new.as_of_date)
    avail = asof + pd.Timedelta(days=7) + pd.Timedelta(hours=18)           # fetch_cot's rule (rebuild), plus the 2013 shutdown window
    for a, b in FC.SHUTDOWNS + [SHUT_2013]:
        m = (asof + pd.Timedelta(days=7) >= a) & (asof <= b)
        avail[m] = pd.Timestamp(b) + pd.Timedelta(weeks=8) + pd.Timedelta(hours=18)
    new['available_from_et'] = avail
    new['availability_rule'] = FC.RULE + '; 2013-10-01..10-16 shutdown added (row 279)'
    for c in cols:
        if c not in new.columns:
            new[c] = np.nan
        if pd.api.types.is_string_dtype(old[c]):                         # text-typed columns in the zip history (not read by the model)
            new[c] = new[c].map(lambda v: None if pd.isna(v) else str(v)).astype(old[c].dtype)
        elif c in FC.CORE:
            new[c] = new[c].astype(old[c].dtype)
    out = pd.concat([new[cols], old], ignore_index=True).sort_values(['series', 'as_of_date']).reset_index(drop=True)
    out.to_parquet(os.path.join(VD, 'cot_tff_2016_2026.parquet'), index=False)
    cov = new.groupby('series').as_of_date.agg(['min', 'max', 'count']).to_dict('index')
    json.dump({'api_parity_shared': n_shared, 'api_parity_bad': n_bad, 'added': cov}, open(os.path.join(VD, 'cot_prep.json'), 'w'), indent=1)
    print('COT parity', n_shared, 'shared rows identical; added', {k: v['count'] for k, v in cov.items()}, flush=True)


def prep_blocks():
    use_vault()
    for r in ROOTS:
        HD.build(r)


def counts():
    use_vault()
    out = {}
    for r in ROOTS:
        B = pd.read_parquet(os.path.join(VD, f'blocks_{r}.parquet'))
        assert HD.input_columns(B) == FROZEN, 'inputs differ from row 238 frozen list'
        st = FB.load_stitched(r); offs = HTF.roll_offsets(st)
        yr = pd.DatetimeIndex(B.trade_date).year
        grp = {'cot': [c for c in FROZEN if c.startswith('cot_')], 'vix': [c for c in FROZEN if c.startswith('vix') or c == 'vvix'],
               'slow': ['rebal_gap_20d', 'vrp_20d'], 'price': [c for c in FROZEN if c.startswith(('htf_', 'roll_', 'd_', 'adr'))]}
        na = B[FROZEN].isna().groupby(yr).mean()
        te = B[(B.trade_date >= FOLDS[0][1]) & (B.trade_date <= FOLDS[-1][2])]
        out[r] = {'blocks': int(len(B)), 'span': [str(B.trade_date.min())[:10], str(B.trade_date.max())[:10]],
                  'test_blocks': int(len(te)), 'test_days': int(te.trade_date.nunique()),
                  'missing_share_by_year': {g: {int(k): round(float(v), 3) for k, v in na[c].mean(axis=1).items()} for g, c in grp.items()},
                  'roll_switches_unmeasured': int(len(HD.unmeasured_switches(st, offs)))}
    print(json.dumps(out, indent=1))
    json.dump(out, open(os.path.join(VD, 'counts.json'), 'w'), indent=1)
    return out


def pooled_ic(per_root):
    """Average of the two roots' per-day IC contributions on each day (a day with one root uses it alone); one-sided 20-day block p."""
    D = pd.concat({r: d for r, (ic, d) in per_root.items()}, axis=1).sort_index()
    daily = D.mean(axis=1, skipna=True)
    return float(daily.mean()), HD._block_boot_p(daily.to_numpy(), n=10000), daily


def run(user_go):
    use_vault()
    out_p = os.path.join(VD, 'result.json')
    if os.path.exists(out_p):
        sys.exit(f'already opened ({out_p})')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    for r in ROOTS:
        B = pd.read_parquet(os.path.join(VD, f'blocks_{r}.parquet'))
        assert HD.input_columns(B) == FROZEN
    lk = dict(family=FAMILY, dataWindow='2013-12-14..2019-12-13 NQ+ES daily lean (VAULT 2010-16 + 2016-19 never scored); training from 2010-03',
              kind='EXPLORE', tests=1, label='Row 279: row 238 daily lean walk-forward on the vault + 2016-19, pooled NQ+ES hour-cell rank IC',
              script='scripts/stat_model/htf_vault_test.py', prereg=PREREG, claimSlug=FAMILY, notes={'user_go': user_go, 'vault': True})
    rr = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if rr.returncode != 0:
        sys.exit('look not logged: ' + rr.stderr[-300:])
    res = {'look_id': json.loads(rr.stdout.strip().splitlines()[-1])['id'], 'prereg': PREREG, 'folds': [[f, str(a)[:10], str(b)[:10]] for f, a, b in FOLDS]}
    per_ic, per_daily = {}, {}
    for r in ROOTS:
        st = FB.load_stitched(r); offs = HTF.roll_offsets(st)
        B = pd.read_parquet(os.path.join(VD, f'blocks_{r}.parquet'))
        assert (st.index[B.pos.to_numpy()] + pd.Timedelta(minutes=1) == pd.DatetimeIndex(B.decision_ts)).all(), 'block grid drifted'
        Y = HD._targets_frame(st, offs, B)
        Y.to_parquet(os.path.join(VD, f'targets_{r}.parquet'), index=False)
        y, yc, te_us = Y.y.to_numpy(), Y.y_c.to_numpy(), Y.t_end_us.to_numpy()
        P = HD.walk_forward(B, y, te_us)
        assert P.trade_date.min() >= FOLDS[0][1] and P.trade_date.max() <= FOLDS[-1][2]
        rw = P.row.to_numpy(); days, cells, sl = P.trade_date.to_numpy(), P.et_hour.to_numpy(), P.s_lean.to_numpy()
        per_ic[r] = HD.rank_ic_daily(sl, yc[rw], days, cells)
        dm = HD.daily_return(sl, yc[rw], days); per_daily[r] = dm
        dd = pd.DatetimeIndex(dm.index)
        res[r] = {'blocks': int(len(P)), 'PRIMARY_row238_gates': HD.primary(sl, yc[rw], days, cells),
                  'by_year': HD._by(dm, dd.year), 'by_fold_ic': {f: HD.rank_ic_cells(g.s_lean, yc[g.row.to_numpy()], g.trade_date.to_numpy(),
                                                                                       g.et_hour.to_numpy(), n=500)[0] for f, g in P.groupby('fold')},
                  'always_long': float(HD.daily_return(np.ones(len(rw)), yc[rw], days).mean()), 'long_share': float((P.s_lean > 0).mean()),
                  'tradable_one_position_a_day': HD.tradable(P, Y, B, r)}
        P.assign(y_c=yc[rw]).to_parquet(os.path.join(VD, f'preds_{r}.parquet'), index=False)
    ic_p, p_ic, _ = pooled_ic(per_ic)
    dr = pd.concat(per_daily, axis=1).mean(axis=1, skipna=True)
    res['POOLED'] = {'ic': ic_p, 'p_ic': p_ic, 'ic_NQ': per_ic['NQ'][0], 'ic_ES': per_ic['ES'][0],
                     'daily_return': float(dr.mean()), 'p_daily_return': HD._block_boot_p(dr.to_numpy(), n=10000), 'days': int(len(dr))}
    pl = res['POOLED']
    res['PASS'] = bool(pl['ic'] > 0 and pl['p_ic'] < 0.05 and pl['ic_NQ'] > 0 and pl['ic_ES'] > 0 and pl['daily_return'] > 0)
    json.dump(res, open(out_p, 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


def selftest():
    ok = []
    use_vault()
    for r in ('NQ', 'ES', 'ZN'):
        st = pd.read_parquet(os.path.join(VD, f'stitched_1m_{r}.parquet'), columns=['trade_date'])
        ok.append((f'{r} bars 2010-03..2019-12-31 only (no 2020+, no sealed year)', bool(st.trade_date.max() <= CUT), str(st.trade_date.max())[:10]))
    ok.append(('folds: 6 yearly test windows 2013-12-14..2019-12-13, all before row 238\'s first test day 2019-12-14',
               len(FOLDS) == 6 and FOLDS[-1][2] < pd.Timestamp('2019-12-14') and V2.folds() == FOLDS, [f[0] for f in FOLDS]))
    c = pd.read_parquet(os.path.join(VD, 'cot_tff_2016_2026.parquet'))
    o = pd.read_parquet(os.path.join(ORIG_SM, 'cot_tff_2016_2026.parquet'))
    same = c[c.as_of_date >= o.as_of_date.min()].reset_index(drop=True)
    ok.append(('COT: 2016+ rows identical to the original file; pre-2016 rows from the API (parity checked at prep)',
               len(same) == len(o) and all((same[k].astype(str) == o.sort_values(['series', 'as_of_date']).reset_index(drop=True)[k].astype(str)).all()
                                           for k in FC.CORE + ['available_from_et']), json.load(open(os.path.join(VD, 'cot_prep.json')))))
    sh = c[(c.as_of_date >= '2013-09-24') & (c.as_of_date <= '2013-10-16') & (c.series == 'ES_CONSOL')]
    ok.append(('2013 shutdown: reports dated 09-24..10-16 available only from 2013-12-11 18:00', bool((pd.to_datetime(sh.available_from_et) >= pd.Timestamp('2013-12-11 18:00')).all()) and len(sh) > 0,
               sh[['as_of_date', 'available_from_et']].astype(str).values.tolist()))
    for r in ROOTS:
        B = pd.read_parquet(os.path.join(VD, f'blocks_{r}.parquet'))
        ok.append((f'{r} blocks: the 55 frozen inputs in order', HD.input_columns(B) == FROZEN, len(B)))
        Bo = pd.read_parquet(os.path.join(ORIG_SM, 'htf_dir', f'blocks_{r}.parquet'))
        m = B.merge(Bo, on='decision_ts', suffixes=('', '_o'))
        m = m[(m.trade_date >= '2017-01-01') & (m.trade_date <= '2019-11-30')]
        g_p = [k for k in FROZEN if k.startswith(('htf_', 'roll_', 'd_'))]; g_v = [k for k in FROZEN if k.startswith('vix')]
        g_c = [k for k in FROZEN if k.startswith('cot_')]
        agr = lambda mm, cs: float(np.nanmean([np.isclose(mm[k], mm[k + '_o'], rtol=1e-4, atol=1e-6, equal_nan=True).mean() for k in cs]))
        m19 = m[(m.trade_date >= '2019-04-01')]          # both COT histories hold a full 156-report window and are past the 2019 shutdown mask
        agree = {'price': agr(m, g_p), 'vix': agr(m, g_v), 'cot_2017_19': agr(m, g_c), 'cot_2019_04_11': agr(m19, g_c)}
        ok.append((f'{r} inputs agree with row 238 blocks on shared block times (price: different bar file, roll weeks may differ; COT: row 238 '
                   'started its 3-year ranks in 2016, so 2017-18 percentiles differ by construction; from 2019-04 they must agree)',
                   len(m) > 1000 and agree['vix'] > 0.99 and agree['cot_2019_04_11'] > 0.99 and agree['price'] > 0.90, {'shared_blocks': int(len(m)), **agree}))
    rng = np.random.default_rng(5)
    a = {r: HD.rank_ic_daily(rng.normal(size=2000), rng.normal(size=2000), np.repeat(np.arange(400), 5), rng.integers(0, 23, 2000)) for r in ROOTS}
    ic, p, d = pooled_ic(a)
    ok.append(('pooled IC = mean of the two roots on shared days', abs(ic - (a['NQ'][0] + a['ES'][0]) / 2) < 1e-12, round(ic, 5)))
    for name, good, info in ok:
        print(json.dumps({'test': name, 'ok': bool(good), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(g for _, g, _ in ok) else 'FAIL', 'passed': sum(bool(g) for _, g, _ in ok), 'total': len(ok)}))
    return all(g for _, g, _ in ok)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    for f in ('prep-bars', 'prep-cot', 'prep-blocks', 'counts', 'selftest', 'run'):
        ap.add_argument('--' + f, action='store_true')
    ap.add_argument('--user-go', default=None)
    a = ap.parse_args()
    if a.prep_bars: prep_bars()
    if a.prep_cot: prep_cot()
    if a.prep_blocks: prep_blocks()
    if a.counts: counts()
    if a.selftest: sys.exit(0 if selftest() else 1)
    if a.run: run(a.user_go)
