"""Register row 489: single-price absorption on the tape, a latency-penalised forward-drift event study.
FROZEN prereg docs/ABSORPTION_TICK_EVENT_STUDY_PREREG_20261213.md (13:43 ET 2026-12-13); family / claim absorption_tick_event_20261213.

Long trigger at a sell-aggressor trade at price P, time t: X = sell-aggressor size at exactly P over (t-5s, t]; no trade below P over (t-5s, t];
X >= theta = pooled P99 of X over every sell-aggressor trade of the prior 20 eligible sessions (same session part). Short = mirror. 60 s debounce per side.
Forward: raw drift (last trade prices) and an executable net (order at t+d+0.25 s, WORSE of the last same-side print at/before and the first after,
+1 tick each way for MNQ, $2 RT = 1.00 pt) for d in DS, H in HS. Placebo: same events shifted +/-17 min 13 s.

Stages (argv[1]):  selftest (synthetic ticks only)  |  run (logs a look first, builds events + forward prices, writes events.parquet)  |  report (reads events.parquet)
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/absorption_tick_event.py run
"""
import os, sys, json, time, subprocess, datetime, collections
from multiprocessing import Pool
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(REPO, 'scripts', 'msm'), os.path.join(REPO, 'scripts', 'quant'), os.path.join(REPO, 'scripts', 'statbook')):
    sys.path.insert(0, p)
import store as ST      # noqa: E402  (load_session: the one session convention, roll evenings handled)
import validate as V    # noqa: E402
ST.TICKS = os.path.join(REPO, 'scratch', 'stat_model', 'ticks')   # the 10-year store (same layout as scratch/msm/ticks)

FAMILY = 'absorption_tick_event_20261213'; PREREG = 'docs/ABSORPTION_TICK_EVENT_STUDY_PREREG_20261213.md'
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'absorption_tick_event'); os.makedirs(OUT, exist_ok=True)
EXPLORE, RECENT, SEALED = ('2016-09-09', '2025-05-16'), ('2026-06-15', '2026-12-11'), ('2025-05-17', '2026-06-14')
TICK, COMM_PT, EXTRA_PT, LAT_US = 0.25, 1.00, 0.25, 250_000          # $2 RT on 1 MNQ = 1.00 NQ pt (hr-005); +1 tick each way; order 250 ms late
DS = [0, 1, 3, 5, 12, 20]; HS = [5, 15, 30, 60, 300, 900]; D_LIVE = 12; H_GATE = [60, 300, 900]
W_MAIN, W_ALT = 5, 3; Q = 0.99; NPRIOR = 20; CAP = 4096; DEBOUNCE_S = 60; BAND = 0.02; PLACEBO_S = 1033
PARTS = {'RTH': (55800, 78300), 'GBX': (300, 54900)}                   # event windows, seconds since the 18:00 ET open (09:30-15:45, 18:05-09:15)
HIST_PARTS = {'RTH': (55800, 79200), 'GBX': (0, 55800)}                # threshold populations: all of RTH / all of the overnight
OFFSET_US = 10_000_000_000                                            # keeps (t - W) positive inside the composite sort key


def x_at_price(ts, px, sz, side, which, w_s):
    """For every trade of aggressor side `which` (-1 sell, +1 buy): total same-side size at exactly its price over (t - w, t]. Returns (row indices, X)."""
    idx = np.nonzero(side == which)[0]
    if len(idx) == 0:
        return idx, np.zeros(0, np.int64)
    pt = np.round(px[idx] / TICK).astype(np.int64); t = ts[idx].astype(np.int64) - int(ts[0]) + OFFSET_US
    order = np.lexsort((t, pt)); keys = pt[order] * (1 << 40) + t[order]
    cum = np.cumsum(sz[idx][order].astype(np.int64))
    j = np.searchsorted(keys, keys - int(w_s * 1e6), side='right')
    xs = cum - np.where(j > 0, cum[np.maximum(j - 1, 0)], 0)
    x = np.empty_like(xs); x[order] = xs
    return idx, x


