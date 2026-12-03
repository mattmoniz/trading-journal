"""Row 254 EXPLORE (docs/ABVDIFF_PLAYBOOK_TESTS_PREREG_20261202.md): seven pre-defined tests of an ABVDIFF 'playbook', RTH 2026-06-15..11-30.
One EXPLORE look (tests 7) before any outcome is computed; Holm m = 7 at 0.10; 5-session block bootstrap."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import breadth_t5a_residual as B

ROOT = B.ROOT
START, END = '2026-06-15', '2026-11-30'
FAMILY = 'abvdiff_playbook_20261202'
ET = 'America/New_York'
MIN_N = 100


def asof_vals(series, when):
    v, ts = B.asof(series, when)
    return v, pd.DatetimeIndex(ts).tz_localize('UTC').tz_convert(ET)


def features(with_y=True):
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/events_NQ.parquet'))
    ev = ev[(ev.session == 'RTH') & (ev.trade_date >= START) & (ev.trade_date <= END)].sort_values('decision_ts').reset_index(drop=True)
    t = pd.DatetimeIndex(ev.decision_ts)
    tet = t.tz_convert(ET)
    etd = tet.date
    lo = pd.Timestamp(START, tz='UTC') - pd.Timedelta(days=2)
    abv = B.load_scid('ABVDIFF-NQ', lo)
    niss = B.load_scid('NISS-NQ', lo)
    a1, a1t = asof_vals(abv, t); a0, a0t = asof_vals(abv, t - pd.Timedelta(minutes=15))
    same = (a1t.date == etd) & (a0t.date == etd)
    ev['S'] = np.where(same, a1 - a0, np.nan)
    ev['ABV_lvl'] = np.where(a1t.date == etd, a1, np.nan)
    n1, n1t = asof_vals(niss, t)
    ev['NISS_abs'] = np.where((n1t.date == etd) & ((t - n1t.tz_convert('UTC')) <= pd.Timedelta(minutes=5)), np.abs(n1), np.nan)
    # ABVDIFF running mean since 09:30 ET and R^2 of its last 30 one-minute values (causal: prints strictly before t)
    abv_min = abv.resample('1min').last().dropna()          # value at the END of each minute's prints, index = minute start
    abv_min.index = abv_min.index + pd.Timedelta(minutes=1)  # known at minute end
    run_mean, r2 = np.full(len(ev), np.nan), np.full(len(ev), np.nan)
    for i, (ti, ttet) in enumerate(zip(t, tet)):
        open_utc = pd.Timestamp(ttet.date(), tz=ET).replace(hour=9, minute=30).tz_convert('UTC')
        seg = abv_min[(abv_min.index > open_utc) & (abv_min.index <= ti)]
        if len(seg) >= 5:
            run_mean[i] = seg.mean()
        w = abv_min[(abv_min.index > ti - pd.Timedelta(minutes=30)) & (abv_min.index <= ti)]
        if len(w) >= 20 and w.std() > 0:
            x = (w.index - w.index[0]).total_seconds().values
            r2[i] = np.corrcoef(x, w.values)[0, 1] ** 2
    ev['A'] = np.sign(ev.ABV_lvl - run_mean)
    ev['R2'] = r2
    st = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/stitched_1m_NQ.parquet'), columns=['high', 'low', 'close', 'bid_volume', 'ask_volume'])
    st = st[(st.index >= lo - pd.Timedelta(days=2)) & (st.index <= pd.Timestamp(END, tz='UTC') + pd.Timedelta(days=2))]
    st = st[~st.index.duplicated()].sort_index()
    cd = (st.ask_volume - st.bid_volume).cumsum()
    c_now, _ = B.asof(st.close, t)
    c_30, _ = B.asof(st.close, t - pd.Timedelta(minutes=30))
    d1, _ = B.asof(cd, t); d0, _ = B.asof(cd, t - pd.Timedelta(minutes=15))
    scale = ev.adr20.values / c_now
    ev['R30'] = np.log(c_now / c_30) / scale
    ev['D'] = d1 - d0
    # new 30-minute extreme on the last completed bar
    lows, highs = st.low, st.high
    prior_low = lows.shift(1).rolling(30, min_periods=30).min()
    prior_high = highs.shift(1).rolling(30, min_periods=30).max()
    lb, _ = B.asof(lows, t); hb, _ = B.asof(highs, t)
    pl, _ = B.asof(prior_low, t); ph, _ = B.asof(prior_high, t)
    ev['new_low'] = lb <= pl
    ev['new_high'] = hb >= ph
    for h in ((30, 60, 120) if with_y else ()):
        ch, cht = B.asof(st.close, t + pd.Timedelta(minutes=h))
        end_et = (t + pd.Timedelta(minutes=h)).tz_convert(ET)
        ok = (end_et.hour * 60 + end_et.minute <= 960) & (pd.DatetimeIndex(cht).tz_localize('UTC').tz_convert(ET).date == etd)
        ev[f'Y{h}'] = np.where(ok, np.log(ch / c_now) / scale, np.nan)
    ev['bucket'] = (tet.hour * 60 + tet.minute) // 30
    return ev


def rolling_stats(ev):
    days = sorted(ev.trade_date.unique())
    td = ev.trade_date.values
    for col in ('S', 'D'):
        z = np.full(len(ev), np.nan)
        for i, day in enumerate(days):
            if i < 20:
                continue
            prior = ev[np.isin(td, days[i - 20:i])]
            m = td == day
            for bkt in np.unique(ev.bucket.values[m]):
                ref = prior[col][(prior.bucket == bkt)].dropna()
                if len(ref) < 15 or ref.std() == 0:
                    continue
                mm = m & (ev.bucket.values == bkt)
                z[mm] = (ev[col].values[mm] - ref.mean()) / ref.std()
        ev['z' + col] = z
    for col in ('zS', 'zD', 'NISS_abs', 'R2'):
        rk = np.full(len(ev), np.nan); vals = ev[col].values
        for i, day in enumerate(days):
            if i < 20:
                continue
            ref = vals[np.isin(td, days[i - 20:i])]; ref = ref[np.isfinite(ref)]
            if len(ref) < 50:
                continue
            m = td == day
            rk[m] = np.where(np.isfinite(vals[m]), np.searchsorted(np.sort(ref), vals[m]) / len(ref), np.nan)
        ev['q' + col] = rk
    return ev


def boot(values, days, one_sided=True, n=3000, seed=254):
    """Mean of `values` (already signed so that > 0 = the claim) with a 5-session block bootstrap p (centred)."""
    v = np.asarray(values, float); days = np.asarray(days)
    ud = np.array(sorted(set(days))); pos = {x: i for i, x in enumerate(ud)}; di = np.array([pos[x] for x in days])
    obs = v.mean()
    rng = np.random.default_rng(seed); st = []
    for _ in range(n):
        s0 = rng.integers(0, max(1, len(ud) - 4), size=int(np.ceil(len(ud) / 5)))
        sel = np.concatenate([np.arange(s, min(s + 5, len(ud))) for s in s0])[:len(ud)]
        w = np.bincount(sel, minlength=len(ud))[di].astype(float)
        if w.sum() > 0:
            st.append((w * v).sum() / w.sum())
    st = np.array(st); c = st - st.mean()
    p = float(np.mean(c >= obs)) if one_sided else float(np.mean(np.abs(c) >= abs(obs)))
    return float(obs), p, float(st.std())


def diff_boot(v1, d1, v2, d2, n=3000, seed=254):
    """mean(v1) - mean(v2), block bootstrap over the union of sessions, one-sided p."""
    days = np.concatenate([d1, d2]); vals = np.concatenate([v1, v2]); g = np.r_[np.ones(len(v1)), np.zeros(len(v2))]
    ud = np.array(sorted(set(days))); pos = {x: i for i, x in enumerate(ud)}; di = np.array([pos[x] for x in days])
    obs = np.mean(v1) - np.mean(v2)
    rng = np.random.default_rng(seed); st = []
    for _ in range(n):
        s0 = rng.integers(0, max(1, len(ud) - 4), size=int(np.ceil(len(ud) / 5)))
        sel = np.concatenate([np.arange(s, min(s + 5, len(ud))) for s in s0])[:len(ud)]
        w = np.bincount(sel, minlength=len(ud))[di].astype(float)
        a, b = (w * g).sum(), (w * (1 - g)).sum()
        if a and b:
            st.append((w * g * vals).sum() / a - (w * (1 - g) * vals).sum() / b)
    st = np.array(st)
    return float(obs), float(np.mean((st - st.mean()) >= obs)), float(st.std())


def run_tests(ev, y):
    e = ev[np.isfinite(ev[y])]
    out = {}
    # T1 regression, two-sided
    d = e[np.isfinite(e.zS) & np.isfinite(e.zD) & np.isfinite(e.R30)]
    if len(d) >= MIN_N:
        X = np.column_stack([np.ones(len(d)), d.zS, d.zD, d.R30]); b = np.linalg.lstsq(X, d[y].values, rcond=None)[0]
        ud = np.array(sorted(d.trade_date.unique())); pos = {x: i for i, x in enumerate(ud)}; di = np.array([pos[x] for x in d.trade_date])
        rng = np.random.default_rng(254); bs = []
        for _ in range(3000):
            s0 = rng.integers(0, len(ud) - 4, size=int(np.ceil(len(ud) / 5)))
            sel = np.concatenate([np.arange(s, s + 5) for s in s0])[:len(ud)]
            w = np.sqrt(np.bincount(sel, minlength=len(ud))[di].astype(float))
            bs.append(np.linalg.lstsq(X * w[:, None], d[y].values * w, rcond=None)[0][1])
        bs = np.array(bs)
        out['T1'] = dict(n=int(len(d)), stat=float(b[1]), p=float(np.mean(np.abs(bs - bs.mean()) >= abs(b[1]))), se=float(bs.std()), what='coef of time-of-day z of ABVDIFF on Y (ADR20 per z)')
    qS, qD = e.qzS, e.qzD
    def signed_test(name, mask, sign, what):
        m = mask & np.isfinite(sign) & (sign != 0)
        if m.sum() < MIN_N:
            out[name] = dict(n=int(m.sum()), stat=None, p=1.0, what=what, note='not testable (< 100)')
            return
        obs, p, se = boot((sign[m] * e[y][m]).values, e.trade_date[m].values)
        out[name] = dict(n=int(m.sum()), stat=obs, p=p, se=se, what=what)
    sS, sD = np.sign(e.zS), np.sign(e.zD)
    t2 = ((qS >= 2/3) & (qD < 2/3) & (e.zS > 0)) | ((qS <= 1/3) & (qD > 1/3) & (e.zS < 0))
    signed_test('T2', t2, sS, 'stocks lead, futures lag: mean sign(zS) x Y (futures catch up)')
    t3 = ((qD >= 2/3) & (qS < 2/3) & (e.zD > 0)) | ((qD <= 1/3) & (qS > 1/3) & (e.zD < 0))
    signed_test('T3', t3, -sD, 'futures-led squeeze: mean -sign(zD) x Y (pulled back)')
    t4 = ((qS >= 2/3) & (qD >= 2/3)) | ((qS <= 1/3) & (qD <= 1/3))
    signed_test('T4', t4, sS, 'alignment: mean sign(zS) x Y (continuation)')
    medS = e.zS.median()
    rev = pd.Series(np.nan, index=e.index)
    rev[(e.new_low == True) & (e.zS >= medS)] = 1.0       # new low without stock-selling confirmation -> expect up
    rev[(e.new_high == True) & (e.zS <= medS)] = -1.0     # new high without stock-buying confirmation -> expect down
    signed_test('T5', rev.notna(), rev, 'effort vs result: reversal after an unconfirmed new 30-min extreme')
    qN, qR = e.qNISS_abs, e.qR2
    C = np.sign(e.R30) * e[y]
    tr, bal = (qN >= 2/3) & (qR >= 2/3) & np.isfinite(C) & (e.R30 != 0), (qN <= 1/3) & (qR <= 1/3) & np.isfinite(C) & (e.R30 != 0)
    if tr.sum() >= MIN_N and bal.sum() >= MIN_N:
        obs, p, se = diff_boot(C[tr].values, e.trade_date[tr].values, C[bal].values, e.trade_date[bal].values)
        out['T6'] = dict(n_trend=int(tr.sum()), n_balance=int(bal.sum()), stat=obs, p=p, se=se, mean_trend=float(C[tr].mean()), mean_balance=float(C[bal].mean()),
                         what='continuation on TREND (|NISS| + steady ABVDIFF slope) minus BALANCE days')
    else:
        out['T6'] = dict(n_trend=int(tr.sum()), n_balance=int(bal.sum()), stat=None, p=1.0, note='not testable (< 100)')
    signed_test('T7', np.isfinite(e.A), e.A, 'ABVDIFF above / below its intraday running mean: mean A x Y')
    return out


def holm(ps):
    k = sorted(ps, key=ps.get); m = len(k); run = 0; out = {}
    for i, t in enumerate(k):
        run = max(run, min(1.0, (m - i) * ps[t])); out[t] = run
    return out


def main():
    lk = dict(family=FAMILY, dataWindow=f'{START}..{END} RTH', kind='EXPLORE', tests=7, label='Row 254: ABVDIFF playbook, 7 pre-defined tests',
              script='scripts/stat_model/next_tests/abvdiff_playbook.py', prereg='docs/ABVDIFF_PLAYBOOK_TESTS_PREREG_20261202.md')
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look logging failed: ' + r.stderr[-300:])
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    ev = rolling_stats(features())
    prim = run_tests(ev, 'Y60')
    hp = holm({k: v['p'] for k, v in prim.items()})
    for k in prim:
        prim[k]['p_holm'] = hp[k]; prim[k]['holm_pass_0.10'] = hp[k] <= 0.10
    days = sorted(ev.trade_date.unique()); mid = days[len(days) // 2]
    halves = {'first': run_tests(ev[ev.trade_date < mid], 'Y60'), 'second': run_tests(ev[ev.trade_date >= mid], 'Y60')}
    other = {f'Y{h}': run_tests(ev, f'Y{h}') for h in (30, 120)}
    def slim(d):
        return {k: {kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in v.items() if kk in ('n', 'n_trend', 'n_balance', 'stat', 'p')} for k, v in d.items()}
    out = dict(look_id=look, window=f'{START}..{END}', units='Y in ADR20 log units (0.01 = 1% of a 20-day average daily range)',
               primary_Y60=prim, halves={k: slim(v) for k, v in halves.items()}, other_horizons={k: slim(v) for k, v in other.items()})
    with open(os.path.join(ROOT, 'scratch/stat_model/next_tests/abvdiff_playbook.json'), 'w') as f:
        json.dump(out, f, indent=1, default=float)
    print(json.dumps(out, indent=1, default=float))


if __name__ == '__main__':
    main()
