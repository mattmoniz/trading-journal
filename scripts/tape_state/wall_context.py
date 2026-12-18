"""Row 620 follow-on (the user, 2026-12-16): crude / gold walls in CONTEXT, described (4-6 recorded days; no verdict).
For every NEAR approach (price within 8 ticks) of a lasting wall (alive >= 15 min; rules from wall_age_map.py v3):
  SIZE    wall contracts at the approach, x the median of the other same-side levels within 20 ticks, percentile among ALL resting levels that day, rank among that day's walls
  ROAD    the other side's resting size within 10 / 30 ticks of its best (the offers above price for a bid wall), at -60 s, the approach, +60 / +180 / +300 s, and at the push
  WALL    its own size at the approach vs just before it ended; seconds price sat ON it before a break (eaten) vs ended while price was away (pulled)
  CLASS   push (price pushed 8 ticks off its closest point, A3 entry) / break (traded through within 30 min) / pulled (wall vanished within 5 min, price within 8 ticks) / stall
  AFTER   for pushes: the mid 15 / 60 min after the entry, signed away from the wall (ticks)
Inputs: scratch/tape_state/wall_age/v3/ROOT/*.npz (lifetimes + 1 s best bid / ask) and scratch/tape_state/wall_chart/ROOT/*.npz (10 s max size per price).
Run: scratch/.venv/bin/python -I -W ignore scripts/tape_state/wall_context.py [ROOT ...]"""
import glob
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import wall_age_map as M  # noqa: E402
from wall_chart_grid import OUT as GOUT  # noqa: E402

MINLIFE_US = 900_000_000; OUTD = os.path.join(M.ROOT, 'scratch', 'tape_state', 'wall_context')


class Grid:
    def __init__(self, path):
        z = np.load(path); r = z['rows'].astype(np.int64); o = np.lexsort((r[:, 2], r[:, 1], r[:, 0])); self.r = r[o]; self.slot_t = z['slot_t']; self.base = int(z['base'])
        self.start = np.searchsorted(self.r[:, 0], np.arange(len(self.slot_t) + 1)); self.allq = self.r[:, 3]

    def slot_of(self, t_us):
        return int(np.clip(np.searchsorted(self.slot_t, t_us, side='right') - 1, 0, len(self.slot_t) - 1))

    def at(self, s):
        x = self.r[self.start[s]:self.start[s + 1]]; return x[x[:, 1] == 0], x[x[:, 1] == 1]

    def road(self, s, sd, n):
        """Resting size on the OTHER side within n ticks of its best (sd = the wall's side: 0 bid wall -> offers above)."""
        b, a = self.at(s)
        if sd == 0:
            if len(a) == 0: return np.nan
            ba = a[:, 2].min(); return float(a[a[:, 2] < ba + n, 3].sum())
        if len(b) == 0: return np.nan
        bb = b[:, 2].max(); return float(b[b[:, 2] > bb - n, 3].sum())

    def level(self, s, sd, L):
        x = self.at(s)[sd]; m = x[x[:, 2] == L]; return float(m[0, 3]) if len(m) else 0.0

    def neigh_median(self, s, sd, L):
        x = self.at(s)[sd]; m = x[(np.abs(x[:, 2] - L) <= 20) & (x[:, 2] != L)]; return float(np.median(m[:, 3])) if len(m) else np.nan


def day_cases(root, date):
    p3 = os.path.join(M.OUT, root, f'{date}.npz'); pg = os.path.join(GOUT, root, f'{date}.npz')
    if not (os.path.exists(p3) and os.path.exists(pg)): return None
    z = np.load(p3); G = Grid(pg); assert int(z['base']) == G.base, 'base mismatch'
    Wl = z['walls'].astype(np.int64); wt = z['wt']; s_t = z['s_t']; bb = z['s_bb'].astype(np.int64); ba = z['s_ba'].astype(np.int64); mid = (bb + ba) / 2.0; tick = float(z['tick'])
    keep = np.where((wt[:, 1] - wt[:, 0]) >= MINLIFE_US)[0]
    if len(keep) == 0: return None
    wl = np.c_[Wl[keep, 1], Wl[keep, 2], wt[keep, 0], wt[keep, 1], keep, np.zeros(len(keep), np.int64)].astype(np.int64)
    out = np.zeros((M.MAXE, 8), np.int64); k = M.wall_events(s_t, bb, ba, wl, M.NEAR, out); E = out[:k]
    pct = lambda q: float((G.allq < q).mean())
    rows = []
    for e in np.where(E[:, 1] == 1)[0]:
        w = E[e, 0]; wi = wl[w, 4]; sd, L, ts, te = wl[w, 0], wl[w, 1], wl[w, 2], wl[w, 3]; t0 = E[e, 6]; i0 = E[e, 5]; sgn = 1 if sd == 0 else -1
        ent = np.where((E[:, 0] == w) & (E[:, 1] == 2) & (E[:, 2] == E[e, 2]))[0]
        code = Wl[wi, 4]
        if len(ent): cls = 'push'
        elif code == 2 and te - t0 <= 1_800_000_000: cls = 'break'
        elif code == 1 and te - t0 <= 300_000_000: cls = 'pulled'
        else: cls = 'stall'
        s0 = G.slot_of(t0); qw = G.level(s0, sd, L); nm = G.neigh_median(s0, sd, L)
        r10 = {dt: G.road(G.slot_of(t0 + dt * 1_000_000), sd, 10) for dt in (-60, 0, 60, 180, 300)}; r30 = G.road(s0, sd, 30)
        on = int(((bb[i0:] if sd == 0 else ba[i0:])[s_t[i0:] <= te] == L).sum())
        q_end = G.level(G.slot_of(te - 10_000_000), sd, L)
        rec = dict(root=root, date=date, t=t0, rule=M.RULES[Wl[wi, 0]], side='bid' if sd == 0 else 'offer', price=round((L + G.base) * tick, 4), num=int(E[e, 2]), away=int(E[e, 3]),
                   life_min=round((te - ts) / 6e7, 1), age_min=round((t0 - ts) / 6e7, 1), cls=cls, code=int(code), wall_q=qw, wall_qmax=int(Wl[wi, 3]), x_neigh=round(qw / nm, 1) if nm and nm > 0 else np.nan,
                   day_pct=round(pct(qw), 4), road10=r10[0], road30=r30, road_m60=r10[-60], road_p60=r10[60], road_p180=r10[180], road_p300=r10[300], sec_on_wall=on, wall_q_end=q_end)
        if len(ent):
            ie = E[ent[0], 5]; te_ = E[ent[0], 6]; rec['road_at_push'] = G.road(G.slot_of(te_), sd, 10); rec['push_after_s'] = round((te_ - t0) / 1e6)
            for h, lab in ((900, 'after15'), (3600, 'after60')):
                j = np.searchsorted(s_t, te_ + h * 1_000_000)
                rec[lab] = round(sgn * (mid[min(j, len(mid) - 1)] - mid[ie]), 1) if j < len(mid) else np.nan
        rows.append(rec)
    T = pd.DataFrame(rows)
    if len(T):
        T['day_wall_rank_pct'] = T.groupby('rule').wall_qmax.rank(pct=True).round(2)
        T['road10_vs_day'] = (T.road10 / T.road10.median()).round(2)
    return T


