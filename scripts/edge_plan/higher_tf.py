"""Register rows 377 and 378 (family higher_tf_20261207, four counted tests; plan docs/HIGHER_TF_PREREG_20261207.md). The user 2026-12-07: "Yep lets test it",
after the map docs/HIGHER_TIMEFRAME_MAP_20261207.md and Gemini's critique J236 (first two = the London close, NQ against ES in the first hour).
Decisions on 15 / 30 / 60-minute scales, holds of hours, flat the same day; minute bars stamped at their START (a bar's close is known at ts + 1 min, cv-118).
  LC  THE LONDON CLOSE (row 377). t = 16:30 London in New York minutes (11:30, or 12:30 in the weeks the US and UK clocks differ). The morning move M = close of
      the bar before t minus the 09:30 open; the trade = the open of bar t, held 120 minutes (exit at the open of bar t + 120), signed by M.
      LC1 all days; LC2 the days whose |M| / ADR20 is in the top third of the prior 250 sessions (at least 100).
  RS  NQ AGAINST ES IN THE FIRST HOUR (row 378). RS = NQ's 09:30-10:29 move / its ADR20 minus ES's the same way. Entry the open of the 10:30 bars, exit the open of the
      15:55 bars, signed by RS, on the days whose |RS| is in the top third of the prior 250 sessions (at least 100).
      RS1 the spread (NQ leg minus ES leg, each per its own ADR20); RS2 the NQ leg alone (the prop form).
Two-sided (continue or reverse), Holm over the four at 0.10. Days with London shut (England and Wales bank holidays, 24 / 31 December half days) are dropped from LC.
Stages: selftest | walks [n] | count (logs a 0-test look: unsigned spreads only, for power) | run (logs ONE look first, hr-023) | audit
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/higher_tf.py <stage>"""
import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd
from dateutil.easter import easter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import grind_shakeout as GS  # noqa: E402  (ADR_NOW, COST_NOW, ERAS, LO / HI / HALF)
import screen_lib as L  # noqa: E402

V = L.V
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'higher_tf')
FAMILY, PREREG, CLAIM = 'higher_tf_20261207', 'docs/HIGHER_TF_PREREG_20261207.md', 'higher_tf_20261207'
LO, HI, HALF, ERAS, ADR_NOW, COST_NOW = GS.LO, GS.HI, GS.HALF, GS.ERAS, GS.ADR_NOW, GS.COST_NOW
C0, RS_T, EXIT_CL, HOLD, REF, MIN_REF, ALPHA, N_TESTS = 570, 630, 955, 120, 250, 100, 0.10, 4
OFFICIAL_2021_25 = ['2021-01-01', '2021-04-02', '2021-04-05', '2021-05-03', '2021-05-31', '2021-08-30', '2021-12-27', '2021-12-28', '2022-01-03', '2022-04-15', '2022-04-18', '2022-05-02',
                    '2022-06-02', '2022-06-03', '2022-08-29', '2022-09-19', '2022-12-26', '2022-12-27', '2023-01-02', '2023-04-07', '2023-04-10', '2023-05-01', '2023-05-08', '2023-05-29',
                    '2023-08-28', '2023-12-25', '2023-12-26', '2024-01-01', '2024-03-29', '2024-04-01', '2024-05-06', '2024-05-27', '2024-08-26', '2024-12-25', '2024-12-26', '2025-01-01',
                    '2025-04-18', '2025-04-21', '2025-05-05', '2025-05-26', '2025-08-25', '2025-12-25', '2025-12-26']   # gov.uk/bank-holidays.json, england-and-wales, fetched 2026-12-07
usd = lambda v: round(float(v) * ADR_NOW * 2, 2)                                   # noqa: E731  (ADR20 units -> dollars on one MNQ at ADR 910.4)


# ---------------------------------------------------------------- London's calendar and clock
def _weekday_sub(d):
    return d + dt.timedelta(days={5: 2, 6: 1}.get(d.weekday(), 0))


