#!/usr/bin/env python3
"""Row 511 follow-up (docs/NOISE_BAND_NIGHT_PREREG_20261214.md section 9): the lead from look 1409's side-shuffle control, described. Each night's FIRST entry of the night trend rule,
traded AGAINST its side at the same fill and held to the close of the 09:29 bar (New York). After the fact, 0 counted tests, discovery nights only (2016-09..2021-12).
Everything about the rule is imported (noise_band_night -> noise_band_gold_crude -> noise_band_momentum); this file only picks the first entry, turns the side, walks stops on the minute
bars (a stop that is jumped fills at that bar's open, cv-030) and prints the frozen reading rule. Stages: selftest | describe.
Run: scripts/msm/guard.sh 1800 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/noise_band_night_first_break.py describe"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import noise_band_night as NN  # noqa: E402

GC, QV, ROOT, OUT, NB = NN.GC, NN.QV, NN.ROOT, NN.OUT, NN.NB
STOPS = (0.50, 0.75, 1.00)
FAMILY2 = CLAIM2 = 'night_first_break_20261214'; PREREG2 = 'docs/NIGHT_FIRST_BREAK_PREREG_20261214.md'      # register row 512: the frozen rule, one confirm look
RULE_STOP, SLIP = '1', 0.25                                                  # stop 1.00 of the night's 20-night range; a stopped exit pays one extra tick


def stop_exit(side, entry, dist, o, h, lo, final, slip=0.0):
    """Exit price of one trade from its entry bar on: stop at entry -/+ dist; a bar that OPENS beyond the stop fills at that open (never better than the market); else the stop price;
    never hit -> final. A stopped exit is worse by `slip` points (review item 10: no free touch fill). o / h / lo = minute arrays from the entry bar to the session end (NaN = no bar).
    Returns (exit price, stopped?)."""
    px = entry - side * dist; hit = (lo <= px) if side > 0 else (h >= px); hit = hit & np.isfinite(o)
    if not hit.any(): return final, False
    j = int(np.argmax(hit)); gap = (o[j] <= px) if side > 0 else (o[j] >= px); return (float(o[j]) if (gap and j > 0) else px) - side * slip, True


def first_entries(T):
    """The first entry of each night: the whole first ROW (review item 5: groupby().first() would fill a missing cell from a later trade)."""
    return T.sort_values(['day', 'entry_min'], kind='stable').drop_duplicates('day', keep='first').set_index('day').sort_index()


def table_from(M, g, Fm, slip=0.0):
    """Pure. One row per traded night: the first entry turned around; for each stop multiple the stopped result of a LONG and of a SHORT from the same fill (L_m / S_m, points) and the
    turned trade's own (pts_m, hit_m); fb = the entry minute has no bar (the fill fell back to the last traded price: not a tradable fill)."""
    T = GC.trades(M, g, Fm); days = g['days'][Fm['ok']]; f = first_entries(T); di = g['days'].get_indexer(f.index); assert (di >= 0).all()
    O, H, Lo = g['open'], g['high'], g['low']; rng = M.adr20(g, Fm); rows = []
    for (day, r), d in zip(f.iterrows(), di):
        k, s, e, fin = int(r.entry_min), -int(r.side), float(r.entry), float(Fm['final'][d]); h, l, o = H[d, k:], Lo[d, k:], O[d, k:]
        mae = (e - np.nanmin(l)) if s > 0 else (np.nanmax(h) - e)
        row = dict(day=day, side=s, entry_min=k, entry=e, final=fin, move=fin - e, pts=s * (fin - e), mae=max(float(mae), 0.0), rng20=float(rng[d]), fb=bool(~np.isfinite(O[d, k])))
        for m in STOPS:
            for sd, nm in ((1, 'L'), (-1, 'S')):
                x, st = stop_exit(sd, e, m * rng[d], o, h, l, fin, slip) if np.isfinite(rng[d]) else (np.nan, False); row[f'{nm}_{m:g}'] = sd * (x - e)
                if sd == s: row[f'pts_{m:g}'], row[f'hit_{m:g}'] = sd * (x - e), st
        rows.append(row)
    return pd.DataFrame(rows).set_index('day'), days


