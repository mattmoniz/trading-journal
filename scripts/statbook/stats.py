"""Stat book engine (register row 475, docs/STATBOOK_PREREG_20261212.md). Scores every frozen stat on every root against the random-day
baseline (section 3) and writes scratch/statbook/results.json. Logs ONE ledger look before any outcome is computed (hr-023).
Usage: scratch/.venv/bin/python -I -W ignore scripts/statbook/stats.py run [--roots NQ ES RTY ZN] [--no-look]   (--no-look = dry run on
2 roots' first 300 days, prints nothing about outcomes beyond 'ok', for plumbing checks only)
       ... stats.py selftest
"""
import os, sys, json, hashlib, time, subprocess, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import days as DY  # noqa: E402
from validate import block_ci  # noqa: E402
K = 40
OUT = os.path.join(REPO, 'scratch', 'statbook')
FAMILY = 'statbook_20261212'


# ------------------------------------------------------------------ path primitives (offsets from the decision price)
def hit_up(Hp, a):
    return np.any(Hp >= a, axis=1).astype(float)


def hit_dn(Lp, b):
    return np.any(Lp <= b, axis=1).astype(float)


def first_up(Hp, Lp, a, b):
    """1 = the upper level (offset a) is reached first, 0 = the lower (b) first, 0.5 = same minute, nan = neither."""
    u = Hp >= a; d = Lp <= b
    iu = np.where(u.any(axis=1), u.argmax(axis=1), 10 ** 9); idn = np.where(d.any(axis=1), d.argmax(axis=1), 10 ** 9)
    out = np.where(iu < idn, 1.0, np.where(idn < iu, 0.0, 0.5))
    return np.where((iu == 10 ** 9) & (idn == 10 ** 9), np.nan, out)


class Engine:
    def __init__(self, D, seed=7):
        self.D = D; self.seed = seed
        self.adr = D.s.adr20.to_numpy(); self.o = D.s.o.to_numpy()
        self.dn = D.dates.astype('datetime64[D]').astype(np.int64)
        self.tick = D.spec['tick']

    def donors(self, d, tag):
        lo = np.searchsorted(self.dn, self.dn[d] - 730); hi = np.searchsorted(self.dn, self.dn[d] + 730, side='right')
        pool = np.r_[np.arange(lo, d), np.arange(d + 1, hi)]
        h = int(hashlib.md5(f'{tag}|{self.D.root}|{d}|{self.seed}'.encode()).hexdigest()[:8], 16)
        return np.random.default_rng(h).choice(pool, size=K, replace=True)

    def paths(self, idx, t, P, scale, on=False):
        D = self.D
        Hm, Lm, Cm = (D.OH, D.OL, D.OC) if on else (D.H, D.L, D.C)
        if t == 0 and not on:
            base = self.o[idx]
        else:
            base = Cm[idx, t - 1]
        Hp = (Hm[idx, t:] - base[:, None]) * scale[:, None]
        Lp = (Lm[idx, t:] - base[:, None]) * scale[:, None]
        return Hp, Lp

    def score(self, tag, events, fn, on=False):
        """events: list of (d, t, P, prm, tags). fn(Hp, Lp, prm) -> array (n_paths, n_out) of outcomes (levels in prm are OFFSETS from P,
        price units of the event day). Returns DataFrame rows: d, date, era, vix_t, tags..., r_<j>, b_<j>."""
        rows = []
        for d, t, P, prm, tags in events:
            Hp, Lp = self.paths(np.array([d]), t, P, np.array([1.0]), on)
            # the real path is measured from the real decision price P (not the bar close) when t == 0 the open IS P
            if not (t == 0 and not on):
                base = (self.D.OC if on else self.D.C)[d, t - 1]
                Hp = Hp + (base - P); Lp = Lp + (base - P)
            r = fn(Hp, Lp, prm)[0]
            idx = self.donors(d, tag)
            sc = self.adr[d] / self.adr[idx]
            Hd, Ld = self.paths(idx, t, None, sc, on)
            with np.errstate(all='ignore'):
                b = np.nanmean(fn(Hd, Ld, prm), axis=0)
            row = dict(d=d, **tags)
            for j, (rv, bv) in enumerate(zip(np.atleast_1d(r), np.atleast_1d(b))):
                row[f'r{j}'] = rv; row[f'b{j}'] = bv
            rows.append(row)
        df = pd.DataFrame(rows)
        if len(df):
            s = self.D.s
            df['date'] = s.trade_date.to_numpy()[df.d]; df['era'] = s.era.to_numpy()[df.d]; df['vix_t'] = s.vix_t.to_numpy()[df.d]
        return df


# ------------------------------------------------------------------ summarising
def verdict(gap, ci, era_gaps, thr):
    if not np.isfinite(gap) or ci is None or not all(np.isfinite(ci)): return 'TOO FEW'
    if ci[0] <= 0 <= ci[1]: return 'DISTANCE ONLY'
    signs = [np.sign(g) for g, n in era_gaps if n >= 100 and np.isfinite(g)]
    same = all(s == np.sign(gap) for s in signs)
    return 'HOLDS' if (abs(gap) >= thr and same) else 'PARTLY'


def summarise_geom(df, j, label, split_cols=('vix_t',), thr=0.03):
    """One line (+ splits) for outcome column j of a donor-baseline stat."""
    out = []
    def one(sub, split):
        x = sub[[f'r{j}', f'b{j}', 'era', 'date']].dropna(subset=[f'r{j}', f'b{j}'])
        n = len(x)
        if n < 30: return dict(label=label, split=split, n=n, verdict='TOO FEW')
        x = x.sort_values('date'); diff = (x[f'r{j}'] - x[f'b{j}']).to_numpy()
        ci = block_ci(diff, reps=1000) if n >= 30 else None
        eras = [(float((g[f'r{j}'] - g[f'b{j}']).mean()), len(g)) for _, g in x.groupby('era')]
        era_d = {e: dict(n=len(g), real=round(float(g[f'r{j}'].mean()), 4), base=round(float(g[f'b{j}'].mean()), 4)) for e, g in x.groupby('era')}
        gap = float(diff.mean())
        return dict(label=label, split=split, n=n, real=round(float(x[f'r{j}'].mean()), 4), base=round(float(x[f'b{j}'].mean()), 4),
                    gap=round(gap, 4), ci=[round(c, 4) for c in ci], eras=era_d, verdict=verdict(gap, ci, eras, thr))
    out.append(one(df, 'all'))
    for c in split_cols:
        if c in df:
            for v, g in df.groupby(c):
                if v in ('na', None) or (isinstance(v, float) and np.isnan(v)): continue
                out.append(one(g, f'{c}={v}'))
    return out


