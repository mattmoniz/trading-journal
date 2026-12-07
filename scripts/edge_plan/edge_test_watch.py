"""Live watch flag: every numbered test of the day's known edges (register row 367; plan docs/TPO_VALUE_EDGE_PREREG_20261207.md section 13).
LOG ONLY: no order, no setup row, nothing reads it to decide. The edges, the tests and their numbers come from register row 366's own functions
(edge_retest.find_all -> tests, tpo_value_edge.day_table / edges_for, failed_breaks.refs; hr-022): the prior sessions from the nightly stitched minute file,
today's minutes from the app's bar feed (a minute is visible only after it has ended). No outcome is computed or stored here.
Stages:
  log         one pass (server/services/edgeTestWatch.js runs it each minute of the cash session): today's tests -> edge_test_log / edge_test_days (a row is
              frozen at its first insert), the card -> key edgeTests of public/learning_monitor.json. On the day's first pass the last logged day is rebuilt
              from the stitched file and the count of tests that differ is stored.
  dry         the same pass printed; nothing written.        counts  the blind counts.
  replay      [n_days]  parity on stored sessions: the pass as of a cut minute must equal the whole-session research run cut at that minute (no outcome).
  feedparity  [n_days]  the app's bars against the stitched bars on stored sessions: the numbered tests must be identical (no outcome).
  read        the ONE scored read: refused before 670 on-time fourth-or-later tests (plan 13.4).
  selftest    synthetic only.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_test_watch.py <stage>"""
import hashlib
import inspect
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
import edge_retest as ER  # noqa: E402  (row 366: tests(), edge_list(), find_all(); import only, its stages are not run)

TV, FB, GS, L, V = ER.TV, ER.FB, ER.GS, ER.L, ER.V
SYM, BACK_DAYS, LATE_MIN, STALE_MIN, READ_N = 'NQ', 75, 3.0, 3.0, 670
COLS = ['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date']
MONITOR, RESULT = os.path.join(ROOT, 'public', 'learning_monitor.json'), os.path.join(ER.OUT, 'result.json')
FEED_SQL = """SELECT ts, contract, open::float8 AS open, high::float8 AS high, low::float8 AS low, close::float8 AS close, COALESCE(volume, 0)::float8 AS volume,
                     COALESCE(bid_volume, 0)::float8 AS bid_volume, COALESCE(ask_volume, 0)::float8 AS ask_volume
              FROM price_bars_primary WHERE symbol = %s AND ts >= %s AND ts < %s ORDER BY ts"""
INS = """INSERT INTO edge_test_log (root, trade_date, kind, side, event, num, level, poke_ts, reclaim_ts, entry_ts, entry_open, away_adr, adr_pts, logged_at, late_min, source, rule_sha)
         VALUES %s ON CONFLICT (root, trade_date, kind, side, event, num) DO NOTHING"""


def rule_sha():
    src = ''.join(inspect.getsource(f) for f in (ER.tests, ER.edge_list, ER.find_all, TV.edges_for, TV.tpo_day, FB.refs, FB.edges))
    return hashlib.sha1((src + json.dumps([ER.SEP, FB.RECLAIM, FB.LAST_ENTRY, sorted(FB.WIN.items()), TV.MAIN, TV.T0, TV.T1])).encode()).hexdigest()[:12]


def hm(m):
    return f'{int(m) // 60:02d}:{int(m) % 60:02d}'


def et_of(index):
    t = pd.DatetimeIndex(index).tz_convert('America/New_York'); return np.asarray(t.hour * 60 + t.minute)


# ---------------------------------------------------------------- bars
def stitched(day, back=BACK_DAYS):
    """Raw stitched minutes of the `back` calendar days up to `day`, thin-front days dropped as screen_lib.load does; and every stored trade date of the window that
    has cash-hours minutes (before that drop). The held-back year can never be inside the window."""
    a, b = pd.Timestamp(day) - pd.Timedelta(days=back), pd.Timestamp(day); assert a > pd.Timestamp(V.SEALED[1]), 'refused: the window touches the held-back year'
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{SYM}.parquet'), columns=COLS, filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    d['trade_date'] = pd.to_datetime(d.trade_date); assert d.trade_date.min() >= a and d.trade_date.max() <= b
    cal = pd.read_parquet(os.path.join(V.STITCHED, f'roll_{SYM}.parquet'), columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date))
    d.index = pd.DatetimeIndex(d.index).tz_convert('UTC').as_unit('ns')
    et = et_of(d.index); cash = d.trade_date[(et >= FB.C0) & (et <= FB.C1)]
    return d[~d.trade_date.isin(thin)], [pd.Timestamp(x) for x in sorted(cash.unique())]


