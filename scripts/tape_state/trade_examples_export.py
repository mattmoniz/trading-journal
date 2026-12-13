"""20 example stage-1 level-fight trades (row 457, amendment S trades, X_T1 = 1:1 base-hit exit) for the user's chart page.
Random RTH morning entries (09:35-11:30 ET), fixed seed, never a replay-picker day; no dates in the output.
Also writes the aggregate 'why they fail' figures over the same population. Describes only (no new test, no look).
Run: scratch/.venv/bin/python scripts/tape_state/trade_examples_export.py
"""
import json, os, sys
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tug_of_war as T, level_fight as F, chart_bubbles as CB  # noqa: E402

LF = os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight')
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'trade_examples', 'trades.json')
OUT_L = os.path.join(ROOT, 'scratch', 'tape_state', 'trade_examples', 'losers', 'trades.json')
COST = 1.0             # level_fight_hold COST (1 pt round trip); stop / market exits also pay 0.25 pt slip
RTH0 = T.RTH0
NAMES = {'PD_C': "yesterday's close", 'PD_POC': "yesterday's busiest price", 'PD_VAH': "yesterday's value high", 'PD_VAL': "yesterday's value low",
         'RTH_OPEN': "today's open", 'PD_L': "yesterday's low", 'PD_H': "yesterday's high", 'W_OPEN': "the week's open", 'ON_H': 'overnight high',
         'ON_L': 'overnight low', 'IB_L': 'first-hour low', 'IB_H': 'first-hour high', 'PW_VAH': "last week's value high", 'PW_POC': "last week's busiest price",
         'PW_VAL': "last week's value low", 'PW_L': "last week's low", 'PW_H': "last week's high", 'PM_H': "last month's high", 'PM_L': "last month's low"}
clk = lambda s: f"{(int(s) // 3600 + 18) % 24:02d}:{int(s) % 3600 // 60:02d}"


