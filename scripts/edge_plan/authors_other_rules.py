#!/usr/bin/env python3
"""Row 503 (docs/AUTHORS_OTHER_RULES_PREREG_20261213.md): three more published rules by the authors of row 500's rule, unchanged, on one micro NQ (ES beside).
Sources read first-hand (texts under the session scratchpad, dl_authors/_txt):
  T1 ORB5   Zarattini & Aziz, 'Can Day Trading Really Be Profitable?' (2023): the first 5-minute candle's direction; in at the open of the second candle;
            stop at the first candle's low (long) / high (short); target 10 x the risk; else out at the close; no trade on a doji.
  T2 VWAP   Zarattini & Aziz, 'Volume Weighted Average Price (VWAP) The Holy Grail for Day Trading Systems' (2023): from 09:31 long while the last 1-minute
            close is above the session VWAP, short while below; reverse on a close across it; flat at 16:00.
  T3 BAND   Zarattini & Pagani, 'Improving Performance with Fast Alphas' (Feb 2026), its baseline: bands = the open +- half the 14-day ATR; checks on the
            quarter hour; long on a close above the upper band, short below the lower; out when price is back at the open; flat at the close.
Causal reading as in row 500 (cv-118): the price known at minute T is the close of the bar that STARTS at T - 1; orders fill at the OPEN of the bar that starts at T.
A stop fills at its price, or at the bar's open when the bar opens beyond it (cv-030); a target fills at its price; stop before target inside one bar.
Bars, sessions, costs, ADR20 and the statistics are row 500's own functions (noise_band_momentum). Explore years only: 2016-09..2025-05-16.
Stages: selftest | counts (no signed outcome) | run."""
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

ROOT = NB.ROOT; FAMILY = CLAIM = 'authors_other_rules_20261213'; PREREG = 'docs/AUTHORS_OTHER_RULES_PREREG_20261213.md'; SCRIPT = 'scripts/edge_plan/authors_other_rules.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'authors_other_rules')
N1, TGT_R, ATR_N, ATR_K, STEP = 5, 10.0, 14, 0.5, 15
RULES = ('ORB5', 'VWAP', 'BAND'); M0, NBARS = NB.M0, NB.NB
COLS = ['day', 'side', 'entry_min', 'entry', 'exit_min', 'exit', 'why', 'pts', 'risk']


def first_idx(mask):
    i = int(np.argmax(mask)); return i if mask[i] else -1


def last_close(C):
    f = np.flatnonzero(np.isfinite(C)); return C[f[-1]] if len(f) else np.nan


def orb5(g, idx, tgt_r=TGT_R):
    rows = []
    for d in idx:
        O, H, Lo, C = g['open'][d], g['high'][d], g['low'][d], g['close'][d]
        if not (np.isfinite(O[0]) and np.isfinite(O[N1])): continue
        side = int(np.sign(last_close(C[:N1]) - O[0]))
        if side == 0: continue
        e = O[N1]; stop = np.nanmin(Lo[:N1]) if side > 0 else np.nanmax(H[:N1]); R = side * (e - stop)
        if R <= 0: continue
        tgt = e + side * tgt_r * R; h, l, o = H[N1:], Lo[N1:], O[N1:]
        with np.errstate(invalid='ignore'):
            i_s, i_t = first_idx((l <= stop) if side > 0 else (h >= stop)), first_idx((h >= tgt) if side > 0 else (l <= tgt))
        if i_s >= 0 and (i_t < 0 or i_s <= i_t):
            x, xm, why = (o[i_s] if (i_s > 0 and side * (o[i_s] - stop) < 0) else stop), N1 + i_s, 'stop'
        elif i_t >= 0: x, xm, why = tgt, N1 + i_t, 'target'
        else: x, xm, why = last_close(C), NBARS, 'close'
        rows.append((g['days'][d], side, M0 + N1, e, M0 + xm, x, why, side * (x - e), R))
    return pd.DataFrame(rows, columns=COLS)


