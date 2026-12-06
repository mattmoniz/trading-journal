"""More size on the two proven trades: how many contracts can a loss limit carry, and which trade should carry them? (register row 347;
FROZEN prereg docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md; family size_on_proven_20261206). DESCRIPTION ONLY: no counted test, no new trade, no filter.
The saved NQ books of the strong open and of break and run that row 337 read, cut to 2016-11-18..2025-05-16 (nothing after 2025-05-16 and no 2010-2016
file is opened). Dollars on MNQ at ADR20 910.4 after a 1-point round trip. The evaluation race is opening_half_hour_prop's own, unchanged, on the plan
sizes of opening_half_hour_prop_plans.
Stages:  selftest  made-up numbers only.     run  logs the look FIRST, then the table.     audit  plain recounts of the day table and of the race.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/size_on_proven.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import roster_priority as RP  # noqa: E402               the saved books' paths, window and dollar convention (row 337)
import opening_half_hour_prop as PR  # noqa: E402        the evaluation race (run_path / bootstrap), unchanged
import opening_half_hour_prop_plans as PP  # noqa: E402  the plan sizes
import opening_half_hour_sealed as S  # noqa: E402       log_look

FAMILY = CLAIM = 'size_on_proven_20261206'; PREREG = 'docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/size_on_proven.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'size_on_proven')
MIXES = ((1, 0), (2, 0), (3, 0), (4, 0), (0, 1), (0, 2), (1, 1), (2, 1), (3, 1), (2, 2))          # contracts on (strong open, break book)
PLANS = ('50K', '100K', '150K'); PATHS, YEAR, DD_PATHS, SEED = 4000, 252, 10_000, 347_501
ADR_NOW, COST, LO, HI, LATE = RP.ADR_NOW, RP.COST, RP.LO, RP.HI, RP.LATE
SO_STOP = 2.0 * (RP.SO_K * ADR_NOW + COST)                                                      # the strong open's fixed stop, dollars on one MNQ


def days():
    """One row a session: dollars on ONE MNQ from the strong open and from the break book (0 when that book has no trade), and the trade counts."""
    E = pd.read_parquet(RP.SO_BOOK); E = E[E.fifth.astype(bool)].copy(); E['day'] = pd.to_datetime(E.trade_date); E = E[(E.day >= LO) & (E.day <= HI)]
    Z = pd.read_parquet(RP.BR_BOOK).copy(); Z['day'] = pd.to_datetime(Z.trade_date); Z = Z[(Z.day >= LO) & (Z.day <= HI)]
    assert E.day.is_unique and str(Z.day.max().date()) <= HI and str(E.day.max().date()) <= HI
    E['usd'] = 2.0 * (E.gross.astype(float) / E.adr.astype(float) * ADR_NOW - COST)
    Z['usd'] = 2.0 * (Z.gross.astype(float) / Z.adr.astype(float) * ADR_NOW - COST); Z['risk_usd'] = 2.0 * Z.risk.astype(float) / Z.adr.astype(float) * ADR_NOW
    so = E.set_index('day').usd; g = Z.groupby('day'); br, rk, nb = g.usd.sum(), g.risk_usd.sum(), g.size(); cal = so.index.union(br.index)
    D = pd.DataFrame(dict(so=so.reindex(cal).fillna(0.0), br=br.reindex(cal).fillna(0.0), n_so=so.reindex(cal).notna().astype(int), n_br=nb.reindex(cal).fillna(0).astype(int)), index=cal)
    info = dict(sessions=int(len(D)), first=str(cal.min().date()), last=str(cal.max().date()), so_trades=int(len(E)), so_usd=float(E.usd.mean()), so_sd=float(E.usd.std()),
                br_trades=int(len(Z)), br_usd=float(Z.usd.mean()), br_sd=float(Z.usd.std()), br_on_usd=float(Z.usd[Z.cell == 'ON_BO'].mean()), br_ib_usd=float(Z.usd[Z.cell == 'IB_BO'].mean()),
                br_stop_day=float(rk.median()), br_stop_trade=float(Z.risk_usd.median()), so_stop=float(SO_STOP), link=float(np.corrcoef(D.so, D.br)[0, 1]))
    return D, info


def deepest(x):
    eq = np.concatenate([[0.0], np.cumsum(x)]); return float((np.maximum.accumulate(eq) - eq).max())


def year_dd(x, rng, paths=DD_PATHS):
    """The worst drawdown inside one year: YEAR sessions drawn in the race's own block length."""
    nb = -(-YEAR // PR.BLOCK); st = rng.integers(0, len(x) - PR.BLOCK + 1, (paths, nb))
    idx = (st[:, :, None] + np.arange(PR.BLOCK)[None, None, :]).reshape(paths, -1)[:, :YEAR]
    eq = np.concatenate([np.zeros((paths, 1)), np.cumsum(x[idx], axis=1)], axis=1); dd = (np.maximum.accumulate(eq, axis=1) - eq).max(axis=1); tot = eq[:, -1]
    return dict(median=float(np.median(dd)), p90=float(np.quantile(dd, 0.9)), year_usd_median=float(np.median(tot)), losing_year=float((tot < 0).mean()))


def race(x, stop, cost_day, plan, seed):
    PR.LIMIT, PR.TARGET = PP.PLANS[plan]; PR.PATHS = PATHS; rng = np.random.default_rng(seed)
    return dict(plain=PR.bootstrap(x, stop, False, rng), strict=PR.bootstrap(x, stop, True, rng), no_edge_strict=PR.bootstrap(x - x.mean() - cost_day, stop, True, rng))


def stat(D, info, ks, kb, m):
    x = (ks * D.so.to_numpy(float) + kb * D.br.to_numpy(float))[m]; stop = ks * SO_STOP + kb * info['br_stop_day']
    cost_day = 2.0 * COST * (ks * float(D.n_so.to_numpy()[m].mean()) + kb * float(D.n_br.to_numpy()[m].mean())); mu, sd = float(x.mean()), float(x.std())
    r = dict(sessions=int(m.sum()), usd_day=mu, sd_day=sd, year_ratio=mu / sd * float(np.sqrt(YEAR)), usd_year=mu * YEAR, deepest=deepest(x), kelly_room=sd * sd / mu if mu > 0 else float('nan'),
             stop=float(stop), worst_day=float(x.min()), losing_days=float((x < 0).mean()))
    r['year'] = year_dd(x, np.random.default_rng(SEED + 7)); r['plans'] = {p: race(x, stop, cost_day, p, SEED + i) for i, p in enumerate(PLANS)}
    return r


def look_once(tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_run.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{LO}..{HI} NQ: the saved strong-open and break-book trades (row 337 files)', kind='EXPLORE', tests=tests, label=label,
                                                 script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def line(tag, r):
    p = r['plans']; y = r['year']
    return (f"{tag}: ${r['usd_day']:+.1f} a session, spread {r['sd_day']:.0f}, ratio {r['year_ratio']:.2f}, ${r['usd_year']:+,.0f} a year | deepest {r['deepest']:,.0f}, in a year typical {y['median']:,.0f} / 9-in-10 "
            f"{y['p90']:,.0f}, losing years {100 * y['losing_year']:.0f}% | Kelly room {r['kelly_room']:,.0f} | stop {r['stop']:.0f} | pass (strict; no edge) "
            + ' '.join(f"{k} {100 * p[k]['plain']['passed']:.1f} ({100 * p[k]['strict']['passed']:.1f}; {100 * p[k]['no_edge_strict']['passed']:.1f}) d{p[k]['plain']['median_trades_to_pass']:.0f} u{100 * p[k]['plain']['undecided']:.0f}" for k in PLANS))


def run():
    look_once(0, 'Row 347 (no verdict, description): ten size mixes of the strong open and the break book on three plan sizes',
              dict(stage='run', mixes=[list(m) for m in MIXES], plans=list(PLANS), paths=PATHS, note='description only; 10 mixes x 3 plans compared, no significance claimed'))
    D, info = days(); late = np.asarray(D.index >= pd.Timestamp(LATE)); res = dict(info=info, mixes={})
    print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in info.items()}), flush=True)
    for ks, kb in MIXES:
        for per, m in (('all', np.ones(len(D), bool)), ('late', late)):
            r = stat(D, info, ks, kb, m); res['mixes'][f'{ks}|{kb}|{per}'] = r; print(line(f'SO{ks} BR{kb} {per}', r), flush=True)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)


