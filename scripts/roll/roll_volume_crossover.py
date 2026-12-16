# Roll-volume crossover (2026-12-14, the user's question: switch when the volume moves, not on a fixed date; claim roll_volume_crossover_monday_20261214).
# Nightly (run_daily_calibration.sh): `--json <out>` writes every completed roll's crossover vs the order switch day (Monday of expiry week =
# expiry - 4 days, server/services/sierraChart/contractSymbol.js); the rollReady health item warns if a roll ever crossed BEFORE that Monday. Reads Sierra .dly daily files
# (Date, O, H, L, C, Volume, OpenInterest) per NQ contract; for each adjacent pair finds the volume and open-interest crossover days and
# places them against roll Thursday (8 days before expiry = the order code's switch) and expiry (3rd Friday). Read-only; no outcome labels.
import sys, os, datetime as dt, json
JSON_OUT = None
if '--json' in sys.argv:
    k = sys.argv.index('--json'); JSON_OUT = sys.argv[k + 1]; del sys.argv[k:k + 2]
D = sys.argv[1]; root = sys.argv[2] if len(sys.argv) > 2 else 'NQ'
FMT = sys.argv[3] if len(sys.argv) > 3 else '{root}{L}{yy}.dly'   # e.g. '{root}{L}{y1}.CME.dly' for MNQZ4.CME.dly
MON = {'H': 3, 'M': 6, 'U': 9, 'Z': 12}
def third_friday(y, m):
    d = dt.date(y, m, 1); n = 0
    while True:
        if d.weekday() == 4:
            n += 1
            if n == 3: return d
        d += dt.timedelta(days=1)
def load(code):
    L, yy = code[0], code[1:]
    p = os.path.join(D, FMT.format(root=root, L=L, yy=yy, y1=yy[-1])); out = {}
    if not os.path.exists(p): return None
    for line in open(p):
        if line.startswith('Date'): continue
        f = [x.strip() for x in line.split(',')]
        if len(f) < 7: continue
        d = dt.date(*map(int, f[0].split('/'))); out[d] = (float(f[5]), float(f[6]))
    return out
seq = []
for y in range(2016, 2028):
    for L in 'HMUZ':
        c = f'{L}{y % 100:02d}'
        if load(c) is not None: seq.append((c, third_friday(y, MON[L])))
seq.sort(key=lambda x: x[1])
rows = []
for (oc, oexp), (nc, nexp) in zip(seq, seq[1:]):
    o, n = load(oc), load(nc); roll_thu = oexp - dt.timedelta(days=8)
    days = sorted(d for d in set(o) | set(n) if oexp - dt.timedelta(days=21) <= d <= oexp)
    print(f'\n{root}{oc} -> {root}{nc}  expiry {oexp}  roll Thursday {roll_thu}')
    print('  date        wd  old_vol    new_vol   new_share  old_OI    new_OI')
    vx = ox = None
    for d in days:
        ov, ooi = o.get(d, (0, 0)); nv, noi = n.get(d, (0, 0))
        sh = nv / (ov + nv) if ov + nv > 0 else float('nan')
        if vx is None and nv > ov and ov + nv > 0: vx = d
        if ox is None and noi > ooi and noi > 0: ox = d
        print(f'  {d} {d.strftime("%a")} {ov:9.0f} {nv:9.0f}   {sh:6.1%}  {ooi:9.0f} {noi:9.0f}')
    bd = lambda a, b: (None if a is None else int(sum(1 for i in range((min(a, b) - dt.date.min).days, (max(a, b) - dt.date.min).days) if (dt.date.min + dt.timedelta(days=i)).weekday() < 5) * (1 if a >= b else -1)))
    switch_mon = oexp - dt.timedelta(days=4)
    rows.append({'pair': f'{oc}>{nc}', 'expiry': str(oexp), 'roll_thu': str(roll_thu), 'switch_monday': str(switch_mon), 'vol_cross': str(vx) if vx else None, 'oi_cross': str(ox) if ox else None,
                 'crossed_before_switch': (vx < switch_mon) if vx else None,
                 'vol_cross_vs_roll_thu_bd': bd(vx, roll_thu), 'oi_cross_vs_roll_thu_bd': bd(ox, roll_thu)})
if JSON_OUT:
    os.makedirs(os.path.dirname(JSON_OUT) or '.', exist_ok=True)
    json.dump({'root': root, 'written': dt.datetime.now().isoformat(timespec='seconds'), 'rolls': rows}, open(JSON_OUT, 'w'), indent=1)
print('\nSUMMARY (business days relative to roll Thursday; negative = before)')
for r in rows: print(' ', json.dumps(r))
