"""Does the trade-by-trade flow at a liquidity-pull or tell fire say which way the move goes? (register row 311; FROZEN prereg
docs/FIRE_FLOW_DIRECTION_PREREG_20261205.md; family / claim fire_flow_direction_20261205.)
Fires = the 10-year rebuilds of the live detectors (row 248): liquidity pull (VAC_RTH, VAC_GBX) and tell (TELL, book V1). Flow = every trade of
the tick store in 10-second buckets (scratch/edge_plan/stalled_push/s10): net aggressor contracts `sv`, volume, prices. Readings use only
buckets that ended before the fire's second: CUM (net / volume from the session's start), LAST5 (the 5 minutes before), DIV (CUM where it
disagrees with the price change over the same span), POST30 (the 30 seconds after the fire; decision 30 s later). The trade takes the
reading's direction at the open of the first minute bar at or after the decision time, +-0.10 ADR20, 30 minutes (minute bars score it).
Stages: selftest | describe (no outcome: counts, sign balance, a slow recount of the readings) | screen (to 2021-12-31, 12 tests, Holm 0.05,
logs its look first) | confirm (2022-01..2025-05-16, survivors only, its own look).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/fire_flow_direction.py <stage>"""
import argparse
import glob
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, '..', 'msm')))
import level_touches as LT  # noqa: E402
import store  # noqa: E402

C, OV, Q = LT.C, LT.OV, LT.Q
DA = OV.DA
FAMILY = CLAIM = 'fire_flow_direction_20261205'
PREREG = 'docs/FIRE_FLOW_DIRECTION_PREREG_20261205.md'
OUT = os.path.join(OV.ROOT, 'scratch', 'edge_plan', 'fire_flow_direction')
S10 = os.path.join(OV.ROOT, 'scratch', 'edge_plan', 'stalled_push', 's10', 'NQ')
K, HZ, K2, HZ2, B10, NSM, ET = 0.10, 30, 0.25, 120, 10**10, OV.NS, 'America/New_York'
SCREEN_TO, CONFIRM_FROM, END = '2021-12-31', '2022-01-01', '2025-05-16'
UNITS, READS, ALPHA, FLOOR = ['VAC_RTH', 'VAC_GBX', 'TELL'], ['CUM', 'LAST5', 'DIV', 'POST30'], 0.05, 0.05


# ---------------------------------------------------------------- fires, ordinary times, flow (no outcome)
def load_fires():
    V = pd.read_parquet(os.path.join(OV.ROOT, 'scratch', 'vacuum_10y', 'expansion_fires.parquet')); V = V[V.taken & V.live_comparable]
    T = pd.read_parquet(os.path.join(OV.ROOT, 'scratch', 'amt_tell_10y', 'fires_split.parquet')); T = T[(T.book == 'V1') & T.live_comparable]
    F = pd.concat([pd.DataFrame({'date': V.date.astype(str), 'sec': V.bar_end_sec.astype(float), 'dir': V['dir'].astype(int), 'unit': 'VAC_' + V.track.astype(str)}),
                   pd.DataFrame({'date': T.date.astype(str), 'sec': T.sig_end_sec.astype(float), 'dir': T['dir'].astype(int), 'unit': 'TELL'})], ignore_index=True)
    F = F[F.date <= END].reset_index(drop=True); op = {d: store.session_open_utc_us(d) for d in F.date.unique()}
    F['t'] = (F.date.map(op).to_numpy(np.int64) + np.round(F.sec.to_numpy() * 1e6).astype(np.int64)) * 1000
    return F.sort_values('t').reset_index(drop=True)[['unit', 't', 'dir']]


def session_start(t, unit_rth):
    """Start of the span CUM is summed over: 09:30 New York of the fire's day (cash-session units), else the 18:00 that opened its session."""
    et = pd.to_datetime(t, utc=True).tz_convert(ET); day = et.normalize(); eve = np.asarray(et.hour >= 18)
    rth = (day + pd.Timedelta(hours=9, minutes=30)).tz_convert('UTC').as_unit('ns').asi8
    glx = np.where(eve, (day + pd.Timedelta(hours=18)).tz_convert('UTC').as_unit('ns').asi8, (day - pd.Timedelta(hours=6)).tz_convert('UTC').as_unit('ns').asi8)
    return np.where(unit_rth, rth, glx)


