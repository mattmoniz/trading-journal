#!/usr/bin/env python3
"""FORWARD paper log of row 492's test M: month-end Treasury buying, long ZN over the month's last 3 NYSE sessions
(docs/PUBLISHED_FLOWS_PREREG_20261213.md section 2: "Long ZN from the 15:00 ET mark of the 4th-to-last NYSE session of the month to the mark of the last session (the last 3 sessions' returns). One window per month";
section 10: "FLOOR PASSED ... LEAN, not confirmed"; section 7: "M PASS: ... forward paper log (one line a month)"). The user's rule 2026-12-13: "If you find positive setups, save them regardless."
No order, no setup row, nothing live reads it (there is no ZN order path on Sim1; ZN is not on Lucid; the trade is the PERSONAL bucket's, one tenth of a ZN in the study's units).
The SAME functions as row 492 (flow_threshold.m_windows, flow_calendar.score / nyse, f2_pre_fomc.sigma20, evaluate.instrument; hr-022); the store and freeze logic are row 501's (noise_band_forward.append_frozen).
Prices come ONLY through the daily panel (scripts/quant/panel.py, P.load('ZN', 'daily'): the 15:00 ET marks; the sealed window is dropped by P.load itself).
Stages:
  log       nightly, after scripts/lab/refresh_prices.sh (panel rebuild): each window from 2026-12-14 whose exit and entry marks are in the panel -> sessions.json (frozen at first insert), log.parquet,
            BLIND counts -> public/forward_shadow_counts.json key monthEndZnPaper. A window whose panel rows are missing is left for a later night and counted as waiting.
  dry       nothing stored: the Oct-Nov 2026 windows (entry session, exit session, long; no outcome computed) and parity of the same pipeline with row 492's stored windows on the explore tail.
  read      the ONE read (frozen bar below): a FORWARD look is logged first; a second read is refused.        counts | selftest
Rows before 2026-10-01 are never loaded (no warm-up exception: 20-session sigma20 fits inside 2026-10-01..the first window); the explore tail for the dry parity goes through its own loader (<= 2025-05-16).
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/month_end_zn_forward.py <stage>"""
import datetime
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import flow_threshold as FT  # noqa: E402   row 492's frozen rule (m_windows)
import flow_calendar as FC  # noqa: E402
import f2_pre_fomc as F2  # noqa: E402
import evaluate as E  # noqa: E402
import panel as P  # noqa: E402
import noise_band_forward as NF  # noqa: E402   row 501's store logic

FORWARD_FROM, HIST_FROM, EXPLORE_HI = '2026-12-14', '2026-10-01', '2025-05-16'
# Read rule frozen 2026-12-13 19:11 ET (register row 507; the prereg gave none, so the lead accepted these numbers).
READ_N, READ_BY, NEG_USD = 24, '2028-12-31', -15.0   # frozen: the one read at 24 monthly paper trades (2 years) or 2028-12-31; NEGATIVE if the mean is under -15 USD a window (per tenth of a ZN, about one standard error) after cost
FAMILY = CLAIM = 'month_end_zn_forward_20261213'; PREREG = 'docs/PUBLISHED_FLOWS_PREREG_20261213.md'; ROW = 507
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'month_end_zn_forward'); LOG, SESS, READ_PATH = os.path.join(OUT, 'log.parquet'), os.path.join(OUT, 'sessions.json'), os.path.join(OUT, 'read.json')
CODE = ('scripts/edge_plan/month_end_zn_forward.py', 'scripts/quant/flow_threshold.py', 'scripts/quant/flow_calendar.py', 'scripts/quant/f2_pre_fomc.py', 'scripts/edge_plan/noise_band_forward.py')
KEY = 'monthEndZnPaper'
COUNT_KEYS = {'prereg', 'row', 'since', 'windows', 'n', 'waiting_windows', 'target', 'read_by', 'ready_for_read', 'read_done', 'last_window', 'panel_through', 'rule_sha', 'updated'}   # counts only
MARK_MIN = 900      # the panel's ZN mark, 15:00 ET (contract_specs.json, house convention)


def today_et():
    return pd.Timestamp.now(tz='America/New_York').normalize().tz_localize(None)


def rule_sha():
    h = hashlib.sha256()
    for p in CODE: h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:16]


