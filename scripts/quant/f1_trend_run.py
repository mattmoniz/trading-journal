"""Runner for the FROZEN F1 trend prereg (docs/F1_TREND_PREREG_20261203.md; family f1_trend_20261203; register row 262).
Opens exactly ONE window per invocation, in order, and logs the look BEFORE any return is read (hr-023):
  screen  : 2016-09-09..2022-12-31 (look 1). Futility stop 1 on the screen.
  confirm : 2023-01-01..2025-05-16 (look 2). Refused if screen stopped. Futility stop 2 on screen + confirm pooled.
  vault   : 2010-03-11..2016-09-08 (look 3). Refused if confirm stopped; needs --user-go "<the user's words>" (vault use per the user's go).
           Then the PRIMARY VERDICT pooled over the three windows (f1_trend.primary_verdict) and the secondary re-read of screen survivors.
The sealed year 2025-05-17..2026-06-14 is never loaded (panel.load default drops it; asserted again here).
Usage: scratch/.venv/bin/python -I scripts/quant/f1_trend_run.py --stage screen|confirm|vault [--user-go "..."]
Output: scratch/quant/f1/<stage>.json (+ <stage>_port.parquet: daily nets for the pooled verdict)."""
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
import evaluate as E  # noqa: E402
import f1_trend as F  # noqa: E402
import panel as P  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'f1_trend_20261203'
PREREG = 'docs/F1_TREND_PREREG_20261203.md'
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'f1')
ROOTS = ('NQ', 'ES', 'RTY', 'ZN', '6E')
WINDOWS = {'screen': ('2016-09-09', '2022-12-31'), 'confirm': ('2023-01-01', '2025-05-16'), 'vault': ('2010-03-11', '2016-09-08')}
N_PLACEBO, SEED = 1000, 262_001
CAPITALS = (4000, 10000, 25000, 50000, 100000, 250000, 400000)
SECONDARY_TESTS = 20                                    # 15 cells (5 L x 3 sleeves) + 5 per-lookback portfolios


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()[:16]


def reuse_look(look_id, stage):
    """A look that was logged and then crashed BEFORE any return was computed stays THE look (no second row, no ledger edit): checked to
    be this family's, this stage's window, with no outcome recorded and no result file."""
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


