"""Replay the LIVE tell detector (scripts/amt_tell_live: bootstrap.build_sessions -> core.stats_of_session / build_ctx / replay,
the production code path; parity-tested against the research on 34 days) over past RTH sessions, for the tell-cue test
(user 2026-11-30: "maybe using the tell as a cue"). OUTCOME-BLIND: only decision fields are kept (signal bar, its end time,
direction, entry, stop, risk, entry bar); exit / points / net fields of the replay are dropped before anything is saved or
printed.
Baseline: each session uses the prior 20 VALIDATED sessions' stats (RTH range, per-hour bar pace), as live.
Validation: a session counts only if its tick RTH volume is within 3 percent of the DB (bootstrap.TOL), as live.
Usage: scratch/.venv/bin/python scripts/depth_held_low/tell_replay.py [--from 2026-05-13] [--to 2026-11-27] [--rule split]
       -> scratch/depth_held_low/tell_fires_{rule}.parquet (+ tell_stats_{rule}.json, the per-session baseline stats)"""
import argparse
import datetime
import json
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'amt_tell_live'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'amt_vbars'))
import bootstrap  # noqa: E402
import core  # noqa: E402
import persist  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'depth_held_low')
KEEP = ('sig', 'ei', 'dir', 'entry', 'stop', 'risk', 'fb')     # decision fields only (no xj / reason / broke / pts / net)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='d0', default='2026-05-13')
    ap.add_argument('--to', dest='d1', default='2026-11-27')
    ap.add_argument('--rule', default='split')
    a = ap.parse_args()
    conn = persist.connect()
    with conn.cursor() as cur:
        cur.execute("SELECT trade_date::text FROM price_bars_contract_calendar WHERE symbol='NQ' AND trade_date BETWEEN %s AND %s "
                    "AND extract(dow FROM trade_date) BETWEEN 1 AND 5 AND bar_count >= 100 ORDER BY trade_date", (a.d0, a.d1))
        dates = [r[0] for r in cur.fetchall()]
    stats_p = os.path.join(OUT, f'tell_stats_{a.rule}.json')
    stats = json.load(open(stats_p)) if os.path.exists(stats_p) else {}
    rows, log = [], []
    for d in dates:
        sess, ok, info = bootstrap.build_sessions(conn, d, [a.rule])
        if sess is None:
            log.append((d, 'no_session', str(info)))
            continue
        ls = sess[a.rule]
        bars = ls.finished_bars()
        prior = [stats[x] for x in sorted(stats) if x < d and stats[x]['validated']][-20:]
        if ok:
            rng, hm = core.stats_of_session(bars, d)
            stats[d] = dict(rng=rng, hm={str(k): v for k, v in hm.items()}, validated=True)
        else:
            stats[d] = dict(rng=None, hm={}, validated=False)
        if len(prior) < 20:
            log.append((d, 'warmup', len(prior)))
            continue
        pst = [(p['rng'], {int(k): v for k, v in p['hm'].items()}) for p in prior]
        ctx = core.build_ctx(bars, d, pst)
        if ctx is None:
            log.append((d, 'no_ctx', ''))
            continue
        books, _ = core.replay(ctx, final=True)
        S = ctx['S']
        for b, trs in books.items():
            for t in trs:
                r = {k: t[k] for k in KEEP}
                r.update(date=d, rule=a.rule, book=b, validated=bool(ok), sig_end_sec=float(S['end'][t['sig']]),
                         entry_start_sec=float(S['start'][t['ei']]))
                rows.append(r)
        log.append((d, 'ok' if ok else 'unvalidated', sum(len(v) for v in books.values())))
    json.dump(stats, open(stats_p, 'w'))
    df = pd.DataFrame(rows)
    p = os.path.join(OUT, f'tell_fires_{a.rule}.parquet')
    df.to_parquet(p, index=False)
    lg = pd.DataFrame(log, columns=['date', 'status', 'info'])
    print(len(dates), 'sessions;', lg.status.value_counts().to_dict())
    if len(df):
        print(len(df), 'tell fires ->', p)
        print(df.groupby('book').agg(n=('sig', 'size'), days=('date', 'nunique'), long_share=('dir', lambda x: float((x == 1).mean()))).round(2).to_string())
        print('V1 fires per month:', df[df.book == 'V1'].date.str[:7].value_counts().sort_index().to_dict())


if __name__ == '__main__':
    main()
