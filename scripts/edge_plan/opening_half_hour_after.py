"""After a one-sided opening half hour: the afternoon, the evening and the next morning (register row 299; FROZEN prereg
docs/OPENING_HALF_HOUR_DAY_EVENING_PREREG_20261204.md; family opening_half_hour_20261204). The sessions and sides come from the frozen rule
(opening_half_hour_vault.table at the 09:59 decision; hr-022). For every session: signed price changes by window (in ADR20, plus = the
opening's way), volume and range by window against the same window's prior-20-session median, and the day's shape. Events (top / bottom
fifth) against the middle three fifths. 8 tests in two families of four (direction D1-D4, activity A1-A4), two-sided, Holm at 0.05 each.
Window 2016-09-09..2025-05-16 only (history rows 290-296 already read); the held-back year and 2011-2016 are never loaded.
Session minute: 0 = the bar that starts 18:00 ET ... 359 = 23:59, 930 = 09:30, 959 = 09:59, 1078 = 11:58, 1319 = 15:59, 1379 = 16:59.
Stages: selftest | run (logs the look before anything is loaded).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_after.py <stage>"""
import argparse
import gc
import json
import os
import subprocess
import sys
from statistics import NormalDist

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_vault as V  # noqa: E402

Q, DA, ROOT = V.Q, V.DA, V.ROOT
FAMILY, CLAIM = V.FAMILY, 'opening_half_hour_day_evening_20261204'
PREREG = 'docs/OPENING_HALF_HOUR_DAY_EVENING_PREREG_20261204.md'
SPEC, ADR_TODAY = V.RULES['IN_BEFORE'], V.ADR_TODAY
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour_after')
NBOOT, SEED, ALPHA, HALF, ND, NAN = 10_000, 299_001, 0.05, '2021-01-01', NormalDist(), float('nan')
WIN = {'open': (930, 958), 'two': (959, 1078), 'pm': (1079, 1319), 'eve': (0, 359), 'on': (360, 929)}
WNAME = {'open': 'the opening 09:30-09:58', 'two': 'the two hours 09:59-11:58', 'pm': 'the afternoon 11:59-15:59', 'eve': 'the evening 18:00-23:59', 'on': 'overnight 00:00-09:29'}
CELLS = {'two': 'the two hours (09:59 -> 11:59; known)', 'pm': 'afternoon (11:59 -> 16:00)', 'late': 'after the close (16:00 -> 17:00)', 'brk': 'across the break (17:00 -> 18:00)',
         'eve': 'evening (18:00 -> midnight)', 'on': 'overnight (midnight -> 09:30)', 'nxt': "next day's cash session (09:30 -> 16:00)", 'day': 'held to the close (09:59 -> 16:00)'}
DIR = [('pm', 'D1'), ('eve', 'D2'), ('on', 'D3'), ('nxt', 'D4')]
ACT = [('lrng_pm', 'A1'), ('lrng_eve', 'A2'), ('lvol_pm', 'A3'), ('lvol_eve', 'A4')]
SHAPE = {'ext_in': 'the extreme against the opening was already in by 09:59', 'close_with': 'closed beyond the 09:59 price, the opening\'s way',
         'close_third': 'closed in the third of the day\'s range on the opening\'s side', 'pm_new_ext': 'the afternoon made a new extreme the opening\'s way',
         'pm_broke': 'the afternoon broke the morning\'s other extreme', 'mfe': 'largest move its way 09:59-16:00 (ADR20)', 'mae': 'largest move against 09:59-16:00 (ADR20)'}


# ---------------------------------------------------------------- the day table (no side, no sign)
def grid(B):
    """Trade date x session minute arrays of open / high / low / close / volume (NaN where no bar), the date's contract ('' if more than one)
    and the calendar date (New York) of its first bar."""
    sm = (B.clock.to_numpy() - 1 - 1080) % 1440; keep = sm < 1380
    days, di = np.unique(B.trade_date.to_numpy(), return_inverse=True); G = {}
    for c in ('open', 'high', 'low', 'close', 'volume'):
        a = np.full((len(days), 1380), np.nan); a[di[keep], sm[keep]] = B[c].to_numpy(float)[keep]; G[c] = a
    g = B.groupby('trade_date', sort=True); idx = pd.DatetimeIndex(days)
    con = g.contract.first().where(g.contract.nunique() == 1, '').reindex(idx).to_numpy()
    first = pd.to_datetime(g.ns.min().reindex(idx).to_numpy(), utc=True).tz_convert(DA.ET).tz_localize(None).normalize()
    return idx, G, con, first


