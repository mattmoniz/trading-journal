"""Nightly: activity labels (y60, to60, y15, to15) for every scored event (CUSUM and RANDOM) of COMPLETED sessions after 2026-11-16 that has none yet, by the SAME label code
(scripts/msm/eval_step2.py labels_for -> scripts/msm/labels.py). Appends to scratch/msm/forward/labels_live.parquet. Only sessions whose 16:00 close has passed are labelled.
Usage: scripts/msm/guard.sh 1200 scratch/.venv/bin/python scripts/msm/update_labels.py"""
import os, sys, datetime
from multiprocessing import Pool
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, eval_step2 as E2
ROOT = store.ROOT; OUT = os.path.join(ROOT, 'scratch', 'msm', 'forward', 'labels_live.parquet'); FROM = '2026-11-17'

if __name__ == '__main__':
    tag = os.environ.get('MSM_TAG', '_live')
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', f'events_rth{tag}.parquet'))
    today_et = datetime.datetime.now(store.ET).date().isoformat(); done_through = today_et if datetime.datetime.now(store.ET).hour >= 17 else (datetime.date.fromisoformat(today_et) - datetime.timedelta(days=1)).isoformat()
    ev = ev[(ev.date >= FROM) & (ev.date <= done_through)]
    have = pd.read_parquet(OUT) if os.path.exists(OUT) else pd.DataFrame(columns=['date', 'dec_sec', 'kind'])
    ev = ev.merge(have[['date', 'dec_sec', 'kind']], on=['date', 'dec_sec', 'kind'], how='left', indicator=True); ev = ev[ev._merge == 'left_only'].drop(columns='_merge')
    if not len(ev): print('no new events to label'); sys.exit(0)
    jobs = [(d, list(zip(g.dec_sec, g.kind, g.sigma, g.close))) for d, g in ev.groupby('date')]
    with Pool(2) as pool: lab = pd.DataFrame([x for rows in pool.imap(E2.labels_for, jobs) for x in rows])
    out = pd.concat([have, lab], ignore_index=True) if len(have) else lab
    store.atomic_write(OUT, lambda t: out.to_parquet(t)); print('labelled', len(lab), 'events on', lab.date.nunique(), 'dates; total', len(out))
