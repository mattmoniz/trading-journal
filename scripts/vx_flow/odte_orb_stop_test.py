"""Hydrogen J102 (Part B): ODTE_ORB wide-range stop comparison on non-sealed history.
Prereg: docs/ODTE_ORB_WIDE_STOP_PREREG_20261125.md
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/vx_flow/odte_orb_stop_test.py"""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import daily_doors as DD
import odte_orb as ORB

DPP = 2.0
COMM = 2.0
COST_PTS = COMM / DPP  # 1.0 pt ($2.00 round-trip)
CAP_USD = 500.0
MAX_ATT = 2
SEALED = ('2025-05-17', '2026-06-15')
END_DATE = '2026-11-25'


def sim_day(bars, t_or0, t_or1, t_last_entry, t_exit, variant, atr20):
    orb = bars[(bars.index >= t_or0) & (bars.index < t_or1)]
    if len(orb) < 25:
        return None
    hi, lo = float(orb.h.max()), float(orb.l.min())
    mid = 0.5 * (hi + lo)
    rest = bars[(bars.index >= t_or1) & (bars.index <= t_exit)]
    if len(rest) < 30:
        return None
    o, h, l, c = rest.o.values, rest.h.values, rest.l.values, rest.c.values
    ts = rest.index

    atts = []
    skipped_cap = 0
    realized_usd = 0.0
    k = 0
    while k < len(rest) - 1 and len(atts) < MAX_ATT:
        if ts[k] > t_last_entry:
            break
        side = 1 if c[k] > hi else (-1 if c[k] < lo else 0)
        if side == 0:
            k += 1
            continue
        entry = float(o[k + 1])
        if variant == 'V0_DESIGNED':
            stop = lo if side == 1 else hi
        elif variant == 'V1_MIDPOINT':
            stop = mid
        elif variant == 'V2_ATR_HALF':
            stop = entry - 0.5 * atr20 if side == 1 else entry + 0.5 * atr20
        else:
            raise ValueError(variant)

        stop_dist = (entry - stop) if side == 1 else (stop - entry)
        if stop_dist <= 0:
            break
        # $500 daily loss cap check (Amendment 1 spirit: realized + worst-case stop risk)
        if realized_usd - stop_dist * DPP - COMM < -CAP_USD:
            skipped_cap += 1
            break

        done = None
        for m in range(k + 1, len(rest)):
            if m > k + 1 and ((side == 1 and o[m] <= stop) or (side == -1 and o[m] >= stop)):
                pnl_pts = (float(o[m]) - entry) * side - COST_PTS
                done = (pnl_pts * DPP, 'stop', m)
                break
            if (side == 1 and l[m] <= stop) or (side == -1 and h[m] >= stop):
                pnl_pts = (stop - entry) * side - COST_PTS
                done = (pnl_pts * DPP, 'stop', m)
                break
        if done is None:
            pnl_pts = (float(c[-1]) - entry) * side - COST_PTS
            usd = pnl_pts * DPP
            atts.append((side, usd, 'close'))
            realized_usd += usd
            break
        atts.append((side, done[0], done[1]))
        realized_usd += done[0]
        k = done[2] + 1

    return {'net_usd': realized_usd, 'atts': atts, 'skipped_cap': skipped_cap}


