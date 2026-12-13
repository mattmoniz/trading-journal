"""Register row 445: what separates turns that work from turns that fail at prior pivots. Prereg docs/TAPELENS_PIVOT_ANATOMY_PREREG_20261210.md.
Candidates = row 444 touch episodes (scripts/tape_state/pivot_turn.py iter_episodes); TOUCH entry = 3rd episode bar close, EF entry = the FLIP bar.
Factors use bars up to the entry bar only; labels = stop-free fade move (ATR20 units) 15/30/60 min, MAE before +1 ATR, +1 before -1.5 ATR.
LEARN = first 2/3 of the 97 days: keep factors with a same-sign rank correlation in both LEARN halves and |rho| >= 0.05; score = signed sum of
LEARN-referenced percentile ranks; stop = 80th pct MAE of LEARN fades that reached +1 ATR. CHECK = last 1/3 (frozen recipe): label by score tercile,
top-tercile trade (tick walk, 60 min, MNQ costs, opposite-side placebo) vs all candidates. Logs the look first (hr-023).
Usage: scratch/.venv/bin/python scripts/tape_state/pivot_anatomy.py"""
import os, sys, json, subprocess, collections
import numpy as np, pandas as pd
from scipy.stats import spearmanr
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import states, store
from validate import block_ci
from lull_turn import prior_move, et_dt
from lull_confirm_trade import rth_cut
from absorbed_trade import walk
from pivot_turn import arrays, iter_episodes, exh_flip, BASE_FROM, EXP_FROM, EXP_TO, OUT, TICK, US
FAMILY = 'tapelens_pivot_anatomy_20261210'
FEATS = ['k', 'age', 'today', 'poke', 'close_pos', 'push', 'appr_act', 'appr_agg', 'with_trend', 'exh', 'exh_z', 'flip', 'took_into', 'pulled_into',
         'absorbed_against', 'refill_def', 'book_ratio', 'flow_def', 'pull_share_into', 'last3_act', 'last3_delta', 'tod', 'atr']


def log_look():
    look = {'family': FAMILY, 'dataWindow': f'NQ 500-vol replay {EXP_FROM}..{EXP_TO}: LEARN first 2/3, CHECK last 1/3', 'kind': 'EXPLORE', 'tests': 4,
            'label': 'Row 445 pivot-turn anatomy: factors of working vs failing fades, LEARN -> frozen recipe -> CHECK', 'script': 'scripts/tape_state/pivot_anatomy.py',
            'prereg': 'docs/TAPELENS_PIVOT_ANATOMY_PREREG_20261210.md', 'claimSlug': FAMILY}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def features(bars, A, E, e, idx_by_td):
    t, P, B, i, atr = E['t'], E['P'], E['B'], E['i'], E['atr']; H, L, C, TD = A['H'], A['L'], A['C'], A['TD']
    epx = [j for j in E['ep'] if j <= e] or [e]
    f = {'k': E['k'], 'age': i - E['piv'], 'today': 1.0 if bars[E['piv']]['td'] == TD[i] else 0.0}
    f['poke'] = ((H[i:e + 1].max() - P) if t == 1 else (P - L[i:e + 1].min())) / B
    f['close_pos'] = ((P - C[e]) if t == 1 else (C[e] - P)) / B
    a0 = max(0, i - 11)
    f['push'] = t * (C[i - 1] - C[a0]) / atr if TD[a0] == TD[i] else np.nan
    appr = [j for j in range(max(0, i - 10), i) if TD[j] == TD[i]]
    f['appr_act'] = np.nanmean([bars[j].get('ActPct', np.nan) if bars[j].get('ActPct') is not None else np.nan for j in appr]) if appr else np.nan
    f['appr_agg'] = np.nanmean([bars[j].get('AggPct', np.nan) if bars[j].get('AggPct') is not None else np.nan for j in appr]) if appr else np.nan
    pm = prior_move(bars, i, idx_by_td); f['with_trend'] = float(np.sign(pm) * t) if pm else 0.0
    rz = []
    for j in epx:
        lo = max(0, j - 100); mu, sd = A['RNG'][lo:j].mean(), A['RNG'][lo:j].std(); rz.append((A['RNG'][j] - mu) / sd if sd > 0 else 0.0)
    f['exh_z'] = max(rz); f['exh'] = 1.0 if f['exh_z'] >= 2 else 0.0
    f['flip'] = 1.0 if any(np.sign(A['D'][j]) == -t and (bars[j].get('AggPct') or 0) >= 50 for j in epx) else 0.0
    f['took_into'] = sum(1 for j in epx if bars[j].get('st') == t); f['pulled_into'] = sum(1 for j in epx if bars[j].get('st') == 2 * t)
    f['absorbed_against'] = sum(1 for j in epx if bars[j].get('st') == 3 * t)
    mk = 'markA' if t == 1 else 'markB'
    f['refill_def'] = 1.0 if any(bars[j].get(mk) is not None and abs(bars[j][mk] / 4 - P) <= B for j in epx) else 0.0
    be = bars[e]
    f['book_ratio'] = (np.log((be['askK'] + 1) / (be['bidK'] + 1)) * t) if be.get('askK') is not None and be.get('bidK') is not None else np.nan
    fl = [bars[j].get('flow') for j in epx if bars[j].get('flow') is not None]; f['flow_def'] = -t * float(sum(fl)) if fl else np.nan
    ps = [bars[j]['pull_share'] for j in epx if bars[j].get('pull_share') is not None and np.sign(bars[j].get('move', 0)) == t]
    f['pull_share_into'] = float(np.mean(ps)) if ps else np.nan
    l3 = [j for j in range(e - 2, e + 1) if TD[j] == TD[e]]
    acts = [bars[j]['ActPct'] for j in l3 if bars[j].get('ActPct') is not None]; f['last3_act'] = float(np.mean(acts)) if acts else np.nan
    f['last3_delta'] = -t * float(sum(bars[j].get('dfrac', 0) or 0 for j in l3))
    tt = et_dt(bars[e]['t1']); f['tod'] = ((tt.hour - 18) % 24) * 60 + tt.minute; f['atr'] = atr
    return f


