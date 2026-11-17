"""Head 1 LIVE SIDECAR (log-only; never places, changes or reads orders). docs/MSM_HEAD1_FORWARD_PREREG_20261117.md section R2, learning policy docs/MSM_HEAD1_LEARNING_POLICY_V1_20261117.md.
At every RTH decision minute t (09:35-15:00 ET) it reads today's live ticks from Sierra's .scid files with the tick store's own reader (tick_store.read_day), computes the inputs with
scripts/msm/live.py (the batch functions themselves; golden replay parity exact), and logs: the live-policy forecast (RANDOM population; CUSUM population when a CUSUM event fires at t),
the frozen DEPLOY forecast at CUSUM events (for the R2 read and parity), the touch probabilities (to60 recalibrated, to15), latency and input digests.
Output: scratch/msm/live/<date>.jsonl (one line per minute, appended atomically line by line). Stop: Ctrl-C / kill; it also stops after 15:00 ET.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python scripts/msm/sidecar.py [--once HH:MM]"""
import os, sys, json, time, pickle, hashlib, argparse, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..'))
import store, live as L
import tick_store as TS
ROOT = store.ROOT; OUTD = os.path.join(ROOT, 'scratch', 'msm', 'live'); POLICY = os.path.join(ROOT, 'scratch', 'msm', 'policy')
DTC = '/mnt/c/SierraChart-DTC/Data'; A0, A1 = 56100, 75600


def front_contracts(d):
    """Today's NQ / ES front contracts from the DATABASE's own live bars (same rule as the nightly job)."""
    sys.path.insert(0, os.path.join(ROOT, 'scripts')); from ml_meta_labeling.db import get_connection
    c = get_connection(); cur = c.cursor(); out = {}
    cur.execute("SELECT contract FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s::date - interval '1 day' AND ts < %s::date + interval '1 day' GROUP BY 1 ORDER BY count(*) DESC LIMIT 1", (d, d)); r = cur.fetchone(); out['NQ'] = r[0] if r else None
    cur.execute("SELECT contract FROM price_bars_es WHERE ts >= %s::date - interval '1 day' AND ts < %s::date + interval '1 day' GROUP BY 1 ORDER BY sum(volume) DESC LIMIT 1", (d, d)); r = cur.fetchone(); out['ES'] = r[0] if r else None
    c.close(); return out


def scid_path(contract):
    """Both namings exist: the DTC install uses a 2-digit year (NQZ26.scid), the older install a 1-digit year (NQZ6.CME.scid); the DB may give either (NQZ26 / ESZ6)."""
    root, mon, yr = contract[:2], contract[2], contract[3:]
    y1, y2 = yr[-1], (yr if len(yr) == 2 else '2' + yr)
    for p in (f'{DTC}/{root}{mon}{y2}.scid', f'{DTC}/{root}{mon}{y1}.CME.scid', f'/mnt/c/SierraChart/Data/{root}{mon}{y1}.CME.scid', f'/mnt/c/SierraChart/Data/{root}{mon}{y2}.scid'):
        if os.path.exists(p): return p
    return None


def live_session(d, contract):
    """The session of trade date d (previous 18:00 to now) read from the live .scid with the tick store's reader, shaped like store.load_session."""
    p = scid_path(contract)
    if p is None: return None
    prev = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat(); parts = []
    for day in (prev, d):
        ts, px, sz, sd, ns, meta = TS.read_day(p, datetime.date.fromisoformat(day))
        parts.append(pd.DataFrame({'ts_us': np.frombuffer(ts, dtype=np.int64), 'price': np.frombuffer(px), 'size': np.frombuffer(sz, dtype=np.int32), 'side': np.frombuffer(sd, dtype=np.int8), 'nsub': np.frombuffer(ns, dtype=np.int16)}))
    s = pd.concat(parts, ignore_index=True); a = store.session_open_utc_us(d); s = s[(s.ts_us >= a) & (s.ts_us < store.session_close_utc_us(d))].reset_index(drop=True)
    s['sec'] = (s.ts_us - a) / 1e6
    code = contract[:3] + contract[-1]                                   # the tick store's code format (NQZ26 -> NQZ6): the same-contract checks compare with history in this format
    s.attrs.update(evening_missing=False, evening_other_contract=False, date=d, code=code); return s


