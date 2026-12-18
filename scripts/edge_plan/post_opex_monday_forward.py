#!/usr/bin/env python3
"""FORWARD PAPER LOG — Post-OPEX Monday Unpinning (NQ & ES Long).

Spec: docs/POST_OPEX_MONDAY_WATCH_SPEC_20261217.md
Prereg: docs/POST_OPEX_MONDAY_SEALED_PREREG_20261217.md (VAULT CONFIRMED look 1767; SEALED PROVISIONAL look 1768).
No live orders, no setup row. Strictly forward-only from FWD_START = 2026-12-18 (loads >= 2026-10-15
strictly for causal 20-day ADR20 warm-up; NEVER reads SEALED 2025-05-17..2026-06-14).

Tracks both:
  - Baseline (validated VAULT + SEALED): NQ & ES Long 09:30 -> 15:58 ET, unstopped
  - Refinement (from EXPLORE anatomy): NQ & ES Long 09:30 -> 14:00 ET, plus 0.75 ADR catastrophe stop on NQ

Stages:
  log       nightly; freezes completed Post-OPEX sessions >= 2026-12-18 into log.parquet + sessions.json,
            writes BLIND COUNTS ONLY (zero dollars/R) to public/forward_shadow_counts.json key postOpexMondayPaper.
  read      ONE formal read once n >= 12 or today >= 2027-12-31; logs a FORWARD look first, refuses repeat.
  selftest  verifies OPEX calendar detection, gap-safe stop bar-walk, and zero P&L leakage in counts JSON.
"""
import datetime, hashlib, json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'post_opex_monday_forward')
LOG_P = os.path.join(OUT, 'log.parquet')
SESS_P = os.path.join(OUT, 'sessions.json')
READ_P = os.path.join(OUT, 'read.json')
COUNTS_P = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')

KEY = 'postOpexMondayPaper'
FAMILY = CLAIM = 'post_opex_monday_forward_20261217'
PREREG = 'docs/POST_OPEX_MONDAY_WATCH_SPEC_20261217.md'
SCRIPT = 'scripts/edge_plan/post_opex_monday_forward.py'
FWD_START = '2026-12-18'
WARM_FROM = '2026-10-15'
READ_N = 12          # 12 monthly Post-OPEX Mondays (~1 year)
READ_BY = '2027-12-31'
COST_PTS = {'NQ': 1.0, 'ES': 0.25}
MULT_MICRO = {'NQ': 2.0, 'ES': 5.0}   # 1 MNQ = $2/pt, 1 MES = $5/pt
BLIND_KEYS = {'prereg', 'since', 'n_nq', 'n_es', 'target', 'read_by', 'ready_for_read', 'read_done', 'last_event', 'data_through', 'rule_sha', 'updated'}


def rule_sha():
    return hashlib.sha256(open(os.path.join(ROOT, SCRIPT), 'rb').read()).hexdigest()[:16]


def load_recent_root(sym):
    path = os.path.join(ROLL_DIR, f'stitched_1m_{sym}.parquet')
    df = pd.read_parquet(
        path, columns=['open', 'high', 'low', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(WARM_FROM))],
    )
    assert len(df) == 0 or df['trade_date'].min() >= pd.Timestamp(WARM_FROM), 'refused: warm-up bound violated'
    if len(df) == 0:
        return pd.DataFrame(), {}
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

    rows, rth_bars = [], {}
    for i in range(len(uniq_td)):
        sl = order[starts[i]:ends[i]]
        if len(sl) < 60:
            continue
        rm = et[sl]; ro = op[sl]; rh = hi[sl]; rl = lo[sl]
        rec = {'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
               'day_rng': float(np.nanmax(rh) - np.nanmin(rl))}
        for c in (570, 840, 958):
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)
        m = (rm >= 570) & (rm <= 958)
        rth_bars[pd.Timestamp(uniq_td[i])] = (rm[m], ro[m], rl[m])

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['dom'] = dt.dt.day; g['dow'] = dt.dt.dayofweek
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    is_opex_fri = (g['dow'] == 4) & (g['dom'] >= 15) & (g['dom'] <= 21)
    g['trig'] = (~g['roll']) & is_opex_fri.shift(1).fillna(False).astype(bool) & np.isfinite(g['adr20'])
    return g, rth_bars


