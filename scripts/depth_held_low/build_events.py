"""Depth-held-low events (docs/DEPTH_HELD_LOW_UPDAY_DESIGN_20261130.md section 3). OUTCOME-BLIND: nothing after the
decision time T is read (no price, no label); prints counts only.

Swings: features_dir.Zigzag (the direction models' C10 swings, hr-022), walked once over ALL minute bars (Globex + RTH,
cv-098), reset on a contract change, thresholds r x U with U = close x sigma x sqrt(60) per bar (sigma_live, msm EWMA).
Long side: when the zigzag is falling after a confirmed high H1 that followed a confirmed low L1, the APPROACH starts at
the first 1-minute close <= L1 + 0.5 (H1 - L1). It ends in BREAK (a close <= L1) or HOLD (the zigzag confirms a new low
L2 > L1; T = that bar's close). Short side mirrored. An approach whose trigger bar starts before 09:35 ET is skipped (never re-dated); HOLD / BREAK after 15:30 or at
the session end -> LATE / OPEN (kept, flagged).
Depth (RTH per-second book summary, depth_persec_20261021.mjs): the approach's extreme second = the lowest best bid
(long) / highest best ask (short) in [trigger bar start, T); G = log(mean b40 over the 60 s ending at that second / mean
b40 over the 300 s before the trigger bar) (ask side a40 for shorts); G10 the same with b10 / a10; dshare = change of the bid (ask) share
b40 / (b40 + a40) between the same two windows.
Usage: scratch/.venv/bin/python scripts/depth_held_low/build_events.py [--from 2026-06-15] [--to 2026-11-27]
       -> scratch/depth_held_low/events.parquet"""
import argparse
import glob
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'ml_meta_labeling'))
import store  # noqa: E402
from features_dir import Zigzag  # noqa: E402

TSV_DIR = os.path.join(ROOT, 'scratch', 'depth_persec_20261021')
OUT = os.path.join(ROOT, 'scratch', 'depth_held_low')
R_LIST = (0.5, 1.5)
SOD_OFFSET = 21600                  # ET second of day -> msm sec (09:30 = 34200 -> 55800 = store.RTH_OPEN_S)
A_FROM = store.RTH_OPEN_S + 300     # the approach's trigger BAR must start 09:35 or later (300 s depth baseline inside RTH);
                                    # an approach whose trigger bar starts earlier is skipped, never re-dated
T_LAST = store.RTH_OPEN_S + 6 * 3600   # 15:30: later decisions are LATE (too little day left)
RTH_END = store.RTH_CLOSE_S


def short_code(s):
    return s[:3] + s[-1] if isinstance(s, str) else s     # NQZ6 / NQZ26 -> NQZ6


def depth_files():
    out = {}
    for f in glob.glob(os.path.join(TSV_DIR, '*.tsv')):
        d, code = os.path.basename(f).split('.')[:2]
        out.setdefault(d, {})[short_code(code)] = f
    return out


def load_depth(path):
    x = pd.read_csv(path, sep='\t', header=None, names=['sod', 'bb', 'ba', 'bsz', 'asz', 'b10', 'a10', 'b40', 'a40'])
    x = x.apply(pd.to_numeric, errors='coerce').dropna()
    x['sec'] = x.sod.astype(np.int64) + SOD_OFFSET
    return x.drop_duplicates('sec', keep='last').set_index('sec').sort_index()


