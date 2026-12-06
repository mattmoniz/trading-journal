"""Row 354 (docs/BAD_DAYS_PREREG_20261206.md): what can be told BEFORE a bad day of the two proven trades, and what a bad day looks like afterwards.
User 2026-12-06: "on bad days is there anything we can tell about volatility or busy vs quiet nights? New announcements? What is it about bad days that we can
learn from or improve?"
Session dollars of the strong open and of break and run (ONE MNQ, today's dollars, after costs; `size_on_proven.days`) are split by readings known by 09:30:
  vix = the last earlier VIX close ranked in the 250 before it           yr = yesterday's cash range / the 20-session average, ranked in the previous 250 sessions
  nr  = the night's range (18:00-09:29) / that average, ranked alike      nv = the night's volume ranked in the previous 60 non-thin nights
  cpi, nfp, fomc = scheduled release days (ALFRED date lists cleaned by a frozen rule; the Fed calendar on file); rel = cpi or nfp; news = rel or fomc
Stages: selftest | probe (readings and counts, no outcome split) | run (logs its look first) | audit (readings recounted another way, no outcome).
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import good_list as GL  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import overnight_busy_quiet as OBQ  # noqa: E402
import roster_priority as RP  # noqa: E402
import signal_bench as SB  # noqa: E402
import size_on_proven as SP  # noqa: E402
import target_extender as TE  # noqa: E402

FAMILY = CLAIM = 'bad_days_known_before_20261206'; PREREG = 'docs/BAD_DAYS_PREREG_20261206.md'; OUT = os.path.join(RP.ROOT, 'scratch', 'edge_plan', 'bad_days')
DATES = os.path.join(RP.ROOT, 'scripts', 'quant', 'data', 'us_cpi_empsit_release_dates_2016_2025.csv')
HALF, LATE, NAN = pd.Timestamp(TE.HALF), pd.Timestamp(TE.LATE), float('nan')
WIN, LEAST, WIN_V, LEAST_V, ADR_N, ADR_MIN = 250, 60, 60, 30, 20, 15
SORTS = ('vix', 'yr', 'nr', 'nv'); FLAGS = ('news', 'rel', 'cpi', 'nfp', 'fomc')
COUNTED = (('so', 'vix'), ('so', 'yr'), ('so', 'nr'), ('so', 'nv'), ('so', 'news'), ('br', 'rel'))
NAMES = dict(so='strong open', br='break and run', both='both trades', vix='VIX level', yr="yesterday's range", nr="the night's range", nv="the night's volume",
             news='CPI / payrolls / Fed day', rel='CPI / payrolls day', cpi='CPI day', nfp='payrolls day', fomc='Fed day')


# ---------------------------------------------------------------- readings (no outcome)
def prior_rank(x, win, least):
    """Rank (0..1) of each value among the finite values of the `win` rows before it (at least `least`); ties count half. NaN otherwise."""
    x = np.asarray(x, float); out = np.full(len(x), NAN)
    for i in range(len(x)):
        ref = x[max(0, i - win):i]; ref = ref[np.isfinite(ref)]
        if np.isfinite(x[i]) and len(ref) >= least:
            out[i] = ((ref < x[i]).sum() + 0.5 * (ref == x[i]).sum()) / len(ref)
    return out


def third(rank):
    """-1 = LOW (rank at or under 1/3), +1 = HIGH (at or over 2/3), 0 = between, NaN = no rank."""
    r = np.asarray(rank, float); g = np.full(len(r), NAN); g[np.isfinite(r)] = 0.0; g[r <= 1 / 3] = -1.0; g[r >= 2 / 3] = 1.0
    return g


def release_days(path=DATES):
    """Sets of 'YYYY-MM-DD': CPI = the LATER date when a month holds two, payrolls = the FIRST date of the month; and the dates dropped by that rule."""
    R = pd.read_csv(path, parse_dates=['date']); R['ym'] = R.date.dt.strftime('%Y-%m'); f = lambda x: set(pd.DatetimeIndex(x).strftime('%Y-%m-%d'))   # noqa: E731
    c, e = R[R.series == 'CPI'], R[R.series == 'EMPSIT']; cpi, nfp = f(c.groupby('ym').date.max()), f(e.groupby('ym').date.min())
    return cpi, nfp, (f(c.date) - cpi) | (f(e.date) - nfp)


def build(B):
    """One row a session with a clean cash session. Everything is known by 09:30 except h_rng / h_net (hindsight, described only)."""
    sm, SS = GL.sessions(B); h, l, o, c = (B[x].to_numpy(float) for x in ('high', 'low', 'open', 'close')); v = B.volume.to_numpy(float); rows = []
    for s in SS:
        if not s['ok']:
            continue
        r, on = s['r'], s['on']; big = len(on) >= 60; b830 = on[sm[on] == 510]
        rows.append(dict(day=pd.Timestamp(s['td']), k=s['k'], thin=bool(s['thin']), rng=float(h[r].max() - l[r].min()), co=float(o[r[0]]), cc=float(c[r[-1]]),
                         onr=float(h[on].max() - l[on].min()) if big else NAN, onv=float(v[on].sum()) if big else NAN, v830=float(v[b830].sum()) if len(b830) else NAN))
    X = pd.DataFrame(rows).set_index('day').sort_index(); X.index = pd.DatetimeIndex(X.index).as_unit('ns'); assert X.index.is_unique
    rng = X.rng.to_numpy(float); adr = pd.Series(rng).rolling(ADR_N, min_periods=ADR_MIN).mean().shift(1).to_numpy()
    X['adr_own'] = adr; X['yr_raw'] = np.r_[NAN, rng[:-1]] / adr; X['nr_raw'] = X.onr.to_numpy(float) / adr
    X['yr'] = prior_rank(X.yr_raw, WIN, LEAST); X['nr'] = prior_rank(X.nr_raw, WIN, LEAST); X['nv'] = prior_rank(np.where(X.thin, NAN, X.onv), WIN_V, LEAST_V)
    X['vix'] = SB.vix_table(X.index)[0] + 0.5
    cpi, nfp, _ = release_days(); fd = set(pd.read_csv(SB.FOMC, parse_dates=['event_date']).event_date.dt.strftime('%Y-%m-%d')); ds = X.index.strftime('%Y-%m-%d')
    for nm, st in (('cpi', cpi), ('nfp', nfp), ('fomc', fd)):
        X[nm] = np.array([d in st for d in ds])
    X['rel'] = X.cpi | X.nfp; X['news'] = X.rel | X.fomc
    X['spike'] = (X.v830 / X.v830.rolling(20, min_periods=10).median().shift(1)).to_numpy()
    X['h_rng'] = rng / adr; X['h_net'] = ((X.cc - X.co).abs() / X.rng.where(X.rng > 0)).to_numpy()
    return X


def inputs():
    p = os.path.join(OUT, 'inputs.parquet')
    if not os.path.exists(p):
        os.makedirs(OUT, exist_ok=True); build(RP.bars()).to_parquet(p)
    return pd.read_parquet(p)


def calendar():
    """Every clean session from the first to the last traded day, with the two trades' session dollars joined (0 trades = no trade that day)."""
    D, info = SP.days(); D.index = pd.DatetimeIndex(D.index).as_unit('ns'); X = inputs(); X.index = pd.DatetimeIndex(X.index).as_unit('ns')
    C = X.loc[D.index.min():D.index.max()].join(D[['so', 'br', 'n_so', 'n_br']], how='left'); miss = int((~D.index.isin(C.index)).sum())
    for k in ('so', 'br', 'n_so', 'n_br'):
        C[k] = C[k].fillna(0)
    return C, info, miss


