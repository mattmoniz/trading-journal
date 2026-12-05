"""Autopsy and corrected run for row 318 (plan: docs/GOOD_LIST_R2B_PREREG_20261205.md sections 7 and 11, each written before its run). The screen years
2016-09..2025-05 only; each stage logs its own EXPLORE look first.
  first      the major pivot defended break with its LIVE exit shape: honest stop fills (a bar that opens beyond the stop fills at its open), drift controls
             (same direction and shape at the same clock minute on neighbouring sessions), the spread over years / days, the flat-by-16:55 form.
  corrected  Amendment B2, after an independent review: MPDB_C = the pivot break with machines ended at a contract switch and live's one-open-row rule;
             FA_*_11 = the failed auction evaluated only from 11:00 as live does; the recipe statistics for both, then the autopsy on the corrected fires.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/good_list_r2b_mpdb_audit.py <first|corrected>"""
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
# Controls: NEAR (five sessions either side; the sessions BEFORE a break lean its way by construction, so it is harsh), FAR (6 to 15 away either side),
# and FAR split into the sessions before and after (the review's point: the far sessions before a break may lean against it).
CTL = {'_c': [k for k in range(-5, 6) if k], '_f': [k for k in range(-15, 16) if abs(k) >= 6], '_fb': list(range(-15, -5)), '_fa': list(range(6, 16))}


def walk(D, j, s, stop, target, hold, cap):
    """(points in the trade's direction before costs, index of the exit bar) of one trade entered at the open of bar j. Stop first within a bar; a bar
    opening beyond the stop fills at its open."""
    ns, o, h, l, c, kk, td, sm = D; en = o[j]; end = ns[j] + hold * V.NS; i = j
    while i < len(ns) and ns[i] <= end and kk[i] == kk[j] and (not cap or (td[i] == td[j] and sm[i] < CAP)):
        gap = s * (o[i] - en)
        if gap <= -stop:
            return gap, i
        if ((en - l[i]) if s > 0 else (h[i] - en)) >= stop:
            return -stop, i
        if ((h[i] - en) if s > 0 else (en - l[i])) >= target:
            return target, i
        i += 1
    return (s * (c[i - 1] - en), i - 1) if i > j else (np.nan, j)


def one_open(D, E):
    """Live's idx_as_unique_setup: a fire is kept only if no earlier same-direction fire of its calendar date is still open under the live exit."""
    ns = D[0]; E = E.sort_values('ns').reset_index(drop=True); keep = []; until = {}
    for e in E.itertuples():
        j = int(np.searchsorted(ns, e.ns)) + 1
        if j >= len(ns) or ns[j] - e.ns > 5 * V.NS or ns[j] <= until.get((e.cal, e.s), -1):
            keep.append(False); continue
        until[(e.cal, e.s)] = ns[walk(D, j, e.s, e.stop, e.target, e.hold, False)[1]]; keep.append(True)
    return E[np.array(keep)].reset_index(drop=True)


