"""F2b calendar long: turn of the month + pre-holiday (quant toolkit F2, the deferred half; prereg docs/F2B_CALENDAR_PREREG_20261203.md;
family f2b_calendar_20261203). User 2026-12-03: Claude's idea #1 ("Do it"). PERSONAL bucket (held overnight), 1 MES; NQ reported.
Rule (from the literature, nothing tuned):
  turn of the month (Lakonishok & Smidt 1988; McConnell & Xu 2008): the last NYSE session of a month (day -1) and the first three of the next
  (+1, +2, +3); pre-holiday (Ariel 1990): the last NYSE session before a weekday NYSE holiday. A 'long day' d = hold from the close of the
  session before d to the close of d. Consecutive long days merge into ONE window (entry = close of the session before the first day, exit =
  close of the last day), one round-trip cost per window.
Close = NYSE session close (16:00 ET, 13:00 on early closes, exchange_calendars XNYS); price at a clock = f2_pre_fomc.px_at (last minute bar
stamped in [clock-5, clock-1], cv-118). Same contract at entry and exit, else ineligible.
x = (log return - round-trip cost) / (sigma20 x sqrt(window days)); sigma20 = f2_pre_fomc.sigma20 at the entry session (known at entry).
Stages (each opened ONCE, look logged before any return, hr-023), PASS and placebo exactly as F2 (row 264):
  --stage modern : 2016-09-09..2025-05-16; FLOOR: STOP unless mean x > 0 AND bootstrap p <= 0.20 (vault stays closed).
  --stage vault  : 2010-03-11..2016-09-08, needs --user-go; then the POOLED verdict: boot p(mean x > 0) <= 0.05 AND matched placebo p <= 0.05.
  Matched placebo: every real window replaced by a random NON-calendar window of the same length starting on the same weekday within +-63
  sessions, no day of it a long day or adjacent to one (10,000 draws, pooled sums).
  --counts / --selftest as F2."""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import evaluate as E  # noqa: E402
import f2_pre_fomc as F2  # noqa: E402  (load_minutes, px_at, sigma20, summ, sha, era: the frozen F2 functions, hr-022)
import validate as V  # noqa: E402

FAMILY = 'f2b_calendar_20261203'
PREREG = 'docs/F2B_CALENDAR_PREREG_20261203.md'
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'f2b')
STAGES = F2.STAGES
SLIP_TICKS = F2.SLIP_TICKS
FLOOR_P = F2.FLOOR_P
N_PLACEBO, SEED = 10000, 272_001
NEIGHBOR = 63


def xnys():
    import exchange_calendars as xc
    return xc.get_calendar('XNYS')


def long_days(a, b, cal=None):
    """XNYS sessions in [a - 40 d, b + 10 d] with tags. Returns (sessions, DataFrame indexed by session: tom, prehol, close_clock)."""
    cal = cal or xnys()
    S = cal.sessions_in_range(pd.Timestamp(a) - pd.Timedelta(days=40), pd.Timestamp(b) + pd.Timedelta(days=10))
    S = pd.DatetimeIndex(S).tz_localize(None) if S.tz is not None else pd.DatetimeIndex(S)
    D = pd.DataFrame(index=S)
    ym = S.to_period('M')
    last = pd.Series(S, index=S).groupby(ym).transform('max').to_numpy() == S.to_numpy()
    rank = pd.Series(1, index=S).groupby(ym).cumsum().to_numpy()
    D['tom'] = last | (rank <= 3)
    nxt = np.r_[S[1:].to_numpy(), np.datetime64('NaT')]
    pre = np.zeros(len(S), bool)
    for i in range(len(S) - 1):
        gap = pd.bdate_range(S[i] + pd.Timedelta(days=1), S[i + 1] - pd.Timedelta(days=1))
        pre[i] = len(gap) > 0                     # a weekday between two sessions that is not a session = an NYSE holiday
    D['prehol'] = pre
    ec = set(pd.DatetimeIndex(cal.early_closes).tz_localize(None) if getattr(cal.early_closes, 'tz', None) else pd.DatetimeIndex(cal.early_closes))
    D['close_clock'] = ['13:00' if d in ec else '16:00' for d in S]
    D['long'] = D.tom | D.prehol
    return S, D


def windows(S, D, a, b):
    """Merge consecutive long sessions into windows; keep windows whose entry and exit sessions both lie in [a, b]."""
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    out = []; i = 1
    while i < len(S):
        if D.long.iloc[i]:
            j = i
            while j + 1 < len(S) and D.long.iloc[j + 1]:
                j += 1
            ent, ex = S[i - 1], S[j]
            if ent >= a and ex <= b:
                out.append(dict(entry=ent, exit=ex, ndays=j - i + 1, first=S[i], has_tom=bool(D.tom.iloc[i:j + 1].any()), has_prehol=bool(D.prehol.iloc[i:j + 1].any())))
            i = j + 1
        else:
            i += 1
    return pd.DataFrame(out)