def sess(C, t):
    """(sessions that hold the trade, their dollars) on the calendar."""
    if t == 'both':
        return ((C.n_so + C.n_br) > 0).to_numpy(), (C.so + C.br).to_numpy(float)
    return (C['n_' + t] > 0).to_numpy(), C[t].to_numpy(float)


def labels(C, key):
    """(a, b): HIGH third / LOW third of a ranked reading, or flagged / other for a day flag."""
    if key in SORTS:
        g = third(C[key]); return g == 1.0, g == -1.0
    f = C[key].to_numpy(bool); return f, ~f


# ---------------------------------------------------------------- statistics
def gap(y, a, b, days):
    """Mean of a minus mean of b on session dollars: the house difference test (days, then months, resampled whole), the halves and 2023-25."""
    y = np.asarray(y, float); a, b = np.asarray(a, bool), np.asarray(b, bool); d = pd.DatetimeIndex(days); t = OBQ.diff_test(y, a, b, d)
    f = lambda m: float(y[a & m].mean() - y[b & m].mean()) if (a & m).sum() >= 5 and (b & m).sum() >= 5 else NAN   # noqa: E731
    return dict(diff=t['diff'], ci90=t['ci90'], p=t['p_two'], mde80=t['mde80'], n=t['n'], mean=[float(y[a].mean()), float(y[b].mean())],
                up=[float((y[a] > 0).mean()), float((y[b] > 0).mean())], h1=f(np.asarray(d < HALF)), h2=f(np.asarray(d >= HALF)), late=f(np.asarray(d >= LATE)))


