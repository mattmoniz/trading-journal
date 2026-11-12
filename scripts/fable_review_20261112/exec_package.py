"""Prereg amendment A48 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12 "Lets test these"): the liquidity pull's execution package on explore RTH onsets with per-second prices:
(1) stop anchored at the FILL instead of the signal close, (2) the drift guard (the live formula and seed), (3) submit at 3 s instead of 10 s. 3 counted tests T38a-c (Holm 0.10). Explore only (<= 2025-05-16).
Stages: test | count (what is available, no outcome) | run (logs one look first).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/exec_package.py <stage>"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim')); sys.path.insert(0, HERE)
from pace_absolute import holm
SEED = 20261112; DRAWS = 10000; LAST = '2025-05-16'; ORIGIN = 21600.0; TICK = 0.25; COST = 2.0; D_LIVE, D_FAST = 10, 3; TAIL = 0.05
PX = os.path.join(ROOT, 'scratch', 'persec_px_20261021'); OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); SEED_FILE = os.path.join(ROOT, 'server', 'config', 'entryDriftGuardSeed.json')
_cache = {}


def persec(date):
    if date not in _cache:
        _cache.clear(); fp = os.path.join(PX, date + '.tsv')
        if not os.path.exists(fp): _cache[date] = None
        else: a = np.loadtxt(fp, usecols=(0, 5)); _cache[date] = (a[:, 0], a[:, 1])
    return _cache[date]

def walk(o, h, l, c, ei, last, s, entry, stop, cost=COST):
    """sim_vac's stop handling and exit (stop checked first on every bar ei..last; later bars fill at the open if gapped through; 1 tick against), with an explicit entry and stop."""
    for t in range(ei, last + 1):
        if (s == 1 and l[t] <= stop) or (s == -1 and h[t] >= stop):
            px = (stop if t == ei else (min(stop, float(o[t])) if s == 1 else max(stop, float(o[t])))) - s * 0.25
            return s * (px - entry) - cost
    return s * (float(c[last]) - entry) - cost

def risk_inflation(s, ref, model, stop, tick=TICK):
    """copy of server/services/entryDriftGuard.js riskInflation (checked against the JS in run_tests)."""
    risk = abs(model - stop); return None if not risk > 0 else s * (ref + s * tick - stop) / risk

def guard_cut(history, q, window):
    """copy of guardDecision's cut: numpy linear quantile of the last `window` r values; None while fewer exist."""
    return None if len(history) < window else float(np.quantile(history[-window:], q))

def tail_mean(v, frac=TAIL):
    k = max(1, int(round(frac * len(v)))); return float(np.partition(v, k - 1)[:k].mean())

def boot_mean(dates, v, draws=DRAWS, seed=SEED):
    days = np.array(sorted(set(dates))); k = np.searchsorted(days, dates); s = np.bincount(k, weights=v, minlength=len(days)); n = np.bincount(k, minlength=len(days)).astype(float)
    pick = np.random.default_rng(seed).integers(0, len(days), (draws, len(days))); return s[pick].sum(1) / np.maximum(n[pick].sum(1), 1)

def boot_tail(dates, a, b, draws=DRAWS, seed=SEED):
    days = np.array(sorted(set(dates))); k = np.searchsorted(days, dates); by = [np.where(k == i)[0] for i in range(len(days))]
    pick = np.random.default_rng(seed).integers(0, len(days), (draws, len(days))); out = np.empty(draws)
    for i in range(draws): ids = np.concatenate([by[j] for j in pick[i]]); out[i] = tail_mean(a[ids]) - tail_mean(b[ids])
    return out

