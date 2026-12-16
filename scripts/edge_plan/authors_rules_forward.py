#!/usr/bin/env python3
"""Row 504: the FORWARD paper log of the two rules that passed row 503 (docs/AUTHORS_OTHER_RULES_PREREG_20261213.md section 8; family authors_rules_forward_20261213):
ORB5 (the 5-minute opening-range break) and BAND (the ATR-band breakout). The user's standing rule 2026-12-13: "If you find positive setups, save them regardless."
The SAME functions as row 503 (authors_other_rules.orb5 / atr_band; hr-022) on every completed NQ and ES session from 2026-12-14. No order, no setup row, nothing
live reads it. The store and the freeze-at-first-insert logic are row 501's (noise_band_forward.load_window / append_frozen / read_stats).
Stages:
  log            nightly, after the stitched store is refreshed: each new completed session's paper trades -> log.parquet, sessions -> sessions.json, then BLIND
                 counts -> public/forward_shadow_counts.json keys orb5Paper and atrBandPaper.
  dry            the same pipeline on the stored sessions BEFORE 2026-12-14: entries a session and their sides only (no outcome printed or stored).
  read ORB5|BAND the ONE pre-registered read of that rule (60 NQ paper trades, or 2027-03-31 if earlier): a FORWARD look is logged first; a second read is refused.
  counts | selftest
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/authors_rules_forward.py <stage>"""
import datetime
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import authors_other_rules as AO  # noqa: E402   row 503's frozen rules
import noise_band_forward as NF  # noqa: E402    row 501's store logic
import noise_band_momentum as NB  # noqa: E402

ROOTS, RULES, FORWARD_FROM, HIST_FROM = ('NQ', 'ES'), ('ORB5', 'BAND'), NF.FORWARD_FROM, NF.HIST_FROM
READ_N, READ_BY, NEG_USD = NF.READ_N, NF.READ_BY, NF.NEG_USD         # frozen, the same bar as row 501: NQ trades on one MNQ after the 2.00 USD cost; NEGATIVE under -100 a trade
FAMILY = CLAIM = 'authors_rules_forward_20261213'; PREREG = 'docs/AUTHORS_OTHER_RULES_PREREG_20261213.md'; ROW = 504
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'authors_rules_forward'); LOG, SESS = os.path.join(OUT, 'log.parquet'), os.path.join(OUT, 'sessions.json')
CODE = ('scripts/edge_plan/authors_rules_forward.py', 'scripts/edge_plan/authors_other_rules.py', 'scripts/edge_plan/noise_band_momentum.py', 'scripts/edge_plan/noise_band_forward.py')
KEYS = {'ORB5': 'orb5Paper', 'BAND': 'atrBandPaper'}
COUNT_KEYS = {'prereg', 'row', 'since', 'sessions', 'n', 'long', 'short', 'es_sessions', 'es_n', 'target', 'read_by', 'ready_for_read', 'read_done', 'last_session', 'bars_through', 'rule_sha', 'updated'}   # counts only


def rule_sha():
    h = hashlib.sha256()
    for p in CODE: h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:16]


def read_path(rule):
    return os.path.join(OUT, f'read_{rule}.json')


def rule_trades(g, rule, first_day, last_day=None):
    """Row 503's trades of one rule on the tested sessions in [first_day, last_day], and those sessions (full session, 14 full sessions before it)."""
    F = NB.features(g); m = F['ok'] & (g['days'] >= pd.Timestamp(first_day))
    if last_day is not None: m &= g['days'] <= pd.Timestamp(last_day)
    idx = np.flatnonzero(m); T = AO.orb5(g, idx) if rule == 'ORB5' else AO.atr_band(g, F, idx); return T, g['days'][idx]


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=NF.LOG_COLS)
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = {}
    return log, sess


