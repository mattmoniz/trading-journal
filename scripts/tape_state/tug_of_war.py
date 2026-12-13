"""Register row 446: the tug-of-war at a turn. Does the side that keeps winning the rounds (higher pullbacks defended, pushes gaining ground) take off?
Prereg docs/TAPELENS_TUG_OF_WAR_PREREG_20261210.md (frozen before outcomes). Part A = the day's legs (describe), B = rounds on price + delta
(959 days of NQ minute bars, LEARN 2/3 -> one frozen cell per session -> CHECK 1/3), C = the book (row 255 Sierra-rule pull / stack minutes) inside
the chosen cell, described only. Minute bars are stamped at their start (cv-118); a swing is confirmed at a minute's close and traded at the next open.
Usage: scratch/.venv/bin/python scripts/tape_state/tug_of_war.py   (logs its look first, hr-023)"""
import os, sys, json, glob, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import store
from validate import block_ci
FAMILY = 'tug_of_war_rounds_20261210'
MIN_PATH = os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'); PS_DIR = os.path.join(ROOT, 'scratch', 'pull_stack')
OUT = os.path.join(ROOT, 'scratch', 'tape_state'); TICK = 0.25; USD_PT = 2.0; RT = 2.0
RTH0, RTH1 = 55800, 79200                     # 09:30 / 16:00 ET in seconds from the 18:00 open (cv-119)
R_ROUND, R_LEG, L_FRAC, LEVEL_BAND, HOLD_MIN = 0.04, 1 / 6, 1 / 3, 0.05, 90


