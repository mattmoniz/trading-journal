#!/usr/bin/env python3
"""The miner's causality lint (docs/EDGE_MINER_PROTOCOL_20261217.md section 4; build list section 12 item 2). Edge machine build item 2b.

A card (candidate) is refused BEFORE any result is read if any check fails. Three kinds of check:
  1. TRUNCATION (dynamic, the strongest): every fire the rule makes on a full day must be made again, same minute and side, when the rule only gets
     the bars that START before the entry minute (cv-118: a bar stamped t closes at t+59s). Any rule that peeks at a later bar changes its answer.
     The entry price must be the entry bar's OPEN (a market entry) unless the card declares a limit entry with a did-it-fill test (cv-070, cv-126).
  2. TICK GRID: every price the rule emits sits on the market's tick (cv-142: GC / CL / RTY / 6E bars are float32 off the grid).
  3. CARD FIELDS (static): the walker is the shared one with the gapped-stop rule (cv-030); the target is a frozen formula, never a statistic of the
     same trades' outcomes (cv-022); the unit is the DAY (cv-025, the 12-17 per-session weighting withdrawal); a break rule's readings end 30 minutes
     before the break bar (first-passage bias, 12-04); a containment test names an independent reference (cv-027); the live function is imported
     (hr-022): the card names the module + function and the module must import it.
Interface for a rule: fire_fn(day) -> list of dict(minute, side, entry) for that day, where day = {'bars': {et_min: (o, h, l, c)}, ...context}.
Usage (selftest incl. the planted peek): scratch/.venv/bin/python -I -W ignore scripts/mining/causality_lint.py selftest"""
import ast, os, sys
import numpy as np

TICKS = dict(NQ=0.25, ES=0.25, RTY=0.10, YM=1.0, GC=0.10, CL=0.01, SI=0.005, E6=0.00005)
WALKERS = {'context_exits.walk'}                       # walkers known to fill a gapped stop at the bar open (cv-030)
CARD_REQUIRED = ('rule_module', 'rule_function', 'walker', 'target_formula', 'unit', 'entry_type', 'root')


def truncation(fire_fn, days, max_days=None):
    """Re-run the rule on each day cut to bars starting before each fire's minute; the same fire must come back. Returns (ok, problems)."""
    problems = []
    for n, day in enumerate(days[:max_days] if max_days else days):
        full = fire_fn(day) or []
        for f in full:
            cut = dict(day); cut['bars'] = {t: v for t, v in day['bars'].items() if t < f['minute']}
            again = [g for g in (fire_fn(cut) or []) if g['minute'] == f['minute'] and g['side'] == f['side']]
            # the cut day cannot hold the entry bar itself, so the re-run is asked only whether it DECIDES the same fire; entry price is checked below
            if not again and not _decides(fire_fn, cut, f):
                problems.append(f"day {n}: fire at minute {f['minute']} side {f['side']} is not made from bars before it (peeks ahead)")
            ent = day['bars'].get(f['minute'])
            if f.get('entry_type', 'market') == 'market' and ent is not None and abs(float(f['entry']) - float(ent[0])) > 1e-9:
                problems.append(f"day {n}: market entry {f['entry']} is not the entry bar's open {ent[0]}")
    return (not problems), problems


def _decides(fire_fn, cut, f):
    """A rule whose entry is the NEXT bar's open cannot emit the fire on the cut day (that bar is missing); give it the entry bar's open only."""
    probe = dict(cut); probe['bars'] = dict(cut['bars']); o = f['entry']
    probe['bars'][f['minute']] = (o, o, o, o)               # the entry bar's open as a flat bar: no information past the open
    return any(g['minute'] == f['minute'] and g['side'] == f['side'] for g in (fire_fn(probe) or []))


def tick_grid(prices, root):
    t = TICKS[root]; p = np.asarray([x for x in prices if x is not None], float)
    off = np.abs(p / t - np.round(p / t)) > 1e-6
    return (not off.any()), ([f'{int(off.sum())} of {len(p)} prices off the {t} tick grid (cv-142)'] if off.any() else [])


