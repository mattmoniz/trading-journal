"""Day-regime log (prereg A34 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md, user 2026-11-12 "Yes register both as a log"): per trade date the opening gap in
ADR20 units and the density of the level map near the RTH open, both known at 09:30. Nightly in scripts/run_daily_calibration.sh. Writes only day_regime_log; reads no P&L
(the day P&L is joined only at the single read at 60 forward days). Forward days = trade dates from 2026-11-13; earlier dates are the rolling reference.
Stages: test | run [--dry].   Usage: ./venv/bin/python3 scripts/day_regime_log.py run"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'amt_tell_live'))
FIRST, FORWARD_FROM, OPEN_M, CLOSE_M = '2026-06-01', '2026-11-13', 570, 960


def cluster_metrics(levels, rth_open, adr):
    """(levels within 0.25 ADR of the open, most levels in any 0.05-ADR window anywhere, most levels in any 0.05-ADR window starting within 0.5 ADR of the open)."""
    s = np.sort(np.asarray(levels, float)); w = 0.05 * adr
    near = int(np.sum(np.abs(s - rth_open) <= 0.25 * adr))
    dens = int(max(np.sum((s >= x) & (s <= x + w)) for x in s)) if len(s) else 0
    starts = [x for x in s if abs(x - rth_open) <= 0.5 * adr]
    near_c = int(max(np.sum((s >= x) & (s <= x + w)) for x in starts)) if starts else 0
    return near, dens, near_c

def run_tests():
    near, dens, nc = cluster_metrics([100, 100.5, 101, 130, 131, 131.2, 131.4, 200], 100.2, 100.0)   # w = 5: 100..101 (3), 130..131.4 (4)
    assert (near, dens, nc) == (3, 4, 4), (near, dens, nc)                                            # 130 is within 0.5 x 100 = 50 of the open
    assert cluster_metrics([100, 100.5, 101, 300, 300.1, 300.2, 300.3], 100.2, 100.0)[2] == 3, 'the far cluster is outside half an ADR'
    print('unit tests: all pass')

def run(dry=False):
    import persist
    conn = persist.connect(); cu = conn.cursor()
    cu.execute(f"""SELECT ts::date::text d, (extract(hour from ts) * 60 + extract(minute from ts))::int m, open::float o, high::float h, low::float l, close::float c
                   FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s::date AND ts < CURRENT_DATE + 1 ORDER BY ts""", (FIRST,))
    by = {}
    for d, m, o, h, l, c in cu.fetchall():
        if OPEN_M <= m < CLOSE_M: by.setdefault(d, []).append((m, o, h, l, c))
    days = sorted(d for d, b in by.items() if len(b) >= 300 and b[-1][0] >= CLOSE_M - 5)               # complete RTH sessions only
    rng = {d: max(x[2] for x in by[d]) - min(x[3] for x in by[d]) for d in days}
    cu.execute("SELECT trade_date::text FROM day_regime_log"); have = {r[0] for r in cu.fetchall()}; n = 0
    for i, d in enumerate(days):
        if d in have or i < 20: continue
        adr = float(np.mean([rng[x] for x in days[i - 20:i]])); ro = by[d][0][1]; pc = by[days[i - 1]][-1][4]
        cu.execute("SELECT price::float FROM level_prices WHERE trade_date = %s", (d,)); lv = [r[0] for r in cu.fetchall()]
        if len(lv) < 5: continue                                                                      # levels not built for this date (yet)
        near, dens, nc = cluster_metrics(lv, ro, adr)
        if not dry:
            cu.execute("""INSERT INTO day_regime_log (trade_date, adr20, rth_open, prev_close, gap_adr, cluster_near_open, near_open, max_cluster, n_levels, forward)
                          VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (trade_date) DO NOTHING""", (d, adr, ro, pc, (ro - pc) / adr, nc, near, dens, len(lv), d >= FORWARD_FROM))
        n += 1
    if not dry: conn.commit()
    cu.execute("SELECT count(*) FILTER (WHERE forward), count(*) FROM day_regime_log"); f, t = cu.fetchone()
    print(f"day_regime_log: {n} new dates{' [DRY]' if dry else ''}; forward days {f} / 60 (read once at 60); total logged {t}")


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': run_tests()
    elif st == 'run': run_tests(); run(dry='--dry' in sys.argv)
    else: raise SystemExit('stage: test | run [--dry]')
