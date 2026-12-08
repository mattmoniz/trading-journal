"""Gold / crude oil stage A (data check), stage B (size of moves against cost). No direction, no trades, no forward returns.
Brief: scripts/gold_crude/BRIEF_sonnet_stage_ab_20261208.md. Stages: selftest | a | b | report (report only re-renders the .md from the .json).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_ab.py <stage>
Reads nothing dated after 2025-05-16. Trade date = 18:00 ET to 17:00 ET; 'off' = minutes since 18:00 ET wall clock (0..1379 inside a trade date)."""
import json, os, sys
import numpy as np, pandas as pd
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SC, ET, CUT = f'{REPO}/scratch/stat_model', 'America/New_York', pd.Timestamp('2025-05-16')
OUT = f'{REPO}/reports/gold_crude_stage_ab_2026-12-08'
SPEC = json.load(open(f'{REPO}/scripts/quant/contract_specs.json'))
PER = [('2011-2014', 2011, 2014), ('2015-2018', 2015, 2018), ('2019-2022', 2019, 2022), ('2023-2025', 2023, 2025)]
TFS, END = [5, 15, 30, 60, 240], 1380
SETTLE = {'GC': 13 * 60 + 30, 'CL': 14 * 60 + 30}  # wall minute-of-day of the settlement minute


def off(h, m): return (h * 60 + m - 1080) % 1440
BL = {'GC': [('asia', 0), ('europe', off(3, 0)), ('pit', off(8, 20)), ('after', off(13, 30))],
      'CL': [('asia', 0), ('europe', off(3, 0)), ('pre_pit', off(8, 20)), ('pit', off(9, 0)), ('after', off(14, 30))],
      'NQ': [('asia', 0), ('europe', off(3, 0)), ('pre_pit', off(8, 20)), ('pit', off(9, 30)), ('after', off(16, 0))]}


def spec(root):
    m = SPEC['roots']['NQ'] if root == 'NQ' else SPEC['outside_panel_specs'][root]
    mi, fee = m['micro'], m['prop_lucid']['fee_per_side_usd']
    tu = mi.get('tick_usd', mi['tick'] * mi['usd_per_point'])
    cost = 2 * tu + 2 * fee  # ASSUMPTION: round trip = 2 ticks (1 spread + 1 slippage) + fee both sides
    return dict(tick=mi['tick'], usd=mi['usd_per_point'], tick_usd=tu, fee_side=fee, cost=cost, levels=[cost, 3.0] if root == 'NQ' else [cost, 6.0, 9.0])


def clock(idx):
    e = idx.tz_convert(ET); w = (e.hour * 60 + e.minute).to_numpy(); return w, (w - 1080) % 1440


def groups(key, o, h, l, c):
    """Consecutive-run aggregation (key must be non-decreasing): open first, high max, low min, close last."""
    key = np.asarray(key); assert (np.diff(key) >= 0).all(), 'key not sorted'
    st = np.r_[0, np.flatnonzero(np.diff(key)) + 1]; en = np.r_[st[1:] - 1, len(key) - 1]
    return pd.DataFrame({'key': key[st], 'o': o[st], 'h': np.maximum.reduceat(h, st), 'l': np.minimum.reduceat(l, st), 'c': c[en]})


def block_ids(root, offs): return np.searchsorted([b[1] for b in BL[root]], offs, side='right') - 1


def R(x):
    if isinstance(x, pd.Series): x = x.to_frame()
    if not isinstance(x.index, pd.RangeIndex): x = x.reset_index()
    for c in x.columns:
        if str(x[c].dtype).startswith('datetime'): x[c] = x[c].dt.strftime('%Y-%m-%d')
    return json.loads(x.to_json(orient='records'))


def load(root, cols):
    d = pd.read_parquet(f'{SC}/stitched_1m_{root}.parquet', columns=cols + ['trade_date'], filters=[('trade_date', '<=', CUT)])
    print(root, 'stitched bars', len(d), 'trade_date', d.trade_date.min().date(), d.trade_date.max().date(), flush=True)
    assert d.trade_date.max() <= CUT; return d


