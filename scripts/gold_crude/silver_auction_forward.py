#!/usr/bin/env python3
"""FORWARD paper log (register row 557): SHORT one micro silver (SIL) at 11:55 London, buy back at 12:00 London (the five minutes before the 12:00 silver auction), every London business day from 2026-12-15.
No order, no setup row, nothing live reads it. Study: scripts/gold_crude/silver_auction_last5.py (look 1486); this log imports its functions (table, xof, SIL, CLOCK; hr-022), never re-implements them.
Counted value x = (price 11:55 - price 12:00) / ADR20 (positive = silver slipped). Logged beside, DESCRIBED only, never counted: x_post = the post-hoc 11:55 -> 12:05 window (the study's profile showed the fall running on to 12:05).
A day is frozen at its first insert and never rewritten. A day counts once its bars reach 12:15 London (every study offset has a price). Counts are BLIND (days logged only: no mean, no sign).
THE ONE READ (fixed here, before any forward day): at 250 logged days or on 2027-12-17, whichever comes first, FORWARD look first, a second read is refused. Bar: mean x > 0 and one-sided stationary-bootstrap p <= 0.10
(the study's sd of x is 0.0393 ADR20: at 250 days the standard error is 0.0025; if the study's 0.0074 held, the read passes about 90 times in 100). Under the bar = NEGATIVE, autopsy in the register.
Forward bar store: SI contracts from SIU26 on, ingested from Sierra's .scid files by this script's own build (the log stage rebuilds it nightly, under a lock), stitched with roll.py (skip_thin_prior, as the study).
Stages:
  log       rebuild the forward SI bar store, freeze each complete day from FORWARD_FROM, write BLIND counts under public/forward_shadow_counts.json silverAuctionPaper
  counts    print the blind counts      read   the ONE read      selftest   made-up bars only
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/silver_auction_forward.py <stage>"""
import datetime
import fcntl
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'edge_plan'), os.path.join(ROOT, 'scripts', 'stat_model')): sys.path.insert(0, p)
import silver_auction_last5 as S  # noqa: E402   the study's functions, unchanged
import gold_clock_times as G  # noqa: E402
import validate as QV  # noqa: E402
import ingest_scid as ISCID  # noqa: E402
import roll as ROLL  # noqa: E402

FAMILY = CLAIM = 'silver_auction_last5_forward_20261214'; PREREG = 'docs/SILVER_AUCTION_LAST5_PREREG_20261214.md'; SCRIPT = 'scripts/gold_crude/silver_auction_forward.py'
FORWARD_FROM, READ_AT, READ_BY, KEY = pd.Timestamp('2026-12-15'), 250, '2027-12-17', 'silverAuctionPaper'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'silver_auction_forward'); BARS = os.path.join(OUT, 'bars_1m')
LOG, SESS, LOOK, RESULT, LOCK = (os.path.join(OUT, f) for f in ('log.parquet', 'sessions.json', 'look.txt', 'result.json', '.build.lock'))
STORE, COUNTS_PATH = os.path.join(OUT, 'stitched_1m_SI.parquet'), os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
SIERRA = os.environ.get('GOLD_SCID_DIR', '/mnt/c/SierraChart-DTC/Data'); FIRST_CONTRACT, STORE_FROM, SIROOT = (2026, 9), pd.Timestamp('2026-09-01'), 'SI'
COUNT_KEYS = {'n', 'target', 'read_by', 'bars_through', 'first', 'read_done', 'updated'}   # counts only
COLS = ['date', 'contract', 'adr20', 'p_m5', 'p_0', 'p_p5', 'last5_pts', 'x', 'x_post', 'gross_usd', 'net_house', 'rule_sha']
HI = '2100-01-01'


def die(msg):
    sys.exit('silver_auction_forward: ' + msg)


def rule_sha():
    h = hashlib.sha256()
    for p in (SCRIPT, 'scripts/gold_crude/silver_auction_last5.py', 'scripts/edge_plan/clock_step.py', 'scripts/gold_crude/gold_clock_times.py'): h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:12]