def run_tests():
    o = np.array([100.0, 100, 90, 95]); h = o + 1; l = np.array([99.0, 89, 89, 94]); c = np.array([100.0, 90, 90, 95])
    assert abs(walk(o, h, l, c, 0, 3, 1, 100.0, 90.0) - ((90 - 0.25 - 100) - COST)) < 1e-9             # long stopped on bar 1 at the stop, 1 tick against
    assert abs(walk(o, h, l, c, 2, 3, 1, 90.0, 80.0) - ((95 - 90) - COST)) < 1e-9                       # never stopped, exits at the last close
    assert abs(risk_inflation(1, 100.0, 100.0, 90.0) - 1.025) < 1e-9 and risk_inflation(-1, 100.0, 100.0, 110.0) > 1 and risk_inflation(1, 1, 5, 5) is None
    assert tail_mean(np.arange(100.0)) == np.arange(5).mean() and guard_cut([1.0] * 3, 0.9, 5) is None
    cases = [('LONG', 100.0, 100.0, 90.0), ('SHORT', 100.0, 100.0, 110.0), ('LONG', 99.0, 100.0, 90.0), ('SHORT', 103.5, 100.0, 110.0), ('LONG', 96.0, 100.0, 90.0), ('SHORT', 95.0, 100.0, 105.0)]
    js = "import('./server/services/entryDriftGuard.js').then((m) => { const c = " + json.dumps(cases) + "; console.log(JSON.stringify(c.map(([d, ref, model, stop]) => m.riskInflation({ direction: d, refPx: ref, modelPx: model, stopPx: stop })))); const h = [0.5, 0.9, 1.1, 1.3, 2.0, 0.7, 1.0]; console.log(JSON.stringify(m.guardDecision({ r: 1.2, history: h, q: 0.9, window: 5 }).cut)); process.exit(0); })"
    r = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]
    ls = r.stdout.strip().split('\n'); ref = json.loads(ls[0]); mine = [risk_inflation(1 if d == 'LONG' else -1, rp, m_, st) for d, rp, m_, st in cases]
    assert np.allclose(ref, mine), (ref, mine); assert abs(json.loads(ls[1]) - guard_cut([0.5, 0.9, 1.1, 1.3, 2.0, 0.7, 1.0], 0.9, 5)) < 1e-9
    d = np.array(['a', 'a', 'b', 'b']); v = np.array([1.0, -2, 3, -4]); assert np.allclose(boot_tail(d, v, v, draws=20), 0)
    print('unit tests: all pass (python copies agree with entryDriftGuard.js on 6 risk cases and 1 cut)')

def collect(with_outcome):
    import unified_exit_lock as U
    rows = []; miss = 0
    for e in U.vacuum_onsets():
        if e['pop'] != 'V_RTH' or e['date'] > LAST: continue
        ps = persec(e['date'])
        if ps is None: miss += 1; continue
        sec, lastpx = ps; a, s, ei, sd = e['a'], e['s'], e['ei'], e['sd']; T = float(e['en'][a]) - ORIGIN; ca = float(e['c'][a]); sig_stop = ca - s * sd
        r = dict(date=e['date'], s=s, T=T, ca=ca, sd=sd, etr=e['etr_a'])
        for d in (D_LIVE, D_FAST):
            k = int(np.searchsorted(sec, np.floor(T + d), side='right')) - 1
            if k < 0: r[f'F{d}'] = np.nan; continue
            ref = float(lastpx[k]); F = ref + s * TICK; r[f'ref{d}'] = ref; r[f'F{d}'] = F
            r[f'thru{d}'] = bool((s == 1 and F <= sig_stop) or (s == -1 and F >= sig_stop)); r[f'risk{d}'] = abs(F - sig_stop) / sd; r[f'r{d}'] = risk_inflation(s, ref, ca, sig_stop)
            if with_outcome:
                o, h, l, c, last = e['o'], e['h'], e['l'], e['c'], e['last']
                r[f'SIG{d}'] = np.nan if r[f'thru{d}'] else walk(o, h, l, c, ei, last, s, F, sig_stop); r[f'FILL{d}'] = walk(o, h, l, c, ei, last, s, F, F - s * sd)
        if with_outcome:
            r['base'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], ei, e['last'], s, sd, None)[0]; r['parity'] = walk(e['o'], e['h'], e['l'], e['c'], ei, e['last'], s, float(e['o'][ei]), float(e['o'][ei]) - s * sd)
        rows.append(r)
    D = pd.DataFrame(rows); D['abs_t'] = pd.to_datetime(D.date) + pd.to_timedelta(D['T'], unit='s'); D = D.sort_values('abs_t', kind='stable').reset_index(drop=True); return D, miss

