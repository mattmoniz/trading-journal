"""Register row 384 (family vix_gamma_sizing_20261207, six counted tests; plan docs/VIX_GAMMA_SIZING_PREREG_20261207.md). The user 2026-12-07: "Why can't we use the Vicks against
those trades to put on more size or better trades ... and use that vix gamma thing". DO THE VIX BIG-DAY GAUGE (VIX9D / VIX) OR DEALER GAMMA (SqueezeMetrics GEX), READ AT THE CLOSE
BEFORE A SESSION, SAY WHEN THE SAVED RULE BOOKS PAY MORE? Row 381's 56 books (NQ 2016-10..2025-05), row 383's three fixed families; no bar loaded, no rule re-run.
  gauge   percentile of the prior close's value among the 60 trading days before it (causal); top third >= 2/3, bottom third <= 1/3
  gap     per rule, mean z on top-third days minus bottom-third days (z = gross per ADR20 / the rule's own sd); pooled, weight n_t n_b / (n_t + n_b) (row 381's gap)
  counted family (3) x gauge (2), two-sided, day-block bootstrap (21 days, 2,000 draws), Holm 0.10
Stages: power (trade counts only, no outcome) | selftest | run (logs ONE look first, hr-023) | audit (trade-by-trade recount)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vix_gamma_sizing.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts')):
    sys.path.insert(0, _p)
import edge_rotation as ER  # noqa: E402
from edge_rotation_vault import family_of  # noqa: E402

L = ER.L
OUT = os.path.join(ER.EP, 'vix_gamma_sizing')
FAMILY = CLAIM = 'vix_gamma_sizing_20261207'
PREREG = 'docs/VIX_GAMMA_SIZING_PREREG_20261207.md'
FAMS = ('with the move', 'overnight fades and levels', 'cash fades and levels')
GAUGES = ('VIX ratio', 'gamma')
LOOKBACK, BLOCK, N_BOOT, ALPHA, VIX1D_FROM = 60, 21, 2000, 0.10, '2022-05-13'
GEX_CSV = os.path.join(ROOT, 'data', 'external', 'squeezemetrics_DIX.csv')
Z_USD = 347.0          # one unit of a rule's own spread in dollars on one MNQ at today's range (trade-weighted 0.185 ADR20, row 383's note)


def gauges():
    """date -> raw gauge values at that day's close (VIX ratio, VIX1D ratio, gamma)."""
    from ml_meta_labeling.db import get_connection
    c = get_connection()
    V = pd.read_sql("SELECT trade_date, symbol, close::float AS close FROM iv_daily_history WHERE symbol IN ('VIX','VIX9D','VIX1D') AND close > 0", c); c.close()
    V = V.pivot_table(index='trade_date', columns='symbol', values='close'); V.index = pd.to_datetime(V.index)
    G = pd.read_csv(GEX_CSV, usecols=['date', 'gex']); G.index = pd.to_datetime(G.date)
    out = pd.DataFrame({'VIX ratio': V['VIX9D'] / V['VIX'], 'VIX1D ratio': V['VIX1D'] / V['VIX']}).join(G.gex.rename('gamma'), how='outer')
    return out.sort_index()


def pct_prior(s, n=LOOKBACK):
    """Causal percentile of each value among the n values before it (that day's own close included as the value being ranked, the n before as the reference)."""
    s = s.dropna(); v = s.to_numpy(); out = np.full(len(v), np.nan)
    for i in range(n, len(v)):
        out[i] = (v[i - n:i] < v[i]).mean() + 0.5 * (v[i - n:i] == v[i]).mean()
    return pd.Series(out, s.index)


def session_pct(raw, days):
    """For each session date d: the percentile at the last close strictly BEFORE d (known before the session's first trade, overnight included)."""
    res = {}
    for g in raw.columns:
        p = pct_prior(raw[g]); idx = p.index.searchsorted(days, side='left') - 1
        res[g] = np.where(idx >= 0, p.to_numpy()[np.clip(idx, 0, None)], np.nan)
    return pd.DataFrame(res, index=days)


def masks(pc):
    top = np.asarray(pc >= 2 / 3); bot = np.asarray(pc <= 1 / 3)
    return top & np.isfinite(pc), bot & np.isfinite(pc)


def arrays(Z, N, rows, top, bot):
    Zs, Ns = Z[rows], N[rows]
    return Zs * top, Ns * top, Zs * bot, Ns * bot


