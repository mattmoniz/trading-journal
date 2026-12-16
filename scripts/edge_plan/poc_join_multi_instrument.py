#!/usr/bin/env python3
"""Multi-instrument POC Rotation Join clean discovery (docs/POC_JOIN_MULTI_INSTRUMENT_PREREG_20261215.md).
Runs real detectSignalEvents (with per-instrument tick) across ES, RTY, GC, SI, CL (primary, 25 Holm tests) + 6E, 6J, ZN (secondary, described)
on calibration data 2016-09-09..2025-05-16 ONLY (no held-back data).
Stages: selftest | run.
Run: scripts/msm/guard.sh 2500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/poc_join_multi_instrument.py selftest|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant')):
    sys.path.insert(0, p)
import good_list as G  # noqa: E402
import good_list_r2b as R2B  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import poc_join_clean_test as CT  # noqa: E402
import poc_join_day_context as P581  # noqa: E402
import validate as QV  # noqa: E402
import zn_auction_concession as ZN  # noqa: E402

Q = V.Q
FAMILY = CLAIM = 'poc_join_multi_instrument_20261215'
PREREG = 'docs/POC_JOIN_MULTI_INSTRUMENT_PREREG_20261215.md'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'poc_join_multi_instrument')
STAT_DIR = os.path.join(ROOT, 'scratch', 'stat_model')
CALIB_START, CALIB_END = pd.Timestamp('2016-09-09'), pd.Timestamp('2025-05-16')
HALF = pd.Timestamp('2021-01-01')
K_ROT, STOP_ADR, HOLD_MIN = 0.14, 0.12, 120
WARM, REF_WIN, NBOOT, SEED = 500, 1500, 2000, 586_001
LENSES = ['L1_VOL_EXP', 'L2_USED', 'L3_SPEED', 'L4_SIGNED_TREND']

SPECS = [
    # Primary prop-approved micros (counted in Holm over 25)
    dict(root='ES',  micro='MES', tick=0.25,     usd_pt=5.0,     cost=2.0,  main=(570, 960), iv='VIX', primary=True),
    dict(root='RTY', micro='M2K', tick=0.10,     usd_pt=5.0,     cost=2.0,  main=(570, 960), iv='VIX', primary=True),
    dict(root='GC',  micro='MGC', tick=0.10,     usd_pt=10.0,    cost=3.6,  main=(500, 810), iv=None,  primary=True),
    dict(root='SI',  micro='SIL', tick=0.005,    usd_pt=1000.0,  cost=11.6, main=(505, 805), iv=None,  primary=True),
    dict(root='CL',  micro='MCL', tick=0.01,     usd_pt=100.0,   cost=3.0,  main=(540, 870), iv=None,  primary=True),
    # Secondary markets (described beside, same exact code path)
    dict(root='6E',  micro='M6E', tick=0.0001,   usd_pt=12500.0, cost=2.0,  main=(480, 900), iv=None,  primary=False),
    dict(root='6J',  micro='MJY', tick=0.000001, usd_pt=12500.0, cost=2.0,  main=(480, 900), iv=None,  primary=False),
    dict(root='ZN',  micro='MTN', tick=0.015625, usd_pt=100.0,   cost=2.0,  main=(500, 900), iv=None,  primary=False),
]


def load_calib_frame(root):
    p = os.path.join(STAT_DIR, f'stitched_1m_{root}.parquet')
    d = pd.read_parquet(
        p,
        columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date'],
        filters=[('trade_date', '>=', CALIB_START), ('trade_date', '<=', CALIB_END)],
    )
    td = pd.to_datetime(d.trade_date)
    s0, s1 = pd.Timestamp(V.SEALED[0]), pd.Timestamp(V.SEALED[1])
    assert len(d) and not ((td >= s0) & (td <= s1)).any(), f'{root}: refused sealed overlap'
    return V.frame_from(d, ())


def poc_events_inst(B, spec):
    """Run real detectSignalEvents with per-instrument tick, R = 0.14*ADR20, theta = max(theta_base, 0.05*R)."""
    root, tk, (m0, m1) = spec['root'], spec['tick'], spec['main']
    dec = max(6, int(-np.floor(np.log10(tk))) + 2)
    sm, Ss = G.sessions(B)
    ns = B.ns.to_numpy()
    o, h, l, c, v = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close', 'volume'))
    adr = Q.adr20(B)
    adr_map = dict(zip(adr.index.to_numpy(), adr.to_numpy(float)))
    # Causal 5-session realized range for ATR5/ADR20 vol-expansion lens
    day_rng = pd.Series(
        [float(h[s['a']:s['b']].max() - l[s['a']:s['b']].min()) if s['b'] > s['a'] else np.nan for s in Ss],
        index=[pd.Timestamp(s['td']) for s in Ss],
    )
    atr5 = day_rng.rolling(5, min_periods=5).mean().shift(1)
    atr5_map = dict(zip(atr5.index.to_numpy(), atr5.to_numpy(float)))

    med = [float(np.median(h[s['a']:s['b']] - l[s['a']:s['b']])) for s in Ss]
    os.makedirs(OUT, exist_ok=True)
    fin = os.path.join(OUT, f'poc_in_{root}.jsonl')
    fout = os.path.join(OUT, f'poc_out_{root}.jsonl')
    keep = {}
    with open(fin, 'w') as fh:
        for i, s in enumerate(Ss):
            A = adr_map.get(s['td'], np.nan)
            if not (s['ok'] and np.isfinite(A) and A > 0 and i >= 20):
                continue
            a, b = s['a'], s['b']
            th_base = max(tk, float(np.median(med[max(0, i - R2B.THETA_N):i])))
            R_val = round(float(K_ROT * A), dec)
            th_val = max(round(th_base, dec), round(0.05 * R_val, dec))
            t = str(pd.Timestamp(s['td']).date())
            keep[t] = (a, pd.Timestamp(s['td']), A, atr5_map.get(pd.Timestamp(s['td']), np.nan))
            fh.write(json.dumps(dict(
                t=t, R=R_val, mode='fixed', theta=th_val, tick=tk,
                o=np.round(o[a:b], dec).tolist(), h=np.round(h[a:b], dec).tolist(),
                l=np.round(l[a:b], dec).tolist(), c=np.round(c[a:b], dec).tolist(),
                v=v[a:b].tolist(),
            )) + '\n')
    r = subprocess.run(['node', R2B.JS, 'poc', fin, fout], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'{root} node worker failed: ' + r.stderr[-400:])
    rows = []
    for line in open(fout):
        e = json.loads(line)
        a, td, A, a5 = keep[e['t']]
        j = a + int(e['i'])
        m = int(sm[j])
        rows.append(dict(
            ns=int(ns[j]), trade_date=td, adr=A, atr5=a5,
            s=1 if e['d'] == 'UP' else -1,
            main=1 if (m0 <= m < m1) else 0,
        ))
    os.remove(fin)
    os.remove(fout)
    E = pd.DataFrame(rows).sort_values('ns').reset_index(drop=True)
    print(f'{root:4s}: sessions {len(keep)}, events {len(E)} (main {(E.main == 1).sum()}, on {(E.main == 0).sum()})', flush=True)
    return E, sm, Ss


def build_features(B, E, sm, Ss, spec, vix_s):
    ns = B.ns.to_numpy()
    o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close'))
    j0 = np.searchsorted(ns, E.ns.to_numpy())
    j1 = j0 + 1
    ok_e = (j1 < len(ns)) & (ns[np.clip(j1, 0, len(ns) - 1)] - E.ns.to_numpy() == V.NS)
    E = E[ok_e].reset_index(drop=True)
    j0 = np.searchsorted(ns, E.ns.to_numpy())
    E['entry'] = o[j0 + 1]
    E['y_clean'] = R2B.live_exit_each(B, E, stop=STOP_ADR, minutes=HOLD_MIN)

    starts = np.array([s['a'] for s in Ss])
    si = np.searchsorted(starts, j0, 'right') - 1
    A = E.adr.to_numpy(float)
    sd = E.s.to_numpy(float)
    f = {k: np.full(len(E), np.nan) for k in LENSES}
    for r, (j, k) in enumerate(zip(j0, si)):
        a = Ss[k]['a']
        rng = h[a:j + 1].max() - l[a:j + 1].min()
        f['L2_USED'][r] = rng / A[r]
        w0 = max(a, j - 29)
        f['L3_SPEED'][r] = (h[w0:j + 1].max() - l[w0:j + 1].min()) / A[r]
        f['L4_SIGNED_TREND'][r] = sd[r] * (c[j] - o[a]) / rng if rng > 0 else np.nan
    if spec['iv'] == 'VIX':
        td = pd.DatetimeIndex(E.trade_date)
        ix = vix_s.index.searchsorted(td, 'left') - 1
        iv = np.where(ix >= 0, vix_s.to_numpy()[np.clip(ix, 0, None)], np.nan)
        f['L1_VOL_EXP'] = iv / 100.0 / np.sqrt(252.0) * E.entry.to_numpy(float) / A
    else:
        f['L1_VOL_EXP'] = E.atr5.to_numpy(float) / A
    for k, arr in f.items():
        E[k] = arr
        E[k + '_pct'] = CT.causal_pct_by_group(arr, E.main.to_numpy().astype(int), win=REF_WIN)
    E = E.iloc[WARM:].reset_index(drop=True)
    E = E[np.isfinite(E.y_clean)].reset_index(drop=True)
    return E


def usd_fn(y_adr, adr_ref, spec):
    return float(float(y_adr) * float(adr_ref) * spec['usd_pt'] - spec['cost'])


def evaluate_inst(E, spec, nq_daily):
    adr_2425 = float(E.loc[E.trade_date >= pd.Timestamp('2024-01-01'), 'adr'].median())
    if not np.isfinite(adr_2425):
        adr_2425 = float(E['adr'].median())
    day = E.trade_date.to_numpy()
    y = E.y_clean.to_numpy(float)
    h1 = pd.DatetimeIndex(E.trade_date) < HALF
    m_main = E.main.to_numpy() == 1
    m_on = E.main.to_numpy() == 0

    def arm_stat(mask):
        ym, dm = y[mask], day[mask]
        mu, pv, ci = CT.day_boot_mean(ym, dm, nboot=NBOOT, seed=SEED)
        hm = pd.DatetimeIndex(dm) < HALF
        halves = [float(ym[hm].mean()) if hm.any() else float('nan'), float(ym[~hm].mean()) if (~hm).any() else float('nan')]
        gd = pd.Series(ym).groupby(dm).sum()
        top5 = float(gd.nlargest(5).sum() / gd.sum()) if gd.sum() > 0 else float('nan')
        corr_nq = float(gd.corr(nq_daily)) if len(gd) >= 20 else float('nan')
        return dict(
            n=int(mask.sum()), days=int(len(gd)), mean=mu, p=pv, ci90=ci,
            usd_2425=usd_fn(mu, adr_2425, spec),
            wr=float((ym > 0).mean()) if len(ym) else float('nan'),
            stop_rate=float(np.isclose(ym, -STOP_ADR).mean()) if len(ym) else float('nan'),
            halves=halves, top5_share=top5, corr_nq=corr_nq,
        )

    base_main = arm_stat(m_main)
    base_on = arm_stat(m_on)
    base_all = arm_stat(np.ones(len(E), dtype=bool))

    lenses_res = {}
    for ln in LENSES:
        p_ = E[ln + '_pct'].to_numpy()
        ok = np.isfinite(p_)
        top, bot = ok & (p_ > 2 / 3), ok & (p_ < 1 / 3)
        D, pv, ci = P581.day_boot_diff(y, top, bot, day, nboot=NBOOT, seed=SEED)
        good = top if D > 0 else bot
        halves_D = [float(y[top & m].mean() - y[bot & m].mean()) for m in (h1, ~h1)]
        good_halves = [float(y[good & m].mean()) for m in (h1, ~h1)]
        gd = pd.Series(y[good]).groupby(day[good]).sum()
        top5 = float(gd.nlargest(5).sum() / gd.sum()) if gd.sum() > 0 else float('nan')
        corr_nq = float(gd.corr(nq_daily)) if len(gd) >= 20 else float('nan')
        gm = float(y[good].mean())
        lenses_res[ln] = dict(
            D=D, p=pv, ci90=ci, good='top' if D > 0 else 'bottom',
            n_good=int(good.sum()), good_mean=gm, good_usd_2425=usd_fn(gm, adr_2425, spec),
            halves_D=halves_D, good_halves=good_halves, top5_share=top5, corr_nq=corr_nq,
            main_good_usd=usd_fn(float(y[good & m_main].mean()), adr_2425, spec) if (good & m_main).any() else float('nan'),
            on_good_usd=usd_fn(float(y[good & m_on].mean()), adr_2425, spec) if (good & m_on).any() else float('nan'),
        )

    return dict(
        root=spec['root'], micro=spec['micro'], primary=spec['primary'],
        adr_2425=adr_2425, n_total=int(len(E)),
        base_main=base_main, base_on=base_on, base_all=base_all,
        lenses=lenses_res,
    )


def run():
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'result.json')
    assert not os.path.exists(rp), 'already run'

    mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        lid = S.log_look(dict(
            family=FAMILY,
            dataWindow='2016-09-09..2025-05-16 (RTY 2017-06-08..) stitched 1-min bars across ES/RTY/GC/SI/CL + 6E/6J/ZN',
            kind='EXPLORE', tests=25,
            label='Multi-instrument POC Rotation Join clean discovery: 5 primary prop markets (ES, RTY, GC, SI, CL) x 5 tests (base main + 4 within-session causal lenses), Holm 0.10 over 25; 6E/6J/ZN described',
            script='scripts/edge_plan/poc_join_multi_instrument.py',
            prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run1',
            notes=dict(k_rot=K_ROT, stop_adr=STOP_ADR, hold_min=HOLD_MIN, primary=[s['root'] for s in SPECS if s['primary']]),
        ))
        open(mk, 'w').write(str(lid) + '\n')
    lid = open(mk).read().strip()
    print(f'Logged look: {lid}', flush=True)

    # NQ C4_IMPLIED_WIDE daily P&L series (for correlation check)
    nq = pd.read_parquet(os.path.join(CT.OUT, 'part_a_fires.parquet'))
    nq_top = nq[nq['C4_IMPLIED_WIDE_pct'] > 2 / 3]
    nq_daily = nq_top.groupby('trade_date')['y_clean'].sum()
    vix_s = ZN.iv_close('VIX')

    results = {}
    for spec in SPECS:
        B = load_calib_frame(spec['root'])
        E, sm, Ss = poc_events_inst(B, spec)
        E = build_features(B, E, sm, Ss, spec, vix_s)
        E.to_parquet(os.path.join(OUT, f"fires_{spec['root']}.parquet"), index=False)
        results[spec['root']] = evaluate_inst(E, spec, nq_daily)
        del B

    # Holm over all 25 primary tests
    p_keys, p_vals = [], []
    for spec in SPECS:
        if not spec['primary']:
            continue
        r = results[spec['root']]
        p_keys.append((spec['root'], 'BASE_MAIN'))
        p_vals.append(r['base_main']['p'])
        for ln in LENSES:
            p_keys.append((spec['root'], ln))
            p_vals.append(r['lenses'][ln]['p'])
    holm_vals = QV.holm(p_vals)

    survivors = []
    for (root, tname), q in zip(p_keys, holm_vals):
        r = results[root]
        if tname == 'BASE_MAIN':
            b = r['base_main']
            b['holm'] = float(q)
            b['survives'] = bool(q < 0.10 and b['mean'] > 0 and min(b['halves']) > 0 and np.isfinite(b['top5_share']) and b['top5_share'] < 0.50 and b['usd_2425'] > 0)
            if b['survives']:
                survivors.append(f'{root}:{tname}')
        else:
            l = r['lenses'][tname]
            l['holm'] = float(q)
            l['survives'] = bool(q < 0.10 and l['halves_D'][0] * l['halves_D'][1] > 0 and min(l['good_halves']) > 0 and np.isfinite(l['top5_share']) and l['top5_share'] < 0.50 and l['good_usd_2425'] > 0)
            if l['survives']:
                survivors.append(f'{root}:{tname}')

    print('\n=== MULTI-INSTRUMENT SUMMARY (Holm 0.10 over 25 primary tests) ===', flush=True)
    for spec in SPECS:
        r = results[spec['root']]
        tag = 'PRIMARY' if spec['primary'] else 'DESCR  '
        b, bo = r['base_main'], r['base_on']
        hq = f"holm {b.get('holm', float('nan')):.3f}" if spec['primary'] else 'described'
        print(f"\n[{tag}] {r['root']} ({r['micro']}, 24-25 med ADR={r['adr_2425']:.4g}, n={r['n_total']})")
        print(f"  BASE_MAIN : n={b['n']:4d} y={b['mean']:+.5f} p={b['p']:.4f} {hq} | ${b['usd_2425']:+6.2f}/tr | halves {b['halves'][0]:+.4f}/{b['halves'][1]:+.4f} | top5 {b['top5_share']:.0%} | corrNQ {b['corr_nq']:+.2f} | {'SURVIVES' if b.get('survives') else 'no'}")
        print(f"  BASE_ON   : n={bo['n']:4d} y={bo['mean']:+.5f} p={bo['p']:.4f}          | ${bo['usd_2425']:+6.2f}/tr | halves {bo['halves'][0]:+.4f}/{bo['halves'][1]:+.4f}")
        for ln in LENSES:
            l = r['lenses'][ln]
            lq = f"holm {l.get('holm', float('nan')):.3f}" if spec['primary'] else 'described'
            print(f"  {ln:15s}: D={l['D']:+.5f} p={l['p']:.4f} {lq} | good={l['good']:6s} ${l['good_usd_2425']:+6.2f}/tr (main ${l['main_good_usd']:+6.2f}, ON ${l['on_good_usd']:+6.2f}) | halvesD {l['halves_D'][0]:+.4f}/{l['halves_D'][1]:+.4f} | top5 {l['top5_share']:.0%} | corrNQ {l['corr_nq']:+.2f} | {'SURVIVES' if l.get('survives') else 'no'}")

    print('\nSURVIVORS:', survivors, flush=True)
    json.dump(dict(look=lid, survivors=survivors, results=results), open(rp, 'w'), indent=1, default=float)


def selftest():
    ok = []
    def chk(nm, c):
        ok.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + nm)
    chk('8 specs: 5 primary (25 tests), 3 secondary', sum(s['primary'] for s in SPECS) == 5 and len(SPECS) == 8)
    chk('usd_fn computes net micro dollars accurately', abs(usd_fn(0.01, 100.0, SPECS[0]) - (1.0 * 5.0 - 2.0)) < 1e-12)
    # Check tick precision for FX / SI / CL
    for s in SPECS:
        dec = max(6, int(-np.floor(np.log10(s['tick']))) + 2)
        chk(f"{s['root']} rounding dec={dec} preserves tick {s['tick']}", round(s['tick'], dec) == s['tick'])
    print(f'{sum(ok)}/{len(ok)} checks passed')
    sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
