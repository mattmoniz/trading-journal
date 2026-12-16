#!/usr/bin/env python3
"""FORWARD paper log for register row 544 (NQ with its first 15-minute reaction to the 13:00 Treasury auction result; plan docs/NQ_AUCTION_REACTION_FORWARD_PREREG_20261214.md,
study docs/NQ_AUCTION_REACTION_PREREG_20261214.md, look 1465). NO order, no setup row, nothing live reads it. A POST-HOC lead: the 2016-19 pick chose AGAINST, 2020-25 went WITH (+0.056).
On each 10 / 20 / 30-year nominal Treasury auction day (competitive close 13:00 New York), r = P[13:15] - P[13:00]; trade one MNQ WITH sign(r) from P[13:16] to P[15:49].
Counted x = sign(r) x (P[15:49] - P[13:16]) / ADR20. Prices, ADR20, the table and the outcome come from the study's own functions (nq_auction_reaction: table, outcome; gold_clock_times: price_at,
adr20 through clock_step; hr-022) on the nightly stitched bars (scratch/quant/roll, rebuilt by scripts/lab/refresh_prices.sh). Logged beside, never counted: ES the same way, the 14:00 / 15:00 exits,
dollars per MNQ after the stage_ab.spec('NQ') cost, the non-auction-day placebo (computed at the read). An auction day is frozen at its first insert and never rewritten.
Auction dates: the study's fiscaldata.treasury.gov feed ends 2026-10-29, so the forward calendar ALSO reads TreasuryDirect's own announced / upcoming lists (same issuer; see the prereg, section 2).
Stages:
  selftest  synthetic data only      dry     wiring check, nothing stored, NO outcome: the last 5 stored auction days before 2026-12-15 (prices exist?, adr20 forward vs study store)
  log       nightly: refresh the auction calendar, freeze each complete auction day, write BLIND counts to public/forward_shadow_counts.json nqAuctionPaper
  counts    print the blind counts      calendar  print the stored forward auction dates      parity  TreasuryDirect vs the study calendar on the study window (dates only)
  read      the ONE read at 60 counted trades or 2028-12-31 (FORWARD look first; a second read is refused)
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nq_auction_forward.py <stage>"""
import datetime
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'gold_crude')): sys.path.insert(0, p)
import nq_auction_reaction as NA  # noqa: E402   the frozen study's functions (table, outcome, OFFS), unchanged
import clock_step as CS  # noqa: E402
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import zn_auction_concession as ZA  # noqa: E402

FAMILY = CLAIM = 'nq_auction_reaction_forward_20261214'; PREREG = 'docs/NQ_AUCTION_REACTION_FORWARD_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/nq_auction_forward.py'
FORWARD_FROM, TARGET, READ_BY, KEY, ALPHA = pd.Timestamp('2026-12-15'), 60, '2028-12-31', 'nqAuctionPaper', 0.05
STORE_FROM = '2026-10-01'      # bars loaded for ADR20 warm-up only; outcomes are stored only from FORWARD_FROM
BARS = os.path.join(ROOT, 'scratch', 'quant', 'roll')      # nightly stitched bars (scripts/lab/refresh_prices.sh); same dir the other forward logs read
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'nq_auction_forward'); LOG, SESS, LOOK, RESULT, DATES = (os.path.join(OUT, f) for f in ('log.parquet', 'sessions.json', 'look.txt', 'result.json', 'dates.json'))
STUDY_RESULT = os.path.join(ROOT, 'scratch', 'edge_plan', 'nq_auction_reaction', 'result.json'); COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
COUNT_KEYS = {'n', 'n_zero_reaction', 'dates_known', 'next_date', 'target', 'read_by', 'bars_through', 'first', 'read_done', 'updated'}   # counts and dates only: never a mean, never a dollar
COLS = ['date', 'terms', 'adr20', 'p_1300', 'p_1315', 'p_1316', 'p_1549', 'r', 'side', 'x', 'x_1400', 'x_1500', 'net_usd', 'es_r', 'es_x', 'roll_cross', 'counted', 'reason', 'rule_sha']
M1, TZ = pd.Timedelta(minutes=1), NA.NY
UA = {'User-Agent': 'generic-client'}
TD = 'https://www.treasurydirect.gov/TA_WS/securities/'
FD = ('https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query?fields=auction_date,security_type,original_security_term,closing_time_comp,'
      'inflation_index_security,floating_rate,cusip&filter=auction_date:gte:2026-11-01&sort=auction_date&page[size]=10000')


