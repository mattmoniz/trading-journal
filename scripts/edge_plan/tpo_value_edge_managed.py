"""Register row 365 (docs/TPO_VALUE_EDGE_PREREG_20261207.md section 11): the user's trade management on row 364's entries.

The user 2026-12-07: "Can we try making the stop 25 points or some ATR basis of points, and for these can we consider using a runner and then once the first order
fills or hits a target, the second order moves to break even and then the point to get out is where it [sits] a lot of time at a certain point or reverting quite a
bit and that's when you get out of the runner".

Same entries as look 1021 (the saved trade table; nothing about the entry changes). Two contracts:
  stop     both contracts, D under the entry. D = 0.15 of ADR20 (what 25 points was on the median trade day of these 219 trades); beside it 0.30 and a flat 25 points.
  first    one contract leaves at a target D above the entry.
  runner   from that touch its stop is at breakeven and then follows D under the best price since the target (it starts exactly at breakeven: "reverting quite a
           bit"); it also leaves when 30 full minutes (one TPO letter) pass with no new best price ("a lot of time at a certain point"); else the 15:59 open.
Counted: ONE test (the family's third): the plan at D = 0.15 of ADR20 on the 5-session contested trades. Baseline in the same pass (cv-029): the SAME plan taken the
other way at the same entry (a placebo that shares the structure and has no information).

Stages: selftest | null <seed_lo> <seed_hi> | dryrun | run | audit. A look is logged before any outcome is read (hr-023); `run` refuses a second run."""
import os, sys, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tpo_value_edge as TV
FB, GS, L = TV.FB, TV.GS, TV.L
OUT, ALPHA, FAMILY_TESTS = TV.OUT, 0.10, 3
MAIN_D, STALL, T1 = 'adr15', 30, 1.0
SIZES = {'adr15': ('adr', 0.15), 'adr30': ('adr', 0.30), 'pts25': ('ticks', 100)}   # 0.07 of ADR20 is NOT scored (hr-044): at 1.4 times one minute's average range the same-bar rules alone
NULL_ONLY = {'adr07': ('adr', 0.07)}                                                # cost -0.26 R a trade on exact random walks (null stage, seeds 100-107); kept in the null stage as the proof
RUNNERS = {'plan': dict(trail=True, stall=STALL), 'giveback_only': dict(trail=True, stall=0), 'stall_only': dict(trail=False, stall=STALL), 'breakeven_only': dict(trail=False, stall=0)}
usd = lambda v: round(float(v) * FB.ADR_NOW * 2, 2)


def dist(kind, val, adr):
    return int(val) if kind == 'ticks' else max(1, int(np.floor(val * adr + 0.5)))


def managed(O, H, Lo, C, et, td, i, entry, d, trail=True, stall=STALL):
    """The two-contract plan from bar i, in ticks, as a long (shorts arrive mirrored). Returns the first contract's exit (u1, u1_why), the runner's (r, r_why), the target
    bar (qt, -1 when the target was never reached) and the last bar (qo).
    Before the target both share the stop at entry - d: the stop first (a bar that OPENS through it fills at its open, cv-030; a bar that touches stop and target = the stop).
    The first contract leaves at entry + T1*d. From that touch the runner's stop is breakeven; with trail it follows d under the best price since the target; with stall
    the runner leaves at the open of the bar after `stall` full bars with no new best. Otherwise the 15:59 open, or the last cash close when the session ends earlier.
    A bar that sets the runner's stop and also trades down to it counts as stopped there: the order inside one minute is unknown and this is the reading AGAINST the trade."""
    s, tg, q = entry - d, entry + int(T1 * d), i
    while True:
        if q >= len(O) or td[q] != td[i]:
            return dict(u1=int(C[q - 1]), u1_why='time', r=int(C[q - 1]), r_why='time', qt=-1, qo=q - 1)
        if et[q] >= GS.EXIT_ET:
            return dict(u1=int(O[q]), u1_why='time', r=int(O[q]), r_why='time', qt=-1, qo=q)
        if q > i and O[q] <= s:
            return dict(u1=int(O[q]), u1_why='stop', r=int(O[q]), r_why='stop', qt=-1, qo=q)
        if Lo[q] <= s:
            return dict(u1=s, u1_why='stop', r=s, r_why='stop', qt=-1, qo=q)
        if H[q] >= tg:
            break
        q += 1
    qt, best, last = q, int(H[q]), q; lvl = max(entry, best - d) if trail else entry; why = lambda v: 'giveback' if v > entry else 'breakeven'
    if Lo[q] <= lvl:
        return dict(u1=tg, u1_why='target', r=lvl, r_why=why(lvl), qt=qt, qo=q)
    q += 1
    while q < len(O) and td[q] == td[i]:
        if et[q] >= GS.EXIT_ET:
            return dict(u1=tg, u1_why='target', r=int(O[q]), r_why='time', qt=qt, qo=q)
        if stall and q - last > stall:
            return dict(u1=tg, u1_why='target', r=int(O[q]), r_why='stall', qt=qt, qo=q)
        if O[q] <= lvl:
            return dict(u1=tg, u1_why='target', r=int(O[q]), r_why=why(lvl), qt=qt, qo=q)
        if Lo[q] <= lvl:
            return dict(u1=tg, u1_why='target', r=lvl, r_why=why(lvl), qt=qt, qo=q)
        if H[q] > best:
            best, last = int(H[q]), q
            if trail:
                lvl = max(lvl, best - d)
                if Lo[q] <= lvl:
                    return dict(u1=tg, u1_why='target', r=lvl, r_why=why(lvl), qt=qt, qo=q)
        q += 1
    return dict(u1=tg, u1_why='target', r=int(C[q - 1]), r_why='time', qt=qt, qo=q - 1)


