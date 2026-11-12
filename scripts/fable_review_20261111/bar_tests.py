"""T1, T2, T3, D-b, D-c of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md. EXPLORE NQ 1-minute bars only (2023-04..2025-05-16). Bars are stamped at their START, so 'price at 15:30' = close of the 15:29 bar. No sealed data. Ledger: research_looks 277, 278, 280."""
import sys, os, datetime, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tick_microstructure'))
from roll_calendar import nq_roll_week_dates
D = 'scratch/fable_review_20261111/'; rng = np.random.default_rng(20261111); NB = 10000
b = pd.read_csv(D + 'nq1m_explore.csv', parse_dates=['ts']); ev = pd.read_csv(D + 'events.csv', parse_dates=['event_date'])
b['date'] = b.ts.dt.date; b['m'] = b.ts.dt.hour * 60 + b.ts.dt.minute
roll = set().union(*[nq_roll_week_dates(y) for y in (2023, 2024, 2025)])
short = set(ev[ev.event_type.isin(['HOLIDAY_SHORT', 'EARLY_CLOSE'])].event_date.dt.date)
rth = b[(b.m >= 570) & (b.m < 960)]
cnt = rth.groupby('date').size(); days = [d for d in cnt.index if cnt[d] >= 380 and d not in roll and d not in short and d.weekday() < 5]
print(f"days kept {len(days)} of {len(cnt)} (roll {sum(d in roll for d in cnt.index)}, short {sum(d in short for d in cnt.index)}, thin {int((cnt < 380).sum())})")
R = {d: g.set_index('m') for d, g in rth[rth.date.isin(days)].groupby('date')}
def px(g, m):                                   # price at clock minute m = close of the bar stamped m-1 (last bar at or before)
    i = g.index[g.index < m]; return float(g.close.loc[i[-1]]) if len(i) else np.nan
def boot(x, nb=NB):
    x = np.asarray(x, float); idx = rng.integers(0, len(x), (nb, len(x))); m = x[idx].mean(1); return x.mean(), np.percentile(m, [5, 95]), float((m <= 0).mean())

# ---------- T1 / T2
rows = []; prev = None
for d in days:
    g = R[d]; c1530, c1555, c1600, o = px(g, 930), px(g, 955), px(g, 960), float(g.open.iloc[0])
    if prev is not None and (d - prev[0]).days <= 4: rows.append(dict(date=d, r_pre=c1530 - prev[1], r_last=c1555 - c1530, r_last16=c1600 - c1530, r_open=c1530 - o))
    prev = (d, c1600)
e = pd.DataFrame(rows); e['s'] = np.sign(e.r_pre) * e.r_last; e['med60'] = e.r_pre.abs().rolling(60).median().shift(1); e['big'] = e.r_pre.abs() > e.med60
def report(tag, x, sd_ref):
    mu, ci, p = boot(x); se = np.std(x, ddof=1) / np.sqrt(len(x)); ctl = []
    for _ in range(2000): ctl.append(np.mean(np.sign(sub_pre) * rng.permutation(sub_last)))
    ctl = np.array(ctl); print(f"{tag}: N={len(x)} mean={mu:+.2f} pt (${2*mu:+.2f}) 90% [{ci[0]:+.2f}, {ci[1]:+.2f}] p={p:.4f} | hit {np.mean(np.asarray(x) > 0):.3f} | SE {se:.2f} MDE(80%,one-sided .10)~{2.12*se:.2f} pt | other-day control mean {ctl.mean():+.2f} sd {ctl.std():.2f} perm-p {np.mean(ctl >= mu):.4f}")
sub_pre, sub_last = e.r_pre.values, e.r_last.values; report('T1 all days 15:30->15:55', e.s.values, None)
e2 = e[e.big & e.med60.notna()]; sub_pre, sub_last = e2.r_pre.values, e2.r_last.values; report('T2 |r_pre| > trailing-60 median', e2.s.values, None)
e3 = e[(~e.big) & e.med60.notna()]; sub_pre, sub_last = e3.r_pre.values, e3.r_last.values; report('   (descriptive) small-move days', e3.s.values, None)
sub_pre, sub_last = e.r_pre.values, e.r_last16.values; report('   (descriptive) 15:30->16:00', (np.sign(e.r_pre) * e.r_last16).values, None)
sub_pre, sub_last = e.r_open.values, e.r_last.values; report('   (descriptive) sign from 09:30 open instead of prior close', (np.sign(e.r_open) * e.r_last).values, None)
e['yr'] = [d.year for d in e.date]; print('   T1 by year:', e.groupby('yr').s.agg(['size', 'mean']).round(2).to_dict('index')); print('   T2 by year:', e2.assign(yr=[d.year for d in e2.date]).groupby('yr').s.agg(['size', 'mean']).round(2).to_dict('index'))
print('   T2 long/short split:', e2.assign(side=np.sign(e2.r_pre)).groupby('side').s.agg(['size', 'mean']).round(2).to_dict('index'), '| abs r_last mean', round(e.r_last.abs().mean(), 1), '| top-5 days share of T2 sum', round(e2.s.nlargest(5).sum() / e2.s.sum(), 2) if e2.s.sum() else None)

