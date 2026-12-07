"""Register row 368 (docs/TPO_VALUE_EDGE_PREREG_20261207.md section 14): HOW an edge is defended, the larger direction, and the break out of the channel.
The user, 2026-12-07 (after row 366 / 367): 'at the point where it's coming back a second and third time, is it making higher lows or lower lows? ... it doesn't make
sense to defend against the higher timeframe chart ... consider getting in at the break of the new level ... once it breaks to the upside of that channel, it's
probably gonna run ... a jolt of some kind that's bigger than the previous two or three jolts in that channel'.

The tests of the four known edges are row 366's own (edge_retest.find_all, imported, not rewritten: hr-022). Everything is in the side's own frame (FB.frames: a
ceiling is mirrored into a floor), prices in ticks, NQ cash sessions 2016-09-09..2025-05-16.

READINGS, each known before the entry bar opens:
  hl      a later test (2nd on) against the previous test of the same edge that day: +1 HIGHER LOW (the poke went less deep), -1 LOWER LOW, 0 the same tick.
  with5   the larger direction: sign of (yesterday's cash close - the cash close 5 sessions before it), times the side: +1 the defence is WITH it, -1 AGAINST.
  exp_y   yesterday's cash range over its own ADR20, against the 250 sessions before it: +1 top third (an EXPANSION day), -1 bottom third, 0 between.
THE CHANNEL BREAK: once an edge has held 2 numbered tests, the channel top is the highest high since the first test's reclaim. The break bar is the first minute
that CLOSES above it while the edge is still defended (no poke left unreclaimed for 30 minutes; a minute that belongs to a poke is never the break bar); entry at the next minute's open, WITH the break. One per edge,
side and day. JOLT (minute form, used for the outcome-blind count): the break bar's open-to-close move is bigger than every earlier minute's in the channel.

Stages: selftest | count (OUTCOME-BLIND: bars and ticks up to each entry only) | power | null <lo> <hi> | dryrun | run (logs ONE look first, hr-023) | audit.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_defence.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edge_retest as ER  # noqa: E402

TV, FB, GS, L, V, M = ER.TV, ER.FB, ER.GS, ER.L, ER.V, ER.M
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'edge_defence')
MIN_TESTS, DIR_N, EXP_WIN, EXP_MIN, FAMILY_TESTS, ALPHA, DSH = 2, 5, 250, 100, 8, 0.10, ER.DSH
GROUP = ['trade_date', 'f', 'kind']


def visit_low(Lo, k, j):
    """The lowest tick of one test: from the poke bar through the reclaim bar."""
    return int(Lo[k:j + 1].min())


def channel_break(et, O, H, Lo, C, level, tests, last_entry, reclaim=FB.RECLAIM, min_tests=MIN_TESTS):
    """Pure. `tests` = [(num, k, j)] of ONE side of ONE edge that day (local indices, in order). Returns None, or the first bar after the reclaim of test
    `min_tests` that closes above every high since the first test's reclaim, while the edge is still defended and an entry bar exists by `last_entry`."""
    if len(tests) < min_tests:
        return None
    j1, jm, n_ = tests[0][2], tests[min_tests - 1][2], len(et); top = int(H[j1:jm + 1].max()); b = jm + 1
    while b + 1 < n_ and et[b + 1] <= last_entry:
        if Lo[b] < level:                                                          # a poke: reclaimed in time, or the edge gave way and the channel is over
            j = b
            while j < n_ and et[j] - et[b] <= reclaim and not C[j] > level:
                j += 1
            if not (j < n_ and et[j] - et[b] <= reclaim):
                return None
            top = max(top, int(H[b:j + 1].max())); b = j + 1; continue
        if C[b] > top:
            return dict(b=b, n=sum(1 for t in tests if t[2] < b), top=top, j1=j1, jolt=int(C[b] - O[b]), jolt_prev=int((C[j1:b] - O[j1:b]).max()))
        top = max(top, int(H[b])); b += 1
    return None


def rolling_third(x, win=EXP_WIN, min_prior=EXP_MIN):
    """Pure, causal. For each value: +1 at or over the upper-third cut of the `win` values BEFORE it, -1 at or under the lower-third cut, 0 between, NaN with fewer
    than `min_prior` earlier finite values."""
    x = np.asarray(x, float); out = np.full(len(x), np.nan)
    for i in range(len(x)):
        p = x[max(0, i - win):i]; p = p[np.isfinite(p)]
        if len(p) >= min_prior and np.isfinite(x[i]):
            lo, hi = np.quantile(p, [1 / 3, 2 / 3]); out[i] = 1.0 if x[i] >= hi else (-1.0 if x[i] <= lo else 0.0)
    return out


def day_context(close, rng, adr):
    """Pure. Per session, from EARLIER sessions only: dir5 = sign(close[i-1] - close[i-1-DIR_N]); exp_y = rolling third of (range / ADR20) of session i-1."""
    close, rng, adr = (np.asarray(v, float) for v in (close, rng, adr)); n = len(close); d = np.full(n, np.nan); e = np.full(n, np.nan); third = rolling_third(rng / adr)
    for i in range(n):
        if i - 1 - DIR_N >= 0:
            d[i] = np.sign(close[i - 1] - close[i - 1 - DIR_N])
        if i >= 1:
            e[i] = third[i - 1]
    return d, e


def context_table(Z, D):
    c, h, l = (Z[x].to_numpy() for x in ('close', 'high', 'low')); close = np.array([c[r.i1 - 1] for r in D.itertuples()], float)
    rng = np.array([h[r.i0:r.i1].max() - l[r.i0:r.i1].min() for r in D.itertuples()], float); d, e = day_context(close, rng, D.adr.to_numpy(float))
    return pd.DataFrame({'trade_date': D.trade_date.to_numpy(), 'dir5': d, 'exp_y': e})


