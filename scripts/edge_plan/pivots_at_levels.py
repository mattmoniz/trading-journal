"""EXPLORE (description, no test): were the big market levels there at the turning points? (user 2026-12-16 ~11:38: 'at the inevitable pivot points where we can look
back and see that definitively the tide changed ... were there market levels, big market levels, at those points').
NQ 1-min bars 2016-09-09..2025-05-16 (history already read; OV.frame refuses the sealed years).
PIVOTS (hindsight): a zigzag on each trade date's bars (18:00..17:00 ET): a high / low counts once price has come back 0.25 ADR20 from it; plus the cash-session high / low.
LEVELS (known before the bar): prior-day cash high / low / close, overnight high / low (cash pivots only), prior-week and prior-month high / low (whole sessions), and
round 100-point numbers; a level from another contract month is dropped.
AT A LEVEL = within 0.02 ADR20 of the pivot's extreme. Two chance controls: the same levels moved +-0.10 / +-0.20 ADR20 (fake levels at the same spacing), and a random
price the same session traded (same RTH / Globex part).
REVERSE: of the first touches of each level, how many were the turn (a zigzag pivot within 0.02 ADR20 of it in the next 30 min) vs the same for fake levels.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/pivots_at_levels.py"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import opening_half_hour_vault as OV  # noqa: E402
import screen_lib as L  # noqa: E402

FAMILY = 'pivots_at_levels_20261216'; OUT = os.path.join(OV.ROOT, 'scratch', 'edge_plan', 'pivots_at_levels')
ZZ, TOL, SHIFTS, AFTER = 0.25, 0.02, (-0.20, -0.10, 0.10, 0.20), 30
RTH0, RTH1 = 570, 960
FAMS = ['PD_H', 'PD_L', 'PD_C', 'ON_H', 'ON_L', 'PW_H', 'PW_L', 'PM_H', 'PM_L', 'ROUND100']


def sessions(B):
    sm = (B.clock.to_numpy() - 1) % 1440; td = B.trade_date.to_numpy(); cut = np.flatnonzero(np.r_[True, td[1:] != td[:-1], True])
    h, l, c, k = B.high.to_numpy(float), B.low.to_numpy(float), B.close.to_numpy(float), B.contract.to_numpy(); rows = []
    for a, b in zip(cut[:-1], cut[1:]):
        m = sm[a:b]; r = np.flatnonzero((m >= RTH0) & (m < RTH1)) + a; on = np.flatnonzero((m >= 1080) | (m < RTH0)) + a
        rows.append(dict(td=pd.Timestamp(td[a]), a=a, b=b, one=bool((k[a:b] == k[a]).all()), k=k[a], hi=h[a:b].max(), lo=l[a:b].min(), nb=b - a,
                         rh=h[r].max() if len(r) >= 300 else np.nan, rl=l[r].min() if len(r) >= 300 else np.nan, rc=c[r[-1]] if len(r) >= 300 else np.nan,
                         oh=h[on].max() if len(on) >= 300 else np.nan, ol=l[on].min() if len(on) >= 300 else np.nan, thin=bool(B.thin.iat[a])))
    S = pd.DataFrame(rows); S['usable'] = (S.nb >= 900) & S.one
    S['adr'] = (S.hi - S.lo).where(S.usable).shift(1).rolling(20, min_periods=15).mean(); return S


def levels(S):
    """Per session: dict family -> price, each built only from earlier data of the same contract."""
    wk = S.td.dt.to_period('W-SUN'); mo = S.td.dt.to_period('M'); out = []
    W = S.groupby(wk).agg(h=('hi', 'max'), l=('lo', 'min'), k=('k', 'last'), k0=('k', 'first'), one=('one', 'all'))
    M = S.groupby(mo).agg(h=('hi', 'max'), l=('lo', 'min'), k=('k', 'last'), k0=('k', 'first'), one=('one', 'all'))
    for i, s in S.iterrows():
        d = {}
        if i > 0 and S.k.iat[i - 1] == s.k and (s.td - S.td.iat[i - 1]).days <= 4:
            d.update(PD_H=S.rh.iat[i - 1], PD_L=S.rl.iat[i - 1], PD_C=S.rc.iat[i - 1])
        d.update(ON_H=s.oh, ON_L=s.ol)
        for nm, G, key in (('PW', W, wk.iat[i] - 1), ('PM', M, mo.iat[i] - 1)):
            if key in G.index and G.at[key, 'one'] and G.at[key, 'k'] == s.k:
                d[nm + '_H'] = G.at[key, 'h']; d[nm + '_L'] = G.at[key, 'l']
        out.append({f: v for f, v in d.items() if v == v})
    return out


def zigzag(h, l, thr):
    """Hindsight pivots on one session: list of (bar, +1 high / -1 low, price)."""
    piv = []; d = 0; ei, ep = 0, h[0]; lo_i, lo_p = 0, l[0]; hi_i, hi_p = 0, h[0]
    for i in range(1, len(h)):
        if d >= 0:
            if h[i] > hi_p: hi_i, hi_p = i, h[i]
            if d == 0 and l[i] < lo_p: lo_i, lo_p = i, l[i]
            if hi_p - l[i] >= thr and (d == 1 or hi_i > lo_i):
                piv.append((hi_i, 1, hi_p)); d = -1; lo_i, lo_p = i, l[i]; continue
        if d <= 0:
            if l[i] < lo_p: lo_i, lo_p = i, l[i]
            if d == 0 and h[i] > hi_p: hi_i, hi_p = i, h[i]
            if h[i] - lo_p >= thr and (d == -1 or lo_i > hi_i):
                piv.append((lo_i, -1, lo_p)); d = 1; hi_i, hi_p = i, h[i]
    return piv


def near(p, lv, fam, adr, shift=0.0):
    """Distance (ADR20) from price p to the family's level moved by shift ADR20; ROUND100 = the nearest multiple of 100 (moved the same way)."""
    if fam == 'ROUND100':
        q = p - shift * adr; return abs(q - round(q / 100) * 100) / adr
    return abs(p - (lv[fam] + shift * adr)) / adr if fam in lv else np.nan