def slid(y, has, a, b):
    """Slid-calendar placebo: both labels moved together by every whole number of sessions around the calendar; share of slides with a gap at least as far from zero."""
    n = len(y); g = np.full(n, NAN)
    for k in range(n):
        ak, bk = np.roll(a, k) & has, np.roll(b, k) & has
        if ak.sum() >= 5 and bk.sum() >= 5:
            g[k] = y[ak].mean() - y[bk].mean()
    r = g[1:][np.isfinite(g[1:])]
    return float((1 + (np.abs(r) >= abs(g[0]) - 1e-12).sum()) / (1 + len(r)))


def one(C, t, key):
    has, y = sess(C, t); a, b = labels(C, key); g = gap(y[has], a[has], b[has], C.index[has]); g['slid_p'] = slid(y, has, a, b)
    if key in SORTS:
        m = has & (third(C[key]) == 0.0); g['mid'] = [int(m.sum()), float(y[m].mean())]
    return g


def verdict(g, hp):
    s = np.sign(g['diff']); same = all(np.isfinite(g[k]) and np.sign(g[k]) == s for k in ('h1', 'h2'))
    if hp < 0.05 and g['slid_p'] < 0.05 and same and np.isfinite(g['late']) and np.sign(g['late']) == s:
        return 'SHOWN'
    return 'LEAN' if g['p'] < 0.05 and same else 'NOT SHOWN'


def anatomy(C, t):
    """What a bad day is (a session at or under the trade's own 25th percentile) and how the bad days spread over each reading's groups against all traded days."""
    has, y = sess(C, t); z = y[has]; Z = C[has]; q = float(np.quantile(z, 0.25)); bad = z <= q; best = z >= float(np.quantile(z, 0.75)); k = max(1, int(round(0.10 * len(z))))
    w = np.sort(z)[:k]; med = lambda col, m: float(np.nanmedian(Z[col].to_numpy(float)[m]))   # noqa: E731
    out = dict(n=int(len(z)), mean=float(z.mean()), up=float((z > 0).mean()), mean_up=float(z[z > 0].mean()), mean_dn=float(z[z < 0].mean()), bad_cut=q, bad_share=float(bad.mean()),
               bad_mean=float(z[bad].mean()), rest_mean=float(z[~bad].mean()), worst10_mean=float(w.mean()), worst10_of_losses=float(w.sum() / z[z < 0].sum()),
               h_rng=dict(bad=med('h_rng', bad), middle=med('h_rng', ~bad & ~best), best=med('h_rng', best)), h_net=dict(bad=med('h_net', bad), middle=med('h_net', ~bad & ~best), best=med('h_net', best)), mix={})
    if t == 'br':
        out['two_trades'] = dict(bad=float((Z.n_br.to_numpy()[bad] >= 2).mean()), rest=float((Z.n_br.to_numpy()[~bad] >= 2).mean()))
    for key in SORTS:
        g = third(Z[key]); ok = np.isfinite(g); out['mix'][key] = dict(bad=[float((g[bad & ok] == v).mean()) for v in (-1, 0, 1)], all=[float((g[ok] == v).mean()) for v in (-1, 0, 1)])
    for key in FLAGS:
        f = Z[key].to_numpy(bool); out['mix'][key] = dict(bad=float(f[bad].mean()), all=float(f.mean()))
    return out