def add_readings(Z, D, X):
    """OUTCOME-BLIND. Row 366's tests with the three readings."""
    fr = FB.frames(Z); X = X.sort_values(GROUP + ['num'], kind='stable').reset_index(drop=True); X['low'] = [visit_low(fr[int(r.f)][2], int(r.ik), int(r.ij)) for r in X.itertuples()]
    prev = X.groupby(GROUP)['low'].shift(1); X['hl'] = np.where(prev.notna(), np.sign(X.low - prev), np.nan); X['depth_adr'] = (X.level - X.low) / X.adr
    X = X.merge(context_table(Z, D), on='trade_date', how='left'); X['with5'] = X.f * X.dir5
    h, l = Z.high.to_numpy(), Z.low.to_numpy(); raw = np.array([l[int(r.ik):int(r.ij) + 1].min() if r.f == 1 else h[int(r.ik):int(r.ij) + 1].max() for r in X.itertuples()])   # second method: raw bars
    assert (X.low.to_numpy() == raw * X.f.to_numpy()).all(); pr = pd.Series(raw).groupby([X[c] for c in GROUP]).shift(1); hl2 = np.where(pr.notna(), np.sign(raw - pr) * X.f.to_numpy(), np.nan)
    assert np.array_equal(X.hl.to_numpy(), hl2, equal_nan=True); C2 = _context_second(Z, D).set_index('trade_date').loc[X.trade_date.to_numpy()]
    assert np.array_equal(X.dir5.to_numpy(), C2.dir5.to_numpy(), equal_nan=True) and np.array_equal(X.exp_y.to_numpy(), C2.exp_y.to_numpy(), equal_nan=True); X.attrs['checked'] = len(X)
    return X


def find_breaks(Z, D, X):
    """OUTCOME-BLIND. One channel break per edge, side and day (the first after `MIN_TESTS` held tests); the same entry bar and side counts once."""
    fr, et_all = FB.frames(Z), Z.et.to_numpy(); span = {r.trade_date: (r.i0, r.i1) for r in D.itertuples()}; rows = []; o, h, l, c = (Z[x].to_numpy() for x in ('open', 'high', 'low', 'close')); n_chk = 0
    for (td, f, kind), g in X.sort_values('num', kind='stable').groupby(GROUP, sort=False):
        i0, i1 = span[td]; O, H, Lo, C = (x[i0:i1] for x in fr[int(f)]); r0 = g.iloc[0]
        ts_ = [(int(r.num), int(r.ik) - i0, int(r.ij) - i0) for r in g.itertuples()]; ev = channel_break(et_all[i0:i1], O, H, Lo, C, int(r0.level), ts_, FB.LAST_ENTRY)
        e2 = _break_second(et_all[i0:i1], o[i0:i1], h[i0:i1], l[i0:i1], c[i0:i1], int(f) * int(r0.level), ts_, FB.LAST_ENTRY, int(f) == 1); n_chk += 1
        assert (ev is None and e2 is None) or (ev is not None and e2 == (ev['b'], ev['n'], int(f) * ev['top'])), (td, f, kind, ev, e2)
        if ev is not None:                                                         # the jolt again on the raw bars (review J231, optional 1)
            up = int(f) * (c[i0 + ev['j1']:i0 + ev['b'] + 1] - o[i0 + ev['j1']:i0 + ev['b'] + 1]); assert ev['jolt'] == int(up[-1]) and ev['jolt_prev'] == int(up[:-1].max()), (td, f, kind)
        if ev is not None:
            b = ev['b']; rows.append(dict(kind=kind, f=int(f), trade_date=td, adr=float(r0.adr), level=int(r0.level), n=ev['n'], top=ev['top'], ib=i0 + b, ie=i0 + b + 1, et_b=int(et_all[i0 + b]),
                                         et_j1=int(et_all[i0 + ev['j1']]), et_j2=int(et_all[int(g.iloc[MIN_TESTS - 1].ij)]), height_adr=(ev['top'] - int(r0.level)) / float(r0.adr), jolt=ev['jolt'], jolt_prev=ev['jolt_prev'], is_jolt=ev['jolt'] > ev['jolt_prev']))
    Bk = ER.uniq(pd.DataFrame(rows)).reset_index(drop=True); Bk.attrs['checked'] = n_chk
    return Bk


def _mde(d1, d2=None, z=None):
    """The house convention (row 366): standard deviation 0.15 of ADR20 a DAY. One arm against zero, or a gap between two arms. One-sided 0.10 / FAMILY_TESTS, 80% power."""
    from scipy.stats import norm
    z = norm.ppf(1 - ALPHA / FAMILY_TESTS) + norm.ppf(0.80) if z is None else z
    return float(z * DSH * (1 / d1 + (0 if d2 is None else 1 / d2)) ** 0.5)


def _load_tests(Z, D, R, T):
    X = pd.read_parquet(os.path.join(ER.OUT, 'tests_flow.parquet')); n = len(ER.find_all(Z, D, R, T, check=False)); assert n == len(X) == 11816, (n, len(X))   # row 366's counted population
    return X