def feed(conn, day, upto):
    """The session of `day` from the app's bar feed: 18:00 the evening before up to (not including) the minute `upto`, capped at 16:00. Bars are stamped at their START, so
    a bar before the current minute has ended. Volume is floored at 1 so the session has a volume profile: its own value area is never used for its own edges
    (failed_breaks.refs gives a session only EARLIER sessions' value), the profile only has to exist for the session to be listed."""
    day = pd.Timestamp(day); lo, hi = day - pd.Timedelta(hours=6), min(pd.Timestamp(upto).floor('min'), day + pd.Timedelta(hours=16))
    d = pd.read_sql(FEED_SQL, conn, params=(SYM, lo.to_pydatetime(), hi.to_pydatetime()))
    if not len(d):
        return None
    d.index = pd.DatetimeIndex(d.pop('ts')).tz_localize('America/New_York').tz_convert('UTC').as_unit('ns'); d['trade_date'] = day; d['volume'] = d.volume.clip(lower=1.0)
    return d[COLS]


def pipeline(d, day):
    """Row 366's chain on raw rows that end inside the session of `day`. That session, possibly partial, is marked usable so the research functions list its edges; its
    ADR20 is already computed from earlier sessions only. Returns (Z, D, R, T, X), or a word saying why the day has no edges."""
    day = pd.Timestamp(day); d = d.sort_index(kind='stable'); assert d.trade_date.max() <= day; B = L.frame(d, SYM); ts = pd.DatetimeIndex(d.index).tz_convert('UTC').as_unit('ns')
    Vv = pd.DataFrame({'ns': ts.asi8, 'vol': d.volume.to_numpy(float), 'bid': d.bid_volume.to_numpy(float), 'ask': d.ask_volume.to_numpy(float)})
    Z = GS.cash(B, Vv); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300)
    if day not in T.index:
        return 'NO_SESSION'                                                        # no cash bar yet (before 09:31, a weekend, a holiday)
    if int(T.contracts[day]) != 1:
        return 'ROLL_DAY'                                                          # two contracts inside the session: the research sessions exclude it too
    if not np.isfinite(T.adr[day]):
        return 'NO_ADR'
    T.loc[day, 'usable'] = True; D = TV.day_table(Z, T); R = FB.refs(B, Z, T); assert pd.Timestamp(D.trade_date.iloc[-1]) == day
    if R[day].get('yva') is None:                                                  # review J230: refs lists no 'yesterday' for a session that has no volume profile of its own yet
        R[day]['yva'] = prior_value(Z, T, R, day)
    return Z, D, R, T, ER.find_all(Z, D, R, T)


def prior_value(Z, T, R, day):
    """failed_breaks.refs gives a session 'yesterday's value area' only once the session itself has a volume profile (its bars span 3 price levels). For a just-opened
    session that has none, this takes the value area of the last earlier usable session the way refs does (the same function on the same bars), and proves the recipe
    on the session before it: there it must reproduce the value refs itself reports. replay() checks it on every stored session."""
    hp, lp, vol = Z.high.to_numpy() * 0.25, Z.low.to_numpy() * 0.25, Z.vol.to_numpy()

    def va(td):
        p = GS.compute_profile(hp[R[td]['i0']:R[td]['i1']], lp[R[td]['i0']:R[td]['i1']], vol[R[td]['i0']:R[td]['i1']]); return None if p is None else (int(round(p[1] / 0.25)), int(round(p[2] / 0.25)))
    days = [d for d in T.index if d < pd.Timestamp(day) and bool(T.usable[d]) and d in R and va(d) is not None]
    assert len(days) < 2 or R[days[-1]]['yva'] == va(days[-2]), 'prior_value no longer matches failed_breaks.refs'
    return va(days[-1]) if days else None


# ---------------------------------------------------------------- where each edge stands now
def walk(et, O, H, Lo, C, level, far, t0, t1, sep):
    """edge_retest.tests' own walk (long frame, one session's cash bars), plus where the sequence stands at the last bar: ('open', None) no poke is waiting;
    ('pending', k) the poke at bar k is under 30 minutes old and not reclaimed yet; ('gave_way', k) it was not reclaimed in time and the sequence has ended.
    The caller asserts that the tests equal edge_retest.tests on the same bars."""
    n_, out, k, last, num, end = len(et), [], 0, None, 0, ('open', None)
    while k < n_:
        ref = C[k - 1] if k > 0 else O[0]
        if Lo[k] < level and level <= ref <= far and t0 <= et[k] <= t1:
            j = k
            while j < n_ and et[j] - et[k] <= FB.RECLAIM and not C[j] > level:
                j += 1
            if not (j < n_ and et[j] - et[k] <= FB.RECLAIM):
                end = ('pending', k) if j >= n_ and et[n_ - 1] - et[k] < FB.RECLAIM else ('gave_way', k); break
            away = None if last is None else int(H[last:k].max()) - level
            if last is None or away >= sep:
                num += 1; out.append((num, k, j, away))
            last = j; k = j + 1; continue
        k += 1
    return out, end


