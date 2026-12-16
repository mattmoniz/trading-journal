#!/usr/bin/env python3
"""Row 520: the FORWARD paper log of the overnight-gap reversal that passed row 519 (docs/AUTHORS_GAP_REVERSAL_PREREG_20261214.md section 7; family authors_gap_forward_20261214).
Books: T1 (NQ, |gap| > 2%), T2 (ES, |gap| > 2%), T3 (NQ, |gap| / ADR20 above its trailing 250-session 95th percentile); each also with the 09:35 entry beside it (suffix _0935).
The SAME functions as row 519 (authors_gap_reversal.build / pct_cut; hr-022) on every completed session from 2026-12-14. No order, no setup row, nothing live reads it.
Store and freeze-at-first-insert are row 501's (noise_band_forward.append_frozen). The user's standing rule 2026-12-13: "If you find positive setups, save them regardless."
NOTE: the forward loader reads no bar before 2026-10-01 (held-back months stay sealed); prereg 7a: until 120 usable sessions exist from then, the T3 cut is the FROZEN 1.1429, afterwards row 519's trailing rule.
Stages:
  log      nightly after the stitched store refresh: each new completed session's paper trades -> log.parquet, sessions -> sessions.json, BLIND counts -> public/forward_shadow_counts.json key gapReversalPaper.
  dry      the same pipeline on stored sessions BEFORE 2026-12-14: entries and sides only (no outcome printed or stored).
  read T3  the ONE pre-registered read (30 T3 trades, or 2027-12-31): a FORWARD look is logged first; a second read is refused.
  counts | selftest
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/authors_gap_forward.py <stage>"""
import datetime
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import authors_gap_reversal as AG  # noqa: E402   row 519's frozen rule
import noise_band_forward as NF  # noqa: E402    row 501's store logic
import noise_band_momentum as NB  # noqa: E402

FORWARD_FROM, HIST_FROM = NF.FORWARD_FROM, '2026-10-01'
READ_N, READ_BY, NEG_USD = 30, '2027-12-31', -30.0   # prereg section 7: the read counts T3 (NQ) trades on one MNQ after the 2.00 USD cost; NEGATIVE under -30 a trade
FROZEN_CUT = 1.1429   # prereg 7a: T3 cut (|gap points| / ADR20) used until 120 usable sessions from 2026-10-01 on exist
FAMILY = CLAIM = 'authors_gap_forward_20261214'; PREREG = 'docs/AUTHORS_GAP_REVERSAL_PREREG_20261214.md'; ROW = 520
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'authors_gap_forward'); LOG, SESS, READ_PATH = os.path.join(OUT, 'log.parquet'), os.path.join(OUT, 'sessions.json'), os.path.join(OUT, 'read_T3.json')
CODE = ('scripts/edge_plan/authors_gap_forward.py', 'scripts/edge_plan/authors_gap_reversal.py', 'scripts/edge_plan/noise_band_momentum.py', 'scripts/edge_plan/noise_band_forward.py')
KEY = 'gapReversalPaper'
BOOKS = (('NQ', 'T1'), ('ES', 'T2'), ('NQ', 'T3'))
COUNT_KEYS = {'prereg', 'row', 'since', 'sessions', 'n_t1', 'n_t2', 'n_t3', 'long_t1', 'short_t1', 'long_t2', 'short_t2', 'long_t3', 'short_t3', 'target', 'read_by', 'ready_for_read', 'read_done', 'last_session', 'bars_through', 'rule_sha', 'updated'}   # counts only
EXIT_MIN = 599   # the bar that starts 09:59; its close is the 10:00 price


def rule_sha():
    h = hashlib.sha256()
    for p in CODE: h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:16]


def warm_cut(g, ok, A):
    """Prereg 7a: row 519's trailing cut (AG.pct_cut, previous up to 250 sessions of `ok`) once it exists (120 prior sessions), the FROZEN cut before that."""
    z, cut = AG.pct_cut(g, ok, A); return z, np.where(np.isfinite(cut), cut, FROZEN_CUT)


def book_trades(g, book, first_day, last_day=None):
    """Row 519's trades of one book (T1/T2 threshold, T3 percentile) at 09:30 and at 09:35 on the ok sessions in [first_day, last_day]; the T3 cut sees ALL earlier ok sessions."""
    F = NB.features(g); A = NB.adr20(g, F); ok = np.flatnonzero(F['ok']); days = g['days']; m = F['ok'] & (days >= pd.Timestamp(first_day))
    if last_day is not None: m &= days <= pd.Timestamp(last_day)
    idx = np.flatnonzero(m); pct = warm_cut(g, ok, A) if book == 'T3' else None; out = {}
    for tag, e, em in (('', AG.E0, 570), ('_0935', AG.E5, 575)):
        T, _ = AG.build(g, idx, pct=pct, entry=e); T = T.assign(entry_min=em, exit_min=EXIT_MIN, why='clock'); out[book + tag] = T
    return out, days[idx]


