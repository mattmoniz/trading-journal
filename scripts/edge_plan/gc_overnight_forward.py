#!/usr/bin/env python3
"""FORWARD PAPER LOG — Gold (GC / MGC) Post-COMEX Overnight Long (13:30 -> Next 08:20 ET).

Spec: docs/GC_OVERNIGHT_WATCH_SPEC_20261217.md
Prereg: docs/GC_POST_COMEX_OVERNIGHT_SEALED_PREREG_20261217.md (SEALED CONFIRMED, look 1778).
No live orders, no setup row. Strictly forward-only from FWD_START = 2026-12-18 (loads >= 2026-10-15
strictly for causal 20-day ADR20 warm-up; NEVER reads SEALED 2025-05-17..2026-06-14).

Tracks both:
  - Baseline (validated on SEALED): All non-roll nights 13:30 -> Next 08:20 ET, unstopped
  - Refinement (from EXPLORE anatomy): Mon-Thu ONLY (no weekend), with 0.50 ADR and 1.00 ADR 1m bar-walk stops
  - Gold-trend check (Claude audit 2026-12-17, looks 1783/1784, claim gc_post_comex_overnight_audit_20261217): the explore
    edge is mostly the 2024-25 gold bull run (2016-2023 alone +0.010 R, t 0.89; other start times earn the same). Each night
    is tagged with gold's causal 60-session trend (13:30 today vs 13:30 sixty sessions earlier) and the same day's NY pit
    return (08:20 -> 13:30, known before the 13:30 entry). The read reports the split by trend and night-minus-day, so a
    positive read made only of up-trend nights is not mistaken for an edge beyond gold's own trend.

Stages:
  log       nightly; freezes completed forward nights >= 2026-12-18 into log.parquet + sessions.json,
            writes BLIND COUNTS ONLY (zero dollars/R) to public/forward_shadow_counts.json key gcOvernightPaper.
  read      ONE formal read once n_mon_thu >= 60 or today >= 2027-06-30; logs a FORWARD look first, refuses repeat.
  selftest  verifies synthetic math, gap-safe stop bar-walk, and zero P&L leakage in counts JSON.
"""
import datetime, hashlib, json, math, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
STAT_PATH = os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_GC.parquet')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'gc_overnight_forward')
LOG_P = os.path.join(OUT, 'log.parquet')
SESS_P = os.path.join(OUT, 'sessions.json')
READ_P = os.path.join(OUT, 'read.json')
COUNTS_P = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')

KEY = 'gcOvernightPaper'
FAMILY = CLAIM = 'gc_post_comex_overnight_forward_20261217'
PREREG = 'docs/GC_OVERNIGHT_WATCH_SPEC_20261217.md'
SCRIPT = 'scripts/edge_plan/gc_overnight_forward.py'
FWD_START = '2026-12-18'
WARM_FROM = '2026-08-01'   # 60-session trend tag needs ~3 months of warm-up; still after the SEALED end 2026-06-14
READ_N = 60          # 60 Mon-Thu forward nights (~3 months)
READ_BY = '2027-06-30'
COST_PTS = 0.20
MGC_MULT = 10.0      # $10/pt on 1 MGC
BLIND_KEYS = {'prereg', 'since', 'n_all', 'n_mon_thu', 'waiting_nights', 'target', 'read_by', 'ready_for_read', 'read_done', 'last_night', 'data_through', 'rule_sha', 'updated'}


def rule_sha():
    return hashlib.sha256(open(os.path.join(ROOT, SCRIPT), 'rb').read()).hexdigest()[:16]