def count():
    Z, D, R, T = ER._load(); X = add_readings(Z, D, _load_tests(Z, D, R, T)); n_x = X.attrs['checked']; B0 = find_breaks(Z, D, X); n_b = B0.attrs['checked']   # merge() drops attrs: read the counts first
    Bk = add_ticks(B0.merge(context_table(Z, D), on='trade_date', how='left')); Bk['with5'] = Bk.f * Bk.dir5
    print('second method (raw bars, no mirroring; pandas for the day readings and the ticks): tests', n_x, 'edge-day-sides searched for a break', n_b, 'tick readings', Bk.attrs['ticks_checked'], '| mismatches 0')
    os.makedirs(OUT, exist_ok=True); X.to_parquet(os.path.join(OUT, 'tests_readings.parquet')); Bk.to_parquet(os.path.join(OUT, 'breaks.parquet'))
    Lt = ER.uniq(X[X.num >= 2]); days = lambda A: int(A.trade_date.nunique()); yrs = (pd.Timestamp(TV.HI) - pd.Timestamp(TV.LO)).days / 365.25; out = {}   # noqa: E731
    def line(lab, A, **kw):                                                        # noqa: E306
        out[lab] = dict(n=len(A), days=days(A), a_year=round(len(A) / yrs, 1), **kw); print(f"{lab:46s} n {len(A):5d}  days {days(A):4d}  a year {len(A) / yrs:6.1f}", kw or '')
    line('later tests (2nd on), one entry bar once', Lt)
    for lab, m in (('  higher low', Lt.hl == 1), ('  lower low', Lt.hl == -1), ('  same tick', Lt.hl == 0), ('  with the 5-day direction', Lt.with5 == 1), ('  against it', Lt.with5 == -1),
                   ('  with + higher low', (Lt.with5 == 1) & (Lt.hl == 1)), ('  with + lower low', (Lt.with5 == 1) & (Lt.hl == -1)), ('  against + higher low', (Lt.with5 == -1) & (Lt.hl == 1)),
                   ('  against + lower low', (Lt.with5 == -1) & (Lt.hl == -1)), ('  after an expansion day', Lt.exp_y == 1), ('  after a narrow day', Lt.exp_y == -1), ('  floors (longs)', Lt.f == 1), ('  ceilings (shorts)', Lt.f == -1)):
        line(lab, Lt[m])
    line('channel breaks (2+ held tests)', Bk, height_adr_median=round(float(Bk.height_adr.median()), 3), minutes_from_test2_median=float((Bk.et_b - Bk.et_j2).median()))
    for lab, m in (('  with a jolt (minute form)', Bk.is_jolt), ('  no jolt', ~Bk.is_jolt), ('  with a jolt (30 seconds, ticks)', Bk.is_jolt30 == 1), ('  at 2 tests', Bk.n == 2), ('  at 3 tests', Bk.n == 3), ('  at 4+ tests', Bk.n >= 4),
                   ('  breaks with the 5-day direction', Bk.with5 == 1), ('  breaks against it', Bk.with5 == -1), ('  jolt + with', Bk.is_jolt & (Bk.with5 == 1)), ('  breaks after an expansion day', Bk.exp_y == 1),
                   ('  breaks, delta with the break (top third)', Bk.cd_third == 1), ('  breaks, volume surge (top third)', Bk.vol_third == 1), ('  breaks with a tick reading', Bk.cd.notna()),
                   ('  breaks from floors (longs)', Bk.f == 1), ('  breaks from ceilings (shorts)', Bk.f == -1)):
        line(lab, Bk[m])
    for k in ER.KINDS:
        line(f'  breaks at {k}', Bk[Bk.kind == k])
    for a, b_ in ((2016, 2019), (2020, 2022), (2023, 2025)):
        y = pd.to_datetime(Bk.trade_date).dt.year; line(f'  breaks {a}-{b_}', Bk[(y >= a) & (y <= b_)])
    json.dump(out, open(os.path.join(OUT, 'count.json'), 'w'), indent=1); power(out)


def power(out=None):
    out = json.load(open(os.path.join(OUT, 'count.json'))) if out is None else out
    d = lambda k: out[k]['days']; res = {}                                          # noqa: E731
    for lab, m in (('Q1 higher low minus lower low', _mde(d('  higher low'), d('  lower low'))), ('Q2 with minus against the 5-day direction', _mde(d('  with the 5-day direction'), d('  against it'))),
                   ('Q3 all channel breaks, above zero', _mde(d('channel breaks (2+ held tests)'))), ('   (described: breaks with a jolt, above zero)', _mde(d('  with a jolt (minute form)'))),
                   ('   (described: jolt minus no jolt)', _mde(d('  with a jolt (minute form)'), d('  no jolt')))):
        res[lab] = dict(mde_adr=round(m, 4), hold_rate_points=round(100 * m / (2 * DSH), 1)); print(f"{lab:46s} smallest findable {m:.4f} of ADR20 = {100 * m / (2 * DSH):.1f} in 100 of hold rate", '| powered (<= 0.015)' if m <= 0.015 else '')
    json.dump(res, open(os.path.join(OUT, 'power.json'), 'w'), indent=1)


