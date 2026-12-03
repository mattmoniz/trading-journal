"""Row 259: intraday momentum on big days (prereg docs/INTRADAY_MOMENTUM_BIG_DAYS_PREREG_20261203.md, FROZEN before any outcome).

G = sign(log P(10:00, D) - log P(16:00, D-1)); B = sign(log P(15:30, D) - log P(16:00, D-1)); trade 15:30 -> 16:00 ET, 1 MNQ.
BIG = today's 09:30-15:29 realized 1-minute volatility ranks in the top third of the prior 60 eligible sessions (>= 40).
Stages (each logs its own ledger look BEFORE reading outcomes, hr-023):
  --stage screen   LOOK 1, 2016-09-09..2022-12-30, Holm m=2 at 0.10 + placebo p95 + ES gross > 0
  --stage confirm  LOOK 2, 2023-01-03..2025-05-16, screen survivors only (refuses without the screen JSON), Holm at 0.05 + ES gross > 0
  --stage recent   descriptive 2026-06-15..2026-11-30 (after confirm). The sealed year 2025-05-17..2026-06-14 is never read here.
  --selftest       synthetic checks (no real outcomes, no look).
Output: scratch/edge_plan/intraday_momentum_<stage>.json"""
import argparse, json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model'); OUTD = os.path.join(ROOT, 'scratch', 'edge_plan'); os.makedirs(OUTD, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model'))
ET = 'America/New_York'
PRERREG = 'docs/INTRADAY_MOMENTUM_BIG_DAYS_PREREG_20261203.md'
FAMILY = 'intraday_momentum_20261203'
WINDOWS = {'screen': ('2016-09-09', '2022-12-30'), 'confirm': ('2023-01-03', '2025-05-16'), 'recent': ('2026-06-15', '2026-11-30')}
SEALED = ('2025-05-17', '2026-06-14')
TICK = 0.25; MNQ_PT = 2.0; COMM = 2.0; MES_COMM_PT = 0.4
REF, MIN_REF, TOP = 60, 40, 2 / 3
M = lambda h, mi: h * 60 + mi


def rth_frame(root, stitched_dir=None, max_date=None):
    """stitched_dir / max_date (2026-12-03, busy-down confirmation, J215): read another stitched series and load ONLY trade dates <= max_date
    (parquet filter: later dates, e.g. the sealed year, are never loaded). Defaults = row 259's behavior unchanged."""
    filt = [('trade_date', '<=', pd.Timestamp(max_date))] if max_date is not None else None
    d = pd.read_parquet(os.path.join(stitched_dir or SM, f'stitched_1m_{root}.parquet'), columns=['open', 'high', 'low', 'close', 'contract', 'trade_date', 'roll'],
                        filters=filt)
    et = d.index.tz_convert(ET); mins = et.hour * 60 + et.minute
    keep = (mins >= M(9, 25)) & (mins <= M(16, 2))
    d = d[keep].copy(); d['m'] = np.asarray(mins[keep]); d['day'] = et[keep].tz_localize(None).normalize()
    return d[d['day'] == d['trade_date']]          # RTH bars belong to their own ET date


def _last_close(d, t):   # price at T = close of the last bar stamped in [T-5, T-1]
    s = d[(d['m'] >= t - 5) & (d['m'] <= t - 1)]
    g = s.groupby('day').last(); return g['close'], g['contract']


def _first_open(d, t, width=2):
    s = d[(d['m'] >= t) & (d['m'] <= t + width)]
    g = s.groupby('day').first(); return g['open'], g['contract']


