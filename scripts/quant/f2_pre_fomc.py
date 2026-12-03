"""F2 pre-FOMC drift (quant toolkit F2; prereg docs/F2_PRE_FOMC_PREREG_20261203.md; family f2_pre_fomc_20261203).
Rule (Lucca & Moench 2015, fixed, nothing tuned): long ES from (release - 15 min) on the session before a SCHEDULED FOMC decision to
(release - 15 min) on the decision day. Release clock: 2013+ 14:00 ET; before 2013 14:15, or 12:30 on press-conference days
(scripts/quant/data/fomc_scheduled_2010_2025.csv). PERSONAL bucket (held through the 17:00 halt), 1 MES.
x = (log return - round-trip cost) / sigma20 (trailing 20 daily ES returns ending 2 sessions before the decision day: known at entry).
Stages, each opened ONCE, each logging its look BEFORE any return is computed (hr-023):
  --stage modern : 2016-09-09..2025-05-16. Floor / futility: STOP unless mean x > 0 AND bootstrap p <= 0.20 (the vault stays closed).
  --stage vault  : 2010-03-11..2016-09-08, needs --user-go "<the user's words>"; then the POOLED verdict.
  --counts       : outcome-blind eligible-event counts (bar presence only, no prices compared).
  --selftest     : synthetic checks + power (no real data, no look).
Output: scratch/quant/f2/<stage>.json"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import evaluate as E  # noqa: E402
import panel as P  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'f2_pre_fomc_20261203'
PREREG = 'docs/F2_PRE_FOMC_PREREG_20261203.md'
CAL = 'scripts/quant/data/fomc_scheduled_2010_2025.csv'
STITCHED = os.path.join(ROOT, 'scratch', 'quant', 'roll')
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'f2')
STAGES = {'modern': ('2016-09-09', '2025-05-16'), 'vault': ('2010-03-11', '2016-09-08')}
SEALED = ('2025-05-17', '2026-06-14')
BUFFER_MIN = 15
SLIP_TICKS = 1.0
FLOOR_P = 0.20
N_PLACEBO, SEED = 10000, 264_001
NEIGHBOR_SESSIONS = 63          # placebo pool: same weekday, within +-63 sessions (~a quarter) of the event
PROP_ENTRY = '09:35'            # reported PROP form: 09:35 ET on the decision day -> release - 15


def clock_minus(hhmm, minutes):
    t = pd.Timestamp('2000-01-01 ' + hhmm) - pd.Timedelta(minutes=minutes)
    return t.strftime('%H:%M')


def calendar():
    c = pd.read_csv(os.path.join(ROOT, CAL))
    c['event_date'] = pd.to_datetime(c['event_date'])
    c['clock'] = c['release_et'].map(lambda s: clock_minus(s, BUFFER_MIN))
    return c


def load_minutes(root, a, b):
    """Stitched front-month minutes between a - 15 days and b (parquet filter on trade_date: later dates never load)."""
    a0 = pd.Timestamp(a) - pd.Timedelta(days=15)
    t = pq.read_table(os.path.join(STITCHED, f'stitched_1m_{root}.parquet'), columns=['ts_utc', 'close', 'contract', 'trade_date'],
                      filters=[('trade_date', '>=', a0), ('trade_date', '<=', pd.Timestamp(b))]).to_pandas().reset_index()
    assert t['trade_date'].max() <= pd.Timestamp(b)
    s0, s1 = pd.Timestamp(SEALED[0]), pd.Timestamp(SEALED[1])
    assert not ((t['trade_date'] >= s0) & (t['trade_date'] <= s1)).any()
    et = pd.to_datetime(t['ts_utc'], utc=True).dt.tz_convert('America/New_York')
    t['d'] = et.dt.tz_localize(None).dt.normalize(); t['mod'] = et.dt.hour * 60 + et.dt.minute
    return t[['trade_date', 'd', 'mod', 'close', 'contract']]


def px_at(M, clock):
    """Per ET calendar date: price at `clock` = close of the LAST bar stamped in [clock-5, clock-1] (bars stamped at their start,
    cv-118: the bar stamped `clock` is never used). Returns frame indexed by date: px, contract."""
    h, m = map(int, clock.split(':')); c = h * 60 + m
    w = M[(M['mod'] >= c - 5) & (M['mod'] <= c - 1)].sort_values(['d', 'mod'])
    g = w.groupby('d').last()
    return g[['close', 'contract']].rename(columns={'close': 'px'})


def sessions(M):
    return pd.DatetimeIndex(sorted(M['trade_date'].unique()))


def sigma20(root, stage):
    D = P.load(root, allow=('vault',) if stage == 'vault' else ())
    if 'trade_date' in D.columns:
        D = D.set_index('trade_date')
    r = D['ret'].astype(float).sort_index()
    sd = r.rolling(20, min_periods=15).std()
    return sd.shift(1)        # value at date X = sd of the 20 returns ending the session BEFORE X (used with X = entry day)


def window_table(root, stage, bucket='PERSONAL', counts_only=False):
    """One row per (decision date T, clock) candidate: entry on the session before T at `clock`, exit on T at `clock` (PERSONAL), or
    entry T at 09:35 and exit T at `clock` (PROP). All eligible sessions are returned (placebo pool); is_event marks the real ones."""
    a, b = (pd.Timestamp(x) for x in STAGES[stage])
    M = load_minutes(root, a, b)
    S = sessions(M); prev = pd.Series(S[:-1], index=S[1:])
    cal = calendar(); ev = cal[(cal['event_date'] >= a) & (cal['event_date'] <= b)]
    ev_dates = set(ev['event_date']); ev_prev = {prev.get(d) for d in ev_dates}
    usd, tick, fee = E.instrument(root, bucket)
    sig = None if counts_only else sigma20(root, stage)
    rows = []
    for clock in sorted(cal['clock'].unique()):
        px = px_at(M, clock)
        ent = px_at(M, PROP_ENTRY) if bucket == 'PROP' else None
        for T in S[(S >= a) & (S <= b)]:
            if T not in prev.index:
                continue
            e_day = T if bucket == 'PROP' else prev[T]
            E_ = (ent if bucket == 'PROP' else px).reindex([e_day]).iloc[0]; X_ = px.reindex([T]).iloc[0]
            is_ev = T in ev_dates and ev.loc[ev['event_date'] == T, 'clock'].iloc[0] == clock
            ok = pd.notna(E_['px']) and pd.notna(X_['px']) and E_['contract'] == X_['contract']
            row = {'T': T, 'clock': clock, 'is_event': bool(is_ev), 'eligible': bool(ok), 'weekday': T.dayofweek,
                   'near_event': bool(T in ev_dates or T in ev_prev or prev[T] in ev_dates), 'roll_inside': bool(pd.notna(E_['contract']) and pd.notna(X_['contract']) and E_['contract'] != X_['contract'])}
            if not counts_only and ok:
                r = float(np.log(X_['px'] / E_['px'])); cost = (fee + 2.0 * SLIP_TICKS * tick * usd) / (E_['px'] * usd)
                s = sig.get(e_day, np.nan)
                row.update(r=r, cost=cost, sigma=s, x=(r - cost) / s if s and s > 0 else np.nan, usd=(X_['px'] - E_['px']) * usd - fee - 2 * SLIP_TICKS * tick * usd)
            rows.append(row)
    W = pd.DataFrame(rows)
    W['pos'] = W.groupby('clock')['T'].rank(method='first').astype(int)
    return W


def placebo_draws(W, n=N_PLACEBO, seed=SEED):
    """Matched placebo: for every real event, a random non-event session with the SAME weekday and clock within +-63 sessions, not
    adjacent to any decision. Returns (real sum of x, draw sums of x, events used). Controls for the ordinary drift and the era."""
    ev = W[W['is_event'] & W['eligible'] & W['x'].notna()]
    pool = W[~W['is_event'] & ~W['near_event'] & W['eligible'] & W['x'].notna()]
    rng = np.random.default_rng(seed); tot = np.zeros(n); used = 0; real = 0.0
    for _, e in ev.iterrows():
        p = pool[(pool['clock'] == e['clock']) & (pool['weekday'] == e['weekday']) & ((pool['pos'] - e['pos']).abs() <= NEIGHBOR_SESSIONS)]['x'].to_numpy()
        if len(p) < 5:
            continue
        tot += p[rng.integers(0, len(p), n)]; real += float(e['x']); used += 1
    return real, tot, used


def summ(x):
    x = pd.Series(x).dropna().to_numpy(float)
    if len(x) < 2:
        return {'n': int(len(x))}
    return {'n': int(len(x)), 'mean': float(x.mean()), 't': float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))),
            'p_boot': V.stationary_boot_p(x, mean_block=1, reps=10000, seed=SEED), 'ci90': V.block_ci(x, mean_block=1, reps=5000),
            'win': float((x > 0).mean())}


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()[:16]


def log_look(stage, label, notes):
    a, b = STAGES[stage]
    lk = dict(family=FAMILY, dataWindow=f'{a}..{b} ES+NQ pre-FOMC windows ({stage})', kind='EXPLORE', tests=1, label=label,
              script='scripts/quant/f2_pre_fomc.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def reuse_look(look_id, stage):
    """A look logged then crashed BEFORE any return was computed stays THE look (as in f1_trend_run.py)."""
    import psycopg2
    e = {}
    for line in open(os.path.join(ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); e[k.strip()] = v.strip().strip('"').strip("'")
    c = psycopg2.connect(host=e['DB_HOST'], port=int(e['DB_PORT']), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    cur = c.cursor(); cur.execute('select family, data_window, outcome from research_looks where id = %s', (look_id,)); row = cur.fetchone(); c.close()
    a, b = STAGES[stage]
    if not row or row[0] != FAMILY or not row[1].startswith(f'{a}..{b}') or row[2] is not None:
        sys.exit(f'--reuse-look {look_id} refused: not an open {FAMILY} {stage} look ({row})')
    return look_id


def era(T):
    y = T.year
    return '2010-11 (in the published sample)' if y <= 2011 else '2012-15' if y <= 2015 else '2016-19' if y <= 2019 else '2020-25'


def stage_result(stage):
    out = {}
    W = window_table('ES', stage)
    ev = W[W['is_event'] & W['eligible']]
    real, draws, used = placebo_draws(W)
    out['ES'] = {'x': summ(ev['x']), 'raw_pct': summ(ev['r'] * 100), 'usd_per_MES_trade_era': float(ev['usd'].mean()),
                 'placebo': {'real_sum': real, 'events_used': used, 'p': float((1 + np.sum(draws >= real)) / (len(draws) + 1))},
                 'by_era': {k: {'n': int(len(g)), 'mean_x': float(g['x'].mean())} for k, g in ev.groupby(ev['T'].map(era))},
                 'events_ineligible': int((W['is_event'] & ~W['eligible']).sum()), 'roll_inside': int((W['is_event'] & W['roll_inside']).sum())}
    np.save(os.path.join(OUTD, f'{stage}_placebo_ES.npy'), np.concatenate([[real], draws]))
    ev[['T', 'clock', 'r', 'cost', 'sigma', 'x', 'usd']].to_parquet(os.path.join(OUTD, f'{stage}_events_ES.parquet'))
    Wn = window_table('NQ', stage); evn = Wn[Wn['is_event'] & Wn['eligible']]
    rn, dn, un = placebo_draws(Wn, seed=SEED + 7)
    out['NQ_reported'] = {'x': summ(evn['x']), 'placebo_p': float((1 + np.sum(dn >= rn)) / (len(dn) + 1))}
    Wp = window_table('ES', stage, bucket='PROP'); evp = Wp[Wp['is_event'] & Wp['eligible']]
    rp, dp, up = placebo_draws(Wp, seed=SEED + 9)
    out['PROP_intraday_reported'] = {'form': f'ES/MES {PROP_ENTRY} -> release-15 on the decision day', 'x': summ(evp['x']),
                                     'usd_per_MES_trade_era': float(evp['usd'].mean()), 'placebo_p': float((1 + np.sum(dp >= rp)) / (len(dp) + 1))}
    return out


def run(stage, user_go, reuse=None):
    os.makedirs(OUTD, exist_ok=True)
    out_p = os.path.join(OUTD, f'{stage}.json')
    if os.path.exists(out_p):
        sys.exit(f'{stage} already opened ({out_p})')
    if stage == 'vault':
        mp = os.path.join(OUTD, 'modern.json')
        if not os.path.exists(mp):
            sys.exit('vault refused: modern not opened')
        if json.load(open(mp))['floor']['STOP']:
            sys.exit('vault refused: the modern stage failed the floor (prereg)')
        if not user_go:
            sys.exit("vault refused: needs --user-go with the user's words")
    code = {p: sha(p) for p in ('scripts/quant/f2_pre_fomc.py', CAL, PREREG)}
    look = reuse_look(reuse, stage) if reuse else log_look(stage, f'F2 pre-FOMC drift {stage.upper()}: long ES release-15 (T-1) -> release-15 (T)',
                                                           {'code_sha256_16': code, 'user_go': user_go})
    res = {'look_id': look, 'stage': stage, 'window': STAGES[stage], 'code_sha256_16': code, **stage_result(stage)}
    if stage == 'modern':
        x = res['ES']['x']; m, p = x.get('mean', np.nan), x.get('p_boot', np.nan)
        res['floor'] = {'mean_x': m, 'p_boot': p, 'STOP': bool(not (m > 0 and p <= FLOOR_P))}
    else:
        res['floor'] = {'STOP': False}
        res['VERDICT'] = verdict()
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('look_id', 'stage', 'ES', 'floor')}, default=str))
    if 'VERDICT' in res:
        print(json.dumps(res['VERDICT'], default=str))


def verdict():
    """Pooled modern + vault: bootstrap p(mean x > 0) <= 0.05 AND pooled matched placebo p <= 0.05 (the modern floor already passed)."""
    ev = pd.concat([pd.read_parquet(os.path.join(OUTD, f'{s}_events_ES.parquet')) for s in STAGES])
    pl = [np.load(os.path.join(OUTD, f'{s}_placebo_ES.npy')) for s in STAGES]
    real = sum(a[0] for a in pl); draws = sum(a[1:] for a in pl)
    pp = float((1 + np.sum(draws >= real)) / (len(draws) + 1))
    x = summ(ev['x'])
    out = {'pooled_x': x, 'placebo_p': pp, 'usd_per_MES_trade_era': float(ev['usd'].mean()),
           'ex_2010_11': summ(ev.loc[ev['T'] >= pd.Timestamp('2012-01-01'), 'x']),
           'deflated_sharpe_reported': {'n1': V.deflated_sharpe(ev['x'].to_numpy(float), 1),
                                        'domain_looks': V.deflated_sharpe(ev['x'].to_numpy(float), V.trial_count('nq_es_10y_2016_2025'))}}
    out['PASS'] = bool(x.get('p_boot', 1) <= 0.05 and pp <= 0.05)
    return out


def counts():
    """Outcome-blind: events per stage, eligible (both prices present, same contract), roll inside the window. No price compared."""
    out = {}
    for s in STAGES:
        for root in ('ES', 'NQ'):
            W = window_table(root, s, counts_only=True); e = W[W['is_event']]
            out[f'{s}_{root}'] = {'events': int(len(e)), 'eligible': int(e['eligible'].sum()), 'roll_inside': int(e['roll_inside'].sum()),
                                  'missing_px': int((~e['eligible'] & ~e['roll_inside']).sum()),
                                  'placebo_pool_sessions': int((~W['is_event'] & ~W['near_event'] & W['eligible']).sum())}
    print(json.dumps(out, indent=1))
    return out


def _fake_W(n_sessions, every, eff, rng, start='2012-01-02'):
    S = pd.bdate_range(start, periods=n_sessions)
    x = rng.standard_t(5, n_sessions) / np.sqrt(5 / 3)                 # unit-variance fat tails
    is_ev = np.zeros(n_sessions, bool); is_ev[every // 2::every] = True
    x = x + np.where(is_ev, eff, 0.0)
    near = is_ev | np.roll(is_ev, 1) | np.roll(is_ev, -1)
    return pd.DataFrame({'T': S, 'clock': '13:45', 'is_event': is_ev, 'eligible': True, 'weekday': S.dayofweek, 'near_event': near & ~is_ev,
                         'x': x, 'pos': np.arange(1, n_sessions + 1)})


def selftest(power_reps=150):
    res = []
    res.append(('clock_minus: 14:15->14:00, 12:30->12:15, 14:00->13:45',
                [clock_minus(c, BUFFER_MIN) for c in ('14:15', '12:30', '14:00')] == ['14:00', '12:15', '13:45'], None))
    d = pd.Timestamp('2014-05-06')
    M = pd.DataFrame({'d': d, 'mod': np.arange(820, 830), 'close': np.arange(820, 830).astype(float), 'contract': 'ESM14',
                      'trade_date': d})
    px = px_at(M, '13:45')
    res.append(('px_at 13:45 = close of the 13:44 bar (never the 13:45 bar, cv-118)', float(px.loc[d, 'px']) == 824.0, float(px.loc[d, 'px'])))
    M2 = M[M['mod'] != 824]
    res.append(('px_at falls back to 13:43 when 13:44 is missing', float(px_at(M2, '13:45').loc[d, 'px']) == 823.0, None))
    M3 = M[M['mod'] < 820 - 1]
    res.append(('px_at empty when no bar in [t-5, t-1]', px_at(M3, '13:45').empty, None))
    rng = np.random.default_rng(5)
    pn = []
    for s in range(60):
        W = _fake_W(1600, 32, 0.0, rng)
        r, dr, u = placebo_draws(W, n=1000, seed=s); pn.append((1 + np.sum(dr >= r)) / 1001)
    pn = np.array(pn)
    res.append(('placebo calibrated on null: p<=0.05 in <= 7 of 60 (binomial bound, cv-120)', int((pn <= 0.05).sum()) <= 7, int((pn <= 0.05).sum())))
    power = {}
    for eff in (0.45, 0.23, 0.12, 0.0):
        ok = 0
        for s in range(power_reps):
            Wm = _fake_W(2200, 30, eff, rng); Wv = _fake_W(1640, 33, eff, rng, start='2010-03-11')
            xm = Wm.loc[Wm['is_event'], 'x'].to_numpy()
            pm = V.stationary_boot_p(xm, mean_block=1, reps=1000, seed=s)
            if not (xm.mean() > 0 and pm <= FLOOR_P):
                continue
            xa = np.concatenate([xm, Wv.loc[Wv['is_event'], 'x'].to_numpy()])
            r1, d1, _ = placebo_draws(Wm, n=1000, seed=s); r2, d2, _ = placebo_draws(Wv, n=1000, seed=s + 1)
            pp = (1 + np.sum(d1 + d2 >= r1 + r2)) / 1001
            ok += int(V.stationary_boot_p(xa, mean_block=1, reps=1000, seed=s) <= 0.05 and pp <= 0.05)
        power[eff] = ok / power_reps
    res.append(('power of the full rule (~73 + ~50 events): >= 0.80 at the published 0.45 sigma', power[0.45] >= 0.80, power))
    res.append(('false pass at 0 effect <= 0.08 (alpha 0.05 + binomial slack)', power[0.0] <= 0.08, power[0.0]))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', choices=list(STAGES))
    ap.add_argument('--user-go', default=None)
    ap.add_argument('--reuse-look', type=int, default=None, help='only for a look logged then crashed before any return was computed')
    ap.add_argument('--counts', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if a.counts:
        os.makedirs(OUTD, exist_ok=True); counts(); sys.exit(0)
    if not a.stage:
        ap.error('give --stage, --counts or --selftest')
    run(a.stage, a.user_go, a.reuse_look)
