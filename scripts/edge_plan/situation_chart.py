"""Phone-sized picture of one 'shakeout in a quiet grind up' case (NQ + ES + VIX future).

render(nq, es, vx, event, out_png, title=None) writes one 1080x1500 PNG.  Made-up data only in the demo.
Run:  scratch/.venv/bin/python -I -W ignore scratch/worker_charts/situation_chart.py demo
"""
import math
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter, MaxNLocator
from matplotlib.transforms import blended_transform_factory

BG, GRID, TXT, TXT2 = '#0f172a', '#334155', '#e2e8f0', '#94a3b8'
C_PRICE, C_VWAP, C_STOP, C_TGT = '#e2e8f0', '#60a5fa', '#f87171', '#34d399'
C_BAND, C_ES, C_VX = '#fbbf24', '#a78bfa', '#f472b6'
DPI, FIG_W, FIG_H = 200, 5.4, 7.5          # 1080 x 1500 px; 1 pt in the figure ~ 1 css px on a phone
FS_BODY, FS_TICK, FS_TITLE = 13, 11, 14.5
NQ_PT, ES_PT, VX_PT = 0.25, 0.25, 0.05      # point value of one tick
USD_PER_TICK = 0.50                          # one micro contract
MIN_NS = 60 * 10 ** 9


# ---------------------------------------------------------------- helpers
def _frame(df, cols):
    if df is None or len(df) == 0:
        return None
    d = df.sort_values('ns').reset_index(drop=True)
    return d if all(c in d.columns for c in cols) else None


def _fmt_for(step):
    """Number of decimals so that tick labels at this step do not repeat."""
    for d in range(0, 4):
        if abs(round(step, d) - step) < 1e-9:
            return d
    return 3


def _style_axis(ax, pt_label, ylo, yhi, show_time):
    ax.set_facecolor(BG)
    for s in ax.spines.values():
        s.set_color(GRID)
        s.set_linewidth(0.6)
    ax.grid(True, color=GRID, linewidth=0.5, alpha=0.9)
    ax.set_axisbelow(True)
    ax.set_ylim(ylo, yhi)
    loc = MaxNLocator(nbins=4, steps=[1, 2, 2.5, 5, 10])
    ax.yaxis.set_major_locator(loc)
    ticks = loc.tick_values(ylo, yhi)
    dec = _fmt_for(ticks[1] - ticks[0]) if len(ticks) > 1 else 0
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _p: f'{v:,.{dec}f}'))
    ax.tick_params(axis='y', colors=TXT2, labelsize=FS_TICK, length=2, width=0.5, pad=2)
    ax.tick_params(axis='x', colors=TXT2, labelsize=FS_TICK, length=2, width=0.5,
                   labelbottom=show_time)
    ax.text(0.012, 0.965, pt_label, transform=ax.transAxes, ha='left', va='top', color=TXT2,
            fontsize=FS_TICK + 1, bbox=dict(boxstyle='round,pad=0.2', fc=BG, ec='none', alpha=0.8))


def _pad_limits(lo, hi, frac=0.07):
    r = max(hi - lo, 1e-9)
    return lo - frac * r, hi + frac * r


def _edge_labels(fig, ax, items):
    """Labels in the right margin.  items: (y_data, text, colour).  Each gets a short coloured mark
    next to it; labels are pushed apart if they would overlap and joined to their line by a thin leader."""
    if not items:
        return
    trans = blended_transform_factory(ax.transAxes, ax.transData)
    to_pt = 72.0 / DPI
    rows = []
    for y, text, col in items:
        ypt = ax.transData.transform((0, y))[1] * to_pt
        h = (text.count('\n') + 1) * FS_BODY * 1.22
        rows.append([ypt, h, y, text, col, ypt])
    rows.sort(key=lambda r: r[0])
    for i in range(1, len(rows)):                       # push up
        need = rows[i - 1][5] + (rows[i - 1][1] + rows[i][1]) / 2 + 2
        if rows[i][5] < need:
            rows[i][5] = need
    top = ax.transAxes.transform((0, 1))[1] * to_pt
    bot = ax.transAxes.transform((0, 0))[1] * to_pt
    if rows[-1][5] + rows[-1][1] / 2 > top:             # shift whole stack down if it left the panel
        rows[-1][5] = top - rows[-1][1] / 2
        for i in range(len(rows) - 2, -1, -1):
            lim = rows[i + 1][5] - (rows[i + 1][1] + rows[i][1]) / 2 - 2
            rows[i][5] = min(rows[i][5], lim)
    for ypt, h, y, text, col, ylab in rows:
        ylab_data = ax.transData.inverted().transform((0, ylab / to_pt))[1]
        ax.plot([1.0, 1.018, 1.034], [y, ylab_data, ylab_data], transform=trans, color=col,
                lw=1.4, clip_on=False, solid_capstyle='butt')
        ax.text(1.046, ylab_data, text, transform=trans, ha='left', va='center', color=TXT,
                fontsize=FS_BODY, linespacing=1.12, clip_on=False)