def table(root, lo, hi, half, share, keep_from=None, slip=0.0):
    """Loader wrapper of table_from. Returns (frame indexed by night, all tested nights, M, spec)."""
    M, g, Fm, Fg, sp, keep, ndrop = NN.prepare(root, lo, hi, half, share, keep_from); X, days = table_from(M, g, Fm, slip); return X, days, M, sp


def nightly(pts, days, sp, cost=None):
    """Dollars a night over ALL tested nights (0 on a night without a trade)."""
    return (pts * sp['usd'] - (sp['cost'] if cost is None else cost)).reindex(days).fillna(0.0)


def second_route(root, X):
    """The entry fill and the 09:29 close re-read straight from the bar file by timestamp (no frame / grid code). Returns (entries compared, entries equal, finals compared, finals equal)."""
    d = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', f'stitched_1m_{root}.parquet'), columns=['open', 'close', 'trade_date'],
                        filters=[('trade_date', '>=', X.index.min()), ('trade_date', '<=', X.index.max())]); assert pd.to_datetime(d.trade_date).max() <= NN.CUT
    ts = pd.DatetimeIndex(d.index); ts = (ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')).tz_convert(NN.NY); d = d.assign(mn=ts.hour * 60 + ts.minute, td=pd.to_datetime(d.trade_date).to_numpy())
    d['sm'] = (d.mn - NN.T0) % 1440; n = d[d.sm < 930]; op = n.set_index(['td', 'sm']).open; last = n.sort_values('sm').groupby('td').close.last()
    ke = [(day, int(k)) for day, k in zip(X.index, X.entry_min) if (day, int(k)) in op.index]; eq_e = sum(abs(float(op[k]) - float(X.entry[k[0]])) < 0.126 for k in ke)
    kf = [day for day in X.index if day in last.index]; eq_f = sum(abs(float(last[day]) - float(X.final[day])) < 0.126 for day in kf); return len(ke), int(eq_e), len(kf), int(eq_f)


def describe_one(root, share):
    X, days, M, sp = table(root, *NN.DISC, NN.DISC_HALF, share); half = pd.Timestamp(NN.DISC_HALF); h1 = X.index < half; usd, cost = sp['usd'], sp['cost']
    net = nightly(X.pts, days, sp); st = M.stats(net.to_numpy(), days); t = QV.hac_mean_test(X.pts.to_numpy()); yr = {y: float(v) for y, v in net.groupby(net.index.year).sum().items()}
    q = X.pts.quantile([0.01, 0.99]); trim = X[(X.pts > q.iloc[0]) & (X.pts < q.iloc[1])]; trim_net = nightly(trim.pts, days, sp); L, S = X[X.side > 0], X[X.side < 0]
    leg = lambda Z: dict(n=int(len(Z)), mean_pts=float(Z.pts.mean()), median_pts=float(Z.pts.median()), winners=float((Z.pts > 0).mean()), net_usd_trade=float(Z.pts.mean() * usd - cost),
                         net_usd_trade_halves=[float(Z.pts[Z.index < half].mean() * usd - cost), float(Z.pts[Z.index >= half].mean() * usd - cost)], mean_move_pts=float(Z.move.mean()))
    gap = [float(X.move[h & (X.side > 0)].mean() - X.move[h & (X.side < 0)].mean()) for h in (h1, ~h1)]
    res = dict(nights_tested=int(len(days)), nights_traded=int(len(X)), per_trade=dict(mean_pts=float(X.pts.mean()), median_pts=float(X.pts.median()), winners=float((X.pts > 0).mean()), t=t['t'], p_one=t['p_one'], sd_pts=float(X.pts.std())),
               per_night_usd=dict(mean=st['mean'], t=st['t'], p_one=st['p_one'], ci90=st['ci90'], halves=st['halves'], sd=st['sd'], sharpe_annual=st['sharpe_annual'], max_drawdown=st['max_drawdown'], worst=st['worst_day'], best=st['best_day']),
               ladder_mean_night={f'{c:g}': float(nightly(X.pts, days, sp, c).mean()) for c in sp['ladder']}, by_year_net_usd={str(k): round(v, 0) for k, v in yr.items()}, years_positive=int(sum(v > 0 for v in yr.values())), years=len(yr),
               trimmed_1pct_each_way=dict(dropped=int(len(X) - len(trim)), mean_net_night=float(trim_net.mean())), long_after_down_break=leg(L), short_after_up_break=leg(S),
               drift_same_entry_all_nights_pts=float(X.move.mean()), drift_halves=[float(X.move[h1].mean()), float(X.move[~h1].mean())], rise_after_down_minus_after_up_pts_halves=gap,
               by_entry_half_hour={str(k): [int(len(v)), round(float(v.mean()), 2)] for k, v in X.pts.groupby(np.minimum(X.entry_min, 240))}, mae_over_range_quantiles={str(p): round(float((X.mae / X.rng20).quantile(p)), 3) for p in (0.5, 0.75, 0.9, 0.95, 0.99)},
               night_range20_median_pts=float(X.rng20.median()), stops={})
    for m in STOPS:
        c = f'pts_{m:g}'; ok = X[c].notna(); n2 = nightly(X[c][ok], days, sp); res['stops'][f'{m:g}'] = dict(mean_pts=float(X[c][ok].mean()), mean_net_night=float(n2.mean()), stopped=float(X[f'hit_{m:g}'][ok].mean()), halves=[float(n2[n2.index < half].mean()), float(n2[n2.index >= half].mean())],
                                                                                                              sd_night=float(n2.std()), worst_night=float(n2.min()), keeps_share_of_no_stop_mean=float(n2.mean() / net.mean()) if net.mean() > 0 else None)
    res['second_route'] = dict(zip(('entries_compared', 'entries_equal', 'finals_compared', 'finals_equal'), second_route(root, X)))
    c1 = all(x > 0 for x in st['halves']) and res['years_positive'] >= 4; c2 = res['trimmed_1pct_each_way']['mean_net_night'] > 0; c3 = all(x > 0 for x in gap)
    legs = [n for n, Z in (('long_after_down_break', L), ('short_after_up_break', S)) if all(x > 0 for x in leg(Z)['net_usd_trade_halves'])]; keep = [m for m in STOPS if (res['stops'][f'{m:g}']['keeps_share_of_no_stop_mean'] or 0) >= 0.80]
    res['reading'] = dict(c1_halves_and_years=bool(c1), c2_trimmed=bool(c2), c3_reversal_not_drift=bool(c3), becomes_a_rule=bool(c1 and c2 and c3), legs_in_rule=legs, stop_in_rule=(min(keep) if keep else 1.0), stop_met_80pct=bool(keep))
    return res, X


def describe():
    rp = os.path.join(OUT, 'first_break.json'); assert not os.path.exists(rp), 'already run'; share = NN.read_share()
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=NN.FAMILY, dataWindow=f'{NN.DISC[0]}..{NN.DISC[1]} NQ (and ES beside) night session, the nights of look 1409; nothing later', kind='EXPLORE', tests=0,
        script='scripts/edge_plan/noise_band_night_first_break.py', prereg=NN.PREREG, claimSlug=NN.CLAIM, ref='noise band night 20261214 first break described',
        label='Row 511 follow-up, described after the fact: each night\'s first band break traded against and held to 09:30 (split by direction, year, stops, drift baseline); reading rule in prereg section 9'))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert look is not None, 'look not logged (ref exists), nothing read'
    res = dict(look=int(look), share=share)
    for root in ('NQ', 'ES'):
        res[root], X = describe_one(root, share); X.to_parquet(os.path.join(OUT, f'first_break_{root}.parquet'))
    saved = pd.read_parquet(os.path.join(OUT, 'trades_NQ.parquet')); f = first_entries(saved); X = pd.read_parquet(os.path.join(OUT, 'first_break_NQ.parquet'))
    res['parity_with_look_1409'] = dict(same_nights=bool(f.index.equals(X.index)), same_entries=bool(np.allclose(f.entry.to_numpy(), X.entry.to_numpy())), same_sides_turned=bool((f.side.to_numpy() == -X.side.to_numpy()).all()))
    json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


