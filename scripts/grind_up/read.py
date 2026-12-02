"""Grind-up explore read (docs/GRIND_UP_PREREG_20261130.md sections 4-5). Counted mode logs the ledger look FIRST (hr-023),
then reads prices after T. --dry draws random-walk outcomes at each entry's own remaining-time scale (no price after T,
no look) to check the path and state the resolution.
--window sealed (user go 2026-11-30, docs/GRIND_UP_SEALED_SPEND_20261130.md): the ONE sealed spend (spendSealedLook), the same
statistic, lead rule and code on 2025-05-17..2026-06-14; the same-clock baseline from that window's sessions (same method, same
pass, hr-041). --repro: the explore counted path re-run (0-test look) that must reproduce look 651 before the spend (cv-111).
--window history (row 247, docs/GRIND_UP_10Y_HISTORY_PREREG_20261202.md): the never-read 2016-10-03..2022-12-30 on the 10-year stitched minutes
(events scratch/grind_up/events_10y.parquet from history_10y.py, sigma from history_10y.sigma_for), the J186-cleaned same-clock baseline
(NYSE sessions only, no session forward-filled past its own last RTH bar), plus the reported-not-gating diagnostics and the S family.
Usage: scratch/.venv/bin/python scripts/grind_up/read.py [--dry] [--seed 1] [--window explore|sealed|history] [--repro]"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import store  # noqa: E402

PREREG = 'docs/GRIND_UP_PREREG_20261130.md'
PREREG_HISTORY = 'docs/GRIND_UP_10Y_HISTORY_PREREG_20261202.md'
WINDOWS = {'explore': ('2023-03-07', '2025-05-16'), 'sealed': ('2025-05-17', '2026-06-14'), 'history': ('2016-10-03', '2022-12-30')}
ERA_SPLIT = '2020-01-01'          # history: 2016-2019 (low U, $2 RT = 0.08-0.17 U) vs 2020-2022, reported separately (J186 amendment 3)
NB, SEED = 5000, 642
RTH0, RTH1 = store.RTH_OPEN_S, store.RTH_CLOSE_S


def boot(v, day, rng, nb=NB):
    ok = np.isfinite(v)
    v, day = v[ok], day[ok]
    if len(v) < 5:
        return dict(n=int(len(v)))
    days = np.unique(day)
    ix = {d: np.flatnonzero(day == d) for d in days}
    bs = np.array([v[np.concatenate([ix[d] for d in rng.choice(days, len(days))])].mean() for _ in range(nb)])
    return dict(n=int(len(v)), days=int(len(days)), mean=float(v.mean()), ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                se=float(bs.std()), p_le0=float((bs <= 0).mean()))


def log_look(window, D0, D1, repro=False, pipeline_check=False):
    lab = 'Grind up: long at the 2nd+ strict higher low in a quiet tape vs the same-clock long baseline'
    if pipeline_check:
        o = dict(family='grind_up_20261130', dataWindow=f'{D0}..{D1} (explore, already read; 10-year stitched RTH 1-minute bars)', kind='EXPLORE', tests=0,
                 label=lab + ': --window history code path run end to end on the already-read explore window before the frozen history read (cv-111), no new test',
                 script='scripts/grind_up/read.py', prereg=PREREG_HISTORY)
    elif window == 'history':
        o = dict(family='grind_up_history_20261202', dataWindow=f'{D0}..{D1} (never-read history, 10-year stitched RTH 1-minute bars)', kind='EXPLORE', tests=3,
                 label=lab + ' on 2016-2022 (row 247: PRIMARY + Holm S1/S2)', script='scripts/grind_up/read.py', prereg=PREREG_HISTORY)
    elif window == 'sealed':
        o = dict(family='grind_up_20261130', dataWindow=f'{D0}..{D1} (sealed, RTH 1-minute bars)', kind='SEALED', tests=1,
                 label=lab + ' (the ONE sealed spend, user go 2026-11-30)', script='scripts/grind_up/read.py', prereg=PREREG)
    else:
        o = dict(family='grind_up_20261130', dataWindow=f'{D0}..{D1} (explore, RTH 1-minute bars)', kind='EXPLORE', tests=0 if repro else 1,
                 label=(lab + ': reproduction of look 651 with the sealed-window code (cv-111), no new test') if repro else lab,
                 script='scripts/grind_up/read.py', prereg=PREREG)
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def attach_outcomes(ev, D0, D1, sym='NQ', sigma_df=None, minutes=None, clean=False, frames=None):
    """The counted outcome columns (m_day, m60, same-clock baselines base_day / base60 over ALL RTH sessions of [D0, D1], usd_day, px_check),
    shared with scripts/grind_up/vix_exit_read.py (hr-022). Reads prices after T: call only after the ledger look.
    minutes: a (date, sec, c) frame instead of scratch/msm/minutes (history: the 10-year stitch). clean (history only, J186 amendment 2): the
    baselines average NYSE sessions only and a session never contributes past its own last RTH bar (the legacy pivot forward-filled holiday and
    half-day afternoons with zero moves). frames: a dict that receives the mday / m60 / pv frames for the history diagnostics."""
    mn = minutes[['date', 'sec', 'c']] if minutes is not None else pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', f'{sym}_minutes.parquet'), columns=['date', 'sec', 'c'])
    mn = mn[(mn.date >= D0) & (mn.date <= D1) & (mn.sec >= RTH0) & (mn.sec < RTH1)]
    if clean:
        mn = mn[mn.date.isin(set(store.trading_days(D0, D1)))]
    sg = sigma_df if sigma_df is not None else pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_sealed.parquet'), columns=['date', 'sec', 'sigma'])   # ES: es_context.py passes its own
    mn = mn.merge(sg, on=['date', 'sec'], how='left')
    pv = mn.pivot_table(index='date', columns='sec', values='c').sort_index().ffill(axis=1)
    pu = (mn.assign(u=mn.c * mn.sigma * np.sqrt(60)).pivot_table(index='date', columns='sec', values='u').sort_index().ffill(axis=1))
    close = pv.iloc[:, -1]
    secs = pv.columns.to_numpy()
    # same-clock baselines: mean over ALL explore sessions of the long move from the close of the bar ending at T
    mday = (pv.rsub(close, axis=0)) / pu                                          # (RTH close - close at t) / U_t
    sh = pv.shift(-60, axis=1)
    sh.iloc[:, -60:] = np.repeat(close.to_numpy()[:, None], 60, axis=1)           # capped at the RTH close
    m60 = (sh - pv) / pu
    if clean:
        raw = mn.pivot_table(index='date', columns='sec', values='c').sort_index()
        live = raw.notna().iloc[:, ::-1].cummax(axis=1).iloc[:, ::-1]               # True up to each session's own last real RTH bar
        mday, m60 = mday.where(live), m60.where(live)
    base_day, base60 = mday.mean(axis=0), m60.mean(axis=0)
    if frames is not None:
        frames.update(mday=mday, m60=m60, pv=pv)
    col = {s: j for j, s in enumerate(secs)}
    j = ev['T'].map(lambda T: col.get(int(T) - 60)).to_numpy()
    r = ev.date.map({d: i for i, d in enumerate(pv.index)}).to_numpy()
    okj = ~pd.isna(j) & ~pd.isna(r)
    jj, rr = j[okj].astype(int), r[okj].astype(int)
    cT = np.full(len(ev), np.nan)
    cT[okj] = pv.to_numpy()[rr, jj]
    c60 = np.full(len(ev), np.nan)
    c60[okj] = sh.to_numpy()[rr, jj]
    cday = ev.date.map(close).to_numpy(float)
    ev['m_day'] = (cday - cT) / ev.u_T
    ev['m60'] = (c60 - cT) / ev.u_T
    ev['base_day'] = (ev['T'] - 60).map(base_day).to_numpy(float)           # same-clock baseline at the confirming bar
    ev['base60'] = (ev['T'] - 60).map(base60).to_numpy(float)
    ev['usd_day'] = cday - cT
    ev['px_check'] = np.abs(cT - ev.px_T)
    return ev


def history_inputs(D1):
    """10-year stitched minutes in the msm layout + the msm EWMA sigma on them (history_10y.py's own code, hr-022)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('gu_hist', os.path.join(HERE, 'history_10y.py'))
    H = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(H)
    span = int(json.load(open(os.path.join(ROOT, 'scratch', 'msm', 'events', 'params.json')))['span'])
    mn, _ = H.minutes_from_stitch(D1)
    sig = H.sigma_for(mn, span)
    return mn, sig


def _vix_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location('gu_vix', os.path.join(HERE, 'vix_exit_read.py'))
    V = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(V)
    return V


def s2_flags(dates):
    """S2: prior CBOE close (< d) of VIX9D / VIX in the bottom two thirds (<= P66.7) of its trailing 252 CBOE closes (< d). 1 = calm, 0 = top third."""
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    from ml_meta_labeling.db import get_connection
    cur = get_connection().cursor()
    cur.execute("SELECT a.trade_date::text, (b.close / a.close)::float FROM iv_daily_history a JOIN iv_daily_history b ON b.trade_date = a.trade_date AND b.symbol = 'VIX9D' "
                "WHERE a.symbol = 'VIX' AND a.close > 0 AND a.trade_date >= '2014-01-01' ORDER BY 1")
    r = pd.Series({d: v for d, v in cur.fetchall()}).sort_index()
    out = {}
    for d in dates:
        prev = r[r.index < d]
        if len(prev) >= 253:
            out[d] = float(prev.iloc[-1] <= np.percentile(prev.iloc[-253:-1].to_numpy(), 100 * 2 / 3))
    return out


def history_flags(ev, grind):
    """S1 / S2 flags per entry (outcome-blind DB reads), loaded BEFORE the ledger look so a database failure cannot crash a logged look (J187 note 2)."""
    V = _vix_module()
    dates = sorted(set(ev.date[grind]))
    vf = V.vix_flags(dates, since='2014-01-01').set_index('date')
    s1 = ev.date.map(vf['V1_vix_trend_down']).to_numpy(float)
    s2 = ev.date.map(s2_flags(dates)).to_numpy(float)
    return V, s1, s2


def history_diagnostics(ev, grind, exd, day, frames, legacy_base, q20, rng, flags, primary_pass):
    """Reported-not-gating diagnostics and the S family for --window history (prereg row 247 sections 4-5 as amended by J186)."""
    out = {}
    mday, pv = frames['mday'], frames['pv']
    # legacy baseline (pre-J186 pivot: holidays and half-day afternoons padded with zero moves)
    exd_legacy = ev.m_day.to_numpy(float) - (ev['T'] - 60).map(legacy_base).to_numpy(float)
    out['PRIMARY_with_legacy_baseline'] = boot(np.where(grind, exd_legacy, np.nan), day, rng)
    # quiet-matched baseline: mean M_day(t) over NYSE sessions quiet at clock minute t (causal at T; J186 amendment 4)
    qp = frames['quiet'].reindex(index=mday.index, columns=mday.columns)
    base_q = mday.where(qp == True).mean(axis=0)  # noqa: E712
    ex_q = ev.m_day.to_numpy(float) - (ev['T'] - 60).map(base_q).to_numpy(float)
    out['excess_vs_quiet_baseline'] = boot(np.where(grind, ex_q, np.nan), day, rng)
    # year-matched baseline
    yr = pd.Series(mday.index.str.slice(0, 4), index=mday.index)
    base_y = mday.groupby(yr).mean()
    ey = ev.date.str.slice(0, 4).to_numpy(object)
    by = np.array([base_y.at[y_, s_] if (y_ in base_y.index and s_ in base_y.columns) else np.nan for y_, s_ in zip(ey, (ev['T'] - 60).to_numpy())], float)
    ex_y = ev.m_day.to_numpy(float) - by
    out['excess_vs_year_baseline'] = boot(np.where(grind, ex_y, np.nan), day, rng)
    # eras, with raw and baseline-adjusted USD (1 MNQ, $2 / pt, $2 RT)
    usd = ev.usd_day.to_numpy(float) * 2.0 - 2.0
    ex_usd = exd * ev.u_T.to_numpy(float) * 2.0 - 2.0
    eras = {}
    for name, m in (('2016_2019', day < ERA_SPLIT), ('2020_2022', day >= ERA_SPLIT)):
        g = grind & m
        eras[name] = dict(excess=boot(np.where(g, exd, np.nan), day, rng), usd_per_entry=float(np.nanmean(usd[g])), excess_usd_per_entry=float(np.nanmean(ex_usd[g])),
                          comm_in_U=float(np.nanmean(1.0 / ev.u_T.to_numpy(float)[g])))
    out['eras'] = eras
    out['per_year'] = {y_: dict(n=int((grind & (ey == y_)).sum()), excess=float(np.nanmean(exd[grind & (ey == y_)])), usd=float(np.nanmean(usd[grind & (ey == y_)])))
                       for y_ in sorted(set(ey[grind]))}
    # the original 20-of-20 quiet rule's subset (explore / sealed parity)
    g20 = grind & (q20 == 1.0)
    out['min_periods_20_subset'] = boot(np.where(g20, exd, np.nan), day, rng)
    # half-day entries excluded
    last_bar = mday.apply(lambda r: r.last_valid_index(), axis=1)                # masked frame: each session's own last real RTH bar
    full = ev.date.map(last_bar >= RTH1 - 60).fillna(False).to_numpy(bool)
    out['half_day_entries'] = int((grind & ~full).sum())
    out['excluding_half_days'] = boot(np.where(grind & full, exd, np.nan), day, rng)
    # roll safety: one contract per session in the stitch, so no entry spans a switch (counted)
    out['entries_dropped_contract_switch'] = 0
    # S family (Holm 0.10, m = 2, one-sided; gated on PRIMARY PASS but reported either way)
    V, s1, s2 = flags
    S = {}
    for name, f in (('S1_vix_trend_down', s1), ('S2_vix9d_vix_calm', s2)):
        yes, no = grind & (f == 1.0), grind & (f == 0.0)
        S[name] = V._block_diff(exd[yes], day[yes], exd[no], day[no], rng)
        S[name]['missing'] = int((grind & ~np.isfinite(f)).sum())
    ps = [S[k]['p_le0'] for k in ('S1_vix_trend_down', 'S2_vix9d_vix_calm')]
    for k, ph in zip(('S1_vix_trend_down', 'S2_vix9d_vix_calm'), V.holm(ps)):
        S[k]['p_holm'] = float(ph)
        S[k]['pass_if_primary'] = bool(ph <= 0.10 and S[k]['diff'] > 0)
        S[k]['pass'] = bool(primary_pass and S[k]['pass_if_primary'])          # prereg section 4: a pass counts only if the primary PASSES (J187 note 1)
    out['S_family'] = S
    # S3 descriptive (J186 Q2: ~1-2 stops in 804 active days, no power to gate): f1_cusum RIDE on the dense active-day series
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_factory'))
    import f1_cusum as F
    dv = pd.Series(exd[grind]).groupby(day[grind]).sum().sort_index()
    r3 = F.run_unit_cusum_rule(dv.to_numpy(float), variant='RIDE', lookback=10, restart_rule='cusum_sym', alpha_stop=0.05)
    on = r3['on'].to_numpy(bool)
    out['S3_descriptive'] = dict(active_days=int(len(dv)), on_frac=float(on.mean()), stops=int(r3['stop_triggered'].sum()),
                                 mean_day_on=float(dv[on].mean()) if on.any() else None, mean_day_off=float(dv[~on].mean()) if (~on).any() else None,
                                 paired_mean_on_minus_all=float((np.where(on, dv, 0.0) - dv).mean()))
    return out


def dry_daycorr(ev, rng):
    """Random walk shared within each session (1-minute N(0, 1/60) U increments from 10:00 to the close), so entries of one day share the same
    path to the close (J186 amendment 6: the independent DRY understates the SE by ~1.5x)."""
    m = np.full(len(ev), np.nan)
    for d, ix in ev.groupby('date').indices.items():
        w = np.concatenate([[0.0], np.cumsum(rng.normal(0, np.sqrt(1 / 60), (RTH1 - RTH0) // 60))])
        k = ((ev['T'].to_numpy()[ix] - RTH0) // 60).astype(int)
        m[ix] = w[-1] - w[np.clip(k, 0, len(w) - 1)]
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--window', choices=sorted(WINDOWS), default='explore')
    ap.add_argument('--repro', action='store_true')
    ap.add_argument('--daycorr', action='store_true', help='--dry with the day-correlated random walk (history power check)')
    ap.add_argument('--pipeline-check', action='store_true', help='history code path on the already-read explore window (0-test look, cv-111)')
    A = ap.parse_args()
    if A.pipeline_check and (A.window != 'history' or A.dry):
        sys.exit('--pipeline-check is the history counted path only')
    if A.repro and (A.window != 'explore' or A.dry):
        sys.exit('--repro is the explore counted path only')
    D0, D1 = WINDOWS['explore'] if A.pipeline_check else WINDOWS[A.window]
    hist = A.window == 'history'
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'grind_up', 'events_10y.parquet' if hist else 'events.parquet'))
    ev = ev[(ev.date >= D0) & (ev.date <= D1) & ev.quiet.notna()].reset_index(drop=True)
    ev['quiet'] = ev.quiet.astype(bool)
    rng = np.random.default_rng(A.seed if A.dry else SEED)
    look = None
    if A.dry:
        ev['m_day'] = dry_daycorr(ev, rng) if A.daycorr else rng.normal(0, 1, len(ev)) * np.sqrt((RTH1 - ev['T']) / 3600.0)
        ev['m60'] = rng.normal(0, 1, len(ev))
        ev['base_day'] = 0.0
        ev['base60'] = 0.0
        ev['usd_day'] = ev.m_day * ev.u_T
    elif hist:
        # outcome-blind inputs first (minutes, sigma, the 20-of-20 quiet flags), so a crash here costs no look
        mn, sig = history_inputs(D1)
        sg = pd.DataFrame({'date': mn.date.to_numpy(object), 'sec': mn.sec.to_numpy(np.int64), 'sigma': sig})
        sys.path.insert(0, HERE)
        import build_events as BE
        q20 = BE.quiet_table(mn, sig, min_periods=20)
        q20['T'] = q20.sec + 60
        q20 = ev[['date', 'T']].merge(q20[['date', 'T', 'quiet']], on=['date', 'T'], how='left')['quiet'].astype(float).to_numpy()
        q10 = BE.quiet_table(mn, sig).pivot_table(index='date', columns='sec', values='quiet', aggfunc='first')
        L0 = (ev.side == 1).to_numpy() & (ev.k >= 2).to_numpy() & ev.quiet.to_numpy()
        flags = history_flags(ev, L0)
        look = log_look(A.window, D0, D1, pipeline_check=A.pipeline_check)
        fl = {}
        attach_outcomes(ev.copy(), D0, D1, sigma_df=sg, minutes=mn, frames=fl)
        legacy_base = fl['mday'].mean(axis=0)                                   # the explore / sealed pivot (holidays, half-day padding)
        frames = {}
        ev = attach_outcomes(ev, D0, D1, sigma_df=sg, minutes=mn, clean=True, frames=frames)
        frames['quiet'] = q10.astype(float)
    else:
        look = log_look(A.window, D0, D1, A.repro)
        ev = attach_outcomes(ev, D0, D1)
    s = ev.side.to_numpy(float)
    ev['ex_day'] = s * (ev.m_day - ev.base_day)            # side-adjusted excess (long: +; mirror shorts: -)
    ev['ex60'] = s * (ev.m60 - ev.base60)
    day = ev.date.to_numpy(object)
    L = (ev.side == 1).to_numpy()
    grind = L & (ev.k >= 2).to_numpy() & ev.quiet.to_numpy()
    res = dict(mode='DRY' if A.dry else 'COUNTED', window=A.window, look=look, n_long_confirmations=int(L.sum()), n_grind=int(grind.sum()),
               grind_sessions=int(ev.date[grind].nunique()))
    if not A.dry:
        res['price_check_max_abs'] = float(np.nanmax(ev.px_check.to_numpy()))
    exd = ev.ex_day.to_numpy(float)
    res['PRIMARY_excess_day'] = boot(np.where(grind, exd, np.nan), day, rng)
    gd = np.unique(day[grind])
    mid = np.sort(gd)[len(gd) // 2]
    res['halves'] = [float(np.nanmean(exd[grind & (day < mid)])), float(np.nanmean(exd[grind & (day >= mid)]))]
    usd = ev.usd_day.to_numpy(float) * 2.0 - 2.0
    res['usd_per_entry_rest_of_day'] = float(np.nanmean(usd[grind]))
    res['excess_60m'] = boot(np.where(grind, ev.ex60.to_numpy(float), np.nan), day, rng)
    k1 = L & (ev.k == 1).to_numpy() & ev.quiet.to_numpy()
    res['k1_quiet_excess_day'] = boot(np.where(k1, exd, np.nan), day, rng)
    loud = L & (ev.k >= 2).to_numpy() & ~ev.quiet.to_numpy()
    res['k2_not_quiet_excess_day'] = boot(np.where(loud, exd, np.nan), day, rng)
    h = ev.htf.to_numpy(bool)
    res['grind_htf_yes'] = boot(np.where(grind & h, exd, np.nan), day, rng)
    res['grind_htf_no'] = boot(np.where(grind & ~h, exd, np.nan), day, rng)
    dp = ev.depth.to_numpy(float)
    res['grind_shallow_lt_half'] = boot(np.where(grind & (dp < 0.5), exd, np.nan), day, rng)
    res['grind_deep_ge_half'] = boot(np.where(grind & (dp >= 0.5), exd, np.nan), day, rng)
    M = (ev.side == -1).to_numpy() & (ev.k >= 2).to_numpy() & ev.quiet.to_numpy()
    res['mirror_grind_down_short_excess_day'] = boot(np.where(M, exd, np.nan), day, rng)
    g = ev[grind].assign(x=exd[grind]).groupby('date').x.sum().sort_values(ascending=False)
    res['top5_day_share_of_positive'] = float(g.head(5).sum() / g[g > 0].sum()) if (g > 0).any() else None
    res['entries_per_grind_session'] = float(grind.sum() / max(1, len(gd)))
    pc = res['PRIMARY_excess_day']
    res['lead'] = bool(pc.get('n', 0) >= 5 and pc['ci95'][0] > 0 and min(res['halves']) > 0 and res['usd_per_entry_rest_of_day'] > 0)
    if hist and not A.dry:
        res['history'] = history_diagnostics(ev, grind, exd, day, frames, legacy_base, q20, rng, flags, res['lead'])
    tag = ('' if A.window == 'explore' else '_' + A.window) + ('_repro' if A.repro else '') + ('_pipeline_check' if A.pipeline_check else '') + ('_daycorr' if A.daycorr else '')
    out = os.path.join(ROOT, 'scratch', 'grind_up', f"read_{res['mode']}{tag}{'_seed' + str(A.seed) if A.dry else ''}.json")
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
