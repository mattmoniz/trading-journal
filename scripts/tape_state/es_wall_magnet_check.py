"""Frozen sealed held-back check for ES RTH Wall-Magnet -> NQ (and ES).
Prereg: docs/ES_WALL_MAGNET_NQ_PREREG_20261216.md.
Stages:
  rehearse           Reproduce explore (09-14..10-30) numbers exactly before any held-back read.
  build-heldback     Replay 30 held-back days (2026-11-02..12-11) ES flashes + NQ 1-s quotes into
                     scratch/tape_state/depth_walls_v2/heldback/ (counts/files only, NO outcomes printed).
  check              Run the ONE sealed evaluation on 2026-11-02..12-11 (requires --look-id from spendSealedLook).
"""
import glob
import os
import struct
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd
from numba import njit
from scipy import stats

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402
import flash_lines as FL  # noqa: E402
import depth_walls_v2 as V2  # noqa: E402
from book_signatures import SIZE, STEP, _best_bid, _best_ask, EXPLORE_END  # noqa: E402

HB_OUT = os.path.join(V2.OUT, 'heldback')
HB_START, HB_END = '2026-11-02', '2026-12-11'
CTRL_AGG_THR = 436.0   # frozen 25th percentile of explore WALL abs_z>=2.0 agg_hit_z


