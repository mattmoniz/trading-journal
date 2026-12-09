"""Register row 414: THE KIND OF DAY. Prereg docs/BREADTH_DAY_TYPE_PREREG_20261209.md; family breadth_day_type_20261209.
The user 2026-12-09: 'I'm talking about the full day and analyzing it against patterns in the full day'. Neon J273's first-ranked test.

At 10:30 ET (data through the 10:29 bar), does a BROAD first hour in the stock-market statistics say what the REST of the day does,
beyond what NQ's own first hour and the VIX already say? One row a day. One frozen score, no search:
  a  TICK persistence   share of first-hour minutes with the NYSE TICK on the side of NQ's first-hour move (zero-anchored)
  b  participation      the advance-decline line's change since the open (all Nasdaq issues), signed with the move
  c  volume             minus the mean log TRIN (NYSE), signed with the move (+ = volume flowing with it)
  d  small caps join    the Russell's first-hour move over its own ADR20, signed with the move
  B  = the average of each component's rank among its own prior 252 sessions (at least 60); 0 = narrow, 1 = broad
Outcomes, 10:30 open -> 15:59 close:  E1 size = log(range / ADR20); E2 follow-through = the move in the first hour's direction / ADR20;
E3 one-wayness = abs(move) / range.  Controls = NQ's own first hour (move, range, straightness, net buying), yesterday's range, VIX.
Stages
  build   outcome-blind: the 10:30 table of score + controls (no bar from 10:30 on is read); prints coverage
  run     THE one pass 2016-10-03..2025-05-16 (logs its look first): the three tests, Holm, halves, placebo, thirds, money, and the
          same question at every half hour 10:00..14:30 (description)
Statistics from scripts/quant/validate.py (Holm, Newey-West). NQ loader = breadth_xray (hr-022).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_day_type.py build|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402
import breadth_xray as X  # noqa: E402
sys.path.insert(0, os.path.join(BF.REPO, 'scripts', 'quant')); sys.path.insert(0, os.path.join(BF.REPO, 'scripts'))
import validate as V  # noqa: E402

REPO = BF.REPO; OUTD = os.path.join(BF.BD, 'day_type'); FAMILY, PREREG = 'breadth_day_type_20261209', 'docs/BREADTH_DAY_TYPE_PREREG_20261209.md'
RES = os.path.join(OUTD, 'result.json')
T0, CLOCKS, OPEN, LAST = 630, list(range(600, 871, 30)), 570, 959          # 10:30 = the registered decision time; 10:00..14:30 = description
RANK_WIN, RANK_MIN, HAC_LAG, HALF = 252, 60, 10, '2021-01-01'
COMP = ['a_tick', 'b_ad', 'c_trin', 'd_rty']; CONTROLS = ['m1', 'r1', 'er1', 'dsh', 'prev_rng', 'vix']; ENDPOINTS = ('E1', 'E2', 'E3')
NPERM, SEED, USD_PT, COST, MIN_PRESENT = 1000, 20261214, 2.0, 4.0, 0.8
HURDLE_R2, HURDLE_ADR = 0.01, 0.03                                       # E1 / E3: 1% of variance beyond the controls; E2: 0.03 x ADR20 a trade in the top third


def log_look(tests, label):
    payload = {'family': FAMILY, 'dataWindow': '2016-10-03..2025-05-16 NQ / RTY cash session one-minute bars + breadth minutes + daily VIX', 'kind': 'EXPLORE', 'tests': tests, 'label': label,
               'script': 'scripts/edge_plan/breadth_day_type.py', 'prereg': PREREG, 'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def load(last_clock=LAST):
    """Wide tables (session x clock minute), every source cut to clock <= last_clock BEFORE anything is computed (build passes T0 - 1,
    so it cannot see a bar from 10:30 on). Full cash sessions on one contract only."""
    raw = X.nq_raw(extra=('volume', 'bid_volume', 'ask_volume')); st, L = X.nq_minutes(raw), X.session_levels(raw)
    st = st[st.close_clock == 960]; st = st[st.groupby('trade_date').clock.transform('size') == 390]; st = st[st.clock <= last_clock]
    D = {c: st.pivot(index='trade_date', columns='clock', values=c) for c in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')}
    days, cols = D['close'].index, D['close'].columns; D['adr'] = L.adr20.reindex(days); D['prev_rng'] = (L.rth_hi - L.rth_lo).shift(1).reindex(days) / D['adr']
    for key, sym, col in (('tick', 'TICK-NYSE', 'mean'), ('ad', 'NISS-NASDAQ', 'last'), ('trin', 'TRIN-NYSE', 'last')):
        d = BF.load_minutes(sym, [col]); d = d[d.clock <= last_clock]; D[key] = d.pivot_table(index='trade_date', columns='clock', values=col, aggfunc='first').reindex(index=days, columns=cols)
    r = pd.read_parquet(os.path.join(BF.SM, 'stitched_1m_RTY.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'])
    et = r.index.tz_convert('America/New_York').tz_localize(None); r = r.assign(minute_et=et, clock=et.hour * 60 + et.minute); r['trade_date'] = pd.to_datetime(r['trade_date'])
    r = BF.cash_rth(r[(r.trade_date >= BF.START) & (r.minute_et <= BF.END)]); r = r[r.contract == r.groupby('trade_date').contract.transform('first')]
    g = r.groupby('trade_date'); D['rty_adr'] = (g.high.max() - g.low.min()).rolling(20, min_periods=10).mean().shift(1).reindex(days)      # prior sessions only
    r = r[r.clock <= last_clock]; D['rty_open'] = r.pivot(index='trade_date', columns='clock', values='open').reindex(index=days, columns=cols)
    D['rty_close'] = r.pivot(index='trade_date', columns='clock', values='close').reindex(index=days, columns=cols)
    from ml_meta_labeling.db import get_connection
    c = get_connection(); v = pd.read_sql("SELECT trade_date, close::float AS close FROM iv_daily_history WHERE symbol = 'VIX' AND close > 0 ORDER BY trade_date", c); c.close()
    v.index = pd.to_datetime(v.trade_date); v = v.close[~v.index.duplicated()]; D['vix'] = pd.Series(v.reindex(v.index.union(days)).ffill().shift(1).reindex(days), index=days)   # the PRIOR close
    return D


def causal_rank(x):
    """Share of the prior RANK_WIN sessions' values below this one (ties count half); NaN until RANK_MIN are available."""
    v = np.asarray(x, float); out = np.full(len(v), np.nan)
    for i in range(len(v)):
        w = v[max(0, i - RANK_WIN):i]; w = w[~np.isnan(w)]
        if len(w) >= RANK_MIN and v[i] == v[i]:
            out[i] = (w < v[i]).mean() + 0.5 * (w == v[i]).mean()
    return out


