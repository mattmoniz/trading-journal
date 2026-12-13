"""Register row 447: the fight in the ticks. Bouts of a tick zigzag (rb = 0.012 ADR20) inside a fight (>= 4 bouts within a 4 x rb span); a long
candidate is a defended higher low while the bulls lead (net progress > 0 and faster up bouts). Speed, anger (contracts/s), heat, delta flip, level,
VIX1D regime as features; LEARN 2/3 -> one frozen cell per session -> CHECK 1/3 (same split as row 446); book (TapeLens 500-contract bars) described.
Prereg docs/TAPELENS_TICK_FIGHT_PREREG_20261210.md. Usage: scratch/.venv/bin/python scripts/tape_state/tick_fight.py  (logs its look first, hr-023)"""
import os, sys, json, glob, subprocess, math
import numpy as np, pandas as pd
from numba import njit
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'vx_flow')): sys.path.insert(0, p)
import store
import tug_of_war as T
FAMILY = 'tick_fight_20261210'; OUT = T.OUT; TICK = 0.25; LAT_US = 250_000
RB, FIGHT_W, MIN_BOUTS, HOLD_MIN = 0.012, 4.0, 4, 90


def log_look():
    look = {'family': FAMILY, 'dataWindow': 'NQ ticks 2023-04..2026-12 (LEARN 2/3, CHECK 1/3 as row 446) + TapeLens bars 2026-07-10..12-09 + VIX1D/VIX closes', 'kind': 'EXPLORE', 'tests': 2,
            'label': 'Row 447 tick fight: bouts / speed / anger / progress at levels, VIX1D prepared days; one frozen cell per session on CHECK; book described',
            'script': 'scripts/tape_state/tick_fight.py', 'prereg': 'docs/TAPELENS_TICK_FIGHT_PREREG_20261210.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


@njit(cache=True)
def zz_ticks(px, r):
    """Causal tick zigzag. Returns kind (+1 = swing high, -1 = swing low), price, extreme index, confirmation index."""
    n = len(px); K = np.empty(n, np.int8); P = np.empty(n); X = np.empty(n, np.int64); C = np.empty(n, np.int64); m = 0
    d = 0; hi = px[0]; hi_i = 0; lo = px[0]; lo_i = 0
    for i in range(n):
        p = px[i]
        if d >= 0 and p > hi: hi = p; hi_i = i
        if d <= 0 and p < lo: lo = p; lo_i = i
        up = d <= 0 and p >= lo + r; dn = d >= 0 and p <= hi - r
        if up and dn:
            up = lo_i >= hi_i; dn = not up
        if dn:
            K[m] = 1; P[m] = hi; X[m] = hi_i; C[m] = i; m += 1; d = -1; lo = p; lo_i = i
        elif up:
            K[m] = -1; P[m] = lo; X[m] = lo_i; C[m] = i; m += 1; d = 1; hi = p; hi_i = i
    return K[:m], P[:m], X[:m], C[:m]


@njit(cache=True)
def walk_ticks(ts, px, e, t_end, side, stop, tgt, tick):
    """From tick e: the first trade at/through the stop (filled no better than stop - 1 tick) or at/through the target (limit fill), else the last trade <= t_end."""
    j = e; n = len(ts); last = e
    while j < n and ts[j] <= t_end:
        p = px[j]
        if side > 0:
            if p <= stop: return min(stop - tick, p), 0
            if p >= tgt: return tgt, 1
        else:
            if p >= stop: return max(stop + tick, p), 0
            if p <= tgt: return tgt, 1
        last = j; j += 1
    return px[last], 2


def vix_regime():
    import daily_doors as DD
    v = DD.iv()[['VIX', 'VIX1D']].dropna(); r1d = v['VIX1D'] / v['VIX']
    return pd.DataFrame({'r1d_pct': DD.pct_trailing(r1d), 'v1d_pct': DD.pct_trailing(v['VIX1D'])}, index=pd.to_datetime(v.index))


def regime_for(VR, d):
    prior = VR[VR.index < pd.Timestamp(d)]
    if not len(prior): return np.nan, np.nan
    row = prior.iloc[-1]; return row.r1d_pct, row.v1d_pct


def book_flow(d):
    f = os.path.join(OUT, f'bars_{d}.json')
    if not os.path.exists(f): return None
    bars = json.load(open(f))['v500']; t1, fl = [], []
    for i in range(1, len(bars)):
        b, j = bars[i], bars[i - 1]
        if b.get('askW_now') is None or b.get('bidK') is None or j.get('bidK') is None: continue
        t1.append(b['t1']); fl.append((b['bidW_now'] + b['sellW'] - j['bidK']) - (b['askW_now'] + b['buyW'] - j['askK']))
    return np.array(t1, np.int64), np.array(fl, float)


def day_candidates(d, D, regime, book):
    s = store.load_session(d)
    if s is None or len(s) < 1000: return []
    ts = s['ts_us'].to_numpy(np.int64); px = s['price'].to_numpy(float); sz = s['size'].to_numpy(float); sd = s['side'].to_numpy(float)
    sec = s['sec'].to_numpy(float); t_open = store.session_open_utc_us(d); adr = D['adr']; rb = RB * adr; L = T.L_FRAC * adr
    cumv = np.concatenate([[0.0], np.cumsum(sz)]); cumd = np.concatenate([[0.0], np.cumsum(sz * sd)])
    def vol(a, b): return cumv[b + 1] - cumv[a]          # inclusive tick range a..b
    def dl(a, b): return cumd[b + 1] - cumd[a]
    K, P, X, C = zz_ticks(px, rb); n = len(K)
    if n < 6: return []
    cmax = np.maximum.accumulate(px); cmin = np.minimum.accumulate(px)
    # per bout i (swing i-1 -> swing i): speed, contracts/s
    secs = np.maximum((ts[X[1:]] - ts[X[:-1]]) / 1e6, 0.5); size = np.abs(P[1:] - P[:-1])
    bvol = np.array([vol(X[i - 1], X[i]) for i in range(1, n)]); speed = np.concatenate([[np.nan], size / secs]); rate = np.concatenate([[np.nan], bvol / secs])
    rows = []
    for k in range(4, n):
        side = 1 if K[k] == -1 else -1                     # a confirmed low -> long; a confirmed high -> short
        if not (side * (P[k] - P[k - 2]) > 0): continue      # defended higher (lower for shorts)
        j = k; lo_ = hi_ = P[k]
        while j - 1 >= 0 and max(hi_, P[j - 1]) - min(lo_, P[j - 1]) <= FIGHT_W * rb:
            j -= 1; lo_ = min(lo_, P[j]); hi_ = max(hi_, P[j])
        nb = k - j
        if nb < MIN_BOUTS: continue
        prog = 0
        for i in range(j + 2, k + 1): prog += int(np.sign(side * (P[i] - P[i - 2])))
        up = [i for i in range(j + 1, k + 1) if K[i] == 1]; dn = [i for i in range(j + 1, k + 1) if K[i] == -1]
        if not up or not dn: continue
        sp_up, sp_dn = np.mean(speed[up]), np.mean(speed[dn]); rt_up, rt_dn = np.mean(rate[up]), np.mean(rate[dn])
        speed_asym = side * math.log(sp_up / sp_dn) if sp_up > 0 and sp_dn > 0 else 0.0
        if not (prog > 0 and speed_asym > 0): continue        # the candidate's side leads
        anger_asym = side * math.log(rt_up / rt_dn) if rt_up > 0 and rt_dn > 0 else 0.0
        a0 = X[j]; c = C[k]; fsec = max((ts[c] - ts[a0]) / 1e6, 1.0); fight_rate = vol(a0, c) / fsec
        h0 = int(np.searchsorted(ts, ts[a0] - 3_600_000_000)); hsec = (ts[a0] - ts[h0]) / 1e6
        heat = fight_rate / (vol(h0, a0) / hsec) if hsec >= 600 and vol(h0, a0) > 0 else np.nan
        pv = vol(X[k - 1], X[k]); delta_pb = side * dl(X[k - 1], X[k]) / pv if pv else 0.0
        cv_ = vol(X[k], c); delta_conf = side * dl(X[k], c) / cv_ if cv_ else 0.0
        lv = T.levels_at(D, sec[a0]); gap = min((0.0 if lo_ <= x <= hi_ else min(abs(x - lo_), abs(x - hi_))) for x in lv) if lv else np.inf
        e = int(np.searchsorted(ts, ts[c] + LAT_US))
        if e >= len(ts): continue
        se = sec[e]; cut = T.cut_sec(se)
        if se > cut + 60: continue
        t_end = t_open + int(min(se + HOLD_MIN * 60, cut + 60) * 1e6)
        entry = px[e] + side * TICK; stop = P[k] - side * TICK; dist = side * (entry - stop)
        if dist <= 0: continue
        ex, how = walk_ticks(ts, px, e, t_end, side, stop, entry + side * L, TICK)
        ep = px[e] - side * TICK; exo, _ = walk_ticks(ts, px, e, t_end, -side, ep + side * dist, ep - side * L, TICK)
        bk = np.nan
        if book is not None:
            bt, bf = book; m = (bt >= ts[X[k - 1]]) & (bt <= ts[X[k]])
            if m.any(): bk = side * float(bf[m].sum())
        rows.append({'td': d, 'sess': T.sess_of(se), 'side': side, 'n_bouts': nb, 'progress': prog, 'speed_asym': speed_asym, 'anger_asym': anger_asym,
                     'heat': heat, 'delta_pb': delta_pb, 'delta_conf': delta_conf, 'flip': bool(delta_conf > 0 and delta_pb < 0), 'at_level': bool(gap <= T.LEVEL_BAND * adr),
                     'prepared': bool(regime[0] >= 2 / 3) if not np.isnan(regime[0]) else False, 'r1d_pct': regime[0], 'v1d_pct': regime[1],
                     'range_so_far': (cmax[c] - cmin[c]) / adr, 'hour': int((se // 3600 + 18) % 24), 'fight_secs': fsec, 'stop_pts': dist, 'L_pts': L,
                     'usd': side * (ex - entry) * T.USD_PT - T.RT, 'usd_o': -side * (exo - ep) * T.USD_PT - T.RT, 'how': ['STOP', 'TGT', 'TIME'][how], 'takeoff': how == 1, 'book_pb': bk})
    return rows


def main():
    look_id = log_look(); print('look', look_id, flush=True)
    days, dl = T.load_days(); elig = [d for d in dl if not np.isnan(days[d]['adr'])]
    nL = int(round(len(elig) * 2 / 3)); learn, check = set(elig[:nL]), elig[nL:]
    VR = vix_regime(); rows = []
    for k, d in enumerate(elig):
        rows += day_candidates(d, days[d], regime_for(VR, d), book_flow(d))
        if k % 50 == 0: print(k, d, len(rows), flush=True)
    df = pd.DataFrame(rows); df['part'] = np.where(df.td.isin(learn), 'LEARN', 'CHECK')
    df.to_parquet(os.path.join(OUT, 'tick_fight_rows.parquet'))
    res = {'look_id': look_id, 'learn': [elig[0], elig[nL - 1]], 'check': [check[0], check[-1]], 'n_candidates': int(len(df)),
           'per_day_median': float(df.groupby('td').size().median())}
    # ---- A2: VIX1D prepared days vs the day's legs / range (describe)
    lg = pd.read_parquet(os.path.join(OUT, 'tug_of_war_legs.parquet'))
    dd = pd.DataFrame({'td': elig}); rg = [regime_for(VR, d) for d in elig]; dd['r1d_pct'] = [x[0] for x in rg]; dd['v1d_pct'] = [x[1] for x in rg]
    dd['range_adr'] = [(days[d]['h'].max() - days[d]['l'].min()) / days[d]['adr'] for d in elig]
    dd['legs'] = dd.td.map(lg.groupby('td').size()).fillna(0); dd['rth_legs'] = dd.td.map(lg[lg.sess == 'RTH'].groupby('td').size()).fillna(0)
    dd = dd.dropna(subset=['r1d_pct'])
    a2 = {}
    for col in ('r1d_pct', 'v1d_pct'):
        dd['t'] = pd.cut(dd[col], [-0.01, 1 / 3, 2 / 3, 1.01], labels=['low', 'mid', 'high'])
        a2[col] = {str(k): {'days': int(len(x)), 'range_adr_mean': round(float(x.range_adr.mean()), 2), 'legs_mean': round(float(x.legs.mean()), 2),
                            'rth_legs_mean': round(float(x.rth_legs.mean()), 2), 'pct_days_3plus_rth_legs': round(100 * float((x.rth_legs >= 3).mean()), 1)} for k, x in dd.groupby('t', observed=True)}
    res['A2_vix1d'] = a2
    # ---- B
    Lr = df[df.part == 'LEARN'].copy(); Ck = df[df.part == 'CHECK'].copy()
    feats = ['n_bouts', 'progress', 'speed_asym', 'anger_asym', 'heat', 'delta_pb', 'delta_conf', 'range_so_far', 'fight_secs', 'stop_pts']
    res['B_profile_LEARN'] = {}; res['B_learn_tables'] = {}; res['B_grid'] = {}; res['B_chosen'] = {}; res['B_check'] = {}
    for s in ('RTH', 'GLX'):
        x = Lr[Lr.sess == s]
        if not len(x): continue
        res['B_profile_LEARN'][s] = {'takeoff': x[x.takeoff][feats].median().round(3).to_dict(), 'fizzle': x[~x.takeoff][feats].median().round(3).to_dict(),
                                     'takeoff_share_flip_level_prepared': [round(float(x[x.takeoff][c].mean()), 3) for c in ('flip', 'at_level', 'prepared')],
                                     'fizzle_share_flip_level_prepared': [round(float(x[~x.takeoff][c].mean()), 3) for c in ('flip', 'at_level', 'prepared')]}
        tb = {'all': T.table(x.assign(a=1), 'a')}
        for c in ('flip', 'at_level', 'prepared'): tb[c] = T.table(x, c)
        for f in ('n_bouts', 'progress', 'speed_asym', 'anger_asym', 'heat', 'delta_pb', 'range_so_far'):
            tb[f] = T.table(x.assign(q=pd.qcut(x[f].rank(method='first'), 3, labels=['low', 'mid', 'high'])), 'q')
        res['B_learn_tables'][s] = tb
        grid = []
        for nbm in (4, 6):
            for fl in (False, True):
                for lvl in (False, True):
                    for pr in (False, True):
                        m = (x.n_bouts >= nbm) & (x.flip if fl else True) & (x.at_level if lvl else True) & (x.prepared if pr else True)
                        grid.append({'n_bouts_min': nbm, 'flip': fl, 'at_level': lvl, 'prepared': pr, 'n': int(m.sum()), 'usd': round(float(x[m].usd.mean()), 2) if m.any() else None})
        res['B_grid'][s] = grid; ok = [g for g in grid if g['n'] >= 150 and g['usd'] is not None]
        if not ok: res['B_chosen'][s] = None; continue
        best = max(ok, key=lambda g: g['usd']); res['B_chosen'][s] = best
        cx = Ck[Ck.sess == s]; m = (cx.n_bouts >= best['n_bouts_min']) & (cx.flip if best['flip'] else True) & (cx.at_level if best['at_level'] else True) & (cx.prepared if best['prepared'] else True)
        res['B_check'][s] = {'cell': T.judge(cx[m], check), 'all_candidates': T.judge(cx, check)}
        j = res['B_check'][s]['cell']; t = j.get('day', {}).get('t')
        j['PASS'] = bool(j.get('usd', -1) > 0 and t is not None and t >= 2 and j['placebo_beaten_pct'] >= 90 and (j['half1_usd'] or -1) > 0 and (j['half2_usd'] or -1) > 0)
    # ---- C: the book in the last pullback (depth days), described
    res['C_book'] = {}
    for s in ('RTH', 'GLX'):
        best = res['B_chosen'].get(s)
        for nm, sel in (('chosen_cell', best), ('all', {'n_bouts_min': 4, 'flip': False, 'at_level': False, 'prepared': False})):
            if sel is None: continue
            x = df[(df.sess == s) & df.book_pb.notna()]
            x = x[(x.n_bouts >= sel['n_bouts_min']) & (x.flip if sel['flip'] else True) & (x.at_level if sel['at_level'] else True) & (x.prepared if sel['prepared'] else True)]
            bd = sorted(x.td.unique())
            if len(bd) < 10: res['C_book'][f'{s}|{nm}'] = {'days': len(bd), 'n': int(len(x))}; continue
            h1 = x[x.td < bd[len(bd) // 2]]; h2 = x[x.td >= bd[len(bd) // 2]]; cut = np.quantile(h1.book_pb, [1 / 3, 2 / 3])
            h2 = h2.assign(bt=np.digitize(h2.book_pb, cut))
            top = h2[h2.bt == 2].groupby('td').usd.mean(); bot = h2[h2.bt == 0].groupby('td').usd.mean(); both = pd.concat([top, bot], axis=1, keys=['t', 'b']).dropna()
            res['C_book'][f'{s}|{nm}'] = {'days': len(bd), 'n': int(len(x)), 'second_half_by_book_tercile': T.table(h2, 'bt'),
                                         'second_half_top_minus_bottom_by_day': T.day_t(both.t - both.b) if len(both) >= 5 else None}
    json.dump(res, open(os.path.join(OUT, 'tick_fight.json'), 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('look_id', 'learn', 'check', 'n_candidates', 'per_day_median', 'A2_vix1d', 'B_chosen', 'B_check')}, indent=1, default=str))


if __name__ == '__main__':
    main()
