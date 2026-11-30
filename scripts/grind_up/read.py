"""Grind-up explore read (docs/GRIND_UP_PREREG_20261130.md sections 4-5). Counted mode logs the ledger look FIRST (hr-023),
then reads prices after T. --dry draws random-walk outcomes at each entry's own remaining-time scale (no price after T,
no look) to check the path and state the resolution.
--window sealed (user go 2026-11-30, docs/GRIND_UP_SEALED_SPEND_20261130.md): the ONE sealed spend (spendSealedLook), the same
statistic, lead rule and code on 2025-05-17..2026-06-14; the same-clock baseline from that window's sessions (same method, same
pass, hr-041). --repro: the explore counted path re-run (0-test look) that must reproduce look 651 before the spend (cv-111).
Usage: scratch/.venv/bin/python scripts/grind_up/read.py [--dry] [--seed 1] [--window explore|sealed] [--repro]"""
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
WINDOWS = {'explore': ('2023-03-07', '2025-05-16'), 'sealed': ('2025-05-17', '2026-06-14')}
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


def log_look(window, D0, D1, repro=False):
    lab = 'Grind up: long at the 2nd+ strict higher low in a quiet tape vs the same-clock long baseline'
    if window == 'sealed':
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


def attach_outcomes(ev, D0, D1, sym='NQ', sigma_df=None):
    """The counted outcome columns (m_day, m60, same-clock baselines base_day / base60 over ALL RTH sessions of [D0, D1], usd_day, px_check),
    shared with scripts/grind_up/vix_exit_read.py (hr-022). Reads prices after T: call only after the ledger look."""
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', f'{sym}_minutes.parquet'), columns=['date', 'sec', 'c'])
    mn = mn[(mn.date >= D0) & (mn.date <= D1) & (mn.sec >= RTH0) & (mn.sec < RTH1)]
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
    base_day, base60 = mday.mean(axis=0), m60.mean(axis=0)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--window', choices=sorted(WINDOWS), default='explore')
    ap.add_argument('--repro', action='store_true')
    A = ap.parse_args()
    if A.repro and (A.window != 'explore' or A.dry):
        sys.exit('--repro is the explore counted path only')
    D0, D1 = WINDOWS[A.window]
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'grind_up', 'events.parquet'))
    ev = ev[(ev.date >= D0) & (ev.date <= D1) & ev.quiet.notna()].reset_index(drop=True)
    ev['quiet'] = ev.quiet.astype(bool)
    rng = np.random.default_rng(A.seed if A.dry else SEED)
    look = None
    if A.dry:
        ev['m_day'] = rng.normal(0, 1, len(ev)) * np.sqrt((RTH1 - ev['T']) / 3600.0)
        ev['m60'] = rng.normal(0, 1, len(ev))
        ev['base_day'] = 0.0
        ev['base60'] = 0.0
        ev['usd_day'] = ev.m_day * ev.u_T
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
    tag = ('' if A.window == 'explore' else '_' + A.window) + ('_repro' if A.repro else '')
    out = os.path.join(ROOT, 'scratch', 'grind_up', f"read_{res['mode']}{tag}{'_seed' + str(A.seed) if A.dry else ''}.json")
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