def selftest():
    n = 0; et = np.arange(600, 614); A = lambda *r: tuple(np.array(c) for c in zip(*r))   # noqa: E731
    # floor at 100. test 1: poke bar 1, reclaim bar 2 (low 97). bounce to 131. test 2: bar 5 pokes and reclaims (low 99). channel top = 131.
    base = [(110, 112, 108, 110), (110, 111, 98, 99), (99, 104, 97, 103), (103, 130, 103, 128), (128, 131, 120, 121), (121, 122, 99, 101), (101, 115, 101, 114)]
    tests = [(1, 1, 2), (2, 5, 5)]
    O, H, Lo, C = A(*base, (114, 140, 113, 138), (138, 139, 137, 138))             # bar 7 closes 138 > 131: the break; its move +24 is NOT bigger than bar 3's +25
    ev = channel_break(et[:9], O, H, Lo, C, 100, tests, 700); assert ev == dict(b=7, n=2, top=131, j1=2, jolt=24, jolt_prev=25), ev; n += 1
    assert visit_low(Lo, 1, 2) == 97 and visit_low(Lo, 5, 5) == 99; n += 1          # test 2 made a HIGHER low
    O, H, Lo, C = A(*base, (114, 141, 113, 140), (140, 141, 139, 140))             # the same with a +26 break bar: a jolt
    ev = channel_break(et[:9], O, H, Lo, C, 100, tests, 700); assert ev['b'] == 7 and ev['jolt'] == 26 and ev['jolt'] > ev['jolt_prev']; n += 1
    assert channel_break(et[:9], O, H, Lo, C, 100, tests[:1], 700) is None; n += 1  # one held test only: no channel yet
    assert channel_break(et[:8], O[:8], H[:8], Lo[:8], C[:8], 100, tests, 700) is None; n += 1   # the break bar is the last bar: no entry bar
    assert channel_break(et[:9], O, H, Lo, C, 100, tests, 607) is None; n += 1      # the entry bar (608) would be after the last entry time
    O, H, Lo, C = A(*base, (114, 135, 113, 120), (120, 136, 119, 134), (134, 135, 133, 134))   # bar 7 WICKS to 135 and closes 120: no break, top becomes 135; bar 8 closes 134 < 135: still none
    assert channel_break(et[:10], O, H, Lo, C, 100, tests, 700) is None; n += 1
    O, H, Lo, C = A(*base, (114, 115, 95, 96), (96, 97, 94, 95), (95, 99, 94, 98), (98, 140, 98, 139), (139, 140, 138, 139), (139, 150, 139, 148), (148, 149, 147, 148))   # a poke at 607 not reclaimed within 2 minutes: gave way
    assert channel_break(et[:14], O, H, Lo, C, 100, tests, 700, reclaim=2) is None; n += 1
    # reclaimed at 610 (3 minutes). A bar that belongs to a poke, its reclaim bar included, is never a break bar: its high (140) joins the channel top. Bar 12 closes 148 > 140: the break.
    # (My first hand case here expected the reclaim bar itself, bar 10, as the break; that was my error, not the code's: corrected before any real number was read.)
    assert channel_break(et[:14], O, H, Lo, C, 100, tests, 700, reclaim=3) == dict(b=12, n=2, top=140, j1=2, jolt=9, jolt_prev=41); n += 1
    assert channel_break(et[:12], O[:12], H[:12], Lo[:12], C[:12], 100, tests, 700, reclaim=3) is None; n += 1   # without bars 12 and 13: bar 11 closes 139, not above 140
    d, e = day_context([10, 11, 12, 13, 14, 15, 14, 9], [1] * 8, [1] * 8); assert np.isnan(d[:6]).all() and d[6] == 1 and d[7] == 1; n += 1   # d[6]: close[5] - close[0] = +5; d[7]: close[6] - close[1] = +3
    d, e = day_context([10, 11, 12, 13, 14, 15, 9, 9], [1] * 8, [1] * 8); assert d[7] == -1; n += 1                                        # close[6] - close[1] = -2
    x = list(range(1, 121)); t = rolling_third(x, win=250, min_prior=100); assert np.isnan(t[:100]).all() and t[100] == 1 and t[119] == 1; n += 1   # a rising series is always in its own top third
    t = rolling_third([5.0] * 100 + [1.0, 5.0, 9.0], win=250, min_prior=100); assert t[100] == -1 and t[102] == 1; n += 1
    rng = [1.0] * 100 + [3.0, 1.0]; d, e = day_context([1.0] * 102, rng, [1.0] * 102); assert np.isnan(e[100]) or e[100] in (-1, 0, 1); assert e[101] == 1; n += 1   # session 101 comes after the big session 100
    # the second method on the same hand case, as a floor and mirrored into a ceiling
    O, H, Lo, C = A(*base, (114, 140, 113, 138), (138, 139, 137, 138)); assert _break_second(et[:9], O, H, Lo, C, 100, tests, 700, True) == (7, 2, 131); n += 1
    assert _break_second(et[:9], -O, -Lo, -H, -C, -100, tests, 700, False) == (7, 2, -131); n += 1
    # ticks: channel [0, 120 s), break minute [120, 180 s). With-side contracts 2 + 1 + 4 = 7, against 3 + 2 = 5: delta 2 / 12. Channel 12 contracts in 2 minutes = 6 a minute; break minute 10: 1.667.
    # last trade before each 10-second mark, channel: 100 100 102 102 101 101 101 105 105 105 104 104 104 -> largest 30-second rise +4; break minute: 104 110 110 110 112 112 111 -> +6.
    S = 1_000_000; tk = [(-5, 100, 1, 1), (5, 100, 2, 1), (15, 102, 3, -1), (35, 101, 1, 1), (65, 105, 4, 1), (95, 104, 2, -1), (125, 110, 5, 1), (155, 112, 3, -1), (175, 111, 2, 1)]
    ts, px, sz, sd = (np.array(c) for c in zip(*tk)); ts = ts * S; got = tick_readings(ts, px, sz, sd, 0, 120 * S, 1); assert np.allclose(got, (2 / 12, 10 / 6, 6.0, 4.0)), got; n += 1
    got = tick_readings(ts, px, sz, sd, 0, 120 * S, -1); assert np.allclose(got, (-2 / 12, 10 / 6, -1.0, 1.0)), got; n += 1     # the short side: the largest 30-second FALL
    Tt = pd.DataFrame({'ts_us': ts, 'tk': px, 'size': sz, 'side': sd}); assert np.allclose(_ticks_second(Tt, 0, 120 * S, 1), (2 / 12, 10 / 6, 6.0, 4.0)) and np.allclose(_ticks_second(Tt, 0, 120 * S, -1), (-2 / 12, 10 / 6, -1.0, 1.0)); n += 1
    print('selftest:', n, 'cases pass')



