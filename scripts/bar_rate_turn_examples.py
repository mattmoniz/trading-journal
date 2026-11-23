"""Lists of dated RTH bursts (<=15 s, 3 in a row) where the TURN worked / failed, plus a full CSV. Post hoc, descriptive. Usage: python3 scripts/bar_rate_turn_examples.py"""
import os, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
e = pd.read_csv(os.path.join(ROOT, 'scratch', 'bar_rate_turn', 'abs_events.csv'))
x = e[(e.kind == 'RTH') & (e.type == 'EV') & (e['T'] == 15) & (e.k == 3)].copy()
s = (18 * 3600 + x.en) % 86400; x['time_ET'] = [f'{int(v // 3600):02d}:{int(v % 3600 // 60):02d}:{int(v % 60):02d}' for v in s]
x['burst'] = x.b.map({1: 'UP', -1: 'DOWN'}); x['result'] = 'unresolved'; x.loc[x.turnSecs.notna(), 'result'] = 'TURN WORKED'; x.loc[x.R_cont >= 1, 'result'] = 'TURN FAILED'
x['mins_to_turn'] = (x.turnSecs / 60).round(1)
out = x[['date', 'time_ET', 'burst', 'e', 'A', 'result', 'mins_to_turn', 'pnl1_turn']].rename(columns={'e': 'entry_price', 'A': 'stop_pts', 'pnl1_turn': 'turn_dollars'})
out.to_csv(os.path.join(ROOT, 'scratch', 'bar_rate_turn', 'burst_examples_rth_15s_k3.csv'), index=False)
for r in ('TURN WORKED', 'TURN FAILED'):
    p = out[out.result == r].groupby('date').sample(1, random_state=11).sample(10, random_state=11).sort_values('date')
    print(f'--- {r} (10 random, one per date) ---')
    for _, q in p.iterrows(): print(f"{q.date} {q.time_ET} ET  {q.burst:4s} entry {q.entry_price:.2f} stop {q.stop_pts:.1f} pts" + (f"  turned after {q.mins_to_turn} min" if r == 'TURN WORKED' else '') + f"  turn ${q.turn_dollars:+.0f}")
print(out.result.value_counts().to_dict())