def main(roots):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='wall_context_clgc_20261216', dataWindow='CLG27 / GCG27 all recorded depth days (2026-12-11..12-16)', kind='EXPLORE', tests=0,
                        script='scripts/tape_state/wall_context.py', prereg='docs/WALL_AGE_PIVOT_EXPLORE_20261216.md', claimSlug='wall_context_clgc_20261216',
                        label='Row 620 follow-on: crude / gold wall size, the other side pulling, push / break / pulled, described'))], cwd=M.ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]; print('look', json.loads(r.stdout.strip().splitlines()[-1])['id'])
    os.makedirs(OUTD, exist_ok=True); parts = []
    for root in roots:
        for p in sorted(glob.glob(os.path.join(M.OUT, root, '*.npz'))):
            T = day_cases(root, os.path.basename(p)[:10])
            if T is not None and len(T): parts.append(T)
    T = pd.concat(parts, ignore_index=True); T.to_csv(os.path.join(OUTD, 'cases.csv'), index=False)
    T['ts'] = (M.EPOCH + pd.to_timedelta(T.t, unit='us')).dt.tz_convert('America/New_York').dt.strftime('%m-%d %H:%M')
    for k in ('road_p60', 'road_p180', 'road_p300', 'road_m60', 'road_at_push'):
        if k in T: T[k + '_r'] = T[k] / T.road10
    agg = dict(n=('cls', 'size'), wall_q=('wall_q', 'median'), x_neigh=('x_neigh', 'median'), day_pct=('day_pct', 'median'), road_vs_day=('road10_vs_day', 'median'),
               road_before=('road_m60_r', 'median'), road_60=('road_p60_r', 'median'), road_180=('road_p180_r', 'median'), road_300=('road_p300_r', 'median'), sec_on=('sec_on_wall', 'median'))
    for root in roots:
        X = T[T.root == root]
        if not len(X): continue
        print(f'\n== {root}: {len(X)} approaches of {X.groupby(["date", "price", "side"]).ngroups} lasting walls, {X.date.nunique()} files')
        print(X.groupby('cls').agg(**agg).round(2).to_string())
        print('by rule x class (n):'); print(pd.crosstab(X.rule, X.cls).to_string())
        P = X[X.cls == 'push']
        if len(P): print('pushes: road at push / road at approach median', round(float(P.road_at_push_r.median()), 2), '| after 15 min median ticks', P.after15.median(), 'share > 0', round(float((P.after15 > 0).mean()), 2),
                         '| after 60 min median', P.after60.median(), 'share > 0', round(float((P.after60 > 0).mean()), 2), '| n', len(P))
        B = X[X.cls == 'break']
        if len(B): print('breaks: wall size just before the break / at the approach median', round(float((B.wall_q_end / B.wall_q.replace(0, np.nan)).median()), 2), '| seconds on the wall median', B.sec_on_wall.median())
        big = X.sort_values('wall_q', ascending=False).drop_duplicates(['date', 'price', 'side']).head(15)
        print('largest walls approached:'); print(big[['ts', 'rule', 'side', 'price', 'wall_q', 'x_neigh', 'day_pct', 'num', 'cls', 'road10_vs_day', 'road_p180_r', 'after15', 'after60']].to_string(index=False))


if __name__ == '__main__':
    main(sys.argv[1:] or ['CL', 'GC'])
