#!/usr/bin/env python3
"""9-year loss-shape, stop-width, hold-time & vol-context audit of RTH_FLUSH and GLOBEX_FLUSH (docs/FLUSH_LOSS_SHAPE_PREREG_20261215.md).
6 counted tests (Holm 0.10 across all 6), calibration 2016-09-09..2025-05-16 ONLY (no held-back data).
Parity-checked against server/services/flushMechanics.js in selftest.
Stages: selftest | run.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/flush_loss_shape.py selftest|run"""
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

Q, R2 = V.Q, R2B.R2
FAMILY = CLAIM = 'flush_loss_shape_20261215'
PREREG = 'docs/FLUSH_LOSS_SHAPE_PREREG_20261215.md'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'flush_loss_shape')
BAL_BARS = 30
THRESH_ADR = 0.08          # 50pt / 638 = 0.0784 -> 0.08 ADR20 scale-consistent threshold
HALF = pd.Timestamp('2021-01-01')
NBOOT, SEED = 2000, 589_001


def balance_and_resolution(h, l, c, thresh):
    """Exact port of server/services/flushMechanics.js computeBalanceAndResolution (verified in selftest)."""
    n = len(c)
    if n <= BAL_BARS:
        return None
    bh = float(h[:BAL_BARS].max())
    bl = float(l[:BAL_BARS].min())
    for i in range(BAL_BARS, n):
        if c[i] > bh + thresh:
            return i, 1, float(c[i]), bl, bh, bl
        if c[i] < bl - thresh:
            return i, -1, float(c[i]), bh, bh, bl
    return None


def walk_exit_flush(ns, o, h, l, c, kk, sm, j0, side, adr, struct_stop_dist, stop_cap_adr, hold_min, hard_end_min):
    """Zero-contiguity-lookahead exit walker: enters at next bar's open (j0+1, same contract, <=5m gap),
    walks real bars up to `hold_min` wall-clock minutes or `hard_end_min` ET clock (stops before >30m halt)."""
    j = int(j0) + 1
    n_b = len(ns)
    if j >= n_b or kk[j] != kk[j0] or (ns[j] - ns[j0]) > 5 * V.NS:
        return np.nan, np.nan, np.nan, False
    en = o[j]
    st_dist = struct_stop_dist if stop_cap_adr is None else min(struct_stop_dist, stop_cap_adr * adr)
    if not (np.isfinite(st_dist) and st_dist > 0):
        return np.nan, np.nan, np.nan, False
    end_ns = ns[j] + hold_min * V.NS
    i = j
    hit = False
    last_i = j
    max_adv = 0.0
    max_fav = 0.0
    while i < n_b and ns[i] < end_ns and kk[i] == kk[j]:
        if i > j and (ns[i] - ns[i - 1]) > 30 * V.NS:
            break
        # Hard session end check
        if hard_end_min is not None:
            m_now = int(sm[i])
            if hard_end_min >= 900 and m_now >= hard_end_min:  # RTH hard flat 15:55
                last_i = i
                break
            if hard_end_min < 600 and (hard_end_min <= m_now < 960):  # GBX hard flat 09:25
                last_i = i
                break
        adv = (en - l[i]) if side > 0 else (h[i] - en)
        fav = (h[i] - en) if side > 0 else (en - l[i])
        if adv > max_adv:
            max_adv = adv
        if fav > max_fav:
            max_fav = fav
        if adv >= st_dist:
            hit = True
            break
        last_i = i
        i += 1
    pts = -st_dist if hit else side * (c[last_i] - en)
    return float(pts / adr), float(max_adv / adr), float(max_fav / adr), bool(hit)


