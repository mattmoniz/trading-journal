"""Row 484 follow-up (DESCRIPTIVE, explore years only): WHEN does the expiry-Friday drop happen?
The user 2026-12-13: 'Is there a point in the day where we can put the trade on and then maybe add more size ...
and do the probabilities get better as time passes towards expiry?'

  scratch/.venv/bin/python -I scripts/mining/expiry_friday_profile.py

Years: 2016-01-04..2025-05-16 (already read, look 1346/1348) and 2026-06-15..2026-12-11 shown apart. The 2010-15 vault is NOT read
(its go covered the frozen row 484 test only). Anything picked from these tables is a selection: it gets a forward paper log or its own
frozen test, never a verdict from here.
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'scripts', 'mining')]
import calendar_vault as CV  # noqa: E402  (reuses deepseek_pack.day_table through CV.day_rows, hr-022)

HH = [f'hh{i:02d}_adr' for i in range(13)]
MARKS = ['09:30', '10:00', '10:30', '11:00', '11:30', '12:00', '12:30', '13:00', '13:30', '14:00', '14:30', '15:00', '15:30']
ENDS = MARKS[1:] + ['16:00']
WINDOWS = {'2016-25': ('2016-01-01', '2025-05-16'), 'recent': ('2026-06-15', '2026-12-11')}


def log_look():
    lk = dict(family=CV.FAMILY, dataWindow='2016-01-01..2025-05-16 + 2026-06-15..2026-12-11 NQ+ES RTH half-hours (explore, already read; vault NOT read)',
              kind='EXPLORE', tests=0, script='scripts/mining/expiry_friday_profile.py', prereg=CV.PREREG, claimSlug=CV.FAMILY,
              label="Row 484 follow-up, descriptive: expiry-Friday intraday and expiry-week profile (user: 'a point in the day ... add more size ... better towards expiry?')")
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def t(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def expiry_week(f):
    """Mon-Thu sessions in the same ISO week as an expiry Friday that has a session."""
    wk = f.date.dt.isocalendar()
    key = wk.year.astype(str) + '-' + wk.week.astype(str)
    opx_weeks = set(key[f.opex_day == 1])
    return key.isin(opx_weeks) & f.dow.between(0, 3)


def profile(root, f, label):
    e, c = f[f.opex_day == 1], f[(f.dow == 4) & (f.opex_day == 0)]
    cost = CV.COST_ADR[root]; adr = CV.TODAY_ADR[root]
    print(f'\n===== {root} {label}: {len(e)} expiry Fridays, {len(c)} other Fridays (ADR20 units; pts = at today\'s ADR20 {adr:.0f})')
    print(' half-hour    expiry mean (t)   other Fri   cum. from open (expiry)')
    cum = 0.0
    for i, h in enumerate(HH):
        cum += e[h].mean()
        print(f'  {MARKS[i]}-{ENDS[i]} {e[h].mean():+.4f} ({t(e[h]):+.2f})    {c[h].mean():+.4f}     {cum:+.3f}  ({cum * adr:+.0f} pts)')
    print(' SHORT from each mark to the 15:59 close (net of today\'s cost):')
    print('  entry   mean   (t)    win    per hour held   pts')
    for k in range(13):
        x = -e[HH[k:]].sum(axis=1) - cost
        hrs = (13 - k) * 0.5
        print(f'  {MARKS[k]}  {x.mean():+.4f} ({t(x):+.2f})  {np.mean(x > 0):.0%}   {x.mean() / hrs:+.4f}      {x.mean() * adr:+.0f}')
    fh = e.hh00_adr + e.hh01_adr; rest = -e[HH[2:]].sum(axis=1) - cost
    fc = c.hh00_adr + c.hh01_adr; restc = -c[HH[2:]].sum(axis=1) - cost
    print(' ADD-ON QUESTION: short 10:30->close, split by the first hour (09:30-10:30):')
    for nm, m in [('first hour DOWN (trade working)', fh < 0), ('first hour UP (trade losing)', fh >= 0)]:
        print(f'  expiry, {nm:32s} n {m.sum():3d}  {rest[m].mean():+.4f} (t {t(rest[m]):+.2f}) win {np.mean(rest[m] > 0):.0%}')
    for nm, m in [('first hour DOWN', fc < 0), ('first hour UP', fc >= 0)]:
        print(f'  other Fridays, {nm:24s} n {m.sum():3d}  {restc[m].mean():+.4f} (t {t(restc[m]):+.2f})')
    ew = expiry_week(f)
    print(' THE WEEK INTO EXPIRY (open to close by weekday; Friday gap = Thursday close -> Friday open):')
    for d, nm in enumerate(['Mon', 'Tue', 'Wed', 'Thu']):
        a = f[ew & (f.dow == d)].open_to_close_adr; b = f[~ew & (f.dow == d)].open_to_close_adr
        print(f'  {nm}: expiry week {a.mean():+.4f} (t {t(a):+.2f}, n {len(a)})   other weeks {b.mean():+.4f}')
    print(f'  Friday overnight gap: expiry {e.gap_adr.mean():+.4f} (t {t(e.gap_adr):+.2f})   other Fridays {c.gap_adr.mean():+.4f}')
    q = e.date.dt.month.isin([3, 6, 9, 12])
    for nm, m in [('quarterly (futures expire too)', q), ('monthly only', ~q)]:
        x = -e[m].open_to_close_adr - cost
        print(f'  {nm:31s} n {m.sum():3d}  short open->close {x.mean():+.4f} (t {t(x):+.2f})')


def main():
    print('look', log_look())
    for label, (lo, hi) in WINDOWS.items():
        for root in ('NQ', 'ES'):
            f = CV.day_rows(root, lo, hi)
            if label == 'recent':
                e = f[f.opex_day == 1]
                x = -e[HH].cumsum(axis=1)
                print(f'\n{root} recent: {len(e)} expiry Fridays; short P&L by mark (cum. from open): ' +
                      ' '.join(f'to {ENDS[i]} {x.iloc[:, i].mean():+.3f}' for i in (1, 3, 5, 7, 9, 11, 12)))
            else:
                profile(root, f, label)


if __name__ == '__main__':
    main()
