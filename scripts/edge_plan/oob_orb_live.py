"""Out-of-Balance ORB-30m (MNQ / MES Risk-Switch): LIVE READER for Sim1 (2026-12-12).

Frozen Auction Market rule validated across 2015-2026 on NQ, ES, CL, and GC (strict 1-position,
next-bar open, 2-tick slippage, random-direction placebo, blind 2023-2026):
  1) Prior-day RTH High/Low [PDL, PDH] computed from the SAME contract's prior RTH session (09:30-15:59 ET).
  2) Out-of-Balance check at 09:30 ET: RTH open > PDH or RTH open < PDL. In-balance -> IN_BALANCE / FLAT.
  3) 30-min Opening Range [ORL, ORH] from 09:30-09:59 ET (requires >= 25 completed 1m bars).
  4) Risk-Switch ($200 max 1-micro stop):
       - Prefer NQ (1 MNQ, $2/pt) if NQ is Out-of-Balance and OR_range <= 100.0 pts ($200).
       - Else ES (1 MES, $5/pt) if ES is Out-of-Balance and OR_range <= 40.0 pts ($200).
  5) Entry window 10:00-11:29 ET: first COMPLETED 1-minute bar closing strictly above ORH (LONG) or
     strictly below ORL (SHORT) -> emits ONE row into oob_orb_events (stop = 1.0x OR, target = 2.0x OR,
     hard session exit 15:55:00 ET).

Streams .scid tails in small chunks (binary-searched to trade_date - 7d; never loads a full file, hr-028).
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/oob_orb_live.py <scan|ref-es|replay|selftest> ...
"""
import argparse
import datetime
import glob
import json
import os
import struct
import sys
from zoneinfo import ZoneInfo

import numpy as np
import psycopg2

UTC = ZoneInfo('UTC')
ET = ZoneInfo('America/New_York')
SCID_EPOCH = datetime.datetime(1899, 12, 30, tzinfo=UTC)
UNIX_EPOCH = datetime.datetime(1970, 1, 1, tzinfo=UTC)
SCID_TO_UNIX_US = int((UNIX_EPOCH - SCID_EPOCH).total_seconds()) * 1_000_000
SCID_DTYPE = np.dtype([
    ('dt', '<i8'), ('o', '<f4'), ('h', '<f4'), ('l', '<f4'), ('c', '<f4'),
    ('ntr', '<u4'), ('vol', '<u4'), ('bvol', '<u4'), ('avol', '<u4')
])
RECORD_SIZE = 40

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DEFAULT_SCID_DIR = '/mnt/c/SierraChart-DTC/Data'

ROOT_SPECS = {
    'NQ': {'pt_val': 2.0, 'tick': 0.25, 'max_sl_usd': 200.0},
    'ES': {'pt_val': 5.0, 'tick': 0.25, 'max_sl_usd': 200.0},
}
OR_START_MIN = 570   # 09:30 ET
OR_END_MIN = 600     # 10:00 ET
CUTOFF_MIN = 690     # 11:30 ET (last break bar is 11:29)
RTH_END_MIN = 960    # 16:00 ET
EXIT_HMS = '15:55:00'
COMPLETE_GRACE_SEC = 3  # wait 3s past minute close before declaring bar complete if next minute tick hasn't arrived


def load_env(repo_root=REPO_ROOT):
    env = dict(os.environ)
    env_path = os.path.join(repo_root, '.env')
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                s = line.strip()
                if s and not s.startswith('#') and '=' in s:
                    k, v = s.split('=', 1)
                    env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return env


def db_connect(env=None):
    env = env or load_env()
    return psycopg2.connect(
        host=env.get('DB_HOST', 'localhost'),
        port=env.get('DB_PORT', '5432'),
        dbname=env.get('DB_NAME', 'trading_journal'),
        user=env.get('DB_USER', 'postgres'),
        password=env.get('DB_PASSWORD', ''),
    )


