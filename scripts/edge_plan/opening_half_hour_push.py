"""The 10:00 push health count of the 09:59 opening rule (register row 309; docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md part C; user
2026-12-05: "Yes on both"). On each forward EVENT day of the paper log (open_half_hour_forward, NQ and ES): did the first second after
10:00:00 go the opening's way? From the raw trades with look 863's own function (opening_half_hour_why.tick_day; hr-022). History: about
71 in 100 (look 891). A fast check that the mechanism is alive: about 40 event days tell 0.7 from a coin flip; profit takes years.
Only decision columns of the paper log are read (date, side, ADR20, entry time): never its outcome columns. No order, nothing live reads it.
Stages:
  log       nightly (scripts/run_daily_calibration.sh, after the paper log): new event days with a trade file -> open_half_hour_push
            (frozen at first insert), counts -> public/forward_shadow_counts.json key openHalfHourPush. A day without a trade file is retried.
  read N    ONE reading at N NQ event days (40, then every 40): INTACT / GONE / IN BETWEEN by the autopsy's rule; a FORWARD look is logged first.
  parity    2024 NQ event days: this code against look 863's saved grids (equality). selftest: synthetic only.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_push.py <stage>"""
import argparse
import datetime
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
import opening_half_hour_why as W  # noqa: E402

PREREG, CLAIM, FAMILY = 'docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md', 'opening_half_hour_push_20261205', 'opening_half_hour_20261204'
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour_push')
AUTOPSY = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour_sealed', 'autopsy', 'autopsy.json')
ROOTS, PRIMARY, READ_EVERY, NS = ('NQ', 'ES'), 'NQ', 40, 10**9
COUNT_KEYS = {'prereg', 'row', 'since', 'days', 'with', 'against', 'flat', 'history_share', 'target', 'ready_for_read', 'reads_done', 'last_session', 'waiting_for_trades', 'es_days', 'es_with', 'es_against', 'updated'}


def first_second(root, date, t0_ns, contract, adr, side):
    """(signed move of the first second after t0 as % of ADR20, direction +1 with / -1 against / 0 flat, burst) or None without a usable trade file."""
    r = W.tick_day((root, date, int(t0_ns), contract, float(adr)))
    if r is None:
        return None
    mv = side * (r['before'][W.sec(1)] - r['before'][W.sec(0)]) / adr * 100.0; c = r['cnt'].astype(float)
    return float(mv), int(np.sign(mv)), float(c[W.sec(0)] / max(np.median(c[W.sec(-120):W.sec(0)]), 1.0))


def wilson(k, n, z=1.645):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return float(c - h), float(c + h)


def reading(up, dn, p_hist):
    """The autopsy's rule (fixed 2026-12-05): INTACT = the 90% interval contains the history's share and excludes one half; GONE = it
    contains one half and excludes the history's; else IN BETWEEN."""
    lo, hi = wilson(up, up + dn)
    return ('INTACT' if (lo <= p_hist <= hi and lo > 0.5) else 'GONE' if (lo <= 0.5 <= hi and not (lo <= p_hist <= hi)) else 'IN BETWEEN'), [lo, hi]


def history_share():
    try:
        return float(json.load(open(AUTOPSY))['NQ']['history']['share'])        # look 891 (hr-019: read, never typed)
    except (OSError, ValueError, KeyError):
        return None


def connect():
    from ml_meta_labeling.db import get_connection
    return get_connection()


def reads_done():
    return sorted(int(f[5:-5]) for f in (os.listdir(OUT) if os.path.isdir(OUT) else []) if f.startswith('read_') and f.endswith('.json'))


