"""Prereg amendment A22 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md; work plan step 3 of docs/STRATEGY_REVIEW_V31_ANSWER_20261111.md): the 1,750 explore tell entries
replayed with the entry moved to the per-second price after a measured live delay, the stop left at its planned price, four entry arms on the same signals (take all, drift
guard at four rolling-quantile levels, limit with allowance, pullback to the node). Dollars per SIGNAL (a skipped or unfilled signal scores 0).
Stages: test (synthetic unit tests) | count (no outcome) | run (one look, family fable_review_tell_delayed_entry_20261112).
Usage: ulimit -v 4500000; ./venv/bin/python3 scripts/fable_review_20261112/tell_delayed_entry.py <stage>"""
import os, sys, math
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PX = os.path.join(ROOT, 'scratch', 'persec_px_20261021'); OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); os.makedirs(OUT, exist_ok=True)
PAIRS = os.path.join(ROOT, 'scratch', 'unified_exit_lock_20261110', 'tell_pairs.csv'); LIVE = os.path.join(ROOT, 'scratch', 'fable_review_20261111', 'tell_exec.csv')
ORIGIN = 21600.0; SEED = 20261112; WIN = 200; QS = (0.90, 0.95, 0.975, 0.99); QL = 0.90; W_SEC = 3; KBARS = 10; TICK = 0.25; DRAWS = 10000


# ---------------------------------------------------------------- pure helpers (unit-tested)
def px_at(sec, last, t):
    """Per-second last price at the last second <= t (t and sec in seconds since midnight); nan before the first second."""
    k = int(np.searchsorted(sec, math.floor(t), side='right')) - 1
    return float(last[k]) if k >= 0 else float('nan')

def bar_of(end, ei, t):
    """First bar j >= ei whose end is at or after t (the bar that contains second t); the last bar if none."""
    j = int(np.searchsorted(end, t, side='left'))
    return min(max(j, ei), len(end) - 1)

def guard_skip(hist, r, q, win=WIN):
    """Skip when r is above the q-quantile of the previous `win` values; never while fewer than `win` exist."""
    return len(hist) >= win and r > float(np.quantile(np.asarray(hist[-win:]), q))

def limit_fill(sec, last, t_sub, limit, d, w=W_SEC, slip=TICK):
    """First second in [t_sub, t_sub + w] whose price + d x slip is at or better than the limit: (fill price, second) or None."""
    for t in range(math.floor(t_sub), math.floor(t_sub + w) + 1):
        p = px_at(sec, last, max(t, t_sub))
        if not np.isnan(p) and d * (p + d * slip - limit) <= 0: return p + d * slip, float(max(t, t_sub))
    return None

def pullback_fill(h, l, jb, k, limit, d, tick=TICK):
    """First bar in [jb, jb + k) trading a tick beyond the resting limit: that bar index, or None."""
    for j in range(jb, min(jb + k, len(h))):
        if (d == 1 and l[j] <= limit - tick) or (d == -1 and h[j] >= limit + tick): return j
    return None

def live_stop(fill, planned, d, risk):
    """Live reconciliation rule: the planned stop, unless the fill is at or beyond it; then the planned risk distance from the real fill."""
    return planned if d * (fill - planned) > 0 else fill - d * risk

def cvar1(v):
    """Mean of the worst 1 percent of per-signal results."""
    k = max(1, int(math.ceil(0.01 * len(v)))); return float(np.sort(v)[:k].mean())


def run_tests():
    sec = np.array([100., 101., 102., 105.]); last = np.array([10., 11., 12., 15.])
    assert px_at(sec, last, 99.5) != px_at(sec, last, 99.5)                      # nan before the first second
    assert px_at(sec, last, 101.9) == 11. and px_at(sec, last, 104.) == 12. and px_at(sec, last, 105.) == 15.
    end = np.array([10., 20., 30., 40.])
    assert bar_of(end, 1, 15.) == 1 and bar_of(end, 1, 20.) == 1 and bar_of(end, 1, 20.5) == 2 and bar_of(end, 0, 99.) == 3 and bar_of(end, 2, 5.) == 2
    h = list(range(300)); assert not guard_skip(h[:199], 1e9, 0.9) and guard_skip(h, 1e9, 0.9) and not guard_skip(h, 100., 0.9)
    assert guard_skip(h, 280., 0.9) and not guard_skip(h, 279., 0.9)             # quantile over the LAST 200 values (100..299): 0.9 quantile = 279.1
    s2 = np.arange(0., 10.); p2 = np.array([10., 10., 10., 12., 11., 9., 9., 9., 9., 9.])
    assert limit_fill(s2, p2, 3.0, 11.0, 1) == (9.25, 5.0)                          # long: 12.25, 11.25, then 9.25 at second 5 (inside 3..6)
    assert limit_fill(s2, p2, 3.0, 11.0, 1, w=1) is None                            # seconds 3..4 only
    f = limit_fill(s2, p2, 3.0, 11.25, 1, w=3); assert f == (11.25, 4.0), f
    f = limit_fill(s2, p2, 3.0, 9.0, -1, w=3); assert f == (11.75, 3.0), f          # short: 12 - 0.25 >= 9 -> fills at once
    hh = np.array([5., 5., 5., 5.]); ll = np.array([4., 3.5, 2.5, 1.])
    assert pullback_fill(hh, ll, 0, 10, 2.75, 1) == 2 and pullback_fill(hh, ll, 0, 2, 2.75, 1) is None and pullback_fill(hh, ll, 0, 10, 4.75, -1) == 0
    assert live_stop(100., 95., 1, 5.) == 95. and live_stop(94., 95., 1, 5.) == 89. and live_stop(95., 95., 1, 5.) == 90. and live_stop(100., 105., -1, 5.) == 105. and live_stop(106., 105., -1, 5.) == 111.
    assert cvar1(np.arange(200.)) == 0.5 and cvar1(np.arange(50.)) == 0.0
    print('unit tests: all pass')


