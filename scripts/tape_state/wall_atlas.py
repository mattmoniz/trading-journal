"""Picture atlas for the user (row 620 follow-on): the largest lasting crude / gold walls price came near, each drawn three ways (volume bars, 5-min, 30-min) from the
recorded book, so the user can say whether the redraw flags what their eye flags. Pictures only (the explore looks for these days are logged: 1660-1667).
Run: scratch/.venv/bin/python -I -W ignore scripts/tape_state/wall_atlas.py [N_PER_MARKET]"""
import glob
import os
import sys

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402
from wall_chart_render import render  # noqa: E402

VBAR = {'CL': 'V100', 'GC': 'V250'}; OUTD = '/tmp/claude-1000/s/878808773731/scratchpad/atlas'; END = {1: 'faded / pulled', 2: 'traded through', 3: 'still there at file end'}


def biggest(root, n):
    rows = []
    for p in sorted(glob.glob(os.path.join(M.OUT, root, '*.npz'))):
        z = np.load(p); W = z['walls'].astype(np.int64); wt = z['wt']; life = (wt[:, 1] - wt[:, 0]) / 6e7
        m = (life >= 30) & (W[:, 0] != 1) & (W[:, 0] != 2)
        for i in np.where(m)[0]:
            rows.append(dict(root=root, date=os.path.basename(p)[:10], side='bid' if W[i, 1] == 0 else 'offer', price=round((W[i, 2] + int(z['base'])) * float(z['tick']), 4),
                             q=int(W[i, 3]), life=round(float(life[i])), code=int(W[i, 4]), ts=wt[i, 0], te=wt[i, 1]))
    T = pd.DataFrame(rows).sort_values('q', ascending=False).drop_duplicates(['date', 'side', 'price']).drop_duplicates(['price']).head(n)
    et = lambda us: (M.EPOCH + pd.Timedelta(microseconds=int(us))).tz_convert('America/New_York').tz_localize(None)
    T['t_start'] = T.ts.map(et); T['t_end'] = T.te.map(et); return T


def main(n):
    os.makedirs(OUTD, exist_ok=True); out = []
    for root in ('CL', 'GC'):
        for k, r in enumerate(biggest(root, n).itertuples()):
            a, b = r.t_start - pd.Timedelta(hours=3), r.t_end + pd.Timedelta(hours=3)
            if b - a > pd.Timedelta(hours=20): b = a + pd.Timedelta(hours=20)
            fig, axs = plt.subplots(3, 1, figsize=(20, 22), facecolor='black'); mark = (r.price, r.t_start)
            lab = f'{root} {r.side} {r.price} - up to {r.q} contracts, lasted {r.life} min ({r.t_start:%m-%d %H:%M} to {r.t_end:%H:%M}), {END[r.code]}'
            for ax, (bm, s0, s1) in zip(axs, ((VBAR[root], a, b), (5, a, b), (30, r.t_start - pd.Timedelta(hours=24), r.t_end + pd.Timedelta(hours=24)))):
                try:
                    render(root, str(s0), str(s1), bm, None, 0.99, ax=ax, mark=mark, title=f'{bm if str(bm).startswith("V") else str(bm) + "-min"}: {lab}')
                except Exception as e:  # a window with no data (weekend edge) is skipped, not fatal
                    ax.set_title(f'{bm}: no data ({e.__class__.__name__})', color='#e5e7eb')
            fig.tight_layout(); png = os.path.join(OUTD, f'{root}_{k + 1}_{r.side}_{r.price}.png'); fig.savefig(png, dpi=70, facecolor='black'); plt.close(fig); out.append(png); print(png, lab)
    return out


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