def race_plain(seq, limit, target, stop=None):
    """Written from the prereg's words, not from run_path: +1 pass, -1 fail, 0 undecided. stop=None is the plain race."""
    bal = best = 0.0
    for v in seq:
        if stop is not None and bal - (best - limit) < stop:
            return -1
        bal += v
        if bal <= best - limit:
            return -1
        if bal >= target:
            return 1
        if bal > best:
            best = bal
    return 0


def audit(n_days=300, n_paths=2000):
    D, info = days(); rng = np.random.default_rng(11); bad = 0
    E = pd.read_parquet(RP.SO_BOOK); Z = pd.read_parquet(RP.BR_BOOK); pick = rng.choice(len(D), n_days, replace=False)
    for i in pick:                                                                               # the day table against a row-by-row recount
        d = D.index[i]; s = 0.0; b = 0.0
        for _, r in E[pd.to_datetime(E.trade_date) == d].iterrows():
            if bool(r.fifth):
                s += 2.0 * (float(r.gross) / float(r.adr) * 910.4 - 1.0)
        for _, r in Z[pd.to_datetime(Z.trade_date) == d].iterrows():
            b += 2.0 * (float(r.gross) / float(r.adr) * 910.4 - 1.0)
        bad += int(abs(s - D.so.iloc[i]) > 1e-9 or abs(b - D.br.iloc[i]) > 1e-9)
    print(f'day table: {n_days - bad} of {n_days} sampled sessions equal a row-by-row recount')
    print(f"parity with row 337's table: strong open {info['so_usd']:+.2f} a trade (on file +48.30), break overnight {info['br_on_usd']:+.2f} (+27.20), first hour {info['br_ib_usd']:+.2f} (+22.12)")
    tot = same = 0
    for ks, kb in ((1, 0), (0, 1), (2, 1)):                                                      # the race against a rewrite, same drawn paths
        x = ks * D.so.to_numpy(float) + kb * D.br.to_numpy(float); stop = ks * SO_STOP + kb * info['br_stop_day']
        for plan in PLANS:
            PR.LIMIT, PR.TARGET = PP.PLANS[plan]; nb = PR.CAP // PR.BLOCK
            for _ in range(n_paths // 9 + 1):
                st = rng.integers(0, len(x) - PR.BLOCK + 1, nb); seq = np.concatenate([x[s:s + PR.BLOCK] for s in st])
                for strict in (False, True):
                    tot += 1; same += int(PR.run_path(seq, stop, strict)[0] == race_plain(seq, PR.LIMIT, PR.TARGET, stop if strict else None))
    print(f'race: {same} of {tot} drawn paths end the same way in a rewrite of the race')
    return bad == 0 and same == tot


def selftest():
    ok = []; rng = np.random.default_rng(1); x = rng.permutation(np.repeat([-100.0, 100.0], 100_000))       # exactly balanced: the drawn sample itself has no drift
    PR.LIMIT, PR.TARGET, PR.PATHS = 2000.0, 3000.0, 20_000; a = PR.bootstrap(x, 0.0, False, np.random.default_rng(2)); want = (20 / 21) ** 30
    ok.append((f"a coin-flip walk of 100-dollar steps passes {100 * a['passed']:.1f}% with {100 * a['undecided']:.1f}% undecided at the 3,000-session cap (exact, uncapped: {100 * want:.1f}%)",
               a['passed'] <= want + 0.01 and a['passed'] + a['undecided'] >= want - 0.01))
    PR.PATHS = 2000; y = rng.normal(20.0, 300.0, 3000)
    PR.LIMIT, PR.TARGET = 2000.0, 3000.0; b1 = PR.bootstrap(y, 400.0, True, np.random.default_rng(3)); b3 = PR.bootstrap(2 * y, 800.0, True, np.random.default_rng(3))
    PR.LIMIT, PR.TARGET = 4000.0, 6000.0; b2 = PR.bootstrap(2 * y, 800.0, True, np.random.default_rng(3))
    ok.append(('doubling contracts, loss room and target together leaves the odds unchanged', b1 == b2))
    ok.append((f"doubling contracts in the SAME room lowers the strict odds ({100 * b1['passed']:.1f}% -> {100 * b3['passed']:.1f}%)", b3['passed'] < b1['passed']))
    ok.append(('deepest drawdown of a hand-made series', deepest(np.array([100.0, -300.0, 200.0, -400.0, 500.0])) == 500.0))
    up, dn = year_dd(np.full(600, 10.0), np.random.default_rng(4), 50), year_dd(np.full(600, -10.0), np.random.default_rng(4), 50)
    ok.append(('a year of steady gains has no drawdown; a year of steady 10-dollar losses has 2,520', up['median'] == 0.0 and dn['p90'] == 2520.0 and dn['losing_year'] == 1.0))
    seqs = [rng.normal(5.0, 400.0, 400) for _ in range(300)]
    ok.append(('the rewrite of the race agrees with run_path on 600 made-up paths', all(PR.run_path(s, 350.0, st)[0] == race_plain(s, PR.LIMIT, PR.TARGET, 350.0 if st else None) for s in seqs for st in (False, True))))
    for name, good in ok:
        print('PASS' if good else 'FAIL', name)
    print(f'{sum(g for _, g in ok)} of {len(ok)}'); return all(g for _, g in ok)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'selftest':
        sys.exit(0 if selftest() else 1)
    elif stage == 'run':
        run()
    elif stage == 'audit':
        sys.exit(0 if audit() else 1)
    else:
        print(__doc__); sys.exit(2)