# ---------- T3 displacement from the open
mins = np.arange(570, 960); A = np.full((len(days), len(mins)), np.nan); O = np.zeros(len(days))
for i, d in enumerate(days):
    g = R[d]; O[i] = float(g.open.iloc[0]); A[i, :] = (g.close.reindex(mins).ffill() - O[i]).abs().values
T = []
for i, d in enumerate(days):
    if i < 20: continue
    band = np.nanmean(A[i - 20:i, :], axis=0); g = R[d].reindex(mins); c = g.close.ffill().values; op = g.open.values; v = g.volume.fillna(0).values
    tp = ((g.high + g.low + g.close) / 3).ffill().values; vw = np.cumsum(tp * v) / np.maximum(np.cumsum(v), 1)
    ent = None
    for j in range(30, 330):                    # closes of bars 10:00..14:59
        if c[j] > O[i] + band[j]: ent = (j, 1); break
        if c[j] < O[i] - band[j]: ent = (j, -1); break
    if ent is None: continue
    j, s = ent; ein = op[j + 1] if not np.isnan(op[j + 1]) else c[j]
    def run(sgn):
        for k in range(j + 1, 384):             # exit check on closes through the 15:53 bar; else close of the 15:54 bar
            if (c[k] - vw[k]) * sgn < 0: return (op[k + 1] if not np.isnan(op[k + 1]) else c[k]), k
        return c[384], 384
    xo, k = run(s); xr_l, _ = run(1); xr_s, _ = run(-1)
    T.append(dict(date=d, side=s, m=int(mins[j]), gross=s * (xo - ein), g_long=(xr_l - ein), g_short=-(xr_s - ein), hold=k - j, band=band[j], hold_only=s * (c[384] - ein)))
