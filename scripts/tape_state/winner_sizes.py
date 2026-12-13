"""What ruins the fight trade's profitability (user 2026-12-11 ~16:40): small cuts? big winners? cut too short? are 100 / 200 pt winners possible?
DESCRIBES ONLY (no test): the row 457 S trades (LEARN 2023-04..2025-06) and the row 459 gate trades (2025-07..2026-12-10), entered WITH the move out
of the fight at the resolution entry, original stop (tol past the zone). Minute-bar walk: no target, held to the stop or the session cut
(tug_of_war.walk semantics: stop checked first in a bar, gap through the stop fills at the open). Reports the run each trade made before its stop,
and three exits on the same entries: the tested 1:1 bracket, hold-to-stop-or-close, and a give-back exit described in the output.
Usage: scratch/.venv/bin/python scripts/tape_state/winner_sizes.py
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import tug_of_war as T, level_fight_hold as H                    # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_dir'); FEE, SLIP, TICK = 1.0, 0.25, 0.25


def log_look():
    look = {'family': 'tussle_direction_model_20261211', 'dataWindow': 'NQ minutes 2023-04..2026-12-10 (S LEARN + row 459 gate trades)', 'kind': 'EXPLORE', 'tests': 0,
            'label': 'Row 459 described: winner / loser size anatomy of the fight trade (run before stop, hold-to-close, give-back), user 16:40 question', 'script': 'scripts/tape_state/winner_sizes.py',
            'prereg': 'docs/TUSSLE_DIRECTION_MODEL_PREREG_20261211.md', 'claimSlug': 'tussle_direction_model_20261211'}
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[-1]


def ride(D, e, wd, entry, stop, give_frac=0.5, arm_pts=None):
    """Walk from bar e to the stop or the session cut. Returns run before the stop (pts), minutes, hold-to-close net, give-back net.
    Give-back: once the run reaches arm_pts, exit if price gives back give_frac of the best run (checked on bar lows / highs, fill at that level)."""
    sec = D['sec']; s0 = sec[e]; last = T.cut_sec(s0); j = e; best = 0.0; gb = None; n = len(sec)
    while j < n and sec[j] <= last:
        o, h, l = D['o'][j], D['h'][j], D['l'][j]
        adverse = l if wd > 0 else h; fav = h if wd > 0 else l
        if wd * (adverse - stop) <= 0:                                  # stopped (checked first)
            px = o if wd * (o - stop) <= 0 else stop
            hold = wd * (px - entry) - FEE - SLIP
            if gb is None and arm_pts is not None and best >= arm_pts:   # give-back level sits above the stop: it fills first
                lvl = entry + wd * best * (1 - give_frac); gb = wd * ((o if wd * (o - lvl) <= 0 else lvl) - entry) - FEE - SLIP
            return best, (sec[j] - s0) / 60, hold, (gb if gb is not None else hold), 'STOP'
        if gb is None and arm_pts is not None and best >= arm_pts:
            lvl = entry + wd * best * (1 - give_frac)
            if wd * (adverse - lvl) <= 0: gb = wd * ((o if wd * (o - lvl) <= 0 else lvl) - entry) - FEE - SLIP
        best = max(best, wd * (fav - entry)); j += 1
    cl = D['c'][max(e, j - 1)]; hold = wd * (cl - entry) - FEE - SLIP
    return best, (sec[min(j, n - 1)] - s0) / 60, hold, (gb if gb is not None else hold), 'CLOSE'


def trades():
    A = pd.read_parquet(os.path.join(ROOT, 'scratch', 'tape_state', 'level_fight', 'hold_learn.parquet'), columns=['eid', 'X_T1'])
    E1 = H.episodes('learn'); E1 = E1[E1.eid.isin(set(A.eid))].merge(A, on='eid'); E1['period'] = 'LEARN 2023-04..2025-06'
    E2 = H.episodes('check'); E2['period'] = 'NOW 2025-07..2026-12'; E2['X_T1'] = np.nan
    return pd.concat([E1, E2], ignore_index=True)


def main():
    print('look', log_look(), flush=True)
    X = trades(); days, _ = T.load_days(); rows = []
    for r in X.itertuples():
        D = days.get(r.td)
        if D is None: continue
        e = int(np.searchsorted(D['sec'], (int(r.t_res) + 1) * 60))
        if e >= len(D['sec']) or D['sec'][e] != (int(r.t_res) + 1) * 60: continue
        wd = int(r.win_dir); R = float(r.stop_pts)
        best, mins, hold, gb, end = ride(D, e, wd, float(r.entry), float(r.stop), 0.5, arm_pts=R)
        rows.append({'period': r.period, 'sess': r.sess, 'R': R, 'adr': r.adr, 'run': best, 'mins': mins, 'hold': hold, 'gb': gb, 'end': end, 'x_t1': r.X_T1})
    Z = pd.DataFrame(rows); out = {}
    for (per, ses), g in Z.groupby(['period', 'sess']):
        k = f'{per} {ses}'; st = g[g.end == 'STOP']
        out[k] = {'n': len(g), 'median_risk_pts': round(float(g.R.median()), 1),
                  'run_before_stop_share': {f'>={x}': round(float((g.run >= x).mean()) * 100, 1) for x in (25, 50, 100, 200)},
                  'run_ge_1R': round(float((g.run >= g.R).mean()) * 100, 1), 'run_ge_3R': round(float((g.run >= 3 * g.R).mean()) * 100, 1),
                  'stopped_eventually': round(float((g.end == 'STOP').mean()) * 100, 1),
                  'stopped_after_1R_run': round(float(((g.end == 'STOP') & (g.run >= g.R)).mean()) * 100, 1),
                  'stopped_with_lt_5pt_run': round(float(((g.end == 'STOP') & (g.run < 5)).mean()) * 100, 1),
                  'hold_to_stop_or_close': {'net': round(float(g.hold.mean()), 2), 'win_share': round(float((g.hold > 0).mean()) * 100, 1),
                                            'avg_win': round(float(g.hold[g.hold > 0].mean()), 1), 'avg_loss': round(float(g.hold[g.hold <= 0].mean()), 1),
                                            'share_ge_100': round(float((g.hold >= 100).mean()) * 100, 1), 'pnl_from_ge_100': round(float(g.hold[g.hold >= 100].sum() / len(g)), 2),
                                            'top5pct_share_of_gross_win': round(float(g.hold[g.hold > 0].nlargest(max(1, len(g) // 20)).sum() / g.hold[g.hold > 0].sum()) * 100, 1)},
                  'giveback_half_after_1R': {'net': round(float(g.gb.mean()), 2), 'win_share': round(float((g.gb > 0).mean()) * 100, 1)},
                  'bracket_1to1_net': round(float(g.x_t1.mean()), 2) if g.x_t1.notna().any() else None}
    json.dump(out, open(os.path.join(OUT, 'winner_sizes.json'), 'w'), indent=1); print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