def autopsy(B, D, Ss, sm, E, out):
    ns, td = D[0], D[6]; adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); si = {s['td']: i for i, s in enumerate(Ss)}; rows = []
    for e in E.itertuples():
        j = int(np.searchsorted(ns, e.ns)) + 1
        if j >= len(ns) or ns[j] - e.ns > 5 * V.NS:
            continue
        m = int(sm[j]); i0 = si[td[j]]; rec = dict(trade_date=e.trade_date, s=e.s, cash=e.mag == 1.0, adr=e.adr)
        for tag, cap in (('live', False), ('flat', True)):
            if cap and not (e.mag == 1.0 and 575 <= m < 960):
                rec.update({tag + suf: np.nan for suf in ('', *CTL)}); continue
            rec[tag] = walk(D, j, e.s, e.stop, e.target, e.hold, cap)[0] / e.adr
            for suf, shifts in CTL.items():
                ctl = []
                for k in shifts:
                    if not 0 <= i0 + k < len(Ss):
                        continue
                    q = Ss[i0 + k]; A = adr.get(q['td'], np.nan); hit = q['a'] + np.flatnonzero(sm[q['a']:q['b']] == m)[:1]
                    if len(hit) and np.isfinite(A) and A > 0 and q['ok']:
                        f = A / e.adr; ctl.append(walk(D, int(hit[0]), e.s, e.stop * f, e.target * f, e.hold, cap)[0] / A)
                rec[tag + suf] = float(np.nanmean(ctl)) if len(ctl) else np.nan
        rows.append(rec)
    Z = pd.DataFrame(rows); Z.to_parquet(os.path.join(R.OUT, out + '.parquet')); res = {}
    usd = lambda x: 2 * (np.nanmean(x) * ADR0 - Q.COST)                                             # noqa: E731
    def line(nm, q, tag):                                                                           # noqa: E306
        q = q[q[tag].notna() & q[tag + '_c'].notna() & q[tag + '_f'].notna()]
        if len(q) < 5:
            print(f'   {nm}: n {len(q)}'); return
        x = q[tag].to_numpy(float); day = q.assign(u=x).groupby('trade_date').u.sum().sort_values(ascending=False); top = day.head(5).sum() / x.sum() if x.sum() else np.nan; bx = Q.boot_mean(x, q.trade_date.to_numpy(), seed=318)
        o_ = dict(n=len(q), fire=float(x.mean()), fire_ci90=[float(np.percentile(bx, 5)), float(np.percentile(bx, 95))], usd=float(usd(x)), wins=float((x > 0).mean()), median=float(np.median(x)), top5=float(top)); txt = []
        for suf, lab in (('_c', 'near control'), ('_f', 'far control')):
            cx = q[tag + suf].to_numpy(float); d = x - cx; b = Q.boot_mean(d, q.trade_date.to_numpy(), seed=318); lo, hi = np.percentile(b, 5) * 100, np.percentile(b, 95) * 100
            o_[lab] = dict(control=float(cx.mean()), diff=float(d.mean()), ci90=[float(lo), float(hi)]); txt.append(f"{lab} {cx.mean() * 100:+.2f}%, fire minus it {d.mean() * 100:+.2f}% [90% {lo:+.2f}, {hi:+.2f}] = ${2 * d.mean() * ADR0:+.2f}")
        o_['far_before'], o_['far_after'] = float(np.nanmean(q[tag + '_fb'])), float(np.nanmean(q[tag + '_fa'])); res[f'{tag}|{nm}'] = o_
        print(f"   {nm}: n {len(q)} | fire {x.mean() * 100:+.2f}% of ADR20 [90% {o_['fire_ci90'][0] * 100:+.2f}, {o_['fire_ci90'][1] * 100:+.2f}] (${usd(x):+.2f} per MNQ at 637.9; wins {np.mean(x > 0):.2f}, median {np.median(x) * 100:+.2f}%) | " + ' | '.join(txt)
              + f" | far control before / after the fire {o_['far_before'] * 100:+.2f}% / {o_['far_after'] * 100:+.2f}% | best 5 days = {top:.2f} of the total", flush=True)
    for tag, title in (('live', 'LIVE EXIT SHAPE, honest stop fills (runs past the session)'), ('flat', 'SAME STOP, FLAT BY 16:55 (cash-hours fires entered 09:35-15:59)')):
        print(title); cs = [('all', Z)] if tag == 'flat' else [('all', Z), ('cash-hours config', Z[Z.cash]), ('overnight config', Z[~Z.cash])]
        for nm, q in cs:
            line(nm, q, tag)
        q = Z[Z.cash] if tag == 'live' else Z
        for nm, m in (('long', q.s == 1), ('short', q.s == -1), ('2016-2020', q.trade_date < pd.Timestamp(R2.HALF)), ('2021-2025', q.trade_date >= pd.Timestamp(R2.HALF)), ('2023-2025', q.trade_date >= pd.Timestamp('2023-01-01'))):
            line(('cash config, ' if tag == 'live' else '') + nm, q[m], tag)
        print('   by year, fire / fire minus the far control (% of ADR20; n): ' + ' | '.join(f"{y}: {g[tag].mean() * 100:+.1f} / {(g[tag] - g[tag + '_f']).mean() * 100:+.1f} ({len(g)})" for y, g in q[q[tag].notna()].groupby(q.trade_date.dt.year)), flush=True)
    json.dump(res, open(os.path.join(R.OUT, out + '.json'), 'w'), indent=1)


def look(ref, label):
    mk = os.path.join(R.OUT, f'look_{ref}.txt'); os.makedirs(R.OUT, exist_ok=True)
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=R.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ stitched 1-min bars (the screen years, a further read)', kind='EXPLORE', tests=2 if ref == 'corrected' else 0, label=label,
                                                 script='scripts/edge_plan/good_list_r2b_mpdb_audit.py', prereg=R.PREREG, claimSlug=R.CLAIM, ref=f'{R.FAMILY}_{ref}1', notes=dict(post_hoc=True)))) + '\n')
    print('look', open(mk).read().strip(), flush=True)