# ---------------------------------------------------------------- the second method (raw bars, no mirroring) and the tick readings; all outcome-blind
def _break_second(et, o, h, l, c, level, tests, last_entry, floor, reclaim=FB.RECLAIM, min_tests=MIN_TESTS):
    """The channel-break rule again on the RAW bars with explicit floor / ceiling inequalities (`level` raw). None or (break bar, tests held, raw channel top)."""
    if len(tests) < min_tests:
        return None
    beyond = (lambda i: l[i] < level) if floor else (lambda i: h[i] > level); back = (lambda i: c[i] > level) if floor else (lambda i: c[i] < level)
    far = (lambda a, b: int(h[a:b].max())) if floor else (lambda a, b: int(l[a:b].min())); past = (lambda i, top: c[i] > top) if floor else (lambda i, top: c[i] < top); worse = max if floor else min
    j1, jm = tests[0][2], tests[min_tests - 1][2]; top = far(j1, jm + 1); i = jm + 1
    while True:
        if i + 1 >= len(et) or et[i + 1] > last_entry:
            return None
        if beyond(i):
            cand = [j for j in range(i, len(et)) if et[j] - et[i] <= reclaim and back(j)]
            if not cand:
                return None
            top = worse(top, far(i, cand[0] + 1)); i = cand[0] + 1; continue
        if past(i, top):
            return (i, sum(1 for t in tests if t[2] < i), top)
        top = worse(top, far(i, i + 1)); i += 1


def _context_second(Z, D):
    c, h, l = (Z[x].to_numpy() for x in ('close', 'high', 'low')); S = pd.DataFrame({'trade_date': D.trade_date.to_numpy(), 'close': [float(c[r.i1 - 1]) for r in D.itertuples()],
                                                                                    'ratio': [float(h[r.i0:r.i1].max() - l[r.i0:r.i1].min()) / float(r.adr) for r in D.itertuples()]})
    S['dir5'] = np.sign(S.close.shift(1) - S.close.shift(1 + DIR_N)); prior = S.ratio.shift(1).rolling(EXP_WIN, min_periods=EXP_MIN); lo, hi = prior.quantile(1 / 3), prior.quantile(2 / 3)
    third = pd.Series(np.where(lo.isna() | S.ratio.isna(), np.nan, np.where(S.ratio >= hi, 1.0, np.where(S.ratio <= lo, -1.0, 0.0)))); S['exp_y'] = third.shift(1)
    return S[['trade_date', 'dir5', 'exp_y']]


def tick_readings(ts, px, sz, sd, t1, tb, f, step=10_000_000, win=3):
    """Pure. One day's trades (sorted by time; px in ticks), the channel [t1, tb) and the break minute [tb, tb + 60 s), side f. Returns (cd, vol_x, jolt30, jolt30_prev):
    cd = (aggressor contracts WITH the break - against) / all aggressor contracts in the channel; vol_x = the break minute's contracts over the channel's contracts a
    minute; jolt30 = the largest 30-second move with the break inside the break minute, jolt30_prev the largest inside the channel before it (last trade at each 10-second mark)."""
    a, b, e = np.searchsorted(ts, [t1, tb, tb + 60_000_000]); w, ag = int(sz[a:b][sd[a:b] == f].sum()), int(sz[a:b][sd[a:b] == -f].sum()); cd = (w - ag) / (w + ag) if w + ag > 0 else np.nan
    mins = (tb - t1) / 60e6; vol_x = int(sz[b:e].sum()) / (int(sz[a:b].sum()) / mins) if b > a and mins > 0 else np.nan
    def best(g0, g1):                                                              # noqa: E306
        g = np.arange(g0, g1 + 1, step); idx = np.searchsorted(ts, g, side='left') - 1          # the last trade strictly BEFORE each mark
        if len(g) <= win or idx[0] < 0:
            return np.nan
        p = px[idx] * f; return float((p[win:] - p[:-win]).max())
    return cd, vol_x, best(tb, tb + 60_000_000), best(t1, tb)


def _ticks_second(T, t1, tb, f, step=10_000_000, win=3):
    W = T[(T.ts_us >= t1) & (T.ts_us < tb)]; g = W.groupby('side')['size'].sum(); w, ag = int(g.get(f, 0)), int(g.get(-f, 0)); cd = (w - ag) / (w + ag) if w + ag > 0 else np.nan
    vb = int(T[(T.ts_us >= tb) & (T.ts_us < tb + 60_000_000)]['size'].sum()); mins = (tb - t1) / 60e6; vol_x = vb / (int(W['size'].sum()) / mins) if len(W) and mins > 0 else np.nan
    def best(g0, g1):                                                              # noqa: E306
        G = pd.merge_asof(pd.DataFrame({'ts_us': np.arange(g0, g1 + 1, step, dtype=np.int64)}), T[['ts_us', 'tk']], on='ts_us', direction='backward', allow_exact_matches=False)
        if len(G) <= win or G.tk.isna().iloc[0]:
            return np.nan
        return float((G.tk.shift(-win) - G.tk).mul(f).max())
    return cd, vol_x, best(tb, tb + 60_000_000), best(t1, tb)


