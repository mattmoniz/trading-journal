"""Gold's drift by time-of-day block (register row 499, prereg docs/GOLD_SESSION_BLOCKS_PREREG_20261213.md). DISCOVERY years only (2011-03-01..2018-12-31).
Blocks (New York time unless said): A 18:02 -> 03:00 (Asia), B 03:00 -> 08:20 (Europe), C 08:20 -> 13:30 (pit), D 13:30 -> 16:55 (after the pit),
E 10:30 London -> 15:00 London (between the two London auctions). Counted: the mean signed move of each block (5 two-sided tests, Holm 0.10).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_session_blocks.py <selftest|counts|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import stage_ab, gold_clock_times as G  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'gold_session_blocks_20261213'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'session_blocks')
NY, LN = 'America/New_York', 'Europe/London'
# clock = (time zone, day offset from the trade date, hour, minute)
CL = {'open': (NY, -1, 18, 2), 'ldn_open': (NY, 0, 3, 0), 'pit_open': (NY, 0, 8, 20), 'pit_close': (NY, 0, 13, 30), 'late': (NY, 0, 16, 55), 'am_fix': (LN, 0, 10, 30), 'pm_fix': (LN, 0, 15, 0)}
BLOCKS = {'A_asia_1802_0300': ('open', 'ldn_open'), 'B_europe_0300_0820': ('ldn_open', 'pit_open'), 'C_pit_0820_1330': ('pit_open', 'pit_close'), 'D_after_1330_1655': ('pit_close', 'late'), 'E_london_fix_to_fix': ('am_fix', 'pm_fix')}
HALVES = G.HALVES


def table(d, A):
    days = A.index[(A.index >= G.D_REP) & A.notna()]; T = pd.DataFrame(index=days)
    for nm, (tz, off, hh, mm) in CL.items():
        when = ((pd.DatetimeIndex(days) + pd.Timedelta(days=off)).tz_localize(tz) + pd.Timedelta(hours=hh, minutes=mm)).tz_convert('UTC'); T[nm] = G.price_at(d, when)
    T['adr'] = A.reindex(days).to_numpy(); T['dow'] = pd.DatetimeIndex(days).dayofweek
    return T


def block(T, a, b, sp):
    Z = T.dropna(subset=[a, b, 'adr']); x = (Z[b] - Z[a]); g = (x / Z.adr).to_numpy(); h = QV.hac_mean_test(g, 0)
    p2 = 2 * min(h['p_one'], 1 - h['p_one'])
    return dict(n=int(len(Z)), mean_adr=float(g.mean()), t=h['t'], p_two=float(p2), pts=float(x.mean()), up_share=float((x > 0).mean()), usd_long_before=float(x.mean() * sp['usd']),
                usd_best_side_after=float(abs(x.mean()) * sp['usd'] - sp['cost']), ci90=QV.block_ci(g, 0.90, mean_block=1), by_dow={str(k): round(float(v), 4) for k, v in (x / Z.adr).groupby(Z.dow).mean().items()},
                by_year={str(y): round(float(v), 4) for y, v in (x / Z.adr).groupby(Z.index.year).mean().items()})


def measure(T, sp):
    res = {}
    for lab, a, b in HALVES:
        Z = T[(T.index >= pd.Timestamp(a)) & (T.index <= pd.Timestamp(b))]; res[lab] = {k: block(Z, x, y, sp) for k, (x, y) in BLOCKS.items()}
    full = res[HALVES[0][0]]; hp = QV.holm([full[k]['p_two'] for k in BLOCKS])
    for k, p in zip(BLOCKS, hp): full[k]['holm_p'] = float(p)
    return res


def counts():
    os.makedirs(OUT, exist_ok=True); d = G.load(); A = G.adr20(d); T = table(d, A); sp = stage_ab.spec('GC'); res = dict(cost_usd=sp['cost'], adr_median_pts=float(T.adr.median()), cost_adr=float(sp['cost'] / sp['usd'] / T.adr.median()))
    for k, (a, b) in BLOCKS.items():
        Z = T.dropna(subset=[a, b]); g = (Z[b] - Z[a]) / Z.adr; res[k] = dict(days=int(len(Z)), abs_median_adr=round(float(g.abs().median()), 4), sd=round(float(g.std()), 4), finds_80pct_two_sided=round(float(2.8 * g.std() / np.sqrt(len(Z))), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2011-03-01..2018-12-31 GC 1-minute bars (gold DISCOVERY years); nothing later', kind='EXPLORE', tests=5,
                            script='scripts/gold_crude/gold_session_blocks.py', prereg='docs/GOLD_SESSION_BLOCKS_PREREG_20261213.md', claimSlug=CLAIM, ref='gold session blocks 20261213',
                            label='Row 499: gold signed drift by time-of-day block (Asia, Europe, pit, after the pit, between the London auctions), 5 counted two-sided tests, discovery years only'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = G.load(); T = table(d, G.adr20(d)); res = dict(look=int(open(mk).read().strip()), **measure(T, stage_ab.spec('GC'))); T.to_parquet(os.path.join(OUT, 'days.parquet'))
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for lab in res:
        if lab == 'look': continue
        for k, v in res[lab].items(): print(f"{lab} {k:22s} n={v['n']} mean {v['mean_adr']:+.4f} ADR t{v['t']:+.2f} p{v['p_two']:.3f} holm {v.get('holm_p', float('nan')):.3f} | {v['pts']:+.3f} pt, long ${v['usd_long_before']:+.2f} before, best side ${v['usd_best_side_after']:+.2f} after | up {v['up_share']:.2f} | dow {v['by_dow']} | yr {v['by_year']}")


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    keep = G.D_REP; G.D_REP = pd.Timestamp('2011-02-01'); d = G.synthetic(2, 0.0); A = G.adr20(d); T = table(d, A); i = 250; dy = T.index[i]
    t_open = (dy - pd.Timedelta(days=1)).tz_localize(NY) + pd.Timedelta(hours=18, minutes=2)
    chk('block A starts at the close of the 18:01 bar of the evening before', abs(T.open.iloc[i] - d.close[t_open.tz_convert('UTC') - pd.Timedelta(minutes=1)]) < 1e-9)
    t3 = dy.tz_localize(NY) + pd.Timedelta(hours=3); chk('03:00 price = close of the 02:59 bar', abs(T.ldn_open.iloc[i] - d.close[t3.tz_convert('UTC') - pd.Timedelta(minutes=1)]) < 1e-9)
    sp = dict(usd=10.0, cost=3.6); b = block(T, 'open', 'ldn_open', sp); chk('no drift planted: |t| < 3', abs(b['t']) < 3)
    T2 = T.copy(); T2['ldn_open'] = T2.ldn_open + 2.0; b2 = block(T2, 'open', 'ldn_open', sp)
    chk('planted +2 point drift found; dollars = pts x 10; best side after cost', b2['t'] > 3 and abs(b2['usd_long_before'] - b2['pts'] * 10) < 1e-9 and abs(b2['usd_best_side_after'] - (abs(b2['pts']) * 10 - 3.6)) < 1e-9)
    chk('blocks chain: A + B + C = open -> pit close', np.allclose((T.ldn_open - T.open) + (T.pit_open - T.ldn_open) + (T.pit_close - T.pit_open), T.pit_close - T.open, equal_nan=True))
    G.D_REP = keep; print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