def close_prices(root, a, b, D):
    """Price and contract at each session's own close clock (16:00 or 13:00 ET)."""
    M = F2.load_minutes(root, a, b)
    p16, p13 = F2.px_at(M, '16:00'), F2.px_at(M, '13:00')
    rows = {}
    for d, ck in D.close_clock.items():
        src = p13 if ck == '13:00' else p16
        if d in src.index:
            rows[d] = (float(src.at[d, 'px']), src.at[d, 'contract'])
    return pd.DataFrame.from_dict(rows, orient='index', columns=['px', 'contract'])


def score(Wd, C, sig, root, bucket='PERSONAL'):
    usd, tick, fee = E.instrument(root, bucket)
    r, cost, s, x, dol, ok = [], [], [], [], [], []
    for w in Wd.itertuples():
        e = C.reindex([w.entry]).iloc[0]; z = C.reindex([w.exit]).iloc[0]
        good = pd.notna(e.px) and pd.notna(z.px) and e.contract == z.contract
        ok.append(bool(good))
        if not good:
            r.append(np.nan); cost.append(np.nan); s.append(np.nan); x.append(np.nan); dol.append(np.nan); continue
        rr = float(np.log(z.px / e.px)); cc = (fee + 2.0 * SLIP_TICKS * tick * usd) / (e.px * usd); ss = sig.get(w.entry, np.nan)
        r.append(rr); cost.append(cc); s.append(ss)
        x.append((rr - cc) / (ss * np.sqrt(w.ndays)) if ss and ss > 0 else np.nan)
        dol.append((z.px - e.px) * usd - fee - 2 * SLIP_TICKS * tick * usd)
    return Wd.assign(eligible=ok, r=r, cost=cost, sigma=s, x=x, usd=dol)


def placebo_pool(S, D, a, b, lengths):
    """All non-calendar windows of the needed lengths: no day in it, and no day adjacent to it, is a long day."""
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    lg = D.long.to_numpy(); rows = []
    for n in lengths:
        for i in range(2, len(S) - n):
            if lg[i - 1:i + n + 1].any():
                continue
            ent, ex = S[i - 1], S[i + n - 1]
            if ent >= a and ex <= b:
                rows.append(dict(entry=ent, exit=ex, ndays=n, first=S[i], pos=i))
    return pd.DataFrame(rows)


def placebo_draws(W, P, S, n=N_PLACEBO, seed=SEED):
    ev = W[W.eligible & W.x.notna()]
    pool = P[P.eligible & P.x.notna()]
    pos = {d: i for i, d in enumerate(S)}
    rng = np.random.default_rng(seed); tot = np.zeros(n); used = 0; real = 0.0
    for e in ev.itertuples():
        p0 = pos[e.first]
        c = pool[(pool.ndays == e.ndays) & (pool['first'].dt.dayofweek == e.first.dayofweek) & ((pool.pos - p0).abs() <= NEIGHBOR)].x.to_numpy()
        if len(c) < 5:
            continue
        tot += c[rng.integers(0, len(c), n)]; real += float(e.x); used += 1
    return real, tot, used


def stage_tables(root, stage, counts_only=False):
    a, b = STAGES[stage]
    S, D = long_days(a, b)
    Wd = windows(S, D, a, b)
    P = placebo_pool(S, D, a, b, sorted(Wd.ndays.unique()))
    C = close_prices(root, a, b, D)
    if counts_only:
        f = lambda T: T.assign(eligible=[bool(pd.notna(C.reindex([w.entry]).iloc[0].px) and pd.notna(C.reindex([w.exit]).iloc[0].px)
                                               and C.reindex([w.entry]).iloc[0].contract == C.reindex([w.exit]).iloc[0].contract) for w in T.itertuples()])
        return S, D, f(Wd), f(P)
    sig = F2.sigma20(root, stage)
    return S, D, score(Wd, C, sig, root), score(P, C, sig, root)


def kind(w):
    return 'TOM+PREHOL' if w.has_tom and w.has_prehol else 'TOM' if w.has_tom else 'PREHOL'


