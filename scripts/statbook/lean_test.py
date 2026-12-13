"""Stat book leans on our trades (register row 477, FROZEN prereg docs/STAT_LEAN_ON_TRADES_PREREG_20261212.md, family stat_lean_on_trades_20261212).

L1 skip late breaks (signal at/after 11:30) on break and run; L2 take the break side the 10:30 outlook favours; L3 grind-up long when the outlook
says the day's high is more likely than usual still to come. The saved house books, the house statistics (older_years_checks.one,
overnight_busy_quiet.diff_test, target_extender.holm) and the live outlook's own functions (outlook.match / summarise, hr-022). NQ to 2025-05-16;
the sealed year and the live Sim1 rows are not read. The look is logged before any trade result is read.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/statbook/lean_test.py run
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, 'scripts', 'edge_plan')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import outlook as OL  # noqa: E402
import roster_priority as RP  # noqa: E402
import older_years_checks as OYC  # noqa: E402
import overnight_busy_quiet as OBQ  # noqa: E402
import target_extender as TE  # noqa: E402

FAMILY = 'stat_lean_on_trades_20261212'; PREREG = 'docs/STAT_LEAN_ON_TRADES_PREREG_20261212.md'; SCRIPT = 'scripts/statbook/lean_test.py'
OUT = os.path.join(REPO, 'scratch', 'statbook', 'lean_test'); HALF = '2023-01-01'; LATE_MIN = 690; GU_MIN = 631; ALPHA = 0.05
HI = pd.Timestamp('2025-05-16')


def log_look():
    lk = dict(family=FAMILY, dataWindow='NQ 2016-10-07..2025-05-16: saved break-and-run book + grind-up trial trades, 10:30 outlook per day from earlier days',
              kind='EXPLORE', tests=3, label='Row 477: stat book timing / side leans on break and run and grind-up (L1 late skip, L2 outlook side, L3 high still to come)',
              script=SCRIPT, prereg=PREREG, claimSlug=FAMILY, notes=json.dumps(dict(holm=3, one_sided=True)))
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def outlooks(days):
    """The 10:30 outlook for each day (and its previous table day, for the placebo) from table rows strictly before it."""
    T = OL.load_table(); Fa = {f: T['c_' + f].to_numpy() for f in OL.FEATS}; V = {k: T[k].to_numpy(float) for k in list(OL.OUT) + ['more_open', 'more_ib']}
    idx = {d: i for i, d in enumerate(T.trade_date)}; want = set()
    for d in days:
        i = idx.get(pd.Timestamp(d))
        if i is not None: want.add(i); want.add(i - 1) if i > 0 else None
    res = {}
    for i in sorted(want):
        today = {f: int(Fa[f][i]) for f in OL.ORDER['ib']}
        m, used, dropped = OL.match({f: Fa[f][:i] for f in OL.ORDER['ib']}, today, OL.ORDER['ib'])
        pr, bs, nn, _ = OL.summarise({k: v[:i] for k, v in V.items()}, m, 'ib')
        res[T.trade_date.iloc[i]] = dict(brk=pr['brk'], brk_b=bs['brk'], hin=pr['hin'], hin_b=bs['hin'], n=int(m.sum()),
                                         prev=T.trade_date.iloc[i - 1] if i > 0 else None)
    return res


def side_test(usd, fav, days, name):
    usd, fav = np.asarray(usd, float), np.asarray(fav, bool); d = pd.to_datetime(pd.Series(np.asarray(days)))
    t = OBQ.diff_test(usd, fav, ~fav, d.to_numpy()); p1 = t['p_two'] / 2 if t['diff'] > 0 else 1 - t['p_two'] / 2
    hh = (d < pd.Timestamp(HALF)).to_numpy(); yr = d.dt.year.to_numpy()
    halves = [float(usd[fav & m].mean() - usd[~fav & m].mean()) for m in (hh, ~hh)]
    by_year = {int(y): [int((fav & (yr == y)).sum()), int((~fav & (yr == y)).sum()), round(float(usd[fav & (yr == y)].mean() - usd[~fav & (yr == y)].mean()), 1)] for y in sorted(set(yr))}
    return dict(name=name, n_with=int(fav.sum()), n_against=int((~fav).sum()), with_usd=float(usd[fav].mean()), against_usd=float(usd[~fav].mean()), diff=t['diff'], ci90=t['ci90'],
                p_one=float(p1), mde80=t['mde80'], halves=halves, by_year=by_year, all_usd=float(usd.mean()))


def verdict(p_raw, p_holm, halves_on_side):
    if p_holm < ALPHA and halves_on_side: return 'SHOWN'
    return 'LEAN' if (p_raw < ALPHA and halves_on_side) else 'NOT SHOWN'


def et_min(ns):
    et = pd.to_datetime(pd.Series(np.asarray(ns, 'int64')), utc=True).dt.tz_convert('America/New_York'); return (et.dt.hour * 60 + et.dt.minute).to_numpy()


def run():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk): open(mk, 'w').write(str(log_look()))
    look = int(open(mk).read()); print('look', look, flush=True)
    # ---- break and run book
    Z = pd.read_parquet(os.path.join(REPO, 'scratch', 'edge_plan', 'older_years_checks', 'calib_trades_NQ.parquet'))
    Z['day'] = pd.to_datetime(Z.trade_date); assert Z.day.max() <= HI
    Z['etm'] = et_min(Z.ns); Z['x'] = Z.gross / Z.adr - RP.COST / RP.ADR_NOW; Z['usd'] = 2 * RP.ADR_NOW * Z.x
    late = (Z.etm >= LATE_MIN).to_numpy()
    r1 = OYC.one(-Z.x.to_numpy()[late], Z.day.to_numpy()[late], HALF)            # mean of the flipped trades > 0  <=>  late trades lose
    l1 = dict(n_late=int(late.sum()), n_all=int(len(Z)), late_usd=-r1['usd'], ci90=[-r1['ci90'][1], -r1['ci90'][0]], p_one=r1['p_one'], mde80=r1['found_80pct_usd'],
              halves=[-h for h in r1['halves']], by_year={y: [v[0], -v[1]] for y, v in r1['by_year'].items()}, early_usd=float(Z.usd[~late].mean()), all_usd=float(Z.usd.mean()))
    bes = OBQ.diff_test(Z.usd.to_numpy(), late, ~late, Z.day.to_numpy())
    l1['late_minus_early'] = dict(diff=bes['diff'], ci90=bes['ci90'], p_two=bes['p_two'])
    l1['by_cell'] = {c: [int(((Z.cell == c) & late).sum()), round(float(Z.usd[(Z.cell == c) & late].mean()), 2), round(float(Z.usd[(Z.cell == c) & ~late].mean()), 2)] for c in ('IB_BO', 'ON_BO')}
    l1['by_side'] = {('long' if s > 0 else 'short'): [int(((Z.side == s) & late).sum()), round(float(Z.usd[(Z.side == s) & late].mean()), 2)] for s in (1, -1)}
    # ---- grind-up trial trades (the house builder)
    B = RP.bars(); TT, parity = RP.book(B); G = TT[TT.type == 'GU'].copy(); G['etm'] = et_min(G.t_in); G['usd'] = 2 * (G.gross / G.adr * RP.ADR_NOW - RP.COST)
    G = G[(G.etm >= GU_MIN) & (G.day <= HI)].reset_index(drop=True)
    # ---- outlooks
    IB = Z[Z.cell == 'IB_BO'].reset_index(drop=True)
    O = outlooks(list(IB.day) + list(G.day))
    def fav_br(day, side, prev=False):
        o = O.get(pd.Timestamp(day))
        if o is None: return None
        if prev:
            o = O.get(o['prev']) if o['prev'] is not None else None
            if o is None: return None
        j = 1 if side > 0 else 2
        return bool(o['brk'][j] > o['brk_b'][j])
    def fav_gu(day, prev=False):
        o = O.get(pd.Timestamp(day))
        if o is not None and prev: o = O.get(o['prev']) if o['prev'] is not None else None
        return None if o is None or o['hin'] is None else bool(o['hin'] < o['hin_b'])
    IB['fav'] = [fav_br(d, s) for d, s in zip(IB.day, IB.side)]; IB['fav_prev'] = [fav_br(d, s, True) for d, s in zip(IB.day, IB.side)]
    G['fav'] = [fav_gu(d) for d in G.day]; G['fav_prev'] = [fav_gu(d, True) for d in G.day]
    i2 = IB.fav.notna().to_numpy(); i3 = G.fav.notna().to_numpy()
    l2 = side_test(IB.usd[i2], IB.fav[i2].astype(bool), IB.day[i2], 'L2 break side the 10:30 outlook favours'); l2['no_outlook'] = int((~i2).sum())
    l3 = side_test(G.usd[i3], G.fav[i3].astype(bool), G.day[i3], 'L3 grind-up when the high is more likely than usual still to come'); l3['no_outlook'] = int((~i3).sum()); l3['gu_parity'] = parity.get('GU')
    j2 = IB.fav_prev.notna().to_numpy(); j3 = G.fav_prev.notna().to_numpy()
    plc = dict(L2=side_test(IB.usd[j2], IB.fav_prev[j2].astype(bool), IB.day[j2], 'placebo L2 (previous day outlook)'),
               L3=side_test(G.usd[j3], G.fav_prev[j3].astype(bool), G.day[j3], 'placebo L3 (previous day outlook)'))
    hp = TE.holm([l1['p_one'], l2['p_one'], l3['p_one']])
    l1['holm'], l2['holm'], l3['holm'] = hp
    l1['verdict'] = verdict(l1['p_one'], hp[0], all(h < 0 for h in l1['halves']))
    l2['verdict'] = verdict(l2['p_one'], hp[1], all(h > 0 for h in l2['halves']))
    l3['verdict'] = verdict(l3['p_one'], hp[2], all(h > 0 for h in l3['halves']))
    # ---- independent recount of 200 trades' flags from raw fields
    from zoneinfo import ZoneInfo
    import datetime as dt
    rs = np.random.default_rng(5).choice(len(Z), 200, replace=False); bad = 0
    for i in rs:
        t = dt.datetime.fromtimestamp(int(Z.ns.iat[i]) / 1e9, tz=ZoneInfo('America/New_York')); bad += int((t.hour * 60 + t.minute >= 690) != late[i])
    res = dict(look=look, L1=l1, L2=l2, L3=l3, placebo=plc, recount_late_mismatch=int(bad))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    IB.to_parquet(os.path.join(OUT, 'br_ib_flags.parquet')); G.to_parquet(os.path.join(OUT, 'gu_flags.parquet'))
    f = lambda v: f'{v:+.2f}'  # noqa: E731
    print(f"L1 late breaks (signal >= 11:30): {l1['n_late']} of {l1['n_all']} trades, {f(l1['late_usd'])} $/trade (90% {l1['ci90'][0]:+.1f} to {l1['ci90'][1]:+.1f}), "
          f"p {l1['p_one']:.4f} Holm {hp[0]:.4f}, halves {l1['halves'][0]:+.1f} / {l1['halves'][1]:+.1f}, sees {l1['mde80']:.0f} -> {l1['verdict']}; earlier trades {f(l1['early_usd'])}, all {f(l1['all_usd'])}")
    print(f"   by cell [n late, late $, earlier $] {l1['by_cell']}; by side {l1['by_side']}; late minus earlier {l1['late_minus_early']['diff']:+.1f} (p {l1['late_minus_early']['p_two']:.3f})")
    print(f"   by year {l1['by_year']}")
    for l in (l2, l3):
        print(f"{l['name']}: with {f(l['with_usd'])} (n {l['n_with']}), against {f(l['against_usd'])} (n {l['n_against']}), diff {f(l['diff'])} (90% {l['ci90'][0]:+.1f} to {l['ci90'][1]:+.1f}), "
              f"p {l['p_one']:.4f} Holm {l['holm']:.4f}, halves {l['halves'][0]:+.1f} / {l['halves'][1]:+.1f}, sees {l['mde80']:.0f} -> {l['verdict']}; no outlook {l['no_outlook']}")
        print(f"   by year [n with, n against, diff] {l['by_year']}")
    for k, p in plc.items(): print(f"placebo {k}: diff {f(p['diff'])} (90% {p['ci90'][0]:+.1f} to {p['ci90'][1]:+.1f}), p_one {p['p_one']:.3f}")
    print('recount mismatches (late flag, 200 trades):', bad, '| GU parity with its saved book:', parity.get('GU'))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: sys.exit('usage: lean_test.py run')
