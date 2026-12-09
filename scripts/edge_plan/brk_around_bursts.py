"""BRK (row 249 break chance, FROZEN live model, scored with the live scorer) at every T5A forecast point around standout bursts,
2020-01 .. 2025-05-16, vs random same-day placebo times. Reads NO outcome: BRK is a forecast; nothing after a reading is used."""
import os, sys, json, numpy as np, pandas as pd
sys.path.insert(0, 'scripts/stat_model'); import break_inside_live as BIL
SM = 'scratch/stat_model'; LAST = pd.Timestamp('2025-05-16'); rng = np.random.default_rng(20261209)
q = pd.read_parquet(f'{SM}/v3/t5a_preds_NQ.parquet', columns=['eid', 'trade_date', 'pred_model'])
ev = pd.read_parquet(f'{SM}/events_NQ.parquet', columns=['decision_ts', 'bar_ts', 'trade_date', 'contract', 'close', 'adr20']); ev['eid'] = np.arange(len(ev))
m = q.merge(ev, on='eid', suffixes=('', '_ev')); assert (m.trade_date == m.trade_date_ev).all(); m = m[m.trade_date <= LAST]
E = pd.read_parquet('scratch/tape_burst/standout_events.parquet', columns=['segment', 'date', 'sec']); E['date'] = pd.to_datetime(E.date)
E = E[E.date.isin(set(m.trade_date))].copy()
E['ts'] = (E.date - pd.Timedelta(days=1) + pd.Timedelta(hours=18)).dt.tz_localize('America/New_York') + pd.to_timedelta(E.sec, unit='s')
st = pd.read_parquet(f'{SM}/stitched_1m_NQ.parquet', columns=['contract', 'high', 'low', 'trade_date']); st = st[st.trade_date.isin(set(E.date))]
rows = []
for d, g in E.groupby('date'):
    sc = BIL.BreakScorer(str(d.date())); md = m[m.trade_date == d].sort_values('decision_ts'); sd = st[st.trade_date == d]
    if not len(md) or not len(sd): continue
    sd = sd[sd.contract == md.contract.iloc[-1]]; dts = pd.DatetimeIndex(md.decision_ts).tz_convert('America/New_York')
    p = np.array([ (sc.score(r.bar_ts, r.decision_ts, r.close, r.adr20, r.pred_model, sd).get('p') or np.nan) for r in md.itertuples()])
    seg_win = {'cash': (pd.Timedelta(hours=15, minutes=30), pd.Timedelta(hours=22)), 'overnight': (pd.Timedelta(hours=0), pd.Timedelta(hours=15, minutes=30))}
    for e in g.itertuples():
        kind = 'cash' if str(e.segment).lower().startswith('c') else 'overnight'
        a, b = seg_win[kind]; s0 = d - pd.Timedelta(days=1) + pd.Timedelta(hours=18)
        times = [('burst', e.ts)]
        for _ in range(3):                                   # placebo: random time in the same segment, same day, >= 30 min from any burst
            for _try in range(20):
                t = (s0 + a + (b - a) * rng.random()).tz_localize('America/New_York')
                if (abs(g.ts - t) > pd.Timedelta(minutes=30)).all(): times.append(('placebo', t)); break
        for lab, t in times:
            before = np.where(dts < t)[0]; after = np.where(dts >= t)[0]
            rec = dict(kind=kind, lab=lab, date=d, year=d.year)
            rec['min_to_next'] = (dts[after[0]] - t).total_seconds() / 60 if len(after) else np.nan
            rec['pts_next30'] = int(((dts >= t) & (dts < t + pd.Timedelta(minutes=30))).sum())
            rec['pts_prev60'] = int(((dts < t) & (dts >= t - pd.Timedelta(minutes=60))).sum())
            rec['brk_before'] = p[before[-1]] if len(before) and dts[before[-1]] >= t - pd.Timedelta(minutes=60) else np.nan
            w = after[dts[after] < t + pd.Timedelta(minutes=30)] if len(after) else after
            rec['brk_after'] = p[w[-1]] if len(w) else np.nan
            b60 = np.where((dts < t - pd.Timedelta(minutes=45)) & (dts >= t - pd.Timedelta(minutes=120)))[0]
            rec['brk_60before'] = p[b60[-1]] if len(b60) else np.nan
            rows.append(rec)
R = pd.DataFrame(rows); R.to_parquet('scratch/tape_burst/brk_around_bursts.parquet')
R['chg_after'] = R.brk_after - R.brk_before; R['chg_before'] = R.brk_before - R.brk_60before
out = {}
for (k, lab), x in R.groupby(['kind', 'lab']):
    out[f'{k}/{lab}'] = dict(n=len(x), days=x.date.nunique(), med_min_to_next=round(x.min_to_next.median(), 1), share_update_5min=round((x.min_to_next <= 5).mean(), 3),
        share_update_10min=round((x.min_to_next <= 10).mean(), 3), pts_next30=round(x.pts_next30.mean(), 2), pts_prev60=round(x.pts_prev60.mean(), 2),
        brk_before=round(x.brk_before.mean(), 3), chg_after_mean=round(x.chg_after.mean(), 3), chg_after_abs=round(x.chg_after.abs().mean(), 3),
        share_up_after=round((x.chg_after > 0.02).mean(), 3), share_down_after=round((x.chg_after < -0.02).mean(), 3),
        chg_before_mean=round(x.chg_before.mean(), 3), chg_before_abs=round(x.chg_before.abs().mean(), 3), n_with_brk=int(x.chg_after.notna().sum()))
json.dump(out, open('scratch/tape_burst/brk_around_bursts.json', 'w'), indent=1); print(json.dumps(out, indent=1))