def count():
    T = pd.read_csv(PAIRS); assert T.date.max() <= '2025-05-16'
    have = T.date.map(lambda d: os.path.exists(os.path.join(PX, d + '.tsv')))
    L = pd.read_csv(LIVE); L = L[L.order_type == 'MARKET']
    print(f'explore tell entries {len(T)} on {T.date.nunique()} days; with a per-second file {int(have.sum())} on {T[have].date.nunique()} days; '
          f'signals after the first {WIN} (guard and limit can act): {max(0, int(have.sum()) - WIN)}; live delay rows {len(L)}; sides long {int((T.dir == 1).sum())} short {int((T.dir == -1).sum())}')


# ---------------------------------------------------------------- the replay
def replay():
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'tell_context', 'research_20261103'))
    import tell_replay_lib as TRL
    from watcher_stop_lib import run_dyn
    T = TRL.T; SLIP = T.SLIP; assert SLIP == TICK
    L = pd.read_csv(LIVE); L = L[L.order_type == 'MARKET'].copy()
    for c in ('fired_at', 'submitted_at', 'fill_et'): L[c] = pd.to_datetime(L[c])
    DS = (L.submitted_at - L.fired_at).dt.total_seconds().values; DF = np.maximum((L.fill_et - L.fired_at).dt.total_seconds().values, DS); assert len(DS) == 49
    H = dict(r=[], miss=[]); cache = {}; prob = dict(parity=0, override=0, nopx=0)
    TP = pd.read_csv(PAIRS); KEEP = set(zip(TP.date, TP.sig.astype(int)))                      # the 1,750 entries of A22 (the stored pairs file; replay_rows also yields 10 rows without a 20-session range)
    def persec(date):
        if date not in cache:
            cache.clear(); fp = os.path.join(PX, date + '.tsv')
            cache[date] = np.loadtxt(fp, usecols=(0, 5)) if os.path.exists(fp) else None
        return cache[date]
    def extra(S, allb, sig, trd, ctxf):
        if (trd['date'], int(sig)) not in KEEP: return dict(has_px=False)
        ctx = S['_ctx']; d = int(trd['dir']); ei = int(trd['ei']); risk = float(trd['risk']); date = trd['date']; o, h, l, end, start = S['o'], S['h'], S['l'], S['end'], S['start']; n = len(end)
        end_i = float(end[sig]); run = lambda dd, **kw: run_dyn(ctx, T.Prof(ctx), ei, dd, risk, end_i, **kw)[0]
        base = run(d); model = float(o[ei]) + d * SLIP; planned = model - d * risk
        if abs(base['net'] - float(trd['net'])) > 0.01: prob['parity'] += 1
        chk = run(d, entry_px=model, stop_px=planned, start_j=ei)
        if abs(chk['net'] - base['net']) > 1e-9: prob['override'] += 1
        a = persec(date)
        if a is None: prob['nopx'] += 1; return dict(has_px=False)
        sec, last = a[:, 0], a[:, 1]; k = int(np.random.default_rng([SEED, int(date.replace('-', '')), sig]).integers(len(DS))); ds, df = float(DS[k]), float(DF[k])
        tf, ts = end_i + df, end_i + ds; pf, ps = px_at(sec, last, tf - ORIGIN), px_at(sec, last, ts - ORIGIN)
        if np.isnan(pf) or np.isnan(ps): prob['nopx'] += 1; return dict(has_px=False)
        out = dict(has_px=True, risk=risk, base_net=base['net'], ds=ds, df=df, model=model)
        # A: take all
        fa = pf + d * SLIP; ja = bar_of(end, ei, tf); A = run(d, entry_px=fa, stop_px=live_stop(fa, planned, d, risk), start_j=ja)
        miss = d * (fa - model); r = d * (ps + d * SLIP - planned) / risk
        out.update(A_net=A['net'], A_why=A['reason'], A_broke=A['broke'], A_exit_sec=float(end[A['xj']]), miss=miss, r=r)
        # G_q: drift guard (decision only; a kept signal scores as A)
        for q in QS: out[f'G{int(q * 1000)}_skip'] = guard_skip(H['r'], r, q)
        # L: limit with allowance
        if len(H['miss']) >= WIN:
            lim = model + d * float(np.quantile(np.abs(np.asarray(H['miss'][-WIN:])), QL)); f = limit_fill(sec, last, ts - ORIGIN, lim, d)
            if f is None: out.update(L_filled=False, L_net=0.0, L_lim=lim)
            else:
                jl = bar_of(end, ei, f[1] + ORIGIN); Lr = run(d, entry_px=f[0], stop_px=live_stop(f[0], planned, d, risk), start_j=jl); out.update(L_filled=True, L_net=Lr['net'], L_lim=lim)
        else: out.update(L_filled=True, L_net=A['net'], L_lim=np.nan)
        # P: pullback to the nearest node on the stop side, valid KBARS bars
        left = T.left_nodes(ctx, T.Prof(ctx).upto(sig), sig, d); ns = sorted(left, key=lambda x: -x[1] if d == 1 else x[0]); jb = bar_of(end, ei, ts)
        if not ns: out.update(P_node=False, P_filled=False, P_net=0.0)
        else:
            lim = ns[0][1] * TICK if d == 1 else ns[0][0] * TICK
            if d * (ps + d * SLIP - lim) <= 0: fp, jp = ps + d * SLIP, jb
            else:
                jp = pullback_fill(h, l, jb, KBARS, lim, d); fp = lim
            if jp is None: out.update(P_node=True, P_filled=False, P_net=0.0, P_lim=lim)
            else:
                Pr = run(d, entry_px=fp, stop_px=live_stop(fp, planned, d, risk), start_j=jp); out.update(P_node=True, P_filled=True, P_net=Pr['net'], P_lim=lim)
        # descriptive: the direction-flipped twin at the same fill second
        dF = -d; mf = float(o[ei]) + dF * SLIP; pl_f = mf - dF * risk; ff = pf + dF * SLIP; Fr = run(dF, entry_px=ff, stop_px=live_stop(ff, pl_f, dF, risk), start_j=ja)
        out.update(F_net=Fr['net'], F_broke=Fr['broke'])
        H['r'].append(r); H['miss'].append(miss)
        return out
    R, bad = TRL.replay_rows(extra)
    print(f'replay: {len(R)} rows, {bad} fires the shadow books could not rebuild; parity problems: default vs stored {prob["parity"]}, override path vs default {prob["override"]}; no per-second price {prob["nopx"]}')
    assert prob['parity'] == 0 and prob['override'] == 0, 'parity failed: abort before any result'
    R = R[R.has_px == True].copy(); R.to_csv(os.path.join(OUT, 'tell_delayed_events.csv'), index=False); return R


