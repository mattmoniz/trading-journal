"""Describe-only (look 1287, family giveback_anatomy_20261211): the trades that reach +20 and come back to a loss (group 2) vs those that keep it (group 3),
row 460 S entries, RTH LEARN 2023-04..2025-06, real and random-direction entries. What is visible AT the +20 moment (causal), and how the keepers move
after +20 (path, descriptive). User 2026-12-11: 'synthesize the nature of the trades we're losing ... commonalities ... how are we giving back so many'.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/giveback_anatomy.py
"""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import tug_of_war as T, level_fight_hold as H, take_profit_grid as G                 # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'giveback_anatomy'); TICK, T20, SEED = 0.25, 20.0, 460


def anatomy(D, e, wd, entry, stop, adr, rth_open):
    o, h, l, c, v, sec = D['o'], D['h'], D['l'], D['c'], D['v'], D['sec']; last = T.cut_sec(sec[e]); j1 = e
    while j1 < len(sec) and sec[j1] <= last: j1 += 1
    out, adv, fav, js = G.walk_targets(o[e:j1], h[e:j1], l[e:j1], c[e:j1], wd, entry, stop, {})
    k = np.nonzero(fav[:js] >= T20 + TICK)[0]
    r = {'hold': out['HOLD'], 'reach': bool(len(k))}
    if not len(k): return r
    k = int(k[0]); i = e + k
    lo_d, hi_d = float(l[:i].min()), float(h[:i].max()); px20 = entry + wd * T20
    room = ((lo_d + adr) - px20) if wd > 0 else (px20 - (hi_d - adr))
    v_before = v[max(0, i - 10):i].mean() if i > 0 else np.nan; v_day = v[max(0, int(np.searchsorted(sec, T.RTH0))):i].mean() if i > 0 else np.nan
    r.update({'min_to20': k, 'hour': int((sec[e] // 3600 + 18) % 24), 'long': wd > 0, 'with_day': (wd * (entry - rth_open) > 0) if rth_open else None,
              'from_open_adr': wd * (entry - rth_open) / adr if rth_open else np.nan, 'room_adr': room / adr, 'stop_pts': abs(entry - stop), 'adr': adr,
              'vol_pace': v_before / v_day if v_day and v_day > 0 else np.nan})
    pk = np.maximum.accumulate(fav[k:js]) if js > k else np.array([T20]); dd = pk - (wd * ((l if wd > 0 else h)[i:e + js] - entry) if js > k else 0)
    r.update({'peak': float(fav[:js].max()), 'min_after20': float(np.min(wd * ((l if wd > 0 else h)[i + 1:e + js] - entry))) if js > k + 1 else T20,
              'deepest_pullback': float(np.max(dd)) if js > k else 0.0, 'peak_min': int(np.argmax(fav[:js])), 'end_min': int(js)})
    return r


def main():
    E = H.episodes('learn'); E = E[E.sess == 'RTH']
    ids = set(pd.read_parquet(os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight', 'hold_learn.parquet'), columns=['eid']).eid); E = E[E.eid.isin(ids)]
    days, _ = T.load_days(); rng = np.random.default_rng(SEED); rows = []
    for r in E.sort_values(['td', 't_res']).itertuples():
        D = days.get(r.td); rd = int(rng.choice([-1, 1]))
        if D is None: continue
        sec = D['sec']; e = int(np.searchsorted(sec, (int(r.t_res) + 1) * 60))
        if e >= len(sec) or sec[e] != (int(r.t_res) + 1) * 60: continue
        io = int(np.searchsorted(sec, T.RTH0)); rth_open = float(D['o'][io]) if io < len(sec) and sec[io] == T.RTH0 and io <= e else None
        R, wd, adr = float(r.stop_pts), int(r.win_dir), float(r.adr)
        a = anatomy(D, e, wd, float(r.entry), float(r.stop), adr, rth_open); a.update({'eid': r.eid, 'td': r.td, 'arm': 'real'}); rows.append(a)
        ent = D['o'][e] + rd * TICK; b = anatomy(D, e, rd, ent, ent - rd * R, adr, rth_open); b.update({'eid': r.eid, 'td': r.td, 'arm': 'random'}); rows.append(b)
    Z = pd.DataFrame(rows); os.makedirs(OUT, exist_ok=True); Z.to_parquet(os.path.join(OUT, 'rth_learn.parquet'))
    Z = Z[Z.reach].copy(); Z['kept'] = Z.hold >= 0; res = {}
    for arm in ('real', 'random'):
        z = Z[Z.arm == arm]; d = {'n_reach20': len(z), 'kept_pct': round(float(z.kept.mean()) * 100, 1)}
        feats = ['min_to20', 'hour', 'long', 'with_day', 'from_open_adr', 'room_adr', 'stop_pts', 'adr', 'vol_pace']
        for f in feats:
            x = z[[f, 'kept']].dropna(); xv = x[f].astype(float)
            ranks = xv.rank(); n1 = int(x.kept.sum()); n0 = len(x) - n1
            auc = (ranks[x.kept].sum() - n1 * (n1 + 1) / 2) / max(n1 * n0, 1)
            d[f] = {'kept_median': round(float(xv[x.kept].median()), 3), 'lost_median': round(float(xv[~x.kept].median()), 3), 'auc': round(float(auc), 3)}
            if xv.nunique() > 4:
                q = pd.qcut(xv, 5, duplicates='drop'); d[f]['kept_pct_by_quintile'] = [round(float(g.mean()) * 100, 1) for _, g in x.kept.groupby(q)]
            else:
                d[f]['kept_pct_by_value'] = {str(k): round(float(g.mean()) * 100, 1) for k, g in x.kept.groupby(xv)}
        k3 = z[z.kept]; k2 = z[~z.kept]
        d['keepers_path'] = {'peak_median': round(float(k3.peak.median()), 1), 'deepest_pullback_median': round(float(k3.deepest_pullback.median()), 1),
                             'dipped_below_+5_after_20_pct': round(float((k3.min_after20 < 5).mean()) * 100, 1),
                             'dipped_below_0_after_20_pct': round(float((k3.min_after20 < 0).mean()) * 100, 1),
                             'pullback_ge_half_peak_pct': round(float((k3.deepest_pullback >= 0.5 * k3.peak).mean()) * 100, 1),
                             'minutes_entry_to_end_median': int(k3.end_min.median())}
        d['givebacks_path'] = {'peak_median': round(float(k2.peak.median()), 1), 'peak_ge50_pct': round(float((k2.peak >= 50).mean()) * 100, 1),
                               'peak_ge100_pct': round(float((k2.peak >= 100).mean()) * 100, 1), 'minutes_to_peak_median': int(k2.peak_min.median()),
                               'minutes_peak_to_stop_median': int((k2.end_min - k2.peak_min).median())}
        res[arm] = d
    json.dump(res, open(os.path.join(OUT, 'summary.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
