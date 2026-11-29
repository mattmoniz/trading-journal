#!/usr/bin/env python3
"""ODTE_ORB only in EXPANSION: sealed confirmation (docs/ODTE_EXPANSION_ONLY_PREREG_20261129.md, register row 211).
Two separate commands (cv-111, never chained):
  --explore-check            the exact pipeline on the non-sealed window; must reproduce J154 (N 248; EXP 120 +65.85; BAL 128 -29.83)
  --sealed --look-id N       the ONE sealed read, after spendSealedLook() returned N
Reuses (hr-022): profit_capture.reconstruct_odte_orb_specs + simulate_timed_profit_lock (BASELINE), va_ib_regime."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import profit_capture as PC  # noqa: E402
import va_ib_regime as R  # noqa: E402

EXPECTED = {'n': 248, 'exp_n': 120, 'exp_mean': 65.85, 'bal_n': 128, 'bal_mean': -29.83}


def load_bars_and_va(lo, hi):
    e = PC.EB.load_env()
    import psycopg2
    conn = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    try:
        bars = pd.read_sql("SELECT ts, open::float AS open, high::float AS high, low::float AS low, close::float AS close, COALESCE(volume,0)::float AS vol "
                           "FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s AND ts < %s ORDER BY ts", conn, params=(lo, hi))
        va = pd.read_sql("SELECT trade_date::text AS trade_date, poc::float AS poc, vah::float AS vah, val::float AS val, session_high::float AS session_high, "
                         "session_low::float AS session_low, session_close::float AS session_close FROM developing_value_log "
                         "WHERE trade_date >= %s::date - 10 AND trade_date < %s::date ORDER BY trade_date", conn, params=(lo[:10], hi[:10]))
    finally:
        conn.close()
    return R.bars_dict_by_eff_day(R.annotate_bars_eff_day(bars)), R.va_map_from_df(va)


def run(sealed):
    specs = PC.reconstruct_odte_orb_specs(end_date='2026-11-25', sealed_only=sealed)
    rows = []
    by_year = {}
    for sp in specs:
        d = str(sp['eff_d'])
        y = d[:4]
        if y not in by_year:
            by_year[y] = load_bars_and_va(f'{int(y) - 1}-12-20 18:00:00', f'{int(y) + 1}-01-03 00:00:00')
        bars_by_day, va_map = by_year[y]
        svd = sorted(va_map)
        tsess = PC.store.load_session(d, 'NQ')
        if tsess is None or len(tsess) == 0:
            continue
        res = PC.simulate_timed_profit_lock(tsess['sec'].values, tsess['price'].values, sp['t_dec'], sp['t_close'], sp['side'],
                                            sp['entry_lo'], sp['entry_hi'], sp['stop'], PC.FILLS.live_band(0.0), rth=True, contracts=1, mode='BASELINE')
        t_dec_sec = int(PC.store.session_open_utc_us(d) // 1_000_000 + sp['t_dec'])
        reg, sub, _ = R.compute_causal_va_ib(bars_by_day.get(d), R.get_prior_va(va_map, svd, d), (t_dec_sec // 60) * 60, 'RTH')
        rows.append({'date': d, 'side': int(sp['side']), 'net': float(res['dollars']), 'reg': reg})
    df = pd.DataFrame(rows)
    df = df[df.reg != 'MISSING']
    e, b = df[df.reg == 'EXPANSION'], df[df.reg == 'BALANCE']
    out = {'n': int(len(df)), 'exp_n': int(len(e)), 'exp_mean': round(float(e.net.mean()), 2) if len(e) else None,
           'bal_n': int(len(b)), 'bal_mean': round(float(b.net.mean()), 2) if len(b) else None,
           'gap': round(float(e.net.mean() - b.net.mean()), 2) if len(e) and len(b) else None,
           'stand_down_balance_delta': round(float(-b.net.sum()), 2),
           'by_side': {str(k): {r: round(float(g[g.reg == r].net.mean()), 2) for r in ('EXPANSION', 'BALANCE') if (g.reg == r).any()} for k, g in df.groupby('side')},
           'window': f"{df.date.min()}..{df.date.max()}" if len(df) else None}
    if len(df):
        mid = sorted(df.date.unique())[len(df.date.unique()) // 2]
        out['halves_gap'] = {h: (round(float(g[g.reg == 'EXPANSION'].net.mean() - g[g.reg == 'BALANCE'].net.mean()), 2) if (g.reg == 'EXPANSION').any() and (g.reg == 'BALANCE').any() else None)
                             for h, g in (('H1', df[df.date < mid]), ('H2', df[df.date >= mid]))}
    return out


def main():
    if '--explore-check' in sys.argv:
        out = run(False)
        print(json.dumps(out, indent=1))
        ok = all(abs((out[k] or 0) - v) < 0.01 for k, v in EXPECTED.items())
        print('EXPLORE CHECK', 'PASS' if ok else f'FAIL (expected {EXPECTED})')
        sys.exit(0 if ok else 1)
    if '--sealed' in sys.argv:
        if '--look-id' not in sys.argv:
            sys.exit('refusing: --sealed needs --look-id from spendSealedLook() (hr-023)')
        out = run(True)
        out['look_id'] = int(sys.argv[sys.argv.index('--look-id') + 1])
        ok_n = out['exp_n'] >= 20 and out['bal_n'] >= 20
        if not ok_n:
            out['verdict'] = 'INCONCLUSIVE (N floor)'
        elif out['gap'] > 0 and out['stand_down_balance_delta'] > 0:
            out['verdict'] = 'PASS'
        else:
            out['verdict'] = 'FAIL'
        json.dump(out, open(os.path.join(HERE, '..', '..', 'reports', 'odte_expansion_sealed_2026-11-29.json'), 'w'), indent=2)
        print(json.dumps(out, indent=1))
        return
    sys.exit('usage: --explore-check | --sealed --look-id N')


if __name__ == '__main__':
    main()
