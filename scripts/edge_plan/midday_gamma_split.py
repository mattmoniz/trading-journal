#!/usr/bin/env python3
"""Row 526 (docs/MIDDAY_GAMMA_SPLIT_PREREG_20261214.md): row 522's midday back-toward-the-open trades, split by dealer gamma (SqueezeMetrics GEX).
Mechanism: dealers long gamma hedge by selling rallies / buying dips (a forced pull back); short gamma they push the move along (cv-033: split a pooled null by its
structural variable before parking it). Gamma for day D = the latest GEX dated BEFORE D (published after the close; causal), as its percentile rank within the
previous 250 GEX values (at least 120). Counted: sessions whose rank is in the top third (>= 2/3): mean net dollars a session (row 522's daily file, a no-trade session = 0).
Trades / daily files are row 522's saved outputs (its own rule, hr-022). Stages: selftest | counts | run."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import validate as QV  # noqa: E402
ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); FAMILY = CLAIM = 'midday_gamma_split_20261214'; PREREG = 'docs/MIDDAY_GAMMA_SPLIT_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/midday_gamma_split.py'
SRC = os.path.join(ROOT, 'scratch', 'edge_plan', 'midday_band_reversion'); OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'midday_gamma_split'); GEX = os.path.join(ROOT, 'data', 'external', 'squeezemetrics_DIX.csv')
WIN, MINP, HALF = 250, 120, '2021-01-01'


def gamma_rank(days, gex):
    """Per day: percentile rank of the latest GEX dated before the day within the previous WIN values up to and including it (causal)."""
    g = gex.sort_index(); r = g.rolling(WIN, min_periods=MINP).apply(lambda w: (w[:-1] < w[-1]).mean() if len(w) > 1 else np.nan, raw=True)
    pos = np.searchsorted(g.index.values, pd.DatetimeIndex(days).values, side='left') - 1
    return pd.Series(np.where(pos >= 0, r.values[np.clip(pos, 0, None)], np.nan), index=days)


def load(root):
    d = pd.read_parquet(os.path.join(SRC, f'daily_{root}.parquet')).net; x = pd.read_csv(GEX, parse_dates=['date']).set_index('date').gex.dropna()
    rk = gamma_rank(d.index, x); return d, rk


def counts():
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        d, rk = load(root); top = rk >= 2 / 3; sd = float(d.std())
        res[root] = dict(sessions=int(len(d)), ranked=int(rk.notna().sum()), top_third=int(top.sum()), bottom_third=int((rk < 1 / 3).sum()), sd_session=round(sd, 2), finds_80pct_top=round(2.49 * sd / np.sqrt(top.sum()), 2))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def stat(x, days):
    x = np.asarray(x, float); t = QV.hac_mean_test(x); h = pd.DatetimeIndex(days) < pd.Timestamp(HALF)
    return dict(n=int(len(x)), mean=float(x.mean()), t=t['t'], p_one=t['p_one'], halves=[float(x[h].mean()), float(x[~h].mean())])


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-29..2025-05-16 row 522 midday trades x SqueezeMetrics GEX; nothing later', kind='EXPLORE', tests=2, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='midday gamma split 20261214', label="Row 526: row 522's midday trades on high dealer-gamma sessions (prior-day GEX rank top third): mean net a session, NQ and ES, 2 counted one-sided tests"))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip()))
    for root in ('NQ', 'ES'):
        d, rk = load(root); top, mid, bot = rk >= 2 / 3, (rk >= 1 / 3) & (rk < 2 / 3), rk < 1 / 3
        r = stat(d[top].to_numpy(), d.index[top]); r['middle'] = round(float(d[mid].mean()), 2); r['bottom'] = round(float(d[bot].mean()), 2)
        r['top_minus_bottom'] = round(float(d[top].mean() - d[bot].mean()), 2); r['gex_negative_prior_day'] = round(float(d[rk.notna() & (rk < 0.0)].mean()), 2) if False else None
        res[root] = r
    hp = QV.holm([res['NQ']['p_one'], res['ES']['p_one']])
    for root, p in zip(('NQ', 'ES'), hp):
        x = res[root]; x['holm_p'] = float(p); both = all(h > 0 for h in x['halves'])
        x['verdict'] = 'PASS' if (p <= 0.10 and x['mean'] > 0 and both) else 'LEAN' if (x['p_one'] <= 0.10 and x['mean'] > 0 and both) else 'NOT SHOWN'
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for root in ('NQ', 'ES'): print(root, json.dumps(res[root], default=str))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    idx = pd.bdate_range('2020-01-01', periods=200); gex = pd.Series(np.arange(200, dtype=float), index=idx)
    rk = gamma_rank(idx, gex)
    chk('day D uses the GEX dated before D (D = row 150 -> rank of row 149, which tops its window)', rk.iloc[150] == 1.0)
    chk('needs 120 values', np.isnan(rk.iloc[119]) and np.isfinite(rk.iloc[121]))
    g2 = gex.copy(); g2.iloc[149] = -5.0; chk('a low GEX the day before -> rank 0 for D', gamma_rank(idx, g2).iloc[150] == 0.0)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
