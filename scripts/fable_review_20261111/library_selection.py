"""T4, D-d, D-e of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md. Real rows 2026-06-15..2026-10-11 (ACTIVE + SHADOW origin, cluster primaries, basis flags excluded). Ledger: research_looks 279."""
import re, numpy as np, pandas as pd
D = 'scratch/fable_review_20261111/'; rng = np.random.default_rng(20261111)
d = pd.read_csv(D + 'real_rows.csv'); d['fired_at'] = pd.to_datetime(d.fired_at, format='mixed'); d['resolved_at'] = pd.to_datetime(d.resolved_at, format='mixed'); bars = pd.read_csv(D + 'nq1m_real.csv', parse_dates=['ts']).set_index('ts').close
d['side'] = d.setup_type.map(lambda s: 1 if re.search('LONG|BULLISH|_UP', s) else (-1 if re.search('SHORT|BEARISH|_DOWN', s) else 0)); d = d[d.side != 0].copy()
d['t0'] = d.fired_at.dt.floor('min'); d['p0'] = bars.reindex(d.t0).values; d['p30'] = bars.reindex(d.t0 + pd.Timedelta(minutes=30)).values; d['m'] = d.p30 - d.p0
print(f"rows {len(d)} | dates {d.trade_date.nunique()} | with 30-min move {d.m.notna().sum()} | MARK_TO_MARKET rows {int((d.resolution_method=='MARK_TO_MARKET').sum())}")

def t4(x, tag):
    x = x[x.m.notna()]; s, m = x.side.values.astype(float), x.m.values; obs = np.mean(s * m); beta = s.mean() * m.mean(); cov = obs - beta
    grp = x.groupby('trade_date').indices; perm = np.empty(10000)
    for i in range(10000):
        sp = s.copy()
        for idx in grp.values(): sp[idx] = rng.permutation(s[idx])
        perm[i] = np.mean(sp * m)
    wd = obs - perm.mean()                       # within-day selection: observed minus what the day's own mix of longs/shorts earns at shuffled times
    print(f"{tag}: N={len(x)} days={len(grp)} | mean(s*m) {obs:+.2f} pt | mean(s) {s.mean():+.3f} x mean(m) {m.mean():+.2f} = {beta:+.2f} | total cov {cov:+.2f} | within-day shuffle mean {perm.mean():+.2f} sd {perm.std():.2f} -> within-day selection {wd:+.2f} pt, p={np.mean(perm >= obs):.4f} | between-day part {perm.mean()-beta:+.2f}")
    return x
print('\nT4 (30-minute market move after the fire, signed by the setup side):'); r = t4(d[d.is_rth == 't'], 'RTH all (counted test)')
for o in ('ACTIVE', 'SHADOW'): t4(d[(d.is_rth == 't') & (d.origin_status == o)], f'  RTH {o} (descriptive)')
t4(d[d.is_rth == 'f'], '  Globex (descriptive)')
fam = lambda s: 'sweep' if 'SWEEP' in s else ('fade' if 'FADE' in s else ('ib' if s.startswith('IB_') else ('break' if re.search('BREAK|PNR|CONT', s) else 'other')))
d['fam'] = d.setup_type.map(fam)
for f, x in d[d.is_rth == 't'].groupby('fam'):
    x = x[x.m.notna()]; print(f"  RTH family {f:6s} N={len(x):4d} mean(s*m) {np.mean(x.side*x.m):+.2f} pt | longs {int((x.side>0).sum())} mean m {x[x.side>0].m.mean():+.2f} | shorts {int((x.side<0).sum())} mean m {x[x.side<0].m.mean():+.2f} | actual_pnl/row {x.actual_pnl.mean():+.2f}")