def day_table(root, stitched_dir=None, max_date=None, strict=False):
    """strict (busy-down confirmation, J215 edit 2): also require >= 300 morning bars (09:30..15:29), a 15:59 bar, the stress fills, and a
    front that is not thin (roll calendar thin_front, read from stitched_dir). Default False = row 259 unchanged."""
    d = rth_frame(root, stitched_dir, max_date)
    p10, _ = _last_close(d, M(10, 0)); p1530, c1530 = _last_close(d, M(15, 30)); p16, c16 = _last_close(d, M(16, 0))
    e_r, ce = _first_open(d, M(15, 30)); x_r, cx = _first_open(d, M(16, 0))
    e_s, _ = _first_open(d, M(15, 31), 1); x_s, _ = _first_open(d, M(16, 1), 1)
    w = d[(d['m'] >= M(9, 30)) & (d['m'] <= M(15, 29))].copy()
    w['lr'] = np.log(w['close']).groupby(w['day']).diff()
    act = np.sqrt((w['lr'] ** 2).groupby(w['day']).sum())
    r = d[(d['m'] >= M(9, 30)) & (d['m'] <= M(15, 59))].groupby('day').agg(hi=('high', 'max'), lo=('low', 'min'))
    roll = d.groupby('day')['roll'].max()
    T = pd.DataFrame({'p10': p10, 'p1530': p1530, 'c1530': c1530, 'p16': p16, 'c16': c16, 'e_r': e_r, 'ce': ce, 'x_r': x_r, 'cx': cx,
                      'e_s': e_s, 'x_s': x_s, 'act': act, 'rng': r['hi'] - r['lo'], 'roll': roll}).sort_index()
    T['p16_prev'] = T['p16'].shift(1); T['c16_prev'] = T['c16'].shift(1)
    T['adr20'] = T['rng'].shift(1).rolling(20, min_periods=15).mean()
    ok = (T[['p10', 'p1530', 'e_r', 'x_r', 'p16_prev', 'act']].notna().all(axis=1) & ~T['roll'].astype(bool)
          & (T['c16_prev'] == T['c1530']) & (T['ce'] == T['c1530']) & (T['cx'] == T['c1530']))
    if strict:
        nmorn = w.groupby('day').size().reindex(T.index).fillna(0)
        has1559 = d[d['m'] == M(15, 59)].groupby('day').size().reindex(T.index).fillna(0) > 0
        cal = pd.read_parquet(os.path.join(stitched_dir or SM, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front'])
        thin = cal.assign(trade_date=pd.to_datetime(cal.trade_date)).set_index('trade_date')['thin_front'].reindex(T.index).fillna(True).astype(bool)
        ok = ok & (nmorn >= 300) & has1559 & T['e_s'].notna() & T['x_s'].notna() & ~thin
        T['hi_1530_1559'] = d[(d['m'] >= M(15, 30)) & (d['m'] <= M(15, 59))].groupby('day')['high'].max().reindex(T.index)
    T = T[ok].copy()
    a = T['act'].to_numpy(); rank = np.full(len(a), np.nan)
    for i in range(len(a)):
        ref = a[max(0, i - REF):i]
        if len(ref) >= MIN_REF: rank[i] = float(np.sum(ref < a[i]) / len(ref))
    T['rank'] = rank; T['big'] = T['rank'] >= TOP
    T['G'] = np.sign(np.log(T['p10']) - np.log(T['p16_prev'])); T['B'] = np.sign(np.log(T['p1530']) - np.log(T['p16_prev']))
    return T


def trades(T, sig, root):
    t = T[(T[sig] != 0) & T['rank'].notna()].copy(); s = t[sig]
    t['gross_pt'] = (t['x_r'] - t['e_r']) * s
    t['gross_s_pt'] = (t['x_s'] - t['e_s']) * s
    if root == 'NQ':
        t['net'] = t['gross_pt'] * MNQ_PT - 2 * TICK * MNQ_PT - COMM
        t['net_stress'] = t['gross_s_pt'] * MNQ_PT - 6 * TICK * MNQ_PT - COMM
        t['gross'] = t['gross_pt'] * MNQ_PT
    else:
        t['net'] = t['gross_pt'] - 2 * TICK - MES_COMM_PT
        t['net_stress'] = t['gross_s_pt'] - 6 * TICK - MES_COMM_PT
        t['gross'] = t['gross_pt']
    t['net_adr'] = (t['net'] / (MNQ_PT if root == 'NQ' else 1.0)) / t['adr20']
    t['side'] = s
    return t


def block_p(x, block=20, n=10000, seed=259):
    """One-sided p for mean > 0: centered moving-block bootstrap."""
    x = np.asarray(x, float); k = len(x)
    if k < 2 * block: return float('nan')
    rng = np.random.default_rng(seed); nb = int(np.ceil(k / block)); starts = rng.integers(0, k - block + 1, size=(n, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n, -1)[:, :k]
    bm = x[idx].mean(axis=1); m = x.mean()
    return float(np.mean(bm - m >= m))


def block_ci(x, block=20, n=10000, seed=2591):
    x = np.asarray(x, float); k = len(x)
    if k < 2 * block: return [float('nan')] * 2
    rng = np.random.default_rng(seed); nb = int(np.ceil(k / block)); starts = rng.integers(0, k - block + 1, size=(n, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n, -1)[:, :k]
    bm = x[idx].mean(axis=1); return [round(float(np.percentile(bm, 5)), 3), round(float(np.percentile(bm, 95)), 3)]


def placebo_p95(gross, n=2000, seed=2590):
    g = np.abs(np.asarray(gross, float)); rng = np.random.default_rng(seed)
    return float(np.percentile((g[None, :] * rng.choice([-1.0, 1.0], size=(n, len(g)))).mean(axis=1), 95))


def mde80(x, block=20):
    x = np.asarray(x, float)
    if len(x) < 2 * block: return float('nan')
    se = np.std([x[i:i + block].mean() for i in range(0, len(x) - block + 1, block)], ddof=1) / np.sqrt(len(x) // block)
    return float(2.49 * se)


def summ(t, col='net'):
    x = t[col].to_numpy(float)
    return dict(n=int(len(x)), mean=round(float(x.mean()), 3) if len(x) else None, total=round(float(x.sum()), 1),
                win=round(float((x > 0).mean()), 3) if len(x) else None, ci90=block_ci(x), p_one=block_p(x), mde80=round(mde80(x), 3))


def holm(ps):
    order = np.argsort(ps); adj = np.empty(len(ps)); run = 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - r) * ps[i])); adj[i] = run
    return adj.tolist()


def t5a_big(days):
    """Secondary: latest walk-forward T5A forecast with decision <= 15:29 on D, same-hour rank >= 2/3 (row 241 definition)."""
    import c5_skip_forward as F
    p = pd.read_parquet(os.path.join(SM, 'v3', 't5a_preds_NQ.parquet'), columns=['eid', 'trade_date', 'pred_model'])
    ev = pd.read_parquet(os.path.join(SM, 'events_NQ.parquet'), columns=['decision_ts'])
    h = pd.DataFrame({'decision_ts': pd.to_datetime(ev.loc[p['eid'], 'decision_ts'].to_numpy(), utc=True),
                      'td': pd.to_datetime(p['trade_date']).dt.strftime('%Y-%m-%d').to_numpy(), 'f': p['pred_model'].to_numpy(float)})
    h = h[np.isfinite(h['f'])].sort_values('decision_ts').reset_index(drop=True)
    h['hour'] = h['decision_ts'].dt.tz_convert(ET).dt.hour.astype(int)
    h = F.add_pct_hour(h); et = h['decision_ts'].dt.tz_convert(ET)
    h = h[(et.dt.hour * 60 + et.dt.minute <= M(15, 29)) & h['pct_hour'].notna()]
    last = h.groupby('td').last()['pct_hour']
    return pd.Series([last.get(d.strftime('%Y-%m-%d'), np.nan) for d in days], index=days, dtype=float)   # rank; NaN = no forecast


def diff_ci(a, b, block=20, n=5000, seed=2592):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if min(len(a), len(b)) < 2 * block: return None
    rng = np.random.default_rng(seed)
    def bm(x):
        k = len(x); nb = int(np.ceil(k / block)); st = rng.integers(0, k - block + 1, size=(n, nb))
        return x[(st[:, :, None] + np.arange(block)[None, None, :]).reshape(n, -1)[:, :k]].mean(axis=1)
    d = bm(a) - bm(b)
    return dict(diff=round(float(a.mean() - b.mean()), 3), ci90=[round(float(np.percentile(d, 5)), 3), round(float(np.percentile(d, 95)), 3)])


def log_look(stage, tests, label):
    lk = dict(family=FAMILY, dataWindow=f'{WINDOWS[stage][0]}..{WINDOWS[stage][1]} NQ+ES RTH 15:30-16:00 ({stage})',
              kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/intraday_momentum.py', prereg=PRERREG)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def window(T, stage):
    a, b = WINDOWS[stage]; T = T[(T.index >= a) & (T.index <= b)]
    assert not ((T.index >= SEALED[0]) & (T.index <= SEALED[1])).any(), 'sealed year must not be read'
    return T


def arm_report(T, sig, root, t5a=None):
    t = trades(T, sig, root); big, nb = t[t['big']], t[~t['big']]
    r = dict(big=summ(big), not_big=summ(nb), all=summ(t), big_minus_not=diff_ci(big['net'], nb['net']),
             big_gross=summ(big, 'gross'), big_stress=summ(big, 'net_stress'), big_net_adr20=summ(big.dropna(subset=['net_adr']), 'net_adr'),
             big_long=summ(big[big['side'] > 0]), big_short=summ(big[big['side'] < 0]),
             big_by_year={str(y): dict(n=int(len(g)), mean=round(float(g['net'].mean()), 2)) for y, g in big.groupby(big.index.year)},
             placebo_p95_gross=round(placebo_p95(big['gross']), 3), first_day=str(t.index.min().date()), last_day=str(t.index.max().date()))
    if t5a is not None:
        rk = t5a.reindex(t.index); tt = t[rk.notna()]; bt = rk[rk.notna()] >= TOP
        r['t5a_secondary'] = dict(days_with_forecast=int(len(tt)), big_t5a=summ(tt[bt.to_numpy()]), not_big_t5a=summ(tt[~bt.to_numpy()]),
                                  overlap_with_activity_big=round(float((tt['big'] == bt.to_numpy()).mean()), 3) if len(tt) else None)
    return r, big


def run(stage):
    out_p = os.path.join(OUTD, f'intraday_momentum_{stage}.json')
    if stage == 'confirm':
        sp = os.path.join(OUTD, 'intraday_momentum_screen.json')
        if not os.path.exists(sp): sys.exit('confirm refused: no screen JSON')
        surv = json.load(open(sp))['survivors']
        if not surv: sys.exit('confirm refused: the screen has no survivor (nothing to confirm)')
        arms = surv; look = log_look(stage, len(arms), f'Row 259 LOOK 2 CONFIRM, survivors {arms}, frozen rule, 2023-01..2025-05-16')
    elif stage == 'screen':
        arms = ['G', 'B']; look = log_look(stage, 2, 'Row 259 LOOK 1 SCREEN: G / B intraday momentum on BIG days (top third realized vol by 15:29), NQ primary, ES cross-check')
    else:
        arms = ['G', 'B']; look = log_look(stage, 0, 'Row 259 recent window 2026-06-15..11-30, descriptive only')
    TN, TE = window(day_table('NQ'), stage), window(day_table('ES'), stage)
    t5a = t5a_big(TN.index)
    res = dict(look_id=look, stage=stage, window=WINDOWS[stage], eligible_days=dict(NQ=int(len(TN)), ES=int(len(TE))),
               big_days=dict(NQ=int(TN['big'].sum()), ES=int(TE['big'].sum())), arms={})
    ps = []
    for a in arms:
        rn, bign = arm_report(TN, a, 'NQ', t5a); re_, bige = arm_report(TE, a, 'ES')
        res['arms'][a] = dict(NQ=rn, ES_points=re_, es_gross_big_mean_pt=round(float(bige['gross'].mean()), 4))
        ps.append(rn['big']['p_one'])
    adj = holm(ps); surv = []
    for a, pa in zip(arms, adj):
        A = res['arms'][a]; A['holm_p'] = round(pa, 4)
        if stage == 'screen':
            ok = pa < 0.10 and A['NQ']['big_gross']['mean'] > A['NQ']['placebo_p95_gross'] and A['es_gross_big_mean_pt'] > 0
        elif stage == 'confirm':
            ok = pa < 0.05 and A['es_gross_big_mean_pt'] > 0
        else:
            ok = None
        A['gate'] = ok
        if ok: surv.append(a)
    res['survivors'] = surv if stage != 'recent' else None
    res['verdict'] = {'screen': 'SURVIVOR(S): ' + ','.join(surv) if surv else 'NO SURVIVOR', 'confirm': 'CONFIRMED: ' + ','.join(surv) if surv else 'NOT CONFIRMED',
                      'recent': 'DESCRIPTIVE'}[stage]
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('look_id', 'stage', 'eligible_days', 'big_days', 'survivors', 'verdict')}, default=str))
    for a in arms:
        A = res['arms'][a]
        print(a, 'NQ BIG', A['NQ']['big'], '| gross', A['NQ']['big_gross']['mean'], 'placebo95', A['NQ']['placebo_p95_gross'],
              '| holm', A['holm_p'], '| ES gross pt', A['es_gross_big_mean_pt'], '| gate', A['gate'])


