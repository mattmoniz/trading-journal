"""GLOBEX_FLUSH_SHORT single-setup review on the VERIFIED live-like engine (register row 215, look 636,
prereg docs/GLOBEX_FLUSH_SHORT_REVIEW_PREREG_20261129.md). Post hoc, explore window 2026-07-09..2026-11-25.

Baseline = the current live book: j146 run_live_like_book + live L1 Globex gate + live ODTE regime gate (shared predicates
in setup_capture_arming, hr-022). Variants are stand-down GATES on that book (hr-073), never fire removal.
Writes reports/globex_flush_short_review_2026-11-29.json.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/globex_flush_short_review.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import j146_ovn_combined_replay as J146  # noqa: E402
import setup_capture_arming as SCA  # noqa: E402
import setup_capture_landing as SCL  # noqa: E402
import beta_split as BS  # noqa: E402

SETUP = 'GLOBEX_FLUSH_SHORT'
LOOK_ID = 636
OUT = os.path.join(HERE, '..', '..', 'reports', 'globex_flush_short_review_2026-11-29.json')


def run(C, mask, reason_arr):
    a = J146.run_live_like_book(C, stand_down_mask=mask, stand_down_reason=reason_arr)
    days = C['fires']['eff_session_date'].astype(str).values
    daily = pd.Series(a['eff_pnl']).groupby(days).sum().reindex(C['all_days'], fill_value=0.0)
    return a, daily


def delta_stats(d_daily, moves):
    vals = d_daily.values
    n = len(vals)
    h = n // 2
    lo, hi = SCA.block_bootstrap_ci(vals)
    best = float(vals.max()) if n else 0.0
    return {'delta': round(float(vals.sum()), 2), 'h1': round(float(vals[:h].sum()), 2), 'h2': round(float(vals[h:].sum()), 2),
            'drop_best_day': round(float(vals.sum() - best), 2), 'ci95_day_block': [round(lo, 2), round(hi, 2)],
            'days_changed': int((np.abs(vals) > 1e-9).sum()), 'up_down': BS.up_down_split(d_daily, moves)}


def main():
    C = J146.build_live_like_context(J146.WINDOW_END)
    fires = C['fires']
    SCL.assert_non_sealed_and_pre_cutoff(fires['eff_session_date'], 'flush_review')
    ctx = SCL.load_causal_tables(forward_cutoff=SCL.FORWARD_CUTOFF)
    ds = pd.DataFrame({'eff_session_date': sorted(fires['eff_session_date'].astype(str).unique()),
                       't0_pred': np.nan, 't0_tercile': np.nan, 't1_pred': np.nan, 't1_tercile': np.nan})
    tagged = SCA.tag_fires_causal(fires, ctx, ds)
    assert (tagged['id'].values == fires['id'].values).all()
    moves = BS.nq_session_moves(ctx['bars_by_day'])

    st = tagged['setup_type'].astype(str).values
    m_l1 = SCA.live_l1_gate_stand_down(tagged)
    m_odte = SCA.live_odte_gate_stand_down(tagged)
    m_rt = SCA.router_stand_down(tagged)
    m_fl = st == SETUP
    n = len(tagged)

    def reasons(*pairs):
        r = np.full(n, 'ARM_STAND_DOWN', dtype=object)
        for m, s in reversed(pairs):   # first pair wins
            r[m] = s
        return r

    live = m_l1 | m_odte
    r_live = reasons((m_l1, 'GUARD_EXPANSION_FADE'), (m_odte, 'GUARD_ODTE_BALANCE'))
    a_off, d_off = run(C, None, 'X')                                   # L1-off B0 (J162's router reference)
    a_l1, d_l1 = run(C, m_l1, 'GUARD_EXPANSION_FADE')                 # the card baseline
    a_base, d_base = run(C, live, r_live)                               # the current live book
    a_fl, d_fl = run(C, live | m_fl, reasons((m_l1, 'GUARD_EXPANSION_FADE'), (m_odte, 'GUARD_ODTE_BALANCE'), (m_fl, 'FLUSH_OFF')))
    a_rt, d_rt = run(C, m_l1 | m_rt, reasons((m_l1, 'GUARD_EXPANSION_FADE'), (m_rt, 'ROUTER')))
    a_rl, d_rl = run(C, m_l1 | (m_rt & ~m_fl), reasons((m_l1, 'GUARD_EXPANSION_FADE'), (m_rt & ~m_fl, 'ROUTER')))
    a_fo, d_fo = run(C, m_l1 | m_fl, reasons((m_l1, 'GUARD_EXPANSION_FADE'), (m_fl, 'FLUSH_OFF')))

    # per-trade table for the setup
    cols = [c for c in ['id', 'fired_at', 'eff_session_date', 'session', 'bet_class', 'sim_exit_model', 'va_ib_regime',
                        'origin_status', 'entry_LIVE', 'stop_level', 'target_level', 'dollars_LIVE', 'outcome_LIVE',
                        'delay_s_LIVE', 'actual_pnl'] if c in tagged.columns]
    idx = np.where(m_fl)[0]
    rows = []
    for i in idx:
        r = {c: (None if pd.isna(tagged[c].iloc[i]) else (tagged[c].iloc[i].item() if hasattr(tagged[c].iloc[i], 'item') else str(tagged[c].iloc[i])))
             for c in cols}
        r['fired_at'] = str(tagged['fired_at'].iloc[i]) if 'fired_at' in tagged.columns else None
        r['base_reason'] = str(a_base['reasons'][i])
        r['base_taken'] = bool(a_base['taken'][i])
        r['base_eff_pnl'] = round(float(a_base['eff_pnl'][i]), 2)
        r['l1off_reason'] = str(a_off['reasons'][i])
        r['l1off_eff_pnl'] = round(float(a_off['eff_pnl'][i]), 2)
        rows.append(r)

    out = {
        'look_id': LOOK_ID, 'window': f"{C['all_days'][0]}..{C['all_days'][-1]}", 'n_days': len(C['all_days']),
        'setup': SETUP, 'n_fires': int(m_fl.sum()), 'columns_available': list(tagged.columns),
        'books': {k: {'pnl': round(float(a['eff_pnl'].sum()), 2), 'trades': int(np.asarray(a['taken']).sum())}
                  for k, a in [('l1_off_b0', a_off), ('card_l1', a_l1), ('live_l1_odte', a_base), ('live_plus_flush_off', a_fl),
                               ('router_full_on_l1off', a_rt), ('router_loo_flush_on_l1off', a_rl), ('l1_plus_flush_off', a_fo)]},
        'delta_flush_off_vs_live': delta_stats(d_fl - d_base, moves),
        'delta_router_full_vs_l1off': delta_stats(d_rt - d_off, moves),
        'delta_router_loo_vs_l1off': delta_stats(d_rl - d_off, moves),
        'delta_flush_off_vs_l1off_plus_l1': delta_stats(d_fo - d_off, moves),
        'flush_taken_in_live': int(np.asarray(a_base['taken'])[m_fl].sum()),
        'flush_taken_pnl_in_live': round(float(np.asarray(a_base['eff_pnl'])[m_fl].sum()), 2),
        'flush_taken_in_l1off': int(np.asarray(a_off['taken'])[m_fl].sum()),
        'flush_taken_pnl_in_l1off': round(float(np.asarray(a_off['eff_pnl'])[m_fl].sum()), 2),
        'flush_all_fires_dollars_LIVE': round(float(pd.to_numeric(tagged['dollars_LIVE'], errors='coerce')[m_fl].sum()), 2),
        'per_trade': rows,
    }
    with open(OUT, 'w') as fh:
        json.dump(out, fh, indent=1, default=str)
    print(json.dumps({k: v for k, v in out.items() if k not in ('per_trade', 'columns_available')}, indent=1, default=str))
    print('\nPER TRADE')
    for r in rows:
        print({k: r.get(k) for k in ('id', 'fired_at', 'va_ib_regime', 'origin_status', 'entry_LIVE', 'stop_level', 'dollars_LIVE',
                                     'outcome_LIVE', 'base_reason', 'base_eff_pnl', 'l1off_reason', 'l1off_eff_pnl')})


def switch_selection():
    """Look 637: per unit_dir, shadow P&L of fires the S2 day switch let through vs benched (C['day_mask'] only, before
    any order-level reason), grouped by the unit's fire-rate tercile. Positive 'saved' = benching avoided losses."""
    C = J146.build_live_like_context(J146.WINDOW_END)
    f = C['fires'].copy()
    lock_y = {int(k): float(v[0]) for k, v in C['ovn_override_map'].items()}
    f['pnl'] = [lock_y.get(int(i), float(y) if y == y else 0.0) for i, y in zip(f['id'].values, pd.to_numeric(f['dollars_LIVE'], errors='coerce').values)]
    f['on'] = np.asarray(C['day_mask'], dtype=bool)
    f['benched'] = np.asarray(C['day_reasons'], dtype=object) == 'DAY_BENCHED'
    n_days = len(C['all_days'])
    g = f.groupby('unit_dir')
    u = pd.DataFrame({'n': g.size(), 'rate': g.size() / n_days, 'on_n': g['on'].sum(), 'b_n': g['benched'].sum(),
                      'on_sum': g.apply(lambda x: x.loc[x['on'], 'pnl'].sum()), 'b_sum': g.apply(lambda x: x.loc[x['benched'], 'pnl'].sum()),
                      'all_sum': g['pnl'].sum()})
    u = u[(u['b_n'] > 0) & (u['on_n'] > 0)].copy()
    u['tercile'] = pd.qcut(u['rate'].rank(method='first'), 3, labels=['LOW', 'MID', 'HIGH'])
    res = {}
    for t, x in u.groupby('tercile', observed=True):
        on_mean = x['on_sum'].sum() / max(x['on_n'].sum(), 1)
        b_mean = x['b_sum'].sum() / max(x['b_n'].sum(), 1)
        res[str(t)] = {'units': int(len(x)), 'rate_range_fires_per_day': [round(float(x['rate'].min()), 3), round(float(x['rate'].max()), 3)],
                       'on_n': int(x['on_n'].sum()), 'on_per_fire': round(float(on_mean), 2), 'benched_n': int(x['b_n'].sum()),
                       'benched_per_fire': round(float(b_mean), 2), 'saved_by_benching': round(float(-x['b_sum'].sum()), 2),
                       'units_benched_beat_on': int((x['b_sum'] / x['b_n'] > x['on_sum'] / x['on_n']).sum())}
    allu = {'units': int(len(u)), 'on_per_fire': round(float(u['on_sum'].sum() / u['on_n'].sum()), 2),
            'benched_per_fire': round(float(u['b_sum'].sum() / u['b_n'].sum()), 2), 'saved_by_benching': round(float(-u['b_sum'].sum()), 2)}
    flush = u.loc[[i for i in u.index if 'GLOBEX_FLUSH_SHORT' in str(i)]].reset_index().to_dict('records')
    low = u[u['tercile'] == 'LOW']
    loo = []
    for uid in low.index:
        x = low.drop(uid)
        loo.append({'dropped': str(uid), 'on_per_fire': round(float(x['on_sum'].sum() / x['on_n'].sum()), 2),
                    'benched_per_fire': round(float(x['b_sum'].sum() / x['b_n'].sum()), 2)})
    # day-clustering of the LOW tercile's let-through fires (top-5 dates share of |P&L|)
    lf = f[f['unit_dir'].isin(low.index) & f['on']]
    by_day = lf.groupby(lf['eff_session_date'].astype(str))['pnl'].sum()
    top5 = by_day.abs().sort_values(ascending=False).head(5)
    out_extra = {'low_leave_one_unit_out': loo, 'low_on_days': int(len(by_day)), 'low_on_top5_days': {k: round(float(by_day[k]), 2) for k in top5.index},
                 'low_on_drop_top5_days_per_fire': round(float(lf[~lf['eff_session_date'].astype(str).isin(top5.index)]['pnl'].mean()), 2),
                 'unit_table': u.reset_index().to_dict('records')}
    out = {'look_id': 637, **out_extra, 'window': f"{C['all_days'][0]}..{C['all_days'][-1]}", 'by_rate_tercile': res, 'all_units': allu,
           'flush_short_unit': flush,
           'worst_selection_units': u.assign(sel=u['on_sum'] / u['on_n'] - u['b_sum'] / u['b_n']).sort_values('sel').head(10).reset_index().to_dict('records')}
    with open(OUT.replace('.json', '_switch_selection.json'), 'w') as fh:
        json.dump(out, fh, indent=1, default=str)
    print(json.dumps(out, indent=1, default=str))


if __name__ == '__main__':
    if '--switch-selection' in sys.argv:
        switch_selection()
    else:
        main()