def log_look():
    look = {'family': FAMILY, 'dataWindow': 'NQ minute bars 2023-03..2026-12 (LEARN 2/3, CHECK 1/3) + pull_stack minutes 2026-06..12-02', 'kind': 'EXPLORE', 'tests': 2,
            'label': 'Row 446 tug-of-war rounds: legs map, rounds won -> take-off, one frozen cell per session on CHECK, book described',
            'script': 'scripts/tape_state/tug_of_war.py', 'prereg': 'docs/TAPELENS_TUG_OF_WAR_PREREG_20261210.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def zigzag(h, l, c, r):
    """Causal zigzag: a swing is confirmed at the close of the minute whose close is r beyond the extreme. Returns [(kind, price, ext_idx, conf_idx)].
    After a confirmed high the running low restarts from the bars after the high (the high bar's own low may have come before its high)."""
    out = []; d = 0; hi, hi_i, lo, lo_i = h[0], 0, l[0], 0
    for i in range(len(c)):
        if d >= 0 and h[i] > hi: hi, hi_i = h[i], i
        if d <= 0 and l[i] < lo: lo, lo_i = l[i], i
        up_conf = d <= 0 and c[i] >= lo + r; dn_conf = d >= 0 and c[i] <= hi - r
        if up_conf and dn_conf: up_conf, dn_conf = (lo_i >= hi_i), (hi_i > lo_i)     # session start only: the more recent extreme wins
        if dn_conf:
            out.append(('H', hi, hi_i, i)); d = -1
            k0 = hi_i + 1 if hi_i < i else i; k = k0 + int(np.argmin(l[k0:i + 1])); lo, lo_i = l[k], k
        elif up_conf:
            out.append(('L', lo, lo_i, i)); d = 1
            k0 = lo_i + 1 if lo_i < i else i; k = k0 + int(np.argmax(h[k0:i + 1])); hi, hi_i = h[k], k
    return out


def sess_of(sec): return 'RTH' if RTH0 <= sec < RTH1 else 'GLX'


def cut_sec(sec):
    if RTH0 <= sec < RTH1: return RTH1 - 120          # exit by the close of the 15:58 bar
    if sec < RTH0: return RTH0 - 60                    # overnight: by the close of the 09:29 bar
    return 82800 - 60                                  # after 16:00: by the 16:59 bar


def walk(D, e, side, entry, stop, tgt):
    """Minute walk from bar e (entry at its open). Stop first when a bar touches both; a stop gapped through fills at the open (cv-030)."""
    s0 = D['sec'][e]; last = min(s0 + (HOLD_MIN - 1) * 60, cut_sec(s0)); j = e; n = len(D['sec'])
    while j < n and D['sec'][j] <= last:
        o, h, l = D['o'][j], D['h'][j], D['l'][j]
        if side > 0:
            if l <= stop: return (o if o < stop else stop), 'STOP'
            if h >= tgt: return (o if o > tgt else tgt), 'TGT'
        else:
            if h >= stop: return (o if o > stop else stop), 'STOP'
            if l <= tgt: return (o if o < tgt else tgt), 'TGT'
        j += 1
    return D['c'][max(e, j - 1)], 'TIME'


def day_t(vals_by_day):
    g = pd.Series(vals_by_day).dropna()
    if len(g) < 5: return {'days': int(len(g))}
    se = g.std(ddof=1) / np.sqrt(len(g))
    return {'days': int(len(g)), 'mean': round(float(g.mean()), 2), 'ci90': [round(v, 2) for v in block_ci(g.to_numpy(), mean_block=1)], 't': round(float(g.mean() / se), 2) if se > 0 else None}
def load_days():
    M = pd.read_parquet(MIN_PATH).sort_values(['date', 'sec'], kind='stable'); days = {}
    for d, g in M.groupby('date', sort=True):
        D = {k: g[k].to_numpy(float) for k in ('o', 'h', 'l', 'c', 'v', 'buy', 'sell')}; D['sec'] = g['sec'].to_numpy(np.int64)
        D['ev_miss'] = bool(g['evening_missing'].iloc[0]); days[d] = D
    dl = sorted(days); rng = {d: days[d]['h'].max() - days[d]['l'].min() for d in dl}
    for k, d in enumerate(dl):
        D = days[d]; prior = [rng[x] for x in dl[:k] if not days[x]['ev_miss']][-20:]
        D['adr'] = float(np.mean(prior)) if len(prior) == 20 else np.nan
        D['lv_prior'] = []
        if k > 0:
            P = days[dl[k - 1]]; m = (P['sec'] >= RTH0) & (P['sec'] < RTH1)
            if m.any(): D['lv_prior'] = [P['h'][m].max(), P['l'][m].min(), P['c'][m][-1]]
        on = D['sec'] < RTH0; rth = D['sec'] >= RTH0
        D['lv_rth'] = ([D['h'][on].max(), D['l'][on].min()] if on.any() else []) + ([D['o'][rth][0]] if rth.any() else [])
    return days, dl


def levels_at(D, sec): return D['lv_prior'] + (D['lv_rth'] if sec >= RTH0 else [])


def candidates(d, D):
    adr = D['adr']; r = R_ROUND * adr; L = L_FRAC * adr; h, l, c, o, sec = D['h'], D['l'], D['c'], D['o'], D['sec']
    sw = zigzag(h, l, c, r); chi = np.maximum.accumulate(h); clo = np.minimum.accumulate(l); dlt = D['buy'] - D['sell']; rows = []
    for n in range(3, len(sw)):
        kind, px, xi, ci = sw[n]; side = 1 if kind == 'L' else -1
        if sw[n - 2][0] != kind or sw[n - 1][0] == kind: continue
        if not ((px > sw[n - 2][1]) if side > 0 else (px < sw[n - 2][1])): continue
        e = ci + 1
        if e >= len(sec) or sec[e] - sec[ci] != 60 or sec[e] > cut_sec(sec[e]): continue
        won = 0; j = n
        while j - 3 >= 0 and side * (sw[j][1] - sw[j - 2][1]) > 0 and side * (sw[j - 1][1] - sw[j - 3][1]) > 0: won += 1; j -= 2
        progress = side * (sw[n - 1][1] - sw[n - 1 - 2 * won][1]) / adr if won else 0.0
        pb_prev = abs(sw[n - 3][1] - sw[n - 2][1]); pb_ratio = abs(sw[n - 1][1] - px) / pb_prev if pb_prev > 0 else np.nan
        a0 = sw[n - 6][2] if n >= 6 else 0; vv = D['v'][a0:ci + 1].sum(); delta_rounds = side * dlt[a0:ci + 1].sum() / vv if vv else 0.0
        p0 = sw[n - 1][2]; vp = D['v'][p0:xi + 1].sum(); delta_pb = side * dlt[p0:xi + 1].sum() / vp if vp else 0.0
        k0 = sw[n - 2 * max(won, 1)][3]; speed = (sec[ci] - sec[k0]) / 60 / max(won, 1)
        st = sw[n - 2 * won] if won else sw[n]; lv = levels_at(D, sec[st[2]])
        at_level = bool(lv) and min(abs(st[1] - x) for x in lv) <= LEVEL_BAND * adr
        entry = o[e] + side * TICK; stop = px - side * TICK; dist = side * (entry - stop)
        if dist <= 0: continue
        ex, how = walk(D, e, side, entry, stop, entry + side * L)
        ep = o[e] - side * TICK; exo, _ = walk(D, e, -side, ep, ep + side * dist, ep - side * L)
        rows.append({'td': d, 'sess': sess_of(sec[e]), 'side': side, 'won': won, 'progress': progress, 'pb_ratio': pb_ratio, 'delta_rounds': delta_rounds,
                     'delta_pb': delta_pb, 'speed': speed, 'at_level': at_level, 'range_so_far': (chi[ci] - clo[ci]) / adr, 'hour': int((sec[ci] // 3600 + 18) % 24),
                     'stop_pts': dist, 'L_pts': L, 'usd': side * (ex - entry) * USD_PT - RT, 'usd_o': -side * (exo - ep) * USD_PT - RT, 'how': how,
                     'takeoff': how == 'TGT', 'pb_from_sec': int(sec[p0]), 'pb_to_sec': int(sec[xi])})
    return rows


def legs_and_telegraph(d, D):
    adr = D['adr']; L = L_FRAC * adr; h, l, c, sec = D['h'], D['l'], D['c'], D['sec']
    sw = zigzag(h, l, c, R_LEG * adr); legs = []
    pts = [(k, p, xi) for k, p, xi, _ in sw]
    if sw:      # the open last leg: the running extreme after the last confirmed swing
        k, p, xi, ci = sw[-1]
        if k == 'L': j = xi + int(np.argmax(h[xi:])); pts.append(('H', h[j], j))
        else: j = xi + int(np.argmin(l[xi:])); pts.append(('L', l[j], j))
    for a, b in zip(pts[:-1], pts[1:]):
        if abs(b[1] - a[1]) >= L:
            lv = levels_at(D, sec[a[2]])
            legs.append({'td': d, 'start_hour': int((sec[a[2]] // 3600 + 18) % 24), 'sess': sess_of(sec[a[2]]), 'size_adr': abs(b[1] - a[1]) / adr,
                         'minutes': int((sec[b[2]] - sec[a[2]]) / 60), 'at_level': bool(lv) and min(abs(a[1] - x) for x in lv) <= LEVEL_BAND * adr})
    tel = []; chi = np.maximum.accumulate(h); clo = np.minimum.accumulate(l)
    for k, px, xi, ci in zigzag(h, l, c, R_ROUND * adr):
        side = 1 if k == 'L' else -1
        for X in (0.10, 0.15, 0.20, 0.25):
            fav = (h[ci:] - px) if side > 0 else (px - l[ci:])
            hit = np.nonzero(fav >= X * adr)[0]
            if not len(hit): continue
            j = ci + hit[0]; z = j + int(np.searchsorted(sec[j:], cut_sec(sec[j]), 'right'))
            if z <= j: continue
            adv = (l[j:z] <= px) if side > 0 else (h[j:z] >= px); adv[0] = False
            tgt = (h[j:z] >= px + L) if side > 0 else (l[j:z] <= px - L)
            ia = np.argmax(adv) if adv.any() else 10 ** 9; it = np.argmax(tgt) if tgt.any() else 10 ** 9
            res = None if ia == it == 10 ** 9 else bool(it < ia)
            tel.append({'td': d, 'X': X, 'sess': sess_of(sec[j]), 'range_so_far': (chi[j] - clo[j]) / adr, 'reached': res})
    return legs, tel


def table(df, by):
    g = df.groupby(by, observed=True)
    return {str(k): {'n': int(len(x)), 'takeoff_pct': round(100 * float(x.takeoff.mean()), 1), 'usd': round(float(x.usd.mean()), 2), 'placebo_usd': round(float(x.usd_o.mean()), 2),
                     'stop_pts_med': round(float(x.stop_pts.median()), 1)} for k, x in g}


def judge(x, days_sorted):
    if not len(x): return {'n': 0}
    u = x.usd.to_numpy(); o = x.usd_o.to_numpy(); rng = np.random.default_rng(0)
    draws = np.array([np.where(rng.random(len(u)) < 0.5, u, o).mean() for _ in range(1000)])
    half = days_sorted[len(days_sorted) // 2]
    return {'n': int(len(x)), 'usd': round(float(u.mean()), 2), 'takeoff_pct': round(100 * float(x.takeoff.mean()), 1), 'stopped_pct': round(100 * float((x.how == 'STOP').mean()), 1),
            'day': day_t(x.groupby('td').usd.mean()), 'placebo_beaten_pct': round(100 * float((u.mean() > draws).mean()), 1), 'placebo_usd': round(float(o.mean()), 2),
            'half1_usd': round(float(x[x.td < half].usd.mean()), 2) if (x.td < half).any() else None, 'half2_usd': round(float(x[x.td >= half].usd.mean()), 2) if (x.td >= half).any() else None}


def main():
    look_id = log_look(); print('look', look_id, flush=True)
    days, dl = load_days(); elig = [d for d in dl if not np.isnan(days[d]['adr'])]
    nL = int(round(len(elig) * 2 / 3)); learn, check = set(elig[:nL]), elig[nL:]
    rows, legs, tel = [], [], []
    for d in elig:
        D = days[d]; rows += candidates(d, D); lg, tl = legs_and_telegraph(d, D); legs += lg; tel += tl
    df = pd.DataFrame(rows); df['part'] = np.where(df.td.isin(learn), 'LEARN', 'CHECK')
    res = {'look_id': look_id, 'dates': [elig[0], elig[-1]], 'learn': [elig[0], elig[nL - 1]], 'check': [check[0], check[-1]], 'n_candidates': int(len(df))}
    # ---- Part A: the forest
    lg = pd.DataFrame(legs); te = pd.DataFrame(tel)
    rng_final = {d: (days[d]['h'].max() - days[d]['l'].min()) / days[d]['adr'] for d in elig}
    per_day = lg.groupby('td').size().reindex(elig, fill_value=0); per_day_rth = lg[lg.sess == 'RTH'].groupby('td').size().reindex(elig, fill_value=0)
    terc = pd.qcut(pd.Series(rng_final), 3, labels=['slow', 'mid', 'wide'])
    res['A_legs'] = {'legs_per_day_dist': per_day.value_counts().sort_index().to_dict(), 'rth_legs_per_day_dist': per_day_rth.value_counts().sort_index().to_dict(),
                     'legs_per_day_by_final_range (hindsight, describe)': per_day.groupby(terc).mean().round(2).to_dict(),
                     'leg_size_adr_median': round(float(lg.size_adr.median()), 2), 'leg_minutes_median': int(lg.minutes.median()),
                     'start_hour_share_pct': (100 * lg.start_hour.value_counts(normalize=True).sort_index()).round(1).to_dict(),
                     'leg_starts_at_level_pct': round(100 * float(lg.at_level.mean()), 1)}
    te = te.dropna(subset=['reached']); te['rs_terc'] = pd.qcut(te.range_so_far, 3, labels=['slow so far', 'mid', 'wide so far'])
    res['A_telegraph'] = {f'{X}|{s}': {'n': int(len(x)), 'reach_L_pct': round(100 * float(x.reached.mean()), 1),
                          'by_day_so_far': x.groupby('rs_terc', observed=True).reached.mean().mul(100).round(1).to_dict()} for (X, s), x in te.groupby(['X', 'sess'])}
    # ---- Part B: LEARN description + one frozen cell per session
    Lr = df[df.part == 'LEARN'].copy()
    q = Lr.groupby('hour').range_so_far.quantile(2 / 3).to_dict(); df['top_regime'] = [rs >= q.get(hr, np.inf) for rs, hr in zip(df.range_so_far, df.hour)]
    Lr = df[df.part == 'LEARN'].copy(); Ck = df[df.part == 'CHECK'].copy()
    for f in ('delta_pb', 'pb_ratio', 'speed', 'progress', 'range_so_far'): Lr[f + '_t'] = pd.qcut(Lr[f].rank(method='first'), 3, labels=['low', 'mid', 'high'])
    Lr['won_b'] = Lr.won.clip(upper=4); Lr['dr_agree'] = Lr.delta_rounds > 0
    res['B_learn'] = {}; res['B_chosen'] = {}; res['B_check'] = {}; res['B_learn_grid'] = {}
    for s in ('RTH', 'GLX'):
        x = Lr[Lr.sess == s]
        res['B_learn'][s] = {'all': table(x.assign(a=1), 'a'), 'won': table(x, 'won_b'), 'delta_rounds_agrees': table(x, 'dr_agree'), 'at_level': table(x, 'at_level'),
                             'top_regime': table(x, 'top_regime'), **{f: table(x, f + '_t') for f in ('delta_pb', 'pb_ratio', 'speed', 'progress', 'range_so_far')}}
        grid = []
        for wm in (1, 2, 3):
            for da in (False, True):
                for rg in (False, True):
                    m = (x.won >= wm) & ((x.delta_rounds > 0) if da else True) & (x.top_regime if rg else True)
                    grid.append({'won_min': wm, 'delta_agrees': da, 'top_regime': rg, 'n': int(m.sum()), 'usd': round(float(x[m].usd.mean()), 2) if m.any() else None})
        res['B_learn_grid'][s] = grid
        ok = [g for g in grid if g['n'] >= 200 and g['usd'] is not None]
        if not ok: res['B_chosen'][s] = None; continue
        best = max(ok, key=lambda g: g['usd']); res['B_chosen'][s] = best
        cx = Ck[Ck.sess == s]; m = (cx.won >= best['won_min']) & ((cx.delta_rounds > 0) if best['delta_agrees'] else True) & (cx.top_regime if best['top_regime'] else True)
        res['B_check'][s] = {'cell': judge(cx[m], check), 'all_candidates': judge(cx, check)}
        j = res['B_check'][s]['cell']; t = j.get('day', {}).get('t')
        j['PASS'] = bool(j.get('usd', -1) > 0 and t is not None and t >= 2 and j['placebo_beaten_pct'] >= 90 and (j['half1_usd'] or -1) > 0 and (j['half2_usd'] or -1) > 0)
    # ---- Part C: the book inside the chosen cell (and all won>=1), described only
    ps = {}
    for f in sorted(glob.glob(os.path.join(PS_DIR, '20*.parquet'))):
        z = pd.read_parquet(f, columns=['ts_min_us', 'pull_bid_5', 'pull_ask_5', 'valid']); ps[os.path.basename(f)[:10]] = z.set_index('ts_min_us')
    def book_net(r):
        z = ps.get(r.td)
        if z is None: return np.nan
        t0 = store.session_open_utc_us(r.td); idx = [t0 + s * 1_000_000 for s in range(r.pb_from_sec, r.pb_to_sec + 60, 60)]
        w = z.reindex(idx)
        if w.valid.isna().any() or not w.valid.all(): return np.nan
        return r.side * float((w.pull_bid_5 - w.pull_ask_5).sum())
    res['C_book'] = {}
    for s in ('RTH', 'GLX'):
        best = res['B_chosen'].get(s)
        for nm, sel in (('chosen_cell', best), ('won>=1', {'won_min': 1, 'delta_agrees': False, 'top_regime': False})):
            if sel is None: continue
            x = df[(df.sess == s) & df.td.isin(ps.keys())]
            x = x[(x.won >= sel['won_min']) & ((x.delta_rounds > 0) if sel['delta_agrees'] else True) & (x.top_regime if sel['top_regime'] else True)].copy()
            if not len(x): continue
            x['book_net'] = [book_net(r) for r in x.itertuples()]; x = x.dropna(subset=['book_net'])
            bd = sorted(x.td.unique())
            if len(bd) < 10: res['C_book'][f'{s}|{nm}'] = {'days': len(bd), 'n': len(x)}; continue
            h1 = x[x.td < bd[len(bd) // 2]]; h2 = x[x.td >= bd[len(bd) // 2]]; cut = np.quantile(h1.book_net, [1 / 3, 2 / 3])
            h2 = h2.assign(bt=np.digitize(h2.book_net, cut)); full = x.assign(bt=pd.qcut(x.book_net.rank(method='first'), 3, labels=False))
            res['C_book'][f'{s}|{nm}'] = {'days': len(bd), 'n': int(len(x)), 'second_half_by_book_tercile (cut from first half)': table(h2, 'bt'), 'all_days_by_book_tercile': table(full, 'bt')}
    df.to_parquet(os.path.join(OUT, 'tug_of_war_rows.parquet')); lg.to_parquet(os.path.join(OUT, 'tug_of_war_legs.parquet'))
    json.dump(res, open(os.path.join(OUT, 'tug_of_war.json'), 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('look_id', 'dates', 'learn', 'check', 'n_candidates', 'A_legs', 'B_chosen', 'B_check')}, indent=1, default=str))


if __name__ == '__main__':
    main()
