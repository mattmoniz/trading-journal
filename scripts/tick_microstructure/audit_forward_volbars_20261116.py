"""Outcome-blind audit of the forward-era 500V bars (docs/PUSH_STATE_GATE_DESIGN_20261116.md F6): per date the bar count, completeness, session coverage (bars run 18:00 ET of the previous calendar day = second 0), the RTH high / low of the bars against the DB's RTH high / low
(scratch/db_rth_hilo_forward_20261116.json), the largest gap between consecutive bars, and the RTH volume of the bars (informational only: the DB volume is not trusted for validation, hr-070). Reads only the bar files and the DB high/low json. Usage: python3 -I audit_forward_volbars_20261116.py"""
import json, os, glob, statistics
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
D = os.path.join(ROOT, 'scratch', 'volbars500_forward_20261116')
HL = json.load(open(os.path.join(ROOT, 'scratch', 'db_rth_hilo_forward_20261116.json')))
RTH0, RTH1 = 15.5 * 3600, 22 * 3600     # 09:30 and 16:00 ET in seconds after the 18:00 ET session start
rows = []
for fp in sorted(glob.glob(os.path.join(D, '*.bars.tsv'))):
    d = os.path.basename(fp)[:10]; bars = [l.rstrip('\n').split('\t') for l in open(fp)]
    n = len(bars); comp = sum(1 for b in bars if b[11] == '1')
    st = [float(b[1]) for b in bars]; en = [float(b[2]) for b in bars]; hi = [float(b[4]) for b in bars]; lo = [float(b[5]) for b in bars]; vol = [float(b[7]) for b in bars]
    rth = [i for i in range(n) if en[i] > RTH0 and st[i] < RTH1]
    bh = max(hi[i] for i in rth) if rth else float('nan'); bl = min(lo[i] for i in rth) if rth else float('nan')
    gap = max((st[i + 1] - en[i]) for i in range(n - 1)) if n > 1 else 0.0
    dh, dl = HL.get(d, [float('nan')] * 2)
    rows.append(dict(d=d, n=n, incomplete=n - comp, first=st[0], last=en[-1], dh=bh - dh, dl=bl - dl, gap=gap, rthv=sum(vol[i] for i in rth), rthbars=len(rth)))
print(f'{len(rows)} dates, bars per date median {statistics.median(r["n"] for r in rows):.0f} (min {min(r["n"] for r in rows)}, max {max(r["n"] for r in rows)}); incomplete bars: {sum(r["incomplete"] for r in rows)} (the last bar of a session is normally the only one)')
bad = [r for r in rows if abs(r['dh']) > 0.25 or abs(r['dl']) > 0.25]
print(f'RTH high / low of the bars minus the DB RTH high / low: {len(rows) - len(bad)} dates within one tick (0.25) on both; {len(bad)} dates differ')
for r in bad: print(f"   {r['d']}: high diff {r['dh']:+.2f}, low diff {r['dl']:+.2f}, rth bars {r['rthbars']}, rth volume {r['rthv']:.0f}")
print('session coverage: first bar start (s after 18:00 ET) max %.0f; last bar end min %.0f (a full session ends near 82800 = 17:00 ET)' % (max(r['first'] for r in rows), min(r['last'] for r in rows)))
short = [r for r in rows if r['last'] < 79000]
print(f'dates whose bars end before 16:00 ET ({len(short)}): ' + ', '.join(f"{r['d']} ({r['last']:.0f}s)" for r in short[:12]))
gaps = sorted(rows, key=lambda r: -r['gap'])[:5]; print('largest gaps between consecutive bars (s): ' + '; '.join(f"{r['d']} {r['gap']:.0f}" for r in gaps))
print('RTH volume of the bars (informational): median %.0f, min %.0f (%s), max %.0f (%s)' % (statistics.median(r['rthv'] for r in rows), min(r['rthv'] for r in rows), min(rows, key=lambda r: r['rthv'])['d'], max(r['rthv'] for r in rows), max(rows, key=lambda r: r['rthv'])['d']))