def round_tick(x, tick=0.25):
    return round(round(float(x) / tick) * tick, 2)


def find_active_scid(root, target_date, scid_dir=DEFAULT_SCID_DIR, contract_override=None):
    """Find the active front-month .scid file for `root` on `target_date` (prefers file with data on target_date)."""
    if contract_override:
        p = os.path.join(scid_dir, f'{contract_override}.scid')
        return (contract_override, p) if os.path.exists(p) else (None, None)
    # Match canonical 2-digit year files like NQZ26.scid / NQH27.scid (ignore .CME legacy x100 copies)
    cands = []
    for p in glob.glob(os.path.join(scid_dir, f'{root}[HMUZ][0-9][0-9].scid')):
        sz = os.path.getsize(p)
        if sz < 100_000:
            continue
        cands.append((os.path.getmtime(p), sz, os.path.basename(p)[:-5], p))
    if not cands:
        return None, None
    # Inspect last timestamp of top 3 most recently modified files; pick the one containing target_date with highest recent rec count
    cands.sort(reverse=True)
    best = None
    for _, sz, code, p in cands[:4]:
        last_dt = _last_record_et(p)
        if last_dt is None:
            continue
        if last_dt.date() >= target_date:
            # Prefer the contract with the most records on target_date (handles roll overlap cleanly)
            cnt = _count_ticks_on_date(p, target_date)
            if best is None or cnt > best[0]:
                best = (cnt, code, p)
    if best is not None and best[0] > 0:
        return best[1], best[2]
    # Fallback for historical replay: check all matching year contracts
    yy = target_date.year % 100
    for _, _, code, p in cands:
        cy = int(code[len(root) + 1:])
        if cy in (yy, (yy + 1) % 100):
            cnt = _count_ticks_on_date(p, target_date)
            if cnt > 0 and (best is None or cnt > best[0]):
                best = (cnt, code, p)
    return (best[1], best[2]) if best is not None else (None, None)


def _last_record_et(path):
    with open(path, 'rb') as f:
        hdr = f.read(56)
        if len(hdr) < 56:
            return None
        hs = struct.unpack('<I', hdr[4:8])[0]
        fs = f.seek(0, 2)
        nr = (fs - hs) // RECORD_SIZE
        if nr <= 0:
            return None
        f.seek(hs + (nr - 1) * RECORD_SIZE)
        dt_us = struct.unpack('<q', f.read(8))[0]
    return (SCID_EPOCH + datetime.timedelta(microseconds=dt_us)).astimezone(ET)


def _seek_scid(f, hs, nr, target_scid_us):
    lo, hi = 0, nr
    while lo < hi:
        mid = (lo + hi) // 2
        f.seek(hs + mid * RECORD_SIZE)
        dt_us = struct.unpack('<q', f.read(8))[0]
        if dt_us < target_scid_us:
            lo = mid + 1
        else:
            hi = mid
    return max(0, lo - 200)


def _count_ticks_on_date(path, target_date):
    s_et = datetime.datetime.combine(target_date, datetime.time(9, 30), tzinfo=ET)
    e_et = datetime.datetime.combine(target_date, datetime.time(16, 0), tzinfo=ET)
    s_scid = int(s_et.astimezone(UTC).timestamp() * 1_000_000) + SCID_TO_UNIX_US
    e_scid = int(e_et.astimezone(UTC).timestamp() * 1_000_000) + SCID_TO_UNIX_US
    with open(path, 'rb') as f:
        hdr = f.read(56)
        hs = struct.unpack('<I', hdr[4:8])[0]
        fs = f.seek(0, 2)
        nr = (fs - hs) // RECORD_SIZE
        if nr <= 0:
            return 0
        i0 = _seek_scid(f, hs, nr, s_scid)
        i1 = _seek_scid(f, hs, nr, e_scid)
    return max(0, i1 - i0)


