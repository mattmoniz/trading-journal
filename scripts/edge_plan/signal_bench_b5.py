"""Row 335: the signal bench, batch 5 (prereg docs/SIGNAL_BENCH_B5_PREREG_20261206.md; family signal_bench_b5_20261206).
Among the NQ / ES break trades the plain rule takes, do 12 inputs read from the TICKS INSIDE THE BREAK BAR (who was pushing in its last seconds, large prints, what happened
at the range edge itself) sort the better trades from the worse ones?  NQ + ES (RTY has no tick store), 2016-09-09..2025-05-16. Every input uses only prints before the break
bar's end, which is before the entry. Batch 2's method unchanged (side, market and the picker's 31 inputs out first; HIGH / LOW split inside market-and-side cells).
No tick or bar after 2025-05-16, none of 2010-2016.   Stages: selftest | feat (builds the inputs; no statistic on outcomes) | run (refuses a second run)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/signal_bench_b5.py <stage>"""
import os
import sys

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import signal_bench as SB  # noqa: E402
import signal_bench_b2 as B2  # noqa: E402
import signal_bench_b3 as B3  # noqa: E402
import signal_bench_b4 as B4  # noqa: E402
import stacked_score as SS  # noqa: E402

FAMILY = CLAIM = 'signal_bench_b5_20261206'; PREREG = 'docs/SIGNAL_BENCH_B5_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/signal_bench_b5.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'signal_bench_b5'); TABLE = os.path.join(OUT, 'pooled.parquet'); OLD, ALPHA = SB.OLD, 0.05; ROOTS = ('NQ', 'ES')
TICKS = os.path.join(V.ROOT, 'scratch', 'stat_model', 'ticks'); LAST = pd.Timestamp('2025-05-16'); TICK, US, ET = 0.25, 1_000_000, 'America/New_York'
FAM = {'the last seconds of the break bar': ['tk_end10S', 'tk_end10_share', 'tk_burst', 'tk_burstS'], 'large prints': ['tk_bigS', 'tk_big_share', 'tk_trade_size'],
       'at the range edge': ['tk_break_early', 'tk_held', 'tk_postS', 'tk_pre10S', 'tk_absorb']}
NEW = [c for v in FAM.values() for c in v]
assert len(NEW) == 12 and not set(NEW) & (set(OLD) | set(SB.NEW) | set(B2.NEW) | set(B3.NEW) | set(B4.NEW))