def one(arr, days, seed):
    g, nr, nt, nb = ER.gap(*arr); T = arr[0].shape[1]; rng = np.random.default_rng(seed)
    bs = np.array([ER.gap(*arr, idx=ER.blocks(T, BLOCK, rng))[0] for _ in range(N_BOOT)]); bs = bs[np.isfinite(bs)]
    p = float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean()))); p = max(p, 2.0 / len(bs)); h = np.asarray(days < pd.Timestamp(ER.SPLIT))
    return dict(gap_sd_units=round(g, 5), usd_gap=round(g * Z_USD, 2), rules=nr, top_trades=nt, bottom_trades=nb, p_two=round(p, 4), se=round(float(bs.std()), 5),
                ci90=[round(float(np.percentile(bs, 5)), 5), round(float(np.percentile(bs, 95)), 5)],
                halves=[round(ER.gap(*arr, idx=np.flatnonzero(h))[0], 5), round(ER.gap(*arr, idx=np.flatnonzero(~h))[0], 5)])


def holm(ps):
    k = len(ps); o = np.argsort(ps); adj = np.empty(k); run = 0.0
    for r, i in enumerate(o):
        run = max(run, min(1.0, (k - r) * ps[i])); adj[i] = run
    return adj


def dollars(U, N, rows, pc):
    """Described: dollars a trade (one MNQ today, after 3 dollars) on top / middle / bottom days, and the 2-on-favoured-third sizing against flat 1, per year."""
    top, bot = masks(pc); mid = np.isfinite(pc) & ~top & ~bot; f = lambda m: (float(U[rows][:, m].sum()), int(N[rows][:, m].sum()))   # noqa: E731
    out = {}
    for k, m in (('top', top), ('middle', mid), ('bottom', bot)):
        s, n = f(m); out[k] = dict(usd_per_trade=round(s / max(n, 1), 2), trades=n)
    return out


def sizing(U, N, rows, pc, favour, days):
    top, bot = masks(pc); fav = top if favour == 'top' else bot; ok = np.isfinite(pc); yrs = (days[ok].max() - days[ok].min()).days / 365.25
    flat = U[rows][:, ok].sum(); sized = flat + U[rows][:, fav].sum()
    return dict(favoured_third=favour, flat_usd_per_year=round(flat / yrs, 0), sized_usd_per_year=round(sized / yrs, 0), extra_contract_trades=int(N[rows][:, fav].sum()))


def load():
    lib = ER.library(); names, days, Z, N, U, tr = ER.panel(lib); pcs = session_pct(gauges(), days)
    fam = {f: np.array([i for i, n in enumerate(names) if family_of(n) == f]) for f in FAMS}
    return lib, names, days, Z, N, U, tr, pcs, fam


