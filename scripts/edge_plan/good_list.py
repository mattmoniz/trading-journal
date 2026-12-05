"""The good list, round 1: which of the library's setup IDEAS hold on the 15-year series (register row 310; FROZEN spec
docs/GOOD_LIST_PREREG_20261205.md; family / claim good_list_20261205). Raw-bar tests of the ideas (hr-057), NOT replays of the live detectors.
LEVEL CELLS: the first touch per session window of a level known before the window, FADED at the next bar's open, +-0.25 ADR20, 120 minutes
(opening_half_hour_vault.rides). Windows: cash 09:35-15:29 (_C), overnight 18:05-07:29 (_O). Levels: prior cash session value-area high / low
(VA_PD) and POC (POC_PD); prior week's value-area high / low (VA_PW), POC (POC_PW), high / low (EXT_PW); floor pivots (FLOOR) and Camarilla
(CAM) from the prior cash high / low / close; prior cash high / low overnight (EXT_PD_O); the 09:30-09:44 range from 09:45 (OR15_C). Value
areas come from the app's own computeProfile (scripts/lab/build_va4h.run_profiles, hr-021 / hr-022).
FLUSH CELLS (flushMechanics.js, the 50-point break as THETA x ADR20): trigger -> the next 30 bars are the balance -> the first close THETA x
ADR20 beyond it -> trade WITH that close at the next bar's open. FLUSH_RTH: trigger = the first close beyond the initial balance (from 10:30) or
beyond the overnight range (from 09:30). FLUSH_GLX: trigger = the first close from 15:59 outside the previous cash session's value area;
_CONT = the break agrees with the departure, _REV = it disagrees.
Stages: selftest | describe (outcome-free counts + parity, no look) | screen (2016-2025, 20 cells, two-sided, Benjamini-Hochberg 0.10) |
        shape (survivors only, the execution grid) | confirm (2011-02..2016-09-08, survivors only, ONE look, needs --user-go).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/good_list.py <stage>"""
import argparse
import gc
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, '..', 'lab')))
import level_touches as LT  # noqa: E402
from build_va4h import run_profiles  # noqa: E402

C, OV, Q = LT.C, LT.OV, LT.Q
DA = OV.DA
FAMILY = CLAIM = 'good_list_20261205'
PREREG = 'docs/GOOD_LIST_PREREG_20261205.md'
OUT = os.path.join(OV.ROOT, 'scratch', 'edge_plan', 'good_list')
K, HORIZON, NS, MIN_N, THETA, BAL, Q_SCREEN, MAX_FWD, AWAY = 0.25, 120, OV.NS, 300, 0.08, 30, 0.10, 4, 0.10
RTH0, RTH1, GLX0, IB_END, OR_END = 570, 960, 1080, 630, 585                        # start minutes, New York
C_FIRST, C_LAST, O_FIRST, O_LAST = 575, 929, 1085, 449
BOTH = ('VA_PD', 'POC_PD', 'VA_PW', 'POC_PW', 'EXT_PW', 'FLOOR', 'CAM')
LEVEL_CELLS = [f + s for f in BOTH for s in ('_C', '_O')] + ['EXT_PD_O', 'OR15_C']
FLUSH_CELLS = ['FLUSH_RTH', 'FLUSH_GLX_CONT', 'FLUSH_GLX_REV']
CELLS = LEVEL_CELLS + ['POC_PW_O_SHORT'] + FLUSH_CELLS                             # 20 counted tests
SHAPE_K, SHAPE_H, SHAPE_GAIN = (0.10, 0.25, 0.40), (60, 120, 240), 1.5


# ---------------------------------------------------------------- sessions, profiles and levels (no outcome)
def sessions(B):
    sm = (B.clock.to_numpy() - 1) % 1440; td = B.trade_date.to_numpy(); kk = B.contract.to_numpy(); thin = B.thin.to_numpy(bool)
    cuts = np.flatnonzero(np.r_[True, td[1:] != td[:-1], True]); S = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        m = sm[a:b]; r = np.flatnonzero((m >= RTH0) & (m < RTH1)) + a; on = np.flatnonzero((m >= GLX0) | (m < RTH0)) + a
        S.append(dict(a=int(a), b=int(b), td=td[a], k=kk[a], r=r, on=on, ok=bool(len(r) >= 60 and (kk[a:b] == kk[a]).all()), thin=bool(thin[a])))
    return sm, S


def week_of(S):
    return pd.DatetimeIndex([s['td'] for s in S]).to_period('W-SUN').start_time.to_numpy()   # the Monday of each trade date's week


