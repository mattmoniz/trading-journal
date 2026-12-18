"""Row 631 EXPLORE (docs/DEPTH_LEAN_FROM_PIVOTS_EXPLORE_20261217.md, frozen before any outcome): cumulative resting-depth lean since the last major pivot (the user 12-17).
scan NQ [days]  -> per-second committed-book record per explore day (no outcome): best bid/ask, resting lots within 10/40/160 ticks per side, order counts within 40,
                   gross adds / removals within 40 ticks of each side's best. Replay = wall_numbers.py's (CLEAR batches applied at their commit flag).
map NQ          -> logs the EXPLORE look, then pivots / readings / decision points / outcomes as frozen in the doc.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/depth_lean.py scan NQ"""
import os
import struct
import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402
import flash_lines as FL  # noqa: E402
from book_signatures import SIZE, _best_bid, _best_ask, EXPLORE_END  # noqa: E402

OUT = os.path.join(M.ROOT, 'scratch', 'tape_state', 'depth_lean')
COLS = ['sec', 'bb', 'ba', 'b10', 'a10', 'b40', 'a40', 'b160', 'a160', 'nb40', 'na40', 'addb', 'adda', 'remb', 'rema']
NC = len(COLS)


@njit(cache=True)
def _snap(B, A, NB, NA, bb, ba, row):
    for d in range(160):
        if bb - d >= 0:
            v = B[bb - d]
            if d < 10: row[3] += v
            if d < 40: row[5] += v; row[9] += NB[bb - d]
            row[7] += v
        if ba + d < SIZE:
            v = A[ba + d]
            if d < 10: row[4] += v
            if d < 40: row[6] += v; row[10] += NA[ba + d]
            row[8] += v


@njit(cache=True)
def _run(t, cmd, fl, tk, q, no, B, A, NB, NA, TB, TA, TNB, TNA, st, acc, sec0, out):
    """st: [in_clear, bb, ba, cur_sec_index]; acc: running [addb, adda, remb, rema] of the current second; out row k = second sec0 + k (state at its end)."""
    nsec = out.shape[0]
    for i in range(len(t)):
        s = t[i] // 1_000_000 - sec0
        while st[3] < s and st[3] < nsec:                 # close every second that ended before this record
            k = st[3]
            if k >= 0:
                st[1] = _best_bid(B, st[1]); st[2] = _best_ask(A, st[2])
                row = out[k]; row[0] = sec0 + k
                if 0 < st[1] < st[2] < SIZE - 1:
                    row[1] = st[1]; row[2] = st[2]; _snap(B, A, NB, NA, st[1], st[2], row)
                row[11] = acc[0]; row[12] = acc[1]; row[13] = acc[2]; row[14] = acc[3]
            acc[:] = 0; st[3] += 1
        c = cmd[i]; ix = tk[i]
        if c == 1:
            st[0] = 1; TB[:] = 0; TA[:] = 0; TNB[:] = 0; TNA[:] = 0
            continue
        if 0 <= ix < SIZE:
            if st[0] == 1:
                if c == 2 or c == 4: TB[ix] = q[i]; TNB[ix] = no[i]
                elif c == 3 or c == 5: TA[ix] = q[i]; TNA[ix] = no[i]
                elif c == 6: TB[ix] = 0; TNB[ix] = 0
                elif c == 7: TA[ix] = 0; TNA[ix] = 0
            else:
                if c == 2 or c == 4 or c == 6:
                    nv = q[i] if c != 6 else 0; dv = nv - B[ix]
                    if st[1] > 0 and ix >= st[1] - 40:
                        if dv > 0: acc[0] += dv
                        else: acc[2] -= dv
                    B[ix] = nv; NB[ix] = no[i] if c != 6 else 0
                elif c == 3 or c == 5 or c == 7:
                    nv = q[i] if c != 7 else 0; dv = nv - A[ix]
                    if st[2] > 0 and ix <= st[2] + 40:
                        if dv > 0: acc[1] += dv
                        else: acc[3] -= dv
                    A[ix] = nv; NA[ix] = no[i] if c != 7 else 0
        if st[0] == 1 and (fl[i] & 1):
            B[:] = TB; A[:] = TA; NB[:] = TNB; NA[:] = TNA; st[0] = 0