def close_at(C, t, back=10):
    """Close of the last bar that starts at or before session minute t, no more than `back` minutes earlier."""
    out = C[:, t].copy()
    for k in range(1, back + 1):
        m = ~np.isfinite(out)
        if not m.any() or t - k < 0:
            break
        out[m] = C[m, t - k]
    return out


def open_at(O, t, fwd=10):
    """Open of the first bar that starts at or after session minute t, no more than `fwd` minutes later."""
    out = O[:, t].copy()
    for k in range(1, fwd + 1):
        m = ~np.isfinite(out)
        if not m.any() or t + k >= O.shape[1]:
            break
        out[m] = O[m, t + k]
    return out


def span(G, a, b, need=0.5):
    """High, low and volume over session minutes a..b; NaN when fewer than half the minutes have a bar (a half day, a holiday)."""
    f = np.isfinite(G['close'][:, a:b + 1]); ok = f.sum(1) >= need * (b - a + 1)
    hi = np.where(f, G['high'][:, a:b + 1], -np.inf).max(1); lo = np.where(f, G['low'][:, a:b + 1], np.inf).min(1); vol = np.where(f, G['volume'][:, a:b + 1], 0.0).sum(1)
    return np.where(ok, hi, np.nan), np.where(ok, lo, np.nan), np.where(ok, vol, np.nan)


def day_table(B):
    """One row per trade date: the prices of prereg section 3 and each window's high / low / volume / range, plus the log of volume and
    range against the same window's median over the prior 20 trade dates (at least 10)."""
    days, G, con, first = grid(B); O, C = G['open'], G['close']
    T = pd.DataFrame({'trade_date': days, 'con': con, 'first_et': first, 'p0': open_at(O, 959), 'a': close_at(C, 1078), 'c': close_at(C, 1319), 'l': close_at(C, 1379),
                      'e0': open_at(O, 0), 'e1': close_at(C, 359), 'n0': close_at(C, 929), 'o1': open_at(O, 930)})
    for w, (a, b) in WIN.items():
        T[f'hi_{w}'], T[f'lo_{w}'], T[f'vol_{w}'] = span(G, a, b); T[f'rng_{w}'] = T[f'hi_{w}'] - T[f'lo_{w}']
        for q in ('vol', 'rng'):
            x = T[f'{q}_{w}'].where(T[f'{q}_{w}'] > 0); T[f'l{q}_{w}'] = np.log(x / x.rolling(20, min_periods=10).median().shift(1))
    T['hi_morn'], T['lo_morn'], _ = span(G, 930, 1078); T['hi_rest'], T['lo_rest'], _ = span(G, 959, 1319); T['hi_rth'], T['lo_rth'], _ = span(G, 930, 1319)
    return T


