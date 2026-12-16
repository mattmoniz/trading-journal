#!/usr/bin/env python3
"""Native multi-instrument POC Rotation Join: pick on 2016-2020, check ONCE on 2021-2025-05 (docs/POC_JOIN_NATIVE_MULTI_PREREG_20261215.md).
Zero contiguity lookahead (walk_exit_clean), true CBOE IV per market (GVZ/OVX/VIX/RVX), 3 primary markets (GC, CL, ES; Holm 0.10 over 3) + RTY, SI, ZN, 6E described.
Stages: selftest | run.
Run: scripts/msm/guard.sh 3000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/poc_join_native_multi.py selftest|run"""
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
import poc_join_multi_instrument as MI  # noqa: E402
import validate as QV  # noqa: E402
import zn_auction_concession as ZN  # noqa: E402

Q = V.Q
FAMILY = CLAIM = 'poc_join_native_multi_20261215'
PREREG = 'docs/POC_JOIN_NATIVE_MULTI_PREREG_20261215.md'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'poc_join_native_multi')
PICK_END = pd.Timestamp('2020-12-31')
CHECK_START = pd.Timestamp('2021-01-01')
KS = (0.10, 0.20, 0.30)
EXITS = [(60, 0.10), (120, 0.12), (240, 0.18), (360, 0.22)]
SESS_MODES = ('main', 'overnight', 'all')
FILTERS = ('none', 'IV_TOP', 'ADR5_TOP')
REF_WIN, MIN_PICK_N, NBOOT, SEED = 1000, 80, 2000, 588_001

SPECS = [
    dict(root='GC',  micro='MGC', tick=0.10,     usd_pt=10.0,    cost=3.6,  main=(500, 810), iv='GVZ', primary=True),
    dict(root='CL',  micro='MCL', tick=0.01,     usd_pt=100.0,   cost=3.0,  main=(540, 870), iv='OVX', primary=True),
    dict(root='ES',  micro='MES', tick=0.25,     usd_pt=5.0,     cost=2.0,  main=(570, 960), iv='VIX', primary=True),
    dict(root='RTY', micro='M2K', tick=0.10,     usd_pt=5.0,     cost=2.0,  main=(570, 960), iv='RVX', primary=False),
    dict(root='SI',  micro='SIL', tick=0.005,    usd_pt=1000.0,  cost=11.6, main=(505, 805), iv='GVZ', primary=False),
    dict(root='ZN',  micro='MTN', tick=0.015625, usd_pt=100.0,   cost=2.0,  main=(500, 900), iv=None,  primary=False),
    dict(root='6E',  micro='M6E', tick=0.0001,   usd_pt=12500.0, cost=2.0,  main=(480, 900), iv=None,  primary=False),
]


def walk_exit_clean(B, E, stop_frac, hold_min):
    """Zero-contiguity-lookahead exit walker: enters at next bar's open (same contract, <= 5m gap),
    walks real bars up to `hold_min` wall-clock minutes (stops before any >30m maintenance halt or contract switch)."""
    ns = B.ns.to_numpy()
    o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close'))
    kk = B.contract.to_numpy()
    n_b = len(ns)
    out = np.full(len(E), np.nan)
    j0s = np.searchsorted(ns, E.ns.to_numpy())
    for idx, (j0, s, A) in enumerate(zip(j0s, E.s.to_numpy(), E.adr.to_numpy(float))):
        j = int(j0) + 1
        if j >= n_b or kk[j] != kk[j0] or (ns[j] - ns[j0]) > 5 * V.NS or not (np.isfinite(A) and A > 0):
            continue
        en = o[j]
        end_ns = ns[j] + hold_min * V.NS
        st_dist = stop_frac * A
        i = j
        hit = False
        last_i = j
        while i < n_b and ns[i] < end_ns and kk[i] == kk[j]:
            if i > j and (ns[i] - ns[i - 1]) > 30 * V.NS:
                break
            adv = (en - l[i]) if s > 0 else (h[i] - en)
            if adv >= st_dist:
                hit = True
                break
            last_i = i
            i += 1
        out[idx] = (-st_dist if hit else s * (c[last_i] - en)) / A
    return out


