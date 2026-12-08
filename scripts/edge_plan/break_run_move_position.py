"""Where in the move did the break fire? (the user 2026-12-08: 'how far into that existing move or the day's move or that particular rotational move ... was it at the beginning
of the move, the middle, the end ... that'll dictate how much more to expect ... it's all relative to a certain type of day'). DESCRIPTION ONLY (tests = 0), the 4,063 saved break and
run trades 2016-10-07..2025-05-16, nothing later. Everything is known at the break (bars that CLOSED before the entry bar); the END of a move is not known then, so 'quarter of the
move' is measured against what a typical day / swing has been, frozen before reading:
  day_move   = how far the cash session (from 09:30) had already gone the break's way: long (entry - cash low so far), short (cash high so far - entry), / ADR20; quarters 0-.25-.5-.75-up.
  swing      = the current swing so far (zigzag, reversal 0.10 ADR20; the leg's start = the last opposite pivot, or the running extreme if the leg is not yet confirmed) / the median
               finished swing of the 20 sessions before; book quartiles.
  day_type   = the cash range so far / the median cash range at the same minute over the 20 sessions before; thirds: quiet / normal / wild.
  with_day   = the break goes the same way as the cash session's net move so far.
Per bucket: trades, today's rule dollars a trade (day-blocked 90 %), the reach (furthest run in R before the stop or 16:00, R = D / 4), shares reaching 1R / 2R / 4R, breakeven at
a +1R close minus hold. Plus day_type x day_move and side x day_move. Many cuts on years already searched: LEADS. Stage `today`: the context readings (no outcomes) of the forward
breaks from 2026-12-01, against the same cuts.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_move_position.py selftest|table|today"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_advisor as ADV  # noqa: E402
import break_run_reach as BRR  # noqa: E402
BRM = ADV.BRM; QV = BRM.QV
ROOT = BRM.MAIN_ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_run_move_position'); CTX = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_run_context_table', 'market_entry.parquet')
FAMILY = CLAIM = 'break_run_model_20261208'; ZZ, NDAYS, OPEN_CLK = 0.10, 20, 571      # clock = the minute of the bar's CLOSE: the 09:30 bar closes at 571


def zigzag(h, l, thr):
    """Causal zigzag. Returns per bar: state (+1 up leg, -1 down leg), the price of the last confirmed pivot, and the running extreme since it; and the finished legs
    (confirm bar, size). thr is per bar (points)."""
    n = len(h); st = np.zeros(n, np.int8); piv = np.full(n, np.nan); ext = np.full(n, np.nan); legs_at, legs_sz = [], []
    s, p, x = 0, np.nan, np.nan; hi, lo = h[0], l[0]
    for k in range(n):
        if s == 0:
            hi, lo = max(hi, h[k]), min(lo, l[k])
            if hi - lo >= thr[k]:
                s = 1 if h[k] >= hi else -1; p = lo if s == 1 else hi; x = hi if s == 1 else lo
        elif s == 1:
            if h[k] > x:
                x = h[k]
            elif x - l[k] >= thr[k]:
                legs_at.append(k); legs_sz.append(x - p); s, p, x = -1, x, l[k]
        else:
            if l[k] < x:
                x = l[k]
            elif h[k] - x >= thr[k]:
                legs_at.append(k); legs_sz.append(p - x); s, p, x = 1, x, h[k]
        st[k], piv[k], ext[k] = s, p, x
    return st, piv, ext, np.array(legs_at, int), np.array(legs_sz, float)


def swing_so_far(side, entry, st, piv, ext):
    """The current swing in the break's direction at the bar before the entry: up leg for a long starts at the last low pivot; if the leg is still down, at the running low."""
    if side == 1:
        start = piv if st == 1 else ext
        return entry - start
    start = piv if st == -1 else ext
    return start - entry


