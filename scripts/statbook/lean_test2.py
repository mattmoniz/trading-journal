"""Stat book leans, part 2 (FROZEN prereg docs/STAT_LEAN_OOB_AND_VAULT_PREREG_20261212.md): row 478 = row 477's L2 on 2010-2016 (vault, user go
'Run both. Dont change anything'); row 479 = three leans on OOB_ORB, rebuilt from the minute cache by the live scanner's rule, parity-checked
against the real scripts/edge_plan/oob_orb_live.evaluate_root first. Research only: writes scratch/ files and ledger rows, nothing live.
Stages: parity (outcome-blind) | vault | oob     Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/statbook/lean_test2.py <stage>
"""
import os, sys, json, subprocess, datetime
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, 'scripts', 'edge_plan')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import lean_test as L1  # noqa: E402      outlooks(), side_test(), verdict(), et_min()
import outlook as OL  # noqa: E402
import roster_priority as RP  # noqa: E402
import target_extender as TE  # noqa: E402

PREREG = 'docs/STAT_LEAN_OOB_AND_VAULT_PREREG_20261212.md'; SCRIPT = 'scripts/statbook/lean_test2.py'
OUT = os.path.join(REPO, 'scratch', 'statbook', 'lean_test2'); os.makedirs(OUT, exist_ok=True)
ET = ZoneInfo('America/New_York'); TICK = 0.25; LO, HI = pd.Timestamp('2016-10-07'), pd.Timestamp('2025-05-16'); SEALED = (pd.Timestamp('2025-05-17'), pd.Timestamp('2026-06-14'))
R0, R1, ORS, ORE, CUT, EXIT_LAST = 570, 960, 570, 600, 690, 954


def look(family, tests, window, label, notes):
    lk = dict(family=family, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=family, notes=json.dumps(notes))
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def rt(x):
    return round(round(x / TICK) * TICK, 2)


# ---------------------------------------------------------------- OOB_ORB rebuilt from the minute cache (rule of oob_orb_live.py)
def rth_days():
    m = pd.read_parquet(os.path.join(REPO, 'scratch', 'statbook', 'min_NQ.parquet'), columns=['trade_date', 'et_min', 'contract', 'o', 'h', 'l', 'c', 'is_front'])
    m = m[(m.et_min >= R0) & (m.et_min < R1)]
    D = {}
    for (k, d), g in m.groupby(['contract', 'trade_date'], sort=False):
        D[(k, pd.Timestamp(d))] = {int(t): (o, h, l, c) for t, o, h, l, c in zip(g.et_min, g.o, g.h, g.l, g.c)}
    front = m[m.is_front][['trade_date', 'contract']].drop_duplicates('trade_date').sort_values('trade_date')
    by_k = {}
    for (k, d), bars in D.items():
        if len(bars) >= 60: by_k.setdefault(k, []).append(d)
    for k in by_k: by_k[k].sort()
    return D, front, by_k


def oob_day(D, by_k, k, d, cost=True, width_cap=True):
    """One session -> dict(state, dir, fire_min, orh, orl, entry, pts, usd, open, pdh, pdl). States as the live scanner."""
    out = dict(trade_date=d, contract=k, state=None)
    bars = D.get((k, d))
    if not bars: out['state'] = 'NO_SESSION'; return out
    prev = [x for x in by_k.get(k, []) if d - pd.Timedelta(days=8) <= x < d]
    if not prev: out['state'] = 'STALE'; return out
    pb = D[(k, prev[-1])]; pdh = max(v[1] for v in pb.values()); pdl = min(v[2] for v in pb.values())
    mins = sorted(bars)
    if mins[0] > ORS + 5: out['state'] = 'STALE'; return out
    o = bars[mins[0]][0]; out.update(open=o, pdh=pdh, pdl=pdl)
    if not (o > pdh or o < pdl): out['state'] = 'IN_BALANCE'; return out
    orb = [bars[t] for t in mins if ORS <= t < ORE]
    if len(orb) < 25: out['state'] = 'BUILDING_OR'; return out
    orh = max(v[1] for v in orb); orl = min(v[2] for v in orb); rng = rt(orh - orl); out.update(orh=rt(orh), orl=rt(orl), or_range=rng)
    if rng <= 4 * TICK or (width_cap and rng * 2.0 > 200.0): out['state'] = 'STOP_TOO_WIDE'; return out   # width_cap=False: row 684 sizes its own stop
    for t in mins:
        if t < ORE or t >= CUT: continue
        c = bars[t][3]
        if c > orh or c < orl:
            dr = 1 if c > orh else -1; e = rt(bars[t + 1][0] if (t + 1) in bars else c)
            stop, tgt = rt(e - dr * rng), rt(e + dr * 2.0 * rng); px = None; last = e
            for j in mins:
                if j < t + 1 or j > EXIT_LAST: continue
                oo, hh, ll, cc = bars[j]
                if dr == 1:
                    if ll <= stop: px = min(stop, oo); code = -1; break
                    if hh >= tgt: px = tgt; code = 1; break
                else:
                    if hh >= stop: px = max(stop, oo); code = -1; break
                    if ll <= tgt: px = tgt; code = 1; break
                last = cc
            if px is None: px, code = last, 0   # out at the 15:54 bar's close (the 15:55 hard exit)
            pts = dr * (px - e); out.update(state='OK', dir=dr, fire_min=t + 1, entry=e, exit=px, code=code, pts=pts, usd=(pts - 0.5) * 2.0 - 2.0)
            return out
    out['state'] = 'NO_BREAK'; return out