def evaluate(Z, Tr, sizes=None):
    """Every trade x stop size: the plan, its runner variants (main size only), the same plan the other way (placebo), and two controls with the same stop (both contracts
    out at the target; both held to the close). Per-row money is for TWO contracts, in ticks."""
    fr, et, td = FB.frames(Z), Z.et.to_numpy(), Z.trade_date.to_numpy(); rows = []
    for r in Tr.itertuples():
        O, H, Lo, C = fr[r.f]; Om, Hm, Lm, Cm = fr[-r.f]
        for name, (kind, val) in (sizes or SIZES).items():
            d = dist(kind, val, r.adr); m = managed(O, H, Lo, C, et, td, r.ie, r.entry, d)
            p1, w1, _ = GS._exit(O, H, Lo, C, et, td, r.ie, r.entry - d, r.entry + int(T1 * d)); assert (p1, w1) == (m['u1'], m['u1_why']), (r.trade_date, name)   # the first contract IS the plain target trade
            ps, _, _ = GS._exit(O, H, Lo, C, et, td, r.ie, r.entry - d, None); mm = managed(Om, Hm, Lm, Cm, et, td, r.ie, -r.entry, d)
            row = dict(view=r.view, arm=r.arm, f=r.f, trade_date=r.trade_date, adr=r.adr, ie=r.ie, entry=r.entry, size=name, d=d, u1=m['u1'] - r.entry, u1_why=m['u1_why'], run=m['r'] - r.entry, run_why=m['r_why'],
                       held=(m['qo'] - r.ie + 1), plan=m['u1'] + m['r'] - 2 * r.entry, mirror=mm['u1'] + mm['r'] + 2 * r.entry, target_only=2 * (p1 - r.entry), stop_only=2 * (ps - r.entry))
            if name == MAIN_D:
                for k, kw in RUNNERS.items():
                    if k != 'plan':
                        v = managed(O, H, Lo, C, et, td, r.ie, r.entry, d, **kw); row[k] = v['u1'] + v['r'] - 2 * r.entry
            rows.append(row)
    return pd.DataFrame(rows)


def one(X, col='plan'):
    """One cell: money for two contracts after two contracts' costs."""
    g = (X[col] / X.adr).to_numpy(); cost = np.full(len(X), 2 * FB.COST_NOW); r = L.summary(g, cost, X.trade_date.to_numpy(), TV.HALF, (), X.adr.to_numpy(), None); net = g - cost
    d = pd.to_datetime(X.trade_date).dt.strftime('%Y-%m-%d').to_numpy()
    return dict(n=len(X), mean=float(r['mean']), usd=usd(r['mean']), usd_per_contract=usd(r['mean'] / 2), p_one=float(r['p_one']), ci90_usd=[usd(c) for c in r['ci90']], halves=r['halves'],
                winners=round(float(np.mean(net > 0)), 3), win_usd=usd(net[net > 0].mean()) if (net > 0).any() else None, loss_usd=usd(net[net <= 0].mean()) if (net <= 0).any() else None,
                median_usd=usd(np.median(net)), without_best10_usd=usd(np.sort(net)[:-10].mean()) if len(net) > 30 else None, sd_usd=usd(net.std()),
                eras={e[0]: [usd(net[(d >= e[1]) & (d <= e[2])].mean()) if ((d >= e[1]) & (d <= e[2])).any() else None, int(((d >= e[1]) & (d <= e[2])).sum())] for e in FB.ERAS})


