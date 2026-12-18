"""Row 625 (docs/ES_WALL250_FORWARD_PREREG_20261216.md): FORWARD watch, no orders. ES brightest wall on the 250V volume clock (A15), cash hours, approach 2-4, bow-away entry.
Nightly `count` builds each complete ES depth day from 2026-12-17 (flash_lines scan -> A12 brackets -> A15 rank) into one stored table and prints COUNTS ONLY.
`judge` runs once at 200 trades (or 2027-06-30 with >= 100): logs the look, prints the frozen verdict, refuses a second run.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/es_wall250_forward.py count | judge"""
import glob
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'quant'))
import wall_age_map as M  # noqa: E402
import flash_lines as FL  # noqa: E402
import flash_lines_brackets as FB  # noqa: E402
import flash_walls_vol as FV  # noqa: E402

ROOT = 'ES'; FIRST = '2026-12-17'; JUDGE_N = 200; DEADLINE = '2027-06-30'; MIN_AT_DEADLINE = 100
OUTF = os.path.join(FL.OUT, 'forward'); TABLE = os.path.join(OUTF, 'ES_wall250_forward.parquet'); DONE = os.path.join(OUTF, 'ES_wall250_days.json')
JUDGED = os.path.join(OUTF, 'ES_wall250_judge.json')


def _today():
    return pd.Timestamp.now(tz='America/New_York').strftime('%Y-%m-%d')


def _days():
    """Complete ES depth days from FIRST (date < today ET)."""
    ds = {os.path.basename(f).split('.')[-2] for f in glob.glob(os.path.join(FL.DEPTH_DIR, 'ES*.depth'))}
    return sorted(d for d in ds if FIRST <= d < _today())


def build():
    done = json.load(open(DONE)) if os.path.exists(DONE) else {}
    todo = [d for d in _days() if d not in done]
    if not todo: return done
    b = FB.forecast_bars(ROOT); P = FL.PAR[ROOT]; rows = []
    for d in todo:
        _, msg = FL.scan_day((ROOT, d))
        if msg == 'missing/small': done[d] = 'missing/small'; continue
        E = FB.brackets_day(pd.read_parquet(os.path.join(FL.OUT, ROOT, f'{d}.parquet')), np.load(os.path.join(FL.OUT, ROOT, f'{d}.S.npy')), b)
        if E.empty or not FV.scid_for(ROOT, d): done[d] = 'no entries' if E.empty else 'no scid'; continue
        F, cv, s_lo = FV.day_tables(ROOT, d)
        rr = [FV.bright_at(F, cv, s_lo, int(s), int(p), FV.VWIN[ROOT]) for s, p in zip(E.sec.values, E.p.values)]
        E = E.assign(vrank=[r[0] for r in rr], vx=[r[1] for r in rr])
        for k in ('fs', 'fst', 'fr'): E['usd_' + k] = E[k] * P['usd'] - P['cost']
        E['wall'] = (E.vrank == 1) & (E.vx >= FV.XMED); E['bg'] = E.standout < 1.0
        E['sel'] = E.wall & (E.sess == 'rth') & E.appr.between(2, 4); E['ctl'] = E.bg & (E.sess == 'rth') & E.appr.between(2, 4)
        E = E[E.sel | E.ctl]; rows.append(E); done[d] = 'ok'
    if rows:
        os.makedirs(OUTF, exist_ok=True); new = pd.concat(rows, ignore_index=True)
        old = pd.read_parquet(TABLE) if os.path.exists(TABLE) else None
        (new if old is None else pd.concat([old[~old.date.isin(new.date.unique())], new], ignore_index=True)).to_parquet(TABLE)
    os.makedirs(OUTF, exist_ok=True); json.dump(done, open(DONE, 'w'), indent=0)
    return done


def count():
    done = build(); T = pd.read_parquet(TABLE, columns=['date', 'sel', 'ctl']) if os.path.exists(TABLE) else pd.DataFrame({'date': [], 'sel': pd.Series([], dtype=bool), 'ctl': pd.Series([], dtype=bool)})
    n = int(T.sel.sum()); print(f'row 625 ES wall250 forward: days built {sum(v == "ok" for v in done.values())} (skipped {sum(v != "ok" for v in done.values())}), '
                                 f'wall trades {n} on {T[T.sel].date.nunique()} days, ordinary {int(T.ctl.sum())}; judge at {JUDGE_N} (or {DEADLINE} with >= {MIN_AT_DEADLINE}). Counts only.')


def judge():
    assert not os.path.exists(JUDGED), 'refused: already judged'
    build(); T = pd.read_parquet(TABLE); W, B = T[T.sel], T[T.ctl]; n = len(W)
    assert n >= JUDGE_N or (_today() >= DEADLINE and n >= MIN_AT_DEADLINE), f'refused: {n} trades < {JUDGE_N} (or deadline {DEADLINE} with >= {MIN_AT_DEADLINE})'
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='es_wall250_forward_20261216', dataWindow=f'ES depth {FIRST}..', kind='EXPLORE', tests=1,
                        script='scripts/tape_state/es_wall250_forward.py', prereg='docs/ES_WALL250_FORWARD_PREREG_20261216.md', claimSlug='es_wall250_forward_20261216',
                        label='Row 625 forward judge: ES WALL250 rank 1 >= 20x, rth, approach 2-4, bow-away, F-scalp $/MES vs ordinary prices'))], cwd=M.ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    from validate import block_ci
    dm = W.groupby('date').usd_fs.mean().dropna(); ci = block_ci(dm.values)
    j = pd.concat([dm, B.groupby('date').usd_fs.mean()], axis=1, keys=['w', 'b']).dropna(); ex = float((j.w - j.b).mean())
    m = float(W.usd_fs.mean())
    v = 'PASS' if m > 0 and ci[0] > 0 and ex > 0 else 'LEAN' if m > 0 and ex > 0 else 'NOT CONFIRMED'
    res = dict(look=look, n=n, days=int(W.date.nunique()), usd_fs=round(m, 2), ci90_daymeans=[round(c, 2) for c in ci], excess_vs_ordinary=round(ex, 2), days_ahead=int((j.w > j.b).sum()),
               days_both=len(j), usd_fr=round(float(W.usd_fr.mean()), 2), dir300=round(float(W.e_dir300.mean()), 3), usd_scalp=round(float(W.usd_scalp.mean()), 2),
               ordinary_usd_fs=round(float(B.usd_fs.mean()), 2), verdict=v)
    json.dump(res, open(JUDGED, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    a = sys.argv[1:] or ['']
    if a[0] == 'count': count()
    elif a[0] == 'judge': judge()
    else: print(__doc__)
