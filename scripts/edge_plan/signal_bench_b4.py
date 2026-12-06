"""Row 334: the signal bench, batch 4 (prereg docs/SIGNAL_BENCH_B4_PREREG_20261206.md; family signal_bench_b4_20261206).
Among the break trades the plain rule takes, do 16 inputs about YESTERDAY'S VALUE AREA (the app's own computeProfile, hr-021 / hr-022) and about the BOND AND CURRENCY
MOVES that came before the cash open (10-year note and euro futures, hourly, known by 09:30) sort the better trades from the worse ones?  NQ + ES + RTY, 2016-09-09..2025-05-16.
Batch 2's method unchanged (signal_bench_b2: side, market and the picker's 31 inputs out first; HIGH / LOW split inside market-and-side cells).
No bar after 2025-05-16, none of 2010-2016.   Stages: selftest | feat (builds the inputs; no statistic on outcomes) | run (refuses a second run)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/signal_bench_b4.py <stage>"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.abspath(os.path.join(HERE, '..', 'lab'))); sys.path.insert(0, os.path.abspath(os.path.join(HERE, '..', 'quant')))
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import panel as PN  # noqa: E402
import signal_bench as SB  # noqa: E402
import signal_bench_b2 as B2  # noqa: E402
import signal_bench_b3 as B3  # noqa: E402
import stacked_score as SS  # noqa: E402
from build_va4h import run_profiles  # noqa: E402

FAMILY = CLAIM = 'signal_bench_b4_20261206'; PREREG = 'docs/SIGNAL_BENCH_B4_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/signal_bench_b4.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'signal_bench_b4'); TABLE = os.path.join(OUT, 'pooled.parquet'); OLD, ROOTS, ALPHA = SB.OLD, SB.ROOTS, 0.05
NS, S930 = SS.NS, SS.S930; SCALE = {'NQ': 1.0, 'ES': 1.0, 'RTY': 2.5}   # puts each market's tick on computeProfile's 0.25 grid (RTY ticks in 0.10)
ROLL, MINP, BIG, FRESH_NS, ET = 60, 20, 1.5, 2 * 3600 * 10 ** 9, 'America/New_York'
FAM = {"yesterday's value area": ['p_vaS', 'out_vaS', 'p_pocS', 'open_in_va', 'open_outS', 'va_width', 'poc_skew', 'poc_skewS', 'va_migS'],
       'bond and currency moves': ['zn_nightS', 'eur_nightS', 'zn_abs', 'eur_abs', 'zn_agree', 'zn_d5S', 'eur_d5S']}
NEW = [c for v in FAM.values() for c in v]
assert len(NEW) == 16 and not set(NEW) & set(OLD) and not set(NEW) & set(SB.NEW) and not set(NEW) & set(B2.NEW) and not set(NEW) & set(B3.NEW)


def look(name, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ + ES + RTY 1-min bars, ZN + 6E hourly bars (explore history; no bar after 2025-05-16, none of 2010-2016)', kind='EXPLORE',
                                                tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


# ---------------------------------------------------------------- yesterday's value area
def profile_rows(D, rows, scale):
    """computeProfile over the 09:30-15:59 minutes of each listed session row -> {row: (vah, val, poc)} in the market's own prices."""
    def gen():
        for i in rows:
            h, l, v = D['H'][i, S930:NS], D['L'][i, S930:NS], D['V'][i, S930:NS]; m = (v > 0) & np.isfinite(h) & np.isfinite(l)
            if m.sum() >= 30:
                yield str(int(i)), pd.DataFrame({'high': h[m] * scale, 'low': l[m] * scale, 'volume': v[m]})
    return {int(k): (p['vah'] / scale, p['val'] / scale, p['poc'] / scale) for k, p in run_profiles(gen()).items() if p.get('vah') is not None and p.get('val') is not None and p.get('poc') is not None}


def va_levels(D, scale):
    """Per session row: the value area and POC of the row before it (yesterday's cash session), and the value-area middle of the row before that."""
    n = len(D['days']); P = profile_rows(D, np.flatnonzero(D['valid']), scale); a = np.full((n, 3), np.nan)
    for i, v in P.items():
        a[i] = v
    sh = lambda x, k=1: np.r_[np.full(k, np.nan), x[:-k]]   # noqa: E731
    return dict(vah=sh(a[:, 0]), val=sh(a[:, 1]), poc=sh(a[:, 2]), mid2=sh((a[:, 0] + a[:, 1]) / 2, 2), own=a)


