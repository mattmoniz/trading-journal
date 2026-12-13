"""Register row 484: DeepSeek's calendar leads (expiry-Friday short, Monday long) on the untouched 2010-2015 vault.
Prereg (FROZEN before any vault result): docs/CALENDAR_VAULT_PREREG_20261213.md

  scratch/.venv/bin/python -I scripts/mining/calendar_vault.py selftest   # trade math on synthetic rows
  scratch/.venv/bin/python -I scripts/mining/calendar_vault.py check      # end-to-end on the ALREADY-READ 2016..2025-05-16 years; must reproduce the mined numbers
  scratch/.venv/bin/python -I scripts/mining/calendar_vault.py vault      # THE one vault look (user go 2026-12-13 ~11:13: 'Can you backtest this data as opposed to waiting years?')

Reuses deepseek_pack.day_table() (hr-022) with its window moved; nothing is re-implemented.
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'scripts', 'mining'), os.path.join(REPO, 'scripts', 'quant')]
import deepseek_pack as DP  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'calendar_vault_20261213'
PREREG = 'docs/CALENDAR_VAULT_PREREG_20261213.md'
OUT = os.path.join(REPO, 'scratch', 'calendar_vault')
COST_ADR = {'NQ': 1.5 / 628, 'ES': 0.9 / 95}          # prereg section 4: today's cost ratio (recent-window mean ADR20 628 / 95 pts)
COST_PTS = {'NQ': 1.5, 'ES': 0.9}
USD_PT = {'NQ': 2.0, 'ES': 5.0}                         # MNQ / MES, server/config/instruments.js
TODAY_ADR = {'NQ': 628.0, 'ES': 95.0}   # NOTE (2026-12-13 13:00): the 2026-06-15..12-11 MEAN ADR20, not the current one (12-14: NQ 889.6, ES 159.9); name frozen with the prereg
WINDOWS = {'check': ('2016-01-01', '2025-05-16'), 'vault': ('2010-01-01', '2015-12-31')}
TESTS = [('T1', 'NQ', 'opex', -1), ('T2', 'NQ', 'monday', +1), ('T3', 'ES', 'monday', +1)]   # counted, Holm over 3
DESCRIBED = [('D1', 'ES', 'opex', -1)]
NO_EVENTS = pd.DataFrame({'event_date': pd.Series([], dtype=object), 'event_type': pd.Series([], dtype=object)})


def day_rows(root, lo, hi):
    DP.LO, DP.HI = pd.Timestamp(lo), pd.Timestamp(hi)
    f = DP.day_table(root, NO_EVENTS)
    f['date'] = pd.to_datetime(f.date)
    assert f.date.max() <= pd.Timestamp(hi) and f.date.min() >= pd.Timestamp(lo)
    assert not f.date.between(*map(pd.Timestamp, DP.SEALED)).any()
    return f


def select(f, kind):
    return f.opex_day == 1 if kind == 'opex' else f.dow == 0


def contrast(f, kind):
    if kind == 'opex':
        return f[(f.opex_day == 1)].open_to_close_adr.mean() - f[(f.dow == 4) & (f.opex_day == 0)].open_to_close_adr.mean()
    return f[f.dow == 0].open_to_close_adr.mean() - f[f.dow.between(1, 4)].open_to_close_adr.mean()


def trade_series(f, root, kind, side):
    e = f[select(f, kind)]
    return e.date.to_numpy(), side * e.open_to_close_adr.to_numpy() - COST_ADR[root], e


def mde(x):
    return (1.645 + 0.8416) * np.std(x, ddof=1) / np.sqrt(len(x))


def evaluate(F, tests, counted=True):
    res = {}
    for name, root, kind, side in tests:
        f = F[root]; d, x, e = trade_series(f, root, kind, side)
        half1 = x[pd.DatetimeIndex(d) <= pd.Timestamp('2012-12-31')]; half2 = x[pd.DatetimeIndex(d) >= pd.Timestamp('2013-01-01')]
        era_cost = side * e.open_to_close_adr.to_numpy() - COST_PTS[root] / e.adr20_pts.to_numpy()
        by_year = pd.Series(x, index=pd.DatetimeIndex(d).year).groupby(level=0).mean().round(3).to_dict()
        res[name] = dict(root=root, kind=kind, side='short' if side < 0 else 'long', n=int(len(x)),
                         mean=float(x.mean()), t=float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))),
                         p=V.stationary_boot_p(x), ci90=V.block_ci(x), half1=float(half1.mean()), half2=float(half2.mean()),
                         n_half=[int(len(half1)), int(len(half2))], contrast=float(contrast(f, kind)),
                         win=float(np.mean(x > 0)), median=float(np.median(x)), worst=float(x.min()),
                         era_cost_net=float(era_cost.mean()), drift_all_days=float(f.open_to_close_adr.mean()),
                         mde=float(mde(x)), by_year={int(k): v for k, v in by_year.items()},
                         today_pts=float(x.mean() * TODAY_ADR[root]), today_usd=float(x.mean() * TODAY_ADR[root] * USD_PT[root]))
    if counted:
        adj = V.holm([res[n]['p'] for n, *_ in tests])
        for (n, *_), a in zip(tests, adj):
            r = res[n]; r['holm'] = float(a)
            right_contrast = r['contrast'] < 0 if r['kind'] == 'opex' else r['contrast'] > 0
            halves = r['half1'] > 0 and r['half2'] > 0
            r['verdict'] = ('CONFIRMED' if a < 0.05 and halves and right_contrast else
                            'LEAN' if r['p'] < 0.10 and halves else 'NOT SHOWN')
    return res


def log_look(window, kind, tests, label):
    lk = dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=tests, label=label,
              script='scripts/mining/calendar_vault.py', prereg=PREREG, claimSlug=FAMILY,
              notes=json.dumps({'mode': kind, 'user_go': "2026-12-13 'Can you backtest this data as opposed to waiting years?' (vault, this test only)"}))
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    if lid is None:
        sys.exit('look ledger returned no id (same ref already logged?): refusing to read without a fresh look')
    return lid


def show(res):
    for n, r in res.items():
        v = f" holm {r['holm']:.3f} -> {r['verdict']}" if 'holm' in r else ' (described)'
        print(f"{n} {r['root']} {r['kind']:6s} {r['side']:5s} n {r['n']:3d} net {r['mean']:+.4f} ADR20 (t {r['t']:+.2f}, p {r['p']:.3f}, 90% {r['ci90'][0]:+.3f}..{r['ci90'][1]:+.3f})"
              f" halves {r['half1']:+.3f}/{r['half2']:+.3f} contrast {r['contrast']:+.3f} win {r['win']:.0%} today {r['today_pts']:+.1f} pts ${r['today_usd']:+.0f}{v}")


def selftest():
    d = pd.date_range('2011-01-03', periods=40, freq='B')
    f = pd.DataFrame({'date': d, 'dow': d.dayofweek, 'adr20_pts': 40.0})
    f['opex_day'] = ((f.dow == 4) & (d.day >= 15) & (d.day <= 21)).astype(int)
    f['open_to_close_adr'] = np.where(f.opex_day == 1, -0.5, np.where(f.dow == 0, 0.3, 0.0))
    _, x, _ = trade_series(f, 'NQ', 'opex', -1)
    assert np.allclose(x, 0.5 - COST_ADR['NQ']), x
    _, y, _ = trade_series(f, 'ES', 'monday', +1)
    assert np.allclose(y, 0.3 - COST_ADR['ES']) and len(y) == (f.dow == 0).sum()
    n_tf = int(f.dow.between(1, 4).sum())                             # Tue-Fri includes the 2 expiry Fridays at -0.5
    assert contrast(f, 'opex') == -0.5 and abs(contrast(f, 'monday') - (0.3 + 1.0 / n_tf)) < 1e-12
    assert f.opex_day.sum() == 2                                     # Jan 21 and Feb 18 2011
    print('selftest OK (4 checks)')


def run(mode):
    lo, hi = WINDOWS[mode]
    if mode == 'check':
        lid = log_look(f'{lo}..{hi} NQ+ES RTH day table (years already read by the DeepSeek review, look 1346): end-to-end code check, no new information',
                       mode, 0, 'Row 484 code check: reproduce the mined calendar numbers on already-read years before the vault look')
    else:
        lid = log_look(f'VAULT {lo}..{hi} NQ+ES RTH day table (2010-04-09 first ADR20): expiry-Friday short + Monday long, 3 counted tests',
                       mode, 3, "Row 484 vault look: DeepSeek's calendar leads on untouched 2010-2015 (user go 2026-12-13)")
    print('look', lid)
    F = {r: day_rows(r, lo, hi) for r in ('NQ', 'ES')}
    for r in F:
        print(r, len(F[r]), 'sessions', F[r].date.min().date(), F[r].date.max().date(), 'opex', int(F[r].opex_day.sum()), 'mondays', int((F[r].dow == 0).sum()))
    if mode == 'check':
        raw = {(r, k): F[r][select(F[r], k)].open_to_close_adr for r in ('NQ', 'ES') for k in ('opex', 'monday')}
        got = {f'{r} {k}': (round(float(v.mean()), 3), int(len(v))) for (r, k), v in raw.items()}
        print('raw open-to-close means (must match the mined: NQ opex -0.141/110, NQ monday +0.074/424, ES monday +0.053/424, ES opex -0.069/110):', got)
        assert got['NQ opex'] == (-0.141, 110) and got['NQ monday'] == (0.074, 424) and got['ES monday'] == (0.053, 424) and got['ES opex'] == (-0.069, 110), got
        print('CHECK OK: the script reproduces the mined numbers')
        return
    res = evaluate(F, TESTS) | evaluate(F, DESCRIBED, counted=False)
    show(res)
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(look=lid, prereg=PREREG, window=[lo, hi], cost_adr=COST_ADR, results=res), open(os.path.join(OUT, 'vault_result.json'), 'w'), indent=1, default=float)
    print('wrote', os.path.join(OUT, 'vault_result.json'))


if __name__ == '__main__':
    m = sys.argv[1] if len(sys.argv) > 1 else ''
    if m == 'selftest':
        selftest()
    elif m in WINDOWS:
        run(m)
    else:
        sys.exit('usage: calendar_vault.py selftest | check | vault')