def selftest():
    h = np.array([10, 11, 12, 11, 10, 9, 10, 11, 12, 13], float); l = h - 0.5; st, piv, ext, la, ls = zigzag(h, l, np.full(10, 2.0))
    ok = [('an up leg then a 2.5-point drop confirms a high pivot at 12', 12.0 in piv and ls[0] == 12.0 - 9.5),
          ('after the low at 8.5 the up leg is confirmed and starts there', st[-1] == 1 and piv[-1] == 8.5),
          ('a long break at 13 has run 4.5 from the swing low', swing_so_far(1, 13.0, st[-1], piv[-1], ext[-1]) == 4.5),
          ('a short in a confirmed up leg measures from the running high', swing_so_far(-1, 12.0, 1, 8.5, 13.0) == 1.0)]
    for nm, v in ok:
        print('PASS' if v else 'FAIL', nm)
    sys.exit(0 if all(v for _, v in ok) else 1)


def readings(B, Z, adr20_by_date):
    """Context readings for breaks Z (cols ns, trade_date, side, entry) on bars B (full sessions). Uses only bars that closed before the entry bar opened."""
    ns, h, l, c, clk = (B[x].to_numpy() for x in ('ns', 'high', 'low', 'close', 'clock')); td = pd.to_datetime(B.trade_date).to_numpy()
    thr = pd.Series(pd.to_datetime(B.trade_date)).map(adr20_by_date).to_numpy(float) * ZZ; thr = np.where(np.isfinite(thr), thr, np.inf)
    st, piv, ext, la, ls = zigzag(h, l, thr); la_td = td[la] if len(la) else np.array([], 'datetime64[ns]')
    cash = (clk >= OPEN_CLK) & (clk <= 960); days = np.unique(td)
    # per session cash range so far by close-minute
    rng_at = {}
    S = pd.DataFrame(dict(td=td[cash], clk=clk[cash], h=h[cash], l=l[cash]))
    for d, g in S.groupby('td', sort=True):
        r = (g.h.cummax() - g.l.cummin()).to_numpy(); rng_at[np.datetime64(d)] = pd.Series(r, index=g.clk.to_numpy())
    ci_ = np.flatnonzero(cash); g = pd.Series(ci_).groupby(td[ci_]); cash_first = {np.datetime64(k): int(v) for k, v in g.min().items()}; cash_last = {np.datetime64(k): int(v) for k, v in g.max().items()}
    out = []
    for z in Z.itertuples(index=False):
        d = np.datetime64(pd.Timestamp(z.trade_date)); kb = int(np.searchsorted(ns, z.ns))   # the break bar (closed before the entry bar opens)
        adr = adr20_by_date.get(pd.Timestamp(z.trade_date), np.nan); side, e = int(z.side), float(z.entry)
        lo_i = cash_first.get(d); idx = np.arange(lo_i, min(kb, cash_last[d]) + 1) if lo_i is not None and lo_i <= kb else np.array([], int)
        r = dict(day_move=np.nan, swing_ratio=np.nan, day_type=np.nan, with_day=np.nan, swing_adr=np.nan)
        if len(idx) and np.isfinite(adr):
            lo_, hi_ = l[idx].min(), h[idx].max(); o0 = B.open.to_numpy()[idx[0]]
            r['day_move'] = ((e - lo_) if side == 1 else (hi_ - e)) / adr; r['with_day'] = float(np.sign(c[kb] - o0) == side)
            k_clk = int(clk[kb]); prev = [x for x in days[days < d][-NDAYS:]]
            ref = [rng_at[np.datetime64(p)].asof(k_clk) for p in prev if np.datetime64(p) in rng_at]
            ref = [x for x in ref if np.isfinite(x)]
            if len(ref) >= 15:
                r['day_type'] = float(hi_ - lo_) / float(np.median(ref))
        sw = swing_so_far(side, e, int(st[kb]), piv[kb], ext[kb]) if st[kb] != 0 else np.nan
        if np.isfinite(sw) and np.isfinite(adr):
            r['swing_adr'] = sw / adr
            prev_days = days[days < d][-NDAYS:]
            if len(prev_days):
                sel = (la_td >= prev_days[0]) & (la_td < d); typ = np.median(ls[sel] / thr[la[sel]] * ZZ) if sel.sum() >= 20 else np.nan
                r['swing_ratio'] = (sw / adr) / typ if np.isfinite(typ) and typ > 0 else np.nan
        out.append(r)
    return pd.DataFrame(out)


