"""Data for the backtest explorer page (scratch/tape_state/backtest_explorer/): every trade of two tussle backtests with its traits and its minute path,
so the page can re-run any bracket (stop / target / max hold) in the browser with the SAME walk as tussle_scaled_bracket.walk (stop checked first,
a bar that opens past a level fills at its open, 1 tick entry slip + 1 pt cost, exit by the 15:58 bar).

  inside   = row 467: first in-box minute where OI_EP / ROUNDS / EDGE agree and each is in its top third; enter the next open, still inside the box,
             on the flow side (reference bracket: stop past the far edge, target 0.30 ADR20, held to the cut)
  breakout = row 466: RTH box breakouts where all three flows agree with the break; enter the next open (reference bracket B2: stop 0.10 ADR20,
             target 0.30 ADR20, held to the cut)
Both: RTH, 2016-09..2022-12 + 2023-03..2026-12, sealed window and replay-picker days left out. Display only (one ledger look per run, tests 0).

Per trade a run of bars from 60 min before the entry to the cut: [minute from entry, open, best, worst, close] in quarter ticks signed so + is our way
(Int16, little endian) in data/<set>.b64.txt (base64); traits and offsets in data/<set>.json. `--parity` writes the reference nets to a scratch file for the node parity check.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/backtest_explorer_export.py [--parity]"""
import os, sys, json, subprocess, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T, tussle_scaled_bracket as TS, tussle_inside_flow as TI, tussle_losers_export as TL, tussle_inside_losers_export as IL  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'backtest_explorer'); PRE = 60; WINS = ('confirm', 'discover')