def add_ticks(Bk):
    """OUTCOME-BLIND. Each break day's tick file once, never past the break minute (the entry is the next minute's open)."""
    Bk = Bk.reset_index(drop=True); N = len(Bk); out = np.full((N, 4), np.nan); day = pd.to_datetime(Bk.trade_date).dt.strftime('%Y-%m-%d').to_numpy(); n_chk = 0
    for d in np.unique(day):
        assert d <= TV.HI, d; p = os.path.join(ER.TICKS, d + '.parquet')
        if not os.path.exists(p):
            continue
        T = pd.read_parquet(p, columns=['ts_us', 'price', 'size', 'side']).sort_values('ts_us', kind='stable').reset_index(drop=True); T['tk'] = np.rint(T.price.to_numpy() * 4).astype(np.int64)
        ts, tk, sz, sd = (T[c].to_numpy() for c in ('ts_us', 'tk', 'size', 'side'))
        for i in np.flatnonzero(day == d):
            r = Bk.iloc[i]; t1, tb = ER.us_of(d, r.et_j1), ER.us_of(d, r.et_b); out[i] = tick_readings(ts, tk, sz, sd, t1, tb, int(r.f)); n_chk += 1
            assert np.allclose(out[i], _ticks_second(T, t1, tb, int(r.f)), equal_nan=True), (d, i, out[i])
    Bk['cd'], Bk['vol_x'], Bk['jolt30'], Bk['jolt30_prev'] = out.T; Bk['is_jolt30'] = np.where(np.isfinite(Bk.jolt30) & np.isfinite(Bk.jolt30_prev), (Bk.jolt30 > Bk.jolt30_prev).astype(float), np.nan)
    dates = pd.to_datetime(Bk.trade_date).to_numpy(); Bk['cd_third'], Bk['vol_third'] = ER.thirds(dates, Bk.cd.to_numpy()), ER.thirds(dates, Bk.vol_x.to_numpy()); Bk.attrs['ticks_checked'] = n_chk
    return Bk


# ---------------------------------------------------------------- outcomes (read only after the look is logged) and statistics
def adverse(Z, Y):
    """How far price went AGAINST the trade before it ended, as a share of the first-passage distance (1.0 = the stop)."""
    fr = FB.frames(Z); return np.array([min(1.0, max(0.0, (int(fr[int(r.f)][0][r.ie]) - int(fr[int(r.f)][2][r.ie:int(r.q) + 1].min())) / r.d)) for r in Y.itertuples()])


def _arm(A, n_tests=FAMILY_TESTS):
    r = L.summary(A.gross.to_numpy(), np.full(len(A), FB.COST_NOW), A.trade_date.to_numpy(), TV.HALF, (), A.adr.to_numpy(), None); ex = L.diff_boot(A.gross.to_numpy(), A.trade_date.to_numpy(), A.m_gross.to_numpy(), A.trade_date.to_numpy())
    halves = [None if x is None else float(x) for x in r['halves']]; both = all(x is not None and x > 0 for x in halves); p, hp = float(r['p_one']), min(1.0, n_tests * float(r['p_one'])); base = r['mean'] > 0 and ex[2] > 0 and both
    v = 'SHOWN' if base and hp <= ALPHA and ex[0] <= ALPHA else ('LEAN' if base and p <= ALPHA and ex[0] <= ALPHA else 'NOT SHOWN'); net = np.sort(A.gross.to_numpy() - FB.COST_NOW)
    return dict(verdict=v, n=len(A), days=int(A.trade_date.nunique()), net_adr=round(float(r['mean']), 4), usd=ER.usd(r['mean']), p=round(p, 4), family_p=round(hp, 4), ci90_usd=[ER.usd(x) for x in r['ci90']],
                halves=[None if x is None else round(x, 4) for x in halves], other_way_gap_usd=ER.usd(ex[2]), other_way_gap_p=round(float(ex[0]), 4), without_best10_usd=ER.usd(net[:-10].mean()) if len(net) > 30 else None)


def _gap(A, B_, col='gross', n_tests=FAMILY_TESTS):
    p, ci, d = L.diff_boot(A[col].to_numpy(), A.trade_date.to_numpy(), B_[col].to_numpy(), B_.trade_date.to_numpy()); hp = min(1.0, n_tests * p)
    return dict(verdict='SHOWN' if d > 0 and hp <= ALPHA else ('LEAN' if d > 0 and p <= ALPHA else 'NOT SHOWN'), n_a=len(A), n_b=len(B_), gap_usd=ER.usd(d), gap_hold_points=round(100 * d / (2 * DSH), 1),
                p=round(float(p), 4), family_p=round(float(hp), 4), ci90_usd=[ER.usd(x) for x in ci], other_way_p=round(float(L.diff_boot(B_[col].to_numpy(), B_.trade_date.to_numpy(), A[col].to_numpy(), A.trade_date.to_numpy())[0]), 4))


def _desc(A):
    d = ER.desc(A)
    if 'adv' in A and len(A) >= 20:
        d['against_first_median'] = round(float(A.adv.median()), 2); d['against_first_winners_median'] = round(float(A.adv[A.why == 'target'].median()), 2) if (A.why == 'target').any() else None
    return d


def _eras(A):
    y = pd.to_datetime(A.trade_date).dt.year; return {f'{a}-{b}': _desc(A[(y >= a) & (y <= b)]) for a, b in ((2016, 2019), (2020, 2022), (2023, 2025))}