def profiles(B, S):
    """Value area / POC of every cash session ('D|i') and of every Monday-Friday week of cash bars ('W|monday'), by the app's computeProfile."""
    h, l, v = (B[x].to_numpy(float) for x in ('high', 'low', 'volume')); wk = week_of(S); weeks = {}
    for i, s in enumerate(S):
        if s['ok']:
            weeks.setdefault(wk[i], []).append(i)
    fr = lambda ix: pd.DataFrame({'high': h[ix], 'low': l[ix], 'volume': v[ix]})    # noqa: E731
    groups = [(f'D|{i}', fr(s['r'])) for i, s in enumerate(S) if s['ok']] + [(f'W|{w}', fr(np.concatenate([S[i]['r'] for i in ii]))) for w, ii in weeks.items()]
    P = run_profiles(iter(groups)); W = {}
    for w, ii in weeks.items():
        ix = np.concatenate([S[i]['r'] for i in ii]); p = P.get(f'W|{w}', {})
        W[w] = dict(n=len(ii), ks={S[i]['k'] for i in ii}, hi=float(h[ix].max()), lo=float(l[ix].min()), poc=p.get('poc'), vah=p.get('vah'), val=p.get('val'))
    return P, W, wk


def tick(x):
    return round(x * 4) / 4


def levels_for(i, S, P, W, wk, h, l, c):
    """Every level of session i known before 18:00 of its own session: (name, family, price)."""
    s = S[i]; out = []
    if i > 0 and S[i - 1]['ok'] and S[i - 1]['k'] == s['k']:
        r = S[i - 1]['r']; H, L, Cl = float(h[r].max()), float(l[r].min()), float(c[r[-1]]); p = P.get(f'D|{i - 1}', {})
        out += [('PDH', 'EXT_PD', H), ('PDL', 'EXT_PD', L)]
        if p.get('poc') is not None:
            out += [('PD_VAH', 'VA_PD', p['vah']), ('PD_VAL', 'VA_PD', p['val']), ('PD_POC', 'POC_PD', p['poc'])]
        pv = (H + L + Cl) / 3; rg = H - L; cr = rg * 1.1
        out += [('FLOOR_PIVOT', 'FLOOR', tick(pv)), ('FLOOR_R1', 'FLOOR', tick(2 * pv - L)), ('FLOOR_R2', 'FLOOR', tick(pv + rg)), ('FLOOR_R3', 'FLOOR', tick(H + 2 * (pv - L))),
                ('FLOOR_S1', 'FLOOR', tick(2 * pv - H)), ('FLOOR_S2', 'FLOOR', tick(pv - rg)), ('FLOOR_S3', 'FLOOR', tick(L - 2 * (H - pv)))]
        out += [(f'CAM_{a}{n}', 'CAM', tick(Cl + sg * cr / dv)) for a, sg in (('R', 1), ('S', -1)) for n, dv in ((1, 12), (2, 6), (3, 4), (4, 2))]
    w = W.get(wk[i] - np.timedelta64(7, 'D'))
    if w and w['n'] >= 2 and w['ks'] == {s['k']}:
        out += [('PW_HIGH', 'EXT_PW', w['hi']), ('PW_LOW', 'EXT_PW', w['lo'])]
        if w['poc'] is not None:
            out += [('PW_VAH', 'VA_PW', w['vah']), ('PW_VAL', 'VA_PW', w['val']), ('PW_POC', 'POC_PW', w['poc'])]
    return out


def touches(L, lo2, hi2, pc, cl, elig, early, away, start=0):
    """Fresh touches of L in one window, in order: (bar, the fade's side, is-first). A touch is any bar whose range (with the gap from the prior
    close) holds L. The window's first touch is fresh; a later one is fresh after a close at least `away` from L since the previous touch. An
    event needs an eligible bar, a prior close off the level and HORIZON bars since the level's previous event. A touch in the window's early
    minutes is never an event (row 308's rule) but a later fresh touch is."""
    inb = (lo2 <= L) & (L <= hi2); inb[:start] = False; t = np.flatnonzero(inb)
    if not len(t):
        return []
    cf = np.cumsum((np.abs(cl - L) >= away) & ~inb); out = []; last = -10**9
    for n, j in enumerate(t):
        if n and cf[j] - cf[t[n - 1]] <= 0:
            continue
        if elig[j] and pc[j] != L and j - last >= HORIZON and not (early is not None and early[j]):
            out.append((int(j), -1 if pc[j] < L else 1, n == 0)); last = j
    return out


