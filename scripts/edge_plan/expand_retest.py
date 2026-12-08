"""Register row 386 (family expand_retest_20261207, three counted tests; plan docs/EXPAND_RETEST_PREREG_20261207.md). The user 2026-12-07: "The expand gauge is interesting",
"combine it with vwap mean reversion ... Maybe wait for a break and retest before getting in". NQ 2017-01-01..2025-05-16, the Expand gauge rebuilt by the live function
(expand_gauge_hist.py), the saved break and run book (BRK:IB_BO + BRK:ON_BO) and row 381's saved fade books.
  T1  break and run entered on a RETEST (limit at the broken edge for 30 minutes, traded through by a tick) against its market entry: dollars a day
  T2  break and run as it is: HIGH on an active base at entry against every other labelled reading, dollars a trade
  T3  the 26 cash fade books: quiet / normal readings minus elevated / high, in the rule's own spread (row 381's pooled gap)
Two-sided, Holm 0.10, 21-day blocks. Stages: selftest | run (logs ONE look first, hr-023; the market-entry walk must reproduce the saved book before anything is compared)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/expand_retest.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts')):
    sys.path.insert(0, _p)
import edge_rotation as ER  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import vix_gamma_sizing as VG  # noqa: E402
from edge_rotation_vault import family_of  # noqa: E402

L, V = ER.L, ER.AC.L.V
OUT = os.path.join(ER.EP, 'expand_retest'); GAUGE = os.path.join(ER.EP, 'expand_gauge', 'expand_NQ.parquet')
FAMILY = CLAIM = 'expand_retest_20261207'; PREREG = 'docs/EXPAND_RETEST_PREREG_20261207.md'
USE_FROM, SPLIT, WAIT, MIN, BLOCK, N_BOOT = '2017-01-01', '2021-01-01', 30, 60_000_000_000, 21, 2000
MULT, COST = 2 * ER.ADR_FULL_NOW, 3.0
VWAP_BOOKS = ('GL2:GVWAP_C', 'GL2:GVWAP_O', 'GL2:MVWAP_C', 'GL2:MVWAP_O', 'GL2:VWAP_RECLAIM', 'GL2:WVWAP_C', 'GL2:WVWAP_O')


def retest(ns, o, h, l, c, E, f=GBR.F, wait=WAIT, tick=None):
    """The retest arm. Returns per event: fill (bool), entry, code, gross, risk, wait_bars. Limit at the broken edge from the bar after the break bar for `wait` bars; filled at the
    bar's open if it opens beyond the edge, else at the edge if the bar trades THROUGH it by a tick. Then the trade's own rule from the new entry (target = the distance to the far
    edge beyond the entry, stop = f of it, tick grid, out at the event's end). On an intrabar fill the stop counts on the fill bar, the target does not."""
    tick = GBR.TICK if tick is None else tick; a = np.searchsorted(ns, E.ns.to_numpy()) + 1; b = np.searchsorted(ns, E.end_ns.to_numpy()) + 1; n_ev = len(E)
    fill = np.zeros(n_ev, bool); entry, code, gross, risk, wb = (np.full(n_ev, np.nan) for _ in range(5)); dd, HH, LL = E.d.to_numpy(), E.H.to_numpy(), E.L.to_numpy()
    for n in range(n_ev):
        i0, i1 = a[n], b[n]; side = -int(dd[n]); edge, far = (HH[n], LL[n]) if side == 1 else (LL[n], HH[n])
        if i0 >= i1:
            continue
        j, e, intrabar = -1, np.nan, False
        for k in range(i0, min(i0 + wait, i1)):
            if side * (o[k] - edge) < 0:
                j, e = k, float(o[k]); break
            if (l[k] <= edge - tick) if side == 1 else (h[k] >= edge + tick):
                j, e, intrabar = k, float(edge), True; break
        if j < 0:
            continue
        D = side * (e - far)
        if D <= 0:
            continue
        tg = GBR.grid(e + side * D, side == 1); stp = GBR.grid(e - side * f * D, side != 1)
        hs = (l[j:i1] <= stp) if side == 1 else (h[j:i1] >= stp); ht = ((h[j:i1] >= tg) if side == 1 else (l[j:i1] <= tg)).copy()
        if intrabar:
            ht[0] = False
        fs, ft = (int(np.argmax(hs)) if hs.any() else GBR.BIG), (int(np.argmax(ht)) if ht.any() else GBR.BIG)
        if fs <= ft and fs < GBR.BIG:
            cd = -1; px = stp if (fs == 0 and intrabar) else (min(stp, o[j + fs]) if side == 1 else max(stp, o[j + fs]))
        elif ft < fs:
            cd = 1; px = max(tg, o[j + ft]) if side == 1 else min(tg, o[j + ft])
        else:
            cd = 0; px = c[i1 - 1]
        fill[n], entry[n], code[n], gross[n], risk[n], wb[n] = True, e, cd, side * (px - e), abs(e - stp), j - i0
    return fill, entry, code, gross, risk, wb


def reading_at(G_ns, t):
    """Index of the gauge bar closed before time t (bar start <= floor(t) - 1 min, at most 5 minutes stale), or -1."""
    q = (np.asarray(t, np.int64) // MIN) * MIN - MIN; i = np.searchsorted(G_ns, q, side='right') - 1
    return np.where((i >= 0) & (q - G_ns[np.clip(i, 0, None)] <= 5 * MIN), i, -1)


def day_diff(v1, v0, n_days_block=BLOCK, seed=0, days=None, split=None):
    """Mean of v1 minus mean of v0 where both are per-day (sum, count) pairs: returns point, p two-sided, 90% range, se, halves. v = (sum array, count array) over ordered days."""
    (s1, c1), (s0, c0) = v1, v0; T = len(s1); f = lambda idx: s1[idx].sum() / max(c1[idx].sum(), 1e-12) - s0[idx].sum() / max(c0[idx].sum(), 1e-12)   # noqa: E731
    pt = f(np.arange(T)); rng = np.random.default_rng(seed); bs = np.array([f(ER.blocks(T, n_days_block, rng)) for _ in range(N_BOOT)])
    p = max(float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean()))), 2.0 / N_BOOT); out = dict(diff=round(float(pt), 3), p_two=round(p, 4), se=round(float(bs.std()), 3), ci90=[round(float(np.percentile(bs, 5)), 3), round(float(np.percentile(bs, 95)), 3)])
    if days is not None:
        hmask = np.asarray(days < pd.Timestamp(split)); out['halves'] = [round(float(f(np.flatnonzero(hmask))), 3), round(float(f(np.flatnonzero(~hmask))), 3)]
    return out


