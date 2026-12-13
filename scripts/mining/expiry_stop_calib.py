# Look 1361 (2026-12-13 12:52) logged this run; re-running prints the same table and logs a new look only with --log-look.
# Descriptive, already-read 2016-01..2025-05-16 only: adverse excursion of the CONFIRMED entries (row 485 K1A / K1B rules, the real legs_for), for the Sim1 stop.
import os, sys, json, subprocess
import numpy as np, pandas as pd
REPO = '/home/mmoniz/trading-journal'
sys.path[:0] = [os.path.join(REPO, 'scripts', 'statbook'), os.path.join(REPO, 'scripts', 'mining')]
import days as DY, calendar_vault as CV, expiry_week_forward as X
lk = dict(family=CV.FAMILY, dataWindow='2016-01-01..2025-05-16 NQ+ES RTH minutes (explore, already read; vault NOT read)', kind='EXPLORE', tests=0,
          script='scripts/mining/expiry_stop_calib.py', prereg=X.PREREG, claimSlug='expiry_trades_sim1_stops_20261213',
          label="Sim1 stop sizing for the confirmed expiry trades (user: 'whatever stop works for you'): adverse excursion of K1A / K1B winners and losers")
if '--log-look' in sys.argv:
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True); assert r.returncode == 0, r.stderr
    print('look', json.loads(r.stdout.strip().splitlines()[-1])['id'])
for root in ('NQ', 'ES'):
    D = DY.load(root); s = D.s.reset_index(drop=True); d = pd.DatetimeIndex(s.trade_date)
    keep = np.flatnonzero((d >= '2016-01-01') & (d <= '2025-05-16'))
    for arm, side, exit_i in (('K1A', 1, 119), ('K1B', -1, 389)):
        mae, net = [], []
        for k in keep:
            x = d[k]; fri = X.expiry_friday_of(x)
            if fri is None or (arm == 'K1A' and x.dayofweek > 3) or (arm == 'K1B' and x.dayofweek != 4): continue
            legs = X.legs_for(arm, float(s.o[k]), D.C[k])
            if not legs: continue
            _, en, ex = legs[0]; a = float(s.adr20[k])
            path_h, path_l = D.H[k][30:exit_i + 1], D.L[k][30:exit_i + 1]     # bars AFTER the 09:59 entry bar, through the exit bar
            adverse = (en - path_l.min()) if side > 0 else (path_h.max() - en)
            mae.append(adverse / a); net.append(side * (ex - en) / a - CV.COST_ADR[root])
        mae, net = np.array(mae), np.array(net); w = net > 0
        q = lambda v, p: float(np.percentile(v, p))
        print(f"{root} {arm}: n {len(net)} winners {w.sum()} | winners' adverse: p50 {q(mae[w],50):.3f} p75 {q(mae[w],75):.3f} p80 {q(mae[w],80):.3f} p90 {q(mae[w],90):.3f} ADR20"
              f" | losers' adverse p50 {q(mae[~w],50):.3f} p90 {q(mae[~w],90):.3f} | all p95 {q(mae,95):.3f}"
              f" | stop 0.20: winners hit {np.mean(mae[w] >= 0.20):.0%}, all hit {np.mean(mae >= 0.20):.0%}; stop 0.25: winners {np.mean(mae[w] >= 0.25):.0%}, all {np.mean(mae >= 0.25):.0%};"
              f" stop 0.35: winners {np.mean(mae[w] >= 0.35):.0%}, all {np.mean(mae >= 0.35):.0%}")