def read_path():
    return READ_PATH


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=NF.LOG_COLS)
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = {}
    return log, sess


def counts_block(log, sess, bars_through=None):
    """Counts only (blind): no points, no dollars, no exit reasons."""
    f = {b: log[log.root == f'{r}:{b}'] for r, b in BOOKS}; done = os.path.exists(READ_PATH); due = (len(f['T3']) >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not done; ses = sess.get('NQ:T1', [])
    c = dict(prereg=PREREG, row=ROW, since=FORWARD_FROM, sessions=len(ses), target=READ_N, read_by=READ_BY, ready_for_read=bool(due), read_done=bool(done), last_session=(ses or [None])[-1], bars_through=bars_through, rule_sha=rule_sha(),
             updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
    for b, z in f.items(): c.update({f'n_{b.lower()}': int(len(z)), f'long_{b.lower()}': int((z.side > 0).sum()), f'short_{b.lower()}': int((z.side < 0).sum())})
    return c


def write_counts(block, path=NF.COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) == {KEY} and set(block[KEY]) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur.update(block); tmp = f'{path}.agf.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage():
    os.makedirs(OUT, exist_ok=True); log, sess = read_store(); sha = rule_sha(); through = None; new_sessions = 0
    for root in ('NQ', 'ES'):
        g, last = NF.load_window(root, HIST_FROM, pd.Timestamp(datetime.date.today())); through = str(last.date()) if root == 'NQ' else through
        for r, b in BOOKS:
            if r != root: continue
            tr, days = book_trades(g, b, FORWARD_FROM)
            for k, T in tr.items(): log, sess, ns, nt = NF.append_frozen(log, sess, f'{root}:{k}', T, days, sha); new_sessions += ns; print(f'{root} {k}: bars through {last.date()}; new forward sessions {ns}, new paper trades {nt}')
    if new_sessions == 0: print('stale-data guard: the stitched store has no new completed session; nothing logged')
    log.to_parquet(LOG); json.dump(sess, open(SESS, 'w'), indent=1); blk = {KEY: counts_block(log, sess, through)}; write_counts(blk); print(f'{KEY}: ' + json.dumps({k: v for k, v in blk[KEY].items() if k not in ('prereg', 'rule_sha', 'updated')}))


def dry_stage(last_n=4):
    """Wiring check on sessions BEFORE the forward window: entries and sides only. Nothing is stored; no price, exit or result is printed."""
    for root in ('NQ', 'ES'):
        g, last = NF.load_window(root, HIST_FROM, pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)); F = NB.features(g); days = g['days'][F['ok']][-last_n:]
        for r, b in BOOKS:
            if r != root: continue
            tr, _ = book_trades(g, b, days[0], days[-1]); print(f'{root} {b}: bars through {last.date()}; sessions checked {len(days)}')
            for k, T in tr.items():
                print(f'   {k}: entries {len(T)} ' + ' '.join(f"{pd.Timestamp(d).date()} {'long' if s > 0 else 'short'}@{m // 60:02d}:{m % 60:02d}" for d, s, m in zip(T.day, T.side, T.entry_min)))


def read_stage(book=''):
    assert book == 'T3', 'read T3'
    if os.path.exists(READ_PATH): sys.exit(f'refused: the one read of T3 is already done ({READ_PATH})')
    log, sess = read_store(); blk = counts_block(log, sess)
    if not blk['ready_for_read']: sys.exit(f"refused: {blk['n_t3']} NQ T3 paper trades so far; the read is at {READ_N} or on {READ_BY}")
    lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ 1-min bars, T3: the first {READ_N} paper trades (or all by {READ_BY})', kind='FORWARD', tests=1, script=CODE[0], prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_read_T3',
              label=f'Row {ROW} the one forward read of the gap reversal T3: dollars a trade on one MNQ after costs; NEGATIVE under {NEG_USD:.0f}', notes={'rule_sha': rule_sha(), 'n_at_read': blk['n_t3']})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    nq = log[log.root == 'NQ:T3'].sort_values(['day', 'entry_min']).head(READ_N); res = NF.read_stats(nq.pts.to_numpy(float)); res['verdict'] = 'CONTINUE' if not res.get('n') else ('NEGATIVE' if res['mean_usd'] < NEG_USD else 'CONTINUE'); res.update(book='T3', look=json.loads(r.stdout.strip().splitlines()[-1])['id'], rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), trades_logged=int(len(nq)))
    json.dump(res, open(READ_PATH, 'w'), indent=1); print(json.dumps(res, indent=1)); write_counts({KEY: counts_block(log, sess)})


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('ok   ' if c else 'FAIL ') + nm)
    d1, d2 = pd.Timestamp('2026-12-14'), pd.Timestamp('2026-12-15'); empty = pd.DataFrame(columns=NF.LOG_COLS)
    T = pd.DataFrame([(d1, 1, 570, 100.0, 599, 90.0, 'clock', -10.0), (d2, -1, 570, 100.0, 599, 70.0, 'clock', 30.0)], columns=['day', 'side', 'entry_min', 'entry', 'exit_min', 'exit', 'why', 'pts'])
    log, sess, ns, nt = NF.append_frozen(empty, {}, 'NQ:T1', T, [d1, d2], 'abc'); log, sess, ns2, nt2 = NF.append_frozen(log, sess, 'NQ:T3', T.iloc[:1], [d1, d2], 'abc')
    chk('each book keeps its own sessions and trades', ns == 2 and nt == 2 and ns2 == 2 and nt2 == 1 and len(sess['NQ:T1']) == 2 and int((log.root == 'NQ:T3').sum()) == 1)
    log3, sess3, ns3, nt3 = NF.append_frozen(log, sess, 'NQ:T1', T.assign(pts=[999.0, 999.0]), [d1, d2], 'zzz'); chk('a session already logged is never rewritten', ns3 == 0 and nt3 == 0 and sorted(log3[log3.root == 'NQ:T1'].pts) == [-10.0, 30.0])
    b = counts_block(log, sess); chk('counts carry no outcome field and are per book', set(b) <= COUNT_KEYS and b['n_t1'] == 2 and b['long_t1'] == 1 and b['short_t1'] == 1 and b['n_t3'] == 1 and b['n_t2'] == 0)
    try: write_counts({KEY: {'pts': 1}}, path=os.devnull); chk('an outcome field in the counts is refused', False)
    except AssertionError: chk('an outcome field in the counts is refused', True)
    try: write_counts({'orb5Paper': {'n': 1}}, path=os.devnull); chk("another stream's key is refused", False)
    except AssertionError: chk("another stream's key is refused", True)
    g, d = AG.synth(0.03, n_prior=20); g['days'] = pd.DatetimeIndex(g['days']); tr = AG.build(g, [d])[0]; tr5 = AG.build(g, [d], entry=AG.E5)[0]
    chk('the 09:35 version is the same trade with the 09:35 entry (row 519 build)', len(tr) == 1 and len(tr5) == 1 and tr.side[0] == tr5.side[0] and tr5.entry[0] == g['open'][d][5] and tr.entry[0] == g['open'][d][0])
    gq, dq = AG.synth(0.03, n_prior=200); gq['days'] = pd.DatetimeIndex(gq['days']); adq = np.full(dq + 1, 100.0); ix = np.arange(dq + 1)
    zq, cq = warm_cut(gq, ix, adq); zr, cr = AG.pct_cut(gq, ix, adq)
    chk('warm-up phase: before 120 prior sessions the cut is the frozen 1.1429', np.all(cq[:AG.PCT_MIN] == FROZEN_CUT) and np.isnan(cr[:AG.PCT_MIN]).all())
    chk("after 120 prior sessions the cut is row 519's trailing rule (the switch is the first finite trailing cut)", (k := int(np.flatnonzero(np.isfinite(cr))[0])) >= AG.PCT_MIN and np.all(cq[:k] == FROZEN_CUT) and cq[k] == cr[k] != FROZEN_CUT and cq[dq] == cr[dq] != FROZEN_CUT)
    Tw = AG.build(gq, [dq], pct=(zq, cq))[0]; chk('a 3.0 range-sized gap trades against itself after the switch; a 1.0 one does not in warm-up', len(Tw) == 1 and not (1.0 > FROZEN_CUT))
    chk('NEGATIVE bar is -30 a trade', NEG_USD == -30.0 and FROZEN_CUT == 1.1429)
    chk("the log columns are row 501's (no risk column stored)", list(log.columns) == NF.LOG_COLS)
    chk('forward read bar is 30 T3 trades by 2027-12-31', READ_N == 30 and READ_BY == '2027-12-31' and KEY == 'gapReversalPaper')
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    def _counts():
        log, sess = read_store(); b = {KEY: counts_block(log, sess)}; write_counts(b); print(json.dumps(b, indent=1))
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    {'log': log_stage, 'dry': dry_stage, 'read': lambda: read_stage(sys.argv[2] if len(sys.argv) > 2 else ''), 'counts': _counts, 'selftest': selftest}.get(st, lambda: sys.exit(__doc__))()
