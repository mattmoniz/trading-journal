"""Row 484 follow-up 3 (DESCRIPTIVE, explore years only): WHEN, inside each expiry-week day, does the up-move happen, and how much of it is overnight?
The user 2026-12-13: 'I'm not looking to hold for the whole week, but I am looking to enter daily at certain points if there are patterns ... get in and get
out as needed, but not hold overnight.'
Reads 2016-01-04..2025-05-16 only (already read, looks 1346/1348/1350/1351); the 2010-15 vault is NOT read. 4 days x 13 half-hours = 52 cells a market:
some will look 'significant' by chance, so this is a map for choosing a few frozen, pre-declared trades, never a verdict.
  scratch/.venv/bin/python -I scripts/mining/expiry_week_intraday.py
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'scripts', 'mining')]
import calendar_vault as CV  # noqa: E402
import expiry_friday_profile as EP  # noqa: E402

HH, MARKS, ENDS = EP.HH, EP.MARKS, EP.ENDS
DAYS = ['Mon', 'Tue', 'Wed', 'Thu']
OUT = os.path.join(REPO, 'scratch', 'calendar_vault', 'expiry_week_intraday.txt')


def log_look():
    lk = dict(family=CV.FAMILY, dataWindow='2016-01-01..2025-05-16 NQ+ES RTH half-hours + overnight gap (explore, already read; vault NOT read)', kind='EXPLORE', tests=0,
              script='scripts/mining/expiry_week_intraday.py', prereg=CV.PREREG, claimSlug=CV.FAMILY,
              label="Row 484 follow-up 3, descriptive: expiry-week Mon-Thu intraday half-hour map + overnight share (user: 'enter daily at certain points ... not hold overnight')")
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def t(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def main():
    lines = [f'look {log_look()}']
    for root in ('NQ', 'ES'):
        f = CV.day_rows(root, '2016-01-01', '2025-05-16'); ew = EP.expiry_week(f); adr = CV.TODAY_ADR[root]
        lines.append(f'\n===== {root} (ADR20 units; pts at today\'s ADR20 {adr:.0f}); expiry week vs other weeks =====')
        for d, nm in enumerate(DAYS):
            e, o = f[ew & (f.dow == d)], f[~ew & (f.dow == d)]
            lines.append(f'\n {nm}: expiry n {len(e)}, other n {len(o)}')
            lines.append(f'  overnight gap (prior 16:00 -> 09:30): expiry {e.gap_adr.mean():+.3f} (t {t(e.gap_adr):+.2f})  other {o.gap_adr.mean():+.3f}')
            lines.append(f'  RTH open -> close:                    expiry {e.open_to_close_adr.mean():+.3f} (t {t(e.open_to_close_adr):+.2f})  other {o.open_to_close_adr.mean():+.3f}')
            lines.append('  half-hour     expiry (t)        other     expiry-other   cum expiry (pts)')
            cum = 0.0
            for i, h in enumerate(HH):
                cum += e[h].mean()
                lines.append(f'  {MARKS[i]}-{ENDS[i]}  {e[h].mean():+.4f} ({t(e[h]):+.2f})  {o[h].mean():+.4f}   {e[h].mean() - o[h].mean():+.4f}      {cum:+.3f} ({cum * adr:+.0f})')
            # the three natural same-day blocks, pre-declared before looking at the cells: morning 09:30-11:30, midday 11:30-14:00, afternoon 14:00-16:00
            for blk, cols in [('morning 09:30-11:30', HH[0:4]), ('midday 11:30-14:00', HH[4:9]), ('afternoon 14:00-16:00', HH[9:13])]:
                xe, xo = e[cols].sum(axis=1), o[cols].sum(axis=1)
                lines.append(f'  block {blk:22s} expiry {xe.mean():+.4f} (t {t(xe):+.2f}, up {np.mean(xe > 0):.0%})  other {xo.mean():+.4f}')
        # pooled: the Mon-Thu MORNING block (09:30-11:30) as four same-day longs per expiry week, net of today's cost; power for a 2010-15 vault test (68 expiry weeks)
        from scipy.stats import norm
        mt = f[f.dow.between(0, 3)].copy(); mt['am'] = mt[HH[0:4]].sum(axis=1) - CV.COST_ADR[root]; mt['exp'] = ew[mt.index]
        xe, xo = mt[mt.exp].am, mt[~mt.exp].am
        sd = xe.std(ddof=1); n_v = 68 * 4
        yrs = mt[mt.exp].groupby(mt[mt.exp].date.dt.year).am.mean().round(3).to_dict()
        lines.append(f'\n POOLED Mon-Thu morning long 09:30-11:30, net: expiry {xe.mean():+.4f} (t {t(xe):+.2f}, n {len(xe)}, up {np.mean(xe > 0):.0%}, sd {sd:.3f}) = {xe.mean() * adr:+.0f} pts a morning;'
                     f' other weeks {xo.mean():+.4f} (n {len(xo)}); by year {yrs}')
        for nm, eff in [('mined size', xe.mean()), ('half', xe.mean() / 2), ('vs other weeks', xe.mean() - xo.mean())]:
            lines.append(f'  vault power ({n_v} mornings, one-sided 5%) at {nm} {eff:+.4f}: {norm.cdf(eff / (sd / np.sqrt(n_v)) - 1.645):.2f}')
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
