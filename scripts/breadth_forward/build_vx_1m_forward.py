"""Forward-capable copy of scratch/build_vx_1m_cache_20261119.py (the row-252 / 11-19 VX source; hr-022: same logic, only parametrised).

Changes vs the original, nothing else:
- chain = every VX*_FUT_CFE.scid from VXN26 on (sorted by expiry) instead of a fixed list;
- the roll backstop date is COMPUTED: CFE VIX expiry = the Wednesday 30 days before the 3rd Friday of the following month; backstop =
  expiry - 5 days (the Friday before). This reproduces the original's hand list exactly (asserted below);
- end date = a parameter (default: today ET), output path = a parameter.
Usage: build_vx_1m_forward.py [--end YYYY-MM-DD] [--out PATH]
"""
import argparse, datetime, glob, json, os, re, struct
from collections import defaultdict
from zoneinfo import ZoneInfo

SC_EPOCH = datetime.datetime(1899, 12, 30)
ET = ZoneInfo('America/New_York')
UTC = datetime.timezone.utc
DATA = '/mnt/c/SierraChart-DTC/Data'
START = '2026-06-15'
MON = {c: i + 1 for i, c in enumerate('FGHJKMNQUVXZ')}
ORIGINAL_GRID_CHAIN = ['VXN26', 'VXQ26', 'VXU26', 'VXV26', 'VXX26', 'VXZ26', 'VXF27']   # the 11-19 file's CHAIN (its minute grid)
FROZEN_GRID_END = '2026-11-19 00:00:00'
ORIGINAL_CUTOFF = {'VXN26': '2026-07-17', 'VXQ26': '2026-08-14', 'VXU26': '2026-09-11', 'VXV26': '2026-10-16', 'VXX26': '2026-11-13'}


def third_friday(y, m):
    d = datetime.date(y, m, 1)
    return d + datetime.timedelta(days=(4 - d.weekday()) % 7 + 14)


def cutoff(sym):
    m = re.match(r'VX([FGHJKMNQUVXZ])(\d{2})$', sym)
    y, mo = 2000 + int(m.group(2)), MON[m.group(1)]
    ny, nm = (y + 1, 1) if mo == 12 else (y, mo + 1)
    expiry = third_friday(ny, nm) - datetime.timedelta(days=30)
    return (expiry - datetime.timedelta(days=5)).isoformat()


def key(sym):
    m = re.match(r'VX([FGHJKMNQUVXZ])(\d{2})$', sym)
    return (2000 + int(m.group(2))) * 100 + MON[m.group(1)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--end', default=(datetime.datetime.now(ET).date() + datetime.timedelta(days=1)).isoformat(),
                    help='exclusive end date (ET); default tomorrow, so a 17:05 run includes today')
    ap.add_argument('--out', default='/home/mmoniz/trading-journal/scratch/breadth_forward/vx_1m_forward.json')
    a = ap.parse_args()
    for s, c in ORIGINAL_CUTOFF.items():
        assert cutoff(s) == c, (s, cutoff(s), c)
    syms = sorted({re.match(r'(VX[FGHJKMNQUVXZ]\d{2})_FUT_CFE\.scid$', os.path.basename(p)).group(1)
                   for p in glob.glob(f'{DATA}/VX*_FUT_CFE.scid') if re.match(r'VX[FGHJKMNQUVXZ]\d{2}_FUT_CFE\.scid$', os.path.basename(p))}, key=key)
    chain = [s for s in syms if key(s) >= key('VXN26')]
    per_sym_min = {s: {} for s in chain}
    rth_vol = defaultdict(lambda: defaultdict(int))
    for sym in chain:
        path = f'{DATA}/{sym}_FUT_CFE.scid'
        n = (os.path.getsize(path) - 56) // 40
        with open(path, 'rb') as fp:
            fp.seek(56)
            data = fp.read(n * 40)
        for i in range(0, len(data), 40):
            t_us, o, h, l, c, nv, v, bv, av = struct.unpack_from('<qffffIIII', data, i)
            if c <= 0 or c > 200:
                continue
            dt_et = (SC_EPOCH + datetime.timedelta(microseconds=t_us)).replace(tzinfo=UTC).astimezone(ET)
            d = dt_et.strftime('%Y-%m-%d')
            if d < START or d >= a.end:
                continue
            per_sym_min[sym][dt_et.strftime('%Y-%m-%d %H:%M:00')] = c
            hm = dt_et.hour * 60 + dt_et.minute
            if 570 <= hm < 960:
                rth_vol[d][sym] += v
    roll_events, k = [], 0
    for d in sorted(rth_vol):
        if k + 2 >= len(chain):
            break
        cur, nxt = chain[k], chain[k + 1]
        v_cur, v_nxt = rth_vol[d].get(cur, 0), rth_vol[d].get(nxt, 0)
        exp_hit = d >= cutoff(cur)
        if (v_nxt > v_cur and v_nxt > 0) or exp_hit:
            roll_events.append((f'{d} 18:00:00', k + 1, cur, nxt, v_cur, v_nxt, exp_hit))
            k += 1
    # Minute grid (J205 fix 2: history must never change when a new contract lists or the chain rolls):
    # - before FROZEN_GRID_END: exactly the 11-19 file's grid = the union of its 7 contracts' minutes (VXN26..VXF27), byte-identical;
    # - from FROZEN_GRID_END on: a minute is a row only if the ACTIVE pair (s1, s2) traded in it, so a far-dated contract's minutes
    #   can never add carried-forward rows, before or after any roll.
    grid_old = set(m for s in ORIGINAL_GRID_CHAIN if s in per_sym_min for m in per_sym_min[s] if m < FROZEN_GRID_END)
    grid_new = set(m for s in chain for m in per_sym_min[s] if m >= FROZEN_GRID_END)
    rows, cur_idx, ev_i = [], 0, 0
    last_px = {s: None for s in chain}
    for ts in sorted(grid_old | grid_new):
        while ev_i < len(roll_events) and ts >= roll_events[ev_i][0]:
            cur_idx = roll_events[ev_i][1]
            ev_i += 1
        for s in chain:
            if ts in per_sym_min[s]:
                last_px[s] = per_sym_min[s][ts]
        s1, s2 = chain[cur_idx], chain[cur_idx + 1]
        if ts >= FROZEN_GRID_END and ts not in per_sym_min[s1] and ts not in per_sym_min[s2]:
            continue
        p1, p2 = last_px[s1], last_px[s2]
        if p1 is not None and p2 is not None:
            rows.append({'ts': ts, 'c1': s1, 'c2': s2, 'vx1': round(p1, 4), 'vx2': round(p2, 4), 'spread': round(p2 - p1, 4)})
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    tmp = a.out + '.tmp'
    with open(tmp, 'w') as fp:
        json.dump({'rolls': roll_events, 'bars': rows}, fp)
    os.replace(tmp, a.out)
    print(json.dumps(dict(out=a.out, bars=len(rows), last=rows[-1]['ts'] if rows else None, rolls=[r[:4] for r in roll_events])))


if __name__ == '__main__':
    main()