# ---------------------------------------------------------------- stages
def probe():
    C, info, miss = calendar(); X = inputs(); cpi, nfp, drop = release_days(); ds = pd.Series(X.index.strftime('%Y-%m-%d'), index=X.index)
    print(f'sessions with readings {len(X)} ({X.index.min().date()}..{X.index.max().date()}); calendar {len(C)}; traded days missing from it {miss}')
    sp = lambda st: X.spike[ds.isin(st).to_numpy()].dropna()   # noqa: E731
    for nm, st in (('CPI kept', cpi), ('payrolls kept', nfp), ('dropped by the rule', drop)):
        x = sp(st); print(f'  08:30 volume against its 20-session median, {nm}: dates {len(st)}, with a session {len(x)}, median {x.median():.1f} x, under 1.5 x: {int((x < 1.5).sum())}')
    x = X.spike[~ds.isin(cpi | nfp | drop).to_numpy()].dropna(); print(f'  all other sessions: {len(x)}, median {x.median():.2f} x, at or over 3 x: {100 * (x >= 3).mean():.0f}%')
    sd = dict(so=float(info['so_sd']), br=float(C.br[C.n_br > 0].std()))
    print(f"spread of session dollars (no split read): strong open {sd['so']:.0f}, break and run {sd['br']:.0f}")
    for t in ('so', 'br'):
        has, _ = sess(C, t); d = C.index[has]; print(f'{NAMES[t]}: {int(has.sum())} sessions')
        for key in SORTS + FLAGS:
            a, b = labels(C, key); a, b = a[has], b[has]; se = sd[t] * np.sqrt(1 / max(a.sum(), 1) + 1 / max(b.sum(), 1)); cnt = '*' if (t, key) in COUNTED else ' '
            print(f'  {cnt} {key:5s} a {int(a.sum()):4d} b {int(b.sum()):4d} (no label {int(has.sum() - a.sum() - b.sum()) if key in FLAGS else int(np.isnan(third(C[key])[has]).sum()):3d}) | halves a {int((a & (d < HALF)).sum())}/{int((a & (d >= HALF)).sum())}'
                  f' | 2023-25 a {int((a & (d >= LATE)).sum())} | se {se:5.1f}, found 4 in 5 at {2.80 * se:5.1f} (Holm hardest step {3.48 * se:5.1f})')
    print('links between the ranked readings (Spearman):'); print(C[list(SORTS)].corr(method='spearman').round(2).to_string())


def show(tag, g, key):
    lab = ('HIGH', 'LOW') if key in SORTS else ('flagged', 'other'); mid = f" | MID {g['mid'][1]:+7.1f} ({g['mid'][0]})" if 'mid' in g else ''
    print(f"  {tag:14s} {key:5s} {lab[0]} {g['mean'][0]:+7.1f} ({g['n'][0]}, up {100 * g['up'][0]:.0f}%) {lab[1]} {g['mean'][1]:+7.1f} ({g['n'][1]}, up {100 * g['up'][1]:.0f}%){mid} | gap {g['diff']:+7.1f}"
          f" [{g['ci90'][0]:+.0f}, {g['ci90'][1]:+.0f}] p {g['p']:.3f} slid {g['slid_p']:.3f} | halves {g['h1']:+.0f} / {g['h2']:+.0f} | 2023-25 {g['late']:+.0f} | found 4 in 5 at {g['mde80']:.0f}", flush=True)


