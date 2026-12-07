"""Pictures for register row 369: the single print (a strip only one half-hour traded) and the fade of a test of its edge (P1) or of the range edge beside it (P2).
Run only AFTER the look (it reads scored.parquet). Cases are drawn by a fixed seed from the counted population itself (one entry bar once, as the statistics
count it), never picked by eye; every case drawn is sent. It computes no new statistic.

Each picture: the strip as a band, the fast half-hour, the level that was tested, every numbered test up to this one, the entry, the two first-passage levels
and how it ended, with how far price went against the trade first.
Output: scratch/edge_plan/single_print/examples/case_XX_<kind>_<date>.png and cases.json.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/single_print_examples.py [n_each]"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import single_print as SP  # noqa: E402
import edge_retest_examples as EX  # noqa: E402  (SC = situation_chart)

FB, SC, plt = SP.FB, EX.SC, EX.plt
OUT = os.path.join(SP.OUT, 'examples')
SEED = 369
END = {'target': 'it held', 'stop': 'it broke', 'time': 'neither by the close'}
WHAT = {'P1': "the single print's own edge", 'P2': 'the range edge beside the single print'}


def _ticks(ax, x0, x1, label):
    """Clock labels for minutes counted from the trade date's midnight (the evening is negative)."""
    step = next(k for k in (5, 10, 15, 30, 60, 120, 240, 360, 480) if (x1 - x0) / k <= 5.5); ticks = np.arange(math.ceil(x0 / step) * step, x1, step); ax.set_xticks(ticks); ax.set_xlim(x0, x1)
    ax.set_xticklabels([f'{(int(t) % 1440) // 60:02d}:{int(t) % 60:02d}' for t in ticks]); ax.tick_params(axis='x', labelbottom=True, labelsize=SC.FS_TICK + 1)
    if label:
        ax.set_xlabel('New York time', color=SC.TXT2, fontsize=SC.FS_TICK + 1, labelpad=3)


