"""The opening half hour, in before 10:00: FORWARD paper log (register row 297; FROZEN prereg docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md;
family opening_half_hour_20261204). Row 296 (look 865) confirmed the 09:59 rule on 2011-2016. This log runs the SAME rule through the SAME
functions (opening_half_hour_vault.table / rides and its frozen rule file; hr-022) on every new completed session from 2026-12-07.
No order, no setup row, nothing live reads it.
Stages:
  log       nightly (scripts/run_daily_calibration.sh, right after scripts/lab/refresh_prices.sh rebuilt scratch/quant/roll/stitched_1m_<ROOT>):
            each new completed session of NQ / ES / RTY with a reading -> table open_half_hour_forward (ON CONFLICT DO NOTHING: a row is frozen
            at its first insert), then BLIND counts -> public/forward_shadow_counts.json key openHalfHour (no outcome is summarised).
  read N    ONE pre-registered read at its NQ event count (40 = tracking only; 107 / 214 / 428 = full reads): a FORWARD look is logged first.
  selftest  synthetic only.          parity   the windowed load against the frozen full-window path on explore history (equality only).
Bars loaded by `log`: 2026-07-01 on, never the held-back year; readings only before 2026-12-07, outcomes only from 2026-12-07.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_forward.py <stage>"""
import argparse
import datetime
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts')):
    sys.path.insert(0, _p)
import opening_half_hour_vault as V  # noqa: E402   the frozen rule and its functions (import only: its main() is guarded)

Q = V.Q
CFG = json.load(open(os.path.join(HERE, 'opening_half_hour_forward_rules.json')))       # frozen with the prereg
SPEC = V.RULES[CFG['rule']]                                                           # the confirmed rule, read from the frozen rule file
FORWARD_FROM, HIST_FROM, WIN_DAYS = CFG['forward_from'], CFG['hist_from'], int(CFG['hist_window_days'])
ROOTS, PRIMARY, OUTER = CFG['roots'], CFG['primary_root'], float(CFG['outer_band'])
REF, FLOOR = float(CFG['ref_effect']), float(CFG['floor'])
TRACKING, FULL, A_CONFIRM, A_WEAKER = list(CFG['tracking_reads']), list(CFG['full_reads']), list(CFG['alpha_confirm']), float(CFG['alpha_weaker'])
PREREG = 'docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md'
CLAIM = 'opening_half_hour_forward_20261204'
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour_forward')
BAR_COLS = ['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date']
CODE = ('scripts/edge_plan/opening_half_hour_forward.py', 'scripts/edge_plan/opening_half_hour_forward_rules.json',
        'scripts/edge_plan/opening_half_hour_vault.py', 'scripts/edge_plan/opening_half_hour_vault_rules.json')
COUNT_KEYS = {'prereg', 'row', 'since', 'sessions', 'n', 'long', 'short', 'outer', 'target', 'read_kind', 'ready_for_read', 'reads_done', 'last_session',
              'bars_through', 'es_sessions', 'es_events', 'rty_sessions', 'rty_events', 'rule_sha', 'updated'}          # counts only: no outcome field may be added
DB_COLS = ['root', 'trade_date', 'contract', 'decision_ns', 'entry_at', 'er', 'mv', 'fl', 'pctl', 'side', 'is_event', 'is_outer', 'adr20', 'entry_price',
           'barrier_pts', 'ride', 'gross_pts', 'e_high', 'e_low', 'e_close', 'forward', 'rule_sha']


def rule_sha():
    h = hashlib.sha256()
    for p in CODE:
        h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:16]