def _band(ax, xa, xb):
    ax.axvspan(xa, xb, facecolor=C_BAND, alpha=0.12, edgecolor='none', zorder=1)


def _hline(ax, y, col, x0, x1, lw=1.0):
    ax.plot([x0, x1], [y, y], color=col, lw=lw, ls=(0, (4, 3)), zorder=2)


def _nearest_idx(ns_arr, ns):
    return int(np.argmin(np.abs(ns_arr - ns)))


def _exit_info(n, event, i_e):
    """Index of the exit bar and exit price (ticks).  event['ns_x'] (optional) pins the exit bar."""
    entry, risk, pnl, why = event['entry'], event['risk'], event['pnl'], event.get('pnl_why', 'time')
    exit_px = entry + pnl
    hi, lo, cl, ns = n['high'].to_numpy(), n['low'].to_numpy(), n['close'].to_numpy(), n['ns'].to_numpy()
    if event.get('ns_x') is not None:
        return _nearest_idx(ns, event['ns_x']), exit_px
    idx = None
    if why == 'target':
        w = np.where(hi[i_e:] >= entry + 2 * risk)[0]
        idx = i_e + int(w[0]) if len(w) else None
    elif why == 'stop':
        w = np.where(lo[i_e:] <= event['stop'])[0]
        idx = i_e + int(w[0]) if len(w) else None
    if idx is None:                                     # time exit (or no touch found): close nearest to the result
        after = np.arange(i_e + 1, len(cl))
        if len(after) == 0:
            return i_e, exit_px
        d = np.abs(cl[after] - exit_px)
        idx = int(after[np.where(d == d.min())[0][-1]])
    return idx, exit_px


def _arm_text(event):
    arm = event.get('arm')
    a = 'others refused the dip' if arm == 'refused' else 'others joined the dip'
    v = event.get('value_up', float('nan'))
    if v is None or (isinstance(v, float) and math.isnan(v)):
        vt = 'value migration not read'
    else:
        vt = 'value migrating up' if v >= 0.5 else 'value not migrating up'
    return f'{a} · {vt}'


def _result_text(event):
    why = {'target': 'out at target', 'stop': 'out at stop', 'time': 'out on the clock'}.get(
        event.get('pnl_why'), 'out')
    pts = event['pnl'] * NQ_PT
    usd = (event['pnl'] - event.get('cost_ticks', 0)) * USD_PER_TICK          # one micro contract, after the round-trip cost when one is given
    sg, su = ('+' if pts >= 0 else '-'), ('+' if usd >= 0 else '-')
    return f'{why}:\n{sg}{abs(pts):.1f} pts, {su}${abs(usd):,.0f}' + (' after costs' if event.get('cost_ticks') else '')


def _place_result(ax, x, y, text, box, up, line_xy, hlines):
    """Put the result label where it covers the least: tries above/below, near/far, scores overlap with the
    price line and the stop/target lines (display-space estimate)."""
    to_px = DPI / 72.0
    px, py = ax.transData.transform((x, y))
    pts = ax.transData.transform(line_xy)
    hl = [ax.transData.transform((0, h))[1] for h in hlines]
    lines = text.split('\n')
    w = max(len(t) for t in lines) * FS_BODY * 0.62 * to_px
    h = len(lines) * FS_BODY * 1.3 * to_px
    pad = 8 * to_px
    best = None
    for dy in ((12, 28, 46, -12, -28, -46) if up else (-12, -28, -46, 12, 28, 46)):
        x_r, y0 = px - 9 * to_px, py + dy * to_px - (0 if dy > 0 else h)
        sc = 0
        inside = ((pts[:, 0] > x_r - w - pad) & (pts[:, 0] < x_r + pad) & (pts[:, 1] > y0 - pad) & (pts[:, 1] < y0 + h + pad)).sum()
        sc += inside + 40 * sum(1 for v in hl if y0 - pad < v < y0 + h + pad)
        if y0 + h > ax.transAxes.transform((0, 1))[1] or y0 < ax.transAxes.transform((0, 0))[1]:
            sc += 1000
        if best is None or sc < best[0]:
            best = (sc, dy)
    dy = best[1]
    ax.annotate(text, (x, y), xytext=(-9, dy), textcoords='offset points', ha='right',
                va='bottom' if dy > 0 else 'top', color=TXT, fontsize=FS_BODY, linespacing=1.12, bbox=box,
                zorder=7, arrowprops=dict(arrowstyle='-', color=TXT2, lw=0.7, shrinkA=0, shrinkB=4) if abs(dy) > 14 else None)