def summarise_size(vals, cond, dates, eras, label, thr_ratio=0.10, thr_abs=0.05, kind='mean'):
    """Condition vs all days for a per-day quantity (size in ADR20 units, or a 0/1 share). Gap = cond mean - all mean."""
    v = pd.DataFrame({'v': vals, 'c': cond, 'date': dates, 'era': eras}).dropna(subset=['v'])
    allm = v.v.mean(); x = v[v.c.astype(bool)].sort_values('date')
    n = len(x)
    if n < 30: return dict(label=label, split='all', n=n, verdict='TOO FEW')
    diff = (x.v - allm).to_numpy(); ci = block_ci(diff, reps=1000); gap = float(diff.mean())
    eras = []; era_d = {}
    for e, g in v.groupby('era'):
        gc = g[g.c.astype(bool)]
        if len(gc): eras.append((float(gc.v.mean() - g.v.mean()), len(gc))); era_d[e] = dict(n=len(gc), cond=round(float(gc.v.mean()), 4), all=round(float(g.v.mean()), 4))
    thr = thr_abs if kind == 'share' else max(thr_abs, thr_ratio * abs(allm))
    return dict(label=label, split='all', n=n, real=round(float(x.v.mean()), 4), base=round(float(allm), 4), gap=round(gap, 4),
                ci=[round(c, 4) for c in ci], eras=era_d, verdict=verdict(gap, ci, eras, thr), null='all days')


def reference(values_by_era, label, expect=None):
    """Descriptive number per era; 'stable' if every era is within 20 % of pooled."""
    pooled = values_by_era.get('all')
    ok = all(abs(v - pooled) <= 0.2 * abs(pooled) for k, v in values_by_era.items() if k != 'all' and pooled not in (0, None))
    return dict(label=label, split='all', values=values_by_era, expect=expect, verdict='REFERENCE stable' if ok else 'REFERENCE shifting')


# ------------------------------------------------------------------ the stats (prereg section 5)
def col(D, c):
    return D.s[c].to_numpy()


def S01_S04(E):
    D = E.D; t = 60; tk = E.tick; res = []
    ibh, ibl = col(D, 'ib_h'), col(D, 'ib_l'); W = ibh - ibl; P = D.C[:, t - 1]
    mid = (ibh + ibl) / 2; pct = col(D, 'ibw_pct')
    ev = []
    for d in range(len(P)):
        if not (W[d] > 0): continue
        a, b = ibh[d] + tk - P[d], ibl[d] - tk - P[d]
        side = 'above' if P[d] > mid[d] else ('below' if P[d] < mid[d] else 'mid')
        nt = 'narrow' if pct[d] < 1 / 3 else ('wide' if pct[d] >= 2 / 3 else ('mid' if np.isfinite(pct[d]) else 'na'))
        ev.append((d, t, P[d], (a, b, W[d] , side), dict(side=side, ibw_t=nt)))
    def fn(Hp, Lp, prm):
        a, b, w, side = prm
        u, dn = hit_up(Hp, a), hit_dn(Lp, b)
        fu = first_up(Hp, Lp, a, b)
        close_side = fu if side == 'above' else (1 - fu if side == 'below' else np.full(len(fu), np.nan))
        ext = [np.maximum(hit_up(Hp, a + k * w), hit_dn(Lp, b - k * w)) for k in (0.5, 1.0, 1.5, 2.0)]
        return np.column_stack([(1 - u) * (1 - dn), np.abs(u - dn), u * dn, close_side] + ext)
    df = E.score('S01', ev, fn)
    res += summarise_geom(df, 0, 'S01 IB holds all day (no break)')
    res += summarise_geom(df, 1, 'S01 IB breaks on one side only')
    res += summarise_geom(df, 2, 'S01 IB breaks on both sides')
    res += summarise_geom(df, 3, 'S02 IB close above/below midpoint -> that side breaks first')
    for j, k in zip(range(4, 8), ('0.5x', '1x', '1.5x', '2x')):
        res += summarise_geom(df, j, f'S03 reaches {k} IB extension (either side)')
    res += summarise_geom(df[df.ibw_t == 'narrow'], 5, 'S04 NARROW IB (bottom third) -> reaches 1x extension')
    res += summarise_geom(df[df.ibw_t == 'wide'], 5, 'S04 WIDE IB (top third) -> reaches 1x extension (contrast)')
    # S03 time split (description): first break before 11:30 vs later, real share reaching 1x
    first_t = []
    for d in range(len(P)):
        u = np.where(D.H[d, t:] >= ibh[d] + tk)[0]; l = np.where(D.L[d, t:] <= ibl[d] - tk)[0]
        first_t.append(min(u[0] if len(u) else 10 ** 9, l[0] if len(l) else 10 ** 9) + t)
    ft = np.array(first_t)
    m = df.set_index('d')
    early = m.loc[[d for d in m.index if ft[d] < 120]]; late = m.loc[[d for d in m.index if 120 <= ft[d] < 10 ** 8]]
    res += summarise_geom(early.reset_index(), 5, 'S03 first IB break BEFORE 11:30 -> reaches 1x extension', split_cols=())
    res += summarise_geom(late.reset_index(), 5, 'S03 first IB break AFTER 11:30 -> reaches 1x extension', split_cols=())
    return res


def S05(E):
    D = E.D; t = 60; tk = E.tick
    o, pih, pil = col(D, 'o'), col(D, 'pd_ib_h'), col(D, 'pd_ib_l'); ibh, ibl = col(D, 'ib_h'), col(D, 'ib_l'); adr = E.adr
    inside = (o >= pil) & (o <= pih)
    after_h = D.H[:, t:].max(axis=1); after_l = D.L[:, t:].min(axis=1)
    ext = np.maximum(np.maximum(after_h - ibh, ibl - after_l), 0) / adr
    res = [summarise_size(ext, inside, D.dates, col(D, 'era'), 'S05 open INSIDE yesterday\'s IB -> move beyond today\'s IB (ADR20 units)')]
    P = D.C[:, t - 1]
    ev = [(d, t, P[d], (ibh[d] + tk - P[d], ibl[d] - tk - P[d]), dict()) for d in np.where(inside)[0]]
    df = E.score('S05', ev, lambda Hp, Lp, p: (hit_up(Hp, p[0]) * hit_dn(Lp, p[1]))[:, None])
    res += summarise_geom(df, 0, 'S05 open INSIDE yesterday\'s IB -> both IB sides break')
    return res


