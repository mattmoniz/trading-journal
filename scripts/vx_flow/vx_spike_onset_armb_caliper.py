"""Arm B (VIX spike when an NQ drop finishes) caliper-matched check. Explore diagnostic of look 539 (2026-11-25) and the frozen sealed confirm (amendment 2).
Usage: scratch/.venv/bin/python -W ignore scripts/vx_flow/vx_spike_onset_armb_caliper.py [--window sealed --frozen]"""
import sys; sys.path.insert(0,'scripts/vx_flow'); import numpy as np, pandas as pd
import vx_spike_onset as m
if '--window' in sys.argv and sys.argv[sys.argv.index('--window') + 1] == 'sealed':
    m.LO, m.HI = '2026-01-27', '2026-06-15'   # sealed window; warm-up happens INSIDE it (first 20 sessions)
FROZEN = '--frozen' in sys.argv
vt=m.prior_vix_terc(); rng=np.random.default_rng(7)
for L in ((15,) if FROZEN else (15, 0)):
    C=m.build(L).reset_index(drop=True); C['distA']=m.dist_ok(C,60)&m.dist_ok(C,60,'coll'); C['distB']=m.dist_ok(C,120)
    onl=C[C.on]; nr=np.ones(len(C),bool)
    for (s,d),g in C.groupby(['sess','day']):
        ts=onl[(onl.sess==s)&(onl.day==d)].t.values
        if len(ts)==0: continue
        dm=(g.t.values[:,None]-ts[None,:])/np.timedelta64(1,'m'); nr[g.index]=~np.any((dm>=0)&(dm<=60),axis=1)
    C['noRecent']=nr
    for s in (('GLX',) if FROZEN else ('GLX', 'RTH')):
        x=C[(C.sess==s)&C.inB&np.isfinite(C.yB)].copy(); x['vt']=[vt(d) for d in x.day]; x=x[x.vt.notna()]
        on=x[x.on&(x.R_pre<=x.rP20)]; ctl=m.cooldown(x[(~x.on)&(x.R_pre<=x.rP20)&(x.z<x.k95)&x.distB&x.noRecent])
        # caliper match: each onset to controls in the same VIX tercile with |dR_pre| <= 0.25 (all within caliper, averaged)
        diffs=[];days=[];rp_on=[];rp_c=[]
        for r in on.itertuples():
            c=ctl[(ctl.vt==r.vt)&((ctl.R_pre-r.R_pre).abs()<=0.25)&(ctl.day!=r.day)]
            if len(c)==0: continue
            diffs.append(r.yB-c.yB.mean()); days.append(r.day); rp_on.append(r.R_pre); rp_c.append(c.R_pre.mean())
        D=pd.DataFrame({'d':diffs,'day':days})
        g=D.groupby('day').d.mean() if len(D) else pd.Series(dtype=float)
        bs=[rng.choice(D.d.values,len(D)).mean() for _ in range(2000)] if len(D) else [np.nan]
        dd=D.groupby('day').d.sum(); bsd=[]
        ud=dd.index.values
        for _ in range(2000):
            pick=rng.choice(ud,len(ud)); bsd.append(D.set_index('day').loc[pick].d.mean())
        bsd=np.array(bsd)
        print(f'L{L} {s}: matched {len(D)}/{len(on)} onsets, R_pre onset {np.mean(rp_on):.3f} vs matched ctrl {np.mean(rp_c):.3f}; mean diff {np.mean(diffs):+.3f} x median, day-block CI90 [{np.percentile(bsd,5):+.3f}, {np.percentile(bsd,95):+.3f}], p {max(2*min((bsd<=0).mean(),(bsd>=0).mean()),1/2000):.3f}; raw S60 pts onset {on.s60.mean():+.1f} ctrl {ctl.s60.mean():+.1f}')