def contract_files():
    out = []
    for p in glob.glob(f'{SIERRA}/{SIROOT}*.scid'):
        m = re.fullmatch(rf'{SIROOT}([FGHJKMNQUVXZ])(\d\d)\.scid', os.path.basename(p))
        if m and (2000 + int(m.group(2)), ROLL.MONTH_CODE[m.group(1)]) >= FIRST_CONTRACT: out.append(p)
    return sorted(out, key=lambda p: ROLL.expiry_key(os.path.basename(p)[:-5], SIROOT))


def build_store():
    """Sierra SI tick files (contracts from SIU26) -> 1-minute bars -> causal front-month stitch (roll.py, skip_thin_prior) in OUT. Caller holds the lock."""
    os.makedirs(BARS, exist_ok=True); files = contract_files()
    if not files: die(f'no silver contract file from {FIRST_CONTRACT} on in {SIERRA}')
    saved = (ISCID.MIN_FILE_AGE_S, ROLL.BARS, ROLL.OUT, ROLL.load_root); real = ROLL.load_root
    try:
        ISCID.MIN_FILE_AGE_S = 0                                        # the front month's file is written all day: read what is there
        st = [ISCID.ingest(p, BARS, True) for p in files]; bad = [s for s in st if s.get('status') != 'OK']
        if bad: die(f'a contract file did not convert: {bad}')
        ROLL.BARS, ROLL.OUT = BARS, OUT; ROLL.load_root = lambda root: (lambda x: x[x.trade_date >= STORE_FROM])(real(root))
        return ROLL.build(SIROOT, True)
    finally: ISCID.MIN_FILE_AGE_S, ROLL.BARS, ROLL.OUT, ROLL.load_root = saved


def load_store():
    if not os.path.exists(STORE): die(f'no forward silver bar store at {STORE}; run the log stage (it builds it)')
    d = pd.read_parquet(STORE, columns=['high', 'low', 'close', 'volume', 'trade_date', 'contract']); d.index = d.index.as_unit('ns'); return d


def london_utc(day, hh, mm):
    return (pd.Timestamp(day).normalize().tz_localize(S.LDN) + pd.Timedelta(hours=hh, minutes=mm)).tz_convert('UTC')


def contract_at(d, day):
    """Contract of the newest bar of that trade date that STARTED before 11:55 London (None if none)."""
    c = d.contract[(d.trade_date == pd.Timestamp(day)).to_numpy() & (d.index < london_utc(day, S.CLOCK[0], S.CLOCK[1] - 5))]
    return str(c.iloc[-1]) if len(c) else None


def build_rows(d, A, forward_from=FORWARD_FROM, sha=''):
    """One row per complete London business day on or after forward_from, by the study's own table() and xof()."""
    T = S.table(d, A, *S.CLOCK, str(pd.Timestamp(forward_from).date()), HI); rows = []
    for day, r in T.iterrows():
        l5 = float(r[-5] - r[0]); gross = l5 * S.SIL['usd_per_pt']
        rows.append(dict(date=day, contract=contract_at(d, day), adr20=float(r.adr), p_m5=float(r[-5]), p_0=float(r[0]), p_p5=float(r[5]), last5_pts=l5, x=float(S.xof(T.loc[[day]]).iloc[0]),
                         x_post=float((r[-5] - r[5]) / r.adr), gross_usd=gross, net_house=gross - S.SIL['cost'], rule_sha=sha))
    return pd.DataFrame(rows, columns=COLS)


def append(log, sess, rows):
    """Pure: add the days not yet in sess; a stored day is never rewritten."""
    have = set(sess)
    if not len(rows): return log, sorted(have)
    new = rows[~rows.date.dt.strftime('%Y-%m-%d').isin(have)].copy()
    return (log if not len(new) else new.reset_index(drop=True) if not len(log) else pd.concat([log, new], ignore_index=True)), sorted(have | set(new.date.dt.strftime('%Y-%m-%d')))


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=COLS)
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = []
    return log, sess


