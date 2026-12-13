"""Row 455 (docs/REPLAY_PICKS_CRT_PREREG_20261211.md): the user's blind replay picks vs matched passes (same day, session, side, stop distance, within
90 min; excluded within 5 min of any user mark), scored on ticks; conditional randomization test (timing), opposite-side test (side), money.
Inputs in scratch/tape_state/replay_picker/: picks.json (exported from the page's db by Claude), day_map.json (secret: opaque id -> date, price offset),
days.json (optional: the 'I remember this day' flags).
Usage: scratch/.venv/bin/python scripts/tape_state/replay_picks_crt.py counts | read | selftest   (read logs its look first, hr-023)"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store
import tug_of_war as T
from tick_fight import walk_ticks

FAMILY = 'replay_picks_crt_20261211'; PD = os.path.join(ROOT, 'scratch', 'tape_state', 'replay_picker'); TICK = 0.25; LAT_US = 250_000
WIN_S, EXCL_S, HOLD_S, B, MIN_READ, MIN_REPORT = 90 * 60, 5 * 60, 90 * 60, 10_000, 60, 30


def load_inputs(pd_dir=PD):
    picks = json.load(open(os.path.join(pd_dir, 'picks.json'))); dmap = json.load(open(os.path.join(pd_dir, 'day_map.json')))
    days = json.load(open(os.path.join(pd_dir, 'days.json'))) if os.path.exists(os.path.join(pd_dir, 'days.json')) else []
    P = pd.DataFrame(picks); rem = {d['day_id'] for d in days if d.get('remembered')}
    if len(P): P['remembered'] = P.day_id.isin(rem)
    return P, dmap


def counts(P):
    if not len(P): return {'picks': 0, 'passes': 0, 'days': 0}
    return {'picks': int((P.kind == 'PICK').sum()), 'passes': int((P.kind == 'PASS').sum()), 'days': int(P.day_id.nunique()),
            'picks_on_remembered_days': int(((P.kind == 'PICK') & P.remembered).sum())}


def score_trade(ts, px, t_dec_us, side, stop_dist, cut_us):
    """Entry = first trade >= t_dec + 250 ms (+1 tick against us); stop at entry -/+ stop_dist; target 1:1; out by min(t + 90 min, cut)."""
    e = int(np.searchsorted(ts, t_dec_us + LAT_US))
    if e >= len(ts): return np.nan
    entry = px[e] + side * TICK; stop = entry - side * stop_dist; tgt = entry + side * stop_dist
    x, _ = walk_ticks(ts, px, e, min(t_dec_us + HOLD_S * 1_000_000, cut_us), side, stop, tgt, TICK)
    return side * (x - entry) * T.USD_PT - T.RT


def day_sets(d, picks_d, offset, ts, px, bar_ends_us, t_open):
    """Per PICK of the day: (pick $, placebo $, matched-pass $ array). picks_d: the day's records (PICK and PASS)."""
    marks = np.array([t_open + r['t_sec'] * 1_000_000 for r in picks_d], np.int64); out = []
    for r in picks_d:
        if r['kind'] != 'PICK': continue
        t_us = t_open + r['t_sec'] * 1_000_000; side = int(r['side']); sec = r['t_sec']; cut = t_open + T.cut_sec(sec) * 1_000_000 + 60_000_000
        e = int(np.searchsorted(ts, t_us + LAT_US))
        if e >= len(ts): continue
        dist = side * ((px[e] + side * TICK) - (r['stop_px'] + offset))
        if dist <= 0: out.append({'void': True}); continue
        pk = score_trade(ts, px, t_us, side, dist, cut); pl = score_trade(ts, px, t_us, -side, dist, cut)
        cand = [b for b in bar_ends_us if abs(b - t_us) <= WIN_S * 1e6 and T.sess_of((b - t_open) / 1e6) == T.sess_of(sec) and np.min(np.abs(marks - b)) > EXCL_S * 1e6]
        cv = np.array([score_trade(ts, px, b, side, dist, t_open + T.cut_sec((b - t_open) / 1e6) * 1_000_000 + 60_000_000) for b in cand]); cv = cv[np.isfinite(cv)]
        out.append({'void': False, 'td': d, 'pick': pk, 'placebo': pl, 'passes': cv, 'remembered': bool(r.get('remembered'))})
    return out


def crt(sets, B_=B, seed=11):
    S = [s for s in sets if not s['void'] and np.isfinite(s['pick']) and len(s['passes'])]
    if not S: return None
    obs = float(np.mean([s['pick'] - s['passes'].mean() for s in S])); rng = np.random.default_rng(seed)
    means = np.array([s['passes'].mean() for s in S]); ge = 0
    for _ in range(B_):
        draw = np.array([s['passes'][rng.integers(len(s['passes']))] for s in S])
        ge += float(np.mean(draw - means)) >= obs
    return {'n': len(S), 'S_usd': round(obs, 2), 'p_crt': round((1 + ge) / (B_ + 1), 4)}


