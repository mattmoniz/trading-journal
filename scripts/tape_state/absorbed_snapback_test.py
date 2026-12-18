"""Exploratory test of the user's screenshot scenario (2026-12-16):
TapeLens absorbed bar (e.g. Sellers Absorbed / buyers held, st=-3) followed immediately by a big
opposing aggressive order (Delta Dynamics bubble via bubbles.orders) that snaps price back through
the absorbed bar's extreme — running over the defending absorber.

Reuses repo canonical functions (hr-022): states.classify, bubbles.orders, store.load_session,
validate.block_ci. Respects sealed window 2025-05-17..2026-06-14 (all depth days are post-sealed:
2026-07-24..2026-12-14). Logs EXPLORE look in research_looks BEFORE reading outcomes (hr-023).
Evaluates RTH and Globex separately (hr-002), MNQ $2/pt - $2 RT (hr-005), opposite-side placebo
(cv-029), realistic stop fill (cv-030), and an un-absorbed baseline control.

Usage:
  scratch/.venv/bin/python scripts/tape_state/absorbed_snapback_test.py --phase selftest
  scratch/.venv/bin/python scripts/tape_state/absorbed_snapback_test.py --phase run
"""
import os, sys, json, subprocess, datetime, argparse
import numpy as np
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))

import states, bubbles, store
from validate import block_ci

ET = ZoneInfo('America/New_York')
OUT = os.path.join(ROOT, 'scratch', 'tape_state')
SEALED = ('2025-05-17', '2026-06-14')
TICK = 0.25
PT_USD = 2.0
COMM_USD = 2.0
FAMILY = 'tapelens_absorbed_snapback_20261216'
W_BARS = 3
WIN_US = 180_000_000     # max 3 min after absorbed bar end to see the big opposing bubble
SNAP_US = 30_000_000     # max 30 s after bubble end to snap through absorbed bar extreme
DELAY_US = 250_000       # 250 ms reaction delay arm