def features(D, T):
    """OUTCOME-BLIND: minutes OPEN .. T-1 only. One row per session."""
    pre = [c for c in D['close'].columns if c < T]; A = D['adr']; O, P = D['open'][OPEN], D['close'][T - 1]; s = np.sign(P - O).where(lambda v: v != 0)
    F = pd.DataFrame({'s': s, 'adr': A, 'm1': (P - O).abs() / A, 'r1': (D['high'][pre].max(axis=1) - D['low'][pre].min(axis=1)) / A})
    path = D['close'][pre].diff(axis=1).abs().sum(axis=1) + (D['close'][OPEN] - O).abs(); F['er1'] = ((P - O).abs() / path).where(path > 0)
    F['dsh'] = s * (D['ask_volume'][pre].sum(axis=1) - D['bid_volume'][pre].sum(axis=1)) / D['volume'][pre].sum(axis=1).clip(lower=1); F['prev_rng'] = D['prev_rng']; F['vix'] = D['vix']
    tk, ad, tr = D['tick'][pre], D['ad'][pre], D['trin'][pre]
    F['a_tick'] = ((np.sign(tk).mul(s, axis=0) > 0).sum(axis=1) / tk.notna().sum(axis=1).clip(lower=1)).where((tk.notna().mean(axis=1) >= MIN_PRESENT) & s.notna())
    F['b_ad'] = (s * (ad.ffill(axis=1).iloc[:, -1] - ad.bfill(axis=1).iloc[:, 0])).where(ad.notna().mean(axis=1) >= MIN_PRESENT)
    F['c_trin'] = (-s * tr.mean(axis=1)).where(tr.notna().mean(axis=1) >= MIN_PRESENT)
    F['d_rty'] = s * (D['rty_close'][T - 1] - D['rty_open'][OPEN]) / D['rty_adr']
    for c in COMP:
        F[f'k_{c}'] = causal_rank(F[c])
    F['B'] = F[[f'k_{c}' for c in COMP]].mean(axis=1, skipna=False); F['B3'] = F[[f'k_{c}' for c in COMP[:3]]].mean(axis=1, skipna=False)   # B3 = without the Russell (sensitivity)
    F['B_rank'] = causal_rank(F['B']); return F


def outcomes(D, T):
    """READS OUTCOMES: the T open .. the 15:59 close."""
    post = [c for c in D['close'].columns if c >= T]; A = D['adr']; s = np.sign(D['close'][T - 1] - D['open'][OPEN]); e, C = D['open'][T], D['close'][LAST]
    rr = D['high'][post].max(axis=1) - D['low'][post].min(axis=1)
    return pd.DataFrame({'E1': np.log((rr / A).clip(lower=1e-6)), 'E2': s * (C - e) / A, 'E3': ((C - e).abs() / rr).where(rr > 0), 'usd': s * (C - e) * USD_PT - COST})