def stats(Y, YB):
    Lt = ER.uniq(Y[Y.num >= 2]).copy(); hi_, lo_ = Lt[Lt.hl == 1], Lt[Lt.hl == -1]; Ld = Lt[Lt.with5.isin([1, -1])].copy(); Ld['g_side'] = Ld.gross - Ld.groupby('f').gross.transform('mean'); w_, a_ = Ld[Ld.with5 == 1], Ld[Ld.with5 == -1]
    res = dict(Q1=_gap(hi_, lo_), Q2=_gap(w_, a_, 'g_side'), Q3=_arm(YB)); D_ = {}
    D_['later tests, all'] = _desc(Lt); D_['higher low'] = _desc(hi_); D_['lower low'] = _desc(lo_); D_['with the 5-day direction'] = _desc(w_); D_['against it'] = _desc(a_)
    for f, nm in ((1, 'floors'), (-1, 'ceilings')):
        D_[f'{nm}: with'] = _desc(w_[w_.f == f]); D_[f'{nm}: against'] = _desc(a_[a_.f == f]); D_[f'{nm}: higher low'] = _desc(hi_[hi_.f == f]); D_[f'{nm}: lower low'] = _desc(lo_[lo_.f == f])
    for lab, m in (('with + higher low', (Lt.with5 == 1) & (Lt.hl == 1)), ('with + lower low', (Lt.with5 == 1) & (Lt.hl == -1)), ('against + higher low', (Lt.with5 == -1) & (Lt.hl == 1)), ('against + lower low', (Lt.with5 == -1) & (Lt.hl == -1)),
                   ('tests after an expansion day', Lt.exp_y == 1), ('tests after a middle day', Lt.exp_y == 0), ('tests after a narrow day', Lt.exp_y == -1), ('higher low at test 2', (Lt.hl == 1) & (Lt.num == 2)), ('higher low at test 3+', (Lt.hl == 1) & (Lt.num >= 3)),
                   ('lower low at test 2', (Lt.hl == -1) & (Lt.num == 2)), ('lower low at test 3+', (Lt.hl == -1) & (Lt.num >= 3))):
        D_[lab] = _desc(Lt[m])
    D_['higher low by era'] = _eras(hi_); D_['lower low by era'] = _eras(lo_); D_['with by era'] = _eras(w_); D_['against by era'] = _eras(a_)
    D_['channel breaks, all'] = _desc(YB); D_['channel breaks by era'] = _eras(YB)
    for lab, m in (('jolt (minute)', YB.is_jolt), ('no jolt (minute)', ~YB.is_jolt), ('jolt (30 seconds, ticks)', YB.is_jolt30 == 1), ('no jolt (30 seconds)', YB.is_jolt30 == 0), ('delta with the break, top third', YB.cd_third == 1),
                   ('delta middle third', YB.cd_third == 0), ('delta against the break, bottom third', YB.cd_third == -1), ('volume surge, top third', YB.vol_third == 1), ('volume middle third', YB.vol_third == 0), ('volume bottom third', YB.vol_third == -1),
                   ('break with the 5-day direction', YB.with5 == 1), ('break against it', YB.with5 == -1), ('break after an expansion day', YB.exp_y == 1), ('break after a middle day', YB.exp_y == 0), ('break after a narrow day', YB.exp_y == -1),
                   ('break at 2 tests', YB.n == 2), ('break at 3 tests', YB.n == 3), ('break at 4+ tests', YB.n >= 4), ('break from a floor (long)', YB.f == 1), ('break from a ceiling (short)', YB.f == -1),
                   ('jolt (minute) + with', YB.is_jolt & (YB.with5 == 1)), ('jolt + delta with + with the direction', YB.is_jolt & (YB.cd_third == 1) & (YB.with5 == 1))) + tuple((f'break at {k}', YB.kind == k) for k in ER.KINDS):
        D_[lab] = _desc(YB[m])
    res['described_gaps'] = {'jolt minus no jolt (minute)': _gap(YB[YB.is_jolt], YB[~YB.is_jolt], n_tests=1), 'delta top minus bottom third': _gap(YB[YB.cd_third == 1], YB[YB.cd_third == -1], n_tests=1),
                             'volume top minus bottom third': _gap(YB[YB.vol_third == 1], YB[YB.vol_third == -1], n_tests=1), 'break with minus against the direction': _gap(YB[YB.with5 == 1], YB[YB.with5 == -1], n_tests=1),
                             'tests: after expansion minus after narrow': _gap(Lt[Lt.exp_y == 1], Lt[Lt.exp_y == -1], n_tests=1), 'breaks: after expansion minus after narrow': _gap(YB[YB.exp_y == 1], YB[YB.exp_y == -1], n_tests=1)}
    for v in res['described_gaps'].values():                                       # described splits carry NO verdict: six raw splits at 0.10 give a false 'shown' more often than not
        v['verdict'] = 'described only'; del v['family_p']
    res['described'] = D_
    return res


def show(res):
    for t in ('Q1', 'Q2', 'Q3'):
        print(t, json.dumps(res[t]))
    for k, v in res['described_gaps'].items():
        print(' gap,', k + ':', json.dumps(v))
    for k, v in res['described'].items():
        print(f'  {k}:', json.dumps(v))


# ---------------------------------------------------------------- stages
def _syn(seed):
    """Made-up exact random walks (no skill by construction), the real event code, made-up tick readings."""
    B = M._fine(seed); rng = np.random.default_rng(seed); Vv = pd.DataFrame({'ns': B.ns, 'vol': rng.integers(50, 500, len(B)).astype(float)}); Z = GS.cash(B, Vv)
    T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); D = TV.day_table(Z, T); X = add_readings(Z, D, ER.find_all(Z, D, FB.refs(B, Z, T), T)); Bk = find_breaks(Z, D, X).merge(context_table(Z, D), on='trade_date', how='left')
    Bk['with5'] = Bk.f * Bk.dir5; Bk['cd'], Bk['vol_x'] = rng.uniform(-0.2, 0.2, len(Bk)), rng.uniform(0.5, 3, len(Bk)); Bk['is_jolt30'] = rng.integers(0, 2, len(Bk)).astype(float)
    Bk['cd_third'], Bk['vol_third'] = rng.integers(-1, 2, len(Bk)).astype(float), rng.integers(-1, 2, len(Bk)).astype(float)
    return Z, X, Bk


def _score(Z, X, Bk):
    Y, YB = ER.score(Z, X), ER.score(Z, Bk); Y['adv'], YB['adv'] = adverse(Z, Y), adverse(Z, YB)
    return Y, YB


