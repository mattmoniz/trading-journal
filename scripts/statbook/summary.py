"""Stat book report (register row 475): scratch/statbook/results.json -> reports/statbook_summary_20261212.md (all lines, every root)
and a compact cross-market table on stdout. Formatting only; no new computation."""
import os, json, sys
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
R = json.load(open(os.path.join(REPO, 'scratch', 'statbook', 'results.json')))


def pct(x):
    return '' if x is None else f'{100 * x:.0f}%'


def fmt(l, size=False):
    if l.get('verdict', '').startswith('REFERENCE'):
        v = l.get('values', {})
        return f"{l['verdict']}: " + ', '.join(f'{k} {v[k]}' for k in v)
    if l.get('verdict') in ('TOO FEW', 'ERROR'):
        return f"{l['verdict']} (n={l.get('n')}) {l.get('error', '')}"
    is_size = 'ADR20' in l['label'] and 'share' not in l['label']
    f = (lambda x: f'{x:.3f}') if is_size else pct
    eras = ' / '.join(f"{e} {f(d.get('real', d.get('cond')))} vs {f(d.get('base', d.get('all')))}" for e, d in sorted(l.get('eras', {}).items()))
    return (f"{l['verdict']}: real {f(l['real'])} vs random {f(l['base'])} (gap {l['gap']:+.3f}, 90% CI {l['ci'][0]:+.3f}..{l['ci'][1]:+.3f}, "
            f"n {l['n']}) | eras {eras}")


def main():
    out = [f"# Stat book results (register row 475, look {R['look']}, built {R['built']})", '',
           'Gap = real rate minus the random-day rate for the same distance, day size and clock (prereg section 3). Shares in %, sizes in ADR20.', '']
    for root, rr in R['roots'].items():
        out += [f"## {root} ({rr['days']} sessions, {rr['first']} .. {rr['last']}, sealed year left out)", '']
        for l in rr['lines']:
            sp = '' if l.get('split', 'all') == 'all' else f" [{l['split']}]"
            out.append(f"- **{l['label']}**{sp}: {fmt(l)}")
        out.append('')
    p = os.path.join(REPO, 'reports', 'statbook_summary_20261212.md')
    open(p, 'w').write('\n'.join(out))
    # compact cross-market view: 'all' split only
    labels = []
    for rr in R['roots'].values():
        for l in rr['lines']:
            if l.get('split', 'all') == 'all' and l['label'] not in labels: labels.append(l['label'])
    for lab in labels:
        cells = []
        for root, rr in R['roots'].items():
            l = next((x for x in rr['lines'] if x['label'] == lab and x.get('split', 'all') == 'all'), None)
            if l is None: continue
            if l.get('verdict', '').startswith('REFERENCE'):
                cells.append(f"{root}: " + ', '.join(f'{k} {v}' for k, v in list(l.get('values', {}).items())[:9]))
            elif 'real' in l:
                is_size = 'ADR20' in lab and 'share' not in lab
                f = (lambda x: f'{x:.2f}') if is_size else pct
                cells.append(f"{root}: {f(l['real'])} vs {f(l['base'])} {l['verdict']}")
            else:
                cells.append(f"{root}: {l.get('verdict')}")
        print(f'{lab}\n    ' + ' | '.join(cells))
    print('wrote', p)


if __name__ == '__main__':
    main()
