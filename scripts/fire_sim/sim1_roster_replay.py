#!/usr/bin/env python3
"""Combined-book check of ONE change (hr-073, docs/TRADE_PREVENTION_REGISTER.md rule 2): Sim1 trades only its roster, every other type goes log-only.
Design + prereg docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 7 (register row 319). Uses the champion's own engine (unified_account.build) and its
extra_stand_down_ids hook, so every live gate stays in place and the roster has the lowest precedence.
What is printed: counts, the BEFORE account book, and the result of the removed trades as ONE group OUTSIDE the hidden-result types. What is never printed: the
after-change account total or the change in it (after the change the paper account holds one hidden-result setup, so either figure would be that setup's own result),
and any figure for a hidden-result type.
Stages: describe (counts only, no outcome) | run (logs its look first).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/fire_sim/sim1_roster_replay.py <stage>"""
import json
import os
import re
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import unified_account as UA  # noqa: E402
from fade_log_only_replay import forward_test_types  # noqa: E402  (the hidden-result types, read from the live map)

FAMILY = CLAIM = 'sim1_trade_roster_20261205'; PREREG = 'docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md'
OUT = os.path.join(ROOT, 'scratch', 'onoff_journal', 'sim1_roster'); WINDOW_END = '2026-12-05'; FORWARD_FROM, RECENT_FROM = '2026-11-26', '2026-11-05'


def roster_types():
    """The Sim1 trade roster, read from the live constant (never a typed copy)."""
    src = open(os.path.join(ROOT, 'server', 'services', 'setupEligibility.js')).read(); blk = src[src.index('export const SIM1_TRADE_ROSTER = {'):]; blk = blk[:blk.index('\n};')]
    r = set(re.findall(r"\['([A-Z0-9_]+)',\s*\{\s*name:", blk))
    if len(r) < 1:
        sys.exit('roster not found in setupEligibility.js')
    return r


def main(stage):
    os.makedirs(OUT, exist_ok=True); C = UA.build_context(WINDOW_END); f0, days = UA.build(WINDOW_END, C=C); days = [str(x) for x in days]
    roster, hidden = roster_types(), forward_test_types(); st = f0['setup_type'].astype(str); s = f0['eff_session_date'].astype(str)
    m = (~st.isin(roster)).to_numpy(); t0 = f0['taken'].to_numpy(bool); hid = st.isin(hidden).to_numpy()
    print(f"roster {sorted(roster)}; hidden-result types {len(hidden)}")
    print(f"fires {len(f0)} on {len(days)} sessions ({days[0]}..{days[-1]}); off-roster fires {int(m.sum())} across {st[m].nunique()} types; roster fires {int((~m).sum())}")
    print(f"the main model TAKES {int(t0.sum())} of them: {int((m & t0).sum())} off the roster ({int((m & t0 & hid).sum())} from hidden-result types, {int((m & t0 & ~hid).sum())} from the rest), {int((~m & t0).sum())} on it")
    print('off-roster fires by the baseline decision (counts):', json.dumps({k: int(v) for k, v in f0.loc[m, 'b0_reason'].value_counts().items()}))
    for lab, lo in ((f'last 30 days (from {RECENT_FROM})', RECENT_FROM), (f'since the day switch went live ({FORWARD_FROM})', FORWARD_FROM)):
        w = (s >= lo).to_numpy(); nd = len([d for d in days if d >= lo])
        print(f"{lab}: {nd} sessions; off-roster trades taken {int((m & t0 & w).sum())} ({int((m & t0 & w).sum()) / max(nd, 1):.1f} a session; {int((m & t0 & w & hid).sum())} hidden-result, {int((m & t0 & w & ~hid).sum())} other); roster trades {int((~m & t0 & w).sum())}")
        print('   off-roster trades taken by type (counts): ' + ', '.join(f"{k} {int(v)}" for k, v in st[m & t0 & w].value_counts().head(14).items()))
    if stage == 'describe':
        return
    mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        lk = dict(family=FAMILY, dataWindow=f'{days[0]}..{days[-1]} recorded Sim1-parity fires (champion B0 replay, every live gate in place)', kind='EXPLORE', tests=1,
                  label='Row 319: combined-book check of the Sim1 trade roster (trades removed, overlap, side effects; the removed group outside the hidden-result types as one figure)',
                  script='scripts/fire_sim/sim1_roster_replay.py', prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run1', notes=dict(window_end=WINDOW_END, roster=sorted(roster)))
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True); i = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
        if i is None:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(i) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    ids = f0.loc[m, 'id'].astype(int).tolist(); f1, _ = UA.build(WINDOW_END, C=C, extra_stand_down_ids=ids, extra_reason=UA.ROSTER_REASON); t1 = f1['taken'].to_numpy(bool)
    print(f"the roster removes {int((m & t0).sum())} trades; {int((m & ~t0).sum())} off-roster fires were already not taken (another gate had them: overlap); "
          f"side effects on ROSTER fires: {int((~m & ~t0 & t1).sum())} become trades (no opposite position in the way any more), {int((~m & t0 & ~t1).sum())} stop being trades; off-roster fires still taken after the change: {int((m & t1).sum())}")
    a = UA.compute_book_metrics(f0, days); res = dict(before=dict(total=a['total'], trades=a['trades'], days=a['days'], maxDrawdown=a['maxDrawdown']))
    print(f"BEFORE, the main model's account over the whole window: ${a['total']:+,.0f} on {a['trades']} trades / {a['days']} sessions, deepest dip ${a['maxDrawdown']:,.0f}")
    g = m & t0 & ~hid; pnl = f0['pnl_unified'].to_numpy(float); rng = np.random.default_rng(319_001)
    for lab, lo in (('whole recorded window', None), (f'last 30 days (from {RECENT_FROM})', RECENT_FROM), (f'since the day switch went live ({FORWARD_FROM})', FORWARD_FROM)):
        w = g if lo is None else g & (s >= lo).to_numpy(); d = [x for x in days if lo is None or x >= lo]
        dly = f0.loc[w].groupby(s[w])['pnl_unified'].sum().reindex(d, fill_value=0.0).to_numpy(); bs = np.array([dly[rng.integers(0, len(dly), len(dly))].sum() for _ in range(4000)])
        lo5, hi95 = float(np.percentile(bs, 5)), float(np.percentile(bs, 95)); n = int(w.sum()); tot = float(pnl[w].sum())
        word = 'PAID as a group (interval above zero)' if lo5 > 0 else ('LOST as a group (interval below zero)' if hi95 < 0 else 'no clear result either way (interval spans zero)')
        res[lab] = dict(trades=n, total=tot, perTrade=tot / n if n else None, ci90=[lo5, hi95], sessions=len(d), reading=word)
        print(f"removed trades outside the hidden-result types, {lab}: {n} trades on {len(d)} sessions, ${tot:+,.0f} (${tot / n if n else 0:+,.1f} a trade), 90% day-block interval ${lo5:+,.0f} to ${hi95:+,.0f}: {word}")
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'describe')
