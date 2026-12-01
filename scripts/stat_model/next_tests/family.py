"""Holm family of the next tests (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md Amendment 1 M14 + Addendum F): m = 8 fixed now, alpha 0.10, a missing p = 1.
Reads ONLY the pinned keys below from each test's output and writes scratch/stat_model/next_tests/family.json. T2 is out (descriptive), T6 is
fixed-sequence behind T1 (tested at T1's adjusted level only if T1 rejects).
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/family.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

KEYS = {'T1': ('t1_reassess.json', ['primary', 'p']), 'T3': ('t3_wide_ES.json', ['primary', 'p']), 'T4': ('t4_judge.json', ['primary', 'p']),
        'T5': ('t5_size_ES.json', ['primary', 'p']), 'T7': ('t7_es_confirm.json', ['primary', 'p']), 'T8': ('t8_rth_ES.json', ['primary', 'p']),
        'T3R': ('t3_wide_rth_ES.json', ['primary', 'p']), 'T5R': ('t5_size_ES_RTH.json', ['primary', 'p'])}   # Addendum F: m = 8


def get(fn, path):
    p = os.path.join(C.OUT, fn)
    if not os.path.exists(p):
        return None
    x = json.load(open(p))
    for k in path:
        x = (x or {}).get(k) if isinstance(x, dict) else None
    return x


def main():
    pv = {t: get(fn, path) for t, (fn, path) in KEYS.items()}
    h = C.holm(pv, 0.10)
    out = {t: dict(p=h[t][0], p_holm=h[t][1], reject=h[t][2], present=pv[t] is not None) for t in KEYS}
    # MF3 (Opus code review): a Holm reject is necessary, not sufficient; each test's own pre-registered conditions are checked here.
    t1 = json.load(open(os.path.join(C.OUT, 't1_reassess.json'))) if out['T1']['present'] else {}
    k2 = t1.get('k2', {})
    h1 = k2.get('halves_flip_bad', {})
    out['T1']['PASS'] = bool(out['T1']['reject'] and (k2.get('switch_beats_stop', {}).get('mean') or -1) > 0 and (h1.get('first') or -1) > 0 and (h1.get('second') or -1) > 0)
    t3 = json.load(open(os.path.join(C.OUT, 't3_wide_ES.json'))) if out['T3']['present'] else {}
    h3 = t3.get('halves', {})
    out['T3']['PASS'] = bool(out['T3']['reject'] and (h3.get('first') or -1) > 0 and (h3.get('second') or -1) > 0 and (t3.get('p_gateB') or 1) < 0.10)
    out['T4']['PASS'] = bool(out['T4']['reject'])                              # earns an after-the-fact forward tag only
    t5 = json.load(open(os.path.join(C.OUT, 't5_size_ES.json'))) if out['T5']['present'] else {}
    out['T5']['PASS'] = bool(out['T5']['reject'] and all((t5.get('criteria') or {'x': False}).values()))
    out['T7']['PASS'] = bool(out['T7']['reject'])
    t3r = json.load(open(os.path.join(C.OUT, 't3_wide_rth_ES.json'))) if out['T3R']['present'] else {}
    h3r = t3r.get('halves', {})
    out['T3R']['PASS'] = bool(out['T3R']['reject'] and (h3r.get('first') or -1) > 0 and (h3r.get('second') or -1) > 0 and (t3r.get('p_gateB') or 1) < 0.10)
    t5r = json.load(open(os.path.join(C.OUT, 't5_size_ES_RTH.json'))) if out['T5R']['present'] else {}
    out['T5R']['PASS'] = bool(out['T5R']['reject'] and all((t5r.get('criteria') or {'x': False}).values()))
    t8 = json.load(open(os.path.join(C.OUT, 't8_rth_ES.json'))) if out['T8']['present'] else {}
    p8 = t8.get('primary', {})
    out['T8']['PASS'] = bool(out['T8']['reject'] and (p8.get('p_gateA_hour') or 1) < 0.05 and (p8.get('p_gateB') or 1) < 0.10)
    t1 = out['T1']
    out['T6_gate'] = dict(open=bool(t1['reject']), alpha=0.10 if t1['reject'] else None,
                          note='T6 runs only if T1 rejects; then it is tested at alpha 0.10 (fixed sequence)')
    json.dump(out, open(os.path.join(C.OUT, 'family.json'), 'w'), indent=1)
    for t, r in out.items():
        print(t, r)


if __name__ == '__main__':
    main()