def walk_stop_until(entry, exit_px, adr, rm, ro, rl, end_min, stop_adr, cost, mult):
    stop_px = entry - stop_adr * adr
    ex = exit_px
    hit = False
    for k in range(len(rm)):
        if rm[k] > end_min:
            break
        if rl[k] <= stop_px:
            ex = min(float(ro[k]), stop_px)
            hit = True
            break
    pts = (ex - entry) - cost
    return round(pts, 2), round(pts / adr, 5), round(pts * mult, 2), hit


def update_log():
    os.makedirs(OUT, exist_ok=True)
    frozen = json.load(open(SESS_P)) if os.path.exists(SESS_P) else {}
    data_through = None

    for sym in ('NQ', 'ES'):
        g, rth_bars = load_recent_root(sym)
        if len(g) and sym == 'NQ':
            data_through = str(pd.to_datetime(g['trade_date']).max().date())
        if len(g) == 0:
            continue
        cost = COST_PTS[sym]; mult = MULT_MICRO[sym]
        fwd = g[(g['trade_date'] >= pd.Timestamp(FWD_START)) & g['trig']]
        for row in fwd.itertuples():
            d_str = str(pd.Timestamp(row.trade_date).date())
            k_id = f'{d_str}_{sym}'
            if k_id in frozen:
                continue
            if not (np.isfinite(row.m_570) and np.isfinite(row.m_840) and np.isfinite(row.m_958)):
                continue
            td = pd.Timestamp(row.trade_date)
            adr = float(row.adr20); ent = float(row.m_570); p14 = float(row.m_840); p16 = float(row.m_958)
            pts_16 = (p16 - ent) - cost
            pts_14 = (p14 - ent) - cost
            rm, ro, rl = rth_bars.get(td, (np.array([]), np.array([]), np.array([])))
            ps14, rs14, us14, hs14 = walk_stop_until(ent, p14, adr, rm, ro, rl, 840, 0.75, cost, mult)
            frozen[k_id] = dict(
                trade_date=d_str, sym=sym, adr20=round(adr, 2),
                entry_0930=round(ent, 2), exit_1400=round(p14, 2), exit_1558=round(p16, 2),
                pts_1558=round(pts_16, 2), r_1558=round(pts_16 / adr, 5), usd_1558=round(pts_16 * mult, 2),
                pts_1400=round(pts_14, 2), r_1400=round(pts_14 / adr, 5), usd_1400=round(pts_14 * mult, 2),
                pts_1400_s75=ps14, r_1400_s75=rs14, usd_1400_s75=us14, hit_s75=hs14,
                logged_at=datetime.datetime.now().isoformat(timespec='seconds'),
            )

    tmp_s = f'{SESS_P}.{os.getpid()}.tmp'
    json.dump(frozen, open(tmp_s, 'w'), indent=1, sort_keys=True)
    os.replace(tmp_s, SESS_P)
    if frozen:
        pd.DataFrame(list(frozen.values())).sort_values(['trade_date', 'sym']).to_parquet(LOG_P, index=False)

    n_nq = sum(1 for v in frozen.values() if v['sym'] == 'NQ')
    n_es = sum(1 for v in frozen.values() if v['sym'] == 'ES')
    today = datetime.date.today().isoformat()
    dates = [v['trade_date'] for v in frozen.values()]
    counts = dict(
        prereg=PREREG, since=FWD_START, n_nq=n_nq, n_es=n_es,
        target=READ_N, read_by=READ_BY,
        ready_for_read=bool(n_nq >= READ_N or today >= READ_BY),
        read_done=os.path.exists(READ_P),
        last_event=max(dates) if dates else None,
        data_through=data_through, rule_sha=rule_sha(),
        updated=datetime.datetime.now().isoformat(timespec='seconds'),
    )
    assert set(counts.keys()) == BLIND_KEYS, 'blind-count schema violated!'
    cur = json.load(open(COUNTS_P)) if os.path.exists(COUNTS_P) else {}
    cur[KEY] = counts
    tmp_c = f'{COUNTS_P}.opex.{os.getpid()}.tmp'
    json.dump(cur, open(tmp_c, 'w'), indent=1)
    os.replace(tmp_c, COUNTS_P)
    print(f'post_opex_monday_forward: {json.dumps(counts)}')


