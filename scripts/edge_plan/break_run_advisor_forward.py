"""Register row 396 (family break_run_model_20261208, claim break_run_advisor_20261208; plan docs/BREAK_RUN_MODEL_DESIGN_20261208.md section 10).
The PAPER ADVISOR beside break and run: for every paper trade of completed cash sessions from FORWARD_FROM, what the frozen model (break_run_advisor model.json)
said at entry and at each milestone, beside what each fixed plan paid on that trade. No orders. Rebuilt from bars on every run (deterministic).
The trade is break_run_forward's own book and the walk is break_run_advisor.trade_walk (the code that built the history labels; hr-022).
Inputs with no live feed yet are filled with the training median and counted (n_missing): version 1 feeds the NQ-only inputs.
  log   after a close: rebuild the log (prints counts only)
  dry   wiring check on the last sessions BEFORE FORWARD_FROM: counts only, no result printed
  show  counts and the model's calls by kind (no dollars)
  read  at 30 / 60 logged trades: differences between plans and the calls against what happened (break and run's own dollars stay hidden)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_advisor_forward.py log|dry|show|read"""
import datetime
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import break_run_forward as BRF  # noqa: E402     (the paper book, the held-back-safe bar window, completed sessions)
import break_run_advisor as ADV  # noqa: E402     (trade_walk, advise, the input lists)
import globex_break_run as GBR  # noqa: E402
import trade_path_map_factors as TMF  # noqa: E402
import break_run_context_table as BCT  # noqa: E402     (the +1R-close walk: hold / breakeven / bank)
import break_run_move_position as BMP  # noqa: E402     (where in the day's move / the swing / the kind of day the break fired)
import break_run_reach as BRR  # noqa: E402     (longer targets: 6R / 8R / none, look 1079)

FORWARD_FROM, READS = '2026-12-09', (30, 60)
FAMILY, CLAIM, PREREG = 'break_run_model_20261208', 'break_run_advisor_20261208', 'docs/BREAK_RUN_MODEL_DESIGN_20261208.md'
MODEL = os.path.join(BRF.ROOT, 'scratch', 'edge_plan', 'break_run_advisor', 'model.json')
OUT = os.path.join(BRF.ROOT, 'scratch', 'edge_plan', 'break_run_advisor_forward'); LOG_T, LOG_P = os.path.join(OUT, 'trades.parquet'), os.path.join(OUT, 'points.parquet')
NQ_STRUCT = ('bb_rng', 'bb_close_loc', 'touches', 'pre30_range_adr', 'rvol30_clock', 'd_pd_high', 'd_pd_low', 'd_pd_vah', 'd_pd_val', 'd_pd_poc', 'overnight_gap_adr', 'd_vwap_rth')
CTX = os.path.join(BRF.ROOT, 'scratch', 'edge_plan', 'break_run_context_table', 'result.json')   # the history context table (2016-10..2025-05, description): its cuts label each live trade
NQ_POINT = ('minutes_since_entry', 'worst_dd_r', 'pace_r_per_min', 'pullbacks_so_far')


def entry_inputs(B, Z, i0, i1):
    """The entry inputs version 1 can feed from NQ bars alone, one dict per trade; everything else stays missing (filled with the training median by advise)."""
    ns = B.ns.to_numpy(); clk = B.clock.to_numpy(int); S = {}
    try:
        S = TMF.compute_nq_break_and_structure(B, Z, i0, i1)
    except Exception as e:                                           # the structure tags are optional: a failure is counted as missing inputs, never hidden
        print('NOTE: the NQ structure tags could not be built (%s: %s); they are logged as missing' % (type(e).__name__, str(e)[:120]))
    dc = B.groupby('trade_date').close.last(); dc.index = pd.to_datetime(dc.index); td = pd.to_datetime(Z.trade_date).values; pos = dc.index.searchsorted(td)
    prev = np.where(pos >= 1, dc.to_numpy()[np.clip(pos - 1, 0, None)], np.nan); side = Z.side.to_numpy(int)
    edge = np.where(side == 1, Z.H.to_numpy(float), Z.L.to_numpy(float)); out = []
    for n in range(len(Z)):
        d = pd.Timestamp(td[n]); m = int(clk[i0[n]]) - 1                # clock = the minute of the bar's close
        x = dict(cell=str(Z.cell.iloc[n]), side=float(side[n]), entry_min_et=float(m), min_to_close=float(960 - m), adr=float(Z.adr.iloc[n]),
                 d_over_adr=float(4.0 * Z.risk.iloc[n] / Z.adr.iloc[n]), edge_vs_pclose_adr=float(side[n] * (edge[n] - prev[n]) / Z.adr.iloc[n]), month=float(d.month), weekday=float(d.dayofweek))
        for k in NQ_STRUCT:
            if k in S and np.isfinite(S[k][n]):
                x[k] = float(S[k][n])
        out.append({k: v for k, v in x.items() if k in ADV.ALL_ENTRY_INPUTS})
    return out


