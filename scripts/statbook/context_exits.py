"""Day-context exits on our longer trades (register row 480, FROZEN prereg docs/CONTEXT_EXITS_PREREG_20261213.md, family context_exits_20261213).

M1 shorter on capped days (10:30 outlook top = quiet and the range not past its 20-day mean + 1 SD -> target = the range budget), M2 longer on the
trade's side (range crosses mean + 1 SD before 12:00 on the trade's side -> drop the target / clock exit, hold to 15:54), M3 a small walk-forward
tree choosing exit-now vs hold at 10:30 / 11:30 / 13:00. Trades: break and run (BR), strong open (SO), OOB_ORB plain 2R (OOB), grind-up (GU),
NQ 2016-10-07..2025-05-16, HOLD = each saved book's own exit re-walked on the stat book's RTH minute arrays (parity stage first).
Stages:  selftest  synthetic only.   parity  HOLD re-walks vs the saved books (no rule computed).   run  logs the look FIRST, then everything.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/statbook/context_exits.py <stage>
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(REPO, 'scripts', 'edge_plan'), os.path.join(REPO, 'scripts', 'quant')):
    sys.path.insert(0, _p)

FAMILY = 'context_exits_20261213'; PREREG = 'docs/CONTEXT_EXITS_PREREG_20261213.md'; SCRIPT = 'scripts/statbook/context_exits.py'
OUT = os.path.join(REPO, 'scratch', 'statbook', 'context_exits')
LO, HI, HALF = pd.Timestamp('2016-10-07'), pd.Timestamp('2025-05-16'), '2023-01-01'
R0, IB, NOON, LAST, NBAR = 570, 60, 150, 384, 390          # 09:30; 10:30 / 12:00 / 15:54 as bar indexes from 09:30
CPS, SEED, ALPHA, ADR_NOW = (60, 120, 210), 480, 0.05, 910.4
SETUPS = ('BR', 'SO', 'OOB', 'GU')
BR_BOOK = os.path.join(REPO, 'scratch', 'edge_plan', 'older_years_checks', 'calib_trades_NQ.parquet')
SO_BOOK = os.path.join(REPO, 'scratch', 'edge_plan', 'opening_half_hour_vault', 'calib_NQ_IN_BEFORE.parquet')
GU_BOOK = os.path.join(REPO, 'scratch', 'grind_up', 'events_10y.parquet')
SO_K, SO_H, GU_STOP_U = 0.25, 120, 4.0


# ---------------------------------------------------------------- the bar walker (each book's own conventions)
def walk(t, A, pol=None):
    """One trade on day arrays A = (O, H, L, C) (1-D, bar 0 = 09:30). t: a, e, side, stop, tgt, z, tie ('stop' | 'close'), tfill ('open' | 'level').
    pol(j, tgt, z) -> (tgt_eff, z, exit_now) is asked before every bar from a. Returns (gross points, exit bar, how)."""
    O, H, L, C = A; a, e, s, stp, tg, z = t['a'], t['e'], t['side'], t['stop'], t['tgt'], t['z']
    last, lj, j = None, None, a
    while j <= min(z, NBAR - 1):
        tg2, now = tg, False
        if pol is not None:
            tg2, z, now = pol(j, tg, z)
            if j > min(z, NBAR - 1): break
        o, h, l, c = O[j], H[j], L[j], C[j]
        if not np.isfinite(c):
            j += 1; continue
        if not np.isfinite(o): o = c
        if now:
            return s * (o - e), j, 'rule'
        hs = stp is not None and ((l <= stp) if s > 0 else (h >= stp))
        ht = tg2 is not None and ((h >= tg2) if s > 0 else (l <= tg2))
        if hs and ht and t['tie'] == 'close':
            return s * (c - e), j, 'tie'
        if hs:
            return s * ((min(stp, o) if s > 0 else max(stp, o)) - e), j, 'stop'
        if ht:
            own = tg2 == tg
            if own and t['tfill'] == 'level': px = tg2
            else: px = max(tg2, o) if s > 0 else min(tg2, o)
            return s * (px - e), j, ('target' if own else 'cap')
        last, lj = c, j; j += 1
    if last is None:
        return np.nan, None, 'none'
    return s * (last - e), lj, 'time'


# ---------------------------------------------------------------- day context (stat book functions)
class Ctx:
    def __init__(self):
        import days as DY
        self.D = DY.load('NQ'); s = self.D.s.reset_index(drop=True); self.s = s
        m = pd.read_parquet(os.path.join(REPO, 'scratch', 'statbook', 'min_NQ.parquet'), columns=['trade_date', 'et_min', 'contract', 'o'])
        m = m[(m.et_min >= R0) & (m.et_min < R0 + NBAR)].copy(); m['trade_date'] = pd.to_datetime(m.trade_date)
        key = pd.DataFrame(dict(trade_date=pd.to_datetime(s.trade_date), contract=s.contract, i=np.arange(len(s))))
        mm = m.merge(key, on=['trade_date', 'contract'])
        self.O = np.full(self.D.H.shape, np.nan); self.O[mm.i.to_numpy(), (mm.et_min - R0).to_numpy(int)] = mm.o.to_numpy(float)
        self.idx = {pd.Timestamp(d): i for i, d in enumerate(s.trade_date)}
        H = np.where(np.isfinite(self.D.H), self.D.H, -np.inf); L = np.where(np.isfinite(self.D.L), self.D.L, np.inf)
        self.hi = np.maximum.accumulate(H, axis=1); self.lo = np.minimum.accumulate(L, axis=1)
        self.thr = (s.rr_m20 + s.rr_s20).to_numpy(float); self.adr = s.adr20.to_numpy(float); self.rrm = s.rr_m20.to_numpy(float)
        self.jc = np.full(len(s), -1); self.cside = np.zeros(len(s), int)
        for i in range(len(s)):
            if not np.isfinite(self.thr[i]): continue
            w = np.where(self.hi[i] - self.lo[i] >= self.thr[i])[0]
            if not len(w): continue
            j = int(w[0]); self.jc[i] = j
            if j > 0:
                nh, nl = self.D.H[i, j] > self.hi[i, j - 1], self.D.L[i, j] < self.lo[i, j - 1]
                self.cside[i] = 1 if (nh and not nl) else (-1 if (nl and not nh) else 0)
        self.ibr = np.nanmax(self.D.H[:, :IB], axis=1) - np.nanmin(self.D.L[:, :IB], axis=1)
        self.out = {}

    def arrays(self, i):
        return self.O[i], self.D.H[i], self.D.L[i], self.D.C[i]

    def outlooks(self, days):
        """10:30 outlook per day from outlook-table rows strictly before it (outlook.match / summarise, as the live card)."""
        import outlook as OL
        T = OL.load_table(); Fa = {f: T['c_' + f].to_numpy() for f in OL.FEATS}; V = {k: T[k].to_numpy(float) for k in list(OL.OUT) + ['more_open', 'more_ib']}
        ti = {pd.Timestamp(d): k for k, d in enumerate(T.trade_date)}
        for d in sorted(set(days)):
            k = ti.get(pd.Timestamp(d))
            if k is None or k < 1: continue
            m, used, dropped = OL.match({f: Fa[f][:k] for f in OL.ORDER['ib']}, {f: int(Fa[f][k]) for f in OL.ORDER['ib']}, OL.ORDER['ib'])
            pr, bs, nn, more = OL.summarise({q: v[:k] for q, v in V.items()}, m, 'ib')
            self.out[pd.Timestamp(d)] = dict(dt=pr['dt'], dt_b=bs['dt'], hin=pr['hin'], hin_b=bs['hin'], lin=pr['lin'], lin_b=bs['lin'], q50=more['q'][1], n=int(m.sum()))


# ---------------------------------------------------------------- the four trade books
def et_min(ns):
    et = pd.to_datetime(pd.Series(np.asarray(ns, 'int64')), utc=True).dt.tz_convert('America/New_York'); return (et.dt.hour * 60 + et.dt.minute).to_numpy()


def trades(X, gu_ref=None):
    """All four books as walker dicts with the saved result ('book') for parity. Days outside the stat book or on another contract are dropped (counted)."""
    rows, lost = [], {k: 0 for k in SETUPS}
    def day_i(d, k=None):
        i = X.idx.get(pd.Timestamp(d))
        if i is None or (k is not None and X.s.contract.iat[i] != k): return None
        return i
    Z = pd.read_parquet(BR_BOOK); Z['day'] = pd.to_datetime(Z.trade_date); Z = Z[(Z.day >= LO) & (Z.day <= HI)].reset_index(drop=True)
    am, zm = et_min(Z.ns) - R0 + 1, et_min(Z.end_ns) - R0
    for n, r in enumerate(Z.itertuples()):
        i = day_i(r.day, r.contract)
        if i is None or not (0 <= am[n] < NBAR): lost['BR'] += 1; continue
        e, s = float(r.entry), int(r.side)
        rows.append(dict(setup='BR', day=r.day, i=i, a=int(am[n]), e=e, side=s, stop=e - s * float(r.risk), tgt=e + s * float(r.dist), z=int(min(zm[n], NBAR - 1)),
                         tie='stop', tfill='open', adr=float(r.adr), book=float(r.gross)))
    E = pd.read_parquet(SO_BOOK); E = E[E.fifth.astype(bool)].reset_index(drop=True); E['day'] = pd.to_datetime(E.trade_date); E = E[(E.day >= LO) & (E.day <= HI)].reset_index(drop=True)
    am = et_min(E.start_ns) - R0
    for n, r in enumerate(E.itertuples()):
        i = day_i(r.day, r.contract)
        if i is None: lost['SO'] += 1; continue
        e, s, k = float(r.entry), int(r.s), SO_K * float(r.adr)
        rows.append(dict(setup='SO', day=r.day, i=i, a=int(am[n]), e=e, side=s, stop=e - s * k, tgt=e + s * k, z=int(am[n]) + SO_H - 1, tie='close', tfill='open',
                         adr=float(r.adr), book=float(r.gross)))
    import lean_test2 as LT2
    Q = LT2.oob_all()[0]; Q = Q[Q.state == 'OK'].reset_index(drop=True)
    for r in Q.itertuples():
        i = day_i(r.trade_date, r.contract)
        if i is None: lost['OOB'] += 1; continue
        e, s, rg = float(r.entry), int(r.dir), float(r.or_range)
        rows.append(dict(setup='OOB', day=pd.Timestamp(r.trade_date), i=i, a=int(r.fire_min) - R0, e=e, side=s, stop=LT2.rt(e - s * rg), tgt=LT2.rt(e + s * 2.0 * rg), z=LAST,
                         tie='stop', tfill='level', adr=float(X.adr[i]), book=float(r.pts)))
    G = pd.read_parquet(GU_BOOK, columns=['date', 'T', 'side', 'k', 'quiet', 'px_T', 'u_T'])
    G = G[(G.side == 1) & (G.k >= 2) & (G.quiet.astype(bool))].copy(); G['day'] = pd.to_datetime(G.date)
    G['gm'] = ((G['T'] // 60 + 1080) % 1440).astype(int); G = G[(G.gm >= 600) & (G.gm <= 900) & (G.day >= LO) & (G.day <= HI)]
    G = G.sort_values(['day', 'T']).groupby('day', as_index=False).first()
    for r in G.itertuples():
        i = day_i(r.day)
        if i is None: lost['GU'] += 1; continue
        a = int(r.gm) - R0 - 1; e = float(r.px_T)          # the GU book's clock labels a bar by its END minute (V.frame), the stat book by its start
        if not np.isclose(X.D.C[i, a], e): lost['GU'] += 1; continue
        book = None if gu_ref is None else gu_ref.get(pd.Timestamp(r.day))
        rows.append(dict(setup='GU', day=r.day, i=i, a=a + 1, e=e, side=1, stop=e - GU_STOP_U * float(r.u_T), tgt=None, z=955 - R0 - 1, tie='stop', tfill='open',
                         adr=float(X.adr[i]), book=np.nan if book is None else float(book)))
    return rows, lost


def gu_reference():
    """The grind-up gross per day from the house builder itself (roster_priority.gu_trades on its own bars), for parity only."""
    import roster_priority as RP
    B = RP.bars(); adr = pd.Series(1.0, index=pd.to_datetime(B.trade_date.unique()))
    T, _ = RP.gu_trades(B, adr); return {pd.Timestamp(d): g for d, g in zip(T.day, T.gross)}


def hold_all(X, rows):
    """HOLD re-walk of every trade; parity flag against the saved book (gross within 1e-6 points)."""
    for t in rows:
        g, xb, how = walk(t, X.arrays(t['i'])); t['hold'], t['hold_bar'], t['hold_how'] = g, xb, how
        t['ok'] = bool(np.isfinite(g) and np.isfinite(t['book']) and abs(g - t['book']) < 1e-6)
    by = {k: [int(sum(1 for t in rows if t['setup'] == k)), int(sum(1 for t in rows if t['setup'] == k and t['ok']))] for k in SETUPS}
    return {k: dict(n=v[0], ok=v[1], share=(v[1] / v[0]) if v[0] else None) for k, v in by.items()}


# ---------------------------------------------------------------- the rules (policies for walk)
def m1_policy(t, X, mode='rule'):
    """M1 cap on capped days. mode 'rule': outlook top = quiet; 'contrast': top NOT quiet (same action). None if the trade is not affected."""
    i, s = t['i'], t['side']; jd = max(IB, t['a']); o = X.out.get(pd.Timestamp(t['day']))
    if o is None or o['dt'] is None or jd > t['z'] or t['hold_bar'] is None or t['hold_bar'] < jd: return None
    if 0 <= X.jc[i] <= jd - 1 or not np.isfinite(X.thr[i]): return None
    quiet = int(np.nanargmax(o['dt'])) == 0
    if (mode == 'rule') != quiet: return None
    budget = X.ibr[i] + o['q50'] * X.adr[i]; hi, lo, jc, O = X.hi[i], X.lo[i], X.jc[i], X.O[i]
    def pol(j, tg, z):
        if j < jd or (0 <= jc <= j - 1): return tg, z, False
        cap = lo[j - 1] + budget if s > 0 else hi[j - 1] - budget
        if np.isfinite(O[j]) and ((O[j] >= cap) if s > 0 else (O[j] <= cap)): return tg, z, True
        if tg is None: return cap, z, False
        return (min(tg, cap) if s > 0 else max(tg, cap)), z, False
    return pol


def m2_trigger(t, X, mode='rule', jt=None):
    """The bar after which M2 acts, or None. 'rule': cross before noon on the trade's side; 'opp': on the other side; 'random': the given bar on a no-cross day."""
    i = t['i']
    if t['setup'] == 'GU' or t['hold_bar'] is None: return None
    if mode in ('rule', 'opp'):
        if not (0 <= X.jc[i] < NOON): return None
        want = t['side'] if mode == 'rule' else -t['side']
        if X.cside[i] != want: return None
        jt = int(X.jc[i])
    else:
        if 0 <= X.jc[i] < NOON: return None
    if not (t['a'] <= jt < t['hold_bar']): return None
    return jt


