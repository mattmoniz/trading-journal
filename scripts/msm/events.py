"""Phase A4 of docs/MARKET_STATE_MODEL_PLAN_20261116.md (methods reference sections 1-2): EWMA sigma of 1-minute log returns and the symmetric CUSUM event sampler, plus the random-clock control.
OUTCOME-BLIND choices, fixed on the FIRST HALF of explore only (2023-03-07..2024-04-10, ~265 sessions) and written to scratch/msm/events/params.json:
  span  = the EWMA span (minutes) minimising the one-step-ahead QLIKE of the squared 1-minute return (a variance forecast; no label is involved);
  m     = the CUSUM multiple giving a mean of 30 RTH events per session inside the event window (target density, plan A4: 20-40).
Returns: one continuous 1-minute sequence per session (18:00 to 17:00; an empty minute is a zero return); the first return of each session (vs the prior session's last close) is winsorised at 5 sigma, and set to 0 after a contract roll.
EVENT WINDOW (RTH, both H): decision times from 09:35 to 15:00 ET (sec 56100..75600) so the H = 60 window ends by the 16:00 close; decision = the CLOSE of the triggering minute (minute start + 60 s).
Random-clock control: 10 decision times per session drawn uniformly from the same window (seed = date), as a selection control.
  ERA: MSM_ERA_TO (default 2025-05-16 = explore) caps the data; MSM_TAG (default '') suffixes the output file names (e.g. MSM_ERA_TO=2026-06-14 MSM_TAG=_sealed for the sealed spend).
Usage: scratch/.venv/bin/python scripts/msm/events.py [--fit] -> scratch/msm/events/{params.json, events_rth.parquet, sigma.parquet}"""
import os, sys, json, argparse, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store
MIN = os.path.join(store.ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'); OUT = os.path.join(store.ROOT, 'scratch', 'msm', 'events')
FIT_FROM, FIT_TO = '2023-03-07', '2024-04-10'
WIN_A, WIN_B = 56100, 75600
SPANS = [5, 10, 15, 20, 30, 45, 60, 90, 120]
TARGET_PER_SESSION = 30
ERA_TO = os.environ.get('MSM_ERA_TO', '2025-05-16'); TAG = os.environ.get('MSM_TAG', '')


def session_returns(mb):
    """mb: one session's minute bars (sec index). Returns a full minute grid (sec, close, r) from the first to the last traded minute, empty minutes carried forward with r = 0."""
    g = mb.set_index('sec').c
    grid = np.arange(g.index.min(), g.index.max() + 60, 60)
    c = g.reindex(grid).ffill()
    r = np.log(c).diff().fillna(0.0).values
    return grid, c.values, r


def ewma_var(r, span, v0):
    lam = 1 - 2 / (span + 1); v = np.empty(len(r)); prev = v0
    for i, x in enumerate(r):
        v[i] = prev                       # variance known BEFORE minute i's return (one-step-ahead forecast)
        prev = lam * prev + (1 - lam) * x * x
    return v, prev


def build_all(df):
    """Per session: grid, close, r, plus the session-start return vs the prior session's close. Returns a list of (date, grid, close, r)."""
    out = []; prev_close = None; prev_code = None
    for d, mb in df.groupby('date', sort=True):
        grid, c, r = session_returns(mb); code = mb.code.iloc[0]
        r = r.copy(); r[0] = np.log(c[0] / prev_close) if (prev_close and code == prev_code) else 0.0      # after a roll the gap vs the prior close is a contract spread, not a return: zero
        out.append((d, grid, c, r)); prev_close = c[-1]; prev_code = code
    return out


def sigma_series(sessions, span):
    """One continuous EWMA over all sessions; the first return of each session is winsorised at 5 sigma before it enters the EWMA."""
    v = None; res = []
    for d, grid, c, r in sessions:
        if v is None: v = float(np.mean(r[1:span + 1] ** 2)) or 1e-8          # seed from the first span minutes only (fixed 2026-11-16 after Hydrogen's review; step 1 seeded from the whole first session)
        r = r.copy(); lim = 5 * np.sqrt(v); r[0] = np.clip(r[0], -lim, lim)
        var, v = ewma_var(r, span, v); res.append((d, grid, c, r, np.sqrt(var)))
    return res


def qlike(sessions, span):
    tot = n = 0.0
    for d, grid, c, r, s in sigma_series(sessions, span):
        if not (FIT_FROM <= d <= FIT_TO): continue
        v = s[1:] ** 2; y = r[1:] ** 2; ok = v > 0
        tot += np.sum(y[ok] / v[ok] + np.log(v[ok])); n += ok.sum()
    return tot / n


def cusum_events(grid, r, sig, m):
    """Symmetric CUSUM (AFML 2.5.2.1) on the minute returns with a time-varying threshold h_t = m * sigma_t; returns (decision secs, direction)."""
    sp = sn = 0.0; ev = []
    for i in range(1, len(r)):
        sp = max(0.0, sp + r[i]); sn = min(0.0, sn + r[i]); h = m * sig[i]
        if h <= 0: continue
        if sp > h: sp = 0.0; ev.append((grid[i] + 60, 1))
        elif sn < -h: sn = 0.0; ev.append((grid[i] + 60, -1))
    return ev


def count_in_window(ev):
    return sum(1 for t, _ in ev if WIN_A <= t <= WIN_B)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--fit', action='store_true'); A = ap.parse_args(); os.makedirs(OUT, exist_ok=True)
    df = pd.read_parquet(MIN); df = df[df.date <= ERA_TO]; sessions = build_all(df)        # explore era only: the sealed year and the forward era are not touched by step 1
    pf = os.path.join(OUT, 'params.json')
    if A.fit or not os.path.exists(pf):
        q = {s: qlike(sessions, s) for s in SPANS}; span = min(q, key=q.get)
        ss = [x for x in sigma_series(sessions, span) if FIT_FROM <= x[0] <= FIT_TO]
        lo, hi = 0.5, 20.0
        for _ in range(40):
            m = (lo + hi) / 2; mean = np.mean([count_in_window(cusum_events(g, r, s, m)) for d, g, c, r, s in ss])
            lo, hi = (m, hi) if mean > TARGET_PER_SESSION else (lo, m)
        params = dict(span=span, qlike={str(k): v for k, v in q.items()}, m=round((lo + hi) / 2, 4), target_per_session=TARGET_PER_SESSION, fit_window=[FIT_FROM, FIT_TO], fitted_at=datetime.datetime.now().isoformat(timespec='seconds'))
        json.dump(params, open(pf, 'w'), indent=1); print('fitted', params)
    params = json.load(open(pf)); span, m = params['span'], params['m']; lam = 1 - 2 / (span + 1)
    after = lambda s, r, i: float(np.sqrt(lam * s[i] ** 2 + (1 - lam) * r[i] ** 2))      # the EWMA sigma INCLUDING minute i's return: known at that minute's close = the decision time
    rows = []; srows = []
    for d, grid, c, r, s in sigma_series(sessions, span):
        idx = {g: i for i, g in enumerate(grid)}
        for t, dirn in cusum_events(grid, r, s, m):
            if WIN_A <= t <= WIN_B:
                i = idx[t - 60]; rows.append((d, float(t), 'CUSUM', dirn, after(s, r, i), float(c[i])))
        rng = np.random.default_rng(int(d.replace('-', ''))); win = [g + 60 for g in grid if WIN_A <= g + 60 <= WIN_B]
        for t in sorted(rng.choice(win, size=min(10, len(win)), replace=False)) if win else []:
            i = idx[t - 60]; rows.append((d, float(t), 'RANDOM', 0, after(s, r, i), float(c[i])))
        srows.append(pd.DataFrame({'date': d, 'sec': grid, 'close': c, 'r': r, 'sigma': s}))
    ev = pd.DataFrame(rows, columns=['date', 'dec_sec', 'kind', 'cusum_dir', 'sigma', 'close'])   # sigma = the EWMA after the triggering minute's return (known at the decision time)
    store.atomic_write(os.path.join(OUT, f'events_rth{TAG}.parquet'), lambda t: ev.to_parquet(t)); sg = pd.concat(srows); store.atomic_write(os.path.join(OUT, f'sigma{TAG}.parquet'), lambda t: sg.to_parquet(t, compression='zstd'))
    print(ev.groupby('kind').size().to_dict(), 'per session CUSUM', round(ev[ev.kind == 'CUSUM'].groupby('date').size().mean(), 1))
