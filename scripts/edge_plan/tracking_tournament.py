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
FOMC_FWD = os.path.join(HERE, 'tracking_tournament_fomc_forward.csv')       # scheduled FOMC releases after the repo's csv ends (2025-05-07); its real state is read by known_gaps() on every board build
FOMC_CSV_LAST = '2025-05-07'
FROZEN_RULES_NAME, HISTORY_NAME, SESSIONS_NAME = 'frozen_rules.json', 'history_changes.json', 'sessions.parquet'   # in OUT: the freeze manifest; the append-only record of logs that changed an already-shown trade; scored sessions
HIST_COLS = ('m_in', 'side', 'gross_pts', 'net_usd', 'exit', 'atr_pts')     # what makes a shown trade the same trade (conf / hit are left out: a float of the net, and a label)
USD_PT = 2.0; READ_WEEKS = {'T1': 13, 'T3': 13, 'T4': 13, 'T2': 26, 'T5': 26}; READ_TRADES = {'T1': 60, 'T3': 60, 'T4': 60, 'T2': None, 'T5': None}
TICK_SLACK_US = 300 * 1_000_000                                              # a tick file counts as complete when its last tick is within 5 minutes of the session close / midnight
ENTRIES = [
    dict(id='T1', code='SQUEEZE_1H', name='Squeeze breakout, 1-hour', plain='When the 1-hour price range has been squeezed tight and then releases, trade the direction of the release: 1 ATR stop and target, 12 hours at most.'),
    dict(id='T2', code='SQUEEZE_4H', name='Squeeze breakout, 4-hour', plain='The same squeeze-and-release trade on 4-hour bars: slow, a few a month.'),
    dict(id='T3', code='CVD_DIV_LEVEL', name='Buyers and sellers disagree at a level', plain='At a key level, when price makes a new extreme but buying pressure does not and price turns back, trade the bounce (cash hours only).'),
    dict(id='T4', code='DELTA_FLIP_LEVEL', name='Order flow flips at a level', plain='At a key level, when the flow of buying and selling flips direction within 3 bars of the touch, trade the bounce (cash hours only).'),
    dict(id='T5', code='SEQ_NET_4H', name='Pattern net, 4-hour', plain='A small neural net reads the last 64 four-hour bars and trades only its most confident calls (net frozen as trained through mid-2020).')]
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


def fomc_forward_dates(path=None):
    """Release dates listed in the forward FOMC csv (sorted); [] when the file is missing, header-only or unreadable."""
    try:
        return sorted(str(x)[:10] for x in pd.read_csv(path or FOMC_FWD).event_date.dropna())
    except (OSError, ValueError, AttributeError):
        return []


def known_gaps(path=None, today=None):
    """The board's gap notes from the forward FOMC csv AS IT IS NOW (never a constant): no rows = T3 / T4 trade through FOMC releases; a list that ends before today = the same from its last date on; else no note."""
    path = path or FOMC_FWD; today = today or et_today(); ds = fomc_forward_dates(path); name = os.path.relpath(path, ROOT) if path.startswith(ROOT) else os.path.basename(path)
    if not ds:
        return [f'FOMC blackout: the repo FOMC list ends {FOMC_CSV_LAST} and {name} has no rows, so T3 / T4 do not skip FOMC release windows. Fill it from the Fed calendar (event_date,release_et; hr-027).']
    if ds[-1] < today:
        return [f'FOMC blackout: the forward FOMC list ({name}) ends {ds[-1]}, so T3 / T4 do not skip FOMC release windows after that date. Extend it from the Fed calendar (hr-027).']
    return []


def level_episodes(ctx, days_all, first, last, skip=()):
    """Row 428's population (outcome-free keys) for the sessions first..last that have 500V bars; context days before `first` are the prior-session inputs (prior RTH profile, previous day minutes).
    Days in `skip` stay in the frame (they are the true previous context day of the session after them) but get no episodes of their own."""
    frame = bars_frame(days_all); out = []
    if not len(frame):
        return frame, pd.DataFrame(columns=['date', 'bar', 'level', 'side', 'end_sec'])
    with TBF._bf_window(frame.date.min(), last):
        CTX = LA.build_ctx((str(frame.date.min()), str(last)), raw=ctx['raw'], bars=frame, fomc_csvs=fomc_csvs())
    for d in CTX['days']:
        if d < first or d > last or d in skip:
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
    score = [d for d in ready if d not in skip]; pending = sorted(pending + skip); feed['pending_days'] = pending; feed['skipped_previous_session_ticks'] = skip
    if not score:
        return {'T3': empty, 'T4': empty.assign(entry='T4')}, feed
    with lifted(hi):                                                            # the frame keeps EVERY tick-ready day (skipped ones too): a skipped day is still the true previous context day of the session after it
        frame, EP_df = level_episodes(ctx, prior + ready, first, score[-1], skip=skip); sets, info = level_signal_sets(ctx, frame[frame.date >= (prior[0] if prior else first)], EP_df); feed.update(info)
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


# ------------------------------------------------------------------ drift checks (row 431 review, finding 2): VISIBLE on the board, never a block on the log
def manifest_drift(frozen=None, current=None, out_dir=None):
    """What differs between the freeze manifest (frozen_rules.json) and the code as it is now: code file names, then 'constants: <key>' for a changed rule constant. [] = clean.
    A freeze file that cannot be read is itself an entry (never a silent pass)."""
    if frozen is None:
        try:
            frozen = json.load(open(os.path.join(out_dir or OUT, FROZEN_RULES_NAME)))
        except (OSError, ValueError) as e:
            return [f'{FROZEN_RULES_NAME} could not be read ({type(e).__name__}): the code cannot be checked against the freeze']
    current = json.loads(json.dumps(rule_manifest() if current is None else current)); ff, cf = frozen.get('files') or {}, current.get('files') or {}
    return sorted(f for f in set(ff) | set(cf) if ff.get(f) != cf.get(f)) + sorted(f'constants: {k}' for k in (set(frozen) | set(current)) - {'files'} if frozen.get(k) != current.get(k))


def load_sessions(path):
    """{entry: sorted session dates} of a sessions.parquet ({} when missing or written empty, which has no columns)."""
    if not os.path.exists(path):
        return {}
    sg = pd.read_parquet(path); return {k: sorted(g.date) for k, g in sg.groupby('entry')} if 'entry' in sg.columns else {}