def load_panel(a=HIST_FROM, hi=None):
    """ZN daily panel rows of trade dates >= a (refuses a before 2026-10-01 unless hi is given and <= the explore cut: the dry parity), through hi when given."""
    a = pd.Timestamp(a); assert a >= pd.Timestamp(HIST_FROM) or (hi is not None and pd.Timestamp(hi) <= pd.Timestamp(EXPLORE_HI)), f'refused: the forward log reads no ZN row before {HIST_FROM}'
    D = P.load('ZN', freq='daily'); D = D.set_index('trade_date') if 'trade_date' in D.columns else D; D.index = pd.to_datetime(D.index); D = D.sort_index(); D = D[D.index >= a]
    return D if hi is None else D[D.index <= pd.Timestamp(hi)]


def sigma20(D):
    """row 492's sigma20 (f2_pre_fomc.sigma20) over the loaded rows only: P.load is swapped for the windowed frame for the length of the call."""
    orig = F2.P.load; F2.P.load = lambda root, allow=(), **k: D.reset_index().rename(columns={D.index.name or 'index': 'trade_date'})
    try: return F2.sigma20('ZN', 'modern')
    finally: F2.P.load = orig


def calendar_windows(S, a, b):
    """Row 492's windows of the calendar alone (entry = 3 sessions before the month's last session, exit = that session) with entry >= a and exit <= b."""
    return FT.m_windows(pd.DataFrame(index=S), S, pd.Timestamp(a), pd.Timestamp(b))


def eligible(D, sig, forward_from=FORWARD_FROM, today=None):
    """Windows to freeze tonight: both marks in the panel, every held row priced. Returns (exit dates, trades frame, waiting exit dates)."""
    today = today_et() if today is None else pd.Timestamp(today); S = FC.nyse(pd.Timestamp(forward_from), today); cal = calendar_windows(S, forward_from, today); ok, waiting = [], []
    for w in cal:
        e, x = w['entry'], w['exit']
        (ok if (e in D.index and x in D.index and np.isfinite(D.mark.loc[e]) and np.isfinite(D.mark.loc[x]) and D.index.max() >= x) else waiting).append(w)
    Sc = FC.score(D, ok, 'ZN', sig) if ok else pd.DataFrame(columns=['exit', 'unpriced']); days, rows = [], []
    for w in ok:
        r = Sc[Sc.exit == w['exit']].iloc[0]
        if int(r.unpriced) > 0: waiting.append(w); continue
        seg = D.loc[(D.index > w['entry']) & (D.index <= w['exit'])]; days.append(w['exit']); rows.append((w['exit'], 1, MARK_MIN, float(D.mark.loc[w['entry']]), MARK_MIN, float(D.mark.loc[w['exit']]), 'mark', float(seg.pts.sum())))
    return days, pd.DataFrame(rows, columns=NF.LOG_COLS[1:9]), [w['exit'] for w in waiting]


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=NF.LOG_COLS)
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = {}
    return log, sess


