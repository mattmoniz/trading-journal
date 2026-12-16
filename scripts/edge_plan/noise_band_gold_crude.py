#!/usr/bin/env python3
"""Row 510 (docs/NOISE_BAND_GOLD_CRUDE_PREREG_20261213.md): the published whole-day trend rule of scripts/edge_plan/noise_band_momentum.py (row 500), unchanged, on 1 MGC and 1 MCL in
New York pit hours (gold 08:20-13:30 ET, crude 09:00-14:30 ET). Only the session clock changes; band, VWAP, walk, daily dollars and stats are THAT module's functions, loaded as a
PRIVATE COPY per market (its clock constants are module globals read at call time, so a shared copy would leak one market's clock into the other).
Stages: selftest (synthetic only) | counts (no signed outcome) | run (discovery 2011-03-01..2018-12-31, logs its look first) | confirm (2019-01-01..2025-05-16, only PASS / LEAN markets).
Causal: price at a check = close of the bar that STARTS one minute earlier (cv-118); fills at the open of the check's bar; day d's bands use days before d only. Nothing after 2025-05-16 is read."""
import importlib.util
import json
import math
import os
import subprocess
import sys
import warnings

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import validate as QV  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
FAMILY = CLAIM = 'noise_band_gold_crude_20261213'
PREREG, SCRIPT = 'docs/NOISE_BAND_GOLD_CRUDE_PREREG_20261213.md', 'scripts/edge_plan/noise_band_gold_crude.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_gold_crude')
STITCHED = os.path.join(ROOT, 'scratch', 'stat_model')
CUT = pd.Timestamp('2025-05-16')
DISC, DISC_HALF = ('2011-03-01', '2018-12-31'), '2015-01-01'
CONF_LOAD, CONF_FROM, CONF_HALF = ('2018-10-01', '2025-05-16'), '2019-01-01', '2022-03-01'
MK = {'GC': dict(micro='MGC', m0=500, nb=310, tick=0.10, checks=list(range(540, 781, 30))),      # 08:20..13:30; checks 09:00 .. 13:00
      'CL': dict(micro='MCL', m0=540, nb=330, tick=0.01, checks=list(range(570, 841, 30)))}      # 09:00..14:30; checks 09:30 .. 14:00


def checks_for(m0, nb):
    """The plan's one rule: every clock half hour at least 30 minutes after the open and at least 30 minutes before the close."""
    return [t for t in range(m0, m0 + nb + 1) if t % 30 == 0 and m0 + 30 <= t <= m0 + nb - 30]


def min_bars_for(nb): return math.ceil(0.97 * nb)


def new_module(root=None):
    """A private copy of the row-500 module (own globals). With a root its clock constants are set to that market's pit session; without, the original defaults."""
    s = importlib.util.spec_from_file_location(f'nb_{root or "default"}', os.path.join(HERE, 'noise_band_momentum.py')); M = importlib.util.module_from_spec(s); s.loader.exec_module(M)
    if root:
        c = MK[root]; M.M0, M.NB, M.CHECKS, M.MIN_BARS = c['m0'], c['nb'], list(c['checks']), min_bars_for(c['nb'])
    return M


_SB = []