def describe(e):
    """(tone, one plain sentence) for an edge: now = being tested, held, quiet = not tested, gone = gave way, off = no longer watched. The phone page and the app print it as is."""
    d = e['fromLevelPts']; inside = e['inRange']; where = 'at it' if round(abs(d)) == 0 else f"{abs(d):,.0f} pt{'' if round(abs(d)) == 1 else 's'} {'above' if d > 0 else 'below'} it"
    n = e['held']; times = ', '.join(t['reclaim'] for t in e['tests']); held = f"held {n} test{'' if n == 1 else 's'} ({times})" if n else 'not tested'
    if e['state'] == 'TESTING':
        return 'now', f"being tested now, since {e['at']}; {held} before; price is {where}"
    if e['state'] == 'GAVE_WAY':
        return 'gone', f"gave way at {e['at']}: no close back inside within {FB.RECLAIM} minutes; {held} before"
    if e['windowOver']:
        return 'off', f"no longer watched (a new test may start {e['window']} only); {held}"
    if not inside:
        return ('held' if n else 'quiet'), f"{held}; price is {where} (outside this range)"
    return ('held' if n else 'quiet'), f"{held}; price is {where}"


def today(Z, D, R, T, day):
    """Today's edges, each with its numbered tests (seen as soon as the reclaim bar has ended) and where it stands at the last bar."""
    r = D.iloc[-1]; day = pd.Timestamp(day); assert pd.Timestamp(r.trade_date) == day; fr = FB.frames(Z); sl = slice(int(r.i0), int(r.i1)); et = Z.et.to_numpy()[sl]; out = []
    last_close = float(Z.close.to_numpy()[sl][-1]) * 0.25
    for kind, flr, ceil, (t0, t1), _af, _ac in ER.edge_list(D, R, T)[-1]:
        for f, level, far in ((1, flr, ceil), (-1, -ceil, -flr)):
            O, H, Lo, C = (x[sl] for x in fr[f]); sep = ER.SEP * r.adr; ts, (end, k) = walk(et, O, H, Lo, C, level, far, t0, t1, sep)
            assert ts == ER.tests(et, O, H, Lo, C, level, far, t0, t1, sep), f'the live walk differs from edge_retest.tests on {kind} {f}'
            state = 'GAVE_WAY' if end == 'gave_way' else 'TESTING' if end == 'pending' else 'HELD' if ts else 'NOT_TESTED'
            e = dict(kind=kind, side=int(f), name=ER.NAME[(kind, f)], level=f * level * 0.25, state=state, held=len(ts), at=None if k is None else hm(et[k]), at_min=None if k is None else int(et[k]),
                     windowOver=bool(et[-1] > t1 and end != 'pending'), fromLevelPts=round(last_close - f * level * 0.25, 2), inRange=bool(flr * 0.25 <= last_close <= ceil * 0.25), window=f'{hm(t0)}-{hm(t1)}',
                     tests=[dict(num=int(n), poke=hm(et[a]), reclaim=hm(et[b])) for n, a, b, _ in ts])
            e['tone'], e['text'] = describe(e); nm = e['name'][4:] if e['name'].startswith('the ') else e['name']; e['label'] = nm[:1].upper() + nm[1:]   # 'the first-hour low' -> 'First-hour low'
            e['far'] = bool(e['tone'] == 'off' or (e['tone'] == 'quiet' and not e['inRange'])); out.append(e)   # folded on the card: no longer watched, or price is outside its range
    out.sort(key=lambda e: (e['tone'] != 'now', e['tone'] in ('off', 'gone'), abs(e['fromLevelPts'])))          # being tested first, then the nearest edge still watched
    return out, dict(adrPts=float(r.adr) * 0.25, sepPts=float(ER.SEP * r.adr) * 0.25, lastClose=last_close, barsThrough=hm(et[-1]), bars_through_min=int(et[-1]))


def rows_for(Z, X, edges, adr_pts, day, now, source, sha):
    """Rows to store: one a numbered test whose entry bar has arrived (find_all: the research population), one an edge that gave way. late_min = minutes from the moment
    the event could first be known (the entry bar's end; 31 minutes after an unreclaimed poke) to this pass."""
    day = pd.Timestamp(day); ts = lambda m: (day + pd.Timedelta(minutes=int(m))).to_pydatetime(); late = lambda known: round((pd.Timestamp(now) - pd.Timestamp(known)).total_seconds() / 60.0, 2)
    et, op = Z.et.to_numpy(), Z.open.to_numpy(); out = []; Xd = X[pd.to_datetime(X.trade_date) == day] if len(X) else X
    for x in Xd.itertuples():
        out.append((SYM, day.date(), x.kind, int(x.f), 'TEST', int(x.num), float(x.f * x.level * 0.25), ts(x.et_k), ts(et[int(x.ij)]), ts(x.et_e), float(op[int(x.ie)]) * 0.25,
                    None if pd.isna(x.away_adr) else float(x.away_adr), float(x.adr) * 0.25, now, late(ts(x.et_e + 1)), source, sha))
    for e in edges:
        if e['state'] == 'GAVE_WAY':
            out.append((SYM, day.date(), e['kind'], e['side'], 'GAVE_WAY', e['held'], float(e['level']), ts(e['at_min']), None, None, None, None, adr_pts, now, late(ts(e['at_min'] + FB.RECLAIM + 1)), source, sha))
    return out