t = pd.DataFrame(T); t['net'] = t.gross - 1.5
mu, ci, p = boot(t.net.values); mg, cig, _ = boot(t.gross.values); se = t.net.std() / np.sqrt(len(t))
pl = np.array([np.where(rng.random(len(t)) < .5, t.g_long.values, t.g_short.values).mean() for _ in range(1000)])
print(f"\nT3 displacement: N={len(t)} of {len(days)-20} days | gross {mg:+.2f} pt 90% [{cig[0]:+.2f}, {cig[1]:+.2f}] | net {mu:+.2f} pt (${2*mu:+.2f}) 90% [{ci[0]:+.2f}, {ci[1]:+.2f}] p={p:.4f} | hit {np.mean(t.net > 0):.3f} | SE {se:.2f} MDE~{2.12*se:.2f} | median net {t.net.median():+.2f} | avg win {t.net[t.net > 0].mean():.1f} avg loss {t.net[t.net <= 0].mean():.1f}")
print(f"   placebo (random direction, same entries/exits) gross mean {pl.mean():+.2f} sd {pl.std():.2f} | share of placebo draws >= observed gross {np.mean(pl >= mg):.4f} | always-long gross {t.g_long.mean():+.2f} always-short {t.g_short.mean():+.2f}")
print(f"   (descriptive) hold-to-15:55 without the exit rule: gross {t.hold_only.mean():+.2f} | median entry {int(t.m.median())//60}:{int(t.m.median())%60:02d} | median hold {t.hold.median():.0f} min | median band {t.band.median():.1f} pt")
t['yr'] = [d.year for d in t.date]; print('   by year:', t.groupby('yr').net.agg(['size', 'mean', 'sum']).round(1).to_dict('index')); print('   by side:', t.groupby('side').net.agg(['size', 'mean']).round(2).to_dict('index'))
print('   by entry hour:', t.assign(h=t.m // 60).groupby('h').net.agg(['size', 'mean']).round(1).to_dict('index')); print('   top-5 days share of net sum:', round(t.net.nlargest(5).sum() / t.net.sum(), 2), '| worst day', round(t.net.min(), 1), '| net sum', round(t.net.sum(), 0), '| max drawdown pts', round((t.net.cumsum().cummax() - t.net.cumsum()).max(), 0))
t.to_csv(D + 't3_trades.csv', index=False); e.to_csv(D + 't1_days.csv', index=False)

# ---------- D-b variance ratios by segment
segs = [('18:00-02:00', 1080, 1560), ('02:00-08:00', 120, 480), ('08:00-09:30', 480, 570), ('09:30-11:00', 570, 660), ('11:00-14:00', 660, 840), ('14:00-16:00', 840, 960)]
b['segdate'] = np.where(b.m >= 1080, (b.ts + pd.Timedelta(hours=6)).dt.date, b.date); b['mm'] = np.where(b.m < 120, b.m + 1440, b.m)
keep = set(days); print('\nD-b variance ratios (k-minute variance / k x 1-minute variance; >1 continuation, <1 reversal), day-block 90% interval, plus 1-minute SD in points')
for name, lo, hi in segs:
    g = b[(b.mm >= lo) & (b.mm < hi) & b.segdate.isin(keep)]; per = {}
    for d, x in g.groupby('segdate'):
        c = x.set_index('mm').close.reindex(np.arange(lo, hi)).ffill().dropna().values
        if len(c) < (hi - lo) * 0.8: continue
        r = np.diff(c); per[d] = [np.sum(r ** 2), len(r)] + [np.sum(np.add.reduceat(r[:len(r) // k * k], np.arange(0, len(r) // k * k, k)) ** 2) * (len(r) / (len(r) // k * k)) for k in (5, 15, 30, 60)]
    M = np.array(list(per.values())); out = []
    for ci_ in range(4):
        vr = M[:, 2 + ci_].sum() / M[:, 0].sum(); idx = rng.integers(0, len(M), (2000, len(M))); bs = M[idx, 2 + ci_].sum(1) / M[idx, 0].sum(1); out.append(f"{(5,15,30,60)[ci_]}m {vr:.3f} [{np.percentile(bs,5):.3f},{np.percentile(bs,95):.3f}]")
    print(f"  {name}: days {len(M)} sd1m {np.sqrt(M[:,0].sum()/M[:,1].sum()):.2f} | " + ' | '.join(out))

# ---------- D-c 08:30 release days
rel = set(ev[ev.event_type.isin(['CPI', 'NFP'])].event_date.dt.date); pre = b[(b.m >= 480) & (b.m < 600) & b.date.isin(keep)]; rows = []
for d, x in pre.groupby('date'):
    x = x.set_index('m')
    def rg(a, z): y = x[(x.index >= a) & (x.index < z)]; return (y.high.max() - y.low.min()) if len(y) else np.nan
    def mv(a, z): y = x[(x.index >= a) & (x.index < z)]; return (y.close.iloc[-1] - y.open.iloc[0]) if len(y) else np.nan
    rows.append(dict(date=d, rel=d in rel, rg_0825_0835=rg(505, 515), mv_0830_0835=mv(510, 515), mv_0835_0930=mv(515, 570), rg_0835_0930=rg(515, 570), rg_0930_1000=rg(570, 600), mv_0930_1000=mv(570, 600)))
c = pd.DataFrame(rows); print('\nD-c release (CPI, NFP) vs other days, medians in points:'); print(c.groupby('rel')[['rg_0825_0835', 'rg_0835_0930', 'rg_0930_1000']].median().round(1).assign(n=c.groupby('rel').size()).to_string())
cr = c[c.rel]; print(f"   release days: mean of sign(08:30-08:35 move) x (08:35-09:30 move) = {np.mean(np.sign(cr.mv_0830_0835)*cr.mv_0835_0930):+.1f} pt (N={len(cr)}, SE {np.std(np.sign(cr.mv_0830_0835)*cr.mv_0835_0930)/np.sqrt(len(cr)):.1f}); x (09:30-10:00 move) = {np.mean(np.sign(cr.mv_0830_0835)*cr.mv_0930_1000):+.1f} pt (SE {np.std(np.sign(cr.mv_0830_0835)*cr.mv_0930_1000)/np.sqrt(len(cr)):.1f})")
