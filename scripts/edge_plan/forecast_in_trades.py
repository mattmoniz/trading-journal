"""The move-size forecast inside the two proven trades (register row 356; FROZEN prereg docs/FORECAST_IN_TRADES_PREREG_20261206.md; family
forecast_in_trades_20261206). T1: the strong open with stop and target set from the forecast against the trade as it is, per unit of risk. T2: break and
run, dollars a trade with the forecast at entry HIGH against LOW for that time of day. NQ, 2019-12-16 (the forecast's first day) to 2025-05-16.
The forecast file is opened through t5a_break_inside.load (prediction columns only) and cut to 2025-05-16 as the first step; no bar after that date and
none of 2010-2016 is read.
Stages:  selftest  made-up numbers only.   probe  counts only, no outcome.   run  logs the look FIRST.   audit  plain recounts.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/forecast_in_trades.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bad_days as BD  # noqa: E402                  prior_rank(), third()
import older_years_checks as OYC  # noqa: E402       one(): dollars, band, one-sided house p, halves, years
import opening_half_hour_sealed as S  # noqa: E402   log_look
import overnight_busy_quiet as OBQ  # noqa: E402     diff_test(): two groups, whole days then months resampled
import roster_priority as RP  # noqa: E402           the saved books, bars(), the dollar convention
import target_extender as TE  # noqa: E402           holm(), last_same_contract()
import target_ratio_sweep as TR  # noqa: E402        walk(): the house walker

sys.path.insert(0, os.path.join(RP.ROOT, 'scripts', 'stat_model')); sys.path.insert(0, os.path.join(RP.ROOT, 'scripts', 'stat_model', 'next_tests'))

FAMILY = CLAIM = 'forecast_in_trades_20261206'; PREREG = 'docs/FORECAST_IN_TRADES_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/forecast_in_trades.py'
OUT = os.path.join(RP.ROOT, 'scratch', 'edge_plan', 'forecast_in_trades'); HI, HALF, ADR_NOW, COST, NS, NAN = pd.Timestamp(RP.HI), '2023-01-01', RP.ADR_NOW, RP.COST, RP.NS, float('nan')
MAX_AGE, U_WIN, U_MIN, F_LO, F_HI, R_WIN, R_MIN, ALPHA = 30, 60, 20, 0.5, 2.0, 250, 60, 0.05
sess_min = lambda mod: (np.asarray(mod) - 1080) % 1440                                              # noqa: E731  minutes since 18:00 ET (rises through a session)


# ---------------------------------------------------------------- the forecast (no outcome)
def forecast():
    """Every NQ size forecast up to 2025-05-16: trade date, decision instant (UTC ns), minutes since 18:00 ET, the forecast (log of the next 2-hour range over ADR20)."""
    cache = os.path.join(OUT, 'forecast.parquet')
    if os.path.exists(cache):
        return pd.read_parquet(cache)
    import t5a_break_inside as TB
    m, st = TB.load('NQ'); del st; m = m[m.trade_date <= HI]                                         # nothing after 2025-05-16 goes any further
    ts = pd.DatetimeIndex(m.decision_ts).tz_convert('UTC'); et = ts.tz_convert('America/New_York')
    F = pd.DataFrame(dict(day=pd.to_datetime(m.trade_date.to_numpy()), dec_ns=ts.tz_localize(None).as_unit('ns').asi8, sm=sess_min(et.hour * 60 + et.minute), pred=m.pred_model.to_numpy(float)))
    F = F[np.isfinite(F.pred)].sort_values(['day', 'dec_ns']).reset_index(drop=True); assert F.day.max() <= HI and (F.groupby('day').sm.diff().dropna() >= 0).all()
    os.makedirs(OUT, exist_ok=True); F.to_parquet(cache); return F


class Fc:
    def __init__(self, F):
        g = list(F.groupby('day', sort=True)); self.days = [d for d, _ in g]; self.pos = {d: i for i, d in enumerate(self.days)}
        self.sm = [x.sm.to_numpy() for _, x in g]; self.dec = [x.dec_ns.to_numpy() for _, x in g]; self.pred = [x.pred.to_numpy(float) for _, x in g]

    def at(self, i, sm, dec_ns=None):
        """Session i: the last forecast at or before session minute sm (and at or before the instant dec_ns when given), at most MAX_AGE minutes old."""
        j = int(np.searchsorted(self.sm[i], sm, side='right')) - 1
        if dec_ns is not None:
            j = min(j, int(np.searchsorted(self.dec[i], dec_ns, side='right')) - 1)
        return float(self.pred[i][j]) if j >= 0 and sm - self.sm[i][j] <= MAX_AGE else NAN

    def read(self, day, entry_ns, sm):
        """(forecast at the entry, its usual level at that clock minute over the U_WIN sessions before). Earlier sessions only."""
        i = self.pos.get(pd.Timestamp(day))
        if i is None:
            return NAN, NAN
        p = self.at(i, sm, entry_ns)
        if p != p:
            return NAN, NAN
        prior = [v for v in (self.at(k, sm) for k in range(max(0, i - U_WIN), i)) if v == v]
        return p, (float(np.median(prior)) if len(prior) >= U_MIN else NAN)


def attach(T, fc):
    et = pd.to_datetime(T.entry_ns.to_numpy(), utc=True).tz_convert('America/New_York'); T['sm'] = sess_min(et.hour * 60 + et.minute)
    pu = [fc.read(d, int(e), int(s)) for d, e, s in zip(T.day, T.entry_ns, T.sm)]; T['pred'] = [a for a, _ in pu]; T['usual'] = [b for _, b in pu]
    T['rel'] = T.pred - T.usual; T['f'] = np.clip(np.exp(T.rel), F_LO, F_HI); return T


# ---------------------------------------------------------------- the two books
def so_table(B, fc, first):
    E = pd.read_parquet(RP.SO_BOOK); E = E[E.fifth.astype(bool)].copy(); E['day'] = pd.to_datetime(E.trade_date); E = E[(E.day >= first) & (E.day <= HI)].reset_index(drop=True)
    ns, k = B.ns.to_numpy(), B.contract.to_numpy(); i0 = np.searchsorted(ns, E.start_ns.to_numpy()); i1 = np.searchsorted(ns, E.start_ns.to_numpy() + RP.SO_HORIZON * NS)
    T = pd.DataFrame(dict(a=i0, e=[TE.last_same_contract(k, int(a), int(b)) for a, b in zip(i0, i1)], side=E.s.to_numpy(int), entry=E.entry.to_numpy(float), adr=E.adr.to_numpy(float), gross=E.gross.to_numpy(float),
                          day=E.day.to_numpy(), entry_ns=E.start_ns.to_numpy()))
    return attach(T, fc)


def br_table(B, fc, first):
    Z = pd.read_parquet(RP.BR_BOOK).copy(); Z['day'] = pd.to_datetime(Z.trade_date); Z = Z[(Z.day >= first) & (Z.day <= HI)].reset_index(drop=True); ns = B.ns.to_numpy(); a = np.searchsorted(ns, Z.ns.to_numpy()) + 1
    T = pd.DataFrame(dict(a=a, side=Z.side.to_numpy(int), adr=Z.adr.to_numpy(float), gross=Z.gross.to_numpy(float), risk=Z.risk.to_numpy(float), day=Z.day.to_numpy(), entry_ns=ns[a]))
    T['usd'] = 2.0 * (T.gross / T.adr * ADR_NOW - COST); T['stop_usd'] = 2.0 * T.risk / T.adr * ADR_NOW; T = attach(T, fc)
    T['third'] = BD.third(BD.prior_rank(T.rel.to_numpy(float), R_WIN, R_MIN)); return T


def so_arms(bars, T):
    """Per strong-open trade: points and exit code (+1 target, -1 stop, 0 clock) as it is, and with stop and target at 0.25 x ADR20 x f."""
    o, h, l, c = bars; n = len(T); gf = np.zeros(n); gs = np.zeros(n); cf = np.zeros(n, int); cs = np.zeros(n, int)
    for i, r in enumerate(T.itertuples()):
        d = RP.SO_K * r.adr; px, cf[i] = TR.walk(o, h, l, c, r.a, r.e, r.side, r.entry - r.side * d, r.entry + r.side * d); gf[i] = r.side * (px - r.entry)
        d = d * r.f; px, cs[i] = TR.walk(o, h, l, c, r.a, r.e, r.side, r.entry - r.side * d, r.entry + r.side * d); gs[i] = r.side * (px - r.entry)
    return gf, gs, cf, cs


def per_risk(g, adr, mult):
    """A trade's result after the 1-point cost, per unit of its own stop, both at today's ADR20."""
    return (np.asarray(g, float) / np.asarray(adr, float) * ADR_NOW - COST) / (RP.SO_K * ADR_NOW * np.asarray(mult, float))


def verdict(p_raw, p_holm, h):
    same = (h[0] > 0 and h[1] > 0) or (h[0] < 0 and h[1] < 0)
    return 'SHOWN' if (p_holm < ALPHA and same) else ('LEAN' if (p_raw < ALPHA and same) else 'NOT SHOWN')


def load():
    F = forecast(); fc = Fc(F); first = F.day.min(); B = RP.bars(); bars = tuple(B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close'))
    return F, fc, B, bars, so_table(B, fc, first), br_table(B, fc, first)


# ---------------------------------------------------------------- stages
def probe():
    F, fc, B, bars, SO, BR = load(); ok = np.isfinite(SO.rel.to_numpy(float)); f = SO.f.to_numpy(float)[ok]; res = dict(forecast_rows=int(len(F)), first=str(F.day.min().date()), last=str(F.day.max().date()), sessions=int(F.day.nunique()))
    res['so'] = dict(trades=int(len(SO)), no_forecast=int(SO.pred.isna().sum()), no_usual=int((SO.pred.notna() & SO.usual.isna()).sum()), used=int(ok.sum()), to_2022=int((ok & (SO.day < HALF).to_numpy()).sum()),
                     f_quartiles=[round(float(v), 3) for v in np.percentile(f, [10, 25, 50, 75, 90])], clipped=float(((f <= F_LO) | (f >= F_HI)).mean()), f_mean=float(f.mean()))
    t = BR.third.to_numpy(float); res['br'] = dict(trades=int(len(BR)), no_forecast=int(BR.pred.isna().sum()), no_usual=int((BR.pred.notna() & BR.usual.isna()).sum()), ranked=int(np.isfinite(t).sum()),
                                                  high=int((t == 1).sum()), low=int((t == -1).sum()), high_to_2022=int(((t == 1) & (BR.day < HALF).to_numpy()).sum()), low_to_2022=int(((t == -1) & (BR.day < HALF).to_numpy()).sum()))
    print(json.dumps(res, indent=1)); json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)


def run():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'2019-12-16..{RP.HI} NQ: the saved strong-open and break books with the T5A size forecast at entry', kind='EXPLORE', tests=2,
                                                 label='Row 356: the move-size forecast inside the two proven trades (T1 forecast-sized stop and target on the strong open; T2 break and run by the forecast at entry)',
                                                 script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes='Holm over 2; described cuts beside'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); F, fc, B, bars, SO, BR = load(); res = {}
    S1 = SO[np.isfinite(SO.rel.to_numpy(float))].reset_index(drop=True); gf, gs, cf, cs = so_arms(bars, S1); same = float(np.isclose(gf, S1.gross.to_numpy(float)).mean()); adr = S1.adr.to_numpy(float); f = S1.f.to_numpy(float)
    rf, rs = per_risk(gf, adr, 1.0), per_risk(gs, adr, f); x = RP.SO_K * (rs - rf); t1 = OYC.one(x, S1.day.to_numpy(), HALF); late = (S1.day >= HALF).to_numpy()
    usd_f, usd_s = 2.0 * (gf / adr * ADR_NOW - COST), 2.0 * (gs / adr * ADR_NOW - COST); mix = lambda c: [round(float((c == v).mean()), 3) for v in (1, -1, 0)]  # noqa: E731
    B2 = BR[np.isfinite(BR.third.to_numpy(float))].reset_index(drop=True); t = B2.third.to_numpy(float); u = B2.usd.to_numpy(float); d2 = B2.day.to_numpy(); hh = (B2.day < HALF).to_numpy()
    t2 = OBQ.diff_test(u, t == 1, t == -1, d2); h2 = [float(u[(t == 1) & m].mean() - u[(t == -1) & m].mean()) for m in (hh, ~hh)]
    hp = TE.holm([t1['p_one'], t2['p_two']]); v1 = verdict(t1['p_one'], hp[0], t1['halves']) if t1['usd'] > 0 else 'NOT SHOWN'; v2 = verdict(t2['p_two'], hp[1], h2)
    print(f"T1 strong open, {len(S1)} trades (as-it-is arm equals the saved book on {100 * same:.1f}%): forecast-sized minus as it is, per unit of risk at the standard stake: ${t1['usd']:+.2f} a trade "
          f"(90% {t1['ci90'][0]:+.1f} to {t1['ci90'][1]:+.1f}), p {t1['p_one']:.4f}, Holm {hp[0]:.4f}, halves {t1['halves'][0]:+.1f} / {t1['halves'][1]:+.1f}, finds {t1['found_80pct_usd']:.0f} 4 times in 5 -> {v1}")
    print(f"   per unit of risk: as it is {rf.mean():+.4f} (${rf.mean() * 2 * RP.SO_K * ADR_NOW:+.1f}), forecast-sized {rs.mean():+.4f} (${rs.mean() * 2 * RP.SO_K * ADR_NOW:+.1f}); 2023-25 {rf[late].mean():+.4f} / {rs[late].mean():+.4f}")
    print(f"   dollars at each version's own stake: as it is {usd_f.mean():+.2f} (spread {usd_f.std():.0f}), forecast-sized {usd_s.mean():+.2f} (spread {usd_s.std():.0f}); f mean {f.mean():.3f}, median {np.median(f):.3f}")
    print(f"   ends at target / stop / clock: as it is {mix(cf)}, forecast-sized {mix(cs)}; by year {t1['by_year']}")
    print(f"T2 break and run, {len(B2)} ranked trades: HIGH {u[t == 1].mean():+.2f} (n {int((t == 1).sum())}), MID {u[t == 0].mean():+.2f} (n {int((t == 0).sum())}), LOW {u[t == -1].mean():+.2f} (n {int((t == -1).sum())}); "
          f"HIGH minus LOW {t2['diff']:+.2f} (90% {t2['ci90'][0]:+.1f} to {t2['ci90'][1]:+.1f}), p {t2['p_two']:.4f}, Holm {hp[1]:.4f}, halves {h2[0]:+.1f} / {h2[1]:+.1f}, finds {t2['mde80']:.0f} 4 times in 5 -> {v2}")
    pu = (B2.usd / B2.stop_usd).to_numpy(float); yr = pd.DatetimeIndex(d2).year
    print(f"   per unit of its own stop: HIGH {pu[t == 1].mean():+.3f}, MID {pu[t == 0].mean():+.3f}, LOW {pu[t == -1].mean():+.3f}; stop dollars HIGH {B2.stop_usd[t == 1].median():.0f} / LOW {B2.stop_usd[t == -1].median():.0f}; "
          f"by year HIGH minus LOW { {int(y): round(float(u[(t == 1) & (yr == y)].mean() - u[(t == -1) & (yr == y)].mean()), 1) for y in sorted(set(yr))} }")
    S1['third'] = BD.third(BD.prior_rank(S1.rel.to_numpy(float), R_WIN, R_MIN)); s3 = S1.third.to_numpy(float); okr = np.isfinite(s3); ds = OBQ.diff_test(usd_f[okr], s3[okr] == 1, s3[okr] == -1, S1.day.to_numpy()[okr])
    print(f"described, strong open as it is by the same thirds: HIGH {usd_f[s3 == 1].mean():+.2f} (n {int((s3 == 1).sum())}), MID {usd_f[s3 == 0].mean():+.2f}, LOW {usd_f[s3 == -1].mean():+.2f} (n {int((s3 == -1).sum())}); "
          f"HIGH minus LOW {ds['diff']:+.2f} (90% {ds['ci90'][0]:+.1f} to {ds['ci90'][1]:+.1f}), p {ds['p_two']:.3f}")
    res = dict(t1=dict(t1, verdict=v1, holm=hp[0], n=int(len(S1)), same_as_book=same, r_fixed=float(rf.mean()), r_scaled=float(rs.mean()), usd_fixed=float(usd_f.mean()), usd_scaled=float(usd_s.mean()), mix_fixed=mix(cf), mix_scaled=mix(cs), f_mean=float(f.mean())),
               t2=dict(t2, verdict=v2, holm=hp[1], halves=h2, high=float(u[t == 1].mean()), mid=float(u[t == 0].mean()), low=float(u[t == -1].mean())), so_sort=ds)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    S1.assign(gf=gf, gs=gs, cf=cf, cs=cs).to_parquet(os.path.join(OUT, 'so_arms.parquet')); B2.to_parquet(os.path.join(OUT, 'br_ranked.parquet'))


def plain_walk(o, h, l, c, a, e, side, entry, d):
    """Written from the prereg's words (not from TR.walk): points made with stop and target d away, out at the close of bar e."""
    for j in range(a, e + 1):
        lo_hit = l[j] <= entry - d; hi_hit = h[j] >= entry + d; stop_hit, tgt_hit = (lo_hit, hi_hit) if side == 1 else (hi_hit, lo_hit)
        if stop_hit:
            px = (min(entry - d, o[j]) if side == 1 else max(entry + d, o[j])); return side * (px - entry), -1
        if tgt_hit:
            px = (max(entry + d, o[j]) if side == 1 else min(entry - d, o[j])); return side * (px - entry), 1
    return side * (c[e] - entry), 0


