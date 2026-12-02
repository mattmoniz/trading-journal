"""Row 250: join a confirmed move (first break of the RTH / Globex part's high or low) when there is room left
(docs/JOIN_CONFIRMED_MOVE_PREREG_20261202.md).

  --dry      counts only: eligible breaks per root / part / year and how many have a same-part T5A point <= 120 min old. No outcome read.
  (none)     logs ONE EXPLORE look (tests 6, discovery 2021-2024) BEFORE any trade outcome, runs sections 3-5 on discovery, writes
             scratch/stat_model/next_tests/join_confirmed_move.json.
  --confirm  ONLY for discovery survivors: spendSealedLook on 2025-01-01..2026-11-30 and the section-5 confirmation.

Reuse (hr-022): parts, labels, design(), walk_forward(), part_ranges() and the look helper come from t5a_break_inside.py (imported).
No lookahead (hr-020): a break is known at its bar's close; entry at the next bar's open; p / pred_pts from a point at or before that close;
walk-forward break model fits use earlier years only; expected range uses prior sessions only.
"""
import argparse, json, os, subprocess, sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import t5a_break_inside as T  # noqa: E402

PREREG = 'docs/JOIN_CONFIRMED_MOVE_PREREG_20261202.md'
FAMILY = 'join_confirmed_move_20261202'
OUT = T.OUT
DISC = ('2021-01-01', '2024-12-31')
CONF = ('2025-01-01', '2026-11-30')
HALVES = (('2021-01-01', '2022-12-31'), ('2023-01-01', '2024-12-31'))
TICK, USD_PT, COMM = 0.25, 2.0, 2.0          # MNQ (server/config/instruments.js, hr-005)
SLIP = {'REALISTIC': 1, 'STRESS': 2}          # ticks per side
MIN_AFTER_START, MIN_BEFORE_END, MAX_AGE, HOLD = 30, 120, 120, 120
STOP_K, ROOM_K = 0.5, 0.5
ARMS = ('U', 'F1', 'F2', 'F12')
N_BOOT, SEED, N_PLACEBO = 10_000, 250, 200


