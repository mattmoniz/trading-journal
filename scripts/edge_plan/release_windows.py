"""Row 594: before, during and after a scheduled report. Six windows on row 592's 66 kept cells. Prereg docs/RELEASE_WINDOWS_PREREG_20261215.md (frozen).
Reuses release_grid.py (Bars, load_bars, adr20, scan, draw_masks, SPECS, clock.json; hr-022).
  selftest   synthetic checks of the window arithmetic and the weekday control
  run        the counted test (needs RELEASE_WINDOWS_LOOK_ID)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_windows.py <stage>"""
import json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan'))
import release_grid as RG  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_windows'); os.makedirs(OUT, exist_ok=True)
WINDOWS = ['DAY_BEFORE', 'PRE_2H', 'DURING', 'UNWIND', 'REST_OF_DAY', 'NEXT_DAY']
UNCOND = {'DAY_BEFORE', 'PRE_2H', 'OVERNIGHT'}
AX = RG.AX; MIN = RG.MIN


def mins(clock): return int(clock[:2]) * 60 + int(clock[3:])


def at(days, hm_min):
    """UTC ns of New York wall minute hm_min (minutes after midnight) on each date."""
    return RG.ns((pd.DatetimeIndex(days) + pd.to_timedelta(hm_min, unit='min')).tz_localize(RG.ET).tz_convert('UTC'))


def neighbours(sess, days):
    """prev / next session date of each date (NaT where none)."""
    s = pd.DatetimeIndex(sess); i = s.searchsorted(pd.DatetimeIndex(days))
    prev = pd.DatetimeIndex([s[k - 1] if k > 0 else pd.NaT for k in i])
    j = s.searchsorted(pd.DatetimeIndex(days), side='right'); nxt = pd.DatetimeIndex([s[k] if k < len(s) else pd.NaT for k in j])
    return prev, nxt


def window_values(B, A, sess, clock, days):
    """Per date: dict window -> (signal, entry, exit, adr). Unconditional windows have signal = +1."""
    c = mins(clock); prev, nxt = neighbours(sess, days); out = {}
    def pa(d, m): return np.where(pd.isna(d), np.nan, B.price_at(at(d.fillna(days[0]), m)))
    def oa(d, m): return np.where(pd.isna(d), np.nan, B.open_at(at(d.fillna(days[0]), m)))
    adr = A.reindex(days).to_numpy(); adr_next = A.reindex(nxt).to_numpy(); adr_prev = A.reindex(prev).to_numpy()
    one = np.ones(len(days))
    out['DAY_BEFORE'] = (one, oa(prev, 570), pa(prev, 955), adr_prev)
    out['PRE_2H'] = (one, oa(days, c - 120), pa(days, c - 5), adr)
    out['DURING'] = (pa(days, c + 1) - pa(days, c), oa(days, c + 1), pa(days, c + 5), adr)
    out['UNWIND'] = (pa(days, c) - pa(days, c - 60), oa(days, c + 5), pa(days, c + 60), adr)
    out['REST_OF_DAY'] = (pa(days, c + 60) - pa(days, c), oa(days, c + 60), pa(days, 955), adr)
    out['NEXT_DAY'] = (pa(days, 960) - pa(prev, 960), oa(nxt, 570), pa(nxt, 955), adr_next)
    o5, o1, o2 = RG.offsets(clock)   # row 595: row 592's after-the-first-5-minutes windows, on every listed date
    out['AFTER_1H'] = (pa(days, c + 5) - pa(days, c), oa(days, c + 5), pa(days, c + o1), adr)
    out['AFTER_2H'] = (pa(days, c + 5) - pa(days, c), oa(days, c + 5), pa(days, c + o2), adr)
    # row 601 (Gemini review 2026-12-15): OVERNIGHT = the report day's own session open (18:00 ET the calendar day before; Sunday 18:00 for a Monday) -> 5 min before the release.
    # Gemini proposed prev 16:00; the session open is used instead so the hold stays inside ONE trading session (the prop account must be flat by 16:59; hr-035, documented in the prereg).
    t18 = at(pd.DatetimeIndex(days) - pd.Timedelta(days=1), 18 * 60); i = np.searchsorted(B.st, t18); ic = np.minimum(i, len(B.st) - 1)
    first_ok = (i < len(B.st)) & (B.st[ic] - t18 <= 30 * RG.MIN)
    out['OVERNIGHT'] = (one, np.where(first_ok, B.open[ic], np.nan), pa(days, c - 5), adr)
    return out


