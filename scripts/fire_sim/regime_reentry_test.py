#!/usr/bin/env python3
"""Regime re-entry for the S2 day switch (prereg docs/REGIME_REENTRY_PREREG_20261129.md, look 642, register row 216).

Every arm only replaces the S2 day-switch mask; everything else is the verified live-like B0 (j146 run_live_like_book)
with the live L1 gate. Cell switches reuse the real S2 function (adaptive_switch.run_s2_day_switch, hr-022) with
unit_dir := unit_dir|regime. Usage: python3 scripts/fire_sim/regime_reentry_test.py [--seeds 50]
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import adaptive_switch as AS  # noqa: E402
import beta_split as BS  # noqa: E402
import j146_ovn_combined_replay as J  # noqa: E402
import setup_capture_arming as SCA  # noqa: E402
import setup_capture_landing as SCL  # noqa: E402
import tournament as T  # noqa: E402

OUT = os.path.join(ROOT, 'reports', 'regime_reentry_2026-11-29.json')
LOW_RATE = 0.46   # fires/day, look 637
BLOCK = 5


def prop_cap(C, mask):
    """The same prop-risk cap live_like_context_from_universe applies after S2 (kept in sync, parity-checked)."""
    fires = C['fires']
    m = np.asarray(mask, dtype=bool).copy()
    r = np.where(m, 'TAKEN', 'DAY_BENCHED').astype(object)
    lim = T.DEFAULT_CHAMPION_SPEC.get('prop_risk_limit')
    if lim is not None:
        ud, dd = fires['unit_dir'].astype(str).values, fires['eff_session_date'].astype(str).values
        for i in range(len(fires)):
            st = C['data']['us'].get((ud[i], dd[i]))
            if st and st['p95_loss'] > float(lim) and m[i]:
                m[i] = False
                r[i] = 'PROP_RISK_CAP'
    return m, r


def s2(df, days):
    return AS.run_s2_day_switch(df, days, k_scale=T.S2_K_SCALE, cap_at_s1=T.S2_CAP_AT_S1)


def cell_switch(fires, days, cells):
    f2 = fires.copy()
    f2['unit_dir'] = fires['unit_dir'].astype(str).values + '|' + np.asarray(cells, dtype=object).astype(str)
    return s2(f2, days)


def speed_only(fires, days):
    m = np.ones(len(fires), dtype=bool)
    for _, g in fires.groupby('unit_dir', sort=False):
        m[g.index.values] = AS.simulate_rate_scaled_unit(g.reset_index(drop=True), all_days=days, k_scale=T.S2_K_SCALE,
                                                          cap_at_s1=T.S2_CAP_AT_S1, w_up=3, c_min=2)
    return m


def bench_episodes(fires, base_mask):
    """Per unit: list of (bench_start_day, [days in episode]) from the day-level S2 mask (S2 is constant per unit-day)."""
    f = pd.DataFrame({'u': fires['unit_dir'].astype(str).values, 'd': fires['eff_session_date'].astype(str).values,
                      'on': np.asarray(base_mask, dtype=bool)})
    out = {}
    for u, g in f.groupby('u', sort=False):
        dayon = g.groupby('d')['on'].max().sort_index()
        eps, cur = [], None
        for d, on in dayon.items():
            if not on and cur is None:
                cur = (d, [d])
            elif not on:
                cur[1].append(d)
            elif cur is not None:
                eps.append(cur)
                cur = None
        if cur is not None:
            eps.append(cur)
        out[u] = (list(dayon.index), eps)
    return out


def regime_change_reentry(fires, base_mask, reg2):
    """V1: while benched, take a fire whose own regime differs from the bench regime (majority over the unit's
    fires on its last 5 active days before the bench day; causal: those days are all before the bench day)."""
    m = np.asarray(base_mask, dtype=bool).copy()
    u_arr, d_arr = fires['unit_dir'].astype(str).values, fires['eff_session_date'].astype(str).values
    eps = bench_episodes(fires, base_mask)
    idx_by_ud = pd.Series(np.arange(len(fires))).groupby([u_arr, d_arr]).apply(list).to_dict()
    for u, (active, ep_list) in eps.items():
        for start, ep_days in ep_list:
            k = active.index(start)
            prior = active[max(0, k - 5):k]
            regs = [reg2[i] for d in prior for i in idx_by_ud.get((u, d), []) if reg2[i] != 'MISSING']
            if not regs:
                continue
            bench_reg = pd.Series(regs).mode().iloc[0]
            for d in ep_days:
                for i in idx_by_ud.get((u, d), []):
                    if reg2[i] not in ('MISSING', bench_reg):
                        m[i] = True
    return m


def placebo_labels(fires, labels, rng):
    """Each fire takes the label of a random same-session-type fire on a randomly mapped day (day-level shuffle)."""
    out = np.empty(len(fires), dtype=object)
    sess = np.where(fires['session'].astype(str).values == 'RTH', 'RTH', 'GLX')
    dts = fires['eff_session_date'].astype(str).values
    for s in ('RTH', 'GLX'):
        ix = np.flatnonzero(sess == s)
        by_day = pd.Series(ix).groupby(dts[ix]).apply(list).to_dict()
        dlist = sorted(by_day)
        perm = dict(zip(dlist, rng.permutation(dlist)))
        for d in dlist:
            pool = by_day[perm[d]]
            for i in by_day[d]:
                out[i] = labels[pool[rng.integers(len(pool))]]
    return out


def donor_labels(tagged, lut, dmap):
    """House donor-day placebo (setup_capture_arming.build_day_minute_regime_lut + day_block_permute_map, hr-022; Opus
    review S1/M1): each fire takes the regime of its donor day's path at the same session minute (last bar strictly
    before). Keeps within-day persistence, time of day and the coupling across units. Returns (reg2, reg3)."""
    n = len(tagged)
    r2 = np.full(n, 'MISSING', dtype=object)
    r3 = np.full(n, 'MISSING', dtype=object)
    dts = tagged['eff_session_date'].astype(str).values
    ss = tagged['session'].astype(str).values
    so = np.array([SCA._session_order_min([m], s)[0] for m, s in zip(tagged['et_min'].to_numpy(np.int32), ss)], dtype=np.int64)
    for i in range(n):
        entry = lut.get(dmap.get(dts[i], dts[i]))
        if not isinstance(entry, dict) or ss[i] not in entry:
            continue
        em_s, regs, eds = entry[ss[i]]
        pos = int(np.searchsorted(em_s, so[i], side='left')) - 1 if len(em_s) else -1
        if pos < 0:
            r2[i], r3[i] = 'BALANCE', 'BALANCE'
            continue
        r2[i] = regs[pos]
        r3[i] = ('EXPANSION_UP' if eds[pos] > 0 else 'EXPANSION_DN') if regs[pos] == 'EXPANSION' else regs[pos]
    return r2, r3


def daily(C, a):
    return pd.Series(a['eff_pnl']).groupby(C['fires']['eff_session_date'].astype(str).values).sum().reindex(C['all_days'], fill_value=0.0)


def block_boot(delta_daily, seed=642, n=10000):
    x = np.asarray(delta_daily, dtype=float)
    nd = len(x)
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(nd / BLOCK))
    sums = np.empty(n)
    for b in range(n):
        st = rng.integers(0, nd - BLOCK + 1, size=nb)
        sums[b] = np.concatenate([x[s:s + BLOCK] for s in st])[:nd].sum()
    return [round(float(np.percentile(sums, 10)), 2), round(float(np.percentile(sums, 90)), 2)], round(float((1 + (sums <= 0).sum()) / (n + 1)), 4)


def churn_and_lag(fires, mask, base_mask, days, taken=None):
    f = pd.DataFrame({'u': fires['unit_dir'].astype(str).values, 'd': fires['eff_session_date'].astype(str).values,
                      'on': np.asarray(mask, dtype=bool)})
    f['tk'] = np.asarray(mask if taken is None else taken, dtype=bool)   # lag = first TAKEN fire (prereg; Opus review S3)
    trans = 0
    for _, g in f.groupby('u', sort=False):
        s = g.groupby('d')['on'].max().sort_index().astype(int).values
        trans += int(np.abs(np.diff(s)).sum()) if len(s) > 1 else 0
    pos = {d: i for i, d in enumerate(days)}
    lags = []
    for u, (_, eps) in bench_episodes(fires, base_mask).items():
        g = f[f.u == u]
        for start, ep_days in eps:
            ons = g[(g.d.isin(ep_days)) & g.tk]['d']
            if len(ons):
                lags.append(pos[ons.min()] - pos[start])
    return trans, (float(np.median(lags)) if lags else None), len(lags)


def scenario(C, tagged, a, a0, moves, rate, days, own_y=None, on_arm=None, on_b0=None):
    """Per-fire delta attribution (arm eff_pnl - B0 eff_pnl) by scenario, plus day-level checks."""
    fires = C['fires']
    dpf = np.asarray(a['eff_pnl'], dtype=float) - np.asarray(a0['eff_pnl'], dtype=float)
    reg3 = tagged['reg3'].values
    sess = np.where(fires['session'].astype(str).values == 'RTH', 'RTH', 'GLX')
    side = np.where(tagged['dir_sign'].values > 0, 'LONG', 'SHORT')
    rb = np.array([('low' if rate[u] <= LOW_RATE else ('mid' if rate[u] <= 1.0 else 'high')) for u in fires['unit_dir'].astype(str).values])
    grp = lambda lab: {str(k): round(float(v), 2) for k, v in pd.Series(dpf).groupby(lab).sum().items()}
    dd = daily(C, a) - daily(C, a0)
    ud = BS.up_down_split(dd, moves)
    half = len(days) // 2
    top5 = dd.sort_values(ascending=False).index[:5]
    ci80, p = block_boot(dd.values)
    r0 = pd.Series(a0['reasons']).value_counts()
    r1 = pd.Series(a['reasons']).value_counts()
    rmix = {k: int(r1.get(k, 0) - r0.get(k, 0)) for k in sorted(set(r0.index) | set(r1.index)) if r1.get(k, 0) != r0.get(k, 0)}
    split = {}
    if own_y is not None:
        add, drop = on_arm & ~on_b0, on_b0 & ~on_arm
        st = float(own_y[add].sum() - own_y[drop].sum())
        split = {'standalone_delta': round(st, 2), 'cascade_delta': round(float(dd.sum()) - st, 2),
                 'fires_switched_on': int(add.sum()), 'fires_switched_off': int(drop.sum())}
    top10 = dd.sort_values(ascending=False).index[:10]
    return {**split, 'delta_without_top10_days': round(float(dd.drop(top10).sum()), 2),
        'delta': round(float(dd.sum()), 2), 'net': a['summary']['book_pnl'], 'trades': a['summary']['n_trades'],
        'max_dd': a['summary']['max_drawdown'], 'ci80': ci80, 'p_boot': p,
        'up_days_delta': ud.get('up_total'), 'down_days_delta': ud.get('down_total'),
        'h1_delta': round(float(dd.iloc[:half].sum()), 2), 'h2_delta': round(float(dd.iloc[half:].sum()), 2),
        'jul_sep_delta': round(float(dd[[d for d in days if d[5:7] in ('07', '08', '09')]].sum()), 2),
        'oct_nov_delta': round(float(dd[[d for d in days if d[5:7] in ('10', '11')]].sum()), 2),
        'delta_without_top5_days': round(float(dd.drop(top5).sum()), 2),
        'by_session': grp(sess), 'by_regime': grp(reg3), 'by_side': grp(side), 'by_unit_rate': grp(rb),
        'reason_mix_change': rmix,
    }


def run_book(C, l1, mask, reasons, records=None, demote_long=True):
    """run_live_like_book with an optional record set / OVN LONG choice (V7 only); parity-checked against it for B0."""
    dm, dr = np.asarray(mask, dtype=bool).copy(), np.asarray(reasons, dtype=object).copy()
    hit = np.asarray(l1, dtype=bool) & dm
    dm[hit] = False
    dr[hit] = 'GUARD_EXPANSION_FADE'
    return J.simulate_arm(C['fires'], records if records is not None else C['records'], C['all_days'], dm, dr,
                          C['data']['bm'], C['sig_cls'], C['tick_cache'], demote_long=demote_long, demote_short=False,
                          ovn_override_map=C['ovn_override_map'], no_opp_stacking=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seeds', type=int, default=50)
    a_ = ap.parse_args()
    t0 = time.time()
    C = J.build_live_like_context(J.WINDOW_END)
    fires, days = C['fires'], C['all_days']
    assert (fires.index.values == np.arange(len(fires))).all(), 'S2 indexes fires by position'
    ctx = SCL.load_causal_tables(forward_cutoff=None)
    ds = pd.DataFrame({'eff_session_date': sorted(fires['eff_session_date'].astype(str).unique()),
                       't0_pred': np.nan, 't0_tercile': np.nan, 't1_pred': np.nan, 't1_tercile': np.nan})
    tagged = SCA.tag_fires_causal(fires, ctx, ds)
    assert (tagged['id'].values == fires['id'].values).all()
    reg2 = tagged['va_ib_regime'].astype(str).values
    reg3 = np.where(reg2 == 'EXPANSION', tagged['va_ib_sub'].astype(str).values, reg2)
    tagged['reg3'] = reg3
    l1 = SCA.live_l1_gate_stand_down(tagged)
    moves = BS.nq_session_moves(ctx['bars_by_day'])
    n_sess = len(days)
    rate = (fires.groupby('unit_dir').size() / n_sess).to_dict()

    # Parity: re-implemented S2 + prop cap == the engine's day mask; replica book == run_live_like_book
    base = s2(fires, days)
    m0, r0 = prop_cap(C, base)
    assert (m0 == np.asarray(C['day_mask'], dtype=bool)).all(), 'S2 parity failed'
    a0 = run_book(C, l1, m0, r0)
    ref = J.run_live_like_book(C, stand_down_mask=l1, stand_down_reason='GUARD_EXPANSION_FADE')
    assert abs(a0['summary']['book_pnl'] - ref['summary']['book_pnl']) < 1e-6 and (a0['taken'] == ref['taken']).all(), 'book parity failed'
    print(f'B0 (live, L1 on): {a0["summary"]["book_pnl"]} on {a0["summary"]["n_trades"]} trades; regime mix {pd.Series(reg3).value_counts().to_dict()}  [{time.time()-t0:.0f}s]')

    masks = {
        'V1_regime_change_reentry': regime_change_reentry(fires, base, reg2),
        'V2_per_regime_switch': cell_switch(fires, days, reg2),
        'V3_per_regime_direction_switch': cell_switch(fires, days, reg3),
        'C1_speed_only': speed_only(fires, days),
        'C3_no_switch': np.ones(len(fires), dtype=bool),
        # Amendment 1 (POST HOC, written after the smoke run showed C3's gain is all Globex): descriptive only, not promotable
        'C4_switch_RTH_only_post_hoc': np.where(fires['session'].astype(str).values == 'RTH', base, True),
    }
    out = {'prereg': 'docs/REGIME_REENTRY_PREREG_20261129.md', 'look': 642, 'window': f'{days[0]}..{days[-1]}',
           'B0': {**{k: v for k, v in a0['summary'].items() if k != 'reason_counts'},
                  'split': BS.up_down_split(daily(C, a0), moves)}, 'arms': {}}
    t_b0, lag_b0, nlag_b0 = churn_and_lag(fires, m0, base, days, taken=a0['taken'])
    # own P&L per fire (OVN SHORT through the live lock) for the standalone / cascade split (Opus review M2)
    yy = (fires['y'] if 'y' in fires.columns else fires['dollars_LIVE']).astype(float).fillna(0.0).to_numpy().copy()
    lock = {int(k): float(v[0]) for k, v in C['ovn_override_map'].items()}
    ids = fires['id'].astype(int).to_numpy()
    for j in np.flatnonzero(np.isin(ids, list(lock))):
        yy[j] = lock[int(ids[j])]
    # fires that can never trade whatever the switch says (demoted, exempt tell, blind) are left out of the split
    never = np.array([bool(r['is_demoted']) or bool(r['is_exempt_tell']) for r in C['records']]) | np.asarray(C['data']['bm'], dtype=bool)
    l1b = np.asarray(l1, dtype=bool) | never
    on_b0 = m0 & ~l1b
    out['post_hoc_arms'] = ['C4_switch_RTH_only_post_hoc', 'V7_model_decides_direction']   # Opus review S4
    out['B0']['switch_transitions'], out['B0']['reentry_lag_median'], out['B0']['reentry_episodes'] = t_b0, lag_b0, nlag_b0
    books = {}
    for k, m in masks.items():
        mm, rr = prop_cap(C, m)
        a = run_book(C, l1, mm, rr)
        books[k] = a
        res = scenario(C, tagged, a, a0, moves, rate, days, own_y=yy, on_arm=mm & ~l1b, on_b0=on_b0)
        res['post_hoc'] = k.endswith('post_hoc')
        res['switch_transitions'], res['reentry_lag_median'], res['reentry_episodes'] = churn_and_lag(fires, mm, base, days, taken=a['taken'])
        out['arms'][k] = res
        print(f'{k}: delta {res["delta"]} up {res["up_days_delta"]} down {res["down_days_delta"]} h1 {res["h1_delta"]} h2 {res["h2_delta"]} lag {res["reentry_lag_median"]}  [{time.time()-t0:.0f}s]')

    # V7 (descriptive): V3 + tell under the switch + tell LONG / OVN LONG un-demoted
    recs = []
    for r in C['records']:
        st = str(r['setup_type'])
        if st.startswith('AMT_TELL_'):
            r = dict(r, is_exempt_tell=False, is_demoted=False)
        elif st.startswith('OVERNIGHT_ORDERFLOW_LONG'):
            r = dict(r, is_demoted=False)
        recs.append(r)
    mm, rr = prop_cap(C, masks['V3_per_regime_direction_switch'])
    a7 = run_book(C, l1, mm, rr, records=recs, demote_long=False)
    out['arms']['V7_model_decides_direction'] = scenario(C, tagged, a7, a0, moves, rate, days)
    out['arms']['V7_model_decides_direction']['post_hoc'] = True
    print(f'V7: delta {out["arms"]["V7_model_decides_direction"]["delta"]}  [{time.time()-t0:.0f}s]')

    # C2 placebo: day-level label shuffle, same arm construction, seeds
    rng = np.random.default_rng(642)
    lut = SCA.build_day_minute_regime_lut(ctx, days)
    i2, i3 = donor_labels(tagged, lut, {d: d for d in days})
    assert (i2 == reg2).all() and (i3 == reg3).all(), "donor placebo with the identity map must reproduce the real labels"
    plac = {'V1_regime_change_reentry': [], 'V2_per_regime_switch': [], 'V3_per_regime_direction_switch': []}
    d0 = daily(C, a0)
    for s in range(a_.seeds):
        p2, p3 = donor_labels(tagged, lut, SCA.day_block_permute_map(days, SCA.BLOCK_DAYS, rng))
        for k, m in (('V1_regime_change_reentry', regime_change_reentry(fires, base, p2)),
                     ('V2_per_regime_switch', cell_switch(fires, days, p2)),
                     ('V3_per_regime_direction_switch', cell_switch(fires, days, p3))):
            mm, rr = prop_cap(C, m)
            plac[k].append(round(float((daily(C, run_book(C, l1, mm, rr)) - d0).sum()), 2))
        if s % 10 == 9:
            print(f'placebo seed {s+1}/{a_.seeds}  [{time.time()-t0:.0f}s]')
    # Holm across V1-V3 on the day-block p
    conf = ['V1_regime_change_reentry', 'V2_per_regime_switch', 'V3_per_regime_direction_switch']
    ps = sorted((out['arms'][k]['p_boot'], k) for k in conf)
    run_max = 0.0
    for rank, (p, k) in enumerate(ps):
        run_max = max(run_max, min(1.0, (len(ps) - rank) * p))
        out['arms'][k]['p_holm'] = round(run_max, 4)
    c1 = out['arms']['C1_speed_only']['delta']
    c3 = out['arms']['C3_no_switch']['delta']
    for k in conf:
        r = out['arms'][k]
        p90 = float(np.percentile(plac[k], 90)) if plac[k] else None
        r['placebo'] = {'n': len(plac[k]), 'p50': float(np.median(plac[k])) if plac[k] else None, 'p90': p90,
                        'pct_rank': float((np.asarray(plac[k]) < r['delta']).mean() * 100) if plac[k] else None}
        checks = {'delta_gt_0': r['delta'] > 0, 'beats_C1_speed_only': r['delta'] > c1,
                  'beats_C3_no_switch': r['delta'] > c3,   # lag-matched speed control (Opus review S2)
                  'beats_placebo_p90': p90 is not None and r['delta'] > p90,
                  'up_and_down_days_gt_0': (r['up_days_delta'] or 0) > 0 and (r['down_days_delta'] or 0) > 0,
                  'both_halves_gt_0': r['h1_delta'] > 0 and r['h2_delta'] > 0,
                  'gt_0_without_top5_days': r['delta_without_top5_days'] > 0,
                  'dd_not_worse_500': r['max_dd'] <= out['B0']['max_drawdown'] + 500}
        r['checks'] = checks
        r['verdict'] = 'QUEUE_AS_CHALLENGER' if all(checks.values()) else 'PARKED: fails ' + ', '.join(c for c, v in checks.items() if not v)
        print(f'{k}: {r["verdict"]} | placebo p50 {r["placebo"]["p50"]} p90 {p90} rank {r["placebo"]["pct_rank"]}% | p_holm {r["p_holm"]}')
    with open(OUT, 'w') as fh:
        json.dump(out, fh, indent=1, default=str)
    print(f'wrote {OUT}  [{time.time()-t0:.0f}s]')


if __name__ == '__main__':
    main()
