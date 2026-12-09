"""Blind chart set 3 (100 moments x 2 PNGs + facts.json, 4 batches of 25) for an outside reviewer (prereg Addendum 3): level touches that passed Neon's checklist item 4 (delta INTO the level).
Causality (hard rule): every array is cut at the signal bar (500V bars [:bar+1], minutes closed by the bar's end, ticks <= the bar's end) the moment it leaves the loader; nothing later is read,
computed or drawn; no outcome, no P&L. Blinding: no dates / weekdays, one random price offset (multiple of 0.25, +-3000) per moment on both charts, no side, no rule, no touched-level name in the
charts or facts (only in the KEY, outside the repo). Reuses level_absorb (build_ctx, prep_day, day_levels, day_sigma, roll_delta, tempo_z, value_area, volume_profile) and the sheet-1 helpers.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/level_absorb_blind_sheet3.py"""
import json
import os
import shutil
import sys
import textwrap
import time

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_absorb as LA  # noqa: E402
import level_absorb_blind_sheet as BS  # noqa: E402  (clock, causal_view, adr20, prior_minutes, spread_labels, yrange: reused)

REPO = LA.REPO; OUT = os.path.join(REPO, 'scratch', 'neon_blind3')
SCR = '/tmp/claude-1000/-home-mmoniz-trading-journal/d0a9f375-0f13-4292-b416-9c760c585f02/scratchpad/'; KEY = SCR + 'neon_key3.json'; USED = [SCR + 'neon_key.json', SCR + 'neon_key2.json']
SEED = 20261209 + 3; NPICK, BATCH, BACK, FPB = 100, 25, 150, 12
EXTRA_ENTRY = ['onh', 'onl', 'pd_vah', 'pd_val', 'ibx15_h', 'ibx15_l', 'ibx2_h', 'ibx2_l']; ENTRY = LA.NAMES + EXTRA_ENTRY; TARGETS = ['pd_poc', 'ib_mid', 'pd_close']; ALL = ENTRY + TARGETS
LABEL = dict(BS.LABEL, onh='ON high', onl='ON low', pd_vah='PD VAH', pd_val='PD VAL', ibx15_h='IB ext 1.5x up', ibx15_l='IB ext 1.5x down', ibx2_h='IB ext 2x up', ibx2_l='IB ext 2x down',
             pd_poc='PD POC (target)', ib_mid='IB mid (target)', pd_close='PD 16:00 close (target)')
COLOR = dict(BS.COLOR, onh='#c51b7d', onl='#c51b7d', pd_vah='#d6604d', pd_val='#4393c3', ibx15_h='#238b45', ibx15_l='#238b45', ibx2_h='#00441b', ibx2_l='#00441b', pd_poc='#7f7f00', ib_mid='#555555', pd_close='#000000')
STYLE = dict(BS.STYLE, onh='-', onl='-', pd_vah='--', pd_val='--', ibx15_h='--', ibx15_l='--', ibx2_h='-', ibx2_l='-', pd_poc=':', ib_mid=':', pd_close=':')
CVD_NOTE = 'cumulative delta from the first regular-hours bar (sum of buy - sell per bar)'


def tick_round(x):
    return np.floor(np.asarray(x, float) / LA.TICK + 0.5) * LA.TICK


def prior_rth(CTX, d):
    """Previous trade date's regular-hours minutes (09:30-16:00), same contract as today (BS.prior_minutes gives None on a roll / long gap), else None."""
    P = BS.prior_minutes(CTX, d)
    if P is None:
        return None
    m = P['msec'] < LA.T(16, 0); return {k: v[m] for k, v in P.items()} if m.any() else None


def pd_profile(P):
    """Prior-day RTH profile: dict(vah, val, poc, close, base, vs) from the repo's profile code (70% value area, POC = max bin); None without data."""
    if P is None or not (P['mv'] > 0).any():
        return None
    base, vs = LA.volume_profile(P['mh'], P['ml'], P['mv']); vah, val = LA.value_area(P['mh'], P['ml'], P['mv'])
    if vs is None or not np.isfinite(vah):
        return None
    return dict(vah=vah, val=val, poc=(base + int(np.argmax(vs))) * LA.TICK, close=float(P['mc'][-1]), base=base, vs=vs)


