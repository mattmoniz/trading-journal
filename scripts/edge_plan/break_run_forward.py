"""Break and run: the FORWARD paper log (register row 328; FROZEN design docs/BREAK_RUN_SIM1_DESIGN_20261205.md sections 2, 7, 8; family break_run_forward_20261205).
Row 325 (look 941) confirmed the cash-hours break trade on 2010-2016. This log runs the SAME trade through the SAME functions (older_years_checks.book ->
range_traverse.events + globex_break_run.trades; hr-022) on every completed NQ session from 2026-12-07 and tags each trade TAKEN / SKIPPED with row 327's frozen
picker (stacked_picker; logged only) and with row 329's plain rule (rule_near_half: the break bar closed in the half of yesterday's cash range on the break's
side = stacked_score's p_pd signal above zero; logged only). No order, no setup row, nothing live reads it. Sim1's fills are NOT the judged record; this table is.
Stages:
  log       nightly, after scripts/lab/refresh_prices.sh rebuilt scratch/quant/roll/stitched_1m_<ROOT>: each new completed session's trades -> table
            break_run_forward (ON CONFLICT DO NOTHING: a row is frozen at its first insert), then BLIND counts -> public/forward_shadow_counts.json key breakRun.
  dry       the same pipeline on the stored sessions BEFORE 2026-12-07, printing break bars, sides and the picker's tag only (no outcome is printed or stored):
            a wiring check against the live service's readings.
  read      the ONE pre-registered read (60 paper trades, or 2027-01-18 if earlier): a FORWARD look is logged first; a second read is refused.
  counts    rewrite the blind counts.          selftest  synthetic only.
Bars loaded: 2026-07-01 on, never the held-back year; outcomes stored only from 2026-12-07.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_forward.py <stage>"""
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
import older_years_checks as OYC  # noqa: E402        row 325's book of break trades (import only: its main() is guarded)
import opening_half_hour_forward as OHF  # noqa: E402   the windowed, held-back-safe bar load
import opening_half_hour_vault as V  # noqa: E402
import stacked_picker as SP  # noqa: E402             row 327's frozen picker
import stacked_score as SS  # noqa: E402

SYM, FORWARD_FROM, HIST_FROM = 'NQ', '2026-12-07', '2026-07-01'
READ_N, READ_BY, NEG_USD, COST_PTS, USD_PT = 60, '2027-01-18', -100.0, 1.0, 2.0          # frozen (design doc section 8): one MNQ, a 1-point cost, NEGATIVE under -100 a trade
FAMILY = CLAIM = 'break_run_forward_20261205'; PREREG = 'docs/BREAK_RUN_SIM1_DESIGN_20261205.md'; ROW = 328
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json'); OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_run_forward'); READ_PATH = os.path.join(OUT, 'read.json')
CODE = ('scripts/edge_plan/break_run_forward.py', 'scripts/edge_plan/older_years_checks.py', 'scripts/edge_plan/globex_break_run.py', 'scripts/edge_plan/range_traverse.py',
        'scripts/edge_plan/stacked_picker.py', 'scripts/edge_plan/stacked_picker_frozen.json')
COUNT_KEYS = {'prereg', 'row', 'since', 'sessions', 'n', 'on', 'ib', 'long', 'short', 'taken', 'skipped', 'rule_true', 'rule_false', 'target', 'read_by', 'ready_for_read', 'read_done', 'last_session', 'bars_through',
              'rule_sha', 'updated'}                                                    # counts only: no outcome field may be added
DB_COLS = ['root', 'trade_date', 'cell', 'contract', 'break_ns', 'entry_at', 'side', 'range_high', 'range_low', 'adr20', 'entry_price', 'dist_pts', 'risk_pts', 'code', 'gross_pts',
           'held_min', 'picker_forecast', 'picker_taken', 'rule_near_half', 'forward', 'rule_sha']


def rule_sha():
    h = hashlib.sha256()
    for p in CODE:
        h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:16]