def _resid(y, C):
    b, *_ = np.linalg.lstsq(C, y, rcond=None); return y - C @ b


def test(F, y, x='B', m=None, controls=True):
    """Slope of outcome y on the score after NQ's own state and the VIX (Frisch-Waugh). p: one-sided Newey-West test that the
    residual covariance is above zero (validate.hac_mean_test, lag 10). inc_r2 = share of the outcome's remaining variance explained."""
    D = F if m is None else F[m]; D = D.dropna(subset=[x, y] + CONTROLS)
    if len(D) < 150:
        return dict(n=len(D), beta=np.nan, t=np.nan, p=np.nan, inc_r2=np.nan)
    C = np.column_stack([np.ones(len(D))] + ([D[c].to_numpy(float) for c in CONTROLS] if controls else [])); yt, xt = _resid(D[y].to_numpy(float), C), _resid(D[x].to_numpy(float), C)
    b = float(xt @ yt / (xt @ xt)); h = V.hac_mean_test(xt * yt, lag=HAC_LAG)
    return dict(n=len(D), beta=b, t=h['t'], p=h['p_one'], inc_r2=float(b * b * (xt @ xt) / (yt @ yt)), y_sd=float(D[y].std()))


def placebo(F, y, rng, x='B'):
    """The score from a DIFFERENT session (sessions permuted inside 20-session blocks), the day's own controls and outcome kept."""
    D = F.dropna(subset=[x, y] + CONTROLS); C = np.column_stack([np.ones(len(D))] + [D[c].to_numpy(float) for c in CONTROLS]); yt = _resid(D[y].to_numpy(float), C); xv = D[x].to_numpy(float); n = len(D); out = np.empty(NPERM)
    for k in range(NPERM):
        idx = np.concatenate([i + rng.permutation(min(20, n - i)) for i in range(0, n, 20)]); xt = _resid(xv[idx], C); out[k] = V.hac_mean_test(xt * yt, lag=HAC_LAG)['t']
    return out


def thirds(F):
    """By the score's rank among its own prior 252 values (causal): the outcomes, and one MNQ in the first hour's direction 10:30 -> 15:59."""
    out = {}
    for name, m in (('top', F.B_rank >= 2 / 3), ('middle', (F.B_rank > 1 / 3) & (F.B_rank < 2 / 3)), ('bottom', F.B_rank <= 1 / 3)):
        T = F[m].dropna(subset=['E2']); h = V.hac_mean_test(T.usd.to_numpy(), lag=5) if len(T) > 30 else dict(t=np.nan)
        out[name] = dict(n=len(T), range_adr=float(np.exp(T.E1).mean()), follow_adr=float(T.E2.mean()), one_way=float(T.E3.mean()), usd=float(T.usd.mean()), usd_t=float(h['t']), win=float((T.usd > 0).mean()),
                         usd_total=float(T.usd.sum()), usd_without_top5=float(T.usd.sum() - T.usd.nlargest(5).sum()), adr=float(T.adr.mean()))
    return out


def build():
    D = load(T0 - 1); assert max(D['close'].columns) == T0 - 1; F = features(D, T0); os.makedirs(OUTD, exist_ok=True); F.to_parquet(os.path.join(OUTD, 'features_1030.parquet'))
    ok = F.dropna(subset=['B'] + CONTROLS); ok3 = F.dropna(subset=['B3'] + CONTROLS)
    print(json.dumps(dict(sessions=len(F), with_score=len(ok), first=str(ok.index.min())[:10], last=str(ok.index.max())[:10], without_russell=len(ok3), first_without_russell=str(ok3.index.min())[:10],
                          missing={c: int(F[c].isna().sum()) for c in COMP + CONTROLS}, score_mean=float(ok.B.mean()), score_sd=float(ok.B.std()),
                          component_rank_correlations={f'{a}~{b}': round(float(ok[f'k_{a}'].corr(ok[f'k_{b}'])), 3) for i, a in enumerate(COMP) for b in COMP[i + 1:]},
                          score_vs_controls={c: round(float(ok.B.corr(ok[c])), 3) for c in CONTROLS}, note='no bar from 10:30 on was loaded'), indent=1))