def xs(sig, en, ex, adr):
    s = np.sign(sig); s = np.where(s == 0, np.nan, s)
    pts = s * (ex - en); return pts / adr, pts


def weekday_pool(kept_dates, O):
    """Ordinary days limited to the weekdays the report uses (>= 10% of its kept dates)."""
    wd = pd.DatetimeIndex(kept_dates).dayofweek; share = pd.Series(wd).value_counts(normalize=True)
    use = set(share[share >= 0.10].index); return O & np.isin(AX.dayofweek, list(use))


def collect(cells, clk):
    """Load one market at a time; X[(rep, root, window)] = (x on AX, pts on AX)."""
    X = {}
    for root in RG.MARKETS:
        reps = [r for r, m in cells if m == root]
        if not reps: continue
        df = RG.load_bars(root, ['open', 'high', 'low', 'close']); A = RG.adr20(df); B = RG.Bars(df)
        sess = pd.DatetimeIndex(sorted(df.trade_date.unique())); sess = sess[sess.dayofweek < 5]; days = sess
        for clock in sorted({RG.CLOCK[r] for r in reps}):
            W = window_values(B, A, sess, clock, days)
            for w, (sig, en, ex, adr) in W.items():
                x, p = xs(sig, en, ex, adr); xa = pd.Series(x, index=days).reindex(AX).to_numpy(); pa_ = pd.Series(p, index=days).reindex(AX).to_numpy()
                for r in reps:
                    if RG.CLOCK[r] == clock: X[(r, root, w)] = (xa, pa_)
        del df, B
    return X


WINDOWS_ALL = WINDOWS + ['AFTER_1H', 'AFTER_2H']