# ---------------------------------------------------------------- bars and the frozen rule
def load_window(root, a, b):
    """stitched minutes of [a, b] as the frozen rule's frame. The held-back year can never be inside the window."""
    a, b = pd.Timestamp(a), pd.Timestamp(b); s0, s1 = (pd.Timestamp(x) for x in V.SEALED)
    assert b < s0 or a > s1, 'refused: the window touches the held-back year'
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=BAR_COLS, filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert not len(d) or (td.min() >= a and td.max() <= b and not ((td >= s0) & (td <= s1)).any())
    cal = pd.read_parquet(os.path.join(V.STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front'])
    return V.frame_from(d, cal[cal.thin_front.astype(bool)].trade_date) if len(d) else None


def forward_rows(B, first_day, spec=SPEC):
    """The frozen rule's sessions from first_day on, with outcomes, for COMPLETED sessions only (the frame must hold bars past the end of the
    two-hour horizon). Readings before first_day are used as the reference only: no outcome is computed for them."""
    E = V.table(B, spec['clock'], spec['reading'])
    F = E[E.trade_date >= pd.Timestamp(first_day)].reset_index(drop=True)
    if not len(F):
        return F.assign(entry=[], ride=[], gross=[], start_ns=[], outer=[], e_high=[], e_low=[], e_close=[])
    start = F.ns.to_numpy() + (1 + spec['delay']) * V.NS
    done = (start + spec['horizon'] * V.NS) <= int(B.ns.max())
    Z = V.rides(B, F[done].reset_index(drop=True), spec['delay'], spec['k'], spec['horizon'])
    Z['outer'] = ((Z.p - 0.5).abs() >= OUTER).to_numpy()
    eb = B.drop_duplicates('ns').set_index('ns')[['high', 'low', 'close']].reindex(Z.start_ns.to_numpy())
    Z['e_high'], Z['e_low'], Z['e_close'] = eb.high.to_numpy(float), eb.low.to_numpy(float), eb.close.to_numpy(float)
    return Z


def records(Z, root, sha):
    """DB rows (plain Python types) from forward_rows."""
    out = []
    for z in Z.itertuples(index=False):
        out.append((root, pd.Timestamp(z.trade_date).date(), str(z.contract), int(z.ns), pd.Timestamp(int(z.start_ns), tz='UTC').to_pydatetime(), float(z.er),
                    None if not np.isfinite(z.mv) else float(z.mv), None if not np.isfinite(z.fl) else float(z.fl), float(z.p), int(z.s), bool(z.fifth), bool(z.outer),
                    float(z.adr), float(z.entry), float(SPEC['k'] * z.adr), int(z.ride), float(z.gross),
                    *(None if not np.isfinite(v) else float(v) for v in (z.e_high, z.e_low, z.e_close)),
                    bool(pd.Timestamp(z.trade_date) >= pd.Timestamp(FORWARD_FROM)), sha))
    return out


# ---------------------------------------------------------------- the pre-registered read (pure parts)
def next_read(n, done=()):
    """The next registered read not yet done: (count, kind, one-sided alpha for a forward confirmation or None)."""
    for c in sorted(TRACKING + FULL):
        if c in done:
            continue
        return (c, 'tracking', None) if c in TRACKING else (c, 'full', A_CONFIRM[FULL.index(c)])
    return (None, None, None)


def zone(m, p0, p_ref, p_neg, alpha_confirm, es_ride, usd):
    """m = mean ride of the events; p0 = share of bootstrap means <= 0; p_ref = share >= the history's effect; p_neg = share >= 0.
    NEGATIVE: the whole interval is below zero. WEAKER THAN ITS HISTORY: the whole interval is below the history's effect.
    CONFIRMED FORWARD (full reads only): one-sided p under this read's alpha, effect >= the floor, ES and dollars positive.
    Otherwise TRACKING (point estimate above zero) or UNDECIDED (at or below zero, the history's effect still inside the interval)."""
    if p_neg < A_WEAKER:
        return 'NEGATIVE'
    if p_ref < A_WEAKER:
        return 'WEAKER THAN ITS HISTORY'
    if alpha_confirm is not None and p0 < alpha_confirm and m >= FLOOR and es_ride > 0 and usd > 0:
        return 'CONFIRMED FORWARD'
    return 'TRACKING' if m > 0 else 'UNDECIDED'


def boot_shares(x, days):
    """Day-block and month-block bootstrap of the mean (the frozen test's own bootstrap); each share is the LARGER of the two, so every
    zone is the harder one to reach."""
    x = np.asarray(x, float); d = pd.to_datetime(pd.Series(days))
    a, b = Q.boot_mean(x, d.to_numpy(), seed=V.SEED), Q.boot_mean(x, d.dt.to_period('M').astype(str).to_numpy(), seed=V.SEED)
    f = lambda g: max(float(g(a).mean()), float(g(b).mean()), 1.0 / len(a))          # noqa: E731
    return dict(p0=f(lambda m: m <= 0), p_ref=f(lambda m: m >= REF), p_neg=f(lambda m: m >= 0), ci90=[float(np.percentile(a, 5)), float(np.percentile(a, 95))])


def read_stats(Zn, Zy, n, alpha_confirm):
    """Zn / Zy: NQ / ES event rows in date order (ride, gross, trade_date, outer, s). The read uses exactly the first n NQ events."""
    Z = Zn.sort_values('trade_date').head(n); last = Z.trade_date.max(); Y = Zy[Zy.trade_date <= last]
    m = float(Z.ride.mean()); usd = float(2 * (Z.gross.mean() - Q.COST)); sh = boot_shares(Z.ride, Z.trade_date); es = float(Y.ride.mean()) if len(Y) else float('nan')
    tri = lambda q: [int(len(q)), float(q.ride.mean()) if len(q) else float('nan'), float(2 * (q.gross.mean() - Q.COST)) if len(q) else float('nan')]   # noqa: E731
    return dict(n=int(len(Z)), through=str(pd.Timestamp(last).date()), effect=m, usd_per_trade_1mnq=usd, barriers=[int((Z.ride > 0).sum()), int((Z.ride < 0).sum()), int((Z.ride == 0).sum())],
                **sh, ref_effect=REF, alpha_confirm=alpha_confirm, es=[int(len(Y)), es], long=tri(Z[Z.s == 1]), short=tri(Z[Z.s == -1]), outer_tenth=tri(Z[Z.outer]), next_tenth=tri(Z[~Z.outer]),
                verdict=zone(m, sh['p0'], sh['p_ref'], sh['p_neg'], alpha_confirm, es, usd))


# ---------------------------------------------------------------- database, counts (blind)
def connect():
    from ml_meta_labeling.db import get_connection
    return get_connection()


def reads_done():
    return sorted(int(f[5:-5]) for f in (os.listdir(OUT) if os.path.isdir(OUT) else []) if f.startswith('read_') and f.endswith('.json'))


def counts_block(conn, bars_through=None):
    """Counts only (blind): no ride, no points, no dollars."""
    with conn.cursor() as cur:
        cur.execute("""SELECT root, count(*)::int, count(*) FILTER (WHERE is_event)::int, count(*) FILTER (WHERE is_event AND side = 1)::int,
                              count(*) FILTER (WHERE is_event AND side = -1)::int, count(*) FILTER (WHERE is_event AND is_outer)::int, max(trade_date)::text
                       FROM open_half_hour_forward WHERE forward GROUP BY root""")
        c = {r[0]: r[1:] for r in cur.fetchall()}
    z = (0, 0, 0, 0, 0, None); p, es, rty = c.get(PRIMARY, z), c.get('ES', z), c.get('RTY', z); done = reads_done(); tgt, kind, _ = next_read(p[1], done)
    return dict(prereg=PREREG, row=297, since=FORWARD_FROM, sessions=p[0], n=p[1], long=p[2], short=p[3], outer=p[4], target=tgt, read_kind=kind,
                ready_for_read=bool(tgt is not None and p[1] >= tgt), reads_done=done, last_session=p[5], bars_through=bars_through,
                es_sessions=es[0], es_events=es[1], rty_sessions=rty[0], rty_events=rty[1], rule_sha=rule_sha(), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try:
        cur = json.load(open(path))
    except (OSError, ValueError):
        cur = {}
    cur['openHalfHour'] = block; tmp = f'{path}.ohh.{os.getpid()}.tmp'
    json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage(to=None):
    from psycopg2.extras import execute_values
    conn = connect(); sha = rule_sha(); to = pd.Timestamp(to) if to else pd.Timestamp(datetime.date.today()); through = None
    for root in ROOTS:
        with conn.cursor() as cur:
            cur.execute('SELECT max(trade_date) FROM open_half_hour_forward WHERE root = %s', (root,)); last = cur.fetchone()[0]
        first = max(pd.Timestamp(FORWARD_FROM), pd.Timestamp(last) + pd.Timedelta(days=1)) if last else pd.Timestamp(FORWARD_FROM)
        B = load_window(root, max(pd.Timestamp(HIST_FROM), first - pd.Timedelta(days=WIN_DAYS)), to)
        if B is None:
            print(f'{root}: no bars in the window'); continue
        bt = pd.Timestamp(B.trade_date.max()).date().isoformat(); through = bt if root == PRIMARY else through
        ref_n = int(V.table(B, SPEC['clock'], SPEC['reading'], keep_all=True)[SPEC['reading']].notna().sum())
        Z = forward_rows(B, first); rows = records(Z, root, sha)
        if rows:
            with conn.cursor() as cur:
                execute_values(cur, f"INSERT INTO open_half_hour_forward ({', '.join(DB_COLS)}) VALUES %s ON CONFLICT (root, trade_date) DO NOTHING", rows)
            conn.commit()
        print(f'{root}: bars through {bt}; sessions with a reading in the window {ref_n}; new sessions from {first.date()}: {len(rows)} (events {int(Z.fifth.sum()) if len(Z) else 0})', flush=True)
        del B
    blk = counts_block(conn, through); write_counts(blk); conn.close()
    print('counts: ' + json.dumps({k: blk[k] for k in ('sessions', 'n', 'long', 'short', 'outer', 'target', 'read_kind', 'ready_for_read', 'last_session', 'bars_through')}))


def read_stage(n):
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, f'read_{n}.json'); conn = connect(); done = reads_done(); tgt, kind, alpha = next_read(0, done)
    if os.path.exists(rp):
        sys.exit(f'refused: the read at {n} events is already done ({rp})')
    if n != tgt:
        sys.exit(f'refused: the next registered read is at {tgt} events, not {n}')
    blk = counts_block(conn)
    if blk['n'] < n:
        sys.exit(f"refused: {blk['n']} forward events so far, the read is at {n}")
    lk = dict(family=V.FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ+ES 1-min bars, first {n} NQ events', kind='FORWARD', tests=1, label=f'Row 297 forward read at {n} events ({kind}): the opening half hour entered at 09:59',
              script=CODE[0], prereg=PREREG, claimSlug=CLAIM, ref=f'opening_half_hour_20261204_forward_read_{n}', notes={'rule_sha': rule_sha(), 'kind': kind, 'alpha_confirm': alpha})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    q = "SELECT trade_date, side AS s, ride, gross_pts AS gross, is_outer AS outer FROM open_half_hour_forward WHERE forward AND is_event AND root = %s ORDER BY trade_date"
    Zn, Zy = (pd.read_sql(q, conn, params=(x,), parse_dates=['trade_date']) for x in (PRIMARY, 'ES'))
    res = read_stats(Zn, Zy, n, alpha); res.update(look=look, kind=kind, rule_sha=rule_sha())
    json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1)); write_counts(counts_block(conn)); conn.close()


