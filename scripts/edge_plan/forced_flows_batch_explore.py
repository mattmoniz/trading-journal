#!/usr/bin/env python3
"""9-Year EXPLORE Forced-Flow Batch (#2-#6): CTA Flip Days, T+1 Margin-Call Clock, Post-OPEX Unpinning, Commodity Expiry & JHEQX Collar.

Strictly EXPLORE only (2016-09-09..2025-05-16): NEVER reads VAULT (2010-2016) or SEALED (2025-2026).
Stages: count | look | run (refused without look.txt).
"""
import json, math, os, subprocess, sys, time
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import alpha_hunt_9y_scan as A  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'forced_flows_batch')
MK = os.path.join(OUT, 'look.txt')
FAMILY = 'forced_flows_batch_explore_20261217'
SCRIPT = 'scripts/edge_plan/forced_flows_batch_explore.py'
ROOTS = ('NQ', 'ES', 'RTY', 'GC', 'CL', 'SI', '6E', '6J', 'ZN')


def load_enriched():
    # Reuse our clean 9-year EXPLORE daily snapshot table (strictly 2016-09-09..2025-05-16!)
    df = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'alpha_hunt_9y', 'daily_snapshots_explore.parquet'))
    out = {}
    for r in ROOTS:
        g = df[df.root == r].sort_values('trade_date').reset_index(drop=True).copy()
        dt = pd.to_datetime(g['trade_date'])
        g['year'] = dt.dt.year
        g['month'] = dt.dt.month
        g['dom'] = dt.dt.day
        g['dow'] = dt.dt.dayofweek
        cls = g['p_958']
        # Strictly causal prior-day closes (<= T-1)
        c1 = cls.shift(1); c2 = cls.shift(2)
        g['ret_1d_r'] = (c1 - c2) / g['adr20']
        g['ret_5d_r'] = (c1 - cls.shift(6)) / g['adr20']

        # #2 CTA Flip Days: MA50 / MA200 cross AND 20d / 55d Donchian breakout strictly on T-1!
        ma50 = c1.rolling(50, min_periods=45).mean()
        ma50_prev = c2.rolling(50, min_periods=45).mean()
        ma200 = c1.rolling(200, min_periods=180).mean()
        ma200_prev = c2.rolling(200, min_periods=180).mean()
        g['x_ma50'] = np.where((c1 > ma50) & (c2 <= ma50_prev), 1, np.where((c1 < ma50) & (c2 >= ma50_prev), -1, 0))
        g['x_ma200'] = np.where((c1 > ma200) & (c2 <= ma200_prev), 1, np.where((c1 < ma200) & (c2 >= ma200_prev), -1, 0))
        hi20 = c2.rolling(20, min_periods=20).max(); lo20 = c2.rolling(20, min_periods=20).min()
        hi55 = c2.rolling(55, min_periods=55).max(); lo55 = c2.rolling(55, min_periods=55).min()
        g['x_don20'] = np.where(c1 > hi20, 1, np.where(c1 < lo20, -1, 0))
        g['x_don55'] = np.where(c1 > hi55, 1, np.where(c1 < lo55, -1, 0))
        # Multi-day hold exit: T+1 close (p_958) or T+2 close (p_958 shifted -1, skipping roll)
        g['p_t2_cls'] = np.where(~g['roll'].shift(-1).fillna(True), g['p_958'].shift(-1), np.nan)

        # #3 VIX 1-day jump (strictly prior close T-1 vs T-2)
        g['vix_1d_chg'] = (g['VIX'] - g['VIX'].shift(1)) / g['VIX'].shift(1)

        # #4 Post-OPEX Mon & Tue (Monday & Tuesday immediately after 3rd Friday!)
        is_opex_fri = (g['dow'] == 4) & (g['dom'] >= 15) & (g['dom'] <= 21)
        g['post_opex_mon'] = is_opex_fri.shift(1).fillna(False).astype(bool)
        g['post_opex_tue'] = is_opex_fri.shift(2).fillna(False).astype(bool)
        g['opex_fri_dir'] = np.sign((c1 - g['p_570'].shift(1)))

        # #5 Physical Commodity Expiry / Pre-Roll Window (1-3 trading days BEFORE roll day = known exchange expiry calendar!)
        is_roll = g['roll'].fillna(False).astype(bool)
        g['pre_roll_3d'] = is_roll.shift(-1).fillna(False) | is_roll.shift(-2).fillna(False) | is_roll.shift(-3).fillna(False)

        # #6 JPMorgan JHEQX Collar Roll: last trading day of Mar/Jun/Sep/Dec
        ym = dt.dt.to_period('M')
        g['last_td_m'] = (g.groupby(ym).cumcount(ascending=False) == 0)
        g['jheqx_day'] = g['month'].isin([3, 6, 9, 12]) & g['last_td_m']

        out[r] = g[~g['roll']].reset_index(drop=True)
    return out


