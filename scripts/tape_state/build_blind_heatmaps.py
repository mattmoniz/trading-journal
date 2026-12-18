"""Generate 12 strictly blind Sierra-style Market Depth Historical Graph snapshots (6 ES, 6 NQ)
from EXPLORE days (2026-09-14..2026-10-30, top brightest walls as price arrives/reacts).
Charts end strictly at the decision second T (ZERO right-side hindsight).
Saves PNGs into the artifact directory and the hidden answer key + book features into
scratch/tape_state/depth_walls_v2/blind_quiz_key.json for instant scoring once the user calls them.
"""
import glob
import json
import os
import struct
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stat_model'))
import wall_age_map as M  # noqa: E402
import flash_lines as FL  # noqa: E402
import depth_walls_v2 as V2  # noqa: E402
from book_signatures import SIZE, _best_bid, _best_ask, EXPLORE_END  # noqa: E402
from ingest_scid import open_records  # noqa: E402

ART_DIR = '/home/mmoniz/.gemini/antigravity-cli/brain/a68be85a-063b-49ad-9974-980efdd422cb/blind_heatmaps'
KEY_PATH = os.path.join(V2.OUT, 'blind_quiz_key.json')


@njit(cache=True)
def _replay_heatmap_grid(t, cmd, fl, tk, q, B, A, TB, TA, st,
                         t_win0, t_win1, bar_us, n_bars, p_lo, p_hi,
                         bid_grid, ask_grid, ohlc):
    """Replay depth events and record per-bar MAX bid/ask size across [p_lo..p_hi] ticks
    plus OHLC of mid price for each bar in [t_win0, t_win1). Strictly <= t_win1 (zero lookahead)."""
    n_px = p_hi - p_lo + 1
    step_us = 1_000_000  # sample book every 1 s inside window for exact bar-max
    next_s = t_win0
    for i in range(len(t)):
        now = t[i]
        if now > t_win1:
            break
        while now >= next_s and next_s < t_win1:
            if st[0] == 0:
                bb = _best_bid(B, int(st[1])); ba = _best_ask(A, int(st[2]))
                if 0 < bb < ba < SIZE - 1:
                    st[1] = bb; st[2] = ba
                    bi = int((next_s - t_win0) // bar_us)
                    if 0 <= bi < n_bars:
                        mpx = 0.5 * (bb + ba)
                        if ohlc[bi, 0] == 0.0:
                            ohlc[bi, 0] = mpx; ohlc[bi, 1] = mpx; ohlc[bi, 2] = mpx
                        if mpx > ohlc[bi, 1]: ohlc[bi, 1] = mpx
                        if mpx < ohlc[bi, 2]: ohlc[bi, 2] = mpx
                        ohlc[bi, 3] = mpx
                        for px_idx in range(n_px):
                            ix_k = p_lo + px_idx
                            if 0 <= ix_k < SIZE:
                                qb = B[ix_k]; qa = A[ix_k]
                                if qb > bid_grid[px_idx, bi]: bid_grid[px_idx, bi] = qb
                                if qa > ask_grid[px_idx, bi]: ask_grid[px_idx, bi] = qa
            next_s += step_us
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


def pick_cases():
    """Pick 12 blind cases (6 ES, 6 NQ) from top-brightest explore walls (NEVER looking at outcomes!)."""
    rng = np.random.default_rng(20261216)
    picked = []
    for root, n_pick, min_lots, min_dur in [('ES', 6, 220, 120.0), ('NQ', 6, 30, 30.0)]:
        fs = sorted(f for f in glob.glob(os.path.join(V2.OUT, root, '*.parquet'))
                    if '2026-09-14' <= os.path.basename(f)[:10] <= EXPLORE_END)
        # Only load FEATURE columns (strictly zero outcome columns!) so selection is 100% blind to outcome
        cols = ['date', 'setup', 'sg', 'p', 'px', 'prior_brk', 'clean_appr', 'wcls', 'n_pulses',
                'dur_same', 'peak_lots', 'standout', 'abs_ratio_z', 'agg_hit_z', 'touch_sec',
                'entry_sec', 'emin', 'sess', 'F5', 'known4', 'round100', 'round50']
        df = pd.concat([pd.read_parquet(f, columns=cols) for f in fs], ignore_index=True)
        # Top brightest real walls during RTH (09:45..15:55), cleanly un-broken
        cand = df[(df.wcls == 'WALL') & (df.prior_brk == 0) & (df.sess != 'globex') &
                  (df.emin >= 585) & (df.emin <= 955) &
                  (df.peak_lots >= min_lots) & (df.dur_same >= min_dur) & (df.standout >= 4.0)].copy()
        # Pick 1 per distinct day: mix 1st approach (3) and retests 2+ (3), random seed
        days = sorted(cand.date.unique())
        rng.shuffle(days)
        c1, c2 = [], []
        for d in days:
            g = cand[cand.date == d]
            if len(c1) < n_pick // 2:
                g1 = g[g.clean_appr == 1]
                if not g1.empty:
                    c1.append(g1.sample(1, random_state=int(rng.integers(1e6))).iloc[0].to_dict())
                    continue
            if len(c2) < n_pick - n_pick // 2:
                g2 = g[g.clean_appr >= 2]
                if not g2.empty:
                    c2.append(g2.sample(1, random_state=int(rng.integers(1e6))).iloc[0].to_dict())
                    continue
            if len(c1) + len(c2) >= n_pick:
                break
        for row in c1 + c2:
            row['root'] = root
            picked.append(row)
    rng.shuffle(picked)
    return picked


def compute_levels_and_vwap(root, d, sc_path, t_end_s, tick):
    """Causal session VWAP, RTH VWAP, PDH, PDL, ONH, ONL up to t_end_s."""
    rec, _ = open_records(sc_path)
    t_et = (M.EPOCH + pd.Timedelta(seconds=int(t_end_s))).tz_convert('America/New_York')
    td_start = (t_et - pd.Timedelta(days=3)).tz_convert('UTC')
    t0_us = int((td_start - M.EPOCH).total_seconds()) * 1_000_000
    t1_us = int(t_end_s) * 1_000_000
    i0, i1 = int(np.searchsorted(rec['dt'], t0_us)), int(np.searchsorted(rec['dt'], t1_us))
    sl = rec[i0:i1]; tr = (sl['o'] == 0.0) & (sl['c'] != 0.0)
    dts = sl['dt'][tr].astype(np.int64); pxs = sl['c'][tr].astype(np.float64)
    tvs = sl['tv'][tr].astype(np.float64); bvs = sl['bv'][tr].astype(np.float64); avs = sl['av'][tr].astype(np.float64)
    ts_et = (M.EPOCH + pd.to_timedelta(dts, unit='us')).tz_convert('America/New_York')
    tdate = (ts_et + pd.Timedelta(hours=6)).strftime('%Y-%m-%d')
    emin = ts_et.hour * 60 + ts_et.minute
    cur_td = (t_et + pd.Timedelta(hours=6)).strftime('%Y-%m-%d')

    # Session VWAP & RTH VWAP strictly up to t_end_s
    m_cur = (tdate == cur_td)
    m_rth = m_cur & (emin >= 570)
    sess_vwap = float((pxs[m_cur] * tvs[m_cur]).sum() / tvs[m_cur].sum()) if m_cur.any() else np.nan
    rth_vwap = float((pxs[m_rth] * tvs[m_rth]).sum() / tvs[m_rth].sum()) if m_rth.any() else np.nan
    m_on = m_cur & (emin < 570)
    onh = float(pxs[m_on].max()) if m_on.any() else np.nan
    onl = float(pxs[m_on].min()) if m_on.any() else np.nan
    prev_tds = sorted(set(tdate[tdate < cur_td]))
    pdh = pdl = np.nan
    if prev_tds:
        ptd = prev_tds[-1]
        m_pr = (tdate == ptd) & (emin >= 570) & (emin < 960)
        if m_pr.any():
            pdh = float(pxs[m_pr].max()); pdl = float(pxs[m_pr].min())
    return dict(sess_vwap=sess_vwap, rth_vwap=rth_vwap, onh=onh, onl=onl, pdh=pdh, pdl=pdl), (dts, pxs, tvs, bvs, avs)


def render_case(case_num, row):
    root = row['root']; d = row['date']; tick = V2.CFG[root]['tick']
    # Decision moment T = touch/entry second (strictly right edge!)
    t_end_s = int(row['entry_sec'])
    win_min = 35 if root == 'ES' else 18
    bar_s = 20 if root == 'ES' else 10
    n_bars = (win_min * 60) // bar_s
    t_win0_s = t_end_s - n_bars * bar_s

    # Load .depth and replay warmup (10 min prior) + window strictly up to t_end_s
    depth_path = M.files_for(root, d)
    with open(depth_path, 'rb') as f:
        _m, hs, rs, _v = struct.unpack('<4sIII', f.read(16))
    mm = np.memmap(depth_path, dtype=M.REC, mode='r', offset=hs)
    sc = M.scale_of(root, depth_path)
    px0 = float(row['px'])
    base = int(round(px0 / tick)) - SIZE // 2

    # Price vertical span: centered around recent window range + padding
    S_day = np.load(os.path.join(FL.OUT, root, f'{d}.S.npy'))
    sec_d = S_day[:, 0].astype(np.int64)
    k0 = int(np.searchsorted(sec_d, t_win0_s)); k1 = int(np.searchsorted(sec_d, t_end_s, side='right'))
    mids_w = 0.5 * (S_day[k0:k1, 1] + S_day[k0:k1, 2])
    pad_tk = 36 if root == 'ES' else 80
    p_lo_abs = int(min(mids_w.min(), row['p']) - pad_tk)
    p_hi_abs = int(max(mids_w.max(), row['p']) + pad_tk)
    p_lo = p_lo_abs - base; p_hi = p_hi_abs - base
    n_px = p_hi - p_lo + 1

    t_warm_us = (t_win0_s - 600) * 1_000_000
    t_win0_us = t_win0_s * 1_000_000
    t_win1_us = t_end_s * 1_000_000
    a0 = max(0, int(np.searchsorted(mm['t'], t_warm_us)) - 500_000)
    a1 = min(len(mm), int(np.searchsorted(mm['t'], t_win1_us)) + 1000)

    B = np.zeros(SIZE, np.int64); A = np.zeros(SIZE, np.int64)
    TB = np.zeros(SIZE, np.int64); TA = np.zeros(SIZE, np.int64)
    st = np.zeros(4, np.int64)
    bid_grid = np.zeros((n_px, n_bars), np.int64)
    ask_grid = np.zeros((n_px, n_bars), np.int64)
    ohlc = np.zeros((n_bars, 4), np.float64)

    for a in range(a0, a1, 3_000_000):
        ch = mm[a:min(a + 3_000_000, a1)]
        tk = (np.rint(ch['px'].astype(np.float64) / sc / tick) - base).astype(np.int64)
        tk[ch['px'] <= 0] = -1
        _replay_heatmap_grid(np.ascontiguousarray(ch['t']), np.ascontiguousarray(ch['cmd']),
                             np.ascontiguousarray(ch['fl']), tk, np.ascontiguousarray(ch['q']).astype(np.int64),
                             B, A, TB, TA, st, t_win0_us, t_win1_us, bar_s * 1_000_000, n_bars, p_lo, p_hi,
                             bid_grid, ask_grid, ohlc)

    # Match SCID for volume/delta & VWAP/levels
    sc_match = V2.load_scid_day(root, S_day[:, 0].astype(np.int64), 0.5 * (S_day[:, 1] + S_day[:, 2]))
    sym = sc_match[0]
    sc_path = max([os.path.join(dr, f'{sym}.scid') for dr in V2.SCID_DIRS if os.path.exists(os.path.join(dr, f'{sym}.scid'))], key=os.path.getsize)
    lvls, (dts, pxs, tvs, bvs, avs) = compute_levels_and_vwap(root, d, sc_path, t_end_s, tick)

    # Per-bar volume and delta in [t_win0_us, t_win1_us)
    m_tr = (dts >= t_win0_us) & (dts < t_win1_us)
    bi_tr = ((dts[m_tr] - t_win0_us) // (bar_s * 1_000_000)).astype(np.int64)
    bi_tr = np.clip(bi_tr, 0, n_bars - 1)
    bar_vol = np.bincount(bi_tr, weights=tvs[m_tr], minlength=n_bars)
    bar_del = np.bincount(bi_tr, weights=(avs[m_tr] - bvs[m_tr]), minlength=n_bars)

    # Opposing-side & stacking features at the final bar for post-quiz analysis
    cur_mid_abs = 0.5 * (S_day[k1 - 1, 1] + S_day[k1 - 1, 2])
    cur_mid_px = cur_mid_abs * tick
    last_bid = bid_grid[:, -3:].max(axis=1)
    last_ask = ask_grid[:, -3:].max(axis=1)
    # Book ratio: total resting depth within 20 ticks on defending side vs opposing side
    mid_idx = int(round(cur_mid_abs)) - p_lo_abs
    bid_20 = int(last_bid[max(0, mid_idx - 20):max(0, mid_idx + 1)].sum())
    ask_20 = int(last_ask[min(n_px, mid_idx):min(n_px, mid_idx + 21)].sum())

    # ---- RENDER SIERRA-STYLE HEATMAP ----
    fig, (ax, axv) = plt.subplots(2, 1, figsize=(16, 9), gridspec_kw={'height_ratios': [4.2, 1.0]},
                                  sharex=True, facecolor='#0a0c10')
    ax.set_facecolor('#0a0c10'); axv.set_facecolor('#0a0c10')

    # Sierra visible-bar scaling: max over visible bars, hide <= 10%, bright >= 60%, ultra >= 90%
    vis_max = float(max(bid_grid.max(), ask_grid.max(), 1))
    b_sh = np.clip(bid_grid / vis_max, 0.0, 1.0)
    a_sh = np.clip(ask_grid / vis_max, 0.0, 1.0)

    # Build RGBA image directly (crisp Sierra heatmap blocks!)
    img = np.zeros((n_px, n_bars, 4), dtype=np.float32)
    img[:, :, 3] = 1.0
    img[:, :, 0] = 0.04; img[:, :, 1] = 0.05; img[:, :, 2] = 0.06

    # Bid colormap: dark navy (10%) -> bright cyan-blue (60%) -> glowing white-cyan (90%+)
    bm1 = (b_sh > 0.10) & (b_sh <= 0.60)
    bm2 = (b_sh > 0.60) & (b_sh <= 0.90)
    bm3 = (b_sh > 0.90)
    t1 = np.clip((b_sh - 0.10) / 0.50, 0, 1)
    t2 = np.clip((b_sh - 0.60) / 0.30, 0, 1)
    img[bm1, 0] = 0.05 + 0.10 * t1[bm1]; img[bm1, 1] = 0.14 + 0.36 * t1[bm1]; img[bm1, 2] = 0.28 + 0.52 * t1[bm1]
    img[bm2, 0] = 0.15 + 0.55 * t2[bm2]; img[bm2, 1] = 0.50 + 0.42 * t2[bm2]; img[bm2, 2] = 0.80 + 0.20 * t2[bm2]
    img[bm3, 0] = 0.92; img[bm3, 1] = 0.98; img[bm3, 2] = 1.00

    # Ask colormap: dark maroon (10%) -> bright orange-red (60%) -> glowing yellow-white (90%+)
    am1 = (a_sh > 0.10) & (a_sh <= 0.60) & (a_sh >= b_sh)
    am2 = (a_sh > 0.60) & (a_sh <= 0.90) & (a_sh >= b_sh)
    am3 = (a_sh > 0.90) & (a_sh >= b_sh)
    s1 = np.clip((a_sh - 0.10) / 0.50, 0, 1)
    s2 = np.clip((a_sh - 0.60) / 0.30, 0, 1)
    img[am1, 0] = 0.32 + 0.48 * s1[am1]; img[am1, 1] = 0.08 + 0.18 * s1[am1]; img[am1, 2] = 0.06 + 0.06 * s1[am1]
    img[am2, 0] = 0.85 + 0.15 * s2[am2]; img[am2, 1] = 0.28 + 0.52 * s2[am2]; img[am2, 2] = 0.10 + 0.15 * s2[am2]
    img[am3, 0] = 1.00; img[am3, 1] = 0.95; img[am3, 2] = 0.60

    y_lo_px = (p_lo_abs - 0.5) * tick
    y_hi_px = (p_hi_abs + 0.5) * tick
    ax.imshow(img, origin='lower', aspect='auto', interpolation='nearest',
              extent=[-0.5, n_bars - 0.5, y_lo_px, y_hi_px], zorder=1)

    # Candlesticks (white/green/red OHLC)
    for bi in range(n_bars):
        if ohlc[bi, 0] == 0.0: continue
        o, h, l, c = (ohlc[bi] + base) * tick
        col = '#22c55e' if c >= o else '#f43f5e'
        ax.vlines(bi, l, h, color='#e2e8f0', lw=1.0, zorder=3)
        ax.vlines(bi, min(o, c), max(o, c), color=col, lw=3.2, zorder=4)

    # Overlay causal VWAP & structural levels if inside chart range
    lvl_styles = [('rth_vwap', 'RTH VWAP', '#facc15', '--'), ('sess_vwap', 'Sess VWAP', '#eab308', ':'),
                  ('pdh', 'PDH', '#a855f7', '--'), ('pdl', 'PDL', '#a855f7', '--'),
                  ('onh', 'ONH', '#38bdf8', '-.'), ('onl', 'ONL', '#38bdf8', '-.')]
    for k, lbl, col, ls in lvl_styles:
        v = lvls.get(k)
        if v is not None and np.isfinite(v) and y_lo_px <= v <= y_hi_px:
            ax.axhline(v, color=col, ls=ls, lw=1.1, alpha=0.85, zorder=5)
            ax.text(1.5, v + tick, f'{lbl} {v:.2f}', color=col, fontsize=9, fontweight='bold',
                    bbox=dict(facecolor='#0a0c10', edgecolor='none', alpha=0.7, pad=1), zorder=6)

    # Mark current price at right edge cleanly (NO hint of direction!)
    ax.axhline(cur_mid_px, color='#ffffff', ls=':', lw=0.8, alpha=0.6, zorder=5)
    ax.axvline(n_bars - 0.5, color='#94a3b8', ls='-', lw=1.2, alpha=0.8)

    # Bottom panel: volume bars colored by delta sign + delta text
    x_idx = np.arange(n_bars)
    v_cols = ['#22c55e' if dv >= 0 else '#f43f5e' for dv in bar_del]
    axv.bar(x_idx, bar_vol, color=v_cols, alpha=0.75, width=0.8)
    axv.set_ylabel('Vol (green=+Δ)', color='#cbd5e1', fontsize=9)
    axv.tick_params(colors='#cbd5e1', labelsize=9); axv.yaxis.tick_right()
    axv.grid(color='#1e293b', ls=':', lw=0.5, alpha=0.5)

    # Time axis (clock time ONLY — date masked!)
    step_x = max(1, n_bars // 12)
    xt = list(range(0, n_bars, step_x))
    if (n_bars - 1) not in xt: xt.append(n_bars - 1)
    xlabels = [(M.EPOCH + pd.Timedelta(seconds=int(t_win0_s + b * bar_s))).tz_convert('America/New_York').strftime('%H:%M:%S') for b in xt]
    axv.set_xticks(xt); axv.set_xticklabels(xlabels, rotation=30, color='#cbd5e1', fontsize=9)

    ax.yaxis.tick_right(); ax.tick_params(axis='y', colors='#e2e8f0', labelsize=10)
    ax.set_xlim(-0.5, n_bars + 2.5)
    t_str = (M.EPOCH + pd.Timedelta(seconds=t_end_s)).tz_convert('America/New_York').strftime('%H:%M:%S ET')
    ax.set_title(f'BLIND CASE #{case_num:02d}  |  {root} ({bar_s}s bars, {win_min}m window)  |  NOW = {t_str}  |  '
                 f'Last={cur_mid_px:.2f}  |  Visible Max Depth={int(vis_max)} lots  (Bid=Blue/White, Ask=Red/Yellow)',
                 color='#f8fafc', fontsize=12, fontweight='bold', pad=10)

    os.makedirs(ART_DIR, exist_ok=True)
    png_path = os.path.join(ART_DIR, f'case_{case_num:02d}_{root}.png')
    fig.tight_layout(h_pad=0.3)
    fig.savefig(png_path, dpi=115, facecolor='#0a0c10')
    plt.close(fig)

    # Compute hidden ground-truth outcomes for BOTH Long (+1) and Short (-1) from t_end_s + 1s!
    sec_d = S_day[:, 0].astype(np.int64); bb_d = S_day[:, 1].astype(float); ba_d = S_day[:, 2].astype(float)
    bbl_d = S_day[:, 3].astype(float); bah_d = S_day[:, 4].astype(float); mid_d = 0.5 * (bb_d + ba_d)
    jn = int(np.searchsorted(sec_d, t_end_s + 1))
    s0 = sec_d[jn]; f5_pts = float(row['F5']); h_tk = 0.5 * f5_pts / tick
    k300 = int(np.searchsorted(sec_d, s0 + 300, side='right')) - 1
    k900 = int(np.searchsorted(sec_d, s0 + 900, side='right')) - 1
    move5 = float((mid_d[k300] - mid_d[jn]) * tick) if s0 + 300 <= sec_d[-1] else np.nan
    move15 = float((mid_d[k900] - mid_d[jn]) * tick) if s0 + 900 <= sec_d[-1] else np.nan

    # First passage +/- 0.5*F5 and +/- 1.0*F5 (signed +1 = UP first, -1 = DOWN first)
    def fp_dir(mult):
        ht = mult * f5_pts / tick
        for k in range(jn + 1, len(sec_d)):
            if sec_d[k] - s0 > 1800: return 0
            dm = mid_d[k] - mid_d[jn]
            if dm >= ht: return 1
            if dm <= -ht: return -1
        return 0

    return {
        'case': case_num, 'png': png_path, 'root': root, 'date': d, 'time_et': t_str,
        'now_px': cur_mid_px, 'wall_px': float(row['px']), 'wall_side': 'BID' if row['sg'] == 1 else 'ASK',
        'wall_lots': int(row['peak_lots']), 'wall_dur_s': round(float(row['dur_same']), 1),
        'vis_max': int(vis_max), 'clean_appr': int(row['clean_appr']),
        'abs_ratio_z': round(float(row['abs_ratio_z']), 2), 'bid_20': bid_20, 'ask_20': ask_20,
        'F5_pts': round(f5_pts, 2), 'lvls': {k: (round(v, 2) if np.isfinite(v) else None) for k, v in lvls.items()},
        # Hidden outcomes
        'move_5m_pts': round(move5, 2), 'move_15m_pts': round(move15, 2),
        'fp_05f5': fp_dir(0.5), 'fp_10f5': fp_dir(1.0),
    }


def main():
    cases = pick_cases()
    key = []
    for idx, row in enumerate(cases, 1):
        info = render_case(idx, row)
        key.append(info)
        print(f"Rendered Case #{idx:02d} ({info['root']}, {info['time_et']}, vis_max={info['vis_max']}, wall={info['wall_lots']} lots)")
    with open(KEY_PATH, 'w') as f:
        json.dump(key, f, indent=2)
    print(f'Saved {len(key)} blind charts to {ART_DIR} and hidden key to {KEY_PATH}')


if __name__ == '__main__':
    main()