# ---------------------------------------------------------------- parity on explore history (equality only) and selftest
def parity():
    """The windowed load must give the frozen full-window path's rows exactly. Explore history (already read by rows 290-296); prints
    equality only, no result number."""
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_parity.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ+ES 1-min bars (explore history already read; equality check of two code paths, no statistic)', kind='EXPLORE', tests=0,
                  label='Row 297 parity: the forward log windowed load against the frozen full-window rule, last 60 explore sessions', script=CODE[0], prereg=PREREG, claimSlug=CLAIM,
                  ref='opening_half_hour_20261204_forward_parity1', notes={'equality_only': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    cols = ['er', 'p', 's', 'fifth', 'adr', 'entry', 'ride', 'gross']; ok = True
    for root in ('NQ', 'ES'):
        full = V.rule_events(V.frame(root, 'calib'), SPEC); days = sorted(full.trade_date.unique())[-60:]; first = pd.Timestamp(days[0])
        W_ = forward_rows(load_window(root, first - pd.Timedelta(days=WIN_DAYS), V.WINDOWS['calib'][1]), first)
        M = full[full.trade_date >= first].merge(W_, on='trade_date', suffixes=('_f', '_w'), how='outer', indicator=True)
        same = bool((M._merge == 'both').all() and all(np.allclose(M[c + '_f'].to_numpy(float), M[c + '_w'].to_numpy(float), rtol=0, atol=1e-9) for c in cols))
        print(f'{root}: sessions compared {len(M)} ({first.date()} .. {pd.Timestamp(days[-1]).date()}), in both {int((M._merge == "both").sum())}, every column equal: {same}'); ok &= same
    assert ok, 'PARITY FAILED'; print('parity: pass')


def selftest():
    d = V.vsynth(200, 5); days = sorted(pd.to_datetime(d.trade_date).unique()); first = days[-30]
    full = V.rule_events(V.frame_from(d), SPEC); full = full[full.trade_date >= first].reset_index(drop=True)
    dw = d[pd.to_datetime(d.trade_date) >= days[-120]]; Bw = V.frame_from(dw); Zw = forward_rows(Bw, first)
    assert len(Zw) == len(full) > 20 and (Zw.trade_date.to_numpy() == full.trade_date.to_numpy()).all()
    for c in ('er', 'p', 's', 'fifth', 'adr', 'entry', 'ride', 'gross'):
        assert np.allclose(Zw[c].to_numpy(float), full[c].to_numpy(float), rtol=0, atol=1e-9), c
    assert Zw.trade_date.min() >= first and set(Zw.outer) <= {True, False} and (Zw.outer == ((Zw.p - 0.5).abs() >= OUTER)).all() and (Zw.outer <= Zw.fifth).all()
    print('S1 a 120-day window gives the frozen full-history rule\'s rows exactly (reading, percentile, side, fifth, ADR20, entry, ride, points); no row before the first forward day')
    last = days[-1]; cut = pd.Timestamp(last.strftime('%Y-%m-%d') + ' 11:00', tz=V.DA.ET).tz_convert('UTC')
    Zc = forward_rows(V.frame_from(dw[pd.to_datetime(dw.ts_utc) < cut]), first)
    assert last not in set(Zc.trade_date) and len(Zc) == len(Zw) - int(last in set(Zw.trade_date)) and np.allclose(Zc.ride.to_numpy(float), Zw[Zw.trade_date < last].ride.to_numpy(float))
    D = Bw[Bw.trade_date == Zw.trade_date.iloc[-1]]; z = Zw.iloc[-1]; e = D[D.clock == 600].iloc[0]
    assert z.start_ns == int(e.ns) and z.entry == float(e.open) and z.e_high == float(e.high) and z.e_low == float(e.low) and z.e_close == float(e.close)
    print('S2 a session whose two hours are not complete is not logged (the earlier sessions are unchanged); the entry bar is the 09:59 bar')
    assert zone(0.12, 0.001, 0.70, 0.999, 0.005, 0.05, 30.0) == 'CONFIRMED FORWARD' and zone(0.12, 0.001, 0.70, 0.999, None, 0.05, 30.0) == 'TRACKING'
    assert zone(0.12, 0.02, 0.70, 0.98, 0.005, 0.05, 30.0) == 'TRACKING' and zone(0.12, 0.001, 0.70, 0.999, 0.005, -0.01, 30.0) == 'TRACKING'
    assert zone(-0.02, 0.60, 0.20, 0.40, 0.03, 0.01, -5.0) == 'UNDECIDED' and zone(-0.05, 0.80, 0.03, 0.20, 0.03, 0.01, -9.0) == 'WEAKER THAN ITS HISTORY'
    assert zone(-0.20, 0.99, 0.001, 0.01, 0.03, -0.1, -60.0) == 'NEGATIVE' and zone(0.03, 0.30, 0.04, 0.70, 0.03, 0.01, 5.0) == 'WEAKER THAN ITS HISTORY'
    assert next_read(0) == (40, 'tracking', None) and next_read(55, [40]) == (107, 'full', 0.005) and next_read(300, [40, 107, 214]) == (428, 'full', 0.03) and next_read(9, [40, 107, 214, 428])[0] is None
    assert abs(sum(A_CONFIRM) - 0.05) < 1e-12 and len(A_CONFIRM) == len(FULL)
    print('S3 verdict zones and the read schedule ok (confirmation only at a full read; the three full reads spend 0.05 in total)')
    rng = np.random.default_rng(7); dd = pd.bdate_range('2027-01-04', periods=700)

    def ev(mu, n):
        p_t = 0.371 + mu / 2; r = rng.choice([1.0, -1.0, 0.0], n, p=[p_t, 0.742 - p_t, 0.258]); s = rng.choice([1, -1], n)
        return pd.DataFrame({'trade_date': dd[:n], 's': s, 'ride': r, 'gross': r * 160.0, 'outer': rng.random(n) < 0.5})
    v = {mu: [read_stats(ev(mu, 428), ev(mu, 428), 428, 0.03)['verdict'] for _ in range(40)] for mu in (REF, 0.0, -0.20)}
    share = lambda mu, w: float(np.mean([x == w for x in v[mu]]))                    # noqa: E731
    print('S4 428 synthetic events, 40 runs each: history\'s effect -> CONFIRMED %.2f, WEAKER %.2f | no effect -> WEAKER %.2f, CONFIRMED %.2f | -0.20 -> NEGATIVE %.2f'
          % (share(REF, 'CONFIRMED FORWARD'), share(REF, 'WEAKER THAN ITS HISTORY'), share(0.0, 'WEAKER THAN ITS HISTORY'), share(0.0, 'CONFIRMED FORWARD'), share(-0.20, 'NEGATIVE')))
    assert share(REF, 'CONFIRMED FORWARD') >= 0.40 and share(REF, 'WEAKER THAN ITS HISTORY') <= 0.20 and share(0.0, 'CONFIRMED FORWARD') <= 0.15 and share(0.0, 'WEAKER THAN ITS HISTORY') >= 0.40 and share(-0.20, 'NEGATIVE') >= 0.90
    rec = records(Zw.head(3), 'NQ', 'x' * 16); assert len(rec) == 3 and len(rec[0]) == len(DB_COLS) and rec[0][20] is False and isinstance(rec[0][15], int) and rec[0][4].tzinfo is not None
    blk = dict(prereg=PREREG, row=297, since=FORWARD_FROM, sessions=3, n=1, long=1, short=0, outer=0, target=40, read_kind='tracking', ready_for_read=False, reads_done=[], last_session='2026-12-09',
               bars_through='2026-12-09', es_sessions=3, es_events=1, rty_sessions=3, rty_events=2, rule_sha=rule_sha(), updated='x')
    tmp = os.path.join(os.environ.get('TMPDIR', '/tmp'), f'ohh_counts_{os.getpid()}.json'); json.dump({'other': {'n': 5}}, open(tmp, 'w')); write_counts(blk, tmp); got = json.load(open(tmp)); os.remove(tmp)
    assert got['other'] == {'n': 5} and got['openHalfHour']['n'] == 1
    try:
        write_counts(dict(blk, ride=0.1), tmp); raise SystemExit('S5 failed: an outcome field was written')
    except AssertionError:
        pass
    print('S5 DB rows well-formed (a synthetic 2012 row is not flagged forward); counts merge keeps other keys and refuses any outcome field')
    print('selftest: 5/5 pass')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'parity', 'log', 'read']); ap.add_argument('n', nargs='?', type=int); ap.add_argument('--to', default=None)
    a = ap.parse_args()
    if a.stage == 'read' and a.n is None:
        sys.exit('read needs the event count of the registered read')
    {'selftest': selftest, 'parity': parity, 'log': lambda: log_stage(a.to), 'read': lambda: read_stage(a.n)}[a.stage]()


if __name__ == '__main__':
    main()
