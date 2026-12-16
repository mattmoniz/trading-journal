"""Row 563: SILVER, FRESH WEEKLY LEVEL, first main-session touch WITH the move to the 13:25 settlement. Prereg docs/SILVER_WEEKLY_LEVEL_PREREG_20261214.md.
first_touches_w = stage M's first_touches (scripts/gold_crude/stage_m.py) with stage H's WEEKLY branch (stage_h.process_market): ISO-week groups,
period_hlc(is_week=True, min_days=3), calc_seven(..., 'W'), W_LEVELS. Everything else is stage M / H / E unchanged (silver's constants from stage_m_si).
Stages: selftest | parity (gold discovery, unsnapped, must equal stage H's saved H1_weekly no_outside_pit_before close row) | check (power, hash) | run (ONE look).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_w_si.py <selftest|parity|check|run>"""
import hashlib
import json
import os
import sys
from math import sqrt

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('scripts/gold_crude', 'scripts/quant', 'scripts/edge_plan'):
    sys.path.insert(0, os.path.join(REPO, p))
import stage_m_si as SI  # noqa: E402
import stage_c, stage_e, stage_h  # noqa: E402
from stage_ab import clock  # noqa: E402
from stage_c import build_grid  # noqa: E402
from stage_h import W_LEVELS, calc_seven, period_hlc, scan_touches  # noqa: E402

M = SI.M
FAMILY = CLAIM = 'silver_weekly_level_20261214'
SCRIPT, PREREG = 'scripts/gold_crude/stage_w_si.py', 'docs/SILVER_WEEKLY_LEVEL_PREREG_20261214.md'
OUT = f'{REPO}/scratch/gold_crude/stage_w_si'; PARITY, CHECK, RESULT = f'{OUT}/parity.json', f'{OUT}/check.json', f'{OUT}/result.json'
ALPHA = 0.05
CODE = [f'{REPO}/{SCRIPT}', f'{REPO}/scripts/gold_crude/stage_m_si.py'] + M.CODE


def file_hash():
    h = hashlib.sha256()
    for p in CODE:
        h.update(open(p, 'rb').read())
    return h.hexdigest()


