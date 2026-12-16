"""Row 70 single read (prereg amendment A17 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md), user go 2026-12-15 21:2x ET "Read the pull".
POPULATION (frozen in A17 and the board counter scripts/lib/vacuumLiveSummary.mjs structureSummary): vacuum_live_events, track RTH, taken, otf_class WITH, sh_at NOT NULL
(a final structure-hold outcome; only LIVE rows after the 2026-11-12 03:00 restart have one). The FIRST 60 such rows by fired_at, id (the read is due at 60).
TEST (1 counted): mean of (sh_net minus net_stop25), paired on the same rows, points net of 2 pt cost on both sides, day-block bootstrap (zlookback.boot_diff with the same
day vector on both arms = the paired mean, 10,000 draws, seed 20261112), one-sided > 0. CONFIRM = 5th pct > 0; FAIL = 95th pct < 0; else CONTINUE (one more read at 120).
DESCRIBED ONLY (A17 + row 70): the same difference for AGAINST and NONE, COUNTER vs WITH side class, win share, worst trade, largest single-day share,
and first-in-run vs later fires (row 68: first RTH fire of a same-direction run in the session, any fire of the day counted toward runs, taken or not).
Stages: count (N only, no outcome) | run (logs one FORWARD look first, hr-023).
Usage: scratch/.venv/bin/python -I -W ignore scripts/vacuum_live/structure_hold_read_20261215.py count|run"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/fable_review_20261112', 'scripts/amt_tell_live', 'scripts/vacuum_sim', 'scripts/fable_review_20261111'): sys.path.insert(0, os.path.join(ROOT, p))
from zlookback import boot_diff
OUT = os.path.join(ROOT, 'scratch', 'structure_hold_read_20261215'); N_READ = 60
CLAIM = 'row70_structure_hold_forward_read_20261215'

Q = """SELECT id, trade_date::text d, fired_at::text f, direction, otf_class, COALESCE(side_class, '-') side_class{net}
  FROM vacuum_live_events WHERE track = 'RTH' AND taken AND sh_at IS NOT NULL AND net_stop25 IS NOT NULL AND otf_class IS NOT NULL AND fired_at < %s ORDER BY fired_at, id"""
QALL = "SELECT id, trade_date::text d, fired_at::text f, direction FROM vacuum_live_events WHERE track = 'RTH' AND trade_date >= '2026-11-12' AND fired_at < %s ORDER BY fired_at, id"


def fetch(cu, cut, with_net):
    cu.execute(Q.replace('{net}', ', sh_net::float sh, net_stop25::float live' if with_net else ''), (cut,))
    return pd.DataFrame(cu.fetchall(), columns=[c[0] for c in cu.description])


def log_look(window, n):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(family='fable_vacuum_structure_log_20261111', dataWindow=window, kind='FORWARD', tests=1,
          label='Row 70 forward read (A17): RTH liquidity pull, one-time-framing WITH, hang-on (structure hold) minus live 30-bar exit, paired',
          script='scripts/vacuum_live/structure_hold_read_20261215.py', prereg='docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A17', claimSlug=CLAIM, ref='forward_read_row70_20261215', notes=dict(n=n)))
          + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0: raise SystemExit('LOOK LOG FAILED: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def paired(X):
    d = X.d.values; m = boot_diff(d, X.sh.values, d, X.live.values); dif = (X.sh - X.live)
    days = sorted(X.d.unique()); mid = days[len(days) // 2]; tot = X.groupby('d').apply(lambda g: (g.sh - g.live).sum())
    return dict(n=len(X), days=X.d.nunique(), sh=float(X.sh.mean()), live=float(X.live.mean()), diff=float(dif.mean()), lo=float(np.percentile(m, 5)), hi=float(np.percentile(m, 95)),
                p1=float((m <= 0).mean()), mde=float(2.49 * m.std()), halves=[float(dif[X.d < mid].mean()), float(dif[X.d >= mid].mean())], mid=mid,
                sh_win=float((X.sh > 0).mean()), live_win=float((X.live > 0).mean()), diff_win=float((dif > 0).mean()), worst_sh=float(X.sh.min()), worst_live=float(X.live.min()),
                best_day_share=float(tot.max() / tot[tot > 0].sum()) if (tot > 0).any() else None, wo5=float(dif[~X.d.isin(tot.nlargest(5).index)].mean()))


def line(tag, s):
    return (f"{tag}: N {s['n']} on {s['days']} days | hang-on {s['sh']:+.2f} pts vs live 30-bar {s['live']:+.2f} | difference {s['diff']:+.2f} [90% day-block {s['lo']:+.2f}, {s['hi']:+.2f}], "
            f"one-sided p {s['p1']:.3f}, MDE {s['mde']:.1f} | halves (split {s['mid']}) {s['halves'][0]:+.2f} / {s['halves'][1]:+.2f} | without 5 best days {s['wo5']:+.2f} | "
            f"winners hang-on {s['sh_win']:.0%} live {s['live_win']:.0%}, hang-on better on {s['diff_win']:.0%} | worst hang-on {s['worst_sh']:+.1f} live {s['worst_live']:+.1f} | best day share {s['best_day_share']}")


def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'count'
    import persist
    conn = persist.connect(); cu = conn.cursor()
    cu.execute("SELECT to_char(now() AT TIME ZONE 'America/New_York', 'YYYY-MM-DD HH24:MI:SS')"); cut = cu.fetchone()[0]
    A0 = fetch(cu, cut, False); W0 = A0[A0.otf_class == 'WITH'].head(N_READ)
    print(f"all taken RTH rows with an outcome: {len(A0)} ({A0.otf_class.value_counts().to_dict()}) | WITH read rows {len(W0)} on {W0.d.nunique()} days {W0.f.min()}..{W0.f.max()} (cut {cut})")
    if st != 'run': return
    assert len(W0) == N_READ, 'not 60 rows'
    os.makedirs(OUT, exist_ok=True); last = W0.f.max()
    print(log_look(f'FORWARD {W0.f.min()[:16]}..{last[:16]} ET', len(W0)))
    A = fetch(cu, cut, True); assert A.sh.notna().all() and A.live.notna().all()
    W = A[A.otf_class == 'WITH'].head(N_READ); assert list(W.id) == list(W0.id)
    s = paired(W); s['verdict'] = 'CONFIRM' if s['lo'] > 0 else ('FAIL' if s['hi'] < 0 else 'CONTINUE')
    print('COUNTED ' + line('WITH (first 60)', s) + f" | VERDICT {s['verdict']}")
    # described only, uncounted: same window (rows fired up to the 60th WITH row)
    A = A[A.f <= last]; res = dict(counted=s, described={})
    for cls in ('AGAINST', 'NONE'):
        X = A[A.otf_class == cls]
        if len(X) >= 5: res['described'][cls] = paired(X); print('described ' + line(cls, res['described'][cls]))
    for sc in ('WITH', 'COUNTER', 'MIDDLE', 'PRE_IB'):
        X = W[W.side_class == sc]
        if len(X) >= 5: res['described']['side_' + sc] = paired(X); print('described ' + line('WITH rows, side class ' + sc, res['described']['side_' + sc]))
    cu.execute(QALL, (cut,)); F = pd.DataFrame(cu.fetchall(), columns=['id', 'd', 'f', 'direction'])
    F['first'] = F.groupby('d').direction.transform(lambda s: s.ne(s.shift()))
    W = W.merge(F[['id', 'first']], on='id', how='left')
    for tag, X in (('first-in-run', W[W['first'] == True]), ('later in run', W[W['first'] == False])):
        if len(X) >= 5: res['described'][tag] = paired(X); print('described ' + line('WITH rows, ' + tag, res['described'][tag]))
    W.to_csv(os.path.join(OUT, 'row70_rows.csv'), index=False)
    json.dump(res, open(os.path.join(OUT, 'row70_result.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
