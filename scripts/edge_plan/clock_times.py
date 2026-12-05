"""The strong-open recipe at other clock times (register row 307; FROZEN spec docs/STRONG_OPEN_NEXT_TESTS_PREREG_20261205.md section 4;
family / claim clock_times_20261205). Recipe, identical at every clock: travel = log(sum of one-minute rises / sum of falls) over the 29
one-minute bars that follow a clock event (local exchange time), its percentile among the prior 60 sessions at the same clock, top or
bottom fifth = event, enter at the open of the bar that starts 29 minutes after the clock event on the reading's side, +-0.25 ADR20,
120 minutes. Scoring = opening_half_hour_vault.rides (hr-022); bars carry their START time (cv-118): the reading ends with the bar before
the entry bar.
Stages:
  selftest   synthetic only.
  describe   2016-2025, outcome-free: sessions, events, bar coverage, overlap with the 09:59 events. No look.
  screen     2016-2025 NQ (+ES): 4 two-sided tests, Holm 0.10; logs the look first.
  confirm    2011-02..2016-09-08, survivors only, ONE look, one-sided in the found direction, Holm 0.05; needs --user-go.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/clock_times.py <stage>"""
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
import opening_half_hour_vault as OV  # noqa: E402

Q, OH = OV.Q, OV.OH
FAMILY = CLAIM = 'clock_times_20261205'
PREREG = 'docs/STRONG_OPEN_NEXT_TESTS_PREREG_20261205.md'
OUT = os.path.join(OV.ROOT, 'scratch', 'edge_plan', 'clock_times')
CLOCKS = {'EU_OPEN': ('Europe/Berlin', 9 * 60), 'PRE_OPEN': ('America/New_York', 8 * 60 + 30),
          'LAST_HOUR': ('America/New_York', 15 * 60), 'ASIA_OPEN': ('Asia/Tokyo', 9 * 60)}
N_BARS, MIN_BARS, K, HORIZON, NS = 29, 20, 0.25, 120, OV.NS
ADR_NOW, FLOOR, A_SCREEN, A_CONFIRM, VAULT_FROM = 910.4, 0.05, 0.10, 0.05, '2011-02-01'
LATE = (1, 2, 5)


# ---------------------------------------------------------------- the reading (no outcome)
def clock_table(B, tz, ev_min):
    """One row per session: travel over the bars whose local START minute is in [ev_min, ev_min + 29), the decision bar's ns (the bar
    that starts at ev_min + 28), ADR20, the percentile among the prior 60 sessions at this clock, the side and the fifth."""
    ns = B.ns.to_numpy(); ts = pd.to_datetime(ns, utc=True).tz_convert(tz); lm = np.asarray(ts.hour * 60 + ts.minute, dtype=np.int64)
    c, td, kk = B.close.to_numpy(float), B.trade_date.to_numpy(), B.contract.to_numpy()
    r = np.r_[np.nan, np.diff(c)]; r[np.r_[True, (td[1:] != td[:-1]) | (kk[1:] != kk[:-1])]] = np.nan
    w = (lm >= ev_min) & (lm < ev_min + N_BARS)
    D = pd.DataFrame({'trade_date': td[w], 'up': np.maximum(r[w], 0.0), 'dn': np.maximum(-r[w], 0.0), 'fin': np.isfinite(r[w]),
                      'ns': ns[w] + (ev_min + N_BARS - 1 - lm[w]) * NS, 'contract': kk[w], 'thin': B.thin.to_numpy()[w]})
    G = D.groupby('trade_date').agg(up=('up', 'sum'), dn=('dn', 'sum'), nb=('fin', 'sum'), ns=('ns', 'first'), ns_n=('ns', 'nunique'),
                                    contract=('contract', 'first'), kn=('contract', 'nunique'), thin=('thin', 'max')).reset_index()
    G['adr'] = Q.adr20(B).reindex(G.trade_date).to_numpy(float)
    G = G[(G.nb >= MIN_BARS) & (G.kn == 1) & (G.ns_n == 1) & ~G.thin.astype(bool) & (G.up > 0) & (G.dn > 0) & (G.adr > 0)].sort_values('ns')
    G['mv'] = np.log(G.up / G.dn); G['p'] = OH.prior_pct(G.mv.to_numpy(float))
    E = G[G.p.notna() & (G.p != 0.5)][['ns', 'trade_date', 'contract', 'mv', 'nb', 'adr', 'p']].reset_index(drop=True)
    E['s'] = np.where(E.p > 0.5, 1, -1); E['fifth'] = (E.p >= 1 - OH.FIFTH) | (E.p <= OH.FIFTH)
    return E