def roll_ext(ts, px, w_s):
    """Rolling min and max of every trade price over (t - w, t] at each trade (pandas time window, closed='right')."""
    s = pd.Series(px, index=pd.to_datetime(ts, unit='us'))
    r = s.rolling(f'{w_s}s')
    return r.min().to_numpy(), r.max().to_numpy()


def p99_from_hist(h):
    c = np.cumsum(h); n = c[-1]
    return None if n == 0 else int(np.searchsorted(c, Q * n, side='left'))


def pick_events(t_us, sec, ok, lo, hi, debounce_s=DEBOUNCE_S):
    """Candidate rows (already filtered) -> first-crossing events in [lo, hi) seconds with a debounce, in time order."""
    out = []; last = -1e18
    for k in np.nonzero(ok & (sec >= lo) & (sec < hi))[0]:
        if t_us[k] >= last + debounce_s * 1e6:
            out.append(k); last = t_us[k]
    return np.array(out, dtype=np.int64)


def _before_after(ts_side, px_side, t):
    k = np.searchsorted(ts_side, t, side='right')
    b = np.where(k > 0, px_side[np.maximum(k - 1, 0)], np.nan); a = np.where(k < len(px_side), px_side[np.minimum(k, len(px_side) - 1)], np.nan)
    return b, a


def forward(t_ev, sgn, ts, px, side, close_us):
    """Per event (time t_ev µs, sign +1 long / -1 short) and every (d, H): raw drift, net (worse fill), net (first-after fill), in NQ points."""
    tb, pb = ts[side == 1], px[side == 1]; tsl, psl = ts[side == -1], px[side == -1]
    out = {}
    for d in DS:
        t0 = t_ev + d * 1_000_000
        k0 = np.searchsorted(ts, t0, side='right') - 1; p0 = np.where(k0 >= 0, px[np.maximum(k0, 0)], np.nan)
        ta = t0 + LAT_US
        eb, ea = _before_after(tb, pb, ta)                             # ask-side prints (a buy fills here)
        sb, sa = _before_after(tsl, psl, ta)                           # bid-side prints (a sell fills here)
        ent_w = np.where(sgn > 0, np.fmax(eb, ea), np.fmin(sb, sa)); ent_f = np.where(sgn > 0, ea, sa)
        for H in HS:
            t1 = t0 + H * 1_000_000; tx = t1 + LAT_US; valid = tx < close_us
            k1 = np.searchsorted(ts, t1, side='right') - 1; p1 = px[np.maximum(k1, 0)]
            xb_s, xa_s = _before_after(tsl, psl, tx); xb_b, xa_b = _before_after(tb, pb, tx)
            ex_w = np.where(sgn > 0, np.fmin(xb_s, xa_s), np.fmax(xb_b, xa_b)); ex_f = np.where(sgn > 0, xa_s, xa_b)
            cost = 2 * EXTRA_PT + COMM_PT
            out[f'raw_{d}_{H}'] = np.where(valid, sgn * (p1 - p0), np.nan)
            out[f'net_{d}_{H}'] = np.where(valid, sgn * (ex_w - ent_w) - cost, np.nan)
            out[f'nf_{d}_{H}'] = np.where(valid, sgn * (ex_f - ent_f) - cost, np.nan)
    return out


def session_arrays(d):
    s = ST.load_session(d)
    if s is None or len(s) < 1000:
        return None
    if not np.all(np.diff(s.ts_us.to_numpy()) >= 0):
        s = s.sort_values('ts_us', kind='stable').reset_index(drop=True)
    return dict(ts=s.ts_us.to_numpy(np.int64), px=s.price.to_numpy(float), sz=s['size'].to_numpy(np.int64), side=s.side.to_numpy(np.int8),
                sec=s.sec.to_numpy(float), code=s.attrs.get('code'), ev_missing=bool(s.attrs.get('evening_missing')))


LEVELS = {'L': ('pd_l', 'pd_val', 'on_l'), 'S': ('pd_h', 'pd_vah', 'on_h')}


