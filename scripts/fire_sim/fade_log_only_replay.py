#!/usr/bin/env python3
"""Combined-book replay of ONE change (hr-073, docs/TRADE_PREVENTION_REGISTER.md rule 2): every level fade outside the registered Sim1
forward test goes log-only (no order). Prereg docs/FADE_LOG_ONLY_REPLAY_PREREG_20261205.md (register row 316). Uses the champion's own
engine (unified_account.build) and its extra_stand_down_ids hook, so every live gate stays in place and the change has the lowest
precedence. Account-level figures only (the removed set is a family of many types; no single setup's result is printed).
Stages: describe (counts only, no outcome) | run (logs its look first).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/fire_sim/fade_log_only_replay.py <stage>"""
import datetime as dt
import json
import os
import re
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import unified_account as UA  # noqa: E402

FAMILY = CLAIM = 'fade_log_only_switch_20261205'; PREREG = 'docs/FADE_LOG_ONLY_REPLAY_PREREG_20261205.md'
OUT = os.path.join(ROOT, 'scratch', 'onoff_journal', 'fade_log_only'); WINDOW_END = '2026-12-05'; FORWARD_FROM, RECENT_FROM = '2026-11-26', '2026-11-05'


def forward_test_types():
    """The registered Sim1 forward-test streams, read from the live map (never a typed copy)."""
    src = open(os.path.join(ROOT, 'server', 'services', 'setupEligibility.js')).read(); blk = src[src.index('export const SIM_FORWARD_TEST = new Map(['):]; blk = blk[:blk.index(']);')]
    return set(re.findall(r"\['([A-Z0-9_]+)',\s*\{\s*addedDate", blk))


def fade_mask(f):
    """A level fade = a setup whose name carries _FADE (value-area, POC, pivot, VWAP, open, IB / opening-range fades, any session)."""
    st = f['setup_type'].astype(str); keep = forward_test_types()
    return (st.str.contains('_FADE') & ~st.isin(keep)).to_numpy(), keep


def book(f, days, lo=None):
    g = f if lo is None else f[f['eff_session_date'].astype(str) >= lo]; d = [x for x in days if lo is None or x >= lo]; m = UA.compute_book_metrics(g, d)
    return dict(total=m['total'], trades=m['trades'], days=m['days'], maxDrawdown=m['maxDrawdown'], worstDay=m['worstDay'], first2kBreach=m['first2kBreach'])


def main(stage):
    os.makedirs(OUT, exist_ok=True); C = UA.build_context(WINDOW_END); f0, days = UA.build(WINDOW_END, C=C); m, keep = fade_mask(f0); days = [str(x) for x in days]
    st = f0['setup_type'].astype(str); print(f"fires {len(f0)} on {len(days)} sessions ({days[0]}..{days[-1]}); fade fires in the change {int(m.sum())} across {st[m].nunique()} types; forward-test types kept {len(keep)} "
                                             f"({int(st.isin(keep).sum())} fires); other fires {int((~m & ~st.isin(keep)).sum())}")
    print('fade fires by the baseline decision (counts):', json.dumps({k: int(v) for k, v in f0.loc[m, 'b0_reason'].value_counts().items()}))
    print('fade fires by month (counts):', json.dumps({k: int(v) for k, v in f0.loc[m].groupby(f0.loc[m, 'eff_session_date'].astype(str).str[:7]).size().items()}))
    if stage == 'describe':
        return
    mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        lk = dict(family=FAMILY, dataWindow=f'{days[0]}..{days[-1]} recorded Sim1-parity fires (champion B0 replay, every live gate in place)', kind='EXPLORE', tests=1, label='Row 316: combined-book replay of level fades outside the forward test going log-only (before / after, overlap, side effects)',
                  script='scripts/fire_sim/fade_log_only_replay.py', prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run1', notes=dict(window_end=WINDOW_END))
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True); i = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
        if i is None:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(i) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    ids = f0.loc[m, 'id'].astype(int).tolist(); f1, _ = UA.build(WINDOW_END, C=C, extra_stand_down_ids=ids, extra_reason='GUARD_FADE_LOG_ONLY')
    t0, t1 = f0['taken'].to_numpy(bool), f1['taken'].to_numpy(bool); removed = m & t0; res = {}
    print(f"the change removes {int(removed.sum())} trades; {int((m & ~t0).sum())} fade fires were already not taken (another gate had them: overlap); "
          f"side effects on OTHER fires: {int((~m & ~t0 & t1).sum())} become trades, {int((~m & t0 & ~t1).sum())} stop being trades")
    for lab, lo in (('whole recorded window', None), (f'last 30 days (from {RECENT_FROM})', RECENT_FROM), (f'forward tournament window (from {FORWARD_FROM})', FORWARD_FROM)):
        a, b = book(f0, days, lo), book(f1, days, lo); res[lab] = dict(before=a, after=b)
        print(f"{lab}: BEFORE ${a['total']:+,.0f} on {a['trades']} trades / {a['days']} sessions, deepest dip ${a['maxDrawdown']:,.0f}, worst day {a['worstDay']}, first $2k breach {a['first2kBreach']} | "
              f"AFTER ${b['total']:+,.0f} on {b['trades']} trades, deepest dip ${b['maxDrawdown']:,.0f}, worst day {b['worstDay']}, first $2k breach {b['first2kBreach']} | change ${b['total'] - a['total']:+,.0f}")
    s = f0['eff_session_date'].astype(str); mo = sorted(set(s.str[:7])); d0 = f0.groupby(s.str[:7])['pnl_unified'].sum(); d1 = f1.groupby(s.str[:7])['pnl_unified'].sum()
    print('by month, account total before -> after: ' + ' | '.join(f"{k}: {d0.get(k, 0):+,.0f} -> {d1.get(k, 0):+,.0f}" for k in mo))
    rng = np.random.default_rng(316_001); dly = (f1.groupby(s)['pnl_unified'].sum().reindex(days, fill_value=0.0) - f0.groupby(s)['pnl_unified'].sum().reindex(days, fill_value=0.0)).to_numpy()
    bs = np.array([dly[rng.integers(0, len(dly), len(dly))].sum() for _ in range(4000)]); res['change_ci90'] = [float(np.percentile(bs, 5)), float(np.percentile(bs, 95))]
    print(f"change in the account total, 90% day-block interval: ${res['change_ci90'][0]:+,.0f} to ${res['change_ci90'][1]:+,.0f}; share of resamples where the change helps {float((bs > 0).mean()):.2f}")
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'describe')
