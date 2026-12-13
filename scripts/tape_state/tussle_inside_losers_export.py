"""Chart page set 3: up to 100 random STOPPED trades of the row-467 'get in while the tussle is still happening' entry
(first in-box minute where OI_EP / ROUNDS / EDGE agree and each is in its top third; enter the next minute's open, still inside the box,
on the side the flow is pushing; stop past the far box edge; go-for-gold target 0.30 ADR20; held to the cut). RTH, minus the
sealed window (both windows: 2016-09..2022-12 and 2023-03..2026-12), never a replay-picker day. Display only (one ledger look, tests 0). Writes scratch/tape_state/trade_examples/losers/inside.json.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_inside_losers_export.py"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import tug_of_war as T, tussle_scaled_bracket as TS, tussle_inside_flow as TI, tussle_losers_export as TL, chart_bubbles as CB  # noqa: E402
OUTF = os.path.join(ROOT, 'scratch', 'tape_state', 'trade_examples', 'losers', 'inside.json')
KT1, KT2 = 0.10, 0.30


def quantiles():
    """Same feature-only quantiles as row 467 (both windows pooled, |value| top third per session)."""
    P = pd.concat([pd.read_parquet(os.path.join(TS.BB, f'{w}_v2_hazard.parquet'), columns=['td', 'sess'] + TI.FL) for w in ('confirm', 'discover')], ignore_index=True)
    P = P[(P.td < TS.SEALED[0]) | (P.td > TS.SEALED[1])]
    return {f: P[f].abs().groupby(P.sess).quantile(TI.Q).to_dict() for f in TI.FL}


def build(win, q):
    H = pd.read_parquet(os.path.join(TS.BB, f'{win}_v2_hazard.parquet'), columns=['td', 'ep', 'sess', 'lo', 'hi', 'H', 'b', 'adr', 't', 'y', 'POS'] + TI.FL)
    H = H[(H.td < TS.SEALED[0]) | (H.td > TS.SEALED[1])]
    first = H.groupby('ep').agg(t0=('t', 'min'), td=('td', 'first'), sess=('sess', 'first'), H0=('H', 'first'))
    # how violent this tussle is next to the day's earlier tussles (box height vs the median of earlier ones, same session)
    first = first.sort_values(['td', 'sess', 't0']); viol = []
    for _, g in first.groupby(['td', 'sess'], sort=False):
        h = g.H0.to_numpy(); viol += [np.nan if i == 0 else h[i] / np.median(h[:i]) for i in range(len(h))]
    first['VIOL'] = viol
    K = pd.read_parquet(os.path.join(TS.BB, f'{win}_v2_breaks.parquet'), columns=['ep', 'j']); brk_j = K.groupby('ep').j.min()
    E = TI.events(H, q); E = E[E.sess == 'RTH']
    M = pd.read_parquet(os.path.join(TS.BB, f'{win}_v2_minutes.parquet')); Dd = TS.mk_days(M[M.td.isin(set(E.td))]); rows = []
    for r in E.itertuples():
        D = Dd.get(r.td); e = int(r.t) + 1
        if D is None or e >= TS.NS or D['sec'][e] > T.cut_sec(D['sec'][int(r.t)]) or not (r.lo <= D['o'][e] <= r.hi) or not r.adr > 0: continue
        side = int(r.read); px = D['o'][e]; E_ = r.adr; stop = r.lo - r.b if side > 0 else r.hi + r.b
        tg1 = px + side * KT1 * E_; tg2 = px + side * KT2 * E_
        x, why, jx = TL.walk_idx(D, e, side, stop, tg2)
        seg_h, seg_l = D['h'][e:jx + 1], D['l'][e:jx + 1]
        fav = (seg_h.max() - px) if side > 0 else (px - seg_l.min())
        z = min(len(D['sec']), jx + 61); after = D['h'][jx + 1:z] if side > 0 else D['l'][jx + 1:z]
        back = bool(len(after) and ((after.max() >= tg1) if side > 0 else (after.min() <= tg1)))
        net = side * (x - (px + side * T.TICK)) - TS.COST
        f = first.loc[r.ep]; bj = brk_j.get(r.ep)
        rows.append({'win': win, 'td': r.td, 'ep': r.ep, 'ws': int(f.t0) - 19, 't': int(r.t), 'e': e, 'jx': int(jx), 'side': side, 'lo': r.lo, 'hi': r.hi, 'b': r.b,
                     'brk': int(r.brk), 'bj': (None if bj is None or pd.isna(bj) else int(bj)), 'entry': float(px), 'stop': float(stop), 'tg1': float(tg1), 'tg2': float(tg2),
                     'exit': float(x), 'why': why, 'net': float(net), 'risk': float(abs(px - stop)), 'adr': float(E_), 'fav': float(max(fav, 0)),
                     'hit1': bool(fav >= KT1 * E_), 'back': back, 'VIOL': f.VIOL, 'OI_EP': r.OI_EP, 'spos': float(r.POS) * side if pd.notna(r.POS) else np.nan,
                     'mins': (jx - e) + 1})
    return pd.DataFrame(rows)


def ltype(r):
    if r.fav >= 0.5 * KT1 * r.adr: return 'worked'
    return 'fast' if r.mins <= 5 else 'grind'


def main():
    look = {'family': 'tussle_inside_flow_20261211', 'dataWindow': 'row-467 RTH read-side gold trades, CONFIRM 2016-09..2022-12 + DISCOVER 2023-03..2026-12 minus sealed', 'kind': 'EXPLORE', 'tests': 0,
            'label': 'Row 467 chart page set 3: 100 random stopped inside-the-tussle trades (RTH, flow read side, stop past the far edge, gold target) + stop share by trait; display only, no test',
            'script': 'scripts/tape_state/tussle_inside_losers_export.py', 'prereg': 'docs/TUSSLE_INSIDE_FLOW_PREREG_20261211.md', 'claimSlug': 'tussle_inside_flow_20261211'}
    print('look', subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1], flush=True)
    q = quantiles(); A = pd.concat([build(w, q) for w in ('confirm', 'discover')], ignore_index=True); A['stopd'] = A.why == 'STOP'; A['ltype'] = [ltype(r) if r.stopd else None for r in A.itertuples()]
    A['Entry time'] = [('09:30-09:59' if m < 30 else '10:00-11:29' if m < 120 else '11:30-13:59' if m < 270 else '14:00-15:58') for m in (A.e * 60 - T.RTH0) / 60]
    A['Compared with earlier tussles today'] = np.where(A.VIOL.isna(), 'first tussle today', np.where(A.VIOL > 1, 'more violent', 'less violent'))
    A['Tussle length at entry'] = [('20-29 min' if L < 30 else '30-59 min' if L < 60 else '60 min or more') for L in (A.t - A.ws + 1)]
    A['Side'] = np.where(A.side > 0, 'long', 'short')
    A['Where price sat in the tussle'] = np.where(A.spos.isna(), 'unknown', np.where(A.spos > 0.25, 'near our edge', np.where(A.spos < -0.25, 'near the far edge (stop side)', 'middle')))
    q = A.OI_EP.abs().rank(pct=True); A['How hard buyers / sellers hit our way'] = np.where(q < 1 / 3, 'lightly', np.where(q < 2 / 3, 'moderately', 'hard'))
    A['Later broke out'] = np.where(A.brk == A.side, 'our way', np.where(A.brk == -A.side, 'the other way', 'never'))
    st = A[A.stopd]; traits = {}
    for col in ['Entry time', 'Where price sat in the tussle', 'Compared with earlier tussles today', 'Tussle length at entry', 'Side', 'How hard buyers / sellers hit our way', 'Later broke out']:
        traits[col] = [{'v': k, 'n': int(len(g)), 'stop_pct': round(100 * float(g.stopd.mean()), 1), 'net': round(float(g.net.mean()), 2)} for k, g in A.groupby(col)]
    agg = {'n': int(len(A)), 'n_stop': int(len(st)), 'by_window': {w: round(float(g.net.mean()), 2) for w, g in A.groupby('win')}, 'stop_pct': round(100 * float(A.stopd.mean()), 1), 'tgt_pct': round(100 * float((A.why == 'TGT').mean()), 1),
           'avg_net': round(float(A.net.mean()), 2), 'types': {k: round(100 * float((st.ltype == k).mean()), 1) for k in ('fast', 'grind', 'worked')},
           'back_pct': round(100 * float(st.back.mean()), 1), 'hit1_pct': round(100 * float(st.hit1.mean()), 1),
           'broke_ours_pct': round(100 * float((A.brk == A.side).mean()), 1), 'median_risk': round(float(A.risk.median()), 1), 'traits': traits}
    rp = {v['date'] for v in json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', 'replay_picker', 'day_map.json'))).values() if isinstance(v, dict)}
    P = st[~st.td.isin(rp)]; rng = np.random.default_rng(20261213); pick = P.sample(min(100, len(P)), random_state=int(rng.integers(1 << 31))); print('trades', len(A), 'stopped', len(st), 'eligible', len(P), flush=True)
    out = []; oq = A.OI_EP.abs().rank(pct=True)
    for n, r in enumerate(pick.itertuples(), 1):
        bars = CB.bars_for(r.td, int(r.ws), -30, int(r.jx - r.ws) + 21)   # from ticks: the pre-2023 minute store has no volume
        res_m = (int(r.bj - r.ws) if r.bj is not None and not pd.isna(r.bj) and r.bj <= r.jx + 20 else 0)
        out.append({'n': n, 'side': 'long' if r.side > 0 else 'short', 'lo': r.lo, 'hi': r.hi, 'box_m': int(r.t - r.ws + 1), 'res_m': res_m, 'entry_m': int(r.e - r.ws),
                    'exit_m': int(r.jx - r.ws) + 0.5, 'entry': r.entry, 'stop': round(r.stop, 2), 'target': round(r.tg2, 2), 'target1': round(r.tg1, 2), 'exit': round(r.exit, 2),
                    'kind': 'STOP', 'year': r.td[:4], 'bar_open_at_entry': next((b[1] for b in bars if b[0] == int(r.e - r.ws)), None), 'net': round(r.net, 2), 'risk': round(r.risk, 2), 'adr': round(r.adr, 1), 'mins': int(r.mins), 'fav': round(r.fav, 2), 'hit1': r.hit1, 'back': r.back,
                    'viol': ('first tussle today' if pd.isna(r.VIOL) else ('more violent' if r.VIOL > 1 else 'less violent')), 'where': A.loc[r.Index, 'Where price sat in the tussle'],
                    'later': A.loc[r.Index, 'Later broke out'], 'flow_q': round(float(oq[r.Index]), 2), 'touch_clock': TL.clk(r.ws * 60), 'entry_clock': TL.clk(r.e * 60),
                    'exit_clock': TL.clk(r.jx * 60), 'ltype': r.ltype, 'bars': bars, 'bub': CB.bubbles_for(r.td, int(r.ws), bars[0][0], bars[-1][0] + 1) if bars else []})
    json.dump({'agg': agg, 'trades': out}, open(OUTF, 'w'), separators=(',', ':'))
    for n, r in enumerate(pick.itertuples(), 1):   # zoomed-out views (6 h / 24 h), fetched by the page on demand
        CB.write_context(os.path.join(os.path.join(ROOT, 'scratch', 'tape_state', 'trade_examples', 'losers', 'ctx'), f'i{n}.json'), r.td, int(r.ws), int(r.jx - r.ws) + 20)
    print(json.dumps({k: v for k, v in agg.items() if k != 'traits'}), '\n', json.dumps(traits, indent=0)[:2500])


if __name__ == '__main__':
    main()