def log_look(date_from, date_to, n_days):
    look = {
        'family': FAMILY,
        'dataWindow': f'NQ depth+ticks {date_from}..{date_to} ({n_days} post-sealed days, TapeLens v500)',
        'kind': 'EXPLORE',
        'tests': 8,
        'label': 'User screenshot test: TapeLens absorbed bar -> big opposing bubble / TOOK-PULLED immediate snap-back (RTH+Globex, vs placebo & un-absorbed baseline)',
        'script': 'scripts/tape_state/absorbed_snapback_test.py',
        'claimSlug': FAMILY,
    }
    r = subprocess.run(
        ['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    return r.stdout.strip().split('\n')[-1]


def et_min(us):
    t = datetime.datetime.fromtimestamp(us / 1e6, ET)
    return t.hour * 60 + t.minute


def session_of(us):
    m = et_min(us)
    if 575 <= m <= 945:
        return 'RTH'
    if m >= 18 * 60 or m <= 9 * 60 + 25:
        return 'GLOBEX'
    return None


def rth_cutoff_us(td):
    d = datetime.date.fromisoformat(td)
    return int(datetime.datetime(d.year, d.month, d.day, 15, 59, 59, tzinfo=ET).timestamp() * 1e6)


def walk_trade(ts, px, t_entry, t_exit, fill, stop, target, side):
    """Causal tick walk in [t_entry, t_exit]. Stop fills at worst of stop+slip or print (cv-030)."""
    a = int(np.searchsorted(ts, t_entry, 'left'))
    z = int(np.searchsorted(ts, t_exit, 'right'))
    if a >= z:
        return fill, 'NODATA'
    seg = px[a:z]
    if side < 0:
        sh = np.nonzero(seg >= stop)[0]
        th = np.nonzero(seg <= target)[0] if target is not None else np.empty(0, dtype=np.int64)
    else:
        sh = np.nonzero(seg <= stop)[0]
        th = np.nonzero(seg >= target)[0] if target is not None else np.empty(0, dtype=np.int64)
    si = int(sh[0]) if len(sh) else len(seg)
    ti = int(th[0]) if len(th) else len(seg)
    if si <= ti and si < len(seg):
        p = float(seg[si])
        ex = max(stop + TICK, p) if side < 0 else min(stop - TICK, p)
        return ex, 'STOP'
    if ti < si and ti < len(seg):
        return float(target), 'TARGET'
    return float(seg[-1]), 'TIME'


def forward_pts(ts, px, t_entry, fill, side, horizons_s=(60, 180, 300, 600, 900)):
    out = {}
    for h in horizons_s:
        idx = int(np.searchsorted(ts, t_entry + h * 1_000_000, 'right')) - 1
        if idx >= 0 and ts[idx] >= t_entry:
            out[h] = side * (float(px[idx]) - fill)
        else:
            out[h] = np.nan
    return out


def find_bubble_snap_events(day_bars, ts, px, ord_a1, ord_sd, ord_q, bub_min, mode, delay_us=0):
    """Find causal snap-back events on one day's v500 bars and ticks.
    mode='absorbed': bar i has st in {-3, +3}; side = -1 if st==-3 else +1.
    mode='baseline': bar i has st == 0; check both sides (first qualifying bubble+snap).
    Returns list of event dicts with strict post-snap entry_idx."""
    events = []
    n = len(day_bars)
    ord_t1 = ts[ord_a1]
    busy_until = -1
    for i, b in enumerate(day_bars):
        if b['t0'] <= busy_until or b.get('st') is None:
            continue
        st = b['st']
        if mode == 'absorbed':
            if st not in (-3, 3):
                continue
            want_sides = (-1,) if st == -3 else (1,)
        elif mode == 'baseline':
            if st != 0:
                continue
            want_sides = (-1, 1)
        else:
            raise ValueError(mode)

        t_start = b['t1']
        j_end = min(i + W_BARS, n - 1)
        t_end = min(day_bars[j_end]['t1'], t_start + WIN_US)
        if t_end <= t_start:
            continue

        o_lo = int(np.searchsorted(ord_t1, t_start, 'right'))
        o_hi = int(np.searchsorted(ord_t1, t_end, 'right'))
        if o_lo >= o_hi:
            continue

        l_abs = b['l'] / 4.0
        h_abs = b['h'] / 4.0
        abs_t_idx = int(np.searchsorted(ts, b['t0'], 'left'))

        found = None
        for oi in range(o_lo, o_hi):
            sd = int(ord_sd[oi])
            if sd not in want_sides or ord_q[oi] < bub_min:
                continue
            b_idx = int(ord_a1[oi])
            t_bub = int(ts[b_idx])
            s_lo = b_idx + 1
            s_hi = int(np.searchsorted(ts, t_bub + SNAP_US, 'right'))
            if s_lo >= s_hi:
                continue
            seg = px[s_lo:s_hi]
            hits = np.nonzero(seg < l_abs)[0] if sd < 0 else np.nonzero(seg > h_abs)[0]
            if len(hits) == 0:
                continue
            snap_idx = s_lo + int(hits[0])
            t_snap = int(ts[snap_idx])
            if delay_us > 0:
                ent_idx = int(np.searchsorted(ts, t_snap + delay_us, 'left'))
            else:
                ent_idx = snap_idx + 1
            if ent_idx >= len(ts):
                continue
            sess = session_of(int(ts[ent_idx]))
            if sess is None:
                continue
            # Structural stop: extreme from absorbed bar start through entry tick + 1 tick
            span = px[abs_t_idx:ent_idx + 1]
            stop = (float(span.max()) + TICK) if sd < 0 else (float(span.min()) - TICK)
            found = {
                'td': b['td'], 'sess': sess, 'side': sd, 'st': st,
                'refilled': b.get('refilled'), 'bub_sz': float(ord_q[oi]),
                't_abs_end': t_start, 't_bub': t_bub, 't_snap': t_snap,
                'ent_idx': ent_idx, 't_entry': int(ts[ent_idx]),
                'entry_px': float(px[ent_idx]), 'stop': stop,
                'l_abs': l_abs, 'h_abs': h_abs,
            }
            break
        if found is not None:
            events.append(found)
            busy_until = found['t_entry'] + 300_000_000   # 5 min cooldown to prevent stacked duplicates
    return events


def find_tapelens_bar_snap_events(day_bars, ts, px):
    """TapeLens-only snap-back: st == -3 (Sellers Absorbed) followed within 1..W_BARS by
    TOOK DOWN (-1) or PULLED DOWN (-2) closing below absorbed bar low (mirrored for st == +3)."""
    events = []
    n = len(day_bars)
    busy_until = -1
    for i, b in enumerate(day_bars):
        if b['t0'] <= busy_until or b.get('st') not in (-3, 3):
            continue
        side = -1 if b['st'] == -3 else 1
        l_abs, h_abs = b['l'] / 4.0, b['h'] / 4.0
        for k in range(1, W_BARS + 1):
            if i + k >= n:
                break
            bk = day_bars[i + k]
            if bk['t1'] - b['t1'] > WIN_US:
                break
            want_st = (-1, -2) if side < 0 else (1, 2)
            if bk.get('st') not in want_st:
                continue
            ck = bk['c'] / 4.0
            broke = (ck < l_abs) if side < 0 else (ck > h_abs)
            if not broke:
                continue
            ent_idx = int(np.searchsorted(ts, bk['t1'], 'right'))
            if ent_idx >= len(ts):
                continue
            sess = session_of(int(ts[ent_idx]))
            if sess is None:
                continue
            abs_t_idx = int(np.searchsorted(ts, b['t0'], 'left'))
            span = px[abs_t_idx:ent_idx + 1]
            stop = (float(span.max()) + TICK) if side < 0 else (float(span.min()) - TICK)
            events.append({
                'td': b['td'], 'sess': sess, 'side': side, 'st': b['st'],
                'snap_st': bk['st'], 'refilled': b.get('refilled'),
                'ent_idx': ent_idx, 't_entry': int(ts[ent_idx]),
                'entry_px': float(px[ent_idx]), 'stop': stop,
            })
            busy_until = int(ts[ent_idx]) + 300_000_000
            break
    return events


def eval_events(events_by_day, ticks_cache, days, exit_mode):
    trades = []
    for td in days:
        evs = events_by_day.get(td, [])
        if not evs:
            continue
        ts, px = ticks_cache[td]
        rth_cut = rth_cutoff_us(td)
        for ev in evs:
            side = ev['side']
            t_entry = ev['t_entry']
            fill = ev['entry_px'] + side * TICK
            stop = ev['stop']
            dist = side * (fill - stop)   # negative if stop is on wrong side
            risk = abs(fill - stop)
            if (side < 0 and fill >= stop) or (side > 0 and fill <= stop) or risk < TICK:
                continue
            if exit_mode == 'HOLD_5M':
                t_exit = t_entry + 300_000_000; tgt = None
            elif exit_mode == 'HOLD_15M':
                t_exit = t_entry + 900_000_000; tgt = None
            elif exit_mode == 'SYM_1R':
                t_exit = t_entry + 900_000_000; tgt = fill + side * risk
            elif exit_mode == 'BRK_2R':
                t_exit = t_entry + 1_800_000_000; tgt = fill + side * 2.0 * risk
            else:
                raise ValueError(exit_mode)
            if ev['sess'] == 'RTH':
                t_exit = min(t_exit, rth_cut)
                if t_exit <= t_entry:
                    continue

            ex, how = walk_trade(ts, px, t_entry, t_exit, fill, stop, tgt, side)
            # Same-path opposite-side placebo (cv-029)
            fill_o = ev['entry_px'] - side * TICK
            stop_o = fill_o + side * risk
            tgt_o = (fill_o - side * (risk if exit_mode == 'SYM_1R' else 2.0 * risk)) if tgt is not None else None
            ex_o, _ = walk_trade(ts, px, t_entry, t_exit, fill_o, stop_o, tgt_o, -side)

            pts = side * (ex - fill)
            pts_o = -side * (ex_o - fill_o)
            fwd = forward_pts(ts, px, t_entry, fill, side)
            trades.append({
                'td': td, 'sess': ev['sess'], 'side': side, 'how': how,
                'risk_pts': round(risk, 2),
                'pts': round(pts, 2), 'usd': round(pts * PT_USD - COMM_USD, 2),
                'usd_opp': round(pts_o * PT_USD - COMM_USD, 2),
                'fwd': fwd,
            })
    return trades


def summarize(trades, all_days):
    if not trades:
        return {'n': 0}
    usd = np.array([t['usd'] for t in trades])
    opp = np.array([t['usd_opp'] for t in trades])
    diff = usd - opp
    daily = {d: 0.0 for d in all_days}
    daily_diff = {d: 0.0 for d in all_days}
    for t in trades:
        if t['td'] in daily:
            daily[t['td']] += t['usd']
            daily_diff[t['td']] += (t['usd'] - t['usd_opp'])
    dv = np.array([daily[d] for d in all_days])
    dd = np.array([daily_diff[d] for d in all_days])
    ci_day = block_ci(dv, level=0.90, reps=1000, seed=1) if len(dv) >= 10 else [np.nan, np.nan]
    ci_diff = block_ci(dd, level=0.90, reps=1000, seed=2) if len(dd) >= 10 else [np.nan, np.nan]
    fwd_means = {}
    for h in (60, 180, 300, 600, 900):
        vals = np.array([t['fwd'][h] for t in trades], float)
        vals = vals[~np.isnan(vals)]
        fwd_means[f'{h}s'] = round(float(vals.mean()), 2) if len(vals) else None
    exits = {k: sum(1 for t in trades if t['how'] == k) for k in ('STOP', 'TARGET', 'TIME', 'NODATA')}
    return {
        'n': len(trades),
        'days_active': len({t['td'] for t in trades}),
        'win_pct': round(100.0 * float((usd > 0).mean()), 1),
        'usd_per_trade': round(float(usd.mean()), 2),
        'opp_per_trade': round(float(opp.mean()), 2),
        'diff_vs_opp': round(float(diff.mean()), 2),
        'median_usd': round(float(np.median(usd)), 2),
        'avg_risk_pts': round(float(np.mean([t['risk_pts'] for t in trades])), 2),
        'daily_ci90': [round(ci_day[0], 2), round(ci_day[1], 2)],
        'diff_daily_ci90': [round(ci_diff[0], 2), round(ci_diff[1], 2)],
        'exits': exits,
        'fwd_pts': fwd_means,
    }


def selftest():
    # Synthetic test: absorbed bar (st=-3, L=100.0, H=102.0) -> 80-lot sell bubble -> snap below 100.0 -> entry strictly AFTER snap tick
    t0 = int(datetime.datetime(2026, 8, 10, 10, 0, 0, tzinfo=ET).timestamp() * 1e6)
    bars = [
        {'td': '2026-08-10', 't0': t0, 't1': t0 + 5_000_000, 'l': 400, 'h': 408, 'c': 404, 'st': -3},
        {'td': '2026-08-10', 't0': t0 + 6_000_000, 't1': t0 + 20_000_000, 'l': 392, 'h': 406, 'c': 394, 'st': -1},
    ]
    ts = np.array([
        t0, t0 + 5_000_000, t0 + 7_000_000, t0 + 7_000_500,  # 80-lot sell bubble (40+40 within 0.5ms)
        t0 + 9_000_000, t0 + 10_000_000,                     # snap below 100.0 at t+9s (99.75), entry tick at t+10s (99.50)
        t0 + 11_000_000, t0 + 120_000_000,                   # drops to 95.00
    ], dtype=np.int64)
    px = np.array([101.0, 101.0, 100.5, 100.25, 99.75, 99.50, 98.0, 95.0], dtype=np.float64)
    sz = np.array([5, 5, 40, 40, 5, 5, 5, 5], dtype=np.float64)
    sd = np.array([-1, 1, -1, -1, -1, -1, -1, -1], dtype=np.int64)
    _, a1, osd, oq, _ = bubbles.orders(ts, px, sz, sd)
    evs = find_bubble_snap_events(bars, ts, px, a1, osd, oq, bub_min=70, mode='absorbed', delay_us=0)
    assert len(evs) == 1, f'expected 1 event, got {len(evs)}'
    assert evs[0]['t_snap'] == t0 + 9_000_000 and evs[0]['t_entry'] == t0 + 10_000_000
    assert evs[0]['entry_px'] == 99.50 and evs[0]['stop'] == 101.25
    # Verify stop-fill slippage on adverse gap
    ex, how = walk_trade(np.array([t0 + 10_000_000, t0 + 11_000_000]), np.array([99.5, 102.0]),
                         t0 + 10_000_000, t0 + 60_000_000, 99.25, 101.25, None, -1)
    assert how == 'STOP' and ex == 102.0, f'bad stop fill: {ex}, {how}'
    print('SELFTEST PASS (all causality, bubble-chain, snap-entry, stop-slip checks passed)')


def run():
    dates = sorted(f[5:15] for f in os.listdir(OUT) if f.startswith('bars_') and f.endswith('.json'))
    assert all(not (SEALED[0] <= d <= SEALED[1]) for d in dates), 'sealed date in bars!'
    shown = dates[states.D_DAYS:]
    look_id = log_look(shown[0], shown[-1], len(shown))
    print(f'LOGGED LOOK: {look_id} ({shown[0]}..{shown[-1]}, {len(shown)} days)', flush=True)

    data = states.load(dates, [])
    v500 = states.classify(data['v500'], 'v500')
    by_day = {}
    for b in v500:
        if b['td'] in shown:
            by_day.setdefault(b['td'], []).append(b)

    # Preload ticks and 1ms orders per day; compute causal rolling p99.5 order size (>=10 lots)
    ticks_cache = {}
    orders_cache = {}
    day_ord_sizes = {}
    for d in dates:
        s = store.load_session(d)
        if s is None:
            continue
        ts = s['ts_us'].to_numpy(np.int64)
        px = s['price'].to_numpy(np.float64)
        sz = s['size'].to_numpy(np.float64)
        sd = s['side'].to_numpy(np.int64)
        _, a1, osd, oq, _ = bubbles.orders(ts, px, sz, sd)
        day_ord_sizes[d] = oq[oq >= 10]
        if d in shown:
            ticks_cache[d] = (ts, px)
            orders_cache[d] = (a1, osd, oq)

    # Causal rolling p99.5 threshold from prior 10 days (hr-003)
    roll_thr = {}
    for idx, d in enumerate(dates):
        if d not in shown:
            continue
        prev = [day_ord_sizes[dates[k]] for k in range(max(0, idx - 10), idx) if dates[k] in day_ord_sizes and len(day_ord_sizes[dates[k]])]
        roll_thr[d] = float(np.quantile(np.concatenate(prev), 0.995)) if prev else 70.0
    print(f'Causal rolling p99.5 order size (>=10 lot orders): median={np.median(list(roll_thr.values())):.1f} '
          f'min={min(roll_thr.values()):.1f} max={max(roll_thr.values()):.1f}', flush=True)

    arm_events = {
        'A1_abs_bub70_snap': {},
        'A2_abs_bub30_snap': {},
        'A3_abs_roll995_snap': {},
        'A4_abs_bub30_delay250ms': {},
        'A5_abs_tapelens_took_pulled': {},
        'B1_base_bub70_snap': {},
        'B2_base_bub30_snap': {},
    }
    for d in shown:
        if d not in ticks_cache or d not in by_day:
            continue
        bars_d = by_day[d]
        ts, px = ticks_cache[d]
        a1, osd, oq = orders_cache[d]
        arm_events['A1_abs_bub70_snap'][d] = find_bubble_snap_events(bars_d, ts, px, a1, osd, oq, 70, 'absorbed', 0)
        arm_events['A2_abs_bub30_snap'][d] = find_bubble_snap_events(bars_d, ts, px, a1, osd, oq, 30, 'absorbed', 0)
        arm_events['A3_abs_roll995_snap'][d] = find_bubble_snap_events(bars_d, ts, px, a1, osd, oq, roll_thr[d], 'absorbed', 0)
        arm_events['A4_abs_bub30_delay250ms'][d] = find_bubble_snap_events(bars_d, ts, px, a1, osd, oq, 30, 'absorbed', DELAY_US)
        arm_events['A5_abs_tapelens_took_pulled'][d] = find_tapelens_bar_snap_events(bars_d, ts, px)
        arm_events['B1_base_bub70_snap'][d] = find_bubble_snap_events(bars_d, ts, px, a1, osd, oq, 70, 'baseline', 0)
        arm_events['B2_base_bub30_snap'][d] = find_bubble_snap_events(bars_d, ts, px, a1, osd, oq, 30, 'baseline', 0)

    report = {'look_id': look_id, 'dates': [shown[0], shown[-1]], 'n_days': len(shown), 'results': {}}
    for arm, ev_map in arm_events.items():
        report['results'][arm] = {}
        for sess in ('RTH', 'GLOBEX'):
            sess_map = {d: [e for e in evs if e['sess'] == sess] for d, evs in ev_map.items()}
            report['results'][arm][sess] = {}
            for em in ('HOLD_5M', 'HOLD_15M', 'SYM_1R', 'BRK_2R'):
                tr = eval_events(sess_map, ticks_cache, shown, em)
                s = summarize(tr, shown)
                report['results'][arm][sess][em] = s
                if em in ('HOLD_5M', 'SYM_1R', 'BRK_2R'):
                    print(f'{arm:28s} | {sess:6s} | {em:8s} | N={s["n"]:4d} | '
                          f'WR={s.get("win_pct",0):5.1f}% | $/tr={s.get("usd_per_trade",0):+6.2f} '
                          f'(opp {s.get("opp_per_trade",0):+6.2f}, diff {s.get("diff_vs_opp",0):+6.2f}) | '
                          f'risk={s.get("avg_risk_pts",0):5.2f} | fwd5m={s.get("fwd_pts",{}).get("300s")}', flush=True)

    out_path = os.path.join(OUT, 'absorbed_snapback_20261216.json')
    with open(out_path, 'w') as f:
        json.dump(report, f, indent=2)
    print(f'\nWrote {out_path}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', required=True, choices=['selftest', 'run'])
    a = ap.parse_args()
    if a.phase == 'selftest':
        selftest()
    else:
        run()
