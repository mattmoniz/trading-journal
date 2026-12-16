"""Described (no counted test): the 50K race (63 sessions, combined_book_nb_oob.run_race on row 509's seat book) with the crude API seat (row 542) added, alone and beside the
gold auction seat. Crude x by row 542's own functions on 2016-10..2025-05 (years already read), booked on the Wednesday session (the trade's session); gold as look 1455.
Dollars at today's range: x x ADR20_now x $100 x k - $3.00 x k. 'scale' sets the edge to the 2019-25 counted mean (0.054). Run from the repo root."""
import json, subprocess, sys, numpy as np, pandas as pd
sys.path.insert(0, 'scripts/gold_crude'); sys.path.insert(0, 'scripts/edge_plan')
import clock_step as CS, exchange_calendars as xc, crude_api_overnight as API, gold_clock_times as G
import combined_book_nb_oob as CB
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='crude_api_book_addition_20261214', kind='EXPLORE', tests=0, script='scripts/gold_crude/crude_seat_book_addition.py',
                    prereg='docs/CRUDE_API_SIM1_DESIGN_20261214.md', claimSlug='crude_api_book_addition_20261214', ref='crude_api_book_addition_20261214',
                    dataWindow='2016-10..2025-05 CL + GC 1-min bars and row 509 seat book (all already read)', label='Row 542: 50K race with the crude seat added (described)'))], capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-300:]; print('look', json.loads(r.stdout.strip().splitlines()[-1])['id'])
s = pd.read_parquet('scratch/edge_plan/seat_book_today/sessions.parquet').set_index('day')
d = CS.load('CL', '2016-06-01', '2025-05-16'); A = G.adr20(d); T = API.table(d, A, 1, '2016-10-01', '2025-05-16'); cx, _ = API.outcome(T)
cx.index = pd.DatetimeIndex(cx.index) + pd.Timedelta(days=1)          # booked on the Wednesday session
dn = CS.load('CL', '2026-10-01', '2026-12-08'); cadr = float(G.adr20(dn).dropna().iloc[-1])
print('crude trades', len(cx), 'mean x', round(float(cx.mean()), 4), 'adr_now', round(cadr, 2), '| book sessions with a crude trade', int(cx.index.isin(s.index).sum()))
cxs = cx.reindex(s.index)
def crude_usd(k, to=None):
    m = cx.mean(); g = (cxs - m + (to if to is not None else m)) * cadr * 100.0 * k - 3.00 * k
    return g.fillna(0.0).to_numpy()
gd = CS.load('GC', '2016-07-01', '2025-05-16'); GA = CS.adr20(gd)
GT = CS.table(gd, GA, 'Europe/London', 10, 30, '2016-10-01', '2025-05-16', (-5, 0)); gx = -(GT[0] - GT[-5]) / GT.adr
cal = xc.get_calendar('XLON'); gx = gx[gx.index.isin(pd.DatetimeIndex(cal.sessions_in_range(gx.index.min(), gx.index.max())).tz_localize(None))]
gn = CS.load('GC', '2026-10-01', '2026-12-08'); gadr = float(CS.adr20(gn).dropna().iloc[-1]); gxs = gx.reindex(s.index)
def gold_usd(k, scale=1.0): return ((gxs - gx.mean() + gx.mean() * scale) * gadr * 10.0 * k - 5.30 * k).fillna(0.0).to_numpy()
b = (s.nb_usd_drops + s.vcc_usd_drops).to_numpy(); out = {}
def show(lab, y):
    rr = CB.run_race(y); out[lab] = [round(rr[0], 3), round(rr[1], 3)]; print(f'{lab:58s} mean {y.mean():+7.1f} sd {y.std():6.0f} race pass/fail {rr[0]:.1%}/{rr[1]:.1%}')
show('trend + close rule (base)', b)
for k in (1, 2, 3, 5):
    show(f'base + {k} MCL crude (long-run 2016-25 edge)', b + crude_usd(k)); show(f'base + {k} MCL crude (2019-25 edge 0.054)', b + crude_usd(k, 0.054))
for gk, gs in ((1, 1.0), (3, 2.6)):
    for k in (1, 3):
        show(f'base + {gk} MGC gold ({"held-back" if gs > 1 else "long-run"}) + {k} MCL crude (0.054)', b + gold_usd(gk, gs) + crude_usd(k, 0.054))
    show(f'base + {gk} MGC gold ({"held-back" if gs > 1 else "long-run"}), no crude', b + gold_usd(gk, gs))
show('crude alone, 3 MCL (0.054)', crude_usd(3, 0.054))
print('corr crude vs base', round(float(np.corrcoef(crude_usd(1)[cxs.notna().to_numpy()], b[cxs.notna().to_numpy()])[0, 1]), 3))
json.dump(out, open('scratch/gold_crude/crude_api_book_addition.json', 'w'), indent=1)
