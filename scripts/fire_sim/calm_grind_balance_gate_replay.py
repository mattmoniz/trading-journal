#!/usr/bin/env python3
"""Calm grind-up short stand-down (G1) + balance-day defended IB edge side filter (G2) on the COMBINED B0 live-like book
(hr-073). Prereg docs/CALM_GRIND_BALANCE_EDGE_GATE_PREREG_20261130.md, register row 227, family calm_grind_balance_gate_20261130.
Same engine and base as scripts/fire_sim/odte_gate_combined_replay.py (j146 run_live_like_book with the live L1 + ODTE gates).
--dry: masks and stand-down COUNTS only (no book run, no P&L, no look). Counted mode logs ONE explore look first (hr-023).
Usage: scratch/.venv/bin/python scripts/fire_sim/calm_grind_balance_gate_replay.py [--dry]"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
WINDOW_END = '2026-11-28'
EVENTS = os.path.join(ROOT, 'scratch', 'grind_up', 'events_gate_20261130.parquet')
PREREG = 'docs/CALM_GRIND_BALANCE_EDGE_GATE_PREREG_20261130.md'
FAMILY = 'calm_grind_balance_gate_20261130'
D_MAIN, D_ALT = 0.05, (0.03, 0.08)
OUT = os.path.join(ROOT, 'reports', 'calm_grind_balance_gate_replay_2026-11-30.json')


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def log_look():
    payload = {'family': FAMILY, 'dataWindow': f'2026-07-09..{WINDOW_END} fire_sim universe (forward included)', 'kind': 'EXPLORE', 'tests': 3,
               'label': 'calm grind-up short stand-down + balance-day defended IB edge filter on the combined B0 live-like book (hr-073)',
               'script': 'scripts/fire_sim/calm_grind_balance_gate_replay.py', 'prereg': PREREG}
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def fire_cut_sec(fires, et):
    """Epoch second of each fire's decision minute (floored), the same conversion as setup_capture_arming.tag_fires_causal."""
    fd = pd.to_datetime(fires['fired_ts'], format='mixed')
    fd = fd.dt.tz_localize(et, ambiguous='infer', nonexistent='shift_forward') if fd.dt.tz is None else fd.dt.tz_convert(et)
    return ((fd.dt.as_unit('ns').astype('int64') // 1_000_000_000).to_numpy(np.int64) // 60) * 60


def g1_mask(tagged, cut, vix_flags_fn, use_vix=True):
    """G1: RTH SHORT while the latest NQ grind LOW confirmation (T <= t) is a grind entry (k >= 2, quiet) not yet broken
    (last closed 1-min close >= its swing), on a V1_vix_trend_down day (use_vix=False drops that condition; reported only)."""
    import store
    ev = pd.read_parquet(EVENTS)
    ev = ev[ev.side == 1].sort_values(['date', 'T'])
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'c'])
    dates = sorted(tagged['eff_session_date'].astype(str).unique())
    mn = mn[mn.date.isin(dates)]
    vf = vix_flags_fn(dates).set_index('date')['V1_vix_trend_down'] if use_vix else None
    evd = {d: g for d, g in ev.groupby('date')}
    mnd = {d: (g.sec.to_numpy(np.int64), g.c.to_numpy(float)) for d, g in mn.groupby('date')}
    out = np.zeros(len(tagged), bool)
    for i, (d, sess, em, ds) in enumerate(zip(tagged['eff_session_date'].astype(str), tagged['session'].astype(str),
                                              tagged['et_min'].to_numpy(), tagged['dir_sign'].to_numpy())):
        if ds != -1 or sess != 'RTH' or not (570 <= em < 960):
            continue
        if use_vix and not (d in vf.index and vf.at[d] == 1.0):
            continue
        g, m = evd.get(d), mnd.get(d)
        if g is None or m is None:
            continue
        t = int(cut[i] - store.session_open_utc_us(d) // 1_000_000)      # msm session seconds of the decision minute
        g = g[g['T'] <= t]
        if g.empty:
            continue
        last = g.iloc[-1]
        if not (last.k >= 2 and last.quiet == True):  # noqa: E712
            continue
        closed = m[0] + 60 <= t
        if closed.any() and m[1][closed][-1] >= last.swing:
            out[i] = True
    return out


def adr20(bars_by_day):
    """Mean RTH high-low of the prior 20 sessions with RTH bars (rolling, hr-003)."""
    rng = {}
    for d in sorted(bars_by_day):
        b = bars_by_day[d]
        m = (b['et_min'] >= 570) & (b['et_min'] < 960)
        if m.any():
            rng[d] = float(b['high'][m].max() - b['low'][m].min())
    s = pd.Series(rng).sort_index()
    return s.shift(1).rolling(20, min_periods=20).mean().to_dict()


def g2_mask(tagged, cut, bars_by_day, adr, k):
    """G2: on a BALANCE-tagged RTH fire after 10:30, SHORT within k*ADR20 above a defended IB low (tested within k*ADR20,
    no post-IB close below), or LONG within k*ADR20 below a defended IB high. Bars closed before t only (cv-118)."""
    out = np.zeros(len(tagged), bool)
    for i, (d, sess, em, ds, reg) in enumerate(zip(tagged['eff_session_date'].astype(str), tagged['session'].astype(str),
                                                   tagged['et_min'].to_numpy(), tagged['dir_sign'].to_numpy(), tagged['va_ib_regime'].astype(str))):
        if sess != 'RTH' or em < 630 or em >= 960 or reg != 'BALANCE' or ds == 0:
            continue
        b, a = bars_by_day.get(d), adr.get(d)
        if b is None or a is None or not np.isfinite(a):
            continue
        rth = (b['et_min'] >= 570) & (b['et_min'] < 960)
        ib = rth & (b['et_min'] < 630)
        post = rth & (b['et_min'] >= 630) & (b['ts_sec'] + 60 <= cut[i])
        if not ib.any() or not post.any():
            continue
        ibh, ibl, dd = float(b['high'][ib].max()), float(b['low'][ib].min()), k * a
        lc = float(b['close'][post][-1])
        if ds == -1:
            defended = (b['low'][post] <= ibl + dd).any() and not (b['close'][post] < ibl).any()
            out[i] = defended and 0 <= lc - ibl <= dd
        else:
            defended = (b['high'][post] >= ibh - dd).any() and not (b['close'][post] > ibh).any()
            out[i] = defended and 0 <= ibh - lc <= dd
    return out


def ci80(daily, sca):
    """The shared block_bootstrap_ci resampling (5-day blocks, N_BOOT, SEED) at the prereg's 80 percent level."""
    rng = np.random.default_rng(sca.SEED)
    n = len(daily)
    blocks = [daily[i:i + sca.BLOCK_DAYS] for i in range(0, n, sca.BLOCK_DAYS)]
    tot = np.array([np.concatenate([blocks[j] for j in rng.integers(0, len(blocks), size=len(blocks))])[:n].sum() for _ in range(sca.N_BOOT)])
    return float(np.quantile(tot, 0.10)), float(np.quantile(tot, 0.90))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    look = None if a.dry else log_look()
    import switch_day_replay as SD
    import first_two_tell as FT
    import ovn_orderflow_full_review as OVN
    import j146_ovn_combined_replay as J146
    import setup_capture_landing as SCL
    import setup_capture_arming as SCA
    import beta_split as BS
    VX = _load('gu_vix', 'scripts/grind_up/vix_exit_read.py')
    SD.WINDOW_END = WINDOW_END
    FT.WINDOW_END = WINDOW_END
    fires, all_days, us, bm, scm = OVN.load_fire_sim_universe(window_end=WINDOW_END, allow_forward=True)
    C = J146.live_like_context_from_universe({'fires': fires, 'all_days': all_days, 'us': us, 'bm': bm, 'scm': scm})
    fires = C['fires']
    ctx = SCL.load_causal_tables(forward_cutoff=None)
    ds = pd.DataFrame({'eff_session_date': sorted(fires['eff_session_date'].astype(str).unique()),
                       't0_pred': np.nan, 't0_tercile': np.nan, 't1_pred': np.nan, 't1_tercile': np.nan})
    tagged = SCA.tag_fires_causal(fires, ctx, ds)
    cut = fire_cut_sec(fires, SCA.ET)
    live = SCA.live_l1_gate_stand_down(tagged) | SCA.live_odte_gate_stand_down(tagged)
    adr = adr20(ctx['bars_by_day'])
    masks = {'G1': g1_mask(tagged, cut, VX.vix_flags), 'G2': g2_mask(tagged, cut, ctx['bars_by_day'], adr, D_MAIN)}
    masks['G'] = masks['G1'] | masks['G2']
    for k in D_ALT:
        masks[f'G2_d{int(k * 100):02d}'] = g2_mask(tagged, cut, ctx['bars_by_day'], adr, k)
    masks['G1_no_vix'] = g1_mask(tagged, cut, VX.vix_flags, use_vix=False)
    fam = tagged['setup_type'].astype(str).str.replace(r'_(LONG|SHORT)(_OVERNIGHT)?$', '', regex=True)
    counts = {n: {'stood_down': int(m.sum()), 'days': int(pd.Series(tagged['eff_session_date'].astype(str).values[m]).nunique()),
                  'new_beyond_live_gates': int((m & ~live).sum()),
                  'by_family': pd.Series(fam.values[m & ~live]).value_counts().to_dict()} for n, m in masks.items()}
    days = sorted(fires['eff_session_date'].astype(str).unique())
    if a.dry:
        print(json.dumps({'mode': 'DRY', 'window': f'{days[0]}..{days[-1]}', 'days': len(days), 'fires': len(fires), 'counts': counts}, indent=1))
        return
    base = J146.run_live_like_book(C, stand_down_mask=live, stand_down_reason='LIVE_GATES')

    def pnl(b):
        return np.where(np.asarray(b['taken'], bool), np.asarray(b['eff_pnl'], float), 0.0)
    pb = pnl(base)
    tb = np.asarray(base['taken'], bool)
    half = days[len(days) // 2]
    moves = BS.nq_session_moves(ctx['bars_by_day'])
    date = fires['eff_session_date'].astype(str).values
    res = {}
    for n, m in masks.items():
        g = J146.run_live_like_book(C, stand_down_mask=live | m, stand_down_reason=np.where(m & ~live, 'GUARD_' + n, 'LIVE_GATES').astype(object))
        pg, tg = pnl(g), np.asarray(g['taken'], bool)
        dd = pd.Series(pg - pb, index=date).groupby(level=0).sum().reindex(days, fill_value=0.0)
        up = pd.Series({d: (moves.get(d) or 0) > 0 for d in days})
        knock = (~m) & ((tb != tg) | (np.abs(pb - pg) > 1e-9))
        lo80, hi80 = ci80(dd.to_numpy(), SCA)
        lo95, hi95 = SCA.block_bootstrap_ci(dd.to_numpy())
        h1, h2 = float(dd[dd.index < half].sum()), float(dd[dd.index >= half].sum())
        res[n] = {'delta': round(float(dd.sum()), 2), 'delta_H1': round(h1, 2), 'delta_H2': round(h2, 2),
                  'ci80': [round(lo80, 2), round(hi80, 2)], 'ci95': [round(lo95, 2), round(hi95, 2)],
                  'stood_down_that_base_took': int((m & tb).sum()), 'knock_on_fires': int(knock.sum()),
                  'knock_on_pnl': round(float((pg - pb)[knock].sum()), 2),
                  'delta_up_days': round(float(dd[up[dd.index].values].sum()), 2), 'delta_down_days': round(float(dd[~up[dd.index].values].sum()), 2),
                  'PASS': bool(dd.sum() > 0 and h1 >= 0 and h2 >= 0 and lo80 > 0)}
    out = {'look_id': look, 'prereg': PREREG, 'window': f'{days[0]}..{days[-1]}', 'days': len(days), 'fires': len(fires),
           'base_book_pnl': round(float(pb.sum()), 2), 'primary': 'G', 'results': res, 'counts': counts}
    with open(OUT, 'w') as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
