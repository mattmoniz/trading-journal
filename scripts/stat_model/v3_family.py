"""Holm step-down across {v3 ES, T5A ES} (docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md sections 7 B & 7 C; m = 2, alpha = 0.10).
Reads v3_ES_skill_full.json and t5a_size_ES.json (never runs on its own; invoke only after the ES look).
Usage: scratch/.venv/bin/python scripts/stat_model/v3_family.py [--selftest]"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import train_v3 as V3  # noqa: E402

ALPHA = 0.10


def holm(v3, t5a, alpha=ALPHA):
    p_v3 = float(max(v3['p_gateA'], v3['p_gateB']))
    p_t5a = float(t5a['primary']['p'])
    items = sorted([('v3', p_v3), ('t5a', p_t5a)], key=lambda x: x[1])
    passed = {}
    stopped = False
    for rank, (name, p) in enumerate(items):
        thr = alpha / (2 - rank)
        ok = (not stopped) and (p < thr)
        if not ok:
            stopped = True
        passed[name] = {'p': p, 'holm_thr': thr, 'holm_pass': ok}

    v3_pass = bool(
        passed['v3']['holm_pass']
        and v3['p_gateA'] < 0.05
        and v3['p_gateB'] < 0.10
        and (v3.get('ic_hour_fresh') or -1) > 0
        and (v3.get('gain_fwd_fresh') or -1) > 0
    )
    t5a_pass = bool(passed['t5a']['holm_pass'] and all(t5a['criteria'].values()))
    return {
        'm': 2,
        'alpha': alpha,
        'holm': passed,
        'v3_PASS': v3_pass,
        't5a_PASS': t5a_pass,
    }


def selftest():
    # Case 1: T5A tiny p, v3 borderline (pA=0.04, pB=0.08 -> p_v3=0.08 < 0.10 -> both pass)
    r1 = holm({'p_gateA': 0.04, 'p_gateB': 0.08, 'ic_hour_fresh': 0.01, 'gain_fwd_fresh': 0.01},
              {'primary': {'p': 1e-9}, 'criteria': {'rel_mse_ge_2pct': True, 'ic_gain_ge_001': True}})
    assert r1['v3_PASS'] and r1['t5a_PASS'], r1
    # Case 2: v3 fresh <= 0 -> v3_PASS False even if Holm passes
    r2 = holm({'p_gateA': 0.04, 'p_gateB': 0.08, 'ic_hour_fresh': -0.001, 'gain_fwd_fresh': 0.01},
              {'primary': {'p': 1e-9}, 'criteria': {'rel_mse_ge_2pct': True, 'ic_gain_ge_001': True}})
    assert not r2['v3_PASS'] and r2['t5a_PASS'], r2
    # Case 3: both > 0.05 -> rank 1 fails 0.05 -> both fail Holm
    r3 = holm({'p_gateA': 0.04, 'p_gateB': 0.06, 'ic_hour_fresh': 0.01, 'gain_fwd_fresh': 0.01},
              {'primary': {'p': 0.07}, 'criteria': {'rel_mse_ge_2pct': True, 'ic_gain_ge_001': True}})
    assert not r3['v3_PASS'] and not r3['t5a_PASS'], r3
    print('v3_family.py selftest OK')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    v3_p = os.path.join(V3.OUT, 'v3_ES_skill_full.json')
    t5_p = os.path.join(V3.OUT, 't5a_size_ES.json')
    if not (os.path.exists(v3_p) and os.path.exists(t5_p)):
        sys.exit('missing v3_ES_skill_full.json or t5a_size_ES.json: run ES skill and T5A ES first')
    res = holm(json.load(open(v3_p)), json.load(open(t5_p)))
    out_p = os.path.join(V3.OUT, 'v3_family.json')
    assert not os.path.islink(out_p), f'refusing to write through symlink: {out_p}'
    json.dump(res, open(out_p, 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
