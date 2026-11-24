"""Setup selector, offline walk-forward test. Prereg docs/SETUP_SELECTOR_WALKFORWARD_PREREG_20261124.md (family setup_selector_wf_20261124).
  scratch/.venv/bin/python scripts/setup_selector/run.py --counts   rows / weeks / feature coverage only, no outcome read
  scratch/.venv/bin/python scripts/setup_selector/run.py --run      logs the EXPLORE look first (tests 4), then the report
Run scripts/setup_selector/export_meta.mjs first (canonical filter + bet classes)."""
import os, sys, json, argparse, subprocess, zlib
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data as D, model as M

FAMILY = 'setup_selector_wf_20261124'; WARMUP_WEEKS = 4; SEED = 20261124; ITERS = 10000; DRAWS = 1000; ALPHA = 0.10
SPLIT = pd.Timestamp('2026-10-12')


def walk_forward(rows):
    """As-of predictions for every row: Arm A (pa) and Arm B (pb) fitted only on rows RESOLVED before the row's week start."""
    rows = rows.sort_values(['fired_at', 'id']).reset_index(drop=True)
    weeks = sorted(rows.week.unique()); pa = np.full(len(rows), np.nan); pb = np.full(len(rows), np.nan); info = []
    for i, w in enumerate(weeks):
        cut = pd.Timestamp(w); te = (rows.week == w).values
        tr = (rows.resolved_at < cut).values & np.isfinite(pa) & (rows.fired_at < cut).values
        eb = M.fit_eb(rows[tr]); pa[te] = M.predict_eb(eb, rows[te])
        if tr.sum() >= 200:
            rg = M.fit_ridge(rows[tr], pa[tr]); pb[te] = M.predict_ridge(rg, rows[te], pa[te]); alpha = rg['alpha']
        else:
            pb[te] = pa[te]; alpha = None
        info.append(dict(week=w, train=int(tr.sum()), test=int(te.sum()), kappa=eb.get('kappa'), alpha=alpha, scored=i >= WARMUP_WEEKS))
    rows['pa'], rows['pb'] = pa, pb
    rows['scored'] = rows.week.isin([x['week'] for x in info if x['scored']])
    return rows, info


def rng(label): return np.random.default_rng(SEED + zlib.crc32(label.encode()))


def paired_day_boot(sc, take, label):
    """Day-block bootstrap of mean(net | taken) - mean(net | all), days resampled jointly."""
    g = sc.assign(t=take).groupby(sc.fired_at.dt.date)
    a = np.array([(x.net[x.t]).sum() for _, x in g]); na = np.array([x.t.sum() for _, x in g]); s = g.net.sum().values; n = g.size().values
    idx = rng(label).integers(0, len(n), size=(ITERS, len(n)))
    with np.errstate(invalid='ignore', divide='ignore'):
        d = a[idx].sum(1) / na[idx].sum(1) - s[idx].sum(1) / n[idx].sum(1)
    d = d[np.isfinite(d)]
    return dict(p=(np.sum(d <= 0) + 1) / (len(d) + 1), ci=np.percentile(d, [2.5, 97.5]), sd=d.std())


def random_gate(sc, take, label):
    r = rng(label); means = []
    by_w = {w: (g.net.values, int(take[g.index].sum())) for w, g in sc.groupby('week')}
    for _ in range(DRAWS):
        tot = cnt = 0.0
        for w, (nets, k) in by_w.items():
            if k: pick = r.choice(len(nets), size=k, replace=False); tot += nets[pick].sum(); cnt += k
        means.append(tot / cnt if cnt else np.nan)
    means = np.array(means); arm = sc.net[take].mean()
    return dict(p=(np.sum(means >= arm) + 1) / (DRAWS + 1), p95=np.percentile(means, 95), mean=np.mean(means))


def holm(ps):
    order = np.argsort(ps); m = len(ps); rej = [False] * m; ok = True
    for k, i in enumerate(order): ok = ok and ps[i] <= ALPHA / (m - k); rej[i] = ok
    return rej


def slot_sim(sc, pred, rule):
    """One open position at a time in fire order. rule 'first': take if pred > 0 and flat. rule 'p75': also pred > 75th pct of the PREVIOUS week's taken preds (causal)."""
    busy = pd.Timestamp.min; taken = []; prev_cut = {}; weeks = sorted(sc.week.unique())
    for i, w in enumerate(weeks):
        if i: pw = sc[(sc.week == weeks[i - 1]).values & (pred > 0)]; prev_cut[w] = np.percentile(pred[pw.index], 75) if len(pw) else 0.0
    for k, r in sc.iterrows():
        p = pred[k]
        if p <= 0 or r.fired_at < busy: continue
        if rule == 'p75' and p <= prev_cut.get(r.week, 0.0): continue
        taken.append(k); busy = r.resolved_at if pd.notna(r.resolved_at) else r.fired_at
    t = sc.loc[taken]
    return len(t), t.net.mean() if len(t) else np.nan, t.net.sum() / sc.fired_at.dt.date.nunique()


