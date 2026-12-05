"""The clock push as a seconds-long scalp (register row 314; FROZEN prereg docs/CLOCK_PUSH_SCALP_PREREG_20261205.md; family / claim
clock_push_scalp_20261205). In at market 10 s before a clock boundary, out at market 5 s after it, filled at the first trade with the
needed aggressor side (a buy at the ask, a sell at the bid). T1 = 10:00:00 on the registered STRONG_OPEN event days (a costing of a known
effect); T3 half-hour boundaries 10:30-15:30, T4 09:30:00, T5 overnight hours, each signed by the 30 minutes that just ended.
Stages: selftest | screen (T1 / T2 on all read years; every other cell to 2021-12-31; logs its look first) | size (T1's dollars and plan
table from the saved rows) | check | confirm (survivors of T3-T5 on 2022-01..2025-05-16).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/clock_push.py <stage>"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import opening_half_hour_vault as V  # noqa: E402

OH, Q = V.OH, V.Q
FAMILY = CLAIM = 'clock_push_scalp_20261205'; PREREG = 'docs/CLOCK_PUSH_SCALP_PREREG_20261205.md'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'clock_push'); TICKS = os.path.join(V.ROOT, 'scratch', 'stat_model', 'ticks', 'NQ')
US = 1_000_000; SCREEN_TO, CONFIRM_FROM, END, HALF_AT = '2021-12-31', '2022-01-01', '2025-05-16', '2019-04-30'
ENTRY_S, EXIT_S, EXITS, ENTRY_WAIT, EXIT_WAIT, COMM, ADRS, STRONG = 10, 5, (1, 2, 5, 15, 60), 5, 60, 1.0, (637.9, 910.4), 0.6
H = 3600; T930, T10 = 9 * H + 1800, 10 * H
HALF = [10 * H + 1800 + 1800 * i for i in range(11)]                              # 10:30:00 .. 15:30:00
QUARTER = [T930 + 900 * i for i in range(26)]                                     # 09:30:00 .. 15:45:00
OVN = [h * H for h in range(1, 9)]                                                # 01:00:00 .. 08:00:00
BOUNDS = sorted(set(QUARTER + OVN + [15 * H + 3000, 16 * H])); ERAS = (('2016-19', 2016, 2019), ('2020-22', 2020, 2022), ('2023-25', 2023, 2025))


def look_once(stage, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{stage}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        win = f'T1 / T2 2016-09-09..{END}; every other cell 2016-09-09..{SCREEN_TO}' if stage == 'screen' else f'{CONFIRM_FROM}..{END}'
        lk = dict(family=FAMILY, dataWindow=f'{win} NQ every trade with its aggressor side around clock boundaries (tick store)', kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/clock_push.py',
                  prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{stage}1', notes=notes)
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=V.ROOT, capture_output=True, text=True); i = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
        if i is None:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(i) + '\n')
    print('look', open(mk).read().strip(), flush=True)


# ---------------------------------------------------------------- one boundary from the trades
def first_side(tx, ix, px, t, wait):
    """Price of the first trade of one aggressor side at or after t, within `wait` seconds; NaN if none."""
    k = int(np.searchsorted(tx, t, 'left'))
    return float(px[ix[k]]) if k < len(tx) and tx[k] - t <= wait * US else np.nan


def boundary_row(ts, px, tb, ib, tsl, isl, t0):
    """Everything one boundary needs: the signal (known 10 s before), both entries, both exits at every horizon, the path, the burst."""
    te = t0 - ENTRY_S * US; i_ref, i_sig, i0 = (int(np.searchsorted(ts, x, 'left')) for x in (t0 - 1800 * US, te, t0))
    if i_ref == 0 or ts[i_sig - 1] < te - 60 * US or ts[i_ref - 1] < t0 - 1860 * US:   # no fresh trade at the reference or before the entry
        return None
    r = dict(sig=float(px[i_sig - 1] - px[i_ref - 1]), p_sig=float(px[i_sig - 1]), p0=float(px[i0 - 1]),
             eb=first_side(tb, ib, px, te, ENTRY_WAIT), es=first_side(tsl, isl, px, te, ENTRY_WAIT),
             fb=first_side(tb, ib, px, t0 - 60 * US, ENTRY_WAIT), fs=first_side(tsl, isl, px, t0 - 60 * US, ENTRY_WAIT))
    for h in EXITS:
        tx = t0 + h * US; r[f'm{h}'] = float(px[int(np.searchsorted(ts, tx, 'left')) - 1])
        r[f'xl{h}'] = first_side(tsl, isl, px, tx, EXIT_WAIT); r[f'xs{h}'] = first_side(tb, ib, px, tx, EXIT_WAIT)   # a long sells at the bid, a short buys at the ask
    sec = np.searchsorted(ts, t0 + np.arange(-120, 2) * US, 'left'); c = np.diff(sec).astype(float)
    r['burst'] = float(c[-1] / max(np.median(c[:-1]), 1.0))
    return r


def day_worker(a):
    d, con, bounds = a; f = os.path.join(TICKS, d + '.parquet')
    if not os.path.exists(f) or json.load(open(f.replace('.parquet', '.meta.json'))).get('code') != con:
        return []
    X = pd.read_parquet(f, columns=['ts_us', 'price', 'side']); ts, px, sd = X.ts_us.to_numpy(), X.price.to_numpy(float), X.side.to_numpy()
    if not (np.diff(ts) >= 0).all():
        o = np.argsort(ts, kind='stable'); ts, px, sd = ts[o], px[o], sd[o]
    ib, isl = np.flatnonzero(sd > 0), np.flatnonzero(sd < 0); tb, tsl = ts[ib], ts[isl]; out = []
    clock = lambda b: int(pd.Timestamp(f'{d} {b // H:02d}:{b % H // 60:02d}:00', tz='America/New_York').value // 1000)   # noqa: E731
    i9 = int(np.searchsorted(ts, clock(T930), 'left')); p_open = float(px[i9 - 1]) if i9 > 0 else np.nan
    for b in bounds:
        r = boundary_row(ts, px, tb, ib, tsl, isl, clock(b))
        if r is not None:
            r.update(date=d, b=b, sig_day=(r['p_sig'] - p_open) if b > T930 else np.nan); out.append(r)
    return out


def build(first, last, bounds_to, tag):
    """Rows for every session of the registered opening table in [first, last]: all boundaries up to `bounds_to`, 10:00:00 only after it."""
    from multiprocessing import Pool
    B = V.frame('NQ', 'calib'); E = V.table(B, 599, 'er'); del B
    E = E[(E.trade_date >= pd.Timestamp(first)) & (E.trade_date <= pd.Timestamp(last))].copy(); E['date'] = E.trade_date.dt.strftime('%Y-%m-%d')
    tasks = [(d, c, BOUNDS if d <= bounds_to else [T10]) for d, c in zip(E.date, E.contract)]
    with Pool(3) as pool:
        R = [r for day in pool.imap(day_worker, tasks, chunksize=8) for r in day]
    Z = pd.DataFrame(R).merge(E[['date', 'trade_date', 'adr', 's', 'fifth', 'p']], on='date', how='left'); Z.to_parquet(os.path.join(OUT, f'rows_{tag}.parquet'))
    print(f'{tag}: sessions {len(E)}, with a trade file {Z.date.nunique()}, boundary rows {len(Z)}', flush=True)
    return Z


# ---------------------------------------------------------------- the trade and its statistics
def g_points(Z, side, h=EXIT_S, early=False):
    """Points between the two fills for the given side (+1 long: buy at the ask, sell at the bid), before commission."""
    eb, es = (Z.fb, Z.fs) if early else (Z.eb, Z.es)
    return np.where(np.asarray(side) > 0, Z[f'xl{h}'].to_numpy(float) - eb.to_numpy(float), es.to_numpy(float) - Z[f'xs{h}'].to_numpy(float))


def strong(Z, col='sig'):
    """Per boundary: the move's size among the same boundary's previous 60 days (no lookahead); returns (event flag, side)."""
    idx = Z.index; assert idx.is_unique
    Z = Z.sort_values(['b', 'date']); a = (Z[col].abs() / Z.adr).to_numpy(float); pa = np.full(len(Z), np.nan)
    for _, ix in Z.groupby('b').indices.items():
        pa[ix] = OH.prior_pct(a[ix])
    ev = pd.Series((pa >= STRONG) & (Z[col].to_numpy(float) != 0), index=Z.index); sd = pd.Series(np.sign(Z[col].to_numpy(float)), index=Z.index)
    return ev.loc[idx], sd.loc[idx]                                                # back in the caller's row order (rows and sides are then used by position)


def stat(Z, side, h=EXIT_S, early=False):
    g = g_points(Z, side, h, early); ok = np.isfinite(g) & (Z.adr.to_numpy(float) > 0); Z, g, sd = Z[ok], g[ok], np.asarray(side, float)[ok]
    if len(Z) < 30:
        return dict(n=int(len(Z)))
    x = g / Z.adr.to_numpy(float); p, ci, _ = V.p_one(x, Z.trade_date.to_numpy()); mid = sd * (Z[f'm{h}'].to_numpy(float) - Z.p_sig.to_numpy(float)) / Z.adr.to_numpy(float)
    usd = lambda adr: 2 * (x * adr - COMM)                                        # noqa: E731
    yr = pd.to_datetime(Z.trade_date).dt.year.to_numpy(); net = usd(ADRS[0])
    return dict(n=int(len(Z)), fills_pct=float(100 * x.mean()), ci90=[100 * ci[0], 100 * ci[1]], p=p, mid_pct=float(100 * mid.mean()), spread_pts=float(np.nanmean((Z.eb - Z.es) + (Z[f'xs{h}'] - Z[f'xl{h}'])) / 2),
                won=int((g > 0).sum()), lost=int((g < 0).sum()), flat=int((g == 0).sum()), usd={str(a): float(usd(a).mean()) for a in ADRS}, sharpe=float(net.mean() / net.std()), sd_usd=float(net.std()),
                as_traded_pts={k: [int(((yr >= a) & (yr <= b)).sum()), float((g[(yr >= a) & (yr <= b)] - COMM).mean()) if ((yr >= a) & (yr <= b)).any() else np.nan] for k, a, b in ERAS},
                eras_pct={k: float(100 * x[(yr >= a) & (yr <= b)].mean()) if ((yr >= a) & (yr <= b)).any() else np.nan for k, a, b in ERAS},
                halves_pct=[float(100 * x[Z.date.to_numpy() <= HALF_AT].mean()) if (Z.date <= HALF_AT).any() else np.nan, float(100 * x[Z.date.to_numpy() > HALF_AT].mean()) if (Z.date > HALF_AT).any() else np.nan])


def line(name, r):
    if r.get('n', 0) < 30:
        return print(f'{name}: n {r.get("n", 0)} (too few)', flush=True)
    print(f"{name}: n {r['n']} | between the two fills {r['fills_pct']:+.3f}% of ADR20 [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] one-sided p {r['p']:.4f} | last-trade path {r['mid_pct']:+.3f}% | spread cost of the round trip about {r['spread_pts']:.2f} pt | "
          f"won / lost / flat {r['won']} / {r['lost']} / {r['flat']} | $ per MNQ after 1.0 pt at ADR 637.9 {r['usd']['637.9']:+.2f}, at 910 {r['usd']['910.4']:+.2f}; mean / SD {r['sharpe']:+.3f} (SD ${r['sd_usd']:.0f}) | "
          f"by era % {json.dumps({k: round(v, 3) for k, v in r['eras_pct'].items()})} as traded net pts {json.dumps({k: [v[0], round(v[1], 2)] for k, v in r['as_traded_pts'].items()})} | halves % {[round(v, 3) for v in r['halves_pct']]}", flush=True)


def holm(ps):
    o = np.argsort(ps); adj = np.empty(len(ps)); run = 0.0
    for rank, i in enumerate(o):
        run = max(run, (len(ps) - rank) * ps[i]); adj[i] = min(run, 1.0)
    return [float(v) for v in adj]


def cells(Z):
    """The three counted cells on the rows given: (name, rows, side)."""
    ev, sd = strong(Z); out = []
    for name, bs in (('T3 half-hour boundaries 10:30-15:30', HALF), ('T4 09:30:00', [T930]), ('T5 overnight hours 01:00-08:00', OVN)):
        m = ev & Z.b.isin(bs); out.append((name, Z[m], sd[m]))
    return out


A1 = (('C0945 09:45:00, with the last 30 minutes', T930 + 900, 'sig', 1), ('C1015 10:15:00, with the last 30 minutes', T10 + 900, 'sig', 1), ('C1030 10:30:00, with the last 30 minutes', T10 + 1800, 'sig', 1),
      ('C1550 15:50:00, with the last 30 minutes', 15 * H + 3000, 'sig', 1), ('F1600 16:00:00, AGAINST the session-so-far move', 16 * H, 'sig_day', -1))


def a1_cells(Z):
    """Amendment A1's named cells (chosen on the screen years by a fixed rule): (name, rows, side)."""
    out = []; ev, sd = strong(Z); D = Z[Z.sig_day.notna()]; evd, sdd = strong(D, 'sig_day')
    for name, b, col, sign in A1:
        q, e, d = (Z, ev, sd) if col == 'sig' else (D, evd, sdd); m = e & (q.b == b); out.append((name, q[m], sign * d[m]))
    return out