def counts_block(conn, waiting):
    with conn.cursor() as cur:
        cur.execute("""SELECT root, count(*)::int, count(*) FILTER (WHERE direction = 1)::int, count(*) FILTER (WHERE direction = -1)::int, count(*) FILTER (WHERE direction = 0)::int, max(trade_date)::text
                       FROM open_half_hour_push GROUP BY root""")
        c = {r[0]: r[1:] for r in cur.fetchall()}
        cur.execute("SELECT min(trade_date)::text FROM open_half_hour_forward WHERE forward")
        since = cur.fetchone()[0]
    z = (0, 0, 0, 0, None); p, e = c.get(PRIMARY, z), c.get('ES', z); done = reads_done(); tgt = READ_EVERY * (len(done) + 1)
    return {'prereg': PREREG, 'row': 309, 'since': since, 'days': p[0], 'with': p[1], 'against': p[2], 'flat': p[3], 'history_share': history_share(), 'target': tgt, 'ready_for_read': bool(p[0] >= tgt),
            'reads_done': done, 'last_session': p[4], 'waiting_for_trades': int(waiting), 'es_days': e[0], 'es_with': e[1], 'es_against': e[2], 'updated': datetime.datetime.now().astimezone().isoformat(timespec='seconds')}


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: an unexpected field in the counts'
    try:
        cur = json.load(open(path))
    except (OSError, ValueError):
        cur = {}
    cur['openHalfHourPush'] = block; tmp = f'{path}.ohp.{os.getpid()}.tmp'
    json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage():
    conn = connect(); waiting = 0; new = 0
    with conn.cursor() as cur:                                                   # decision columns only: never ride / gross_pts / e_*
        cur.execute("""SELECT f.root, f.trade_date::text, f.contract, (extract(epoch FROM f.entry_at) * 1e9)::bigint, f.side, f.adr20 FROM open_half_hour_forward f
                       LEFT JOIN open_half_hour_push p ON p.root = f.root AND p.trade_date = f.trade_date
                       WHERE f.forward AND f.is_event AND f.root = ANY(%s) AND p.root IS NULL ORDER BY f.trade_date, f.root""", (list(ROOTS),))
        todo = cur.fetchall()
    for root, d, con, entry_ns, side, adr in todo:
        r = first_second(root, d, int(entry_ns) + 60 * NS, con, adr, int(side))  # entry_at = 09:59:00 -> 10:00:00
        if r is None:
            waiting += 1; continue
        with conn.cursor() as cur:
            cur.execute("INSERT INTO open_half_hour_push (root, trade_date, side, adr20, move_pct_adr, direction, burst) VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (root, trade_date) DO NOTHING", (root, d, int(side), float(adr), r[0], r[1], r[2]))
        conn.commit(); new += 1
    blk = counts_block(conn, waiting); write_counts(blk); conn.close()
    print(f'new event days logged {new}, waiting for a trade file {waiting} | counts: ' + json.dumps({k: blk[k] for k in ('days', 'with', 'against', 'flat', 'target', 'ready_for_read', 'es_days', 'es_with', 'es_against')}))


def log_look(kind, window, label, ref, notes):
    lk = dict(family=FAMILY, dataWindow=window, kind=kind, tests=0, label=label, script='scripts/edge_plan/opening_half_hour_push.py', prereg=PREREG, claimSlug=CLAIM, ref=ref, notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def read_stage(n):
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, f'read_{n}.json'); tgt = READ_EVERY * (len(reads_done()) + 1); ph = history_share()
    if os.path.exists(rp) or n != tgt or ph is None:
        sys.exit(f'refused: the next reading is at {tgt} NQ event days, once (history share available: {ph is not None})')
    conn = connect()
    with conn.cursor() as cur:
        cur.execute("SELECT direction FROM open_half_hour_push WHERE root = %s ORDER BY trade_date LIMIT %s", (PRIMARY, n)); x = [r[0] for r in cur.fetchall()]
    if len(x) < n:
        sys.exit(f'refused: {len(x)} NQ event days logged, the reading needs {n}')
    look = log_look('FORWARD', f'the first {n} NQ forward event days of the paper log (raw trades, first second after 10:00:00)', f'Row 309 reading at {n} event days: is the 10:00 push intact', f'opening_half_hour_push_read{n}', {'n': n})
    up, dn = sum(v == 1 for v in x), sum(v == -1 for v in x); verdict, ci = reading(up, dn, ph)
    json.dump(dict(n=n, with_=up, against=dn, flat=n - up - dn, share=up / max(up + dn, 1), ci90=ci, history_share=ph, verdict=verdict, look=look), open(rp, 'w'), indent=1)
    print(f'look {look}: {n} event days, with {up} / against {dn}; share {up / max(up + dn, 1):.3f} [90% {ci[0]:.3f}, {ci[1]:.3f}] against the history {ph:.3f} -> {verdict}'); write_counts(counts_block(conn, 0)); conn.close()


