"""Register row 450: the weaker hand gives up. Per side, 5-second aggressor volume z-scored against its own running (EWMA, half-life 15 min) mean
and SD; a SURGE (z >= Z, side share >= 0.6, bar moved that side's way) then DONE (z < 1 for 3 bars within 2 min) -> trade with the other side.
Prereg docs/WEAK_HAND_GIVES_UP_PREREG_20261211.md. LEARN / CHECK split as rows 446-449.
Usage: scratch/.venv/bin/python scripts/tape_state/weak_hand.py  (logs its look first, hr-023)"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
from numba import njit
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'vx_flow')): sys.path.insert(0, p)
import store
import tug_of_war as T, tick_fight as F
FAMILY = 'weak_hand_gives_up_20261211'; TICK = 0.25; BAR_US = 5_000_000; HL_BARS = 180; WARM = 360; DONE_WIN = 24; COOL = 60


def log_look():
    look = {'family': FAMILY, 'dataWindow': 'NQ ticks 2023-04..2026-12 (LEARN 2/3, CHECK 1/3 as rows 446-449)', 'kind': 'EXPLORE', 'tests': 2,
            'label': 'Row 450 weaker hand gives up: per-side volume z vs own running SD, surge then done -> other side; one frozen cell per session on CHECK',
            'script': 'scripts/tape_state/weak_hand.py', 'prereg': 'docs/WEAK_HAND_GIVES_UP_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


@njit(cache=True)
def bars5(b, px, sz, sd, nb):
    buy = np.zeros(nb); sell = np.zeros(nb); o = np.full(nb, np.nan); h = np.full(nb, np.nan); l = np.full(nb, np.nan); c = np.full(nb, np.nan)
    for i in range(len(b)):
        k = b[i]
        if k < 0 or k >= nb: continue
        if sd[i] > 0: buy[k] += sz[i]
        elif sd[i] < 0: sell[k] += sz[i]
        p = px[i]
        if np.isnan(o[k]): o[k] = p; h[k] = p; l[k] = p
        if p > h[k]: h[k] = p
        if p < l[k]: l[k] = p
        c[k] = p
    return buy, sell, o, h, l, c


@njit(cache=True)
def zscore(x, hl, warm):
    a = 1.0 - 0.5 ** (1.0 / hl); n = len(x); z = np.full(n, np.nan)
    if n <= warm: return z
    m = x[:warm].mean(); v = x[:warm].var()
    for t in range(warm, n):
        if v > 0: z[t] = (x[t] - m) / np.sqrt(v)
        d = x[t] - m; m = m + a * d; v = (1 - a) * (v + a * d * d)
    return z


def day_events(d, D, regime):
    s = store.load_session(d)
    if s is None or len(s) < 1000: return []
    ts = s['ts_us'].to_numpy(np.int64); px = s['price'].to_numpy(float); sz = s['size'].to_numpy(float); sd = s['side'].to_numpy(np.int64); sec = s['sec'].to_numpy(float)
    t_open = store.session_open_utc_us(d); b = ((ts - t_open) // BAR_US).astype(np.int64); nb = int(b.max()) + 1
    buy, sell, o, h, l, c = bars5(b, px, sz, sd, nb); zb = zscore(buy, HL_BARS, WARM); zs = zscore(sell, HL_BARS, WARM); adr = D['adr']; out = []
    for side_gave, z, vol, other in ((-1, zs, sell, buy), (1, zb, buy, sell)):      # side_gave -1 = sellers surge -> trade LONG (+1)
        trade = -side_gave; t = WARM; cool_until = -1
        while t < nb - DONE_WIN - 1:
            if t <= cool_until or np.isnan(z[t]) or z[t] < 3 or np.isnan(o[t]):
                t += 1; continue
            tot = vol[t] + other[t]
            if tot <= 0 or vol[t] / tot < 0.6 or (side_gave < 0 and c[t] > o[t]) or (side_gave > 0 and c[t] < o[t]):
                t += 1; continue
            run = 0; u = -1
            for k in range(t + 1, t + DONE_WIN + 1):
                run = run + 1 if (not np.isnan(z[k]) and z[k] < 1) else 0
                if run >= 3: u = k; break
            if u < 0:
                t += 1; continue
            if side_gave < 0:
                ext_px = np.nanmin(l[t:u + 1]); after = np.nanmin(l[t + 1:u + 1]) if np.isfinite(np.nanmin(l[t + 1:u + 1])) else l[t]; extension = max(0.0, (l[t] - after) / TICK)
            else:
                ext_px = np.nanmax(h[t:u + 1]); after = np.nanmax(h[t + 1:u + 1]) if np.isfinite(np.nanmax(h[t + 1:u + 1])) else h[t]; extension = max(0.0, (after - h[t]) / TICK)
            cool_until = u + COOL; t_done = t_open + (u + 1) * BAR_US
            e = int(np.searchsorted(ts, t_done + 250_000))
            if e >= len(ts): t = u + 1; continue
            se = sec[e]; cut = T.cut_sec(se)
            if se > cut + 60: t = u + 1; continue
            entry = px[e] + trade * TICK; stop = ext_px - trade * TICK; dist = trade * (entry - stop)
            mv = {}
            for H in (5, 15, 30):
                j = int(np.searchsorted(ts, ts[e] + H * 60_000_000, 'right')) - 1
                mv[f'mv{H}'] = trade * (px[j] - px[e]) / adr if sec[j] <= cut + 60 else np.nan
            usd = usd_o = np.nan
            if dist > 0:
                t_end = t_open + int(min(se + 1800, cut + 60) * 1e6)
                ex, _ = F.walk_ticks(ts, px, e, t_end, trade, stop, entry + trade * 1e6, TICK); usd = trade * (ex - entry) * T.USD_PT - T.RT
                ep = px[e] - trade * TICK; exo, _ = F.walk_ticks(ts, px, e, t_end, -trade, ep + trade * dist, ep - trade * 1e6, TICK); usd_o = -trade * (exo - ep) * T.USD_PT - T.RT
            lv = T.levels_at(D, t * 5.0)
            out.append({'td': d, 'sess': T.sess_of(se), 'trade': trade, 'z': float(z[t]), 'extension': extension, 'done_s': (u - t) * 5,
                        'at_level': bool(lv) and min(abs(ext_px - x) for x in lv) <= T.LEVEL_BAND * adr, 'prepared': bool(regime[0] >= 2 / 3) if not np.isnan(regime[0]) else False,
                        'hour': int((se // 3600 + 18) % 24), 'stop_pts': dist, 'usd': usd, 'usd_o': usd_o, **mv})
            t = u + 1
    return out


def summ(x):
    if not len(x): return {'n': 0}
    g = x.groupby('td').mv15.mean()
    return {'n': int(len(x)), 'mv5': round(float(x.mv5.mean()), 4), 'mv15': round(float(x.mv15.mean()), 4), 'mv30': round(float(x.mv30.mean()), 4),
            'mv15_same_way_pct': round(100 * float((x.mv15 > 0).mean()), 1), 'mv15_by_day': T.day_t(g),
            'usd': round(float(x.usd.mean()), 2), 'placebo_usd': round(float(x.usd_o.mean()), 2), 'stop_pts_med': round(float(x.stop_pts.median()), 2)}


def main():
    look = log_look(); print('look', look, flush=True)
    days, dl = T.load_days(); elig = [d for d in dl if not np.isnan(days[d]['adr'])]
    nL = int(round(len(elig) * 2 / 3)); learn = set(elig[:nL]); check = elig[nL:]; VR = F.vix_regime(); rows = []
    for k, d in enumerate(elig):
        rows += day_events(d, days[d], F.regime_for(VR, d))
        if k % 100 == 0: print(k, d, len(rows), flush=True)
    df = pd.DataFrame(rows).dropna(subset=['mv15']); df['part'] = np.where(df.td.isin(learn), 'LEARN', 'CHECK'); df.to_parquet(os.path.join(T.OUT, 'weak_hand_rows.parquet'))
    res = {'look_id': look, 'n': int(len(df)), 'learn': [elig[0], elig[nL - 1]], 'check': [check[0], check[-1]], 'grid': {}, 'chosen': {}, 'check_result': {}, 'learn_desc': {}}
    for s in ('RTH', 'GLX'):
        L = df[(df.part == 'LEARN') & (df.sess == s)]; C = df[(df.part == 'CHECK') & (df.sess == s)]
        res['learn_desc'][s] = {'all': summ(L), 'by_z': {str(q): summ(L[L.z >= q]) for q in (3, 4, 6, 10)}, 'failed_to_extend': summ(L[L.extension <= 2]), 'extended': summ(L[L.extension > 2]),
                                'at_level': summ(L[L.at_level]), 'prepared': summ(L[L.prepared]), 'longs': summ(L[L.trade > 0]), 'shorts': summ(L[L.trade < 0])}
        grid = []
        for zq in (3, 4, 6):
            for ext in (False, True):
                for lvl in (False, True):
                    m = (L.z >= zq) & ((L.extension <= 2) if ext else True) & (L.at_level if lvl else True)
                    grid.append({'z_min': zq, 'failed_to_extend': ext, 'at_level': lvl, 'n': int(m.sum()), 'mv15': round(float(L[m].mv15.mean()), 4) if m.any() else None})
        res['grid'][s] = grid; ok = [g for g in grid if g['n'] >= 150 and g['mv15'] is not None]
        if not ok: continue
        best = max(ok, key=lambda g: g['mv15']); res['chosen'][s] = best
        m = (C.z >= best['z_min']) & ((C.extension <= 2) if best['failed_to_extend'] else True) & (C.at_level if best['at_level'] else True); cx = C[m]
        half = check[len(check) // 2]; r = summ(cx); r['all_check'] = summ(C)
        r['half1_mv15'] = round(float(cx[cx.td < half].mv15.mean()), 4) if (cx.td < half).any() else None; r['half2_mv15'] = round(float(cx[cx.td >= half].mv15.mean()), 4) if (cx.td >= half).any() else None
        r['prepared'] = summ(cx[cx.prepared]); r['not_prepared'] = summ(cx[~cx.prepared])
        tt = r.get('mv15_by_day', {}).get('t')
        r['PASS'] = bool(r['mv15'] > 0 and tt is not None and tt >= 2 and (r['half1_mv15'] or -1) > 0 and (r['half2_mv15'] or -1) > 0 and r['usd'] > 0)
        res['check_result'][s] = r
    json.dump(res, open(os.path.join(T.OUT, 'weak_hand.json'), 'w'), indent=1, default=float)
    print(json.dumps({k: res[k] for k in ('look_id', 'n', 'learn', 'check', 'chosen', 'check_result')}, indent=1, default=float))


if __name__ == '__main__':
    main()