def keys_of(X, day):
    Xd = X[pd.to_datetime(X.trade_date) == pd.Timestamp(day)] if len(X) else X
    return sorted((str(x.kind), int(x.f), int(x.num), int(x.level), int(x.et_k), int(x.et_e)) for x in Xd.itertuples())


# ---------------------------------------------------------------- one pass
def connect():
    from ml_meta_labeling.db import get_connection
    return get_connection()


def roll_reason(seen, stored):
    """Pure. seen = the contracts in today's session bars from the feed; stored = (contract, state) of today's edge_test_days row, or None on the first pass.
    A sentence when the day must be treated as a roll day, else None."""
    if len(seen) > 1:
        return f"two contracts inside today's session in the feed: {', '.join(seen)}"
    if stored and stored[1] == 'ROLL_DAY':
        return 'the day was marked a roll day on an earlier pass'
    if stored and stored[0] and stored[0] != seen[0]:
        return f"the feed's contract for today changed from {stored[0]} to {seen[0]} during the session"
    return None


def one_pass(conn, now=None, day=None):
    """Everything one pass knows; nothing is written. Returns (card, rows for edge_test_log, the edge_test_days row or None, (stitched rows, their dates)).
    Review J230: the feed (price_bars_primary) shows ONE contract a calendar date, chosen by volume and re-chosen at every ingest. So a roll can sit between last
    evening's bars and today's, and the feed can switch all of today's bars to another contract during the session. Both are caught here: more than one contract
    in the session's bars (18:00 on), or a contract different from the one stored at the day's first pass, makes the day ROLL_DAY, and it stays ROLL_DAY."""
    cur = conn.cursor(); cur.execute('SELECT NOW()::timestamp, CURRENT_DATE'); n0, d0 = cur.fetchone(); now = pd.Timestamp(n0 if now is None else now).to_pydatetime(); day = pd.Timestamp(d0 if day is None else day)
    card = dict(asOf=str(pd.Timestamp(now))[:16], tradeDate=str(day.date()), state='OK', ruleSha=rule_sha()); d, dates = stitched(day); source = 'stitched'
    if day not in dates:                                                           # the usual live case: today is not in the nightly file yet
        f = feed(conn, day, now); source = 'feed'
        cur.execute("SELECT max(ts::date) FROM price_bars_primary WHERE symbol = %s AND ts >= %s AND ts < %s AND ts::time >= '09:30' AND ts::time < '16:00'", (SYM, (day - pd.Timedelta(days=10)).to_pydatetime(), day.to_pydatetime()))
        prev = cur.fetchone()[0]
        if f is None:
            return dict(card, state='NO_SESSION'), [], None, (d, dates)
        seen = sorted(set(f.contract)); cur.execute('SELECT contract, state FROM edge_test_days WHERE root = %s AND trade_date = %s', (SYM, day.date())); st = cur.fetchone()
        roll = roll_reason(seen, st)
        if roll:
            return dict(card, state='ROLL_DAY', why=roll), [], (SYM, day.date(), 'ROLL_DAY', None, json.dumps([]), now, None, source, card['ruleSha'], seen[0]), (d, dates)
        last_contract = str(d[d.trade_date == dates[-1]].contract.iloc[-1]) if dates and (d.trade_date == dates[-1]).any() else None
        card['contract'] = seen[0]; card['contractChanged'] = bool(last_contract is not None and last_contract != seen[0])   # yesterday's levels are then in the old contract's prices (the research sessions have the same property)
        if prev is None or not dates or pd.Timestamp(prev) != dates[-1]:           # a visible failure, never a silently old 'yesterday'
            why = f"the stitched minute file ends {dates[-1].date() if dates else 'nowhere'}; the last cash session in the feed was {prev}"
            return dict(card, state='EDGES_NOT_AVAILABLE', why=why), [], (SYM, day.date(), 'EDGES_NOT_AVAILABLE', None, json.dumps([]), now, None, source, card['ruleSha'], seen[0]), (d, dates)
        full = pd.concat([d, f])
    else:
        full = d
    out = pipeline(full, day)
    if isinstance(out, str):
        return dict(card, state=out), [], (SYM, day.date(), out, None, json.dumps([]), now, None, source, card['ruleSha'], card.get('contract')), (d, dates)
    Z, D, R, T, X = out; edges, meta = today(Z, D, R, T, day); end_of_last = day + pd.Timedelta(minutes=meta['bars_through_min'] + 1)
    card.update(source=source, adrPts=round(meta['adrPts'], 2), sepPts=round(meta['sepPts'], 2), lastClose=meta['lastClose'], barsThrough=meta['barsThrough'],
                feedStale=bool(source == 'feed' and pd.Timestamp(now) < day + pd.Timedelta(hours=16, minutes=1) and (pd.Timestamp(now) - end_of_last).total_seconds() / 60.0 > STALE_MIN),
                edges=[{k: v for k, v in e.items() if k != 'at_min'} for e in edges])
    rows = rows_for(Z, X, edges, meta['adrPts'], day, now, source, card['ruleSha'])
    levels = json.dumps([dict(kind=e['kind'], side=e['side'], level=e['level']) for e in edges])
    return card, rows, (SYM, day.date(), 'OK', meta['adrPts'], levels, now, end_of_last.to_pydatetime(), source, card['ruleSha'], card.get('contract')), (d, dates)