def parity():
    """2024 NQ event days: first_second() on the trade files against look 863's saved grids. Explore history already read; a look is logged."""
    import opening_half_hour_vault as V
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_parity.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look('EXPLORE', '2024-01-01..2024-12-31 NQ raw trades around 10:00:00 (explore history already read by look 863)', 'Row 309 parity: the nightly push count code against the saved grids of look 863', 'opening_half_hour_push_parity1', {'equality_check': True})) + '\n')
    B = V.frame('NQ', 'calib'); E = V.table(B, 599, 'er'); E = E[E.fifth & (E.trade_date.dt.year == 2024)]; del B
    Z = np.load(os.path.join(W.OUT, 'why_ticks_NQ.npz'), allow_pickle=False); idx = {d: i for i, d in enumerate(Z['date'])}; same = n = 0
    for d, ns, con, adr, s in zip(E.trade_date.dt.strftime('%Y-%m-%d'), E.ns, E.contract, E.adr, E.s):
        r = first_second('NQ', d, int(ns) + 120 * NS, con, adr, int(s))          # ns = the 09:58 bar -> 10:00:00
        if r is None or d not in idx:
            continue
        b = Z['before'][idx[d]]; ref = s * (b[W.sec(1)] - b[W.sec(0)]) / adr * 100.0; n += 1; same += int(abs(ref - r[0]) < 1e-9)
    print(f'parity: {n} event days of 2024, equal to the saved grids on {same}'); sys.exit(0 if n > 80 and same == n else 1)


def selftest():
    import tempfile
    ok = []; tmp = tempfile.mkdtemp(); os.makedirs(os.path.join(tmp, 'NQ')); old = W.TICKS; W.TICKS = tmp
    try:
        t0 = int(pd.Timestamp('2030-01-07 10:00:00', tz='America/New_York').value); us = t0 // 1000
        ts = np.arange(us - 25 * 60 * 10**6, us + 40 * 60 * 10**6, 250_000); px = np.full(len(ts), 100.0); px[ts >= us + 200_000] = 101.0           # a 1-point jump 0.2 s after 10:00:00
        pd.DataFrame({'ts_us': ts, 'price': px, 'size': 1.0}).to_parquet(os.path.join(tmp, 'NQ', '2030-01-07.parquet')); json.dump({'code': 'NQH30'}, open(os.path.join(tmp, 'NQ', '2030-01-07.meta.json'), 'w'))
        a, b = first_second('NQ', '2030-01-07', t0, 'NQH30', 50.0, 1), first_second('NQ', '2030-01-07', t0, 'NQH30', 50.0, -1)
        ok.append(('S1 a jump up in the first second is WITH a long opening (+2% of a 50-point ADR20) and AGAINST a short one', bool(a and b and abs(a[0] - 2.0) < 1e-9 and a[1] == 1 and b[1] == -1)))
        ok.append(('S2 no trade file, or the wrong contract: no row (retried the next night)', first_second('NQ', '2030-01-08', t0, 'NQH30', 50.0, 1) is None and first_second('NQ', '2030-01-07', t0, 'NQM30', 50.0, 1) is None))
    finally:
        W.TICKS = old
    ok.append(('S3 the reading rule: 28 / 12 against a history of 0.71 = INTACT; 20 / 20 = GONE; 24 / 16 = IN BETWEEN', reading(28, 12, 0.71)[0] == 'INTACT' and reading(20, 20, 0.71)[0] == 'GONE' and reading(24, 16, 0.71)[0] == 'IN BETWEEN'))
    try:
        write_counts({'days': 1, 'ride': 1}, os.path.join(tmp, 'c.json')); ok.append(('S4 counts writer refuses an unexpected field', False))
    except AssertionError:
        json.dump({'other': 1}, open(os.path.join(tmp, 'c.json'), 'w')); write_counts({'days': 1}, os.path.join(tmp, 'c.json')); c = json.load(open(os.path.join(tmp, 'c.json')))
        ok.append(('S4 counts writer refuses an unexpected field and keeps the other keys', c == {'other': 1, 'openHalfHourPush': {'days': 1}}))
    for name, g in ok:
        print(('PASS  ' if g else 'FAIL  ') + name)
    sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'parity', 'log', 'read']); ap.add_argument('n', nargs='?', type=int); a = ap.parse_args()
    {'selftest': selftest, 'parity': parity, 'log': log_stage, 'read': lambda: read_stage(a.n)}[a.stage]()
