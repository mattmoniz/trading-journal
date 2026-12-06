"""Best trade wins: when two Sim1 roster trades disagree, does SWITCHING to the later one beat KEEPING the earlier one? (register row 337;
FROZEN prereg docs/BEST_TRADE_AND_GUIDED_FLOW_PREREG_20261206.md section 1; family roster_priority_20261206).
The saved books of the strong open (SO), break and run (BR_ON / BR_IB) and the grind-up trial (GU) on NQ, 2016-11-18..2025-05-16 (explore only:
V.frame('NQ', 'calib') refuses the held-back year and 2010-2016). Exit TIMES are rebuilt on the minute bars and checked against each book's saved
result (parity printed). Also imported by guided_orderflow.py (row 338) for the open-trade windows.
Stages:  selftest  synthetic only.     run  logs the look FIRST, then counts, parity, the table of each trade and the collision test.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/roster_priority.py <stage>"""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import validate as VAL  # noqa: E402              the house statistics kit
import opening_half_hour_vault as V  # noqa: E402   the held-back-safe bar loader

FAMILY, PREREG = 'roster_priority_20261206', 'docs/BEST_TRADE_AND_GUIDED_FLOW_PREREG_20261206.md'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'roster_priority')
SO_BOOK = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour_vault', 'calib_NQ_IN_BEFORE.parquet')
BR_BOOK = os.path.join(ROOT, 'scratch', 'edge_plan', 'older_years_checks', 'calib_trades_NQ.parquet')
GU_BOOK = os.path.join(ROOT, 'scratch', 'grind_up', 'events_10y.parquet')
LO, HI, LATE = '2016-11-18', '2025-05-16', '2023-01-01'
ADR_NOW, COST, NS = 910.4, 1.0, 60_000_000_000
SO_K, SO_HORIZON, GU_STOP_U, MIN_N = 0.25, 120, 4.0, 30


def usd(share):
    """Share of the day's ADR20 -> dollars on one MNQ at today's range."""
    return 2.0 * ADR_NOW * share


def bars():
    B = V.frame('NQ', 'calib').sort_values('ns').reset_index(drop=True)
    assert str(B.trade_date.max().date()) <= HI
    return B


def so_trades(B, book=None):
    """The strong open's events with the exit time rebuilt (first bar that reaches +-0.25 ADR20, else the 120th minute)."""
    E = pd.read_parquet(SO_BOOK) if book is None else book
    E = E[E.fifth.astype(bool)].reset_index(drop=True)
    ns, h, l, k = B.ns.to_numpy(), B.high.to_numpy(float), B.low.to_numpy(float), B.contract.to_numpy()
    i0 = np.searchsorted(ns, E.start_ns.to_numpy()); assert (ns[i0] == E.start_ns.to_numpy()).all(), 'a strong open entry bar is missing'
    i1 = np.searchsorted(ns, E.start_ns.to_numpy() + SO_HORIZON * NS)
    t_out, calc = np.zeros(len(E), np.int64), np.zeros(len(E))
    for n in range(len(E)):
        a, b = i0[n], i1[n]; up, dn = E.entry[n] + SO_K * E.adr[n], E.entry[n] - SO_K * E.adr[n]; x = b - 1
        for i in range(a, b):
            if k[i] != k[a]:
                x = i - 1; break
            hu, hd = h[i] >= up, l[i] <= dn
            if hu or hd:
                x = i; calc[n] = 0.0 if (hu and hd) else (1.0 if hu else -1.0) * E.s[n]; break
        t_out[n] = ns[x] + NS
    parity = float((calc == E.ride.to_numpy(float)).mean())
    T = pd.DataFrame(dict(type='SO', day=pd.to_datetime(E.trade_date), side=E.s.astype(int), t_in=E.start_ns.astype('int64'), t_out=t_out,
                          entry=E.entry.astype(float), gross=E.gross.astype(float), adr=E.adr.astype(float)))
    return T, parity