def scan_day(args):
    root, d = args
    out_f = os.path.join(OUT, root, f'{d}.npy')
    if os.path.exists(out_f): return d, 'cached'
    path = M.files_for(root, d)
    if path is None: return d, 'no file'
    with open(path, 'rb') as f: _m, hs, _rs, _v = struct.unpack('<4sIII', f.read(16))
    mm = np.memmap(path, dtype=M.REC, mode='r', offset=hs); sc = M.scale_of(root, path); tick = M.TICK[root]
    px0 = float(np.median(mm['px'][:200_000][mm['px'][:200_000] > 0])) / sc; base = int(round(px0 / tick)) - SIZE // 2
    sec0 = int(mm['t'][0] // 1_000_000); sec1 = int(mm['t'][-1] // 1_000_000); nsec = sec1 - sec0 + 1
    B, A, NB, NA, TB, TA, TNB, TNA = (np.zeros(SIZE, np.int64) for _ in range(8))
    st = np.array([0, -1, -1, 0], np.int64); acc = np.zeros(4, np.int64); out = np.zeros((nsec, NC), np.int64)
    for a in range(0, len(mm), 5_000_000):
        ch = mm[a:min(a + 5_000_000, len(mm))]; tk = (np.rint(ch['px'].astype(np.float64) / sc / tick) - base).astype(np.int64); tk[ch['px'] <= 0] = -1
        _run(np.ascontiguousarray(ch['t']), np.ascontiguousarray(ch['cmd']), np.ascontiguousarray(ch['fl']), tk, np.ascontiguousarray(ch['q']).astype(np.int64),
             np.ascontiguousarray(ch['no']).astype(np.int64), B, A, NB, NA, TB, TA, TNB, TNA, st, acc, sec0, out)
    out = out[out[:, 1] > 0]                                    # seconds with a valid two-sided book
    out[:, 1] += base; out[:, 2] += base                          # absolute ticks
    os.makedirs(os.path.dirname(out_f), exist_ok=True); np.save(out_f, out)
    return d, f'{len(out)} seconds'


# ---------------------------------------------------------------- map (outcomes; EXPLORE look logged first)
H_PRIMARY, H_DESC = 0.10, 0.05
MS = (1, 2, 3)
FP = 0.5                          # first passage: a further 0.5 H with the leg vs 0.5 H against
DRAWS = 500


@njit(cache=True)
def _zigzag(mid, H, out_pt):
    """Causal zigzag on per-second mid (ticks). Decision points: the first second the current leg's extent from its confirmed pivot reaches m*H (m = 1..3).
    out_pt rows: [i_decision, i_pivot, d, m, pivot_price]. Returns the count."""
    n = len(mid); k = 0; d = 0; piv = 0; piv_p = mid[0]; hx = mid[0]; hx_i = 0; lx = mid[0]; lx_i = 0; mdone = 0
    for i in range(n):
        p = mid[i]
        if d == 0:
            if p > hx: hx = p; hx_i = i
            if p < lx: lx = p; lx_i = i
            if p - lx >= H: d = 1; piv = lx_i; piv_p = lx; hx = p; hx_i = i; mdone = 0
            elif hx - p >= H: d = -1; piv = hx_i; piv_p = hx; lx = p; lx_i = i; mdone = 0
            else: continue
        elif d == 1:
            if p > hx: hx = p; hx_i = i
            if hx - p >= H:                                 # the high is confirmed: a down-leg from it
                d = -1; piv = hx_i; piv_p = hx; lx = p; lx_i = i; mdone = 0
        else:
            if p < lx: lx = p; lx_i = i
            if p - lx >= H:
                d = 1; piv = lx_i; piv_p = lx; hx = p; hx_i = i; mdone = 0
        ext = d * (p - piv_p)
        while mdone < 3 and ext >= (mdone + 1) * H and k < out_pt.shape[0]:
            mdone += 1; out_pt[k, 0] = i; out_pt[k, 1] = piv; out_pt[k, 2] = d; out_pt[k, 3] = mdone; out_pt[k, 4] = piv_p; k += 1
    return k


@njit(cache=True)
def _passage(mid, sec, i0, d, step, horizon_s):
    """+1 if price goes `step` with d before `step` against (from mid[i0]); -1 the other way; 0 neither before the file ends. Also the d-signed moves at +300 s / +900 s
    (nan past the end; `horizon_s` unused placeholder kept for clarity)."""
    p0 = mid[i0]; fp = 0; m5 = np.nan; m15 = np.nan; s0 = sec[i0]
    for j in range(i0 + 1, len(mid)):
        x = d * (mid[j] - p0)
        if fp == 0:
            if x >= step: fp = 1
            elif x <= -step: fp = -1
        if np.isnan(m5) and sec[j] - s0 >= 300: m5 = x
        if np.isnan(m15) and sec[j] - s0 >= 900: m15 = x
        if fp != 0 and not np.isnan(m15): break
    return fp, m5, m15


def _adr_by_date():
    import importlib.util
    spec = importlib.util.spec_from_file_location('G', os.path.join(M.ROOT, 'scripts', 'edge_plan', 'globex_shorts_day_direction.py')); G = importlib.util.module_from_spec(spec); spec.loader.exec_module(G)
    b = pd.read_parquet(G.BARS, columns=['open', 'high', 'low', 'close', 'contract', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp('2026-05-01')), ('trade_date', '<=', pd.Timestamp(EXPLORE_END))])
    et = b.index.tz_convert('America/New_York'); b['hm'] = et.hour * 100 + et.minute
    return G.session_table(b.reset_index(drop=True)).adr          # ADR20 (points) of each trade date, known before its 18:00 open