def die(msg): sys.exit('nq_auction_forward: ' + msg)


def rule_sha():
    h = hashlib.sha256()
    for p in (SCRIPT, 'scripts/edge_plan/nq_auction_reaction.py'): h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:12]


def today_et(): return pd.Timestamp.now(tz=TZ).strftime('%Y-%m-%d')


# ---- the auction calendar -------------------------------------------------------------------------------------------------------------------------------------------------------------
def nominal_term(r):
    """'10-Year' / '20-Year' / '30-Year' for a nominal fixed-rate Note or Bond row of either feed (TreasuryDirect camelCase or fiscaldata snake_case); else None. A reopening carries its
    own term ('9-Year 11-Month', '19-Year 11-Month', '29-Year 10-Month'): when the original term is blank (upcoming list) it is rounded up to the whole year."""
    typ = r.get('type') or r.get('securityType') or r.get('security_type') or ''
    if typ not in ('Note', 'Bond'): return None
    if (r.get('inflationProtected') or r.get('inflation_index_security') or 'No') != 'No' or (r.get('floatingRate') or r.get('floating_rate') or 'No') != 'No': return None
    t = r.get('originalSecurityTerm') or r.get('original_security_term') or ''
    if not t:
        try: y, m = int(r['securityTermYear']), int(r.get('securityTermMonth') or 0)
        except (KeyError, ValueError): return None
        t = f'{y + (1 if m >= 9 else 0)}-Year'
    return t if t in ZA.TERMS else None


def close_time(r): return r.get('competitiveAuctionCloseTime') or r.get('closing_time_comp') or ''


def nominal_dates(rows, lo=None):
    """{ET date string: sorted terms} for 10/20/30-year nominal auctions closing 01:00 PM (a row whose close time is not yet published is taken as 01:00 PM: these three always close then)."""
    out = {}
    for r in rows:
        t = nominal_term(r); d = (r.get('competitiveAuctionCloseDate') or r.get('auction_date') or '')[:10]
        if t and d and close_time(r) in ('', '01:00 PM') and (lo is None or d >= lo): out.setdefault(d, set()).add(t)
    return {k: sorted(v) for k, v in sorted(out.items())}


def fetch_json(url, path):
    """Plain HTTPS GET, generic client name, nothing sent but the URL. Cached to `path`; on any failure the cached copy is used (None when there is none)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as f: body = f.read()
        rows = json.loads(body); open(path, 'wb').write(body); return rows
    except Exception as e:
        print(f'calendar fetch failed ({url.split("?")[0].rsplit("/", 1)[-1]}: {str(e)[:80]}); using the cache'); return json.load(open(path)) if os.path.exists(path) else None


def refresh_dates(fetch=True):
    """Union of every date ever seen (stored in dates.json, never shrinks) with the three feeds' current 10/20/30-year rows from 2026-11-01. Returns {date: terms}."""
    os.makedirs(OUT, exist_ok=True); cur = json.load(open(DATES)) if os.path.exists(DATES) else {}
    if fetch:
        for url, nm, key in ((FD, 'fiscaldata_auctions.json', 'data'), (TD + 'upcoming?format=json', 'td_upcoming.json', None), (TD + 'announced?format=json&type=Note', 'td_announced_Note.json', None),
                             (TD + 'announced?format=json&type=Bond', 'td_announced_Bond.json', None)):
            js = fetch_json(url, os.path.join(OUT, nm)); rows = (js.get(key) if isinstance(js, dict) else js) or []
            for d, ts in nominal_dates(rows, '2026-11-01').items(): cur[d] = sorted(set(cur.get(d, [])) | set(ts))
        json.dump(dict(sorted(cur.items())), open(DATES, 'w'), indent=1)
    return cur


def study_dates():
    """The study's own calendar (fiscaldata, 2016-09-12..2025-05-16)."""
    return {d.strftime('%Y-%m-%d') for d in ZA.auction_days()}


