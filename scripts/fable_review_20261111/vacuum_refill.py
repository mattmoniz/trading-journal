"""S4: prereg amendments A18 (3 counted tests T14, family fable_review_vacuum_refill_20261111, Holm 0.10) and A18b (descriptive) of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md.
Real-depth sessions 2026-06-15 .. 2026-10-09 (scripts/vacuum_sim/depth_sessions.py; a later date is refused). Liquidity pull locked fires (unified_exit_lock.session_onsets, onsets computed from
roc/zroc/tr only, before any depth value). Ratio = real_ratio(F, bid_all + ask_all); z = distance from its own 50-bar mean. ELEVATED z[a] > 0, LOW z[a] <= 0, THIN z[a] > Fm.Z_RATIO.
Arms (points, cost 2.0, stop handling of sim_vac): H30 live; REFILL30 exit at open of b+1, b = first bar in ei..last-1 with z <= 0, else H30; REFILLHOLD b in ei..flat-1, else the close of the flat bar.
Written 2026-11-12 by Claude (the user runs no Sonnet for it any more). Stages: test | count (no outcome) | run (one look).
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261111/vacuum_refill.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); VS = os.path.join(HERE, '..', 'vacuum_sim'); sys.path.insert(0, VS)
import features as Fm
import level_state as LS
OUT = os.path.join(HERE, '..', '..', 'scratch', 'fable_review_20261111'); SEED = 2026111118; DRAWS = 10000; FORWARD = '2026-10-12'
OPEN_RTH, RTH_TAIL = 56100.0, 600.0
KINDS = ('ALL', 'SIDE', 'TOP10', 'TOP5')


# ---------------------------------------------------------------- pure helpers (unit-tested)
def first_refill(z, lo, hi):
    """First index b in [lo, hi] with z[b] <= 0 (NaN is not a refill); None if none."""
    if hi < lo: return None
    seg = np.asarray(z[lo:hi + 1], float); m = np.where(np.isfinite(seg) & (seg <= 0))[0]
    return int(lo + m[0]) if len(m) else None

def rth_window(en, n0, close):
    en = np.asarray(en, float); return (np.arange(len(en)) >= n0) & (en >= OPEN_RTH) & (en <= close - RTH_TAIL)

def level_state(ratio, en, n0, close, prior):
    """A18b: REL = ratio / its hourly reference over the prior depth sessions (RTH window bars); returns (rel over the whole array, NaN outside the window), or None with fewer than K_PRIOR priors."""
    if len(prior) < Fm.K_PRIOR: return None
    w = rth_window(en, n0, close); rel = np.full(len(en), np.nan)
    rel[w] = LS.rel_level(np.asarray(ratio, float)[w], Fm.hour_et(np.asarray(en, float)[w]), LS.hour_ref(prior[-Fm.K_PRIOR:]))
    return rel

def day_low_share(rel, en, n0, close, a):
    """Share of the session's RTH-window bars up to and including a whose REL is below 1 (among bars with a finite REL); NaN if none."""
    w = rth_window(en, n0, close) & (np.arange(len(en)) <= a) & np.isfinite(rel)
    return float(np.mean(rel[w] < 1)) if w.any() else float('nan')

def one_at_a_time(rows):
    """rows = list of (a, xbar, net) in time order for ONE session and track; keeps a fire only when no earlier kept trade is still open at its signal bar."""
    keep = []; busy_to = -1
    for a, xb, net in rows:
        if a < busy_to: continue
        keep.append(net); busy_to = xb
    return keep