def day_run(d, ctx, theta, emit):
    """One session: threshold histograms (always) and, when emit, the events with forward prices. theta: {(side, part, w): int}."""
    A = session_arrays(d)
    if A is None:
        return None, 'no_ticks'
    if A['code'] != ctx['contract']:
        return None, 'contract_mismatch'
    ts, px, sz, side, sec = A['ts'], A['px'], A['sz'], A['side'], A['sec']
    close_us = ST.session_close_utc_us(d); hists = {}; rows = []
    for w in (W_MAIN, W_ALT):
        rmin, rmax = roll_ext(ts, px, w)
        for sname, which, sgn in (('L', -1, 1), ('S', 1, -1)):
            idx, X = x_at_price(ts, px, sz, side, which, w)
            for part, (hlo, hhi) in HIST_PARTS.items():
                m = (sec[idx] >= hlo) & (sec[idx] < hhi)
                hists[(sname, part, w)] = np.bincount(np.minimum(X[m], CAP), minlength=CAP + 1).astype(np.int64)
            if not emit:
                continue
            clean = (rmin[idx] >= px[idx]) if sgn > 0 else (rmax[idx] <= px[idx])
            for part, (lo, hi) in PARTS.items():
                th = theta.get((sname, part, w))
                if th is None:
                    continue
                ev = pick_events(ts[idx], sec[idx], clean & (X >= th), lo, hi)
                if len(ev) == 0:
                    continue
                r = idx[ev]; t_ev = ts[r]; P = px[r]; sg = np.full(len(r), sgn)
                names = [n for n in LEVELS[sname] if part == 'RTH' or not n.startswith('on_')]
                L = np.array([[ctx[n] for n in names]] * len(r), float)
                dist = np.abs(L - P[:, None]) / ctx['adr20']; best = np.nanargmin(np.where(np.isnan(dist), np.inf, dist), axis=1)
                dmin = dist[np.arange(len(r)), best]
                f = forward(t_ev, sg, ts, px, side, close_us)
                s_ev = sec[r]; shift = np.where(s_ev + PLACEBO_S < hi, PLACEBO_S, np.where(s_ev - PLACEBO_S >= lo, -PLACEBO_S, np.nan))
                ok_pl = ~np.isnan(shift); t_pl = t_ev + np.nan_to_num(shift).astype(np.int64) * 1_000_000
                fp = forward(t_pl, sg, ts, px, side, close_us)
                base = dict(date=d, part=part, side=sname, w=w, sec=s_ev, px=P, X=X[ev], theta=th, dist_adr=dmin, at_level=dmin <= BAND,
                            level=np.array(names)[best], adr20=ctx['adr20'], ev_missing=A['ev_missing'])
                df = pd.DataFrame({**{k: (v if np.ndim(v) else np.repeat(v, len(r))) for k, v in base.items()},
                                   **{k: v.astype(np.float32) for k, v in f.items()},
                                   **{f'pl_{k}': np.where(ok_pl, v, np.nan).astype(np.float32) for k, v in fp.items() if not k.startswith('nf_')}})
                rows.append(df)
    return dict(hists=hists, rows=rows), 'ok'


def context_table():
    import days as SB
    s = SB.load('NQ').s.copy(); s['d'] = pd.to_datetime(s.trade_date).dt.date.astype(str)
    s = s[s.full.astype(bool) & s.adr20.notna()]
    s = s[((s.d >= EXPLORE[0]) & (s.d <= EXPLORE[1])) | ((s.d >= RECENT[0]) & (s.d <= RECENT[1]))]
    assert not ((s.d >= SEALED[0]) & (s.d <= SEALED[1])).any()
    return {r.d: dict(contract=r.contract, adr20=float(r.adr20), **{k: float(getattr(r, k)) for k in ('pd_h', 'pd_l', 'pd_vah', 'pd_val', 'on_h', 'on_l')}) for r in s.itertuples()}


def segments(ctx):
    dlist = sorted(ctx); out = []
    for y in range(2016, 2026):
        lo, hi = max(f'{y}-01-01', EXPLORE[0]), min(f'{y}-12-31', EXPLORE[1])
        inside = [d for d in dlist if lo <= d <= hi]
        if not inside:
            continue
        warm = [d for d in dlist if d < lo and d <= EXPLORE[1]][-NPRIOR:]
        out.append(('explore', str(y), lo, warm + inside))
    out.append(('recent', '2026', RECENT[0], [d for d in dlist if RECENT[0] <= d <= RECENT[1]]))   # warm-up inside: the 20 sessions before are sealed
    return out