def m2_policy(jt):
    def pol(j, tg, z):
        if j <= jt: return tg, z, False
        return None, max(z, LAST), False
    return pol


def features(t, X, c):
    """M3 features at checkpoint c (information through bar c-1)."""
    i, s, adr = t['i'], t['side'], t['adr']; o = X.out.get(pd.Timestamp(t['day'])); px = X.D.C[i, c - 1]
    cs = 0 if not (0 <= X.jc[i] <= c - 1) else (1 if X.cside[i] == s else (-1 if X.cside[i] == -s else 0))
    ext = np.nan
    if o is not None and o['hin'] is not None and o['lin'] is not None:
        ext = (o['hin'] - o['hin_b']) if s > 0 else (o['lin'] - o['lin_b'])
    return dict(rng_used=(X.hi[i, c - 1] - X.lo[i, c - 1]) / X.rrm[i] if X.rrm[i] > 0 else np.nan, cross=cs,
                p_quiet=np.nan if o is None or o['dt'] is None else o['dt'][0], p_big=np.nan if o is None or o['dt'] is None else o['dt'][2],
                ext_in=ext, cp=c, open_pnl=s * (px - t['e']) / adr, to_tgt=np.nan if t['tgt'] is None else s * (t['tgt'] - px) / adr,
                to_stop=s * (px - t['stop']) / adr, setup=SETUPS.index(t['setup']))