def run():
    if os.path.exists(RES):
        sys.exit(f'already run: {RES} exists')
    look = log_look(len(ENDPOINTS), 'The kind of day: the 10:30 broad-first-hour score against the rest of the day (size, follow-through, one-wayness); one pass'); D = load()
    F = features(D, T0).join(outcomes(D, T0)); saved = pd.read_parquet(os.path.join(OUTD, 'features_1030.parquet'))
    assert np.allclose(F.B.to_numpy(), saved.B.to_numpy(), equal_nan=True), 'the score changed when the afternoon was loaded: lookahead'
    out = dict(look=look, sessions=int(F.dropna(subset=['B', 'E2'] + CONTROLS).shape[0])); rng = np.random.default_rng(SEED); a = F.index < pd.Timestamp(HALF); R = {}
    for e in ENDPOINTS:
        r = test(F, e); pl = placebo(F, e, rng); r.update(t_first_half=test(F, e, m=a)['t'], t_second_half=test(F, e, m=~a)['t'], placebo_p=float((1 + (pl >= r['t']).sum()) / (NPERM + 1)), placebo_mean_t=float(pl.mean()),
                                                         raw_t=test(F, e, controls=False)['t'], without_russell=test(F, e, x='B3'), components={c: test(F, e, x=f'k_{c}')['t'] for c in COMP}); R[e] = r
    adj = V.holm([R[e]['p'] for e in ENDPOINTS]); th = thirds(F); out['thirds'] = th
    for e, pa in zip(ENDPOINTS, adj):
        r = R[e]; stat = pa < 0.05 and r['t_first_half'] > 0 and r['t_second_half'] > 0 and r['placebo_p'] < 0.05
        money = (r['inc_r2'] >= HURDLE_R2) if e != 'E2' else (th['top']['follow_adr'] >= HURDLE_ADR and th['top']['usd'] > 0 and th['top']['usd_t'] >= 2)
        r.update(holm_p=float(pa), statistic=bool(stat), hurdle=bool(money), verdict='SHOWN' if stat and money else ('STATISTIC SHOWN, TOO SMALL TO USE' if stat else ('LEAN' if r['t'] >= 1.3 else 'NOT SHOWN')))
    out['tests'] = R; print('TESTS', json.dumps(R, indent=1, default=float)); print('THIRDS', json.dumps(th, indent=1, default=float))
    # what the first hour looked like before a one-way rest of day against a rotating one (description)
    q = F.dropna(subset=['E3', 'B']); hi, lo = q[q.E3 >= q.E3.quantile(2 / 3)], q[q.E3 <= q.E3.quantile(1 / 3)]
    out['first_hour_before'] = {c: dict(one_way_rest=float(hi[c].mean()), rotating_rest=float(lo[c].mean())) for c in COMP + ['B', 'm1', 'r1', 'er1', 'dsh', 'vix']}
    # the same question at every half hour (description): how much the score adds to NQ's own state so far
    by = {}
    for T in CLOCKS:
        G = features(D, T).join(outcomes(D, T)); by[str(T)] = {e: {k: test(G, e)[k] for k in ('n', 't', 'inc_r2', 'beta')} for e in ENDPOINTS}
        by[str(T)]['nq_only_r2'] = {e: _r2(G, e) for e in ENDPOINTS}
    out['by_clock'] = by; print('BY CLOCK', json.dumps({T: {e: (round(v[e]['t'], 2), round(100 * v[e]['inc_r2'], 2)) for e in ENDPOINTS} for T, v in by.items()}))
    # the rest-of-day path by third of the 10:30 score (for the picture): NQ's move in the first hour's direction from the 10:30 open, in ADR20
    post = [c for c in D['close'].columns if c >= T0]; s = F.s; P = (D['close'][post].sub(D['open'][T0], axis=0)).mul(s, axis=0).div(D['adr'], axis=0)
    out['paths'] = {name: P[m.reindex(P.index).fillna(False)].mean().iloc[::5].round(5).tolist() for name, m in (('top', F.B_rank >= 2 / 3), ('middle', (F.B_rank > 1 / 3) & (F.B_rank < 2 / 3)), ('bottom', F.B_rank <= 1 / 3))}
    out['path_clocks'] = post[::5]; json.dump(out, open(RES, 'w'), indent=1, default=float); F.to_parquet(os.path.join(OUTD, 'days_1030.parquet'))


def _r2(G, e):
    """How much of the outcome NQ's own state and the VIX explain on their own (the baseline the score has to add to)."""
    D = G.dropna(subset=['B', e] + CONTROLS); C = np.column_stack([np.ones(len(D))] + [D[c].to_numpy(float) for c in CONTROLS]); y = D[e].to_numpy(float); r = _resid(y, C)
    return float(1 - (r @ r) / ((y - y.mean()) @ (y - y.mean())))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'build':
        build()
    elif cmd == 'run':
        run()
    else:
        sys.exit(__doc__)