def cells(T, E):
    """E: the frozen rule's sessions (trade_date, p, s, fifth, adr). Returns one row per session with the signed direction cells (ADR20, plus =
    the opening's way), the activity cells and the day shape. Evening / overnight / next-day cells only when the next session opens at 18:00
    the same calendar day; across-the-break only inside one contract."""
    i = pd.Index(T.trade_date).get_indexer(pd.DatetimeIndex(E.trade_date)); assert (i >= 0).all()
    last = (i + 1) >= len(T); t = T.iloc[i].reset_index(drop=True); n = T.iloc[np.minimum(i + 1, len(T) - 1)].reset_index(drop=True)
    one = (t.con.to_numpy() != '')
    eve_ok = ~last & one & (n.con.to_numpy() != '') & (n.first_et.to_numpy() == t.trade_date.to_numpy()) & (n.trade_date.to_numpy() == (t.trade_date + pd.Timedelta(days=1)).to_numpy())
    same = eve_ok & (n.con.to_numpy() == t.con.to_numpy())
    s = E.s.to_numpy(float); adr = E.adr.to_numpy(float); k = np.where(one, s / adr, np.nan); up = s > 0
    v = lambda col, src=t: src[col].to_numpy(float)                                                       # noqa: E731
    Z = E[['trade_date', 'p', 's', 'fifth', 'adr']].reset_index(drop=True).copy(); Z['eve_ok'] = eve_ok
    Z['two'] = k * (v('a') - v('p0')); Z['pm'] = k * (v('c') - v('a')); Z['late'] = k * (v('l') - v('c')); Z['day'] = k * (v('c') - v('p0'))
    Z['brk'] = np.where(same, k * (v('e0', n) - v('l')), np.nan); Z['eve'] = np.where(eve_ok, k * (v('e1', n) - v('e0', n)), np.nan)
    Z['on'] = np.where(eve_ok, k * (v('n0', n) - v('e1', n)), np.nan); Z['nxt'] = np.where(eve_ok, k * (v('c', n) - v('o1', n)), np.nan)
    for q in ('lvol', 'lrng'):
        for w in ('open', 'two', 'pm'):
            Z[f'{q}_{w}'] = v(f'{q}_{w}')
        for w in ('eve', 'on'):
            Z[f'{q}_{w}'] = np.where(eve_ok, v(f'{q}_{w}', n), np.nan)

    def flag(cond, *need):
        ok = one & np.all([np.isfinite(x) for x in need], axis=0); return np.where(ok, cond.astype(float), np.nan)
    hi_o, lo_o, hi_r, lo_r, hi_m, lo_m, hi_p, lo_p, hi_d, lo_d, c, p0 = (v(x) for x in ('hi_open', 'lo_open', 'hi_rest', 'lo_rest', 'hi_morn', 'lo_morn', 'hi_pm', 'lo_pm', 'hi_rth', 'lo_rth', 'c', 'p0'))
    Z['ext_in'] = flag(np.where(up, lo_o <= lo_r, hi_o >= hi_r), lo_o, lo_r, hi_o, hi_r)
    Z['close_with'] = flag(s * (c - p0) > 0, c, p0)
    with np.errstate(invalid='ignore', divide='ignore'):
        pos = np.where(up, (c - lo_d) / (hi_d - lo_d), (hi_d - c) / (hi_d - lo_d))
    Z['close_third'] = flag(pos >= 2.0 / 3.0, pos)
    Z['pm_new_ext'] = flag(np.where(up, hi_p > hi_m, lo_p < lo_m), hi_p, hi_m, lo_p, lo_m)
    Z['pm_broke'] = flag(np.where(up, lo_p < lo_m, hi_p > hi_m), hi_p, hi_m, lo_p, lo_m)
    Z['mfe'] = np.where(one, np.where(up, hi_r - p0, p0 - lo_r) / adr, np.nan); Z['mae'] = np.where(one, np.where(up, p0 - lo_r, hi_r - p0) / adr, np.nan)
    return Z