FEATS = ('rng_used', 'cross', 'p_quiet', 'p_big', 'ext_in', 'cp', 'open_pnl', 'to_tgt', 'to_stop', 'setup')


def m3_rows(rows, X):
    out = []
    for n, t in enumerate(rows):
        for c in CPS:
            if not (t['a'] < c and t['hold_bar'] is not None and t['hold_bar'] >= c): continue
            oc = X.O[t['i'], c]
            if not (np.isfinite(oc) and np.isfinite(X.D.C[t['i'], c - 1])): continue
            f = features(t, X, c); f.update(n=n, year=pd.Timestamp(t['day']).year, y=(t['hold'] - t['side'] * (oc - t['e'])) / t['adr']); out.append(f)
    return pd.DataFrame(out)


def m3_walkforward(R, years=range(2019, 2026)):
    """Train on years before Y, exit at the first checkpoint predicted below 0. Returns per trade (n -> delta ADR share) and the exit rates."""
    from sklearn.tree import DecisionTreeRegressor
    R = R.sort_values(['n', 'cp']).reset_index(drop=True); R['pred'] = np.nan
    for Y in years:
        tr, te = R[R.year < Y], R.year == Y
        if not te.any() or len(tr) < 400: continue
        mdl = DecisionTreeRegressor(max_depth=3, min_samples_leaf=200, random_state=0).fit(tr[list(FEATS)].to_numpy(float), tr.y.to_numpy(float))
        R.loc[te, 'pred'] = mdl.predict(R.loc[te, list(FEATS)].to_numpy(float))
    E = R[R.pred.notna()]; delta = {}
    for n, g in E.groupby('n', sort=False):
        hit = g[g.pred < 0]; delta[n] = float(-hit.y.iloc[0]) if len(hit) else 0.0
    rate = E.assign(ex=E.pred < 0).groupby(['year', 'cp']).ex.mean().to_dict()
    return delta, rate, E