def uk_bank_holidays(year):
    """England and Wales by the standing rules, with the one-off changes of 2016-2025 (2020 VE day, 2022 jubilee and funeral, 2023 coronation)."""
    e = easter(year); h = {e - dt.timedelta(days=2), e + dt.timedelta(days=1)}
    may1 = dt.date(year, 5, 1); first_mon = may1 + dt.timedelta(days=(0 - may1.weekday()) % 7)
    last = lambda m, n: max(dt.date(year, m, d) for d in range(n - 6, n + 1) if dt.date(year, m, d).weekday() == 0)   # noqa: E731
    h |= {dt.date(2020, 5, 8) if year == 2020 else first_mon, last(8, 31)}
    h |= {dt.date(2022, 6, 2), dt.date(2022, 6, 3), dt.date(2022, 9, 19)} if year == 2022 else {last(5, 31)}
    if year == 2023:
        h.add(dt.date(2023, 5, 8))
    h.add(_weekday_sub(dt.date(year, 1, 1)))
    xmas, box = dt.date(year, 12, 25), dt.date(year, 12, 26)
    if xmas.weekday() == 5:
        h |= {dt.date(year, 12, 27), dt.date(year, 12, 28)}
    elif xmas.weekday() == 6:
        h |= {dt.date(year, 12, 26), dt.date(year, 12, 27)}
    elif box.weekday() == 5:
        h |= {xmas, dt.date(year, 12, 28)}
    else:
        h |= {xmas, box}
    return h


def london_shut(d):
    d = pd.Timestamp(d).date()
    return d in uk_bank_holidays(d.year) or (d.month == 12 and d.day in (24, 31))


def london_close_min(d):
    """16:30 London on date d, as a New York minute of the day."""
    t = pd.Timestamp(pd.Timestamp(d).strftime('%Y-%m-%d') + ' 16:30', tz='Europe/London').tz_convert('America/New_York')
    return t.hour * 60 + t.minute


# ---------------------------------------------------------------- tables (no outcome until `signed`)
def rank_top(x, ref=REF, min_ref=MIN_REF):
    """Pure, causal: share of the prior `ref` values (at least `min_ref`) strictly below each |value|; NaN before enough history."""
    a = np.abs(np.asarray(x, float)); out = np.full(len(a), np.nan)
    for i in range(len(a)):
        p = a[max(0, i - ref):i]; p = p[np.isfinite(p)]
        if len(p) >= min_ref and np.isfinite(a[i]):
            out[i] = float((p < a[i]).mean())
    return out


def cash_index(B):
    C = B[(B.et >= C0) & (B.et <= 959)]
    return C.set_index(['trade_date', 'et'])[['open', 'close']].sort_index()


def _at(I, dates, mins, col):
    k = pd.MultiIndex.from_arrays([pd.to_datetime(dates), np.asarray(mins, int)])
    return I[col].reindex(k).to_numpy(float)


def lc_table(B, T):
    D = T[T.usable & T.adr.notna()].reset_index()[['trade_date', 'adr']]
    D = D[~D.trade_date.map(london_shut)].reset_index(drop=True); D['t'] = D.trade_date.map(london_close_min).astype(int); I = cash_index(B)
    o930 = _at(I, D.trade_date, np.full(len(D), C0), 'open'); pre = _at(I, D.trade_date, D.t - 1, 'close'); e = _at(I, D.trade_date, D.t, 'open')
    D['M'] = (pre - o930) / D.adr
    for name, m in (('R', D.t + HOLD), ('R60', D.t + 60), ('Rcl', np.full(len(D), EXIT_CL))):
        D[name] = (_at(I, D.trade_date, m, 'open') - e) / D.adr
    pre_c = _at(I, D.trade_date, np.full(len(D), 689), 'close'); e_c = _at(I, D.trade_date, np.full(len(D), 690), 'open'); x_c = _at(I, D.trade_date, np.full(len(D), 810), 'open')
    D['M_clock'], D['R_clock'] = (pre_c - o930) / D.adr, (x_c - e_c) / D.adr                 # the same measure at 11:30 New York whatever London does (the clock control)
    D = D[np.isfinite(D.M) & np.isfinite(D.R) & (D.M != 0)].reset_index(drop=True); D['rank'] = rank_top(D.M.to_numpy()); D['mismatch'] = D.t != 690
    return D