def br_trades(B, book=None):
    """The break and run book with entry and exit times from the saved bar counts (entry = the bar after the break bar)."""
    Z = pd.read_parquet(BR_BOOK) if book is None else book
    ns, o = B.ns.to_numpy(), B.open.to_numpy(float)
    i0 = np.searchsorted(ns, Z.ns.to_numpy()) + 1; x = i0 + Z.held.to_numpy(int) - 1
    ok_entry = np.isclose(o[i0], Z.entry.to_numpy(float)); timed = Z.code.to_numpy() == 0
    ok_exit = ns[x[timed]] == Z.end_ns.to_numpy()[timed]
    parity = float(min(ok_entry.mean(), ok_exit.mean() if timed.any() else 1.0))
    T = pd.DataFrame(dict(type=np.where(Z.cell == 'ON_BO', 'BR_ON', 'BR_IB'), day=pd.to_datetime(Z.trade_date), side=Z.side.astype(int), t_in=ns[i0],
                          t_out=ns[x] + NS, entry=Z.entry.astype(float), gross=Z.gross.astype(float), adr=Z.adr.astype(float)))
    return T, parity


def gu_trades(B, adr_by_day, book=None):
    """The grind-up trial as Sim1 takes it: the day's first signal (long, quiet, 2nd+ higher low, 10:00-15:00), in at the signal bar's close,
    out at the 15:55 close, stop 4 U below (the stop, or the bar's open if it opened under it)."""
    G = pd.read_parquet(GU_BOOK, columns=['date', 'T', 'side', 'k', 'quiet', 'px_T', 'u_T']) if book is None else book
    G = G[(G.side == 1) & (G.k >= 2) & (G.quiet.astype(bool))].copy(); G['day'] = pd.to_datetime(G.date)
    G['gm'] = ((G['T'] // 60 + 1080) % 1440).astype(int); G = G[(G.gm >= 600) & (G.gm <= 900) & (G.day >= LO) & (G.day <= HI)]
    G = G.sort_values(['day', 'T']).groupby('day', as_index=False).first()
    ns, o, l, c = B.ns.to_numpy(), B.open.to_numpy(float), B.low.to_numpy(float), B.close.to_numpy(float)
    key = pd.Series(np.arange(len(B)), index=pd.MultiIndex.from_arrays([B.trade_date, B.clock]))
    key = key[~key.index.duplicated()]
    rows, match = [], []
    for r in G.itertuples():
        if (r.day, r.gm) not in key.index or (r.day, 955) not in key.index or r.day not in adr_by_day.index:
            continue
        a, b = int(key[(r.day, r.gm)]), int(key[(r.day, 955)]); match.append(abs(c[a] - r.px_T) < 1e-6)
        stop = r.px_T - GU_STOP_U * r.u_T; x, px = b, c[b]
        for i in range(a + 1, b + 1):
            if l[i] <= stop:
                x, px = i, min(stop, o[i]); break
        rows.append(dict(type='GU', day=r.day, side=1, t_in=ns[a] + NS, t_out=ns[x] + NS, entry=float(r.px_T), gross=float(px - r.px_T), adr=float(adr_by_day[r.day])))
    return pd.DataFrame(rows), float(np.mean(match)) if match else float('nan')


def collisions(T):
    """One row per challenger whose entry falls strictly inside an opposite trade's life. delta = SWITCH minus KEEP, as a share of ADR20."""
    out, same_minute = [], 0
    for day, g in T.groupby('day'):
        g = g.sort_values('t_in')
        for c in g.itertuples():
            opp = g[g.side == -c.side]
            same_minute += int((opp.t_in == c.t_in).sum())
            inc = opp[(opp.t_in < c.t_in) & (opp.t_out > c.t_in)]
            if not len(inc):
                continue
            marked = (inc.side * (c.entry - inc.entry)).sum() - inc.gross.sum()                 # the incumbents closed at the challenger's entry price, minus their own final result
            delta = (marked + c.gross) / c.adr - COST / ADR_NOW
            out.append(dict(day=day, pair='+'.join(sorted(set(inc.type))) + ' -> ' + c.type, challenger=c.type, delta=delta,
                            keep=float(inc.gross.sum() / c.adr), chal=float(c.gross / c.adr - COST / ADR_NOW)))
    return pd.DataFrame(out), same_minute // 2


def pair_stats(C):
    res = []
    for pair, g in C.groupby('pair'):
        d = g.groupby('day').delta.sum(); late = d[d.index >= LATE]
        r = dict(pair=pair, sessions=int(len(d)), usd_switch_minus_keep=usd(float(d.mean())), share_switch_better=float((d > 0).mean()),
                 sessions_2023_25=int(len(late)), usd_2023_25=usd(float(late.mean())) if len(late) else None, usd_spread=usd(float(d.std())) if len(d) > 1 else None,
                 usd_incumbent_final=usd(float(g.groupby('day').keep.sum().mean())), usd_challenger=usd(float(g.groupby('day').chal.sum().mean())))
        if len(d) >= MIN_N:
            r['p_one_sided'] = VAL.stationary_boot_p(d.to_numpy(), mean_block=1); r['ci90_usd'] = [usd(x) for x in VAL.block_ci(d.to_numpy(), 0.90, mean_block=1)]
            r['mde_usd'] = 2.49 * r['usd_spread'] / np.sqrt(len(d))
        res.append(r)
    judged = [r for r in res if 'p_one_sided' in r]
    for r, hp in zip(judged, VAL.holm([r['p_one_sided'] for r in judged]) if judged else []):
        r['holm_p'] = float(hp); r['passes'] = bool(hp < 0.10 and r['usd_switch_minus_keep'] > 0 and (r['usd_2023_25'] or 0) > 0)
    return res


def by_nature(T):
    rows = []
    for name, g in T.groupby('type'):
        s = g.gross / g.adr - COST / ADR_NOW; late = s[g.day >= LATE]; yrs = (pd.Timestamp(HI) - pd.Timestamp(LO)).days / 365.25
        rows.append(dict(type=name, trades=int(len(g)), a_year=round(len(g) / yrs, 1), usd_a_trade=usd(float(s.mean())), usd_a_trade_2023_25=usd(float(late.mean())),
                         usd_a_year=usd(float(s.sum())) / yrs, usd_a_year_2023_25=usd(float(late.sum())) / ((pd.Timestamp(HI) - pd.Timestamp(LATE)).days / 365.25)))
    return rows


def log_look():
    code = hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16]
    lk = dict(family=FAMILY, dataWindow=f'NQ 1m stitched bars {LO}..{HI} (explore; held-back year and 2010-2016 not loaded); saved books of SO / BR / GU', kind='EXPLORE', tests=6,
              label='When two roster trades disagree, does switching to the later trade beat keeping the earlier one? Pairs of SO / BR_ON / BR_IB / GU, Holm 0.10',
              script='scripts/edge_plan/roster_priority.py', prereg=PREREG, claimSlug=FAMILY, notes={'user_words': 'I want preference for best trades', 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def book(B):
    so, p_so = so_trades(B); br, p_br = br_trades(B)
    adr = pd.concat([so[['day', 'adr']], br[['day', 'adr']]]).drop_duplicates('day').set_index('day').adr
    gu, p_gu = gu_trades(B, adr)
    T = pd.concat([so, br, gu], ignore_index=True); T = T[(T.day >= LO) & (T.day <= HI)].reset_index(drop=True)
    return T, dict(SO=p_so, BR=p_br, GU=p_gu)


def run():
    look = log_look(); print('look', look)
    T, parity = book(bars()); print('parity with each saved book:', {k: round(v, 4) for k, v in parity.items()})
    bad = [k for k, v in parity.items() if not v >= 0.99]
    if bad:
        print('NOT JUDGED (parity under 99%):', bad); T = T[~T.type.str.startswith(tuple('BR' if b == 'BR' else b for b in bad))]
    nat = by_nature(T); C, same = collisions(T); res = pair_stats(C) if len(C) else []
    print('each trade by itself (dollars on one MNQ at ADR20 910.4, net):')
    for r in nat:
        print(f"  {r['type']:6s} trades {r['trades']:5d} ({r['a_year']:.0f} a year) | $ a trade {r['usd_a_trade']:+7.2f} (2023-25 {r['usd_a_trade_2023_25']:+7.2f}) | $ a year {r['usd_a_year']:+8.0f} (2023-25 {r['usd_a_year_2023_25']:+8.0f})")
    print(f'collisions: {len(C)} challengers on {C.day.nunique() if len(C) else 0} sessions; same-minute opposite entries left out: {same}')
    for r in sorted(res, key=lambda r: -r['sessions']):
        tail = (f" | p {r['p_one_sided']:.3f} Holm {r['holm_p']:.3f} | 90% [{r['ci90_usd'][0]:+.0f}, {r['ci90_usd'][1]:+.0f}] | sees {r['mde_usd']:.0f} | PASS {r['passes']}" if 'holm_p' in r else ' | too few to judge')
        print(f"  {r['pair']:22s} sessions {r['sessions']:4d} | switch minus keep {r['usd_switch_minus_keep']:+8.2f} (2023-25 {(r['usd_2023_25'] if r['usd_2023_25'] is not None else float('nan')):+8.2f}, n {r['sessions_2023_25']})"
              f" | switch better {r['share_switch_better']:.0%} | incumbent ends {r['usd_incumbent_final']:+7.2f}, challenger {r['usd_challenger']:+7.2f}" + tail)
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(look=look, parity=parity, by_nature=nat, same_minute=same, pairs=res), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    T.to_parquet(os.path.join(OUT, 'trades.parquet')); C.to_parquet(os.path.join(OUT, 'collisions.parquet'))


def selftest():
    d = pd.Timestamp('2020-01-02'); m = lambda k: k * NS                                         # noqa: E731
    T = pd.DataFrame([dict(type='A', day=d, side=1, t_in=m(1), t_out=m(50), entry=100.0, gross=-10.0, adr=100.0),      # a long, in at 100, ends -10
                      dict(type='B', day=d, side=-1, t_in=m(10), t_out=m(40), entry=96.0, gross=6.0, adr=100.0),       # a short at 96 while the long is open, ends +6
                      dict(type='B', day=d, side=-1, t_in=m(60), t_out=m(70), entry=90.0, gross=1.0, adr=100.0)])      # after the long closed: no collision
    C, same = collisions(T); res = []
    want = ((-4.0) - (-10.0) + 6.0) / 100.0 - COST / ADR_NOW                                     # long marked at 96 = -4, instead of -10; plus the short's +6; minus one round trip
    res.append(('one collision, the right pair', len(C) == 1 and C.pair[0] == 'A -> B' and same == 0))
    res.append(('switch minus keep by hand', abs(C.delta[0] - want) < 1e-12))
    n = 400; ns = np.arange(n, dtype=np.int64) * NS; px = np.full(n, 100.0); px[30:] = 103.0
    B = pd.DataFrame(dict(ns=ns, open=px, high=px + 0.1, low=px - 0.1, close=px, contract='X', trade_date=d, clock=np.arange(n) + 571))
    E = pd.DataFrame(dict(fifth=[True], start_ns=[m(5)], entry=[100.0], adr=[10.0], s=[1], ride=[1.0], gross=[2.5], trade_date=[d]))
    so, par = so_trades(B, E); res.append(('strong open exit at the first bar past +0.25 ADR', int(so.t_out[0]) == m(31) and par == 1.0))
    Z = pd.DataFrame(dict(cell=['ON_BO'], ns=[m(9)], end_ns=[m(19)], entry=[100.0], code=[0], gross=[0.0], held=[10], side=[1], adr=[10.0], trade_date=[d]))
    br, par = br_trades(B, Z); res.append(('break trade in at the next bar, out with its saved bar count', int(br.t_in[0]) == m(10) and int(br.t_out[0]) == m(20) and par == 1.0))
    G = pd.DataFrame(dict(date=[d], T=[(601 - 1080) * 60 % 86400], side=[1], k=[2], quiet=[True], px_T=[103.0], u_T=[1.0]))
    gu, par = gu_trades(B.assign(low=np.where(np.arange(n) == 100, 98.0, px - 0.1)), pd.Series({d: 10.0}), G)
    res.append(('grind-up stopped 4 U under its entry', len(gu) == 1 and abs(gu.gross[0] + 4.0) < 1e-9 and int(gu.t_out[0]) == m(101) and par == 1.0))
    for name, ok in res:
        print('ok  ' if ok else 'FAIL', name)
    sys.exit(0 if all(ok for _, ok in res) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
