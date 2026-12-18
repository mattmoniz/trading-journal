"""EXPLORE (no test): the user's 'who is getting rewarded' read on the pull-flurry charts (2026-12-16: "we need ... a way to spot when buyers or sellers are getting
stuffed ... or something to know when who's getting rewarded as they go"; and smooth the one-off Activity spikes).
Per side, PAYOFF = the mean, over that side's last 5 pull arrows whose 10 following bars are COMPLETE, of the move in the arrow's direction over those 10 bars
(ADR20 units). Causal: an arrow counts only from its 10th following bar. Buyers stuffed = blue arrows still firing while the blue payoff is below zero.
Smoothed quiet = rolling median of the last 5 bars' Activity %ile. Window: the same explore days as pull_flurry_explore.py (2026-07-10..08-28); Sept..Dec unread.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/flurry_scoreboard_explore.py"""
import os
import sys
from collections import deque

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pull_flurry_explore as P  # noqa: E402
TL, L = P.TL, P.L
AFTER, LAST, SMOOTH = 10, 5, 5
FAMILY = 'pull_flurry_scoreboard_explore_20261216'


def score(bars, adr_of):
    """Adds pay_up / pay_dn (causal payoff of the last 5 blue / pink arrows) and act_med (smoothed Activity) to every bar, day by day."""
    pend = []; done = {1: deque(maxlen=LAST), -1: deque(maxlen=LAST)}; acts = deque(maxlen=SMOOTH); day = None
    for k, b in enumerate(bars):
        if b['td'] != day:
            day = b['td']; pend = []; done = {1: deque(maxlen=LAST), -1: deque(maxlen=LAST)}; acts.clear()
        adr = adr_of.get(pd.Timestamp(day), np.nan)
        keep = []
        for (i, s) in pend:
            if k - i >= AFTER:
                done[s].append(s * (b['c'] - bars[i]['c']) / adr)
            else:
                keep.append((i, s))
        pend = keep
        if abs(b.get('st', 0)) == 2:
            pend.append((k, 1 if b['st'] > 0 else -1))
        b['pay_up'] = float(np.mean(done[1])) if len(done[1]) >= 2 else np.nan
        b['pay_dn'] = float(np.mean(done[-1])) if len(done[-1]) >= 2 else np.nan
        if b.get('ActPct') is not None:
            acts.append(b['ActPct'])
        b['act_med'] = float(np.median(acts)) if acts else np.nan


def draw(Z, bars, n_ex=6):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    pool = Z[Z['loc'].isin(['AWAY', 'THROUGH'])]
    pick = pd.concat([pool[pool.m60 > 0].sample(min(3, (pool.m60 > 0).sum()), random_state=3), pool[pool.m60 <= 0].sample(min(3, (pool.m60 <= 0).sum()), random_state=3)])
    out = []
    for n, r in enumerate(pick.itertuples()):
        a, z = max(0, r.i - 120), min(len(bars) - 1, r.j + 160); seg = [b for b in bars[a:z] if b['td'] == r.td]; x = np.arange(len(seg))
        fig, (ax, ax1, ax2) = plt.subplots(3, 1, figsize=(11, 8), sharex=True, gridspec_kw=dict(height_ratios=[3, 1.3, 1]))
        for q, b in enumerate(seg):
            col = '#22c55e' if b['c'] >= b['o'] else '#ef4444'; ax.plot([q, q], [b['l'] / 4, b['h'] / 4], color=col, lw=0.8); ax.plot([q, q], [b['o'] / 4, b['c'] / 4], color=col, lw=2.5)
            if abs(b.get('st', 0)) == 2:
                up = b['st'] > 0; ax.scatter(q, (b['h'] / 4 + 3) if up else (b['l'] / 4 - 3), marker='^' if up else 'v', color='#3b82f6' if up else '#ec4899', s=28, zorder=3)
        ia = next((q for q, b in enumerate(seg) if b is bars[r.i]), None)
        for axx in (ax, ax1, ax2):
            if ia is not None:
                axx.axvline(ia, color='#f59e0b', ls='--', lw=1)
        ax1.plot(x, [b['pay_up'] for b in seg], color='#3b82f6', lw=1.8, label='buyers: payoff of their last 5 arrows')
        ax1.plot(x, [b['pay_dn'] for b in seg], color='#ec4899', lw=1.8, label='sellers: payoff of their last 5 arrows')
        ax1.axhline(0, color='#94a3b8', lw=0.8); ax1.set_ylabel('paid (ADR20)', fontsize=11); ax1.legend(fontsize=9, loc='upper left')
        ax2.bar(x, [b.get('ActPct') or 0 for b in seg], color='#cbd5e1', width=0.9, label='Activity %ile (raw)')
        ax2.plot(x, [b['act_med'] for b in seg], color='#334155', lw=1.8, label='smoothed (median of 5)'); ax2.axhline(P.QUIET_PCT, color='#f59e0b', lw=0.8)
        ax2.set_ylabel('Activity', fontsize=11); ax2.legend(fontsize=9, loc='upper left'); ax2.set_xlabel('500-volume bars', fontsize=11)
        ax.set_title(f"{r.side} flurry {r.t_flurry[5:16]} ET · 60 min after entry {r.m60 * r.adr_pts:+.0f} pts (same example as before)", fontsize=12); ax.set_ylabel('NQ', fontsize=11)
        p = os.path.join(P.OUT, f'scoreboard_{n + 1}.png'); fig.tight_layout(); fig.savefig(p, dpi=110); plt.close(fig); out.append(p)
    print('charts:', *out, sep='\n  ')