def level_events(B, keep_pd_cash=False):
    """One row per (session, window, level) first touch: the touch bar, the FADE's side, the level and its cell."""
    sm, S = sessions(B); P, W, wk = profiles(B, S); ns = B.ns.to_numpy(); kk = B.contract.to_numpy()
    o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); rows = []
    for i, s in enumerate(S):
        A = adr.get(s['td'], np.nan); r, on = s['r'], s['on']
        if not (s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and len(r) and r[0] > s['a']):
            continue
        lv = levels_for(i, S, P, W, wk, h, l, c); mr = sm[r]; pc = np.r_[c[r[0] - 1], c[r[:-1]]]; lo2, hi2 = np.fmin(l[r], pc), np.fmax(h[r], pc)
        el = (mr >= C_FIRST) & (mr <= C_LAST); ea = mr < C_FIRST
        for name, fam, L in lv:
            if fam == 'EXT_PD' and not keep_pd_cash:
                continue
            for t in touches(L, lo2, hi2, pc, c[r], el, ea, AWAY * A):
                rows.append((ns[r[t[0]]], s['td'], s['k'], A, t[1], name, fam, int(mr[t[0]]), 'C', L, np.nan, np.nan, t[2]))
        orb = r[mr < OR_END]
        if len(orb) >= 13:
            for name, L in (('OR15H', h[orb].max()), ('OR15L', l[orb].min())):
                for t in touches(L, lo2, hi2, pc, c[r], (mr >= OR_END) & (mr <= C_LAST), None, AWAY * A, start=len(orb)):
                    rows.append((ns[r[t[0]]], s['td'], s['k'], A, t[1], name, 'OR15', int(mr[t[0]]), 'C', L, np.nan, np.nan, t[2]))
        if len(on) >= 60:
            mo = sm[on]; p0 = c[on[0] - 1] if (on[0] > 0 and kk[on[0] - 1] == s['k']) else o[on[0]]; pc = np.r_[p0, c[on[:-1]]]; lo2, hi2 = np.fmin(l[on], pc), np.fmax(h[on], pc)
            el = (mo >= O_FIRST) | (mo <= O_LAST); ea = (mo >= GLX0) & (mo < O_FIRST)
            for name, fam, L in lv:
                for t in touches(L, lo2, hi2, pc, c[on], el, ea, AWAY * A):
                    rows.append((ns[on[t[0]]], s['td'], s['k'], A, t[1], name, fam, int(mo[t[0]]), 'O', L, np.nan, np.nan, t[2]))
    E = pd.DataFrame(rows, columns=['ns', 'trade_date', 'contract', 'adr', 's', 'level', 'fam', 'minute', 'sess', 'L', 'bh', 'bl', 'first'])
    E['trade_date'] = pd.to_datetime(E.trade_date); E['cell'] = E.fam + '_' + E.sess
    return E.sort_values('ns').reset_index(drop=True)


# ---------------------------------------------------------------- flush events (no outcome)
def resolution(cl, hi, lo, th):
    """flushMechanics.computeBalanceAndResolution on the bars strictly after the trigger, the 50 points as `th`."""
    if len(cl) <= BAL:
        return None
    bh, bl = hi[:BAL].max(), lo[:BAL].min(); up, dn = np.flatnonzero(cl[BAL:] > bh + th), np.flatnonzero(cl[BAL:] < bl - th)
    if not len(up) and not len(dn):
        return None
    u, d = (up[0] if len(up) else 10**9), (dn[0] if len(dn) else 10**9)
    return (BAL + int(min(u, d)), 1 if u < d else -1, float(bh), float(bl))


def flush_events(B):
    sm, S = sessions(B); P, _, _ = profiles(B, S); ns = B.ns.to_numpy(); h, l, c = (B[x].to_numpy(float) for x in ('high', 'low', 'close'))
    adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); rows = []
    for i, s in enumerate(S):
        A = adr.get(s['td'], np.nan); r, on = s['r'], s['on']
        if s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and len(r) >= 40:   # ---- RTH: one event a day
            mr = sm[r]; ib = r[mr < IB_END]; ti = to = None
            if len(ib) >= 30:
                j = np.flatnonzero((mr >= IB_END) & ((c[r] > h[ib].max()) | (c[r] < l[ib].min()))); ti = int(j[0]) if len(j) else None
            if len(on) >= 60:
                j = np.flatnonzero((c[r] > h[on].max()) | (c[r] < l[on].min())); to = int(j[0]) if len(j) else None
            if ti is not None or to is not None:
                t = ti if (to is None or (ti is not None and ti <= to)) else to; src = 'IB' if t == ti and (to is None or ti <= to) else 'ON'; rest = r[t + 1:]
                res = resolution(c[rest], h[rest], l[rest], THETA * A)
                if res and sm[rest[res[0]]] <= C_LAST:
                    rows.append((ns[rest[res[0]]], s['td'], s['k'], A, res[1], src, 'FLUSH', int(sm[rest[res[0]]]), 'C', np.nan, res[2], res[3], 'FLUSH_RTH'))
        # ---- Globex: the evening that starts at 15:59 of session i - 1 and ends at 09:29 of session i; value area of session i - 2
        if i >= 2 and all(S[j]['ok'] for j in (i - 2, i - 1)) and S[i - 2]['k'] == S[i - 1]['k'] == s['k'] and not s['thin'] and len(on) >= 60:
            p = P.get(f'D|{i - 2}', {}); A1 = adr.get(S[i - 1]['td'], np.nan)
            if p.get('poc') is not None and np.isfinite(A1) and A1 > 0:
                pa, pb = S[i - 1]['a'], S[i - 1]['b']; tail = np.arange(pa, pb)[sm[pa:pb] >= 959]; seq = np.r_[tail[tail > S[i - 1]['r'][-1] - 1], on]
                j = np.flatnonzero((c[seq] < p['val']) | (c[seq] > p['vah']))
                if len(j):
                    dep = -1 if c[seq[j[0]]] < p['val'] else 1; rest = seq[j[0] + 1:]; res = resolution(c[rest], h[rest], l[rest], THETA * A1)
                    if res:
                        e = rest[res[0]]; rows.append((ns[e], s['td'], s['k'], A1, res[1], 'DEP_UP' if dep == 1 else 'DEP_DOWN', 'FLUSH', int(sm[e]), 'O', np.nan, res[2], res[3],
                                                       'FLUSH_GLX_CONT' if res[1] == dep else 'FLUSH_GLX_REV'))
    E = pd.DataFrame(rows, columns=['ns', 'trade_date', 'contract', 'adr', 's', 'level', 'fam', 'minute', 'sess', 'L', 'bh', 'bl', 'cell'])
    E['trade_date'] = pd.to_datetime(E.trade_date)
    return E.sort_values('ns').reset_index(drop=True)


