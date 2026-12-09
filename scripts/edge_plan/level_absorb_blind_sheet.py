"""Blind chart set (30 picks x 2 PNGs + facts.json) of the level_absorb.py SIGNAL rows, for an outside reviewer to call trades on: NO outcome information.
Causality: every array is cut at the signal bar (500V bars [:bar+1], minutes closed by the bar's end) the moment it leaves the loader; nothing later is plotted or computed.
Blinding: no dates / weekdays anywhere, one random price offset per pick (same on both charts), the rule's side / stop / level / target only in the KEY (outside the repo).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/level_absorb_blind_sheet.py"""
import json
import os
import sys
import time

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_absorb as LA  # noqa: E402  (loaders, day_levels, roll_delta, atr_at: reused, not reimplemented)

REPO = LA.REPO; AUDIT = os.path.join(LA.OUTD, 'audit_dry.parquet'); TOUCH = os.environ.get('SHEET') == 'touch'      # round 2 (user 12-09 'be tested on the spec'): random in-window level touches, not only the rule's fires
OUT = os.path.join(REPO, 'scratch', 'neon_blind2' if TOUCH else 'neon_blind')
KEY = '/tmp/claude-1000/-home-mmoniz-trading-journal/d0a9f375-0f13-4292-b416-9c760c585f02/scratchpad/' + ('neon_key2.json' if TOUCH else 'neon_key.json')
NPICK, SEED, BACK, ADR_N = 30, 20261209, 150, 20
LABEL = {'ib_h': 'IB high', 'ib_l': 'IB low', 'pd_h': 'PD high', 'pd_l': 'PD low', 'pd_mid': 'PD mid', 'pw_vah': 'PW VAH', 'pw_val': 'PW VAL', 'vwap_rth': 'RTH VWAP', 'vwap_day': 'Day VWAP'}
COLOR = {'ib_h': '#1b7837', 'ib_l': '#1b7837', 'pd_h': '#b2182b', 'pd_l': '#b2182b', 'pd_mid': '#8c510a', 'pw_vah': '#5e3c99', 'pw_val': '#5e3c99', 'vwap_rth': '#0868ac', 'vwap_day': '#d95f0e'}
STYLE = {'ib_h': '-', 'ib_l': '-', 'pd_h': '-', 'pd_l': '-', 'pd_mid': ':', 'pw_vah': '--', 'pw_val': '--', 'vwap_rth': '-.', 'vwap_day': '-.'}
plt.rcParams.update({'font.size': 10, 'axes.facecolor': 'white', 'figure.facecolor': 'white', 'savefig.facecolor': 'white', 'axes.grid': True, 'grid.alpha': 0.25})


def clock(sec):
    """ET clock string HH:MM:SS of seconds since the 18:00 ET session open."""
    s = int(np.floor(sec)) + 18 * 3600; s %= 86400; return f'{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}'


def pick_rows():
    A = pd.read_parquet(AUDIT)
    if TOUCH:
        used = {v['date'] for v in json.load(open(KEY.replace('neon_key2', 'neon_key'))).values()}
        S = A[~A.reason.isin(['M_LT_50', 'OUT_OF_WINDOW', 'BLACKOUT', 'NO_FEATURE']) & ~A.date.isin(used)].sort_values(['date', 'bar'])
        S = S.sample(frac=1.0, random_state=SEED + 2).drop_duplicates('date').head(40)
    else:
        S = A[A.reason == 'SIGNAL'].sort_values(['date', 'bar']); S = S.sample(frac=1.0, random_state=SEED).drop_duplicates('date').head(NPICK)
    return S.sort_values('date').reset_index(drop=True)


def causal_view(CTX, d, bar, end_sec):
    """The ONLY reader of a day's arrays: returns bars [:bar+1] and the minutes closed by `end_sec` (a minute starting at msec closes at msec + 60)."""
    D = {k: v[:bar + 1].copy() for k, v in CTX['bars'][d].items()}; M0 = CTX['mins'][d]; keep = (M0['msec'] + 60.0) <= end_sec + 1e-6
    M = {k: v[keep].copy() for k, v in M0.items()}; return D, M


