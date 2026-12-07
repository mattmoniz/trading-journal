"""Picture examples for register row 364 (the user's 5 / 10 day TPO idea). Run only AFTER the look: it draws cases from the look's saved trades
(scratch/edge_plan/tpo_value_edge/trades.parquet). It computes no new statistic. Cases are drawn by a fixed random seed in the TRUE proportion of target / stop / timed
exits among the contested-edge trades of the 5-session view; none is picked by eye.

Top panel: the five sessions before and today, each prior day's TPO value area as a band, the edge as a dashed line, a mark on each day that traded past the edge
without its value following. Bottom panel: today's test and the trade.

Usage: tpo_value_edge_examples.py [n_cases=4]
Output: scratch/edge_plan/tpo_value_edge/examples/case_XX_<date>_<exit>.png and cases.json."""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tpo_value_edge as TV  # noqa: E402
import situation_chart as SC  # noqa: E402
from grind_shakeout_examples import shares  # noqa: E402

FB, GS, plt = TV.FB, TV.GS, SC.plt
OUT = os.path.join(TV.OUT, 'examples')
SEED = 364


def render(Z, D, r, q, px, out_png):
    i = int(np.flatnonzero((D.trade_date == r.trade_date).to_numpy())[0]); days = D.iloc[i - TV.MAIN:i + 1]; f = int(r.f); long = f == 1; edge = f * r.level * 0.25
    entry, stop, exit_px = f * r.entry * 0.25, f * r.stop * 0.25, f * px * 0.25; target = entry + f * 2 * r.risk * 0.25; et, cl, hi, lo = (Z[c].to_numpy() for c in ('et', 'close', 'high', 'low'))
    fig = plt.figure(figsize=(SC.FIG_W, SC.FIG_H), dpi=SC.DPI, facecolor=SC.BG); gs = fig.add_gridspec(2, 1, height_ratios=[5, 4], left=0.125, right=0.665, top=0.842, bottom=0.075, hspace=0.36)
    ax1, ax2 = fig.add_subplot(gs[0]), fig.add_subplot(gs[1]); prior = list(days.itertuples())[:-1]
    setter = max(k for k, d in enumerate(prior) if (d.val if long else d.vah) == (min(x.val for x in prior) if long else max(x.vah for x in prior)))
    ylo = min(min(d.low for d in days.itertuples()) * 0.25, stop, target); yhi = max(max(d.high for d in days.itertuples()) * 0.25, stop, target); lo_y, hi_y = SC._pad_limits(ylo, yhi, 0.06)
    SC._style_axis(ax1, 'NQ, points', lo_y, hi_y + 0.10 * (hi_y - lo_y), False)
    for k, d in enumerate(days.itertuples()):
        x = k + (et[d.i0:d.i1] - FB.C0) / 390.0 * 0.94 + 0.03; ax1.plot(x, cl[d.i0:d.i1] * 0.25, color=SC.C_PRICE, lw=1.0, zorder=4)
        if k < TV.MAIN:
            ax1.fill_between([k + 0.03, k + 0.97], d.val * 0.25, (d.vah + 1) * 0.25, color=SC.C_VWAP, alpha=0.22, lw=0, zorder=2)
            if k > setter and ((d.low * 0.25 < edge) if long else (d.high * 0.25 > edge)):
                ext = (lo if long else hi)[d.i0:d.i1]; at = int(ext.argmin() if long else ext.argmax()); gap = 0.03 * (hi_y - lo_y) * (-1 if long else 1)
                ax1.plot([k + (et[d.i0 + at] - FB.C0) / 390.0 * 0.94 + 0.03], [ext[at] * 0.25 + gap], marker='^' if long else 'v', ms=7, mfc=SC.C_BAND, mec=SC.BG, mew=1.0, zorder=6)
        if k:
            ax1.axvline(k, color=SC.GRID, lw=0.6, zorder=1)
    ax1.axvspan(TV.MAIN, TV.MAIN + 1, facecolor=SC.C_BAND, alpha=0.07, edgecolor='none', zorder=1); SC._hline(ax1, edge, SC.C_VWAP, 0, TV.MAIN + 1, lw=1.2); ax1.set_xlim(0, TV.MAIN + 1)
    ax1.set_xticks([k + 0.5 for k in range(TV.MAIN + 1)]); ax1.set_xticklabels([str(d.trade_date)[5:10] for d in days.itertuples()]); ax1.tick_params(axis='x', labelbottom=True, labelsize=SC.FS_TICK, colors=SC.TXT2, length=0)
    ax1.grid(False, axis='x')
    SC._edge_labels(fig, ax1, [(edge, '5-day value\n' + ('floor' if long else 'ceiling'), SC.C_VWAP)])
    bb = ax1.get_position(); fig.text(0.04, bb.y0 - 0.052, "bands: each day's value area  ·  " + ('▲' if long else '▼') + ': price past the edge,', color=SC.TXT2, fontsize=SC.FS_TICK + 1, ha='left', va='top')
    fig.text(0.04, bb.y0 - 0.076, "value stayed inside  ·  shaded day: today", color=SC.TXT2, fontsize=SC.FS_TICK + 1, ha='left', va='top')
    d = days.iloc[-1]; e0 = et[d.i0:d.i1]; x_k, x_j, x_e, x_x = float(r.et_k), float(r.et_k + r.mins), float(r.et_e), float(et[q]); x0 = max(x_k - 45, float(e0.min())); x1 = min(max(x_x, x_e + 90) + 4, float(e0.max()) + 1)
    m = (e0 >= x0) & (e0 <= x1); c2, h2, l2 = (a[d.i0:d.i1][m] * 0.25 for a in (cl, hi, lo)); xw = e0[m]; lo2, hi2 = SC._pad_limits(min(l2.min(), stop, target, edge), max(h2.max(), stop, target, edge), 0.10)
    SC._style_axis(ax2, 'today, around the test', lo2, hi2 + 0.12 * (hi2 - lo2), False); SC._band(ax2, x_k, x_j + 1); ax2.fill_between(xw + 0.5, l2, h2, color=SC.C_PRICE, alpha=0.13, lw=0, zorder=2); ax2.plot(xw + 0.5, c2, color=SC.C_PRICE, lw=1.4, zorder=4)
    for y, c in ((edge, SC.C_VWAP), (stop, SC.C_STOP), (target, SC.C_TGT)):
        SC._hline(ax2, y, c, x0, x1)
    box = dict(boxstyle='round,pad=0.25', fc=SC.BG, ec='none', alpha=0.82); up = exit_px >= entry
    ax2.plot([x_e + 0.5], [entry], 'o', ms=7, mfc=SC.C_PRICE, mec=SC.BG, mew=1.3, zorder=6, clip_on=False); ax2.plot([x_x + 0.5], [exit_px], 'D', ms=7, mfc=SC.C_PRICE, mec=SC.BG, mew=1.3, zorder=6, clip_on=False)
    ax2.annotate('in', (x_e + 0.5, entry), xytext=(9, -4 if up else 4), textcoords='offset points', ha='left', va='top' if up else 'bottom', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
    ax2.annotate('out', (x_x + 0.5, exit_px), xytext=(9, 4 if up else -4), textcoords='offset points', ha='left', va='bottom' if up else 'top', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
    SC._edge_labels(fig, ax2, [(edge, 'the edge', SC.C_VWAP), (stop, 'wrong here', SC.C_STOP), (target, 'target\n(2x the risk)', SC.C_TGT)])
    ax2.set_xlim(x0, x1); step = next(s for s in (15, 30, 60, 120, 240) if (x1 - x0) / s <= 5.5); ticks = np.arange(math.ceil(x0 / step) * step, x1, step); ax2.set_xticks(ticks)
    ax2.set_xticklabels([f'{int(t) // 60:02d}:{int(t) % 60:02d}' for t in ticks]); ax2.tick_params(axis='x', labelbottom=True, labelsize=SC.FS_TICK + 1); ax2.set_xlabel('New York time', color=SC.TXT2, fontsize=SC.FS_TICK + 1, labelpad=3)
    ev = dict(pnl=int(r.pnl), pnl_why=str(r.pnl_why), cost_ticks=int(round(FB.COST_PTS / 0.25)))
    fig.text(0.04, 0.976, f"{str(r.trade_date)[:10]}: a refused value edge", color=SC.TXT, fontsize=SC.FS_TITLE, fontweight='bold', ha='left', va='top')
    fig.text(0.04, 0.940, ('bought under' if long else 'sold above') + f" the 5-day value {'floor' if long else 'ceiling'}", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.912, f"traded past {int(r.k)} time{'s' if r.k != 1 else ''} before, value stayed inside", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.882, SC._result_text(ev).replace('\n', ' '), color=SC.TXT, fontsize=SC.FS_BODY, ha='left', va='top')
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True); fig.savefig(out_png, dpi=SC.DPI, facecolor=SC.BG); plt.close(fig)


def main(n=4):
    tp = os.path.join(TV.OUT, 'trades.parquet'); assert os.path.exists(tp) and os.path.exists(os.path.join(TV.OUT, 'result.json')), 'the look has not been run: nothing to draw'
    Tr = pd.read_parquet(tp); D = pd.read_parquet(os.path.join(TV.OUT, 'days.parquet')); assert Tr.trade_date.max() <= pd.Timestamp(TV.HI); B, Vv = TV.load_all(); Z = GS.cash(B, Vv); fr = FB.frames(Z); et, td = Z.et.to_numpy(), Z.trade_date.to_numpy()
    A = Tr[(Tr.view == TV.MAIN) & (Tr.arm == 'contested')].sort_values('trade_date'); rng = np.random.default_rng(SEED); want = shares(n, A.pnl_why.to_numpy()); ix, cases = [], []
    for k, m in want.items():
        g = A[A.pnl_why == k]; ix += list(g.index[np.sort(rng.choice(len(g), size=min(m, len(g)), replace=False))])
    for num, i in enumerate(ix, 1):
        r = A.loc[i]; O, H, Lo, C = fr[int(r.f)]; px, why, q = GS._exit(O, H, Lo, C, et, td, int(r.ie), int(r.stop), int(r.entry) + int(FB.RR * r.risk)); assert why == r.pnl_why and px - int(r.entry) == int(r.pnl), (i, why)
        name = f"case_{num:02d}_{str(r.trade_date)[:10]}_{r.pnl_why}.png"; render(Z, D, r, q, px, os.path.join(OUT, name))
        cases.append(dict(file=name, date=str(r.trade_date)[:10], side='long' if r.f == 1 else 'short', times_refused_before=int(r.k), exit=str(r.pnl_why), usd_one_mnq_after_costs=(float(r.pnl) - FB.COST_PTS / 0.25) * 0.5)); print(name, cases[-1]['usd_one_mnq_after_costs'], flush=True)
    json.dump(dict(seed=SEED, wanted=want, cases=cases), open(os.path.join(OUT, 'cases.json'), 'w'), indent=1)


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
