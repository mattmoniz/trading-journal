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
WHY = {'stop': 'stopped', 'time': 'out at the close', 'breakeven': 'out at breakeven', 'giveback': 'gave back one stop-distance', 'stall': 'stalled 30 minutes'}


def render(Z, r, m, out_png):
    f = int(r.f); long = f == 1; i0 = int(r.ie); td, et = Z.trade_date.to_numpy(), Z.et.to_numpy(); a = i0
    while a > 0 and td[a - 1] == td[i0]:
        a -= 1
    b = i0
    while b < len(td) and td[b] == td[i0]:
        b += 1
    cl, hi, lo = (Z[c].to_numpy()[a:b] * 0.25 for c in ('close', 'high', 'low')); x = et[a:b].astype(float); d = r.d * 0.25; entry = f * r.entry * 0.25; stop, target = entry - f * d, entry + f * d
    u1, run = entry + f * r.u1 * 0.25, entry + f * r.run * 0.25; x_e, x_o = float(et[i0]), float(et[m['qo']]); x_t = float(et[m['qt']]) if m['qt'] >= 0 else None
    fig = plt.figure(figsize=(SC.FIG_W, SC.FIG_H * 0.78), dpi=SC.DPI, facecolor=SC.BG); ax = fig.add_axes([0.125, 0.085, 0.54, 0.685])
    lo_y, hi_y = SC._pad_limits(min(lo.min(), stop, target), max(hi.max(), stop, target), 0.06); SC._style_axis(ax, 'NQ, points (the whole day)', lo_y, hi_y + 0.10 * (hi_y - lo_y), False)
    ax.fill_between(x + 0.5, lo, hi, color=SC.C_PRICE, alpha=0.13, lw=0, zorder=2); ax.plot(x + 0.5, cl, color=SC.C_PRICE, lw=1.3, zorder=4)
    for y, c in ((entry, SC.C_VWAP), (stop, SC.C_STOP), (target, SC.C_TGT)):
        SC._hline(ax, y, c, x_e, float(x.max()) + 1)
    if x_t is not None:                                                                                   # the runner's stop after the target: breakeven, then d behind its best
        O, H, Lo, C = FB.frames(Z)[f]; seg = np.maximum.accumulate(H[m['qt']:m['qo'] + 1]); lvl = f * np.maximum(int(r.entry), seg - int(r.d)) * 0.25
        ax.step(et[m['qt']:m['qo'] + 1].astype(float) + 0.5, lvl, where='post', color=SC.C_BAND, lw=1.4, zorder=5)
    box = dict(boxstyle='round,pad=0.25', fc=SC.BG, ec='none', alpha=0.82); mk = dict(ms=7, mfc=SC.C_PRICE, mec=SC.BG, mew=1.3, zorder=6, clip_on=False)
    ax.plot([x_e + 0.5], [entry], 'o', **mk); ax.annotate('in', (x_e + 0.5, entry), xytext=(-9, 0), textcoords='offset points', ha='right', va='center', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
    if x_t is not None:
        ax.plot([x_t + 0.5], [u1], 's', **mk); ax.annotate('1st out', (x_t + 0.5, u1), xytext=(0, 9 if long else -9), textcoords='offset points', ha='center', va='bottom' if long else 'top', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
        ax.plot([x_o + 0.5], [run], 'D', **mk); ax.annotate('runner out', (x_o + 0.5, run), xytext=(0, -9 if long else 9), textcoords='offset points', ha='center', va='top' if long else 'bottom', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
    else:
        ax.plot([x_o + 0.5], [run], 'D', **mk); ax.annotate('both out', (x_o + 0.5, run), xytext=(9, 0), textcoords='offset points', ha='left', va='center', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
    SC._edge_labels(fig, ax, [(entry, 'in /\nbreakeven', SC.C_VWAP), (stop, 'stop', SC.C_STOP), (target, 'first target', SC.C_TGT)])
    x0, x1 = float(x.min()), float(x.max()) + 1; ax.set_xlim(x0, x1); step = next(s for s in (30, 60, 120) if (x1 - x0) / s <= 7.5); ticks = np.arange(math.ceil(x0 / step) * step, x1, step); ax.set_xticks(ticks)
    ax.set_xticklabels([f'{int(t) // 60:02d}:{int(t) % 60:02d}' for t in ticks]); ax.tick_params(axis='x', labelbottom=True, labelsize=SC.FS_TICK + 1); ax.set_xlabel('New York time', color=SC.TXT2, fontsize=SC.FS_TICK + 1, labelpad=3)
    cost = 2 * FB.COST_PTS; pts = (r.u1 + r.run) * 0.25; usd_then = (pts - cost) * 2
    fig.text(0.04, 0.972, f"{str(r.trade_date)[:10]}: the same trade, your plan", color=SC.TXT, fontsize=SC.FS_TITLE, fontweight='bold', ha='left', va='top')
    fig.text(0.04, 0.927, ('bought' if long else 'sold') + f", two contracts, stop {d:.1f} pts away", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    if x_t is None:
        line = f"both {WHY[str(r.u1_why)]}: {r.u1 * 0.25:+.1f} pts each"
    else:
        line = f"1st +{r.u1 * 0.25:.1f} pts at the target; runner {r.run * 0.25:+.1f} pts"
    fig.text(0.04, 0.891, line, color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.855, (f"runner {WHY[str(r.run_why)]}  ·  " if x_t is not None else '') + f"total {pts:+.1f} pts, ${usd_then:+,.0f} after costs", color=SC.TXT, fontsize=SC.FS_BODY, ha='left', va='top')
    if x_t is not None:
        fig.text(0.04, 0.815, "yellow line: the runner's stop", color=SC.TXT2, fontsize=SC.FS_TICK + 1, ha='left', va='top')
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