# Part 2 (look 1362, 2026-12-13): does the stop cost or help the average trade? Same trades, net of cost, stop filled at the stop price
# (inside continuous RTH minutes a bar cannot open beyond a stop the previous bar's low did not reach, so cv-030's open fill does not arise).
print('\nnet ADR20 a trade by stop (mean / median / worst / share stopped):')
for root in ('NQ', 'ES'):
    D = DY.load(root); s = D.s.reset_index(drop=True); d = pd.DatetimeIndex(s.trade_date)
    keep = np.flatnonzero((d >= '2016-01-01') & (d <= '2025-05-16'))
    for arm, side, exit_i in (('K1A', 1, 119), ('K1B', -1, 389)):
        rows = []
        for k in keep:
            x = d[k]; fri = X.expiry_friday_of(x)
            if fri is None or (arm == 'K1A' and x.dayofweek > 3) or (arm == 'K1B' and x.dayofweek != 4): continue
            legs = X.legs_for(arm, float(s.o[k]), D.C[k])
            if not legs: continue
            _, en, ex = legs[0]; rows.append((en, ex, float(s.adr20[k]), D.H[k][30:exit_i + 1], D.L[k][30:exit_i + 1]))
        out = []
        for st in (None, 0.20, 0.25, 0.35, 0.50):
            net, hit = [], 0
            for en, ex, a, h, l in rows:
                px = ex
                if st is not None:
                    sp = en - side * st * a
                    first = np.flatnonzero(l <= sp) if side > 0 else np.flatnonzero(h >= sp)
                    if len(first): px = sp; hit += 1
                net.append(side * (px - en) / a - CV.COST_ADR[root])
            net = np.array(net)
            out.append(f"{'none' if st is None else st}: {net.mean():+.3f} / {np.median(net):+.3f} / {net.min():+.3f} / {hit / len(rows):.0%}")
        print(f"{root} {arm} n {len(rows)} | " + ' | '.join(out))

# Part 3 (look 1365, 2026-12-13 13:15): the user 'i need them to pass prop eval, some of these stops are big'. The prop mirror caps a stop at $200:
# at the 12-14 ADR20 that is 100 NQ pts = 0.112 ADR20 (1 MNQ) and 40 ES pts = 0.250 ADR20 (1 MES). Same trades, same fill rule, smaller stops.
if '--prop' in sys.argv:
    adr_now = {r: json.load(open(os.path.join(REPO, 'scratch', 'calendar_vault', 'forward', 'adr20_next.json')))['markets'][r]['adr20'] for r in ('NQ', 'ES')}
    usd = {'NQ': 2.0, 'ES': 5.0}
    print('\nprop check: net ADR20 a trade (mean / median / share stopped / $ a trade at today\'s ADR20, 1 micro)')
    for root in ('NQ', 'ES'):
        cap = 200.0 / usd[root] / adr_now[root]
        D = DY.load(root); s = D.s.reset_index(drop=True); d = pd.DatetimeIndex(s.trade_date)
        keep = np.flatnonzero((d >= '2016-01-01') & (d <= '2025-05-16'))
        for arm, side, exit_i in (('K1A', 1, 119), ('K1B', -1, 389)):
            rows = []
            for k in keep:
                x = d[k]; fri = X.expiry_friday_of(x)
                if fri is None or (arm == 'K1A' and x.dayofweek > 3) or (arm == 'K1B' and x.dayofweek != 4): continue
                legs = X.legs_for(arm, float(s.o[k]), D.C[k])
                if not legs: continue
                _, en, ex = legs[0]; rows.append((en, ex, float(s.adr20[k]), D.H[k][30:exit_i + 1], D.L[k][30:exit_i + 1]))
            out = []
            for st in (None, 0.08, 0.10, round(cap, 3), 0.15, 0.25):
                net, hit = [], 0
                for en, ex, a, h, l in rows:
                    px = ex
                    if st is not None:
                        sp = en - side * st * a
                        if (np.flatnonzero(l <= sp) if side > 0 else np.flatnonzero(h >= sp)).size: px = sp; hit += 1
                    net.append(side * (px - en) / a - CV.COST_ADR[root])
                net = np.array(net)
                lab = 'none' if st is None else (f'{st}($200)' if st == round(cap, 3) else str(st))
                out.append(f"{lab}: {net.mean():+.3f} / {np.median(net):+.3f} / {hit / len(rows):.0%} / ${net.mean() * adr_now[root] * usd[root]:+.0f}")
            print(f"{root} {arm} n {len(rows)} (today's $200 = {cap:.3f} ADR20) | " + ' | '.join(out))
