"""Register row 608 (family gold_sweep_tape_20261216; plan docs/GOLD_SWEEP_TAPE_PREREG_20261216.md, frozen 10:02 ET before row 607's result was opened; the user "yes run it").
At row 607's gold sweeps: T1 = a TapeLens ABSORBED bar on the sweeping side between the poke and the close back inside (the REAL states.classify, time-bar mode);
T2 = cumulative-delta divergence (CVD at the sweep's extreme vs at the bar that made the level). Counted: WITH minus WITHOUT, 2 tests, Holm.
Stages: selftest | parity (the user's 12-15 trade, no outcome) | pick (2012-01-03..2016-09-08 + 2016-09-09..2020-12-31 beside; logs a look) | check --user-go "<words>"
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gold_sweep_tape.py <stage>"""
import hashlib
import json
import os
import sys
from multiprocessing import get_context

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'tape_state'))
import screen_lib as L  # noqa: E402
import gold_level_sweep as G  # noqa: E402
import states as TL  # noqa: E402  (TapeLens's own rules, mirrored line by line in TapeLens.cpp; hr-022)

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'gold_sweep_tape'); SRC = os.path.join(ROOT, 'scratch', 'edge_plan', 'gold_level_sweep')
FAMILY = CLAIM = 'gold_sweep_tape_20261216'
PREREG = 'docs/GOLD_SWEEP_TAPE_PREREG_20261216.md'
WIN = {'pick': ('2012-01-03', '2016-09-08'), 'beside': ('2016-09-09', '2020-12-31'), 'check': ('2021-01-04', '2025-05-16'), 'parity': ('2026-11-02', '2026-12-16')}
HALF = {'pick': '2014-06-01', 'beside': '2019-01-01', 'check': '2023-01-01'}
T2_FAMS = ('PD', 'ON', 'SWING')
WORKERS, CHUNK = 6, 12
NS_MIN = L.MIN


# ---------------------------------------------------------------- bars with buy / sell volume
def load(win):
    a, b = WIN[win]
    if win != 'parity':
        assert pd.Timestamp(b) <= pd.Timestamp('2025-05-16'), 'nothing after 2025-05-16'
    d = pd.read_parquet(os.path.join(G.GC_DIR, 'stitched_1m_GC.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date'],
                        filters=[('trade_date', '>=', pd.Timestamp(a) - pd.Timedelta(days=45)), ('trade_date', '<=', pd.Timestamp(b))]).sort_index()
    cal = pd.read_parquet(os.path.join(G.GC_DIR, 'roll_GC.parquet'), columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date))
    B = L.frame(d, 'GC'); ts = pd.DatetimeIndex(d.index).as_unit('ns').asi8; assert np.array_equal(ts, B.ns.to_numpy()), 'bar order changed'
    B['vol'], B['buy'], B['sell'] = d.volume.to_numpy(np.int64), d.ask_volume.to_numpy(np.int64), d.bid_volume.to_numpy(np.int64)   # ask volume = buyers lifting the offer
    B = B[~B.trade_date.isin(thin)].reset_index(drop=True); B['sid'] = pd.factorize(pd.to_datetime(B.trade_date), sort=True)[0]
    return B


def cvd(B):
    """Running buy minus sell volume, summed bar by bar, restarted at each contract change (engine 1)."""
    dlt = (B.buy - B.sell).to_numpy(np.int64); grp = (B.contract != B.contract.shift()).cumsum().to_numpy()
    return pd.Series(dlt).groupby(grp).cumsum().to_numpy()


def locate(B, ev):
    """For one sweep (a row 607 trade): close-back bar k (the bar before the entry), poke bar j, extreme bar x, and the bar m that made the level
    (= the first bar at the level's price after the last bar beyond it, before the poke). Highs as given; lows mirrored. Returns ints or None."""
    ns = B.ns.to_numpy(); e = int(np.searchsorted(ns, ev['ns_entry'])); assert ns[e] == ev['ns_entry']; k = e - 1
    hi = ev['side'] == 'SHORT'; lv = int(round(ev['level'] / G.TICK)); P = (B.high if hi else -B.low).to_numpy(np.int64); L0 = lv if hi else -lv
    lo_i = int(np.searchsorted(ns, ns[k] - (G.POKE_MIN - 1) * NS_MIN)); w = np.flatnonzero(P[lo_i:k + 1] > L0); j = lo_i + int(w[0])
    x = j + int(np.argmax(P[j:k + 1]))
    above = np.flatnonzero(P[:j] > L0); start = int(above[-1]) + 1 if len(above) else 0
    eq = np.flatnonzero(P[start:j] == L0); m = start + int(eq[0]) if len(eq) else None
    return k, j, x, m