# ---------------------------------------------------------------- analysis (day-block bootstrap)
class Boot:
    def __init__(self, dates, seed=SEED):
        self.ud = np.array(sorted(set(dates))); self.k = np.searchsorted(self.ud, np.asarray(dates)); self.pick = np.random.default_rng(seed).integers(0, len(self.ud), (DRAWS, len(self.ud)))
        self.cnt = np.bincount(self.k, minlength=len(self.ud)).astype(float)
    def means(self, v):
        s = np.bincount(self.k, weights=np.asarray(v, float), minlength=len(self.ud)); return s[self.pick].sum(1) / self.cnt[self.pick].sum(1)

def summarize(R):
    B = Boot(R.date.values); A = R.A_net.values; N = len(R); ud = sorted(R.date.unique()); half = R.date.values < ud[len(ud) // 2]
    cvA = cvar1(A)
    def line(name, v, null=0.0):
        dlt = v - A; m = B.means(dlt); lo, hi = np.percentile(m, [5, 95]); se = m.std(); p = float((m <= null).mean())
        print(f'  {name:14s} per signal {v.mean():+8.2f} | minus A {dlt.mean():+7.2f} [{lo:+.2f}, {hi:+.2f}] p(<= {null:+.0f}) {p:.4f} | halves {dlt[half].mean():+.2f} / {dlt[~half].mean():+.2f} | MDE {2.12 * se:.2f} | worst 1% mean {cvar1(v):+8.2f} (A {cvA:+.2f}, cut {1 - cvar1(v) / cvA:+.1%})')
        return dlt.mean(), p, lo
    mA = B.means(A); print(f'signals {N} on {R.date.nunique()} days | A take all at the delayed fill {A.mean():+.2f} [{np.percentile(mA, 5):+.2f}, {np.percentile(mA, 95):+.2f}] dollars per signal | stored model {R.base_net.mean():+.2f} | worst 1% mean of A {cvA:+.2f}')
    print(f'A fills: median miss {R.miss.median():+.2f} pt, 99th pct {R.miss.quantile(0.99):+.2f}; risk inflation r median {R.r.median():.3f}, 99th pct {R.r.quantile(0.99):.3f}; fills at or beyond the planned stop {int((R.r <= 0).sum())}')
    print('\nT16a drift guard, all four levels (a skipped signal scores 0):')
    G = {}
    for q in QS:
        sk = R[f'G{int(q * 1000)}_skip'].values.astype(bool); v = np.where(sk, 0.0, A); print(f'  q {q}: skipped {int(sk.sum())} (of them A lost {int((A[sk] < 0).sum())}, mean A of skipped {A[sk].mean() if sk.any() else float("nan"):+.2f})')
        G[q] = (v, line(f'G q={q}', v, -1.0))
    ok = [q for q in QS if G[q][1][0] >= -1.0]; qs = max(ok, key=lambda q: -cvar1(G[q][0])) if ok else max(QS, key=lambda q: G[q][1][0])
    vG = G[qs][0]; dG, pG, _ = G[qs][1]; keptG = (1 - cvar1(vG) / cvA >= 0.25) and dG >= -1.0
    print(f'  chosen level (A22 rule): q {qs}; KEPT by the rule: {keptG}')
    print('\nT16b limit with allowance:'); vL = R.L_net.values; dL, pL, _ = line('L', vL, -1.0); keptL = (1 - cvar1(vL) / cvA >= 0.25) and dL >= -1.0
    act = R.L_lim.notna().values; print(f'  limit acted on {int(act.sum())} signals, filled {int(R.L_filled[act].sum())} ({R.L_filled[act].mean():.1%}); KEPT by the rule: {keptL}')
    print('\nT16c pullback to the node:'); vP = R.P_net.values; dP, pP, loP = line('P', vP, 0.0)
    br = R.A_broke.values.astype(bool); fr_b, fr_r = R.P_filled[br].mean(), R.P_filled[~br].mean(); keptP = dP >= 5.0 and loP > 0 and fr_b / fr_r >= 0.8
    print(f'  node found {int(R.P_node.sum())}, filled {int(R.P_filled.sum())}; fill rate among range-breakers {fr_b:.3f} (N {int(br.sum())}) vs rest {fr_r:.3f} -> ratio {fr_b / fr_r:.3f}; KEPT (shadow arm) by the rule: {keptP}')
    ps = np.array([pG, pL, pP]); o = np.argsort(ps); hol = np.empty(3); run_max = 0.0
    for r_, i in enumerate(o): run_max = max(run_max, min(1.0, ps[i] * (3 - r_))); hol[i] = run_max
    print(f'\nHolm over T16a-c: raw {ps.round(4).tolist()} adjusted {hol.round(4).tolist()} (0.10)')
    print('\nDESCRIPTIVE, uncounted')
    m = B.means(A - R.F_net.values); print(f'  (1) tell vs flipped twin at the same fill second: broke {R.A_broke.mean():.4f} vs {R.F_broke.mean():.4f}; per signal {A.mean():+.2f} vs {R.F_net.mean():+.2f}; difference {(A - R.F_net.values).mean():+.2f} [{np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}]')
    al = np.zeros(N, bool); Rs = R.reset_index(drop=True)
    for (dt, dr), g in Rs.groupby(['date', 'dir']):
        for i in g.index: al[i] = bool(((g.end_sec < Rs.end_sec[i]) & (g.A_exit_sec <= Rs.end_sec[i]) & (g.A_net < 0)).any())
    print(f'  (2) same-side after an earlier same-side loss that day: {A[al].mean():+.2f} (N {int(al.sum())}, {Rs.date[al].nunique()} days) vs no earlier same-side loss {A[~al].mean():+.2f} (N {int((~al).sum())})')
    m = B.means(A - R.base_net.values); print(f'  (3) cost of the delay, A minus the stored model result: {(A - R.base_net.values).mean():+.2f} [{np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] dollars per signal')
    print(f'  exit reasons of A: {Rs.A_why.value_counts().to_dict()}')
    print(f'\nFROZEN for work plan step 2: guard quantile level {qs} over the previous {WIN} entries of risk inflation r (seed history = these explore entries at the live delays)')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': run_tests()
    elif st == 'count': run_tests(); count()
    elif st == 'run': run_tests(); summarize(replay())
    else: raise SystemExit('stage: test | count | run')
