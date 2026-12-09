"""Row 427 addendum: score Neon Medium's 30 blind calls (frozen scoring in docs/LEVEL_ABSORB_500V_PREREG_20261209.md, addendum) and set the rule's
own primary-arm result on the same 30 moments beside them. Descriptive, one EXPLORE look. Usage: level_absorb_neon_score.py <calls.json> <key.json>"""
import json, sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import level_absorb as LA
calls = {c['id']: c for c in json.load(open(sys.argv[1]))}; key = json.load(open(sys.argv[2]))
RND = sys.argv[3] if len(sys.argv) > 3 else 'round1'; ROUND2 = RND in ('round2', 'round3')
LA.log_look('EXPLORE', 0, "Row 427 addendum 3: Neon Medium on 100 blind moments with its brief, studies and statistics, scored on ticks + coin-flip placebo (descriptive)" if RND == 'round3' else "Row 427 addendum 2: Neon Medium applying its own spec to 40 fresh level touches, scored on ticks + coin-flip placebo + the rule's same-day trades (descriptive)" if ROUND2 else
            "Row 427 addendum: Neon Medium's 30 blind calls scored on ticks beside the rule's own trades (descriptive)", '2016-10..2020-12 NQ: 100 pre-filtered level-touch moments (build window)' if RND == 'round3' else '2017-03..2020-12 NQ: 40 level-touch moments (build window)' if ROUND2 else '2017-08..2020-10 NQ: 30 rule signal moments (build window)')
rng = np.random.default_rng(20261209); PLACEBO = []
fomc = pd.read_csv(LA.FOMC_CSV); fomc = dict(zip(fomc.event_date, fomc.release_et))
T = pd.read_parquet('scratch/edge_plan/level_absorb/trades_build.parquet'); T = T[(T.N == 20) & (T.theta == 0.05) & (T.lat == 2.0) & (T.slip == 2) & (~T.qs)]
rows = []
for i, k in sorted(key.items()):
    c = calls[i]; d = k['date']; r = dict(id=i, date=d, rule_side=k['side'], call=c['call'], conf=c['confidence'])
    r['rule_day_net'] = float(T[(T.date == d) & (T.status == 'FILLED')].net.sum()); r['rule_day_n'] = int((T[(T.date == d)].status == 'FILLED').sum())
    m = T[(T.date == d) & (T.bar == k['bar'])]; r['rule_status'] = m.status.iloc[0] if len(m) else 'NOT_IN_ARM'; r['rule_net'] = float(m.net.iloc[0]) if len(m) and m.status.iloc[0] == 'FILLED' else 0.0
    if c['call'] in ('LONG', 'SHORT'):
        side = 1 if c['call'] == 'LONG' else -1; stop, tgt = c['stop'] - k['offset'], c['target'] - k['offset']
        flat = LA.FLAT_EOD
        if d in fomc:
            hh, mm = map(int, fomc[d].split(':')); flat = min(flat, LA.T(hh, mm) - 120)
        tsec, px = LA.load_ticks(d); i0 = int(np.searchsorted(tsec, k['end_sec'] + 2.0, 'left')); p0 = px[i0]
        if side * (p0 - stop) <= 0 or side * (tgt - p0) <= 0:
            r.update(neon_status='MALFORMED', neon_net=0.0)
        else:
            j = int(np.searchsorted(tsec, flat, 'left')); seg = px[i0 + 1:j]; ms, mt = side * (seg - stop) <= 0, side * (seg - tgt) >= 0
            a = int(np.argmax(ms)) if ms.any() else 10 ** 12; b = int(np.argmax(mt)) if mt.any() else 10 ** 12
            ex, why = (seg[a], 'STOP') if a < b else (tgt, 'TARGET') if b < a else (px[j] if j < len(px) else px[-1], 'TIME')
            if ROUND2:   # placebo: same stop / target distances, random side, walked on the same ticks
                ds, dg = abs(p0 - stop), abs(tgt - p0); pl = []
                for sd in (1, -1):
                    st2, tg2 = p0 - sd * ds, p0 + sd * dg; m2, t2 = sd * (seg - st2) <= 0, sd * (seg - tg2) >= 0
                    a2 = int(np.argmax(m2)) if m2.any() else 10 ** 12; b2 = int(np.argmax(t2)) if t2.any() else 10 ** 12
                    e2 = st2 if False else (seg[a2] if a2 < b2 else tg2 if b2 < a2 else (px[j] if j < len(px) else px[-1])); pl.append(sd * (e2 - p0) * LA.PT_USD - 4.0)
                PLACEBO.append(pl)
            r.update(neon_status=why, neon_net=float(side * (ex - p0) * LA.PT_USD - 4.0), neon_risk_pts=float(side * (p0 - stop)), neon_rr=float(side * (tgt - p0) / (side * (p0 - stop))))
    else:
        r.update(neon_status='PASS', neon_net=0.0)
    rows.append(r)
R = pd.DataFrame(rows); out = 'scratch/edge_plan/level_absorb/neon'; R.to_csv(f'{out}/neon_scored{"" if RND == "round1" else "_" + RND}.csv', index=False)
tk = R[R.call != 'PASS']; agree = (tk.call.map({'LONG': 1, 'SHORT': -1}) == tk.rule_side)
print(R[['id', 'date', 'call', 'conf', 'rule_side', 'neon_status', 'neon_net', 'rule_status', 'rule_net']].to_string(index=False))
print(json.dumps(dict(neon_taken=len(tk), neon_total=round(R.neon_net.sum(), 1), neon_per_trade=round(tk.neon_net.mean(), 1) if len(tk) else None, neon_wins=int((tk.neon_net > 0).sum()),
                      side_agree=int(agree.sum()), rule_filled=int((R.rule_status == 'FILLED').sum()), rule_total=round(R.rule_net.sum(), 1),
                      rule_on_neon_taken=round(R.loc[tk.index, 'rule_net'].sum(), 1), rule_on_neon_passed=round(R.loc[R.call == 'PASS', 'rule_net'].sum(), 1),
                      sd_trade=round(tk.neon_net.std(), 1) if len(tk) > 1 else None)))
if ROUND2 and PLACEBO:
    P = np.array(PLACEBO); draws = np.array([P[np.arange(len(P)), rng.integers(0, 2, len(P))].sum() for _ in range(2000)]); nt = R.neon_net.sum()
    print(json.dumps(dict(placebo_mean_total=round(float(draws.mean()), 1), placebo_p05_p95=[round(float(np.percentile(draws, 5)), 1), round(float(np.percentile(draws, 95)), 1)],
                          share_placebo_at_or_above_neon=round(float((draws >= nt).mean()), 3), rule_day_total_on_these_days=round(float(R.rule_day_net.sum()), 1), rule_day_trades=int(R.rule_day_n.sum()))))

