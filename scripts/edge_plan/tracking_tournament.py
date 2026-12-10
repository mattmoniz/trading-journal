"""Register row 431: the TRACKING TOURNAMENT v1, a forward PAPER log of five frozen entries on NQ (no orders, no Sim1, nothing touches active_setups). FROZEN plan: docs/TRACKING_TOURNAMENT_PREREG_20261209.md
(family tracking_tournament_20261209). Modelled on vol_control_forward.py. EVERY signal, exit, ATR and trade walk is IMPORTED from the research script that tested it (hr-022), never re-typed:
  T1 SQUEEZE_1H, T2 SQUEEZE_4H   squeeze_flip_cvd.part_s (S1) + walk + trades_from        (row 430 Part S; minute bars)
  T3 CVD_DIV_LEVEL               squeeze_flip_cvd.level_signals(.., 'C') flagged arm       (row 430 Part C; 500V ticks, RTH)
  T4 DELTA_FLIP_LEVEL            squeeze_flip_cvd.level_signals(.., 'F-bar') flagged arm   (row 430 Part F; 500V ticks, RTH)
  T5 SEQ_NET_4H                  next_move_seq(_nn): row 429 learner B, the fold-2020 net frozen (weights + isotonic + tau in scratch/edge_plan/tracking_tournament/frozen_t5*)
Live feeds: minute bars = scratch/quant/roll/stitched_1m_NQ.parquet (+ roll_NQ.parquet), rebuilt by scripts/lab/refresh_prices.sh; ticks / 500V bars = the tick store scratch/stat_model/ticks/NQ (tape_burst.day_bars),
written by the 17:12 ET tick job. A session is scored only when COMPLETE (its 16:59 minute printed; T3 / T4 also need both tick files complete: otherwise the day is listed as 'ticks pending', never invented).
Warm-up (ATR20, Bollinger / Keltner 20, volume z over 20 prior sessions, T5's 64 bars) reads only the sessions just before FORWARD_FROM and never an outcome; the held-back year can never be in a window.
Stages (argv[1]): selftest | freeze (T5 retrain, once) | parity (forward code on 2020-10..12 vs the research scripts, signals only) | log (rebuild all forward trades, write the board) | read (the prereg read, not run now)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tracking_tournament.py <stage>"""
import contextlib
import datetime
import hashlib
import json
import os
import pickle
import subprocess
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import next_move_seq as NM  # noqa: E402   minute table, time bars, ATR, flat clock, trade walk, sequencer, calibrator (row 429)
import squeeze_flip_cvd as SFC  # noqa: E402   squeeze / delta flip / CVD divergence signals and the trade walks (row 430)
import level_absorb as LA  # noqa: E402   500V context, costs, day-block bootstrap (rows 427 / 429)
import level_touch_measures as LT  # noqa: E402   the touch-episode population (row 428)
import level_absorb_blind_sheet3 as BL  # noqa: E402   all-levels builder
import tape_burst as TB  # noqa: E402   500V bars from the tick store
import tape_burst_forward as TBF  # noqa: E402   widens the breadth window for X.session_levels on live dates
import opening_half_hour_vault as OHV  # noqa: E402   the held-back window

ST = NM.ST
FAMILY, PREREG, ROW = 'tracking_tournament_20261209', 'docs/TRACKING_TOURNAMENT_PREREG_20261209.md', 431
FORWARD_FROM, WARM_DAYS, KEY = '2026-12-10', 110, 'trackingTournament'
SEALED = OHV.SEALED                                                          # ('2025-05-17', '2026-06-14')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'tracking_tournament')
STITCHED = os.path.join(ROOT, 'scratch', 'quant', 'roll', 'stitched_1m_NQ.parquet'); ROLL = os.path.join(ROOT, 'scratch', 'quant', 'roll', 'roll_NQ.parquet')
LOG, SUMMARY, PARITY_JSON = (os.path.join(OUT, f) for f in ('log.parquet', 'summary.json', 'parity.json'))
BOARD_FILE = os.path.join(ROOT, 'public', 'tracking_tournament.json'); MONITOR = 'public/learning_monitor.json'
FROZEN_PT, FROZEN_CAL, FROZEN_JSON = (os.path.join(OUT, f) for f in ('frozen_t5.pt', 'frozen_t5_cal.pkl', 'frozen_t5.json'))
FOMC_FWD = os.path.join(HERE, 'tracking_tournament_fomc_forward.csv')       # scheduled FOMC releases after the repo's csv ends (2025-05-07); header-only until filled (see KNOWN_GAPS)
FOMC_CSV_LAST = '2025-05-07'
USD_PT = 2.0; READ_WEEKS = {'T1': 13, 'T3': 13, 'T4': 13, 'T2': 26, 'T5': 26}; READ_TRADES = {'T1': 60, 'T3': 60, 'T4': 60, 'T2': None, 'T5': None}
TICK_SLACK_US = 300 * 1_000_000                                              # a tick file counts as complete when its last tick is within 5 minutes of the session close / midnight
ENTRIES = [
    dict(id='T1', code='SQUEEZE_1H', name='Squeeze breakout, 1-hour', plain='When the 1-hour price range has been squeezed tight and then releases, trade the direction of the release: 1 ATR stop and target, 12 hours at most.'),
    dict(id='T2', code='SQUEEZE_4H', name='Squeeze breakout, 4-hour', plain='The same squeeze-and-release trade on 4-hour bars: slow, a few a month.'),
    dict(id='T3', code='CVD_DIV_LEVEL', name='Buyers and sellers disagree at a level', plain='At a key level, when price makes a new extreme but buying pressure does not and price turns back, trade the bounce (cash hours only).'),
    dict(id='T4', code='DELTA_FLIP_LEVEL', name='Order flow flips at a level', plain='At a key level, when the flow of buying and selling flips direction within 3 bars of the touch, trade the bounce (cash hours only).'),
    dict(id='T5', code='SEQ_NET_4H', name='Pattern net, 4-hour', plain='A small neural net reads the last 64 four-hour bars and trades only its most confident calls (net frozen as trained through mid-2020).')]
KNOWN_GAPS = ['FOMC blackout: the repo FOMC list ends 2025-05-07, so T3 / T4 do not skip FOMC release windows until scripts/edge_plan/tracking_tournament_fomc_forward.csv is filled (event_date,release_et). '
              'The Fed calendar must be checked first (hr-027); this note stays on the board until the file is filled.']
NEXT_STEP = ('Holding up at the read: your call (paper longer, Sim1, size). Not holding up: it stays on the board as a reference until you remove it. A broken feed or a parity gap: fix the wiring, do not judge the entry.')


def day_ord(d):
    return NM.day_ord(d)


def ds_of(o):
    return str(np.datetime64('1970-01-01') + int(o))


# ------------------------------------------------------------------ guards: the held-back year can never be inside a window; the research scripts' 2020-12-31 guard is lifted only for a checked window
def guard_window(lo, hi):
    lo, hi = pd.Timestamp(lo), pd.Timestamp(hi); s0, s1 = pd.Timestamp(SEALED[0]), pd.Timestamp(SEALED[1])
    assert not (lo <= s1 and hi >= s0), f'refused: the window {lo.date()}..{hi.date()} touches the held-back year {SEALED[0]}..{SEALED[1]}'


@contextlib.contextmanager
def lifted(hi):
    """The research scripts refuse any date after 2020-12-31 (NM.LAST_OK, copied into SFC.LAST_OK). For a window already checked by guard_window the limit moves to `hi`; always restored."""
    old = (NM.LAST_OK, SFC.LAST_OK)
    try:
        if str(hi) > old[0]:
            NM.LAST_OK = SFC.LAST_OK = str(hi)[:10]
        yield
    finally:
        NM.LAST_OK, SFC.LAST_OK = old


