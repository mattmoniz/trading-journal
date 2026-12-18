"""Register row 621: forward check, crude / gold entries after a wall's 2nd+ test once price pulled away (prereg docs/WALL_RETEST_FORWARD_PREREG_20261216.md, frozen 2026-12-16).
  status   build any new recorded CL / GC depth days (after 2026-12-16) and count qualifying days and entries (NO outcome read)
  judge    refuses until both have >= 20 days; ONE look; Holm over C (crude) and G (gold)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/wall_retest_forward.py status|judge"""
import glob
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import wall_age_map as M  # noqa: E402

FIRST = '2026-12-17'; MIN_DAYS = 20; SPEC = {'C': ('CL', 16, 2), 'G': ('GC', 30, 3)}; S_DEADLINE = '2027-02-28'   # S = gold slow scale (prereg A1), own function below
OUTF = os.path.join(M.ROOT, 'scratch', 'tape_state', 'wall_retest_forward')


def build_new(root):
    import wall_chart_grid as G   # the chart grid feeds row 622 (wall_any_tf.py --forward)
    for d in M.all_dates(root):
        if d >= FIRST and d < pd.Timestamp.now().strftime('%Y-%m-%d'):   # whole days only
            if not os.path.exists(os.path.join(M.OUT, root, f'{d}.npz')): print(root, d, M.build_one(root, d), flush=True)
            if not os.path.exists(os.path.join(G.OUT, root, f'{d}.npz')): print(root, d, 'grid', G.build_one(root, d), flush=True)


def entries(root, push, min_num, with_outcomes):
    orig = M.wall_events; M.wall_events = lambda s_t, bb, ba, wl, near, out: orig(s_t, bb, ba, wl, near, out, push)
    try:
        P = []
        for p in sorted(glob.glob(os.path.join(M.OUT, root, '*.npz'))):
            d = os.path.basename(p)[:10]
            if d < FIRST: continue
            T = M.events_frame(np.load(p), root)
            if T is None: continue
            T = T[(T.kind == 2) & (T.gok == 1) & (T.num >= min_num)].sort_values('rule').drop_duplicates(['ghost', 'side', 'L', 't'])
            if not with_outcomes: T = T[['ghost', 'side', 'L', 't', 'num']]
            P.append(T.assign(date=d))
        return pd.concat(P) if P else pd.DataFrame()
    finally:
        M.wall_events = orig


def slow_entries(with_outcomes, near=30, push=50, k=50, horizon=7_200_000_000):
    """Rule S (prereg A1): gold walls alive >= 60 min with a valid ghost; entry after a 50-tick push following the 2nd near approach (near = 30 ticks); first passage +/- 50 ticks in 2 h."""
    R = []
    for p in sorted(glob.glob(os.path.join(M.OUT, 'GC', '*.npz'))):
        d = os.path.basename(p)[:10]
        if d < FIRST: continue
        z = np.load(p); Wl = z['walls'].astype(np.int64); wt = z['wt']; s_t = z['s_t']; bb = z['s_bb'].astype(np.int64); ba = z['s_ba'].astype(np.int64); mid = (bb + ba) / 2
        keep = np.where(((wt[:, 1] - wt[:, 0]) >= 3_600_000_000) & (Wl[:, 7] == 1))[0]
        if not len(keep): continue
        wl = np.vstack([np.c_[Wl[keep, 1], Wl[keep, 2], wt[keep, 0], wt[keep, 1], keep, np.zeros(len(keep), np.int64)],
                        np.c_[1 - Wl[keep, 1], Wl[keep, 6], wt[keep, 0], wt[keep, 1], keep, np.ones(len(keep), np.int64)]]).astype(np.int64)
        out = np.zeros((2_000_000, 8), np.int64); n = M.wall_events(s_t, bb, ba, wl, near, out, push); E = out[:n]; E = E[(E[:, 1] == 2) & (E[:, 2] == 2)]
        for e in E:
            row = wl[e[0]]; rec = dict(date=d, ghost=int(row[5]), side=int(row[0]), L=int(row[1]), t=int(e[6]))
            if with_outcomes:
                sg = 1 if row[0] == 0 else -1; i = e[5]; x0 = mid[i]; fp = 0; last = 0.0; j = i + 1
                while j < len(s_t) and s_t[j] - s_t[i] <= horizon:
                    x = sg * (mid[j] - x0); last = x
                    if x >= k: fp = 1; break
                    if x <= -k: fp = -1; break
                    j += 1
                rec.update(fp20=fp, usd=(k if fp == 1 else (-k if fp == -1 else last)) * M.USD_TICK['GC'] - M.COST['GC'])
            R.append(rec)
    return pd.DataFrame(R).drop_duplicates(['ghost', 'side', 'L', 't']) if R else pd.DataFrame()


