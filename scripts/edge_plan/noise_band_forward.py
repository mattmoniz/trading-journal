#!/usr/bin/env python3
"""Row 501: the FORWARD paper log of row 500's rule (docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md section 8; family noise_band_forward_20261213).
The user 2026-12-13: "If you find positive setups, save them regardless." Row 500's published whole-day trend rule passed on 2016-2025 (NQ); this log runs the SAME
rule through the SAME functions (noise_band_momentum.grid / features / trades; hr-022) on every completed NQ and ES session from 2026-12-14. No order, no setup row,
nothing live reads it. It is NOT row 139's shadow (scripts/msm/noise_band_hold_forward.py: a one-a-day 09:30-11:00 variant with an ATR stop).
Stages:
  log       nightly, after scripts/lab/refresh_prices.sh rebuilt scratch/quant/roll/stitched_1m_<ROOT>: each new completed session's trades -> log.parquet (a session
            is frozen at its first insert), the session list -> sessions.json, then BLIND counts -> public/forward_shadow_counts.json key noiseBandPaper.
  dry       the same pipeline on the stored sessions BEFORE 2026-12-14: entries a session and their sides only (no outcome is printed or stored): a wiring check.
  read      the ONE pre-registered read (60 NQ paper trades, or 2027-03-31 if earlier): a FORWARD look is logged first; a second read is refused.
  counts    rewrite the blind counts.          selftest  synthetic only.
Bars loaded: 2026-10-15 on (band and ADR20 warm-up only); outcomes are computed and stored only from 2026-12-14.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/noise_band_forward.py <stage>"""
import datetime
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import noise_band_momentum as NB  # noqa: E402   row 500's frozen rule
import screen_lib as L  # noqa: E402

ROOTS, FORWARD_FROM, HIST_FROM = ('NQ', 'ES'), '2026-12-14', '2026-10-15'
READ_N, READ_BY, NEG_USD = 60, '2027-03-31', -100.0            # frozen: the read counts NQ trades on one MNQ after the 2.00 USD cost; NEGATIVE under -100 a trade
FAMILY = CLAIM = 'noise_band_forward_20261213'; PREREG = 'docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md'; ROW = 501
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_forward'); LOG, SESS, READ_PATH = os.path.join(OUT, 'log.parquet'), os.path.join(OUT, 'sessions.json'), os.path.join(OUT, 'read.json')
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
CODE = ('scripts/edge_plan/noise_band_forward.py', 'scripts/edge_plan/noise_band_momentum.py')
COUNT_KEYS = {'prereg', 'row', 'since', 'sessions', 'n', 'long', 'short', 'es_sessions', 'es_n', 'target', 'read_by', 'ready_for_read', 'read_done', 'last_session', 'bars_through', 'rule_sha', 'updated'}   # counts only
LOG_COLS = ['root', 'day', 'side', 'entry_min', 'entry', 'exit_min', 'exit', 'why', 'pts', 'rule_sha']


def rule_sha():
    h = hashlib.sha256()
    for p in CODE: h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:16]