def depth_measures(dp, side, a_close, t_close):
    """dp indexed by msm sec. Window [a_close, t_close) for the extreme; baseline = the 300 s before a_close."""
    a0 = a_close - 60                  # the trigger bar's START: its own low / high belongs to the approach
    w = dp.loc[a0:t_close - 1]
    base = dp.loc[a0 - 300:a0 - 1]
    if len(w) < 30 or len(base) < 200:
        return dict(G=np.nan, G10=np.nan, dshare=np.nan, ext_sec=np.nan, cover=len(w))
    ext = int(w.bb.idxmin()) if side == 1 else int(w.ba.idxmax())
    near = dp.loc[ext - 59:ext]
    own, own10, opp = ('b40', 'b10', 'a40') if side == 1 else ('a40', 'a10', 'b40')
    lg = lambda a, b: float(np.log(a / b)) if a > 0 and b > 0 else np.nan
    sh = lambda f: float((f[own] / (f[own] + f[opp])).mean())
    return dict(G=lg(near[own].mean(), base[own].mean()), G10=lg(near[own10].mean(), base[own10].mean()),
                dshare=sh(near) - sh(base), ext_sec=ext, cover=len(w))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='d0', default='2026-06-15')
    ap.add_argument('--to', dest='d1', default='2026-11-27')
    a = ap.parse_args()
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'h', 'l', 'c', 'code'])
    mn = mn[(mn.date >= '2026-04-01') & (mn.date <= a.d1)].sort_values(['date', 'sec'], kind='mergesort').reset_index(drop=True)
    opens = {d: store.session_open_utc_us(d) // 1_000_000 for d in mn.date.unique()}
    mn['t_start'] = mn.date.map(opens).astype(np.int64) + mn.sec.astype(np.int64)
    mn = mn.sort_values('t_start', kind='mergesort').reset_index(drop=True)
    sg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_live.parquet'), columns=['date', 'sec', 'sigma'])
    sig = mn[['date', 'sec']].merge(sg, on=['date', 'sec'], how='left')['sigma'].to_numpy(float)
    dates, secs, cl, codes = mn.date.to_numpy(object), mn.sec.to_numpy(np.int64), mn.c.to_numpy(float), mn.code.to_numpy(object)
    t_start = mn.t_start.to_numpy(np.int64)
    hi_, lo_ = mn.h.to_numpy(float), mn.l.to_numpy(float)
    tix = {int(t): k for k, t in enumerate(t_start)}
    first_ix = {}

    zz = {r: Zigzag(r) for r in R_LIST}
    st = {(r, s): None for r in R_LIST for s in (1, -1)}      # open approach per (r, side)
    rows = []
    last_code, last_u = None, np.nan
    for i in range(len(cl)):
        if codes[i] != last_code:
            for z in zz.values():
                z.reset()
            for k in st:
                st[k] = None
            last_code = codes[i]
        u = sig[i] * math.sqrt(60.0) * cl[i] if sig[i] == sig[i] else last_u
        last_u = u
        if u != u:
            continue
        d, sec_close, c = dates[i], int(secs[i]) + 60, cl[i]
        first_ix.setdefault(d, i)
        for r, z in zz.items():
            n_conf_before = len(z.conf)
            sl_before, sh_before = z.sl, z.sh
            z.update(c, r * u, int(t_start[i]))
            new_low = z.sl is not sl_before and z.sl is not None and len(z.conf) > n_conf_before
            new_high = z.sh is not sh_before and z.sh is not None and len(z.conf) > n_conf_before
            for side in (1, -1):
                ap_ = st[(r, side)]
                if ap_ is not None:                         # resolve an open approach
                    done = None
                    if ap_['date'] != d or sec_close > RTH_END:
                        done = 'OPEN'
                    elif (side == 1 and c <= ap_['L1']) or (side == -1 and c >= ap_['H1']):
                        done = 'BREAK'
                    elif side == 1 and new_low and z.sl[0] > ap_['L1']:
                        done = 'HOLD'
                    elif side == -1 and new_high and z.sh[0] < ap_['H1']:
                        done = 'HOLD'
                    if done:
                        rec = dict(ap_, outcome=done if not (done == 'HOLD' and sec_close > T_LAST) else 'LATE',
                                   T=sec_close if done != 'OPEN' else np.nan,
                                   px_T=c if done in ('HOLD', 'BREAK') else np.nan, u_T=u if done != 'OPEN' else np.nan,
                                   swing2=(z.sl[0] if side == 1 else z.sh[0]) if done == 'HOLD' else np.nan)
                        if done != 'OPEN':   # wick test (user's words: not AS LOW as the last low): bars trigger..T, all closed by T
                            seg = slice(ap_['a_ix'], i + 1)
                            ref_w = lo_[ap_['ref_ix']] if side == 1 else hi_[ap_['ref_ix']]
                            app_w = lo_[seg].min() if side == 1 else hi_[seg].max()
                            rec.update(ref_wick=ref_w, app_wick=app_w, strict_hold=bool(done in ('HOLD', 'LATE') and side * (app_w - ref_w) > 0))
                        rows.append(rec)
                        st[(r, side)] = None
                # start a new approach (only when none is open for this side)
                if st[(r, side)] is None and z.sl and z.sh and secs[i] >= store.RTH_OPEN_S and sec_close <= T_LAST:
                    if side == 1 and z.dir == -1 and z.sh[1] > z.sl[1]:
                        L1, H1 = z.sl[0], z.sh[0]
                        if c <= L1 + 0.5 * (H1 - L1) and c > L1 and z.sl[1] != (st.get(('used', r, 1)) or None):
                            if secs[i] >= A_FROM:
                                st[(r, side)] = dict(date=d, r=r, side=1, A=sec_close, L1=L1, H1=H1, leg_u=(H1 - L1) / u, code=codes[i], ref_ix=tix[int(z.sl[1])], a_ix=i)
                            st[('used', r, 1)] = z.sl[1]
                    if side == -1 and z.dir == 1 and z.sl[1] > z.sh[1]:
                        L1, H1 = z.sl[0], z.sh[0]
                        if c >= H1 - 0.5 * (H1 - L1) and c < H1 and z.sh[1] != (st.get(('used', r, -1)) or None):
                            if secs[i] >= A_FROM:
                                st[(r, side)] = dict(date=d, r=r, side=-1, A=sec_close, L1=L1, H1=H1, leg_u=(H1 - L1) / u, code=codes[i], ref_ix=tix[int(z.sh[1])], a_ix=i)
                            st[('used', r, -1)] = z.sh[1]
    ev = pd.DataFrame(rows)
    ev = ev[(ev.date >= a.d0) & (ev.date <= a.d1)].reset_index(drop=True)
    files = depth_files()
    meas = []
    cache = {}
    for j, e in ev.iterrows():
        f = files.get(e.date, {}).get(short_code(e.code))
        m = dict(G=np.nan, G10=np.nan, dshare=np.nan, ext_sec=np.nan, cover=0, depth_file=bool(f))
        if f and e.outcome in ('HOLD', 'BREAK', 'LATE'):
            if f not in cache:
                cache.clear()
                cache[f] = load_depth(f)
            m.update(depth_measures(cache[f], e.side, int(e.A), int(e['T'])))
        meas.append(m)
    ev = pd.concat([ev, pd.DataFrame(meas)], axis=1)
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, 'events.parquet')
    store.atomic_write(p, lambda t: ev.to_parquet(t, index=False))
    ev['era'] = np.where(ev.date <= '2026-11-17', 'explore', 'forward')
    print(len(ev), 'approaches ->', p)
    print(ev.groupby(['era', 'r', 'side', 'outcome']).size().unstack('outcome').fillna(0).astype(int).to_string())
    ok = ev[ev.G.notna()]
    print('with depth measure:', ok.groupby(['era', 'r']).size().to_dict(), '| sessions:', ok.groupby('era').date.nunique().to_dict())
    print('strict (wick) holds among HOLD:', ev[ev.outcome == 'HOLD'].groupby(['era', 'r']).strict_hold.agg(['sum', 'size']).to_dict('index'))
    print('G quantiles (r 0.5 HOLD):', ok[(ok.r == 0.5) & (ok.outcome == 'HOLD')].G.quantile([.1, .33, .5, .67, .9]).round(3).to_dict())


if __name__ == '__main__':
    main()
