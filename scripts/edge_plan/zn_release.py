"""Does ZN forecast NQ before or after economic releases? (register row 315; FROZEN prereg docs/ZN_RELEASE_PREREG_20261205.md; family /
claim zn_release_20261205). ZN = stitched one-minute bars (signals only); NQ = every trade (fills and rides, row 314's functions).
Stages: selftest | screen (2016-09-09..2021-12-31; logs its look first) | check | confirm (survivors, 2022-01-01..2025-05-16).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/zn_release.py <stage>"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clock_push as C  # noqa: E402
import clock_push_fills as F  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_why as WHY  # noqa: E402

V, OH, US, H = C.V, C.OH, C.US, C.H
FAMILY = CLAIM = 'zn_release_20261205'; PREREG = 'docs/ZN_RELEASE_PREREG_20261205.md'; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'zn_release')
TIMES = {'0830': 510, '1000': 600}; BURST, K, HZ, FLOOR, DEAD, REF = 3.0, 0.10, 30, 0.05, 0.05, 60                  # release minute (ET minutes), marker, ride, floors
TESTS = ('Z1', 'Z2', 'Z3', 'Z4')


def look(stage, tests, label):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{stage}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        win = f'2016-09-09..{C.SCREEN_TO}' if stage not in ('confirm', 'a1confirm') else f'{C.CONFIRM_FROM}..{C.END}'
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{win} ZN stitched 1-min bars (signals) + NQ every trade around 08:30:00 and 10:00:00 ET', kind='EXPLORE', tests=tests, label=label,
                                                 script='scripts/edge_plan/zn_release.py', prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{stage}1', notes=dict(burst=BURST, k=K, horizon_min=HZ)))) + '\n')
    print('look', open(mk).read().strip(), flush=True)


# ---------------------------------------------------------------- signals from minute bars (no NQ outcome)
def at(B, clock, col='close'):
    """One value per trade date: the bar that ENDS at `clock` (ET minutes; the frame's clock is the bar's end)."""
    q = B[B.clock == clock]; return pd.Series(q[col].to_numpy(float), index=pd.to_datetime(q.trade_date.to_numpy()))


def regime(Bz, Bn):
    """Sign of the ZN / NQ correlation of 30-minute moves, 08:00-16:00, over the previous REF sessions (0 inside +-DEAD)."""
    cl = range(480, 961, 30); z = pd.concat([at(Bz, c) for c in cl], axis=1); n = pd.concat([at(Bn, c) for c in cl], axis=1); i = z.index.intersection(n.index)
    rz, rn = np.log(z.loc[i]).diff(axis=1).iloc[:, 1:], np.log(n.loc[i]).diff(axis=1).iloc[:, 1:]; ok = rz.notna() & rn.notna(); rz, rn = rz.where(ok, 0.0), rn.where(ok, 0.0)
    xy, xx, yy = ((a * b).sum(axis=1).rolling(REF, min_periods=30).sum().shift(1) for a, b in ((rz, rn), (rz, rz), (rn, rn))); corr = xy / np.sqrt(xx * yy)
    return corr, pd.Series(np.where(corr.abs() >= DEAD, np.sign(corr), 0.0), index=i)


def signals():
    Bz, Bn = V.frame('ZN', 'calib'), V.frame('NQ', 'calib'); corr, sg = regime(Bz, Bn); E = V.table(Bn, 599, 'er'); rows = []
    for key, m in TIMES.items():
        vol = at(Bz, m + 1, 'volume'); burst = vol / vol.rolling(REF, min_periods=30).median().shift(1)
        D = pd.DataFrame({'zn_pre': at(Bz, m - 1) - at(Bz, m - 31), 'zn_react': at(Bz, m + 1) - at(Bz, m), 'nq_pre': at(Bn, m - 1) - at(Bn, m - 31), 'zn_burst': burst, 'corr': corr, 'reg': sg}).dropna(subset=['zn_pre', 'zn_react', 'zn_burst', 'reg'])
        D['time'] = key; D['trade_date'] = D.index; rows.append(D.reset_index(drop=True))
    Sg = pd.concat(rows, ignore_index=True).merge(E[['trade_date', 'contract', 'adr']], on='trade_date', how='inner'); Sg['date'] = Sg.trade_date.dt.strftime('%Y-%m-%d'); del Bz, Bn
    return Sg


# ---------------------------------------------------------------- NQ from the trades
def day_worker(a):
    d, con, adr, keys = a; f = os.path.join(C.TICKS, d + '.parquet')
    if not os.path.exists(f) or json.load(open(f.replace('.parquet', '.meta.json'))).get('code') != con:
        return []
    X = pd.read_parquet(f, columns=['ts_us', 'price', 'side']); ts, px, sd = X.ts_us.to_numpy(), X.price.to_numpy(float), X.side.to_numpy()
    if not (np.diff(ts) >= 0).all():
        o = np.argsort(ts, kind='stable'); ts, px, sd = ts[o], px[o], sd[o]
    ib, isl = np.flatnonzero(sd > 0), np.flatnonzero(sd < 0); tb, tsl = ts[ib], ts[isl]; out = []
    for key in keys:
        m = TIMES[key]; t0 = int(pd.Timestamp(f'{d} {m // 60:02d}:{m % 60:02d}:00', tz='America/New_York').value // 1000); r = C.boundary_row(ts, px, tb, ib, tsl, isl, t0)
        if r is None:
            continue
        te, tx = t0 - C.ENTRY_S * US + 250_000, t0 + C.EXIT_S * US + 250_000
        (r['bp250'], r['bn250']), (r['sp250'], r['sn250']) = F.around(tb, ib, px, te), F.around(tsl, isl, px, te)
        (r['xsp250'], r['xsn250']), (r['xlp250'], r['xln250']) = F.around(tb, ib, px, tx), F.around(tsl, isl, px, tx)
        for tag, t in (('b', t0 - C.ENTRY_S * US), ('a', t0 + 60 * US)):                                    # rides: from 10 s before, and from 60 s after
            i0 = int(np.searchsorted(ts, t, 'left')); fp = WHY.fp_ticks(ts, px, i0, t, adr, K, horizon_us=HZ * 60 * US) if i0 < len(ts) and ts[i0] - t <= 5 * US else (np.nan,) * 7
            r[f'{tag}_al'], r[f'{tag}_pl'], r[f'{tag}_as'], r[f'{tag}_ps'] = fp[0], fp[1], fp[2], fp[3]
        r.update(date=d, time=key); out.append(r)
    return out


def build(Sg, lo, hi, tag):
    from multiprocessing import Pool
    q = Sg[(Sg.date >= lo) & (Sg.date <= hi)]; tasks = [(d, g.contract.iloc[0], float(g.adr.iloc[0]), list(g.time)) for d, g in q.groupby('date')]
    with Pool(3) as pool:
        R = [r for day in pool.imap(day_worker, tasks, chunksize=8) for r in day]
    Z = pd.DataFrame(R).merge(q, on=['date', 'time'], how='inner'); Z.to_parquet(os.path.join(OUT, f'rows_{tag}.parquet')); print(f'{tag}: signal rows {len(q)}, with NQ trades {len(Z)}', flush=True)
    return Z


# ---------------------------------------------------------------- the four tests
def jump(Z, side):
    eb, es, xl, xs = F.fills(Z, 250, 'MID'); g = np.where(side > 0, xl - eb, es - xs); return g / Z.adr.to_numpy(float), g


def ride(Z, side, tag):
    return np.where(side > 0, Z[f'{tag}_al'], Z[f'{tag}_as']).astype(float), np.where(side > 0, Z[f'{tag}_pl'], Z[f'{tag}_ps']).astype(float)


def cell(Z, side, kind):
    """kind J = the jump (average fill), B / A = the 30-minute ride from before / after. Returns the statistics of the trades with a side."""
    side = np.asarray(side, float); ok0 = side != 0; Z, side = Z[ok0], side[ok0]
    v, pts = jump(Z, side) if kind == 'J' else ride(Z, side, 'b' if kind == 'B' else 'a'); ok = np.isfinite(v); Z, v, pts = Z[ok], v[ok], pts[ok]
    if len(Z) < 30:
        return dict(n=int(len(Z)), p=1.0, effect=np.nan, usd=np.nan, halves=[np.nan, np.nan])
    p, ci, _ = V.p_one(v, Z.trade_date.to_numpy()); mid = Z.date.to_numpy() <= sorted(Z.date)[len(Z) // 2]
    usd = float(2 * ((pts / Z.adr.to_numpy(float)).mean() * C.ADRS[0] - C.COMM))
    return dict(n=int(len(Z)), effect=float(v.mean()), ci90=ci, p=p, usd=usd, won=int((v > 0).sum()), lost=int((v < 0).sum()), halves=[float(v[mid].mean()), float(v[~mid].mean())])


def sides(Z):
    rel = (Z.zn_burst >= BURST).to_numpy(); zb = np.sign(Z.zn_pre.to_numpy()) * Z.reg.to_numpy(); za = np.sign(Z.zn_react.to_numpy()) * Z.reg.to_numpy()
    nb = np.sign(Z.nq_pre.to_numpy()); na = np.sign((Z.m60 - Z.p0).to_numpy())                                # NQ's own pre-release move and first minute
    return rel, zb, za, nb, na


def tests(Z):
    rel, zb, za, nb, na = sides(Z)
    return {'Z1': cell(Z, np.where(rel, zb, 0), 'J'), 'Z2': cell(Z, np.where(rel, zb, 0), 'B'), 'Z3': cell(Z, np.where(rel, za, 0), 'A'), 'Z4': cell(Z, np.where(rel & (na == -za), za, 0), 'A')}


def show(name, r, kind):
    if not np.isfinite(r.get('effect', np.nan)):
        return print(f'{name}: n {r["n"]} (too few)')
    u = '% of ADR20' if kind == 'J' else 'targets minus stops'; k = 100 if kind == 'J' else 1
    print(f"{name}: n {r['n']} | {k * r['effect']:+.3f} {u} [90% {k * r['ci90'][0]:+.3f}, {k * r['ci90'][1]:+.3f}] one-sided p {r['p']:.4f} | won / lost {r['won']} / {r['lost']} | $ per MNQ at ADR 637.9 {r['usd']:+.2f} | halves {k * r['halves'][0]:+.3f} / {k * r['halves'][1]:+.3f}", flush=True)


KIND = {'Z1': 'J', 'Z2': 'B', 'Z3': 'A', 'Z4': 'A'}
LABEL = {'Z1': 'Z1 ZN BEFORE -> the jump (release days)', 'Z2': 'Z2 ZN BEFORE -> next 30 min (release days)', 'Z3': 'Z3 ZN AFTER -> next 30 min (release days)', 'Z4': 'Z4 ZN AFTER when NQ first minute disagrees'}


def described(Z):
    rel, zb, za, nb, na = sides(Z); allz = np.ones(len(Z), bool)
    for lab, m in (('release days', rel), ('ALL days', allz)):
        show(f'   NQ own pre-release move -> the jump, {lab}', cell(Z, np.where(m, nb, 0), 'J'), 'J'); show(f'   NQ own pre-release move -> next 30 min, {lab}', cell(Z, np.where(m, nb, 0), 'B'), 'B')
    show('   ZN BEFORE -> the jump, ALL days', cell(Z, zb, 'J'), 'J'); show('   ZN BEFORE -> next 30 min, ALL days', cell(Z, zb, 'B'), 'B')
    show('   NQ own first minute -> next 30 min, release days (momentum control for Z3)', cell(Z, np.where(rel, na, 0), 'A'), 'A')
    show('   ZN and NQ pre-release moves DISAGREE, ZN side -> next 30 min, release days', cell(Z, np.where(rel & (nb == -zb), zb, 0), 'B'), 'B')
    for key in TIMES:
        t = (Z.time == key).to_numpy(); show(f'   {key}: ZN BEFORE -> next 30 min', cell(Z, np.where(rel & t, zb, 0), 'B'), 'B'); show(f'   {key}: ZN AFTER -> next 30 min', cell(Z, np.where(rel & t, za, 0), 'A'), 'A')
    for lab, s in (('bonds and stocks moving together', 1), ('moving opposite', -1)):
        t = (Z.reg == s).to_numpy(); show(f'   regime {lab}: ZN BEFORE -> next 30 min', cell(Z, np.where(rel & t, zb, 0), 'B'), 'B'); show(f'   regime {lab}: ZN AFTER -> next 30 min', cell(Z, np.where(rel & t, za, 0), 'A'), 'A')
    print(f"   release days {int(rel.sum())} of {len(Z)} rows (08:30 {int((rel & (Z.time == '0830')).sum())}, 10:00 {int((rel & (Z.time == '1000')).sum())}); regime together {int((Z.reg == 1).sum())}, opposite {int((Z.reg == -1).sum())}, none {int((Z.reg == 0).sum())}")


def screen():
    look('screen', 4 + 16, 'Row 315 screen: ZN before / after 08:30 and 10:00 releases as a forecast for NQ (four counted tests, Holm 0.10; controls described)')
    Z = build(signals(), '2016-09-09', C.SCREEN_TO, 'screen'); R = tests(Z); adj = C.holm([R[k]['p'] for k in TESTS]); res = {}
    for k, a in zip(TESTS, adj):
        r = R[k]; ok = bool(np.isfinite(r.get('effect', np.nan)) and a < 0.10 and min(r['halves']) > 0 and (r['usd'] > 0 if KIND[k] == 'J' else r['effect'] >= FLOOR)); r['holm'] = a; r['survives'] = ok; res[k] = r
        show(LABEL[k], r, KIND[k]); print(f"   Holm p {a:.4f} -> {'SURVIVES the screen' if ok else 'does not survive'}")
    print('--- described (screen years)'); described(Z); json.dump(res, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=float)


def confirm(dry=False):
    res = json.load(open(os.path.join(OUT, 'screen.json'))); keep = [k for k in TESTS if res[k].get('survives')]
    if dry:
        Z = pd.read_parquet(os.path.join(OUT, 'rows_screen.parquet')); keep = keep or list(TESTS); print('CHECK on the screen years (no new read); tests', keep)
    elif not keep:
        return print('no test survived the screen; the later years stay unread')
    else:
        look('confirm', len(keep), f'Row 315 confirm: {keep} on {C.CONFIRM_FROM}..{C.END}'); Z = build(signals(), C.CONFIRM_FROM, C.END, 'confirm')
    R = tests(Z); adj = C.holm([R[k]['p'] for k in keep])
    for k, a in zip(keep, adj):
        r = R[k]; ok = bool(np.isfinite(r.get('effect', np.nan)) and a < 0.05 and (r['usd'] > 0 if KIND[k] == 'J' else r['effect'] >= FLOOR)); show(LABEL[k], r, KIND[k]); print(f"   Holm p {a:.4f} -> {'CONFIRMED' if ok else 'NOT SUPPORTED'}")
    if not dry:
        print('--- described (later years)'); described(Z)


def a1(dry=False):
    """Amendment A1: NQ's own first minute -> its next 30 minutes on release days. dry = the same path on the screen rows (no new read)."""
    if dry:
        Z = pd.read_parquet(os.path.join(OUT, 'rows_screen.parquet')); print('CHECK on the screen years (no new read)')
    else:
        look('a1confirm', 1, f'Row 315 Amendment A1: NQ own first minute -> next 30 minutes on release days, {C.CONFIRM_FROM}..{C.END}, one test'); Z = build(signals(), C.CONFIRM_FROM, C.END, 'confirm')
    rel, zb, za, nb, na = sides(Z); r = cell(Z, np.where(rel, na, 0), 'A'); show('M1 NQ own first minute -> next 30 min, release days', r, 'A')
    print('   ->', 'CONFIRMED' if (r['p'] < 0.05 and r['effect'] >= FLOOR) else 'NOT SUPPORTED', f"| one more tick each way: ${r['usd'] - 1:+.2f} per MNQ at ADR 637.9")
    for key in TIMES:
        show(f'   {key}', cell(Z, np.where(rel & (Z.time == key).to_numpy(), na, 0), 'A'), 'A')
    show('   ZN agrees with NQ first minute', cell(Z, np.where(rel & (za == na), na, 0), 'A'), 'A'); show('   ZN disagrees', cell(Z, np.where(rel & (za == -na), na, 0), 'A'), 'A')
    show('   NOT a release day (same trade, for contrast)', cell(Z, np.where(~rel, na, 0), 'A'), 'A')
    yr = pd.to_datetime(Z.date).dt.year.to_numpy(); out = []
    for y in sorted(set(yr)):
        c = cell(Z, np.where(rel & (yr == y), na, 0), 'A'); v, _ = ride(Z[rel & (yr == y)], na[rel & (yr == y)], 'a'); out.append(f"{y}: n {int(np.isfinite(v).sum())}, {np.nanmean(v):+.3f}" + (f", ${c['usd']:+.1f}" if np.isfinite(c.get('usd', np.nan)) else ''))
    print('   by year [n, targets minus stops, $ at ADR 637.9]: ' + ' | '.join(out), flush=True)
    json.dump(r, open(os.path.join(OUT, 'a1_check.json' if dry else 'a1_confirm.json'), 'w'), indent=1, default=float)