def counts_block(log, bars_through=None):
    """Counts only (blind): no mean, no sign, no dollars."""
    return dict(n=int(len(log)), target=READ_AT, read_by=READ_BY, bars_through=bars_through, first=str(log.date.min().date()) if len(log) else None,
                read_done=os.path.exists(RESULT), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur[KEY] = block; tmp = f'{path}.silver.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage():
    os.makedirs(OUT, exist_ok=True)
    with open(LOCK, 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try: build_store()
        except (AssertionError, OSError, ValueError) as e: die(f'the bar store did not build: {e}')
        d = load_store()
    log, sess = read_store(); rows = build_rows(d, G.adr20(d), FORWARD_FROM, rule_sha()); n0 = len(log); log, sess = append(log, sess, rows)
    log.to_parquet(LOG); json.dump(sess, open(SESS, 'w'), indent=1); blk = counts_block(log, str(pd.Timestamp(d.trade_date.max()).date())); write_counts(blk)
    print(f'new days {len(log) - n0}; counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {"updated"})}))


def read_gate(n, today, done=False):
    """None when the one read is allowed, else the reason: at READ_AT days or on READ_BY, and only once."""
    if done: return 'the one read is already done'
    return None if (n >= READ_AT or str(today) >= READ_BY) else f'{n} paper days so far; the read is at {READ_AT} or on {READ_BY}'


def first_n(log, n=READ_AT):
    return log.sort_values('date').head(n).reset_index(drop=True)


def read_stats(log):
    x = log.sort_values('date').x.to_numpy(float); k = len(x) // 2; p = QV.stationary_boot_p(x); h = QV.hac_mean_test(x)
    return dict(n=int(len(x)), mean_x=float(x.mean()), p_one_boot=p, nw_t=round(h['t'], 2), half_first=float(x[:k].mean()), half_second=float(x[k:].mean()), mean_x_post_described=float(log.x_post.mean()),
                mean_net_house=float(log.net_house.mean()), verdict='PASS' if x.mean() > 0 and p <= 0.10 else 'NEGATIVE')


def read_stage():
    log, _ = read_store(); why = read_gate(len(log), datetime.date.today().isoformat(), os.path.exists(RESULT)); log = first_n(log)
    if why: die('refused: ' + why)
    if os.path.exists(LOOK): lid = int(open(LOOK).read())            # a read that crashed after its look: reuse the look, never log a second
    else:
        lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM.date()}.. SI 1-min bars, short 11:55 -> 12:00 London: the first {READ_AT} paper days (or all by {READ_BY})', kind='FORWARD', tests=1, script=SCRIPT, prereg=PREREG,
                  claimSlug=CLAIM, ref=f'{FAMILY}_read', label='The one forward read of silver slipping in the last five minutes before the 12:00 London auction: mean of x above zero, one-sided bootstrap p <= 0.10', notes={'rule_sha': rule_sha(), 'n_at_read': len(log)})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0: die('look not logged, nothing read: ' + r.stderr[-300:])
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'the look was not logged: nothing is read'; open(LOOK, 'w').write(str(lid))
    res = dict(look=lid, rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), **read_stats(log)); json.dump(res, open(RESULT, 'w'), indent=1); print(json.dumps(res, indent=1)); write_counts(counts_block(log))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    d = S.synthetic(1, -0.02); d['contract'] = 'X'; A = G.adr20(d); fwd = pd.Timestamp(sorted(d.trade_date.unique())[300]); R = build_rows(d, A, fwd, 'sha')
    chk('a planted fall in the last 5 minutes gives positive x (mean > 0, t > 5 on the forward days)', len(R) > 50 and R.x.mean() > 0 and R.x.mean() / (R.x.std() / np.sqrt(len(R))) > 5)
    r = R.iloc[3]; day = pd.Timestamp(r.date); c = d.close; ev = london_utc(day, 12, 0); hand = (c[ev - pd.Timedelta(minutes=6)] - c[ev - pd.Timedelta(minutes=1)]) / (d.groupby('trade_date').high.max() - d.groupby('trade_date').low.min()).loc[:day].iloc[-21:-1].mean()
    chk('x = (p_m5 - p_0) / adr20 exactly, on a hand-checked day, and equals the study xof()', abs(r.x - hand) < 1e-12 and abs(r.x - (r.p_m5 - r.p_0) / r.adr20) < 1e-12)
    chk('p_m5 = close of the bar that STARTS 11:54 London, p_0 = bar 11:59, p_p5 = bar 12:04', r.p_m5 == c[ev - pd.Timedelta(minutes=6)] and r.p_0 == c[ev - pd.Timedelta(minutes=1)] and r.p_p5 == c[ev + pd.Timedelta(minutes=4)])
    chk('x_post = (p_m5 - p_p5) / adr20 (the described 11:55 -> 12:05 window)', abs(r.x_post - (r.p_m5 - r.p_p5) / r.adr20) < 1e-12)
    chk('days before FORWARD_FROM are never stored; London holidays and weekends never appear', (R.date >= fwd).all() and not any(pd.Timestamp(x) in set(R.date) for x in ('2012-06-04', '2012-06-05')) and (pd.DatetimeIndex(R.date).dayofweek < 5).all())
    log, sess = append(pd.DataFrame(columns=COLS), [], R); l2, s2 = append(log, sess, R.assign(x=99.0))
    chk('a second append of the same days adds nothing and rewrites nothing', len(l2) == len(log) == len(R) and s2 == sess and l2.x.tolist() == log.x.tolist())
    z = log.iloc[3]; chk('dollars: net_house = pts x 1000 - 11.60', abs(z.net_house - (z.last5_pts * 1000 - 11.6)) < 1e-9)
    b = counts_block(log, '2012-12-31'); bad = False
    try: write_counts(dict(b, mean_x=1.0), path=os.devnull)
    except AssertionError: bad = True
    chk('blind counts carry only count keys (no mean / sign field); a non-count field is refused', set(b) == COUNT_KEYS and b['n'] == len(R) and bad)
    tmp = os.path.join(OUT, 'selftest_counts.json'); os.makedirs(OUT, exist_ok=True); json.dump({'other': {'a': 1}, KEY: {'n': 1}}, open(tmp, 'w')); write_counts(b, tmp); cur = json.load(open(tmp)); os.remove(tmp)
    chk('write_counts merges only its own key into the current file (cv-130)', cur['other'] == {'a': 1} and cur[KEY]['n'] == len(R))
    chk('the read gate refuses before 250 days and before 2027-12-17, allows at either, refuses a second', read_gate(249, '2027-12-16') and read_gate(250, '2027-01-01') is None and read_gate(1, '2027-12-17') is None and read_gate(300, '2027-12-17', True))
    e_log, e_sess = append(pd.DataFrame(columns=COLS), [], build_rows(d, A, pd.Timestamp('2030-01-01'), 'sha'))
    chk('no complete forward day yet: nothing is added and nothing raises (the first nights)', len(e_log) == 0 and e_sess == [] and counts_block(e_log)['n'] == 0)
    chk('contract found at 11:55 London; none for a date with no bars', contract_at(d, r.date) == 'X' and contract_at(d, pd.Timestamp('2030-01-01')) is None)
    big = pd.concat([log.assign(date=log.date + pd.Timedelta(days=400 * k)) for k in range(6)], ignore_index=True); f = first_n(big)
    chk('the one read uses the first 250 days by date, never more', len(big) > READ_AT and len(f) == READ_AT and f.date.is_monotonic_increasing)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    def _counts():
        log, _ = read_store(); print(json.dumps(counts_block(log), indent=1))
    {'log': log_stage, 'read': read_stage, 'counts': _counts, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
