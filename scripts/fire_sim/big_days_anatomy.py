#!/usr/bin/env python
"""Register row 341 (docs/SHADOW_ACCOUNT_BIG_DAYS_PREREG_20261206.md): the all-on paper account's biggest and worst days, their shape,
and why many near levels fire and win (or lose) together. A description: both ends and every session; nothing here is a rule.

Stages:  probe  (logs the look, loads the card's own candidate set, prints structure only: no dollars)
         run    (the tables; blind forward streams lose their dollars before any sum)
The candidate set and the dollars are the card's own (ovn_orderflow_full_review.load_fire_sim_universe, hr-022)."""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))

FAMILY, PREREG = 'shadow_account_big_days_20261206', 'docs/SHADOW_ACCOUNT_BIG_DAYS_PREREG_20261206.md'
WINDOW_END = '2026-12-06'
OUT = os.path.join(ROOT, 'scratch', 'fire_sim', 'big_days_anatomy')
CARD = os.path.join(ROOT, 'scratch', 'onoff_journal', 'unified_account.json')
EXTRA_BLIND = {'GRIND_UP_LONG': '2026-11-30'}          # plus every BREAK_RUN_* type, the card's blindTypes and each is_sim_forward row
GAP_MIN = 10


def look():
    os.makedirs(OUT, exist_ok=True)
    mk = os.path.join(OUT, 'look.txt')
    if os.path.exists(mk) and open(mk).read().strip().isdigit():
        return int(open(mk).read().strip())
    code = hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16]
    lk = dict(family=FAMILY, dataWindow='all-on paper account 2026-07-09..2026-12-04 (real fires ACTIVE + SHADOW, fire_sim dollars); NQ minute bars of those sessions (after the held-back year)',
              kind='EXPLORE', tests=0, label='A description: the all-on paper account by session, best and worst days side by side, day shape, same-side episodes of fires; blind streams without dollars',
              script='scripts/fire_sim/big_days_anatomy.py', prereg=PREREG, claimSlug=FAMILY,
              notes={'user_words': 'check when the shaddow account has its largest pnl days and the shape the day and other factors', 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    open(mk, 'w').write(str(lid))
    return int(lid)


def universe():
    import switch_day_replay as SD
    import first_two_tell as FT
    import ovn_orderflow_full_review as OVN
    SD.WINDOW_END = WINDOW_END
    FT.WINDOW_END = WINDOW_END
    fires, all_days, us, bm, scm = OVN.load_fire_sim_universe(window_end=WINDOW_END, allow_forward=True)
    return fires, all_days


def probe():
    print('look', look())
    fires, all_days = universe()
    print('fires', len(fires), 'sessions', len(all_days), str(all_days[0]), str(all_days[-1]))
    print('columns:', [(c, str(fires[c].dtype)) for c in fires.columns])
    import setup_capture_landing as SCL
    ctx = SCL.load_causal_tables(forward_cutoff=None)
    print('ctx keys:', list(ctx.keys()))
    b = ctx['bars_by_day']
    k = sorted(b.keys())
    print('bars_by_day:', len(k), str(k[0]), str(k[-1]), type(b[k[0]]).__name__)
    x = b[k[-1]]
    print('one day:', [(c, str(x[c].dtype)) for c in x.columns] if hasattr(x, 'columns') else str(x)[:200], len(x))


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'probe': probe}.get(stage, lambda: sys.exit('usage: big_days_anatomy.py probe | run'))()