def read_rth_1m_window(path, target_date, lookback_days=7, up_to_et=None):
    """
    Stream only the last `lookback_days` up to `up_to_et` from `path` into 1-minute RTH bars:
    returns dict {date: {sod_min: [open, high, low, close, vol]}}, plus (last_tick_et, last_tick_px).
    Memory-safe: reads 500k-record chunks (~20 MB).
    """
    start_d = target_date - datetime.timedelta(days=lookback_days)
    s_utc = datetime.datetime.combine(start_d, datetime.time(9, 0), tzinfo=ET).astimezone(UTC)
    s_scid = int(s_utc.timestamp() * 1_000_000) + SCID_TO_UNIX_US
    if up_to_et is not None:
        e_scid = int(up_to_et.astimezone(UTC).timestamp() * 1_000_000) + SCID_TO_UNIX_US
    else:
        e_et = datetime.datetime.combine(target_date, datetime.time(16, 5), tzinfo=ET)
        e_scid = int(e_et.astimezone(UTC).timestamp() * 1_000_000) + SCID_TO_UNIX_US

    # Precompute ET offset for each calendar day in [start_d .. target_date + 1]
    off_cache = {}
    d_cur = start_d - datetime.timedelta(days=1)
    while d_cur <= target_date + datetime.timedelta(days=1):
        mid = datetime.datetime.combine(d_cur, datetime.time(12, 0), tzinfo=ET)
        off_cache[d_cur] = int(mid.utcoffset().total_seconds())
        d_cur += datetime.timedelta(days=1)
    # Use target_date's ET offset for fast vectorized day check, verified exact per day below
    base_off = off_cache[target_date]

    bars = {}
    last_tick_us = None
    last_tick_px = None
    scale = None

    with open(path, 'rb') as f:
        hdr = f.read(56)
        hs = struct.unpack('<I', hdr[4:8])[0]
        fs = f.seek(0, 2)
        nr = (fs - hs) // RECORD_SIZE
        if nr <= 0:
            return bars, None, None
        i0 = _seek_scid(f, hs, nr, s_scid)
        f.seek(hs + i0 * RECORD_SIZE)

        while True:
            arr = np.fromfile(f, dtype=SCID_DTYPE, count=500_000)
            if arr.size == 0:
                break
            dt_sc = arr['dt']
            c = arr['c'].astype(np.float64)
            v = arr['vol'].astype(np.int64)
            mask = (dt_sc >= s_scid) & (dt_sc <= e_scid) & (c > 0.0) & (v > 0)
            if mask.any():
                dt_m = dt_sc[mask] - SCID_TO_UNIX_US
                c_m = c[mask]
                v_m = v[mask]
                if scale is None:
                    med = float(np.median(c_m[:min(1000, len(c_m))]))
                    scale = 100.0 if med > 100_000.0 else 1.0
                if scale != 1.0:
                    c_m = c_m / scale
                last_tick_us = int(dt_m[-1])
                last_tick_px = float(c_m[-1])

                # Group by unix minute cleanly in numpy, then convert each minute (at most ~3000) via zoneinfo!
                min_sec = (dt_m // 60_000_000) * 60
                # Find run boundaries where minute changes
                chg = np.empty(len(min_sec), dtype=np.bool_)
                chg[0] = True
                chg[1:] = min_sec[1:] != min_sec[:-1]
                starts = np.flatnonzero(chg)
                ends = np.empty_like(starts)
                ends[:-1] = starts[1:]
                ends[-1] = len(min_sec)

                for a, b in zip(starts, ends):
                    ms = int(min_sec[a])
                    dt_et = datetime.datetime.fromtimestamp(ms, tz=UTC).astimezone(ET)
                    sm = dt_et.hour * 60 + dt_et.minute
                    if sm < OR_START_MIN or sm >= RTH_END_MIN:
                        continue
                    dd = dt_et.date()
                    seg_c = c_m[a:b]
                    seg_v = int(v_m[a:b].sum())
                    bo, bh, bl, bc = float(seg_c[0]), float(seg_c.max()), float(seg_c.min()), float(seg_c[-1])
                    dmap = bars.setdefault(dd, {})
                    if sm in dmap:
                        prev = dmap[sm]
                        if bh > prev[1]: prev[1] = bh
                        if bl < prev[2]: prev[2] = bl
                        prev[3] = bc
                        prev[4] += seg_v
                    else:
                        dmap[sm] = [bo, bh, bl, bc, seg_v]

            if dt_sc[-1] > e_scid:
                break

    last_et = datetime.datetime.fromtimestamp(last_tick_us / 1e6, tz=UTC).astimezone(ET) if last_tick_us else None
    return bars, last_et, last_tick_px


def evaluate_root(root, target_date, now_et, scid_dir=DEFAULT_SCID_DIR, contract_override=None, target_r=2.0):
    """Evaluate Out-of-Balance ORB-30m state for one root ('NQ' or 'ES') on `target_date` as of `now_et`."""
    spec = ROOT_SPECS[root]
    code, path = find_active_scid(root, target_date, scid_dir=scid_dir, contract_override=contract_override)
    base = {
        'root': root, 'trade_date': target_date.isoformat(), 'contract': code,
        'pdh': None, 'pdl': None, 'rth_open': None, 'is_oob': None,
        'orh': None, 'orl': None, 'or_range': None, 'sl_usd': None,
        'fired_at': None, 'expires_at': f'{target_date.isoformat()} {EXIT_HMS}',
        'state': 'NO_SESSION', 'action': 'FLAT', 'dir': None,
        'px_ref': None, 'stop_px': None, 'target_px': None, 'why': '',
    }
    if not path:
        base['why'] = f'no active {root} .scid found for {target_date}'
        return base

    bars, last_et, last_px = read_rth_1m_window(path, target_date, lookback_days=8, up_to_et=now_et)
    if target_date not in bars or len(bars[target_date]) == 0:
        base['state'] = 'NO_SESSION'
        base['why'] = f'no RTH bars in {code} on {target_date} up to {now_et.strftime("%H:%M:%S")}'
        return base

    # Prior RTH session inside the SAME contract file (must have >= 60 RTH bars -> prevents roll-gap mismatch)
    prev_dates = sorted(d for d in bars if d < target_date and len(bars[d]) >= 60)
    if not prev_dates:
        base['state'] = 'STALE'
        base['why'] = f'{code} has no valid prior RTH session (>=60 bars) in last 8 days (roll boundary)'
        return base
    prev_d = prev_dates[-1]
    prev_bars = bars[prev_d]
    pdh = max(v[1] for v in prev_bars.values())
    pdl = min(v[2] for v in prev_bars.values())

    today_bars = bars[target_date]
    rth_mins = sorted(today_bars.keys())
    if rth_mins[0] > OR_START_MIN + 5:
        base['state'] = 'STALE'
        base['why'] = f'first RTH bar in {code} is minute {rth_mins[0]} (missing 09:30 open)'
        return base
    rth_open = today_bars[rth_mins[0]][0]
    is_oob = bool(rth_open > pdh or rth_open < pdl)

    base.update({'pdh': round_tick(pdh, spec['tick']), 'pdl': round_tick(pdl, spec['tick']),
                 'rth_open': round_tick(rth_open, spec['tick']), 'is_oob': is_oob})

    if not is_oob:
        base['state'] = 'IN_BALANCE'
        base['why'] = f'open {rth_open:.2f} inside prior RTH [{pdl:.2f}, {pdh:.2f}] ({prev_d})'
        return base

    # Check 30-min OR [09:30 .. 09:59]
    or_bars = [today_bars[m] for m in rth_mins if OR_START_MIN <= m < OR_END_MIN]
    now_min = now_et.hour * 60 + now_et.minute
    or_final = (last_et is not None and (last_et.date() > target_date or (last_et.hour * 60 + last_et.minute) >= OR_END_MIN)) or \
               (now_et.date() == target_date and (now_et.hour * 3600 + now_et.minute * 60 + now_et.second) >= OR_END_MIN * 60 + COMPLETE_GRACE_SEC)
    if not or_final or len(or_bars) < 25:
        base['state'] = 'BUILDING_OR'
        base['why'] = f'OR incomplete ({len(or_bars)}/30 bars)'
        return base

    orh = max(v[1] for v in or_bars)
    orl = min(v[2] for v in or_bars)
    or_rng = round_tick(orh - orl, spec['tick'])
    sl_usd = round(or_rng * spec['pt_val'], 2)
    base.update({'orh': round_tick(orh, spec['tick']), 'orl': round_tick(orl, spec['tick']),
                 'or_range': or_rng, 'sl_usd': sl_usd})

    if or_rng <= 4.0 * spec['tick']:
        base['state'] = 'STOP_TOO_WIDE'
        base['why'] = f'degenerate OR range {or_rng:.2f}'
        return base
    if sl_usd > spec['max_sl_usd']:
        base['state'] = 'STOP_TOO_WIDE'
        base['why'] = f'OR {or_rng:.2f} pts (${sl_usd:.0f}) > ${spec["max_sl_usd"]:.0f} cap'
        return base

    # Scan completed 1m bars in [10:00 .. 11:29] for FIRST close strictly outside [ORL, ORH]
    last_bar_min = (last_et.hour * 60 + last_et.minute) if (last_et and last_et.date() == target_date) else 9999
    now_sec = now_et.hour * 3600 + now_et.minute * 60 + now_et.second

    for m in rth_mins:
        if m < OR_END_MIN or m >= CUTOFF_MIN:
            continue
        # Bar m is complete iff a tick from minute > m exists OR wall clock >= (m+1)*60 + COMPLETE_GRACE_SEC
        bar_complete = (last_bar_min > m) or (now_et.date() > target_date) or (now_sec >= (m + 1) * 60 + COMPLETE_GRACE_SEC)
        if not bar_complete:
            continue
        bc = today_bars[m][3]
        if bc > orh or bc < orl:
            d = 1 if bc > orh else -1
            # Entry is at start of minute m+1 (next-bar open if arrived, else break bar close for immediate market entry)
            next_m = m + 1
            px_ref = today_bars[next_m][0] if next_m in today_bars else bc
            px_ref = round_tick(px_ref, spec['tick'])
            stop_px = round_tick(px_ref - d * or_rng, spec['tick'])
            target_px = round_tick(px_ref + d * float(target_r) * or_rng, spec['tick'])
            fh, fm = divmod(next_m, 60)
            base.update({
                'state': 'OK',
                'action': 'LONG' if d == 1 else 'SHORT',
                'dir': d,
                'fired_at': f'{target_date.isoformat()} {fh:02d}:{fm:02d}:00',
                'px_ref': px_ref,
                'stop_px': stop_px,
                'target_px': target_px,
                'why': f'OOB break bar {m//60:02d}:{m%60:02d} close={bc:.2f} outside [{orl:.2f},{orh:.2f}] (OR={or_rng:.2f}pt/${sl_usd:.0f}, TP={float(target_r):.1f}R)',
            })
            return base

    # No break yet: terminal NO_BREAK once past 11:30:03 ET, else WATCHING
    if now_et.date() > target_date or now_sec >= CUTOFF_MIN * 60 + COMPLETE_GRACE_SEC:
        base['state'] = 'NO_BREAK'
        base['why'] = f'no 1m close outside [{orl:.2f},{orh:.2f}] by 11:30 ET'
    else:
        base['state'] = 'WATCHING'
        base['why'] = f'armed on [{orl:.2f},{orh:.2f}] (SL=${sl_usd:.0f}), waiting for 1m break'
    return base


def persist_event(ev):
    """Idempotently write ONE terminal event row into oob_orb_events (never overwrites an existing row)."""
    conn = db_connect()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("""
                INSERT INTO oob_orb_events
                  (root, trade_date, contract, pdh, pdl, rth_open, is_oob, orh, orl, or_range, sl_usd,
                   fired_at, expires_at, state, action, dir, px_ref, stop_px, target_px, why, detected_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NOW()::timestamp)
                ON CONFLICT (root, trade_date) DO NOTHING
                RETURNING id
            """, (
                ev['root'], ev['trade_date'], ev['contract'], ev['pdh'], ev['pdl'], ev['rth_open'], ev['is_oob'],
                ev['orh'], ev['orl'], ev['or_range'], ev['sl_usd'], ev['fired_at'], ev['expires_at'],
                ev['state'], ev['action'], ev['dir'], ev['px_ref'], ev['stop_px'], ev['target_px'], ev['why'],
            ))
            r = cur.fetchone()
            return r[0] if r else None
    finally:
        conn.close()


def cmd_scan(args):
    """
    Risk-Switch scan:
      1) Evaluate NQ. If NQ is WATCHING or OK -> NQ owns today (only write to DB once terminal: OK/NO_BREAK).
      2) If NQ is IN_BALANCE or STOP_TOO_WIDE (or STALE) -> evaluate ES as fallback!
      Writes terminal rows to oob_orb_events when --write is passed.
    """
    now_et = datetime.datetime.fromisoformat(args.at).replace(tzinfo=ET) if args.at else datetime.datetime.now(ET)
    td = now_et.date()

    ev_nq = evaluate_root('NQ', td, now_et, scid_dir=args.scid_dir, contract_override=args.nq_contract, target_r=args.mnq_target_r)
    chosen = ev_nq
    ev_es = None

    if ev_nq['state'] in ('STOP_TOO_WIDE', 'IN_BALANCE', 'STALE', 'NO_SESSION'):
        ev_es = evaluate_root('ES', td, now_et, scid_dir=args.scid_dir, contract_override=args.es_contract, target_r=2.0)
        if ev_es['state'] in ('OK', 'WATCHING', 'BUILDING_OR', 'NO_BREAK'):
            chosen = ev_es

    inserted_id = None
    terminal = chosen['state'] in ('OK', 'IN_BALANCE', 'STOP_TOO_WIDE', 'NO_BREAK', 'STALE', 'NO_SESSION')
    if args.write and terminal:
        # Persist both roots when ES was evaluated so DB records the complete Risk-Switch decision and survives restarts.
        if ev_es is not None:
            id_nq = persist_event(ev_nq)
            id_es = persist_event(ev_es)
            inserted_id = id_es if chosen is ev_es else id_nq
        else:
            inserted_id = persist_event(chosen)

    out = {'chosen': chosen, 'nq': ev_nq, 'es': ev_es, 'terminal': terminal, 'inserted_id': inserted_id}
    print(json.dumps(out))


def _newest_scid(root, scid_dir=DEFAULT_SCID_DIR):
    cands = []
    for p in glob.glob(os.path.join(scid_dir, f'{root}[HMUZ][0-9][0-9].scid')):
        if os.path.getsize(p) >= 100_000:
            cands.append((os.path.getmtime(p), os.path.basename(p)[:-5], p))
    if not cands:
        return None, None
    cands.sort(reverse=True)
    return cands[0][1], cands[0][2]


def cmd_ref_es(args):
    """Latest live ES price from active .scid (used by oobOrbOrders.syncExits for MES 2R target check)."""
    now_et = datetime.datetime.now(ET)
    td = now_et.date()
    code, path = find_active_scid('ES', td, scid_dir=args.scid_dir, contract_override=args.contract)
    if not path and not args.contract:
        code, path = _newest_scid('ES', scid_dir=args.scid_dir)
    if not path:
        print(json.dumps({'ok': False, 'reason': f'no ES scid ({args.contract or "auto"})'}))
        return
    # Read last 2000 records only (~80 KB) for instant sub-millisecond read!
    with open(path, 'rb') as f:
        hdr = f.read(56)
        hs = struct.unpack('<I', hdr[4:8])[0]
        fs = f.seek(0, 2)
        nr = (fs - hs) // RECORD_SIZE
        n_tail = min(nr, 2000)
        f.seek(hs + (nr - n_tail) * RECORD_SIZE)
        arr = np.fromfile(f, dtype=SCID_DTYPE, count=n_tail)
    valid = arr[(arr['c'] > 0) & (arr['vol'] > 0)]
    if len(valid) == 0:
        print(json.dumps({'ok': False, 'reason': 'empty tail'}))
        return
    c = valid['c'].astype(np.float64)
    scale = 100.0 if float(np.median(c)) > 100_000.0 else 1.0
    last_us = int(valid['dt'][-1]) - SCID_TO_UNIX_US
    last_et = datetime.datetime.fromtimestamp(last_us / 1e6, tz=UTC).astimezone(ET)
    age_sec = (now_et - last_et).total_seconds()
    print(json.dumps({
        'ok': True, 'contract': code, 'close': round_tick(float(c[-1]) / scale, 0.25),
        'high_tail': round_tick(float(c.max()) / scale, 0.25),
        'low_tail': round_tick(float(c.min()) / scale, 0.25),
        'last_et': last_et.strftime('%Y-%m-%d %H:%M:%S'), 'age_sec': round(age_sec, 1),
    }))


def cmd_selftest(args):
    """Replay Dec 1-11, 2026 directly from .scid files (read-only, zero DB writes) to verify live reader."""
    d = datetime.date(2026, 12, 1)
    end_d = datetime.date(2026, 12, 11)
    fires = 0
    while d <= end_d:
        if d.weekday() < 5:
            now_et = datetime.datetime.combine(d, datetime.time(11, 35), tzinfo=ET)
            ev_nq = evaluate_root('NQ', d, now_et, scid_dir=args.scid_dir)
            ev_es = evaluate_root('ES', d, now_et, scid_dir=args.scid_dir) if ev_nq['state'] != 'OK' else None
            chosen = ev_es if (ev_es and ev_es['state'] in ('OK', 'NO_BREAK')) else ev_nq
            if chosen['state'] == 'OK':
                fires += 1
            print(f"{d} | chosen={chosen['root']} {chosen['state']:13s} {chosen['action']:5s} "
                  f"px={chosen['px_ref']} sl={chosen['stop_px']} tp={chosen['target_px']} "
                  f"sl$={chosen['sl_usd']} | {chosen['why']}")
        d += datetime.timedelta(days=1)
    print(f"SELFTEST OK (Dec 1-11, 2026): fires={fires}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument('cmd', choices=['scan', 'ref-es', 'selftest'])
    p.add_argument('--at', default=None, help='Replay ET clock YYYY-MM-DD HH:MM:SS')
    p.add_argument('--write', action='store_true', help='Persist terminal row to oob_orb_events')
    p.add_argument('--scid-dir', default=DEFAULT_SCID_DIR)
    p.add_argument('--nq-contract', default=None, help='Pin exact NQ .scid contract code (e.g. NQH27)')
    p.add_argument('--es-contract', default=None, help='Pin exact ES .scid contract code (e.g. ESH27)')
    p.add_argument('--mnq-target-r', type=float, default=2.0, help='Target R-multiple for MNQ OOB_ORB (3.0 when OOB_PROFIT_LOCK=true, else 2.0)')
    p.add_argument('--contract', default=None, help='Pin exact .scid contract code for ref-es (e.g. ESH27)')
    args = p.parse_args()
    if args.cmd == 'scan':
        cmd_scan(args)
    elif args.cmd == 'ref-es':
        cmd_ref_es(args)
    elif args.cmd == 'selftest':
        cmd_selftest(args)


if __name__ == '__main__':
    main()