# ---- register row 512: the frozen rule on the untouched years (docs/NIGHT_FIRST_BREAK_PREREG_20261214.md) ----
def rule_frame(root):
    """The confirm window's traded nights under the frozen rule (stop 1.00 + one tick on a stopped exit); a night whose entry minute has no bar is not traded."""
    X, days, M, sp = table(root, *NN.CONF_LOAD, NN.CONF_HALF, NN.read_share(), keep_from=NN.CONF_FROM, slip=SLIP)
    assert days.min() >= pd.Timestamp(NN.CONF_FROM) and days.max() <= NN.CUT and X.index.isin(days).all(), 'night outside the confirm window'
    nfb = int(X.fb.sum()); X = X[~X.fb]; assert X[f'pts_{RULE_STOP}'].notna().all() and X[f'L_{RULE_STOP}'].notna().all() and X[f'S_{RULE_STOP}'].notna().all(), 'a traded night has no range'
    return X, days, M, sp, nfb


def perm_p(obs, draw, reps=5000, seed=5):
    """One-sided placebo p: (1 + draws at or above the observed mean) / (reps + 1)."""
    rng = np.random.default_rng(seed); eps = 1e-9 * (1.0 + abs(obs)); return (1 + sum(draw(rng) >= obs - eps for _ in range(reps))) / (reps + 1)