def va_inputs(D, VA, Tr):
    """Where the break bar's close (and the 09:30 open) sit against yesterday's value area. Uses the break bar and earlier bars only."""
    i = D['days'].get_indexer(pd.DatetimeIndex(Tr.trade_date)); assert (i >= 0).all(); b = (Tr.m.to_numpy(int) - 1080) % 1440; side = Tr.side.to_numpy(float); A = D['adr'][i]; px = D['C'][i, b]; o = D['o930'][i]
    vah, val, poc = VA['vah'][i], VA['val'][i], VA['poc'][i]; w = vah - val; mid = (vah + val) / 2; ok = np.isfinite(vah + val + poc) & (w > 0); nan = lambda x: np.where(ok, x, np.nan)   # noqa: E731
    with np.errstate(all='ignore'):
        r = D['pdH'][i] - D['pdL'][i]; sk = np.where(r > 0, (poc - (D['pdH'][i] + D['pdL'][i]) / 2) / r, np.nan)
        F = dict(p_vaS=nan(np.clip((px - mid) / w, -2, 2) * side), out_vaS=nan(np.where(side > 0, px > vah, px < val).astype(float)), p_pocS=nan((px - poc) / A * side), open_in_va=nan(((o >= val) & (o <= vah)).astype(float)),
                 open_outS=nan(np.where(o > vah, 1.0, np.where(o < val, -1.0, 0.0)) * side), va_width=nan(w / A), poc_skew=nan(sk), poc_skewS=nan(sk * side), va_migS=nan((mid - VA['mid2'][i]) / A * side),
                 in_va=nan(((px >= val) & (px <= vah)).astype(float)))
    return pd.DataFrame(F)


# ---------------------------------------------------------------- bond and currency moves known by 09:30
def hourly(root):
    h = PN.load(root, 'hourly'); a = pd.DatetimeIndex(h.avail_utc).as_unit('ns').asi8; assert (np.diff(a) > 0).all(); p = h.pts.to_numpy(float)
    return dict(a=a, cum=np.cumsum(np.nan_to_num(p)), brk=np.cumsum(~np.isfinite(p)))


def at(Hh, t_ns):
    """The roll-safe price index at the last hourly bar known at t (NaN when that bar is more than two hours old); and the count of broken rows up to it."""
    k = np.searchsorted(Hh['a'], t_ns, side='right') - 1; ok = (k >= 0) & (t_ns - Hh['a'][np.maximum(k, 0)] <= FRESH_NS); return np.where(ok, Hh['cum'][np.maximum(k, 0)], np.nan), Hh['brk'][np.maximum(k, 0)]


def stamp(days, hhmm):
    return pd.DatetimeIndex([pd.Timestamp(f'{d.date()} {hhmm}') for d in pd.DatetimeIndex(days)]).tz_localize(ET).tz_convert('UTC').tz_localize(None).as_unit('ns').asi8


def macro_table(days, HH):
    """One row per session date. night = the move from the prior session's 16:00 ET to 09:30 ET of the date (the last full hour ends 09:00), d5 = the five sessions to that 16:00;
    each in units of its own spread over the prior 60 sessions (20 at least), so it is known at 09:30."""
    days = pd.DatetimeIndex(days); T = pd.DataFrame(index=days); t1 = stamp(days, '09:30'); c0 = stamp(days, '16:00'); sh = lambda x, k=1: np.r_[np.full(k, np.nan), x[:-k]]   # noqa: E731
    for name, Hh in HH.items():
        p1, b1 = at(Hh, t1); pc, bc = at(Hh, c0); p0, b0 = sh(pc), sh(bc.astype(float)); p5 = sh(pc, 6); night = np.where(b1 == b0, p1 - p0, np.nan); d5 = np.where(sh(bc.astype(float), 6) == b0, p0 - p5, np.nan)
        for tag, x in (('night', night), ('d5', d5)):
            sd = pd.Series(x).shift(1).rolling(ROLL, min_periods=MINP).std().to_numpy(); T[f'{name}_{tag}'] = np.where(sd > 0, x / sd, np.nan)
    return T


