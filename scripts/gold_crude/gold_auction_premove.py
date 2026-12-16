#!/usr/bin/env python3
"""Does gold's slip before the 10:30 London auction depend on how gold moved in the four hours before it? (register row 541, prereg docs/GOLD_AUCTION_PREMOVE_PREREG_20261214.md)
Row 536's trade (short 10:25 -> 10:30 London) is real but, at its 2016-25 average, under the cost of a market order. Producers and central banks sell at the fix; the question
is whether the slip is bigger after gold has risen into the auction (more metal offered into strength) or after it fell. pre = (P[10:20] - P[06:20]) / ADR20, London clock.
x = (P[10:25] - P[10:30]) / ADR20 (the short's gain). P[T] = close of the bar that started T-1 minute (row 497's price_at). London holidays dropped (no auction).
PICK (described): 2011-03-01..2018-12-31, the half (pre > 0 'UP' or pre <= 0 'DOWN') with the larger mean x.
CHECK (1 counted test): 2019-01-01..2025-05-16, mean x on the picked half minus the other half > 0, one-sided Welch p <= 0.05.
Beside: pre thirds, |pre| big vs small, money per MGC at today's ADR20 on the picked half, context splits.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_auction_premove.py <stage>"""
import json, os, subprocess, sys
from math import erfc, sqrt
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan'))
import clock_step as CS  # noqa: E402

FAMILY = CLAIM = 'gold_auction_premove_20261214'; PREREG, SCRIPT = 'docs/GOLD_AUCTION_PREMOVE_PREREG_20261214.md', 'scripts/gold_crude/gold_auction_premove.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'auction_premove'); TZ = 'Europe/London'; ALPHA = 0.05
WARM, PICK, CHECK = '2010-12-01', ('2011-03-01', '2018-12-31'), ('2019-01-01', '2025-05-16')
OFFS = (-250, -10, -5, 0)            # minutes from 10:30 London: -250 = 06:20, -10 = 10:20, -5 = 10:25 (entry), 0 = 10:30 (exit)
COST_MEASURED = 5.30                 # $ per MGC round trip, row 536's measured spread + fees (look 1455)
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def london_open(days):
    import exchange_calendars as xc
    cal = xc.get_calendar('XLON'); d = pd.DatetimeIndex(days); s = pd.DatetimeIndex(cal.sessions_in_range(d.min(), d.max()))
    s = s.tz_localize(None) if s.tz is not None else s
    return d.isin(s)


def frame(d, A, lo, hi):
    T = CS.table(d, A, TZ, 10, 30, lo, hi, OFFS, fire_off=-5); T = T[london_open(T.index)]
    T['pre'] = (T[-10] - T[-250]) / T.adr; T['x'] = (T[-5] - T[0]) / T.adr
    return T


