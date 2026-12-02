"""Row 250: join a confirmed move (first break of the RTH / Globex part's high or low) when there is room left
(docs/JOIN_CONFIRMED_MOVE_PREREG_20261202.md, amended after J196).

  --dry      counts only (eligible breaks, population part-days, point ages, 10:00-bar share). No outcome read.
  (none)     logs ONE EXPLORE look (tests 6, discovery 2021-2024) BEFORE any trade outcome; writes join_confirmed_move.json.
  --holdout  ONLY with discovery survivors: a second EXPLORE look on 2025-01..2026-11 with model B frozen at folds < '2025'.

Reuse (hr-022): parts, labels, design(), part_ranges(), holm() and the look helper come from t5a_break_inside.py.
No lookahead (hr-020): a break is known at its bar's close; entry at the next bar's open; p / pred_pts from a point at or before that
close; walk-forward fits on earlier folds only; expected range from prior sessions; SCHEDULED part ends from the halt calendar.
"""
import argparse, json, os, sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t5a_break_inside as T  # noqa: E402

PREREG = 'docs/JOIN_CONFIRMED_MOVE_PREREG_20261202.md'
FAMILY = 'join_confirmed_move_20261202'
SCRIPT = 'scripts/stat_model/next_tests/join_confirmed_move.py'
OUT = T.OUT
DISC = ('2021-01-01', '2024-12-31')
HOLD_WIN = ('2025-01-01', '2026-11-30')
HALVES = (('2021-01-01', '2022-12-31'), ('2023-01-01', '2024-12-31'))
TICK, COMM = 0.25, 2.0
USD_PT = {'NQ': 2.0, 'ES': 5.0}                                   # MNQ / MES (server/config/instruments.js, train_v2 POINT_USD)
SLIP = {'REALISTIC': {'RTH': 1, 'GLOBEX': 1}, 'STRESS': {'RTH': 3, 'GLOBEX': 4}}   # ticks per side (STRESS = scripts/msm/fills.py)
MIN_AFTER_START, MIN_BEFORE_END, MAX_AGE, HOLD = 30, 120, 120, 120
STOP_K, ROOM_K = 0.5, 0.5
ARMS = ('U', 'F1', 'F2', 'F12')
TESTS = [f'{a}_{p}' for a in ('F1', 'F2', 'F12') for p in ('RTH', 'GLOBEX')]
N_BOOT, SEED, N_PLACEBO, Z_MDE = 10_000, 250, 200, 2.97


def scheduled_ends(root):
    """{trade_date: (rth_end_etmin or None, globex_end_smin)} from the halt calendar's EARLY_CLOSE rows (prereg 3)."""
    cal = pd.read_csv(os.path.join(T.SM, f'halt_calendar_{root}.csv'))
    out = {}
    for d, t in cal.loc[cal.kind == 'EARLY_CLOSE', ['trade_date', 'last_bar_or_halt_et']].itertuples(index=False):
        if t == '13:14':
            out[pd.Timestamp(d)] = (795, 930)
        elif t == '12:59':
            out[pd.Timestamp(d)] = (None, 930)
        elif t == '09:14':
            out[pd.Timestamp(d)] = (None, 915)
        elif t == '09:29':
            out[pd.Timestamp(d)] = (None, 930)            # closed at 09:30, no RTH (2025-01-09 National Day of Mourning; J197)
    return out