# ---------------------------------------------------------------- T1: TapeLens absorbed bars, the real classify() on each event session plus its 10 prior sessions
def _states_chunk(args):
    """args: (bar dicts of the chunk's sessions plus the 10 sessions before, sids wanted). Returns {bar index: state} for the wanted sessions' bars."""
    series, want = args
    TL.classify(series, 'time')
    return {b['i']: b['st'] for b in series if b['sid'] in want}


def states_for(B, sids):
    """TapeLens state for every bar of the sessions `sids`. classify() ranks a bar against the same slot of the prior D_DAYS sessions (and the last LOOKBACK bars),
    so feeding each chunk with its D_DAYS earlier sessions gives the same states as one pass over all history (the selftest checks this)."""
    sids = sorted(set(int(s) for s in sids)); first = B.groupby('sid').ns.idxmin(); last = B.groupby('sid').ns.idxmax(); jobs = []
    cols = dict(t0=(B.ns.to_numpy() // 1000), c=B.close.to_numpy(), h=B.high.to_numpy(), l=B.low.to_numpy(), vol=B.vol.to_numpy(), buy=B.buy.to_numpy(), sell=B.sell.to_numpy(), sid=B.sid.to_numpy())
    for q in range(0, len(sids), CHUNK):
        part = sids[q:q + CHUNK]; a = first[max(0, part[0] - TL.D_DAYS)]; b = last[part[-1]]
        series = [dict(i=i, t0=int(cols['t0'][i]), c=int(cols['c'][i]), h=int(cols['h'][i]), l=int(cols['l'][i]), vol=int(cols['vol'][i]), buy=int(cols['buy'][i]), sell=int(cols['sell'][i]),
                       sid=int(cols['sid'][i])) for i in range(a, b + 1)]
        jobs.append((series, set(part)))
    out = {}
    with get_context('fork').Pool(WORKERS) as pool:
        for r in pool.imap_unordered(_states_chunk, jobs):
            out.update(r)
    return out


# ---------------------------------------------------------------- readings per event
def readings(B, Z, st=None):
    C = cvd(B); rows = []; sid = B.sid.to_numpy()
    if st is None:
        st = states_for(B, {int(sid[int(np.searchsorted(B.ns.to_numpy(), n)) - 1]) for n in Z.ns_entry})
    for ev in Z.to_dict('records'):
        k, j, x, m = locate(B, ev); want = 3 if ev['side'] == 'SHORT' else -3; s = np.array([st.get(q, 0) for q in range(j, k + 1)])
        t2 = None
        if ev['fam'] in T2_FAMS and m is not None and sid[x] - sid[m] <= G.MAX_AGE and B.contract.iat[m] == B.contract.iat[x]:
            t2 = bool(C[x] <= C[m]) if ev['side'] == 'SHORT' else bool(C[x] >= C[m])
        v = B.vol.to_numpy()[j:k + 1].sum(); df = (B.buy.to_numpy()[j:k + 1].sum() - B.sell.to_numpy()[j:k + 1].sum()) / v if v else 0.0
        rows.append(dict(t1=bool((s == want).any()), n_abs=int((s == want).sum()), t2=t2, poke_dfrac=float(df) * (1 if ev['side'] == 'SHORT' else -1),
                         poke_bars=int(k - j + 1), k=k, j=j, x=x, m=-1 if m is None else m, has_flow=bool(v > 0)))
    return pd.concat([Z.reset_index(drop=True), pd.DataFrame(rows)], axis=1)


def t2_second(B, Z):
    """T2 computed a second way: per-contract numpy cumsum, the making bar found by a forward scan; must equal readings()."""
    out = []; ns = B.ns.to_numpy(); H, Lw = B.high.to_numpy(), B.low.to_numpy(); con = B.contract.to_numpy(); sid = B.sid.to_numpy()
    dl = B.buy.to_numpy() - B.sell.to_numpy(); cum = np.zeros(len(B), np.int64); run = 0
    for i in range(len(B)):
        if i and con[i] != con[i - 1]:
            run = 0
        run += dl[i]; cum[i] = run
    for ev in Z.to_dict('records'):
        k = int(np.searchsorted(ns, ev['ns_entry'])) - 1; hi = ev['side'] == 'SHORT'; lv = int(round(ev['level'] / G.TICK))
        beyond = (lambda i: H[i] > lv) if hi else (lambda i: Lw[i] < lv)  # noqa: E731
        j = next(i for i in range(k - 59, k + 1) if i >= 0 and ns[i] > ns[k] - G.POKE_MIN * NS_MIN and beyond(i))
        x = max(range(j, k + 1), key=lambda i: (H[i], -i)) if hi else min(range(j, k + 1), key=lambda i: (Lw[i], i))
        m = None; i = j - 1
        while i >= 0 and not beyond(i):
            if (H[i] if hi else Lw[i]) == lv:
                m = i
            i -= 1
        if ev['fam'] not in T2_FAMS or m is None or sid[x] - sid[m] > G.MAX_AGE or con[m] != con[x]:
            out.append(None)
        else:
            out.append(bool(cum[x] <= cum[m]) if hi else bool(cum[x] >= cum[m]))
    return out


# ---------------------------------------------------------------- statistics
CF = G.CF


def ms(x, adr):
    return CF.ms(np.asarray(x, float), adr, 'GC')


def test_stats(R, t, win, adr):
    col = t.lower(); S = R[R.has_flow] if t == 'T1' else R[R[col].notna()]; W, O = S[S[col] == True], S[S[col] == False]   # noqa: E712
    if len(W) < 10 or len(O) < 10:
        return dict(test=t, n_with=int(len(W)), n_without=int(len(O)), note='too few')
    dw, do = pd.to_datetime(W.trade_date).to_numpy(), pd.to_datetime(O.trade_date).to_numpy(); p, ci, diff = L.diff_boot(W.R.to_numpy(), dw, O.R.to_numpy(), do)
    one = L.one(W.R.to_numpy(), dw, HALF[win])
    res = dict(test=t, window=win, n_with=int(len(W)), n_without=int(len(O)), share_with=round(len(W) / len(S), 3), diff_adr=round(diff, 4), diff_usd_today=round(diff * adr * G.USD_PT, 2),
               p_one=round(p, 4), ci90=[round(v, 4) for v in ci], with_mean=round(float(one['mean']), 4), with_usd=round(float(one['mean']) * adr * G.USD_PT, 2), with_p=round(float(one['p_one']), 4),
               with_halves=[None if h is None else round(float(h), 4) for h in one['halves']], without_mean=round(float(O.R.mean()), 4),
               with_before_cost=round(float((W.pnl_ticks / W.adr).mean()), 4), without_before_cost=round(float((O.pnl_ticks / O.adr).mean()), 4))
    d = {}
    for f in G.FAMS:
        if (S.fam == f).any():
            d[f'{f}: with / without'] = [ms(W.R[W.fam == f], adr), ms(O.R[O.fam == f], adr)]
    d['highs swept: with / without'] = [ms(W.R[W.side == 'SHORT'], adr), ms(O.R[O.side == 'SHORT'], adr)]
    d['lows swept: with / without'] = [ms(W.R[W.side == 'LONG'], adr), ms(O.R[O.side == 'LONG'], adr)]
    d['pit hours: with / without'] = [ms(W.R[W.pit], adr), ms(O.R[O.pit], adr)]
    d['continuation side: with / without'] = [ms(W.R_ctrl, adr), ms(O.R_ctrl, adr)]
    if t == 'T1':
        for nm, k in (('absorbed bars 1', W.n_abs == 1), ('absorbed bars 2+', W.n_abs >= 2)):
            d[nm] = ms(W.R[k], adr)
        both = S[(S.t1) & (S.t2 == True)]   # noqa: E712
        d['T1 and T2 together'] = ms(both.R, adr)
    q = S.poke_dfrac.quantile([1 / 3, 2 / 3]).to_numpy()
    for nm, k in (('poke delta third 1 (sweeping side least aggressive)', S.poke_dfrac <= q[0]), ('poke delta third 2', (S.poke_dfrac > q[0]) & (S.poke_dfrac <= q[1])),
                  ('poke delta third 3 (sweeping side most aggressive)', S.poke_dfrac > q[1])):
        d[nm] = ms(S.R[k], adr)
    yr = pd.to_datetime(W.trade_date).dt.year
    d['with, by year'] = {int(y): [int((yr == y).sum()), round(float(W.R[yr == y].mean()), 4)] for y in sorted(set(yr))}
    res['described'] = d; res['context_with'] = CF.context(W, 'GC', win)
    return res


def file_hash():
    h = hashlib.sha256()
    for f in (os.path.abspath(__file__), os.path.join(HERE, 'gold_level_sweep.py'), os.path.join(HERE, 'screen_lib.py'), os.path.join(ROOT, 'scripts', 'tape_state', 'states.py')):
        h.update(open(f, 'rb').read())
    return h.hexdigest()


def _log(tests, label, ref, window, notes):
    lk = L.log_look(dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/gold_sweep_tape.py', prereg=PREREG, claimSlug=CLAIM, ref=ref, notes=notes))
    assert lk is not None, 'the look was not logged: nothing is read'
    return lk


def events_of(win):
    """Row 607's counted real events in the window (its own saved, second-built trade rows; the check window is run fresh)."""
    a, b = WIN[win]
    if win == 'check':
        Bp, Tp = G.load('check'); Z = G.run(Bp, Tp, WIN['check'][0]); assert G.compare(Z, G.second_build(Bp, Tp, WIN['check'][0]))['mismatches'] == 0
    else:
        Z = pd.read_parquet(os.path.join(SRC, f"{'pick' if win == 'pick' else 'beside'}_trades.parquet"))
    td = pd.to_datetime(Z.trade_date)
    return Z[Z.counted & ~Z.placebo & (td >= pd.Timestamp(a)) & (td <= pd.Timestamp(b))].reset_index(drop=True)


def read(win, adr):
    from validate import holm
    CF.WIN = dict(CF.WIN, **WIN); CF.ADR_NOW['GC'] = adr
    Z = events_of(win); B = load(win); print(win, 'events', len(Z), flush=True); R = readings(B, Z); s2 = t2_second(B, Z)
    bad = sum(1 for a_, b_ in zip(R.t2.tolist(), s2) if not ((a_ is None or (isinstance(a_, float) and np.isnan(a_))) and b_ is None) and a_ != b_)
    print(win, 'T2 second computation mismatches:', bad, flush=True); assert bad == 0, 'the two T2 computations differ: no result'
    R.to_parquet(os.path.join(OUT, f'{win}_readings.parquet')); res = {t: test_stats(R, t, win, adr) for t in ('T1', 'T2')}
    for t, p in zip(('T1', 'T2'), holm([res[t].get('p_one', 1.0) for t in ('T1', 'T2')])):
        res[t]['holm_p'] = round(float(p), 4)
    return dict(window=win, n_events=int(len(Z)), with_flow=int(R.has_flow.sum()), tests=res)


def show(R):
    for t, x in R['tests'].items():
        print(json.dumps({k: v for k, v in x.items() if k not in ('described', 'context_with')}))
        for k, v in x.get('described', {}).items():
            print('  ', t, k, json.dumps(v))
        for k, v in x.get('context_with', {}).items():
            print('   context', t, k, json.dumps(v))


def verdict(pk, ck):
    if 'p_one' not in ck or 'p_one' not in pk:
        return 'NOT SHOWN'
    both = all(h is not None and h > 0 for h in ck['with_halves'])
    if ck['diff_adr'] > 0 and ck['holm_p'] <= 0.10 and ck['with_mean'] > 0 and both and pk['diff_adr'] > 0:
        return 'PASS'
    if ck['diff_adr'] > 0 and ck['p_one'] <= 0.10 and pk['diff_adr'] > 0:
        return 'LEAN'
    return 'NOT SHOWN'


# ---------------------------------------------------------------- stages
def parity():
    os.makedirs(OUT, exist_ok=True); lk = os.path.join(OUT, 'look_parity.txt')
    look = int(open(lk).read()) if os.path.exists(lk) else _log(0, 'row 608 PARITY: T1 / T2 on the user 12-15 gold sweep, no outcome', 'register row 608 parity', '2026-11-02..2026-12-16 GC 1-min (events only)', {})
    open(lk, 'w').write(str(look)); print('look', look)
    B = load('parity'); Bp, Tp = G.load('parity'); A = G.arrays(Bp, Tp, False); s_ns = int(pd.Timestamp('2026-12-15').tz_localize('America/New_York').value) - 6 * 3600 * 10 ** 9
    ev = [e for e in G.events(A, s_ns) if e['fam'] == 'SWING' and not e['placebo'] and abs(e['lv'] * G.TICK - 3739.7) < 0.05]; assert len(ev) == 1, ev
    Z = pd.DataFrame([dict(fam='SWING', side='SHORT', level=3739.7, ns_entry=int(A['ns'][ev[0]['k'] + 1]))]); sid = int(B.sid.iat[int(np.searchsorted(B.ns.to_numpy(), Z.ns_entry[0])) - 1])
    st = states_for(B, [sid]); R = readings(B, Z, st).iloc[0]; C = cvd(B); tm = lambda i: pd.Timestamp(int(B.ns.iat[i]), tz='UTC').tz_convert('America/New_York').strftime('%m-%d %H:%M')   # noqa: E731
    print(f"poke {tm(R.j)}  extreme {tm(R.x)}  close back {tm(R.k)}  level made {tm(R.m)}")
    print(f"T1 absorbed (buyers absorbed bars in the poke): {R.t1}  count {R.n_abs}  at {[tm(q) for q in range(R.j, R.k + 1) if st.get(q) == 3]}")
    print(f"T2 divergence: {R.t2}  CVD at the level's bar {C[R.m]}  at the extreme {C[R.x]}  poke delta/volume {R.poke_dfrac:+.3f}  second T2 {t2_second(B, Z)}")
    print('states in the poke window:', {tm(q): st.get(q, 0) for q in range(R.j, R.k + 1) if st.get(q, 0)})


def pick():
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'pick.json'); lk = os.path.join(OUT, 'look_pick.txt')
    if os.path.exists(rp):
        sys.exit('the pick window was already read: ' + rp)
    adr = CF.today_adr()['GC']['full_adr20_pts']
    look = int(open(lk).read()) if os.path.exists(lk) else _log(2, 'row 608 PICK read: TapeLens absorbed bars (T1) and CVD divergence (T2) at row 607 gold sweeps, with minus without; 2016-2020 beside',
                                                                 'register row 608 pick', '2012-01-03..2016-09-08 GC (+ 2016-09-09..2020-12-31 beside, described)', {})
    open(lk, 'w').write(str(look)); print('look', look, flush=True)
    R = dict(look=look, hash=file_hash(), at=pd.Timestamp.now().isoformat(), adr_now=adr, pick=read('pick', adr), beside=read('beside', adr)); L.jd(R, rp)
    for w in ('pick', 'beside'):
        print('=====', w); show(R[w])
    for t in ('T1', 'T2'):
        x = R['pick']['tests'][t]
        if 'ci90' in x:
            se = (x['ci90'][1] - x['ci90'][0]) / 3.29 * np.sqrt(4.68 / 4.37); print(f'POWER {t}: CHECK difference se about {se:.4f} ADR20; finds {2.486 * se:+.4f} 80% of the time'
                                                                                   + ('' if x['diff_adr'] > 0 else '; PICK difference not above zero: cannot pass'))


def check(user_go):
    rp, ck, lk, rv = (os.path.join(OUT, f) for f in ('check.json', 'pick.json', 'look_check.txt', 'review_ok.txt'))
    if os.path.exists(rp):
        sys.exit('the check window was already read: ' + rp)
    if not user_go or not os.path.exists(ck) or json.load(open(ck))['hash'] != file_hash() or not os.path.exists(rv):
        sys.exit("refused: needs --user-go, the PICK read on this exact file, and the review flag " + rv)
    P = json.load(open(ck))
    if not any(P['pick']['tests'][t].get('diff_adr', -1) > 0 for t in ('T1', 'T2')):
        sys.exit('refused: no PICK difference above zero')
    look = int(open(lk).read()) if os.path.exists(lk) else _log(2, 'row 608 CHECK read (ONCE), 2021-2025 (also reads row 607 events there; 607 cannot pass)', 'register row 608 check', '2021-01-04..2025-05-16 GC', {'user_go': user_go})
    open(lk, 'w').write(str(look)); R = read('check', P['adr_now'])
    for t in ('T1', 'T2'):
        R['tests'][t]['verdict'] = verdict(P['pick']['tests'][t], R['tests'][t])
    R.update(look=look, user_go=user_go); L.jd(R, rp); show(R); print('VERDICTS', {t: R['tests'][t]['verdict'] for t in ('T1', 'T2')})


# ---------------------------------------------------------------- selftest
def selftest():
    # 1 chunked states == one pass over all history (synthetic minutes with made-up volume and a heavy-buy bar that goes nowhere)
    S = L.synthetic('NQ', 26, 11); rng = np.random.default_rng(3); S['vol'] = rng.integers(50, 150, len(S)); S['buy'] = (S.vol * rng.uniform(0.3, 0.7, len(S))).astype(np.int64)
    S['sell'] = S.vol - S.buy; S['sid'] = pd.factorize(pd.to_datetime(S.trade_date), sort=True)[0]
    q = int(S.index[(S.sid == 20) & (S.et == 600)][0]); S.loc[q, ['vol', 'buy', 'sell']] = [2000, 1900, 100]; S.loc[q, ['high', 'low', 'open']] = [S.close[q - 1] + 1, S.close[q - 1] - 1, S.close[q - 1]]
    S.loc[q, 'close'] = S.close[q - 1]
    full = [dict(i=i, t0=int(S.ns.iat[i] // 1000), c=int(S.close.iat[i]), h=int(S.high.iat[i]), l=int(S.low.iat[i]), vol=int(S.vol.iat[i]), buy=int(S.buy.iat[i]), sell=int(S.sell.iat[i]),
                 sid=int(S.sid.iat[i])) for i in range(len(S))]
    TL.classify(full, 'time'); ref = {b['i']: b['st'] for b in full if b['sid'] in (19, 20, 21, 22)}; got = states_for(S, [19, 20, 21, 22])
    assert ref == got and got[q] == 3, (got.get(q), sum(ref[k] != got.get(k) for k in ref))
    # 2 T1 / T2 on row 607's hand-made PD sweep (gold ticks): level 100 made at day 0 minute 600, poke and close back on day 1 minute 700
    mk = lambda p: CF._bars(p, root='GC')   # noqa: E731
    p1 = G._flat(0, 0, 600, 90.0) + G._bar(0, 600, 90, 100, 90, 99) + G._flat(0, 601, 1380, 90.0) + G._flat(1, 0, 700, 95.0) + G._bar(1, 700, 95, 101, 95, 99) + G._flat(1, 701, 1380, 97.0)
    B, T = mk(p1); Z = G.run(B, T, '2019-03-04'); Z = Z[(Z.fam == 'PD') & ~Z.placebo].reset_index(drop=True); B['vol'], B['buy'], B['sell'] = 10, 5, 5
    B['sid'] = pd.factorize(pd.to_datetime(B.trade_date), sort=True)[0]; m = int(B.index[(B.sid == 0) & (B.high == 1000)][0]); k = int(B.index[(B.sid == 1) & (B.high == 1010)][0])
    B.loc[m, ['buy', 'sell']] = [55, 5]                                                     # +50 when the level was made
    B.loc[k, ['buy', 'sell']] = [5, 15]; R = readings(B, Z, st={k: 3}).iloc[0]                # poke -10: CVD 40 <= 50 -> divergence; an absorbed bar on the poke
    assert (R.k, R.j, R.x, R.m) == (k, k, k, m) and R.t2 and R.t1 and R.n_abs == 1 and t2_second(B, Z) == [True], R
    B.loc[k, ['buy', 'sell']] = [25, 5]; R = readings(B, Z, st={k: -3, k - 1: 3}).iloc[0]     # poke +20: CVD 70 > 50 -> none; wrong-side / outside bars do not count
    assert R.t2 == False and not R.t1 and R.n_abs == 0 and t2_second(B, Z) == [False], R   # noqa: E712
    B2 = B.copy(); B2.loc[B2.sid == 1, 'contract'] = 'SYN2'; assert readings(B2, Z, st={}).t2.iloc[0] is None and t2_second(B2, Z) == [None]   # 3 another contract: T2 not defined
    print('selftest: 3 groups pass (chunked TapeLens states = one pass; T1 / T2 on and off; T2 second computation; roll)')


if __name__ == '__main__':
    st_ = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if st_ == 'check':
        check(sys.argv[sys.argv.index('--user-go') + 1] if '--user-go' in sys.argv else '')
    else:
        {'selftest': selftest, 'pick': pick, 'parity': parity}[st_]()