def ordinary_times(F):
    """One ordinary time per fire: the same New York clock time on the previous business day, kept if no fire of that unit is within 15 minutes."""
    et = pd.to_datetime(F.t.to_numpy(), utc=True).tz_convert(ET); c = (et - pd.offsets.BDay(1)).tz_convert('UTC').as_unit('ns').asi8; G = F.assign(t=c, dir=0); keep = np.ones(len(G), bool)
    for u in UNITS:
        m = (F.unit == u).to_numpy(); ft = np.sort(F.t.to_numpy()[m]); x = c[m]; i = np.searchsorted(ft, x); lo = np.abs(x - ft[np.clip(i - 1, 0, len(ft) - 1)]); hi = np.abs(ft[np.clip(i, 0, len(ft) - 1)] - x)
        keep[m] = np.minimum(lo, hi) > 15 * NSM
    return G[keep].sort_values('t').reset_index(drop=True)


class Flow:
    def __init__(self, last=END):
        fs = [f for f in sorted(glob.glob(os.path.join(S10, '*.parquet'))) if os.path.basename(f)[:10] <= last]
        D = pd.concat([pd.read_parquet(f, columns=['b', 'open', 'close', 'vol', 'sv', 'code']) for f in fs], ignore_index=True).sort_values('b', kind='stable')
        self.b = D.b.to_numpy(np.int64); self.o = D.open.to_numpy(np.float32); self.c = D.close.to_numpy(np.float32); self.code = D.code.astype('category')
        self.names = np.asarray(self.code.cat.categories); self.cid = self.code.cat.codes.to_numpy(); self.code = None
        self.cs = np.r_[0, np.cumsum(D.sv.to_numpy(np.int64))]; self.cv = np.r_[0, np.cumsum(D.vol.to_numpy(np.int64))]; self.files = len(fs)

    def span(self, ka, kb):
        """Buckets ka <= b < kb: net aggressor contracts, volume, price change (last close - first open), one-contract flag, the contract."""
        ia, ib = np.searchsorted(self.b, ka, 'left'), np.searchsorted(self.b, kb, 'left'); has = ib > ia; ja, jb = np.clip(ia, 0, len(self.b) - 1), np.clip(ib - 1, 0, len(self.b) - 1)
        net = (self.cs[ib] - self.cs[ia]).astype(float); vol = (self.cv[ib] - self.cv[ia]).astype(float); ok = has & (self.cid[ja] == self.cid[jb]) & (vol > 0)
        return np.where(ok, net, np.nan), np.where(ok, vol, np.nan), np.where(ok, self.c[jb].astype(float) - self.o[ja].astype(float), np.nan), self.names[self.cid[jb]]


def readings(E, W):
    """E: unit, t (ns). Adds each reading's share (net / volume), DIV's direction, the decision times and the flow's contract."""
    t = E.t.to_numpy(np.int64); kf = t // B10; k0 = -(-t // B10); ka = -(-session_start(t, (E.unit != 'VAC_GBX').to_numpy()) // B10)
    n, v, px, code = W.span(ka, kf); E = E.assign(CUM=n / v, code=code); E['DIV'] = np.where(np.isfinite(n) & (n * px < 0), np.sign(n), np.nan)
    n, v, _, _ = W.span(kf - 30, kf); E['LAST5'] = n / v
    n, v, _, _ = W.span(k0, k0 + 3); E['POST30'] = n / v; E['t_post'] = (k0 + 3) * B10
    return E


