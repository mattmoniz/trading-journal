"""Confirmation read of 'tell only in BALANCE' (docs/TELL_BALANCE_ONLY_PREREG_20261128.md, register row 210).
The SAME V1 tell rule and context builder as run_trade.py (hr-022), on scratch/volbars500_20260615 (2026-06-15..10-27),
regime from the shared scripts/fire_sim/va_ib_regime.compute_causal_va_ib. ONE read (log the look first, hr-023).
Usage: scratch/.venv/bin/python -W ignore scripts/amt_vbars/tell_balance_confirm.py --look-id N"""
import glob
import json
import os
import pathlib
import sys

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'scripts' / 'fire_sim'))
sys.path.insert(0, str(ROOT / 'scripts' / 'msm'))
import vbars as V  # noqa: E402
import trade as T  # noqa: E402
import va_ib_regime as R  # noqa: E402
import store  # noqa: E402

CONF_ROOT = str(ROOT / 'scratch' / 'volbars500_20260615')
START, END = '2026-06-15', '2026-10-27'
SEED, BOOT = 20261128, 5000


def build_contexts():
    V.ROOT = CONF_ROOT
    dates = sorted(os.path.basename(p)[:10] for p in glob.glob(CONF_ROOT + '/*.bars.tsv'))
    dates = [d for d in dates if START <= d <= END]
    assert all(not ('2025-05-17' <= d <= '2026-06-14') for d in dates), 'sealed window'
    sess, stats = {}, {}
    for d in dates:
        try:
            S = V.load_session(d)
        except Exception as e:  # noqa: BLE001
            print('skip', d, e)
            continue
        sess[d] = S
        stats[d] = V.session_stats(S)
    ks = sorted(sess)
    ctxs = {}
    for i, d in enumerate(ks):   # identical warm-up to run_trade.py
        if i < 20:
            continue
        prior = ks[i - 20:i]
        rngs = [stats[p][0] for p in prior if not np.isnan(stats[p][0])]
        if len(rngs) < 15:
            continue
        base = {h: float(np.mean([stats[p][1][h] for p in prior if h in stats[p][1]])) for h in range(24) if sum(h in stats[p][1] for p in prior) >= 15}
        c = T.prep(sess[d], float(np.mean(rngs)), base)
        if c is not None:
            ctxs[d] = c
    return sess, ctxs


def load_regime_inputs():
    import psycopg2
    env = {}
    for line in open(ROOT / '.env', encoding='utf-8'):
        if '=' in line and not line.lstrip().startswith('#'):
            k, v = line.strip().split('=', 1)
            env[k] = v.strip().strip('"').strip("'")
    conn = psycopg2.connect(host=env.get('DB_HOST', 'localhost'), port=int(env.get('DB_PORT', 5432)), dbname=env['DB_NAME'], user=env['DB_USER'], password=env['DB_PASSWORD'])
    try:
        bars = pd.read_sql("SELECT ts, open::float AS open, high::float AS high, low::float AS low, close::float AS close, COALESCE(volume,0)::float AS vol "
                           "FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= '2026-06-14 18:00:00' AND ts < '2026-10-27 18:00:00' ORDER BY ts", conn)
        va = pd.read_sql("SELECT trade_date::text AS trade_date, poc::float AS poc, vah::float AS vah, val::float AS val, session_high::float AS session_high, "
                         "session_low::float AS session_low, session_close::float AS session_close FROM developing_value_log "
                         "WHERE trade_date >= '2026-06-01' AND trade_date <= '2026-10-27' ORDER BY trade_date", conn)
    finally:
        conn.close()
    by_day = R.bars_dict_by_eff_day(R.annotate_bars_eff_day(bars))
    return by_day, R.va_map_from_df(va)


def day_block_gap_ci(df, rng):
    days = df['date'].unique()
    by = {d: g for d, g in df.groupby('date')}
    gaps = []
    for _ in range(BOOT):
        pick = rng.choice(days, len(days), replace=True)
        s = pd.concat([by[d] for d in pick])
        e, b = s[s.reg == 'EXPANSION'].net, s[s.reg == 'BALANCE'].net
        if len(e) and len(b):
            gaps.append(e.mean() - b.mean())
    return float(np.percentile(gaps, 5)), float(np.percentile(gaps, 95))


