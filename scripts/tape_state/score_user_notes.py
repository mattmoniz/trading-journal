"""Score the user's replay-picker note calls (row 457 study mode). Calls are hand-coded from the artifact db notes (77e31309..., collection notes):
F = a forward call made at the frontier (max_seen == bar_index), H = a description of what already happened. Moves are close-to-close from the note bar.
First run 2026-12-11 on D14-D24 (16 forward calls). Extend N as new days are finished. Small N: never call a hit rate decisive below 20 (hr-008)."""
import json
# (note id, day, bar, call: +1 up / -1 down / 0 none, kind: F = forward call, H = hindsight description)
N=[('D14_298a','D14',298,1,'F'),('D14_298b','D14',298,1,'F'),('D14_383','D14',383,1,'F'),('D14_430','D14',430,0,'H'),('D14_469','D14',469,1,'F'),
('D15_274','D15',274,-1,'F'),('D15_298','D15',298,0,'H'),('D15_433','D15',433,-1,'F'),('D15_528','D15',528,1,'H'),
('D16_486','D16',486,1,'F'),('D17_245','D17',245,1,'F'),('D17_312','D17',312,1,'F'),('D18_429','D18',429,1,'H'),
('D19_301','D19',301,1,'H'),('D19_321','D19',321,-1,'F'),('D20_307','D20',307,1,'H'),('D20_364','D20',364,1,'F'),
('D21_322','D21',322,-1,'F'),('D21_419','D21',419,-1,'F'),('D21_446','D21',446,1,'F'),('D22_694','D22',694,1,'H'),('D24_438','D24',438,1,'F'),('D24_507','D24',507,-1,'F'),('D24_574','D24',574,-1,'F')]
fm=lambda t:(lambda s:f"{s//3600:02d}:{s%3600//60:02d}")(int(18*3600+t)%86400)
P=lambda x:x/4
C={}
for nid,day,i,cl,k in N:
    if day not in C:C[day]=json.load(open(f'scratch/tape_state/replay_picker/data/{day}.json'))
    d=C[day];T=d['t'];c0=P(d['c'][i]);out=[]
    for m in (15,30,60):
        j=next((q for q in range(i,d['n']) if T[q]>=T[i]+m*60),d['n']-1);out.append(P(d['c'][j])-c0)
    j30=next((q for q in range(i,d['n']) if T[q]>=T[i]+1800),d['n']-1)
    hi=max(P(x) for x in d['h'][i+1:j30+1]) if j30>i else c0; lo=min(P(x) for x in d['l'][i+1:j30+1]) if j30>i else c0
    mfe,mae=((hi-c0),(c0-lo)) if cl>=0 else ((c0-lo),(hi-c0))
    lv=d['lv'];L={k2:lv[k2]/4 for k2 in ('pH','pL','pC','oH','oL','rO') if lv.get(k2) is not None}
    near=sorted(L.items(),key=lambda kv:abs(kv[1]-c0))[0]
    sh=[s[0]/4 for s in d.get('shelf',[])];nsh=min(sh,key=lambda v:abs(v-c0)) if sh else None
    ok='' if cl==0 else ('RIGHT' if out[1]*cl>0 else 'WRONG')
    print(f"{nid:9s} {k} {fm(T[i])} call {cl:+d} | 15m {out[0]:+7.2f} 30m {out[1]:+7.2f} 60m {out[2]:+7.2f} | 30m best {mfe:6.2f} worst {mae:6.2f} | near {near[0]} {near[1]-c0:+.1f} shelf {'' if nsh is None else f'{nsh-c0:+.1f}'} {ok}")
