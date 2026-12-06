"""Row 357 (docs/RANGEBOUND_FADE_PREREG_20261206.md): fading a fresh test of the cash session's high or low, sorted by the Brk reading made 30 to 90 minutes earlier.

NQ cash hours, 2019-12-16..2025-05-16. One EXPLORE look, tests 2 (T1 the most rangebound third above zero; T2 that third minus the break-likely third), Holm.
Stages: selftest | probe (counts only) | run (logs the look) | audit.
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bad_days as BD  # noqa: E402                  prior_rank(), third()
import older_years_checks as OYC  # noqa: E402       one(): dollars, band, one-sided house p, halves, years
import opening_half_hour_sealed as S  # noqa: E402   log_look
import overnight_busy_quiet as OBQ  # noqa: E402     diff_test(): two groups, whole days then months resampled
import roster_priority as RP  # noqa: E402           bars(), the dollar convention
import target_extender as TE  # noqa: E402           holm()
import target_ratio_sweep as TR  # noqa: E402        walk(): the house walker

FAMILY = CLAIM = 'rangebound_fade_20261206'; PREREG = 'docs/RANGEBOUND_FADE_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/rangebound_fade.py'
OUT = os.path.join(RP.ROOT, 'scratch', 'edge_plan', 'rangebound_fade'); READ = os.path.join(RP.ROOT, 'scratch', 'edge_plan', 'brk_behaviour', 'readings.parquet')
FIRST, HI, HALF, ADR_NOW, COST, NAN = pd.Timestamp('2019-12-16'), pd.Timestamp(RP.HI), '2023-01-01', RP.ADR_NOW, RP.COST, float('nan')
OPEN_M, CLOSE_M, T_LO, T_HI, FRESH, STOP_K, TGT_K, HOLD, LAG_LO, LAG_HI, R_WIN, R_MIN, TICK, ALPHA = 570, 960, 600, 930, 30, 0.25, 0.5, 120, 30, 90, 250, 60, 0.25, 0.05
WINDOWS = (('10:00-11:29', 600, 689), ('11:30-12:59', 690, 779), ('13:00-15:30', 780, 930))


# ---------------------------------------------------------------- the trade on one cash session
def barriers(side, ext, R):
    """Stop a quarter of the range beyond the old extreme (snapped outward to the tick), target the middle of the range (snapped inward)."""
    return ext - side * math.ceil(STOP_K * R / TICK) * TICK, ext + side * math.floor(TGT_K * R / TICK) * TICK


def settle(o, h, l, c, mins, i, side, ext, R):
    """Entry at the old extreme on bar i. On the entry bar only the stop can be hit; afterwards the house walker. Returns (exit bar, exit price, code)."""
    stop, tgt = barriers(side, ext, R)
    if (h[i] >= stop) if side == -1 else (l[i] <= stop):
        return i, (max(stop, o[i]) if side == -1 else min(stop, o[i])), -1
    e = min(int(np.searchsorted(mins, mins[i] + HOLD, 'right')) - 1, len(mins) - 1)
    if e <= i:
        return i, float(c[i]), 0
    px, cd = TR.walk(o, h, l, c, i + 1, e, side, stop, tgt)
    if cd == 0:
        return e, float(px), 0
    hit = ((h[i + 1:e + 1] >= stop) | (l[i + 1:e + 1] <= tgt)) if side == -1 else ((l[i + 1:e + 1] <= stop) | (h[i + 1:e + 1] >= tgt))
    return i + 1 + int(np.argmax(hit)), float(px), cd


def session(o, h, l, c, mins):
    """One cash session (bars from 09:30). Returns the fades taken as (entry bar, side, old extreme, range, exit bar, exit price, code) and the counts of tests seen."""
    n = len(h); ph, pl = np.maximum.accumulate(h), np.minimum.accumulate(l); H0, L0 = np.r_[NAN, ph[:-1]], np.r_[NAN, pl[:-1]]
    nh, nl = np.r_[True, h[1:] > ph[:-1]], np.r_[True, l[1:] < pl[:-1]]

    def last_before(flag):                                                           # the minute of the last flagged bar strictly before each bar
        k = np.maximum.accumulate(np.where(flag, np.arange(n), -1)); k = np.r_[-1, k[:-1]]
        return np.where(k >= 0, mins[np.maximum(k, 0)], -10 ** 6)
    inw = (mins >= T_LO) & (mins <= T_HI); inw[0] = False; both = nh & nl & inw
    cH, cL = nh & ~nl & inw & (last_before(nh) < mins - FRESH), nl & ~nh & inw & (last_before(nl) < mins - FRESH)
    out, busy, cnt = [], -1, dict(fresh=int((cH | cL).sum()), both=int(both.sum()), while_open=0)
    for i in np.flatnonzero(cH | cL):
        if i <= busy:
            cnt['while_open'] += 1; continue
        side = -1 if cH[i] else 1; ext = float(H0[i] if side == -1 else L0[i]); R = float(H0[i] - L0[i]); j, px, cd = settle(o, h, l, c, mins, int(i), side, ext, R)
        out.append((int(i), side, ext, R, j, px, cd)); busy = j
    return out, cnt


def plain_session(o, h, l, c, mins):
    """The same rule as a bar-by-bar loop written from the document, with its own walk (audit and self-test only)."""
    out = []; hi, lo = h[0], l[0]; mh = ml = mins[0]; open_until = -1; n = len(h)
    for i in range(1, n):
        t = mins[i]; th, tl = h[i] >= hi + TICK, l[i] <= lo - TICK; side = 0
        if T_LO <= t <= T_HI and i > open_until and th != tl:
            if th and t - mh > FRESH:
                side, ext = -1, hi
            elif tl and t - ml > FRESH:
                side, ext = 1, lo
        if side:
            R = hi - lo; stop = ext - side * math.ceil(STOP_K * R / TICK) * TICK; tgt = ext + side * math.floor(TGT_K * R / TICK) * TICK; j, px, cd = i, None, 0
            if (side == -1 and h[i] >= stop) or (side == 1 and l[i] <= stop):
                px, cd = (max(stop, o[i]) if side == -1 else min(stop, o[i])), -1
            else:
                j = i + 1
                while j < n and mins[j] <= t + HOLD:
                    if side == -1 and h[j] >= stop:
                        px, cd = max(stop, o[j]), -1; break
                    if side == 1 and l[j] <= stop:
                        px, cd = min(stop, o[j]), -1; break
                    if side == -1 and l[j] <= tgt:
                        px, cd = min(tgt, o[j]), 1; break
                    if side == 1 and h[j] >= tgt:
                        px, cd = max(tgt, o[j]), 1; break
                    j += 1
                if px is None:
                    j -= 1; px, cd = c[j], 0
            out.append((i, side, float(ext), float(R), j, float(px), cd)); open_until = j
        if th:
            hi, mh = h[i], t
        if tl:
            lo, ml = l[i], t
    return out


# ---------------------------------------------------------------- the reading (no outcome)
def rth_readings():
    R = pd.read_parquet(READ); assert pd.Timestamp(R.trade_date.max()) <= HI and pd.Timestamp(R.trade_date.min()) == FIRST
    return R[(R.part == 'RTH') & np.isfinite(R.p.to_numpy(float))].reset_index(drop=True)


class Rd:
    """The reading in force for an entry: the last cash-hours reading of the same day made 30 to 90 minutes before the entry bar starts."""

    def __init__(self, G):
        et = pd.DatetimeIndex(G.decision_ts).tz_convert('America/New_York'); m = np.asarray(et.hour * 60 + et.minute); p, a = G.p.to_numpy(float), G.adr20.to_numpy(float); self.d = {}
        for day, idx in G.groupby('trade_date').indices.items():
            k = idx[np.argsort(m[idx], kind='stable')]; self.d[pd.Timestamp(day)] = (m[k], p[k], float(a[k][0]))

    def at(self, day, t):
        r = self.d.get(pd.Timestamp(day))
        if r is None:
            return NAN, NAN, NAN
        k = int(np.searchsorted(r[0], t - LAG_LO, 'right')) - 1
        return (NAN, NAN, r[2]) if (k < 0 or t - r[0][k] > LAG_HI) else (float(r[1][k]), float(t - r[0][k]), r[2])


# ---------------------------------------------------------------- the table
def cash(B):
    B = B[(B.trade_date >= FIRST) & (B.trade_date <= HI)]; et = pd.to_datetime(B.ns.to_numpy()).tz_localize('UTC').tz_convert('America/New_York'); m = np.asarray(et.hour * 60 + et.minute)
    k = (m >= OPEN_M) & (m < CLOSE_M); C = B[k].reset_index(drop=True); C['m'] = m[k]; assert (C.groupby('trade_date').contract.nunique() == 1).all() and C.ns.is_monotonic_increasing
    d = C.trade_date.to_numpy(); cut = np.r_[0, np.flatnonzero(d[1:] != d[:-1]) + 1, len(d)]
    return C, list(zip(cut[:-1], cut[1:]))


def table(fn=session):
    C, sl = cash(RP.bars()); rd = Rd(rth_readings()); o, h, l, c = (C[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); m, ns, day = C.m.to_numpy(), C.ns.to_numpy(), C.trade_date.to_numpy()
    rows, cnt = [], dict(days=len(sl), fresh=0, both=0, while_open=0)
    for a, b in sl:
        r = fn(o[a:b], h[a:b], l[a:b], c[a:b], m[a:b]); tr = r[0] if fn is session else r
        if fn is session:
            for k in ('fresh', 'both', 'while_open'):
                cnt[k] += r[1][k]
        for i, side, ext, R, j, px, cd in tr:
            p, age, adr = rd.at(day[a], int(m[a + i])); rows.append(dict(day=pd.Timestamp(day[a]), ns=int(ns[a + i]), m=int(m[a + i]), side=side, ext=ext, R=R, held=int(m[a + j] - m[a + i]), px=px, code=cd, gross=side * (px - ext), p=p, age=age, adr=adr))
    T = pd.DataFrame(rows); T['usd'] = 2.0 * (T.gross / T.adr * ADR_NOW - COST); T['stop_usd'] = 2.0 * np.ceil(STOP_K * T.R / TICK) * TICK / T.adr * ADR_NOW
    return T, cnt


def ranked(T):
    U = T[np.isfinite(T.p.to_numpy(float))].sort_values('ns').reset_index(drop=True); U['rank'] = BD.prior_rank(U.p.to_numpy(float), R_WIN, R_MIN); U['third'] = BD.third(U['rank'].to_numpy(float))
    return U


def verdict(p_raw, p_holm, h, positive=True):
    same = (h[0] > 0 and h[1] > 0) if positive else ((h[0] > 0 and h[1] > 0) or (h[0] < 0 and h[1] < 0))
    return 'SHOWN' if (p_holm < ALPHA and same) else ('LEAN' if (p_raw < ALPHA and same) else 'NOT SHOWN')


def grp(g):
    u = g.usd.to_numpy(float); cd = g.code.to_numpy()
    return dict(n=int(len(g)), usd=float(u.mean()), mix=[round(float((cd == v).mean()), 3) for v in (1, -1, 0)], win=float((u > 0).mean()), win_avg=float(u[u > 0].mean()) if (u > 0).any() else NAN,
                loss_avg=float(u[u <= 0].mean()) if (u <= 0).any() else NAN, stop_usd=float(g.stop_usd.median()), held=float(g.held.median()), p_med=float(g.p.median()), m_med=float(g.m.median()))


# ---------------------------------------------------------------- stages
def probe():
    os.makedirs(OUT, exist_ok=True); T, cnt = table(); U = ranked(T); t = U.third.to_numpy(float); hh = (U.day < HALF).to_numpy(); ok = np.isfinite(t)
    res = dict(cnt, fades=int(len(T)), no_reading_day=int(T.adr.isna().sum()), no_reading_in_window=int((T.adr.notna() & T.p.isna()).sum()), with_reading=int(len(U)), ranked=int(ok.sum()),
               low=int((t == -1).sum()), mid=int((t == 0).sum()), high=int((t == 1).sum()), low_to_2022=int(((t == -1) & hh).sum()), high_to_2022=int(((t == 1) & hh).sum()), sells_at_high=int((U.side == -1).sum()), buys_at_low=int((U.side == 1).sum()),
               windows={nm: int(((U.m >= a) & (U.m <= b)).sum()) for nm, a, b in WINDOWS}, stop_usd_median=float(U.stop_usd.median()), stop_usd_quartiles=[round(float(v)) for v in np.percentile(U.stop_usd, [25, 50, 75])],
               range_over_adr_median=float((U.R / U.adr).median()), reading_median_by_third={k: float(U.p[t == v].median()) for k, v in (('low', -1), ('mid', 0), ('high', 1))},
               entry_minute_median_by_third={k: float(U.m[t == v].median()) for k, v in (('low', -1), ('mid', 0), ('high', 1))}, reading_age_median=float(U.age.median()), days_with_a_fade=int(U.day.nunique()))
    print(json.dumps(res, indent=1)); json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)


def run():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'2019-12-16..{RP.HI} NQ cash hours: fades of a fresh test of the session high / low, with the Brk reading made 30-90 minutes earlier', kind='EXPLORE', tests=2,
                                                 label='Row 357: fading the day high or low when the Brk reading says rangebound (T1 the most rangebound third above zero; T2 that third minus the break-likely third)',
                                                 script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes='Holm over 2; described cuts beside'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); T, cnt = table(); U = ranked(T); d = U.day.to_numpy(); u = U.usd.to_numpy(float); x = u / (2.0 * ADR_NOW); t = U.third.to_numpy(float); hh = (U.day < HALF).to_numpy(); yr = pd.DatetimeIndex(d).year
    allr = OYC.one(x, d, HALF); L, H = t == -1, t == 1; t1 = OYC.one(x[L], d[L], HALF); t2 = OBQ.diff_test(u, L, H, d); h2 = [float(u[L & k].mean() - u[H & k].mean()) for k in (hh, ~hh)]
    hp = TE.holm([t1['p_one'], t2['p_two']]); v1 = verdict(t1['p_one'], hp[0], t1['halves']) if t1['usd'] > 0 else 'NOT SHOWN'; v2 = verdict(t2['p_two'], hp[1], h2, positive=False)
    print(f"all fades with a reading (described): {allr['n']} trades, ${allr['usd']:+.2f} a trade (90% {allr['ci90'][0]:+.1f} to {allr['ci90'][1]:+.1f}), p {allr['p_one']:.3f}, halves {allr['halves'][0]:+.1f} / {allr['halves'][1]:+.1f}, wins {100 * allr['win']:.0f}%")
    print(f"T1 most rangebound third: {t1['n']} trades, ${t1['usd']:+.2f} a trade (90% {t1['ci90'][0]:+.1f} to {t1['ci90'][1]:+.1f}), p {t1['p_one']:.4f}, Holm {hp[0]:.4f}, halves {t1['halves'][0]:+.1f} / {t1['halves'][1]:+.1f}, finds {t1['found_80pct_usd']:.0f} 4 times in 5 -> {v1}")
    print(f"   by year {t1['by_year']}; without the best 20: {t1['without_best20']:+.1f}")
    print(f"T2 LOW minus HIGH: {t2['diff']:+.2f} (90% {t2['ci90'][0]:+.1f} to {t2['ci90'][1]:+.1f}), p {t2['p_two']:.4f}, Holm {hp[1]:.4f}, halves {h2[0]:+.1f} / {h2[1]:+.1f}, finds {t2['mde80']:.0f} 4 times in 5 -> {v2}")
    th = {nm: grp(U[t == v]) for nm, v in (('LOW', -1), ('MID', 0), ('HIGH', 1))}
    for nm, g in th.items():
        print(f"   {nm}: n {g['n']}, ${g['usd']:+.2f}; target / stop / clock {g['mix']}; wins {100 * g['win']:.0f}% avg {g['win_avg']:+.0f}, losers avg {g['loss_avg']:+.0f}; median stop ${g['stop_usd']:.0f}, held {g['held']:.0f} min, reading {g['p_med']:.2f}, entry minute {g['m_med']:.0f}")
    sides = {nm: grp(U[(U.side == s).to_numpy()]) for nm, s in (('sell the high', -1), ('buy the low', 1))}; sides_low = {nm: grp(U[(U.side == s).to_numpy() & L]) for nm, s in (('sell the high', -1), ('buy the low', 1))}
    print('   sides, all: ' + '; '.join(f"{k} n {g['n']} ${g['usd']:+.1f}" for k, g in sides.items()) + ' | in the LOW third: ' + '; '.join(f"{k} n {g['n']} ${g['usd']:+.1f}" for k, g in sides_low.items()))
    win = {}
    for nm, a, b in WINDOWS:
        W = U[(U.m >= a) & (U.m <= b)].reset_index(drop=True); tw = BD.third(BD.prior_rank(W.p.to_numpy(float), R_WIN, R_MIN)); uw = W.usd.to_numpy(float); okw = np.isfinite(tw)
        dt = OBQ.diff_test(uw[okw], tw[okw] == -1, tw[okw] == 1, W.day.to_numpy()[okw]) if ((tw == -1).sum() >= 20 and (tw == 1).sum() >= 20) else None
        win[nm] = dict(n=int(len(W)), usd=float(uw.mean()), low_n=int((tw == -1).sum()), low=float(uw[tw == -1].mean()) if (tw == -1).any() else NAN, high=float(uw[tw == 1].mean()) if (tw == 1).any() else NAN, diff=dt)
        print(f"   {nm}: n {len(W)}, ${uw.mean():+.1f} a trade | thirds ranked inside the window: LOW {win[nm]['low']:+.1f} ({win[nm]['low_n']}), HIGH {win[nm]['high']:+.1f}" + (f", LOW minus HIGH {dt['diff']:+.1f} (90% {dt['ci90'][0]:+.0f} to {dt['ci90'][1]:+.0f}), p {dt['p_two']:.3f}" if dt else ''))
    by = {int(y): [int(((yr == y) & L).sum()), round(float(u[(yr == y) & L].mean()), 1) if ((yr == y) & L).any() else NAN, round(float(u[(yr == y) & H].mean()), 1) if ((yr == y) & H).any() else NAN] for y in sorted(set(yr))}
    print(f"   by year [LOW n, LOW $, HIGH $]: {by}")
    res = dict(counts=cnt, all=allr, t1=dict(t1, verdict=v1, holm=hp[0]), t2=dict(t2, verdict=v2, holm=hp[1], halves=h2), thirds=th, sides=sides, sides_low=sides_low, windows=win, by_year=by)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float); U.to_parquet(os.path.join(OUT, 'fades.parquet'))


def audit(n=600, seed=357_001):
    T, _ = table(); P, _ = table(plain_session); key = ['ns', 'side', 'ext', 'R', 'held', 'px', 'code']
    same = len(T) == len(P) and bool((T[key].to_numpy(float) == P[key].to_numpy(float)).all()); print(f'plain bar-by-bar loop against the script, every session: {len(T)} against {len(P)} fades, identical {same}')
    U = ranked(T); G = rth_readings(); rng = np.random.default_rng(seed); pick = rng.choice(len(U), min(n, len(U)), replace=False); ok = 0; dts = pd.DatetimeIndex(G.decision_ts).tz_localize(None).as_unit('ns').asi8; gd = G.trade_date.to_numpy(); gp = G.p.to_numpy(float)
    for k in pick:
        r = U.iloc[k]; w = (gd == np.datetime64(r.day)) & (dts <= r.ns - LAG_LO * 60 * 10 ** 9) & (dts >= r.ns - LAG_HI * 60 * 10 ** 9); ok += int(w.any() and gp[w][np.argmax(dts[w])] == r.p)
    print(f'the reading at {len(pick)} sampled fades equals a plain time filter of the readings table: {ok} of {len(pick)}; ages {U.age.min():.0f} to {U.age.max():.0f} minutes')
    p = U.p.to_numpy(float); bad = 0
    for k in pick:
        ref = p[max(0, k - R_WIN):k]; rk = ((ref < p[k]).sum() + 0.5 * (ref == p[k]).sum()) / len(ref) if len(ref) >= R_MIN else NAN
        bad += int(not ((np.isnan(rk) and np.isnan(U['rank'].iloc[k])) or rk == U['rank'].iloc[k]))
    f = os.path.join(OUT, 'result.json'); res = json.load(open(f)) if os.path.exists(f) else None; t = U.third.to_numpy(float)
    print(f'ranks from earlier fades only, recomputed by hand: {len(pick) - bad} of {len(pick)}' + (f"; LOW mean {U.usd[t == -1].mean():+.4f} against the result file {res['t1']['usd']:+.4f}, n {int((t == -1).sum())} against {res['t1']['n']}" if res else ''))
    print(f"exit price inside the bar's range on {100 * float(((T.px >= 0) & np.isfinite(T.px)).mean()):.0f}%; stop exits lose, target exits win: {bool((T.gross[T.code == -1] < 0).all() and (T.gross[T.code == 1] > 0).all())}; held at most {int(T.held.max())} minutes")
    u = U.usd.to_numpy(float); print(f"real data, all fades with a reading: {u.mean():+.2f} dollars = {u.mean() / U.stop_usd.mean():+.4f} of the mean stop ({U.stop_usd.mean():.0f} dollars); the same trades reversed (buy the break, same exits, cost paid again): {(-u - 4.0 * COST).mean():+.2f}")
    null_check()


def null_check(n=3000, seed=357_002):
    """Made-up sessions with no drift: the machinery itself must lose no more than the tick it gives away at the fill (audit of a negative result)."""
    rng = np.random.default_rng(seed); mins = np.arange(OPEN_M, CLOSE_M); g, sd = [], []
    for _ in range(n):
        P = (np.round(np.cumsum(rng.normal(0, 2.0, len(mins) * 6)) * 4) / 4 + 20000).reshape(-1, 6); c = P[:, -1]; o = np.r_[20000.0, c[:-1]]; h, l = np.maximum(o, P.max(1)), np.minimum(o, P.min(1))
        for i, side, ext, R, j, px, cd in session(o, h, l, c, mins)[0]:
            g.append(side * (px - ext)); sd.append(math.ceil(STOP_K * R / TICK) * TICK)
    g, sd = np.asarray(g), np.asarray(sd); se = g.std() / np.sqrt(len(g))
    print(f'no-drift made-up sessions: {len(g)} fades, mean {g.mean():+.3f} points (standard error {se:.3f}) against a mean stop of {sd.mean():.1f} points = {g.mean() / sd.mean():+.4f} of a stop; real data: see the run')


def selftest():
    ok = []; mins = np.arange(OPEN_M, CLOSE_M)

    def day(base=105.0, **bars):
        o = np.full(len(mins), base); h, l, c = o.copy(), o.copy(), o.copy(); o[0], h[0], l[0], c[0] = 105.0, 110.0, 100.0, 105.0
        for k, v in bars.items():
            i = int(k[1:]) - OPEN_M; o[i], h[i], l[i], c[i] = v
        return o, h, l, c
    tr, cnt = session(*day(m620=(105, 110.25, 105, 109)), mins); ok.append(('a fresh test of the high is sold at the old high and reaches the middle', tr == [(50, -1, 110.0, 10.0, 51, 105.0, 1)] and cnt == dict(fresh=1, both=0, while_open=0)))
    tr, _ = session(*day(m620=(105, 105, 99.75, 101)), mins); ok.append(('mirror: a fresh test of the low is bought at the old low', tr == [(50, 1, 100.0, 10.0, 51, 105.0, 1)]))
    tr, _ = session(*day(m600=(105, 110.5, 105, 105), m630=(105, 110.75, 105, 105)), mins); ok.append(('a new high 30 minutes before is not fresh', tr == []))
    tr, _ = session(*day(m600=(105, 110.5, 105, 105), m631=(105, 110.75, 105, 105)), mins); ok.append(('31 minutes after the last new high it is; barriers snap to the tick', [x[:4] for x in tr] == [(61, -1, 110.5, 10.5)] and barriers(-1, 110.5, 10.5) == (113.25, 105.25)))
    tr, _ = session(*day(m620=(105, 113, 105, 112)), mins); tr2, _ = session(*day(m620=(113, 113.5, 112, 113)), mins); ok.append(('stopped on the entry bar at the stop, or at the open when it opened beyond', tr[0][4:] == (50, 112.5, -1) and tr2[0][4:] == (50, 113.0, -1)))
    tr, _ = session(*day(m620=(105, 110.25, 104, 104.5), m621=(104.5, 104.5, 104.5, 104.5)), mins); ok.append(('a target touched on the entry bar is not credited there; the next bar fills by the house walker', tr[0][4:] == (51, 104.5, 1)))
    tr, _ = session(*day(base=108.0, m620=(108, 110.25, 108, 108)), mins); ok.append(('no barrier: out at the close 120 minutes later', tr[0][4:] == (170, 108.0, 0)))
    tr, _ = session(*day(base=108.0, m930=(108, 110.25, 108, 108)), mins); tr3, _ = session(*day(base=108.0, m931=(108, 110.25, 108, 108)), mins); ok.append(('15:30 is the last entry bar and the day ends at 15:59', tr[0][4:] == (389, 108.0, 0) and tr3 == []))
    tr, cnt = session(*day(base=108.0, m620=(108, 110.25, 108, 108), m655=(108, 110.5, 108, 108), m800=(108, 110.75, 108, 108)), mins)
    ok.append(('a fresh test while a fade is open is skipped; the next one after the exit is taken', [x[0] for x in tr] == [50, 230] and cnt['while_open'] == 1 and tr[1][2:] == (110.5, 10.5, 350, 108.0, 0)))
    tr, cnt = session(*day(m620=(105, 110.25, 99.75, 105)), mins); ok.append(('a bar through both sides is skipped', tr == [] and cnt['both'] == 1))
    rng = np.random.default_rng(5); same = True
    for _ in range(300):
        P = (np.round(np.cumsum(rng.normal(0, 1.2, len(mins) * 4)) * 4) / 4 + 100).reshape(-1, 4); c = P[:, -1]; o = np.r_[100.0, c[:-1]]; h, l = np.maximum(o, P.max(1)), np.minimum(o, P.min(1)); same &= session(o, h, l, c, mins)[0] == plain_session(o, h, l, c, mins)
    ok.append(('the script equals a plain bar-by-bar loop on 300 made-up sessions', bool(same)))
    d0 = pd.Timestamp('2024-03-05'); mk = lambda hm, p, part='RTH', dd=d0: dict(trade_date=dd, part=part, decision_ts=(dd + pd.Timedelta(minutes=hm)).tz_localize('America/New_York').tz_convert('UTC'), p=p, adr20=100.0)  # noqa: E731
    G = pd.DataFrame([mk(600, 0.2), mk(629, 0.3), mk(630, 0.4), mk(631, 0.5), mk(640, 0.9, 'GLOBEX'), mk(645, 0.95, 'RTH', d0 + pd.Timedelta(days=1))]); rd = Rd(G[G.part == 'RTH'])
    ok.append(('the reading is the last one 30 to 90 minutes old, same day, cash hours', rd.at(d0, 660)[:2] == (0.4, 30.0) and rd.at(d0, 661)[:2] == (0.5, 30.0) and rd.at(d0, 690)[:2] == (0.5, 59.0) and rd.at(d0, 721)[:2] == (0.5, 90.0)
               and np.isnan(rd.at(d0, 722)[0]) and np.isnan(rd.at(d0, 629)[0]) and rd.at(d0, 630)[:2] == (0.2, 30.0) and np.isnan(rd.at(d0 + pd.Timedelta(days=2), 700)[2])))
    ok.append(('dollars: 5 points on a 100-point ADR20 is 2 x (5 / 100 x 910.4 - 1)', abs(2.0 * (5.0 / 100.0 * ADR_NOW - COST) - 89.04) < 1e-9))
    v = rng.random(400); r1 = BD.prior_rank(v, R_WIN, R_MIN); v2 = v.copy(); v2[300:] = 0.0; r2 = BD.prior_rank(v2, R_WIN, R_MIN); ok.append(('ranks use earlier fades only, none before 60', bool(np.isnan(r1[:60]).all() and np.isfinite(r1[60:]).all() and np.array_equal(r1[:300], r2[:300], equal_nan=True) and not np.array_equal(r1[300:], r2[300:]))))
    dd = pd.Timestamp('2020-01-01') + pd.to_timedelta(np.repeat(np.arange(600) * 3, 2), 'D'); e = rng.normal(0, 400, 1200); a = OYC.one((e + 60) / (2 * ADR_NOW), dd, HALF); b = OYC.one((e - e.mean()) / (2 * ADR_NOW), dd, HALF)
    ok.append(('a planted 60 dollars a trade is found, none is not', a['p_one'] < 0.05 and b['p_one'] > 0.3))
    ok.append(('verdict wording', verdict(0.01, 0.02, [1, 1]) == 'SHOWN' and verdict(0.03, 0.06, [1, 1]) == 'LEAN' and verdict(0.01, 0.02, [1, -1]) == 'NOT SHOWN' and verdict(0.01, 0.02, [-1, -1], positive=False) == 'SHOWN' and verdict(0.2, 0.4, [1, 1]) == 'NOT SHOWN'))
    for nm, v in ok:
        print(('ok   ' if v else 'FAIL ') + nm)
    print(f'{sum(bool(v) for _, v in ok)} of {len(ok)}'); sys.exit(0 if all(v for _, v in ok) else 1)


if __name__ == '__main__':
    dict(selftest=selftest, probe=probe, run=run, audit=audit)[sys.argv[1]]()
