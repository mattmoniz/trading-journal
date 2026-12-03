"""Descriptive (look 810, logged after the run; 0 tests, spent window): today's B0 card line with the order-flow setups now off Sim1 stood down
(AMT_TELL_*, OVERNIGHT_ORDERFLOW_*; demoted 12-02 / 12-03) = what Sim1 trades now, replayed on 2026-07-09..11-30. By big / middle /
quiet forecast days (big_day_breadth.py definition), top setups, drawdown, diffusion P(pass)."""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
import c5_skip_forward as F
import unified_account as UA
h = F.add_pct_hour(F.forecast_table()); dsize = h.groupby('td')['pct_hour'].mean()
refusals = UA.load_sim1_refusals(refresh=False); C = UA.build_context('2026-12-01')
f0, days = UA.build('2026-12-01', refusals=refusals, refusal_mode='today', C=C)
days = [str(d) for d in days if '2026-07-09' <= str(d) <= '2026-11-30']
off = f0.loc[f0['setup_type'].astype(str).str.match(r'^(AMT_TELL_|OVERNIGHT_ORDERFLOW_)'), 'id'].tolist()
f, _ = UA.build('2026-12-01', refusals=refusals, refusal_mode='today', C=C, extra_stand_down_ids=off, extra_reason='ORDERFLOW_OFF_SIM1',
                 override_tell_exempt=True)   # live refuses the tell (not on the roster): it must not stay EXEMPT_FROZEN here
ds = dsize.reindex(days); q1, q2 = ds.quantile([1 / 3, 2 / 3])
grp = pd.Series(np.where(ds >= q2, 'BIG', np.where(ds < q1, 'QUIET', 'MIDDLE')), index=days)
out = {}
for name, ff in (('card_today', f0), ('now_without_orderflow', f)):
    t = ff[ff['taken'].astype(bool) & ff['eff_session_date'].astype(str).isin(days)].copy(); t['sd'] = t['eff_session_date'].astype(str)
    daily = t.groupby('sd')['pnl_unified'].sum().reindex(days, fill_value=0.0)
    eq = daily.cumsum(); dd = float((eq - eq.cummax().clip(lower=0)).min())
    mu, sd = float(daily.mean()), float(daily.std())
    m = 2000.0 if abs(mu) < 1e-9 else sd * sd * (np.exp(2 * mu * 2000 / (sd * sd)) - 1) / (2 * mu)
    r = dict(total=round(float(daily.sum()), 0), trades=len(t), max_drawdown=round(dd, 0), per_day=round(mu, 1), daily_sd=round(sd, 0),
             p_pass_diffusion=round(float(np.exp(-3000 / m)), 3) if m > 0 else 0.0)
    for g in ('BIG', 'MIDDLE', 'QUIET'):
        x = t[t['sd'].map(grp) == g]
        r[g] = dict(total=round(float(x['pnl_unified'].sum()), 0), trades=len(x),
                    top=[(s, int(c), round(float(v), 0)) for s, (c, v) in x.groupby('setup_type')['pnl_unified'].agg(['count', 'sum']).sort_values('sum', ascending=False).head(4).iterrows()])
    out[name] = r
json.dump(out, open(os.path.join(ROOT, 'scratch/stat_model/next_tests/b0_now_without_orderflow.json'), 'w'), indent=1)
print(json.dumps(out, indent=1))
