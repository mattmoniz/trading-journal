"""Scores the blind reliability audit (docs/CLIP_AUDIT_PREREG_20261116.md gates G1-G5). Opens the key ONLY here. No outcome of any kind is read.
Inputs under scratch/clip_audit_20261116/: key.json, baseline.json, user_sheet_order.json (clip number -> uuid), claude_readings.jsonl, hydrogen_readings.json (a JSON array of the same objects), user_labels.json ({"1": {"lean": "TRADE|SIT_OUT", "side": "LONG|SHORT|EITHER|NONE", "word": "..."}, ...} for the 20 originals).
Usage: python3 scripts/clip_audit/score_audit.py"""
import os, json, random
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')); D = os.path.join(ROOT, 'scratch', 'clip_audit_20261116')
load = lambda n: json.load(open(os.path.join(D, n)))
key, base, order = load('key.json'), load('baseline.json'), load('user_sheet_order.json')
claude = {r['clip']: r for r in map(json.loads, open(os.path.join(D, 'claude_readings.jsonl')))}
hyd = {r['clip']: r for r in load('hydrogen_readings.json')} if os.path.exists(os.path.join(D, 'hydrogen_readings.json')) else {}
user = load('user_labels.json') if os.path.exists(os.path.join(D, 'user_labels.json')) else {}
SIDE = {'LONG_ONLY': 'LONG', 'SHORT_ONLY': 'SHORT', 'EITHER': 'EITHER', 'NONE': 'NONE', 'LONG': 'LONG', 'SHORT': 'SHORT'}
side = lambda r: SIDE.get(r.get('side'), r.get('side'))

def ac1(a, b):
    n = len(a); cats = sorted(set(a) | set(b))
    if n == 0 or len(cats) < 2: return float('nan') if n == 0 else (1.0 if all(x == y for x, y in zip(a, b)) else 0.0)
    pa = sum(x == y for x, y in zip(a, b)) / n; pe = sum(((a.count(c) + b.count(c)) / (2 * n)) * (1 - (a.count(c) + b.count(c)) / (2 * n)) for c in cats) / (len(cats) - 1)
    return (pa - pe) / (1 - pe) if pe < 1 else 1.0

def ci(a, b, B=2000):
    rng = random.Random(7); n = len(a); xs = []
    for _ in range(B):
        idx = [rng.randrange(n) for _ in range(n)]; v = ac1([a[i] for i in idx], [b[i] for i in idx])
        if v == v: xs.append(v)
    xs.sort(); return xs[int(0.025 * len(xs))], xs[int(0.975 * len(xs))]