# ---- bars and rows ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def load_store(root, a=STORE_FROM, b=None):
    """Nightly stitched 1-minute bars of `root` from `a` (refuses anything before 2026-10-01: the explore years and the held-back months are never read here)."""
    assert pd.Timestamp(a) >= pd.Timestamp('2026-10-01'), 'refused: the forward log reads no bar before 2026-10-01'
    f = [('trade_date', '>=', pd.Timestamp(a))] + ([('trade_date', '<=', pd.Timestamp(b))] if b else [])
    d = pd.read_parquet(os.path.join(BARS, f'stitched_1m_{root}.parquet'), columns=['high', 'low', 'close', 'volume', 'trade_date', 'contract'], filters=f)
    if not len(d): die(f'no {root} bars from {a} in {BARS}')
    d.index = d.index.as_unit('ns'); return d


def exit_instant(day): return (pd.Timestamp(day).normalize().tz_localize(TZ) + pd.Timedelta(hours=13, minutes=NA.OFFS[-1])).tz_convert('UTC')


def complete(d, day): return bool(len(d) and d.index.max() >= exit_instant(day) - M1)


def contract_at(d, instant):
    i = int(d.index.searchsorted(instant)) - 1; return str(d.contract.iloc[i]) if i >= 0 else None


def day_tables(d, A, days, lo):
    """The study's table for `days` (on or after lo) and its outcomes: x (15:49 exit), 14:00 and 15:00 exits; the keep mask drops r = 0."""
    T = NA.table(d, A, pd.DatetimeIndex(days), lo, '2100-01-01'); return T, NA.outcome(T)[0], NA.outcome(T, 1.0, 60)[0], NA.outcome(T, 1.0, 120)[0]


def build_rows(d, A, dates, dE=None, AE=None, forward_from=FORWARD_FROM, sha=''):
    """One row per COMPLETE auction day on or after forward_from (bars through the 15:48 bar). Counted = a non-zero reaction and finite prices. WITH the reaction (D = +1) by the study's own outcome()."""
    lo = pd.Timestamp(forward_from); sp = stage_ab.spec('NQ'); days = sorted(pd.Timestamp(k) for k in dates if pd.Timestamp(k) >= lo and complete(d, k)); rows = []
    if not days: return pd.DataFrame(rows, columns=COLS)
    T, x, x1, x2 = day_tables(d, A, days, lo); ES = day_tables(dE, AE, days, lo) if dE is not None else None
    for day in days:
        base = dict(date=day, terms='+'.join(dates[day.strftime('%Y-%m-%d')]), rule_sha=sha)
        if day not in T.index: rows.append(dict(base, counted=False, reason='no_price')); continue
        t = T.loc[day]; r = float(t[NA.OFFS[1]] - t[0]); xv = float(x.get(day, np.nan)); adr = float(t.adr)
        e_r = float(ES[0].loc[day][NA.OFFS[1]] - ES[0].loc[day][0]) if ES is not None and day in ES[0].index else np.nan
        rc = contract_at(d, (day.tz_localize(TZ) + pd.Timedelta(hours=13)).tz_convert('UTC')) != contract_at(d, exit_instant(day))
        rows.append(dict(base, adr20=adr, p_1300=float(t[0]), p_1315=float(t[NA.OFFS[1]]), p_1316=float(t[NA.OFFS[2]]), p_1549=float(t[NA.OFFS[-1]]), r=r, side=float(np.sign(r)), x=xv,
                         x_1400=float(x1.get(day, np.nan)), x_1500=float(x2.get(day, np.nan)), net_usd=xv * adr * sp['usd'] - sp['cost'] if np.isfinite(xv) else np.nan, es_r=e_r,
                         es_x=float(ES[1].get(day, np.nan)) if ES is not None else np.nan, roll_cross=bool(rc), counted=bool(r != 0 and np.isfinite(xv)), reason='zero_reaction' if r == 0 else ''))
    return pd.DataFrame(rows, columns=COLS)


def append_frozen(log, sess, rows):
    """Pure: add only the rows whose date is not yet in sess; an existing row is never rewritten. Returns (log, sess)."""
    have = set(sess); new = rows[~rows.date.dt.strftime('%Y-%m-%d').isin(have)] if len(rows) else rows
    if not len(new): return log, sorted(have)
    return (new.reset_index(drop=True) if not len(log) else pd.concat([log, new], ignore_index=True)), sorted(have | set(new.date.dt.strftime('%Y-%m-%d')))


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=COLS)
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = []
    return log, sess