# ---------------------------------------------------------------- the picture
def render(nq, es, vx, event, out_png, title=None):
    """nq: one-minute bars of one cash session (ns, et, open, high, low, close in integer ticks, vwap in ticks).
    es: ns, et, high, low, close (ticks of 0.25).  vx: ns, high, low, close (ticks of 0.05).  es / vx may be None.
    event: ns_k (flush start bar), ns_j (reclaim bar), ns_e (entry bar), entry, stop, risk (ticks), pnl (ticks),
    pnl_why ('target'|'stop'|'time'), arm ('refused'|'joined'), value_up (1.0/0.0/nan), trade_date;
    optional ns_x pins the exit bar (otherwise found from the bars; a timed exit is only a best guess).
    Long trade assumed.  Writes one PNG (1080 x 1500)."""
    n = nq.sort_values('ns').reset_index(drop=True)
    ns = n['ns'].to_numpy()
    i_k, i_j, i_e = (_nearest_idx(ns, event[k]) for k in ('ns_k', 'ns_j', 'ns_e'))
    ns_k = int(ns[i_k])
    et_k = float(n['et'].iloc[i_k])

    def xs(a):                                           # New York minute of the day, from the bar start stamps
        return et_k + (np.asarray(a, dtype='int64') - ns_k) / MIN_NS

    i_x, exit_px = _exit_info(n, event, i_e)
    x_k, x_j, x_e, x_x = float(xs(ns[i_k])), float(xs(ns[i_j])), float(xs(ns[i_e])), float(xs(ns[i_x]))
    x_all = xs(ns)
    x0 = max(x_k - 45, float(x_all.min()))
    x1 = min(max(x_x, x_e + 90) + 4, float(x_all.max()) + 1)
    entry, stop, risk = float(event['entry']), float(event['stop']), float(event['risk'])
    target = entry + 2 * risk
    why = event.get('pnl_why')

    fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=DPI, facecolor=BG)
    gs = fig.add_gridspec(3, 1, height_ratios=[6, 2, 2], left=0.125, right=0.665, top=0.858,
                          bottom=0.075, hspace=0.10)
    ax1 = fig.add_subplot(gs[0])
    ax2 = fig.add_subplot(gs[1], sharex=ax1)
    ax3 = fig.add_subplot(gs[2], sharex=ax1)

    # ---- panel 1: NQ
    m = (x_all >= x0) & (x_all <= x1)
    xw = x_all[m]
    cl, hi, lo = (n[c].to_numpy()[m] * NQ_PT for c in ('close', 'high', 'low'))
    vw = n['vwap'].to_numpy()[m] * NQ_PT
    lo_y, hi_y = _pad_limits(min(lo.min(), stop * NQ_PT, vw.min()),
                             max(hi.max(), target * NQ_PT, vw.max()), 0.14)
    up = exit_px >= entry
    room = 0.16 * (hi_y - lo_y)                          # headroom for the result label on the exit side
    lo_y, hi_y = (lo_y, hi_y + room) if up else (lo_y - room, hi_y)
    _style_axis(ax1, 'NQ, points', lo_y, hi_y, False)
    _band(ax1, x_k, x_j + 1)
    ax1.fill_between(xw + 0.5, lo, hi, color=C_PRICE, alpha=0.13, lw=0, zorder=2)
    ax1.plot(xw + 0.5, vw, color=C_VWAP, lw=1.1, zorder=3)
    ax1.plot(xw + 0.5, cl, color=C_PRICE, lw=1.4, zorder=4)
    _hline(ax1, stop * NQ_PT, C_STOP, x0, x1)
    _hline(ax1, target * NQ_PT, C_TGT, x0, x1)
    ax1.plot([x_e + 0.5], [entry * NQ_PT], 'o', ms=7, mfc=C_PRICE, mec=BG, mew=1.3, zorder=6, clip_on=False)
    ax1.plot([x_x + 0.5], [exit_px * NQ_PT], 'D', ms=7, mfc=C_PRICE, mec=BG, mew=1.3, zorder=6, clip_on=False)
    box = dict(boxstyle='round,pad=0.25', fc=BG, ec='none', alpha=0.82)
    ax1.annotate('in', (x_e + 0.5, entry * NQ_PT), xytext=(9, -4 if up else 4), textcoords='offset points',
                 ha='left', va='top' if up else 'bottom', color=TXT, fontsize=FS_BODY, bbox=box, zorder=7)
    # the full result goes in the header (a floating box near the exit ran off the canvas on real sessions); only a short tag sits at the exit
    ax1.annotate('out', (x_x + 0.5, exit_px * NQ_PT), xytext=(9, 4 if up else -4), textcoords='offset points',
                 ha='left', va='bottom' if up else 'top', color=TXT, fontsize=FS_BODY, bbox=box, zorder=7)
    vw_end = vw[-1]
    _edge_labels(fig, ax1, [(vw_end, "day's average\nprice (VWAP)", C_VWAP),
                            (stop * NQ_PT, 'wrong here', C_STOP),
                            (target * NQ_PT, 'target\n(2x the risk)', C_TGT)])

    # ---- panels 2 and 3: ES and the VIX future
    def side(ax, df, ptv, col, lab, look_min, use_low, pt_label):
        d = _frame(df, ['ns', 'close', 'high', 'low'])
        ref = None
        if d is not None:
            dx = xs(d['ns'].to_numpy())
            mm = (dx >= x0) & (dx <= x1)
            pre = d[(d['ns'] >= ns_k - look_min * MIN_NS) & (d['ns'] < ns_k)]
            if len(pre):
                ref = (pre['low'].min() if use_low else pre['high'].max()) * ptv
            yy = d['close'].to_numpy()[mm] * ptv
            if mm.sum() == 0:
                d = None
        if d is None:
            _style_axis(ax, pt_label, 0, 1, False)
            _band(ax, x_k, x_j + 1)
            ax.set_yticks([])
            ax.text(0.5, 0.5, 'no data for this case', transform=ax.transAxes, ha='center', va='center',
                    color=TXT2, fontsize=FS_BODY)
            return
        vals = [yy.min(), yy.max()] + ([ref] if ref is not None else [])
        lo_, hi_ = _pad_limits(min(vals), max(vals), 0.12)
        hi_ += 0.30 * (hi_ - lo_)                      # headroom for the panel tag
        _style_axis(ax, pt_label, lo_, hi_, False)
        _band(ax, x_k, x_j + 1)
        ax.plot(dx[mm] + 0.5, yy, color=col, lw=1.4, zorder=4)
        if ref is not None:
            _hline(ax, ref, TXT2, x0, x1)
            _edge_labels(fig, ax, [(ref, lab, col)])
        else:
            _edge_labels(fig, ax, [])

    side(ax2, es, ES_PT, C_ES, 'ES low of\nthe hour before', 60, True, 'ES, points')
    side(ax3, vx, VX_PT, C_VX, 'VIX-future high\nof the half\nhour before', 30, False, 'VIX future, points')

    # ---- time axis (bottom panel only), New York clock
    ax1.set_xlim(x0, x1)
    step = next(s for s in (15, 30, 60, 120, 240) if (x1 - x0) / s <= 5.5)
    t0 = math.ceil(x0 / step) * step
    ticks = np.arange(t0, x1, step)
    ax3.set_xticks(ticks)
    ax3.set_xticklabels([f'{int(t) // 60 % 24:02d}:{int(t) % 60:02d}' for t in ticks])
    ax3.tick_params(axis='x', labelbottom=True, labelsize=FS_TICK + 1)
    ax3.set_xlabel('New York time', color=TXT2, fontsize=FS_TICK + 1, labelpad=3)

    # ---- title
    if title is None:
        title = f"{str(event.get('trade_date', ''))[:10]}: shakeout in a quiet grind up\n{_arm_text(event)}"
    lines = title.split('\n')[:2]
    fig.text(0.04, 0.972, lines[0], color=TXT, fontsize=FS_TITLE, fontweight='bold', ha='left', va='top')
    if len(lines) > 1:
        fig.text(0.04, 0.932, lines[1], color=TXT2, fontsize=FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.899, _result_text(event).replace('\n', ' '), color=TXT, fontsize=FS_BODY, ha='left', va='top')

    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    fig.savefig(out_png, dpi=DPI, facecolor=BG)
    plt.close(fig)
    return out_png