# ---------------------------------------------------------------- bars and the frozen functions
def tables(a, b):
    """The NQ frame and stacked_score.load's NQ session table (linked to ES) on the window [a, b]. stacked_score.load reads V.frame(root, 'calib'); for this call
    V.frame is swapped for the windowed load, so the signal code is the frozen one, only the bars differ. The held-back year can never be inside (load_window)."""
    orig, frames = V.frame, {}

    def win(root, _stage):
        frames[root] = OHF.load_window(root, a, b); assert frames[root] is not None, f'no {root} bars in the window'
        return frames[root]
    V.frame = win
    try:
        N, E = SS.load(SYM), SS.load('ES'); SS.link(N, E); SS.link(E, N)
    finally:
        V.frame = orig
    return frames[SYM], N


def completed(B):
    """Sessions whose 15:59 bar is in the frame (clock = the minute of the bar's CLOSE, so 16:00 = 960): only those have their exit."""
    return pd.DatetimeIndex(pd.to_datetime(B.loc[B.clock == 960, 'trade_date'].unique()))


def book_trades(B, N, first_day, last_day=None):
    """Row 325's counted trade (with the break, on the tick grid) for completed sessions in [first_day, last_day], each tagged by the frozen picker."""
    _, Z, _, _, _ = OYC.book(B); td = pd.to_datetime(Z.trade_date)
    keep = (td >= pd.Timestamp(first_day)) & td.isin(completed(B)) & np.isfinite(Z.gross.to_numpy(float))
    if last_day is not None:
        keep &= td <= pd.Timestamp(last_day)
    Z = Z[keep].reset_index(drop=True)
    if not len(Z):
        return Z.assign(fc=np.array([], float), taken=np.array([], bool), near=np.array([], object))
    Tr, X, _ = SS.t2_table(N, Z); Tr = Tr.copy(); Tr['fc'] = SP.forecast(X); Tr['taken'] = SP.taken(X); p = X[:, SP.COLS.index('p_pd')]
    Tr['near'] = [None if not np.isfinite(v) else bool(v > 0) for v in p]                  # row 329's plain rule; None when yesterday's range is not known
    return Tr


def records(Tr, sha):
    """DB rows (plain Python types). entry_at = the bar after the break bar."""
    return [(SYM, pd.Timestamp(z.trade_date).date(), str(z.cell), str(z.contract), int(z.ns), pd.Timestamp(int(z.ns) + V.NS, tz='UTC').to_pydatetime(), int(z.side), float(z.H), float(z.L),
             float(z.adr), float(z.entry), float(z.dist), float(z.risk), int(z.code), float(z.gross), float(z.held), float(z.fc), bool(z.taken), z.near, True, sha) for z in Tr.itertuples(index=False)]


# ---------------------------------------------------------------- the one read (pure part)
def read_stats(g, taken, near=None, n_cap=READ_N):
    """g = gross points of the paper trades in time order; the first n_cap count. Dollars a trade on one MNQ after the cost; NEGATIVE under NEG_USD, else CONTINUE."""
    g = np.asarray(g, float)[:n_cap]; t = np.asarray(taken, bool)[:n_cap]; usd = USD_PT * (g - COST_PTS); n = len(usd); m = float(usd.mean()) if n else float('nan')
    se = float(usd.std(ddof=1) / np.sqrt(n)) if n > 1 else float('nan')
    part = lambda k: dict(n=int(k.sum()), mean_usd=float(usd[k].mean()) if k.any() else None)   # noqa: E731
    nr = None if near is None else np.array([v is True or v == 1 for v in list(near)[:n_cap]], bool); nk = None if near is None else np.array([v is not None and v == v for v in list(near)[:n_cap]], bool)
    return dict(n=n, mean_usd=m, se_usd=se, sum_usd=float(usd.sum()), verdict=('NEGATIVE' if n and m < NEG_USD else 'CONTINUE'), bar_usd=NEG_USD,
                picker=dict(taken=part(t), skipped=part(~t), note='logged only: 60 trades cannot judge the picker (standard error of the gap about 130 dollars)'),
                rule=None if nr is None else dict(near_half=part(nr & nk), far_half=part(~nr & nk), note='row 329, logged only: 60 trades cannot judge the rule either'))