def per_day(day_idx, T, val, mask):
    return np.bincount(day_idx[mask], val[mask], T), np.bincount(day_idx[mask], minlength=T).astype(float)


def selftest():
    ok = []; ns = np.arange(40, dtype=np.int64) * MIN; z = np.full(40, 100.0)
    # long break of H = 100 (L = 90): break bar 0; bar 1 opens 102, bar 3 dips to 99.5 (through the edge), later runs to 110 = edge + (100 - 90)
    o, h, l, c = z + 2, z + 3, z + 1.5, z + 2; l = l.copy(); h = h.copy(); l[3] = 99.5; h[10] = 111.0
    E = pd.DataFrame({'ns': [ns[0]], 'end_ns': [ns[30]], 'd': [-1], 'H': [100.0], 'L': [90.0]}); f_, e_, cd, g, r, w = retest(ns, o, h, l, c, E, tick=0.25)
    ok.append(('a dip through the edge fills at the edge, target = the range beyond it', bool(f_[0] and e_[0] == 100.0 and cd[0] == 1 and g[0] == 10.0 and r[0] == 2.5 and w[0] == 2)))
    l2 = z + 1.5; f2 = retest(ns, o, h, l2, c, E, tick=0.25)[0]; ok.append(('no retest, no trade', bool(not f2[0])))
    l3 = l.copy(); l3[3] = 100.0; ok.append(('a touch without trading through does not fill', bool(not retest(ns, o, h, l3, c, E, tick=0.25)[0][0])))
    l4 = l.copy(); l4[3] = 97.0; r4 = retest(ns, o, h, l4, c, E, tick=0.25); ok.append(('stop inside the fill bar counts, at the stop price', bool(r4[2][0] == -1 and r4[3][0] == -2.5)))
    G = np.arange(10, dtype=np.int64) * MIN; ok.append(('reading = the bar closed before the entry', int(reading_at(G, np.array([5 * MIN + 7]))[0]) == 4))
    rng = np.random.default_rng(2); T = 800; c1 = np.ones(T); s1 = rng.normal(5, 20, T); s0 = rng.normal(0, 20, T); d = day_diff((s1, c1), (s0, c1), seed=1)
    ok.append(('a planted 5-dollar difference sits inside its range', d['ci90'][0] < 5 < d['ci90'][1]))
    for n_, g_ in ok:
        print('PASS' if g_ else 'FAIL', n_)
    sys.exit(0 if all(g_ for _, g_ in ok) else 1)


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'; assert os.path.exists(GAUGE), 'build the gauge first'
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=FAMILY, dataWindow=f'{USE_FROM}..{ER.HI} NQ: saved break and run book re-entered on a retest (calib bars), row 381 saved fade books, the Expand gauge rebuilt by the live function',
                             kind='EXPLORE', tests=3, script='scripts/edge_plan/expand_retest.py', prereg=PREREG, claimSlug=CLAIM, ref='register row 386',
                             label="row 386: break and run on a retest entry against its market entry; break and run and the cash fades by the Expand gauge (the user's ideas); two-sided, Holm 0.10",
                             notes={'reads': 'break_more_trades BASE_with (IB_BO, ON_BO); row 381 saved books; calib NQ minutes; expand_NQ.parquet'}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(mk, 'w').write(str(lk))
    E = pd.read_parquet(os.path.join(ER.EP, 'break_more_trades', 'trades_NQ_BASE_with.parquet')); E = E[E.cell.isin(['IB_BO', 'ON_BO'])].sort_values('ns').reset_index(drop=True)
    B = V.frame('NQ', 'calib'); ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close'))
    Z = GBR.trades(B, E[['cell', 'edge', 'trade_date', 'ns', 'end_ns', 'H', 'L', 'W', 'adr', 'd', 'm', 'contract']], GBR.F, True)
    assert len(Z) == len(E) and np.allclose(Z.entry, E.entry) and np.array_equal(Z.code, E.code) and np.allclose(Z.gross, E.gross), 'the market-entry walk does not reproduce the saved book'
    print('look', open(mk).read().strip(), '| parity: the market-entry walk reproduces all', len(E), 'saved trades', flush=True)
    fill, e_r, cd_r, g_r, rk_r, wb = retest(ns, o, h, l, c, E); e_ns = ns[np.searchsorted(ns, E.ns.to_numpy()) + 1]; del B
    G = pd.read_parquet(GAUGE); gi = reading_at(G.ns.to_numpy(), e_ns); bucket = np.where(gi >= 0, G.bucket.to_numpy()[gi], np.nan); active = np.where(gi >= 0, G.active.to_numpy()[gi], np.nan)
    bphone = np.where(gi >= 0, G.bucket_phone.to_numpy()[gi], np.nan); aphone = np.where(gi >= 0, G.active_phone.to_numpy()[gi], np.nan)
    use = (E.trade_date >= pd.Timestamp(USE_FROM)).to_numpy(); adr = E.adr.to_numpy(float); usd_m = E.gross.to_numpy(float) / adr * MULT - COST
    usd_r = np.where(fill, np.nan_to_num(g_r) / adr * MULT - COST, 0.0); kk = np.where(fill, E.risk.to_numpy(float) / np.where(fill, rk_r, 1.0), 0.0); usd_rk = np.where(fill, kk * (np.nan_to_num(g_r) / adr * MULT - COST), 0.0)
    days = pd.DatetimeIndex(sorted(E.trade_date[use].unique())); di = np.searchsorted(days.values, E.trade_date.to_numpy()); T = len(days); ones = np.ones(T)
    sm, _ = per_day(di, T, usd_m, use); sr, _ = per_day(di, T, usd_r, use); srk, _ = per_day(di, T, usd_rk, use)
    res = {'window': [USE_FROM, ER.HI], 'break_trades': int(use.sum()), 'days': T, 'counted': {}, 'described': {}}
    t1 = day_diff((sr, ones), (sm, ones), seed=386_001, days=days, split=SPLIT); t1['market_usd_per_day'] = round(float(sm.mean()), 2); t1['retest_usd_per_day'] = round(float(sr.mean()), 2); res['counted']['T1 retest minus market, dollars a day'] = t1
    lab = use & np.isfinite(bucket) & np.isfinite(active); hi = lab & (bucket == 4) & (active == 1); ot = lab & ~hi
    t2 = day_diff(per_day(di, T, usd_m, hi), per_day(di, T, usd_m, ot), seed=386_002, days=days, split=SPLIT); t2.update(high_active_usd=round(float(usd_m[hi].mean()), 2), other_usd=round(float(usd_m[ot].mean()), 2), n_high_active=int(hi.sum()), n_other=int(ot.sum()))
    res['counted']['T2 break and run, HIGH on active base minus the rest, dollars a trade'] = t2
    # T3: the fade books by the gauge at entry
    lib = ER.library(); names, ldays, Zl, Nl, Ul, tr = ER.panel(lib); Gn, Gb = G.ns.to_numpy(), G.bucket.to_numpy(); keep = np.asarray(ldays >= pd.Timestamp(USE_FROM)); R, TT = len(names), len(ldays)
    Zq, Nq, Zh, Nh, Uq, Uh = (np.zeros((R, TT)) for _ in range(6)); bk_all = {}
    for r, n in enumerate(names):
        t, z, e, _ = tr[n]; i = reading_at(Gn, e); bk = np.where(i >= 0, Gb[i], np.nan); u = (lib[n].x * lib[n].mult - COST).to_numpy(float); q = np.isfinite(bk) & (bk <= 2) & keep[t]; hh = np.isfinite(bk) & (bk >= 3) & keep[t]
        np.add.at(Zq[r], t[q], z[q]); np.add.at(Nq[r], t[q], 1.0); np.add.at(Zh[r], t[hh], z[hh]); np.add.at(Nh[r], t[hh], 1.0); np.add.at(Uq[r], t[q], u[q]); np.add.at(Uh[r], t[hh], u[hh]); bk_all[n] = None
    fam = np.array([family_of(n) for n in names]); rows = lambda m: np.flatnonzero(m)                                                # noqa: E731
    arr = lambda idx: (Zq[idx], Nq[idx], Zh[idx], Nh[idx])                                                                           # noqa: E731
    usd2 = lambda idx: dict(quiet_normal_usd=round(float(Uq[idx].sum() / max(Nq[idx].sum(), 1)), 2), elevated_high_usd=round(float(Uh[idx].sum() / max(Nh[idx].sum(), 1)), 2))   # noqa: E731
    cf = rows(fam == 'cash fades and levels'); t3 = VG.one(arr(cf), ldays, 386_003); t3.pop('usd_gap'); t3.update(usd2(cf)); t3['quiet_trades'], t3['high_trades'] = t3.pop('top_trades'), t3.pop('bottom_trades')
    res['counted']['T3 cash fades, quiet / normal minus elevated / high, rule spread'] = t3
    keys = list(res['counted']); adj = VG.holm(np.array([res['counted'][k]['p_two'] for k in keys]))
    for k, a_ in zip(keys, adj):
        r_ = res['counted'][k]; g_ = r_.get('diff', r_.get('gap_sd_units')); r_['p_holm'] = round(float(a_), 4); r_['verdict'] = ER.verdict(g_, r_['p_two'], a_, r_['halves'])
    # described
    win = (E.gross > 0).to_numpy(); D = res['described']
    D['retest'] = dict(share_filled=round(float(fill[use].mean()), 3), share_of_winning_breaks_that_retest=round(float(fill[use & win].mean()), 3), share_of_losing_breaks_that_retest=round(float(fill[use & ~win].mean()), 3),
                       market_usd_per_trade=round(float(usd_m[use].mean()), 2), market_winrate=round(float(win[use].mean()), 3), retest_usd_per_filled_trade=round(float(usd_r[use & fill].mean()), 2),
                       retest_winrate=round(float((g_r[use & fill] > 0).mean()), 3), market_usd_on_breaks_that_retest=round(float(usd_m[use & fill].mean()), 2), market_usd_on_breaks_that_do_not=round(float(usd_m[use & ~fill].mean()), 2),
                       median_wait_bars=float(np.nanmedian(wb[use & fill])), median_risk_pts_market=float(np.median(E.risk[use])), median_risk_pts_retest=float(np.nanmedian(rk_r[use & fill])),
                       equal_risk_retest_usd_per_day=round(float(srk.mean()), 2), equal_risk_minus_market=day_diff((srk, ones), (sm, ones), seed=386_011, days=days, split=SPLIT),
                       by_cell={cl: dict(market=round(float(usd_m[use & (E.cell == cl).to_numpy()].mean()), 2), retest_per_event=round(float(usd_r[use & (E.cell == cl).to_numpy()].mean()), 2)) for cl in ('IB_BO', 'ON_BO')})
    D['T2 by bucket'] = {VG_B: dict(usd=round(float(usd_m[lab & (bucket == b_)].mean()), 2), n=int((lab & (bucket == b_)).sum())) for b_, VG_B in enumerate(['VERY_QUIET', 'QUIET', 'NORMAL', 'ELEVATED', 'HIGH'])}
    D['T2 active vs quiet base'] = dict(active=round(float(usd_m[lab & (active == 1)].mean()), 2), quiet=round(float(usd_m[lab & (active == 0)].mean()), 2), n_active=int((lab & (active == 1)).sum()))
    lp = use & np.isfinite(bphone) & np.isfinite(aphone); hp = lp & (bphone == 4) & (aphone == 1); D['T2 phone cutoffs'] = dict(high_active_usd=round(float(usd_m[hp].mean()), 2), other_usd=round(float(usd_m[lp & ~hp].mean()), 2), n_high_active=int(hp.sum()))
    D['retest by Expand'] = dict(high_active_retest_per_event=round(float(usd_r[hi].mean()), 2), other_retest_per_event=round(float(usd_r[ot].mean()), 2))
    for nm, idx in (('VWAP-named books', rows(np.isin(names, VWAP_BOOKS))), ('with the move', rows(fam == 'with the move')), ('overnight fades and levels', rows(fam == 'overnight fades and levels'))):
        d_ = VG.one(arr(idx), ldays, 386_020 + len(D)); d_.pop('usd_gap'); d_.update(usd2(idx)); D['T3 ' + nm] = d_
    et = pd.to_datetime(G.ns).dt.tz_localize('UTC').dt.tz_convert('America/New_York'); G['mod'] = (et.dt.hour * 60 + et.dt.minute).to_numpy(); Gu = G[G.ns >= pd.Timestamp(USE_FROM).value]; clock = Gu.groupby('mod').cs.mean()
    pos = pd.Series(np.arange(len(G)), index=G.ns.to_numpy()); path = {}
    for lag in (60, 45, 30, 15, 5, 0):
        q = E.ns.to_numpy()[use] - lag * MIN; ii = pos.reindex(q).to_numpy(); ok = np.isfinite(ii); ii = ii[ok].astype(int)
        path[f'-{lag}'] = dict(excess_vs_same_clock_minute=round(float(np.nanmean(G.cs.to_numpy()[ii] - clock.reindex(G['mod'].to_numpy()[ii]).to_numpy())), 3), n=int(ok.sum()))
    D['gauge level before the break bar (minus the same clock minute on all sessions)'] = path
    json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
