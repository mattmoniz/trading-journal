"""Row 484 follow-up 2 (DESCRIPTIVE + POWER, explore years only): the expiry week's Mon-Thu RTH sessions as long trades.
The user 2026-12-13: 'on the Monday, Tuesday, Wednesday before options expiry, price tends to go up ... a few trades on options expiry week'.
Reads 2016-01..2025-05-16 only (already read, looks 1346/1348/1350); the 2010-15 vault is NOT read. Prints the effect, its sd and the power a
vault test would have, so the offer comes with its odds (the user's rule: power before offering a look).
  scratch/.venv/bin/python -I scripts/mining/expiry_week_power.py
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
from scipy.stats import norm

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'scripts', 'mining')]
import calendar_vault as CV  # noqa: E402
import expiry_friday_profile as EP  # noqa: E402

N_VAULT_WEEKS = 68


def log_look():
    lk = dict(family=CV.FAMILY, dataWindow='2016-01-01..2025-05-16 NQ+ES RTH day table (explore, already read; vault NOT read)', kind='EXPLORE', tests=0,
              script='scripts/mining/expiry_week_power.py', prereg=CV.PREREG, claimSlug=CV.FAMILY,
              label="Row 484 follow-up 2, descriptive + power: expiry-week Mon-Thu RTH longs (user: 'price tends to go up ... trades on options expiry week')")
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def power(effect, sd, n, alpha=0.05):
    return float(norm.cdf(effect / (sd / np.sqrt(n)) - norm.ppf(1 - alpha)))


def main():
    print('look', log_look())
    for root in ('NQ', 'ES'):
        f = CV.day_rows(root, '2016-01-01', '2025-05-16')
        ew = EP.expiry_week(f)
        wk = f.date.dt.isocalendar(); f['wkey'] = wk.year.astype(str) + '-' + wk.week.astype(str)
        cost = CV.COST_ADR[root]
        mt = f[f.dow.between(0, 3)].copy()
        mt['net'] = mt.open_to_close_adr - cost
        g = mt.groupby('wkey').agg(net=('net', 'sum'), n=('net', 'size'))
        g['exp'] = g.index.isin(set(f.wkey[ew]))
        e, o = g[g.exp].net, g[~g.exp].net
        print(f'\n{root}: Mon-Thu RTH longs summed per week (net of today\'s cost x days), 2016-01..2025-05-16')
        print(f'  expiry weeks n {len(e)}: mean {e.mean():+.3f} ADR20 (t {e.mean() / (e.std(ddof=1) / np.sqrt(len(e))):+.2f}), sd {e.std(ddof=1):.3f}, weeks up {np.mean(e > 0):.0%}')
        print(f'  other weeks  n {len(o)}: mean {o.mean():+.3f}  -> difference {e.mean() - o.mean():+.3f}')
        yrs = g[g.exp].assign(y=[k.split('-')[0] for k in g[g.exp].index]).groupby('y').net.mean().round(3).to_dict()
        print(f'  expiry weeks by year: {yrs}')
        for nm, eff in [('mined size', e.mean()), ('half of it', e.mean() / 2), ('vs other weeks (difference)', e.mean() - o.mean())]:
            print(f'  vault power ({N_VAULT_WEEKS} weeks, one-sided 5%) at {nm} {eff:+.3f}: {power(eff, e.std(ddof=1), N_VAULT_WEEKS):.2f}')
        # the picky version (Mon + Tue + Thu only, skipping Wednesday) is a SELECTION from the same table: shown, never offered as is
        mtt = mt[mt.dow.isin([0, 1, 3])].groupby('wkey').net.sum()
        sel = mtt[mtt.index.isin(set(f.wkey[ew]))]
        print(f'  [selected after looking] Mon+Tue+Thu only, expiry weeks: {sel.mean():+.3f} (t {sel.mean() / (sel.std(ddof=1) / np.sqrt(len(sel))):+.2f})')


if __name__ == '__main__':
    main()