@njit(cache=True)
def _replay_s1_only(t, cmd, fl, tk, q, B, A, TB, TA, st, s1):
    """Exact same 0.1-s book replay & per-second [sec, bb_open, ba_open, bb_min, ba_max] as FL.record,
    without the 60-tick flash ratio scan (10x faster for NQ outcome quotes)."""
    for i in range(len(t)):
        now = t[i]
        if st[3] == 0: st[3] = (now // STEP + 1) * STEP
        while now >= st[3]:
            ts = st[3]; st[3] += STEP
            if st[0] == 1: continue
            bb = _best_bid(B, int(st[1])); ba = _best_ask(A, int(st[2]))
            if bb <= 0 or ba >= SIZE - 1 or ba <= bb: continue
            st[1] = bb; st[2] = ba; sec = ts // 1_000_000
            if sec != st[6]:
                if st[5] < s1.shape[0]:
                    r = int(st[5]); s1[r, 0] = sec; s1[r, 1] = bb; s1[r, 2] = ba; s1[r, 3] = bb; s1[r, 4] = ba; st[5] += 1
                st[6] = sec
            else:
                r = int(st[5]) - 1
                if r >= 0:
                    if bb < s1[r, 3]: s1[r, 3] = bb
                    if ba > s1[r, 4]: s1[r, 4] = ba
        c = cmd[i]; ix = tk[i]
        if c == 1:
            st[0] = 1; TB[:] = 0; TA[:] = 0
            continue
        if 0 <= ix < SIZE:
            if st[0] == 1:
                if c == 2 or c == 4: TB[ix] = q[i]
                elif c == 3 or c == 5: TA[ix] = q[i]
                elif c == 6: TB[ix] = 0
                elif c == 7: TA[ix] = 0
            else:
                if c == 2 or c == 4: B[ix] = q[i]
                elif c == 3 or c == 5: A[ix] = q[i]
                elif c == 6: B[ix] = 0
                elif c == 7: A[ix] = 0
        if st[0] == 1 and (fl[i] & 1):
            B[:] = TB; A[:] = TA; st[0] = 0


def replay_nq_s1(path):
    with open(path, 'rb') as f: _m, hs, rs, _v = struct.unpack('<4sIII', f.read(16))
    mm = np.memmap(path, dtype=M.REC, mode='r', offset=hs); sc = M.scale_of('NQ', path); tick = M.TICK['NQ']
    px0 = float(np.median(mm['px'][:200_000][mm['px'][:200_000] > 0])) / sc; base = int(round(px0 / tick)) - SIZE // 2
    B = np.zeros(SIZE, np.int64); A = np.zeros(SIZE, np.int64); TB = np.zeros(SIZE, np.int64); TA = np.zeros(SIZE, np.int64)
    st = np.zeros(8, np.int64); s1 = np.zeros((100_000, 5), np.int64)
    for a in range(0, len(mm), 5_000_000):
        ch = mm[a:min(a + 5_000_000, len(mm))]
        tk = (np.rint(ch['px'].astype(np.float64) / sc / tick) - base).astype(np.int64); tk[ch['px'] <= 0] = -1
        _replay_s1_only(np.ascontiguousarray(ch['t']), np.ascontiguousarray(ch['cmd']), np.ascontiguousarray(ch['fl']),
                        tk, np.ascontiguousarray(ch['q']).astype(np.int64), B, A, TB, TA, st, s1)
    S = s1[:int(st[5])].copy(); S[:, 1:] += base
    return S


def heldback_days():
    ds = sorted(os.path.basename(f).split('.')[-2]
                for f in glob.glob('/mnt/c/SierraChart-DTC/Data/MarketDepthData/ESZ26*.depth')
                if HB_START <= os.path.basename(f).split('.')[-2] <= HB_END and os.path.getsize(f) >= 1e8)
    out = []
    for d in ds:
        ep, np_ = M.files_for('ES', d), M.files_for('NQ', d)
        if ep and np_ and os.path.getsize(ep) >= 1e8 and os.path.getsize(np_) >= 2e7:
            out.append(d)
    return out


def _build_one_hb(args):
    d, f5_es = args
    es_ev_p = os.path.join(HB_OUT, 'ES', f'{d}.parquet')
    es_s_p = os.path.join(HB_OUT, 'ES', f'{d}.S.npy')
    nq_s_p = os.path.join(HB_OUT, 'NQ', f'{d}.S.npy')
    if os.path.exists(es_ev_p) and os.path.exists(es_s_p) and os.path.exists(nq_s_p):
        return d, 'cached'
    os.makedirs(os.path.dirname(es_ev_p), exist_ok=True)
    os.makedirs(os.path.dirname(nq_s_p), exist_ok=True)

    # 1. Exact FL.replay on ES depth -> run exact V2.process_day logic
    es_path = M.files_for('ES', d)
    F_es, S_es, _ = FL.replay('ES', es_path)
    np.save(es_s_p, S_es)
    E = V2.process_day(('ES', d, f5_es, (-1, 10**18, F_es, S_es)))
    if isinstance(E, tuple):
        return d, f'ES fail: {E}'
    E.to_parquet(es_ev_p)

    # 2. Exact 0.1-s book replay for NQ 1-s [sec, bb, ba, bb_min, ba_max]
    nq_path = M.files_for('NQ', d)
    S_nq = replay_nq_s1(nq_path)
    np.save(nq_s_p, S_nq)
    return d, f'built (ES events={len(E)}, WALL={(E.wcls=="WALL").sum()}, NQ secs={len(S_nq)})'


def build_heldback():
    f5_es = V2.fit_f5_series('ES')  # fitted strictly on explore <= 2026-10-30!
    ds = heldback_days()
    print(f'Building {len(ds)} held-back days ({ds[0]}..{ds[-1]}) — NO outcomes read...', flush=True)
    with Pool(4) as pool:
        for d, msg in pool.imap_unordered(_build_one_hb, [(d, f5_es) for d in ds]):
            print(f'  {d}: {msg}', flush=True)


def evaluate(es_dir, es_s_dir, nq_s_dir, days_list, label):
    es_fs = [os.path.join(es_dir, f'{d}.parquet') for d in days_list if os.path.exists(os.path.join(es_dir, f'{d}.parquet'))]
    es = pd.concat([pd.read_parquet(f) for f in es_fs], ignore_index=True)
    es = es[(es.setup == 1) & (es.prior_brk == 0) & (es.sess != 'globex') & (es.wcls.isin(['WALL', 'NONE']))].copy()

    # Frozen F5 fitted strictly on explore <= 2026-10-30!
    nq_f5 = V2.fit_f5_series('NQ')
    # Exact contract-matched ESZ26 VWAP + PDH/PDL/PDC/ONH/ONL directly from ESZ26.scid (zero roll/stitch offset!)
    sys.path.insert(0, os.path.join(M.ROOT, 'scripts', 'stat_model'))
    from ingest_scid import open_records
    sc_path = '/mnt/c/SierraChart-DTC/Data/ESZ26.scid'
    rec, _ = open_records(sc_path)
    t_lo = int((pd.Timestamp('2026-09-08', tz='UTC') - M.EPOCH).total_seconds()) * 1_000_000
    t_hi = int((pd.Timestamp('2026-12-15', tz='UTC') - M.EPOCH).total_seconds()) * 1_000_000
    i0, i1 = int(np.searchsorted(rec['dt'], t_lo)), int(np.searchsorted(rec['dt'], t_hi))
    sl = rec[i0:i1]; tr = (sl['o'] == 0.0) & (sl['c'] != 0.0)
    m_sec = (sl['dt'][tr].astype(np.int64) // 60_000_000) * 60
    px_t = sl['c'][tr].astype(np.float64); tv_t = sl['tv'][tr].astype(np.float64)
    tmp_df = pd.DataFrame({'m_sec': m_sec, 'px': px_t, 'pv': px_t * tv_t, 'vol': tv_t})
    es_1m = tmp_df.groupby('m_sec').agg(high=('px', 'max'), low=('px', 'min'), close=('px', 'last'),
                                        pv=('pv', 'sum'), volume=('vol', 'sum')).sort_index()
    et_1m = (M.EPOCH + pd.to_timedelta(es_1m.index, unit='s')).tz_convert('America/New_York')
    es_1m['emin'] = np.asarray(et_1m.hour * 60 + et_1m.minute)
    es_1m['td'] = np.asarray((et_1m + pd.Timedelta(hours=6)).strftime('%Y-%m-%d'))
    # Causal session VWAP (from 18:00 ET) and RTH VWAP (from 09:30 ET), shifted 1 bar so strictly complete before minute m
    es_1m['sess_vwap'] = (es_1m.groupby('td')['pv'].cumsum() / es_1m.groupby('td')['volume'].cumsum().replace(0, np.nan)).groupby(es_1m['td']).shift(1)
    rth_m = (es_1m.emin >= 570) & (es_1m.emin < 960)
    es_1m['rth_pv'] = np.where(rth_m, es_1m.pv, 0.0); es_1m['rth_v'] = np.where(rth_m, es_1m.volume, 0.0)
    es_1m['rth_vwap'] = (es_1m.groupby('td')['rth_pv'].cumsum() / es_1m.groupby('td')['rth_v'].cumsum().replace(0, np.nan)).groupby(es_1m['td']).shift(1)
    rth_d = es_1m[rth_m].groupby('td').agg(pdh=('high', 'max'), pdl=('low', 'min'), pdc=('close', 'last')).shift(1)
    on_d = es_1m[~rth_m].groupby('td').agg(onh=('high', 'max'), onl=('low', 'min'))
    es_lvls = rth_d.join(on_d, how='outer').to_dict('index')

    # Attach causal VWAP & level distances to ES events (exact ESZ26 prices!)
    ek = (es.entry_sec.values // 60) * 60
    vw_lk = es_1m[['sess_vwap', 'rth_vwap']].reindex(ek)
    es['sess_vwap'] = vw_lk.sess_vwap.values
    es['rth_vwap'] = vw_lk.rth_vwap.values
    es['near_vwap'] = (np.abs(es.px - es.sess_vwap) <= 2.0) | (np.abs(es.px - es.rth_vwap) <= 2.0)
    es['near_round'] = (np.abs(es.px - np.round(es.px / 25.0) * 25.0) <= 1.0)
    near_struct = np.zeros(len(es), bool)
    for idx, r in enumerate(es.itertuples()):
        lv = es_lvls.get(r.tdate)
        if not lv: continue
        for k in ('pdh', 'pdl', 'pdc', 'onh', 'onl'):
            v = lv.get(k)
            if v is not None and np.isfinite(v) and abs(r.px - v) <= 2.0:
                near_struct[idx] = True; break
    es['near_struct'] = near_struct
    es['near_any_lvl'] = es.near_vwap | es.near_struct | es.near_round
    cache_nq, cache_es = {}, {}
    for d in sorted(es.date.unique()):
        sp_n = os.path.join(nq_s_dir, f'{d}.S.npy')
        sp_e = os.path.join(es_s_dir, f'{d}.S.npy')
        if os.path.exists(sp_n):
            Sn = np.load(sp_n)
            sec_n = Sn[:, 0].astype(np.int64); bbn = Sn[:, 1].astype(float); ban = Sn[:, 2].astype(float)
            bbln = Sn[:, 3].astype(float); bahn = Sn[:, 4].astype(float); midn = (bbn + ban) / 2.0
            kn = pd.DatetimeIndex(M.EPOCH + pd.to_timedelta((sec_n // 60) * 60, unit='s')).as_unit(nq_f5.index.unit)
            fv = nq_f5['F5'].reindex(kn).values
            f5n_tk = np.maximum(4.0, np.where(np.isfinite(fv), fv, np.nanmedian(fv))) / 0.25
            cache_nq[d] = (sec_n, bbn, ban, bbln, bahn, midn, f5n_tk)
        if os.path.exists(sp_e):
            Se = np.load(sp_e)
            sec_e = Se[:, 0].astype(np.int64); bbe = Se[:, 1].astype(float); bae = Se[:, 2].astype(float)
            bble = Se[:, 3].astype(float); bahe = Se[:, 4].astype(float); mide = (bbe + bae) / 2.0
            cache_es[d] = (sec_e, bbe, bae, bble, bahe, mide)

    def sim(sub, target='NQ', lag_s=1, h_mult=0.5, gap=300):
        sub = sub.sort_values(['date', 'entry_sec'])
        rows = []; last = {}
        for r in sub.itertuples():
            sg_rev = -int(r.sg)
            kd = (r.date, sg_rev)
            if r.entry_sec - last.get(kd, -10**9) < gap: continue
            if target == 'NQ':
                if r.date not in cache_nq: continue
                sec, bb0, ba0, bbl, bah, mid, f5_tk = cache_nq[r.date]
                jn = int(np.searchsorted(sec, r.entry_sec + lag_s))
                if jn >= len(sec) - 5 or abs(sec[jn] - (r.entry_sec + lag_s)) > 5: continue
                h_tk = h_mult * f5_tk[jn]; usd_pt, cost = 2.0, 2.0
            else:
                if r.date not in cache_es: continue
                sec, bb0, ba0, bbl, bah, mid = cache_es[r.date]
                jn = int(np.searchsorted(sec, r.entry_sec + lag_s))
                if jn >= len(sec) - 5 or abs(sec[jn] - (r.entry_sec + lag_s)) > 5: continue
                h_tk = h_mult * (r.F5 / 0.25); usd_pt, cost = 5.0, 4.5
            last[kd] = r.entry_sec
            s0 = sec[jn]; x0 = (ba0[jn] + 1.0) if sg_rev == 1 else (bb0[jn] - 1.0)
            k300 = int(np.searchsorted(sec, s0 + 300, side='right')) - 1
            d300 = sg_rev * (mid[k300] - mid[jn]) * 0.25 if s0 + 300 <= sec[-1] else np.nan
            fp = 0.0
            for k in range(jn + 1, len(sec)):
                if sec[k] - s0 > 1800: break
                dm = sg_rev * (mid[k] - mid[jn])
                if dm >= h_tk: fp = 1.0; break
                if dm <= -h_tk: fp = -1.0; break
            sp_px = x0 - sg_rev * h_tk; tg_px = x0 + sg_rev * h_tk; pnl = np.nan
            for k in range(jn + 1, len(sec)):
                if sec[k] - s0 > 1800: pnl = sg_rev * (mid[k - 1] - x0); break
                if sg_rev == 1:
                    if bbl[k] <= sp_px: pnl = (sp_px - 1.0) - x0; break
                    if bah[k] - 1.0 >= tg_px: pnl = tg_px - x0; break
                else:
                    if bah[k] >= sp_px: pnl = x0 - (sp_px + 1.0); break
                    if bbl[k] + 1.0 <= tg_px: pnl = x0 - tg_px; break
            if np.isnan(pnl): pnl = sg_rev * (mid[-1] - x0)
            usd = pnl * 0.25 * usd_pt - cost
            rm = usd / (h_tk * 0.25 * usd_pt)
            rows.append((r.date, r.sess, r.emin, sg_rev, d300, fp, usd, rm,
                         bool(r.near_vwap), bool(r.near_struct), bool(r.near_round), bool(r.near_any_lvl)))
        return pd.DataFrame(rows, columns=['date', 'sess', 'emin', 'sg', 'd300', 'fp', 'usd', 'rm',
                                           'near_vwap', 'near_struct', 'near_round', 'near_any_lvl'])

    def pr(lbl, df, unit='MNQ'):
        if len(df) < 3:
            print(f'  {lbl:44s} n={len(df)} (too small)'); return
        gd = df.groupby('date')['usd'].mean().sort_index()
        gr = df.groupby('date')['rm'].mean().sort_index()
        nd = len(gd); mid = nd // 2
        t_u = gd.mean() / (gd.std(ddof=1) / np.sqrt(nd)) if nd > 1 and gd.std(ddof=1) > 0 else np.nan
        p1 = float(1.0 - stats.t.cdf(t_u, df=nd - 1)) if np.isfinite(t_u) else np.nan
        t_r = gr.mean() / (gr.std(ddof=1) / np.sqrt(nd)) if nd > 1 and gr.std(ddof=1) > 0 else np.nan
        tr2 = gd.sort_values().iloc[:-2].mean() if nd > 5 else np.nan
        print(f'  {lbl:44s} n={len(df):4d} ({nd:2d}d) FP={50*(1+df.fp.mean()):4.1f}% DIR={df.d300.mean():+5.2f} '
              f'${unit}={df.usd.mean():+6.2f} (day$={gd.mean():+6.2f} t={t_u:+4.2f} p1={p1:.4f} >0:{(gd>0).sum()}/{nd}d '
              f'H1={gd.iloc[:mid].mean():+5.1f} H2={gd.iloc[mid:].mean():+5.1f} trim2={tr2:+5.1f}) R={df.rm.mean():+.3f}(tR={t_r:+4.2f})')

    print('=' * 135)
    print(f'EVALUATION: {label} ({len(es_fs)} days: {days_list[0]} .. {days_list[-1]})')
    print('=' * 135)
    W = es[es.wcls == 'WALL']; N = es[es.wcls == 'NONE']
    W2 = W[W.abs_ratio_z >= 2.0]; N_ctrl = N[N.agg_hit_z >= CTRL_AGG_THR]

    print('\n--- PRIMARY FROZEN RULE (MNQ, ES WALL abs_z >= 2.0, lag +1s, +/-0.50*F5, deduped 5m) ---')
    df_p = sim(W2, 'NQ', 1, 0.5)
    df_c = sim(N_ctrl, 'NQ', 1, 0.5)
    pr('PRIMARY: ES WALL abs_z>=2.0 -> NQ', df_p, 'MNQ')
    pr('MATCHED PURE-FLOW CTRL (NONE agg>=436)', df_c, 'MNQ')
    # Paired day-level WALL minus Control
    j = pd.concat([df_p.groupby('date')['usd'].mean(), df_c.groupby('date')['usd'].mean()], axis=1, keys=['w', 'c']).dropna().sort_index()
    if len(j) > 2:
        dd = j.w - j.c
        td = dd.mean() / (dd.std(ddof=1) / np.sqrt(len(dd)))
        pd1 = float(1.0 - stats.t.cdf(td, df=len(dd) - 1))
        print(f'  PAIRED DAY DIFF (WALL - CTRL):               diff={dd.mean():+6.2f}/d  t={td:+4.2f}  p1={pd1:.4f}  ahead={(dd>0).sum()}/{len(dd)}d')

    print('\n--- REPORTED-ONLY DIAGNOSTICS (same days, NOT part of primary verdict) ---')
    pr('LONG only (buy NQ into ES ask wall)', df_p[df_p.sg == 1], 'MNQ')
    pr('SHORT only (sell NQ into ES bid wall)', df_p[df_p.sg == -1], 'MNQ')
    pr('RTH ex-close (09:30-15:50)', df_p[df_p.sess == 'rth'], 'MNQ')
    pr('Close window (15:50-16:10)', df_p[df_p.sess == 'close'], 'MNQ')
    for lag in (2, 5, 15):
        pr(f'Latency lag = +{lag:2d} s -> NQ', sim(W2, 'NQ', lag, 0.5), 'MNQ')
    for thr in (0.5, 1.0, 1.5, 2.5):
        pr(f'Dose curve: WALL abs_z >= {thr:.1f} -> NQ', sim(W[W.abs_ratio_z >= thr], 'NQ', 1, 0.5), 'MNQ')
    pr('ON ES ITSELF (MES): WALL abs_z>=2.0', sim(W2, 'ES', 1, 0.5), 'MES')
    pr('ON ES ITSELF (MES): CTRL (NONE agg>=436)', sim(N_ctrl, 'ES', 1, 0.5), 'MES')

    print('\n--- VWAP & MARKET LEVEL ALIGNMENT (reported-only; within 2 pts VWAP/PDH/PDL/ONH/ONL or 1 pt of 25-pt round) ---')
    print(f'  Alignment share of ES WALL abs_z>=2.0 (n={len(df_p)}): '
          f'VWAP {100*df_p.near_vwap.mean():.1f}% (ctrl {100*df_c.near_vwap.mean():.1f}%) | '
          f'PDH/L/ONH/L {100*df_p.near_struct.mean():.1f}% (ctrl {100*df_c.near_struct.mean():.1f}%) | '
          f'25pt-round {100*df_p.near_round.mean():.1f}% (ctrl {100*df_c.near_round.mean():.1f}%) | '
          f'ANY {100*df_p.near_any_lvl.mean():.1f}% (ctrl {100*df_c.near_any_lvl.mean():.1f}%)')
    pr('AT VWAP (sess or RTH <= 2 pts)', df_p[df_p.near_vwap], 'MNQ')
    pr('NOT at VWAP', df_p[~df_p.near_vwap], 'MNQ')
    pr('AT PDH/PDL/PDC/ONH/ONL (<= 2 pts)', df_p[df_p.near_struct], 'MNQ')
    pr('AT 25/50-pt round number (<= 1 pt)', df_p[df_p.near_round], 'MNQ')
    pr('AT ANY level/VWAP/round', df_p[df_p.near_any_lvl], 'MNQ')
    pr('NO level/VWAP/round (open air)', df_p[~df_p.near_any_lvl], 'MNQ')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'rehearse'
    if cmd == 'rehearse':
        ds = sorted(os.path.basename(f)[:10] for f in glob.glob(os.path.join(V2.OUT, 'ES', '*.parquet'))
                    if os.path.basename(f)[:10] <= EXPLORE_END)
        evaluate(os.path.join(V2.OUT, 'ES'), os.path.join(FL.OUT, 'ES'), os.path.join(FL.OUT, 'NQ'), ds, 'REHEARSAL (EXPLORE)')
    elif cmd == 'build-heldback':
        build_heldback()
    elif cmd == 'check':
        assert '--look-id' in sys.argv, 'Must pass --look-id <id> from spendSealedLook (hr-023)!'
        lid = sys.argv[sys.argv.index('--look-id') + 1]
        ds = heldback_days()
        evaluate(os.path.join(HB_OUT, 'ES'), os.path.join(HB_OUT, 'ES'), os.path.join(HB_OUT, 'NQ'),
                 ds, f'SEALED HELD-BACK CHECK (Look {lid})')