def all_levels(D, M, LV, PR):
    """Per-bar arrays of every level (spec + ON + PD value + IB ext + targets); NaN = unavailable at that bar (roll, before 10:30 for IB). Only minutes before 09:30 / the IB minutes feed them."""
    n = len(D['sec']); E = {k: LV[k] for k in LA.NAMES}; nan = lambda: np.full(n, np.nan)  # noqa: E731
    pre = M['msec'] < LA.T(9, 30); okr = D['sec'] >= LA.T(9, 30)
    for k, v in (('onh', M['mh'][pre].max() if pre.any() else np.nan), ('onl', M['ml'][pre].min() if pre.any() else np.nan)):
        E[k] = np.where(okr, v, np.nan)
    for k in ('pd_vah', 'pd_val', 'pd_poc', 'pd_close'):
        E[k] = np.full(n, PR[k[3:]] if PR else np.nan)
    ih, il = LV['ib_h'], LV['ib_l']; rg = ih - il
    E['ib_mid'] = tick_round((ih + il) / 2); E['ibx15_h'] = tick_round(ih + 0.5 * rg); E['ibx15_l'] = tick_round(il - 0.5 * rg); E['ibx2_h'] = tick_round(ih + rg); E['ibx2_l'] = tick_round(il - rg)
    return {k: E.get(k, nan()) for k in ALL}


def scan_day(CTX, d):
    """Candidate touches of one session (all ENTRY levels, both sides) that pass the spec's gates (m >= 50, 09:35-15:40, no blackout, finite features) AND the pre-filter (D~(20) reached
    -0.05 / +0.05 within the prior 8 bars INTO the level). Same touch geometry as level_absorb.day_signals; bars <= t only."""
    D, M, LV, sig, bl, _ = LA.prep_day(CTX, d); PR = pd_profile(prior_rth(CTX, d)); E = all_levels(D, M, LV, PR); sec, o, h, l, c = D['sec'], D['o'], D['h'], D['l'], D['c']; n = len(sec)
    dt = LA.roll_delta(D['buy'], LA.N0); s = pd.Series(dt); pmin = s.shift(1).rolling(LA.K).min().to_numpy(); pmax = s.shift(1).rolling(LA.K).max().to_numpy()
    rth = (sec - D['dur']) >= LA.T(9, 30); m = np.cumsum(rth) * rth
    if not rth.any():
        return []
    z = LA.tempo_z(D['dur'], int(np.argmax(rth))); inb = np.zeros(n, bool)
    for a, b in bl:
        inb |= (sec >= a) & (sec < b)
    ok = np.isfinite(sig) & np.isfinite(dt) & np.isfinite(pmin) & np.isfinite(pmax) & np.isfinite(z) & (m >= LA.M_MIN) & (sec >= LA.T(9, 35)) & (sec <= LA.T(15, 40)) & ~inb
    A = np.column_stack([E[k] for k in ENTRY]); sg = sig[:, None]; rows = []
    with np.errstate(invalid='ignore'):
        for side in (1, -1):
            sw = np.fmin(l, np.r_[np.nan, l[:-1]]) if side == 1 else np.fmax(h, np.r_[np.nan, h[:-1]])
            lo_b, hi_b = (A - LA.SW_LO * sg, A + LA.SW_HI * sg) if side == 1 else (A - LA.SW_HI * sg, A + LA.SW_LO * sg)
            touch = (sw[:, None] >= lo_b) & (sw[:, None] <= hi_b) & np.isfinite(A) & (ok & ((pmin <= -LA.THETA0) if side == 1 else (pmax >= LA.THETA0)))[:, None]
            for i, j in zip(*np.nonzero(touch)):
                rows.append(dict(date=d, bar=int(i), side=side, level=ENTRY[j], lvl=float(A[i, j]), end_sec=float(sec[i]), close=float(c[i]), sigma=float(sig[i])))
    return rows