def tables(B, first=None):
    T = {n: clock_table(B, tz, m) for n, (tz, m) in CLOCKS.items()}
    return {n: (E[E.trade_date >= pd.Timestamp(first)].reset_index(drop=True) if first else E) for n, E in T.items()}


# ---------------------------------------------------------------- statistics
def p_two(x, days):
    x = np.asarray(x, float); a, ci, mde = OV.p_one(x, days); b = OV.p_one(-x, days)[0]
    return min(1.0, 2.0 * min(a, b)), ci, mde


def holm(ps):
    o = np.argsort(ps); adj = np.empty(len(ps)); run = 0.0
    for rank, i in enumerate(o):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i])); adj[i] = run
    return [float(x) for x in adj]


def usd(Z, d):
    return float(2.0 * ((d * Z.gross / Z.adr).mean() * ADR_NOW - Q.COST)) if len(Z) else float('nan')


def cell(X, Y, stage, late=None, d=None):
    """X: a clock's NQ sessions with rides, Y: ES. d None = two-sided screen; d = +1 / -1 = one-sided in that direction (confirm)."""
    Z, Zy = X[X.fifth], Y[Y.fifth]; eff = float(Z.ride.mean()); h = pd.Timestamp(OV.HALVES_AT[stage]); dd = (1 if eff >= 0 else -1) if d is None else d
    p, ci, mde = p_two(Z.ride, Z.trade_date) if d is None else OV.p_one(d * Z.ride.to_numpy(float), Z.trade_date)
    rng = np.random.default_rng(307_007); pl = np.array([(Z.ride.to_numpy() * rng.choice([-1.0, 1.0], len(Z))).mean() for _ in range(2000)])
    best = Z.assign(g=dd * Z.gross).groupby('trade_date').g.sum().sort_values(ascending=False).index[:5]; al = float(np.where(X.s == 1, X.ride, -X.ride).mean()); dist = (X.p - 0.5).abs()
    m = lambda q: [int(len(q)), float(q.ride.mean()) if len(q) else float('nan')]  # noqa: E731
    return dict(effect=eff, direction=dd, p=float(p), ci90=ci, mde=mde, n=int(len(Z)), barriers=[int((Z.ride > 0).sum()), int((Z.ride < 0).sum()), int((Z.ride == 0).sum())],
                halves=[m(Z[Z.trade_date <= h]), m(Z[Z.trade_date > h])], es=m(Zy), usd=usd(Z, dd), placebo=float((np.abs(pl) >= abs(eff)).mean() if d is None else (dd * pl >= dd * eff).mean()),
                by_side={'long': m(Z[Z.s == 1]), 'short': m(Z[Z.s == -1]), 'always_long': al}, by_year={str(y): m(q) for y, q in Z.groupby(Z.trade_date.dt.year)},
                bands={'outer tenth': m(X[dist >= 0.4]), 'next tenth': m(X[(dist >= 0.3) & (dist < 0.4)]), 'middle': m(X[dist < 0.3])},
                without_5_best_days=m(Z[~Z.trade_date.isin(best)]), late=late or {})


def evaluate(stage, names=None, first=None):
    """{root: {clock: sessions with rides}} + NQ late entries; the 09:59 events of the same sessions for the overlap (no outcome used)."""
    X, late, ov = {}, {}, {}
    for root in ('NQ', 'ES'):
        B = OV.frame(root, stage); T = tables(B, first); X[root] = {}
        for n in (names or CLOCKS):
            X[root][n] = OV.rides(B, T[n], 0, K, HORIZON)
            if root == 'NQ':
                late[n] = {d: float((lambda z: z[z.fifth].ride.mean())(OV.rides(B, T[n], d, K, HORIZON))) for d in LATE}
                o = OV.table(B, OV.RULES['IN_BEFORE']['clock'], OV.RULES['IN_BEFORE']['reading'])[['trade_date', 's', 'fifth']].rename(columns={'s': 's0', 'fifth': 'f0'})
                M = X[root][n][X[root][n].fifth].merge(o, on='trade_date', how='left'); both = M[M.f0.fillna(False).astype(bool)]
                ov[n] = dict(events=int(len(M)), also_0959_event=int(len(both)), same_side=int((both.s == both.s0).sum()))
        del B; gc.collect()
    return X, late, ov


