#!/usr/bin/env python3
"""Row 511 (docs/NOISE_BAND_NIGHT_PREREG_20261214.md): the published trend rule of scripts/edge_plan/noise_band_momentum.py (row 500) on the NQ night session, 18:00-09:30 New York.
Only the clock changes (private module copy: M0 = 0 minutes since 18:00, NB = 930, checks every half hour 18:30..09:00) plus ONE stated change: the band's gap term uses the last DAYTIME close
(09:30 or later) of the trade date immediately before (same contract), not the previous night's 09:29 price; the module's own gap term is run beside it (described). Everything else is
imported: row 500's grid / features / walk / trades / daily / stats and row 510's controls (noise_band_gold_crude as GC). Counted: 2 tests on NQ (published side, flipped side), Holm 0.10.
Stages: selftest (synthetic only) | counts (no signed outcome) | run (discovery) | confirm (only a PASS / LEAN side). Nothing after 2025-05-16, nothing before 2016-09-09 is read."""
import ast
import importlib.util
import json
import math
import os
import re
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_gold_crude as GC  # noqa: E402  (importing it only defines functions / constants and imports validate: no data read)
import validate as QV  # noqa: E402

ROOT = GC.ROOT
FAMILY = CLAIM = 'noise_band_night_20261214'
PREREG, SCRIPT = 'docs/NOISE_BAND_NIGHT_PREREG_20261214.md', 'scripts/edge_plan/noise_band_night.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_night')
CUT, FIRST, NY = pd.Timestamp('2025-05-16'), pd.Timestamp('2016-09-09'), 'America/New_York'
DISC, DISC_HALF = ('2016-09-09', '2021-12-31'), '2019-05-01'
CONF_LOAD, CONF_FROM, CONF_HALF = ('2021-10-01', '2025-05-16'), '2022-01-01', '2023-09-01'
T0, NB = 1080, 930                                    # session start 18:00 New York (minute of day); 930 minutes to 09:30
CHECKS = list(range(30, 901, 30))                     # 18:30 .. 09:00 (30 checks), minutes since 18:00
MK = {'NQ': dict(micro='MNQ', tick=0.25, usd=2.0, cost=3.00, ladder=[3.0, 4.0, 6.0]), 'ES': dict(micro='MES', tick=0.25, usd=5.0, cost=6.00, ladder=[6.0, 8.0, 12.0])}
MIN_SHARES = (0.97, 0.95, 0.90)
BLOCKS = [0, 239, 539, 779, 900]; BLOCK_NAMES = ['evening', 'asia', 'europe', 'us_pre']


def _check_usd():
    """overnight_drift.py (row 506) holds the cost ground truth; it imports screen_lib at the top, so its USD line is READ AS TEXT (ast), never imported."""
    src = open(os.path.join(HERE, 'overnight_drift.py')).read(); m = re.search(r'^USD = (\{.*?\})', src, re.M); usd = ast.literal_eval(m.group(1))
    for r in MK: assert (MK[r]['usd'], MK[r]['cost']) == tuple(usd[r]), f'{r}: MK disagrees with overnight_drift.USD {usd[r]}'


_check_usd()


def need(c, msg):
    if not c: raise AssertionError(msg)


def new_module(share):
    """A private copy of the row-500 module with the night clock: M0 = 0, NB = 930, checks 30..900, MIN_BARS = ceil(share x 930)."""
    s = importlib.util.spec_from_file_location('nb_night', os.path.join(HERE, 'noise_band_momentum.py')); M = importlib.util.module_from_spec(s); s.loader.exec_module(M)
    M.M0, M.NB, M.CHECKS, M.MIN_BARS = 0, NB, list(CHECKS), math.ceil(share * NB); return M


def cal_days(B):
    """New York calendar date of each bar's start (naive datetime64[D])."""
    return pd.to_datetime(B.ns.to_numpy(), unit='ns', utc=True).tz_convert(NY).tz_localize(None).normalize().to_numpy().astype('datetime64[D]')


