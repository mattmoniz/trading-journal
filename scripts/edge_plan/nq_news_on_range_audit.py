"""Independent re-derivation (hr-034, cv-020) of Gemini's 2026-12-15 claim (scratch/antigravity_response.md):
on 08:30 CPI / NFP / PPI days, a report move that broke the overnight range (18:00 -> 08:29) during 08:30-09:29 and is STILL beyond
that edge at the 09:34 close -> go AGAINST it at 09:35, stop 0.25 ADR20, out 10:30; non-gap days only (|09:30 vs prior 16:00| < 2%).
Built from Claude's own helpers (nq_release_acceptance / gold_clock_times), not from Gemini's script. Described only (0 counted tests).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nq_news_on_range_audit.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('scripts/gold_crude', 'scripts/quant', 'scripts/edge_plan'): sys.path.insert(0, os.path.join(ROOT, p))
import gold_clock_times as G  # noqa: E402
import nq_release_acceptance as NA  # noqa: E402
import nq_release_pro_acceptance as PA  # noqa: E402  (calendars, summ)

FAMILY = 'nq_news_on_range_audit_20261215'; SCRIPT = 'scripts/edge_plan/nq_news_on_range_audit.py'
inst, P = NA.inst, (lambda d, t: G.price_at(d, pd.DatetimeIndex([t]))[0])


def trades(d, A, days):
    rows = []; td = d.trade_date
    for day in days:
        if day not in A.index or not np.isfinite(A[day]): continue
        adr = float(A[day]); bars = d.loc[td == day]
        on = bars.loc[bars.index < inst(day, 8, 30)]
        if len(on) < 300: continue
        first_et = on.index[0].tz_convert(NA.ET)
        if not (first_et.date() < day.date() and first_et.hour >= 17): continue   # the session must start the prior evening
        onh, onl = float(on.high.max()), float(on.low.min())
        w = bars.loc[(bars.index >= inst(day, 8, 30)) & (bars.index < inst(day, 9, 30))]
        if len(w) < 50: continue
        ux, dx = float(w.high.max()) - onh, onl - float(w.low.min())
        if ux <= 0 and dx <= 0: continue
        up = ux > 0 and (dx <= 0 or ux >= dx)
        c0935 = P(d, inst(day, 9, 35)); open0930 = P(d, inst(day, 9, 30))
        prev = A.index[A.index < day]
        if len(prev) == 0: continue
        pc = P(d, inst(prev[-1], 16, 0))
        if not all(np.isfinite([c0935, open0930, pc])): continue
        if not ((up and c0935 > onh) or ((not up) and c0935 < onl)): continue
        side = -1 if up else 1; pe = c0935; stop = pe - side * 0.25 * adr
        ww = bars.loc[(bars.index >= inst(day, 9, 35)) & (bars.index < inst(day, 10, 30))]
        hit = (ww.low <= stop) if side > 0 else (ww.high >= stop); px = P(d, inst(day, 10, 30))
        xp = stop if hit.any() else px
        rows.append(dict(day=day, adr=adr, side=side, gap=abs(open0930 - pc) / pc, x1030=side * (xp - pe) / adr, stopped=bool(hit.any())))
    return pd.DataFrame(rows)


def main():
    rel, other, kind, dbok = PA.calendars(); out = {}
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=0, script=SCRIPT, prereg='scratch/antigravity_response.md',
                        claimSlug=FAMILY, ref=f'{FAMILY}_DC', dataWindow='NQ 1-min 2016-10-01..2025-05-16 (nothing after)', label='Audit of Gemini ON-range news reversal (described, re-derivation)'))],
                       cwd=ROOT, capture_output=True, text=True)
    lid = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
    if lid is None: sys.exit('look not logged: ' + r.stdout[-300:] + r.stderr[-300:])
    out['look'] = lid
    for w in ('D', 'C'):
        a, b = pd.Timestamp(NA.WIN[w][0]), pd.Timestamp(NA.WIN[w][1]); d = NA.load(a, b)
        A = G.adr20(d); A = A[(A.index >= a - pd.Timedelta(days=10)) & (A.index <= b)]; wk = [x for x in A.index[A.notna()] if x.dayofweek < 5 and x >= a]
        Tr = trades(d, A, [x for x in wk if x in rel]); Tc = trades(d, A, [x for x in wk if x not in rel and x not in other])
        mid = a + (b - a) / 2; ng = Tr[Tr.gap < 0.02]
        out[w] = dict(nongap=PA.summ(ng, full=True), gap=PA.summ(Tr[Tr.gap >= 0.02]), all_release=PA.summ(Tr),
                      control_nongap=PA.summ(Tc[Tc.gap < 0.02]), stopped=round(float(ng.stopped.mean()), 3) if len(ng) else None,
                      halves=[PA.summ(ng[ng.day <= mid]), PA.summ(ng[ng.day > mid])], by_kind={k: PA.summ(ng[ng.day.map(kind) == k]) for k in ('CPI', 'NFP', 'PPI')})
        print(w, json.dumps(out[w], default=str))
    json.dump(out, open(os.path.join(PA.OUT, 'gemini_on_range_audit.json'), 'w'), indent=1, default=str); print('look', lid)


if __name__ == '__main__':
    main()
