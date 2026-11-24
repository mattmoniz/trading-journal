"""Unit checks for build_bars_5m.py (prereg docs/POC_ESCAPE_RATIO_PREREG_20261124.md step 1). Reads bars and ticks only, no outcome."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import build_bars_5m as B
from ml_meta_labeling.db import get_connection
fails = 0
def ok(name, cond, extra=''):
    global fails; print(('PASS' if cond else 'FAIL'), name, extra); fails += 0 if cond else 1
# POC / value area on hand-made histograms
p = np.array([100.0, 100.25, 100.5, 100.75, 101.0]); v = np.array([10, 50, 20, 50, 5.0])
ok('POC tie -> closest to mid of range (100.5 mid; 100.25 and 100.75 equidistant -> lower)', B.poc_of(p, v, 100.0, 101.0) == 100.25)
ok('POC unique max', B.poc_of(p, np.array([1, 2, 30, 4, 5.0]), 100, 101) == 100.5)
hi, lo = B.value_area(p, np.array([1, 2, 30, 4, 5.0]), 100.5)
ok('VA = POC alone when POC holds >= 70% (30/42)', (hi, lo) == (100.5, 100.5), f'{hi},{lo}')
hi, lo = B.value_area(p, np.array([1, 2, 25, 4, 10.0]), 100.5)
ok('VA grows toward the larger side (25 -> +4 -> +10 = 39/42)', (hi, lo) == (101.0, 100.5), f'{hi},{lo}')
# OHLCV vs the DB's own minute bars aggregated to 5 minutes (repaired, tick-verified era and older dates)
conn = get_connection(); cur = conn.cursor()
for d in ['2023-06-14', '2024-03-12', '2025-02-20']:
    B.build(d)
    mine = pd.read_parquet(os.path.join(B.OUT, f'{d}.parquet')).set_index('bar')
    cur.execute("""SELECT to_char(date_trunc('hour', ts) + floor(extract(minute from ts)/5) * interval '5 min', 'YYYY-MM-DD HH24:MI:SS') b,
                   (array_agg(open ORDER BY ts))[1]::float o, max(high)::float h, min(low)::float l, (array_agg(close ORDER BY ts DESC))[1]::float c, sum(volume)::float v, sum(ask_volume)::float av, sum(bid_volume)::float bv
                   FROM price_bars_primary WHERE symbol='NQ' AND ts >= %s::timestamp + time '09:30' AND ts < %s::timestamp + time '16:00' GROUP BY 1 ORDER BY 1""", (d, d))
    db = pd.DataFrame(cur.fetchall(), columns=['bar', 'o', 'h', 'l', 'c', 'v', 'av', 'bv']).set_index('bar')
    j = db.join(mine, rsuffix='_t', how='inner')
    px = ((j.o == j.o_t) & (j.h == j.h_t) & (j.l == j.l_t) & (j.c == j.c_t)).mean(); vr = (j.v_t.sum() / j.v.sum()); dr = ((j.av_t - j.bv_t).sum() / (j.av - j.bv).sum()) if (j.av - j.bv).sum() else float('nan')
    ok(f'{d} RTH 5m OHLC equal to DB aggregate', len(j) == 78 and px >= 0.98, f'(bars {len(j)}, OHLC-equal {px:.3f}, volume ratio {vr:.3f}, delta ratio {dr:.3f})')
    ok(f'{d} volume within 1% of DB', abs(vr - 1) < 0.01)
    ok(f'{d} POC / VA inside the bar', ((mine.poc >= mine.l) & (mine.poc <= mine.h) & (mine.val <= mine.poc) & (mine.vah >= mine.poc)).all())
print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
