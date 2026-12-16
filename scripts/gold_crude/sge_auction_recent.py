"""Row 564 (prereg docs/SGE_AUCTION_GOLD_RECENT_PREREG_20261214.md): row 527's Shanghai auction rule re-read on 2025-05-17..2026-12-08, priced at real GC quotes (MGC $10/pt, fee 1.60).
Rule from sge_auction_gold's own functions (hr-022); quotes from the .scid ticks (h = ask, l = bid; cv-142 addendum). Stages: selftest | run (one EXPLORE look).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/sge_auction_recent.py <selftest|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('gold_crude', 'quant', 'edge_plan'):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', p))
import sge_auction_gold as S  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'sge_auction_gold_recent_20261214'
PREREG, SCRIPT = 'docs/SGE_AUCTION_GOLD_RECENT_PREREG_20261214.md', 'scripts/gold_crude/sge_auction_recent.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'sge_auction_recent')
HIST0, FIRE0, FIRE1, HALF = pd.Timestamp('2024-01-02'), pd.Timestamp('2025-05-17'), pd.Timestamp('2026-12-08'), pd.Timestamp('2026-01-01')
MULT, FEE, MAXLAG = 10.0, 1.60, 60.0
DT = np.dtype([('t', '<i8'), ('o', '<f4'), ('h', '<f4'), ('l', '<f4'), ('c', '<f4'), ('nt', '<u4'), ('tv', '<u4'), ('bv', '<u4'), ('av', '<u4')])
SCID = '/mnt/c/SierraChart-DTC/Data'; EPOCH = pd.Timestamp('1899-12-30', tz='UTC')
_cache = {}


def quote(con, ts):
    """(bid, ask, lag s) of the first valid tick at/after ts in con's .scid, or None if none within MAXLAG (memmap, hr-028)."""
    if con not in _cache:
        p = f'{SCID}/{con}.scid'
        if not os.path.exists(p): return None
        n = (os.path.getsize(p) - 56) // 40; m = np.memmap(p, dtype=DT, mode='r', offset=56, shape=(n,)); _cache.clear(); _cache[con] = (m, np.asarray(m['t']))
    m, t = _cache[con]; u = int((ts - EPOCH) / pd.Timedelta(microseconds=1)); i = np.searchsorted(t, u)
    while i < len(t) and (m['h'][i] <= 0 or m['l'][i] <= 0 or m['h'][i] < m['l'][i]): i += 1
    if i >= len(t): return None
    lag = (t[i] - u) / 1e6
    return (float(m['l'][i]), float(m['h'][i]), lag) if lag <= MAXLAG else None


def quote_net(side, q0, q1):
    """Quote-filled dollars for 1 MGC: long buys ask0 sells bid1; short sells bid0 buys ask1; minus the fee."""
    (b0, a0, _), (b1, a1, _) = q0, q1
    return ((b1 - a0) if side > 0 else (b0 - a1)) * MULT - FEE


def fires(d, hh, mm, cost, mult):
    T = S.trades(S.events(d, hh, mm, days=pd.bdate_range(HIST0, FIRE1)), cost, mult)
    F = T[T.fire & T.tradeable & (T.day >= FIRE0) & (T.day <= FIRE1)].copy()
    F['con'] = d.contract.reindex(F.t).to_numpy(); return T, F


def price(F):
    q0 = [quote(c, t) for c, t in zip(F.con, F.t)]; q1 = [quote(c, t + pd.Timedelta(minutes=S.HOLD_MIN + 1)) for c, t in zip(F.con, F.t)]
    F = F.copy(); ok = np.array([a is not None and b is not None for a, b in zip(q0, q1)])
    F['qnet'] = [quote_net(s, a, b) if k else np.nan for s, a, b, k in zip(F.side, q0, q1, ok)]
    F['spr0'] = [a[1] - a[0] if a else np.nan for a in q0]; F['lag0'] = [a[2] if a else np.nan for a in q0]
    return F


def context(F, T, d):
    import context_pass as CP
    days = CP.ny_date_plus1(F.t); st, iv = CP.vix_flags(days, 'VIX')
    rv = CP.sge_rv(d.volume.astype(float), pd.DatetimeIndex(T.t), pd.DatetimeIndex(F.t)); x = F.qnet.to_numpy(float); out = {}
    for k, f in (('stress_vix9d_over_vix', st), ('vix_level', iv), ('rel_volume_15min_before', rv)):
        f = np.asarray(f, float); out[k] = {nm: dict(n=int(((f == v) & ~np.isnan(x)).sum()), net=float(np.nanmean(x[f == v])) if ((f == v) & ~np.isnan(x)).any() else None) for nm, v in (('high', 1.0), ('low', 0.0))}
    return out