def m3_placebo(E, rate, seed=SEED):
    rng = np.random.default_rng(seed); delta = {}
    for n, g in E.groupby('n', sort=False):
        d = 0.0
        for r in g.itertuples():
            if rng.random() < rate.get((r.year, r.cp), 0.0):
                d = float(-r.y); break
        delta[n] = d
    return delta


# ---------------------------------------------------------------- a second walker, written separately (array form), for the recount
def walk2(t, X, rule, jt=None):
    i, s, a, e, stp = t['i'], t['side'], t['a'], t['e'], t['stop']; O, H, L, C = X.arrays(i)
    zz = min(max(t['z'], LAST) if rule == 'M2' else t['z'], NBAR - 1); J = np.arange(a, zz + 1)
    tg0 = np.nan if t['tgt'] is None else float(t['tgt']); tg = np.full(len(J), tg0); now = np.zeros(len(J), bool)
    if rule == 'M2':
        tg[J > jt] = np.nan
    if rule == 'M1':
        o = X.out[pd.Timestamp(t['day'])]; budget = X.ibr[i] + o['q50'] * X.adr[i]; jd = max(IB, a); jc = X.jc[i]
        act = (J >= jd) & ~((jc >= 0) & (jc <= J - 1)); pj = np.clip(J - 1, 0, None)
        cap = X.lo[i][pj] + budget if s > 0 else X.hi[i][pj] - budget
        now = act & np.isfinite(O[J]) & ((O[J] >= cap) if s > 0 else (O[J] <= cap))
        new = np.where(np.isnan(tg), cap, np.minimum(tg, cap) if s > 0 else np.maximum(tg, cap)); tg = np.where(act, new, tg)
    ok = np.isfinite(C[J]); oo = np.where(np.isfinite(O[J]), O[J], C[J])
    hs = ok & ((L[J] <= stp) if s > 0 else (H[J] >= stp))
    with np.errstate(invalid='ignore'):
        ht = ok & np.isfinite(tg) & ((H[J] >= tg) if s > 0 else (L[J] <= tg))
    ev = ok & (now | hs | ht)
    if not ev.any():
        w = np.where(ok)[0]; return s * (C[J][w[-1]] - e) if len(w) else np.nan
    k = int(np.argmax(ev))
    if now[k]: return s * (oo[k] - e)
    if hs[k] and ht[k] and t['tie'] == 'close': return s * (C[J][k] - e)
    if hs[k]: return s * ((min(stp, oo[k]) if s > 0 else max(stp, oo[k])) - e)
    own = np.isfinite(tg0) and tg[k] == tg0
    px = tg[k] if (own and t['tfill'] == 'level') else (max(tg[k], oo[k]) if s > 0 else min(tg[k], oo[k]))
    return s * (px - e)