def run_all(cal=None, reports=None, out_name='release_windows_all', seed_tag=595, look=None, windows=None):
    """Row 595 (docs/RELEASE_WINDOWS_ALL_PREREG_20261215.md): every report x every market x 8 windows on EVERY listed date (no volume screen).
    Row 596 (release_ism.py) calls it with its own calendar (ISM rows added), reports, output folder and seed tag; defaults = row 595 exactly."""
    look = look or os.environ.get('RELEASE_WINDOWS_ALL_LOOK_ID') or sys.exit('refused: RELEASE_WINDOWS_ALL_LOOK_ID not set')
    print('look', look); out_dir = os.path.join(ROOT, 'scratch', 'edge_plan', out_name); os.makedirs(out_dir, exist_ok=True)
    if cal is None: cal = RG.with_shared(pd.read_csv(os.path.join(RG.OUT, 'calendar.csv'), parse_dates=['date']))
    reports = reports or RG.REPORTS; listed = RG.listed_by_clock(cal); windows = windows or WINDOWS_ALL
    O = {c: ~AX.isin(listed[c]) for c in RG.CLOCKS}; per = np.where(AX <= RG.PICK_END, 0, 1); years = AX.year.to_numpy(); K = RG.K_NULL
    cells = [(r, m) for r in reports for m in RG.MARKETS]; X = collect(cells, None)
    real = {}; null_max = np.full(K, -np.inf); null_cnt2 = np.zeros(K); null_cnt1 = np.zeros(K)
    for r in reports:
        c = RG.CLOCK[r]; cr = cal[(cal.report == r) & cal.date.isin(AX)]
        kept = [dict(date=str(d.date()), n_at_clock=int(n)) for d, n in zip(cr.date, cr.n_at_clock)]; a, _ = RG.single_mask(kept)
        Ow = weekday_pool([k['date'] for k in kept], O[c]); es_ok = np.isfinite(X[(r, 'ES', 'PRE_2H')][0])
        nby = pd.Series([pd.Timestamp(k['date']).year for k in kept]).value_counts().to_dict()
        M = RG.draw_masks(nby, Ow & es_ok, years, K, np.random.default_rng([RG.SEED, seed_tag, reports.index(r)]))
        for m in RG.MARKETS:
            for w in windows:
                x, pts = X[(r, m, w)]; ok = np.isfinite(x) & (a > 0)
                if (ok & (per == 0)).sum() < RG.MIN_PICK or (ok & (per == 1)).sum() < RG.MIN_CHECK: real[(r, m, w)] = dict(none=True, reason='too few dates'); continue
                X2 = np.vstack([x, x]); sc = RG.scan(X2, per, Ow, a[None, :], False)
                real[(r, m, w)] = dict(none=True) if sc['none'][0] else detail(sc, x, pts, per, Ow, a, m)
                if w in UNCOND and not real[(r, m, w)].get('none'): real[(r, m, w)]['dir'] = 'LONG' if real[(r, m, w)]['dir'] == 'WITH' else 'SHORT'
                tc = RG.scan(X2, per, Ow, M, True)['check_t']; tcf = np.where(np.isfinite(tc), tc, -np.inf)
                null_max = np.fmax(null_max, tcf); null_cnt2 += tcf >= 2; null_cnt1 += tcf >= 1
    live = {k: v for k, v in real.items() if not v.get('none')}
    q_max = float(np.quantile(null_max, 0.9)); q2 = float(np.quantile(null_cnt2, 0.9)); rmax = max(v['check_t'] for v in live.values())
    for v in live.values(): v['pass'] = bool(v['check_t'] > q_max and v['halves_ok'] and v['usd_trade'] > 0); v['trial'] = bool(v['usd_trade'] > 0 and v['halves_ok'] and v['check_t'] >= 1)
    n2 = sum(v['check_t'] >= 2 for v in live.values()); n1 = sum(v['check_t'] >= 1 for v in live.values())
    passes = sorted([k for k, v in live.items() if v['pass']], key=lambda k: -live[k]['check_t']); trials = sorted([k for k, v in live.items() if v['trial']], key=lambda k: -live[k]['check_t'])
    verdict = 'PASS' if passes else ('LEAN' if n2 > q2 else 'NOT SHOWN')
    res = dict(look_id=look, verdict=verdict, n_cells=len(live), n_too_few=sum(1 for v in real.values() if v.get('reason')), null_q90_max_t=q_max, real_max_t=rmax,
               null_share_max_ge_real=float((null_max >= rmax).mean()), count_t_ge_2=int(n2), null_q90_count_t_ge_2=q2, count_t_ge_1=int(n1),
               null_median_count_t_ge_1=float(np.median(null_cnt1)), passing=['/'.join(k) for k in passes], trial_cells=['/'.join(k) for k in trials], cells={'/'.join(k): v for k, v in real.items()})
    json.dump(RG.clean(res), open(os.path.join(out_dir, 'result.json'), 'w'), indent=1)
    print(f"cells {len(live)} (too few dates: {res['n_too_few']}); largest CHECK t {rmax:.2f} vs null q90 {q_max:.2f} (null share >= real {res['null_share_max_ge_real']:.3f})")
    print(f"t >= 2: {n2} (null q90 {q2:.0f}); t >= 1: {n1} (null median {res['null_median_count_t_ge_1']:.0f});  VERDICT {verdict};  passing: {res['passing']}")
    print(f'trial cells ({len(trials)}), top 45:')
    for k in trials[:45]:
        v = live[k]; print(f"  {'/'.join(k):26s} {v['dir']:7s} PICKt {v['pick_t']:5.2f} CHECKt {v['check_t']:5.2f} n {v['n_check']:3d} halves {v['halves'][0]:+.3f}/{v['halves'][1]:+.3f} $ {v['usd_trade']:+8.2f}")


def detail(sc, x, pts, per, O, mask, root):
    X2 = np.vstack([x, x]); P2 = np.vstack([pts, pts]); return RG.real_detail(sc, X2, P2, per, O, mask, root)


