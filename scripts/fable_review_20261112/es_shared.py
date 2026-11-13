"""Prereg amendment A24 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md; work plan step 11, frame 1): liquidity pull onsets labelled SHARED (ES moved at least half as much, in its own
sigma) or NQ_ONLY over the ROC10 window; the 30-bar live-rule net compared between the groups. 1 counted test (RTH), Globex descriptive. Explore only.
Inputs: scratch/fable_review_20261112/es1m_front_explore.csv (front contract, roll days dropped) and nq1m_explore_oc.csv (exported 2026-11-12 with both bounds).
Stages: test | count (labels only, no outcome) | run (one look, family fable_review_es_shared_20261112).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/es_shared.py <stage>"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); SEED = 20261112; DRAWS = 10000; SIGW = 60; HALF = 0.5; GAP = 0.05


def frame_of(b):
    """b: DataFrame with columns ts, open, close. Full minute grid with open, close and sigma = std of the 60 one-minute close changes ending at that minute (all 60 present).
    Shared by the explore test (minute_frame) and the nightly forward labels (scripts/vacuum_live/forward_labels.py, 2026-11-12)."""
    b = b.copy(); b['ts'] = pd.to_datetime(b['ts']); b = b.set_index('ts').sort_index(); b = b[~b.index.duplicated()]
    g = b.asfreq('min'); g['sig'] = g.close.diff().rolling(SIGW, min_periods=SIGW).std(); return g

def minute_frame(path):
    return frame_of(pd.read_csv(path, parse_dates=['ts']))

def ts_of(date, en):
    """Bar end time in ET: en seconds after 18:00 of the day before the trade date."""
    return pd.Timestamp(date) - pd.Timedelta(days=1) + pd.Timedelta(hours=18) + pd.Timedelta(seconds=float(en))

def zmove(G, t_start, t_end, d):
    """d x (close of the end minute - open of the start minute) / sigma at the start minute; None if any piece is missing."""
    s0, s1 = t_start.floor('min'), t_end.floor('min')
    if s0 not in G.index or s1 not in G.index: return None
    o, c, sg = G.at[s0, 'open'], G.at[s1, 'close'], G.at[s0, 'sig']
    if not np.isfinite([o, c, sg]).all() or sg <= 0: return None
    return d * (c - o) / sg

def zmove_causal(G, t_start, t_end, d):
    """zmove WITHOUT lookahead (prereg A52-C, 2026-11-12). Minute bars are stamped at their START (a minute's close = the last trade at ts + 59 s, checked against per-second prices), so zmove's
    end minute floor(t_end) closes up to 59 s AFTER the signal. This ends at the last minute complete at t_end (floor(t_end) - 1 min); None when that is before the start minute or a piece is missing."""
    s0, s1 = t_start.floor('min'), t_end.floor('min') - pd.Timedelta(minutes=1)
    if s1 < s0 or s0 not in G.index or s1 not in G.index: return None
    o, c, sg = G.at[s0, 'open'], G.at[s1, 'close'], G.at[s0, 'sig']
    if not np.isfinite([o, c, sg]).all() or sg <= 0: return None
    return d * (c - o) / sg

def label(es_z, nq_z): return 'SHARED' if es_z >= HALF * nq_z else 'NQ_ONLY'

def run_tests():
    assert ts_of('2024-03-05', 55800.0) == pd.Timestamp('2024-03-05 09:30:00') and ts_of('2024-03-05', 0.0) == pd.Timestamp('2024-03-04 18:00:00')
    ts = pd.date_range('2024-03-05 09:00', periods=120, freq='min'); c = 100 + np.arange(120) * 0.5 + np.sin(np.arange(120))
    p = os.path.join(OUT, '_test_bars.csv'); pd.DataFrame(dict(ts=ts, open=c - 0.25, close=c)).to_csv(p, index=False); G = minute_frame(p); os.remove(p)
    t0, t1 = pd.Timestamp('2024-03-05 10:05:10'), pd.Timestamp('2024-03-05 10:07:59'); i0, i1 = 65, 67
    sg = np.diff(c[i0 - 60:i0 + 1]).std(ddof=1); assert abs(G.at[ts[i0], 'sig'] - sg) < 1e-12
    assert abs(zmove(G, t0, t1, 1) - (c[i1] - (c[i0] - 0.25)) / sg) < 1e-12 and abs(zmove(G, t0, t1, -1) + zmove(G, t0, t1, 1)) < 1e-12
    assert zmove(G, pd.Timestamp('2024-03-05 09:30:00'), t1, 1) is None, 'fewer than 60 changes before the start minute'
    assert zmove(G, t0, pd.Timestamp('2024-03-05 12:00:00'), 1) is None, 'end minute outside the data'
    assert label(1.0, 2.0) == 'SHARED' and label(0.99, 2.0) == 'NQ_ONLY' and label(-0.1, 2.0) == 'NQ_ONLY'
    print('unit tests: all pass')


def collect(with_outcome):
    import unified_exit_lock as U
    ES = minute_frame(os.path.join(OUT, 'es1m_front_explore.csv')); NQ = minute_frame(os.path.join(OUT, 'nq1m_explore_oc.csv')); recs = []; drop = dict(window=0, missing=0)
    for e in U.vacuum_onsets():
        assert e['date'] <= '2025-05-16'
        a, n0, en, d = e['a'], e['n0'], e['en'], e['s']
        if a - 10 < n0: drop['window'] += 1; continue
        t0, t1 = ts_of(e['date'], en[a - 10]), ts_of(e['date'], en[a]); ez, nz = zmove(ES, t0, t1, d), zmove(NQ, t0, t1, d)
        if ez is None or nz is None: drop['missing'] += 1; continue
        r = dict(date=e['date'], track=e['pop'][2:], a=a, s=d, es_z=ez, nq_z=nz, lab=label(ez, nz), mins=(t1.floor('min') - t0.floor('min')).total_seconds() / 60)
        if with_outcome:
            o, h, l, c = e['o'], e['h'], e['l'], e['c']
            r['net'] = U.sim_vac(o, h, l, c, e['ei'], e['last'], d, e['sd'], None)[0]; r['flip'] = U.sim_vac(o, h, l, c, e['ei'], e['last'], -d, e['sd'], None)[0]
        recs.append(r)
    return pd.DataFrame(recs), drop

def count(D, drop):
    print(f'onsets labelled {len(D)}; dropped: window before the session start {drop["window"]}, a missing ES/NQ minute or sigma (incl. ES roll days) {drop["missing"]}')
    for tr in ('RTH', 'GBX'):
        x = D[D.track == tr]
        for lb in ('SHARED', 'NQ_ONLY'): y = x[x.lab == lb]; print(f'  {tr} {lb:8s} N {len(y):5d} days {y.date.nunique():3d}')
        print(f'  {tr} ES_z median {x.es_z.median():.2f}, NQ_z median {x.nq_z.median():.2f}, window minutes median {x.mins.median():.0f}')

def gap(x, col, sdv, tag):
    v = x[col].values / sdv; sh = (x.lab == 'SHARED').values; ud = np.array(sorted(x.date.unique())); k = np.searchsorted(ud, x.date.values)
    def gm(m): return np.bincount(k, weights=np.where(m, v, 0), minlength=len(ud)), np.bincount(k, weights=m.astype(float), minlength=len(ud))
    (s1, n1), (s2, n2) = gm(sh), gm(~sh); pick = np.random.default_rng(SEED).integers(0, len(ud), (DRAWS, len(ud)))
    bd = s1[pick].sum(1) / n1[pick].sum(1) - s2[pick].sum(1) / n2[pick].sum(1); est = v[sh].mean() - v[~sh].mean(); lo, hi = np.percentile(bd, [5, 95]); p2 = 2 * min(np.mean(bd <= 0), np.mean(bd >= 0))
    h1 = x.date.values < ud[len(ud) // 2]; hv = [v[sh & m].mean() - v[~sh & m].mean() for m in (h1, ~h1)]
    print(f'  {tag:34s} SHARED {v[sh].mean():+.4f} (N {sh.sum()}) NQ_ONLY {v[~sh].mean():+.4f} (N {(~sh).sum()}) | gap {est:+.4f} sd [{lo:+.4f}, {hi:+.4f}] p2 {p2:.4f} | halves {hv[0]:+.4f} / {hv[1]:+.4f} | MDE {2.12 * bd.std():.4f}')
    print(f'  {"":34s} points per trade: SHARED {x[col][sh].mean():+.2f}, NQ_ONLY {x[col][~sh].mean():+.2f}')
    return est, lo, hi, hv

def report(D, drop):
    count(D, drop); R = D[D.track == 'RTH']; sdv = R.net.std(); print(f'\nsd of the RTH 30-bar net (outcome unit): {sdv:.2f} points')
    print('COUNTED T18 (RTH):'); est, lo, hi, hv = gap(R, 'net', sdv, 'live side, SHARED minus NQ_ONLY')
    print(f'  LEAD by the A24 rule (|gap| >= {GAP} sd, interval clear of zero, same sign in both halves): {bool(abs(est) >= GAP and (lo > 0 or hi < 0) and np.sign(hv[0]) == np.sign(hv[1]) == np.sign(est))}')
    print('DESCRIPTIVE:'); gap(R, 'flip', sdv, 'flipped side (placebo)')
    G = D[D.track == 'GBX']; gap(G, 'net', G.net.std(), 'Globex live side (own sd)'); gap(G, 'flip', G.net.std(), 'Globex flipped side')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': run_tests()
    elif st == 'count': run_tests(); count(*collect(False))
    elif st == 'run': run_tests(); D, drop = collect(True); D.to_csv(os.path.join(OUT, 'es_shared_events.csv'), index=False); report(D, drop)
    else: raise SystemExit('stage: test | count | run')
