"""Fires as a readiness signal (register row 313; FROZEN prereg docs/FIRE_READINESS_PREREG_20261205.md; family / claim fire_readiness_20261205).
R1 (described): how often a 0.10 ADR20 move follows within 30 minutes at liquidity-pull / tell fires against ordinary minutes matched on year,
half hour of the day, the previous 30 minutes' range (tenths) and the previous 5 minutes' range (thirds). R2 / R3 (counted): row 312's
trade-by-trade fade at a level's first test, with a fire in the 30 minutes before the touch vs none, and by the fire's direction.
Stages: screen (R1 on all read years, R2 / R3 to 2021-12-31; logs its look first) | check | confirm (survivors, 2022-01..2025-05-16).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/fire_readiness.py <stage>"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import first_impression as F  # noqa: E402

OV, Q, NSM = F.OV, F.Q, F.NSM
FAMILY = CLAIM = 'fire_readiness_20261205'; PREREG = 'docs/FIRE_READINESS_PREREG_20261205.md'
OUT = os.path.join(OV.ROOT, 'scratch', 'edge_plan', 'fire_readiness'); K, W30, W5 = 0.10, 30, 5
FIRES = os.path.join(OV.ROOT, 'scratch', 'edge_plan', 'fire_flow_direction', 'events.parquet'); TESTS = os.path.join(OV.ROOT, 'scratch', 'edge_plan', 'first_impression', 'events.parquet')


def look_once(stage, tests, label, notes):
    """This family's own look (its own ref: borrowing first_impression.look_once collided with look 902's ref and logged nothing, 2026-12-05)."""
    import subprocess
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{stage}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        win = f'2016-09-09..{F.SCREEN_TO} (R1 described on 2016-09-09..{F.END})' if stage == 'screen' else f'{F.CONFIRM_FROM}..{F.END}'
        lk = dict(family=FAMILY, dataWindow=f'{win} NQ: row 311 fires, row 312 level first tests (trade-by-trade fades), stitched 1-min bars', kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/fire_readiness.py', prereg=PREREG, claimSlug=CLAIM,
                  ref=f'fire_readiness_20261205_{stage}1', notes=notes)
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=OV.ROOT, capture_output=True, text=True); i = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
        if i is None:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(i) + '\n')
    print('look', open(mk).read().strip(), flush=True)


def minute_table(B):
    """Every minute bar: reach (a 0.10 ADR20 move either way within the next 30 bars, from its open), the range of the previous 30 and 5 bars in
    ADR20; NaN where the bars are not consecutive minutes."""
    from numpy.lib.stride_tricks import sliding_window_view as sw
    ns, o, h, l = B.ns.to_numpy(), B.open.to_numpy(float), B.high.to_numpy(float), B.low.to_numpy(float); n = len(ns); adr = Q.adr20(B); A = B.trade_date.map(adr).to_numpy(float)
    reach = np.full(n, np.nan); m = n - W30 + 1; fh, fl = sw(h, W30).max(axis=1), sw(l, W30).min(axis=1); ok = (ns[W30 - 1:] - ns[:m]) == (W30 - 1) * NSM
    reach[:m] = np.where(ok & (A[:m] > 0), ((fh >= o[:m] + K * A[:m]) | (fl <= o[:m] - K * A[:m])).astype(float), np.nan)
    def back(w):
        r = np.full(n, np.nan); hh, ll = sw(h, w).max(axis=1), sw(l, w).min(axis=1); good = ((ns[w - 1:-1] - ns[:n - w]) == (w - 1) * NSM) & ((ns[w:] - ns[w - 1:-1]) == NSM)
        r[w:] = np.where(good, (hh[:n - w] - ll[:n - w]) / A[w:], np.nan); return r
    sm = (B.clock.to_numpy() - 1) % 1440
    return pd.DataFrame({'ns': ns, 'trade_date': B.trade_date.to_numpy(), 'sm': sm, 'reach': reach, 'r30': back(W30), 'r5': back(W5), 'thin': B.thin.to_numpy(bool)})


def r1(M, Fz):
    out = {}
    for u, sess in (('VAC_RTH', 'C'), ('TELL', 'C'), ('VAC_GBX', 'O')):
        m = ((M.sm >= 575) & (M.sm <= 929)) if sess == 'C' else ((M.sm >= 1085) | (M.sm <= 539)); X = M[m & M.reach.notna() & M.r30.notna() & M.r5.notna() & ~M.thin].copy()
        X['yr'] = pd.to_datetime(X.trade_date).dt.year; X['hh'] = X.sm // 30; X['d30'] = X.groupby('yr').r30.transform(lambda v: pd.qcut(v, 10, labels=False, duplicates='drop')); X['t5'] = X.groupby('yr').r5.transform(lambda v: pd.qcut(v, 3, labels=False, duplicates='drop'))
        f = Fz[Fz.unit == u]; fb = -(-f.t.to_numpy() // NSM) * NSM; Y = X[X.ns.isin(fb)]; cnt = pd.Series(fb).value_counts(); wts = Y.ns.map(cnt).to_numpy(float)
        exp = lambda keys: float(np.average(Y.merge(X.groupby(keys).reach.mean().rename('e').reset_index(), on=keys, how='left').e.to_numpy(), weights=wts))   # noqa: E731
        act = float(np.average(Y.reach.to_numpy(), weights=wts)); e1, e2, e3 = exp(['yr', 'hh']), exp(['yr', 'hh', 'd30']), exp(['yr', 'hh', 'd30', 't5'])
        cell = X.groupby(['yr', 'hh', 'd30', 't5']).reach.mean().rename('e').reset_index(); Z = Y.merge(cell, on=['yr', 'hh', 'd30', 't5'], how='left').assign(w=wts); Z['x'] = (Z.reach - Z.e) * Z.w
        g = Z.groupby('trade_date').agg(x=('x', 'sum'), w=('w', 'sum')).to_numpy(); rng = np.random.default_rng(313_001); bs = [g[i, 0].sum() / g[i, 1].sum() for i in (rng.integers(0, len(g), len(g)) for _ in range(2000))]
        out[u] = dict(n=int(wts.sum()), actual=act, clock=e1, clock_30=e2, clock_30_5=e3, excess=act - e3, ci90=[float(np.percentile(bs, 5)), float(np.percentile(bs, 95))], all_minutes=float(X.reach.mean()))
        print(f"{u}: fires {out[u]['n']}; a 0.10 ADR20 move within 30 min follows {act:.3f} of fires | all minutes of that session {out[u]['all_minutes']:.3f} | same year + half hour {e1:.3f} | + same last-30-min range {e2:.3f} | + same last-5-min range {e3:.3f} "
              f"-> excess over the full match {act - e3:+.3f} [90% {out[u]['ci90'][0]:+.3f}, {out[u]['ci90'][1]:+.3f}]", flush=True)
    return out


def level_rows(Fz):
    T = pd.read_parquet(TESTS); T = T[T.ride1.notna()].reset_index(drop=True); f = Fz[Fz.unit.isin(['VAC_RTH', 'TELL'])].sort_values('t'); ft, fd = f.t.to_numpy(), f['dir'].to_numpy(); t1 = T.t1_us.to_numpy(np.int64) * 1000
    i = np.searchsorted(ft, t1, 'left') - 1; has = (i >= 0) & (t1 - ft[np.clip(i, 0, len(ft) - 1)] <= W30 * NSM); d = np.where(has, fd[np.clip(i, 0, len(ft) - 1)], 0)
    return pd.DataFrame({'trade_date': T.trade_date.to_numpy(), 'ride': T.ride1.to_numpy(float), 'gross': T.pts1.to_numpy(float), 'adr': T.adr.to_numpy(float), 'recent': has, 'with_fade': has & (d == T.a1.to_numpy()), 'into': has & (d == -T.a1.to_numpy())})


def r23(Z, lo, hi):
    W = Z[(Z.trade_date >= pd.Timestamp(lo)) & (Z.trade_date <= pd.Timestamp(hi))]; mid = W.trade_date.sort_values().iloc[len(W) // 2]
    return {'R2': F.diff(W[W.recent], W[~W.recent], mid, 313_002), 'R3': F.diff(W[W.with_fade], W[W.into], mid, 313_003)}


def run(stage):
    os.makedirs(OUT, exist_ok=True); Fz = pd.read_parquet(FIRES); Fz = Fz[Fz.kind == 'fire']
    if stage == 'screen':
        look_once('screen', 2, 'Row 313 screen: fires as readiness. R1 described (all read years): a move within 30 min at pull / tell fires vs minutes matched on year, half hour, last-30 and last-5-minute range. R2 / R3 counted to 2021-12-31: the trade-by-trade fade at a level first test with a fire in the prior 30 min vs none, and by the fire direction', {'k': K})
        B = OV.frame('NQ', 'calib'); res1 = r1(minute_table(B), Fz); del B
    Z = level_rows(Fz); res = r23(Z, *(('2016-01-01', F.SCREEN_TO) if stage in ('screen', 'check') else (F.CONFIRM_FROM, F.END)))
    if stage == 'confirm':
        S = json.load(open(os.path.join(OUT, 'screen.json'))); surv = S['survivors']
        if not surv or os.path.exists(os.path.join(OUT, 'confirm.json')):
            sys.exit('refused: nothing survived the screen, or the confirm years were already read')
        look_once('confirm', len(surv), f'Row 313 confirm: {sorted(surv)} on 2022-01..2025-05-16, one-sided, Holm 0.05', {'survivors': surv})
    keys = [k for k in ('R2', 'R3') if 'p' in res[k]]
    for k, a in zip(keys, F.C.holm([res[k]['p'] for k in keys])):
        r = res[k]; r['p_holm'] = a; r['survives'] = bool(a < 0.05 and abs(r['effect']) >= 0.05 and r['halves'][0] * r['effect'] > 0 and r['halves'][1] * r['effect'] > 0)
    for k in ('R2', 'R3'):
        F.show(k + (' fade with a fire in the prior 30 min minus none' if k == 'R2' else ' fire points the fade way minus fire points into the level'), res[k], f" (Holm {res[k]['p_holm']:.4f})" if 'p_holm' in res[k] else '')
        if stage != 'confirm':
            print(f"   -> {'SURVIVES the screen' if res[k].get('survives') else 'does not survive'}" + (' (screen years: a code check)' if stage == 'check' else ''))
    if stage == 'screen':
        json.dump({'R1': res1, 'tests': res, 'survivors': {k: (1 if res[k]['effect'] > 0 else -1) for k in keys if res[k]['survives']}}, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=str)
    if stage == 'confirm':
        for k, d in surv.items():
            r = res[k]; p1 = r['p'] / 2 if d * r['effect'] > 0 else 1 - r['p'] / 2; r['verdict'] = 'CONFIRMED' if (p1 * len(surv) < 0.05 and d * r['effect'] >= 0.05) else ('NOT SUPPORTED' if d * r['effect'] <= 0 else 'SAME DIRECTION, UNDER THE BAR'); print(f"   {k}: one-sided p {p1:.4f} -> {r['verdict']} on 2022-2025")
        json.dump({'tests': {k: res[k] for k in surv}}, open(os.path.join(OUT, 'confirm.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['screen', 'check', 'confirm']); run(ap.parse_args().stage)
