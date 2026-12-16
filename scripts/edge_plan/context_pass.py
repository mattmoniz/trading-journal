"""Context pass (register row 529, prereg docs/CONTEXT_PASS_PREREG_20261214.md): do today's three clock trades pay differently when three contexts known BEFORE the entry read high vs low?
Trades (each from its OWN script, hr-022): GAP = authors_gap_preopen.book(T=570) pooled T1 + T3 by day (NQ, 1 MNQ); ZN = zn_auction_concession INTO (a tenth of a ZN);
SGE = sge_auction_gold AM fires (1 MGC). Contexts (0/1/NaN per trade): stress = prior-close VIX9D/VIX above its trailing-250 median; iv_level = prior-close VXN (GAP) or VIX (ZN, SGE) above its
trailing-250 median; rel_volume = volume of the window before the signal over the median of the same window in the previous 20 sessions / events (current excluded), > 1.
SGE date rule: the event instant t (UTC) has a New York calendar date D; D's own close (16:15 ET) is known by the 21:15 / 22:15 ET event, so prior_flag gets D + 1 day (it reads the close strictly before).
Stages: selftest (synthetic only) | counts (unsigned only) | run (the one look; owner only, refuses a second run; NOT executed by the builder).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/context_pass.py <selftest|counts|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'gold_crude')):
    sys.path.insert(0, p)
import authors_gap_preopen as AP  # noqa: E402
import authors_gap_reversal as AG  # noqa: E402
import noise_band_momentum as NB  # noqa: E402
import zn_auction_concession as ZN  # noqa: E402
import sge_auction_gold as SGE  # noqa: E402
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'context_pass_20261214'; PREREG, SCRIPT = 'docs/CONTEXT_PASS_PREREG_20261214.md', 'scripts/edge_plan/context_pass.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'context_pass'); HALF = pd.Timestamp('2021-01-01'); ALPHA = 0.10
TRADES = ('GAP', 'ZN', 'SGE'); CONTEXTS = ('stress', 'iv_level', 'rel_volume'); IV_SYM = {'GAP': 'VXN', 'ZN': 'VIX', 'SGE': 'VIX'}
NY = 'America/New_York'; RV_LOOK, RV_MINP = 20, 10; SGE_WIN_MIN = 15; GAP_WIN = ((9, 0), 30)   # GAP window: bars starting 09:00..09:29 ET
EXPECT = dict(GAP_T3=120, GAP_T1=66, ZN=272, SGE=563)


# ------------------------------------------------------------------ trades (each from its own script)
def gap_trades():
    g, F, idx, days, sp = AG.setup('NQ'); A = NB.adr20(g, F); z, cut = AG.pct_cut(g, idx, A); O, C, K = AP.preopen('NQ', g['days'][idx]); parts = {}
    for sig in ('T3', 'T1'):
        b = AP.book(g, idx, A, O, C, 570, sig, cut); b['net'] = b.pts * sp['usd'] - sp['cost']; b['day'] = pd.DatetimeIndex(b.day); parts[sig] = b[['day', 'net']]
    return pool_by_day(parts['T3'], parts['T1']), len(parts['T3']), len(parts['T1'])


def pool_by_day(a, b):
    """One row per day; a day in both books is the same trade (assert the dollars agree)."""
    m = a.merge(b, on='day', suffixes=('_a', '_b')); assert np.allclose(m.net_a, m.net_b), 'same day, different dollars'
    u = pd.concat([a, b]).drop_duplicates('day', keep='first').sort_values('day').reset_index(drop=True); return u


def zn_trades():
    usd, tick, fee, cost = ZN.spec(); d = ZN.load(); auc = ZN.auction_days(); T = ZN.leg_table(d, pd.DatetimeIndex(list(auc)), 'INTO', usd, cost); T = T[T.ok]
    return d, T[['day', 'net']].reset_index(drop=True)


def sge_trades():
    cost, mult = SGE.spec_micro(); d = SGE.load(); T = SGE.trades(SGE.events(d, 10, 15), cost, mult); allev = T[['t', 'day']].copy(); F = T[T.fire & T.tradeable]
    return d, allev, F[['day', 't', 'usd_exit']].rename(columns={'usd_exit': 'net'}).reset_index(drop=True)


# ------------------------------------------------------------------ contexts
def ny_date_plus1(t):
    """New York calendar date of each UTC instant, plus one day: prior_flag then reads the close of that New York date itself (known by the evening event)."""
    return pd.DatetimeIndex(pd.DatetimeIndex(t).tz_convert(NY).normalize().tz_localize(None)) + pd.Timedelta(days=1)


def vix_flags(days, sym):
    vix, v9 = ZN.iv_close('VIX'), ZN.iv_close('VIX9D'); r9 = (v9 / vix).dropna(); lvl = ZN.iv_close(sym)
    return ZN.prior_flag(r9, days), ZN.prior_flag(lvl, days)


def et_window_sum(vol, lo_hm, n):
    """Volume per ET calendar date of the bars STARTING lo..lo+n-1 minutes (ET), tz-aware."""
    et = vol.index.tz_convert(NY); mins = et.hour * 60 + et.minute; lo = lo_hm[0] * 60 + lo_hm[1]; w = vol[(mins >= lo) & (mins < lo + n)]
    return w.groupby(pd.DatetimeIndex(w.index.tz_convert(NY).normalize().tz_localize(None))).sum()


def rv_flag(series, look=RV_LOOK, minp=RV_MINP):
    """series = window volume in time order (index = unit). Flag = value / median(previous `look` units, current excluded) > 1; NaN without enough history or a zero median."""
    med = series.rolling(look, min_periods=minp).median().shift(1); r = series / med.where(med > 0)
    return np.where(r.isna(), np.nan, (r > 1.0).astype(float))


def gap_rv(vol, days, first, last):
    S = pd.bdate_range(first, last); s = et_window_sum(vol, *GAP_WIN).reindex(S); return pd.Series(rv_flag(s), index=S).reindex(pd.DatetimeIndex(days)).to_numpy(float)


def window_vol_before(vol, t, minutes=SGE_WIN_MIN):
    """Volume of the bars starting t-minutes .. t-1 minute (UTC instants t), summed from a cumulative sum; NaN when no bar exists in the window."""
    ix = vol.index; cs = np.r_[0.0, np.cumsum(vol.to_numpy(float))]; t = pd.DatetimeIndex(t).as_unit('ns')
    hi = ix.searchsorted(t, 'left'); lo = ix.searchsorted(t - pd.Timedelta(minutes=minutes), 'left'); s = cs[hi] - cs[lo]
    return np.where(hi - lo > 0, s, np.nan)


def sge_rv(vol, all_t, fire_t):
    s = pd.Series(window_vol_before(vol, all_t), index=pd.DatetimeIndex(all_t)); f = pd.Series(rv_flag(s), index=s.index)
    return f.reindex(pd.DatetimeIndex(fire_t)).to_numpy(float)


def load_vol(sym, first, last):
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_{sym}.parquet', columns=['volume', 'trade_date'], filters=[('trade_date', '>=', first), ('trade_date', '<=', last)])
    d.index = d.index.as_unit('ns'); assert d.index.is_monotonic_increasing; return d.volume.astype(float)


def build_all():
    """{name: DataFrame(day, net, stress, iv_level, rel_volume)} plus the GAP T3 / T1 counts."""
    G, n3, n1 = gap_trades(); dz, Z = zn_trades(); dsg, allev, S = sge_trades(); out = {}
    G['stress'], G['iv_level'] = vix_flags(G.day, IV_SYM['GAP'])
    G['rel_volume'] = gap_rv(load_vol('NQ', pd.Timestamp('2016-08-01'), pd.Timestamp('2025-05-16')), G.day, pd.Timestamp('2016-08-01'), pd.Timestamp('2025-05-16'))
    Z['stress'], Z['iv_level'] = vix_flags(Z.day, 'VIX'); Z['rel_volume'] = ZN.rel_volume(dz, Z.day, 'INTO')
    nyd = ny_date_plus1(S.t); S['stress'], S['iv_level'] = vix_flags(nyd, 'VIX'); S['rel_volume'] = sge_rv(load_vol('GC', SGE.LOAD_FROM, SGE.LAST), allev.t, S.t)
    return dict(GAP=G, ZN=Z, SGE=S), dict(n_T3=n3, n_T1=n1, n_both=int(n3 + n1 - len(G)))


# ------------------------------------------------------------------ counts (unsigned only)
def sd_detect(x, nh, nl):
    sd = float(np.std(x, ddof=1)) if len(x) > 1 else float('nan')
    return round(sd, 2), (round(2.49 * sd * np.sqrt(1 / nh + 1 / nl), 2) if nh > 0 and nl > 0 else None)


def counts():
    os.makedirs(OUT, exist_ok=True); sets, gapn = build_all(); res = dict(expected=EXPECT, GAP_pool=gapn)
    for nm in TRADES:
        T = sets[nm]; r = dict(n=int(len(T)), sd_net_usd_per_trade=round(float(T.net.std(ddof=1)), 2), contexts={})
        for c in CONTEXTS:
            f = T[c].to_numpy(float); nh, nl = int((f == 1).sum()), int((f == 0).sum()); _, det = sd_detect(T.net.to_numpy(float)[~np.isnan(f)], nh, nl)
            r['contexts'][c] = dict(n_high=nh, n_low=nl, n_nan=int(np.isnan(f).sum()), detectable_high_minus_low_usd_80pct_two_sided_0p10=det)
        res[nm] = r
    res['match'] = dict(GAP_T3=gapn['n_T3'] == EXPECT['GAP_T3'], GAP_T1=gapn['n_T1'] == EXPECT['GAP_T1'], ZN=res['ZN']['n'] == EXPECT['ZN'], SGE=res['SGE']['n'] == EXPECT['SGE'])
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


# ------------------------------------------------------------------ run (the one look; NOT executed by the builder)
def welch(h, l):
    """Welch t of high minus low (positive when high is above low) and a two-sided p from the NORMAL approximation."""
    h, l = np.asarray(h, float), np.asarray(l, float); se = np.sqrt(h.var(ddof=1) / len(h) + l.var(ddof=1) / len(l)); t = float((h.mean() - l.mean()) / se)
    from math import erfc, sqrt
    return t, float(erfc(abs(t) / sqrt(2)))


def split(T, c):
    f = T[c].to_numpy(float); hi, lo = T[f == 1.0], T[f == 0.0]; t, p = welch(hi.net, lo.net); early, late = T.day < HALF, T.day >= HALF
    def hm(m, v): x = T.net[m & (f == v)]; return float(x.mean()) if len(x) else None
    return dict(n_high=len(hi), n_low=len(lo), mean_high=float(hi.net.mean()), mean_low=float(lo.net.mean()), diff=float(hi.net.mean() - lo.net.mean()), welch_t=t, p_two_normal=p,
                halves=dict(before_2021=dict(high=hm(early, 1.0), low=hm(early, 0.0)), from_2021=dict(high=hm(late, 1.0), low=hm(late, 0.0))))


def judge(res):
    out = {}
    for nm in TRADES:
        for c in CONTEXTS:
            r = res[nm][c]; hv = r['halves']; d = [hv[k]['high'] - hv[k]['low'] if hv[k]['high'] is not None and hv[k]['low'] is not None else None for k in hv]
            same = all(x is not None for x in d) and (all(x > 0 for x in d) or all(x < 0 for x in d)) and np.sign(d[0]) == np.sign(r['diff'])
            out[f'{nm}/{c}'] = 'SURVIVES' if (r['holm_p'] <= ALPHA and same) else 'NOT SHOWN'
    return out


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run: the window is spent once'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='GAP NQ 2016-09-29..2025-05-16 (1-minute bars, 09:30 open entry); ZN 2016-09-12..2025-05-16 (INTO the 13:00 auction); SGE gold 2016-04-19..2025-05-16 (AM auction); nothing later',
                            kind='EXPLORE', tests=9, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref='context pass 20261214',
                            label='Row 529: net payoff of the gap reversal, ZN into the auction and SGE gold, split high vs low on three pre-entry contexts (VIX9D/VIX stress, implied-vol level, relative volume); 9 tests, Holm 0.10, two-sided'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged (the ref exists already): nothing read'; open(mk, 'w').write(str(lid))
    sets, gapn = build_all(); res = dict(look=int(open(mk).read().strip()), GAP_pool=gapn, p_method='Welch t, two-sided p from the normal approximation')
    keys = [(nm, c) for nm in TRADES for c in CONTEXTS]
    for nm, c in keys: res.setdefault(nm, {})[c] = split(sets[nm], c)
    hp = QV.holm([res[nm][c]['p_two_normal'] for nm, c in keys])
    for (nm, c), p in zip(keys, hp): res[nm][c]['holm_p'] = float(p)
    json.dump(res, open(rp, 'w'), indent=1, default=str)   # saved BEFORE judging
    res = dict(verdicts=judge(res), **res); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


# ------------------------------------------------------------------ selftest (synthetic only)
def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    # 1. SGE date mapping: closes flat 1 up to 2020-01-14 (NY), 5 on 2020-01-14 itself, 1 after. The 21:15 NY event of 2020-01-14 is 02:15 UTC 2020-01-15 (Beijing 01-15 10:15).
    ix = pd.bdate_range('2019-01-01', '2020-02-28'); vals = np.where(ix == pd.Timestamp('2020-01-14'), 5.0, 1.0); ser = pd.Series(vals, index=ix)
    t = SGE.starts([pd.Timestamp('2020-01-15')], 10, 15); nd = ny_date_plus1(t)
    chk('NY date of the 02:15 UTC event is 2020-01-14, passed as 2020-01-15', t.tz_convert(NY)[0].strftime('%Y-%m-%d %H:%M') == '2020-01-14 21:15' and nd[0] == pd.Timestamp('2020-01-15'))
    chk('that evening spike (the 14th close) IS seen by the 21:15 event', ZN.prior_flag(ser, nd)[0] == 1.0)
    t2 = SGE.starts([pd.Timestamp('2020-01-14')], 10, 15); chk('the event one Beijing day earlier (NY 01-13 evening) does not see the 14th close', ZN.prior_flag(ser, ny_date_plus1(t2))[0] == 0.0)
    ser2 = ser.copy(); ser2[pd.Timestamp('2020-01-15')] = 9.0
    chk('the NEXT day close (15th) is not seen by the 21:15 event of the 14th', ZN.prior_flag(ser2, nd)[0] == 1.0 and ZN.prior_flag(ser2, ny_date_plus1(SGE.starts([pd.Timestamp('2020-01-14')], 10, 15)))[0] == 0.0)
    mon = SGE.starts([pd.Timestamp('2020-01-13')], 10, 15); chk('Monday Beijing event = Sunday 21:15 NY: prior close is the Friday close', ny_date_plus1(mon)[0] == pd.Timestamp('2020-01-13') and mon.tz_convert(NY)[0].weekday() == 6)
    # 2. relative volume windows. SGE: bars minute-by-minute around 20 events; volume 1 per bar except marked.
    base = pd.Timestamp('2020-01-01', tz='UTC'); evs = [base + pd.Timedelta(days=k) + pd.Timedelta(hours=2, minutes=15) for k in range(25)]
    allm = pd.DatetimeIndex(sorted({e + pd.Timedelta(minutes=k) for e in evs for k in range(-20, 3)})).as_unit('ns'); v = pd.Series(1.0, index=allm); e0 = evs[24]
    v[e0 - pd.Timedelta(minutes=16)] = 1000.0; v[e0] = 1000.0; v[e0 + pd.Timedelta(minutes=1)] = 1000.0
    w = window_vol_before(v, [e0]); chk('SGE window = bars starting t-15..t-1 (15 bars): excludes t-16, t and t+1', w[0] == 15.0)
    v[e0 - pd.Timedelta(minutes=15)] = 3.0; chk('the t-15 bar is included, the t-16 bar is not', window_vol_before(v, [e0])[0] == 17.0)
    vw = pd.Series(window_vol_before(v, evs), index=pd.DatetimeIndex(evs)); fl = rv_flag(vw)
    chk('rolling median uses the previous 20 events only, current excluded (event 24: 17 > median 15)', fl[24] == 1.0 and fl[0] != fl[0] and fl[9] != fl[9] and fl[10] == 0.0)
    vw2 = vw.copy(); vw2.iloc[24] = 1e9; vw3 = vw.copy(); vw3.iloc[24] = 0.0; chk('changing only the current value never changes the threshold', np.array_equal(rv_flag(vw2)[:24], rv_flag(vw)[:24], equal_nan=True) and rv_flag(vw3)[24] == 0.0)
    # GAP / ZN-style ET window: bars starting 09:00..09:29 counted; 08:59 and 09:30 not
    days = pd.bdate_range('2020-03-02', periods=25); rows = []
    for dd in days:
        for hm in ((8, 59), (9, 0), (9, 29), (9, 30)): rows.append((ZN.at([dd], hm)[0], 1.0))
    vol = pd.Series([r[1] for r in rows], index=pd.DatetimeIndex([r[0] for r in rows])).sort_index(); vol[ZN.at([days[24]], (8, 59))[0]] = 500.0; vol[ZN.at([days[24]], (9, 30))[0]] = 500.0
    s = et_window_sum(vol, *GAP_WIN); chk('ET window sums exactly the 09:00 and 09:29 bars (2 per day), not 08:59 / 09:30', (s == 2.0).all() and len(s) == 25)
    vol[ZN.at([days[24]], (9, 0))[0]] = 9.0; s = et_window_sum(vol, *GAP_WIN); f = rv_flag(s.reindex(days)); chk('GAP: current session excluded from its own median (day 25: 10 vs median 2 -> high; day 11: 2 vs 2 -> low)', f[24] == 1.0 and f[10] == 0.0 and np.isnan(f[:9]).all())
    # 3. pooling
    a = pd.DataFrame(dict(day=pd.to_datetime(['2020-01-02', '2020-01-03', '2020-01-06']), net=[1.0, 2.0, 3.0])); b = pd.DataFrame(dict(day=pd.to_datetime(['2020-01-03', '2020-01-07']), net=[2.0, 4.0]))
    u = pool_by_day(a, b); chk('pooling T3 + T1 de-duplicates by day (3 + 2 - 1 shared = 4 days, sorted, shared day once)', len(u) == 4 and u.day.is_unique and u.day.is_monotonic_increasing and u.net.tolist() == [1.0, 2.0, 3.0, 4.0])
    try: pool_by_day(a, pd.DataFrame(dict(day=pd.to_datetime(['2020-01-03']), net=[9.0]))); bad = False
    except AssertionError: bad = True
    chk('a shared day with different dollars stops the build', bad)
    # 4. flags only 0 / 1 / NaN
    fl_all = np.concatenate([fl, f, window_vol_before(v, evs) * 0 + np.nan, ZN.prior_flag(ser, ser.index[300:310])]); chk('every flag is 0, 1 or NaN', np.isin(fl_all[~np.isnan(fl_all)], [0.0, 1.0]).all())
    flz = rv_flag(pd.Series([0.0] * 15 + [5.0])); chk('a zero median gives NaN, not inf', np.isnan(flz[15]))
    # 5. Welch sign
    rng = np.random.default_rng(1); hi, lo = rng.normal(10, 1, 50), rng.normal(0, 1, 50); tt, p = welch(hi, lo); t2_, _ = welch(lo, hi)
    chk('Welch t: high above low is positive, reversed is negative, p small', tt > 0 and t2_ < 0 and abs(tt + t2_) < 1e-9 and p < 1e-6)
    T = pd.DataFrame(dict(day=pd.to_datetime(['2019-01-01'] * 4 + ['2022-01-01'] * 4), net=[10.0, 11, 0, 1] * 2, c=[1.0, 1, 0, 0] * 2)); sp = split(T, 'c')
    chk('split(): diff = mean(high) - mean(low) = +10 with both halves +10 and the right ns', abs(sp['diff'] - 10) < 1e-9 and sp['halves']['before_2021']['high'] == 10.5 and sp['halves']['from_2021']['low'] == 0.5 and (sp['n_high'], sp['n_low']) == (4, 4))
    print(f'{sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
