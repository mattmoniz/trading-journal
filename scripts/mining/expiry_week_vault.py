"""Register row 486: the expiry-week Mon-Thu morning long (blind 09:30 + half-hour confirmed), NQ and ES, on the untouched 2010-2015 years.
Prereg (FROZEN 12:22 ET 2026-12-13, before any vault result): docs/EXPIRY_WEEK_MORNING_VAULT_PREREG_20261213.md

  scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_vault.py selftest                       # the graphical procedure on hand-worked cases
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_vault.py check  # ALREADY-READ 2016..2025-05-16: must reproduce look 1355
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_vault.py vault  # THE one vault look (user go 2026-12-13 12:20 'Yes, open the vault')

Trades come from row 485's real functions (expiry_week_forward.calendar_keys / build_rows / legs_for; hr-022), arms A and K1A only: the vault go
covers the morning trade, so no overnight (ONT) or Friday key is ever built on vault days.
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'scripts', 'statbook'), os.path.join(REPO, 'scripts', 'mining'), os.path.join(REPO, 'scripts', 'quant')]
import days as DY  # noqa: E402
import calendar_vault as CV  # noqa: E402
import expiry_week_forward as X  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'expiry_week_morning_vault_20261213'
PREREG = 'docs/EXPIRY_WEEK_MORNING_VAULT_PREREG_20261213.md'
WINDOWS = {'check': ('2016-01-01', '2025-05-16'), 'vault': ('2010-01-01', '2015-12-31')}
HALF_SPLIT = {'check': '2020-12-31', 'vault': '2012-12-31'}
ALPHA = 0.05
HYP = ['V1', 'V2', 'V1k', 'V2k']                        # V1 NQ blind, V2 ES blind, V1k NQ confirmed, V2k ES confirmed
ARM_OF = {'V1': ('NQ', 'A'), 'V2': ('ES', 'A'), 'V1k': ('NQ', 'K1A'), 'V2k': ('ES', 'K1A')}
W0 = {'V1': 0.5, 'V2': 0.5, 'V1k': 0.0, 'V2k': 0.0}
G0 = {('V1', 'V1k'): 1.0, ('V2', 'V2k'): 1.0, ('V1k', 'V2'): 1.0, ('V2k', 'V1'): 1.0}
OUT = os.path.join(REPO, 'scratch', 'calendar_vault', 'expiry_week_vault_result.json')


def graphical(p, alpha=ALPHA, w0=W0, g0=G0):
    """Bretz et al. (2009) sequentially rejective graphical procedure. p: {hyp: p-value}. Returns {hyp: (rejected, alpha it was judged at)}."""
    H = list(w0); w = dict(w0); G = {(a, b): g0.get((a, b), 0.0) for a in H for b in H if a != b}
    judged = {h: w[h] * alpha for h in H}; rej = set()
    while True:
        live = [h for h in H if h not in rej]
        for h in live:
            judged[h] = max(judged[h], w[h] * alpha)
        cand = [h for h in live if w[h] > 0 and p[h] <= w[h] * alpha]
        if not cand:
            break
        j = cand[0]; rej.add(j); rest = [h for h in H if h not in rej]
        for l in rest:
            w[l] = w[l] + w[j] * G[(j, l)]
        G2 = {}
        for l in rest:
            for k in rest:
                if l == k:
                    continue
                den = 1 - G[(l, j)] * G[(j, l)]
                G2[(l, k)] = (G[(l, k)] + G[(l, j)] * G[(j, k)]) / den if den > 1e-12 else 0.0
        G.update(G2); w[j] = 0.0
    return {h: (h in rej, judged[h]) for h in H}


def trades(root, D, lo, hi, expiry=True):
    """Arms A and K1A only. expiry=False builds the same rule on other weeks' Mon-Thu (the contrast), keyed to that week's Friday."""
    if expiry:
        keys = [k for k in X.calendar_keys(lo, hi) if k[1] in ('A', 'K1A')]
    else:
        keys = [(d, a, d + pd.Timedelta(days=4 - d.dayofweek)) for d in pd.bdate_range(lo, hi)
                if d.dayofweek <= 3 and X.expiry_friday_of(d) is None for a in ('A', 'K1A')]
    r = pd.DataFrame(X.build_rows(root, D, keys), columns=X.COLS)
    r = r[r.status == 'SCORED'].copy()
    r['net'] = r.pts_gross / r.adr20 - CV.COST_ADR[root]                  # today's cost ratio (house convention)
    r['net_era'] = r.pts_net / r.adr20                                     # era cost: real points cost / that day's ADR20 (described)
    r['date'] = pd.to_datetime(r.date)
    return r.sort_values('date')


def summarize(x, d, split):
    x = np.asarray(x, float); d = pd.DatetimeIndex(d)
    h1, h2 = x[d <= pd.Timestamp(split)], x[d > pd.Timestamp(split)]
    return dict(n=int(len(x)), mean=float(x.mean()), t=float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))), p=float(V.stationary_boot_p(x)),
                ci90=[float(v) for v in V.block_ci(x)], half1=float(h1.mean()) if len(h1) else None, half2=float(h2.mean()) if len(h2) else None,
                n_half=[int(len(h1)), int(len(h2))], win=float(np.mean(x > 0)), median=float(np.median(x)), worst=float(x.min()),
                by_year={int(k): round(float(v), 3) for k, v in pd.Series(x, index=d.year).groupby(level=0).mean().items()})


def log_look(mode, window, tests, label):
    note = {'mode': mode, 'user_go': "2026-12-13 12:20 'Yes, open the vault' (the morning-trade test only: blind + half-hour confirmed, NQ + ES)"}
    lk = dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script='scripts/mining/expiry_week_vault.py', prereg=PREREG,
              claimSlug=FAMILY, notes=json.dumps(note), ref=f'{FAMILY} {mode}')
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    if lid is None and mode == 'vault':
        sys.exit('look ledger returned no id (vault look already logged?): refusing to read the vault twice')
    return lid


def run(mode):
    lo, hi = WINDOWS[mode]
    if mode == 'check':
        lid = log_look(mode, f'{lo}..{hi} NQ+ES RTH minutes (already read, look 1355): end-to-end code check, no new information', 0,
                       'Row 486 code check: reproduce the expiry-week morning map (look 1355) before the vault look')
    else:
        lid = log_look(mode, f'VAULT {lo}..{hi} NQ+ES RTH minutes: expiry-week Mon-Thu morning long, blind + half-hour confirmed, 4 hypotheses (graphical, FWER 0.05)', 4,
                       "Row 486 vault look: the expiry-week morning long on untouched 2010-2015 (user go 2026-12-13 'Yes, open the vault')")
    print('look', lid)
    res, raw = {}, {}
    for root in ('NQ', 'ES'):
        D = DY.load(root)
        e, o = trades(root, D, lo, hi, True), trades(root, D, lo, hi, False)
        for h, (r_, arm) in ARM_OF.items():
            if r_ != root:
                continue
            xe, xo = e[e.arm == arm], o[o.arm == arm]
            s = summarize(xe.net, xe.date, HALF_SPLIT[mode])
            s |= dict(root=root, arm=arm, other_weeks_mean=float(xo.net.mean()), other_weeks_n=int(len(xo)), contrast=float(xe.net.mean() - xo.net.mean()),
                      era_cost_net=float(xe.net_era.mean()), first=str(xe.date.min().date()), last=str(xe.date.max().date()),
                      today_pts=float(xe.net.mean() * CV.TODAY_ADR[root]), today_usd=float(xe.net.mean() * CV.TODAY_ADR[root] * CV.USD_PT[root]))
            res[h] = s; raw[h] = (round(s['mean'], 3), s['n'])
    if mode == 'check':
        want = {'V1': (0.046, 432), 'V1k': (0.049, 229), 'V2': (0.040, 432), 'V2k': (0.038, 228)}
        print('reproduced (mean, n):', raw, '| must equal the map (look 1355):', want)
        assert raw == want, (raw, want)
        print('CHECK OK')
        return
    proc = graphical({h: res[h]['p'] for h in HYP})
    for h in HYP:
        r = res[h]; rejected, a = proc[h]; halves = (r['half1'] or 0) > 0 and (r['half2'] or 0) > 0
        right = r['contrast'] > 0 if r['arm'] == 'A' else True
        r |= dict(rejected=bool(rejected), judged_alpha=float(a), halves_positive=bool(halves),
                  verdict='CONFIRMED' if rejected and halves and right else 'LEAN' if r['p'] < 0.10 and halves else 'NOT SHOWN')
        print(f"{h} {r['root']} {r['arm']:3s} n {r['n']:3d} net {r['mean']:+.4f} ADR20 (t {r['t']:+.2f}, p {r['p']:.3f}, judged at {a:.3f}, 90% {r['ci90'][0]:+.3f}..{r['ci90'][1]:+.3f})"
              f" halves {r['half1']:+.3f}/{r['half2']:+.3f} other weeks {r['other_weeks_mean']:+.4f} win {r['win']:.0%} era-cost {r['era_cost_net']:+.4f}"
              f" today {r['today_pts']:+.1f} pts ${r['today_usd']:+.0f} -> {r['verdict']}  by year {r['by_year']}")
    json.dump(dict(look=lid, prereg=PREREG, window=[lo, hi], cost_adr=CV.COST_ADR, results=res), open(OUT, 'w'), indent=1, default=float)
    print('wrote', OUT)


def selftest():
    g = graphical({'V1': 0.03, 'V2': 0.01, 'V1k': 0.04, 'V2k': 0.02})
    # V2 0.01 <= 0.025 -> rejected, V2k gets 0.025; V2k 0.02 -> rejected, V1 gets 0.05; V1 0.03 -> rejected, V1k gets 0.05; V1k 0.04 -> rejected
    assert all(g[h][0] for h in HYP) and abs(g['V1'][1] - 0.05) < 1e-12 and abs(g['V1k'][1] - 0.05) < 1e-12, g
    g = graphical({'V1': 0.03, 'V2': 0.20, 'V1k': 0.001, 'V2k': 0.001})
    assert not any(g[h][0] for h in HYP), g                               # no blind test passes -> nothing, however small the confirmed p
    g = graphical({'V1': 0.02, 'V2': 0.20, 'V1k': 0.03, 'V2k': 0.001})
    # V1 rejected (0.02 <= 0.025) -> V1k at 0.025: 0.03 fails; V2 stays at 0.025, fails; V2k never judged (weight 0)
    assert g['V1'][0] and not g['V1k'][0] and not g['V2'][0] and not g['V2k'][0] and abs(g['V1k'][1] - 0.025) < 1e-12 and g['V2k'][1] == 0.0, g
    g = graphical({'V1': 0.02, 'V2': 0.04, 'V1k': 0.01, 'V2k': 0.5})
    # V1 -> V1k at 0.025: 0.01 rejected -> its 0.025 to V2 (now 0.05): 0.04 rejected -> V2k at 0.05: 0.5 fails
    assert g['V1'][0] and g['V1k'][0] and g['V2'][0] and not g['V2k'][0] and abs(g['V2'][1] - 0.05) < 1e-12, g
    print('selftest OK (graphical procedure, 4 cases)')


if __name__ == '__main__':
    m = sys.argv[1] if len(sys.argv) > 1 else ''
    if m == 'selftest':
        selftest()
    elif m in WINDOWS:
        run(m)
    else:
        sys.exit('usage: expiry_week_vault.py selftest | check | vault')
