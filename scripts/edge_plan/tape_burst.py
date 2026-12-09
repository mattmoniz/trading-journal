"""Register row 415: THE BURST ON THE 500-VOLUME TAPE. Prereg docs/TAPE_BURST_PREREG_20261209.md; family tape_burst_20261209.
The user 2026-12-09 (two Sierra screenshots, 500-volume bars with Bar Time Duration / UpTick Volume / DownTick Volume): 'when the bar
rate gets really low there seems to be a drop in the down tick and a quick move in the uptick the trade pivoted' ... 'the burst, it
can either be initiation or capitulation of the prior move ... the aggregate amount of selling vs buying matters too. more aggregate
buying might be that grind up effect after an initial burst'.

Bars: 500 contracts each, a trade that overflows is split (the repo's volume-bar convention), full session 18:00 -> 17:00 ET, from the
10-year tick store (scratch/stat_model/ticks/NQ). UpTick / DownTick volume by Sierra's documented rule (study IDs 250 / 251): a trade
above the previous trade is an uptick; a trade at the same price takes the direction of the last price change.
  burst        at the close of bar i: the last 3 bars formed faster than 95% of the previous 100 three-bar windows AND their uptick
               share is further from one half than 80% of them. Direction d = the heavy side.
  context      prior move = the 30 bars before the window, in ADR20. CAPITULATION = the burst is WITH a prior move that is in the top
               third (by size) of the previous 100 bars' prior moves; INITIATION = the burst is AGAINST the prior move, or the prior
               move is in the bottom third; the rest = MIXED.
  aggregate    over the 20 bars after the burst: (uptick - downtick volume) / volume, signed with d.
Everything is known at a bar close; entry = the next bar's open. One event per 30 minutes.
Stages: bars (build the cache, dates <= 2025-05-16 only) | run (search half 2016-10..2020-12; logs its look) | confirm --dry | confirm --go
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tape_burst.py bars|run"""
import datetime
import json
import os
import subprocess
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'msm')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import store as ST  # noqa: E402  (session_open_utc_us / session_close_utc_us: the one session convention)
import validate as V  # noqa: E402

TICKS = os.path.join(REPO, 'scratch', 'stat_model', 'ticks', 'NQ'); OUTD = os.path.join(REPO, 'scratch', 'tape_burst'); BARS = os.path.join(OUTD, 'bars500.parquet')
FAMILY, PREREG = 'tape_burst_20261209', 'docs/TAPE_BURST_PREREG_20261209.md'
VB, FIRST, LAST = 500, '2016-10-03', '2025-05-16'; DISC = ('2016-10-03', '2020-12-31'); CONF = ('2021-01-01', '2025-05-16'); SPLIT = {'disc': '2019-01-01', 'conf': '2023-03-01'}
W, REF, REF_MIN, Q_FAST, Q_LOP, PRIOR, AFTER = 3, 100, 60, 0.05, 0.80, 30, 20
HOLD_S, GAP_S, RTH_A, RTH_B, GLX_A, GLX_B = 1800, 1800, 57600, 77400, 7200, 54000   # hold 30 min; one event per 30 min; RTH entries 10:00-15:30 ET, Globex 20:00-09:00 (seconds since 18:00)
USD_PT, COST, HURDLE_ADR = 2.0, 4.0, 0.02


def log_look(tests, label, window):
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': 'scripts/edge_plan/tape_burst.py', 'prereg': PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def _meta(d):
    p = os.path.join(TICKS, d + '.meta.json'); return json.load(open(p)) if os.path.exists(p) else None