def adr20(CTX, d):
    """Mean RTH high-low of the 20 trade dates BEFORE d (whole prior sessions only); NaN when fewer than 20 exist."""
    days = CTX['days']; i = days.index(d)
    if i < ADR_N:
        return np.nan
    r = []
    for p in days[i - ADR_N:i]:
        M = CTX['mins'][p]; m = (M['msec'] >= LA.T(9, 30)) & (M['msec'] < LA.T(16, 0))
        if m.any():   # a prior date with no cash minutes (holiday / data gap) is skipped
            r.append(M['mh'][m].max() - M['ml'][m].min())
    return float(np.mean(r))


def prior_minutes(CTX, d):
    """1-minute bars of the previous trade date from its 09:30 on (same contract as today only when today's PD levels exist, i.e. no roll); None otherwise."""
    days = CTX['days']; i = days.index(d)
    if i == 0 or not np.isfinite(CTX['pd'][d][0]) or (pd.Timestamp(d) - pd.Timestamp(days[i - 1])).days > 4:
        return None
    M = CTX['mins'][days[i - 1]]; m = M['msec'] >= LA.T(9, 30); return {k: v[m].copy() for k, v in M.items()}


def spread_labels(ys, lo, hi, gap):
    """Anti-overlap label y positions (sorted ascending, pushed up then back down inside [lo, hi])."""
    order = np.argsort(ys); p = np.array(ys, float)[order].copy()
    for i in range(1, len(p)):
        p[i] = max(p[i], p[i - 1] + gap)
    if len(p) and p[-1] > hi:
        p[-1] = hi
        for i in range(len(p) - 2, -1, -1):
            p[i] = min(p[i], p[i + 1] - gap)
    out = np.empty(len(p)); out[order] = p; return out


def draw_levels(ax, levels, lo, hi, xmax):
    """Horizontal level lines (shifted values) that fit the y-range, labelled at the right; the rest listed as off-scale. Returns the off-scale text."""
    vis = {k: v for k, v in levels.items() if lo <= v <= hi}; off = [f'{LABEL[k]} {v:.2f} ({"above" if v > hi else "below"})' for k, v in levels.items() if k not in vis]
    for k, v in vis.items():
        ax.axhline(v, color=COLOR[k], ls=STYLE[k], lw=1.1, alpha=0.9)
    if vis:
        ks = list(vis); yy = spread_labels([vis[k] for k in ks], lo, hi, 0.032 * (hi - lo))
        for k, y in zip(ks, yy):
            ax.annotate(f'{LABEL[k]} {vis[k]:.2f}', xy=(1.0, vis[k]), xycoords=('axes fraction', 'data'), xytext=(1.01, y), textcoords=('axes fraction', 'data'), color=COLOR[k], fontsize=9.5,
                        va='center', annotation_clip=False, arrowprops=dict(arrowstyle='-', color=COLOR[k], lw=0.6, shrinkA=0, shrinkB=0))
    return '; '.join(off)


def yrange(levels, lows, highs):
    """y-limits: the price range padded 12%, widened to take in levels within 0.6 of the range outside it."""
    pl, ph = float(np.min(lows)), float(np.max(highs)); rg = max(ph - pl, 1.0); lo, hi = pl - 0.12 * rg, ph + 0.12 * rg
    for v in levels.values():
        if pl - 0.6 * rg <= v <= ph + 0.6 * rg:
            lo, hi = min(lo, v - 0.05 * rg), max(hi, v + 0.05 * rg)
    return lo, hi


