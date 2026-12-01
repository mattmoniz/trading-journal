"""Grind up on ES, and the overnight / busy-morning context (docs/GRIND_UP_ES_CONTEXT_PREREG_20261130.md; user 2026-11-30: "Sure do es. Are you
also considering overnight in this and rvol (for busier mornings)").
- ES: the FROZEN NQ rule (build_events.events_from: GrindWalker + quiet_table) on ES 1-minute bars with ES sigma from the msm EWMA function
  (events.sigma_series, span from params.json); the method is first checked to reproduce the stored NQ sigma exactly.
- Context flags (causal at T >= 10:00), per instrument from its own bars: O1 overnight up, O2 overnight low still holding at T, R1 busy morning
  (09:30-09:59 volume above the prior-20-session median), R2 wide morning (09:30-09:59 range in U above the prior-20-session median).
Modes: --build (blind: counts, flag base rates; no price after T), --dry (random outcomes), default COUNTED (ledger looks first).
--correction TAG: a data-correction re-run (2026-12-01: ES Jan-Mar 2026 rebuilt from ESH26, the real front month, instead of the thin ESM6 back
month): new ledger looks labelled CORRECTION, output es_context_COUNTED_<TAG>.json (the original result file is kept).
Usage: scratch/.venv/bin/python scripts/grind_up/es_context.py [--build | --dry [--seed 1] | --correction TAG]"""
import argparse
import importlib.util
import json
import math
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import events as EV  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


GB = _load('gu_build', 'scripts/grind_up/build_events.py')
RD = _load('gu_read', 'scripts/grind_up/read.py')
VX = _load('gu_vix', 'scripts/grind_up/vix_exit_read.py')

PREREG = 'docs/GRIND_UP_ES_CONTEXT_PREREG_20261130.md'
PARAMS = json.load(open(os.path.join(ROOT, 'scratch', 'msm', 'events', 'params.json')))
ES_D0, ES_D1 = '2023-03-07', '2026-11-26'
NQ_WIN = VX.WIN
CTX = ['O1_overnight_up', 'O2_overnight_low_holding', 'R1_busy_morning_volume', 'R2_wide_morning_range']
OUT = os.path.join(ROOT, 'scratch', 'grind_up')
NB, SEED = 5000, 642
M0, M1 = GB.store.RTH_OPEN_S, GB.store.RTH_OPEN_S + 1800          # 09:30 .. 10:00 (msm sec)


def sigma_of(sym, to):
    """The msm EWMA sigma ('before' value, as the stored sigma parquets) over one instrument's minute layer."""
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', f'{sym}_minutes.parquet'), columns=['date', 'sec', 'c', 'code'])
    mn = mn[mn.date <= to].sort_values(['date', 'sec'], kind='mergesort')
    parts = [pd.DataFrame({'date': d, 'sec': grid.astype(np.int64), 'sigma': s}) for d, grid, c, r, s in EV.sigma_series(EV.build_all(mn), PARAMS['span'])]
    return pd.concat(parts, ignore_index=True)


def check_sigma_method():
    mine = sigma_of('NQ', '2026-06-12')
    ref = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_sealed.parquet'), columns=['date', 'sec', 'sigma'])
    m = ref.merge(mine, on=['date', 'sec'], how='inner', suffixes=('_ref', '_mine'))
    d = (m.sigma_ref - m.sigma_mine).abs()
    return dict(rows=int(len(m)), ref_rows=int(len(ref)), max_abs=float(d.max()), max_rel=float((d / m.sigma_ref).max()))


def es_events():
    mn = GB.load_minutes(ES_D1, sym='ES')
    sg = sigma_of('ES', ES_D1)
    sig = mn[['date', 'sec']].merge(sg, on=['date', 'sec'], how='left')['sigma'].to_numpy(float)
    ev = GB.events_from(mn, sig)
    return ev, sg


