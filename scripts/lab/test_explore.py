"""Tests for the Research Lab Factor Explorer engine (P4). No rule is scored on real data here (no look): real-data checks are
structural (windows, decision clocks, causality of every factor's source time); scoring is checked on synthetic data.
Usage: scratch/.venv/bin/python -I scripts/lab/test_explore.py"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
sys.path.insert(0, HERE)
import explore_engine as E  # noqa: E402
import explore_stats as S  # noqa: E402

ok = 0
dec = E.decisions('NQ')
# 1. only EXPLORE dates, never the sealed year or the vault
assert dec.trade_date.min() >= pd.Timestamp('2016-09-09') and dec.trade_date.max() <= pd.Timestamp('2025-05-16'); ok += 1
# 2. decision clocks: RTH 10:00 ET, Globex 18:00 ET (the evening before the trade date)
et = dec.decision_utc.dt.tz_convert(E.TZ)
assert (et[dec.session == 'RTH'].dt.hour == 10).all() and (et[dec.session == 'GLOBEX'].dt.hour == 18).all(); ok += 1
g = dec[dec.session == 'GLOBEX']
assert (g.decision_utc.dt.tz_convert(E.TZ).dt.normalize().dt.tz_localize(None) < g.trade_date).all(); ok += 1
# 3. causality: every as-of source row used is known at or before its decision (merge_asof backward on known times)
iv = E._iv('VIX')
m = pd.merge_asof(dec[['decision_utc']].sort_values('decision_utc'), iv[['t']].assign(tt=iv.t).rename(columns={'t': 'decision_utc'}),
                  on='decision_utc', direction='backward')
assert (m.tt.dropna() <= m.decision_utc[m.tt.notna()]).all(); ok += 1
rth = dec[dec.session == 'RTH']
vix_src_day = m.set_index('decision_utc').tt.reindex(rth.decision_utc).dt.tz_convert(E.TZ).dt.normalize().dt.tz_localize(None).to_numpy()
assert (vix_src_day < rth.trade_date.to_numpy()).all(), 'an RTH decision used the same day VIX close'; ok += 1
va = E.tbl('va_4h'); va = va[va.root == 'NQ']
v = E._asof(dec, va.assign(t=pd.to_datetime(va.known_at_utc, utc=True), kt=pd.to_datetime(va.known_at_utc, utc=True)), 't', 'kt')
assert (v.dropna() <= dec.decision_utc[v.notna()]).all(); ok += 1
# 4. buckets are past-only: changing a LATER value never changes an earlier label
vals, kind = E.factor_values('vix_level', 'NQ', dec)
b1 = E.bucketize(vals, kind, dec)
v2 = vals.copy(); cut = dec.index[dec.session == 'RTH'][1500]; v2.loc[dec.index > cut] = 999.0
b2 = E.bucketize(v2, kind, dec)
assert b1.loc[:cut].equals(b2.loc[:cut]); ok += 1
# 5. blind mask: a masked factor has no value on/after its stream start (synthetic decisions spanning the start)
import factor_guard as FG  # noqa: E402
f = FG.resolve([{'id': 'z', 'blindStream': 's'}], [{'key': 's', 'since': '2020-01-01'}])['z']
d5 = pd.DataFrame({'trade_date': pd.to_datetime(['2019-12-31', '2020-01-01', '2020-06-01']), 'x': [1.0, 2.0, 3.0]})
FG.mask(d5, f, 'trade_date', ['x']); assert d5.x.isna().tolist() == [False, True, True]; ok += 1
# 6. scoring on synthetic data: a planted edge is found, a pure-noise factor is not WORTH TESTING, long/short excess mirror
rng = np.random.default_rng(7); n = 1500
syn = pd.DataFrame({'trade_date': pd.bdate_range('2016-01-01', periods=n), 'adr': 100.0, 'pts': rng.normal(0, 30, n)})
syn['year'] = syn.trade_date.dt.year
syn['period'] = syn.year.astype(str)
lab = np.where(rng.random(n) < 1 / 3, 'Low third', np.where(rng.random(n) < 0.5, 'Middle third', 'High third'))
syn['bucket'] = lab
syn.loc[syn.bucket == 'High third', 'pts'] += 12.0            # planted: +0.12 R
syn['r'] = syn.pts / syn.adr
cost = {'cost_pts': 1.0, 'usd_per_point': 2.0, 'cost_usd': 2.0}
hi_l = S.rule_stats(syn, 'High third', 1, cost, n_trials=50)
hi_s = S.rule_stats(syn, 'High third', -1, cost, n_trials=50)
assert hi_l['verdict'] == 'WORTH TESTING' and hi_l['placebo_p'] < 0.01, hi_l['verdict']; ok += 1
assert abs(hi_l['edge_over_random_r'] + hi_s['edge_over_random_r']) < 1e-9 and hi_s['verdict'] == 'NO EDGE'; ok += 1
lo = S.rule_stats(syn, 'Low third', 1, cost, n_trials=2000)
assert lo['verdict'] != 'WORTH TESTING'; ok += 1
few = S.rule_stats(syn.head(20), 'High third', 1, cost, n_trials=50)
assert few['tier'] == 'HIDDEN' and few['verdict'] == 'TOO FEW TRADES' and 'net_r' not in few; ok += 1
# 7. the store's lean has no sealed row and nothing at or after the blind forward log's first block
lt = E.tbl('lean_4h')
assert not (lt.win == 'SEALED').any(); ok += 1
for r in ('NQ', 'ES'):
    fw = pd.read_parquet(os.path.join(HERE, '..', '..', 'scratch', 'stat_model', 'htf_dir', 'forward', f'{r}_forward_log.parquet'), columns=['decision_ts'])
    assert lt[lt.root == r].decision_ts.max() < pd.to_datetime(fw.decision_ts, utc=True).min(), f'{r}: forward lean rows in the store'
ok += 1
# 8. setups domain: only real cluster-primary LIVE-filled fires, no blind fire, RECENT only; the blind lean mask holds on fires
fd = E.fire_decisions('ALL')
fs = E.tbl('fires').set_index('id').loc[fd.id]
assert fs.is_cluster_primary.astype(bool).all() and not fs.blind.astype(bool).any() and (fs.win == 'RECENT').all(); ok += 1
assert fs.filled_LIVE.astype(bool).all() and fs.origin_status.isin(['ACTIVE', 'SHADOW']).all(); ok += 1
lv, _ = E.factor_values('daily_lean', 'NQ', fd)
import factor_guard as FG2  # noqa: E402
mf = FG2.load_factors()['daily_lean']['mask_from']
dec_l, _, _ = E.build('NQ', 'daily_lean', 'setups_recent', 'ALL')
assert dec_l.factor_value[dec_l.trade_date >= pd.Timestamp(mf)].isna().all(); ok += 1
# 9. setups scoring on synthetic fires: a planted filter is found against random subsets; the confound halves are used
fx = syn.assign(after_confound=np.arange(n) >= n // 2)
hi = S.rule_stats(fx, 'High third', 1, {'cost_pts': 0.0, 'usd_per_point': 1.0, 'cost_usd': 0.0}, n_trials=50,
                  halves=fx.after_confound.to_numpy(), halves_label=('before 10-12', 'after 10-12'), random_label='a random set of the same fires')
assert hi['verdict'] == 'WORTH TESTING' and hi['halves_label'] == ['before 10-12', 'after 10-12'] and 'random set' in hi['why']; ok += 1
# 10. reference ranking is past-only: a reference reading ON / AFTER a row's date never changes that row's label
rdates = pd.bdate_range('2025-01-01', periods=300).to_numpy(); rvals = np.linspace(10, 40, 300)
rows = pd.DataFrame({'trade_date': pd.to_datetime([rdates[100], rdates[200], rdates[299]])})
vv = pd.Series([25.0, 25.0, 25.0], index=rows.index)
l1 = E.bucketize_vs_reference(vv, rows, rdates, rvals.copy())
rv2 = rvals.copy(); rv2[200:] = 0.0
l2 = E.bucketize_vs_reference(vv, rows, rdates, rv2)
assert l1.iloc[0] == l2.iloc[0] and l1.iloc[1] == l2.iloc[1] and l1.iloc[0] == 'High third'; ok += 1
# 11. Swing10: the store holds no forward tag and nothing on/after the stream start; the factor labels only tagged fires
sw = E.tbl('swing10_tags')
mf10 = FG2.load_factors()['swing10_tag']['mask_from']
assert len(sw) and pd.to_datetime(sw.trade_date).max() < pd.Timestamp(mf10); ok += 1
import explore_run as RUN  # noqa: E402
try:
    RUN.run('NQ', 'swing10_tag', 'setups_recent', log=False); raise AssertionError('swing10_tag must stay closed until B7 is read')
except E.Unavailable:
    pass
dsw, _, _ = E.build('NQ', 'swing10_tag', 'setups_recent', 'ALL')
assert set(dsw.bucket.dropna().unique()) <= {'Outside the opening hour', 'Tight wall, opening hour', 'Wide wall, opening hour'}
assert dsw.bucket[dsw.trade_date >= pd.Timestamp(mf10)].isna().all(); ok += 1
# 12. top-5 share is per DAY and never shows a runaway percentage
d12 = pd.DataFrame({'trade_date': pd.to_datetime(['2026-01-0%d' % (1 + i // 4) for i in range(36)]), 'period': '2026-01',
                    'bucket': 'High third', 'adr': 1.0})
d12['pts'] = [1.0] * 35 + [-34.0]; d12['r'] = d12.pts
x12 = S.rule_stats(d12, 'High third', 1, {'cost_pts': 0.0, 'usd_per_point': 1.0, 'cost_usd': 0.0}, n_trials=1)
assert x12['top5_share'] is not None and any('more than the whole total' in g for g in x12['grey_reasons']); ok += 1
print(f'[test_explore] {ok} checks passed')
