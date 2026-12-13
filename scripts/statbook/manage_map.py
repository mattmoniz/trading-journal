"""Management map (register row 481, docs/MANAGE_MAP_PREREG_20261213.md): WHERE in time our trades make their money and what happens after a
target, by day context. DESCRIPTIVE, the DISCOVERY half only (RTH books to 2020-12-31; overnight flow trade 2023-03-10..2024-06-30), so the later half
stays unread for the rules this map suggests (stage `confirm`, frozen in the prereg before it runs).
Uses context_exits (the same walkers, parity 100 %) and the overnight trade's own simulator (ovn_sim.sim, hr-022).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/statbook/manage_map.py describe
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(REPO, 'scripts', 'edge_plan'), os.path.join(REPO, 'scripts', 'quant'), os.path.join(REPO, 'scripts', 'tell_context', 'research_20261103')):
    sys.path.insert(0, _p)
import context_exits as CE  # noqa: E402

FAMILY = 'manage_map_20261213'; PREREG = 'docs/MANAGE_MAP_PREREG_20261213.md'; SCRIPT = 'scripts/statbook/manage_map.py'
OUT = os.path.join(REPO, 'scratch', 'statbook', 'manage_map'); os.makedirs(OUT, exist_ok=True)
RTH_DISC_END = pd.Timestamp('2020-12-31'); OVN_LO, OVN_DISC_END = '2023-03-10', '2024-06-30'
SEALED = ('2025-05-17', '2026-06-14'); TAUS = (15, 30, 60, 90, 120, 180, 240); OVN_CLOCKS = (180, 360, 480, 570, 600, 630, 660, 720, 780, 870)
ADR_NOW = 910.4


def look(kind, tests, window, label, notes):
    lk = dict(family=FAMILY, dataWindow=window, kind=kind, tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=FAMILY, notes=json.dumps(notes))
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def mstat(x, days):
    """Mean in dollars on one MNQ at today's range, day-block one-sided p (mean > 0) and 90% CI via older_years_checks.one; x in ADR20 shares."""
    import older_years_checks as OYC
    x = np.asarray(x, float)
    if len(x) < 30: return dict(n=int(len(x)), usd=float(2 * ADR_NOW * x.mean()) if len(x) else None)
    r = OYC.one(x, pd.to_datetime(pd.Series(days)).to_numpy(), '2019-01-01')
    return dict(n=r['n'], usd=round(r['usd'], 2), lo=round(r['ci90'][0], 1), hi=round(r['ci90'][1], 1), p_up=round(r['p_one'], 4))


def rth_state(t, X, j):
    """Context at bar j (information through bar j-1)."""
    i, s = t['i'], t['side']; o = X.out.get(pd.Timestamp(t['day'])); R = abs(t['e'] - t['stop'])
    op = s * (X.D.C[i, j - 1] - t['e']) / R if R > 0 else np.nan
    cs = 'none' if not (0 <= X.jc[i] <= j - 1) else ('with' if X.cside[i] == s else ('against' if X.cside[i] == -s else 'none'))
    dt = 'n/a' if (o is None or j < CE.IB or o['dt'] is None) else ('quiet', 'normal', 'big')[int(np.nanargmax(o['dt']))]
    ext = 'n/a'
    if o is not None and j >= CE.IB and o['hin'] is not None:
        ext = 'likely in' if ((o['hin'] - o['hin_b']) if s > 0 else (o['lin'] - o['lin_b'])) > 0 else 'not likely in'
    op_bin = 'under -0.5R' if op < -0.5 else ('-0.5R..0' if op < 0 else ('0..+0.5R' if op < 0.5 else ('+0.5R..+1R' if op < 1 else 'over +1R')))
    ru = (X.hi[i, j - 1] - X.lo[i, j - 1]) / X.rrm[i] if X.rrm[i] > 0 else np.nan
    return dict(open=op_bin, cross=cs, dt=dt, ext=ext, ru=ru, noon='before 12:00' if j < CE.NOON else 'after 12:00')