def shape(X):
    """The payoff shape of the plan, in multiples of the stop distance (R), money for two contracts at today's range before costs."""
    R = (X.plan / X.d).to_numpy(); rr = (X.run / X.d).to_numpy(); hit = (X.u1_why == 'target').to_numpy(); money = (X.plan / X.adr).to_numpy()
    cls = np.where((X.u1_why == 'stop').to_numpy(), 'full stop (both contracts)', np.where(~hit, 'never reached the target, out at the close',
          np.where(rr < 0.5, 'target, runner about flat', np.where(rr < 2.0, 'target, runner paid', 'target, runner ran (2x the stop or more)'))))
    out = {k: dict(share=round(float((cls == k).mean()), 3), usd=usd(money[cls == k].mean()), R=round(float(R[cls == k].mean()), 2)) for k in pd.unique(cls)}
    T = X[hit]
    return dict(classes=out, target_rate=round(float(hit.mean()), 3), stop_rate=round(float((X.u1_why == 'stop').mean()), 3), runner_exits={k: round(float((T.run_why == k).mean()), 3) for k in pd.unique(T.run_why)} if len(T) else {},
                runner_usd_when_target=usd((T.run / T.adr).mean()) if len(T) else None, runner_R_p50_p90_max=[round(float(v), 2) for v in np.quantile(T.run / T.d, [0.5, 0.9, 1.0])] if len(T) else None,
                minutes_held_median=float(X.held.median()), stop_usd_today=usd((X.d / X.adr).median()))


def stats(X):
    sets = {'5_contested': (X.view == TV.MAIN) & (X.arm == 'contested'), '5_fresh': (X.view == TV.MAIN) & (X.arm == 'fresh'), '5_yesterday': (X.view == TV.MAIN) & (X.arm == 'yesterday'),
            '5_all': X.view == TV.MAIN, '10_contested': (X.view == 10) & (X.arm == 'contested')}
    M = X[(X['size'] == MAIN_D) & sets['5_contested']]; r = one(M); mir = one(M, 'mirror'); dd = L.diff_boot((M.plan / M.adr).to_numpy(), M.trade_date.to_numpy(), (M.mirror / M.adr).to_numpy(), M.trade_date.to_numpy())
    r.update(holm_p=min(1.0, FAMILY_TESTS * r['p_one']), excess=float(dd[2]), excess_p=float(dd[0]), excess_usd=usd(dd[2]), mirror_usd=mir['usd'], mde_usd=usd(2.12 * (M.plan / M.adr).std() / np.sqrt(len(M))))
    r['verdict'] = L.verdict(r, ALPHA); res = dict(main=r, main_shape=shape(M), described={}, counts=dict(counted=1, described=0))
    for sname, m in sets.items():
        for size in SIZES:
            if size != MAIN_D and sname not in ('5_contested', '5_all'):
                continue
            A = X[(X['size'] == size) & m]
            if len(A) < TV.DESC_MIN:
                continue
            c = one(A); c.update(mirror_usd=one(A, 'mirror')['usd'], target_only_usd=one(A, 'target_only')['usd'], stop_only_usd=one(A, 'stop_only')['usd'], shape=shape(A))
            if size == MAIN_D and sname in ('5_contested', '5_all'):
                c['runner_variants_usd'] = {k: one(A, k)['usd'] for k in RUNNERS if k != 'plan'}
            res['described'][f'{sname}|{size}'] = c
    res['counts']['described'] = sum(4 + len(c.get('runner_variants_usd', {})) for c in res['described'].values()) - 1
    return res


