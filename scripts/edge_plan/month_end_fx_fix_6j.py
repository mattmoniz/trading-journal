#!/usr/bin/env python3
"""Row 617 (docs/MONTH_END_FX_FIX_6J_PREREG_20261216.md): row 498's month-end currency fix, UNCHANGED, on the YEN future (6J), a market it was never read on.
Mechanism (Melvin & Prins 2015): funds outside the US that hedge the dollar value of their US stocks resize the hedge at the 16:00 London fix on the month's last business day:
after an up month they sell dollars (yen up, 6J up), after a down month they buy dollars (6J down). Japanese life insurers / pensions are among the largest hedged holders.
Reuses month_end_fx_fix.py (mtd_signal, last_weekdays, table, measure) and screen_lib (frame, sessions, at_clock); hr-022. 6J full contract: tick 0.0000005 = $6.25,
cost = one tick a side + $4.80 fee = 2.768 ticks = $17.30 (row 558 / stage_m_6j full_cost). Stages: selftest | power (no signed outcome) | run (ONE EXPLORE look, 2 counted tests)."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import month_end_fx_fix as MF  # noqa: E402
import screen_lib as L  # noqa: E402
import panel as P  # noqa: E402

ROOT = MF.ROOT; FAMILY = CLAIM = 'month_end_fx_fix_6j_20261216'; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'month_end_fx_fix_6j')
LO, HI = '2016-09-16', '2025-05-16'; TICK_6J = 5e-7; L.TICK['6J'] = TICK_6J
assert abs(MF.COST - 2.768) < 1e-9 and MF.USD_TICK == 6.25   # the same full-contract cost in ticks and tick value as the euro (both $6.25 a tick, $4.80 fee)


def load_6j():
    """screen_lib.load's body for 6J (6J has no manifest vault date; bars from 2016-09-16 as stage_m_6j): trade dates LO..HI, thin-front dates dropped, prices in ticks."""
    a, b = pd.Timestamp(LO), pd.Timestamp(HI); assert b <= pd.Timestamp('2025-05-16')
    d = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_6J.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'],
                        filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert len(d) and td.min() >= a and td.max() <= b
    cal = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'roll_6J.parquet'), columns=['trade_date', 'thin_front'])
    thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date)); B = L.frame(d, '6J')
    return B[~B.trade_date.isin(thin)].reset_index(drop=True)


def build():
    B = load_6j(); T = L.sessions(B); es = P.load('ES', 'daily'); es = es[es.index <= pd.Timestamp(HI)]
    return MF.table(B, T, MF.mtd_signal(es))


def selftest():
    ok = []
    def chk(name, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + name)
    d = pd.DataFrame({'contract': ['JYH7'] * 2, 'open': [0.0088005, 0.0088], 'high': [0.008801, 0.008801], 'low': [0.008799, 0.0087995], 'close': [0.0088, 0.0088005], 'trade_date': ['2017-01-03'] * 2},
                     index=pd.DatetimeIndex(['2017-01-03 12:00', '2017-01-03 12:01'], tz='UTC'))
    B = L.frame(d, '6J'); chk('6J prices become integer ticks of 0.0000005 (0.0088005 -> 17601)', B.open.iloc[0] == 17601 and B.close.iloc[1] == 17601)
    chk('cost 2.768 ticks = $17.30 on one full 6J', abs(MF.COST * MF.USD_TICK - 17.30) < 1e-9)
    sample = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_6J.parquet'), columns=['close'], filters=[('trade_date', '>=', pd.Timestamp('2018-01-02')), ('trade_date', '<=', pd.Timestamp('2018-01-31'))])
    q = sample.close.to_numpy(float) / TICK_6J; share = float((np.abs(q - np.rint(q)) < 0.02).mean()); chk(f'6J closes on the 0.0000005 grid ({share:.3f} of Jan 2018 bars)', share > 0.95)
    print(f'selftest {sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


def power():
    os.makedirs(OUT, exist_ok=True); F = build(); M, D, O, last = MF.pick(F); a, b = (M.p16 - M.p11) / M.adr, (M.p18 - M.p16) / M.adr
    res = dict(months_in_window=int(len(last)), months_used=int(len(M)), up_months=int((M.side > 0).sum()), down_months=int((M.side < 0).sum()), ordinary_days=int(len(O)),
               adr_ticks_median=float(M.adr.median()), cost_share=float((MF.COST / M.adr).median()), abs_move_11_16_median_ticks=float((M.p16 - M.p11).abs().median()),
               abs_move_16_18_median_ticks=float((M.p18 - M.p16).abs().median()), finds_80pct_pre=float(2.49 * a.std() / np.sqrt(len(M))), finds_80pct_post=float(2.49 * b.std() / np.sqrt(len(M))),
               finds_pre_usd=float(2.49 * a.std() / np.sqrt(len(M)) * M.adr.median() * MF.USD_TICK))
    json.dump(res, open(os.path.join(OUT, 'power.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{LO}..{HI} 6J 1-minute bars + ES daily closes; nothing later', kind='EXPLORE', tests=2,
                        script='scripts/edge_plan/month_end_fx_fix_6j.py', prereg='docs/MONTH_END_FX_FIX_6J_PREREG_20261216.md', claimSlug=CLAIM,
                        label="Row 617: row 498's month-end fix rule unchanged on the yen (6J): with the ES month sign 11:00-16:00 London, against it 16:00-18:00; 2 counted tests"))],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    res, M = MF.measure(build()); res['look'] = look; M.to_parquet(os.path.join(OUT, 'months.parquet')); json.dump(res, open(rp, 'w'), indent=1, default=str)
    for k in ('P1', 'P2'):
        v = res[k]; print(f"{k}: n {v['n']} ticks {v['ticks']:+.2f} gross {v['gross']:+.4f} (t {v['gross_t']:.2f}) net {v['net']:+.4f} $ after {v['usd_after']:+.2f} p {v['p_one']:.3f} holm {v['holm_p']:.3f} halves {v['halves_gross']} win {v['win']:.2f} -> {v['verdict']}")
    bs = res['beside']; print('beside:', json.dumps({k: (round(v['gross'], 4), v['n']) if isinstance(v, dict) and 'gross' in v else v for k, v in bs.items()}, default=str))


if __name__ == '__main__':
    {'selftest': selftest, 'power': power, 'run': run}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