def a1screen():
    """The named cells on the screen years, from the saved rows (already read under the screen look)."""
    Z = pd.read_parquet(os.path.join(OUT, 'rows_screen.parquet')); Z = Z[Z.date <= SCREEN_TO]
    for name, q, sd in a1_cells(Z):
        r = stat(q, sd); line(name, r); x = g_points(q, sd) / q.adr.to_numpy(float); print(f"   SD of one trade {100 * np.nanstd(x):.2f}% of ADR20 -> SE on about 330 later trades {100 * np.nanstd(x) / np.sqrt(330):.3f}%")


# ---------------------------------------------------------------- stages
def screen():
    look_once('screen', 3 + 12 + len(BOUNDS), 'Row 314 screen: the clock push priced as a seconds-long scalp with aggressor-side fills. T1 / T2 = 10:00:00 on the opening rule days (costing, all read years); T3 / T4 / T5 counted to 2021; the rest described',
              dict(entry_s=ENTRY_S, exit_s=EXIT_S, exits=EXITS, comm_pts=COMM, adr_refs=ADRS, strong=STRONG))
    Z = build('2016-09-09', END, SCREEN_TO, 'screen'); T = Z[Z.b == T10]; res = {}
    print('--- 10:00:00, the registered opening rule (all read years; a costing, not a new test)')
    res['T1'] = stat(T[T.fifth], T[T.fifth].s); line('T1 event days, in 10 s before, out 5 s after', res['T1'])
    res['T2'] = stat(T[~T.fifth], T[~T.fifth].s); line('T2 all other days (side of the median)', res['T2'])
    for h in EXITS:
        res[f'T1_exit{h}'] = stat(T[T.fifth], T[T.fifth].s, h); line(f'   T1 shape, out {h} s after', res[f'T1_exit{h}'])
    res['T1_early'] = stat(T[T.fifth], T[T.fifth].s, EXIT_S, True); line('   T1 shape, in 60 s before, out 5 s after', res['T1_early'])
    for nm, m in (('burst >= 10 (report-like, known only afterwards)', T.burst >= 10), ('burst 3-10', (T.burst >= 3) & (T.burst < 10)), ('burst < 3', T.burst < 3)):
        q = T[T.fifth & m]; line(f'   T1 by {nm}', stat(q, q.s))
    t1 = res['T1']; res['T1_verdict'] = 'WORTH A FORWARD TEST' if (t1['p'] < 0.01 and t1['fills_pct'] > 0 and min(t1['eras_pct'].values()) > 0 and t1['usd']['637.9'] >= 3 and t1['sharpe'] >= 0.10) else 'NOT WORTH IT AS A SCALP'
    print('T1 verdict:', res['T1_verdict'])
    S = Z[Z.date <= SCREEN_TO]; C = cells(S); rs = [stat(q, sd) for _, q, sd in C]; adj = holm([r.get('p', 1.0) for r in rs])
    print(f'--- counted cells, screen years to {SCREEN_TO} (one-sided, Holm over three at 0.10)')
    for (name, _, _), r, a in zip(C, rs, adj):
        r['holm'] = a; r['survives'] = bool(r.get('n', 0) >= 30 and a < 0.10 and r['usd']['637.9'] > 0 and min(r['halves_pct']) > 0)
        line(name, r); print(f"   Holm p {a:.4f} -> {'SURVIVES the screen' if r['survives'] else 'does not survive'}"); res[name[:2]] = r
    print('--- described, screen years: each boundary, strong last-30-minute move, its side [n / fills % / last-trade path % / $ at 637.9]')
    ev, sd = strong(S); evd, sdd = strong(S[S.sig_day.notna()], 'sig_day'); rows = []
    for b in BOUNDS:
        r = stat(S[ev & (S.b == b)], sd[ev & (S.b == b)]); q = S[S.sig_day.notna()]; r2 = stat(q[evd & (q.b == b)], sdd[evd & (q.b == b)]) if b > T930 else {}
        rows.append(f"{b // H:02d}:{b % H // 60:02d} {r.get('n', 0)} / {r.get('fills_pct', np.nan):+.3f} / {r.get('mid_pct', np.nan):+.3f} / {r.get('usd', {}).get('637.9', np.nan):+.2f}"
                    + (f" (session-so-far side: {r2.get('fills_pct', np.nan):+.3f} / {r2.get('mid_pct', np.nan):+.3f})" if r2.get('n', 0) >= 30 else ''))
    print('   ' + ' | '.join(rows), flush=True)
    json.dump(res, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=float)


