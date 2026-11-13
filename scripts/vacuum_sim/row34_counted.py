"""ROW 34 counted test (docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md, amendment A1 + clarification, 2026-11-12; user "Run B"): enter the system's level setups on the first same-direction vacuum thrust instead
of at their own fire (ARM T, same stop / t1 / flatten as the row), against the row as fired (ARM R), an entry-time placebo (ARM P), and the vacuum-style hold of thrusts that happen while a row is open (ARM V).
Counted on EXPLORE (2023-11-16..2025-05-16), replicated on 2026-06-15..10-09; the sealed window is never loaded. Stages: test | count (geometry only, no P&L) | run (logs one look first).
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/vacuum_sim/row34_counted.py <stage>"""
import os, sys, json, datetime, subprocess, collections
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
import capitulation_replay_lib as L_, capitulation_replay_phase1 as C
from zlookback import boot_diff
from pace_absolute import holm
D = C.OUTD; OUT = os.path.join(ROOT, 'scratch', 'row34_20261112'); SEED = 20261112; DRAWS = 10000; NPLAC = 20; TICK = 0.25; LAST = '2025-05-16'; SEALED = ('2025-05-17', '2026-06-14')
CLASSES = (('VALUE_FADE', 'RTH'), ('GLOBEX_LEVEL', 'GBX'))
MIN = {'EXPLORE': os.path.join(OUT, 'minute_bars_explore.tsv'), 'G2026': os.path.join(D, 'a10_minute_bars.tsv')}


def walk(sim, i0, side, entry, stp, t1, flat_ep):
    """from minute i0 INCLUSIVE: flatten at the open of the first minute stamped at/after flat, stop first in a bar, then t1; a gap through either fills at the open. Returns (kind, px, i) or None if the bars end."""
    T, O, H, Lo = sim.T, sim.O, sim.H, sim.Lo
    for i in range(i0, len(T)):
        if T[i] >= flat_ep: return ('FLAT', float(O[i]), i)
        if (Lo[i] <= stp) if side == 1 else (H[i] >= stp): return ('STOP', float(min(stp, O[i]) if side == 1 else max(stp, O[i])), i)
        if (H[i] >= t1) if side == 1 else (Lo[i] <= t1): return ('T1', float(max(t1, O[i]) if side == 1 else min(t1, O[i])), i)
    return None

def first_after(sim, ep): return int(np.searchsorted(sim.T, ep, side='right'))     # first minute STARTING after ep (minutes are stamped at their start, cv-118)
def untradable(side, entry, stp, t1): return side * (entry - t1) >= 0 or side * (entry - stp) <= 0
def dollars(side, entry, px): return side * (px - entry) * 2 - 2.0                    # = capitulation_replay_lib.virt: 1 MNQ, 2 dollars cost

def run_tests():
    class S: pass
    s = S(); s.T = np.array([0, 60, 120, 180, 240]); s.O = np.array([100., 101, 99, 98, 97]); s.H = s.O + 1; s.Lo = s.O - 1
    assert walk(s, 0, 1, 100.0, 97.5, 101.5, 10 ** 9) == ('T1', 101.5, 1) and walk(s, 2, 1, 99.0, 97.5, 110.0, 10 ** 9) == ('STOP', 97.5, 3)
    assert walk(s, 0, -1, 100.0, 110.0, 50.0, 120) == ('FLAT', 99.0, 2) and walk(s, 0, 1, 100.0, 90.0, 200.0, 10 ** 9) is None
    assert first_after(s, 59) == 1 and first_after(s, 60) == 2, 'a trigger at 60 s cannot use the minute stamped 60 (it closes at 119 s)'
    assert untradable(1, 105.0, 95.0, 105.0) and untradable(-1, 100.0, 100.0, 90.0) and not untradable(1, 100.0, 95.0, 105.0)
    assert dollars(-1, 100.0, 98.0) == 2.0 and L_.virt(dict(side=-1, p0=100.0), 98.0) == 2.0
    print('unit tests: all pass')