def S06(E):
    D = E.D; tk = E.tick; T = D.T
    ibh, ibl = col(D, 'ib_h'), col(D, 'ib_l'); ev = []
    for d in range(len(ibh)):
        u = np.where(D.H[d, 60:] >= ibh[d] + tk)[0]; l = np.where(D.L[d, 60:] <= ibl[d] - tk)[0]
        iu = u[0] + 60 if len(u) else 10 ** 9; il = l[0] + 60 if len(l) else 10 ** 9
        if iu == il or min(iu, il) >= T - 2: continue
        tb = min(iu, il); P = D.C[d, tb]
        if iu < il: ev.append((d, tb + 1, P, ('dn', ibl[d] - tk - P), dict(first='high')))
        else: ev.append((d, tb + 1, P, ('up', ibh[d] + tk - P), dict(first='low')))
    fn = lambda Hp, Lp, p: (hit_dn(Lp, p[1]) if p[0] == 'dn' else hit_up(Hp, p[1]))[:, None]
    df = E.score('S06', ev, fn)
    return (summarise_geom(df, 0, 'S06 IB high breaks first -> IB low also breaks') if False else []) + \
        summarise_geom(df[df['first'] == 'high'], 0, 'S06 IB HIGH breaks first -> IB low also breaks', split_cols=('vix_t',)) + \
        summarise_geom(df[df['first'] == 'low'], 0, 'S06 IB LOW breaks first -> IB high also breaks', split_cols=('vix_t',))


def S07(E):
    D = E.D; tk = E.tick; t = 60
    a1h, a1l = col(D, 'a1_h'), col(D, 'a1_l'); P = D.OC[:, t - 1]
    ev = [(d, t, P[d], (a1h[d] + tk - P[d], a1l[d] - tk - P[d]), dict()) for d in range(len(P)) if a1h[d] > a1l[d]]
    def fn(Hp, Lp, p):
        u, dn = hit_up(Hp, p[0]), hit_dn(Lp, p[1])
        return np.column_stack([(1 - u) * (1 - dn), u * dn])
    df = E.score('S07', ev, fn, on=True)
    return summarise_geom(df, 0, 'S07 GLOBEX: Asia first-hour range holds until the RTH open') + \
        summarise_geom(df, 1, 'S07 GLOBEX: Asia first-hour range breaks both sides before the RTH open')


def S08_S09_S11(E):
    D = E.D; T = D.T; res = []
    o, onh, onl = col(D, 'o'), col(D, 'on_h'), col(D, 'on_l')
    inside = (o < onh) & (o > onl)
    ev = [(d, 0, o[d], (onh[d] - o[d], onl[d] - o[d]), dict()) for d in np.where(inside)[0]]
    def fn8(Hp, Lp, p):
        u, dn = hit_up(Hp, p[0]), hit_dn(Lp, p[1])
        return np.column_stack([np.maximum(u, dn), u * dn])
    df = E.score('S08', ev, fn8)
    res += summarise_geom(df, 0, 'S08 open INSIDE overnight range -> touches ONH or ONL in RTH')
    res += summarise_geom(df, 1, 'S08 open INSIDE overnight range -> touches BOTH ONH and ONL')
    ev = []
    for d in np.where(inside)[0]:
        u = np.where(D.H[d] >= onh[d])[0]; l = np.where(D.L[d] <= onl[d])[0]
        iu = u[0] if len(u) else 10 ** 9; il = l[0] if len(l) else 10 ** 9
        if iu == il or min(iu, il) >= T - 2: continue
        tb = min(iu, il); P = D.C[d, tb]
        ev.append((d, tb + 1, P, ('dn', onl[d] - P) if iu < il else ('up', onh[d] - P), dict(first='ONH' if iu < il else 'ONL')))
    df = E.score('S09', ev, lambda Hp, Lp, p: (hit_dn(Lp, p[1]) if p[0] == 'dn' else hit_up(Hp, p[1]))[:, None])
    res += summarise_geom(df[df['first'] == 'ONH'], 0, 'S09 ONH touched first -> ONL also touched')
    res += summarise_geom(df[df['first'] == 'ONL'], 0, 'S09 ONL touched first -> ONH also touched')
    for nm, c, up in (('Asia high', 'as_h', True), ('Asia low', 'as_l', False), ('London high', 'lo_h', True), ('London low', 'lo_l', False)):
        lv = col(D, c)
        ok = (o < lv) if up else (o > lv)
        ev = [(d, 0, o[d], (lv[d] - o[d],), dict()) for d in np.where(ok)[0]]
        fn = (lambda Hp, Lp, p: hit_up(Hp, p[0])[:, None]) if up else (lambda Hp, Lp, p: hit_dn(Lp, p[0])[:, None])
        df = E.score('S11' + c, ev, fn)
        res += summarise_geom(df, 0, f'S11 GLOBEX level: {nm} touched in RTH (open on the near side)')
    return res


def S10(E):
    D = E.D; rr = (col(D, 'h') - col(D, 'l')) / E.adr; p = col(D, 'onr_pct'); era = col(D, 'era')
    return [summarise_size(rr, p < 1 / 3, D.dates, era, 'S10 SMALL overnight range (bottom third) -> RTH range (ADR20 units)'),
            summarise_size(rr, p >= 2 / 3, D.dates, era, 'S10 LARGE overnight range (top third) -> RTH range (ADR20 units)')]


