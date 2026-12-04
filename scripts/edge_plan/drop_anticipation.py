"""Do volatility / volume conditions ANTICIPATE A LARGE DROP? (register row 283, FROZEN prereg docs/DROP_ANTICIPATION_PREREG_20261204.md,
family / claim drop_anticipation_20261204). User 2026-12-04 after the ~850-pt overnight drop: "There might be something related to volatility
and volume anticipating a large drop. Dont run it off our level fades" -> the market itself (hr-057), not setup fires.
Decision points: the T5A 2-hour size forecast events (walk-forward out-of-sample, scratch/stat_model/v3/t5a_preds_<ROOT>.parquet), loaded with
row 267's own frame() (hr-022). Explore window 2019-12-16..2025-05-16; sealed year dropped (asserted); vault not used.
Readings (all from bars that closed before the decision, cv-118):
  V1 size forecast  = T5A pred_model (the expected size of the next 2 hours).
  V2 volume surge   = volume of the 30 bars before the decision / its median at the same clock minute over the prior 20 sessions (>= 10).
  V3 fast drop      = 15-minute move before the decision at or below the 10th percentile of the prior 20 sessions' 1-minute readings
                      (same session part, >= 10 sessions): the falling knife, read on the market.
  HIGH = top third of V1 / V2 within (calendar year, session part); V3 is its own flag (and is tested against 0, not against the rest: see stat()).
Outcome (first passage, 120 min): from the decision close, does price reach -0.25 x ADR20 (DROP) or +0.25 x ADR20 (RALLY) first? Both in one bar
= tie (neither). a = 1 if DROP, -1 if RALLY, 0 otherwise. Statistic per day: V1 / V2 mean a (HIGH) - mean a (rest), V3 mean a (fast drops);
one-sided H1 > 0 (more drops than rallies), stationary bootstrap (validate), Holm over 6 (V1-V3 x RTH / Globex).
Stages: selftest | count (readings and N only, no outcome) | run (logs ONE look first, hr-023).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/drop_anticipation.py <stage>"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, p)
import validate as V  # noqa: E402
import size_accuracy_liquidity as S  # noqa: E402

FAMILY = 'drop_anticipation_20261204'
PREREG = 'docs/DROP_ANTICIPATION_PREREG_20261204.md'
SM = S.SM
ET = 'America/New_York'
EXPLORE = ('2019-12-16', '2025-05-16')
RECENT = ('2026-06-15', '2026-11-30')     # descriptive only
K, HORIZON, NREF, MINREF, KNIFE_PCT, MOVE_MIN = 0.25, 120, 20, 10, 0.10, 15
TICK, FEE_PTS = 0.25, 0.5                 # 1 tick slippage each side; Lucid $1 round trip = 0.5 NQ pt at $2/pt
FLOOR = 0.05                              # practical floor: 5 percentage points more drops than rallies
SEED = 283_001
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'drop_anticipation')
NS_MIN = 60 * 10**9


def minutes(root):
    return minutes_frame(pd.read_parquet(os.path.join(SM, f'stitched_1m_{root}.parquet'), columns=['ts_utc', 'contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date']))


def minutes_frame(B):
    """stitched_1m-schema bars (ts_utc index or column) -> the research frame. Shared by the research scripts and the live logger
    (scripts/edge_plan/quiet_wakeup_live.py), so live and research build readings from the same frame (hr-022)."""
    B = B[['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date'] + (['ts_utc'] if 'ts_utc' in B.columns else [])]
    ts = pd.DatetimeIndex(B['ts_utc'] if 'ts_utc' in B.columns else B.index)   # stored as the index (row 267's vol30 reads it the same way)
    B = B.reset_index(drop=True)
    ts = ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')
    B['ns'] = ts.as_unit('ns').asi8                                       # cv-135
    dec = (ts + pd.Timedelta(minutes=1)).tz_convert(ET)                   # the decision time this bar's close serves
    B['clock'] = dec.hour * 60 + dec.minute
    B['trade_date'] = pd.to_datetime(B.trade_date)
    return B.sort_values('ns').reset_index(drop=True)


def part_of(clock):
    return np.where((clock >= S.RTH0) & (clock < S.RTH1), 'RTH', 'GLX')


def bar_readings(B):
    """Per bar (as the last complete bar before a decision): vol30 and move15, same contract only."""
    ns, c, k = B.ns.to_numpy(), B.close.to_numpy(float), B.contract.to_numpy()
    cv = np.r_[0.0, np.cumsum(B.volume.to_numpy(float))]
    lo = np.searchsorted(ns, ns - 29 * NS_MIN, 'left')
    vol30 = cv[np.arange(len(ns)) + 1] - cv[lo]
    j = np.searchsorted(ns, ns - MOVE_MIN * NS_MIN, 'left')               # the bar exactly 15 min earlier, if present
    ok = (ns[j] == ns - MOVE_MIN * NS_MIN) & (k[j] == k)
    move15 = np.where(ok, c - c[j], np.nan)
    return vol30, move15


def rvol_ref(B, vol30):
    """Median vol30 at the same clock minute over the prior 20 trade dates (>= 10), as a (trade_date, clock) lookup."""
    X = pd.DataFrame({'d': B.trade_date, 'clock': B.clock, 'v': vol30}).pivot_table(index='d', columns='clock', values='v', aggfunc='last').sort_index()
    return X.rolling(NREF, min_periods=MINREF).median().shift(1)


def knife_pct(B, move15, ev_dates, ev_parts, ev_moves):
    """Percentile of each event's move15 among the prior 20 trade dates' 1-minute readings in the same part (>= 10 dates)."""
    D = pd.DataFrame({'d': B.trade_date, 'p': part_of(B.clock.to_numpy()), 'm': move15}).dropna()
    by = {(d, p): np.sort(g.m.to_numpy()) for (d, p), g in D.groupby(['d', 'p'])}
    days = sorted(D.d.unique())
    pos = {d: i for i, d in enumerate(days)}
    out = np.full(len(ev_dates), np.nan)
    E = pd.DataFrame({'d': ev_dates, 'p': ev_parts, 'm': ev_moves, 'i': np.arange(len(ev_dates))})
    for (d, p), g in E.groupby(['d', 'p']):
        if d not in pos:
            continue
        prior = [by[(q, p)] for q in days[max(0, pos[d] - NREF):pos[d]] if (q, p) in by]
        if len(prior) < MINREF:
            continue
        ref = np.sort(np.concatenate(prior))
        m = g.m.to_numpy()
        out[g.i.to_numpy()] = np.where(np.isfinite(m), np.searchsorted(ref, m, 'right') / len(ref), np.nan)
    return out


def first_passage(B, start_ns, entry, adr, horizon=HORIZON, k=K):
    """a = +1 DROP first, -1 RALLY first, 0 neither / tie; short P&L in points (barrier fill, or the bar open if it opened past it, cv-030;
    else the last bar's close), net of 1 tick each side and the Lucid fee. Bars starting in [start, start + horizon), same contract."""
    ns, o, h, l, c, kk = B.ns.to_numpy(), B.open.to_numpy(float), B.high.to_numpy(float), B.low.to_numpy(float), B.close.to_numpy(float), B.contract.to_numpy()
    i0 = np.searchsorted(ns, start_ns, 'left')
    i1 = np.searchsorted(ns, start_ns + horizon * NS_MIN, 'left')
    a = np.zeros(len(start_ns)); pnl = np.full(len(start_ns), np.nan); tie = np.zeros(len(start_ns), bool)
    for n in range(len(start_ns)):
        s, e = i0[n], i1[n]
        if e <= s or not np.isfinite(adr[n]) or adr[n] <= 0:
            continue
        seg = slice(s, e)
        same = kk[seg] == kk[s]
        if not same.all():
            e = s + int(np.argmin(same)); seg = slice(s, e)
            if e <= s:
                continue
        dn, up = entry[n] - k * adr[n], entry[n] + k * adr[n]
        hd, hu = l[seg] <= dn, h[seg] >= up
        fd = int(np.argmax(hd)) if hd.any() else 10**9
        fu = int(np.argmax(hu)) if hu.any() else 10**9
        if fd == fu and fd < 10**9:
            tie[n] = True; px = c[s + fd]
        elif fd < fu:
            a[n] = 1; px = min(dn, o[s + fd])
        elif fu < fd:
            a[n] = -1; px = max(up, o[s + fu])
        else:
            px = c[e - 1]
        pnl[n] = (entry[n] - px) - 2 * TICK - FEE_PTS
    return a, pnl, tie


def events(root, B, windows):
    """T5A forecast events in the windows (row 267's frame: sealed dropped, asserted) with the three readings; no outcome."""
    P = S.frame(root, False)
    keep = np.zeros(len(P), bool)
    for lo, hi in windows:
        keep |= (P.trade_date >= lo) & (P.trade_date <= hi)
    P = P[keep].reset_index(drop=True)
    E = pd.read_parquet(os.path.join(SM, f'events_{root}.parquet'), columns=['close', 'adr20'])
    P['entry'] = E['close'].reindex(P.eid).to_numpy(float)
    P['adr'] = E['adr20'].reindex(P.eid).to_numpy(float)
    P['part'] = np.where(P.rth, 'RTH', 'GLX')
    dns = pd.DatetimeIndex(P.decision_ts).tz_convert('UTC').as_unit('ns').asi8
    P['start_ns'] = dns
    vol30, move15 = bar_readings(B)
    ns = B.ns.to_numpy()
    j = np.clip(np.searchsorted(ns, dns - NS_MIN, 'left'), 0, len(ns) - 1)
    ok = ns[j] == dns - NS_MIN                                            # the last complete bar must exist exactly
    P['vol30b'] = np.where(ok, vol30[j], np.nan)
    P['move15'] = np.where(ok, move15[j], np.nan)
    R = rvol_ref(B, vol30).stack()
    ref = R.reindex(pd.MultiIndex.from_arrays([P.trade_date, P.clock])).to_numpy(float)
    P['rvol'] = P.vol30b / ref
    P['knife_pct'] = knife_pct(B, move15, P.trade_date.to_numpy(), P.part.to_numpy(), P.move15.to_numpy())
    terc = lambda v: v.rank(method='first').pipe(lambda r: pd.qcut(r, 3, labels=False)) if v.notna().sum() >= 3 else v * np.nan  # noqa: E731
    P['v1_high'] = P.groupby(['year', 'part'])['pred_model'].transform(terc) == 2
    P['v2_terc'] = P.groupby(['year', 'part'])['rvol'].transform(terc)
    P['v2_high'] = P.v2_terc == 2
    P['v3_high'] = P.knife_pct <= KNIFE_PCT
    P['v2_known'] = P.v2_terc.notna(); P['v3_known'] = P.knife_pct.notna(); P['v1_known'] = P.pred_model.notna()
    return P


def counts(P):
    out = {}
    for p in ('RTH', 'GLX'):
        X = P[P.part == p]
        out[p] = dict(events=len(X), days=int(X.trade_date.nunique()),
                      **{f'{v}_high': int((X[f'{v}_high'] & X[f'{v}_known']).sum()) for v in ('v1', 'v2', 'v3')},
                      **{f'{v}_known': int(X[f'{v}_known'].sum()) for v in ('v1', 'v2', 'v3')})
    return out


def stat(X, v):
    """V1 / V2 (unsigned conditions): per day with both groups, mean a HIGH - mean a rest. V3 (fast drop, a signed condition whose 'rest' is
    mostly the fast RALLIES, so a contrast would be a general momentum test): per day, mean a over the fast-drop events against 0 (under a
    driftless random walk the two +-0.25 ADR20 barriers are equally likely; NQ's upward drift only works against H1). Frozen 2026-12-04
    after the outcome-blind counts showed 8,431 of 11,519 Globex down-trigger events are flagged, before any outcome."""
    k = X[X[f'{v}_known']]
    hi = k[f'{v}_high']
    if v == 'v3':
        x = k[hi].groupby('trade_date').a.mean().to_numpy(float)
        return x, float(k.a[hi].mean()), k, hi
    D = pd.DataFrame({'d': k.trade_date, 'h': k.a.where(hi), 'r': k.a.where(~hi)}).groupby('d').agg(h=('h', 'mean'), r=('r', 'mean')).dropna()
    x = (D.h - D.r).to_numpy(float)
    pooled = float(k.a[hi].mean() - k.a[~hi].mean())
    return x, pooled, k, hi


def test(P, PE, PR):
    res = {}
    for v in ('v1', 'v2', 'v3'):
        for p in ('RTH', 'GLX'):
            X = P[P.part == p]
            x, pooled, k, hi = stat(X, v)
            yr = k.trade_date.dt.year
            h1 = stat(X[X.trade_date.dt.year <= 2022], v)[1]; h2 = stat(X[X.trade_date.dt.year >= 2023], v)[1]
            es = stat(PE[PE.part == p], v)[1]; rc = stat(PR[PR.part == p], v)[1] if len(PR) else float('nan')
            res[f'{v}_{p}'] = dict(days=len(x), n_high=int(hi.sum()), n_rest=int((~hi).sum()), pooled_delta=pooled, mean_day_delta=float(np.mean(x)),
                                   p=V.stationary_boot_p(x, reps=5000, seed=SEED) if len(x) > 30 else float('nan'),
                                   drop_rally_high=[float((k.a[hi] == 1).mean()), float((k.a[hi] == -1).mean())],
                                   drop_rally_rest=[float((k.a[~hi] == 1).mean()), float((k.a[~hi] == -1).mean())],
                                   halves=[h1, h2], es_pooled=es, recent_pooled=rc, mde=2.49 * float(np.std(x, ddof=1)) / np.sqrt(len(x)),
                                   short_usd_high=2 * float(k.pnl[hi].mean()), short_usd_all=2 * float(k.pnl.mean()),
                                   ties_high=int(k.tie[hi].sum()), years=sorted(int(y) for y in yr.unique()))
            if v == 'v3':   # descriptive mirror: after a fast RALLY (top decile), mean a (negative = rallies continue too = general momentum)
                fr = k.knife_pct >= 1 - KNIFE_PCT
                res[f'{v}_{p}']['fast_rally_mean_a'] = [int(fr.sum()), float(k.a[fr].mean())]
    adj = V.holm([r['p'] for r in res.values()])
    for r, a in zip(res.values(), adj):
        r['holm'] = float(a)
        r['lead'] = bool(a < 0.10 and r['pooled_delta'] >= FLOOR and min(r['halves']) > 0 and r['es_pooled'] > 0)
    return res


def log_look(n):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES T5A events {EXPLORE[0]}..{EXPLORE[1]} (+ recent {RECENT[0]}..{RECENT[1]} descriptive)', kind='EXPLORE', tests=6,
        label='Drop anticipation: size forecast / volume surge / fast drop -> more drops than rallies next 2h (RTH, Globex)', script='scripts/edge_plan/drop_anticipation.py',
        prereg=PREREG, claimSlug=FAMILY, ref='drop_anticipation_20261204_run1', notes=n)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def with_outcome(P, B):
    a, pnl, tie = first_passage(B, P.start_ns.to_numpy(), P.entry.to_numpy(float), P.adr.to_numpy(float))
    return P.assign(a=a, pnl=pnl, tie=tie)


