"""EXPLORE (logged): does NASDAQ breadth explain the T5A 2-hour move-size forecast's errors? RTH, 2026-06-15..2026-11-30
(breadth starts 2026-05-18; 05-18..06-14 is inside the sealed year, so excluded). User 2026-12-02 ~22:30: "Does niss and
advance/decline help with our new statistical model?"

Residual r = y - pred_model (walk-forward OOS log move vs the model's log forecast). Features at the decision time, causal (last
breadth print strictly before decision_ts): ABV = |advance-decline change over the prior 15 minutes, same day|, NISS = |NISS level|.
Each is ranked against the prior 20 sessions' decision-time values (rolling, hr-003). Tests (m = 2, Holm 0.10, two-sided, 5-day
block bootstrap): mean residual in the top tercile minus the bottom tercile. Descriptive: Spearman(feature rank, residual).
"""
import json
import os
import struct
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
DATA = '/mnt/c/SierraChart-DTC/Data'
START, END = '2026-06-15', '2026-11-30'
FAMILY = 'breadth_t5a_residual_explore_20261202'
REC = np.dtype([('dt', '<i8'), ('o', '<f4'), ('h', '<f4'), ('l', '<f4'), ('c', '<f4'), ('n', '<u4'), ('v', '<u4'), ('bv', '<u4'), ('av', '<u4')])
EPOCH = pd.Timestamp('1899-12-30', tz='UTC')


def load_scid(name, start_utc):
    p = os.path.join(DATA, f'{name}.scid')
    hdr = struct.unpack('<I', open(p, 'rb').read(8)[4:8])[0]
    mm = np.memmap(p, dtype=REC, mode='r', offset=hdr)
    us0 = int((start_utc - EPOCH) / pd.Timedelta(microseconds=1))
    i0 = int(np.searchsorted(mm['dt'], us0))
    sub = np.array(mm[i0:])
    ts = EPOCH + pd.to_timedelta(sub['dt'], unit='us')
    return pd.Series(sub['c'].astype(float), index=pd.DatetimeIndex(ts)).sort_index()


def asof(series, when):
    """Last value strictly before each `when` (causal)."""
    idx = series.index.searchsorted(when, side='left') - 1
    ok = idx >= 0
    out = np.full(len(when), np.nan)
    out[ok] = series.values[idx[ok]]
    tsv = np.full(len(when), np.datetime64('NaT'), dtype='datetime64[ns]')
    tsv[ok] = series.index.values[idx[ok]]
    return out, tsv


def block_boot_diff(r, top, bot, days, n=3000, block=5, seed=7):
    ud = np.array(sorted(set(days)))
    pos = {d: i for i, d in enumerate(ud)}
    di = np.array([pos[d] for d in days])
    obs = r[top].mean() - r[bot].mean()
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(len(ud) / block))
    stats = []
    for _ in range(n):
        starts = rng.integers(0, len(ud) - block + 1, size=nb)
        sel = np.concatenate([np.arange(s, s + block) for s in starts])[:len(ud)]
        cnt = np.bincount(sel, minlength=len(ud))
        w = cnt[di]
        a, b = (w * top).sum(), (w * bot).sum()
        if a == 0 or b == 0:
            continue
        stats.append((w * top * r).sum() / a - (w * bot * r).sum() / b)
    stats = np.array(stats)
    centred = stats - stats.mean()
    p = float(np.mean(np.abs(centred) >= abs(obs)))
    return float(obs), [float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))], p


def main():
    lk = dict(family=FAMILY, dataWindow=f'{START}..{END} RTH', kind='EXPLORE', tests=2,
              label='Breadth (ABVDIFF / NISS) vs T5A 2h forecast residuals, RTH', script='scripts/stat_model/next_tests/breadth_t5a_residual.py',
              prereg='(explore, docstring)')
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look logging failed: ' + r.stderr[-300:])
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    p = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/v3/t5a_preds_NQ.parquet'))
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/events_NQ.parquet'))
    d = p.join(ev[['decision_ts', 'session']].rename(columns={'session': 'ev_session'}), on='eid')
    d = d[(d.ev_session == 'RTH') & (d.trade_date >= START) & (d.trade_date <= END)].copy()
    d['res'] = d.y - d.pred_model
    t = pd.DatetimeIndex(d.decision_ts)
    abv = load_scid('ABVDIFF-NQ', pd.Timestamp(START, tz='UTC') - pd.Timedelta(days=2))
    niss = load_scid('NISS-NQ', pd.Timestamp(START, tz='UTC') - pd.Timedelta(days=2))
    a_now, a_ts = asof(abv, t)
    a_prev, p_ts = asof(abv, t - pd.Timedelta(minutes=15))
    et_now = pd.DatetimeIndex(a_ts).tz_localize('UTC').tz_convert('America/New_York').date
    et_prev = pd.DatetimeIndex(p_ts).tz_localize('UTC').tz_convert('America/New_York').date
    same = (et_now == et_prev) & (et_now == t.tz_convert('America/New_York').date)
    d['ABV'] = np.where(same, np.abs(a_now - a_prev), np.nan)
    n_now, n_ts = asof(niss, t)
    fresh = (t.values - n_ts) <= np.timedelta64(5, 'm')
    d['NISS'] = np.where(fresh, np.abs(n_now), np.nan)
    d = d.sort_values('decision_ts')
    days = sorted(d.trade_date.unique())
    out = dict(look_id=look, window=f'{START}..{END}', n_points=int(len(d)), sessions=len(days), tests={})
    pv = {}
    for f in ('ABV', 'NISS'):
        # rank vs the prior 20 sessions' values (rolling, causal at the day level)
        rk = np.full(len(d), np.nan)
        vals = d[f].values
        td = d.trade_date.values
        for i, day in enumerate(days):
            if i < 20:
                continue
            ref = vals[np.isin(td, days[i - 20:i])]
            ref = ref[np.isfinite(ref)]
            m = td == day
            if len(ref) < 50:
                continue
            rk[m] = np.searchsorted(np.sort(ref), vals[m]) / len(ref)
        ok = np.isfinite(rk) & np.isfinite(vals)
        top, bot = ok & (rk >= 2 / 3), ok & (rk <= 1 / 3)
        obs, ci, pval = block_boot_diff(d.res.values, top, bot, list(td))
        rho = pd.Series(rk[ok]).corr(pd.Series(d.res.values[ok]), method='spearman')
        mean_by = {k: float(d.res.values[m_].mean()) for k, m_ in (('bottom', bot), ('mid', ok & ~top & ~bot), ('top', top))}
        out['tests'][f] = dict(n_scored=int(ok.sum()), n_top=int(top.sum()), n_bottom=int(bot.sum()), resid_mean_by_tercile=mean_by,
                               top_minus_bottom=obs, ci95=ci, p_two_sided=pval, spearman=float(rho),
                               note='residual in log units: +0.10 = actual move ~10% bigger than forecast')
        pv[f] = pval
    order = sorted(pv, key=pv.get)
    run = 0
    for k, f in enumerate(order):
        run = max(run, min(1.0, (2 - k) * pv[f]))
        out['tests'][f]['p_holm'] = run
        out['tests'][f]['holm_pass_0.10'] = run <= 0.10
    os.makedirs(os.path.join(ROOT, 'scratch/stat_model/next_tests'), exist_ok=True)
    with open(os.path.join(ROOT, 'scratch/stat_model/next_tests/breadth_t5a_residual.json'), 'w') as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
