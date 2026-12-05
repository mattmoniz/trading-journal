"""Audit of row 298 (sealed look 888 + post-sealed look 889), post hoc, from the SAVED rides of that look: no held-back bar is read again.
History context from the saved 2011-2016 rides (looks 865 / 883) and an in-sample re-read of 2016-2025. Logs its own look first.
Descriptive: nothing here changes the zones.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_sealed_audit.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_sealed as S  # noqa: E402

V = S.V
TV = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'opening_half_hour_tight_vault')


def roll_share(x, n, value):
    """Share of the n-event windows (in time order) whose mean is at or below `value`; the lowest window mean."""
    c = np.r_[0.0, np.cumsum(np.asarray(x, float))]; m = (c[n:] - c[:-n]) / n
    return float((m <= value).mean()), float(m.min()), int(len(m))


def main():
    mk = os.path.join(S.OUT, 'look_audit.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='saved rides of looks 888 / 889 (held-back bars NOT re-read); saved 2011-2016 rides; 2016-09-09..2025-05-16 NQ re-read (in-sample)', kind='EXPLORE', tests=0,
                  label='Row 298 audit: the held-back result by part and quarter, both forms; how often 164-event stretches this flat occurred in 2011-2025', script='scripts/edge_plan/opening_half_hour_sealed_audit.py',
                  prereg=S.PREREG, claimSlug=S.CLAIM, ref='opening_half_hour_20261204_sealed_audit1', notes={'post_hoc': True, 'no_sealed_bar_reread': True})
        open(mk, 'w').write(str(S.log_look(lk)) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    R = pd.read_parquet(os.path.join(S.OUT, 'sealed_NQ.parquet')); T = pd.read_parquet(os.path.join(S.OUT, 'sealed_NQ_tight.parquet')); r, t = R[R.fifth], T[T.fifth]
    usd = lambda q: 2 * (q.gross.mean() - V.Q.COST)                                # noqa: E731
    print(f'A. held-back events {len(r)}; ADR20 median {r.adr.median():.0f} (5th-95th {r.adr.quantile(.05):.0f} to {r.adr.quantile(.95):.0f})')
    for lab, q, qt in [('sealed year to 2026-06-14', r[r.trade_date <= S.SPLIT], t[t.trade_date <= S.SPLIT]), ('months after it', r[r.trade_date > S.SPLIT], t[t.trade_date > S.SPLIT])]:
        print(f'   {lab}: registered n {len(q)} {q.ride.mean():+.3f} ({int((q.ride > 0).sum())} / {int((q.ride < 0).sum())} / {int((q.ride == 0).sum())}), {usd(q):+.2f} USD a trade as traded | tight n {len(qt)} {qt.ride.mean():+.3f} ({int((qt.ride > 0).sum())} / {int((qt.ride < 0).sum())}), {usd(qt):+.2f} USD')
    print('   by quarter (registered | tight): ' + ', '.join(f"{k} n {len(q)} {q.ride.mean():+.2f} | {t[t.trade_date.dt.to_period('Q') == k].ride.mean():+.2f}" for k, q in r.groupby(r.trade_date.dt.to_period('Q'))))
    d = (t.p - 0.5).abs(); print(f'   tight: outer tenth {t[d >= 0.4].ride.mean():+.3f} (n {int((d >= 0.4).sum())}), next tenth {t[d < 0.4].ride.mean():+.3f} (n {int((d < 0.4).sum())}); long {t[t.s == 1].ride.mean():+.3f} / short {t[t.s == -1].ride.mean():+.3f}')
    M = r.merge(t[['trade_date', 'ride']].rename(columns={'ride': 'ride_t'}), on='trade_date'); print('   registered outcome (rows) against tight outcome (columns):'); print(pd.crosstab(M.ride, M.ride_t).to_string())
    print(f'   net points a trade before costs, as a share of ADR20: registered {(r.gross / r.adr).mean():+.4f}, tight {(t.gross / t.adr).mean():+.4f}')
    # B. the same 164-event stretch inside 2011-2025
    B = V.frame('NQ', 'calib'); E = V.table(B, S.SPEC['clock'], S.SPEC['reading']); cr = V.rides(B, E, S.SPEC['delay'], S.SPEC['k'], S.SPEC['horizon']); ct = V.rides(B, E, S.SPEC['delay'], S.K_TIGHT, S.SPEC['horizon']); del B
    vr = pd.read_parquet(os.path.join(V.OUT, 'vault_NQ_IN_BEFORE.parquet')); vt = pd.read_parquet(os.path.join(TV, 'vault_NQ_tight.parquet'))
    hr = pd.concat([vr[vr.fifth], cr[cr.fifth]]).sort_values('trade_date'); ht = pd.concat([vt[vt.fifth], ct[ct.fifth]]).sort_values('trade_date'); n = len(r); res = {}
    for lab, h, val, held in (('registered', hr, float(r.ride.mean()), r), ('tight', ht, float(t.ride.mean()), t)):
        sh, lo, k = roll_share(h.ride, n, val); a = held[held.trade_date > S.SPLIT]; sh2, lo2, _ = roll_share(h.ride, len(a), float(a.ride.mean()))
        w = np.r_[0.0, np.cumsum(h.ride.to_numpy(float))]; m = (w[n:] - w[:-n]) / n; i = int(np.argmin(m)); res[lab] = dict(history_n=int(len(h)), history=float(h.ride.mean()), held=val, share_windows_at_or_below=sh, lowest=lo)
        print(f'B. {lab}: 2011-2025 history {h.ride.mean():+.4f} on {len(h)} events. Of {k} stretches of {n} events in a row, {sh:.3f} scored at or below the held-back {val:+.3f}; the lowest was {lo:+.3f} '
              f'({h.trade_date.iloc[i].date()} to {h.trade_date.iloc[i + n - 1].date()}). Stretches of {len(a)} events at or below the last months\' {a.ride.mean():+.3f}: {sh2:.3f} (lowest {lo2:+.3f})')
    json.dump(res, open(os.path.join(S.OUT, 'audit.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