def build(first_day, last_day=None):
    model = json.load(open(MODEL)); ctx = json.load(open(CTX))['market_entry']; mpc = json.load(open(os.path.join(BMP.OUT, 'result.json')))['cuts']
    B = BRF.OHF.load_window(BRF.SYM, BRF.HIST_FROM, pd.Timestamp(datetime.date.today())); assert B is not None, 'no bars'
    through = pd.Timestamp(B.trade_date.max()).date().isoformat(); _, Z, _, _, _ = BRF.OYC.book(B); td = pd.to_datetime(Z.trade_date)
    keep = (td >= pd.Timestamp(first_day)) & td.isin(BRF.completed(B)) & np.isfinite(Z.gross.to_numpy(float))
    if last_day is not None:
        keep &= td <= pd.Timestamp(last_day)
    Z = Z[keep].sort_values('ns').reset_index(drop=True); T, P = [], []
    if not len(Z):
        return pd.DataFrame(), pd.DataFrame(), through
    ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close'))
    i0 = np.searchsorted(ns, Z.ns.to_numpy()) + 1; i1 = np.searchsorted(ns, Z.end_ns.to_numpy()) + 1; X = entry_inputs(B, Z, i0, i1)
    MP = BMP.readings(B, Z[['ns', 'trade_date', 'side', 'entry']], BMP.adr20_table(B))
    for n, z in enumerate(Z.itertuples(index=False)):
        side, e = int(z.side), float(z.entry)
        D = abs((z.H if z.d == 1 else z.L) - e); tg, stp = GBR.grid(e + side * D, side == 1), GBR.grid(e - side * GBR.F * D, side != 1)
        W = ADV.trade_walk(ns, o, h, l, c, int(i0[n]), int(i1[n]), side, e, stp, tg, float(z.adr))
        p0 = W['plans']['P0']; assert p0['code'] == int(z.code) and abs(p0['gross'] - float(z.gross)) < 1e-9, f'{z.trade_date} {z.cell}: the walk does not reproduce the paper book'
        hb, be, bk, trig = BCT.walk(o, h, l, c, int(i0[n]), int(i1[n]), side, e, stp, tg); assert abs(hb - float(z.gross)) < 1e-9, 'the +1R walk does not reproduce the paper book'
        a = ADV.advise(model, X[n]); tid = f"{pd.Timestamp(z.trade_date).date()}_{z.cell}"
        T.append(dict(trade=tid, trade_date=pd.Timestamp(z.trade_date), cell=z.cell, side=side, d_over_adr=X[n]['d_over_adr'], pre30_range_adr=X[n].get('pre30_range_adr', np.nan), entry_call=a['call'], entry_plan=a['plan'],
                      pred_p0=a['pred_p0'], pred_p1_diff=a['pred_p1_diff'], pred_p2_diff=a['pred_p2_diff'], n_missing=a['n_missing'], n_inputs=len(ADV.ALL_ENTRY_INPUTS),
                      usd_p0=p0['usd'], usd_p1=W['plans']['P1']['usd'], usd_p2=W['plans']['P2']['usd'], **context_tags(ctx, X[n], side, z.cell), **move_tags(MP.iloc[n], mpc),
                      closed_1r=bool(trig), usd_be_at_1r_close=float(BRF_usd(be, z.adr)), usd_bank_at_1r_close=float(BRF_usd(bk, z.adr)),
                      **{f'usd_target_{nm}': BRR.usd_at(o, h, l, c, int(i0[n]), int(i1[n]), side, e, stp, float(z.adr), rt, D / 4.0) for nm, rt in (('6r', 6.0), ('8r', 8.0), ('none', 1e6))}))
        for q in W['points']:
            b = ADV.advise(model, X[n], {k: q[k] for k in NQ_POINT}, q['pt_type'])
            P.append(dict(trade=tid, trade_date=pd.Timestamp(z.trade_date), pt_type=q['pt_type'], mfe_r_at_pt=q['mfe_r_at_pt'], minutes=q['minutes_since_entry'], call=b['call'], p_hold_beats_exit=b['p_hold_beats_exit'],
                          p_ends_loser=b['p_ends_loser'], p_target_first=b['p_target_first'], pred_exit_diff=b['pred_exit_diff'], pred_be_diff=b['pred_be_diff'], pred_prev_diff=b['pred_prev_diff'], n_missing=b['n_missing'],
                          usd_hold=q['usd_hold'], usd_exit=q['usd_exit'], usd_be=q['usd_tighten_be'], usd_prev=q['usd_tighten_prev']))
    return pd.DataFrame(T), pd.DataFrame(P), through


