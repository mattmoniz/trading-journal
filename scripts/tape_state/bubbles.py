"""Delta Dynamics 'Big Trades' orders from the tick store (the user's chart setting, docs/BUBBLE_ABSORPTION_PREREG_20261020.md addendum D):
consecutive same-side prints at most 1 ms apart (chained from the last print) are one order; a bubble = an order of >= 70 contracts.
Same rule as scripts/tick_microstructure/extract_cells_20261020.py cells_for_path (AGG_GAP_US = 1000), ported to tick-store arrays; parity-checked against
scratch/orders_20261020/<date>.tsv by `python bubbles.py --parity <date>`."""
import sys, os
import numpy as np
from numba import njit
AGG_GAP_US, BUBBLE = 1000, 70


@njit(cache=True)
def orders(ts, px, sz, sd):
    """Returns (first tick index, last tick index, side, size, vwap) per order; sd 0 (unknown) never chains."""
    n = len(ts); a0 = np.empty(n, np.int64); a1 = np.empty(n, np.int64); s_ = np.empty(n, np.int64); q = np.empty(n); vw = np.empty(n); m = -1
    for i in range(n):
        if m >= 0 and sd[i] != 0 and sd[i] == s_[m] and ts[i] - ts[a1[m]] <= AGG_GAP_US:
            a1[m] = i; q[m] += sz[i]; vw[m] += px[i] * sz[i]
        else:
            m += 1; a0[m] = i; a1[m] = i; s_[m] = sd[i]; q[m] = sz[i]; vw[m] = px[i] * sz[i]
    m += 1
    return a0[:m], a1[:m], s_[:m], q[:m], vw[:m] / q[:m]


if __name__ == '__main__' and sys.argv[1:2] == ['--parity']:
    HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'msm'))
    import store, pandas as pd, datetime
    from zoneinfo import ZoneInfo
    d = sys.argv[2]; s = store.load_session(d); ET = ZoneInfo('America/New_York')
    et = pd.to_datetime(s.ts_us, unit='us', utc=True).dt.tz_convert(ET); m = et.dt.hour * 60 + et.dt.minute; k = ((m >= 570) & (m < 960)).to_numpy()
    s = s[k]; a0, a1, sd, q, vw = orders(s.ts_us.to_numpy(np.int64), s.price.to_numpy(float), s['size'].to_numpy(float), s.side.to_numpy(np.int64))
    mine = pd.DataFrame({'side': np.where(sd > 0, 'B', np.where(sd < 0, 'S', 'U')), 'size': q, 'vwap': vw})
    mine = mine[(mine['size'] >= 20) & (mine.side != 'U')]
    ref = pd.read_csv(os.path.join(HERE, '..', '..', 'scratch', 'orders_20261020', d + '.tsv'), sep='\t', header=None, names=['side', 'sec', 'size', 'vwap', 'n'])
    for lab, x in (('mine', mine), ('ref', ref)):
        print(lab, 'orders>=20', len(x), '>=70', int((x['size'] >= 70).sum()), 'buy>=70', int(((x['size'] >= 70) & (x.side == 'B')).sum()), 'vol>=70', int(x[x['size'] >= 70]['size'].sum()))
