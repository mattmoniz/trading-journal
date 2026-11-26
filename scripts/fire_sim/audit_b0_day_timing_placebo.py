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
specs['TIER']=dict(specs['B0'],day_switch='tier_select')
specs['ALLON']=dict(specs['B0'],day_switch='none',intraday_brake='none',allow_demoted=True,exempt_frozen=False)
rep=(work['eff_session_date'].astype(str)<'2026-11-27').values
M={};R={}
for k,s in specs.items():
    M[k],R[k]=T.simulate_book(work,all_days,s,us,sig_class_map=scm,p2_skip_set=p2,blind_mask=bm,return_reasons=True)
y=work['y'].values; u=work['unit_dir'].astype(str).values; stp=work['setup_type'].astype(str).values
for k in M: print(k,'trades',int(M[k][rep].sum()),'net',round(y[rep&M[k]].sum(),2))
print('B1 vs B3 same mask?', np.array_equal(M['B1'],M['B3']), 'overlap', int((M['B1']&M['B3']&rep).sum()))

m0=M['B0']&rep
r=T.simulate_random_placebo(work[rep].reset_index(drop=True), m0[rep])
print('B_RAND day-level: median',r['net'],'P10/P90',r['net_p10'],r['net_p90'],'B0 pct',r['b0_net_pct'])
mt=M['TIER']&rep; print('TIER vs B0 disagreed', int((mt!=m0).sum()), 'delta', round(y[mt].sum()-y[m0].sum(),1))
ds=pd.Series(np.where(mt,y,0)-np.where(m0,y,0)).groupby(work['eff_session_date'].astype(str).values).sum()
ds=ds[ds!=0]; print('dis days',len(ds),'best day',round(ds.max(),1),'jackknife',round(ds.sum()-ds.max(),1))
# chronological thirds
for part in np.array_split(ds.index.values,3): print(' third',part[0],part[-1],round(ds.loc[part].sum(),1))