def show(res):
    r = res['main']; print(f"MAIN (two contracts, stop {MAIN_D}): n {r['n']} | after costs {r['mean']:+.4f} ADR = ${r['usd']} a trade (${r['usd_per_contract']} a contract) | 90% ${r['ci90_usd']} | p {r['p_one']:.3f} Holm {r['holm_p']:.3f}"
                            f" | halves {[None if h is None else round(h, 4) for h in r['halves']]} | minus the same plan the other way ${r['excess_usd']} (p {r['excess_p']:.3f}; other way ${r['mirror_usd']}) | finds from ${r['mde_usd']} | {r['verdict']}")
    print('   winners', r['winners'], 'win $', r['win_usd'], 'loss $', r['loss_usd'], 'median $', r['median_usd'], 'without best 10 $', r['without_best10_usd'], 'eras', r['eras']); print('   shape', json.dumps(res['main_shape']))
    for k, c in res['described'].items():
        print(f"   {k}: n {c['n']} ${c['usd']} (p {c['p_one']:.3f}, 90% {c['ci90_usd']}) winners {c['winners']} win {c['win_usd']} loss {c['loss_usd']} | other way ${c['mirror_usd']} | both out at target ${c['target_only_usd']} | stop only ${c['stop_only_usd']}"
              f" | target rate {c['shape']['target_rate']} stop rate {c['shape']['stop_rate']} | stop today ${c['shape']['stop_usd_today']} a contract | halves {[None if h is None else round(h, 4) for h in c['halves']]} | runners {c.get('runner_variants_usd', '')}")
    print('counts', res['counts'])


def run():
    rp = os.path.join(OUT, 'managed_result.json'); assert not os.path.exists(rp), 'refused: this look is spent (managed_result.json exists)'
    lk = os.path.join(OUT, 'look_managed.txt'); assert not os.path.exists(lk), 'refused: a look was already logged for this test (look_managed.txt); outcomes are not read twice'
    Z = GS.cash(*TV.load_all()); Tr = pd.read_parquet(os.path.join(OUT, 'trades.parquet')); assert Tr.trade_date.max() <= pd.Timestamp(TV.HI) and Tr.trade_date.min() >= pd.Timestamp(TV.LO)
    look = L.log_look(dict(family='tpo_value_edge_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=1, label="row 365: the user's stop (ATR basis) + first target + runner (breakeven, stall, giveback) on row 364's entries",
                           script='scripts/edge_plan/tpo_value_edge_managed.py', prereg='docs/TPO_VALUE_EDGE_PREREG_20261207.md', claimSlug='tpo_value_edge_managed_20261207', ref='register row 365',
                           notes="same entries as look 1021 (saved trades); 1 counted test, the family's third (Holm x3 at 0.10); the same plan the other way as the baseline"))
    if look is None:
        sys.exit('look not logged (the ledger keeps one row per ref), nothing read')
    open(lk, 'w').write(str(look)); print('look', look); X = evaluate(Z, Tr); X.to_parquet(os.path.join(OUT, 'managed_trades.parquet')); res = stats(X); res['look'] = look
    json.dump(res, open(rp, 'w'), indent=1, default=str); show(res)


# ---------------------------------------------------------------- a second method (audit): raw prices, long and short written out, bar by bar
def _second(t_et, o, h, l, c, i, entry, d, long, trail=True, stall=STALL):
    sg = 1 if long else -1; adverse = (lambda k: l[k]) if long else (lambda k: h[k]); favor = (lambda k: h[k]) if long else (lambda k: l[k])
    past = lambda px, lv: (px <= lv) if long else (px >= lv); beyond = lambda px, lv: (px >= lv) if long else (px <= lv); better = lambda a, b: (a > b) if long else (a < b)
    stop, tg, n, k, phase, u1, best, last, lvl = entry - sg * d, entry + sg * int(T1 * d), len(o), i, 1, None, None, None, None
    while k < n:
        if t_et[k] >= GS.EXIT_ET:
            return ((o[k] - entry) * sg if u1 is None else u1) + (o[k] - entry) * sg
        if phase == 1:
            if k > i and past(o[k], stop):
                return 2 * (o[k] - entry) * sg
            if past(adverse(k), stop):
                return 2 * (stop - entry) * sg
            if beyond(favor(k), tg):
                u1, phase, best, last = (tg - entry) * sg, 2, favor(k), k; lvl = entry
                if trail and better(best - sg * d, lvl):
                    lvl = best - sg * d
                if past(adverse(k), lvl):
                    return u1 + (lvl - entry) * sg
        else:
            if stall and k - last > stall:
                return u1 + (o[k] - entry) * sg
            if past(o[k], lvl):
                return u1 + (o[k] - entry) * sg
            if past(adverse(k), lvl):
                return u1 + (lvl - entry) * sg
            if better(favor(k), best):
                best, last = favor(k), k
                if trail and better(best - sg * d, lvl):
                    lvl = best - sg * d
                    if past(adverse(k), lvl):
                        return u1 + (lvl - entry) * sg
        k += 1
    return ((c[n - 1] - entry) * sg if u1 is None else u1) + (c[n - 1] - entry) * sg