def rth_part(X, rows):
    disc = [t for t in rows if pd.Timestamp(t['day']) <= RTH_DISC_END]
    E = []
    for t in disc:
        O = X.O[t['i']]
        for tau in TAUS:
            j = t['a'] + tau
            if j >= CE.NBAR or t['hold_bar'] is None or t['hold_bar'] < j or not np.isfinite(O[j]): continue
            st = rth_state(t, X, j); E.append(dict(setup=t['setup'], day=t['day'], tau=tau, x=(t['side'] * (O[j] - t['e']) - t['hold']) / t['adr'], **st))
    E = pd.DataFrame(E)
    q = np.nanquantile(E.ru, [1 / 3, 2 / 3]); E['ru_t'] = np.where(E.ru < q[0], 'range used low', np.where(E.ru < q[1], 'range used mid', 'range used high'))
    res = dict(ru_cuts=[float(v) for v in q], exit_at={})
    for (s, tau), g in E.groupby(['setup', 'tau']): res['exit_at'][f'{s} +{tau}m'] = mstat(g.x, g.day)
    cells = {}
    for col in ('open', 'cross', 'dt', 'ext', 'ru_t', 'noon'):
        for (s, v), g in E.groupby(['setup', col]):
            cells[f'{s} | {col}={v}'] = mstat(g.x, g.day)
    res['exit_by_state'] = cells
    # after the target: does price keep going (manage LONGER)?
    P = []
    for t in disc:
        if t['hold_how'] != 'target' or t['tgt'] is None: continue
        i, s, jt = t['i'], t['side'], t['hold_bar']
        if jt + 1 >= CE.LAST: continue
        C, H, L = X.D.C[i], X.D.H[i], X.D.L[i]; seg = slice(jt + 1, CE.LAST + 1)
        cl = C[CE.LAST] if np.isfinite(C[CE.LAST]) else C[seg][np.isfinite(C[seg])][-1]
        mfe = (np.nanmax(H[seg]) - t['tgt']) if s > 0 else (t['tgt'] - np.nanmin(L[seg]))
        st = rth_state(t, X, jt + 1); P.append(dict(setup=t['setup'], day=t['day'], x=s * (cl - t['tgt']) / t['adr'], mfe=mfe / t['adr'], **st))
    P = pd.DataFrame(P); res['after_target'] = {}
    for col in (None, 'cross', 'dt', 'noon'):
        grp = [('all', P)] if col is None else [(f'{col}={v}', g) for v, g in P.groupby(col)]
        for lab, g in grp:
            for s, h in g.groupby('setup'):
                r = mstat(h.x, h.day); r['mfe_median_usd'] = round(float(2 * ADR_NOW * h.mfe.median()), 1); res['after_target'][f'{s} | {lab}'] = r
    return res, E, P


# ---------------------------------------------------------------- the overnight flow trade (00:00 entry in the 18:00-21:00 ask-minus-bid sign, 400-pt stop, out 14:30)
def ovn_nights(lo, hi):
    from ovn_sim import load_days, sim, SLIP
    DAY = load_days(); dates = sorted(DAY); rngs = {}
    for d in dates:
        x = DAY[d]; m = np.array(x['m']); k = (m >= 570) & (m < 960); rngs[d] = float(np.max(np.array(x['h'])[k]) - np.min(np.array(x['l'])[k])) if k.sum() > 300 else np.nan
    out = []
    for n, d in enumerate(dates):
        if not (lo <= d <= hi) or SEALED[0] <= d <= SEALED[1]: continue
        x = DAY[d]; prior = [rngs[p] for p in dates[max(0, n - 20):n] if np.isfinite(rngs[p])]; net = x['ask'] - x['bid']
        if len(prior) < 15 or (x['ask'] + x['bid']) <= 0 or net == 0: continue
        s = 1 if net > 0 else -1; en = x['o'][0] + s * SLIP; hold, why = sim(x, s, en, 400, 870)
        out.append(dict(d=d, x=x, side=s, entry=en, adr=float(np.median(prior)), hold=hold, why=why))
    return out, sim