def run_segment(arg):
    win, lab, lo, dlist, ctx = arg
    prior = collections.deque(maxlen=NPRIOR); rows = []; cnt = collections.Counter(); t0 = time.time()
    for d in dlist:
        theta = {}
        if len(prior) == NPRIOR:
            for key in prior[0]:
                th = p99_from_hist(sum(h[key] for h in prior))
                if th is not None:
                    theta[key] = th
        res, why = day_run(d, ctx[d], theta, emit=(d >= lo and len(prior) == NPRIOR))
        cnt[why] += 1
        if res is None:
            continue
        prior.append(res['hists'])
        if res['rows']:
            df = pd.concat(res['rows'], ignore_index=True); df['window'] = win; rows.append(df)
    out = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    print(f'{win} {lab}: {len(dlist)} days {dict(cnt)} -> {len(out)} events ({time.time() - t0:.0f}s)', flush=True)
    return out, dict(cnt)


def log_look():
    lk = dict(family=FAMILY, dataWindow=f'NQ every trade (tick store) {EXPLORE[0]}..{EXPLORE[1]} + {RECENT[0]}..{RECENT[1]} (sealed out, vault not read)', kind='EXPLORE', tests=6,
              script='scripts/edge_plan/absorption_tick_event.py', prereg=PREREG, claimSlug=FAMILY,
              label='Row 489: single-price absorption on the tape, forward drift at delays 0-20 s; KILL gate at d=12 s, RTH at-level, 2 sides x 3 horizons, Holm 6',
              ref='absorption_tick_event_20261213 run 1')
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run():
    lid = log_look(); print('look', lid, flush=True)
    ctx = context_table(); segs = segments(ctx)
    print(f'{len(ctx)} eligible sessions; {len(segs)} segments', flush=True)
    with Pool(2) as pool:
        res = pool.map(run_segment, [(w, l, lo, dl, {d: ctx[d] for d in dl}) for w, l, lo, dl in segs], chunksize=1)
    ev = pd.concat([r[0] for r in res if len(r[0])], ignore_index=True)
    ev.to_parquet(os.path.join(OUT, 'events.parquet'))
    cnt = collections.Counter()
    for r in res:
        cnt.update(r[1])
    json.dump(dict(look=lid, counts=dict(cnt), n_events=len(ev)), open(os.path.join(OUT, 'run_meta.json'), 'w'), indent=1)
    print('events', len(ev), 'day status', dict(cnt), flush=True)
    report()


def cell(df, col):
    """$ per event (sum / N) and the day-blocked read of per-day sums (hr-062), plus MDE80 in ADR20 units per event."""
    v = df[col].astype(float); m = v.notna(); g = df[m]; v = v[m]
    if len(v) < 10:
        return dict(n=int(len(v)))
    usd = v * 2.0; day = usd.groupby(g.date).sum(); n = len(v)
    p = V.stationary_boot_p(day.to_numpy()); ci = V.block_ci(day.to_numpy()) if len(day) >= 10 else (np.nan, np.nan)
    dr = (v / g.adr20).groupby(g.date).sum(); cr = V.block_ci(dr.to_numpy()) if len(dr) >= 10 else (np.nan, np.nan)
    mde = 2.486 * (cr[1] - cr[0]) / (2 * 1.645) / (n / len(dr))
    return dict(n=int(n), days=int(len(day)), usd_ev=float(usd.sum() / n), pts_ev=float(v.mean()), p=float(p), day_ci90=[float(ci[0]), float(ci[1])], mde80_adr=float(mde))


def holm(ps):
    order = np.argsort(ps); m = len(ps); adj = np.empty(m); run = 0.0
    for r, k in enumerate(order):
        run = max(run, min(1.0, (m - r) * ps[k])); adj[k] = run
    return adj