def run():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{SP.LO}..{SP.HI} NQ 1-min bars + the two saved books (session dollars)', kind='EXPLORE', tests=len(COUNTED),
                                                 label='row 354: bad days of the two proven trades by volatility, the night and scheduled news (6 counted, two-sided, Holm)',
                                                 script='scripts/edge_plan/bad_days.py', prereg=PREREG, claimSlug=CLAIM, ref=f'{CLAIM}_run', notes='whole sessions; slid-calendar placebo beside; in-sample window'))) + '\n')
    C, info, miss = calendar(); hs, ys = sess(C, 'so'); hb, yb = sess(C, 'br')
    print(f"look {open(mk).read().strip()} | calendar {len(C)} | missing traded days {miss} | strong open {int(hs.sum())} sessions {ys[hs].mean():+.2f} | break and run {int(hb.sum())} sessions {yb[hb].mean():+.2f}")
    assert miss > 0 or (abs(ys[hs].mean() - info['so_usd']) < 0.01 and int(hs.sum()) == info['so_trades'])
    R = dict(look=int(open(mk).read().strip()), calendar=int(len(C)), missing=miss, counted={}, described={}, anatomy={})
    G = [one(C, t, key) for t, key in COUNTED]; hp = TE.holm([g['p'] for g in G])
    print('COUNTED (HIGH third minus LOW third, or flagged minus other; session dollars)')
    for (t, key), g, h in zip(COUNTED, G, hp):
        g['holm'] = float(h); g['verdict'] = verdict(g, float(h)); R['counted'][f'{t}:{key}'] = g; show(NAMES[t], g, key); print(f"      Holm p {h:.3f} -> {g['verdict']}")
    print('DESCRIBED (not counted)')
    for t in ('so', 'br', 'both'):
        for key in SORTS + FLAGS:
            if (t, key) not in COUNTED:
                g = one(C, t, key); R['described'][f'{t}:{key}'] = g; show(NAMES[t], g, key)
    print('ANATOMY (a bad day = a session at or under the 25th percentile of that trade)')
    for t in ('so', 'br', 'both'):
        A = anatomy(C, t); R['anatomy'][t] = A
        print(f"  {NAMES[t]}: {A['n']} sessions, {A['mean']:+.1f} a session, up {100 * A['up']:.0f}% (an up day {A['mean_up']:+.0f}, a down day {A['mean_dn']:+.0f}); bad day = at or under {A['bad_cut']:+.0f}"
              f" ({100 * A['bad_share']:.0f}% of sessions, mean {A['bad_mean']:+.0f}; the rest {A['rest_mean']:+.0f}); worst tenth {A['worst10_mean']:+.0f} = {100 * A['worst10_of_losses']:.0f}% of all losing dollars")
        print(f"    the day's own cash range / its 20-day average (hindsight), bad / middle / best quarter: {A['h_rng']['bad']:.2f} / {A['h_rng']['middle']:.2f} / {A['h_rng']['best']:.2f};"
              f" share of the range kept open-to-close: {A['h_net']['bad']:.2f} / {A['h_net']['middle']:.2f} / {A['h_net']['best']:.2f}" + (f"; two break trades that day: bad {100 * A['two_trades']['bad']:.0f}%, rest {100 * A['two_trades']['rest']:.0f}%" if t == 'br' else ''))
        print('    bad days by group (LOW / MID / HIGH) against all traded days: ' + '; '.join(f"{k} {'/'.join(f'{100 * v:.0f}' for v in A['mix'][k]['bad'])} vs {'/'.join(f'{100 * v:.0f}' for v in A['mix'][k]['all'])}" for k in SORTS))
        print('    bad days flagged against all traded days: ' + '; '.join(f"{k} {100 * A['mix'][k]['bad']:.1f}% vs {100 * A['mix'][k]['all']:.1f}%" for k in FLAGS))
    json.dump(R, open(os.path.join(OUT, 'result.json'), 'w'), indent=1)


