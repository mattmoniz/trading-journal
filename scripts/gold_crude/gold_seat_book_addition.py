"""Described (look 1455; logged with the scratch path, kept here durably): the 50K race with the gold auction seat added to row 509's seat book. Run from the repo root."""
import sys, numpy as np, pandas as pd
sys.path.insert(0,'scripts/gold_crude'); sys.path.insert(0,'scripts/edge_plan')
import clock_step as CS, exchange_calendars as xc
import combined_book_nb_oob as CB
s=pd.read_parquet('scratch/edge_plan/seat_book_today/sessions.parquet').set_index('day')
d=CS.load('GC','2016-07-01','2025-05-16'); A=CS.adr20(d)
T=CS.table(d,A,'Europe/London',10,30,'2016-10-01','2025-05-16',(-5,0)); x=-(T[0]-T[-5])/T.adr
cal=xc.get_calendar('XLON'); ok=x.index.isin(pd.DatetimeIndex(cal.sessions_in_range(x.index.min(),x.index.max())).tz_localize(None)); x=x[ok]
dn=CS.load('GC','2026-10-01','2026-12-08'); adr_now=float(CS.adr20(dn).dropna().iloc[-1])
print('gold days',len(x),'mean x',round(float(x.mean()),5),'adr_now',round(adr_now,1))
xs=x.reindex(s.index)            # NaN when no gold that day
COST=5.30
def gold_usd(k, scale=1.0):      # scale: multiply the edge (held-back was ~2.6x the long-run mean)
    g=(xs - x.mean() + x.mean()*scale)*adr_now*10.0*k - COST*k
    return g.fillna(0.0).to_numpy()
base=dict(trend=s.nb_usd_drops.to_numpy(), trend_close=(s.nb_usd_drops+s.vcc_usd_drops).to_numpy())
for bn,b in base.items():
    r=CB.run_race(b); print(f'{bn:12s} alone: mean {b.mean():+7.1f} sd {b.std():6.0f} race pass/fail {r[0]:.1%}/{r[1]:.1%}')
    for scale,lab in ((1.0,'long-run'),(2.6,'held-back')):
        for k in (1,3,5,10):
            g=gold_usd(k,scale); y=b+g; r=CB.run_race(y); rg=CB.run_race(g)
            print(f'   + {k:2d} MGC ({lab:9s}): gold mean {g.mean():+6.1f}/day | book mean {y.mean():+7.1f} sd {y.std():6.0f} race {r[0]:.1%}/{r[1]:.1%} | gold alone {rg[0]:.1%}/{rg[1]:.1%}')
print('corr gold x vs trend usd', round(float(pd.Series(gold_usd(1)).corr(pd.Series(base['trend']))),3))