def card(c, repo='.'):
    problems = [f'missing card field {k}' for k in CARD_REQUIRED if k not in c]
    if problems: return False, problems
    if c['walker'] not in WALKERS: problems.append(f"walker {c['walker']} is not a known gapped-stop walker (cv-030)")
    tf = str(c['target_formula']).lower()
    if any(w in tf for w in ('mfe', 'mae', 'quantile', 'percentile', 'median', 'outcome')): problems.append('target is a statistic of the trades themselves (cv-022)')
    if c['unit'] != 'day': problems.append('the unit must be the day (cv-025; per-session weights by outcome-dependent counts are lookahead, 12-17)')
    if c['entry_type'] == 'limit' and not c.get('fill_test'): problems.append('a limit entry needs a did-it-fill test (cv-070, cv-126)')
    if c.get('kind') == 'break' and not c.get('readings_end_before_break_min', 0) >= 30: problems.append('break-rule readings must end 30 min before the break bar (12-04)')
    if c.get('containment') and not c.get('independent_reference'): problems.append('a containment test needs an independent reference (cv-027)')
    path = os.path.join(repo, c['rule_module'])
    if not os.path.exists(path): problems.append(f"rule module {c['rule_module']} not found")
    else:
        tree = ast.parse(open(path).read()); names = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ImportFrom, ast.Import)) and hasattr(n, 'name')}
        imported = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        if c['rule_function'] not in names and c['rule_function'] not in imported and c.get('live_import') not in imported:
            problems.append(f"rule function {c['rule_function']} neither defined nor imported in {c['rule_module']} (hr-022)")
    return (not problems), problems


def lint(c, fire_fn, days, prices, repo='.'):
    out = {}
    for nm, (ok, pr) in (('card', card(c, repo)), ('truncation', truncation(fire_fn, days)), ('tick', tick_grid(prices, c.get('root', 'NQ')))):
        out[nm] = dict(ok=ok, problems=pr[:5])
    out['ok'] = all(v['ok'] for v in out.values() if isinstance(v, dict)); return out


# ---------------------------------------------------------------------------------------------------------------- selftest (planted peek, section 7)
def _days(n=40, seed=7):
    rng = np.random.default_rng(seed); out = []
    for _ in range(n):
        px = 100 + np.cumsum(rng.normal(0, 1, 60)); bars = {}
        for i in range(60):
            o = round(px[i - 1] if i else px[0], 2); c = round(px[i], 2); bars[570 + i] = (o, max(o, c) + 0.5, min(o, c) - 0.5, c)
        out.append(dict(bars=bars))
    return out


def honest_fn(day):
    """Fire at the bar after the first close above the first 10 bars' high (entry = that next bar's open)."""
    b = day['bars']; ks = sorted(b)
    if len(ks) < 11: return []
    hi = max(b[k][1] for k in ks[:10])
    for k in ks[10:]:
        if b[k][3] > hi and (k + 1) in b: return [dict(minute=k + 1, side=1, entry=b[k + 1][0])]
    return []


def peek_fn(day):
    """PLANTED PEEK: fires at bar k when bar k+1 closes higher (reads one bar ahead)."""
    b = day['bars']; ks = sorted(b)
    for k in ks[10:]:
        if (k + 1) in b and b[k + 1][3] > b[k][3] + 1.0: return [dict(minute=k, side=1, entry=b[k][0])]
    return []


def selftest():
    ok = True; chk = lambda c, m: print(('ok   ' if c else 'FAIL ') + m) or c
    days = _days()
    ok &= chk(truncation(honest_fn, days)[0], 'an honest breakout rule passes the truncation check')
    r = truncation(peek_fn, days); ok &= chk(not r[0], f'the PLANTED PEEK is refused ({len(r[1])} problems, e.g. {r[1][0] if r[1] else "-"})')
    bad_entry = lambda d: [dict(g, entry=g['entry'] + 0.25) for g in honest_fn(d)]
    ok &= chk(not truncation(bad_entry, days)[0], 'a market entry not at the entry bar open is refused')
    ok &= chk(tick_grid([100.25, 100.5], 'NQ')[0] and not tick_grid([100.1], 'NQ')[0] and tick_grid([50.3], 'RTY')[0], 'tick grid: NQ 0.25 / RTY 0.10')
    base = dict(rule_module='scripts/mining/causality_lint.py', rule_function='honest_fn', walker='context_exits.walk', target_formula='2.0 x opening range',
                unit='day', entry_type='market', root='NQ')
    ok &= chk(card(base, REPO)[0], 'a complete card passes')
    ok &= chk(not card(dict(base, target_formula='median MFE of the fires'), REPO)[0], 'a target from the trades own MFE is refused (cv-022)')
    ok &= chk(not card(dict(base, unit='session_weighted'), REPO)[0], 'a non-day unit is refused')
    ok &= chk(not card(dict(base, entry_type='limit'), REPO)[0], 'a limit entry without a fill test is refused')
    ok &= chk(not card(dict(base, walker='my_walker'), REPO)[0], 'an unknown walker is refused (cv-030)')
    ok &= chk(not card(dict(base, rule_function='missing_fn'), REPO)[0], 'a rule function not in the module is refused (hr-022)')
    ok &= chk(not card(dict(base, kind='break'), REPO)[0] and card(dict(base, kind='break', readings_end_before_break_min=30), REPO)[0], 'break readings 30 min rule')
    print('SELFTEST', 'PASS' if ok else 'FAIL'); return ok


REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

if __name__ == '__main__':
    sys.exit(0 if selftest() else 1)