# ---------------------------------------------------------------- statistics
def _draws(parts, nu):
    """NBOOT resamples of the blocks: for each per-block array in `parts`, the resampled totals. Chunked to bound memory."""
    rng = np.random.default_rng(SEED); out = [np.empty(NBOOT) for _ in parts]; step = max(1, min(NBOOT, 20_000_000 // max(nu, 1)))
    for a in range(0, NBOOT, step):
        pk = rng.integers(0, nu, (min(step, NBOOT - a), nu))
        for o, x in zip(out, parts):
            o[a:a + len(pk)] = x[pk].sum(1)
    return out


def _blocks(days):
    d = pd.to_datetime(pd.Series(np.asarray(days))); return [d.to_numpy(), d.dt.to_period('M').astype(str).to_numpy()]


def _sum(sets, est, n):
    """The harder of the day-block and month-block bootstraps: the wider 90% interval, the larger two-sided p."""
    p = max(min(1.0, max(2.0 * min(float((m <= 0).mean()), float((m >= 0).mean())), 2.0 / len(m))) for m in sets)
    return dict(est=float(est), lo=float(min(np.percentile(m, 5) for m in sets)), hi=float(max(np.percentile(m, 95) for m in sets)), p=float(p), se=float(max(np.std(m) for m in sets)), n=n)


def mean_stat(x, days):
    x = np.asarray(x, float); ok = np.isfinite(x); x = x[ok]
    if len(x) < 30:
        return dict(est=float(x.mean()) if len(x) else NAN, lo=NAN, hi=NAN, p=NAN, se=NAN, n=int(len(x)))
    sets = []
    for blk in _blocks(np.asarray(days)[ok]):
        u, inv = np.unique(blk, return_inverse=True); sm, ct = _draws([np.bincount(inv, weights=x, minlength=len(u)), np.bincount(inv, minlength=len(u)).astype(float)], len(u))
        sets.append(sm / np.maximum(ct, 1))
    return _sum(sets, x.mean(), int(len(x)))


def diff_stat(x, g, days):
    """Mean of x where g (events) minus mean where not g (middle); both groups resampled together by block."""
    x = np.asarray(x, float); g = np.asarray(g, bool); ok = np.isfinite(x); x, g = x[ok], g[ok]
    if g.sum() < 30 or (~g).sum() < 30:
        return dict(est=NAN, lo=NAN, hi=NAN, p=NAN, se=NAN, n=[int(g.sum()), int((~g).sum())])
    sets = []
    for blk in _blocks(np.asarray(days)[ok]):
        u, inv = np.unique(blk, return_inverse=True); f = lambda w: np.bincount(inv, weights=w, minlength=len(u))     # noqa: E731
        s1, c1, s0, c0 = _draws([f(np.where(g, x, 0.0)), f(g.astype(float)), f(np.where(g, 0.0, x)), f((~g).astype(float))], len(u))
        sets.append(s1 / np.maximum(c1, 1) - s0 / np.maximum(c0, 1))
    return _sum(sets, x[g].mean() - x[~g].mean(), [int(g.sum()), int((~g).sum())])


def holm(ps):
    ps = np.asarray(ps, float); o = np.argsort(ps); adj = np.empty(len(ps)); run = 0.0
    for r, i in enumerate(o):
        run = max(run, (len(ps) - r) * ps[i]); adj[i] = min(run, 1.0)
    return [float(a) for a in adj]


def mde(se, m=4, power=0.80):
    """Smallest effect found `power` of the time at the first Holm step of m two-sided tests."""
    return (ND.inv_cdf(1 - ALPHA / m / 2) + ND.inv_cdf(power)) * se


def power_at(effect, se, m=4):
    return 1 - ND.cdf(ND.inv_cdf(1 - ALPHA / m / 2) - abs(effect) / se)


def power_block(Z):
    """Stated before any event number: each test's standard error from EVERY session's spread (no event split beyond the counts)."""
    ev = Z.fifth.to_numpy(); mid = ((Z.p - 0.5).abs() < 0.3).to_numpy(); pw = {}
    for c, t in DIR:
        x = Z[c].to_numpy(float); ok = np.isfinite(x); se = float(np.std(x[ok]) / np.sqrt(max(int((ok & ev).sum()), 1)))
        pw[t] = dict(cell=c, sd=float(np.std(x[ok])), n=int((ok & ev).sum()), se=se, mde=mde(se), mde_pts_today=mde(se) * ADR_TODAY)
    for c, t in ACT:
        x = Z[c].to_numpy(float); ok = np.isfinite(x); ne, nm = int((ok & ev).sum()), int((ok & mid).sum()); se = float(np.std(x[ok]) * np.sqrt(1.0 / max(ne, 1) + 1.0 / max(nm, 1)))
        pw[t] = dict(cell=c, sd=float(np.std(x[ok])), n=[ne, nm], se=se, mde=mde(se))
    return pw


def analyse(Z, half=HALF):
    ev = Z.fifth.to_numpy(); dist = (Z.p - 0.5).abs().to_numpy(); mid, out = dist < 0.3, dist >= 0.4; s = Z.s.to_numpy(float); d = Z.trade_date.to_numpy(); h = d <= np.datetime64(pd.Timestamp(half))
    res = dict(n=dict(sessions=int(len(Z)), events=int(ev.sum()), long=int((ev & (s > 0)).sum()), short=int((ev & (s < 0)).sum()), outer=int(out.sum()), middle=int(mid.sum()),
                      events_with_evening=int((ev & Z.eve_ok.to_numpy()).sum())), power=power_block(Z), direction={}, activity={}, shape={})
    m = lambda x, k: float(np.nanmean(x[k])) if np.isfinite(x[k]).any() else NAN                           # noqa: E731
    for c in CELLS:
        x = Z[c].to_numpy(float); r = mean_stat(x[ev], d[ev])
        r.update(share_its_way=m((x > 0).astype(float) + np.where(np.isfinite(x), 0.0, np.nan), ev), outer=mean_stat(x[out], d[out]), middle=mean_stat(x[mid], d[mid]),
                 first_half=m(x, ev & h), second_half=m(x, ev & ~h), long_events_market=m(x, ev & (s > 0)), short_events_market=-m(x, ev & (s < 0)), every_session_market=m(x * s, np.ones(len(x), bool)),
                 pts_today=r['est'] * ADR_TODAY, usd_mnq_before_costs=2.0 * r['est'] * ADR_TODAY)
        res['direction'][c] = r
    for (c, t), a in zip(DIR, holm([res['direction'][c]['p'] for c, _ in DIR])):
        res['direction'][c].update(test=t, holm=a, verdict='SHOWN' if a < ALPHA else 'NOT SHOWN')
    em = ev | mid
    for q in ('lrng', 'lvol'):
        for w in WIN:
            c = f'{q}_{w}'; x = Z[c].to_numpy(float); r = diff_stat(x[em], ev[em], d[em]); r.update(events=m(x, ev), outer=m(x, out), middle=m(x, mid), first_half=m(x, ev & h) - m(x, mid & h), second_half=m(x, ev & ~h) - m(x, mid & ~h))
            res['activity'][c] = r
    for (c, t), a in zip(ACT, holm([res['activity'][c]['p'] for c, _ in ACT])):
        res['activity'][c].update(test=t, holm=a, verdict='SHOWN' if a < ALPHA else 'NOT SHOWN')
    for c in SHAPE:
        x = Z[c].to_numpy(float); r = diff_stat(x[em], ev[em], d[em]); r.update(events=m(x, ev), outer=m(x, out), middle=m(x, mid), long_events=m(x, ev & (s > 0)), short_events=m(x, ev & (s < 0)))
        res['shape'][c] = r
    return res


def show(root, res):
    n = res['n']; print(f"===== {root}: sessions with a reading {n['sessions']}, events {n['events']} (long {n['long']}, short {n['short']}; with a same-day evening {n['events_with_evening']}), outer tenth {n['outer']}, middle {n['middle']}")
    print('POWER (from every session\'s spread, before any event number; first Holm step of 4, 80%):')
    for t, p in res['power'].items():
        print(f"   {t} {p['cell']}: spread {p['sd']:.3f}, n {p['n']}, standard error {p['se']:.4f}, smallest effect found 80% of the time {p['mde']:.4f}" + (f" ADR20 = {p['mde_pts_today']:.0f} points today; a carry as large as the two-hour drift (+0.031) is SHOWN {power_at(0.031, p['se']):.0%} of the time" if 'mde_pts_today' in p else ' (log ratio)'))
    print('DIRECTION (ADR20, plus = the opening\'s way; events mean [90% interval], two-sided p):')
    for c, lab in CELLS.items():
        r = res['direction'][c]; o, md = r['outer'], r['middle']
        print(f"   {lab}: {r['est']:+.4f} [{r['lo']:+.4f}, {r['hi']:+.4f}] p {r['p']:.4f}" + (f" Holm {r['holm']:.4f} {r['test']} {r['verdict']}" if 'test' in r else '') + f" n {r['n']} | {r['pts_today']:+.1f} pts today, ${r['usd_mnq_before_costs']:+.0f} per MNQ before costs | its way {r['share_its_way']:.3f} | "
              f"outer tenth {o['est']:+.4f} [{o['lo']:+.4f}, {o['hi']:+.4f}] n {o['n']} | middle {md['est']:+.4f} [{md['lo']:+.4f}, {md['hi']:+.4f}] n {md['n']} | halves {r['first_half']:+.4f} / {r['second_half']:+.4f} | "
              f"market direction: after UP openings {r['long_events_market']:+.4f}, after DOWN openings {r['short_events_market']:+.4f}, every session {r['every_session_market']:+.4f}")
    print('VOLUME AND RANGE (log of the ratio to the same window\'s prior-20-session median; events minus middle [90% interval], two-sided p):')
    for c, r in res['activity'].items():
        q, w = c.split('_'); pct = lambda x: f'{(np.exp(x) - 1) * 100:+.1f}%'                              # noqa: E731
        print(f"   {'range' if q == 'lrng' else 'volume'}, {WNAME[w]}: events {pct(r['events'])} vs normal, outer tenth {pct(r['outer'])}, middle {pct(r['middle'])} | events minus middle {r['est']:+.4f} [{r['lo']:+.4f}, {r['hi']:+.4f}] p {r['p']:.4f}"
              + (f" Holm {r['holm']:.4f} {r['test']} {r['verdict']}" if 'test' in r else '') + f" n {r['n']} | halves {r['first_half']:+.4f} / {r['second_half']:+.4f}")
    print('DAY SHAPE (events / outer tenth / middle; events minus middle [90% interval]):')
    for c, lab in SHAPE.items():
        r = res['shape'][c]; print(f"   {lab}: {r['events']:.3f} / {r['outer']:.3f} / {r['middle']:.3f} | {r['est']:+.4f} [{r['lo']:+.4f}, {r['hi']:+.4f}] | long events {r['long_events']:.3f}, short events {r['short_events']:.3f}", flush=True)


def run():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_after.txt')
    if not os.path.exists(mk):
        lk = dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ+ES 1-min bars, full sessions (explore history rows 290-296 already read): the registered 09:59 opening events and the middle sessions', kind='EXPLORE', tests=8,
                  label='Row 299: after a one-sided opening half hour: direction of the afternoon / evening / overnight / next cash session (4 two-sided tests on the events) and range / volume of the afternoon and evening against ordinary openings (4 tests); day shape and other windows descriptive',
                  script='scripts/edge_plan/opening_half_hour_after.py', prereg=PREREG, claimSlug=CLAIM, ref='opening_half_hour_20261204_after1', notes={'direction_tests': DIR, 'activity_tests': ACT, 'holm': 'within each family of 4 at 0.05', 'descriptive': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']) + '\n')
    print('look', open(mk).read().strip(), flush=True); res = {}
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); E = V.table(B, SPEC['clock'], SPEC['reading']); T = day_table(B); Z = cells(T, E)
        print(f"{root}: trade dates {len(T)} ({T.trade_date.min().date()} .. {T.trade_date.max().date()}), with more than one contract {int((T.con == '').sum())}", flush=True)
        del B, T; gc.collect(); Z.to_parquet(os.path.join(OUT, f'after_{root}.parquet')); res[root] = analyse(Z); show(root, res[root])
    json.dump(res, open(os.path.join(OUT, 'after.json'), 'w'), indent=1, default=float)


# ---------------------------------------------------------------- selftest (synthetic only)
def asynth(n_days, seed, plant=False):
    """stitched_1m-like FULL sessions (18:00 the calendar day before .. 16:59, 1,380 minutes), pure noise. plant: on ~40% of days the bars
    09:30-09:58 drift one way; that afternoon carries on the same way with 0.5x the noise and 0.6x the volume; the same evening gives back."""
    rng = np.random.default_rng(seed); n = 1380; days = pd.bdate_range('2012-01-03', periods=n_days)
    h = np.where(rng.random(n_days) < 0.4, rng.choice([-1.0, 1.0], n_days), 0.0); r = rng.normal(0, 1.0, (n_days, n)); vs = np.ones((n_days, n))
    for d in range(n_days if plant else 0):
        if h[d]:
            r[d, 930:959] += h[d] * 0.35; r[d, 1079:1320] = r[d, 1079:1320] * 0.5 + h[d] * 0.03; vs[d, 1079:1320] = 0.6
            if d + 1 < n_days and (days[d + 1] - days[d]).days == 1:
                r[d + 1, 0:360] -= h[d] * 0.04
    c = 3000.0 + np.cumsum(r.ravel()); o = np.r_[3000.0, c[:-1]]
    t0 = np.repeat([pd.Timestamp((d - pd.Timedelta(days=1)).strftime('%Y-%m-%d') + ' 18:00', tz=DA.ET).tz_convert('UTC').as_unit('ns').value for d in days], n)
    av, bv = rng.integers(40, 160, n_days * n) * vs.ravel(), rng.integers(40, 160, n_days * n) * vs.ravel()
    return pd.DataFrame({'ts_utc': pd.to_datetime(t0 + np.tile(np.arange(n), n_days) * V.NS, utc=True), 'contract': 'NQH12', 'open': o, 'high': np.maximum(o, c) + 0.25, 'low': np.minimum(o, c) - 0.25,
                         'close': c, 'volume': av + bv, 'bid_volume': bv, 'ask_volume': av, 'trade_date': np.repeat(days, n)})


def selftest():
    d = asynth(60, 1); days = pd.DatetimeIndex(sorted(d.trade_date.unique())); tue = [x for x in days[30:] if x.dayofweek == 1][0]; fri = [x for x in days[30:] if x.dayofweek == 4][0]
    et = d.ts_utc.dt.tz_convert(DA.ET).dt.tz_localize(None); at = lambda day, hm: pd.Timestamp(day.strftime('%Y-%m-%d') + ' ' + hm)   # noqa: E731
    d = d[~et.isin([at(tue, '11:58'), at(tue, '18:00')])].reset_index(drop=True); et = d.ts_utc.dt.tz_convert(DA.ET).dt.tz_localize(None)   # two missing bars: the fallbacks are used
    T = day_table(V.frame_from(d)); E1 = pd.DataFrame({'trade_date': [tue, fri], 'p': [0.9, 0.9], 's': [1, 1], 'fifth': [True, True], 'adr': [50.0, 50.0]}); Z = cells(T, E1); z = Z.iloc[0]
    px = lambda day, hm, col: float(d.loc[et == at(day, hm), col].iloc[0])                                 # noqa: E731
    w = lambda day, a, b: d[(et >= at(day, a)) & (et <= at(day, b))]                                       # noqa: E731
    nx = tue + pd.Timedelta(days=1)
    want = dict(two=px(tue, '11:57', 'close') - px(tue, '09:59', 'open'), pm=px(tue, '15:59', 'close') - px(tue, '11:57', 'close'), late=px(tue, '16:59', 'close') - px(tue, '15:59', 'close'),
                brk=px(tue, '18:01', 'open') - px(tue, '16:59', 'close'), eve=px(tue, '23:59', 'close') - px(tue, '18:01', 'open'), on=px(nx, '09:29', 'close') - px(tue, '23:59', 'close'),
                nxt=px(nx, '15:59', 'close') - px(nx, '09:30', 'open'), day=px(tue, '15:59', 'close') - px(tue, '09:59', 'open'))
    for k, x in want.items():
        assert abs(z[k] - x / 50.0) < 1e-9, (k, z[k], x / 50.0)
    prior = [x for x in days if x < tue][-20:]; pmv = lambda day: w(day, '11:59', '15:59').volume.sum(); pmr = lambda day: w(day, '11:59', '15:59').high.max() - w(day, '11:59', '15:59').low.min()   # noqa: E731
    assert abs(z.lvol_pm - np.log(pmv(tue) / np.median([pmv(x) for x in prior]))) < 1e-9 and abs(z.lrng_pm - np.log(pmr(tue) / np.median([pmr(x) for x in prior]))) < 1e-9
    evv = lambda day: w(day, '18:00', '23:59').volume.sum(); prior_e = [x - pd.Timedelta(days=1) for x in days if x <= tue][-20:]                                                       # noqa: E731
    prior_e = [x for x in days if x <= tue][-20:]; evd = lambda td: d[(d.trade_date == td) & (et < at(td, '00:00'))].volume.sum()                                                       # noqa: E731
    assert abs(z.lvol_eve - np.log(evv(tue) / np.median([evd(x) for x in prior_e]))) < 1e-9
    am, rest, pmw = w(tue, '09:30', '11:58'), w(tue, '09:59', '15:59'), w(tue, '11:59', '15:59'); op = w(tue, '09:30', '09:58')
    assert z.ext_in == float(op.low.min() <= rest.low.min()) and z.pm_new_ext == float(pmw.high.max() > am.high.max()) and z.pm_broke == float(pmw.low.min() < am.low.min())
    assert abs(z.mfe - (rest.high.max() - px(tue, '09:59', 'open')) / 50.0) < 1e-9 and abs(z.mae - (px(tue, '09:59', 'open') - rest.low.min()) / 50.0) < 1e-9
    f = Z.iloc[1]; assert np.isfinite(f.pm) and all(np.isnan(f[k]) for k in ('brk', 'eve', 'on', 'nxt', 'lvol_eve', 'lrng_on')) and not f.eve_ok and z.eve_ok
    print('S1 every cell equals a brute-force recount from explicit timestamps (a missing 11:58 bar falls back to 11:57, a missing 18:00 bar to 18:01); a Friday has no evening cells')
    Zf = cells(T, E1.assign(s=-1)); sig = list(CELLS); act = [c for c in Z.columns if c.startswith(('lvol_', 'lrng_'))]
    assert np.allclose(Zf[sig].iloc[0].to_numpy(float), -Z[sig].iloc[0].to_numpy(float)) and np.allclose(Zf[act].iloc[0].to_numpy(float), Z[act].iloc[0].to_numpy(float)) and abs(Zf.mfe.iloc[0] - z.mae) < 1e-12
    T2 = T.copy(); T2.loc[T2.trade_date == nx, 'con'] = 'NQM12'; z2 = cells(T2, E1).iloc[0]; assert np.isnan(z2.brk) and abs(z2.eve - z.eve) < 1e-12
    print('S2 flipping the side flips every direction cell and leaves volume and range unchanged; no across-the-break cell over a contract change')
    pool = {c: [] for c, _ in DIR}; apool = {c: [] for c, _ in ACT}
    for seed in range(11, 35):
        B = V.frame_from(asynth(160, seed)); Zn = cells(day_table(B), V.table(B, SPEC['clock'], SPEC['reading'])); ev = Zn.fifth.to_numpy(); mid = ((Zn.p - 0.5).abs() < 0.3).to_numpy()
        for c in pool:
            pool[c].append(Zn[c].to_numpy(float)[ev])
        for c in apool:
            x = Zn[c].to_numpy(float); apool[c].append((x[ev & np.isfinite(x)], x[mid & np.isfinite(x)]))
    for c, x in pool.items():
        x = np.concatenate(x); x = x[np.isfinite(x)]; se = x.std() / np.sqrt(len(x)); print('S3 no signal, 24 seeds pooled, %s: %+.4f (n %d, se %.4f)' % (c, x.mean(), len(x), se)); assert len(x) > 750 and abs(x.mean()) < 3 * se
    for c, x in apool.items():
        a, b = np.concatenate([q[0] for q in x]), np.concatenate([q[1] for q in x]); se = np.sqrt(a.var() / len(a) + b.var() / len(b)); print('S3 no signal, %s events minus middle: %+.4f (se %.4f)' % (c, a.mean() - b.mean(), se)); assert abs(a.mean() - b.mean()) < 3 * se
    B = V.frame_from(asynth(400, 3, plant=True)); res = analyse(cells(day_table(B), V.table(B, SPEC['clock'], SPEC['reading'])), half='2012-11-01'); D, A = res['direction'], res['activity']
    print('S4 planted (afternoon carries on, evening gives back, quieter afternoon): D1 %+.3f %s | D2 %+.3f %s | A1 %+.3f %s | A3 %+.3f %s | D3 %+.3f %s | D4 %+.3f %s' % (
        D['pm']['est'], D['pm']['verdict'], D['eve']['est'], D['eve']['verdict'], A['lrng_pm']['est'], A['lrng_pm']['verdict'], A['lvol_pm']['est'], A['lvol_pm']['verdict'], D['on']['est'], D['on']['verdict'], D['nxt']['est'], D['nxt']['verdict']))
    assert D['pm']['verdict'] == 'SHOWN' and D['pm']['est'] > 0.05 and D['eve']['verdict'] == 'SHOWN' and D['eve']['est'] < -0.05 and A['lrng_pm']['verdict'] == 'SHOWN' and A['lrng_pm']['est'] < 0 and A['lvol_pm']['verdict'] == 'SHOWN' and A['lvol_pm']['est'] < -0.1
    assert np.allclose(holm([0.01, 0.04, 0.03, 0.5]), [0.04, 0.09, 0.09, 0.5]) and abs(mde(0.013) - (2.4977 + 0.8416) * 0.013) < 1e-4 and abs(power_at(mde(0.01), 0.01) - 0.80) < 1e-9
    assert abs(diff_stat(np.r_[np.ones(40), np.zeros(40)], np.r_[np.ones(40, bool), np.zeros(40, bool)], pd.bdate_range('2012-01-03', periods=80))['est'] - 1.0) < 1e-12
    print('S5 Holm and the power arithmetic ok (first Holm step of 4 two-sided tests: z 2.498 + 0.842)')
    print('selftest: 5/5 pass')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'run']); a = ap.parse_args()
    {'selftest': selftest, 'run': run}[a.stage]()


if __name__ == '__main__':
    main()