def look(name, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ + ES 1-min bars and ticks (explore history; nothing after 2025-05-16, none of 2010-2016)', kind='EXPLORE',
                                                tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def one(ts, p, q, a, t0, s, E, bh, bl):
    """The 12 inputs of one trade, then a flag: the bar's ticks match the bar's own high and low (same contract). ts sorted (microseconds); t0 = the break bar's start;
    s = the trade's side; E = the range edge broken. Only prints with ts < t0 + 60 s are read."""
    r = np.full(len(NEW) + 1, np.nan); lo, hi = np.searchsorted(ts, [t0, t0 + 60 * US])
    if hi - lo < 5:
        return r
    P, Q, A, T = p[lo:hi], q[lo:hi].astype(float), a[lo:hi].astype(float), ts[lo:hi]; Vb = Q.sum(); ok = abs(P.max() - bh) <= 2 * TICK and abs(P.min() - bl) <= 2 * TICK; r[-1] = float(ok)
    if not ok or Vb <= 0:
        return r
    imb = lambda m: float((A[m] * Q[m]).sum() / Q[m].sum()) if Q[m].sum() > 0 else 0.0   # noqa: E731
    F = {}; e = T >= t0 + 50 * US; F['tk_end10S'] = s * imb(e); F['tk_end10_share'] = Q[e].sum() / Vb - 1 / 6
    sec = ((T - t0) // US).astype(int); vs = np.bincount(sec, weights=Q, minlength=60); k = int(np.argmax(vs)); F['tk_burst'] = vs[k] / Vb; F['tk_burstS'] = s * float(np.sign((A[sec == k] * Q[sec == k]).sum()))
    k5 = int(np.searchsorted(ts, t0 - 300 * US)); allq = q[k5:hi].astype(float); big = Q >= max(float(np.quantile(allq, 0.95)), 2.0); F['tk_big_share'] = Q[big].sum() / Vb; F['tk_bigS'] = s * imb(big)
    F['tk_trade_size'] = float(np.clip(np.log(Q.mean() / q[k5:lo].astype(float).mean()), -3, 3)) if lo - k5 >= 20 else np.nan
    bey = s * (P - E) > 0
    if bey.any():
        k0 = int(np.argmax(bey)); aft = np.arange(len(P)) >= k0; F['tk_break_early'] = (t0 + 60 * US - T[k0]) / (60 * US); F['tk_held'] = Q[aft & bey].sum() / Q[aft].sum(); F['tk_postS'] = s * imb(aft)
        j0, j1 = np.searchsorted(ts, [T[k0] - 10 * US, T[k0]]); j1 = min(int(j1), lo + k0); qq, aa = q[j0:j1].astype(float), a[j0:j1].astype(float); F['tk_pre10S'] = s * float((aa * qq).sum() / qq.sum()) if qq.sum() > 0 else 0.0
        ext = float((s * (P[bey] - E)).max() / TICK); rng = float((P.max() - P.min()) / TICK); F['tk_absorb'] = float(np.clip(np.log((Q[bey].sum() / (ext + 1)) / (Vb / (rng + 1))), -3, 3))
    for n, c in enumerate(NEW):
        r[n] = F.get(c, np.nan)
    return r


def day_ticks(root, dte):
    assert pd.Timestamp(dte) <= LAST, dte; f = os.path.join(TICKS, root, f'{pd.Timestamp(dte).date()}.parquet')
    if not os.path.exists(f):
        return None
    t = pq.read_table(f, columns=['ts_us', 'price', 'size', 'side']); ts = t.column('ts_us').to_numpy(); o = np.argsort(ts, kind='stable') if (np.diff(ts) < 0).any() else slice(None)
    return ts[o], t.column('price').to_numpy()[o], t.column('size').to_numpy()[o], t.column('side').to_numpy()[o]


def frame(D, Tr):
    """Per trade: the break bar's start in UTC microseconds, the edge broken, the bar's own high and low."""
    i = D['days'].get_indexer(pd.DatetimeIndex(Tr.trade_date)); assert (i >= 0).all(); b = (Tr.m.to_numpy(int) - 1080) % 1440; s = Tr.side.to_numpy(float); ib = Tr.is_ib.to_numpy(float) > 0.5
    E = np.where(ib, np.where(s > 0, D['ibH'][i], D['ibL'][i]), np.where(s > 0, D['onH'][i], D['onL'][i]))
    t0 = (pd.DatetimeIndex(Tr.trade_date) + pd.to_timedelta(Tr.m.to_numpy(int), unit='m')).tz_localize(ET).tz_convert('UTC').tz_localize(None).as_unit('us').asi8
    return t0, s, E, D['H'][i, b], D['L'][i, b]


def tick_inputs(root, D, Tr, wreck=None):
    """All trades of one market. wreck = row positions whose later prints (at or after the break bar's end) are spoiled before the reading (the build check)."""
    t0, s, E, bh, bl = frame(D, Tr); out = np.full((len(Tr), len(NEW) + 1), np.nan); wreck = set() if wreck is None else {int(x) for x in wreck}
    for dte, idx in Tr.groupby('trade_date').indices.items():
        if wreck and not wreck & set(idx):
            continue
        tk = day_ticks(root, dte)
        if tk is None:
            continue
        ts, p, q, a = tk
        for r in idx:
            if wreck:
                if r not in wreck:
                    continue
                h = np.searchsorted(ts, t0[r] + 60 * US); p2, q2, a2 = p.copy(), q.copy(), a.copy(); p2[h:] = 9e9; q2[h:] = 10 ** 6; a2[h:] = -int(s[r]); out[r] = one(ts, p2, q2, a2, t0[r], s[r], E[r], bh[r], bl[r])
            else:
                out[r] = one(ts, p, q, a, t0[r], s[r], E[r], bh[r], bl[r])
    return pd.DataFrame(out, columns=NEW + ['tk_match'])


# ---------------------------------------------------------------- stages
def feat():
    look('build', 0, 'Row 335 build: the 12 batch-5 tick inputs attached to the NQ / ES break-trade table; no statistic on outcomes computed or printed', {'stage': 'feat'})
    P = pd.read_parquet(B2.TABLE); P = P[P.root.isin(ROOTS)].reset_index(drop=True); N, E = SS.tables(); DD = {'NQ': N, 'ES': E}; X = pd.DataFrame(np.nan, index=P.index, columns=NEW + ['tk_match']); rng = np.random.default_rng(335_001); worst = 0.0
    for root in ROOTS:
        m = np.flatnonzero((P.root == root).to_numpy()); Tr = P.iloc[m].reset_index(drop=True); G = tick_inputs(root, DD[root], Tr); X.iloc[m] = G.to_numpy(); t0, s, Eg, bh, bl = frame(DD[root], Tr)
        print(f"{root}: {len(Tr)} trades; the bar's own high / low is beyond the edge on {np.mean(np.where(s > 0, bh > Eg, bl < Eg)):.3f}; a tick file and five prints in the bar {np.isfinite(G.tk_match).mean():.3f}; ticks match the bar's high and low {np.nanmean(G.tk_match):.3f} of those", flush=True)
        pick = rng.choice(np.flatnonzero(G.tk_match.to_numpy() == 1), 60, replace=False); W = tick_inputs(root, DD[root], Tr, wreck=pick); g, w = W.to_numpy()[pick], G.to_numpy()[pick]; assert (np.isnan(g) == np.isnan(w)).all(); worst = max(worst, float(np.nanmax(np.abs(g - w))))
    P = pd.concat([P, X], axis=1); os.makedirs(OUT, exist_ok=True); P.to_parquet(TABLE); R = P[P.rule]
    print(f'pooled {len(P)} NQ / ES trades, rule-true {len(R)}; with tick inputs {int((R.tk_match == 1).sum())}', flush=True)
    print('input: share with a reading / mean / sd (rule-true trades)'); [print(f'  {c:15s} {np.isfinite(R[c]).mean():.3f}  {np.nanmean(R[c]):+.3f}  {np.nanstd(R[c]):.3f}') for c in NEW]
    print(f"rule-true trades: last 10 seconds with the trade {int((R.tk_end10S > 0).sum())}, against {int((R.tk_end10S < 0).sum())}; a late break (first print beyond the edge in the last 15 seconds) {int((R.tk_break_early < 0.25).sum())}; an early break that held {int(((R.tk_break_early >= 0.75) & (R.tk_held >= 0.8)).sum())}; "
          f"flow after the break print against the trade {int((R.tk_postS < 0).sum())}; large prints with the trade {int((R.tk_bigS > 0).sum())}, against {int((R.tk_bigS < 0).sum())}; a burst second with a third of the bar {int((R.tk_burst >= 1 / 3).sum())}", flush=True)
    print(f'wrecked-ticks check (every print at or after the break bar\'s end spoiled, 120 trades): largest change {worst:.2e} -> {"OK" if worst < 1e-12 else "FAIL"}', flush=True)
    open(os.path.join(OUT, 'feat.json'), 'w').write(SS.jd(dict(n=int(len(P)), rule_true=int(len(R)), wrecked=worst)))


def load_rule():
    P = pd.read_parquet(TABLE); R = P[P.rule].reset_index(drop=True); return P, R, R[NEW].to_numpy(float), SB.controls(R), R[OLD].to_numpy(float), R.y.to_numpy(float), pd.to_datetime(R.trade_date.to_numpy()), B2.cells(R)


def run():
    rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: stage run is done (' + rp + ')')
    lk = look('run', 1, "Row 335 the test: among rule-true NQ / ES break trades, a walk-forward ridge on the 12 batch-5 tick inputs (the last seconds of the break bar, large prints, at the range edge; batch 2's controls and split): gap HIGH - LOW above zero, one-sided 0.05; groups, direct readings, weights, placebo described", {'stage': 'run'})
    P, R, Xn, C, Z, y, d, cell = load_rule(); res = dict(look=lk); W = B2.walk(Xn, C, Z, y, d, cell); r = B2.report(R, y, W, cell, 'THE TEST, all 12 inputs'); res['test'] = r
    r['label'] = 'ADDS TO THE RULE' if (r['diff_usd'] > 0 and r['p_one'] <= ALPHA) else ('LEANS' if r['diff_usd'] > 0 else 'NOT SHOWN'); print('VERDICT:', r['label'], flush=True)
    print("   by market (gap, n): " + '; '.join(f'{k} {v[0]:+.1f} ({v[1]})' for k, v in r['by_market'].items()) + f" | inside longs {r['by_side']['long']:+.1f}, inside shorts {r['by_side']['short']:+.1f}", flush=True)
    print('   by year: ' + '; '.join(f'{k} {v:+.0f}' for k, v in r['by_year'].items()), flush=True); res['families'] = {}
    for name, cols in FAM.items():
        j = [NEW.index(c) for c in cols]; a = B2.report(R, y, B2.walk(Xn[:, j], C, Z, y, d, cell), cell, f'   alone: {name} ({len(cols)})'); k = [n for n in range(len(NEW)) if n not in j]; Wk = B2.walk(Xn[:, k], C, Z, y, d, cell)
        a['batch_without_usd'] = SB.plain(y[Wk['oos']], Wk['H'][Wk['oos']]); res['families'][name] = a; print(f"      the batch without it: gap {a['batch_without_usd']:+.1f}", flush=True)
    B = np.array([f['beta'] for f in W['folds']]); last = B[-1]; res['weights'] = {c: dict(last=float(last[n]), same_sign=float((np.sign(B[:, n]) == np.sign(last[n])).mean())) for n, c in enumerate(NEW)}; res['lams'] = [f['lam'] for f in W['folds']]
    print('   weights of the last model (per standard deviation, dollars; share of the blocks with the same sign): ' + ', '.join(f"{c} {2 * SS.ADR_NOW * w['last']:+.1f} ({w['same_sign']:.0%})" for c, w in sorted(res['weights'].items(), key=lambda kv: -abs(kv[1]['last']))), flush=True)
    print('   penalties by block:', res['lams'], flush=True); print('direct readings (every rule-true NQ / ES trade; flagged against the rest):', flush=True); res['direct'] = {}
    for tag, m in (('the last 10 seconds of the break bar were with the trade (bought for a long)', R.tk_end10S > 0), ('a late break: the first print beyond the edge came in the last 15 seconds', R.tk_break_early < 0.25),
                   ('an early break that held: beyond the edge in the first 15 seconds and 80% of the later volume beyond it', (R.tk_break_early >= 0.75) & (R.tk_held >= 0.8)), ('after the first print beyond the edge, the flow went against the trade', R.tk_postS < 0),
                   ('large prints were with the trade', R.tk_bigS > 0), ('large prints were against the trade', R.tk_bigS < 0), ("one second held a third of the bar's volume or more", R.tk_burst >= 1 / 3),
                   ('that burst second was with the trade', (R.tk_burst >= 1 / 3) & (R.tk_burstS > 0)), ('that burst second was against the trade', (R.tk_burst >= 1 / 3) & (R.tk_burstS < 0))):
        res['direct'][tag] = B3.direct(R, y, d, np.asarray(m), tag)
    rng = np.random.default_rng(335_003); pl = []
    for _ in range(20):
        ys = y.copy()
        for k in ROOTS:
            m = np.flatnonzero((R.root == k).to_numpy()); ys[m] = np.roll(y[m], int(rng.integers(250, len(m) - 250)))
        Wp = B2.walk(Xn, C, Z, ys, d, cell); pl.append(SB.plain(ys[Wp['oos']], Wp['H'][Wp['oos']]))
    res['placebo'] = dict(mean=float(np.mean(pl)), sd=float(np.std(pl)), max=float(np.max(pl)), n_at_or_above=int(sum(v >= r['diff_usd'] for v in pl)))
    print(f"   placebo (outcomes shifted within each market, 20 runs): mean gap {np.mean(pl):+.1f}, sd {np.std(pl):.1f}, largest {np.max(pl):+.1f}; at or above the real gap: {res['placebo']['n_at_or_above']} of 20", flush=True)
    pd.DataFrame(dict(root=R.root, trade_date=R.trade_date, ns=R.ns, cell=R.cell, f=W['F'], high=W['H'], oos=W['oos'])).to_parquet(os.path.join(OUT, 'forecast.parquet')); open(rp, 'w').write(SS.jd(res))


def selftest():
    ok = []; t0 = 1_700_000_000 * US; n = 60   # a long through an edge of 100: one print a second; five minutes of single lots before; price 99.75 for 30 s, then 100.25 from second 30; 40-lots through seconds 30-49, two-lots elsewhere; sellers hit the last 10 s
    pre_t = t0 - 300 * US + np.arange(300) * US; ts = np.r_[pre_t, t0 + np.arange(n) * US, t0 + 60 * US + np.arange(5) * US]; p = np.r_[np.full(300, 99.75), np.where(np.arange(n) < 30, 99.75, 100.25), np.full(5, 500.0)]
    q = np.r_[np.ones(300), np.where((np.arange(n) >= 30) & (np.arange(n) < 50), 40, 2), np.full(5, 9999)].astype(np.int32); a = np.r_[np.ones(300), np.where(np.arange(n) >= 50, -1, 1), np.full(5, -1)].astype(np.int8)
    r = dict(zip(NEW + ['m'], one(ts, p, q, a, t0, 1.0, 100.0, 100.25, 99.75))); Vb = 20 * 40 + 40 * 2
    ok.append(('the last seconds: sellers in the last 10 seconds read -1 for a long, and those seconds hold 20 of 880 lots', bool(r['m'] == 1 and r['tk_end10S'] == -1 and abs(r['tk_end10_share'] - (20 / Vb - 1 / 6)) < 1e-12)))
    ok.append(('the burst: the first 40-lot second is the biggest, 40 of 880, bought', bool(abs(r['tk_burst'] - 40 / Vb) < 1e-12 and r['tk_burstS'] == 1)))
    ok.append(('large prints: the twenty 40-lot prints are the large ones (800 of 880 lots), all bought; prints in the bar average 14.7 lots against 1 before', bool(abs(r['tk_big_share'] - 800 / Vb) < 1e-12 and r['tk_bigS'] == 1 and abs(r['tk_trade_size'] - np.log(Vb / 60)) < 1e-12)))
    post = (800 - 10 * 2) / (800 + 10 * 2); ok.append(('at the edge: the break came with half the bar left, everything after it traded beyond the edge, the 10 seconds before it were bought', bool(abs(r['tk_break_early'] - 0.5) < 1e-12 and r['tk_held'] == 1 and abs(r['tk_postS'] - post) < 1e-12 and r['tk_pre10S'] == 1)))
    r2 = dict(zip(NEW + ['m'], one(ts, p, q, a, t0, -1.0, 99.5, 100.25, 99.75))); ok.append(('a short whose edge was never crossed gets no edge readings but keeps the others, turned to its side', bool(np.isnan(r2['tk_break_early']) and np.isnan(r2['tk_held']) and r2['tk_end10S'] == 1 and r2['tk_burstS'] == -1)))
    r3 = one(ts, p, q, a, t0, 1.0, 100.0, 101.0, 99.75); ok.append(("ticks that do not reach the bar's own high (another contract) give no reading at all", bool(r3[-1] == 0 and np.isnan(r3[:-1]).all())))
    p4, q4 = p.copy(), q.copy(); p4[-5:] = 9e9; q4[-5:] = 1; ok.append(("prints after the bar's end change nothing", bool(np.array_equal(one(ts, p4, q4, a, t0, 1.0, 100.0, 100.25, 99.75), one(ts, p, q, a, t0, 1.0, 100.0, 100.25, 99.75), equal_nan=True))))
    for name, v in ok:
        print(('PASS ' if v else 'FAIL ') + name)
    print(f'selftest {sum(bool(v) for _, v in ok)} of {len(ok)}'); sys.exit(0 if all(v for _, v in ok) else 1)


if __name__ == '__main__':
    {'feat': feat, 'run': run, 'selftest': selftest}[sys.argv[1]]()
