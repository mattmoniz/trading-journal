#!/usr/bin/env python3
"""Row 567 (docs/NQ_ES_INTRADAY_ROTATION_PREREG_20261214.md): NQ minus ES return 09:30 open -> 10:59 close; top-quarter splits (causal, trailing 250) traded WITH the split
as a dollar-equal pair 11:00 open -> 15:54 close, $51,000 a leg, $5 a pair. Stages: selftest | counts (unsigned) | run (one EXPLORE look, 1 counted test).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nq_es_rotation.py <selftest|counts|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import noise_band_momentum as NB  # noqa: E402
import context_pass as CP  # noqa: E402
QV = NB.QV
FAMILY = CLAIM = 'nq_es_rotation_20261214'; PREREG = 'docs/NQ_ES_INTRADAY_ROTATION_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/nq_es_rotation.py'
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'nq_es_rotation')
SIG_BAR, ENTRY_BAR, EXIT_BAR, X1300, X1430 = 89, 90, 384, 209, 299   # bar index from 09:30: 10:59 close, 11:00 open, 15:54 close, 12:59 / 14:29 close
LEG, COST, PCT, LOOK, MINP, HALF, FIRST, ALPHA = 51000.0, 5.0, 75, 250, 120, pd.Timestamp('2021-01-01'), pd.Timestamp('2016-10-01'), 0.05


def causal_fire(a, look=LOOK, minp=MINP, pct=PCT):
    a = np.asarray(a, float); out = np.zeros(len(a), bool); thr = np.full(len(a), np.nan); ok = np.flatnonzero(np.isfinite(a))
    for j, i in enumerate(ok):
        if j < minp: continue
        prior = a[ok[max(0, j - look):j]]; thr[i] = np.percentile(prior, pct); out[i] = a[i] > thr[i]
    return out, thr


def pair_usd(side, n0, n1, e0, e1, leg=LEG, cost=COST):
    """side x (NQ return - ES return) over the hold x dollars a leg, minus the pair cost."""
    return side * ((n1 / n0 - 1.0) - (e1 / e0 - 1.0)) * leg - cost


def table():
    gn, ge = NB.load('NQ'), NB.load('ES'); dn = pd.DatetimeIndex(gn['days']); de = pd.DatetimeIndex(ge['days']); common = dn.intersection(de)
    common = common[common >= FIRST]; i_n, i_e = dn.get_indexer(common), de.get_indexer(common)
    def col(g, ix, k, b): return g[k][ix, b]
    T = pd.DataFrame(dict(day=common, n_open=col(gn, i_n, 'open', 0), n_sig=col(gn, i_n, 'close', SIG_BAR), n_in=col(gn, i_n, 'open', ENTRY_BAR), n_out=col(gn, i_n, 'close', EXIT_BAR),
                          n_13=col(gn, i_n, 'close', X1300), n_1430=col(gn, i_n, 'close', X1430), e_open=col(ge, i_e, 'open', 0), e_sig=col(ge, i_e, 'close', SIG_BAR),
                          e_in=col(ge, i_e, 'open', ENTRY_BAR), e_out=col(ge, i_e, 'close', EXIT_BAR), e_13=col(ge, i_e, 'close', X1300), e_1430=col(ge, i_e, 'close', X1430),
                          n_vol_am=np.nansum(gn['volume'][i_n, :SIG_BAR + 1], axis=1)))
    T['rel'] = (T.n_sig / T.n_open - 1.0) - (T.e_sig / T.e_open - 1.0)
    T['tradeable'] = T[['n_open', 'n_sig', 'n_in', 'n_out', 'e_open', 'e_sig', 'e_in', 'e_out']].notna().all(axis=1)
    T.loc[~T.tradeable, 'rel'] = np.nan
    fire, thr = causal_fire(np.abs(T.rel.to_numpy())); T['fire'], T['thr'], T['side'] = fire, thr, np.sign(T.rel).fillna(0)
    return T


def counts():
    os.makedirs(OUT, exist_ok=True); T = table(); F = T[T.fire]
    gross_abs = np.abs(((F.n_out / F.n_in - 1) - (F.e_out / F.e_in - 1)) * LEG)   # unsigned size of the afternoon split
    sd = float((((F.n_out / F.n_in - 1) - (F.e_out / F.e_in - 1)) * LEG).std(ddof=1))
    r = dict(sessions=int(T.tradeable.sum()), fires=int(len(F)), fires_per_year={int(y): int(c) for y, c in F.groupby(F.day.dt.year).size().items()},
             median_abs_morning_split_bp=round(float(np.nanmedian(np.abs(T.rel)) * 1e4), 2), median_abs_afternoon_split_usd=round(float(gross_abs.median()), 2), sd_usd=round(sd, 2),
             finds_80pct_usd=round(2.49 * sd / np.sqrt(len(F)), 2), cost=COST)
    json.dump(r, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(r, indent=1))


def trend_seat_corr(days, x):
    p = os.path.join(REPO, 'scratch', 'edge_plan', 'seat_book_today', 'sessions.parquet')
    if not os.path.exists(p): return None
    S = pd.read_parquet(p, columns=['day', 'nb_usd_drops']).set_index('day').nb_usd_drops; y = pd.Series(x, index=pd.DatetimeIndex(days)).reindex(S.index).fillna(0.0)
    return float(np.corrcoef(y, S)[0, 1])


def run():
    os.makedirs(OUT, exist_ok=True); rp, mk = os.path.join(OUT, 'result.json'), os.path.join(OUT, 'look.txt')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run',
                            dataWindow='NQ + ES 1-min cash hours 2016-10..2025-05-16; nothing later', label="Row 567: NQ vs ES 09:30-11:00 split, top quarter, traded WITH as a dollar-equal pair 11:00 -> 15:55; 1 one-sided test at 0.05"))],
                           cwd=REPO, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    T = table(); F = T[T.fire].copy(); x = pair_usd(F.side.to_numpy(), F.n_in.to_numpy(), F.n_out.to_numpy(), F.e_in.to_numpy(), F.e_out.to_numpy()); h = QV.hac_mean_test(x); day = pd.DatetimeIndex(F.day)
    rng = np.random.default_rng(7); gross = x + COST; draws = np.array([(rng.choice([-1.0, 1.0], len(x)) * np.abs(gross) * np.sign(gross)).mean() - COST for _ in range(2000)])
    allx = pair_usd(T.side.to_numpy(), T.n_in.to_numpy(), T.n_out.to_numpy(), T.e_in.to_numpy(), T.e_out.to_numpy()); allx = allx[np.isfinite(allx) & (T.side.to_numpy() != 0)]
    st, iv = CP.vix_flags(day, 'VIX'); rv = CP.rv_flag(T.n_vol_am.where(T.tradeable)); rv = pd.Series(rv, index=T.index)[F.index].to_numpy()
    ctx = {k: {nm: dict(n=int((np.asarray(f) == v).sum()), mean=float(x[np.asarray(f) == v].mean()) if (np.asarray(f) == v).any() else None) for nm, v in (('high', 1.0), ('low', 0.0))}
           for k, f in (('stress_vix9d_over_vix', st), ('vix_level', iv), ('rel_volume_morning_nq', rv))}
    res = dict(look=int(open(mk).read()), n=int(len(x)), mean=h['mean'], t=h['t'], p_one=h['p_one'], median=float(np.median(x)), win=float((x > 0).mean()),
               halves=[float(x[day < HALF].mean()), float(x[day >= HALF].mean())], n_halves=[int((day < HALF).sum()), int((day >= HALF).sum())],
               against_mean=float((-gross - COST).mean()), placebo_share_at_or_above=float((draws >= x.mean()).mean()),
               exit_1300=float(pair_usd(F.side.to_numpy(), F.n_in.to_numpy(), F.n_13.to_numpy(), F.e_in.to_numpy(), F.e_13.to_numpy()).mean()),
               exit_1430=float(pair_usd(F.side.to_numpy(), F.n_in.to_numpy(), F.n_1430.to_numpy(), F.e_in.to_numpy(), F.e_1430.to_numpy()).mean()),
               all_sessions=dict(n=int(len(allx)), mean=float(allx.mean())), corr_with_trend_seat=trend_seat_corr(day, x), context=ctx,
               by_year={int(y): [int(m.sum()), round(float(x[m].mean()), 2)] for y in sorted(set(day.year)) for m in [day.year == y]})
    res['verdict'] = 'PASS' if (res['p_one'] <= ALPHA and min(res['halves']) > 0) else 'NOT SHOWN'
    F.assign(usd=x).to_parquet(os.path.join(OUT, 'trades.parquet')); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def selftest():
    ok = 0
    ok += abs(pair_usd(1, 100, 101, 100, 100) - (0.01 * LEG - COST)) < 1e-9           # NQ +1 %, ES flat, long the split
    ok += abs(pair_usd(-1, 100, 101, 100, 100) - (-0.01 * LEG - COST)) < 1e-9
    ok += abs(pair_usd(1, 100, 101, 50, 50.5)) - COST < 1e-9                           # both +1 %: only the cost
    a = np.r_[np.arange(1, 201, dtype=float), 1000.0, 0.5]; f, t = causal_fire(a, look=250, minp=120)
    ok += (not f[:120].any()) and bool(f[200]) and (not f[201])                        # warm-up, the big one fires, the tiny one does not
    ok += abs(t[150] - np.percentile(a[:150], 75)) < 1e-9                              # threshold uses only the past
    a2 = a.copy(); a2[100] = np.nan; f2, _ = causal_fire(a2, look=250, minp=120); ok += bool(f2[200]) and not f2[100]   # NaN skipped
    T = table(); ok += bool(T.day.max() <= pd.Timestamp('2025-05-16')) and bool((T.fire <= T.tradeable).all())
    print(f'selftest {ok}/7'); assert ok == 7


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