def audit_frame(Z, X, Tr):
    """Every scored row rebuilt by the second method on the raw (unmirrored) bars of its own day; returns the number of mismatches (in ticks, exact)."""
    td = Z.trade_date.to_numpy(); et, o, h, l, c = Z.et.to_numpy(), Z.open.to_numpy(), Z.high.to_numpy(), Z.low.to_numpy(), Z.close.to_numpy(); bad, n = 0, 0
    for r in X.itertuples():
        a = int(r.ie); b = a
        while b < len(td) and td[b] == td[a]:
            b += 1
        sl = slice(a, b); raw_entry = int(o[a]); assert raw_entry == r.entry * r.f, (r.trade_date, raw_entry, r.entry)
        for col, kw, lg in [('plan', RUNNERS['plan'], r.f == 1), ('mirror', RUNNERS['plan'], r.f != 1)] + ([(k, RUNNERS[k], r.f == 1) for k in RUNNERS if k != 'plan'] if r.size == MAIN_D else []):
            v = _second(et[sl], o[sl], h[sl], l[sl], c[sl], 0, raw_entry, int(r.d), lg, **kw); n += 1; bad += int(v != getattr(r, col))
    return bad, n


def audit():
    Z = GS.cash(*TV.load_all()); X = pd.read_parquet(os.path.join(OUT, 'managed_trades.parquet')); Tr = pd.read_parquet(os.path.join(OUT, 'trades.parquet'))
    bad, n = audit_frame(Z, X, Tr); json.dump(dict(rows=len(X), results_rebuilt=n, mismatches=bad), open(os.path.join(OUT, 'managed_audit.json'), 'w')); print('audit: results rebuilt', n, 'mismatches', bad)
    assert bad == 0