# ---------------------------------------------------------------- statistics (house kit)
def stat(x, days):
    import older_years_checks as OYC
    r = OYC.one(np.asarray(x, float), pd.to_datetime(pd.Series(days)).to_numpy(), HALF)
    return dict(n=r['n'], usd=r['usd'], ci90=r['ci90'], p_one=r['p_one'], halves=r['halves'], mde80=r['found_80pct_usd'], win=r['win'], by_year=r.get('by_year'))


def contrast(xa, da, xb, db):
    import overnight_busy_quiet as OBQ
    x = np.concatenate([np.asarray(xa, float), np.asarray(xb, float)]); a = np.r_[np.ones(len(xa), bool), np.zeros(len(xb), bool)]
    d = pd.to_datetime(pd.Series(list(da) + list(db))).to_numpy(); t = OBQ.diff_test(x, a, ~a, d)
    return dict(diff_usd=2 * ADR_NOW * t['diff'], ci90_usd=[2 * ADR_NOW * t['ci90'][0], 2 * ADR_NOW * t['ci90'][1]], p_two=t['p_two'], n=[len(xa), len(xb)],
                a_usd=2 * ADR_NOW * float(np.mean(xa)) if len(xa) else None, b_usd=2 * ADR_NOW * float(np.mean(xb)) if len(xb) else None)


def side_check(X):
    n = same = other = 0
    for i in range(len(X.s)):
        d = pd.Timestamp(X.s.trade_date.iat[i]); j = X.jc[i]
        if not (LO <= d <= HI and 0 <= j < NOON and X.cside[i] != 0 and np.isfinite(X.adr[i])): continue
        up = np.nanmax(X.D.H[i, j + 1:]) >= X.hi[i, j] + 0.25 * X.adr[i] if j + 1 < NBAR else False
        dn = np.nanmin(X.D.L[i, j + 1:]) <= X.lo[i, j] - 0.25 * X.adr[i] if j + 1 < NBAR else False
        n += 1; same += int(up if X.cside[i] > 0 else dn); other += int(dn if X.cside[i] > 0 else up)
    return dict(days=n, same_side=same / n if n else None, other_side=other / n if n else None)