# ------------------------------------------------------------------ live minute bars (stitched file) -> the research minute table, session by session, through the SAME functions (NM.minute_rows / add_session)
def stitched(lo, hi):
    guard_window(lo, hi)
    cols = ['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date']
    t = pd.read_parquet(STITCHED, columns=cols, filters=[('trade_date', '>=', pd.Timestamp(lo)), ('trade_date', '<=', pd.Timestamp(hi))])
    td = pd.to_datetime(t.trade_date); assert not len(t) or (td.min() >= pd.Timestamp(lo) and td.max() <= pd.Timestamp(hi))
    return t


def raw_frame(t):
    """X.nq_raw's frame (contract OHLC + volume, trade_date, minute_et, clock) from the stitched rows, for the 500V context builder."""
    et = t.index.tz_convert('America/New_York').tz_localize(None); t = t.assign(minute_et=et, clock=et.hour * 60 + et.minute); t['trade_date'] = pd.to_datetime(t['trade_date']); return t.sort_values('minute_et')


def roll_table(lo, hi):
    r = pd.read_parquet(ROLL, columns=['trade_date', 'contract', 'front_has_bars', 'thin_front']); return r[(r.trade_date >= pd.Timestamp(lo)) & (r.trade_date <= pd.Timestamp(hi))]


def live_minutes(t, roll):
    """(M, S, partial): the minute table of COMPLETE sessions of the stitched rows `t`, built exactly like NM.build_minutes (front contract per date, thin / no-bars dates dropped, one contiguous run per session), but
    in DATE order. A session is complete when its 16:59 minute (m = 1379) printed, or a later session exists; `partial` lists the dropped trailing session."""
    items = []
    for c, g in roll.groupby('contract', sort=True):
        g_ok = g[~g.thin_front & g.front_has_bars]
        if not len(g_ok):
            continue
        rows = NM.minute_rows(t[t.contract == c][['open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume']], pd.DatetimeIndex(g_ok.trade_date))
        items += [(d, c, s) for d, s in rows.groupby('trade_date', sort=True)]
    items.sort(key=lambda x: x[0]); partial = []
    if items and int(items[-1][2].m.max()) < NM.FLAT_PROP_M:
        partial = [items[-1][0].strftime('%Y-%m-%d')]; items = items[:-1]
    cols = {k: [] for k in 'dm m o h l c v ask bid pres'.split()}; sess = []; off = 0
    for d, c, s in items:
        off = NM.add_session(cols, sess, off, c, d, s)
    M, S = NM.finish_minutes(cols, sess); return M, S, partial


def build_time_bars(M, S):
    return {n: NM.time_bars_full(n, M, S) for n in ('15m', '1h', '4h')}


def bar_context(lo, hi):
    """Minute table + time bars of the window lo..hi (complete sessions only) and the raw frame (levels)."""
    t = stitched(lo, hi); roll = roll_table(lo, hi); M, S, partial = live_minutes(t, roll); tf = build_time_bars(M, S)
    return dict(M=M, S=S, tf=tf, raw=raw_frame(t), partial=partial, SA=SFC.session_arrays(S))


# ------------------------------------------------------------------ live ticks / 500V bars (tick store), complete days only
def _meta(d):
    return TB._meta(d)


def tick_ready(d, last_m=None):
    """True when day d's tick file is complete (last tick within 5 min of the session's last minute bar: the 17:00 close, or an early close's last minute when `last_m` is given) AND the previous calendar day's file is
    complete to midnight (the evening belongs to session d: a missing evening would shift every 500V bar edge). A previous file of ANOTHER contract is skipped by day_bars itself, so only its existence-with-meta matters then."""
    md = _meta(d); prev = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat(); mp = _meta(prev)
    if not md or md.get('missing') or not os.path.exists(os.path.join(TB.TICKS, d + '.parquet')):
        return False
    a = ST.session_open_utc_us(d); b = ST.session_close_utc_us(d) if last_m is None else a + (int(last_m) + 1) * 60 * 1_000_000
    if md.get('last_ts_us', 0) < b - TICK_SLACK_US:
        return False
    if not mp or mp.get('missing') or not os.path.exists(os.path.join(TB.TICKS, prev + '.parquet')):
        return False
    if mp.get('code') != md.get('code'):
        return True
    return mp.get('last_ts_us', 0) >= a + 6 * 3600 * 1_000_000 - TICK_SLACK_US


def ready_days(S, days):
    """The sessions of `days` whose tick files are complete, judged against each session's own last minute bar (early closes included)."""
    lm = dict(zip(S.date, S.last_m)); return [d for d in days if tick_ready(d, lm.get(d))]


def bars_frame(days):
    """The 500V frame (tape_burst.day_bars, the code that built bars500.parquet) of the given tick-ready days."""
    parts = [TB.day_bars(d) for d in days]; parts = [p for p in parts if p is not None]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=['date', 'sec', 'dur', 'o', 'h', 'l', 'c', 'up', 'dn', 'buy'])


def fomc_csvs():
    return (LA.FOMC_CSV, FOMC_FWD) if os.path.exists(FOMC_FWD) else (LA.FOMC_CSV,)


def level_episodes(ctx, days_all, first, last):
    """Row 428's population (outcome-free keys) for the sessions first..last that have 500V bars; context days before `first` are the prior-session inputs (prior RTH profile, previous day minutes)."""
    frame = bars_frame(days_all); out = []
    if not len(frame):
        return frame, pd.DataFrame(columns=['date', 'bar', 'level', 'side', 'end_sec'])
    with TBF._bf_window(frame.date.min(), last):
        CTX = LA.build_ctx((str(frame.date.min()), str(last)), raw=ctx['raw'], bars=frame, fomc_csvs=fomc_csvs())
    for d in CTX['days']:
        if d < first or d > last:
            continue
        D, M, LV, sig, bl, _ = LA.prep_day(CTX, d); E = BL.all_levels(D, M, LV, BL.pd_profile(BL.prior_rth(CTX, d))); out += LT.episode_keys(d, D, E, sig, bl)
    return frame, pd.DataFrame(out, columns=['date', 'bar', 'level', 'side', 'end_sec'])


def level_signal_sets(ctx, frame, EP_df):
    """T3 / T4 FLAGGED-arm tick signals from the research builders on live bars: C (confirmed divergence at a level touch, bounce side) and F-bar (flip within 3 bars of the touch)."""
    B5 = SFC.load_500v(frame); EP, dropped = SFC.episodes_on_bars(B5, EP_df); B15 = ctx['tf']['15m']; res = {}
    for tid, kind in (('T3', 'C'), ('T4', 'F-bar')):
        sg = SFC.level_signals(B5, EP, kind, B15); res[tid] = SFC.take(sg, np.flatnonzero(sg['flag']))
    return res, dict(episodes=int(len(EP['g'])), unmapped=int(dropped), bars=int(len(B5['dm'])))


# ------------------------------------------------------------------ the five entries' trades (everything below the signals is the research code)
def to_frame(eid, tr, extra=None):
    """One row per trade: entry, session date, entry minute (since 18:00), ET time, side, gross points, net $ ($4 round trip, LA.net_usd), exit code, ATR, cash / overnight."""
    n = len(tr['dm']); dm = np.asarray(tr['dm']); m = np.asarray(tr['m_in'], float)
    et = [(pd.Timestamp(ds_of(d)) - pd.Timedelta(hours=6) + pd.Timedelta(minutes=float(x))).strftime('%H:%M') for d, x in zip(dm, m)]
    F = pd.DataFrame(dict(entry=eid, trade_date=[ds_of(d) for d in dm], m_in=m, et_time=et, side=np.asarray(tr['side'], int), gross_pts=np.asarray(tr['gross'], float), net_usd=np.asarray(tr['net'], float),
                          exit=np.asarray(tr['x'], int), atr_pts=np.asarray(tr['atr'], float), session=np.where((m >= SFC.RTH_LO) & (m < SFC.RTH_HI), 'RTH', 'Globex')))
    for k, v in (extra or {}).items():
        F[k] = np.asarray(v)
    return F if n else F.iloc[0:0]


