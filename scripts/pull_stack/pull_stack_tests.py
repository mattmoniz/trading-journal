"""Row 255 tests (docs/PULL_STACK_PREREG_20261202.md, FROZEN): Sierra pull / stack rebuilt from .depth (scratch/pull_stack/<date>.parquet,
104 validated dates 2026-06-15..12-02), RTH. T1 size, T2 direction, T3 breakout holding vs pulled, T4 level-fade defending side stacked vs
pulled, T5 exit when the defending side pulls. Holm m = 5 at 0.10; 5-session block bootstrap. ONE explore look before any outcome.
  --dry : features and group counts only (no outcome, no look).
Implementation details fixed here (not in the prereg text, decided before any outcome): a minute row covers [m, m+60 s), so a decision
at t uses rows with start <= t - 1 min; side values are time-of-day z-scored against the same 30-minute ET bucket over the prior 20
sessions' RTH minutes; T3 break moments are de-clustered with a 15-minute cooldown per direction (the outcome horizon)."""
import argparse, glob, json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model', 'next_tests'))
ET = 'America/New_York'
FAMILY = 'pull_stack_20261202'
MIN_N = 100


def load_minutes():
    man = pd.read_csv(os.path.join(ROOT, 'scratch/pull_stack/manifest.csv'))
    ok = set(man[man.status == 'ok'].date.astype(str))
    frames = []
    for f in sorted(glob.glob(os.path.join(ROOT, 'scratch/pull_stack/*.parquet'))):
        d = os.path.basename(f)[:10]
        if d not in ok:
            continue
        x = pd.read_parquet(f, columns=['date', 'ts_min_us', 'et_min', 'is_rth', 'pull_bid_5', 'pull_ask_5', 'PULL_BID_5', 'PULL_ASK_5',
                                        'PULL_BID_5_2m', 'PULL_ASK_5_2m', 'valid'])
        frames.append(x[x.is_rth & x.valid])
    m = pd.concat(frames, ignore_index=True)
    m['ts'] = pd.to_datetime(m.ts_min_us, unit='us', utc=True)
    m['bucket'] = m.et_min // 30
    m['date'] = m.date.astype(str)
    m['IMB'] = m.PULL_BID_5 - m.PULL_ASK_5
    m['ACT'] = m.PULL_BID_5.abs() + m.PULL_ASK_5.abs()
    # forward 5-minute sums (minutes t .. t+4) for T5, per date
    m = m.sort_values('ts').reset_index(drop=True)
    for side in ('bid', 'ask'):
        s = m.groupby('date')[f'pull_{side}_5'].transform(lambda v: v[::-1].rolling(5, min_periods=5).sum()[::-1])
        m[f'FWD5_{side.upper()}'] = s
    return m


def tod_z(m, cols):
    """z of each column vs the same 30-min bucket over the prior 20 sessions (dates in the pull-stack set)."""
    days = sorted(m.date.unique())
    out = {c: np.full(len(m), np.nan) for c in cols}
    for i, day in enumerate(days):
        if i < 20:
            continue
        prior = m[m.date.isin(days[i - 20:i])]
        stats = prior.groupby('bucket')[cols].agg(['mean', 'std'])
        idx = np.where(m.date.values == day)[0]
        b = m.bucket.values[idx]
        for c in cols:
            mu = stats[(c, 'mean')].reindex(b).values
            sd = stats[(c, 'std')].reindex(b).values
            out[c][idx] = (m[c].values[idx] - mu) / sd
    for c in cols:
        m['z_' + c] = out[c]
    return m


def tercile_flags(values, dates, days):
    """top / bottom tercile flags vs the prior 20 sessions' values of the same quantity (causal)."""
    v = np.asarray(values, float); d = np.asarray(dates)
    top, bot = np.zeros(len(v), bool), np.zeros(len(v), bool)
    for i, day in enumerate(days):
        if i < 20:
            continue
        ref = v[np.isin(d, days[i - 20:i])]; ref = ref[np.isfinite(ref)]
        if len(ref) < 30:
            continue
        lo, hi = np.quantile(ref, [1 / 3, 2 / 3])
        mm = (d == day) & np.isfinite(v)
        top |= mm & (v >= hi); bot |= mm & (v <= lo)
    return top, bot


