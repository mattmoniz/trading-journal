"""Falling-knife gate (register row 282, FROZEN prereg docs/FALLING_KNIFE_PREREG_20261204.md, family / claim falling_knife_20261204).
User 2026-12-04: "I still dont get why it fired so much longs after an 850 point drop"; the shadow longs fired DURING last night's fast drop lost,
the ones after it made money. Question: skip a fire when price moved FAST AGAINST its direction in the 15 minutes before it?
FLAG (frozen): move15 = close(last complete 1-min bar before the fire) - close(15 bars earlier) (cv-118: bars stamped at their start, so only
bars starting <= floor(fired) - 1 min); against = -direction x move15 > 0; FAST = |move15| at or above the 90th percentile of every 1-minute
reading of |move15| in the same session part (RTH 09:30-16:00 / Globex) over the prior 20 sessions (cv-028: same frequency as the reading;
hr-003: rolling, no fixed points). Fewer than 10 prior sessions, or the 15-bar window crossing the session start = UNKNOWN (neither group).
Population: the nightly B0 context (scripts/lab/b0_context.py) = the tournament's real cluster-primary ACTIVE + SHADOW fires, LIVE-filled,
blind streams already removed (asserted); outcome y = fire_sim LIVE band $ per MNQ net of $2 (the Lab's and the tournament's own measure).
Stages: selftest | count (flags and N only, no outcome) | run (logs ONE look first, hr-023).
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/falling_knife.py <stage> [--from YYYY-MM-DD --to YYYY-MM-DD]"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'fire_sim'), os.path.join(ROOT, 'scripts', 'lab')):
    sys.path.insert(0, p)
import validate as V  # noqa: E402

FAMILY = 'falling_knife_20261204'
WIN, PCT, NREF, MINREF = 15, 0.90, 20, 10          # frozen: 15-minute move, 90th percentile, prior 20 sessions, at least 10 of them
RTH_LO, RTH_HI = 930, 1320                          # session minutes from 18:00 ET: 09:30 = 930, 16:00 = 1320
SEED, NPLACEBO, NBOOT = 20261204, 1000, 10000
CONFOUND = '2026-10-12'                             # hr-061 halves
HIST_FROM, HIST_TO = '2026-07-09', '2026-12-03'     # the B0 context window; 2026-12-04 (the idea's own day) is never in it
FORWARD_FROM, FWD_TARGET, FWD_MIN_DAYS, FWD_CAP = '2026-12-07', 150, 15, '2027-06-01'   # forward read: once per part at 150 flagged fires on >= 15 days (or the cap)
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'falling_knife')


def part_of(m):
    return np.where((m >= RTH_LO) & (m < RTH_HI), 'RTH', 'GLX')


def session_grids(bars):
    """bars: ts (naive ET, bar START), close. -> {eff_date: 1440 close grid, forward-filled inside the session}."""
    import intraday_brakes as ib
    b = bars.sort_values('ts').copy()
    b['d'] = [ib.effective_session_date(str(t)) for t in b.ts]
    start = pd.to_datetime(b.d) - pd.Timedelta(hours=6)
    b['m'] = ((b.ts - start).dt.total_seconds() // 60).astype(int)
    b = b[(b.m >= 0) & (b.m < 1440)]
    out = {}
    for d, g in b.groupby('d', sort=True):
        c = np.full(1440, np.nan)
        c[g.m.to_numpy()] = g.close.to_numpy(float)
        out[d] = pd.Series(c).ffill().to_numpy()
    return out


def ref_moves(grids):
    """{eff_date: {'RTH': |move15| at every minute of that part, 'GLX': ...}} (the reading the live flag would see each minute)."""
    out = {}
    m = np.arange(1440)
    pt = part_of(m)
    for d, c in grids.items():
        mv = np.full(1440, np.nan)
        mv[WIN:] = c[WIN:] - c[:-WIN]
        out[d] = {p: np.abs(mv[(pt == p) & np.isfinite(mv)]) for p in ('RTH', 'GLX')}
    return out


def flag_fires(fires, grids, refs):
    """fires: id, fired_ts (naive ET), dirn (+1 / -1), part ('RTH' / 'GLX'), eff_d. Adds move15, against, pct, flag (True / False / None)."""
    days = sorted(grids)
    pos = {d: i for i, d in enumerate(days)}
    mv, ag, pc, fl = [], [], [], []
    for r in fires.itertuples():
        d = r.eff_d
        res = (np.nan, np.nan, np.nan, None)
        if d in grids:
            t = pd.Timestamp(r.fired_ts).floor('min')
            mcut = int((t - (pd.Timestamp(d) - pd.Timedelta(hours=6))).total_seconds() // 60) - 1
            if WIN <= mcut < 1440:
                c = grids[d]
                x = c[mcut] - c[mcut - WIN]
                prior = [refs[q][r.part] for q in days[max(0, pos[d] - NREF):pos[d]] if len(refs[q][r.part])]
                if np.isfinite(x) and len(prior) >= MINREF:
                    ref = np.concatenate(prior)
                    p = float(np.mean(ref < abs(x)))
                    a = -r.dirn * x
                    res = (float(x), float(a), p, bool(a > 0 and p >= PCT))
        mv.append(res[0]); ag.append(res[1]); pc.append(res[2]); fl.append(res[3])
    return fires.assign(move15=mv, against=ag, pct=pc, flag=fl)


def load_bars(lo, hi):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'amt_tell_live'))
    import persist
    conn = persist.connect()
    try:   # cv-009: both bounds on the price_bars_primary view
        return pd.read_sql("SELECT ts, close::float AS close FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s AND ts < %s ORDER BY ts",
                           conn, params=(lo, hi), parse_dates=['ts'])
    finally:
        conn.close()


def load_fires(lo, hi):
    import b0_context as B
    import tournament as T
    ctx = B.load()
    w = ctx['work']
    assert int(T.compute_blind_mask(w).sum()) == 0 and int(np.asarray(ctx['blind_mask']).sum()) == 0, 'blind fires present: refuse'
    d = w.eff_session_date.astype(str)
    sel = w.filled_LIVE.fillna(False).astype(bool) & (d >= lo) & (d <= hi)
    f = pd.DataFrame({'id': w.id, 'fired_ts': pd.to_datetime(w.fired_ts), 'dirn': np.where(w.direction.astype(str) == 'LONG', 1, -1),
                      'part': np.where(w.sess.astype(str) == 'RTH', 'RTH', 'GLX'), 'eff_d': d, 'is_fade': w.is_fade, 'bet_class': w.bet_class,
                      'l2_blocked': w.l2_blocked})[sel]
    return ctx, f


def build(lo, hi):
    ctx, f = load_fires(lo, hi)
    bars = load_bars((pd.Timestamp(lo) - pd.Timedelta(days=40)).strftime('%Y-%m-%d'), (pd.Timestamp(hi) + pd.Timedelta(days=1)).strftime('%Y-%m-%d'))
    g = session_grids(bars)
    return ctx, flag_fires(f, g, ref_moves(g))


def counts(F):
    out = {}
    for p in ('RTH', 'GLX'):
        s = F[F.part == p]
        k = s.flag.map(lambda v: 'unknown' if v is None else ('flagged' if v else 'unflagged')).value_counts().to_dict()
        fl = s[s.flag == True]  # noqa: E712
        out[p] = dict(fires=len(s), days=s.eff_d.nunique(), **k, flagged_days=fl.eff_d.nunique(), flagged_long=int((fl.dirn == 1).sum()),
                      flagged_short=int((fl.dirn == -1).sum()), flagged_share=round(len(fl) / max(1, len(s)), 4))
    return out


def day_boot_mean(y, days, seed=SEED, n=NBOOT):
    """90% day-block interval of the mean of y (days resampled with replacement; each draw = sum / count over the drawn days)."""
    u, inv = np.unique(days, return_inverse=True)
    s = np.bincount(inv, weights=y, minlength=len(u)); c = np.bincount(inv, minlength=len(u)).astype(float)
    pick = np.random.default_rng(seed).integers(0, len(u), (n, len(u)))
    m = s[pick].sum(1) / np.maximum(c[pick].sum(1), 1)
    return float(np.percentile(m, 5)), float(np.percentile(m, 95)), float(m.std())


def placebo(flag, y, days, seed=SEED, n=NPLACEBO):
    """The flag pattern circularly shifted over the part's fires in time order; min shift = the busiest day's fire count, so a shifted flag
    never lands on the same day's neighbours (validate.circular_shift_placebo). p = share at least as bad as the real flag (one-sided)."""
    ms = int(pd.Series(days).value_counts().max())
    P = V.circular_shift_placebo(flag.astype(float), n=n, seed=seed, min_shift=ms)
    pm = np.array([y[p > 0].mean() for p in P])
    obs = float(y[flag].mean())
    return obs, float((1 + np.sum(pm <= obs)) / (n + 1)), float(np.median(pm))


