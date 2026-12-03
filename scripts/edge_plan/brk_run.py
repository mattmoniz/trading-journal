"""Does a high Brk RUN? (user 2026-12-03: saw a 100% Brk at ~10:00 and price ran ~340 pts; offered 'does a high Brk run past the edge?';
user: 'Yes test it'). Prereg docs/BRK_RUN_PREREG_20261203.md, family brk_run_20261203, register row 269.
Reuses row 249 / 268 code (hr-022): t5a_break_inside load / labels / design / walk_forward and brk_swing.points (sealed year removed).
Model B's break chance p is rebuilt walk-forward (test years 2021-2026, each fit only on earlier years).

Trade rule (a trader who acts on a high Brk): at a reading with p >= 0.95, rest a buy stop 1 tick above the part's high H and a sell stop 1 tick
below its low L, live for the reading's 2-hour window. The first edge traded through fills (stop price, or the bar's open if it opened past
it, cv-030) plus 1 tick slippage; the other stop is cancelled. Exit at the close of the bar 59 min after the fill bar (~60 min hold), capped at
the last bar of the part, minus 1 tick slippage; commission (NQ: MNQ $2 RT = 1.0 pt; ES: MES $2 RT at $5/pt = 0.4 pt). Both edges in the
same fill bar = ambiguous, no trade (counted). One trade at a time per part: the next reading is used only after the previous exit.
Outcome c = net signed points in the break direction / ADR20.
Under a random walk a stop entry has zero expected follow-through, so the null is mean c <= 0 (no placebo needed for the sign;
the 0.50-0.80 comparison group is reported, never gating).
Tests (Holm m = 2 on NQ, one-sided): T1 all readings (RTH + Globex); T2 readings made 10:00-11:59 ET.
PASS: Holm p <= 0.05 AND mean c >= 0.010 ADR20 (~3-4 NQ pts net per trade) AND ES mean c > 0.
Usage: --counts (frozen live p, no outcome read) | --selftest | --run --user-go '<words>'"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model', 'next_tests'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import t5a_break_inside as BI  # noqa: E402
import brk_swing as SW  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'brk_run_20261203'
PREREG = 'docs/BRK_RUN_PREREG_20261203.md'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_run.json')
TICK = 0.25
HIGH = 0.95
CMP = (0.50, 0.80)
HOLD_MIN = 60
COMM_PTS = {'NQ': 1.0, 'ES': 0.4}
FLOOR = 0.010
SEED = 269_001
ET = 'America/New_York'


def bars(root):
    st = pd.read_parquet(os.path.join(BI.SM, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'])
    st = st[st.trade_date >= pd.Timestamp('2020-10-01')]
    et = st.index.tz_convert(ET)
    st = st.assign(part=BI.part_of(np.asarray(et.hour * 60 + et.minute)))
    return st[st.part != ''].sort_index()


def simulate(pm, p, st, root, lo, hi):
    """Sequential non-overlapping stop-entry trades from readings with lo <= p < hi (hi = inf for the high group). Reads bars AFTER each
    reading only (bars starting at or after decision_ts = the event bar's close)."""
    grp = {k: v for k, v in st.groupby(['trade_date', 'contract', 'part'], sort=False)}
    sel = np.isfinite(p) & (p >= lo) & (p < hi)
    rows_out, skipped = [], dict(no_break=0, ambiguous=0, overlap=0)
    D = pm.assign(p=p, i=np.arange(len(pm)))[sel].sort_values('decision_ts')
    win_ms = BI.WIN.value // 1_000_000
    hold_ms = (HOLD_MIN - 1) * 60_000
    for k, g in D.groupby(['trade_date', 'contract', 'part'], sort=False):
        b = grp.get(k)
        if b is None:
            continue
        ts = b.index.as_unit('ms').asi8
        O, Hh, Ll, C = (b[c].to_numpy(float) for c in ('open', 'high', 'low', 'close'))
        free_at = -1
        for r in g.itertuples():
            dec = pd.Timestamp(r.decision_ts).value // 1_000_000
            if dec < free_at:
                skipped['overlap'] += 1; continue
            i0 = np.searchsorted(ts, dec, 'left'); i1 = np.searchsorted(ts, dec + win_ms, 'left')
            u = Hh[i0:i1] > r.H; d = Ll[i0:i1] < r.L
            fu = int(np.argmax(u)) if u.any() else 10**9; fd = int(np.argmax(d)) if d.any() else 10**9
            if fu == fd == 10**9:
                skipped['no_break'] += 1; continue
            if fu == fd:
                skipped['ambiguous'] += 1; continue
            s = 1 if fu < fd else -1
            kb = i0 + min(fu, fd)
            if s == 1:
                entry = max(r.H + TICK, O[kb]) + TICK
            else:
                entry = min(r.L - TICK, O[kb]) - TICK
            ke = min(np.searchsorted(ts, ts[kb] + hold_ms, 'right') - 1, len(ts) - 1)
            exitp = C[ke] - s * TICK
            c_pts = s * (exitp - entry) - COMM_PTS[root]
            mfe = (Hh[kb:ke + 1].max() - entry) if s == 1 else (entry - Ll[kb:ke + 1].min())
            mae = (entry - Ll[kb:ke + 1].min()) if s == 1 else (Hh[kb:ke + 1].max() - entry)
            kw = min(i1 - 1, len(ts) - 1)          # end of the reading's own 2-hour window (reported)
            c2h = s * ((C[kw] - s * TICK) - entry) - COMM_PTS[root] if kw >= kb else np.nan
            edge = r.H if s == 1 else r.L
            rows_out.append(dict(i=r.i, td=r.trade_date, part=r.part, dec=r.decision_ts, p=r.p, side=s, wait_min=(ts[kb] - dec) / 60000,
                                 hold_min=(ts[ke] - ts[kb]) / 60000 + 1, c_pts=c_pts, c=c_pts / r.adr20, c2h=c2h / r.adr20,
                                 mfe_pts=mfe, mae_pts=mae, adr20=r.adr20, back_inside=bool(s * (C[ke] - edge) < 0),
                                 size_pts=float(np.exp(r.pred_model) * r.adr20)))
            free_at = ts[ke] + 60_000
    T = pd.DataFrame(rows_out)
    if len(T):
        h = pd.DatetimeIndex(T.dec).tz_convert(ET)
        T['morning'] = ((h.hour * 60 + h.minute) >= 600) & ((h.hour * 60 + h.minute) < 720)
    return T, skipped


def summ(T):
    if not len(T):
        return dict(n=0)
    x = T.c.to_numpy(float)
    return dict(n=int(len(T)), days=int(T.td.nunique()), mean_c=float(x.mean()), median_c=float(np.median(x)), mean_pts=float(T.c_pts.mean()),
                win=float((T.c_pts > 0).mean()), mean_c2h=float(np.nanmean(T.c2h)), mfe_pts_med=float(T.mfe_pts.median()),
                mae_pts_med=float(T.mae_pts.median()), back_inside=float(T.back_inside.mean()), up_share=float((T.side == 1).mean()),
                mean_c_up=float(T.c[T.side == 1].mean()) if (T.side == 1).any() else None,
                mean_c_dn=float(T.c[T.side == -1].mean()) if (T.side == -1).any() else None,
                mfe_over_size_med=float((T.mfe_pts / T.size_pts).median()), wait_min_med=float(T.wait_min.median()))


def test(T, seed):
    x = T.c.to_numpy(float)
    if len(x) < 30:
        return dict(n=int(len(x)))
    return dict(n=int(len(x)), mean_c=float(x.mean()), p_one=V.stationary_boot_p(x, reps=5000, seed=seed), ci90=V.block_ci(x, reps=5000, seed=seed + 1))


def log_look(go, code):
    lk = dict(family=FAMILY, dataWindow='2021-2026 row 249 points minus sealed 2025-05-17..2026-06-14, walk-forward model B, NQ + ES, 1m stitched bars',
              kind='EXPLORE', tests=2, label='After a Brk >= 95% reading, does a stop entry at the broken edge follow through (60-min hold, net)? T1 all, T2 10:00-11:59',
              script='scripts/edge_plan/brk_run.py', prereg=PREREG, claimSlug=FAMILY, notes={'user_go': go, 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run(go):
    if os.path.exists(OUT):
        sys.exit(f'already run ({OUT})')
    if not go:
        sys.exit("needs --user-go with the user's words")
    code = {f: hashlib.sha256(open(os.path.join(ROOT, f), 'rb').read()).hexdigest()[:16] for f in ('scripts/edge_plan/brk_run.py', PREREG)}
    pts = {r: SW.points(r) for r in ('NQ', 'ES')}
    look = log_look(go, code)
    res = dict(look_id=look, code_sha256_16=code)
    for root, (pm, st_hl) in pts.items():
        brk, up, dn, first = BI.labels_fast(pm, st_hl)
        X, sets = BI.design(pm)
        p = BI.walk_forward(pm, X, brk, sets['B'])
        st = bars(root)
        T, sk = simulate(pm, p, st, root, HIGH, np.inf)
        Tc, skc = simulate(pm, p, st, root, CMP[0], CMP[1])
        r = dict(skipped=sk, T1=test(T, SEED), T2=test(T[T.morning], SEED + 10),
                 describe=dict(all=summ(T), morning=summ(T[T.morning]), rest=summ(T[~T.morning]), rth=summ(T[T.part == 'RTH']),
                               globex=summ(T[T.part == 'GLOBEX']), cmp_050_080=summ(Tc), cmp_skipped=skc,
                               by_year={y: summ(g) for y, g in T.groupby(pd.to_datetime(T.td).dt.year)}))
        res[root] = r
        T.to_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', f'brk_run_trades_{root}.parquet'))
    ph = V.holm([res['NQ']['T1'].get('p_one', 1.0), res['NQ']['T2'].get('p_one', 1.0)])
    verdict = {}
    for t, padj in zip(('T1', 'T2'), ph):
        nq, es = res['NQ'][t], res['ES'][t]
        ok = 'mean_c' in nq and 'mean_c' in es and padj <= 0.05 and nq['mean_c'] >= FLOOR and es['mean_c'] > 0
        verdict[t] = dict(p_holm=float(padj), nq_mean_c=nq.get('mean_c'), es_mean_c=es.get('mean_c'), PASS=bool(ok))
    res['verdict'] = verdict
    json.dump(res, open(OUT, 'w'), indent=1, default=str)
    print(json.dumps({'look': look, 'verdict': verdict, 'NQ': res['NQ']['describe'], 'ES_all': res['ES']['describe']['all'],
                      'ES_morning': res['ES']['describe']['morning']}, indent=1, default=str))


def counts():
    out = {}
    for root in ('NQ', 'ES'):
        pm, _ = SW.points(root)
        p = SW.frozen_p(pm)
        te = pm.fold.isin(BI.TEST_YEARS).to_numpy()
        p = np.where(te, p, np.nan)
        h = pd.DatetimeIndex(pm.decision_ts).tz_convert(ET)
        mo = ((h.hour * 60 + h.minute) >= 600) & ((h.hour * 60 + h.minute) < 720)
        hi = np.isfinite(p) & (p >= HIGH)
        cm = np.isfinite(p) & (p >= CMP[0]) & (p < CMP[1])
        out[root] = dict(readings=int(np.isfinite(p).sum()), high=int(hi.sum()), high_days=int(pm.trade_date[hi].nunique()),
                         high_by_part=pd.Series(pm.part[hi]).value_counts().to_dict(), high_morning=int((hi & mo).sum()),
                         high_morning_days=int(pm.trade_date[hi & mo].nunique()), cmp=int(cm.sum()), note='frozen live p, readings only (no bar after a reading read)')
    print(json.dumps(out, indent=1, default=str))
    return out


def _fake(rng, n_days=300, drift_after_break=0.0):
    """Synthetic RTH sessions: 1-min random-walk bars, a reading every 15 min from 09:45 to 14:00 with the part's H / L so far.
    drift_after_break plants follow-through: once price trades past the running H (L), later bars drift up (down)."""
    bars_l, pts_l = [], []
    for d in range(n_days):
        td = pd.Timestamp('2022-01-03') + pd.Timedelta(days=d)
        t0 = pd.Timestamp(td.date()).tz_localize(ET) + pd.Timedelta(hours=9, minutes=30)
        ts = pd.date_range(t0, periods=390, freq='min').tz_convert('UTC')
        sub = 20                                                 # a continuous-ish path: 20 sub-steps per minute, tick-rounded
        o = np.empty(390); hi = np.empty(390); lo = np.empty(390); px = np.empty(390)
        last = 20000.0; H = L = last; drift = 0.0
        for j in range(390):
            path = last + np.cumsum(rng.normal(drift / sub, 4.0 / np.sqrt(sub), sub))
            path = np.round(np.concatenate([[last], path]) / TICK) * TICK
            o[j], hi[j], lo[j], px[j] = path[0], path.max(), path.min(), path[-1]
            if drift_after_break and j > 15:
                if hi[j] > H: drift = drift_after_break
                elif lo[j] < L: drift = -drift_after_break
            H, L = max(H, hi[j]), min(L, lo[j]); last = px[j]
        b = pd.DataFrame({'open': o, 'high': hi, 'low': lo, 'close': px, 'contract': 'X', 'trade_date': td, 'part': 'RTH'}, index=ts)
        bars_l.append(b)
        for j in range(15, 270, 15):           # reading at the close of bar j-1 (decision_ts = start of bar j)
            pts_l.append(dict(trade_date=td, contract='X', part='RTH', decision_ts=ts[j], H=hi[:j].max(), L=lo[:j].min(), adr20=300.0, pred_model=np.log(0.4)))
    return pd.DataFrame(pts_l), pd.concat(bars_l)


def selftest():
    rng = np.random.default_rng(7); res = []
    pm, st = _fake(rng)
    p = np.ones(len(pm))
    T, sk = simulate(pm, p, st, 'NQ', HIGH, np.inf)
    gross = T.c_pts + COMM_PTS['NQ'] + 2 * TICK
    se = gross.std() / np.sqrt(len(gross))
    res.append(('random walk: gross follow-through ~0 (|mean| < 3 SE)', abs(gross.mean()) < 3 * se, dict(n=len(T), mean=round(gross.mean(), 3), se=round(se, 3), skipped=sk)))
    res.append(('hold ~60 min', T.hold_min.median() == HOLD_MIN, float(T.hold_min.median())))
    ok = True
    for (td, part), g in T.sort_values('dec').groupby(['td', 'part']):
        ex = pd.DatetimeIndex(g.dec) + pd.to_timedelta(g.wait_min + g.hold_min - 1, unit='min')
        ok &= bool((pd.DatetimeIndex(g.dec)[1:] >= ex[:-1]).all())
    res.append(('one trade at a time per part', ok, None))
    pm2, st2 = _fake(np.random.default_rng(7), drift_after_break=1.0)
    T2, _ = simulate(pm2, np.ones(len(pm2)), st2, 'NQ', HIGH, np.inf)
    pv = V.stationary_boot_p(T2.c.to_numpy(float), reps=2000, seed=1)
    res.append(('planted follow-through is detected (mean c > floor, p < 0.01)', T2.c.mean() > FLOOR and pv < 0.01, dict(mean_c=round(T2.c.mean(), 4), p=pv)))
    # gap fill (cv-030): a bar opening above the stop fills at its open (+1 tick slippage)
    ts = pd.date_range(pd.Timestamp('2022-01-03 09:30').tz_localize(ET), periods=130, freq='min').tz_convert('UTC')
    b = pd.DataFrame({'open': 100.0, 'high': 100.5, 'low': 99.5, 'close': 100.0, 'contract': 'X', 'trade_date': pd.Timestamp('2022-01-03'), 'part': 'RTH'}, index=ts)
    b.iloc[5:, :4] = [[110.0, 111.0, 109.5, 110.0]] * (130 - 5)
    q = pd.DataFrame([dict(trade_date=pd.Timestamp('2022-01-03'), contract='X', part='RTH', decision_ts=ts[2], H=101.0, L=99.0, adr20=300.0, pred_model=0.0)])
    Tg, _ = simulate(q, np.ones(1), b, 'NQ', HIGH, np.inf)
    res.append(('gap past the stop fills at the open + 1 tick', len(Tg) == 1 and abs(Tg.c_pts.iloc[0] - ((110.0 - TICK) - 110.25 - COMM_PTS['NQ'])) < 1e-9, Tg.c_pts.tolist()))
    # no lookahead: changing bars BEFORE a reading never changes its trade
    b2 = b.copy(); b2.iloc[:2, :4] = [[50.0, 200.0, 10.0, 60.0]] * 2
    Tg2, _ = simulate(q, np.ones(1), b2, 'NQ', HIGH, np.inf)
    res.append(('bars before the reading are never read', Tg2.c_pts.tolist() == Tg.c_pts.tolist(), None))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--counts', action='store_true'); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--run', action='store_true'); ap.add_argument('--user-go', default=None)
    A = ap.parse_args()
    if A.selftest:
        sys.exit(0 if selftest() else 1)
    if A.counts:
        json.dump(counts(), open(os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_run_counts.json'), 'w'), indent=1, default=str); sys.exit(0)
    if A.run:
        run(A.user_go); sys.exit(0)
    ap.error('give --counts, --selftest or --run')