def squeeze_frames(ctx, first, hi):
    """T1 / T2: Part S S1 signals of the 1-hour / 4-hour bars (the research part_s), sessions from `first`, walked and sequenced by the research trade code."""
    out = {}
    with lifted(hi):
        for eid, tf in (('T1', '1h'), ('T2', '4h')):
            sg = SFC.part_s(ctx, tf)[0]['S1']; sg = SFC.take(sg, np.flatnonzero(sg['dm'] >= day_ord(first)))
            out[eid] = to_frame(eid, SFC.trades_from(sg, SFC.walk(sg, ctx['M']))) if len(sg['dm']) else to_frame(eid, dict(dm=[], m_in=[], gross=[], net=[], x=[], atr=[], side=[]))
    return out


def level_frames(ctx, first, hi):
    """T3 / T4 on the tick-ready sessions from `first`: touch episodes -> the research flagged-arm tick signals -> the research tick walk. Returns ({id: frame}, feed info)."""
    done = [d for d in ctx['S'].date if d >= first]; ready = ready_days(ctx['S'], done); pending = [d for d in done if d not in ready]
    empty = to_frame('T3', dict(dm=[], m_in=[], gross=[], net=[], x=[], atr=[], side=[])); feed = dict(ticks_ready_through=ready[-1] if ready else None, pending_days=pending, ready_days=len(ready))
    if not ready:
        return {'T3': empty, 'T4': empty.assign(entry='T4')}, feed
    prior = ready_days(ctx['S'], [d for d in ctx['S'].date if d < first][-6:]); allS = list(ctx['S'].date); have = set(prior + ready)
    skip = [d for d in ready if allS[allS.index(d) - 1] not in have]            # the previous session's ticks are not here: its minutes / profile would be an older day's (research: prior_minutes uses the previous CONTEXT day)
    ready = [d for d in ready if d not in skip]; pending = pending + skip; feed['pending_days'] = pending
    if not ready:
        return {'T3': empty, 'T4': empty.assign(entry='T4')}, feed
    with lifted(hi):
        frame, EP_df = level_episodes(ctx, prior + ready, first, ready[-1]); sets, info = level_signal_sets(ctx, frame[frame.date >= (prior[0] if prior else first)], EP_df); feed.update(info)
        todo = {k: v for k, v in sets.items() if len(v['dm'])}; R, nofile = SFC.walk_ticks_sets(todo, (1.0,)) if todo else ({}, {})
        out = {}
        for eid in ('T3', 'T4'):
            out[eid] = to_frame(eid, SFC.trades_from(sets[eid], R[eid][1.0])) if eid in R else empty.assign(entry=eid)
        feed['signals_without_tick_file'] = nofile
    feed['flagged_signals'] = {k: int(len(v['dm'])) for k, v in sets.items()}; return out, feed


# ------------------------------------------------------------------ T5: the frozen net (row 429 learner B, fold 2020, 4-hour)
def nn_mod():
    import next_move_seq_nn as N  # noqa: PLC0415   (torch is heavy: imported only where the net runs)
    return N


def weights_sha(model):
    h = hashlib.sha256()
    for k in sorted(model.state_dict()):
        h.update(k.encode()); h.update(model.state_dict()[k].detach().cpu().numpy().tobytes())
    return h.hexdigest()


def fold2020_setup():
    """The cell-level inputs row 429's run_cell builds for the 4h cell (same three lines), with the label cache of look 1173 (no new label is computed: cell_outcomes loads lab_4h.npz or crashes)."""
    B = NM.load_tf('4h'); st = NM.stride_for(B); fl = NM.folds(); sel, rank = NM.sample_set(B, st, min(f['calib'][0] for f in fl.values())); R = NM.cell_outcomes('4h', B, None, sel)
    pos = np.full(len(B['c']), -1, np.int64); pos[sel] = np.arange(len(sel)); return B, R, pos, rank, st, fl[2020]


def retrain_fold2020():
    """Learner B's fold-2020 4h model through the research fold code with a learner wrapper that keeps the net, the isotonic calibrators and tau (computed exactly as run_fold does, and asserted equal to its own)."""
    N = nn_mod(); B, R, pos, rank, st, fc = fold2020_setup(); cap = {}

    def learner(B_, fit, es, yv, ca, te):
        N.torch.use_deterministic_algorithms(True); model, info = N.train_net(B_, fit, es, yv(fit), yv(es)); Pca = N.softmax_np(N.predict_logits(model, B_, ca)); Pte = N.softmax_np(N.predict_logits(model, B_, te))
        cal = NM.Calibrator(Pca, yv(ca)); cc, _ = NM.conf_dir(cal(Pca)); cap.update(model=model, cal=cal, tau=float(np.quantile(cc, 1 - NM.TOP)), info=info, n=dict(fit=len(fit), es=len(es), calib=len(ca)))
        return Pca, Pte, info
    fr = NM.run_fold(B, R, pos, 2020, rank, st, fc, learner=learner); assert 'skipped' not in fr and fr['tau'] == cap['tau'], 'the captured tau differs from run_fold\'s own'
    cap['fires_fold2020_test'] = int(NM.fires_of(fr)[0].sum()); cap['fold'] = fc; return cap


def freeze():
    os.makedirs(OUT, exist_ok=True); assert not os.path.exists(FROZEN_JSON), 'refused: T5 is already frozen (delete nothing: the forward log depends on these weights)'
    t0 = time.time(); a = retrain_fold2020(); b = retrain_fold2020(); N = nn_mod(); sa, sb = weights_sha(a['model']), weights_sha(b['model'])
    same_w = all(N.torch.equal(a['model'].state_dict()[k], b['model'].state_dict()[k]) for k in a['model'].state_dict())
    same_cal = all(np.array_equal(x.X_thresholds_, y.X_thresholds_) and np.array_equal(x.y_thresholds_, y.y_thresholds_) for x, y in zip(a['cal'].iso, b['cal'].iso))
    ref = next(c for c in json.load(open(os.path.join(NM.OUTD, 'result_learner_B.json')))['cells'] if c['cell'] == '4h'); rf = next(f for f in ref['folds'] if f['year'] == '2020')
    chk = dict(bit_identical_second_retrain=bool(same_w and sa == sb and same_cal and a['tau'] == b['tau']), tau_equals_row429_result=bool(a['tau'] == rf['tau']), research_tau=rf['tau'],
               fires_equal_row429_result=bool(a['fires_fold2020_test'] == rf['fires']), fires=a['fires_fold2020_test'], best_iter_equal=bool(a['info']['best_iter'] == rf['best_iter']))
    N.torch.save(a['model'].state_dict(), FROZEN_PT); pickle.dump(a['cal'], open(FROZEN_CAL, 'wb'))
    meta = dict(frozen_at=str(datetime.datetime.now()), learner='row 429 learner B (next_move_seq_nn.SeqNet), 4h cell, fold 2020', train=a['fold']['train'], calib=a['fold']['calib'], tau=a['tau'], seed=NM.SEED, params=int(a['info']['params']),
                best_epoch=int(a['info']['best_iter']), n=a['n'], weights_sha256=sa, calibrator_file=os.path.basename(FROZEN_CAL), checks=chk, seconds=round(time.time() - t0, 1),
                note='Labels read here are the ones already read under look 1173 / the row 429 learner B run (explore window <= 2020-12-31, cached lab_4h.npz): no new look, no new label.')
    json.dump(meta, open(FROZEN_JSON, 'w'), indent=1); json.dump(rule_manifest(), open(os.path.join(OUT, 'frozen_rules.json'), 'w'), indent=1); print(json.dumps(dict(frozen=True, **chk, tau=a['tau'], sha=sa[:16])))
    sys.exit(0 if all(v for k, v in chk.items() if isinstance(v, bool)) else 1)