def run():
    look = os.environ.get('RELEASE_WINDOWS_LOOK_ID') or sys.exit('refused: RELEASE_WINDOWS_LOOK_ID not set')
    print('look', look)
    cal, clk, O, cells = RG.load_grid(); per = np.where(AX <= RG.PICK_END, 0, 1); years = AX.year.to_numpy()
    X = collect(cells, clk); K = RG.K_NULL
    real = {}; null_max = np.full(K, -np.inf); null_cnt2 = np.zeros(K); null_cnt1 = np.zeros(K)
    for r in RG.REPORTS:
        rc = [m for rr, m in cells if rr == r]
        if not rc: continue
        c = RG.CLOCK[r]; kept = clk['reports'][r]['kept']; a, _ = RG.single_mask(kept)
        Ow = weekday_pool([k['date'] for k in kept], O[c])
        es_ok = np.isfinite(X[(r, 'ES', 'PRE_2H')][0]) if (r, 'ES', 'PRE_2H') in X else np.ones(len(AX), bool)
        nby = pd.Series([pd.Timestamp(k['date']).year for k in kept]).value_counts().to_dict()
        M = RG.draw_masks(nby, Ow & es_ok, years, K, np.random.default_rng([RG.SEED, 594, RG.REPORTS.index(r)]))
        for m in rc:
            for w in WINDOWS:
                x, pts = X[(r, m, w)]; X2 = np.vstack([x, x])
                sc = RG.scan(X2, per, Ow, a[None, :], False)
                real[(r, m, w)] = dict(none=True) if sc['none'][0] else detail(sc, x, pts, per, Ow, a, m)
                if w in UNCOND and not real[(r, m, w)].get('none'): real[(r, m, w)]['dir'] = 'LONG' if real[(r, m, w)]['dir'] == 'WITH' else 'SHORT'
                tc = RG.scan(X2, per, Ow, M, True)['check_t']; tcf = np.where(np.isfinite(tc), tc, -np.inf)
                null_max = np.fmax(null_max, tcf); null_cnt2 += tcf >= 2; null_cnt1 += tcf >= 1
    live = {k: v for k, v in real.items() if not v.get('none')}
    q_max = float(np.quantile(null_max, 0.9)); q2 = float(np.quantile(null_cnt2, 0.9))
    for v in live.values(): v['pass'] = bool(v['check_t'] > q_max and v['halves_ok'] and v['usd_trade'] > 0); v['trial'] = bool(v['usd_trade'] > 0 and v['halves_ok'] and v['check_t'] >= 1)
    n2 = sum(v['check_t'] >= 2 for v in live.values()); n1 = sum(v['check_t'] >= 1 for v in live.values())
    passes = [k for k, v in live.items() if v['pass']]; trials = sorted([k for k, v in live.items() if v['trial']], key=lambda k: -live[k]['check_t'])
    verdict = 'PASS' if passes else ('LEAN' if n2 > q2 else 'NOT SHOWN')
    by_w = {w: dict(cells=sum(1 for k in live if k[2] == w), pos_check=sum(1 for k, v in live.items() if k[2] == w and v['check_t'] > 0),
                    trial=sum(1 for k in trials if k[2] == w), mean_check_t=float(np.mean([v['check_t'] for k, v in live.items() if k[2] == w]))) for w in WINDOWS}
    out = dict(look_id=look, verdict=verdict, n_cells=len(live), null_q90_max_t=q_max, real_max_t=max(v['check_t'] for v in live.values()),
               null_share_max_ge_real=float((null_max >= max(v['check_t'] for v in live.values())).mean()), count_t_ge_2=int(n2), null_q90_count_t_ge_2=q2,
               count_t_ge_1=int(n1), null_median_count_t_ge_1=float(np.median(null_cnt1)), null_q90_count_t_ge_1=float(np.quantile(null_cnt1, 0.9)),
               passing=['/'.join(k) for k in passes], trial_cells=['/'.join(k) for k in trials], by_window=by_w,
               cells={'/'.join(k): v for k, v in real.items()})
    json.dump(RG.clean(out), open(os.path.join(OUT, 'result.json'), 'w'), indent=1)
    print(f"cells {len(live)}; largest CHECK t {out['real_max_t']:.2f} vs null q90 {q_max:.2f} (share of null grids >= real: {out['null_share_max_ge_real']:.2f})")
    print(f"t >= 2: {n2} (null q90 {q2:.0f}); t >= 1: {n1} (null median {out['null_median_count_t_ge_1']:.0f}, q90 {out['null_q90_count_t_ge_1']:.0f});  VERDICT {verdict}")
    print('by window:'); [print(' ', w, v) for w, v in by_w.items()]
    print(f'trial cells ({len(trials)}):')
    for k in trials:
        v = live[k]; print(f"  {'/'.join(k):26s} {v['dir']:7s} PICKt {v['pick_t']:5.2f} CHECKt {v['check_t']:5.2f} n {v['n_check']:3d} halves {v['halves'][0]:+.3f}/{v['halves'][1]:+.3f} $ {v['usd_trade']:+8.2f}")


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    day = '2019-03-08'; ov = {'08:29': (100, 100, 100, 100), '08:30': (100, 106, 100, 105), '08:31': (105, 105, 104, 104), '08:34': (104, 104, 103, 103),
                              '08:35': (102, 102, 102, 102), '09:29': (101, 101, 101, 101), '09:30': (100, 100, 100, 100), '15:54': (90, 90, 90, 90)}
    df = RG.mk_bars(day, base=100.0, over=ov, lo='06:00', hi='16:30'); B = RG.Bars(df)
    A = pd.Series([10.0], index=pd.DatetimeIndex([day])); sess = pd.DatetimeIndex([day]); W = window_values(B, A, sess, '08:30', sess)
    sig, en, ex, adr = W['DURING']; chk('DURING: signal = close 08:30 bar (105) - close 08:29 bar (100) = +5; entry open 08:31 (105); exit close 08:34 (103)', sig[0] == 5 and en[0] == 105 and ex[0] == 103)
    x, p = xs(sig, en, ex, adr); chk('DURING WITH x = (103-105)/10 = -0.2', abs(x[0] + 0.2) < 1e-12)
    sig, en, ex, _ = W['REST_OF_DAY']; chk('REST_OF_DAY: signal = close 09:29 (101) - close 08:29 (100) = +1; entry open 09:30 (100); exit close 15:54 (90)', sig[0] == 1 and en[0] == 100 and ex[0] == 90)
    sig, en, ex, _ = W['UNWIND']; chk('UNWIND: entry = open of 08:35 (102); exit = close 09:29 (101)', en[0] == 102 and ex[0] == 101)
    sig, en, ex, _ = W['PRE_2H']; chk('PRE_2H: entry open 06:30, exit close 08:24 (both flat 100), signal +1', en[0] == 100 and ex[0] == 100 and sig[0] == 1)
    sig, en, ex, _ = W['NEXT_DAY']; chk('NEXT_DAY with no next session: NaN (never a made-up day)', np.isnan(en[0]))
    p_, n_ = neighbours(pd.DatetimeIndex(['2019-03-07', '2019-03-08', '2019-03-11']), pd.DatetimeIndex(['2019-03-08'])); chk('neighbours: prev Thu, next Mon', p_[0] == pd.Timestamp('2019-03-07') and n_[0] == pd.Timestamp('2019-03-11'))
    O = np.ones(len(AX), bool); Ow = weekday_pool(['2019-03-08', '2019-04-05', '2019-05-03'], O); chk('weekday pool for Friday-only report = ordinary Fridays only', set(AX[Ow].dayofweek) == {4})
    xz, _ = xs(np.array([0.0]), np.array([1.0]), np.array([2.0]), np.array([1.0])); chk('zero signal skipped', np.isnan(xz[0]))
    sig, en, ex, _ = W['AFTER_1H']; chk('AFTER_1H: signal = close 08:34 (103) - close 08:29 (100); entry open 08:35 (102); exit close 09:29 (101)', sig[0] == 3 and en[0] == 102 and ex[0] == 101)
    sig, en, ex, _ = W['OVERNIGHT']; chk('OVERNIGHT with no session-open bar (data from 06:00 only): NaN, never a later bar', np.isnan(en[0]))
    d2 = pd.concat([RG.mk_bars('2019-03-07', base=90.0, lo='18:00', hi='23:59', over={'18:00': (91, 91, 91, 91)}), RG.mk_bars(day, base=100.0, over=ov, lo='00:00', hi='16:30')])
    W2 = window_values(RG.Bars(d2), A, sess, '08:30', sess); sig, en, ex, _ = W2['OVERNIGHT']
    chk('OVERNIGHT: entry = open of the 18:00 bar the evening before (91); exit = close 08:24 (100); signal +1', en[0] == 91 and ex[0] == 100 and sig[0] == 1)
    d3 = pd.concat([RG.mk_bars('2019-03-03', base=80.0, lo='18:00', hi='23:59', over={'18:00': (81, 81, 81, 81)}), RG.mk_bars('2019-03-04', base=100.0, lo='00:00', hi='16:30')])
    W3 = window_values(RG.Bars(d3), pd.Series([10.0], index=pd.DatetimeIndex(['2019-03-04'])), pd.DatetimeIndex(['2019-03-04']), '08:30', pd.DatetimeIndex(['2019-03-04']))
    chk('OVERNIGHT on a Monday: entry = Sunday 18:00 open (81)', W3['OVERNIGHT'][1][0] == 81)
    print(f'\nselftest: {sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    def run_overnight():   # row 601 (docs/RELEASE_OVERNIGHT_PREREG_20261215.md): every report (incl. ISM) x 9 markets, OVERNIGHT window only
        import release_ism as RI
        look = os.environ.get('RELEASE_OVERNIGHT_LOOK_ID') or sys.exit('refused: RELEASE_OVERNIGHT_LOOK_ID not set')
        run_all(cal=RI.calendar(), reports=RG.REPORTS + ['ISM_M', 'ISM_S'], out_name='release_overnight', seed_tag=601, look=look, windows=['OVERNIGHT'])
    {'run': run, 'run_all': run_all, 'run_overnight': run_overnight, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