def log_look():
    lk = dict(family=FAMILY, dataWindow='NQ 2016-10-07..2025-05-16: break and run, strong open, OOB_ORB (plain 2R), grind-up books re-walked; stat-book day context and 10:30 outlook from earlier days',
              kind='EXPLORE', tests=3, label='Row 480: day-context exits vs HOLD (M1 shorter on capped days, M2 longer on the trade side, M3 small walk-forward tree)',
              script=SCRIPT, prereg=PREREG, claimSlug=FAMILY, notes=json.dumps(dict(holm=3, one_sided=True)))
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ---------------------------------------------------------------- stages
class _FakeX:
    """One synthetic day per trade for the selftest."""
    def __init__(self, O, H, L, C, thr, adr, out):
        from types import SimpleNamespace
        self.O = O; self.D = SimpleNamespace(H=H, L=L, C=C); self.adr = adr; self.thr = thr; self.rrm = thr * 0.8; self.out = out
        self.hi = np.maximum.accumulate(H, axis=1); self.lo = np.minimum.accumulate(L, axis=1); self.ibr = H[:, :IB].max(1) - L[:, :IB].min(1)
        self.jc = np.full(len(H), -1); self.cside = np.zeros(len(H), int)
        for i in range(len(H)):
            w = np.where(self.hi[i] - self.lo[i] >= thr[i])[0]
            if len(w) and w[0] > 0:
                j = int(w[0]); self.jc[i] = j; nh, nl = H[i, j] > self.hi[i, j - 1], L[i, j] < self.lo[i, j - 1]
                self.cside[i] = 1 if (nh and not nl) else (-1 if (nl and not nh) else 0)

    def arrays(self, i):
        return self.O[i], self.D.H[i], self.D.L[i], self.D.C[i]


def selftest():
    bad = 0
    def chk(cond, msg):
        nonlocal bad
        if not cond: bad += 1; print('FAIL', msg)
    # 1. conventions
    O = np.full(NBAR, 100.0); H = O + 1; L = O - 1; C = O.copy(); A = (O, H, L, C)
    t = dict(a=0, e=100.0, side=1, stop=95.0, tgt=110.0, z=50, tie='stop', tfill='level')
    H2 = H.copy(); H2[3] = 111; chk(walk(t, (O, H2, L, C))[0] == 10.0, 'target at the level')
    O3 = O.copy(); O3[3] = 112; H3 = H.copy(); H3[3] = 113; chk(walk(t, (O3, H3, L, C))[0] == 10.0, 'level fill ignores the gap'); chk(walk(dict(t, tfill='open'), (O3, H3, L, C))[0] == 12.0, 'open fill on a gap')
    L4 = L.copy(); L4[5] = 94; H4 = H.copy(); H4[5] = 111; C4 = C.copy(); C4[5] = 101
    chk(walk(t, (O, H4, L4, C4))[0] == -5.0, 'stop first when both'); chk(walk(dict(t, tie='close'), (O, H4, L4, C4))[0] == 1.0, 'tie = the bar close')
    O5 = O.copy(); O5[7] = 90; L5 = L.copy(); L5[7] = 89; chk(walk(t, (O5, H, L5, C))[0] == -10.0, 'stop gap fills at the open (cv-030)')
    C6 = C.copy(); C6[50] = 103; chk(walk(t, (O, H, L, C6)) == (3.0, 50, 'time'), 'clock exit at the last close')
    chk(walk(t, A, lambda j, tg, z: (tg, z, j == 4))[0:2] == (0.0, 4), 'rule exit at the bar open')
    # 2. the two walkers agree on random synthetic days under M1 and M2
    rng = np.random.default_rng(1); n = 400; steps = rng.normal(0, 1.0, (n, NBAR)).cumsum(1) + 1000
    C = steps; O = np.c_[C[:, :1], C[:, :-1]]; H = np.maximum(O, C) + rng.random((n, NBAR)); L = np.minimum(O, C) - rng.random((n, NBAR))
    thr = rng.uniform(10.0, 60.0, n); adr = np.full(n, 60.0); days = pd.date_range('2018-01-01', periods=n, freq='D')
    out = {d: dict(dt=[0.6, 0.1, 0.3] if k % 2 else [0.2, 0.3, 0.5], q50=0.2, hin=0.5, hin_b=0.5, lin=0.5, lin_b=0.5) for k, d in enumerate(days)}
    X = _FakeX(O, H, L, C, thr, adr, out); agree = tried1 = tried2 = 0
    for k in range(n):
        s = 1 if k % 3 else -1; a = int(rng.integers(1, 60)); e = O[k, a]
        t = dict(setup='BR', day=days[k], i=k, a=a, e=e, side=s, stop=e - s * 8, tgt=e + s * 25 if k % 5 else None, z=int(rng.integers(a + 30, NBAR)),
                 tie='close' if k % 4 == 0 else 'stop', tfill='level' if k % 7 == 0 else 'open', adr=60.0)
        t['hold'], t['hold_bar'], _ = walk(t, X.arrays(k))
        chk(abs(walk2(t, X, 'HOLD') - t['hold']) < 1e-9, f'HOLD walkers differ on {k}')
        p = m1_policy(t, X, 'rule') or m1_policy(t, X, 'contrast')
        if p:
            tried1 += 1; g = walk(t, X.arrays(k), p)[0]; agree += int(abs(g - walk2(t, X, 'M1')) < 1e-9); chk(abs(g - walk2(t, X, 'M1')) < 1e-9, f'M1 walkers differ on {k}')
        for mode in ('rule', 'opp'):
            jt = m2_trigger(t, X, mode)
            if jt is not None:
                tried2 += 1; g = walk(t, X.arrays(k), m2_policy(jt))[0]; chk(abs(g - walk2(t, X, 'M2', jt)) < 1e-9, f'M2 walkers differ on {k}')
    chk(tried1 > 30 and tried2 > 20, f'too few synthetic M1 / M2 cases ({tried1}, {tried2})')
    # 3. the tree finds a planted exit signal and only from earlier years
    rows = []
    for k in range(6000):
        op = rng.normal(0, 0.2); rows.append(dict(rng_used=rng.random(), cross=0, p_quiet=rng.random(), p_big=rng.random(), ext_in=0.0, cp=60, open_pnl=op, to_tgt=0.3, to_stop=0.3,
                                                  setup=0, n=k, year=2016 + k % 10, y=(-0.3 if op > 0.15 else 0.05) + rng.normal(0, 0.05)))
    R = pd.DataFrame(rows); d, rate, E = m3_walkforward(R); dd = np.array(list(d.values()))
    chk(dd.mean() > 0.01 and set(E.year) <= set(range(2019, 2026)), f'tree did not recover the planted exit ({dd.mean():.4f})')
    print(f'selftest: {bad} failures ({tried1} M1 and {tried2} M2 synthetic trades checked by both walkers)')
    sys.exit(1 if bad else 0)


