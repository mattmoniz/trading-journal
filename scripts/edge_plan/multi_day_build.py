"""Register row 372 (DESCRIBE ONLY; the user's multi-day read, 2026-12-07): "follow the ending point of control. the congestion points that we can fade off
possibly. and the inevitable break one way or the other"; "where the market spent a bunch of its time on previous days and where the POC ended ... and how it
kept moving day after day". Plan: docs/MULTI_DAY_BUILD_PREREG_20261207.md. NQ cash sessions on the roll-adjusted series, 2016-09-09..2025-05-16.
NO counted test, no verdict word: the look is logged with 0 tests (family tpo_value_edge_20261207).

A day's state is known at its open, from the three cash days before it:
  spread = (highest - lowest of their three ending points of control) / ADR20; BUILD = lowest third against the 250 sessions before (causal), MOVING = highest;
  the box = their highest high and lowest low.
Measured: what the day does with the box; how long until a cash close outside the box (frozen at the first day of a run); what follows that close; whether
the point of control keeps moving the way it moved; the fade of a tested box edge and the same-day break of the box (described with costs).
Stages: selftest | run | pictures [n]"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edge_defence as ED  # noqa: E402

ER, TV, FB, GS, L, V = ED.ER, ED.TV, ED.FB, ED.GS, ED.L, ED.V
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'multi_day_build')
K, CAP, AFTER, SEED = 3, 10, 3, 372
NAMES = {-1: 'BUILD', 0: 'middle', 1: 'MOVING'}


def box_state(poc, hi, lo, adr, k=K):
    """Pure. For day i, from the k days before it only: (spread of their points of control / adr[i], box top, box bottom)."""
    n = len(poc); spread, top, bot = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    for i in range(k, n):
        w = poc[i - k:i]; spread[i] = (w.max() - w.min()) / adr[i]; top[i] = hi[i - k:i].max(); bot[i] = lo[i - k:i].min()
    return spread, top, bot


def first_close_out(close, top, bot, i, cap=CAP):
    """Pure. The box of day i frozen: (days waited, side) for the first close outside it among days i..i+cap-1 (0 = day i itself), else (None, 0)."""
    for k in range(cap):
        if close[i + k] > top:
            return k, 1
        if close[i + k] < bot:
            return k, -1
    return None, 0


def run_starts(third, g):
    """Pure. The first day of every run of consecutive days in state g."""
    return [i for i in range(len(third)) if third[i] == g and (i == 0 or third[i - 1] != g)]


def keeps_moving(poc):
    """Pure. step[i] = sign of the move of the point of control from day i-1 to day i. Returns step and, for the days where it can be judged, whether the step
    repeated the one before (same1) and whether it repeated after two equal steps (same2)."""
    step = np.r_[np.nan, np.sign(np.diff(poc))]; i = np.arange(len(poc)); ok1 = (i >= 2) & (np.r_[np.nan, step[:-1]] != 0) & np.isfinite(np.r_[np.nan, step[:-1]]) & (step != 0)
    prev, prev2 = np.r_[np.nan, step[:-1]], np.r_[np.nan, np.nan, step[:-2]]; ok2 = ok1 & (prev == prev2)
    return step, (step == prev)[ok1], (step == prev)[ok2], ok1, ok2


def _m(x, usd=False):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    if len(x) < 20:
        return dict(n=int(len(x)), note='too few')
    d = dict(n=int(len(x)), mean_adr=round(float(x.mean()), 4), went_with=round(float((x > 0).mean()), 3)); se = float(x.std(ddof=1) / np.sqrt(len(x))); d['se_adr'] = round(se, 4)
    if usd:
        d['usd_after_costs'] = round(float(ER.usd(x.mean() - FB.COST_NOW)), 2); d['usd_90'] = [round(float(ER.usd(x.mean() + z * 1.645 * se - FB.COST_NOW))) for z in (-1, 1)]
    return d


def load():
    Z, D, R, T = ER._load(); D = D.reset_index(drop=True); assert pd.Timestamp(D.trade_date.max()) <= pd.Timestamp(TV.HI)
    o, h, c, td = (Z[x].to_numpy() for x in ('open', 'high', 'close', 'trade_date')); i0, i1 = D.i0.to_numpy(int), D.i1.to_numpy(int)
    assert all(td[b - 1] == td[a] and (b == len(td) or td[b] != td[a]) for a, b in zip(i0, i1)) and all(h[a:b].max() == x for a, b, x in zip(i0[:400], i1[:400], D.high.to_numpy()[:400]))
    D['close'] = c[i1 - 1]; D['o'] = o[i0]
    return Z, D


def describe(Z, D):
    poc, hi, lo, adr, C, O = (D[x].to_numpy(float) for x in ('poc', 'high', 'low', 'adr', 'close', 'o')); n = len(D); spread, top, bot = box_state(poc, hi, lo, adr); third = ED.rolling_third(spread)
    s2 = (D.poc.rolling(K).max() - D.poc.rolling(K).min()).shift(1).to_numpy() / adr; t2, b2 = D.high.rolling(K).max().shift(1).to_numpy(), D.low.rolling(K).min().shift(1).to_numpy()   # second method
    assert np.allclose(spread, s2, equal_nan=True) and np.allclose(top, t2, equal_nan=True) and np.allclose(bot, b2, equal_nan=True)
    et, zo, zh, zl, zc, ztd = (Z[x].to_numpy() for x in ('et', 'open', 'high', 'low', 'close', 'trade_date')); i0, i1 = D.i0.to_numpy(int), D.i1.to_numpy(int); res, breaks = {}, []
    for g, name in NAMES.items():
        I = np.flatnonzero(third == g); inside = (O[I] >= bot[I]) & (O[I] <= top[I]); J = I[inside]; stay = (hi[J] <= top[J]) & (lo[J] >= bot[J]); out = (C[J] > top[J]) | (C[J] < bot[J])
        A = dict(days=int(len(I)), spread_adr_median=round(float(np.median(spread[I])), 3), box_height_adr_median=round(float(np.median((top[I] - bot[I]) / adr[I])), 2), day_range_adr_median=round(float(np.median((hi[I] - lo[I]) / adr[I])), 3),
                 opens_inside=round(float(inside.mean()), 3), of_those_stayed_inside_all_day=round(float(stay.mean()), 3), poked_out_closed_back_inside=round(float((~stay & ~out).mean()), 3), closed_outside=round(float(out.mean()), 3))
        S = [i for i in run_starts(third, g) if i + CAP + AFTER < n]; W = [first_close_out(C, top[i], bot[i], i) for i in S]; ks = np.array([np.nan if k is None else k for k, s in W]); rows = []
        for i, (k, s) in zip(S, W):
            if k is None:
                continue
            b = i + k; edge = top[i] if s > 0 else bot[i]; drift = np.sign(poc[i - 1] - poc[i - K]); side = np.sign(poc[i - 1] - (top[i] + bot[i]) / 2)
            rows.append(dict(g=g, i=i, b=b, s=s, wait=k, beyond=(C[b] - edge) * s / adr[b], brk_range=(hi[b] - lo[b]) / adr[b], next_cc=(C[b + 1] - C[b]) * s / adr[b + 1], next_oc=(C[b + 1] - O[b + 1]) * s / adr[b + 1],
                             three_cc=(C[b + AFTER] - C[b]) * s / adr[b + 1], failed=any(bot[i] <= C[b + j] <= top[i] for j in range(1, AFTER + 1)), with_drift=(np.nan if drift == 0 else float(drift == s)), with_side=(np.nan if side == 0 else float(side == s))))
        Bk = pd.DataFrame(rows); breaks.append(Bk)
        Bd = dict(runs=len(S), closed_outside_the_same_day=round(float((ks == 0).mean()), 3), within_2_days=round(float((ks <= 1).mean()), 3), within_5_days=round(float((ks <= 4).mean()), 3), none_in_10_days=round(float(np.isnan(ks).mean()), 3),
                  breaks=len(Bk), up_share=round(float((Bk.s == 1).mean()), 3), close_beyond_the_edge_adr_median=round(float(Bk.beyond.median()), 3), break_day_range_adr_median=round(float(Bk.brk_range.median()), 3),
                  next_day_close_to_close=_m(Bk.next_cc), next_day_open_to_close=_m(Bk.next_oc, usd=True), three_days_close_to_close=_m(Bk.three_cc), closed_back_inside_within_3_days=round(float(Bk.failed.mean()), 3),
                  break_side_equals_the_drift_of_the_points_of_control=round(float(Bk.with_drift.mean()), 3), break_side_equals_the_half_of_the_box_the_last_point_of_control_sat_in=round(float(Bk.with_side.mean()), 3))
        fades, brks = [], []
        for i in J:                                                                # the day itself, opened inside the box: fades of a tested edge and the same-day break
            a, b_ = i0[i], i1[i]; sl = slice(a, b_); e = et[sl]; d = int(round(ER.DSH * adr[i])); sep = ER.SEP * adr[i]
            for long, ts in ((True, ER.tests(e, zo[sl], zh[sl], zl[sl], zc[sl], int(bot[i]), int(top[i]), FB.C0, 900, sep)), (False, ER.tests(e, -zo[sl], -zl[sl], -zh[sl], -zc[sl], int(-top[i]), int(-bot[i]), FB.C0, 900, sep))):
                for t in ts:
                    ie = a + int(t[2]) + 1
                    if ie < b_ and et[ie] <= FB.LAST_ENTRY:
                        pnl, why = ER._exit_second(zo, zh, zl, zc, et, ztd, ie, d, long); fades.append((int(t[0]), pnl / adr[i], why))
            cu, cd = np.flatnonzero((zc[sl] > top[i]) & (e <= 929)), np.flatnonzero((zc[sl] < bot[i]) & (e <= 929)); x = np.flatnonzero(e >= GS.EXIT_ET)
            if (len(cu) or len(cd)) and len(x):
                s = 1 if (len(cu) and (not len(cd) or cu[0] < cd[0])) else -1; f = int((cu if s == 1 else cd)[0]) + 1
                if f < x[0]:
                    brks.append((zo[a + x[0]] - zo[a + f]) * s / adr[i])
        F = pd.DataFrame(fades, columns=['num', 'r', 'why'])
        Fd = dict(tests=len(F), held=round(float((F.why == 'target').mean()), 3), broke=round(float((F.why == 'stop').mean()), 3), usd_after_costs=round(float(ER.usd(F.r.mean() - FB.COST_NOW)), 2),
                  the_other_way_usd=round(float(ER.usd(-F.r.mean() - FB.COST_NOW)), 2), all_tests=_m(F.r, usd=True), first_test=_m(F.r[F.num == 1], usd=True), later_tests=_m(F.r[F.num >= 2], usd=True)) if len(F) >= 20 else dict(tests=len(F), note='too few')
        res[name] = dict(the_day=A, the_break_of_a_frozen_box=Bd, fade_of_a_tested_box_edge_on_days_opening_inside=Fd, same_day_break_first_close_outside_by_1530_held_to_the_close=_m(brks, usd=True))
    step, same1, same2, ok1, ok2 = keeps_moving(poc); oc = (C - O) / adr; prev = np.r_[np.nan, step[:-1]]; prev2 = np.r_[np.nan, np.nan, step[:-2]]; two = (prev == prev2) & (prev != 0) & np.isfinite(prev)
    res['the point of control from day to day'] = dict(repeats_the_step_before=dict(n=int(len(same1)), share=round(float(same1.mean()), 3)), repeats_after_two_equal_steps=dict(n=int(len(same2)), share=round(float(same2.mean()), 3)),
                                                      todays_open_to_close_with_yesterdays_step=_m((oc * prev)[np.isfinite(prev) & (prev != 0)], usd=True), todays_open_to_close_after_two_equal_steps=_m((oc * prev)[two], usd=True),
                                                      move_of_the_point_of_control_adr_median={NAMES[g]: round(float(np.nanmedian((np.abs(np.r_[np.nan, np.diff(poc)]) / adr)[third == g])), 3) for g in NAMES})
    return res, pd.concat(breaks, ignore_index=True), dict(spread=spread, top=top, bot=bot, third=third)


def show(res):
    for k, v in res.items():
        print(k)
        for a, b in v.items():
            print('   ', a + ':', json.dumps(b)[:700])


def run():
    os.makedirs(OUT, exist_ok=True); lk = os.path.join(OUT, 'look.txt'); assert not os.path.exists(os.path.join(OUT, 'result.json')), 'the look is spent'; Z, D = load()
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family='tpo_value_edge_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=0,
                           label='row 372 (describe only): the multi-day build (three ending points of control bunched), its box, the close outside it and what follows; the point of control from day to day',
                           script='scripts/edge_plan/multi_day_build.py', prereg='docs/MULTI_DAY_BUILD_PREREG_20261207.md', claimSlug='multi_day_build_20261207', ref='register row 372'))
    assert look is not None, 'the look was not logged: nothing is read'; open(lk, 'w').write(str(look)); print('look', look, flush=True)
    res, Bk, st = describe(Z, D); Bk['date'] = D.trade_date.to_numpy()[Bk.i.to_numpy()]; Bk.to_parquet(os.path.join(OUT, 'breaks.parquet')); res['look'] = int(look)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); show({k: v for k, v in res.items() if k != 'look'})


def bands():
    """After the look, the same measurement again with simple error bands (one standard error of the mean; 90% = 1.645 of them; trades sharing a day make them a
    little too narrow). Asserts the figures of the look are reproduced; answers no new question."""
    Z, D = load(); res, Bk, st = describe(Z, D); R0 = json.load(open(os.path.join(OUT, 'result.json')))
    for g in NAMES.values():
        assert res[g]['the_day'] == R0[g]['the_day'] and res[g]['the_break_of_a_frozen_box']['next_day_open_to_close']['mean_adr'] == R0[g]['the_break_of_a_frozen_box']['next_day_open_to_close']['mean_adr']
        assert res[g]['fade_of_a_tested_box_edge_on_days_opening_inside']['usd_after_costs'] == R0[g]['fade_of_a_tested_box_edge_on_days_opening_inside']['usd_after_costs']
        b, f, sd = res[g]['the_break_of_a_frozen_box'], res[g]['fade_of_a_tested_box_edge_on_days_opening_inside'], res[g]['same_day_break_first_close_outside_by_1530_held_to_the_close']; q = lambda v: (v['n'], v['mean_adr'], v['se_adr'], v.get('usd_after_costs'), v.get('usd_90'))
        print(g, '| next day open to close', q(b['next_day_open_to_close']), '| next day c-c', q(b['next_day_close_to_close']), '| three days c-c', q(b['three_days_close_to_close']), '| fade all', q(f['all_tests']), '| same-day break', q(sd))
    pc = res['the point of control from day to day']; print('point of control:', {k: v for k, v in pc.items() if k.startswith('todays')})
    json.dump(res, open(os.path.join(OUT, 'result_bands.json'), 'w'), indent=1); print('the look reproduced: True')


def pictures(n=3):
    """Daily bars the way the user marks them: the box (the three days' range, frozen), a circle at each day's ending point of control, the close outside the box.
    Cases drawn by a fixed seed from the measured list of BUILD runs that broke; every case drawn is sent."""
    import edge_retest_examples as EX
    SC, plt = EX.SC, EX.plt; Z, D = load(); Bk = pd.read_parquet(os.path.join(OUT, 'breaks.parquet')); G = Bk[Bk.g == -1].sort_values('i').reset_index(drop=True)
    poc, hi, lo, C, O = (D[x].to_numpy(float) * 0.25 for x in ('poc', 'high', 'low', 'close', 'o')); dates = pd.to_datetime(D.trade_date).dt.strftime('%m-%d').to_numpy(); os.makedirs(os.path.join(OUT, 'pictures'), exist_ok=True)
    for num, j in enumerate(np.sort(np.random.default_rng(SEED).choice(len(G), size=n, replace=False)), 1):
        r = G.iloc[int(j)]; i, b, s = int(r.i), int(r.b), int(r.s); a0, a1 = max(0, i - K - 6), min(len(D), b + 6); x = np.arange(a0, a1); top, bot = hi[i - K:i].max(), lo[i - K:i].min()
        fig = plt.figure(figsize=(SC.FIG_W, 6.0), dpi=SC.DPI, facecolor=SC.BG); ax = fig.add_axes([0.14, 0.10, 0.80, 0.60]); ax.set_facecolor(SC.BG)
        ax.fill_between([i - K - 0.5, b + 0.5], bot, top, color=SC.C_BAND, alpha=0.16, lw=0, zorder=1); ax.vlines(x, lo[a0:a1], hi[a0:a1], color=SC.TXT2, lw=2.2, zorder=3)
        ax.hlines(O[a0:a1], x - 0.28, x, color=SC.TXT2, lw=1.4, zorder=3); ax.hlines(C[a0:a1], x, x + 0.28, color=SC.TXT, lw=1.4, zorder=3)
        ax.plot(x, poc[a0:a1], 'o', ms=7, mfc='none', mec=SC.C_BAND, mew=1.6, zorder=5); ax.plot([b], [C[b]], '^' if s > 0 else 'v', ms=10, color=SC.C_TGT, zorder=6)
        tk = x[::max(1, len(x) // 6)]; ax.set_xticks(tk); ax.set_xticklabels(dates[tk]); ax.tick_params(colors=SC.TXT2, labelsize=SC.FS_TICK + 1); ax.grid(color=SC.GRID, lw=0.5, alpha=0.6)
        for sp in ax.spines.values():
            sp.set_color(SC.GRID)
        w3 = poc[i - K:i].max() - poc[i - K:i].min(); nd = (C[b + 1] - C[b]) * s; yr = str(D.trade_date.iloc[i])[:4]
        fig.text(0.05, 0.965, f"{str(D.trade_date.iloc[i])[:10]}: a build, then the break", color=SC.TXT, fontsize=SC.FS_TITLE, fontweight='bold', ha='left', va='top')
        for q, (txt, col) in enumerate(((f"circles: each day's ending point of control", SC.TXT2), (f"three in a row within {w3:.0f} pts; box = those days' range", SC.TXT2),
                                         (f"closed {'above' if s > 0 else 'below'} the box {'the same day' if r.wait == 0 else str(int(r.wait)) + ' day(s) later'} (triangle)", SC.TXT),
                                         (f"the day after: {nd:+.0f} pts in the break's direction", SC.TXT), (f"daily bars, {yr}; prices roll-adjusted", SC.TXT2))):
            fig.text(0.05, 0.915 - 0.040 * q, txt, color=col, fontsize=SC.FS_BODY, ha='left', va='top')
        name = f"build_{num:02d}_{str(D.trade_date.iloc[i])[:10]}.png"; fig.savefig(os.path.join(OUT, 'pictures', name), dpi=SC.DPI, facecolor=SC.BG); plt.close(fig); print(name, 'wait', int(r.wait), 'side', s, 'next day', round(float(nd), 1), flush=True)


def selftest():
    poc = np.array([10., 12, 11, 30, 31, 29, 50]); hi = poc + 5; lo = poc - 5; adr = np.full(7, 10.); sp, top, bot = box_state(poc, hi, lo, adr)
    assert np.isnan(sp[:3]).all() and np.isclose(sp[3], 0.2) and top[3] == 17 and bot[3] == 5 and np.isclose(sp[6], 0.2) and top[6] == 36 and bot[6] == 24 and np.isclose(sp[4], 1.9)   # 1 only the three days before
    cl = np.array([10., 11, 12, 13, 18, 12, 4, 30]); assert first_close_out(cl, 17, 5, 3, cap=4) == (1, 1) and first_close_out(cl, 20, 5, 3, cap=4) == (3, -1) and first_close_out(cl, 20, 3, 3, cap=4) == (None, 0)   # 2 the wait and the side
    assert first_close_out(cl, 12.5, 5, 3, cap=4) == (0, 1)                                                                                         # 3 the first day itself can be the break
    th = np.array([np.nan, -1, -1, 0, -1, 1, 1, -1]); assert run_starts(th, -1) == [1, 4, 7] and run_starts(th, 1) == [5] and run_starts(th, 0) == [3]   # 4 first days of runs
    st, s1, s2, ok1, ok2 = keeps_moving(np.array([1., 2, 3, 4, 3, 3, 5])); assert list(st[1:]) == [1, 1, 1, -1, 0, 1] and list(s1) == [True, True, False] and list(s2) == [True, False]   # 5 steps: a flat day is not judged, nor the day after it
    n = 390; et = np.arange(570, 960); o = np.full(n, 1010); h = np.full(n, 1012); l = np.full(n, 1008); c = np.full(n, 1010); l[30] = 995; c[30] = 998; o[31] = 998; c[31] = 1005; l[31] = 997; h[50] = 1100
    ts = ER.tests(et, o, h, l, c, 1000, 2000, FB.C0, 900, 20.0); assert len(ts) >= 1 and int(ts[0][0]) == 1 and int(ts[0][2]) == 31, ts                    # 6 the imported test rule: tuple = (number, poke bar, reclaim bar, ...)
    td = np.zeros(n, int); assert ER._exit_second(o, h, l, c, et, td, 32, 50, True) == (50, 'target')                                                    # 7 the imported exit: ticks and the word
    l2 = l.copy(); h2 = np.full(n, 1012); l2[60] = 900; assert ER._exit_second(o, h2, l2, c, et, td, 32, 50, True) == (-50, 'stop') and ER._exit_second(o, h2, l, c, et, td, 32, 50, True)[1] == 'time'   # 8 stop; time
    print('selftest: 8 cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    {'selftest': selftest, 'run': run, 'bands': bands, 'pictures': lambda: pictures(int(sys.argv[2]) if len(sys.argv) > 2 else 3)}[st]()