def load_rows():
    rows = json.load(open(os.path.join(D, 'rows.json'))); lv = {r['id']: r for r in json.load(open(os.path.join(D, 'row_levels.json')))}; out = []
    for r in rows:
        assert not (SEALED[0] <= r['td'] <= SEALED[1])
        L = lv.get(r['id']); side = C.side_of(r['setup_type'])
        if not L or None in (L['p0'], L['stp'], L['t1']) or not (side * (L['t1'] - L['p0']) > 0 and side * (L['p0'] - L['stp']) > 0): continue
        f = datetime.datetime.fromisoformat(r['f']); trk = 'RTH' if (f.hour * 60 + f.minute >= 570 and f.hour < 16) else 'GBX'
        out.append(dict(id=r['id'], st=r['setup_type'], bc=r['bet_class'] or 'NULL', td=r['td'], f=f, side=side, p0=L['p0'], stp=L['stp'], t1=L['t1'], trk=trk, corpus='EXPLORE' if r['td'] <= LAST else 'G2026', origin=r['origin_status']))
    return out

def simulate(rows, idx, sims, skips, with_outcome, rng):
    res = []; drop = collections.Counter()
    for r in rows:
        sim = sims[r['corpus']]; f, side = r['f'], r['side']; flat = L_.flat_time(f); fe = sim.ep(flat)
        i_f = first_after(sim, sim.ep(f))
        if i_f >= len(sim.T): drop['bars end'] += 1; continue
        if abs(float(sim.O[i_f]) - r['p0']) > abs(r['p0'] - r['stp']): drop['A1b p0 off the market'] += 1; drop[f"A1b {r['bc']} {r['trk']} {r['corpus']}"] += 1; continue
        R = sim.c0(f, side, r['p0'], r['stp'], flat, tgt=r['t1'])
        if R is None: drop['bars end'] += 1; continue
        kind, tx, px = R
        if any((f.date() + datetime.timedelta(days=k)).isoformat() in skips[r['corpus']] for k in range(0, (tx.date() - f.date()).days + 1)): drop['roll week / stitching'] += 1; continue
        cand = [c for c in idx.window(side, f, tx) if not L_.reopen(c['ts']) and c['o1'] == c['o1'] and c['ts'] < flat]; ext = [c for c in cand if c['flag'] == 'EXT']
        o = dict(r, rx=tx, rkind=kind, R=dollars(side, r['p0'], px) if with_outcome else None, thrust=bool(cand), T=0.0, traded=False, untrad=False, Text=None, To1=None, P=None)
        if cand:
            c = cand[0]; i0 = first_after(sim, sim.ep(c['ts'])); entry = float(sim.O[i0]) + side * TICK if i0 < len(sim.T) else None
            if entry is None or untradable(side, entry, r['stp'], r['t1']): o['untrad'] = True
            else:
                o['traded'] = True
                if with_outcome:
                    w = walk(sim, i0, side, entry, r['stp'], r['t1'], fe); o['T'] = dollars(side, entry, w[1]) if w else 0.0
                    e1 = c['o1'] + side * TICK                                                        # descriptive: next 500V bar open, walk from the minute after the thrust
                    if not untradable(side, e1, r['stp'], r['t1']): w1 = walk(sim, i0, side, e1, r['stp'], r['t1'], fe); o['To1'] = dollars(side, e1, w1[1]) if w1 else None
                    ps = []; lo_ep, hi_ep = sim.ep(f), sim.ep(tx)
                    for u in rng.uniform(lo_ep, hi_ep, NPLAC):
                        j = first_after(sim, int(u))
                        if j >= len(sim.T): continue
                        ej = float(sim.O[j]) + side * TICK
                        if untradable(side, ej, r['stp'], r['t1']): ps.append(0.0); continue
                        wj = walk(sim, j, side, ej, r['stp'], r['t1'], fe); ps.append(dollars(side, ej, wj[1]) if wj else 0.0)
                    o['P'] = float(np.mean(ps)) if ps else None
            if ext and with_outcome:
                c = ext[0]; i0 = first_after(sim, sim.ep(c['ts']))
                if i0 < len(sim.T):
                    ee = float(sim.O[i0]) + side * TICK
                    if not untradable(side, ee, r['stp'], r['t1']): we = walk(sim, i0, side, ee, r['stp'], r['t1'], fe); o['Text'] = dollars(side, ee, we[1]) if we else None
        res.append(o)
    return pd.DataFrame(res), drop

