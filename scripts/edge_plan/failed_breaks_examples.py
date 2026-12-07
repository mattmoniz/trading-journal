"""Picture examples for the field guide (situations 1, 2 and 3, register row 363). Run only AFTER the look: it draws cases from the look's saved events
(scratch/edge_plan/failed_breaks/events.parquet). It computes no new statistic. For each situation the cases are drawn by a fixed random seed in the TRUE proportion of
target / stop / timed exits among the 'refused' trades; none is picked by eye. One 'joined' case a situation is added for contrast.

Usage: failed_breaks_examples.py [n_cases=6]
Output: scratch/edge_plan/failed_breaks/examples/<S>_case_XX_<date>_<exit>.png and cases.json."""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import failed_breaks as FB  # noqa: E402
import situation_chart as SC  # noqa: E402
from grind_shakeout_examples import shares  # noqa: E402

GS, L, plt = FB.GS, FB.L, SC.plt
OUT = os.path.join(FB.OUT, 'examples')
SEED = 363
NAMES = {'S1': 'failed opening break', 'S2': 'failed push out of value', 'S3': 'failed first-hour break'}
EDGE = {'S1': ('overnight low', 'overnight high'), 'S2': ("yesterday's\nvalue low", "yesterday's\nvalue high"), 'S3': ('first-hour low', 'first-hour high')}
WHO = {'S1': 'ES', 'S2': 'bonds and the euro', 'S3': 'the Russell'}


def pick(Ev, sit, n):
    rng = np.random.default_rng(SEED + int(sit[1])); A = Ev[(Ev.sit == sit) & (Ev.arm == 'refused')].sort_values('trade_date'); want = shares(n, A.pnl_why.to_numpy()); out = []
    for k, m in want.items():
        g = A[A.pnl_why == k]; out += list(g.index[np.sort(rng.choice(len(g), size=min(m, len(g)), replace=False))])
    J = Ev[(Ev.sit == sit) & (Ev.arm == 'joined')].sort_values('trade_date')
    return out + ([int(J.index[rng.integers(len(J))])] if len(J) else []), want