# ---------------------------------------------------------------- database, counts, stages
def connect():
    from ml_meta_labeling.db import get_connection
    return get_connection()


def counts_block(conn, bars_through=None):
    """Counts only (blind): no code, no points, no dollars."""
    with conn.cursor() as cur:
        cur.execute("""SELECT count(DISTINCT trade_date)::int, count(*)::int, count(*) FILTER (WHERE cell = 'ON_BO')::int, count(*) FILTER (WHERE cell = 'IB_BO')::int,
                              count(*) FILTER (WHERE side = 1)::int, count(*) FILTER (WHERE side = -1)::int, count(*) FILTER (WHERE picker_taken)::int,
                              count(*) FILTER (WHERE NOT picker_taken)::int, count(*) FILTER (WHERE rule_near_half)::int, count(*) FILTER (WHERE rule_near_half IS FALSE)::int,
                              max(trade_date)::text FROM break_run_forward WHERE forward AND root = %s""", (SYM,))
        s, n, on, ib, lo, sh, tk, sk, rt, rf, last = cur.fetchone()
    done = os.path.exists(READ_PATH); due = (n >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not done
    return dict(prereg=PREREG, row=ROW, since=FORWARD_FROM, sessions=s, n=n, on=on, ib=ib, long=lo, short=sh, taken=tk, skipped=sk, rule_true=rt, rule_false=rf, target=READ_N, read_by=READ_BY, ready_for_read=bool(due),
                read_done=bool(done), last_session=last, bars_through=bars_through, rule_sha=rule_sha(), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try:
        cur = json.load(open(path))
    except (OSError, ValueError):
        cur = {}
    cur['breakRun'] = block; tmp = f'{path}.brk.{os.getpid()}.tmp'
    json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage():
    from psycopg2.extras import execute_values
    conn = connect(); sha = rule_sha(); B, N = tables(HIST_FROM, pd.Timestamp(datetime.date.today())); through = pd.Timestamp(B.trade_date.max()).date().isoformat()
    Tr = book_trades(B, N, FORWARD_FROM); rows = records(Tr, sha)
    if rows:
        with conn.cursor() as cur:
            execute_values(cur, f"INSERT INTO break_run_forward ({', '.join(DB_COLS)}) VALUES %s ON CONFLICT (root, trade_date, cell) DO NOTHING", rows)
        conn.commit()
    blk = counts_block(conn, through); write_counts(blk); conn.close()
    print(f'bars through {through}; paper trades found from {FORWARD_FROM}: {len(rows)}'); print('counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {"prereg", "rule_sha", "updated"})}))


def dry_stage(last_n=4):
    """Wiring check on sessions BEFORE the forward window: break bar, range, side and the picker's tag only. Nothing is stored; no outcome column is printed."""
    B, N = tables(HIST_FROM, pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)); days = np.sort(pd.to_datetime(B.trade_date.unique()))[-last_n:]
    Tr = book_trades(B, N, days[0], days[-1]); print(f'bars through {pd.Timestamp(B.trade_date.max()).date()}; sessions shown {[str(pd.Timestamp(d).date()) for d in days]}; trades {len(Tr)}')
    for z in Tr.itertuples(index=False):
        et = pd.Timestamp(int(z.ns), tz='UTC').tz_convert('America/New_York').strftime('%Y-%m-%d %H:%M')
        print(f"  {z.cell} break bar {et} ET edge {z.edge} side {int(z.side):+d} range {z.L}-{z.H} entry {z.entry} picker {'TAKEN' if z.taken else 'SKIPPED'}, rule {'near half' if z.near else 'far half' if z.near is not None else 'n/a'}")
    rec = records(Tr, rule_sha()); assert all(len(r) == len(DB_COLS) for r in rec); print(f'records build: {len(rec)} rows x {len(DB_COLS)} columns (not written)')


def read_stage():
    os.makedirs(OUT, exist_ok=True); conn = connect()
    if os.path.exists(READ_PATH):
        sys.exit(f'refused: the one read is already done ({READ_PATH})')
    blk = counts_block(conn)
    if not blk['ready_for_read']:
        sys.exit(f"refused: {blk['n']} paper trades so far; the read is at {READ_N} or on {READ_BY}")
    lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ 1-min bars, the first {READ_N} paper trades (or all by {READ_BY})', kind='FORWARD', tests=1,
              label=f'Row {ROW} the one forward read: the cash-hours break trade on paper, dollars a trade on one MNQ after a 1-point cost; NEGATIVE under {NEG_USD:.0f}', script=CODE[0], prereg=PREREG,
              claimSlug=CLAIM, ref=f'{FAMILY}_read', notes={'rule_sha': rule_sha(), 'n_at_read': blk['n']})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    Z = pd.read_sql('SELECT gross_pts, picker_taken, rule_near_half FROM break_run_forward WHERE forward AND root = %s ORDER BY trade_date, break_ns', conn, params=(SYM,))
    res = read_stats(Z.gross_pts.to_numpy(float), Z.picker_taken.to_numpy(bool), list(Z.rule_near_half)); res.update(look=look, rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), trades_logged=int(len(Z)))
    json.dump(res, open(READ_PATH, 'w'), indent=1); print(json.dumps(res, indent=1)); write_counts(counts_block(conn)); conn.close()