def attach(P, MT, va):
    """P = the trade table; MT = macro_table; va = dict root -> va_inputs frame aligned with P's rows of that root."""
    side = P.side.to_numpy(float); G = MT.reindex(pd.DatetimeIndex(P.trade_date)).reset_index(drop=True); F = {c: np.full(len(P), np.nan) for c in FAM["yesterday's value area"] + ['in_va']}
    for root, X in va.items():
        m = (P.root == root).to_numpy()
        for c in F:
            F[c][m] = X[c].to_numpy(float)
    zn, eu = G.zn_night.to_numpy(float), G.eur_night.to_numpy(float); eq = np.sign(P.night.to_numpy(float)) * side   # the market's own night move, turned back from the trade's side
    F.update(zn_nightS=zn * side, eur_nightS=eu * side, zn_abs=np.abs(zn), eur_abs=np.abs(eu), zn_agree=np.sign(zn) * eq, zn_d5S=G.zn_d5.to_numpy(float) * side, eur_d5S=G.eur_d5.to_numpy(float) * side)
    return pd.DataFrame(F)[NEW + ['in_va']]


# ---------------------------------------------------------------- stages
def feat():
    look('build', 0, 'Row 334 build: the 16 batch-4 inputs attached to the NQ / ES / RTY break-trade table; no statistic on outcomes computed or printed', {'stage': 'feat'})
    P = pd.read_parquet(B2.TABLE); N, E = SS.tables(); DD = {'NQ': N, 'ES': E, 'RTY': SS.link(SS.load('RTY'), E)}; VA = {r: va_levels(DD[r], SCALE[r]) for r in ROOTS}; HH = {'zn': hourly('ZN'), 'eur': hourly('6E')}
    MT = macro_table(N['days'], HH); va = {r: va_inputs(DD[r], VA[r], P[P.root == r].reset_index(drop=True)) for r in ROOTS}; X = attach(P, MT, va); P = pd.concat([P, X], axis=1); os.makedirs(OUT, exist_ok=True); P.to_parquet(TABLE); R = P[P.rule]
    print(f'pooled {len(P)} trades, rule-true {len(R)}; sessions with a value area: ' + ', '.join(f"{r} {int(np.isfinite(VA[r]['vah']).sum())} of {len(DD[r]['days'])}" for r in ROOTS), flush=True)
    print('input: share with a reading / mean / sd (rule-true trades)'); [print(f'  {c:11s} {np.isfinite(R[c]).mean():.3f}  {np.nanmean(R[c]):+.3f}  {np.nanstd(R[c]):.3f}') for c in NEW]
    print(f"rule-true trades: break bar closes beyond yesterday's value on the trade's side {int((R.out_vaS > 0).sum())}, inside value {int((R.in_va > 0).sum())}; open inside value {int((R.open_in_va > 0).sum())}, open outside and trade away from value {int((R.open_outS > 0).sum())}, "
          f"open outside and trade back toward value {int((R.open_outS < 0).sum())}; big bond night with the trade {int((R.zn_nightS >= BIG).sum())}, against {int((R.zn_nightS <= -BIG).sum())}; big euro night with {int((R.eur_nightS >= BIG).sum())}, against {int((R.eur_nightS <= -BIG).sum())}", flush=True)
    rng = np.random.default_rng(334_001); worst = 0.0; cols = FAM["yesterday's value area"] + ['in_va']
    for q in ROOTS:
        for k in ('O', 'H', 'L', 'C', 'V'):
            DD[q][k] = np.array(DD[q][k])
    for root in ROOTS:
        Tm = P[P.root == root].reset_index(drop=True); D = DD[root]; pick = rng.choice(len(Tm), 40, replace=False); rows = D['days'].get_indexer(pd.DatetimeIndex(Tm.trade_date.iloc[pick]))
        for a, j in zip(pick, rows):
            sub = Tm.iloc[[a]].reset_index(drop=True); t = int((sub.m.iloc[0] - 1080) % 1440 + 1); sv = {k: D[k][j].copy() for k in ('O', 'H', 'L', 'C', 'V')}
            for k in sv:
                D[k][j, t:] = 9e9
            one = profile_rows(D, [q for q in (j - 1, j - 2) if q >= 0 and D['valid'][q]], SCALE[root]); a3 = np.full((len(D['days']), 3), np.nan)   # yesterday's profile rebuilt from its own bars alone, with today's later bars wrecked
            for i2, v in one.items():
                a3[i2] = v
            sh = lambda x, k=1: np.r_[np.full(k, np.nan), x[:-k]]   # noqa: E731
            g = va_inputs(D, dict(vah=sh(a3[:, 0]), val=sh(a3[:, 1]), poc=sh(a3[:, 2]), mid2=sh((a3[:, 0] + a3[:, 1]) / 2, 2)), sub)[cols].to_numpy(float)[0]; w = sub[cols].to_numpy(float)[0]
            assert (np.isnan(g) == np.isnan(w)).all(), (root, a); worst = max(worst, float(np.nanmax(np.abs(g - w))) if np.isfinite(g).any() else 0.0)
            for k in sv:
                D[k][j] = sv[k]
    print(f'wrecked-bars check, value area (the entry bar and every later bar of the session set to 9e9, yesterday\'s profile rebuilt alone; 120 trades): largest change {worst:.2e} -> {"OK" if worst < 1e-9 else "FAIL"}', flush=True)
    days = pd.DatetimeIndex(N['days']); t1 = stamp(days, '09:30'); w2 = 0.0; base = MT.to_numpy(float)
    for j in rng.choice(np.arange(100, len(days)), 40, replace=False):
        H2 = {}
        for nm, Hh in HH.items():
            later = Hh['a'] > t1[j]; inc = np.diff(np.r_[0.0, Hh['cum']]); inc[later] = 9e9; H2[nm] = dict(a=Hh['a'], cum=np.cumsum(inc), brk=Hh['brk'])
        g = macro_table(days[:j + 1], H2).to_numpy(float)[j]; assert (np.isnan(g) == np.isnan(base[j])).all(); w2 = max(w2, float(np.nanmax(np.abs(g - base[j]))) if np.isfinite(g).any() else 0.0)
    print(f'wrecked-bars check, bonds and euro (every hourly bar known after 09:30 of the date set to 9e9; 40 dates): largest change {w2:.2e} -> {"OK" if w2 < 1e-9 else "FAIL"}', flush=True)
    print('day table: share of sessions with a reading: ' + ', '.join(f'{c} {np.isfinite(MT[c]).mean():.3f}' for c in MT.columns) + f"; link of the bond night with the euro night {MT.zn_night.corr(MT.eur_night):+.2f}", flush=True)
    open(os.path.join(OUT, 'feat.json'), 'w').write(SS.jd(dict(n=int(len(P)), rule_true=int(len(R)), wrecked_va=worst, wrecked_macro=w2)))


