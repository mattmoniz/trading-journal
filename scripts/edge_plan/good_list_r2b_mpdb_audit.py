"""Autopsy of row 318's one figure that did not fit: the major pivot defended break with its LIVE exit shape (plan: docs/GOOD_LIST_R2B_PREREG_20261205.md
section 7, written before this run). Post hoc, described, not a test; the screen years 2016-09..2025-05 only (its own EXPLORE look, logged first).
Honest stop fills (a bar that opens beyond the stop fills at its open), a drift control (same direction and shape at the same clock minute on the five
sessions before and after), and the spread over years / days. Also the flat-by-16:55 form the prop bucket needs.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/good_list_r2b_mpdb_audit.py"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import good_list as G  # noqa: E402
import good_list_r2b as R  # noqa: E402

V, S, Q, R2 = R.V, R.S, R.Q, R.R2
ADR0 = R2.ADRS[0]; CAP = 1015          # 16:55 ET
# Two controls: NEAR (the five sessions either side; the sessions BEFORE a break lean its way by construction, so this one is harsh) and FAR (sessions 6 to 15 away either side).
CTL = {'_c': [k for k in range(-5, 6) if k], '_f': [k for k in range(-15, 16) if abs(k) >= 6]}


def walk(D, j, s, stop, target, hold, cap):
    """Points (the trade's direction, before costs) of one trade entered at the open of bar j. Stop first within a bar; a bar opening beyond the stop fills at its open."""
    ns, o, h, l, c, kk, td, sm = D; en = o[j]; end = ns[j] + hold * V.NS; i = j
    while i < len(ns) and ns[i] <= end and kk[i] == kk[j] and (not cap or (td[i] == td[j] and sm[i] < CAP)):
        gap = s * (o[i] - en)
        if gap <= -stop:
            return gap
        if ((en - l[i]) if s > 0 else (h[i] - en)) >= stop:
            return -stop
        if ((h[i] - en) if s > 0 else (en - l[i])) >= target:
            return target
        i += 1
    return s * (c[i - 1] - en) if i > j else np.nan


def run():
    os.makedirs(R.OUT, exist_ok=True); mk = os.path.join(R.OUT, 'look_mpdb_audit.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=R.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ stitched 1-min bars (the screen years, a second read, post hoc)', kind='EXPLORE', tests=0,
                                                 label='Row 318 autopsy: the major pivot defended break with its live exit shape (honest stop fills, a same-minute drift control on the neighbouring sessions, by year / direction, flat by 16:55)',
                                                 script='scripts/edge_plan/good_list_r2b_mpdb_audit.py', prereg=R.PREREG, claimSlug=R.CLAIM, ref=f'{R.FAMILY}_mpdb_audit1', notes=dict(post_hoc=True)))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    B = V.frame('NQ', 'calib'); sm, Ss = G.sessions(B); ns = B.ns.to_numpy(); td = B.trade_date.to_numpy(); D = (ns, *(B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')), B.contract.to_numpy(), td, sm)
    adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); si = {s['td']: i for i, s in enumerate(Ss)}
    E = pd.read_parquet(os.path.join(R.OUT, 'events_B2b.parquet')); E = E[E.cell == 'MPDB'].sort_values('ns').reset_index(drop=True); rows = []
    for e in E.itertuples():
        j = int(np.searchsorted(ns, e.ns)) + 1
        if j >= len(ns) or ns[j] - e.ns > 5 * V.NS:
            continue
        m = int(sm[j]); i0 = si[td[j]]; rec = dict(trade_date=e.trade_date, s=e.s, cash=e.mag == 1.0, adr=e.adr)
        for tag, cap in (('live', False), ('flat', True)):
            if cap and not (e.mag == 1.0 and 575 <= m < 960):
                rec[tag] = rec[tag + '_c'] = rec[tag + '_f'] = np.nan; continue
            rec[tag] = walk(D, j, e.s, e.stop, e.target, e.hold, cap) / e.adr
            for suf, shifts in CTL.items():
                ctl = []
                for k in shifts:
                    if not 0 <= i0 + k < len(Ss):
                        continue
                    q = Ss[i0 + k]; A = adr.get(q['td'], np.nan); hit = q['a'] + np.flatnonzero(sm[q['a']:q['b']] == m)[:1]
                    if len(hit) and np.isfinite(A) and A > 0 and q['ok']:
                        f = A / e.adr; ctl.append(walk(D, int(hit[0]), e.s, e.stop * f, e.target * f, e.hold, cap) / A)
                rec[tag + suf] = float(np.nanmean(ctl)) if len(ctl) else np.nan
        rows.append(rec)
    Z = pd.DataFrame(rows); Z.to_parquet(os.path.join(R.OUT, 'mpdb_audit.parquet')); res = {}
    usd = lambda x: 2 * (np.nanmean(x) * ADR0 - Q.COST)                                             # noqa: E731
    def line(nm, q, tag):                                                                           # noqa: E306
        q = q[q[tag].notna() & q[tag + '_c'].notna() & q[tag + '_f'].notna()]
        if len(q) < 5:
            print(f'   {nm}: n {len(q)}'); return
        x = q[tag].to_numpy(float); day = q.assign(u=x).groupby('trade_date').u.sum().sort_values(ascending=False); top = day.head(5).sum() / x.sum() if x.sum() else np.nan; bx = Q.boot_mean(x, q.trade_date.to_numpy(), seed=318)
        out = dict(n=len(q), fire=float(x.mean()), fire_ci90=[float(np.percentile(bx, 5)), float(np.percentile(bx, 95))], usd=float(usd(x)), wins=float((x > 0).mean()), median=float(np.median(x)), top5=float(top)); txt = []
        for suf, lab in (('_c', 'near control'), ('_f', 'far control')):
            cx = q[tag + suf].to_numpy(float); d = x - cx; b = Q.boot_mean(d, q.trade_date.to_numpy(), seed=318); lo, hi = np.percentile(b, 5) * 100, np.percentile(b, 95) * 100
            out[lab] = dict(control=float(cx.mean()), diff=float(d.mean()), ci90=[float(lo), float(hi)]); txt.append(f"{lab} {cx.mean() * 100:+.2f}%, fire minus it {d.mean() * 100:+.2f}% [90% {lo:+.2f}, {hi:+.2f}] = ${2 * d.mean() * ADR0:+.2f}")
        res[f'{tag}|{nm}'] = out
        print(f"   {nm}: n {len(q)} | fire {x.mean() * 100:+.2f}% of ADR20 [90% {out['fire_ci90'][0] * 100:+.2f}, {out['fire_ci90'][1] * 100:+.2f}] (${usd(x):+.2f} per MNQ at 637.9; wins {np.mean(x > 0):.2f}, median {np.median(x) * 100:+.2f}%) | " + ' | '.join(txt) + f" | best 5 days = {top:.2f} of the total", flush=True)
    for tag, title in (('live', 'LIVE EXIT SHAPE, honest stop fills (runs past the session)'), ('flat', 'SAME STOP, FLAT BY 16:55 (cash-hours fires entered 09:35-15:59)')):
        print(title); cs = [('all', Z)] if tag == 'flat' else [('all', Z), ('cash-hours config', Z[Z.cash]), ('overnight config', Z[~Z.cash])]
        for nm, q in cs:
            line(nm, q, tag)
        q = Z[Z.cash] if tag == 'live' else Z
        for nm, m in (('long', q.s == 1), ('short', q.s == -1), ('2016-2020', q.trade_date < pd.Timestamp(R2.HALF)), ('2021-2025', q.trade_date >= pd.Timestamp(R2.HALF)), ('2023-2025', q.trade_date >= pd.Timestamp('2023-01-01'))):
            line(('cash config, ' if tag == 'live' else '') + nm, q[m], tag)
        print('   by year, fire / fire minus the far control (% of ADR20; n): ' + ' | '.join(f"{y}: {g[tag].mean() * 100:+.1f} / {(g[tag] - g[tag + '_f']).mean() * 100:+.1f} ({len(g)})" for y, g in q[q[tag].notna()].groupby(q.trade_date.dt.year)), flush=True)
    json.dump(res, open(os.path.join(R.OUT, 'mpdb_audit.json'), 'w'), indent=1)


if __name__ == '__main__':
    run()
