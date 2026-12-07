"""Pictures for register row 365: the SAME four cases already drawn for row 364 (scratch/edge_plan/tpo_value_edge/examples/cases.json, seed 364, none picked by
eye), redrawn with the user's plan: the wider stop, the first target, and the runner with its stop (breakeven, then one stop-distance behind its best) and its exit.
Run only AFTER the look (it reads managed_trades.parquet). It computes no new statistic; every exit it draws is checked against the saved row.

Output: scratch/edge_plan/tpo_value_edge/examples_managed/case_XX_<date>.png and cases.json."""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tpo_value_edge_managed as M  # noqa: E402
import situation_chart as SC  # noqa: E402

TV, FB, GS, plt = M.TV, M.FB, M.GS, SC.plt
OUT = os.path.join(TV.OUT, 'examples_managed')
WHY = {'stop': 'stopped', 'time': 'held to the close', 'breakeven': 'out at breakeven', 'giveback': 'gave back', 'stall': 'stalled 30 min'}


def _ticks(ax, x0, x1, label):
    step = next(k for k in (5, 10, 15, 30, 60, 120) if (x1 - x0) / k <= 5.5); ticks = np.arange(math.ceil(x0 / step) * step, x1, step); ax.set_xticks(ticks); ax.set_xlim(x0, x1)
    ax.set_xticklabels([f'{int(t) // 60:02d}:{int(t) % 60:02d}' for t in ticks]); ax.tick_params(axis='x', labelbottom=True, labelsize=SC.FS_TICK + 1)
    if label:
        ax.set_xlabel('New York time', color=SC.TXT2, fontsize=SC.FS_TICK + 1, labelpad=3)


