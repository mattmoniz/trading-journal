"""Row 404: five forced-trader ideas (prereg docs/FORCED_TRADER_FIVE_PREREG_20261208.md, Amendment 1 after Hydrogen J266).
NQ 2016-10..2025-05-16 only. Idea 1 described only; ideas 2-4 tested (Holm over the slots that pass the power gate); idea 5 not run here.
Stages: count (predictors + all-days sd of each outcome window only; writes the power gate) | run (look logged first).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/forced_trader_five.py count|run"""
import json, os, re, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import vol_control_selling as VC  # noqa: E402
import vol_control_held as H  # noqa: E402
BRM, MP, QV = VC.BRM, VC.MP, VC.QV
OUT = os.path.join(VC.ROOT, 'scratch', 'edge_plan', 'forced_trader_five'); LO, HI = VC.LO, VC.HI
GATE = dict(idea2=0.06, idea3=0.03); Z80 = 1.645 + 0.8416; REPS = 4000
USD = lambda g: round(float(g) * 2 * 941.4, 1)  # noqa: E731  (ADR20 units -> dollars on 1 MNQ, before costs)


def nq():
    B = BRM.V.frame('NQ', 'calib'); return B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True)


def win(B, A, a, b, kind='ret'):
    """Per session: bars whose START minute is in [a, b] (clock = start + 1), same contract, >= 80 pct of bars. ret = (close - open) / ADR20."""
    S = B[(B.clock >= a + 1) & (B.clock <= b + 1)]
    g = S.groupby('trade_date').agg(o=('open', 'first'), c=('close', 'last'), k0=('contract', 'first'), k1=('contract', 'last'), n=('clock', 'size'))
    g = g[(g.k0 == g.k1) & (g.n >= (b - a + 1) * 0.8)]; g.index = pd.to_datetime(g.index)
    adr = g.index.map(A).astype(float)
    if kind == 'open':
        return g.o, g.k0
    return pd.Series((g.c - g.o).to_numpy() / adr, index=g.index)


def table(B):
    A = MP.adr20_table(B); W = {}
    for nm, a, b in (('h12', 720, 779), ('h13', 780, 839), ('h12b', 750, 779), ('h13a', 780, 809), ('h1500', 900, 949), ('last10', 950, 959), ('h15', 900, 959), ('rth', 570, 959), ('open30', 570, 599)):
        W[nm] = win(B, A, a, b)
    T = pd.DataFrame(W); T['adr'] = T.index.map(A).astype(float)
    p1550, k1550 = win(B, A, 950, 950, 'open'); c1559 = B[B.clock == 960].groupby('trade_date').agg(c=('close', 'last'), k=('contract', 'last')); c1559.index = pd.to_datetime(c1559.index)
    T['p1550'] = p1550; T['k1550'] = k1550; T['c1559'] = c1559.c; T['k1559'] = c1559.k
    T = T[np.isfinite(T.adr)]
    return T


def trend_score(T):
    """Score at day t's 15:50:00 price: mean sign of the 21/63/252-session same-contract log returns. Uses closes through t-1 plus the 15:50 open of t."""
    c = T.c1559; k = T.k1559; r = np.log(c).diff(); r[(k != k.shift(1)) | r.isna()] = 0.0
    part = np.log(T.p1550 / c.shift(1)); part[(T.k1550 != k.shift(1)) | part.isna()] = 0.0
    cs = r.cumsum().shift(1).fillna(0.0)  # sum of daily returns through t-1
    sc = sum(np.sign((cs - cs.shift(n - 1)) + part) for n in (21, 63, 252)) / 3.0
    sc[cs.index.to_series().rank().to_numpy() < 253] = np.nan
    return sc


def fwd3(x):
    v = x.to_numpy(); return pd.Series([np.nanmean(v[i + 1:i + 4]) if i + 3 < len(v) and np.isfinite(v[i + 1:i + 4]).sum() >= 2 else np.nan for i in range(len(v))], index=x.index)


