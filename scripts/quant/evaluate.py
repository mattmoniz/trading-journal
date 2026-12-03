"""Quant toolkit step 3: the two bucket evaluators (docs/QUANT_TOOLKIT_DESIGN_20261203.md sections 13, 14, 17; register row 261).
Scoring tools only: they turn a position series into dollars and dollars into a verdict. They read no outcome on their own; a test script
feeds them a frozen rule's positions AFTER logging its look (hr-023).

PROP (Lucid evaluation; intraday only, flat by 16:59; account rules as the user stated them 2026-11-02, memory reference_prop_account_rules):
  floor = min(+$1,000, best end-of-day balance - $2,000), fixed during the day; BUST when the balance INCLUDING open P&L touches the floor at
  any time; PASS when the end-of-day (flat) balance reaches +$3,000. No deadline, so the score is P(pass) (and expected attempts 1 / P(pass)).
  Markets: Lucid-approved micros only (MNQ / MES / M2K; contract_specs.json prop_lucid), Lucid fees ($0.50 per side).
  prop_days_from_hourly(): hourly panel + hourly positions -> per day (net $, worst open-equity dip $), using each hour's high / low.
  prop_race(): stationary block bootstrap of days (validate._stationary_idx) -> P(pass) / P(bust) / P(unresolved); `sequential=True`
  replays the history in its real order (one path).
PERSONAL (own capital, multi-day holds; $4,000 to start, max loss $1,000 = PROVISIONAL defaults, user 2026-12-03):
  pnl_from_positions(): daily (or hourly) panel + positions -> $ per row: same-contract `pts` x $/pt, fees + slippage on every change, one
  extra round trip per roll held through, rows without a price counted.
  personal_eval(): return, max drawdown, the day the loss limit is hit, Sharpe + deflated Sharpe (validate.py), and a bootstrap table of
  P(loss limit hit within 1 year) and median 1-year return for each capital x size.
Slippage is a stated assumption per call (`slip_ticks` per side, micro ticks); the prereg freezes it.
Usage: imported. Synthetic checks: scripts/quant/test_evaluate.py."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import validate as V  # noqa: E402

_SPEC = json.load(open(os.path.join(HERE, 'contract_specs.json')))
SPECS, LUCID = _SPEC['roots'], _SPEC['prop_lucid']
PROP_FLOOR, PROP_TARGET, PROP_FLOOR_CAP = 2000.0, 3000.0, 1000.0      # account rules (user 2026-11-02), not tunable thresholds
PERSONAL_CAPITAL, PERSONAL_MAX_LOSS = 4000.0, 1000.0                  # user 2026-12-03 ($4k) + PROVISIONAL loss limit (Claude default)
TRADING_DAYS = 252


def instrument(root, bucket):
    """($ per point, tick, round-trip fee $) of the contract actually traded for `root` in `bucket` ('PROP' / 'PERSONAL').
    PROP: Lucid-approved only (raises otherwise), Lucid per-side fee x 2. PERSONAL: the micro, its PROVISIONAL round-trip fee."""
    s = SPECS[root]
    if bucket == 'PROP':
        p = s.get('prop_lucid', {})
        if not p.get('tradeable'):
            raise ValueError(f'{root}: not approved at Lucid (contract_specs.json prop_lucid)')
        leg = s['micro'] if p['symbol'] == s['micro']['symbol'] else s['full']
        return float(leg['usd_per_point']), float(leg['tick']), 2.0 * float(p['fee_per_side_usd'])
    if bucket == 'PERSONAL':
        m = s['micro']
        return float(m['usd_per_point']), float(m['tick']), float(m['commission_rt_usd'])
    raise ValueError(bucket)


def pnl_from_positions(panel, pos, root, bucket, slip_ticks=1.0):
    """panel: daily or hourly panel rows (sorted, index = row key) with `pts` and `roll`; pos: contracts held FROM this row's mark TO the
    next row's mark (integer micros, sign = side), decided with information known at this row's avail_utc (the caller's duty; cv-118).
    Row t earns pos[t-1] x pts[t] x $/pt; costs: |pos[t] - pos[t-1]| x (fee / 2 + slip) at row t, and |pos[t-1]| x (fee + 2 slip) when row t
    is a roll held through. Returns a frame: gross, cost, net ($), and `unpriced` (held through a row whose pts is NaN: counted as 0)."""
    usd, tick, fee = instrument(root, bucket)
    pos = pd.Series(pos, index=panel.index).fillna(0.0).astype(float)
    if (pos != pos.round()).any():
        raise ValueError('positions must be whole contracts')
    prev = pos.shift(1).fillna(0.0)
    pts = panel['pts'].astype(float)
    side_cost = fee / 2.0 + slip_ticks * tick * usd
    gross = (prev * pts * usd).fillna(0.0)
    roll = panel['roll'].fillna(False).astype(bool) & (prev != 0)
    cost = (pos - prev).abs() * side_cost + np.where(roll, prev.abs() * 2.0 * side_cost, 0.0)
    out = pd.DataFrame({'gross': gross, 'cost': cost, 'net': gross - cost, 'pos': pos,
                        'unpriced': (prev != 0) & pts.isna()}, index=panel.index)
    return out


def prop_days_from_hourly(hourly, pos, root, slip_ticks=1.0):
    """PROP day trading on the hourly panel. pos[h] = contracts held during hour h (entered at the previous hour's close, or at hour h's OPEN
    for the first hour of a session; every position is closed at the session's last hour close: no hold through the 17:00 break).
    Returns per trade date: net $ (after Lucid fees + slippage) and dip $ = the lowest open equity reached during the day relative to the
    day's start (<= min(0, net)), using each held hour's low (long) / high (short) against the entry / previous close."""
    usd, tick, fee = instrument(root, 'PROP')
    side_cost = fee / 2.0 + slip_ticks * tick * usd
    h = hourly.assign(pos=pd.Series(pos, index=hourly.index).fillna(0.0).astype(float))
    if (h.pos != h.pos.round()).any():
        raise ValueError('positions must be whole contracts')
    rows = []
    for d, g in h.groupby('trade_date', sort=True):
        eq, low, prev_pos, prev_close = 0.0, 0.0, 0.0, None
        for o, hi, lo, c, p in zip(g.open.to_numpy(), g.high.to_numpy(), g.low.to_numpy(), g.close.to_numpy(), g.pos.to_numpy()):
            ref = o if prev_close is None else prev_close
            eq -= abs(p - prev_pos) * side_cost                      # trade at the hour's start (fees + slippage)
            if p != 0:
                worst = (lo - ref) if p > 0 else (hi - ref)
                low = min(low, eq + p * worst * usd)
                eq += p * (c - ref) * usd
            low = min(low, eq)
            prev_pos, prev_close = p, c
        eq -= abs(prev_pos) * side_cost                              # flat at the session's end
        low = min(low, eq)
        rows.append((d, eq, low))
    return pd.DataFrame(rows, columns=['trade_date', 'net', 'dip']).set_index('trade_date')


def prop_race(days, n_paths=20000, horizon=1500, mean_block=5.0, seed=261_003, sequential=False):
    """days: frame with `net` and `dip` per trading day (dip <= min(0, net)). Paths draw days by the stationary block bootstrap (or replay the
    history once, `sequential`). Each day: floor = min(cap, best EOD - 2,000) fixed for the day; bust if start + dip <= floor; else balance +=
    net; pass if the end-of-day balance >= 3,000. Returns P(pass), P(bust), P(unresolved), median days to finish, expected attempts."""
    net = days['net'].to_numpy(float); dip = np.minimum(days['dip'].to_numpy(float), np.minimum(0.0, net))
    if sequential:
        idx = np.arange(len(net))[None, :]
    else:
        idx = V._stationary_idx(len(net), mean_block, n_paths, np.random.default_rng(seed), length=horizon)
    P, H = idx.shape
    bal = np.zeros(P); best = np.zeros(P); state = np.zeros(P, int); fin = np.full(P, -1)
    for k in range(H):
        live = state == 0
        if not live.any():
            break
        i = idx[:, k]
        floor = np.minimum(PROP_FLOOR_CAP, best - PROP_FLOOR)
        bust = live & (bal + dip[i] <= floor)
        bal = np.where(live & ~bust, bal + net[i], bal)
        best = np.maximum(best, np.where(live & ~bust, bal, best))
        pas = live & ~bust & (bal >= PROP_TARGET)
        state[bust] = 2; state[pas] = 1; fin[bust | pas] = k + 1
    pp = float((state == 1).mean())
    return {'p_pass': pp, 'p_bust': float((state == 2).mean()), 'p_unresolved': float((state == 0).mean()),
            'median_days_to_finish': float(np.median(fin[fin > 0])) if (fin > 0).any() else None,
            'expected_attempts': (1.0 / pp) if pp > 0 else None, 'paths': P, 'horizon': H, 'mean_block': mean_block,
            'diffusion_benchmark': diffusion_pass(net)}


def diffusion_pass(net):
    """Textbook check (Brownian motion with drift between a floor 2,000 below and a target 3,000 above; same formula as row 243)."""
    mu, sd = float(np.mean(net)), float(np.std(net, ddof=1))
    if sd <= 0:
        return None
    m = PROP_FLOOR if abs(mu) < 1e-9 else sd * sd * (np.exp(2 * mu * PROP_FLOOR / (sd * sd)) - 1) / (2 * mu)
    return float(np.exp(-PROP_TARGET / m)) if m > 0 else 0.0


def drawdown(eq):
    peak = np.maximum.accumulate(np.concatenate(([0.0], eq)))[1:]
    return eq - peak


def personal_eval(net, capital=PERSONAL_CAPITAL, max_loss=PERSONAL_MAX_LOSS, n_trials=1, periods_per_year=TRADING_DAYS):
    """net: $ per period (daily by default) for the position series as sized. Realized path stats + Sharpe / deflated Sharpe (validate.py:
    n_trials = the family's trial count) + stationary-bootstrap p for mean > 0."""
    x = np.asarray(net, float)
    eq = np.cumsum(x)
    dd = drawdown(eq)
    hit = np.where(eq <= -max_loss)[0]
    sd = x.std(ddof=1)
    yrs = len(x) / periods_per_year
    return {'periods': len(x), 'years': round(yrs, 2), 'total_usd': float(eq[-1]), 'per_year_usd': float(eq[-1] / yrs) if yrs else None,
            'return_on_capital_per_year': float(eq[-1] / yrs / capital) if yrs else None,
            'max_drawdown_usd': float(dd.min()), 'max_drawdown_of_capital': float(dd.min() / capital),
            'loss_limit_hit_period': int(hit[0]) if len(hit) else None,
            'sharpe_annual': float(x.mean() / sd * np.sqrt(periods_per_year)) if sd > 0 else None,
            'deflated_sharpe': float(V.deflated_sharpe(x, n_trials)), 'boot_p_mean_gt_0': float(V.stationary_boot_p(x)),
            'capital': capital, 'max_loss': max_loss}


def personal_size_table(unit_net, capitals=(2000.0, 4000.0, 10000.0, 25000.0), sizes=(1, 2, 3, 5), loss_frac=PERSONAL_MAX_LOSS / PERSONAL_CAPITAL,
                        horizon=TRADING_DAYS, n_paths=5000, mean_block=5.0, seed=261_004):
    """unit_net: $ per day for ONE unit of the rule (1 micro per signal). For each capital x size: bootstrap P(equity falls to -loss_frac x
    capital within `horizon` days) and the median / 5th percentile 1-year result as a share of capital. Same paths for every cell."""
    x = np.asarray(unit_net, float)
    idx = V._stationary_idx(len(x), mean_block, n_paths, np.random.default_rng(seed), length=horizon)
    paths = np.cumsum(x[idx], axis=1)
    lows, ends = paths.min(axis=1), paths[:, -1]
    rows = []
    for c in capitals:
        for k in sizes:
            rows.append({'capital': c, 'size': k, 'p_loss_limit_1y': float((k * lows <= -loss_frac * c).mean()),
                         'median_1y_of_capital': float(np.median(k * ends) / c), 'p5_1y_of_capital': float(np.percentile(k * ends, 5) / c)})
    return pd.DataFrame(rows)