def adr20_table(B):
    D = B.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); rr = (D.h - D.l); a = rr.shift(1).rolling(NDAYS).mean(); a.index = pd.to_datetime(a.index); return a.to_dict()


def ci(dates, x):
    x = np.asarray(x, float); m = np.isfinite(x); x, dates = x[m], np.asarray(dates)[m]
    if len(x) < 30:
        return [round(float(x.mean()), 1) if len(x) else None, None, None]
    s = pd.Series(x, index=pd.to_datetime(dates)).groupby(level=0).sum().sort_index(); lo, hi = QV.block_ci(s.to_numpy(), 0.90); k = len(s) / len(x)
    return [round(float(x.mean()), 1), round(lo * k, 1), round(hi * k, 1)]


def row(S):
    T = S[S.trig]
    return dict(n=int(len(S)), rule=ci(S.trade_date, S.u_hold), reach_med=round(float(S.reach.median()), 2), r1=round(float((S.reach >= 1).mean()), 2), r2=round(float((S.reach >= 2).mean()), 2),
                r4=round(float((S.reach >= 4).mean()), 2), be_minus_hold=ci(T.trade_date, T.u_be - T.u_hold), med_reading=None)


def table():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-10-07..2025-05-16 NQ: the 4,063 saved break and run trades, calib bars; nothing later', kind='EXPLORE', tests=0,
                            script='scripts/edge_plan/break_run_move_position.py', prereg='docs/BREAK_RUN_MODEL_DESIGN_20261208.md', claimSlug=CLAIM, ref='break position in the move 20261208',
                            label="the user's question: where in the day's move / the swing / the kind of day did the break fire, and how far did it then run; description only", notes={}))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    TR, _ = ADV._load_fit_frames(); E = ADV._load_saved_book(); assert (TR.ns.to_numpy() == E.ns.to_numpy()).all()
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); A = adr20_table(B)
    Z = pd.DataFrame(dict(ns=E.ns.to_numpy(), trade_date=E.trade_date.to_numpy(), side=TR.side.to_numpy(int), entry=TR.entry.to_numpy(float)))
    R = readings(B, Z, A)
    ns, h, l = (B[x].to_numpy() for x in ('ns', 'high', 'low')); i0 = np.searchsorted(ns, E.ns.to_numpy()) + 1; i1 = np.searchsorted(ns, E.end_ns.to_numpy()) + 1
    unit = E.dist.to_numpy(float) / 4.0; stp = TR.entry.to_numpy(float) - TR.side.to_numpy(int) * TR.risk.to_numpy(float)
    reach = np.array([BRR.reach_r(h, l, int(i0[k]), int(i1[k]), int(TR.side.iloc[k]), float(TR.entry.iloc[k]), float(stp[k]), float(unit[k])) for k in range(len(TR))])
    X = pd.read_parquet(CTX); assert (X.ns.to_numpy() == E.ns.to_numpy()).all() and np.allclose(X.u_hold.to_numpy(), TR.usd_p0.to_numpy(float), atol=1e-6)
    X = pd.concat([X.reset_index(drop=True), R], axis=1); X['reach'] = reach
    X['q_day'] = pd.cut(X.day_move, [-np.inf, .25, .5, .75, np.inf], labels=['0-25%', '25-50%', '50-75%', '75%+'])
    sq = X.swing_ratio.quantile([.25, .5, .75]).to_numpy(); X['q_swing'] = pd.cut(X.swing_ratio, [-np.inf, *sq, np.inf], labels=['1st quarter', '2nd', '3rd', '4th'])
    tq = X.day_type.quantile([1 / 3, 2 / 3]).to_numpy(); X['q_type'] = pd.cut(X.day_type, [-np.inf, *tq, np.inf], labels=['quiet', 'normal', 'wild'])
    res = dict(look=int(open(mk).read().strip()), n=int(len(X)), missing=dict(day_move=int(X.day_move.isna().sum()), swing=int(X.swing_ratio.isna().sum()), day_type=int(X.day_type.isna().sum())),
               cuts=dict(swing_ratio=[round(float(v), 3) for v in sq], day_type=[round(float(v), 3) for v in tq]), all=row(X), tables={})
    for name, col, rd in (('day_move', 'q_day', 'day_move'), ('swing', 'q_swing', 'swing_ratio'), ('day_type', 'q_type', 'day_type')):
        res['tables'][name] = {}
        for b, S in X.groupby(col, observed=True):
            rr = row(S); rr['med_reading'] = round(float(S[rd].median()), 3); res['tables'][name][str(b)] = rr
    res['tables']['with_day'] = {('with' if v == 1 else 'against'): row(S) for v, S in X.groupby('with_day')}
    res['tables']['type_x_day'] = {f'{a}|{b}': row(S) for (a, b), S in X.groupby(['q_type', 'q_day'], observed=True)}
    res['tables']['side_x_day'] = {f"{'long' if a == 1 else 'short'}|{b}": row(S) for (a, b), S in X.groupby(['side', 'q_day'], observed=True)}
    res['tables']['side_x_swing'] = {f"{'long' if a == 1 else 'short'}|{b}": row(S) for (a, b), S in X.groupby(['side', 'q_swing'], observed=True)}
    json.dump(res, open(rp, 'w'), indent=1); X.drop(columns=[c for c in X.columns if X[c].dtype == 'category']).to_parquet(os.path.join(OUT, 'trades.parquet'))
    print('look', res['look'], 'n', res['n'], 'missing', res['missing'], 'cuts', res['cuts']); f = lambda v: '%s [%s, %s]' % tuple(v)   # noqa: E731
    for t, D in [('all', {'': res['all']})] + list(res['tables'].items()):
        print('==', t)
        for b, v in D.items():
            print('  %-22s n %4d rule %-21s reach med %.2fR  1R %.2f 2R %.2f 4R %.2f | BE-hold %-21s %s' % (b, v['n'], f(v['rule']), v['reach_med'], v['r1'], v['r2'], v['r4'], f(v['be_minus_hold']), '' if v['med_reading'] is None else 'reading %.2f' % v['med_reading']))