def spec(root):
    """Dollars a point and round-trip cost from the gold / crude study's own stage_ab.spec (MGC 3.60, MCL 3.00); ladder = [cost, 6, 9]."""
    if not _SB:
        s = importlib.util.spec_from_file_location('stage_ab', os.path.join(ROOT, 'scripts', 'gold_crude', 'stage_ab.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); _SB.append(m)
    sp = _SB[0].spec(root); assert abs(sp['tick'] - MK[root]['tick']) < 1e-12
    return dict(usd=float(sp['usd']), cost=float(sp['cost']), ladder=[float(x) for x in sp['levels']])


def frame(d, tick):
    """Pure: stitched rows (index = bar START) -> ns, et (start minute of the day in New York), trade_date, contract, prices in INTEGER ticks (cv-142), volume."""
    ts = pd.DatetimeIndex(d.index); ts = (ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')).as_unit('ns')      # cv-135
    et = ts.tz_convert('America/New_York'); tk = lambda c: np.rint(np.asarray(d[c], float) / tick).astype(np.int64)
    B = pd.DataFrame({'ns': ts.asi8, 'et': np.asarray(et.hour * 60 + et.minute), 'trade_date': pd.to_datetime(d.trade_date).to_numpy(), 'contract': d.contract.to_numpy(),
                      'open': tk('open'), 'high': tk('high'), 'low': tk('low'), 'close': tk('close'), 'volume': np.asarray(d.volume, float)})
    B = B.sort_values('ns', kind='stable').reset_index(drop=True)
    assert B.ns.is_unique and bool((B.high >= B.low).all()) and bool((B.high >= B.open).all()) and bool((B.low <= B.close).all())
    return B


def load_bars(root, lo, hi):
    """Bars of trade dates lo..hi as a frame; sessions the roll file marks thin-front or without front bars are dropped (roll days stay). Refuses anything after 2025-05-16."""
    a, b = pd.Timestamp(lo), pd.Timestamp(hi); assert b <= CUT and a <= b, f'refused: nothing after {CUT.date()} is read (asked {lo}..{hi})'
    d = pd.read_parquet(os.path.join(STITCHED, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date'],
                        filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert len(d) and td.min() >= a and td.max() <= CUT, 'data outside the allowed window'
    cal = pd.read_parquet(os.path.join(STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front', 'front_has_bars'], filters=[('trade_date', '<=', CUT)])
    bad = set(pd.to_datetime(cal.trade_date[cal.thin_front.astype(bool) | ~cal.front_has_bars.astype(bool)])); B = frame(d, MK[root]['tick']); drop = B.trade_date.isin(bad)
    return B[~drop].reset_index(drop=True), int(B[drop].trade_date.nunique())


def window_mask(days, start):
    """Sessions that count in a statistic: day >= start (None keeps all). The confirm window loads earlier days only as warm-up for sigma."""
    days = pd.DatetimeIndex(days); return np.ones(len(days), bool) if start is None else np.asarray(days >= pd.Timestamp(start))


def prepare(root, lo, hi, half, keep_from=None):
    """(private module, grid, features with ok restricted to counted days, spec, keep mask, roll-dropped sessions). M.trades / M.daily read F['ok'], so the filter reaches every number."""
    M = new_module(root); M.HALF = half; B, ndrop = load_bars(root, lo, hi); g = M.grid(B, MK[root]['tick']); F = M.features(g); keep = window_mask(g['days'], keep_from); F['ok'] = F['ok'] & keep
    return M, g, F, spec(root), keep, ndrop


def trades(M, g, F):
    """M.trades with the exit minute of a 'close' exit corrected (the module hard-wires 960 = 16:00): it is the pit session's own end."""
    T = M.trades(g, F); T.loc[T.why == 'close', 'exit_min'] = M.M0 + M.NB; return T


# ---- controls (plan section 6): pure functions of (M, g, F, sp) ----
def shuffle_p(side, R, reps=2000, seed=7):
    """p = (1 + #shuffles whose mean points >= observed) / (reps + 1); sides permuted across sessions, R = hold-to-close move per session. Returns (p, observed mean points)."""
    side, R = np.asarray(side, float), np.asarray(R, float); rng = np.random.default_rng(seed); obs = float((side * R).mean()); eps = 1e-9 * (1.0 + abs(obs))
    cnt = sum(float((rng.permutation(side) * R).mean()) >= obs - eps for _ in range(reps)); return (1 + cnt) / (reps + 1), obs


def side_shuffle(M, g, F, T, sp, reps=2000, seed=7):
    """First entry of each traded session held to the session close with no exit rule; sides then shuffled across those sessions."""
    if not len(T): return dict(n=0, mean_net_usd_trade=None, p=None)
    f = T.sort_values(['day', 'entry_min'], kind='stable').groupby('day', sort=True).first(); di = g['days'].get_indexer(f.index); assert (di >= 0).all()
    R = F['final'][di] - f.entry.to_numpy(); side = f.side.to_numpy(); p, obs = shuffle_p(side, R, reps, seed)
    return dict(n=int(len(f)), mean_pts=obs, mean_net_usd_trade=obs * sp['usd'] - sp['cost'], p=float(p))


def always_side(M, g, F, side):
    """Every tested session: enter at the first check at the open of its bar; later checks exit at that bar's open if the rule's own exit fires (long: price < max(UB, VWAP);
    short: price > min(LB, VWAP)); never re-enter; still open after the last check -> exit at the session close. Returns (points per tested session, exit check or -1)."""
    idx = np.flatnonzero(F['ok']); pts, xk = np.zeros(len(idx)), np.full(len(idx), -1)
    for j, d in enumerate(idx):
        ent, xpx = F['ex'][d, 0], F['final'][d]
        for k in range(1, len(M.CHECKS)):
            p, ub, lb, vw = F['price'][d, k], F['UB'][d, k], F['LB'][d, k], F['vwap'][d, k]
            if (p < max(ub, vw)) if side > 0 else (p > min(lb, vw)): xpx, xk[j] = F['ex'][d, k], k; break
        pts[j] = side * (xpx - ent)
    return pts, xk


def always_mean(M, g, F, sp, side):
    pts, xk = always_side(M, g, F, side); return dict(mean_net_usd_session=float((pts * sp['usd'] - sp['cost']).mean()), held_to_close=float((xk < 0).mean()), n=int(len(pts)))


def flat_features(M, F):
    """F with every check's band built from the session's MEAN sigma instead of the clock-shaped one (no clock shape): reference levels are recovered from check 0."""
    with np.errstate(invalid='ignore', divide='ignore'), warnings.catch_warnings():
        warnings.simplefilter('ignore'); s0 = F['sigma'][:, 0]; hi_ref, lo_ref = F['UB'][:, 0] / (1 + M.VM * s0), F['LB'][:, 0] / (1 - M.VM * s0); sig = np.nanmean(F['sigma'], axis=1)
    G = dict(F); one = np.ones((1, F['UB'].shape[1])); G['UB'] = hi_ref[:, None] * (1 + M.VM * sig[:, None]) * one; G['LB'] = lo_ref[:, None] * (1 - M.VM * sig[:, None]) * one; return G


def flat_band(M, g, F, sp):
    G = flat_features(M, F); T2 = trades(M, g, G); net = M.daily(g, G, T2, sp); return dict(mean_net_usd_session=float(net.mean()), trades=int(len(T2)), n=int(len(net)))


# ---- described only (plan section 7) ----
def last30(M, g, F, sp, mask):
    """Last 30 minutes before the session end, signed by the move from yesterday's close (same contract) to 30 minutes before the end. Entry = open of the bar that starts 30 min
    before the end (fallback: forward-filled close of the bar before); ref price = forward-filled close of bar NB-31; day move 0 skipped. Returns (summary, gross dollars by day)."""
    NB, C = M.NB, pd.DataFrame(g['close']).ffill(axis=1).to_numpy(); O = g['open']; lc = C[:, -1]; pc = np.r_[np.nan, lc[:-1]]; pc = np.where(np.r_[False, g['contract'][1:] == g['contract'][:-1]], pc, np.nan)
    entry = np.where(np.isfinite(O[:, NB - 30]), O[:, NB - 30], C[:, NB - 31]); dm, last = C[:, NB - 31] - pc, F['final'] - entry
    use = np.asarray(mask) & np.isfinite(dm) & np.isfinite(last) & (dm != 0); gross = pd.Series((np.sign(dm) * last * sp['usd'])[use], index=g['days'][use]); x = gross.to_numpy()
    if len(x) < 10: return dict(n=int(len(x))), gross
    h = gross.index < pd.Timestamp(M.HALF); t = QV.hac_mean_test(x)
    return dict(n=int(len(x)), mean_gross_usd=float(x.mean()), t=t['t'], p_one=t['p_one'], halves=[float(x[h].mean()), float(x[~h].mean())], mean_net_usd=float(x.mean() - sp['cost']), cost_usd=sp['cost']), gross


def described(M, g, F, T, net, days, sp):
    n = len(net); tot = float(net.sum()); top = math.ceil(0.01 * n); ps = lambda v: [int(len(v)), float(v.mean()) if len(v) else None]
    gross = T.pts.groupby(T.day).sum().reindex(days).fillna(0.0); A = pd.Series(M.adr20(g, F), index=g['days']).reindex(days); ra = (gross / A).dropna()
    return dict(by_exit={k: ps(v) for k, v in T.groupby('why').pts}, by_entry_check={str(k): ps(v) for k, v in T.groupby('entry_min').pts}, long_pts=ps(T.pts[T.side > 0]), short_pts=ps(T.pts[T.side < 0]),
                best1pct_share_of_total=float(np.sort(net.to_numpy())[::-1][:top].sum() / tot) if tot > 0 else None, best1pct_n=top,
                mean_adr20_units_session=float(ra.mean()) if len(ra) else None, adr20_t=QV.hac_mean_test(ra.to_numpy())['t'] if len(ra) >= 10 else None)


def measure(M, g, F, sp, keep):
    days = g['days'][F['ok']]; T = trades(M, g, F); net = M.daily(g, F, T, sp); r = M.stats(net.to_numpy(), days)
    lad = {f'{c:g}': float(M.daily(g, F, T, sp, c).mean()) for c in sp['ladder']}
    r.update(cost_usd=sp['cost'], trades=int(len(T)), ladder_mean_session=lad, mean_at_6=lad['6'], **described(M, g, F, T, net, days, sp))
    r['controls'] = dict(side_shuffle=side_shuffle(M, g, F, T, sp), always_long=always_mean(M, g, F, sp, 1), always_short=always_mean(M, g, F, sp, -1), flat_band=flat_band(M, g, F, sp))
    r['last30'] = last30(M, g, F, sp, F['usable'] & keep)[0]; return r, T, net


def verdict(r, holm_p):
    """Plan section 5 (+ section 6 gates): PASS needs Holm p <= .10, mean > 0, both halves > 0, 6-dollar mean > 0, shuffle p <= .10, rule above both always-long and always-short."""
    c = r['controls']; both = all(h > 0 for h in r['halves']); sh = c['side_shuffle']['p']
    beats = r['mean'] > c['always_long']['mean_net_usd_session'] and r['mean'] > c['always_short']['mean_net_usd_session']
    if holm_p <= 0.10 and r['mean'] > 0 and both and r['mean_at_6'] > 0 and sh is not None and sh <= 0.10 and beats: return 'PASS'
    return 'LEAN' if (r['p_one'] <= 0.10 and r['mean'] > 0 and both) else 'NOT SHOWN'


def show(root, r):
    c = r['controls']
    print(f"\n== {root} ({MK[root]['micro']})  verdict {r.get('verdict', '-')} ==")
    print(f"sessions {r['n_days']}  trades {r['trades']}  mean ${r['mean']:.2f}/session (cost {r['cost_usd']})  t {r['t']:.2f}  p1 {r['p_one']:.3f}  holm {r.get('holm_p')}  halves {[round(h, 2) for h in r['halves']]}")
    print(f"mean at 3.6/6/9 cost {json.dumps(r['ladder_mean_session'])}  worst {r['worst_day']:.0f}  maxDD {r['max_drawdown']:.0f}  best1% share {r['best1pct_share_of_total']}")
    print(f"controls: shuffle {json.dumps(c['side_shuffle'])}\n  long {json.dumps(c['always_long'])}\n  short {json.dumps(c['always_short'])}\n  flat band {json.dumps(c['flat_band'])}")
    print(f"by exit {json.dumps(r['by_exit'])}\nlong {r['long_pts']} short {r['short_pts']}  last30 {json.dumps(r['last30'])}")


def counts():
    """No signed outcome: sessions, tested, trades a session, share of sessions with a trade, long share, hold, cost, sd of a session's dollars, what the test finds 80% of the time."""
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in MK:
        M, g, F, sp, keep, ndrop = prepare(root, *DISC, DISC_HALF); T = trades(M, g, F); days = g['days'][F['ok']]; net = M.daily(g, F, T, sp); ns = len(g['days'])
        res[root] = dict(sessions=ns, usable=int(F['usable'].sum()), tested=int(len(days)), first=str(days.min().date()), last=str(days.max().date()), trades=int(len(T)), trades_per_tested_session=round(len(T) / len(days), 2),
                         share_sessions_with_trade=round(float(T.day.nunique() / len(days)), 3), long_share=round(float((T.side > 0).mean()), 3), median_hold_min=float((T.exit_min - T.entry_min).median()), cost_usd=sp['cost'],
                         sd_session_usd=round(float(net.std()), 1), finds_80pct_usd_session=round(float(2.49 * net.std() / np.sqrt(len(days))), 2), median_abs_trade_pts=round(float(T.pts.abs().median()), 3),
                         share_grid_not_usable=round(1 - float(F['usable'].sum()) / ns, 3), roll_file_dropped_sessions=ndrop)
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def log_look(window, tests, label, mk):
    """Log the look BEFORE any price is read (same call as noise_band_momentum.run); a failure stops the stage."""
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=tests, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref='noise band gold crude 20261213', label=label))],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        log_look(f'{DISC[0]}..{DISC[1]} GC and CL 1-minute bars, pit hours; nothing later', 2, 'Row 510: the published noise-band trend rule unchanged on 1 MGC and 1 MCL in pit hours, discovery: mean net dollars a session, 2 counted one-sided tests', mk)
    res = dict(look=int(open(mk).read().strip()))
    for root in MK:
        M, g, F, sp, keep, ndrop = prepare(root, *DISC, DISC_HALF); res[root], T, net = measure(M, g, F, sp, keep); res[root]['roll_file_dropped_sessions'] = ndrop
        T.to_parquet(os.path.join(OUT, f'trades_{root}.parquet')); net.rename('net').to_frame().to_parquet(os.path.join(OUT, f'daily_{root}.parquet'))
    hp = QV.holm([res[k]['p_one'] for k in MK])
    for root, p in zip(MK, hp): res[root]['holm_p'] = float(p); res[root]['verdict'] = verdict(res[root], float(p))
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for root in MK: show(root, res[root])
    print(json.dumps(res, indent=1, default=str))


def confirm():
    rp, cp = os.path.join(OUT, 'result.json'), os.path.join(OUT, 'confirm.json'); assert os.path.exists(rp), 'run first'; assert not os.path.exists(cp), 'already confirmed'
    res = json.load(open(rp)); send = [k for k in MK if isinstance(res.get(k), dict) and res[k].get('verdict') in ('PASS', 'LEAN')]; assert send, 'no market read PASS or LEAN: nothing to confirm'
    mk = os.path.join(OUT, 'look_confirm.txt')
    if not os.path.exists(mk):
        log_look(f"{CONF_FROM}..{CONF_LOAD[1]} {' and '.join(send)} 1-minute bars, pit hours; nothing later", len(send), f"Row 510 confirm: same code, {' and '.join(send)}, mean net dollars a session, {len(send)} counted one-sided tests", mk)
    out = dict(look=int(open(mk).read().strip()), sent=send)
    for root in send:
        M, g, F, sp, keep, ndrop = prepare(root, *CONF_LOAD, CONF_HALF, keep_from=CONF_FROM); out[root], T, net = measure(M, g, F, sp, keep); days = g['days'][F['ok']]
        assert days.min() >= pd.Timestamp(CONF_FROM) and days.max() <= CUT
        if root == 'CL':
            m = ~((days >= pd.Timestamp('2020-03-01')) & (days <= pd.Timestamp('2020-05-31'))); out[root]['mean_excl_2020_03_to_05'] = float(net.to_numpy()[m].mean()); out[root]['n_excl_2020_03_to_05'] = int(m.sum())
        T.to_parquet(os.path.join(OUT, f'confirm_trades_{root}.parquet')); net.rename('net').to_frame().to_parquet(os.path.join(OUT, f'confirm_daily_{root}.parquet'))
    hp = QV.holm([out[k]['p_one'] for k in send])
    for root, p in zip(send, hp): r = out[root]; r['holm_p'] = float(p); r['verdict'] = 'CONFIRMED' if (r['mean'] > 0 and p <= 0.10 and r['mean_at_6'] > 0) else 'NOT CONFIRMED'
    json.dump(out, open(cp, 'w'), indent=1, default=str)
    for root in send: show(root, out[root])
    print(json.dumps(out, indent=1, default=str))


# ---- selftest: synthetic data only ----
KEYS = ('open', 'high', 'low', 'close', 'volume')


def synth_grid(M, paths):
    """A grid from per-day minute close paths (length M.NB) and its features."""
    nd = len(paths); A = {k: np.full((nd, M.NB), np.nan) for k in KEYS}
    for d, p in enumerate(paths):
        for k, v in zip(KEYS, M.synth_day(p)): A[k][d] = v
    g = dict(days=pd.bdate_range('2020-01-02', periods=nd), contract=np.array(['X'] * nd), nbars=np.full(nd, M.NB), **A); return g, M.features(g)


def oneway_paths(M, nd=60, start=20, every=3, px=1000.0):
    """Flat days, then a one-way day every `every` days, alternating up / down with growing size (day `start` is up; sigma there is exactly 0)."""
    out, i = [], 0
    for d in range(nd):
        if d >= start and (d - start) % every == 0: path = px + (1 if i % 2 == 0 else -1) * (300.0 + 10 * i) * np.linspace(0, 1, M.NB); i += 1
        else: path = np.full(M.NB, px)
        out.append(path); px = path[-1]
    return out


def noise_paths(M, nd=40, seed=4):
    rng = np.random.default_rng(seed); px, out = 1000.0, []
    for d in range(nd): path = px + np.cumsum(rng.normal(0, 2.0, M.NB)); out.append(path); px = path[-1]
    return out


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    Ms = {r: new_module(r) for r in MK}; sp = dict(usd=10.0, cost=3.6, ladder=[3.6, 6.0, 9.0])
    for r, M in Ms.items():
        chk(f'{r}: checks follow the plan rule and equal the frozen list; MIN_BARS = ceil(0.97 NB)', checks_for(MK[r]['m0'], MK[r]['nb']) == MK[r]['checks'] == M.CHECKS and M.MIN_BARS == {'GC': 301, 'CL': 321}[r])
    chk('frozen lists: gold 09:00..13:00 (9), crude 09:30..14:00 (10)', MK['GC']['checks'] == list(range(540, 781, 30)) and len(MK['GC']['checks']) == 9 and MK['CL']['checks'] == list(range(570, 841, 30)) and len(MK['CL']['checks']) == 10)
    D = new_module(); chk('private copies do not share constants (gold 310, crude 330, fresh original 390 / 570)', Ms['GC'].NB == 310 and Ms['CL'].NB == 330 and D.NB == 390 and D.M0 == 570 and Ms['GC'].M0 == 500 and Ms['CL'].M0 == 540)
    for r, M in Ms.items():
        g, F = synth_grid(M, noise_paths(M)); good = True
        for k, c in enumerate(M.CHECKS): good &= bool(np.array_equal(F['price'][:, k], g['close'][:, c - M.M0 - 1]) and np.array_equal(F['ex'][:, k], g['open'][:, c - M.M0]))
        chk(f'{r}: price at check k = close of bar CHECKS[k]-M0-1; fill = open of bar CHECKS[k]-M0 (all checks)', good)
        g, F = synth_grid(M, oneway_paths(M)); w = M.walk(F, 20); T = trades(M, g, F); t20 = T[T.day == g['days'][20]]
        chk(f'{r}: one-way up day = one long from the first check held to the close; exit_min = {M.M0 + M.NB}', len(w) == 1 and w[0][0] == 1 and w[0][1] == 0 and w[0][5] == 'close' and len(t20) == 1 and int(t20.exit_min.iloc[0]) == M.M0 + M.NB)
    M = Ms['GC']; B = frame(pd.DataFrame({'contract': ['A'], 'open': np.float32(1812.3), 'high': np.float32(1812.7), 'low': np.float32(1812.1), 'close': np.float32(1812.5), 'volume': [3.0], 'trade_date': pd.to_datetime(['2024-01-10'])},
                                         index=pd.DatetimeIndex(['2024-01-10 13:20'])), 0.10); chk('float32 price off the tick grid snaps to the integer tick', B.open[0] == 18123 and B.high[0] == 18127 and B.low[0] == 18121 and B.close[0] == 18125)
    for tag, ts in (('EST', '2024-01-10 13:20'), ('EDT', '2024-07-10 12:20')):
        B = frame(pd.DataFrame({'contract': ['A'], 'open': [1.0], 'high': [1.0], 'low': [1.0], 'close': [1.0], 'volume': [1.0], 'trade_date': pd.to_datetime([ts[:10]])}, index=pd.DatetimeIndex([ts], tz='UTC')), 0.10)
        chk(f'bar-frame builder: 08:20 New York ({tag}) -> et = 500', int(B.et[0]) == 500)
    g, F = synth_grid(M, oneway_paths(M)); T = trades(M, g, F); sh = side_shuffle(M, g, F, T, sp); chk('side shuffle: every session a one-way day with the right side -> p near 1/2001', sh['n'] >= 10 and sh['p'] <= 0.01)
    rng = np.random.default_rng(1); Rr = rng.normal(0, 5, 200); chk('side shuffle: random sides -> p not small', shuffle_p(rng.choice([-1, 1], 200), Rr)[0] > 0.10)
    idx = list(np.flatnonzero(F['ok'])); pl, xl = always_side(M, g, F, 1); ps, xs = always_side(M, g, F, -1)
    chk('always long: up day held to the close, down day exits at the second check', xl[idx.index(20)] == -1 and xl[idx.index(23)] == 1 and pl[idx.index(20)] > 0)
    chk('always short mirrors: down day held to the close, up day exits at the second check', xs[idx.index(23)] == -1 and xs[idx.index(20)] == 1 and ps[idx.index(23)] > 0)
    gn, Fn = synth_grid(M, noise_paths(M)); G = flat_features(M, Fn); s = np.nanmean(Fn['sigma'], axis=1); okr = np.flatnonzero(Fn['ok'])
    chk('flat band: every check of a session shares one UB / LB built from the mean sigma', all(np.ptp(G['UB'][d]) < 1e-9 and np.ptp(G['LB'][d]) < 1e-9 for d in okr) and abs(G['UB'][okr[0], 0] / (Fn['UB'][okr[0], 0] / (1 + s[okr[0]] * 0 + Fn['sigma'][okr[0], 0])) - (1 + s[okr[0]])) < 1e-9)
    d = 20; ls, gross = last30(M, gn, Fn, sp, np.ones(len(gn['days']), bool)); NBm = M.NB; dm = gn['close'][d, NBm - 31] - gn['close'][d - 1, -1]; exp = np.sign(dm) * (gn['close'][d, -1] - gn['open'][d, NBm - 30]) * sp['usd']
    chk('last 30 minutes = sign(day move) x (final - entry), exactly', abs(gross.loc[gn['days'][d]] - exp) < 1e-9 and ls['n'] >= 30)
    try: load_bars('GC', '2025-01-01', '2025-06-01'); bad = False
    except AssertionError: bad = True
    chk('loader refuses a hi date after 2025-05-16 (before reading)', bad)
    dd = pd.bdate_range('2018-12-24', periods=10); mk = window_mask(dd, CONF_FROM); chk('confirm window keeps only days >= 2019-01-01', bool(mk.sum() == (dd >= pd.Timestamp('2019-01-01')).sum() and dd[mk].min() >= pd.Timestamp('2019-01-01') and not mk[:5].any()))
    M.HALF = '2020-02-20'; r, T2, net = measure(M, g, F, sp, np.ones(len(g['days']), bool)); chk('measure runs on a synthetic grid; trade count and tested sessions agree', r['trades'] == len(T2) and r['n_days'] == int(F['ok'].sum()) and 'side_shuffle' in r['controls'])
    c = r['controls']; chk('verdict gates: strong result passes; a failed shuffle gate or short 6-dollar mean blocks PASS', verdict(dict(r, p_one=0.01, mean=5.0, halves=[1, 1], mean_at_6=1.0, controls=dict(c, side_shuffle=dict(p=0.01), always_long=dict(mean_net_usd_session=0.0), always_short=dict(mean_net_usd_session=0.0))), 0.02) == 'PASS'
        and verdict(dict(r, p_one=0.01, mean=5.0, halves=[1, 1], mean_at_6=1.0, controls=dict(c, side_shuffle=dict(p=0.5), always_long=dict(mean_net_usd_session=0.0), always_short=dict(mean_net_usd_session=0.0))), 0.02) == 'LEAN')
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run, 'confirm': confirm}[sys.argv[1]]()