def chart_close(pid, D, LV, bar, off, path):
    n = len(D['sec']); a = max(0, n - BACK); x = np.arange(a, n) - (n - 1); o, h, l, c = (D[k][a:] + off for k in ('o', 'h', 'l', 'c'))
    dur = np.maximum(D['dur'][a:], 0.1); dl = 2.0 * D['buy'][a:] - LA.VB; dt = LA.roll_delta(D['buy'], LA.N0)[a:]
    levels = {k: float(LV[k][bar] + off) for k in LA.NAMES if np.isfinite(LV[k][bar])}
    fig, axs = plt.subplots(4, 1, figsize=(15, 11.5), sharex=True, gridspec_kw=dict(height_ratios=[5, 1.3, 1.5, 1.6], hspace=0.07)); fig.subplots_adjust(left=0.07, right=0.85, top=0.93, bottom=0.07)
    ax = axs[0]; up = c >= o
    ax.vlines(x, l, h, color='#222', lw=1.0); ax.bar(x[up], (c - o)[up], bottom=o[up], width=0.7, color='white', edgecolor='#222', lw=1.0); ax.bar(x[~up], (o - c)[~up], bottom=c[~up], width=0.7, color='#222', edgecolor='#222', lw=1.0)
    lo, hi = yrange(levels, l, h); ax.set_ylim(lo, hi); off_txt = draw_levels(ax, levels, lo, hi, 0)
    for a_ in axs:
        a_.axvline(0, color='#444', ls='--', lw=0.8)
    ax.set_ylabel('price (shifted)'); ax.set_title(f'{pid}   signal bar ends {clock(D["sec"][-1])} ET   (500-volume bars, last {n - a})', loc='left', fontsize=12, fontweight='bold')
    if off_txt:
        ax.text(0.005, 0.01, 'off-scale: ' + off_txt, transform=ax.transAxes, fontsize=9, va='bottom', bbox=dict(fc='white', ec='#ccc', alpha=0.9))
    axs[1].bar(x, dur, width=0.8, color='#4d6a8a'); axs[1].set_yscale('log'); axs[1].set_ylabel('bar secs (log)')
    axs[2].bar(x, dl, width=0.8, color=np.where(dl >= 0, '#2166ac', '#b2182b')); axs[2].axhline(0, color='#444', lw=0.6); axs[2].set_ylabel('delta / bar\n(buy - sell)')
    axs[3].plot(x, dt, color='#222', lw=1.4); axs[3].axhline(0, color='#444', lw=0.6)
    for v in (0.05, -0.05):
        axs[3].axhline(v, color='#888', ls='--', lw=1.0)
    axs[3].set_ylabel('D~ (20 bars)'); axs[3].set_xlim(-BACK, 1.5); axs[3].set_xticks(np.arange(-150, 1, 25)); axs[3].set_xlabel(f'bars back from the signal bar   |   first bar ends {clock(D["sec"][a])} ET, last bar ends {clock(D["sec"][-1])} ET')
    fig.savefig(path, dpi=90); plt.close(fig)


