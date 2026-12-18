"""Row 632 (docs/FIRST_VISIT_BIG_SIZE_HELDBACK_PREREG_20261217.md): first visit to a big resting size goes through it; ONE frozen check on held-back NQ depth days.
Uses the A18 code unchanged (flash_lines.scan_day -> wall_numbers.scan_day). The look is logged BEFORE the scan (the scan writes outcome columns).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/first_visit_size_heldback.py run --user-go "..." """
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402
import flash_lines as FL  # noqa: E402
import wall_numbers as WN  # noqa: E402

LO, HI = '2026-11-02', '2026-12-16'
BIG, SMALL = 16, 0
OUT = os.path.join(M.ROOT, 'scratch', 'tape_state', 'first_visit_size_heldback')


def days():
    out = []
    for d in M.all_dates('NQ'):
        if LO <= d <= HI:
            p = M.files_for('NQ', d)
            if p and os.path.getsize(p) >= 2e7: out.append(d)
    return out


def log_look(user_go, n):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='first_visit_big_size_20261217', dataWindow=f'NQ depth {LO}..{HI} ({n} days, held back)', kind='EXPLORE',
                        tests=1, label='row 632: first visit to big resting size goes through it, ONE frozen held-back check', script='scripts/tape_state/first_visit_size_heldback.py',
                        prereg='docs/FIRST_VISIT_BIG_SIZE_HELDBACK_PREREG_20261217.md', claimSlug='first_visit_big_size_20261217', ref='register row 632 heldback',
                        notes={'user_go': user_go, 'held_back': True}))], cwd=M.ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    lk = json.loads(r.stdout.strip().splitlines()[-1])['id']
    if lk is None: sys.exit('look ref already used: this check was already run')
    return lk


def tstat(x):
    x = np.asarray(x, float); return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def split(E, appr_mask, sess):
    X = E[appr_mask & (E.sess == sess)]; b, s = X[X.q >= BIG], X[X.q == SMALL]
    dd = pd.concat([b.groupby('date').dir300.mean(), s.groupby('date').dir300.mean()], axis=1, keys=['b', 's']).dropna(); x = dd.b - dd.s
    from scipy.stats import t as tdist
    t = tstat(x); p = float(tdist.cdf(t, len(x) - 1)) if np.isfinite(t) else np.nan
    return dict(n_touch=len(X), share_big=round(float((X.q >= BIG).mean()), 3), share_small=round(float((X.q == SMALL).mean()), 3), n_big=len(b), n_small=len(s),
                big_dir300=round(float(b.dir300.mean()), 2), small_dir300=round(float(s.dir300.mean()), 2), days=len(x), per_day_diff=round(float(x.mean()), 2),
                t=round(float(t), 2), p_one=round(p, 4), days_big_below=int((x < 0).sum()))


def run(user_go):
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('already run: ' + rp)
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    ds = days(); lkf = os.path.join(OUT, 'look.txt')
    # resume under the SAME look if a run stopped before any outcome was computed (12-17: a stale cached 12-16 scan without its .S.npy stopped the book stage)
    lk = int(open(lkf).read()) if os.path.exists(lkf) else log_look(user_go, len(ds)); open(lkf, 'w').write(str(lk)); print('look', lk, len(ds), 'days', flush=True)
    from multiprocessing import Pool
    with Pool(3) as P_:
        for d, msg in P_.imap_unordered(FL.scan_day, [('NQ', x) for x in ds]): print('scan', d, msg, flush=True)
    with Pool(3) as P_:
        for d, msg in P_.imap_unordered(WN.scan_day, [('NQ', x) for x in ds]): print('book', d, msg, flush=True)
    fs = [os.path.join(WN.OUT, 'NQ', f'{d}.parquet') for d in ds if os.path.exists(os.path.join(WN.OUT, 'NQ', f'{d}.parquet'))]
    E = pd.concat([pd.read_parquet(f, columns=['date', 'q', 'appr', 'sess', 'dir300']) for f in fs], ignore_index=True)
    E = E[np.isfinite(E.q) & np.isfinite(E.dir300)]
    res = dict(look=lk, user_go=user_go, days_scanned=len(fs), primary=split(E, E.appr == 1, 'rth'), globex_first=split(E, E.appr == 1, 'globex'),
               rth_repeat=split(E, E.appr >= 2, 'rth'))
    m = res['primary']
    if m['days'] < 20: v = 'TOO FEW'
    elif m['per_day_diff'] < 0 and m['p_one'] <= 0.05 and m['big_dir300'] < m['small_dir300']: v = 'PASS'
    elif m['per_day_diff'] < 0 and m['p_one'] <= 0.10: v = 'LEAN'
    else: v = 'NOT CONFIRMED'
    res['verdict'] = v
    json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str), flush=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['run']: run(a[a.index('--user-go') + 1] if '--user-go' in a else None)
    elif a[:1] == ['count']: print(len(days()), days()[:2], days()[-2:])
    else: sys.exit(__doc__)
