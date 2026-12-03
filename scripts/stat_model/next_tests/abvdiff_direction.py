"""Row 253 EXPLORE (docs/ABVDIFF_DIRECTION_PREREG_20261202.md): does the SIGN of NASDAQ-100 aggressive volume (ABVDIFF 15-minute change)
point NQ's next 60 minutes, beyond NQ's own 15-minute delta and return? RTH 2026-06-15..2026-11-30. One EXPLORE look, m = 1."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import breadth_t5a_residual as B

ROOT = B.ROOT
START, END = '2026-06-15', '2026-11-30'
FAMILY = 'abvdiff_direction_20261202'
ET = 'America/New_York'


def main():
    lk = dict(family=FAMILY, dataWindow=f'{START}..{END} RTH', kind='EXPLORE', tests=1,
              label='Row 253: ABVDIFF signed 15m change -> NQ next 60 min direction (controls NQ delta_15, NQ ret_15)',
              script='scripts/stat_model/next_tests/abvdiff_direction.py', prereg='docs/ABVDIFF_DIRECTION_PREREG_20261202.md')
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look logging failed: ' + r.stderr[-300:])
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/events_NQ.parquet'))
    ev = ev[(ev.session == 'RTH') & (ev.trade_date >= START) & (ev.trade_date <= END)].sort_values('decision_ts').copy()
    t = pd.DatetimeIndex(ev.decision_ts)
    # ABVDIFF signed 15-minute change (last print strictly before t, same ET day)
    abv = B.load_scid('ABVDIFF-NQ', pd.Timestamp(START, tz='UTC') - pd.Timedelta(days=2))
    a1, a1t = B.asof(abv, t); a0, a0t = B.asof(abv, t - pd.Timedelta(minutes=15))
    etd = t.tz_convert(ET).date
    same = (pd.DatetimeIndex(a1t).tz_localize('UTC').tz_convert(ET).date == etd) & (pd.DatetimeIndex(a0t).tz_localize('UTC').tz_convert(ET).date == etd)
    ev['S_raw'] = np.where(same, a1 - a0, np.nan)
    # NQ bars (stitched front, START-stamped): values known at t = bars starting <= t - 1 min
    st = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/stitched_1m_NQ.parquet'),
                         columns=['close', 'bid_volume', 'ask_volume'])
    st = st[(st.index >= pd.Timestamp(START, tz='UTC') - pd.Timedelta(days=3)) & (st.index <= pd.Timestamp(END, tz='UTC') + pd.Timedelta(days=2))]
    st = st[~st.index.duplicated()].sort_index()
    cd = (st.ask_volume - st.bid_volume).cumsum()
    close = st.close
    c_now, _ = B.asof(close, t)                                   # close of the last bar that STARTED before t (= completed by t)
    c_15, _ = B.asof(close, t - pd.Timedelta(minutes=15))
    d_now, _ = B.asof(cd, t); d_15, _ = B.asof(cd, t - pd.Timedelta(minutes=15))
    scale = ev.adr20.values / c_now
    ev['R15'] = np.log(c_now / c_15) / scale
    ev['D_raw'] = d_now - d_15
    # outcome: close at t -> close 60 / 30 / 120 minutes later, same RTH session only (no crossing 16:00 ET)
    for h in (30, 60, 120):
        c_h, c_ht = B.asof(close, t + pd.Timedelta(minutes=h))
        end_et = (t + pd.Timedelta(minutes=h)).tz_convert(ET)
        ok = (end_et.hour * 60 + end_et.minute <= 960) & (pd.DatetimeIndex(c_ht).tz_localize('UTC').tz_convert(ET).date == etd)
        ev[f'Y{h}'] = np.where(ok, np.log(c_h / c_now) / scale, np.nan)
    # standardise S and D by the SD over the prior 20 sessions' decision times (hr-003)
    days = sorted(ev.trade_date.unique())
    for col in ('S_raw', 'D_raw'):
        z = np.full(len(ev), np.nan); vals = ev[col].values; td = ev.trade_date.values
        for i, day in enumerate(days):
            if i < 20:
                continue
            ref = vals[np.isin(td, days[i - 20:i])]; ref = ref[np.isfinite(ref)]
            if len(ref) < 50:
                continue
            m = td == day
            z[m] = vals[m] / np.std(ref, ddof=1)
        ev[col[0]] = z
    out = dict(look_id=look, window=f'{START}..{END}', family=FAMILY)

    def fit(d, ycol, controls=True, n=3000, seed=253):
        cols = ['S', 'D', 'R15'] if controls else ['S']
        X = np.column_stack([np.ones(len(d))] + [d[c].values for c in cols]); y = d[ycol].values
        b = np.linalg.lstsq(X, y, rcond=None)[0]
        ud = np.array(sorted(d.trade_date.unique())); pos = {x: i for i, x in enumerate(ud)}; di = np.array([pos[x] for x in d.trade_date])
        rng = np.random.default_rng(seed); bs = []
        for _ in range(n):
            s0 = rng.integers(0, len(ud) - 4, size=int(np.ceil(len(ud) / 5)))
            sel = np.concatenate([np.arange(s, s + 5) for s in s0])[:len(ud)]
            w = np.sqrt(np.bincount(sel, minlength=len(ud))[di].astype(float))
            bs.append(np.linalg.lstsq(X * w[:, None], y * w, rcond=None)[0][1])
        bs = np.array(bs)
        p = float(np.mean(np.abs(bs - bs.mean()) >= abs(b[1])))
        return dict(n=int(len(d)), sessions=int(d.trade_date.nunique()), coef_S=float(b[1]), ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                    p_two_sided=p, se=float(bs.std()), coef_D=float(b[2]) if controls else None, coef_R15=float(b[3]) if controls else None)

    base = ev[np.isfinite(ev.S) & np.isfinite(ev.D) & np.isfinite(ev.R15) & np.isfinite(ev.Y60)]
    prim = fit(base, 'Y60')
    prim['mde_80pct'] = float(2.8 * prim['se'])
    prim['pass'] = bool(prim['p_two_sided'] < 0.05)
    out['primary_Y60_with_controls'] = prim
    out['units'] = 'coef = outcome (ADR20 log units) per 1 SD of the predictor; 0.01 = 1% of a 20-day average daily range'
    desc = {}
    for h in (30, 120):
        dd = ev[np.isfinite(ev.S) & np.isfinite(ev.D) & np.isfinite(ev.R15) & np.isfinite(ev[f'Y{h}'])]
        desc[f'Y{h}_with_controls'] = fit(dd, f'Y{h}', n=1000)
    desc['Y60_no_controls'] = fit(base, 'Y60', controls=False, n=1000)
    half = base.trade_date < sorted(base.trade_date.unique())[base.trade_date.nunique() // 2]
    desc['Y60_first_half'] = fit(base[half], 'Y60', n=1000)
    desc['Y60_second_half'] = fit(base[~half], 'Y60', n=1000)
    q = base.S.rank(pct=True)
    desc['Y60_mean_by_S_tercile'] = {k: float(base.Y60[m].mean()) for k, m in (('sellers', q <= 1/3), ('mid', (q > 1/3) & (q < 2/3)), ('buyers', q >= 2/3))}
    desc['corr_S_D'] = float(base.S.corr(base.D)); desc['corr_S_R15'] = float(base.S.corr(base.R15))
    out['descriptive'] = desc
    os.makedirs(os.path.join(ROOT, 'scratch/stat_model/next_tests'), exist_ok=True)
    with open(os.path.join(ROOT, 'scratch/stat_model/next_tests/abvdiff_direction.json'), 'w') as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