def audit(n=300, seed=354_001):
    """Readings recounted another way from the raw bars (no outcome): the night and cash figures by clock masks, the ranks by scipy, the flags by the raw date file."""
    from scipy.stats import percentileofscore
    B = RP.bars(); X = inputs(); sm = (B.clock.to_numpy() - 1) % 1440; rng = np.random.default_rng(seed); pick = rng.choice(len(X), n, replace=False); bad = dict(night=0, cash=0, rank=0, flag=0)
    g = B.groupby('trade_date', sort=True); idx = {pd.Timestamp(k): v for k, v in g.indices.items()}
    for i in pick:
        d = X.index[i]; ii = idx[pd.Timestamp(d)]; m = sm[ii]; on = ii[(m >= 1080) | (m < 570)]; r = ii[(m >= 570) & (m < 960)]; x = X.iloc[i]
        if len(on) >= 60 and (abs(B.high.to_numpy()[on].max() - B.low.to_numpy()[on].min() - x.onr) > 1e-9 or abs(B.volume.to_numpy()[on].sum() - x.onv) > 1e-6):
            bad['night'] += 1
        bad['cash'] += int(abs(B.high.to_numpy()[r].max() - B.low.to_numpy()[r].min() - x.rng) > 1e-9)
        for col, raw, win, least in (('yr', X.yr_raw.to_numpy(float), WIN, LEAST), ('nr', X.nr_raw.to_numpy(float), WIN, LEAST), ('nv', np.where(X.thin, NAN, X.onv), WIN_V, LEAST_V)):
            ref = raw[max(0, i - win):i]; ref = ref[np.isfinite(ref)]; want = percentileofscore(ref, raw[i], kind='mean') / 100 if np.isfinite(raw[i]) and len(ref) >= least else NAN
            bad['rank'] += int(not (np.isnan(want) and np.isnan(x[col]) or abs(want - x[col]) < 1e-9))
    R = pd.read_csv(DATES); c = R[R.series == 'CPI'].date.tolist(); e = R[R.series == 'EMPSIT'].date.tolist()
    keep_c = {d for d in c if not any(o[:7] == d[:7] and o > d for o in c)}; keep_e = {d for d in e if not any(o[:7] == d[:7] and o < d for o in e)}
    for d, x in zip(X.index.strftime('%Y-%m-%d'), X.itertuples()):
        bad['flag'] += int(x.cpi != (d in keep_c)) + int(x.nfp != (d in keep_e)) + int(x.rel != (x.cpi or x.nfp)) + int(x.news != (x.cpi or x.nfp or x.fomc))
    print(f'audit on {n} sessions (flags on all {len(X)}): mismatches {bad}; kept CPI {len(keep_c)}, kept payrolls {len(keep_e)}'); assert not any(bad.values())


