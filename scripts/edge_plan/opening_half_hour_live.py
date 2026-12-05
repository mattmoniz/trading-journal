"""The opening half hour at 09:59: LIVE READER (register row 301; the rule row 296 confirmed, logged forward by row 297).
STANDALONE and read-only: it is not scheduled, writes no database row, places no order, and nothing reads its output. It answers one
question at 09:59:00 New York time: is today's opening one-sided, which way, and where would the stop and target sit.
How: the frozen rule's frame for the sessions before today (opening_half_hour_forward.load_window: the nightly stitched bars, never the
held-back year) + today's bars up to 09:58 from the live Sierra .scid tail (t5a_live.scid_minute_bars: the same minute builder and schema
as the nightly bars, bid / ask volume included), then the frozen functions (opening_half_hour_vault.table; hr-022). Nothing is re-fitted.
Today's contract follows the ONE roll rule (scripts/stat_model/roll.py: the leader of the prior session's volume, latched forward), worked
out from the nightly per-contract bars, so the live reading is on the contract tonight's paper log will use.
FAIL CLOSED: no cash session today, history older than the previous trading day, no live bars, no 09:58 bar yet, an opening whose volume
is under a quarter of its prior-20-session median (roll.py's thin-front data guard, applied to the only window known at 09:59), or a price
more than 25% from the prior session's last price (beyond the exchange's 20% daily limit: a mis-scaled or wrong file, not a market move).
Stages:
  selftest                                   synthetic only
  replay D [--root NQ] [--source store|scid]  the decision for stored session D from bars up to 09:58 only, against the nightly rule's row
  parity --from D --to D [--source ...]       replay over a range (readings only: NO outcome is computed anywhere in this file)
  now [--root NQ] [--save]                    today's decision (meaningful from 09:59:04 New York time on a cash session); --save keeps the
                                              decision and the bars it used under scratch/edge_plan/opening_half_hour_live/ (no database)
  fire [--root NQ] [--at 'Y-M-D H:M:S'] [--dry]  ONE event row for today into open_half_hour_events (register row 304): loads history, waits for
                                              09:59:00 + 4 s, decides, writes the row (every state, NO TRADE included). Started by
                                              server/services/openHalfHourOrders.js at 09:58:30; that service, not this file, decides about orders.
                                              --at replays a stored session's clock, --dry prints the row without writing it.
  check D [--root NQ]                         a saved live decision for D against that night's bars and the nightly rule (were all the 09:58
                                              trades in the file at 09:59:04? did the decision hold?)
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_live.py <stage> ..."""
import argparse
import datetime
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'stat_model')):
    sys.path.insert(0, _p)
import opening_half_hour_forward as F  # noqa: E402   frozen: the rule, its history loader and its constants (import only)
import roll as ROLL  # noqa: E402                     the one roll rule's helpers (expiry order, contract file names)

V, SPEC, ET = F.V, F.SPEC, F.V.DA.ET
BARS_ALL = os.path.join(ROOT, 'scratch', 'quant', 'bars_1m_all')          # nightly per-contract minute bars (17:05 job), incl. the next contract
TICK, SETTLE_S, THIN, NREF, MINREF = 0.25, 4, 0.25, 20, 5                  # THIN / NREF / MINREF = roll.py's thin-front guard
DECISION, EXIT_BY = '09:59:00', '11:59:00'
MAX_JUMP = 0.25                                                          # above the 20% daily limit of the index futures: a data fault, never a market move
SAVE = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour_live')
BARCOLS = ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')
NUM = ('er', 'mv', 'fl', 'p', 'adr')


def et_ns(d, hms):
    return pd.Timestamp(f'{pd.Timestamp(d).date()} {hms}', tz=ET).tz_convert('UTC').as_unit('ns').value


# ---------------------------------------------------------------- today's contract (the roll rule, one step)
def next_front(front, prior_vol, root):
    """roll.py's latch for one session: the prior session's volume leader becomes the front only if it expires later."""
    live = {c: v for c, v in prior_vol.items() if v > 0}
    if not live:
        return front
    leader = max(sorted(live), key=lambda c: live[c])
    return leader if ROLL.expiry_key(leader, root) > ROLL.expiry_key(front, root) else front


