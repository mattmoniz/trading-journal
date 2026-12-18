#!/usr/bin/env python3
"""The miner tests itself (docs/EDGE_MINER_PROTOCOL_20261217.md section 7). Monthly; writes scratch/mining/selftest_latest.json, which the nightly
conveyor (scripts/mining/conveyor.mjs) reads: a red file stops every candidate move. Synthetic data and code checks only; reads no outcomes.

Tests (section 7 table):
  noise          evidence.calibrate(): false-pass rate under nightly checking at or under 1 / bar (+ binomial slack, cv-120) on every registered cell
  planted_edge   evidence.n_max_sessions(): a planted edge of the generator's MDE is found in >= 8 of 10 paths by the session horizon
  planted_peek   causality_lint.selftest(): a rule that reads one bar ahead is refused (plus the lint's other planted mistakes)
  parity         the port tool's NQ parity + clock-shift self-test are exact and newer than its last edit
  planted_cost   screen_m3.planted_cost_caught(): a net with the cost dropped on the short side is refused by the M3 screen; + the screen's own selftest
  golden         NOT BUILT: the generator's card file is re-generated and compared byte-for-byte only when a candidate is about to move past DRY_OK
  second_method  n/a until a candidate survives an M3 screen
ok = every BUILT test passed. Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/mining/selftest.py run [--if-stale 28]"""
import contextlib
import io
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import evidence as E  # noqa: E402
import causality_lint as CL  # noqa: E402
import prescreen_gate as PG  # noqa: E402
import screen_m3 as S3  # noqa: E402

OUT = os.path.join(REPO, 'scratch', 'mining', 'selftest_latest.json')
PORT_DIR = os.path.join(REPO, 'scratch', 'edge_plan', 'port_roster')


def t_noise(n_paths=1500):
    cal = E.calibrate(n_paths=n_paths); rr = [r for r in cal if not r.get('informational_only')]
    bad = [r['cell'] + '/' + r['score'] for r in rr if not all(r[f'ok_{b}'] for b in E.BARS)]
    return dict(ok=not bad, cells=len(rr), failing=bad[:10], n_paths=n_paths)


def t_planted_edge():
    mde = PG.GROSS_FLOOR_USD['minute_bar']
    r = E.n_max_sessions(mde, 6.0, 80, n_paths=600, horizon=1500, seed=18)
    return dict(ok=bool(r['share_crossed'] >= 0.8), mde_usd=mde, share_found=r['share_crossed'], median_sessions=r['median'], p80_sessions=r['n_max'])


def t_planted_peek():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): ok = CL.selftest()
    lines = buf.getvalue().strip().split('\n')
    return dict(ok=bool(ok), checks=len([x for x in lines if x.startswith(('ok', 'FAIL'))]), failing=[x for x in lines if x.startswith('FAIL')])


def t_planted_cost():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): ok_screen = S3.selftest()
    return dict(ok=bool(S3.planted_cost_caught() and ok_screen), screen_selftest=bool(ok_screen), failing=[x for x in buf.getvalue().split('\n') if x.startswith('FAIL')])


def t_parity():
    try:
        pm = os.path.getmtime(os.path.join(PORT_DIR, 'port.py')); out = {}
        for f in ('parity_NQ.json', 'shift_test.json'):
            if os.path.getmtime(os.path.join(PORT_DIR, f)) <= pm: return dict(ok=False, why=f'{f} older than port.py')
        par = json.load(open(os.path.join(PORT_DIR, 'parity_NQ.json'))); sh = json.load(open(os.path.join(PORT_DIR, 'shift_test.json')))
        out['parity'] = {k: v.get('PARITY') for k, v in par.items() if isinstance(v, dict) and 'PARITY' in v}
        out['shift'] = {k: v.get('PASS') for k, v in sh.items()}
        bad = [k for k, v in out['parity'].items() if v is False] + [k for k, v in out['shift'].items() if not v]
        return dict(ok=not bad, failing=bad, **out)
    except FileNotFoundError as e:
        return dict(ok=False, why=str(e))


def run(if_stale=None):
    if if_stale and os.path.exists(OUT):
        age = (time.time() - os.path.getmtime(OUT)) / 86400
        if age < if_stale: print(f'selftest is {age:.1f} days old (< {if_stale}): skipped'); return
    tests = dict(noise=t_noise(), planted_edge=t_planted_edge(), planted_peek=t_planted_peek(), parity=t_parity(),
                 planted_cost=t_planted_cost(), golden=dict(ok=None, status='NOT_BUILT'), second_method=dict(ok=None, status='N/A (no survivor)'))
    built = {k: v for k, v in tests.items() if v.get('ok') is not None}
    res = dict(at=time.strftime('%Y-%m-%dT%H:%M:%S%z'), ok=all(v['ok'] for v in built.values()), tests=tests,
               not_built=[k for k, v in tests.items() if v.get('ok') is None])
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(res, open(OUT, 'w'), indent=1, default=str)
    print(json.dumps(dict(ok=res['ok'], **{k: v.get('ok') for k, v in tests.items()}), indent=1))
    if not res['ok']: sys.exit(2)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    stale = float(sys.argv[sys.argv.index('--if-stale') + 1]) if '--if-stale' in sys.argv else None
    if st == 'run': run(stale)
    else: sys.exit(__doc__)
