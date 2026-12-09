"""Row 409: the ONE look at the held-back months for the closing-auction minute (prereg docs/BREADTH_CLOSE_AUCTION_PREREG_20261209.md, section
'The held-back look'; user go 2026-12-09 'take a look at the 19 months'). Window 2025-05-17..2026-12-08, pinned (the paper log starts 2026-12-09).
The frozen cell H2: y = NQ 15:51 open -> 15:59 close / ADR20 on x = NQ's own 15:50-minute return / ADR20 as a robust z (prior 20 full sessions,
clipped at 6), controls = the 15:45-15:49 move and the day's move to 15:45; slope with an HC1 t, one-sided. Rows come from the paper log's
builder (close_auction_forward.build: parity 49 / 49 with the row 409 runner), the statistic is the runner's own ols_t (hr-022).
  cover    held window, NO PRICE READ: which sessions have the 15:50 / 15:51 / 15:59 bars (trade dates and clock times only)
  check    explore rows only (2021-01..2025-05-16): the builder's rows equal the runner's panel and reproduce the confirmation t exactly, then
           the whole evaluate() path runs on them (cv-111: a separate passing command BEFORE the spend)
  spend    the one look (logs a SEALED look for the sealed year + an EXPLORE look for the months after, then reads; refuses a second run)
  recheck  after the spend only: second method (cv-020), raw bars, its own range / median / MAD, group means, bootstrap
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_close_auction_held.py cover|check|spend|recheck"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402
import breadth_close_auction as CA  # noqa: E402   ols_t, the saved confirmation, the constants
import close_auction_forward as FW  # noqa: E402   build(): the parity-tested row builder

HELD = ('2025-05-17', '2026-12-08'); SEALED_LAST, AFTER_FIRST = '2026-06-14', '2026-06-15'; OUTD = CA.OUTD
RES, MARK = os.path.join(OUTD, 'held_result.json'), os.path.join(OUTD, 'held_look.txt'); NPERM, SEED, NBOOT = 2000, 20261212, 5000
STITCHED = os.path.join(BF.SM, 'stitched_1m_NQ.parquet')
N_HELD = 388            # full cash sessions in the window (XNYS calendar: 392 sessions less 4 half days; = the price-free cover count)


def frame(Z):
    Z = Z.set_index('trade_date'); return pd.DataFrame({'x': Z.z.clip(-6, 6), 'y': (Z.exit - Z.entry) / Z.adr20, 'pre': Z.pre, 'day': Z.day, 'side': Z.side, 'usd': Z.usd, 'pts': Z.pts, 'adr': Z.adr20, 'status': Z.status})


def slope(D, m=None):
    D = D if m is None else D[m]; return CA.ols_t(D.x, D.y, [D.pre, D.day])


def money(D):
    T = D[D.status == 'TRADE']
    if not len(T):
        return dict(trades=0)
    rng = np.random.default_rng(SEED + 1); u = T.usd.to_numpy(); bs = np.array([u[rng.integers(0, len(u), len(u))].mean() for _ in range(NBOOT)])
    return dict(trades=len(T), per_session=round(len(T) / len(D), 3), usd_per_trade=float(u.mean()), usd_median=float(np.median(u)), winners=float((u > 0).mean()), total=float(u.sum()),
                total_without_top5=float(u.sum() - np.sort(u)[-5:].sum()), boot_ci90=[float(np.quantile(bs, .05)), float(np.quantile(bs, .95))], boot_p_le_0=float((bs <= 0).mean()),
                before_cost_pct_of_range=float(100 * (T.pts / T.adr).mean()), longs=[int((T.side > 0).sum()), float(T.usd[T.side > 0].mean())], shorts=[int((T.side < 0).sum()), float(T.usd[T.side < 0].mean())],
                by_quarter={str(k): [int(v['size']), round(float(v['mean']), 2)] for k, v in T.groupby(T.index.to_period('Q')).usd.agg(['size', 'mean']).iterrows()})


def evaluate(D, split):
    """The whole read: the frozen slope (one-sided), its two parts, the different-session placebo, and the dollars on one MNQ."""
    b, t, n = slope(D); a = D.index < pd.Timestamp(split); rng = np.random.default_rng(SEED); idx = np.arange(len(D)); pl = []
    for _ in range(NPERM):                           # the reading from a DIFFERENT session of the same 20-session block (as the confirmation)
        perm = np.concatenate([rng.permutation(idx[k:k + 20]) for k in range(0, len(idx), 20)]); Dp = D.copy(); Dp['x'] = D.x.to_numpy()[perm]; pl.append(slope(Dp)[1])
    r = dict(sessions=len(D), n=n, beta=b, t=t, p_one_sided=float(norm.sf(t)), placebo_p=float((np.array(pl) >= t).mean()), split=split, t_part1=slope(D, a)[1], t_part2=slope(D, ~a)[1],
             money=money(D), money_part1=money(D[a]), money_part2=money(D[~a]))
    net = r['money'].get('usd_per_trade', float('nan'))
    r['verdict'] = ('SHOWN' if r['p_one_sided'] <= 0.05 and net > 0 else 'STATISTIC SHOWN, DOES NOT COVER COSTS' if r['p_one_sided'] <= 0.05 else 'LEAN' if b > 0 and net > 0 else 'NOT SHOWN')
    return r


def cover():
    d = pd.read_parquet(STITCHED, columns=['trade_date'], filters=[('trade_date', '>=', pd.Timestamp(HELD[0])), ('trade_date', '<=', pd.Timestamp(HELD[1]))])      # no price column is read
    et = d.index.tz_convert('America/New_York').tz_localize(None); d = d.assign(clock=et.hour * 60 + et.minute, day=et.normalize()); d['trade_date'] = pd.to_datetime(d.trade_date); d = d[d.day == d.trade_date]
    days = d.trade_date.nunique(); has = {c: set(d[d.clock == c].trade_date) for c in (570, 945, 950, 951, 959)}; ok = set.intersection(*has.values())
    m = pd.Series(1, index=pd.to_datetime(sorted(ok))).groupby(lambda x: x.strftime('%Y-%m')).sum()
    print(json.dumps(dict(window=HELD, trade_dates=int(days), with_all_five_bars=len(ok), first=str(d.trade_date.min().date()), last=str(d.trade_date.max().date()), by_month=m.to_dict())))


def check():
    Z = FW.build(CA.CONF[0], CA.CONF[1], research=True); D = frame(Z); R = CA.scale_own(CA.panel(*CA.CONF), CA.CONF[0]); saved = json.load(open(os.path.join(OUTD, 'confirmation.json')))['results'][0]
    both = D.index.intersection(R.index); Db, Rb = D.loc[both].copy(), R.loc[both]; xr = Rb['ownz_950_NQ'].clip(-6, 6)
    late = np.arange(len(both)) >= 20        # the runner starts at 2021-01-01 with no earlier sessions, so its first 20 readings have a short reference; the builder has warm-up sessions

    def mad(a_, b_, m=None):
        d = np.abs(np.asarray(a_, float) - np.asarray(b_, float)); d = d if m is None else d[m]; return float(np.nanmax(d))

    diffs = dict(x_after_the_first_20=mad(Db.x, xr, late), y=mad(Db.y, Rb['y_950_NQ']), pre=mad(Db.pre, Rb['pre_950_NQ']), day=mad(Db.day, Rb['day_950_NQ']), adr=mad(Db.adr, Rb['adr_NQ']))
    Dk = Db.copy(); Dk['x'] = xr; b, t, n = slope(Dk)                        # the builder's y / controls with the runner's own reading on every row: must give the saved statistic
    sd = np.where(xr >= 1, 1, np.where(xr <= -1, -1, 0)); usd = (sd * Db.y * Db.adr * FW.USD_PT - FW.COST)[(sd != 0) & Db.y.notna().to_numpy()]
    out = dict(builder_sessions=len(D), runner_sessions=len(R), common=len(both), max_abs_diff=diffs, t=t, n=n, saved_t=saved['t'], saved_n=saved['n'], trades=int(len(usd)), usd=float(usd.mean()),
               saved_trades=saved['money_1MNQ']['trades'], saved_usd=saved['money_1MNQ']['usd_per_trade'])
    out['PASS'] = bool(len(both) == len(D) == len(R) and max(diffs.values()) < 1e-9 and abs(t - saved['t']) < 1e-9 and n == saved['n'] and out['trades'] == out['saved_trades'] and abs(out['usd'] - out['saved_usd']) < 1e-9)
    print(json.dumps(out, indent=1)); e = evaluate(D, CA.SPLIT['conf'])           # the whole spend path on explore rows (with the builder's warm-up sessions, as the spend has)
    print('evaluate() on explore rows with warm-up:', json.dumps({k_: e[k_] for k_ in ('sessions', 'n', 't', 'p_one_sided', 'placebo_p', 't_part1', 't_part2', 'verdict')}), '| trades', e['money']['trades'], 'usd', round(e['money']['usd_per_trade'], 2))
    sys.exit(0 if out['PASS'] else 1)


def spend():
    assert not os.path.exists(RES), 'already spent: the held-back look exists'
    done = open(MARK).read() if os.path.exists(MARK) else ''

    def log(lk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=BF.REPO, capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]; return json.loads(r.stdout.strip().splitlines()[-1])['id']

    base = dict(family=CA.FAMILY, script='scripts/edge_plan/breadth_close_auction_held.py', prereg=CA.PREREG + ' (The held-back look)', claimSlug='breadth_close_auction_20261209',
                commit=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=BF.REPO, capture_output=True, text=True).stdout.strip(), notes={'user_go': '2026-12-09 take a look at the 19 months'})
    if 'sealed look' not in done:                    # the marker is written after EACH ledger row (review J-sonnet 2026-12-09), so a failure between the two cannot lose one
        a = log(dict(base, dataWindow=f'{HELD[0]}..{SEALED_LAST} NQ 1-min', kind='SEALED', tests=1, label='Row 409: the closing-auction minute on the sealed year (one look, read with the months after)', ref='breadth_close_auction_20261209_sealed'))
        open(MARK, 'a').write(f'sealed look {a}\n')
    if 'post-sealed look' not in done:
        b = log(dict(base, dataWindow=f'{AFTER_FIRST}..{HELD[1]} NQ 1-min', kind='EXPLORE', tests=0, label='Row 409: the same look, the months after the sealed year', ref='breadth_close_auction_20261209_post_sealed'))
        open(MARK, 'a').write(f'post-sealed look {b}\n')
    D = frame(FW.build(HELD[0], HELD[1], held=True)); assert D.index.min() >= pd.Timestamp(HELD[0]) and D.index.max() <= pd.Timestamp(HELD[1])
    assert len(D) == N_HELD and D.status.isin(['TRADE', 'FLAT']).all(), f'refused before any outcome: {len(D)} sessions, statuses {D.status.value_counts().to_dict()} (expected {N_HELD} full sessions, all with a reading and bars)'
    res = dict(looks=open(MARK).read().strip().replace('\n', ', '), window=HELD, statuses=D.status.value_counts().to_dict(), **evaluate(D, AFTER_FIRST)); res['history'] = dict(t_2021_2025=4.054, usd_2021_2025=8.78, pct_of_range_2021_2025=2.67)
    txt = json.dumps(res, indent=1, default=float); print(txt)                 # serialised and printed BEFORE the result file exists: a failure here cannot block the rerun
    open(RES, 'w').write(txt); D.to_parquet(os.path.join(OUTD, 'held_rows.parquet'))


def recheck():
    assert os.path.exists(RES), 'refused: the recheck runs after the spend only'
    lo, hi, h0 = pd.Timestamp('2025-02-01'), pd.Timestamp(HELD[1]), pd.Timestamp(HELD[0])
    st = pd.read_parquet(STITCHED, columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', lo), ('trade_date', '<=', hi)])
    et = st.index.tz_convert('America/New_York').tz_localize(None); st = st.assign(et=et, clock=et.hour * 60 + et.minute); st['trade_date'] = pd.to_datetime(st.trade_date)
    st['cc'] = st.trade_date.map(FW.OL.close_clock(lo, hi)); st = st[(st.clock >= 570) & (st.clock < st.cc) & (st.et.dt.normalize() == st.trade_date)].sort_values('et'); g = st.groupby('trade_date')
    one = g.contract.nunique() == 1; adr = (g.high.max() - g.low.min())[one].rolling(20, min_periods=10).mean().shift(1)          # every one-contract cash session, half days cut at their close
    full = one & (g.cc.first() == 960) & (g.clock.min() == 570) & (g.clock.max() == 959); st = st[st.trade_date.isin(full[full].index)]
    O, C = st.pivot(index='trade_date', columns='clock', values='open'), st.pivot(index='trade_date', columns='clock', values='close'); a = adr.reindex(O.index); v = ((C[950] - O[950]) / a).to_numpy(float); z = np.full(len(v), np.nan)
    for i in range(len(v)):                              # (x - median) / (1.4826 * MAD) against the prior 20 sessions, written out by hand
        w = v[max(0, i - 20):i]; w = w[np.isfinite(w)]
        if len(w) >= 10:
            m = np.median(w); z[i] = (v[i] - m) / (1.4826 * np.median(np.abs(w - m)) + 1e-9)
    A = pd.DataFrame({'z': z, 'adr': a, 'y': C[959] - O[951], 'y52': C[959] - O[952]}, index=O.index); A = A[A.index >= h0].dropna(subset=['z', 'y'])

    def rule(th, col='y'):
        t = A[A.z.abs() >= th]; return np.sign(t.z) * t[col]

    pts = rule(1.0); usd = pts * 2.0 - 4.0; T = A[A.z.abs() >= 1.0]; rng = np.random.default_rng(17); u = usd.to_numpy(); bs = np.array([u[rng.integers(0, len(u), len(u))].mean() for _ in range(NBOOT)])
    bk = pd.cut(A.z, [-np.inf, -2, -1, 1, 2, np.inf], labels=['z<=-2', '-2..-1', 'middle', '1..2', 'z>=2'])
    path = [round(float((np.sign(T.z) * (C[m_].reindex(T.index) - O[951].reindex(T.index))).mean()), 2) for m_ in range(951, 960)]
    out = dict(sessions=len(A), trades=len(u), usd_per_trade=float(u.mean()), usd_median=float(np.median(u)), winners=float((u > 0).mean()), total=float(u.sum()), boot_ci90=[float(np.quantile(bs, .05)), float(np.quantile(bs, .95))],
               boot_p_le_0=float((bs <= 0).mean()), before_cost_pts=float(pts.mean()), before_cost_pct_of_range=float(100 * (pts / T.adr).mean()), corr_z_y=float(A.z.clip(-6, 6).corr(A.y / A.adr)),
               dose_points={str(k): [int(v_['size']), round(float(v_['mean']), 2)] for k, v_ in A.groupby(bk, observed=True).y.agg(['size', 'mean']).iterrows()}, path_points_1551_1559=path,
               entry_1552_usd=float((rule(1.0, 'y52') * 2 - 4).mean()), thresholds={str(th): [int((A.z.abs() >= th).sum()), round(float((rule(th) * 2 - 4).mean()), 2)] for th in (0.5, 1.0, 1.5, 2.0)},
               avg_day_range_pts=float(T.adr.mean()))
    json.dump(out, open(os.path.join(OUTD, 'held_recheck.json'), 'w'), indent=1, default=float); print(json.dumps(out, indent=1, default=float))


if __name__ == '__main__':
    {'cover': cover, 'check': check, 'spend': spend, 'recheck': recheck}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: print('commands: cover | check | spend | recheck'))()