def main():
    days = sorted(f[5:15] for f in os.listdir(TL.OUT) if f.startswith('bars_') and f.endswith('.json') and P.LO <= f[5:15] <= P.HI)
    lk = L.log_look(dict(family=FAMILY, dataWindow=f'{days[0]}..{days[-1]} NQ replayed book days ({len(days)}), same as look 1631', kind='EXPLORE', tests=0,
                         label=('EXPLORE: the 107 look-1631 flurries split by their own side payoff (paid / stuffed) and smoothed quiet; description only' if 'count' in sys.argv else 'EXPLORE: per-side arrow payoff (who is getting paid) + smoothed Activity drawn on the look-1631 examples; pictures for the user eye only'),
                         script='scripts/tape_state/flurry_scoreboard_explore.py', prereg='docs/PULL_FLURRY_EXPLORE_20261216.md', claimSlug='pull_flurry_explore_20261216', ref='user ask 11:26' + (' count2' if 'count' in sys.argv else ''), notes={}))
    assert lk is not None; print('look', lk, flush=True)
    warm = [str(d.date()) for d in pd.bdate_range(end=pd.Timestamp(days[0]) - pd.Timedelta(days=1), periods=12)]
    S = TL.load(days, warm)['v500']; TL.classify(S, 'v500'); bars = [b for b in S if not b.get('warm')]
    B, T = P.minute_bars(str((pd.Timestamp(days[0]) - pd.Timedelta(days=40)).date()), str((pd.Timestamp(days[-1]) + pd.Timedelta(days=1)).date()))
    adr_of = T.adr.to_dict(); score(bars, adr_of)
    Z = pd.read_parquet(os.path.join(P.OUT, 'events.parquet'))
    # the 6 examples were drawn from the same bars list (index i is stable when the same days and warm-up are loaded); check before drawing
    for r in Z.itertuples():
        assert bars[r.i]['td'] == r.td and abs(bars[r.i]['st']) == 2, 'bar index drifted'
    if 'count' in sys.argv:
        return count(Z, bars)
    draw(Z, bars)


def count(Z, bars):
    """Each flurry by its own side's payoff at the flurry bar (causal): PAID (> 0) / STUFFED (<= 0) / too few arrows yet; and the other side's. Description only."""
    own = []; opp = []; smq = []
    for r in Z.itertuples():
        b = bars[r.i]; own.append(b['pay_up'] if r.sgn > 0 else b['pay_dn']); opp.append(b['pay_dn'] if r.sgn > 0 else b['pay_up'])
        seg = [x['act_med'] for x in bars[r.i + 1:r.i + 40] if x['td'] == r.td and x['t0'] - bars[r.i]['t0'] <= P.QUIET_MIN * P.US_MIN]
        smq.append(bool(seg) and min(seg) <= P.QUIET_PCT)
    wall = []
    for r in Z.itertuples():
        t = bars[r.i]['t0']; win = [x for x in bars[max(0, r.i - 80):r.i + 1] if x['td'] == r.td and t - x['t0'] <= P.FLURRY_MIN * P.US_MIN]
        key = 'markA' if r.sgn > 0 else 'markB'      # blue flurry: buyers lifting a hidden seller at the ask; pink: sellers hitting a hidden buyer at the bid
        wall.append('hidden size against them' if any(x.get(key) for x in win) else ('their side ABSORBED' if any(x.get('st') == 3 * r.sgn for x in win) else 'no wall'))
    Z = Z.assign(own=own, opp=opp, smq=smq, wall=wall)
    Z['own_state'] = np.where(Z.own.isna(), 'too few arrows', np.where(Z.own > 0, 'own side PAID', 'own side STUFFED'))
    Z['opp_state'] = np.where(Z.opp.isna(), 'too few', np.where(Z.opp > 0, 'other side paid', 'other side stuffed'))
    agg = dict(n=('m60', 'size'), days=('td', 'nunique'), m60=('m60', 'mean'), pts60=('pts', 'mean'), went_its_way=('m60', lambda x: (x > 0).mean()), first_win=('first', lambda x: (x == 1).mean()))
    Z['pts'] = Z.m60 * Z.adr_pts
    with pd.option_context('display.width', 200):
        for keys in (['wall'], ['side', 'wall'], ['own_state'], ['own_state', 'opp_state'], ['side', 'own_state'], ['smq'], ['quiet', 'smq']):
            print(Z.groupby(keys).agg(**agg).round(3).to_string(), '\n')


if __name__ == '__main__':
    main()