def fmt(x, d=2): return 'n/a' if x is None or not np.isfinite(x) else f'{x:.{d}f}'


def report(rows):
    sc = rows[rows.scored].copy().reset_index(drop=True); days = sc.fired_at.dt.date.nunique()
    all_m = sc.net.mean()
    print(f"\nscored weeks {sc.week.nunique()} days {days} fires {len(sc)}; take-all mean ${fmt(all_m)} per fire, ${fmt(sc.net.sum() / days)} per day")
    hand = sc.setup_type.isin(D.HAND_SET).values
    print(f"hand-set list: fires {hand.sum()} mean ${fmt(sc.net[hand].mean())} per fire, ${fmt(sc.net[hand].sum() / days)} per day")
    res = {}
    for arm, col in [('A', 'pa'), ('B', 'pb')]:
        take = (sc[col] > 0).values
        res[arm] = dict(take=take, boot=paired_day_boot(sc, take, arm), rg=random_gate(sc, take, arm))
    ps = [res['A']['boot']['p'], res['A']['rg']['p'], res['B']['boot']['p'], res['B']['rg']['p']]; rej = holm(ps)
    for j, arm in enumerate(['A', 'B']):
        r = res[arm]; take = r['take']; t = sc[take]
        print(f"\n=== Arm {arm} ({'shrunk setup base rate' if arm == 'A' else 'base rate + ridge context'}) ===")
        print(f"takes {take.sum()} of {len(sc)} ({take.mean():.1%}); mean ${fmt(t.net.mean())} per taken fire; total ${fmt(t.net.sum() / days)} per day (take-all ${fmt(sc.net.sum() / days)})")
        print(f"T{1 + 2 * j} vs take-all: diff CI [{fmt(r['boot']['ci'][0])}, {fmt(r['boot']['ci'][1])}] p {fmt(r['boot']['p'], 4)} Holm {'REJECT' if rej[2 * j] else 'no'}; MDE about ${fmt(2.123 * r['boot']['sd'])}")
        print(f"T{2 + 2 * j} vs random gate (same count per week): random mean ${fmt(r['rg']['mean'])}, 95th pct ${fmt(r['rg']['p95'])}, p {fmt(r['rg']['p'], 4)} Holm {'REJECT' if rej[2 * j + 1] else 'no'}")
        print(f"vs hand-set list: arm ${fmt(t.net.mean())} vs hand ${fmt(sc.net[hand].mean())} per fire")
        for name, msk in [('before 10-12', (sc.fired_at < SPLIT).values), ('after 10-12', (sc.fired_at >= SPLIT).values)]:
            print(f"  {name}: arm ${fmt(sc.net[take & msk].mean())} (n {(take & msk).sum()}) vs take-all ${fmt(sc.net[msk].mean())} (n {msk.sum()})")
        dsum = t.groupby(t.fired_at.dt.date).net.sum().sort_values(ascending=False); best = set(dsum.index[:5])
        keep = ~sc.fired_at.dt.date.isin(best).values
        print(f"  without the arm's 5 best days: arm ${fmt(sc.net[take & keep].mean())} vs take-all ${fmt(sc.net[keep].mean())}")
        for g in ['CONT', 'FADE', 'OTHER']:
            mk = (sc.group == g).values; print(f"  {g}: takes {(take & mk).sum()}/{mk.sum()} arm ${fmt(sc.net[take & mk].mean())} all ${fmt(sc.net[mk].mean())}")
        for s_ in ['RTH', 'GLX']:
            mk = (sc.sess == s_).values; print(f"  {s_}: takes {(take & mk).sum()}/{mk.sum()} arm ${fmt(sc.net[take & mk].mean())} all ${fmt(sc.net[mk].mean())}")
        lv = sc.bet_class.isin(D.LEVEL_CLASSES).values
        print(f"  level setups: takes {(take & lv).sum()}/{lv.sum()} arm ${fmt(sc.net[take & lv].mean())} all ${fmt(sc.net[lv].mean())}")
        dec = pd.qcut(sc[('pa' if arm == 'A' else 'pb')].rank(method='first'), 10, labels=False)
        print('  calibration (pred decile: mean pred / mean realized):', '  '.join(f"{d}:{fmt(sc[('pa' if arm == 'A' else 'pb')][dec == d].mean(), 1)}/{fmt(sc.net[dec == d].mean(), 1)}" for d in range(10)))
        wk = sc.assign(t=take).groupby('week').apply(lambda x: f"{x.name[5:]} {int(x.t.sum())}/{len(x)} {fmt(x.net[x.t].mean(), 1)} vs {fmt(x.net.mean(), 1)}")
        print('  weekly (taken/all, arm vs all $):', ' | '.join(wk.values))
        for rule in ['first', 'p75']:
            n, m, tpd = slot_sim(sc, sc[('pa' if arm == 'A' else 'pb')].values, rule)
            print(f"  one-slot '{rule}': trades {n} mean ${fmt(m)} total ${fmt(tpd)} per day")
        pass_ = ((rej[2 * j + 1]) and r['boot']['ci'][0] > 0 and sc.net[take & (sc.fired_at < SPLIT).values].mean() > sc.net[(sc.fired_at < SPLIT).values].mean()
                 and sc.net[take & (sc.fired_at >= SPLIT).values].mean() > sc.net[(sc.fired_at >= SPLIT).values].mean()
                 and sc.net[take & keep].mean() > sc.net[keep].mean() and t.net.mean() > sc.net[hand].mean())
        print(f"  VERDICT arm {arm}: {'PASS (eligible for the Sim1 wiring design step)' if pass_ else 'NOT SHOWN'}")
    for lab, ok in [('hand-set list one-slot', hand)]:
        pr = np.where(ok, 1.0, -1.0); n, m, tpd = slot_sim(sc, pr, 'first'); print(f"\n{lab}: trades {n} mean ${fmt(m)} total ${fmt(tpd)} per day")
    return res