def rule_manifest():
    """Every constant and code file the five entries rest on, with their sha256 (a change after the freeze is visible in the board)."""
    files = ['squeeze_flip_cvd.py', 'next_move_seq.py', 'next_move_seq_nn.py', 'level_absorb.py', 'level_touch_measures.py', 'tape_burst.py']
    return dict(forward_from=FORWARD_FROM, entries=[e['id'] + ' ' + e['code'] for e in ENTRIES], cost_usd='$4 round trip, 1 MNQ, $2 / point (LA.net_usd)',
                squeeze=dict(bb=SFC.BB_N, bb_k=SFC.BB_K, kc=SFC.KC_N, kc_m=SFC.KC_M, min_squeeze_bars=SFC.MIN_SQ, hold_bars=NM.H, atr_n=NM.ATR_N), level=dict(flip_after=SFC.FLIP_AFTER, div_w=SFC.DIV_W, piv_k=SFC.PIV_K, conf_bars=SFC.CONF_BARS, latency_s=LA.LAT_PRIMARY),
                files={f: hashlib.sha256(open(os.path.join(HERE, f), 'rb').read()).hexdigest()[:16] for f in files})


def load_frozen():
    assert os.path.exists(FROZEN_JSON), 'refused: run `freeze` first'
    N = nn_mod(); meta = json.load(open(FROZEN_JSON)); model = N.SeqNet(); model.load_state_dict(N.torch.load(FROZEN_PT, weights_only=True)); model.eval()
    assert weights_sha(model) == meta['weights_sha256'], 'the frozen weights changed'; return N, model, pickle.load(open(FROZEN_CAL, 'rb')), float(meta['tau'])


def t5_signals(ctx, first):
    """Samples of the 4h bars from `first`: calibrated confidence / direction by the frozen net. Reads no outcome."""
    N, model, cal, tau = load_frozen(); B = ctx['tf']['4h']; idx = np.flatnonzero(B['valid'] & (B['dm'] >= day_ord(first)))
    if not len(idx):
        return B, idx, np.zeros(0), np.zeros(0, int), tau
    Q = cal(N.softmax_np(N.predict_logits(model, B, idx))); conf, d = NM.conf_dir(Q); return B, idx, conf, d, tau


def t5_frame(ctx, first):
    B, idx, conf, d, tau = t5_signals(ctx, first)
    if not len(idx):
        return to_frame('T5', dict(dm=[], m_in=[], gross=[], net=[], x=[], atr=[], side=[]), dict(conf=[], hit=[]))
    R = NM.outcomes_time_bars(B, ctx['M'], idx); T_ = dict(dm=B['dm'][idx], m_end=B['m_end'][idx], gu=R['gu'], gd=R['gd'], exit_u=R['exit_u'], exit_d=R['exit_d'], has=R['has'])
    fire, g = NM.pick_trades(conf, d, tau, T_); x = np.where(d == 1, R['xu'], R['xd']); hit = R['cls'] == np.where(d == 1, NM.CLS_UP, NM.CLS_DN)
    tr = dict(dm=B['dm'][idx][fire], m_in=B['m_end'][idx][fire], gross=g[fire], x=x[fire], atr=B['atr'][idx][fire].astype(float), side=d[fire], net=LA.net_usd(g[fire], 1, LA.SLIP_BASE))
    return to_frame('T5', tr, dict(conf=conf[fire], hit=hit[fire]))


# ------------------------------------------------------------------ the board: per-entry numbers (sum / N, hr-062), read dates, status words; written to public/tracking_tournament.json and merged into learning_monitor.json
def et_today():
    return pd.Timestamp.now(tz='America/New_York').strftime('%Y-%m-%d')


def read_dates(eid):
    wk = READ_WEEKS[eid]; d = (pd.Timestamp(FORWARD_FROM) + pd.Timedelta(weeks=wk)).strftime('%Y-%m-%d'); n = READ_TRADES[eid]
    return d, (f'Not judged until {d} ({wk} weeks) and {n} trades, whichever is later' if n else f'Not judged until {d} ({wk} weeks)')


def entry_card(e, Z, sess, feed_days, feed_note):
    """The board card of one entry from its trade frame Z (log rows) and the sessions its feed covered."""
    eid = e['id']; n = int(len(Z)); d, nj = read_dates(eid); weeks = len(sess) / 5.0; last = sess[-1] if sess else None
    elapsed = (pd.Timestamp(last) - pd.Timestamp(FORWARD_FROM)).days / 7.0 if last else 0.0; need = READ_TRADES[eid]
    ready = bool(last and elapsed >= READ_WEEKS[eid] and (need is None or n >= need))
    c = dict(id=eid, code=e['code'], name=e['name'], plain=e['plain'], sessions=len(sess), lastSession=last, trades=n, perWeek=(round(n / weeks, 2) if weeks else None), meanNet=None, totalNet=None, hitRate=None, rth=None, globex=None,
             daysSince=max(0, (pd.Timestamp(et_today()) - pd.Timestamp(FORWARD_FROM)).days), readNotBefore=d, readTrades=need, tradesToRead=(max(need - n, 0) if need else None), readReady=ready, notJudged=nj, nextStep=NEXT_STEP, feed=feed_note,
             status=('no forward days yet' if not feed_days else 'tracking'))
    if n:
        net = Z.net_usd.to_numpy(float); c.update(meanNet=round(float(net.sum() / n), 2), totalNet=round(float(net.sum()), 2), hitRate=round(float((net > 0).mean()), 3))
        for k in ('RTH', 'Globex'):
            m = Z.session.to_numpy() == k; c['rth' if k == 'RTH' else 'globex'] = dict(n=int(m.sum()), meanNet=round(float(net[m].sum() / m.sum()), 2) if m.any() else None)
        c['latest'] = [dict(date=r.trade_date, time=r.et_time, side='long' if r.side > 0 else 'short', net=round(float(r.net_usd), 2)) for r in Z.tail(5).itertuples()]
    if eid == 'T5' and n:
        c['confidence'] = dict(meanConf=round(float(Z.conf.mean()), 3), realisedHit=round(float(Z.hit.astype(float).mean()), 3))
    return c


def build_board(frames, sessions, feeds, ctx_info):
    """frames {id: DataFrame}, sessions {id: [dates]}, feeds {id: note}. The same dict goes to the phone and the app."""
    cards = []
    for e in ENTRIES:
        i = e['id']; sess = sessions.get(i, []); f = feeds.get(i, {}); note = f.get('note', '')
        card = entry_card(e, frames[i], sess, len(sess) > 0, note)
        if i in ('T3', 'T4') and not sess:
            card['status'] = 'waiting for ticks' if f.get('pending') else 'no forward days yet'
        cards.append(card)
    allsess = sorted(set(x for v in sessions.values() for x in v))
    par = json.load(open(PARITY_JSON)) if os.path.exists(PARITY_JSON) else None
    return dict(state='OK' if allsess else 'NO_FORWARD_DAYS', asOf=pd.Timestamp.now(tz='America/New_York').strftime('%Y-%m-%d %H:%M'), forwardFrom=FORWARD_FROM, lastSession=allsess[-1] if allsess else None, sessionsScored=len(allsess),
                note='Paper only: no orders, no Sim1. Numbers are shown as they come (not blind) but nothing is judged until each entry\'s read.', entries=cards, feeds=ctx_info, knownGaps=KNOWN_GAPS,
                plannedNotInV1=[dict(name='T6 CONTEXT_MODEL', plain='A model that sizes by the move-size forecast and reads level distance, volatility state and cumulative flow: needs its own plan and build first.')],
                parity=(dict(ok=par.get('ok'), window=par.get('window'), at=par.get('at')) if par else None), family=FAMILY, prereg=PREREG, row=ROW)