def report():
    e = pd.read_parquet(os.path.join(OUT, 'events.parquet')); meta = json.load(open(os.path.join(OUT, 'run_meta.json')))
    print(f"\nlook {meta['look']} | events {len(e)} | day status {meta['counts']}")
    print(e.groupby(['window', 'part', 'w', 'side', 'at_level']).size().unstack('at_level').rename(columns={False: 'elsewhere', True: 'at_level'}).to_string())
    base = e[(e.window == 'explore') & (e.part == 'RTH') & (e.w == W_MAIN) & e.at_level]
    rec = e[(e.window == 'recent') & (e.part == 'RTH') & (e.w == W_MAIN) & e.at_level]
    cells = [(s, H) for s in ('L', 'S') for H in H_GATE]; res = []
    for s, H in cells:
        c = cell(base[base.side == s], f'net_{D_LIVE}_{H}'); c['recent'] = cell(rec[rec.side == s], f'net_{D_LIVE}_{H}'); res.append(c)
    adj = holm(np.array([c.get('p', 1.0) for c in res]))
    print(f'\n==== COUNTED KILL GATE: RTH, explore, AT LEVEL (0.02 ADR20 of PDL/PD VAL/ONL or PDH/PD VAH/ONH), d = {D_LIVE} s, worse fill, net of 1 tick each way + $2 RT ====')
    alive = []
    for (s, H), c, a in zip(cells, res, adj):
        r = c['recent']; ok = c.get('usd_ev', -1) > 0 and a < 0.05 and r.get('usd_ev', -1) > 0
        alive.append(ok)
        print(f"  {'LONG ' if s == 'L' else 'SHORT'} H {H:>3}s: n {c.get('n')} on {c.get('days')} days | ${c.get('usd_ev', np.nan):+.2f}/event ({c.get('pts_ev', np.nan):+.3f} pt) | p {c.get('p', np.nan):.4f} Holm {a:.4f}"
              f" | day CI90 [{c.get('day_ci90', [np.nan] * 2)[0]:+.1f}, {c.get('day_ci90', [np.nan] * 2)[1]:+.1f}] | MDE80 {c.get('mde80_adr', np.nan):.4f} ADR20"
              f" | recent n {r.get('n')} ${r.get('usd_ev', np.nan):+.2f}/event -> {'ALIVE' if ok else 'dead'}")
    grid = {}
    for (win, part, w, s, lvl), g in e.groupby(['window', 'part', 'w', 'side', 'at_level']):
        grid[f'{win}|{part}|w{w}|{s}|{"at" if lvl else "else"}'] = {f'{k}_{d}_{H}': float(g[f'{k}_{d}_{H}'].mean()) for k in ('raw', 'net', 'nf', 'pl_raw', 'pl_net') for d in DS for H in HS}
    closed = all(v[f'net_{D_LIVE}_{H}'] <= 0 for k, v in grid.items() if k.startswith('explore|RTH|w5|') for H in HS)
    print(f"\n  VERDICT: {'ALIVE (a cell passes)' if any(alive) else 'KILL: no cell passes'}; net mean <= 0 at d={D_LIVE}s for every H / side / location (RTH explore): {closed}")
    print('\n==== CURVES (mean per event, NQ points; raw = last-trade drift, net = worse fill after costs, pl = placebo at shifted times) ====')
    for key in [k for k in grid if '|w5|' in k]:
        v = grid[key]
        if not key.startswith(('explore|RTH', 'recent|RTH', 'explore|GBX')):
            continue
        n = int(((e.window == key.split('|')[0]) & (e.part == key.split('|')[1]) & (e.w == W_MAIN) & (e.side == key.split('|')[3]) & (e.at_level == (key.split('|')[4] == 'at'))).sum())
        print(f'  {key} (n {n})')
        for lab, k, d in (('raw  d=0 ', 'raw', 0), ('raw  d=12', 'raw', 12), ('net  d=0 ', 'net', 0), ('net  d=12', 'net', 12), ('first d=12', 'nf', 12), ('pl raw d12', 'pl_raw', 12), ('pl net d12', 'pl_net', 12)):
            print(f'    {lab}: ' + '  '.join(f'{H}s {v[f"{k}_{d}_{H}"]:+.2f}' for H in HS))
    json.dump(dict(look=meta['look'], gate=[dict(side=s, H=H, holm=float(a), alive=bool(o), **c) for (s, H), c, a, o in zip(cells, res, adj, alive)], closed_at_speed=closed, grid=grid),
              open(os.path.join(OUT, 'summary.json'), 'w'), indent=1, default=str)
    print('\nwrote', os.path.join(OUT, 'summary.json'))