def rs_table(BN, TN, BE, TE):
    def leg(B, T):
        D = T[T.usable & T.adr.notna()].reset_index()[['trade_date', 'adr']]; I = cash_index(B)
        o, c, e, x = (_at(I, D.trade_date, np.full(len(D), m), col) for m, col in ((C0, 'open'), (RS_T - 1, 'close'), (RS_T, 'open'), (EXIT_CL, 'open')))
        return D.assign(z=(c - o) / D.adr, R=(x - e) / D.adr)
    D = leg(BN, TN).merge(leg(BE, TE), on='trade_date', suffixes=('_nq', '_es'))
    D['RS'] = D.z_nq - D.z_es; D = D[np.isfinite(D.RS) & np.isfinite(D.R_nq) & np.isfinite(D.R_es) & (D.RS != 0)].reset_index(drop=True); D['rank'] = rank_top(D.RS.to_numpy())
    return D


def tests_of(LC, RS):
    """The four counted series (signed outcome, ADR20 units) and their days."""
    s, t = np.sign(LC.M), np.sign(RS.RS); top, rtop = LC['rank'] >= 2 / 3, RS['rank'] >= 2 / 3
    return {'LC1': (s * LC.R, LC.trade_date), 'LC2': ((s * LC.R)[top], LC.trade_date[top]),
            'RS1': ((t * (RS.R_nq - RS.R_es))[rtop], RS.trade_date[rtop]), 'RS2': ((t * RS.R_nq)[rtop], RS.trade_date[rtop])}


# ---------------------------------------------------------------- statistics
def two_sided(x, d):
    x = np.asarray(x, float); a = L.one(x, d, HALF); b = L.one(-x, d, HALF)
    return a, min(1.0, 2 * min(a['p_one'], b['p_one']))


def verdict(mean, p_holm, p_raw, halves, eras):
    s = np.sign(mean); same = all(h is not None and np.sign(h) == s for h in halves); k = sum(1 for e in eras if e is not None and np.sign(e) == s)
    if p_holm <= ALPHA and same and k >= 2:
        return 'SHOWN'
    return 'LEAN' if p_raw <= ALPHA and same else 'NOT SHOWN'


def era_means(x, d):
    y = pd.to_datetime(pd.Series(np.asarray(d))).dt.strftime('%Y-%m-%d').to_numpy(); x = np.asarray(x, float)
    return [float(x[(y >= a) & (y <= b)].mean()) if ((y >= a) & (y <= b)).sum() >= 20 else None for _, a, b in ERAS]