def main_run():
    built = {}
    for r in ('NQ', 'ES'):
        B = minutes(r)
        built[r] = (events(r, B, [EXPLORE, RECENT]), None)
        del B
    n = {r: counts(built[r][0]) for r in built}
    print(log_look(n))
    out = {}
    for r in ('NQ', 'ES'):
        B = minutes(r); out[r] = with_outcome(built[r][0], B); del B
    ex = lambda X: X[X.trade_date <= EXPLORE[1]]  # noqa: E731
    rc = lambda X: X[X.trade_date >= RECENT[0]]  # noqa: E731
    res = test(ex(out['NQ']), ex(out['ES']), rc(out['NQ']))
    os.makedirs(OUT, exist_ok=True)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for k_, r in res.items():
        print(f"{k_}: HIGH {r['n_high']} vs rest {r['n_rest']} ({r['days']} days) | drop/rally HIGH {r['drop_rally_high'][0]:.3f}/{r['drop_rally_high'][1]:.3f} "
              f"rest {r['drop_rally_rest'][0]:.3f}/{r['drop_rally_rest'][1]:.3f} | delta {r['pooled_delta']:+.3f} (day {r['mean_day_delta']:+.3f}) p {r['p']:.4f} Holm {r['holm']:.3f} "
              f"| halves {r['halves'][0]:+.3f}/{r['halves'][1]:+.3f} ES {r['es_pooled']:+.3f} recent {r['recent_pooled']:+.3f} | MDE {r['mde']:.3f} | short $ HIGH {r['short_usd_high']:+.2f} "
              f"all {r['short_usd_all']:+.2f} | LEAD {r['lead']}")