def audit(n=300, seed=11):
    F, fc, B, bars, SO, BR = load(); o, h, l, c = bars; rg = np.random.default_rng(seed); A = pd.read_parquet(os.path.join(OUT, 'so_arms.parquet')); R = pd.read_parquet(os.path.join(OUT, 'br_ranked.parquet')); bad = 0
    for T in (SO[np.isfinite(SO.pred)], BR[np.isfinite(BR.pred)]):                                    # (1) the forecast at the entry, by a plain filter of the forecast table
        for i in rg.choice(len(T), min(n, len(T)), replace=False):
            r = T.iloc[int(i)]; q = F[(F.day == r.day) & (F.dec_ns <= r.entry_ns)]; q = q[q.sm <= r.sm]; want = float(q.pred.iloc[-1]) if len(q) and r.sm - q.sm.iloc[-1] <= MAX_AGE else NAN; bad += not (abs(want - r.pred) < 1e-12)
    print(f'(1) forecast at the entry, plain filter: {2 * n - bad} of {2 * n} equal', flush=True); bad = 0; pick = rg.choice(len(A), min(n, len(A)), replace=False)
    for i in pick:                                                                                    # (2) both strong-open arms by the plain walker
        r = A.iloc[int(i)]; d = RP.SO_K * r.adr; g1, c1 = plain_walk(o, h, l, c, int(r.a), int(r.e), int(r.side), r.entry, d); g2, c2 = plain_walk(o, h, l, c, int(r.a), int(r.e), int(r.side), r.entry, d * r.f)
        bad += not (abs(g1 - r.gf) < 1e-9 and c1 == r.cf and abs(g2 - r.gs) < 1e-9 and c2 == r.cs and abs(g1 - r.gross) < 1e-6)
    print(f'(2) strong-open arms, plain walker: {len(pick) - bad} of {len(pick)} equal (and the as-it-is arm equals the saved book)', flush=True)
    g = R.groupby('third').usd.agg(['mean', 'size']); res = json.load(open(os.path.join(OUT, 'result.json')))['t2']
    print(f"(3) break and run thirds by a plain group-by: HIGH {g.loc[1.0, 'mean']:+.2f} (run {res['high']:+.2f}), LOW {g.loc[-1.0, 'mean']:+.2f} (run {res['low']:+.2f}); sizes {g['size'].to_dict()}", flush=True)
    i = int(rg.integers(R_MIN + 5, len(BR))); rel = BR.rel.to_numpy(float).copy(); r0 = BD.prior_rank(rel, R_WIN, R_MIN)[i]; rel[i + 1:] = 99.0; print(f'(4) a rank uses earlier trades only: unchanged when every later value is replaced: {BD.prior_rank(rel, R_WIN, R_MIN)[i] == r0 or (r0 != r0)}', flush=True)