def stats(LC, RS):
    T = tests_of(LC, RS); raw = {k: two_sided(*v) for k, v in T.items()}; order = sorted(raw, key=lambda k: raw[k][1]); holm, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (N_TESTS - i) * raw[k][1])); holm[k] = run
    res = {}
    for k, (x, d) in T.items():
        r, p = raw[k]; er = era_means(x, d); m = float(r['mean'])
        res[k] = dict(verdict=verdict(m, holm[k], p, r['halves'], er), n=int(r['n']), days=int(r['days']), mean_adr=round(m, 5), p_two=round(p, 4), p_holm=round(holm[k], 4),
                      ci90_adr=[round(v, 5) for v in r['ci90']], halves=[None if h is None else round(h, 5) for h in r['halves']], eras=[None if e is None else round(e, 5) for e in er],
                      found_80pct_adr=round(float(r['found_80pct']), 5), with_share=round(float((np.asarray(x) > 0).mean()), 3),
                      usd_found_direction=(usd(abs(m) - COST_NOW) if k != 'RS1' else None), direction=('continue' if m > 0 else 'reverse'))
    D = {}
    s = np.sign(LC.M); top = LC['rank'] >= 2 / 3
    for lab, q in (('LC hold 60 min, all', None), ('LC to 15:55, all', None)):
        col = 'R60' if '60' in lab else 'Rcl'; x = (s * LC[col]).to_numpy(float); D[lab] = dict(n=int(np.isfinite(x).sum()), mean_adr=round(float(np.nanmean(x)), 5), usd=usd(np.nanmean(x)))
    for lab, q in (('LC weeks the clocks differ (London 12:30 NY)', LC.mismatch), ('LC ordinary weeks (11:30 NY)', ~LC.mismatch), ('LC strong mornings, up', top & (LC.M > 0)), ('LC strong mornings, down', top & (LC.M < 0))):
        x = (s * LC.R)[q]; D[lab] = dict(n=int(q.sum()), mean_adr=round(float(x.mean()), 5) if q.sum() else None)
    q = LC.mismatch; x = (np.sign(LC.M_clock) * LC.R_clock)[q].to_numpy(float); nf = int(np.isfinite(x).sum()); D['LC clock control: 11:30 NY on the weeks London closes at 12:30'] = dict(n=nf, mean_adr=round(float(np.nanmean(x)), 5) if nf else None)
    t = np.sign(RS.RS); rtop = RS['rank'] >= 2 / 3
    for lab, q in (('RS all days, NQ leg', None), ('RS all days, spread', None)):
        x = t * (RS.R_nq if 'NQ' in lab else RS.R_nq - RS.R_es); D[lab] = dict(n=int(len(x)), mean_adr=round(float(x.mean()), 5))
    for lab, q in (('RS strong, NQ led (long NQ)', rtop & (RS.RS > 0)), ('RS strong, NQ lagged (short NQ)', rtop & (RS.RS < 0))):
        x = (t * RS.R_nq)[q]; D[lab] = dict(n=int(q.sum()), mean_adr=round(float(x.mean()), 5) if q.sum() else None, usd=usd(x.mean()) if q.sum() else None)
    res['described'] = D
    return res


def show(res):
    for k in ('LC1', 'LC2', 'RS1', 'RS2'):
        print(k, json.dumps(res[k]))
    for k, v in res['described'].items():
        print('  ', k, json.dumps(v))


# ---------------------------------------------------------------- stages
def load():
    BN, BE = L.load('NQ', LO, HI), L.load('ES', LO, HI)
    mk = lambda B: L.sessions(B, mask=(B.et >= C0) & (B.et <= 959), min_bars=300)   # noqa: E731
    return BN, mk(BN), BE, mk(BE)


def _log(kind_tests, label, ref, notes):
    lk = L.log_look(dict(family=FAMILY, dataWindow=f'{LO}..{HI} NQ + ES 1-min bars', kind='EXPLORE', tests=kind_tests, label=label, script='scripts/edge_plan/higher_tf.py',
                         prereg=PREREG, claimSlug=CLAIM, ref=ref, notes=notes))
    assert lk is not None, 'the look was not logged: nothing is read'
    return lk