def labels(bars, A, e, fade, atr):
    td = A['TD'][e]; t_in = bars[e + 1]['t0']; entry = A['O'][e + 1]; out = {}
    for T in (15, 30, 60):
        j = e + 1; last = None
        while j < A['n'] and A['TD'][j] == td and bars[j]['t1'] <= t_in + T * 60 * US: last = j; j += 1
        out[f'mv{T}'] = fade * (A['C'][last] - entry) / atr if last is not None else np.nan
    j = e + 1; worst = 0.0; reached = False; hit = np.nan
    while j < A['n'] and A['TD'][j] == td and bars[j]['t1'] <= t_in + 60 * 60 * US:
        fav = fade * ((A['H'][j] if fade > 0 else A['L'][j]) - entry) / atr; adv = -fade * ((A['L'][j] if fade > 0 else A['H'][j]) - entry) / atr
        if np.isnan(hit):
            if adv >= 1.5: hit = 0.0
            elif fav >= 1: hit = 1.0
        if not reached:
            worst = max(worst, adv)
            if fav >= 1: reached = True
        j += 1
    out['mae'] = worst; out['reached1'] = 1.0 if reached else 0.0; out['hit'] = 0.0 if np.isnan(hit) else hit
    return out


def day_t(df, col):
    g = df.groupby('td')[col].mean(); g = g.dropna()
    if len(g) < 5: return {'days': int(len(g))}
    se = g.std(ddof=1) / np.sqrt(len(g))
    return {'days': int(len(g)), 'mean': round(float(g.mean()), 3), 'ci90': [round(v, 3) for v in block_ci(g.to_numpy(), mean_block=1)], 't': round(float(g.mean() / se), 2) if se > 0 else None}