def vwap_trend(g, idx, step=1):
    rows = []
    for d in idx:
        O, H, Lo, C = g['open'][d], g['high'][d], g['low'][d], g['close'][d]; fin = np.isfinite(C); Cf = pd.Series(C).ffill().to_numpy()
        tp = np.where(fin, (H + Lo + C) / 3.0, 0.0); v = np.where(fin, np.nan_to_num(g['volume'][d]), 0.0)
        with np.errstate(invalid='ignore', divide='ignore'): vw = np.cumsum(tp * v) / np.cumsum(v)
        ks = np.arange(step - 1, NBARS - 1, step); s = np.sign(Cf[ks] - vw[ks]); s[~np.isfinite(s)] = 0.0          # decided after bar k closes, filled at the open of bar k + 1
        pos = pd.Series(s).replace(0.0, np.nan).ffill().fillna(0.0).to_numpy().astype(int); fill = np.where(np.isfinite(O[ks + 1]), O[ks + 1], Cf[ks])
        ch = np.flatnonzero(np.diff(np.r_[0, pos]) != 0)
        for a, b in zip(ch, np.r_[ch[1:], -1]):
            x, xm = (fill[b], ks[b] + 1) if b >= 0 else (last_close(C), NBARS)
            rows.append((g['days'][d], int(pos[a]), M0 + ks[a] + 1, fill[a], M0 + xm, x, 'reverse' if b >= 0 else 'close', pos[a] * (x - fill[a]), np.nan))
    return pd.DataFrame(rows, columns=COLS)


def daily_atr(g, F, n=ATR_N):
    """Mean true range of the n full sessions before the day (regular hours; the gap from the prior close counts unless the contract changed)."""
    hi, lo = np.nanmax(g['high'], axis=1), np.nanmin(g['low'], axis=1); last = np.array([last_close(c) for c in g['close']])
    pc = np.r_[np.nan, last[:-1]]; pc = np.where(np.r_[False, g['contract'][1:] == g['contract'][:-1]], pc, np.nan)
    tr = np.where(np.isfinite(pc), np.maximum(hi - lo, np.maximum(np.abs(hi - pc), np.abs(lo - pc))), hi - lo); u = np.flatnonzero(F['usable'])
    atr = np.full(len(hi), np.nan); atr[u] = pd.Series(tr[u]).rolling(n, min_periods=n).mean().shift(1).to_numpy(); return atr


def atr_band(g, F, idx, k=ATR_K, step=STEP):
    rows = []; atr = daily_atr(g, F)
    for d in idx:
        O, C = g['open'][d], g['close'][d]; o0, a = O[0], atr[d]
        if not (np.isfinite(o0) and np.isfinite(a)): continue
        Cf = pd.Series(C).ffill().to_numpy(); ub, lb = o0 + k * a, o0 - k * a; pos, ent = 0, None
        for m in range(step, NBARS, step):
            p = Cf[m - 1]; x = O[m] if np.isfinite(O[m]) else p; want = pos
            if pos == 1 and p <= o0: want = 0
            if pos == -1 and p >= o0: want = 0
            if want == 0: want = 1 if p > ub else -1 if p < lb else 0
            if want != pos:
                if pos != 0: rows.append((g['days'][d], pos, M0 + ent[0], ent[1], M0 + m, x, 'reverse' if want != 0 else 'stop', pos * (x - ent[1]), k * a))
                if want != 0: ent = (m, x)
                pos = want
        if pos != 0: rows.append((g['days'][d], pos, M0 + ent[0], ent[1], M0 + NBARS, last_close(C), 'close', pos * (last_close(C) - ent[1]), k * a))
    return pd.DataFrame(rows, columns=COLS)


def books(root):
    g = NB.load(root); F = NB.features(g); idx = np.flatnonzero(F['ok']); days = g['days'][idx]
    return g, F, days, {'ORB5': orb5(g, idx), 'VWAP': vwap_trend(g, idx, 1), 'BAND': atr_band(g, F, idx)}, {'VWAP5': vwap_trend(g, idx, 5), 'VWAP15': vwap_trend(g, idx, 15)}


def session(T, days, sp, cost=None):
    cost = sp['cost'] if cost is None else cost
    return (T.pts * sp['usd'] - cost).groupby(T.day).sum().reindex(days).fillna(0.0) if len(T) else pd.Series(0.0, index=days)