def events(B):
    E = pd.concat([level_events(B), flush_events(B).assign(first=True)], ignore_index=True).sort_values('ns').reset_index(drop=True); E['first'] = E['first'].astype(bool)
    return E


# ---------------------------------------------------------------- rides and statistics
def limit_rides(B, E, k=K, horizon=HORIZON):
    """DESCRIPTIVE second form for level rows: a resting limit AT the level (filled at the level, or at the bar's open if it opened through it),
    +-k ADR20 from the fill; a stop reached inside the touch bar counts against the trade, a target inside the touch bar is never credited."""
    ns = B.ns.to_numpy(); i = np.searchsorted(ns, E.ns.to_numpy()); o, h, l = (B[x].to_numpy(float) for x in ('open', 'high', 'low'))
    s = E.s.to_numpy(); L = E.L.to_numpy(float); A = E.adr.to_numpy(float)
    f = np.where(s == -1, np.maximum(L, o[i]), np.minimum(L, o[i])); hit = np.where(s == -1, h[i] >= f + k * A, l[i] <= f - k * A)
    a, pnl_s, _ = DA.first_passage(B, E.ns.to_numpy() + NS, f, A, horizon=horizon, k=k); gs = pnl_s + Q.COST
    Z = E.assign(entry=f, ride=np.where(hit, -1.0, np.where(np.isfinite(pnl_s), -s * a, np.nan)), gross=np.where(hit, -k * A, np.where(s == -1, gs, -gs)))
    return Z[Z.ride.notna()].reset_index(drop=True)


def bh(ps):
    """Benjamini-Hochberg adjusted p-values (q), in the input order."""
    p = np.asarray(ps, float); n = len(p); o = np.argsort(p); q = np.minimum.accumulate((p[o] * n / np.arange(1, n + 1))[::-1])[::-1]; out = np.empty(n); out[o] = np.minimum(q, 1.0)
    return out.tolist()


def cell_rows(Z, cn):
    return Z[(Z.cell == 'POC_PW_O') & (Z.s == -1)] if cn == 'POC_PW_O_SHORT' else Z[Z.cell == cn]


def evaluate(stage, first=None):
    X, L, late = {}, {}, {}
    for root in ('NQ', 'ES'):
        B = OV.frame(root, stage); E = events(B); E = E[E.trade_date >= pd.Timestamp(first)].reset_index(drop=True) if first else E
        X[root] = OV.rides(B, E, 0, K, HORIZON); L[root] = limit_rides(B, E[E.fam != 'FLUSH'].reset_index(drop=True))
        if root == 'NQ':
            for d in (1, 2):
                Zl = OV.rides(B, E, d, K, HORIZON); late[d] = {cn: float(cell_rows(Zl, cn).ride.mean()) for cn in CELLS}
        del B; gc.collect()
    return X, L, late


def show(n, r, extra=''):
    way = ('with the break' if r['direction'] > 0 else 'against the break') if n.startswith('FLUSH') else ('fade' if r['direction'] > 0 else 'break')
    print(f"{n}: n {r['n']} on {r['days']} days, targets minus stops {r['effect']:+.4f} [90% {r['ci90'][0]:+.4f}, {r['ci90'][1]:+.4f}], p {r['p']:.4f}{extra}, target / stop / neither {r['barriers']}, MDE {r['mde']:.3f}")
    print(f"   halves {r['halves'][0][1]:+.4f} ({r['halves'][0][0]}) / {r['halves'][1][1]:+.4f} ({r['halves'][1][0]}); ES {r['es'][1]:+.4f} ({r['es'][0]}); dollars in its direction ({way}) {r['usd']:+.2f}; "
          f"placebo {r['placebo']:.4f}; without 5 best days {r['without_5_best_days'][1]:+.4f}; late " + ', '.join(f'{d}m {v:+.4f}' for d, v in r['late'].items())
          + (f"; limit at the level {r['limit'][1]:+.4f} (n {r['limit'][0]}, p {r['limit'][2]:.4f})" if r.get('limit') else ''))
    print(f"   longs {r['by_side']['long'][1]:+.4f} ({r['by_side']['long'][0]}) / shorts {r['by_side']['short'][1]:+.4f} ({r['by_side']['short'][0]}); by level " + ', '.join(f"{k} {v[1]:+.4f} ({v[0]})" for k, v in r['by_level'].items()))
    print('   by year: ' + ', '.join(f"{y} {v[1]:+.3f} ({v[0]})" for y, v in r['by_year'].items()), flush=True)