def stakes():
    """Addendum, after the result (prereg section 9): how many dollars a break-trade day puts at risk, by the night's range. A description with its own look."""
    mk = os.path.join(OUT, 'look_stakes.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{SP.LO}..{SP.HI} NQ: the two saved books (session dollars, stops)', kind='EXPLORE', tests=0,
                                                 label='row 354 addendum: dollars at risk on a break-trade day by the night range (a description, after the result)',
                                                 script='scripts/edge_plan/bad_days.py', prereg=PREREG, claimSlug=CLAIM, ref=f'{CLAIM}_stakes', notes='post-result description; not counted'))) + '\n')
    C, _, _ = calendar(); Z = pd.read_parquet(RP.BR_BOOK).copy(); Z['day'] = pd.DatetimeIndex(pd.to_datetime(Z.trade_date)).as_unit('ns'); Z = Z[(Z.day >= SP.LO) & (Z.day <= SP.HI)].copy()
    Z['usd'] = 2.0 * (Z.gross.astype(float) / Z.adr.astype(float) * SP.ADR_NOW - SP.COST); Z['stop'] = 2.0 * Z.risk.astype(float) / Z.adr.astype(float) * SP.ADR_NOW; Z['R'] = Z.usd / Z.stop
    g = Z.groupby('day'); C = C.join(pd.DataFrame(dict(stake=g.stop.sum(), stop1=g.stop.median(), chk=g.usd.sum())), how='left'); has, y = sess(C, 'br'); assert np.abs(C.chk.to_numpy(float)[has] - y[has]).max() < 1e-6
    th = third(C.nr); q = float(np.quantile(y[has], 0.25)); st = C.stake.to_numpy(float); r = np.where(has, y / np.where(st > 0, st, NAN), NAN); R = dict(look=int(open(mk).read().strip()), bad_cut=q, night={}, own_stop={}, strong_open={})
    lo, wi, net = y[has & (y < 0)].sum(), y[has & (y > 0)].sum(), y[has].sum()
    print(f"look {R['look']} | break and run by the night's range (LOW / MID / HIGH third); a bad day = at or under {q:+.0f}")
    for nm, v in (('LOW', -1.0), ('MID', 0.0), ('HIGH', 1.0)):
        m = has & (th == v); z = y[m]
        R['night'][nm] = d = dict(n=int(m.sum()), stop1=float(np.median(C.stop1.to_numpy(float)[m])), stake=float(np.median(st[m])), mean=float(z.mean()), sd=float(z.std()), bad=float((z <= q).mean()), up=float((z > 0).mean()),
                                  up_day=float(z[z > 0].mean()), dn_day=float(z[z < 0].mean()), r=float(np.nanmean(r[m])), loss_share=float(z[z < 0].sum() / lo), win_share=float(z[z > 0].sum() / wi), net_share=float(z.sum() / net))
        print(f"  {nm:4s} {d['n']:4d} sessions | stop a trade {d['stop1']:4.0f}, stake a session {d['stake']:4.0f} | a session {d['mean']:+6.1f} (spread {d['sd']:4.0f}) | up {100 * d['up']:.0f}%: up day {d['up_day']:+5.0f}, down day {d['dn_day']:+5.0f}"
              f" | bad days {100 * d['bad']:.0f}% | per unit of stake {d['r']:+.3f} | share of losing dollars {100 * d['loss_share']:.0f}%, of winning {100 * d['win_share']:.0f}%, of the net {100 * d['net_share']:.0f}%")
    ok = has & np.isfinite(r); t = gap(r[ok], (th == 1.0)[ok], (th == -1.0)[ok], C.index[ok]); R['night']['r_gap'] = t
    print(f"  result per unit of stake, HIGH minus LOW: {t['diff']:+.3f} [{t['ci90'][0]:+.3f}, {t['ci90'][1]:+.3f}] p {t['p']:.3f} | halves {t['h1']:+.3f} / {t['h2']:+.3f} | 2023-25 {t['late']:+.3f}")
    c1, c2 = (float(Z.stop.quantile(k)) for k in (1 / 3, 2 / 3)); print(f'break and run by the trade\'s own stop in dollars (thirds of the book: under {c1:.0f}, to {c2:.0f}, over)')
    for nm, m in (('small', Z.stop <= c1), ('middle', (Z.stop > c1) & (Z.stop <= c2)), ('large', Z.stop > c2)):
        z = Z[m]; R['own_stop'][nm] = d = dict(n=int(len(z)), stop=float(z.stop.median()), mean=float(z.usd.mean()), r=float(z.R.mean()), win=float((z.usd > 0).mean()), net_share=float(z.usd.sum() / Z.usd.sum()), loss_share=float(z.usd[z.usd < 0].sum() / Z.usd[Z.usd < 0].sum()))
        print(f"  {nm:6s} {d['n']:4d} trades | stop {d['stop']:4.0f} | a trade {d['mean']:+6.1f} | per unit of stop {d['r']:+.3f} | up {100 * d['win']:.0f}% | share of the net {100 * d['net_share']:.0f}%, of losing dollars {100 * d['loss_share']:.0f}%")
    hs, ys = sess(C, 'so'); qs = float(np.quantile(ys[hs], 0.25)); print('strong open by the night\'s range (its stop is a fixed quarter of ADR20)')
    for nm, v in (('LOW', -1.0), ('MID', 0.0), ('HIGH', 1.0)):
        m = hs & (th == v); z = ys[m]; R['strong_open'][nm] = d = dict(n=int(m.sum()), mean=float(z.mean()), sd=float(z.std()), bad=float((z <= qs).mean()), dn_day=float(z[z < 0].mean()))
        print(f"  {nm:4s} {d['n']:4d} sessions | a session {d['mean']:+6.1f} (spread {d['sd']:4.0f}) | bad days {100 * d['bad']:.0f}% | down day {d['dn_day']:+5.0f}")
    json.dump(R, open(os.path.join(OUT, 'stakes.json'), 'w'), indent=1)