def main():
    if '--look-id' not in sys.argv:
        sys.exit('refusing: log the research look first and pass --look-id (hr-023)')
    look_id = int(sys.argv[sys.argv.index('--look-id') + 1])
    sess, ctxs = build_contexts()
    trades = []
    rep = dict(fires=0, skip=0, trades=0, fallback=0)
    for d, c in ctxs.items():
        trades += T.simulate(c, 'V1', rep)
    by_day, va_map = load_regime_inputs()
    svd = sorted(va_map)
    rows = []
    for t in trades:
        d = str(t['date']); S = sess[d]
        pos = {int(i): k for k, i in enumerate(S['idx'])}
        k = pos.get(int(t['sig']))
        if k is None:
            continue
        t_sec = int(store.session_open_utc_us(d) // 1_000_000 + S['end'][k])
        reg, sub, _ = R.compute_causal_va_ib(by_day.get(d), R.get_prior_va(va_map, svd, d), (t_sec // 60) * 60, 'RTH')
        ed = 1 if sub == 'EXPANSION_UP' else (-1 if sub == 'EXPANSION_DN' else 0)
        rows.append(dict(date=d, dir=int(t['dir']), net=float(t['net']), reg=reg, with_exp=(reg == 'EXPANSION' and int(t['dir']) == ed),
                         et_hour=pd.Timestamp(t_sec, unit='s', tz='UTC').tz_convert('America/New_York').hour))
    df = pd.DataFrame(rows)
    df = df[df.reg != 'MISSING']
    e, b = df[df.reg == 'EXPANSION'], df[df.reg == 'BALANCE']
    gap = float(e.net.mean() - b.net.mean()) if len(e) and len(b) else float('nan')
    lo, hi = day_block_gap_ci(df, np.random.default_rng(SEED))
    delta = float(-e.net.sum())
    if len(e) < 40 or len(b) < 40:
        verdict = 'INCONCLUSIVE (N floor)'
    elif hi < 0 and delta > 0:
        verdict = 'PASS'
    elif gap >= 0:
        verdict = 'FAIL'
    else:
        verdict = 'INCONCLUSIVE'
    mid = sorted(df.date.unique())[len(df.date.unique()) // 2]
    out = {'look_id': look_id, 'window': f'{START}..{END}', 'sessions_usable': len(ctxs), 'n_trades': len(df),
           'balance': {'n': len(b), 'mean': round(float(b.net.mean()), 2), 'total': round(float(b.net.sum()), 2)},
           'expansion': {'n': len(e), 'mean': round(float(e.net.mean()), 2), 'total': round(float(e.net.sum()), 2)},
           'gap': round(gap, 2), 'gap_ci90': [round(lo, 2), round(hi, 2)], 'stand_down_delta': round(delta, 2), 'verdict': verdict,
           'reported': {
               'by_dir': {str(k): {r: round(float(g[g.reg == r].net.mean()), 2) for r in ('BALANCE', 'EXPANSION') if (g.reg == r).any()} for k, g in df.groupby('dir')},
               'expansion_with_vs_against': {'with': round(float(e[e.with_exp].net.mean()), 2) if e.with_exp.any() else None, 'against': round(float(e[~e.with_exp].net.mean()), 2) if (~e.with_exp).any() else None},
               'halves_gap': {h: round(float(g[g.reg == 'EXPANSION'].net.mean() - g[g.reg == 'BALANCE'].net.mean()), 2) for h, g in (('H1', df[df.date < mid]), ('H2', df[df.date >= mid]))},
               'by_hour': {int(h): {r: round(float(g[g.reg == r].net.mean()), 2) for r in ('BALANCE', 'EXPANSION') if (g.reg == r).any()} for h, g in df.groupby('et_hour')},
           }}
    path = ROOT / 'reports' / 'tell_balance_confirm_2026-11-28.json'
    json.dump(out, open(path, 'w'), indent=2)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