def render(B, m_all, r, seq, out_png):
    """Top: from the fast half-hour to the end of the trade, close up. Bottom: the whole session with the trade's minutes shaded."""
    f = int(r.f); long = f == 1; i0 = int(r.ie); td = B.trade_date.to_numpy(); a = i0
    while a > 0 and td[a - 1] == td[i0]:
        a -= 1
    b = i0
    while b < len(td) and td[b] == td[i0]:
        b += 1
    cl, hi, lo = (B[c].to_numpy()[a:b] * 0.25 for c in ('close', 'high', 'low')); x = m_all[a:b].astype(float); d = r.d * 0.25; entry = float(B.open.to_numpy()[i0]) * 0.25; level = f * r.level * 0.25
    sf = int(r.strip_f); z1 = sf * r.edge * 0.25; z0 = sf * (r.edge - r.height_adr * r.adr) * 0.25; zlo, zhi = min(z0, z1), max(z0, z1); fast0 = float(int(r.p) * 30 - 360)
    stop, target = entry - f * d, entry + f * d; x_e, x_o = float(m_all[i0]), float(m_all[int(r.q)]); out_px = entry + f * r.pnl * 0.25
    fig = plt.figure(figsize=(SC.FIG_W, SC.FIG_H), dpi=SC.DPI, facecolor=SC.BG); gs = fig.add_gridspec(2, 1, height_ratios=[5, 3], left=0.125, right=0.665, top=0.770, bottom=0.075, hspace=0.30)
    ax1, ax2 = fig.add_subplot(gs[0]), fig.add_subplot(gs[1]); x0 = max(fast0 - 20, float(x.min())); x1 = min(max(x_o + 20, x_e + 45), float(x.max()) + 1); w = (x >= x0) & (x <= x1)
    lo1, hi1 = SC._pad_limits(min(lo[w].min(), stop, target, zlo), max(hi[w].max(), stop, target, zhi), 0.08); SC._style_axis(ax1, 'close up', lo1, hi1 + 0.10 * (hi1 - lo1), False)
    ax1.axhspan(zlo, zhi, xmin=0, xmax=1, facecolor=SC.C_BAND, alpha=0.20, edgecolor='none', zorder=1); ax1.axvspan(fast0, fast0 + 30, facecolor=SC.GRID, alpha=0.35, edgecolor='none', zorder=0)
    ax1.fill_between(x[w] + 0.5, lo[w], hi[w], color=SC.C_PRICE, alpha=0.13, lw=0, zorder=2); ax1.plot(x[w] + 0.5, cl[w], color=SC.C_PRICE, lw=1.4, zorder=4)
    if r.kind == 'P2':
        SC._hline(ax1, level, SC.C_BAND, float(r.known_m), x1)
    for y, c in ((stop, SC.C_STOP), (target, SC.C_TGT)):
        SC._hline(ax1, y, c, x_e, x1)
    box = dict(boxstyle='round,pad=0.25', fc=SC.BG, ec='none', alpha=0.82); mk = dict(ms=7, mfc=SC.C_PRICE, mec=SC.BG, mew=1.3, zorder=6, clip_on=False); note = dict(textcoords='offset points', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
    for s in seq.itertuples():                                                    # every numbered test of this level up to this one, at its poke bar's extreme
        k = int(s.ik) - a; y = lo[k] if long else hi[k]; ax1.plot([x[k] + 0.5], [y], '^' if long else 'v', **mk)
        ax1.annotate(str(int(s.num)), (x[k] + 0.5, y), xytext=(0, -13 if long else 13), ha='center', va='top' if long else 'bottom', **note)
    ax1.plot([x_e + 0.5], [entry], 'o', **mk); ax1.annotate('in', (x_e + 0.5, entry), xytext=(-9, 0), ha='right', va='center', **note)
    ax1.plot([x_o + 0.5], [out_px], 'D', **mk); ax1.annotate('out', (x_o + 0.5, out_px), xytext=(10, 0), ha='left', va='center', **note)
    labels = [((zlo + zhi) / 2, 'single\nprint', SC.C_BAND), (stop, 'broke\nhere', SC.C_STOP), (target, 'held\nhere', SC.C_TGT)] + ([(level, 'range\ntop' if not long else 'range\nbottom', SC.C_BAND)] if r.kind == 'P2' else [])
    SC._edge_labels(fig, ax1, labels); _ticks(ax1, x0, x1, False)
    lo2, hi2 = SC._pad_limits(min(lo.min(), stop, target), max(hi.max(), stop, target), 0.06); SC._style_axis(ax2, 'the whole session', lo2, hi2 + 0.14 * (hi2 - lo2), False)
    ax2.axvspan(x_e, x_o + 1, facecolor=SC.C_BAND, alpha=0.22, edgecolor='none', zorder=1); ax2.plot(x + 0.5, cl, color=SC.C_PRICE, lw=1.0, zorder=4)
    ax2.fill_between([float(r.known_m), float(x.max()) + 1], zlo, zhi, color=SC.C_BAND, alpha=0.20, lw=0, zorder=1)
    _ticks(ax2, float(x.min()), float(x.max()) + 1, True); bb = ax2.get_position(); fig.text(0.70, bb.y1 - 0.012, 'shaded:\nthe minutes\nin the trade', color=SC.TXT2, fontsize=SC.FS_TICK + 1, ha='left', va='top')
    pts = r.pnl * 0.25; usd_then = (pts - FB.COST_PTS) * 2; money = ('+' if usd_then >= 0 else '-') + f"${abs(usd_then):,.0f}"; against = r.adv * d; hh = lambda v: f"{(int(v) % 1440) // 60:02d}:{int(v) % 60:02d}"
    fig.text(0.04, 0.976, f"{str(r.trade_date)[:10]}: " + ('sold' if not long else 'bought') + f" test {int(r.num)}", color=SC.TXT, fontsize=SC.FS_TITLE, fontweight='bold', ha='left', va='top')
    fig.text(0.04, 0.940, f"of {WHAT[r.kind]}", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.912, f"fast half-hour {hh(fast0)} (grey); the strip is {zhi - zlo:.0f} pts tall", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.884, f"{END[str(r.why)]}: {pts:+.1f} pts, {money} after costs", color=SC.TXT, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.856, f"went against the trade by {against:.0f} pts first", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.826, f"numbers: each test of the level; levels {d:.0f} pts either side", color=SC.TXT2, fontsize=SC.FS_TICK + 1, ha='left', va='top')
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True); fig.savefig(out_png, dpi=SC.DPI, facecolor=SC.BG); plt.close(fig)
    return dict(points=float(pts), usd_one_mnq_after_costs_at_the_time=float(usd_then), against_first_points=float(against))


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3; assert os.path.exists(os.path.join(SP.OUT, 'result.json')), 'the look has not been run: nothing to draw'
    Y = pd.read_parquet(os.path.join(SP.OUT, 'scored.parquet')); U = SP.uniq(Y); B, T = SP._load(); m_all = SP.rel_min(B.et.to_numpy()); rng = np.random.default_rng(SEED); cases = []; num = 0
    for kind in ('P1', 'P2'):
        G = U[U.kind == kind].sort_values(['trade_date', 'ie', 'f'], kind='stable').reset_index(drop=True)   # exactly the counted population of this kind
        for i in np.sort(rng.choice(len(G), size=n, replace=False)):
            r = G.iloc[int(i)]; num += 1; seq = Y[(Y.sid == r.sid) & (Y.kind == r.kind) & (Y.num <= r.num)].sort_values('num'); name = f"case_{num:02d}_{kind}_{str(r.trade_date)[:10]}.png"
            info = render(B, m_all, r, seq, os.path.join(OUT, name)); cases.append(dict(file=name, kind=kind, date=str(r.trade_date)[:10], side='long' if r.f == 1 else 'short', test=int(r.num), ended=str(r.why), **info)); print(name, cases[-1], flush=True)
        cases.append(dict(kind=kind, drawn_from=len(G), population_held=float((G.why == 'target').mean())))
    json.dump(dict(seed=SEED, cases=cases), open(os.path.join(OUT, 'cases.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