def stage_result(stage):
    out = {}
    for root, seed in (('ES', SEED), ('NQ', SEED + 7)):
        S, D, W, P = stage_tables(root, stage)
        ev = W[W.eligible]
        real, draws, used = placebo_draws(W, P, S, seed=seed)
        r = {'x': F2.summ(ev.x), 'raw_pct': F2.summ(ev.r * 100), 'usd_per_MES_trade_era' if root == 'ES' else 'usd_per_MNQ_trade_era': float(ev.usd.mean()),
             'placebo': {'real_sum': real, 'events_used': used, 'p': float((1 + np.sum(draws >= real)) / (len(draws) + 1))},
             'by_kind': {k: {'n': int(len(g)), 'mean_x': float(g.x.mean()), 'mean_raw_pct': float(g.r.mean() * 100)} for k, g in ev.groupby(ev.apply(kind, axis=1))},
             'by_era': {k: {'n': int(len(g)), 'mean_x': float(g.x.mean())} for k, g in ev.groupby(ev.exit.map(F2.era))},
             'windows_ineligible': int((~W.eligible).sum()), 'placebo_mean_x': float(P[P.eligible].x.mean())}
        out[root if root == 'ES' else 'NQ_reported'] = r
        if root == 'ES':
            np.save(os.path.join(OUTD, f'{stage}_placebo_ES.npy'), np.concatenate([[real], draws]))
            ev[['entry', 'exit', 'ndays', 'has_tom', 'has_prehol', 'r', 'cost', 'sigma', 'x', 'usd']].to_parquet(os.path.join(OUTD, f'{stage}_events_ES.parquet'))
    return out