def selftest():
    ok = []; day = lambda k: pd.Timestamp('2024-01-01') + pd.Timedelta(days=k)  # noqa: E731
    rows = [dict(day=day(k), dec_ns=k * 10 ** 6 + m, sm=m, pred=(0.1 * k if m == 950 else 9.0)) for k in range(30) for m in (900, 950, 1000)]; fc = Fc(pd.DataFrame(rows))
    ok.append(('the forecast at an entry is the last one at or before it (950 for an entry at 959), not a later one', fc.at(25, 959) == 2.5 and fc.at(25, 1005) == 9.0))
    ok.append(('a forecast more than 30 minutes old is not used', fc.at(25, 981) != fc.at(25, 981) and fc.at(25, 980) == 2.5))
    ok.append(('the instant matters: a forecast stamped after the entry instant is not used (the one before it is then too old, so none)', fc.at(25, 959, 25 * 10 ** 6 + 949) != fc.at(25, 959, 25 * 10 ** 6 + 949) and fc.at(25, 959, 25 * 10 ** 6 + 950) == 2.5))
    p, u = fc.read(day(25), 25 * 10 ** 6 + 959, 959); ok.append(('usual = median of the same minute on the sessions before (0.0 .. 2.4 -> 1.2), today left out', abs(p - 2.5) < 1e-12 and abs(u - 1.2) < 1e-12))
    ok.append(('fewer than 20 earlier sessions: no usual level', fc.read(day(10), 10 * 10 ** 6 + 959, 959)[1] != fc.read(day(10), 10 * 10 ** 6 + 959, 959)[1] and fc.read(day(99), 0, 959)[0] != fc.read(day(99), 0, 959)[0]))
    o = np.array([100.0, 100, 100, 100]); h = np.array([101.0, 103, 109, 100]); l = np.array([99.0, 95.5, 99, 100]); c = np.array([100.0, 100, 108, 100]); T = pd.DataFrame(dict(a=[0], e=[3], side=[1], entry=[100.0], adr=[16.0], f=[2.0]))
    gf, gs, cf, cs = so_arms((o, h, l, c), T); ok.append(('hand walk: the fixed stop (4 away) is hit on bar 2; the forecast-sized one (8 away, f = 2) survives and reaches its target on bar 3', gf[0] == -4.0 and cf[0] == -1 and gs[0] == 8.0 and cs[0] == 1))
    ok.append(('per unit of risk by hand: -4 points on a 4-point stop at ADR 16 -> (-4 / 16 x 910.4 - 1) / 227.6', abs(per_risk([-4.0], [16.0], 1.0)[0] - ((-4.0 / 16 * ADR_NOW - COST) / (0.25 * ADR_NOW))) < 1e-12 and abs(per_risk([8.0], [16.0], 2.0)[0] - ((8.0 / 16 * ADR_NOW - COST) / (0.5 * ADR_NOW))) < 1e-12))
    g, cd = plain_walk(o, h, l, c, 0, 3, 1, 100.0, 4.0); g2, cd2 = plain_walk(o, h, l, c, 0, 3, 1, 100.0, 8.0); ok.append(('the plain walker agrees with the house walker on the hand bars', g == gf[0] and cd == cf[0] and g2 == gs[0] and cd2 == cs[0]))
    rg = np.random.default_rng(3); n = 2400; days = pd.Timestamp('2020-01-01') + pd.to_timedelta(np.arange(n) // 2, 'D'); grp = rg.random(n) < 0.5; x0 = rg.normal(0, 480, n)
    a = OBQ.diff_test(x0 + 120 * grp, grp, ~grp, days); b = OBQ.diff_test(x0, grp, ~grp, days); ok.append((f"a planted 120-dollar gap is found (p {a['p_two']:.4f}); none planted is not (p {b['p_two']:.2f})", a['p_two'] < 0.01 and b['p_two'] > 0.05))
    ok.append(('verdict wording: Holm pass + same-sign halves = SHOWN; raw pass only = LEAN; halves disagree = NOT SHOWN', verdict(0.01, 0.02, [1, 2]) == 'SHOWN' and verdict(0.04, 0.08, [1, 2]) == 'LEAN' and verdict(0.01, 0.02, [1, -2]) == 'NOT SHOWN'))
    for nme, good in ok:
        print('PASS' if good else 'FAIL', nme)
    print(f'self-test {sum(bool(g) for _, g in ok)} of {len(ok)}', flush=True)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'probe': probe, 'run': run, 'audit': audit}.get(stage, lambda: print('stages: selftest | probe | run | audit'))()