def test_part(s):
    """s = one part's fires with a known flag, in time order, with y. Returns the frozen statistics."""
    flag = s.flag.astype(bool).to_numpy(); y = s.y.to_numpy(float); days = s.eff_d.to_numpy()
    F, U = s[flag], s[~flag]
    obs, p, pmed = placebo(flag, y, days)
    lo, hi, sd = day_boot_mean(F.y.to_numpy(float), F.eff_d.to_numpy())
    h1, h2 = F[F.eff_d < CONFOUND].y.mean(), F[F.eff_d >= CONFOUND].y.mean()
    worst = F.groupby('eff_d').y.sum().nsmallest(5).index
    wo5 = F[~F.eff_d.isin(worst)].y.mean()
    return dict(n_flag=len(F), flag_days=F.eff_d.nunique(), n_unflag=len(U), flag_mean=obs, unflag_mean=float(U.y.mean()), flag_sum=float(F.y.sum()),
                ci90=[lo, hi], placebo_p=p, placebo_median=pmed, halves=[float(h1), float(h2)], without_5_worst_days=float(wo5), mde=2.49 * sd,
                by_dir={k: [int(len(g)), float(g.y.mean())] for k, g in F.groupby(np.where(F.dirn == 1, 'long', 'short'))},
                by_fade={str(k): [int(len(g)), float(g.y.mean())] for k, g in F.groupby('is_fade')},
                l2_overlap=int(F.l2_blocked.fillna(False).astype(bool).sum()))