def blackout(T):
    E = json.load(open(os.path.join(OUT, 'earnings_calendar.json'))); days = T.index; nb = np.zeros(len(days), int)
    for co, qs in E.items():
        inb = np.zeros(len(days), bool)
        for q in qs:
            a = pd.Timestamp(q['period_end']) - pd.Timedelta(days=14); e = pd.Timestamp(q['earnings']); j = days.searchsorted(e, 'right')  # first session after the earnings date
            b = days[min(j, len(days) - 1)]; inb |= (days >= a) & (days <= b)
        nb += inb
    return pd.Series(nb, index=days)


def auctions(T):
    D = os.path.join(OUT, 'dl'); d = json.load(open(os.path.join(D, 'auctions2.json')))['data']
    nom = sorted({pd.Timestamp(r['auction_date']) for r in d if r['original_security_term'] in ('10-Year', '30-Year') and r['inflation_index_security'] == 'No' and r['closing_time_comp'] == '01:00 PM'})
    t20 = sorted({pd.Timestamp(r['auction_date']) for r in d if r['original_security_term'] == '20-Year' and r['inflation_index_security'] == 'No'})
    fomc = set()
    for f in os.listdir(D):
        if f.startswith('fomc_'):
            fomc |= {pd.Timestamp(m) for m in re.findall(r'fomcminutes(20[12]\d{5})', open(os.path.join(D, f)).read())}
    return T.index.isin(nom), T.index.isin(t20), T.index.isin(sorted(fomc))


def episodes(flag, gap=5):
    ep = np.zeros(len(flag), int); last, e = -99, 0
    for i in np.flatnonzero(flag):
        if i - last > gap:
            e += 1
        ep[i] = e; last = i
    return ep


def build():
    B = nq(); T = table(B); T = T[T.index >= LO - pd.Timedelta(days=500)]
    sc = trend_score(T); s = np.sign(sc); flip = (s != s.shift(1)) & s.notna() & s.shift(1).notna()
    fl = flip.to_numpy().copy(); idx = np.flatnonzero(fl); keep = np.zeros(len(fl), bool); last = -99
    for i in idx:
        if i - last > 5:
            keep[i] = True
        last = i
    T['score'] = sc; T['flip'] = keep; T['flip_raw'] = fl; T['y2'] = fwd3(T.h15)
    T['nb'] = blackout(T); T['auc'], T['t20'], T['fomc'] = auctions(T)
    E = VC.es_table(); E.index = pd.to_datetime(E.trade_date); sh = E.trig.reindex(T.index).fillna(False).astype(bool).to_numpy()
    bb = np.zeros(len(T), bool)
    for i in np.flatnonzero(sh):
        bb[i + 21:i + 24] = True
    T['buyback'] = bb
    T = T[(T.index >= LO) & (T.index <= HI)].copy(); T['month_turn'] = turn(T.index); T['opex_q'] = opexq(T.index)
    return T, B


def turn(days):
    s = pd.Series(days, index=days); m = s.dt.to_period('M'); r_end = s.groupby(m).rank(ascending=False); r_start = s.groupby(m).rank()
    return ((r_end <= 2) | (r_start <= 3)).to_numpy()


def opexq(days):
    out = np.zeros(len(days), bool)
    for i, d in enumerate(days):
        if d.month in (3, 6, 9, 12) and d.weekday() == 4 and 15 <= d.day <= 21:
            out[i] = True
    return out


def q_pairs(T):
    """Idea 3: per calendar quarter, mean RTH return on HIGH (4+ of 6 in blackout) minus LOW (0-1) days."""
    q = T.index.to_period('Q'); out = []
    for k, g in T.groupby(q):
        hi_, lo_ = g.rth[(g.nb >= 4)].dropna(), g.rth[(g.nb <= 1)].dropna()
        if len(hi_) >= 3 and len(lo_) >= 3:
            out.append((str(k), hi_.mean() - lo_.mean(), len(hi_), len(lo_)))
    return out