def draw_levels(lines_axs, lab_ax, levels, lo, hi):
    """Level lines on every axis in lines_axs, labels (anti-overlap) right of lab_ax; levels outside [lo, hi] are returned as an off-scale text. Targets: dotted + ' (target)' in the label."""
    vis = {k: v for k, v in levels.items() if lo <= v <= hi}; off = [f'{LABEL[k]} {v:.2f} ({"above" if v > hi else "below"})' for k, v in levels.items() if k not in vis]
    for k, v in vis.items():
        for a_ in lines_axs:
            a_.axhline(v, color=COLOR[k], ls=STYLE[k], lw=1.5 if k in TARGETS else 1.1, alpha=0.9)
    if vis:
        ks = list(vis); yy = BS.spread_labels([vis[k] for k in ks], lo, hi, 0.032 * (hi - lo))
        for k, y in zip(ks, yy):
            lab_ax.annotate(f'{LABEL[k]} {vis[k]:.2f}', xy=(1.0, vis[k]), xycoords=('axes fraction', 'data'), xytext=(1.015, y), textcoords=('axes fraction', 'data'), color=COLOR[k], fontsize=8.5, va='center',
                            annotation_clip=False, arrowprops=dict(arrowstyle='-', color=COLOR[k], lw=0.6, shrinkA=0, shrinkB=0))
    return '; '.join(off)


def footprint_ticks(d, D, bar):
    """Ticks of the last FPB bars up to the signal bar's END only (parquet filter on ts_us); returns (bar index 0..FPB-1, price, size, side) arrays."""
    o_us = LA.ST.session_open_utc_us(d); lo = o_us + int(round(D['sec'][bar - FPB] * 1e6)); hi = o_us + int(round(D['sec'][bar] * 1e6))
    t = pq.read_table(os.path.join(LA.TICKS, d + '.parquet'), columns=['ts_us', 'price', 'size', 'side'], filters=[('ts_us', '>', lo), ('ts_us', '<=', hi)]).to_pandas()
    ts = (t.ts_us.to_numpy() - o_us) / 1e6; edges = D['sec'][bar - FPB:bar + 1]; assert ts.max() <= D['sec'][bar] + 1e-6
    return np.searchsorted(edges, ts, side='left') - 1, t.price.to_numpy(float), t['size'].to_numpy(float), t.side.to_numpy()


def footprint_panel(ax, fp, D, bar, off, levels):
    """Last FPB bars: per price tick, sell volume to the left (red) and buy volume to the right (blue) of each bar's column; the signal bar is shaded; black tick = that bar's close."""
    bi, px, sz, sd = fp; px = px + off; ps = np.round(px / LA.TICK).astype(np.int64); nb = FPB; cell = {}
    for j in range(nb):
        mj = bi == j
        for p_, s_, w_ in zip(ps[mj], sd[mj], sz[mj]):
            c_ = cell.setdefault((j, int(p_)), [0.0, 0.0]); c_[0 if s_ > 0 else 1] += w_       # [buy, sell]
    gmax = max(max(v) for v in cell.values()); lo, hi = D['l'][bar - nb + 1:bar + 1].min() + off, D['h'][bar - nb + 1:bar + 1].max() + off; pad = 0.08 * max(hi - lo, 1.0)
    ax.axvspan(nb - 1.5, nb - 0.5, color='#fff2a8', alpha=0.7, lw=0)
    for (j, p_), (b_, s_) in cell.items():
        ax.barh(p_ * LA.TICK, b_ / gmax * 0.46, left=j, height=LA.TICK * 0.9, color='#2166ac', lw=0); ax.barh(p_ * LA.TICK, -s_ / gmax * 0.46, left=j, height=LA.TICK * 0.9, color='#b2182b', lw=0)
    for j in range(nb):
        k = bar - nb + 1 + j; ax.plot([j - 0.45, j + 0.45], [D['c'][k] + off] * 2, color='black', lw=2.0); mj = bi == j; dl = sz[mj][sd[mj] > 0].sum() - sz[mj][sd[mj] < 0].sum()
        ax.text(j, hi + pad * 0.9, f'{BS.clock(D["sec"][k])[:8]}\ndelta {dl:+.0f}', ha='center', va='top', fontsize=7.5)
    ax.set_xlim(-0.6, nb - 0.4); ax.set_ylim(lo - pad, hi + pad); ax.set_xticks(range(nb)); ax.set_xticklabels([f'bar {j - nb + 1}' if j < nb - 1 else 'signal' for j in range(nb)], fontsize=8); ax.grid(axis='x', alpha=0)
    ax.set_ylabel('price (shifted)'); ax.set_title(f'footprint, last {nb} bars: volume by price (red = sold at bid, left; blue = bought at ask, right; width scaled to the largest cell)', loc='left', fontsize=10)
    return draw_levels([ax], ax, {k: v for k, v in levels.items() if lo - pad <= v <= hi + pad}, lo - pad, hi + pad)