def _trade_bag(Z):
    """{(entry, date): Counter of the rounded HIST_COLS tuple of each trade}."""
    import collections  # noqa: PLC0415
    bag = collections.defaultdict(collections.Counter)
    for r in Z.itertuples():
        bag[(r.entry, r.trade_date)][tuple(round(float(getattr(r, c)), 6) for c in HIST_COLS)] += 1
    return bag


def history_diff(old_Z, old_sess, new_Z, new_sess):
    """Already-logged sessions (old_sess) only: trades that the rebuild changed, dropped or added. count = per (entry, date) max(old rows not in the rebuild, rebuilt rows not in the old log), so one altered trade counts once;
    a logged session that the rebuild no longer scores is listed in sessionsDropped (its trades count as changed). Sessions logged for the first time are never a change."""
    ob, nb = _trade_bag(old_Z), _trade_bag(new_Z); count = 0; dates, entries, dropped = set(), set(), set()
    for e, ds in old_sess.items():
        keep = set(new_sess.get(e, []))
        for d in ds:
            o, n = ob[(e, d)], nb[(e, d)]; k = max(sum((o - n).values()), sum((n - o).values()))
            if d not in keep:
                dropped.add(f'{e} {d}')
            if k or d not in keep:
                count += k; dates.add(d); entries.add(e)
    return dict(count=int(count), dates=sorted(dates), entries=sorted(entries), sessionsDropped=sorted(dropped))