def load_window(root, a, b):
    """Stitched minutes of [a, b] as row 500's grid. Refuses anything before 2026-10-01: the explore years and the held-back months are never read here."""
    a, b = pd.Timestamp(a), pd.Timestamp(b); assert a >= pd.Timestamp('2026-10-01'), 'refused: the forward log reads no bar before 2026-10-01'
    d = pd.read_parquet(os.path.join(L.V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    cal = pd.read_parquet(os.path.join(L.V.STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date))
    B = L.frame(d, root); vi = pd.DatetimeIndex(d.index); vi = (vi.tz_localize('UTC') if vi.tz is None else vi.tz_convert('UTC')).as_unit('ns')
    B['volume'] = pd.Series(d.volume.to_numpy(), index=vi.asi8).reindex(B.ns.to_numpy()).to_numpy(); B = B[~B.trade_date.isin(thin)].reset_index(drop=True)
    return NB.grid(B, L.TICK[root]), pd.Timestamp(B.trade_date.max())


def session_trades(g, first_day, last_day=None):
    """Row 500's trades on the tested sessions in [first_day, last_day], and those sessions. A session is tested only when it is full (380+ bars) and has its band."""
    F = NB.features(g); T = NB.trades(g, F); days = g['days'][F['ok']]; m = days >= pd.Timestamp(first_day)
    if last_day is not None: m &= days <= pd.Timestamp(last_day)
    days = days[m]; return T[T.day.isin(days)].reset_index(drop=True), days


def append_frozen(log, sess, root, T, days, sha):
    """Pure: add the sessions of `days` not already in sess[root]; a session already there is never rewritten."""
    have = set(sess.get(root, [])); new = [d for d in days if str(pd.Timestamp(d).date()) not in have]
    Tn = T[T.day.isin(new)].assign(root=root, rule_sha=sha)[LOG_COLS] if len(new) else pd.DataFrame(columns=LOG_COLS)
    sess = dict(sess); sess[root] = sorted(have | {str(pd.Timestamp(d).date()) for d in new})
    return (pd.concat([log, Tn], ignore_index=True) if len(Tn) else log), sess, len(new), len(Tn)


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=LOG_COLS)
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = {}
    return log, sess


def counts_block(log, sess, bars_through=None):
    """Counts only (blind): no points, no dollars, no exit reasons."""
    nq, es = log[log.root == 'NQ'], log[log.root == 'ES']; done = os.path.exists(READ_PATH); due = (len(nq) >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not done
    return dict(prereg=PREREG, row=ROW, since=FORWARD_FROM, sessions=len(sess.get('NQ', [])), n=int(len(nq)), long=int((nq.side > 0).sum()), short=int((nq.side < 0).sum()), es_sessions=len(sess.get('ES', [])), es_n=int(len(es)),
                target=READ_N, read_by=READ_BY, ready_for_read=bool(due), read_done=bool(done), last_session=(sess.get('NQ') or [None])[-1], bars_through=bars_through, rule_sha=rule_sha(),
                updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur['noiseBandPaper'] = block; tmp = f'{path}.nbp.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage():
    os.makedirs(OUT, exist_ok=True); log, sess = read_store(); sha = rule_sha(); through = None
    for root in ROOTS:
        g, last = load_window(root, HIST_FROM, pd.Timestamp(datetime.date.today())); through = str(last.date()) if root == 'NQ' else through
        T, days = session_trades(g, FORWARD_FROM); log, sess, ns, nt = append_frozen(log, sess, root, T, days, sha); print(f'{root}: bars through {last.date()}; new forward sessions {ns}, new paper trades {nt}')
    log.to_parquet(LOG); json.dump(sess, open(SESS, 'w'), indent=1); blk = counts_block(log, sess, through); write_counts(blk)
    print('counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {'prereg', 'rule_sha', 'updated'})}))


def dry_stage(last_n=4):
    """Wiring check on sessions BEFORE the forward window: entries a session and their sides only. Nothing is stored; no price, exit or result is printed."""
    for root in ROOTS:
        g, last = load_window(root, HIST_FROM, pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)); F = NB.features(g); days = g['days'][F['ok']][-last_n:]
        T, _ = session_trades(g, days[0], days[-1]); print(f'{root}: bars through {last.date()}; full sessions in the window {int(F["usable"].sum())}, with a band {int(F["ok"].sum())}')
        for d in days:
            z = T[T.day == d]; print(f"   {pd.Timestamp(d).date()}: entries {len(z)} " + ' '.join(f"{'long' if s > 0 else 'short'}@{m // 60:02d}:{m % 60:02d}" for s, m in zip(z.side, z.entry_min)))


def read_stats(pts, usd_pt=2.0, cost=2.0):
    x = np.asarray(pts, float)[:READ_N] * usd_pt - cost; n = len(x)
    if not n: return dict(n=0, mean_usd=None, verdict='CONTINUE')
    return dict(n=n, mean_usd=float(x.mean()), total_usd=float(x.sum()), win=float((x > 0).mean()), verdict='NEGATIVE' if x.mean() < NEG_USD else 'CONTINUE')


def read_stage():
    if os.path.exists(READ_PATH): sys.exit(f'refused: the one read is already done ({READ_PATH})')
    log, sess = read_store(); blk = counts_block(log, sess)
    if not blk['ready_for_read']: sys.exit(f"refused: {blk['n']} NQ paper trades so far; the read is at {READ_N} or on {READ_BY}")
    lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ 1-min bars, the first {READ_N} paper trades (or all by {READ_BY})', kind='FORWARD', tests=1, script=CODE[0], prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_read',
              label=f'Row {ROW} the one forward read: the noise-band trend rule on paper, dollars a trade on one MNQ after costs; NEGATIVE under {NEG_USD:.0f}', notes={'rule_sha': rule_sha(), 'n_at_read': blk['n']})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    nq = log[log.root == 'NQ'].sort_values(['day', 'entry_min']); res = read_stats(nq.pts.to_numpy(float)); res.update(look=json.loads(r.stdout.strip().splitlines()[-1])['id'], rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), trades_logged=int(len(nq)))
    json.dump(res, open(READ_PATH, 'w'), indent=1); print(json.dumps(res, indent=1)); write_counts(counts_block(log, sess))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('ok   ' if c else 'FAIL ') + nm)
    d1, d2, d3 = pd.Timestamp('2026-12-14'), pd.Timestamp('2026-12-15'), pd.Timestamp('2026-12-16')
    T = pd.DataFrame([(d1, 1, 600, 100.0, 660, 90.0, 'stop', -10.0), (d2, -1, 630, 100.0, 960, 70.0, 'close', 30.0)], columns=LOG_COLS[1:9]); empty = pd.DataFrame(columns=LOG_COLS)
    log, sess, ns, nt = append_frozen(empty, {}, 'NQ', T, [d1, d2, d3], 'abc'); chk('three sessions logged, two trades, the no-trade session still counted', ns == 3 and nt == 2 and len(sess['NQ']) == 3 and len(log) == 2)
    T2 = T.assign(pts=[999.0, 999.0]); log2, sess2, ns2, nt2 = append_frozen(log, sess, 'NQ', T2, [d1, d2, d3], 'zzz'); chk('a session already logged is never rewritten', ns2 == 0 and nt2 == 0 and log2.pts.tolist() == [-10.0, 30.0])
    blk = counts_block(log.assign(root='NQ'), sess); chk('counts carry no outcome field', set(blk) <= COUNT_KEYS and blk['n'] == 2 and blk['long'] == 1 and blk['short'] == 1 and blk['sessions'] == 3)
    try: write_counts({'pts': 1}, path=os.devnull); chk('an outcome field in the counts is refused', False)
    except AssertionError: chk('an outcome field in the counts is refused', True)
    r = read_stats([10.0] * 60); chk('+10 points a trade: +18 dollars, CONTINUE', abs(r['mean_usd'] - 18.0) < 1e-9 and r['verdict'] == 'CONTINUE')
    r = read_stats([-60.0] * 60 + [1000.0] * 20); chk('only the first 60 count; -122 a trade: NEGATIVE', r['n'] == 60 and r['verdict'] == 'NEGATIVE')
    r = read_stats([-49.0] * 60); chk('-100 exactly is not under the bar', r['verdict'] == 'CONTINUE')
    try: load_window('NQ', '2026-06-01', '2026-12-01'); chk('a window before 2026-10-01 is refused', False)
    except AssertionError: chk('a window before 2026-10-01 is refused', True)
    print(f'{sum(ok)} of {len(ok)} pass'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    def _counts():
        log, sess = read_store(); b = counts_block(log, sess); write_counts(b); print(json.dumps(b, indent=1))
    {'log': log_stage, 'dry': dry_stage, 'read': read_stage, 'counts': _counts, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
