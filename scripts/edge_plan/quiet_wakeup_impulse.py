"""Row 284 autopsy (descriptive, user 2026-12-04 "How can we dial it in"): the average path after a wake-up, in its own direction, minute by
minute (an event study / impulse response). Uses the triggers of looks 841 (explore + recent) and 842 (sealed, already spent for this
family). Gross points from the entry (next bar's open), no costs; also in ADR20 units. NOTHING here is a test: it shapes a rule that can
only be judged FORWARD (the sealed year is spent for this family). Logs one EXPLORE look (tests 0) before reading any path.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/quiet_wakeup_impulse.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import drop_anticipation as DA  # noqa: E402
import quiet_wakeup as QW  # noqa: E402
KS = [1, 2, 5, 10, 15, 20, 30, 45, 60, 90, 120]


def paths(M, T):
    ns, c, k = M.ns.to_numpy(), M.close.to_numpy(float), M.contract.to_numpy()
    out = np.full((len(T), len(KS)), np.nan)
    i0 = np.searchsorted(ns, T.start_ns.to_numpy(), 'left')
    for j, kk in enumerate(KS):
        tgt = T.start_ns.to_numpy() + (kk - 1) * DA.NS_MIN            # close of the k-th bar after entry
        ii = np.searchsorted(ns, tgt, 'right') - 1
        ok = (ii >= i0) & (ii < len(ns)) & (k[np.clip(ii, 0, len(ns) - 1)] == k[np.clip(i0, 0, len(ns) - 1)])
        out[:, j] = np.where(ok, T.s.to_numpy() * (c[np.clip(ii, 0, len(ns) - 1)] - T.entry.to_numpy()), np.nan)
    return out


def main():
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=QW.FAMILY, dataWindow='NQ 2016-09-09..2026-12-03 (explore + recent; sealed already spent, look 842)', kind='EXPLORE', tests=0,
        label='Row 284 autopsy: average path after a wake-up (event study), descriptive', script='scripts/edge_plan/quiet_wakeup_impulse.py',
        prereg=QW.PREREG + '#10', claimSlug=QW.FAMILY, ref='quiet_wakeup_impulse_20261204')) + "); console.log('look ' + id); process.exit(0); })")
    r = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit('LOOK LOG FAILED: ' + r.stderr[-300:])
    print(r.stdout.strip().split('\n')[-1])
    M = DA.minutes('NQ')
    A = pd.concat([pd.read_parquet(os.path.join(QW.OUT, 'triggers_NQ.parquet')), pd.read_parquet(os.path.join(QW.OUT, 'sealed_triggers_NQ.parquet'))])
    A = A[A.ride_a.notna()].reset_index(drop=True)
    P = paths(M, A)
    y = A.trade_date.dt.year
    A['era'] = np.select([y <= 2019, y <= 2022, A.trade_date <= '2025-05-16', A.trade_date <= '2026-06-14'], ['2016-19', '2020-22', '2023-25', 'sealed 25-26'], 'recent 26')
    rows = []
    for (part, origin, era), g in A.groupby(['part', 'origin', 'era']):
        pp = P[g.index]
        rows.append(dict(part=part, origin=origin, era=era, n=len(g), **{f'+{k}m': round(float(np.nanmean(pp[:, j])), 1) for j, k in enumerate(KS)}))
    R = pd.DataFrame(rows)
    pd.set_option('display.width', 250)
    for part in ('RTH', 'GLX'):
        print(f'\n{part}: average points in the burst direction after entry (gross, no costs)')
        print(R[(R.part == part)].drop(columns='part').to_string(index=False))
    R.to_csv(os.path.join(QW.OUT, 'impulse.csv'), index=False)


if __name__ == '__main__':
    main()