def log_look(stage, tests, label, notes):
    a, b = WINDOWS[stage]
    lk = dict(family=FAMILY, dataWindow=f'{a}..{b} NQ ES RTY ZN 6E daily marks ({stage})', kind='EXPLORE', tests=tests, label=label,
              script='scripts/quant/f1_trend_run.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def load_window(stage):
    a, b = (pd.Timestamp(x) for x in WINDOWS[stage])
    s0, s1 = P.sealed_window()
    out = {}
    for r in ROOTS:
        df = P.load(r, allow=('vault',) if stage == 'vault' else ())
        if 'trade_date' not in df.columns:
            df = df.reset_index()                                # the panel stores trade_date as the parquet index
        df = df[(df.trade_date >= a) & (df.trade_date <= b)].sort_values('trade_date')
        assert not ((df.trade_date >= s0) & (df.trade_date <= s1)).any(), 'sealed year must not be read'
        assert not df.trade_date.duplicated().any(), f'{r}: duplicate trade dates'
        if stage != 'vault':
            assert not df['vault'].any(), 'vault rows outside the vault stage'
        if len(df):
            out[r] = df.set_index('trade_date')[['px_ratio', 'ret', 'mark', 'roll', 'ret_break', 'mark_kind']]
    return out


def summ(x):
    x = pd.Series(x).dropna().to_numpy(float)
    if len(x) < 20:
        return {'days': int(len(x))}
    return {'days': int(len(x)), 'mean_daily': float(x.mean()), 'sharpe_annual': float(x.mean() / x.std(ddof=1) * np.sqrt(F.YEAR)),
            't': F.tstat(x), 'boot_p': V.stationary_boot_p(x), 'total_return': float(x.sum())}


def sleeve_series(nets):
    return {s: pd.concat([nets[m]['net'] for m in mem if m in nets], axis=1).sort_index().sum(axis=1, min_count=1)
            for s, mem in F.SLEEVES.items() if any(m in nets for m in mem)}


def secondary_matrix(mk):
    """20 columns: per lookback L, the 3 sleeves and the L portfolio (net). Rows = union of dates, NaN -> 0 (flat / unpriced)."""
    cols = {}
    for L in F.ALL_LOOKBACKS:
        nets, port = F.build(mk, which=L)
        for s, x in sleeve_series(nets).items():
            cols[f'L{L}_{s}'] = x
        cols[f'L{L}_PORTFOLIO'] = port
    return pd.DataFrame(cols).sort_index()


def personal_dollars(mk, weights):
    """Rounded whole micros at each capital -> $ per day via evaluate.pnl_from_positions -> personal_eval (loss limit = capital / 4)."""
    out = {}
    for cap in CAPITALS:
        tot = None
        for m, w in weights.items():
            usd, _, _ = E.instrument(m, 'PERSONAL')
            df = mk[m]
            n = (w * cap / (df['mark'].astype(float).ffill() * usd)).round().fillna(0.0)
            pts = (df['mark'].astype(float).ffill() * df['ret'].astype(float) / (1 + df['ret'].astype(float))).rename('pts')
            f = E.pnl_from_positions(pd.DataFrame({'pts': pts, 'roll': df['roll']}), n.to_numpy(), m, 'PERSONAL')
            tot = f['net'] if tot is None else tot.add(f['net'], fill_value=0.0)
        if tot is None or (tot == 0).all():
            out[str(cap)] = {'trades': 0}
            continue
        out[str(cap)] = E.personal_eval(tot.fillna(0.0).to_numpy(), capital=cap, max_loss=cap / 4.0, n_trials=1)
    return out


def run(stage, user_go, reuse=None):
    os.makedirs(OUTD, exist_ok=True)
    out_p = os.path.join(OUTD, f'{stage}.json')
    if os.path.exists(out_p):
        sys.exit(f'{stage} already opened ({out_p}); each window is opened ONCE')
    if stage in ('confirm', 'vault'):
        prev = 'screen' if stage == 'confirm' else 'confirm'
        pp = os.path.join(OUTD, f'{prev}.json')
        if not os.path.exists(pp):
            sys.exit(f'{stage} refused: {prev} not opened yet')
        if json.load(open(pp))['futility']['STOP']:
            sys.exit(f'{stage} refused: futility stopped at {prev} (prereg)')
    if stage == 'vault' and not user_go:
        sys.exit('vault refused: needs --user-go with the user\'s words (vault use per the user\'s go)')
    code = {p: sha(p) for p in ('scripts/quant/f1_trend.py', 'scripts/quant/f1_trend_run.py', PREREG)}
    look = reuse_look(reuse, stage) if reuse else log_look(stage, 1 + SECONDARY_TESTS if stage == 'screen' else 1,
                    f'F1 trend LOOK {list(WINDOWS).index(stage) + 1} {stage.upper()}: frozen ensemble TSMOM, 3 equal-risk sleeves, net PERSONAL costs',
                    {'primary_tests': 1, 'secondary_tests': SECONDARY_TESTS if stage == 'screen' else 0, 'code_sha256_16': code,
                     'user_go': user_go})
    mk = load_window(stage)
    nets, port = F.build(mk)
    _, port_dm = F.build(mk, returns_override=F.demeaned_returns(mk))
    pin = F.placebo_inputs(mk)
    res = {'look_id': look, 'stage': stage, 'window': WINDOWS[stage], 'code_sha256_16': code,
           'markets': {m: {'rows': int(len(df)), 'first': str(df.index.min().date()), 'last': str(df.index.max().date()),
                           'unpriced_held_days': int(nets[m]['unpriced'].sum()) if m in nets else None,
                           'missing_marks': int(df['mark'].isna().sum())} for m, df in mk.items()},
           'portfolio': summ(port), 'sleeves': {s: summ(x) for s, x in sleeve_series(nets).items()},
           'markets_net': {m: summ(f['net']) for m, f in nets.items()},
           'gross_vs_cost': {'gross_total': float(sum(f['gross'].sum() for f in nets.values())),
                             'cost_total': float(sum(f['cost'].sum() for f in nets.values()))},
           'window_placebo_DESCRIPTIVE': dict(zip(('p', 'real_mean', 'q95'), F.placebo_p([pin], n=N_PLACEBO, seed=SEED))),
           'demeaned_DIAGNOSTIC': summ(port_dm),
           'sensitivity': {'lag1': summ(F.build(mk, lag=1)[1]), 'slip2': summ(F.build(mk, slip_ticks=2.0)[1]), 'sign_only': summ(F.build(mk, sigma_mode='first')[1])},
           'regime_DESCRIPTIVE': F.transition_summary([F.regime_days(mk, nets)]),
           'micro_rounding': F.micro_rounding(mk, F.split_weights(mk), CAPITALS).to_dict('records'),
           'personal_dollars': personal_dollars(mk, F.split_weights(mk))}
    pd.DataFrame({'net': port}).to_parquet(os.path.join(OUTD, f'{stage}_port.parquet'))
    sec = secondary_matrix(mk)
    sec.to_parquet(os.path.join(OUTD, f'{stage}_secondary.parquet'))
    if stage == 'screen':
        M = sec.fillna(0.0).to_numpy()
        sup = V.romano_wolf(M, size=0.10, seed=SEED)
        res['secondary'] = {'cells': {c: summ(sec[c]) for c in sec.columns}, 'romano_wolf_superior': [sec.columns[i] for i in sup],
                            'spa_p': V.spa_pvalue(M, seed=SEED), 'effective_trials': V.effective_trials(M)}
    ports = [pd.read_parquet(os.path.join(OUTD, f'{s}_port.parquet'))['net'] for s in WINDOWS if os.path.exists(os.path.join(OUTD, f'{s}_port.parquet'))]
    res['futility'] = F.futility(ports) if stage != 'vault' else {'STOP': False, 'note': 'no futility after the last window'}
    res['futility']['windows'] = [s for s in WINDOWS if os.path.exists(os.path.join(OUTD, f'{s}_port.parquet'))]
    if stage == 'vault':
        wp = {s: pd.read_parquet(os.path.join(OUTD, f'{s}_port.parquet'))['net'] for s in WINDOWS}
        ins = [F.placebo_inputs(load_window(s)) if s != 'vault' else pin for s in WINDOWS]
        grp = json.load(open(os.path.join(HERE, 'domain_groups.json')))['nq_es_10y_2016_2025']['families']
        dm = {s: (port_dm if s == 'vault' else F.build(m2 := load_window(s), returns_override=F.demeaned_returns(m2))[1]) for s in WINDOWS}
        res['PRIMARY_VERDICT'] = F.primary_verdict(wp, F.placebo_p(ins, n=N_PLACEBO, seed=SEED),
                                                   {f'families_{len(grp)}': len(grp), 'domain_looks': V.trial_count('nq_es_10y_2016_2025')}, dm)
        scr = json.load(open(os.path.join(OUTD, 'screen.json')))['secondary']['romano_wolf_superior']
        if scr:
            pooled = pd.concat([pd.read_parquet(os.path.join(OUTD, f'{s}_secondary.parquet'))[scr] for s in ('confirm', 'vault')])
            ps = [V.stationary_boot_p(pooled[c].dropna().to_numpy()) for c in scr]
            res['secondary_reread'] = {c: {'boot_p': p, 'holm_p': h} for c, p, h in zip(scr, ps, V.holm(ps))}
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    keys = ('look_id', 'stage', 'portfolio', 'futility', 'window_placebo_DESCRIPTIVE')
    print(json.dumps({k: res[k] for k in keys}, default=str))
    if 'PRIMARY_VERDICT' in res:
        print(json.dumps(res['PRIMARY_VERDICT'], default=str))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', required=True, choices=list(WINDOWS))
    ap.add_argument('--user-go', default=None)
    ap.add_argument('--reuse-look', type=int, default=None, help='a look of this stage that crashed before any outcome (no ledger edit)')
    a = ap.parse_args()
    run(a.stage, a.user_go, a.reuse_look)