def counts_block(log, sess, rule, bars_through=None):
    """Counts only (blind): no points, no dollars, no exit reasons."""
    nq, es = log[log.root == f'NQ:{rule}'], log[log.root == f'ES:{rule}']; done = os.path.exists(read_path(rule)); due = (len(nq) >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not done
    return dict(prereg=PREREG, row=ROW, since=FORWARD_FROM, sessions=len(sess.get(f'NQ:{rule}', [])), n=int(len(nq)), long=int((nq.side > 0).sum()), short=int((nq.side < 0).sum()), es_sessions=len(sess.get(f'ES:{rule}', [])), es_n=int(len(es)),
                target=READ_N, read_by=READ_BY, ready_for_read=bool(due), read_done=bool(done), last_session=(sess.get(f'NQ:{rule}') or [None])[-1], bars_through=bars_through, rule_sha=rule_sha(),
                updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(blocks, path=NF.COUNTS_PATH):
    """Merge ONLY our two keys into the CURRENT file (cv-130), atomically."""
    assert set(blocks) <= set(KEYS.values()) and all(set(b) <= COUNT_KEYS for b in blocks.values()), 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur.update(blocks); tmp = f'{path}.arp.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage():
    os.makedirs(OUT, exist_ok=True); log, sess = read_store(); sha = rule_sha(); through = None
    for root in ROOTS:
        g, last = NF.load_window(root, HIST_FROM, pd.Timestamp(datetime.date.today())); through = str(last.date()) if root == 'NQ' else through
        for rule in RULES:
            T, days = rule_trades(g, rule, FORWARD_FROM); log, sess, ns, nt = NF.append_frozen(log, sess, f'{root}:{rule}', T, days, sha); print(f'{root} {rule}: bars through {last.date()}; new forward sessions {ns}, new paper trades {nt}')
    log.to_parquet(LOG); json.dump(sess, open(SESS, 'w'), indent=1); blocks = {KEYS[r]: counts_block(log, sess, r, through) for r in RULES}; write_counts(blocks)
    for r in RULES: print(f'{KEYS[r]}: ' + json.dumps({k: blocks[KEYS[r]][k] for k in sorted(COUNT_KEYS - {'prereg', 'rule_sha', 'updated'})}))


def dry_stage(last_n=4):
    """Wiring check on sessions BEFORE the forward window: entries a session and their sides only. Nothing is stored; no price, exit or result is printed."""
    for root in ROOTS:
        g, last = NF.load_window(root, HIST_FROM, pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)); F = NB.features(g); days = g['days'][F['ok']][-last_n:]
        for rule in RULES:
            T, _ = rule_trades(g, rule, days[0], days[-1]); print(f'{root} {rule}: bars through {last.date()}')
            for d in days:
                z = T[T.day == d]; print(f"   {pd.Timestamp(d).date()}: entries {len(z)} " + ' '.join(f"{'long' if s > 0 else 'short'}@{m // 60:02d}:{m % 60:02d}" for s, m in zip(z.side, z.entry_min)))


def read_stage(rule):
    assert rule in RULES, 'read ORB5 | BAND'
    if os.path.exists(read_path(rule)): sys.exit(f'refused: the one read of {rule} is already done ({read_path(rule)})')
    log, sess = read_store(); blk = counts_block(log, sess, rule)
    if not blk['ready_for_read']: sys.exit(f"refused: {blk['n']} NQ paper trades of {rule} so far; the read is at {READ_N} or on {READ_BY}")
    lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ 1-min bars, {rule}: the first {READ_N} paper trades (or all by {READ_BY})', kind='FORWARD', tests=1, script=CODE[0], prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_read_{rule}',
              label=f'Row {ROW} the one forward read of {rule}: dollars a trade on one MNQ after costs; NEGATIVE under {NEG_USD:.0f}', notes={'rule_sha': rule_sha(), 'n_at_read': blk['n']})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    nq = log[log.root == f'NQ:{rule}'].sort_values(['day', 'entry_min']); res = NF.read_stats(nq.pts.to_numpy(float)); res.update(rule=rule, look=json.loads(r.stdout.strip().splitlines()[-1])['id'], rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), trades_logged=int(len(nq)))
    json.dump(res, open(read_path(rule), 'w'), indent=1); print(json.dumps(res, indent=1)); write_counts({KEYS[r_]: counts_block(log, sess, r_) for r_ in RULES})


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('ok   ' if c else 'FAIL ') + nm)
    d1, d2 = pd.Timestamp('2026-12-14'), pd.Timestamp('2026-12-15'); empty = pd.DataFrame(columns=NF.LOG_COLS)
    T = pd.DataFrame([(d1, 1, 575, 100.0, 600, 90.0, 'stop', -10.0, 10.0), (d2, -1, 575, 100.0, 960, 70.0, 'close', 30.0, 5.0)], columns=AO.COLS)
    log, sess, ns, nt = NF.append_frozen(empty, {}, 'NQ:ORB5', T, [d1, d2], 'abc'); log, sess, ns2, nt2 = NF.append_frozen(log, sess, 'NQ:BAND', T.iloc[:1], [d1, d2], 'abc')
    chk('each rule keeps its own sessions and trades', ns == 2 and nt == 2 and ns2 == 2 and nt2 == 1 and len(sess['NQ:ORB5']) == 2 and int((log.root == 'NQ:BAND').sum()) == 1)
    log3, sess3, ns3, nt3 = NF.append_frozen(log, sess, 'NQ:ORB5', T.assign(pts=[999.0, 999.0]), [d1, d2], 'zzz'); chk('a session already logged is never rewritten', ns3 == 0 and nt3 == 0 and sorted(log3[log3.root == 'NQ:ORB5'].pts) == [-10.0, 30.0])
    b = counts_block(log, sess, 'ORB5'); chk('counts carry no outcome field and are per rule', set(b) <= COUNT_KEYS and b['n'] == 2 and b['long'] == 1 and b['short'] == 1 and counts_block(log, sess, 'BAND')['n'] == 1)
    try: write_counts({'orb5Paper': {'pts': 1}}, path=os.devnull); chk('an outcome field in the counts is refused', False)
    except AssertionError: chk('an outcome field in the counts is refused', True)
    try: write_counts({'noiseBandPaper': {'n': 1}}, path=os.devnull); chk('another stream\'s key is refused', False)
    except AssertionError: chk('another stream\'s key is refused', True)
    chk('the log columns are row 501\'s (no risk column stored)', list(log.columns) == NF.LOG_COLS)
    print(f'{sum(ok)} of {len(ok)} pass'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    def _counts():
        log, sess = read_store(); b = {KEYS[r]: counts_block(log, sess, r) for r in RULES}; write_counts(b); print(json.dumps(b, indent=1))
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    {'log': log_stage, 'dry': dry_stage, 'read': lambda: read_stage(sys.argv[2] if len(sys.argv) > 2 else ''), 'counts': _counts, 'selftest': selftest}.get(st, lambda: sys.exit(__doc__))()
