"""The opening half hour entered at 09:59 under the user's stated evaluation rules (PROP bucket; descriptive sizing, register row 296 follow-up).
Rules as the user stated them (memory reference_prop_account_rules_20261102; prospective planning, no such account exists yet):
  loss limit 2,000 USD trailing the best END-OF-DAY balance (it starts 2,000 below the start; any dip below it ends the evaluation),
  pass at +3,000 USD, no daily loss limit, no deadline, one-time fee.
Trades: the registered rule's own outcomes, nothing re-selected: 2011-2016 from the saved look-865 file (out of sample for the rule) and
2016-2025 recomputed by the frozen function (the history the rule was found on). Every trade is put at today's size
(points / ADR20 x today's ADR20 x 2 USD per MNQ, less the research cost of 1 point). Bands: the registered event (top / bottom fifth) and
the pre-named outer tenth. NOT a test of a new rule: a re-expression of the same outcomes as pass odds. Logs a look first (hr-023).
  chronological  an evaluation started at every event of the history, run forward on what really came next (starts overlap).
  bootstrap      20,000 paths of 20-trade blocks drawn from the same history (streaks kept), each run until it passes or fails.
  no edge        the same paths with every trade's direction flipped by a coin (costs still paid).
Intraday dips are not in the saved outcomes, so two bounds are given: 'closed' (only closed trades can end it) and 'strict' (entering a
trade with less room than one stop counts as the end).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_prop.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import opening_half_hour_vault as V  # noqa: E402

SPEC, ADR, COST = V.RULES['IN_BEFORE'], V.ADR_TODAY, V.Q.COST
LIMIT, TARGET, BLOCK, PATHS, CAP, SEED = 2000.0, 3000.0, 20, 20_000, 3000, 296_501
OUT = V.OUT


def sequences():
    """Per period: the registered rule's sessions with rides, in date order."""
    va = pd.read_parquet(os.path.join(OUT, 'vault_NQ_IN_BEFORE.parquet'))
    cp = os.path.join(OUT, 'calib_NQ_IN_BEFORE.parquet')
    if not os.path.exists(cp):
        V.rule_events(V.frame('NQ', 'calib'), SPEC).to_parquet(cp)
    return {'2011-2016 (never used to find the rule)': va.sort_values('trade_date'), '2016-2025 (the rule was found here)': pd.read_parquet(cp).sort_values('trade_date')}


def usd(Z, contracts=1):
    return (2.0 * (Z.gross.to_numpy(float) / Z.adr.to_numpy(float) * ADR - COST) * contracts)


def run_path(pnl, stop, strict):
    """One evaluation on a P&L sequence (one trade a day at most, so trade ends = day ends). Returns (+1 pass / -1 fail / 0 undecided, trades used)."""
    bal, best = 0.0, 0.0
    for i, x in enumerate(pnl):
        if strict and bal - (best - LIMIT) < stop:
            return -1, i
        bal += x
        if bal <= best - LIMIT:
            return -1, i + 1
        if bal >= TARGET:
            return 1, i + 1
        best = max(best, bal)
    return 0, len(pnl)


def chronological(pnl, stop, strict):
    r = [run_path(pnl[i:], stop, strict) for i in range(len(pnl))]
    o = np.array([a for a, _ in r]); n = np.array([b for _, b in r]); dec = o != 0
    return dict(starts=int(len(o)), decided=int(dec.sum()), passed=float((o == 1).sum() / max(dec.sum(), 1)), undecided=float((o == 0).mean()),
                median_trades_to_pass=float(np.median(n[o == 1])) if (o == 1).any() else float('nan'))


def bootstrap(pnl, stop, strict, rng, flip=False, cost=2.0 * COST):
    nb = CAP // BLOCK; out = np.zeros(PATHS); used = np.zeros(PATHS); L = len(pnl)
    for k in range(PATHS):
        st = rng.integers(0, L - BLOCK + 1, nb); x = np.concatenate([pnl[s:s + BLOCK] for s in st])
        if flip:
            g = x + cost; x = g * rng.choice([-1.0, 1.0], len(g)) - cost                      # coin-flip direction, costs still paid (cost = USD per trade at this size)
        out[k], used[k] = run_path(x, stop, strict)
    return dict(passed=float((out == 1).mean()), failed=float((out == -1).mean()), undecided=float((out == 0).mean()), median_trades_to_pass=float(np.median(used[out == 1])) if (out == 1).any() else float('nan'))


def main():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_prop.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='2011-02..2016-09 (saved look-865 outcomes) + 2016-09..2025-05 NQ 1-min bars (explore history already read): the registered 09:59 rule only',
                  kind='EXPLORE', tests=4, label='Row 296 follow-up: pass odds of the registered opening rule under the stated evaluation rules (2,000 trailing / 3,000 target), two bands x two periods, descriptive sizing',
                  script='scripts/edge_plan/opening_half_hour_prop.py', prereg=V.PREREG, claimSlug=V.CLAIM, ref='opening_half_hour_20261204_prop1', notes={'descriptive': True, 'no_rule_selection': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    S = sequences(); S['2011-2025 joined'] = pd.concat(list(S.values())).drop_duplicates('trade_date').sort_values('trade_date'); res = {}
    stop1 = 2.0 * (SPEC['k'] * ADR + COST)
    print(f"today's ADR20 {ADR} points: one stop on 1 MNQ = {stop1:.0f} USD; limit {LIMIT:.0f} trailing the best end-of-day balance, pass at +{TARGET:.0f}")
    for per, X in S.items():
        yrs = (X.trade_date.max() - X.trade_date.min()).days / 365.25
        for band, Z in (('every one-sided opening (the registered fifth)', X[X.fifth]), ('only the most one-sided tenth', X[(X.p - 0.5).abs() >= 0.4])):
            for c in (1, 2):
                pnl = usd(Z, c); rng = np.random.default_rng(SEED)
                row = dict(trades=int(len(pnl)), per_year=float(len(pnl) / yrs), usd_mean=float(pnl.mean()), usd_sd=float(pnl.std()))
                for strict in (False, True):
                    key = 'strict' if strict else 'closed'
                    row[key] = dict(chron=chronological(pnl, stop1 * c, strict), boot=bootstrap(pnl, stop1 * c, strict, rng), no_edge=bootstrap(pnl, stop1 * c, strict, rng, flip=True, cost=2.0 * COST * c))
                res[f'{per} | {band} | {c} MNQ'] = row; b, s = row['closed'], row['strict']
                print(f"{per} | {band} | {c} MNQ: trades {row['trades']} ({row['per_year']:.0f} a year), {row['usd_mean']:+.1f} USD a trade (sd {row['usd_sd']:.0f}) | "
                      f"bootstrap pass {b['boot']['passed']:.3f} (strict {s['boot']['passed']:.3f}), no edge {b['no_edge']['passed']:.3f} (strict {s['no_edge']['passed']:.3f}), "
                      f"median trades to pass {b['boot']['median_trades_to_pass']:.0f} = {b['boot']['median_trades_to_pass'] / row['per_year'] * 12:.0f} months | "
                      f"chronological: {b['chron']['decided']} of {b['chron']['starts']} starts decided, passed {b['chron']['passed']:.3f} (strict {s['chron']['passed']:.3f})", flush=True)
    json.dump({'limit': LIMIT, 'target': TARGET, 'adr_today': ADR, 'stop_usd_1mnq': stop1, 'block': BLOCK, 'paths': PATHS, 'results': res}, open(os.path.join(OUT, 'prop_pass_odds.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