orig = [u for u, k in key.items() if not k['flip'] and k['duplicate_of'] is None]; flips = {u: k['duplicate_of'] for u, k in key.items() if k['flip']}; dups = {u: k['duplicate_of'] for u, k in key.items() if not k['flip'] and k['duplicate_of']}
print(f'originals {len(orig)}, flips {len(flips)}, duplicates {len(dups)}')
for name, R in (('Claude', claude), ('Hydrogen', hyd)):
    if not R: print(f'\n{name}: no readings file'); continue
    print(f'\n===== {name} ({len(R)} readings) =====')
    g1 = [(R[u]['lean'] == R[o]['lean'], R[u]['word'] == R[o]['word']) for u, o in dups.items() if u in R and o in R]
    print(f'G1 test-retest on {len(g1)} duplicate pairs: lean same {sum(x for x, _ in g1)}, word same {sum(y for _, y in g1)} (needs >= 4 of 5 each): {"PASS" if sum(x for x, _ in g1) >= 4 and sum(y for _, y in g1) >= 4 else "FAIL"}')
    fl = [(u, o) for u, o in flips.items() if u in R and o in R]; same = sum(R[u]['lean'] == R[o]['lean'] for u, o in fl); a1 = ac1([R[o]['lean'] for u, o in fl], [R[u]['lean'] for u, o in fl])
    inv = {'PUSH_UP': 'PUSH_DOWN', 'PUSH_DOWN': 'PUSH_UP', 'ONE_TIMEFRAME_UP': 'ONE_TIMEFRAME_DOWN', 'ONE_TIMEFRAME_DOWN': 'ONE_TIMEFRAME_UP'}
    dw = [(R[o]['word'], R[u]['word']) for u, o in fl if R[o]['word'] in ('PUSH_UP', 'PUSH_DOWN')]; used = 'word'
    if len(dw) < 4: dw = [(R[o]['auction_state'], R[u]['auction_state']) for u, o in fl if R[o]['auction_state'] in ('ONE_TIMEFRAME_UP', 'ONE_TIMEFRAME_DOWN')]; used = 'auction_state'
    invp = sum(inv.get(x) == y for x, y in dw) / len(dw) if dw else float('nan'); sw = [(side(R[o]), side(R[u])) for u, o in fl if side(R[o]) in ('LONG', 'SHORT')]; swp = sum({'LONG': 'SHORT', 'SHORT': 'LONG'}[x] == y for x, y in sw) / len(sw) if sw else float('nan')
    print(f'G2 mirror flip on {len(fl)} pairs: lean unchanged {same} of {len(fl)} (needs >= 8; AC1 {a1:.2f}, needs >= 0.75); direction inversion by {used}: {sum(inv.get(x) == y for x, y in dw)} of {len(dw)} = {invp:.0%} (needs >= 90%); side swapped LONG<->SHORT {swp:.0%} of {len(sw)}: {"PASS" if same >= 8 and a1 >= 0.75 and invp >= 0.9 else "FAIL"}')
    if not user: continue
    uu = [(order[n], user[n]) for n in sorted(user, key=int) if order[n] in R]; rl, ul = [R[u]['lean'] for u, _ in uu], [x['lean'] for _, x in uu]; g4 = ac1(rl, ul); lo, hi = ci(rl, ul)
    bl = [('SIT_OUT' if base[u]['range60_rank'] is not None and base[u]['range60_rank'] > 2 / 3 else 'TRADE') for u, _ in uu]; gb = ac1(bl, ul)
    print(f'G4 {name} vs user on lean: AC1 {g4:.2f} [{lo:.2f}, {hi:.2f}] over {len(uu)} clips (needs >= 0.60): {"PASS" if g4 >= 0.6 else "FAIL"}')
    print(f'G5 baseline (60-minute range rank > 2/3 -> SIT_OUT) vs user: AC1 {gb:.2f}; reader minus baseline {g4 - gb:+.2f} (needs >= +0.10): {"PASS" if g4 - gb >= 0.10 else "FAIL"}')
    print(f'descriptive: side AC1 vs user {ac1([side(R[u]) for u, _ in uu], [x["side"] for _, x in uu]):.2f}; word agreement {sum(R[u]["word"] == x["word"] for u, x in uu)} of {len(uu)}; opposite-side picks {sum({"LONG": "SHORT", "SHORT": "LONG"}.get(side(R[u])) == x["side"] for u, x in uu)}')
if claude and hyd:
    both = [u for u in orig if u in claude and u in hyd]; g3 = ac1([claude[u]['lean'] for u in both], [hyd[u]['lean'] for u in both]); lo, hi = ci([claude[u]['lean'] for u in both], [hyd[u]['lean'] for u in both])
    print(f'\nG3 Claude vs Hydrogen on lean over {len(both)} originals: AC1 {g3:.2f} [{lo:.2f}, {hi:.2f}] (needs >= 0.60): {"PASS" if g3 >= 0.6 else "FAIL"}; side AC1 {ac1([side(claude[u]) for u in both], [side(hyd[u]) for u in both]):.2f}; word agreement {sum(claude[u]["word"] == hyd[u]["word"] for u in both)} of {len(both)}')
