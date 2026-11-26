import sys, os, json
WT='/home/mmoniz/trading-journal/scripts/fire_sim'
sys.path.insert(0, WT); os.chdir(WT)
import numpy as np, pandas as pd
import tournament as T
SP=sys.argv[1]
window_end='2026-11-27'
T.SD.WINDOW_END=window_end; T.FT.WINDOW_END=window_end
fires=T.EB.prepare_all_fires(window_end=window_end)
fires['y']=fires['dollars_LIVE'].astype(float).fillna(0.0)
fires['style_group']=np.where(fires['bet_class'].astype(str).isin(['VALUE_FADE','GLOBEX_LEVEL']),'FADE','CONT')
fires=fires.sort_values(['eff_session_date','fired_ts','id'],kind='mergesort').reset_index(drop=True)
src=T.EA.load_env_sources(bar_start='2026-06-15',bar_end='2026-11-28')
env=T.EA.build_env_features(fires,src); sc=T.EA.compute_causal_env_scores(fires,env); fires['env_pct']=sc['env_pct'].values
scm=T.build_sig_class_mix_map(fires); p2=T.load_p2_skip_set(); q=T.load_queue_config()
st=T.init_or_load_state(SP+'/tstate.json',queue_cfg=q,persist=True)
work=fires.sort_values(['eff_session_date','fired_ts','id'],kind='mergesort').reset_index(drop=True)
all_days=sorted(work['eff_session_date'].astype(str).unique())
us=T.compute_causal_unit_stats_by_day(work, all_days+['2026-11-27'], prop_risk_limit=T.PROP_RISK_LIMIT_USD)
bm=T.compute_blind_mask(work)
specs={'B0':dict(T.DEFAULT_CHAMPION_SPEC)}
specs['B1']=dict(specs['B0'],day_switch='s2_zero_tuition')
specs['B3']=dict(specs['B0'],intraday_brake='none')
specs['ALLON']=dict(specs['B0'],day_switch='none',intraday_brake='none',allow_demoted=True,exempt_frozen=False)
rep=(work['eff_session_date'].astype(str)<'2026-11-27').values
M={};R={}
for k,s in specs.items():
    M[k],R[k]=T.simulate_book(work,all_days,s,us,sig_class_map=scm,p2_skip_set=p2,blind_mask=bm,return_reasons=True)
y=work['y'].values; u=work['unit_dir'].astype(str).values; stp=work['setup_type'].astype(str).values
for k in M: print(k,'trades',int(M[k][rep].sum()),'net',round(y[rep&M[k]].sum(),2))
print('B1 vs B3 same mask?', np.array_equal(M['B1'],M['B3']), 'overlap', int((M['B1']&M['B3']&rep).sum()))
# analytic expectation of matched-rate random
m0=M['B0']&rep; tot=0; rows=[]
for uu in np.unique(u[rep]):
    idx=rep&(u==uu); n=idx.sum(); k=(m0&idx).sum()
    if k==0: continue
    exp=k/n*y[idx].sum(); act=y[m0&idx].sum(); tot+=exp
    rows.append((uu,int(n),int(k),round(exp,1),round(act,1),round(act-exp,1)))
print('analytic E[rand] replay =',round(tot,1),' B0 =',round(y[m0].sum(),1))
df=pd.DataFrame(rows,columns=['unit','n','k','exp','act','diff']).sort_values('diff')
print(df.head(12).to_string()); print(df.tail(6).to_string())

tell=pd.Series(stp).str.startswith('AMT_TELL_').values
print('tell taken', int((m0&tell).sum()),'of',int((rep&tell).sum()),'$',round(y[m0&tell].sum(),1),'| non-tell B0 $',round(y[m0&~tell].sum(),1))
print(pd.Series(R['B0'][rep]).value_counts().to_string())
b1o=M['B1']&~M['B3']&rep; b3o=M['B3']&~M['B1']&rep
print('B1-only',int(b1o.sum()),round(y[b1o].sum(),2),' B3-only',int(b3o.sum()),round(y[b3o].sum(),2))

c1=pd.Series(np.where(M['B1']&rep,y,0)).groupby(d if 'd' in dir() else work['eff_session_date'].astype(str).values).sum().cumsum()
c3=pd.Series(np.where(M['B3']&rep,y,0)).groupby(work['eff_session_date'].astype(str).values).sum().cumsum()
dd=pd.DataFrame({'B1':c1,'B3':c3}); dd['diff']=dd.B1-dd.B3
print(dd.iloc[::10].round(1).to_string()); print(dd.tail(4).round(1).to_string())
print('days where cum equal:', int((dd['diff'].abs()<0.01).sum()), 'of', len(dd))
print('y dup check: n unique ids', work['id'].nunique(), 'rows', len(work))