def power():
    """Trade counts only (N), no result read: the standard error each gap would have with unit-variance trades and no day clustering, and the 80% find size."""
    lib = ER.library(); names, days, Z, N, U, tr = ER.panel(lib); del Z, U; pcs = session_pct(gauges(), days); res = {}
    for f in FAMS:
        rows = np.array([i for i, n in enumerate(names) if family_of(n) == f])
        for g in GAUGES:
            top, bot = masks(pcs[g].to_numpy()); nt, nb = N[rows][:, top].sum(1), N[rows][:, bot].sum(1); use = (nt >= 30) & (nb >= 30); w = (nt * nb / (nt + nb))[use]
            se = 1 / np.sqrt(w.sum()); res[f'{f} | {g}'] = dict(rules=int(use.sum()), top=int(nt[use].sum()), bottom=int(nb[use].sum()), se_unclustered=round(se, 4),
                                                              find80_sd=round(3.0 * se * 1.5, 3), find80_usd=round(3.0 * se * 1.5 * Z_USD, 1))
    print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=FAMILY, dataWindow=f'{ER.LO}..{ER.HI} NQ, saved per-trade books only; VIX9D / VIX / VIX1D closes; SqueezeMetrics GEX', kind='EXPLORE', tests=6,
                             script='scripts/edge_plan/vix_gamma_sizing.py', prereg=PREREG, claimSlug=CLAIM, ref='register row 384',
                             label="row 384: does the VIX big-day gauge or dealer gamma (prior close) say when the library's families pay more (the user's 'use the VIX against those trades'); two-sided, Holm 0.10",
                             notes={'reads': 'row 381 saved books; iv_daily_history; squeezemetrics_DIX.csv'}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(mk, 'w').write(str(lk))
    lib, names, days, Z, N, U, tr, pcs, fam = load(); print('look', open(mk).read().strip(), '| rules', len(names), '| trades', int(N.sum()), '| days', len(days), flush=True)
    res = {'counted': {}, 'described': {}}; keys = []
    for i, f in enumerate(FAMS):
        for j, g in enumerate(GAUGES):
            top, bot = masks(pcs[g].to_numpy()); res['counted'][f'{f} | {g}'] = one(arrays(Z, N, fam[f], top, bot), days, 384_000 + 10 * i + j); keys.append(f'{f} | {g}')
    adj = holm(np.array([res['counted'][k]['p_two'] for k in keys]))
    for k, a in zip(keys, adj):
        r = res['counted'][k]; r['p_holm'] = round(float(a), 4); r['verdict'] = ER.verdict(r['gap_sd_units'], r['p_two'], a, r['halves'])
    for f in FAMS:
        for g in GAUGES:
            pc = pcs[g].to_numpy(); d = dollars(U, N, fam[f], pc); fav = 'top' if d['top']['usd_per_trade'] >= d['bottom']['usd_per_trade'] else 'bottom'
            res['described'][f'{f} | {g}'] = dict(dollars=d, sizing_in_hindsight=sizing(U, N, fam[f], pc, fav, days))
        v1 = pcs['VIX1D ratio'].to_numpy().copy(); v1[np.asarray(days < pd.Timestamp(VIX1D_FROM))] = np.nan; top, bot = masks(v1)
        r = one(arrays(Z, N, fam[f], top, bot), days, 384_900 + FAMS.index(f)); r.pop('halves'); res['described'][f'{f} | VIX1D ratio 2022-05..2025-05'] = dict(gap=r, dollars=dollars(U, N, fam[f], v1))
    for g in GAUGES:
        top, bot = masks(pcs[g].to_numpy()); arr = arrays(Z, N, np.arange(len(names)), top, bot); so, no, sf, nf = (a.sum(1) for a in arr); use = (no >= 30) & (nf >= 30)
        gg = so[use] / no[use] - sf[use] / nf[use]; res['described'][f'rules above / below zero | {g}'] = [int((gg > 0).sum()), int((gg < 0).sum())]
    json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1))


def audit():
    """Second method: trade by trade, explicit day sets per rule, no day arrays."""
    lib, names, days, Z, N, U, tr, pcs, fam = load(); saved = json.load(open(os.path.join(OUT, 'result.json')))['counted']; bad = 0
    for f in FAMS:
        for g in GAUGES:
            top, bot = masks(pcs[g].to_numpy()); num = den = 0.0
            for r in fam[f]:
                t, z, _, _ = tr[names[r]]; a = z[top[t]]; b = z[bot[t]]
                if len(a) >= 30 and len(b) >= 30:
                    w = len(a) * len(b) / (len(a) + len(b)); num += w * (a.mean() - b.mean()); den += w
            v = round(num / den, 5); ok = abs(v - saved[f'{f} | {g}']['gap_sd_units']) < 1e-5; bad += not ok; print(f'{f} | {g}: recount {v} saved {saved[f"{f} | {g}"]["gap_sd_units"]} {"OK" if ok else "MISMATCH"}')
    sys.exit(1 if bad else 0)


def selftest():
    ok = []
    s = pd.Series(np.arange(100, dtype=float), pd.bdate_range('2020-01-01', periods=100)); p = pct_prior(s)
    ok.append(('a rising series reads the top percentile, causal', bool(np.isnan(p.iloc[59]) and p.iloc[60] == 1.0)))
    raw = pd.DataFrame({'x': s}); days = pd.DatetimeIndex([s.index[70]]); sp = session_pct(raw, days)
    ok.append(('a session uses the close strictly before it', bool(sp.x.iloc[0] == p.iloc[69])))
    rng = np.random.default_rng(1); R, T = 4, 600; N = (rng.random((R, T)) < 0.6).astype(float); pc = rng.random(T); top, bot = masks(pc)
    Z = rng.normal(size=(R, T)) * N; g0 = ER.gap(*arrays(Z, N, np.arange(R), top, bot))[0]
    Z2 = Z + 0.5 * N * top; g1 = ER.gap(*arrays(Z2, N, np.arange(R), top, bot))[0]
    ok.append(('no structure reads near zero', abs(g0) < 0.15)); ok.append(('a planted top-third lift of 0.5 is seen', 0.35 < g1 - 0 < 0.65 + abs(g0)))
    ok.append(('holm', bool(np.allclose(holm(np.array([0.01, 0.04, 0.03])), [0.03, 0.06, 0.06]))))
    for n, g in ok:
        print('PASS' if g else 'FAIL', n)
    sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    {'power': power, 'selftest': selftest, 'run': run, 'audit': audit}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