def log_look(stage, label, notes):
    a, b = STAGES[stage]
    lk = dict(family=FAMILY, dataWindow=f'{a}..{b} ES+NQ calendar windows ({stage})', kind='EXPLORE', tests=1, label=label,
              script='scripts/quant/f2b_calendar.py', prereg=PREREG, claimSlug=FAMILY, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def verdict():
    ev = pd.concat([pd.read_parquet(os.path.join(OUTD, f'{s}_events_ES.parquet')) for s in STAGES])
    pl = [np.load(os.path.join(OUTD, f'{s}_placebo_ES.npy')) for s in STAGES]
    real = sum(a[0] for a in pl); draws = sum(a[1:] for a in pl)
    pp = float((1 + np.sum(draws >= real)) / (len(draws) + 1))
    x = F2.summ(ev.x)
    out = {'pooled_x': x, 'placebo_p': pp, 'usd_per_MES_trade_era': float(ev.usd.mean()),
           'deflated_sharpe_reported': {'n1': V.deflated_sharpe(ev.x.dropna().to_numpy(float), 1),
                                        'domain_looks': V.deflated_sharpe(ev.x.dropna().to_numpy(float), V.trial_count('nq_es_10y_2016_2025'))}}
    out['PASS'] = bool(x.get('p_boot', 1) <= 0.05 and pp <= 0.05)
    return out


def run(stage, user_go):
    os.makedirs(OUTD, exist_ok=True)
    out_p = os.path.join(OUTD, f'{stage}.json')
    if os.path.exists(out_p):
        sys.exit(f'{stage} already opened ({out_p})')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if stage == 'vault':
        mp = os.path.join(OUTD, 'modern.json')
        if not os.path.exists(mp) or json.load(open(mp))['floor']['STOP']:
            sys.exit('vault refused: modern not opened or failed the floor (prereg)')
    code = {p: F2.sha(p) for p in ('scripts/quant/f2b_calendar.py', 'scripts/quant/f2_pre_fomc.py', PREREG)}
    look = log_look(stage, f'F2b calendar long {stage.upper()}: turn of month (-1..+3) + pre-holiday, ES 1 MES', {'code_sha256_16': code, 'user_go': user_go})
    res = {'look_id': look, 'stage': stage, 'window': STAGES[stage], 'code_sha256_16': code, **stage_result(stage)}
    if stage == 'modern':
        x = res['ES']['x']; m, p = x.get('mean', np.nan), x.get('p_boot', np.nan)
        res['floor'] = {'mean_x': m, 'p_boot': p, 'STOP': bool(not (m > 0 and p <= FLOOR_P))}
    else:
        res['floor'] = {'STOP': False}; res['VERDICT'] = verdict()
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


def counts():
    out = {}
    for s in STAGES:
        for root in ('ES', 'NQ'):
            S, D, W, P = stage_tables(root, s, counts_only=True)
            out[f'{s}_{root}'] = {'windows': int(len(W)), 'eligible': int(W.eligible.sum()), 'by_kind': W.apply(kind, axis=1).value_counts().to_dict(),
                                  'days_held': int(W.ndays.sum()), 'lengths': W.ndays.value_counts().to_dict(), 'placebo_pool': int(P.eligible.sum())}
    print(json.dumps(out, indent=1, default=str))
    return out


def _fake(n_sessions, eff, rng, start='2012-01-02'):
    """Synthetic sessions: a 4-day TOM-like run every 21 sessions and a 1-day pre-holiday every ~45; unit-variance fat-tailed window x."""
    S = pd.bdate_range(start, periods=n_sessions)
    D = pd.DataFrame(index=S); lg = np.zeros(n_sessions, bool)
    for i in range(20, n_sessions - 4, 21):
        lg[i:i + 4] = True
    for i in range(40, n_sessions - 1, 45):
        if not lg[max(0, i - 1):i + 2].any():
            lg[i] = True
    D['tom'] = lg; D['prehol'] = False; D['long'] = lg; D['close_clock'] = '16:00'
    W = windows(S, D, S[0], S[-1]); P = placebo_pool(S, D, S[0], S[-1], sorted(W.ndays.unique()))
    t = lambda n: rng.standard_t(5, n) / np.sqrt(5 / 3)
    W = W.assign(eligible=True, x=t(len(W)) + eff); P = P.assign(eligible=True, x=t(len(P)))
    return S, W, P


def selftest(power_reps=150):
    res = []
    S, D = long_days('2019-11-01', '2020-01-31')
    W = windows(S, D, '2019-11-01', '2020-01-31')
    w1 = W[W.exit == pd.Timestamp('2020-01-06')]
    res.append(('New Year 2020: one window, entry 2019-12-30 close -> exit 2020-01-06 close, 4 days (Dec 31 is TOM -1 AND pre-holiday)',
                len(w1) == 1 and w1.entry.iloc[0] == pd.Timestamp('2019-12-30') and w1.ndays.iloc[0] == 4, w1.to_dict('records')))
    w2 = W[W.exit == pd.Timestamp('2019-12-04')]
    res.append(('Thanksgiving 2019: pre-holiday Nov 27 + TOM Nov 29 (half day) .. Dec 4 merge: entry Nov 26, 5 days',
                len(w2) == 1 and w2.entry.iloc[0] == pd.Timestamp('2019-11-26') and w2.ndays.iloc[0] == 5, w2.to_dict('records')))
    res.append(('early close: 2019-11-29 closes 13:00, 2019-11-26 16:00', D.close_clock.get(pd.Timestamp('2019-11-29')) == '13:00'
                and D.close_clock.get(pd.Timestamp('2019-11-26')) == '16:00', None))
    P = placebo_pool(S, D, '2019-11-01', '2020-01-31', [1, 4, 5])
    pos = {d: i for i, d in enumerate(S)}; lg = D.long.to_numpy()
    clean = all(not lg[pos[r.first] - 1:pos[r.first] + r.ndays + 1].any() for r in P.itertuples())
    res.append(('placebo windows never touch or border a long day', clean and len(P) > 0, len(P)))
    rng = np.random.default_rng(9); pn = []
    for s in range(60):
        S_, W_, P_ = _fake(2200, 0.0, rng)
        r, d, u = placebo_draws(W_, P_, S_, n=1000, seed=s); pn.append((1 + np.sum(d >= r)) / 1001)
    res.append(('placebo calibrated on null: p<=0.05 in <= 7 of 60 (cv-120)', int((np.array(pn) <= 0.05).sum()) <= 7, int((np.array(pn) <= 0.05).sum())))
    power = {}
    for eff in (0.25, 0.15, 0.11, 0.0):
        ok = 0
        reps = 600 if eff == 0.0 else power_reps          # the null gets 600 runs: 150 gave 0.087 by chance once (600: 0.035)
        for s in range(reps):
            Sm, Wm, Pm = _fake(2185, eff, rng); Sv, Wv, Pv = _fake(1635, eff, rng, start='2010-03-11')
            xm = Wm.x.to_numpy(); pm = V.stationary_boot_p(xm, mean_block=1, reps=1000, seed=s)
            if not (xm.mean() > 0 and pm <= FLOOR_P):
                continue
            r1, d1, _ = placebo_draws(Wm, Pm, Sm, n=1000, seed=s); r2, d2, _ = placebo_draws(Wv, Pv, Sv, n=1000, seed=s + 1)
            pp = (1 + np.sum(d1 + d2 >= r1 + r2)) / 1001
            ok += int(V.stationary_boot_p(np.r_[xm, Wv.x.to_numpy()], mean_block=1, reps=1000, seed=s) <= 0.05 and pp <= 0.05)
        power[eff] = ok / reps
    res.append(('power reported (likely effect ~0.11 sigma per window); false pass at 0 <= 0.08', power[0.0] <= 0.08, power))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', choices=list(STAGES)); ap.add_argument('--user-go', default=None)
    ap.add_argument('--counts', action='store_true'); ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    os.makedirs(OUTD, exist_ok=True)
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if a.counts:
        json.dump(counts(), open(os.path.join(OUTD, 'counts.json'), 'w'), indent=1, default=str); sys.exit(0)
    if not a.stage:
        ap.error('give --stage, --counts or --selftest')
    run(a.stage, a.user_go)