def day_bars(d):
    """500-volume bars of trade date d's session (the evening from the previous calendar day's file when it holds the same contract)."""
    fd = os.path.join(TICKS, d + '.parquet')
    if not os.path.exists(fd):
        return None
    prev = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat(); fp = os.path.join(TICKS, prev + '.parquet'); md, mp = _meta(d), _meta(prev)
    a, b = ST.session_open_utc_us(d), ST.session_close_utc_us(d); parts = []
    for f, ok in ((fp, os.path.exists(fp) and md and mp and mp.get('code') == md.get('code')), (fd, True)):
        if ok:
            t = pq.read_table(f, columns=['ts_us', 'price', 'size', 'side']).to_pandas(); parts.append(t[(t.ts_us >= a) & (t.ts_us < b)])
    t = pd.concat(parts, ignore_index=True)
    if len(t) < 1000:
        return None
    ts, px, sz, side = t.ts_us.to_numpy(), t.price.to_numpy(float), t['size'].to_numpy(float), t.side.to_numpy()
    dp = np.sign(np.diff(px, prepend=px[0])); nz = np.where(dp != 0, np.arange(len(dp)), 0); np.maximum.accumulate(nz, out=nz); tick = dp[nz]      # the last non-zero price change
    cv = np.cumsum(sz); nb = int(cv[-1] // VB)
    if nb < REF_MIN:
        return None
    edges = VB * np.arange(1, nb + 1, dtype=float); idx = np.searchsorted(cv, edges, side='left'); c0 = np.concatenate([[0.0], cv])
    part = lambda w: np.diff(np.interp(edges, c0, np.concatenate([[0.0], np.cumsum(w)])), prepend=0.0)   # exact: inside one trade the side is constant
    up, dn, buy = part(sz * (tick > 0)), part(sz * (tick < 0)), part(sz * (side > 0))
    first = np.concatenate([[0], np.minimum(idx[:-1] + (cv[idx[:-1]] <= edges[:-1]), len(px) - 1)])     # a split trade also opens the next bar
    hi = np.maximum(np.maximum.reduceat(px, first), px[idx]); lo = np.minimum(np.minimum.reduceat(px, first), px[idx])
    return pd.DataFrame({'date': d, 'sec': (ts[idx] - a) / 1e6, 'dur': np.diff(ts[idx], prepend=ts[0]) / 1e6, 'o': px[first], 'h': hi, 'l': lo, 'c': px[idx], 'up': up, 'dn': dn, 'buy': buy})


def build_bars():
    os.makedirs(OUTD, exist_ok=True); days = sorted(f[:-8] for f in os.listdir(TICKS) if f.endswith('.parquet') and FIRST <= f[:-8] <= LAST and datetime.date.fromisoformat(f[:-8]).weekday() < 5)
    with Pool(4) as p:
        out = [x for x in p.imap(day_bars, days, chunksize=8) if x is not None]
    B = pd.concat(out, ignore_index=True); B.to_parquet(BARS, index=False)
    print(json.dumps(dict(days=len(out), bars=len(B), first=B.date.min(), last=B.date.max(), bars_per_day=float(len(B) / len(out)), median_dur_s=float(B.dur.median()),
                          up_share_mean=float((B.up / VB).mean()), unclassified_share=float(1 - ((B.up + B.dn) / VB).mean()), corr_up_buy=float(np.corrcoef(B.up, B.buy)[0, 1]))))


def adr20():
    sys.path.insert(0, HERE); import breadth_xray as X
    return X.session_levels(X.nq_raw()).adr20


def signals(B, adr):
    """OUTCOME-BLIND. Per session: the burst flag, its direction, its context and the after-burst aggregate (bars i+1..i+AFTER, known at
    the close of bar i+AFTER). Every reference is the previous REF bars of the same session."""
    out = []
    for d, g in B.groupby('date', sort=True):
        A = adr.get(pd.Timestamp(d), np.nan)
        if not np.isfinite(A) or len(g) < REF_MIN + PRIOR:
            continue
        g = g.reset_index(drop=True); d3 = g.dur.rolling(W).sum(); u3 = g.up.rolling(W).sum(); n3 = g.dn.rolling(W).sum(); sh = (u3 / (u3 + n3).clip(lower=1)) - 0.5
        fast = d3 <= d3.shift(1).rolling(REF, min_periods=REF_MIN).quantile(Q_FAST); lop = sh.abs() >= sh.abs().shift(1).rolling(REF, min_periods=REF_MIN).quantile(Q_LOP)
        prior = (g.c.shift(W) - g.c.shift(W + PRIOR)) / A; pa = prior.abs(); q1 = pa.shift(1).rolling(REF, min_periods=REF_MIN).quantile(1 / 3); q2 = pa.shift(1).rolling(REF, min_periods=REF_MIN).quantile(2 / 3)
        dirn = np.sign(sh); withp = dirn * np.sign(prior) > 0
        ctx = np.where(withp & (pa >= q2), 'CAPITULATION', np.where((~withp) | (pa <= q1), 'INITIATION', 'MIXED'))
        net = (g.up - g.dn); agg = (net.rolling(AFTER).sum() / VB / AFTER).shift(-AFTER)          # bars i+1 .. i+AFTER
        g = g.assign(adr=A, fast=fast.fillna(False), lop=lop.fillna(False), d=dirn, ctx=ctx, prior=prior, share=sh, speed=np.log(d3.shift(1).rolling(REF, min_periods=REF_MIN).median() / d3.clip(lower=0.5)), agg=agg * dirn,
                     ok=prior.notna() & q2.notna() & (dirn != 0))
        out.append(g)
    return pd.concat(out, ignore_index=True)



def trin_table():
    t = pd.read_parquet(os.path.join(REPO, 'scratch', 'breadth', 'minutes_TRIN-NQ.parquet'), columns=['trade_date', 'clock', 'last'])
    t = t[(t['last'] > 0)]; return {d: g.set_index('clock')['last'] for d, g in t.groupby(t.trade_date.dt.strftime('%Y-%m-%d'))}


def events(S, window, lo, hi, kind='burst', delay=0.0, trin=None):
    """One row per event. kind: 'burst' (fast AND lopsided), 'lop' (lopsided, NOT fast: the control with a direction).
    y  = d x (price HOLD_S after the entry - entry) / ADR20, entry = the open of the first bar that starts >= delay seconds after the
         signal bar's close (delay 0 = the next bar).
    y3 = the same from the open of the bar after bar i+AFTER (when the after-burst aggregate is known); mv = d x the move over those
         AFTER bars / ADR20 (its control). One event per GAP_S, by time order."""
    rows = []
    for d, g in S[(S.date >= window[0]) & (S.date <= window[1])].groupby('date', sort=True):
        sec, o, c = g.sec.to_numpy(), g.o.to_numpy(), g.c.to_numpy(); n = len(g)
        flag = (g.fast & g.lop if kind == 'burst' else g.lop & ~g.fast).to_numpy() & g.ok.to_numpy() & (sec >= lo) & (sec <= hi)
        dd, ctx, agg, pr, sh, sp, A = g.d.to_numpy(), g.ctx.to_numpy(), g['agg'].to_numpy(), g.prior.to_numpy(), g.share.to_numpy(), g.speed.to_numpy(), g.adr.iloc[0]
        tr = trin.get(d) if trin else None; nxt = -1e18

        def out(j0):                                            # entry at the open of bar j0; the last bar closed by entry time + HOLD_S
            if j0 >= n:
                return np.nan
            t0 = sec[j0 - 1]; j1 = np.searchsorted(sec, t0 + HOLD_S, side='right') - 1
            return (c[j1] - o[j0]) if j1 >= j0 else 0.0

        for i in np.flatnonzero(flag):
            if sec[i] < nxt or sec[i] + HOLD_S > sec[-1]:
                continue
            j0 = i + 1 if delay == 0 else int(np.searchsorted(sec, sec[i] + delay, side='left')) + 1
            y = out(j0)
            if not np.isfinite(y):
                continue
            nxt = sec[i] + GAP_S; k = i + AFTER
            y3 = out(k + 1) if (k + 1 < n and sec[k] + HOLD_S <= sec[-1] and np.isfinite(agg[i])) else np.nan
            conf = np.nan
            if tr is not None:
                m = int((sec[i] + 64800) // 60) % 1440 - 1          # the last COMPLETED minute (minute bars are stamped at their start)
                if m in tr.index and (m - 15) in tr.index:
                    conf = -dd[i] * float(np.log(tr[m] / tr[m - 15]))
            rows.append((d, sec[i], dd[i], ctx[i], dd[i] * y / A, dd[i] * y3 / A if np.isfinite(y3) else np.nan, agg[i], dd[i] * (c[k] - c[i]) / A if k < n else np.nan,
                         dd[i] * pr[i], abs(sh[i]), sp[i], conf, A))
    return pd.DataFrame(rows, columns=['date', 'sec', 'd', 'ctx', 'y', 'y3', 'agg', 'mv', 'prior_d', 'lop', 'speed', 'trin_conf', 'adr'])


def mean_test(E, col='y', sign=1.0):
    """Sessions as the unit: the per-session mean, Newey-West lag 5 (scripts/quant/validate.py), one-sided for sign x mean > 0."""
    x = sign * E.groupby('date')[col].mean().dropna().to_numpy()
    if len(x) < 30:
        return dict(n=int(E[col].notna().sum()), sessions=len(x), mean_adr=None, t=None, p=None)
    r = V.hac_mean_test(x, lag=5); t = float(r['t'] if isinstance(r, dict) else r[0]); from scipy import stats
    return dict(n=int(E[col].notna().sum()), sessions=len(x), mean_adr=round(float(sign * E[col].mean()), 4), t=round(t, 2), p=float(stats.norm.sf(t)),
                win=round(float((sign * E[col].dropna() > 0).mean()), 3), usd_at_own_adr=round(float((sign * E[col] * E.adr).mean() * USD_PT - COST), 2))


def slope_test(E, x, y, ctrl):
    """The slope of y on x after the controls (Frisch-Waugh), one-sided > 0; per-session sums of the residual product, Newey-West lag 5."""
    D = E.dropna(subset=[x, y] + ctrl)
    if len(D) < 100:
        return dict(n=len(D), t=None, p=None)
    C = np.column_stack([np.ones(len(D))] + [D[k].to_numpy(float) for k in ctrl]); res = lambda v: v - C @ np.linalg.lstsq(C, v, rcond=None)[0]
    xt, yt = res(D[x].to_numpy(float)), res(D[y].to_numpy(float)); prod = pd.Series(xt * yt).groupby(D.date.to_numpy()).sum().to_numpy()
    r = V.hac_mean_test(prod, lag=5); t = float(r['t'] if isinstance(r, dict) else r[0]); from scipy import stats
    hi, lo_ = D[y][xt >= np.quantile(xt, 2 / 3)], D[y][xt <= np.quantile(xt, 1 / 3)]
    return dict(n=len(D), sessions=len(prod), slope=round(float((xt * yt).sum() / (xt * xt).sum()), 4), t=round(t, 2), p=float(stats.norm.sf(t)), top_third_mean_adr=round(float(hi.mean()), 4),
                bottom_third_mean_adr=round(float(lo_.mean()), 4), top_third_usd_at_own_adr=round(float((D[y] * D.adr)[xt >= np.quantile(xt, 2 / 3)].mean() * USD_PT - COST), 2))


def flip_p(E, col, sign, reps=2000, seed=7):
    """Placebo: the direction of every event flipped by one random sign per session; the share of draws whose mean beats the real one."""
    D = E.dropna(subset=[col]); g = D.groupby('date')[col].agg(['sum', 'count']); rng = np.random.default_rng(seed); real = sign * g['sum'].sum() / g['count'].sum()
    f = rng.choice([-1.0, 1.0], size=(reps, len(g))); sim = (f * g['sum'].to_numpy()).sum(1) / g['count'].sum()
    return float((sim >= real).mean())


def tests(E, split):
    """The four pre-registered tests on one event table."""
    ini, cap = E[E.ctx == 'INITIATION'], E[E.ctx == 'CAPITULATION']; out = {}
    for name, D, col, sign in (('T1_initiation_continues', ini, 'y', 1.0), ('T2_capitulation_reverses', cap, 'y', -1.0)):
        r = mean_test(D, col, sign); r['parts'] = [mean_test(D[D.date < split], col, sign), mean_test(D[D.date >= split], col, sign)]; r['flip_placebo_p'] = flip_p(D, col, sign) if len(D) > 50 else None; out[name] = r
    for name, x, y, ctrl in (('T3_buying_after_the_burst_grind', 'agg', 'y3', ['mv']), ('T4_trin_confirms', 'trin_conf', 'y', ['prior_d'])):
        r = slope_test(E, x, y, ctrl); r['parts'] = [slope_test(E[E.date < split], x, y, ctrl), slope_test(E[E.date >= split], x, y, ctrl)]; out[name] = r
    ps = [out[k]['p'] if out[k].get('p') is not None else 1.0 for k in out]
    for k, h in zip(out, V.holm(ps)):
        out[k]['holm_p'] = float(h)
    return out


def describe(E):
    """Description, not tests: the mean signed 30-minute move by context and by burst direction, and the after-burst grind by direction."""
    t = E.groupby(['ctx', 'd']).agg(n=('y', 'size'), mean_adr=('y', 'mean'), win=('y', lambda v: float((v > 0).mean()))).round(4).reset_index()
    g = E.dropna(subset=['agg', 'y3']).assign(third=lambda D: pd.qcut(D['agg'], 3, labels=['sellers after', 'even', 'buyers after']) if len(D) > 30 else 'even')
    g = g.groupby(['d', 'third'], observed=True).agg(n=('y3', 'size'), mean_adr=('y3', 'mean')).round(4).reset_index()
    return dict(by_context_and_direction=t.to_dict('records'), after_burst_by_direction=g.to_dict('records'))


def run(which):
    B = pd.read_parquet(BARS); win = DISC if which == 'disc' else CONF; S = signals(B[(B.date >= win[0]) & (B.date <= win[1])], adr20()); trin = trin_table(); res = dict(window=win, params=dict(W=W, REF=REF, Q_FAST=Q_FAST, Q_LOP=Q_LOP, PRIOR=PRIOR, AFTER=AFTER, HOLD_S=HOLD_S))
    res['signal_counts'] = dict(bars=len(S), burst_bars=int((S.fast & S.lop & S.ok).sum()), fast_share=float(S.fast.mean()), lop_share=float(S.lop.mean()))
    res['look'] = log_look(4, f'row 415 tape burst, {which} window {win[0]}..{win[1]}: 4 tests (initiation, capitulation, after-burst buying, TRIN), RTH primary; Globex, controls, 15 s delay as description', f'{win[0]}..{win[1]}')
    E = events(S, win, RTH_A, RTH_B, trin=trin); res['rth'] = dict(events=len(E), sessions=int(E.date.nunique()), context=E.ctx.value_counts().to_dict(), tests=tests(E, SPLIT[which]), describe=describe(E))
    E.to_parquet(os.path.join(OUTD, f'events_{which}.parquet'), index=False)
    L = events(S, win, RTH_A, RTH_B, kind='lop'); res['control_lopsided_not_fast'] = {k: mean_test(L[L.ctx == c], 'y', s) for k, c, s in (('initiation', 'INITIATION', 1.0), ('capitulation', 'CAPITULATION', -1.0))}
    E15 = events(S, win, RTH_A, RTH_B, delay=15.0); res['entry_15s_late'] = {k: mean_test(E15[E15.ctx == c], 'y', s) for k, c, s in (('initiation', 'INITIATION', 1.0), ('capitulation', 'CAPITULATION', -1.0))}
    G = events(S, win, GLX_A, GLX_B); t = tests(G, SPLIT[which]); t.pop('T4_trin_confirms', None); res['globex'] = dict(events=len(G), context=G.ctx.value_counts().to_dict(), tests=t)
    json.dump(res, open(os.path.join(OUTD, f'result_{which}.json'), 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))



# ---------------------------------------------------------------- row 416: the same bursts on the chart's own scale (bars, not minutes)
BAR_H, BAR_GAP, PATH_PRE, PATH_POST, BAR_HURDLE = (10, 20), 40, 30, 40, 0.012


def bar_events(S, window, lo, hi, kind='burst'):
    """Entry = the open of the bar after the burst; y<h> = d x (close of bar i+h - entry) / ADR20; one event per BAR_GAP bars.
    Also the signed price path c[i-30 .. i+40] - c[i] (left of 0 is partly BY CONSTRUCTION: the context is defined on it)."""
    rows, paths = [], []
    for d, g in S[(S.date >= window[0]) & (S.date <= window[1])].groupby('date', sort=True):
        sec, o, c = g.sec.to_numpy(), g.o.to_numpy(), g.c.to_numpy(); n = len(g); A = g.adr.iloc[0]; dd, ctx = g.d.to_numpy(), g.ctx.to_numpy()
        flag = (g.fast & g.lop if kind == 'burst' else g.lop & ~g.fast).to_numpy() & g.ok.to_numpy() & (sec >= lo) & (sec <= hi); nxt = -1
        for i in np.flatnonzero(flag):
            if i < nxt or i + PATH_POST >= n or i - PATH_PRE < 0:
                continue
            nxt = i + BAR_GAP; rows.append((d, dd[i], ctx[i], A, sec[i + 20] - sec[i]) + tuple(dd[i] * (c[i + h] - o[i + 1]) / A for h in BAR_H)); paths.append(dd[i] * (c[i - PATH_PRE:i + PATH_POST + 1] - c[i]) / A)
    return pd.DataFrame(rows, columns=['date', 'd', 'ctx', 'adr', 'secs20'] + [f'y{h}' for h in BAR_H]), np.array(paths)


def run_bars():
    B = pd.read_parquet(BARS); S = signals(B[(B.date >= DISC[0]) & (B.date <= DISC[1])], adr20())
    look = log_look(4, 'row 416 tape burst on the bar scale: initiation / capitulation x 10 / 20 bars, search half, RTH; Globex, controls and the path as description', f'{DISC[0]}..{DISC[1]}')
    E, P = bar_events(S, DISC, RTH_A, RTH_B); res = dict(look=look, events=len(E), sessions=int(E.date.nunique()), context=E.ctx.value_counts().to_dict(), median_seconds_20_bars=float(E.secs20.median())); T_ = {}
    for name, c_, sign in (('initiation_continues', 'INITIATION', 1.0), ('capitulation_reverses', 'CAPITULATION', -1.0)):
        for h in BAR_H:
            D = E[E.ctx == c_]; r = mean_test(D, f'y{h}', sign); r['parts'] = [mean_test(D[D.date < SPLIT['disc']], f'y{h}', sign), mean_test(D[D.date >= SPLIT['disc']], f'y{h}', sign)]; r['flip_placebo_p'] = flip_p(D, f'y{h}', sign); T_[f'{name}_{h}bars'] = r
    for k, hp in zip(T_, V.holm([T_[k]['p'] for k in T_])):
        T_[k]['holm_p'] = float(hp)
    res['tests'] = T_; res['by_direction'] = E.groupby(['ctx', 'd']).agg(n=('y20', 'size'), y10=('y10', 'mean'), y20=('y20', 'mean'), went_burst_way_20=('y20', lambda v: float((v > 0).mean()))).round(4).reset_index().to_dict('records')
    L, PL = bar_events(S, DISC, RTH_A, RTH_B, kind='lop'); res['control_lopsided_not_fast'] = {f'{c_}_{h}': mean_test(L[L.ctx == c_], f'y{h}', 1.0) for c_ in ('INITIATION', 'CAPITULATION') for h in BAR_H}
    G, PG = bar_events(S, DISC, GLX_A, GLX_B); res['globex'] = dict(events=len(G), tests={f'{c_}_{h}': mean_test(G[G.ctx == c_], f'y{h}', 1.0) for c_ in ('INITIATION', 'CAPITULATION') for h in BAR_H})
    ctxs = E.ctx.to_numpy(); res['path'] = {c_: dict(mean=P[ctxs == c_].mean(0).round(5).tolist(), se=(P[ctxs == c_].std(0) / np.sqrt((ctxs == c_).sum())).round(5).tolist()) for c_ in ('INITIATION', 'CAPITULATION', 'MIXED')}
    lc = L.ctx.to_numpy(); res['path_control'] = {c_: PL[lc == c_].mean(0).round(5).tolist() for c_ in ('INITIATION', 'CAPITULATION')}
    json.dump(res, open(os.path.join(OUTD, 'result_bars_disc.json'), 'w'), indent=1, default=str); print(json.dumps({k: v for k, v in res.items() if not k.startswith('path')}, indent=1, default=str))



# ---------------------------------------------------------------- row 417: the user's four trades around the burst
CLOSE_S, NOON_S, LAST_FOR_CLOSE, LAST_FOR_NOON, KS, FILL_BARS, HOLD_BARS, EXT_BARS, RET_BARS, TRADE_BARS = 79140, 64800, 72000, 63000, (0.5, 1.0, 2.0), 40, 20, 40, 80, 60


def idea_events(S, window, lo=RTH_A, hi=RTH_B):
    """One row per burst (one per GAP_S). R = the high-low height of the 3 burst bars; d = the burst's direction; all moves / ADR20.
    y_close / y_noon  d x (15:59 close | 12:00 price - the next bar's open); bursts up to 14:00 / 11:30.
    fade_<k>          a buy limit at burst close - kR and a sell limit at + kR, the first one traded THROUGH within FILL_BARS fills (the
                      other is cancelled; both in one bar = skipped), exit HOLD_BARS bars later. The mirror (stop orders = a breakout
                      bracket) is minus this before costs.
    retest            price first extends d x R beyond the burst's close within EXT_BARS, then trades back THROUGH the burst's close
                      within RET_BARS of the burst: limit entry there with the burst; target + R, stop - R (about the burst's origin),
                      a bar touching both = the stop, a gap through the stop fills at the open, time exit after TRADE_BARS or 15:59."""
    rows = []
    for dt, g in S[(S.date >= window[0]) & (S.date <= window[1])].groupby('date', sort=True):
        sec, o, h, l, c = (g[k].to_numpy() for k in ('sec', 'o', 'h', 'l', 'c')); n = len(g); A = g.adr.iloc[0]; dd, ctx = g.d.to_numpy(), g.ctx.to_numpy()
        flag = (g.fast & g.lop).to_numpy() & g.ok.to_numpy() & (sec >= lo) & (sec <= hi); nxt = -1e18; jc = int(np.searchsorted(sec, CLOSE_S, side='right')) - 1; jn = int(np.searchsorted(sec, NOON_S, side='right')) - 1
        for i in np.flatnonzero(flag):
            if sec[i] < nxt or i + 1 >= jc or i < 2:
                continue
            R = h[i - 2:i + 1].max() - l[i - 2:i + 1].min(); d = dd[i]
            if R <= 0:
                continue
            nxt = sec[i] + GAP_S; e = o[i + 1]; r = dict(date=dt, sec=sec[i], d=d, ctx=ctx[i], adr=A, R=R / A)
            r['y_close'] = d * (c[jc] - e) / A if sec[i] <= LAST_FOR_CLOSE else np.nan; r['y_noon'] = d * (c[jn] - e) / A if (sec[i] <= LAST_FOR_NOON and jn > i + 1) else np.nan
            for k in KS:
                up, dn = c[i] + k * R, c[i] - k * R; val = np.nan
                for j in range(i + 1, min(i + 1 + FILL_BARS, jc - HOLD_BARS)):
                    hu, hd = h[j] > up, l[j] < dn
                    if hu and hd:
                        break
                    if hu:
                        val = (max(up, o[j]) - c[j + HOLD_BARS]) / A; break
                    if hd:
                        val = (c[j + HOLD_BARS] - min(dn, o[j])) / A; break
                r[f'fade_{k}'] = val
            ext, lvl, val = c[i] + d * R, c[i], np.nan; j = next((j for j in range(i + 1, min(i + 1 + EXT_BARS, jc)) if (h[j] >= ext if d > 0 else l[j] <= ext)), None)
            if j is not None:
                m = next((m for m in range(j + 1, min(i + 1 + RET_BARS, jc)) if (l[m] < lvl if d > 0 else h[m] > lvl)), None)
                if m is not None:
                    en = min(lvl, o[m]) if d > 0 else max(lvl, o[m]); tg, st = en + d * R, en - d * R; ex = None
                    if (l[m] <= st) if d > 0 else (h[m] >= st):
                        ex = st
                    else:
                        for q in range(m + 1, min(m + 1 + TRADE_BARS, jc + 1)):
                            if (l[q] <= st) if d > 0 else (h[q] >= st):
                                ex = (min(st, o[q]) if d > 0 else max(st, o[q])); break
                            if (h[q] >= tg) if d > 0 else (l[q] <= tg):
                                ex = tg; break
                        if ex is None:
                            ex = c[min(m + TRADE_BARS, jc)]
                    val = d * (ex - en) / A
            r['retest'] = val; rows.append(r)
    return pd.DataFrame(rows)


def idea_tests(E, split):
    out = {}
    for name, col, two in [('hold_to_close', 'y_close', True), ('hold_to_noon', 'y_noon', True)] + [(f'limits_{k}_burst_heights_fade', f'fade_{k}', True) for k in KS] + [('retest_entry', 'retest', False)]:
        D = E.dropna(subset=[col]); r = mean_test(D, col, 1.0); r['parts'] = [{a: b for a, b in mean_test(D[D.date < split], col, 1.0).items() if a in ('n', 'mean_adr', 't')}, {a: b for a, b in mean_test(D[D.date >= split], col, 1.0).items() if a in ('n', 'mean_adr', 't')}]
        r['p_used'] = float(2 * min(r['p'], 1 - r['p'])) if two else r['p']; r['two_sided'] = two; r['share_of_bursts'] = round(len(D) / max(len(E), 1), 3); out[name] = r
    for k, hp in zip(out, V.holm([out[k]['p_used'] for k in out])):
        out[k]['holm_p'] = float(hp)
    return out


def run_ideas():
    B = pd.read_parquet(BARS); S = signals(B[(B.date >= DISC[0]) & (B.date <= DISC[1])], adr20())
    look = log_look(6, 'row 417 the user four trades around the burst: hold to close, hold to noon, limits either side at 0.5 / 1 / 2 burst heights, retest entry; search half, RTH; by context / direction and Globex as description', f'{DISC[0]}..{DISC[1]}')
    E = idea_events(S, DISC); E.to_parquet(os.path.join(OUTD, 'idea_events_disc.parquet'), index=False); cols = ['y_close', 'y_noon'] + [f'fade_{k}' for k in KS] + ['retest']
    res = dict(look=look, events=len(E), sessions=int(E.date.nunique()), median_burst_height_adr=float(E.R.median()), tests=idea_tests(E, SPLIT['disc']),
               by_context=E.groupby('ctx')[cols].mean().round(4).to_dict('index'), by_direction=E.groupby('d')[cols].mean().round(4).to_dict('index'), retest_win=float((E.retest.dropna() > 0).mean()))
    G = idea_events(S, DISC, GLX_A, GLX_B); res['globex'] = dict(events=len(G), means={k: (int(G[k].notna().sum()), round(float(G[k].mean()), 4), mean_test(G.dropna(subset=[k]), k, 1.0)['t']) for k in cols[2:]})
    json.dump(res, open(os.path.join(OUTD, 'result_ideas_disc.json'), 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'bars':
        build_bars()
    elif stage == 'counts':                                    # OUTCOME-BLIND: how many events, by context (for the power figures in the prereg)
        B = pd.read_parquet(BARS); S = signals(B[(B.date >= DISC[0]) & (B.date <= DISC[1])], adr20()); x = S[S.fast & S.lop & S.ok & (S.sec >= RTH_A) & (S.sec <= RTH_B)]
        print(json.dumps(dict(sessions=int(S.date.nunique()), burst_bars_rth=len(x), sessions_with=int(x.date.nunique()), context=x.ctx.value_counts().to_dict(), up_share=float((x.d > 0).mean()), bars_per_session=float(len(S) / S.date.nunique()))))
    elif stage == 'run':
        if os.path.exists(os.path.join(OUTD, 'result_disc.json')):
            sys.exit('the search-half result exists; this look is spent')
        run('disc')
    elif stage == 'runbars':
        if os.path.exists(os.path.join(OUTD, 'result_bars_disc.json')):
            sys.exit('the bar-scale search-half result exists; this look is spent')
        run_bars()
    elif stage == 'runideas':
        if os.path.exists(os.path.join(OUTD, 'result_ideas_disc.json')):
            sys.exit('the four-trades search-half result exists; this look is spent')
        run_ideas()
    elif stage == 'confirm':
        if '--go' not in sys.argv:
            sys.exit('the 2021-2025 half is ONE look and needs the frozen rule from the search half; pass --go only then')
        if os.path.exists(os.path.join(OUTD, 'result_conf.json')):
            sys.exit('the confirmation look is spent')
        run('conf')
    else:
        sys.exit('usage: tape_burst.py bars | counts | run | confirm --go')
