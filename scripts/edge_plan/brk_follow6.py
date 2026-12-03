"""Final batch on 'does a high-Brk break carry on?' (user 2026-12-03: Gemini's further ideas; 'Go and then have deep seek check how you ran
it'). Prereg docs/BRK_FOLLOW6_PREREG_20261203.md, family brk_follow6_20261203, register row 271. Decision rule agreed before the run: if all six
are null, 'high-Brk follow-through' is RETIRED (rows 269, 270 and this = three nulls).
Bench = row 269's frozen trade list (scratch/edge_plan/brk_run_trades_{NQ,ES}.parquet, look 823): stop entry at the broken edge after a Brk >= 95%
reading, ~60-min hold, net; c = net points in the break direction / ADR20. H, L, adr20 per trade from brk_swing.points (row 268/269 code).
Six tests (Holm m = 6 on NQ, one-sided):
  T1 POC skew      x1 = s * ((POC - L) / (H - L) - 0.5), POC of the part so far (house compute_profile, hr-021/022), bars closed by the reading.
  T2 failed fade   if a 1-min bar closes back inside the old range within 15 min of the fill, trade the OTHER way from the next bar's open, ~60 min,
                   1 tick slip per side + commission; f = net points / ADR20; test mean f > 0 (not thirds).
  T3 entropy drop  x3 = -(H30 - Hbase): Shannon entropy of trade-size bins (log2, 7 bins) over the 30 min before the reading vs the 120 min before
                   that (ticks, count share); bigger = more 'structured' flow now.
  T4 same-side runs x4 = P(break-side trade | break-side trade) - P(break-side trade) over the 30 min of ticks before the reading.
  T5 persistence   x5 = DFA exponent (Hurst) of 1-min log returns over the 120 bars before the reading (1-min, not 500V: 100 NQ 500V bars reach
                   back 10-25 h overnight).
  T6 post-break hold x6 = share of the volume traded in [first tick past the edge, fill bar start + 5 min) that traded PAST the edge;
                   outcome c6 = a NEW entry in the break direction at the open of the bar starting fill bar + 5 min, ~60 min, net (the reading
                   uses only the first 5 minutes, the outcome starts after them).
  Filter tests (T1, T3-T6): causal thirds WITHIN each part (RTH / Globex; cutoffs from the last 500 earlier trades of the same part, >= 300), diff = mean outcome
  of the top third - bottom third, pooled over parts; stationary bootstrap over scored trades in time order.
PASS per test: Holm p <= 0.05 AND NQ top-third mean (T2: mean f) >= 0.010 ADR20 AND ES diff (T2: mean f) > 0.
Reported only: absorption share in the T6 window; NQ depth-era side check (support-side stack/pull, scratch/pull_stack, fill minute + next) vs c6.
Usage: --counts | --selftest | --run --user-go '<words>'"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model', 'next_tests'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import brk_swing as SW  # noqa: E402
import validate as V  # noqa: E402
from audit_value_area import compute_profile  # noqa: E402

FAMILY = 'brk_follow6_20261203'
PREREG = 'docs/BRK_FOLLOW6_PREREG_20261203.md'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_follow6.json')
TRADES = os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_run_trades_{}.parquet')
FEAT = os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_follow6_readings_{}.parquet')
SM = os.path.join(ROOT, 'scratch', 'stat_model')
TICK = 0.25
COMM = {'NQ': 1.0, 'ES': 0.4}
FLOOR = 0.010
MIN_PRIOR = 300
SEED = 271_001
ET = 'America/New_York'
MIN_US = 60_000_000
TESTS = ('T1', 'T2', 'T3', 'T4', 'T5', 'T6')


def load_bars(root):
    s = pd.read_parquet(os.path.join(SM, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume'])
    s = s[s.index >= pd.Timestamp('2020-10-01', tz='UTC')].sort_index()
    return s


class Ticks:
    """Per-ET-calendar-date tick files (scratch/stat_model/ticks/<ROOT>/<date>.parquet: ts_us, price, size, side). Small LRU by date."""
    def __init__(self, root):
        self.dir = os.path.join(SM, 'ticks', root); self.cache = {}

    def day(self, d):
        if d not in self.cache:
            p = os.path.join(self.dir, f'{d}.parquet')
            self.cache[d] = pd.read_parquet(p, columns=['ts_us', 'price', 'size', 'side']) if os.path.exists(p) else None
            if len(self.cache) > 6:
                self.cache.pop(next(iter(self.cache)))
        return self.cache[d]

    def window(self, t0_us, t1_us):
        """All ticks with t0 <= ts < t1 (may span ET dates)."""
        d0 = pd.Timestamp(t0_us, unit='us', tz='UTC').tz_convert(ET).date()
        d1 = pd.Timestamp(t1_us - 1, unit='us', tz='UTC').tz_convert(ET).date()
        parts = []
        for d in pd.date_range(d0, d1, freq='D'):
            t = self.day(d.date().isoformat())
            if t is None:
                continue
            ts = t.ts_us.to_numpy()
            a, b = np.searchsorted(ts, t0_us, 'left'), np.searchsorted(ts, t1_us, 'left')
            if b > a:
                parts.append(t.iloc[a:b])
        return pd.concat(parts) if parts else None


def entropy(sizes):
    b = np.minimum(np.floor(np.log2(np.maximum(sizes, 1))).astype(int), 6)
    p = np.bincount(b, minlength=7) / len(b)
    p = p[p > 0]
    return float(-(p * np.log(p)).sum())


def same_side_excess(side, s):
    x = side[side != 0]
    if len(x) < 100:
        return np.nan
    on = x == s
    prev, nxt = on[:-1], on[1:]
    if prev.sum() < 20:
        return np.nan
    return float(nxt[prev].mean() - on.mean())


def dfa(x, scales=(4, 5, 6, 8, 10, 12, 15, 20, 24, 30)):
    y = np.cumsum(x - x.mean()); F = []
    for n in scales:
        k = len(y) // n
        if k < 2:
            return np.nan
        seg = y[:k * n].reshape(k, n); t = np.arange(n)
        A = np.vstack([t, np.ones(n)]).T
        coef, *_ = np.linalg.lstsq(A, seg.T, rcond=None)
        res = seg - (A @ coef).T
        F.append(np.sqrt((res ** 2).mean()))
    F = np.array(F)
    if (F <= 0).any():
        return np.nan
    return float(np.polyfit(np.log(scales), np.log(F), 1)[0])


def part_of(idx):
    et = idx.tz_convert(ET)
    m = np.asarray(et.hour * 60 + et.minute)
    return np.where((m >= 570) & (m < 960), 'RTH', np.where((m >= 1080) | (m < 570), 'GLOBEX', ''))


def hold_trade(ts, O, C, k_entry, q, root, adr):
    """Enter side q at the open of bar k_entry (+1 tick adverse), exit at the close of the bar 59 min later (capped at the part's last bar),
    -1 tick adverse, minus commission. Net points / adr. None if k_entry is past the part."""
    if k_entry >= len(ts):
        return np.nan
    entry = O[k_entry] + q * TICK
    ke = min(np.searchsorted(ts, ts[k_entry] + 59 * 60_000, 'right') - 1, len(ts) - 1)
    return (q * ((C[ke] - q * TICK) - entry) - COMM[root]) / adr


def readings(root, T, pm, bars, ticks, outcomes=False):
    """Per trade: x1..x6, the fade outcome f, the T6 outcome c6, absorption. Every reading uses only bars that closed by the Brk reading
    (start <= dec - 1 min) or, for T6, ticks before fill bar start + 5 min; outcomes start after the reading they are paired with."""
    b = bars.assign(part=part_of(bars.index))
    td_col = pd.read_parquet(os.path.join(SM, f'stitched_1m_{root}.parquet'), columns=['trade_date'])
    b = b.join(td_col, how='left')
    grp = {k: v for k, v in b[b.part != ''].groupby(['trade_date', 'contract', 'part'], sort=False)}
    allts = b.index.as_unit('ms').asi8; allc = b.close.to_numpy(float); allcon = b.contract.to_numpy()
    rows = []
    for t in T.itertuples():
        r = pm.iloc[int(t.i)]
        assert abs(r.adr20 - t.adr20) < 1e-9 and r.part == t.part, 'trade list no longer matches brk_swing.points (stop)'
        H, L, s, adr = float(r.H), float(r.L), int(t.side), float(t.adr20)
        g = grp[(r.trade_date, r.contract, r.part)]
        ts = g.index.as_unit('ms').asi8
        O, Hh, Ll, C = (g[c].to_numpy(float) for c in ('open', 'high', 'low', 'close'))
        dec = pd.Timestamp(t.dec).value // 1_000_000
        e = np.searchsorted(ts, dec - 60_000, 'right')                           # part bars closed by the reading
        out = dict(i=int(t.i))
        # T1 POC skew
        prof = compute_profile(Hh[:e], Ll[:e], g.volume.to_numpy(float)[:e]) if e >= 3 else None
        out['x1'] = s * ((prof[0] - L) / (H - L) - 0.5) if prof and H > L else np.nan
        # fill bar
        kb = np.searchsorted(ts, dec + int(round(t.wait_min * 60_000)), 'left')
        assert kb < len(ts) and ts[kb] == dec + int(round(t.wait_min * 60_000)), 'fill bar not found'
        assert (Hh[kb] > H) if s == 1 else (Ll[kb] < L), 'fill bar does not break the edge'
        # T2 failed-break fade: first bar from kb with ts < ts[kb] + 15 min that CLOSES back inside; enter the other way next bar
        f = np.nan; j15 = np.searchsorted(ts, ts[kb] + 15 * 60_000, 'left')
        for j in (range(kb, min(j15, len(ts))) if outcomes else ()):
            if (C[j] < H) if s == 1 else (C[j] > L):
                f = hold_trade(ts, O, C, j + 1, -s, root, adr); break
        if outcomes:
            out['failed'] = bool(np.isfinite(f)); out['f'] = f
        # T5 DFA over the 120 one-minute bars closed by the reading (same contract, >= 100)
        a2 = np.searchsorted(allts, dec - 60_000, 'right'); a1 = np.searchsorted(allts, dec - 121 * 60_000, 'left')
        cl = allc[a1:a2]
        out['x5'] = dfa(np.diff(np.log(cl))) if a2 - a1 >= 100 and (allcon[a1:a2] == allcon[a2 - 1]).all() else np.nan
        # ticks: T3 / T4 windows before the reading, T6 after the fill
        dec_us = dec * 1000
        w = ticks.window(dec_us - 150 * MIN_US, dec_us)
        x3 = x4 = np.nan
        if w is not None:
            tsw = w.ts_us.to_numpy(); cut = np.searchsorted(tsw, dec_us - 30 * MIN_US, 'left')
            sz, sd = w['size'].to_numpy(), w.side.to_numpy()
            if len(tsw) - cut >= 100 and cut >= 100:
                x3 = -(entropy(sz[cut:]) - entropy(sz[:cut]))
            x4 = same_side_excess(sd[cut:], s)
        out['x3'], out['x4'] = x3, x4
        k5 = np.searchsorted(ts, ts[kb] + 5 * 60_000, 'left')
        if outcomes:
            out['c6'] = hold_trade(ts, O, C, k5, s, root, adr) if k5 < len(ts) and ts[k5] == ts[kb] + 5 * 60_000 else np.nan
        w6 = ticks.window(ts[kb] * 1000, (ts[kb] + 5 * 60_000) * 1000)
        x6 = ab = np.nan
        if w6 is not None:
            p6, t6, v6, sd6 = w6.price.to_numpy(float), w6.ts_us.to_numpy(), w6['size'].to_numpy(float), w6.side.to_numpy()
            past = (p6 > H) if s == 1 else (p6 < L)
            if past.any():
                i0 = int(np.argmax(past)); seg = slice(i0, None)
                x6 = float(v6[seg][past[seg]].sum() / max(v6[seg].sum(), 1))      # share of volume from the first tick past the edge that traded past it
                ab = float(v6[seg][past[seg] & (sd6[seg] == -s)].sum() / max(v6[seg].sum(), 1))
        out['x6'], out['absorb'] = x6, ab
        out['fill_min_us'] = ts[kb] * 1000
        rows.append(out)
    return pd.DataFrame(rows)


ROLL = 500


def causal_terciles(x, part):
    """-1 / 0 / +1 by cutoffs from the last ROLL (>= MIN_PRIOR) EARLIER finite readings of the SAME part; nan = unscored. Input in time order.
    Rolling, not expanding: readings drift over the years (trade sizes / record bundling), and expanding cutoffs would pile later years into one
    third (outcome-blind counts: x4 top 2,164 vs bottom 1,263)."""
    g = np.full(len(x), np.nan); seen = {}
    for j, (v, p) in enumerate(zip(x, part)):
        if np.isfinite(v):
            sl = seen.setdefault(p, [])
            if len(sl) >= MIN_PRIOR:
                q1, q2 = np.quantile(sl[-ROLL:], [1 / 3, 2 / 3])
                g[j] = -1 if v <= q1 else (1 if v > q2 else 0)
            sl.append(v)
    return g


def diff_test(y, g, seed):
    ok = np.isfinite(g) & (g != 0) & np.isfinite(y)
    y, top = y[ok], g[ok] > 0
    if top.sum() < 30 or (~top).sum() < 30:
        return dict(n=int(ok.sum()))
    pi = top.mean()
    x = y * (top / pi - (~top) / (1 - pi))
    return dict(n=int(len(y)), n_top=int(top.sum()), mean_top=float(y[top].mean()), mean_bottom=float(y[~top].mean()),
                diff=float(y[top].mean() - y[~top].mean()), p_one=V.stationary_boot_p(x, reps=5000, seed=seed))


def mean_test(y, seed):
    y = y[np.isfinite(y)]
    if len(y) < 30:
        return dict(n=int(len(y)))
    return dict(n=int(len(y)), mean=float(y.mean()), p_one=V.stationary_boot_p(y, reps=5000, seed=seed), ci90=V.block_ci(y, reps=5000, seed=seed + 1))


def depth_side(T, R):
    """Reported only (NQ, depth era): support-side stack (+) / pull (-) inside 5 levels in the fill minute and the next (scratch/pull_stack,
    row 255's rebuild of Sierra's definition). s = +1 -> bids, -1 -> asks. Known by fill bar start + 2 min, before the c6 entry (+5 min)."""
    vals = np.full(len(T), np.nan)
    cache = {}
    for j, (fm, s) in enumerate(zip(R.fill_min_us.to_numpy(), T.side.to_numpy())):
        d = pd.Timestamp(fm, unit='us', tz='UTC').tz_convert(ET)
        for dd in {d.date().isoformat(), (d + pd.Timedelta(hours=6)).date().isoformat()}:
            if dd not in cache:
                p = os.path.join(ROOT, 'scratch', 'pull_stack', f'{dd}.parquet')
                cache[dd] = pd.read_parquet(p, columns=['ts_min_us', 'pull_bid_5', 'pull_ask_5', 'valid']).set_index('ts_min_us') if os.path.exists(p) else None
            ps = cache[dd]
            if ps is None:
                continue
            col = 'pull_bid_5' if s == 1 else 'pull_ask_5'
            m = ps.loc[ps.index.isin([fm, fm + MIN_US])]
            if len(m) == 2 and m.valid.all():
                vals[j] = float(m[col].sum()); break
    return vals


def code_hashes():
    f = ['scripts/edge_plan/brk_follow6.py', PREREG] + [os.path.relpath(TRADES.format(r), ROOT) for r in ('NQ', 'ES')]
    return {p: hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()[:16] for p in f}


def load_all(root, outcomes):
    T = pd.read_parquet(TRADES.format(root)).sort_values('dec').reset_index(drop=True)
    pm, _ = SW.points(root)
    R = readings(root, T, pm, load_bars(root), Ticks(root), outcomes=outcomes)
    return T, R


def counts():
    out = {}
    for root in ('NQ', 'ES'):
        T, R = load_all(root, outcomes=False)
        R.to_parquet(FEAT.format(root))
        part = T.part.to_numpy()
        o = dict(trades=int(len(T)))
        for x in ('x1', 'x3', 'x4', 'x5', 'x6'):
            v = R[x].to_numpy(float); g = causal_terciles(v, part)
            o[x] = dict(missing=int(np.isnan(v).sum()), scored=int(np.isfinite(g).sum()), top=int((g == 1).sum()), bottom=int((g == -1).sum()),
                        q10_50_90=[float(q) for q in np.nanquantile(v, [0.1, 0.5, 0.9])])
        o['spearman'] = R[['x1', 'x3', 'x4', 'x5', 'x6']].corr(method='spearman').round(3).to_dict()
        if root == 'NQ':
            ds = depth_side(T, R); o['depth_side_available'] = int(np.isfinite(ds).sum())
        o['note'] = 'readings only; no fade / c6 / c outcome computed or read'
        out[root] = o
    print(json.dumps(out, indent=1, default=str))
    return out


def log_look(go, code):
    lk = dict(family=FAMILY, dataWindow='row 269 trade list (look 823): 2021-2026 minus sealed 2025-05-17..2026-06-14, NQ + ES; 1m stitched bars + 10y ticks',
              kind='EXPLORE', tests=6, label='Final batch on high-Brk follow-through: POC skew, failed-break fade, trade-size entropy drop, same-side runs, DFA persistence, post-break hold (Holm m=6)',
              script='scripts/edge_plan/brk_follow6.py', prereg=PREREG, claimSlug=FAMILY, notes={'user_go': go, 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def summarize(T, R, root, seed):
    part = T.part.to_numpy(); c = T.c.to_numpy(float); c6 = R.c6.to_numpy(float)
    res = {}
    for t, x, y in (('T1', 'x1', c), ('T3', 'x3', c), ('T4', 'x4', c), ('T5', 'x5', c), ('T6', 'x6', c6)):
        g = causal_terciles(R[x].to_numpy(float), part)
        r = diff_test(y, g, seed + int(t[1]))
        for p in ('RTH', 'GLOBEX'):
            m = part == p
            r[p] = dict(top=float(np.nanmean(y[m & (g == 1)])), bottom=float(np.nanmean(y[m & (g == -1)])), n_top=int((m & (g == 1)).sum()))
        mo = T.morning.to_numpy()
        r['morning'] = dict(top=float(np.nanmean(y[mo & (g == 1)])), bottom=float(np.nanmean(y[mo & (g == -1)])), n_top=int((mo & (g == 1)).sum()))
        r['middle'] = float(np.nanmean(y[g == 0]))
        res[t] = r
    f = R.f.to_numpy(float)
    res['T2'] = mean_test(f, seed + 2)
    res['T2'].update(failed_share=float(R.failed.mean()), RTH=float(np.nanmean(f[part == 'RTH'])), GLOBEX=float(np.nanmean(f[part == 'GLOBEX'])),
                     pts=float(np.nanmean(f * T.adr20.to_numpy(float))))
    res['c6_all_mean'] = float(np.nanmean(c6))
    res['absorb'] = dict(spearman_with_c6=float(pd.Series(R.absorb).corr(pd.Series(c6), method='spearman')), median=float(np.nanmedian(R.absorb)))
    return res


def run(go):
    if os.path.exists(OUT):
        sys.exit(f'already run ({OUT})')
    if not go:
        sys.exit("needs --user-go with the user's words")
    code = code_hashes()
    for root in ('NQ', 'ES'):
        assert os.path.exists(FEAT.format(root)), 'run --counts first (outcome-blind readings)'
    look = log_look(go, code)                                   # hr-023: the look is logged BEFORE any outcome (f, c6, c) is computed or read
    data = {}
    for root in ('NQ', 'ES'):
        T, R = load_all(root, outcomes=True)
        pre = pd.read_parquet(FEAT.format(root))
        for x in ('x1', 'x3', 'x4', 'x5', 'x6'):
            assert np.allclose(pre[x].to_numpy(float), R[x].to_numpy(float), equal_nan=True), f'{root} {x} differs from the counts run (stop)'
        data[root] = (T, R)
    res = dict(look_id=look, code_sha256_16=code)
    for root, (T, R) in data.items():
        res[root] = summarize(T, R, root, SEED)
        R.to_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', f'brk_follow6_outcomes_{root}.parquet'))
    T, R = data['NQ']; ds = depth_side(T, R); c6 = R.c6.to_numpy(float); ok = np.isfinite(ds) & np.isfinite(c6)
    if ok.sum() >= 60:
        q = np.quantile(ds[ok], [1 / 3, 2 / 3])
        res['NQ']['depth_side'] = dict(n=int(ok.sum()), spearman=float(pd.Series(ds[ok]).corr(pd.Series(c6[ok]), method='spearman')),
                                       stacked_third=float(c6[ok][ds[ok] > q[1]].mean()), pulled_third=float(c6[ok][ds[ok] <= q[0]].mean()))
    ps = [res['NQ'][t].get('p_one', 1.0) for t in TESTS]
    ph = V.holm(ps)
    verdict = {}
    for t, padj in zip(TESTS, ph):
        nq, es = res['NQ'][t], res['ES'][t]
        if t == 'T2':
            ok = 'mean' in nq and 'mean' in es and padj <= 0.05 and nq['mean'] >= FLOOR and es['mean'] > 0
            verdict[t] = dict(p_holm=float(padj), nq_mean=nq.get('mean'), es_mean=es.get('mean'), PASS=bool(ok))
        else:
            ok = 'diff' in nq and 'diff' in es and padj <= 0.05 and nq['mean_top'] >= FLOOR and es['diff'] > 0
            verdict[t] = dict(p_holm=float(padj), nq_diff=nq.get('diff'), nq_top=nq.get('mean_top'), es_diff=es.get('diff'), PASS=bool(ok))
    res['verdict'] = verdict
    res['all_null'] = not any(v['PASS'] for v in verdict.values())
    json.dump(res, open(OUT, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


class _FakeTicks:
    def __init__(self, df):
        self.df = df

    def window(self, t0, t1):
        m = (self.df.ts_us >= t0) & (self.df.ts_us < t1)
        return self.df[m] if m.any() else None


def _toy(rng):
    """One RTH session of 1-min bars (trade_date column on disk is not needed: readings joins it, so the toy patches load paths)."""
    idx = pd.date_range(pd.Timestamp('2022-03-01 09:30', tz=ET), periods=390, freq='min').tz_convert('UTC')
    px = 15000 + np.cumsum(rng.normal(0, 2, 390)); px = np.round(px / TICK) * TICK
    bars = pd.DataFrame({'contract': 'NQH22', 'open': np.r_[px[0], px[:-1]], 'high': np.maximum(px, np.r_[px[0], px[:-1]]) + 0.5,
                         'low': np.minimum(px, np.r_[px[0], px[:-1]]) - 0.5, 'close': px, 'volume': rng.integers(50, 500, 390).astype(float),
                         'trade_date': pd.Timestamp('2022-03-01')}, index=idx)
    nt = 390 * 30
    tt = (idx[0].value // 1000) + np.sort(rng.integers(0, 390 * 60_000_000, nt))
    tick_px = np.interp(tt, idx.as_unit('us').asi8, px)
    tk = pd.DataFrame({'ts_us': tt, 'price': np.round(tick_px / TICK) * TICK, 'size': rng.integers(1, 40, nt), 'side': rng.choice([-1, 1], nt)})
    j = 200; dec = idx[j]
    H = bars.high.iloc[:j].max(); L = bars.low.iloc[:j].min()
    k = j + int(np.argmax(bars.high.iloc[j:].to_numpy() > H)) if (bars.high.iloc[j:].to_numpy() > H).any() else None
    return bars, tk, dec, H, L, k


def _readings_toy(bars, tk, dec, H, L, k, outcomes=True):
    global SM
    pm = pd.DataFrame([dict(adr20=300.0, part='RTH', H=H, L=L, trade_date=pd.Timestamp('2022-03-01'), contract='NQH22')])
    T = pd.DataFrame([dict(i=0, adr20=300.0, part='RTH', side=1, dec=dec, wait_min=(bars.index[k] - dec).total_seconds() / 60)])
    import tempfile
    d = tempfile.mkdtemp(); old = SM; SM = d
    try:
        bars[['trade_date']].to_parquet(os.path.join(d, 'stitched_1m_NQ.parquet'))
        return readings('NQ', T, pm, bars.drop(columns=['trade_date']), _FakeTicks(tk), outcomes=outcomes).iloc[0]
    finally:
        SM = old


def selftest(reps=100):
    rng = np.random.default_rng(3); res = []
    res.append(('entropy: 7 equal bins = ln 7, one bin = 0', abs(entropy(np.array([1, 2, 4, 8, 16, 32, 64] * 10)) - np.log(7)) < 1e-12 and entropy(np.ones(50)) == 0, None))
    iid = np.mean([same_side_excess(rng.choice([-1, 1], 2000), 1) for _ in range(50)])
    st = [1]
    for _ in range(1999):
        st.append(st[-1] if rng.random() < 0.8 else -st[-1])
    res.append(('same-side excess: iid ~0, sticky chain ~+0.3', abs(iid) < 0.01 and abs(same_side_excess(np.array(st), 1) - 0.3) < 0.06, [round(iid, 4), same_side_excess(np.array(st), 1)]))
    wn = np.mean([dfa(rng.normal(size=119)) for _ in range(200)])
    ar = []
    for _ in range(200):
        e = rng.normal(size=119); x = np.zeros(119)
        for t in range(1, 119):
            x[t] = 0.5 * x[t - 1] + e[t]
        ar.append(dfa(x))
    res.append(('DFA: white noise ~0.5, persistent AR(1) higher', abs(wn - 0.5) < 0.07 and np.mean(ar) > wn + 0.1, [round(wn, 3), round(float(np.mean(ar)), 3)]))
    x = rng.normal(size=2000); p = np.where(np.arange(2000) % 2, 'RTH', 'GLOBEX')
    g1 = causal_terciles(x, p); x2 = x.copy(); x2[1500:] += 100
    g2 = causal_terciles(x2, p)
    res.append(('thirds use only earlier readings of the same part', np.array_equal(g1[:1500], g2[:1500], equal_nan=True) and np.isnan(g1[:2 * MIN_PRIOR - 1]).all(), None))
    # readings on a toy session: no lookahead in any reading; outcomes start after their reading
    bars, tk, dec, H, L, k = _toy(rng)
    while k is None:
        bars, tk, dec, H, L, k = _toy(rng)
    r0 = _readings_toy(bars, tk, dec, H, L, k)
    b2 = bars.copy(); b2.loc[b2.index >= dec, ['open', 'high', 'low', 'close']] += 50
    tk2 = tk.copy(); tk2.loc[tk2.ts_us >= dec.value // 1000, 'size'] = 999
    r1 = _readings_toy(b2, tk2, dec, H, L, k)
    res.append(('x1, x3, x4, x5 ignore every bar / tick at or after the reading', all(np.isclose(r0[x], r1[x], equal_nan=True) for x in ('x1', 'x3', 'x4', 'x5')), r0[['x1', 'x3', 'x4', 'x5']].tolist()))
    t5 = bars.index[k] + pd.Timedelta(minutes=5)
    b3 = bars.copy(); late = b3.index >= t5 + pd.Timedelta(minutes=10); b3.loc[late, ['close', 'high']] += 20
    tk3 = tk.copy(); tk3.loc[tk3.ts_us >= t5.value // 1000, 'price'] -= 500
    r3 = _readings_toy(b3, tk3, dec, H, L, k)
    res.append(('x6 reads nothing from fill + 5 min on; c6 moves with bars from then', np.isclose(r0.x6, r3.x6, equal_nan=True) and r3.c6 != r0.c6, [r0.x6, r0.c6, r3.c6]))
    b4 = bars.copy(); b4.loc[(b4.index >= bars.index[k]) & (b4.index < t5), ['open', 'high', 'low', 'close']] += 7
    r4 = _readings_toy(b4, tk, dec, H, L, k)
    res.append(('c6 ignores bars between the fill and fill + 5 min', np.isclose(r0.c6, r4.c6), None))
    fp = pw = 0
    for r in range(reps):
        n = 5500; av = rng.normal(0, 1, n); pp = np.where(rng.random(n) < 0.5, 'RTH', 'GLOBEX'); noise = rng.standard_t(4, n) * 0.06
        g = causal_terciles(av, pp)
        t0 = diff_test(noise, g, r); fp += int(t0['p_one'] <= 0.05 / 6 and t0['mean_top'] >= FLOOR)
        t1 = diff_test(noise + 0.012 * np.clip(av, -1.5, 1.5), g, r); pw += int(t1['p_one'] <= 0.05 / 6 and t1['mean_top'] >= FLOOR)
    res.append(('false pass at zero <= 0.05 (alpha 0.05/6 + floor)', fp / reps <= 0.05, fp / reps))
    res.append(('planted top third ~+0.013 found (power >= 0.7 at alpha 0.05/6)', pw / reps >= 0.7, pw / reps))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--counts', action='store_true'); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--run', action='store_true'); ap.add_argument('--user-go', default=None)
    A = ap.parse_args()
    if A.selftest:
        sys.exit(0 if selftest() else 1)
    if A.counts:
        json.dump(counts(), open(os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_follow6_counts.json'), 'w'), indent=1, default=str); sys.exit(0)
    if A.run:
        run(A.user_go); sys.exit(0)
    ap.error('give --counts, --selftest or --run')
