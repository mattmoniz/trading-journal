#!/usr/bin/env python3
"""Preregistered clean test of POC Rotation Join (docs/POC_JOIN_CLEAN_TEST_PREREG_20261215.md):
  Part A (4 tests): within-session causal day-context (signed trend, range used, 30m speed, VXN implied) on non-choked 0.12 ADR20 / 120m exit.
  Part B (4 tests): larger scaled rotations k in {0.14, 0.28, 0.42, 0.56} with scaled theta = max(theta_base, 0.05*R) and matched stop 0.5*k / 120m exit, cash-session counted (overnight + pooled described).
Holm 0.10 over all 8 tests. Stages: selftest | run.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/poc_join_clean_test.py selftest|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import good_list as G  # noqa: E402
import good_list_r2b as R2B  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import poc_join_day_context as P581  # noqa: E402
import validate as QV  # noqa: E402
import zn_auction_concession as ZN  # noqa: E402

V, Q, R2 = R2B.V, R2B.Q, R2B.R2
FAMILY = CLAIM = 'poc_join_clean_test_20261215'
PREREG = 'docs/POC_JOIN_CLEAN_TEST_PREREG_20261215.md'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'poc_join_clean_test')
A_VARS = ['C1_SIGNED_TREND', 'C2_USED_WITHIN', 'C3_SPEED_WITHIN', 'C4_IMPLIED_WIDE']
KS = (0.14, 0.28, 0.42, 0.56)
REF_WIN_SESS = 1500
WARM = 1000
NBOOT = 2000
SEED = 584_001
HALF = pd.Timestamp('2021-01-01')
LATE = pd.Timestamp('2023-01-01')


def usd_at(y_adr, adr):
    return float(2.0 * (float(y_adr) * float(adr) - float(Q.COST)))


def causal_pct_by_group(x, grp, win=REF_WIN_SESS):
    """Strictly causal percentile rank of x[i] among the previous `win` finite rows sharing grp[i]."""
    x = np.asarray(x, float)
    grp = np.asarray(grp)
    out = np.full(len(x), np.nan)
    hist = {}
    for i in range(len(x)):
        g = grp[i]
        buf = hist.setdefault(g, [])
        xi = x[i]
        if np.isfinite(xi):
            if buf:
                ref = np.asarray(buf[-win:], float)
                out[i] = float((ref < xi).mean() + 0.5 * (ref == xi).mean())
            buf.append(xi)
    return out


def day_boot_mean(y, day, nboot=NBOOT, seed=SEED):
    """Two-sided day-blocked bootstrap for mean(y) != 0. Returns (mean, p_two_sided, [ci05, ci95])."""
    y = np.asarray(y, float)
    ok = np.isfinite(y)
    y = y[ok]
    day = np.asarray(day)[ok]
    if len(y) == 0:
        return float('nan'), 1.0, [float('nan'), float('nan')]
    days, inv = np.unique(day, return_inverse=True)
    nd = len(days)
    sy = np.bincount(inv, weights=y, minlength=nd)
    ny = np.bincount(inv, minlength=nd).astype(float)
    mu = float(sy.sum() / ny.sum())
    rng = np.random.default_rng(seed)
    bs = np.empty(nboot)
    for k in range(nboot):
        ix = rng.integers(0, nd, nd)
        bs[k] = sy[ix].sum() / ny[ix].sum()
    p = min(1.0, 2.0 * min((bs <= 0).mean(), (bs >= 0).mean()))
    p = max(p, 1.0 / nboot)
    return mu, float(p), [float(np.quantile(bs, 0.05)), float(np.quantile(bs, 0.95))]


def poc_events_scaled(B, k, tag):
    """Real detectSignalEvents via r2b_js_events.mjs with R = k*ADR20 and theta = max(theta_base, 0.05*R)."""
    sm, Ss = G.sessions(B)
    ns = B.ns.to_numpy()
    o, h, l, c, v = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close', 'volume'))
    adr = Q.adr20(B)
    adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float)))
    med = [float(np.median(h[s['a']:s['b']] - l[s['a']:s['b']])) for s in Ss]
    os.makedirs(OUT, exist_ok=True)
    fin = os.path.join(OUT, f'poc_in_{tag}.jsonl')
    fout = os.path.join(OUT, f'poc_out_{tag}.jsonl')
    keep = {}
    with open(fin, 'w') as fh:
        for i, s in enumerate(Ss):
            A = adr.get(s['td'], np.nan)
            if not (s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and i >= 20):
                continue
            a, b = s['a'], s['b']
            th_base = max(0.25, float(np.median(med[max(0, i - R2B.THETA_N):i])))
            R_val = round(float(k * A), 2)
            th_val = max(th_base, round(0.05 * R_val, 2))
            t = str(pd.Timestamp(s['td']).date())
            keep[t] = (a, pd.Timestamp(s['td']), A)
            fh.write(json.dumps(dict(
                t=t, R=R_val, mode='fixed', theta=th_val,
                o=np.round(o[a:b], 2).tolist(), h=np.round(h[a:b], 2).tolist(),
                l=np.round(l[a:b], 2).tolist(), c=np.round(c[a:b], 2).tolist(),
                v=v[a:b].tolist()
            )) + '\n')
    r = subprocess.run(['node', R2B.JS, 'poc', fin, fout], cwd=V.ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('node worker failed: ' + r.stderr[-400:])
    rows = []
    for line in open(fout):
        e = json.loads(line)
        a, td, A = keep[e['t']]
        j = a + int(e['i'])
        m = int(sm[j])
        rows.append(dict(
            cell=f'POC_K{k}', ns=int(ns[j]), trade_date=td, adr=A,
            s=1 if e['d'] == 'UP' else -1, mag=1.0 if 570 <= m < 960 else 0.0
        ))
    os.remove(fin)
    print(f'POC_K{k}: sessions {len(keep)}, events {len(rows)} ({r.stdout.strip().splitlines()[-1]})', flush=True)
    return pd.DataFrame(rows)


def part_a_features(B, Z):
    """Causal features for Part A using only bars <= fire bar and prior-day VXN close."""
    sm, Ss = G.sessions(B)
    ns = B.ns.to_numpy()
    o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close'))
    j0 = np.searchsorted(ns, Z.ns.to_numpy())
    assert (ns[j0] == Z.ns.to_numpy()).all(), 'fire bar not found'
    starts = np.array([s['a'] for s in Ss])
    si = np.searchsorted(starts, j0, 'right') - 1
    A = Z.adr.to_numpy(float)
    s_dir = Z.s.to_numpy(float)
    f = {n: np.full(len(Z), np.nan) for n in A_VARS}
    for r, (j, k) in enumerate(zip(j0, si)):
        a = Ss[k]['a']
        rng_so_far = h[a:j + 1].max() - l[a:j + 1].min()
        f['C2_USED_WITHIN'][r] = rng_so_far / A[r]
        w0 = max(a, j - 29)
        f['C3_SPEED_WITHIN'][r] = (h[w0:j + 1].max() - l[w0:j + 1].min()) / A[r]
        f['C1_SIGNED_TREND'][r] = s_dir[r] * (c[j] - o[a]) / rng_so_far if rng_so_far > 0 else np.nan
    td = pd.DatetimeIndex(Z.trade_date)
    vxn_s = ZN.iv_close('VXN')
    ix = vxn_s.index.searchsorted(td, 'left') - 1
    vxn = np.where(ix >= 0, vxn_s.to_numpy()[np.clip(ix, 0, None)], np.nan)
    f['C4_IMPLIED_WIDE'] = vxn / 100.0 / np.sqrt(252.0) * Z.entry.to_numpy(float) / A
    return pd.DataFrame(f)


def summarize_arm(y, day, stop_val):
    """Describe one arm (mean, p, ci90, halves, thirds, late, top5, median, stop_rate, USD)."""
    ok = np.isfinite(y)
    y = y[ok]
    day = day[ok]
    mu, p, ci = day_boot_mean(y, day, nboot=NBOOT, seed=SEED)
    td = pd.DatetimeIndex(day)
    h1 = td < HALF
    lt = td >= LATE
    halves = [float(y[h1].mean()) if h1.any() else float('nan'), float(y[~h1].mean()) if (~h1).any() else float('nan')]
    th = np.array_split(np.arange(len(y)), 3)
    thirds = [float(y[t].mean()) if len(t) else float('nan') for t in th]
    gd = pd.Series(y).groupby(day).sum()
    top5 = float(gd.nlargest(5).sum() / gd.sum()) if gd.sum() > 0 else float('nan')
    return dict(
        n=int(len(y)), sessions=int(len(gd)), mean=mu, p=p, ci90=ci,
        usd638=usd_at(mu, R2.ADRS[0]), usd910=usd_at(mu, R2.ADRS[1]),
        median_usd638=usd_at(float(np.median(y)), R2.ADRS[0]) if len(y) else float('nan'),
        win_rate=float((y > 0).mean()) if len(y) else float('nan'),
        stop_rate=float(np.isclose(y, -stop_val).mean()) if len(y) else float('nan'),
        halves=halves, thirds=thirds,
        late_n=int(lt.sum()), late_mean=float(y[lt].mean()) if lt.any() else float('nan'),
        late_usd638=usd_at(float(y[lt].mean()), R2.ADRS[0]) if lt.any() else float('nan'),
        top5_share=top5,
    )


def run():
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'result.json')
    assert not os.path.exists(rp), 'already run'

    mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        look_id = S.log_look(dict(
            family=FAMILY,
            dataWindow='2016-09-09..2025-05-16 NQ stitched 1-min bars',
            kind='EXPLORE',
            tests=len(A_VARS) + len(KS),
            label='POC Rotation Join clean test: 4 within-session causal day-context tests (0.12 ADR20 / 120m) + 4 scaled larger-rotation cash tests (k=0.14..0.56, scaled theta, matched stop 0.5k / 120m), Holm 0.10 over 8',
            script='scripts/edge_plan/poc_join_clean_test.py',
            prereg=PREREG,
            claimSlug=CLAIM,
            ref=f'{FAMILY}_run1',
            notes=dict(a_vars=A_VARS, ks=list(KS)),
        ))
        open(mk, 'w').write(str(look_id) + '\n')
    look_id = open(mk).read().strip()
    print(f'Logged look: {look_id}', flush=True)

    B = V.frame('NQ', 'calib')

    # --- PART A ---
    print('\n=== PART A: Within-session causal day context (stop 0.12 ADR20, 120m) ===', flush=True)
    Z = pd.read_parquet(os.path.join(R2B.OUT, 'rides_POC_JOIN.parquet')).sort_values('ns').reset_index(drop=True)
    Z['y_clean'] = R2B.live_exit_each(B, Z, stop=0.12, minutes=120)
    Z['y_live'] = R2B.live_exit_each(B, Z, stop=0.04, minutes=60)
    F = part_a_features(B, Z)
    Z = pd.concat([Z, F], axis=1)
    sess_grp = Z.mag.to_numpy().astype(int)
    for vn in A_VARS:
        Z[vn + '_pct'] = causal_pct_by_group(Z[vn].to_numpy(), sess_grp, win=REF_WIN_SESS)
    Z = Z.iloc[WARM:].reset_index(drop=True)
    Z = Z[np.isfinite(Z.y_clean)].reset_index(drop=True)
    Z.to_parquet(os.path.join(OUT, 'part_a_fires.parquet'))

    day_a = Z.trade_date.to_numpy()
    y_a = Z.y_clean.to_numpy()
    h1_a = pd.DatetimeIndex(Z.trade_date) < HALF
    pooled_a = float(y_a.mean())
    print(f"Part A fires: {len(Z)} on {Z.trade_date.nunique()} days | pooled y_clean {pooled_a:+.5f} ADR20 (${usd_at(pooled_a, R2.ADRS[0]):+.2f} @ 638, ${usd_at(pooled_a, R2.ADRS[1]):+.2f} @ 910) | stop_rate {np.isclose(y_a, -0.12).mean():.1%}", flush=True)

    res_a = {}
    for vn in A_VARS:
        p_ = Z[vn + '_pct'].to_numpy()
        ok = np.isfinite(p_)
        top, bot, mid = ok & (p_ > 2 / 3), ok & (p_ < 1 / 3), ok & (p_ >= 1 / 3) & (p_ <= 2 / 3)
        D, pv, ci = P581.day_boot_diff(y_a, top, bot, day_a, nboot=NBOOT, seed=SEED)
        good = top if D > 0 else bot
        halves_D = [float(y_a[top & m].mean() - y_a[bot & m].mean()) for m in (h1_a, ~h1_a)]
        good_halves = [float(y_a[good & m].mean()) for m in (h1_a, ~h1_a)]
        gd = pd.Series(y_a[good]).groupby(day_a[good]).sum()
        top5 = float(gd.nlargest(5).sum() / gd.sum()) if gd.sum() > 0 else float('nan')
        split = {}
        for lab, m in (('cash', Z.mag.to_numpy() == 1), ('overnight', Z.mag.to_numpy() == 0)):
            split[lab] = dict(
                n_top=int((top & m).sum()), n_bot=int((bot & m).sum()),
                D=float(y_a[top & m].mean() - y_a[bot & m].mean()),
                good=float(y_a[good & m].mean()),
                good_usd638=usd_at(float(y_a[good & m].mean()), R2.ADRS[0]),
            )
        good_mean = float(y_a[good].mean())
        res_a[vn] = dict(
            D=D, p=pv, ci90=ci,
            n_top=int(top.sum()), n_bot=int(bot.sum()),
            top_cash_pct=float(Z.loc[top, 'mag'].mean()), bot_cash_pct=float(Z.loc[bot, 'mag'].mean()),
            y_top=float(y_a[top].mean()), y_mid=float(y_a[mid].mean()), y_bot=float(y_a[bot].mean()),
            good='top' if D > 0 else 'bottom',
            good_usd638=usd_at(good_mean, R2.ADRS[0]), good_usd910=usd_at(good_mean, R2.ADRS[1]),
            halves_D=halves_D, good_halves=good_halves, top5_share=top5,
            ride_D=float(Z.ride[top].mean() - Z.ride[bot].mean()),
            live_D=float(np.nanmean(Z.y_live[top]) - np.nanmean(Z.y_live[bot])),
            split=split,
        )

    # --- PART B ---
    print('\n=== PART B: Larger scaled rotations with scaled theta & matched exit (stop 0.5k, 120m) ===', flush=True)
    res_b = {}
    for k in KS:
        E = poc_events_scaled(B, k, tag=f'k{k}').sort_values('ns').reset_index(drop=True)
        E.to_parquet(os.path.join(OUT, f'events_k{k}.parquet'))
        stop_k = 0.5 * k
        E['y_matched'] = R2B.live_exit_each(B, E, stop=stop_k, minutes=120)
        Z_ride = V.rides(B, E, 0, R2.K, R2.HZ)
        r_ride = R2.stat(Z_ride)
        cash_m = E.mag.to_numpy() == 1
        on_m = E.mag.to_numpy() == 0
        cash_s = summarize_arm(E.loc[cash_m, 'y_matched'].to_numpy(), E.loc[cash_m, 'trade_date'].to_numpy(), stop_k)
        on_s = summarize_arm(E.loc[on_m, 'y_matched'].to_numpy(), E.loc[on_m, 'trade_date'].to_numpy(), stop_k)
        pool_s = summarize_arm(E['y_matched'].to_numpy(), E['trade_date'].to_numpy(), stop_k)
        res_b[str(k)] = dict(
            k=k, stop_adr=stop_k, pts_at_910=round(k * 910.4, 1),
            cash=cash_s, overnight=on_s, pooled=pool_s,
            ride_effect=r_ride['effect'], ride_p=r_ride['p'],
            ride_cash=float(Z_ride.loc[Z_ride.mag == 1, 'ride'].mean()),
            ride_on=float(Z_ride.loc[Z_ride.mag == 0, 'ride'].mean()),
        )

    # --- HOLM OVER ALL 8 COUNTED TESTS ---
    all_ps = [res_a[v]['p'] for v in A_VARS] + [res_b[str(k)]['cash']['p'] for k in KS]
    holm_all = QV.holm(all_ps)

    print('\n=== SUMMARY (Holm 0.10 over all 8 counted tests) ===', flush=True)
    survivors_a = []
    for vn, q in zip(A_VARS, holm_all[:len(A_VARS)]):
        r = res_a[vn]
        r['holm'] = float(q)
        r['survives'] = bool(
            q < 0.10
            and r['halves_D'][0] * r['halves_D'][1] > 0
            and min(r['good_halves']) > 0
            and r['good_usd638'] >= 5.0
        )
        if r['survives']:
            survivors_a.append(vn)
        print(
            f"[A] {vn:16s} D {r['D']:+.5f} p {r['p']:.4f} holm {q:.4f} | good={r['good']:6s} ${r['good_usd638']:+.2f}@638 (${r['good_usd910']:+.2f}@910) | "
            f"halves D {r['halves_D'][0]:+.4f}/{r['halves_D'][1]:+.4f} | cash% top/bot {r['top_cash_pct']:.0%}/{r['bot_cash_pct']:.0%} | "
            f"cash good ${r['split']['cash']['good_usd638']:+.2f}, ON good ${r['split']['overnight']['good_usd638']:+.2f} | {'SURVIVES' if r['survives'] else 'no'}",
            flush=True,
        )

    survivors_b = []
    for k, q in zip(KS, holm_all[len(A_VARS):]):
        r = res_b[str(k)]
        c = r['cash']
        o = r['overnight']
        r['holm'] = float(q)
        r['survives'] = bool(
            q < 0.10
            and c['halves'][0] * c['halves'][1] > 0
            and c['mean'] > 0
            and min(c['thirds']) > 0
            and np.isfinite(c['top5_share']) and c['top5_share'] < 0.50
            and c['usd638'] >= 5.0
        )
        if r['survives']:
            survivors_b.append(k)
        print(
            f"[B] k={k:4.2f} (~{r['pts_at_910']:5.1f}pt) CASH n {c['n']:4d} mean {c['mean']:+.5f} p {c['p']:.4f} holm {q:.4f} | "
            f"${c['usd638']:+.2f}@638 (${c['usd910']:+.2f}@910) med ${c['median_usd638']:+.2f} WR {c['win_rate']:.1%} stop {c['stop_rate']:.1%} | "
            f"halves {c['halves'][0]:+.4f}/{c['halves'][1]:+.4f} thirds {'/'.join(f'{x:+.3f}' for x in c['thirds'])} top5 {c['top5_share']:.0%} | "
            f"ON n {o['n']:4d} ${o['usd638']:+.2f}@638 | {'SURVIVES' if r['survives'] else 'no'}",
            flush=True,
        )

    out_obj = dict(
        look=look_id,
        part_a=res_a,
        part_b=res_b,
        survivors_a=survivors_a,
        survivors_b=survivors_b,
    )
    json.dump(out_obj, open(rp, 'w'), indent=1, default=float)


def selftest():
    ok = []
    def chk(nm, cnd):
        ok.append(bool(cnd))
        print(('PASS ' if cnd else 'FAIL ') + nm)

    # 1. Within-session causal percentile does not mix groups or peek ahead
    x = np.array([10.0, 1.0, 20.0, 2.0, 15.0, 3.0])
    g = np.array([1, 0, 1, 0, 1, 0])
    p = causal_pct_by_group(x, g, win=10)
    chk('within-group causal pct: first of each group is NaN', np.isnan(p[0]) and np.isnan(p[1]))
    chk('within-group causal pct: group 1 ranks [10,20,15] -> [nan, 1.0, 0.5]', p[2] == 1.0 and abs(p[4] - 0.5) < 1e-12)
    chk('within-group causal pct: group 0 ranks [1,2,3] -> [nan, 1.0, 1.0]', p[3] == 1.0 and p[5] == 1.0)

    # 2. Day-blocked bootstrap mean detects signal and ignores null
    rng = np.random.default_rng(7)
    nd = 400
    day = np.repeat(np.arange(nd), 3)
    y0 = rng.normal(0, 1, nd * 3)
    y0 = y0 - y0.mean()
    mu0, p0, _ = day_boot_mean(y0, day, nboot=400, seed=7)
    mu1, p1, _ = day_boot_mean(y0 + 0.35, day, nboot=400, seed=7)
    chk('day_boot_mean null not tiny', p0 > 0.05)
    chk('day_boot_mean +0.35 detected', mu1 > 0.2 and p1 < 0.01)

    print(f'{sum(ok)}/{len(ok)} checks passed')
    sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