def today():
    import break_run_forward as BRF
    res = json.load(open(os.path.join(OUT, 'result.json'))); B = BRF.OHF.load_window(BRF.SYM, BRF.HIST_FROM, pd.Timestamp.today().normalize() + pd.Timedelta(days=1)); A = adr20_table(B)
    _, Z, _, _, _ = BRF.OYC.book(B); Z = Z[pd.to_datetime(Z.trade_date) >= pd.Timestamp('2026-12-01')].sort_values('ns').reset_index(drop=True)
    R = readings(B, Z[['ns', 'trade_date', 'side', 'entry']], A); sq, tq = res['cuts']['swing_ratio'], res['cuts']['day_type']
    for z, r in zip(Z.itertuples(index=False), R.itertuples(index=False)):
        qd = '0-25%' if r.day_move <= .25 else '25-50%' if r.day_move <= .5 else '50-75%' if r.day_move <= .75 else '75%+'
        qs = 'na' if not np.isfinite(r.swing_ratio) else ['1st quarter', '2nd', '3rd', '4th'][int(np.searchsorted(sq, r.swing_ratio))]
        qt = 'na' if not np.isfinite(r.day_type) else ['quiet', 'normal', 'wild'][int(np.searchsorted(tq, r.day_type))]
        t = pd.Timestamp(z.ns, tz='UTC').tz_convert('America/New_York').strftime('%H:%M')
        print(f"{pd.Timestamp(z.trade_date).date()} {z.cell} {'LONG ' if z.side == 1 else 'SHORT'} break bar {t} entry {z.entry:.2f} | day's move so far {r.day_move:.2f} ADR ({qd}) | swing {r.swing_ratio:.2f}x typical ({qs}) | day {r.day_type:.2f}x usual by now ({qt}) | with the day {bool(r.with_day)}")


if __name__ == '__main__':
    {'selftest': selftest, 'table': table, 'today': today}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
