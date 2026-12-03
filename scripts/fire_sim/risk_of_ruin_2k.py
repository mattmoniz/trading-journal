"""Row 243: passing a $2,000-trailing evaluation with B0, which simple risk rule gives the best pass odds?
Prereg docs/B0_RISK_OF_RUIN_2K_PREREG_20261202.md (FROZEN 2026-12-02 + Amendment 1, section 5 binding). Revived by the user
2026-12-03 ~06:45 ET ('run the 2k odds check') after parking it 12-02. Built by Claude (Gemini paused); NO orders, nothing live.

Stages
  export   the card engine (unified_account.build, every live gate) once per baseline (refusal_mode 'today' / 'as_of') and engine rule
           (R0 = the live $1k DLL, E1 = $400, E2 = $250, via build's dll passthrough): FILLED taken trades with entry / exit times (ET
           wall clock ns), net $, side, planned risk $ (5.2 formula), entry price, MAE $.
  mtm      per trade, the open P&L at each 1-minute bar's adverse extreme (raw stitched_1m_NQ bars, the trade's own contract),
           minus $2 commission, capped at the trade's recorded MAE (a minute bar holds pre-entry / post-exit prints too).
  segments per session: the ordered entry / exit events and, between them, the minimum over minutes of the SUM of the open trades'
           MTM for every subset of the trades that can be open there (synchronous bound (c); exact at minute resolution).
  race     numba, per path: stationary circular block bootstrap of sessions (mean block 5; 10 / 20 sensitivities), event-ordered
           realized updates (a trade's P&L lands only at its exit), floor = min(+$1,000, best EOD balance - $2,000) fixed in the day,
           BUST on equity <= floor under bound (a) realized / (b) sum of MAEs / (c) synchronous MTM, PASS = realized >= +$3,000 while
           flat. Path rules P1 (latched day stop 0.25 x start cushion), P2 (risk > 0.15 x cushion skipped), P3 (no trading while the
           start cushion < $600). Common random numbers across rules (seed per path).
Deviation (documented): the race is a new numba function here instead of an extension of scripts/lib/pass_race.race_intraday, so that
function stays byte-identical by construction. dll=None in the engine means the live $1k (not 'no DLL')."""
import argparse, datetime, itertools, json, os, sys, time
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
OUT_DIR = os.path.join(ROOT, 'scratch', 'fire_sim', 'risk_of_ruin_2k')
WINDOW_END = '2026-12-01'
WIN_LO, WIN_HI = '2026-07-09', '2026-12-01'
ET = 'America/New_York'
FLOOR, TARGET, FLOOR_CAP = 2000.0, 3000.0, 1000.0
ENGINE = {'R0': None, 'E1': 400.0, 'E2': 250.0}
MAX_SUBSET = 6                                   # trades that can be open together in one segment (2^6 subsets); asserted