def load_rule():
    P = pd.read_parquet(TABLE); R = P[P.rule].reset_index(drop=True); return P, R, R[NEW].to_numpy(float), SB.controls(R), R[OLD].to_numpy(float), R.y.to_numpy(float), pd.to_datetime(R.trade_date.to_numpy()), B2.cells(R)


def run():
    rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: stage run is done (' + rp + ')')
    lk = look('run', 1, "Row 334 the test: among rule-true NQ / ES / RTY break trades, a walk-forward ridge on the 16 batch-4 inputs (yesterday's value area; bond and currency moves known by 09:30; batch 2's controls and split): gap HIGH - LOW above zero, one-sided 0.05; groups, direct readings, weights, placebo described", {'stage': 'run'})
    P, R, Xn, C, Z, y, d, cell = load_rule(); res = dict(look=lk); W = B2.walk(Xn, C, Z, y, d, cell); r = B2.report(R, y, W, cell, 'THE TEST, all 16 inputs'); res['test'] = r
    r['label'] = 'ADDS TO THE RULE' if (r['diff_usd'] > 0 and r['p_one'] <= ALPHA) else ('LEANS' if r['diff_usd'] > 0 else 'NOT SHOWN'); print('VERDICT:', r['label'], flush=True)
    print("   by market (gap, n): " + '; '.join(f'{k} {v[0]:+.1f} ({v[1]})' for k, v in r['by_market'].items()) + f" | inside longs {r['by_side']['long']:+.1f}, inside shorts {r['by_side']['short']:+.1f}", flush=True)
    print('   by year: ' + '; '.join(f'{k} {v:+.0f}' for k, v in r['by_year'].items()), flush=True); res['families'] = {}
    for name, cols in FAM.items():
        j = [NEW.index(c) for c in cols]; a = B2.report(R, y, B2.walk(Xn[:, j], C, Z, y, d, cell), cell, f'   alone: {name} ({len(cols)})'); k = [n for n in range(len(NEW)) if n not in j]; Wk = B2.walk(Xn[:, k], C, Z, y, d, cell)
        a['batch_without_usd'] = SB.plain(y[Wk['oos']], Wk['H'][Wk['oos']]); res['families'][name] = a; print(f"      the batch without it: gap {a['batch_without_usd']:+.1f}", flush=True)
    B = np.array([f['beta'] for f in W['folds']]); last = B[-1]; res['weights'] = {c: dict(last=float(last[n]), same_sign=float((np.sign(B[:, n]) == np.sign(last[n])).mean())) for n, c in enumerate(NEW)}; res['lams'] = [f['lam'] for f in W['folds']]
    print('   weights of the last model (per standard deviation, dollars; share of the blocks with the same sign): ' + ', '.join(f"{c} {2 * SS.ADR_NOW * w['last']:+.1f} ({w['same_sign']:.0%})" for c, w in sorted(res['weights'].items(), key=lambda kv: -abs(kv[1]['last']))), flush=True)
    print('   penalties by block:', res['lams'], flush=True); print('direct readings (every rule-true trade; flagged against the rest):', flush=True); res['direct'] = {}
    for tag, m in (("the break bar closes beyond yesterday's value area on the trade's side", R.out_vaS > 0), ("the break bar closes inside yesterday's value area", R.in_va > 0), ("the open was inside yesterday's value area", R.open_in_va > 0),
                   ('the open was outside value and the trade goes further away from value', R.open_outS > 0), ('the open was outside value and the trade goes back toward value', R.open_outS < 0), ("value moved the trade's way from the day before", R.va_migS > 0),
                   ("bonds moved the trade's way before the open (the 10-year note up for a long)", R.zn_nightS > 0), ('a big bond move (1.5 spreads or more) with the trade', R.zn_nightS >= BIG), ('a big bond move against the trade', R.zn_nightS <= -BIG),
                   ("the euro moved the trade's way before the open", R.eur_nightS > 0), ('a big euro move with the trade', R.eur_nightS >= BIG), ('a big euro move against the trade', R.eur_nightS <= -BIG),
                   ('bonds and the market moved the same way overnight', R.zn_agree > 0), ('a big bond move either way', R.zn_abs >= BIG)):
        res['direct'][tag] = B3.direct(R, y, d, np.asarray(m), tag)
    rng = np.random.default_rng(334_003); pl = []
    for _ in range(20):
        ys = y.copy()
        for k in ROOTS:
            m = np.flatnonzero((R.root == k).to_numpy()); ys[m] = np.roll(y[m], int(rng.integers(250, len(m) - 250)))
        Wp = B2.walk(Xn, C, Z, ys, d, cell); pl.append(SB.plain(ys[Wp['oos']], Wp['H'][Wp['oos']]))
    res['placebo'] = dict(mean=float(np.mean(pl)), sd=float(np.std(pl)), max=float(np.max(pl)), n_at_or_above=int(sum(v >= r['diff_usd'] for v in pl)))
    print(f"   placebo (outcomes shifted within each market, 20 runs): mean gap {np.mean(pl):+.1f}, sd {np.std(pl):.1f}, largest {np.max(pl):+.1f}; at or above the real gap: {res['placebo']['n_at_or_above']} of 20", flush=True)
    pd.DataFrame(dict(root=R.root, trade_date=R.trade_date, ns=R.ns, cell=R.cell, f=W['F'], high=W['H'], oos=W['oos'])).to_parquet(os.path.join(OUT, 'forecast.parquet')); open(rp, 'w').write(SS.jd(res))