def count():
    T, _ = build(); res = {}
    f = T.flip.to_numpy() & np.isfinite(T.y2.to_numpy()); sd2 = float(np.nanstd(T.y2.to_numpy()))
    res['idea2'] = dict(flips_kept=int(f.sum()), flips_raw=int(T.flip_raw.sum()), first_score=str(T.score.first_valid_index()), sd_outcome=round(sd2, 4),
                        mde80=round(Z80 * sd2 * np.sqrt(1 / max(f.sum(), 1)), 4), by_year=T[f].index.year.value_counts().sort_index().to_dict())
    nbc = T.nb.value_counts().sort_index().to_dict(); qp = q_pairs(T.assign(rth=1.0))  # outcome-blind pair counts (rth replaced by a constant)
    sdr = float(np.nanstd(T.rth)); nh, nl = np.mean([p[2] for p in qp]), np.mean([p[3] for p in qp])
    res['idea3'] = dict(days_by_n_in_blackout={int(k): int(v) for k, v in nbc.items()}, quarters=len(qp), mean_hi_days=round(nh, 1), mean_lo_days=round(nl, 1), sd_rth=round(sdr, 4),
                        mde80=round(Z80 * sdr * np.sqrt(1 / nh + 1 / nl) / np.sqrt(len(qp)), 4))
    d = (T.h13 - T.h12).to_numpy(); a = T.auc.to_numpy() & np.isfinite(d); ep = episodes(a)
    res['idea4'] = dict(auction_days=int(a.sum()), episodes=int(len(np.unique(ep[a]))), fomc_overlap=int((a & T.fomc.to_numpy()).sum()), sd_diff=round(float(np.nanstd(d)), 4),
                        mde80=round(Z80 * float(np.nanstd(d)) * np.sqrt(1 / a.sum()), 4), t20_days=int(T.t20.sum()))
    bb = T.buyback.to_numpy(); res['idea1'] = dict(buyback_days=int(bb.sum()), row400_flat_overlap='computed at run')
    res['gate'] = dict(idea2=bool(res['idea2']['mde80'] <= GATE['idea2']), idea3=bool(res['idea3']['mde80'] <= GATE['idea3']), idea4=True)
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'count.json'), 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def p1(d, obs, side):
    c = d - d.mean(); return float(((c >= obs) if side > 0 else (c <= obs)).mean())


def boot_q(x, rng):
    x = np.asarray(x); return np.array([x[rng.integers(0, len(x), len(x))].mean() for _ in range(REPS)])