def placebos(X, n_nights, sp):
    """(a) the same nights with the sides shuffled across nights, each side with its own stop; (b) a long with the same stop on a random set of traded nights of the same size.
    Both return mean dollars a night over ALL tested nights, like the tests."""
    Lc, Sc, side = X[f'L_{RULE_STOP}'].to_numpy(), X[f'S_{RULE_STOP}'].to_numpy(), X.side.to_numpy(); k = int((side > 0).sum()); usd, cost = sp['usd'], sp['cost']
    a = lambda rng: float((np.where(rng.permutation(side) > 0, Lc, Sc).sum() * usd - cost * len(side)) / n_nights)
    b = lambda rng: float((Lc[rng.choice(len(Lc), k, replace=False)].sum() * usd - cost * k) / n_nights); return a, b


def test_stats(pts, days, M, sp):
    net = nightly(pts, days, sp); st = M.stats(net.to_numpy(), days); lad = {f'{c:g}': float(nightly(pts, days, sp, c).mean()) for c in sp['ladder']}
    return dict({k: st[k] for k in ('n_days', 'mean', 't', 'p_one', 'boot_p', 'ci90', 'halves', 'sd', 'sharpe_annual', 'max_drawdown', 'worst_day', 'best_day', 'by_year')}, trades=int(len(pts)), ladder=lad, mean_at_6=lad[f"{sp['ladder'][-1]:g}"]), net


def judge(r, holm_p, gap_ok, placebo_p):
    """Plan section 4. CONFIRMED: mean > 0, both halves > 0, Holm p <= .10, above zero at 6 dollars, reversal gap > 0 in both halves, placebo p <= .10. LEAN: mean > 0, both halves > 0, raw p <= .20."""
    base = r['mean'] > 0 and all(h > 0 for h in r['halves'])
    if base and holm_p <= 0.10 and r['mean_at_6'] > 0 and gap_ok and placebo_p <= 0.10: return 'CONFIRMED'
    return 'LEAN' if (base and r['p_one'] <= 0.20) else 'NOT CONFIRMED'


def gap_halves(X, half):
    """Reversal gap, no stop: the move from the entry to 09:30 after a down break (the long nights) minus the same after an up break, per half."""
    h1 = X.index < pd.Timestamp(half); return [float(X.move[h & (X.side > 0)].mean() - X.move[h & (X.side < 0)].mean()) for h in (h1, ~h1)]