def _log_look(tests, label, window):
    import json, subprocess
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='depth_lean_from_pivots_20261217', dataWindow=window, kind='EXPLORE', tests=tests, label=label,
                        script='scripts/tape_state/depth_lean.py', prereg='docs/DEPTH_LEAN_FROM_PIVOTS_EXPLORE_20261217.md', claimSlug='depth_lean_from_pivots_20261217',
                        ref='register row 631 map ' + label[:40]))], cwd=M.ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def points(root, hmult):
    """All decision points of the explore days with their three raw readings and outcomes (no percentile yet)."""
    adr = _adr_by_date(); ds = [d for d in FL.explore_days(root) if os.path.exists(os.path.join(OUT, root, f'{d}.npy'))]; rows = []; thr = {}
    for d in ds:
        X = np.load(os.path.join(OUT, root, f'{d}.npy')); D = pd.DataFrame(X, columns=COLS)
        td = pd.Timestamp(d)
        if td not in adr.index or not np.isfinite(adr.loc[td]): continue
        H = hmult * adr.loc[td] / M.TICK[root]
        et = (M.EPOCH + pd.to_timedelta(D.sec, unit='s')).dt.tz_convert('America/New_York'); emin = (et.dt.hour * 60 + et.dt.minute).to_numpy()
        rth = (emin >= 570) & (emin < 960)
        mid = ((D.bb + D.ba) / 2.0).to_numpy(float); sec = D.sec.to_numpy(np.int64)
        lean = np.log((D.b40.to_numpy(float) + 1) / (D.a40.to_numpy(float) + 1)); cl = np.concatenate([[0.0], np.cumsum(lean)])
        thr[d] = {}
        for part, msk in (('rth', rth), ('glx', ~rth)):
            thr[d][part] = [np.quantile(D[c].to_numpy()[msk], 0.99) if msk.any() else np.nan for c in ('addb', 'adda', 'remb', 'rema')]
        pt = np.zeros((20000, 5)); k = _zigzag(mid, H, pt); pt = pt[:k]
        for i, piv, dd, m, pp in pt:
            i, piv, dd, m = int(i), int(piv), int(dd), int(m)
            fp, m5, m15 = _passage(mid, sec, i, dd, FP * H, 900)
            rows.append(dict(date=d, i=i, piv=piv, d=dd, m=m, sess='rth' if rth[i] else 'glx', H=H, n=i - piv + 1,
                             lean40=dd * (cl[i + 1] - cl[piv]) / (i - piv + 1), fp=fp, m5=m5 / H if np.isfinite(m5) else np.nan, m15=m15 / H if np.isfinite(m15) else np.nan,
                             vals=(D.addb.to_numpy()[piv:i + 1], D.adda.to_numpy()[piv:i + 1], D.remb.to_numpy()[piv:i + 1], D.rema.to_numpy()[piv:i + 1]), emin=int(emin[i])))
    P = pd.DataFrame(rows)
    # SNAPS / PULLS use each side's 99th percentile of the PRIOR 5 days (same session part); fewer than 5 prior days -> nan
    days = sorted(thr); snaps, pulls = [], []
    for r in P.itertuples():
        j = days.index(r.date); prior = days[max(0, j - 5):j]
        if len(prior) < 5: snaps.append(np.nan); pulls.append(np.nan); continue
        q = np.nanmean([thr[x][r.sess] for x in prior], axis=0); ab, aa, rb, ra = r.vals
        nb, na_, nrb, nra = (ab > q[0]).sum(), (aa > q[1]).sum(), (rb > q[2]).sum(), (ra > q[3]).sum()
        beh_add, fr_add = (nb, na_) if r.d == 1 else (na_, nb); beh_rem, fr_rem = (nrb, nra) if r.d == 1 else (nra, nrb)
        snaps.append(float(beh_add - fr_add)); pulls.append(float(fr_rem - beh_rem))
    P['snaps'] = snaps; P['pulls'] = pulls
    return P.drop(columns=['vals'])


