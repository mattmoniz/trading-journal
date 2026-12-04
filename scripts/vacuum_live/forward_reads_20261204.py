"""The two frozen liquidity pull forward reads that came due (user go 2026-12-04 "Do both"). Each is read ONCE, exactly as frozen:
  row 108 (prereg A2 of docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md): taken Globex fires (vacuum_live_events, track GBX, final outcome) from 2026-11-12 20:14 ET,
    labelled at read time IN_ANY_LEVEL = a same-direction ACTIVE / SHADOW cluster-primary GLOBEX_LEVEL or VALUE_FADE row fired outside 09:30-16:00 was open at the
    fire (the research board's own count SQL, scripts/lib/researchBoard.mjs). PASS = IN minus OTHER > 0 with the 90% day-block interval above zero AND IN mean > 0
    -> a candidate Globex gate only (orders need the user's go; the liquidity pull is shadow-only since 11-24).
  row 73 (prereg A26 READ 2 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md): forward taken RTH rows (vacuum_forward_labels.forward) with a final outcome,
    split by etr_daylow. CONFIRM = not-DAYLOW minus DAYLOW <= -5 points with the 90% interval clear of zero; otherwise parked with that stated.
Outcome = net_stop25 (points, the detector's 30-bar exit with the V0 stop 2.5 x EMA10(TR), net of 2 points; the measure A2's history used via sim_vac and A26 names).
Interval = zlookback.boot_diff (day-block, 10,000 draws, seed 20261112), the function the A2 history read used (hr-022). Rows are pinned to fired_at < the read's start.
Stages: count (labels and N only, no outcome) | run (logs one FORWARD look per read first, hr-023).
Usage: ./venv/bin/python3 scripts/vacuum_live/forward_reads_20261204.py count|run"""
import os, sys, json, subprocess, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/fable_review_20261112', 'scripts/amt_tell_live', 'scripts/vacuum_sim', 'scripts/fable_review_20261111'): sys.path.insert(0, os.path.join(ROOT, p))
from zlookback import boot_diff
OUT = os.path.join(ROOT, 'scratch', 'forward_reads_20261204')

Q108 = """SELECT e.id, e.trade_date::text d, e.fired_at::text f, e.direction, EXISTS (SELECT 1 FROM active_setups a WHERE a.bet_class IN ('GLOBEX_LEVEL', 'VALUE_FADE')
  AND a.origin_status IN ('ACTIVE', 'SHADOW') AND a.is_cluster_primary AND a.setup_type !~ '^VACUUM_EXP' AND a.trade_date >= '2026-11-12' AND NOT (a.fired_at::time >= '09:30' AND a.fired_at::time < '16:00')
  AND (CASE WHEN a.setup_type ~ '_SHORT' THEN -1 ELSE 1 END) = e.direction AND a.fired_at < e.fired_at AND (a.resolved_at IS NULL OR a.resolved_at > e.fired_at)) grp{net}
  FROM vacuum_live_events e WHERE e.track = 'GBX' AND e.taken AND e.outcome_at IS NOT NULL AND e.fired_at >= '2026-11-12 20:14:00' AND e.fired_at < %s ORDER BY e.fired_at"""
Q73 = """SELECT e.id, e.trade_date::text d, e.fired_at::text f, e.direction, l.etr_daylow grp{net} FROM vacuum_forward_labels l JOIN vacuum_live_events e ON e.id = l.event_id
  WHERE l.forward AND e.taken AND l.track = 'RTH' AND e.outcome_at IS NOT NULL AND l.etr_daylow IS NOT NULL AND e.fired_at < %s ORDER BY e.fired_at"""
READS = {
    '108': dict(sql=Q108, family='row34_globex_inrow_fresh_20261112', claim='row108_globex_inlevel_forward_read_20261204', target=30,
                prereg='docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md#A2', label='Row 108 forward read (A2): Globex liquidity pull IN_ANY_LEVEL minus OTHER, net_stop25'),
    '73': dict(sql=Q73, family='vacuum_forward_labels_20261112', claim='row73_daylow_forward_read_20261204', target=60,
               prereg='docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A26', label='Row 73 forward read (A26 READ 2): RTH liquidity pull not-DAYLOW minus DAYLOW, net_stop25'),
}


def fetch(cu, row, cut, with_net):
    r = READS[row]; cu.execute(r['sql'].replace('{net}', ', e.net_stop25::float net' if with_net else ''), (cut,))
    cols = [c[0] for c in cu.description]; return pd.DataFrame(cu.fetchall(), columns=cols)


