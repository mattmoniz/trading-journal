"""Holm family of the next tests (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md Amendment 1 M14): m = 6 fixed now, alpha 0.10, a missing p = 1.
Reads ONLY the pinned keys below from each test's output and writes scratch/stat_model/next_tests/family.json. T2 is out (descriptive), T6 is
fixed-sequence behind T1 (tested at T1's adjusted level only if T1 rejects).
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/family.py"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

KEYS = {'T1': ('t1_reassess.json', ['primary', 'p']), 'T3': ('t3_wide_ES.json', ['primary', 'p']), 'T4': ('t4_judge.json', ['primary', 'p']),
        'T5': ('t5_size_ES.json', ['primary', 'p']), 'T7': ('t7_es_confirm.json', ['primary', 'p']), 'T8': ('t8_rth_ES.json', ['primary', 'p'])}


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
    t1 = out['T1']
    out['T6_gate'] = dict(open=bool(t1['reject']), alpha=0.10 if t1['reject'] else None,
                          note='T6 runs only if T1 rejects; then it is tested at alpha 0.10 (fixed sequence)')
    json.dump(out, open(os.path.join(C.OUT, 'family.json'), 'w'), indent=1)
    for t, r in out.items():
        print(t, r)


if __name__ == '__main__':
    main()