def main():
    os.makedirs(OUT, exist_ok=True)
    lk = L.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ 1-min bars (already-read history)', kind='EXPLORE', tests=0,
                         label='EXPLORE: are big levels at hindsight turning points more than chance (shifted levels, random traded price); and touches that became the turn',
                         script='scripts/edge_plan/pivots_at_levels.py', prereg=None, claimSlug=FAMILY, ref='user ask 11:38 pivots at levels v2 signed', notes={}))
    assert lk is not None; print('look', lk, flush=True)
    B = OV.frame('NQ', 'calib'); S = sessions(B); LV = levels(S); h, l = B.high.to_numpy(float), B.low.to_numpy(float); sm = (B.clock.to_numpy() - 1) % 1440
    rng = np.random.default_rng(16); P, T = [], []
    for i, s in S.iterrows():
        if not s.usable or s.thin or not np.isfinite(s.adr):
            continue
        a, b, adr, lv = s.a, s.b, s.adr, LV[i]; hh, ll, mm = h[a:b], l[a:b], sm[a:b]; rth = (mm >= RTH0) & (mm < RTH1)
        piv = [(j, sd, p, 'ZIGZAG') for j, sd, p in zigzag(hh, ll, ZZ * adr)]
        if rth.sum() >= 300:
            r = np.flatnonzero(rth); piv += [(r[np.argmax(hh[r])], 1, hh[r].max(), 'CASH_HL'), (r[np.argmin(ll[r])], -1, ll[r].min(), 'CASH_HL')]
        for j, sd, p, kind in piv:
            part = 'RTH' if rth[j] else 'Globex'; pool = np.flatnonzero(rth == rth[j]); q = rng.choice(pool); rp = rng.uniform(ll[q], hh[q])
            for f in FAMS:
                if f.startswith('ON') and part != 'RTH':
                    continue
                d0 = near(p, lv, f, adr)
                if d0 != d0:
                    continue
                sg = {f's{x:+.2f}': (sd * (p - (lv[f] + x * adr)) / adr if f in lv else np.nan) for x in (0.0,) + SHIFTS}      # + = the pivot went PAST the level
                P.append(dict(td=s.td, kind=kind, part=part, side='HIGH' if sd > 0 else 'LOW', fam=f, real=d0 <= TOL, **sg,
                              fake=np.mean([near(p, lv, f, adr, x) <= TOL for x in SHIFTS]), rand=near(rp, lv, f, adr) <= TOL))
        zz = [(j, p) for j, sd, p, kind in piv if kind == 'ZIGZAG']
        for f in FAMS:
            if f == 'ROUND100' or f not in lv:
                continue
            for x in (0.0,) + SHIFTS:
                L0 = lv[f] + x * adr; hit = np.flatnonzero((hh >= L0) & (ll <= L0))
                if f.startswith('ON'):
                    hit = hit[rth[hit]]
                if not len(hit):
                    continue
                t = hit[0]; turned = any(t <= j <= t + AFTER and abs(p - L0) <= TOL * adr for j, p in zz)
                T.append(dict(td=s.td, fam=f, shift=x, part='RTH' if rth[t] else 'Globex', turned=turned))
    P = pd.DataFrame(P); T = pd.DataFrame(T); P.to_parquet(os.path.join(OUT, 'pivots.parquet')); T.to_parquet(os.path.join(OUT, 'touches.parquet'))
    show(P, T)


