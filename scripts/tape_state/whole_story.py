"""Row 452: the whole story at heads-up moments on the 97 TapeLens book days: pulls / stacks / big pulls / absorption / refills / resting pools /
book flow, with row 451's impact asymmetry (IA) and order imbalance (OI) from ticks; which way the next 30 min goes, and does the book explain when
the 'easy push' fades. Prereg docs/WHOLE_STORY_PREREG_20261211.md. Usage: scratch/.venv/bin/python scripts/tape_state/whole_story.py"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
from scipy.stats import spearmanr
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store, states
import tug_of_war as T, volume_fight as VF, pressure_lab as PL
from pivot_turn import BASE_FROM, EXP_FROM, EXP_TO
FAMILY = 'whole_story_20261211'; BOOK = ['PULL_BAL', 'STACK_BAL', 'BIG_PULL_NET', 'ABSORB_NET', 'REFILL_NET', 'DEPTH_IMB', 'FLOW']; TICK = 0.25


def log_look():
    look = {'family': FAMILY, 'dataWindow': f'NQ TapeLens book days {EXP_FROM}..{EXP_TO} + ticks', 'kind': 'EXPLORE', 'tests': 1,
            'label': 'Row 452 whole story: book pulls / stacks / pools / absorption + IA / OI at heads-up moments -> next 30 min; easy-push split; one combined rule H1 -> H2',
            'script': 'scripts/tape_state/whole_story.py', 'prereg': 'docs/WHOLE_STORY_PREREG_20261211.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def book_feats(bars, lo, hi):
    ap = bp = aa = ba = 0.0; big = ab = rf = 0; fl = 0.0; last = None
    for i in range(lo, hi):
        b = bars[i]; j = bars[i - 1]
        if b.get('askW_now') is None or j.get('askK') is None or b['td'] != j['td']: continue
        ap += max(0, j['askK'] - b['askW_now'] - b['buyW']); bp += max(0, j['bidK'] - b['bidW_now'] - b['sellW'])
        aa += max(0, b['askW_now'] + b['buyW'] - j['askK']); ba += max(0, b['bidW_now'] + b['sellW'] - j['bidK'])
        if abs(b.get('st', 0)) == 2 and b.get('pull_tier') == 3: big += 1 if b['st'] > 0 else -1
        if b.get('st') == -3: ab += 1
        elif b.get('st') == 3: ab -= 1
        if b.get('markB') is not None: rf += 1
        if b.get('markA') is not None: rf -= 1
        fl += b.get('flow', 0) or 0; last = b
    if last is None: return None
    return {'PULL_BAL': (ap - bp) / (ap + bp) if ap + bp else 0.0, 'STACK_BAL': (ba - aa) / (ba + aa) if ba + aa else 0.0, 'BIG_PULL_NET': big, 'ABSORB_NET': ab,
            'REFILL_NET': rf, 'DEPTH_IMB': float(np.log((last['bidK'] + 1) / (last['askK'] + 1))) if last.get('bidK') is not None else np.nan, 'FLOW': fl}


def daily_ic(x, c, y='fwd30'):
    v = []
    for _, g in x.groupby('td'):
        g = g[[c, y]].dropna()
        if len(g) >= 4 and g[c].nunique() > 1: v.append(spearmanr(g[c], g[y]).statistic)
    v = pd.Series(v, dtype=float).dropna()
    return {'ic': round(float(v.mean()), 4), 't': round(float(v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))), 2) if len(v) > 2 else None, 'days': int(len(v))}


def main():
    look = log_look(); print('look', look, flush=True)
    all_days = store.trading_days(BASE_FROM, EXP_TO); bars = states.classify(states.load(all_days, [])['v500'], 'v500'); t1 = np.array([b['t1'] for b in bars], np.int64)
    days, dl = T.load_days(); pos = {d: i for i, d in enumerate(dl)}
    S = {d: VF.slots(days[d]) for d in dl}; Vm = np.vstack([S[d]['vol15'] for d in dl]); Rm = np.vstack([S[d]['rng15'] for d in dl])
    pr = pd.read_parquet(os.path.join(T.OUT, 'pressure_lab_rows.parquet')); cut = pr[pr.part == 'LEARN'].groupby('hour').agg(v80=('vr', lambda x: x.quantile(0.8)), r50=('rr', 'median'))
    ddays = [d for d in all_days if EXP_FROM <= d <= EXP_TO and d in pos and not np.isnan(days[d]['adr'])]; rows = []
    for d in ddays:
        k = pos[d]; s_ = store.load_session(d)
        if s_ is None: continue
        ts = s_['ts_us'].to_numpy(np.int64); px = s_['price'].to_numpy(float); sz = s_['size'].to_numpy(float); sd = s_['side'].to_numpy(np.int64)
        t_open = store.session_open_utc_us(d); adr = days[d]['adr']
        vr = S[d]['vol15'] / np.nanmedian(Vm[k - 20:k], axis=0); rr = S[d]['rng15'] / np.nanmedian(Rm[k - 20:k], axis=0)
        for s in range(VF.W - 1, VF.NS - 31, VF.W):
            if np.isnan(vr[s]) or np.isnan(rr[s]): continue
            Tus = t_open + (s + 1) * 60_000_000; Tsec = (s + 1) * 60.0
            if Tsec + 1800 > T.cut_sec(Tsec) + 60: continue
            lo = int(np.searchsorted(t1, Tus - PL.WIN_US)); hi = int(np.searchsorted(t1, Tus))
            bf = book_feats(bars, max(lo, 1), hi)
            if bf is None: continue
            a = int(np.searchsorted(ts, Tus - PL.WIN_US)); z = int(np.searchsorted(ts, Tus))
            if z <= a or z >= len(ts): continue
            m = PL.measures(ts, px, sz, sd, a, z, Tus)
            if np.isnan(m[0]): continue
            j30 = int(np.searchsorted(ts, Tus + 1_800_000_000, 'right')) - 1; e = int(np.searchsorted(ts, Tus + 250_000)); hr = int((Tsec // 3600 + 18) % 24)
            hu = bool(hr in cut.index and vr[s] >= cut.loc[hr, 'v80'] and rr[s] > cut.loc[hr, 'r50'])
            rows.append({'td': d, 'sess': T.sess_of(Tsec), 'hour': hr, 'headsup': hu, 'IA': float(m[0]), 'OI': float(m[2]), **bf,
                         'fwd30': (px[j30] - px[z - 1]) / adr, 'px_e': px[e] if e < len(ts) else np.nan, 'px_x': px[j30]})
    df = pd.DataFrame(rows); half = ddays[len(ddays) // 2]; df['half'] = np.where(df.td < half, 'H1', 'H2'); df.to_parquet(os.path.join(T.OUT, 'whole_story_rows.parquet'))
    res = {'look_id': look, 'n': int(len(df)), 'n_headsup': int(df.headsup.sum()), 'days': [ddays[0], ddays[-1]], 'half_from': half, 'ic': {}, 'easy_push': {}, 'combined': {}}
    for pop in ('headsup', 'all'):
        for s in ('RTH', 'GLX'):
            x = df[(df.sess == s) & (df.headsup if pop == 'headsup' else True)]
            res['ic'][f'{pop}|{s}'] = {c: {h: daily_ic(x[x.half == h], c) for h in ('H1', 'H2')} for c in BOOK + ['IA', 'OI']}
    for s, meas in (('RTH', 'IA'), ('GLX', 'OI')):
        x = df[(df.sess == s) & df.headsup].dropna(subset=['px_e']).copy(); x['fade'] = -np.sign(x[meas]); x = x[x.fade != 0]
        x['push'] = -x.fade; x['fade_pts'] = x.fade * (x.px_x - x.px_e)
        x['explained'] = np.sign(x.PULL_BAL) == x.push          # the pushing side's way was cleared by pulls
        res['easy_push'][s] = {str(k): {h: {'n': int(len(g[g.half == h])), 'fade_pts': round(float(g[g.half == h].fade_pts.mean()), 2)} for h in ('H1', 'H2')} for k, g in x.groupby('explained')}
        res['easy_push'][s]['all'] = {h: {'n': int(len(x[x.half == h])), 'fade_pts': round(float(x[x.half == h].fade_pts.mean()), 2)} for h in ('H1', 'H2')}
        best = None; H1 = x[x.half == 'H1']
        for c in BOOK:
            for agree in (True, False):
                sel = H1[(np.sign(H1[c]) == H1.fade) if agree else (np.sign(H1[c]) == -H1.fade)]
                if len(sel) >= 40:
                    gain = sel.fade_pts.mean() - H1.fade_pts.mean()
                    if best is None or gain > best[2]: best = (c, agree, gain, len(sel))
        if best:
            c, agree, gain, n1 = best; H2 = x[x.half == 'H2']; sel = H2[(np.sign(H2[c]) == H2.fade) if agree else (np.sign(H2[c]) == -H2.fade)]
            usd = sel.fade * (sel.px_x - (sel.px_e + sel.fade * TICK)) * T.USD_PT - T.RT
            res['combined'][s] = {'rule': f"fade -sign({meas}) when sign({c}) {'agrees with' if agree else 'opposes'} the fade", 'H1_n': n1, 'H1_gain_pts': round(float(gain), 2),
                                  'H2_n': int(len(sel)), 'H2_fade_pts': round(float(sel.fade_pts.mean()), 2) if len(sel) else None, 'H2_all_fade_pts': round(float(H2.fade_pts.mean()), 2),
                                  'H2_usd': round(float(usd.mean()), 2) if len(sel) else None, 'H2_usd_by_day': T.day_t(pd.Series(usd.values, index=sel.td.values).groupby(level=0).mean()) if len(sel) else None}
    json.dump(res, open(os.path.join(T.OUT, 'whole_story.json'), 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