def context_flags(sym, E, sg):
    """O1 / O2 / R1 / R2 for entries E (date, T) from the instrument's own bars and sigma (all causal at T >= 10:00)."""
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', f'{sym}_minutes.parquet'), columns=['date', 'sec', 'o', 'h', 'l', 'c', 'v'])
    mn = mn[mn.date.isin(set(E.date)) | (mn.date <= E.date.max())]
    mn = mn.merge(sg, on=['date', 'sec'], how='left')
    day = {}
    for d, g in mn.groupby('date', sort=True):
        on = g[g.sec < M0]
        mo = g[(g.sec >= M0) & (g.sec < M1)]
        last_pre = on.c.iloc[-1] if len(on) else np.nan
        u0959 = g[g.sec == M1 - 60]
        u = float(u0959.c.iloc[0] * u0959.sigma.iloc[0] * math.sqrt(60)) if len(u0959) and u0959.sigma.iloc[0] == u0959.sigma.iloc[0] else np.nan
        day[d] = dict(o_first=float(g.o.iloc[0]), c_pre=float(last_pre), on_low=float(on.l.min()) if len(on) else np.nan,
                      vol_m=float(mo.v.sum()) if len(mo) else np.nan, rng_m=(float(mo.h.max() - mo.l.min()) / u) if len(mo) and u == u else np.nan, g=g)
    days = sorted(day)
    pos = {d: i for i, d in enumerate(days)}

    def above_prior_median(d, key):
        i = pos[d]
        ref = [day[x][key] for x in days[max(0, i - 20):i] if day[x][key] == day[x][key]]
        v = day[d][key]
        return float(v > np.median(ref)) if len(ref) >= 10 and v == v else np.nan
    out = []
    for d, T in zip(E.date, E['T']):
        x = day.get(d)
        if x is None:
            out.append({k: np.nan for k in CTX})
            continue
        g = x['g']
        rth_so_far = g[(g.sec >= M0) & (g.sec + 60 <= T)]
        out.append({'O1_overnight_up': float(x['c_pre'] > x['o_first']) if x['c_pre'] == x['c_pre'] else np.nan,
                    'O2_overnight_low_holding': float(rth_so_far.l.min() > x['on_low']) if len(rth_so_far) and x['on_low'] == x['on_low'] else np.nan,
                    'R1_busy_morning_volume': above_prior_median(d, 'vol_m'), 'R2_wide_morning_range': above_prior_median(d, 'rng_m')})
    base = {}
    for k, key in (('R1_busy_morning_volume', 'vol_m'), ('R2_wide_morning_range', 'rng_m')):
        f = [above_prior_median(d, key) for d in days]
        f = [v for v in f if v == v]
        base[k] = float(np.mean(f)) if f else None
    f = [float(day[d]['c_pre'] > day[d]['o_first']) for d in days if day[d]['c_pre'] == day[d]['c_pre']]
    base['O1_overnight_up'] = float(np.mean(f))
    return pd.DataFrame(out, index=E.index), base


def log_look(family, tests, window, label):
    o = dict(family=family, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script='scripts/grind_up/es_context.py', prereg=PREREG)
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def boot(v, day, rng):
    ok = np.isfinite(v)
    v, day = v[ok], day[ok]
    days = np.unique(day)
    ix = {d: np.flatnonzero(day == d) for d in days}
    bs = np.array([v[np.concatenate([ix[d] for d in rng.choice(days, len(days))])].mean() for _ in range(NB)])
    return dict(n=int(len(v)), days=int(len(days)), mean=float(v.mean()), ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                se=float(bs.std()), p_le0=float((bs <= 0).mean()))