def load_recent_gc():
    df = pd.read_parquet(
        STAT_PATH, columns=['open', 'high', 'low', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(WARM_FROM))],
    )
    assert len(df) == 0 or df['trade_date'].min() >= pd.Timestamp(WARM_FROM), 'refused: warm-up bound violated'
    if len(df) == 0:
        return pd.DataFrame(), {}, {}
    ts_ny = df.index.tz_convert('America/New_York')
    et = (ts_ny.hour * 60 + ts_ny.minute).to_numpy(np.int16)
    td = pd.to_datetime(df['trade_date']).to_numpy()
    op = df['open'].to_numpy(float); hi = df['high'].to_numpy(float)
    lo = df['low'].to_numpy(float); roll = df['roll'].fillna(False).to_numpy(bool)

    uniq_td, inv = np.unique(td, return_inverse=True)
    order = np.argsort(inv, kind='mergesort')
    inv_s = inv[order]
    starts = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='left')
    ends = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='right')

    rows, pm_bars, gbx_bars = [], {}, {}
    for i in range(len(uniq_td)):
        sl = order[starts[i]:ends[i]]
        if len(sl) < 60:
            continue
        rm = et[sl]; ro = op[sl]; rh = hi[sl]; rl = lo[sl]
        rec = {'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
               'day_rng': float(np.nanmax(rh) - np.nanmin(rl))}
        for c in (500, 810):
            ix = np.flatnonzero((rm >= c) & (rm <= c + 3))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)
        t_ts = pd.Timestamp(uniq_td[i])
        m_pm = (rm >= 810) & (rm <= 1019)
        pm_bars[t_ts] = (ro[m_pm], rl[m_pm])
        m_gbx = (rm >= 1080) | (rm <= 500)
        gbx_bars[t_ts] = (ro[m_gbx], rl[m_gbx])

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['dow'] = dt.dt.dayofweek
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['next_roll'] = g['roll'].shift(-1).fillna(True).astype(bool)
    g['next_td'] = g['trade_date'].shift(-1)
    g['next_500'] = g['m_500'].shift(-1)
    g['trend60'] = g['m_810'] - g['m_810'].shift(60)   # causal: both prices known at the 13:30 entry
    return g, pm_bars, gbx_bars


def bar_walk_stop(entry, exit_eod, adr, ro, rl, stop_adr):
    stop_px = entry - stop_adr * adr
    ex = exit_eod
    hit = False
    for k in range(len(ro)):
        if rl[k] <= stop_px:
            ex = min(float(ro[k]), stop_px)
            hit = True
            break
    pts = (ex - entry) - COST_PTS
    return round(pts, 3), round(pts / adr, 5), round(pts * MGC_MULT, 2), hit