def size():
    """T1's dollars per MNQ and a rough plan table, from the saved rows (no new read)."""
    Z = pd.read_parquet(os.path.join(OUT, 'rows_screen.parquet')); T = Z[(Z.b == T10) & Z.fifth]; g = g_points(T, T.s); ok = np.isfinite(g); T, g = T[ok], g[ok]
    per_year = len(T) / ((pd.Timestamp(END) - pd.Timestamp('2016-09-09')).days / 365.25); rng = np.random.default_rng(314_001)
    for adr in ADRS:
        u = 2 * (g / T.adr.to_numpy(float) * adr - COMM); w = T.assign(u=u).sort_values('u')
        print(f"ADR {adr}: per MNQ per trade mean ${u.mean():+.2f}, SD ${u.std():.2f}, median ${np.median(u):+.2f}, worst 1% ${np.percentile(u, 1):+.0f}, worst ${u.min():+.0f}, best ${u.max():+.0f}; {per_year:.0f} trades a year -> ${u.mean() * per_year:+.0f} a year per MNQ")
        print('   five worst: ' + ' | '.join(f"{r.date} ${r.u:+.0f} (burst x{r.burst:.0f})" for r in w.head(5).itertuples()))
        for plan, target, limit, cap in (('50K', 3000, 2000, 40), ('150K', 9000, 4500, 100)):
            for n in (5, 10, 20, 40, 60, 100):
                if n > cap:
                    continue
                draws = rng.choice(u, (4000, int(per_year * 3))) * n; bal = np.cumsum(draws, axis=1); peak = np.maximum.accumulate(np.maximum(bal, 0), axis=1)
                bust = (bal <= np.concatenate([np.zeros((len(bal), 1)), peak[:, :-1]], axis=1) - limit); hit = bal >= target
                tb = np.where(bust.any(axis=1), bust.argmax(axis=1), 10**9); th = np.where(hit.any(axis=1), hit.argmax(axis=1), 10**9); passed = th < tb
                print(f"   {plan} plan ({limit} trailing, {target} target), {n} MNQ: ${u.mean() * n:+.0f} a trade, ${u.mean() * n * per_year / 252:+.0f} a trading day, SD ${u.std() * n:.0f} a trade, worst seen ${u.min() * n:+.0f} | "
                      f"passes {passed.mean():.2f}, busts first {(tb < th).mean():.2f}, undecided in 3 years {((tb == 10**9) & (th == 10**9)).mean():.2f}; median trades to pass {np.median(th[passed]) if passed.any() else float('nan'):.0f}")


