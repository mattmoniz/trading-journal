"""Chart page set 2: 100 random STOPPED trades of the row-466 setup, the version closest to the user's read
(RTH, all three flow measures agree, go-for-gold bracket B2), DISCOVER window minus the sealed window, never a replay-picker day.
Display only (one ledger look, tests 0). Writes scratch/tape_state/trade_examples/losers/tussle.json.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_losers_export.py"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T, tussle_scaled_bracket as TS, chart_bubbles as CB  # noqa: E402
OUTF = os.path.join(ROOT, 'scratch', 'tape_state', 'trade_examples', 'losers', 'tussle.json')
KS, KT1, KT2 = 0.10, 0.10, 0.30
clk = lambda s: f"{(int(s) // 3600 + 18) % 24:02d}:{int(s) % 3600 // 60:02d}"

def walk_idx(D, e, side, stop, tgt):
    s0 = D['sec'][e]; last = T.cut_sec(s0); j = e; n = len(D['sec'])
    while j < n and D['sec'][j] <= last:
        o, h, l = D['o'][j], D['h'][j], D['l'][j]
        if side > 0:
            if l <= stop: return (o if o < stop else stop), 'STOP', j
            if h >= tgt: return (o if o > tgt else tgt), 'TGT', j
        else:
            if h >= stop: return (o if o > stop else stop), 'STOP', j
            if l <= tgt: return (o if o < tgt else tgt), 'TGT', j
        j += 1
    return D['c'][max(e, j - 1)], 'TIME', max(e, j - 1)

def build():
    K = pd.read_parquet(os.path.join(TS.BB, 'discover_v2_breaks.parquet')); M = pd.read_parquet(os.path.join(TS.BB, 'discover_v2_minutes.parquet'))
    K = K[(K.td < TS.SEALED[0]) | (K.td > TS.SEALED[1])]; K = TS.violence(K)
    Hz = pd.read_parquet(os.path.join(TS.BB, 'discover_v2_hazard.parquet'), columns=['ep', 't']); t0 = Hz.groupby('ep').t.min()
    K = K[(K.sess == 'RTH') & (K.OI_EP > 0) & (K.ROUNDS > 0) & (K.EDGE > 0)].copy(); K['t0'] = K.ep.map(t0)
    Dd = TS.mk_days(M[M.td.isin(set(K.td))]); rows = []
    for r in K.itertuples():
        D = Dd.get(r.td); e = int(r.j) + 1
        if D is None or e >= TS.NS or D['sec'][e] > T.cut_sec(D['sec'][int(r.j)]) or not np.isfinite(D['o'][e]) or not np.isfinite(r.t0): continue
        side = int(r.dir); px = D['o'][e]; E = r.adr; stop = px - side * KS * E; tg2 = px + side * KT2 * E; tg1 = px + side * KT1 * E
        x, why, jx = walk_idx(D, e, side, stop, tg2)
        seg_h, seg_l = D['h'][e:jx + 1], D['l'][e:jx + 1]
        fav = (seg_h.max() - px) if side > 0 else (px - seg_l.min())
        hit1 = bool(fav >= KT1 * E)
        z = min(len(D['sec']), jx + 61); after = D['h'][jx + 1:z] if side > 0 else D['l'][jx + 1:z]
        back = bool(len(after) and ((after.max() >= tg1) if side > 0 else (after.min() <= tg1)))
        net = side * (x - (px + side * T.TICK)) - TS.COST
        rows.append({'td': r.td, 'ep': r.ep, 'ws': int(r.t0) - 19, 'j': int(r.j), 'e': e, 'jx': int(jx), 'side': side, 'lo': r.lo, 'hi': r.hi, 'b': r.b,
                     'entry': float(px), 'stop': float(stop), 'tg1': float(tg1), 'tg2': float(tg2), 'exit': float(x), 'why': why, 'net': float(net),
                     'risk': float(KS * E), 'adr': float(E), 'fav': float(max(fav, 0)), 'hit1': hit1, 'back': back, 'VIOL': r.VIOL,
                     'OI_EP': r.OI_EP, 'ROUNDS': r.ROUNDS, 'EDGE': r.EDGE, 'mins': (jx - e) + 1})
    return pd.DataFrame(rows)

def ltype(r):
    if r.fav >= 0.5 * KT1 * r.adr: return 'worked'
    return 'fast' if r.mins <= 5 else 'grind'

def main():
    look = {'family': 'tussle_scaled_bracket_20261211', 'dataWindow': 'row-466 RTH all-flows-agree B2 trades, DISCOVER minus sealed', 'kind': 'EXPLORE', 'tests': 0,
            'label': 'Row 466 chart page set 2: 100 random stopped trades (RTH, all three flows agree, go-for-gold bracket) + stop share by trait; display only, no test',
            'script': 'scripts/tape_state/tussle_losers_export.py', 'prereg': 'docs/TUSSLE_SCALED_BRACKET_PREREG_20261211.md', 'claimSlug': 'tussle_scaled_bracket_20261211'}
    print('look', subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1], flush=True)
    A = build(); A['stopd'] = A.why == 'STOP'; A['ltype'] = [ltype(r) if r.stopd else None for r in A.itertuples()]
    A['Entry time'] = [('09:30-09:59' if m < 30 else '10:00-11:29' if m < 120 else '11:30-13:59' if m < 270 else '14:00-15:58') for m in (A.e * 60 - T.RTH0) / 60]
    A['Compared with earlier tussles today'] = np.where(A.VIOL.isna(), 'first tussle today', np.where(A.VIOL > 1, 'more violent', 'less violent'))
    A['Tussle length'] = [('20-29 min' if L < 30 else '30-59 min' if L < 60 else '60 min or more') for L in (A.j - A.ws)]
    A['Side'] = np.where(A.side > 0, 'long', 'short')
    q = A.OI_EP.rank(pct=True); A['How hard buyers / sellers hit our way'] = np.where(q < 1 / 3, 'lightly', np.where(q < 2 / 3, 'moderately', 'hard'))
    st = A[A.stopd]; traits = {}
    for col in ['Entry time', 'Compared with earlier tussles today', 'Tussle length', 'Side', 'How hard buyers / sellers hit our way']:
        traits[col] = [{'v': k, 'n': int(len(g)), 'stop_pct': round(100 * float(g.stopd.mean()), 1), 'net': round(float(g.net.mean()), 2)} for k, g in A.groupby(col)]
    agg = {'n': int(len(A)), 'n_stop': int(len(st)), 'stop_pct': round(100 * float(A.stopd.mean()), 1), 'avg_net': round(float(A.net.mean()), 2),
           'types': {k: round(100 * float((st.ltype == k).mean()), 1) for k in ('fast', 'grind', 'worked')}, 'back_pct': round(100 * float(st.back.mean()), 1),
           'hit1_pct': round(100 * float(st.hit1.mean()), 1), 'traits': traits}
    rp = {v['date'] for v in json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', 'replay_picker', 'day_map.json'))).values() if isinstance(v, dict)}
    P = st[~st.td.isin(rp)]; rng = np.random.default_rng(20261212); pick = P.sample(100, random_state=int(rng.integers(1 << 31)))
    days, _ = T.load_days(); out = []
    for n, r in enumerate(pick.itertuples(), 1):
        D = days[r.td]; sec = D['sec']; a = int(np.searchsorted(sec, (r.ws - 30) * 60)); z = int(np.searchsorted(sec, (r.jx + 20) * 60, 'right'))
        bars = [[int(sec[i] // 60 - r.ws), round(float(D['o'][i]), 2), round(float(D['h'][i]), 2), round(float(D['l'][i]), 2), round(float(D['c'][i]), 2),
                 int(D['v'][i]), int(D['buy'][i] - D['sell'][i])] for i in range(a, z)]
        out.append({'n': n, 'side': 'long' if r.side > 0 else 'short', 'lo': r.lo, 'hi': r.hi, 'box_m': int(r.j - r.ws + 1), 'res_m': int(r.j - r.ws), 'entry_m': int(r.e - r.ws),
                    'exit_m': int(r.jx - r.ws) + 0.5, 'entry': r.entry, 'stop': round(r.stop, 2), 'target': round(r.tg2, 2), 'target1': round(r.tg1, 2), 'exit': round(r.exit, 2),
                    'kind': 'STOP', 'net': round(r.net, 2), 'risk': round(r.risk, 2), 'adr': round(r.adr, 1), 'mins': int(r.mins), 'fav': round(r.fav, 2), 'hit1': r.hit1, 'back': r.back,
                    'viol': ('first tussle today' if pd.isna(r.VIOL) else ('more violent' if r.VIOL > 1 else 'less violent')),
                    'flow_q': round(float(A.OI_EP.rank(pct=True)[r.Index]), 2), 'touch_clock': clk(r.ws * 60), 'entry_clock': clk(r.e * 60), 'exit_clock': clk(r.jx * 60),
                    'ltype': r.ltype, 'bars': bars, 'bub': CB.bubbles_for(r.td, int(r.ws), bars[0][0], bars[-1][0] + 1) if bars else []})
    json.dump({'agg': agg, 'trades': out}, open(OUTF, 'w'), separators=(',', ':'))
    for n, r in enumerate(pick.itertuples(), 1):   # zoomed-out views (6 h / 24 h), fetched by the page on demand
        CB.write_context(os.path.join(os.path.join(ROOT, 'scratch', 'tape_state', 'trade_examples', 'losers', 'ctx'), f'u{n}.json'), r.td, int(r.ws), int(r.jx - r.ws) + 20)
    print(json.dumps({k: v for k, v in agg.items() if k != 'traits'}), '\n', json.dumps(traits, indent=0)[:1800])

if __name__ == '__main__':
    main()