def build_events(B):
    """Build RTH_FLUSH and GLOBEX_FLUSH (CONT + REV) events across all calibration sessions using exact live mechanics."""
    sm, Ss = G.sessions(B)
    P, _, _ = G.profiles(B, Ss)
    ns = B.ns.to_numpy()
    o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close'))
    kk = B.contract.to_numpy()
    adr_s = Q.adr20(B)
    adr_map = dict(zip(adr_s.index.to_numpy(), adr_s.to_numpy(float)))
    vxn_s = ZN.iv_close('VXN')

    rth_rows, gbx_rows = [], []
    for i, s in enumerate(Ss):
        A = adr_map.get(s['td'], np.nan)
        if not (s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and i >= 20):
            continue
        td = pd.Timestamp(s['td'])
        thresh = THRESH_ADR * A
        ix_v = vxn_s.index.searchsorted(td, 'left') - 1
        vxn = float(vxn_s.iloc[ix_v]) if ix_v >= 0 else np.nan

        # --- RTH_FLUSH ---
        r_idx = s['r']
        on_idx = s['on']
        if len(r_idx) >= 45:
            mr = sm[r_idx]
            ib_m = mr < 630
            ib_trig = None
            if ib_m.sum() >= 30:
                ib_hi = float(h[r_idx[ib_m]].max())
                ib_lo = float(l[r_idx[ib_m]].min())
                for k_i in range(len(r_idx)):
                    if mr[k_i] < 630:
                        continue
                    if c[r_idx[k_i]] > ib_hi or c[r_idx[k_i]] < ib_lo:
                        ib_trig = k_i
                        break
            on_trig = None
            o2 = on_idx[sm[on_idx] < 570] if len(on_idx) else np.array([], dtype=int)
            if len(o2):
                onh, onl = float(h[o2].max()), float(l[o2].min())
                for k_i in range(len(r_idx)):
                    if mr[k_i] < 575:  # RTH open dead zone 09:30-09:34
                        continue
                    if c[r_idx[k_i]] > onh or c[r_idx[k_i]] < onl:
                        on_trig = k_i
                        break
            trig = None
            src = None
            if ib_trig is not None and on_trig is not None:
                trig, src = (ib_trig, 'IB') if ib_trig <= on_trig else (on_trig, 'ON')
            elif ib_trig is not None:
                trig, src = ib_trig, 'IB'
            elif on_trig is not None:
                trig, src = on_trig, 'ON'
            if trig is not None and trig + 1 + BAL_BARS < len(r_idx):
                post = r_idx[trig + 1:]
                res = balance_and_resolution(h[post], l[post], c[post], thresh)
                if res is not None:
                    ri, side, epx, spx, bhi, blo = res
                    j0 = int(post[ri])
                    if sm[j0] < 950:  # at least 5m before 15:55 flat
                        st_dist = abs(epx - spx)
                        rth_rows.append(dict(
                            trade_date=td, ns=int(ns[j0]), j0=j0, s=side, entry=epx,
                            struct_stop=st_dist, adr=A, src=src, vxn=vxn,
                            c4=vxn / 100.0 / np.sqrt(252.0) * epx / A if np.isfinite(vxn) else np.nan,
                        ))

        # --- GLOBEX_FLUSH ---
        # Prior session's RTH profile VAH/VAL from G.profiles (keyed 'D|<session_idx>')
        prev_p = P.get(f'D|{i - 1}') if i > 0 else None
        if prev_p is not None and len(on_idx) >= 45:
            vah, val = prev_p.get('vah'), prev_p.get('val')
            if vah is not None and val is not None and np.isfinite(vah) and np.isfinite(val):
                dep_i, dep_dir = None, None
                for k_i in range(len(on_idx)):
                    ci = c[on_idx[k_i]]
                    if ci > vah:
                        dep_i, dep_dir = k_i, 1
                        break
                    if ci < val:
                        dep_i, dep_dir = k_i, -1
                        break
                if dep_i is not None and dep_i + 1 + BAL_BARS < len(on_idx):
                    post = on_idx[dep_i + 1:]
                    res = balance_and_resolution(h[post], l[post], c[post], thresh)
                    if res is not None:
                        ri, side, epx, spx, bhi, blo = res
                        j0 = int(post[ri])
                        mode = 'CONT' if side == dep_dir else 'REV'
                        st_dist = abs(epx - spx)
                        gbx_rows.append(dict(
                            trade_date=td, ns=int(ns[j0]), j0=j0, s=side, entry=epx,
                            struct_stop=st_dist, adr=A, mode=mode, vxn=vxn,
                            c4=vxn / 100.0 / np.sqrt(252.0) * epx / A if np.isfinite(vxn) else np.nan,
                        ))

    return pd.DataFrame(rth_rows), pd.DataFrame(gbx_rows), (ns, o, h, l, c, kk, sm)