def synth(days):
    """Made-up bars: flat at 100, one bar a minute 18:00-15:59; session j has a cash high of 100 + j, a night high of 100 + 2j, volume 1 a bar and 50 in the 08:30 bar."""
    out = []
    for j, d in enumerate(pd.DatetimeIndex(days)):
        i = np.arange(1320); st = (1080 + i) % 1440; ns = (d - pd.Timedelta(hours=6)).value + i * 60_000_000_000; hi = np.full(1320, 100.0); vol = np.ones(1320)
        hi[1000] = 100.0 + j; hi[200] = 100.0 + 2 * j; vol[st == 510] = 50.0
        out.append(pd.DataFrame(dict(contract='NQX', open=100.0, high=hi, low=100.0, close=100.0, volume=vol, trade_date=d, ns=ns, clock=st + 1, thin=False)))
    return pd.concat(out, ignore_index=True)


def selftest():
    T = []; ok = lambda nm, c: T.append((nm, bool(c)))   # noqa: E731
    r = prior_rank([1, 2, 3, 2, 5], 3, 2); ok('rank by hand', np.isnan(r[0]) and np.isnan(r[1]) and r[2] == 1.0 and abs(r[3] - 0.5) < 1e-12 and r[4] == 1.0)
    g = third([0.0, 1 / 3, 0.5, 2 / 3, 1.0, NAN]); ok('thirds, cuts included', list(g[:5]) == [-1, -1, 0, 1, 1] and np.isnan(g[5]))
    cpi, nfp, drop = release_days()
    ok('release rule on the real file', len(cpi) == 108 and len(nfp) == 108 and '2023-02-14' in cpi and '2023-02-10' in drop and '2024-01-05' in nfp and {'2024-01-10', '2024-08-21', '2020-05-11'} <= drop and len(drop) == 10)
    days = pd.bdate_range('2020-02-03', periods=30); X = build(synth(days)); j = 22; x = X.iloc[j]
    ok('made-up bars: cash range, night range, night volume, 08:30 volume', x.rng == j and x.onr == 2 * j and x.onv == 930 + 49 and x.v830 == 50 and x.co == 100 and x.cc == 100)
    ok('made-up bars: yesterday over the 20-session average', abs(x.yr_raw - (j - 1) / np.mean(np.arange(j - 20, j))) < 1e-12 and abs(x.nr_raw - 2 * j / np.mean(np.arange(j - 20, j))) < 1e-12)
    at = lambda col, d: bool(X[col].loc[pd.Timestamp(d)])   # noqa: E731
    ok('made-up bars: flags', at('cpi', '2020-02-13') and not at('cpi', '2020-02-11') and at('nfp', '2020-02-07') and at('nfp', '2020-03-06') and at('cpi', '2020-03-11') and at('news', '2020-02-13') and not at('news', '2020-02-12'))
    rg = np.random.default_rng(7); n = 1500; d = pd.bdate_range('2017-01-02', periods=n); f = rg.random(n) < 0.125; has = np.ones(n, bool); y0 = rg.normal(0, 400, n); y1 = y0 + 150.0 * f
    g0 = gap(y0, f, ~f, d); g1 = gap(y1, f, ~f, d); s0, s1 = slid(y0, has, f, ~f), slid(y1, has, f, ~f)
    ok('no effect planted: not found', g0['p'] > 0.05 and s0 > 0.05); ok('150 dollars planted on the flagged days: found by both tests', g1['p'] < 0.01 and s1 < 0.01 and abs(g1['diff'] - g0['diff'] - 150.0) < 1e-9)
    ok('verdict rule', verdict(dict(diff=5, h1=1, h2=2, late=3, p=0.001, slid_p=0.01), 0.01) == 'SHOWN' and verdict(dict(diff=5, h1=1, h2=2, late=-3, p=0.01, slid_p=0.01), 0.04) == 'LEAN'
       and verdict(dict(diff=5, h1=-1, h2=2, late=3, p=0.001, slid_p=0.001), 0.001) == 'NOT SHOWN' and verdict(dict(diff=-5, h1=-1, h2=-2, late=-3, p=0.2, slid_p=0.2), 0.5) == 'NOT SHOWN')
    for nm, c in T:
        print('PASS' if c else 'FAIL', nm)
    print(f'selftest {sum(c for _, c in T)} of {len(T)}'); assert all(c for _, c in T)


if __name__ == '__main__':
    dict(selftest=selftest, probe=probe, run=run, audit=audit, stakes=stakes)[sys.argv[1]]()
