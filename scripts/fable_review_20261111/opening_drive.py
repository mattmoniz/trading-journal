"""T8 (prereg amendment A9, look 287): opening-drive continuation on EXPLORE NQ 1-minute bars (2023-04..2025-05-16). Bars are stamped at their START. No sealed data."""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tick_microstructure'))
from roll_calendar import nq_roll_week_dates
D = 'scratch/fable_review_20261111/'; rng = np.random.default_rng(2026111108); NB = 10000; COST = 2.0
b = pd.read_csv(D + 'nq1m_explore.csv', parse_dates=['ts']); ev = pd.read_csv(D + 'events.csv', parse_dates=['event_date'])
b['date'] = b.ts.dt.date; b['m'] = b.ts.dt.hour * 60 + b.ts.dt.minute
roll = set().union(*[nq_roll_week_dates(y) for y in (2023, 2024, 2025)])
short = set(ev[ev.event_type.isin(['HOLIDAY_SHORT', 'EARLY_CLOSE'])].event_date.dt.date)
rel = set(ev[ev.event_type.isin(['CPI', 'NFP', 'FOMC_DECISION'])].event_date.dt.date)
rth = b[(b.m >= 570) & (b.m < 960)]; cnt = rth.groupby('date').size()
days = [d for d in cnt.index if cnt[d] >= 380 and d not in roll and d not in short and d not in rel and d.weekday() < 5]
print(f"days kept {len(days)} of {len(cnt)} (release days dropped {sum(d in rel for d in cnt.index)})")
mins = np.arange(570, 960); n = len(days)
C = np.full((n, 390), np.nan); H = C.copy(); Lo = C.copy(); Op = C.copy(); V = np.zeros((n, 390)); O = np.zeros(n)
for i, d in enumerate(days):
    g = rth[rth.date == d].set_index('m').reindex(mins)
    C[i] = g.close.ffill().values; Op[i] = g.open.values; H[i] = g.high.values; Lo[i] = g.low.values; V[i] = g.volume.fillna(0).values; O[i] = float(g.open.dropna().iloc[0])
A = np.abs(C - O[:, None]); V5 = np.zeros_like(V); cs = np.cumsum(V, axis=1); V5[:, 4:] = cs[:, 4:] - np.concatenate([np.zeros((n, 1)), cs[:, :-5]], axis=1)

def walk(i, j, s, stop, xk):
    """enter at open of bar j+1, side s, stop price, time exit at close of bar xk. returns gross points, exit bar, worst adverse excursion."""
    ein = Op[i, j + 1] if not np.isnan(Op[i, j + 1]) else C[i, j]; mae = 0.0
    for k in range(j + 1, xk + 1):
        o_, h_, l_ = Op[i, k], H[i, k], Lo[i, k]
        if np.isnan(o_): continue
        if s * (o_ - stop) <= 0: return s * (o_ - ein), k, mae, ein          # gapped through the stop: fill at the bar open
        adv = (ein - l_) if s > 0 else (h_ - ein); mae = max(mae, adv)
        if (s > 0 and l_ <= stop) or (s < 0 and h_ >= stop): return s * (stop - ein), k, mae, ein
    return s * (C[i, xk] - ein), xk, mae, ein

def run(pace=True):
    T = []
    for i in range(20, n):
        band = np.nanmean(A[i - 20:i], axis=0); pmed = np.median(V5[i - 20:i], axis=0); ent = None
        for j in range(5, 60):                                               # bars stamped 09:35..10:29
            if pace and V5[i, j] < pmed[j]: continue
            if C[i, j] > O[i] + band[j]: ent = (j, 1); break
            if C[i, j] < O[i] - band[j]: ent = (j, -1); break
        if ent is None: continue
        j, s = ent; g, k, mae, ein = walk(i, j, s, O[i], 89)
        ga, _, _, _ = walk(i, j, -s, ein + s * abs(ein - O[i]), 89)           # against side, mirrored stop distance
        g12, _, _, _ = walk(i, j, s, O[i], 149); g1555, _, _, _ = walk(i, j, s, O[i], 384)
        T.append(dict(date=days[i], side=s, m=int(mins[j]), gross=g, against=ga, hold=k - j, mae=mae, risk=abs(ein - O[i]), band=band[j], stopped=(k < 89), g12=g12, g1555=g1555))
    return pd.DataFrame(T)