def rebuild_logged(conn, d, dates, day, now):
    """Plan 13.6: a logged day the stitched file now holds, not rebuilt yet, is rebuilt from the stitched minutes alone; the count of numbered tests that differ from
    its live rows is stored. Returns how many days were rebuilt."""
    cur = conn.cursor(); cur.execute("SELECT trade_date FROM edge_test_days WHERE root = %s AND trade_date < %s AND rebuilt_at IS NULL AND state = 'OK' ORDER BY trade_date DESC LIMIT 5", (SYM, pd.Timestamp(day).date())); done = 0
    for p in [pd.Timestamp(x[0]) for x in cur.fetchall()]:
        if p not in dates:
            continue
        out = pipeline(d[d.trade_date <= p], p); reb = set() if isinstance(out, str) else {(k, f, n, a, b) for k, f, n, _lv, a, b in keys_of(out[4], p)}
        cur.execute("""SELECT kind, side::int, num, (EXTRACT(HOUR FROM poke_ts) * 60 + EXTRACT(MINUTE FROM poke_ts))::int, (EXTRACT(HOUR FROM entry_ts) * 60 + EXTRACT(MINUTE FROM entry_ts))::int
                       FROM edge_test_log WHERE root = %s AND trade_date = %s AND event = 'TEST'""", (SYM, p.date())); live = {tuple(x) for x in cur.fetchall()}
        g = d[d.trade_date == p]; e = et_of(g.index) if len(g) else np.array([]); bars = int(((e >= FB.C0) & (e <= FB.C1)).sum())
        cur.execute('UPDATE edge_test_days SET rebuilt_at = %s, n_live = %s, n_rebuilt = %s, n_mismatch = %s, cash_bars = %s WHERE root = %s AND trade_date = %s', (now, len(live), len(reb), len(live ^ reb), bars, SYM, p.date())); done += 1
    return done


def counts(conn):
    """BLIND counts: how much has been logged. No outcome exists in these tables."""
    cur = conn.cursor(); on = f'late_min <= {LATE_MIN}'
    cur.execute(f"""SELECT count(*) FILTER (WHERE event = 'TEST'), count(*) FILTER (WHERE event = 'TEST' AND num = 1), count(*) FILTER (WHERE event = 'TEST' AND num = 2), count(*) FILTER (WHERE event = 'TEST' AND num = 3),
                           count(*) FILTER (WHERE event = 'TEST' AND num >= 4), count(*) FILTER (WHERE event = 'TEST' AND NOT ({on})),
                           count(DISTINCT (l.trade_date, side, entry_ts)) FILTER (WHERE event = 'TEST' AND num >= 4 AND {on} AND d.state = 'OK' AND COALESCE(d.n_mismatch, 0) = 0 AND COALESCE(d.cash_bars, 390) >= 300),
                           count(*) FILTER (WHERE event = 'GAVE_WAY'), min(l.trade_date)::text
                    FROM edge_test_log l LEFT JOIN edge_test_days d ON d.root = l.root AND d.trade_date = l.trade_date WHERE l.root = %s""", (SYM,)); a = cur.fetchone()
    cur.execute("SELECT count(*), count(*) FILTER (WHERE state <> 'OK'), count(rebuilt_at), COALESCE(sum(n_mismatch), 0)::int, COALESCE(sum(n_rebuilt), 0)::int FROM edge_test_days WHERE root = %s", (SYM,)); b = cur.fetchone()
    return dict(tests=a[0], first=a[1], second=a[2], third=a[3], fourthPlus=a[4], lateRows=a[5], fourthPlusOnTime=a[6], gaveWay=a[7], since=a[8], days=b[0], daysWithoutEdges=b[1], daysRebuilt=b[2],
                rebuiltMismatch=b[3], rebuiltTests=b[4], readAt=READ_N)


