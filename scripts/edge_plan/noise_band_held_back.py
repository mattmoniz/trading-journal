#!/usr/bin/env python3
"""Row 502, the ONE look at row 500's noise-band whole-day trend rule, unchanged, on the months it was never checked on: 2025-05-17..2026-12-11
(FROZEN plan: docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md section 9; family noise_band_held_back_20261213). The trades, the session dollars and the range are
row 500's own functions (noise_band_momentum.grid / features / trades / daily / adr20); nothing is re-implemented except the plain second method used as an audit.
Stages:
  selftest       made-up numbers only.
  check          cv-111: the spend's own code path end to end on old data of the same length (2023-10-25..2025-05-16): every trade == row 500's saved trades,
                 the second method == the first, the power printed. Records the code hash.
  run --user-go  the spend: refused without the user's words, without a check of this exact code, or if a result exists. The looks are logged first.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/noise_band_held_back.py <stage>"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from math import erf, sqrt

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_momentum as NB  # noqa: E402     the frozen rule (row 500)
import opening_half_hour_prop as PR  # noqa: E402   run_path: the evaluation race (hr-022)
import screen_lib as L  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'noise_band_held_back_20261213'; PREREG = 'docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md'; SCRIPT = 'scripts/edge_plan/noise_band_held_back.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_held_back'); CHECK = os.path.join(OUT, 'check.json')
SEALED, HELD, WARM, SPLIT = L.V.SEALED, ('2025-05-17', '2026-12-11'), '2025-03-03', '2026-06-15'      # the end is pinned (cv-021); the paper log starts 2026-12-14
CHECK_WIN, CHECK_WARM, CHECK_SPLIT = ('2023-10-25', '2025-05-16'), '2023-08-10', '2024-11-22'        # old data, a window of the same shape
ALPHA, ROOTS, RACE_N = 0.05, ('NQ', 'ES'), 63
RAW2 = os.path.join(ROOT, 'scratch', 'stat_model')                                                   # the other bar store: second method only
HASHED = ('noise_band_held_back.py', 'noise_band_momentum.py', 'screen_lib.py', 'opening_half_hour_prop.py', os.path.join('..', 'quant', 'validate.py'))
COLS = ['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date']
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def hist():
    """Row 500's saved result: the history figures are read, never typed (hr-019)."""
    return json.load(open(os.path.join(NB.OUT, 'result.json')))


def file_hash():
    h = hashlib.sha256()
    for f in HASHED:
        h.update(open(os.path.join(HERE, f), 'rb').read())
    return h.hexdigest()


def guard(a, b, held):
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    assert held or b <= pd.Timestamp(NB.HI), 'refused: only the spend may load bars after 2025-05-16'
    assert b <= pd.Timestamp(HELD[1]), 'refused: the end is pinned at ' + HELD[1]
    return a, b