def picker_days():
    return {v['date'] for v in json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', 'replay_picker', 'day_map.json'))).values() if isinstance(v, dict)}


def first_minutes(win):
    Hz = pd.read_parquet(os.path.join(TS.BB, f'{win}_v2_hazard.parquet'), columns=['ep', 't']); return Hz.groupby('ep').t.min()


def breakout_rows(win):
    """Row 466 selection, same filters as tussle_losers_export.build() (cv-036), for one window."""
    K = pd.read_parquet(os.path.join(TS.BB, f'{win}_v2_breaks.parquet'))
    K = K[(K.td < TS.SEALED[0]) | (K.td > TS.SEALED[1])]; K = TS.violence(K); t0 = first_minutes(win)
    K = K[(K.sess == 'RTH') & (K.OI_EP > 0) & (K.ROUNDS > 0) & (K.EDGE > 0)].copy(); K['t0'] = K.ep.map(t0)
    M = pd.read_parquet(os.path.join(TS.BB, f'{win}_v2_minutes.parquet')); Dd = TS.mk_days(M[M.td.isin(set(K.td))]); rows = []
    for r in K.itertuples():
        D = Dd.get(r.td); e = int(r.j) + 1
        if D is None or e >= TS.NS or D['sec'][e] > T.cut_sec(D['sec'][int(r.j)]) or not np.isfinite(D['o'][e]) or not np.isfinite(r.t0) or not r.adr > 0: continue
        side = int(r.dir); px = D['o'][e]; stop = px - side * 0.10 * r.adr; tgt = px + side * 0.30 * r.adr
        x, why, jx = TL.walk_idx(D, e, side, stop, tgt)
        rows.append(dict(td=r.td, e=e, side=side, px=float(px), lo=float(r.lo), hi=float(r.hi), b=float(r.b), adr=float(r.adr), ws=int(r.t0) - 19, bj=int(r.j),
                         VIOL=r.VIOL, flow=float(r.OI_EP), spos=np.nan, later=None, ref=float(side * (x - (px + side * T.TICK)) - TS.COST), refwhy=why))
    return pd.DataFrame(rows), Dd


def inside_rows(win, q):
    A = IL.build(win, q)
    M = pd.read_parquet(os.path.join(TS.BB, f'{win}_v2_minutes.parquet')); Dd = TS.mk_days(M[M.td.isin(set(A.td))])
    R = pd.DataFrame(dict(td=A.td, e=A.e, side=A.side, px=A.entry, lo=A.lo, hi=A.hi, b=A.b, adr=A.adr, ws=A.ws, bj=A.bj, VIOL=A.VIOL, flow=A.OI_EP.abs(),
                          spos=A.spos, later=np.where(A.brk == A.side, 'our way', np.where(A.brk == -A.side, 'the other way', 'never')), ref=A.net, refwhy=A.why))
    return R, Dd


def tercile(x, labels):
    q = pd.Series(x).rank(pct=True).to_numpy(); return np.where(q < 1 / 3, labels[0], np.where(q < 2 / 3, labels[1], labels[2]))


def build(kind, q, rp):
    parts = []
    for w in WINS:
        R, Dd = inside_rows(w, q) if kind == 'inside' else breakout_rows(w)
        R = R[~R.td.isin(rp)].reset_index(drop=True); R['win'] = w; parts.append((R, Dd))
    A = pd.concat([p[0] for p in parts], ignore_index=True)
    # traits (chips on the page); terciles are within this backtest
    clock = lambda sec: (18 * 60 + sec // 60) % 1440  # noqa: E731
    tr = {}
    tr['Side'] = np.where(A.side > 0, 'long', 'short')
    tr['Compared with earlier tussles today'] = np.where(A.VIOL.isna(), 'first tussle today', np.where(A.VIOL > 1, 'more violent', 'less violent'))
    tr['How hard buyers / sellers hit our way'] = tercile(A.flow.abs(), ['lightly', 'moderately', 'hard'])
    tr['Tussle size vs the day\'s expected range'] = tercile((A.hi - A.lo) / A.adr, ['small', 'medium', 'large'])
    tr['Day\'s expected range (ADR20)'] = tercile(A.adr / A.groupby(pd.to_datetime(A.td).dt.year).adr.transform('median'), ['quieter than usual', 'usual', 'wider than usual'])
    if kind == 'inside':
        tr['Where price sat in the tussle'] = np.where(A.spos.isna(), 'unknown', np.where(A.spos > 0.25, 'near our edge', np.where(A.spos < -0.25, 'near the far edge', 'middle')))
    trades, chunks, off = [], [], 0
    Dd_all = {}
    for R, Dd in parts: Dd_all.update(Dd)
    for i, r in enumerate(A.itertuples()):
        D = Dd_all[r.td]; sec = D['sec']; e = int(r.e); s0 = int(sec[e]); cut = T.cut_sec(s0)
        a = int(np.searchsorted(sec, s0 - PRE * 60)); z = int(np.searchsorted(sec, cut, 'right'))
        rel = ((sec[a:z] - s0) // 60).astype(np.int64); sd = int(r.side); px = r.px
        o = sd * (D['o'][a:z] - px); h = sd * (D['h'][a:z] - px); l = sd * (D['l'][a:z] - px); c = sd * (D['c'][a:z] - px)
        best, worst = np.maximum(h, l), np.minimum(h, l)
        arr = np.stack([rel, np.rint(o * 4), np.rint(best * 4), np.rint(worst * 4), np.rint(c * 4)], 1)
        assert np.abs(arr).max() < 32767
        chunks.append(arr.astype('<i2').ravel())
        stop_far = (px - (r.lo - r.b)) if sd > 0 else ((r.hi + r.b) - px)
        d = datetime.date.fromisoformat(r.td)
        rec = {'d': r.td, 'dow': d.strftime('%a'), 'y': d.year, 'm': int(clock(s0)), 's': sd, 'px': px, 'adr': round(float(r.adr), 5), 'far': round(float(stop_far), 5),
               'lo': r.lo, 'hi': r.hi, 'ws': int(r.ws * 60 - s0) // 60, 'br': (None if r.bj is None or pd.isna(r.bj) else int((r.bj * 60 - s0) // 60)),
               'cut': int((cut - s0) // 60), 'o': off, 'n': int(len(arr)), 't': {k: str(v[i]) for k, v in tr.items()}}
        if kind == 'inside': rec['later'] = str(r.later)
        trades.append(rec); off += len(arr)
    ref = [{'net': round(float(x), 4), 'why': w} for x, w in zip(A.ref, A.refwhy)]
    return trades, np.concatenate(chunks), ref, A


def main():
    look = {'family': 'tussle_inside_flow_20261211', 'dataWindow': 'rows 466/467 RTH trades, CONFIRM 2016-09..2022-12 + DISCOVER 2023-03..2026-12 minus sealed, minus picker days', 'kind': 'EXPLORE', 'tests': 0,
            'label': 'Backtest explorer page data: every inside-the-tussle (row 467) and tussle-breakout (row 466) RTH trade with minute paths, for in-browser bracket re-runs; display only, no test',
            'script': 'scripts/tape_state/backtest_explorer_export.py', 'prereg': 'docs/TUSSLE_INSIDE_FLOW_PREREG_20261211.md', 'claimSlug': 'tussle_inside_flow_20261211'}
    print('look', subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1], flush=True)
    os.makedirs(OUT, exist_ok=True); rp = picker_days(); q = IL.quantiles(); par = {}
    for kind in ('inside', 'breakout'):
        trades, bars, ref, A = build(kind, q, rp)
        import base64   # the artifact host serves no .bin: the page decodes base64 text
        os.makedirs(os.path.join(OUT, 'data'), exist_ok=True); open(os.path.join(OUT, 'data', f'{kind}.b64.txt'), 'w').write(base64.b64encode(bars.astype('<i2').tobytes()).decode())
        meta = {'set': kind, 'n': len(trades), 'bars': int(len(bars) // 5), 'pre': PRE, 'tick': T.TICK, 'cost': TS.COST, 'usd_pt': T.USD_PT,
                'reference': ({'stop': 'far', 'target': 0.30, 'hold': 'cut'} if kind == 'inside' else {'stop': 0.10, 'target': 0.30, 'hold': 'cut'}),
                'built': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'script': 'scripts/tape_state/backtest_explorer_export.py'}
        json.dump({'meta': meta, 'trades': trades}, open(os.path.join(OUT, 'data', f'{kind}.json'), 'w'), separators=(',', ':'))
        par[kind] = ref
        print(kind, len(trades), 'trades', meta['bars'], 'bars', os.path.getsize(os.path.join(OUT, 'data', f'{kind}.b64.txt')) // 1024, 'KB paths',
              os.path.getsize(os.path.join(OUT, 'data', f'{kind}.json')) // 1024, 'KB json', 'ref mean', round(float(np.mean([x['net'] for x in ref])), 3), flush=True)
    if '--parity' in sys.argv:
        json.dump(par, open('/tmp/claude-1000/s/915859938539/scratchpad/explorer_ref.json', 'w'))


if __name__ == '__main__':
    main()