def bars():
    st = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/stitched_1m_NQ.parquet'), columns=['high', 'low', 'close', 'bid_volume', 'ask_volume'])
    st = st[(st.index >= pd.Timestamp('2026-05-01', tz='UTC')) & (st.index <= pd.Timestamp('2026-12-03', tz='UTC'))]
    return st[~st.index.duplicated()].sort_index()


def asof(series, when):
    idx = series.index.searchsorted(when, side='left') - 1
    out = np.full(len(when), np.nan); ok = idx >= 0
    out[ok] = series.values[idx[ok]]
    return out


def adr_by_date():
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/events_NQ.parquet'), columns=['trade_date', 'adr20'])
    return ev.drop_duplicates('trade_date').set_index(pd.to_datetime(ev.drop_duplicates('trade_date').trade_date).dt.strftime('%Y-%m-%d')).adr20


def fade_fires():
    env = dict(os.environ)
    for line in open(os.path.join(ROOT, '.env')):
        if line.startswith('DB_PASSWORD='):
            env['PGPASSWORD'] = line.strip().split('=', 1)[1]
    q = ("SELECT id, setup_type, fired_at FROM active_setups WHERE origin_status IN ('ACTIVE','SHADOW') AND is_cluster_primary "
         "AND is_rth AND setup_type ILIKE '%%FADE%%' AND (setup_type LIKE '%%_LONG%%' OR setup_type LIKE '%%_SHORT%%') "
         "AND fired_at >= '2026-06-15' AND fired_at < '2026-12-03'")
    r = subprocess.run(['psql', '-h', 'localhost', '-U', 'trader', '-d', 'trading_journal', '-At', '-F', '|', '-c', q.replace('%%', '%')],
                       capture_output=True, text=True, env=env, timeout=120)
    rows = [l.split('|') for l in r.stdout.strip().splitlines() if l]
    f = pd.DataFrame(rows, columns=['id', 'setup_type', 'fired_at'])
    f['dir'] = np.where(f.setup_type.str.contains('_LONG'), 1, -1)
    fa = pd.to_datetime(f.fired_at, format='mixed').dt.tz_localize(ET, ambiguous='NaT', nonexistent='NaT')
    f['t'] = (fa.dt.floor('min') + pd.Timedelta(minutes=1)).dt.tz_convert('UTC')     # fired_at = bar START (cv-121): known at bar close
    return f.dropna(subset=['t'])


def boot_mean(v, days, n=3000, seed=255):
    v = np.asarray(v, float); days = np.asarray(days)
    ud = np.array(sorted(set(days))); pos = {x: i for i, x in enumerate(ud)}; di = np.array([pos[x] for x in days])
    obs = v.mean(); rng = np.random.default_rng(seed); st = []
    for _ in range(n):
        s0 = rng.integers(0, max(1, len(ud) - 4), size=int(np.ceil(len(ud) / 5)))
        sel = np.concatenate([np.arange(s, min(s + 5, len(ud))) for s in s0])[:len(ud)]
        w = np.bincount(sel, minlength=len(ud))[di].astype(float)
        if w.sum():
            st.append((w * v).sum() / w.sum())
    st = np.array(st)
    return float(obs), float(np.mean((st - st.mean()) >= obs)), float(st.std())