def show(n, r, extra=''):
    print(f"{n}: n {r['n']}, targets minus stops {r['effect']:+.4f} [90% {r['ci90'][0]:+.4f}, {r['ci90'][1]:+.4f}], p {r['p']:.4f}{extra}, target / stop / neither {r['barriers']}, MDE {r['mde']:.3f}")
    print(f"   halves {r['halves'][0][1]:+.4f} ({r['halves'][0][0]}) / {r['halves'][1][1]:+.4f} ({r['halves'][1][0]}); ES {r['es'][1]:+.4f} ({r['es'][0]}); dollars in its direction ({'+' if r['direction'] > 0 else 'fade'}) {r['usd']:+.2f}; placebo {r['placebo']:.4f}; "
          f"without 5 best days {r['without_5_best_days'][1]:+.4f}")
    print(f"   long {r['by_side']['long'][1]:+.4f} ({r['by_side']['long'][0]}) / short {r['by_side']['short'][1]:+.4f} ({r['by_side']['short'][0]}); always long {r['by_side']['always_long']:+.4f}; "
          f"late {', '.join(f'{d}m {v:+.4f}' for d, v in r['late'].items())}; bands " + ', '.join(f"{b} {v[1]:+.4f} ({v[0]})" for b, v in r['bands'].items()))
    print('   by year: ' + ', '.join(f"{y} {v[1]:+.3f} ({v[0]})" for y, v in r['by_year'].items()), flush=True)


def log_look(stage, tests, label, notes):
    a, b = OV.WINDOWS[stage]
    lk = dict(family=FAMILY, dataWindow=('VAULT ' if stage == 'vault' else '') + f'{a}..{b} NQ+ES 1-min bars (full-history stitched series)', kind='EXPLORE', tests=tests, label=label,
              script='scripts/edge_plan/clock_times.py', prereg=PREREG, claimSlug=CLAIM, ref=f'clock_times_20261205_{stage}1', notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=OV.ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def look_once(stage, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{stage}.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(stage, tests, label, notes)) + '\n')
    print('look', open(mk).read().strip(), flush=True)


# ---------------------------------------------------------------- stages
def describe():
    B = OV.frame('NQ', 'calib'); T = tables(B); o = OV.table(B, 599, 'er'); ev0 = o[o.fifth][['trade_date', 's']].rename(columns={'s': 's0'})
    print(f'sessions in the window: {B.trade_date.nunique()}')
    for n, E in T.items():
        Z = E[E.fifth]; M = Z.merge(ev0, on='trade_date'); has = pd.Series(B.ns.to_numpy()).isin(E.ns.to_numpy() + NS).sum()
        print(f'{n}: sessions with a reading {len(E)}, events {len(Z)} (long {int((Z.s == 1).sum())} / short {int((Z.s == -1).sum())}), median bars in the window {E.nb.median():.0f} (under 25: {float((E.nb < 25).mean()):.3f}), '
              f'entry bar present {has / len(E):.3f}, ADR20 median {E.adr.median():.0f}; also a 09:59 event {len(M)} ({len(M) / len(Z):.2f}), same side {int((M.s == M.s0).sum())}')