def BRF_usd(g, adr):
    return ADV.BRM._to_usd(g, adr)


def third_of(v, cuts, names):
    return 'na' if v is None or not np.isfinite(v) else (names[0] if v <= cuts[0] else names[1] if v <= cuts[1] else names[2])


def context_tags(ctx, x, side, cell):
    """Each live trade's context in the history table's own buckets (cuts frozen from 2016-10..2025-05), and what history showed there at a +1R close (breakeven minus hold,
    dollars a trade, day-blocked 90 % range). Labels to accumulate and compare as trades arrive; never a verdict on their own."""
    out = {}
    for key, col, names in (('run_up', 'pre30_range_adr', ('quiet', 'middle', 'big')), ('clock', 'entry_min_et', ('early', 'mid', 'late')), ('target_size', 'd_over_adr', ('near', 'middle', 'far')),
                            ('touches', 'touches', ('few', 'middle', 'many'))):
        b = third_of(x.get(col, np.nan), ctx[key]['cuts'], names); out[f'ctx_{key}'] = b
        out[f'hist_be_minus_hold_{key}'] = json.dumps(ctx[key][b]['be_minus_hold']) if b != 'na' else None
    out['ctx_side'] = 'long' if side == 1 else 'short'; out['ctx_range'] = 'overnight' if cell == 'ON_BO' else 'first_hour'
    return out


def move_tags(r, cuts):
    """Where the break sat in its move (look 1076's buckets): the day's move so far / ADR20 in quarters, the swing so far against a typical swing (book quartiles), the kind of day."""
    dm, sw, dt = float(r.day_move), float(r.swing_ratio), float(r.day_type)
    return dict(day_move_adr=dm, swing_ratio=sw, day_type_ratio=dt, ctx_day_move='na' if not np.isfinite(dm) else ['0-25%', '25-50%', '50-75%', '75%+'][int(np.searchsorted([.25, .5, .75], dm, side='left'))],
                ctx_swing='na' if not np.isfinite(sw) else ['1st quarter', '2nd', '3rd', '4th'][int(np.searchsorted(cuts['swing_ratio'], sw, side='left'))],
                ctx_day_type='na' if not np.isfinite(dt) else ['quiet', 'normal', 'wild'][int(np.searchsorted(cuts['day_type'], dt, side='left'))])


