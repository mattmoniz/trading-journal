"""Tussle studio, bigger picture (user 2026-12-12: 'a month or three of the four-hour chart with points of control on each bar', 'where VIX1D is and the
next two-hour projection at this point in time, for each tussle'). Adds an 'htf' block to every studio file (data/t<n>.json and data/<sid>/t<n>.json):
  b4    : 4-hour bars (18-22, 22-02, 02-06, 06-10, 10-14, 14-17 ET) for the 63 trading days before the tussle day and the tussle day itself, from the causal
          front contract's 1-minute bars with volume (quant panel calendar + scratch/stat_model/bars_1m), each with its POC (each minute's volume spread
          evenly over its high-low range on the 0.25 grid, hr-021). Earlier contracts are shifted by the panel's roll gaps into the tussle day's contract
          (additive back-adjustment; every gap is known at its roll). Sealed-window days are left out (not shown). [day offset, bucket, o, h, l, c, vol, poc]
  vix1d : the prior trading day's VIX1D close and its percentile over the 252 closes before it (CBOE daily file; history starts 2022-05). No intraday value.
  t5a   : the T5A walk-forward forecasts made that day (scratch/stat_model/v3/t5a_preds_NQ.parquet; each fold trained only on events whose 2-hour window ended
          before the fold start): [minutes from the box window start to the decision time, forecast of the next 120 minutes' high-low range in points].
Features and model outputs only, no outcome is read. One ledger look (tests 0).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_studio_context.py"""
import os, sys, json, glob, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'msm')): sys.path.insert(0, p)
import tussle_10am_es as X  # noqa: E402
DATA = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_studio', 'data'); BARS = os.path.join(ROOT, 'scratch', 'stat_model', 'bars_1m')
PANEL = os.path.join(ROOT, 'scratch', 'quant', 'panel', 'daily_NQ.parquet'); NDAYS, TICK = 63, 0.25
SEALED = ('2025-05-17', '2026-06-14')


def studio_files():
    out = sorted(glob.glob(os.path.join(DATA, 't*.json'))) + sorted(glob.glob(os.path.join(DATA, '*', 't*.json')))
    return [f for f in out if os.path.basename(f)[1:-5].isdigit()]


def box_index():
    """(lo, hi, set slot) -> trade date, from the box files (each studio file is matched to its box by these three numbers)."""
    idx = {}
    for w in X.BE.WINS:
        H = pd.read_parquet(X.path('NQ', w, 'hazard'), columns=['td', 'ep', 'lo', 'hi', 't']); S = H.sort_values('t').groupby('ep').head(1)
        for r in S.itertuples(): idx[(round(float(r.lo), 2), round(float(r.hi), 2), int(r.t))] = r.td
    return idx


def poc(h, l, v):
    k = np.isfinite(h) & np.isfinite(l) & (v > 0)
    if not k.any(): return np.nan
    hi, lo, vv = np.rint(h[k] / TICK).astype(int), np.rint(l[k] / TICK).astype(int), v[k]; p0 = lo.min(); n = hi.max() - p0 + 1
    d = np.zeros(n + 1); w = vv / (hi - lo + 1); np.add.at(d, lo - p0, w); np.add.at(d, hi - p0 + 1, -w); prof = np.cumsum(d)[:n]
    return (p0 + int(np.argmax(prof))) * TICK


_cache = {}
def contract_minutes(code):
    if code not in _cache:
        if len(_cache) > 3: _cache.clear()
        f = os.path.join(BARS, f'{code}.parquet')
        if not os.path.exists(f): _cache[code] = None
        else:
            m = pd.read_parquet(f, columns=['open', 'high', 'low', 'close', 'volume']); et = m.index.tz_convert('America/New_York')
            sm = (et.hour * 60 + et.minute - 18 * 60) % 1440                                  # minutes since 18:00 ET
            td = (et + pd.to_timedelta(np.where(et.hour >= 18, 1, 0), unit='D')).strftime('%Y-%m-%d')   # trade date (session opens 18:00 the day before)
            _cache[code] = m.assign(sm=sm, td=td)
    return _cache[code]