def render(nq, panels, ev, out_png, title):
    """nq: one-minute NQ bars around the trade (ns, et, high, low, close in ticks). panels: [(label, ns, low, high, [(y, text)], colour)] in points.
    ev: ns_k, ns_j, ns_e, ns_x, f (+1 long / -1 short), entry, stop, level, exit (real prices in ticks), risk, pnl (ticks, profit positive), pnl_why, cost_ticks, edge_text."""
    n = nq.sort_values('ns').reset_index(drop=True); ns = n.ns.to_numpy(); ik = SC._nearest_idx(ns, ev['ns_k']); et_k, ns_k = float(n.et.iloc[ik]), int(ns[ik])
    xs = lambda a: et_k + (np.asarray(a, dtype='int64') - ns_k) / SC.MIN_NS
    x_k, x_j, x_e, x_x = (float(xs(ev[k])) for k in ('ns_k', 'ns_j', 'ns_e', 'ns_x')); xa = xs(ns); x0 = max(x_k - 45, float(xa.min())); x1 = min(max(x_x, x_e + 90) + 4, float(xa.max()) + 1)
    f, entry, stop, level, exit_px = ev['f'], ev['entry'] * 0.25, ev['stop'] * 0.25, ev['level'] * 0.25, ev['exit'] * 0.25; target = entry + f * 2 * ev['risk'] * 0.25
    fig = plt.figure(figsize=(SC.FIG_W, SC.FIG_H), dpi=SC.DPI, facecolor=SC.BG); k = len(panels)
    gs = fig.add_gridspec(1 + k, 1, height_ratios=[6] + [2.2 if k == 2 else 3] * k, left=0.125, right=0.665, top=0.842, bottom=0.075, hspace=0.10); ax1 = fig.add_subplot(gs[0]); axs = [fig.add_subplot(gs[i + 1], sharex=ax1) for i in range(k)]
    m = (xa >= x0) & (xa <= x1); xw = xa[m]; cl, hi, lo = (n[c].to_numpy()[m] * 0.25 for c in ('close', 'high', 'low'))
    lo_y, hi_y = SC._pad_limits(min(lo.min(), stop, target, level), max(hi.max(), stop, target, level), 0.10); SC._style_axis(ax1, 'NQ, points', lo_y, hi_y, False); SC._band(ax1, x_k, x_j + 1)
    ax1.fill_between(xw + 0.5, lo, hi, color=SC.C_PRICE, alpha=0.13, lw=0, zorder=2); ax1.plot(xw + 0.5, cl, color=SC.C_PRICE, lw=1.4, zorder=4)
    for y, c in ((level, SC.C_VWAP), (stop, SC.C_STOP), (target, SC.C_TGT)):
        SC._hline(ax1, y, c, x0, x1)
    box = dict(boxstyle='round,pad=0.25', fc=SC.BG, ec='none', alpha=0.82); up = exit_px >= entry
    ax1.plot([x_e + 0.5], [entry], 'o', ms=7, mfc=SC.C_PRICE, mec=SC.BG, mew=1.3, zorder=6, clip_on=False); ax1.plot([x_x + 0.5], [exit_px], 'D', ms=7, mfc=SC.C_PRICE, mec=SC.BG, mew=1.3, zorder=6, clip_on=False)
    ax1.annotate('in', (x_e + 0.5, entry), xytext=(9, -4 if up else 4), textcoords='offset points', ha='left', va='top' if up else 'bottom', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
    ax1.annotate('out', (x_x + 0.5, exit_px), xytext=(9, 4 if up else -4), textcoords='offset points', ha='left', va='bottom' if up else 'top', color=SC.TXT, fontsize=SC.FS_BODY, bbox=box, zorder=7)
    SC._edge_labels(fig, ax1, [(level, ev['edge_text'], SC.C_VWAP), (stop, 'wrong here', SC.C_STOP), (target, 'target\n(2x the risk)', SC.C_TGT)])
    for ax, (label, pns, plo, phi, refs, col) in zip(axs, panels):
        px = xs(pns); mm = (px >= x0) & (px <= x1)
        if mm.sum() == 0:
            SC._style_axis(ax, label, 0, 1, False); ax.set_yticks([]); ax.text(0.5, 0.5, 'no data for this case', transform=ax.transAxes, ha='center', va='center', color=SC.TXT2, fontsize=SC.FS_BODY); continue
        a, b = plo[mm], phi[mm]; lo_, hi_ = SC._pad_limits(min([a.min()] + [y for y, _ in refs]), max([b.max()] + [y for y, _ in refs]), 0.12); hi_ += 0.30 * (hi_ - lo_)
        SC._style_axis(ax, label, lo_, hi_, False); SC._band(ax, x_k, x_j + 1); ax.fill_between(px[mm] + 0.5, a, b, color=col, alpha=0.25, lw=0, zorder=2); ax.plot(px[mm] + 0.5, (a + b) / 2, color=col, lw=1.4, zorder=4)
        for y, _ in refs:
            SC._hline(ax, y, SC.TXT2, x0, x1)
        SC._edge_labels(fig, ax, [(y, t, col) for y, t in refs])
    ax1.set_xlim(x0, x1); step = next(s for s in (15, 30, 60, 120, 240) if (x1 - x0) / s <= 5.5); ticks = np.arange(math.ceil(x0 / step) * step, x1, step); last = axs[-1]
    last.set_xticks(ticks); last.set_xticklabels([f'{int(t) // 60 % 24:02d}:{int(t) % 60:02d}' for t in ticks]); last.tick_params(axis='x', labelbottom=True, labelsize=SC.FS_TICK + 1)
    last.set_xlabel('New York time', color=SC.TXT2, fontsize=SC.FS_TICK + 1, labelpad=3); lines = title.split('\n')[:3]
    fig.text(0.04, 0.976, lines[0], color=SC.TXT, fontsize=SC.FS_TITLE, fontweight='bold', ha='left', va='top')
    for y, t in zip((0.940, 0.912), lines[1:]):
        fig.text(0.04, y, t, color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
    fig.text(0.04, 0.882, SC._result_text(ev).replace('\n', ' '), color=SC.TXT, fontsize=SC.FS_BODY, ha='left', va='top')
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True); fig.savefig(out_png, dpi=SC.DPI, facecolor=SC.BG); plt.close(fig)


def main(n=6):
    ep = os.path.join(FB.OUT, 'events.parquet'); assert os.path.exists(ep) and os.path.exists(os.path.join(FB.OUT, 'result.json')), 'the look has not been run: nothing to draw'
    Ev = pd.read_parquet(ep); assert Ev.trade_date.max() <= pd.Timestamp(FB.HI); B, Vv, ES, OTH = FB.load_all(); Z = GS.cash(B, Vv); fr = FB.frames(Z); et, td = Z.et.to_numpy(), Z.trade_date.to_numpy()
    night = FB.es_night(ES); MIN = L.MIN; cases = []; zns = Z.ns.to_numpy()
    for sit in FB.SITS:
        ix, want = pick(Ev, sit, n)
        for num, i in enumerate(ix, 1):
            r = Ev.loc[i]; f = int(r.f); O, H, Lo, C = fr[f]; px, why, q = GS._exit(O, H, Lo, C, et, td, int(r.ie), int(r.stop), int(r.entry) + int(FB.RR * r.risk)); assert why == r.pnl_why and px - int(r.entry) == int(r.pnl), (i, why)
            a, b, long = int(r.ns_k), int(r.ns_j) + MIN, f == 1; day = pd.Timestamp(r.trade_date); o0 = int(pd.Timestamp(day.date().isoformat() + ' 09:30', tz='America/New_York').tz_convert('UTC').value)
            nq = B[(B.ns >= a - 50 * MIN) & (B.ns <= int(zns[q]) + 100 * MIN) & (B.trade_date == r.trade_date)][['ns', 'et', 'high', 'low', 'close']]
            if sit == 'S1':
                e = ES[(ES.ns >= a - 50 * MIN) & (ES.ns <= int(zns[q]) + 100 * MIN)]; h_, l_ = night[r.trade_date]
                panels = [('ES, points', e.ns.to_numpy(), e.low.to_numpy() * 0.25, e.high.to_numpy() * 0.25, [((l_ if long else h_) * 0.25, 'ES overnight\n' + ('low' if long else 'high'))], SC.C_ES)]
            elif sit == 'S3':
                o = OTH['RTY']; i0, i1 = np.searchsorted(o['ns'], o0), np.searchsorted(o['ns'], o0 + 60 * MIN); ref = o['low'][i0:i1].min() if long else o['high'][i0:i1].max()
                panels = [('Russell, points', o['ns'], o['low'], o['high'], [(float(ref), 'Russell first-\nhour ' + ('low' if long else 'high'))], SC.C_ES)]
            else:
                panels = []
                for root, lab, col in (('ZN', '10-year note', SC.C_ES), ('6E', 'euro', SC.C_VX)):
                    o = OTH[root]; i0, i1 = np.searchsorted(o['ns'], a - FB.OTHER_BACK * MIN), np.searchsorted(o['ns'], a)
                    panels.append((lab, o['ns'], o['low'], o['high'], [(float(o['high'][i0:i1].max()), 'its range of\nthe half hour\nbefore'), (float(o['low'][i0:i1].min()), '')] if i1 > i0 else [], col))
            side = (('bought under ' if long else 'sold above ') + ('' if sit == 'S2' else 'the ') + EDGE[sit][0 if long else 1].replace('\n', ' '))
            ev = dict(ns_k=a, ns_j=int(r.ns_j), ns_e=int(r.ns_e), ns_x=int(zns[q]), f=f, entry=f * int(r.entry), stop=f * int(r.stop), level=f * int(r.level), exit=f * px, risk=int(r.risk), pnl=int(r.pnl), pnl_why=str(r.pnl_why),
                      cost_ticks=int(round(FB.COST_PTS / 0.25)), edge_text=EDGE[sit][0 if long else 1])
            title = f"{day.date()}: {NAMES[sit]}\n{side}\n{WHO[sit]} {'did not join' if r.arm == 'refused' else 'joined the break'}"
            name = f"{sit}_case_{num:02d}_{day.date()}_{r.pnl_why}{'_joined' if r.arm == 'joined' else ''}.png"; render(nq, panels, ev, os.path.join(OUT, name), title)
            cases.append(dict(sit=sit, file=name, date=str(day.date()), arm=str(r.arm), side='long' if long else 'short', exit=str(r.pnl_why), pnl_ticks=int(r.pnl), usd_one_mnq_after_costs=(float(r.pnl) - FB.COST_PTS / 0.25) * 0.5, risk_ticks=int(r.risk),
                              minutes_to_reclaim=int(r.mins))); print(name, cases[-1]['usd_one_mnq_after_costs'], flush=True)
    json.dump(dict(seed=SEED, cases=cases), open(os.path.join(OUT, 'cases.json'), 'w'), indent=1)


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 6)