def vac_onsets(with_outcome):
    """ARM V population: the live rule's onsets (30-bar lock) on explore from the first row date and on 2026-06-15..10-09 (bar_sessions first='2026-06-15': no sealed session, 20 warm-up sessions)."""
    import unified_exit_lock as U, depth_sessions as DS
    out = []
    def add(e, corpus):
        r = dict(corpus=corpus, date=e['date'], trk=e['pop'][2:], side=e['s'], ts=C.wall(e['date'], e['en'][e['a']]))
        if with_outcome: r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0]
        out.append(r)
    for e in U.vacuum_onsets():
        if '2023-11-16' <= e['date'] <= LAST: add(e, 'EXPLORE')
    for X in DS.bar_sessions('2026-06-15', '2026-10-09', DS.LIVE_SOURCES, first='2026-06-15'):
        assert not (SEALED[0] <= X['date'] <= SEALED[1])
        if 'skip' in X: continue
        for e in U.session_onsets(X['date'], X['P'], X['n0'], X['F'], X['close']): add(e, 'G2026')
    return pd.DataFrame(out)

def in_row(ons, res, bc, trk):
    """True when a same-direction row of class bc fired on track trk is open at the onset's signal bar end: fire < ts < min(R's exit, flatten)."""
    lab = np.zeros(len(ons), bool)
    for (corp, side), g in res[(res.bc == bc) & (res.trk == trk)].groupby(['corpus', 'side']):
        st = np.array([x.timestamp() for x in g.f]); en = np.array([min(a, L_.flat_time(b)).timestamp() for a, b in zip(g.rx, g.f)])
        o = np.argsort(st); st, en = st[o], np.maximum.accumulate(en[o]); m = ((ons.corpus == corp) & (ons.side == side)).values
        t = np.array([x.timestamp() for x in ons.ts[m]]); k = np.searchsorted(st, t, side='left') - 1
        lab[m] = (k >= 0) & (en[np.maximum(k, 0)] > t)
    return lab

def boot_mean(dates, v, draws=DRAWS, seed=SEED):
    days = np.array(sorted(set(dates))); k = np.searchsorted(days, dates); s = np.bincount(k, weights=v, minlength=len(days)); n = np.bincount(k, minlength=len(days)).astype(float)
    pick = np.random.default_rng(seed).integers(0, len(days), (draws, len(days))); return s[pick].sum(1) / np.maximum(n[pick].sum(1), 1)