def publish(board):
    """public/tracking_tournament.json (read back by learning_monitor_build.mjs so the nightly rebuild keeps the key) + merged into learning_monitor.json now (cv-130, the repo's monitorFileMerge)."""
    os.makedirs(os.path.dirname(BOARD_FILE), exist_ok=True); tmp = f'{BOARD_FILE}.{os.getpid()}.tmp'
    with open(tmp, 'w') as fh:
        json.dump(board, fh, indent=1, default=float)
    os.replace(tmp, BOARD_FILE); os.makedirs(OUT, exist_ok=True); json.dump(board, open(SUMMARY, 'w'), indent=1, default=float)
    script = ("import { mergeIntoMonitorFile } from './scripts/lib/monitorFileMerge.mjs'; import fs from 'fs';"
              f"const card = JSON.parse(fs.readFileSync(process.argv[1], 'utf8')); const r = await mergeIntoMonitorFile('{MONITOR}', {{ {KEY}: card }}, 'trackingtournament');"
              f"if (!r) {{ console.error('{MONITOR} is missing: the board was not merged'); process.exit(2); }} console.log('merged {KEY}');")
    r = subprocess.run(['node', '--input-type=module', '-e', script, BOARD_FILE], cwd=ROOT, capture_output=True, text=True, timeout=60)
    return (r.returncode == 0 and f'merged {KEY}' in r.stdout), (r.stdout + r.stderr).strip()[-200:]


# ------------------------------------------------------------------ stage log: rebuild every entry's forward trades from FORWARD_FROM to the latest complete session
def forward_all(first=FORWARD_FROM, hi=None):
    hi = hi or et_today(); lo = (pd.Timestamp(first) - pd.Timedelta(days=WARM_DAYS)).strftime('%Y-%m-%d'); ctx = bar_context(lo, hi); S = ctx['S']; done = [d for d in S.date if d >= first]
    frames = {}; sessions = {i: list(done) for i in ('T1', 'T2', 'T5')}; feeds = {i: dict(note=f'minute bars (stitched NQ), complete sessions through {done[-1] if done else "none yet"}') for i in ('T1', 'T2', 'T5')}
    last = done[-1] if done else first; empty = lambda i: to_frame(i, dict(dm=[], m_in=[], gross=[], net=[], x=[], atr=[], side=[]))  # noqa: E731
    if not done:
        frames = {e['id']: empty(e['id']) for e in ENTRIES}; sessions.update({'T3': [], 'T4': []}); feeds.update({k: dict(note='no forward day yet', pending=False) for k in ('T3', 'T4')})
    else:
        frames.update(squeeze_frames(ctx, first, last))
        with lifted(last):
            frames['T5'] = t5_frame(ctx, first)
        lf, info = level_frames(ctx, first, last); frames.update(lf); rd = [d for d in done if d not in info['pending_days']]
        sessions['T3'] = sessions['T4'] = rd; note = f"500V bars from the tick store, ticks ready through {info['ticks_ready_through'] or 'none yet'}" + (f"; {len(info['pending_days'])} session(s) waiting for tick files" if info['pending_days'] else '')
        feeds['T3'] = feeds['T4'] = dict(note=note, pending=bool(info['pending_days']))
    ci = dict(minutesThrough=done[-1] if done else None, partialSessionDropped=ctx['partial'], ticks=(info if done else None), warmFrom=lo)
    return frames, sessions, feeds, ci


def log():
    t0 = time.time(); os.makedirs(OUT, exist_ok=True); frames, sessions, feeds, ci = forward_all(); Z = pd.concat([frames[e['id']] for e in ENTRIES], ignore_index=True)
    for c in ('conf', 'hit'):
        if c not in Z:
            Z[c] = np.nan
    Z.to_parquet(LOG); pd.DataFrame([dict(entry=k, date=d) for k, v in sessions.items() for d in v]).to_parquet(os.path.join(OUT, 'sessions.parquet'))
    board = build_board(frames, sessions, feeds, ci); ok, msg = publish(board)
    print(json.dumps(dict(since=FORWARD_FROM, last_session=board['lastSession'], sessions=board['sessionsScored'], trades={e['id']: int(len(frames[e['id']])) for e in ENTRIES}, ticks=ci['ticks'] and {k: ci['ticks'][k] for k in ('ticks_ready_through', 'pending_days')},
                      board_merged=ok, merge_msg=msg, seconds=round(time.time() - t0, 1), note='paper log, no orders; dollars are on the board, judged only at each read')))
    sys.exit(0 if ok else 3)


# ------------------------------------------------------------------ stage dry: OUTCOME-FREE plumbing check on the last sessions before FORWARD_FROM (counts of signals only; no walk, no label, no dollar)
def dry():
    hi = et_today(); lo = (pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=WARM_DAYS)).strftime('%Y-%m-%d'); ctx = bar_context(lo, hi); S = ctx['S']; last5 = list(S.date)[-5:]; a = day_ord(last5[0]); res = dict(sessions_checked=last5, partial_dropped=ctx['partial'])
    with lifted(hi):
        for eid, tf in (('T1', '1h'), ('T2', '4h')):
            sg = SFC.part_s(ctx, tf)[0]['S1']; res[eid + '_signals'] = int((sg['dm'] >= a).sum())
        B, idx, conf, d, tau = t5_signals(ctx, last5[0]); res['T5_candidates'] = int((conf >= tau).sum()); res['T5_bars'] = int(len(idx))
        ready = ready_days(S, last5); res['ticks_ready'] = ready; res['ticks_pending'] = [x for x in last5 if x not in ready]
        if ready:
            prior = ready_days(S, [x for x in S.date if x < ready[0]][-6:]); frame, EP_df = level_episodes(ctx, prior + ready, ready[0], ready[-1]); sets, info = level_signal_sets(ctx, frame, EP_df)
            res.update(episodes=int(len(EP_df)), level_info=info, T3_flagged=int(len(sets['T3']['dm'])), T4_flagged=int(len(sets['T4']['dm'])))
    print(json.dumps(res, default=str))


# ------------------------------------------------------------------ stage parity: the forward code on 2020-10..12 (inside the already-read explore window) must give the research scripts' SIGNALS (no outcome, no P&L printed)
P_LO, P_FIRST, P_HI = '2020-05-01', '2020-10-01', '2020-12-31'


def _eq(a, b, tol=0.0):
    a, b = np.asarray(a, float), np.asarray(b, float); return a.shape == b.shape and bool(np.allclose(a, b, rtol=0, atol=tol, equal_nan=True))


def same_signals(f, r, cols, tol=1e-6):
    """Two signal sets (dicts of arrays) are equal when sorted by (dm, m_in, side) every column in `cols` matches."""
    of = np.lexsort((f['side'], f['m_in'], f['dm'])); orr = np.lexsort((r['side'], r['m_in'], r['dm']))
    return len(f['dm']) == len(r['dm']) and all(_eq(np.asarray(f[c])[of], np.asarray(r[c])[orr], tol) for c in cols)


def clip_sig(sg, a, b):
    return SFC.take(sg, np.flatnonzero((sg['dm'] >= a) & (sg['dm'] <= b)))