def S12_S16(E):
    D = E.D; tk = E.tick; T = D.T; res = []
    o, pdh, pdl, pdc = col(D, 'o'), col(D, 'pd_h'), col(D, 'pd_l'), col(D, 'pd_c'); adr = E.adr
    ins = col(D, 'pd_inside') == 1
    ev = [(d, 0, o[d], (pdh[d] + tk - o[d], pdl[d] - tk - o[d]), dict()) for d in np.where(ins)[0]]
    def fn12(Hp, Lp, p):
        u, dn = hit_up(Hp, p[0]), hit_dn(Lp, p[1]); return np.column_stack([np.maximum(u, dn), u * dn])
    df = E.score('S12', ev, fn12)
    res += summarise_geom(df, 0, 'S12 INSIDE DAY yesterday -> today breaks yesterday\'s high or low')
    res += summarise_geom(df, 1, 'S12 INSIDE DAY yesterday -> today breaks BOTH')
    ev = [(d, 0, o[d], ('dn', pdh[d] - o[d]), dict(g='above PDH')) for d in np.where(o > pdh)[0]] + \
         [(d, 0, o[d], ('up', pdl[d] - o[d]), dict(g='below PDL')) for d in np.where(o < pdl)[0]]
    fnb = lambda Hp, Lp, p: (hit_dn(Lp, p[1]) if p[0] == 'dn' else hit_up(Hp, p[1]))[:, None]
    df = E.score('S13', ev, fnb)
    res += summarise_geom(df[df.g == 'above PDH'], 0, 'S13 open ABOVE yesterday\'s high -> trades back to it')
    res += summarise_geom(df[df.g == 'below PDL'], 0, 'S13 open BELOW yesterday\'s low -> trades back to it')
    gap = (o - pdc) / adr; ag = np.abs(gap)
    gb = np.select([ag < 0.1, ag < 0.25, ag < 0.5, ag >= 0.5], ['<0.10', '0.10-0.25', '0.25-0.50', '>0.50'], 'na')
    ev = [(d, 0, o[d], ('dn' if gap[d] > 0 else 'up', pdc[d] - o[d]), dict(gb=gb[d])) for d in range(len(o)) if gap[d] != 0 and np.isfinite(gap[d])]
    df = E.score('S14', ev, fnb)
    for b in ['<0.10', '0.10-0.25', '0.25-0.50', '>0.50']:
        res += summarise_geom(df[df.gb == b], 0, f'S14 GAP FILL (touch yesterday\'s close), gap {b} ADR20', split_cols=())
    vah, val, poc = col(D, 'pd_vah'), col(D, 'pd_val'), col(D, 'pd_poc')
    ev = []
    for d in range(len(o)):
        if not (np.isfinite(vah[d]) and vah[d] > val[d]): continue
        if o[d] > vah[d]: far = ('dn', val[d])
        elif o[d] < val[d]: far = ('up', vah[d])
        else: continue
        closes = D.C[d, 29::30]
        insd = (closes >= val[d]) & (closes <= vah[d])
        k = next((i for i in range(1, len(insd)) if insd[i] and insd[i - 1]), None)
        if k is None: continue
        t = (k + 1) * 30
        if t >= T - 1: continue
        P = D.C[d, t - 1]
        ev.append((d, t, P, (far[0], far[1] - P), dict()))
    df = E.score('S15', ev, fnb)
    res += summarise_geom(df, 0, 'S15 80% RULE: open outside value, 2 half-hours close inside -> reaches the far side')
    ev = []
    for d in range(len(o)):
        if not np.isfinite(poc[d]) or o[d] == poc[d]: continue
        g = 'inside VA' if val[d] <= o[d] <= vah[d] else 'outside VA'
        ev.append((d, 0, o[d], ('dn' if o[d] > poc[d] else 'up', poc[d] - o[d]), dict(g=g)))
    df = E.score('S16', ev, fnb)
    res += summarise_geom(df[df.g == 'inside VA'], 0, 'S16 yesterday\'s POC touched (open INSIDE value)')
    res += summarise_geom(df[df.g == 'outside VA'], 0, 'S16 yesterday\'s POC touched (open OUTSIDE value)')
    return res


def S17_S18(E):
    D = E.D; tk = E.tick; res = []
    o, pdh, pdl = col(D, 'o'), col(D, 'pd_h'), col(D, 'pd_l'); era = col(D, 'era')
    fh, fl, n2h, n2l = col(D, '_fh'), col(D, '_fl'), col(D, 'n2_h'), col(D, 'n2_l')
    ph, pl = col(D, 'pd_poor_h'), col(D, 'pd_poor_l')
    t1h = (fh >= pdh + tk).astype(float); t3h = (np.fmax(fh, n2h) >= pdh + tk).astype(float); t3h[np.isnan(n2h)] = np.nan
    t1l = (fl <= pdl - tk).astype(float); t3l = (np.fmin(fl, n2l) <= pdl - tk).astype(float); t3l[np.isnan(n2l)] = np.nan
    res.append(summarise_size(t1h, ph == 1, D.dates, era, 'S17 POOR HIGH yesterday -> traded through within 1 session (share)', kind='share'))
    res.append(summarise_size(t3h, ph == 1, D.dates, era, 'S17 POOR HIGH yesterday -> traded through within 3 sessions (share)', kind='share'))
    res.append(summarise_size(t1l, pl == 1, D.dates, era, 'S17 POOR LOW yesterday -> traded through within 1 session (share)', kind='share'))
    res.append(summarise_size(t3l, pl == 1, D.dates, era, 'S17 POOR LOW yesterday -> traded through within 3 sessions (share)', kind='share'))
    ev = [(d, 0, o[d], ('up', pdh[d] + tk - o[d]), dict(g='poor' if ph[d] == 1 else 'clean')) for d in np.where(o < pdh)[0] if np.isfinite(ph[d])]
    fnb = lambda Hp, Lp, p: (hit_dn(Lp, p[1]) if p[0] == 'dn' else hit_up(Hp, p[1]))[:, None]
    df = E.score('S17h', ev, fnb)
    res += summarise_geom(df[df.g == 'poor'], 0, 'S17 POOR HIGH yesterday -> traded through in today\'s RTH (vs random)', split_cols=())
    res += summarise_geom(df[df.g == 'clean'], 0, 'S17 CLEAN HIGH yesterday -> traded through in today\'s RTH (contrast)', split_cols=())
    ev = [(d, 0, o[d], ('dn', pdl[d] - tk - o[d]), dict(g='poor' if pl[d] == 1 else 'clean')) for d in np.where(o > pdl)[0] if np.isfinite(pl[d])]
    df = E.score('S17l', ev, fnb)
    res += summarise_geom(df[df.g == 'poor'], 0, 'S17 POOR LOW yesterday -> traded through in today\'s RTH (vs random)', split_cols=())
    res += summarise_geom(df[df.g == 'clean'], 0, 'S17 CLEAN LOW yesterday -> traded through in today\'s RTH (contrast)', split_cols=())
    spl, sph, spt = col(D, 'pd_sp_lo'), col(D, 'pd_sp_hi'), col(D, 'pd_sp_ticks')
    ok = np.isfinite(spl) & ((spt * tk) >= 0.05 * E.adr)
    ev = [(d, 0, o[d], (sph[d] - o[d], spl[d] - o[d]), dict()) for d in np.where(ok)[0]]
    df = E.score('S18', ev, lambda Hp, Lp, p: (hit_up(Hp, p[0]) * hit_dn(Lp, p[1]))[:, None])
    res += summarise_geom(df, 0, 'S18 SINGLE PRINTS in yesterday\'s profile -> fully traded through today')
    return res


def eras_dict(vals, era, fn):
    out = {'all': fn(vals)}
    for e in ('E1', 'E2', 'E3'):
        m = era == e
        if m.sum() >= 30: out[e] = fn(vals[m])
    return {k: (round(float(v), 4) if np.isscalar(v) else v) for k, v in out.items()}


def s20_trigger(D, d, m20, s20, T):
    """S20's event (one place: the stat book and row 483's trade test both call it): the first RTH minute whose range-so-far reaches the trailing-20
    mean + 1 SD, not in the last 16 minutes. Returns (tr, running high, running low) or None."""
    rh = np.maximum.accumulate(D.H[d]); rl = np.minimum.accumulate(D.L[d]); g = rh - rl
    hit = np.where(g >= m20[d] + s20[d])[0]
    if not len(hit) or hit[0] >= T - 16: return None
    return int(hit[0]), rh, rl