def boot(x):
    x = np.asarray(x, float); m = x[rng.integers(0, len(x), (NB, len(x)))].mean(1); return x.mean(), np.percentile(m, [5, 95]), float((m <= 0).mean())

t = run(True); t['net'] = t.gross - COST; mu, ci, p = boot(t.net.values); mg, cig, _ = boot(t.gross.values); se = t.net.std() / np.sqrt(len(t))
pl = np.array([np.where(rng.random(len(t)) < .5, t.gross.values, t.against.values).mean() for _ in range(1000)])
h = len(t) // 2; cum = t.net.cumsum(); dd = (cum.cummax() - cum).max()
print(f"\nT8 opening drive: N={len(t)} of {n-20} days | gross {mg:+.2f} pt [{cig[0]:+.2f}, {cig[1]:+.2f}] | NET {mu:+.2f} pt (${2*mu:+.2f}) 90% [{ci[0]:+.2f}, {ci[1]:+.2f}] one-sided p={p:.4f} | SE {se:.2f} MDE(80%, one-sided .10)~{2.12*se:.2f} pt")
print(f"   win rate {np.mean(t.net > 0):.3f} | stopped at the open {t.stopped.mean():.3f} | avg win {t.net[t.net > 0].mean():+.1f} avg loss {t.net[t.net <= 0].mean():+.1f} | median net {t.net.median():+.2f} | sd {t.net.std():.1f}")
print(f"   halves: first {t.net.iloc[:h].mean():+.2f} (N {h}), second {t.net.iloc[h:].mean():+.2f} (N {len(t)-h}) | max drawdown {dd:.0f} pt (${2*dd:.0f}) | net sum {t.net.sum():+.0f} pt | worst trade {t.net.min():+.1f}")
print(f"   placebo (coin-flip side, mirrored stop) gross mean {pl.mean():+.2f} sd {pl.std():.2f} | z of placebo mean {pl.mean()/pl.std():+.2f} | share of placebo draws >= observed gross {np.mean(pl >= mg):.4f} | against-side gross {t.against.mean():+.2f}")
print(f"   median entry {int(t.m.median())//60}:{int(t.m.median())%60:02d} | median risk (entry to open) {t.risk.median():.1f} pt, p90 {t.risk.quantile(.9):.1f} | median band {t.band.median():.1f} | median hold {t.hold.median():.0f} min")
t['yr'] = [d.year for d in t.date]
print('   DESCRIPTIVE by year:', t.groupby('yr').net.agg(['size', 'mean', 'sum']).round(1).to_dict('index'))
print('   by side:', t.groupby('side').net.agg(['size', 'mean']).round(2).to_dict('index'))
print('   by entry bucket:', t.assign(bk=pd.cut(t.m, [574, 585, 600, 615, 630], labels=['09:35-45', '09:45-10:00', '10:00-15', '10:15-30'])).groupby('bk', observed=True).net.agg(['size', 'mean']).round(2).to_dict('index'))
top = t.net.nlargest(5); print(f"   without the 5 best days: net {t.net.drop(top.index).mean():+.2f} | top-5 share of the net sum {top.sum()/t.net.sum() if t.net.sum() else float('nan'):.2f}")
w = t[(t.net > 0)]; print(f"   winners' adverse excursion before winning: median {w.mae.median():.1f} pt, p75 {w.mae.quantile(.75):.1f}, p90 {w.mae.quantile(.9):.1f} | as a share of risk: median {(w.mae/w.risk).median():.2f}, p90 {(w.mae/w.risk).quantile(.9):.2f}")
print(f"   same entries held to 12:00: net {t.g12.mean()-COST:+.2f} | held to 15:55: net {t.g1555.mean()-COST:+.2f}")
u = run(False); u['net'] = u.gross - COST; mu2, ci2, p2 = boot(u.net.values); print(f"   without the pace condition: N={len(u)} net {mu2:+.2f} [{ci2[0]:+.2f}, {ci2[1]:+.2f}] p={p2:.4f}")
t.to_csv(D + 't8_trades.csv', index=False)
