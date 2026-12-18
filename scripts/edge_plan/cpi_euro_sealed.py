"""Register row 615: the ONE held-back-year read of the CPI-morning euro long (row 601's CPI/6E/OVERNIGHT cell), one full 6E.
Prereg docs/CPI_EURO_HELD_BACK_PREREG_20261216.md (frozen before any held-back outcome). Row 601's own window code (release_windows.window_values, hr-022).
  rehearse   2022-01-01..2025-05-16 with the same code: must reproduce 41 trades / +$153.3 a trade (writes the gate file)
  sealed     spends the SEALED look (once, database-enforced), then reads 2025-05-17..2026-06-14
Run: set -a; . ./.env; set +a; scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/cpi_euro_sealed.py rehearse|sealed"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import release_grid as RG  # noqa: E402
import release_windows as RW  # noqa: E402

ROOT = RG.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'cpi_euro_sealed'); os.makedirs(OUT, exist_ok=True)
GATE, RES = os.path.join(OUT, 'rehearse_ok.json'), os.path.join(OUT, 'sealed_read.json')
USD_PT, COST = 125000.0, 2 * 6.25 + 4.80            # one full 6E: $125,000 a point; 2 ticks + $4.80 round-trip fee
SEALED = ('2025-05-17', '2026-06-14'); FAMILY = 'cpi_euro_overnight_20261216'
SEALED_DATES = ['2025-06-11', '2025-07-15', '2025-08-12', '2025-09-11', '2025-10-24', '2025-12-18', '2026-01-13', '2026-02-13', '2026-03-11', '2026-04-10', '2026-05-12', '2026-06-10']
COLS = ['open', 'high', 'low', 'close', 'volume']


def trades(df, days):
    """Row 601's OVERNIGHT window on these CPI dates: entry = 18:00 open the evening before, exit = price 5 min before 08:30. Dollars on one full 6E."""
    B = RG.Bars(df); A = RG.adr20(df); sess = pd.DatetimeIndex(sorted(df.trade_date.unique()))
    days = pd.DatetimeIndex(days); sig, en, ex, _ = RW.window_values(B, A, sess, '08:30', days)['OVERNIGHT']
    T = pd.DataFrame(dict(date=days.date, entry=en, exit=ex)); T['usd'] = (T.exit - T.entry) * USD_PT - COST
    return T


def summary(T):
    u = T.usd.dropna(); h = len(u) // 2
    return dict(n=int(len(u)), dropped=[str(d) for d in T[T.usd.isna()].date], mean=round(float(u.mean()), 2), median=round(float(u.median()), 2),
                winners=round(float((u > 0).mean()), 3), worst=round(float(u.min()), 2), best=round(float(u.max()), 2),
                t=round(float(u.mean() / (u.std(ddof=1) / np.sqrt(len(u)))), 2) if len(u) > 2 else None,
                halves=[round(float(u.iloc[:h].mean()), 2), round(float(u.iloc[h:].mean()), 2)], trades=[[str(d), round(float(x), 2)] for d, x in zip(T.date, T.usd)])


def rehearse():
    cal = RG.build_calendar(); days = cal[(cal.report == 'CPI') & (cal.date >= '2022-01-01')].date
    df = RG.load_bars('6E', COLS, '2021-11-01', '2025-05-16'); s = summary(trades(df, days)); print(json.dumps({k: s[k] for k in ('n', 'mean', 'median', 'winners')}))
    if s['n'] == 41 and abs(s['mean'] - 153.3) <= 1.0:
        json.dump(s, open(GATE, 'w')); print('rehearsal reproduces row 601 / look 1652: OK')
    else:
        sys.exit('rehearsal does NOT reproduce: fix before the sealed read')


def sealed():
    assert os.path.exists(GATE), 'refused: run rehearse first (cv-111)'; assert not os.path.exists(RES), 'refused: the held-back read is done'
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{SEALED[0]}..{SEALED[1]}', kind='SEALED', tests=1,
                        script='scripts/edge_plan/cpi_euro_sealed.py', prereg='docs/CPI_EURO_HELD_BACK_PREREG_20261216.md', claimSlug=FAMILY, ref='cpi_euro_overnight_20261216_sealed',
                        label='Row 615: the ONE held-back-year read of the CPI-morning euro long (one full 6E), user permission 2026-12-16'))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert look, 'no look id'
    df = pd.read_parquet(f'{RG.SC}/stitched_1m_6E.parquet', columns=COLS + ['trade_date'], filters=[('trade_date', '>=', pd.Timestamp('2025-04-01')), ('trade_date', '<=', pd.Timestamp(SEALED[1]))])
    assert df.trade_date.max() <= pd.Timestamp(SEALED[1]) and df.index.tz is not None
    s = summary(trades(df, SEALED_DATES)); s['look'] = look; s['verdict'] = 'HELD' if s['mean'] > 0 else 'FAILED'
    json.dump(s, open(RES, 'w'), indent=1); print(json.dumps(s, indent=1))


if __name__ == '__main__':
    {'rehearse': rehearse, 'sealed': sealed}[sys.argv[1]]()
