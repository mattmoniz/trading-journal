"""Nightly: advance the Head 1 learning policy through the last completed session and write TOMORROW's live state per population (the sidecar loads it; nothing live reads models any other way).
Output scratch/msm/policy/live_state_<POP>.json {next_date, cutoff, drift, c_d, model_file, model_sha256, computed_at} and the cached models in scratch/msm/policy/models/.
Usage: scripts/msm/guard.sh 1200 scratch/.venv/bin/python scripts/msm/policy_state.py --to YYYY-MM-DD"""
import os, sys, json, pickle, hashlib, argparse, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import learning_policy as LP, store
OUT = LP.OUT


def next_session(d):
    """The next NYSE trading session after d (holidays skipped; Hydrogen nightly review)."""
    return next(x for x in store.trading_days(d, (datetime.date.fromisoformat(d) + datetime.timedelta(days=14)).isoformat()) if x > d)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--to', required=True); A = ap.parse_args(); tag = os.environ.get('MSM_TAG', '_live')
    nxt = next_session(A.to); os.makedirs(OUT, exist_ok=True)
    for pop in ('CUSUM', 'RANDOM'):
        rows = LP.load_rows(tag=tag, to=A.to, kind=pop); P = LP.Policy(rows, cache_dir=os.path.join(OUT, 'models'), tag=pop + '_')
        recent_from = sorted(rows.date.unique())[-60] if rows.date.nunique() >= 60 else A.to
        live = P.walk(recent_from, A.to, extra=(nxt,)); st = live[live.date == nxt].iloc[0]      # recorded from 60 sessions back so recent_drift_refits is meaningful (Hydrogen)
        mf = os.path.join(OUT, 'models', f'{pop}_{st.cutoff}.pkl'); P.model(st.cutoff)
        state = dict(population=pop, next_date=nxt, cutoff=st.cutoff, drift=bool(st.drift), c_d=float(st.c_d), model_file=mf, model_sha256=hashlib.sha256(open(mf, 'rb').read()).hexdigest(),
                     last_completed_session=A.to,
                     touch_heads=(dict(to60=dict(model_file=os.path.join(LP.ROOT, 'scratch', 'msm', 'forward', 'models', 'CUSUM_to60_cand.pkl'), recalibration=dict(a=0.1766, b=0.8133)),
                                       to15=dict(model_file=os.path.join(LP.ROOT, 'scratch', 'msm', 'forward', 'models', 'CUSUM_to15_cand.pkl'), recalibration=None))
                                  if pop == 'CUSUM' else None),     # policy v1.1 item 5: frozen DEPLOY touch heads (CUSUM population only; none exist for RANDOM yet)
                     recent_drift_refits=live[live.drift].date.tolist(), computed_at=datetime.datetime.now().isoformat(timespec='seconds'))
        store.atomic_write(os.path.join(OUT, f'live_state_{pop}.json'), lambda t: json.dump(state, open(t, 'w'), indent=1)); print(pop, {k: v for k, v in state.items() if k != 'model_sha256'})