def read_once():
    assert not os.path.exists(READ_P), 'already read once: ' + READ_P
    frozen = json.load(open(SESS_P)) if os.path.exists(SESS_P) else {}
    n_nq = sum(1 for v in frozen.values() if v['sym'] == 'NQ')
    today = datetime.date.today().isoformat()
    assert n_nq >= READ_N or today >= READ_BY, f'not due yet: n_nq={n_nq}/{READ_N}, read_by={READ_BY}'
    df = pd.DataFrame(list(frozen.values())).sort_values(['trade_date', 'sym']).reset_index(drop=True)
    lk = dict(
        family=FAMILY, dataWindow=f"FORWARD {FWD_START}..{df['trade_date'].max()} stitched 1m NQ/ES",
        kind='FORWARD', tests=1,
        label='ONE FORWARD READ: Post-OPEX Monday NQ/ES Long (09:30->15:58 baseline + 09:30->14:00)',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_read',
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, 'FORWARD look not logged: ' + r.stderr[-400:]
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']

    def smry(sub, rcol, ucol):
        if len(sub) == 0:
            return dict(n=0)
        x = sub[rcol].to_numpy(float); u = sub[ucol].to_numpy(float)
        n = len(x); mu = float(x.mean())
        rng = np.random.default_rng(1768)
        bm = x[rng.integers(0, n, size=(2000, n))].mean(axis=1)
        return dict(n=n, mean_r=round(mu, 4), usd_avg=round(float(u.mean()), 2),
                    total_usd=round(float(u.sum()), 2), wr=round(100.0 * float((u > 0).mean()), 1),
                    p_one=round(float((bm <= 0).mean()), 4))

    nq = df[df['sym'] == 'NQ']; es = df[df['sym'] == 'ES']
    out = dict(
        look=lid, read_date=today,
        NQ_1558=smry(nq, 'r_1558', 'usd_1558'), NQ_1400=smry(nq, 'r_1400', 'usd_1400'),
        NQ_1400_s75=smry(nq, 'r_1400_s75', 'usd_1400_s75'),
        ES_1558=smry(es, 'r_1558', 'usd_1558'), ES_1400=smry(es, 'r_1400', 'usd_1400'),
    )
    json.dump(out, open(READ_P, 'w'), indent=1)
    print(json.dumps(out, indent=1))


def selftest():
    # 1. Verify 2026-12-18 is 3rd Friday OPEX -> next trading day 2026-12-21 triggers!
    dts = pd.to_datetime(['2026-12-17', '2026-12-18', '2026-12-21', '2026-12-22'])
    is_opex = (dts.dayofweek == 4) & (dts.day >= 15) & (dts.day <= 21)
    trig = pd.Series(is_opex).shift(1).fillna(False).to_numpy()
    assert list(trig) == [False, False, True, False], f'OPEX calendar mismatch: {trig}'
    # 2. Verify stop walk respects 14:00 (840) cutoff and ignores post-14:00 dip
    pts, _, _, hit = walk_stop_until(20000.0, 20100.0, 400.0, np.array([600, 840, 900]),
                                     np.array([19950.0, 20100.0, 19500.0]), np.array([19900.0, 20050.0, 19400.0]),
                                     840, 0.75, 1.0, 2.0)
    assert (not hit) and abs(pts - 99.0) < 1e-6, f'14:00 cutoff stop bug: {pts}, {hit}'
    # 3. Verify stop hit before 14:00
    pts2, _, _, hit2 = walk_stop_until(20000.0, 20100.0, 400.0, np.array([600, 700]),
                                       np.array([19950.0, 19750.0]), np.array([19900.0, 19690.0]),
                                       840, 0.75, 1.0, 2.0)
    assert hit2 and abs(pts2 - (-301.0)) < 1e-6, f'stop hit mismatch: {pts2}'
    # 4. Verify zero outcome keys in BLIND_KEYS
    for bad in ('usd', 'pnl', 'mean_r', 'wr', 'sharpe', 'pts'):
        assert all(bad not in k for k in BLIND_KEYS), f'outcome leak: {bad}'
    print('post_opex_monday_forward selftest: PASS (4/4)')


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
