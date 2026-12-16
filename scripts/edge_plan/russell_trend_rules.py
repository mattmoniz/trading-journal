#!/usr/bin/env python3
"""Row 517 (docs/RUSSELL_TREND_RULES_PREREG_20261214.md): the noise-band trend rule (row 500) and the ATR-band breakout (row 503), unchanged, on one M2K.
A wrapper only (hr-022): bars, features, trades, session dollars, costs and statistics come from noise_band_momentum.py and authors_other_rules.py.
Explore years 2017-06-08..2025-05-16 (screen_lib.load refuses anything later). Stages: counts (no signed outcome) | selftest | run."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_momentum as NB  # noqa: E402
import authors_other_rules as AO  # noqa: E402
import validate as QV  # noqa: E402

ROOT = NB.ROOT; R = 'RTY'; FAMILY = CLAIM = 'russell_trend_rules_20261214'
PREREG = 'docs/RUSSELL_TREND_RULES_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/russell_trend_rules.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'russell_trend_rules')
LO = '2017-06-08'
NB.LO[R] = LO          # the imported modules' only changes: the Russell's first explore day (its panel vault date) ...
NB.L.TICK.setdefault(R, 0.1)   # ... and its tick size for screen_lib's frame (RTY and M2K tick 0.10; contract_specs.json micro tick)


def books():
    """(g, F, days, {'NOISE_BAND': T1 trades, 'BAND': T2 trades}) on the Russell, each through the frozen scripts' own functions."""
    g = NB.load(R); F = NB.features(g); idx = np.flatnonzero(F['ok']); days = g['days'][idx]
    return g, F, days, {'NOISE_BAND': NB.trades(g, F), 'BAND': AO.atr_band(g, F, idx)}


def counts():
    """No signed outcome: sessions, first/last, trades, trades a day, share of sessions with a trade, long share, median hold, cost, spread of a session's result."""
    os.makedirs(OUT, exist_ok=True); g, F, days, B = books(); sp = NB.spec(R); res = dict(spec=sp, sessions=int(len(days)), first=str(days.min().date()), last=str(days.max().date()))
    for name, T in B.items():
        net = AO.session(T, days, sp)
        res[name] = dict(trades=int(len(T)), trades_per_day=round(len(T) / len(days), 2), days_with_trade=round(float(T.day.nunique() / len(days)), 3), long_share=round(float((T.side > 0).mean()), 3),
                         median_hold_min=float((T.exit_min - T.entry_min).median()), sd_day_usd=round(float(net.std()), 1), finds_80pct_usd_day=round(float(2.49 * net.std() / np.sqrt(len(days))), 2))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def overlap(net, nq_file):
    """Session-dollar correlation with an NQ seat on common days, and the share of Russell-positive sessions on days that NQ seat lost (counted 0)."""
    p = os.path.join(ROOT, 'scratch', 'edge_plan', nq_file)
    if not os.path.exists(p): return None
    nq = pd.read_parquet(p).net; nq.index = pd.DatetimeIndex(nq.index); c = net.index.intersection(nq.index); a, b = net[c], nq[c]; lost = b < 0
    return dict(common_days=int(len(c)), corr=round(float(a.corr(b)), 3), rty_positive_when_nq_lost=round(float((a[lost] > 0).mean()), 3) if lost.any() else None,
                rty_mean_when_nq_lost=round(float(a[lost].mean()), 2) if lost.any() else None)


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    assert NB.HI == '2025-05-16' and NB.HALF == '2021-01-01' and LO == '2017-06-08', 'window constants changed: nothing logged, nothing read'
    sp = NB.spec(R); assert sp['usd'] == 5 and abs(sp['cost'] - 2.00) < 1e-9, f'M2K spec changed: {sp}'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2017-06-08..2025-05-16 RTY 1-minute bars; nothing later', kind='EXPLORE', tests=2, script=SCRIPT, prereg=PREREG,
                            claimSlug=CLAIM, ref='russell trend rules 20261214', label='Row 517: the noise-band trend rule and the ATR-band breakout, unchanged, on 1 M2K: mean net dollars a session, 2 counted one-sided tests, Holm 0.10'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged: nothing read'; open(mk, 'w').write(str(lid))
    g, F, days, B = books(); A = pd.Series(NB.adr20(g, F), index=g['days']).reindex(days); res = dict(look=int(open(mk).read().strip()), spec=sp)
    for name, T in B.items():
        net = AO.session(T, days, sp); r = NB.stats(net.to_numpy(), days); gp = (T.pts.groupby(T.day).sum().reindex(days).fillna(0.0) / A).dropna(); w, l = T.pts[T.pts > 0], T.pts[T.pts <= 0]
        r.update(rule=name, trades=int(len(T)), trades_per_day=float(len(T) / len(days)), hit=float((T.pts > 0).mean()), avg_win_pts=float(w.mean()), avg_loss_pts=float(l.mean()), mean_pts_trade=float(T.pts.mean()),
                 net_usd_trade=float(T.pts.mean() * sp['usd'] - sp['cost']), mean_adr_day=float(gp.mean()), adr_t=QV.hac_mean_test(gp.to_numpy())['t'],
                 ladder_mean_day={f'{c:g}': float(AO.session(T, days, sp, c).mean()) for c in [0.0] + sp['ladder']},
                 long=dict(n=int((T.side > 0).sum()), pts=float(T.pts[T.side > 0].mean())), short=dict(n=int((T.side < 0).sum()), pts=float(T.pts[T.side < 0].mean())),
                 by_exit={k: [int(v.size), round(float(v.mean()), 2)] for k, v in T.groupby('why').pts},
                 vs_nq_noise_band=overlap(net, 'noise_band_momentum/daily_NQ.parquet'), vs_nq_atr_band=overlap(net, 'authors_other_rules/daily_NQ_BAND.parquet'))
        res[name] = r; T.to_parquet(os.path.join(OUT, f'trades_{name}.parquet')); net.rename('net').to_frame().to_parquet(os.path.join(OUT, f'daily_{name}.parquet'))
    json.dump(res, open(rp, 'w'), indent=1, default=str)   # saved before judging
    hp = QV.holm([res[k]['p_one'] for k in ('NOISE_BAND', 'BAND')])
    for k, p in zip(('NOISE_BAND', 'BAND'), hp):
        r = res[k]; r['holm_p'] = float(p); both = all(h > 0 for h in r['halves'])
        r['verdict'] = 'PASS' if (p <= 0.10 and r['mean'] > 0 and both) else 'LEAN' if (r['p_one'] <= 0.10 and r['mean'] > 0 and both) else 'NOT SHOWN'
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for k in ('NOISE_BAND', 'BAND'):
        r = res[k]
        print(f"RTY {k}: {r['verdict']} | ${r['mean']:+.2f} a session (t {r['t']:+.2f}, p {r['p_one']:.4f}, Holm {r['holm_p']:.4f}) halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | trades {r['trades']} | "
              f"Sharpe {r['sharpe_annual']:.2f} | fall ${r['max_drawdown']:.0f} | vs NQ noise band {r['vs_nq_noise_band']} | vs NQ band {r['vs_nq_atr_band']}")