def selftest():
    rng = np.random.default_rng(1); n = 3000
    # bootstrap calibration on a no-effect series: false 'p<0.05' near 5%
    fp = np.mean([block_p(rng.normal(0, 50, 600), n=2000, seed=i) < 0.05 for i in range(200)])
    assert fp < 0.10, f'false-pass {fp}'
    tp = np.mean([block_p(rng.normal(12, 50, 600), n=2000, seed=i) < 0.05 for i in range(50)])
    assert tp > 0.8, f'power {tp}'
    # sign logic: price up 15:30 -> 16:00 with G = +1 gives positive gross
    T = pd.DataFrame({'G': [1.0, -1.0], 'B': [1.0, 1.0], 'rank': [0.9, 0.1], 'big': [True, False], 'e_r': [100.0, 100.0], 'x_r': [110.0, 110.0],
                      'e_s': [100.0, 100.0], 'x_s': [110.0, 110.0], 'adr20': [100.0, 100.0]}, index=pd.to_datetime(['2020-01-02', '2020-01-03']))
    t = trades(T, 'G', 'NQ')
    assert t['gross'].tolist() == [20.0, -20.0] and abs(t['net'].iloc[0] - (20 - 1 - 2)) < 1e-9
    assert holm([0.04, 0.03]) == [0.06, 0.06]
    print(json.dumps(dict(selftest='OK', false_pass_rate=round(float(fp), 3), power_at_12=round(float(tp), 3))))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--stage', choices=['screen', 'confirm', 'recent']); ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest: selftest()
    elif a.stage: run(a.stage)
    else: ap.error('give --stage or --selftest')