def update_log():
    os.makedirs(OUT, exist_ok=True)
    frozen = json.load(open(SESS_P)) if os.path.exists(SESS_P) else {}
    g, pm_bars, gbx_bars = load_recent_gc()
    data_through = str(pd.to_datetime(g['trade_date']).max().date()) if len(g) else None
    waiting = 0

    if len(g):
        fwd = g[g['trade_date'] >= pd.Timestamp(FWD_START)]
        for row in fwd.itertuples():
            d_str = str(pd.Timestamp(row.trade_date).date())
            if d_str in frozen:
                continue
            if row.roll or not np.isfinite(row.adr20) or not np.isfinite(row.m_810):
                continue
            if pd.isna(row.next_td) or not np.isfinite(row.next_500):
                waiting += 1
                continue
            if row.next_roll:
                continue
            td = pd.Timestamp(row.trade_date)
            ntd = pd.Timestamp(row.next_td)
            adr = float(row.adr20); ent = float(row.m_810); ex = float(row.next_500)
            pts_u = (ex - ent) - COST_PTS
            o1, l1 = pm_bars.get(td, (np.array([]), np.array([])))
            o2, l2 = gbx_bars.get(ntd, (np.array([]), np.array([])))
            ro = np.concatenate([o1, o2]); rl = np.concatenate([l1, l2])
            tr = float(row.trend60) if np.isfinite(row.trend60) else None
            day_pts = (ent - float(row.m_500)) - COST_PTS if np.isfinite(row.m_500) else None
            p50, r50, u50, h50 = bar_walk_stop(ent, ex, adr, ro, rl, 0.50)
            p100, r100, u100, h100 = bar_walk_stop(ent, ex, adr, ro, rl, 1.00)
            frozen[d_str] = dict(
                entry_date=d_str, exit_date=str(ntd.date()), dow=int(row.dow),
                is_mon_thu=bool(row.dow != 4), adr20=round(adr, 3),
                entry_1330=round(ent, 2), exit_0820=round(ex, 2),
                pts_unstp=round(pts_u, 3), r_unstp=round(pts_u / adr, 5), usd_mgc_unstp=round(pts_u * MGC_MULT, 2),
                pts_s50=p50, r_s50=r50, usd_mgc_s50=u50, hit_s50=h50,
                pts_s100=p100, r_s100=r100, usd_mgc_s100=u100, hit_s100=h100,
                trend60_pts=None if tr is None else round(tr, 2), trend_up=None if tr is None else bool(tr > 0),
                day_pts=None if day_pts is None else round(day_pts, 3), r_day=None if day_pts is None else round(day_pts / adr, 5),
                logged_at=datetime.datetime.now().isoformat(timespec='seconds'),
            )

    tmp_s = f'{SESS_P}.{os.getpid()}.tmp'
    json.dump(frozen, open(tmp_s, 'w'), indent=1, sort_keys=True)
    os.replace(tmp_s, SESS_P)
    if frozen:
        pd.DataFrame(list(frozen.values())).sort_values('entry_date').to_parquet(LOG_P, index=False)

    n_all = len(frozen)
    n_mt = sum(1 for v in frozen.values() if v['is_mon_thu'])
    today = datetime.date.today().isoformat()
    counts = dict(
        prereg=PREREG, since=FWD_START, n_all=n_all, n_mon_thu=n_mt,
        waiting_nights=waiting, target=READ_N, read_by=READ_BY,
        ready_for_read=bool(n_mt >= READ_N or today >= READ_BY),
        read_done=os.path.exists(READ_P),
        last_night=max(frozen.keys()) if frozen else None,
        data_through=data_through, rule_sha=rule_sha(),
        updated=datetime.datetime.now().isoformat(timespec='seconds'),
    )
    assert set(counts.keys()) == BLIND_KEYS, 'blind-count schema violated!'
    cur = json.load(open(COUNTS_P)) if os.path.exists(COUNTS_P) else {}
    cur[KEY] = counts
    tmp_c = f'{COUNTS_P}.gc.{os.getpid()}.tmp'
    json.dump(cur, open(tmp_c, 'w'), indent=1)
    os.replace(tmp_c, COUNTS_P)
    print(f'gc_overnight_forward: {json.dumps(counts)}')