def S19_S23(E):
    D = E.D; T = D.T; res = []; era = col(D, 'era'); adr = E.adr
    rr = col(D, 'h') - col(D, 'l'); m20, s20 = col(D, 'rr_m20'), col(D, 'rr_s20')
    ok = np.isfinite(m20) & np.isfinite(s20)
    above = (rr > m20 + s20)[ok].astype(float); below = (rr < m20 - s20)[ok].astype(float)
    res.append(reference(eras_dict(above, era[ok], np.mean), 'S19 RTH range ABOVE trailing-20 mean + 1 SD (share of days)', expect='~0.16 if normal'))
    res.append(reference(eras_dict(below, era[ok], np.mean), 'S19 RTH range BELOW trailing-20 mean - 1 SD (share of days)', expect='~0.16 if normal'))
    # S20 is the day done once the range reaches mean + 1 SD
    ev = []
    for d in np.where(ok)[0]:
        trig = s20_trigger(D, d, m20, s20, T)
        if trig is None: continue
        tr, rh, rl = trig; P = D.C[d, tr]
        ev.append((d, tr + 1, P, (rh[tr] + 0.25 * adr[d] - P, rl[tr] - 0.25 * adr[d] - P), dict(when='before 12:00' if tr < 150 else 'after 12:00')))
    df = E.score('S20', ev, lambda Hp, Lp, p: np.maximum(hit_up(Hp, p[0]), hit_dn(Lp, p[1]))[:, None])
    res += summarise_geom(df, 0, 'S20 range hits mean + 1 SD -> adds another 0.25 ADR20 by the close', split_cols=('vix_t', 'when'))
    ibw, im, isd = col(D, 'ibw'), col(D, 'ibw_m20'), col(D, 'ibw_s20'); ok2 = np.isfinite(im) & np.isfinite(isd)
    res.append(reference(eras_dict((ibw > im + isd)[ok2].astype(float), era[ok2], np.mean), 'S21 IB width ABOVE trailing-20 mean + 1 SD (share of days)'))
    res.append(summarise_size(rr / adr, ok2 & (ibw > im + isd), D.dates, era, 'S21 WIDE IB (> mean + 1 SD) -> RTH range (ADR20 units)'))
    res.append(summarise_size(rr / adr, ok2 & (ibw < im - isd), D.dates, era, 'S21 NARROW IB (< mean - 1 SD) -> RTH range (ADR20 units)'))
    pdh, pdl = col(D, 'pd_h'), col(D, 'pd_l'); w = pdh - pdl
    edges = [-np.inf, 0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, np.inf]
    labs = ['<0', '0-25%', '25-50%', '50-75%', '75-100%', '100-125%', '125-150%', '150-200%', '>200%']
    for nm, x in (('high', (col(D, 'h') - pdl) / w), ('low', (col(D, 'l') - pdl) / w)):
        b = pd.cut(x, edges, labels=labs)
        vals = {lab: round(float((b == lab).mean()), 4) for lab in labs}
        byera = {e: {lab: round(float((b[era == e] == lab).mean()), 4) for lab in labs} for e in ('E1', 'E2', 'E3') if (era == e).sum() >= 30}
        res.append(dict(label=f'S22 where today\'s RTH {nm} lands vs yesterday\'s RTH range (0% = yesterday\'s low, 100% = its high)',
                        split='all', values=vals, eras=byera, verdict='REFERENCE'))
    # S23 time of the RTH high / low vs a within-day shuffle of minute moves (same moves, random order)
    rng = np.random.default_rng(23)
    ih = np.argmax(D.H, axis=1); il = np.argmin(D.L, axis=1)
    real_first = ((ih < 60) | (il < 60)).astype(float); real_last = ((ih >= T - 60) | (il >= T - 60)).astype(float)
    nul_first = np.zeros(len(ih)); nul_last = np.zeros(len(ih)); R = 20
    o = col(D, 'o')
    for d in range(len(ih)):
        c = D.C[d]; dc = np.diff(np.r_[o[d], c]); uh = D.H[d] - c; dl = c - D.L[d]
        f = la = 0
        for _ in range(R):
            p = rng.permutation(T); cc = o[d] + np.cumsum(dc[p]); hh = cc + uh[p]; ll = cc - dl[p]
            a, b = np.argmax(hh), np.argmin(ll); f += (a < 60) or (b < 60); la += (a >= T - 60) or (b >= T - 60)
        nul_first[d] = f / R; nul_last[d] = la / R
    for nm, r_, n_ in (('first hour', real_first, nul_first), ('last hour', real_last, nul_last)):
        x = pd.DataFrame({'r0': r_, 'b0': n_, 'era': era, 'date': D.dates, 'vix_t': col(D, 'vix_t'), 'd': np.arange(len(era))})
        res += summarise_geom(x, 0, f'S23 the RTH high OR low is set in the {nm} (null: same minute moves shuffled)')
    return res


def S24(E):
    D = E.D; tk = E.tick; res = []
    for n in (5, 15, 30):
        orh = D.H[:, :n].max(axis=1); orl = D.L[:, :n].min(axis=1); P = D.C[:, n - 1]
        ev = [(d, n, P[d], (orh[d] + tk - P[d], orl[d] - tk - P[d]), dict()) for d in range(len(P)) if orh[d] > orl[d]]
        def fn(Hp, Lp, p):
            u, dn = hit_up(Hp, p[0]), hit_dn(Lp, p[1]); return np.column_stack([(1 - u) * (1 - dn), u * dn])
        df = E.score(f'S24_{n}', ev, fn)
        res += summarise_geom(df, 0, f'S24 {n}-min opening range never broken')
        res += summarise_geom(df, 1, f'S24 {n}-min opening range broken on BOTH sides')
    return res


def S25(E):
    s = E.D.f_all[E.D.f_all.full & ~E.D.f_all.sealed].copy()
    s['wk'] = s.trade_date.dt.strftime('%G-%V'); s['dow'] = s.trade_date.dt.dayofweek
    hi = {i: 0 for i in range(5)}; lo = {i: 0 for i in range(5)}; n = 0
    byera = {}
    for wk, g in s.groupby('wk'):
        if len(g) != 5 or sorted(g.dow) != [0, 1, 2, 3, 4]: continue
        a, b = int(g.dow.iloc[int(np.argmax(g._fh.to_numpy()))]), int(g.dow.iloc[int(np.argmin(g._fl.to_numpy()))])
        hi[a] += 1; lo[b] += 1; n += 1
        e = DY.era_of([g.trade_date.iloc[0]])[0]; byera.setdefault(e, [[0] * 5, [0] * 5, 0]); byera[e][0][a] += 1; byera[e][1][b] += 1; byera[e][2] += 1
    names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']
    return [dict(label='S25 weekday of the WEEKLY HIGH (share of full 5-day weeks; random = 0.20 each)', split='all', n=n,
                 values={names[i]: round(hi[i] / n, 4) for i in range(5)},
                 eras={e: {names[i]: round(v[0][i] / v[2], 3) for i in range(5)} for e, v in byera.items()}, verdict='REFERENCE'),
            dict(label='S25 weekday of the WEEKLY LOW (share of full 5-day weeks; random = 0.20 each)', split='all', n=n,
                 values={names[i]: round(lo[i] / n, 4) for i in range(5)},
                 eras={e: {names[i]: round(v[1][i] / v[2], 3) for i in range(5)} for e, v in byera.items()}, verdict='REFERENCE')]


