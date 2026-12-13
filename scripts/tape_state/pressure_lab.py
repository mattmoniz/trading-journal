"""Register row 451: pressure lab. Aggregated, de-noised order-flow measures from the 15 min of ticks before each 15-min decision time (volume clock,
per-side price impact, two-scale intensity, fading, Kalman-filtered CVD / price slopes); which way does NQ go over the next 30 min at row 449's
heads-up moments? One measure chosen per session on LEARN, one check on CHECK. Prereg docs/PRESSURE_LAB_PREREG_20261211.md.
Usage: scratch/.venv/bin/python scripts/tape_state/pressure_lab.py  (logs its look first, hr-023)"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
from numba import njit
from scipy.stats import spearmanr
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store
import tug_of_war as T, volume_fight as VF
FAMILY = 'pressure_lab_20261211'; TICK = 0.25; WIN_US = 900_000_000; CANDS = ['IA', 'IA_chg', 'OI', 'HX', 'FA', 'K_cvd', 'K_px', 'K_div']; EPS = 1e-6


def log_look():
    look = {'family': FAMILY, 'dataWindow': 'NQ ticks + minutes 2023-04..2026-12 (LEARN 2/3, CHECK 1/3 as rows 446-450)', 'kind': 'EXPLORE', 'tests': 2,
            'label': 'Row 451 pressure lab: 8 aggregated / de-noised flow measures at heads-up moments -> next 30 min direction; one per session chosen on LEARN, checked once',
            'script': 'scripts/tape_state/pressure_lab.py', 'prereg': 'docs/PRESSURE_LAB_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


@njit(cache=True)
def kalman_slope(y):
    n = len(y)
    if n < 10: return np.nan
    d = np.diff(y); r = d.var()
    if r <= 0: return 0.0
    q = 0.01 * r; lv = y[0]; sl = 0.0; p00 = r; p01 = 0.0; p11 = r
    for t in range(1, n):
        lv = lv + sl; p00 = p00 + 2 * p01 + p11 + q; p01 = p01 + p11; p11 = p11 + q       # predict
        s = p00 + r; k0 = p00 / s; k1 = p01 / s; e = y[t] - lv                              # update
        lv = lv + k0 * e; sl = sl + k1 * e
        p11 = p11 - k1 * p01; p01 = p01 - k1 * p00 + 0.0 * k0; p00 = p00 - k0 * p00
    return sl / np.sqrt(r)


@njit(cache=True)
def ia_of(B, S, dP):
    n = len(dP)
    if n < 10: return np.nan
    sbb = (B * B).sum(); sss = (S * S).sum(); sbs = (B * S).sum(); sbp = (B * dP).sum(); ssp = -(S * dP).sum()
    det = sbb * sss - sbs * sbs        # regress dP on [B, -S]: X'X = [[sbb, -sbs], [-sbs, sss]]
    if det <= 0: return np.nan
    lb = (sss * sbp + sbs * ssp) / det; ls = (sbs * sbp + sbb * ssp) / det
    sd = dP.std()
    if sd <= 0: return 0.0
    return (lb - ls) * (B + S).mean() / sd


@njit(cache=True)
def measures(ts, px, sz, sd, a, z, T_us):
    out = np.full(9, np.nan)
    if z - a < 50: return out
    V = sz[a:z].sum(); Q = max(V / 60.0, 1.0)
    B = np.zeros(80); S = np.zeros(80); P = np.zeros(80); m = 0; cb = 0.0; cs = 0.0; last = px[a - 1] if a > 0 else px[a]
    for i in range(a, z):
        if sd[i] > 0: cb += sz[i]
        elif sd[i] < 0: cs += sz[i]
        if cb + cs >= Q and m < 80:
            B[m] = cb; S[m] = cs; P[m] = px[i] - last; last = px[i]; m += 1; cb = 0.0; cs = 0.0
    if m < 20: return out
    B = B[:m]; S = S[:m]; P = P[:m]
    out[0] = ia_of(B, S, P)
    if m >= 50: out[1] = ia_of(B[m - 20:], S[m - 20:], P[m - 20:]) - ia_of(B[:40], S[:40], P[:40])
    tb = 0.0; tsl = 0.0; b30 = 0.0; s30 = 0.0; b90 = 0.0; s90 = 0.0
    for i in range(a, z):
        age = T_us - ts[i]
        if sd[i] > 0:
            tb += sz[i]
            if age <= 30_000_000: b30 += sz[i]
            elif age <= 120_000_000: b90 += sz[i]
        elif sd[i] < 0:
            tsl += sz[i]
            if age <= 30_000_000: s30 += sz[i]
            elif age <= 120_000_000: s90 += sz[i]
    out[2] = (tb - tsl) / V if V > 0 else np.nan
    eb = (b30 / 30.0) / (tb / 900.0 + EPS); es = (s30 / 30.0) / (tsl / 900.0 + EPS); out[3] = np.log((eb + 1e-3) / (es + 1e-3))
    fb = (b30 / 30.0) / (b90 / 90.0 + EPS); fs = (s30 / 30.0) / (s90 / 90.0 + EPS); out[4] = np.log((fb + 1e-3) / (fs + 1e-3))
    cvd = np.cumsum(B - S); cp = np.cumsum(P); out[5] = kalman_slope(cvd); out[6] = kalman_slope(cp); out[7] = out[6] - out[5]
    out[8] = (np.abs(B - S) / (B + S + EPS)).mean()
    return out


def main():
    look = log_look(); print('look', look, flush=True)
    days, dl = T.load_days(); elig = [d for d in dl if not np.isnan(days[d]['adr'])]
    nL = int(round(len(elig) * 2 / 3)); learn = set(elig[:nL]); check = elig[nL:]
    S = {d: VF.slots(days[d]) for d in dl}; Vm = np.vstack([S[d]['vol15'] for d in dl]); Rm = np.vstack([S[d]['rng15'] for d in dl]); pos = {d: i for i, d in enumerate(dl)}
    rows = []
    for n_, d in enumerate(elig):
        k = pos[d]
        if k < 20: continue
        s_ = store.load_session(d)
        if s_ is None or len(s_) < 1000: continue
        ts = s_['ts_us'].to_numpy(np.int64); px = s_['price'].to_numpy(float); sz = s_['size'].to_numpy(float); sd = s_['side'].to_numpy(np.int64); sec = s_['sec'].to_numpy(float)
        t_open = store.session_open_utc_us(d); adr = days[d]['adr']
        vr = S[d]['vol15'] / np.nanmedian(Vm[k - 20:k], axis=0); rr = S[d]['rng15'] / np.nanmedian(Rm[k - 20:k], axis=0)
        for s in range(VF.W - 1, VF.NS - 31, VF.W):
            if np.isnan(vr[s]) or np.isnan(rr[s]): continue
            Tus = t_open + (s + 1) * 60_000_000; Tsec = (s + 1) * 60.0; cut = T.cut_sec(Tsec)
            if Tsec + 1800 > cut + 60: continue
            a = int(np.searchsorted(ts, Tus - WIN_US)); z = int(np.searchsorted(ts, Tus))
            if z <= a or z >= len(ts): continue
            m = measures(ts, px, sz, sd, a, z, Tus)
            if np.isnan(m[0]): continue
            p0 = px[z - 1]; j15 = int(np.searchsorted(ts, Tus + 900_000_000, 'right')) - 1; j30 = int(np.searchsorted(ts, Tus + 1_800_000_000, 'right')) - 1
            e = int(np.searchsorted(ts, Tus + 250_000))
            rows.append({'td': d, 'part': 'LEARN' if d in learn else 'CHECK', 'sess': T.sess_of(Tsec), 'hour': int((Tsec // 3600 + 18) % 24), 'vr': vr[s], 'rr': rr[s],
                         **{c: float(m[i]) for i, c in enumerate(CANDS)}, 'VPIN': float(m[8]), 'fwd15': (px[j15] - p0) / adr, 'fwd30': (px[j30] - p0) / adr,
                         'px_e': px[e] if e < len(ts) else np.nan, 'px_x': px[j30]})
        if n_ % 100 == 0: print(n_, d, len(rows), flush=True)
    df = pd.DataFrame(rows); L0 = df[df.part == 'LEARN']
    q = L0.groupby('hour').agg(v80=('vr', lambda x: x.quantile(0.8)), r50=('rr', 'median')); df = df.join(q, on='hour')
    df['headsup'] = (df.vr >= df.v80) & (df.rr > df.r50); df.to_parquet(os.path.join(T.OUT, 'pressure_lab_rows.parquet'))
    res = {'look_id': look, 'n': int(len(df)), 'n_headsup': int(df.headsup.sum()), 'learn': [elig[0], elig[nL - 1]], 'check': [check[0], check[-1]]}

    def daily_ic(x, c, y='fwd30'):
        v = []
        for _, g in x.groupby('td'):
            g = g[[c, y]].dropna()
            if len(g) >= 4 and g[c].nunique() > 1: v.append(spearmanr(g[c], g[y]).statistic)
        return pd.Series(v, dtype=float).dropna()
    lh = elig[nL // 2]; ch = check[len(check) // 2]
    for pop in ('headsup', 'all'):
        for s in ('RTH', 'GLX'):
            X = df[(df.sess == s) & (df.headsup if pop == 'headsup' else True)]; L = X[X.part == 'LEARN']; C = X[X.part == 'CHECK']
            tab = {}
            for c in CANDS:
                ic = daily_ic(L, c); h1 = daily_ic(L[L.td < lh], c); h2 = daily_ic(L[L.td >= lh], c)
                tab[c] = {'ic': round(float(ic.mean()), 4), 't': round(float(ic.mean() / (ic.std(ddof=1) / np.sqrt(len(ic)))), 2) if len(ic) > 2 else None,
                          'h1': round(float(h1.mean()), 4), 'h2': round(float(h2.mean()), 4), 'days': int(len(ic))}
            out = {'n_learn': int(len(L)), 'n_check': int(len(C)), 'learn_table': tab}
            ok = [c for c in CANDS if np.sign(tab[c]['h1']) == np.sign(tab[c]['h2']) == np.sign(tab[c]['ic']) and tab[c]['ic'] != 0]
            if ok and pop == 'headsup':
                best = max(ok, key=lambda c: abs(tab[c]['ic'])); sg = float(np.sign(tab[best]['ic'])); out['chosen'] = {'measure': best, 'sign': sg}
                icc = daily_ic(C, best); icc1 = daily_ic(C[C.td < ch], best); icc2 = daily_ic(C[C.td >= ch], best)
                cc = C.dropna(subset=['px_e', best]).copy(); side = np.sign(cc[best] * sg); cc = cc[side != 0]; side = side[side != 0]
                usd = side * ((cc.px_x - (cc.px_e + side * TICK))) * T.USD_PT - T.RT; usd_o = -side * ((cc.px_x - (cc.px_e - side * TICK))) * T.USD_PT - T.RT
                tt = float(icc.mean() / (icc.std(ddof=1) / np.sqrt(len(icc)))) if len(icc) > 2 else None
                out['check'] = {'ic': round(float(icc.mean()), 4), 't': round(tt, 2) if tt is not None else None, 'h1': round(float(icc1.mean()), 4), 'h2': round(float(icc2.mean()), 4),
                                'days': int(len(icc)), 'trade_n': int(len(usd)), 'usd': round(float(usd.mean()), 2), 'placebo_usd': round(float(usd_o.mean()), 2),
                                'usd_by_day': T.day_t(pd.Series(usd.values, index=cc.td.values).groupby(level=0).mean()),
                                'hit_pct': round(100 * float((side * cc.fwd30 > 0).mean()), 1)}
                out['PASS'] = bool(tt is not None and np.sign(icc.mean()) == sg and abs(tt) >= 2 and np.sign(icc1.mean()) == np.sign(icc2.mean()) == sg and out['check']['usd'] > 0)
                vp = cc.VPIN; hi = cc[vp >= vp.quantile(2 / 3)]; lo = cc[vp <= vp.quantile(1 / 3)]
                out['check_by_vpin'] = {'high': round(float((np.sign(hi[best] * sg) * hi.fwd30).mean()), 4), 'low': round(float((np.sign(lo[best] * sg) * lo.fwd30).mean()), 4)}
            res[f'{pop}|{s}'] = out
    json.dump(res, open(os.path.join(T.OUT, 'pressure_lab.json'), 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
