#!/usr/bin/env python3
"""Edge machine scoreboard (plan section 1b), WORDS ONLY (docs/EDGE_MACHINE_SCOREBOARD_PREREG_20261218.md): where the pooled live book sits against the
marked-down (FRESH) and full-backtest bands, and whether the current drawdown is ordinary or deep. Every live seat is blind: no live dollar, percentile or
count of wins leaves this job. Writes reports/edge_machine/scoreboard_latest.json + live_attestations 'edge_machine_scoreboard'. Cuts nothing.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/scoreboard.py [selftest|--dry]"""
import datetime, json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
for _p in ('scripts/edge_plan', 'scripts/quant'): sys.path.insert(0, os.path.join(REPO, _p))
import book_alarm as BA  # noqa: E402      the same live day sums as layer C (one query, one definition)
import replay as RP  # noqa: E402          the same books as the replay

OUTF = os.path.join(REPO, 'reports', 'edge_machine', 'scoreboard_latest.json')
DRAWS, BLOCK, SEED, MIN_N, MIN_WEEKS_LIVE = 10000, 20, 1218, 10, 13


def books():
    """FULL (raw backtest) and FRESH (marked-down) day-sum series of the six-seat book, today's dollars."""
    df = pd.read_parquet(os.path.join(RP.OUT, 'books.parquet')); days, fresh, _ = RP.load()
    full = sum(df[f'full_{k}'].to_numpy(float) for k in RP.SEATS); fr = sum(fresh.values())
    return pd.DatetimeIndex(days), full, fr


def boot_sums(x, n, draws=DRAWS, block=BLOCK, seed=SEED):
    """Stationary block bootstrap: n-session sums and the deepest drawdown inside each drawn path."""
    rng = np.random.default_rng(seed); N = len(x); idx = np.empty((draws, n), int); idx[:, 0] = rng.integers(0, N, draws)
    for j in range(1, n):
        new = rng.random(draws) < 1.0 / block; idx[:, j] = np.where(new, rng.integers(0, N, draws), (idx[:, j - 1] + 1) % N)
    P = x[idx]; c = np.cumsum(P, axis=1); dd = (np.maximum.accumulate(np.maximum(c, 0), axis=1) - c).max(axis=1)
    return c[:, -1], dd


def word_for(live_sum, fr_band, full_band):
    if live_sum < fr_band[0]: return 'BELOW the marked-down band'
    if live_sum <= fr_band[1]:
        return 'INSIDE the marked-down band' + (' (and inside the full-backtest band)' if full_band[0] <= live_sum <= full_band[1] else ' (below the full-backtest band)')
    if live_sum <= full_band[1]: return 'ABOVE the marked-down band, inside the full-backtest band'
    return 'ABOVE the full-backtest band'


def expected_lines(days, full, fr):
    out = {}
    for nm, x in (('full_backtest', full), ('marked_down', fr)):
        s = pd.Series(x, index=days); w = s.groupby(s.index.to_period('W')).sum(); m = s.groupby(s.index.to_period('M')).sum()
        out[nm] = dict(avg_day_over_swing=round(float(x.mean() / x.std(ddof=1)), 3), up_weeks=round(float((w > 0).mean()), 3), up_months=round(float((m > 0).mean()), 3))
    return out


def judge(x_live, days, full, fr):
    n = len(x_live); res = dict(n_sessions=int(n), expected=expected_lines(days, full, fr))
    if n < MIN_N: res.update(word='TOO EARLY', drawdown='TOO EARLY'); return res
    s_fr, dd_fr = boot_sums(fr, n); s_full, _ = boot_sums(full, n)
    frb = (float(np.quantile(s_fr, 0.10)), float(np.quantile(s_fr, 0.90))); fub = (float(np.quantile(s_full, 0.10)), float(np.quantile(s_full, 0.90)))
    c = np.cumsum(x_live); depth = float(np.maximum.accumulate(np.maximum(c, 0))[-1] - c[-1])
    res.update(word=word_for(float(c[-1]), frb, fub), drawdown='deep' if depth >= float(np.quantile(dd_fr, 0.90)) else 'ordinary')
    return res


def selftest():
    ok = True; chk = lambda c_, m: print(('ok   ' if c_ else 'FAIL ') + m) or c_
    days, full, fr = books(); rng = np.random.default_rng(3)
    ok &= chk(judge(np.zeros(5), days, full, fr)['word'] == 'TOO EARLY', 'under 10 sessions: TOO EARLY')
    ok &= chk(judge(np.full(30, -400.0), days, full, fr)['word'].startswith('BELOW'), 'a steady -$400 a day reads BELOW')
    ok &= chk(judge(np.full(30, 600.0), days, full, fr)['word'].startswith('ABOVE the full'), 'a steady +$600 a day reads ABOVE the full-backtest band')
    ok &= chk(judge(np.r_[np.full(10, 300.0), np.full(20, -300.0)], days, full, fr)['drawdown'] == 'deep', 'a -$6,000 slide reads deep')
    hits = sum(judge(rng.choice(fr, 30), days, full, fr)['word'].startswith('INSIDE the marked-down') for _ in range(40))
    ok &= chk(hits >= 22, f'40 FRESH-book draws of 30 sessions: {hits} read INSIDE (about 80% expected; iid draws, so allow >= 22)')
    print('SELFTEST', 'PASS' if ok else 'FAIL'); return ok


def main(dry=False):
    days, full, fr = books(); c = BA.conn(); sessions, x, n_trades, n_days = BA.day_sums(c)
    res = judge(x, days, full, fr); res.update(since=BA.START, through=str(sessions[-1]) if sessions else None, n_trades_pooled=int(n_trades),
                                              generated_at=datetime.datetime.now().astimezone().isoformat(timespec='seconds'), prereg='docs/EDGE_MACHINE_SCOREBOARD_PREREG_20261218.md')
    weeks = len({pd.Timestamp(d).to_period('W') for d in sessions})
    res['live_up_weeks'] = 'shown from 13 weeks' if weeks < MIN_WEEKS_LIVE else round(float((pd.Series(x, index=pd.DatetimeIndex(sessions)).groupby(lambda d: d.to_period('W')).sum() > 0).mean()), 3)
    print(json.dumps({k: res[k] for k in ('n_sessions', 'word', 'drawdown', 'live_up_weeks')}))
    if dry: return
    json.dump(res, open(OUTF, 'w'), indent=1, default=str)
    cur = c.cursor()
    cur.execute("""INSERT INTO live_attestations (trade_date, check_name, status, detail) VALUES (CURRENT_DATE, 'edge_machine_scoreboard', 'OK', %s::jsonb)
                   ON CONFLICT (trade_date, check_name) DO UPDATE SET status = EXCLUDED.status, detail = EXCLUDED.detail, checked_at = NOW()""",
                (json.dumps({k: res[k] for k in ('n_sessions', 'word', 'drawdown')}),))
    c.commit(); c.close()


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'selftest': sys.exit(0 if selftest() else 1)
    main(dry='--dry' in a)