def selftest():
    ok = []
    r = read_stats([10.0] * 60, [True] * 30 + [False] * 30); ok.append(('flat winners: +18 a trade, CONTINUE', abs(r['mean_usd'] - 18.0) < 1e-9 and r['verdict'] == 'CONTINUE' and r['n'] == 60))
    r = read_stats([-60.0] * 60, [True] * 60); ok.append(('-122 a trade: NEGATIVE', abs(r['mean_usd'] + 122.0) < 1e-9 and r['verdict'] == 'NEGATIVE'))
    r = read_stats([-49.0] * 60, [False] * 60); ok.append(('-100 exactly is not under the bar: CONTINUE', abs(r['mean_usd'] + 100.0) < 1e-9 and r['verdict'] == 'CONTINUE'))
    r = read_stats([-60.0] * 60 + [1000.0] * 20, [True] * 80); ok.append(('only the first 60 count', r['n'] == 60 and r['verdict'] == 'NEGATIVE'))
    r = read_stats([5.0, -3.0], [True, False]); ok.append(('picker split is counted, both sides', r['picker']['taken']['n'] == 1 and r['picker']['skipped']['n'] == 1 and abs(r['picker']['taken']['mean_usd'] - 8.0) < 1e-9))
    r = read_stats([], []); ok.append(('no trades: CONTINUE, n 0', r['n'] == 0 and r['verdict'] == 'CONTINUE'))
    r = read_stats([5.0, -3.0, 2.0], [True, False, True], [True, False, None]); ok.append(('rule split is counted; a trade with no reading is in neither side', r['rule']['near_half']['n'] == 1 and r['rule']['far_half']['n'] == 1 and r['verdict'] == 'CONTINUE'))
    try:
        write_counts({'gross': 1}, path=os.devnull); ok.append(('an outcome field in the counts is refused', False))
    except AssertionError:
        ok.append(('an outcome field in the counts is refused', True))
    ok.append(('the picker file is the frozen one', SP.load()['cols'] == SS.FEATS + SS.EXTRA))
    for name, good in ok:
        print(('ok  ' if good else 'FAIL') + ' ' + name)
    print(f'{sum(g for _, g in ok)} of {len(ok)} pass'); sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    def _counts():
        c = connect(); b = counts_block(c); write_counts(b); c.close(); print(json.dumps(b, indent=1))
    {'log': log_stage, 'dry': dry_stage, 'read': read_stage, 'counts': _counts, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