def generate_cells(by_r):
    cells = []
    us_win = {
        'NQ': ('p_570', 'p_958'), 'ES': ('p_570', 'p_958'), 'RTY': ('p_570', 'p_958'),
        'GC': ('p_500', 'p_809'), 'SI': ('p_500', 'p_809'), 'CL': ('p_540', 'p_869'),
        '6E': ('p_570', 'p_900'), '6J': ('p_570', 'p_900'), 'ZN': ('p_570', 'p_900'),
    }

    def add(name, fam, root, sub, side, ep, xp):
        cells.append((name, fam, root, sub['trade_date'].to_numpy(), sub['year'].to_numpy(),
                      np.asarray(side, np.int8), np.asarray(ep, float), np.asarray(xp, float),
                      sub['adr20'].to_numpy(float)))

    # #2 CTA Flip Days across all 9 markets
    for r in ROOTS:
        g = by_r[r]; ep, xp = us_win[r]
        for sig_col, tag in (('x_don20', 'Don20'), ('x_don55', 'Don55'), ('x_ma50', 'MA50')):
            s = g[sig_col].to_numpy()
            add(f'F2_CTA_{tag}_{r}_1d_WITH', 'F2_CTA_FLIP', r, g, s, g[ep], g[xp])
            add(f'F2_CTA_{tag}_{r}_1d_FADE', 'F2_CTA_FLIP', r, g, -s, g[ep], g[xp])
            add(f'F2_CTA_{tag}_{r}_2d_WITH', 'F2_CTA_FLIP', r, g, s, g[ep], g['p_t2_cls'])

    # #3 T+1 Margin-Call Liquidation Clock (09:30->11:00 dump vs 11:00->15:58 relief)
    for r in ('NQ', 'ES', 'RTY', 'CL', 'GC'):
        g = by_r[r]
        ep0 = 'p_540' if r == 'CL' else ('p_500' if r == 'GC' else 'p_570')
        xp_e = 'p_869' if r == 'CL' else ('p_809' if r == 'GC' else 'p_958')
        big_dn = (g['ret_1d_r'] <= -1.0)
        vix_spk = (g['vix_1d_chg'] >= 0.12) & (g['ret_1d_r'] < 0)
        for nm, cond in (('bigDn10', big_dn), ('vixSpk12', vix_spk)):
            # Morning margin sell-out SHORT (open -> 11:00) vs LONG
            add(f'F3_margin_{nm}_{r}_AM_SHORT', 'F3_MARGIN_CLOCK', r, g, np.where(cond, -1, 0), g[ep0], g['p_660'])
            add(f'F3_margin_{nm}_{r}_AM_LONG', 'F3_margin_CLOCK', r, g, np.where(cond, 1, 0), g[ep0], g['p_660'])
            # Afternoon relief LONG (11:00 -> close) vs SHORT
            add(f'F3_margin_{nm}_{r}_PM_LONG', 'F3_MARGIN_CLOCK', r, g, np.where(cond, 1, 0), g['p_660'], g[xp_e])
            add(f'F3_margin_{nm}_{r}_PM_SHORT', 'F3_MARGIN_CLOCK', r, g, np.where(cond, -1, 0), g['p_660'], g[xp_e])

    # #4 Post-OPEX Gamma Unpinning (Mon & Tue after 3rd Friday on NQ, ES, RTY)
    for r in ('NQ', 'ES', 'RTY'):
        g = by_r[r]
        m_mon = g['post_opex_mon']; m_mt = g['post_opex_mon'] | g['post_opex_tue']
        add(f'F4_postOPEX_Mon_{r}_LONG', 'F4_POST_OPEX', r, g, np.where(m_mon, 1, 0), g['p_570'], g['p_958'])
        add(f'F4_postOPEX_Mon_{r}_SHORT', 'F4_POST_OPEX', r, g, np.where(m_mon, -1, 0), g['p_570'], g['p_958'])
        add(f'F4_postOPEX_MonTue_{r}_LONG', 'F4_POST_OPEX', r, g, np.where(m_mt, 1, 0), g['p_570'], g['p_958'])
        add(f'F4_postOPEX_MonTue_{r}_SHORT', 'F4_POST_OPEX', r, g, np.where(m_mt, -1, 0), g['p_570'], g['p_958'])
        # Reverse OPEX Friday's pin on Monday!
        s_rev = np.where(m_mon, -g['opex_fri_dir'].fillna(0), 0)
        add(f'F4_postOPEX_MonRevFri_{r}', 'F4_POST_OPEX', r, g, s_rev, g['p_570'], g['p_958'])
        add(f'F4_postOPEX_MonWithFri_{r}', 'F4_POST_OPEX', r, g, -s_rev, g['p_570'], g['p_958'])

    # #5 Physical Commodity Pre-Expiry / Pre-Roll Window (CL, GC, SI)
    for r in ('CL', 'GC', 'SI'):
        g = by_r[r]; ep, xp = us_win[r]
        pr = g['pre_roll_3d']
        add(f'F5_preRoll3d_{r}_LONG', 'F5_COMMOD_EXPIRY', r, g, np.where(pr, 1, 0), g[ep], g[xp])
        add(f'F5_preRoll3d_{r}_SHORT', 'F5_COMMOD_EXPIRY', r, g, np.where(pr, -1, 0), g[ep], g[xp])
        s_tr = np.where(pr & (g['ret_5d_r'] > 0), 1, np.where(pr & (g['ret_5d_r'] < 0), -1, 0))
        add(f'F5_preRoll3d_{r}_WITH5d', 'F5_COMMOD_EXPIRY', r, g, s_tr, g[ep], g[xp])
        add(f'F5_preRoll3d_{r}_FADE5d', 'F5_COMMOD_EXPIRY', r, g, -s_tr, g[ep], g[xp])

    # #6 JPMorgan JHEQX Collar Roll (last TD of quarter, 14:00->15:58, described only — small N~34)
    for r in ('ES', 'NQ'):
        g = by_r[r]
        add(f'F6_JHEQX_1400_1558_{r}_LONG', 'F6_JHEQX_DESC', r, g, np.where(g['jheqx_day'], 1, 0), g['p_810'], g['p_958'])
        add(f'F6_JHEQX_1400_1558_{r}_SHORT', 'F6_JHEQX_DESC', r, g, np.where(g['jheqx_day'], -1, 0), g['p_810'], g['p_958'])

    return cells


