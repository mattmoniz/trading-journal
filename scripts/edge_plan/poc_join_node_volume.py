#!/usr/bin/env python3
"""Row 586 (docs/POC_JOIN_NODE_VOLUME_PREREG_20261215.md): does the POC rotation join fail when there is not enough volume to move the node?
Two causal readings at each saved row 581 fire: LEG_SHARE (last-60-bar volume / session volume so far) and NODE_DRIFT (session volume median now minus
60 bars earlier, signed with the trade, in ADR20). Row 581's design: top vs bottom causal tercile of y, day-blocked bootstrap, Holm 0.10 over 2.
Stages: selftest | run."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import poc_join_day_context as DC  # noqa: E402
import good_list as G  # noqa: E402
import validate as QV  # noqa: E402

V, Q, R2 = DC.V, DC.Q, DC.R2
FAMILY = CLAIM = 'poc_join_node_volume_20261215'; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'poc_join_node_volume')
FIRES = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'poc_join_day_context', 'fires.parquet')
VARS, LEG, TICK = ['LEG_SHARE', 'NODE_DRIFT'], 60, 0.25


def vol_median(diff, lo):
    """Volume median of a spread profile held as a difference array over ticks from price lo."""
    hist = np.cumsum(diff); cv = np.cumsum(hist); tot = cv[-1]
    return np.nan if tot <= 0 else lo + TICK * int(np.searchsorted(cv, tot / 2.0))


def session_readings(h, l, v, a, need):
    """For one session starting at bar a: the volume median after each bar index in `need` (absolute indices), bars a..idx, spread over high-low."""
    top = int(max(need)); lo = float(np.min(l[a:top + 1])); n = int(round((float(np.max(h[a:top + 1])) - lo) / TICK)) + 2
    diff = np.zeros(n + 1); out = {}; want = sorted(set(int(x) for x in need))
    k = 0
    for j in range(a, top + 1):
        i0, i1 = int(round((l[j] - lo) / TICK)), int(round((h[j] - lo) / TICK)); c = v[j] / (i1 - i0 + 1)
        diff[i0] += c; diff[i1 + 1] -= c
        while k < len(want) and want[k] == j:
            out[j] = vol_median(diff[:-1], lo); k += 1
    return out


def readings(B, Z):
    sm, Ss = G.sessions(B); ns = B.ns.to_numpy(); h, l, v = (B[x].to_numpy(float) for x in ('high', 'low', 'volume'))
    j0 = np.searchsorted(ns, Z.ns.to_numpy()); assert (ns[j0] == Z.ns.to_numpy()).all(), 'fire bar not found'
    starts = np.array([s['a'] for s in Ss]); si = np.searchsorted(starts, j0, 'right') - 1; cv = np.cumsum(v)
    share, drift = np.full(len(Z), np.nan), np.full(len(Z), np.nan); A = Z.adr.to_numpy(float); s = Z.s.to_numpy(float)
    for k in np.unique(si):
        rows = np.flatnonzero(si == k); a = Ss[k]['a']; ok = rows[j0[rows] - LEG >= a]
        if not len(ok): continue
        med = session_readings(h, l, v, a, np.r_[j0[ok], j0[ok] - LEG])
        for r in ok:
            j = j0[r]; tot = cv[j] - (cv[a - 1] if a > 0 else 0.0); leg = cv[j] - cv[j - LEG]
            share[r] = leg / tot if tot > 0 else np.nan; drift[r] = s[r] * (med[j] - med[j - LEG]) / A[r]
    return pd.DataFrame(dict(LEG_SHARE=share, NODE_DRIFT=drift))


def run():
    os.makedirs(OUT, exist_ok=True); rp, mk = os.path.join(OUT, 'result.json'), os.path.join(OUT, 'look.txt'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='row 581 saved POC_JOIN fires (NQ calib years), no new outcome', kind='EXPLORE', tests=2, script='scripts/edge_plan/poc_join_node_volume.py',
                            prereg='docs/POC_JOIN_NODE_VOLUME_PREREG_20261215.md', claimSlug=CLAIM, ref='poc join node volume 20261215',
                            label='Row 586: POC join fires split by leg volume share and node drift with the trade (user: not enough volume to move the node), 2 counted'))], cwd=V.ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    B = V.frame('NQ', 'calib'); Z = pd.read_parquet(FIRES).reset_index(drop=True); R = readings(B, Z); Z = pd.concat([Z, R], axis=1)
    for vname in VARS: Z[vname + '_pct'] = DC.causal_pct(Z[vname].to_numpy())
    usd_of = lambda y: float(2 * (y * R2.ADRS[0] - Q.COST))  # noqa: E731
    pooled = float(Z.y.mean()); day = Z.trade_date.to_numpy(); h1 = (pd.DatetimeIndex(Z.trade_date) < DC.HALF); y = Z.y.to_numpy(); res = {}
    for vname in VARS:
        p_ = Z[vname + '_pct'].to_numpy(); ok = np.isfinite(p_); top, bot, mid = ok & (p_ > 2 / 3), ok & (p_ < 1 / 3), ok & (p_ >= 1 / 3) & (p_ <= 2 / 3)
        D, p, ci = DC.day_boot_diff(y, top, bot, day)
        halves = [float(y[top & m].mean() - y[bot & m].mean()) for m in (h1, ~h1)]; gh = [float(y[top & m].mean()) for m in (h1, ~h1)]
        gd = pd.Series(y[top]).groupby(day[top]).sum(); top5 = float(gd.nlargest(5).sum() / gd.sum()) if gd.sum() > 0 else float('nan')
        split = {lab: dict(n_top=int((top & m).sum()), D=float(y[top & m].mean() - y[bot & m].mean()), top=float(y[top & m].mean())) for lab, m in (('cash', Z.mag.to_numpy() == 1), ('overnight', Z.mag.to_numpy() == 0))}
        ctx = {}
        for c in ('V2_TERM_pct', 'V1_IMPLIED_pct', 'V5_RELVOL_pct'):
            for lab, m in (('high', Z[c].to_numpy() > 0.5), ('low', Z[c].to_numpy() <= 0.5)):
                ctx[f'{c[:-4]} {lab}'] = dict(D=round(float(y[top & m].mean() - y[bot & m].mean()), 4), top_usd=round(usd_of(float(y[top & m].mean())), 2))
        res[vname] = dict(D=D, p=p, ci90=ci, n_top=int(top.sum()), n_bot=int(bot.sum()), y_top=float(y[top].mean()), y_mid=float(y[mid].mean()), y_bot=float(y[bot].mean()), usd_top=usd_of(float(y[top].mean())),
                          usd_bot=usd_of(float(y[bot].mean())), halves_D=halves, top_halves=gh, top5_share=top5, split=split, context=ctx, cut_bot=float(np.nanquantile(Z[vname], 1 / 3)), cut_top=float(np.nanquantile(Z[vname], 2 / 3)))
    for vname, q in zip(VARS, QV.holm([res[v]['p'] for v in VARS])):
        r = res[vname]; r['holm'] = float(q)
        r['passes'] = bool(r['D'] > 0 and q < 0.10 and r['halves_D'][0] > 0 and r['halves_D'][1] > 0 and min(r['top_halves']) > 0 and r['y_top'] >= 3 * pooled)
        print(f"{vname:10s} D {r['D']:+.4f} (90% {r['ci90'][0]:+.4f}..{r['ci90'][1]:+.4f}) p {r['p']:.4f} holm {q:.4f} | top/mid/bot {r['y_top']:+.4f}/{r['y_mid']:+.4f}/{r['y_bot']:+.4f} (${r['usd_top']:+.2f} / ${r['usd_bot']:+.2f})"
              f" | halves D {r['halves_D'][0]:+.4f}/{r['halves_D'][1]:+.4f} | top5 {r['top5_share']:.0%} | cash D {r['split']['cash']['D']:+.4f} on D {r['split']['overnight']['D']:+.4f} | {'PASSES' if r['passes'] else 'no'}")
        print('           context', r['context'])
    corr = Z[VARS + ['V3_USED', 'V4_SPEED', 'V5_RELVOL', 'V6_TREND']].corr(method='spearman').loc[VARS].round(2).to_dict('index'); print('spearman', corr)
    Z[['ns', 'trade_date', 's', 'y'] + VARS].to_parquet(os.path.join(OUT, 'fires_node.parquet'))
    json.dump(dict(look=int(open(mk).read().strip()), fires=len(Z), finite={v: int(Z[v].notna().sum()) for v in VARS}, pooled=pooled, pooled_usd=usd_of(pooled), vars=res, corr=corr,
                   passed=[v for v in VARS if res[v]['passes']]), open(rp, 'w'), indent=1, default=float)


def selftest():
    ok = []
    def chk(nm, cnd): ok.append(bool(cnd)); print(('PASS ' if cnd else 'FAIL ') + nm)
    lo = 100.0; d = np.zeros(10); d[0] += 1; d[1] -= 1; d[4] += 3; d[5] -= 3
    chk('median of 1 at 100.00, 3 at 101.00 is 101.00', vol_median(d, lo) == 101.0)
    h = np.array([100.0, 100.0, 101.0, 101.0]); l = np.array([100.0, 100.0, 101.0, 101.0]); v = np.array([5.0, 5.0, 1.0, 20.0])
    m = session_readings(h, l, v, 0, [1, 2, 3]); chk('incremental median: 100 after bar 1 and 2, 101 after the heavy bar 3', m[1] == 100.0 and m[2] == 100.0 and m[3] == 101.0)
    h2 = np.array([101.0]); l2 = np.array([100.0]); m2 = session_readings(h2, l2, np.array([8.0]), 0, [0]); chk('volume spread across 5 ticks: median 100.50', m2[0] == 100.5)
    print(f'{sum(ok)}/{len(ok)} checks passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