def flag_tests(G, flags, rng):
    day = G.date.to_numpy(object)
    ex = G.ex.to_numpy(float)
    res = {}
    for f in flags:
        yes, no = (G[f] == 1).to_numpy(), (G[f] == 0).to_numpy()
        r = VX._block_diff(ex[yes], day[yes], ex[no], day[no], rng)
        r.update(yes_mean=float(ex[yes].mean()) if yes.any() else None, no_mean=float(ex[no].mean()) if no.any() else None)
        if 'era' in G:
            r['by_era'] = {e: float(ex[yes & (G.era == e).to_numpy()].mean() - ex[no & (G.era == e).to_numpy()].mean()) for e in sorted(G.era.unique())}
        res[f] = r
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--build', action='store_true')
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--correction', default=None)
    A = ap.parse_args()
    cpre = f'CORRECTION re-run ({A.correction}, ES Jan-Mar 2026 now ESH26 front month): ' if A.correction else ''
    res = dict(mode='BUILD' if A.build else 'DRY' if A.dry else 'COUNTED')
    res['sigma_method_check_vs_stored_NQ'] = check_sigma_method()
    if res['sigma_method_check_vs_stored_NQ']['max_rel'] > 1e-9:
        sys.exit('sigma method does not reproduce the stored NQ sigma: ' + json.dumps(res['sigma_method_check_vs_stored_NQ']))
    ev_es, sg_es = es_events()
    ES = ev_es[(ev_es.side == 1) & (ev_es.k >= 2) & (ev_es.quiet == True) & (ev_es.date >= ES_D0)].copy().reset_index(drop=True)  # noqa: E712
    nq = pd.read_parquet(os.path.join(OUT, 'events.parquet'))
    NQ = nq[(nq.side == 1) & (nq.k >= 2) & (nq.quiet == True)].copy().reset_index(drop=True)  # noqa: E712
    NQ['era'] = np.where(NQ.date <= NQ_WIN['explore'][1], 'explore', 'sealed')
    sg_nq = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_sealed.parquet'), columns=['date', 'sec', 'sigma'])
    cf_nq, base_nq = context_flags('NQ', NQ, sg_nq)
    cf_es, base_es = context_flags('ES', ES, sg_es)
    NQ, ES = NQ.join(cf_nq), ES.join(cf_es)
    vf = VX.vix_flags(sorted(ES.date.unique()))[['date', 'V1_vix_trend_down']]
    ES = ES.merge(vf, on='date', how='left')
    res['es'] = dict(confirmations_long=int((ev_es.side == 1).sum()), grind_entries=len(ES), sessions=int(ES.date.nunique()), es_sessions=int(ev_es.date.nunique()),
                     per_session=float(len(ES) / max(1, ES.date.nunique())), same_minute_as_nq=int(len(ES.merge(NQ[['date', 'T']], on=['date', 'T']))),
                     same_day_as_nq=int(ES.date.isin(set(NQ.date)).sum()))
    res['context_counts'] = {s: {f: dict(yes=int((Z[f] == 1).sum()), no=int((Z[f] == 0).sum()), missing=int(Z[f].isna().sum())) for f in CTX} for s, Z in (('NQ', NQ), ('ES', ES))}
    res['context_base_rates_all_sessions'] = dict(NQ=base_nq, ES=base_es)
    rng = np.random.default_rng(A.seed if A.dry else SEED)
    if A.build:
        print(json.dumps(res, indent=1, default=float))
        json.dump(res, open(os.path.join(OUT, 'es_context_BUILD.json'), 'w'), indent=1, default=float)
        return
    if A.dry:
        for Z in (NQ, ES):
            Z['ex'] = rng.normal(0, 1, len(Z)) * np.sqrt((RD.RTH1 - Z['T']) / 3600.0)
            Z['usd_day'] = 0.0
        res['looks'] = None
    else:
        res['looks'] = dict(es=log_look('grind_up_es_20261130', 1, f'{ES_D0}..{ES_D1} (ES 1-minute bars, RTH entries; the grind rule never run on ES)',
                                        cpre + 'Grind up on ES: the frozen NQ rule on ES bars vs the ES same-clock long baseline'),
                            context=log_look('grind_up_context_20261130', 4, '2023-03-07..2026-06-12 NQ grind entries (already read: leads) + ES entries (reported)',
                                             cpre + 'Grind up x overnight (up night, overnight low holding) and busy morning (volume, range)'))
        parts = []
        for era, (d0, d1) in NQ_WIN.items():
            g = RD.attach_outcomes(NQ[NQ.era == era].copy(), d0, d1)
            g['ex'] = g.m_day - g.base_day
            res[f'repro_nq_{era}'] = dict(mean=float(g.ex.mean()), expected=VX.REPRO[era], match=bool(abs(g.ex.mean() - VX.REPRO[era]) < 1e-12))
            parts.append(g)
        NQ = pd.concat(parts).sort_index()
        if not all(res[f'repro_nq_{e}']['match'] for e in NQ_WIN):
            json.dump(res, open(os.path.join(OUT, f"es_context_COUNTED{'_' + A.correction if A.correction else ''}.json"), 'w'), indent=1, default=float)
            sys.exit('REPRO MISMATCH: outcome code does not reproduce looks 651 / 656; nothing reported')
        ES = RD.attach_outcomes(ES, ES_D0, ES_D1, sym='ES', sigma_df=sg_es)
        ES['ex'] = ES.m_day - ES.base_day
        res['es_px_check_max_abs'] = float(np.nanmax(ES.px_check.to_numpy()))
    day = ES.date.to_numpy(object)
    ex = ES.ex.to_numpy(float)
    P = boot(ex, day, rng)
    gd = np.unique(day[np.isfinite(ex)])
    mid = np.sort(gd)[len(gd) // 2]
    halves = [float(np.nanmean(ex[day < mid])), float(np.nanmean(ex[day >= mid]))]
    pts = ES.usd_day.to_numpy(float)
    res['ES_PRIMARY_excess_day'] = P
    res['ES_halves'] = halves
    res['ES_points_per_entry_rest_of_day'] = float(np.nanmean(pts))
    res['ES_lead'] = bool(P['ci95'][0] > 0 and min(halves) > 0 and np.nanmean(pts) > 0)
    res['ES_vix_trend_down'] = flag_tests(ES, ['V1_vix_trend_down'], rng)['V1_vix_trend_down']
    C = flag_tests(NQ, CTX, rng)
    adj = VX.holm([C[f]['p_two'] for f in CTX])
    for f, a in zip(CTX, adj):
        C[f]['p_holm'] = a
    E = flag_tests(ES, CTX, rng)
    for f in CTX:
        C[f]['es_diff'] = E[f]['diff']
        C[f]['lead'] = bool(C[f]['p_holm'] < 0.05 and C[f]['diff'] > 0 and min(C[f]['by_era'].values()) > 0 and E[f]['diff'] > 0)
    res['CONTEXT_nq_with_es'] = C
    out = os.path.join(OUT, f"es_context_{res['mode']}{'_seed' + str(A.seed) if A.dry else ''}{'_' + A.correction if A.correction else ''}.json")
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