def night_frame(B, lo):
    """Pure. Night rows (session minute sm = (et - 18:00) mod 1440 < 930) with et := sm, trade dates >= lo. Guards: trade date - calendar date = 1 day for evening rows (sm < 360),
    0 for after-midnight rows; no two rows of one night share a session minute (clock-change guard)."""
    sm = (B.et.to_numpy() - T0) % 1440; n = sm < 930; dd = (pd.to_datetime(B.trade_date).to_numpy().astype('datetime64[D]') - cal_days(B)).astype(int)
    bad = n & np.where(sm < 360, dd != 1, dd != 0); 
    if bad.any(): raise AssertionError(f'calendar assert failed: trade date vs calendar date, first bad trade date {pd.Timestamp(B.trade_date.to_numpy()[bad][0]).date()}')
    N = B[n].copy(); N['et'] = sm[n]; dup = N.duplicated(['trade_date', 'et'], keep=False)
    if dup.any(): raise AssertionError(f'two bars share a session minute (clock change?), trade date {pd.Timestamp(N.trade_date[dup].iloc[0]).date()}')
    return N[N.trade_date >= pd.Timestamp(lo)].reset_index(drop=True)


def prior_close(B, dropped=()):
    """Pure. pc17[D] = close (ticks) of the LAST bar with sm >= 930 (09:30 or later) of the trade date immediately before D in B (B = the RAW frame, sorted by ns). NaN if that date is in
    `dropped`, has no daytime bar (never falls back to an older day), or its first contract differs from D's first contract."""
    sm = (B.et.to_numpy() - T0) % 1440; first = B.groupby('trade_date').contract.first(); day = B[sm >= 930].groupby('trade_date').close.last(); dates = list(first.index); out = {dates[0]: np.nan}
    for a, b in zip(dates[:-1], dates[1:]): out[b] = float(day[a]) if (a not in dropped and a in day.index and first[a] == first[b]) else np.nan
    return pd.Series(out, dtype=float)


