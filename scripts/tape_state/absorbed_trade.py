"""Register row 439: TapeLens absorbed bars as a trade. FROZEN prereg docs/TAPELENS_ABSORBED_TRADE_PREREG_20261210.md (read it; this script implements it).
Classifies every replayed day 2026-07-10..2026-12-09 with the TapeLens rules (states.classify, one continuous chain), then walks each trade on the tick
store: entry = first trade after the event bar (1 tick worse), stop 1 tick beyond the event bar's far extreme (fill 1 tick worse or the print if worse,
cv-030), exit = last trade of the Nth bar after the event bar, or 15:59:59 ET for RTH arms. One position at a time per arm. MNQ $2/pt, $2 round trip.
Logs the look (research_looks) BEFORE reading any outcome (hr-023). Writes scratch/tape_state/absorbed_trade.json.
Usage: scratch/.venv/bin/python scripts/tape_state/absorbed_trade.py"""
import os, sys, json, subprocess, datetime
import numpy as np
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import states, store
from validate import block_ci
ET = ZoneInfo('America/New_York'); OUT = os.path.join(ROOT, 'scratch', 'tape_state')
TICK = 0.25; PT_USD = 2.0; COMM_USD = 2.0
BASE_FROM, TEST_FROM, TEST_TO, EXPL_FROM, EXPL_TO = '2026-07-10', '2026-07-24', '2026-11-20', '2026-11-23', '2026-12-09'
FAMILY = 'tapelens_absorbed_trade_20261210'