def chart_wide(pid, P, M, end_sec, close_s, levels, off, path):
    """1-minute close line + high/low band; x = minute index over [prior-session RTH ... today's closed minutes], gap-free; `now` = the signal bar's end time."""
    parts = ([P] if P else []) + [M]; ms = np.concatenate([p['msec'] for p in parts]); h = np.concatenate([p['mh'] for p in parts]) + off; l = np.concatenate([p['ml'] for p in parts]) + off
    cl = np.concatenate([p['mc'] for p in parts]) + off; nP = len(P['msec']) if P else 0; x = np.arange(len(ms)) + 1.0; rth = (ms >= LA.T(9, 30)) & (ms < LA.T(16, 0))
    xnow = len(ms) + (end_sec - (M['msec'][-1] + 60.0)) / 60.0
    fig, ax = plt.subplots(figsize=(16, 7.5)); fig.subplots_adjust(left=0.06, right=0.86, top=0.92, bottom=0.1)
    edges = np.flatnonzero(np.diff(np.r_[0, rth.astype(int), 0]))
    for s_, e_ in zip(edges[::2], edges[1::2]):
        ax.axvspan(x[s_] - 1, x[e_ - 1], color='#f0e68c', alpha=0.28, lw=0)
    ax.fill_between(x, l, h, color='#9bb7d4', alpha=0.55, lw=0, step=None); ax.plot(x, cl, color='#12263a', lw=1.1)
    if nP:
        ax.axvline(nP + 0.5, color='#666', ls=':', lw=1.0)
    lo, hi = yrange(levels, l, h); ax.set_ylim(lo, hi); off_txt = draw_levels(ax, levels, lo, hi, 0)
    ax.axvline(xnow, color='#444', ls='--', lw=0.8); ax.scatter([xnow], [close_s], s=45, color='#d62728', zorder=5, label='now (signal close)'); ax.legend(loc='upper left', fontsize=9)
    ticks = [(x[i], clock(ms[i])[:5]) for i in range(len(ms)) if int(ms[i]) % 60 == 0 and ((1080 + int(ms[i]) // 60) % 1440) % 180 == 0]
    ax.set_xticks([t[0] for t in ticks]); ax.set_xticklabels([t[1] for t in ticks]); ax.set_xlim(x[0] - 5, xnow + 12); ax.set_ylabel('price (shifted)')
    ax.set_xlabel('ET clock (gap-free minute axis; dotted line = break between sessions; shaded = regular hours)' if nP else 'ET clock (gap-free minute axis; shaded = regular hours; contract roll: prior session omitted)')
    ax.set_title(f'{pid}   context to the signal bar, ends {clock(end_sec)} ET   (1-minute bars)', loc='left', fontsize=12, fontweight='bold')
    if off_txt:
        ax.text(0.005, 0.01, 'off-scale: ' + off_txt, transform=ax.transAxes, fontsize=9, va='bottom', bbox=dict(fc='white', ec='#ccc', alpha=0.9))
    fig.savefig(path, dpi=90); plt.close(fig)


def main():
    t0 = time.time(); S = pick_rows(); print(f'{len(S)} picks, {S.date.min()}..{S.date.max()}'); os.makedirs(OUT, exist_ok=True); os.makedirs(os.path.dirname(KEY), exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(('.png', '.json')):
            os.remove(os.path.join(OUT, f))
    CTX = LA.build_ctx(LA.BUILD); facts, key = {}, {}
    for k, r in S.iterrows():
        pid = f'{"T" if TOUCH else "N"}{k + 1:02d}'; d, bar, end = r.date, int(r.bar), float(r.end_sec); rng = np.random.default_rng(SEED + k + 1); off = 0.25 * int(rng.integers(-12000, 12001))
        D, M = causal_view(CTX, d, bar, end); assert len(D['sec']) == bar + 1 and abs(D['sec'][-1] - end) < 1e-6 and M['msec'].max() + 60 <= end + 1e-6
        LV = LA.day_levels(D, M, *CTX['pd'][d], *CTX['va'][d]); sig = float(LA.day_sigma(D, M)[bar]); assert abs(sig - r.sigma) < 1e-6 and abs(D['c'][-1] - r.close) < 1e-9
        levels = {k_: float(LV[k_][bar] + off) for k_ in LA.NAMES if np.isfinite(LV[k_][bar])}; close_s = float(D['c'][-1] + off)
        chart_close(pid, D, LV, bar, off, os.path.join(OUT, f'{pid.lower()}_close.png')); P = prior_minutes(CTX, d)
        chart_wide(pid, P, M, end, close_s, levels, off, os.path.join(OUT, f'{pid.lower()}_wide.png'))
        rth = (D['sec'] - D['dur']) >= LA.T(9, 30); rr = float(D['h'][rth].max() - D['l'][rth].min()); sr = float(D['h'].max() - D['l'].min()); a20 = adr20(CTX, d)
        facts[pid] = dict(et_time=clock(end), minutes_since_0930=round((end - LA.T(9, 30)) / 60.0, 1), signal_close=close_s, levels={k_: round(v, 2) for k_, v in levels.items()}, sigma_1min_atr14_pts=round(sig, 2),
                          rth_range_so_far_pts=round(rr, 2), session_range_so_far_pts=round(sr, 2), adr20_pts=None if np.isnan(a20) else round(a20, 1), rth_range_pct_of_adr20=None if np.isnan(a20) else round(100 * rr / a20, 1))
        tgt = float(np.round((r.close + r.side * LA.TGT_R * r.R) / LA.TICK) * LA.TICK)
        key[pid] = dict(date=d, bar=bar, end_sec=end, offset=off, side=int(r.side), level=r.level, level_true=float(r.lvl), close_true=float(r.close), stop_true=float(r.stop), target_true=tgt, R=float(r.R), sigma=float(r.sigma), prior_session_drawn=P is not None)
        print(pid, clock(end), f'off {off:+.2f}', 'prior' if P else 'NO-PRIOR', f'{time.time() - t0:.0f}s', flush=True)
    json.dump(facts, open(os.path.join(OUT, 'facts.json'), 'w'), indent=1); json.dump(key, open(KEY, 'w'), indent=1); print(f'done {time.time() - t0:.0f}s -> {OUT}, key -> {KEY}')


if __name__ == '__main__':
    main()
