"""Explore read for the depth-held-low family (prereg docs/DEPTH_HELD_LOW_UPDAY_DESIGN_20261130.md, frozen section 7).
Counted mode logs the ledger look FIRST (hr-023), then reads prices after T. --dry replaces every outcome by a random walk
with the event's own remaining-time scale (no price after T is read, no look) to check the path and state the resolution.
Usage: scratch/.venv/bin/python scripts/depth_held_low/explore_read.py [--dry] [--seed 1]"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import build_events as B  # noqa: E402
import store  # noqa: E402

PREREG = 'docs/DEPTH_HELD_LOW_UPDAY_DESIGN_20261130.md'
EXPLORE_TO = '2026-11-17'
N_REF, MIN_REF = 20, 10           # rolling reference: G of the prior 20 sessions' events, at least 10 sessions
NB, NPLAC, SEED = 5000, 1000, 642
RTH0, RTH1 = store.RTH_OPEN_S, store.RTH_CLOSE_S


def rolling_tercile(df):
    """Tercile (0 bottom, 1 mid, 2 top) of each event's G against the G of the same side's events in the prior N_REF
    sessions (causal; hr-003). NaN during the warm-up."""
    out = pd.Series(np.nan, index=df.index)
    for side, g in df.groupby('side'):
        days = sorted(g.date.unique())
        by_day = {d: g.loc[g.date == d, 'G'].to_numpy() for d in days}
        for k, d in enumerate(days):
            if k < MIN_REF:
                continue
            ref = np.concatenate([by_day[x] for x in days[max(0, k - N_REF):k]])
            q = np.array([(ref < v).mean() for v in by_day[d]])
            out.loc[g.index[g.date == d]] = np.where(q >= 2 / 3, 2, np.where(q < 1 / 3, 0, 1))
    return out


def diff_top_bottom(M, terc, day, rng=None, nb=0):
    top, bot = terc == 2, terc == 0
    point = float(M[top].mean() - M[bot].mean()) if top.any() and bot.any() else np.nan
    if not nb:
        return point, None
    days = np.unique(day)
    ix = {d: np.flatnonzero(day == d) for d in days}
    bs = []
    for _ in range(nb):
        s = np.concatenate([ix[d] for d in rng.choice(days, len(days))])
        t, b = s[top[s]], s[bot[s]]
        if len(t) and len(b):
            bs.append(M[t].mean() - M[b].mean())
    bs = np.array(bs)
    return point, dict(ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], se=float(bs.std()),
                       p_le0=float((bs <= 0).mean()))


def depth_arrays(df):
    """Per session: own-side 40-tick size by RTH second (forward-filled), for the placebo."""
    files = B.depth_files()
    arr = {}
    for (d, code), _ in df.groupby(['date', 'code']):
        dp = B.load_depth(files[d][B.short_code(code)])
        idx = np.arange(RTH0, RTH1)
        dp = dp.reindex(idx).ffill().bfill()
        arr[d] = {sd: np.concatenate([[0.0], np.cumsum(np.tile(dp[c].to_numpy(float), 2))]) for sd, c in ((1, 'b40'), (-1, 'a40'))}
    return arr


def g_from(cs, n, ext, a0, k=0):
    """G on the size series circularly shifted by k seconds (k = 0: the real series). cs = cumsum of the series doubled
    (len 2n + 1, leading 0); np.roll(a, k)[i] = a[(i - k) mod n]."""
    def wmean(i0, i1):
        j0 = (i0 - RTH0 - k) % n
        return (cs[j0 + (i1 - i0)] - cs[j0]) / (i1 - i0)
    near, base = wmean(ext - 59, ext + 1), wmean(a0 - 300, a0)
    return np.log(near / base) if near > 0 and base > 0 else np.nan


def log_look():
    o = dict(family='depth_held_low_20261130', dataWindow='2026-06-15..2026-11-17 (RTH per-second depth era; explore)',
             kind='EXPLORE', tests=1, label='Depth-held low: does bid growth at a held higher low predict the rest of the RTH day?',
             script='scripts/depth_held_low/explore_read.py', prereg=PREREG)
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--seed', type=int, default=1)
    A = ap.parse_args()
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'depth_held_low', 'events.parquet'))
    ev = ev[(ev.date <= EXPLORE_TO) & (ev.r == 0.5) & ev.G.notna()].copy()
    hold = ev[(ev.outcome == 'HOLD') & ev.strict_hold].sort_values(['date', 'T']).reset_index(drop=True)
    hold_c = ev[ev.outcome == 'HOLD'].sort_values(['date', 'T']).reset_index(drop=True)          # close-based (sensitivity)
    look = None
    rng = np.random.default_rng(A.seed if A.dry else SEED)
    if A.dry:
        for df in (hold, hold_c):
            rem = (RTH1 - df['T'].to_numpy(float)) / 3600.0
            df['M'] = rng.normal(0, 1, len(df)) * np.sqrt(rem)            # random walk in U units over the rest of RTH
            df['M60'] = rng.normal(0, 1, len(df))
            df['up_day'] = rng.random(len(df)) < 0.5
    else:
        look = log_look()
        mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'o', 'c'])
        mn = mn[(mn.date >= '2026-06-15') & (mn.date <= EXPLORE_TO) & (mn.sec >= RTH0) & (mn.sec < RTH1)]
        close_rth = mn.groupby('date').c.last()
        open_rth = mn[mn.sec == RTH0].set_index('date').o
        for df in (hold, hold_c):
            px_end = df.date.map(close_rth).to_numpy(float)
            t60 = np.minimum(df['T'].to_numpy(np.int64) + 3600, RTH1) - 60
            bydate = {d: (g.sec.to_numpy(), g.c.to_numpy(float)) for d, g in mn.groupby('date')}
            px60 = np.array([bydate[d][1][np.searchsorted(bydate[d][0], s, 'right') - 1] for d, s in zip(df.date, t60)])   # last close at or before
            df['M'] = df.side * (px_end - df.px_T) / df.u_T
            df['M60'] = df.side * (px60 - df.px_T) / df.u_T
            df['up_day'] = (df.date.map(close_rth) > df.date.map(open_rth)).to_numpy()
    res = dict(mode='DRY' if A.dry else 'COUNTED', look=look, n_hold_strict=len(hold), n_hold_close=len(hold_c),
               sessions=int(hold.date.nunique()))
    hold['terc'] = rolling_tercile(hold)
    hold_c['terc'] = rolling_tercile(hold_c)
    U = hold[hold.terc.notna()].reset_index(drop=True)
    res['n_ranked'] = len(U)
    res['n_by_tercile'] = U.terc.value_counts().sort_index().to_dict()
    M, T, D = U.M.to_numpy(float), U.terc.to_numpy(float), U.date.to_numpy(object)
    p, ci = diff_top_bottom(M, T, D, rng, NB)
    res['test1_rest_of_day'] = dict(diff=p, **ci, mean_top=float(M[T == 2].mean()), mean_bottom=float(M[T == 0].mean()),
                                    mean_all=float(M.mean()))
    res['by_side'] = {int(s): diff_top_bottom(M[U.side.values == s], T[U.side.values == s], D[U.side.values == s])[0] for s in (1, -1)}
    mid = np.sort(np.unique(D))[len(np.unique(D)) // 2]
    res['halves'] = [diff_top_bottom(M[D < mid], T[D < mid], D[D < mid])[0], diff_top_bottom(M[D >= mid], T[D >= mid], D[D >= mid])[0]]
    upd = U.up_day.to_numpy(bool)
    res['up_down_sessions'] = dict(up=diff_top_bottom(M[upd], T[upd], D[upd])[0], down=diff_top_bottom(M[~upd], T[~upd], D[~upd])[0])
    res['secondary_60min'] = dict(zip(('diff', 'boot'), diff_top_bottom(U.M60.to_numpy(float), T, D, rng, NB)))
    Uc = hold_c[hold_c.terc.notna()].reset_index(drop=True)
    res['sensitivity_close_based_hold'] = diff_top_bottom(Uc.M.to_numpy(float), Uc.terc.to_numpy(float), Uc.date.to_numpy(object))[0]
    # placebo: the depth size series shifted 30-90 min within the session (circular), extremes from real prices kept
    arr = depth_arrays(hold)
    g0 = np.array([g_from(arr[d][sd], RTH1 - RTH0, int(e), int(a) - 60) for d, sd, e, a in zip(hold.date, hold.side, hold.ext_sec, hold.A)])
    res['placebo_k0_matches_G'] = float(np.nanmax(np.abs(g0 - hold.G.to_numpy(float))))
    pl = []
    prng = np.random.default_rng(SEED)
    for _ in range(NPLAC):
        sh = {d: int(prng.integers(1800, 5401) * prng.choice([-1, 1])) for d in arr}
        H = hold.copy()
        H['G'] = [g_from(arr[d][s], RTH1 - RTH0, int(e), int(a) - 60, sh[d]) for d, s, e, a in zip(H.date, H.side, H.ext_sec, H.A)]
        H['terc'] = rolling_tercile(H)
        V = H[H.terc.notna()]
        pl.append(diff_top_bottom(V.M.to_numpy(float), V.terc.to_numpy(float), V.date.to_numpy(object))[0])
    pl = np.array(pl)
    res['placebo'] = dict(p95=float(np.nanpercentile(pl, 95)), mean=float(np.nanmean(pl)), p_ge=float((1 + np.sum(pl >= p)) / (1 + len(pl))))
    s = res['by_side']
    res['lead'] = bool(p > 0 and ci['ci95'][0] > 0 and p > res['placebo']['p95'] and s[1] > 0 and s[-1] > 0
                       and min(res['halves']) > 0)
    out = os.path.join(ROOT, 'scratch', 'depth_held_low', f"explore_{res['mode']}{'_seed' + str(A.seed) if A.dry else ''}.json")
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