def bars(root, a, b, held):
    """Row 500's day x minute grid for trade dates [a, b] (the same read as its loader, plus the months its loader refuses). held=True: only the spend."""
    a, b = guard(a, b, held)
    d = pd.read_parquet(os.path.join(L.V.STITCHED, f'stitched_1m_{root}.parquet'), columns=COLS, filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert len(d) and td.min() >= a and td.max() <= b
    cal = pd.read_parquet(os.path.join(L.V.STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date))
    B = L.frame(d, root); vi = pd.DatetimeIndex(d.index); vi = (vi.tz_localize('UTC') if vi.tz is None else vi.tz_convert('UTC')).as_unit('ns')
    B['volume'] = pd.Series(d.volume.to_numpy(), index=vi.asi8).reindex(B.ns.to_numpy()).to_numpy(); assert B.volume.notna().all()
    n_thin = int(pd.Series(B.trade_date.unique()).isin(list(thin)).sum())
    return NB.grid(B[~B.trade_date.isin(thin)].reset_index(drop=True), L.TICK[root] if root in L.TICK else NB.SPEC[root]['micro']['tick']), n_thin


def book(root, warm, lo, hi, held):
    """The rule's trades and the session table (points, trades, ADR20, net dollars on one micro) on the tested sessions inside [lo, hi]."""
    g, n_thin = bars(root, warm, hi, held); F = NB.features(g); Ta = NB.trades(g, F); sp = NB.spec(root); lo, hi = pd.Timestamp(lo), pd.Timestamp(hi)
    ok = g['days'][F['ok']]; days = ok[(ok >= lo) & (ok <= hi)]; T = Ta[Ta.day.isin(days)].reset_index(drop=True); inw = (g['days'] >= lo) & (g['days'] <= hi)
    D = pd.DataFrame({'pts': T.pts.groupby(T.day).sum().reindex(days).fillna(0.0), 'trades': T.groupby('day').size().reindex(days).fillna(0).astype(int),
                      'adr': pd.Series(NB.adr20(g, F), index=g['days']).reindex(days), 'net': NB.daily(g, F, Ta, sp).reindex(days), 'last': pd.Series(F['final'], index=g['days']).reindex(days)})
    data = dict(sessions=int(inw.sum()), full=int((F['usable'] & inw).sum()), tested=int(len(days)), thin_front_dropped=n_thin, first=str(days.min().date()), last=str(days.max().date()),
                contracts=sorted(set(g['contract'][inw])), contract_changes=int((g['contract'][1:] != g['contract'][:-1])[inw[1:]].sum()))
    return T, D, sp, data


def second_method(root, warm, lo, hi, held):
    """Audit, sharing no code with noise_band_momentum: the other bar store, New York wall-clock strings, a time-of-day pivot for the band, a plain walk.
    Returns the trades (day, side, entry time, entry, exit) of the tested sessions inside [lo, hi]."""
    a, b = guard(warm, hi, held); thin = pd.read_parquet(os.path.join(RAW2, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(thin[thin.thin_front.astype(bool)].trade_date))
    d = pd.read_parquet(os.path.join(RAW2, f'stitched_1m_{root}.parquet'), columns=COLS, filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    d = d[~pd.to_datetime(d.trade_date).isin(thin)]; ny = d.index.tz_convert('America/New_York'); d = d.assign(hm=ny.strftime('%H:%M'), day=pd.to_datetime(d.trade_date)); rth = d[(d.hm >= '09:30') & (d.hm < '16:00')]
    times = [f'{h:02d}:{m:02d}' for h in range(10, 16) for m in (0, 30)]; prev = {t: (pd.Timestamp('2000-01-01 ' + t) - pd.Timedelta(minutes=1)).strftime('%H:%M') for t in times}; rows, sess = {}, []
    for day, g in rth.groupby('day', sort=True):
        if len(g) < 380 or g.hm.iloc[0] != '09:30':
            sess.append((day, g.contract.iloc[0], g.close.iloc[-1], False)); continue
        g = g.set_index('hm'); o0 = g.open.iloc[0]; cl = g.close.reindex(pd.Index(sorted(set(g.index) | set(prev.values()) | set(times)))).ffill()
        tp = (g.high + g.low + g.close) / 3; vw = ((tp * g.volume).cumsum() / g.volume.cumsum()).reindex(cl.index).ffill()
        rows[day] = dict(o0=o0, last=g.close.iloc[-1], con=g.contract.iloc[0], rec={t: dict(p=cl[prev[t]], fill=g.open[t] if t in g.index else cl[prev[t]], vwap=vw[prev[t]], move=abs(cl[prev[t]] / o0 - 1)) for t in times})
        sess.append((day, g.contract.iloc[0], g.close.iloc[-1], True))
    S = pd.DataFrame(sess, columns=['day', 'con', 'last', 'full']).set_index('day'); full = [x for x in S.index if S.full[x]]
    sig = pd.DataFrame({t: [rows[x]['rec'][t]['move'] for x in full] for t in times}, index=full).rolling(14).mean().shift(1); tr = []
    for day in full:
        if sig.loc[day].isna().any() or not (pd.Timestamp(lo) <= day <= pd.Timestamp(hi)): continue
        j = S.index.get_loc(day); pc = S['last'].iloc[j - 1] if (j > 0 and S.con.iloc[j - 1] == rows[day]['con']) else None
        o0 = rows[day]['o0']; top, bot = (max(o0, pc), min(o0, pc)) if pc is not None else (o0, o0); pos, ent = 0, None
        for t in times:
            r = rows[day]['rec'][t]; ub, lb, p = top * (1 + sig.loc[day, t]), bot * (1 - sig.loc[day, t]), r['p']
            if pos == 0: new = 1 if p > ub else (-1 if p < lb else 0)
            elif pos == 1: new = -1 if p < lb else (0 if p < max(ub, r['vwap']) else 1)
            else: new = 1 if p > ub else (0 if p > min(lb, r['vwap']) else -1)
            if new != pos:
                if pos != 0: tr.append((day, pos, ent[0], ent[1], r['fill']))
                if new != 0: ent = (t, r['fill'])
                pos = new
        if pos != 0: tr.append((day, pos, ent[0], ent[1], rows[day]['last']))
    return pd.DataFrame(tr, columns=['day', 'side', 'entry_t', 'entry', 'exit'])


def parity(T, T2):
    """Share of trades the two methods agree on (day, side, entry time, entry and exit price to a hundredth of a point), over their union."""
    a = set(zip(pd.to_datetime(T.day), T.side, T.entry_min.map(lambda m: f'{m // 60:02d}:{m % 60:02d}'), np.round(T.entry, 2), np.round(T.exit, 2)))
    b = set(zip(pd.to_datetime(T2.day), T2.side, T2.entry_t, np.round(T2.entry, 2), np.round(T2.exit, 2)))
    return dict(first=len(a), second=len(b), same=len(a & b), share=float(len(a & b) / max(1, len(a | b))))


def verdict(p_one, mean, ci_usd, ci_adr, hist_adr):
    if p_one <= ALPHA and mean > 0: return 'HELD UP ON ITS OWN'
    if ci_usd[1] < 0: return 'CLEARLY NEGATIVE'
    if ci_adr[1] < hist_adr: return 'WEAKER THAN ITS HISTORY'
    return 'NOT TOLD APART'


def race(x, n=RACE_N):
    """The 50K evaluation from every start day with n sessions ahead, in the real order: shares passed / failed / undecided, and the median sessions to pass."""
    x = np.asarray(x, float); r = [PR.run_path(x[i:i + n], 0.0, False) for i in range(len(x) - n + 1)]; o = np.array([k for k, _ in r]); u = np.array([k for _, k in r])
    return dict(starts=int(len(r)), passed=float((o == 1).mean()) if len(r) else None, failed=float((o == -1).mean()) if len(r) else None, undecided=float((o == 0).mean()) if len(r) else None,
                median_sessions_to_pass=float(np.median(u[o == 1])) if (o == 1).any() else None)


def conc(x):
    """Concentration of a session series: the best 5 and the best 1% as shares of the total, and the mean without the best 1%."""
    x = np.asarray(x, float); s = np.sort(x)[::-1]; k = max(1, len(x) // 100); tot = float(x.sum())
    return dict(best5_share=float(s[:5].sum() / tot) if tot != 0 else None, best1pct_n=int(k), best1pct_share=float(s[:k].sum() / tot) if tot != 0 else None, mean_without_best1pct=float(s[k:].mean()))


def tri(D, m):
    Z = D[m]; return [int(len(Z)), float(Z.net.mean()) if len(Z) else None, float((Z.pts / Z.adr).mean()) if len(Z) else None, float(Z.net.sum())]


def evaluate(root, T, D, sp, split, hist_adr):
    x = D.net.to_numpy(float); a = (D.pts / D.adr).dropna().to_numpy(float); t = QV.hac_mean_test(x); ta = QV.hac_mean_test(a); ci, cia = QV.block_ci(x, 0.90), QV.block_ci(a, 0.90)
    eq = np.cumsum(x); dd = float((np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max()); days = pd.DatetimeIndex(D.index); sealed = days < pd.Timestamp(split)
    r = dict(root=root, n_days=int(len(x)), mean=float(x.mean()), t=t['t'], p_one=t['p_one'], boot_p=QV.stationary_boot_p(x, reps=5000, seed=11), ci90=ci, se_usd=float(x.mean() / t['t']) if t['t'] else None, sd=float(x.std(ddof=1)),
             mean_adr=float(a.mean()), adr_t=ta['t'], adr_ci90=cia, adr_se=float(a.mean() / ta['t']) if ta['t'] else None, hist_adr=hist_adr, verdict=verdict(t['p_one'], float(x.mean()), ci, cia, hist_adr),
             total=float(x.sum()), sharpe_annual=float(x.mean() / x.std(ddof=1) * np.sqrt(252)), max_drawdown=dd, worst_day=float(x.min()), best_day=float(x.max()), up_days=float((x > 0).mean()), zero_days=float((x == 0).mean()),
             adr_quartiles=[float(q) for q in np.nanpercentile(D.adr.to_numpy(float), [0, 25, 50, 75, 100])], parts={'sealed year': tri(D, sealed), 'months after': tri(D, ~sealed)}, concentration=conc(x),
             by_quarter={str(k): [int(v.size), round(float(v.mean()), 2)] for k, v in D.net.groupby(days.to_period('Q'))})
    if len(T):
        w, l = T.pts[T.pts > 0], T.pts[T.pts <= 0]; first = T.sort_values(['day', 'entry_min']).groupby('day').first(); hold = (first.side * (D['last'].reindex(first.index) - first.entry)).to_numpy(float)
        r.update(trades=int(len(T)), trades_per_day=float(len(T) / len(x)), hit=float((T.pts > 0).mean()), avg_win_pts=float(w.mean()), avg_loss_pts=float(l.mean()), mean_pts_trade=float(T.pts.mean()),
                 net_usd_trade=float(T.pts.mean() * sp['usd'] - sp['cost']), long=dict(n=int((T.side > 0).sum()), pts=float(T.pts[T.side > 0].mean())), short=dict(n=int((T.side < 0).sum()), pts=float(T.pts[T.side < 0].mean())),
                 by_exit={k: [int(v.size), round(float(v.mean()), 2)] for k, v in T.groupby('why').pts}, ladder_mean_day={f'{c:g}': float((D.pts * sp['usd'] - c * D.trades).mean()) for c in sp['ladder']},
                 first_entry_held_to_close=dict(n=int(len(hold)), pts=float(hold.mean()), t=QV.hac_mean_test(hold)['t']))
    r['race_63'] = {f'{c} contract(s)': race(x * c) for c in (1, 2)}
    return r


def show(res, tag):
    for root in ROOTS:
        r = res[root]; p = r['parts']
        print(f"{tag} {root}: sessions {r['n_days']} | ${r['mean']:+.2f} a session after costs (t {r['t']:+.2f}, one-sided p {r['p_one']:.4f}, bootstrap p {r['boot_p']:.4f}, 90% interval {r['ci90'][0]:+.1f}..{r['ci90'][1]:+.1f}) "
              f"| ADR20 units {r['mean_adr']:+.4f} (t {r['adr_t']:+.2f}, 90% {r['adr_ci90'][0]:+.4f}..{r['adr_ci90'][1]:+.4f}; history {r['hist_adr']:+.4f}) | {r['verdict'] if root == 'NQ' else '(beside)'}")
        print(f"   total ${r['total']:+.0f} | Sharpe {r['sharpe_annual']:.2f} | sd ${r['sd']:.0f} | worst ${r['worst_day']:+.0f} best ${r['best_day']:+.0f} | deepest fall ${r['max_drawdown']:.0f} | up {r['up_days']:.0%} flat {r['zero_days']:.0%} | ADR20 min / quartiles / max {' / '.join(f'{q:.0f}' for q in r['adr_quartiles'])}")
        print('   parts [n, $ a session, ADR20 a session, total $]: ' + ' | '.join(f"{k} {v[0]}, {v[1]:+.2f}, {v[2]:+.4f}, {v[3]:+.0f}" for k, v in p.items() if v[0]))
        if 'trades' in r:
            print(f"   trades {r['trades']} ({r['trades_per_day']:.2f} a session), wins {r['hit']:.0%}, avg win {r['avg_win_pts']:+.1f} / loss {r['avg_loss_pts']:+.1f} pts, {r['mean_pts_trade']:+.2f} pts a trade (${r['net_usd_trade']:+.2f} net) | long {r['long']['n']} {r['long']['pts']:+.2f} short {r['short']['n']} {r['short']['pts']:+.2f} "
                  f"| ended {r['by_exit']} | cost ladder {r['ladder_mean_day']} | first entry held to the close, no stop: {r['first_entry_held_to_close']['pts']:+.2f} pts (t {r['first_entry_held_to_close']['t']:+.2f})")
        c = r['concentration']; print(f"   best 5 sessions = {c['best5_share']:.0%} of the total, best 1% ({c['best1pct_n']}) = {c['best1pct_share']:.0%}; without the best 1%: ${c['mean_without_best1pct']:+.2f} a session | by quarter {r['by_quarter']}")
        print('   evaluation race, every start day, 63 sessions, real order: ' + ' | '.join(f"{k}: pass {v['passed']:.0%} fail {v['failed']:.0%} undecided {v['undecided']:.0%} (median {v['median_sessions_to_pass']} sessions to pass, {v['starts']} starts)" for k, v in r['race_63'].items() if v['starts']), flush=True)


def build(warm, lo, hi, held, split):
    H = hist(); res, keep = {}, {}
    for root in ROOTS:
        T, D, sp, data = book(root, warm, lo, hi, held); res[root] = evaluate(root, T, D, sp, split, float(H[root]['mean_adr_day'])); res[root]['data'] = data
        res[root]['second_method'] = parity(T, second_method(root, warm, lo, hi, held)); keep[root] = (T, D)
    return res, keep


def odds(se, truths):
    """Chance of HELD UP (one-sided 0.05) for each true mean, normal approximation."""
    cdf = lambda v: 0.5 * (1 + erf(v / sqrt(2))); return {f'{m:g}': float(1 - cdf(1.6449 - m / se)) for m in truths}      # noqa: E731


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def check():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt'); ok = True
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(dict(family=FAMILY, dataWindow=f'{CHECK_WIN[0]}..{CHECK_WIN[1]} NQ + ES stitched 1-min bars (old data already read; end-to-end check of the held-back code path)', kind='EXPLORE', tests=0,
                                              label="Row 502 check (cv-111): the held-back code path end to end on old data, equality with row 500's saved trades and with the second method", script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                                              ref=f'{FAMILY}_check1', notes={'equality_check': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True); res, keep = build(CHECK_WARM, *CHECK_WIN, held=False, split=CHECK_SPLIT)
    for root in ROOTS:
        T, D = keep[root]; A = pd.read_parquet(os.path.join(NB.OUT, f'trades_{root}.parquet')); A = A[(A.day >= CHECK_WIN[0]) & (A.day <= CHECK_WIN[1])]; B = pd.read_parquet(os.path.join(NB.OUT, f'daily_{root}.parquet'))
        B = B[(B.index >= CHECK_WIN[0]) & (B.index <= CHECK_WIN[1])]; k = ['day', 'side', 'entry_min', 'exit_min', 'why']; M = A.merge(T, on=k, how='outer', suffixes=('_s', '_w'), indicator=True)
        same = bool(len(A) == len(T) and (M._merge == 'both').all() and np.allclose(M.entry_s, M.entry_w) and np.allclose(M.exit_s, M.exit_w) and np.allclose(M.pts_s, M.pts_w)); ok &= same
        print(f"{root}: trades {len(T)}, row 500's saved trades in the window {len(A)}, every trade equal: {same}")
        same = bool(len(B) == len(D) and (B.index == D.index).all() and np.allclose(B.net.to_numpy(), D.net.to_numpy())); ok &= same; print(f"{root}: tested sessions {len(D)}, saved {len(B)}, every session's dollars equal: {same}")
        s = res[root]['second_method']; same = s['share'] == 1.0 and s['first'] == len(T); ok &= same; print(f"{root}: second method (other bar store, wall-clock walk): {s['same']} of {s['first']} / {s['second']} trades the same: {same}")
    show(res, 'old data ' + CHECK_WIN[0] + '..' + CHECK_WIN[1]); r = res['NQ']; H = hist()['NQ']; n_held = len(pd.bdate_range(*HELD)); k = sqrt(r['n_days'] / n_held); se_a = r['adr_se'] * k; ha = float(H['mean_adr_day'])
    sd_h = float(H['mean_adr_day']) / float(H['adr_t']) * sqrt(H['n_days']); se_h = sd_h / sqrt(n_held); o1, o2 = odds(se_a, (ha, ha / 2, 0.0)), odds(se_h, (ha, ha / 2, 0.0))
    print(f"weekdays: check window {len(pd.bdate_range(*CHECK_WIN))}, held-back window {n_held} | expected standard error of the ADR20 mean on the held-back window: {se_a:.4f} from this window's spread, {se_h:.4f} from all of row 500's years")
    print('chance of HELD UP if the true edge is as measured / half / none: ' + ' / '.join(f'{v:.0%}' for v in o1.values()) + ' (this window\'s spread); ' + ' / '.join(f'{v:.0%}' for v in o2.values()) + " (row 500's spread)")
    print('check', 'PASSED on old data (the figures above are years already read, not the held-back months)' if ok else 'FAILED', flush=True)
    if ok: open(CHECK, 'w').write(jd(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), n=int(r['n_days']), se_adr_expected=[se_a, se_h], odds_held_up=[o1, o2])))
    sys.exit(0 if ok else 1)


def run(user_go):
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); mk = os.path.join(OUT, 'look_held.txt')
    if os.path.exists(rp): sys.exit('refused: the held-back months were already opened for this rule (' + rp + ')')
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    ok = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if ok.get('hash') != file_hash(): sys.exit('refused: run the separate `check` stage on this exact code first (cv-111)')
    if os.path.exists(mk):
        print('resuming under', open(mk).read().strip(), flush=True)             # spent, crashed before a result was saved: no second look
    else:
        notes = {'user_go': user_go, 'code_sha256': file_hash(), 'rule': 'row 500 unchanged; counted: NQ mean net dollars a session on 1 MNQ, one-sided', 'alpha': ALPHA}
        a = log_look(dict(family=FAMILY, dataWindow=f'{SEALED[0]}..{SEALED[1]} NQ + ES stitched 1-min bars', kind='SEALED', tests=1, label='Row 502: the noise-band whole-day trend rule (row 500, unchanged) on the held-back year; NQ on 1 MNQ counted, ES beside',
                          script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_sealed', notes=notes))
        b = log_look(dict(family=FAMILY, dataWindow=f'{SPLIT}..{HELD[1]} NQ + ES stitched 1-min bars (the months after the sealed year)', kind='EXPLORE', tests=0, label='Row 502: the same look, the months after the sealed year (read together with it, one result)',
                          script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_post_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n'); print(open(mk).read().strip(), flush=True)
    res, keep = build(WARM, *HELD, held=True, split=SPLIT); res.update(user_go=user_go, code_sha256=file_hash(), window=HELD, looks=open(mk).read().strip(), at=pd.Timestamp.now().isoformat(), check=ok)
    for root in ROOTS:
        keep[root][0].to_parquet(os.path.join(OUT, f'trades_{root}.parquet')); keep[root][1].to_parquet(os.path.join(OUT, f'sessions_{root}.parquet'))
    open(rp, 'w').write(jd(res))
    for root in ROOTS:
        s = res[root]['second_method']; print(f"{root}: data {res[root]['data']} | second method: {s['same']} of {s['first']} / {s['second']} trades the same ({s['share']:.2%})")
    show(res, 'HELD-BACK ' + HELD[0] + '..' + HELD[1])


def selftest():
    res = []; ha = 0.037
    res.append(('verdict: p at or under 0.05 with a positive mean = held up', verdict(0.03, 20.0, [2.0, 60.0], [0.001, 0.08], ha) == 'HELD UP ON ITS OWN'))
    res.append(('verdict: a small p with a negative mean is not held up', verdict(0.03, -5.0, [-20.0, 9.0], [-0.02, 0.05], ha) == 'NOT TOLD APART'))
    res.append(('verdict: dollar interval wholly below zero = clearly negative', verdict(0.99, -30.0, [-70.0, -5.0], [-0.09, -0.01], ha) == 'CLEARLY NEGATIVE'))
    res.append(('verdict: ADR interval wholly below history = weaker', verdict(0.40, 3.0, [-20.0, 25.0], [-0.03, 0.03], ha) == 'WEAKER THAN ITS HISTORY'))
    res.append(('verdict: interval holds zero and history = not told apart', verdict(0.20, 15.0, [-10.0, 50.0], [-0.01, 0.06], ha) == 'NOT TOLD APART'))
    r = race([1600.0, 1600.0, -100.0, -2100.0, 10.0], n=3); res.append(('race: 3-session windows in real order: pass, fail, undecided counted', r['starts'] == 3 and abs(r['passed'] - 1 / 3) < 1e-9 and abs(r['failed'] - 2 / 3) < 1e-9 and r['median_sessions_to_pass'] == 2.0))
    r = race([100.0] * 5, n=3); res.append(('race: neither line reached = undecided', r['undecided'] == 1.0 and r['median_sessions_to_pass'] is None))
    x = np.r_[np.full(199, 1.0), 801.0]; c = conc(x); res.append(('concentration: best 1% of 200 sessions = 2 sessions', c['best1pct_n'] == 2 and abs(c['best1pct_share'] - 802 / 1000) < 1e-9 and abs(c['mean_without_best1pct'] - 1.0) < 1e-9))
    D = pd.DataFrame({'pts': [10.0, -5.0, 20.0], 'adr': [100.0, 100.0, 200.0], 'net': [18.0, -12.0, 38.0]}, index=pd.to_datetime(['2026-06-12', '2026-06-15', '2026-09-01'])); m = D.index < pd.Timestamp(SPLIT)
    a, b = tri(D, m), tri(D, ~m); res.append(('the two parts split at 2026-06-15', a[0] == 1 and b[0] == 2 and abs(b[1] - 13.0) < 1e-9 and abs(b[2] - 0.025) < 1e-9 and abs(a[3] - 18.0) < 1e-9))
    T = pd.DataFrame(dict(day=pd.to_datetime(['2025-06-02', '2025-06-03']), side=[1, -1], entry_min=[600, 690], entry=[100.004, 200.0], exit=[110.0, 190.0]))
    T2 = pd.DataFrame(dict(day=pd.to_datetime(['2025-06-02', '2025-06-03']), side=[1, -1], entry_t=['10:00', '11:30'], entry=[100.0, 200.0], exit=[110.0, 191.0])); p = parity(T, T2)
    res.append(('parity: a trade with a different exit price is not the same trade', p['same'] == 1 and abs(p['share'] - 1 / 3) < 1e-9))
    o = odds(0.0155, (0.037, 0.0)); res.append(('odds: with no edge the chance of HELD UP is 5%', abs(o['0'] - 0.05) < 2e-3 and 0.5 < o['0.037'] < 0.95))
    for nm, fn in (('bars after 2025-05-16 are refused outside the spend', lambda: guard('2025-03-03', '2025-05-17', False)), ('a window past the pinned end is refused even in the spend', lambda: guard('2025-03-03', '2026-12-14', True))):
        try: fn(); res.append((nm, False))
        except AssertionError: res.append((nm, True))
    res.append(('old data passes the guard', guard(CHECK_WARM, CHECK_WIN[1], False)[1] == pd.Timestamp(NB.HI)))
    for name, okk in res: print('ok  ' if okk else 'FAIL', name)
    print(f'{sum(okk for _, okk in res)} of {len(res)}'); sys.exit(0 if all(okk for _, okk in res) else 1)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'check', 'run']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    {'selftest': selftest, 'check': check, 'run': lambda: run(a.user_go)}[a.stage]()


if __name__ == '__main__':
    main()