def first_touches_w(root, d0, rep, d1, ts_lo, ts_hi, snapped):
    """stage_m.first_touches with stage H's weekly branch (the only four changes are marked WEEKLY)."""
    sp = M.spec_m(root); pit0, pit1, settle_off = M.pit_and_settle(root)
    cols = ['open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date']
    d = pd.read_parquet(f'{M.SC}/stitched_1m_{root}.parquet', columns=cols, filters=[('trade_date', '>=', d0), ('trade_date', '<=', d1)])
    assert d.trade_date.min() >= d0 and d.trade_date.max() <= d1
    assert not ((d.trade_date >= M.SEALED[0]) & (d.trade_date <= M.SEALED[1])).any(), 'a sealed-window bar was loaded'
    if ts_lo is not None:
        assert d.index.min() >= ts_lo
    if snapped:
        d = M.snap(d, sp['tick'], ('open', 'high', 'low', 'close'))
    r = M.sessions_m(root, d, d0, d1)
    _, of = clock(d.index)
    sel = d.trade_date.isin(r.trade_date[r.usable]).to_numpy() & (of < 1380)
    g = build_grid(d.trade_date.to_numpy('datetime64[D]')[sel], of[sel], *(d[k].to_numpy()[sel] for k in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')))
    del d, sel, of
    dates = g['dates']; rmap = r.set_index('trade_date')['contract']; contracts = [rmap[dt] for dt in dates]
    cdaily = M.contracts_daily([contracts[u] for u, dt in enumerate(dates) if dt >= rep], settle_off, ts_lo, ts_hi, sp['tick'], snapped)
    groups = {}
    for u, dt in enumerate(dates):
        if dt >= rep:
            iy, iw = dt.isocalendar()[:2]                                   # WEEKLY 1: ISO-week groups (stage H)
            groups.setdefault((iy, iw, contracts[u]), []).append(u)
    rows = []
    for gk, u_list in groups.items():
        hlc, why = period_hlc(cdaily[gk[2]], dates[u_list[0]], True, 3)    # WEEKLY 2: is_week=True, min_days=3 (stage H)
        if why or np.isnan(g['adr20'][u_list[0]]) or g['adr20'][u_list[0]] <= 0:
            continue
        piv = calc_seven(*hlc, sp['tick'], 'W')                            # WEEKLY 3: 'W' prefix
        for lname in W_LEVELS:                                             # WEEKLY 4: weekly level names
            f_row, _ = scan_touches(u_list, piv[lname], g, pit0, pit1, len(dates), contracts, lname)
            if f_row is not None:
                rows.append(f_row)
    df = pd.DataFrame(rows).sort_values(['u', 'k', 'level']).reset_index(drop=True) if rows else pd.DataFrame(columns=['u', 'level', 'k', 's', 'tbp', 'rej_close'])
    return df, dates, sp


def trades_w(root, d0, rep, d1, ts_lo, ts_hi, snapped):
    rows, dates, sp = first_touches_w(root, d0, rep, d1, ts_lo, ts_hi, snapped)
    return stage_e.to_trades(rows, dates, sp, rep, d1), sp


def silver_conf():
    d0 = pd.Timestamp('2018-11-01')
    return dict(d0=d0, rep=pd.Timestamp('2019-01-01'), d1=M.MAIN_END, ts_lo=M.session_start_utc(d0), ts_hi=M.MAIN_TS_HI)


def silver_early():
    return M.main_window('SI') | dict(d1=pd.Timestamp('2018-12-31'), ts_hi=pd.Timestamp('2019-01-01', tz='UTC'))


def selftest():
    assert W_LEVELS == ('WP', 'WR1', 'WS1', 'WR2', 'WS2', 'PWH', 'PWL')
    assert M.pit_and_settle('SI') == (865, 1165, 1165) and M.spec_m('SI')['cost'] == 11.60
    w = silver_conf(); assert w['rep'] > stage_c.D1 and w['d1'] < M.SEALED[0]
    print('stage_w_si selftest PASSED')


def parity():
    os.makedirs(OUT, exist_ok=True)
    T, _ = trades_w('GC', d0=stage_c.D0, rep=stage_c.D_REP, d1=stage_c.D1, ts_lo=None, ts_hi=stage_h.TS_MAX, snapped=False); F = T[T.fresh]
    saved = json.load(open(M.SAVED_H)); w = next(r for r in saved['markets']['GC']['h1'] if r['cut'] == 'no_outside_pit_before' and r['h'] == 'close')
    a = next(r for r in saved['markets']['GC']['h1'] if r['cut'] == 'all_7_pooled' and r['h'] == 'close')
    with_usd_f = float(F.gross.mean()); with_usd_a = float(T.gross.mean())
    ok = (len(F) == w['raw_real_events'] and abs(with_usd_f + w['raw_real_usd']) < 1e-6 and len(T) == a['raw_real_events'] and abs(with_usd_a + a['raw_real_usd']) < 1e-6)
    out = dict(passed=bool(ok), fresh=len(F), fresh_with_usd=with_usd_f, saved_fresh=w['raw_real_events'], saved_with=-w['raw_real_usd'],
               all=len(T), all_with_usd=with_usd_a, saved_all=a['raw_real_events'], saved_all_with=-a['raw_real_usd'], hash=file_hash() if ok else None)
    json.dump(out, open(PARITY, 'w'), indent=1, default=float); print(json.dumps(out, default=float)); sys.exit(0 if ok else 1)


def check():
    pa = json.load(open(PARITY)) if os.path.exists(PARITY) else {}
    assert pa.get('passed') and pa.get('hash') == file_hash(), 'parity must pass on this exact code first'
    x = stage_e.day_sums(pd.read_parquet(f'{M.SAVED_E}/trades_GC.parquet').query('fresh')).to_numpy(float); es_month = x.mean() / x.std(ddof=1)
    w = silver_conf(); per_year = pa['fresh'] / ((stage_c.D1 - stage_c.D_REP).days / 365.25); n = per_year * (w['d1'] - w['rep']).days / 365.25
    from scipy.stats import norm
    # effect in sd per event day: gold's weekly discovery gross 11.92 vs sd of a weekly fresh trade unknown here; use the monthly sd-scaled effect x (11.92 / monthly gross) as the guide
    g_month = pd.read_parquet(f'{M.SAVED_E}/trades_GC.parquet').query('fresh').gross.mean(); es = es_month * pa['fresh_with_usd'] / g_month
    out = dict(passed=True, hash=file_hash(), at=pd.Timestamp.now().isoformat(), event_days_expected=round(n), effect_sd_guide=float(es),
               pass_at_guide=float(norm.cdf(es * sqrt(n) - norm.ppf(1 - ALPHA))), pass_at_double=float(norm.cdf(2 * es * sqrt(n) - norm.ppf(1 - ALPHA))))
    json.dump(out, open(CHECK, 'w'), indent=1, default=float); print(json.dumps(out, indent=1, default=float))


def run():
    os.makedirs(OUT, exist_ok=True); mk = f'{OUT}/look_run.txt'
    if os.path.exists(RESULT):
        sys.exit('refused: already run')
    ok = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if not ok.get('passed') or ok.get('hash') != file_hash():
        sys.exit('refused: run parity + check on this exact code first (cv-111)')
    if not os.path.exists(mk):
        a = M.log_look(dict(family=FAMILY, dataWindow='SI stitched 1-min bars 2018-11..2025-05-16 (counted 2019-01..), 2011-05..2018-12 described',
                            kind='EXPLORE', tests=1, label='Row 563: silver fresh WEEKLY level, first main-session touch WITH the move to 13:25; 1 one-sided test at 0.05, 2019-01..2025-05-16',
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes={'code_sha256': file_hash()}))
        open(mk, 'w').write(f'look {a}\n')
    print(open(mk).read().strip(), flush=True)
    T, sp = trades_w('SI', snapped=True, **silver_conf()); F = T[T.fresh].reset_index(drop=True); F.to_parquet(f'{OUT}/trades_SI_counted.parquet', index=False)
    t = stage_e.test(F); fresh = stage_e.describe(F); t['passed'] = bool(np.isfinite(t['p']) and t['p'] <= ALPHA)
    t['fragile'] = bool(t['passed'] and not fresh.get('net_a_day_without_3_best_days', float('nan')) > 0)
    t['verdict'] = ('PASS, FRAGILE' if t['fragile'] else 'PASS') if t['passed'] else 'NOT SHOWN'
    res = {'SI': dict(test=t, beside=stage_e.beside(F), fresh=fresh, not_fresh=stage_e.describe(T[~T.fresh].reset_index(drop=True)))}
    M.show(res, ('SI',), 'THE LOOK: silver weekly, WITH, 2019-01..2025-05-16')
    E, _ = trades_w('SI', snapped=True, **silver_early()); EF = E[E.fresh]
    early = dict(trades=int(len(EF)), net=float(EF.net.mean()) if len(EF) else None, test=stage_e.test(EF.reset_index(drop=True)))
    print('silver 2011-18 (described):', json.dumps(early, default=float))
    Mo = pd.read_parquet(f'{REPO}/scratch/gold_crude/stage_m_si/trades_SI.parquet'); Mo = Mo[Mo.fresh]
    on = pd.to_datetime(F.date).isin(set(pd.to_datetime(Mo.date))).to_numpy()
    overlap = dict(weekly_on_monthly_days=int(on.sum()), net_on=float(F.net[on].mean()) if on.any() else None, net_off=float(F.net[~on].mean()) if (~on).any() else None,
                   test_off=stage_e.test(F[~on].reset_index(drop=True)))
    print('overlap with the monthly rule (described):', json.dumps(overlap, default=float))
    try:
        ctx = SI.context_split(F)
    except Exception as e:
        ctx = dict(error=str(e)[:300])
    print('context (described):', json.dumps(ctx, default=float))
    out = dict(look=open(mk).read().strip(), code_sha256=file_hash(), at=pd.Timestamp.now().isoformat(), market=res['SI'], silver_2011_18=early, monthly_overlap=overlap, context=ctx)
    open(RESULT, 'w').write(json.dumps(out, indent=1, default=float)); print('wrote', RESULT)


if __name__ == '__main__':
    {'selftest': selftest, 'parity': parity, 'check': check, 'run': run}[sys.argv[1]]()