def score_df(df, arrays, hard_end_min):
    ns, o, h, l, c, kk, sm = arrays
    stops = [('struct', None), ('0.06', 0.06), ('0.08', 0.08), ('0.10', 0.10), ('0.12', 0.12)]
    holds = [30, 45, 60, 120, 360]
    for sl, sv in stops:
        for hm in holds:
            ys, maes, mfes, hits = [], [], [], []
            for r in df.itertuples():
                y, mae, mfe, hit = walk_exit_flush(ns, o, h, l, c, kk, sm, r.j0, r.s, r.adr, r.struct_stop, sv, hm, hard_end_min)
                ys.append(y); maes.append(mae); mfes.append(mfe); hits.append(hit)
            df[f'y_{sl}_{hm}'] = ys
            if hm in (60, 120) and sl in ('struct', '0.10'):
                df[f'mae_{sl}_{hm}'] = maes
                df[f'hit_{sl}_{hm}'] = hits
    df['c4_pct'] = CT.causal_pct_by_group(df['c4'].to_numpy(float), np.ones(len(df), dtype=int), win=500)
    return df


def summarize_y(df, col):
    ok = np.isfinite(df[col].to_numpy(float))
    sub = df[ok].reset_index(drop=True)
    y = sub[col].to_numpy(float)
    day = sub.trade_date.to_numpy()
    mu, pv, ci = CT.day_boot_mean(y, day, nboot=NBOOT, seed=SEED)
    u638 = 2.0 * (y * R2.ADRS[0] - float(Q.COST))
    u910 = 2.0 * (y * R2.ADRS[1] - float(Q.COST))
    dt = pd.to_datetime(sub.trade_date)
    h1 = dt < HALF
    halves = [float(y[h1].mean()) if h1.any() else np.nan, float(y[~h1].mean()) if (~h1).any() else np.nan]
    d_ser = pd.Series(u638).groupby(dt).sum()
    m_ser = pd.Series(u638).groupby(dt.dt.to_period('M')).sum()
    y_ser = pd.Series(u638).groupby(dt.dt.year).sum()
    w3 = set(d_ser.nsmallest(3).index)
    ex3 = float(u638[~dt.isin(w3)].mean())
    dd638 = float((d_ser.cumsum() - d_ser.cumsum().cummax()).min()) if len(d_ser) else 0.0
    top5 = float(d_ser.nlargest(5).sum() / d_ser.sum()) if d_ser.sum() > 0 else float('nan')
    return dict(
        n=int(len(sub)), days=int(len(d_ser)), mean_y=float(mu), p=float(pv), ci90=ci,
        usd638=float(u638.mean()), usd910=float(u910.mean()), exW3_638=ex3,
        tr_wr=float((u638 > 0).mean()), day_wr=float((d_ser > 0).mean()),
        mon_wr=float((m_ser > 0).mean()), yr_pos=f"{int((y_ser > 0).sum())}/{len(y_ser)}",
        halves=halves, top5_share=top5, dd638=dd638,
    )