def load_bars(root):
    st = pd.read_parquet(os.path.join(T.SM, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'])
    st = st[st.trade_date >= pd.Timestamp('2019-10-01')].sort_index()
    et = st.index.tz_convert('America/New_York')
    etmin = np.asarray(et.hour * 60 + et.minute)
    st = st.assign(part=T.part_of(etmin), etmin=etmin)
    return st[st.part != '']


def breaks(st):
    """Every eligible break bar (outcome-blind: uses only bars up to and including the break bar, plus the part's last bar time, which
    row 249 also uses for the 2-hour fit rule)."""
    out = []
    r, last = T.part_ranges(st)
    exp = r.set_index(['trade_date', 'contract', 'part'])['exp_range']
    for key, b in st.groupby(['trade_date', 'contract', 'part'], sort=False):
        hi, lo = b.high.to_numpy(float), b.low.to_numpy(float)
        prevH = np.concatenate([[np.nan], np.maximum.accumulate(hi)[:-1]])
        prevL = np.concatenate([[np.nan], np.minimum.accumulate(lo)[:-1]])
        up, dn = hi > prevH, lo < prevL
        ts = b.index
        start = ts[0]
        smin = ((b.etmin.to_numpy() - (1080 if key[2] == 'GLOBEX' else 570)) % 1440)
        end = last.loc[key] + pd.Timedelta(minutes=1)
        close_t = ts + pd.Timedelta(minutes=1)
        ok = (smin >= MIN_AFTER_START) & np.asarray((end - close_t) >= pd.Timedelta(minutes=MIN_BEFORE_END)) & (up ^ dn)
        # the part must have started on time (a roll evening's late first bar would make H / L partial), as the live chip requires
        if ((start.tz_convert('America/New_York').hour * 60 + start.tz_convert('America/New_York').minute - (1080 if key[2] == 'GLOBEX' else 570)) % 1440) > 5:
            continue
        for i in np.flatnonzero(ok):
            if i + 1 >= len(b):
                continue
            out.append(dict(trade_date=key[0], contract=key[1], part=key[2], bar_ts=ts[i], close_t=close_t[i], side=1 if up[i] else -1,
                            H=float(prevH[i]), L=float(prevL[i]), R=float(prevH[i] - prevL[i]),
                            exp_range=float(exp.get(key, np.nan)), i=int(i)))
    return pd.DataFrame(out)


def attach_points(bk, pts):
    """Latest same-part T5A point with decision_ts <= the break bar's close and <= MAX_AGE minutes old."""
    pts = pts.sort_values('decision_ts')
    bk = bk.sort_values('close_t').copy()
    bk['close_t'] = pd.DatetimeIndex(bk.close_t).as_unit('us')
    pts = pts.assign(decision_ts=pd.DatetimeIndex(pts.decision_ts).as_unit('us'))
    m = pd.merge_asof(bk, pts[['decision_ts', 'trade_date', 'part', 'pred_pts', 'p', 'base', 'fold']], left_on='close_t', right_on='decision_ts',
                      by=['trade_date', 'part'], direction='backward', tolerance=pd.Timedelta(minutes=MAX_AGE))
    return m


def walk_forward_p(m_pop, st_hl):
    """Row-249 model B probabilities, walk-forward by year (fit on years < Y), plus each fold's own training base rate per part."""
    y, _, _, _ = T.labels_fast(m_pop, st_hl)
    X, sets = T.design(m_pop)
    p = T.walk_forward(m_pop.assign(y=y), X, y, sets['B'])
    base = np.full(len(m_pop), np.nan)
    for Y in T.TEST_YEARS:
        tr, te = (m_pop.fold < Y).to_numpy(), (m_pop.fold == Y).to_numpy()
        for part in ('RTH', 'GLOBEX'):
            pm = (m_pop.part == part).to_numpy()
            base[te & pm] = y[tr & pm].mean()
    return p, base


def simulate(bk, st, slip_ticks, side_override=None):
    """Entry at the next bar's open (+slip against), stop entry -/+ STOP_K x pred_pts (bar opening beyond it fills at the open, cv-030),
    else the close of the bar HOLD minutes after entry, else the part's last bar. Returns net $ per row (NaN where no trade)."""
    out = np.full(len(bk), np.nan)
    pts_out = np.full(len(bk), np.nan)
    how = np.empty(len(bk), dtype=object)
    grp = {k: v for k, v in st.groupby(['trade_date', 'contract', 'part'], sort=False)}
    slip = slip_ticks * TICK
    for j, row in enumerate(bk.itertuples(index=False)):
        if not np.isfinite(row.pred_pts):
            continue
        b = grp[(row.trade_date, row.contract, row.part)]
        o, h, l, c = (b[k].to_numpy(float) for k in ('open', 'high', 'low', 'close'))
        k0 = row.i + 1
        d = row.side if side_override is None else side_override[j]
        entry = o[k0] + d * slip
        stop = entry - d * STOP_K * row.pred_pts
        t_end = b.index[k0] + pd.Timedelta(minutes=HOLD - 1)
        k_end = min(int(np.searchsorted(b.index, t_end, 'right')) - 1, len(b) - 1)
        ex, hw = None, None
        for k in range(k0, k_end + 1):
            if k > k0 and ((d == 1 and o[k] <= stop) or (d == -1 and o[k] >= stop)):
                ex, hw = o[k] - d * slip, 'STOP_GAP'
                break
            if (d == 1 and l[k] <= stop) or (d == -1 and h[k] >= stop):
                ex, hw = stop - d * slip, 'STOP'
                break
        if ex is None:
            ex, hw = c[k_end] - d * slip, 'TIME' if k_end < len(b) - 1 or b.index[k_end] >= t_end else 'PART_END'
        pts_out[j] = d * (ex - entry)
        out[j] = pts_out[j] * USD_PT - COMM
        how[j] = hw
    return out, pts_out, how


def arm_mask(bk, arm):
    has = np.isfinite(bk.pred_pts.to_numpy(float))
    f1 = (bk.p.to_numpy(float) >= bk.base.to_numpy(float))
    f2 = (bk.exp_range.to_numpy(float) - bk.R.to_numpy(float)) >= ROOM_K * bk.pred_pts.to_numpy(float)
    return has & {'U': np.ones(len(bk), bool), 'F1': f1, 'F2': f2, 'F12': f1 & f2}[arm]


def first_per_part(bk, mask):
    """The FIRST break of each (trade_date, part) that passes the arm's filter."""
    sel = bk[mask].sort_values('close_t')
    return sel.groupby(['trade_date', 'part'], sort=False).head(1).index


def block_stats(v, dates, rng):
    ud = np.sort(np.unique(dates))
    blk = np.searchsorted(ud, dates) // T.BLOCK_DAYS
    nb = blk.max() + 1
    s = np.bincount(blk, weights=v, minlength=nb); n = np.bincount(blk, minlength=nb)
    draws = rng.integers(0, nb, size=(N_BOOT, nb))
    means = s[draws].sum(1) / np.maximum(n[draws].sum(1), 1)
    return float(v.mean()), float((means <= 0).mean()), float(means.std(ddof=1))


def build(root):
    m, st_hl = T.load(root)
    pop, _ = T.population(m, st_hl)
    st = load_bars(root)
    bk = breaks(st)
    return dict(m=m, st_hl=st_hl, pop=pop, st=st, bk=bk)


def with_points(D):
    p, base = walk_forward_p(D['pop'], D['st_hl'])
    pts = D['pop'].assign(p=p, base=base, pred_pts=np.exp(D['pop'].pred_model.to_numpy(float)) * D['pop'].adr20.to_numpy(float))
    pts = pts[np.isfinite(pts.p)]
    return attach_points(D['bk'], pts).reset_index(drop=True)


def in_window(bk, w):
    td = pd.DatetimeIndex(bk.trade_date)
    return np.asarray((td >= pd.Timestamp(w[0])) & (td <= pd.Timestamp(w[1])))


def evaluate(bk, st, window, rng, placebo=True):
    res = {}
    W = in_window(bk, window)
    for part in ('RTH', 'GLOBEX'):
        for arm in ARMS:
            idx = first_per_part(bk[W & (bk.part == part).to_numpy()], arm_mask(bk[W & (bk.part == part).to_numpy()], arm))
            t = bk.loc[idx]
            if not len(t):
                res[f'{arm}_{part}'] = dict(n=0)
                continue
            usd, pts, how = simulate(t, st, SLIP['REALISTIC'])
            usd_s, _, _ = simulate(t, st, SLIP['STRESS'])
            d = t.trade_date.to_numpy()
            mean, p, se = block_stats(usd, d, rng)
            td = pd.DatetimeIndex(t.trade_date)
            halves = [float(usd[((td >= pd.Timestamp(a)) & (td <= pd.Timestamp(b))).to_numpy()].mean()) if window == DISC else None for a, b in HALVES]
            r = dict(n=int(len(t)), days=int(len(np.unique(d))), mean_usd=mean, p=p, se=se, mde80_holm1=2.92 * se, stress_mean_usd=float(usd_s.mean()),
                     mean_pts=float(np.nanmean(pts)), win_rate=float((usd > 0).mean()), avg_win=float(usd[usd > 0].mean()) if (usd > 0).any() else None,
                     avg_loss=float(usd[usd <= 0].mean()) if (usd <= 0).any() else None, exits=pd.Series(how).value_counts().to_dict(),
                     long_share=float((t.side == 1).mean()), halves=halves,
                     per_year={str(y): float(usd[(td.year == y)].mean()) for y in sorted(set(td.year))})
            if placebo:
                pm = []
                for _ in range(N_PLACEBO):
                    u, _, _ = simulate(t, st, SLIP['REALISTIC'], side_override=rng.choice([-1, 1], size=len(t)))
                    pm.append(np.nanmean(u))
                r['placebo_p95'] = float(np.quantile(pm, 0.95)); r['placebo_mean'] = float(np.mean(pm))
            res[f'{arm}_{part}'] = r
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--confirm', action='store_true')
    a = ap.parse_args()
    data = {r: build(r) for r in ('NQ', 'ES')}
    if a.dry:
        out = {}
        for r, D in data.items():
            bk = D['bk']
            yr = pd.DatetimeIndex(bk.trade_date).year
            tab = bk.groupby([yr, 'part']).size().unstack(fill_value=0)
            first = bk.sort_values('close_t').groupby(['trade_date', 'part']).head(1)
            print(f'{r}: eligible breaks {len(bk)}; part-days with a break {len(first)}'); print(tab.to_string())
            out[r] = dict(breaks=int(len(bk)), part_days=int(len(first)))
        # points attach needs the walk-forward p, which needs break LABELS of earlier years (row 249 outcome, already read in look 787);
        # the dry stops before that, so the share of breaks with a recent point is counted from the times alone.
        for r, D in data.items():
            pts = D['pop'][['decision_ts', 'trade_date', 'part', 'fold']].assign(pred_pts=1.0, p=0.5, base=0.5)
            mm = attach_points(D['bk'], pts)
            W = in_window(mm, DISC)
            print(f'{r}: discovery breaks {int(W.sum())}, with a same-part point <= {MAX_AGE} min old {int((W & mm.decision_ts.notna().to_numpy()).sum())}')
        json.dump(out, open(os.path.join(OUT, 'join_confirmed_move_dry.json'), 'w'), indent=1)
        print('DRY: no outcome read')
        return
    rng = np.random.default_rng(SEED)
    if a.confirm:
        prev = json.load(open(os.path.join(OUT, 'join_confirmed_move.json')))
        surv = [k for k, v in prev['NQ'].items() if v.get('SURVIVOR')]
        if not surv:
            sys.exit('no discovery survivor: the sealed window stays unspent')
        o = dict(family=FAMILY, dataWindow=f'{CONF[0]}..{CONF[1]} NQ', kind='SEALED', tests=len(surv), label=f'row 250 confirm {surv}',
                 script='scripts/stat_model/next_tests/join_confirmed_move.py', prereg=PREREG)
        r = subprocess.run(['node', os.path.join(T.ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=T.ROOT)
        if r.returncode != 0:
            sys.exit('SEALED LOOK NOT LOGGED: ' + r.stderr)
        bk = with_points(data['NQ'])
        res = evaluate(bk, data['NQ']['st'], CONF, rng, placebo=False)
        conf = {k: dict(**res[k], CONFIRMED=bool(res[k].get('n', 0) and res[k]['mean_usd'] > 0 and res[k]['p'] < 0.05 and res[k]['stress_mean_usd'] > 0))
                for k in surv}
        prev['confirm'] = dict(look=json.loads(r.stdout.strip().splitlines()[-1])['id'], results=conf)
        T_out = os.path.join(OUT, 'join_confirmed_move.json')
        with open(T_out + '.tmp', 'w') as f:
            json.dump(prev, f, indent=1, default=float)
        os.replace(T_out + '.tmp', T_out)
        print(json.dumps(conf, indent=1, default=float))
        return
    look = T.log_look(tests=6, label='row 250 join-confirmed-move discovery (F1 / F2 / F12 x RTH / GLOBEX)',
                      window=f'{DISC[0]}..{DISC[1]} NQ (primary) + ES (replication)')
    print('look', look, flush=True)
    res = {'look': look, 'prereg': PREREG}
    for r in ('NQ', 'ES'):
        bk = with_points(data[r])
        res[r] = evaluate(bk, data[r]['st'], DISC, rng, placebo=(r == 'NQ'))
    tests = [f'{a}_{p}' for a in ('F1', 'F2', 'F12') for p in ('RTH', 'GLOBEX')]
    adj = T.holm({k: res['NQ'][k].get('p', 1.0) for k in tests})
    for k in tests:
        v, e = res['NQ'][k], res['ES'].get(k, {})
        v['p_holm'] = adj[k]
        v['SURVIVOR'] = bool(v.get('n', 0) >= 100 and adj[k] < 0.10 and all(h is not None and h > 0 for h in v['halves'])
                             and e.get('mean_usd', -1) > 0 and v['stress_mean_usd'] > 0)
    out_p = os.path.join(OUT, 'join_confirmed_move.json')
    with open(out_p + '.tmp', 'w') as f:
        json.dump(res, f, indent=1, default=float)
    os.replace(out_p + '.tmp', out_p)
    for k in [f'{a}_{p}' for p in ('RTH', 'GLOBEX') for a in ARMS]:
        v = res['NQ'][k]
        print(k, {x: (round(v[x], 3) if isinstance(v.get(x), float) else v.get(x)) for x in ('n', 'mean_usd', 'p', 'p_holm', 'stress_mean_usd', 'win_rate', 'placebo_p95', 'SURVIVOR')},
              'ES', round(res['ES'][k].get('mean_usd', float('nan')), 2))


if __name__ == '__main__':
    main()