def run_tests():
    z = np.array([1., 2., np.nan, 0.5, -0.1, 3.])
    assert first_refill(z, 0, 5) == 4 and first_refill(z, 0, 3) is None and first_refill(z, 5, 5) is None and first_refill(z, 4, 4) == 4 and first_refill(z, 3, 2) is None
    en = np.array([56200., 57000., 56000., 56200., 60000., 78700., 78700.]); w = rth_window(en, 2, 79200.)
    assert w.tolist() == [False, False, False, True, True, False, False]                     # two-session array: bars before n0 never count even with an RTH time
    prior = [(np.array([9, 9, 10]), np.array([1., 3., 4.]))] * Fm.K_PRIOR                       # hour 9 median 2, hour 10 median 4
    assert level_state(np.ones(7), en, 2, 79200., prior[:-1]) is None
    en2 = np.array([56200., 57000., 56000., 56200., 57600., 78700., 78700.])                     # bar 3 = 09:36 (hour 9), bar 4 = 10:00 (hour 10)
    rel = level_state(np.array([9, 9, 9, 1., 8., 9, 9]), en2, 2, 79200., prior)
    assert np.isnan(rel[0]) and abs(rel[3] - 0.5) < 1e-12 and abs(rel[4] - 2.0) < 1e-12 and np.isnan(rel[5])
    assert day_low_share(rel, en2, 2, 79200., 3) == 1.0 and day_low_share(rel, en2, 2, 79200., 4) == 0.5 and np.isnan(day_low_share(rel, en2, 2, 79200., 1))
    assert one_at_a_time([(10, 40, 1.), (20, 30, 2.), (40, 50, 3.), (45, 60, 4.)]) == [1., 3.]   # a fire AT the exit bar is allowed (the position closed at that bar's open)
    r = subprocess.run([sys.executable, os.path.join(VS, 'unified_exit_lock.py'), 'test'], capture_output=True, text=True)
    assert r.returncode == 0 and 'ALL PASS' in r.stdout, r.stdout[-500:] + r.stderr[-500:]
    print('unit tests: all pass (vacuum_refill helpers + unified_exit_lock incl. the sim_exit_at tests)')


# ---------------------------------------------------------------- one pass over the depth sessions
def collect(with_outcomes):
    import depth_sessions as DS
    import unified_exit_lock as U
    recs = []; used = []; skipped = []; prior = []
    for X in DS.depth_sessions():
        d = X['date']; assert d < FORWARD, f'refused: {d} is in the forward window'
        if 'skip' in X: skipped.append((d, X['skip'])); continue
        P, n0, F, close, cont = X['P'], X['n0'], X['F'], X['close'], X['cont']
        onsets = list(U.session_onsets(d, P, n0, F, close))                                  # BEFORE any real-depth value is computed (reads roc / zroc / tr only)
        zz = {}
        for k in ('ALL', 'TOP10', 'TOP5', 'BID', 'ASK'):
            rr = DS.ratio_z(F, cont, k)
            if rr is not None: zz[k] = rr
        if 'ALL' not in zz: skipped.append((d, 'real_ratio (ALL) has fewer than 100 valid depth bars')); continue
        used.append(d); en = P['en']; rel = level_state(zz['ALL'][0], en, n0, close, prior)
        for e in onsets:
            a, s, ei, last, flat, sd = e['a'], e['s'], e['ei'], e['last'], e['flat'], e['sd']; tr = e['pop'][2:]
            r = dict(date=d, track=tr, a=a, s=s, ei=ei, last=last, flat=flat, en_a=float(en[a]))
            if rel is not None and tr == 'RTH': r.update(lowlvl=bool(rel[a] < 1) if np.isfinite(rel[a]) else np.nan, daylow=day_low_share(rel, en, n0, close, a) >= 0.5, lvl_ok=bool(np.isfinite(rel[a])))
            else: r.update(lowlvl=np.nan, daylow=np.nan, lvl_ok=False)
            for k in KINDS:
                kk = ('ASK' if s == 1 else 'BID') if k == 'SIDE' else k
                if kk not in zz: r[f'{k}_z'] = np.nan; continue
                z = zz[kk][1]; r[f'{k}_z'] = float(z[a]) if np.isfinite(z[a]) else np.nan
                if not with_outcomes or not np.isfinite(z[a]): continue
                o, h, l, c = P['o'], P['h'], P['l'], P['c']
                for sg, tag in ((s, ''), (-s, 'F')):                                          # the fire and its flipped-side placebo
                    hv = U.sim_exit_at(o, h, l, c, ei, last, sg, sd, None, with_bar=True); r[f'{k}_H30{tag}'] = hv[0]; r[f'{k}_H30{tag}_x'] = hv[3]; r[f'{k}_H30{tag}_min'] = (float(en[hv[3]]) - float(en[a])) / 60.0; r[f'{k}_H30{tag}_why'] = 'stop' if hv[1] else ('flat' if last == flat else 'clock')
                    if k == 'ALL' and tag == '':
                        pv = U.sim_vac(o, h, l, c, ei, last, s, sd, None); r['parity'] = abs(pv[0] - hv[0])
                    b = first_refill(z, ei, last - 1); x = U.sim_exit_at(o, h, l, c, ei, last, sg, sd, b, with_bar=True) if b is not None else hv
                    r[f'{k}_R30{tag}'] = x[0]; r[f'{k}_R30{tag}_x'] = x[3]; r[f'{k}_R30{tag}_min'] = (float(en[x[3]]) - float(en[a])) / 60.0; r[f'{k}_R30{tag}_why'] = 'stop' if x[1] else ('refill' if (b is not None and x[2]) else r[f'{k}_H30{tag}_why'])
                    b2 = first_refill(z, ei, flat - 1); y = U.sim_exit_at(o, h, l, c, ei, flat, sg, sd, b2, with_bar=True)
                    r[f'{k}_RH{tag}'] = y[0]; r[f'{k}_RH{tag}_x'] = y[3]; r[f'{k}_RH{tag}_min'] = (float(en[y[3]]) - float(en[a])) / 60.0; r[f'{k}_RH{tag}_why'] = 'stop' if y[1] else ('refill' if (b2 is not None and y[2]) else 'flat')
            recs.append(r)
        w = rth_window(en, n0, close); prior.append((Fm.hour_et(np.asarray(en, float)[w]), np.asarray(zz['ALL'][0], float)[w]))
        del X, P, F, cont, zz
    return pd.DataFrame(recs), used, skipped


