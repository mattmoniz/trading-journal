"""Row 620 follow-on: render the user's Market Depth Historical Graph from the 10-second max-size grid (wall_chart_grid.py), to check the emulation against their screenshots.
Brightness per the Sierra doc + the user's settings: each bar block = the MAX size at that price in the bar; share = (size - min) / (max - min) over the VISIBLE bars;
Range 0 <= 10%, Range 1 10-60%, Range 2 60-99% (or 60-90% on the crude chart), Range 3 above. Price line = the mid per slot (best bid / ask from the grid).
  render ROOT START_ET END_ET BAR_MIN [PNG] [--hi 0.99]   e.g. render CL '2026-12-15 15:00' '2026-12-16 09:45' 5"""
import glob
import os
import sys

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
from wall_chart_grid import OUT  # noqa: E402

EPOCH = pd.Timestamp('1899-12-30', tz='UTC')


def load(root, start, end):
    parts = []
    for p in sorted(glob.glob(os.path.join(OUT, root, '*.npz'))):
        d = pd.Timestamp(os.path.basename(p)[:10])
        if d < start.normalize() - pd.Timedelta(days=1) or d > end.normalize() + pd.Timedelta(days=1): continue
        z = np.load(p); r = z['rows'].astype(np.int64); st = z['slot_t']; tick = float(z['tick']); base = int(z['base'])
        t = (EPOCH + pd.to_timedelta(st[r[:, 0]], unit='us')).tz_convert('America/New_York').tz_localize(None)
        parts.append(pd.DataFrame({'t': t, 'side': r[:, 1], 'px': np.round((r[:, 2] + base) * tick, 6), 'q': r[:, 3]}))
    D = pd.concat(parts); return D[(D.t >= start) & (D.t < end)].drop_duplicates(['t', 'side', 'px'], keep='last'), tick


def render(root, start, end, bar_min, png, hi=0.99, ax=None, mark=None, title=None):
    start, end = pd.Timestamp(start), pd.Timestamp(end); D, tick = load(root, start, end)
    if str(bar_min).startswith('V'):   # volume bars from the .scid ticks (wall_volbars.py); a 10-s slot goes to the bar open at its start
        from wall_volbars import bar_starts
        to_us = lambda ts: int((pd.Timestamp(ts).tz_localize('America/New_York').tz_convert('UTC') - EPOCH).total_seconds() * 1e6)
        bs = bar_starts(root, to_us(start), to_us(end), int(str(bar_min)[1:])); bst = (EPOCH + pd.to_timedelta(bs, unit='us')).tz_convert('America/New_York').tz_localize(None)
        key = lambda tt: pd.DatetimeIndex(bst[np.clip(np.searchsorted(bst.values, pd.DatetimeIndex(tt).values, side='right') - 1, 0, len(bst) - 1)])
    else:
        key = lambda tt: pd.DatetimeIndex(tt).floor(f'{bar_min}min')
    D['bar'] = key(D.t); Bm = D.groupby(['bar', 'side', 'px']).q.max().reset_index()
    mid = D.groupby('t').apply(lambda g: (g[g.side == 0].px.max() + g[g.side == 1].px.min()) / 2); bars = mid.groupby(key(mid.index)).agg(['first', 'max', 'min', 'last'])
    lo, hi_q = Bm.q.min(), Bm.q.max(); Bm['share'] = (Bm.q - lo) / max(hi_q - lo, 1)
    Bm['rng'] = np.select([Bm.share <= 0.10, Bm.share <= 0.60, Bm.share <= hi], [0, 1, 2], 3)
    plo, phi = bars['min'].min() - 60 * tick, bars['max'].max() + 60 * tick; Bm = Bm[(Bm.px >= plo) & (Bm.px <= phi)]
    cols = {0: ['#1b2433', '#3a5a8c', '#6fa8ff', '#ffffff'], 1: ['#2b1f1f', '#8c4a3a', '#ff8a6f', '#ffffff']}
    xs = {b: i for i, b in enumerate(sorted(set(Bm.bar) | set(bars.index)))}
    own = ax is None
    if own: fig, ax = plt.subplots(figsize=(22, 10), facecolor='black')
    ax.set_facecolor('black')
    for (side, rng), g in Bm.groupby(['side', 'rng']):
        if rng == 0: continue   # Range 0 (<= 10%) drawn as background, like the user's near-black blocks
        ax.scatter([xs[b] for b in g.bar], g.px, marker='_', s=60, linewidths=2.2 if rng >= 2 else 1.2, color=cols[side][rng], alpha=0.95 if rng >= 2 else 0.6)
    for b, r in bars.iterrows():
        x = xs[b]; ax.vlines(x, r['min'], r['max'], color='#e5e7eb', lw=1); ax.hlines(r['last'], x, x + 0.4, color='#e5e7eb', lw=1)
    ticks = list(xs)[:: max(1, len(xs) // 24)]; ax.set_xticks([xs[b] for b in ticks]); ax.set_xticklabels([b.strftime('%m-%d %H:%M') for b in ticks], rotation=45, color='#cbd5e1', fontsize=11)
    ax.tick_params(axis='y', colors='#cbd5e1', labelsize=11); ax.yaxis.tick_right(); ax.set_ylim(plo, phi); ax.grid(False)
    if mark is not None:   # (price, ET time): the wall being shown, a yellow tick at the right edge + a dotted line
        ax.axhline(mark[0], color='#facc15', lw=0.8, ls=':', alpha=0.8)
        tb = key([pd.Timestamp(mark[1])])[0]
        if tb in xs: ax.scatter([xs[tb]], [mark[0]], marker='o', s=60, facecolors='none', edgecolors='#facc15', linewidths=1.5)
    ax.set_title(title or f'{root} {bar_min}{"" if str(bar_min).startswith("V") else "-min"} depth history redrawn from the recorded book (bid blue, ask red; brighter = larger share of the visible max {hi_q}; Range 0 hidden)', color='#e5e7eb', fontsize=13)
    if own: fig.tight_layout(); fig.savefig(png, dpi=90, facecolor='black'); print(png, 'bars', len(bars), 'visible max size', hi_q)
    return len(bars), hi_q


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] != ['render']: sys.exit(__doc__)
    hi = float(a[a.index('--hi') + 1]) if '--hi' in a else 0.99; a = [x for i, x in enumerate(a) if x != '--hi' and (i == 0 or a[i - 1] != '--hi')]
    render(a[1], a[2], a[3], a[4] if a[4].startswith('V') else int(a[4]), a[5] if len(a) > 5 and not a[5].startswith('--') else f'/tmp/claude-1000/s/878808773731/scratchpad/{a[1]}_{a[4]}m.png', hi)
