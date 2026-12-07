"""POST-LOOK fairness audit of row 368's Q3 (look 1026 already spent; described only, no verdict): did the entries that came later than the first close beyond the
swing between tests 1 and 2 cause the null? Reads the saved scored file; computes no new event."""
import sys, json
import numpy as np, pandas as pd
sys.path.insert(0, '/home/mmoniz/trading-journal/scripts/edge_plan')
import edge_defence as ED
ER, FB = ED.ER, ED.FB
Z, D, R, T = ER._load(); X = pd.read_parquet(ED.OUT + '/tests_readings.parquet'); YB = pd.read_parquet(ED.OUT + '/scored_breaks.parquet'); fr = FB.frames(Z); et = Z.et.to_numpy(); late, gap = [], []
for r in YB.itertuples():
    g = X[(X.trade_date == r.trade_date) & (X.f == r.f) & (X.kind == r.kind)].sort_values('num'); O, H, Lo, C = fr[int(r.f)]; j1, k2, j2 = int(g.iloc[0].ij), int(g.iloc[1].ik), int(g.iloc[1].ij); swing = int(H[j1:k2].max())
    first = next(b for b in range(j2, int(r.ib) + 1) if C[b] > swing); late.append(int(et[int(r.ib)] - et[first])); gap.append((int(O[int(r.ie)]) - swing) / r.adr)
YB['late'], YB['gap'] = late, gap; out = {}
for lab, m in (('on time (the first close beyond the swing)', YB.late == 0), ('late by 1 minute or more', YB.late > 0), ('entry within 0.03 of ADR20 of the swing', YB.gap <= 0.03), ('entry further than 0.03', YB.gap > 0.03),
               ('on time + with the 5-day direction', (YB.late == 0) & (YB.with5 == 1)), ('on time + against it', (YB.late == 0) & (YB.with5 == -1)), ('on time + after a narrow day', (YB.late == 0) & (YB.exp_y == -1)),
               ('on time + after an expansion day', (YB.late == 0) & (YB.exp_y == 1))):
    d = ED._desc(YB[m]); out[lab] = d; print(f"{lab:44s} n {d['n']:5d} ran {100 * d['held']:.1f} failed {100 * d['broke']:.1f} ${d['usd']:+7.2f} (today {d['usd'] * 655.5 / 910.4:+6.1f})")
json.dump(out, open(ED.OUT + '/late_audit.json', 'w'), indent=1)