def look_once(stage, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{stage}.txt')
    if not os.path.exists(mk):
        a, b = OV.WINDOWS['vault' if stage == 'vault' else 'calib']
        lk = dict(family=FAMILY, dataWindow=('VAULT ' if stage == 'vault' else '') + f'{a}..{b} NQ+ES 1-min bars (full-history stitched series)', kind='EXPLORE', tests=tests, label=label,
                  script='scripts/edge_plan/good_list.py', prereg=PREREG, claimSlug=CLAIM, ref=f'good_list_20261205_{stage}1', notes=notes)
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=OV.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']) + '\n')
    print('look', open(mk).read().strip(), flush=True)


# ---------------------------------------------------------------- stages
def describe():
    """Outcome-free: event counts per cell, parity of the touch detector with row 308's (recounted) detector, the flush trigger mix."""
    for root in ('NQ', 'ES'):
        B = OV.frame(root, 'calib'); E = events(B); has = pd.Series(B.ns.to_numpy()).isin(E.ns.to_numpy() + NS).to_numpy().sum()
        print(f"{root} 2016-09..2025-05: {B.trade_date.nunique()} sessions; {len(E)} events, {int(has)} bars exist one minute after an event's bar (counted once per bar)")
        for cn in CELLS:
            z = cell_rows(E, cn); print(f"   {cn:16s} n {len(z):6d} (first touches {int(z['first'].sum())}) on {z.trade_date.nunique():5d} days; long-side {int((z.s == 1).sum())}, short-side {int((z.s == -1).sum())}; " + ', '.join(f'{k} {v}' for k, v in z.level.value_counts().sort_index().items()))
        if root == 'NQ':
            mine = level_events(B, keep_pd_cash=True); mine = mine[(mine.cell == 'EXT_PD_C') & mine['first']][['ns', 's', 'level']].sort_values(['ns', 'level']).reset_index(drop=True)
            ref = LT.level_events(B); ref = ref[ref.fam == 'PD'][['ns', 's', 'level']].sort_values(['ns', 'level']).reset_index(drop=True)
            print(f"   PARITY with row 308's detector on prior-day high / low, cash: mine {len(mine)}, row 308 {len(ref)}, identical {bool(len(mine) == len(ref) and (mine.ns.to_numpy() == ref.ns.to_numpy()).all() and (mine.s.to_numpy() == ref.s.to_numpy()).all())}")
            f = E[E.fam == 'FLUSH']; print('   flush resolution minute (median, start minute ET) by cell: ' + ', '.join(f'{k} {int(v)}' for k, v in f.groupby('cell').minute.median().items()))
        del B; gc.collect()


def screen():
    look_once('calib', len(CELLS), 'Row 310 screen (the good list, round 1): value-area / POC / prior-week / pivot / opening-range level touches in the cash and overnight windows faded at the next bar open, and the flush balance breaks, 2016-2025 NQ: 20 cells two-sided, Benjamini-Hochberg 0.10',
              {'cells': CELLS, 'k': K, 'horizon': HORIZON, 'theta': THETA, 'balance_bars': BAL})
    X, Lm, late = evaluate('calib'); Z, Zy = X['NQ'], X['ES']; res = {}
    for cn in CELLS:
        r = LT.cstat(cell_rows(Z, cn), cell_rows(Zy, cn), 'calib', late={d: late[d].get(cn, float('nan')) for d in late}); zl = cell_rows(Lm['NQ'], cn)
        if not cn.startswith('FLUSH') and len(zl):
            r['limit'] = [int(len(zl)), float(zl.ride.mean()), float(C.p_two(zl.ride, zl.trade_date)[0])]
        res[cn] = r
    ok = []
    for cn, qv in zip(CELLS, bh([res[cn]['p'] for cn in CELLS])):
        r = res[cn]; r['q_bh'] = qv; d = r['direction']
        r['qualifies'] = bool(qv < Q_SCREEN and abs(r['effect']) >= C.FLOOR and r['n'] >= MIN_N and d * r['halves'][0][1] > 0 and d * r['halves'][1][1] > 0 and d * r['es'][1] > 0)
        ok += [cn] if r['qualifies'] else []
    fwd = sorted(ok, key=lambda cn: res[cn]['p'])[:MAX_FWD]
    for cn in CELLS:
        r = res[cn]; r['survives'] = cn in fwd; show(cn, r, f" (BH q {r['q_bh']:.4f})"); print(f"   -> {'SURVIVES the screen' if r['survives'] else ('qualifies, beyond the cap of ' + str(MAX_FWD) if r['qualifies'] else 'does not survive')}")
    ql = bh([res[cn]['limit'][2] for cn in LEVEL_CELLS if res[cn].get('limit')]); leads = [cn for cn, qv in zip([cn for cn in LEVEL_CELLS if res[cn].get('limit')], ql) if qv < Q_SCREEN and abs(res[cn]['limit'][1]) >= C.FLOOR and not res[cn]['survives']]
    surv = {cn: res[cn]['direction'] for cn in fwd}
    print('SURVIVORS: ' + (json.dumps(surv) if surv else 'no cell') + '; limit-at-the-level LEADS (descriptive, not forwarded): ' + (', '.join(leads) if leads else 'none'))
    Z.to_parquet(os.path.join(OUT, 'calib_NQ.parquet')); Zy.to_parquet(os.path.join(OUT, 'calib_ES.parquet')); Lm['NQ'].to_parquet(os.path.join(OUT, 'calib_NQ_limit.parquet'))
    json.dump({'cells': res, 'survivors': surv, 'limit_leads': leads}, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=str)


# ---------------------------------------------------------------- shape (execution grid) and the 2011-2016 look
OVN = [f + '_O' for f in BOTH] + ['EXT_PD_O']


def pick(Z, cn):
    """Rows of a cell or of an Amendment A1 pool, with `s` turned into the TRADE's side in the direction under test (d)."""
    if cn == 'OVN_ALL':
        return Z[Z.cell.isin(OVN)]
    if cn == 'OVN_DOWN':
        return Z[Z.cell.isin(OVN) & (Z.s == 1)]                                   # the fade would buy: price fell to the level
    return cell_rows(Z, cn)


def form_stat(Z, d, stage):
    if not len(Z):
        return dict(n=0)
    h = pd.Timestamp(OV.HALVES_AT[stage]); a, b = Z[Z.trade_date <= h], Z[Z.trade_date > h]
    return dict(n=int(len(Z)), ride=float(d * Z.ride.mean()), usd=C.usd(Z, d), usd_halves=[C.usd(a, d), C.usd(b, d)], ride_halves=[float(d * a.ride.mean()), float(d * b.ride.mean())],
                decided=float((Z.ride != 0).mean()))


def grid(B, E, d, stage, level_cell):
    out = {}
    for k in SHAPE_K:
        for hz in SHAPE_H:
            out[f'open|{k}|{hz}'] = form_stat(OV.rides(B, E, 0, k, hz), d, stage)
            if level_cell:
                out[f'limit|{k}|{hz}'] = form_stat(limit_rides(B, E, k, hz), d, stage)
    return out


def best_form(G, open_only=False):
    c = {f: v for f, v in G.items() if v.get('n') and min(v['usd_halves']) > 0 and not (open_only and f.startswith('limit'))}
    return max(c, key=lambda f: c[f]['usd']) if c else None


def shape():
    S = json.load(open(os.path.join(OUT, 'screen.json'))); surv = S['survivors']; extra = {'OVN_ALL': -1, 'OVN_DOWN': -1, 'FLUSH_GLX_CONT': 1}
    look_once('shape', 18 * len(surv) + 9 * 3, f'Row 310 shape: the execution grid (stop / target 0.10-0.40 ADR20 x 60-240 min x next-open / limit) on the screen years for the survivor(s) {sorted(surv)} (registered) and, Amendment A1, for the pooled overnight touches (all, and price falling to the level) and the Globex flush continuation',
              {'survivors': surv, 'a1_extra': extra, 'post_screen': True})
    B = OV.frame('NQ', 'calib'); E = events(B); res = {}
    for cn, d in {**{k: int(v) for k, v in surv.items()}, **extra}.items():
        Ec = pick(E, cn).reset_index(drop=True); lvl = not cn.startswith('FLUSH'); G = grid(B, Ec, d, 'calib', lvl); std = G[f'open|{K}|{HORIZON}']; bo, ba = best_form(G, open_only=True), best_form(G)
        added = ba if (cn in surv and ba and ba != f'open|{K}|{HORIZON}' and G[ba]['usd'] >= SHAPE_GAIN * max(std['usd'], 0.0) and std['usd'] > 0) else None
        res[cn] = dict(direction=d, grid=G, standard=f'open|{K}|{HORIZON}', best_open=bo, best_any=ba, added=added)
        print(f"{cn} ({'with the break' if (d > 0) == cn.startswith('FLUSH') or (d < 0 and not cn.startswith('FLUSH')) else 'fade'}), n {std['n']}: standard ride {std['ride']:+.4f}, dollars {std['usd']:+.2f} (halves {std['usd_halves'][0]:+.2f} / {std['usd_halves'][1]:+.2f}), rides that reach a barrier {std['decided']:.2f}")
        for f, v in G.items():
            print(f"   {f:16s} ride {v['ride']:+.4f} (halves {v['ride_halves'][0]:+.4f} / {v['ride_halves'][1]:+.4f}), dollars {v['usd']:+7.2f} (halves {v['usd_halves'][0]:+7.2f} / {v['usd_halves'][1]:+7.2f}), reach a barrier {v['decided']:.2f}")
        print(f"   best next-open form {bo}; best form of any entry {ba}; added form under section 4: {added}", flush=True)
    json.dump(res, open(os.path.join(OUT, 'shape.json'), 'w'), indent=1, default=str)


FORWARD = [('T1', 'EXT_PD_O', -1, 0.25, 120), ('T2', 'EXT_PD_O', -1, 0.10, 60), ('T3', 'FLUSH_GLX_CONT', 1, 0.10, 60)]   # Amendment A2


def forward_stats(stage, first=None):
    R = {}
    for root in ('NQ', 'ES'):
        B = OV.frame(root, stage); E = events(B); E = E[E.trade_date >= pd.Timestamp(first)].reset_index(drop=True) if first else E
        for t, cn, d, k, hz in FORWARD:
            Ec = pick(E, cn).reset_index(drop=True); R[(t, root)] = OV.rides(B, Ec, 0, k, hz)
            if root == 'NQ':
                R[(t, 'late')] = {m: float(OV.rides(B, Ec, m, k, hz).ride.mean()) for m in (1, 2)}
        del B; gc.collect()
    return {t: LT.cstat(R[(t, 'NQ')], R[(t, 'ES')], stage, d=d, late=R[(t, 'late')]) for t, cn, d, k, hz in FORWARD}, R


def judge(res):
    for (t, cn, d, k, hz), a in zip(FORWARD, C.holm([res[t]['p'] for t, *_ in FORWARD])):
        r = res[t]; r['p_holm'] = a; r['form'] = f'{cn} {"break side" if cn != "FLUSH_GLX_CONT" else "with the break"}, {k} x ADR20 / {hz} min'
        r['checks'] = dict(p=bool(a < C.A_CONFIRM), floor=bool(d * r['effect'] >= C.FLOOR), halves=bool(d * r['halves'][0][1] > 0 and d * r['halves'][1][1] > 0), es=bool(d * r['es'][1] > 0), usd=bool(r['usd'] > 0), placebo=bool(r['placebo'] < 0.05))
        r['verdict'] = 'CONFIRMED' if all(r['checks'].values()) else ('NOT SUPPORTED' if d * r['effect'] <= 0 else 'SAME DIRECTION, UNDER THE BAR')
        print(f"--- {t}: {r['form']}"); show(cn, r, f" (one-sided, Holm {a:.4f})"); print(f"   BAR {r['checks']} -> {r['verdict']}", flush=True)
    return res


def check():
    """cv-111: the confirm code end to end on the screen years (already read), a separate command before the look."""
    res, _ = forward_stats('calib'); judge(res); got = [abs(res[t]['effect']) for t, *_ in FORWARD]; ok = bool(np.allclose(got, [0.0526, 0.0712, 0.0840], atol=6e-5))
    print(f"CHECK screen-year rides {[round(x, 4) for x in got]} against the shape stage's 0.0526 / 0.0712 / 0.0840: {'PASS' if ok else 'FAIL'}"); sys.exit(0 if ok else 1)


def confirm(user_go):
    rp = os.path.join(OUT, 'confirm.json')
    if os.path.exists(rp):
        sys.exit('2011-2016 was already opened for this family (' + rp + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    look_once('vault', len(FORWARD), 'Row 310 confirm (Amendments A1 / A2): the prior-day high / low overnight break at 0.25 / 120 and 0.10 / 60, and the Globex flush continuation at 0.10 / 60, on 2011-02..2016-09-08, one-sided, Holm 0.05',
              {'user_go': user_go, 'vault': True, 'forward': [list(x) for x in FORWARD]})
    res, R = forward_stats('vault', C.VAULT_FROM)
    for t, *_ in FORWARD:
        R[(t, 'NQ')].to_parquet(os.path.join(OUT, f'vault_NQ_{t}.parquet')); R[(t, 'ES')].to_parquet(os.path.join(OUT, f'vault_ES_{t}.parquet'))
    json.dump({'tests': judge(res), 'user_go': user_go}, open(rp, 'w'), indent=1, default=str)


def selftest():
    good = []
    B = LT.synth(140, 11); E = events(B); sm = (B.clock.to_numpy() - 1) % 1440; idx = np.searchsorted(B.ns.to_numpy(), E.ns.to_numpy()); c, h, l = (B[x].to_numpy(float) for x in ('close', 'high', 'low'))
    lv = E[E.fam != 'FLUSH']; i = idx[(E.fam != 'FLUSH').to_numpy()]; pc = c[i - 1]
    t1 = bool(len(lv) > 500 and ((np.fmin(l[i], pc) <= lv.L.to_numpy()) & (lv.L.to_numpy() <= np.fmax(h[i], pc))).all() and (np.where(pc < lv.L.to_numpy(), -1, 1) == lv.s.to_numpy()).all())
    mc = sm[i]; cw = (lv.sess == 'C').to_numpy(); t1 &= bool(((mc[cw] >= C_FIRST) & (mc[cw] <= C_LAST)).all() and ((mc[~cw] >= O_FIRST) | (mc[~cw] <= O_LAST)).all() and not lv.duplicated(['trade_date', 'sess', 'level', 'ns']).any() and not lv[lv['first']].duplicated(['trade_date', 'sess', 'level']).any()
               and (lv.sort_values('ns').groupby(['trade_date', 'sess', 'level']).ns.diff().dropna() >= HORIZON * NS).all())
    good.append(t1); print(f'S1 level touches on synthetic bars ({len(lv)}): the bar reaches the level, the side is the approach side, inside its window, one first touch per level per window, later ones 120 minutes apart: {"PASS" if t1 else "FAIL"}')
    f = E[E.fam == 'FLUSH']; j = idx[(E.fam == 'FLUSH').to_numpy()]; th = THETA * f.adr.to_numpy(); t2 = bool(len(f) > 20 and (np.where(f.s.to_numpy() == 1, c[j] > f.bh.to_numpy() + th, c[j] < f.bl.to_numpy() - th)).all() and (f.bh > f.bl).all())
    hi = np.r_[np.full(30, 10.0), 10.5, 12.0]; lo = hi - 1.0; cl = np.r_[np.full(30, 9.5), 10.4, 11.6]; t2 &= resolution(cl, hi, lo, 1.0) == (31, 1, 10.0, 9.0) and resolution(cl[:31], hi[:31], lo[:31], 1.0) is None
    t2 &= not f.duplicated(['trade_date', 'sess']).any()
    good.append(t2); print(f'S2 flush events on synthetic bars ({len(f)}): the break bar closes THETA x ADR20 beyond a 30-bar balance, hand case equal, one per session: {"PASS" if t2 else "FAIL"}')
    q = bh([0.01, 0.04, 0.03, 0.20]); t3 = bool(np.allclose(q, [0.04, 0.0533333, 0.0533333, 0.20], atol=1e-6))
    good.append(t3); print(f'S3 Benjamini-Hochberg on a known case: {"PASS" if t3 else "FAIL"}')
    Bh = pd.DataFrame({'ns': np.arange(1, 7) * NS, 'open': [100.0, 100, 101, 100, 99, 98], 'high': [100.5, 101.2, 101.4, 100.2, 99.5, 98.5], 'low': [99.5, 99.8, 100.0, 98.9, 97.8, 97.5], 'close': [100.0, 101.0, 100.2, 99.0, 98.0, 98.0], 'contract': 'X'})
    Eh = pd.DataFrame({'ns': [2 * NS, 2 * NS], 's': [-1, -1], 'L': [101.0, 101.0], 'adr': [8.0, 0.4], 'trade_date': pd.Timestamp('2020-01-02'), 'fam': 'X'})
    Zh = limit_rides(Bh, Eh, k=0.25, horizon=4); t4 = bool(len(Zh) == 2 and Zh.ride.iloc[0] == 1 and Zh.entry.iloc[0] == 101.0 and Zh.ride.iloc[1] == -1)
    good.append(t4); print(f'S4 limit at the level, hand case (short from 101: target 99 reached -> +1; a 0.1-point stop reached inside the touch bar -> -1): {"PASS" if t4 else "FAIL"}')
    Bn = LT.synth(400, 23); Zn = OV.rides(Bn, events(Bn), 0, K, HORIZON); ps = [C.p_two(cell_rows(Zn, cn).ride, cell_rows(Zn, cn).trade_date)[0] for cn in CELLS if len(cell_rows(Zn, cn)) >= 30]; t5 = bool(min(bh(ps)) >= Q_SCREEN)
    good.append(t5); print(f'S5 random walk, {len(ps)} cells with events: no cell passes the screen (smallest BH q {min(bh(ps)):.3f}): {"PASS" if t5 else "FAIL"}')
    print('SELFTEST ' + ('PASS' if all(good) else 'FAIL') + f' ({sum(good)}/{len(good)})'); sys.exit(0 if all(good) else 1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'describe', 'screen', 'shape', 'check', 'confirm']); ap.add_argument('--user-go', default=''); a = ap.parse_args()
    {'selftest': selftest, 'describe': describe, 'screen': screen, 'shape': shape, 'check': check, 'confirm': lambda: confirm(a.user_go)}[a.stage]()