def load_night(root, lo, hi):
    """(night frame with et = session minute, prior daytime close per trade date in POINTS, roll-dropped sessions >= lo). Asserts run before any file is opened."""
    a, b = pd.Timestamp(lo), pd.Timestamp(hi); need(b <= CUT and a <= b, f'refused: nothing after {CUT.date()} is read (asked {lo}..{hi})'); need(a >= FIRST, f'refused: nothing before {FIRST.date()} is read (asked {lo})')
    tick = MK[root]['tick']; st = os.path.join(ROOT, 'scratch', 'stat_model')       # the extra week before lo only feeds the first night's prior close, never earlier than FIRST (older-years vault)
    d = pd.read_parquet(os.path.join(st, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date'],
                        filters=[('trade_date', '>=', max(a - pd.Timedelta(days=7), FIRST)), ('trade_date', '<=', b)])
    need(len(d) and pd.to_datetime(d.trade_date).max() <= CUT, 'data outside the allowed window')
    cal = pd.read_parquet(os.path.join(st, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front', 'front_has_bars'], filters=[('trade_date', '<=', CUT)])
    bad = set(pd.to_datetime(cal.trade_date[cal.thin_front.astype(bool) | ~cal.front_has_bars.astype(bool)])); B = GC.frame(d, tick)
    pcs = prior_close(B, bad) * tick; drop = B.trade_date.isin(bad); ndrop = int(B[drop & (B.trade_date >= a)].trade_date.nunique())
    return night_frame(B[~drop].reset_index(drop=True), lo), pcs[pcs.index >= a], ndrop


def module_pc(g):
    """The module's own prior close re-derived from the grid exactly as features() lines 66-67 do (last finite close of the previous grid row, same contract): licence test for rebase()."""
    lc = np.array([g['close'][d][np.flatnonzero(np.isfinite(g['close'][d]))[-1]] if g['nbars'][d] else np.nan for d in range(len(g['days']))])
    return np.where(np.r_[False, g['contract'][1:] == g['contract'][:-1]], np.r_[np.nan, lc[:-1]], np.nan)


def rebase(M, g, F, pc):
    """Copy of F with UB / LB rebuilt from the prior close pc (points, one per grid day); only features() lines 68-69 depend on pc, so nothing else changes."""
    o, pc = F['open0'], np.asarray(pc, float); fin = np.isfinite(pc); hi = np.where(fin, np.maximum(o, pc), o); lo = np.where(fin, np.minimum(o, pc), o)
    G = dict(F); G['UB'] = hi[:, None] * (1 + M.VM * F['sigma']); G['LB'] = lo[:, None] * (1 - M.VM * F['sigma']); return G


def from_grid(M, g, pc, half, keep_from=None):
    """(F_main with the daytime-close gap term, F_modgap = the module's own, keep mask); ok restricted to counted days in both."""
    M.HALF = half; F0 = M.features(g); keep = GC.window_mask(g['days'], keep_from); Fm, Fg = rebase(M, g, F0, pc), dict(F0); Fm['ok'] = Fg['ok'] = F0['ok'] & keep
    return Fm, Fg, keep


def spec(root): return dict(usd=MK[root]['usd'], cost=MK[root]['cost'], ladder=list(MK[root]['ladder']))


def prepare(root, lo, hi, half, share, keep_from=None, data=None):
    """(M, g, F_main, F_modgap, sp, keep, roll-dropped). `data` = an already loaded load_night() result (counts reads each market once)."""
    N, pcs, ndrop = data or load_night(root, lo, hi); M = new_module(share); g = M.grid(N, MK[root]['tick']); pc = pcs.reindex(g['days']).to_numpy(float)
    Fm, Fg, keep = from_grid(M, g, pc, half, keep_from); return M, g, Fm, Fg, spec(root), keep, ndrop


def flip(T):
    """The same entries and exits with the side turned (the cost is charged again by M.daily on every trade)."""
    Tf = T.copy(); Tf['pts'] = -Tf.pts; Tf['side'] = -Tf.side; return Tf


def no_fallback(M, g, T, days, sp):
    """Mean dollars a night without trades whose entry fill or check-exit fill fell back to the forward-filled close (no bar at the fill minute); a 'close' exit never counts."""
    d = g['days'].get_indexer(T.day); eo = ~np.isfinite(g['open'][d, T.entry_min.to_numpy()]); xi = np.minimum(T.exit_min.to_numpy(), M.NB - 1)
    xo = (T.why.to_numpy() != 'close') & ~np.isfinite(g['open'][d, xi]); keep = ~(eo | xo); K = T[keep]; net = (K.pts * sp['usd'] - sp['cost']).groupby(K.day).sum().reindex(days).fillna(0.0)
    return dict(mean_net_usd_session=float(net.mean()), dropped=int((~keep).sum()), kept=int(keep.sum()))


def side_result(M, g, F, T, sp, days, ctl, flat):
    net = M.daily(g, F, T, sp); r = M.stats(net.to_numpy(), days); lad = {f'{c:g}': float(M.daily(g, F, T, sp, c).mean()) for c in sp['ladder']}
    al, sh = ctl
    c = dict(side_shuffle=GC.side_shuffle(M, g, F, T, sp), always_long=al, always_short=sh, flat_band=flat, always_long_gross=al['mean_net_usd_session'] + sp['cost'], always_short_gross=sh['mean_net_usd_session'] + sp['cost'])
    r.update(cost_usd=sp['cost'], trades=int(len(T)), ladder_mean_session=lad, mean_at_6=lad[f"{sp['ladder'][-1]:g}"], controls=c, no_fallback=no_fallback(M, g, T, days, sp), **GC.described(M, g, F, T, net, days, sp))
    blk = pd.cut(T.entry_min, BLOCKS, labels=BLOCK_NAMES); r['by_block'] = {str(k): [int(len(v)), float(v.mean()) if len(v) else None] for k, v in T.pts.groupby(blk, observed=False)}
    r['gross_pts_session_mean'] = float(T.pts.groupby(T.day).sum().reindex(days).fillna(0.0).mean()); return r


def measure(M, g, Fm, Fg, sp, root):
    """Both counted sides in one pass: (dict(pub, flip), published-side trades, daily dollars frame)."""
    days = g['days'][Fm['ok']]; T = GC.trades(M, g, Fm); Tf = flip(T); ctl = (GC.always_mean(M, g, Fm, sp, 1), GC.always_mean(M, g, Fm, sp, -1))
    G = GC.flat_features(M, Fm); T2 = flip(GC.trades(M, g, G)); n2 = M.daily(g, G, T2, sp); flat_f = dict(mean_net_usd_session=float(n2.mean()), trades=int(len(T2)), n=int(len(n2)))
    pub = side_result(M, g, Fm, T, sp, days, ctl, GC.flat_band(M, g, Fm, sp)); fl = side_result(M, g, Fm, Tf, sp, days, ctl, flat_f)
    if root == 'NQ':
        Tg = GC.trades(M, g, Fg); s = M.stats(M.daily(g, Fg, Tg, sp).to_numpy(), days); pub['module_gap'] = dict({k: s[k] for k in ('n_days', 'mean', 't', 'p_one', 'halves')}, trades=int(len(Tg)))
    return dict(pub=pub, flip=fl), T, pd.DataFrame({'pub': M.daily(g, Fm, T, sp), 'flip': M.daily(g, Fm, Tf, sp)})


def judge(res, sides, root='NQ'):
    """Holm over the given sides' one-sided p, verdict by GC.verdict (row 510's, unchanged)."""
    hp = QV.holm([res[root][s]['p_one'] for s in sides])
    for s, p in zip(sides, hp): res[root][s]['holm_p'] = float(p); res[root][s]['verdict'] = GC.verdict(res[root][s], float(p))


def show(root, res):
    for s in ('pub', 'flip'):
        r = res[root][s]; c = r['controls']
        print(f"\n== {root} {s}  verdict {r.get('verdict', '-')} ==\nnights {r['n_days']}  trades {r['trades']}  mean ${r['mean']:.2f}/night (cost {r['cost_usd']})  t {r['t']:.2f}  p1 {r['p_one']:.3f}  holm {r.get('holm_p')}  halves {[round(h, 2) for h in r['halves']]}")
        print(f"ladder {json.dumps(r['ladder_mean_session'])}  shuffle p {c['side_shuffle']['p']}  always long/short {c['always_long']['mean_net_usd_session']:.2f}/{c['always_short']['mean_net_usd_session']:.2f}  flat band {c['flat_band']['mean_net_usd_session']:.2f}  no-fallback {r['no_fallback']['mean_net_usd_session']:.2f}")


def choose_share(nbars, shares=MIN_SHARES, need_frac=0.95):
    """Largest share at which >= 95% of the nights (with at least 1 bar) have >= ceil(share x 930) bars, else the smallest. Returns (share, {share: [n qualifying, fraction]})."""
    nb = np.asarray(nbars); nb = nb[nb >= 1]; tab = {f'{s:g}': [int((nb >= math.ceil(s * NB)).sum()), float((nb >= math.ceil(s * NB)).mean())] for s in shares}
    return next((s for s in shares if tab[f'{s:g}'][1] >= need_frac), min(shares)), tab


def read_share():
    p = os.path.join(OUT, 'min_share.json'); assert os.path.exists(p), 'run counts first (min_share.json missing)'; return float(json.load(open(p))['share'])


def counts():
    """No signed outcome is printed or saved: the usable-night share, trades a night, spread of a night's dollars, what the test finds 4 times in 5, how often a fill falls back."""
    os.makedirs(OUT, exist_ok=True); data = {r: load_night(r, *DISC) for r in MK}; share, tab = choose_share(data['NQ'][0].groupby('trade_date').size().to_numpy())
    json.dump(dict(share=share, chosen_from=tab), open(os.path.join(OUT, 'min_share.json'), 'w'), indent=1); res = dict(share=share, chosen_from=tab)
    for root in MK:
        M, g, F, Fg, sp, keep, ndrop = prepare(root, *DISC, DISC_HALF, share, data=data[root]); T = GC.trades(M, g, F); days = g['days'][F['ok']]; net = M.daily(g, F, T, sp); u = F['usable']
        fb = ~np.isfinite(g['open'][F['ok']][:, CHECKS]); pc = data[root][1].reindex(g['days']).to_numpy(float)
        res[root] = dict(sessions=len(g['days']), usable=int(u.sum()), tested=int(len(days)), first=str(days.min().date()), last=str(days.max().date()), trades=int(len(T)), trades_per_tested_night=round(len(T) / len(days), 2),
                         share_nights_with_trade=round(float(T.day.nunique() / len(days)), 3), long_share=round(float((T.side > 0).mean()), 3), median_hold_min=float((T.exit_min - T.entry_min).median()), cost_usd=sp['cost'],
                         sd_session_usd=round(float(net.std()), 1), finds_80pct_usd_session=round(float(2.49 * net.std() / np.sqrt(len(days))), 2), median_abs_trade_pts=round(float(T.pts.abs().median()), 3),
                         share_nights_finite_pc17=round(float(np.isfinite(pc).mean()), 3), roll_dropped_sessions=ndrop, mean_minutes_without_bar_per_usable_night=round(float((NB - g['nbars'][u]).mean()), 2),
                         check_fills_fallback=int(fb.sum()), check_fills_total=int(fb.size), check_fill_fallback_share=round(float(fb.mean()), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def log_look(window, tests, label, mk, stage):
    """Log the look BEFORE any price is read; same call as GC.log_look (copied: GC's reads its own FAMILY / SCRIPT / PREREG / ref globals, which differ here)."""
    import subprocess
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=tests, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'noise band night 20261214 {stage}', label=label))],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; i = json.loads(r.stdout.strip().splitlines()[-1])['id']
    assert i is not None, 'look not logged (the ledger ref is unique and already exists), nothing read'; open(mk, 'w').write(str(i))      # Claude's audit fix: a reused ref returns no id


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'; share = read_share()
    if not os.path.exists(mk):
        log_look(f'{DISC[0]}..{DISC[1]} NQ (and ES beside) 1-minute bars, night session 18:00-09:30 New York; nothing later', 2, 'Row 511: the published noise-band trend rule on the NQ night session (published side + flipped side), mean net dollars a night, 2 counted one-sided tests', mk, 'run')
    res = dict(look=int(open(mk).read().strip()), share=share)
    for root in MK:
        M, g, Fm, Fg, sp, keep, ndrop = prepare(root, *DISC, DISC_HALF, share); res[root], T, net = measure(M, g, Fm, Fg, sp, root); res[root]['roll_dropped_sessions'] = ndrop
        T.to_parquet(os.path.join(OUT, f'trades_{root}.parquet')); net.to_parquet(os.path.join(OUT, f'daily_{root}.parquet'))
    judge(res, ('pub', 'flip')); json.dump(res, open(rp, 'w'), indent=1, default=str); show('NQ', res); show('ES', res); print(json.dumps(res, indent=1, default=str))


def confirm():
    rp, cp = os.path.join(OUT, 'result.json'), os.path.join(OUT, 'confirm.json'); assert os.path.exists(rp), 'run first'; assert not os.path.exists(cp), 'already confirmed'; share = read_share()
    res = json.load(open(rp)); send = [s for s in ('pub', 'flip') if res['NQ'][s].get('verdict') in ('PASS', 'LEAN')]; assert send, 'no NQ side read PASS or LEAN: nothing to confirm'; mk = os.path.join(OUT, 'look_confirm.txt')
    if not os.path.exists(mk):
        log_look(f'{CONF_FROM}..{CONF_LOAD[1]} NQ 1-minute bars, night session; nothing later', len(send), f"Row 511 confirm: same code, NQ night, sides {'+'.join(send)}, mean net dollars a night, {len(send)} counted one-sided tests", mk, 'confirm')
    M, g, Fm, Fg, sp, keep, ndrop = prepare('NQ', *CONF_LOAD, CONF_HALF, share, keep_from=CONF_FROM); both, T, net = measure(M, g, Fm, Fg, sp, 'NQ'); days = g['days'][Fm['ok']]
    assert days.min() >= pd.Timestamp(CONF_FROM) and days.max() <= CUT; out = dict(look=int(open(mk).read().strip()), sent=send, share=share, NQ={s: both[s] for s in send})
    judge(out, send)
    for s in send: r = out['NQ'][s]; r['verdict'] = 'CONFIRMED' if (r['mean'] > 0 and r['holm_p'] <= 0.10 and r['mean_at_6'] > 0) else 'NOT CONFIRMED'
    T.to_parquet(os.path.join(OUT, 'confirm_trades_NQ.parquet')); net[send].to_parquet(os.path.join(OUT, 'confirm_daily_NQ.parquet'))
    json.dump(out, open(cp, 'w'), indent=1, default=str); show_sent(out, send)


def show_sent(out, send):
    for s in send: r = out['NQ'][s]; print(f"\n== confirm NQ {s}  {r['verdict']} ==  nights {r['n_days']}  mean ${r['mean']:.2f}  holm {r['holm_p']:.3f}  at 6: {r['mean_at_6']:.2f}  halves {[round(h, 2) for h in r['halves']]}")
    print(json.dumps(out, indent=1, default=str))


# ---- selftest: synthetic data only ----
def synth_stitch(tds=('2024-03-12', '2024-03-13', '2024-03-14'), con=('A', 'A', 'A')):
    """Stitched-style rows with real timestamps: each trade date runs from 18:00 the calendar day before through 16:59 (1380 bars); close = 20000 + 100 i + 0.25 k, k = minutes since 18:00."""
    parts = []
    for i, (td, c) in enumerate(zip(tds, con)):
        t0 = (pd.Timestamp(td) - pd.Timedelta(days=1)).tz_localize(NY) + pd.Timedelta(hours=18); idx = pd.DatetimeIndex([t0 + pd.Timedelta(minutes=k) for k in range(1380)]).tz_convert('UTC'); cl = 20000.0 + 100 * i + 0.25 * np.arange(1380)
        parts.append(pd.DataFrame(dict(contract=c, open=cl, high=cl + 0.25, low=cl - 0.25, close=cl, volume=1.0, trade_date=pd.Timestamp(td)), index=idx))
    return pd.concat(parts)


def raises(f):
    try: f()
    except AssertionError: return True
    return False


def selftest():
    ok = []

    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    M = new_module(0.97); sp = dict(usd=2.0, cost=3.0, ladder=[3.0, 4.0, 6.0]); half = '2020-02-10'; chk('clock: M0 0, NB 930, 30 checks 30..900, MIN_BARS ceil(0.97 x 930) = 903', (M.M0, M.NB, M.CHECKS[0], M.CHECKS[-1], len(M.CHECKS), M.MIN_BARS) == (0, 930, 30, 900, 30, 903))
    g, _ = GC.synth_grid(M, GC.noise_paths(M, nd=60)); F = M.features(g); F2 = rebase(M, g, F, module_pc(g))
    same = lambda a, b: bool(np.array_equal(np.isnan(a), np.isnan(b)) and np.nanmax(np.abs(np.where(np.isnan(a), 0, a) - np.where(np.isnan(b), 0, b))) < 1e-9)
    chk('1 rebase with the module\'s own prior close reproduces features() UB and LB (1e-9)', same(F2['UB'], F['UB']) and same(F2['LB'], F['LB']))
    o = F['open0']; b0, up, dn = (rebase(M, g, F, x) for x in (np.full(len(o), np.nan), o + 500.0, o - 500.0)); r = np.flatnonzero(F['ok'])
    chk('2 prior close far above the open moves only UB up; far below moves only LB down', same(up['LB'], b0['LB']) and same(dn['UB'], b0['UB']) and (up['UB'][r] > b0['UB'][r]).all() and (dn['LB'][r] < b0['LB'][r]).all())
    B = GC.frame(synth_stitch(), 0.25); t1, t2, t3 = (pd.Timestamp(x) for x in ('2024-03-12', '2024-03-13', '2024-03-14')); N = night_frame(B, t1); sm = lambda b: (b.et.to_numpy() - T0) % 1440
    ev = lambda b, k, t=t1: int(b[(b.trade_date == t)].et.iloc[k]); n1 = N[N.trade_date == t1]
    chk('3 re-clock: 930 rows a night, sm 0..929; 18:00 -> 0, 23:59 -> 359, 00:00 -> 360, 09:29 -> 929; 09:30 on is out', N.groupby('trade_date').size().eq(930).all() and (N.groupby('trade_date').et.apply(lambda s: list(s) == list(range(930)))).all()
        and [int(n1.et.iloc[k]) for k in (0, 359, 360, 929)] == [0, 359, 360, 929] and [ev(B, k) for k in (0, 359, 360, 929)] == [1080, 1439, 0, 569] and len(N) == 3 * 930)
    pc = prior_close(B); last = lambda b, t: float(b[b.trade_date == t].close.iloc[-1]); half_b = B[~((B.trade_date == t1) & (B.et >= 780) & (B.et < 1080))].reset_index(drop=True)
    Bc = B.copy(); Bc.loc[Bc.trade_date == t2, 'contract'] = 'B'; Bn = B[~((B.trade_date == t1) & (sm(B) >= 930))].reset_index(drop=True)
    chk('3 pc17: day-before 16:59 close; first night NaN; NaN on contract change, dropped day, no daytime bar (no older-day fallback); half day gives its 12:59 close', pc[t2] == last(B, t1) == B[(B.trade_date == t1) & (B.et == 1019)].close.iloc[0]
        and pc[t3] == last(B, t2) and np.isnan(pc[t1]) and np.isnan(prior_close(Bc)[t2]) and np.isnan(prior_close(B, {t1})[t2]) and np.isnan(prior_close(Bn)[t2]) and prior_close(Bn)[t3] == last(B, t2)
        and prior_close(half_b)[t2] == float(half_b[(half_b.trade_date == t1) & (half_b.et == 779)].close.iloc[0]) and half_b[half_b.trade_date == t1].et.iloc[-1] != 1019)
    Bd = B.copy(); i = Bd.index[(Bd.trade_date == t2) & (sm(Bd) == 100)][0]; Bd.loc[i, 'et'] += 1; chk('3b duplicate session minute in one night stops the script, naming the date', raises(lambda: night_frame(Bd, t1)))
    Bw = B.copy(); Bw.loc[(Bw.trade_date == t2) & (Bw.et >= 1080), 'trade_date'] = t1; chk('4 calendar assert fires when evening rows carry the wrong trade date', raises(lambda: night_frame(Bw, t1)))
    paths = GC.oneway_paths(M); g, _ = GC.synth_grid(M, paths); Fm, Fg, keep = from_grid(M, g, module_pc(g), half); T = GC.trades(M, g, Fm); Tf = flip(T); days = g['days'][Fm['ok']]; n_p, n_f = M.daily(g, Fm, T, sp), M.daily(g, Fm, Tf, sp)
    t20 = T[T.day == g['days'][20]]; f20 = Tf[Tf.day == g['days'][20]]; d20 = g['days'][20]
    chk('5 one-way up night after flat nights: one long, positive points; flipped = exact negative, net lower by the cost on both', len(t20) == 1 and t20.side.iloc[0] == 1 and t20.pts.iloc[0] > 0 and f20.pts.iloc[0] == -t20.pts.iloc[0]
        and abs(n_p[d20] - (t20.pts.iloc[0] * 2 - 3)) < 1e-9 and abs(n_f[d20] - (-t20.pts.iloc[0] * 2 - 3)) < 1e-9)
    gn, _ = GC.synth_grid(M, GC.noise_paths(M, nd=60, seed=9)); Fn, Fgn, kn = from_grid(M, gn, module_pc(gn), half); Tn = GC.trades(M, gn, Fn); a, b = M.daily(gn, Fn, Tn, sp), M.daily(gn, Fn, flip(Tn), sp)
    cnt = Tn.groupby('day').size().reindex(a.index).fillna(0.0); chk('6 net_pub + net_flip == -2 x cost x trades a night (1e-9), noisy set with trades', len(Tn) > 5 and np.abs(a + b + 2 * sp['cost'] * cnt).max() < 1e-9)
    k = M.CHECKS.index(Tn.entry_min.iloc[0]); d = int(gn['days'].get_loc(Tn.day.iloc[0])); c = M.CHECKS[k]; P = GC.noise_paths(M, nd=60, seed=9); P2 = [p.copy() for p in P]; P2[d][c:] += 40.0
    for j in range(d + 1, 60): P2[j] = P2[j] + 25.0
    g2, _ = GC.synth_grid(M, P2); F2n, _, _ = from_grid(M, g2, module_pc(g2), half); T2 = GC.trades(M, g2, F2n); cols = ['day', 'side', 'entry_min', 'entry']
    e1, e2 = Tn[(Tn.day == gn['days'][d]) & (Tn.entry_min <= c)], T2[(T2.day == gn['days'][d]) & (T2.entry_min <= c)]; x1, x2 = Tn[(Tn.day == gn['days'][d]) & (Tn.exit_min <= c)], T2[(T2.day == gn['days'][d]) & (T2.exit_min <= c)]
    rs = lambda t: t.reset_index(drop=True); dd = gn['days'][d]
    chk('7 no lookahead: prices after check k change no entry at or before k, nor an exit at or before k; later nights change nothing earlier', len(e1) >= 1 and rs(e1[cols]).equals(rs(e2[cols])) and rs(x1).equals(rs(x2)) and rs(Tn[Tn.day < dd]).equals(rs(T2[T2.day < dd])))
    g3, _ = GC.synth_grid(M, [p + (7.0 if j >= 40 else 0.0) for j, p in enumerate(P)]); F3, _, _ = from_grid(M, g3, module_pc(g3), half); T3 = GC.trades(M, g3, F3)
    chk('7b changing nights from index 40 on changes no earlier night\'s trades', T3[T3.day < g3['days'][40]].reset_index(drop=True).equals(Tn[Tn.day < gn['days'][40]].reset_index(drop=True)) and (Tn.day < gn['days'][40]).sum() > 0)
    s1, t1_ = choose_share([930] * 93 + [900] * 3 + [850] * 4 + [0] * 5); s2, _ = choose_share([930] * 97 + [800] * 3); s3, _ = choose_share([930] * 70 + [700] * 30)
    chk('8 counts chooser: largest share with >= 95% qualifying (0.95 / 0.97), else 0.90; empty nights ignored', (s1, s2, s3) == (0.95, 0.97, 0.90) and t1_['0.97'][0] == 93)
    chk('9 load_night refuses hi after 2025-05-16 and lo before 2016-09-09 before opening any file', raises(lambda: load_night('NOPE', '2024-01-01', '2025-06-01')) and raises(lambda: load_night('NOPE', '2016-01-01', '2020-01-01')))
    M.HALF = half; res, Tm, dm = measure(M, g, Fm, Fg, sp, 'NQ')
    base = dict(p_one=0.01, mean=5.0, halves=[1.0, 1.0], mean_at_6=1.0, controls=dict(side_shuffle=dict(p=0.01), always_long=dict(mean_net_usd_session=0.0), always_short=dict(mean_net_usd_session=0.0)))
    lean = dict(base, controls=dict(base['controls'], side_shuffle=dict(p=0.5))); none = dict(base, p_one=0.5)
    chk('10 GC.verdict reads PASS / LEAN / NOT SHOWN on hand-built side dicts', (GC.verdict(base, 0.02), GC.verdict(lean, 0.02), GC.verdict(none, 0.5)) == ('PASS', 'LEAN', 'NOT SHOWN'))
    need_keys = {'mean', 'p_one', 'halves', 'mean_at_6', 'controls', 'no_fallback', 'by_block', 'ladder_mean_session', 'gross_pts_session_mean'}; cc = res['pub']['controls']
    chk('11 measure runs on a synthetic grid; side dicts carry the keys verdict() reads; gross controls = net + one cost; flipped trades = published', need_keys <= set(res['pub']) and need_keys <= set(res['flip']) and 'module_gap' in res['pub']
        and GC.verdict(res['pub'], 0.5) in ('PASS', 'LEAN', 'NOT SHOWN') and abs(cc['always_long_gross'] - cc['always_long']['mean_net_usd_session'] - sp['cost']) < 1e-9 and res['pub']['trades'] == res['flip']['trades'] == len(Tm) and list(dm.columns) == ['pub', 'flip'])
    print(('ALL %d PASSED' % len(ok)) if all(ok) else 'FAILED %d of %d' % (len(ok) - sum(ok), len(ok))); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run, 'confirm': confirm}[sys.argv[1]]()