def poc_events_k(B, spec, k_rot):
    """Real detectSignalEvents with per-instrument tick, R = k_rot * ADR20, theta = max(theta_base, 0.05 * R)."""
    root, tk, (m0, m1) = spec['root'], spec['tick'], spec['main']
    dec = max(6, int(-np.floor(np.log10(tk))) + 2)
    sm, Ss = G.sessions(B)
    ns = B.ns.to_numpy()
    o, h, l, c, v = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close', 'volume'))
    adr = Q.adr20(B)
    adr_map = dict(zip(adr.index.to_numpy(), adr.to_numpy(float)))
    day_rng = pd.Series(
        [float(h[s['a']:s['b']].max() - l[s['a']:s['b']].min()) if s['b'] > s['a'] else np.nan for s in Ss],
        index=[pd.Timestamp(s['td']) for s in Ss],
    )
    atr5 = day_rng.rolling(5, min_periods=5).mean().shift(1)
    atr5_map = dict(zip(atr5.index.to_numpy(), atr5.to_numpy(float)))
    med = [float(np.median(h[s['a']:s['b']] - l[s['a']:s['b']])) for s in Ss]

    os.makedirs(OUT, exist_ok=True)
    fin = os.path.join(OUT, f'poc_in_{root}_k{k_rot}.jsonl')
    fout = os.path.join(OUT, f'poc_out_{root}_k{k_rot}.jsonl')
    keep = {}
    with open(fin, 'w') as fh:
        for i, s in enumerate(Ss):
            A = adr_map.get(s['td'], np.nan)
            if not (s['ok'] and np.isfinite(A) and A > 0 and i >= 20):
                continue
            a, b = s['a'], s['b']
            th_base = max(tk, float(np.median(med[max(0, i - R2B.THETA_N):i])))
            R_val = round(float(k_rot * A), dec)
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
        sys.exit(f'{root} k={k_rot} node worker failed: ' + r.stderr[-400:])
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
    # Entry price + causal IV_TOP and ADR5_TOP
    j0 = np.searchsorted(ns, E.ns.to_numpy())
    j1 = np.clip(j0 + 1, 0, len(ns) - 1)
    E['entry'] = o[j1]
    if spec['iv'] is not None:
        iv_s = ZN.iv_close(spec['iv'])
        ix = iv_s.index.searchsorted(pd.DatetimeIndex(E.trade_date), 'left') - 1
        iv = np.where(ix >= 0, iv_s.to_numpy()[np.clip(ix, 0, None)], np.nan)
        E['iv_exp'] = iv / 100.0 / np.sqrt(252.0) * E.entry.to_numpy(float) / E.adr.to_numpy(float)
        E['iv_pct'] = CT.causal_pct_by_group(E['iv_exp'].to_numpy(), E.main.to_numpy().astype(int), win=REF_WIN)
    else:
        E['iv_pct'] = np.nan
    E['adr5_ratio'] = E.atr5.to_numpy(float) / E.adr.to_numpy(float)
    E['adr5_pct'] = CT.causal_pct_by_group(E['adr5_ratio'].to_numpy(), E.main.to_numpy().astype(int), win=REF_WIN)
    for H, st in EXITS:
        E[f'y_{H}'] = walk_exit_clean(B, E, st, H)
    return E


def cell_mask(E, sess, flt):
    m = np.ones(len(E), dtype=bool)
    if sess == 'main':
        m &= (E.main.to_numpy() == 1)
    elif sess == 'overnight':
        m &= (E.main.to_numpy() == 0)
    if flt == 'IV_TOP':
        m &= np.isfinite(E.iv_pct.to_numpy()) & (E.iv_pct.to_numpy() > 2 / 3)
    elif flt == 'ADR5_TOP':
        m &= np.isfinite(E.adr5_pct.to_numpy()) & (E.adr5_pct.to_numpy() > 2 / 3)
    return m


def day_tstat(usd, day):
    """Fast day-clustered t-stat for pick-half ranking."""
    s = pd.Series(usd).groupby(day).sum()
    if len(s) < 20 or s.std(ddof=1) == 0:
        return -1e9
    return float(s.mean() / (s.std(ddof=1) / np.sqrt(len(s))))


def no_overlap_df(df, hold_min):
    df = df.sort_values('ns').reset_index(drop=True)
    keep = []
    free_ns = -1
    for r in df.itertuples():
        if r.ns >= free_ns:
            keep.append(r.Index)
            free_ns = r.ns + (hold_min + 1) * V.NS
    return df.iloc[keep].reset_index(drop=True)