def count():
    """Power, before the look: day counts and the UNSIGNED spread of each holding move (no sign, so no answer to either question)."""
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_count.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(_log(0, 'rows 377 / 378 count: day counts and the unsigned spread of the holding moves, for power (no signed outcome)', 'register rows 377-378 count', {'power_only': True})))
    BN, TN, BE, TE = load(); LC, RS = lc_table(BN, TN), rs_table(BN, TN, BE, TE); from scipy.stats import norm
    z = norm.ppf(1 - ALPHA / N_TESTS / 2) + norm.ppf(0.80); out = dict(look=open(mk).read().strip(), lc_days=int(len(LC)), lc_strong=int((LC['rank'] >= 2 / 3).sum()), lc_mismatch_days=int(LC.mismatch.sum()),
                                                                     london_shut_dropped=int(TN.usable.sum() - len(LC)), rs_days=int(len(RS)), rs_strong=int((RS['rank'] >= 2 / 3).sum()))
    for k, x, n in (('LC1', LC.R, len(LC)), ('LC2', LC.R[LC['rank'] >= 2 / 3], None), ('RS1', (RS.R_nq - RS.R_es)[RS['rank'] >= 2 / 3], None), ('RS2', RS.R_nq[RS['rank'] >= 2 / 3], None)):
        x = np.asarray(x, float); se = float(np.sqrt(np.mean(x ** 2)) / np.sqrt(len(x))); out[k] = dict(n=len(x), finds_adr=round(z * se, 4), finds_usd=usd(z * se) if k != 'RS1' else None)
    print(json.dumps(out)); json.dump(out, open(os.path.join(OUT, 'count.json'), 'w'), indent=1)


def _walk(seed):
    B = M_._fine(seed).reset_index(drop=True); return B, L.sessions(B, mask=(B.et >= C0) & (B.et <= 959), min_bars=300)


def walks(n=12):
    """Memoryless random walks (one pace all day, no clock): every counted series should read about zero; NQ and ES legs from different seeds."""
    acc = {k: [] for k in ('LC1', 'LC2', 'RS1', 'RS2')}
    for s in range(900, 900 + n):
        BN, TN = _walk(s); BE, TE = _walk(s + 500); T = tests_of(lc_table(BN, TN), rs_table(BN, TN, BE, TE))
        for k, (x, _) in T.items():
            acc[k].append(np.asarray(x, float))
    for k, v in acc.items():
        per = [a.mean() for a in v if len(a)]; x = np.concatenate(v); print(f'{k}: n {len(x)} | mean {x.mean():+.5f} ADR20 | se over walks {np.std(per, ddof=1) / np.sqrt(len(per)):.5f}')


def second(B, d, t, hold):
    """Second method on raw rows (no index): the morning move and the holding move of one day."""
    S = B[(B.trade_date == pd.Timestamp(d)) & (B.et >= C0) & (B.et <= 959)]; g = lambda m, c: float(S.loc[S.et == m, c].iloc[0]) if (S.et == m).any() else np.nan   # noqa: E731
    return g(t - 1, 'close') - g(C0, 'open'), g(t + hold, 'open') - g(t, 'open')


def run():
    os.makedirs(OUT, exist_ok=True); lk = os.path.join(OUT, 'look.txt'); assert not os.path.exists(os.path.join(OUT, 'result.json')), 'the look is spent'; assert os.path.exists(os.path.join(OUT, 'count.json')), 'run count first'
    look = int(open(lk).read()) if os.path.exists(lk) else _log(N_TESTS, 'rows 377 / 378: the London close (morning move continue or reverse, 120 min) and NQ against ES in the first hour (10:30 to 15:55); four counted tests, two-sided, Holm 0.10',
                                                               'register rows 377-378', {'tests': ['LC1', 'LC2', 'RS1', 'RS2']})
    open(lk, 'w').write(str(look)); print('look', look, flush=True)
    BN, TN, BE, TE = load(); LC, RS = lc_table(BN, TN), rs_table(BN, TN, BE, TE); LC.to_parquet(os.path.join(OUT, 'lc.parquet')); RS.to_parquet(os.path.join(OUT, 'rs.parquet'))
    bad = 0; rng = np.random.default_rng(377)
    for i in rng.choice(len(LC), size=300, replace=False):
        r = LC.iloc[int(i)]; m, x = second(BN, r.trade_date, int(r.t), HOLD); bad += not (np.isclose(m / r.adr, r.M) and np.isclose(x / r.adr, r.R))
    for i in rng.choice(len(RS), size=300, replace=False):
        r = RS.iloc[int(i)]; a, b = second(BN, r.trade_date, RS_T, EXIT_CL - RS_T); c, e = second(BE, r.trade_date, RS_T, EXIT_CL - RS_T)
        bad += not (np.isclose(a / r.adr_nq - c / r.adr_es, r.RS) and np.isclose(b / r.adr_nq, r.R_nq) and np.isclose(e / r.adr_es, r.R_es))
    print('second method: 600 days rebuilt from raw rows, mismatches', bad, flush=True)
    assert bad == 0, f'{bad} of 600 days differ between the two methods: no result is computed (J237 optional 1)'
    res = stats(LC, RS); res['look'] = look; res['audit'] = dict(rebuilt=600, mismatches=int(bad)); json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str); show(res)