def main():
    look_id = log_look()
    all_days = store.trading_days(BASE_FROM, EXP_TO)
    bars = states.classify(states.load(all_days, [])['v500'], 'v500'); A = arrays(bars)
    days = [d for d in all_days if EXP_FROM <= d <= EXP_TO]; n_learn = int(round(len(days) * 2 / 3))
    learn_days, check_days = days[:n_learn], days[n_learn:]; lh = learn_days[len(learn_days) // 2]
    idx_by_td = {}
    for i, b in enumerate(bars): idx_by_td.setdefault(b['td'], []).append(i)
    rows = []
    for E in iter_episodes(bars, days, A):
        ents = []
        if len(E['ep']) >= 3: ents.append(('TOUCH', E['ep'][2]))
        fb, _ = exh_flip(bars, A, E['ep'], E['t'], E['i'])
        if fb is not None: ents.append(('EF', fb))
        for kind, e in ents:
            if e + 1 >= A['n'] or A['TD'][e + 1] != A['TD'][e]: continue
            r = {'kind': kind, 'sess': E['sess'], 'td': A['TD'][e], 'e': e, 'fade': -E['t'], 'P': E['P'], 'atrv': E['atr']}
            r.update(features(bars, A, E, e, idx_by_td)); r.update(labels(bars, A, e, -E['t'], E['atr'])); rows.append(r)
    df = pd.DataFrame(rows); df['part'] = np.where(df['td'].isin(learn_days), 'LEARN', 'CHECK')
    res = {'look_id': look_id, 'learn_days': [learn_days[0], learn_days[-1]], 'check_days': [check_days[0], check_days[-1]], 'cells': {}}
    tick_cache = {}
    def ticks(td):
        if td not in tick_cache:
            if len(tick_cache) > 2: tick_cache.clear()
            s = store.load_session(td); tick_cache[td] = (s['ts_us'].to_numpy(), s['price'].to_numpy())
        return tick_cache[td]
    for sess in ('RTH', 'GLOBEX'):
        for kind in ('TOUCH', 'EF'):
            d = df[(df.sess == sess) & (df.kind == kind)].copy(); Lr = d[d.part == 'LEARN']; Ck = d[d.part == 'CHECK']
            if len(Lr) < 60 or len(Ck) < 20: res['cells'][f'{sess}|{kind}'] = {'n_learn': len(Lr), 'n_check': len(Ck), 'note': 'too few'}; continue
            table, kept = [], []
            for fnm in FEATS:
                x = Lr[[fnm, 'mv30', 'td']].dropna()
                if x[fnm].nunique() < 2: continue
                rho = spearmanr(x[fnm], x['mv30']).statistic
                h1 = x[x.td < lh]; h2 = x[x.td >= lh]
                r1 = spearmanr(h1[fnm], h1['mv30']).statistic if h1[fnm].nunique() > 1 else np.nan
                r2 = spearmanr(h2[fnm], h2['mv30']).statistic if h2[fnm].nunique() > 1 else np.nan
                try: q = x.groupby(pd.qcut(x[fnm].rank(method='first'), 5, labels=False))['mv30'].mean().round(3).tolist()
                except Exception: q = None
                keep = bool(abs(rho) >= 0.05 and np.sign(r1) == np.sign(r2) == np.sign(rho))
                table.append({'factor': fnm, 'rho': round(float(rho), 3), 'rho_h1': round(float(r1), 3), 'rho_h2': round(float(r2), 3), 'mv30_by_quintile': q, 'kept': keep})
                if keep: kept.append((fnm, float(np.sign(rho))))
            def score(frame):
                s = np.zeros(len(frame))
                for fnm, sg in kept:
                    ref = np.sort(Lr[fnm].dropna().to_numpy()); v = frame[fnm].to_numpy()
                    pct = np.where(np.isnan(v), 0.5, np.searchsorted(ref, v, 'right') / max(len(ref), 1))
                    s += sg * (pct - 0.5)
                return s
            Lr = Lr.assign(score=score(Lr)); Ck = Ck.assign(score=score(Ck))
            cut = np.quantile(Lr['score'], [1 / 3, 2 / 3]) if kept else [0, 0]
            Ck = Ck.assign(terc=np.digitize(Ck['score'], cut)); Lr = Lr.assign(terc=np.digitize(Lr['score'], cut))
            good = Lr[Lr.reached1 == 1]; stop_atr = float(np.quantile(good['mae'], 0.8)) if len(good) >= 10 else 1.0
            stop_atr = max(stop_atr, 0.25)
            # CHECK: label by tercile, top - bottom per day
            tb = []
            for dd in check_days:
                a = Ck[(Ck.td == dd) & (Ck.terc == 2)]['mv30'].dropna(); b = Ck[(Ck.td == dd) & (Ck.terc == 0)]['mv30'].dropna()
                if len(a) and len(b): tb.append({'td': dd, 'v': a.mean() - b.mean()})
            tbdf = pd.DataFrame(tb)
            # CHECK trades (one position per cell at a time), top tercile and all
            trades = {'TOP': [], 'ALL': []}
            for grp in ('TOP', 'ALL'):
                sub = (Ck[Ck.terc == 2] if grp == 'TOP' else Ck).sort_values(['td', 'e']); busy = -1
                for _, r in sub.iterrows():
                    e = int(r.e); t_in = bars[e + 1]['t0']
                    if t_in <= busy: continue
                    raw = A['O'][e + 1]; side = int(r.fade); fill = raw + side * TICK; dist = stop_atr * r.atrv; stop = fill - side * dist
                    t_out = t_in + 60 * 60 * US
                    if sess == 'RTH': t_out = min(t_out, rth_cut(t_in))
                    tk = ticks(r.td); ex, how = walk(tk, t_in, t_out, fill, stop, side)
                    fo = raw - side * TICK; so = fo + side * dist; exo, _ = walk(tk, t_in, t_out, fo, so, -side)
                    trades[grp].append({'td': r.td, 'usd': side * (ex - fill) * 2 - 2, 'usd_o': -side * (exo - fo) * 2 - 2, 'how': how}); busy = t_out
            tr_out = {}
            for grp, tl in trades.items():
                if not tl: tr_out[grp] = {'n': 0}; continue
                t_df = pd.DataFrame(tl); u = t_df.usd.to_numpy(); o = t_df.usd_o.to_numpy(); rng = np.random.default_rng(0)
                draws = np.array([np.where(rng.random(len(u)) < 0.5, u, o).mean() for _ in range(1000)])
                tr_out[grp] = {'n': len(tl), 'usd': round(float(u.mean()), 2), 'win': round(100 * float((u > 0).mean()), 1), 'stopped': round(100 * float((t_df.how == 'STOP').mean()), 1),
                               'day': day_t(t_df, 'usd'), 'placebo_beaten': round(100 * float((u.mean() > draws).mean()), 1)}
            res['cells'][f'{sess}|{kind}'] = {
                'n_learn': len(Lr), 'n_check': len(Ck), 'factor_table_LEARN': table, 'kept': kept, 'stop_atr_from_LEARN': round(stop_atr, 3),
                'LEARN_mv30_by_tercile': Lr.groupby('terc')['mv30'].mean().round(3).to_dict(),
                'CHECK_mv30_by_tercile': Ck.groupby('terc')['mv30'].mean().round(3).to_dict(), 'CHECK_n_by_tercile': Ck.groupby('terc').size().to_dict(),
                'CHECK_top_minus_bottom_mv30': day_t(tbdf, 'v') if len(tbdf) else {'days': 0},
                'CHECK_hit_by_tercile': Ck.groupby('terc')['hit'].mean().round(3).to_dict(), 'CHECK_trades': tr_out}
    df.to_parquet(os.path.join(OUT, 'pivot_anatomy_rows.parquet'))
    json.dump(res, open(os.path.join(OUT, 'pivot_anatomy.json'), 'w'), indent=1, default=float)
    print('look', look_id)
    for k, v in res['cells'].items():
        print('=====', k, {x: v.get(x) for x in ('n_learn', 'n_check', 'kept', 'stop_atr_from_LEARN', 'LEARN_mv30_by_tercile', 'CHECK_mv30_by_tercile', 'CHECK_n_by_tercile', 'CHECK_top_minus_bottom_mv30', 'CHECK_hit_by_tercile', 'CHECK_trades', 'note')})


if __name__ == '__main__':
    main()