def S26_S27(E):
    D = E.D; res = []; era = col(D, 'era')
    c, pdc, o = col(D, 'c'), col(D, 'pd_c'), col(D, 'o'); r = np.abs(c - pdc) / pdc
    imp = {'ES': 'VIX', 'NQ': 'VXN'}.get(D.root)
    if imp:
        v = DY.vix_prior(D.dates, imp).close.reindex(pd.to_datetime(D.dates)).to_numpy() / 100 / np.sqrt(252)
        ok = np.isfinite(v)
        res.append(reference(eras_dict((r <= v)[ok].astype(float), era[ok], np.mean), f'S26 {D.root} close-to-close move INSIDE the {imp}-implied 1 SD (share; normal = 0.68)', expect='0.68'))
        v1 = DY.vix_prior(D.dates, 'VIX1D').close.reindex(pd.to_datetime(D.dates)).to_numpy() / 100 / np.sqrt(252)
        ok1 = np.isfinite(v1)
        if D.root == 'ES' and ok1.sum() >= 30:
            res.append(reference(eras_dict((r <= v1)[ok1].astype(float), era[ok1], np.mean), 'S26 ES close-to-close move INSIDE the VIX1D-implied 1 SD (share; normal = 0.68; 2022-05 on)', expect='0.68'))
    big = col(D, 'vix_chg_pct') >= 0.95
    rr = (col(D, 'h') - col(D, 'l')) / E.adr; up = (c > o).astype(float)
    res.append(summarise_size(rr, big, D.dates, era, 'S27 day after a VIX SPIKE (top 5% daily % change) -> RTH range (ADR20 units)'))
    res.append(summarise_size(up, big, D.dates, era, 'S27 day after a VIX SPIKE -> RTH closes above its open (share)', kind='share'))
    return res


# ------------------------------------------------------------------ internals (NQ, ES; 2016-04 .. 2025-05-16)
def breadth_matrix(D, sym, field):
    b = pd.read_parquet(os.path.join(REPO, 'scratch', 'breadth', f'minutes_{sym}.parquet'), columns=['trade_date', 'clock', field])
    b['trade_date'] = pd.to_datetime(b.trade_date)
    b = b[(b.clock >= 570) & (b.clock < 960)]
    pos = pd.Series(np.arange(len(D.dates)), index=pd.to_datetime(D.dates))
    b = b[b.trade_date.isin(pos.index)]
    M = np.full((len(D.dates), 390), np.nan)
    M[pos.reindex(b.trade_date).to_numpy(), b.clock.to_numpy() - 570] = b[field].to_numpy()
    return M


