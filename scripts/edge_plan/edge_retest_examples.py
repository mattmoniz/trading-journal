"""Pictures for register row 366. Run only AFTER the look (it reads scored.parquet). Cases are drawn by a fixed seed from the counted population (later tests
whose attack share dried up, one entry bar once), never picked by eye; every case drawn is sent. It computes no new statistic.

Each picture: the day, the edge, every numbered test of that edge up to the one traded (with the attackers' share of the aggressive volume at each), the entry,
the two first-passage levels and how it ended.
Output: scratch/edge_plan/edge_retest/examples/case_XX_<date>.png and cases.json.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_retest_examples.py [n_cases]"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edge_retest as ER  # noqa: E402
import situation_chart as SC  # noqa: E402

TV, FB, GS, plt = ER.TV, ER.FB, ER.GS, SC.plt
OUT = os.path.join(ER.OUT, 'examples')
SEED = 366
NAME = {('V5', 1): 'the 5-day value floor', ('V5', -1): 'the 5-day value ceiling', ('S2', 1): "yesterday's value floor", ('S2', -1): "yesterday's value ceiling",
        ('S1', 1): 'the overnight low', ('S1', -1): 'the overnight high', ('S3', 1): 'the first-hour low', ('S3', -1): 'the first-hour high'}
END = {'target': 'the edge held', 'stop': 'the edge broke', 'time': 'neither by the close'}


def _ticks(ax, x0, x1, label):
    step = next(k for k in (5, 10, 15, 30, 60, 120) if (x1 - x0) / k <= 5.5); ticks = np.arange(math.ceil(x0 / step) * step, x1, step); ax.set_xticks(ticks); ax.set_xlim(x0, x1)
    ax.set_xticklabels([f'{int(t) // 60:02d}:{int(t) % 60:02d}' for t in ticks]); ax.tick_params(axis='x', labelbottom=True, labelsize=SC.FS_TICK + 1)
    if label:
        ax.set_xlabel('New York time', color=SC.TXT2, fontsize=SC.FS_TICK + 1, labelpad=3)


def render(Z, r, seq, out_png):
    """Top: from the first test to the end of the trade, close up. Bottom: the whole day with the trade's minutes shaded."""
    f = int(r.f); long = f == 1; i0 = int(r.ie); td, et = Z.trade_date.to_numpy(), Z.et.to_numpy(); a = i0
    while a > 0 and td[a - 1] == td[i0]:
        a -= 1
    b = i0
    while b < len(td) and td[b] == td[i0]:
        b += 1
    cl, hi, lo = (Z[c].to_numpy()[a:b] * 0.25 for c in ('close', 'high', 'low')); x = et[a:b].astype(float); d = r.d * 0.25; entry = float(Z.open.to_numpy()[i0]) * 0.25; level = f * r.level * 0.25
    stop, target = entry - f * d, entry + f * d; x_e, x_o = float(et[i0]), float(et[int(r.q)]); out_px = entry + f * r.pnl * 0.25
    fig = plt.figure(figsize=(SC.FIG_W, SC.FIG_H), dpi=SC.DPI, facecolor=SC.BG); gs = fig.add_gridspec(2, 1, height_ratios=[5, 3], left=0.125, right=0.665, top=0.770, bottom=0.075, hspace=0.30)
    ax1, ax2 = fig.add_subplot(gs[0]), fig.add_subplot(gs[1]); x0 = max(float(seq.et_k.min()) - 15, float(x.min())); x1 = min(max(x_o + 20, x_e + 45), float(x.max()) + 1); w = (x >= x0) & (x <= x1)
    lo1, hi1 = SC._pad_limits(min(lo[w].min(), stop, target), max(hi[w].max(), stop, target), 0.08); SC._style_axis(ax1, 'the tests and the trade, close up', lo1, hi1 + 0.10 * (hi1 - lo1), False)
    ax1.fill_between(x[w] + 0.5, lo[w], hi[w], color=SC.C_PRICE, alpha=0.13, lw=0, zorder=2); ax1.plot(x[w] + 0.5, cl[w], color=SC.C_PRICE, lw=1.4, zorder=4)
    SC._hline(ax1, level, SC.C_BAND, x0, x1)
    for y, c in ((stop, SC.C_STOP), (target, SC.C_TGT)):
        SC._hline(ax1, y, c, x_e, x1)
    box = dict(boxstyle='round,pad=0.25', fc=SC.BG, ec='none', alpha=0.82); mk = dict(ms=7, mfc=SC.C_PRICE, mec=SC.BG, mew=1.3, zorder=6, clip_on=False); note = dict(textcoords='offset points', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
    for s in seq.itertuples():                                                    # every numbered test of this edge up to the traded one, at its poke bar's extreme
        k = int(s.ik) - a; y = lo[k] if long else hi[k]; ax1.plot([x[k] + 0.5], [y], 'v' if not long else '^', **mk)
        ax1.annotate(str(int(s.num)), (x[k] + 0.5, y), xytext=(0, -13 if long else 13), ha='center', va='top' if long else 'bottom', **note)
    ax1.plot([x_e + 0.5], [entry], 'o', **mk); ax1.annotate('in', (x_e + 0.5, entry), xytext=(-9, 0), ha='right', va='center', **note)
    ax1.plot([x_o + 0.5], [out_px], 'D', **mk); ax1.annotate('out', (x_o + 0.5, out_px), xytext=(10, 0), ha='left', va='center', **note)
    SC._edge_labels(fig, ax1, [(level, 'the edge', SC.C_BAND), (stop, 'broke\nhere', SC.C_STOP), (target, 'held\nhere', SC.C_TGT)]); _ticks(ax1, x0, x1, False)
    lo2, hi2 = SC._pad_limits(min(lo.min(), stop, target), max(hi.max(), stop, target), 0.06); SC._style_axis(ax2, 'the whole day', lo2, hi2 + 0.14 * (hi2 - lo2), False)
    ax2.axvspan(x_e, x_o + 1, facecolor=SC.C_BAND, alpha=0.22, edgecolor='none', zorder=1); ax2.plot(x + 0.5, cl, color=SC.C_PRICE, lw=1.0, zorder=4); SC._hline(ax2, level, SC.C_BAND, float(x.min()), float(x.max()) + 1, lw=0.9)
    _ticks(ax2, float(x.min()), float(x.max()) + 1, True); bb = ax2.get_position(); fig.text(0.70, bb.y1 - 0.012, 'shaded:\nthe minutes\nin the trade', color=SC.TXT2, fontsize=SC.FS_TICK + 1, ha='left', va='top')
    pts = r.pnl * 0.25; usd_then = (pts - FB.COST_PTS) * 2; money = ('+' if usd_then >= 0 else '-') + f"${abs(usd_then):,.0f}"; shares = ', '.join(f"test {int(s.num)}: {100 * s.a:.0f}%" for s in seq.itertuples())
    fig.text(0.04, 0.976, f"{str(r.trade_date)[:10]}: test {int(r.num)} of {NAME[(r.kind, f)]}", color=SC.TXT, fontsize=SC.FS_TITLE, fontweight='bold', ha='left', va='top')
    fig.text(0.04, 0.940, ('bought' if long else 'sold') + f" after test {int(r.num)} held, one contract", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.912, ('sellers' if long else 'buyers') + "' share of the aggressive volume:", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.884, shares, color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.856, f"{END[str(r.why)]}: {pts:+.1f} pts, {money} after costs", color=SC.TXT, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.826, f"numbers: each test of the edge; levels {d:.0f} pts either side", color=SC.TXT2, fontsize=SC.FS_TICK + 1, ha='left', va='top')
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True); fig.savefig(out_png, dpi=SC.DPI, facecolor=SC.BG); plt.close(fig)
    return dict(points=float(pts), usd_one_mnq_after_costs_at_the_time=float(usd_then))


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 4; assert os.path.exists(os.path.join(ER.OUT, 'result.json')), 'the look has not been run: nothing to draw'
    Y = pd.read_parquet(os.path.join(ER.OUT, 'scored.parquet')); Z = GS.cash(*TV.load_all()); T1 = ER.groups(Y)[1].sort_values(['trade_date', 'ie', 'f'], kind='stable').reset_index(drop=True)   # exactly the counted population (one entry bar once, THEN the reading)
    pick = np.sort(np.random.default_rng(SEED).choice(len(T1), size=n, replace=False)); cases = []
    for num, i in enumerate(pick, 1):
        r = T1.iloc[int(i)]; seq = Y[(Y.trade_date == r.trade_date) & (Y.f == r.f) & (Y.kind == r.kind) & (Y.num <= r.num)].sort_values('num'); name = f"case_{num:02d}_{str(r.trade_date)[:10]}.png"
        info = render(Z, r, seq, os.path.join(OUT, name)); cases.append(dict(file=name, date=str(r.trade_date)[:10], edge=NAME[(r.kind, int(r.f))], test=int(r.num), ended=str(r.why), **info)); print(name, cases[-1], flush=True)
    json.dump(dict(seed=SEED, drawn_from=len(T1), sample_held=float(np.mean([c['ended'] == 'target' for c in cases])), population_held=float((T1.why == 'target').mean()), cases=cases), open(os.path.join(OUT, 'cases.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