def count():
    by_r = load_enriched()
    cells = generate_cells(by_r)
    fams = pd.Series([c[1] for c in cells]).value_counts().to_dict()
    print(json.dumps(dict(total_cells=len(cells), by_family=fams), indent=1))


def look():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('look already logged: ' + open(MK).read().strip())
    cells = generate_cells(load_enriched())
    lk = dict(
        family=FAMILY, dataWindow='9-market 1m stitched EXPLORE 2016-09-09..2025-05-16 (NEVER VAULT or SEALED)',
        kind='EXPLORE', tests=len(cells),
        label=f'Forced-Flow Batch (#2-#6, {len(cells)} cells): CTA flip days, T+1 margin-call clock, Post-OPEX unpinning, Commodity expiry, JHEQX collar',
        script=SCRIPT, prereg='none (exploratory forced-flow scan; any survivor gets frozen VAULT check)',
        claimSlug=FAMILY, ref=FAMILY,
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    open(MK, 'w').write(str(lid) + '\n')
    print('look', lid, 'cells', len(cells))


def run():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'), 'refused: log look first'
    by_r = load_enriched()
    cells = generate_cells(by_r)
    res = [r for args in cells if (r := A.eval_cell(*args)) is not None]
    res.sort(key=lambda x: (-int(x['strict_pass']), -x['t_stat']))
    passed = [r for r in res if r['strict_pass']]
    near = [r for r in res if (not r['strict_pass']) and r['n'] >= 60 and r['t_stat'] >= 1.6 and (r['h1_r'] or 0) > 0 and (r['h2_r'] or 0) > 0]
    out = dict(look=open(MK).read().strip(), total_evaluated=len(res), n_strict_pass=len(passed),
               strict_passes=passed, near_misses=near[:20], top25=res[:25])
    json.dump(out, open(os.path.join(OUT, 'results.json'), 'w'), indent=1, default=float)
    print(f'Evaluated {len(res)} cells | STRICT PASSES: {len(passed)} | NEAR MISSES: {len(near)}')
    print('\n=== STRICT PASSES ===')
    for r in passed:
        print(f"  {r['name']:36s} {r['symbol']:4s} N={r['n']:4d} t={r['t_stat']:+5.2f} Sh={r['sharpe']:+5.2f} R={r['mean_r']:+.4f} ${r['mean_usd']:+6.2f}/tr yrs={r['yrs_pos']}/{r['yrs_n']} H1/H2={r['h1_r']:+.3f}/{r['h2_r']:+.3f} L={r['long_r']} S={r['short_r']} pl_p={r['p_dir_pl']:.3f} ex5={r['ex_top5_r']:+.1f}R")
    print('\n=== TOP NEAR MISSES (N>=60, t>=1.6, H1&H2>0) ===')
    for r in near[:15]:
        print(f"  {r['name']:36s} {r['symbol']:4s} N={r['n']:4d} t={r['t_stat']:+5.2f} Sh={r['sharpe']:+5.2f} R={r['mean_r']:+.4f} ${r['mean_usd']:+6.2f}/tr yrs={r['yrs_pos']}/{r['yrs_n']} H1/H2={r['h1_r']:+.3f}/{r['h2_r']:+.3f} L={r['long_r']} S={r['short_r']} pl_p={r['p_dir_pl']:.3f} ex5={r['ex_top5_r']:+.1f}R")


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(count=count, look=look, run=run)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