def counts_block(log, dates, bars_through=None, today=None, result_path=None):
    """Counts and dates only (blind): no mean, no dollars, no win counts, no side."""
    n = int(log.counted.astype(bool).sum()) if len(log) else 0; nz = int((log.reason == 'zero_reaction').sum()) if len(log) else 0
    fut = sorted(k for k in dates if k >= (today or today_et()) and pd.Timestamp(k) >= FORWARD_FROM)
    return dict(n=n, n_zero_reaction=nz, dates_known=len([k for k in dates if pd.Timestamp(k) >= FORWARD_FROM]), next_date=fut[0] if fut else None, target=TARGET, read_by=READ_BY, bars_through=bars_through,
                first=str(log.date.min().date()) if len(log) else None, read_done=os.path.exists(result_path or RESULT), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur[KEY] = block; tmp = f'{path}.nqa.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def bars_through_of(d): return str(d.index.max().tz_convert(TZ))[:16] if len(d) else None


def log_stage():
    os.makedirs(OUT, exist_ok=True); dates = refresh_dates(); d = load_store('NQ'); A = G.adr20(d); dE = load_store('ES'); AE = G.adr20(dE); log, sess = read_store(); n0 = len(log)
    log, sess = append_frozen(log, sess, build_rows(d, A, dates, dE, AE, FORWARD_FROM, rule_sha())); log.to_parquet(LOG); json.dump(sess, open(SESS, 'w'), indent=1)
    blk = counts_block(log, dates, bars_through_of(d)); write_counts(blk)
    print(f'NQ bars through {bars_through_of(d)}; forward auction dates known {blk["dates_known"]}; new auction days frozen {len(log) - n0}')
    print('counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {'updated'})}))


def dry_stage(last_n=5):
    """Nothing stored, NO outcome: the last stored auction days before FORWARD_FROM (from the study-store calendar and the forward calendar). Per day: do the four prices exist (booleans only),
    and adr20 from the nightly store against adr20 from the study store (a parity check). No price level, reaction, side or return is printed."""
    dates = refresh_dates(not os.path.exists(DATES)); days = sorted(pd.Timestamp(k) for k in dates if pd.Timestamp(k) < FORWARD_FROM)[-last_n:]
    d = load_store('NQ'); A = G.adr20(d); s = CS.load('NQ', '2026-10-01', '2026-12-31'); As = G.adr20(s); print(f'nightly store through {bars_through_of(d)}; study store through {bars_through_of(s)}; calendar {len(dates)} dates from 2026-11-01')
    for day in days:
        base = (day.tz_localize(TZ) + pd.Timedelta(hours=13)).tz_convert('UTC'); ex = [bool(np.isfinite(G.price_at(d, pd.DatetimeIndex([base + pd.Timedelta(minutes=k)]))[0])) for k in NA.OFFS]
        print(f'{day.date()} {dates[day.strftime("%Y-%m-%d")]}: complete {complete(d, day)} prices exist {ex} adr20 nightly {A.get(day, np.nan):.3f} study-store {As.get(day, np.nan):.3f}')


def _counts():
    log, _ = read_store(); print(json.dumps(counts_block(log, refresh_dates(False)), indent=1))


def calendar_stage():
    dates = refresh_dates(False); print(json.dumps({k: v for k, v in dates.items() if k >= '2026-12-01'}, indent=1))


def parity_stage():
    """Dates only: TreasuryDirect (announced Note + Bond, the whole history) against the study's fiscaldata calendar on the study's window."""
    rows = []
    for t in ('Note', 'Bond'): rows += fetch_json(TD + f'announced?format=json&type={t}', os.path.join(OUT, f'td_announced_{t}.json')) or []
    td = {k for k in nominal_dates(rows) if '2016-09-12' <= k <= '2025-05-16'}; sd = study_dates()
    print(json.dumps(dict(treasurydirect=len(td), study=len(sd), only_treasurydirect=sorted(td - sd), only_study=sorted(sd - td)), indent=1))


# ---- the one read -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def read_gate(n, today, done=False):
    """None when the one read is allowed, else the reason: at TARGET counted trades or on READ_BY, and only once."""
    if done: return 'the one read is already done'
    return None if (n >= TARGET or str(today) >= READ_BY) else f'{n} counted trades so far; the read is at {TARGET} or on {READ_BY}'


def first_counted(log, n=TARGET):
    """The trades the one read may use: the first n counted rows by date (a read run late never sees more than the plan's 60)."""
    c = log[log.counted.astype(bool)].sort_values('date'); return c.iloc[:n]


def placebo(d, A, dates, lo, hi):
    """Non-auction weekdays between lo and hi at the same clocks, WITH the reaction: the study's own outcome(). Beside only."""
    idx = pd.DatetimeIndex(A.index[A.notna()]); idx = idx[(idx >= lo) & (idx <= hi) & (idx.weekday < 5) & ~idx.strftime('%Y-%m-%d').isin(list(dates))]
    if not len(idx): return dict(n=0)
    T = NA.table(d, A, idx, lo, hi); return CS.stat(NA.outcome(T)[0])


def read_stats(log, n=TARGET, d=None, A=None, dates=()):
    """WATCH = mean x > 0; MONEY = mean > 0 and one-sided stationary-bootstrap p <= 0.05 (the study's own stat). Beside, no verdict: ES, the 14:00 / 15:00 exits, dollars per MNQ, the placebo."""
    c = first_counted(log, n); S = CS.stat; x = c.x.to_numpy(float); st = S(x); watch = bool(st.get('mean', 0) > 0); money = bool(watch and st.get('p_one', 1) <= ALPHA)
    pb = placebo(d, A, dates, c.date.min(), c.date.max()) if d is not None and len(c) else None
    return dict(n=int(len(c)), first=str(c.date.min().date()) if len(c) else None, last=str(c.date.max().date()) if len(c) else None, counted=st, watch=watch, money=money,
                verdict='MONEY bar passed' if money else ('WATCH bar passed, MONEY bar not' if watch else 'NEGATIVE (below the WATCH bar): write the autopsy in the register'),
                beside=dict(es=S(c.es_x.dropna().to_numpy(float)), exit_1400=S(c.x_1400.to_numpy(float)), exit_1500=S(c.x_1500.to_numpy(float)), placebo_non_auction_days=pb,
                            usd_per_mnq_net=float(c.net_usd.mean()) if len(c) else None, roll_cross_trades=int(c.roll_cross.astype(bool).sum())))


def read_stage():
    log, _ = read_store(); n = int(log.counted.astype(bool).sum()) if len(log) else 0; why = read_gate(n, today_et(), os.path.exists(RESULT))
    if why: die('refused: ' + why)
    if os.path.exists(LOOK): lid = int(open(LOOK).read())            # a read that crashed after its look: reuse the look, never log a second
    else:
        lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM.date()}.. NQ 1-min bars: the first {TARGET} counted auction days (or all by {READ_BY})', kind='FORWARD', tests=1, script=SCRIPT, prereg=PREREG,
                  claimSlug=CLAIM, ref=f'{FAMILY}_read', label='The one forward read of NQ after the 13:00 Treasury auction result: x = sign(r) x (P[15:49] - P[13:16]) / ADR20, WITH the 13:00-13:15 reaction; WATCH mean > 0, MONEY one-sided bootstrap p <= 0.05',
                  notes={'rule_sha': rule_sha(), 'n_counted_at_read': n})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0: die('look not logged, nothing read: ' + r.stderr[-300:])
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'the look was not logged: nothing is read'; open(LOOK, 'w').write(str(lid))
    dates = refresh_dates(False); d = load_store('NQ'); res = dict(look=lid, rule_sha=rule_sha(), read_on=today_et(), **read_stats(log, TARGET, d, G.adr20(d), dates))
    json.dump(res, open(RESULT, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str)); write_counts(counts_block(log, dates)); print('READING: ' + res['verdict'])