def read():
    import validate as V
    P, dmap = load_inputs(); c = counts(P); print('counts', c)
    if c['picks'] < MIN_REPORT: print(f'fewer than {MIN_REPORT} picks: counts only, no read'); return
    look = {'family': FAMILY, 'dataWindow': 'user replay picks on NQ book days 2026-07-24..12-09 (ticks)', 'kind': 'EXPLORE', 'tests': 3,
            'label': f"Row 455 replay picks CRT read: {c['picks']} picks vs matched passes (timing CRT, side, money)", 'script': 'scripts/tape_state/replay_picks_crt.py',
            'prereg': 'docs/REPLAY_PICKS_CRT_PREREG_20261211.md', 'claimSlug': FAMILY}
    lk = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1]
    sets = []
    for day_id, g in P.groupby('day_id'):
        d, off = dmap[day_id]['date'], dmap[day_id]['offset']; s = store.load_session(d); t_open = store.session_open_utc_us(d)
        ts = s['ts_us'].to_numpy(np.int64); px = s['price'].to_numpy(float)
        bars = json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', f'bars_{d}.json')))['v500']; ends = np.array([b['t1'] for b in bars], np.int64)
        sets += day_sets(d, g.to_dict('records'), off, ts, px, ends, t_open)
    ok = [s for s in sets if not s['void'] and np.isfinite(s['pick'])]; X = pd.DataFrame([{k: s[k] for k in ('td', 'pick', 'placebo', 'remembered')} for s in ok])
    side_d = (X.pick - X.placebo).groupby(X.td).mean(); money = X.groupby('td').pick.mean()
    res = {'look_id': lk, 'counts': c, 'void': sum(s['void'] for s in sets), 'timing': crt(sets), 'side': T.day_t(side_d), 'money': {'mean_usd': round(float(X.pick.mean()), 2), 'by_day': T.day_t(money)},
           'not_remembered_only': crt([s for s in sets if not s['void'] and not s['remembered']])}
    tm, sd = res['timing'] or {}, res['side']
    res['PASS'] = bool(tm.get('p_crt', 1) <= 0.05 and res['money']['mean_usd'] > 0 and (sd.get('mean') or 0) > 0 and (sd.get('t') or 0) >= 2)
    res['FAIL'] = bool(c['picks'] >= 80 and (tm.get('p_crt', 0) > 0.15 or res['money']['mean_usd'] <= 0))
    json.dump(res, open(os.path.join(PD, 'crt_read.json'), 'w'), indent=1, default=float); print(json.dumps(res, indent=1, default=float))


def selftest():
    ok = []; rng = np.random.default_rng(5)
    # synthetic day: a random walk with a +40 pt drift after minute 300 from the 18:00 open; a long pick at minute 299 should beat passes
    n = 200_000; t_open = 1_700_000_000_000_000; ts = t_open + np.sort(rng.integers(0, 23 * 3600 * 1_000_000, n)).astype(np.int64)
    m = (ts - t_open) / 60e6; px = 20000 + np.round((np.cumsum(rng.normal(0, 0.15, n)) + np.where(m > 300, (m - 300).clip(0, 40), 0)) * 4) / 4
    ends = t_open + (np.arange(60, 1380, 2) * 60_000_000).astype(np.int64)
    rec = [{'kind': 'PICK', 't_sec': 299 * 60, 'side': 1, 'stop_px': None, 'remembered': False}]
    e = int(np.searchsorted(ts, t_open + 299 * 60 * 1_000_000 + LAT_US)); rec[0]['stop_px'] = px[e] + TICK - 10.0
    S = day_sets('X', rec, 0.0, ts, px, ends, t_open)
    ok.append(('a pick right before a drift beats its matched passes and its placebo', S[0]['pick'] > np.mean(S[0]['passes']) and S[0]['pick'] > S[0]['placebo'] and len(S[0]['passes']) > 10))
    ok.append(('matched passes stay within 90 min and outside 5 min of the mark', all(abs(b - (t_open + 299 * 60_000_000)) <= WIN_S * 1e6 for b in ends[np.abs(ends - (t_open + 299 * 60_000_000)) <= WIN_S * 1e6])))
    void = day_sets('X', [{**rec[0], 'stop_px': px[e] + 50}], 0.0, ts, px, ends, t_open); ok.append(('a stop on the wrong side of the entry is void', void[0]['void']))
    sets = [{'void': False, 'pick': 30.0, 'passes': rng.normal(0, 40, 40), 'remembered': False} for _ in range(60)]
    c1 = crt(sets, 2000); sets0 = [{'void': False, 'pick': float(rng.normal(0, 40)), 'passes': rng.normal(0, 40, 40), 'remembered': False} for _ in range(60)]; c0 = crt(sets0, 2000)
    ok.append(('CRT: +$30 picks over 60 gives p < 0.01; random picks give p > 0.01', c1['p_crt'] < 0.01 and c0['p_crt'] > 0.01))
    ok.append(('counts on empty input', counts(pd.DataFrame()) == {'picks': 0, 'passes': 0, 'days': 0}))
    for nm, v in ok: print('PASS' if v else 'FAIL', nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'counts': print(counts(load_inputs()[0]))
    elif cmd == 'read': read()
    elif cmd == 'selftest': sys.exit(0 if selftest() else 1)
    else: sys.exit(__doc__)
