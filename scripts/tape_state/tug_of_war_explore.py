"""EXPLORE (no test): a CONTINUOUS tug-of-war score on every 500-volume bar (user 2026-12-16 'Yea run it', after: 'I just want to see if there is a way to analyze this more
dynamically'), plus Gemini's claim that the pattern is 'all a function of temporary volatility' checked directly. Rules frozen here BEFORE the first run (12:1x ET).
Days: NQ replayed book days 2026-07-10..2026-08-28 (the same explore days as looks 1631-1636).
Per bar t, over the last N=30 bars of the same session (bars <= t only):
  P = pull arrows up - pull arrows down                       (asks pulled vs bids pulled)
  A = sellers-absorbed bars - buyers-absorbed bars             (TapeLens ABSORBED: the other side's aggression soaked up)
  H = hidden-buyer refills (cyan dash) - hidden-seller refills (orange-red dash)
  F = sum of Book Fuel flow (bids added / asks pulled minus the reverse)
  SCORE = mean of the four as percentiles over the sample, centred (equal weights, nothing fitted); + = buyers winning.
  M (control) = price move over the same 30 bars (plain momentum).
Outcome: from the next bar's open, the move over the next 20 and 30 bars (same session), ADR20 units; sampled every 10th bar.
Reads: (1) top vs bottom fifth of each piece: move in the score's direction, by session part, day-blocked t; (2) the score inside momentum up / down (does it add to price);
(3) VOLATILITY: size of the next 30-bar move (|move| / the same half-hour's median across days) by fifth of |SCORE| and after flurries (look 1631) vs all bars.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/tug_of_war_explore.py"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pull_flurry_explore as P  # noqa: E402
TL, L = P.TL, P.L
N, STEP, H1, H2 = 30, 10, 20, 30
FAMILY = 'tug_of_war_explore_20261216'


def table(bars, adr_of):
    rows = []; day = None
    for k, b in enumerate(bars):
        if b['td'] != day:
            day = b['td']; s0 = k
        if k - s0 < N or (k - s0) % STEP:
            continue
        end = k + H2
        if end >= len(bars) or bars[end]['td'] != day:
            continue
        w = bars[k - N + 1:k + 1]; adr = adr_of.get(pd.Timestamp(day), np.nan)
        if not np.isfinite(adr):
            continue
        st = [x.get('st', 0) for x in w]
        et = pd.Timestamp(b['t0'] * 1000, tz='UTC').tz_convert('America/New_York'); m = et.hour * 60 + et.minute
        o = bars[k + 1]['o']
        rows.append(dict(td=day, i=k, slot=m // 30, rth=570 <= m < 960, adr=adr,
                         P=st.count(2) - st.count(-2), A=st.count(-3) - st.count(3), H=sum(1 for x in w if x.get('markB')) - sum(1 for x in w if x.get('markA')),
                         F=float(sum(x.get('flow', 0) or 0 for x in w)), M=(b['c'] - w[0]['o']) / adr,
                         f20=(bars[k + H1]['c'] - o) / adr, f30=(bars[end]['c'] - o) / adr))
    X = pd.DataFrame(rows)
    for c in 'PAHF':
        X['r' + c] = X[c].rank(pct=True) - 0.5
    X['SCORE'] = X[['rP', 'rA', 'rH', 'rF']].mean(axis=1)
    X['v30'] = X.f30.abs() / X.groupby(['rth', 'slot']).f30.transform(lambda s: s.abs().median())
    return X


def dayt(x, td):
    s = pd.Series(np.asarray(x, float), index=np.asarray(td)).groupby(level=0).mean()
    return len(s), float(s.mean()), float(s.mean() / s.std(ddof=1) * np.sqrt(len(s))) if len(s) > 2 and s.std() > 0 else np.nan


def directional(X):
    print('\n(1) TOP vs BOTTOM FIFTH of each piece: move in the piece\'s direction (ADR20), events in the two fifths, days, day-blocked t')
    out = []
    for part, Z in (('RTH', X[X.rth]), ('Globex', X[~X.rth])):
        for c in ('P', 'A', 'H', 'F', 'SCORE', 'M'):
            col = Z['r' + c] if c in 'PAHF' else Z[c]; lo, hi = col.quantile(0.2), col.quantile(0.8)
            pick = Z[(col <= lo) | (col >= hi)]; sg = np.where(col[pick.index] >= hi, 1, -1)
            for h in ('f20', 'f30'):
                n, mu, t = dayt(sg * pick[h], pick.td); out.append(dict(part=part, piece=c, horizon=h, events=len(pick), days=n, mean=mu, pts_today=mu * 864.8, t=t,
                                                                         same_way=float((sg * pick[h] > 0).mean())))
    R = pd.DataFrame(out); print(R.round(4).to_string(index=False)); return R


def adds_to_price(X):
    print('\n(2) Does the SCORE add to plain price momentum? move (f30) in the SCORE direction, inside momentum up / down, RTH')
    Z = X[X.rth]; lo, hi = Z.SCORE.quantile(0.2), Z.SCORE.quantile(0.8)
    for nm, G in (('momentum UP', Z[Z.M > 0]), ('momentum DOWN', Z[Z.M <= 0])):
        for lab, S, sg in (('buyers winning (top fifth)', G[G.SCORE >= hi], 1), ('sellers winning (bottom fifth)', G[G.SCORE <= lo], -1)):
            n, mu, t = dayt(sg * S.f30, S.td); print(f'  {nm:14s} {lab:31s} events {len(S):5d} days {n:3d}  move its way {mu:+.4f} ADR20 ({mu * 864.8:+.1f} pts today)  t {t:+.2f}')


def volatility(X, bars):
    print('\n(3) VOLATILITY: next-30-bar move SIZE relative to the same half-hour norm (1.00 = normal)')
    for part, Z in (('RTH', X[X.rth]), ('Globex', X[~X.rth])):
        q = pd.qcut(Z.SCORE.abs(), 5, labels=['calmest', '2', '3', '4', 'most one-sided'])
        print(f'  {part}:', Z.groupby(q, observed=True).v30.agg(['size', 'mean', 'median']).round(3).to_string().replace('\n', '\n    '))
    E = pd.read_parquet(os.path.join(P.OUT, 'events.parquet')); norm = X.groupby(['rth', 'slot']).f30.apply(lambda s: s.abs().median()).to_dict(); v = []
    for r in E.itertuples():
        k = r.j + 1; end = k + H2
        if end >= len(bars) or bars[end]['td'] != r.td:
            continue
        et = pd.Timestamp(bars[k]['t0'] * 1000, tz='UTC').tz_convert('America/New_York'); m = et.hour * 60 + et.minute; key = (570 <= m < 960, m // 30)
        if key in norm and norm[key] > 0:
            v.append(dict(quiet=r.quiet, v=abs((bars[end]['c'] - bars[k]['o']) / r.adr_pts / 4) / norm[key], same=np.sign(bars[end]['c'] - bars[k]['o']) == r.sgn))
    V = pd.DataFrame(v); print('  after flurries (look 1631 entries): size vs norm, and share that went the arrows\' way')
    print('   ', V.groupby('quiet').agg(n=('v', 'size'), size_mean=('v', 'mean'), size_median=('v', 'median'), went_its_way=('same', 'mean')).round(3).to_string().replace('\n', '\n    '))


def main():
    days = sorted(f[5:15] for f in os.listdir(TL.OUT) if f.startswith('bars_') and f.endswith('.json') and P.LO <= f[5:15] <= P.HI)
    lk = L.log_look(dict(family=FAMILY, dataWindow=f'{days[0]}..{days[-1]} NQ replayed book days ({len(days)}), same as looks 1631-1636', kind='EXPLORE', tests=0,
                         label='EXPLORE: continuous tug-of-war score (pulls, absorbed, hidden refills, book flow) vs momentum; and the volatility-only claim', script='scripts/tape_state/tug_of_war_explore.py',
                         prereg='docs/PULL_FLURRY_EXPLORE_20261216.md', claimSlug=FAMILY, ref='user yea run it 12:1x tug of war', notes={}))
    assert lk is not None; print('look', lk, flush=True)
    warm = [str(d.date()) for d in pd.bdate_range(end=pd.Timestamp(days[0]) - pd.Timedelta(days=1), periods=12)]
    S = TL.load(days, warm)['v500']; TL.classify(S, 'v500'); bars = [b for b in S if not b.get('warm')]
    B, T = P.minute_bars(str((pd.Timestamp(days[0]) - pd.Timedelta(days=40)).date()), str((pd.Timestamp(days[-1]) + pd.Timedelta(days=1)).date()))
    X = table(bars, T.adr.to_dict()); X.to_parquet(os.path.join(P.OUT, 'tug_table.parquet')); print('sampled bars', len(X), 'days', X.td.nunique(), 'RTH', int(X.rth.sum()))
    print('piece correlations with momentum M:', {c: round(float(X[c].corr(X.M, method='spearman')), 3) for c in ('P', 'A', 'H', 'F', 'SCORE')})
    with pd.option_context('display.width', 220):
        R = directional(X); adds_to_price(X); volatility(X, bars)
    R.to_csv(os.path.join(P.OUT, 'tug_directional.csv'), index=False)


if __name__ == '__main__':
    main()
