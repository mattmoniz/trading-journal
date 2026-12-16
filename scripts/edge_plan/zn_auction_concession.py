"""ZN Treasury-auction concession (register row 528, prereg docs/ZN_AUCTION_CONCESSION_PREREG_20261214.md).
Dealers must take down new 10 / 20 / 30-year supply at the 13:00 ET auction close. Two trades on auction days, a tenth of a ZN each ($100 a point):
  INTO  (short): in at the OPEN of the 1-minute bar starting 10:00 ET, out at the CLOSE of the bar starting 12:58 ET.
  AFTER (long):  in at the OPEN of the bar starting 13:05 ET, out at the CLOSE of the bar starting 14:59 ET.
Bars are stamped at their START (cv-118); ET by tz-aware conversion. Window trade dates 2016-09-12..2025-05-16, nothing later is ever loaded.
Stages: selftest (synthetic only) | counts (unsigned only) | run (the one look; owner only, refuses a second run).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/zn_auction_concession.py <selftest|counts|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('gold_crude', 'quant'):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', p))
import stage_ab  # noqa: E402   SC = stitched bar folder
import validate as QV  # noqa: E402
import evaluate as E  # noqa: E402   instrument('ZN', 'PERSONAL')
import f2_pre_fomc as F2  # noqa: E402   SLIP_TICKS

FAMILY = CLAIM = 'zn_auction_concession_20261214'
PREREG, SCRIPT = 'docs/ZN_AUCTION_CONCESSION_PREREG_20261214.md', 'scripts/edge_plan/zn_auction_concession.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'zn_auction_concession')
CAL = os.path.join(ROOT, 'scratch', 'edge_plan', 'forced_trader_five', 'dl', 'auctions2.json')
FIRST, LAST, HALF = pd.Timestamp('2016-09-12'), pd.Timestamp('2025-05-16'), pd.Timestamp('2021-01-01')
TERMS = ('10-Year', '20-Year', '30-Year')
TZ = 'America/New_York'
# leg -> (side, entry bar start (h, m), exit bar start (h, m)); entry = that bar's OPEN, exit = that bar's CLOSE
LEGS = {'INTO': (-1, (10, 0), (12, 58)), 'AFTER': (1, (13, 5), (14, 59))}
N_PLACEBO, SEED, ALPHA = 2000, 7, 0.10
IV = os.path.join(ROOT, 'scratch', 'iv')
CTX_LOOK, RV_LOOK = 250, 20   # context splits (DESCRIBED BESIDE, not counted; added 2026-12-14 before the freeze at the user's ask: implied vol + relative volume)
RV_WIN = {'INTO': ((9, 0), 60), 'AFTER': ((12, 5), 60)}   # relative volume = the 60 minutes before the entry bar vs the same window's median over the previous 20 sessions


def load():
    cols = ['open', 'high', 'low', 'close', 'volume', 'trade_date', 'contract']
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_ZN.parquet', columns=cols, filters=[('trade_date', '>=', FIRST), ('trade_date', '<=', LAST)])
    d.index = d.index.as_unit('ns'); return check_frame(d)


def check_frame(d):
    assert str(d.index.tz) == 'UTC', f'index tz {d.index.tz}'
    assert d.index.is_monotonic_increasing and pd.Timestamp(d.trade_date.max()) <= LAST, 'bars after the window end'
    assert pd.Timestamp(d.trade_date.min()) >= FIRST, 'bars before the window start'
    return d


def spec():
    usd, tick, fee = E.instrument('ZN', 'PERSONAL'); return float(usd), float(tick), float(fee), float(fee + 2.0 * F2.SLIP_TICKS * tick * usd)


def filter_calendar(rows):
    """{ET date: sorted terms}: 10 / 20 / 30-year nominal auctions closing 1:00 PM, inside the window."""
    out = {}
    for r in rows:
        if r['original_security_term'] in TERMS and r['inflation_index_security'] == 'No' and r['closing_time_comp'] == '01:00 PM':
            t = pd.Timestamp(r['auction_date'])
            if FIRST <= t <= LAST: out.setdefault(t, set()).add(r['original_security_term'])
    return {k: sorted(v) for k, v in sorted(out.items())}


def auction_days():
    return filter_calendar(json.load(open(CAL))['data'])


def control_days(sessions, auc):
    return pd.DatetimeIndex([s for s in sessions if s not in auc])


def sessions():
    return pd.bdate_range(FIRST, LAST)


def at(days, hm):
    """UTC instants of hh:mm New York time on each ET calendar day (tz-aware, DST handled)."""
    return (pd.DatetimeIndex(days).tz_localize(TZ) + pd.Timedelta(hours=hm[0], minutes=hm[1])).tz_convert('UTC').as_unit('ns')


def leg_table(d, days, leg, usd, cost):
    """One row per day: entry open, exit close, contract on each, ok flag, drop reason. Missing bar or contract change drops the trade."""
    side, ein, xout = LEGS[leg]; te, tx = at(days, ein), at(days, xout)
    eo, ec = d['open'].reindex(te).to_numpy(), d['contract'].reindex(te).astype(object).to_numpy()
    xc, xk = d['close'].reindex(tx).to_numpy(), d['contract'].reindex(tx).astype(object).to_numpy()
    T = pd.DataFrame(dict(day=pd.DatetimeIndex(days), entry=eo, exit=xc, c_in=ec, c_out=xk))
    miss_e, miss_x = np.isnan(T.entry.to_numpy(float)), np.isnan(T.exit.to_numpy(float))
    chg = ~miss_e & ~miss_x & (T.c_in.to_numpy() != T.c_out.to_numpy())
    T['reason'] = np.where(miss_e, 'missing_entry_bar', np.where(miss_x, 'missing_exit_bar', np.where(chg, 'contract_change', '')))
    T['ok'] = T.reason == ''; T['side'] = side
    T['gross'] = side * (T.exit - T.entry) * usd; T['net'] = T.gross - cost
    return T


# ------------------------------------------------------------------ counts (unsigned only)
def counts():
    os.makedirs(OUT, exist_ok=True); usd, tick, fee, cost = spec(); d = load(); auc = auction_days(); S = sessions()
    ctl = control_days(S, auc); ad = pd.DatetimeIndex(list(auc))
    res = dict(window=f'{FIRST.date()}..{LAST.date()}', usd_per_point=usd, tick=tick, fee_rt_usd=fee, cost_per_trade_usd=round(cost, 4), auction_days_in_window=len(ad),
               by_term_calendar={t: int(sum(t in v for v in auc.values())) for t in TERMS}, control_sessions_in_window=len(ctl))
    for leg in LEGS:
        T = leg_table(d, ad, leg, usd, cost); C = leg_table(d, ctl, leg, usd, cost); F = T[T.ok]; n = len(F)
        sd = float(((F.exit - F.entry) * usd).std(ddof=1)) if n > 1 else float('nan')
        res[leg] = dict(auction_days=len(T), tradeable_n=int(n), dropped=int((~T.ok).sum()), dropped_reasons={k: int(v) for k, v in T[~T.ok].reason.value_counts().items()},
                        control_tradeable_n=int(C.ok.sum()), control_dropped=int((~C.ok).sum()),
                        per_year={int(y): int(c) for y, c in F.groupby(F.day.dt.year).size().items()},
                        by_term={t: int(sum(t in auc[x] for x in F.day)) for t in TERMS},
                        sd_gross_usd_per_trade=round(sd, 2), finds_80pct_usd_trade=round(2.49 * sd / np.sqrt(n), 2) if n > 1 else None)
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


# ------------------------------------------------------------------ run (the one look; NOT executed by the builder)
def welch_t(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float); se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)); return float((a.mean() - b.mean()) / se)


def halves(T, col):
    m = T.day < HALF; return [float(T[col][m].mean()) if m.any() else None, float(T[col][~m].mean()) if (~m).any() else None]


def measure(d, usd, cost):
    auc = auction_days(); ad = pd.DatetimeIndex(list(auc)); ctl = control_days(sessions(), auc); rng = np.random.default_rng(SEED); res = {}; ps = []
    for leg in LEGS:
        T = leg_table(d, ad, leg, usd, cost); F = T[T.ok].copy(); C = leg_table(d, ctl, leg, usd, cost); C = C[C.ok]
        h = QV.hac_mean_test(F.net.to_numpy(float)); ps.append(h['p_one']); pts = (F.exit - F.entry).to_numpy(float)
        draws = np.array([(rng.choice([-1.0, 1.0], len(F)) * pts * usd - cost).mean() for _ in range(N_PLACEBO)])
        F['term'] = [auc[x] for x in F.day]
        res[leg] = dict(n=int(len(F)), mean_net_usd=h['mean'], t=h['t'], p_one=h['p_one'], lag=h['lag'], halves_net=halves(F, 'net'),
                        n_halves=[int((F.day < HALF).sum()), int((F.day >= HALF).sum())],
                        control=dict(n=int(len(C)), mean_gross_usd=float(C.gross.mean()), mean_net_usd=float(C.net.mean())),
                        auction_minus_control_gross_usd=float(F.gross.mean() - C.gross.mean()), welch_t=welch_t(F.gross, C.gross),
                        by_term={t: dict(n=int(sum(t in x for x in F.term)), mean_net_usd=float(F.net[[t in x for x in F.term]].mean())) for t in TERMS},
                        by_year={int(y): dict(n=int(len(g)), mean_net_usd=float(g.net.mean())) for y, g in F.groupby(F.day.dt.year)},
                        placebo=dict(draws=N_PLACEBO, share_draws_at_or_above_actual=float((draws >= F.net.mean()).mean())),
                        context_described=context_splits(d, F, leg))
    hp = QV.holm(ps); res['holm_p'] = dict(zip(LEGS, map(float, hp))); return res


def iv_close(sym):
    s = pd.read_csv(os.path.join(IV, f'iv_daily_{sym}.csv'), usecols=['trade_date', 'close']); s['trade_date'] = pd.to_datetime(s.trade_date)
    return s.dropna().drop_duplicates('trade_date', keep='last').set_index('trade_date').close.sort_index()


def prior_flag(series, days, look=CTX_LOOK):
    """For each day: the series' last close STRICTLY before the day, and whether it is above the median of the `look` closes before that one (causal)."""
    med = series.rolling(look, min_periods=look // 2).median().shift(1); v = series.reindex(series.index); out = []
    for dd in pd.DatetimeIndex(days):
        i = series.index.searchsorted(dd, 'left') - 1
        out.append(np.nan if i < 0 or np.isnan(med.iloc[i]) else float(v.iloc[i] > med.iloc[i]))
    return np.array(out)


def rel_volume(d, days, leg):
    """Volume of the 60 minutes before the leg's entry, divided by the median of that window over the previous RV_LOOK sessions (current excluded); flag = above 1."""
    (h, m), n = RV_WIN[leg]; S = sessions(); tot = []
    et = d.index.tz_convert(TZ); mins = et.hour * 60 + et.minute; lo = h * 60 + m
    w = d.volume[(mins >= lo) & (mins < lo + n)]; vol = w.groupby(pd.DatetimeIndex(w.index.tz_convert(TZ).normalize().tz_localize(None))).sum()
    vol = vol.reindex(S); med = vol.rolling(RV_LOOK, min_periods=RV_LOOK // 2).median().shift(1)
    r = (vol / med).reindex(pd.DatetimeIndex(days)).to_numpy(float); return np.where(np.isnan(r), np.nan, (r > 1.0).astype(float))


def context_splits(d, F, leg):
    """DESCRIBED ONLY (not counted, no verdict): auction-day net $ a trade split high / low on three contexts known before the entry."""
    vix, v9 = iv_close('VIX'), iv_close('VIX9D'); r9 = (v9 / vix).dropna()
    flags = dict(vix9d_over_vix_high=prior_flag(r9, F.day), vix_high=prior_flag(vix, F.day), rel_volume_high=rel_volume(d, F.day, leg)); out = {}
    for k, f in flags.items():
        out[k] = {nm: dict(n=int(mk.sum()), mean_net_usd=float(F.net[mk].mean()) if mk.any() else None) for nm, mk in (('high', f == 1.0), ('low', f == 0.0))}
    return out


def judge(res):
    out = {}
    for leg in LEGS:
        r = res[leg]; same = r['mean_net_usd'] > 0 and all(h is not None and h > 0 for h in r['halves_net']) and r['auction_minus_control_gross_usd'] > 0
        out[leg] = 'PASS' if (res['holm_p'][leg] <= ALPHA and same) else 'LEAN' if (r['p_one'] <= ALPHA and same) else 'NOT SHOWN'
    return out


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run: the window is spent once'
    usd, tick, fee, cost = spec()
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{FIRST.date()}..{LAST.date()} ZN 1-minute bars (stitched front contract); nothing later', kind='EXPLORE', tests=2,
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref='zn auction concession 20261214',
                            label='Row 528: ZN around the 13:00 ET 10/20/30-year Treasury auction close: short 10:00 to 12:59 (into), long 13:05 to 15:00 (after), a tenth of a ZN; 2 counted tests, Holm 0.10, one-sided'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged (the ref exists already): nothing read'; open(mk, 'w').write(str(lid))
    res = dict(look=int(open(mk).read().strip()), cost=cost, **measure(load(), usd, cost))
    json.dump(res, open(rp, 'w'), indent=1, default=str)   # saved BEFORE judging
    res = dict(verdicts=judge(res), **res); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


# ------------------------------------------------------------------ selftest (synthetic only)
def synth(days, rows):
    """Minute bars for the given ET days; rows = {(h, m): (open, close, contract)} for the bars to create."""
    idx, o, c, k = [], [], [], []
    for day in days:
        for (h, m), (op, cl, ct) in rows.items():
            idx.append(at([day], (h, m))[0]); o.append(op); c.append(cl); k.append(ct)
    ix = pd.DatetimeIndex(idx); o = np.array(o, float); df = pd.DataFrame(dict(open=o, high=o + 1, low=o - 1, close=np.array(c, float), contract=k), index=ix).sort_index()
    df['trade_date'] = df.index.tz_convert(TZ).normalize().tz_localize(None); return df


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    jan, jul = pd.Timestamp('2020-01-15'), pd.Timestamp('2020-07-15'); a, b = at([jan], (13, 5))[0], at([jul], (13, 5))[0]
    chk('13:05 ET = 18:05 UTC in January, 17:05 UTC in July', (a.hour, a.minute) == (18, 5) and (b.hour, b.minute) == (17, 5))
    usd, tick, fee, cost = spec(); i_, t_, f_ = E.instrument('ZN', 'PERSONAL')
    chk('cost = fee + 2 x SLIP_TICKS x tick x $/pt, against evaluate.instrument', abs(cost - (f_ + 2 * F2.SLIP_TICKS * t_ * i_)) < 1e-9 and usd == i_ == 100.0 and cost > f_)
    day = pd.Timestamp('2020-01-15')
    rows = {(10, 0): (110.0, 110.1, 'ZNH0'), (12, 58): (109.0, 108.0, 'ZNH0'), (13, 5): (108.5, 108.6, 'ZNH0'), (14, 59): (109.0, 109.5, 'ZNH0')}
    d = synth([day], rows); I = leg_table(d, [day], 'INTO', usd, cost).iloc[0]; A = leg_table(d, [day], 'AFTER', usd, cost).iloc[0]
    chk('INTO entry = OPEN of 10:00 bar, exit = CLOSE of 12:58 bar', I.entry == 110.0 and I.exit == 108.0 and bool(I.ok))
    chk('AFTER entry = OPEN of 13:05 bar, exit = CLOSE of 14:59 bar', A.entry == 108.5 and A.exit == 109.5 and bool(A.ok))
    chk('INTO short: gross = -(108-110) x 100 = +200, net = 200 - cost', I.side == -1 and abs(I.gross - 200.0) < 1e-9 and abs(I.net - (200.0 - cost)) < 1e-9)
    chk('AFTER long: gross = (109.5-108.5) x 100 = +100, net = 100 - cost', A.side == 1 and abs(A.gross - 100.0) < 1e-9 and abs(A.net - (100.0 - cost)) < 1e-9)
    r2 = {k: v for k, v in rows.items() if k != (10, 0)}; r3 = {k: v for k, v in rows.items() if k != (12, 58)}
    r4 = dict(rows); r4[(12, 58)] = (109.0, 108.0, 'ZNM0')
    chk('missing entry bar drops INTO, AFTER still counts', leg_table(synth([day], r2), [day], 'INTO', usd, cost).reason[0] == 'missing_entry_bar' and bool(leg_table(synth([day], r2), [day], 'AFTER', usd, cost).ok[0]))
    chk('missing exit bar drops INTO', leg_table(synth([day], r3), [day], 'INTO', usd, cost).reason[0] == 'missing_exit_bar')
    chk('contract change between entry and exit drops INTO', leg_table(synth([day], r4), [day], 'INTO', usd, cost).reason[0] == 'contract_change')
    jr = [dict(auction_date='2020-01-15', original_security_term=t, inflation_index_security=i, closing_time_comp=c) for t, i, c in
          [('10-Year', 'No', '01:00 PM'), ('10-Year', 'Yes', '01:00 PM'), ('10-Year', 'No', '11:00 AM'), ('5-Year', 'No', '01:00 PM')]]
    jr += [dict(auction_date=x, original_security_term=t, inflation_index_security='No', closing_time_comp='01:00 PM') for x, t in [('2020-02-12', '20-Year'), ('2020-02-13', '30-Year')]]
    f = filter_calendar(jr)
    chk('calendar keeps 10 / 20 / 30, drops TIPS, 11:00 AM close and the 5-Year', sorted(f) == [pd.Timestamp(x) for x in ('2020-01-15', '2020-02-12', '2020-02-13')] and f[pd.Timestamp('2020-01-15')] == ['10-Year'])
    try: check_frame(synth([pd.Timestamp('2025-05-19')], rows)); bad = False
    except AssertionError: bad = True
    chk('window assert raises on a trade_date after 2025-05-16', bad)
    try: check_frame(synth([day], rows)); good = True
    except AssertionError: good = False
    chk('window assert passes inside the window', good)
    S = pd.bdate_range('2020-01-13', '2020-01-17'); cd = control_days(S, {pd.Timestamp('2020-01-15'): ['10-Year']})
    chk('control set excludes auction days', pd.Timestamp('2020-01-15') not in cd and len(cd) == 4)
    chk('welch t of identical-spread samples is 0 when means match', abs(welch_t([1, 2, 3], [1, 2, 3])) < 1e-12)
    ser = pd.Series(np.r_[np.ones(300), 5.0], index=pd.bdate_range('2019-01-01', periods=301))
    pf = prior_flag(ser, [ser.index[300], ser.index[300] + pd.Timedelta(days=1)])
    chk('context flag uses the close strictly BEFORE the day (the day own spike unseen; next day sees it)', pf[0] == 0.0 and pf[1] == 1.0)
    print(f'{sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