def day_bars(code, td):
    m = contract_minutes(code)
    if m is None: return []
    g = m[m.td == td]; out = []
    for b in range(6):
        x = g[(g.sm >= b * 240) & (g.sm < min((b + 1) * 240, 1380))]
        if not len(x): continue
        out.append([b, float(x.open.iloc[0]), float(x.high.max()), float(x.low.min()), float(x.close.iloc[-1]), int(x.volume.sum()),
                    poc(x.high.to_numpy(float), x.low.to_numpy(float), x.volume.to_numpy(float))])
    return out


def main():
    look = {'family': 'tussle_inside_flow_20261211', 'dataWindow': 'NQ 4h bars 63 days before each studio tussle (sealed days omitted), VIX1D prior close, T5A walk-forward forecasts', 'kind': 'EXPLORE', 'tests': 0,
            'label': 'Tussle studio bigger-picture context: 4h bars with POC, VIX1D prior close, T5A next-2h forecasts per tussle; display only, no outcomes read',
            'script': 'scripts/tape_state/tussle_studio_context.py', 'prereg': 'docs/TUSSLE_STUDIO_SCENARIOS_20261212.md', 'claimSlug': 'tussle_inside_flow_20261211'}
    print('look', subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1], flush=True)
    D = pd.read_parquet(PANEL); D = D[~D.vault.astype(bool)]; D.index = pd.to_datetime(D.index).strftime('%Y-%m-%d'); days = list(D.index)
    rolls = [(d, float(g)) for d, r, g in zip(D.index, D.roll, D.roll_gap_pts) if bool(r) and np.isfinite(g)]
    iv = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', 'iv_daily_VIX1D.csv')).drop_duplicates('trade_date').set_index('trade_date').close.sort_index(); iv = iv[iv > 0]
    P = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'v3', 't5a_preds_NQ.parquet'), columns=['eid', 'pred_model'])
    E = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'events_NQ.parquet'), columns=['decision_ts', 'trade_date', 'adr20'])
    T5 = E.loc[P.eid.to_numpy()].assign(pred=P.pred_model.to_numpy()); T5['td'] = pd.to_datetime(T5.trade_date).dt.strftime('%Y-%m-%d')
    et = T5.decision_ts.dt.tz_convert('America/New_York'); T5['sm'] = ((et.dt.hour * 60 + et.dt.minute - 18 * 60) % 1440).to_numpy(); T5['pts'] = np.exp(T5.pred) * T5.adr20
    T5g = {k: g for k, g in T5.groupby('td')}
    idx = box_index(); files = studio_files(); print('files', len(files), flush=True); built = {}; miss = 0
    for i, f in enumerate(files):
        it = json.load(open(f)); C = it['ctx']; key = (round(it['box']['lo'], 2), round(it['box']['hi'], 2), C['ws_slot'] + 19); td = idx.get(key)
        if td is None or td not in D.index: miss += 1; print('no match', f, flush=True); continue
        k = days.index(td); span = days[max(0, k - NDAYS):k + 1]; code_now = D.contract.loc[td]; b4 = []
        for j, d in enumerate(span):
            if SEALED[0] <= d <= SEALED[1]: continue
            adj = sum(g for r, g in rolls if d < r <= td)
            if (D.contract.loc[d], d) not in built: built[(D.contract.loc[d], d)] = day_bars(D.contract.loc[d], d)
            for b in built[(D.contract.loc[d], d)]:
                b4.append([j - (len(span) - 1), b[0], *(round(x + adj, 2) for x in b[1:5]), b[5], None if not np.isfinite(b[6]) else round(b[6] + adj, 2)])
        ivb = iv[iv.index < td]; vix = None
        if len(ivb) >= 60: vix = {'prev': float(ivb.iloc[-1]), 'pct': round(float((ivb.iloc[-253:-1] < ivb.iloc[-1]).mean()), 3)}
        g = T5g.get(td); t5 = [] if g is None else [[int(s - C['ws_slot']), round(float(p), 1)] for s, p in sorted(zip(g.sm, g.pts))]
        it['htf'] = {'b4': b4, 'contract': code_now, 'vix1d': vix, 't5a': t5}
        json.dump(it, open(f, 'w'), separators=(',', ':'))
        if (i + 1) % 25 == 0: print(i + 1, 'done', flush=True)
    print('matched', len(files) - miss, 'of', len(files), flush=True)


if __name__ == '__main__':
    main()