def stat(dates, v, mid):
    dates = np.asarray(dates); v = np.asarray(v, float); m = boot_mean(dates, v); best = pd.Series(v).groupby(dates).sum().sort_values(ascending=False).index[:5]
    return dict(est=float(v.mean()), lo=float(np.percentile(m, 5)), hi=float(np.percentile(m, 95)), p=float(np.mean(m <= 0)), h1=float(v[dates < mid].mean()), h2=float(v[dates >= mid].mean()), nb=float(v[~np.isin(dates, best)].mean()), mde=2.12 * float(m.std()), n=len(v))

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    rows = load_rows(); ev = L_.build_events(); idx = L_.EventIndex(ev); sims = {k: L_.HoldSim(p) for k, p in MIN.items()}; skips = {k: L_.roll_skip_dates(p) for k, p in MIN.items()}
    wo = st == 'run'
    if wo:
        r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'row34_vacuum_entry_20261112', dataWindow: '2023-11-16..2025-05-16 explore + 2026-06-15..10-09 replication', kind: 'EXPLORE', tests: 6, label: 'Row 34 A1: level setups entered on a vacuum thrust (Ta T-R, Tb T-P, Tc vacuum IN_ROW) x VALUE_FADE RTH, GLOBEX_LEVEL GBX', script: 'scripts/vacuum_sim/row34_counted.py', prereg: 'docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md#A1', claimSlug: 'row34_vacuum_entry_20261112', ref: 'row34_counted_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
        print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
        if r.returncode != 0: return
    res, drop = simulate(rows, idx, sims, skips, wo, np.random.default_rng(SEED)); ons = vac_onsets(wo)
    print(f'rows simulated {len(res)} (dropped {dict(drop)}); vacuum onsets {len(ons)}')
    for bc, trk in CLASSES:
        ons[f'in_{bc}'] = in_row(ons, res, bc, trk)
        for corp in ('EXPLORE', 'G2026'):
            E = res[(res.bc == bc) & (res.trk == trk) & (res.corpus == corp)]; V = ons[(ons.trk == trk) & (ons.corpus == corp)]
            print(f'  {bc} {trk} {corp}: rows {len(E)} on {E.td.nunique()} days | with a thrust {100 * E.thrust.mean():.1f}% | traded {int(E.traded.sum())} | untradable {int(E.untrad.sum())} | vacuum onsets IN_ROW {int(V[f"in_{bc}"].sum())} of {len(V)}')
    if not wo: return
    res.drop(columns=['f', 'rx']).assign(f=res.f.astype(str), rx=res.rx.astype(str)).to_csv(os.path.join(OUT, 'row34_rows.csv'), index=False); ons.assign(ts=ons.ts.astype(str)).to_csv(os.path.join(OUT, 'row34_vac_onsets.csv'), index=False)
    out = {}
    for bc, trk in CLASSES:
        for corp in ('EXPLORE', 'G2026'):
            E = res[(res.bc == bc) & (res.trk == trk) & (res.corpus == corp)]; Tr = E[E.traded & E.P.notna()]
            if len(Tr) < 2: out[(bc, corp)] = None; print(f'{bc} {trk} {corp}: no traded rows (cell empty after A1b)'); continue
            mid = sorted(E.td.unique())[E.td.nunique() // 2]
            V = ons[(ons.trk == trk) & (ons.corpus == corp)]; I, O = V[V[f'in_{bc}']], V[~V[f'in_{bc}']]
            a = stat(E.td.values, (E['T'] - E.R).values, mid); b = stat(Tr.td.values, (Tr['T'] - Tr.P).values, mid)
            m = boot_diff(I.date.values, I.net.values, O.date.values, O.net.values); bestI = I.groupby('date').net.sum().sort_values(ascending=False).index[:5]; vm = sorted(V.date.unique())[V.date.nunique() // 2]
            c = dict(est=float(I.net.mean() - O.net.mean()), lo=float(np.percentile(m, 5)), hi=float(np.percentile(m, 95)), p=float(np.mean(m <= 0)), h1=float(I[I.date < vm].net.mean() - O[O.date < vm].net.mean()), h2=float(I[I.date >= vm].net.mean() - O[O.date >= vm].net.mean()), nb=float(I[~I.date.isin(bestI)].net.mean() - O.net.mean()), mde=2.12 * float(m.std()), n=len(I))
            out[(bc, corp)] = (E, Tr, I, O, a, b, c)
    powered = [(bc, trk) for bc, trk in CLASSES if out[(bc, 'EXPLORE')] is not None and (lambda T_: len(T_) >= 20 and T_.td.nunique() >= 10)(out[(bc, 'EXPLORE')][1])]
    for bc, trk in CLASSES:
        if (bc, trk) not in powered: print(f'A1b: {bc} {trk} EXPLORE has fewer than 20 traded rows on 10 days: its 3 tests are UNDERPOWERED and dropped from the Holm family')
    ps = [out[(bc, 'EXPLORE')][k]['p'] for bc, trk in powered for k in (4, 5, 6)]; adj = holm(np.array(ps)) if ps else []; j = 0; print(f'Holm family: {len(ps)} tests')
    fmt = lambda s, u: f"{s['est']:+.2f} {u} [90%: {s['lo']:+.2f}, {s['hi']:+.2f}] (N {s['n']}) p {s['p']:.4f}"
    for bc, trk in CLASSES:
        print(f'\n===== {bc} fired in {trk} =====')
        for k, lab, u in ([] if (bc, trk) not in powered else ((4, 'Ta per row, thrust entry minus the row as fired (no thrust / untradable = 0)', 'dollars'), (5, 'Tb thrust-traded rows, thrust entry minus random-time entry', 'dollars'), (6, 'Tc vacuum-style hold, onsets inside an open row minus the others', 'points'))):
            s = out[(bc, 'EXPLORE')][k]; r_ = out[(bc, 'G2026')][k]; lead = bool(adj[j] < 0.10 and min(s['h1'], s['h2']) > 0 and s['nb'] > 0 and r_['est'] > 0)
            print(f'COUNTED {lab}: EXPLORE {fmt(s, u)} Holm {adj[j]:.4f} | halves {s["h1"]:+.2f} / {s["h2"]:+.2f} | without 5 best days {s["nb"]:+.2f} | MDE {s["mde"]:.2f} | 2026 replication {fmt(r_, u)} | LEAD {lead}'); j += 1
        for corp in ('EXPLORE', 'G2026'):
            if out[(bc, corp)] is None: continue
            E, Tr, I, O, a, b, c = out[(bc, corp)]; TT = E[E.traded]
            if (bc, trk) not in powered or corp == 'G2026': print(f'  {corp} statistics (descriptive here): Ta {fmt(a, "dollars")}; Tb {fmt(b, "dollars")}; Tc {fmt(c, "points")}')
            print(f'  DESCRIPTIVE {corp}: row as fired R {E.R.mean():+.2f} (win {100 * (E.R > 0).mean():.0f}%) | traded rows: T {TT["T"].mean():+.2f} vs R {TT.R.mean():+.2f} vs P {TT.P.mean():+.2f} (N {len(TT)}, T win {100 * (TT["T"] > 0).mean():.0f}%) | untradable {int(E.untrad.sum())}: their R {E[E.untrad].R.mean():+.2f} | no thrust {int((~E.thrust).sum())}: their R {E[~E.thrust].R.mean():+.2f}')
            X = E[E.Text.notna()]; Y = E[E.To1.notna()]
            print(f'    EXT thrust entry minus R {(X.Text - X.R).mean():+.2f} (N {len(X)}); next-500V-open entry minus R {(Y.To1 - Y.R).mean():+.2f} (N {len(Y)}) | vacuum IN_ROW {I.net.mean():+.2f} (N {len(I)}) vs other {O.net.mean():+.2f} (N {len(O)}) points')
        if out[(bc, 'EXPLORE')] is None: continue
        E = out[(bc, 'EXPLORE')][0]; E = E.assign(lev=E.st.str.replace(r'_FADE_(LONG|SHORT).*$', '', regex=True), yr=E.td.str[:4]); TT = E[E.traded]
        print('  EXPLORE by year (T - R per row): ' + ', '.join(f'{y} {(g["T"] - g.R).mean():+.2f} ({len(g)})' for y, g in E.groupby('yr')))
        print('  EXPLORE traded rows by level (T - R, N): ' + ', '.join(f'{lv} {(g["T"] - g.R).mean():+.1f} ({len(g)})' for lv, g in sorted(TT.groupby('lev'), key=lambda x: -len(x[1]))[:10]))
    print('\nOTHER CLASSES (descriptive, EXPLORE + 2026, per row T - R / traded T - R / N): ' + '; '.join(f'{bc} {trk} {corp} {(g["T"] - g.R).mean():+.2f} / {(g[g.traded]["T"] - g[g.traded].R).mean():+.2f} / {len(g)}' for (bc, trk, corp), g in res.groupby(['bc', 'trk', 'corpus']) if (bc, trk) not in CLASSES and len(g) >= 30))

if __name__ == '__main__': main()
