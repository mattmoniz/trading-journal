"""Live / replay scoring of the Head 1 forecast at a decision minute t of trade date d (log-only; never touches orders). PARITY BY CONSTRUCTION: the inputs come from the batch
functions themselves (events.build_all / sigma_series / cusum_events, features.build, features2.build_step2), run on the stored history plus day d's data CUT at t;
the day-d session ticks are handed to those functions through store.LIVE. Replay mode cuts the tick-store session at t (for the golden parity test); live mode reads
the growing Sierra .scid files with the tick store's own reader (tick_store.read_day). The forecast = the learning-policy live state (scratch/msm/policy/live_state_<POP>.json).
Usage (parity test): scripts/msm/guard.sh 1200 scratch/.venv/bin/python scripts/msm/live.py --replay 2026-11-16"""
import os, sys, json, pickle, argparse, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, events as EV, features as F, features2 as F2
ROOT = store.ROOT; OUTD = os.path.join(ROOT, 'scratch', 'msm', 'live')
PARAMS = json.load(open(os.path.join(ROOT, 'scratch', 'msm', 'events', 'params.json')))
HIST_SESSIONS = int(os.environ.get('MSM_LIVE_HIST', '45'))


def cut(sess, t):
    """A session frame truncated to ticks strictly before t (attrs kept)."""
    s = sess[sess.sec < t].copy(); s.attrs = dict(sess.attrs); return s


class Day:
    """One trade date: history (minute layers through the previous session) loaded once; score(t) recomputes day d's part from the session cut at t."""

    def __init__(self, d, nq_session_fn, es_session_fn):
        self.d = d; self.nq_fn, self.es_fn = nq_session_fn, es_session_fn
        mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')); mn = mn[mn.date < d]
        es = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'ES_minutes.parquet')); es = es[es.date < d]
        keep = sorted(mn.date.unique())[-HIST_SESSIONS:]                  # a recent window: every input needs <= 22 prior sessions, and the EWMA seeds forget older data (parity test checks)
        self.mn_hist = mn[mn.date.isin(keep)]; self.es_hist = es[es.date >= keep[0]]

    def inputs(self, t, kind_extra=()):
        """Inputs at decision minute t for the minute grid point t (and whether a CUSUM event fires at t). Returns (row DataFrame, cusum_dir or 0)."""
        nq = cut(self.nq_fn(self.d), t); es = cut(self.es_fn(self.d), t) if self.es_fn(self.d) is not None else None
        store.LIVE.clear(); store.LIVE[(self.d, 'NQ')] = nq
        if es is not None: store.LIVE[(self.d, 'ES')] = es
        mb = store.minute_bars(nq).reset_index(); mb = mb[mb.sec + 60 <= t]; mb.insert(0, 'date', self.d); mb['evening_missing'] = nq.attrs.get('evening_missing', False); mb['code'] = nq.attrs.get('code')
        emb = None
        if es is not None:
            emb = store.minute_bars(es).reset_index(); emb = emb[emb.sec + 60 <= t]; emb.insert(0, 'date', self.d); emb['evening_missing'] = es.attrs.get('evening_missing', False); emb['code'] = es.attrs.get('code')
        mn = pd.concat([self.mn_hist, mb], ignore_index=True)
        lam = 1 - 2 / (PARAMS['span'] + 1); sess = EV.sigma_series(EV.build_all(mn), PARAMS['span'])[-1]     # (d, grid, c, r, sigma-before) of day d, the same continuous EWMA as events.py
        _, grid, c, r, s = sess
        if (t - 60) not in set(grid): return None, 0
        i = int(np.where(grid == t - 60)[0][0]); sigma = float(np.sqrt(lam * s[i] ** 2 + (1 - lam) * r[i] ** 2)); close = float(c[i])
        cdir = 0
        for tt, dirn in EV.cusum_events(grid[:i + 1], r[:i + 1], s[:i + 1], PARAMS['m']):
            if tt == t: cdir = dirn
        ev = pd.DataFrame([dict(date=self.d, dec_sec=float(t), kind='CUSUM' if cdir else 'RANDOM', cusum_dir=cdir, sigma=sigma, close=close)])
        f1 = F.build(ev, mn)
        esm = pd.concat([self.es_hist, emb], ignore_index=True) if emb is not None else self.es_hist
        f2 = F2.build_step2(ev=ev, workers=1, era_to=self.d, mn_df=mn, esm_df=esm)
        if not len(f1) or not len(f2): return None, cdir
        row = f1.merge(f2, on=['date', 'dec_sec'], how='inner'); row['sigma'] = sigma; row['close'] = close
        return row, cdir


def replay_parity(d, n_points=12, tag='_fwd'):
    """Golden parity: inputs computed live-style at the day's stored CUSUM / RANDOM event times must equal the batch build exactly."""
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', f'events_rth{tag}.parquet')); ev = ev[ev.date == d]
    b1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', f'head1_rth{tag}.parquet')); b2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', f'step2_rth{tag}.parquet'))
    batch = b1[b1.date == d].merge(b2[b2.date == d], on=['date', 'dec_sec'])
    full_nq = store.load_session(d); full_es = store.load_session(d, 'ES')
    day = Day(d, lambda _d: full_nq, lambda _d: full_es)
    pts = ev.sort_values('dec_sec').drop_duplicates('dec_sec').iloc[np.linspace(0, len(ev.drop_duplicates('dec_sec')) - 1, n_points).astype(int)]
    cols = F.B_COLS + F.X_COLS + F2.ALL; worst = 0.0; nan_mismatch = 0; checked = 0; kinds_ok = 0
    for x in pts.itertuples():
        row, cdir = day.inputs(x.dec_sec)
        if row is None: print('no row at', x.dec_sec); continue
        b = batch[batch.dec_sec == x.dec_sec]
        b = b[b.kind == ('CUSUM' if cdir else 'RANDOM')] if len(b) > 1 else b
        kinds_ok += int((cdir != 0) == (x.kind == 'CUSUM') or len(ev[(ev.dec_sec == x.dec_sec)]) > 1)
        for cname in cols:
            a, bb = float(row[cname].iloc[0]), float(b[cname].iloc[0])
            if np.isnan(a) != np.isnan(bb): nan_mismatch += 1
            elif not np.isnan(a): worst = max(worst, abs(a - bb))
        checked += 1
    print(f'replay parity {d}: {checked} decision minutes x {len(cols)} inputs; max abs difference {worst:.3g}; missing-mask mismatches {nan_mismatch}; CUSUM detection agreeing {kinds_ok}/{checked}')
    return worst, nan_mismatch


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--replay'); A = ap.parse_args()
    os.environ.setdefault('MSM_TAG', '_fwd')
    if A.replay: replay_parity(A.replay)