def prior_volumes(root, prev_day, front, bars_dir=BARS_ALL):
    """Volume of each contract from `front` on over trade date prev_day (18:00 New York time the day before .. 18:00), nightly bars."""
    lo = pd.Timestamp(et_ns(pd.Timestamp(prev_day) - pd.Timedelta(days=1), '18:00:00'), tz='UTC'); hi = pd.Timestamp(et_ns(prev_day, '18:00:00'), tz='UTC'); out = {}
    for f in sorted(glob.glob(os.path.join(bars_dir, f'{root}*.parquet'))):
        n = os.path.basename(f)
        if not ROLL._is_root_contract_file(n, root) or ROLL.expiry_key(n[:-8], root) < ROLL.expiry_key(front, root):
            continue
        v = pd.read_parquet(f, columns=['volume'], filters=[('ts_utc', '>=', lo), ('ts_utc', '<', hi)])
        out[n[:-8]] = int(v.volume.sum())
    return out


def front_today(root, d):
    """(today's contract by the roll rule, the calendar's last session, its contract). The calendar must end before d."""
    cal = pd.read_parquet(os.path.join(V.STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'contract']); cal = cal[pd.to_datetime(cal.trade_date) < pd.Timestamp(d)].sort_values('trade_date')
    if not len(cal):
        return None, None, None
    prev, front = pd.Timestamp(cal.trade_date.iloc[-1]), str(cal.contract.iloc[-1])
    return next_front(front, prior_volumes(root, prev, front), root), prev, front


# ---------------------------------------------------------------- frames and the decision
def history(root, d):
    """The frozen rule's frame for the sessions before d (opening_half_hour_forward.load_window refuses the held-back year)."""
    a = max(pd.Timestamp(F.HIST_FROM), pd.Timestamp(d) - pd.Timedelta(days=F.WIN_DAYS)); b = pd.Timestamp(d) - pd.Timedelta(days=1)
    return F.load_window(root, a, b) if b >= a else None


def cut(raw, d):
    """Today's bars that start before 09:59:00 New York time (closed bars only; cv-118)."""
    ts = pd.DatetimeIndex(raw.index); ts = ts.tz_localize('UTC') if ts.tz is None else ts
    return raw[(ts.as_unit('ns').asi8 < et_ns(d, DECISION)) & (pd.to_datetime(raw.trade_date) == pd.Timestamp(d)).to_numpy()]


def join(H, raw):
    """History frame + today's raw stitched-schema bars -> one frame for the frozen rule (today is never flagged thin: unknown at 09:59)."""
    T = V.frame_from(raw[F.BAR_COLS])
    return pd.concat([H, T], ignore_index=True).sort_values('ns').reset_index(drop=True) if H is not None else T


def open_volume(B):
    """Per trade date: contracts traded in the bars 09:30-09:58 (the reading's own window)."""
    m = (B.clock >= 571) & (B.clock <= SPEC['clock'])
    return B[m].groupby('trade_date').volume.sum().sort_index()


def decide(B, d, root='NQ'):
    """The frozen rule's row for trade date d. state OK (with the decision) / NOT_YET (no 09:58 bar) / THIN_OPEN / NO_READING."""
    d = pd.Timestamp(d); out = dict(root=root, trade_date=str(d.date()), rule=F.CFG['rule'], rule_sha=F.rule_sha())
    last = B[(B.trade_date == d) & (B.clock == SPEC['clock'])]
    if not len(last):
        return {**out, 'state': 'NOT_YET', 'action': 'NO TRADE', 'why': 'no 09:58 bar for this session yet'}
    ov = open_volume(B); ref = ov[ov.index < d].tail(NREF)
    if len(ref) >= MINREF and float(ov.get(d, 0.0)) < THIN * float(ref.median()):
        return {**out, 'state': 'THIN_OPEN', 'action': 'NO TRADE', 'why': f'opening volume {float(ov.get(d, 0.0)):.0f} is under a quarter of its prior-{len(ref)}-session median {float(ref.median()):.0f}'}
    before = B[B.trade_date < d]
    if len(before) and abs(float(last.close.iloc[-1]) / float(before.close.iloc[-1]) - 1.0) > MAX_JUMP:
        return {**out, 'state': 'BAD_PRICE', 'action': 'NO TRADE', 'why': f'the 09:58 price {float(last.close.iloc[-1]):.2f} is more than {MAX_JUMP:.0%} from the prior session\'s last price {float(before.close.iloc[-1]):.2f}'}
    E = V.table(B, SPEC['clock'], SPEC['reading']); r = E[E.trade_date == d]
    if not len(r):
        return {**out, 'state': 'NO_READING', 'action': 'NO TRADE', 'why': 'no reading (warm-up, a missing minute, or a reading exactly at the middle)'}
    r = r.iloc[0]; s, ev = int(r.s), bool(r.fifth); bar = float(SPEC['k'] * r.adr)
    out.update(state='OK', contract=str(r.contract), er=float(r.er), mv=float(r.mv), fl=float(r.fl), p=float(r.p), side=s, event=ev, outer=bool(abs(r.p - 0.5) >= F.OUTER), adr=float(r.adr),
               barrier_pts=bar, ref_close=float(last.close.iloc[-1]), action=('LONG' if s > 0 else 'SHORT') if ev else 'NO TRADE', decision_et=DECISION, exit_by_et=EXIT_BY)
    if ev:
        out.update(levels_from_ref_close=levels(out['ref_close'], s, bar))
    return out