def run():
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'result.json')
    assert not os.path.exists(rp), 'already run'

    mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        lid = S.log_look(dict(
            family=FAMILY,
            dataWindow='2016-09-09..2025-05-16 (pick 2016-2020, check 2021-2025-05) stitched 1-min bars across GC/CL/ES (primary) + RTY/SI/ZN/6E',
            kind='EXPLORE', tests=3,
            label='Native multi-instrument POC Rotation Join: pick native (k, horizon, session, IV/ADR5 filter) on 2016-2020 with zero-contiguity-lookahead walker, check ONCE on 2021-2025-05, Holm 0.10 over GC/CL/ES',
            script='scripts/edge_plan/poc_join_native_multi.py',
            prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run1',
            notes=dict(ks=list(KS), exits=EXITS, primary=['GC', 'CL', 'ES']),
        ))
        open(mk, 'w').write(str(lid) + '\n')
    lid = open(mk).read().strip()
    print(f'Logged look: {lid}', flush=True)

    nq = pd.read_parquet(os.path.join(CT.OUT, 'part_a_fires.parquet'))
    nq_daily = nq[nq['C4_IMPLIED_WIDE_pct'] > 2 / 3].groupby('trade_date')['y_clean'].sum()

    results = {}
    for spec in SPECS:
        root = spec['root']
        B = MI.load_calib_frame(root)
        frames = {}
        for k in KS:
            frames[k] = poc_events_k(B, spec, k)
        del B

        # Reference ADRs: pick-half median (for fair pick scoring) and 24-25 median (for check reporting)
        all_e = frames[0.10]
        adr_pick = float(all_e.loc[all_e.trade_date <= PICK_END, 'adr'].median())
        adr_2425 = float(all_e.loc[all_e.trade_date >= pd.Timestamp('2024-01-01'), 'adr'].median())
        if not np.isfinite(adr_2425):
            adr_2425 = float(all_e['adr'].median())

        # PICK on 2016-2020 ONLY
        best = None
        for k in KS:
            E = frames[k]
            pk = E[E.trade_date <= PICK_END].reset_index(drop=True)
            for sess in SESS_MODES:
                for flt in FILTERS:
                    if flt == 'IV_TOP' and spec['iv'] is None:
                        continue
                    m = cell_mask(pk, sess, flt)
                    if m.sum() < MIN_PICK_N:
                        continue
                    sub = pk[m]
                    for H, st in EXITS:
                        y = sub[f'y_{H}'].to_numpy(float)
                        ok = np.isfinite(y)
                        if ok.sum() < MIN_PICK_N:
                            continue
                        y_ok = y[ok]
                        d_ok = sub.trade_date.to_numpy()[ok]
                        gd = pd.Series(y_ok).groupby(d_ok).sum()
                        top5 = float(gd.nlargest(5).sum() / gd.sum()) if gd.sum() > 0 else 1.0
                        if top5 >= 0.50:
                            continue
                        tval = day_tstat(y_ok, d_ok)
                        if best is None or tval > best['pick_t']:
                            best = dict(
                                k=k, sess=sess, flt=flt, H=H, stop=st,
                                pick_n=int(ok.sum()), pick_t=tval,
                                pick_y=float(y_ok.mean()),
                                pick_usd=float((y_ok * adr_2425 * spec['usd_pt'] - spec['cost']).mean()),
                                pick_top5=top5,
                            )

        # CHECK ONCE on 2021-2025-05
        if best is None:
            results[root] = dict(root=root, micro=spec['micro'], primary=spec['primary'], picked=None)
            continue
        E_win = frames[best['k']]
        ck = E_win[E_win.trade_date >= CHECK_START].reset_index(drop=True)
        m_ck = cell_mask(ck, best['sess'], best['flt'])
        sub_ck = ck[m_ck].copy()
        ycol = f"y_{best['H']}"
        sub_ck = sub_ck[np.isfinite(sub_ck[ycol])].reset_index(drop=True)
        y_ck = sub_ck[ycol].to_numpy(float)
        d_ck = sub_ck.trade_date.to_numpy()
        usd_2425 = y_ck * adr_2425 * spec['usd_pt'] - spec['cost']
        usd_act = y_ck * sub_ck.adr.to_numpy(float) * spec['usd_pt'] - spec['cost']

        mu, p2, ci = CT.day_boot_mean(usd_2425, d_ck, nboot=NBOOT, seed=SEED)
        p1 = p2 / 2.0 if mu > 0 else 1.0 - p2 / 2.0
        gd_ck = pd.Series(usd_act).groupby(d_ck).sum()
        cum = gd_ck.cumsum()
        dd_act = float((cum - cum.cummax()).min()) if len(gd_ck) else 0.0
        top5_ck = float(gd_ck.nlargest(5).sum() / gd_ck.sum()) if gd_ck.sum() > 0 else float('nan')
        corr_nq = float(gd_ck.corr(nq_daily)) if len(gd_ck) >= 20 else float('nan')

        # No-overlap cap on check half
        no_ov = no_overlap_df(sub_ck, best['H'])
        y_no = no_ov[ycol].to_numpy(float)
        usd_no_act = y_no * no_ov.adr.to_numpy(float) * spec['usd_pt'] - spec['cost']
        usd_no_2425 = y_no * adr_2425 * spec['usd_pt'] - spec['cost']
        gd_no = pd.Series(usd_no_act).groupby(no_ov.trade_date.to_numpy()).sum()
        dd_no = float((gd_no.cumsum() - gd_no.cumsum().cummax()).min()) if len(gd_no) else 0.0

        # Described horizon profile on check half for the picked (k, sess, flt)
        h_prof = {}
        for H2, _ in EXITS:
            v2 = sub_ck[f'y_{H2}'].to_numpy(float)
            v2 = v2[np.isfinite(v2)]
            h_prof[f'{H2}m'] = float((v2 * adr_2425 * spec['usd_pt'] - spec['cost']).mean()) if len(v2) else float('nan')

        results[root] = dict(
            root=root, micro=spec['micro'], primary=spec['primary'],
            adr_pick=adr_pick, adr_2425=adr_2425,
            picked=best,
            check=dict(
                n=int(len(sub_ck)), days=int(len(gd_ck)),
                mean_y=float(y_ck.mean()),
                usd_2425=float(mu), usd_act=float(usd_act.mean()), tot_act=float(usd_act.sum()),
                ci90_2425=ci, p_one=float(p1),
                wr=float((usd_act > 0).mean()),
                max_dd_act=dd_act, worst_day_act=float(gd_ck.min()) if len(gd_ck) else 0.0,
                top5_share=top5_ck, corr_nq=corr_nq,
                no_ov_n=int(len(no_ov)), no_ov_usd_2425=float(usd_no_2425.mean()),
                no_ov_usd_act=float(usd_no_act.mean()), no_ov_tot_act=float(usd_no_act.sum()),
                no_ov_dd_act=dd_no, no_ov_worst_day=float(gd_no.min()) if len(gd_no) else 0.0,
                horizon_usd_2425=h_prof,
            ),
        )
        print(f"{root:4s} PICKED k={best['k']} {best['sess']:9s} {best['flt']:8s} H={best['H']:3d}m (pick t={best['pick_t']:+.2f}, ${best['pick_usd']:+.2f}) -> CHECK 21-25: n={len(sub_ck)} ${mu:+.2f}@24-25 (${usd_act.mean():+.2f} act) p1={p1:.4f} | no-ov ${usd_no_2425.mean():+.2f} DD ${dd_no:,.0f}", flush=True)

    # Holm over the 3 primary markets (GC, CL, ES)
    prim_roots = [s['root'] for s in SPECS if s['primary']]
    prim_ps = [results[r]['check']['p_one'] if results[r].get('check') else 1.0 for r in prim_roots]
    holm_p = QV.holm(prim_ps)
    survivors = []
    for r, q in zip(prim_roots, holm_p):
        ck = results[r].get('check')
        if not ck:
            continue
        ck['holm'] = float(q)
        ck['survives'] = bool(
            q < 0.10 and ck['usd_2425'] > 0 and ck['usd_act'] > 0
            and np.isfinite(ck['top5_share']) and ck['top5_share'] < 0.50
            and ck['no_ov_usd_2425'] > 0
        )
        if ck['survives']:
            survivors.append(r)

    print('\n=== NATIVE MULTI-INSTRUMENT SUMMARY (Pick 2016-2020 -> Check 2021-2025-05, Holm 0.10 over GC/CL/ES) ===', flush=True)
    for spec in SPECS:
        r = results[spec['root']]
        p, ck = r.get('picked'), r.get('check')
        tag = 'PRIMARY' if spec['primary'] else 'DESCR  '
        if not p or not ck:
            print(f"[{tag}] {r['root']:3s} ({r['micro']}) NO QUALIFYING PICK ON 2016-2020")
            continue
        hq = f"holm {ck['holm']:.3f}" if spec['primary'] else 'described'
        print(f"[{tag}] {r['root']:3s} ({r['micro']}) PICK: k={p['k']} {p['sess']:9s} {p['flt']:8s} {p['H']:3d}m (n={p['pick_n']}, t={p['pick_t']:+.2f}, ${p['pick_usd']:+.2f})")
        print(f"          CHECK 21-25: n={ck['n']:4d} ({ck['days']:3d}d) ${ck['usd_2425']:+6.2f}@24-25 (${ck['usd_act']:+6.2f} act, tot ${ck['tot_act']:+8,.0f}) p1={ck['p_one']:.4f} {hq} | top5 {ck['top5_share']:.0%} | corrNQ {ck['corr_nq']:+.2f} | {'SURVIVES' if ck.get('survives') else 'no'}")
        print(f"          NO-OVERLAP : n={ck['no_ov_n']:4d} ${ck['no_ov_usd_2425']:+6.2f}@24-25 (${ck['no_ov_usd_act']:+6.2f} act, tot ${ck['no_ov_tot_act']:+8,.0f}) | DD ${ck['no_ov_dd_act']:,.0f} worst ${ck['no_ov_worst_day']:+,.0f} | horizons: " + ' '.join(f'{k}:{v:+.2f}' for k, v in ck['horizon_usd_2425'].items()))

    print('\nSURVIVORS:', survivors, flush=True)
    json.dump(dict(look=lid, survivors=survivors, results=results), open(rp, 'w'), indent=1, default=float)


