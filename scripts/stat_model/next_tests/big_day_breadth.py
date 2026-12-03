"""Descriptive (look 809, 0 tests, spent window 2026-07-09..11-30): is B0's profit on big-forecast days broad across setups or concentrated?
User 2026-12-03: 'it's gonna be on multiple setups on those big days'. Day size = the mean same-hour T5A pct_hour of ALL that trade date's
forecasts (a description of the day, not a causal rule), terciles over the window's days. B0 = the card engine, both lines (today / as-of)."""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
import c5_skip_forward as F
import unified_account as UA
h = F.add_pct_hour(F.forecast_table())
dsize = h.groupby('td')['pct_hour'].mean()
refusals = UA.load_sim1_refusals(refresh=False); C = UA.build_context('2026-12-01')
out = {}
for mode in ('today', 'as_of'):
    f, days = UA.build('2026-12-01', refusals=refusals, refusal_mode=mode, C=C)
    days = [str(d) for d in days if '2026-07-09' <= str(d) <= '2026-11-30']
    t = f[f['taken'].astype(bool) & f['eff_session_date'].astype(str).isin(days)].copy()
    t['sd'] = t['eff_session_date'].astype(str)
    ds = dsize.reindex(days)
    q1, q2 = ds.quantile([1 / 3, 2 / 3])
    grp = pd.Series(np.where(ds >= q2, 'BIG', np.where(ds < q1, 'QUIET', 'MIDDLE')), index=days)
    t['day'] = t['sd'].map(grp)
    res = {}
    for g in ('BIG', 'MIDDLE', 'QUIET'):
        x = t[t['day'] == g]; nd = int((grp == g).sum())
        by = x.groupby('setup_type')['pnl_unified'].agg(['count', 'sum']).sort_values('sum', ascending=False)
        pos = by[by['sum'] > 0]['sum']
        tot = float(x['pnl_unified'].sum())
        daily = x.groupby('sd')['pnl_unified'].sum().reindex(grp[grp == g].index, fill_value=0.0)
        res[g] = dict(days=nd, trades=len(x), total=round(tot, 0), per_day=round(tot / nd, 1), daily_sd=round(float(daily.std()), 0),
                      setups_traded=int(len(by)), setups_positive=int((by['sum'] > 0).sum()), setups_negative=int((by['sum'] < 0).sum()),
                      gross_from_winning_setups=round(float(pos.sum()), 0), loss_from_losing_setups=round(float(by[by['sum'] < 0]['sum'].sum()), 0),
                      top1_share_of_winning=round(float(pos.iloc[:1].sum() / pos.sum()), 2) if len(pos) else None,
                      top3_share_of_winning=round(float(pos.iloc[:3].sum() / pos.sum()), 2) if len(pos) else None,
                      days_positive=int((daily > 0).sum()),
                      top_setups=[(s, int(r['count']), round(float(r['sum']), 0)) for s, r in by.head(6).iterrows()],
                      bottom_setups=[(s, int(r['count']), round(float(r['sum']), 0)) for s, r in by.tail(4).iterrows()],
                      by_family=x.groupby('style_group')['pnl_unified'].sum().round(0).to_dict(),
                      by_session=x.groupby('session')['pnl_unified'].sum().round(0).to_dict())
    out[mode] = res
json.dump(out, open(os.path.join(ROOT, 'scratch/stat_model/next_tests/big_day_breadth.json'), 'w'), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