def log_look():
    look = {'family': FAMILY, 'dataWindow': f'NQ depth {TEST_FROM}..{TEST_TO} (test, first read) + {EXPL_FROM}..{EXPL_TO} (explore)', 'kind': 'EXPLORE', 'tests': 5,
            'label': 'Row 439 TapeLens absorbed-bar trade: arm A verdict + B/C/D/E reported (prereg docs/TAPELENS_ABSORBED_TRADE_PREREG_20261210.md)',
            'script': 'scripts/tape_state/absorbed_trade.py', 'prereg': 'docs/TAPELENS_ABSORBED_TRADE_PREREG_20261210.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def et_min(us):
    t = datetime.datetime.fromtimestamp(us / 1e6, ET); return t.hour * 60 + t.minute


def big(b): return (b.get('MovePct') or 0) >= 80 and b.get('eff', 0) >= 0.5
def heavy(b): return (b.get('AggPct') or 0) >= 80 and not big(b) and b.get('dfrac', 0) != 0


ARMS = {   # name: (event filter, side(b) -> +1 long / -1 short, bars to hold, session)
    'A_rth_defender_10': (lambda b: abs(b['st']) == 3, lambda b: -1 if b['dfrac'] > 0 else 1, 10, 'RTH'),
    'B_rth_heavy_not_absorbed_10': (lambda b: heavy(b) and abs(b['st']) != 3, lambda b: -1 if b['dfrac'] > 0 else 1, 10, 'RTH'),
    'C_rth_defender_20': (lambda b: abs(b['st']) == 3, lambda b: -1 if b['dfrac'] > 0 else 1, 20, 'RTH'),
    'E_globex_aggressor_10': (lambda b: heavy(b), lambda b: 1 if b['dfrac'] > 0 else -1, 10, 'GLOBEX'),
}


def in_session(b, sess):
    m = et_min(b['t0'])
    if sess == 'RTH': return 575 <= m <= 945                     # 09:35 .. 15:45 start
    return m >= 18 * 60 or m <= 9 * 60 + 25                       # 18:00 .. 09:25 start


def walk(ticks, t_from, t_to, entry, stop, side):
    """Exit price walking trades in [t_from, t_to]: stop first, else the last trade at or before t_to."""
    ts, px = ticks
    a = np.searchsorted(ts, t_from, 'left'); z = np.searchsorted(ts, t_to, 'right')
    seg = px[a:z]
    if len(seg) == 0: return entry, 'NODATA'
    hit = np.nonzero(seg >= stop)[0] if side < 0 else np.nonzero(seg <= stop)[0]
    if len(hit):
        p = seg[hit[0]]
        return (max(stop + TICK, p) if side < 0 else min(stop - TICK, p)), 'STOP'
    return seg[-1], 'TIME'


def run_arm(bars, name, ticks_by_td):
    filt, sidef, hold, sess = ARMS[name]
    trades = []; busy_until = -1
    for i, b in enumerate(bars):
        if b['t0'] <= busy_until or b.get('st') is None or 'dfrac' not in b: continue
        if not in_session(b, sess) or not filt(b): continue
        if i + 1 >= len(bars) or bars[i + 1]['td'] != b['td']: continue
        td = b['td']; side = sidef(b)
        j = min(i + hold, len(bars) - 1)
        while bars[j]['td'] != td: j -= 1
        if j <= i: continue
        t_entry = bars[i + 1]['t0']; t_exit = bars[j]['t1']
        if sess == 'RTH':
            d = datetime.date.fromisoformat(td); cut = int(datetime.datetime(d.year, d.month, d.day, 15, 59, 59, tzinfo=ET).timestamp() * 1e6)
            t_exit = min(t_exit, cut)
        entry_px = bars[i + 1]['o'] / 4; fill = entry_px + side * TICK
        stop = (b['h'] / 4 + TICK) if side < 0 else (b['l'] / 4 - TICK)
        if (side < 0 and fill >= stop) or (side > 0 and fill <= stop): continue
        ticks = ticks_by_td(td)
        ex, how = walk(ticks, t_entry, t_exit, fill, stop, side)
        # the placebo needs the OTHER side with the same stop distance on the same path
        dist = abs(fill - stop); fill_o = entry_px - side * TICK; stop_o = fill_o + side * dist
        ex_o, _ = walk(ticks, t_entry, t_exit, fill_o, stop_o, -side)
        pts = side * (ex - fill); pts_o = -side * (ex_o - fill_o)
        trades.append({'td': td, 't': t_entry, 'side': side, 'pts': round(pts, 2), 'usd': round(pts * PT_USD - COMM_USD, 2), 'how': how,
                       'usd_other_side': round(pts_o * PT_USD - COMM_USD, 2), 'stop_pts': round(dist, 2), 'refilled': b.get('refilled'), 'st': b['st']})
        busy_until = t_exit
    return trades


def summarize(trades, days, seed=0):
    if not trades: return {'n': 0}
    usd = np.array([t['usd'] for t in trades]); daily = {d: 0.0 for d in days}
    for t in trades:
        if t['td'] in daily: daily[t['td']] += t['usd']
    dv = np.array([daily[d] for d in days])
    rng = np.random.default_rng(seed); own = np.array([t['usd'] for t in trades]); oth = np.array([t['usd_other_side'] for t in trades])
    draws = np.array([np.where(rng.random(len(own)) < 0.5, own, oth).mean() for _ in range(1000)])
    hows = {h: sum(1 for t in trades if t['how'] == h) for h in ('STOP', 'TIME', 'NODATA')}
    return {'n': len(trades), 'days': len(days), 'days_with_trades': len({t['td'] for t in trades}), 'usd_per_trade': round(float(usd.mean()), 2),
            'median_usd': round(float(np.median(usd)), 2), 'win_pct': round(100 * float((usd > 0).mean()), 1), 'gross_pts_per_trade': round(float(np.mean([t['pts'] for t in trades])), 2),
            'avg_stop_pts': round(float(np.mean([t['stop_pts'] for t in trades])), 2), 'exits': hows, 'total_usd': round(float(usd.sum()), 0),
            'daily_mean_usd': round(float(dv.mean()), 2), 'daily_ci90': [round(v, 2) for v in block_ci(dv)],
            'placebo_beats_pct': round(100 * float((usd.mean() > draws).mean()), 1), 'placebo_mean_usd': round(float(draws.mean()), 2),
            'days_positive': sum(1 for d in days if daily[d] > 0), 'days_negative': sum(1 for d in days if daily[d] < 0)}


def dry_run():
    """Mechanics check on the EXPLORE days only: trade counts and stop sizes, NO P&L / exits printed (reads no outcome; cv-111)."""
    days = store.trading_days('2026-11-09', EXPL_TO)
    bars = states.classify(states.load(days, [])['v500'], 'v500')
    cache = {}
    def tk(td):
        if td not in cache: s = store.load_session(td); cache[td] = (s['ts_us'].to_numpy(), s['price'].to_numpy())
        return cache[td]
    for name in ARMS:
        tr = [t for t in run_arm(bars, name, tk) if t['td'] >= EXPL_FROM]
        print(f'{name:30s} trades {len(tr):4d} days {len({t["td"] for t in tr})} avg stop pts {np.mean([t["stop_pts"] for t in tr]) if tr else 0:.2f} sides {sum(t["side"] for t in tr)}')


def main():
    if '--dry-run' in sys.argv: return dry_run()
    all_days = store.trading_days(BASE_FROM, EXPL_TO)
    missing = [d for d in all_days if not os.path.exists(os.path.join(OUT, f'bars_{d}.json'))]
    if missing: raise SystemExit(f'replay missing for {missing}')
    look_id = log_look()                                    # BEFORE any outcome is read
    data = states.load(all_days, [])
    bars = states.classify(data['v500'], 'v500')
    cache = {}
    def ticks_by_td(td):
        if td not in cache:
            if len(cache) > 3: cache.clear()
            s = store.load_session(td); cache[td] = (s['ts_us'].to_numpy(), s['price'].to_numpy())
        return cache[td]
    test_days = [d for d in all_days if TEST_FROM <= d <= TEST_TO]; expl_days = [d for d in all_days if EXPL_FROM <= d <= EXPL_TO]
    res = {'look_id': look_id, 'prereg': 'docs/TAPELENS_ABSORBED_TRADE_PREREG_20261210.md', 'arms': {}}
    for name in ARMS:
        tr = run_arm(bars, name, ticks_by_td)
        res['arms'][name] = {'TEST': summarize([t for t in tr if t['td'] in set(test_days)], test_days),
                             'EXPLORE': summarize([t for t in tr if t['td'] in set(expl_days)], expl_days)}
        if name == 'A_rth_defender_10':
            for flag, lab in ((True, 'D_refilled_yes'), (False, 'D_refilled_no')):
                sub = [t for t in tr if t['refilled'] is flag]
                res['arms'][lab] = {'TEST': summarize([t for t in sub if t['td'] in set(test_days)], test_days)}
            res['trades_A'] = tr
    A = res['arms']['A_rth_defender_10']['TEST']
    res['verdict_A'] = 'PASS' if (A.get('n', 0) and A['usd_per_trade'] > 0 and A['daily_ci90'][0] > 0 and A['placebo_beats_pct'] >= 90) else 'NOT SHOWN'
    json.dump(res, open(os.path.join(OUT, 'absorbed_trade.json'), 'w'), indent=1, default=str)
    print('look', look_id, 'verdict A:', res['verdict_A'])
    for k, v in res['arms'].items():
        for w, s in v.items(): print(f'{k:30s} {w:8s} {s}')


if __name__ == '__main__':
    main()
