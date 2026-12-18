"""A12 (docs/NQ_FLUSH_WALL_EXPLORE_20261216.md): a NEXT-MINUTES move forecast and stops / targets sized by it, for the A11 bow-away trades at flash lines.
F_h (h = 5, 15 min) = exp(a + b1 log(same-clock 20-session median of the h-min high-low) + b2 log(last 15 complete minutes' range / its same-clock 20-session median)),
fitted on explore minutes only (<= EXPLORE_END). Causal at the entry: bars complete before the entry minute (bars stamped at start) and prior sessions.
Brackets (entry = the A11 entry, next second's ask / bid +- 1 tick): F-scalp 1.0 x F5 / 1.0 x F5, 15 min; F-structure stop 0.5 x F5 through the line, target 2 x risk, 30 min;
F-runner stop 0.5 x F15 through the line, target 1.0 x F15, 60 min.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/flash_lines_brackets.py ROOT"""
import glob
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402
import flash_lines as FL  # noqa: E402
from book_signatures import EXPLORE_END  # noqa: E402


def bar_features(root):
    b = pd.read_parquet(os.path.join(M.ROOT, 'scratch', 'stat_model', f'stitched_1m_{root}.parquet'), columns=['high', 'low', 'trade_date'])
    b = b[b.index >= pd.Timestamp('2026-03-01', tz='UTC')].copy()
    et = b.index.tz_convert('America/New_York'); b['clock'] = et.hour * 60 + et.minute; b['td'] = pd.to_datetime(b.trade_date)
    for h in (5, 15):   # realized forward range of bars m .. m+h-1 (the target of the fit; future at m)
        b[f'fwd{h}'] = b.high[::-1].rolling(h, min_periods=h).max()[::-1] - b.low[::-1].rolling(h, min_periods=h).min()[::-1]
    b['past15'] = (b.high.rolling(15, min_periods=12).max() - b.low.rolling(15, min_periods=12).min()).shift(1)   # bars m-15 .. m-1, all complete at m
    for c in ('fwd5', 'fwd15', 'past15'):
        pv = b.pivot_table(index='td', columns='clock', values=c, aggfunc='last').sort_index()
        b = b.join(pv.rolling(20, min_periods=10).median().shift(1).stack().rename(c + '_ref'), on=['td', 'clock'])
    b['ratio'] = b.past15 / b.past15_ref
    return b


def fit(b):
    out = {}
    X0 = b[(b.td <= pd.Timestamp(EXPLORE_END)) & (b.td >= pd.Timestamp('2026-07-10'))]
    for h in (5, 15):
        Z = X0[[f'fwd{h}', f'fwd{h}_ref', 'ratio']].replace([np.inf, -np.inf], np.nan).dropna(); Z = Z[(Z > 0).all(axis=1)]
        y = np.log(Z[f'fwd{h}']); A = np.c_[np.ones(len(Z)), np.log(Z[f'fwd{h}_ref']), np.log(Z.ratio)]
        coef, *_ = np.linalg.lstsq(A, y, rcond=None); r2 = 1 - ((y - A @ coef) ** 2).sum() / ((y - y.mean()) ** 2).sum()
        c0, *_ = np.linalg.lstsq(A[:, :2], y, rcond=None); r20 = 1 - ((y - A[:, :2] @ c0) ** 2).sum() / ((y - y.mean()) ** 2).sum()
        fc = np.exp(A @ coef); cover = float((Z[f'fwd{h}'] <= fc).mean())
        out[h] = coef
        print(f'  F{h}: a {coef[0]:+.3f}  b1 (clock) {coef[1]:.3f}  b2 (last 15 min vs normal) {coef[2]:.3f}  R2 {r2:.3f} (clock only {r20:.3f})  n {len(Z)}  '
              f'realized <= forecast {100 * cover:.0f}%  median forecast {np.median(fc):.1f} pts')
    return out


def forecast_bars(root):
    """Stitched minutes with the A12 F5 / F15 forecast columns (coefficients fitted on explore minutes only)."""
    b = bar_features(root); print(f'{root} next-minutes forecast, fitted on explore minutes 2026-07-10 .. {EXPLORE_END}:'); co = fit(b)
    for h in (5, 15):
        a = co[h]; b[f'F{h}'] = np.exp(a[0] + a[1] * np.log(b[f'fwd{h}_ref']) + a[2] * np.log(b.ratio))
    return b


