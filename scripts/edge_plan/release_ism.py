"""Row 596: ISM manufacturing / services (10:00 ET) x 9 instruments x 8 windows, the row 595 machinery (release_windows.run_all) on rule-built dates.
Gemini review 2026-12-15 found ISM missing from rows 592-595 (no archive of its dates). Prereg docs/RELEASE_ISM_PREREG_20261215.md.
Dates by ISM's published rule: Manufacturing ROB on the 1st business day of the month, Services on the 3rd, both 10:00 ET
(business day = Mon-Fri not a US federal holiday). A rule date that is wrong only dilutes the effect (biases toward null).
  check   volume-only validation of the rule dates (ES 10:00 minute volume ratio vs ordinary days): no prices, no outcomes
  run     the counted test (needs RELEASE_ISM_LOOK_ID)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_ism.py <stage>"""
import os, sys
import numpy as np, pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan'))
import release_grid as RG  # noqa: E402
import release_windows as RW  # noqa: E402

RG.CLOCK.update({'ISM_M': '10:00', 'ISM_S': '10:00'})


def ism_dates(lo='2016-01-01', hi='2027-12-31'):
    hol = set(USFederalHolidayCalendar().holidays(lo, hi))
    bd = [d for d in pd.bdate_range(lo, hi) if d not in hol]; s = pd.Series(bd, index=pd.DatetimeIndex(bd))
    rows = []
    for _, g in s.groupby([s.index.year, s.index.month]):
        g = list(g)
        rows.append(dict(date=g[0], report='ISM_M', clock='10:00', source='RULE 1st business day')); rows.append(dict(date=g[2], report='ISM_S', clock='10:00', source='RULE 3rd business day'))
    return pd.DataFrame(rows)


def calendar():
    base = pd.read_csv(os.path.join(RG.OUT, 'calendar.csv'), parse_dates=['date'])
    return RG.with_shared(pd.concat([base, ism_dates()], ignore_index=True))


def check():
    cal = calendar(); v = pd.read_parquet(os.path.join(RG.OUT, 'vol_ES.parquet')); v = v[(v.clock == '10:00') & v.ratio.notna()]
    listed = set(cal.date[cal.clock == '10:00']); ordv = v[~v.date.isin(listed)]; q90 = ordv.ratio.quantile(0.9)
    print(f'ES 10:00 minute volume ratio: ordinary days median {ordv.ratio.median():.2f}, q90 {q90:.2f}')
    for r in ('ISM_M', 'ISM_S', 'JOLTS', 'UMICH'):
        d = v[v.date.isin(set(cal.date[cal.report == r]))]
        print(f'  {r:6s} n {len(d):4d}  median {d.ratio.median():.2f}  share above ordinary q90 {np.mean(d.ratio > q90):.0%}')
    d = v[v.date.isin(set(cal.date[(cal.report == 'ISM_M')]))].sort_values('ratio').head(8); print('lowest ISM_M dates', [(str(x.date()), round(y, 2)) for x, y in zip(d.date, d.ratio)])


def run():
    look = os.environ.get('RELEASE_ISM_LOOK_ID') or sys.exit('refused: RELEASE_ISM_LOOK_ID not set')
    RW.run_all(cal=calendar(), reports=['ISM_M', 'ISM_S'], out_name='release_ism', seed_tag=596, look=look)


if __name__ == '__main__':
    {'check': check, 'run': run}[sys.argv[1]]()