def load():
    S.LAST, S.LOAD_FROM = FIRE1, HIST0 - pd.Timedelta(days=31)
    cols = ['open', 'high', 'low', 'close', 'volume', 'trade_date', 'contract']
    d = pd.read_parquet(f'{S.stage_ab.SC}/stitched_1m_GC.parquet', columns=cols, filters=[('trade_date', '>=', S.LOAD_FROM), ('trade_date', '<=', FIRE1)])
    d.index = d.index.as_unit('ns'); assert d.index.is_monotonic_increasing; return d


def run():
    os.makedirs(OUT, exist_ok=True); rp, mk = f'{OUT}/result.json', f'{OUT}/look.txt'
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=2, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run',
                            dataWindow='GC 1-min bars + GC .scid quotes, fires 2025-05-17..2026-12-08 (already opened by row 536); threshold history from 2024-01',
                            label="Row 564: row 527's Shanghai auction rule (against the 15-min pre-move, top quarter, 30-min hold) on gold's recent regime, quote-filled; 2 tests Holm 0.10"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    cost, mult = S.spec_micro(); d = load(); rng = np.random.default_rng(7); res = dict(look=int(open(mk).read()), fee=FEE, bar_cost=cost); ps = []
    for nm, (hh, mm) in S.AUCTIONS.items():
        T, F = fires(d, hh, mm, cost, mult); F = price(F); Q = F[F.qnet.notna()]; x = Q.qnet.to_numpy(float); h = QV.hac_mean_test(x); ps.append(h['p_one'])
        gross_pts = (Q.exit - Q.entry).to_numpy() * mult   # unsigned move; placebo assigns random sides
        draws = np.array([(rng.choice([-1.0, 1.0], len(Q)) * gross_pts).mean() for _ in range(2000)])
        q = Q.groupby(pd.PeriodIndex(Q.day, freq='Q').astype(str)).qnet
        res[nm] = dict(fires=int(len(F)), quoted=int(len(Q)), mean_net=h['mean'], t=h['t'], p_one=h['p_one'], median=float(np.median(x)),
                       halves=[float(Q.qnet[Q.day < HALF].mean()), float(Q.qnet[Q.day >= HALF].mean())], n_halves=[int((Q.day < HALF).sum()), int((Q.day >= HALF).sum())],
                       bar_net=float(Q.usd_exit.mean()), bar_gross=float((Q.side * (Q.exit - Q.entry)).mean() * mult),
                       with_premove_bar=float(Q.usd_with.mean()), exit15_bar=float(Q.usd_x15.dropna().mean()), exit60_bar=float(Q.usd_x60.dropna().mean()),
                       placebo_share_at_or_above=float((draws >= (Q.side * (Q.exit - Q.entry)).mean() * mult).mean()),
                       median_spread_ticks=float(np.nanmedian(F.spr0) / 0.1), mean_lag_s=float(np.nanmean(F.lag0)), sd=float(x.std(ddof=1)),
                       mde80=float(2.49 * x.std(ddof=1) / np.sqrt(len(x))), by_quarter={k: [int(v.size), round(float(v.mean()), 2)] for k, v in q},
                       context=context(Q, T, d))
        Q[['day', 't', 'con', 'side', 'pm', 'entry', 'exit', 'usd_exit', 'qnet']].to_parquet(f'{OUT}/trades_{nm}.parquet')
    hp = QV.holm(ps); res['holm_p'] = dict(AM=float(hp[0]), PM=float(hp[1]))
    res['verdicts'] = {nm: ('LEAD' if res['holm_p'][nm] <= 0.10 and res[nm]['mean_net'] > 0 and min(res[nm]['halves']) > 0 else 'NOT SHOWN') for nm in S.AUCTIONS}
    json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def selftest():
    q0, q1 = (100.0, 100.1, 0.2), (101.0, 101.1, 0.5); ok = 0
    ok += abs(quote_net(1, q0, q1) - ((101.0 - 100.1) * 10 - FEE)) < 1e-9
    ok += abs(quote_net(-1, q0, q1) - ((100.0 - 101.1) * 10 - FEE)) < 1e-9
    ok += quote_net(1, q0, q0) < 0 and quote_net(-1, q0, q0) < 0       # a round trip at the same quotes loses the spread + fee
    d = load(); T, F = fires(d, 10, 15, *S.spec_micro())
    ok += bool((F.day >= FIRE0).all() and (F.day <= FIRE1).all()); ok += bool(F.con.notna().all())
    ok += bool(T.eligible[T.day < FIRE0].sum() >= S.MIN_PRIOR)            # threshold history warm before the first fire
    print(f'selftest {ok}/6; AM fires {len(F)} (unsigned), contracts {sorted(F.con.unique())[:3]}...'); assert ok == 6


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