def run():
    C = json.load(open(os.path.join(OUT, 'count.json'))); mk = os.path.join(OUT, 'look.txt'); rp = os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    tests = 1 + int(C['gate']['idea2']) + int(C['gate']['idea3'])
    if not os.path.exists(mk):
        lk = dict(family='forced_trader_five_20261208', dataWindow='NQ 1-min 2016-10..2025-05-16; ES closes; public calendars', kind='EXPLORE', tests=tests, script='scripts/edge_plan/forced_trader_five.py',
                  prereg='docs/FORCED_TRADER_FIVE_PREREG_20261208.md (Amendment 1)', ref='forced trader five 20261208', label=f'Row 404: forced-trader ideas 1-4 (idea 1 described; Holm over {tests})', notes=dict(gate=C['gate']))
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=VC.ROOT, capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    T, B = build(); rng = np.random.default_rng(VC.SEED); res = dict(look=int(open(mk).read()), gate=C['gate']); ps = {}
    # Idea 1, described only
    E = H.es_daily(H.S.load('ES', *H.EXP, held=False)); days, side, *_ = H.rule(E, B, *H.EXP); flat = pd.Series(side == 0, index=days).reindex(T.index).fillna(False).astype(bool).to_numpy()
    bb = T.buyback.to_numpy(); d1 = {}
    for w in ('h1500', 'last10', 'h15'):
        x = T[w].to_numpy(); m = np.isfinite(x)
        d1[w] = dict(all=[round(float(np.nanmean(x[bb & m])), 4), round(float(np.nanmean(x[~bb & m])), 4), int((bb & m).sum())],
                     row400_flat=[round(float(np.nanmean(x[bb & flat & m])), 4), round(float(np.nanmean(x[~bb & flat & m])), 4), int((bb & flat & m).sum())])
    res['idea1_described'] = d1
    # Idea 2
    y = T.y2 - np.nanmean(T.y2); sg = np.sign(T.score); v = (sg * y).to_numpy(); f = T.flip.to_numpy() & np.isfinite(v); nf = ~T.flip_raw.to_numpy() & np.isfinite(v)
    obs = v[f].mean() - v[nf].mean(); bd = VC.boot_diff(v[f], np.arange(f.sum()), v[nf], rng)
    res['idea2'] = dict(n=int(f.sum()), flip=round(float(v[f].mean()), 4), nonflip=round(float(v[nf].mean()), 4), diff=round(float(obs), 4), usd=USD(obs), ci90=[round(float(np.percentile(bd, 5)), 4), round(float(np.percentile(bd, 95)), 4)], p=p1(bd, obs, 1),
                        halves=[round(float(v[f & (T.index < T.index[len(T) // 2])].mean() - v[nf].mean()), 4), round(float(v[f & (T.index >= T.index[len(T) // 2])].mean() - v[nf].mean()), 4)], tested=C['gate']['idea2'])
    # Idea 3
    def i3(TT):
        qp = q_pairs(TT); x = np.array([p[1] for p in qp]); bq = boot_q(x, rng); return dict(quarters=len(x), diff=round(float(x.mean()), 4), usd=USD(x.mean()), ci90=[round(float(np.percentile(bq, 5)), 4), round(float(np.percentile(bq, 95)), 4)],
                                                                                            p=p1(bq, x.mean(), -1), halves=[round(float(x[:len(x) // 2].mean()), 4), round(float(x[len(x) // 2:].mean()), 4)])
    res['idea3'] = dict(i3(T), tested=C['gate']['idea3'], excl_turn_opex=i3(T[~T.month_turn & ~T.opex_q]))
    # Idea 4
    def i4(mask_ok):
        d = (T.h13 - T.h12).to_numpy(); a = T.auc.to_numpy() & np.isfinite(d) & mask_ok; o = ~T.auc.to_numpy() & np.isfinite(d) & mask_ok; ep = episodes(a)
        obs = d[a].mean() - d[o].mean(); bd = VC.boot_diff(d[a], ep[a], d[o], rng); h = T.index < T.index[len(T) // 2]
        return dict(n=int(a.sum()), auction=round(float(d[a].mean()), 4), other=round(float(d[o].mean()), 4), diff=round(float(obs), 4), usd_pair=USD(obs), ci90=[round(float(np.percentile(bd, 5)), 4), round(float(np.percentile(bd, 95)), 4)],
                    p=p1(bd, obs, 1), halves=[round(float(d[a & h].mean() - d[o & h].mean()), 4), round(float(d[a & ~h].mean() - d[o & ~h].mean()), 4)],
                    legs=dict(h12=[round(float(np.nanmean(T.h12[a])), 4), round(float(np.nanmean(T.h12[o])), 4)], h13=[round(float(np.nanmean(T.h13[a])), 4), round(float(np.nanmean(T.h13[o])), 4)],
                              h12b=[round(float(np.nanmean(T.h12b[a])), 4), round(float(np.nanmean(T.h12b[o])), 4)], h13a=[round(float(np.nanmean(T.h13a[a])), 4), round(float(np.nanmean(T.h13a[o])), 4)]))
    allm = np.ones(len(T), bool); res['idea4'] = dict(i4(allm), excl_fomc=i4(~T.fomc.to_numpy()))
    d20 = (T.h13 - T.h12)[T.t20 & ~T.auc]; res['idea4']['t20_described'] = dict(n=int(d20.notna().sum()), mean=round(float(d20.mean()), 4))
    for k in ('idea2', 'idea3', 'idea4'):
        if k == 'idea4' or res[k]['tested']:
            ps[k] = res[k]['p']
    o = sorted(ps.items(), key=lambda t: t[1]); m = len(o)
    for i, (k, p) in enumerate(o):
        res[k]['p_holm'] = round(min(1.0, max(o[j][1] * (m - j) for j in range(i + 1))), 4)
    json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    {'count': count, 'run': run}[sys.argv[1]]()