def selftest():
    """The wrapper adds no rule logic; check what it adds: the window, the spec, the overlap arithmetic, and that the module change is only LO['RTY']."""
    ok = []
    def chk(name, cond): ok.append(bool(cond)); print(('PASS ' if cond else 'FAIL ') + name)
    sp = NB.spec(R); chk(f'M2K spec: 5 dollars a point, cost 2.00 a round trip ({sp})', sp['usd'] == 5 and abs(sp['cost'] - 2.00) < 1e-9)
    chk('screen_lib tick for RTY = contract_specs micro tick 0.10', NB.L.TICK[R] == NB.SPEC[R]['micro']['tick'] == 0.1)
    chk('only NB.LO gained RTY; NQ / ES untouched', NB.LO.get('NQ') == '2016-09-09' and NB.LO.get('ES') == '2016-09-09' and NB.LO.get(R) == LO)
    chk('the loader refuses a day after 2025-05-16', _refuses(lambda: NB.L.load(R, LO, '2025-05-19')))
    idx = pd.DatetimeIndex(['2020-01-02', '2020-01-03', '2020-01-06', '2020-01-07']); a = pd.Series([10.0, -5.0, 3.0, -1.0], index=idx)
    os.makedirs(OUT, exist_ok=True); tmp = os.path.join(OUT, '_selftest_nq.parquet'); pd.DataFrame({'net': [-2.0, 4.0, -1.0, 6.0]}, index=idx).to_parquet(tmp)
    o = overlap(a, os.path.relpath(tmp, os.path.join(ROOT, 'scratch', 'edge_plan'))); os.remove(tmp)
    chk(f'overlap: NQ lost on 01-02 and 01-06 where RTY made +10 and +3 -> positive share 1.0, mean 6.5 ({o})', o['common_days'] == 4 and o['rty_positive_when_nq_lost'] == 1.0 and o['rty_mean_when_nq_lost'] == 6.5)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


def _refuses(fn):
    try: fn(); return False
    except AssertionError: return True


if __name__ == '__main__':
    {'counts': counts, 'selftest': selftest, 'run': run}[sys.argv[1]]()