def counts_block(log, sess):
    """Counts only (blind): no points, no dollars. Every window is a long, so there is no long / short split."""
    st = sess.get('_status', {}); done = os.path.exists(READ_PATH); due = (len(log) >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not done
    return dict(prereg=PREREG, row=ROW, since=FORWARD_FROM, windows=len(sess.get('ZN', [])), n=int(len(log)), waiting_windows=st.get('waiting'), target=READ_N, read_by=READ_BY, ready_for_read=bool(due), read_done=bool(done),
                last_window=(sess.get('ZN') or [None])[-1], panel_through=st.get('panel_through'), rule_sha=rule_sha(), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=NF.COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur[KEY] = block; tmp = f'{path}.mez.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def log_stage():
    os.makedirs(OUT, exist_ok=True); log, sess = read_store(); sha = rule_sha(); today = today_et(); D = load_panel(); sig = sigma20(D)
    days, TR, waiting = eligible(D, sig, today=today); log, sess, nw, nt = NF.append_frozen(log, sess, 'ZN', TR, days, sha); sess['_status'] = dict(waiting=len(waiting), panel_through=str(D.index.max().date()))
    log.to_parquet(LOG); json.dump(sess, open(SESS, 'w'), indent=1); blk = counts_block(log, sess); write_counts(blk)
    print(f'ZN: panel through {sess["_status"]["panel_through"]}; new windows {nw}, new paper trades {nt}; windows waiting for panel rows {[str(d.date()) for d in waiting]}')
    print('counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {'prereg', 'rule_sha', 'updated'})}))


def dry_stage():
    """Nothing stored; no price or result printed; FC.score (the outcome) is not called for these dates."""
    D = load_panel(); a = pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1); S = FC.nyse(pd.Timestamp(HIST_FROM), a); print(f'ZN panel rows {D.index.min().date()}..{D.index.max().date()}')
    for w in calendar_windows(S, HIST_FROM, a):
        e, x = w['entry'], w['exit']; print(f"   month {w['month']}: long, in at the 15:00 ET mark of {e.date()} ({'row present' if e in D.index else 'ROW MISSING'}), out at the mark of {x.date()} ({'row present' if x in D.index else 'ROW MISSING'}), {w['n_sessions']} sessions held")
    De = load_panel('2016-09-09', hi=EXPLORE_HI); se = F2.sigma20('ZN', 'modern'); Se = FC.nyse(pd.Timestamp('2016-09-09'), pd.Timestamp(EXPLORE_HI)); ref = pd.read_parquet(os.path.join(ROOT, 'scratch', 'quant', 'pubflows', 'modern_windows_M.parquet')).tail(6)
    W = [w for w in FT.m_windows(De, Se, pd.Timestamp('2016-09-09'), pd.Timestamp(EXPLORE_HI)) if w['exit'] in set(ref.exit)]; Sc = FC.score(De, W, 'ZN', se).set_index('exit'); r2 = ref.set_index('exit')
    print(f'parity with row 492 on its last {len(ref)} explore windows ({ref.exit.min().date()}..{ref.exit.max().date()}): windows found {len(Sc)}, entry dates equal {int((Sc.entry == r2.entry.reindex(Sc.index)).sum())}, '
          f'net dollars equal {int((np.abs(Sc.usd - r2.usd.reindex(Sc.index)) < 1e-9).sum())}')
    for x, r in Sc.tail(4).iterrows(): print(f'   {x.date()}: long, in {r.entry.date()}')


def usd_per_window(pts):
    """Dollars of one window per tenth of a ZN (row 492's PERSONAL spec): points x $/point less the round-trip fee and one tick a side (no roll surcharge)."""
    usd, tick, fee = E.instrument('ZN', 'PERSONAL'); return np.asarray(pts, float) * usd - (fee + 2.0 * F2.SLIP_TICKS * tick * usd)


def read_stats(pts):
    x = usd_per_window(np.asarray(pts, float)[:READ_N]); n = len(x)
    if not n: return dict(n=0, mean_usd=None, verdict='CONTINUE')
    return dict(n=n, mean_usd=float(x.mean()), total_usd=float(x.sum()), win=float((x > 0).mean()), verdict='NEGATIVE' if x.mean() < NEG_USD else 'CONTINUE')


def read_stage():
    if os.path.exists(READ_PATH): sys.exit(f'refused: the one read is already done ({READ_PATH})')
    log, sess = read_store(); blk = counts_block(log, sess)
    if not blk['ready_for_read']: sys.exit(f"refused: {blk['n']} paper windows so far; the read is at {READ_N} or on {READ_BY}")
    lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. ZN daily panel marks, month-end long over the last 3 sessions: the first {READ_N} paper windows (or all by {READ_BY})', kind='FORWARD', tests=1, script=CODE[0],
              prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_read', label=f'The one forward read of the month-end ZN long on paper: dollars a window per tenth of a ZN after costs; NEGATIVE under {NEG_USD:.0f}', notes={'rule_sha': rule_sha(), 'n_at_read': blk['n']})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    x = log.sort_values('day'); res = read_stats(x.pts.to_numpy(float)); res.update(look=json.loads(r.stdout.strip().splitlines()[-1])['id'], rule_sha=rule_sha(), read_on=datetime.date.today().isoformat(), trades_logged=int(len(x)))
    json.dump(res, open(READ_PATH, 'w'), indent=1); print(json.dumps(res, indent=1)); write_counts(counts_block(log, sess))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('ok   ' if c else 'FAIL ') + nm)
    def refused(nm, f):
        try: f(); chk(nm, False)
        except AssertionError: chk(nm, True)
    idx = FC.nyse('2020-01-02', '2021-06-30'); idx = idx[(idx >= '2020-01-02') & (idx <= '2021-06-30')]; rng = np.random.default_rng(4); ret = rng.normal(0.0002, 0.004, len(idx)); mark = 110.0 * np.cumprod(1 + ret)
    D = pd.DataFrame({'ret': ret, 'mark': mark, 'pts': np.r_[np.nan, np.diff(mark)], 'roll': False}, index=pd.DatetimeIndex(idx, name='trade_date')); fwd = '2020-06-01'; today = idx[-1]; sig = sigma20(D)
    chk('sigma20 over the loaded rows = the study formula (20 returns ending the session before)', np.allclose(sig.to_numpy(float), D.ret.rolling(20, min_periods=15).std().shift(1).to_numpy(float), equal_nan=True))
    days, TR, wait = eligible(D, sig, fwd, today); S = FC.nyse(pd.Timestamp(fwd), today); mends = [m for m in FC.month_ends(S) if pd.Timestamp(fwd) <= S[S.get_loc(m) - 3] and m <= today]
    chk('one window a month, exit = the month\'s last NYSE session, from the forward date', len(days) >= 12 and list(days) == mends and not wait)
    r = TR.iloc[2]; e = S[S.get_loc(r.day) - 3]; chk('entry = the mark 3 sessions before the exit; pts = the sum of the panel points of the 3 held sessions; always long', r.entry == D.mark.loc[e] and r.exit == D.mark.loc[r.day] and abs(r.pts - D.pts.loc[(D.index > e) & (D.index <= r.day)].sum()) < 1e-12 and (TR.side == 1).all() and len(TR) == len(days))
    Sc = FC.score(D, [w for w in calendar_windows(S, fwd, today)], 'ZN', sig).set_index('exit'); chk('dollars from the stored points = row 492 score() net (no roll in the test)', all(abs(usd_per_window([t.pts])[0] - Sc.usd.loc[t.day]) < 1e-9 for t in TR.itertuples()))
    chk('the Dec 2026 and Jan 2027 windows: 12-28 -> 12-31 and 01-26 -> 01-29', [(str(w['entry'].date()), str(w['exit'].date())) for w in calendar_windows(FC.nyse('2026-12-14', '2027-01-31'), '2026-12-14', '2027-01-31')] == [('2026-12-28', '2026-12-31'), ('2027-01-26', '2027-01-29')])
    d1, _t1, w1 = eligible(D[D.index < days[-1]], sig, fwd, today); chk('a panel that stops before the exit leaves that window waiting', days[-1] not in d1 and days[-1] in w1 and len(d1) == len(days) - 1)
    mid = S[S.get_loc(days[4]) - 1]; Dn = D.copy(); Dn.loc[mid, 'pts'] = np.nan; d2, _t2, w2 = eligible(Dn, sig, fwd, today); chk('a held row without points (unpriced) leaves the window waiting', days[4] not in d2 and days[4] in w2)
    Dm = D.copy(); Dm.loc[S[S.get_loc(days[5]) - 3], 'mark'] = np.nan; d3, _t3, w3 = eligible(Dm, sig, fwd, today); chk('a missing entry mark leaves the window waiting', days[5] not in d3 and days[5] in w3)
    chk('windows before the forward date are not made (entry >= forward date)', min(S[S.get_loc(d) - 3] for d in days) >= pd.Timestamp(fwd))
    log, sess, nw, nt = NF.append_frozen(pd.DataFrame(columns=NF.LOG_COLS), {}, 'ZN', TR, days, 'abc'); chk('every window is counted and logged once', nw == len(days) and nt == len(TR) and len(log) == len(TR))
    l2, s2, nw2, nt2 = NF.append_frozen(log, sess, 'ZN', TR.assign(pts=999.0), days, 'zzz'); chk('a window already logged is never rewritten', nw2 == 0 and nt2 == 0 and l2.pts.tolist() == log.pts.tolist())
    b = counts_block(log, sess); chk('counts carry no outcome field', set(b) <= COUNT_KEYS and b['n'] == len(TR) and b['windows'] == len(days))
    refused('an outcome field in the counts is refused', lambda: write_counts({'pts': 1}, path=os.devnull))
    refused('a panel start before 2026-10-01 is refused', lambda: load_panel('2026-06-01'))
    refused('another start before 2026-10-01 is refused even with a ceiling past the explore cut', lambda: load_panel('2024-01-01', hi='2026-01-01'))
    r = read_stats([1.0] * 24); usd, tick, fee = E.instrument('ZN', 'PERSONAL'); chk('+1 point a window = 100 less the fee and 2 ticks: CONTINUE', abs(r['mean_usd'] - (usd - fee - 2 * F2.SLIP_TICKS * tick * usd)) < 1e-9 and r['verdict'] == 'CONTINUE')
    r = read_stats([-0.5] * 24 + [50.0] * 5); chk('only the first READ_N count; under the bar: NEGATIVE', r['n'] == READ_N and r['verdict'] == 'NEGATIVE')
    chk('the log columns are row 501\'s', list(log.columns) == NF.LOG_COLS)
    print(f'{sum(ok)} of {len(ok)} pass'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    def _counts():
        log, sess = read_store(); b = counts_block(log, sess); write_counts(b); print(json.dumps(b, indent=1))
    {'log': log_stage, 'dry': dry_stage, 'read': read_stage, 'counts': _counts, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