def status():
    for root in ('CL', 'GC'): build_new(root)
    for k, (root, push, mn) in SPEC.items():
        T = entries(root, push, mn, False)
        if T.empty: print(k, root, 'no forward days yet'); continue
        both = T.groupby('date').ghost.nunique().eq(2).sum()
        print(k, root, f'days {T.date.nunique()} (with wall + ghost entries {both}) entries wall {int((T.ghost == 0).sum())} ghost {int((T.ghost == 1).sum())}; judge at {MIN_DAYS} days')
    T = slow_entries(False)
    print('S GC slow', 'no forward days yet' if T.empty else f'days with wall + ghost entries {int(T.groupby("date").ghost.nunique().eq(2).sum())} entries wall {int((T.ghost == 0).sum())} ghost {int((T.ghost == 1).sum())}')


def judge():
    rd = os.path.join(OUTF, 'judge.json'); assert not os.path.exists(rd), 'refused: already judged'
    for root in ('CL', 'GC'): build_new(root)
    cnt = {k: entries(r, p, m, False) for k, (r, p, m) in SPEC.items()}; cnt['S'] = slow_entries(False)
    days = {k: int(v.groupby('date').ghost.nunique().eq(2).sum()) if len(v) else 0 for k, v in cnt.items()}
    assert min(days['C'], days['G']) >= MIN_DAYS and (days['S'] >= MIN_DAYS or pd.Timestamp.now() >= pd.Timestamp(S_DEADLINE)), f'refused: qualifying days {days} < {MIN_DAYS} (S may wait until {S_DEADLINE})'
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='wall_retest_forward_20261216', dataWindow=f'CL / GC recorded depth {FIRST}..', kind='EXPLORE', tests=3,
                        script='scripts/tape_state/wall_retest_forward.py', prereg='docs/WALL_RETEST_FORWARD_PREREG_20261216.md', claimSlug='wall_retest_forward_20261216',
                        label='Row 621 forward judge: C crude P16 test 2+, G gold P30 test 3+, S gold slow test 2, wall vs ghost'))], cwd=M.ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    from scipy import stats as SS
    res = {'look': look}
    for k in list(SPEC) + ['S']:
        root = SPEC[k][0] if k in SPEC else 'GC'; T = entries(root, SPEC[k][1], SPEC[k][2], True) if k in SPEC else slow_entries(True); d = T.groupby(['date', 'ghost']).fp20.mean().unstack().dropna(); x = d[0] - d[1]
        t = float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))); p = float(SS.t.sf(t, len(x) - 1)); w = T[T.ghost == 0]
        res[k] = dict(root=root, days=int(len(x)), n_wall=int(len(w)), n_ghost=int((T.ghost == 1).sum()), fp20_wall=round(float(w.fp20.mean()), 3), fp20_ghost=round(float(T[T.ghost == 1].fp20.mean()), 3),
                      excess=round(float(x.mean()), 3), t=round(t, 2), p_one=round(p, 4), usd_wall=round(float(w.usd.mean()), 2), days_ahead=int((x > 0).sum()))
    ps = sorted((res[k]['p_one'], k) for k in list(SPEC) + ['S'])
    for i, (p, k) in enumerate(ps):
        e = res[k]; holm = p <= 0.05 / (len(ps) - i) and all(res[kk]['p_one'] <= 0.05 / (len(ps) - j) for j, (_pp, kk) in enumerate(ps[:i]))
        if k == 'S' and e['days'] < MIN_DAYS and not holm: e['verdict'] = 'UNDERPOWERED'; continue
        e['verdict'] = 'CONFIRMED' if holm and e['excess'] > 0 and e['usd_wall'] > 0 else ('LEAN' if e['excess'] > 0 and p <= 0.10 else 'NOT CONFIRMED')
    os.makedirs(OUTF, exist_ok=True); json.dump(res, open(rd, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    a = sys.argv[1:] or ['']
    if a[0] == 'status': status()
    elif a[0] == 'judge': judge()
    else: sys.exit(__doc__)