def chart_close(pid, D, E, bar, off, d, path):
    n = len(D['sec']); a = max(0, n - BACK); x = np.arange(a, n) - (n - 1); o, h, l, c = (D[k][a:] + off for k in ('o', 'h', 'l', 'c'))
    dur = np.maximum(D['dur'][a:], 0.1); dl = 2.0 * D['buy'][a:] - LA.VB; rth = (D['sec'] - D['dur']) >= LA.T(9, 30)
    cvd = np.where(rth, np.cumsum(np.where(rth, 2.0 * D['buy'] - LA.VB, 0.0)), np.nan)[a:]; levels = {k: float(E[k][bar] + off) for k in ALL if np.isfinite(E[k][bar])}
    fig = plt.figure(figsize=(15, 17.5)); gt = fig.add_gridspec(5, 1, height_ratios=[5, 1.1, 1.3, 1.4, 1.5], hspace=0.07, left=0.07, right=0.83, top=0.965, bottom=0.375)
    gb = fig.add_gridspec(1, 1, left=0.07, right=0.83, top=0.315, bottom=0.04); axs = [fig.add_subplot(gt[0])] + [fig.add_subplot(gt[i], sharex=None) for i in range(1, 5)]
    for a_ in axs[1:]:
        a_.sharex(axs[0])
    axf = fig.add_subplot(gb[0]); ax = axs[0]; up = c >= o
    ax.vlines(x, l, h, color='#222', lw=1.0); ax.bar(x[up], (c - o)[up], bottom=o[up], width=0.7, color='white', edgecolor='#222', lw=1.0); ax.bar(x[~up], (o - c)[~up], bottom=c[~up], width=0.7, color='#222', edgecolor='#222', lw=1.0)
    lo, hi = BS.yrange(levels, l, h); ax.set_ylim(lo, hi); off_txt = draw_levels([ax], ax, levels, lo, hi)
    for a_ in axs:
        a_.axvline(0, color='#444', ls='--', lw=0.8)
    ax.set_ylabel('price (shifted)'); ax.set_title(f'{pid}   signal bar ends {BS.clock(D["sec"][-1])} ET   (500-volume bars, last {n - a})', loc='left', fontsize=12, fontweight='bold')
    if off_txt:
        ax.text(0.005, 0.01, textwrap.fill('off-scale: ' + off_txt, 175), transform=ax.transAxes, fontsize=8, va='bottom', bbox=dict(fc='white', ec='#ccc', alpha=0.9))
    axs[1].bar(x, dur, width=0.8, color='#4d6a8a'); axs[1].set_yscale('log'); axs[1].set_ylabel('bar secs (log)')
    axs[2].bar(x, dl, width=0.8, color=np.where(dl >= 0, '#2166ac', '#b2182b')); axs[2].axhline(0, color='#444', lw=0.6); axs[2].set_ylabel('delta / bar\n(buy - sell)')
    rs = LA.roll_delta(D['buy'], LA.N0) * LA.N0 * LA.VB; rc = rs[a:]; ro = np.r_[np.nan, rs[:-1]][a:]; lo_, hi_ = np.fmin(ro, rc), np.fmax(ro, rc)     # 20-bar delta in contracts (= D~ x 10,000), candle = previous -> this bar
    axs[3].bar(x, hi_ - lo_, bottom=lo_, width=0.7, color=np.where(rc >= ro, '#2166ac', '#b2182b')); axs[3].axhline(0, color='#444', lw=0.6); axs[3].set_ylabel('20-bar delta\n(contracts)', fontsize=9)
    for v in (500, -500):
        axs[3].axhline(v, color='#444', ls='--', lw=1.0)
    axs[4].plot(x, cvd, color='#6a3d9a', lw=1.5); axs[4].axhline(0, color='#444', lw=0.6); axs[4].set_ylabel('cumulative delta\n(reset 09:30)'); axs[4].set_xlim(-BACK, 1.5); axs[4].set_xticks(np.arange(-150, 1, 25))
    axs[4].set_xlabel(f'bars back from the signal bar   |   first bar ends {BS.clock(D["sec"][a])} ET, last bar ends {BS.clock(D["sec"][-1])} ET   |   {CVD_NOTE}', fontsize=9)
    for a_ in axs[:4]:
        plt.setp(a_.get_xticklabels(), visible=False)
    footprint_panel(axf, footprint_ticks(d, D, bar), D, bar, off, levels); fig.savefig(path, dpi=80); plt.close(fig)