def read_once():
    assert not os.path.exists(READ_P), 'already read once: ' + READ_P
    frozen = json.load(open(SESS_P)) if os.path.exists(SESS_P) else {}
    n_mt = sum(1 for v in frozen.values() if v['is_mon_thu'])
    today = datetime.date.today().isoformat()
    assert n_mt >= READ_N or today >= READ_BY, f'not due yet: n_mon_thu={n_mt}/{READ_N}, read_by={READ_BY}'
    df = pd.DataFrame(list(frozen.values())).sort_values('entry_date').reset_index(drop=True)
    lk = dict(
        family=FAMILY, dataWindow=f"FORWARD {FWD_START}..{df['entry_date'].max()} stitched 1m GC",
        kind='FORWARD', tests=1,
        label='ONE FORWARD READ: GC Post-COMEX Overnight Long (Mon-Thu 13:30->08:20 + baseline & stops)',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_read',
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, 'FORWARD look not logged: ' + r.stderr[-400:]
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']

    def smry(sub, rcol, ucol):
        x = sub[rcol].to_numpy(float); u = sub[ucol].to_numpy(float)
        n = len(x); mu = float(x.mean()); sd = float(x.std(ddof=1)) if n > 1 else 0.0
        rng = np.random.default_rng(1778)
        bm = x[rng.integers(0, n, size=(2000, n))].mean(axis=1)
        cum = np.cumsum(u)
        dd = float(np.max(np.maximum(0.0, np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:] - cum)))
        return dict(n=n, mean_r=round(mu, 4), usd_mgc_avg=round(float(u.mean()), 2),
                    total_usd_mgc=round(float(u.sum()), 2), max_dd_usd=round(dd, 2),
                    wr=round(100.0 * float((u > 0).mean()), 1), p_one=round(float((bm <= 0).mean()), 4))

    mt = df[df['is_mon_thu']]
    out = dict(
        look=lid, read_date=today,
        mon_thu_unstp=smry(mt, 'r_unstp', 'usd_mgc_unstp'),
        mon_thu_s50=smry(mt, 'r_s50', 'usd_mgc_s50'),
        mon_thu_s100=smry(mt, 'r_s100', 'usd_mgc_s100'),
        all_nights_unstp=smry(df, 'r_unstp', 'usd_mgc_unstp'),
    )
    # Gold-trend check (described beside the verdict; see the docstring): an edge beyond gold's own trend needs the
    # down/flat-trend nights to be >= 0 AND the night to beat the same days' NY pit session.
    if 'trend_up' in mt.columns:
        up = mt[mt['trend_up'] == True]; dn = mt[mt['trend_up'] == False]
        out['mon_thu_trend_up'] = smry(up, 'r_unstp', 'usd_mgc_unstp') if len(up) > 1 else dict(n=len(up))
        out['mon_thu_trend_down_flat'] = smry(dn, 'r_unstp', 'usd_mgc_unstp') if len(dn) > 1 else dict(n=len(dn))
        both = mt.dropna(subset=['r_day'])
        out['mon_thu_night_minus_day_r'] = round(float(both['r_unstp'].mean() - both['r_day'].mean()), 4) if len(both) else None
        out['beyond_trend'] = bool(len(dn) >= 15 and out['mon_thu_trend_down_flat'].get('mean_r', -1) >= 0
                                   and (out['mon_thu_night_minus_day_r'] or 0) > 0)
        out['beyond_trend_note'] = 'False with fewer than 15 down/flat-trend nights: then the read cannot separate the rule from gold trending up.'
    json.dump(out, open(READ_P, 'w'), indent=1)
    print(json.dumps(out, indent=1))


def selftest():
    # 1. Synthetic bar-walk stop check (normal stop + gap-down stop + no-stop)
    pts, r, usd, hit = bar_walk_stop(3000.0, 3020.0, 40.0, np.array([2995.0, 2985.0]), np.array([2990.0, 2979.0]), 0.50)
    assert hit and abs(pts - (-20.2)) < 1e-6 and abs(usd - (-202.0)) < 1e-6, f'normal stop mismatch: {pts}, {usd}'
    pts2, _, _, hit2 = bar_walk_stop(3000.0, 3020.0, 40.0, np.array([2970.0]), np.array([2965.0]), 0.50)
    assert hit2 and abs(pts2 - (-30.2)) < 1e-6, f'gap-safe stop mismatch: {pts2}'
    pts3, _, _, hit3 = bar_walk_stop(3000.0, 3015.0, 40.0, np.array([2995.0, 3010.0]), np.array([2985.0, 3005.0]), 0.50)
    assert (not hit3) and abs(pts3 - 14.8) < 1e-6, f'no-stop mismatch: {pts3}'
    # 2. Verify no outcome keys exist in BLIND_KEYS
    for bad in ('usd', 'pnl', 'mean_r', 'wr', 'sharpe', 'pts'):
        assert all(bad not in k for k in BLIND_KEYS), f'outcome leak in BLIND_KEYS: {bad}'
    print('gc_overnight_forward selftest: PASS (4/4)')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'log':
        update_log()
    elif cmd == 'read':
        read_once()
    elif cmd == 'selftest':
        selftest()
    else:
        print(__doc__)
