"""Row 602: FOMC minutes (14:00), Conference Board confidence (10:00), Philly Fed (08:30) x 9 instruments x 9 windows, the row 595 machinery
(release_windows.run_all) on rule-built dates. Prereg docs/RELEASE_MORE_PREREG_20261215.md (frozen 2026-12-15 20:22 ET).
  selftest  the rule dates on known cases (no data)
  check     volume-only validation of the rule dates (ES release-minute volume ratio vs control days): no prices, no outcomes
  run       the counted test (needs RELEASE_MORE_LOOK_ID); codes failing the frozen keep rule are passed as DROP=CODE,CODE
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_more.py <stage>"""
import os, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan'))
import release_grid as RG  # noqa: E402
import release_windows as RW  # noqa: E402
import release_ism as RI  # noqa: E402   calendar() (base + ISM; registers the ISM clocks)

NEW = {'FOMC_MIN': '14:00', 'CONFBOARD': '10:00', 'PHILLY': '08:30'}
RG.CLOCK.update(NEW)
KEEP_RATIO = 1.20   # frozen keep rule: median rule-date ratio >= 1.20 x the control median


def nth_weekday(lo, hi, weekday, nth):
    """nth (1-based; -1 = last) given weekday of every month in [lo, hi]."""
    d = pd.date_range(lo, hi, freq='D'); d = d[d.dayofweek == weekday]; s = pd.Series(d, index=d); out = []
    for _, g in s.groupby([s.index.year, s.index.month]):
        g = list(g); out.append(g[nth - 1] if nth > 0 else g[nth])
    return out


def rule_dates(base, lo='2016-01-01', hi='2027-12-31'):
    fomc = pd.to_datetime(base.date[base.report == 'FOMC']).sort_values()
    rows = [dict(date=d + pd.Timedelta(days=21), report='FOMC_MIN', clock='14:00', source='RULE scheduled decision + 21 days') for d in fomc]
    rows += [dict(date=d, report='CONFBOARD', clock='10:00', source='RULE last Tuesday') for d in nth_weekday(lo, hi, 1, -1)]
    rows += [dict(date=d, report='PHILLY', clock='08:30', source='RULE 3rd Thursday') for d in nth_weekday(lo, hi, 3, 3)]
    return pd.DataFrame(rows)


def calendar():
    """release_ism.calendar() minus CLAIMS (so PHILLY's control = the other claims Thursdays) plus the three rule-dated codes."""
    base = RI.calendar(); base = base[base.report != 'CLAIMS'].drop(columns=['n_at_clock'], errors='ignore')
    return RG.with_shared(pd.concat([base, rule_dates(base)], ignore_index=True))


def selftest():
    ok = []
    def chk(name, cond): ok.append(bool(cond)); print('PASS' if cond else 'FAIL', name)
    cb = nth_weekday('2024-01-01', '2024-12-31', 1, -1); ph = nth_weekday('2024-01-01', '2024-12-31', 3, 3)
    chk('last Tuesday Jan 2024 = 01-30', cb[0] == pd.Timestamp('2024-01-30'))
    chk('last Tuesday Apr 2024 = 04-30', cb[3] == pd.Timestamp('2024-04-30'))
    chk('3rd Thursday Jan 2024 = 01-18', ph[0] == pd.Timestamp('2024-01-18'))
    chk('3rd Thursday Feb 2024 = 02-15', ph[1] == pd.Timestamp('2024-02-15'))
    base = pd.DataFrame(dict(date=pd.to_datetime(['2024-01-31', '2024-03-20']), report='FOMC', clock='14:00', source='x'))
    r = rule_dates(base, '2024-01-01', '2024-03-31'); m = r[r.report == 'FOMC_MIN'].date.tolist()
    chk('minutes = decision + 21 days (2024-02-21, 2024-04-10)', m == [pd.Timestamp('2024-02-21'), pd.Timestamp('2024-04-10')])
    chk('minutes land on a Wednesday', all(d.dayofweek == 2 for d in m))
    cal = calendar(); chk('no CLAIMS rows in this calendar', (cal.report == 'CLAIMS').sum() == 0)
    chk('all three codes present', set(NEW) <= set(cal.report))
    chk('CLOCK registered', all(RG.CLOCK[k] == v for k, v in NEW.items()))
    print(f'selftest: {sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


def check():
    cal = calendar(); v = pd.read_parquet(os.path.join(RG.OUT, 'vol_ES.parquet')); v = v[v.ratio.notna()]; keep = []
    for code, clock in NEW.items():
        vc = v[v.clock == clock]; rule = set(cal.date[cal.report == code]); listed = set(cal.date[cal.clock == clock])
        if code == 'PHILLY':   # control = other Thursdays (all claims days) with no listed 08:30 report
            ctrl = vc[(vc.date.dt.dayofweek == 3) & ~vc.date.isin(listed)]
        else:
            wd = pd.DatetimeIndex(sorted(rule)).dayofweek.value_counts(normalize=True); use = list(wd[wd >= 0.10].index)
            ctrl = vc[vc.date.dt.dayofweek.isin(use) & ~vc.date.isin(listed)]
        d = vc[vc.date.isin(rule)]; q90 = ctrl.ratio.quantile(0.9); rel = d.ratio.median() / ctrl.ratio.median()
        ok = rel >= KEEP_RATIO; keep.append(code) if ok else None
        print(f'{code:9s} {clock}  rule n {len(d):3d} median {d.ratio.median():.2f}  control n {len(ctrl):4d} median {ctrl.ratio.median():.2f}  '
              f'x{rel:.2f}  above control q90 {np.mean(d.ratio > q90):.0%}  -> {"KEEP" if ok else "DROP"}')
        low = d.sort_values('ratio').head(5); print('   lowest rule dates', [(str(x.date()), round(y, 2)) for x, y in zip(low.date, low.ratio)])
    print('KEEP', keep)


def run():
    look = os.environ.get('RELEASE_MORE_LOOK_ID') or sys.exit('refused: RELEASE_MORE_LOOK_ID not set')
    drop = [x for x in os.environ.get('DROP', '').split(',') if x]; reports = [k for k in NEW if k not in drop]
    print('reports', reports, 'dropped by the volume check', drop)
    RW.run_all(cal=calendar(), reports=reports, out_name='release_more', seed_tag=602, look=look, windows=RW.WINDOWS_ALL + ['OVERNIGHT'])


if __name__ == '__main__':
    {'selftest': selftest, 'check': check, 'run': run}[sys.argv[1]]()