def log_look(row, window, n):
    r = READS[row]
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(family=r['family'], dataWindow=window, kind='FORWARD', tests=1, label=r['label'],
          script='scripts/vacuum_live/forward_reads_20261204.py', prereg=r['prereg'], claimSlug=r['claim'], ref=f'forward_read_row{row}_20261204', notes=dict(n=n)))
          + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0: raise SystemExit('LOOK LOG FAILED: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def stats(A, B):
    """A minus B, net_stop25 points; A, B frames with d (day) and net."""
    m = boot_diff(A.d.values, A.net.values, B.d.values, B.net.values); obs = A.net.mean() - B.net.mean()
    days = sorted(set(A.d) | set(B.d)); mid = days[len(days) // 2]
    half = [float(A[A.d < mid].net.mean() - B[B.d < mid].net.mean()), float(A[A.d >= mid].net.mean() - B[B.d >= mid].net.mean())]
    return dict(diff=float(obs), lo=float(np.percentile(m, 5)), hi=float(np.percentile(m, 95)), mde=float(2.49 * m.std()), halves=half, mid=mid,
                a_mean=float(A.net.mean()), b_mean=float(B.net.mean()), a_n=len(A), b_n=len(B), a_days=A.d.nunique(), b_days=B.d.nunique(),
                a_wo5=float(A[~A.d.isin(A.groupby('d').net.sum().nlargest(5).index)].net.mean()), b_wo5=float(B[~B.d.isin(B.groupby('d').net.sum().nlargest(5).index)].net.mean()))


def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'count'
    import persist
    conn = persist.connect(); cu = conn.cursor()
    cu.execute("SELECT to_char(now() AT TIME ZONE 'America/New_York', 'YYYY-MM-DD HH24:MI:SS')"); cut = cu.fetchone()[0]
    for row in ('108', '73'):
        X = fetch(cu, row, cut, False); g = X.grp.astype(bool)
        print(f'row {row}: {len(X)} rows on {X.d.nunique()} days ({X.d.min()}..{X.d.max()}) | group TRUE {int(g.sum())} | FALSE {int((~g).sum())} | target {READS[row]["target"]} (cut {cut})')
    if st != 'run': return
    os.makedirs(OUT, exist_ok=True); res = {}
    for row in ('108', '73'):
        X0 = fetch(cu, row, cut, False); win = f'FORWARD {X0.f.min()[:16]}..{cut[:16]} ET'
        print(f'row {row}: {log_look(row, win, len(X0))} ({win})')
        X = fetch(cu, row, cut, True); assert len(X) == len(X0) and X.net.notna().all(), 'rows changed or a net is missing'
        X.to_csv(os.path.join(OUT, f'row{row}_rows.csv'), index=False); g = X.grp.astype(bool)
        if row == '108':
            s = stats(X[g], X[~g]); s['pass'] = bool(s['diff'] > 0 and s['lo'] > 0 and s['a_mean'] > 0)
            print(f"ROW 108: IN_ANY_LEVEL {s['a_mean']:+.2f} pts (N {s['a_n']}, {s['a_days']} nights) minus OTHER {s['b_mean']:+.2f} (N {s['b_n']}, {s['b_days']} nights) = {s['diff']:+.2f} "
                  f"[90%: {s['lo']:+.2f}, {s['hi']:+.2f}] | halves (split {s['mid']}) {s['halves'][0]:+.2f} / {s['halves'][1]:+.2f} | without 5 best nights IN {s['a_wo5']:+.2f} OTHER {s['b_wo5']:+.2f} | MDE {s['mde']:.1f} | PASS {s['pass']}")
        else:
            s = stats(X[~g], X[g]); s['pass'] = bool(s['diff'] <= -5 and s['hi'] < 0)
            print(f"ROW 73: not-DAYLOW {s['a_mean']:+.2f} pts (N {s['a_n']}, {s['a_days']} days) minus DAYLOW {s['b_mean']:+.2f} (N {s['b_n']}, {s['b_days']} days) = {s['diff']:+.2f} "
                  f"[90%: {s['lo']:+.2f}, {s['hi']:+.2f}] | halves (split {s['mid']}) {s['halves'][0]:+.2f} / {s['halves'][1]:+.2f} | without 5 best days not-DL {s['a_wo5']:+.2f} DL {s['b_wo5']:+.2f} | MDE {s['mde']:.1f} | CONFIRM {s['pass']}")
        s['window'] = win; res[row] = s
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str); print('saved', os.path.join(OUT, 'result.json'))


if __name__ == '__main__': main()