def oob_all():
    D, front, by_k = rth_days(); rows = []
    for d, k in zip(front.trade_date, front.contract):
        d = pd.Timestamp(d)
        if LO <= d <= HI: rows.append(oob_day(D, by_k, k, d))
    return pd.DataFrame(rows), D, by_k


def parity(n=60):
    """Outcome-blind: the real live scanner on random non-sealed dates vs the rebuild (state, side, fire minute, OR high / low)."""
    import oob_orb_live as LIVE
    D, front, by_k = rth_days(); f = front[(front.trade_date >= LO) & (front.trade_date <= HI)]
    pick = f.sample(n, random_state=479).sort_values('trade_date'); res = []
    for d, k in zip(pick.trade_date, pick.contract):
        d = pd.Timestamp(d); mine = oob_day(D, by_k, k, d)
        ev = LIVE.evaluate_root('NQ', d.date(), datetime.datetime.combine(d.date(), datetime.time(16, 30), tzinfo=ET), contract_override=k)
        fm = None
        if ev.get('fired_at'): hh, mm = ev['fired_at'][11:16].split(':'); fm = int(hh) * 60 + int(mm)
        same = ev['state'] == mine['state'] and (ev['state'] != 'OK' or (ev['dir'] == mine.get('dir') and fm == mine.get('fire_min') and abs((ev['orh'] or 0) - mine.get('orh', 0)) < 0.3 and abs((ev['orl'] or 0) - mine.get('orl', 0)) < 0.3))
        res.append(dict(date=str(d.date()), contract=k, live=ev['state'], mine=mine['state'], live_dir=ev.get('dir'), mine_dir=mine.get('dir'), live_min=fm, mine_min=mine.get('fire_min'),
                        live_or=[ev.get('orl'), ev.get('orh')], mine_or=[mine.get('orl'), mine.get('orh')], same=bool(same), why=ev.get('why', '')[:90]))
    R = pd.DataFrame(res); fired = R[(R.live == 'OK') | (R.mine == 'OK')]
    out = dict(n=len(R), agree_all=float(R.same.mean()), fired=len(fired), agree_fired=float(fired.same.mean()) if len(fired) else None,
               states_live=R.live.value_counts().to_dict(), states_mine=R.mine.value_counts().to_dict())
    json.dump(dict(summary=out, rows=res), open(os.path.join(OUT, 'parity.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1)); print(R[~R.same].to_string() if (~R.same).any() else 'all agree')
    return out


# ---------------------------------------------------------------- row 478: L2 on 2010-2016
def vault():
    mk = os.path.join(OUT, 'look_vault.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(look('stat_lean_vault_l2_20261212', 1, 'VAULT NQ 2011-04-11..2016-09-08: saved break-and-run book (IB breaks), 10:30 outlook per day from earlier days',
                                     "Row 478: row 477's L2 (break side the 10:30 outlook favours) on 2010-2016", dict(user_go='Run both. Dont change anything (2026-12-12)', vault=True))))
    lk = int(open(mk).read()); print('look', lk)
    Z = pd.read_parquet(os.path.join(REPO, 'scratch', 'edge_plan', 'older_years_checks', 'vault_trades_NQ.parquet')); Z['day'] = pd.to_datetime(Z.trade_date)
    Z = Z[(Z.cell == 'IB_BO') & (Z.day >= pd.Timestamp('2011-04-11'))].reset_index(drop=True); Z['usd'] = 2 * (Z.gross / Z.adr * RP.ADR_NOW - RP.COST)
    O = L1.outlooks(list(Z.day))
    def fav(day, side, prev=False):
        o = O.get(pd.Timestamp(day))
        if o is not None and prev: o = O.get(o['prev']) if o['prev'] is not None else None
        if o is None: return None
        j = 1 if side > 0 else 2; return bool(o['brk'][j] > o['brk_b'][j])
    Z['fav'] = [fav(d, s) for d, s in zip(Z.day, Z.side)]; Z['fav_prev'] = [fav(d, s, True) for d, s in zip(Z.day, Z.side)]
    ok = Z.fav.notna().to_numpy(); L1.HALF = '2014-01-01'
    r = L1.side_test(Z.usd[ok], Z.fav[ok].astype(bool), Z.day[ok], 'L2 on 2011-2016'); j = Z.fav_prev.notna().to_numpy()
    p = L1.side_test(Z.usd[j], Z.fav_prev[j].astype(bool), Z.day[j], 'placebo')
    v = 'CONFIRMED' if (r['p_one'] < 0.05 and all(h > 0 for h in r['halves'])) else ('SAME DIRECTION' if r['diff'] > 0 else 'NOT SUPPORTED')
    res = dict(look=lk, result=r, placebo=p, verdict=v, no_outlook=int((~ok).sum())); json.dump(res, open(os.path.join(OUT, 'vault_result.json'), 'w'), indent=1, default=float)
    print(f"L2 2011-04..2016-09: with {r['with_usd']:+.2f} (n {r['n_with']}), against {r['against_usd']:+.2f} (n {r['n_against']}), diff {r['diff']:+.2f} (90% {r['ci90'][0]:+.1f} to {r['ci90'][1]:+.1f}), "
          f"p {r['p_one']:.4f}, halves {r['halves'][0]:+.1f} / {r['halves'][1]:+.1f}, sees {r['mde80']:.0f} -> {v}; all {r['all_usd']:+.2f}; no outlook {res['no_outlook']}")
    print('   by year', r['by_year']); print(f"   placebo diff {p['diff']:+.2f} (p_one {p['p_one']:.3f})")


# ---------------------------------------------------------------- row 479: OOB_ORB leans
def oob():
    par = json.load(open(os.path.join(OUT, 'parity.json')))['summary'] if os.path.exists(os.path.join(OUT, 'parity.json')) else None
    if not par or par['agree_fired'] is None or par['agree_fired'] < 0.90: sys.exit(f'parity not met ({par}): no look (prereg)')
    mk = os.path.join(OUT, 'look_oob.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(look('stat_lean_oob_20261212', 3, 'NQ 2016-10-07..2025-05-16: OOB_ORB rebuilt from the minute cache by the live rule (parity checked), outlooks per day from earlier days',
                                     'Row 479: stat-book leans on OOB_ORB (O1 outlook side, O2 outlook big day at 09:30, O3 back toward yesterday range)', dict(holm=3, parity=par))))
    lk = int(open(mk).read()); print('look', lk)
    T, D, by_k = oob_all(); T.to_parquet(os.path.join(OUT, 'oob_days.parquet')); S = T[T.state == 'OK'].reset_index(drop=True); S['day'] = pd.to_datetime(S.trade_date)
    print('states', T.state.value_counts().to_dict())
    # outlooks at both checkpoints for the trade days (and previous days for the placebo)
    Tb = OL.load_table(); Fa = {f: Tb['c_' + f].to_numpy() for f in OL.FEATS}; V = {k: Tb[k].to_numpy(float) for k in list(OL.OUT) + ['more_open', 'more_ib']}; idx = {d: i for i, d in enumerate(Tb.trade_date)}
    cache = {}
    def ol(i, cp):
        if (i, cp) not in cache:
            today = {f: int(Fa[f][i]) for f in OL.ORDER[cp]}; m, _, _ = OL.match({f: Fa[f][:i] for f in OL.ORDER[cp]}, today, OL.ORDER[cp])
            pr, bs, _, _ = OL.summarise({k: v[:i] for k, v in V.items()}, m, cp); cache[(i, cp)] = (pr, bs)
        return cache[(i, cp)]
    def flags(day, side, prev):
        i = idx.get(pd.Timestamp(day))
        if i is None or (prev and i == 0): return None, None
        i = i - 1 if prev else i
        pi, bi = ol(i, 'ib'); po, bo = ol(i, 'open'); j = 1 if side > 0 else 2
        f1 = bool(pi['brk'][j] > bi['brk'][j]); f2 = bool(po['dt'][2] > bo['dt'][2]) if np.all(np.isfinite(po['dt'])) else None
        return f1, f2
    F = [flags(d, s, False) for d, s in zip(S.day, S.dir)]; P = [flags(d, s, True) for d, s in zip(S.day, S.dir)]
    S['f1'], S['f2'] = [a for a, _ in F], [b for _, b in F]; S['p1'], S['p2'] = [a for a, _ in P], [b for _, b in P]
    S['toward'] = ((S.open < S.pdl) & (S.dir == 1)) | ((S.open > S.pdh) & (S.dir == -1))
    L1.HALF = '2023-01-01'
    late = (S.fire_min >= 631).to_numpy(); a1 = late & S.f1.notna().to_numpy(); a2 = S.f2.notna().to_numpy()
    o1 = L1.side_test(S.usd[a1], S.f1[a1].astype(bool), S.day[a1], 'O1 outlook side (entries >= 10:31)')
    o2 = L1.side_test(S.usd[a2], S.f2[a2].astype(bool), S.day[a2], 'O2 09:30 outlook leans big')
    o3 = L1.side_test(S.usd, S.toward.astype(bool), S.day, 'O3 back toward yesterday range')
    hp = TE.holm([o1['p_one'], o2['p_one'], o3['p_one']])
    for o, h in zip((o1, o2, o3), hp): o['holm'] = h; o['verdict'] = L1.verdict(o['p_one'], h, all(x > 0 for x in o['halves']))
    b1 = late & S.p1.notna().to_numpy(); b2 = S.p2.notna().to_numpy()
    plc = dict(O1=L1.side_test(S.usd[b1], S.p1[b1].astype(bool), S.day[b1], 'placebo O1'), O2=L1.side_test(S.usd[b2], S.p2[b2].astype(bool), S.day[b2], 'placebo O2'))
    yr = S.day.dt.year; base = dict(n=len(S), usd=float(S.usd.mean()), win=float((S.code == 1).mean()), stop=float((S.code == -1).mean()),
                                    by_year={int(y): [int((yr == y).sum()), round(float(S.usd[yr == y].mean()), 2)] for y in sorted(set(yr))})
    o3s = {w: [int(((S.open < S.pdl) == (w == 'below')).sum()), round(float(S.usd[(S.open < S.pdl) == (w == 'below')][S.toward].mean()), 2), round(float(S.usd[(S.open < S.pdl) == (w == 'below')][~S.toward].mean()), 2)] for w in ('below', 'above')}
    res = dict(look=lk, parity=par, base=base, O1=o1, O2=o2, O3=o3, O3_split=o3s, placebo=plc); json.dump(res, open(os.path.join(OUT, 'oob_result.json'), 'w'), indent=1, default=float)
    S.to_parquet(os.path.join(OUT, 'oob_trades.parquet'))
    print(f"OOB_ORB rebuilt: {base['n']} trades, {base['usd']:+.2f} $/trade (1 MNQ, after 0.5 pt + $2), target {base['win']:.0%}, stop {base['stop']:.0%}; by year {base['by_year']}")
    for o in (o1, o2, o3):
        print(f"{o['name']}: with {o['with_usd']:+.2f} (n {o['n_with']}), against {o['against_usd']:+.2f} (n {o['n_against']}), diff {o['diff']:+.2f} (90% {o['ci90'][0]:+.1f} to {o['ci90'][1]:+.1f}), "
              f"p {o['p_one']:.4f} Holm {o['holm']:.4f}, halves {o['halves'][0]:+.1f} / {o['halves'][1]:+.1f}, sees {o['mde80']:.0f} -> {o['verdict']}")
    print('   O3 split [n, toward $, away $]', o3s)
    for k, p in plc.items(): print(f"placebo {k}: diff {p['diff']:+.2f} (p_one {p['p_one']:.3f})")


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    {'parity': parity, 'vault': vault, 'oob': oob}.get(st, lambda: sys.exit('usage: lean_test2.py parity|vault|oob'))()