def confirm(dry=False):
    res = json.load(open(os.path.join(OUT, 'screen.json'))); keep = [k for k in ('T3', 'T4', 'T5') if res.get(k, {}).get('survives')]
    if not keep and not dry:
        return print('no cell survived the screen; the later years stay unread')
    if dry:
        Z = pd.read_parquet(os.path.join(OUT, 'rows_screen.parquet')); Z = Z[Z.date <= SCREEN_TO]; keep = keep or ['T3', 'T4', 'T5']; print('CHECK on the screen years (no new read); cells', keep)
    else:
        look_once('confirm', len(keep) + len(A1), f'Row 314 confirm (Amendment A1): {keep} + the five named clock cells on {CONFIRM_FROM}..{END}, one Holm over all', dict(cells=keep + [a[0].split(' ')[0] for a in A1])); A = pd.read_parquet(os.path.join(OUT, 'rows_screen.parquet'))
        N = build(CONFIRM_FROM, END, END, 'confirm'); Z = pd.concat([A[A.date <= SCREEN_TO], N[N.b != T10]], ignore_index=True)      # the screen years only feed the rolling 60-day reference
    C = [(n, q[q.date >= CONFIRM_FROM] if not dry else q, sd[q.date >= CONFIRM_FROM] if not dry else sd, 0.0) for n, q, sd in cells(Z) if n[:2] in keep]
    C += [(n, q[q.date >= CONFIRM_FROM] if not dry else q, sd[q.date >= CONFIRM_FROM] if not dry else sd, 3.0) for n, q, sd in a1_cells(Z)]      # Amendment A1: one Holm over all of them
    rs = [stat(q, sd) for _, q, sd, _ in C]; adj = holm([r.get('p', 1.0) for r in rs]); out = {}
    for (name, _, _, floor), r, a in zip(C, rs, adj):
        ok = bool(r.get('n', 0) >= 30 and a < 0.05 and r['usd']['637.9'] > 0 and r['usd']['637.9'] >= floor); r['holm'] = a; r['confirmed'] = ok; out[name.split(' ')[0]] = r
        line(name, r); print(f"   Holm p {a:.4f} over {len(C)}, dollar floor {floor:.0f} -> {'CONFIRMED' if ok else 'NOT SUPPORTED'}")
    json.dump(out, open(os.path.join(OUT, 'check.json' if dry else 'confirm.json'), 'w'), indent=1, default=float)