def boot_diff(a, da, b, db, n=3000, seed=255):
    vals = np.r_[a, b]; g = np.r_[np.ones(len(a)), np.zeros(len(b))]; days = np.r_[da, db]
    ud = np.array(sorted(set(days))); pos = {x: i for i, x in enumerate(ud)}; di = np.array([pos[x] for x in days])
    obs = np.mean(a) - np.mean(b); rng = np.random.default_rng(seed); st = []
    for _ in range(n):
        s0 = rng.integers(0, max(1, len(ud) - 4), size=int(np.ceil(len(ud) / 5)))
        sel = np.concatenate([np.arange(s, min(s + 5, len(ud))) for s in s0])[:len(ud)]
        w = np.bincount(sel, minlength=len(ud))[di].astype(float)
        x, y = (w * g).sum(), (w * (1 - g)).sum()
        if x and y:
            st.append((w * g * vals).sum() / x - (w * (1 - g) * vals).sum() / y)
    st = np.array(st)
    return float(obs), float(np.mean((st - st.mean()) >= obs)), float(st.std())


def build(dry):
    m = tod_z(load_minutes(), ['ACT', 'IMB', 'PULL_BID_5_2m', 'PULL_ASK_5_2m', 'FWD5_BID', 'FWD5_ASK'])
    days = sorted(m.date.unique())
    mi = m.set_index('ts')
    st = bars(); adr = adr_by_date()
    delta = (st.ask_volume - st.bid_volume)
    cd = delta.cumsum()
    out = {}
    # ---- T1 / T2 on T5A RTH events
    p = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/v3/t5a_preds_NQ.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/events_NQ.parquet'))
    e = p.join(ev[['decision_ts', 'session', 'adr20']].rename(columns={'session': 'evs'}), on='eid')
    e['date'] = pd.to_datetime(e.trade_date).dt.strftime('%Y-%m-%d')
    e = e[(e.evs == 'RTH') & e.date.isin(days)].copy()
    t = pd.DatetimeIndex(e.decision_ts)
    key = t - pd.Timedelta(minutes=1)
    for c in ('z_ACT', 'z_IMB'):
        e[c] = mi[c].reindex(key).values
    c_now = asof(st.close, t); scale = e.adr20.values / c_now
    e['zD15'] = (asof(cd, t) - asof(cd, t - pd.Timedelta(minutes=15)))
    e['R30'] = np.log(c_now / asof(st.close, t - pd.Timedelta(minutes=30))) / scale
    if not dry:
        c60 = asof(st.close, t + pd.Timedelta(minutes=60))
        end_et = (t + pd.Timedelta(minutes=60)).tz_convert(ET)
        e['Y60'] = np.where(end_et.hour * 60 + end_et.minute <= 960, np.log(c60 / c_now) / scale, np.nan)
        e['res'] = e.y - e.pred_model
    topA, botA = tercile_flags(e.z_ACT.values, e.date.values, days)
    out['T1_groups'] = (int(topA.sum()), int(botA.sum()))
    # ---- T3 break moments (every RTH minute in the set)
    mm = m[['ts', 'date', 'bucket', 'z_PULL_ASK_5_2m', 'z_PULL_BID_5_2m']].copy()
    tt = pd.DatetimeIndex(mm.ts) + pd.Timedelta(minutes=1)            # decision just after minute mm.ts completes
    hi_prior = st.high.shift(1).rolling(30, min_periods=30).max(); lo_prior = st.low.shift(1).rolling(30, min_periods=30).min()
    bar_hi = st.high.reindex(pd.DatetimeIndex(mm.ts)).values; bar_lo = st.low.reindex(pd.DatetimeIndex(mm.ts)).values
    mm['up'] = bar_hi >= hi_prior.reindex(pd.DatetimeIndex(mm.ts)).values
    mm['dn'] = bar_lo <= lo_prior.reindex(pd.DatetimeIndex(mm.ts)).values
    mm['d1'] = delta.reindex(pd.DatetimeIndex(mm.ts)).values
    # 1-minute delta z by bucket (prior 20 sessions)
    dz = np.full(len(mm), np.nan)
    for i, day in enumerate(days):
        if i < 20:
            continue
        pr = mm[mm.date.isin(days[i - 20:i])].groupby('bucket').d1.agg(['mean', 'std'])
        ix = np.where(mm.date.values == day)[0]; b = mm.bucket.values[ix]
        dz[ix] = (mm.d1.values[ix] - pr['mean'].reindex(b).values) / pr['std'].reindex(b).values
    mm['zd1'] = dz
    dtop, dbot = tercile_flags(mm.zd1.values, mm.date.values, days)
    up_ev = mm.up.values & dtop; dn_ev = mm.dn.values & dbot
    brk = pd.DataFrame({'t': tt, 'date': mm.date.values, 'dir': np.where(up_ev, 1, np.where(dn_ev, -1, 0)),
                        'hit': np.where(up_ev, mm.z_PULL_ASK_5_2m.values, np.where(dn_ev, mm.z_PULL_BID_5_2m.values, np.nan))})
    brk = brk[brk.dir != 0].sort_values('t')
    keep, last = [], {}
    for r in brk.itertuples():                                       # 15-minute cooldown per direction
        k = (r.date, r.dir)
        if k in last and (r.t - last[k]) < pd.Timedelta(minutes=15):
            continue
        last[k] = r.t; keep.append(r.Index)
    brk = brk.loc[keep]
    hT, hB = tercile_flags(brk.hit.values, brk.date.values, days)
    brk['HOLD'], brk['PULL'] = hT, hB
    out['T3_groups'] = (int(hT.sum()), int(hB.sum()))
    # ---- T4 / T5 level-fade fires
    f = fade_fires()
    f['date'] = f.t.dt.tz_convert(ET).dt.strftime('%Y-%m-%d')
    f = f[f.date.isin(days)].copy()
    kk = pd.DatetimeIndex(f.t) - pd.Timedelta(minutes=1)
    f['def2'] = np.where(f.dir == 1, mi.z_PULL_BID_5_2m.reindex(kk).values, mi.z_PULL_ASK_5_2m.reindex(kk).values)
    f['def5f'] = np.where(f.dir == 1, mi.z_FWD5_BID.reindex(pd.DatetimeIndex(f.t)).values, mi.z_FWD5_ASK.reindex(pd.DatetimeIndex(f.t)).values)
    sT, sB = tercile_flags(f.def2.values, f.date.values, days)
    hT5, hB5 = tercile_flags(f.def5f.values, f.date.values, days)
    out['T4_groups'] = (int(sT.sum()), int(sB.sum())); out['T5_groups'] = (int(hT5.sum()), int(hB5.sum()))
    out['n_fires'] = int(len(f)); out['n_breaks'] = int(len(brk)); out['n_events'] = int(len(e)); out['n_dates'] = len(days)
    if dry:
        return out, None
    res = {}
    v = np.isfinite(e.res.values)
    a, b = e.res.values[topA & v], e.res.values[botA & v]
    o, pp, se = boot_diff(a, e.date.values[topA & v], b, e.date.values[botA & v]); res['T1'] = dict(n=(len(a), len(b)), stat=o, p=pp, se=se, what='T5A residual, churn top minus bottom tercile')
    d = e[np.isfinite(e.z_IMB) & np.isfinite(e.zD15) & np.isfinite(e.R30) & np.isfinite(e.Y60)]
    X = np.column_stack([np.ones(len(d)), d.z_IMB, d.zD15 / d.zD15.std(), d.R30]); bb = np.linalg.lstsq(X, d.Y60.values, rcond=None)[0]
    ud = np.array(sorted(d.date.unique())); pos = {x: i for i, x in enumerate(ud)}; di = np.array([pos[x] for x in d.date])
    rng = np.random.default_rng(255); bs = []
    for _ in range(3000):
        s0 = rng.integers(0, len(ud) - 4, size=int(np.ceil(len(ud) / 5)))
        sel = np.concatenate([np.arange(s, s + 5) for s in s0])[:len(ud)]
        w = np.sqrt(np.bincount(sel, minlength=len(ud))[di].astype(float))
        bs.append(np.linalg.lstsq(X * w[:, None], d.Y60.values * w, rcond=None)[0][1])
    bs = np.array(bs); res['T2'] = dict(n=int(len(d)), stat=float(bb[1]), p=float(np.mean(np.abs(bs - bs.mean()) >= abs(bb[1]))), se=float(bs.std()), what='coef of bid-ask pull imbalance (z) on next 60 min, two-sided')
    def fwd(tt_, h, start=0):
        c0 = asof(st.close, tt_ + pd.Timedelta(minutes=start)); c1 = asof(st.close, tt_ + pd.Timedelta(minutes=start + h))
        sc = adr.reindex(pd.Index(pd.DatetimeIndex(tt_).tz_convert(ET).strftime('%Y-%m-%d'))).values / c0
        endm = (pd.DatetimeIndex(tt_) + pd.Timedelta(minutes=start + h)).tz_convert(ET)
        return np.where(endm.hour * 60 + endm.minute <= 960, np.log(c1 / c0) / sc, np.nan)
    brk['Y'] = brk.dir.values * fwd(pd.DatetimeIndex(brk.t), 15)
    g1, g2 = brk[brk.HOLD & np.isfinite(brk.Y)], brk[brk.PULL & np.isfinite(brk.Y)]
    o, pp, se = boot_diff(g1.Y.values, g1.date.values, g2.Y.values, g2.date.values); res['T3'] = dict(n=(len(g1), len(g2)), stat=o, p=pp, se=se, what='breakout continuation 15 min: hit side HOLDING minus PULLED')
    f['Y30'] = f.dir.values * fwd(pd.DatetimeIndex(f.t), 30); f['Y5_35'] = f.dir.values * fwd(pd.DatetimeIndex(f.t), 30, start=5)
    g1, g2 = f[sT & np.isfinite(f.Y30)], f[sB & np.isfinite(f.Y30)]
    o, pp, se = boot_diff(g1.Y30.values, g1.date.values, g2.Y30.values, g2.date.values); res['T4'] = dict(n=(len(g1), len(g2)), stat=o, p=pp, se=se, what='level fade 30 min: defending side STACKED minus PULLED (2 min before)')
    g1, g2 = f[hT5 & np.isfinite(f.Y5_35)], f[hB5 & np.isfinite(f.Y5_35)]
    o, pp, se = boot_diff(g1.Y5_35.values, g1.date.values, g2.Y5_35.values, g2.date.values); res['T5'] = dict(n=(len(g1), len(g2)), stat=o, p=pp, se=se, what='level fade +5..+35 min: defending side HELD minus PULLED (first 5 min)')
    return out, res


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); a = ap.parse_args()
    if a.dry:
        print(json.dumps(build(True)[0], indent=1)); return
    lk = dict(family=FAMILY, dataWindow='2026-06-15..2026-12-02 RTH (104 validated pull / stack dates)', kind='EXPLORE', tests=5,
              label='Row 255: pull / stack T1 size, T2 direction, T3 breakout, T4 level hold, T5 exit', script='scripts/pull_stack/pull_stack_tests.py',
              prereg='docs/PULL_STACK_PREREG_20261202.md')
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look failed: ' + r.stderr[-300:])
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    counts, res = build(False)
    ps = {k: v['p'] if all((x >= MIN_N) for x in (v['n'] if isinstance(v['n'], tuple) else (v['n'],))) else 1.0 for k, v in res.items()}
    order = sorted(ps, key=ps.get); run = 0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(order) - i) * ps[k])); res[k]['p_holm'] = run; res[k]['pass_010'] = run <= 0.10
        res[k]['mde_80'] = 2.5 * res[k]['se']
    out = dict(look_id=look, counts=counts, results=res, units='ADR20 log units (0.01 = 1% of a 20-day average daily range)')
    os.makedirs(os.path.join(ROOT, 'scratch/pull_stack'), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, 'scratch/pull_stack/tests_result.json'), 'w'), indent=1, default=float)
    print(json.dumps(out, indent=1, default=float))


if __name__ == '__main__':
    main()