def export(mode, dll, C, refusals):
    import unified_account as UA
    f, days = UA.build(WINDOW_END, refusals=refusals, refusal_mode=mode, C=C, dll=dll)
    days = [str(d) for d in days if WIN_LO <= str(d) <= WIN_HI]
    f = f[f['eff_session_date'].astype(str).isin(days)].copy()
    taken = f['taken'].astype(bool)
    filled = f['filled_LIVE'].fillna(False).astype(bool) & f['valid_geometry'].fillna(False).astype(bool)
    assert float(f.loc[taken & ~filled, 'pnl_unified'].abs().sum()) == 0.0, 'an unfilled taken row carries P&L'
    t = f[taken & filled].copy()
    wm = pd.read_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet'), columns=['id', 'wants_market_entry']).set_index('id')['wants_market_entry']
    t['wants_market_entry'] = t['id'].map(wm).fillna(0).astype(int)
    sess_open = pd.to_datetime(t['eff_session_date'].astype(str)) - pd.Timedelta(hours=6)          # 18:00 ET the evening before
    t['t_entry_ns'] = (sess_open.astype('datetime64[ns]').astype('int64') + (t['t_entry_LIVE'].astype(float) * 1e9).round().astype('int64'))
    t['t_exit_ns'] = t['eff_exit_et'].astype('int64')
    mkt = (t['wants_market_entry'] == 1) | t['setup_type'].astype(str).str.startswith('ODTE_ORB_')
    ref = np.where(mkt, t['price_at_detection'].astype(float), (t['entry_zone_low'].astype(float) + t['entry_zone_high'].astype(float)) / 2.0)
    ref = np.where(np.isfinite(ref), ref, (t['entry_zone_low'].astype(float) + t['entry_zone_high'].astype(float)) / 2.0)
    out = pd.DataFrame(dict(id=t['id'].astype(int), sd=t['eff_session_date'].astype(str), setup_type=t['setup_type'].astype(str),
                            side=np.where(t['direction'].astype(str) == 'LONG', 1, -1), t_entry_ns=t['t_entry_ns'], t_exit_ns=t['t_exit_ns'],
                            net=t['pnl_unified'].astype(float), entry=t['entry_LIVE'].astype(float),
                            risk=np.abs(ref - t['stop_level'].astype(float)) * 2.0 + 2.0,
                            mae_usd=t['mae_pts_LIVE'].astype(float).fillna(0.0) * 2.0 + 2.0)).sort_values(['sd', 't_entry_ns', 'id'])
    assert (out['t_exit_ns'] >= out['t_entry_ns']).all(), 'exit before entry'
    et_in = pd.to_datetime(out['t_entry_ns']); et_out = pd.to_datetime(out['t_exit_ns'])
    w0 = et_in.dt.normalize() + pd.Timedelta(hours=17)                      # the 17:00-18:00 ET break of the entry's calendar day
    w0 = w0.where(et_in < w0 + pd.Timedelta(hours=1), w0 + pd.Timedelta(days=1))   # entered after 18:00: the next day's break
    n_span = int(((et_in < w0 + pd.Timedelta(hours=1)) & (et_out > w0)).sum())
    ident = dict(card_taken=int(taken.sum()), filled=len(out), total=round(float(f['pnl_unified'].sum()), 2), filled_total=round(float(out['net'].sum()), 2))
    return out.reset_index(drop=True), days, dict(ident, trades_spanning_17_18=n_span)