def selftest():
    t0 = pd.Timestamp('2024-03-04 14:00', tz='UTC').as_unit('ns').value
    def mk(o, h, l, c, contract=None):
        n = len(c)
        return pd.DataFrame({'ns': t0 + np.arange(n) * NS_MIN, 'open': o, 'high': h, 'low': l, 'close': c,
                             'contract': contract if contract is not None else ['NQH24'] * n})
    base = np.full(10, 100.0)
    B = mk(base, base + 1, base - 1, base); B.loc[3, 'low'] = 80                      # drop of 20 at bar 3 (k x adr = 0.25 x 40 = 10)
    a, pnl, tie = first_passage(B, np.array([t0]), np.array([100.0]), np.array([40.0]), horizon=10)
    assert a[0] == 1 and abs(pnl[0] - (10 - 2 * TICK - FEE_PTS)) < 1e-9, 'drop first: short wins k x adr less costs'
    B = mk(base, base + 1, base - 1, base); B.loc[2, ['open', 'high']] = [115, 116]     # rally gapping past the +10 barrier
    a, pnl, _ = first_passage(B, np.array([t0]), np.array([100.0]), np.array([40.0]), horizon=10)
    assert a[0] == -1 and abs(pnl[0] - (100 - 115 - 2 * TICK - FEE_PTS)) < 1e-9, 'rally first: stop fills at the gapped open (cv-030)'
    B = mk(base, base + 1, base - 1, base); B.loc[4, ['high', 'low']] = [120, 80]
    a, _, tie = first_passage(B, np.array([t0]), np.array([100.0]), np.array([40.0]), horizon=10)
    assert a[0] == 0 and tie[0], 'both barriers in one bar = tie'
    B = mk(base, base + 1, base - 1, base, ['NQH24'] * 3 + ['NQM24'] * 7); B.loc[5, 'low'] = 50
    a, _, _ = first_passage(B, np.array([t0]), np.array([100.0]), np.array([40.0]), horizon=10)
    assert a[0] == 0, 'a contract change ends the window (no roll-gap outcome)'
    c = np.arange(40, dtype=float); B = mk(c, c, c, c).assign(volume=1)
    v30, m15 = bar_readings(B)
    assert m15[20] == 15 and np.isnan(m15[10]) and v30[35] == 30, 'move15 = 15 bars back, NaN without history; vol30 = 30 bars'
    B2 = B.copy(); B2.loc[21:, 'close'] = -999
    assert bar_readings(B2)[1][20] == m15[20], 'a reading never sees later bars'
    days = pd.bdate_range('2024-01-01', periods=30)
    Bk = pd.DataFrame({'trade_date': np.repeat(days, 5), 'clock': 600})
    mv = np.tile(np.linspace(-5, 5, 5), 30); mv[-5:] = -1000                          # the event day itself holds an extreme reading
    pc = knife_pct(Bk, mv, np.array([days[-1]]), np.array(['RTH']), np.array([-10.0]))
    assert pc[0] == 0.0, 'the reference is the prior 20 days only (the event day\'s own -1000 would give 1/105)'
    rng = np.random.default_rng(5); ps = []
    for s in range(30):
        x = rng.normal(0, 0.5, 400); ps.append(V.stationary_boot_p(x, reps=300, seed=s))
    assert 0.3 < np.mean(ps) < 0.7, f'null days: p roughly uniform ({np.mean(ps):.2f})'
    assert V.stationary_boot_p(rng.normal(0.1, 0.5, 400), reps=300, seed=1) < 0.05, 'a +0.1 per-day effect is found'
    print('selftest: 9/9 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'run'])
    a = ap.parse_args()
    if a.stage == 'selftest':
        return selftest()
    if a.stage == 'count':
        out = {}
        for r in ('NQ', 'ES'):
            B = minutes(r); P = events(r, B, [EXPLORE, RECENT]); del B
            out[r] = {'explore': counts(P[P.trade_date <= EXPLORE[1]]), 'recent': counts(P[P.trade_date >= RECENT[0]])}
        os.makedirs(OUT, exist_ok=True)
        json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
        print(json.dumps(out, indent=1))
        return
    main_run()


if __name__ == '__main__':
    main()