# ---------------------------------------------------------------- checks before the look (no market data)
def selftest():
    ok, A = [], lambda *v: np.array(v, dtype=np.int64)
    def chk(name, cond):
        ok.append(bool(cond)); print('ok  ' if cond else 'FAIL', name)
    def bars(spec, t0=600):
        o, h, l, c = (A(*[b[k] for b in spec]) for k in range(4)); n = len(spec); return o, h, l, c, np.arange(t0, t0 + n), np.zeros(n, dtype=np.int64)
    g = lambda m: (m['u1'], m['u1_why'], m['r'], m['r_why'])
    flat = lambda px, n: [(px, px + 1, px - 1, px)] * n
    o, h, l, c, et, td = bars([(1000, 1003, 998, 1001), (1001, 1002, 989, 990)]); chk('stop: both contracts at the stop', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (990, 'stop', 990, 'stop'))
    o, h, l, c, et, td = bars([(1000, 1003, 998, 1001), (985, 986, 980, 982)]); chk('stop: a bar that opens through it fills at its open', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (985, 'stop', 985, 'stop'))
    o, h, l, c, et, td = bars([(1000, 1011, 989, 1001)]); chk('a bar that touches stop and target = the stop', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (990, 'stop', 990, 'stop'))
    o, h, l, c, et, td = bars([(1000, 1004, 999, 1003), (1003, 1012, 1003, 1011), (1011, 1025, 1016, 1024), (1024, 1026, 1017, 1018), (1018, 1019, 1015, 1016)])
    chk('target, then the runner gives back the stop distance from its best (1026 -> 1016)', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (1010, 'target', 1016, 'giveback'))
    chk('  the same bars, no trail: the runner is still open, out at the last close', g(managed(o, h, l, c, et, td, 0, 1000, 10, trail=False, stall=0)) == (1010, 'target', 1016, 'time'))
    o, h, l, c, et, td = bars([(1000, 1004, 999, 1003), (1003, 1010, 1003, 1009), (1009, 1009, 999, 1000)]); chk('target touched exactly, then back to the entry: the runner is out at breakeven', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (1010, 'target', 1000, 'breakeven'))
    o, h, l, c, et, td = bars([(1000, 1004, 999, 1003), (1003, 1012, 1003, 1011)] + flat(1008, 31) + [(1007, 1008, 1006, 1007)])
    m = managed(o, h, l, c, et, td, 0, 1000, 10); chk('stall: 30 full bars with no new best, out at the open of the next bar', g(m) == (1010, 'target', 1008, 'stall') and m['qo'] == 32)
    chk('  the same bars with no stall rule: out at the last close', g(managed(o, h, l, c, et, td, 0, 1000, 10, stall=0)) == (1010, 'target', 1007, 'time'))
    o, h, l, c, et, td = bars([(1000, 1004, 999, 1003), (1003, 1012, 1003, 1011)] + flat(1008, 29) + [(1008, 1013, 1007, 1012)] + flat(1009, 5))
    chk('a new best on the 30th bar restarts the stall clock', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (1010, 'target', 1009, 'time'))
    o, h, l, c, et, td = bars([(1000, 1004, 999, 1003), (1004, 1013, 1004, 1012), (1001, 1001, 995, 996)]); chk('the runner gaps under its stop (1003): filled at the open', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (1010, 'target', 1001, 'giveback'))
    o, h, l, c, et, td = bars([(1000, 1004, 999, 1003), (1003, 1025, 1002, 1024)]); chk('a target bar that also trades down to the new stop: the runner is counted out there (against the trade)', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (1010, 'target', 1015, 'giveback'))
    o, h, l, c, et, td = bars([(1000, 1004, 999, 1003), (1003, 1005, 1001, 1004), (1004, 1006, 1002, 1005)], t0=957); chk('no target by 15:59: both out at the 15:59 open', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (1004, 'time', 1004, 'time'))
    o, h, l, c, et, td = bars([(1000, 1004, 999, 1003), (1003, 1012, 1003, 1011), (1011, 1013, 1009, 1012)], t0=957); chk('target, then 15:59: the runner out at the 15:59 open', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (1010, 'target', 1011, 'time'))
    o, h, l, c, et, td = bars([(1000, 1012, 999, 1011), (1011, 1014, 1009, 1013)]); chk('a target inside the entry bar: the bar also traded under the new stop, the runner is counted out there', g(managed(o, h, l, c, et, td, 0, 1000, 10)) == (1010, 'target', 1002, 'giveback'))
    o, h, l, c, et, td = bars([(1000, 1004, 999, 1003), (1003, 1012, 1003, 1011), (1011, 1025, 1016, 1024), (1024, 1026, 1017, 1018), (1018, 1019, 1015, 1016)])
    chk('a short arrives mirrored: sold at 1000 into the same rising bars, both contracts stopped at 1010', g(managed(-o, -l, -h, -c, et, td, 0, -1000, 10)) == (-1010, 'stop', -1010, 'stop'))
    chk('stop distance: a share of ADR20 rounded to a tick, at least one; a flat 25 points = 100 ticks', dist('adr', 0.15, 673) == 101 and dist('adr', 0.15, 2) == 1 and dist('ticks', 100, 5) == 100)
    for spec, d in (([(1000, 1004, 999, 1003), (1003, 1012, 1003, 1011), (1011, 1025, 1016, 1024), (1024, 1026, 1017, 1018), (1018, 1019, 1015, 1016)], 10), ([(1000, 1003, 998, 1001), (985, 986, 980, 982)], 10), ([(1000, 1004, 999, 1003), (1003, 1012, 1003, 1011)] + flat(1008, 31) + [(1007, 1008, 1006, 1007)], 10)):
        o, h, l, c, et, td = bars(spec)
        for kw in RUNNERS.values():
            m = managed(o, h, l, c, et, td, 0, 1000, d, **kw); chk('second method agrees (long)', _second(et, o, h, l, c, 0, 1000, d, True, **kw) == m['u1'] + m['r'] - 2000)
            m = managed(-o, -l, -h, -c, et, td, 0, -1000, d, **kw); chk('second method agrees (short)', _second(et, o, h, l, c, 0, 1000, d, False, **kw) == m['u1'] + m['r'] + 2000)
    print(f'{sum(ok)}/{len(ok)} self-test cases pass'); return all(ok)