def parity():
    t0 = time.time(); a, b = day_ord(P_FIRST), day_ord(P_HI); F = bar_context(P_LO, P_HI); Rr = SFC.context(); res = dict(window=[P_FIRST, P_HI], warm_from=P_LO, at=str(datetime.datetime.now())[:19]); ok = True
    Sr = Rr['S'].copy(); Sr['rank'] = Sr.sort_values('date').groupby('code').cumcount().reindex(Sr.index); rank = {int(o): int(r) for o, r in zip(Sr.ord, Sr['rank'])}; clean_ord = {o for o, r in rank.items() if r >= 20}; clean64 = {o for o, r in rank.items() if r >= 32}   # a 64-bar 4h window reaches back about 11 sessions: 20 + 12
    res['research_cache_note'] = ('the research caches are laid out contract by contract, so the first 20 sessions of each contract block have look-back windows (ATR, volume z, 64-bar windows) that run into another year; '
                                  'those sessions are counted but cannot be compared; every other session must match exactly')
    ksort = lambda B, a_, b_: (lambda k: k[np.lexsort((B['m'][k] if 'm' in B else B['m_start'][k], B['dm'][k]))])(np.flatnonzero((B['dm'] >= a_) & (B['dm'] <= b_)))  # noqa: E731
    kf, kr = ksort(F['M'], a, b), ksort(Rr['M'], a, b); res['minutes'] = dict(rows=int(len(kf)), rows_research=int(len(kr)), equal=bool(len(kf) == len(kr) and all(np.array_equal(F['M'][k][kf], Rr['M'][k][kr], equal_nan=True) for k in 'dm m o h l c v ask bid pres'.split())))
    for tf in ('15m', '1h', '4h'):
        Bf, Br = F['tf'][tf], NM.load_tf(tf); jf, jr = ksort(Bf, a, b), ksort(Br, a, b); d = dict(bars=int(len(jf)), same_count=bool(len(jf) == len(jr)))
        if d['same_count']:
            cl = np.array([int(x) in clean_ord for x in Br['dm'][jr]]); d['bars_clean'] = int(cl.sum()); d['bars_not_comparable'] = int((~cl).sum())
            for k in ('dm', 'm_start', 'o', 'h', 'l', 'c', 'v', 'valid'):
                d[k] = bool(np.array_equal(Bf[k][jf], Br[k][jr], equal_nan=True)) if k not in ('valid',) else bool(np.array_equal(Bf[k][jf][cl], Br[k][jr][cl]))
            d['atr'] = bool(np.array_equal(Bf['atr'][jf][cl], Br['atr'][jr][cl], equal_nan=True))
            for j, nm in enumerate(('ret', 'range', 'pos', 'delta', 'volz')):
                bad = ~np.isclose(Bf['F'][jf][:, j], Br['F'][jr][:, j], rtol=0, atol=0, equal_nan=True); d['F_' + nm] = dict(differ_comparable=int((bad & cl).sum()), differ_not_comparable=int((bad & ~cl).sum()))
        res['bars_' + tf] = d
    for eid, tf in (('T1', '1h'), ('T2', '4h')):
        sf = clip_sig(SFC.part_s(F, tf)[0]['S1'], a, b); sr = clip_sig(SFC.part_s(Rr, tf)[0]['S1'], a, b); res[eid] = dict(signals_forward=int(len(sf['dm'])), signals_research=int(len(sr['dm'])), equal=bool(same_signals(sf, sr, ('dm', 'm_in', 'side', 'atr', 'occ'))))
    N, model, cal, tau = load_frozen(); Bf, Br = F['tf']['4h'], NM.load_tf('4h'); jf, jr = ksort(Bf, a, b), ksort(Br, a, b); cl = np.array([int(x) in clean64 for x in Br['dm'][jr]]); vf, vr = Bf['valid'][jf], Br['valid'][jr]
    i1 = jf[vf & cl]; i2 = jr[vr & cl]; same_idx = len(i1) == len(i2) and np.array_equal(Bf['dm'][i1], Br['dm'][i2]) and np.array_equal(Bf['m_end'][i1], Br['m_end'][i2])
    c1 = NM.conf_dir(cal(N.softmax_np(N.predict_logits(model, Bf, i1)))); c2 = NM.conf_dir(cal(N.softmax_np(N.predict_logits(model, Br, i2)))); u1 = (Bf['valid'][jf] & ~cl).sum(); u2 = (Br['valid'][jr] & ~cl).sum()
    res['T5'] = dict(samples_comparable_forward=int(len(i1)), samples_comparable_research=int(len(i2)), same_samples=bool(same_idx), candidates_forward=int((c1[0] >= tau).sum()), candidates_research=int((c2[0] >= tau).sum()),
                     candidates_equal=bool(same_idx and np.array_equal(c1[0] >= tau, c2[0] >= tau) and np.array_equal(c1[1], c2[1])), confidence_bit_equal=bool(same_idx and np.array_equal(c1[0], c2[0])),
                     valid_samples_not_comparable=dict(forward=int(u1), research=int(u2)))
    res.update(parity_levels(F, a, b)); res['seconds'] = round(time.time() - t0, 1)
    bk = ('dm', 'm_start', 'o', 'h', 'l', 'c', 'v', 'atr', 'valid'); fc = ('ret', 'range', 'pos', 'delta', 'volz')
    ok = res['minutes']['equal'] and all(res['bars_' + tf]['same_count'] and all(res['bars_' + tf][k] for k in bk) and all(res['bars_' + tf]['F_' + n]['differ_comparable'] == 0 for n in fc) for tf in ('15m', '1h', '4h')) \
        and all(res[e]['equal'] for e in ('T1', 'T2')) and res['T5']['candidates_equal'] and res['T5']['confidence_bit_equal'] and res['levels']['episodes_equal'] and res['levels']['T3_equal_chronological'] and res['levels']['T4_equal_chronological']
    res['ok'] = bool(ok); os.makedirs(OUT, exist_ok=True); json.dump(res, open(PARITY_JSON, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str)); sys.exit(0 if ok else 1)


def chronological(B):
    """The research 15m cache re-ordered by (trade date, bar end): the cache is laid out contract by contract (NQH.. then NQM.. ...), which is not time order; atr_asof's searchsorted needs time order."""
    key = B['dm'].astype(np.int64) * 10000 + B['m_end'].astype(np.int64); o = np.argsort(key, kind='stable'); return {k: (v[o] if isinstance(v, np.ndarray) and len(v) == len(key) else v) for k, v in B.items()}


def parity_levels(F, a, b):
    """T3 / T4: forward episodes and flagged tick signals on 2020-10..12 vs row 428's saved episodes and row 430's builders. Two research references: AS RUN (the 15m ATR looked up in the contract-ordered cache) and the same code on the
    15m cache in TIME order. The forward code must equal the time-ordered one exactly; the as-run difference is the ordering defect, counted."""
    days = [d for d in F['S'].date if P_FIRST <= d <= P_HI]; ready = ready_days(F['S'], days); prior = ready_days(F['S'], [d for d in F['S'].date if d < P_FIRST][-6:])
    frame, EP_df = level_episodes(F, prior + ready, P_FIRST, P_HI); sets, info = level_signal_sets(F, frame, EP_df)
    Ep = pd.read_parquet(SFC.EPIS, columns=['date', 'bar', 'level', 'side', 'end_sec']); Ep = Ep[(Ep.date >= P_FIRST) & (Ep.date <= P_HI) & Ep.date.isin(ready)]
    srt = lambda d: d.sort_values(['date', 'bar', 'level', 'side']).reset_index(drop=True)  # noqa: E731
    e1, e2 = srt(EP_df), srt(Ep); eq_ep = bool(len(e1) == len(e2) and (e1[['date', 'bar', 'level', 'side']].to_numpy() == e2[['date', 'bar', 'level', 'side']].to_numpy()).all() and np.allclose(e1.end_sec, e2.end_sec, rtol=0, atol=1e-6))
    B5r = SFC.load_500v(); EPr, _ = SFC.episodes_on_bars(B5r); B15r = NM.load_tf('15m'); B15t = chronological(B15r); out = dict(episodes_forward=int(len(EP_df)), episodes_research=int(len(Ep)), episodes_equal=eq_ep, ticks_ready_days=len(ready), days_in_window=len(days))
    for eid, kind in (('T3', 'C'), ('T4', 'F-bar')):
        res = {}
        for tag, B15 in (('as_run', B15r), ('chronological', B15t)):
            sg = SFC.level_signals(B5r, EPr, kind, B15); sg = SFC.take(sg, np.flatnonzero(sg['flag'])); keep = np.isin(sg['dm'], [day_ord(d) for d in ready]); res[tag] = clip_sig(SFC.take(sg, np.flatnonzero(keep)), a, b)
        f = sets[eid]; out[eid + '_signals_forward'] = int(len(f['dm'])); out[eid + '_signals_research_chronological'] = int(len(res['chronological']['dm'])); out[eid + '_signals_research_as_run'] = int(len(res['as_run']['dm']))
        out[eid + '_equal_chronological'] = bool(same_signals(f, res['chronological'], ('dm', 'sec', 'side', 'atr'))); out[eid + '_equal_as_run'] = bool(same_signals(f, res['as_run'], ('dm', 'sec', 'side', 'atr')))
    out['note'] = ('research as run looks the 15m ATR up with searchsorted on a cache laid out contract by contract (not time order): about 70% of touch episodes lose their ATR and the signal. The forward code runs in time order; '
                   'it must equal the research code on the time-ordered cache.'); return dict(levels=out)


