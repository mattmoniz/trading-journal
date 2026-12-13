"""Register row 457 STAGE 2: the fight inputs (docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md, Inputs + amendments A-C).
For every stage-1 episode (level_fight.find_episodes) it writes
  * HAZARD rows: one per fight minute u = touch .. resolution - 1 (or the censoring minute), inputs from ticks with ts < (u + 1) * 60 s and bars <= u,
    y = 1 BREAK / 2 REJECT at minute u + 1, else 0 (row 453's layout);
  * RESOLUTION rows: the same inputs at the resolution minute j (ticks < (j + 1) * 60 s; entry is open[j + 1]), plus stage 1's outcome fields.
Every signed input is in the episode's BREAK frame: bd = -side (+1 = pushing through the zone). Reused, not re-implemented (hr-022): pressure_lab.measures (IA / HX
/ FA / VPIN), back_break.slope15 (ROUNDS), bubbles.orders (1 ms orders), range_traverse.first_cross (the BRK rule breakRunOrders.js ports), row 456's
vix_days / day_pass / day_levels. Orders count only once they ended at or before decision - 1 ms (amendment C).
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_inputs.py --phase selftest|prefix   (prefix = the cv-031 prefix-invariance test)"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'edge_plan')): sys.path.insert(0, p)
import store
import level_fight as F, tug_of_war as T, pressure_lab as PL, bubbles as BU, back_break as BKB
import range_traverse as RT, globex_break_run as GBR

L = F.L; NS, RS, IB_END, TICK = F.NS, F.RS, L.IB_END, F.TICK
MIN_US, ORDER_LAG_US, TRAIL_US = 60_000_000, 1_000, 900_000_000
BRK_CUT, BRK_EXIT, BRK_FULL, BRK_ON_MIN, BRK_STOP = 1260, 1319, 385, 300, 0.25        # 15:00 cutoff, the 15:59 bar, frozen BRK rule (breakRunOrders.js)
CONT_MAX, PRIOR = 120, {'NEW': 0, 'BREAK': 1, 'REJECT': 2, 'NONE': 3}
FAM = {'PD': ('PD_',), 'PW': ('PW_',), 'PM': ('PM_',), 'WO': ('W_OPEN',), 'ON': ('ON_',), 'IB': ('IB_',), 'RO': ('RTH_OPEN',)}


# ---------------------------------------------------------------- BRK: the frozen break-and-run rule on this day's bars (state known at the end of each minute)
def brk_trades(b, short=None):
    """ON / IB breaks of trade date b by the frozen rule (row 325 / 328; breakRunOrders.js detectBreaks + geometry): first bar (before 15:00) that trades a tick
    beyond an edge with the prior close inside (range_traverse.first_cross), entry the next bar's open, D = entry to the far edge, stop 0.25 D, target D (tick
    grid away from the entry), out at the 15:59 close. Returns [(kind, j, dir, e, entry, stop, target, end_slot, outcome)]; outcome +1 target / -1 stop / 0 time."""
    o, h, l, c = b['o'], b['h'], b['l'], b['c']; out = []
    if (short if short is not None else np.isfinite(c[RS:RS + 390]).sum() < BRK_FULL): return out   # a short session (calendar knowledge; the prefix test passes it in)
    for kind, a, z, frm in (('ON', 0, RS, RS), ('IB', RS, IB_END, IB_END)):
        rk = np.flatnonzero(np.isfinite(c[a:z])) + a
        if (kind == 'ON' and (b['eoc'] or len(rk) < BRK_ON_MIN)) or (kind == 'IB' and len(rk) != 60): continue
        H, Lo = float(np.nanmax(h[a:z])), float(np.nanmin(l[a:z]))
        if not H - Lo >= 1.0: continue
        w = np.flatnonzero(np.isfinite(c[frm:BRK_CUT])) + frm
        if not len(w): continue
        pc = np.r_[c[rk[-1]], c[w[:-1]]]; fc = RT.first_cross(pc, h[w], l[w], H, Lo)
        if fc is None or fc[1] is None or fc[1][0] != 'BO': continue
        j = int(w[fc[0]]); d = 1 if fc[1][1] == 'H' else -1
        nx = np.flatnonzero(np.isfinite(o[j + 1:BRK_EXIT + 1]))
        if not len(nx): continue
        e = j + 1 + int(nx[0]); entry = float(o[e]); D = entry - Lo if d > 0 else H - entry
        if not D > 0: continue
        tgt, stp = GBR.grid(entry + d * D, d > 0), GBR.grid(entry - d * BRK_STOP * D, d < 0); end, res = BRK_EXIT, 0
        for v in range(e, BRK_EXIT + 1):
            if not np.isfinite(h[v]): continue
            if (l[v] <= stp) if d > 0 else (h[v] >= stp): end, res = v, -1; break
            if (h[v] >= tgt) if d > 0 else (l[v] <= tgt): end, res = v, 1; break
        out.append((kind, j, d, e, entry, stp, tgt, end, res))
    return out


def brk_at(trades, u, cu):
    """State at the END of minute u from the most recent break known by then (j <= u): (dir, status 0 none / 1 open or waiting / 2 won / -1 lost / 3 timed out,
    open P&L in stop units at close cu)."""
    k = [x for x in trades if x[1] <= u]
    if not k: return 0, 0, np.nan
    _, j, d, e, entry, stp, tgt, end, res = max(k, key=lambda x: x[1]); risk = abs(entry - stp)
    if u < e: return d, 1, 0.0
    if u >= end and res != 0: return d, (2 if res > 0 else -1), np.nan
    if u >= BRK_EXIT: return d, 3, np.nan
    return d, 1, d * (cu - entry) / risk if risk > 0 else np.nan


# ---------------------------------------------------------------- multi-day references (main process, prior days only)
def vix_pct():
    """{date: trailing-60 percentile of prior-close VIX1D / VIX} (row 163 / row 456 definition; parity with L.vix_days' HIGH flag asserted)."""
    sys.path[:0] = [os.path.join(ROOT, 'scripts', 'fire_sim'), os.path.join(ROOT, 'scripts', 'vx_flow')]
    import daily_doors as dd, intraday_brakes as IB
    x = dd.prepare(); r = x['VIX1D'] / x['VIX']; pct = dd.pct_trailing(r, n=IB.TRAILING_SESSIONS).dropna()
    out = {d.strftime('%Y-%m-%d'): float(v) for d, v in pct.items()}; flag = L.vix_days()
    assert all((out[d] >= 2 / 3) == (flag[d] == 'HIGH') for d in out), 'vix pct differs from row 456 flag'
    return out


def vol_refs(B):
    """Per day k: same-clock medians over the prior 20 sessions (>= 10 present) of the trailing-30-minute volume and of the session-to-date volume
    (Globex from 18:00, RTH from 09:30). A day whose evening is missing (another contract / no file) has no Globex reference values."""
    V = []
    for b in B:
        v = np.nan_to_num(b['v']); g = np.isfinite(b['c'][:RS]).sum() >= 300
        r30 = np.convolve(v, np.ones(30))[:NS]; cs = np.r_[np.cumsum(v[:RS]), np.cumsum(v[RS:])]
        if not g: r30[:RS + 29] = np.nan; cs[:RS] = np.nan
        V.append((r30, cs))
    R30 = np.vstack([x[0] for x in V]); CS = np.vstack([x[1] for x in V]); out = {}
    for k in range(20, len(B)):
        with np.errstate(all='ignore'):
            a, c_ = np.nanmedian(R30[k - 20:k], 0), np.nanmedian(CS[k - 20:k], 0)
        bad = np.isfinite(R30[k - 20:k]).sum(0) < 10; a[bad] = np.nan; c_[bad] = np.nan
        out[B[k]['d']] = (a, c_)
    return out


# ---------------------------------------------------------------- the fight, per episode and minute (pure on arrays)
def day_arrays(d, b, cut_us=None):
    """Ticks (optionally only ts < cut_us), 1 ms orders, cumulative flow, ES minute closes for trade date d; b = the day's stage-1 bars."""
    s = store.load_session(d)
    if s is None or len(s) < 1000: return None
    A = {'ts': s['ts_us'].to_numpy(np.int64), 'px': s['price'].to_numpy(float), 'sz': s['size'].to_numpy(float), 'sd': s['side'].to_numpy(np.int64)}
    if cut_us is not None: k = A['ts'] < cut_us; A = {x: y[k] for x, y in A.items()}
    A['t_open'] = store.session_open_utc_us(d); e = store.load_session(d, 'ES'); A['es_c'] = None
    if e is not None and len(e) > 1000:
        if cut_us is not None: e = e[e['ts_us'].to_numpy(np.int64) < cut_us]
        A['es_c'] = BKB.slot_bars(e)['c']
    return finish_arrays(A, b)


def finish_arrays(A, b):
    ts, px, sz, sd = A['ts'], A['px'], A['sz'], A['sd']
    a0, a1, osd, oq, ovw = BU.orders(ts, px, sz, sd); k = osd != 0
    A.update(oe=ts[a1[k]], osd=osd[k], oq=oq[k], ovw=ovw[k], cb=np.r_[0.0, np.cumsum(np.where(sd > 0, sz, 0.0))], cs=np.r_[0.0, np.cumsum(np.where(sd < 0, sz, 0.0))],
             cv=np.r_[0.0, np.cumsum(sz)], o=b['o'], h=b['h'], l=b['l'], c=b['c'], v=np.nan_to_num(b['v']))
    fo = np.flatnonzero(np.isfinite(b['o'])); A['d_open'] = b['o'][fo[0]] if len(fo) else np.nan
    A['csum_s'] = np.r_[np.cumsum(A['v'][:RS]), np.cumsum(A['v'][RS:])]
    return A


def tres(e):
    x = e.get('t_res'); return int(x) if x is not None and x == x else None


def paired_times(oe, osd, sec_of):
    """Completion times of 'paired' seconds: the end time of the first order that gives a second big orders on BOTH sides (orders in time order)."""
    seen, out = {}, []
    for t_, s_, k in zip(oe, osd, sec_of):
        m = seen.get(k, 0); m2 = m | (1 if s_ > 0 else 2)
        if m2 == 3 and m != 3: out.append(t_)
        seen[k] = m2
    return np.array(out, np.int64)


def ep_rows(ep, A, cx, prev, eps_before):
    """Hazard rows and the resolution row of one episode. prev = (end minute, final BOUNCE_OI, final BOUNCE_PTS) of this zone's previous episode today or None;
    eps_before = this day's earlier episodes (continuation flag)."""
    ts, px, sz, sd, t_open = A['ts'], A['px'], A['sz'], A['sd'], A['t_open']; o, h, l, c = A['o'], A['h'], A['l'], A['c']
    t, lo, hi, adr = int(ep['t']), ep['lo'], ep['hi'], ep['adr']; bd = -ep['side']; R = max(F.R_FLOOR_TICKS * TICK, F.R_RES * adr); tol = F.tol_of(adr)
    near, far = (hi, lo) if ep['side'] > 0 else (lo, hi); cut = T.cut_sec(t * 60)
    if tres(ep) is not None: last = tres(ep)
    else:
        last = t
        for u in range(t, min(NS, t + F.HOLD)):
            if (u + 1) * 60 > cut + 60 or not np.isfinite(c[u]): break
            last = u
    w0 = int(np.searchsorted(ts, t_open + t * MIN_US)); zmax = int(np.searchsorted(ts, t_open + (last + 1) * MIN_US))
    seg = slice(w0, zmax); band = (px[seg] >= lo - tol) & (px[seg] <= hi + tol); sgn = sd[seg] * bd
    cbb = np.r_[0.0, np.cumsum(np.where(band & (sgn > 0), sz[seg], 0.0))]; cbr = np.r_[0.0, np.cumsum(np.where(band & (sgn < 0), sz[seg], 0.0))]
    ft = int(np.argmax(band)) if band.any() else 0                                   # the first tick that reaches the zone +- tol: the fight starts here
    y = px[w0 + ft:zmax] * bd; ymin_c = np.minimum.accumulate(y) if len(y) else y; ymax_c = np.maximum.accumulate(y) if len(y) else y
    ymax_i = np.maximum.accumulate(np.where(y >= ymax_c, np.arange(len(y)), 0)) if len(y) else np.zeros(0, np.int64)   # deepest push so far (latest on ties)
    i0 = int(np.searchsorted(A['oe'], t_open + t * MIN_US)); i1 = int(np.searchsorted(A['oe'], t_open + (last + 1) * MIN_US - ORDER_LAG_US, 'right'))
    oe, osd, oq, ovw = A['oe'][i0:i1], A['osd'][i0:i1], A['oq'][i0:i1], A['ovw'][i0:i1]; thr = cx['thr']
    bigk = oq >= thr; inb = bigk & (ovw >= lo - tol) & (ovw <= hi + tol)
    pt = paired_times(oe[inb], osd[inb], (oe[inb] - t_open) // 1_000_000)
    cbig_b = np.r_[0.0, np.cumsum(np.where(bigk & (osd > 0), oq, 0.0))]; cbig_s = np.r_[0.0, np.cumsum(np.where(bigk & (osd < 0), oq, 0.0))]
    k70 = oq >= BU.BUBBLE; c70_b = np.r_[0.0, np.cumsum(np.where(k70 & (osd > 0), oq, 0.0))]; c70_s = np.r_[0.0, np.cumsum(np.where(k70 & (osd < 0), oq, 0.0))]
    cbig_n = np.r_[0, np.cumsum(bigk)]
    # context fixed at the touch (bars <= t - 1, ticks before the touch minute)
    names = ep['names'].split(','); ctx = {'SESS': 1.0 if ep['sess'] == 'RTH' else 0.0, 'N_NAMES': float(len(names)), 'ZONE_W': (hi - lo) / adr,
           'TOUCH_N': float(ep['touch_n']), 'PRIOR_OUT': float(PRIOR[ep['prior_outcome']]), 'N_ZONES_NEAR': float(ep['n_zones_near']), 'LOG_ADR': np.log(adr),
           'VIX_PCT': cx['vix'], 'MIN_SINCE': float(t - prev[0]) if prev else np.nan, 'PREV_BOUNCE_OI': prev[1] if prev else np.nan,
           'PREV_BOUNCE_PTS': prev[2] if prev else np.nan}
    for f, pre in FAM.items(): ctx['F_' + f] = float(any(n.startswith(pre) for n in names))
    cont = [e for e in eps_before if tres(e) is not None and tres(e) < t and t - tres(e) <= CONT_MAX and e['win_dir'] == bd]
    ctx['CONT'] = float(bool(cont)); ctx['CONT_AGE'] = float(t - max(tres(e) for e in cont)) if cont else np.nan
    ctx['APPR_SPEED'] = bd * (c[t - 1] - c[t - 16]) / adr if t >= 16 else np.nan
    a_ = int(np.searchsorted(ts, t_open + (t - 15) * MIN_US)); vv = A['cv'][w0] - A['cv'][a_]
    ctx['APPR_DELTA'] = bd * ((A['cb'][w0] - A['cb'][a_]) - (A['cs'][w0] - A['cs'][a_])) / vv if vv > 0 else np.nan
    cc = c[max(0, t - 60):t]; cc = cc[np.isfinite(cc)]; ctx['APPR_DIST'] = float(np.max(np.maximum(lo - cc, cc - hi))) / adr if len(cc) else np.nan
    es_c = A.get('es_c'); s_open = o[RS] if ep['sess'] == 'RTH' else A['d_open']

    def feat(u):
        dec = t_open + (u + 1) * MIN_US; z = int(np.searchsorted(ts, dec)); kz = z - w0; vol = A['cv'][z] - A['cv'][w0]; r = dict(ctx)
        r['LOGT'] = np.log1p(u - t); r['CLOCK'] = float(u)
        r['OI_EP'] = bd * ((A['cb'][z] - A['cb'][w0]) - (A['cs'][z] - A['cs'][w0])) / vol if vol > 0 else np.nan
        m = PL.measures(ts, px, sz, sd, int(np.searchsorted(ts, dec - TRAIL_US)), z, dec)
        r.update(IA15=bd * m[0], HX15=bd * m[3], FA15=bd * m[4], VPIN15=m[8])
        lw, hg = l[u - 14:u + 1], h[u - 14:u + 1]
        if u >= 14 and np.isfinite(lw).all() and np.isfinite(hg).all():
            sl, sh = BKB.slope15(lw), BKB.slope15(hg); r['ROUNDS'] = bd * (sl + sh) * 15 / R; r['SQUEEZE'] = (sl - sh) * 15 / R
        else: r['ROUNDS'] = r['SQUEEZE'] = np.nan
        ky = kz - ft                                                                  # fight ticks known at dec (from the first zone tick)
        r['PEN_BRK'] = (ymax_c[ky - 1] - far * bd) / R if ky >= 1 else np.nan; r['PEN_REJ'] = (near * bd - ymin_c[ky - 1]) / R if ky >= 1 else np.nan
        r['POS'] = bd * (c[u] - (lo + hi) / 2) / R
        if ky >= 2:
            im = int(ymax_i[ky - 1]); j_ = im + int(np.argmin(y[im:ky])); pts = y[im] - y[j_]; a, bz = w0 + ft + im + 1, w0 + ft + j_ + 1; vb = A['cv'][bz] - A['cv'][a] if bz > a else 0.0          # the bounce starts AFTER the deepest-push tick
            r['BOUNCE_PTS'] = pts / R; r['BOUNCE_OI'] = -bd * ((A['cb'][bz] - A['cb'][a]) - (A['cs'][bz] - A['cs'][a])) / vb if vb > 0 else np.nan
        else: r['BOUNCE_PTS'] = r['BOUNCE_OI'] = np.nan
        r['ABSORB'] = cbb[kz] / vol if vol > 0 else np.nan; r['ABS_NET'] = (cbb[kz] - cbr[kz]) / vol if vol > 0 else np.nan
        q = int(np.searchsorted(oe, dec - ORDER_LAG_US, 'right')); bb_, bs_ = cbig_b[q], cbig_s[q]
        r['BIG_IMB'] = bd * (bb_ - bs_) / (bb_ + bs_ + thr); r['BIG_N'] = np.log1p(cbig_n[q]); r['PAIRED'] = float(np.searchsorted(pt, dec - ORDER_LAG_US, 'right'))
        r['B70_IMB'] = bd * (c70_b[q] - c70_s[q]) / (c70_b[q] + c70_s[q] + BU.BUBBLE)
        r30, rcs = cx['ref30'][u], cx['refcs'][u]; v30 = A['v'][max(0, u - 29):u + 1].sum()
        r['RVOL30'] = v30 / r30 if r30 and r30 > 0 else np.nan; r['RVOL_S'] = A['csum_s'][u] / rcs if rcs and rcs > 0 else np.nan
        r['VOL_EP'] = vol / (r30 / 30 * (u - t + 1)) if r30 and r30 > 0 else np.nan
        r['DRIFT_D'] = bd * (c[u] - A['d_open']) / adr; r['DRIFT_S'] = bd * (c[u] - s_open) / adr
        r['RANGE_RATIO'] = (np.nanmax(h[:u + 1]) - np.nanmin(l[:u + 1])) / adr
        if es_c is not None and t >= 15 and np.isfinite(es_c[u]) and np.isfinite(es_c[t - 15]) and np.isfinite(c[t - 15]):
            r['ES_REL'] = bd * 1e4 * ((es_c[u] / es_c[t - 15] - 1) - (c[u] / c[t - 15] - 1))
        else: r['ES_REL'] = np.nan
        bdir, bst, br = brk_at(cx['brk'], u, c[u]); r.update(BRK_ALIGN=float(bdir * bd), BRK_STATUS=float(bst), BRK_R=br)
        return r

    base = {'td': ep['td'], 'ep_t': t, 'names': ep['names'], 'sess': ep['sess'], 'side': ep['side'], 'bd': bd, 'adr': adr, 'R': R}
    haz = []
    for u in range(t, last):
        yv = (1 if ep['res'] == 'BREAK' else 2) if (tres(ep) is not None and u + 1 == last) else 0
        haz.append({**base, 'u': u, 'y': yv, **feat(u)})
    fin = feat(last); res = None
    if tres(ep) is not None:
        res = {**base, 'u': last, **fin, **{k: ep.get(k) for k in ('res', 'win_dir', 'duration', 'to_cut_min', 'entry', 'stop', 'stop_pts', 'void', 'mfe_pts', 'mfe_adr', 'mfe_end')}}
    return haz, res, (last, fin['BOUNCE_OI'], fin['BOUNCE_PTS'])


def day_rows(arg):
    d, b, eps, cx = arg[:4]; cut_us = arg[4] if len(arg) > 4 else None
    A = day_arrays(d, b, cut_us) if eps else None
    if A is None: return [], []
    H, Rz, prevs, done = [], [], {}, []
    for ep in sorted(eps, key=lambda e: e['t']):
        key = ','.join(sorted(ep['names'].split(',')))
        hz, rr, pv = ep_rows(ep, A, cx, prevs.get(key), done)
        H += hz; prevs[key] = pv; done.append(ep)
        if rr is not None: Rz.append(rr)
    return H, Rz


# ---------------------------------------------------------------- build, tests
def order_p99(d):
    s = store.load_session(d)
    if s is None or len(s) < 1000: return d, np.nan
    _, _, osd, oq, _ = BU.orders(s['ts_us'].to_numpy(np.int64), s['price'].to_numpy(float), s['size'].to_numpy(float), s['side'].to_numpy(np.int64))
    return d, float(np.quantile(oq[osd != 0], 0.99))


def prepare(a, z, workers=4, shift=0.0):
    """Bars, levels, references, episodes for trade dates a..z (50 earlier sessions for ADR20 / levels / refs). Returns (B, args) with args per day for day_rows."""
    from multiprocessing import Pool
    path = os.path.join(ROOT, 'scratch', 'msm', 'ticks') if a >= '2023' else os.path.join(ROOT, 'scratch', 'stat_model', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    i0 = max(0, next(i for i, x in enumerate(allx) if x >= a) - 50); dates = [x for x in allx[i0:] if x <= z]
    with Pool(workers, initializer=L._init, initargs=(path,)) as P:
        B = [x for x in P.map(L.day_pass, dates, chunksize=4) if x is not None]; P99 = dict(P.map(order_p99, [b['d'] for b in B], chunksize=4))
    B.sort(key=lambda x: x['d']); Ls = L.day_levels(B); refs = vol_refs(B); vix = vix_pct(); args = []
    for k, b in enumerate(B):
        if not (a <= b['d'] <= z) or b['d'] not in refs or k == 0: continue
        eps = F.day_episodes(B, k, Ls, shift)
        if not eps: continue
        short = bool(np.isfinite(b['c'][RS:RS + 390]).sum() < BRK_FULL)
        cx = {'thr': P99[B[k - 1]['d']], 'ref30': refs[b['d']][0], 'refcs': refs[b['d']][1], 'vix': vix.get(b['d'], np.nan), 'brk': brk_trades(b), 'short': short}
        args.append((b['d'], {x: b[x] for x in ('o', 'h', 'l', 'c', 'v', 'eoc')}, eps, cx))
    return path, B, Ls, args


def selftest():
    ok = []
    # BRK: ON range 100-110 (all night), RTH drifts inside, slot RS+5 trades 110.25 (break up), entry open RS+6 = 110.5, D = 10.5, target 121, stop 107.75
    o = np.full(NS, 105.0); h = o + 1; l = o - 1; c = o.copy(); h[:RS] = 110.0; l[:RS] = 100.0
    h[RS + 5] = 110.25; c[RS + 5] = 110.0; o[RS + 6] = 110.5; c[RS + 6:] = 112.0; o[RS + 7:] = 112.0; h[RS + 6:] = 113.0; l[RS + 6:] = 109.0
    h[RS + 40] = 121.0
    b = {'o': o, 'h': h, 'l': l, 'c': c, 'v': np.ones(NS), 'eoc': False}; tr = brk_trades(b); on = [x for x in tr if x[0] == 'ON']
    ok.append(('BRK ON break up at RS+5, entry 110.5, stop 107.75, target 121', len(on) == 1 and on[0][1] == RS + 5 and on[0][2] == 1 and on[0][4] == 110.5
               and on[0][5] == 107.75 and on[0][6] == 121.0 and on[0][7] == RS + 40 and on[0][8] == 1))
    ok.append(('BRK state: none before, waiting on the break bar, open +0.55 stop units, won only from the target bar', brk_at(on, RS + 4, 105)[1] == 0
               and brk_at(on, RS + 5, 110)[1] == 1 and abs(brk_at(on, RS + 10, 112.0)[2] - 1.5 / 2.75) < 1e-9 and brk_at(on, RS + 39, 112)[1] == 1 and brk_at(on, RS + 40, 121)[1] == 2))
    ok.append(('BRK: a short session never trades', brk_trades(b, short=True) == []))
    # one synthetic fight: zone 1000, approach from above (side +1, break frame bd = -1). Minute t = 100: big sells hit 1000 (break-side aggression, absorbed),
    # a 40-lot buy and a 40-lot sell inside the zone in the SAME second (paired), then a 10-pt bounce on thin buying.
    t0 = 100; S = 1_000_000; ts = []; px = []; sz = []; sd = []
    def add(sec, p, q, s_):
        ts.append(int(t0 * 60 * S + sec * S)); px.append(p); sz.append(q); sd.append(s_)
    for i in range(60): add(-60 + i, 1010 - i / 6, 2, -1)                                  # approach minute t-1 (selling, falling)
    for i in range(20): add(1 + i, 1000.0, 10, -1)                                          # sellers hit the level
    add(25, 1000.0, 40, 1); add(25.0005, 1000.0, 1, 1); add(25.4, 1000.0, 40, -1)           # paired second 25 (a 41-lot buy, a 40-lot sell)
    for i in range(30): add(30 + i, 1000.25 + i / 3, 1, 1)                                   # hollow bounce: +10 pts on 30 lots of buying
    A = {'ts': np.array(ts, np.int64), 'px': np.array(px), 'sz': np.array(sz, float), 'sd': np.array(sd, np.int64), 't_open': 0, 'es_c': None}
    o = np.full(NS, np.nan); h = o.copy(); l = o.copy(); c = o.copy()
    o[:t0] = 1010; h[:t0] = 1011; l[:t0] = 1009; c[:t0] = 1010; o[t0], h[t0], l[t0], c[t0] = 1010, 1010, 1000, 1009.9
    A = finish_arrays(A, {'o': o, 'h': h, 'l': l, 'c': c, 'v': np.ones(NS)})
    ep = {'t': t0, 'lo': 1000.0, 'hi': 1000.0, 'adr': 100.0, 'side': 1, 'names': 'PD_L', 'sess': 'GLX', 'touch_n': 2, 'prior_outcome': 'REJECT', 'n_zones_near': 0,
          'td': 'X', 't_res': t0 + 1, 'res': 'REJECT', 'win_dir': 1}
    cx = {'thr': 35.0, 'ref30': np.full(NS, 60.0), 'refcs': np.full(NS, 600.0), 'vix': 0.5, 'brk': []}
    hz, rr, pv = ep_rows(ep, A, cx, None, [])
    r = hz[0] if hz else {}
    ok.append(('one hazard row (u = t), y = REJECT at t + 1', len(hz) == 1 and r.get('u') == t0 and r.get('y') == 2))
    ok.append(('break frame: the sellers at the level make OI_EP > 0 and ABSORB > 0.5', r.get('OI_EP', 0) > 0 and r.get('ABSORB', 0) > 0.5))
    ok.append(('hollow bounce: 10 pts (R = 6) on 30 lots of buying after the low tick -> BOUNCE_PTS ~1.65, BOUNCE_OI = 1', abs(r.get('BOUNCE_PTS', 0) - 9.92 / 6) < 0.02 and r.get('BOUNCE_OI', 0) == 1.0))
    ok.append(('paired: the same-second 41 buy / 40 sell inside the zone counts once; big imbalance ~0 in the break frame', r.get('PAIRED') == 1.0 and abs(r.get('BIG_IMB', 9)) < 0.05))
    ok.append(('context: flat approach bars -> speed 0, all-sell approach -> APPR_DELTA +1 in the break frame, touch 2 / prior REJECT carried', r.get('TOUCH_N') == 2 and r.get('PRIOR_OUT') == 2 and r.get('APPR_SPEED') == 0 and r.get('APPR_DELTA') == 1.0))
    ok.append(('penetration from the first zone tick: PEN_BRK 0 (never below 1000), PEN_REJ ~1.65 (back up 9.92, the approach prices excluded)',
               abs(r.get('PEN_BRK', 9)) < 1e-9 and abs(r.get('PEN_REJ', 0) - 9.92 / 6) < 0.02))
    ok.append(('previous-episode tuple = (end minute, final bounce)', pv[0] == t0 + 1 and abs(pv[2] - r['BOUNCE_PTS']) < 1e-9))
    for nm, v in ok: print('PASS' if v else 'FAIL', nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


def prefix_test(days=('2023-09-12', '2024-06-26'), cuts=(600, RS + 75)):
    """cv-031: rebuild each day with ticks < (cut + 1) min and bars after `cut` deleted; every input row at u <= cut - 1 must be identical (outcomes not read)."""
    import copy
    bad = 0; n = 0
    for d in days:
        path, B, Ls, args = prepare(d, d, workers=2); L._init(path); store.TICKS = path
        k = next(i for i, b in enumerate(B) if b['d'] == d); arg = next(x for x in args if x[0] == d)
        Hf, _ = day_rows(arg); Hf = pd.DataFrame(Hf)
        for cut in cuts:
            Bt = copy.deepcopy(B); bt = Bt[k]
            for x in ('o', 'h', 'l', 'c', 'v'): bt[x][cut + 1:] = np.nan
            eps = F.day_episodes(Bt, k, Ls); cx = dict(arg[3]); cx['brk'] = brk_trades(bt, short=cx['short'])
            t_open = store.session_open_utc_us(d)
            Ht, _ = day_rows((d, {x: bt[x] for x in ('o', 'h', 'l', 'c', 'v', 'eoc')}, eps, cx, t_open + (cut + 1) * MIN_US)); Ht = pd.DataFrame(Ht)
            fcols = [x for x in Hf.columns if x not in ('y',)]
            a_ = Hf[Hf.u <= cut - 1][fcols].set_index(['ep_t', 'u']); b_ = Ht[Ht.u <= cut - 1][fcols].set_index(['ep_t', 'u']) if len(Ht) else a_.iloc[:0]
            miss = len(a_.index.difference(b_.index)); com = a_.index.intersection(b_.index); X, Y = a_.loc[com], b_.loc[com]
            diff = [cname for cname in X.columns if not X[cname].equals(Y[cname]) and not ((X[cname] == Y[cname]) | (X[cname].isna() & Y[cname].isna())).all()]
            n += len(com); bad += miss + len(diff)
            print(d, 'cut', cut, 'rows compared', len(com), 'missing', miss, 'differing columns', diff)
    print('prefix invariance', 'PASS' if bad == 0 and n > 0 else 'FAIL', f'({n} rows)'); return bad == 0 and n > 0


ERAS = {'learn': ('2023-03-07', '2025-06-30'), 'check': ('2025-07-01', '2026-12-10'), 'confirm': ('2016-09-08', '2022-12-30')}
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight')


def minutes_frame(B, a, z):
    """Minute o / h / l / c per trade date in a..z (for THE TRADE walk; no labels)."""
    return pd.concat([pd.DataFrame({'td': b['d'], 'slot': np.arange(NS), 'o': b['o'], 'h': b['h'], 'l': b['l'], 'c': b['c']}) for b in B if a <= b['d'] <= z], ignore_index=True)


def build_era(era, workers=4, shift=0.0):
    """Hazard + resolution rows for an era (labels included, so a look is logged first; CHECK / CONFIRM are built only when their one look is spent)."""
    from multiprocessing import Pool
    assert era == 'learn' or (era == 'check' and os.path.exists(os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_dir', 'frozen_m1.json'))), \
        'CHECK / CONFIRM are built only after the LEARN models are frozen (prereg, amendment C; row 459 amendment G freezes M1 first)'
    a, z = ERAS[era]
    tag = era if shift == 0 else f'{era}_fake{shift:+.2f}'
    print('look', F.log_look(f'Row 457 stage 2 {tag.upper()} build: level-fight episodes + per-minute fight inputs + who-wins / how-far labels (fits follow)'
                             + ('' if shift == 0 else f'; FAKE ZONES, every level shifted {shift:+.2f} ADR20 (amendment D placebo)'), f'NQ+ES ticks {a}..{z} ({era.upper()})', 0), flush=True)
    path, B, Ls, args = prepare(a, z, workers, shift); print('days with episodes', len(args), 'episodes', sum(len(x[2]) for x in args), flush=True)
    H, Rz = [], []
    with Pool(workers, initializer=L._init, initargs=(path,)) as P:
        for n, (h_, r_) in enumerate(P.imap(day_rows, args, chunksize=2)):
            H += h_; Rz += r_
            if n % 50 == 0: print('days', n, 'hazard rows', len(H), 'resolutions', len(Rz), flush=True)
    os.makedirs(OUT, exist_ok=True); H, Rz = pd.DataFrame(H), pd.DataFrame(Rz)
    H.to_parquet(os.path.join(OUT, f'{tag}_hazard.parquet')); Rz.to_parquet(os.path.join(OUT, f'{tag}_resolutions.parquet'))
    E = pd.DataFrame([dict(e) for x in args for e in x[2]]); E.to_parquet(os.path.join(OUT, f'{tag}_episodes.parquet'))
    if shift == 0: minutes_frame(B, a, z).to_parquet(os.path.join(OUT, f'{era}_minutes.parquet'))
    print('saved', len(H), 'hazard rows', len(Rz), 'resolutions', len(E), 'episodes')


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'prefix', 'build']); ap.add_argument('--era', default='learn')
    ap.add_argument('--workers', type=int, default=4); ap.add_argument('--shift', type=float, default=0.0); a = ap.parse_args()
    if a.phase == 'build': build_era(a.era, a.workers, a.shift); sys.exit(0)
    sys.exit(0 if (selftest() if a.phase == 'selftest' else prefix_test()) else 1)