# ---------------------------------------------------------------- analysis
class Boot:
    """Day-block bootstrap over the days of one population (seed fixed); means of a value over resampled days, optionally inside a group mask."""
    def __init__(self, dates, seed=SEED):
        self.ud = np.array(sorted(set(dates))); self.k = np.searchsorted(self.ud, np.asarray(dates)); self.pick = np.random.default_rng(seed).integers(0, len(self.ud), (DRAWS, len(self.ud)))
    def means(self, v, m=None):
        m = np.ones(len(v), bool) if m is None else np.asarray(m, bool); v = np.where(m, np.asarray(v, float), 0.0)
        s = np.bincount(self.k, weights=v, minlength=len(self.ud)); n = np.bincount(self.k, weights=m.astype(float), minlength=len(self.ud))
        with np.errstate(invalid='ignore', divide='ignore'): return s[self.pick].sum(1) / n[self.pick].sum(1)

def stat(D, v, m=None, other=None, label=''):
    """Paired mean of v (or difference of group means v[m] - v[other]); interval, one-sided p (<= 0), halves, MDE, without the 5 best days."""
    B = Boot(D.date.values); ud = sorted(D.date.unique()); h1 = D.date.values < ud[len(ud) // 2]; v = np.asarray(v, float)
    def pt(sel):
        if other is None: mm = (m if m is not None else np.ones(len(v), bool)) & sel; return v[mm].mean() if mm.any() else np.nan
        a_ = m & sel; b_ = other & sel; return (v[a_].mean() if a_.any() else np.nan) - (v[b_].mean() if b_.any() else np.nan)
    allm = np.ones(len(v), bool); est = pt(allm)
    bm = B.means(v, m) if other is None else B.means(v, m) - B.means(v, other); bm = bm[np.isfinite(bm)]
    lo, hi = np.percentile(bm, [5, 95]); p = float((bm <= 0).mean()); se = bm.std()
    mm = (m if m is not None else allm) if other is None else (m | other)
    dsum = pd.Series(np.where(mm, v, 0.0)).groupby(D.date.values).sum().sort_values(ascending=False); top5 = set(dsum.index[:5]); keep = ~D.date.isin(top5).values
    nb = pt(keep)
    print(f'  {label:44s} {est:+7.2f} pt [{lo:+.2f}, {hi:+.2f}] p {p:.4f} | halves {pt(h1):+.2f} / {pt(~h1):+.2f} | MDE {2.12 * se:.2f} | without 5 best days {nb:+.2f}')
    return dict(est=est, p=p, h=(pt(h1), pt(~h1)), nb=nb)

def holm(ps):
    o = np.argsort(ps); adj = np.empty(len(ps)); mx = 0.0
    for r_, i in enumerate(o): mx = max(mx, min(1.0, ps[i] * (len(ps) - r_))); adj[i] = mx
    return adj

def describe_arm(D, k, arm, m, label):
    v = D[f'{k}_{arm}'].values[m]; why = D[f'{k}_{arm}_why'].values[m]; x = (D[f'{k}_{arm}_x'].values[m] - D.a.values[m]); mins = D[f'{k}_{arm}_min'].values[m]
    sh = {w: f'{np.mean(why == w):.2f}' for w in ('refill', 'clock', 'stop', 'flat') if np.mean(why == w) > 0}
    print(f'    {label:10s} N {m.sum():4d} mean {v.mean():+7.2f} pt  win share {np.mean(v > 0):.2f}  worst {v.min():+8.2f}  hold bars median {np.median(x):.0f} (mean {x.mean():.1f})  minutes median {np.median(mins):.1f}  exits {sh}')

def three(D, k, title, counted=False):
    z = D[f'{k}_z'].values; ok = np.isfinite(z); E = D[ok].reset_index(drop=True); el = E[f'{k}_z'].values > 0
    print(f'\n{title}: fires with a valid z {ok.sum()} on {E.date.nunique()} days; ELEVATED {el.sum()} ({E.date[el].nunique()} days), LOW {(~el).sum()} ({E.date[~el].nunique()} days)')
    if len(E) < 10 or el.sum() < 5 or (~el).sum() < 5: print('  too few fires for the three numbers'); return None
    r1 = stat(E, E[f'{k}_H30'].values, el, ~el, '(1) VETO: H30 ELEVATED minus LOW')
    r2 = stat(E, E[f'{k}_R30'].values - E[f'{k}_H30'].values, el, None, '(2) REFILL30 minus H30, ELEVATED, paired')
    r3 = stat(E, E[f'{k}_RH'].values - E[f'{k}_H30'].values, el, None, '(3) REFILLHOLD minus H30, ELEVATED, paired')
    print(f'    means: H30 ELEVATED {E[f"{k}_H30"][el].mean():+.2f}, LOW {E[f"{k}_H30"][~el].mean():+.2f}; REFILL30 ELEVATED {E[f"{k}_R30"][el].mean():+.2f}; REFILLHOLD ELEVATED {E[f"{k}_RH"][el].mean():+.2f}')
    return r1, r2, r3, E, el

def report(D, used, skipped):
    print(f'sessions used {len(used)}: {used[0]} .. {used[-1]}; skipped {len(skipped)}: ' + '; '.join(f'{d} [{r}]' for d, r in skipped))
    par = D['parity'].dropna(); print(f'PARITY sim_exit_at(exit_bar=None) vs sim_vac on {len(par)} fires: largest difference {par.max():.2e}')
    assert len(par) and par.max() <= 1e-9, 'parity failed: abort before any group result'
    R = D[D.track == 'RTH'].reset_index(drop=True); G = D[D.track == 'GBX'].reset_index(drop=True)
    res = three(R, 'ALL', 'COUNTED T14 (RTH, ALL book levels)', True)
    if res is None: return
    r1, r2, r3, E, el = res; adj = holm(np.array([r1['p'], r2['p'], r3['p']]))
    lead = [adj[0] < 0.10 and min(r1['h']) > 0, adj[1] < 0.10 and min(r2['h']) > 0, adj[2] < 0.10 and min(r3['h']) > 0 and r3['nb'] > 0]
    print(f'  Holm-adjusted p: {adj.round(4).tolist()} (0.10); LEAD by the A18 rule: veto {lead[0]}, refill30 {lead[1]}, refillhold {lead[2]}')
    print('\nDESCRIPTIVE (not tests)')
    th = E.ALL_z.values > Fm.Z_RATIO; stat(E, E.ALL_H30.values, th, ~th, f'THIN (z > {Fm.Z_RATIO}) minus the rest, H30 (N {th.sum()})')
    stat(E, E.ALL_R30F.values - E.ALL_H30F.values, el, None, 'placebo: flipped side REFILL30 minus H30'); stat(E, E.ALL_RHF.values - E.ALL_H30F.values, el, None, 'placebo: flipped side REFILLHOLD minus H30')
    print('  per arm on the ELEVATED fires:')
    for arm in ('H30', 'R30', 'RH'): describe_arm(E, 'ALL', arm, el, arm)
    for sd_, nm in ((1, 'long'), (-1, 'short')):
        m = el & (E.s.values == sd_)
        if m.sum(): print(f'    {nm}: N {m.sum()} H30 {E.ALL_H30[m].mean():+.2f} REFILL30-H30 {(E.ALL_R30 - E.ALL_H30)[m].mean():+.2f} REFILLHOLD-H30 {(E.ALL_RH - E.ALL_H30)[m].mean():+.2f}')
    nxt = []; tracks = []
    for (dt, tr), g in E[el].groupby(['date', 'track']):
        aa = E[(E.date == dt) & (E.track == tr)].a.values
        for a_, xb in zip(g.a.values, g.ALL_RH_x.values):
            later = aa[aa > a_]; nxt.append(bool(len(later) and xb > later.min()))
    for (dt, tr), g in E.groupby(['date', 'track']):
        g = g.sort_values('a'); tracks += one_at_a_time([(a_, xb if z_ > 0 else hx, v if z_ > 0 else hv) for a_, xb, v, z_, hx, hv in zip(g.a, g.ALL_RH_x, g.ALL_RH, g.ALL_z, g.ALL_H30_x, g.ALL_H30)])
    print(f'    REFILLHOLD holds that overlap the next locked fire: {np.mean(nxt):.2f}; one-position track (REFILLHOLD on ELEVATED, H30 on LOW): N {len(tracks)} sum {np.sum(tracks):+.1f} pt mean {np.mean(tracks):+.2f}  (all fires on H30: N {len(E)} sum {E.ALL_H30.sum():+.1f})')
    for k, nm in (('SIDE', 'swept side only (ask for longs, bid for shorts)'), ('TOP10', 'TOP10'), ('TOP5', 'TOP5')): three(R, k, f'RTH, {nm}')
    print('\nA18b, NOT A TEST, about 48 sessions: level state of the ALL Ratio at the signal (RTH, valid ALL z)')
    L = E.copy(); cls = L.lvl_ok.astype(bool).values; print(f'  classified {cls.sum()} of {len(L)} (unclassified: fewer than {Fm.K_PRIOR} prior depth sessions or no reference for the hour: {(~cls).sum()})')
    for col, nm in (('lowlvl', 'LOWLVL (REL < 1 at a)'), ('daylow', 'DAYLOW (half or more of the day so far low)')):
        for st, sn in ((True, nm), (False, 'not')):
            for g, gn in ((el, 'ELEVATED'), (~el, 'LOW')):
                m = cls & (L[col].values == st) & g
                if m.sum(): print(f'    {sn:44s} {gn:8s} N {m.sum():4d} days {L.date[m].nunique():3d} H30 {L.ALL_H30[m].mean():+7.2f}  REFILL30-H30 {(L.ALL_R30 - L.ALL_H30)[m].mean():+6.2f}  REFILLHOLD-H30 {(L.ALL_RH - L.ALL_H30)[m].mean():+6.2f}')
    print('\nGLOBEX (descriptive, the same three numbers)'); three(G, 'ALL', 'GBX, ALL book levels')

def count(D, used, skipped):
    print(f'sessions used {len(used)}; skipped {len(skipped)}')
    for tr in ('RTH', 'GBX'):
        T = D[D.track == tr]
        for k in KINDS:
            z = T[f'{k}_z'].values; ok = np.isfinite(z); el = ok & (z > 0)
            print(f'  {tr} {k:5s}: fires {len(T)} valid z {ok.sum()} days {T.date[ok].nunique()} | ELEVATED {el.sum()} ({T.date[el].nunique()} days) LOW {(ok & ~el).sum()} ({T.date[ok & ~el].nunique()} days) THIN {(ok & (z > Fm.Z_RATIO)).sum()}')
    R = D[(D.track == 'RTH') & np.isfinite(D.ALL_z)]; c = R.lvl_ok.astype(bool)
    print(f'  A18b RTH: classified {c.sum()} (LOWLVL {(c & (R.lowlvl == True)).sum()}, DAYLOW {(c & (R.daylow == True)).sum()}), unclassified {(~c).sum()}')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': run_tests()
    elif st == 'count': run_tests(); count(*collect(False))
    elif st == 'run':
        run_tests(); D, used, skipped = collect(True); D.to_csv(os.path.join(OUT, 'refill_events.csv'), index=False); report(D, used, skipped)
    else: raise SystemExit('stage: test | count | run')