def frame():
    B = V.frame('NQ', 'calib'); sm, Ss = G.sessions(B); return B, sm, Ss, (B.ns.to_numpy(), *(B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')), B.contract.to_numpy(), B.trade_date.to_numpy(), sm)


def first():
    look('mpdb_audit', 'Row 318 autopsy: the major pivot defended break with its live exit shape (honest stop fills, a same-minute drift control on the neighbouring sessions, by year / direction, flat by 16:55)')
    B, sm, Ss, D = frame(); E = pd.read_parquet(os.path.join(R.OUT, 'events_B2b.parquet')); autopsy(B, D, Ss, sm, E[E.cell == 'MPDB'].sort_values('ns').reset_index(drop=True), 'mpdb_audit')


def corrected():
    look('corrected', 'Row 318 Amendment B2: MPDB_C (machines ended at a contract switch, one open row a date and direction) and FA_GLINE_11 (the failed auction from 11:00), two-sided, BH 0.10; the autopsy on the corrected fires')
    B, sm, Ss, D = frame(); M0 = R.mpdb_events(B, clean=True); M = one_open(D, M0).assign(cell='MPDB_C'); F = R.fa_events(B, 660, '_11'); E = pd.concat([M, F], ignore_index=True); E.to_parquet(os.path.join(R.OUT, 'events_B2b_corrected.parquet'))
    print(f"MPDB_C: fires with machines ended at a contract switch {len(M0)}; kept under the one-open-row rule {len(M)} (long {int((M.s == 1).sum())}, short {int((M.s == -1).sum())}; cash-hours config {int((M.mag == 1).sum())}, overnight {int((M.mag == 0).sum())})")
    print('FA from 11:00: ' + ' | '.join(f"{c}: {int((F.cell == c).sum())}" for c in ('FA_GLINE_11', 'FA_PWH_11', 'FA_PWL_11')), flush=True); res = {}; counted = ['MPDB_C', 'FA_GLINE_11']
    for cn in counted + ['FA_PWH_11', 'FA_PWL_11']:
        Z = V.rides(B, E[E.cell == cn].sort_values('ns').reset_index(drop=True), 0, R2.K, R2.HZ); Z.to_parquet(os.path.join(R.OUT, f'rides_{cn}.parquet')); res[cn] = R2.stat(Z) if len(Z) >= 5 else dict(n=len(Z))
    for cn, q in zip(counted, R2.bh([res[c]['p'] for c in counted])):
        r = res[cn]; r['q'] = q; r['survives'] = bool(q < R2.QMAX and abs(r['effect']) >= R2.FLOOR and r['halves'][0] * r['halves'][1] > 0 and r['usd']['637.9'] > 0); r['verdict'] = 'SURVIVES the screen' if r['survives'] else 'does not survive'; R2.show(cn, r)
        Z = pd.read_parquet(os.path.join(R.OUT, f'rides_{cn}.parquet')); print(f"   {cn} by direction (described): long n {int((Z.s == 1).sum())}, {Z[Z.s == 1].ride.mean():+.3f}; short n {int((Z.s == -1).sum())}, {Z[Z.s == -1].ride.mean():+.3f}" + (f"; cash-hours config n {int((Z.mag == 1).sum())}, {Z[Z.mag == 1].ride.mean():+.3f}; overnight n {int((Z.mag == 0).sum())}, {Z[Z.mag == 0].ride.mean():+.3f}" if cn == 'MPDB_C' else ''))
    for cn in ('FA_PWH_11', 'FA_PWL_11'):
        r = res[cn]
        if r['n'] >= 5:
            r['verdict'] = 'described only: too rare to judge'; R2.show(cn, r)
        else:
            print(f"{cn}: n {r['n']} (too few to describe)")
    json.dump(res, open(os.path.join(R.OUT, 'screen_B2b_corrected.json'), 'w'), indent=1, default=float); autopsy(B, D, Ss, sm, M, 'mpdb_audit_corrected')


if __name__ == '__main__':
    {'first': first, 'corrected': corrected}[sys.argv[1] if len(sys.argv) > 1 else '']()
