#!/usr/bin/env python3
"""Register row 664 scorer (prereg docs/ACD_CANDIDATES_DOWN_WEEK_REPLAY_PREREG_20261217.md, written 14:1x 12-17 BEFORE any event existed).
Reads scratch/edge_plan/acd_candidates_replay/events_explore.json (the outcome-blind replay), walks each event on 1-min NQ bars from price_bars_primary (DB, the same
bars the replay used), and runs the ONE counted test: pooled $ a trade after DOWN weeks minus after UP weeks (row 647's week flag), whole ISO weeks resampled.
Trade: enter at the event entry; bars strictly after the entry bar (fired_at = bar START, entry = its close, so the first bar walked starts at fired_at + 1 min);
stop / target from the event; a bar touching both = stop; a bar that OPENS beyond the stop fills at its open (cv-030); out at the close of the last bar before expiry.
MNQ $2 / point, $2 round trip (hr-005).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/acd_candidates_down_week_score.py run   (log the look FIRST)"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
IN = os.path.join(ROOT, 'scratch', 'edge_plan', 'acd_candidates_replay', 'events_explore.json'); OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'acd_candidates_down_week')
HALF, REPS, END, PT, RT = '2024-04-01', 3000, '2025-05-16', 2.0, 2.0


def db():
    import psycopg2
    env = {}
    for line in open(os.path.join(ROOT, '.env')):
        if '=' in line and not line.strip().startswith('#'): k, v = line.strip().split('=', 1); env[k] = v.strip().strip('"').strip("'")
    return psycopg2.connect(host=env.get('DB_HOST', 'localhost'), port=int(env.get('DB_PORT', 5432)), dbname=env['DB_NAME'], user=env['DB_USER'], password=env['DB_PASSWORD'])


def walk(bars, side, entry, stop, target):
    for o, h, l, c in bars:
        if (side == 1 and o <= stop) or (side == -1 and o >= stop): return (o - entry) * side, 'STOP_GAP'
        hit_s = (l <= stop) if side == 1 else (h >= stop); hit_t = (h >= target) if side == 1 else (l <= target)
        if hit_s: return (stop - entry) * side, 'STOP'
        if hit_t: return (target - entry) * side, 'TARGET'
    return ((bars[-1][3] - entry) * side, 'TIME') if bars else (None, 'NO_BARS')


def trades(E):
    con = db(); cur = con.cursor(); rows = []
    for e in E:
        side = 1 if e['direction'] == 'LONG' else -1; t0 = pd.Timestamp(e['fired_at']) + pd.Timedelta(minutes=1); t1 = pd.Timestamp(e['expires_at'])
        cur.execute("SELECT open::float, high::float, low::float, close::float FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s AND ts < %s ORDER BY ts", (t0.to_pydatetime(), t1.to_pydatetime()))
        pts, how = walk(cur.fetchall(), side, float(e['entry']), float(e['stop']), float(e['target']))
        if pts is None: continue
        rows.append(dict(trade_date=pd.Timestamp(e['trade_date']), setup_type=e['setup_type'], side=side, pts=pts, usd=pts * PT - RT, how=how))
    con.close(); return pd.DataFrame(rows)


def diff(Z): return float(Z[Z.down == 1].usd.mean() - Z[Z.down == 0].usd.mean())


def test(Z, seed=664):
    obs = diff(Z); wk = Z.week.unique(); G = {k: v for k, v in Z.groupby('week')}; rng = np.random.default_rng(seed)
    bs = np.array([diff(pd.concat([G[k] for k in rng.choice(wk, len(wk))])) for _ in range(REPS)]); h = Z.trade_date < pd.Timestamp(HALF)
    return dict(n=int(len(Z)), n_down=int((Z.down == 1).sum()), after_down=float(Z[Z.down == 1].usd.mean()), after_up=float(Z[Z.down == 0].usd.mean()), diff=obs, weeks=int(len(wk)),
                ci90=[float(np.nanquantile(bs, .05)), float(np.nanquantile(bs, .95))], p_pos=float(np.nanmean(bs <= 0)), halves=[diff(Z[h]), diff(Z[~h])])


def run():
    import down_week_one_way_vault as DW
    os.makedirs(OUT, exist_ok=True); E = json.load(open(IN)); E = E['events'] if isinstance(E, dict) else E
    assert all(str(e['trade_date']) <= END for e in E), 'an event past the explore window'
    T = trades(E); D = DW.days('NQ', 'calib'); D['trade_date'] = pd.to_datetime(D.trade_date)
    Z = T.merge(D[['trade_date', 'down', 'week']], on='trade_date', how='inner').dropna(subset=['down'])
    print(f"events {len(E)} -> trades {len(T)} -> with a week label {len(Z)} ({Z.trade_date.min().date()}..{Z.trade_date.max().date()}); exits {Z.how.value_counts().to_dict()}")
    r = test(Z); passed = r['diff'] > 0 and r['p_pos'] <= 0.05 and min(r['halves']) > 0
    print(f"COUNTED after DOWN weeks ${r['after_down']:+.2f} ({r['n_down']}) vs after UP ${r['after_up']:+.2f}; diff ${r['diff']:+.2f} (90% {r['ci90'][0]:+.2f}..{r['ci90'][1]:+.2f}) p {r['p_pos']:.3f}; halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f}; {r['weeks']} weeks -> {'PASS' if passed else 'NOT SHOWN'}")
    Z['fam'] = Z.setup_type.str.replace(r'_(LONG|SHORT)$', '', regex=True); desc = {}
    for f, g in Z.groupby('fam'): desc[f] = dict(n=len(g), down=round(float(g[g.down == 1].usd.mean()), 2), up=round(float(g[g.down == 0].usd.mean()), 2), diff=round(diff(g), 2))
    for (dn, s), g in Z.groupby(['down', 'side']): desc[f"{'down' if dn == 1 else 'up'}_{'long' if s == 1 else 'short'}"] = dict(n=len(g), usd=round(float(g.usd.mean()), 2))
    print('  described', json.dumps(desc))
    json.dump(dict(main=r, desc=desc, passed=bool(passed)), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(dict(passed=bool(passed), diff=r['diff'], p=r['p_pos'])))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: print(__doc__)