def run():
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'result.json')
    assert not os.path.exists(rp), 'already run'

    mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        lid = S.log_look(dict(
            family=FAMILY,
            dataWindow='2016-09-09..2025-05-16 NQ stitched 1-min bars (calibration only)',
            kind='EXPLORE', tests=6,
            label='RTH_FLUSH and GLOBEX_FLUSH 9-year loss-shape, stop-width (structural vs 0.10 ADR20), hold-time & C4_IMPLIED_WIDE audit, Holm 0.10 over 6',
            script='scripts/edge_plan/flush_loss_shape.py', prereg=PREREG, claimSlug=CLAIM,
            ref=f'{FAMILY}_run1', notes=dict(thresh_adr=THRESH_ADR),
        ))
        open(mk, 'w').write(str(lid) + '\n')
    lid = open(mk).read().strip()
    print('Logged look:', lid, flush=True)

    B = V.frame('NQ', 'calib')
    rth_df, gbx_df, arrays = build_events(B)
    rth_df = score_df(rth_df, arrays, hard_end_min=955)   # 15:55 ET
    gbx_df = score_df(gbx_df, arrays, hard_end_min=565)   # 09:25 ET
    rth_df.to_parquet(os.path.join(OUT, 'rth_flush.parquet'), index=False)
    gbx_df.to_parquet(os.path.join(OUT, 'gbx_flush.parquet'), index=False)

    gbx_cont = gbx_df[gbx_df['mode'] == 'CONT'].reset_index(drop=True)
    gbx_rev = gbx_df[gbx_df['mode'] == 'REV'].reset_index(drop=True)
    print(f"Built events: RTH_FLUSH n={len(rth_df)} | GLOBEX_FLUSH CONT n={len(gbx_cont)}, REV n={len(gbx_rev)}", flush=True)

    # 6 Counted tests
    t1 = summarize_y(rth_df, 'y_struct_60')
    t2 = summarize_y(rth_df, 'y_0.10_60')
    # T3: RTH C4 split on y_0.10_60 (drop first 200 warm-up)
    rth_w = rth_df.iloc[200:].reset_index(drop=True)
    rth_w = rth_w[np.isfinite(rth_w['y_0.10_60']) & np.isfinite(rth_w['c4_pct'])].reset_index(drop=True)
    D3, p3, ci3 = P581.day_boot_diff(rth_w['y_0.10_60'].to_numpy(), (rth_w.c4_pct > 2/3).to_numpy(), (rth_w.c4_pct < 1/3).to_numpy(), rth_w.trade_date.to_numpy(), nboot=NBOOT, seed=SEED)
    t3 = dict(D=D3, p=p3, ci90=ci3, top=summarize_y(rth_w[rth_w.c4_pct > 2/3], 'y_0.10_60'), bot=summarize_y(rth_w[rth_w.c4_pct < 1/3], 'y_0.10_60'))

    t4 = summarize_y(gbx_cont, 'y_struct_120')
    t5 = summarize_y(gbx_cont, 'y_0.10_120')
    gbx_w = gbx_cont.iloc[200:].reset_index(drop=True)
    gbx_w = gbx_w[np.isfinite(gbx_w['y_0.10_120']) & np.isfinite(gbx_w['c4_pct'])].reset_index(drop=True)
    D6, p6, ci6 = P581.day_boot_diff(gbx_w['y_0.10_120'].to_numpy(), (gbx_w.c4_pct > 2/3).to_numpy(), (gbx_w.c4_pct < 1/3).to_numpy(), gbx_w.trade_date.to_numpy(), nboot=NBOOT, seed=SEED)
    t6 = dict(D=D6, p=p6, ci90=ci6, top=summarize_y(gbx_w[gbx_w.c4_pct > 2/3], 'y_0.10_120'), bot=summarize_y(gbx_w[gbx_w.c4_pct < 1/3], 'y_0.10_120'))

    counted = [('RTH_STRUCT_60m', t1), ('RTH_TIGHT_60m', t2), ('RTH_C4_SPLIT', t3), ('GBX_STRUCT_120m', t4), ('GBX_TIGHT_120m', t5), ('GBX_C4_SPLIT', t6)]
    qs = QV.holm([x[1]['p'] for x in counted])
    survivors = []

    print('\n=== 6 COUNTED TESTS (Holm 0.10) ===')
    for (nm, r), q in zip(counted, qs):
        r['holm'] = float(q)
        if 'D' in r:
            g_arm = r['top'] if r['D'] > 0 else r['bot']
            surv = bool(q < 0.10 and min(g_arm['halves']) > 0 and g_arm['usd638'] >= 5.0 and np.isfinite(g_arm['top5_share']) and g_arm['top5_share'] < 0.50)
            r['survives'] = surv
            print(f"  {nm:16s}: D={r['D']:+.5f} p={r['p']:.4f} holm={q:.4f} | top ${r['top']['usd638']:+6.2f} (n={r['top']['n']}) vs bot ${r['bot']['usd638']:+6.2f} (n={r['bot']['n']}) | {'SURVIVES' if surv else 'no'}")
        else:
            surv = bool(q < 0.10 and r['mean_y'] > 0 and min(r['halves']) > 0 and r['usd638'] >= 5.0 and np.isfinite(r['top5_share']) and r['top5_share'] < 0.50)
            r['survives'] = surv
            print(f"  {nm:16s}: n={r['n']:4d} y={r['mean_y']:+.5f} p={r['p']:.4f} holm={q:.4f} | @638 ${r['usd638']:+6.2f} (exW3 ${r['exW3_638']:+6.2f}, @910 ${r['usd910']:+6.2f}) | tr={r['tr_wr']:.0%} day={r['day_wr']:.0%} mon={r['mon_wr']:.0%} yr={r['yr_pos']} | halves {r['halves'][0]:+.4f}/{r['halves'][1]:+.4f} | DD ${r['dd638']:,.0f} | {'SURVIVES' if surv else 'no'}")
        if surv:
            survivors.append(nm)

    # Described Stop x Hold grids & Long/Short & Winner MAE
    for lab, df, ref_h in [('RTH_FLUSH', rth_df, 60), ('GLOBEX_FLUSH_CONT', gbx_cont, 120), ('GLOBEX_FLUSH_REV', gbx_rev, 120)]:
        print(f'\n--- DESCRIBED: {lab} (n={len(df)}, med struct_stop={float((df.struct_stop/df.adr).median()):.3f} ADR = {float((df.struct_stop/df.adr).median()*637.9):.0f}pt @638) ---')
        for sl in ('struct', '0.06', '0.08', '0.10', '0.12'):
            pts = [f"{hm:3d}m:${summarize_y(df, f'y_{sl}_{hm}')['usd638']:+5.1f}" for hm in (30, 45, 60, 120, 360)]
            print(f'  stop={sl:6s}: ' + ' | '.join(pts))
        # Long vs Short at struct & 0.10
        for sl in ('struct', '0.10'):
            l_s = summarize_y(df[df.s == 1], f'y_{sl}_{ref_h}')
            s_s = summarize_y(df[df.s == -1], f'y_{sl}_{ref_h}')
            print(f"  LONG vs SHORT ({sl}/{ref_h}m): LONG n={l_s['n']} ${l_s['usd638']:+5.1f} (mon {l_s['mon_wr']:.0%}) | SHORT n={s_s['n']} ${s_s['usd638']:+5.1f} (mon {s_s['mon_wr']:.0%})")
        # Winner MAE
        w_m = df[f'y_struct_{ref_h}'] > 0
        if w_m.any():
            wm = df.loc[w_m, f'mae_struct_{ref_h}'].dropna()
            print(f"  Winners MAE ({ref_h}m): med {wm.median():.3f} ADR ({wm.median()*637.9:.0f}pt @638), p75 {wm.quantile(0.75):.3f} ADR ({wm.quantile(0.75)*637.9:.0f}pt @638)")

    print('\nSURVIVORS:', survivors)
    json.dump(dict(look=lid, survivors=survivors, counted=dict(counted)), open(rp, 'w'), indent=1, default=float)