def ovn_part(X, nights, sim):
    X.outlooks([pd.Timestamp(n['d']) for n in nights]); E = []
    for nt in nights:
        x, s, en = nt['x'], nt['side'], nt['entry']; m, h, l, c = (np.array(x[k]) for k in ('m', 'h', 'l', 'c'))
        i = X.idx.get(pd.Timestamp(nt['d'])); o = X.out.get(pd.Timestamp(nt['d']))
        for clk in OVN_CLOCKS:
            v, why = sim(x, s, en, 400, clk)
            if why != 'EXIT' or clk >= 870: continue
            k = int(np.argmax(m >= clk)); pre = m < clk
            op = s * (c[k - 1] - en) * 2.0; best = (np.max(h[pre]) - en) * 2.0 if s > 0 else (en - np.min(l[pre])) * 2.0
            st = dict(d=nt['d'], clk=clk, x=(v - nt['hold']) / (2.0 * nt['adr']), open_usd=op, best_usd=best)
            if clk >= 630:
                ext_night = max(x['hi_pre'], float(np.max(h[m < 570]))) if s > 0 else min(x['lo_pre'], float(np.min(l[m < 570])))
                fh = (np.max(h[(m >= 570) & (m < 630)]) > ext_night) if s > 0 else (np.min(l[(m >= 570) & (m < 630)]) < ext_night)
                st['fh_new'] = 'first hour pushed past the night extreme' if fh else 'first hour did not'
                st['ext'] = 'n/a' if o is None or o['hin'] is None else ('likely in' if ((o['hin'] - o['hin_b']) if s > 0 else (o['lin'] - o['lin_b'])) > 0 else 'not likely in')
                st['dt'] = 'n/a' if o is None or o['dt'] is None else ('quiet', 'normal', 'big')[int(np.nanargmax(o['dt']))]
                st['ru'] = ((np.max(h[(m >= 570) & (m < clk)]) - np.min(l[(m >= 570) & (m < clk)])) / X.rrm[i]) if (i is not None and X.rrm[i] > 0) else np.nan
            E.append(st)
    E = pd.DataFrame(E); res = dict(nights=len(nights), hold_usd=round(float(np.mean([n['hold'] for n in nights])), 2), exit_at={}, at_1030={})
    for clk, g in E.groupby('clk'): res['exit_at'][f'{clk // 60:02d}:{clk % 60:02d}'] = mstat(g.x, g.d)
    G = E[E.clk == 630].copy()
    if len(G):
        q = np.nanquantile(G.open_usd, [1 / 3, 2 / 3]); G['open_t'] = np.where(G.open_usd < q[0], 'open profit low', np.where(G.open_usd < q[1], 'open profit mid', 'open profit high'))
        G['giveback'] = np.where(G.best_usd > 0, 1 - G.open_usd / G.best_usd, np.nan); res['open_cuts_usd'] = [float(v) for v in q]
        for col in ('open_t', 'fh_new', 'ext', 'dt'):
            for v, g in G.groupby(col): res['at_1030'][f'{col}={v}'] = mstat(g.x, g.d)
        for (a, b), g in G.groupby(['open_t', 'ext']): res['at_1030'][f'open_t={a} & ext={b}'] = mstat(g.x, g.d)
        for (a, b), g in G.groupby(['open_t', 'fh_new']): res['at_1030'][f'open_t={a} & fh={b}'] = mstat(g.x, g.d)
    return res, E