def selftest():
    t0 = 1_700_000_000 * US; ts, px, sd = [], [], []
    for k in range(-2000, 100):                                                   # one buy at the ask and one sell at the bid every second; +4 pts from the boundary on
        base = 100.0 + (4.0 if k >= 0 else 0.0); ts += [t0 + k * US + 100_000, t0 + k * US + 600_000]; px += [base, base - 0.25]; sd += [1, -1]
    ts, px, sd = np.array(ts), np.array(px), np.array(sd); ib, isl = np.flatnonzero(sd > 0), np.flatnonzero(sd < 0)
    r = boundary_row(ts, px, ts[ib], ib, ts[isl], isl, t0); Z = pd.DataFrame([r])
    assert r['eb'] == 100.0 and r['es'] == 99.75 and r['xl5'] == 103.75 and r['xs5'] == 104.0, r
    assert g_points(Z, [1])[0] == 3.75 and g_points(Z, [-1])[0] == -4.25 and r['sig'] == 0.0 and abs(r['burst'] - 1.0) < 1e-9
    assert first_side(ts[ib], ib, px, ts[-1] + 6 * US, 5) != first_side(ts[ib], ib, px, ts[-1] + 6 * US, 5)             # NaN when no trade follows
    assert holm([0.01, 0.04, 0.5]) == [0.03, 0.08, 0.5]
    D = pd.DataFrame({'date': [f'2020-01-{1 + i // 2:02d}' for i in range(160)][:160], 'b': [1, 2] * 80, 'adr': 100.0}); D['date'] = [f'd{i // 2:03d}' for i in range(160)]
    D['sig'] = np.where(D.b == 1, 5.0, -3.0) * (1 + (np.arange(160) // 2) / 100.0)   # boundary 1 always up and growing, boundary 2 always down and growing
    ev, sd = strong(D); assert (ev.index == D.index).all() and (sd[D.b == 1] == 1).all() and (sd[D.b == 2] == -1).all() and ev[60:].all() and not ev[:60].any()
    print('selftest ok: a long pays the ask before and gets the bid after (+3.75 of a +4.00 jump), a short loses 4.25; Holm steps as written')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'screen', 'size', 'a1screen', 'check', 'confirm']); a = ap.parse_args()
    {'selftest': selftest, 'screen': screen, 'size': size, 'a1screen': a1screen, 'check': lambda: confirm(True), 'confirm': confirm}[a.stage]()
