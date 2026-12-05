"""One MES instead of one MNQ as a sizing lever for the opening rule (register row 303; plan in
docs/OPENING_HALF_HOUR_VAULT_PREREG_20261204.md section 12, written before the run). DESCRIPTIVE: the registered rule's ES outcomes already
read (saved look-865 file for 2011-2016; 2016-2025 recomputed by the frozen function), registered barrier, nothing re-selected.
One MES = 5 USD a point, cost 0.7 point a round trip (one tick each side + Lucid's 0.50 USD a side; scripts/quant/contract_specs.json).
Pass odds on the 50K plan by the two methods of section 10, at ES's own ADR20 for 2026-12-07 and its median since 2026-07-29 (highs and
lows only, through the frozen paper-log loader: never the held-back year). One MNQ beside it at NQ's range on the same dates.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_prop_mes.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_prop as P  # noqa: E402
import opening_half_hour_prop_audit as AU  # noqa: E402
import opening_half_hour_forward as F  # noqa: E402   only its frozen loader, for the recent ranges

V, SPEC, K = P.V, P.SPEC, P.SPEC['k']
SPECS = json.load(open(os.path.join(P.ROOT, 'scripts', 'quant', 'contract_specs.json')))


def spec(root):
    """The micro contract of a root from the project's contract file: USD a point, and the round-trip cost in points (one tick each side + Lucid's fee each side)."""
    r = SPECS['roots'][root]; m, f = r['micro'], r['prop_lucid']; assert f['tradeable'] and f['symbol'] == m['symbol']
    return dict(root=root, usd=float(m['usd_per_point']), cost=2 * float(m['tick']) + 2 * float(f['fee_per_side_usd']) / float(m['usd_per_point']))


INST = {'MNQ': spec('NQ'), 'MES': spec('ES')}
LIMIT, TARGET = 2000.0, 3000.0


def sequences(root):
    """The registered rule's sessions with rides for one root: 2011-2016 from the saved look-865 file, 2016-2025 by the frozen function."""
    va = pd.read_parquet(os.path.join(P.OUT, f'vault_{root}_IN_BEFORE.parquet')); cp = os.path.join(P.OUT, f'calib_{root}_IN_BEFORE.parquet')
    if not os.path.exists(cp):
        V.rule_events(V.frame(root, 'calib'), SPEC).to_parquet(cp)
    return {'2011-2016': va.sort_values('trade_date'), '2016-2025': pd.read_parquet(cp).sort_values('trade_date')}


def ranges(root):
    """(the rule's ADR20 for 2026-12-07, its median since 2026-07-29) from highs and lows."""
    B = F.load_window(root, F.HIST_FROM, '2026-12-04'); d = B.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); r = d.h - d.l
    return float(r.tail(20).mean()), float(V.Q.adr20(B).dropna().median())


def main():
    assert INST['MNQ']['usd'] == 2.0 and abs(INST['MNQ']['cost'] - P.COST) < 1e-12 and INST['MES']['usd'] == 5.0 and abs(INST['MES']['cost'] - 0.7) < 1e-12, INST   # hr-005: the constants come from the contract file
    mk = os.path.join(P.OUT, 'look_prop_mes.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='ES + NQ: 2011-02..2016-09 (saved look-865 outcomes) + 2016-09..2025-05 (explore history already read): the registered 09:59 rule only; recent ranges 2026-07-01..2026-12-04 (highs and lows)', kind='EXPLORE', tests=4,
                  label='Row 303: one MES instead of one MNQ: pass odds on the 50K plan from the ES outcomes of the registered rule (registered barrier), at ES own ADR20 for 2026-12-07 and its recent median, two bands, two methods, beside one MNQ',
                  script='scripts/edge_plan/opening_half_hour_prop_mes.py', prereg=V.PREREG, claimSlug='opening_half_hour_mes_sizing_20261205', ref='opening_half_hour_20261204_prop_mes1', notes={'descriptive': True, 'instruments': INST})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=P.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True); P.LIMIT, P.TARGET = LIMIT, TARGET; res = {}
    for name, ins in INST.items():
        S = sequences(ins['root']); S['2011-2025 joined'] = pd.concat(list(S.values())).drop_duplicates('trade_date').sort_values('trade_date'); now, med = ranges(ins['root'])
        print(f"===== one {name} ({ins['usd']:.0f} USD a point, cost {ins['cost']:.2f} point a round trip): {ins['root']} ADR20 for 2026-12-07 = {now:.1f} points, median since 2026-07-29 = {med:.1f}", flush=True)
        for per, X in S.items():
            Z = X[X.fifth]; p, ci, _ = V.p_one(Z.ride, Z.trade_date)
            print(f"   {per}: events {len(Z)}, targets minus stops {Z.ride.mean():+.4f} [90% {ci[0]:+.4f}, {ci[1]:+.4f}] one-sided p {p:.4f}, target / stop / neither [{int((Z.ride > 0).sum())}, {int((Z.ride < 0).sum())}, {int((Z.ride == 0).sum())}]; "
                  f"most one-sided tenth: n {int(((X.p - 0.5).abs() >= 0.4).sum())}, {X[(X.p - 0.5).abs() >= 0.4].ride.mean():+.4f}", flush=True)
        for per in ('2011-2025 joined', '2011-2016', '2016-2025'):
            X = S[per]; yrs = (X.trade_date.max() - X.trade_date.min()).days / 365.25
            for band, Z in (('every one-sided opening', X[X.fifth]), ('only the most one-sided tenth', X[(X.p - 0.5).abs() >= 0.4])):
                for al, adr in (('for 2026-12-07', now), ('recent median', med)):
                    if per != '2011-2025 joined' and al != 'for 2026-12-07':
                        continue
                    stop = ins['usd'] * (K * adr + ins['cost']); pnl = ins['usd'] * (Z.gross.to_numpy(float) / Z.adr.to_numpy(float) * adr - ins['cost']); rng = np.random.default_rng(P.SEED); rng2 = np.random.default_rng(303_555)
                    row = dict(n=int(len(Z)), ride=float(Z.ride.mean()), adr=adr, stop_usd=stop, usd_mean=float(pnl.mean()), edge_per_stop=float(pnl.mean() / stop))
                    for strict in (False, True):
                        row['strict' if strict else 'closed'] = dict(block=P.bootstrap(pnl, stop, strict, rng)['passed'], block_no_edge=P.bootstrap(pnl, stop, strict, rng, flip=True, cost=ins['usd'] * ins['cost'])['passed'], single=AU.odds(pnl, LIMIT, TARGET, stop, strict, rng2))
                    tt = P.bootstrap(pnl, stop, False, np.random.default_rng(P.SEED))['median_trades_to_pass']; row['median_trades_to_pass'] = tt; res[f'{name} | {per} | {band} | {al}'] = row; c, s = row['closed'], row['strict']
                    print(f"   {per} | {band} | ADR20 {al} ({adr:.0f}): stop {stop:.0f} USD = {LIMIT / stop:.1f} stops inside the limit, {row['usd_mean']:+.2f} USD a trade = {row['edge_per_stop']:+.3f} of a stop | pass: blocks {c['block']:.3f} (strict {s['block']:.3f}), single draws {c['single']:.3f} (strict {s['single']:.3f}) | "
                          f"no edge {c['block_no_edge']:.3f} (strict {s['block_no_edge']:.3f}) | median trades to pass {tt:.0f} = {tt / (len(Z) / yrs) * 12:.1f} months", flush=True)
    json.dump(res, open(os.path.join(P.OUT, 'prop_pass_odds_mes.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