# ---------- D-d weekly long-minus-short P&L against the week's NQ change; day concentration
p = d[d.actual_pnl.notna()].copy(); p['wk'] = pd.to_datetime(p.trade_date).dt.to_period('W-FRI')
day_close = bars[bars.index.time == pd.Timestamp('15:59').time()]; wkc = day_close.groupby(day_close.index.to_period('W-FRI')).last(); wkret = wkc.diff()
w = p.groupby(['wk', 'side']).actual_pnl.sum().unstack(fill_value=0).rename(columns={1: 'long', -1: 'short'}); w['lms'] = w.long - w.short; w['tot'] = w.long + w.short; w['nq'] = wkret.reindex(w.index); w = w.dropna()
print(f"\nD-d weeks {len(w)}: corr(long-minus-short P&L, same-week NQ change) {np.corrcoef(w.lms, w.nq)[0,1]:+.2f} | sign agreement {int((np.sign(w.lms)==np.sign(w.nq)).sum())}/{len(w)} | corr(total P&L, |NQ change|) {np.corrcoef(w.tot, w.nq.abs())[0,1]:+.2f} | corr(lms, next-week NQ) {np.corrcoef(w.lms[:-1], w.nq[1:])[0,1]:+.2f}")
print(w.round(0).to_string())
for o, x in (('ACTIVE+SHADOW', p), ('ACTIVE', p[p.origin_status == 'ACTIVE']), ('excl MARK_TO_MARKET', p[p.resolution_method != 'MARK_TO_MARKET'])):
    dd = x.groupby('trade_date').actual_pnl.sum(); print(f"  {o}: N={len(x)} sum ${x.actual_pnl.sum():.0f} mean ${x.actual_pnl.mean():+.2f}/row sd ${x.actual_pnl.std():.1f} | long ${x[x.side>0].actual_pnl.mean():+.2f} (n {int((x.side>0).sum())}) short ${x[x.side<0].actual_pnl.mean():+.2f} (n {int((x.side<0).sum())}) | days {len(dd)} day mean ${dd.mean():+.1f} day sd ${dd.std():.0f} worst day ${dd.min():.0f} best ${dd.max():.0f} | worst-5 days sum ${dd.nsmallest(5).sum():.0f} best-5 ${dd.nlargest(5).sum():.0f}")

# ---------- D-e race simulation on day blocks (end-of-day trailing floor $2,000, intraday breach on realized running P&L, pass at +$3,000)
def race(days_seq, n=20000, demean=False, horizon=3000):
    seqs = [np.asarray(s, float) for s in days_seq]
    if demean: mu = np.concatenate(seqs).mean(); seqs = [s - mu for s in seqs]
    cum = [np.cumsum(s) for s in seqs]; lo = np.array([min(0, c.min()) for c in cum]); hi = np.array([max(0, c.max()) for c in cum]); tot = np.array([c[-1] for c in cum]); res = np.zeros(3); nd = []
    for _ in range(n):
        bal, best, k = 0.0, 0.0, 0
        while k < horizon:
            i = rng.integers(len(seqs)); floor = best - 2000; k += 1
            # order of events inside the day is taken from the real day: breach if the day's low comes before the high reaches the target
            c = cum[i] + bal; hit_t = np.argmax(c >= 3000) if (c >= 3000).any() else 10**9; hit_f = np.argmax(c <= floor) if (c <= floor).any() else 10**9
            if hit_t < hit_f: res[0] += 1; break
            if hit_f < hit_t: res[1] += 1; break
            bal = c[-1]; best = max(best, bal)
        else: res[2] += 1
        nd.append(k)
    return res / n, np.median(nd)
def seqs_of(x, key='resolved_at'): x = x.sort_values(key); return [g.actual_pnl.values for _, g in x.groupby('trade_date')]
print('\nD-e race (pass / breach / unresolved share, median days to finish):')
for tag, x in (('ACTIVE origin rows', p[p.origin_status == 'ACTIVE']), ('ACTIVE RTH only', p[(p.origin_status == 'ACTIVE') & (p.is_rth == 't')]), ('ACTIVE+SHADOW all rows (not one account: overlapping positions)', p)):
    s = seqs_of(x); a, n1 = race(s, 5000); b_, n2 = race(s, 5000, demean=True); print(f"  {tag}: per-row mean ${x.actual_pnl.mean():+.2f} sd ${x.actual_pnl.std():.0f}, rows/day {len(x)/len(s):.1f} | as is: pass {a[0]:.3f} breach {a[1]:.3f} (median {n1:.0f} days) | de-meaned: pass {b_[0]:.3f} breach {b_[1]:.3f} (median {n2:.0f} days)")
t3 = pd.read_csv(D + 't3_trades.csv'); s = [np.array([2 * v]) for v in t3.net.values]; a, n1 = race(s, 5000); b_, n2 = race(s, 5000, demean=True)
print(f"  explore T3 displacement stream (1 trade/day, ${2*t3.net.mean():+.2f}/trade, sd ${2*t3.net.std():.0f}): as is pass {a[0]:.3f} breach {a[1]:.3f} (median {n1:.0f} days) | de-meaned pass {b_[0]:.3f} breach {b_[1]:.3f}")