def hist_axis(axp, base, vs, off, color, label):
    """Horizontal volume-by-price histogram (scaled to its own maximum) at the right edge."""
    axp.barh((base + np.arange(len(vs))) * LA.TICK + off, vs / vs.max(), height=LA.TICK, color=color, alpha=0.55, lw=0, label=label)


def chart_wide(pid, P, M, end_sec, close_s, levels, off, PR, path, flows=()):
    """1-minute close line + high/low band (gap-free minute axis, prior session then today's closed minutes) + at the right edge the developing RTH volume profile (today, up to now) and the prior day's RTH profile."""
    parts = ([P] if P else []) + [M]; ms = np.concatenate([p['msec'] for p in parts]); h = np.concatenate([p['mh'] for p in parts]) + off; l = np.concatenate([p['ml'] for p in parts]) + off
    cl = np.concatenate([p['mc'] for p in parts]) + off; nP = len(P['msec']) if P else 0; x = np.arange(len(ms)) + 1.0; rth = (ms >= LA.T(9, 30)) & (ms < LA.T(16, 0)); xnow = len(ms) + (end_sec - (M['msec'][-1] + 60.0)) / 60.0
    fig = plt.figure(figsize=(17, 11)); ax = fig.add_axes([0.055, 0.37, 0.62, 0.58]); axp = fig.add_axes([0.68, 0.37, 0.14, 0.58], sharey=ax)
    axd = fig.add_axes([0.055, 0.2, 0.62, 0.14], sharex=ax); axs = fig.add_axes([0.055, 0.06, 0.62, 0.12], sharex=ax)   # user 12-09: order flow across both days
    edges = np.flatnonzero(np.diff(np.r_[0, rth.astype(int), 0]))
    for s_, e_ in zip(edges[::2], edges[1::2]):
        ax.axvspan(x[s_] - 1, x[e_ - 1], color='#f0e68c', alpha=0.28, lw=0)
    ax.fill_between(x, l, h, color='#9bb7d4', alpha=0.55, lw=0); ax.plot(x, cl, color='#12263a', lw=1.1)
    if nP:
        ax.axvline(nP + 0.5, color='#666', ls=':', lw=1.0)
    lo, hi = BS.yrange(levels, l, h); ax.set_ylim(lo, hi)
    tm = (M['msec'] >= LA.T(9, 30)) & (M['msec'] < LA.T(16, 0)); tb, tv = LA.volume_profile(M['mh'][tm], M['ml'][tm], M['mv'][tm])
    if tv is not None:
        hist_axis(axp, tb, tv, off, '#1f4e8c', 'today RTH, to now')
    if PR:
        hist_axis(axp, PR['base'], PR['vs'], off, '#e08214', 'prior-day RTH')
    axp.set_xlim(0, 1.05); axp.set_xticks([]); axp.grid(axis='x', alpha=0); plt.setp(axp.get_yticklabels(), visible=False); axp.legend(loc='lower right', fontsize=8); axp.set_title('volume profiles\n(each scaled to its own max)', fontsize=9)
    off_txt = draw_levels([ax, axp], axp, levels, lo, hi)
    xb = 0.0
    for ip, (part, Dx) in enumerate(zip(parts, flows if flows else [None] * len(parts))):      # 500-volume bars of each session placed on the minute axis (a bar sits at the minute it closed in)
        if Dx is not None and len(Dx['sec']):
            rd = pd.Series(2.0 * np.asarray(Dx['buy'], float) - LA.VB).rolling(20).sum().to_numpy(); keep = (Dx['sec'] >= LA.T(9, 30)) if (nP and ip == 0) else np.ones(len(Dx['sec']), bool)   # prior session from its 09:30 (as the price panel); today from 18:00
            xx = xb + np.searchsorted(part['msec'] + 60.0, Dx['sec'][keep], 'right') + 0.5
            axd.plot(xx, rd[keep], color='#5b2a86', lw=0.7); axs.plot(xx, np.maximum(Dx['dur'][keep], 0.1), color='#4a6a8a', lw=0.5)
        xb += len(part['msec'])
    for yv in (500, -500):
        axd.axhline(yv, color='#888', ls='--', lw=0.8)
    axd.axhline(0, color='#bbb', lw=0.6); axd.set_ylabel('20-bar delta\n(contracts)', fontsize=9); axs.set_yscale('log'); axs.set_ylabel('500V bar\nseconds (log)', fontsize=9)
    for a_ in (axd, axs):
        a_.axvline(xnow, color='#444', ls='--', lw=0.8)
        if nP:
            a_.axvline(nP + 0.5, color='#666', ls=':', lw=1.0)
    plt.setp(ax.get_xticklabels(), visible=False); plt.setp(axd.get_xticklabels(), visible=False)
    ax.axvline(xnow, color='#444', ls='--', lw=0.8); ax.scatter([xnow], [close_s], s=45, color='#d62728', zorder=5, label='now (signal close)'); ax.legend(loc='upper left', fontsize=9)
    ticks = [(x[i], BS.clock(ms[i])[:5]) for i in range(len(ms)) if int(ms[i]) % 60 == 0 and ((1080 + int(ms[i]) // 60) % 1440) % 180 == 0]
    axs.set_xticks([t[0] for t in ticks]); axs.set_xticklabels([t[1] for t in ticks]); ax.set_xlim(x[0] - 5, xnow + 12); ax.set_ylabel('price (shifted)')
    axs.set_xlabel('ET clock (gap-free minute axis; dotted line = break between sessions; shaded = regular hours)' if nP else 'ET clock (gap-free minute axis; shaded = regular hours; contract roll: prior session omitted)')
    ax.set_title(f'{pid}   context to the signal bar, ends {BS.clock(end_sec)} ET   (1-minute bars)', loc='left', fontsize=12, fontweight='bold')
    if off_txt:
        ax.text(0.005, 0.01, textwrap.fill('off-scale: ' + off_txt, 175), transform=ax.transAxes, fontsize=8, va='bottom', bbox=dict(fc='white', ec='#ccc', alpha=0.9))
    fig.savefig(path, dpi=80); plt.close(fig)


def atr15(M, end):
    """14-bar simple ATR (LA.atr14) of 15-minute bars built from the 1-minute bars in M (already cut at the signal bar's end); only CLOSED 15-minute buckets, last value; None if fewer than 14."""
    b = np.floor(M['msec'] / 900.0).astype(int); u, st = np.unique(b, return_index=True); en = np.r_[st[1:], len(b)]; keep = (u + 1) * 900.0 <= end + 1e-6       # closed = the quarter hour ended by the signal bar's end
    mh = np.array([M['mh'][i:j].max() for i, j in zip(st, en)])[keep]; ml = np.array([M['ml'][i:j].min() for i, j in zip(st, en)])[keep]; mc = M['mc'][en - 1][keep]; a = LA.atr14(mh, ml, mc)
    return float(a[-1]) if len(a) and np.isfinite(a[-1]) else None


def rel_volume(CTX, d, M, end):
    """Cumulative volume since the 18:00 open up to `end` (minutes closed by then) vs the same clock time in the prior 20 sessions (prior dates only): percentile (ties half), (today - mean) / sd (ddof 1).
    A session whose overnight minutes are mostly missing (contract-roll filter) is dropped from the reference; today incomplete -> None."""
    cum = lambda X: (float(X['mv'][(X['msec'] + 60.0) <= end + 1e-6].sum()), int(((X['msec'] + 60.0) <= end + 1e-6).sum()))  # noqa: E731
    today, nt = cum(M); days = CTX['days']; i = days.index(d); ref = [v for v, n in (cum(CTX['mins'][p]) for p in days[max(0, i - BS.ADR_N):i]) if n >= 0.9 * end / 60.0]
    if nt < 0.9 * end / 60.0 or len(ref) < 10:
        return dict(rvol_pct=None, vol_sd=None, rvol_ref_n=len(ref))
    r = np.array(ref); return dict(rvol_pct=round(100 * float((r < today).mean() + 0.5 * (r == today).mean()), 1), vol_sd=round((today - r.mean()) / r.std(ddof=1), 2), rvol_ref_n=len(ref))


def candidates(CTX):
    """Stream the build window day by day (no pool); drop dates used in rounds 1-2; returns the candidate table (one row per touched level x side x bar)."""
    used = {v['date'] for f in USED for v in json.load(open(f)).values()}; rows = []
    for d in CTX['days']:
        if d not in used and LA.BUILD[0] <= d <= LA.BUILD[1]:
            rows += scan_day(CTX, d)
    return pd.DataFrame(rows).sort_values(['date', 'bar', 'level', 'side']).reset_index(drop=True), used


def main():
    t0 = time.time(); CTX = LA.build_ctx(LA.BUILD); C, used = candidates(CTX); print(f'candidates {len(C)} on {C.date.nunique()} dates ({len(used)} dates excluded), {time.time() - t0:.0f}s', flush=True)
    S = C.sample(frac=1.0, random_state=SEED).drop_duplicates('date').head(NPICK).sort_values('date').reset_index(drop=True); assert len(S) == NPICK
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    for b in range(NPICK // BATCH):
        os.makedirs(os.path.join(OUT, f'batch{b + 1}'))
    os.makedirs(os.path.dirname(KEY), exist_ok=True); facts, key = {}, {}
    for k, r in S.iterrows():
        pid = f'U{k + 1:03d}'; d, bar, end = r.date, int(r.bar), float(r.end_sec); rng = np.random.default_rng(SEED + k + 1); off = 0.25 * int(rng.integers(-12000, 12001)); bdir = os.path.join(OUT, f'batch{k // BATCH + 1}')
        D, M = BS.causal_view(CTX, d, bar, end); assert len(D['sec']) == bar + 1 and abs(D['sec'][-1] - end) < 1e-6 and M['msec'].max() + 60 <= end + 1e-6
        LV = LA.day_levels(D, M, *CTX['pd'][d], *CTX['va'][d]); sig = float(LA.day_sigma(D, M)[bar]); P = BS.prior_minutes(CTX, d); PR = pd_profile(prior_rth(CTX, d)); E = all_levels(D, M, LV, PR)
        assert abs(sig - r.sigma) < 1e-6 and abs(D['c'][-1] - r.close) < 1e-9 and abs(E[r.level][bar] - r.lvl) < 1e-9      # the cut view reproduces the scanned touch exactly
        levels = {k_: float(E[k_][bar] + off) for k_ in ALL if np.isfinite(E[k_][bar])}; close_s = float(D['c'][-1] + off)
        chart_close(pid, D, E, bar, off, d, os.path.join(bdir, f'{pid.lower()}_close.png')); days_ = CTX['days']; Dp = LA.prep_day(CTX, days_[days_.index(d) - 1])[0] if P is not None else None
        chart_wide(pid, P, M, end, close_s, levels, off, PR, os.path.join(bdir, f'{pid.lower()}_wide.png'), flows=([Dp] if P is not None else []) + [D])
        rth = (D['sec'] - D['dur']) >= LA.T(9, 30); rr = float(D['h'][rth].max() - D['l'][rth].min()); sr = float(D['h'].max() - D['l'].min()); a20 = BS.adr20(CTX, d)
        facts.setdefault(f'batch{k // BATCH + 1}', {})[pid] = dict(et_time=BS.clock(end), minutes_since_0930=round((end - LA.T(9, 30)) / 60.0, 1), signal_close=close_s, levels={LABEL[k_]: round(v, 2) for k_, v in levels.items()},
            sigma_1min_atr14_pts=round(sig, 2), rth_range_so_far_pts=round(rr, 2), session_range_so_far_pts=round(sr, 2), adr20_pts=None if np.isnan(a20) else round(a20, 1),
            rth_range_pct_of_adr20=None if np.isnan(a20) else round(100 * rr / a20, 1), atr15_pts=None if (a15 := atr15(M, end)) is None else round(a15, 2), **rel_volume(CTX, d, M, end))
        key[pid] = dict(date=d, bar=bar, end_sec=end, offset=off, level=r.level, side=int(r.side), level_true=float(r.lvl), close_true=float(r.close), sigma=float(r.sigma), prior_session_drawn=P is not None)
        print(pid, BS.clock(end), f'off {off:+.2f}', r.level, int(r.side), f'{time.time() - t0:.0f}s', flush=True)
    for b, f in facts.items():
        json.dump(f, open(os.path.join(OUT, b, 'facts.json'), 'w'), indent=1)
    json.dump(key, open(KEY, 'w'), indent=1); K = pd.DataFrame(key).T
    print('candidates by level/side:\n', C.groupby(['level', 'side']).size().unstack(fill_value=0).to_string(), '\npicked by level/side:\n', K.groupby(['level', 'side']).size().unstack(fill_value=0).to_string())
    print(f'done {time.time() - t0:.0f}s -> {OUT}, key -> {KEY}')


if __name__ == '__main__':
    main()