def log_look(window, tests, label, kind='EXPLORE', ref='falling_knife_20261204_run1', notes=None):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=window, kind=kind, tests=tests, label=label, script='scripts/edge_plan/falling_knife.py',
        prereg='docs/FALLING_KNIFE_PREREG_20261204.md', claimSlug=FAMILY, ref=ref, notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def run(lo, hi):
    ctx, F = build(lo, hi)
    fwd = lo >= FORWARD_FROM
    assert fwd or hi <= HIST_TO, 'a history run may not reach into the forward window'
    win = f"setups B0 context {lo}..{hi}" + (' FORWARD' if fwd else '')
    print(log_look(win, 2, 'Falling-knife gate: skip fires after a fast 15-min move against them (T1 RTH, T2 Globex)' + (' FORWARD READ' if fwd else ''),
                   kind='FORWARD' if fwd else 'EXPLORE', ref='falling_knife_20261204_' + ('forward' if fwd else 'run1'), notes=counts(F)))
    import strategy_run as SR
    import tournament as T
    w = ctx['work']
    F = F.merge(pd.DataFrame({'id': w.id, 'y': w.y.astype(float)}), on='id', how='left').sort_values('fired_ts')
    res = {}
    for p in ('RTH', 'GLX'):
        res[p] = test_part(F[(F.part == p) & F.flag.notna()])
    adj = V.holm([res['RTH']['placebo_p'], res['GLX']['placebo_p']])
    for (p, r), a in zip(res.items(), adj):
        r['holm'] = float(a)
        r['lead'] = bool(a < 0.10 and r['flag_mean'] < 0 and r['ci90'][1] < 0 and max(r['halves']) < 0 and r['without_5_worst_days'] < 0)
        skip = F[(F.part == p) & (F.flag == True)].id.to_numpy()  # noqa: E712
        b0 = np.asarray(ctx['b0_mask'], bool); cand = SR._replay(T, ctx, skip); yv = w.y.to_numpy(float)
        r['b0_replay'] = dict(changed=int((cand != b0).sum()), gain=float(yv[cand].sum() - yv[b0].sum()),
                              lucid_b0=T.simulate_prop_eval(w, b0).get('passes'), lucid_rule=T.simulate_prop_eval(w, cand).get('passes'))
    # descriptive only (not counted): the same flag on a 30-minute window and at the 80th / 95th percentile cuts are NOT computed here on
    # purpose: they would be extra tries on a mined window; they belong to the forward amendment if the counted read is a LEAD.
    os.makedirs(OUT, exist_ok=True)
    F.to_csv(os.path.join(OUT, 'fires_flagged.csv'), index=False)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for p, r in res.items():
        print(f"{p}: flagged {r['n_flag']} fires on {r['flag_days']} days, mean {r['flag_mean']:+.2f} $/fire [90% {r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] "
              f"vs unflagged {r['unflag_mean']:+.2f} (N {r['n_unflag']}); shifted-flag median {r['placebo_median']:+.2f}, p {r['placebo_p']:.3f}, Holm {r['holm']:.3f}; "
              f"halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f}; without 5 worst days {r['without_5_worst_days']:+.2f}; MDE {r['mde']:.1f}; "
              f"by dir {r['by_dir']}; level-lock overlap {r['l2_overlap']}; B0 replay {r['b0_replay']}; LEAD {r['lead']}")