# ---------------------------------------------------------------- demo (made-up data only)
def _made_up_case(seed, date, fs, dip, post, why_want, arm, hold=120):
    """One made-up cash session (09:30-15:59) with a flush at minute-of-day fs; returns nq, es, vx, event."""
    rng = np.random.default_rng(seed)
    ets = np.arange(570, 960)
    n = len(ets)
    t0 = pd.Timestamp(date + ' 09:30', tz='America/New_York').tz_convert('UTC')
    ns = t0.value + (ets - 570).astype('int64') * MIN_NS
    k = fs - 570
    steps = rng.normal(0.9, 1.9, n)                               # quiet grind up
    steps[k:k + 10] += -dip / 10.0                                # the flush
    steps[k + 10:k + 16] += dip * 1.15 / 6.0                      # the reclaim
    steps[k + 17:] += post
    c = 80000 + np.cumsum(np.rint(steps)).astype('int64')
    o = np.r_[80000, c[:-1]]
    h = np.maximum(o, c) + np.rint(np.abs(rng.normal(0, 1.4, n))).astype('int64')
    l = np.minimum(o, c) - np.rint(np.abs(rng.normal(0, 1.4, n))).astype('int64')
    vol = rng.lognormal(3, 0.5, n)
    vwap = np.cumsum((h + l + c) / 3.0 * vol) / np.cumsum(vol)
    nq = pd.DataFrame(dict(ns=ns, et=ets, open=o, high=h, low=l, close=c, vwap=vwap))
    # ES: follows NQ only when 'joined'; VIX future: spikes only when 'joined'
    ess = rng.normal(0.35, 1.0, n)
    if arm == 'joined':
        ess[k:k + 10] += -dip * 0.30 / 10.0
    else:
        ess[k:k + 10] += 0.2
    ess[k + 17:] += post * 0.3
    ec = 20000 + np.cumsum(np.rint(ess)).astype('int64')
    es = pd.DataFrame(dict(ns=ns, et=ets, high=ec + 1, low=ec - 1, close=ec))
    vs = rng.normal(-0.05, 0.7, n)
    if arm == 'joined':
        vs[k:k + 10] += 1.2
    vc = 360 + np.cumsum(np.rint(vs)).astype('int64')
    vx = pd.DataFrame(dict(ns=ns, high=vc + 1, low=vc - 1, close=vc))
    # trade: flush bar -> first close back above vwap -> enter on the next bar
    tr = k + int(np.argmin(c[k:k + 14]))
    j = tr + 1 + int(np.argmax(c[tr + 1:] > vwap[tr + 1:]))
    e = j + 1
    entry = int(o[e])
    stop = int(l[k:j + 1].min()) - 1
    risk = entry - stop
    target = entry + 2 * risk
    pnl, why, x = None, 'time', min(e + hold, n - 1)
    for i in range(e, min(e + hold, n - 1) + 1):
        if l[i] <= stop:
            pnl, why, x = -risk, 'stop', i
            break
        if h[i] >= target:
            pnl, why, x = 2 * risk, 'target', i
            break
    if pnl is None:
        pnl = int(c[x]) - entry
    assert why == why_want, (seed, why, why_want)
    ev = dict(ns_k=int(ns[k]), ns_j=int(ns[j]), ns_e=int(ns[e]), entry=entry, stop=stop, risk=risk, pnl=int(pnl),
              pnl_why=why, arm=arm, value_up={'refused': 1.0, 'joined': 0.0}[arm], trade_date=date)
    if why == 'time':
        ev['ns_x'] = int(ns[x])
    return nq, es, vx, ev


def demo():
    here = os.path.dirname(os.path.abspath(__file__))
    cases = [(11, '2021-03-03', 11 * 60 + 5, 150, 1.3, 'target', 'refused'),
             (12, '2021-06-16', 10 * 60 + 40, 130, -2.2, 'stop', 'joined'),
             (14, '2021-09-08', 12 * 60 + 15, 140, -0.9, 'time', 'refused')]
    for i, (seed, date, fs, dip, post, want, arm) in enumerate(cases, 1):
        nq, es, vx, ev = _made_up_case(seed, date, fs, dip, post, want, arm)
        out = os.path.join(here, f'demo_{i}.png')
        render(nq, es, vx, ev, out)
        print(out, ev['pnl_why'], ev['pnl'], ev['risk'])


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'demo':
        demo()
    else:
        print('usage: situation_chart.py demo')