def measure(root):
    g, F, days, B, extra = books(root); sp = NB.spec(root); A = pd.Series(NB.adr20(g, F), index=g['days']).reindex(days); res, keep = {}, {}
    for name, T in list(B.items()) + list(extra.items()):
        net = session(T, days, sp); r = NB.stats(net.to_numpy(), days); gp = (T.pts.groupby(T.day).sum().reindex(days).fillna(0.0) / A).dropna(); w, l = T.pts[T.pts > 0], T.pts[T.pts <= 0]
        x = net.to_numpy(); srt = np.sort(x)[::-1]; k1 = max(1, len(x) // 100)
        r.update(rule=name, root=root, cost_usd=sp['cost'], trades=int(len(T)), trades_per_day=float(len(T) / len(days)), days_with_trade=float(T.day.nunique() / len(days)), hit=float((T.pts > 0).mean()),
                 avg_win_pts=float(w.mean()), avg_loss_pts=float(l.mean()), mean_pts_trade=float(T.pts.mean()), net_usd_trade=float(T.pts.mean() * sp['usd'] - sp['cost']), mean_adr_day=float(gp.mean()), adr_t=QV.hac_mean_test(gp.to_numpy())['t'],
                 ladder_mean_day={f'{c:g}': float(session(T, days, sp, c).mean()) for c in [0.0] + sp['ladder']}, long=dict(n=int((T.side > 0).sum()), pts=float(T.pts[T.side > 0].mean())),
                 short=dict(n=int((T.side < 0).sum()), pts=float(T.pts[T.side < 0].mean())), by_exit={k: [int(v.size), round(float(v.mean()), 2)] for k, v in T.groupby('why').pts},
                 best1pct_share=float(srt[:k1].sum() / x.sum()) if x.sum() != 0 else None, mean_without_best1pct=float(srt[k1:].mean()),
                 by_year_adr={str(y): round(float(v.mean()), 4) for y, v in gp.groupby(gp.index.year)})
        if name in ('ORB5', 'BAND'):
            rk = (T.risk / T.day.map(A)).dropna(); r['risk_adr'] = dict(median=float(rk.median()), p90=float(rk.quantile(0.9)), mean=float(rk.mean()))
        if name == 'ORB5':
            rr = (T.pts - sp['cost'] / sp['usd']) / T.risk; r['r_multiple'] = dict(mean=float(rr.mean()), t=QV.hac_mean_test(rr.to_numpy())['t'], median=float(rr.median()), reached_target=float((T.why == 'target').mean()))
        res[name] = r; keep[name] = (T, net)
    nbd = pd.read_parquet(os.path.join(NB.OUT, f'daily_{root}.parquet')).net.reindex(days); S = pd.DataFrame({k: keep[k][1] for k in RULES}); S['NOISE_BAND'] = nbd.to_numpy()
    res['corr_sessions'] = {a: {b: round(float(S[a].corr(S[b])), 3) for b in S.columns} for a in S.columns}
    return res, keep


def counts():
    """No signed outcome: sessions, trades a day, share of sessions with a trade, median hold, the spread of a session's result and what the test finds."""
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        g, F, days, B, extra = books(root); sp = NB.spec(root); A = pd.Series(NB.adr20(g, F), index=g['days']).reindex(days); res[root] = {}
        for name, T in list(B.items()) + list(extra.items()):
            net = session(T, days, sp); c = dict(sessions=int(len(days)), first=str(days.min().date()), last=str(days.max().date()), trades=int(len(T)), trades_per_day=round(len(T) / len(days), 2),
                                                days_with_trade=round(float(T.day.nunique() / len(days)), 3), long_share=round(float((T.side > 0).mean()), 3), median_hold_min=float((T.exit_min - T.entry_min).median()), cost_usd=sp['cost'],
                                                cost_usd_day=round(float(sp['cost'] * len(T) / len(days)), 2), sd_day_usd=round(float(net.std()), 1), finds_80pct_usd_day=round(float(2.49 * net.std() / np.sqrt(len(days))), 2))
            if name in ('ORB5', 'BAND'): rk = (T.risk / T.day.map(A)).dropna(); c['risk_adr_median'] = round(float(rk.median()), 4); c['risk_adr_p90'] = round(float(rk.quantile(0.9)), 4)
            res[root][name] = c
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ and ES 1-minute bars; nothing later', kind='EXPLORE', tests=3, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='authors other rules 20261213', label='Row 503: three more published rules by the authors of the noise-band rule (5-minute opening-range break, VWAP trend, ATR-band breakout), unchanged, on 1 MNQ: mean net dollars a session, 3 counted one-sided tests'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip()))
    for root in ('NQ', 'ES'):
        res[root], keep = measure(root)
        for name, (T, net) in keep.items():
            T.to_parquet(os.path.join(OUT, f'trades_{root}_{name}.parquet')); net.rename('net').to_frame().to_parquet(os.path.join(OUT, f'daily_{root}_{name}.parquet'))
    hp = QV.holm([res['NQ'][k]['p_one'] for k in RULES])
    for k, p in zip(RULES, hp):
        r = res['NQ'][k]; r['holm_p'] = float(p); both = all(h > 0 for h in r['halves'])
        r['verdict'] = 'PASS' if (p <= 0.10 and r['mean'] > 0 and both) else 'LEAN' if (r['p_one'] <= 0.10 and r['mean'] > 0 and both) else 'NOT SHOWN'
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for root in ('NQ', 'ES'):
        for name in RULES + ('VWAP5', 'VWAP15'):
            r = res[root][name]; tag = r.get('verdict', '(beside)')
            print(f"{root} {name}: {tag} | ${r['mean']:+.2f} a session (t {r['t']:+.2f}, p {r['p_one']:.4f}" + (f", Holm {r['holm_p']:.4f}" if 'holm_p' in r else '') + f") halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | trades {r['trades']} ({r['trades_per_day']:.2f} a day), wins {r['hit']:.0%}, "
                  f"win {r['avg_win_pts']:+.1f} / loss {r['avg_loss_pts']:+.1f} pts, {r['mean_pts_trade']:+.2f} pts a trade | ADR20 {r['mean_adr_day']:+.4f} (t {r['adr_t']:+.2f}) | Sharpe {r['sharpe_annual']:.2f} | fall ${r['max_drawdown']:.0f} | worst ${r['worst_day']:+.0f} | ladder {r['ladder_mean_day']}")
            print(f"     long {r['long']} short {r['short']} | ended {r['by_exit']} | best 1% = {r['best1pct_share'] if r['best1pct_share'] is None else round(r['best1pct_share'], 2)} of total, without them ${r['mean_without_best1pct']:+.2f} | " + (f"risk / ADR20 {r['risk_adr']} | " if 'risk_adr' in r else '') + (f"R {r['r_multiple']} | " if 'r_multiple' in r else '') + f"by year ADR {r['by_year_adr']}")
        print(f"{root} session correlations: {res[root]['corr_sessions']}", flush=True)


def one_day(path, prior=None, n_prior=20):
    """A grid of n_prior quiet sessions followed by one session with the given minute close path."""
    rng = np.random.default_rng(7); nd = n_prior + 1; A = {k: np.full((nd, NBARS), np.nan) for k in ('open', 'high', 'low', 'close', 'volume')}; px = 10000.0
    for d in range(nd):
        p = np.asarray(path, float) if d == nd - 1 else px + np.cumsum(rng.normal(0, 1.0, NBARS))
        for k, v in zip(('open', 'high', 'low', 'close', 'volume'), NB.synth_day(p)): A[k][d] = v
        if d < nd - 1: px = 10000.0
    return dict(days=pd.bdate_range('2020-01-02', periods=nd), contract=np.array(['X'] * nd), nbars=np.full(nd, NBARS), **A)


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    up = 10000 + np.r_[np.linspace(1, 10, 5), np.linspace(10.5, 400, NBARS - 5)]; g = one_day(up); d = len(g['days']) - 1; T = orb5(g, [d]); r = T.iloc[0]
    chk('ORB5: up first candle = long at the open of the 09:35 bar, stop at the first candle low', r.side == 1 and r.entry == g['open'][d][5] and abs(r.risk - (g['open'][d][5] - g['low'][d][:5].min())) < 1e-9 and r.entry_min == 575)
    chk('ORB5: target = entry + 10 x risk, filled at the target price', r.why == 'target' and abs(r.exit - (r.entry + 10 * r.risk)) < 1e-9)
    dn = 10000 + np.r_[np.linspace(1, 10, 5), np.linspace(9, -60, 30), np.full(NBARS - 35, -60.0)]; g = one_day(dn); T = orb5(g, [d]); r = T.iloc[0]
    chk('ORB5: back through the first candle low = stopped at the low', r.why == 'stop' and abs(r.exit - g['low'][d][:5].min()) < 1e-9 and r.pts < 0)
    g2 = one_day(dn); g2['open'][d][8] = g2['low'][d][:5].min() - 7.0; g2['low'][d][8] = g2['open'][d][8] - 1; g2['low'][d][5:8] = g2['low'][d][:5].min() + 0.5; g2['close'][d][5:8] = g2['low'][d][:5].min() + 1.0
    r2 = orb5(g2, [d]).iloc[0]; chk('ORB5: a bar that opens beyond the stop fills at its open', r2.why == 'stop' and abs(r2.exit - g2['open'][d][8]) < 1e-9)
    fl = np.full(NBARS, 10000.0); g = one_day(fl); chk('ORB5: a doji first candle = no trade', len(orb5(g, [d])) == 0)
    mid = 10000 + np.r_[np.linspace(1, 10, 5), np.full(NBARS - 5, 12.0)]; g = one_day(mid); r = orb5(g, [d]).iloc[0]; chk('ORB5: neither stop nor target = out at the last close', r.why == 'close' and r.exit == g['close'][d][-1])
    g = one_day(up); g['open'][d][0] -= 1.0; g['low'][d][0] -= 1.0; T = vwap_trend(g, [d], 1); chk('VWAP: a steady rise = one long from 09:31 to the close', len(T) == 1 and T.side.iloc[0] == 1 and T.entry_min.iloc[0] == 571 and T.entry.iloc[0] == g['open'][d][1] and T.why.iloc[0] == 'close')
    vee = 10000 + np.r_[np.linspace(1, 100, 150), np.linspace(99, -200, 240)]; g = one_day(vee); T = vwap_trend(g, [d], 1)
    chk('VWAP: a rise then a fall through VWAP = a long, then a short to the close', list(T.side) == [1, -1] and T.why.iloc[0] == 'reverse' and T.exit.iloc[0] == T.entry.iloc[1])
    T5 = vwap_trend(g, [d], 5); chk('VWAP: the 5-minute version acts only on 5-minute marks', set((T5.entry_min - 570) % 5) == {0} and list(T5.side) == [1, -1])
    F = NB.features(g); a = daily_atr(g, F); hi, lo = np.nanmax(g['high'], axis=1), np.nanmin(g['low'], axis=1); pc = np.r_[np.nan, g['close'][:-1, -1]]
    tr = np.maximum(hi - lo, np.maximum(np.abs(hi - pc), np.abs(lo - pc))); chk('BAND: ATR = mean true range of the 14 sessions before the day', abs(a[d] - tr[d - 14:d].mean()) < 1e-9)
    o0 = g['open'][d][0]; brk = o0 + np.r_[np.linspace(0, 3 * a[d], 100), np.linspace(3 * a[d], -3 * a[d], 200), np.full(NBARS - 300, -3 * a[d])]; g = one_day(brk); g['open'][d][0] = o0; F = NB.features(g); T = atr_band(g, F, [d])
    chk('BAND: long on a quarter-hour close above open + half ATR; out back at the open; later short below the lower band', list(T.side) == [1, -1] and T.why.iloc[0] == 'stop' and set((T.entry_min - 570) % 15) == {0} and T.why.iloc[1] == 'close')
    e = T.iloc[0]; m = int(e.entry_min - 570); chk('BAND: decided on the bar before the check, filled at the open of the check bar', g['close'][d][m - 1] > o0 + 0.5 * a[d] and e.entry == g['open'][d][m] and g['close'][d][m - 16] <= o0 + 0.5 * a[d])
    sp = dict(usd=2.0, cost=2.0); days = g['days'][[d]]; net = session(T, days, sp); chk('a session\'s dollars = sum of (points x 2 - cost)', abs(net.iloc[0] - (T.pts * 2 - 2).sum()) < 1e-9)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