def null(lo, hi):
    """No-skill check on exact random walks: every arm should read about zero before costs."""
    YS, BS, bad, n = [], [], 0, 0
    for seed in range(lo, hi):
        Z, X, Bk = _syn(seed); Y, YB = _score(Z, X, Bk)
        for A in (Y, YB):
            b, k = ER.audit_frame(Z, A); bad += b; n += k; A['seed'] = seed
        YS.append(Y); BS.append(YB)
    Y, YB = pd.concat(YS, ignore_index=True), pd.concat(BS, ignore_index=True); print('seeds', hi - lo, 'tests', len(Y), 'breaks', len(YB), '| second method: results rebuilt', n, 'mismatches', bad)
    for lab, A in (('later, higher low', Y[(Y.num >= 2) & (Y.hl == 1)]), ('later, lower low', Y[(Y.num >= 2) & (Y.hl == -1)]), ('later, with', Y[(Y.num >= 2) & (Y.with5 == 1)]), ('later, against', Y[(Y.num >= 2) & (Y.with5 == -1)]),
                   ('channel breaks, all', YB), ('breaks, jolt', YB[YB.is_jolt]), ('breaks, no jolt', YB[~YB.is_jolt]), ('breaks, with', YB[YB.with5 == 1]), ('breaks at 3+ tests', YB[YB.n >= 3])):
        R = A.pnl / A.d; per = R.groupby(A.seed).mean(); print(f"{lab:22s} n {len(A):5d} | mean {R.mean():+.4f} of the distance (se over seeds {per.std(ddof=1) / np.sqrt(len(per)):.4f}) | held {np.mean(A.why == 'target'):.3f} broke {np.mean(A.why == 'stop'):.3f}")
    assert bad == 0


def dryrun():
    YS, BS = [], []
    for seed in (900, 901, 902, 903):
        Z, X, Bk = _syn(seed); Y, YB = _score(Z, X, Bk); assert ER.audit_frame(Z, Y)[0] == 0 and ER.audit_frame(Z, YB)[0] == 0
        for A in (Y, YB):
            A['trade_date'] = A.trade_date + pd.Timedelta(days=200 * (seed - 900))
        YS.append(Y); BS.append(YB)
    res = stats(pd.concat(YS, ignore_index=True), pd.concat(BS, ignore_index=True)); show(res); json.dumps(res); print('dryrun ok (made-up walks, made-up tick readings; nothing saved)')


def run():
    lk, fx, fb = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'tests_readings.parquet'), os.path.join(OUT, 'breaks.parquet'); assert os.path.exists(fx) and os.path.exists(fb), 'run the count stage first'
    assert not os.path.exists(os.path.join(OUT, 'result.json')), 'the look is spent'; Z, D, R, T = ER._load(); X, Bk = pd.read_parquet(fx), pd.read_parquet(fb); assert max(pd.to_datetime(X.trade_date).max(), pd.to_datetime(Bk.trade_date).max()) <= pd.Timestamp(TV.HI)
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family='tpo_value_edge_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=3,
                           label="row 368: how an edge is defended (higher low against lower low on a later test), the larger direction (with against the 5-day direction), and the break out of the channel after 2 held tests",
                           script='scripts/edge_plan/edge_defence.py', prereg='docs/TPO_VALUE_EDGE_PREREG_20261207.md', claimSlug='edge_defence_20261207', ref='register row 368',
                           notes="the family's counted tests 6, 7 and 8 (x8 on each); first-passage 0.15 ADR20 each way; NQ only; bars and ticks read only up to each entry"))
    if look is None:
        sys.exit('look not logged (the ledger keeps one row per ref), nothing read')
    open(lk, 'w').write(str(look)); print('look', look); Y, YB = _score(Z, X, Bk); Y.to_parquet(os.path.join(OUT, 'scored_tests.parquet')); YB.to_parquet(os.path.join(OUT, 'scored_breaks.parquet')); res = stats(Y, YB); res['look'] = str(look)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str); show(res)


def audit():
    """After the look: every result rebuilt by the second method; the tests' results against row 366's own saved file; the events rebuilt from the bars again."""
    Z, D, R, T = ER._load(); Y, YB = pd.read_parquet(os.path.join(OUT, 'scored_tests.parquet')), pd.read_parquet(os.path.join(OUT, 'scored_breaks.parquet')); b1, n1 = ER.audit_frame(Z, Y); b2, n2 = ER.audit_frame(Z, YB)
    S = pd.read_parquet(os.path.join(ER.OUT, 'scored.parquet')); key = ['kind', 'f', 'trade_date', 'num']; J = Y.merge(S[key + ['pnl', 'why', 'm_pnl']], on=key, suffixes=('', '_366')); same = int(((J.pnl == J.pnl_366) & (J.why == J.why_366) & (J.m_pnl == J.m_pnl_366)).sum())
    X2 = add_readings(Z, D, _load_tests(Z, D, R, T)); B2 = find_breaks(Z, D, X2); k2 = ['kind', 'f', 'trade_date', 'ib', 'ie', 'n', 'top']; ev = len(B2) == len(YB) and (B2[k2].reset_index(drop=True) == YB[k2].reset_index(drop=True)).all().all()
    print(f'results rebuilt by the second method: tests {n1} mismatches {b1}; breaks {n2} mismatches {b2} | tests equal to row 366 saved results: {same} of {len(Y)} | break events rebuilt: {len(B2)} equal {bool(ev)}')
    assert b1 == 0 and b2 == 0 and same == len(Y) == len(J) and ev


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'null':
        null(int(sys.argv[2]), int(sys.argv[3]))
    else:
        {'selftest': selftest, 'count': count, 'power': power, 'dryrun': dryrun, 'run': run, 'audit': audit}.get(st, lambda: sys.exit(__doc__))()
