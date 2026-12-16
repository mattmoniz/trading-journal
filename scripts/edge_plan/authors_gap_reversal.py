#!/usr/bin/env python3
"""Row 519 (docs/AUTHORS_GAP_REVERSAL_PREREG_20261214.md): the published overnight-gap reversal rule (Zarattini et al., Concretum code page 2024,
'...WithNightGapReversal'), unchanged, on 1 MNQ (NQ) and 1 MES (ES).
Their rule (SPY minute bars): overnight_move = open / prev_close - 1; signal = -sign(overnight_move) * (|overnight_move| > 0.02);
exit = close of the bar with min_from_open == 30; pnl = signal * (exit - open).
Here: open = open of the 09:30 ET bar (bars stamped at their START, cv-118); prev_close = last close of the previous regular session (15:59 bar), SAME contract
(a changed contract = roll = day skipped and counted); a previous grid row more than 4 calendar days earlier = day skipped and counted. |gap| > 0.02 strictly.
Exit = close of the bar that starts 09:59 (the 10:00 price). No stop. Sessions = authors_other_rules.py's (NB.load, NB.features, F['ok']): 2016-09-29..2025-05-16.
Stages: selftest | counts (no signed outcome) | run (logs the look first)."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_momentum as NB  # noqa: E402
import validate as QV  # noqa: E402

ROOT = NB.ROOT; FAMILY = CLAIM = 'authors_gap_reversal_20261214'; PREREG = 'docs/AUTHORS_GAP_REVERSAL_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/authors_gap_reversal.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'authors_gap_reversal')
THR, MAX_CAL_GAP = 0.02, 4
PCT_Q, PCT_WIN, PCT_MIN = 0.95, 250, 120   # T3: |gap| / ADR20 above its trailing (prior sessions only) 95th percentile
E0, E5 = 0, 5                       # grid index of the 09:30 and 09:35 bars
X0959, X0944, X1000, X1029 = 29, 14, 30, 59   # exit = close of the bar at this grid index (09:59 = 10:00 price; 09:44; 10:00 bar; 10:29)
COLS = ['day', 'side', 'gap', 'entry', 'exit', 'pts', 'pc']


def last_close(C):
    f = np.flatnonzero(np.isfinite(C)); return C[f[-1]] if len(f) else np.nan


def gap_table(g):
    """Per grid row d: previous close (same contract only), open, relative gap, and why a row is unusable (counted, not hidden)."""
    n = len(g['days']); O0 = g['open'][:, 0]; last = np.array([last_close(c) for c in g['close']]); pc = np.r_[np.nan, last[:-1]]
    same = np.r_[False, g['contract'][1:] == g['contract'][:-1]]; cal = np.r_[np.nan, np.diff(g['days'].values).astype('timedelta64[D]').astype(float)]
    roll = ~same; stale = same & (cal > MAX_CAL_GAP)
    pcu = np.where(same & ~stale, pc, np.nan)
    with np.errstate(invalid='ignore', divide='ignore'): gap = O0 / pcu - 1.0
    return dict(pc=pcu, open=O0, gap=gap, roll=roll, stale=stale)


def pct_cut(g, idx, adr):
    """T3 cut per grid row: the 95th percentile of |gap points| / ADR20 over the previous PCT_WIN usable rows in idx (this row excluded), NaN until PCT_MIN exist."""
    G = gap_table(g); z = np.abs(G['open'] - G['pc']) / adr; zi = pd.Series(z[idx])
    q = zi.shift(1).rolling(PCT_WIN, min_periods=PCT_MIN).quantile(PCT_Q).to_numpy(); cut = np.full(len(z), np.nan); cut[idx] = q; return z, cut


def build(g, idx, thr=THR, entry=E0, exit_=X0959, lo=None, vol_k=None, adr=None, gt=None, pct=None):
    """Trades against the gap. thr: |gap| > thr (strict); lo: also |gap| > lo and <= thr (small-gap control: thr is the upper bound);
    vol_k: |gap points| > vol_k * ADR20 instead. Returns (trades, drops) where drops counts days lost to a roll / stale prior row / a missing bar."""
    G = gap_table(g); rows = []; drops = dict(roll=0, stale=0, missing_bar=0, no_gap=0)
    for d in idx:
        if G['roll'][d]: drops['roll'] += 1; continue
        if G['stale'][d]: drops['stale'] += 1; continue
        if not np.isfinite(G['open'][d]): drops['missing_bar'] += 1; continue
        gp = G['gap'][d]
        if not np.isfinite(gp): drops['no_gap'] += 1; continue
        ag = abs(gp)
        if pct is not None:
            z, cut = pct
            if not (np.isfinite(z[d]) and np.isfinite(cut[d]) and z[d] > cut[d]): continue
        elif vol_k is not None:
            a = adr[d]
            if not (np.isfinite(a) and abs(G['open'][d] - G['pc'][d]) > vol_k * a): continue
        elif lo is not None:
            if not (ag > lo and ag <= thr): continue
        elif not ag > thr: continue
        e, x = g['open'][d][entry], g['close'][d][exit_]
        if not (np.isfinite(e) and np.isfinite(x)): drops['missing_bar'] += 1; continue
        side = -int(np.sign(gp))
        rows.append((g['days'][d], side, gp, e, x, side * (x - e), G['pc'][d]))
    return pd.DataFrame(rows, columns=COLS), drops


def net_trade(T, sp, cost=None):
    cost = sp['cost'] if cost is None else cost; return T.pts.to_numpy() * sp['usd'] - cost


def session_net(T, days, sp, cost=None):
    cost = sp['cost'] if cost is None else cost
    return (T.pts * sp['usd'] - cost).groupby(T.day).sum().reindex(days).fillna(0.0) if len(T) else pd.Series(0.0, index=days)


def setup(root):
    g = NB.load(root); F = NB.features(g); idx = np.flatnonzero(F['ok']); days = g['days'][idx]; return g, F, idx, days, NB.spec(root)


def per_year(T):
    return {str(k): int(v) for k, v in T.groupby(pd.DatetimeIndex(T.day).year).size().items()} if len(T) else {}


def counts():
    """No signed outcome: sessions, events per threshold, per year, drops, long share, the spread of exit - entry in dollars, what the test finds."""
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        g, F, idx, days, sp = setup(root); A = NB.adr20(g, F); r = dict(sessions=int(len(days)), first=str(days.min().date()), last=str(days.max().date()), cost_usd=sp['cost'], usd_per_pt=sp['usd'])
        T, dr = build(g, idx); raw = (T.exit - T.entry).to_numpy() * sp['usd']; sd = float(raw.std(ddof=1)) if len(T) > 1 else float('nan')
        r.update(events_0p02=int(len(T)), per_year=per_year(T), drops=dr, long_share_gap_down=round(float((T.side > 0).mean()), 3) if len(T) else None,
                 sd_exit_minus_entry_usd=round(sd, 2), finds_80pct_usd_trade=round(2.49 * sd / np.sqrt(max(len(T), 1)), 2))
        r['events_by_threshold'] = {f'{t:g}': int(len(build(g, idx, thr=t)[0])) for t in (0.01, 0.015, 0.02, 0.03)}
        r['events_vol_0p25_adr20'] = int(len(build(g, idx, vol_k=0.25, adr=A)[0])); r['events_small_gap_0p005_0p01'] = int(len(build(g, idx, thr=0.01, lo=0.005)[0]))
        r['events_entry_0935'] = int(len(build(g, idx, entry=E5)[0])); Tp = build(g, idx, pct=pct_cut(g, idx, A))[0]; sp3 = float(((Tp.exit - Tp.entry) * sp['usd']).std(ddof=1)) if len(Tp) > 1 else float('nan'); r['T3_pct95_adr'] = dict(events=int(len(Tp)), per_year=per_year(Tp), sd_usd=round(sp3, 2), finds_80pct_usd_trade=round(2.49 * sp3 / np.sqrt(max(len(Tp), 1)), 2)); r['rolls_in_grid'] = int(gap_table(g)['roll'][idx].sum())
        res[root] = r
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def one(T, days, sp, cost=None):
    """Counted figures for one trade book: mean net dollars per TRADE (one-sided HAC p, mean > 0), halves, plus per-session mean (no-trade = 0)."""
    x = net_trade(T, sp, cost); s = session_net(T, days, sp, cost)
    if len(x) < 3: return dict(n=int(len(x)), mean=float(x.mean()) if len(x) else None, p_one=1.0, t=0.0, halves=[0.0, 0.0], per_session=float(s.mean()))
    t = QV.hac_mean_test(x); h = pd.DatetimeIndex(T.day) < pd.Timestamp(NB.HALF)
    return dict(n=int(len(x)), mean=float(x.mean()), t=t['t'], p_one=t['p_one'], halves=[float(x[h].mean()) if h.any() else 0.0, float(x[~h].mean()) if (~h).any() else 0.0], per_session=float(s.mean()))


def measure(root):
    g, F, idx, days, sp = setup(root); A = NB.adr20(g, F); T, dr = build(g, idx); r = one(T, days, sp); r.update(root=root, drops=dr, cost_usd=sp['cost'])
    x = net_trade(T, sp); srt = np.sort(x)[::-1]; k1 = max(1, len(x) // 100); r['best1pct_share'] = float(srt[:k1].sum() / x.sum()) if x.sum() != 0 else None
    T3 = build(g, idx, pct=pct_cut(g, idx, A))[0]; r['T3'] = one(T3, days, sp); r['T3']['by_year'] = {str(k): [int(len(v)), round(float((v.pts * sp['usd'] - sp['cost']).mean()), 2)] for k, v in T3.groupby(pd.DatetimeIndex(T3.day).year)} if len(T3) else {}
    r['T3']['entry_0935'] = one(build(g, idx, pct=pct_cut(g, idx, A), entry=E5)[0], days, sp)
    r['long_gap_down'] = one(T[T.side > 0], days, sp); r['short_gap_up'] = one(T[T.side < 0], days, sp)
    r['by_year'] = {str(k): [int(len(v)), round(float((v.pts * sp['usd'] - sp['cost']).mean()), 2)] for k, v in T.groupby(pd.DatetimeIndex(T.day).year)}
    r['ladder'] = {f'{c:g}': one(T, days, sp, c)['mean'] for c in [0.0] + sp['ladder']}
    b = {}
    b['entry_0935'] = one(build(g, idx, entry=E5)[0], days, sp)
    for nm, xi in (('exit_0945', X0944), ('exit_1001', X1000), ('exit_1030', X1029)): b[nm] = one(build(g, idx, exit_=xi)[0], days, sp)
    for t in (0.01, 0.015, 0.03): b[f'thr_{t:g}'] = one(build(g, idx, thr=t)[0], days, sp)
    b['vol_0p25_adr20'] = one(build(g, idx, vol_k=0.25, adr=A)[0], days, sp); b['control_small_gap_0p005_0p01'] = one(build(g, idx, thr=0.01, lo=0.005)[0], days, sp); r['beside'] = b
    rng = np.random.default_rng(20261214); pts = (T.exit - T.entry).to_numpy(); sgn = rng.choice([-1.0, 1.0], size=(2000, len(pts)))
    pm = (sgn * pts).mean(axis=1) * sp['usd'] - sp['cost']; real = float(x.mean()); r['placebo'] = dict(draws=2000, real_mean=real, placebo_mean=float(pm.mean()), placebo_sd=float(pm.std()), share_placebo_ge_real=float((pm >= real).mean()))
    nbd = pd.read_parquet(os.path.join(NB.OUT, f'daily_{root}.parquet')).net.reindex(days); r['corr_noise_band_sessions'] = round(float(session_net(T, days, sp).corr(nbd)), 3)
    return r, T


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-29..2025-05-16 NQ and ES 1-minute bars; nothing later', kind='EXPLORE', tests=3, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='authors gap reversal 20261214', label='Row 519: published overnight-gap reversal rule (|gap| > 2%, against the gap, out at 10:00), unchanged, on 1 MNQ and 1 MES: mean net dollars per trade, 3 counted one-sided tests (T3 = NQ, gap / ADR20 above its trailing 250-session 95th percentile)'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip())); keep = {}
    for root in ('NQ', 'ES'): res[root], keep[root] = measure(root)
    hp = QV.holm([res['NQ']['p_one'], res['ES']['p_one'], res['NQ']['T3']['p_one']])
    for r, p in zip((res['NQ'], res['ES'], res['NQ']['T3']), hp):
        r['holm_p'] = float(p); both = all(h > 0 for h in r['halves']); pos = r['mean'] is not None and r['mean'] > 0
        r['verdict'] = 'PASS' if (p <= 0.10 and pos and both) else 'LEAN' if (r['p_one'] <= 0.10 and pos and both) else 'NOT SHOWN'
    for root in ('NQ', 'ES'): keep[root].to_parquet(os.path.join(OUT, f'trades_{root}.parquet'))
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for root in ('NQ', 'ES'):
        r = res[root]; print(f"{root}: {r['verdict']} | ${r['mean']:+.2f} a trade (t {r['t']:+.2f}, p {r['p_one']:.4f}, Holm {r['holm_p']:.4f}) halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | n {r['n']} | per session ${r['per_session']:+.3f}")
        print(f"     long {r['long_gap_down']['n']} / short {r['short_gap_up']['n']} | placebo {r['placebo']} | ladder {r['ladder']} | by year {r['by_year']} | best 1% share {r['best1pct_share']} | corr noise band {r['corr_noise_band_sessions']}")
        if root == 'NQ': t3 = r['T3']; print(f"     T3 (gap / ADR20 > trailing 95th pct): {t3['verdict']} | ${t3['mean']:+.2f} a trade (t {t3['t']:+.2f}, p {t3['p_one']:.4f}, Holm {t3['holm_p']:.4f}) halves {t3['halves'][0]:+.2f} / {t3['halves'][1]:+.2f} | n {t3['n']} | by year {t3['by_year']} | 09:35 entry n {t3['entry_0935']['n']} ${t3['entry_0935']['mean']}")
        print(f"     beside: { {k: (v['n'], round(v['mean'], 2) if v['mean'] is not None else None) for k, v in r['beside'].items()} }", flush=True)


def synth(gapfrac, pc=10000.0, n_prior=3, contract_change=False, drop_bar=None, day_gap=1):
    """n_prior quiet sessions (close 10000 at 15:59) then one session opening at pc * (1 + gapfrac), a linear drift of 0.5 pt a minute from the open."""
    nd = n_prior + 1; A = {k: np.full((nd, NB.NB), np.nan) for k in ('open', 'high', 'low', 'close', 'volume')}
    for d in range(nd):
        p = np.full(NB.NB, pc) if d < nd - 1 else pc * (1 + gapfrac) + 0.5 * np.arange(NB.NB)
        for k, v in zip(('open', 'high', 'low', 'close', 'volume'), NB.synth_day(p)): A[k][d] = v
    if drop_bar is not None: A['open'][nd - 1][drop_bar] = np.nan; A['close'][nd - 1][drop_bar] = np.nan
    days = list(pd.bdate_range('2020-01-02', periods=nd)); days[-1] = days[-2] + pd.Timedelta(days=day_gap); con = np.array(['X'] * nd)
    if contract_change: con[-1] = 'Y'
    return dict(days=pd.DatetimeIndex(days), contract=con, nbars=np.full(nd, NB.NB), **A), nd - 1


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    g, d = synth(0.03); T, _ = build(g, [d]); r = T.iloc[0]
    chk('gap up 3% -> short (side -1); gap down 3% -> long (side +1)', r.side == -1 and build(*[synth(-0.03)[0], [d]])[0].iloc[0].side == 1)
    chk('entry = 09:30 bar open, exit = close of the bar starting 09:59', r.entry == g['open'][d][0] and r.exit == g['close'][d][29] and abs(r.pts - (-1) * (r.exit - r.entry)) < 1e-9)
    chk('threshold strictly greater than 0.02 (1.99% -> no trade, 2.01% -> trade)', len(build(synth(0.0199)[0], [d])[0]) == 0 and len(build(synth(0.0201)[0], [d])[0]) == 1)
    gr, _ = synth(0.03, contract_change=True); T2, dr = build(gr, [d]); chk('a contract change between the sessions skips the day and counts it', len(T2) == 0 and dr['roll'] == 1)
    gs, _ = synth(0.03, day_gap=6); T3, dr = build(gs, [d]); chk('a prior row more than 4 calendar days earlier skips the day and counts it', len(T3) == 0 and dr['stale'] == 1)
    T4, _ = build(g, [d], entry=E5); chk('09:35 variant enters at the 09:35 bar open, same exit', T4.iloc[0].entry == g['open'][d][5] and T4.iloc[0].exit == g['close'][d][29])
    for nm, b in (('09:30', 0), ('09:59', 29)):
        gm, _ = synth(0.03, drop_bar=b); Tm, dr = build(gm, [d]); chk(f'a session missing the {nm} bar is dropped and counted', len(Tm) == 0 and dr['missing_bar'] == 1)
    sp = NB.spec('NQ'); chk('NQ dollars via NB.spec: 1 MNQ = $2 a point, cost from the spec', sp['usd'] == 2.0 and abs(net_trade(T, sp)[0] - (r.pts * sp['usd'] - sp['cost'])) < 1e-9)
    se = NB.spec('ES'); chk('ES dollars via NB.spec: 1 MES = $5 a point', se['usd'] == 5.0 and abs(net_trade(T, se)[0] - (r.pts * 5.0 - se['cost'])) < 1e-9)
    Ts, _ = build(synth(0.007)[0], [d], thr=0.01, lo=0.005); chk('small-gap control selects 0.005 < |gap| <= 0.01 only', len(Ts) == 1 and len(build(synth(0.012)[0], [d], thr=0.01, lo=0.005)[0]) == 0)
    gq, dq = synth(0.03, n_prior=200); zq = np.abs(np.r_[np.full(dq, 0.01), 1.0]); cq = pd.Series(zq).shift(1).rolling(PCT_WIN, min_periods=PCT_MIN).quantile(PCT_Q).to_numpy()
    chk('T3 cut uses PRIOR rows only (the row itself excluded) and needs PCT_MIN rows', np.isnan(cq[PCT_MIN - 1]) and np.isfinite(cq[PCT_MIN]) and cq[dq] == 0.01)
    adq = np.full(dq + 1, 100.0); zz, cut = pct_cut(gq, np.arange(dq + 1), adq); Tq, _ = build(gq, [dq], pct=(zz, cut))
    chk('T3 selects the 3% gap day (z = 3.0 > a cut of 0 from flat prior sessions) and trades against it', len(Tq) == 1 and Tq.iloc[0].side == -1 and abs(zz[dq] - 3.0) < 1e-9 and np.isfinite(cut[dq]))
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