# ---- selftest (synthetic only) ----------------------------------------------------------------------------------------------------------------------------------------------------------
def synthetic(seed=1, plant=0.0, start='2026-09-01', end='2027-05-31', every=3, first_event=25):
    """NQ-like minute bars 09:30-16:00 ET on weekdays (steps sd 1 point). On every `every`-th weekday from `first_event` the move from 13:16 on is pushed `plant` points a minute in the sign
    of the 13:00-13:15 reaction (plant > 0 continues it, < 0 gives it back). Returns (bars, {date string: ['10-Year']})."""
    rng = np.random.default_rng(seed); days = pd.bdate_range(start, end); frames, ev = [], {}
    for i, day in enumerate(days):
        ts = (day.tz_localize(TZ) + pd.Timedelta(hours=9, minutes=30) + pd.to_timedelta(np.arange(391), unit='m')).tz_convert('UTC'); st = rng.normal(0, 1.0, 391)
        if i >= first_event and (i - first_event) % every == 0:
            ev[day.strftime('%Y-%m-%d')] = ['10-Year']; s = np.sign(st[210:225].sum()) or 1.0; st[226:340] += plant * s      # minute 210 = 13:00 bar, 225 = 13:15, 226 = 13:16
        c = 20000 + st.cumsum(); frames.append(pd.DataFrame(dict(high=c + 0.5, low=c - 0.5, close=c, volume=100.0, trade_date=day, contract='NQH27'), index=ts))
    d = pd.concat(frames); d.index = d.index.as_unit('ns'); return d, ev


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    chk('constants: from 2026-12-15, 60 trades, read by 2028-12-31, key nqAuctionPaper, offsets are the study\'s', FORWARD_FROM == pd.Timestamp('2026-12-15') and TARGET == 60 and READ_BY == '2028-12-31' and KEY == 'nqAuctionPaper' and NA.OFFS == (0, 15, 16, 60, 120, 169))
    chk('the study functions are the study\'s own (imported, not copied) and the study chose AGAINST, so WITH = D +1 = the raw reaction sign', NA.table.__module__ == 'nq_auction_reaction' and json.load(open(STUDY_RESULT))['direction'] == 'AGAINST the reaction')
    rows = [dict(type='Note', securityTerm='9-Year 11-Month', originalSecurityTerm='10-Year', inflationProtected='No', floatingRate='No', competitiveAuctionCloseDate='2027-01-12T00:00:00', competitiveAuctionCloseTime='01:00 PM'),
            dict(type='Bond', securityTerm='19-Year 11-Month', inflationProtected='No', floatingRate='No', securityTermYear='19', securityTermMonth='11', competitiveAuctionCloseDate='2027-01-20T00:00:00'),
            dict(type='TIPS', securityTerm='9-Year 10-Month', originalSecurityTerm='10-Year', inflationProtected='Yes', floatingRate='No', competitiveAuctionCloseDate='2027-01-21T00:00:00'),
            dict(type='FRN', securityTerm='1-Year 10-Month', floatingRate='Yes', competitiveAuctionCloseDate='2027-01-22T00:00:00'),
            dict(type='Note', securityTerm='5-Year', originalSecurityTerm='5-Year', inflationProtected='No', floatingRate='No', competitiveAuctionCloseDate='2027-01-26T00:00:00', competitiveAuctionCloseTime='01:00 PM'),
            dict(type='Note', securityTerm='10-Year', originalSecurityTerm='10-Year', inflationProtected='No', floatingRate='No', competitiveAuctionCloseDate='2027-02-09T00:00:00', competitiveAuctionCloseTime='11:30 AM'),
            dict(security_type='Bond', original_security_term='30-Year', inflation_index_security='No', floating_rate='No', closing_time_comp='01:00 PM', auction_date='2027-01-14'),
            dict(type='Bond', securityTerm='29-Year 10-Month', inflationProtected='No', floatingRate='No', securityTermYear='29', securityTermMonth='10', competitiveAuctionCloseDate='2026-10-01')]
    nd = nominal_dates(rows, '2026-11-01')
    chk('calendar filter: 10 / 20 / 30-year nominal at 01:00 PM kept (reopening terms rounded, both feeds), TIPS / FRN / 5-year / a different close time / before the start dropped', nd == {'2027-01-12': ['10-Year'], '2027-01-14': ['30-Year'], '2027-01-20': ['20-Year']})
    d, ev = synthetic(1, 0.08); A = G.adr20(d); lo = pd.Timestamp('2026-10-01'); R = build_rows(d, A, ev, None, None, lo, 'x'); cnt = R[R.counted]
    T, x, _, _ = day_tables(d, A, [pd.Timestamp(k) for k in ev], lo)
    chk('rows: one per complete auction day with an ADR20, all counted; x equals the study outcome() exactly', len(R) == len(T) and len(cnt) == len(x) and np.allclose(cnt.set_index('date').x.sort_index(), x.sort_index()))
    z = cnt.iloc[5]; sp = stage_ab.spec('NQ')
    chk('row arithmetic: x = side x (p_1549 - p_1316) / adr20; r = p_1315 - p_1300; net dollars = x x adr20 x $ per point - the cost, both from stage_ab.spec', abs(z.x - z.side * (z.p_1549 - z.p_1316) / z.adr20) < 1e-12
        and abs(z.r - (z.p_1315 - z.p_1300)) < 1e-12 and abs(z.net_usd - (z.x * z.adr20 * sp['usd'] - sp['cost'])) < 1e-9)
    pl = placebo(d, A, ev, lo, pd.Timestamp('2027-05-31'))
    chk('planted continuation: the counted mean is clearly positive and WATCH + MONEY pass; the non-auction-day placebo is not', cnt.x.mean() > 0.1 and read_stats(R)['money'] and abs(pl['mean']) < 0.1 and pl['n'] > 100)
    chk('placebo days exclude every auction day', placebo(d, A, {k: 1 for k in A.index.strftime('%Y-%m-%d')}, lo, pd.Timestamp('2027-05-31'))['n'] == 0)
    last = R.date.max(); d3 = d[d.index < exit_instant(last) - M1]; R3 = build_rows(d3, G.adr20(d3), ev, None, None, lo, 'x')
    chk('an auction day is stored only once bars reach the 15:48 bar: cut one minute before and the last day is not stored (all earlier ones are)', last not in set(R3.date) and len(R3) == len(R) - 1)
    L, S1 = append_frozen(pd.DataFrame(columns=COLS), [], R); bump = R.copy(); bump['x'] = 99.0; L2, S2 = append_frozen(L, S1, bump); extra = bump.iloc[:1].copy(); extra['date'] = pd.Timestamp('2030-01-01'); L3, S3 = append_frozen(L2, S2, extra)
    chk('frozen at first insert: a second pass with changed values rewrites nothing; only a new date is added', L2.equals(L) and S2 == S1 and len(L3) == len(L) + 1 and (L3.x.iloc[:len(L)].to_numpy() == L.x.to_numpy()).all())
    tmp = tempfile.mkdtemp(); pc = os.path.join(tmp, 'c.json'); json.dump({'other': {'a': 1}, 'crudeApiPaper': {'n': 3}}, open(pc, 'w')); blk = counts_block(L, {'2027-01-12': ['10-Year']}, '2030-01-01 10:00', '2027-01-01', os.path.join(tmp, 'none'))
    write_counts(blk, pc); cur = json.load(open(pc)); bad = False
    try: write_counts(dict(blk, mean=1.0), os.devnull)
    except AssertionError: bad = True
    chk('counts carry only counts and dates (no mean, no dollar), a non-count field is refused, the merge keeps every other key, next_date = the first known date', set(blk) == COUNT_KEYS and bad and cur['other'] == {'a': 1} and cur['crudeApiPaper'] == {'n': 3}
        and cur[KEY] == blk and blk['n'] == len(cnt) and blk['next_date'] == '2027-01-12' and blk['dates_known'] == 1)
    chk('counts on an empty log: zeros, no crash', counts_block(pd.DataFrame(columns=COLS), {})['n'] == 0 and counts_block(pd.DataFrame(columns=COLS), {})['first'] is None)
    chk('read gate: refused at 59 before 2028-12-31, allowed at 60 or on the date, a second read refused', read_gate(59, '2027-01-01') is not None and read_gate(60, '2027-06-01') is None and read_gate(1, '2028-12-31') is None and read_gate(70, '2028-12-31', True) is not None)
    chk('the read uses the first 60 counted trades only (a late read of more is cut; tested at 20)', len(cnt) > 20 and read_stats(R, 20)['n'] == 20 and read_stats(R, 20)['last'] == str(cnt.date.sort_values().iloc[19].date()) and read_stats(R)['n'] == min(TARGET, len(cnt)))
    fp = 0
    for sd in range(10, 20): dn, en = synthetic(sd, 0.0); fp += int(read_stats(build_rows(dn, G.adr20(dn), en, None, None, lo, 'x'))['money'])
    chk(f'no plant over 10 seeds: the MONEY bar passes by chance in {fp} of 10 (alpha 0.05; at most 2 allowed)', fp <= 2)
    dg, eg = synthetic(1, -0.08); Rg = build_rows(dg, G.adr20(dg), eg, None, None, lo, 'x'); rg = read_stats(Rg)
    chk('planted give-back: the WITH rule loses, verdict NEGATIVE', rg['verdict'].startswith('NEGATIVE') and not rg['watch'])
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'log': log_stage, 'dry': dry_stage, 'read': read_stage, 'counts': _counts, 'calendar': calendar_stage, 'parity': parity_stage, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