def block_ci90(vals, n_boot=5000, block=5, seed=20261125):
    v = np.asarray(vals, dtype=float)
    n = len(v)
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot)
    for b in range(n_boot):
        idx = np.concatenate([np.arange(s, min(s + block, n)) for s in rng.integers(0, n, n // block + 1)])[:n]
        means[b] = v[idx].mean()
    return [round(float(np.percentile(means, 5)), 2), round(float(np.percentile(means, 95)), 2)]


def summarize_arm(df, col_net, col_atts, col_skip):
    day_nets = df[col_net].values
    n_days = len(day_nets)
    n_traded = int((df[col_atts].apply(len) > 0).sum())
    n_skipped = int((df[col_skip] > 0).sum())
    all_trades = [a[1] for lst in df[col_atts] for a in lst]
    n_trades = len(all_trades)
    net = float(day_nets.sum())
    eq = np.cumsum(day_nets)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    max_dd = float((peak - eq).max()) if n_days else 0.0
    mid = n_days // 2
    pre = df[df['ds'] < SEALED[0]]
    post = df[df['ds'] >= SEALED[1]]
    return {
        'flagged_days': n_days,
        'days_traded': n_traded,
        'days_skipped_cap': n_skipped,
        'trades_taken': n_trades,
        'net_usd': round(net, 2),
        'usd_per_trade': round(float(np.mean(all_trades)), 2) if n_trades else 0.0,
        'usd_per_flagged_day': round(float(day_nets.mean()), 2) if n_days else 0.0,
        'win_rate_days': round(float((day_nets[df[col_atts].apply(len) > 0] > 0).mean() * 100), 1) if n_traded else 0.0,
        'worst_day_usd': round(float(day_nets.min()), 2) if n_days else 0.0,
        'max_dd_usd': round(max_dd, 2),
        'h1_usd_per_day': round(float(day_nets[:mid].mean()), 2) if mid else None,
        'h2_usd_per_day': round(float(day_nets[mid:].mean()), 2) if n_days - mid else None,
        'pre_seal': {'days': len(pre), 'net_usd': round(float(pre[col_net].sum()), 2), 'usd_per_day': round(float(pre[col_net].mean()), 2) if len(pre) else None},
        'post_seal': {'days': len(post), 'net_usd': round(float(post[col_net].sum()), 2), 'usd_per_day': round(float(post[col_net].mean()), 2) if len(post) else None},
    }


def main():
    D = DD.prepare()
    D['r1d'] = D['VIX1D'] / D['VIX']
    D['pct'] = DD.pct_trailing(D['r1d'])
    D['med_rng'] = D['rng'].shift(1).rolling(20).median()
    B = ORB.load_bars()

    rows = []
    for d in D.index:
        ds = d.strftime('%Y-%m-%d')
        if (SEALED[0] <= ds < SEALED[1]) or ds >= END_DATE or ds < '2023-03-01':
            continue
        p = D.at[d, 'pct']
        atr20 = D.at[d, 'med_rng']
        if not (np.isfinite(p) and np.isfinite(atr20) and p >= 2.0 / 3.0):
            continue
        rth = B[(B.index >= d + pd.Timedelta(hours=9, minutes=30)) & (B.index < d + pd.Timedelta(hours=16, minutes=1))]
        if len(rth) == 0 or rth.contract.nunique() != 1:
            continue
        t0 = d + pd.Timedelta(hours=9, minutes=30)
        t1 = d + pd.Timedelta(hours=10)
        t_last = d + pd.Timedelta(hours=15, minutes=30)
        t_exit = d + pd.Timedelta(hours=15, minutes=55)

        r0 = sim_day(rth, t0, t1, t_last, t_exit, 'V0_DESIGNED', float(atr20))
        if r0 is None:
            continue
        r1 = sim_day(rth, t0, t1, t_last, t_exit, 'V1_MIDPOINT', float(atr20))
        r2 = sim_day(rth, t0, t1, t_last, t_exit, 'V2_ATR_HALF', float(atr20))
        orb_bars = rth[(rth.index >= t0) & (rth.index < t1)]
        or_width = float(orb_bars.h.max() - orb_bars.l.min())
        rows.append({
            'ds': ds, 'or_width': or_width, 'atr20': float(atr20),
            'v0_net': r0['net_usd'], 'v0_atts': r0['atts'], 'v0_skip': r0['skipped_cap'],
            'v1_net': r1['net_usd'], 'v1_atts': r1['atts'], 'v1_skip': r1['skipped_cap'],
            'v2_net': r2['net_usd'], 'v2_atts': r2['atts'], 'v2_skip': r2['skipped_cap'],
        })

    df = pd.DataFrame(rows).sort_values('ds').reset_index(drop=True)
    res = {
        'window': '2023-03-01..2025-05-16 + 2026-06-15..2026-11-24 (non-sealed)',
        'V0_DESIGNED': summarize_arm(df, 'v0_net', 'v0_atts', 'v0_skip'),
        'V1_MIDPOINT': summarize_arm(df, 'v1_net', 'v1_atts', 'v1_skip'),
        'V2_ATR_HALF': summarize_arm(df, 'v2_net', 'v2_atts', 'v2_skip'),
    }
    mid = len(df) // 2
    for name, col in [('V1_minus_V0', 'v1_net'), ('V2_minus_V0', 'v2_net')]:
        diff = df[col].values - df['v0_net'].values
        res[name] = {
            'diff_usd_per_day': round(float(diff.mean()), 2),
            'diff_net_usd': round(float(diff.sum()), 2),
            'ci90': block_ci90(diff, 5000, 5, 20261125),
            'h1_diff': round(float(diff[:mid].mean()), 2),
            'h2_diff': round(float(diff[mid:].mean()), 2),
        }
    os.makedirs('reports', exist_ok=True)
    with open('reports/odte_orb_wide_stop_2026-11-25.json', 'w') as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))


if __name__ == '__main__':
    main()