def sessions(root, d):
    r = pd.read_parquet(f'{SC}/roll_{root}.parquet', filters=[('trade_date', '<=', CUT)])
    print(root, 'roll file', len(r), r.trade_date.min().date(), r.trade_date.max().date(), flush=True)
    r['year'] = r.trade_date.dt.year; r['bars'] = r.trade_date.map(d.trade_date.value_counts()).fillna(0).astype(int)
    r['med'] = r.groupby('year').bars.transform('median'); r['low_bars'] = r.bars < r.med / 2
    r['usable'] = ~r.thin_front & r.front_has_bars & ~r.roll & ~r.low_bars; return r


def stage_a(root):
    sp = spec(root); d = load(root, ['open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'contract'])
    r = sessions(root, d); w, of = clock(d.index); tdi = d.trade_date.to_numpy('datetime64[D]').astype(np.int64); yr = d.trade_date.dt.year.to_numpy()
    o, h, l, c = (d[k].to_numpy() for k in ('open', 'high', 'low', 'close')); res = {'spec': sp}
    g = r.groupby('year')
    ys = pd.DataFrame({'sessions': g.size(), 'rolls': g['roll'].sum(), 'thin_front': g['thin_front'].sum(), 'no_front_bars': (~r.front_has_bars).groupby(r.year).sum(),
                       'median_bars': g.bars.median(), 'below_half_median': g.low_bars.sum(), 'usable': g.usable.sum()})
    res['first_last'] = dict(bars_first=str(d.trade_date.min().date()), bars_last=str(d.trade_date.max().date()), roll_first=str(r.trade_date.min().date()), roll_last=str(r.trade_date.max().date()),
                             sessions=len(r), usable=int(r.usable.sum()), bars_stamped_17_to_18_ET=int((of >= END).sum()))
    res['worst15_sessions'] = R(r.assign(ratio=r.bars / r.med).nsmallest(15, 'ratio')[['trade_date', 'contract', 'bars', 'med', 'ratio']].reset_index(drop=True))
    um = d.index.as_unit('ns').asi8 // 60_000_000_000; gap = np.diff(um) - 1; i = np.flatnonzero((tdi[1:] == tdi[:-1]) & (gap > 30))
    gd = pd.DataFrame({'year': yr[i], 'missing_min': gap[i], 'from_et': d.index[i].tz_convert(ET).strftime('%Y-%m-%d %H:%M'), 'to_et': d.index[i + 1].tz_convert(ET).strftime('%Y-%m-%d %H:%M')})
    ys['gaps_over_30min'] = gd.groupby('year').size(); res['gaps_longest15'] = R(gd.nlargest(15, 'missing_min').reset_index(drop=True))
    ccode = pd.factorize(d.contract)[0]; badm = (h < l) | (o > h) | (o < l) | (c > h) | (c < l) | (o <= 0) | (h <= 0) | (l <= 0) | (c <= 0)
    bd = d[badm].assign(et=d.index[badm].tz_convert(ET).strftime('%Y-%m-%d %H:%M'))[['et', 'contract', 'open', 'high', 'low', 'close', 'volume']]
    res['bad_price_bars'] = dict(n=int(badm.sum()), per_year=R(pd.Series(yr[badm]).value_counts().sort_index().rename('n')), rows_first100=R(bd.head(100).reset_index(drop=True)))
    s = np.diff(c); same = (tdi[1:] == tdi[:-1]) & (ccode[1:] == ccode[:-1]); m = pd.Series(np.where(same, np.abs(s), np.nan))
    med = m.rolling(1000, min_periods=200).median().shift(1).to_numpy(); ratio = m.to_numpy() / np.maximum(med, sp['tick'])  # denominator floored at one tick
    j = np.flatnonzero(ratio > 25); nxt = np.where(j + 1 < len(s), s[np.minimum(j + 1, len(s) - 1)], 0.0); okn = same[np.minimum(j + 1, len(s) - 1)] & (j + 1 < len(s))
    rev = okn & (np.sign(nxt) == -np.sign(s[j])) & (np.abs(nxt) > 0.5 * np.abs(s[j]))
    jd = pd.DataFrame({'year': yr[j + 1], 'bar_et': d.index[j + 1].tz_convert(ET).strftime('%Y-%m-%d %H:%M'), 'move': s[j], 'ratio_to_median': ratio[j], 'next_bar_reverses_over_half': rev})
    ys['moves_over_25x'] = jd.groupby('year').size(); ys['moves_over_25x_reversed'] = jd[jd.next_bar_reverses_over_half].groupby('year').size()
    res['big_moves_top20'] = R(jd.nlargest(20, 'ratio_to_median').reset_index(drop=True)); res['big_moves_total'] = len(jd)
    vol = d.volume.to_numpy(); ba = d.bid_volume.to_numpy() + d.ask_volume.to_numpy(); t = pd.DataFrame({'y': yr, 'v': vol, 'vm': np.where(ba == vol, vol, 0), 'z': (ba == 0) & (vol > 0)})
    gg = t.groupby('y'); ys['vol_share_bid_ask_matches'] = gg.vm.sum() / gg.v.sum(); ys['bars_zero_bidask_with_volume'] = gg.z.mean()
    pr = pd.cut(pd.Series(yr), [2010, 2014, 2018, 2022, 3000], labels=[p[0] for p in PER]); sl = w // 30
    res['volume_share_by_half_hour_ET'] = R(pd.DataFrame({k: pd.Series(vol[(pr == k).to_numpy()]).groupby(sl[(pr == k).to_numpy()]).sum() / vol[(pr == k).to_numpy()].sum() for k in pr.cat.categories}).rename_axis('slot_start_ET_half_hour_index'))
    us = r.trade_date[r.usable]; um_ = d.trade_date.isin(us).to_numpy() & (of < END); bid = block_ids(root, of[um_]); nb = len(BL[root]); ln = np.diff([b[1] for b in BL[root]] + [END])
    cnt = pd.crosstab(yr[um_], bid).reindex(columns=range(nb), fill_value=0); ns = ys.usable.reindex(cnt.index)
    res['empty_minute_share_by_block_year'] = R(pd.DataFrame({BL[root][k][0]: 1 - cnt[k] / (ns * ln[k]) for k in range(nb)}).rename_axis('year'))
    cl = pd.DataFrame({'td': d.trade_date.to_numpy(), 'w': w, 'c': c}); at = lambda mm: cl[cl.w == mm].drop_duplicates('td', keep='last').set_index('td').c
    f1659 = at(1019); sr = []
    for lab, sm in (('settle_minute_bar', SETTLE[root]), ('minute_before_settle_bar', SETTLE[root] - 1)):
        x = pd.concat([f1659, at(sm)], axis=1, keys=['a', 'b']).dropna(); dt_ = (x.a - x.b).abs() / sp['tick']
        sr.append(pd.DataFrame({'variant': lab, 'n': dt_.groupby(dt_.index.year).size(), 'median_ticks': dt_.groupby(dt_.index.year).median(), 'p90_ticks': dt_.groupby(dt_.index.year).quantile(.9)}).rename_axis('year').reset_index())
    res['close_1659_vs_settlement_ticks'] = R(pd.concat(sr)); res['settle_note'] = 'bar stamped AT the settlement minute (brief literal) and the bar stamped one minute earlier; close of that bar; 16:59 bar close'
    ck = {}; cutoff = lambda T: (T - pd.Timedelta(days=1)).tz_localize(ET).replace(hour=18).tz_convert('UTC')

    def last_px(con, T):
        if con not in ck:
            ck[con] = pd.read_parquet(f'{SC}/bars_1m/{con}.parquet', columns=['close'], filters=[('ts_utc', '<=', CUT.tz_localize('UTC') + pd.Timedelta(days=1))])
            print(' ', con, 'bars_1m', ck[con].index.min(), ck[con].index.max(), flush=True)
        x = ck[con].close[ck[con].index < cutoff(T)]
        return (x.iloc[-1], x.index[-1]) if len(x) else (np.nan, None)
    rj = []; rr = r.reset_index(drop=True)
    for k in np.flatnonzero(rr.roll.to_numpy() & (np.arange(len(rr)) > 0)):
        T, new, old = rr.trade_date[k], rr.contract[k], rr.contract[k - 1]; pn, tn = last_px(new, T); po, to = last_px(old, T)
        rj.append(dict(trade_date=str(T.date()), year=T.year, old=old, new=new, new_last=pn, old_last=po, jump_pts=pn - po, jump_ticks=(pn - po) / sp['tick'], new_last_ts=str(tn), old_last_ts=str(to))); ck = {q: v for q, v in ck.items() if q in (new,)}
    rjd = pd.DataFrame(rj); res['roll_jumps_all'] = rj; res['roll_jumps_by_year'] = R(rjd.assign(a=rjd.jump_ticks.abs()).groupby('year').agg(n=('a', 'size'), median_abs_ticks=('a', 'median'), largest_abs_ticks=('a', 'max'), median_abs_pts=('jump_pts', lambda x: x.abs().median()), largest_abs_pts=('jump_pts', lambda x: x.abs().max())))
    cr = []
    for con in r.contract.unique():
        mj = json.load(open(f'{SC}/bars_1m/{con}.meta.json')); b = pd.read_parquet(f'{SC}/bars_1m/{con}.parquet', columns=['volume', 'bid_volume', 'ask_volume'], filters=[('ts_utc', '<=', CUT.tz_localize('UTC') + pd.Timedelta(days=1))])
        cr.append(dict(contract=con, records=mj.get('records'), non_tick_records=mj.get('non_tick_records'), non_tick_share=(mj.get('non_tick_records') or 0) / max(mj.get('records') or 1, 1), bidask_over_volume=(b.bid_volume.sum() + b.ask_volume.sum()) / max(b.volume.sum(), 1), bars=len(b)))
    cd = pd.DataFrame(cr); cd['off'] = (cd.non_tick_records.fillna(1) > 0) | ((cd.bidask_over_volume - 1).abs() > 0.001); res['contracts_all'] = R(cd); res['contracts_off'] = R(cd[cd.off].reset_index(drop=True))
    cm = dict(zip(cd.contract, ~cd.off)); ys['share_sessions_on_clean_contract'] = r.assign(k=r.contract.map(cm).astype(float)).groupby('year').k.mean(); res['by_year'] = R(ys); return res


def make_frames(root, t, of, o, h, l, c):
    """Per-unit frames (td in days, rng, mv) from usable-session bars: clock-aligned bins, session blocks, day. A bin never spans two trade dates."""
    bs = BL[root]; ps = [b[1] for b in bs if b[0] == 'pit'][0]; pe = bs[[b[0] for b in bs].index('pit') + 1][1] if bs[-1][0] != 'pit' else END; fr = []; half = None
    for tf in TFS:
        g = groups(t * 2048 + of // tf, o, h, l, c); b = g.key % 2048; f = pd.DataFrame({'td': g.key // 2048, 'rng': g.h - g.l, 'mv': (g.c - g.o).abs(), 'so': b * tf})[(b + 1) * tf <= END]
        fr.append((f'{tf}m', 'all', f))
        if tf <= 60: fr.append((f'{tf}m', 'pit', f[(f.so >= ps) & (f.so + tf <= pe)]))
        if tf == 30: half = f
    bid = block_ids(root, of); g = groups(t * 16 + bid, o, h, l, c); f = pd.DataFrame({'td': g.key // 16, 'blk': g.key % 16, 'rng': g.h - g.l, 'mv': (g.c - g.o).abs()})
    for k, b in enumerate(bs): fr.append((b[0], 'block', f[f.blk == k]))
    g = groups(t, o, h, l, c); fr.append(('day', 'all', pd.DataFrame({'td': g.key, 'rng': g.h - g.l, 'mv': (g.c - g.o).abs()}))); return fr, half, g


def weekly(g, r):
    """g = per-usable-day frame (key = day int). Weeks: Mon-Fri trade dates of one ISO week, >=3 usable days, no roll session in the week."""
    iso = lambda dts: (lambda i: (i.year * 100 + i.week).to_numpy())(pd.DatetimeIndex(dts).isocalendar())
    bad = set(iso(pd.DatetimeIndex(r.trade_date[r['roll'] & (r.trade_date.dt.dayofweek < 5)]))); dts = pd.DatetimeIndex(pd.to_datetime(g.key, unit='D')); g = g.assign(wk=iso(dts))[(dts.dayofweek < 5) & ~pd.Series(iso(dts)).isin(bad).to_numpy()]
    w = g.groupby('wk').agg(td=('key', 'min'), o=('o', 'first'), h=('h', 'max'), l=('l', 'min'), c=('c', 'last'), n=('key', 'size')); w = w[w.n >= 3]
    return pd.DataFrame({'td': w.td, 'rng': w.h - w.l, 'mv': (w.c - w.o).abs()})


def summarize(fr, sp, adr20, root):
    rows = []; vs = ['all'] + (['ex_2020_03_to_05'] if root == 'CL' else [])
    for label, scope, f in fr:
        f = f.assign(date=pd.to_datetime(f.td, unit='D')); f['share'] = f.rng.to_numpy() / adr20.reindex(f.date).to_numpy()
        for v in vs:
            g = f if v == 'all' else f[~f.date.between('2020-03-01', '2020-05-31')]
            for pn, y0, y1 in PER:
                x = g[(g.date.dt.year >= y0) & (g.date.dt.year <= y1)]
                if len(x) == 0: continue
                q = x.rng.quantile([.25, .5, .75]).to_numpy(); sh = x.share.dropna().quantile([.25, .5, .75]).to_numpy() if x.share.notna().any() else [np.nan] * 3
                row = dict(unit=label, scope=scope, period=pn, variant=v, n=len(x), rng_p25=q[0], rng_p50=q[1], rng_p75=q[2], absmv_med=x.mv.median(), rng_usd_p50=q[1] * sp['usd'], absmv_usd_med=x.mv.median() * sp['usd'],
                           adr20_share_p25=sh[0], adr20_share_p50=sh[1], adr20_share_p75=sh[2])
                for k, cst in enumerate(sp['levels']): row[f'rng_over_cost{k}'] = row['rng_usd_p50'] / cst; row[f'absmv_over_cost{k}'] = row['absmv_usd_med'] / cst
                rows.append(row)
    return rows


def stage_b(root):
    sp = spec(root); d = load(root, ['open', 'high', 'low', 'close']); r = sessions(root, d); w, of = clock(d.index)
    tdi = d.trade_date.to_numpy('datetime64[D]').astype(np.int64); o, h, l, c = (d[k].to_numpy() for k in ('open', 'high', 'low', 'close'))
    ga = groups(tdi, o, h, l, c); adr20 = pd.Series((ga.h - ga.l).to_numpy(), index=pd.to_datetime(ga.key, unit='D')).rolling(20).mean().shift(1)  # trailing 20 trade dates, excludes today
    uk = r.trade_date[r.usable].to_numpy('datetime64[D]').astype(np.int64); sel = np.isin(tdi, uk) & (of < END) & (tdi >= np.datetime64('2011-01-01', 'D').astype(np.int64))
    fr, half, gd = make_frames(root, tdi[sel], of[sel], o[sel], h[sel], l[sel], c[sel]); fr.append(('week', 'all', weekly(gd, r)))
    rows = summarize(fr, sp, adr20, root); hf = half.assign(date=pd.to_datetime(half.td, unit='D'), slot=((1080 + half.so) % 1440) // 30); hr = []
    for pn, y0, y1 in (PER[1], PER[3]):
        x = hf[(hf.date.dt.year >= y0) & (hf.date.dt.year <= y1)]; hr.append(pd.DataFrame({f'rng_p50_{pn}': x.groupby('slot').rng.median(), f'n_{pn}': x.groupby('slot').size()}))
    hh = pd.concat(hr, axis=1).rename_axis('slot_ET_half_hour_index'); hh['slot_start_ET'] = [f'{s // 2:02d}:{30 * (s % 2):02d}' for s in hh.index]
    print(root, 'stage b rows', len(rows), flush=True)
    return dict(spec=sp, usable_sessions_used=int(sel.any() and len(np.unique(tdi[sel]))), rows=rows, half_hour_median_30m_range_points=R(hh), notes='NQ from file start 2016-09-09; bins with no bar are absent (small upward bias in thin hours)')


def selftest():
    ok = []
    def chk(name, cond): ok.append(bool(cond)); print(('PASS ' if cond else 'FAIL ') + name, flush=True)
    ix = pd.DatetimeIndex(['2013-01-15 23:00', '2013-07-15 22:00', '2013-01-16 17:00', '2013-01-16 21:59'], tz='UTC'); w, of = clock(ix)
    chk('clock: 18:00 ET is offset 0 in winter and summer; 12:00 ET is offset 1080; 16:59 ET is 1379', list(of) == [0, 0, 1080, 1379])
    chk('blocks: GC pit starts 08:20, CL pre_pit 08:20-09:00 then pit, NQ pit 09:30',
        list(block_ids('GC', [off(8, 19), off(8, 20)])) == [1, 2] and list(block_ids('CL', [off(8, 59), off(9, 0)])) == [2, 3] and list(block_ids('NQ', [off(9, 29), off(9, 30), off(16, 0)])) == [2, 3, 4])
    s = spec('GC'), spec('CL'), spec('NQ'); chk('cost line read from specs: MGC 3.6, MCL 3.0, MNQ 2.0', [round(x['cost'], 6) for x in s] == [3.6, 3.0, 2.0])
    rng = np.random.default_rng(1); n = 1380; t = np.r_[np.full(n, 100), np.full(n, 101)]; of2 = np.r_[np.arange(n), np.arange(n)]
    c = np.cumsum(rng.normal(size=2 * n)) + 100; o = np.r_[c[0], c[:-1]]; h = np.maximum(o, c) + rng.random(2 * n); l = np.minimum(o, c) - rng.random(2 * n)
    fr, half, gd = make_frames('GC', t, of2, o, h, l, c); f30 = [f for lab, sc, f in fr if lab == '30m' and sc == 'all'][0]; f240 = [f for lab, sc, f in fr if lab == '240m' and sc == 'all'][0]
    chk('30m bin 0 of day 100 matches brute force; 46 bins a day', abs(f30.rng.iloc[0] - (h[:30].max() - l[:30].min())) < 1e-12 and abs(f30.mv.iloc[0] - abs(c[29] - o[0])) < 1e-12 and (f30.td == 100).sum() == 46)
    chk('240m: partial last bin dropped (5 per day), no bin spans two trade dates', (f240.td == 100).sum() == 5 and (f240.td == 101).sum() == 5 and abs(f240[f240.td == 101].rng.iloc[0] - (h[n:n + 240].max() - l[n:n + 240].min())) < 1e-12)
    dayf = [f for lab, sc, f in fr if lab == 'day'][0]; ad = pd.Series([10.0, 20.0, 30.0], index=pd.to_datetime([99, 100, 101], unit='D')).rolling(2).mean().shift(1)
    chk('ADR20 style trailing mean excludes the current day', abs(ad.iloc[2] - 15.0) < 1e-12 and np.isnan(ad.iloc[1]) and abs(dayf.rng.iloc[0] - (h[:n].max() - l[:n].min())) < 1e-12)
    print('SELFTEST', 'PASS' if all(ok) else 'FAIL', f'{sum(ok)}/{len(ok)}'); return all(ok)


NOTES = '''Prose notes (facts and caveats only; no judgement on tradability).

- Cost line is an ASSUMPTION: round trip = 2 ticks (one spread, one slippage) + the Lucid fee both sides, all read from scripts/quant/contract_specs.json: MGC 3.60, MCL 3.00, MNQ 2.00 dollars; also shown at 6 and 9 (MNQ at 3). Ratios use median range (or median absolute open-to-close move) in dollars on one micro divided by that cost.
- Bins are aligned to the trade date start (18:00 ET); a 240-minute bin that would run past 17:00 ET is dropped; bins with no bar are absent. NQ starts 2016-09-09, so its 2015-2018 period is 2016-09 to 2018. Weeks need at least 3 usable Mon-Fri trade dates and no roll session in the ISO week.
- Pit-only rows count a bin only if it lies fully inside the block (GC 08:20-13:30, CL 09:00-14:30, NQ 09:30-16:00 ET). CL rows exist with and without 2020-03-01..2020-05-31 (variant column).
- Stage A: 2009-2010 contracts hold bar records only (no bid/ask); every GC / CL contract file for 2011 to about mid 2014 also has non_tick_records > 0 (all or most records), and bid + ask volume equals volume only from 2012 on. Contracts listed in contracts_off (non_tick_records > 0, or bid+ask / volume more than 0.001 from 1) should not feed order-flow work; the share of sessions on a clean contract is in by_year. The 0.001 and the 1,000-bar / 25x test are the worker's own listing choices.
- The big-move test uses close-to-close moves inside one trade date and one contract, denominator = trailing 1,000-bar median absolute move floored at one tick. Many large moves are legitimate news bars (08:30, 10:30 ET); the 'reversed' flag marks the possible bad prints.
- No bar has price <= 0 or high < low in the stitched front-month series, GC or CL; CL 2020-04-20 negative prices are not in the stitched series (the front month on that date was not the expiring contract).
- Settlement comparison: the bar stamped AT the settlement minute (GC 13:30, CL 14:30 ET), and the bar one minute before, each against the 16:59 bar close. Which of the two is the real settlement print is not settled by this data.
- Roll jumps compare the last bars_1m price of the new and old contract before the new session starts (18:00 ET the day before); they are the jump the stitched series hides.
'''


def fm(x):
    return '' if x is None or (isinstance(x, float) and np.isnan(x)) else (f'{x:.4g}' if isinstance(x, float) else str(x))


def tbl(rows, cols=None):
    if not rows: return '(none)\n'
    cols = cols or list(rows[0].keys()); return '\n'.join(['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)] + ['| ' + ' | '.join(fm(r.get(c)) for c in cols) + ' |' for r in rows]) + '\n'


def render(J):
    m = ['# Gold and crude oil: stage A (data check) and stage B (size of moves against cost), 2026-12-08', '', NOTES, '', 'No direction, no trades, no forward returns. Nothing dated after 2025-05-16 was read.', '']
    SKIP = ('contracts_all', 'roll_jumps_all', 'spec')
    for st in ('a', 'b'):
        for root, res in J.get(st, {}).items():
            m.append(f'## Stage {st.upper()}: {root}\n')
            if st == 'b': m.append(f"Cost line per round trip (ASSUMPTION: 2 ticks + fee both sides) and levels: {res['spec']['cost']:.2f}; levels {res['spec']['levels']}; usd/point {res['spec']['usd']}\n")
            for k, v in res.items():
                if k in SKIP or k in ('notes',): continue
                m.append(f'### {k}\n')
                if k == 'rows': m.append(tbl(v, ['unit', 'scope', 'period', 'variant', 'n', 'rng_p25', 'rng_p50', 'rng_p75', 'absmv_med', 'rng_usd_p50', 'absmv_usd_med', 'adr20_share_p25', 'adr20_share_p50', 'adr20_share_p75'] + [f'{a}{i}' for i in range(3) for a in ('rng_over_cost', 'absmv_over_cost')]))
                elif isinstance(v, list): m.append(tbl(v))
                elif isinstance(v, dict): m.append('\n'.join(f'- {a}: ' + (fm(b) if not isinstance(b, (list, dict)) else '(table below)') for a, b in v.items()) + '\n'); [m.append(tbl(b)) for b in v.values() if isinstance(b, list)]
                else: m.append(fm(v) + '\n')
    open(OUT + '.md', 'w').write('\n'.join(m))


def save(stage, root, res):
    J = json.load(open(OUT + '.json')) if os.path.exists(OUT + '.json') else {}
    J.setdefault(stage, {})[root] = res; json.dump(J, open(OUT + '.json', 'w'), default=str, allow_nan=False if False else True); render(J)


if __name__ == '__main__':
    st = sys.argv[1]
    if st == 'selftest': sys.exit(0 if selftest() else 1)
    elif st == 'report': render(json.load(open(OUT + '.json')))
    else:
        for root in (['GC', 'CL'] if st == 'a' else ['GC', 'CL', 'NQ']): save(st, root, stage_a(root) if st == 'a' else stage_b(root)); print('saved', st, root, flush=True)