def selftest():
    rng = np.random.default_rng(7); n = 4000
    ts = np.sort(rng.integers(0, 20 * 60 * 1_000_000, n)).astype(np.int64) + 1_700_000_000_000_000; ts += np.arange(n)   # unique µs
    px = 100 + 0.25 * rng.integers(0, 6, n); sz = rng.integers(1, 10, n); side = rng.choice([-1, 1], n).astype(np.int8)
    for which in (-1, 1):
        idx, X = x_at_price(ts, px, sz, side, which, 5)
        for k in rng.choice(len(idx), 200, replace=False):
            i = idx[k]; m = (side == which) & (px == px[i]) & (ts > ts[i] - 5_000_000) & (ts <= ts[i])
            assert X[k] == sz[m].sum(), (which, k)
    rmin, rmax = roll_ext(ts, px, 5)
    for i in rng.choice(n, 200, replace=False):
        m = (ts > ts[i] - 5_000_000) & (ts <= ts[i]); assert rmin[i] == px[m].min() and rmax[i] == px[m].max()
    assert p99_from_hist(np.bincount(np.arange(1, 101), minlength=101)) == 99
    t = np.array([0, 10, 59, 61, 130]) * 1_000_000; ev = pick_events(t, t / 1e6, np.ones(5, bool), 0, 1e9)
    assert list(t[ev] // 1_000_000) == [0, 61, 130], ev
    # fills: ask prints at 100.25 (100.75 from t = 11 s), bid prints at 100.00 (100.50 from t = 50 s); prints every second, ask at .000 s, bid at .500 s
    tt = np.concatenate([np.arange(0, 120) * 1_000_000, np.arange(0, 120) * 1_000_000 + 500_000]); sd = np.r_[np.ones(120), -np.ones(120)].astype(np.int8)
    pp = np.r_[np.where(np.arange(120) >= 11, 100.75, 100.25), np.where(np.arange(120) >= 50, 100.50, 100.00)]
    o = np.argsort(tt, kind='stable'); tt, sd, pp = tt[o], sd[o], pp[o]
    f = forward(np.array([10 * 1_000_000]), np.array([1]), tt, pp, sd, 10 ** 12)
    # long d=0: arrival 10.25 s -> ask before 100.25 (t 10), after 100.75 (t 11) -> worse 100.75; exit H=60 at 70.25 s -> bid before 100.50 (69.5), after 100.50 (70.5) -> 100.50
    assert abs(f['net_0_60'][0] - (100.50 - 100.75 - 1.5)) < 1e-9, f['net_0_60']
    assert abs(f['nf_0_60'][0] - (100.50 - 100.75 - 1.5)) < 1e-9
    g = forward(np.array([10 * 1_000_000]), np.array([-1]), tt, pp, sd, 10 ** 12)
    # short d=0: sell at bid, arrival 10.25 -> before 100.00 (9.5), after 100.00 (10.5) -> 100.00; exit buy H=60 at 70.25 -> ask before 100.75 (70), after 100.75 (71)
    assert abs(g['net_0_60'][0] - (100.00 - 100.75 - 1.5)) < 1e-9, g['net_0_60']
    h = forward(np.array([10 * 1_000_000]), np.array([1]), tt, pp, sd, 60 * 1_000_000)
    assert np.isnan(h['net_0_60'][0]) and not np.isnan(h['net_0_15'][0])   # exits past the session close are dropped
    print('selftest OK (X by brute force, rolling min/max, P99, debounce, worse-fill long and short, session cut)')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run, 'report': report}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
