"""Busy-down close short: confirmation of row 259's post-hoc lead (prereg docs/BUSY_DOWN_CLOSE_SHORT_PREREG_20261203.md; family
busy_down_close_short_20261203). Rule (row 259's code, reused, hr-022): on a BUSY day (09:30-15:29 activity in the top third of the prior
60 sessions) that is DOWN at 15:30 vs the prior 16:00 close, short 1 MNQ 15:30 -> 16:00 ET.
Stages, each opened ONCE and each logging its look BEFORE any return is computed (hr-023):
  --stage confirm : 2023-01-03..2025-05-16. Futility: mean x <= 0 -> STOP (the vault stays closed; PASS needs both windows > 0).
  --stage vault   : 2010-03-11..2016-09-08, needs --user-go "<the user's words>"; then the POOLED verdict.
The minute series is the full-history stitched one in scratch/quant/roll (weekend / holiday prints removed before the roll, J215), loaded
only up to the window's last date (parquet filter): the sealed year and later dates are never loaded.
  --selftest      : synthetic checks of the scoring (no real data, no look).
Output: scratch/edge_plan/busy_down_<stage>.json"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import intraday_momentum as IM  # noqa: E402
import evaluate as E  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'busy_down_close_short_20261203'
PREREG = 'docs/BUSY_DOWN_CLOSE_SHORT_PREREG_20261203.md'
STITCHED = os.path.join(ROOT, 'scratch', 'quant', 'roll')
OUTD = os.path.join(ROOT, 'scratch', 'edge_plan')
WINDOWS = {'confirm': ('2023-01-03', '2025-05-16'), 'vault': ('2010-03-11', '2016-09-08')}
SEALED = ('2025-05-17', '2026-06-14')
COST_PT = 1.0                 # Lucid MNQ $0.50 / side ($1 RT) + 1 tick each side ($1) = $2 = 1.0 point (contract_specs.json prop_lucid)
ADR_TODAY = None              # frozen at the freeze: median RTH ADR20 of 2026-06-15..2026-12-02 (post-sealed, J215 edit 4); set below
H_TODAY = None                # = COST_PT / ADR_TODAY
N_PLACEBO, SEED = 2000, 263_001
FULL_NQ_COST_PT = 0.725       # era dollars before MNQ (2019-05): NQ $20 / pt, ~$4.50 RT commission (0.225 pt) + 1 tick each side (0.5 pt)


def frozen_constants():
    p = os.path.join(HERE, 'busy_down_constants.json')
    c = json.load(open(p))
    return float(c['adr_today_pts']), float(c['cost_pt']) / float(c['adr_today_pts'])


def table(root, stage):
    a, b = (pd.Timestamp(x) for x in WINDOWS[stage])
    T = IM.day_table(root, stitched_dir=STITCHED, max_date=b, strict=True)
    assert T.index.max() <= b and not ((T.index >= pd.Timestamp(SEALED[0])) & (T.index <= pd.Timestamp(SEALED[1]))).any()
    T = T[(T.index >= a) & (T.index <= b) & T['rank'].notna() & T['adr20'].notna()].copy()
    T['g_short'] = (T['e_r'] - T['x_r']) / T['adr20']                 # gross of a SHORT, in ADR20 units
    T['g_short_stress'] = (T['e_s'] - T['x_s']) / T['adr20']
    T['bps_short'] = (T['e_r'] - T['x_r']) / T['e_r'] * 1e4
    T['busy_down'] = T['big'] & (T['B'] < 0)
    return T


def cost_units(T, stage, cost_pt=COST_PT):
    """Confirm: the day's actual MNQ cost relative to its own ADR20 (MNQ existed). Vault: today's hurdle (MNQ did not exist; is the pattern
    worth trading at today's economics?)."""
    return cost_pt / T['adr20'] if stage == 'confirm' else pd.Series(cost_pt / ADR_TODAY, index=T.index)


def summ(x):
    x = pd.Series(x).dropna().to_numpy(float)
    if len(x) < 2:
        return {'n': int(len(x))}
    return {'n': int(len(x)), 'mean': float(x.mean()), 'ci90': IM.block_ci(x) if len(x) >= 40 else None,
            'p_one': IM.block_p(x) if len(x) >= 40 else None, 'win': float((x > 0).mean())}


def shift_placebo_parts(T, n, seed):
    """Circular shift of the BUSY-DOWN indicator over the window's eligible days (keeps count + clustering; J215 edit 5). Returns per-draw
    sums of the short gross on the shifted days and the real sum (pooling = add the windows' sums, divide by the trade counts)."""
    sig = T['busy_down'].astype(float).to_numpy(); r = T['g_short'].to_numpy(float)
    P = V.circular_shift_placebo(sig, n=n, seed=seed)
    return float((sig * r).sum()), (P * r).sum(axis=1), float(sig.sum())


def diagnostics(T, stage):
    c = cost_units(T, stage)
    up = T['big'] & (T['B'] > 0); dn_quiet = ~T['big'] & (T['B'] < 0)
    bd = T['busy_down']
    out = {'busy_down_short_x': summ((T['g_short'] - c)[bd]), 'notbusy_down_short_x': summ((T['g_short'] - c)[dn_quiet]),
           'busy_up_short_x': summ((T['g_short'] - c)[up]), 'busy_up_long_x': summ((-T['g_short'] - c)[up]),
           'all_down_short_x': summ((T['g_short'] - c)[T['B'] < 0]),
           'stress_busy_down_x': summ((T['g_short_stress'] - 2.0 * c)[bd]),        # 3 ticks / side + $1: ~2.0 pt
           'house_2usd_busy_down_x': summ((T['g_short'] - 1.5 * c)[bd]),
           'bps_busy_down_gross': summ(T['bps_short'][bd]),
           'by_year_busy_down_x': {str(y): {'n': int(len(g)), 'mean': float(g.mean())} for y, g in (T['g_short'] - c)[bd].groupby(T.index[bd].year)}}
    a = (T['g_short'] - c)[bd].to_numpy(); b = (T['g_short'] - c)[dn_quiet].to_numpy()
    if len(a) >= 40 and len(b) >= 40:
        rng = np.random.default_rng(SEED); d = [rng.choice(a, len(a)).mean() - rng.choice(b, len(b)).mean() for _ in range(5000)]
        out['busy_minus_notbusy_down_ci90'] = [float(np.percentile(d, 5)), float(np.percentile(d, 95))]
    if stage == 'vault':
        era = T.index < pd.Timestamp('2019-05-06')
        out['era_dollars_full_NQ_per_trade'] = float((((T['e_r'] - T['x_r']) - FULL_NQ_COST_PT) * 20.0)[bd & era].mean())
    else:
        out['era_dollars_MNQ_per_trade'] = float((((T['e_r'] - T['x_r']) - COST_PT) * 2.0)[bd].mean())
    return out


def prop_days(T, stage, adr=None):
    """Per ELIGIBLE day (0 on non-trade days), $ at today's prices: net = (g - h) x ADR x $2; dip from the 15:30-15:59 high (a short)."""
    adr = ADR_TODAY if adr is None else adr
    h = COST_PT / adr; bd = T['busy_down']
    net = np.where(bd, (T['g_short'] - h) * adr * 2.0, 0.0)
    worst = (T['e_r'] - np.maximum(T['hi_1530_1559'], T['x_r'])) / T['adr20']
    dip = np.where(bd, np.minimum(0.0, (worst - h) * adr * 2.0), 0.0)
    return pd.DataFrame({'net': net, 'dip': np.minimum(dip, np.minimum(0.0, net))}, index=T.index)


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()[:16]


def log_look(stage, label, notes):
    a, b = WINDOWS[stage]
    lk = dict(family=FAMILY, dataWindow=f'{a}..{b} NQ+ES RTH 15:30-16:00 busy-down ({stage})', kind='EXPLORE', tests=1, label=label,
              script='scripts/edge_plan/busy_down_close_short.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def reuse_look(look_id, stage):
    """A look logged and then crashed BEFORE any return was computed stays THE look (no second row, no ledger edit): checked to be this
    family's, this stage's window, with no outcome recorded and no result file (same as f1_trend_run.py)."""
    import psycopg2
    e = {}
    for line in open(os.path.join(ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); e[k.strip()] = v.strip().strip('"').strip("'")
    c = psycopg2.connect(host=e['DB_HOST'], port=int(e['DB_PORT']), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    cur = c.cursor(); cur.execute('select family, data_window, outcome from research_looks where id = %s', (look_id,)); row = cur.fetchone(); c.close()
    a, b = WINDOWS[stage]
    if not row or row[0] != FAMILY or not row[1].startswith(f'{a}..{b}') or row[2] is not None:
        sys.exit(f'--reuse-look {look_id} refused: not an open {FAMILY} {stage} look ({row})')
    return look_id


def run(stage, user_go, reuse=None):
    global ADR_TODAY, H_TODAY
    ADR_TODAY, H_TODAY = frozen_constants()
    out_p = os.path.join(OUTD, f'busy_down_{stage}.json')
    if os.path.exists(out_p):
        sys.exit(f'{stage} already opened ({out_p})')
    if stage == 'vault':
        cp = os.path.join(OUTD, 'busy_down_confirm.json')
        if not os.path.exists(cp):
            sys.exit('vault refused: confirm not opened')
        if json.load(open(cp))['futility']['STOP']:
            sys.exit('vault refused: futility stopped at confirm (prereg)')
        if not user_go:
            sys.exit('vault refused: needs --user-go with the user\'s words')
    code = {p: sha(p) for p in ('scripts/edge_plan/busy_down_close_short.py', 'scripts/edge_plan/intraday_momentum.py', PREREG,
                                'scripts/edge_plan/busy_down_constants.json')}
    look = reuse_look(reuse, stage) if reuse else log_look(stage, f'BUSY-DOWN close short {stage.upper()}: frozen row 259 slice, x = g - cost (ADR20 units)',
                    {'code_sha256_16': code, 'user_go': user_go, 'adr_today': ADR_TODAY, 'h_today': H_TODAY})
    TN, TE = table('NQ', stage), table('ES', stage)
    c = cost_units(TN, stage)
    x = (TN['g_short'] - c)[TN['busy_down']]
    res = {'look_id': look, 'stage': stage, 'window': WINDOWS[stage], 'code_sha256_16': code, 'adr_today': ADR_TODAY, 'h_today': H_TODAY,
           'eligible_days': {'NQ': int(len(TN)), 'ES': int(len(TE))}, 'busy_down_days': {'NQ': int(TN['busy_down'].sum()), 'ES': int(TE['busy_down'].sum())},
           'x': summ(x), 'es_gross': summ(TE['g_short'][TE['busy_down']]), 'diagnostics': diagnostics(TN, stage)}
    real, pl, k = shift_placebo_parts(TN, N_PLACEBO, SEED + (0 if stage == 'confirm' else 1))
    res['placebo_parts'] = {'real_sum': real, 'draw_sums': pl.tolist(), 'trades': k}
    pdays = prop_days(TN, stage)
    res['prop_race_window'] = {f'block{b}': E.prop_race(pdays, mean_block=float(b)) for b in (5, 20)}
    TN[['g_short', 'busy_down', 'adr20']].assign(x=TN['g_short'] - c).to_parquet(os.path.join(OUTD, f'busy_down_{stage}_days.parquet'))
    pdays.to_parquet(os.path.join(OUTD, f'busy_down_{stage}_prop.parquet'))
    prop_days(TN, stage, adr=450.0).to_parquet(os.path.join(OUTD, f'busy_down_{stage}_prop450.parquet'))
    TE[['g_short', 'busy_down']].to_parquet(os.path.join(OUTD, f'busy_down_{stage}_es.parquet'))
    if stage == 'confirm':
        m = res['x'].get('mean', float('nan'))
        res['futility'] = {'mean_x': m, 'STOP': bool(not (m > 0))}
    else:
        res['futility'] = {'STOP': False}
        res['VERDICT'] = verdict()
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('look_id', 'stage', 'busy_down_days', 'x', 'es_gross', 'futility')}, default=str))
    if 'VERDICT' in res:
        print(json.dumps(res['VERDICT'], default=str))


def load_part(stage, kind):
    return pd.read_parquet(os.path.join(OUTD, f'busy_down_{stage}_{kind}.parquet'))


def verdict():
    """Pooled Confirm + Vault: block-bootstrap p of mean x <= 0.05; pooled circular-shift placebo p <= 0.05; mean x > 0 in BOTH windows;
    ES pooled gross > 0. Deflated Sharpe and PROP pass odds reported."""
    days = {s: load_part(s, 'days') for s in WINDOWS}
    xs = {s: d['x'][d['busy_down']] for s, d in days.items()}
    pooled = pd.concat([xs['confirm'], xs['vault']]).to_numpy(float)
    real_sum, pl_sum = 0.0, 0.0
    for s, d in days.items():
        r, pl, _ = shift_placebo_parts(d, N_PLACEBO, SEED + (0 if s == 'confirm' else 1))
        real_sum += r; pl_sum = pl_sum + pl
    placebo_p = float((1 + np.sum(pl_sum >= real_sum)) / (N_PLACEBO + 1))
    es = pd.concat([load_part(s, 'es') for s in WINDOWS])
    es_mean = float(es['g_short'][es['busy_down']].mean())
    prop = pd.concat([load_part(s, 'prop') for s in ('vault', 'confirm')])
    prop450 = pd.concat([load_part(s, 'prop450') for s in ('vault', 'confirm')])
    years = sum((pd.Timestamp(b) - pd.Timestamp(a)).days / 365.25 for a, b in WINDOWS.values())
    out = {'pooled_x': summ(pooled), 'window_means': {s: float(v.mean()) for s, v in xs.items()}, 'placebo_p': placebo_p,
           'es_pooled_gross_mean': es_mean, 'usd_per_trade_today': float(pooled.mean() * ADR_TODAY * 2.0),
           'trades_per_year': float(len(pooled) / years),
           'deflated_sharpe_reported': {'n1': V.deflated_sharpe(pooled, 1),
                                        'domain_looks': V.deflated_sharpe(pooled, V.trial_count('nq_es_10y_2016_2025'))},
           'prop_race': {'block5': E.prop_race(prop, mean_block=5.0), 'block20': E.prop_race(prop, mean_block=20.0),
                         'sequential': E.prop_race(prop, sequential=True), 'adr450_block5': E.prop_race(prop450, mean_block=5.0)}}
    p = out['pooled_x'].get('p_one')
    out['PASS'] = bool(p is not None and p <= 0.05 and placebo_p <= 0.05 and all(v > 0 for v in out['window_means'].values()) and es_mean > 0)
    return out


def selftest():
    """Synthetic: the scoring and the placebo on fake day tables (no real data, no look)."""
    global ADR_TODAY, H_TODAY
    ADR_TODAY, H_TODAY = 500.0, 1.0 / 500.0
    res = []
    def fake(n, eff, seed):
        r = np.random.default_rng(seed); idx = pd.bdate_range('2012-01-02', periods=n)
        big = r.random(n) < 1 / 3; B = np.where(r.random(n) < 0.5, -1.0, 1.0)
        g = r.standard_t(6, n) * 0.25 + np.where(big & (B < 0), eff, 0.0)
        return pd.DataFrame({'g_short': g, 'busy_down': big & (B < 0), 'big': big, 'B': B, 'adr20': 50.0}, index=idx)
    ps_null, ps_eff = [], []
    for s in range(60):
        for eff, bucket in ((0.0, ps_null), (0.08, ps_eff)):
            T = fake(1600, eff, 100 + s)
            r, pl, _ = shift_placebo_parts(T, 500, s)
            bucket.append((1 + np.sum(pl >= r)) / 501)
    ps_null, ps_eff = np.array(ps_null), np.array(ps_eff)
    res.append(('placebo calibrated on null (share p<=0.05 within binomial bound, <= 7 of 60)', int((ps_null <= 0.05).sum()) <= 7, float(ps_null.mean())))
    res.append(('placebo detects a planted busy-down effect (0.08 ADR20, ~530 trades): p<=0.05 in >= 40 of 60', int((ps_eff <= 0.05).sum()) >= 40, int((ps_eff <= 0.05).sum())))
    T = fake(800, 0.0, 7); T['e_r'] = 100.0; T['x_r'] = 100.0 - T['g_short'] * 50.0; T['hi_1530_1559'] = np.maximum(T['e_r'], T['x_r']) + 1.0
    pdays = prop_days(T, 'vault')
    res.append(('prop days: 0 on non-trade days, dip <= min(0, net)', bool((pdays['net'][~T['busy_down']] == 0).all() and (pdays['dip'] <= np.minimum(0, pdays['net']) + 1e-9).all()), None))
    c_conf = cost_units(T, 'confirm'); c_v = cost_units(T, 'vault')
    res.append(('cost: confirm = 1 pt / own ADR20; vault = today hurdle', bool(np.allclose(c_conf, 1 / 50.0) and np.allclose(c_v, 1 / 500.0)), None))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', choices=list(WINDOWS))
    ap.add_argument('--user-go', default=None)
    ap.add_argument('--reuse-look', type=int, default=None, help='only for a look logged then crashed before any return was computed')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if not a.stage:
        ap.error('give --stage or --selftest')
    run(a.stage, a.user_go, a.reuse_look)