def counts(T, P, through, since):
    return dict(bars_through=through, since=since, trades=int(len(T)), points=int(len(P)), entry_calls=T.entry_call.value_counts().to_dict() if len(T) else {}, entry_plans=T.entry_plan.value_counts().to_dict() if len(T) else {},
                point_calls=P.call.value_counts().to_dict() if len(P) else {}, inputs_missing_median=float(T.n_missing.median()) if len(T) else None, inputs_total=int(T.n_inputs.iloc[0]) if len(T) else None,
                next_read=next((r for r in READS if len(T) < r), None), run_up=T.ctx_run_up.value_counts().to_dict() if len(T) and 'ctx_run_up' in T else {},
                closed_1r=int(T.closed_1r.sum()) if len(T) and 'closed_1r' in T else 0)


def log():
    os.makedirs(OUT, exist_ok=True); T, P, through = build(FORWARD_FROM); T.to_parquet(LOG_T); P.to_parquet(LOG_P)
    print(json.dumps(counts(T, P, through, FORWARD_FROM)))


def dry(last_n=4):
    T, P, through = build('2026-11-20', (pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=1)).date().isoformat())
    d = sorted(pd.to_datetime(T.trade_date).unique())[-last_n:]; T = T[pd.to_datetime(T.trade_date).isin(d)]; P = P[pd.to_datetime(P.trade_date).isin(d)]
    k = counts(T, P, through, 'dry'); k.update(sessions_checked=len(d), walk_reproduces_the_paper_book=True, odds_between_0_and_1=bool(P[['p_hold_beats_exit', 'p_ends_loser', 'p_target_first']].apply(lambda s: s.between(0, 1).all()).all()) if len(P) else None,
                                                predictions_finite=bool(np.isfinite(T[['pred_p0', 'pred_p1_diff', 'pred_p2_diff']].to_numpy()).all()))
    print(json.dumps(k))


def show():
    assert os.path.exists(LOG_T), 'no log yet: run the log stage after a close'
    T, P = pd.read_parquet(LOG_T), pd.read_parquet(LOG_P); print(json.dumps(counts(T, P, 'saved log', FORWARD_FROM)))


def read():
    assert os.path.exists(LOG_T), 'no log yet'; T, P = pd.read_parquet(LOG_T), pd.read_parquet(LOG_P)
    if len(T) < READS[0]:
        sys.exit(f'refused: {len(T)} trades logged; the first read is at {READS[0]}')
    mk = os.path.join(OUT, f'look_read_{max(r for r in READS if len(T) >= r)}.txt')
    if not os.path.exists(mk):
        import subprocess
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ, the paper advisor log, {len(T)} trades', kind='FORWARD', tests=0, script='scripts/edge_plan/break_run_advisor_forward.py',
                                                                                 prereg=PREREG, claimSlug=CLAIM, ref=f'register row 396 read at {len(T)}', label='row 396: the paper advisor read (differences between plans, calls against outcomes); description', notes={}))],
                           cwd=BRF.ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'the look was not logged: nothing is read'; lk = json.loads(r.stdout.strip().splitlines()[-1])['id']; open(mk, 'w').write(str(lk))
    print(f'{len(T)} trades | differences against today\'s rule, dollars a trade: 1R target {(T.usd_p1 - T.usd_p0).mean():+.1f}, 2R target {(T.usd_p2 - T.usd_p0).mean():+.1f}')
    for pt, G in P.groupby('pt_type'):
        print(f"  at {pt:5s} n {len(G):3d}: bank - hold {(G.usd_exit - G.usd_hold).mean():+.1f}, breakeven - hold {(G.usd_be - G.usd_hold).mean():+.1f} | hold beat banking {((G.usd_hold > G.usd_exit).mean()):.0%} (model said {G.p_hold_beats_exit.mean():.0%}) | "
              f"ended a loser {((G.usd_hold < 0).mean()):.0%} (model said {G.p_ends_loser.mean():.0%}) | calls {G.call.value_counts().to_dict()}")
        for call, H in G[G.call != 'hold'].groupby('call'):
            col = {'bank': 'usd_exit', 'breakeven': 'usd_be', 'trail': 'usd_prev'}[call]; print(f"      when it said {call} (n {len(H)}): that choice minus holding {(H[col] - H.usd_hold).mean():+.1f}")


if __name__ == '__main__':
    {'log': log, 'dry': dry, 'show': show, 'read': read}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