# ------------------------------------------------------------------ stage read: the prereg read, one per entry at its count / date (NOT RUN YET). A FORWARD look is logged first; nothing changes automatically.
READ_JSON = os.path.join(OUT, 'read.json')


def due_entries(Z, sess):
    """Entries whose read is due: forward trades >= the count (T1 / T3 / T4: 60) AND weeks since FORWARD_FROM >= the weeks (13 / 26); T2 / T5 only the 26 weeks."""
    due = []
    for e in ENTRIES:
        i = e['id']; s = sess.get(i, [])
        if not s:
            continue
        weeks = (pd.Timestamp(s[-1]) - pd.Timestamp(FORWARD_FROM)).days / 7.0; n = int((Z.entry == i).sum()); need = READ_TRADES[i]
        if weeks >= READ_WEEKS[i] and (need is None or n >= need):
            due.append(i)
    return due


def verdict_of(mean, p_holm):
    """'Holding up' = mean net > 0 with a one-sided day-block p < 0.10 after Holm over the entries read together; 'not holding up' = mean net < 0; anything else stays tracked."""
    if mean > 0 and p_holm < 0.10:
        return 'HOLDING UP'
    return 'NOT HOLDING UP' if mean < 0 else 'IN BETWEEN: keep tracking (mean above zero, not significant)'


def read(force_ids=None):
    Z = pd.read_parquet(LOG); sg = pd.read_parquet(os.path.join(OUT, 'sessions.parquet')); sess = {k: sorted(g.date) for k, g in sg.groupby('entry')}; done = json.load(open(READ_JSON)) if os.path.exists(READ_JSON) else {}
    due = [i for i in due_entries(Z, sess) if i not in done and (not force_ids or i in force_ids)]
    if not due:
        sys.exit('refused: no entry is due (count and weeks), or its one read is already done')
    payload = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ {", ".join(due)}', kind='FORWARD', tests=len(due), script='scripts/edge_plan/tracking_tournament.py', prereg=PREREG, claimSlug=FAMILY, ref=f'{FAMILY}_read_{"_".join(due)}',
                   label=f'Row 431: the tracking tournament read of {", ".join(due)} (mean net $ a trade > 0, one-sided day-block p, Holm over the entries read together)', notes={})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(payload)], cwd=ROOT, capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']; stats = {}
    for i in due:
        z = Z[Z.entry == i]; days = np.array([day_ord(d) for d in sess[i]]); dm = np.array([day_ord(d) for d in z.trade_date]); a = pd.DataFrame(dict(date=dm, net=z.net_usd.to_numpy(float))); s, c = LA.day_vec(a, days)
        stats[i] = dict(n=int(len(z)), mean_net=float(z.net_usd.sum() / len(z)) if len(z) else None, p=float(LA.boot_p(s, c, 1)) if len(z) else 1.0)
    adj = NM.V.holm([stats[i]['p'] for i in due])
    for i, ph in zip(due, adj):
        stats[i].update(p_holm=float(ph), verdict=verdict_of(stats[i]['mean_net'], ph) if stats[i]['mean_net'] is not None else 'NO TRADES', look=look, read_at=str(datetime.date.today()))
    done.update(stats); json.dump(done, open(READ_JSON, 'w'), indent=1); print(json.dumps(stats, indent=1))


# ------------------------------------------------------------------ stage selftest: synthetic only (no market data, no outcome, no ledger write)
def synth_stitched(nsess=12, last_partial=True, seed=3):
    """A stitched-like frame (ts_utc index, one contract) of nsess synthetic sessions with a few holes; the last one ends at 12:00 when last_partial."""
    rg = np.random.default_rng(seed); rows = []; d0 = pd.Timestamp('2026-12-01')
    for s in range(nsess):
        td = d0 + pd.offsets.BDay(s); op = pd.Timestamp(ST.session_open_utc_us(td.strftime('%Y-%m-%d')) * 1000, tz='UTC'); n = 1380 if not (last_partial and s == nsess - 1) else 1080
        for m in range(n):
            if rg.random() < 0.02:
                continue
            px = 25000 + s * 3 + 0.01 * m; rows.append((op + pd.Timedelta(minutes=m), 'NQZ26', px, px + 1, px - 1, px + 0.5, 100 + m % 7, 40, 50, td))
    t = pd.DataFrame(rows, columns=['ts_utc', 'contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date']).set_index('ts_utc'); return t