def _fine(seed, n_days=300, sub=36):
    """A random walk whose one-minute highs / lows are the TRUE extremes of a finer one-tick walk (so no level is jumped inside a minute). No market data."""
    rng = np.random.default_rng(seed); px = 80000; parts = []
    for d in pd.bdate_range('2020-06-01', periods=n_days):
        idx = pd.date_range(pd.Timestamp(d - pd.Timedelta(days=1)).replace(hour=18, minute=0).tz_localize('America/New_York'), periods=1380, freq='min').tz_convert('UTC')
        path = px + np.cumsum(rng.integers(0, 2, 1380 * sub) * 2 - 1).astype(np.int64); P = path.reshape(1380, sub); o = np.r_[px, P[:-1, -1]]; c = P[:, -1]
        hi, lo = np.maximum(P.max(1), o), np.minimum(P.min(1), o); px = int(c[-1])
        parts.append(pd.DataFrame({'contract': 'SYN', 'open': o * 0.25, 'high': hi * 0.25, 'low': lo * 0.25, 'close': c * 0.25, 'trade_date': pd.Timestamp(d)}, index=idx))
    return L.frame(pd.concat(parts), 'NQ')


def null(lo, hi):
    """No-skill check: the whole path (events -> plan -> statistics -> second method) on exact random walks. Every arm should read about zero before costs."""
    XS, bad, n = [], 0, 0
    for seed in range(lo, hi):
        B = _fine(seed); Vv = pd.DataFrame({'ns': B.ns, 'vol': np.random.default_rng(seed).integers(50, 500, len(B)).astype(float)}); Tr, _, _, _, Z = TV.build(B, Vv); X = evaluate(Z, Tr, {**SIZES, **NULL_ONLY}); b, k = audit_frame(Z, X, Tr); bad += b; n += k
        X['seed'] = seed; XS.append(X)
    X = pd.concat(XS, ignore_index=True); print('seeds', hi - lo, 'rows', len(X), '| second method: results rebuilt', n, 'mismatches', bad)
    for size in {**SIZES, **NULL_ONLY}:
        A = X[(X['size'] == size) & (X.view == TV.MAIN)]; R = lambda col: (A[col] / A.d)
        per = A.assign(R=R('plan')).groupby('seed').R.mean(); line = f"{size}: n {len(A)} | plan mean {R('plan').mean():+.4f} R (se over seeds {per.std(ddof=1) / np.sqrt(len(per)):.4f}), sd {R('plan').std():.3f} R | other way {R('mirror').mean():+.4f}"
        line += f" | both out at target {R('target_only').mean():+.4f} | stop only {R('stop_only').mean():+.4f} | target rate {np.mean(A.u1_why == 'target'):.3f} | median d ticks {A.d.median():.0f}, share of ADR {(A.d / A.adr).median():.3f}"
        if size == MAIN_D:
            line += ' | runners ' + ', '.join(f"{k} {(A[k] / A.d).mean():+.4f}" for k in RUNNERS if k != 'plan')
        print(line)
    assert bad == 0


def dryrun():
    """The statistics and printing path on made-up bars: no market data, no look, nothing written to the results folder."""
    B = L.synthetic('NQ', n_days=900, seed=41, step=6.0); Vv = pd.DataFrame({'ns': B.ns, 'vol': np.random.default_rng(12).integers(50, 500, len(B)).astype(float)}); Tr, _, _, _, Z = TV.build(B, Vv)
    X = evaluate(Z, Tr); res = stats(X); show(res); bad, n = audit_frame(Z, X, Tr); assert bad == 0 and res['main']['verdict'] in ('PASSES THE RAW SCREEN', 'LEAN', 'NOT SHOWN')
    print('DRY RUN OK (made-up bars; the numbers above mean nothing); second method', n, 'results, 0 mismatches')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'selftest':
        sys.exit(0 if selftest() else 1)
    if st == 'null':
        null(int(sys.argv[2]), int(sys.argv[3]))
    else:
        {'run': run, 'audit': audit, 'dryrun': dryrun}[st]()