def commission_check(rows):
    """actual_pnl should already net the $2 commission: implied = actual_pnl - dir * (price_at_resolution - entry mid) * $2/pt, median per bet class (about -2 if included)."""
    r = rows[(rows.dir != 0) & rows.px_res.notna() & rows.ezl.notna()].copy()
    r['implied'] = r.pnl - r.dir * (r.px_res - (r.ezl + r.ezh) / 2) * 2.0
    out = r.groupby('bet_class').implied.median()
    print('commission check (median actual_pnl minus price-implied $, about -2 = commission included):', out.round(2).to_dict())
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--counts', action='store_true'); ap.add_argument('--run', action='store_true'); a = ap.parse_args()
    if not (a.counts or a.run): raise SystemExit('usage: --counts | --run')
    if a.counts:
        r = D.load_rows(False); f = D.features(r, D.load_1m(), D.load_5m())
        print('rows', len(r), 'weeks', r.week.nunique(), 'scored weeks', r.week.nunique() - WARMUP_WEEKS, 'coverage', f.notna().mean().round(3).to_dict()); sys.exit(0)
    js = json.dumps(dict(family=FAMILY, dataWindow=f'{D.FROM}..{D.TO}', kind='EXPLORE', tests=4, label='weekly walk-forward setup selector, arms A (EB) and B (EB+ridge) vs take-all and random gate',
                         script='scripts/setup_selector/run.py', prereg='docs/SETUP_SELECTOR_WALKFORWARD_PREREG_20261124.md', claimSlug=FAMILY, ref=f'{FAMILY}|explore|run1'))
    pr = subprocess.run(['node', os.path.join(D.ROOT, 'scripts', 'poc_escape', 'log_look.mjs'), js], capture_output=True, text=True, cwd=D.ROOT)
    if pr.returncode != 0: raise SystemExit('ledger look FAILED, no outcome read: ' + pr.stderr[-400:])
    print('ledger look id', pr.stdout.strip().splitlines()[-1])
    rows = D.load_rows(True); cc = commission_check(rows)
    nocomm = [k for k, v in cc.items() if abs(v) < abs(v + 2)]
    if nocomm: rows.loc[rows.bet_class.isin(nocomm), 'net'] -= 2.0; print('classes without commission in actual_pnl (extra $2 subtracted):', nocomm)
    rows = pd.concat([rows, D.features(rows, D.load_1m(), D.load_5m())], axis=1)
    rows, info = walk_forward(rows)
    print('weeks:', ' | '.join(f"{x['week'][5:]} train {x['train']} test {x['test']} k {fmt(x['kappa'], 1)} a {x['alpha']}" for x in info))
    report(rows)