def pass_prob(daily):
    pj = os.path.join(OUT, 'exec_package_daily.json'); json.dump({k: [round(x, 2) for x in v] for k, v in daily.items()}, open(pj, 'w'))
    js = f"import('./scripts/learning_monitor_build.mjs').then((m) => {{ const d = JSON.parse(require('fs').readFileSync('{pj}', 'utf8')); const o = {{}}; for (const [k, v] of Object.entries(d)) o[k] = m.passProbability(v); console.log(JSON.stringify(o)); process.exit(0); }})"
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True); return json.loads(p.stdout.strip().split('\n')[-1]) if p.returncode == 0 else {}

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    D, miss = collect(st == 'run'); ok = D[D.F10.notna() & D.F3.notna()]
    print(f'explore RTH onsets with a per-second file: {len(D)} on {D.date.nunique()} days (days without a file: {miss}); with fills at 10 s and 3 s: {len(ok)} | fill already through the signal-anchored stop: {int(ok.thru10.sum())} at 10 s, {int(ok.thru3.sum())} at 3 s')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_exec_package_20261112', dataWindow: '2023-04..2025-05-16 explore RTH', kind: 'EXPLORE', tests: 3, label: 'A48 liquidity pull fill-anchored stop, 3 s submit, drift guard (T38a-c)', script: 'scripts/fable_review_20261112/exec_package.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A48', claimSlug: 'fable_exec_package_20261112', ref: 'exec_package_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D.drop(columns='abs_t').to_csv(os.path.join(OUT, 'exec_package_trades.csv'), index=False); ok = D[D.F10.notna() & D.F3.notna()].reset_index(drop=True)
    pd_ = float(np.abs(ok.base - ok.parity).max()); assert pd_ < 1e-9, f'walk() must equal sim_vac at the model entry: max diff {pd_}'; print(f'parity: walk() at the model entry equals sim_vac on {len(ok)} trades (max diff {pd_:.1e})')
    P = ok[ok.SIG10.notna()].reset_index(drop=True); mid = sorted(P.date.unique())[P.date.nunique() // 2]; res = []
    def best5(dates, diff): s = pd.Series(diff).groupby(dates).sum().sort_values(ascending=False).index[:5]; return ~pd.Series(dates).isin(s).values
    dA = (P.FILL10 - P.SIG10).values; mA = boot_mean(P.date.values, dA); pA = float(np.mean(mA <= 0)); k5 = best5(P.date.values, dA)
    hA = [dA[(P.date < mid).values].mean(), dA[(P.date >= mid).values].mean()]; res.append(('T38a mean net FILL10 minus SIG10', dA.mean(), mA, pA, hA, dA[k5].mean()))
    tl = lambda mask: tail_mean(P.FILL10.values[mask]) - tail_mean(P.SIG10.values[mask]); mB = boot_tail(P.date.values, P.FILL10.values, P.SIG10.values); pB = float(np.mean(mB <= 0))
    res.append(('T38b mean of worst 5% of trades FILL10 minus SIG10', tl(np.ones(len(P), bool)), mB, pB, [tl((P.date < mid).values), tl((P.date >= mid).values)], tl(k5)))
    Q = ok[ok.SIG10.notna() & ok.SIG3.notna()].reset_index(drop=True); dC = (Q.SIG3 - Q.SIG10).values; mC = boot_mean(Q.date.values, dC); pC = float(np.mean(mC <= 0)); kC = best5(Q.date.values, dC)
    res.append(('T38c mean net SIG3 minus SIG10', dC.mean(), mC, pC, [dC[(Q.date < mid).values].mean(), dC[(Q.date >= mid).values].mean()], dC[kC].mean()))
    adj = holm(np.array([x[3] for x in res]))
    print(f'\nBASELINE live design SIG10: {P.SIG10.mean():+.2f} points per trade (N {len(P)}, {P.date.nunique()} days); model entry at the next open (the usual explore figure): {ok.base.mean():+.2f}; worst 5% mean {tail_mean(P.SIG10.values):+.1f}')
    for (lab, est, m, p, h, nb), ad in zip(res, adj):
        print(f'COUNTED {lab}: {est:+.3f} [90%: {np.percentile(m, 5):+.3f}, {np.percentile(m, 95):+.3f}] p {p:.4f} Holm {ad:.4f} | halves {h[0]:+.3f} / {h[1]:+.3f} | without the 5 best days {nb:+.3f} | MDE {2.12 * m.std():.3f} | LEAD {bool(ad < 0.10 and min(h) > 0 and nb > 0)}')
    q = lambda x: ' / '.join(f'{v:.2f}' for v in np.percentile(x, [5, 25, 50, 75, 95, 99]))
    print(f'\nDESCRIPTIVE realized risk at fill / planned risk (SIG10; FILL arms are 1.00 by construction), percentiles 5/25/50/75/95/99: {q(ok.risk10)} | share above 1.25: {100 * (ok.risk10 > 1.25).mean():.1f}%, below 0.75: {100 * (ok.risk10 < 0.75).mean():.1f}% | at 3 s: {q(ok.risk3)}')
    print(f'  fill already through the stop (live skips these): {int(ok.thru10.sum())} of {len(ok)}; those trades taken with the fill-anchored stop average {ok[ok.thru10].FILL10.mean():+.2f} (N {int(ok.thru10.sum())})')
    print(f'  slip vs the model entry at 10 s: mean {(ok.s * (ok.F10 - ok.ca)).mean():+.2f}, sd {(ok.s * (ok.F10 - ok.ca)).std():.2f}; at 3 s: mean {(ok.s * (ok.F3 - ok.ca)).mean():+.2f}, sd {(ok.s * (ok.F3 - ok.ca)).std():.2f}')
    arms = {'SIG10': 'SIG10', 'FILL10': 'FILL10', 'SIG3': 'SIG3', 'FILL3': 'FILL3'}; daily = {k: (2.0 * ok[ok[v].notna()].groupby('date')[v].sum()).tolist() for k, v in arms.items()}; pp = pass_prob(daily)
    print('  pass / bust / undecided (3000 target, 2000 EOD trail, daily dollars at 2 per point, block 3): ' + '; '.join(f"{k} {x.get('pPass', float('nan')):.3f} / {x.get('pBust', float('nan')):.3f} / {x.get('pUndecided', float('nan')):.3f} (median days {x.get('medianDaysToFinish')})" for k, x in pp.items()))
    print('  means: ' + ', '.join(f'{k} {ok[v].mean():+.2f} (N {int(ok[v].notna().sum())}, worst {ok[v].min():+.0f})' for k, v in arms.items()))
    sd_ = json.load(open(SEED_FILE)); hist = list(sd_['r']); qq, win = sd_['q'], sd_['window']; skip = []
    for _, row in ok.sort_values('abs_t' if 'abs_t' in ok else 'date').iterrows():
        cut = guard_cut(hist, qq, win); skip.append((row.name, bool(cut is not None and row.r10 > cut)));
        if row.r10 == row.r10: hist.append(float(row.r10))
    ok['skip'] = pd.Series(dict(skip)); T = ok[ok.SIG10.notna()]; S, K = T[T.skip], T[~T.skip]; worst = T.SIG10 <= np.percentile(T.SIG10, 1)
    print(f'\nDRIFT GUARD (live formula and seed: q {qq}, window {win}, seeded with {len(sd_["r"])} explore tell values): would skip {len(S)} of {len(T)} ({100 * len(S) / len(T):.1f}%); skipped set mean {S.SIG10.mean():+.2f} vs kept {K.SIG10.mean():+.2f}; saved per signal if skipped {-S.SIG10.sum() / len(T):+.3f} points | worst 1% of trades inside the skipped set: {int((worst & T.skip).sum())} of {int(worst.sum())} | r at 10 s: median {T.r10.median():.2f}, 99th {np.percentile(T.r10.dropna(), 99):.2f}, max {T.r10.max():.2f}')

if __name__ == '__main__': main()