def selftest():
    """Verify exact parity of balance_and_resolution against server/services/flushMechanics.js on 200 random cases."""
    rng = np.random.default_rng(19)
    cases, py_out = [], []
    for _ in range(200):
        n = int(rng.integers(35, 120))
        px = 20000 + np.cumsum(rng.normal(0, 12, n))
        hi = px + rng.uniform(1, 10, n)
        lo = px - rng.uniform(1, 10, n)
        cases.append([dict(ts=str(i), high=float(a), low=float(b), close=float(c)) for i, (a, b, c) in enumerate(zip(hi, lo, px))])
        r = balance_and_resolution(hi, lo, px, 50.0)
        py_out.append([r[0], 'UP' if r[1] == 1 else 'DOWN', r[2], r[3]] if r else None)
    js_code = """
import { computeBalanceAndResolution } from './server/services/flushMechanics.js';
import fs from 'fs';
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = cases.map(b => { const r = computeBalanceAndResolution(b); return r ? [r.resolutionIdx, r.resolutionDir, r.entryPrice, r.stopPrice] : null; });
console.log(JSON.stringify(out));
"""
    p = subprocess.run(['node', '--input-type=module', '-e', js_code], cwd=ROOT, input=json.dumps(cases), capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    js_out = json.loads(p.stdout.strip())
    same = sum((a is None and b is None) or (a is not None and b is not None and a[0] == b[0] and a[1] == b[1] and abs(a[2] - b[2]) < 1e-9 and abs(a[3] - b[3]) < 1e-9) for a, b in zip(py_out, js_out))
    fired = sum(x is not None for x in js_out)
    print(f'PASS flushMechanics.js parity: {same}/{len(cases)} exact match ({fired} resolved)')
    assert same == len(cases) and fired > 50


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