def selftest():
    d = pd.date_range('2020-01-01', periods=120, freq='B'); rng = np.random.default_rng(1); rows = []
    for i, t in enumerate(d):
        base = 100.0
        for c in range(480, 961, 30):
            base += rng.normal(); rows.append((t, c, base, -base))
    B = pd.DataFrame(rows, columns=['trade_date', 'clock', 'close', 'neg']); Bn = B.assign(close=B.neg + 300)
    corr, sg = regime(B, Bn); assert (sg.iloc[40:] == -1).all() and np.isnan(corr.iloc[0]), (corr.tail(3), sg.tail(3))            # mirror-image moves -> opposite regime, nothing before 30 sessions
    Z = pd.DataFrame({'bp250': [100.0], 'bn250': [100.5], 'sp250': [99.75], 'sn250': [100.25], 'xlp250': [103.0], 'xln250': [103.5], 'xsp250': [103.25], 'xsn250': [103.75], 'adr': [200.0]})
    x, g = jump(Z, np.array([1.0])); assert g[0] == 103.25 - 100.25 and abs(x[0] - 3.0 / 200) < 1e-12; x, g = jump(Z, np.array([-1.0])); assert g[0] == 100.0 - 103.5
    print('selftest ok: mirror-image ZN / NQ moves give the opposite regime; the jump is priced at the average of the trades before and after the order')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'screen', 'check', 'confirm', 'a1check', 'a1']); a = ap.parse_args()
    {'selftest': selftest, 'screen': screen, 'check': lambda: confirm(True), 'confirm': confirm, 'a1check': lambda: a1(True), 'a1': a1}[a.stage]()