def show(P, T):
    with pd.option_context('display.width', 200, 'display.max_rows', 200):
        for kind in ('ZIGZAG', 'CASH_HL'):
            Z = P[P.kind == kind]; print(f'\n== {kind} pivots: share with the level within {TOL} ADR20 (real) vs fake levels moved +-0.1/0.2 ADR20 vs a random traded price ==')
            g = Z.groupby(['fam', 'part']).agg(n=('real', 'size'), real=('real', 'mean'), fake=('fake', 'mean'), rand=('rand', 'mean'))
            g['real/fake'] = g.real / g.fake; print((g.round(3)).to_string())
            Z = Z.assign(anyreal=Z.real); a = Z.groupby(['td', 'kind', 'part', 'side']).size()
        any_ = P.groupby(['kind', 'part', 'td', 'side']).agg(real=('real', 'max'), rand=('rand', 'max')).groupby(['kind', 'part']).mean()
        print('\n== ANY family at the pivot (max over families) vs ANY family at a random traded price ==\n', any_.round(3).to_string())
        Q = P[(P.kind == 'ZIGZAG') & P.fam.isin(['PD_H', 'PD_L', 'ON_H', 'ON_L', 'PW_H', 'PW_L', 'PM_H', 'PM_L'])]; bins = np.round(np.arange(-0.20, 0.2001, 0.04), 2)
        real = pd.cut(Q['s+0.00'], bins).value_counts(sort=False) / len(Q); fk = pd.concat([pd.cut(Q[f's{x:+.2f}'], bins) for x in SHIFTS]).value_counts(sort=False) / (len(Q) * len(SHIFTS))
        print('\n== WHERE turns sit around a level (zigzag, PD/ON/PW/PM): signed distance in ADR20, + = past the level; share real vs fake ==')
        print(pd.DataFrame({'real': real, 'fake': fk, 'ratio': real / fk}).round(4).to_string())
        r = T.assign(real=T['shift'] == 0).groupby(['fam', 'part', 'real']).turned.agg(['size', 'mean']).unstack('real')
        print(f'\n== REVERSE: first touch of the level, share that was the turn (pivot within {TOL} ADR20 in the next {AFTER} min): real (True) vs fake (False) ==\n', r.round(3).to_string())
    json.dump(dict(pivots=P.groupby(['kind', 'fam', 'part']).agg(n=('real', 'size'), real=('real', 'mean'), fake=('fake', 'mean'), rand=('rand', 'mean')).reset_index().to_dict('records'),
                   touches=T.groupby(['fam', 'part', 'shift']).turned.agg(['size', 'mean']).reset_index().to_dict('records')), open(os.path.join(OUT, 'summary.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