def load_bars(root):
    st = pd.read_parquet(os.path.join(T.SM, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'])
    st = st[st.trade_date >= pd.Timestamp('2019-10-01')].sort_index()
    et = st.index.tz_convert('America/New_York')
    etmin = np.asarray(et.hour * 60 + et.minute)
    st = st.assign(part=T.part_of(etmin), etmin=etmin)
    return st[st.part != '']


def breaks(st, root):
    """Every eligible break bar. Outcome-blind: bars up to and including the break bar, plus the SCHEDULED part end."""
    out = []
    ends = scheduled_ends(root)
    r, _ = T.part_ranges(st)
    exp = r.set_index(['trade_date', 'contract', 'part'])['exp_range']
    for key, b in st.groupby(['trade_date', 'contract', 'part'], sort=False):
        td, part = key[0], key[2]
        rth_end, gbx_end = ends.get(td, (960, 930))
        if part == 'RTH' and rth_end is None:
            continue                                         # CME holiday half day / Good Friday: no RTH part (prereg 3)
        end_smin = gbx_end if part == 'GLOBEX' else (rth_end - 1080) % 1440
        p0 = 1080 if part == 'GLOBEX' else 570
        smin = (b.etmin.to_numpy() - p0) % 1440
        if smin[0] > 5:
            continue                                         # late first bar: partial H / L (roll evening)
        hi, lo = b.high.to_numpy(float), b.low.to_numpy(float)
        prevH = np.concatenate([[np.nan], np.maximum.accumulate(hi)[:-1]])
        prevL = np.concatenate([[np.nan], np.minimum.accumulate(lo)[:-1]])
        up, dn = hi > prevH, lo < prevL
        close_s = (b.etmin.to_numpy() + 1 - 1080) % 1440    # the bar's close in session minutes
        ok = (smin >= MIN_AFTER_START) & ((end_smin - close_s) >= MIN_BEFORE_END) & (up ^ dn)
        for i in np.flatnonzero(ok):
            if i + 1 >= len(b):
                continue
            out.append(dict(trade_date=td, contract=key[1], part=part, bar_ts=b.index[i], close_t=b.index[i] + pd.Timedelta(minutes=1),
                            side=1 if up[i] else -1, R=float(prevH[i] - prevL[i]), exp_range=float(exp.get(key, np.nan)), i=int(i),
                            smin=int(smin[i]), end_smin=int(end_smin)))
    return pd.DataFrame(out)


def attach_points(bk, pts):
    """Latest same-part T5A point with decision_ts <= the break bar's close and <= MAX_AGE minutes old (prereg 3)."""
    bk = bk.sort_values('close_t').copy()
    bk['close_t'] = pd.DatetimeIndex(bk.close_t).as_unit('us')
    pts = pts.assign(decision_ts=pd.DatetimeIndex(pts.decision_ts).as_unit('us')).sort_values('decision_ts')
    m = pd.merge_asof(bk, pts[['decision_ts', 'trade_date', 'part', 'pred_pts', 'p', 'base', 'adr20']], left_on='close_t', right_on='decision_ts',
                      by=['trade_date', 'part'], direction='backward', tolerance=pd.Timedelta(minutes=MAX_AGE))
    m['age_min'] = (m.close_t - m.decision_ts).dt.total_seconds() / 60
    return m


def population(bk):
    """Per (day, part): the FIRST eligible break with a point. Every arm trades a subset of these (prereg 3)."""
    has = bk[bk.decision_ts.notna()].sort_values('close_t')
    return has.groupby(['trade_date', 'part'], sort=False).head(1).reset_index(drop=True)


def point_probs(pop_pts, st_hl, frozen_before=None):
    """Row-249 model B: walk-forward by fold, or (hold-out) one model fit on folds < frozen_before. Base rate per part from the same
    training rows."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    y, _, _, _ = T.labels_fast(pop_pts, st_hl)
    X, sets = T.design(pop_pts)
    cols = sets['B']
    p, base = np.full(len(pop_pts), np.nan), np.full(len(pop_pts), np.nan)
    folds = T.TEST_YEARS if frozen_before is None else [frozen_before]
    for Y in folds:
        tr = (pop_pts.fold < Y).to_numpy()
        te = (pop_pts.fold == Y).to_numpy() if frozen_before is None else (pop_pts.fold >= Y).to_numpy()
        sc = StandardScaler().fit(X.loc[tr, cols])
        lr = LogisticRegression(C=1.0, max_iter=2000).fit(sc.transform(X.loc[tr, cols]), y[tr])
        p[te] = lr.predict_proba(sc.transform(X.loc[te, cols]))[:, 1]
        for part in ('RTH', 'GLOBEX'):
            pm = (pop_pts.part == part).to_numpy()
            base[te & pm] = y[tr & pm].mean()
    return p, base


def group_bars(st):
    return {k: v for k, v in st.groupby(['trade_date', 'contract', 'part'], sort=False)}


def simulate(t, st, root, mode, side_override=None, grp=None):
    """Entry next bar open + slip against; stop entry -/+ round_to_tick(STOP_K x pred_pts) (>= 1 tick), active from the entry bar; a later
    bar opening beyond it fills at the open (cv-030); else the close of the bar HOLD minutes after entry; else the scheduled part end's
    last bar. Returns (net $, points, exit kind)."""
    usd, pts, how = np.full(len(t), np.nan), np.full(len(t), np.nan), np.empty(len(t), dtype=object)
    grp = grp if grp is not None else group_bars(st)
    for j, row in enumerate(t.itertuples(index=False)):
        b = grp[(row.trade_date, row.contract, row.part)]
        o, h, l, c = (b[k].to_numpy(float) for k in ('open', 'high', 'low', 'close'))
        smin = (b.etmin.to_numpy() - 1080) % 1440
        slip = SLIP[mode][row.part] * TICK
        d = row.side if side_override is None else side_override[j]
        k0 = row.i + 1
        entry = o[k0] + d * slip
        dist = max(TICK, round(STOP_K * row.pred_pts / TICK) * TICK)
        stop = entry - d * dist
        t_end = b.index[k0] + pd.Timedelta(minutes=HOLD - 1)
        last_ok = np.flatnonzero(smin < row.end_smin)              # bars before the SCHEDULED part end
        k_last = int(last_ok[-1]) if len(last_ok) else len(b) - 1
        k_end = min(int(np.searchsorted(b.index, t_end, 'right')) - 1, k_last)
        ex = hw = None
        for k in range(k0, k_end + 1):
            if k > k0 and ((d == 1 and o[k] <= stop) or (d == -1 and o[k] >= stop)):
                ex, hw = o[k] - d * slip, 'STOP_GAP'
                break
            if (d == 1 and l[k] <= stop) or (d == -1 and h[k] >= stop):
                ex, hw = stop - d * slip, 'STOP'
                break
        if ex is None:
            ex, hw = c[k_end] - d * slip, ('TIME' if b.index[k_end] >= t_end else 'PART_END')
        pts[j] = d * (ex - entry)
        usd[j] = pts[j] * USD_PT[root] - COMM
        how[j] = hw
    return usd, pts, how


def gates(t):
    f1 = t.p.to_numpy(float) >= t.base.to_numpy(float)
    f2 = (t.exp_range.to_numpy(float) - t.R.to_numpy(float)) >= ROOM_K * t.pred_pts.to_numpy(float)
    return {'U': np.ones(len(t), bool), 'F1': f1, 'F2': f2, 'F12': f1 & f2}


def block_mean_p(v, dates, rng):
    ud = np.sort(np.unique(dates))
    blk = np.searchsorted(ud, dates) // T.BLOCK_DAYS
    nb = blk.max() + 1
    s = np.bincount(blk, weights=v, minlength=nb); n = np.bincount(blk, minlength=nb)
    draws = rng.integers(0, nb, size=(N_BOOT, nb))
    means = s[draws].sum(1) / np.maximum(n[draws].sum(1), 1)
    return float(v.mean()), float((means <= 0).mean()), float(means.std(ddof=1))


def evaluate(pop, st, root, window, rng, halves=True):
    res = {}
    W = np.asarray((pd.DatetimeIndex(pop.trade_date) >= window[0]) & (pd.DatetimeIndex(pop.trade_date) <= window[1]))
    for part in ('RTH', 'GLOBEX'):
        t = pop[W & (pop.part == part).to_numpy()].reset_index(drop=True)
        gb = group_bars(st[st.part == part])
        usd, pts, how = simulate(t, st, root, 'REALISTIC', grp=gb)
        usd_s, _, _ = simulate(t, st, root, 'STRESS', grp=gb)
        plac = np.array([simulate(t, st, root, 'REALISTIC', side_override=rng.choice([-1, 1], size=len(t)), grp=gb)[0] for _ in range(N_PLACEBO)])
        G = gates(t)
        td = pd.DatetimeIndex(t.trade_date)
        madr = float(np.median(t.adr20))
        for arm in ARMS:
            g = G[arm]
            if not g.any():
                res[f'{arm}_{part}'] = dict(n=0)
                continue
            u = usd[g]
            mean, p, se = block_mean_p(u, t.trade_date.to_numpy()[g], rng)
            pm = plac[:, g].mean(1)
            r = dict(n=int(g.sum()), mean_usd=mean, p=p, se=se, mde80_usd=Z_MDE * se, mde80_adr=Z_MDE * se / USD_PT[root] / madr,
                     stress_mean_usd=float(usd_s[g].mean()), mean_pts=float(pts[g].mean()), win_rate=float((u > 0).mean()),
                     avg_win=float(u[u > 0].mean()) if (u > 0).any() else None, avg_loss=float(u[u <= 0].mean()) if (u <= 0).any() else None,
                     exits=pd.Series(how[g]).value_counts().to_dict(), long_share=float((t.side.to_numpy()[g] == 1).mean()),
                     placebo_p95=float(np.quantile(pm, 0.95)), placebo_mean=float(pm.mean()),
                     per_year={str(y): float(u[td.year[g] == y].mean()) for y in sorted(set(td.year[g]))},
                     halves=[float(u[np.asarray((td[g] >= a) & (td[g] <= b))].mean()) for a, b in HALVES] if halves else None)
            if arm != 'U':
                r['take_minus_skip'] = float(usd[g].mean() - usd[~g].mean()) if (~g).any() else None
                r['skip_n'] = int((~g).sum())
            if arm == 'F1':
                a0 = t.age_min.to_numpy() == 0
                r['by_age'] = {'age0': float(u[a0[g]].mean()) if (a0 & g).any() else None, 'age_gt0': float(u[~a0[g]].mean()) if (~a0 & g).any() else None}
            if part == 'RTH':
                b10 = t.smin.to_numpy() == MIN_AFTER_START
                r['by_10am'] = {'bar_1000': float(u[b10[g]].mean()) if (b10 & g).any() else None, 'later': float(u[~b10[g]].mean()) if (~b10 & g).any() else None}
            res[f'{arm}_{part}'] = r
    return res


def build(root, frozen_before=None):
    m, st_hl = T.load(root)
    pts, _ = T.population(m, st_hl)
    st = load_bars(root)
    bk = breaks(st, root)
    pts = pts.assign(pred_pts=np.exp(pts.pred_model.to_numpy(float)) * pts.adr20.to_numpy(float))
    return dict(pts=pts, st_hl=st_hl, st=st, bk=bk)


def with_probs(D, frozen_before=None):
    p, base = point_probs(D['pts'], D['st_hl'], frozen_before)
    pts = D['pts'].assign(p=p, base=base)
    return population(attach_points(D['bk'], pts[np.isfinite(pts.p)]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--holdout', action='store_true')
    a = ap.parse_args()
    data = {r: build(r) for r in ('NQ', 'ES')}
    if a.dry:
        out = {}
        for r, D in data.items():
            pop = population(attach_points(D['bk'], D['pts'].assign(p=0.5, base=0.5)))
            td = pd.DatetimeIndex(pop.trade_date)
            W = np.asarray((td >= DISC[0]) & (td <= DISC[1]))
            q = pop[W]
            tab = q.groupby([pd.DatetimeIndex(q.trade_date).year, 'part']).size().unstack(fill_value=0)
            rth = q[q.part == 'RTH']
            info = dict(eligible_breaks=int(len(D['bk'])), disc_population=int(len(q)),
                        rth_10am_share=float((rth.smin == MIN_AFTER_START).mean()),
                        age0_share={p: float((q[q.part == p].age_min == 0).mean()) for p in ('RTH', 'GLOBEX')},
                        long_share={p: float((q[q.part == p].side == 1).mean()) for p in ('RTH', 'GLOBEX')})
            print(r, json.dumps(info)); print(tab.to_string())
            out[r] = info
        json.dump(out, open(os.path.join(OUT, 'join_confirmed_move_dry.json'), 'w'), indent=1)
        print('DRY: no outcome read')
        return
    rng = np.random.default_rng(SEED)
    out_p = os.path.join(OUT, 'join_confirmed_move.json')
    if a.holdout:
        prev = json.load(open(out_p))
        surv = [k for k in TESTS if prev['NQ'][k].get('SURVIVOR')]
        if not surv:
            sys.exit('no discovery survivor: no hold-out run')
        look = T.log_look(tests=len(surv), label=f'row 250 hold-out {surv} (model B frozen < 2025)', window=f'{HOLD_WIN[0]}..{HOLD_WIN[1]} NQ',
                          family=FAMILY, script=SCRIPT, prereg=PREREG)
        pop = with_probs(data['NQ'], frozen_before='2025')
        res = evaluate(pop, data['NQ']['st'], 'NQ', (pd.Timestamp(HOLD_WIN[0]), pd.Timestamp(HOLD_WIN[1])), rng, halves=False)
        prev['holdout'] = dict(look=look, results={k: dict(**res[k], HOLDS_OUT=bool(res[k].get('n', 0) and res[k]['mean_usd'] > 0 and res[k]['p'] < 0.05
                                                                                  and res[k]['stress_mean_usd'] > 0 and res[k]['mean_usd'] > res[k]['placebo_p95']))
                                                         for k in surv})
        with open(out_p + '.tmp', 'w') as f:
            json.dump(prev, f, indent=1, default=float)
        os.replace(out_p + '.tmp', out_p)
        print(json.dumps(prev['holdout'], indent=1, default=float))
        return
    look = T.log_look(tests=6, label='row 250 join-confirmed-move discovery (F1 / F2 / F12 x RTH / GLOBEX)',
                      window=f'{DISC[0]}..{DISC[1]} NQ (primary) + ES (replication)', family=FAMILY, script=SCRIPT, prereg=PREREG)
    print('look', look, flush=True)
    res = {'look': look, 'prereg': PREREG}
    for r in ('NQ', 'ES'):
        pop = with_probs(data[r])
        res[r] = evaluate(pop, data[r]['st'], r, (pd.Timestamp(DISC[0]), pd.Timestamp(DISC[1])), rng)
    adj = T.holm({k: res['NQ'][k].get('p', 1.0) for k in TESTS})
    for k in TESTS:
        v, e = res['NQ'][k], res['ES'].get(k, {})
        v['p_holm'] = adj[k]
        v['SURVIVOR'] = bool(v.get('n', 0) >= 100 and adj[k] < 0.10 and all(h > 0 for h in v['halves']) and e.get('mean_usd', -1) > 0
                             and v['stress_mean_usd'] > 0 and v['mean_usd'] > v['placebo_p95'])
    with open(out_p + '.tmp', 'w') as f:
        json.dump(res, f, indent=1, default=float)
    os.replace(out_p + '.tmp', out_p)
    for k in [f'{a}_{p}' for p in ('RTH', 'GLOBEX') for a in ARMS]:
        v = res['NQ'][k]
        print(k, {x: (round(v[x], 3) if isinstance(v.get(x), float) else v.get(x)) for x in ('n', 'mean_usd', 'p', 'p_holm', 'stress_mean_usd', 'placebo_p95', 'take_minus_skip', 'SURVIVOR')},
              'ES', round(res['ES'][k].get('mean_usd', float('nan')), 2))


if __name__ == '__main__':
    main()
