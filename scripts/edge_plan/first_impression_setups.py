"""Register row 312, Amendment A1: the SETUP half of 'first impression of the day'. A setup's first fire of the session WON or LOST (its own
direction, +-0.10 ADR20, 30 minutes; rows built for row 311). Do its later fires that session (>= 30 minutes after the first) do better on
WON days than on LOST days? One counted test, units combined with fixed weights. Stages: screen (to 2021-12-31) | check | confirm.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/first_impression_setups.py <stage>"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import first_impression as F  # noqa: E402

SRC = os.path.join(F.OV.ROOT, 'scratch', 'edge_plan', 'fire_flow_direction', 'events.parquet'); UNITS = ['VAC_RTH', 'VAC_GBX', 'TELL']; GAP = 30 * 60 * 10**9


def later_fires():
    E = pd.read_parquet(SRC); E = E[E.kind == 'fire'].sort_values('t').reset_index(drop=True); E['own'] = E['dir'] * E.ride; rows = []
    for (u, td), q in E.groupby(['unit', 'trade_date']):
        f = q.iloc[0]
        if f.own == 0 or len(q) < 2:
            continue
        L = q[q.t >= f.t + GAP]
        if len(L):
            rows.append(pd.DataFrame({'unit': u, 'trade_date': td, 'won': f.own > 0, 'own': L.own.to_numpy()}))
    return pd.concat(rows, ignore_index=True)


def stat(Z, w):
    g = Z.groupby(['unit', 'won']).own.mean(); return float(sum(w[u] * (g.get((u, True), np.nan) - g.get((u, False), np.nan)) for u in UNITS))


def run(stage):
    Z = later_fires(); scr = Z[Z.trade_date <= F.SCREEN_TO]; n = scr.groupby('unit').size(); w = {u: float(n[u] / n.sum()) for u in UNITS}
    if stage == 'screen':
        F.look_once('screen_setups', 1, 'Row 312 Amendment A1 screen: a setup first fire of the session won or lost; own-direction ride of its later fires that session, WON days minus LOST days, three units, fixed weights; to 2021-12-31, two-sided 0.05', {'amendment': 'A1'})
    if stage == 'confirm':
        S = json.load(open(os.path.join(F.OUT, 'setups_screen.json')))
        if not S['survives'] or os.path.exists(os.path.join(F.OUT, 'setups_confirm.json')):
            sys.exit('refused: S1 did not survive the screen, or the confirm years were already read')
        F.look_once('confirm_setups', 1, 'Row 312 Amendment A1 confirm: S1 on 2022-01..2025-05-16, one-sided', {'amendment': 'A1'})
    W = scr if stage in ('screen', 'check') else Z[Z.trade_date >= F.CONFIRM_FROM]; obs = stat(W, w); days = W.trade_date.unique(); idx = {d: q for d, q in W.groupby('trade_date')}; rng = np.random.default_rng(312_101)
    bs = np.array([stat(pd.concat([idx[d] for d in rng.choice(days, len(days))], ignore_index=True), w) for _ in range(2000)]); p2 = float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean())))
    mid = np.sort(W.trade_date.to_numpy())[len(W) // 2]; hv = [stat(W[W.trade_date <= mid], w), stat(W[W.trade_date > mid], w)]
    print(f"S1 ({'screen years' if stage != 'confirm' else 'confirm years'}): later fires' own direction, WON days minus LOST days, weighted {obs:+.4f} [90% {np.percentile(bs, 5):+.4f}, {np.percentile(bs, 95):+.4f}], two-sided p {p2:.4f}, halves {hv[0]:+.4f} / {hv[1]:+.4f}; weights {json.dumps({u: round(v, 3) for u, v in w.items()})}")
    for u in UNITS:
        a, b = W[(W.unit == u) & W.won], W[(W.unit == u) & ~W.won]; print(f"   {u}: after a first fire that WON {a.own.mean():+.4f} (n {len(a)} on {a.trade_date.nunique()} days), after one that LOST {b.own.mean():+.4f} (n {len(b)} on {b.trade_date.nunique()} days)")
    if stage == 'screen':
        sv = bool(p2 < 0.05 and abs(obs) >= 0.05 and hv[0] * obs > 0 and hv[1] * obs > 0); print('   -> ' + ('SURVIVES the screen' if sv else 'does not survive')); json.dump(dict(effect=obs, p=p2, halves=hv, survives=sv, direction=1 if obs > 0 else -1), open(os.path.join(F.OUT, 'setups_screen.json'), 'w'))
    if stage == 'confirm':
        d = S['direction']; p1 = p2 / 2 if d * obs > 0 else 1 - p2 / 2; v = 'CONFIRMED' if (p1 < 0.05 and d * obs >= 0.05) else ('NOT SUPPORTED' if d * obs <= 0 else 'SAME DIRECTION, UNDER THE BAR'); print(f'   -> one-sided p {p1:.4f}: {v} on 2022-2025')
        json.dump(dict(effect=obs, p_one=p1, verdict=v), open(os.path.join(F.OUT, 'setups_confirm.json'), 'w'))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['screen', 'check', 'confirm']); run(ap.parse_args().stage)