def levels(entry, side, barrier):
    """Stop and target for an entry price, rounded to the tick (the real levels follow the real fill)."""
    rnd = lambda x: round(round(x / TICK) * TICK, 2)                                                    # noqa: E731
    e = rnd(entry)                                                                                      # a fill is always on a tick
    return dict(entry=e, stop=rnd(e - side * barrier), target=rnd(e + side * barrier), usd_risk_1_mnq=round(2.0 * barrier, 2))


# ---------------------------------------------------------------- replay / parity (readings only, no outcome)
def store_day(root, d):
    return pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=F.BAR_COLS, filters=[('trade_date', '==', pd.Timestamp(d))])


def scid_day(root, d, contract, upto_ns):
    import t5a_live as L   # first: it puts scripts/msm (store, sidecar) on the path
    import sidecar as SC
    import store
    p = SC.scid_path(contract)
    return (L.scid_minute_bars(p, root, store.session_open_utc_us(str(pd.Timestamp(d).date())), int(upto_ns // 1000), contract, pd.Timestamp(d)) if p else pd.DataFrame()), p


def bar_diff(a, b, d):
    """Two sets of today's bars (stitched schema, ts_utc index) over 09:29-09:58: counts, fields that differ anywhere, largest difference per field."""
    lo = pd.Timestamp(et_ns(d, '09:29:00'), tz='UTC'); a, b = cut(a, d), cut(b, d); a, b = a[a.index >= lo], b[b.index >= lo]
    m = a[list(BARCOLS)].join(b[list(BARCOLS)], how='outer', lsuffix='_a', rsuffix='_b')
    return dict(first=int(len(a)), second=int(len(b)), differing=int(sum((m[f'{c}_a'] != m[f'{c}_b']).any() for c in BARCOLS)), max_diff={c: float((m[f'{c}_a'] - m[f'{c}_b']).abs().max()) for c in BARCOLS})


def same_decision(dec, fr):
    """A live decision dict against the nightly rule's row(s) for the day (an empty frame = the nightly rule has no row). (state, largest gap)."""
    if dec['state'] != 'OK' or not len(fr):
        return ('SAME' if (dec['state'] != 'OK') == (not len(fr)) else 'DIFFERENT'), None
    fr = fr.iloc[0]; gap = max(abs(float(dec[k]) - float(fr[k])) for k in NUM)
    return ('SAME' if (gap < 1e-9 and dec['side'] == int(fr.s) and dec['event'] == bool(fr.fifth)) else 'DIFFERENT'), gap


def nightly_rows(root, d):
    """The nightly rule's table over the frozen window ending at d (needs d's own bars in the store)."""
    a = max(pd.Timestamp(F.HIST_FROM), pd.Timestamp(d) - pd.Timedelta(days=F.WIN_DAYS)); return V.table(F.load_window(root, a, d), SPEC['clock'], SPEC['reading'])


def replay(root, d, source='store', full=None):
    """One stored session: the live path's decision (bars up to 09:58 only) against the nightly rule's row for d, the roll-rule contract
    against the nightly contract, and (scid) the live bars 09:29-09:58 against the nightly bars."""
    d = pd.Timestamp(d); S = store_day(root, d); out = dict(root=root, d=str(d.date()), source=source)
    if not len(S):
        return {**out, 'state': 'NO_STORE_DAY'}
    rule_c, prev, _ = front_today(root, d); out.update(store_contract=str(S.contract.iloc[0]), rule_contract=rule_c, contract_ok=bool(rule_c == str(S.contract.iloc[0])))
    raw = cut(S, d)
    if source == 'scid':
        sc, path = scid_day(root, d, out['store_contract'], et_ns(d, DECISION)); out['scid_file'] = bool(path)
        if not len(sc):
            return {**out, 'state': 'NO_SCID_BARS'}
        out['bars'] = bar_diff(S, sc, d); raw = cut(sc, d)
    dec = decide(join(history(root, d), raw), d, root); out['live'] = dec
    full = nightly_rows(root, d) if full is None else full; fr = full[full.trade_date == d]; state, gap = same_decision(dec, fr); out.update(state=state, nightly_has_row=bool(len(fr)))
    if gap is not None:
        out.update(nightly=dict(er=float(fr.er.iloc[0]), p=float(fr.p.iloc[0]), side=int(fr.s.iloc[0]), event=bool(fr.fifth.iloc[0]), adr=float(fr.adr.iloc[0])), max_gap=gap)
    return out


def parity(root, a, b, source='store'):
    lo = max(pd.Timestamp(F.HIST_FROM), pd.Timestamp(b) - pd.Timedelta(days=F.WIN_DAYS)); Bf = F.load_window(root, lo, b); full = V.table(Bf, SPEC['clock'], SPEC['reading'])
    days = [x for x in sorted(pd.to_datetime(Bf.trade_date.unique())) if pd.Timestamp(a) <= x <= pd.Timestamp(b)]; rows = [replay(root, x, source, full) for x in days]
    st = pd.Series([r['state'] for r in rows]).value_counts().to_dict(); bad = [r for r in rows if r['state'] == 'DIFFERENT' or r.get('contract_ok') is False or (r.get('bars') or {}).get('differing')]
    summ = dict(root=root, source=source, sessions=len(rows), states=st, with_decision=int(sum(r.get('live', {}).get('state') == 'OK' for r in rows)), events=int(sum(bool(r.get('live', {}).get('event')) for r in rows)),
                live_states=pd.Series([r.get('live', {}).get('state', r['state']) for r in rows]).value_counts().to_dict(), contract_mismatch=int(sum(r.get('contract_ok') is False for r in rows)),
                roll_days_checked=int(sum(1 for i, r in enumerate(rows) if i and r.get('store_contract') != rows[i - 1].get('store_contract'))),
                bar_mismatch_days=int(sum(bool((r.get('bars') or {}).get('differing')) for r in rows)), largest_gap=float(max([r.get('max_gap', 0.0) for r in rows] or [0.0])))
    return summ, bad


# ---------------------------------------------------------------- now
def prepare(root, d):
    """Everything that does not need today's bars: the history frame and today's contract. A dict with H / last / front, or a NO TRADE state."""
    import t5a_live as L   # first: it puts scripts/msm (store, sidecar) on the path
    H = history(root, d); prev = L.prev_trading_day(d); last = None if H is None else str(pd.Timestamp(H.trade_date.max()).date())
    if last is None or last < prev:
        return {'state': 'STALE_HISTORY', 'action': 'NO TRADE', 'why': f'the nightly bars end {last}; the previous trading day is {prev}'}
    front, cal_last, _ = front_today(root, d)
    if front is None or str(cal_last.date()) < prev:
        return {'state': 'STALE_HISTORY', 'action': 'NO TRADE', 'why': f'the roll calendar ends {cal_last}; the previous trading day is {prev}'}
    return {'H': H, 'last': last, 'front': front}


def now(root='NQ', at=None, save=False, prep=None, cross_check=True):
    import t5a_live as L   # first: it puts scripts/msm (store, sidecar) on the path
    import store
    t = at or datetime.datetime.now(store.ET); d = (t + datetime.timedelta(hours=6)).date().isoformat(); out = dict(root=root, trade_date=d, asked_at=t.strftime('%Y-%m-%d %H:%M:%S %Z'))
    if not store.trading_days(d, d):
        return {**out, 'state': 'NO_SESSION_TODAY', 'action': 'NO TRADE'}
    if (t - datetime.timedelta(seconds=SETTLE_S)).strftime('%H:%M:%S') < DECISION or t.date().isoformat() != d:
        return {**out, 'state': 'NOT_YET', 'action': 'NO TRADE', 'why': f'the reading exists from {DECISION} + {SETTLE_S} s New York time'}
    prep = prep or prepare(root, d)
    if 'state' in prep:
        return {**out, **prep}
    H, last, front = prep['H'], prep['last'], prep['front']
    raw, path = scid_day(root, d, front, et_ns(d, DECISION))
    if not len(raw):
        return {**out, 'state': 'NO_TICKS', 'action': 'NO TRADE', 'why': f'no live bars for {front} ({path})'}
    used = cut(raw, d); dec = decide(join(H, used), d, root); dec.update(asked_at=out['asked_at'], history_through=last, contract_roll_rule=front)
    if save:
        os.makedirs(SAVE, exist_ok=True); used.to_parquet(os.path.join(SAVE, f'live_{root}_{d}_bars.parquet')); dec['saved'] = os.path.join(SAVE, f'live_{root}_{d}.json')
        json.dump(dec, open(dec['saved'], 'w'), indent=1, default=str)
    if cross_check:
        try:
            dec['contract_app'] = L.contract_now_ro(d, root)      # cross-check only: the app's own front-contract lookup
        except Exception as e:                                     # the database being away must not stop a read-only reader
            dec['contract_app'] = f'unavailable ({type(e).__name__})'
    return dec


# ---------------------------------------------------------------- fire: one event row a session (register row 304)
EVENT_COLS = ('root', 'trade_date', 'fired_at', 'expires_at', 'state', 'action', 'dir', 'pctl', 'er', 'is_outer', 'adr20', 'barrier_pts', 'px_ref', 'stop_px', 'target_px', 'contract', 'rule_sha', 'why', 'detected_at')
MAX_WAIT_S = 180                                                          # started more than 3 minutes before 09:59:04 = not this run's job


def event_row(dec, d, detected_at):
    """The open_half_hour_events row for a decision dict (decision columns only; never an outcome). Levels only for a LONG / SHORT action."""
    ev = dec.get('state') == 'OK' and dec.get('action') in ('LONG', 'SHORT'); lv = dec.get('levels_from_ref_close') or {}; f = lambda k: None if dec.get(k) is None else float(dec[k])   # noqa: E731
    return dict(root=dec.get('root'), trade_date=str(pd.Timestamp(d).date()), fired_at=f'{pd.Timestamp(d).date()} {DECISION}', expires_at=f'{pd.Timestamp(d).date()} {EXIT_BY}',
                state=str(dec.get('state'))[:20], action=dec.get('action') if ev else 'NO TRADE', dir=int(dec['side']) if ev else None, pctl=f('p'), er=f('er'),
                is_outer=None if dec.get('outer') is None else bool(dec['outer']), adr20=f('adr'), barrier_pts=f('barrier_pts'), px_ref=f('ref_close'),
                stop_px=float(lv['stop']) if ev else None, target_px=float(lv['target']) if ev else None, contract=dec.get('contract') or dec.get('contract_roll_rule'),
                rule_sha=dec.get('rule_sha'), why=(str(dec['why'])[:300] if dec.get('why') else None), detected_at=detected_at)


def write_event(row, conn, table='open_half_hour_events'):
    """INSERT one event row; a second row for the same root and session is refused by the table (returns 0)."""
    with conn.cursor() as cur:
        cur.execute(f"INSERT INTO {table} ({', '.join(EVENT_COLS)}) VALUES ({', '.join(['%s'] * len(EVENT_COLS))}) ON CONFLICT (root, trade_date) DO NOTHING", [row[c] for c in EVENT_COLS])
        n = cur.rowcount
    conn.commit()
    return n


def fire(root='NQ', at=None, dry=False):
    """One session's event. Never raises: any failure becomes a NO TRADE row with state ERROR, so the order service sees a row either way."""
    import time
    import t5a_live as L  # noqa: F401   first: it puts scripts/msm (store, sidecar) on the path
    import store
    t0 = at or datetime.datetime.now(store.ET); d = (t0 + datetime.timedelta(hours=6)).date().isoformat(); timing = {}
    try:
        if not store.trading_days(d, d):
            dec = dict(root=root, trade_date=d, state='NO_SESSION_TODAY', action='NO TRADE')
        else:
            a = time.time(); prep = prepare(root, d); timing['prepare_s'] = round(time.time() - a, 2); wait = 0.0
            if at is None:
                go = datetime.datetime.fromisoformat(f'{d}T{DECISION}').replace(tzinfo=store.ET) + datetime.timedelta(seconds=SETTLE_S)
                wait = (go - datetime.datetime.now(store.ET)).total_seconds()
            if wait > MAX_WAIT_S:
                dec = dict(root=root, trade_date=d, state='NOT_YET', action='NO TRADE', why=f'started {wait:.0f} s before the decision time (more than {MAX_WAIT_S} s)')
            else:
                if wait > 0:
                    time.sleep(wait)
                a = time.time(); dec = now(root, at=at, save=not dry, prep=prep, cross_check=False); timing['decide_s'] = round(time.time() - a, 2); timing['waited_s'] = round(max(wait, 0.0), 1)
    except Exception as e:                                                # noqa: BLE001   fail closed, on the record
        dec = dict(root=root, trade_date=d, state='ERROR', action='NO TRADE', why=repr(e)[:300])
    dec.setdefault('root', root); row = event_row(dec, d, datetime.datetime.now(store.ET).replace(tzinfo=None, microsecond=0)); row['timing'] = timing
    if not dry:
        sys.path.insert(0, os.path.join(ROOT, 'scripts'))
        from ml_meta_labeling.db import get_connection
        conn = get_connection()
        try:
            row['written'] = write_event(row, conn)
        finally:
            conn.close()
    return row

def check(root, d):
    """A saved live decision for d (now --save) against that night's bars and the nightly rule. Readings only."""
    d = pd.Timestamp(d); day = str(d.date()); pj, pb = os.path.join(SAVE, f'live_{root}_{day}.json'), os.path.join(SAVE, f'live_{root}_{day}_bars.parquet'); out = dict(root=root, d=day)
    if not (os.path.exists(pj) and os.path.exists(pb)):
        return {**out, 'state': 'NO_SAVED_LIVE_RUN', 'why': f'{pj} not found: run `now --save` at 09:59:04 on the session morning'}
    S = store_day(root, d)
    if not len(S):
        return {**out, 'state': 'NO_STORE_DAY', 'why': 'the nightly bars do not hold this session yet'}
    dec = json.load(open(pj)); state, gap = same_decision(dec, (lambda t: t[t.trade_date == d])(nightly_rows(root, d)))
    return {**out, 'state': state, 'max_gap': gap, 'asked_at': dec.get('asked_at'), 'live': {k: dec.get(k) for k in ('state', 'p', 'side', 'event', 'action', 'contract', 'why')},
            'bars_live_vs_nightly': bar_diff(pd.read_parquet(pb), S, d), 'contract_ok': bool(dec.get('contract') in (None, str(S.contract.iloc[0])))}


# ---------------------------------------------------------------- selftest (synthetic only)
def selftest():
    import tempfile
    d = V.vsynth(80, 1).set_index('ts_utc'); days = sorted(pd.to_datetime(d.trade_date.unique())); day = days[-1]
    H = V.frame_from(d[d.trade_date < day]); T = d[d.trade_date == day]; full = V.table(V.frame_from(d), SPEC['clock'], SPEC['reading']); fr = full[full.trade_date == day].iloc[0]
    a, b = decide(join(H, cut(T, day)), day), decide(join(H, T), day)
    assert a['state'] == 'OK' and len(cut(T, day)) == 30 and cut(T, day).index.max() == pd.Timestamp(et_ns(day, '09:58:00'), tz='UTC')
    for x in (a, b):
        assert max(abs(x[k] - float(fr[k])) for k in NUM) < 1e-12 and x['side'] == int(fr.s) and x['event'] == bool(fr.fifth) and x['outer'] == bool(abs(fr.p - 0.5) >= F.OUTER)
    assert a['ref_close'] == float(T.close.iloc[29]) and abs(a['barrier_pts'] - SPEC['k'] * float(fr.adr)) < 1e-12
    assert decide(join(H, T.iloc[:29]), day)['state'] == 'NOT_YET'
    thin = T.copy(); thin[['volume', 'bid_volume', 'ask_volume']] = thin[['volume', 'bid_volume', 'ask_volume']] * 0.1
    assert decide(join(H, cut(thin, day)), day)['state'] == 'THIN_OPEN' and decide(join(None, cut(T, day)), day)['state'] == 'NO_READING'
    big = T.copy(); big[['open', 'high', 'low', 'close']] = big[['open', 'high', 'low', 'close']] * 100.0; assert decide(join(H, cut(big, day)), day)['state'] == 'BAD_PRICE'
    T2 = T.copy(); T2.iloc[29, T2.columns.get_loc('volume')] += 7; bd = bar_diff(T, T2, day); assert bar_diff(T, T, day)['differing'] == 0 and bd['differing'] == 1 and bd['max_diff']['volume'] == 7.0 and bd['first'] == bd['second'] == 30
    assert same_decision(a, full[full.trade_date == day]) == ('SAME', 0.0) and same_decision({**a, 'side': -a['side']}, full[full.trade_date == day])[0] == 'DIFFERENT'
    assert same_decision({'state': 'NOT_YET'}, full.iloc[:0]) == ('SAME', None) and same_decision({'state': 'NOT_YET'}, full[full.trade_date == day])[0] == 'DIFFERENT'
    print('S1 the live decision (bars up to 09:58 only) equals the nightly rule\'s row; later bars change nothing; no 09:58 bar -> NOT_YET; a tenth of the usual opening volume -> THIN_OPEN; prices 100 times too large -> BAD_PRICE; no history -> NO_READING; the bar and decision comparisons catch one changed volume and a flipped side')
    L1, S1 = levels(20000.13, 1, 159.475), levels(20000.13, -1, 159.475)
    assert L1 == dict(entry=20000.25, stop=19840.75, target=20159.75, usd_risk_1_mnq=318.95) and S1['stop'] == 20159.75 and S1['target'] == 19840.75, (L1, S1)
    ev = next(x for x in (decide(join(V.frame_from(d[d.trade_date < q]), cut(d[d.trade_date == q], q)), q) for q in days[::-1]) if x.get('event'))
    lv = ev['levels_from_ref_close']; assert (lv['target'] - lv['entry']) * ev['side'] > 0 > (lv['stop'] - lv['entry']) * ev['side'] and ev['action'] == ('LONG' if ev['side'] > 0 else 'SHORT')
    print('S2 stop and target sit a quarter of ADR20 either side of the entry, on the tick; a long has its stop below and its target above, a short the reverse')
    assert next_front('NQZ26', {'NQZ26': 100, 'NQH27': 250}, 'NQ') == 'NQH27' and next_front('NQZ26', {'NQZ26': 300, 'NQH27': 250}, 'NQ') == 'NQZ26'
    assert next_front('NQH27', {'NQZ26': 900, 'NQH27': 10}, 'NQ') == 'NQH27' and next_front('NQZ26', {}, 'NQ') == 'NQZ26' and next_front('NQZ26', {'NQZ26': 0, 'NQH27': 0}, 'NQ') == 'NQZ26'
    with tempfile.TemporaryDirectory() as tmp:
        prev = pd.Timestamp('2012-03-06')
        ts = pd.DatetimeIndex([pd.Timestamp(et_ns('2012-03-05', '17:59:00'), tz='UTC'), pd.Timestamp(et_ns('2012-03-05', '18:00:00'), tz='UTC'), pd.Timestamp(et_ns('2012-03-06', '16:59:00'), tz='UTC'), pd.Timestamp(et_ns('2012-03-06', '18:00:00'), tz='UTC')], name='ts_utc').as_unit('ms')
        for c, v in (('NQZ11', [9, 9, 9, 9]), ('NQH12', [1000, 5, 7, 1000]), ('NQM12', [1000, 20, 30, 1000])):
            pd.DataFrame({'volume': v}, index=ts).to_parquet(os.path.join(tmp, c + '.parquet'))
        pv = prior_volumes('NQ', prev, 'NQH12', tmp); assert pv == {'NQH12': 12, 'NQM12': 50}, pv
        assert next_front('NQH12', pv, 'NQ') == 'NQM12'
    print('S3 the roll latch for one session: the prior session\'s volume leader becomes the front only if it expires later; the session window is 18:00 to 18:00 New York time; an expired contract is ignored')
    sat, early = now('NQ', at=datetime.datetime(2026, 12, 5, 10, 5, tzinfo=__import__('zoneinfo').ZoneInfo(ET))), now('NQ', at=datetime.datetime(2026, 12, 7, 9, 58, 59, tzinfo=__import__('zoneinfo').ZoneInfo(ET)))
    assert sat['state'] == 'NO_SESSION_TODAY' and early['state'] == 'NOT_YET' and sat['action'] == early['action'] == 'NO TRADE', (sat, early)
    print('S4 gates: a Saturday -> NO_SESSION_TODAY; a session morning before 09:59:04 -> NOT_YET; both say NO TRADE')
    when = datetime.datetime(2026, 12, 7, 9, 59, 5); r1 = event_row(ev, ev['trade_date'], when); r0 = event_row(a if not a['event'] else {**a, 'event': False, 'action': 'NO TRADE'}, day, when); r9 = event_row(dict(root='NQ', state='ERROR', action='NO TRADE', why='x' * 500), day, when)
    assert r1['action'] in ('LONG', 'SHORT') and r1['dir'] == ev['side'] and r1['stop_px'] == ev['levels_from_ref_close']['stop'] and r1['target_px'] == ev['levels_from_ref_close']['target'] and r1['fired_at'].endswith('09:59:00') and r1['expires_at'].endswith('11:59:00')
    assert r0['action'] == 'NO TRADE' and r0['dir'] is None and r0['stop_px'] is None and r0['pctl'] is not None and r9['state'] == 'ERROR' and r9['action'] == 'NO TRADE' and len(r9['why']) == 300 and r9['pctl'] is None
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    from ml_meta_labeling.db import get_connection
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute('CREATE TEMP TABLE ohh_selftest (LIKE open_half_hour_events INCLUDING ALL) ON COMMIT DROP')
            cur.execute(f"INSERT INTO ohh_selftest ({', '.join(EVENT_COLS)}) VALUES ({', '.join(['%s'] * len(EVENT_COLS))}) ON CONFLICT (root, trade_date) DO NOTHING", [r1[c] for c in EVENT_COLS]); n1 = cur.rowcount
            cur.execute(f"INSERT INTO ohh_selftest ({', '.join(EVENT_COLS)}) VALUES ({', '.join(['%s'] * len(EVENT_COLS))}) ON CONFLICT (root, trade_date) DO NOTHING", [r1[c] for c in EVENT_COLS]); n2 = cur.rowcount
            cur.execute('SELECT action, dir, stop_px, link_status FROM ohh_selftest'); got = cur.fetchall()
        conn.rollback()
    finally:
        conn.close()
    assert (n1, n2) == (1, 0) and len(got) == 1 and got[0][0] == r1['action'] and got[0][1] == r1['dir'] and abs(got[0][2] - r1['stop_px']) < 1e-9 and got[0][3] is None, (n1, n2, got)
    print('S5 the event row: levels only for LONG / SHORT, NO TRADE and ERROR rows carry none; a second row for the same session is refused by the table (temp copy, rolled back)')
    print('selftest: 5/5 pass')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'replay', 'parity', 'now', 'check', 'fire']); ap.add_argument('day', nargs='?'); ap.add_argument('--save', action='store_true'); ap.add_argument('--at'); ap.add_argument('--dry', action='store_true')
    ap.add_argument('--root', default='NQ'); ap.add_argument('--source', default='store', choices=['store', 'scid']); ap.add_argument('--from', dest='a'); ap.add_argument('--to', dest='b')
    a = ap.parse_args()
    if a.stage == 'selftest':
        return selftest()
    if a.stage == 'replay':
        return print(json.dumps(replay(a.root, a.day, a.source), indent=1, default=str))
    if a.stage == 'parity':
        summ, bad = parity(a.root, a.a, a.b, a.source); print(json.dumps(summ, indent=1, default=str))
        for r in bad[:12]:
            print('NOT EQUAL:', json.dumps({k: r.get(k) for k in ('d', 'state', 'store_contract', 'rule_contract', 'bars', 'max_gap', 'nightly')} | {'live': {k: r.get('live', {}).get(k) for k in ('state', 'p', 'side', 'event', 'why')}}, default=str))
        return None
    if a.stage == 'check':
        return print(json.dumps(check(a.root, a.day), indent=1, default=str))
    if a.stage == 'fire':
        from zoneinfo import ZoneInfo
        at = datetime.datetime.fromisoformat(a.at).replace(tzinfo=ZoneInfo(ET)) if a.at else None
        return print(json.dumps(fire(a.root, at=at, dry=a.dry or bool(a.at)), default=str))      # a replayed clock never writes the live table
    print(json.dumps(now(a.root, save=a.save), indent=1, default=str))


if __name__ == '__main__':
    main()