def selftest():
    d0 = '2026-11-02'
    g = {}
    for i, d in enumerate(pd.bdate_range('2026-10-01', d0).strftime('%Y-%m-%d')):
        c = 20000 + np.cumsum(np.random.default_rng(i).normal(0, 2, 1440))
        g[d] = c
    c = g[d0].copy(); c[1000:1016] = c[1000] - np.arange(16) * 10; c[1016:] = c[1015]; g[d0] = c      # a 150-pt drop over minutes 1000..1015
    R = ref_moves(g)
    t = pd.Timestamp(d0) - pd.Timedelta(hours=6) + pd.Timedelta(minutes=1016)                       # fired at the start of minute 1016
    f = pd.DataFrame({'id': [1, 2, 3], 'fired_ts': [t, t, t - pd.Timedelta(minutes=900)], 'dirn': [1, -1, 1], 'part': ['RTH', 'RTH', 'RTH'], 'eff_d': d0})
    out = flag_fires(f, g, R)
    assert out.flag.iloc[0] == True and out.flag.iloc[1] == False and out.flag.iloc[2] == False, 'long into the drop flagged; short with it and the quiet fire not'  # noqa: E712
    assert abs(out.move15.iloc[0] - (c[1015] - c[1000])) < 1e-9, 'move uses the last COMPLETE bar (minute 1015) and 15 bars before it'
    g2 = dict(g); g2[d0] = g[d0].copy(); g2[d0][1016:] = 0.0                                          # anything at or after the fire minute
    assert flag_fires(f, g2, ref_moves(g2)).move15.iloc[0] == out.move15.iloc[0], 'no lookahead into the fire minute'
    few = {d: g[d] for d in sorted(g)[-5:]}
    assert flag_fires(f, few, ref_moves(few)).flag.iloc[0] is None, 'fewer than 10 prior sessions = UNKNOWN'
    assert flag_fires(f.assign(fired_ts=pd.Timestamp(d0) - pd.Timedelta(hours=6) + pd.Timedelta(minutes=10)), g, R).flag.iloc[0] is None, 'window crossing the session start = UNKNOWN'
    y = np.random.default_rng(3).normal(0, 50, 4000); days = np.repeat(np.arange(200), 20); ps = []
    for k in range(40):
        fl = np.random.default_rng(100 + k).random(4000) < 0.08
        ps.append(placebo(fl, y, days, seed=k, n=200)[1])
    assert 0.3 < np.mean(ps) < 0.7 and np.mean(np.array(ps) < 0.10) < 0.25, f'random flags: placebo p roughly uniform ({np.mean(ps):.2f})'
    y2 = y.copy(); fl = np.random.default_rng(7).random(4000) < 0.08; y2[fl] -= 40
    assert placebo(fl, y2, days, n=200)[1] < 0.05, 'a real -40 $ effect is found'
    print('selftest: 7/7 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'run'])
    ap.add_argument('--from', dest='lo', default=HIST_FROM)
    ap.add_argument('--to', dest='hi', default=HIST_TO)
    ap.add_argument('--write', action='store_true', help='count stage: save forward counts for the board')
    a = ap.parse_args()
    if a.stage == 'selftest':
        return selftest()
    if a.stage == 'count':
        _, F = build(a.lo, a.hi)
        c = counts(F)
        print(json.dumps(c, indent=1))
        if a.write:   # nightly forward counts for the research board (counts only, blind)
            os.makedirs(OUT, exist_ok=True)
            json.dump(dict(window=[a.lo, a.hi], target=FWD_TARGET, min_days=FWD_MIN_DAYS, cap=FWD_CAP, parts=c, written_at=pd.Timestamp.now().isoformat()),
                      open(os.path.join(OUT, 'forward_counts.json'), 'w'), indent=1)
        return
    run(a.lo, a.hi)


if __name__ == '__main__':
    main()