def internals(E):
    D = E.D; res = []
    if D.root not in ('NQ', 'ES'): return res
    T = D.T; adr = E.adr; era = col(D, 'era'); o = col(D, 'o')
    th = breadth_matrix(D, 'TICK-NYSE', 'high'); tl = breadth_matrix(D, 'TICK-NYSE', 'low'); tm = breadth_matrix(D, 'TICK-NYSE', 'mean')
    have = np.isfinite(tm).sum(axis=1) >= 350
    # I01: extreme TICK minute vs its trailing-60-session 99th / 1st percentile (prior sessions only)
    q_hi = np.full(len(have), np.nan); q_lo = q_hi.copy(); hist = []
    for d in range(len(have)):
        if len(hist) >= 40:
            a = np.concatenate(hist[-60:]); q_hi[d] = np.nanquantile(a[:, 0], 0.99); q_lo[d] = np.nanquantile(a[:, 1], 0.01)
        if have[d]: hist.append(np.column_stack([th[d], tl[d]]))
    hour = np.arange(T) // 60
    for H_ in (15, 30):
        fwd = np.full((len(have), T), np.nan); fwd[:, :T - H_] = (D.C[:, H_:] - D.C[:, :T - H_]) / adr[:, None]
        fwd[~have] = np.nan
        hm = np.array([np.nanmean(fwd[:, hour == h]) for h in range(hour.max() + 1)])
        for side, M, q, sg in (('HIGH', th, q_hi, 1), ('LOW', tl, q_lo, -1)):
            rows = []
            for d in np.where(have & np.isfinite(q))[0]:
                ext = np.where((M[d] >= q[d]) if sg > 0 else (M[d] <= q[d]))[0]
                taken = set()
                for t in ext:
                    blk = t // 30
                    if blk in taken or t >= T - H_: continue
                    taken.add(blk)
                    rows.append(dict(d=d, r0=sg * fwd[d, t], b0=sg * hm[hour[t]], r1=float(sg * fwd[d, t] < 0), b1=np.nan))
            df = pd.DataFrame(rows)
            if not len(df): continue
            df['date'] = D.dates[df.d]; df['era'] = era[df.d]; df['vix_t'] = col(D, 'vix_t')[df.d]
            res += summarise_geom(df, 0, f'I01 TICK-NYSE extreme {side} minute -> NQ/ES move over next {H_} min WITH the TICK (ADR20; null = same clock hour)', thr=0.005)
            if H_ == 30:
                rr = df.r1.mean()
                res.append(dict(label=f'I01 TICK-NYSE extreme {side} -> price is AGAINST the TICK 30 min later (share; description)', split='all', n=len(df),
                                values={'all': round(float(rr), 4), **{e: round(float(g.r1.mean()), 4) for e, g in df.groupby('era')}}, verdict='REFERENCE'))
    # I02: cumulative TICK at 10:30 vs the first-hour price direction
    cum = np.nansum(tm[:, :60], axis=1); fh = np.sign(D.C[:, 59] - o); rest = np.sign(D.C[:, -1] - D.C[:, 59]); ts = np.sign(cum)
    ok = have & (fh != 0) & (rest != 0) & (ts != 0)
    dis = ok & (ts != fh)
    x = pd.DataFrame({'d': np.where(dis)[0]}); x['r0'] = (rest[dis] == ts[dis]).astype(float); x['b0'] = 0.5
    x['date'] = D.dates[x.d]; x['era'] = era[x.d]; x['vix_t'] = col(D, 'vix_t')[x.d]
    res += summarise_geom(x, 0, 'I02 cumulative TICK at 10:30 DISAGREES with the first-hour price move -> rest of day follows the TICK (null 0.5)')
    agr = ok & (ts == fh)
    x = pd.DataFrame({'d': np.where(agr)[0]}); x['r0'] = (rest[agr] == ts[agr]).astype(float); x['b0'] = 0.5
    x['date'] = D.dates[x.d]; x['era'] = era[x.d]; x['vix_t'] = col(D, 'vix_t')[x.d]
    res += summarise_geom(x, 0, 'I02 cumulative TICK at 10:30 AGREES with the first-hour price move -> rest of day continues (null 0.5)')
    # I03: TRIN-NYSE close extreme -> next session
    tr = breadth_matrix(D, 'TRIN-NYSE', 'last')[:, -1]
    tp = DY.trailing_pct(tr)
    nxt_up = np.r_[(col(D, 'c') > o).astype(float)[1:], np.nan]; nxt_rr = np.r_[((col(D, 'h') - col(D, 'l')) / adr)[1:], np.nan]
    consec = np.r_[(pd.to_datetime(D.dates[1:]) - pd.to_datetime(D.dates[:-1])).days <= 4, False]
    nxt_up[~consec] = np.nan; nxt_rr[~consec] = np.nan
    res.append(summarise_size(nxt_up, tp >= 0.95, D.dates, era, 'I03 TRIN-NYSE closes in its top 5% (heavy selling) -> NEXT day closes above its open (share)', kind='share'))
    res.append(summarise_size(nxt_up, tp <= 0.05, D.dates, era, 'I03 TRIN-NYSE closes in its bottom 5% (heavy buying) -> NEXT day closes above its open (share)', kind='share'))
    res.append(summarise_size(nxt_rr, tp >= 0.95, D.dates, era, 'I03 TRIN-NYSE top 5% close -> NEXT day RTH range (ADR20 units)'))
    # I04: Nasdaq-100 advance-decline (NISS-NQ) since the open at 10:30 agreeing with price
    ni = breadth_matrix(D, 'NISS-NQ', 'last'); ad = ni[:, 59] - ni[:, 0]; adsg = np.sign(ad)
    ok4 = ok & np.isfinite(ad) & (adsg != 0)
    follow = (rest == fh).astype(float); follow[~ok4] = np.nan
    res.append(summarise_size(follow, ok4 & (adsg == fh), D.dates, era, 'I04 A/D (NISS-NQ) AGREES with the first-hour move -> rest of day continues (share)', kind='share'))
    res.append(summarise_size(follow, ok4 & (adsg != fh), D.dates, era, 'I04 A/D (NISS-NQ) DISAGREES with the first-hour move -> rest of day continues (share)', kind='share'))
    # I05: TICK above (below) zero in >= 80 % of minutes by 11:00 -> trend day close
    posm = (tm[:, :90] > 0).mean(axis=1); negm = (tm[:, :90] < 0).mean(axis=1)
    rr = col(D, 'h') - col(D, 'l'); pos_close = (col(D, 'c') - col(D, 'l')) / rr
    d90 = np.sign(D.C[:, 89] - o)
    trend_up = (pos_close >= 0.8).astype(float); trend_dn = (pos_close <= 0.2).astype(float)
    m_up = have & (d90 > 0); m_dn = have & (d90 < 0)
    tu = trend_up.copy(); tu[~m_up] = np.nan; td = trend_dn.copy(); td[~m_dn] = np.nan
    res.append(summarise_size(tu, m_up & (posm >= 0.8), D.dates, era, 'I05 up first 90 min AND TICK > 0 in 80%+ of minutes -> closes in top 20% of range (vs all up-first-90 days)', kind='share'))
    res.append(summarise_size(td, m_dn & (negm >= 0.8), D.dates, era, 'I05 down first 90 min AND TICK < 0 in 80%+ of minutes -> closes in bottom 20% (vs all down-first-90 days)', kind='share'))
    return res


STATS = [S01_S04, S05, S06, S07, S08_S09_S11, S10, S12_S16, S17_S18, S19_S23, S24, S25, S26_S27, internals]


def log_look(roots, n_lines):
    lk = dict(family=FAMILY, dataWindow=f'{",".join(roots)} 1-min 2010..today (sealed 2025-05-17..2026-06-14 left out; vault on the user\'s go 2026-12-12) + internals 2016-04..2025-05-16',
              kind='EXPLORE', tests=n_lines, label='stat book: popular trader stats vs a random-day baseline (descriptive)',
              script='scripts/statbook/stats.py', prereg='docs/STATBOOK_PREREG_20261212.md', claimSlug=FAMILY,
              notes='descriptive book; verdict words per prereg section 4; no trade test')
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def selftest():
    # 1. profile port parity with scripts/msm/audit_value_area.py compute_profile on real NQ days (tick 0.25)
    sys.path.insert(0, os.path.join(REPO, 'scripts', 'msm'))
    import importlib.util
    spec = importlib.util.spec_from_file_location('ava', os.path.join(REPO, 'scripts', 'msm', 'audit_value_area.py'))
    m = pd.read_parquet(os.path.join(OUT, 'min_NQ.parquet'))
    m = m[m.is_front & (m.et_min >= 570) & (m.et_min < 960)]
    days = m.trade_date.drop_duplicates().sample(6, random_state=3)
    src = open(os.path.join(REPO, 'scripts', 'msm', 'audit_value_area.py')).read()
    ns = {'np': np}; exec(src[src.index('TICK = 0.25'):src.index('def main')], ns)
    ok = 0
    for d in days:
        g = m[m.trade_date == d]
        a = DY.profile(g.h.to_numpy(), g.l.to_numpy(), g.v.to_numpy(), 0.25); b = ns['compute_profile'](g.h.to_numpy(), g.l.to_numpy(), g.v.to_numpy())
        ok += int(np.allclose(a, b)); print('  profile', pd.Timestamp(d).date(), a, b)
    print(f'profile parity {ok}/6'); assert ok == 6
    # 2. primitives
    Hp = np.array([[0, 1, 3, 2.0]]); Lp = np.array([[0, -1, -2, -5.0]])
    assert hit_up(Hp, 3)[0] == 1 and hit_up(Hp, 3.5)[0] == 0 and hit_dn(Lp, -5)[0] == 1
    assert first_up(Hp, Lp, 3, -5)[0] == 1 and first_up(Hp, Lp, 3, -1)[0] == 0 and first_up(Hp, Lp, 3, -2)[0] == 0.5
    print('primitives ok')
    # 3. donor baseline on pure random walks equals the real rate (no lookahead, no bias): synthetic Days
    rng = np.random.default_rng(0)
    class Dd: pass
    n, T = 600, 390
    C = 1000 + np.cumsum(rng.normal(0, 1, (n, T)), axis=1); H = C + np.abs(rng.normal(0, 0.3, (n, T))); L = C - np.abs(rng.normal(0, 0.3, (n, T)))
    D = Dd(); D.root = 'SYN'; D.spec = {'tick': 0.25}; D.T = T; D.H, D.L, D.C = H, L, C; D.OH = D.OL = D.OC = C
    D.s = pd.DataFrame({'adr20': np.full(n, 40.0), 'o': C[:, 0], 'trade_date': pd.bdate_range('2015-01-01', periods=n), 'era': 'E1', 'vix_t': 'na'})
    D.dates = D.s.trade_date.to_numpy()
    E = Engine(D)
    ev = [(d, 60, C[d, 59], (8.0, -8.0), {}) for d in range(n)]
    df = E.score('SYN', ev, lambda Hp, Lp, p: (hit_up(Hp, p[0]) * hit_dn(Lp, p[1]))[:, None])
    gap = (df.r0 - df.b0).mean(); print(f'synthetic both-touch: real {df.r0.mean():.3f} base {df.b0.mean():.3f} gap {gap:+.3f}')
    assert abs(gap) < 0.05
    print('selftest ok')