def add_pct(P, cols=('lean40', 'snaps', 'pulls')):
    """Percentile of each reading against the same reading at the same (m, session) on PRIOR days only (>= 5 prior days)."""
    days = sorted(P.date.unique()); di = {d: k for k, d in enumerate(days)}; P = P.copy(); P['dk'] = P.date.map(di)
    for c in cols:
        out = np.full(len(P), np.nan)
        for (m, s), g in P.groupby(['m', 'sess']):
            for idx, r in g.iterrows():
                pool = g[(g.dk < r.dk)][c].dropna().to_numpy()
                if g[g.dk < r.dk].date.nunique() < 5 or not np.isfinite(r[c]) or not len(pool): continue
                out[P.index.get_loc(idx)] = ((pool < r[c]).sum() + 0.5 * (pool == r[c]).sum()) / len(pool)
        P[c + '_pct'] = out
    return P


def _gap(X, pc):
    lo, hi = X[X[pc] < 1 / 3], X[X[pc] > 2 / 3]
    if len(lo) < 10 or len(hi) < 10: return np.nan, np.nan, len(lo), len(hi)
    a, b = (hi.fp == 1).mean(), (lo.fp == 1).mean(); pb = (X.fp == 1).mean(); se = np.sqrt(max(pb * (1 - pb), 1e-9) * (1 / len(hi) + 1 / len(lo)))
    return a - b, (a - b) / se, len(lo), len(hi)