def describe():
    mk = os.path.join(OUT, 'look_describe.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(look('EXPLORE', 0, f'DISCOVERY HALF ONLY: RTH books (BR / SO / OOB / GU) 2016-10-07..2020-12-31; overnight flow trade {OVN_LO}..{OVN_DISC_END}',
                                     'Row 481 describe (no verdict): exit-at-time vs HOLD by day context; after-target continuation; overnight trade exit-at-clock and 10:30 states', dict(stage='describe'))))
    lk = int(open(mk).read()); print('look', lk, flush=True)
    X = CE.Ctx(); rows, lost = CE.trades(X, CE.gu_reference()); par = CE.hold_all(X, rows); rows = [t for t in rows if t['ok']]
    X.outlooks([t['day'] for t in rows if pd.Timestamp(t['day']) <= RTH_DISC_END])
    rth, E, P = rth_part(X, rows); nights, sim = ovn_nights(OVN_LO, OVN_DISC_END)
    ref = pd.read_csv(os.path.join(REPO, 'scratch', 'ovn_orderflow_20261104', 'rows_allnights.csv')).set_index('d').chosen.to_dict()
    both = [n for n in nights if n['d'] in ref]; par['OVN'] = dict(n=len(nights), with_ref=len(both), ok=int(sum(abs(n['hold'] - ref[n['d']]) < 1e-6 for n in both)))
    print('parity', par, flush=True); ovn, F = ovn_part(X, nights, sim)
    json.dump(dict(look=lk, parity=par, rth=rth, ovn=ovn), open(os.path.join(OUT, 'describe.json'), 'w'), indent=1, default=float)
    E.to_parquet(os.path.join(OUT, 'rth_exit_grid.parquet')); P.to_parquet(os.path.join(OUT, 'rth_after_target.parquet')); F.drop(columns=[], errors='ignore').to_parquet(os.path.join(OUT, 'ovn_grid.parquet'))
    f = lambda r: (f"{r['usd']:+7.2f} (n {r['n']:4d}, 90% {r['lo']:+.1f}..{r['hi']:+.1f}, p_up {r['p_up']:.3f})" if 'lo' in r else f"n {r['n']} (thin)")  # noqa: E731
    print('\nRTH: exit at +t minutes vs HOLD ($/trade, + = exiting then would have beaten holding)')
    for k, r in rth['exit_at'].items(): print('  ', k.ljust(12), f(r))
    print('\nRTH: exit vs HOLD by state (all checkpoints pooled)')
    for k, r in sorted(rth['exit_by_state'].items()): print('  ', k.ljust(42), f(r))
    print('\nRTH: after the target is hit, price from the target to 15:54 in the trade direction ($/trade, + = a runner would have paid)')
    for k, r in rth['after_target'].items(): print('  ', k.ljust(36), f(r), '| median further reach', r.get('mfe_median_usd'))
    print(f"\nOVERNIGHT flow trade, {ovn['nights']} discovery nights, HOLD {ovn['hold_usd']:+.2f} $/night; exit at clock vs HOLD (ADR-scaled $):")
    for k, r in ovn['exit_at'].items(): print('  ', k, f(r))
    print('  open-profit cuts at 10:30 ($):', [round(v) for v in ovn.get('open_cuts_usd', [])])
    for k, r in ovn['at_1030'].items(): print('   10:30 |', k.ljust(70), f(r))



