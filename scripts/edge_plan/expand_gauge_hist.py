"""Register row 386, step 0 (plan docs/EXPAND_RETEST_PREREG_20261207.md): the phone's EXPAND gauge rebuilt on NQ history with the LIVE function (hr-022).
No trade result is read here.
  export  stitched NQ minutes -> sessions as the live endpoint sees them (RTH: from the 09:30 bar to 17:59; Globex: from the 18:00 bar to 09:29; a session exists only if its
          boundary bar exists; volume = bid + ask volume) + the time-of-day volume baseline (touchQuality.getVolumeBaseline: mean / sample sd per clock minute over the 90
          calendar days before the bar's own calendar date) -> bars.csv
  (node)  scripts/edge_plan/expand_gauge_worker.mjs: touchQuality.computeVolumeBuildingMeasures at every bar -> composite.csv
  build   compositeStrength, its prior-30-bar mean (live: at least 20 of the 30, bar index >= 30), and CAUSAL cutoffs: the 20/40/60/80th percentiles of compositeStrength and the
          median of the prior mean over the 60 sessions of the same kind before (hr-003). Deviation from live, on purpose: live cutoffs come from fade-touch moments of the recent
          roster (not rebuildable on history); here "against every minute of the last 60 sessions". The phone's cutoffs of 2026-12-07 are stored beside as bucket_phone.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/expand_gauge_hist.py export|build|selftest"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'expand_gauge')
LO, HI = '2016-09-09', '2025-05-16'                                  # the 2016-2025 window only: no 2010-2016 bar, nothing after the held-back line; USE_FROM leaves 90 days of baseline + 60 sessions of cutoffs
USE_FROM = '2017-01-01'
PHONE = dict(p20=-1.0734, p40=-0.3295, p60=0.3911, p80=1.4269, prior_med=-0.4358)   # VOLUME_BUILDING_CALIBRATION row of 2026-12-07 (described only)
BUCKETS = ['VERY_QUIET', 'QUIET', 'NORMAL', 'ELEVATED', 'HIGH']
CUT_SESS, MIN = 60, 60_000_000_000


def baseline(cal, mod, vol):
    """Per bar: mean and sample sd of the volume at the same clock minute over the 90 calendar days before the bar's own calendar date (ts >= date - 90d and ts < date)."""
    d0 = cal.min(); di = ((cal - d0) // np.timedelta64(1, 'D')).astype(int); nd = di.max() + 1
    S, Q, C = (np.zeros((nd + 1, 1440)) for _ in range(3))
    np.add.at(S, (di + 1, mod), vol); np.add.at(Q, (di + 1, mod), vol * vol); np.add.at(C, (di + 1, mod), 1.0)
    S, Q, C = S.cumsum(0), Q.cumsum(0), C.cumsum(0); lo = np.maximum(di - 90, 0)
    s, q, c = S[di, mod] - S[lo, mod], Q[di, mod] - Q[lo, mod], C[di, mod] - C[lo, mod]
    with np.errstate(invalid='ignore', divide='ignore'):
        avg = np.where(c >= 1, s / c, np.nan); var = np.where(c >= 2, (q - c * avg * avg) / (c - 1), np.nan)
    return avg, np.sqrt(np.maximum(var, 0))


def sessions(et_date, mod):
    """Session id per bar as the live endpoint builds it, or -1. RTH: calendar date, mod 570..1079, needs the 570 bar. Globex: the 18:00 bar's date through mod < 570 next day."""
    rth = (mod >= 570) & (mod < 1080); gdate = np.where(mod >= 1080, et_date, et_date - np.timedelta64(1, 'D')); glx = (mod >= 1080) | (mod < 570)
    key = np.where(rth, et_date, gdate).astype('datetime64[D]').astype(np.int64) * 2 + np.where(rth, 0, 1)
    bound = np.where(rth, 570, 1080); has = pd.Series(mod == bound).groupby(key).transform('any').to_numpy()
    first = pd.Series(mod).groupby(key).transform('first').to_numpy() == bound          # the boundary bar is the session's first bar
    return np.where((rth | glx) & has & first, key, -1)


def export():
    d = pd.read_parquet(os.path.join(ROOT, 'scratch', 'quant', 'roll', 'stitched_1m_NQ.parquet'), columns=['bid_volume', 'ask_volume', 'trade_date'],
                        filters=[('trade_date', '>=', pd.Timestamp(LO)), ('trade_date', '<=', pd.Timestamp(HI))])
    t = pd.DatetimeIndex(d.index); t = (t.tz_localize('UTC') if t.tz is None else t.tz_convert('UTC')).as_unit('ns'); assert t.is_monotonic_increasing and t.is_unique
    et = t.tz_convert('America/New_York'); mod = (et.hour * 60 + et.minute).to_numpy(); cal = et.tz_localize(None).normalize().to_numpy().astype('datetime64[D]')
    vol = d.bid_volume.fillna(0).to_numpy(float) + d.ask_volume.fillna(0).to_numpy(float); avg, sd = baseline(cal, mod, vol); sid = sessions(cal, mod); k = sid >= 0
    F = pd.DataFrame({'sid': sid[k], 'ns': t.asi8[k], 'mod': mod[k], 'vol': vol[k], 'avg': avg[k], 'sd': sd[k]})
    F.to_csv(os.path.join(OUT, 'bars.csv'), index=False, float_format='%.6f'); print('bars', len(F), 'sessions', F.sid.nunique(), 'of', len(d), 'minutes')


def cutoffs(F):
    """Causal: for each session, quantiles over the CUT_SESS sessions of the same kind before it."""
    out = []
    for kind, G in F.groupby(F.sid % 2):
        ids = np.sort(G.sid.unique()); pos = {s: i for i, s in enumerate(ids)}; cs = [g.cs.dropna().to_numpy() for _, g in G.groupby('sid', sort=True)]; pr = [g.prior.dropna().to_numpy() for _, g in G.groupby('sid', sort=True)]
        for i, s in enumerate(ids):
            if i < CUT_SESS:
                continue
            a = np.concatenate(cs[i - CUT_SESS:i]); b = np.concatenate(pr[i - CUT_SESS:i])
            if len(a) >= 1000 and len(b) >= 1000:
                out.append((s, *np.quantile(a, [0.2, 0.4, 0.6, 0.8]), float(np.median(b))))
    return pd.DataFrame(out, columns=['sid', 'p20', 'p40', 'p60', 'p80', 'prior_med'])


def label(cs, p20, p40, p60, p80):
    b = np.select([cs < p20, cs < p40, cs < p60, cs < p80], [0, 1, 2, 3], 4).astype(float); b[~np.isfinite(cs) | ~np.isfinite(p20)] = np.nan
    return b


def prior_mean(F):
    """Live: mean of compositeStrength over the 30 bars before (same session), at least 20 present, bar index >= 30."""
    g = F.groupby('sid').cs; m = g.transform(lambda x: x.shift(1).rolling(30, min_periods=20).mean()); idx = F.groupby('sid').cumcount()
    return m.where((idx >= 30) & F.cs.notna())


def build():
    F = pd.read_csv(os.path.join(OUT, 'composite.csv')); F['prior'] = prior_mean(F); C = cutoffs(F); F = F.merge(C, on='sid', how='left')
    F['bucket'] = label(F.cs.to_numpy(), F.p20.to_numpy(), F.p40.to_numpy(), F.p60.to_numpy(), F.p80.to_numpy())
    F['active'] = np.where(F.prior.notna() & F.prior_med.notna(), (F.prior >= F.prior_med).astype(float), np.nan)
    F['bucket_phone'] = label(F.cs.to_numpy(), *(np.full(len(F), PHONE[k]) for k in ('p20', 'p40', 'p60', 'p80'))); F['active_phone'] = np.where(F.prior.notna(), (F.prior >= PHONE['prior_med']).astype(float), np.nan)
    F[['sid', 'ns', 'cs', 'prior', 'bucket', 'active', 'bucket_phone', 'active_phone']].to_parquet(os.path.join(OUT, 'expand_NQ.parquet'))
    ok = F.bucket.notna(); print('bars', len(F), 'with a reading', int(F.cs.notna().sum()), 'with a causal bucket', int(ok.sum()))
    print('bucket shares (causal)', (F.bucket[ok].value_counts(normalize=True).sort_index().round(3)).to_dict(), '| phone cutoffs', (F.bucket_phone.dropna().value_counts(normalize=True).sort_index().round(3)).to_dict())
    print('active share (causal)', round(float(F.active.mean()), 3), '| HIGH on active base share of labelled bars', round(float(((F.bucket == 4) & (F.active == 1)).sum() / ok.sum()), 3))


def selftest():
    ok = []
    cal = np.repeat(np.arange('2020-01-01', '2020-04-20', dtype='datetime64[D]'), 2); mod = np.tile([600, 601], len(cal) // 2); vol = np.arange(len(cal), dtype=float)
    avg, sd = baseline(cal, mod, vol); i = len(cal) - 2; prev = vol[:i][(mod[:i] == 600) & (cal[:i] >= cal[i] - np.timedelta64(90, 'D'))]
    ok.append(('baseline = mean / sample sd of the 90 calendar days before, own day excluded', bool(np.isclose(avg[i], prev.mean()) and np.isclose(sd[i], prev.std(ddof=1)) and len(prev) == 90)))
    d = np.array(['2020-01-06'] * 3 + ['2020-01-07'] * 2, dtype='datetime64[D]'); m = np.array([570, 571, 1080, 100, 570]); s = sessions(d, m)
    ok.append(('18:00 bar and the next morning share one Globex session; RTH separate', bool(s[2] == s[3] and s[0] == s[1] and s[0] != s[2] and s[4] != s[0])))
    s2 = sessions(np.array(['2020-01-06'] * 2, dtype='datetime64[D]'), np.array([571, 572])); ok.append(('no boundary bar, no session', bool((s2 == -1).all())))
    F = pd.DataFrame({'sid': 0, 'cs': np.arange(40.0)}); p = prior_mean(F); ok.append(('prior mean uses the 30 bars before, from bar 30', bool(np.isnan(p[29]) and p[30] == np.arange(30).mean() and p[39] == np.arange(9, 39).mean())))
    ok.append(('bucket edges as live (below P20 very quiet, at or above P80 high)', list(label(np.array([-2., 0., 0.5, 1.4, 1.5, np.nan]), *(np.full(6, v) for v in (-1., 0., 1., 1.5)))[:5]) == [0, 2, 2, 3, 4]))
    for n, g in ok:
        print('PASS' if g else 'FAIL', n)
    sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    {'export': export, 'build': build, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