def selftest():
    got = sorted(str(d) for y in range(2021, 2026) for d in uk_bank_holidays(y)); assert got == OFFICIAL_2021_25, sorted(set(got) ^ set(OFFICIAL_2021_25))   # 1 the rules equal gov.uk 2021-2025
    assert dt.date(2020, 5, 8) in uk_bank_holidays(2020) and dt.date(2020, 5, 4) not in uk_bank_holidays(2020) and dt.date(2020, 12, 28) in uk_bank_holidays(2020)   # 2 2020: VE day; Boxing Day on a Saturday
    assert london_close_min('2024-07-10') == 690 and london_close_min('2024-03-12') == 750 and london_close_min('2024-10-30') == 750 and london_close_min('2024-11-05') == 690   # 3 the clock gaps
    assert london_shut('2024-12-24') and london_shut('2024-08-26') and not london_shut('2024-08-27')                                                                  # 4 half days and bank holidays
    r = rank_top(np.r_[np.arange(1, 101, dtype=float), 100.5, -0.5], ref=250, min_ref=100); assert np.isnan(r[99]) and r[100] == 1.0 and r[101] == 0.0                 # 5 causal rank, |value|
    d = pd.Timestamp('2024-07-10'); mins = np.arange(-360, 1020); et = (mins % 1440)
    B = pd.DataFrame({'trade_date': d, 'et': et, 'open': 1000.0 + mins, 'close': 1001.0 + mins})                                                                      # price rises 1 a minute
    T = pd.DataFrame({'trade_date': [d], 'adr': [100.0], 'usable': [True]}).set_index('trade_date')
    LC = lc_table(B, T); assert len(LC) == 1 and np.isclose(LC.M[0], (1001 + 689 - (1000 + 570)) / 100) and np.isclose(LC.R[0], 1.2)                               # 6 morning move to 11:29's close; 120 minutes from 11:30's open
    RS = rs_table(B, T, B.assign(open=B.open * 0 + 5, close=B.close * 0 + 5), T); assert len(RS) == 1 and RS.RS[0] > 0 and np.isclose(RS.R_nq[0], (955 - 630) / 100)  # 7 NQ led a flat ES; the NQ leg 10:30 -> 15:55
    assert verdict(0.02, 0.05, 0.01, [0.01, 0.03], [0.01, -0.01, 0.02]) == 'SHOWN' and verdict(-0.02, 0.2, 0.05, [-0.01, -0.02], [None, None, None]) == 'LEAN' and verdict(0.02, 0.05, 0.01, [0.01, -0.01], [0.1, 0.1, 0.1]) == 'NOT SHOWN'   # 8
    print('selftest: 8 cases pass')


if __name__ == '__main__':
    import tpo_value_edge_managed as M_  # noqa: E402  (the random walk, walks stage only)
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    {'selftest': selftest, 'walks': lambda: walks(int(sys.argv[2]) if len(sys.argv) > 2 else 12), 'count': count, 'run': run}[st]()