def parity():
    X = Ctx(); rows, lost = trades(X, gu_reference()); par = hold_all(X, rows)
    print('dropped (no stat-book day / other contract / entry mismatch):', lost)
    for k, v in par.items(): print(f"{k}: {v['ok']} of {v['n']} trades reproduced ({100 * (v['share'] or 0):.2f}%)")
    for k in SETUPS:
        bad = [t for t in rows if t['setup'] == k and not t['ok']][:4]
        for t in bad: print('  mismatch', k, t['day'].date(), 'a', t['a'], 'side', t['side'], 'walk', t['hold'], t['hold_how'], 'book', t['book'])
    json.dump(dict(parity=par, lost=lost), open(os.path.join(OUT, 'parity.json'), 'w'), indent=1)
    return par


def run():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk): open(mk, 'w').write(str(log_look()))
    look = int(open(mk).read()); print('look', look, flush=True)
    import target_extender as TE
    X = Ctx(); rows, lost = trades(X, gu_reference()); par = hold_all(X, rows)
    judged = [k for k in SETUPS if par[k]['share'] is not None and par[k]['share'] >= 0.95]
    rows = [t for t in rows if t['ok'] and t['setup'] in judged]; X.outlooks([t['day'] for t in rows])
    def apply(t, pol):
        g, xb, how = walk(t, X.arrays(t['i']), pol)
        return dict(setup=t['setup'], day=t['day'], x=(g - t['hold']) / t['adr'], how=how, hold_how=t['hold_how'], changed=bool(abs(g - t['hold']) > 1e-9), id=id(t))
    A = {k: [] for k in ('M1', 'M1c', 'M2', 'M2opp', 'M2rnd')}; trig = []
    for t in rows:
        for key, mode in (('M1', 'rule'), ('M1c', 'contrast')):
            p = m1_policy(t, X, mode)
            if p: A[key].append(apply(t, p))
        for key, mode in (('M2', 'rule'), ('M2opp', 'opp')):
            jt = m2_trigger(t, X, mode)
            if jt is not None:
                A[key].append(apply(t, m2_policy(jt)))
                if key == 'M2': trig.append(jt)
    rng = np.random.default_rng(SEED)
    for t in rows:
        if not trig: break
        jt = m2_trigger(t, X, 'random', int(rng.choice(trig)))
        if jt is not None: A['M2rnd'].append(apply(t, m2_policy(jt)))
    R = m3_rows(rows, X); d3, rate, E = m3_walkforward(R); p3 = m3_placebo(E, rate)
    A['M3'] = [dict(setup=rows[n]['setup'], day=rows[n]['day'], x=v, changed=v != 0.0) for n, v in d3.items()]
    A['M3p'] = [dict(setup=rows[n]['setup'], day=rows[n]['day'], x=v, changed=v != 0.0) for n, v in p3.items()]
    xs = lambda k: [r['x'] for r in A[k]]; ds = lambda k: [r['day'] for r in A[k]]  # noqa: E731
    res = dict(look=look, parity=par, lost=lost, judged=judged, n_trades={k: sum(1 for t in rows if t['setup'] == k) for k in judged})
    for k in ('M1', 'M2', 'M3'):
        res[k] = stat(xs(k), ds(k)) if A[k] else None
        if res[k]:
            res[k]['changed'] = float(np.mean([r['changed'] for r in A[k]]))
            res[k]['by_setup'] = {s: (stat([r['x'] for r in A[k] if r['setup'] == s], [r['day'] for r in A[k] if r['setup'] == s]) if sum(1 for r in A[k] if r['setup'] == s) >= 20 else
                                      dict(n=sum(1 for r in A[k] if r['setup'] == s))) for s in judged}
    res['M1']['contrast'] = contrast(xs('M1'), ds('M1'), xs('M1c'), ds('M1c'))
    res['M2']['contrast'] = contrast(xs('M2'), ds('M2'), xs('M2rnd'), ds('M2rnd')); res['M2']['opposite'] = contrast(xs('M2'), ds('M2'), xs('M2opp'), ds('M2opp'))
    res['M3']['contrast'] = contrast(xs('M3'), ds('M3'), xs('M3p'), ds('M3p')); res['M3']['exit_rate'] = {f'{y}-{c}': round(v, 3) for (y, c), v in rate.items()}
    res['M1']['exits'] = pd.Series([r['how'] for r in A['M1']]).value_counts().to_dict(); res['M2']['exits'] = pd.Series([r['how'] for r in A['M2']]).value_counts().to_dict()
    hp = TE.holm([res[k]['p_one'] for k in ('M1', 'M2', 'M3')])
    for k, h in zip(('M1', 'M2', 'M3'), hp):
        r = res[k]; r['holm'] = h; halves = all(v > 0 for v in r['halves'])
        r['verdict'] = 'SHOWN' if (h < ALPHA and halves and r['contrast']['diff_usd'] > 0) else ('LEAN' if (r['p_one'] < ALPHA and halves) else 'NOT SHOWN')
    res['side_check'] = side_check(X)
    # independent recount: 200 random M1 / M2 trades through the array walker
    ids = {id(t): t for t in rows}; mism = 0; pick = np.random.default_rng(SEED + 1)
    for k in ('M1', 'M2'):
        for r in pick.choice(A[k], min(100, len(A[k])), replace=False):
            t = ids[r['id']]; jt = m2_trigger(t, X, 'rule') if k == 'M2' else None
            mism += int(abs(walk2(t, X, k, jt) - (t['hold'] + r['x'] * t['adr'])) > 1e-6)
    res['recount_mismatch'] = mism
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=lambda o: o.isoformat() if hasattr(o, 'isoformat') else float(o))
    pd.DataFrame([dict(r, rule=k) for k in A for r in A[k] if k in ('M1', 'M2', 'M3')]).drop(columns=['id'], errors='ignore').to_parquet(os.path.join(OUT, 'deltas.parquet'))
    print('parity', {k: round(v['share'] or 0, 4) for k, v in par.items()}, '| judged', judged, '| trades', res['n_trades'])
    for k, name in (('M1', 'shorter on capped days'), ('M2', 'longer on the trade side'), ('M3', 'small tree (2019-25)')):
        r = res[k]; c = r['contrast']
        print(f"{k} {name}: n {r['n']} (changed {100 * r['changed']:.0f}%), {r['usd']:+.2f} $/trade vs HOLD (90% {r['ci90'][0]:+.1f} to {r['ci90'][1]:+.1f}), p {r['p_one']:.4f} Holm {r['holm']:.4f}, "
              f"halves {r['halves'][0]:+.1f} / {r['halves'][1]:+.1f}, sees {r['mde80']:.1f} -> {r['verdict']}")
        print(f"   contrast: rule {c['a_usd']:+.2f} vs {c['b_usd']:+.2f} (n {c['n'][1]}), diff {c['diff_usd']:+.2f} (90% {c['ci90_usd'][0]:+.1f} to {c['ci90_usd'][1]:+.1f}), p_two {c['p_two']:.3f}")
        print('   by setup: ' + ', '.join(f"{s} {v['usd']:+.2f} (n {v['n']}, p {v['p_one']:.3f})" if 'usd' in v else f"{s} n {v['n']}" for s, v in r['by_setup'].items()))
    o = res['M2']['opposite']; print(f"M2 same action on an OPPOSITE-side cross: {o['b_usd']:+.2f} $/trade (n {o['n'][1]})")
    print('M1 exits', res['M1']['exits'], '| M2 exits', res['M2']['exits']); print('side check (days):', res['side_check']); print('recount mismatches (200):', mism)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'selftest': selftest()
    elif st == 'parity': os.makedirs(OUT, exist_ok=True); parity()
    elif st == 'run': run()
    else: sys.exit('usage: context_exits.py selftest | parity | run')