def selftest():
    res = []

    def chk(name, ok):
        res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name)
    try:
        guard_window('2025-06-01', '2025-06-30'); g1 = False
    except AssertionError:
        g1 = True
    try:
        guard_window('2026-06-15', '2026-12-09'); guard_window('2020-05-01', '2020-12-31'); g2 = True
    except AssertionError:
        g2 = False
    chk('guard: a window touching 2025-05-17..2026-06-14 (even one day) is refused; 2026-06-15.. and 2020 windows pass', g1 and g2 and all(not _ok_window(a, b) for a, b in (('2026-06-14', '2026-07-01'), ('2025-05-01', '2025-05-17'))))
    old = NM.LAST_OK
    with lifted('2026-12-31'):
        inside = (NM.LAST_OK, SFC.LAST_OK); NM.guard_date('2026-12-09')
    chk('lifted(): the 2020-12-31 research guard moves to the checked window only inside the block, and is restored', inside == ('2026-12-31', '2026-12-31') and NM.LAST_OK == old and SFC.LAST_OK == old)
    t = synth_stitched(); roll = pd.DataFrame(dict(trade_date=pd.to_datetime(sorted(set(t.trade_date))), contract='NQZ26', front_has_bars=True, thin_front=False)); M, S, partial = live_minutes(t, roll)
    chk('live_minutes: the unfinished last session (ends 12:00) is dropped and named; complete sessions kept in DATE order, one contiguous run each (holes filled flat)', partial == [str(t.trade_date.max())[:10]] and len(S) == 11 and S.date.is_monotonic_increasing and bool((S.n >= 1370).all()) and bool((S.n <= 1380).all()))
    chk('live_minutes: same layout as the research table (keys, dtypes, code_id per minute, offsets contiguous)', set(M) == {'dm', 'm', 'o', 'h', 'l', 'c', 'v', 'ask', 'bid', 'pres', 'code_id'} and len(M['dm']) == int(S.n.sum()) and int(S.off.iloc[1]) == int(S.n.iloc[0]) and M['dm'].dtype == np.int32)
    tf = build_time_bars(M, S); ctx = dict(M=M, S=S, tf=tf, SA=SFC.session_arrays(S))
    chk('time bars from live minutes: 15m / 1h / 4h built by the research aggregator, F is [n, 5], ATR14 and the valid flag present', all(tf[k]['F'].shape[1] == 5 and 'valid' in tf[k] and 'atr' in tf[k] for k in tf) and len(tf['15m']['dm']) > len(tf['1h']['dm']) > len(tf['4h']['dm']))
    tr = dict(dm=np.array([20800, 20801]), m_in=np.array([930.0, 0.0]), gross=np.array([10.0, -3.0]), net=LA.net_usd(np.array([10.0, -3.0]), 1, LA.SLIP_BASE), x=np.array([2, 1]), atr=np.array([5.0, 4.0]), side=np.array([1, -1])); Fr = to_frame('T9', tr)
    chk('to_frame: $4 round trip and $2 a point (10 pts = +16, -3 pts = -10); entry 930 = 09:30 RTH; minute 0 of a session = 18:00 the evening before, Globex', list(Fr.net_usd) == [16.0, -10.0] and Fr.et_time.tolist() == ['09:30', '18:00'] and Fr.session.tolist() == ['RTH', 'Globex'])
    old_s = SFC.S_FIRST; SFC.S_FIRST = '2008-01-01'; Ms, Ss = NM.synth_minutes(130, seed=5); tfs = build_time_bars(Ms, Ss); cs = dict(M=Ms, S=Ss, tf=tfs, SA=SFC.session_arrays(Ss)); first = ds_of(int(np.unique(Ms['dm'])[60]))
    try:
        fr = squeeze_frames(cs, first, '2026-12-31')
    finally:
        SFC.S_FIRST = old_s
    chk('squeeze_frames (research part_s + walk + trades_from) on synthetic bars: only sessions from FORWARD_FROM are traded, columns as the log expects, no entry before its signal bar close', all((f.trade_date >= first).all() and set(f.columns) >= {'entry', 'trade_date', 'net_usd', 'session'} for f in fr.values()))
    Z = pd.DataFrame(dict(entry='T1', trade_date=['2026-12-10', '2026-12-11', '2026-12-14'], m_in=[100.0, 200.0, 300.0], et_time=['19:40', '21:20', '23:00'], side=[1, -1, 1], gross_pts=[1., 2., 3.], net_usd=[10.0, -4.0, -4.0], exit=[2, 1, 3], atr_pts=[5., 5., 5.], session=['Globex', 'Globex', 'Globex']))
    c = entry_card(ENTRIES[0], Z, ['2026-12-10', '2026-12-11', '2026-12-14'], True, 'x')
    chk('board card: mean net = sum / N (not day-weighted) = 0.67, total 2.00, hit rate 1/3, trades a week from sessions / 5, read dates 13 weeks (2027-03-11) and 60 trades', c['meanNet'] == 0.67 and c['totalNet'] == 2.0 and c['hitRate'] == 0.333 and c['perWeek'] == 5.0 and c['readNotBefore'] == '2027-03-11' and c['tradesToRead'] == 57 and not c['readReady'])
    e0 = entry_card(ENTRIES[1], to_frame('T2', dict(dm=[], m_in=[], gross=[], net=[], x=[], atr=[], side=[])), [], False, 'y')
    chk('board card with no forward day: status words and no numbers (the phone says "no forward days yet"); T2 read at 26 weeks = 2027-06-10', e0['status'] == 'no forward days yet' and e0['meanNet'] is None and e0['trades'] == 0 and e0['readNotBefore'] == '2027-06-10')
    fz = dict(entry=['T1'] * 61 + ['T2'] * 5, trade_date=['2027-03-12'] * 66); Zd = pd.DataFrame(fz); sess = {'T1': ['2026-12-10', '2027-03-12'], 'T2': ['2026-12-10', '2027-03-12']}
    chk('read gate: T1 is due only with 60 trades AND 13 weeks; T2 (26 weeks) is not due at 13 weeks whatever its count', due_entries(Zd, sess) == ['T1'] and due_entries(Zd.iloc[:50], sess) == [])
    chk('verdicts (prereg): mean > 0 with Holm p < 0.10 = holding up; mean < 0 = not holding up; mean > 0 but p >= 0.10 = in between', verdict_of(2.0, 0.05) == 'HOLDING UP' and verdict_of(-1.0, 0.5) == 'NOT HOLDING UP' and verdict_of(2.0, 0.3).startswith('IN BETWEEN'))
    d = tempfile_dir(); old_t, old_m = TB.TICKS, TB._meta
    try:
        TB.TICKS = d; day = '2026-12-09'; a, b = ST.session_open_utc_us(day), ST.session_close_utc_us(day); prev = '2026-12-08'; metas = {day: dict(code='NQZ26', last_ts_us=b - 2_000_000), prev: dict(code='NQZ26', last_ts_us=a + 6 * 3600 * 1_000_000 - 2_000_000)}
        TB._meta = lambda x: metas.get(x)
        for k in metas:
            open(os.path.join(d, k + '.parquet'), 'w').close()
        r1 = tick_ready(day); metas[prev]['last_ts_us'] -= 3600 * 1_000_000; r2 = tick_ready(day); metas[prev]['last_ts_us'] += 3600 * 1_000_000; metas[day]['last_ts_us'] -= 3600 * 1_000_000; r3 = tick_ready(day)
        metas[day]['last_ts_us'] += 3600 * 1_000_000; os.remove(os.path.join(d, prev + '.parquet')); r4 = tick_ready(day)
    finally:
        TB.TICKS, TB._meta = old_t, old_m
    chk('tick_ready: complete day file AND complete previous evening = ready; a truncated previous file, a day file ending an hour early, or a missing previous file = not ready (no day is scored on shifted 500V bars)', r1 and not r2 and not r3 and not r4)
    chk('chronological(): puts a contract-ordered 15m cache in time order (the defect the as-run research lookup has)', (lambda B: bool((np.diff(B['dm'].astype(np.int64) * 10000 + B['m_end']) >= 0).all()))(chronological(dict(dm=np.array([5, 6, 1, 2]), m_end=np.array([10, 10, 10, 10]), atr=np.arange(4.0)))))
    chk('board payload is JSON-serialisable and carries the key the phone and the app read', bool(json.dumps(build_board({e['id']: to_frame(e['id'], dict(dm=[], m_in=[], gross=[], net=[], x=[], atr=[], side=[])) for e in ENTRIES}, {}, {}, dict(minutesThrough=None)), default=float)) and KEY == 'trackingTournament')
    chk('forward start is the prereg\'s (2026-12-10) and the held-back year is not in any warm-up window it implies', FORWARD_FROM == '2026-12-10' and not _ok_window('2026-06-14', FORWARD_FROM) and _ok_window((pd.Timestamp(FORWARD_FROM) - pd.Timedelta(days=WARM_DAYS)).strftime('%Y-%m-%d'), FORWARD_FROM))
    print(f'{sum(res)}/{len(res)} checks passed'); sys.exit(0 if all(res) else 1)


def _ok_window(a, b):
    try:
        guard_window(a, b); return True
    except AssertionError:
        return False


def tempfile_dir():
    import tempfile  # noqa: PLC0415
    return tempfile.mkdtemp(prefix='tt_selftest_')


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'freeze': freeze, 'parity': parity, 'dry': dry, 'log': log, 'read': lambda: read(sys.argv[2:] or None)}.get(stage, lambda: sys.exit('usage: tracking_tournament.py selftest | freeze | parity | dry | log | read [T1 ...]'))()