def screen():
    look_once('calib', 4, 'Row 307 screen: the strong-open recipe at four other clock times (European open, 08:30 pre-open, last cash hour, Tokyo open) on 2016-2025, NQ, two-sided, Holm 0.10; ES as a condition',
              {'clocks': {n: list(v) for n, v in CLOCKS.items()}, 'k': K, 'horizon': HORIZON})
    X, late, ov = evaluate('calib'); res = {n: cell(X['NQ'][n], X['ES'][n], 'calib', late[n]) for n in CLOCKS}
    for n, a in zip(CLOCKS, holm([res[n]['p'] for n in CLOCKS])):
        r = res[n]; r['p_holm'] = a; d = r['direction']; r['overlap_0959'] = ov[n]
        r['survives'] = bool(a < A_SCREEN and abs(r['effect']) >= FLOOR and d * r['halves'][0][1] > 0 and d * r['halves'][1][1] > 0 and d * r['es'][1] > 0)
        show(n, r, f" (Holm {a:.4f})"); print(f"   09:59 overlap {ov[n]} -> {'SURVIVES the screen (' + ('carries on' if d > 0 else 'reverses') + ')' if r['survives'] else 'does not survive'}")
    surv = {n: res[n]['direction'] for n in CLOCKS if res[n]['survives']}
    print('SURVIVORS: ' + (json.dumps(surv) if surv else 'none: 2011-2016 is not opened'))
    json.dump({'cells': res, 'survivors': surv}, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=str)


def confirm(user_go):
    rp = os.path.join(OUT, 'confirm.json'); sp = os.path.join(OUT, 'screen.json')
    if os.path.exists(rp):
        sys.exit('2011-2016 was already opened for this family (' + rp + ')')
    if not user_go or not os.path.exists(sp):
        sys.exit("refused: needs the screen's result and --user-go with the user's words")
    surv = json.load(open(sp))['survivors']
    if not surv:
        sys.exit('refused: no clock survived the screen; 2011-2016 stays closed')
    look_once('vault', len(surv), f'Row 307 confirm: screen survivors {sorted(surv)} on 2011-02..2016-09-08, one-sided in the found direction, Holm 0.05', {'user_go': user_go, 'vault': True, 'survivors': surv})
    X, late, ov = evaluate('vault', list(surv), VAULT_FROM); res = {n: cell(X['NQ'][n], X['ES'][n], 'vault', late[n], d=int(surv[n])) for n in surv}
    for n, a in zip(surv, holm([res[n]['p'] for n in surv])):
        r = res[n]; r['p_holm'] = a; d = int(surv[n]); X['NQ'][n].to_parquet(os.path.join(OUT, f'vault_NQ_{n}.parquet'))
        r['checks'] = dict(p=a < A_CONFIRM, floor=d * r['effect'] >= FLOOR, halves=d * r['halves'][0][1] > 0 and d * r['halves'][1][1] > 0, es=d * r['es'][1] > 0, usd=r['usd'] > 0, placebo=r['placebo'] < 0.05)
        r['verdict'] = 'CONFIRMED' if all(r['checks'].values()) else ('NOT SUPPORTED' if d * r['effect'] <= 0 else 'SAME DIRECTION, UNDER THE BAR')
        show(n, r, f" (Holm {a:.4f}, one-sided)"); print(f"   BAR {r['checks']} -> {r['verdict']}")
    json.dump({'cells': res, 'user_go': user_go}, open(rp, 'w'), indent=1, default=str)


# ---------------------------------------------------------------- selftest (synthetic only)
def synth(n_days, seed, plant=None, eff=0.12):
    """Minute bars 18:00 to 16:59 New York time for n_days weekdays; plant = a clock name: drift after its entry, in its reading's direction."""
    rng = np.random.default_rng(seed); days = pd.bdate_range('2018-01-02', periods=n_days); parts = []; px = 5000.0
    for d in days:
        t = pd.date_range(pd.Timestamp(d, tz='America/New_York') - pd.Timedelta(hours=6), periods=1380, freq='min'); r = rng.normal(0, 1.0, 1380)
        if plant:
            tz, m = CLOCKS[plant]; lm = np.asarray(t.tz_convert(tz).hour * 60 + t.tz_convert(tz).minute); w = (lm >= m) & (lm < m + N_BARS)
            if w.sum() == N_BARS:
                i = int(np.flatnonzero(w)[-1]) + 1; r[i:i + 120] += eff * np.sign(r[w].sum())
        c = px + np.cumsum(r); o = np.r_[px, c[:-1]]; px = c[-1]
        parts.append(pd.DataFrame({'contract': 'X', 'open': o, 'high': np.maximum(o, c) + 0.25, 'low': np.minimum(o, c) - 0.25, 'close': c, 'volume': 100.0, 'bid_volume': 50.0, 'ask_volume': 50.0, 'trade_date': d}, index=t.tz_convert('UTC')))
    d = pd.concat(parts); d.index.name = 'ts_utc'
    return OV.frame_from(d.reset_index())