GROUPS = [('IB', 'Initial balance (first hour)', ('S01', 'S02', 'S03', 'S04', 'S05', 'S06')),
          ('ON', 'Overnight and Globex levels', ('S07', 'S08', 'S09', 'S10', 'S11')),
          ('PD', 'Yesterday\'s levels and gaps', ('S12', 'S13', 'S14', 'S15', 'S16', 'S17', 'S18')),
          ('RT', 'Range and timing', ('S19', 'S20', 'S21', 'S22', 'S23', 'S24', 'S25')),
          ('VX', 'VIX', ('S26', 'S27')), ('IN', 'Internals (TICK, TRIN, A/D)', ('I0',))]


def export_book(out):
    """public/statbook.json: the compact book the app and the phone read (every number from results.json, hr-019), merged into
    learning_monitor.json as key statBook (cv-130 monitorFileMerge)."""
    book = dict(built=out['built'], look=out.get('look'), row=475, prereg='docs/STATBOOK_PREREG_20261212.md', groups=[g[:2] for g in GROUPS], roots={})
    for r, rr in out['roots'].items():
        lines = []
        for l in rr['lines']:
            sp = l.get('split', 'all')
            if sp != 'all' and not sp.startswith('vix_t=') and not sp.startswith('when='): continue
            g = next((k for k, _, pre in GROUPS if l['label'].startswith(pre)), 'RT')
            keep = {k: l[k] for k in ('label', 'split', 'n', 'real', 'base', 'gap', 'verdict', 'values', 'expect') if k in l}
            if 'eras' in l and 'real' in l:   # compact: era -> [real, random (or all-days), n]
                keep['eras'] = {e: [round(v.get('real', v.get('cond', 0)), 3), round(v.get('base', v.get('all', 0)), 3), v['n']] for e, v in l['eras'].items()}
            elif 'eras' in l:
                keep['eras'] = l['eras']
            for k in ('real', 'base', 'gap'):
                if k in keep: keep[k] = round(keep[k], 3)
            keep['group'] = g; lines.append(keep)
        book['roots'][r] = dict(days=rr['days'], first=rr['first'], last=rr['last'], lines=lines)
    p = os.path.join(REPO, 'public', 'statbook.json'); tmp = p + f'.{os.getpid()}.tmp'
    json.dump(book, open(tmp, 'w'), default=float); os.replace(tmp, p)
    # the shared monitor file (phone + app) gets the 'all days' lines only; today's readings carry their own VIX-group numbers
    slim = dict(book, roots={r: dict(v, lines=[l for l in v['lines'] if l['split'] == 'all']) for r, v in book['roots'].items()})
    ps = os.path.join(OUT, 'statbook_slim.json'); json.dump(slim, open(ps, 'w'), default=float)
    return merge_monitor('statBook', ps)


def merge_monitor(key, path):
    script = ("import { mergeIntoMonitorFile } from './scripts/lib/monitorFileMerge.mjs'; import fs from 'fs';"
              f"const card = JSON.parse(fs.readFileSync(process.argv[1], 'utf8')); const r = await mergeIntoMonitorFile('public/learning_monitor.json', {{ {key}: card }}, 'statbook');"
              f"if (!r) {{ console.error('learning_monitor.json missing'); process.exit(2); }} console.log('merged {key}');")
    r = subprocess.run(['node', '--input-type=module', '-e', script, path], cwd=REPO, capture_output=True, text=True, timeout=60)
    return r.returncode == 0 and f'merged {key}' in r.stdout


def log_nightly_look(roots):
    """The nightly rebuild re-reads the same descriptive outcomes with one more day; it decides nothing (no promote, no gate), so it is
    logged as a FORWARD look with tests = 0 (hr-023: every outcome read is logged; nothing is spent)."""
    lk = dict(family=FAMILY, dataWindow=f'nightly rebuild {time.strftime("%Y-%m-%d")} {",".join(roots)} (sealed year out)', kind='FORWARD', tests=0,
              label='stat book nightly rebuild (descriptive, decides nothing)', script='scripts/statbook/stats.py', prereg='docs/STATBOOK_PREREG_20261212.md',
              claimSlug=FAMILY)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('cmd'); ap.add_argument('--roots', nargs='*', default=['NQ', 'ES', 'RTY', 'ZN'])
    a = ap.parse_args()
    if a.cmd == 'selftest': return selftest()
    if a.cmd == 'export':
        print('merged' if export_book(json.load(open(os.path.join(OUT, 'results.json')))) else 'MERGE FAILED'); return
    est = 150 * len(a.roots)
    look = log_nightly_look(a.roots) if a.cmd == 'nightly' else log_look(a.roots, est)
    print('ledger look', look, flush=True)
    out = {'look': look, 'built': time.strftime('%Y-%m-%d %H:%M'), 'roots': {}}
    for r in a.roots:
        t0 = time.time(); D = DY.load(r); E = Engine(D)
        lines = []
        for f in STATS:
            t1 = time.time()
            try:
                lines += f(E)
            except Exception as e:
                lines.append(dict(label=f.__name__, verdict='ERROR', error=repr(e)[:300]))
            print(f'  {r} {f.__name__} {time.time() - t1:.0f}s', flush=True)
        out['roots'][r] = dict(days=len(D.s), first=str(D.s.trade_date.min().date()), last=str(D.s.trade_date.max().date()), lines=lines)
        json.dump(out, open(os.path.join(OUT, 'results.json'), 'w'), indent=1, default=float)
        print(r, 'done', len(lines), 'lines', round(time.time() - t0), 's', flush=True)
    print('book', 'merged' if export_book(out) else 'MERGE FAILED', flush=True)


if __name__ == '__main__':
    main()