def add_mtm(tr):
    """Per trade: minute timestamps (ET ns) and the open P&L at each minute's adverse extreme, $2 commission included, capped at -MAE."""
    st = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet'), columns=['contract', 'high', 'low'])
    st = st[(st.index >= pd.Timestamp(WIN_LO, tz='UTC') - pd.Timedelta(days=2)) & (st.index <= pd.Timestamp(WIN_HI, tz='UTC') + pd.Timedelta(days=2))]
    et_ns = st.index.tz_convert(ET).tz_localize(None).astype('datetime64[ns]').astype('int64').to_numpy()
    hi, lo = st['high'].to_numpy(float), st['low'].to_numpy(float)
    mt, mv, n_nobar = [], [], 0
    for r in tr.itertuples(index=False):
        a = np.searchsorted(et_ns, (r.t_entry_ns // 60_000_000_000) * 60_000_000_000, 'left')
        b = np.searchsorted(et_ns, r.t_exit_ns, 'right')
        if b <= a:
            n_nobar += 1; mt.append(np.array([r.t_entry_ns], np.int64)); mv.append(np.array([max(-r.mae_usd, min(r.net, -2.0))])); continue
        adv = ((lo[a:b] - r.entry) if r.side == 1 else (r.entry - hi[a:b])) * 2.0 - 2.0
        cap = max(r.mae_usd, -r.net)                        # the trade's worst recorded point (or its realized loss, if larger)
        mv.append(np.maximum(adv, -cap))
        mt.append(np.clip(et_ns[a:b], r.t_entry_ns, max(r.t_entry_ns, r.t_exit_ns - 1)))
    tr = tr.copy(); tr['mtm_t'] = mt; tr['mtm_v'] = mv
    return tr, n_nobar


def build_tables(tr, days):
    """Flatten one trade list into the numba race's arrays (see race_nb). Per session: ENTRY (0) / SEG (1) / EXIT (2) events in time order
    (at equal times: exits before entries, so a same-instant flip never double-counts); a SEG between consecutive events carries the
    trades that can be open there and, for every subset of them, the minimum over minutes of their summed MTM (bound (c))."""
    tr = tr.reset_index(drop=True)
    g_net = tr['net'].to_numpy(float); g_risk = tr['risk'].to_numpy(float); g_mae = tr['mae_usd'].to_numpy(float)
    ev_type, ev_ref, d_ev0, d_ev1 = [], [], [], []
    seg_ncand, seg_cand, seg_tab0, tab = [], [], [], []
    by_day = {d: g for d, g in tr.groupby('sd')}
    max_open = 0
    for d in days:
        d_ev0.append(len(ev_type))
        g = by_day.get(d)
        if g is None:
            d_ev1.append(len(ev_type)); continue
        evs = [(int(r.t_entry_ns), 1, 0, i) for i, r in g.iterrows()] + [(int(r.t_exit_ns), 0, 2, i) for i, r in g.iterrows()]
        evs.sort()
        for e, (t0, _, typ, gi) in enumerate(evs):
            ev_type.append(typ); ev_ref.append(gi)
            if e + 1 == len(evs):
                break
            t1 = evs[e + 1][0]
            cand = [i for i, r in g.iterrows() if r.t_entry_ns <= t0 and r.t_exit_ns > t0 and (i != gi or typ == 0)]
            if not cand:
                continue
            assert len(cand) <= MAX_SUBSET, f'{d}: {len(cand)} trades open together'
            max_open = max(max_open, len(cand))
            grid = np.unique(np.concatenate([tr.at[i, 'mtm_t'][(tr.at[i, 'mtm_t'] >= t0) & (tr.at[i, 'mtm_t'] < max(t1, t0 + 1))] for i in cand] + [np.array([t0], np.int64)]))
            M = np.zeros((len(cand), len(grid)))
            for k, i in enumerate(cand):
                s = pd.Series(tr.at[i, 'mtm_v'], index=tr.at[i, 'mtm_t']).groupby(level=0).min()
                M[k] = s.reindex(grid, method='ffill').fillna(-2.0).to_numpy()   # carry the last minute's MTM; before its first bar: -$2
            seg_tab0.append(len(tab)); seg_ncand.append(len(cand)); seg_cand.append(cand + [-1] * (MAX_SUBSET - len(cand)))
            for mask in range(1 << len(cand)):
                sel = [k for k in range(len(cand)) if mask >> k & 1]
                tab.append(float(M[sel].sum(axis=0).min()) if sel else 0.0)
            ev_type.append(1); ev_ref.append(len(seg_ncand) - 1)
        d_ev1.append(len(ev_type))
    A = lambda x, dt: np.asarray(x, dt)
    return dict(g_net=g_net, g_risk=g_risk, g_mae=g_mae, ev_type=A(ev_type, np.int8), ev_ref=A(ev_ref, np.int64),
                d_ev0=A(d_ev0, np.int64), d_ev1=A(d_ev1, np.int64), seg_ncand=A(seg_ncand, np.int64),
                seg_cand=A(seg_cand, np.int64).reshape(-1, MAX_SUBSET) if seg_cand else np.zeros((0, MAX_SUBSET), np.int64),
                seg_tab0=A(seg_tab0, np.int64), tab=A(tab, float), n_days=len(days), max_open=max_open,
                day_net=np.array([float(by_day[d]['net'].sum()) if d in by_day else 0.0 for d in days]),
                day_ntr=np.array([len(by_day[d]) if d in by_day else 0 for d in days]))


import numba as nb                                    # the race needs numba (scratch/.venv has 0.66)
from numba import prange

RULE_CODE = {'R0': 0, 'E1': 0, 'E2': 0, 'P1': 1, 'P2': 2, 'P3': 3}
BOUND_CODE = {'a': 0, 'b': 1, 'c': 2}


def _race_impl(g_net, g_risk, g_mae, ev_type, ev_ref, d_ev0, d_ev1, seg_ncand, seg_cand, seg_tab0, tab, day_map, n_paths, horizon,
               mean_block, seed0, rule, bound, demean, floor_amt, floor_cap, target):
    """One cell. Returns per path: res (0 unresolved, 1 pass, 2 bust), fin (sessions to finish), taken, offered, sum of taken net."""
    nd = day_map.shape[0]; ntr = g_net.shape[0]
    res = np.zeros(n_paths, np.int8); fin = np.zeros(n_paths, np.int64)
    tk = np.zeros(n_paths, np.int64); of = np.zeros(n_paths, np.int64); sn = np.zeros(n_paths)
    pnew = 1.0 / mean_block
    for p in prange(n_paths):
        np.random.seed(seed0 + p)
        taken = np.zeros(ntr, np.bool_)
        bal = 0.0; best = 0.0; d = np.random.randint(0, nd); done = 0; k_end = 0
        for k in range(horizon):
            if k > 0:
                if np.random.random() < pnew:
                    d = np.random.randint(0, nd)
                else:
                    d = (d + 1) % nd
            dd = day_map[d]
            fl = min(floor_cap, best - floor_amt)
            day_start = bal; cush0 = day_start - fl
            if rule == 3 and cush0 < 600.0:
                if bal > best:
                    best = bal
                continue
            latched = False; n_open = 0; open_mae = 0.0
            for e in range(d_ev0[dd], d_ev1[dd]):
                typ = ev_type[e]; r = ev_ref[e]
                if typ == 0:
                    of[p] += 1
                    take = True
                    if rule == 1 and latched:
                        take = False
                    elif rule == 2:
                        cu = bal - fl
                        take = cu > 0.0 and g_risk[r] <= 0.15 * cu
                    if take:
                        taken[r] = True; tk[p] += 1; sn[p] += g_net[r]; n_open += 1; open_mae += g_mae[r] + demean
                        if bound == 1 and bal - open_mae <= fl:
                            done = 2
                elif typ == 1:
                    if bound == 2:
                        mask = 0; cnt = 0
                        for c in range(seg_ncand[r]):
                            gi = seg_cand[r, c]
                            if taken[gi]:
                                mask |= 1 << c; cnt += 1
                        if mask > 0 and bal + tab[seg_tab0[r] + mask] - demean * cnt <= fl:
                            done = 2
                else:
                    if taken[r]:
                        taken[r] = False; n_open -= 1; open_mae -= g_mae[r] + demean
                        bal += g_net[r] - demean
                        if bal <= fl or (bound == 1 and n_open > 0 and bal - open_mae <= fl):
                            done = 2
                        elif n_open == 0 and bal >= target:
                            done = 1
                        if rule == 1 and not latched and (day_start - bal) >= 0.25 * cush0:
                            latched = True
                if done > 0:
                    break
            for e in range(d_ev0[dd], d_ev1[dd]):
                if ev_type[e] == 0:
                    taken[ev_ref[e]] = False
            if done > 0:
                k_end = k + 1
                break
            if bal > best:
                best = bal
        res[p] = done; fin[p] = k_end
    return res, fin, tk, of, sn


race_nb = nb.njit(parallel=True, cache=True)(_race_impl)


def run_cell(T, rule, bound, demean, n_paths, horizon=1500, mean_block=5.0, seed0=243_000, day_map=None):
    dm = np.arange(T['n_days'], dtype=np.int64) if day_map is None else np.asarray(day_map, np.int64)
    res, fin, tk, of, sn = race_nb(T['g_net'], T['g_risk'], T['g_mae'], T['ev_type'], T['ev_ref'], T['d_ev0'], T['d_ev1'], T['seg_ncand'],
                                   T['seg_cand'], T['seg_tab0'], T['tab'], dm, int(n_paths), int(horizon), float(mean_block), int(seed0),
                                   int(RULE_CODE[rule]), int(BOUND_CODE[bound]), float(demean), FLOOR, FLOOR_CAP, TARGET)
    won, lost = res == 1, res == 2
    finished = fin[won | lost]
    return dict(p_pass=float(won.mean()), p_bust=float(lost.mean()), p_unres=float((res == 0).mean()),
                p_pass_60=float((won & (fin <= 60)).mean()), p_pass_120=float((won & (fin <= 120)).mean()), p_pass_250=float((won & (fin <= 250)).mean()),
                p_bust_60=float((lost & (fin <= 60)).mean()),
                median_sessions=(float(np.median(finished)) if len(finished) else None),
                take_share=(float(tk.sum() / of.sum()) if of.sum() else None), taken_mean_net=(float(sn.sum() / tk.sum()) if tk.sum() else 0.0),
                n_paths=int(n_paths))


def own_demean(T, rule, bound, n_paths, mean_block, day_map=None, seed0=243_000):
    """The rule's own kept stream centred at zero: engine rules = the mean of their trades over the window; path rules = the mean net of
    the trades they TAKE (one pass as is, then that mean). Subset-selection EV cannot leak into P(pass)."""
    if RULE_CODE[rule] == 0:
        if day_map is None:
            return float(T['g_net'].mean()) if len(T['g_net']) else 0.0
        dn = T['day_net'][np.asarray(day_map)].sum(); nt = T['day_ntr'][np.asarray(day_map)].sum()
        return float(dn / nt) if nt else 0.0
    return run_cell(T, rule, bound, 0.0, n_paths, mean_block=mean_block, day_map=day_map, seed0=seed0)['taken_mean_net']


def stage_export():
    """Six card-engine runs -> trade lists with MTM -> race tables (pickled). Prints identities only (totals = the card's own lines)."""
    import pickle
    import unified_account as UA
    os.makedirs(OUT_DIR, exist_ok=True)
    refusals = UA.load_sim1_refusals(refresh=False)
    C = UA.build_context(WINDOW_END)
    ident = {}
    for mode in ('today', 'as_of'):
        for er, dll in ENGINE.items():
            tr, days, idn = export(mode, dll, C, refusals)
            tr, n_nobar = add_mtm(tr)
            T = build_tables(tr, days)
            tr.drop(columns=['mtm_t', 'mtm_v']).to_parquet(os.path.join(OUT_DIR, f'trades_{mode}_{er}.parquet'))
            pickle.dump(T, open(os.path.join(OUT_DIR, f'tables_{mode}_{er}.pkl'), 'wb'))
            ident[f'{mode}_{er}'] = dict(idn, sessions=len(days), trades_without_bars=n_nobar, max_open_together=T['max_open'])
            print(mode, er, json.dumps(ident[f'{mode}_{er}']), flush=True)
    json.dump(ident, open(os.path.join(OUT_DIR, 'identities.json'), 'w'), indent=1)
    return ident


def load_T(mode, er):
    import pickle
    return pickle.load(open(os.path.join(OUT_DIR, f'tables_{mode}_{er}.pkl'), 'rb'))


def table_for(mode, rule):
    return load_T(mode, rule if rule in ENGINE else 'R0')        # path rules run on R0's trade list


def diffusion_benchmark(T):
    x = T['day_net']; mu, sd = float(x.mean()), float(x.std(ddof=1))
    if sd <= 0: return None
    if abs(mu) < 1e-9: m = 2000.0
    else: m = sd * sd * (np.exp(2 * mu * FLOOR / (sd * sd)) - 1) / (2 * mu)
    return dict(mu_per_session=round(mu, 2), sd_per_session=round(sd, 2), p_pass_diffusion=round(float(np.exp(-TARGET / m)), 4) if m > 0 else 0.0)


def stage_points(n_paths=20000, blocks=(5.0, 10.0, 20.0)):
    out = {}
    for mode in ('today', 'as_of'):
        for rule in ('R0', 'E1', 'E2', 'P1', 'P2', 'P3'):
            T = table_for(mode, rule)
            for edge in ('as_is', 'own_demeaned', 'R0_demeaned'):
                for bound in ('a', 'b', 'c'):
                    for mb in blocks:
                        if mb != 5.0 and bound != 'c':
                            continue
                        if edge == 'R0_demeaned' and (bound != 'c' or mb != 5.0):
                            continue
                        dm = 0.0 if edge == 'as_is' else (own_demean(T, rule, bound, n_paths, mb) if edge == 'own_demeaned' else float(load_T(mode, 'R0')['g_net'].mean()))
                        r = run_cell(T, rule, bound, dm, n_paths, mean_block=mb)
                        r['demean'] = round(dm, 3)
                        out[f'{mode}|{rule}|{edge}|{bound}|mb{int(mb)}'] = r
            print(mode, rule, 'done', flush=True)
    return out


def stage_outer(B=500, M=2000, block=5, seed=243_243):
    """Outer window bootstrap (5.5): resample the sessions in 5-session circular blocks, then M CRN inner paths per draw, primary bound
    (c), the three primary cells; paired delta P(pass) vs R0 per draw."""
    cells = [('today', 'own_demeaned'), ('as_of', 'as_is'), ('as_of', 'own_demeaned')]
    Ts = {(mode, rule): table_for(mode, rule) for mode in ('today', 'as_of') for rule in ('R0', 'E1', 'E2', 'P1', 'P2', 'P3')}
    nd = Ts[('as_of', 'R0')]['n_days']
    rng = np.random.default_rng(seed); out = {}
    draws = []
    for b in range(B):
        starts = rng.integers(0, nd, size=-(-nd // block))
        draws.append(((starts[:, None] + np.arange(block)[None, :]) % nd).ravel()[:nd].astype(np.int64))
    for mode, edge in cells:
        pp = {r: [] for r in ('R0', 'E1', 'E2', 'P1', 'P2', 'P3')}
        for b, dmap in enumerate(draws):
            for rule in pp:
                T = Ts[(mode, rule)]
                dm = 0.0 if edge == 'as_is' else own_demean(T, rule, 'c', M, 5.0, day_map=dmap, seed0=900_000 + b * 10_000)
                pp[rule].append(run_cell(T, rule, 'c', dm, M, mean_block=5.0, day_map=dmap, seed0=900_000 + b * 10_000)['p_pass'])
            if b % 50 == 49:
                print(mode, edge, 'outer', b + 1, flush=True)
        P = {r: np.array(v) for r, v in pp.items()}
        out[f'{mode}|{edge}'] = {r: dict(p_pass_mean=round(float(P[r].mean()), 4), p_pass_ci90=[round(float(np.quantile(P[r], q)), 4) for q in (0.05, 0.95)],
                                         delta_vs_R0=None if r == 'R0' else round(float((P[r] - P['R0']).mean()), 4),
                                         delta_ci90=None if r == 'R0' else [round(float(np.quantile(P[r] - P['R0'], q)), 4) for q in (0.05, 0.95)]) for r in P}
    return out


def choose(points, outer):
    """5.6: RECOMMENDED only if delta P(pass) >= +0.05 vs R0 AND the outer 90% CI of the paired delta excludes 0 in ALL THREE primary cells
    (bound (c)), AND P(unresolved at 1,500) < 0.50 in all three; ties -> the max of min delta."""
    cells = [('today', 'own_demeaned'), ('as_of', 'as_is'), ('as_of', 'own_demeaned')]
    ok = {}
    for rule in ('E1', 'E2', 'P1', 'P2', 'P3'):
        ds, good = [], True
        for mode, edge in cells:
            pr, p0 = points[f'{mode}|{rule}|{edge}|c|mb5'], points[f'{mode}|R0|{edge}|c|mb5']
            d = pr['p_pass'] - p0['p_pass']; ci = outer[f'{mode}|{edge}'][rule]['delta_ci90']
            ds.append(d); good &= d >= 0.05 and ci[0] > 0 and pr['p_unres'] < 0.50
        ok[rule] = dict(qualifies=bool(good), min_delta=round(min(ds), 4), deltas=[round(x, 4) for x in ds])
    q = [r for r in ok if ok[r]['qualifies']]
    best = max(q, key=lambda r: ok[r]['min_delta']) if q else None
    return dict(per_rule=ok, recommended=best)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--stage', choices=['export', 'run', 'all'], default='all')
    ap.add_argument('--paths', type=int, default=20000); ap.add_argument('--outer', type=int, default=500); ap.add_argument('--inner', type=int, default=2000)
    ap.add_argument('--look-id', type=int); a = ap.parse_args()
    if a.stage in ('export', 'all'):
        stage_export()
    if a.stage in ('run', 'all'):
        if not a.look_id:
            sys.exit('--look-id required (log the look first, hr-023)')
        t0 = time.time()
        pts = stage_points(a.paths); print('points done', round(time.time() - t0), 's', flush=True)
        outer = stage_outer(a.outer, a.inner); print('outer done', round(time.time() - t0), 's', flush=True)
        ch = choose(pts, outer)
        bench = {m: diffusion_benchmark(load_T(m, 'R0')) for m in ('today', 'as_of')}
        res = dict(look_id=a.look_id, prereg='docs/B0_RISK_OF_RUIN_2K_PREREG_20261202.md', identities=json.load(open(os.path.join(OUT_DIR, 'identities.json'))),
                   points=pts, outer=outer, choice=ch, diffusion=bench, generated=datetime.datetime.now().isoformat(timespec='seconds'))
        json.dump(res, open(os.path.join(ROOT, 'scratch', 'fire_sim', 'risk_of_ruin_2k.json'), 'w'), indent=1)
        print(json.dumps(dict(choice=ch, diffusion=bench), indent=1))


if __name__ == '__main__':
    main()