def history_check(new_Z, new_sess, out_dir=None, now=None):
    """Call BEFORE the log is overwritten. Diffs the rebuilt rows of already-logged sessions against the log on disk; a change is appended to history_changes.json and the old log is kept as log_before_<stamp>.parquet.
    Returns the board field: totals over EVERY recorded change (the line stays on the board after the night it happened; to clear it after review, move history_changes.json away), thisRun for this log only. Never raises."""
    out_dir = out_dir or OUT; hp = os.path.join(out_dir, HISTORY_NAME); lp = os.path.join(out_dir, 'log.parquet'); hist, err, this = [], None, 0
    try:
        hist = json.load(open(hp)) if os.path.exists(hp) else []
        if os.path.exists(lp):
            d = history_diff(pd.read_parquet(lp), load_sessions(os.path.join(out_dir, SESSIONS_NAME)), new_Z, new_sess); this = d['count']
            if d['count'] or d['sessionsDropped']:
                import shutil  # noqa: PLC0415
                now = now or datetime.datetime.now(); kept = f'log_before_{now.strftime("%Y%m%d_%H%M%S")}.parquet'; shutil.copy2(lp, os.path.join(out_dir, kept))
                hist.append(dict(at=str(now)[:19], kept=kept, **d)); json.dump(hist, open(hp, 'w'), indent=1)
    except Exception as e:  # noqa: BLE001   a broken check must show on the board, not stop the log
        err = f'{type(e).__name__}: {e}'[:200]
    f = dict(count=int(sum(h['count'] for h in hist)), dates=sorted({x for h in hist for x in h['dates']}), entries=sorted({x for h in hist for x in h['entries']}),
             sessionsDropped=sorted({x for h in hist for x in h['sessionsDropped']}), runs=len(hist), lastAt=hist[-1]['at'] if hist else None, thisRun=int(this))
    if err:
        f['error'] = err
    return f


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
    need = READ_TRADES[eid]; cut = read_cut(eid, sess, Z.trade_date if n else []); ready = cut is not None
    c = dict(readCut=cut,id=eid, code=e['code'], name=e['name'], plain=e['plain'], sessions=len(sess), lastSession=last, trades=n, perWeek=(round(n / weeks, 2) if weeks else None), meanNet=None, totalNet=None, hitRate=None, rth=None, globex=None,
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


SIDE_LLM_BOARD = os.path.join(ROOT, 'scratch', 'edge_plan', 'llm_day_read', 'board.json')            # row 434 (llm_day_read.py score); counts only here
SIDE_LLM_READS = os.path.join(ROOT, 'scratch', 'edge_plan', 'llm_day_read', 'reads.jsonl')
SIDE_UNF_BOARD = os.path.join(ROOT, 'scratch', 'edge_plan', 'unfinished_break_forward', 'board.json')
SIDE_BOX_BOARD = os.path.join(ROOT, 'scratch', 'tape_state', 'box_break_forward', 'board.json')  # row 454: counts + verdict only (anytime-valid gate, e-path hidden)  # row 436 addendum 3; BLIND stream: counts only, never dollars
SIDE_TUSSLE_BOARD = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_book_forward', 'board.json')  # row 468: counts + verdict only
SIDE_TUSSLE10_BOARD = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_10am_forward', 'board.json')  # row 471: counts + verdict only
LLM_READ_RULE = 'Read 1 is due 26 weeks after the first scored day, Read 2 at 52 weeks (docs/LLM_DAY_READ_PREREG_20261209.md). Nothing is judged before then.'


def _side_json(path):
    """(dict, None) | (None, 'not started') | (None, error text): a missing file is 'not started', an unreadable or non-object one is an error (never a silent pass)."""
    if not os.path.exists(path):
        return None, 'not started'
    try:
        with open(path, encoding='utf-8') as fh:
            o = json.load(fh)
    except (OSError, ValueError) as ex:
        return None, f'{os.path.basename(os.path.dirname(path))}/{os.path.basename(path)} could not be read: {type(ex).__name__}: {ex}'[:300]
    return (o, None) if isinstance(o, dict) else (None, f'{os.path.basename(path)} is not a JSON object')


def _llm_side(board_path, reads_path):
    """LLM day read (T10 Claude, T11 Gemini): reads logged ok and on time, missed, late, errors, first read date, read dates. Counts only: no hit rate, dollars or verdict."""
    b, err = _side_json(board_path)
    if b is not None:
        rd = b.get('readers') if isinstance(b.get('readers'), dict) else {}
        readers = [dict(id=r.get('id'), name=r.get('name'), ok=r.get('calls'), missed=r.get('missed'), late=r.get('late'), errors=r.get('invalid'), degraded=r.get('degraded'))
                   for r in (rd.get(k) for k in ('claude', 'gemini')) if isinstance(r, dict)]
        return dict(status='ok', source='board.json', updated=b.get('updated_et'), firstRead=b.get('first_scored_day'), read1Due=b.get('read1_due'), read2Due=b.get('read2_due'), readers=readers, readRule=LLM_READ_RULE)
    if err != 'not started':
        return dict(status='error', error=err, readRule=LLM_READ_RULE)
    if not os.path.exists(reads_path):
        return dict(status='not started', readRule=LLM_READ_RULE)
    try:
        with open(reads_path, encoding='utf-8') as fh:
            recs = [json.loads(x) for x in fh if x.strip()]
    except (OSError, ValueError) as ex:
        return dict(status='error', error=f'reads.jsonl could not be read: {type(ex).__name__}: {ex}'[:300], readRule=LLM_READ_RULE)
    recs = [r for r in recs if isinstance(r, dict) and not r.get('test')]
    if not recs:
        return dict(status='not started', readRule=LLM_READ_RULE)
    readers = []
    for k, tid, nm in (('claude', 'T10', 'Claude'), ('gemini', 'T11', 'Gemini')):
        mine = [r for r in recs if r.get('reader') == k]; ok = [r for r in mine if r.get('on_time') and r.get('status') == 'ok']
        readers.append(dict(id=tid, name=nm, ok=len(ok), missed=None, late=sum(1 for r in mine if not r.get('on_time')), errors=sum(1 for r in mine if r.get('on_time') and r.get('status') != 'ok'),
                            degraded=sum(1 for r in ok if r.get('sources_failed') or r.get('flags'))))
    first = min((r['date'] for r in recs if r.get('on_time') and r.get('status') == 'ok' and r.get('date')), default=None)
    return dict(status='ok', source='reads.jsonl (board.json not written yet)', firstRead=first, readers=readers, readRule=LLM_READ_RULE)


def _unf_side(path):
    """Unfinished-high break forward flag (BLIND stream): the worker's frozen board format, counts only; its own status 'error' is passed through visibly."""
    b, err = _side_json(path)
    if b is None:
        return dict(status='not started') if err == 'not started' else dict(status='error', error=err)
    cnt = b.get('counts') if isinstance(b.get('counts'), dict) else {}
    keep = {s: {k: (cnt[s].get(k) if isinstance(cnt.get(s), dict) else None) for k in ('unfinished', 'finished', 'unmatched')} for s in ('long', 'short')}
    st = b.get('status') if b.get('status') in ('ok', 'error') else 'error'
    out = dict(status=st, updated=b.get('updated'), forwardFrom=b.get('forward_from'), sessions=b.get('sessions'), counts=keep, readRule=b.get('read_rule'), readDue=b.get('read_due'))
    if st == 'error':
        out['error'] = str(b.get('error') or 'board status is not ok or error')[:300]
    return out


def _box_side(path):
    """Row 454 Globex box break (pulled + bubbles) forward test: counts and the gate's verdict only (NOT_DECIDED / PASSED / PARKED), never dollars."""
    b, err = _side_json(path)
    if b is None:
        return dict(status='not started') if err == 'not started' else dict(status='error', error=err)
    st = b.get('status') if b.get('status') in ('ok', 'error') else 'error'
    out = dict(status=st, updated=b.get('updated'), forwardFrom=b.get('forward_from'), sessions=b.get('sessions'), glxBreaks=b.get('glx_breaks'), fires=b.get('fires'),
               verdict=b.get('verdict'), bar=b.get('bar'), nMax=b.get('n_max_sessions'), skipped=len(b.get('skipped') or {}))
    if st == 'error':
        out['error'] = str(b.get('error') or 'board status is not ok or error')[:300]
    return out


def _tussle_side(path):
    """Row 468 RTH tussle breakout (flow agrees, broken side eaten through) forward test: counts and the gate's verdict only, never dollars."""
    b, err = _side_json(path)
    if b is None:
        return dict(status='not started') if err == 'not started' else dict(status='error', error=err)
    st = b.get('status') if b.get('status') in ('ok', 'error') else 'error'
    out = dict(status=st, updated=b.get('updated'), forwardFrom=b.get('forward_from'), sessions=b.get('sessions'), rthBreaks=b.get('rth_breaks'),
               flowAgrees=b.get('flow_agrees'), fires=b.get('fires'), pulled=b.get('pulled_described'), noBook=b.get('no_book'),
               verdict=b.get('verdict'), bar=b.get('bar'), nMax=b.get('n_max_sessions'), skipped=len(b.get('skipped') or {}))
    if st == 'error':
        out['error'] = str(b.get('error') or 'board status is not ok or error')[:300]
    return out


def _tussle10_side(path):
    """Row 471 NQ inside-the-tussle 10:00-10:59 no-news paper log: counts and the gate's verdict only, never dollars."""
    b, err = _side_json(path)
    if b is None:
        return dict(status='not started') if err == 'not started' else dict(status='error', error=err)
    st = b.get('status') if b.get('status') in ('ok', 'error') else 'error'
    out = dict(status=st, updated=b.get('updated'), forwardFrom=b.get('forward_from'), sessions=b.get('sessions'), insideEntries=b.get('inside_entries'),
               hour10=b.get('hour10'), newsSkipped=b.get('news_skipped'), fires=b.get('fires'), verdict=b.get('verdict'), bar=b.get('bar'),
               nMax=b.get('n_max_sessions'), skipped=len(b.get('skipped') or {}))
    if st == 'error':
        out['error'] = str(b.get('error') or 'board status is not ok or error')[:300]
    return out


def side_logs(llm_board=SIDE_LLM_BOARD, llm_reads=SIDE_LLM_READS, unf_board=SIDE_UNF_BOARD, box_board=SIDE_BOX_BOARD, tussle_board=SIDE_TUSSLE_BOARD, tussle10_board=SIDE_TUSSLE10_BOARD):
    """Five paper side logs shown under the entries (counts only). Reads their own small board files; never changes an entry."""
    return dict(llmDayRead=_llm_side(llm_board, llm_reads), unfinishedBreak=_unf_side(unf_board), boxBreak=_box_side(box_board), tussleBook=_tussle_side(tussle_board),
                tussle10=_tussle10_side(tussle10_board))


def build_board(frames, sessions, feeds, ctx_info, checks=None):
    """frames {id: DataFrame}, sessions {id: [dates]}, feeds {id: note}; `checks` = the log's drift fields (codeChanged, historyChanged). The same dict goes to the phone and the app."""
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
                note='Paper only: no orders, no Sim1. Numbers are shown as they come (not blind) but nothing is judged until each entry\'s read.', entries=cards, sideLogs=side_logs(), feeds=ctx_info, knownGaps=known_gaps(), **(checks or {}),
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
    checks = dict(codeChanged=manifest_drift(), historyChanged=history_check(Z, sessions))   # before the old log is overwritten; shown on the board, never a block
    Z.to_parquet(LOG); pd.DataFrame([dict(entry=k, date=d) for k, v in sessions.items() for d in v], columns=['entry', 'date']).to_parquet(os.path.join(OUT, SESSIONS_NAME))
    board = build_board(frames, sessions, feeds, ci, checks); ok, msg = publish(board)
    print(json.dumps(dict(code_changed=checks['codeChanged'], history_changed=checks['historyChanged'], since=FORWARD_FROM, last_session=board['lastSession'], sessions=board['sessionsScored'], trades={e['id']: int(len(frames[e['id']])) for e in ENTRIES}, ticks=ci['ticks'] and {k: ci['ticks'][k] for k in ('ticks_ready_through', 'pending_days')},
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
    return [e['id'] for e in ENTRIES if read_cut(e['id'], sess.get(e['id'], []), Z.trade_date[Z.entry == e['id']]) is not None]


def read_cut(eid, sess, trade_dates):
    """The session at which entry `eid`'s read condition was FIRST met (prereg: max(60 forward trades, 13 weeks) for T1 / T3 / T4, 26 weeks for T2 / T5), or None. The read sample ENDS there, whenever `read` is run.
    AMBIG: the cut is a whole session (the one in which the 60th trade fell stays whole, so n can pass 60): the read's unit is the trading day (day-block bootstrap).
    AMBIG: '13 / 26 weeks' = 91 / 182 calendar days from FORWARD_FROM, met by the first scored session dated on or after that day (the board's readNotBefore).
    AMBIG: for T3 / T4 only tick-scored sessions are in `sess`; a session still waiting for ticks is not counted, and filling it in later can move the cut of an entry that has not been read yet."""
    need = READ_TRADES[eid]; t0 = pd.Timestamp(FORWARD_FROM) + pd.Timedelta(weeks=READ_WEEKS[eid]); td = np.sort(np.asarray(list(trade_dates), dtype=str))
    for s in sorted(sess):
        if pd.Timestamp(s) >= t0 and (need is None or int(np.searchsorted(td, s, 'right')) >= need):
            return s
    return None


def read_stats(Z, sess, i):
    """Entry i's read numbers on its FIXED sample (sessions and trades through read_cut): n, mean net = sum / n, the one-sided day-block bootstrap p (LA.boot_p, zero-trade days included). Later rows are counted, not used."""
    z0 = Z[Z.entry == i]; cut = read_cut(i, sess.get(i, []), z0.trade_date); assert cut, f'{i}: the read condition is not met'
    ds = [d for d in sorted(sess[i]) if d <= cut]; z = z0[z0.trade_date <= cut]; days = np.array([day_ord(d) for d in ds]); a = pd.DataFrame(dict(date=[day_ord(d) for d in z.trade_date], net=z.net_usd.to_numpy(float))); s, c = LA.day_vec(a, days)
    return dict(cut=cut, sessions=len(ds), n=int(len(z)), mean_net=float(z.net_usd.sum() / len(z)) if len(z) else None, p=float(LA.boot_p(s, c, 1)) if len(z) else 1.0, trades_after_cut_not_used=int(len(z0) - len(z)))


def apply_holm(reads, today=None):
    """Holm (NM.V.holm) over ALL entries whose read point falls in the same calendar month, the ones read by an earlier run included; sets p_holm / verdict / holm_family on every entry of `reads` (read.json's dict).
    An earlier entry whose p_holm or verdict moves keeps the old values in its `revised` list. Returns the ids revised.
    AMBIG: 'read in the same month' = the month of the read POINT (cut session), not of the day `read` was run: the run day cannot move an entry into or out of a family.
    AMBIG: an entry with no trade at its read stays in its family with p = 1 ('NO TRADES')."""
    mon = lambda r: (r.get('cut') or r.get('read_at') or '')[:7]; revised = []  # noqa: E731
    for m in sorted({mon(r) for r in reads.values()}):
        fam = sorted(i for i, r in reads.items() if mon(r) == m)
        for i, ph in zip(fam, NM.V.holm([reads[i]['p'] for i in fam])):
            r = reads[i]; ph = float(ph); v = verdict_of(r['mean_net'], ph) if r['mean_net'] is not None else 'NO TRADES'
            if 'p_holm' in r and (r['p_holm'] != ph or r.get('verdict') != v):
                r.setdefault('revised', []).append(dict(at=today or str(datetime.date.today()), p_holm_was=r['p_holm'], verdict_was=r.get('verdict'), family_was=r.get('holm_family'))); revised.append(i)
            r.update(p_holm=ph, verdict=v, holm_family=fam)
    return revised


def verdict_of(mean, p_holm):
    """'Holding up' = mean net > 0 with a one-sided day-block p < 0.10 after Holm over the entries read together; 'not holding up' = mean net < 0; anything else stays tracked."""
    if mean > 0 and p_holm < 0.10:
        return 'HOLDING UP'
    return 'NOT HOLDING UP' if mean < 0 else 'IN BETWEEN: keep tracking (mean above zero, not significant)'


def read(force_ids=None):
    Z = pd.read_parquet(LOG); sess = load_sessions(os.path.join(OUT, SESSIONS_NAME)); done = json.load(open(READ_JSON)) if os.path.exists(READ_JSON) else {}
    due = [i for i in due_entries(Z, sess) if i not in done and (not force_ids or i in force_ids)]
    if not due:
        sys.exit('refused: no entry is due (count and weeks), or its one read is already done')
    payload = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. NQ {", ".join(due)}', kind='FORWARD', tests=len(due), script='scripts/edge_plan/tracking_tournament.py', prereg=PREREG, claimSlug=FAMILY, ref=f'{FAMILY}_read_{"_".join(due)}',
                   label=f'Row 431: the tracking tournament read of {", ".join(due)} (mean net $ a trade > 0, one-sided day-block p on the sample fixed at each read point, Holm over the entries whose read falls in the same month)', notes={})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(payload)], cwd=ROOT, capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']; stats = {}
    for i in due:
        stats[i] = dict(read_stats(Z, sess, i), look=look, read_at=str(datetime.date.today()))
    done.update(stats); revised = apply_holm(done); json.dump(done, open(READ_JSON, 'w'), indent=1)
    print(json.dumps(dict(read={i: done[i] for i in due}, earlier_reads_revised_by_this_month_family={i: done[i] for i in revised if i not in due}), indent=1))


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
        fr = squeeze_frames(cs, first, '2026-12-31'); caus = {n: _st_causal(cs, n) for n in ('1h', '4h')}
    finally:
        SFC.S_FIRST = old_s
    chk('squeeze_frames (research part_s + walk + trades_from) on synthetic bars: only sessions from FORWARD_FROM are traded, columns as the log expects', all(len(f) and (f.trade_date >= first).all() and set(f.columns) >= {'entry', 'trade_date', 'net_usd', 'session'} for f in fr.values()))
    bad = {e: _st_rewalk(fr[e], cs, n, m) for e, n, m in (('T1', '1h', 60), ('T2', '4h', 240))}
    chk(f'no entry before its signal bar close, part 1: every synthetic T1 / T2 trade ({len(fr["T1"])} / {len(fr["T2"])}) re-walked by separate code from the minute table (entry = the OPEN of the minute that starts at a bar close of its timeframe, '
        'stop first, gap at the open, 12 bars / flat clock, $2 a point - $4, next entry not before the last exit) gives the same points and dollars', bad == {'T1': 0, 'T2': 0})
    chk('no entry before its signal bar close, part 2: changing every minute from one signal\'s entry minute on leaves that signal and all earlier ones identical (date, minute, side, ATR), and does change later ones (the test can fail)',
        all(c == (True, True) for c in caus.values()))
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
    # ---- review fixes (2026-12-09): known gaps from the csv's real state, drift checks, the fixed read sample + Holm by month, the tick-gap skip
    kd = tempfile_dir(); kp = os.path.join(kd, 'f.csv'); g0 = known_gaps(kp, '2026-12-10'); open(kp, 'w').write('event_date,release_et\n'); g1 = known_gaps(kp, '2026-12-10')
    open(kp, 'w').write('event_date,release_et\n2026-12-09,14:00\n2027-01-27,14:00\n'); g2 = known_gaps(kp, '2026-12-10'); g3 = known_gaps(kp, '2027-02-01')
    chk('known gaps come from the forward FOMC csv as it is: missing or header-only = one note (no rows); filled past today = no note; a list that ended before today = one note naming its last date',
        len(g0) == 1 and 'no rows' in g0[0] and g1 == g0 and g2 == [] and len(g3) == 1 and '2027-01-27' in g3[0] and build_board({e['id']: Fr.iloc[0:0] for e in ENTRIES}, {}, {}, {})['knownGaps'] == known_gaps())
    cur = rule_manifest(); fz = json.loads(json.dumps(cur)); d0 = manifest_drift(fz, cur); fz['files']['next_move_seq.py'] = 'x'; fz['files'].pop('tape_burst.py'); fz['squeeze']['bb'] = 99; d1 = manifest_drift(fz, cur); d2 = manifest_drift(out_dir=kd)
    chk('code drift: the freeze manifest equal to the code = []; a changed hash, a file missing from the freeze and a changed constant are each named; an unreadable freeze file is a visible entry, not a pass',
        d0 == [] and d1 == ['next_move_seq.py', 'tape_burst.py', 'constants: squeeze'] and len(d2) == 1 and 'could not be read' in d2[0])
    so = {'T1': ['2026-12-10', '2026-12-11', '2026-12-14']}; sn = {'T1': so['T1'] + ['2026-12-15']}; Zn = pd.concat([Z, Z.iloc[[2]].assign(trade_date='2026-12-15')], ignore_index=True); Zc = Zn.copy(); Zc.loc[1, 'net_usd'] = -6.0
    h0 = history_diff(Z, so, Zn, sn); h1 = history_diff(Z, so, Zc, sn); h2 = history_diff(Z, so, pd.concat([Zn, Zn.iloc[[0]].assign(m_in=500.0)], ignore_index=True), sn); h3 = history_diff(Z, so, Z.iloc[:2], {'T1': so['T1'][:2]})
    chk('history diff: a new session appended = no change; one altered shown trade = count 1 with its date; a trade added to a logged session = count 1; a logged session no longer scored = listed as dropped, its trade counted',
        h0 == dict(count=0, dates=[], entries=[], sessionsDropped=[]) and h1 == dict(count=1, dates=['2026-12-11'], entries=['T1'], sessionsDropped=[]) and (h2['count'], h2['dates']) == (1, ['2026-12-10'])
        and h3 == dict(count=1, dates=['2026-12-14'], entries=['T1'], sessionsDropped=['T1 2026-12-14']))
    hd = tempfile_dir(); c0 = history_check(Z, so, hd); Z.to_parquet(os.path.join(hd, 'log.parquet')); pd.DataFrame([dict(entry='T1', date=x) for x in so['T1']]).to_parquet(os.path.join(hd, SESSIONS_NAME))
    c1 = history_check(Zc, sn, hd, datetime.datetime(2026, 12, 15, 20, 40)); Zc.to_parquet(os.path.join(hd, 'log.parquet')); c2 = history_check(Zc, sn, hd); open(os.path.join(hd, HISTORY_NAME), 'w').write('{'); c3 = history_check(Zc, sn, hd)
    bd = build_board({e['id']: Fr.iloc[0:0] for e in ENTRIES}, {}, {}, {}, dict(codeChanged=d1, historyChanged=c1))
    chk('history check (as `log` runs it, before the overwrite): no log yet = clean; a changed shown trade is recorded, the old log file is kept, and the board keeps the line on later clean runs (thisRun 0); a broken record file shows as an error, never a crash',
        c0['count'] == 0 and c0['runs'] == 0 and c1['count'] == 1 and c1['thisRun'] == 1 and c1['dates'] == ['2026-12-11'] and c1['lastAt'] == '2026-12-15 20:40:00' and os.path.exists(os.path.join(hd, 'log_before_20261215_204000.parquet'))
        and c2['count'] == 1 and c2['thisRun'] == 0 and c2['runs'] == 1 and 'error' in c3 and bd['codeChanged'] == d1 and bd['historyChanged']['count'] == 1 and bool(json.dumps(bd, default=float)))
    sA = [x.strftime('%Y-%m-%d') for x in pd.bdate_range('2026-12-10', '2027-03-31')]; sB = [x.strftime('%Y-%m-%d') for x in pd.bdate_range('2026-12-10', '2027-06-30')]; rgr = np.random.default_rng(4)
    Zr = pd.DataFrame(dict(entry='T1', trade_date=sB, net_usd=rgr.normal(3, 40, len(sB)))); Zh = Zr.iloc[::2]; cA = read_cut('T1', sA, Zr.trade_date[Zr.trade_date <= sA[-1]]); cH = read_cut('T1', sB, Zh.trade_date)
    rA = read_stats(Zr[Zr.trade_date <= sA[-1]], {'T1': sA}, 'T1'); rB = read_stats(Zr, {'T1': sB}, 'T1'); same = {k: v for k, v in rA.items() if k != 'trades_after_cut_not_used'} == {k: v for k, v in rB.items() if k != 'trades_after_cut_not_used'}
    chk('read sample: 60 trades reached before 13 weeks = cut at the first session on or after 2027-03-11; a slow entry = cut at the session of its 60th trade; T2 = first session on or after 2027-06-10, none before; '
        'the read run 3 months later gives the SAME n, mean and p (later trades are counted as not used)',
        cA == '2027-03-11' and cH == Zh.trade_date.iloc[59] and cH > '2027-03-11' and read_cut('T2', sB, []) == '2027-06-10' and read_cut('T2', sA, []) is None and same and rA['n'] == sA.index('2027-03-11') + 1
        and rB['trades_after_cut_not_used'] == len(sB) - rA['n'] and rA['sessions'] == rA['n'] and 0 < rA['p'] < 1)
    rd = {'T1': dict(cut='2027-03-11', p=0.06, mean_net=2.0)}; v0 = apply_holm(rd, 'a'); first_v = (rd['T1']['p_holm'], rd['T1']['verdict']); rd['T3'] = dict(cut='2027-03-25', p=0.07, mean_net=1.0); rd['T2'] = dict(cut='2027-06-10', p=1.0, mean_net=None); v1 = apply_holm(rd, 'b')
    chk('Holm by read month: T1 read alone in March = its own p (holding up); T3 read later the SAME month joins the family, both get Holm over 2 (0.12), T1\'s earlier verdict is revised and the old one kept; a June read is its own family; no trades = NO TRADES',
        v0 == [] and first_v == (0.06, 'HOLDING UP') and v1 == ['T1'] and abs(rd['T1']['p_holm'] - 0.12) < 1e-12 and abs(rd['T3']['p_holm'] - 0.12) < 1e-12 and rd['T1']['verdict'].startswith('IN BETWEEN')
        and rd['T1']['revised'] == [dict(at='b', p_holm_was=0.06, verdict_was='HOLDING UP', family_was=['T1'])] and rd['T1']['holm_family'] == ['T1', 'T3'] and rd['T2']['holm_family'] == ['T2'] and rd['T2']['verdict'] == 'NO TRADES' and apply_holm(rd, 'c') == [])
    sd = tempfile_dir(); P = lambda n: os.path.join(sd, n)  # noqa: E731
    s0 = side_logs(P('a.json'), P('a.jsonl'), P('b.json')); open(P('bad.json'), 'w').write('{'); open(P('lst.json'), 'w').write('[]')
    json.dump(dict(updated='2026-12-12 20:00', forward_from='2026-12-11', sessions=2, counts=dict(long=dict(unfinished=3, finished=4, unmatched=1), short=dict(unfinished=0, finished=2, unmatched=0)), read_rule='r', read_due='2027-03-11', status='ok', error=None), open(P('u_ok.json'), 'w'))
    json.dump(dict(updated='x', counts={}, status='error', error='bars stale'), open(P('u_err.json'), 'w'))
    json.dump(dict(updated_et='t', first_scored_day='2026-12-11', read1_due='2027-06-11', read2_due='2027-12-10', readers=dict(claude=dict(id='T10', name='Claude', calls=5, missed=1, late=0, invalid=2, degraded=1, hit_rate=0.9, total_net=99.0), gemini=dict(id='T11', name='Gemini', calls=4, missed=2, late=1, invalid=0, degraded=0))), open(P('l_ok.json'), 'w'))
    rj = [dict(reader='claude', date='2026-12-11', on_time=True, status='ok', test=False), dict(reader='claude', date='2026-12-12', on_time=False, status='ok', test=False), dict(reader='gemini', date='2026-12-11', on_time=True, status='api_error', test=False), dict(reader='gemini', date='2026-12-10', on_time=True, status='ok', test=True)]
    open(P('r.jsonl'), 'w').write('\n'.join(json.dumps(x) for x in rj) + '\n'); open(P('r_test.jsonl'), 'w').write(json.dumps(rj[3]) + '\n')
    u_ok, u_err, u_bad, u_lst = (_unf_side(P(n)) for n in ('u_ok.json', 'u_err.json', 'bad.json', 'lst.json')); l_ok = _llm_side(P('l_ok.json'), P('a.jsonl')); l_rj = _llm_side(P('a.json'), P('r.jsonl')); l_t = _llm_side(P('a.json'), P('r_test.jsonl')); l_bad = _llm_side(P('bad.json'), P('r.jsonl'))
    chk('side logs: a missing file = "not started" (both logs); an unreadable or non-object file = status error with the reason (never a pass); an error board keeps its own error text; an ok board gives counts only; '
        'the LLM log counts ok-on-time / late / errors from reads.jsonl without test records and shows no hit rate or dollars; the board is JSON-serialisable',
        s0['llmDayRead']['status'] == 'not started' and s0['unfinishedBreak'] == dict(status='not started') and u_bad['status'] == 'error' and 'could not be read' in u_bad['error'] and u_lst['status'] == 'error'
        and u_err['status'] == 'error' and u_err['error'] == 'bars stale' and u_ok['status'] == 'ok' and u_ok['counts']['long'] == dict(unfinished=3, finished=4, unmatched=1) and u_ok['readDue'] == '2027-03-11' and 'error' not in u_ok
        and l_ok['status'] == 'ok' and [r['ok'] for r in l_ok['readers']] == [5, 4] and l_ok['readers'][0]['errors'] == 2 and l_ok['read2Due'] == '2027-12-10' and not any(k in json.dumps(l_ok) for k in ('hit_rate', 'total_net', 'net_usd'))
        and l_rj['status'] == 'ok' and l_rj['firstRead'] == '2026-12-11' and [(r['ok'], r['late'], r['errors']) for r in l_rj['readers']] == [(1, 1, 0), (0, 0, 1)] and l_t['status'] == 'not started' and l_bad['status'] == 'error'
        and bool(json.dumps(side_logs(P('l_ok.json'), P('a.jsonl'), P('u_ok.json')), default=float)) and 'sideLogs' in build_board({e['id']: Fr.iloc[0:0] for e in ENTRIES}, {}, {}, {}))
    json.dump(dict(status='ok', updated='u', forward_from='2026-12-11', sessions=3, glx_breaks=9, fires=2, verdict='NOT_DECIDED', bar=20.0, n_max_sessions=270, skipped={'2026-12-12': 'skip: x'}, usd_hidden=5.0), open(P('box_ok.json'), 'w'))
    bx = side_logs(P('a.json'), P('a.jsonl'), P('b.json'), P('box_ok.json'))['boxBreak']; bm = side_logs(P('a.json'), P('a.jsonl'), P('b.json'), P('nobox.json'))['boxBreak']; be = side_logs(P('a.json'), P('a.jsonl'), P('b.json'), P('bad.json'))['boxBreak']
    chk('box-break side log (row 454): counts + verdict only (a stray dollar field is dropped), missing = not started, unreadable = error',
        bx == dict(status='ok', updated='u', forwardFrom='2026-12-11', sessions=3, glxBreaks=9, fires=2, verdict='NOT_DECIDED', bar=20.0, nMax=270, skipped=1) and bm == dict(status='not started') and be['status'] == 'error')
    json.dump(dict(status='ok', updated='u', forward_from='2026-12-14', sessions=4, rth_breaks=6, flow_agrees=5, fires=2, pulled_described=3, no_book=0, verdict='NOT_DECIDED', bar=20.0, n_max_sessions=305, skipped={}, usd=7.0, gold_usd=9.0), open(P('tu_ok.json'), 'w'))
    sl = lambda n: side_logs(P('a.json'), P('a.jsonl'), P('b.json'), P('nobox.json'), P(n))['tussleBook']  # noqa: E731
    tu, tm, te = sl('tu_ok.json'), sl('notu.json'), sl('bad.json')
    chk('tussle side log (row 468): counts + verdict only (stray dollar fields dropped), missing = not started, unreadable = error',
        tu == dict(status='ok', updated='u', forwardFrom='2026-12-14', sessions=4, rthBreaks=6, flowAgrees=5, fires=2, pulled=3, noBook=0, verdict='NOT_DECIDED', bar=20.0, nMax=305, skipped=0)
        and 'usd' not in json.dumps(tu) and tm == dict(status='not started') and te['status'] == 'error')
    json.dump(dict(status='ok', updated='u', forward_from='2026-12-14', sessions=5, inside_entries=4, hour10=2, news_skipped=1, fires=1, verdict='NOT_DECIDED', bar=20.0, n_max_sessions=2500, skipped={}, usd=7.0), open(P('t10_ok.json'), 'w'))
    s10 = lambda n: side_logs(P('a.json'), P('a.jsonl'), P('b.json'), P('nobox.json'), P('notu.json'), P(n))['tussle10']  # noqa: E731
    t1, t2, t3 = s10('t10_ok.json'), s10('not10.json'), s10('bad.json')
    chk('10:00 inside-tussle side log (row 471): counts + verdict only (stray dollar field dropped), missing = not started, unreadable = error',
        t1 == dict(status='ok', updated='u', forwardFrom='2026-12-14', sessions=5, insideEntries=4, hour10=2, newsSkipped=1, fires=1, verdict='NOT_DECIDED', bar=20.0, nMax=2500, skipped=0)
        and 'usd' not in json.dumps(t1) and t2 == dict(status='not started') and t3['status'] == 'error')
    g = _st_tick_gap()
    chk(f'tick gap (finding 4): one evening file ends early -> that session waits for ticks, the next is skipped (pending {g["pending"]}), but it STAYS in the 500V frame, so the session after it ({g["day"]}) is built on its true previous day: '
        f'its {g["n_ep"]} touch episodes and its T3 / T4 trades equal the full-store run', g['ok'])
    print(f'{sum(res)}/{len(res)} checks passed'); sys.exit(0 if all(res) else 1)


def _st_rewalk(f, cs, tfn, tfm):
    """Selftest: trades of frame f that a SEPARATE walk of the synthetic minute table (every minute present, so minute m of a session sits at off + m) does not reproduce."""
    M, S, B = cs['M'], cs['S'], cs['tf'][tfn]; offs = dict(zip(S.date, S.off)); ends = set(zip(B['dm'].astype(int).tolist(), B['m_end'].astype(int).tolist())); bad = 0; prev = {}
    for r in f.itertuples():
        m0 = int(r.m_in); off = int(offs[r.trade_date]); i0 = off + m0; i1 = min(i0 + min(12 * tfm, (1310 if 930 <= m0 < 1310 else 1379) - m0), off + 1380); e = M['o'][i0]; stop, tgt = e - r.side * r.atr_pts, e + r.side * r.atr_pts; g = None; jx = i1 - 1
        for j in range(i0, i1):
            adv, fav = (M['l'][j], M['h'][j]) if r.side == 1 else (M['h'][j], M['l'][j])
            if j > i0 and r.side * (M['o'][j] - stop) <= 0:
                g = r.side * (M['o'][j] - e)
            elif r.side * (adv - stop) <= 0:
                g = -r.atr_pts
            elif r.side * (fav - tgt) >= 0:
                g = r.atr_pts
            if g is not None:
                jx = j; break
        g = r.side * (M['c'][i1 - 1] - e) if g is None else g
        ok = abs(g - r.gross_pts) < 1e-9 and abs(2 * g - 4 - r.net_usd) < 1e-9 and (day_ord(r.trade_date), m0) in ends and int(M['m'][i0]) == m0 and m0 >= prev.get(r.trade_date, -1)
        bad += not ok; prev[r.trade_date] = int(M['m'][jx]) + 1
    return bad


def _st_causal(cs, tfn):
    """Selftest: (signals up to the middle signal are unchanged when every minute from its entry minute on is altered, later signals do change)."""
    sg = SFC.part_s(cs, tfn)[0]['S1']; cut = int(sg['i0'][len(sg['dm']) // 2]); M2 = {k: v.copy() for k, v in cs['M'].items()}; n = len(M2['c']) - cut; sh = 40 + np.cumsum(np.random.default_rng(11).normal(0, 3, n))
    for k in 'ohlc':
        M2[k][cut:] = M2[k][cut:] + sh
    M2['h'][cut:] += np.abs(sh) * 0.01; M2['v'][cut:] = M2['v'][cut:][::-1].copy()
    s2 = SFC.part_s(dict(M=M2, S=cs['S'], tf={tfn: NM.time_bars_full(tfn, M2, cs['S'])}, SA=cs['SA']), tfn)[0]['S1']; a, b = sg['i0'] <= cut, s2['i0'] <= cut; cols = ('dm', 'm_in', 'side', 'atr', 'i0')
    same = int(a.sum()) == int(b.sum()) and a.sum() > 0 and all(np.array_equal(sg[k][a], s2[k][b]) for k in cols)
    bites = not (len(sg['dm']) == len(s2['dm']) and all(np.array_equal(sg[k], s2[k]) for k in cols)); return bool(same), bool(bites)


def _st_tick_store(tmp, seed=7):
    """Selftest: a synthetic tick store (8 sessions, files per ET calendar day + meta, as the tick job writes them) under tmp/ticks/NQ and the minute context built from the SAME ticks. Returns (sessions, ctx, write_meta(short_day))."""
    tdir = os.path.join(tmp, 'ticks', 'NQ'); os.makedirs(tdir, exist_ok=True); rg = np.random.default_rng(seed); sessions = [d.strftime('%Y-%m-%d') for d in pd.bdate_range('2026-12-01', '2026-12-10')]; px0 = 25000.0; cal = {}; mins = []
    for d in sessions:
        a, b = ST.session_open_utc_us(d), ST.session_close_utc_us(d); r0, r1 = a + 55800 * 10**6, a + 79200 * 10**6; ts = np.sort(np.concatenate([rg.integers(a, r0, 15000), rg.integers(r0, r1, 45000), rg.integers(r1, b, 3000)])); n = len(ts)
        px = px0 + np.cumsum(rg.choice([-0.25, 0.0, 0.25], n, p=[0.2, 0.6, 0.2])) + 8 * np.sin(np.linspace(0, 9, n)); px = np.round(px / 0.25) * 0.25; px0 = float(px[-1])
        T = pd.DataFrame(dict(ts_us=ts, price=px, size=rg.geometric(0.35, n).astype(np.int64), side=np.where(rg.random(n) < 0.5 + 0.2 * np.sign(np.r_[0, np.diff(px)]), 1, -1).astype(np.int8)))
        T['cd'] = pd.to_datetime(T.ts_us, unit='us', utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d')
        for cd, g in T.groupby('cd'):
            cal.setdefault(cd, []).append(g[['ts_us', 'price', 'size', 'side']])
        mm = T.assign(m=(T.ts_us - a) // 60_000_000, bv=np.where(T.side < 0, T['size'], 0), av=np.where(T.side > 0, T['size'], 0)).groupby('m')
        mb = pd.DataFrame(dict(open=mm.price.first(), high=mm.price.max(), low=mm.price.min(), close=mm.price.last(), volume=mm['size'].sum(), bid_volume=mm.bv.sum(), ask_volume=mm.av.sum())).reset_index()
        mb['ts_utc'] = pd.to_datetime(a + mb.m * 60_000_000, unit='us', utc=True); mb['contract'] = 'NQZ26'; mb['trade_date'] = pd.Timestamp(d); mins.append(mb.drop(columns='m'))
    last = {}
    for cd, parts in cal.items():
        g = pd.concat(parts).sort_values('ts_us'); g.to_parquet(os.path.join(tdir, cd + '.parquet'), index=False); last[cd] = (int(g.ts_us.iloc[0]), int(g.ts_us.iloc[-1]))

    def write_meta(short=None):
        for cd, (f0, f1) in last.items():
            json.dump(dict(date=cd, code='NQZ26', first_ts_us=f0, last_ts_us=f1 - (3600 * 10**6 if cd == short else 0)), open(os.path.join(tdir, cd + '.meta.json'), 'w'))
    t = pd.concat(mins).set_index('ts_utc'); roll = pd.DataFrame(dict(trade_date=pd.to_datetime(sessions), contract='NQZ26', front_has_bars=True, thin_front=False)); M, S, partial = live_minutes(t, roll)
    return sessions, dict(M=M, S=S, tf=build_time_bars(M, S), raw=raw_frame(t), partial=partial, SA=SFC.session_arrays(S)), write_meta


def _st_tick_gap():
    """Selftest of the tick-gap skip: forward days s4..s7; the calendar file of s4 is marked an hour short, so s5's evening is incomplete (s5 waits), s6 is skipped (its previous session has no ticks), s7 is scored."""
    import shutil  # noqa: PLC0415
    tmp = tempfile_dir(); keep = (TB.TICKS, NM.SM, ST.TICKS); orig = level_episodes; seen = {}; out = {}

    def spy(c_, days_all, first_, last_, skip=()):
        fr_, ep = orig(c_, days_all, first_, last_, skip=skip); seen.update(days=sorted(set(fr_.date)), ep=ep); return fr_, ep
    try:
        ss, ctx, write_meta = _st_tick_store(tmp); TB.TICKS = os.path.join(tmp, 'ticks', 'NQ'); NM.SM = tmp; globals()['level_episodes'] = spy; day = ss[7]
        for tag, short in (('full', None), ('gap', ss[4])):
            write_meta(short); fr_, feed = level_frames(ctx, ss[4], ss[-1]); ep = seen['ep']; cols = ['m_in', 'side', 'gross_pts', 'net_usd', 'exit', 'atr_pts']
            out[tag] = dict(pending=feed['pending_days'], days=seen['days'], ep=sorted(map(tuple, ep[ep.date == day][['bar', 'level', 'side', 'end_sec']].to_numpy().tolist())), ep_days=sorted(set(ep.date)),
                            tr={k: v[v.trade_date == day][cols].to_numpy().tolist() for k, v in fr_.items()}, tr_days=sorted(set(d for v in fr_.values() for d in v.trade_date)))
    finally:
        TB.TICKS, NM.SM, ST.TICKS = keep; globals()['level_episodes'] = orig; shutil.rmtree(tmp, ignore_errors=True)
    f, g = out['full'], out['gap']
    ok = (f['pending'] == [] and g['pending'] == [ss[5], ss[6]] and ss[6] in g['days'] and ss[5] not in g['days'] and not ({ss[5], ss[6]} & set(g['ep_days'] + g['tr_days'])) and len(f['ep']) > 0 and g['ep'] == f['ep'] and g['tr'] == f['tr']
          and day in g['ep_days'])
    return dict(ok=bool(ok), pending=g['pending'], day=day, n_ep=len(f['ep']))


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