def selftest():
    ok = []; B = synth(120, 1); T = tables(B)
    # S1: the decision bar and the entry bar sit at the right local time, including a week when Europe and the US clocks differ (2018-03-12..23)
    good = True
    for n, (tz, m) in CLOCKS.items():
        E = T[n]; loc = pd.to_datetime(E.ns.to_numpy(), utc=True).tz_convert(tz); good &= bool(((loc.hour * 60 + loc.minute) == m + N_BARS - 1).all()) and len(E) > 60
    e = T['EU_OPEN']; x = e[e.trade_date == pd.Timestamp('2018-03-20')]; ny = pd.to_datetime(x.ns.to_numpy(), utc=True).tz_convert('America/New_York')
    good &= len(x) == 1 and int(ny.hour[0]) == 4 and int(ny.minute[0]) == 28
    ok.append(('S1 decision bar at the local clock (EU open = 04:28 New York in the mismatch week)', good))
    # S2: no lookahead: scrambling every bar from the entry bar on leaves the readings unchanged; a slow direct recount agrees
    n = 'PRE_OPEN'; E = T[n]; B2 = B.copy(); cut = E.ns.to_numpy()[50] + NS; m2 = (B2.ns >= cut) & (B2.trade_date == E.trade_date[50]); B2.loc[m2, 'close'] = B2.loc[m2, 'close'] + 500.0
    E2 = clock_table(B2, *CLOCKS[n]); a = E.mv[50]; b = E2[E2.trade_date == E.trade_date[50]].mv.iloc[0]
    q = B[(B.trade_date == E.trade_date[50])]; qq = q[(q.ns <= E.ns[50]) & (q.ns > E.ns[50] - N_BARS * NS)]; prev = q[q.ns == qq.ns.min() - NS].close.iloc[0]; dr = np.diff(np.r_[prev, qq.close.to_numpy()])
    ok.append(('S2 the reading uses no bar from the entry on, and equals a direct recount', bool(a == b and abs(a - np.log(dr[dr > 0].sum() / -dr[dr < 0].sum())) < 1e-9)))
    # S3: noise does not survive more often than the screen allows (5 families at alpha 0.10: at most 2, cv-120); S4: a planted clock survives
    fam = 0
    for seed in range(5):
        Bn = synth(260, 100 + seed); Tn = tables(Bn); ps, es = [], []
        for n in CLOCKS:
            Z = OV.rides(Bn, Tn[n], 0, K, HORIZON); Z = Z[Z.fifth]; ps.append(p_two(Z.ride, Z.trade_date)[0]); es.append(abs(Z.ride.mean()))
        fam += int(any(h < A_SCREEN and e >= FLOOR for h, e in zip(holm(ps), es)))
    ok.append((f'S3 noise: families with a survivor {fam} of 5 (allowed up to 2)', fam <= 2))
    Bp = synth(400, 7, plant='EU_OPEN'); Tp = tables(Bp); ps, ef = [], []
    for n in CLOCKS:
        Z = OV.rides(Bp, Tp[n], 0, K, HORIZON); Z = Z[Z.fifth]; ps.append(p_two(Z.ride, Z.trade_date)[0]); ef.append(float(Z.ride.mean()))
    hp = holm(ps); ok.append((f"S4 planted EU_OPEN: effect {ef[0]:+.3f}, Holm p {hp[0]:.4f}; others {[round(x, 3) for x in ef[1:]]}", bool(hp[0] < A_SCREEN and ef[0] >= FLOOR)))
    for name, g in ok:
        print(('PASS  ' if g else 'FAIL  ') + name)
    sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'describe', 'screen', 'confirm']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    {'selftest': selftest, 'describe': describe, 'screen': screen, 'confirm': lambda: confirm(a.user_go)}[a.stage]()