def measure_rule(root):
    X, days, M, sp, nfb = rule_frame(root); c = f'pts_{RULE_STOP}'; Lg = X[X.side > 0]; out = dict(nights_tested=int(len(days)), nights_traded=int(len(X)), entry_minute_without_bar_not_traded=nfb, first=str(days.min().date()), last=str(days.max().date()))
    A, netA = test_stats(X[c], days, M, sp); B, netB = test_stats(Lg[c], days, M, sp); pa, pb = placebos(X, len(days), sp); A['placebo_p'], B['placebo_p'] = perm_p(A['mean'], pa), perm_p(B['mean'], pb)
    gap = gap_halves(X, NN.CONF_HALF); out.update(a_both_directions=A, b_long_only=B, reversal_gap_pts_halves=gap, gap_ok=bool(all(x > 0 for x in gap)))
    usd, cost = sp['usd'], sp['cost']; leg = lambda Z: dict(n=int(len(Z)), mean_pts_stopped=float(Z[c].mean()), net_usd_trade=float(Z[c].mean() * usd - cost), stopped=float(Z[f'hit_{RULE_STOP}'].mean()), mean_move_no_stop_pts=float(Z.move.mean()), winners=float((Z[c] > 0).mean()))
    q = X[c].quantile([0.01, 0.99]); trim = X[(X[c] > q.iloc[0]) & (X[c] < q.iloc[1])]; ru = (X[c] / X.rng20); rl = (Lg[c] / Lg.rng20)
    out['described'] = dict(long_after_down_break=leg(Lg), short_after_up_break=leg(X[X.side < 0]), long_at_every_first_break_same_stop_mean_net_night=float(nightly(X[f'L_{RULE_STOP}'], days, sp).mean()),
                            move_from_entry_traded_nights_pts=float(X.move.mean()), trimmed_1pct_each_way_mean_net_night=float(nightly(trim[c], days, sp).mean()),
                            other_stops_mean_net_night={'none': [float(nightly(X.pts, days, sp).mean()), float(nightly(Lg.pts, days, sp).mean())], **{m: [float(nightly(X[f'pts_{m}'], days, sp).mean()), float(nightly(Lg[f'pts_{m}'], days, sp).mean())] for m in ('0.5', '0.75', '1')}},
                            share_of_range_per_trade=dict(both=[float(ru.mean()), QV.hac_mean_test(ru.to_numpy())['t']], long_only=[float(rl.mean()), QV.hac_mean_test(rl.to_numpy())['t']]), night_range20_median_pts=float(X.rng20.median()))
    sr = second_route(root, X); out['second_route'] = dict(zip(('entries_compared', 'entries_equal', 'finals_compared', 'finals_equal'), sr)); assert sr[0] == sr[1] == len(X) and sr[2] == sr[3] == len(X), f'second route disagrees: {sr} of {len(X)}'
    return out, X, pd.DataFrame({'a': netA, 'b': netB})