def history():
    """What 2016-2025 said by test number, read from the saved result of register row 366's one look (never typed by hand; hr-019)."""
    r = json.load(open(RESULT)); g = r['described']; lab = (('test 1', '1st'), ('test 2', '2nd'), ('test 3', '3rd'), ('test 4+', '4th or later'))
    years = (pd.Timestamp(TV.HI) - pd.Timestamp(TV.LO)).days / 365.25; per_year = g['test 4+']['n'] / years
    return dict(window=f'{TV.LO} to {TV.HI}', look=r.get('look'), byTest=[dict(label=b, n=int(g[a]['n']), held=round(100 * g[a]['held'], 1), broke=round(100 * g[a]['broke'], 1)) for a, b in lab],
                fourthPlusPerYear=round(per_year), yearsToRead=round(READ_N / per_year, 1))


def publish(card):
    out = os.path.join(ER.OUT, '..', 'edge_test_watch'); os.makedirs(out, exist_ok=True); js = os.path.abspath(os.path.join(out, 'card.json'))
    with open(js, 'w') as fh:
        json.dump(card, fh, default=float)
    script = ("import { mergeIntoMonitorFile } from './scripts/lib/monitorFileMerge.mjs'; import fs from 'fs';"
              "const card = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));"
              "const r = await mergeIntoMonitorFile('public/learning_monitor.json', { edgeTests: card }, 'edgetests');"
              "if (!r) { console.error('public/learning_monitor.json is missing: the card was not written'); process.exit(2); } console.log('merged edgeTests');")
    r = subprocess.run(['node', '--input-type=module', '-e', script, js], cwd=ROOT, capture_output=True, text=True, timeout=30)
    if r.returncode != 0 or 'merged edgeTests' not in r.stdout:                    # review J230: a failed card write must fail the pass (the driver then records it)
        raise RuntimeError(f'the card was not written: {(r.stderr or r.stdout).strip()[-240:]}')
    print(r.stdout.strip())


def log_stage():
    from psycopg2.extras import execute_values
    conn = None
    try:
        conn = connect(); cur = conn.cursor(); card, rows, day_row, (d, dates) = one_pass(conn); now = pd.Timestamp(card['asOf'])
        if day_row is not None:
            cur.execute("""INSERT INTO edge_test_days (root, trade_date, state, adr_pts, edges, first_run_at, last_run_at, bars_through, source, rule_sha, contract) VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s)
                           ON CONFLICT (root, trade_date) DO UPDATE SET runs = edge_test_days.runs + 1, last_run_at = EXCLUDED.last_run_at, bars_through = COALESCE(EXCLUDED.bars_through, edge_test_days.bars_through),
                             state = CASE WHEN edge_test_days.state = 'ROLL_DAY' THEN 'ROLL_DAY' ELSE EXCLUDED.state END, edges = CASE WHEN EXCLUDED.state = 'OK' THEN EXCLUDED.edges ELSE edge_test_days.edges END,
                             adr_pts = COALESCE(EXCLUDED.adr_pts, edge_test_days.adr_pts), source = EXCLUDED.source, contract = COALESCE(edge_test_days.contract, EXCLUDED.contract)""",
                        day_row[:5] + (day_row[5], day_row[5]) + day_row[6:])
        if rows:
            execute_values(cur, INS, rows)
        card['rebuiltNow'] = rebuild_logged(conn, d, dates, card['tradeDate'], now.to_pydatetime()); conn.commit(); card['counts'] = counts(conn); card['history'] = history()
    except Exception as e:                                                         # a visible failure on the card, then the error itself
        if conn is not None:
            conn.rollback()
        publish(dict(asOf=str(pd.Timestamp.now(tz='America/New_York'))[:16], state='ERROR', why=f'{type(e).__name__}: {e}'[:240])); raise
    publish(card); print('pass', card['asOf'], card['state'], 'rows offered', len(rows))


def show(card):
    print(card['tradeDate'], 'as of', card['asOf'], '| state', card['state'], '|', card.get('why', ''), '| contract', card.get('contract'), '| changed since the last session', card.get('contractChanged'))
    if card['state'] != 'OK':
        return
    print(f"bars through {card['barsThrough']} ({card['source']}) | last close {card['lastClose']:.2f} | ADR20 {card['adrPts']:.1f} pts | a new test needs {card['sepPts']:.1f} pts away | feed stale {card['feedStale']}")
    for e in card['edges']:
        print(f"  {e['label']:25s} {e['level']:10.2f} | {e['tone']:5s}{'*' if e['far'] else ' '}| {e['text']}")


def dry_stage():
    conn = connect(); card, rows, day_row, _ = one_pass(conn); show(card); print('rows that a log pass would offer:', len(rows))
    out = os.path.join(ER.OUT, '..', 'edge_test_watch'); os.makedirs(out, exist_ok=True); json.dump(dict(card, counts=counts(conn), history=history()), open(os.path.join(out, 'card_dry.json'), 'w'), default=float)   # the card a log pass would publish, for the page checks
    for r in rows:
        print('  ', r[2], r[3], r[4], 'num', r[5], 'level', r[6], 'poke', str(r[7])[11:16], 'entry', None if r[9] is None else str(r[9])[11:16], 'late_min', r[14])


