"""Continuous-mining outcome gate (Build 2, from J202 item 7 and opus_design.md section 4.3 point 5).

The rule it enforces: real outcomes can only be scored when tied to a research_looks row that exists and matches the card's family,
and while an arm is still being judged, nobody sees its evidence path; only counts and a verdict come out.

- `OutcomeSeries(values, look_id, family, is_synthetic=False)`: refuses real data without a ledger look of the SAME family
  (checked in the DB via psql). Synthetic data needs is_synthetic=True and no look.
- `score_arm(series, shape, bar, n_max_sessions, placebo=None, hidden_dir=...)`: runs the registered evidence score
  (evidence.score_for_payoff), writes the full e-path to a hidden store (scratch/mining/hidden/<family>.json, chmod 600, never
  printed), and returns ONLY {verdict, sessions, fires, ...}: verdict NOT_DECIDED / PASSED / PARKED. PASSED needs the arm's bar AND,
  when a placebo twin is given, its placebo-difference score >= 5.
"""
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import evidence as E  # noqa: E402

HIDDEN_DIR = os.path.join(ROOT, 'scratch', 'mining', 'hidden')
PLACEBO_BAR = 5.0


def _dotenv():
    out = {}
    try:
        with open(os.path.join(ROOT, '.env')) as f:
            for line in f:
                if '=' in line and not line.lstrip().startswith('#'):
                    k, v = line.rstrip('\n').split('=', 1)
                    out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


def _db_look(look_id):
    env = dict(os.environ)
    dv = _dotenv()
    for k in ('DB_HOST', 'DB_USER', 'DB_NAME', 'DB_PASSWORD'):
        if k not in env and k in dv:
            env[k] = dv[k]
    if 'PGPASSWORD' not in env and 'DB_PASSWORD' in env:
        env['PGPASSWORD'] = env['DB_PASSWORD']
    q = f"SELECT family, window_kind FROM research_looks WHERE id = {int(look_id)}"
    r = subprocess.run(['psql', '-h', env.get('DB_HOST', 'localhost'), '-U', env.get('DB_USER', 'trader'), '-d',
                        env.get('DB_NAME', 'trading_journal'), '-At', '-F', '|', '-c', q], capture_output=True, text=True,
                       env=env, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(f'ledger unavailable: {r.stderr.strip()[:200]}')
    line = r.stdout.strip()
    if not line:
        return None
    fam, kind = line.split('|', 1)
    return dict(family=fam, kind=kind)


class OutcomeSeries:
    """Per-session net P&L sums (cluster siblings already collapsed, cv-025) with their provenance."""

    def __init__(self, values, family, look_id=None, is_synthetic=False, fires=None, _lookup=_db_look):
        self.values = np.asarray(values, float)
        self.family = family
        self.fires = None if fires is None else np.asarray(fires, int)
        self.is_synthetic = bool(is_synthetic)
        if self.is_synthetic:
            if look_id is not None:
                raise ValueError('synthetic series take no look id')
            self.look_id = None
            return
        if look_id is None:
            raise PermissionError('REFUSED: real outcomes need a research_looks id (hr-023); log the look first')
        row = _lookup(look_id)
        if row is None:
            raise PermissionError(f'REFUSED: look {look_id} not found in research_looks')
        if row['family'] != family:
            raise PermissionError(f"REFUSED: look {look_id} belongs to family {row['family']!r}, not {family!r}")
        self.look_id = int(look_id)
        self.look_kind = row['kind']


def score_arm(series, shape, bar, n_max_sessions, placebo=None, hidden_dir=HIDDEN_DIR):
    """Score one arm. Returns only the verdict and counts; the e-path goes to the hidden store (never returned, never printed)."""
    if not isinstance(series, OutcomeSeries):
        raise TypeError('score_arm takes an OutcomeSeries (raw arrays are refused: J202 item 7)')
    x = series.values
    e, blk = E.score_for_payoff(x, shape)
    hit = E.first_crossing(e, bar)
    pe = None
    phit = -1
    if placebo is not None:
        if not isinstance(placebo, OutcomeSeries) or placebo.family != series.family:
            raise TypeError('placebo must be an OutcomeSeries of the same family')
        pe = E.placebo_difference(x, placebo.values)
        phit = E.first_crossing(pe, PLACEBO_BAR)
    n_sess = int(np.isfinite(x).sum())
    if hit >= 0 and (placebo is None or phit >= 0):
        verdict = 'PASSED'
    elif n_sess >= n_max_sessions:
        verdict = 'PARKED'
    else:
        verdict = 'NOT_DECIDED'
    os.makedirs(hidden_dir, exist_ok=True)
    path = os.path.join(hidden_dir, f'{series.family}.json')
    with open(path, 'w') as f:
        json.dump(dict(family=series.family, look_id=series.look_id, shape=shape, block_sessions=blk, bar=bar,
                       e_path=[float(v) for v in np.atleast_1d(e)], placebo_e_path=None if pe is None else [float(v) for v in pe]), f)
    os.chmod(path, 0o600)
    return dict(family=series.family, verdict=verdict, sessions=n_sess,
                fires=None if series.fires is None else int(series.fires.sum()), n_max_sessions=int(n_max_sessions),
                placebo_required=placebo is not None)