def load_state(pop):
    st = json.load(open(os.path.join(POLICY, f'live_state_{pop}.json')))
    obj = pickle.load(open(st['model_file'], 'rb')); models = obj['models'] if isinstance(obj, dict) else obj
    return st, models[0]


def logit(p): p = np.clip(p, 1e-6, 1 - 1e-6); return np.log(p / (1 - p))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--once'); A = ap.parse_args()
    d = datetime.datetime.now(store.ET).date().isoformat(); os.makedirs(OUTD, exist_ok=True); out = os.path.join(OUTD, f'{d}.jsonl')
    st_r, m_r = load_state('RANDOM'); st_c, m_c = load_state('CUSUM')
    if st_r['next_date'] != d or st_c['next_date'] != d: print('WARNING: the live state is for', st_r['next_date'], 'not', d, '(nightly job missing?); scoring with it anyway, flagged in every line')
    deploy = pickle.load(open(os.path.join(ROOT, 'scratch', 'msm', 'forward', 'models', 'CUSUM_y60_cand.pkl'), 'rb'))
    to60 = pickle.load(open(st_c['touch_heads']['to60']['model_file'], 'rb')); to15 = pickle.load(open(st_c['touch_heads']['to15']['model_file'], 'rb')); rc = st_c['touch_heads']['to60']['recalibration']
    fronts = front_contracts(d); print('fronts', fronts)
    cache = {}
    def sess(sym):
        return cache.get(sym)
    day = L.Day(d, lambda _d: sess('NQ'), lambda _d: sess('ES'))
    done = set()
    while True:
        now = datetime.datetime.now(store.ET); open18 = datetime.datetime.combine(now.date() - datetime.timedelta(days=1), datetime.time(18, 0), tzinfo=store.ET)
        t = float(((now - open18).total_seconds() // 60) * 60) if not A.once else float((int(A.once[:2]) * 60 + int(A.once[3:]) + 360) * 60)
        if t > A1 and not A.once: print('after 15:00 ET: stopping'); break
        if t < A0 or t in done:
            if A.once: break
            time.sleep(5); continue
        t0 = time.time(); cache['NQ'] = live_session(d, fronts['NQ']); cache['ES'] = live_session(d, fronts['ES']) if fronts.get('ES') else None; t_read = time.time() - t0
        row, cdir = day.inputs(t); done.add(t)
        rec = dict(date=d, dec_sec=t, et=f'{int(t // 3600 - 6) % 24:02d}:{int(t % 3600 // 60):02d}', read_s=round(t_read, 2), state_date_ok=(st_r['next_date'] == d))
        if row is not None:
            for c_ in L.F2.ALL:                                          # an input the day cannot provide (e.g. the ES feed missing) is MISSING, as in research, never a crash
                if c_ not in row.columns: row[c_] = np.nan
            rec['missing_inputs'] = [c_ for c_ in L.F2.ALL if pd.isna(row[c_].iloc[0])]
        if row is None: rec['error'] = 'no inputs (no closed bar at t-60 or empty session)'
        else:
            pr = float(m_r.predict(row)[0]) + st_r['c_d']; rec.update(kind='CUSUM' if cdir else 'RANDOM', cusum_dir=cdir, price=float(row.close.iloc[0]), sigma=float(row.sigma.iloc[0]),
                live_pred_y60=pr, forecast_range_pts=float(np.exp(pr) * row.close.iloc[0]), cutoff=st_r['cutoff'], c_d=st_r['c_d'],
                input_digest=hashlib.sha256(row[sorted(c for c in row.columns if c not in ('date', 'kind'))].to_numpy(dtype=float).tobytes()).hexdigest()[:16])
            if cdir:
                pc = float(m_c.predict(row)[0]) + st_c['c_d']; p60 = float(to60.predict(row)[0]); p60r = float(1 / (1 + np.exp(-(rc['a'] + rc['b'] * logit(p60)))))
                rec.update(cusum_live_pred_y60=pc, deploy_pred_y60=float(deploy.predict(row)[0]), p_timeout60=p60r, p_timeout15=float(to15.predict(row)[0]))
        rec['latency_s'] = round(time.time() - t0, 2)
        with open(out, 'a') as f: f.write(json.dumps(rec) + '\n')
        print(rec.get('et'), rec.get('kind'), round(rec.get('forecast_range_pts', float('nan')), 1), 'latency', rec['latency_s'], flush=True)
        if A.once: break