def selftest():
    ok = []
    def chk(nm, c):
        ok.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + nm)

    # Synthetic bars with a 5-minute missing gap inside the 120m hold: walk_exit_clean MUST NOT return NaN!
    n = 200
    t0 = np.arange(n, dtype=np.int64) * V.NS
    t0[50:] += 5 * V.NS   # 5-minute missing gap (quiet bars)
    px = 100.0 + np.linspace(0, 2.0, n)
    B = pd.DataFrame(dict(ns=t0, open=px, high=px + 0.1, low=px - 0.1, close=px, contract=['GCZ26'] * n))
    E = pd.DataFrame(dict(ns=[t0[10]], s=[1], adr=[10.0]))
    y = walk_exit_clean(B, E, stop_frac=0.12, hold_min=120)
    chk('walk_exit_clean keeps trade across 5m quiet gap (zero contiguity lookahead)', np.isfinite(y[0]) and y[0] > 0)

    # Maintenance gap (>30m): exits cleanly BEFORE the gap
    t1 = np.arange(n, dtype=np.int64) * V.NS
    t1[40:] += 60 * V.NS
    px2 = np.full(n, 100.0); px2[39] = 101.0; px2[40:] = 150.0  # huge jump across 17:00-18:00 halt
    B2 = pd.DataFrame(dict(ns=t1, open=px2, high=px2, low=px2, close=px2, contract=['GCZ26'] * n))
    E2 = pd.DataFrame(dict(ns=[t1[10]], s=[1], adr=[10.0]))
    y2 = walk_exit_clean(B2, E2, stop_frac=0.12, hold_min=120)
    chk('walk_exit_clean exits before >30m maintenance halt (never rides overnight gap)', abs(y2[0] - 0.1) < 1e-9)

    # Verify GVZ, OVX, VIX, RVX all load cleanly
    for sym in ('GVZ', 'OVX', 'VIX', 'RVX'):
        s = ZN.iv_close(sym)
        chk(f'CBOE {sym} loads cleanly (n={len(s)})', len(s) > 3000)

    print(f'{sum(ok)}/{len(ok)} checks passed')
    sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