# ---------------------------------------------------------------- checks (no outcome anywhere)
CUTS = (571, 580, 599, 600, 615, 630, 631, 645, 660, 700, 745, 800, 850, 900, 915, 930, 931, 959)


def replay(n_days=20):
    """Parity on stored sessions: the pass run with the bars up to a cut minute must list exactly the whole-session run's tests whose entry bar is at or before the cut,
    and the live walk must reproduce edge_retest.tests (asserted inside today())."""
    last = stitched(pd.Timestamp.now().normalize(), back=10)[1][-1]; d, dates = stitched(last, back=BACK_DAYS + 2 * n_days); et = et_of(d.index); bad = n = tests = skipped = 0
    for p in dates[-n_days:]:
        full = pipeline(d[d.trade_date <= p], p)
        if isinstance(full, str):
            skipped += 1; print(p.date(), full); continue
        K = keys_of(full[4], p); tests += len(K); assert prior_value(full[0], full[3], full[2], p) == full[2][p]['yva'], f'prior_value differs from failed_breaks.refs on {p.date()}'
        for c in CUTS:
            m = (d.trade_date < p) | ((d.trade_date == p) & ((et >= 1080) | (et < FB.C0) | (et <= c))); out = pipeline(d[m], p); n += 1
            if isinstance(out, str):
                bad += 1; print('  ', p.date(), hm(c), out); continue
            today(*out[:4], p); want = [k for k in K if k[5] <= c]; got = keys_of(out[4], p)
            if got != want:
                bad += 1; print('  MISMATCH', p.date(), hm(c), 'live', len(got), 'whole session cut', len(want))
    print(f'replay: {len(dates[-n_days:])} sessions ({skipped} without edges), {n} cuts, {tests} numbered tests in the whole-session runs, mismatching cuts {bad}'); return bad


def feedparity(n_days=10):
    """The app's bars against the stitched bars on stored sessions: the bars themselves, and the numbered tests each source gives."""
    conn = connect(); last = stitched(pd.Timestamp.now().normalize(), back=10)[1][-1]; d, dates = stitched(last, back=BACK_DAYS + 2 * n_days); bad = 0
    for p in dates[-n_days:]:
        f = feed(conn, p, p + pd.Timedelta(hours=16)); a = pipeline(d[d.trade_date <= p], p); S = d[d.trade_date == p]
        if f is None or isinstance(a, str):
            print(p.date(), 'no feed bars' if f is None else a); continue
        b = pipeline(pd.concat([d[d.trade_date < p], f]), p); J = S[['open', 'high', 'low', 'close']].join(f[['open', 'high', 'low', 'close']], how='outer', lsuffix='_s', rsuffix='_f')
        both = J.dropna(); diff = int(((both.open_s != both.open_f) | (both.high_s != both.high_f) | (both.low_s != both.low_f) | (both.close_s != both.close_f)).sum())
        ka, kb = keys_of(a[4], p), ([] if isinstance(b, str) else keys_of(b[4], p)); ok = ka == kb; bad += not ok
        print(f"{p.date()}: minutes stitched {len(S)}, feed {len(f)}, in both {len(both)}, differing prices {diff} | tests stitched {len(ka)}, feed {len(kb)} | {'same' if ok else 'DIFFERENT'}")
    print('feedparity: sessions with different tests', bad); return bad


def read_stage():
    c = counts(connect()); assert c['fourthPlusOnTime'] >= READ_N, f"refused: the one scored read needs {READ_N} on-time fourth-or-later tests, the log holds {c['fourthPlusOnTime']} (plan 13.4)"
    raise SystemExit('the read is due: log a FORWARD look first (family edge_test_watch_forward), then score the on-time rows with edge_retest.score, the trade taken WITH the break (plan 13.4); '
                     'drop days with cash_bars under 300 (the research sessions) and days whose rebuild differed (n_mismatch > 0)')