def selftest():
    ok = []; n = 8; dd = pd.DatetimeIndex(pd.bdate_range('2024-03-04', periods=n)); H = np.full((n, NS), 100.0); L = np.full((n, NS), 100.0); C = np.full((n, NS), 100.0); Vv = np.zeros((n, NS))
    for i in range(n):   # each session trades 100..110 evenly in cash hours with ten times the volume in 104..106 -> value sits around 105
        px = 100 + (np.arange(NS - S930) % 41) * 0.25; H[i, S930:] = px + 0.25; L[i, S930:] = px; C[i, S930:] = px; Vv[i, S930:] = np.where((px >= 104) & (px <= 106), 1000.0, 100.0)
    D = dict(days=dd, adr=np.full(n, 100.0), valid=np.ones(n, bool), H=H, L=L, C=C, V=Vv, o930=np.full(n, 100.0), pdH=np.full(n, 110.25), pdL=np.full(n, 100.0)); VA = va_levels(D, 1.0)
    ok.append(("value area: yesterday's sits inside 103..107 around a POC of 104..106, and the first session has none", bool(np.isnan(VA['vah'][0]) and 103 <= VA['val'][3] < VA['poc'][3] < VA['vah'][3] <= 107.5 and 104 <= VA['poc'][3] <= 106.25)))
    D['C'][3, S930 + 10] = 109.0; X = va_inputs(D, VA, pd.DataFrame(dict(trade_date=[dd[3], dd[3]], m=[(S930 + 10 + 1080) % 1440] * 2, side=[1.0, -1.0])))
    ok.append(('value area: a close of 109 is beyond value for a long and not for a short; the open at 100 is below value (a long from there goes back toward value)', bool(X.out_vaS[0] == 1 and X.out_vaS[1] == 0 and X.open_in_va[0] == 0 and X.open_outS[0] == -1 and X.open_outS[1] == 1 and X.p_vaS[0] > 0 > X.p_vaS[1])))
    VR = va_levels(dict(D, H=H * 0.4, L=L * 0.4), 2.5); ok.append(("value area: a market ticking in 0.10 gets the same levels once its prices are put on the 0.25 grid", bool(abs(VR['vah'][3] - VA['vah'][3] * 0.4) < 1e-9 and abs(VR['poc'][3] - VA['poc'][3] * 0.4) < 1e-9)))
    days = pd.DatetimeIndex(pd.bdate_range('2024-01-02', periods=70)); a = []; cum = []
    for k, dte in enumerate(days):   # one hourly bar known at 09:00 ET and one at 16:00 ET each day; the index gains k at night and loses 1 by day; a later bar the same day must not be read
        a += [stamp([dte], '09:00')[0], stamp([dte], '16:00')[0]]; cum += [100.0 + k * 0.5 + (k % 3), 100.0 + k * 0.5]
    Hh = dict(a=np.array(a), cum=np.array(cum), brk=np.zeros(len(a), int)); T = macro_table(days, dict(zn=Hh, eur=Hh)); raw = np.array([(k % 3) + 0.5 for k in range(70)]); sd = pd.Series(raw).iloc[40:60].std()
    j = 60; want = raw[j] / pd.Series(np.r_[np.nan, raw[1:]]).shift(1).rolling(ROLL, min_periods=MINP).std().iloc[j]
    ok.append(('bond move: the 16:00-to-09:30 move is read from bars known by 09:30 and scaled by the spread of the prior sessions', bool(abs(T.zn_night.iloc[j] - want) < 1e-9 and np.isnan(T.zn_night.iloc[5]) and sd > 0)))
    stale = dict(a=np.array([stamp([days[10]], '03:00')[0]]), cum=np.array([1.0]), brk=np.zeros(1, int)); ok.append(('bond move: a bar more than two hours old at 09:30 gives no reading', bool(np.isnan(at(stale, stamp([days[10]], '09:30'))[0][0]))))
    P = pd.DataFrame(dict(root=['NQ', 'NQ'], trade_date=[days[j], days[j]], side=[1.0, -1.0], night=[0.2, 0.2])); va = {'NQ': pd.DataFrame({c: [0.0, 0.0] for c in FAM["yesterday's value area"] + ['in_va']})}; Xa = attach(P, T, va)
    ok.append(('turned to the side: a bond rally is with a long and against a short; bonds and the market agreeing is the same for both', bool(Xa.zn_nightS[0] > 0 > Xa.zn_nightS[1] and Xa.zn_abs[0] == Xa.zn_abs[1] > 0 and Xa.zn_agree[0] == 1 and Xa.zn_agree[1] == -1)))
    for name, v in ok:
        print(('PASS ' if v else 'FAIL ') + name)
    print(f'selftest {sum(bool(v) for _, v in ok)} of {len(ok)}'); sys.exit(0 if all(v for _, v in ok) else 1)


if __name__ == '__main__':
    {'feat': feat, 'run': run, 'selftest': selftest}[sys.argv[1]]()
