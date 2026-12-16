"""Row 564 follow-up (DESCRIBED only, one EXPLORE look): is 'WITH a top-quarter 15-min pre-move, hold 30 min' special to the Shanghai auction clocks, or every overnight half hour in gold's
recent regime? Same rule functions as row 527 (sge_auction_gold.events/trades, hr-022), bar-priced gross per MGC (no cost), clocks every 30 min Shanghai 06:15..21:45 (= 17:15..08:45 ET in winter).
Windows: recent 2025-05-17..2026-12-08 vs 2021-01-01..2025-05-16 (both already opened). Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/sge_with_sweep.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import sge_auction_gold as S  # noqa: E402
import validate as QV  # noqa: E402
FAMILY = 'sge_auction_gold_recent_20261214'; OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'sge_auction_recent')
W = {'2021..2025-05-16': (pd.Timestamp('2021-01-01'), pd.Timestamp('2025-05-16')), 'recent': (pd.Timestamp('2025-05-17'), pd.Timestamp('2026-12-08'))}
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=0, script='scripts/gold_crude/sge_with_sweep.py', prereg='docs/SGE_AUCTION_GOLD_RECENT_PREREG_20261214.md', claimSlug=FAMILY,
                   ref=f'{FAMILY}_with_sweep', dataWindow='GC 1-min bars 2020-01..2026-12-08 (already opened)', label='Row 564 described follow-up: WITH-the-pre-move at every overnight half hour, recent vs 2021-25'))], cwd=ROOT, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-300:]; print('look', r.stdout.strip().splitlines()[-1])
S.LAST, S.LOAD_FROM = pd.Timestamp('2026-12-08'), pd.Timestamp('2019-12-01')
d = pd.read_parquet(f'{S.stage_ab.SC}/stitched_1m_GC.parquet', columns=['open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', S.LOAD_FROM), ('trade_date', '<=', S.LAST)]); d.index = d.index.as_unit('ns')
cost, mult = S.spec_micro(); rows = []
for hh in range(6, 22):
    for mm in (15, 45):
        T = S.trades(S.events(d, hh, mm, days=pd.bdate_range('2020-01-02', S.LAST)), cost, mult); F = T[T.fire & T.tradeable]
        g = -(F.side * (F.exit - F.entry)) * mult   # WITH the pre-move, gross
        et = (pd.Timestamp('2026-01-05', tz=S.TZ) + pd.Timedelta(hours=hh, minutes=mm)).tz_convert('America/New_York').strftime('%H:%M')
        row = dict(shanghai=f'{hh:02d}:{mm:02d}', et_winter=et)
        for k, (a, b) in W.items():
            x = g[(F.day >= a) & (F.day <= b)].to_numpy(float); h = QV.hac_mean_test(x) if len(x) > 20 else dict(mean=np.nan, t=np.nan)
            row[k] = (len(x), round(float(h['mean']), 2), round(float(h['t']), 2))
        rows.append(row); print(row, flush=True)
R = pd.DataFrame(rows); R.to_json(f'{OUT}/with_sweep.json', orient='records', indent=1)
rec = np.array([v[1] for v in R.recent]); old = np.array([v[1] for v in R['2021..2025-05-16']])
print('recent: mean of 32 clocks', rec.mean().round(2), 'positive', (rec > 0).sum(), '/ 32 | 2021-25: mean', old.mean().round(2), 'positive', (old > 0).sum())
