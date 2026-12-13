"""How profitable runs stop (user 2026-12-11 ~16:55: 'study the shape of when the market stops moving that direction ... 50 / 100 / 150 points ...
Sometimes if price lingers too much'). DESCRIBES ONLY (LEARN; no test): row 457 S LEARN entries held as in row 460 (original stop, minute walk to
stop / cut). A STALL event = a trade with best run >= 50 pt that has gone k minutes (k = 5, 10, 15, 20, 30) without a new best.
At the event: exit-now net (bar close) vs the hold result, and whether the run later made a new best. Shapes: stall range, volume in the stall vs
the run leg, stall delta. A test of a chosen linger exit vs HOLD comes after, pre-registered, on the gate.
Usage: scratch/.venv/bin/python scripts/tape_state/run_stalls.py
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T, level_fight_hold as H                    # noqa: E402
import validate as V                                             # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'managed_exits'); FEE, SLIP = 1.0, 0.25; KS = (5, 10, 15, 20, 30); MIN_RUN = 50.0


def log_look():
    look = {'family': 'managed_exits_fight_20261211', 'dataWindow': 'NQ minutes LEARN 2023-04..2025-06 (S trades)', 'kind': 'EXPLORE', 'tests': 0,
            'label': 'Row 460 described: stall (linger) events in 50+ pt runs, exit-now vs hold, by stall length / run size / volume dry-up / range (user 16:55)',
            'script': 'scripts/tape_state/run_stalls.py', 'prereg': 'docs/MANAGED_EXITS_PREREG_20261211.md', 'claimSlug': 'managed_exits_fight_20261211'}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def stalls(D, e, wd, entry, stop, adr):
    """Hold walk (stop first in a bar; gap -> open). Returns (hold_net, final_best, events)."""
    sec, o, h, l, c, v = D['sec'], D['o'], D['h'], D['l'], D['c'], D['v']; dl = D['buy'] - D['sell']
    last = T.cut_sec(sec[e]); n = len(sec); best = 0.0; jb = e; j = e; ev = []
    while j < n and sec[j] <= last:
        adverse = l[j] if wd > 0 else h[j]
        if wd * (adverse - stop) <= 0:
            px = o[j] if wd * (o[j] - stop) <= 0 else stop; return wd * (px - entry) - FEE - SLIP, best, ev
        f = wd * ((h[j] if wd > 0 else l[j]) - entry)
        if f > best: best, jb = f, j
        k = j - jb
        if best >= MIN_RUN and k in KS:
            seg = slice(jb + 1, j + 1); leg = slice(e, jb + 1)
            vr = v[seg].mean() / max(v[leg].mean(), 1e-9); rg = (h[seg].max() - l[seg].min()) / adr; dd = wd * dl[seg].sum() / max(v[seg].sum(), 1)
            ev.append({'k': k, 'best': best, 'now': wd * (c[j] - entry) - FEE - SLIP, 'vol_ratio': vr, 'stall_range_adr': rg, 'stall_delta': dd, 'clock': int(sec[j])})
        j += 1
    return wd * (c[max(e, min(j, n) - 1)] - entry) - FEE - SLIP, best, ev


def ci(x):
    x = np.asarray(x, float)
    return [round(float(x.mean()), 2), *[round(float(q), 2) for q in V.block_ci(x, mean_block=5)]] if len(x) >= 30 else [round(float(x.mean()), 2) if len(x) else None]


def main():
    print('look', log_look(), flush=True)
    ids = set(pd.read_parquet(os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight', 'hold_learn.parquet'), columns=['eid']).eid)
    E = H.episodes('learn'); E = E[E.eid.isin(ids)].sort_values(['td', 't_res']); days, _ = T.load_days(); rows = []
    for r in E.itertuples():
        D = days.get(r.td)
        if D is None: continue
        e = int(np.searchsorted(D['sec'], (int(r.t_res) + 1) * 60))
        if e >= len(D['sec']) or D['sec'][e] != (int(r.t_res) + 1) * 60: continue
        hold, fbest, ev = stalls(D, e, int(r.win_dir), float(r.entry), float(r.stop), float(r.adr))
        for x in ev: rows.append({**x, 'eid': r.eid, 'td': r.td, 'sess': r.sess, 'hold': hold, 'cont': fbest > x['best'] + 0.01, 'R': float(r.stop_pts)})
    Z = pd.DataFrame(rows).sort_values(['td', 'clock']); Z['gain_exit'] = Z.now - Z.hold; Z.to_parquet(os.path.join(OUT, 'stall_events.parquet'))
    Z['run_b'] = pd.cut(Z.best, [50, 100, 150, 1e9], labels=['50-100', '100-150', '150+'], right=False)
    out = {'n_events': len(Z), 'n_trades': int(Z.eid.nunique()), 'by_k': {}, 'by_k_run': {}, 'by_k_volratio': {}, 'by_k_range': {}}
    for k, g in Z.groupby('k'):
        out['by_k'][int(k)] = {'n': len(g), 'p_new_best_later': round(float(g.cont.mean()), 3), 'exit_minus_hold': ci(g.gain_exit)}
        for b, gb in g.groupby('run_b', observed=True): out['by_k_run'][f'{k}m {b}'] = {'n': len(gb), 'p_new_best_later': round(float(gb.cont.mean()), 3), 'exit_minus_hold': ci(gb.gain_exit)}
        for name, col in (('by_k_volratio', 'vol_ratio'), ('by_k_range', 'stall_range_adr')):
            q = pd.qcut(g[col], 3, labels=['low', 'mid', 'high'])
            for b, gb in g.groupby(q, observed=True): out[name][f'{k}m {col} {b}'] = {'n': len(gb), 'p_new_best_later': round(float(gb.cont.mean()), 3), 'exit_minus_hold': ci(gb.gain_exit)}
    json.dump(out, open(os.path.join(OUT, 'stalls_described.json'), 'w'), indent=1); print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
