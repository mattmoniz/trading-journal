"""Research Lab trial seeds (design v2 section 5.2, owed before P4; 2026-12-04). Two Lab-only groups in scripts/quant/domain_groups.json:

  setups_recent_2026_06_15  every family that read data from the post-sealed window (2026-06-15 on): seed of the setups_recent domain.
  lab_market_explore_pre_sealed  every family with an EXPLORE look on pre-sealed history (any date before 2025-05-17, or a dateless
                            'explore' window) plus every nq_es_10y_2016_2025 family: seed of the market_explore domain.

The groups existing preregs use (nq_es_10y_2016_2025, post_sealed_2026_06_11) are never touched, so no registered test's count changes.
APPEND-ONLY: a family once added is never removed (a mis-add only makes the Lab stricter; a missed family undercounts).

Recent: a look touches the recent window when (a) its data_window names a date on/after 2026-06-15, or (b) window_kind = FORWARD, or (c) its text
names a recent-only source (fire_sim LIVE universe, tournament replay, forward era, post-sealed). SEALED looks and the looks of families
already in nq_es_10y_2016_2025 (multi-year price-model studies, counted in the market group) are left out. Market: window_kind EXPLORE
and not a recent-only look. Reads research_looks metadata only, no
outcome labels. Usage: scratch/.venv/bin/python -I scripts/lab/recent_window_families.py [--write]
"""
import argparse
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
GROUPS = os.path.join(ROOT, 'scripts', 'quant', 'domain_groups.json')
GROUP = 'setups_recent_2026_06_15'
MARKET = 'lab_market_explore_pre_sealed'
SEALED_START = (2025, 5, 17)
EXCLUDE_GROUPS = ('nq_es_10y_2016_2025',)
RECENT_START = (2026, 6, 15)
DATE = re.compile(r'(20\d\d)-(\d\d)(?:-(\d\d))?')
TEXT = re.compile(r'fire_sim|tournament replay|forward.era|post.?sealed', re.I)
ALWAYS = {GROUP: ('research_lab_setups_recent',), MARKET: ('research_lab_market_explore',)}
HISTORY = {
    GROUP: ('Post-sealed window 2026-06-15 .. today as spent by ANY look (setup fires, fire_sim, depth, VX, forward reads): the Research Lab '
            'setups_recent seed. Lab-only; maintained append-only by scripts/lab/recent_window_families.py (nightly).'),
    MARKET: ('Pre-sealed price history (vault start .. 2025-05-16) as spent by ANY explore look (2023-25 setup / tell / bar studies and the '
             '10-year studies): the Research Lab market_explore seed. Lab-only; maintained append-only by scripts/lab/recent_window_families.py.'),
}


def db():
    import psycopg2
    e = {}
    for line in open(os.path.join(ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); e[k.strip()] = v.strip().strip('"').strip("'")
    return psycopg2.connect(host=e['DB_HOST'], port=int(e['DB_PORT']), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])


def touches(window, kind, label):
    if kind == 'SEALED': return None
    dates = [(int(y), int(m), int(d or 1)) for y, m, d in DATE.findall(window or '')]
    if any(dt >= RECENT_START for dt in dates): return 'date'
    if kind == 'FORWARD': return 'forward'
    if TEXT.search(f'{window} {label}'): return 'text'
    return None


def is_market(window, kind):
    """EXPLORE look on pre-sealed history: a date before the sealed start, or a dateless explore window."""
    if kind != 'EXPLORE': return False
    dates = [(int(y), int(m), int(d or 1)) for y, m, d in DATE.findall(window or '')]
    if dates: return any(dt < SEALED_START for dt in dates)
    return True


def scan():
    """-> (groups json, {group: {family: {'tests': n over matching looks, 'why': set}}})"""
    groups = json.load(open(GROUPS))
    tenyear = {f for g in EXCLUDE_GROUPS for f in groups.get(g, {}).get('families', [])}
    c = db(); cur = c.cursor()
    cur.execute("select family, data_window, window_kind, tests, coalesce(label, '') from research_looks")
    found = {GROUP: {}, MARKET: {}}
    for fam, w, kind, tests, label in cur.fetchall():
        hits = []
        why = touches(w, kind, label)
        if why and fam not in tenyear: hits.append((GROUP, why))
        if fam in tenyear: hits.append((MARKET, 'tenyear'))
        elif is_market(w, kind): hits.append((MARKET, 'explore'))
        for grp, why in hits:
            f = found[grp].setdefault(fam, {'tests': 0, 'why': set()})
            f['tests'] += tests; f['why'].add(why)
    c.close()
    return groups, found


def render(name, g):
    """One group's block in the file's hand layout (families wrapped), so the rest of the file is never rewritten."""
    lines, cur = [], []
    for f in g['families']:
        if cur and len(', '.join(cur + [json.dumps(f)])) > 120:
            lines.append(', '.join(cur)); cur = []
        cur.append(json.dumps(f))
    lines.append(', '.join(cur))
    fam = (',\n' + ' ' * 17).join(lines)
    return f'  "{name}": {{"history": {json.dumps(g["history"])},\n    "families": [{fam}]}}'


def write_group(name, g):
    s = open(GROUPS).read()
    block = render(name, g)
    pat = re.compile(r'  "' + re.escape(name) + r'": \{.*?\]\}', re.S)
    if pat.search(s):
        s = pat.sub(lambda _m: block, s, count=1)
    else:
        end = s.rstrip().rfind('}')
        s = s[:end].rstrip() + ',\n' + block + '\n}\n'
    json.loads(s)   # never write a file that does not parse
    tmp = GROUPS + '.tmp'
    with open(tmp, 'w') as fh:
        fh.write(s)
    os.replace(tmp, GROUPS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--write', action='store_true')
    a = ap.parse_args()
    groups, found = scan()
    out = {}
    for name in (GROUP, MARKET):
        g = groups.get(name) or {'history': HISTORY[name], 'families': []}
        have = set(g['families'])
        new = sorted((set(found[name]) | set(ALWAYS[name])) - have)
        reasons = sorted({r for f in found[name].values() for r in f['why']})
        o = {'families_now': len(have), 'matched': len(found[name]), 'new': len(new),
             'by_reason': {r: sum(1 for f in found[name].values() if r in f['why']) for r in reasons}, 'new_sample': new[:8]}
        if a.write and new:
            g['families'] = sorted(have | set(new))
            write_group(name, g)
            assert set(json.load(open(GROUPS))[name]['families']) == set(g['families'])
            o['written'] = True
        out[name] = o
    print(json.dumps(out))


if __name__ == '__main__':
    main()
