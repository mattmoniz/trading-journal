"""Register row 385 (family vx_around_trades_20261207, DESCRIBED ONLY, 0 counted tests; plan docs/VX_AROUND_TRADES_PREREG_20261207.md). The user 2026-12-07: "What does it look
like before during and after a winning set-up? ... a losing set-up? Does it come ahead? Is it late to the party? Does it forecast anything at that very moment? ... certain times of day
that it tends to be a little more on-point?" Intraday VIX1D does not exist here; VIX FUTURES (front month, tick data) are the intraday gauge.
For every trade in row 381's 56 saved books (NQ 2016-10..2025-05), the VX front-month move (VIX points) in four windows, signed so POSITIVE = VX moved the way that AGREES with the
trade (VX down for a long, up for a short):
  pre30  [entry-30m, entry)   pre5  [entry-5m, entry)   during  [entry, exit)   post30  [exit, exit+30m)
each raw and as a RESIDUAL (VX move minus beta x the NQ move over the same window, beta per calendar quarter from 1-minute changes): the residual is the part NQ did not already do.
Minute bars are stamped at their START (cv-118): the reading AT time t is the close of the minute that started at floor(t) - 1 min.
Stages: cache (VX front-month minutes + NQ minutes, no trade result read) | selftest | run (logs ONE look first, hr-023)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vx_around_trades.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts'), os.path.join(ROOT, 'scripts', 'vx_flow')):
    sys.path.insert(0, _p)
import edge_rotation as ER  # noqa: E402
from edge_rotation_vault import family_of  # noqa: E402

L = ER.L
OUT = os.path.join(ER.EP, 'vx_around_trades')
FAMILY = CLAIM = 'vx_around_trades_20261207'
PREREG = 'docs/VX_AROUND_TRADES_PREREG_20261207.md'
MIN = 60_000_000_000
WINDOWS = ('pre30', 'pre5', 'during', 'post30')
BLOCKS = ['18:00-01:59', '02:00-09:29', '09:30-11:29', '11:30-13:29', '13:30-17:59']
MONTHS = 'FGHJKMNQUVXZ'
N_BOOT = 1000


def chain(lo=(2016, 8), hi=(2025, 7)):
    out = []
    for y in range(lo[0], hi[0] + 1):
        for m, c in enumerate(MONTHS, 1):
            if (y, m) >= lo and (y, m) <= hi:
                out.append(f'VX{c}{y % 100:02d}')
    return out


def cache():
    """VX front month (volume roll, 2 RTH days) and NQ stitched closes, both on a UTC minute grid (ns of the minute START). No trade result is read."""
    import vx_flow_lead_explore as VXL
    os.makedirs(OUT, exist_ok=True); ch = chain()
    per, rolls, readable = VXL.vx_front_schedule(confirm_days=2, chain=ch)
    parts, start, idx = [], pd.Timestamp('2000-01-01'), 0
    for ts, ni in rolls + [(pd.Timestamp('2100-01-01'), None)]:
        g = per[ch[idx]]; parts.append(g[(g.index >= start) & (g.index < ts)].assign(sym=ch[idx])); start, idx = ts, (ni if ni is not None else idx)
    V = pd.concat(parts); ns = pd.DatetimeIndex(V.index).tz_localize('America/New_York', ambiguous='NaT', nonexistent='NaT').tz_convert('UTC').as_unit('ns')
    V = pd.DataFrame({'ns': ns.asi8, 'vx': V['c'].to_numpy(float), 'vsym': V['sym'].to_numpy()})[~ns.isna()]
    V.to_parquet(os.path.join(OUT, 'vx_minutes.parquet')); json.dump(readable, open(os.path.join(OUT, 'vx_rolls.json'), 'w'), indent=0)
    d = pd.read_parquet(os.path.join(ROOT, 'scratch', 'quant', 'roll', 'stitched_1m_NQ.parquet'), columns=['contract', 'close', 'trade_date'],
                        filters=[('trade_date', '>=', pd.Timestamp('2016-09-01')), ('trade_date', '<=', pd.Timestamp(ER.HI))])
    t = pd.DatetimeIndex(d.index); t = (t.tz_localize('UTC') if t.tz is None else t.tz_convert('UTC')).as_unit('ns')
    pd.DataFrame({'ns': t.asi8, 'nq': d['close'].to_numpy(float), 'ncon': d['contract'].astype(str).to_numpy()}).to_parquet(os.path.join(OUT, 'nq_minutes.parquet'))
    print('VX minutes', len(V), 'rolls', len(readable), '| NQ minutes', len(d))


def library_with_side():
    """Row 381's library, the same rows, plus each trade's side (+1 long, -1 short) from its own book."""
    import glob
    lib = ER.library(); EP = ER.EP; side = {}

    def put(name, D, e, s):
        side[name] = pd.DataFrame({'e': np.asarray(e, np.int64), 'td': pd.to_datetime(D.trade_date).to_numpy(), 'side': np.sign(np.asarray(s, float))})
    G = pd.read_parquet(os.path.join(EP, 'good_list', 'calib_NQ.parquet'))
    for c, D in G.groupby('cell', sort=True):
        put('GL1:' + c, D, D.start_ns, D.s)
    for f in sorted(glob.glob(os.path.join(EP, 'good_list_r2', 'rides_*.parquet'))) + sorted(glob.glob(os.path.join(EP, 'good_list_r2b', 'rides_*.parquet'))):
        D = pd.read_parquet(f)
        for c, d in D.groupby('cell', sort=True):
            put('GL2:' + c, d, d.start_ns, d.s)
    for f in ('trades_NQ_BASE_with', 'trades_NQ_MID_with', 'trades_NQ_OPP_with', 'trades_NQ_RE_with'):
        D = pd.read_parquet(os.path.join(EP, 'break_more_trades', f + '.parquet'))
        for c, d in D.groupby('cell', sort=True):
            put('BRK:' + c, d, d.ns, d.side)
    for f in ('trades_NQ_EVE_with', 'trades_NQ_GIB_with'):
        D = pd.read_parquet(os.path.join(EP, 'globex_break_run', f + '.parquet'))
        for c, d in D.groupby('cell', sort=True):
            put('GBX:' + c, d, d.ns, d.side)
    S = pd.read_parquet(os.path.join(EP, 'opening_half_hour_vault', 'calib_NQ_IN_BEFORE.parquet')); S = S[S.fifth.astype(bool)]; put('STRONG_OPEN', S, S.start_ns, S.s)
    A = pd.read_parquet(os.path.join(ER.AC.OUT, 'calib_days.parquet')); A = A[A.strong]
    e = (pd.to_datetime(A.trade_date).dt.tz_localize('America/New_York') + pd.Timedelta(minutes=ER.AC.T_DEC)).dt.tz_convert('UTC').dt.tz_localize(None).astype('datetime64[ns]').astype('int64').to_numpy()
    put('AFTERNOON_CARRY', A, e, A.M)
    out = {}
    for n, F in lib.items():
        S_ = side[n].drop_duplicates(['td', 'e']); M = F.merge(S_, left_on=['trade_date', 'e'], right_on=['td', 'e'], how='left', validate='many_to_one')
        assert len(M) == len(F) and M.side.isin([-1.0, 1.0]).all(), f'side missing for {n}'
        out[n] = M.drop(columns='td')
    return out


# ---------------------------------------------------------------- pure pieces
class Grid:
    """Minute closes keyed by the minute START (ns); at(t) = the close of the minute that started at floor(t) - 1 min (known at t), stale after 5 minutes."""
    def __init__(self, ns, val, key):
        o = np.argsort(ns, kind='stable'); self.ns, self.val, self.key = np.asarray(ns)[o], np.asarray(val, float)[o], np.asarray(key)[o]

    def at(self, t):
        q = (np.asarray(t, np.int64) // MIN) * MIN - MIN; i = np.searchsorted(self.ns, q, side='right') - 1; ok = (i >= 0)
        i = np.clip(i, 0, None); ok &= (q - self.ns[i]) <= 5 * MIN
        return np.where(ok, self.val[i], np.nan), np.where(ok, self.key[i], None)


def betas(vx, nq):
    """Per calendar quarter: slope of the 1-minute VX change on the 1-minute NQ change (same contracts, both minutes present)."""
    m = pd.DataFrame({'ns': vx.ns, 'vx': vx.val, 'vk': vx.key}).merge(pd.DataFrame({'ns': nq.ns, 'nq': nq.val, 'nk': nq.key}), on='ns', how='inner').sort_values('ns')
    same = (m.ns.diff() == MIN) & (m.vk == m.vk.shift()) & (m.nk == m.nk.shift()); dv, dn = m.vx.diff()[same], m.nq.diff()[same]
    q = pd.to_datetime(m.ns[same]).dt.to_period('Q'); D = pd.DataFrame({'q': q, 'dv': dv, 'dn': dn})
    return D.groupby('q').apply(lambda g: float(np.cov(g.dv, g.dn)[0, 1] / np.var(g.dn, ddof=1)))


def window_moves(vx, nq, beta, a, b):
    """VX change, NQ change and residual between times a and b (arrays of ns); NaN if either end is missing or crosses a contract."""
    va, ka = vx.at(a); vb, kb = vx.at(b); na, ja = nq.at(a); nb, jb = nq.at(b)
    ok = (ka == kb) & (ja == jb) & np.isfinite(va) & np.isfinite(vb) & np.isfinite(na) & np.isfinite(nb)
    q = pd.to_datetime(np.asarray(a, np.int64)).to_period('Q'); be = beta.reindex(q).to_numpy(float)
    dv, dn = np.where(ok, vb - va, np.nan), np.where(ok, nb - na, np.nan)
    return dv, dn, dv - be * dn


def block_of(e_ns):
    et = pd.to_datetime(np.asarray(e_ns, np.int64)).tz_localize('UTC').tz_convert('America/New_York'); m = et.hour * 60 + et.minute
    return np.select([(m >= 1080) | (m < 120), m < 570, m < 690, m < 810], [0, 1, 2, 3], 4)


def day_boot(vals, groups, days, n=N_BOOT, seed=0):
    """Difference of means (group 1 minus group 0), resampling whole trading days. Returns point, 90% range."""
    ok = np.isfinite(vals); v, g, d = vals[ok], groups[ok], days[ok]; u, di = np.unique(d, return_inverse=True); T = len(u)
    if T < 2 or (g == 1).sum() < 2 or (g == 0).sum() < 2:
        return float('nan'), [float('nan'), float('nan')], int((g == 1).sum()), int((g == 0).sum())
    s1, c1 = np.bincount(di, v * (g == 1), T), np.bincount(di, (g == 1).astype(float), T); s0, c0 = np.bincount(di, v * (g == 0), T), np.bincount(di, (g == 0).astype(float), T)
    pt = s1.sum() / c1.sum() - s0.sum() / c0.sum(); rng = np.random.default_rng(seed); bs = []
    for _ in range(n):
        w = np.bincount(rng.integers(0, T, T), minlength=T); bs.append((w @ s1) / (w @ c1) - (w @ s0) / (w @ c0))
    bs = np.array(bs); return round(float(pt), 4), [round(float(np.percentile(bs, 5)), 4), round(float(np.percentile(bs, 95)), 4)], int(c1.sum()), int(c0.sum())


def selftest():
    ok = []
    g = Grid(np.array([0, MIN, 2 * MIN, 3 * MIN]), np.array([10., 11., 12., 13.]), np.array(['a'] * 4))
    ok.append(('reading at t uses the minute that started 1 min before floor(t)', g.at(np.array([3 * MIN + 5]))[0][0] == 12.0))
    ok.append(('stale beyond 5 minutes is missing', np.isnan(g.at(np.array([20 * MIN]))[0][0])))
    rng = np.random.default_rng(3); n = 4000; days = rng.integers(0, 400, n); grp = rng.integers(0, 2, n); v = rng.normal(size=n) + 0.3 * grp
    pt, ci, _, _ = day_boot(v, grp, days, n=300); ok.append(('a planted 0.3 difference is recovered inside its range', ci[0] < 0.3 < ci[1] and 0.2 < pt < 0.4))
    ok.append(('time-of-day blocks', list(block_of(pd.to_datetime(['2020-01-02 15:00', '2020-01-02 08:00', '2020-01-02 23:30']).as_unit('ns').asi8)) == [2, 1, 0]))
    for n_, g_ in ok:
        print('PASS' if g_ else 'FAIL', n_)
    sys.exit(0 if all(g_ for _, g_ in ok) else 1)


# ---------------------------------------------------------------- the one look
SIM1_BREAK = ('BRK:IB_BO', 'BRK:ON_BO')                       # the two cells Sim1's break and run trades (row 325 / 328)


def BREAK_GROUPS(T):
    """The user (2026-12-07, before the look): 'I mean the brk btw'. Time-of-day cuts are shown for these and for all trades."""
    return {'all trades': np.ones(len(T), bool), 'BRK (all break books)': T.rule.str.startswith('BRK:').to_numpy(), 'Sim1 break and run (BRK:IB_BO + BRK:ON_BO)': T.rule.isin(SIM1_BREAK).to_numpy()}


def groups(T):
    g = BREAK_GROUPS(T)
    for f in sorted(T.fam.unique()):
        g[f] = (T.fam == f).to_numpy()
    g['overnight breaks (GBX)'] = T.rule.str.startswith('GBX:').to_numpy()
    return g


def trades():
    lib = library_with_side(); rows = []
    for n, F in lib.items():
        sd = F.x.std(ddof=1)
        rows.append(pd.DataFrame({'rule': n, 'fam': family_of(n), 'td': F.trade_date.to_numpy(), 'e': F.e.to_numpy(np.int64), 'end': F.end.to_numpy(np.int64), 'side': F.side.to_numpy(float),
                                  'z': (F.x / sd).to_numpy(float), 'usd': (F.x * F.mult - 3.0).to_numpy(float), 'win': (F.x > 0).to_numpy()}))
    T = pd.concat(rows, ignore_index=True); T['day'] = pd.factorize(T.td)[0]; T['block'] = block_of(T.e.to_numpy()); return T


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    assert os.path.exists(os.path.join(OUT, 'vx_minutes.parquet')), 'run the cache stage first'
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=FAMILY, dataWindow=f'{ER.LO}..{ER.HI} NQ saved per-trade books; VX front-month and NQ stitched minutes', kind='EXPLORE', tests=0,
                             script='scripts/edge_plan/vx_around_trades.py', prereg=PREREG, claimSlug=CLAIM, ref='register row 385',
                             label="row 385: VIX futures before / during / after winning and losing trades of the 56 saved books, by family and time of day (the user's question); described only",
                             notes={'reads': 'row 381 saved books; VX tick files 2016-2025 (front month); stitched NQ minutes'}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(mk, 'w').write(str(lk))
    V = pd.read_parquet(os.path.join(OUT, 'vx_minutes.parquet')); Nq = pd.read_parquet(os.path.join(OUT, 'nq_minutes.parquet'))
    vx, nq = Grid(V.ns.to_numpy(), V.vx.to_numpy(), V.vsym.to_numpy()), Grid(Nq.ns.to_numpy(), Nq.nq.to_numpy(), Nq.ncon.to_numpy()); del V, Nq
    beta = betas(vx, nq); T = trades(); e, end, sgn = T.e.to_numpy(), T.end.to_numpy(), -T.side.to_numpy()
    print('look', open(mk).read().strip(), '| trades', len(T), '| beta median', round(float(beta.median()), 5), flush=True)
    span = {'pre30': (e - 30 * MIN, e), 'pre5': (e - 5 * MIN, e), 'during': (e, end), 'post30': (end, end + 30 * MIN)}
    for w, (a, b) in span.items():
        dv, dn, rs = window_moves(vx, nq, beta, a, b); T[w + '_raw'], T[w + '_res'] = sgn * dv, sgn * rs
    res = {'coverage': {w: int(np.isfinite(T[w + '_res']).sum()) for w in WINDOWS}, 'trades': len(T), 'beta_by_quarter_median': round(float(beta.median()), 5),
           'A_winners_vs_losers': {}, 'B_path': {}, 'C_forecast': {}, 'D_time_of_day': {}}
    days = T.day.to_numpy(); win = T.win.to_numpy().astype(int)
    for f, m in groups(T).items():
        for w in WINDOWS:
            for k in ('raw', 'res'):
                v = T[f'{w}_{k}'].to_numpy(); pt, ci, n1, n0 = day_boot(v[m], win[m], days[m], seed=11)
                res['A_winners_vs_losers'][f'{f} | {w} | {k}'] = dict(winners=round(float(np.nanmean(v[m & (win == 1)])), 4), losers=round(float(np.nanmean(v[m & (win == 0)])), 4), diff=pt, ci90=ci, n_win=n1, n_loss=n0)
    for k in (-30, -15, -5, -1, 5, 15, 30, 60):
        a, b = (e + k * MIN, e) if k < 0 else (e, e + k * MIN); dv, dn, rs = window_moves(vx, nq, beta, a, b); v = sgn * rs
        for gn, gm in BREAK_GROUPS(T).items():
            res['B_path'][f'{gn} | {k}'] = dict(winners=round(float(np.nanmean(v[gm & (win == 1)])), 4), losers=round(float(np.nanmean(v[gm & (win == 0)])), 4))
    for w in ('pre5', 'pre30'):
        v = T[w + '_res'].to_numpy(); ok = np.isfinite(v); q1, q2 = np.quantile(v[ok], [1 / 3, 2 / 3]); top, bot = ok & (v >= q2), ok & (v <= q1)
        for f, m in groups(T).items():
            sel = m & (top | bot); g = top.astype(int)
            pt, ci, n1, n0 = day_boot(T.z.to_numpy()[sel], g[sel], days[sel], seed=21)
            res['C_forecast'][f'{f} | {w}'] = dict(z_gap_top_minus_bottom=pt, ci90=ci, usd_top=round(float(T.usd[m & top].mean()), 2), usd_bottom=round(float(T.usd[m & bot].mean()), 2),
                                                    winrate_top=round(float(T.win[m & top].mean()), 3), winrate_bottom=round(float(T.win[m & bot].mean()), 3), n_top=n1, n_bottom=n0)
        for (gn, gm), (bi, bn) in [(x, y) for x in BREAK_GROUPS(T).items() for y in enumerate(BLOCKS)]:
            m = gm & (T.block == bi).to_numpy(); bn = f'{gn} | {bn}'; sel = m & (top | bot); pt, ci, n1, n0 = day_boot(T.z.to_numpy()[sel], top.astype(int)[sel], days[sel], seed=31 + bi)
            d2 = day_boot(v[m], win[m], days[m], seed=41 + bi)
            res['D_time_of_day'][f'{bn} | {w}'] = dict(z_gap_top_minus_bottom=pt, ci90=ci, usd_top=round(float(T.usd[m & top].mean()), 2), usd_bottom=round(float(T.usd[m & bot].mean()), 2), n_top=n1, n_bottom=n0,
                                                         winners_minus_losers_res=d2[0], wl_ci90=d2[1])
    json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'cache': cache, 'selftest': selftest, 'run': run}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
