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

m0,_=T.simulate_book(work,all_days,specs['B0'],us,sig_class_map=scm,p2_skip_set=p2,blind_mask=bm,return_reasons=True)
rep=(work['eff_session_date'].astype(str)<'2026-11-26').values
work['vxh']=T.vix1d_high_latest_by_session(work['eff_session_date'])
st=work['setup_type'].astype(str)
o=work[st.str.startswith('OVERNIGHT_ORDERFLOW')&rep].copy(); o['b0']=m0[o.index]
o['hold']=(pd.to_datetime(o['exit_abs'])-pd.to_datetime(o['fired_ts'])).dt.total_seconds()/60
o['dir']=np.where(o['setup_type'].str.endswith('LONG'),'LONG','SHORT')
def line(lab,x):
    if len(x)==0: print(f"{lab:38} n=0"); return
    w=(x.y>0).mean()*100; g=x.groupby('eff_session_date').y.sum()
    top5=x.y.abs().nlargest(5).sum()/max(x.y.abs().sum(),1)*100
    print(f"{lab:38} n={len(x):3} days={x.eff_session_date.nunique():3} net=${x.y.sum():8.1f} $/tr={x.y.mean():7.1f} win={w:4.0f}% worst=${x.y.min():7.1f} best=${x.y.max():7.1f} top5|$|={top5:3.0f}% hold_med={x.hold.median():5.0f}m")
print('=== ALL OVERNIGHT_ORDERFLOW fires (fire_sim LIVE)'); line('all',o); line('B0-taken',o[o.b0])
for d in ('LONG','SHORT'):
    line(f'all {d}',o[o.dir==d]); line(f'B0 {d}',o[o.b0&(o.dir==d)])
print('=== by prior-close VIX1D/VIX (latest-close flag)')
for h in (1.0,0.0):
    for d in ('LONG','SHORT'): line(f'{"HIGH" if h else "other"} {d}',o[(o.vxh==h)&(o.dir==d)])
print('=== stop size: risk points / $ (stop distance)')
risk=(o['entry_zone_low'].astype(float)-o['stop_level'].astype(float)).abs() if 'entry_zone_low' in o.columns and 'stop_level' in o.columns else None
if risk is not None: print('risk pts median',round(risk.median(),1),'p90',round(risk.quantile(.9),1),'=> $',round(risk.median()*2,0),'/',round(risk.quantile(.9)*2,0))
print('=== prop view: B0 with vs without OVERNIGHT_ORDERFLOW')
dfr=work[rep].reset_index(drop=True); mm=m0[rep]
pe=T.simulate_prop_eval(dfr,mm); mm2=mm&~dfr['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW').values; pe2=T.simulate_prop_eval(dfr,mm2)
for lab,p in (('B0',pe),('B0 minus ORDERFLOW',pe2)): print(f"{lab:20} net={p['net']:9.1f} busts={p['busts']} passes={p['passes']} maxDD={p['max_trailing_dd']}")
mm3=mm&~(dfr['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW_LONG').values&(dfr['vxh'].values==1.0)); pe3=T.simulate_prop_eval(dfr,mm3)
print(f"{'B0 minus OF-LONG on HIGH days':20} net={pe3['net']:9.1f} busts={pe3['busts']} passes={pe3['passes']} maxDD={pe3['max_trailing_dd']}")
print('B0 net',round(dfr.y[mm].sum(),1),'| minus ORDERFLOW',round(dfr.y[mm2].sum(),1),'| minus OF-LONG on HIGH days',round(dfr.y[mm3].sum(),1))