def welch(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float); se = sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)); t = (a.mean() - b.mean()) / se
    return float(t), float(0.5 * erfc(t / sqrt(2)))      # one-sided p (a > b), normal approximation


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('GC', WARM, CHECK[1]); A = CS.adr20(d); res = {}
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        T = frame(d, A, lo, hi); up = T.pre > 0; sd = float(T.x.std())
        res[nm] = dict(days=int(len(T)), up_days=int(up.sum()), down_days=int((~up).sum()), sd_x=round(sd, 4),
                       mde80_diff_one_sided_05=round(2.49 * sd * sqrt(1 / max(up.sum(), 1) + 1 / max((~up).sum(), 1)), 5), adr_median=round(float(T.adr.median()), 2))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} GC 1-min bars (pick {PICK[0]}..{PICK[1]} described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label="Row 541: gold's pre-auction slip split by the 4-hour move into it (06:20 -> 10:20 London); half picked on 2011-18, 1 counted test on 2019-2025-05"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('GC', WARM, CHECK[1]); A = CS.adr20(d)
    Tp = frame(d, A, *PICK); up_p = Tp.pre > 0; pick_up = bool(Tp.x[up_p].mean() > Tp.x[~up_p].mean())
    Tc = frame(d, A, *CHECK); up_c = Tc.pre > 0; sel = up_c if pick_up else ~up_c
    t, p = welch(Tc.x[sel], Tc.x[~sel]); diff = float(Tc.x[sel].mean() - Tc.x[~sel].mean())
    dn = CS.load('GC', '2026-10-01', '2026-12-08'); adr_now = float(CS.adr20(dn).dropna().iloc[-1])
    third = pd.qcut(Tc.pre, 3, labels=['down', 'flat', 'up']); big = Tc.pre.abs() >= Tc.pre.abs().median()
    res = dict(look=int(open(mk).read().strip()), picked='UP' if pick_up else 'DOWN',
               pick=dict(up=CS.stat(Tp.x[up_p]), down=CS.stat(Tp.x[~up_p])),
               counted=dict(picked=CS.stat(Tc.x[sel]), other=CS.stat(Tc.x[~sel]), diff=diff, welch_t=t, p_one=p),
               verdict='PASS' if (p <= ALPHA and diff > 0) else 'NOT SHOWN',
               beside=dict(thirds={k: CS.stat(Tc.x[third == k]) for k in ('down', 'flat', 'up')},
                           picked_big_move=CS.stat(Tc.x[sel & big]), picked_small_move=CS.stat(Tc.x[sel & ~big]),
                           all_days=CS.stat(Tc.x), adr_now=adr_now,
                           usd_per_mgc_today_range=dict(picked_gross=float(Tc.x[sel].mean() * adr_now * 10), all_gross=float(Tc.x.mean() * adr_now * 10), cost=COST_MEASURED),
                           by_year_picked={str(y): round(float(g.mean()), 5) for y, g in Tc.x[sel].groupby(pd.DatetimeIndex(Tc.index[sel]).year)},
                           context_picked_days=CS.context(d, Tc[sel], Tc.x[sel], 'VIX')))
    Tc.drop(columns=['t_fire']).to_parquet(os.path.join(OUT, 'days.parquet')); open(rp, 'w').write(jd(res)); print(jd(res))


def synthetic(seed=0, plant=0.0):
    """Random-walk gold; on days the 06:20 -> 10:20 London move is UP, the 5 minutes before 10:30 London fall by `plant` points."""
    rng = np.random.default_rng(seed); rows = []; px = 1500.0
    for dy in pd.bdate_range('2011-01-03', '2012-12-31'):
        idx = pd.date_range(dy.tz_localize('America/New_York') - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC')
        c = px + np.cumsum(rng.normal(0, 0.3, 1380)); ev = (dy.tz_localize(TZ) + pd.Timedelta(hours=10, minutes=30)).tz_convert('UTC'); i = int((ev - idx[0]).total_seconds() // 60)
        if c[i - 11] - c[i - 251] > 0: c[i - 5:] -= plant * np.minimum(np.arange(1, len(c) - i + 6), 5) / 5
        px = c[-1]; rows.append(pd.DataFrame({'high': c + 0.1, 'low': c - 0.1, 'close': c, 'volume': 10.0, 'trade_date': dy}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ns'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    d = synthetic(1); A = CS.adr20(d); T = frame(d, A, '2011-03-01', '2012-12-31'); i = 40; dy = T.index[i]
    ev = (dy.tz_localize(TZ) + pd.Timedelta(hours=10, minutes=30)).tz_convert('UTC')
    chk('x = (P[10:25] - P[10:30]) / ADR20 with P = close of the bar that started a minute earlier', abs(T.x.iloc[i] - (d.close[ev - pd.Timedelta(minutes=6)] - d.close[ev - pd.Timedelta(minutes=1)]) / T.adr.iloc[i]) < 1e-12)
    chk('pre = (P[10:20] - P[06:20]) / ADR20, ends before the entry', abs(T.pre.iloc[i] - (d.close[ev - pd.Timedelta(minutes=11)] - d.close[ev - pd.Timedelta(minutes=251)]) / T.adr.iloc[i]) < 1e-12)
    chk('London holidays dropped', pd.Timestamp('2011-08-29') not in T.index and pd.Timestamp('2011-12-26') not in T.index)
    up = T.pre > 0; t0, _ = welch(T.x[up], T.x[~up]); chk('no plant: |t| < 3', abs(t0) < 3)
    d2 = synthetic(1, 0.6); T2 = frame(d2, CS.adr20(d2), '2011-03-01', '2012-12-31'); u2 = T2.pre > 0; t2, p2 = welch(T2.x[u2], T2.x[~u2])
    chk('planted slip on UP days found (t > 4)', t2 > 4 and p2 < 0.001)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