def selftest():
    n = 0
    def case(o, h, l, c, level, far, t0=570, t1=900, sep=4, et=None):
        et = np.arange(570, 570 + len(o)) if et is None else np.asarray(et); a = [np.asarray(x) for x in (o, h, l, c)]; return walk(et, a[0], a[1], a[2], a[3], level, far, t0, t1, sep), ER.tests(et, a[0], a[1], a[2], a[3], level, far, t0, t1, sep)
    # floor 100, ceiling 140. bar 1 pokes and closes back above: test 1; price leaves by 10 (>= sep 4), bar 4 pokes again and reclaims: test 2
    (ts, end), ref = case([105, 104, 101, 110, 108], [106, 105, 111, 112, 109], [103, 99, 100, 107, 98], [104, 101, 110, 108, 102], 100, 140); assert ts == ref == [(1, 1, 1, None), (2, 4, 4, 12)] and end == ('open', None); n += 1
    # the second poke comes back without price having left by sep (the high since the reclaim bar, that bar included, is 105: 5 away, under 6): the same visit, no new number
    (ts, end), ref = case([105, 104, 101, 102], [106, 105, 103, 103], [103, 99, 100, 99], [104, 101, 102, 101], 100, 140, sep=6); assert ts == ref == [(1, 1, 1, None)] and end == ('open', None); n += 1
    # a poke that has not closed back yet, under 30 minutes old: pending
    (ts, end), ref = case([105, 104, 99], [106, 105, 100], [103, 98, 97], [104, 99, 98], 100, 140); assert ts == ref == [] and end == ('pending', 1); n += 1
    # the same poke 30 minutes on, still under the edge: it gave way
    o = [105, 104] + [99] * 30; (ts, end), ref = case(o, [x + 1 for x in o], [103, 98] + [97] * 30, [104, 99] + [98] * 30, 100, 140); assert ts == ref == [] and end == ('gave_way', 1); n += 1
    # a poke before the window opens is not a test
    (ts, end), ref = case([105, 104, 101], [106, 105, 102], [103, 99, 100], [104, 101, 101], 100, 140, t0=600); assert ts == ref == [] and end == ('open', None); n += 1
    # prefix property and the state's one-way moves on random walks: a longer prefix never changes an earlier test; 'gave_way' stays; a pending poke becomes a test, gives way or stays pending
    rng = np.random.default_rng(367)
    for _ in range(300):
        c = 400 + np.cumsum(rng.integers(-3, 4, 390)); o = np.r_[400, c[:-1]]; h = np.maximum(o, c) + rng.integers(0, 3, 390); l = np.minimum(o, c) - rng.integers(0, 3, 390); et = np.arange(570, 960)
        level = int(np.quantile(l, rng.uniform(0.1, 0.6))); far = level + 400; sep = int(rng.integers(0, 12)); full = ER.tests(et, o, h, l, c, level, far, 570, 900, sep); prev = None
        for m in sorted(rng.integers(1, 391, 12)):
            ts, end = walk(et[:m], o[:m], h[:m], l[:m], c[:m], level, far, 570, 900, sep); assert ts == ER.tests(et[:m], o[:m], h[:m], l[:m], c[:m], level, far, 570, 900, sep) == [t for t in full if t[2] <= m - 1]
            assert prev is None or ts[:len(prev[0])] == prev[0]                  # a longer prefix never changes an earlier test
            if prev is not None and prev[1][0] == 'gave_way':
                assert end == prev[1] and ts == prev[0]
            if prev is not None and prev[1][0] == 'pending':
                assert end[1] is None or end[1] >= prev[1][1]                    # the waiting poke is still waiting, gave way, or was reclaimed and the walk moved on
            prev = (ts, end); n += 1
    # review J230: a roll inside the session, a contract changed by the feed during the session, and a roll day staying one
    assert roll_reason(['NQZ26'], None) is None and roll_reason(['NQZ26'], ('NQZ26', 'OK')) is None and roll_reason(['NQZ26'], (None, 'OK')) is None; n += 3
    assert 'two contracts' in roll_reason(['NQH27', 'NQZ26'], None) and 'changed from NQZ26 to NQH27' in roll_reason(['NQH27'], ('NQZ26', 'OK')) and 'earlier pass' in roll_reason(['NQZ26'], ('NQZ26', 'ROLL_DAY')); n += 3
    e = dict(side=1, fromLevelPts=-12.0, inRange=False, held=0, tests=[], state='NOT_TESTED', windowOver=False, at=None, window='09:30-15:00'); assert describe(e) == ('quiet', 'not tested; price is 12 pts below it (outside this range)'); n += 1
    e1 = dict(e, fromLevelPts=1.25, inRange=True); assert describe(e1)[1] == 'not tested; price is 1 pt above it' and describe(dict(e1, fromLevelPts=0.25))[1] == 'not tested; price is at it'; n += 2
    e.update(state='TESTING', at='12:33'); assert describe(e)[0] == 'now' and 'since 12:33' in describe(e)[1]; e.update(state='GAVE_WAY'); assert describe(e)[0] == 'gone'; n += 2
    assert hm(571) == '09:31' and len(rule_sha()) == 12; print(f'selftest: {n} cases pass')


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''; arg = int(sys.argv[2]) if len(sys.argv) > 2 else None
    if stage == 'log':
        log_stage()
    elif stage == 'dry':
        dry_stage()
    elif stage == 'counts':
        print(json.dumps(counts(connect()), indent=1))
    elif stage == 'replay':
        sys.exit(1 if replay(*([arg] if arg else [])) else 0)
    elif stage == 'feedparity':
        sys.exit(1 if feedparity(*([arg] if arg else [])) else 0)
    elif stage == 'read':
        read_stage()
    elif stage == 'selftest':
        selftest()
    else:
        sys.exit(__doc__)
