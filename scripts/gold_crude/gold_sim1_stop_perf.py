import sys, pandas as pd, numpy as np
sys.path.insert(0,'/home/mmoniz/trading-journal/scripts/gold_crude'); sys.path.insert(0,'/home/mmoniz/trading-journal/scripts/quant')
import stage_e, validate as VAL
SC='/home/mmoniz/trading-journal/scratch/stat_model'
E=pd.read_parquet('/home/mmoniz/trading-journal/scratch/gold_crude/stage_e/trades_GC.parquet'); E=E[E.fresh].reset_index(drop=True)
d=pd.read_parquet(f'{SC}/stitched_1m_GC.parquet',columns=['open','high','low','close','trade_date'],filters=[('trade_date','>=',pd.Timestamp('2018-11-01')),('trade_date','<=',pd.Timestamp('2025-05-16'))])
et=d.index.tz_convert('America/New_York'); d['of']=((et.hour*60+et.minute-1080)%1440); d=d[d.of<1380]
day=d.groupby('trade_date').agg(h=('high','max'),l=('low','min')); adr=(day.h-day.l).rolling(20).mean().shift(1)
PIT1=(13*60+30-1080)%1440; K=0.75; TICK=0.1; USD=10; COST=3.6; TODAY_ADR=114.6
g=d.groupby('trade_date'); rows=[]
for _,t in E.iterrows():
    b=g.get_group(t.date); e=b[b.of<=t.k].close.iloc[-1]; w=b[(b.of>t.k)&(b.of<PIT1)]; a=adr[t.date]
    stop=e-t.side*np.round(K*a/TICK)*TICK
    pts=t.pts; stopped=False
    for _,x in w.iterrows():
        if (t.side==1 and x.low<=stop) or (t.side==-1 and x.high>=stop):
            fill=(min(stop,x.open) if t.side==1 else max(stop,x.open))       # cv-030: already beyond -> the bar's open
            fill=fill-t.side*TICK                                             # 1 tick slippage
            pts=t.side*(fill-e); stopped=True; break
    rows.append(dict(date=t.date,side=t.side,pts_raw=t.pts,pts_stop=pts,stopped=stopped,adr=a))
M=pd.DataFrame(rows)
def summary(pts, label, today=False):
    T=pd.DataFrame(dict(date=M.date,side=M.side,level='x',fresh=True,k=0,pts=pts))
    T['gross']=(pts/M.adr*TODAY_ADR*USD) if today else pts*USD; T['net']=T.gross-COST
    ds=stage_e.describe(T); te=stage_e.test(T)
    print(f"{label}: net {ds['net_a_trade']:+.2f} a trade | winners {ds['winners']:.0%} | sd {ds['sd']:.0f} | worst {ds['worst']:+.0f}, best {ds['best']:+.0f} | deepest drop {ds['deepest_drop']:+.0f} | "
          f"halves {ds['first_half']['net']:+.1f} / {ds['second_half']['net']:+.1f} | without 3 best days {ds['net_a_day_without_3_best_days']:+.1f}/day | p {te['p']:.4f} | a year ~{ds['net_a_trade']*ds['trades_a_year']:+.0f}")
    return ds
print('trades', len(M), '| stopped at 0.75 x 20-day range:', int(M.stopped.sum()), M.loc[M.stopped,['date','side','pts_raw','pts_stop']].round(1).to_dict('records'))
print('\n-- historical dollars (one MGC, gold as it was 2019-25, 20-day range ~27 pts) --')
summary(M.pts_raw,'no stop  '); summary(M.pts_stop,'0.75 stop')
print(f'\n-- scaled to today (each trade in 20-day-range units x today\'s {TODAY_ADR} pts) --')
summary(M.pts_raw,'no stop  ',True); summary(M.pts_stop,'0.75 stop',True)
print('\nstop distance today: %.0f pts = $%.0f on one MGC' % (K*TODAY_ADR, K*TODAY_ADR*USD))
