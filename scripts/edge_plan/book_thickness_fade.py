#!/usr/bin/env python3
"""Explore (ONE counted test; prereg docs/BOOK_THICKNESS_VALUE_FADE_EXPLORE_20261217.md):
Does a thick NQ order book help VALUE_FADE setups (and a thin book hurt them)?
Stages: count (outcome-free) | look (logs research_looks) | run (refused without look marker).
Run: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/book_thickness_fade.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'lab'), os.path.join(ROOT, 'scripts', 'fire_sim')):
    if p not in sys.path:
        sys.path.insert(0, p)

import book_thickness_range as K  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'book_thickness_fade')
MK = os.path.join(OUT, 'look.txt')
FAMILY = CLAIM = 'book_thickness_value_fade_20261217'
PREREG = 'docs/BOOK_THICKNESS_VALUE_FADE_EXPLORE_20261217.md'
SCRIPT = 'scripts/edge_plan/book_thickness_fade.py'
S0, S1, NS = 34200, 57600, 23400
E0 = 35100  # 09:45:00 ET (full 15 min of RTH depth prior to entry)
PRIOR, PRIOR_MIN, BOOT = 20, 10, 2000
CONFOUND = pd.Timestamp('2026-10-12')


def load_depth_sessions():
    """Load per-second log book (d40, d10, spread) per RTH depth session; compute causal minute norms & rolling quantiles."""
    files = K.pick_files(K.bars())
    S = []
    for td, (p, n, tag) in sorted(files.items()):
        x = pd.read_csv(p, sep='\t', header=None, usecols=[0, 1, 2, 5, 6, 7, 8],
                        names=['s', 'bid', 'ask', 'b10', 'a10', 'b40', 'a40'])
        x = x[(x.s >= S0) & (x.s < S1)].drop_duplicates('s').set_index('s').reindex(range(S0, S1))
        b40 = (x.b40 + x.a40).where((x.b40 + x.a40) > 0)
        b10 = (x.b10 + x.a10).where((x.b10 + x.a10) > 0)
        spr = (x.ask - x.bid).where((x.bid > 0) & (x.ask > x.bid) & (x.ask - x.bid <= 10))
        # Causal 15-min (900s) and 30s rolling medians shifted by 1s so index k uses strictly [k-W .. k-1] (cv-118)
        lb40_15m = np.log(b40.rolling(900, min_periods=450).median().shift(1)).to_numpy()
        lb10_15m = np.log(b10.rolling(900, min_periods=450).median().shift(1)).to_numpy()
        lb10_30s = np.log(b10.rolling(30, min_periods=15).median().shift(1)).to_numpy()
        spr_30s = spr.rolling(30, min_periods=15).median().shift(1).to_numpy()
        min40 = np.log(b40).groupby(np.arange(NS) // 60).mean().reindex(range(NS // 60)).to_numpy()
        min10 = np.log(b10).groupby(np.arange(NS) // 60).mean().reindex(range(NS // 60)).to_numpy()
        # 15m clock norm per minute: rolling 15-min mean of minute means (strictly prior 15 min)
        m40_15 = pd.Series(min40).rolling(15, min_periods=8).mean().shift(1).to_numpy()
        m10_15 = pd.Series(min10).rolling(15, min_periods=8).mean().shift(1).to_numpy()
        S.append(dict(td=td, lb40_15m=lb40_15m, lb10_15m=lb10_15m, lb10_30s=lb10_30s, spr_30s=spr_30s,
                      m40_15=m40_15, m10_15=m10_15, min10=min10))

    by_td = {}
    for i, s in enumerate(S):
        prev = S[max(0, i - PRIOR):i]
        if len(prev) >= PRIOR_MIN:
            n40 = np.nanmean(np.vstack([q['m40_15'] for q in prev]), axis=0)
            n10 = np.nanmean(np.vstack([q['m10_15'] for q in prev]), axis=0)
            n10s = np.nanmean(np.vstack([q['min10'] for q in prev]), axis=0)
            s['z40'] = s['lb40_15m'] - np.repeat(n40, 60)
            s['z10'] = s['lb10_15m'] - np.repeat(n10, 60)
            s['z10_30s'] = s['lb10_30s'] - np.repeat(n10s, 60)
        else:
            s['z40'] = s['z10'] = s['z10_30s'] = None
        zs = [q['z40'][E0 - S0::60] for q in prev if q.get('z40') is not None]
        if s['z40'] is not None and len(zs) >= PRIOR_MIN:
            allz = np.concatenate(zs)
            allz = allz[np.isfinite(allz)]
            s['q33'], s['q67'] = float(np.quantile(allz, 1 / 3)), float(np.quantile(allz, 2 / 3))
            by_td[s['td']] = s
    return by_td


def build_fires(by_td, include_outcomes=False):
    f = pd.read_parquet(os.path.join(ROOT, 'scratch', 'lab', 'store', 'fires.parquet'))
    f = f[(f.win == 'RECENT') & f.is_cluster_primary.astype(bool) & ~f.blind.astype(bool)
          & f.filled_LIVE.fillna(False).astype(bool) & f.dollars_LIVE.notna() & (f.session == 'RTH')].copy()
    t = pd.to_datetime(f.fired_at, format='ISO8601')
    f['td'] = pd.to_datetime(f.session_date)
    f['sec'] = (t.dt.hour * 3600 + t.dt.minute * 60 + t.dt.second).astype(int)
    # cv-051: exclude 16:00-18:00 ET flood
    f = f[(f.sec >= E0) & (f.sec < S1) & f.td.isin(by_td.keys())].reset_index(drop=True)

    z40, z10, z10_30s, spr, terc = [], [], [], [], []
    for td, sec in zip(f['td'], f['sec']):
        s = by_td[td]
        k = int(sec - S0)
        v40 = float(s['z40'][k]) if np.isfinite(s['z40'][k]) else np.nan
        v10 = float(s['z10'][k]) if np.isfinite(s['z10'][k]) else np.nan
        v30 = float(s['z10_30s'][k]) if np.isfinite(s['z10_30s'][k]) else np.nan
        sp = float(s['spr_30s'][k]) if np.isfinite(s['spr_30s'][k]) else np.nan
        z40.append(v40); z10.append(v10); z10_30s.append(v30); spr.append(sp)
        if np.isnan(v40):
            terc.append(None)
        elif v40 <= s['q33']:
            terc.append('Thin 1/3')
        elif v40 >= s['q67']:
            terc.append('Thick 1/3')
        else:
            terc.append('Mid 1/3')
    f['z40'] = z40; f['z10'] = z10; f['z10_30s'] = z10_30s; f['spr_30s'] = spr; f['terc'] = terc
    f = f[f['terc'].notna()].reset_index(drop=True)
    if not include_outcomes:
        return f[['id', 'td', 'sec', 'bet_class', 'setup_type', 'direction', 'origin_status', 'z40', 'terc']]
    return f


def day_boot_gap(df, hi_lbl='Thick 1/3', lo_lbl='Thin 1/3', seed=673):
    sub = df[df['terc'].isin([hi_lbl, lo_lbl])]
    g = sub.groupby(['td', 'terc'])['dollars_LIVE'].agg(['sum', 'count']).unstack('terc').fillna(0)
    days = g.index.to_numpy()
    def _gap(G):
        nh, nl = G[('count', hi_lbl)].sum(), G[('count', lo_lbl)].sum()
        if nh == 0 or nl == 0:
            return np.nan
        return float(G[('sum', hi_lbl)].sum() / nh - G[('sum', lo_lbl)].sum() / nl)
    obs = _gap(g)
    rng = np.random.default_rng(seed)
    bb = np.array([_gap(g.loc[rng.choice(days, len(days))]) for _ in range(BOOT)])
    bb = bb[np.isfinite(bb)]
    p_one = float((bb <= 0).mean())
    ci90 = [float(np.quantile(bb, 0.05)), float(np.quantile(bb, 0.95))]
    h1 = _gap(g[g.index < CONFOUND])
    h2 = _gap(g[g.index >= CONFOUND])
    return obs, p_one, ci90, [h1, h2]


def bucket_summary(df, col='terc', order=('Thin 1/3', 'Mid 1/3', 'Thick 1/3')):
    out = {}
    for k in order:
        g = df[df[col] == k]
        n = int(len(g))
        if n == 0:
            continue
        y = g['dollars_LIVE'].to_numpy(float)
        out[k] = dict(
            n=n, days=int(g['td'].nunique()),
            net=round(float(y.sum()), 1),
            per_trade=round(float(y.sum() / n), 2),
            wr=round(100.0 * float((y > 0).mean()), 1),
            stop_pct=round(100.0 * float((g['outcome_LIVE'] == 'STOP_HIT').mean()), 1),
            tgt_pct=round(100.0 * float((g['outcome_LIVE'] == 'TARGET_HIT').mean()), 1),
            avg_mfe=round(float(g['mfe_pts_LIVE'].mean()), 2),
            avg_mae=round(float(g['mae_pts_LIVE'].mean()), 2),
        )
    return out


def count():
    by_td = load_depth_sessions()
    f = build_fires(by_td, include_outcomes=False)
    vf = f[f.bet_class == 'VALUE_FADE']
    cl = f[f.bet_class == 'CONTINUATION_LEGACY']
    print(json.dumps(dict(
        sessions=len(by_td), first=str(min(by_td).date()), last=str(max(by_td).date()),
        value_fade_n=int(len(vf)), vf_terc=vf['terc'].value_counts().to_dict(),
        vf_pre_post=[int((vf.td < CONFOUND).sum()), int((vf.td >= CONFOUND).sum())],
        continuation_n=int(len(cl)), cl_terc=cl['terc'].value_counts().to_dict(),
    ), indent=1))


def look():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('look already logged: ' + open(MK).read().strip())
    lk = dict(
        family=FAMILY,
        dataWindow='NQ per-second RTH book + non-blind primary filled RTH VALUE_FADE fires 2026-07-23..2026-12-16',
        kind='EXPLORE', tests=1,
        label='Thick 1/3 vs Thin 1/3 causal z40 on RTH VALUE_FADE fires (dollars_LIVE, day-blocked bootstrap)',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
        notes={'counted': 'Thick 1/3 minus Thin 1/3 sum(pnl)/N > 0, one-sided p<=0.05, positive both sides of 10-12'},
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    open(MK, 'w').write(str(lid) + '\n')
    print('look', lid)


def run():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'), 'refused: log look first'
    by_td = load_depth_sessions()
    f = build_fires(by_td, include_outcomes=True)
    vf = f[f.bet_class == 'VALUE_FADE'].copy()
    obs, p_one, ci90, halves = day_boot_gap(vf)
    passed = bool(obs > 0 and p_one <= 0.05 and all(h is not None and np.isfinite(h) and h > 0 for h in halves))

    res = dict(
        look=open(MK).read().strip(),
        sessions=int(vf['td'].nunique()),
        first=str(vf['td'].min().date()), last=str(vf['td'].max().date()),
        counted=dict(
            n_total=int(len(vf)), gap_thick_minus_thin=round(obs, 2),
            ci90=[round(ci90[0], 2), round(ci90[1], 2)], p_one=round(p_one, 4),
            halves_pre_post_1012=[round(halves[0], 2), round(halves[1], 2)],
            passed=passed, terciles=bucket_summary(vf),
        ),
        described={},
    )

    # Described: Long vs Short, Active vs Shadow, Pre vs Post 10-12 terciles, z10, z10_30s, spread, Continuation contrast
    for nm, sub in (
        ('long', vf[vf.direction == 'LONG']),
        ('short', vf[vf.direction == 'SHORT']),
        ('active', vf[vf.origin_status == 'ACTIVE']),
        ('shadow', vf[vf.origin_status == 'SHADOW']),
        ('pre_1012', vf[vf.td < CONFOUND]),
        ('post_1012', vf[vf.td >= CONFOUND]),
    ):
        res['described'][nm] = bucket_summary(sub)

    # Near book z10 & fast 30s z10_30s & spread splits (median splits on causal readings)
    for col in ('z10', 'z10_30s', 'spr_30s'):
        s = vf.dropna(subset=[col])
        m = float(s[col].median())
        hi = s[s[col] > m]['dollars_LIVE']; lo = s[s[col] <= m]['dollars_LIVE']
        res['described'][col] = dict(
            median=round(m, 3),
            above_n=int(len(hi)), above_per_tr=round(float(hi.mean()), 2),
            below_n=int(len(lo)), below_per_tr=round(float(lo.mean()), 2),
            diff_above_minus_below=round(float(hi.mean() - lo.mean()), 2),
        )

    # Structural contrast: CONTINUATION_LEGACY (expect OPPOSITE sign: Thin > Thick!)
    cl = f[f.bet_class == 'CONTINUATION_LEGACY'].copy()
    if len(cl) >= 30:
        c_obs, c_p, c_ci, c_h = day_boot_gap(cl)
        res['described']['continuation_contrast'] = dict(
            n=int(len(cl)), thick_minus_thin=round(c_obs, 2), ci90=[round(c_ci[0], 2), round(c_ci[1], 2)],
            p_thick_gt_thin=round(c_p, 4), halves=[round(c_h[0], 2), round(c_h[1], 2)],
            terciles=bucket_summary(cl),
        )

    # B0 Live Book replay check (hr-073): skip Thin 1/3 VALUE_FADE fires through tournament.simulate_book
    try:
        import b0_context as BC
        import strategy_run as SR
        import tournament as T
        ctx = BC.load()
        b0_mask = np.asarray(ctx['b0_mask'], bool)
        w = ctx['work']
        thin_ids = set(int(i) for i in vf[vf.terc == 'Thin 1/3']['id'])
        cand = SR._replay(T, ctx, thin_ids)
        b0_m = T.compute_book_metrics(w, b0_mask); b0_m.pop('fires', None); b0_m.pop('curve', None)
        c_m = T.compute_book_metrics(w, cand); c_m.pop('fires', None); c_m.pop('curve', None)
        comp = T.score_challenger_vs_champion(w, cand, b0_mask, b0_m['max_trailing_dd'], c_m['max_trailing_dd'])
        res['described']['b0_replay_skip_thin_vf'] = dict(
            thin_ids_in_scope=len(thin_ids),
            changed_trades=int((cand != b0_mask).sum()),
            b0_net=round(float(b0_m['net']), 1), b0_trades=int(b0_m['trades']), b0_dd=round(float(b0_m['max_trailing_dd']), 1),
            rule_net=round(float(c_m['net']), 1), rule_trades=int(c_m['trades']), rule_dd=round(float(c_m['max_trailing_dd']), 1),
            delta=round(float(c_m['net'] - b0_m['net']), 1),
            p_boot=comp.get('p_boot'), jackknife_delta=comp.get('jackknife_delta'),
        )
    except Exception as e:
        res['described']['b0_replay_error'] = str(e)

    os.makedirs(OUT, exist_ok=True)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    c = res['counted']
    print(f"COUNTED VALUE_FADE Thick 1/3 - Thin 1/3: {c['gap_thick_minus_thin']:+.2f} $/tr "
          f"(90% {c['ci90'][0]:+.2f}..{c['ci90'][1]:+.2f}) p={c['p_one']:.4f}; "
          f"halves(10-12) {c['halves_pre_post_1012'][0]:+.2f}/{c['halves_pre_post_1012'][1]:+.2f} -> {'PASS' if passed else 'NOT SHOWN'}")
    for k, v in c['terciles'].items():
        print(f"  {k:10s}: N={v['n']:4d} ({v['days']:3d}d) ${v['per_trade']:+6.2f}/tr net ${v['net']:+9.1f} WR {v['wr']:4.1f}% stop {v['stop_pct']:4.1f}% tgt {v['tgt_pct']:4.1f}%")
    if 'continuation_contrast' in res['described']:
        cc = res['described']['continuation_contrast']
        print(f"  CONTRAST CONTINUATION_LEGACY (N={cc['n']}): Thick - Thin = {cc['thick_minus_thin']:+.2f} $/tr (halves {cc['halves']})")
        for k, v in cc['terciles'].items():
            print(f"    {k:10s}: N={v['n']:4d} ${v['per_trade']:+6.2f}/tr WR {v['wr']:4.1f}% stop {v['stop_pct']:4.1f}% tgt {v['tgt_pct']:4.1f}%")
    if 'b0_replay_skip_thin_vf' in res['described']:
        print('  B0 REPLAY skip Thin 1/3 VALUE_FADE:', res['described']['b0_replay_skip_thin_vf'])


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(count=count, look=look, run=run)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