# ---------------------------------------------------------------- the trade (minute bars)
def long_ride(B, adr, dec, k, hz):
    """A LONG from the open of the first minute bar at or after `dec`: ride (+1 target first, -1 stop first, 0 neither), the short's gross points,
    ADR20, trade date and contract of the entry bar; NaN where there is no entry bar or the session is thin."""
    ns = B.ns.to_numpy(); start = -(-dec // NSM) * NSM; i = np.searchsorted(ns, start); ok = (i < len(ns)) & (ns[np.clip(i, 0, len(ns) - 1)] == start); j = np.clip(i, 0, len(ns) - 1)
    ok &= ~B.thin.to_numpy(bool)[j]; td = B.trade_date.to_numpy()[j]; A = np.where(ok, pd.Series(td).map(adr).to_numpy(float), np.nan); entry = np.where(ok, B.open.to_numpy(float)[j], 0.0)
    a, pnl_s, _ = DA.first_passage(B, start, entry, A, horizon=hz, k=k); good = ok & np.isfinite(pnl_s)
    return pd.DataFrame({'ride': np.where(good, -a, np.nan), 'gs': np.where(good, pnl_s + Q.COST, np.nan), 'adr': A, 'trade_date': pd.to_datetime(td), 'contract': B.contract.to_numpy()[j]})


def build(with_outcome):
    """Fires and ordinary times with their readings; with_outcome adds the long rides at both decision times and both trade sizes."""
    F = load_fires(); W = Flow(); E = pd.concat([readings(F, W).assign(kind='fire'), readings(ordinary_times(F), W).assign(kind='ordinary')], ignore_index=True)
    if with_outcome:
        B = OV.frame('NQ', 'calib'); adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float)))
        for tag, dec in (('', E.t.to_numpy(np.int64)), ('_post', E.t_post.to_numpy(np.int64))):
            R = long_ride(B, adr, dec, K, HZ); E['ride' + tag], E['gs' + tag] = R.ride.to_numpy(), R.gs.to_numpy()
            if not tag:
                E['adr'], E['trade_date'], same = R.adr.to_numpy(), R.trade_date.to_numpy(), (R.contract.to_numpy() == E.code.to_numpy())
                E['wide'] = long_ride(B, adr, dec, K2, HZ2).ride.to_numpy()
        E = E[E.ride.notna() & same & (E.adr > 0)].reset_index(drop=True)
    return E


def directed(E, s, post=False):
    """Rows where the direction s is +-1, as trades in that direction."""
    m = np.isfinite(s) & (s != 0) & E['ride_post' if post else 'ride'].notna().to_numpy(); Z = E[m]; d = s[m]; gs = Z['gs_post' if post else 'gs'].to_numpy()
    return pd.DataFrame({'trade_date': Z.trade_date.to_numpy(), 'ride': d * Z['ride_post' if post else 'ride'].to_numpy(), 'gross': np.where(d == -1, gs, -gs), 'adr': Z.adr.to_numpy(), 'wide': d * Z.wide.to_numpy(), 'size': np.abs(Z['size'].to_numpy()) if 'size' in Z else 0.0})


def stat(Z, split=None):
    if len(Z) < 50:
        return dict(n=int(len(Z)))
    p, ci, mde = C.p_two(Z.ride, Z.trade_date); out = dict(n=int(len(Z)), days=int(Z.trade_date.nunique()), effect=float(Z.ride.mean()), p=float(p), ci90=ci, mde=mde, usd=C.usd(Z, 1), wide=float(Z.wide.mean()),
                                                         decided=float((Z.ride != 0).mean()))
    if split is not None:
        h = pd.Timestamp(split); out['halves'] = [float(Z[Z.trade_date <= h].ride.mean()), float(Z[Z.trade_date > h].ride.mean())]
    return out


def reading_dir(X, r):
    return X[r].to_numpy(float) if r == 'DIV' else np.sign(X[r].to_numpy(float))