def confirm():
    """Addendum A: R1 (10:30 extreme-in exit) and R2 (12:00 clock exit) on the overnight trade, confirmation nights only."""
    import older_years_checks as OYC, overnight_busy_quiet as OBQ, target_extender as TE
    mk = os.path.join(OUT, 'look_confirm.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(look('EXPLORE', 2, 'CONFIRMATION NIGHTS: overnight flow trade 2024-07-01..2025-05-16 + 2026-06-15..2026-11-03 (sealed year excluded); 10:30 stat book outlook from earlier days',
                                     'Row 481 confirm (Addendum A): R1 10:30 extreme-in exit, R2 12:00 clock exit vs HOLD to 14:30', dict(stage='confirm', holm=2))))
    lk = int(open(mk).read()); print('look', lk, flush=True)
    X = CE.Ctx(); nights, sim = ovn_nights('2024-07-01', '2026-11-03')
    ref = pd.read_csv(os.path.join(REPO, 'scratch', 'ovn_orderflow_20261104', 'rows_allnights.csv')).set_index('d').chosen.to_dict()
    both = [n for n in nights if n['d'] in ref]; par = dict(n=len(nights), with_ref=len(both), ok=int(sum(abs(n['hold'] - ref[n['d']]) < 1e-6 for n in both)))
    X.outlooks([pd.Timestamp(n['d']) for n in nights]); r1, r1c, r2 = [], [], []
    for nt in nights:
        x, s, en = nt['x'], nt['side'], nt['entry']; o = X.out.get(pd.Timestamp(nt['d']))
        v, why = sim(x, s, en, 400, 630)
        if why == 'EXIT' and o is not None and o['hin'] is not None:
            likely = ((o['hin'] - o['hin_b']) if s > 0 else (o['lin'] - o['lin_b'])) > 0
            (r1 if likely else r1c).append(dict(d=nt['d'], x=(v - nt['hold']) / (2.0 * nt['adr']), usd=v - nt['hold']))
        v, why = sim(x, s, en, 400, 720)
        if why == 'EXIT': r2.append(dict(d=nt['d'], x=(v - nt['hold']) / (2.0 * nt['adr']), usd=v - nt['hold']))
    def st(rows):
        R = pd.DataFrame(rows); r = OYC.one(R.x.to_numpy(), pd.to_datetime(R.d).to_numpy(), '2026-01-01')
        return dict(n=r['n'], usd_today=r['usd'], ci90=r['ci90'], p_one=r['p_one'], blocks=r['halves'], raw_usd=float(R.usd.mean()), mde80=r['found_80pct_usd'])
    res = dict(look=lk, parity=par, nights=len(nights), hold_usd=float(np.mean([n['hold'] for n in nights])), R1=st(r1), R2=st(r2), R1_other=st(r1c))
    a = pd.DataFrame(r1); b = pd.DataFrame(r1c); x = np.r_[a.x, b.x]; g = np.r_[np.ones(len(a), bool), np.zeros(len(b), bool)]
    t = OBQ.diff_test(x, g, ~g, pd.to_datetime(pd.Series(list(a.d) + list(b.d))).to_numpy()); res['R1']['contrast'] = dict(diff_usd=2 * ADR_NOW * t['diff'], p_two=t['p_two'])
    hp = TE.holm([res['R1']['p_one'], res['R2']['p_one']])
    for k, h in zip(('R1', 'R2'), hp):
        r = res[k]; r['holm'] = h; ok_blocks = all(v > 0 for v in r['blocks']); extra = (r['contrast']['diff_usd'] > 0) if k == 'R1' else True
        r['verdict'] = 'SHOWN' if (h < 0.05 and ok_blocks and extra) else ('LEAN' if (r['p_one'] < 0.05 and ok_blocks) else 'NOT SHOWN')
    json.dump(res, open(os.path.join(OUT, 'confirm.json'), 'w'), indent=1, default=float)
    print('parity', par, '| nights', res['nights'], '| HOLD', round(res['hold_usd'], 2), '$/night')
    for k, name in (('R1', '10:30 exit when the trade-direction extreme is likely in'), ('R2', '12:00 clock exit'), ('R1_other', '(beside) the same 10:30 exit on NOT-likely-in nights')):
        r = res[k]; print(f"{k} {name}: n {r['n']}, raw {r['raw_usd']:+.2f} $/night vs HOLD, at today's range {r['usd_today']:+.2f} (90% {r['ci90'][0]:+.1f} to {r['ci90'][1]:+.1f}), "
                          f"p {r['p_one']:.4f}" + (f" Holm {r['holm']:.4f}" if 'holm' in r else '') + f", blocks 2024-25 {r['blocks'][0]:+.1f} / 2026 {r['blocks'][1]:+.1f}, sees {r['mde80']:.0f}" + (f" -> {r['verdict']}" if 'verdict' in r else ''))
    print(f"R1 contrast (likely-in minus not-likely-in): {res['R1']['contrast']['diff_usd']:+.1f} (p_two {res['R1']['contrast']['p_two']:.3f})")


if __name__ == '__main__':
    if sys.argv[1:] == ['describe']: describe()
    elif sys.argv[1:] == ['confirm']: confirm()
    else: sys.exit('usage: manage_map.py describe | confirm')
