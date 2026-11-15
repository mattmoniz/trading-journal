"""FORWARD log C (docs/GEMINI_FORWARD_SHADOWS_PREREG_20261115.md): Gemini's RTH_GAP_ACCEPT_HOLD early-session direction label (generate_session_signals of
scratch/vacuum_creative_20261114/run_multihour_explore.py, UNCHANGED) attached to real primary RTH setup fires that come AFTER the label is known; WITH vs AGAINST.
Session dicts are built exactly like Gemini's load_data() but from price_bars_primary (its loader reads an explore-only CSV). No orders.
Usage: ./venv/bin/python3 scripts/forward/early_direction_forward.py [count|read|labels]"""
import os, sys, json, datetime, collections, subprocess
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
for p in ('scratch/vacuum_creative_20261114', 'scripts/lib', 'scripts/vacuum_sim', 'scripts/amt_tell_live'): sys.path.insert(0, os.path.join(ROOT, p))
import run_multihour_explore as M
import persist
FORWARD_FROM, READ_AT, WARM_FROM, ARM = '2026-11-16', 60, '2026-07-01', 'RTH_GAP_ACCEPT_HOLD'
COUNTS = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')

def sessions_from_db(cu, lo):
    """Same fields and arithmetic as Gemini's load_data(): session date = (ts + 6 h) date, mos = minutes since 18:00 of the previous day, running intra-hour high/low."""
    cu.execute("SELECT to_char(ts, 'YYYY-MM-DD HH24:MI:SS'), open::float, high::float, low::float, close::float, COALESCE(volume, 0)::float FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s AND ts < CURRENT_DATE + 2 ORDER BY ts", (lo,))
    nq = pd.DataFrame(cu.fetchall(), columns=['ts', 'o', 'h', 'l', 'c', 'v'])
    nq['t_dt'] = pd.to_datetime(nq['ts']); nq['sdate'] = (nq['t_dt'] + pd.Timedelta(hours=6)).dt.strftime('%Y-%m-%d')
    s0 = pd.to_datetime(nq['sdate']) - pd.Timedelta(days=1) + pd.Timedelta(hours=18); nq['mos'] = ((nq['t_dt'] - s0).dt.total_seconds() // 60).astype(np.int32)
    unsafe = M.RS.unsafe_dates(M.RS.load(), days_before=1, days_after=2, include_bad_dates=True); sessions = {}
    for d, g in nq.groupby('sdate', sort=True):
        g = g.sort_values('mos').reset_index(drop=True); mos = g['mos'].values.astype(np.int32); h = g['h'].values.astype(np.float64); l = g['l'].values.astype(np.float64)
        hr_h = np.empty(len(mos)); hr_l = np.empty(len(mos)); cur = -1; rh, rl = -np.inf, np.inf
        for i in range(len(mos)):
            hb = int(mos[i]) // 60
            if hb != cur: cur = hb; rh, rl = float(h[i]), float(l[i])
            else: rh = max(rh, float(h[i])); rl = min(rl, float(l[i]))
            hr_h[i] = rh; hr_l[i] = rl
        sessions[d] = dict(date=d, ts=g['ts'].values, mos=mos, o=g['o'].values.astype(np.float64), h=h, l=l, c=g['c'].values.astype(np.float64), v=g['v'].values.astype(np.float64),
                           hr_run_h=hr_h, hr_run_l=hr_l, nq_unsafe_pd=(d in unsafe))
    return sessions

def labels(cu):
    S = sessions_from_db(cu, WARM_FROM)
    cu.execute("SELECT event_date::text, event_type FROM event_calendar WHERE event_date >= %s", (WARM_FROM,)); ev = collections.defaultdict(set)
    for d, t in cu.fetchall(): ev[d].add(t)
    state = M.build_state(); out = {}
    for d in sorted(S):
        sigs, meta = M.generate_session_signals(S[d], state, ev)
        first = [s for s in (sigs or []) if s['arm'] == ARM]
        if first:
            s = min(first, key=lambda x: x['bar_k']); known = (pd.Timestamp(S[d]['ts'][s['bar_k']]) + pd.Timedelta(minutes=1)).strftime('%Y-%m-%d %H:%M:%S')
            out[d] = dict(dir=int(s['dir']), known=known)
    return out

def split(cu, lab, frm):
    cu.execute("""SELECT trade_date::text, to_char(fired_at, 'YYYY-MM-DD HH24:MI:SS'), setup_type, actual_pnl::float FROM real_primary_setups
                  WHERE trade_date >= %s AND resolved_at IS NOT NULL AND actual_pnl IS NOT NULL AND fired_at::time >= '09:30' AND fired_at::time < '16:00' AND fired_at::date = trade_date""", (frm,))
    rows = {'WITH': [], 'AGAINST': [], 'NONE': []}
    for td, f, st, pnl in cu.fetchall():
        d = 1 if '_LONG' in st else (-1 if '_SHORT' in st else 0)
        if not d: continue
        L = lab.get(td)
        if L is None or f < L['known']: rows['NONE'].append((td, pnl)); continue
        rows['WITH' if d == L['dir'] else 'AGAINST'].append((td, pnl))
    return rows

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'count'; cu = persist.connect().cursor(); lab = labels(cu)
    if st == 'labels':
        for d in sorted(lab)[-15:]: print(d, lab[d])
        return
    r = split(cu, lab, FORWARD_FROM); nw, na = len(r['WITH']), len(r['AGAINST'])
    try: o = json.load(open(COUNTS))
    except Exception: o = {}
    o['earlyDirection'] = dict(n_with=nw, n_against=na, n_none=len(r['NONE']), target=READ_AT, since=FORWARD_FROM, labelled_days=sum(1 for d in lab if d >= FORWARD_FROM), updated=datetime.datetime.now(datetime.timezone.utc).isoformat()); json.dump(o, open(COUNTS, 'w'), indent=1)
    print(f'FORWARD early-direction label since {FORWARD_FROM}: WITH {nw} / AGAINST {na} (read at {READ_AT} each), no label yet {len(r["NONE"])}, labelled days {o["earlyDirection"]["labelled_days"]} [counts only]')
    if st != 'read': return
    if min(nw, na) < READ_AT or o['earlyDirection']['labelled_days'] < 10: print('not due (60 a side and 10 labelled days, prereg Amendment 1)'); return
    js = "import('./scripts/lib/look_ledger.mjs').then(async (m) => { console.log('look logged: ' + await m.logLook({ family: 'gemini_early_direction_20261115', dataWindow: 'forward from 2026-11-16', kind: 'FORWARD', tests: 1, label: 'Forward read C: RTH_GAP_ACCEPT_HOLD label WITH vs AGAINST on later RTH setups', script: 'scripts/forward/early_direction_forward.py', prereg: 'docs/GEMINI_FORWARD_SHADOWS_PREREG_20261115.md#C', ref: 'early_direction_forward_read1' })); process.exit(0); })"
    rr = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True); print(rr.stdout.strip().split('\n')[-1])
    W, A = r['WITH'], r['AGAINST']; days = sorted({x[0] for x in W + A}); rng = np.random.default_rng(20261115); m = []
    for _ in range(10000):
        pick = rng.choice(days, len(days)); w = [p for dd in pick for (t, p) in W if t == dd]; a = [p for dd in pick for (t, p) in A if t == dd]
        if w and a: m.append(np.mean(w) - np.mean(a))
    lo, hi = np.percentile(m, [5, 95]); diff = np.mean([p for _, p in W]) - np.mean([p for _, p in A])
    print(f'WITH {np.mean([p for _, p in W]):+.2f} vs AGAINST {np.mean([p for _, p in A]):+.2f}: {diff:+.2f} [90%: {lo:+.2f}, {hi:+.2f}] | PASS {bool(lo > 0)}')

if __name__ == '__main__': main()