def analyse(E, lo, hi, tests):
    """Every test in `tests` (unit, reading) on trade dates lo..hi, plus the descriptions."""
    W = E[(E.trade_date >= pd.Timestamp(lo)) & (E.trade_date <= pd.Timestamp(hi))]; mid = W.trade_date.sort_values().iloc[len(W) // 2]; res = {}
    for u in UNITS:
        X, O = W[(W.unit == u) & (W.kind == 'fire')], W[(W.unit == u) & (W.kind == 'ordinary')]
        own = stat(directed(X, X['dir'].to_numpy(float)), mid); res[f'{u}|OWN'] = dict(own, reach_fire=float((X.ride != 0).mean()), reach_ordinary=float((O.ride != 0).mean()), n_ordinary=int(len(O)))
        for r in READS:
            if (u, r) not in tests:
                continue
            s = reading_dir(X, r); post = r == 'POST30'; Z = directed(X.assign(size=X['CUM' if r == 'DIV' else r]), s, post); st = stat(Z, mid)
            if st['n'] >= 50:
                st['top_third'] = float(Z[Z['size'] >= Z['size'].quantile(2 / 3)].ride.mean()); st['ordinary'] = stat(directed(O, reading_dir(O, r), post))
                agree = (s == X['dir'].to_numpy(float)); ownZ = directed(X, np.where(np.isfinite(s) & (s != 0), X['dir'].to_numpy(float), np.nan), post)
                a_m = agree[np.isfinite(s) & (s != 0) & X['ride_post' if post else 'ride'].notna().to_numpy()]; st['own_when_agree'] = [int(a_m.sum()), float(ownZ.ride[a_m].mean())]; st['own_when_disagree'] = [int((~a_m).sum()), float(ownZ.ride[~a_m].mean())]
            res[f'{u}|{r}'] = st
    return res


def show(key, r, extra=''):
    if r.get('n', 0) < 50:
        print(f'{key}: n {r.get("n", 0)} (too few)'); return
    print(f"{key}: n {r['n']} on {r['days']} days, targets minus stops {r['effect']:+.4f} [90% {r['ci90'][0]:+.4f}, {r['ci90'][1]:+.4f}], p {r['p']:.4f}{extra}, MDE {r['mde']:.3f}, halves {r['halves'][0]:+.4f} / {r['halves'][1]:+.4f}, "
          f"dollars {r['usd']:+.2f}, reaches a barrier {r['decided']:.2f}, wide trade (0.25 / 120) {r['wide']:+.4f}")
    if 'ordinary' in r:
        o = r['ordinary']; print(f"   top third by size {r['top_third']:+.4f}; the same reading at ordinary times {o.get('effect', float('nan')):+.4f} (n {o['n']}); the setup's own direction when the flow agrees {r['own_when_agree'][1]:+.4f} (n {r['own_when_agree'][0]}), "
                                 f"when it disagrees {r['own_when_disagree'][1]:+.4f} (n {r['own_when_disagree'][0]})")
    if 'reach_fire' in r:
        print(f"   a 0.10 ADR20 move within 30 minutes follows {r['reach_fire']:.3f} of fires against {r['reach_ordinary']:.3f} of ordinary times (same clock time, previous session; n {r['n_ordinary']})")
    sys.stdout.flush()


def look_once(stage, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{stage}.txt')
    if not os.path.exists(mk):
        win = f'2016-10..{SCREEN_TO}' if stage == 'screen' else f'{CONFIRM_FROM}..{END}'
        lk = dict(family=FAMILY, dataWindow=f'{win} NQ: 10-year liquidity-pull and tell fires (row 248 rebuilds), every-trade flow in 10-s buckets, stitched 1-min bars; own-direction and reach descriptions on 2016-10..{END}', kind='EXPLORE', tests=tests, label=label,
                  script='scripts/edge_plan/fire_flow_direction.py', prereg=PREREG, claimSlug=CLAIM, ref=f'fire_flow_direction_20261205_{stage}1', notes=notes)
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=OV.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']) + '\n')
    print('look', open(mk).read().strip(), flush=True)


# ---------------------------------------------------------------- stages
def slow_reading(t, rth):
    """One fire's readings straight from the day files, by plain filters (the audit of Flow.span)."""
    st = int(session_start(np.array([t]), np.array([rth]))[0]); days = pd.date_range(pd.Timestamp(st, tz='UTC').tz_convert(ET).normalize(), pd.Timestamp(t + 60 * 10**9, tz='UTC').tz_convert(ET).normalize(), freq='D')
    fs = [os.path.join(S10, d.strftime('%Y-%m-%d') + '.parquet') for d in days]; D = pd.concat([pd.read_parquet(f) for f in fs if os.path.exists(f)]).sort_values('b') if any(os.path.exists(f) for f in fs) else pd.DataFrame(columns=['b', 'sv', 'vol', 'open', 'close', 'code'])
    kf, k0, ka = t // B10, -(-t // B10), -(-st // B10); out = {}
    for nm, a, b in (('CUM', ka, kf), ('LAST5', kf - 30, kf), ('POST30', k0, k0 + 3)):
        q = D[(D.b >= a) & (D.b < b)]; good = len(q) and q.code.iloc[0] == q.code.iloc[-1] and q.vol.sum() > 0; out[nm] = float(q.sv.sum() / q.vol.sum()) if good else np.nan
        if nm == 'CUM':
            out['DIV'] = float(np.sign(q.sv.sum())) if (good and q.sv.sum() * (q.close.iloc[-1] - q.open.iloc[0]) < 0) else np.nan
    return out


def describe():
    F = load_fires(); W = Flow(); E = readings(F, W); G = readings(ordinary_times(F), W); d = pd.to_datetime(E.t.to_numpy(), utc=True).tz_convert(ET).strftime('%Y-%m-%d')
    print(f'flow files {W.files}, 10-second buckets {len(W.b):,}; fires to {END}: {len(E)}; ordinary times kept {len(G)}')
    for u in UNITS:
        m = (E.unit == u).to_numpy(); X = E[m]; scr = int((d[m] <= SCREEN_TO).sum())
        print(f"{u}: fires {len(X)} (screen years {scr}, confirm years {len(X) - scr}); setup long {float((X['dir'] == 1).mean()):.3f}")
        for r in READS:
            s = reading_dir(X, r); ok = np.isfinite(s) & (s != 0)
            print(f"   {r:7s} available {float(ok.mean()):.3f}, points up {float((s[ok] > 0).mean()):.3f}, agrees with the setup's direction {float((s[ok] == X['dir'].to_numpy()[ok]).mean()):.3f}")
    S = E.sample(240, random_state=311); bad = 0
    for t, u, a, b, c_, dv in zip(S.t, S.unit, S.CUM, S.LAST5, S.POST30, S.DIV):
        o = slow_reading(int(t), u != 'VAC_GBX'); bad += int(not all((np.isnan(x) and np.isnan(o[k])) or (np.isfinite(x) and np.isfinite(o[k]) and abs(x - o[k]) < 1e-9) for k, x in (('CUM', a), ('LAST5', b), ('POST30', c_), ('DIV', dv))))
    print(f'RECOUNT of the four readings on 240 random fires straight from the day files: {"ALL EQUAL" if bad == 0 else str(bad) + " MISMATCH"}')


def screen():
    tests = [(u, r) for u in UNITS for r in READS]
    look_once('screen', len(tests), 'Row 311 screen: at 10-year liquidity-pull and tell fires, the direction from four every-trade flow readings (session cumulative, last 5 minutes, flow against price, 30 seconds after), +-0.10 ADR20 / 30 min, to 2021-12-31: 12 tests two-sided Holm 0.05; own direction and reach described on all read years',
              {'units': UNITS, 'readings': READS, 'k': K, 'horizon': HZ})
    E = build(True); E.to_parquet(os.path.join(OUT, 'events.parquet')); res = analyse(E, '2016-01-01', SCREEN_TO, set(tests)); keys = [f'{u}|{r}' for u, r in tests if res[f'{u}|{r}'].get('n', 0) >= 50]
    for k, a in zip(keys, C.holm([res[k]['p'] for k in keys])):
        r = res[k]; r['p_holm'] = a; r['survives'] = bool(a < ALPHA and abs(r['effect']) >= FLOOR and r['halves'][0] * r['effect'] > 0 and r['halves'][1] * r['effect'] > 0)
    for u in UNITS:
        print(f'===== {u}, screen years (the setup itself)'); show(f'{u} own direction', res[f'{u}|OWN'])
        for r in READS:
            k = f'{u}|{r}'; show(f'{u} direction from {r}', res[k], f" (Holm {res[k]['p_holm']:.4f})" if 'p_holm' in res[k] else ''); print(f"   -> {'SURVIVES the screen' if res[k].get('survives') else 'does not survive'}")
    allr = analyse(E, '2016-01-01', END, set())
    for u in UNITS:
        o = allr[f'{u}|OWN']; print(f"{u} own direction, all read years to {END}: n {o['n']}, {o['effect']:+.4f} [90% {o['ci90'][0]:+.4f}, {o['ci90'][1]:+.4f}], dollars {o['usd']:+.2f}; a move follows {o['reach_fire']:.3f} of fires against {o['reach_ordinary']:.3f} of ordinary times")
    surv = {k: (1 if res[k]['effect'] > 0 else -1) for k in keys if res[k]['survives']}; print('SURVIVORS: ' + (json.dumps(surv) if surv else 'none'))
    json.dump({'tests': res, 'own_all_years': {u: allr[f'{u}|OWN'] for u in UNITS}, 'survivors': surv}, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=str)


def confirm():
    S = json.load(open(os.path.join(OUT, 'screen.json'))); surv = S['survivors']
    if not surv or os.path.exists(os.path.join(OUT, 'confirm.json')):
        sys.exit('refused: nothing survived the screen, or the confirm years were already read')
    look_once('confirm', len(surv), f'Row 311 confirm: screen survivors {sorted(surv)} on {CONFIRM_FROM}..{END}, one-sided, Holm 0.05', {'survivors': surv})
    E = pd.read_parquet(os.path.join(OUT, 'events.parquet')); res = analyse(E, CONFIRM_FROM, END, {tuple(k.split('|')) for k in surv}); ps = []
    for k, d in surv.items():
        r = res[k]; r['p_one'] = r['p'] / 2 if d * r['effect'] > 0 else 1 - r['p'] / 2; ps.append(r['p_one'])
    for (k, d), a in zip(surv.items(), C.holm(ps)):
        r = res[k]; r['p_holm'] = a; r['verdict'] = 'CONFIRMED' if (a < ALPHA and d * r['effect'] >= FLOOR and (r['usd'] if d > 0 else -r['usd'] - 4.0) > 0) else ('NOT SUPPORTED' if d * r['effect'] <= 0 else 'SAME DIRECTION, UNDER THE BAR')
        show(k, r, f" (one-sided Holm {a:.4f})"); print(f"   -> {r['verdict']} on {CONFIRM_FROM[:4]}-{END[:4]}")
    json.dump({'tests': {k: res[k] for k in surv}}, open(os.path.join(OUT, 'confirm.json'), 'w'), indent=1, default=str)


def selftest():
    good = []; W = object.__new__(Flow); W.b = np.array([10, 11, 12, 14, 15, 16], np.int64); sv = np.array([5, -3, 2, 4, -10, 1], np.int64); vol = np.array([10, 10, 10, 10, 10, 10], np.int64)
    W.o = np.array([100, 101, 100, 102, 103, 99], np.float32); W.c = np.array([101, 100, 102, 103, 99, 100], np.float32); W.names = np.array(['A', 'B']); W.cid = np.array([0, 0, 0, 0, 0, 1]); W.cs = np.r_[0, np.cumsum(sv)]; W.cv = np.r_[0, np.cumsum(vol)]
    n, v, px, code = W.span(np.array([10, 12, 13, 15, 20]), np.array([13, 16, 14, 17, 22]))
    t1 = bool(n[0] == 4 and v[0] == 30 and px[0] == 2 and n[1] == -4 and px[1] == -1 and np.isnan(n[2]) and np.isnan(n[3]) and np.isnan(n[4]) and code[0] == 'A')
    good.append(t1); print(f'S1 span sums on a hand case (net, volume, price change; an empty span and a span across two contracts are refused): {"PASS" if t1 else "FAIL"}')
    t = np.array([pd.Timestamp('2019-03-12 11:15:07', tz=ET).value, pd.Timestamp('2019-03-12 20:00:03', tz=ET).value, pd.Timestamp('2019-03-13 02:00:00', tz=ET).value])
    st = pd.to_datetime(session_start(t, np.array([True, False, False])), utc=True).tz_convert(ET).strftime('%Y-%m-%d %H:%M'); t2 = list(st) == ['2019-03-12 09:30', '2019-03-12 18:00', '2019-03-12 18:00']
    good.append(t2); print(f'S2 the span CUM starts at 09:30 for a cash fire and at the 18:00 that opened the session for an overnight one: {"PASS" if t2 else "FAIL"}')
    F = pd.DataFrame({'unit': 'TELL', 't': [pd.Timestamp('2019-03-13 11:00:00', tz=ET).value, pd.Timestamp('2019-03-12 11:05:00', tz=ET).value, pd.Timestamp('2019-03-18 12:00:00', tz=ET).value], 'dir': 1}); G = ordinary_times(F)
    t3 = bool(len(G) == 2 and set(pd.to_datetime(G.t.to_numpy(), utc=True).tz_convert(ET).strftime('%Y-%m-%d %H:%M')) == {'2019-03-11 11:05', '2019-03-15 12:00'})
    good.append(t3); print(f'S3 ordinary times: same clock time one business day back, dropped when a fire is within 15 minutes: {"PASS" if t3 else "FAIL"}')
    E = pd.DataFrame({'unit': ['VAC_GBX'], 't': np.array([125 * 10**9], np.int64)}); W2 = object.__new__(Flow); W2.b = np.arange(0, 20, dtype=np.int64); s2 = np.r_[np.full(12, 2), -9, 7, 7, 7, 0, 0, 0, 0].astype(np.int64)
    W2.o = np.full(20, 50, np.float32); W2.c = np.r_[np.full(11, 50), 49, np.full(8, 50)].astype(np.float32); W2.names = np.array(['A']); W2.cid = np.zeros(20, int); W2.cs = np.r_[0, np.cumsum(s2)]; W2.cv = np.r_[0, np.cumsum(np.full(20, 10))]
    import fire_flow_direction as me; old = me.session_start; me.session_start = lambda t, r: np.zeros(len(t), np.int64); R = me.readings(E, W2); me.session_start = old
    t4 = bool(abs(R.CUM.iloc[0] - 24 / 120) < 1e-12 and R.DIV.iloc[0] == 1 and abs(R.POST30.iloc[0] - 21 / 30) < 1e-12 and R.t_post.iloc[0] == 16 * B10)
    good.append(t4); print(f'S4 causality on a hand case: a fire at second 125 reads buckets 0-11 only (not its own bucket), the after-fire reading is buckets 13-15, decision at second 160: {"PASS" if t4 else "FAIL"}')
    print('SELFTEST ' + ('PASS' if all(good) else 'FAIL') + f' ({sum(good)}/{len(good)})'); sys.exit(0 if all(good) else 1)


# ---------------------------------------------------------------- Amendment A1: the agree / disagree filter on the unread years
A1_W = {'VAC_RTH': 0.635, 'VAC_GBX': 0.196, 'TELL': 0.169}


def a1_rows(E, lo, hi):
    W = E[(E.kind == 'fire') & (E.trade_date >= pd.Timestamp(lo)) & (E.trade_date <= pd.Timestamp(hi))]; s = np.sign(W.CUM.to_numpy(float)); m = np.isfinite(s) & (s != 0); W = W[m]; d = W['dir'].to_numpy(float)
    return pd.DataFrame({'unit': W.unit.to_numpy(), 'trade_date': W.trade_date.to_numpy(), 'agree': s[m] == d, 'ride': d * W.ride.to_numpy(), 'gross': np.where(d == -1, W.gs.to_numpy(), -W.gs.to_numpy()), 'adr': W.adr.to_numpy()})


def a1_stat(Z):
    g = Z.groupby(['unit', 'agree']).ride.mean(); return float(sum(w * (g.get((u, True), np.nan) - g.get((u, False), np.nan)) for u, w in A1_W.items()))


def a1(stage):
    """stage 'check' = the code on the screen years (already read); 'run' = the unread years, its own look."""
    if stage == 'run':
        if os.path.exists(os.path.join(OUT, 'a1.json')):
            sys.exit('the confirm years were already read for Amendment A1')
        look_once('confirm', 2, f'Row 311 Amendment A1 on {CONFIRM_FROM}..{END}: (A) own-direction ride when the session cumulative flow agrees minus when it disagrees, three units, fixed weights; (B) the overnight pull in its own direction when the flow agrees; one-sided, Holm 0.05', {'amendment': 'A1', 'post_screen': True})
    E = pd.read_parquet(os.path.join(OUT, 'events.parquet')); Z = a1_rows(E, *(('2016-01-01', SCREEN_TO) if stage == 'check' else (CONFIRM_FROM, END))); obs = a1_stat(Z)
    days = Z.trade_date.unique(); idx = {d: q for d, q in Z.groupby('trade_date')}; rng = np.random.default_rng(311_001); bs = []
    for _ in range(2000):
        bs.append(a1_stat(pd.concat([idx[d] for d in rng.choice(days, len(days))], ignore_index=True)))
    bs = np.array(bs); pA = float((bs <= 0).mean()); ciA = [float(np.percentile(bs, 5)), float(np.percentile(bs, 95))]
    Bz = Z[(Z.unit == 'VAC_GBX') & Z.agree]; pB, ciB, _ = OV.p_one(Bz.ride.to_numpy(float), Bz.trade_date); usdB = C.usd(Bz, 1); hA, hB = C.holm([pA, float(pB)])
    print(f"A (the filter): agree minus disagree, weighted {obs:+.4f} [90% {ciA[0]:+.4f}, {ciA[1]:+.4f}], one-sided p {pA:.4f} (Holm {hA:.4f}); by unit: " + ', '.join(
        f"{u} agree {Z[(Z.unit == u) & Z.agree].ride.mean():+.4f} (n {int(((Z.unit == u) & Z.agree).sum())}) / disagree {Z[(Z.unit == u) & ~Z.agree].ride.mean():+.4f} (n {int(((Z.unit == u) & ~Z.agree).sum())})" for u in UNITS))
    print(f"B (overnight pull, own direction, flow agrees): n {len(Bz)}, {Bz.ride.mean():+.4f} [90% {ciB[0]:+.4f}, {ciB[1]:+.4f}], one-sided p {float(pB):.4f} (Holm {hB:.4f}), dollars {usdB:+.2f}")
    vA = 'CONFIRMED' if (hA < ALPHA and obs > 0) else ('NOT SUPPORTED' if obs <= 0 else 'SAME DIRECTION, NOT SHOWN'); vB = 'CONFIRMED' if (hB < ALPHA and Bz.ride.mean() >= FLOOR and usdB > 0) else ('NOT SUPPORTED' if Bz.ride.mean() <= 0 else 'SAME DIRECTION, UNDER THE BAR')
    print(f"   -> A {vA}; B {vB}" + (' (screen years: a code check, not a verdict)' if stage == 'check' else f' on {CONFIRM_FROM[:4]}-{END[:4]}'))
    if stage == 'run':
        json.dump({'A': dict(effect=obs, ci90=ciA, p=pA, p_holm=hA, verdict=vA), 'B': dict(n=int(len(Bz)), effect=float(Bz.ride.mean()), ci90=list(ciB), p=float(pB), p_holm=hB, usd=usdB, verdict=vB)}, open(os.path.join(OUT, 'a1.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'describe', 'screen', 'confirm', 'a1check', 'a1']); a = ap.parse_args()
    {'selftest': selftest, 'describe': describe, 'screen': screen, 'confirm': confirm, 'a1check': lambda: a1('check'), 'a1': lambda: a1('run')}[a.stage]()