def brackets_day(E, S, b):
    """A12 brackets for one day's stored retests (E = the day's flash_lines parquet, S = its per-second array) -> bow-away entries with F5 / F15 / fs / fst / fr / rng5."""
    tick = float(E.tick.iloc[0]); E = E[E.entry_i >= 0].copy()
    if E.empty: return E
    sec = S[:, 0]; bb0 = S[:, 1].astype(float); ba0 = S[:, 2].astype(float); bb_lo = S[:, 3].astype(float); ba_hi = S[:, 4].astype(float); mid = (bb0 + ba0) / 2
    es = sec[E.entry_i.values]; key = pd.DatetimeIndex(M.EPOCH + pd.to_timedelta((es // 60) * 60, unit='s')).as_unit(b.index.unit)   # Sierra epoch seconds
    fc = b[['F5', 'F15']].reindex(key); E['F5'] = fc.F5.values; E['F15'] = fc.F15.values
    r = {k: [] for k in ('fs', 'fst', 'fr', 'rng5')}
    for x in E.itertuples():
        j = int(x.entry_i); f5, f15 = x.F5 / tick, x.F15 / tick
        k5 = np.searchsorted(sec, sec[j] + 300, 'right'); r['rng5'].append((ba_hi[j + 1:k5].max() - bb_lo[j + 1:k5].min()) * tick if k5 > j + 1 else np.nan)
        if not np.isfinite(f5) or not np.isfinite(f15) or f5 <= 0:
            for k in ('fs', 'fst', 'fr'): r[k].append(np.nan)
            continue
        p = float(x.p); sg = int(x.sg)
        r['fs'].append(FL._bracket(j, sg, f5, f5, bb0, ba0, bb_lo, ba_hi, mid, sec, 1.0, 900)[0] * tick)
        r['fst'].append(FL._bracket(j, sg, 0.0, -(p - sg * 0.5 * f5), bb0, ba0, bb_lo, ba_hi, mid, sec, 1.0, 1800)[0] * tick)
        r['fr'].append(FL._bracket(j, sg, f15, -(p - sg * 0.5 * f15), bb0, ba0, bb_lo, ba_hi, mid, sec, 1.0, 3600)[0] * tick)
    for k, v in r.items(): E[k] = v
    return E


def run(root):
    b = forecast_bars(root); ds = set(FL.explore_days(root)); rows = []
    for f in sorted(glob.glob(os.path.join(FL.OUT, root, '*.S.npy'))):
        d = os.path.basename(f)[:10]
        if d not in ds: continue
        E = brackets_day(pd.read_parquet(f.replace('.S.npy', '.parquet')), np.load(f), b)
        if not E.empty: rows.append(E)
    T = pd.concat(rows, ignore_index=True); P = FL.PAR[root]
    for k in ('fs', 'fst', 'fr'): T['usd_' + k] = T[k] * P['usd'] - P['cost']
    T['line'] = (T.nfl >= 3) & (T.standout >= 2.5); T['bg'] = T.standout < 1.0; T['abin'] = pd.cut(T.appr, [0, 1, 4, 1e9], labels=['1', '2-4', '5+'])
    ok = T.F5.notna() & T.rng5.notna()
    print(f'  does F5 size the move after the entry? corr(log F5, log realized 5-min range after entry) {np.corrcoef(np.log(T.F5[ok]), np.log(T.rng5[ok].clip(lower=tick)))[0, 1]:.2f}'
          f'  median realized / F5 {np.median(T.rng5[ok] / T.F5[ok]):.2f}  (n {ok.sum()})')
    T.to_parquet(os.path.join(FL.OUT, f'{root}_brackets_explore.parquet'))
    unit = FL.UNIT[root]
    print(f'-- {root} line vs background, bow-away entries; $ {unit} after cost; day-level difference')
    for ab in ('2-4', '1', '5+'):
        L, B = T[T.line & (T.abin == ab)], T[T.bg & (T.abin == ab)]
        print(f' approach {ab}:  F5 median {L.F5.median():.1f} pts (line)')
        for c, nm in (('usd_scalp', 'fixed 10/10'), ('usd_fs', 'F-scalp'), ('usd_fst', 'F-structure'), ('usd_fr', 'F-runner')):
            print(FL._vs2(nm, L, B, c) + f'  win line {100 * (L[c] > 0).mean():4.1f}% bg {100 * (B[c] > 0).mean():4.1f}%')
    L, B = T[T.line & (T.abin == '2-4') & (T.standout >= 10)], T[T.bg & (T.abin == '2-4')]
    print(f' DIG approach 2-4, brightest lines (standout >= 10, {len(L) / max(1, T.date.nunique()):.1f} a day):')
    for c, nm in (('e_dir300', 'dir300'), ('usd_scalp', 'fixed 10/10'), ('usd_fs', 'F-scalp'), ('usd_fst', 'F-structure'), ('usd_fr', 'F-runner')):
        print(FL._vs2(nm, L, B, c) + f'  win line {100 * (L[c] > 0).mean():4.1f}%')
    for sess in ('close', 'rth', 'globex'):
        L, B = T[T.line & (T.abin == '2-4') & (T.sess == sess)], T[T.bg & (T.abin == '2-4') & (T.sess == sess)]
        print(f' approach 2-4, {sess}:'); [print(FL._vs2(nm, L, B, c)) for c, nm in (('usd_fs', 'F-scalp'), ('usd_fst', 'F-structure'), ('usd_fr', 'F-runner'))]
    return T


if __name__ == '__main__':
    run(sys.argv[1] if len(sys.argv) > 1 else 'NQ')
