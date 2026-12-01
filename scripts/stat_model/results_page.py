"""Statistical Edge Model results card for the Models tab (phone + app, cv-110): reads the out-of-sample trades and reports written by train.py and
merges ONE key, `statModel`, into public/learning_monitor.json through scripts/lib/monitorFileMerge.mjs (cv-130; the monitor summary re-reads the file
on every request, so no server restart). Weekly points keep the polled summary small.
Lines: model cumulative net R and $ at today's size (1 MNQ, today's ADR and cost), RTH and Globex apart, the same-direction random-time baseline
(the average random trade of the same session, month, side and shape) and the direction placebo (the same trade flipped), all out of sample;
2016-10..2017-12 is training only; DISCOVERY out-of-sample 2017-12-14..2022-12-13; SEEN 2022-12-14..2026-11-30; FORWARD (sealed) after.
B0 (what Sim1 trades) is overlaid over its own window from scratch/onoff_journal/unified_account.json.
Usage: scratch/.venv/bin/python scripts/stat_model/results_page.py [--tag dry_plant] [--publish]"""
import argparse
import json
import os
import subprocess

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
NEXT_STEPS = [   # docs/STAT_MODEL_ENGINE_PREREG_20261130.md section 9 (co-022: every card carries its next-step tree)
    'PASS and 2023-26 confirms: that session goes to the forward shadow (same code live, parity test), judged against B0 on the sealed forward window; no orders without the user\'s go.',
    'PASS but 2023-26 does not confirm: parked; report which years and what changed; next = REALISTIC fills and feature-family ablations under a new prereg.',
    'NOT PASSED: parked per session with its numbers (never retired on one read); next = ES lead-lag tick features, a meta-labelling variant, another event threshold, each a new prereg.',
]


def load_phase(phase, tag):
    name = f'{phase}_{tag}' if tag else phase
    p = os.path.join(SM, f'trades_{name}.parquet')
    rp = os.path.join(SM, f'stat_model_{name}.json') if tag else os.path.join(ROOT, 'reports', f'stat_model_{phase}.json')
    if not os.path.exists(p):
        return None, None
    return pd.read_parquet(p).assign(phase=phase), (json.load(open(rp)) if os.path.exists(rp) else None)


def weekly(T):
    T = T.sort_values('decision_ts')
    wk = T.trade_date.dt.to_period('W-FRI').dt.end_time.dt.strftime('%Y-%m-%d')
    g = pd.DataFrame({'date': wk, 'R': T.R, 'usd': T.usd_today, 'rand': T.R_random, 'plac': T.R_placebo.fillna(0),
                      'rth': np.where(T.session == 'RTH', T.R, 0.0), 'gbx': np.where(T.session == 'GLOBEX', T.R, 0.0)}).groupby('date', sort=True).sum()
    c = g.cumsum()
    return [{'date': d, 'cumR': round(float(r.R), 2), 'cumUsd': round(float(r.usd), 0), 'cumRandom': round(float(r.rand), 2),
             'cumPlacebo': round(float(r.plac), 2), 'cumRth': round(float(r.rth), 2), 'cumGlobex': round(float(r.gbx), 2)} for d, r in c.iterrows()]


def yearly(T):
    out = []
    for y, t in T.groupby(T.trade_date.dt.year):
        out.append({'year': int(y), 'trades': int(len(t)), 'R': round(float(t.R.sum()), 2), 'usd': round(float(t.usd_today.sum()), 0),
                    'R_rth': round(float(t[t.session == 'RTH'].R.sum()), 2), 'R_globex': round(float(t[t.session == 'GLOBEX'].R.sum()), 2),
                    'win_rate': round(float((t.R > 0).mean()), 3), 'phase': t.phase.iloc[0]})
    return out


def b0_curve():
    p = os.path.join(ROOT, 'scratch', 'onoff_journal', 'unified_account.json')
    if not os.path.exists(p):
        return []
    c = json.load(open(p)).get('curve') or []
    return [{'date': r['date'], 'cumUsd': r['unified']} for r in c]


def build(tag):
    parts, reps = [], {}
    for ph in ('discovery', 'seen'):
        T, r = load_phase(ph, tag)
        if T is not None:
            parts.append(T)
            reps[ph] = r
    if not parts:
        return {'state': 'NOT_RUN', 'note': 'train.py has not written out-of-sample trades yet'}
    T = pd.concat(parts, ignore_index=True)
    T['trade_date'] = pd.to_datetime(T.trade_date)
    last = T.trade_date.max()
    recent = T[T.trade_date >= last - pd.Timedelta(days=90)]
    card = {
        'state': 'OK', 'dry': tag or None, 'generatedAt': pd.Timestamp.now(tz='America/New_York').isoformat(timespec='seconds'),
        'prereg': 'docs/STAT_MODEL_ENGINE_PREREG_20261130.md', 'register_row': 226,
        'phases': {'trainOnly': ['2016-10-07', '2017-12-13'], 'discovery': ['2017-12-14', '2022-12-13'], 'seen': ['2022-12-14', '2026-11-30'], 'forwardFrom': '2026-12-01'},
        'adrToday': (reps.get('discovery') or {}).get('adr_today'),
        'tau': (reps.get('discovery') or {}).get('tau_tree'),
        'weekly': weekly(T), 'yearly': yearly(T), 'b0': b0_curve(),
        'totals': {'trades': int(len(T)), 'R': round(float(T.R.sum()), 2), 'usd': round(float(T.usd_today.sum()), 0),
                   'usd_hist': round(float(T.usd_hist.sum()), 0), 'win_rate': round(float((T.R > 0).mean()), 3),
                   'random_R': round(float(T.R_random.sum()), 2), 'placebo_R': round(float(T.R_placebo.fillna(0).sum()), 2)},
        'last90': {'trades': int(len(recent)), 'R': round(float(recent.R.sum()), 2), 'usd': round(float(recent.usd_today.sum()), 0)},
        'gates': {ph: (r or {}).get('gates') for ph, r in reps.items()},
        'summary': {ph: (r or {}).get('summary') for ph, r in reps.items()},
        'pbo': {ph: (r or {}).get('pbo') for ph, r in reps.items()},
        'topFeatures': ((reps.get('discovery') or {}).get('top_features') or [])[:12],
        'lookIds': {ph: (r or {}).get('look_id') for ph, r in reps.items()},
        'next': NEXT_STEPS,
    }
    return card


def publish(card):
    js = os.path.join(SM, 'stat_model_card.json')
    json.dump(card, open(js, 'w'), default=float)
    script = ("import { mergeIntoMonitorFile } from './scripts/lib/monitorFileMerge.mjs'; import fs from 'fs';"
              "const card = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));"
              "await mergeIntoMonitorFile('public/learning_monitor.json', { statModel: card }, 'statmodel'); console.log('merged statModel');")
    r = subprocess.run(['node', '--input-type=module', '-e', script, js], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag')
    ap.add_argument('--publish', action='store_true')
    a = ap.parse_args()
    c = build(a.tag)
    print(json.dumps({k: c.get(k) for k in ('state', 'dry', 'totals', 'last90', 'tau')}, default=float))
    print('weekly points', len(c.get('weekly', [])), 'bytes', len(json.dumps(c, default=float)))
    if a.publish:
        if c.get('dry'):
            raise SystemExit('refusing to publish a DRY (synthetic) card to the live page')
        publish(c)