def path(days, r):
    D = days.get(r.td)
    if D is None: return None
    sec = D['sec']; a = int(np.searchsorted(sec, r.entry_s)); z = int(np.searchsorted(sec, (r.exit_s // 60) * 60))
    wd = int(r.win_dir)
    if z <= a: seg_h = seg_l = np.array([r.entry])
    else: seg_h, seg_l = D['h'][a:z], D['l'][a:z]
    fav = (seg_h.max() - r.entry) if wd > 0 else (r.entry - seg_l.min())
    adv = (r.entry - seg_l.min()) if wd > 0 else (seg_h.max() - r.entry)
    # after the exit: did a stopped trade reach its ORIGINAL target within 60 min; did a base hit run one more risk-unit within 30 min
    tgt = r.entry + wd * r.stop_pts; b = int(np.searchsorted(sec, (r.exit_s // 60) * 60 + 60))
    c60 = int(np.searchsorted(sec, (r.exit_s // 60) * 60 + 3600, 'right')); c30 = int(np.searchsorted(sec, (r.exit_s // 60) * 60 + 1800, 'right'))
    back = bool(c60 > b and ((D['h'][b:c60].max() >= tgt) if wd > 0 else (D['l'][b:c60].min() <= tgt)))
    ext = tgt + wd * r.stop_pts
    more = bool(c30 > b and ((D['h'][b:c30].max() >= ext) if wd > 0 else (D['l'][b:c30].min() <= ext)))
    return D, max(fav, 0.0), max(adv, 0.0), back, more



def record(days, r, n):
    D, fav, adv, back, more = path(days, r)
    wd = int(r.win_dir); sec = D['sec']
    x_px = (r.entry + wd * r.stop_pts) if r.X_T1_kind == 'TARGET' else (r.entry + wd * (r.X_T1 + COST))
    tgt = r.entry + wd * r.stop_pts
    s0 = r.t * 60 - 30 * 60; s1 = (r.exit_s // 60) * 60 + 20 * 60
    a = int(np.searchsorted(sec, s0)); z = int(np.searchsorted(sec, s1, 'right'))
    bars = [[int(sec[i] // 60 - r.t), round(D['o'][i], 2), round(D['h'][i], 2), round(D['l'][i], 2), round(D['c'][i], 2), int(D['v'][i]),
             int(D['buy'][i] - D['sell'][i])] for i in range(a, z)]
    mins = (r.exit_s - r.entry_s) / 60
    # what happened in the 20 min after the exit
    e2 = int(np.searchsorted(sec, (r.exit_s // 60) * 60 + 60)); e3 = int(np.searchsorted(sec, (r.exit_s // 60) * 60 + 20 * 60, 'right'))
    after_fav = after_adv = 0.0
    if e3 > e2:
        hh, ll = D['h'][e2:e3].max(), D['l'][e2:e3].min()
        after_fav = (hh - x_px) if wd > 0 else (x_px - ll); after_adv = (x_px - ll) if wd > 0 else (hh - x_px)
    return {'n': n, 'side': 'long' if wd > 0 else 'short', 'res': 'break' if r.res == 'BREAK' else 'hold',
                'touch_n': int(r.touch_n), 'levels': [NAMES.get(k, k) for k in r.names.split(',')],
                'lo': r.lo, 'hi': r.hi, 'touch_m': 0, 'res_m': int(r.t_res - r.t), 'entry_m': int(r.t_res + 1 - r.t),
                'exit_m': round(float(r.exit_s / 60 - r.t), 2), 'entry': r.entry, 'stop': round(float(r.stop), 2), 'target': round(float(tgt), 2),
                'exit': round(float(x_px), 2), 'kind': r.X_T1_kind, 'net': round(float(r.X_T1), 2), 'risk': round(float(r.stop_pts), 2),
                'adr': round(float(r.adr), 1), 'mins': round(float(mins), 1), 'fav': round(float(fav), 2), 'adv': round(float(adv), 2),
                'back': back, 'more': more, 'after_fav': round(float(after_fav), 2), 'after_adv': round(float(after_adv), 2),
                'touch_clock': clk(r.t * 60), 'entry_clock': clk(r.entry_s), 'exit_clock': clk((r.exit_s // 60) * 60), 'bars': bars,
                'bub': CB.bubbles_for(r.td, int(r.t), bars[0][0], bars[-1][0] + 1) if bars else []}


def load_pool():
    """All LEARN S trades with their episode fields; the RTH-morning (09:35-11:30 entry) subset; that subset minus replay-picker days."""
    H = pd.read_parquet(os.path.join(LF, 'hold_learn.parquet'))
    E = pd.read_parquet(os.path.join(LF, 'learn_episodes.parquet'))
    E['eid'] = E.td + '#' + E.t.astype(int).astype(str); E = E[~E.eid.duplicated(keep=False)]
    X = H.merge(E[['eid', 't', 'lo', 'hi', 'names', 't_res', 'stop']], on='eid', how='inner', validate='one_to_one')
    X['entry_s'] = (X.t_res + 1) * 60
    X['t0'] = X.e_us - X.entry_s * 1_000_000
    X['exit_s'] = (X.X_T1_us - X.t0) / 1e6
    rp = {v['date'] for v in json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', 'replay_picker', 'day_map.json'))).values() if isinstance(v, dict)}
    morn = X[(X.sess == 'RTH') & (X.entry_s >= RTH0 + 300) & (X.entry_s <= RTH0 + 7200)]
    pool = morn[~morn.td.isin(rp)].sort_values('eid').reset_index(drop=True)
    days, _ = T.load_days()
    return X, morn, pool, days


def main():
    print('look', F.log_look('Row 457 chart page: 20 example S trades (X_T1 base-hit exit, RTH 09:35-11:30, 10 wins + 10 stops) + described after-exit paths; display only, no test',
                             'level_fight hold_learn.parquet + NQ minutes', 0))
    X, morn, pool, days = load_pool()

    # aggregate over the whole RTH-morning population (minute-bar MFE, so 'about')
    agg_rows = []
    for r in morn.itertuples():
        p = path(days, r)
        if p is None: continue
        agg_rows.append({'back': p[3], 'more': p[4], 'kind': r.X_T1_kind, 'net': r.X_T1, 'fav_r': p[1] / r.stop_pts, 'mins': (r.exit_s - r.entry_s) / 60, 'stop_pts': r.stop_pts, 'adr': r.adr})
    A = pd.DataFrame(agg_rows)
    st = A[A.kind == 'STOP']; tg = A[A.kind == 'TARGET']
    agg = {'n': int(len(A)), 'n_all': int(len(X)), 'win': round(float((A.kind == 'TARGET').mean()) * 100, 1),
           'stop': round(float((A.kind == 'STOP').mean()) * 100, 1), 'cap': round(float((A.kind == 'CAP').mean()) * 100, 1),
           'avg_win': round(float(tg.net.mean()), 1), 'avg_loss': round(float(st.net.mean()), 1), 'avg_net': round(float(A.net.mean()), 2),
           'gross': round(float(A.net.mean() + COST + 0.25 * (A.kind != 'TARGET').mean()), 2), 'cost': COST,
           'stop_half_first': round(float((st.fav_r >= 0.5).mean()) * 100, 1), 'stop_fast5': round(float((st.mins <= 5).mean()) * 100, 1),
           'stop_med_min': round(float(st.mins.median()), 1), 'tgt_med_min': round(float(tg.mins.median()), 1),
           'risk_med': round(float(A.stop_pts.median()), 1), 'risk_adr_med': round(float((A.stop_pts / A.adr).median()) * 100, 1),
           'stop_then_target60': round(float(st.back.mean()) * 100, 1), 'win_then_more30': round(float(tg.more.mean()) * 100, 1),
           'all_win': round(float((X.X_T1_kind == 'TARGET').mean()) * 100, 1), 'all_net': round(float(X.X_T1.mean()), 2)}

    rng = np.random.default_rng(20261211)
    # stratified to the population's own mix (about half base hits, half stops): 10 + 10, so the page is not a lucky or unlucky draw
    pick = pd.concat([pool[pool.X_T1_kind == k].sample(10, random_state=rng.integers(1 << 31)) for k in ('TARGET', 'STOP')])
    pick = pick.iloc[rng.permutation(len(pick))]
    out = []
    for r in pick.itertuples():
        out.append(record(days, r, len(out) + 1))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({'agg': agg, 'trades': out}, open(OUT, 'w'), separators=(',', ':'))
    print(json.dumps(agg)); print('pool', len(pool), 'kinds', pd.Series([t['kind'] for t in out]).value_counts().to_dict(), 'bytes', os.path.getsize(OUT))


def loss_type(fav, risk, mins):
    return 'worked' if fav >= 0.5 * risk else ('fast' if mins <= 5 else 'grind')


def losers(n=100):
    """n stopped trades at random from the RTH-morning pool (never a picker day) + what ALL morning trades' stops have in common. Display only."""
    print('look', F.log_look(f'Row 457 chart page 2: {n} random STOPPED S trades (X_T1, RTH 09:35-11:30) + stop share by trait over all morning trades; display only, no test',
                             'level_fight hold_learn.parquet + NQ minutes', 0))
    X, morn, pool, days = load_pool(); rows = []
    for r in morn.itertuples():
        p = path(days, r)
        if p is None: continue
        mins = (r.exit_s - r.entry_s) / 60; em = (r.entry_s - RTH0) / 60
        rows.append({'kind': r.X_T1_kind, 'net': r.X_T1, 'back': p[3], 'ltype': loss_type(p[1], r.stop_pts, mins) if r.X_T1_kind == 'STOP' else None,
                     'Entry time': '09:35-09:59' if em < 30 else ('10:00-10:29' if em < 60 else '10:30-11:30'),
                     'Levels stacked in the band': '1' if len(r.names.split(',')) == 1 else ('2' if len(r.names.split(',')) == 2 else '3 or more'),
                     'Touch number': '1st' if r.touch_n == 1 else ('2nd-3rd' if r.touch_n <= 3 else '4th or later'),
                     'Level broke or held': 'broke' if r.res == 'BREAK' else 'held', 'Side': 'long' if r.win_dir > 0 else 'short',
                     'Fight length': 'under 5 min' if r.t_res - r.t < 5 else ('5-15 min' if r.t_res - r.t < 15 else '15 min or more'),
                     'Risk vs day size': 'small (<6% of ADR)' if r.stop_pts / r.adr < .06 else ('medium (6-10%)' if r.stop_pts / r.adr < .10 else 'large (10%+)')})
    A = pd.DataFrame(rows); A['stop'] = A.kind == 'STOP'; st = A[A.stop]
    traits = {}
    for col in ['Entry time', 'Levels stacked in the band', 'Touch number', 'Level broke or held', 'Side', 'Fight length', 'Risk vs day size']:
        traits[col] = [{'v': k, 'n': int(len(g)), 'stop_pct': round(float(g.stop.mean()) * 100, 1), 'net': round(float(g.net.mean()), 2)} for k, g in A.groupby(col, sort=True)]
    agg = {'n': int(len(A)), 'n_stop': int(len(st)), 'stop_pct': round(float(A.stop.mean()) * 100, 1), 'avg_net': round(float(A.net.mean()), 2),
           'avg_loss': round(float(st.net.mean()), 1), 'types': {k: round(float((st.ltype == k).mean()) * 100, 1) for k in ('fast', 'grind', 'worked')},
           'back_pct': round(float(st.back.mean()) * 100, 1), 'traits': traits}
    rng = np.random.default_rng(20261212); P = pool[pool.X_T1_kind == 'STOP']
    pick = P.sample(n, random_state=rng.integers(1 << 31)).sort_values(['td', 'entry_s'])
    pick = pick.iloc[rng.permutation(len(pick))]
    out = [record(days, r, k + 1) for k, r in enumerate(pick.itertuples())]
    for k, r in enumerate(pick.itertuples()):   # zoomed-out views (6 h / 24 h), fetched by the page on demand
        CB.write_context(os.path.join(os.path.join(ROOT, 'scratch', 'tape_state', 'trade_examples', 'losers', 'ctx'), f't{k + 1}.json'), r.td, int(r.t), int((r.exit_s // 60) - r.t) + 20)
    for t in out: t['ltype'] = loss_type(t['fav'], t['risk'], t['mins'])
    os.makedirs(os.path.dirname(OUT_L), exist_ok=True); json.dump({'agg': agg, 'trades': out}, open(OUT_L, 'w'), separators=(',', ':'))
    print(json.dumps({k: v for k, v in agg.items() if k != 'traits'}), 'bytes', os.path.getsize(OUT_L))
    for col, v in traits.items(): print(col, [(x['v'], x['n'], x['stop_pct']) for x in v])


if __name__ == '__main__':
    losers(int(sys.argv[2]) if len(sys.argv) > 2 else 100) if sys.argv[1:2] == ['--losers'] else main()
