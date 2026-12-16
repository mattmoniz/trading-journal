"""Shared pieces for 'the last N minutes before a written clock' tests (rows 537, 538): load stitched 1-minute bars, price table around a clock in
the clock's own time zone, the counted statistic, the step profile, and the three context splits (standing rule 2026-12-14).
Prices: gold_clock_times.price_at (close of the newest bar that STARTED at or before T-1 minute, at most 5 minutes old). ADR20: gold_clock_times.adr20."""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'gold_crude')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402

price_at, adr20 = G.price_at, G.adr20


def load(root, a, b):
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_{root}.parquet', columns=['high', 'low', 'close', 'volume', 'trade_date'],
                        filters=[('trade_date', '>=', pd.Timestamp(a)), ('trade_date', '<=', pd.Timestamp(b))])
    assert len(d) and pd.Timestamp(d.trade_date.max()) <= pd.Timestamp(b) and d.index.is_monotonic_increasing
    d.index = d.index.as_unit('ns'); return d


def table(d, A, tz, hh, mm, lo, hi, offs, fire_off=-5):
    """One row per trade date in [lo, hi]: prices at clock + k minutes for k in offs, the clock read in `tz` on the trade date's calendar day."""
    days = A.index[(A.index >= pd.Timestamp(lo)) & (A.index <= pd.Timestamp(hi)) & A.notna()]
    base = (pd.DatetimeIndex(days).tz_localize(tz) + pd.Timedelta(hours=hh, minutes=mm)).tz_convert('UTC')
    T = pd.DataFrame(index=days)
    for k in offs: T[k] = price_at(d, base + pd.Timedelta(minutes=k))
    T['adr'] = A.reindex(days).to_numpy(); T['t_fire'] = base + pd.Timedelta(minutes=fire_off)
    return T.dropna(subset=list(offs) + ['adr'])


def stat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    if len(x) < 8: return dict(n=int(len(x)))
    h = QV.hac_mean_test(x)
    return dict(n=int(len(x)), mean=float(x.mean()), t=float(h['t']), p_one=float(QV.stationary_boot_p(x)), ci90=[float(v) for v in QV.block_ci(x)], win=float((x > 0).mean()))


def steps(T, offs):
    return {f'{a}->{b}': round(float(((T[b] - T[a]) / T.adr).mean()), 5) for a, b in zip(offs[:-1], offs[1:])}


def context(d, T, x, iv_sym):
    """stress = prior-close VIX9D/VIX above its trailing-250 median; iv = prior-close iv_sym above its trailing-250 median; rel volume = volume of the 15
    minutes before the fire instant over the previous 20 events' median (context_pass, the row 529 functions)."""
    import context_pass as CP
    days = pd.DatetimeIndex(T.index); st, iv = CP.vix_flags(days, iv_sym)
    rv = CP.sge_rv(d.volume.astype(float), pd.DatetimeIndex(T.t_fire), pd.DatetimeIndex(T.t_fire))
    x = pd.Series(np.asarray(x, float), index=T.index)
    return {k: {nm: dict(n=int((f == v).sum()), mean_x=float(x[f == v].mean()) if (f == v).any() else None) for nm, v in (('high', 1.0), ('low', 0.0))}
            for k, f in (('stress', st), (f'iv_{iv_sym}', iv), ('rel_volume_15min_before', rv))}