def counts2():
    """No signed outcome: nights, trades, the spread of a night's dollars for each test and what the test finds 4 times in 5."""
    res = {}
    for root in ('NQ', 'ES'):
        X, days, M, sp, nfb = rule_frame(root); c = f'pts_{RULE_STOP}'; a, b = nightly(X[c], days, sp), nightly(X[X.side > 0][c], days, sp); n = len(days)
        res[root] = dict(nights_tested=n, first=str(days.min().date()), last=str(days.max().date()), traded=int(len(X)), buys_after_down_break=int((X.side > 0).sum()), sells_after_up_break=int((X.side < 0).sum()), entry_minute_without_bar_not_traded=nfb,
                         sd_night_usd=[round(float(a.std()), 1), round(float(b.std()), 1)], finds_80pct_usd_night=[round(float(2.49 * a.std() / np.sqrt(n)), 2), round(float(2.49 * b.std() / np.sqrt(n)), 2)], night_range20_median_pts=round(float(X.rng20.median()), 1))
    json.dump(res, open(os.path.join(OUT, 'first_break_confirm_counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def confirm():
    rp, mk = os.path.join(OUT, 'first_break_confirm.json'), os.path.join(OUT, 'first_break_confirm_look.txt'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY2, dataWindow=f'{NN.CONF_FROM}..{NN.CONF_LOAD[1]} NQ (ES beside) 1-minute bars, night session 18:00-09:30 New York; nothing later', kind='EXPLORE', tests=2,
            script='scripts/edge_plan/noise_band_night_first_break.py', prereg=PREREG2, claimSlug=CLAIM2, ref='night first break 20261214 confirm',
            label='Row 512: the first evening break on NQ traded against and held to 09:30 (stop 1.00 of the night range), the ONE confirm look on untouched years: (a) both directions, (b) long side only, mean net dollars a night'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; i = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert i is not None, 'look not logged (ref exists), nothing read'; open(mk, 'w').write(str(i))
    res = dict(look=int(open(mk).read().strip()), rule=dict(stop=RULE_STOP, slip_pts=SLIP, share=NN.read_share()))
    res['NQ'], X, net = measure_rule('NQ'); X.to_parquet(os.path.join(OUT, 'first_break_confirm_NQ.parquet')); net.to_parquet(os.path.join(OUT, 'first_break_confirm_daily_NQ.parquet'))
    A, B = res['NQ']['a_both_directions'], res['NQ']['b_long_only']; hp = QV.holm([A['p_one'], B['p_one']])
    for r_, p_ in zip((A, B), hp): r_['holm_p'] = float(p_); r_['verdict'] = judge(r_, float(p_), res['NQ']['gap_ok'], r_['placebo_p'])
    res['ES'] = measure_rule('ES')[0]; json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def selftest():
    ok = []; chk = lambda n, c: (ok.append(bool(c)), print(('PASS ' if c else 'FAIL ') + n)); nan = np.nan
    o = np.array([100.0, 99.0, 97.0, 96.0]); h = o + 0.5; lo = o - 0.5
    chk('long, stop 2 below 100: hit inside the bar that opens at 99 (low 98.5 > 98? no) -> first bar with low <= 98 is the 97 bar, which OPENS below the stop -> fills at its open 97', stop_exit(1, 100.0, 2.0, o, h, lo, 96.0) == (97.0, True))
    chk('long, stop 0.75 below: the 99 bar opens at 99 (above 99.25? no, it opens below) -> fills at its open 99', stop_exit(1, 100.0, 0.75, o, h, lo, 96.0) == (99.0, True))
    chk('long, stop inside the entry bar (low 99.5 <= 99.6): fills at the stop price, not at the entry bar open', stop_exit(1, 100.0, 0.4, o, h, lo, 96.0) == (99.6, True))
    chk('long, stop never hit -> final', stop_exit(1, 100.0, 50.0, o, h, lo, 96.0) == (96.0, False))
    u = np.array([100.0, 101.0, 103.0]); chk('short mirror: stop 2 above 100, the 103 bar opens above -> fills at 103', stop_exit(-1, 100.0, 2.0, u, u + 0.5, u - 0.5, 103.0) == (103.0, True))
    chk('short, stop touched inside a bar (high 101.5 >= 101.2, open 101 below it) -> the stop price', stop_exit(-1, 100.0, 1.2, u, u + 0.5, u - 0.5, 103.0) == (101.2, True))
    chk('missing minutes are skipped', stop_exit(1, 100.0, 2.0, np.array([100.0, nan, 97.9]), np.array([100.5, nan, 98.0]), np.array([99.5, nan, 97.0]), 97.5) == (97.9, True))
    chk('a stopped exit pays the slip; an unstopped one does not', stop_exit(1, 100.0, 2.0, o, h, lo, 96.0, 0.25) == (96.75, True) and stop_exit(-1, 100.0, 1.2, u, u + 0.5, u - 0.5, 103.0, 0.25) == (101.45, True) and stop_exit(1, 100.0, 50.0, o, h, lo, 96.0, 0.25) == (96.0, False))
    days = pd.DatetimeIndex(['2020-01-02', '2020-01-03', '2020-01-06']); n = nightly(pd.Series([5.0, -2.0], index=days[[0, 2]]), days, dict(usd=2.0, cost=3.0))
    chk('nightly: 2 dollars a point minus the cost on traded nights, 0 on the others', list(n) == [7.0, 0.0, -7.0])
    Tt = pd.DataFrame(dict(day=pd.to_datetime(['2020-01-03', '2020-01-02', '2020-01-02']), side=[1, -1, 1], entry_min=[60, 90, 30], entry=[5.0, 7.0, np.nan])); fe = first_entries(Tt)
    chk('first entry = the whole first row of the night (a missing cell is NOT filled from a later trade)', list(fe.entry_min) == [30, 60] and np.isnan(fe.entry.iloc[0]) and fe.side.iloc[0] == 1)
    M = NN.new_module(0.97); g, _ = GC.synth_grid(M, GC.noise_paths(M, nd=60, seed=9)); Fm, Fg, keep = NN.from_grid(M, g, NN.module_pc(g), '2020-02-10'); X0, d0 = table_from(M, g, Fm); X1, _ = table_from(M, g, Fm, slip=0.25); T0 = GC.trades(M, g, Fm)
    f0 = first_entries(T0); own = np.where(X0.side > 0, X0['L_1'], X0['S_1']); okr = X0.rng20.notna().to_numpy()
    chk('table: one row per traded night, the first entry, side turned, same fill', X0.index.equals(f0.index) and (X0.side.to_numpy() == -f0.side.to_numpy()).all() and np.allclose(X0.entry, f0.entry) and (X0.entry_min.to_numpy() == f0.entry_min.to_numpy()).all())
    chk('table: the turned trade is the L or S column of its side; no-stop points = side x (09:29 close - fill); no fallback fill on a full grid', np.allclose(X0['pts_1'][okr], own[okr]) and np.allclose(X0.pts, X0.side * (X0.final - X0.entry)) and not X0.fb.any())
    hit = X0['hit_1'].to_numpy() & okr; chk('table: the slip only ever costs, and only on stopped trades', (X1['pts_1'][okr] <= X0['pts_1'][okr] + 1e-12).all() and np.allclose((X0['pts_1'] - X1['pts_1'])[hit], 0.25) and np.allclose((X0['pts_1'] - X1['pts_1'])[okr & ~hit], 0.0))
    chk('table: a stopped trade never loses more than the stop distance plus the slip unless a bar opened beyond it', bool(((X1['pts_0.5'][okr] >= -(0.5 * X1.rng20[okr] + 0.25) - 1e-9) | X1['hit_0.5'][okr]).all()))
    base = dict(mean=5.0, halves=[1.0, 2.0], mean_at_6=1.0, p_one=0.01)
    chk('judge: CONFIRMED / LEAN when a guard fails / LEAN on p 0.15 / NOT CONFIRMED on a negative half', (judge(base, 0.02, True, 0.03), judge(base, 0.02, False, 0.03), judge(base, 0.02, True, 0.5), judge(dict(base, p_one=0.15), 0.3, True, 0.03),
        judge(dict(base, halves=[-1.0, 9.0]), 0.02, True, 0.03), judge(dict(base, mean_at_6=-0.1), 0.02, True, 0.03)) == ('CONFIRMED', 'LEAN', 'LEAN', 'LEAN', 'NOT CONFIRMED', 'LEAN'))
    rs = np.random.default_rng(2); Z = pd.DataFrame({'L_1': rs.normal(0, 10, 400), 'side': np.r_[np.ones(200), -np.ones(200)].astype(int)}); Z['S_1'] = -Z['L_1']; spz = dict(usd=2.0, cost=3.0); pa, pb = placebos(Z, 500, spz)
    obs = float((np.where(Z.side > 0, Z['L_1'], Z['S_1']).sum() * 2 - 3 * 400) / 500); pz = perm_p(obs, pa, reps=400); Z2 = Z.copy(); Z2['L_1'] = np.where(Z2.side > 0, 30.0, -30.0) + Z2['L_1']; Z2['S_1'] = -Z2['L_1']; pa2, pb2 = placebos(Z2, 500, spz)
    obs2 = float((np.where(Z2.side > 0, Z2['L_1'], Z2['S_1']).sum() * 2 - 3 * 400) / 500); obs2b = float((Z2['L_1'][Z2.side > 0].sum() * 2 - 3 * 200) / 500)
    chk('placebo p: unremarkable on noise, tiny when the sides really matter (both tests)', 0.05 < pz < 0.95 and perm_p(obs2, pa2, reps=400) < 0.01 and perm_p(obs2b, pb2, reps=400) < 0.01)
    gz = pd.DataFrame(dict(move=[10.0, -4.0, 6.0, 1.0], side=[1, -1, 1, -1]), index=pd.to_datetime(['2020-01-02', '2020-01-03', '2021-01-04', '2021-01-05'])); chk('reversal gap per half = long-night move minus short-night move', gap_halves(gz, '2020-07-01') == [14.0, 5.0])
    print(f'ALL {len(ok)} PASSED' if all(ok) else 'SELFTEST FAILED'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'describe': describe, 'counts2': counts2, 'confirm': confirm}[sys.argv[1]]()