def render(Z, r, m, out_png):
    """Top: the trade close up (levels, the runner's stop, the exits). Bottom: the whole day with the trade's minutes shaded, so what came after is in view."""
    f = int(r.f); long = f == 1; i0 = int(r.ie); td, et = Z.trade_date.to_numpy(), Z.et.to_numpy(); a = i0
    while a > 0 and td[a - 1] == td[i0]:
        a -= 1
    b = i0
    while b < len(td) and td[b] == td[i0]:
        b += 1
    cl, hi, lo = (Z[c].to_numpy()[a:b] * 0.25 for c in ('close', 'high', 'low')); x = et[a:b].astype(float); d = r.d * 0.25; entry = f * r.entry * 0.25; stop, target = entry - f * d, entry + f * d
    u1, run = entry + f * r.u1 * 0.25, entry + f * r.run * 0.25; x_e, x_o = float(et[i0]), float(et[m['qo']]); x_t = float(et[m['qt']]) if m['qt'] >= 0 else None
    fig = plt.figure(figsize=(SC.FIG_W, SC.FIG_H), dpi=SC.DPI, facecolor=SC.BG); gs = fig.add_gridspec(2, 1, height_ratios=[5, 3], left=0.125, right=0.665, top=0.800, bottom=0.075, hspace=0.30)
    ax1, ax2 = fig.add_subplot(gs[0]), fig.add_subplot(gs[1]); x0 = max(x_e - 15, float(x.min())); x1 = min(max(x_o + 30, x_e + 60), float(x.max()) + 1); w = (x >= x0) & (x <= x1)
    lo1, hi1 = SC._pad_limits(min(lo[w].min(), stop, target), max(hi[w].max(), stop, target), 0.08); SC._style_axis(ax1, 'the trade, close up', lo1, hi1 + 0.10 * (hi1 - lo1), False)
    ax1.fill_between(x[w] + 0.5, lo[w], hi[w], color=SC.C_PRICE, alpha=0.13, lw=0, zorder=2); ax1.plot(x[w] + 0.5, cl[w], color=SC.C_PRICE, lw=1.4, zorder=4)
    for y, c in ((entry, SC.C_VWAP), (stop, SC.C_STOP), (target, SC.C_TGT)):
        SC._hline(ax1, y, c, x_e, x1)
    if x_t is not None:                                                                                   # the runner's stop after the target: breakeven, then d behind its best
        H = FB.frames(Z)[f][1]; seg = np.maximum.accumulate(H[m['qt']:m['qo'] + 1]); lvl = f * np.maximum(int(r.entry), seg - int(r.d)) * 0.25
        ax1.step(np.r_[et[m['qt']:m['qo'] + 1].astype(float), x_o + 1], np.r_[lvl, lvl[-1]], where='post', color=SC.C_BAND, lw=1.6, zorder=5)
    box = dict(boxstyle='round,pad=0.25', fc=SC.BG, ec='none', alpha=0.82); mk = dict(ms=7, mfc=SC.C_PRICE, mec=SC.BG, mew=1.3, zorder=6, clip_on=False); note = dict(textcoords='offset points', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
    ax1.plot([x_e + 0.5], [entry], 'o', **mk); ax1.annotate('in', (x_e + 0.5, entry), xytext=(-9, 0), ha='right', va='center', **note)
    if x_t is not None:
        ax1.plot([x_t + 0.5], [u1], 's', **mk); ax1.annotate('1st out', (x_t + 0.5, u1), xytext=(0, 10 if long else -10), ha='center', va='bottom' if long else 'top', **note)
        ax1.plot([x_o + 0.5], [run], 'D', **mk); ax1.annotate('runner out', (x_o + 0.5, run), xytext=(10, 0), ha='left', va='center', **note)
    else:
        ax1.plot([x_o + 0.5], [run], 'D', **mk); ax1.annotate('both out', (x_o + 0.5, run), xytext=(10, 0), ha='left', va='center', **note)
    SC._edge_labels(fig, ax1, [(entry, 'in /\nbreakeven', SC.C_VWAP), (stop, 'stop', SC.C_STOP), (target, 'first target', SC.C_TGT)]); _ticks(ax1, x0, x1, False)
    lo2, hi2 = SC._pad_limits(min(lo.min(), stop, target), max(hi.max(), stop, target), 0.06); SC._style_axis(ax2, 'the whole day', lo2, hi2 + 0.14 * (hi2 - lo2), False)
    ax2.axvspan(x_e, x_o + 1, facecolor=SC.C_BAND, alpha=0.22, edgecolor='none', zorder=1); ax2.plot(x + 0.5, cl, color=SC.C_PRICE, lw=1.0, zorder=4)
    for y, c in ((entry, SC.C_VWAP), (stop, SC.C_STOP), (target, SC.C_TGT)):
        SC._hline(ax2, y, c, float(x.min()), float(x.max()) + 1, lw=0.9)
    _ticks(ax2, float(x.min()), float(x.max()) + 1, True)
    bb = ax2.get_position(); fig.text(0.70, bb.y1 - 0.012, 'shaded:\nthe minutes\nin the trade', color=SC.TXT2, fontsize=SC.FS_TICK + 1, ha='left', va='top')
    cost = 2 * FB.COST_PTS; pts = (r.u1 + r.run) * 0.25; usd_then = (pts - cost) * 2; money = ('+' if usd_then >= 0 else '-') + f"${abs(usd_then):,.0f}"
    fig.text(0.04, 0.976, f"{str(r.trade_date)[:10]}: the same trade, your plan", color=SC.TXT, fontsize=SC.FS_TITLE, fontweight='bold', ha='left', va='top')
    fig.text(0.04, 0.940, ('bought' if long else 'sold') + f", two contracts, stop {d:.1f} pts away", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    if x_t is None:
        fig.text(0.04, 0.912, f"both {WHY[str(r.u1_why)]}: {r.u1 * 0.25:+.1f} pts each", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    else:
        fig.text(0.04, 0.912, f"1st: +{r.u1 * 0.25:.1f} pts at the target", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
        fig.text(0.04, 0.884, f"runner: {r.run * 0.25:+.1f} pts ({WHY[str(r.run_why)]})", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.856 if x_t is not None else 0.884, f"total {pts:+.1f} pts, {money} after costs", color=SC.TXT, fontsize=SC.FS_BODY, ha='left', va='top')
    if x_t is not None:
        fig.text(0.04, 0.826, "yellow line: the runner's stop", color=SC.TXT2, fontsize=SC.FS_TICK + 1, ha='left', va='top')
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True); fig.savefig(out_png, dpi=SC.DPI, facecolor=SC.BG); plt.close(fig)
    return dict(points_total=float(pts), usd_two_mnq_after_costs_at_the_time=float(usd_then))


def main():
    rp = os.path.join(TV.OUT, 'managed_result.json'); assert os.path.exists(rp), 'the look has not been run: nothing to draw'
    X = pd.read_parquet(os.path.join(TV.OUT, 'managed_trades.parquet')); old = json.load(open(os.path.join(TV.OUT, 'examples', 'cases.json')))['cases']; Z = GS.cash(*TV.load_all()); fr = FB.frames(Z)
    et, td = Z.et.to_numpy(), Z.trade_date.to_numpy(); A = X[(X.view == TV.MAIN) & (X.arm == 'contested') & (X['size'] == M.MAIN_D)]; cases = []
    for num, c in enumerate(old, 1):
        g = A[pd.to_datetime(A.trade_date).dt.strftime('%Y-%m-%d') == c['date']]; assert len(g) == 1, c['date']; r = g.iloc[0]; O, H, Lo, C = fr[int(r.f)]
        m = M.managed(O, H, Lo, C, et, td, int(r.ie), int(r.entry), int(r.d)); assert (m['u1'] - int(r.entry), m['r'] - int(r.entry), m['u1_why'], m['r_why']) == (int(r.u1), int(r.run), r.u1_why, r.run_why), c['date']
        name = f"case_{num:02d}_{c['date']}.png"; info = render(Z, r, m, os.path.join(OUT, name)); cases.append(dict(file=name, date=c['date'], side='long' if r.f == 1 else 'short', first=str(r.u1_why), runner=str(r.run_why), **info)); print(name, cases[-1], flush=True)
    json.dump(dict(same_cases_as='examples/cases.json (seed 364)', cases=cases), open(os.path.join(OUT, 'cases.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