def map_(root):
    from multiprocessing import cpu_count  # noqa: F401
    lk = _log_look(6, 'row 631 MAP: cumulative depth lean / snaps / pulls since the last major pivot vs leg extension (first passage 0.5H), NQ explore', f'NQ depth {FL.explore_days(root)[0]}..{EXPLORE_END}')
    print('look', lk, flush=True)
    for hm in (H_PRIMARY, H_DESC):
        P = add_pct(points(root, hm)); P = P[P.fp != 0]
        P.to_parquet(os.path.join(OUT, f'{root}_points_H{hm:.2f}.parquet'))
        tag = 'PRIMARY' if hm == H_PRIMARY else 'described'
        print(f'\n=== H = {hm:.2f} x ADR20 ({tag}); {P.date.nunique()} days, {len(P)} decision points that resolved; extension share = went 0.5H further with the leg first', flush=True)
        for s in ('rth', 'glx'):
            X = P[P.sess == s]
            print(f'-- {s}: all {len(X)} | ext {(X.fp == 1).mean():.3f} | 5m {X.m5.mean():+.3f}H 15m {X.m15.mean():+.3f}H | by m: ' +
                  ', '.join(f'm{m} n {len(g)} ext {(g.fp == 1).mean():.3f}' for m, g in X.groupby('m')))
            for c in ('lean40', 'snaps', 'pulls'):
                pc = c + '_pct'; Y = X.dropna(subset=[pc]); line = f'   {c:7s}'
                for lbl, msk in (('low', Y[pc] < 1 / 3), ('mid', (Y[pc] >= 1 / 3) & (Y[pc] <= 2 / 3)), ('high', Y[pc] > 2 / 3)):
                    Z = Y[msk]; line += f' | {lbl} n {len(Z):4d} d {Z.date.nunique():2d} ext {(Z.fp == 1).mean():.3f} 5m {Z.m5.mean():+.3f} 15m {Z.m15.mean():+.3f}'
                g, z, _, _ = _gap(Y, pc); line += f' | GAP high-low {g:+.3f} (z {z:+.1f})'
                print(line, flush=True)
        if hm != H_PRIMARY: continue
        # family-wise day-block shuffle over 3 readings x 2 sessions
        rng = np.random.default_rng(631); cells = [(s, c) for s in ('rth', 'glx') for c in ('lean40', 'snaps', 'pulls')]
        obs = {}; prepared = {}
        for s, c in cells:
            Y = P[(P.sess == s)].dropna(subset=[c + '_pct']).reset_index(drop=True); prepared[(s, c)] = Y; obs[(s, c)] = _gap(Y, c + '_pct')
        mx = []
        for _ in range(DRAWS):
            zs = []
            for s, c in cells:
                Y = prepared[(s, c)]; pc = c + '_pct'; blocks = [g[pc].to_numpy() for _, g in Y.groupby('date', sort=True)]
                order = rng.permutation(len(blocks)); v = np.concatenate([blocks[o] for o in order])[:len(Y)]
                Y2 = Y.assign(**{pc: v}); zs.append(abs(_gap(Y2, pc)[1]))
            mx.append(np.nanmax(zs))
        mx = np.asarray(mx)
        print(f'\nday-block shuffle ({DRAWS} draws), family-wise over 6 cells; shuffle max |z| 95th pct {np.quantile(mx, 0.95):.2f}')
        half = sorted(P.date.unique()); h1 = set(half[:len(half) // 2])
        for s, c in cells:
            g, z, nl, nh = obs[(s, c)]; Y = prepared[(s, c)]; pc = c + '_pct'
            g1 = _gap(Y[Y.date.isin(h1)], pc)[0]; g2 = _gap(Y[~Y.date.isin(h1)], pc)[0]
            hi_, lo_ = Y[Y[pc] > 2 / 3], Y[Y[pc] < 1 / 3]; d15 = hi_.m15.mean() - lo_.m15.mean()
            fw = float((mx >= abs(z)).mean()) if np.isfinite(z) else np.nan
            cand = (s == 'rth') and abs(g) >= 0.08 and fw <= 0.05 and np.sign(g1) == np.sign(g) == np.sign(g2) and np.sign(d15) == np.sign(g)
            print(f'  {s} {c:7s} gap {g:+.3f} z {z:+.1f} fw p {fw:.3f} | halves {g1:+.3f} / {g2:+.3f} | 15m high-low {d15:+.3f}H | {"CANDIDATE" if cand else "no"}', flush=True)


def main():
    a = sys.argv[1:]
    if a[:1] == ['scan']:
        from multiprocessing import Pool
        root = a[1]; ds = a[2:] or FL.explore_days(root); assert all(x <= EXPLORE_END for x in ds); print(root, len(ds), 'days', flush=True)
        with Pool(3) as P_:
            for d, msg in P_.imap_unordered(scan_day, [(root, x) for x in ds]): print(d, msg, flush=True)
    elif a[:1] == ['map']:
        map_(a[1])
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
