"""Row 432: the context model, trained on every market we have. FROZEN spec: docs/CONTEXT_MODEL_MULTIMARKET_PREREG_20261209.md (family context_model_20261209, 12 counted tests, Holm 0.10).
Row 429's code is REUSED, not copied (hr-022): next_move_seq.py (A: minute rows, fill_session, time bars, features, barrier label / trade walk, isotonic Calibrator, tau, fires, one position at a time,
shuffled-day null, cell_stats, Holm / verdict) and next_move_seq_nn.py (NN: SeqNet, train_net). New here: 8 markets' minute tables, the context groups 2-7, pooled training, per-market calibration / tau,
CtxNet (SeqNet + context at the head), the run stage.  Any resolved ambiguity is marked `AMBIG:` and listed in the hand-off report.
Stages (argv[1]):  selftest  synthetic checks only.   build  inputs only, OUTCOME-FREE summary (no label is computed).   check  OUTCOME-FREE: pool / minute-cache integrity, costs, look state (no label).
  run  logs ONE look (12 tests) then labels + models + test (DO NOT run before review). `run` REFUSES to start once result_partial.json / result.json exists; `run --rerun-look "<label>"` logs a NEW look.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/context_model.py <stage>      (any other argument: usage, nothing runs)
Review fixes 2026-12-10 (all at run time; the pool files are unchanged): dead-column rule in both learners + zero-init market embedding, per-market costs, cache integrity + label-cache key, powered notes,
frozen-model manifest + golden rows + verify_frozen, look-reuse guard.
Hard guard: nothing after 2020-12-31 is read (parquet reads carry the upper bound; the panel / roll tables are filtered at read)."""
import contextlib
import functools
import glob
import hashlib
import json
import os
import pickle
import re
import shutil
import sys
import tempfile
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import next_move_seq as A  # noqa: E402  (ONE implementation of the shared pipeline, hr-022)
import next_move_seq_nn as NN  # noqa: E402
import torch  # noqa: E402
import torch.nn as nn  # noqa: E402
import torch.nn.functional as Fn  # noqa: E402

ST, LA, V = A.ST, A.LA, A.V
FAMILY, PREREG = 'context_model_20261209', 'docs/CONTEXT_MODEL_MULTIMARKET_PREREG_20261209.md'
OUTD = os.path.join(REPO, 'scratch', 'edge_plan', 'context_model'); FROZEN = os.path.join(OUTD, 'frozen')
SM = os.path.join(REPO, 'scratch', 'stat_model'); QROLL = os.path.join(REPO, 'scratch', 'quant', 'roll'); PANEL = os.path.join(REPO, 'scratch', 'quant', 'panel')
MARKETS = ['NQ', 'ES', 'RTY', 'ZN', '6E', 'CL', 'GC', 'VX']; TRADED = ['NQ', 'ES', 'RTY']; TFS = ('1h', '4h'); W, NF = A.W, A.NF
VAULT_ROOTS = {'NQ', 'ES', 'ZN', '6E', 'VX'}                    # roots with a scratch/stat_model/bars_1m_vault copy; their bars_1m rows are read only from VAULT_END on (wl-131)
UPPER_UTC = pd.Timestamp('2021-01-01', tz='UTC')                 # hard guard pushed into every parquet read: trade date 2020-12-31 ends 22:00 UTC that day
_SPECS = json.load(open(os.path.join(REPO, 'scripts', 'quant', 'contract_specs.json')))['roots']
# tick (data resolution; the ATR floor is 4 ticks, hr-044: NQ 1.0 point as in row 429). AMBIG: CL 0.01 and GC 0.10 are the CME ticks (contract_specs.json has no CL / GC entry).
TICK = {r: _SPECS[r]['full']['tick'] for r in _SPECS}; TICK.update(CL=0.01, GC=0.10)
USD_PT = {r: float(_SPECS[r]['micro']['usd_per_point']) for r in TRADED}      # MNQ 2, MES 5, M2K 5 (hr-005; contract_specs.json micro)
# Review fix 5. AMBIG: replaces the prereg's flat $4 / $7 (MNQ's formula applied to every market): round trip = $2 commission + slip ticks a side x 2 sides at the MICRO's own tick value
# (MNQ 0.25 x $2 = $0.50, MES 0.25 x $5 = $1.25, M2K 0.10 x $5 = $0.50) -> base (2 ticks) / stress (5 ticks): NQ $4 / $7, ES $7 / $14.50, RTY $4 / $7. Commission = LA.COMM for all three
# (contract_specs.json: MES / M2K $2 PROVISIONAL). server/config/instruments.js lists MNQ and MES ($ / point, commission) with no tick field and has no M2K: ticks come from contract_specs.json.
MICRO_TICK = {r: float(_SPECS[r]['micro']['tick']) for r in TRADED}; TICK_USD = {r: MICRO_TICK[r] * USD_PT[r] for r in TRADED}
assert all(float(_SPECS[r]['micro']['commission_rt_usd']) == LA.COMM for r in TRADED), 'a micro commission differs from LA.COMM: per-market costs need it'
COST = {r: {'base': LA.COMM + 2 * LA.SLIP_BASE * TICK_USD[r], 'stress': LA.COMM + 2 * LA.SLIP_STRESS * TICK_USD[r]} for r in TRADED}
ROLL_PATH = {r: os.path.join(QROLL, f'roll_{r}.parquet') for r in ('NQ', 'ES', 'RTY', 'ZN', '6E')}; ROLL_PATH.update(CL=os.path.join(SM, 'roll_CL.parquet'), GC=os.path.join(SM, 'roll_GC.parquet'))
NPERM = A.N_PERM


def cutoff_ts():
    return pd.Timestamp(A.guard_date(A.LAST_OK))


@contextlib.contextmanager
def market_ctx(root):
    """Row 429's feature / sample code has two NQ constants: the ATR floor in the features (LA.TICK, one tick) and the tradability floor MIN_ATR_PTS (4 ticks). For another market both are its own ticks;
    for NQ the values are identical to row 429's (0.25 / 1.0)."""
    a0, t0 = A.MIN_ATR_PTS, LA.TICK; A.MIN_ATR_PTS, LA.TICK = 4 * TICK[root], TICK[root]
    try:
        yield
    finally:
        A.MIN_ATR_PTS, LA.TICK = a0, t0


@contextlib.contextmanager
def cost_ctx(root):
    """Per-market round-trip cost for row 429's net / break-even code (not edited, hr-022): LA.cost_usd reads LA.TICK x LA.PT_USD (the $ of one tick) and A.cell_stats reads A.COSTS['base'] at call time.
    Inside: the micro's own tick and $ a point, A.COSTS = COST[root]. Restored on exit (NQ's values are row 429's own: 0.25, 2.0, $4 / $7). Every A.cell_stats / A.net_pts of a market runs inside it."""
    saved = LA.TICK, LA.PT_USD, A.COSTS; LA.TICK, LA.PT_USD, A.COSTS = MICRO_TICK[root], USD_PT[root], dict(COST[root])
    try:
        yield
    finally:
        LA.TICK, LA.PT_USD, A.COSTS = saved


# ------------------------------------------------------------------ the panel's VX daily series (via panel.py's flags; nothing after 2020-12-31 is read)
def vx_panel():
    """scripts/quant/panel.py's daily_VX with its `sealed` rows dropped and its `vault` rows ALLOWED (the prereg trains from 2010-10; user's go in row 429 Addendum 1), read with the date bound pushed down.
    Columns used: contract (front month), mark, avail_utc (cv-118: usable from that instant), px_ratio (same-contract chain), n_min."""
    t = pq.read_table(os.path.join(PANEL, 'daily_VX.parquet'), filters=[('trade_date', '<=', cutoff_ts())]).to_pandas()
    t = t[~t.sealed]; assert t.index.max() <= pd.Timestamp(A.LAST_OK); return t


def vx_arrays(d):
    """avail minute (epoch minutes, sorted), VX front level, ln change of px_ratio over 5 marks (the same-contract chain: a roll is never a change). Rows without a mark are skipped."""
    d = d[d['mark'].notna() & d['avail_utc'].notna()].sort_values('avail_utc')
    av = ((d['avail_utc'].dt.tz_convert('UTC').dt.tz_localize(None) - pd.Timestamp('1970-01-01')) // pd.Timedelta('1min')).to_numpy('int64')
    lr = np.log(d['px_ratio'].to_numpy(float)); chg = np.r_[np.full(5, np.nan), lr[5:] - lr[:-5]]
    return dict(avail=av, level=d['mark'].to_numpy(float), chg5=chg)


# ------------------------------------------------------------------ minute tables for any root (row 429's build_minutes, parameterised by root)
def front_table_root(root):
    if root == 'VX':
        d = vx_panel(); ft = pd.DataFrame(dict(trade_date=d.index, contract=d['contract'].to_numpy(), thin_front=False, front_has_bars=(d['n_min'].fillna(0) > 0).to_numpy()))
    else:
        ft = pq.read_table(ROLL_PATH[root], columns=['trade_date', 'contract', 'front_has_bars', 'thin_front'], filters=[('trade_date', '<=', cutoff_ts())]).to_pandas()
    return ft[(ft.trade_date >= A.START) & (ft.trade_date <= A.guard_date(A.LAST_OK))].reset_index(drop=True)


def contract_path_root(root, c):
    """(path, filters, folder). Vault file when the contract exists there; else the live-store file, read ONLY from VAULT_END on for the vault roots (never its vault-year rows). RTY / CL / GC have no vault copy:
    AMBIG: their bars_1m rows are read from the window start (CL / GC history before 2016 exists only there; RTY has none before 2017-06). Every read carries the 2020-12-31 upper bound."""
    stem = c + ('_FUT_CFE' if root == 'VX' else ''); up = ('ts_utc', '<', UPPER_UTC); v = os.path.join(SM, 'bars_1m_vault', stem + '.parquet'); n = os.path.join(SM, 'bars_1m', stem + '.parquet')
    if os.path.exists(v):
        return v, [up], 'vault'
    if os.path.exists(n):
        return n, ([up, ('ts_utc', '>=', pd.Timestamp(A.VAULT_END + ' 23:59:59', tz='UTC'))] if root in VAULT_ROOTS else [up]), 'bars_1m'
    return None, None, None


def build_minutes_root(root):
    """Sessions 2010-10..2020-12-31 of one root as a contiguous-per-session minute table + session table (A.add_session / finish_minutes). Dropped (counted): thin front, no readable front file
    (vault roots: front contract only in bars_1m before 2016-10-03), no rows."""
    ft = front_table_root(root); dropped = {'thin_front': 0, 'no_file_or_vault_only_in_bars_1m': [], 'no_rows': 0, 'front_no_bars': 0}; cols = {k: [] for k in 'dm m o h l c v ask bid pres'.split()}; sess = []; off = 0
    for c, g in ft.groupby('contract', sort=True):
        # thin_front (roll.py) is judged on the session's own FULL-DAY volume: fine for a backtest's day list, but a live entry cannot know it at the open (review finding 7; 2017-2020: holidays + NQ 2020-03-16)
        dropped['front_no_bars'] += int((~g.front_has_bars & ~g.thin_front).sum()); g_ok = g[~g.thin_front & g.front_has_bars]; dropped['thin_front'] += int(g.thin_front.sum())
        dates = pd.DatetimeIndex(g_ok.trade_date); pth, flt, folder = contract_path_root(root, c)
        if not len(dates):
            continue
        if pth is None or (folder == 'bars_1m' and root in VAULT_ROOTS and dates.min() < pd.Timestamp('2016-10-03')):
            late = dates[dates >= pd.Timestamp('2016-10-03')] if pth is not None else pd.DatetimeIndex([])
            dropped['no_file_or_vault_only_in_bars_1m'] += [d.strftime('%Y-%m-%d') for d in dates[~dates.isin(late)]]; dates = late
        if not len(dates):
            continue
        t = A.minute_rows(pq.read_table(pth, columns=['open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'ts_utc'], filters=flt).to_pandas(), dates)
        for d, s in t.groupby('trade_date', sort=True):
            off = A.add_session(cols, sess, off, c, d, s)
        dropped['no_rows'] += int(len(dates) - t.trade_date.nunique())
    if not sess:
        return None, None, dropped
    M, S = A.finish_minutes(cols, sess); assert S.date.max() <= A.LAST_OK, 'guard: a session after the last allowed date was read'; return M, S, dropped


def min_file(root):
    return os.path.join(OUTD, f'min_{root}.npz')


def min_ohlc(root):
    """The minute arrays an outcome walk needs (m o h l c) of one root. NQ comes from row 429's cache (same table)."""
    z = np.load(os.path.join(A.OUTD, 'minutes.npz') if root == 'NQ' else min_file(root)); return {k: z[k] for k in ('m', 'o', 'h', 'l', 'c')}


# ------------------------------------------------------------------ the context groups (2 levels, 3 volatility state, 4 higher-timeframe trend, 5 cumulative flow, 6 other markets, 7 clock); group 1 = own 64 bars
LEVELS = ['pdh', 'pdl', 'pdc', 'onh', 'onl', 'vwap', 'pwh', 'pwl']; XH = (1, 4, 24)
CTX = ([(f'd_{n}', 2) for n in LEVELS] + [('atr_slot', 3), ('datr_ratio', 3), ('vx_level', 3), ('vx_chg5', 3), ('r1', 4), ('r5', 4), ('r20', 4), ('pos20', 4), ('cum_delta', 5), ('delta60', 5)]
       + [(f'x_{m}_{k}', 6) for m in MARKETS for k in XH] + [('to_eom', 7), ('to_opex', 7)])
CI = {n: i for i, (n, _) in enumerate(CTX)}; NX = len(CTX); GROUP_OF = np.array([g for _, g in CTX]); GROUP_NAMES = {1: 'own_bars', 2: 'levels', 3: 'vol_state', 4: 'htf_trend', 5: 'cum_flow', 6: 'other_markets', 7: 'clock_market_id'}
# fixed (not data-derived) centre / scale of every context column for the net: x -> clip((x - centre) / scale, +-6); NaN -> 0 plus a missing mask (AMBIG: chosen from the units, before any label)
_C = {'d_': (0.0, 3.0), 'atr_slot': (1.0, 0.5), 'datr_ratio': (1.0, 0.5), 'vx_level': (np.log(18.0), 0.4), 'vx_chg5': (0.0, 0.15), 'r1': (0.0, 1.0), 'r5': (0.0, 2.0), 'r20': (0.0, 4.0), 'pos20': (0.5, 0.5),
      'cum_delta': (0.0, 0.15), 'delta60': (0.0, 0.15), 'to_eom': (10.0, 8.0), 'to_opex': (10.0, 8.0), 'x_1': (0.0, 1.0), 'x_4': (0.0, 2.0), 'x_24': (0.0, 5.0)}


def _cs(n):
    k = next((k for k in _C if n.startswith(k)), None) if not n.startswith('x_') else 'x_' + n.rsplit('_', 1)[1]; return _C[k]


CTX_CENTER = np.array([_cs(n)[0] for n, _ in CTX], np.float32); CTX_SCALE = np.array([_cs(n)[1] for n, _ in CTX], np.float32)


def sess_tables(M, S):
    """Per-session arrays from the minute table (sessions are contiguous in M): open, high, low, last close, trade-date ordinal, contract code."""
    off, n = S.off.to_numpy(), S.n.to_numpy(); return dict(o=M['o'][off].astype(float), h=np.maximum.reduceat(M['h'], off).astype(float), l=np.minimum.reduceat(M['l'], off).astype(float),
                                                         c=M['c'][off + n - 1].astype(float), ord=S.ord.to_numpy().astype(np.int64), code=S.code.to_numpy(), date=pd.to_datetime(S.date))


def daily_context(T):
    """Per-session context known BEFORE the session starts (only completed sessions enter).
    pdh / pdl / pdc: the previous session's high / low / close, NaN unless the previous session is on the same contract and <= 4 days back (a roll gap is never a level; AMBIG: NaN, not a basis estimate).
    pwh / pwl: the previous ISO week's (trade-date week) high / low, NaN unless that week has >= 3 sessions all on this session's contract.
    pc: previous close if same contract else this session's open; dpts = c - pc (the same-contract change; AMBIG: a roll session's overnight gap is not counted); datr = ATR20 of the daily TR (min 10),
    datr_prior = through the previous session; datr_ratio = datr_prior / median of the 250 ATR20 values before it (min 100); r1 / r5 / r20 = sum of dpts over the last k completed sessions / datr_prior;
    pos20 inputs: cs_prev (chain close of the previous session), lo20 / hi20 (chain-adjusted low / high of the last 20 completed sessions)."""
    n = len(T['c']); code = T['code']; same = np.r_[False, code[1:] == code[:-1]]; gap_ok = np.r_[False, (T['ord'][1:] - T['ord'][:-1]) <= 4]; prev = lambda a: np.r_[np.nan, a[:-1]]
    ok = same & gap_ok; out = {f'p{k}': np.where(ok, prev(T[k0]), np.nan) for k, k0 in (('dh', 'h'), ('dl', 'l'), ('dc', 'c'))}
    pc = np.where(same, prev(T['c']), T['o']); dpts = T['c'] - pc; tr = np.maximum.reduce([T['h'] - T['l'], np.abs(T['h'] - pc), np.abs(T['l'] - pc)])
    datr = pd.Series(tr).rolling(20, min_periods=10).mean(); dprior = datr.shift(1); med = datr.shift(2).rolling(250, min_periods=100).median()
    out['datr_ratio'] = (dprior / med).to_numpy(); cs = pd.Series(np.cumsum(dpts)); csp = cs.shift(1)
    for k in (1, 5, 20):
        out[f'r{k}'] = ((csp - cs.shift(1 + k)) / dprior).to_numpy()
    out['cs_prev'], out['pc'] = csp.to_numpy(), pc; out['hi20'] = pd.Series(cs.to_numpy() + T['h'] - T['c']).shift(1).rolling(20).max().to_numpy(); out['lo20'] = pd.Series(cs.to_numpy() + T['l'] - T['c']).shift(1).rolling(20).min().to_numpy()
    iso = T['date'].dt.isocalendar(); wk = (iso.year.to_numpy().astype(np.int64) * 100 + iso.week.to_numpy().astype(np.int64)); isp = (T['date'] - pd.Timedelta(days=7)).dt.isocalendar(); pwk = isp.year.to_numpy().astype(np.int64) * 100 + isp.week.to_numpy().astype(np.int64)
    g = pd.DataFrame(dict(wk=wk, h=T['h'], l=T['l'], code=code)).groupby('wk'); wt = pd.DataFrame(dict(h=g.h.max(), l=g.l.min(), n=g.size(), nc=g.code.nunique(), code=g.code.first()))
    j = wt.reindex(pwk); okw = (j.n.to_numpy() >= 3) & (j.nc.to_numpy() == 1) & (j.code.to_numpy() == code); out['pwh'] = np.where(okw, j.h.to_numpy(), np.nan); out['pwl'] = np.where(okw, j.l.to_numpy(), np.nan); return out


def minute_running(M, S):
    """Per-minute running session stats (causal: each value uses minutes of the same session up to and including that minute): overnight high / low (minutes before 09:30 ET, fixed after it), session VWAP
    (hlc3 x volume, AMBIG: hlc3 of the minute bar), cumulative delta / cumulative volume (needs side volume on >= 50% of the cumulative volume, else NaN)."""
    sid = np.repeat(np.arange(len(S)), S.n.to_numpy()); h, l, c, v = (M[k].astype(np.float64) for k in ('h', 'l', 'c', 'v')); ov = M['m'] < A.RTH_OPEN_M
    onh = pd.Series(np.where(ov, h, -np.inf)).groupby(sid).cummax().to_numpy(); onl = pd.Series(np.where(ov, l, np.inf)).groupby(sid).cummin().to_numpy()
    onh, onl = np.where(np.isfinite(onh), onh, np.nan), np.where(np.isfinite(onl), onl, np.nan); cs = lambda a: pd.Series(a).groupby(sid).cumsum().to_numpy()
    cv, cpv, cd, cp = cs(v), cs((h + l + c) / 3.0 * v), cs((M['ask'] - M['bid']).astype(np.float64)), cs((M['ask'] + M['bid']).astype(np.float64))
    with np.errstate(invalid='ignore', divide='ignore'):
        return dict(onh=onh, onl=onl, vwap=np.where(cv > 0, cpv / cv, np.nan), cum_delta=np.where((cv > 0) & (cp >= 0.5 * cv), cd / cv, np.nan))


def abs_end_minutes(B):
    """Absolute close time of every bar in epoch minutes (the session's 18:00 ET open + m_end): the one clock all markets are aligned on."""
    u, inv = np.unique(B['dm'], return_inverse=True)
    op = np.array([ST.session_open_utc_us(str(np.datetime64('1970-01-01') + int(x))) for x in u], np.int64) // 60_000_000
    return op[inv] + B['m_end'].astype(np.int64)


def calendar_feats(dm):
    """Trade-date ordinals -> (weekdays left in the month after this one, weekdays to the monthly option expiry = the third Friday of the month, else of the next month). AMBIG: holidays ignored."""
    d = np.asarray(dm).astype('int64').astype('datetime64[D]'); mon = d.astype('datetime64[M]'); eom = np.busday_count(d, (mon + 1).astype('datetime64[D]')) - 1
    f0 = np.busday_offset(mon.astype('datetime64[D]'), 2, roll='forward', weekmask='Fri'); f1 = np.busday_offset((mon + 1).astype('datetime64[D]'), 2, roll='forward', weekmask='Fri')
    return eom.astype(np.float32), np.busday_count(d, np.where(d <= f0, f0, f1)).astype(np.float32)


def bar_context(B, M, S, T, D, R, vx, tfm, ae):
    """Context columns (groups 2-5, 7 and VX) of every bar of one market / timeframe: [n, NX] float32, group 6 left NaN (filled by cross_fill). Bar j's row uses only minutes up to the bar's last minute
    and completed earlier sessions / weeks (daily_context), cv-118 / hr-020. Distances are (close - level) / ATR14 of the sample's own timeframe."""
    n = len(B['c']); X = np.full((n, NX), np.nan, np.float32); atr = B['atr'].astype(np.float64); price = B['c'].astype(np.float64); inv = np.where(atr > 0, 1.0 / np.where(atr > 0, atr, 1.0), np.nan)
    si = np.searchsorted(S.off.to_numpy(), B['gm'], 'right') - 1; ge = B['gm'] + tfm - 1
    lv = dict(pdh=D['pdh'][si], pdl=D['pdl'][si], pdc=D['pdc'][si], onh=R['onh'][ge], onl=R['onl'][ge], vwap=R['vwap'][ge], pwh=D['pwh'][si], pwl=D['pwl'][si])
    for k in LEVELS:
        X[:, CI['d_' + k]] = (price - lv[k]) * inv
    a = pd.Series(atr); mu = a.groupby(B['m_start'], sort=False).transform(lambda s: s.shift(1).rolling(20, min_periods=10).mean()); X[:, CI['atr_slot']] = (a / mu).to_numpy()
    X[:, CI['datr_ratio']] = D['datr_ratio'][si]; j = np.searchsorted(vx['avail'], ae, 'right') - 1; jj = np.maximum(j, 0); fresh = (j >= 0) & ((ae - vx['avail'][jj]) <= 5 * 1440) if len(vx['avail']) else np.zeros(n, bool)
    if len(vx['avail']):
        X[:, CI['vx_level']] = np.where(fresh, np.log(np.maximum(vx['level'][jj], 1e-9)), np.nan); X[:, CI['vx_chg5']] = np.where(fresh, vx['chg5'][jj], np.nan)
    for k in (1, 5, 20):
        X[:, CI[f'r{k}']] = D[f'r{k}'][si]
    rng = D['hi20'][si] - D['lo20'][si]; padj = D['cs_prev'][si] + (price - D['pc'][si]); X[:, CI['pos20']] = np.where(rng > 0, (padj - D['lo20'][si]) / np.where(rng > 0, rng, 1.0), np.nan)
    X[:, CI['cum_delta']] = R['cum_delta'][ge]; ad, pop, vv = (pd.Series(B[k].astype(np.float64)) for k in ('ask', 'bid', 'v')); ad, pop = ad - pop, ad + pop
    rd, rp, rv = (s.rolling(60, min_periods=30).sum().to_numpy() for s in (ad, pop, vv)); X[:, CI['delta60']] = np.where((rp > 0) & (rp >= 0.5 * rv), rd / np.where(rp > 0, rp, 1.0), np.nan)
    X[:, CI['to_eom']], X[:, CI['to_opex']] = calendar_feats(B['dm']); return X


def market_bars(root, tf, M, S, vx):
    """One market / timeframe: row 429's time bars (A.time_bars_full under the market's own ticks) + context + the cross-market ingredients (absolute close, same-contract change chain)."""
    with market_ctx(root):
        B = A.time_bars_full(tf, M, S)
    T = sess_tables(M, S); D = daily_context(T); R = minute_running(M, S); ae = abs_end_minutes(B); X = bar_context(B, M, S, T, D, R, vx, A.TFS[tf], ae)
    atr_pc = A.atr_series(B)[1]; chain = np.cumsum(B['c'].astype(np.float64) - atr_pc)
    return dict(B=B, X=X, ae=ae, chain=chain, tfm=A.TFS[tf])


def cross_cols(me, other, tfm):
    """Group 6 columns of ONE other market as seen from market `me`'s bars: for each bar closing at t, the last bar of `other` that closed at or before t AND within one bar length of t (else the market is
    'not trading' -> NaN); its return over the last 1 / 4 / 24 of ITS bars = same-contract points change / its ATR14. [n, 3]."""
    j = np.searchsorted(other['ae'], me['ae'], 'right') - 1; jc = np.maximum(j, 0); fresh = (j >= 0) & ((me['ae'] - other['ae'][jc]) < tfm); atr = other['B']['atr'].astype(np.float64)[jc]; out = np.full((len(j), len(XH)), np.nan, np.float32)
    for c, k in enumerate(XH):
        ok = fresh & (j - k >= 0) & (atr > 0); out[:, c] = np.where(ok, (other['chain'][jc] - other['chain'][np.maximum(j - k, 0)]) / np.where(atr > 0, atr, 1.0), np.nan)
    return out


def cross_fill(mbs, roots):
    """Fill the 24 group-6 columns of every market (the own market's three stay NaN: group 1 already has its own bars, AMBIG). Alignment is by absolute close time only."""
    for r in roots:
        for o in roots:
            if o != r and o in mbs and r in mbs:
                mbs[r]['X'][:, CI[f'x_{o}_1']:CI[f'x_{o}_24'] + 1] = cross_cols(mbs[r], mbs[o], mbs[r]['tfm'])


POOL_KEYS = ('dm', 'm_start', 'm_end', 'tf', 'c', 'atr', 'gm', 'sess_last', 'valid')


def pool(mbs, roots):
    """Concatenate the markets (in `roots` order) into one pooled bar table: arrays of POOL_KEYS + F + X + abs end + market id (index in MARKETS) + the per-market offsets (mk_off)."""
    P = {k: np.concatenate([mbs[r]['B'][k] for r in roots if r in mbs]) for k in POOL_KEYS + ('F',)}; have = [r for r in roots if r in mbs]
    P['X'] = np.concatenate([mbs[r]['X'] for r in have]); P['ae'] = np.concatenate([mbs[r]['ae'] for r in have]); P['mkt'] = np.concatenate([np.full(len(mbs[r]['ae']), MARKETS.index(r), np.int8) for r in have])
    P['mk_roots'] = np.array([MARKETS.index(r) for r in have], np.int64); P['mk_off'] = np.r_[0, np.cumsum([len(mbs[r]['ae']) for r in have])].astype(np.int64); return P


def split_market(P, root, fc, key):
    """Valid sample indices of one market in a fold window ('train' / 'calib' / 'test')."""
    ix = A.split_idx(P, fc[key]); return ix[P['mkt'][ix] == MARKETS.index(root)]


def build_root(root, vx):
    """Pass 1 of build for one root: minute table (NQ: row 429's, checked against the generic builder), bars + context for both timeframes. Returns ({tf: market_bars}, M-free summary)."""
    if root == 'NQ':
        M, S, dropped = A.load_minutes(); Mg, Sg, _ = build_minutes_root('NQ'); same = all(np.array_equal(M[k], Mg[k]) for k in ('dm', 'm', 'o', 'h', 'l', 'c', 'v', 'ask', 'bid')) and S.equals(Sg)
        print(f'  NQ generic builder reproduces row 429\'s minute table: {same}'); assert same; del Mg
    else:
        M, S, dropped = build_minutes_root(root)
        if M is None:
            return None, None, dropped, 0.0
        np.savez(min_file(root), **{k: M[k] for k in ('m', 'o', 'h', 'l', 'c')}); S.to_parquet(os.path.join(OUTD, f'sessions_{root}.parquet'), index=False)
    assert (np.diff(S.ord.to_numpy()) > 0).all() and (np.diff(S.off.to_numpy()) > 0).all(), 'sessions must be in trade-date order'
    out = {tf: market_bars(root, tf, M, S, vx) for tf in TFS}; return out, S, dropped, sum(a.nbytes for a in M.values()) / 1e6


# ------------------------------------------------------------------ stage build (OUTCOME-FREE: no label, no path, no outcome is computed)
def pool_file(tf):
    return os.path.join(OUTD, f'pool_{tf}.npz')


def load_pool(tf):
    z = np.load(pool_file(tf)); return {k: z[k] for k in z.files}


def fold_counts(P, roots):
    """Per fold: pooled train samples, the stride, and each market's calibration / test sample counts (valid samples; labels are not read)."""
    st = A.stride_for(P); rows = []
    for y, fc in A.folds().items():
        row = dict(fold=y, train_pooled=len(A.split_idx(P, fc['train'])), stride=st, train_after_stride=-(-len(A.split_idx(P, fc['train'])) // st))
        for r in roots:
            row[f'{r}_train'] = len(split_market(P, r, fc, 'train')); row[f'{r}_calib'] = len(split_market(P, r, fc, 'calib')); row[f'{r}_test'] = len(split_market(P, r, fc, 'test'))
        rows.append(row)
    return rows


def nan_by_group(P):
    """Share of NaN cells by input group over the valid samples (group 1 = the five per-bar features of the sample's own bar)."""
    v = P['valid']; Xv = P['X'][v]; out = {GROUP_NAMES[1]: float(np.isnan(P['F'][v]).mean())}
    for g in range(2, 8):
        out[GROUP_NAMES[g]] = float(np.isnan(Xv[:, GROUP_OF == g]).mean())
    return out


def build_stage():
    t0 = time.time(); os.makedirs(OUTD, exist_ok=True); vx = vx_arrays(vx_panel()); mbs = {tf: {} for tf in TFS}; cover, summ = {}, {}; mem = 0.0
    print(f'VX panel rows used (marks, sealed dropped, vault allowed, <= {A.LAST_OK}): {len(vx["avail"])}')
    for root in MARKETS:
        t1 = time.time(); out, S, dropped, mb = build_root(root, vx)
        if out is None:
            print(f'[{root}] no sessions in {A.START}..{A.LAST_OK}: not in the pool'); continue
        for tf in TFS:
            mbs[tf][root] = out[tf]
        y = S.assign(year=S.date.str[:4]).groupby('year'); cover[root] = pd.DataFrame(dict(sessions=y.size(), delta_cov_vol=(y.popvol.sum() / y.vol.sum().clip(lower=1)).round(3), empty_minute_share=(1 - y.present.sum() / y.n.sum()).round(3)))
        summ[root] = dict(first=S.date.min(), last=S.date.max(), sessions=len(S), minutes=int(S.n.sum()), dropped={k: (v if not isinstance(v, list) else f'{len(v)} ({v[:1]}..{v[-1:]})') for k, v in dropped.items()},
                          bars={tf: int(len(out[tf]['ae'])) for tf in TFS}, valid={tf: int(out[tf]['B']['valid'].sum()) for tf in TFS}, minute_table_MB=round(mb))
        print(f'[{root}] {summ[root]["first"]}..{summ[root]["last"]} sessions {len(S)} minutes {int(S.n.sum()):,} dropped {summ[root]["dropped"]} bars {summ[root]["bars"]} valid {summ[root]["valid"]} ({time.time() - t1:.0f} s)', flush=True)
    print('\nsessions per year (delta_cov_vol = side-volume share of volume):'); print(pd.concat({r: c.sessions for r, c in cover.items()}, axis=1).fillna(0).astype(int).to_string())
    print('\nside-volume (delta) coverage of volume by year:'); print(pd.concat({r: c.delta_cov_vol for r, c in cover.items()}, axis=1).to_string())
    res = {}
    for tf in TFS:
        cross_fill(mbs[tf], MARKETS); P = pool(mbs[tf], MARKETS); np.savez(pool_file(tf), **P); fc = fold_counts(P, TRADED); nb = nan_by_group(P); mem += sum(a.nbytes for a in P.values()) / 1e6
        print(f'\n[{tf}] pooled bars {len(P["ae"]):,} valid samples {int(P["valid"].sum()):,} markets {[MARKETS[i] for i in P["mk_roots"]]} arrays {sum(a.nbytes for a in P.values()) / 1e6:.0f} MB (X {P["X"].nbytes / 1e6:.0f} MB)')
        print('  NaN share by input group (valid samples): ' + ' '.join(f'{k}={v:.3f}' for k, v in nb.items())); print(pd.DataFrame(fc).to_string(index=False))
        pm = pd.DataFrame({MARKETS[P['mk_roots'][i]]: {'bars': int(P['mk_off'][i + 1] - P['mk_off'][i]), 'valid': int(P['valid'][P['mk_off'][i]:P['mk_off'][i + 1]].sum()),
              **{g: round(float(np.isnan(P['X'][P['mk_off'][i]:P['mk_off'][i + 1]][P['valid'][P['mk_off'][i]:P['mk_off'][i + 1]]][:, GROUP_OF == int(k)]).mean()), 3) for k, g in ((2, 'nan_levels'), (3, 'nan_vol'), (4, 'nan_htf'), (5, 'nan_flow'), (6, 'nan_cross'))}}
              for i in range(len(P['mk_roots']))}).T; print(pm.to_string()); res[tf] = dict(folds=fc, nan_by_group=nb, per_market=pm.to_dict('index'))
    print(f'\nresident arrays (pooled) about {mem:.0f} MB; cache dir {OUTD}; {time.time() - t0:.0f} s'); json.dump(dict(markets=summ, pooled=res), open(os.path.join(OUTD, 'build_summary.json'), 'w'), indent=1, default=int)


# ------------------------------------------------------------------ learners on the pooled table (all markets train; traded markets calibrate / test)
def cols_for(ablate):
    """Context columns a model sees: all NX, or all but group 6 (the other markets) for the NQ ablation."""
    return np.array([i for i in range(NX) if not (ablate and GROUP_OF[i] == 6)], np.int64)


def design_groups(cols):
    return np.r_[np.full(W * NF, 1), [7, 7, 7], GROUP_OF[cols]]


FEATS = ('ret', 'range', 'pos', 'delta', 'volz')                 # A.features' column order


def design_names(cols):
    """Names, in order, of design_ctx's columns (LightGBM's Column_j = the j-th name): 64 bars x 5 features oldest first, then the clock / market id, then the context columns."""
    return [f't-{W - 1 - b}_{f}' for b in range(W) for f in FEATS] + ['m_end_hours', 'dow', 'market_id'] + [CTX[i][0] for i in cols]


def dead_cols(P, fit, cols, chunk=200_000):
    """Review fix 1, the dead-column rule: a context column with NO finite value on any row of the fold's FIT set (a market that did not exist yet: x_RTY_* before 2017-06) was never trained on.
    Boolean per entry of `cols`. Such a column is set to NaN on EVERY row of the fold (early stop, calibration and test too) in BOTH learners, so a test row looks like the rows the model was fitted on.
    AMBIG: the rule is 'zero finite fit rows', no floor (a column with a handful of finite fit rows stays live); the list is in the fold's info and the frozen artefact."""
    alive = np.zeros(len(cols), bool)
    for a in range(0, len(fit), chunk):
        alive |= np.isfinite(P['X'][fit[a:a + chunk]][:, cols]).any(0)
    return ~alive


def dead_names(cols, dead):
    return [CTX[i][0] for i in np.asarray(cols)[np.asarray(dead, bool)]]


def design_ctx(P, idx, cols, dead=None, chunk=50_000):
    """Learner A inputs: the flattened 64 x 5 window (as row 429) + bar-end hours + day of week + market id + the context columns (dead columns -> NaN). float32, built in chunks (hr-028)."""
    F, o, nb = P['F'], np.arange(-W + 1, 1), W * NF; out = np.empty((len(idx), nb + 3 + len(cols)), np.float32)
    for a in range(0, len(idx), chunk):
        ii = idx[a:a + chunk]; b = a + len(ii); out[a:b, :nb] = F[ii[:, None] + o].reshape(len(ii), -1); out[a:b, nb] = P['m_end'][ii] / 60.0; out[a:b, nb + 1] = (P['dm'][ii] + 3) % 7
        out[a:b, nb + 2] = P['mkt'][ii]; out[a:b, nb + 3:] = P['X'][ii][:, cols]
    if dead is not None and np.any(dead):
        out[:, nb + 3 + np.flatnonzero(dead)] = np.nan
    return out


def lgb_learner(cols):
    """Fold learner (A.run_fold's signature + the fitted model): LightGBM with row 429's fixed hyper-parameters on the pooled fit set; returns (P_calib, P_test, info incl. gain by group, model)."""
    grp = design_groups(cols)

    def learner(P, fit, es, yv, ca, te):
        dead = dead_cols(P, fit, cols); dx = lambda ix: design_ctx(P, ix, cols, dead)
        mdl = A.fit_lgb(dx(fit), yv(fit), dx(es), yv(es)); gain = mdl.feature_importance('gain'); tot = max(float(gain.sum()), 1e-12)
        pr = lambda ix: np.vstack([mdl.predict(dx(ix[a:a + 50_000]), num_iteration=mdl.best_iteration) for a in range(0, len(ix), 50_000)]) if len(ix) else np.zeros((0, 3))
        return pr(ca), pr(te), dict(best_iter=int(mdl.best_iteration), gain_by_group={GROUP_NAMES[g]: float(gain[grp == g].sum() / tot) for g in sorted(set(grp.tolist()))}, dead=dead_names(cols, dead)), mdl
    return learner


def ctx_tensor(Xr, cols):
    """Raw context rows -> [n, 2 nc]: (x - centre) / scale clipped to +-6 with NaN -> 0, then the 0/1 missing mask (fixed constants, as row 429's CENTER)."""
    z = (Xr - CTX_CENTER[cols]) / CTX_SCALE[cols]; nan = np.isnan(z); z = np.clip(np.where(nan, 0.0, z), -NN.CLIP, NN.CLIP).astype(np.float32)
    return torch.from_numpy(np.concatenate([z, nan.astype(np.float32)], 1))


class CtxWindowSet(NN.WindowSet):
    """Row 429's on-the-fly 64-bar windows + the sample's context row + market id (batches are built from F / X by index, never materialised)."""
    def __init__(self, B, idx, y=None, cols=None, dead=None):
        super().__init__(B, idx, y); self.cols, self.X, self.mkt = cols, B['X'], B['mkt']; self.dead = None if dead is None or not np.any(dead) else np.flatnonzero(dead)

    def __getitem__(self, pos):
        p = np.asarray(pos); ii = self.idx[p]; x, tod, dow = NN.make_inputs(self.F[ii[:, None] + self.o], self.m_end[ii], self.dm[ii]); xr = self.X[ii][:, self.cols]
        if self.dead is not None:
            xr[:, self.dead] = np.nan                               # the dead-column rule (dead_cols): value 0 + mask 1 on every row of the fold, as in the fit set
        out = (x, tod, dow, ctx_tensor(xr, self.cols), torch.from_numpy(self.mkt[ii].astype(np.int64)))
        return out if self.y is None else out + (torch.from_numpy(np.asarray(self.y[p], np.int64)),)


class CtxNet(NN.SeqNet):
    """Row 429's 25,183-parameter net with groups 2-7 joined at its head: head input = [mean pool, last bar, time of day, day of week, market embedding(4), 2 nc context values + masks].
    AMBIG (review fix 1): the market embedding starts at ZERO, so the row of a market with no fit sample stays exactly zero (zero gradient, AdamW decay of zero) instead of a random vector."""
    def __init__(self, nc):
        super().__init__(); self.mk = nn.Embedding(len(MARKETS), 4); nn.init.zeros_(self.mk.weight); self.head = nn.Sequential(nn.Linear(2 * NN.CH + 4 + 4 + 4 + 2 * nc, 32), nn.GELU(), nn.Dropout(0.1), nn.Linear(32, 3))

    def forward(self, x, tod, dow, c, mk):
        return self.head(torch.cat([self.trunk(x), tod, self.dow(dow), self.mk(mk), c], 1))


def nn_learner(cols):
    def learner(P, fit, es, yv, ca, te):
        dead = dead_cols(P, fit, cols); ds = functools.partial(CtxWindowSet, cols=cols, dead=dead)
        torch.use_deterministic_algorithms(True); model, info = NN.train_net(P, fit, es, yv(fit), yv(es), model_fn=lambda: CtxNet(len(cols)), ds_fn=ds)
        pr = lambda ix: NN.softmax_np(NN.predict_logits(model, P, ix, ds_fn=ds)); return pr(ca), pr(te), dict({k: info[k] for k in ('best_iter', 'epochs_run', 'params', 'best_val_ce')}, dead=dead_names(cols, dead)), model
    return learner


# ------------------------------------------------------------------ pooled outcomes and folds (OUTCOME code: only `run` and the synthetic selftest call these)
OUT_KEYS = ('tf', 'gm', 'm_end', 'c', 'atr', 'sess_last'); CHECK_KEYS = OUT_KEYS + ('dm', 'm_start'); MIN_KEYS = ('m', 'o', 'h', 'l', 'c')


def sess_table(root):
    """Session table (off, n, ord) of one root's cached minute table (NQ: row 429's, the table min_ohlc reads)."""
    return pd.read_parquet(os.path.join(A.OUTD, 'sessions.parquet') if root == 'NQ' else os.path.join(OUTD, f'sessions_{root}.parquet'), columns=['off', 'n', 'ord'])


def check_market_cache(root, Pm, M, S):
    """Review fix 4: the label walk indexes a market's minute cache with the pool's gm / sess_last, and NQ's cache is row 429's file, which its reruns rewrite. Before any walk, every bar of the market
    must agree with the minute + session tables it will be walked on: close = M.c[gm + tf - 1], m_start / m_end = that bar's first minute / last minute + 1, dm and sess_last = the session holding gm.
    Raises AssertionError naming the mismatch counts (the fix is a rebuild of pool and minutes together); returns the number of bars checked. OUTCOME-FREE."""
    tf = int(Pm['tf'][0]); gm = Pm['gm'].astype(np.int64); last = gm + tf - 1; n = len(M['c']); so, sn = S.off.to_numpy().astype(np.int64), S.n.to_numpy().astype(np.int64)
    assert (Pm['tf'] == tf).all() and len(gm) and gm.min() >= 0 and last.max() < n and so[-1] + sn[-1] == n and all(len(M[k]) == n for k in MIN_KEYS), \
        f'{root}: the pool does not fit its minute cache (bars reach minute {int(last.max())}, minute rows {n}, session table covers {int(so[-1] + sn[-1])}): rebuild pool and minutes together'
    si = np.searchsorted(so, gm, 'right') - 1; m = M['m'].astype(np.int64)
    bad = dict(close=~(Pm['c'] == M['c'][last]), m_start=Pm['m_start'] != m[gm], m_end=Pm['m_end'] != m[last] + 1, dm=Pm['dm'] != S.ord.to_numpy()[si], sess_last=Pm['sess_last'] != (so + sn - 1)[si], one_session=last > (so + sn - 1)[si])
    cnt = {k: int(v.sum()) for k, v in bad.items() if v.any()}
    assert not cnt, f'{root}: pool bars disagree with the minute / session cache they would be walked on {cnt} of {len(gm)} bars: stale cache, rebuild pool and minutes together'
    return len(gm)


def market_slices(P):
    return [(MARKETS[mi], int(P['mk_off'][k]), int(P['mk_off'][k + 1])) for k, mi in enumerate(P['mk_roots'])]


def cache_key(P, sel, minutes, sessions):
    """Integrity check of every pooled market (check_market_cache) + the key a label cache is tied to: sha256 over the sample set, each market's bar arrays the walk reads (tf, gm, m_end, c, atr,
    sess_last) and its minute arrays (m o h l c). A rebuilt pool or minute cache changes the key, so stale labels are never paired with it. One market's minutes in memory at a time. OUTCOME-FREE."""
    h = hashlib.sha256()
    for a in (np.asarray(sel, np.int64), np.asarray(P['mk_roots'], np.int64), np.asarray(P['mk_off'], np.int64)):
        h.update(np.ascontiguousarray(a).tobytes())
    for root, a, b in market_slices(P):
        M = minutes(root); check_market_cache(root, {k: P[k][a:b] for k in CHECK_KEYS}, M, sessions(root))
        for arr in [P[k][a:b] for k in OUT_KEYS] + [M[k] for k in MIN_KEYS]:
            h.update(str(arr.dtype).encode()); h.update(np.ascontiguousarray(arr).tobytes())
    return h.hexdigest()


def pool_outcomes(P, sel, minutes, sessions):
    """A.outcomes_time_bars market by market (each market's own minute table; `minutes(root)` -> arrays m o h l c, `sessions(root)` -> its session table) for the pooled sample indices `sel` (ascending).
    Every market's cache is checked against the pool first (check_market_cache). Returns arrays aligned to sel."""
    parts = []
    for root, a, b in market_slices(P):
        sm = sel[(sel >= a) & (sel < b)] - a
        if len(sm):
            M = minutes(root); check_market_cache(root, {k: P[k][a:b] for k in CHECK_KEYS}, M, sessions(root)); parts.append(A.outcomes_time_bars({key: P[key][a:b] for key in OUT_KEYS}, M, sm))
    return {key: np.concatenate([p[key] for p in parts]) for key in parts[0] if isinstance(parts[0][key], np.ndarray)}


def pool_cell_outcomes(tf, P, sel, minutes=None, sessions=None, outd=None):
    """Labels of the pooled sample set, cached in lab_<tf>.npz under cache_key: reused only when the key matches (a file without a key, or with another key, is recomputed and overwritten)."""
    minutes, sessions = minutes or min_ohlc, sessions or sess_table; f = os.path.join(outd or OUTD, f'lab_{tf}.npz'); key = cache_key(P, sel, minutes, sessions)
    if os.path.exists(f):
        z = np.load(f)
        if 'key' in z.files and str(z['key']) == key:
            return {k: z[k] for k in z.files if k not in ('sel', 'key')}
        print(f'  [{tf}] label cache {os.path.basename(f)} was made from other pool / minute arrays (or has no key): recomputed', flush=True)
    R = pool_outcomes(P, sel, minutes, sessions); np.savez(f, sel=sel, key=np.array(key), **R); return R


def run_fold_ctx(P, R, pos, rank, st, fc, learner, roots):
    """One walk-forward fold, pooled: ONE model fitted on every market's training samples (A.run_fold's fit / early-stop split by date), then per traded market in `roots`: its own isotonic calibrator (on its
    calibration window) and tau (top 5% of its calibrated confidence), its test samples -> a fold result in run_fold's format. Returns ({root: fold result | {'skipped': why}}, model)."""
    has = lambda ix: ix[(pos[ix] >= 0) & R['has'][np.maximum(pos[ix], 0)]]
    tr = A.split_idx(P, fc['train']); tr = has(tr[(rank[tr] % st) == 0]); cas = {r: has(split_market(P, r, fc, 'calib')) for r in roots}; tes = {r: split_market(P, r, fc, 'test') for r in roots}
    run = [r for r in roots if len(cas[r]) >= 200 and len(tes[r]) > 0]; out = {r: dict(skipped=f'too thin: train {len(tr)}, calib {len(cas[r])}, test {len(tes[r])}') for r in roots if r not in run}
    if len(tr) < 2000 or not run:
        return {r: dict(skipped=f'too thin: train {len(tr)}') for r in roots}, None
    cut = np.quantile(P['dm'][tr], 1 - A.ES_TAIL); fit, es = tr[P['dm'][tr] < cut], tr[P['dm'][tr] >= cut]; yv = lambda ix: R['cls'][pos[ix]]
    Pca, Pte, info, model = learner(P, fit, es, yv, np.concatenate([cas[r] for r in run]), np.concatenate([tes[r] for r in run])); oc, ot = np.r_[0, np.cumsum([len(cas[r]) for r in run])], np.r_[0, np.cumsum([len(tes[r]) for r in run])]
    cals = {}
    for i, r in enumerate(run):
        ca, te = cas[r], tes[r]; pca, pte = Pca[oc[i]:oc[i + 1]], Pte[ot[i]:ot[i + 1]]; cal = A.Calibrator(pca, yv(ca)); cc, _ = A.conf_dir(cal(pca)); tau = float(np.quantile(cc, 1 - A.TOP))
        conf, d = A.conf_dir(cal(pte)); pt = pos[te]; ok = pt >= 0; T_ = {k: np.where(ok, R[k][np.maximum(pt, 0)], 0) for k in ('gu', 'gd', 'exit_u', 'exit_d', 'xu', 'xd')}
        T_['has'] = ok & R['has'][np.maximum(pt, 0)]; T_['dm'] = P['dm'][te]; T_['m_end'] = P['m_end'][te]; cls = np.where(ok, R['cls'][np.maximum(pt, 0)], A.CLS_NONE); cals[r] = (cal, tau)
        mi = MARKETS.index(r); nfo = dict(fit=len(fit), es=len(es), calib=len(ca), test=len(te), fit_own=int((P['mkt'][fit] == mi).sum()), es_own=int((P['mkt'][es] == mi).sum()))   # *_own: this market's rows the model was fitted / early-stopped on
        out[r] = dict(year=fc['test'][0][:4], te=te, conf=conf, d=d, tau=tau, T=T_, cls=cls, atr=P['atr'][te].astype(float), n=nfo, best_iter=int(info['best_iter']),
                      calib_fire_share=float((cc >= tau).mean()), calib_conf_mean=float(cc.mean()), info=info)
    return out, (model, cals)


YEARS_RULE = ('AMBIG: positive years needed = 3 when all four folds ran, else ALL of the folds that ran (RTY: fold 2017 has no calibration window, so 3 of 3). The prereg says "3 of 4 years (RTY: of its years)"; '
              'the all-of-its-years reading is the strict one.')


def powered_note(root, frs, skipped):
    """Review finding 2 (no rule change): how many fit rows of THIS market each fold's pooled model saw. A fold with none (or a handful) tests a model that never met the market, so a 'not shown'
    there is a zero-shot result, NOT a powered null of 'the model cannot trade this market'. Counts only; no threshold is applied here (the write-up reads them)."""
    by = {int(fr['year']): dict(fit_rows_this_market=fr['n']['fit_own'], fit_rows_all_markets=fr['n']['fit'], early_stop_rows_this_market=fr['n']['es_own'], share=round(fr['n']['fit_own'] / max(fr['n']['fit'], 1), 5)) for fr in frs}
    return dict(market=root, by_fold=by, zero_shot_folds=[y for y, v in by.items() if v['fit_rows_this_market'] == 0], folds_skipped=sorted(int(y) for y in skipped),
                note='fit_rows_this_market = rows of this market in the fold\'s fit set (the early-stop tail takes the last 15% of training dates). A fold listed in zero_shot_folds, or with a few hundred rows, '
                     'is not a powered test of this market: read a "not shown" there as "not tested with training data", not as a null.')


GOLDEN_N = 32; NN_IN = ('x', 'tod', 'dow', 'ctx', 'mk'); SCRIPTS = ('context_model.py', 'next_move_seq.py', 'next_move_seq_nn.py', 'level_absorb.py')


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as fh:
        for blk in iter(lambda: fh.read(1 << 20), b''):
            h.update(blk)
    return h.hexdigest()


def golden_inputs(lname, P, gi, cols, dead):
    """The exact model inputs of pooled rows gi: learner A = design_ctx's matrix {'x'}; learner B = CtxWindowSet's five tensors (NN_IN) as arrays."""
    if lname == 'A':
        return dict(x=design_ctx(P, gi, cols, dead))
    return {k: v.numpy() for k, v in zip(NN_IN, CtxWindowSet(P, gi, cols=cols, dead=dead)[np.arange(len(gi))])}


def raw_probs(lname, model, inp):
    """Uncalibrated class probabilities [n, 3] of a fitted / reloaded model on stored inputs."""
    if lname == 'A':
        return np.asarray(model.predict(inp['x'], num_iteration=model.best_iteration if (model.best_iteration or 0) > 0 else None), np.float64)
    model.eval()
    with torch.no_grad():
        return NN.softmax_np(model(*[torch.from_numpy(inp[k]) for k in NN_IN]).double().numpy())


def cal_interp(th, raw):
    """A.Calibrator rebuilt from the saved isotonic thresholds only (no pickle, no sklearn): linear interpolation clipped at the ends, renormalised to sum 1."""
    Q = np.column_stack([np.interp(raw[:, k], th[f'x_{k}'], th[f'y_{k}']) for k in range(3)]); s = Q.sum(1, keepdims=True); return np.where(s > 0, Q / np.where(s > 0, s, 1), 1 / 3)


def freeze(tf, lname, y, model, cals, cols, fr, P, outd=None):
    """Fold-2020 NQ model (both learners), its isotonic calibrator and tau, for the tracking tournament's T6: <outd or scratch/edge_plan/context_model/frozen>/<learner>_<tf>.*
    Review fix 8: the manifest also carries what a live rebuild needs (design column names in order, per-market tick / ATR floor, cross-market lags, the net's centring / clip, hyper-parameters, seed,
    sha256 of the scripts, the fold's dead columns) and <base>.golden.npz holds GOLDEN_N NQ test rows (exact inputs, raw probabilities, calibrated confidence, direction) that verify_frozen reproduces
    from the files alone. `fr` = the NQ fold result (te, conf, d, info). Returns the base path."""
    outd = outd or FROZEN; os.makedirs(outd, exist_ok=True); base = os.path.join(outd, f'{lname}_{tf}'); cal, tau = cals['NQ']; info = fr['info']; names = [CTX[i][0] for i in cols]; dead = np.isin(names, info.get('dead', []))
    if lname == 'A':
        model.save_model(base + '.lgb.txt')
    else:
        torch.save(model.state_dict(), base + '.pt')
    pickle.dump(cal, open(base + '.calibrator.pkl', 'wb')); np.savez(base + '.calibrator.npz', **{f'{k}_{i}': np.asarray(a, np.float64) for i, iso in enumerate(cal.iso) for k, a in (('x', iso.X_thresholds_), ('y', iso.y_thresholds_))})
    te = fr['te']; pick = np.unique(np.linspace(0, len(te) - 1, min(GOLDEN_N, len(te))).astype(np.int64)); gi = te[pick]; inp = golden_inputs(lname, P, gi, cols, dead); raw = raw_probs(lname, model, inp); conf, d = A.conf_dir(cal(raw))
    np.savez(base + '.golden.npz', pool_idx=gi, raw=raw, conf=conf, d=d, **{f'in_{k}': v for k, v in inp.items()})
    import lightgbm
    import sklearn
    man = dict(learner=lname, tf=tf, fold=y, tau=tau, trained_on=A.folds()[y] if y in A.folds() else None, markets=MARKETS, traded_market='NQ', ctx_cols=names, ctx_groups=GROUP_OF[cols].tolist(), ctx_center=CTX_CENTER[cols].tolist(),
               ctx_scale=CTX_SCALE[cols].tolist(), window=W, features=NF, feature_names=list(FEATS), info={k: v for k, v in info.items() if k != 'val_ce'}, n=fr['n'],
               note='the pooled model (all markets); NQ calibrator + tau; design = A.design windows + [m_end/60, dow, market id] + ctx cols (lgb) / CtxNet (nn)',
               dead=list(info.get('dead', [])), dead_rule='context columns with no finite value on the fold\'s fit rows: set to NaN on every row before the model sees it (both learners)',
               design_names=design_names(cols) if lname == 'A' else None, net_inputs=list(NN_IN) if lname == 'B' else None, market_id={r: i for i, r in enumerate(MARKETS)},
               tick={r: TICK[r] for r in MARKETS}, atr_floor_pts={r: 4 * TICK[r] for r in MARKETS}, feature_atr_floor_pts={r: TICK[r] for r in MARKETS}, levels=LEVELS, cross_lags_bars=list(XH),
               cross_rule='other market\'s last bar closed at or before t and within one bar length; return over 1 / 4 / 24 of its bars / its ATR14', vx_rule='last mark available at or before the bar close, stale after 5 days',
               nn=dict(center=NN.CENTER.tolist(), clip=NN.CLIP, session_min=NN.SESSION_MIN, nin=NN.NIN, ch=NN.CH, batch=NN.BATCH, max_epochs=NN.MAX_EPOCHS, patience=NN.PATIENCE, lr=NN.LR, wd=NN.WD, threads=NN.THREADS, market_embedding_init='zeros'),
               lgb=dict(hp=A.HP, max_rounds=A.MAX_ROUNDS, es_rounds=A.ES_ROUNDS, min_child_samples='max(20, n_fit // 1000)'), es_tail=A.ES_TAIL, top=A.TOP, seed=A.SEED, cost_usd_round_trip=COST['NQ'], usd_per_point=USD_PT['NQ'],
               sha256={s: sha256_file(os.path.join(HERE, s)) for s in SCRIPTS}, versions=dict(numpy=np.__version__, torch=torch.__version__, lightgbm=lightgbm.__version__, sklearn=sklearn.__version__),
               golden=dict(rows=int(len(gi)), file=os.path.basename(base) + '.golden.npz', max_abs_conf_vs_run=float(np.abs(conf - fr['conf'][pick]).max()), direction_equal_run=bool((d == fr['d'][pick]).all()),
                           note='inputs are NQ test rows of the frozen fold (no outcome); *_vs_run compares these rows scored alone with the fold\'s own test predictions (the net: batch arithmetic may differ in the last digits)'))
    json.dump(man, open(base + '.json', 'w'), indent=1, default=float); return base


def verify_frozen(base, P=None, tol=1e-6):
    """Reload a frozen model from its FILES only (model file, calibrator thresholds .npz, manifest) and reproduce its golden rows: raw probabilities, calibrated confidence, direction and the fire
    decision at tau; check the manifest's constants against this script's; with the pooled table P, also rebuild the golden inputs from the pool. Returns a dict; 'ok' is the conjunction."""
    man = json.load(open(base + '.json')); g = np.load(base + '.golden.npz'); th = np.load(base + '.calibrator.npz'); lname = man['learner']; cols = np.array([CI[n] for n in man['ctx_cols']], np.int64)
    inp = {k[3:]: g[k] for k in g.files if k.startswith('in_')}; dead = np.isin(man['ctx_cols'], man['dead'])
    if lname == 'A':
        import lightgbm as lgb
        model = lgb.Booster(model_file=base + '.lgb.txt')
    else:
        model = CtxNet(len(cols)); model.load_state_dict(torch.load(base + '.pt')); model.eval()
    raw = raw_probs(lname, model, inp); conf, d = A.conf_dir(cal_interp(th, raw)); tau = man['tau']
    const = dict(ctx_center=man['ctx_center'] == CTX_CENTER[cols].tolist(), ctx_scale=man['ctx_scale'] == CTX_SCALE[cols].tolist(), tick=man['tick'] == {r: TICK[r] for r in MARKETS}, cross_lags=man['cross_lags_bars'] == list(XH),
                 levels=man['levels'] == LEVELS, markets=man['markets'] == MARKETS, window=(man['window'], man['features']) == (W, NF), nn_center=man['nn']['center'] == NN.CENTER.tolist() and man['nn']['clip'] == NN.CLIP,
                 lgb_hp=man['lgb']['hp'] == json.loads(json.dumps(A.HP)), seed=man['seed'] == A.SEED, design_names=(man['design_names'] == design_names(cols)) if lname == 'A' else man['net_inputs'] == list(NN_IN))
    out = dict(base=os.path.basename(base), rows=int(len(conf)), max_abs_raw=float(np.abs(raw - g['raw']).max()), max_abs_conf=float(np.abs(conf - g['conf']).max()), direction_equal=bool((d == g['d']).all()),
               fires_equal=bool(((conf >= tau) == (g['conf'] >= tau)).all()), constants_equal=bool(all(const.values())), constants_differ=[k for k, v in const.items() if not v],
               scripts_unchanged={s: man['sha256'].get(s) == sha256_file(os.path.join(HERE, s)) for s in SCRIPTS}, max_abs_conf_vs_run=man['golden']['max_abs_conf_vs_run'], direction_equal_run=man['golden']['direction_equal_run'])
    if P is not None:
        re_in = golden_inputs(lname, P, g['pool_idx'], cols, dead); out['inputs_rebuilt_equal'] = bool(all(np.array_equal(re_in[k], inp[k], equal_nan=True) for k in inp))
    out['ok'] = bool(out['max_abs_raw'] <= tol and out['max_abs_conf'] <= tol and out['direction_equal'] and out['fires_equal'] and out['constants_equal'] and out.get('inputs_rebuilt_equal', True)); return out


LOOK_LABEL = ('Row 432 context model: pooled over 8 markets, LightGBM + context net, 1h / 4h, walk-forward 2017-2020, traded NQ / ES / RTY, top-5% calibrated confidence per market, net $ > 0 (micro $/pt; round trip = $2 + '
              '2 ticks a side at the micro\'s own tick value: NQ $4, ES $7, RTY $4), Holm at 0.10 over 12 cells (2 learners x 2 timeframes x 3 markets)')
RESULT_FILES = ('result_partial.json', 'result.json'); STAGES = ('selftest', 'build', 'check', 'run')
USAGE = 'usage: context_model.py selftest | build | check | run [--rerun-look "<why this is a new look>"]      (nothing was run)'


def parse_args(argv):
    """(stage, rerun label | None). Anything else raises ValueError with the usage line: an unknown stage, an extra or unknown argument (--help included, co-026) never runs a stage."""
    if not argv or argv[0] not in STAGES:
        raise ValueError(USAGE)
    if len(argv) == 1:
        return argv[0], None
    if argv[0] == 'run' and len(argv) == 3 and argv[1] == '--rerun-look' and argv[2].strip() and not argv[2].startswith('-'):
        return 'run', argv[2].strip()
    raise ValueError(USAGE)


def look_decision(outd, rerun_label=None):
    """Review fix 10. What `run` may do, from file EXISTENCE only: 'rerun' (an explicit --rerun-look label: a NEW look is logged), 'refuse' (a result file exists: numbers of this look may have been
    seen, a plain run would repeat it under the old look), 'reuse' (look.json but no result file: AMBIG: an interruption before any result was written is not a new look), 'new'. -> (action, result files)."""
    have = [f for f in RESULT_FILES if os.path.exists(os.path.join(outd, f))]
    return ('rerun' if rerun_label else 'refuse' if have else 'reuse' if os.path.exists(os.path.join(outd, 'look.json')) else 'new'), have


def archive_results(outd, prev_id):
    """A rerun keeps the earlier look's files: result*.json, look.json and frozen/ are RENAMED with the earlier look id (never opened, never overwritten). Returns the new names."""
    moved = []
    for f in RESULT_FILES + ('look.json', 'frozen'):
        p = os.path.join(outd, f)
        if os.path.exists(p):
            stem, ext = os.path.splitext(f); q = os.path.join(outd, f'{stem}.look{prev_id}{ext}'); k = 1
            while os.path.exists(q):
                k += 1; q = os.path.join(outd, f'{stem}.look{prev_id}_{k}{ext}')
            os.replace(p, q); moved.append(os.path.basename(q))
    return moved


def run_stage(rerun_label=None):
    rf = os.path.join(OUTD, 'look.json'); action, have = look_decision(OUTD, rerun_label)
    if action == 'refuse':
        sys.exit(f'REFUSED: {have} exist in {OUTD}. This look has already produced results; running again after they could be read is a NEW look. Use: run --rerun-look "<why>" '
                 '(logs a new look with that label and keeps the old files under the old look id). Nothing was run, no look was logged.')
    if action == 'reuse':
        look = json.load(open(rf))['id']; print(f'reusing look {look}: no result file exists yet (a rerun after an interruption before any result is not a new look)')
    else:
        prev = json.load(open(rf)).get('id') if os.path.exists(rf) else None; label = LOOK_LABEL + (f' | RERUN ({rerun_label}); previous look {prev}' if action == 'rerun' else '')
        look = A.log_look(12, label, f'{A.START}..{A.LAST_OK}', script='scripts/edge_plan/context_model.py', family=FAMILY, prereg=PREREG)
        if action == 'rerun':
            print(f'NEW look {look} ({rerun_label}); earlier files kept as {archive_results(OUTD, prev if prev is not None else "unknown")}')
        json.dump(dict(id=look, label=label, previous_look=prev), open(rf, 'w'))
    fl = A.folds(); cells, abl, gains, deads, frozen = [], [], {}, {}, {}
    for tf in TFS:
        P = load_pool(tf); st = A.stride_for(P); sel, rank = A.sample_set(P, st, min(f['calib'][0] for f in fl.values())); R = pool_cell_outcomes(tf, P, sel); pos = np.full(len(P['c']), -1, np.int64); pos[sel] = np.arange(len(sel))
        for lname, mk in (('A', lgb_learner), ('B', nn_learner)):
            for ablate in (False, True):
                cols = cols_for(ablate); roots = ['NQ'] if ablate else TRADED; frs = {r: [] for r in roots}; skipped = {r: {} for r in roots}; arm = lname + ('_nocross' if ablate else '')
                for y, fc in fl.items():
                    t1 = time.time(); res, art = run_fold_ctx(P, R, pos, rank, st, fc, mk(cols), roots)
                    for r, fr in res.items():
                        if 'skipped' in fr:
                            skipped[r][y] = fr['skipped']
                        else:
                            frs[r].append(fr)
                    if art is not None:
                        info0 = next(fr['info'] for fr in res.values() if 'info' in fr); gains.setdefault(tf, {}).setdefault(arm, {})[y] = info0.get('gain_by_group'); deads.setdefault(tf, {}).setdefault(arm, {})[y] = info0.get('dead')
                        if y == 2020 and not ablate and 'skipped' not in res['NQ']:
                            frozen[f'{lname}_{tf}'] = verify_frozen(freeze(tf, lname, y, art[0], art[1], cols, res['NQ'], P), P); print(f'  frozen {lname}_{tf}: {frozen[f"{lname}_{tf}"]}', flush=True)
                    print(f'  [{tf} {lname}{" no-cross" if ablate else ""}] fold {y}: {({r: (fr.get("n") or fr["skipped"]) for r, fr in res.items()})} dead {info0.get("dead") if art is not None else None} ({time.time() - t1:.0f} s)', flush=True)
                for r in roots:
                    nm = f'{lname}_{tf}_{r}' + ('_nocross' if ablate else ''); need = 3 if len(frs[r]) == 4 else len(frs[r])           # AMBIG: see YEARS_RULE (RTY: 3 of its 3 folds)
                    with cost_ctx(r):                                                                                                 # the market's own round-trip cost (COST[r]) for net $, the null and break-even
                        c = A.cell_stats(nm, frs[r], NPERM, need, USD_PT[r]) if frs[r] else dict(cell=nm, verdict=dict(PASS=False, why='no fold could run'))
                    c.update(market=r, learner=lname, tf=tf, folds_skipped=skipped[r], ablation_no_cross_market=ablate, usd_per_point=USD_PT[r], cost_usd_round_trip=COST[r], powered=powered_note(r, frs[r], skipped[r]), years_needed_rule=YEARS_RULE)
                    (abl if ablate else cells).append(c)
                json.dump(dict(look=look, cells=cells, ablation=abl, gain_by_group=gains, dead_cols_by_fold=deads, frozen_check=frozen), open(os.path.join(OUTD, 'result_partial.json'), 'w'), indent=1, default=float)
    for c in cells:                                    # a cell with no fires / no fold still occupies one of the family's 12 slots (p = 1)
        if 'p_day_block' not in c:
            c['p_day_block'] = 1.0; c['p_imputed_1'] = True
    cells = A.holm_and_verdict(cells); out = dict(look=look, family=FAMILY, note='cells = the 12 counted tests (Holm over 12); ablation = NQ without group 6, reported only, no test', costs_usd_round_trip=COST,
                                                 cells=cells, ablation=abl, gain_by_group=gains, dead_cols_by_fold=deads, frozen_check=frozen)
    json.dump(out, open(os.path.join(OUTD, 'result.json'), 'w'), indent=1, default=float); print(A.summary_table(cells)); print('\nNQ without the other markets (reported only):'); print(A.summary_table([dict(c, verdict=dict(c.get('verdict', {}), PASS=None)) for c in abl if 'p_day_block' in c]))
    print(f'\nnet4 / net7 = mean net $ a trade at the BASE / STRESS cost of the cell\'s own market: {COST}')
    print('RTY (and any market): see each cell\'s `powered` block; a fold with no fit rows of the market is not a powered null.')
    print('\ndead (never-trained) context columns by fold:'); print(json.dumps(deads, indent=1))
    print('\nLightGBM gain share by input group:'); print(json.dumps({tf: {k: {y: v for y, v in d.items()} for k, d in g.items()} for tf, g in gains.items()}, indent=1))


def check_stage():
    """OUTCOME-FREE dry stage: no label, no path, no model. Per timeframe and market: the pool's bars against the minute / session cache the label walk would use (check_market_cache) and the label-cache
    key; the per-market costs; what `run` would do with the look (file existence only: no result / look / label file is opened). Loads only the small pool arrays, one market's minutes at a time."""
    print('costs, $ round trip (commission + ticks a side x 2 x the micro\'s tick value): ' + ' '.join(f'{r} base {COST[r]["base"]:.2f} stress {COST[r]["stress"]:.2f} ($/pt {USD_PT[r]:g}, tick {MICRO_TICK[r]:g})' for r in TRADED))
    fl = A.folds()
    for tf in TFS:
        z = np.load(pool_file(tf)); P = {k: z[k] for k in CHECK_KEYS + ('valid', 'mkt', 'mk_roots', 'mk_off')}; st = A.stride_for(P); sel, _ = A.sample_set(P, st, min(f['calib'][0] for f in fl.values())); rows = []
        for root, a, b in market_slices(P):
            M = min_ohlc(root); S = sess_table(root); n = check_market_cache(root, {k: P[k][a:b] for k in CHECK_KEYS}, M, S)
            rows.append(dict(market=root, bars_checked=n, valid=int(P['valid'][a:b].sum()), label_samples=int(((sel >= a) & (sel < b)).sum()), minute_rows=len(M['c']), sessions=len(S))); del M
        print(f'\n[{tf}] pool bars agree with their minute / session caches (close, m_start, m_end, dm, sess_last) for every market; stride {st}, label sample set {len(sel):,}'); print(pd.DataFrame(rows).to_string(index=False))
        print(f'  label-cache key {cache_key(P, sel, min_ohlc, sess_table)[:16]}  (lab_{tf}.npz exists: {os.path.exists(os.path.join(OUTD, f"lab_{tf}.npz"))})', flush=True)
    action, have = look_decision(OUTD)
    print(f'\nlook state: look.json exists {os.path.exists(os.path.join(OUTD, "look.json"))}, result files {have or "none"} -> a plain `run` would: {dict(new="log a NEW look and run", reuse="reuse the logged look (no result yet)", refuse="REFUSE (use --rerun-look)")[action]}')


# ------------------------------------------------------------------ synthetic data for the selftest (no market data, no outcomes)
def subset_sessions(M, S, keep):
    """A minute table / session table restricted to the sessions with keep[i] True, laid out again contiguously (dates unchanged, so markets built from one base stay aligned on absolute time)."""
    keep = np.asarray(keep, bool); ix = np.concatenate([np.arange(o, o + n) for o, n, k in zip(S.off, S.n, keep) if k]); M2 = {k: v[ix] for k, v in M.items() if k != 'code_id'}
    S2 = S[keep].reset_index(drop=True).copy(); S2['off'] = np.r_[0, np.cumsum(S2.n)[:-1]].astype(S.off.dtype); M2['code_id'] = np.repeat(pd.factorize(S2.code)[0].astype(np.int16), S2.n.to_numpy()); return M2, S2


def synth_world(nsess=130, specs=(('NQ', 5, None), ('ES', 6, 30), ('ZN', 7, None)), drop_zn=range(60, 70)):
    """Three markets on one calendar: NQ complete, ES starts at session 30 (a market that enters later), ZN misses sessions 60-69 (a market not trading). Returns {root: (M, S)}."""
    out = {}
    for root, seed, start in specs:
        M, S = A.synth_minutes(nsess, seed=seed); keep = np.ones(nsess, bool)
        if start:
            keep[:start] = False
        if root == 'ZN':
            keep[list(drop_zn)] = False
        out[root] = subset_sessions(M, S, keep) if not keep.all() else (M, S)
    return out


def mutate_after(M, S, t0):
    """Copy of a minute table with every minute starting at or after absolute minute t0 (epoch minutes) scaled / shifted: a lookahead probe."""
    ab = np.concatenate([np.full(n, ST.session_open_utc_us(d) // 60_000_000, np.int64) for d, n in zip(S.date, S.n)]) + M['m'].astype(np.int64); M2 = {k: v.copy() for k, v in M.items()}; sel = ab >= t0
    for k in ('o', 'h', 'l', 'c'):
        M2[k][sel] = M2[k][sel] * 1.37 + 5
    for k in ('v', 'ask', 'bid'):
        M2[k][sel] = M2[k][sel] * 3 + 1
    return M2


EMPTY_VX = dict(avail=np.zeros(0, np.int64), level=np.zeros(0), chg5=np.zeros(0))


def synth_vx(S, seed=3):
    """One synthetic VX mark per session, available at 16:00 ET (minute 1320 of the session), in vx_arrays' layout."""
    av = np.array([ST.session_open_utc_us(d) // 60_000_000 for d in S.date], np.int64) + 1320; lr = np.log(18.0) + np.cumsum(np.random.default_rng(seed).normal(0, 0.03, len(av)))
    return dict(avail=av, level=np.exp(lr), chg5=np.r_[np.full(5, np.nan), lr[5:] - lr[:-5]])


def resum_sessions(M, S):
    """Session table with vol / popvol recomputed from a (mutated) minute table, as A.add_session computes them."""
    off = S.off.to_numpy(); S2 = S.copy(); S2['vol'] = np.add.reduceat(M['v'].astype(np.float64), off); S2['popvol'] = np.add.reduceat((M['ask'] + M['bid']).astype(np.float64), off); return S2


def synth_pool(world, tf='1h', vx=EMPTY_VX, probe=None):
    """The real pipeline (market_bars -> cross_fill -> pool) on synthetic minute tables. `probe` = absolute minute t0: every market's minutes from t0 on are mutated first, its session table's
    volume totals are recomputed from the mutated minutes, and every VX mark that becomes available AFTER t0 is changed."""
    if probe is not None:
        late = vx['avail'] > probe; vx = dict(avail=vx['avail'], level=np.where(late, vx['level'] * 1.37 + 5, vx['level']), chg5=np.where(late, vx['chg5'] + 1.0, vx['chg5']))
        world = {r: (mutate_after(M, S, probe), S) for r, (M, S) in world.items()}; world = {r: (M, resum_sessions(M, S)) for r, (M, S) in world.items()}
    mbs = {r: market_bars(r, tf, M, S, vx) for r, (M, S) in world.items()}; roots = [r for r in MARKETS if r in mbs]; cross_fill(mbs, roots); return pool(mbs, roots), mbs


# ------------------------------------------------------------------ stage selftest
def brute_levels(M, S, T, si, minute_idx):
    """Independent (slice-and-loop) values for session si at minute index minute_idx: overnight high / low so far, VWAP, cumulative delta share."""
    o, n = int(S.off[si]), int(S.n[si]); sl = slice(o, minute_idx + 1); m = M['m'][sl]; h, l, c, v = (M[k][sl].astype(float) for k in ('h', 'l', 'c', 'v')); ov = m < A.RTH_OPEN_M
    onh = h[ov].max() if ov.any() else np.nan; onl = l[ov].min() if ov.any() else np.nan; vw = ((h + l + c) / 3 * v).sum() / v.sum() if v.sum() > 0 else np.nan
    pop = (M['ask'][sl] + M['bid'][sl]).sum(); cd = (M['ask'][sl].astype(float) - M['bid'][sl]).sum() / v.sum() if (v.sum() > 0 and pop >= 0.5 * v.sum()) else np.nan; return onh, onl, vw, cd


def eq(a, b):
    return np.array_equal(np.asarray(a, np.float64), np.asarray(b, np.float64), equal_nan=True)


def selftest():
    res = []; t_all = time.time()

    def chk(name, ok):
        res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name, flush=True)
    chk('guard: nothing after 2020-12-31; every contract read carries the upper bound; vault roots read bars_1m only from 2016-10-03 UTC, RTY / CL / GC from the start', A._refuses('2021-01-04') and not A._refuses('2020-12-31')
        and ('ts_utc', '<', UPPER_UTC) in contract_path_root('NQ', 'NQH11')[1] and any(f[1] == '>=' for f in contract_path_root('NQ', 'NQH17')[1]) and not any(f[1] == '>=' for f in contract_path_root('CL', 'CLZ12')[1])
        and TICK['NQ'] == 0.25 and 4 * TICK['NQ'] == A.MIN_ATR_PTS and USD_PT == dict(NQ=2.0, ES=5.0, RTY=5.0))
    inst = {m.group(1): (float(m.group(2)), float(m.group(3))) for m in re.finditer(r"^\s*(\w+): \{[^}]*dollarsPerPoint: ([\d.]+), commissionPerRoundTrip: ([\d.]+)", open(os.path.join(REPO, 'server', 'config', 'instruments.js')).read(), re.M)}
    probe_cost = lambda: (LA.cost_usd(1, LA.SLIP_BASE), LA.cost_usd(1, LA.SLIP_STRESS), A.COSTS['base'], A.COSTS['stress'], float(A.net_pts(10.0, LA.SLIP_BASE, 5.0)), float(A.net_pts(10.0, LA.SLIP_STRESS, 5.0)))
    with cost_ctx('ES'):
        c_es = probe_cost()
    with cost_ctx('RTY'):
        c_rty = probe_cost()
    with cost_ctx('NQ'):
        c_nq = probe_cost()
    try:
        with cost_ctx('ES'):
            raise RuntimeError('an error inside the block')
    except RuntimeError:
        pass
    chk('costs per market (review fix 5): round trip = $2 + 2 (base) / 5 (stress) ticks a side at the micro\'s own tick value (MNQ $0.50, MES $1.25, M2K $0.50) -> NQ $4 / $7, ES $7 / $14.50, RTY $4 / $7; inside cost_ctx row 429\'s '
        'cost / net / break-even code uses them (10 points of MES net $43.00 / $35.50); the MNQ defaults are back after the block, also after an error; $ / point and commission agree with server/config/instruments.js (MNQ, MES; M2K absent)',
        COST == dict(NQ=dict(base=4.0, stress=7.0), ES=dict(base=7.0, stress=14.5), RTY=dict(base=4.0, stress=7.0)) and TICK_USD == dict(NQ=0.5, ES=1.25, RTY=0.5) and c_es == (7.0, 14.5, 7.0, 14.5, 43.0, 35.5)
        and c_rty == (4.0, 7.0, 4.0, 7.0, 46.0, 43.0) and c_nq == (4.0, 7.0, 4.0, 7.0, 46.0, 43.0) and (LA.TICK, LA.PT_USD, LA.cost_usd(1, 2), LA.cost_usd(1, 5), A.COSTS) == (0.25, 2.0, 4.0, 7.0, {'base': 4.0, 'stress': 7.0})
        and abs(A.net_pts(10.0, LA.SLIP_STRESS, None) - 13.0) < 1e-12 and inst.get('MNQ') == (USD_PT['NQ'], LA.COMM) and inst.get('MES') == (USD_PT['ES'], LA.COMM) and inst.get('M2K', (USD_PT['RTY'], LA.COMM)) == (USD_PT['RTY'], LA.COMM))
    eom, opx = calendar_feats(np.array([(np.datetime64(d) - np.datetime64('1970-01-01')).astype(int) for d in ('2020-03-18', '2020-03-20', '2020-03-23', '2020-03-31', '2020-12-30')]))
    chk('calendar: weekdays to month-end (9, 7, 6, 0, 1) and to the third-Friday option expiry (2, 0, 19, 13, 12 = Jan 15 2021 is the next one, holidays ignored)', list(eom) == [9, 7, 6, 0, 1] and list(opx) == [2, 0, 19, 13, 12])
    world = synth_world(); M, S = world['NQ']; T = sess_tables(M, S); D = daily_context(T); n = len(S); ok = True
    for i in range(1, n):
        same = S.code[i] == S.code[i - 1] and S.ord[i] - S.ord[i - 1] <= 4; e = [M['h'][S.off[i - 1]:S.off[i - 1] + S.n[i - 1]].max(), M['l'][S.off[i - 1]:S.off[i - 1] + S.n[i - 1]].min(), M['c'][S.off[i - 1] + S.n[i - 1] - 1]]
        ok &= eq([D['pdh'][i], D['pdl'][i], D['pdc'][i]], e if same else [np.nan] * 3)
    chk('previous-day high / low / close = the previous session\'s (brute force over the minute table); NaN on a contract change (a roll gap is never a level) and on the first session', ok and np.isnan(D['pdh'][0]) and np.isnan(D['pdh'][40]) and not np.isnan(D['pdh'][41]))
    wk = pd.to_datetime(S.date).dt.isocalendar(); ok = True; cnt = 0
    for i in range(n):
        pw = ((pd.Timestamp(S.date[i]) - pd.Timedelta(days=7)).isocalendar()); js = [j for j in range(n) if (wk.year[j], wk.week[j]) == (pw.year, pw.week)]
        v = len(js) >= 3 and len({S.code[j] for j in js} | {S.code[i]}) == 1; e = [max(T['h'][j] for j in js), min(T['l'][j] for j in js)] if v else [np.nan, np.nan]; ok &= eq([D['pwh'][i], D['pwl'][i]], e); cnt += v
    chk(f'prior-week high / low (previous ISO week, >= 3 sessions, one contract = this session\'s), brute force on every session ({cnt} defined)', ok and cnt > 20)
    Tc = dict(o=np.full(400, 100.0), h=np.full(400, 105.0), l=np.full(400, 95.0), c=np.full(400, 100.0), ord=14000 + np.arange(400), code=np.array(['X'] * 400), date=pd.to_datetime(pd.Series(np.datetime64('2012-01-02') + np.arange(400))))
    Dc = daily_context(Tc); chk('flat world: daily ATR20 ratio = 1 once 100 values exist, 1 / 5 / 20-day returns 0, position in the 20-day range 0.5 at the midpoint', eq(Dc['datr_ratio'][200:210], np.ones(10)) and eq(Dc['r1'][50:55], np.zeros(5)) and eq(Dc['r5'][50:55], np.zeros(5)) and eq(Dc['r20'][50:55], np.zeros(5)) and np.isnan(Dc['datr_ratio'][20])
        and eq(((Dc['cs_prev'] - Dc['lo20']) / (Dc['hi20'] - Dc['lo20']))[50:60], np.full(10, 0.5)) and eq(Dc['hi20'][50:52] - Dc['lo20'][50:52], np.full(2, 10.0)) and np.isnan(Dc['hi20'][19]) and not np.isnan(Dc['hi20'][20]))
    Tt = dict(Tc); Tt['c'] = 100.0 + np.arange(400); Tt['o'] = Tt['c'] - 1; Tt['h'] = Tt['c'] + 1; Tt['l'] = Tt['o'] - 1; code = np.array(['X'] * 400, dtype=object); code[200:] = 'Y'; Tt['code'] = code; Tt['c'][200:] += 500; Tt['o'][200:] += 500; Tt['h'][200:] += 500; Tt['l'][200:] += 500
    Dt = daily_context(Tt)
    chk('returns use same-contract changes only: closes rise 1 a session with a +500 jump at the roll (session 200); daily ATR 3 -> 1-, 5- and 20-day returns over ATR = 1/3, 5/3, 20/3 across the roll (the jump is never a return)',
        np.allclose(Dt['r1'][190:199], 1 / 3) and abs(Dt['r1'][201] - 1 / 3) < 1e-9 and abs(Dt['r5'][203] - 5 / 3) < 1e-9 and abs(Dt['r20'][205] - 20 / 3) < 1e-9 and abs(Dt['r20'][240] - 20 / 3) < 1e-9)
    Rm = minute_running(M, S); ok = True; rg = np.random.default_rng(0)
    for s_ in (0, 7, 45, 99, 129):
        for k in rg.integers(0, S.n[s_], 6):
            ix = int(S.off[s_] + k); ok &= eq(brute_levels(M, S, T, s_, ix), (Rm['onh'][ix], Rm['onl'][ix], Rm['vwap'][ix], Rm['cum_delta'][ix])) or bool(np.allclose(brute_levels(M, S, T, s_, ix), (Rm['onh'][ix], Rm['onl'][ix], Rm['vwap'][ix], Rm['cum_delta'][ix]), equal_nan=True))
    chk('running overnight high / low (before 09:30 ET, frozen after), session VWAP (hlc3 x volume) and cumulative delta / volume: equal to a slice-and-sum brute force at 30 random minutes', ok)
    M0 = {k: v.copy() for k, v in M.items()}; M0['ask'][:] = 0; M0['bid'][:] = 0; chk('cumulative flow is NaN where no side volume exists (coverage < 50% of volume)', np.isnan(minute_running(M0, S)['cum_delta']).all())
    with market_ctx('NQ'):
        B = A.time_bars_full('1h', M, S)
    mb = market_bars('NQ', '1h', M, S, EMPTY_VX); X = mb['X']; i = 700; si = np.searchsorted(S.off, B['gm'][i], 'right') - 1; ge = B['gm'][i] + 59; px, at = float(B['c'][i]), float(B['atr'][i]); b = brute_levels(M, S, T, si, ge)
    chk('bar context: distances are (close - level) / ATR14 of the bar\'s own timeframe: VWAP, overnight high / low, prior-day high / low / close of one bar equal the brute-force values', abs(X[i, CI['d_vwap']] - (px - b[2]) / at) < 1e-4 and abs(X[i, CI['d_onh']] - (px - b[0]) / at) < 1e-4
        and abs(X[i, CI['d_pdh']] - (px - D['pdh'][si]) / at) < 1e-4 and abs(X[i, CI['d_pdl']] - (px - D['pdl'][si]) / at) < 1e-4 and abs(X[i, CI['d_pdc']] - (px - D['pdc'][si]) / at) < 1e-4)
    ab = abs_end_minutes(B); j = np.arange(len(ab)); chk('absolute close time: strictly increasing along the bars of a market (time-ordered layout) and equal to open + m_end', (np.diff(ab) > 0).all() and ab[5] == ST.session_open_utc_us(str(np.datetime64('1970-01-01') + int(B['dm'][5]))) // 60_000_000 + int(B['m_end'][5]))
    # cross-market alignment by timestamp: ZN misses sessions 60-69, ES starts at session 30; brute force over (bar, other market)
    P, mbs = synth_pool(world); ok, nn_, nz = True, 0, 0
    for r in ('NQ', 'ES', 'ZN'):
        for o in ('NQ', 'ES', 'ZN'):
            xo = mbs[r]['X'][:, CI[f'x_{o}_1']:CI[f'x_{o}_24'] + 1]
            if r == o:
                ok &= bool(np.isnan(xo).all()); continue
            for i in range(0, len(mbs[r]['ae']), 37):
                t = mbs[r]['ae'][i]; cand = np.flatnonzero(mbs[o]['ae'] <= t); e = np.full(3, np.nan)
                if len(cand) and t - mbs[o]['ae'][cand[-1]] < mbs[r]['tfm']:
                    jj = cand[-1]; a_ = float(mbs[o]['B']['atr'][jj]); pcs = A.atr_series(mbs[o]['B'])[1]
                    for c_, k in enumerate(XH):
                        if jj - k >= 0 and a_ > 0:
                            e[c_] = (np.sum(mbs[o]['B']['c'][jj - k + 1:jj + 1].astype(float) - pcs[jj - k + 1:jj + 1])) / a_
                ok &= bool(np.allclose(xo[i], e, atol=1e-4, equal_nan=True)); nn_ += int(np.isfinite(e).any()); nz += int(np.isnan(e).all())
    chk(f'cross-market alignment (by close timestamp, only bars closed at or before t, within one bar): equals a brute-force scan for every 37th bar of 3 markets; {nn_} cells with data, {nz} NaN (market not trading / not yet started), own market NaN', ok and nn_ > 100 and nz > 50)
    vxs = synth_vx(S); t0 = int(np.sort(mbs['NQ']['ae'])[len(mbs['NQ']['ae']) * 93 // 100]); Pv, _ = synth_pool(world, vx=vxs); P2, _ = synth_pool(world, vx=vxs, probe=t0); lo = Pv['ae'] <= t0; nqlo = lo & (Pv['mkt'] == 0)
    never = {f'x_{m}_{k}' for m in MARKETS if m not in world or m == 'NQ' for k in XH}; live = {n: bool(np.isfinite(Pv['X'][nqlo, CI[n]]).any()) for n, _ in CTX if n not in never}; chg = {n: not eq(Pv['X'][~lo, CI[n]], P2['X'][~lo, CI[n]]) for n in live}
    chk(f'causality across markets: mutating every minute that starts at/after t0 in EVERY market (session volume totals recomputed, VX marks available after t0 changed) leaves all inputs of the {int(lo.sum())} bars closed by t0 '
        f'bit-identical (F, ATR, valid, all context incl. cross-market); t0 is late enough that each of the {len(live)} fillable columns (daily ATR ratio and VX included) has values before it, and the probe moves each of them after it',
        len(Pv['ae']) == len(P2['ae']) and eq(Pv['F'][lo], P2['F'][lo]) and eq(Pv['X'][lo], P2['X'][lo]) and eq(Pv['atr'][lo], P2['atr'][lo]) and np.array_equal(Pv['valid'][lo], P2['valid'][lo]) and not eq(Pv['F'][~lo], P2['F'][~lo])
        and all(live.values()) and len(live) == NX - len(never) and all(v for n, v in chg.items() if n not in ('to_eom', 'to_opex')) and (~lo).sum() > 200)
    vx = vx_arrays(pd.DataFrame(dict(mark=[20.0, 21.0, 22.0, 23.0, 24.0, 25.0, 26.0], avail_utc=pd.to_datetime(['2012-01-02 21:00', '2012-01-03 21:00', '2012-01-04 21:00', '2012-01-05 21:00', '2012-01-06 21:00', '2012-01-09 21:00', '2012-01-10 21:00'], utc=True),
                                     px_ratio=[1, 1.05, 1.1, 1.0, 1.1, 1.2, 1.3])))
    chk('VX arrays: avail = epoch minute of avail_utc (7 days apart = 10,080), 5-mark change = ln px_ratio ratio (a same-contract chain), NaN before 5 marks', np.isnan(vx['chg5'][:5]).all() and abs(vx['chg5'][5] - np.log(1.2)) < 1e-12 and abs(vx['chg5'][6] - np.log(1.3 / 1.05)) < 1e-12 and vx['avail'][5] - vx['avail'][0] == 7 * 1440)
    ae = mbs['NQ']['ae']; vx2 = dict(avail=np.array([ae[100], ae[130]], np.int64), level=np.array([20.0, 30.0]), chg5=np.array([0.1, 0.2])); Xq = market_bars('NQ', '1h', M, S, vx2)['X']; Xv, Xc = Xq[:, CI['vx_level']], Xq[:, CI['vx_chg5']]
    k5 = int(np.searchsorted(ae, ae[130] + 5 * 1440, 'right'))
    chk('VX in the context (as-of by close time, cv-118): NaN before the first mark is available, ln(level) from the bar that closes AT its avail minute, the next mark from its own; stale after 5 days -> NaN',
        np.isnan(Xv[99]) and abs(Xv[100] - np.log(20.0)) < 1e-6 and abs(Xv[129] - np.log(20.0)) < 1e-6 and abs(Xv[130] - np.log(30.0)) < 1e-6 and abs(Xc[130] - 0.2) < 1e-6 and np.isnan(Xv[k5]) and not np.isnan(Xv[k5 - 1]))
    return selftest2(res, chk, world, P, mbs, t_all)


def selftest2(res, chk, world, P, mbs, t_all):
    nb = P['mk_off']; ids = [MARKETS[i] for i in P['mk_roots']]
    chk('pool: markets in MARKETS order with offsets covering every bar, market id = index in MARKETS, per-market bar order is time order, valid never reaches across a market boundary (first 63 bars invalid)',
        ids == ['NQ', 'ES', 'ZN'] and nb[-1] == len(P['ae']) and all((P['mkt'][nb[k]:nb[k + 1]] == MARKETS.index(r)).all() and (np.diff(P['ae'][nb[k]:nb[k + 1]]) > 0).all() and not P['valid'][nb[k]:nb[k] + 63].any() for k, r in enumerate(ids)))
    days = np.unique(world['NQ'][0]['dm']); D = lambda k: str(np.datetime64('1970-01-01') + int(days[k])); fc = dict(train=(D(0), D(89)), calib=(D(90), D(104)), test=(D(105), D(129)))
    es_first = int(P['dm'][nb[1]:nb[2]][P['valid'][nb[1]:nb[2]]].min()); tr = A.split_idx(P, fc['train']); cnt = {r: int((P['mkt'][tr] == MARKETS.index(r)).sum()) for r in ids}
    chk(f'pooled training set: contains every market that exists in the window (counts {cnt}); ES enters only from its first session (no ES sample before it); calibration / test per market select that market only and only its dates',
        all(c > 500 for c in cnt.values()) and P['dm'][tr][P['mkt'][tr] == MARKETS.index('ES')].min() >= es_first and all((P['mkt'][split_market(P, r, fc, k)] == MARKETS.index(r)).all() for r in ids for k in ('train', 'calib', 'test'))
        and P['dm'][split_market(P, 'NQ', fc, 'test')].min() >= days[105] and P['dm'][split_market(P, 'NQ', fc, 'calib')].max() <= days[104])
    minutes = lambda r: world[r][0]; sel, rank = A.sample_set(P, 1, fc['calib'][0]); sessions = lambda r: world[r][1]; R = pool_outcomes(P, sel, minutes, sessions); pos = np.full(len(P['c']), -1, np.int64); pos[sel] = np.arange(len(sel))
    k = 1; a_, b_ = nb[k], nb[k + 1]; sm = sel[(sel >= a_) & (sel < b_)]; Rd = A.outcomes_time_bars({key: P[key][a_:b_] for key in OUT_KEYS}, world['ES'][0], sm - a_)
    chk('pooled outcomes = A.outcomes_time_bars market by market on that market\'s OWN minute table (ES slice compared with a direct call)', all(np.array_equal(R[key][pos[sm]], Rd[key]) for key in ('cls', 'gu', 'gd', 'xu', 'xd', 'has')))
    roots = ['NQ', 'ES']; lg = lgb_learner(cols_for(False)); seen = {}

    def spy(Pq, fit, es, yv_, ca, te):                 # records the index sets the fold hands the learner
        seen.update(fit=fit, es=es, ca=ca, te=te); return lg(Pq, fit, es, yv_, ca, te)
    out, art = run_fold_ctx(P, R, pos, rank, 1, fc, spy, roots); fr = out['ES']; dmx = lambda k: P['dm'][seen[k]]; fire, gp, _ = A.fires_of(fr); ex = np.where(fr['d'] == 1, fr['T']['exit_u'], fr['T']['exit_d'])
    trn = np.r_[seen['fit'], seen['es']]
    chk(f'fold (learner A, pooled fit on NQ + ES + ZN): each traded market gets its own tau and calibrator, test rows are that market\'s test samples; the index sets handed to the learner: fit / early-stop / calibration / test share no '
        f'row, fit dates < early-stop dates <= train end < calibration dates <= calibration end < test dates, fit holds all 3 markets, calibration / test only the traded two; each of the {int(fire.sum())} ES fires has a path and exits '
        'after its bar closed (exit clock > m_end)',
        set(out) == {'NQ', 'ES'} and 'skipped' not in out['NQ'] and 'skipped' not in fr and fr['tau'] != out['NQ']['tau'] and (P['mkt'][fr['te']] == 1).all() and (P['mkt'][out['NQ']['te']] == 0).all() and P['m_end'][fr['te']].max() <= A.LAST_ENTRY_M
        and 0 < fr['calib_fire_share'] <= 0.25 and len(fr['conf']) == len(fr['te']) == len(fr['cls']) and len(np.unique(np.r_[trn, seen['ca'], seen['te']])) == len(trn) + len(seen['ca']) + len(seen['te'])
        and dmx('fit').max() < dmx('es').min() and dmx('es').max() <= days[89] < dmx('ca').min() and dmx('ca').max() <= days[104] < dmx('te').min() and dmx('te').max() <= days[129]
        and set(P['mkt'][seen['fit']].tolist()) == {0, 1, 3} and set(P['mkt'][seen['ca']].tolist()) == {0, 1} == set(P['mkt'][seen['te']].tolist()) and np.array_equal(seen['te'], np.r_[out['NQ']['te'], fr['te']])
        and fr['n'] == dict(fit=len(seen['fit']), es=len(seen['es']), calib=int((P['mkt'][seen['ca']] == 1).sum()), test=len(fr['te']), fit_own=int((P['mkt'][seen['fit']] == 1).sum()), es_own=int((P['mkt'][seen['es']] == 1).sum()))
        and fr['n']['fit_own'] > 0 and fire.sum() > 0 and fr['T']['has'][fire].all() and (ex[fire] > fr['T']['m_end'][fire]).all() and fr['info']['dead'] == dead_names(cols_for(False), dead_cols(P, seen['fit'], cols_for(False))))
    g = fr['info']['gain_by_group']; chk('LightGBM gain by group sums to 1 over the 7 groups present', abs(sum(g.values()) - 1) < 1e-9 and set(g) <= set(GROUP_NAMES.values()) and len(g) == 7)
    with cost_ctx('ES'):
        st = A.cell_stats('t', [fr], 5, 1, USD_PT['ES'])
    with cost_ctx('NQ'):
        st2 = A.cell_stats('t', [fr], 5, 1, USD_PT['NQ'])
    st3 = A.cell_stats('t', [fr], 5, 1); g_, at_ = gp[fire], fr['atr'][fire]
    chk('costs in a cell: an ES (MES $5 / pt) cell inside cost_ctx nets gross x 5 - $7.00 (stressed - $14.50) per trade with break-even hit rate mean(0.5 + 7 / (2 x 5 x ATR)); the same fold priced as NQ inside cost_ctx equals row 429\'s '
        'default path (gross x 2 - $4.00 / $7.00, break-even 0.5 + 4 / (2 x 2 x ATR)); the day-block null of the ES cell is priced at the ES cost too (its mean is $3.00 a trade below the same null at the flat $4)',
        fire.any() and abs(st['mean_net_base'] - float(np.mean(g_ * 5.0 - 7.0))) < 1e-9 and abs(st['mean_net_stress'] - float(np.mean(g_ * 5.0 - 14.5))) < 1e-9 and abs(st['breakeven_hit_rate'] - float(np.mean(0.5 + 7.0 / (10.0 * at_)))) < 1e-12
        and abs(st2['mean_net_base'] - float(np.mean(g_ * 2.0 - 4.0))) < 1e-9 and abs(st2['mean_net_stress'] - float(np.mean(g_ * 2.0 - 7.0))) < 1e-9 and abs(st2['breakeven_hit_rate'] - float(np.mean(0.5 + 4.0 / (4.0 * at_)))) < 1e-12
        and all(st2[k] == st3[k] for k in ('mean_net_base', 'mean_net_stress', 'breakeven_hit_rate', 'p_day_block')) and st2['null'] == st3['null'] and abs(float(np.nanmean(A.perm_null([fr], 5, A.SEED, 5.0))) - st['null']['mean'] - 3.0) < 1e-9 and A.COSTS == {'base': 4.0, 'stress': 7.0})
    torch.manual_seed(0); net = CtxNet(NX); npar = NN.n_params(net); z = lambda bs: (torch.zeros(bs, W, NN.NIN), torch.zeros(bs, 4), torch.zeros(bs, dtype=torch.long), torch.zeros(bs, 2 * NX), torch.zeros(bs, dtype=torch.long))
    chk(f'CtxNet: {npar:,} parameters (< 60,000, row 429\'s SeqNet has {NN.n_params(NN.SeqNet()):,}); logits [B, 3]; SeqNet.forward is unchanged by the trunk split (bit-identical to head(cat(trunk...)))', npar < 60_000 and net(*z(5)).shape == (5, 3)
        and bool((lambda m_: torch.equal(m_.eval()(*z(3)[:3]), m_.head(torch.cat([m_.trunk(z(3)[0]), z(3)[1], m_.dow(z(3)[2])], 1))))(NN.SeqNet())))
    zero_mk = float(net.mk.weight.abs().max()) == 0.0
    with torch.no_grad():
        net.mk.weight.normal_()                       # the embedding starts at zero (review fix 1); give it values so the market-id input can be probed
    net.eval(); i1 = np.array([int(np.flatnonzero(P['valid'])[500])]); Pn = {k_: v.copy() for k_, v in P.items()}; t = int(i1[0]); Pn['F'][t + 1:] = Pn['F'][t + 1:] * 3 + 7; Pn['X'][t + 1:] = Pn['X'][t + 1:] * 3 + 7; Pn['F'][:t - W + 1] = 99.0
    ds = functools.partial(CtxWindowSet, cols=cols_for(False)); Px = {k_: v.copy() for k_, v in P.items()}; Px['X'][t, 0] += 5.0; Pm = {k_: v.copy() for k_, v in P.items()}; Pm['mkt'][t] = 3
    o1, o2, o3, o4 = (net(*ds(Q, i1)[[0]]) for Q in (P, Pn, Px, Pm))
    chk('CtxNet causality / use of context: changing every bar and context row after t and every bar older than the window leaves sample t\'s output bit-identical; changing its own context value or market id (embedding given values) changes it; '
        'the market embedding is all zero at construction', torch.equal(o1, o2) and not torch.equal(o1, o3) and not torch.equal(o1, o4) and zero_mk)
    outb, artb = run_fold_ctx(P, R, pos, rank, 1, fc, nn_learner(cols_for(False)), roots); frb = outb['NQ']
    chk('fold (learner B, pooled net): runs for both traded markets, probabilities calibrated per market, shapes consistent, params < 60k reported', 'skipped' not in frb and 'skipped' not in outb['ES'] and frb['info']['params'] < 60_000 and len(frb['conf']) == len(frb['te']) and np.isfinite(frb['conf']).all() and 0 <= frb['tau'] <= 1)
    Pa = np.isfinite(P['X'][:, CI['x_ZN_1']]) & (P['mkt'] == 0); c6 = cols_for(True)
    chk('ablation: the no-cross-market column set drops exactly the 24 group-6 columns, keeps the rest; design widths follow', len(cols_for(False)) - len(c6) == 24 and not (GROUP_OF[c6] == 6).any() and design_ctx(P, np.arange(70, 75), c6).shape[1] == W * NF + 3 + len(c6) and Pa.any())
    with torch.no_grad():
        chk('fixed context scaling: centre / scale constants defined for every column (no data-derived constant)', np.isfinite(CTX_CENTER).all() and (CTX_SCALE > 0).all() and len(CTX_CENTER) == NX)
    return selftest3(res, chk, world, P, R, pos, rank, fc, days, (out, art), (outb, artb), t_all)


def raises(fn, text=''):
    """True when fn() raises an AssertionError whose message contains `text`."""
    try:
        fn()
    except AssertionError as e:
        return text in str(e)
    return False


def brute_daily(T, si):
    """Loop-and-slice daily context of session si from completed sessions only (independent of daily_context's pandas): (r1, r5, r20, datr_ratio, chain close before si, pc of si, lo20, hi20)."""
    n = si + 1; pc = np.array([T['c'][j - 1] if j > 0 and T['code'][j] == T['code'][j - 1] else T['o'][j] for j in range(n)]); dp = T['c'][:n] - pc
    tr = np.array([max(T['h'][j] - T['l'][j], abs(T['h'][j] - pc[j]), abs(T['l'][j] - pc[j])) for j in range(n)]); datr = np.array([tr[max(0, j - 19):j + 1].mean() if j >= 9 else np.nan for j in range(n)])
    prior = datr[si - 1] if si >= 1 else np.nan; w = datr[max(0, si - 251):max(si - 1, 0)]; w = w[np.isfinite(w)]; ratio = prior / np.median(w) if len(w) >= 100 else np.nan
    r = [dp[si - k:si].sum() / prior if si - k - 1 >= 0 else np.nan for k in (1, 5, 20)]; cs = np.cumsum(dp); full = si >= 20
    hi = max(cs[j] + T['h'][j] - T['c'][j] for j in range(si - 20, si)) if full else np.nan; lo = min(cs[j] + T['l'][j] - T['c'][j] for j in range(si - 20, si)) if full else np.nan
    return r[0], r[1], r[2], ratio, (cs[si - 1] if si >= 1 else np.nan), pc[si], lo, hi


def brute_calendar(dm):
    """Weekdays left in the month after trade date `dm` (a weekday) and weekdays from it to the third Friday (this month's, else next month's), by a day loop on datetime.date."""
    import datetime as dt
    d = dt.date(1970, 1, 1) + dt.timedelta(int(dm)); nxt = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1); wd = lambda a, b: sum(1 for k in range((b - a).days) if (a + dt.timedelta(k)).weekday() < 5)
    f3 = lambda y, m: [dt.date(y, m, k) for k in range(1, 22) if dt.date(y, m, k).weekday() == 4][2]; f = f3(d.year, d.month); f = f if d <= f else f3(nxt.year, nxt.month)
    return wd(d + dt.timedelta(1), nxt), wd(d, f), d.weekday() < 5


def selftest3(res, chk, world, P, R, pos, rank, fc, days, resA, resB, t_all):
    """Review-fix checks: bar-context values by brute force, the dead-column rule on a market that enters late, cache integrity + label-cache key, look guard, frozen model round trip."""
    M, S = world['NQ']; nq = int(P['mk_off'][1]); X = P['X'][:nq]; gm = P['gm'][:nq]; atr = P['atr'][:nq].astype(np.float64); px = P['c'][:nq].astype(np.float64); ms = P['m_start'][:nq]; T = sess_tables(M, S); Dd = daily_context(T); so = S.off.to_numpy()
    cum = lambda k: np.r_[0.0, np.cumsum(M[k].astype(np.float64))]; ca_, cb_, cv_ = cum('ask'), cum('bid'), cum('v'); ba, bb, bv = (c_[gm + 60] - c_[gm] for c_ in (ca_, cb_, cv_))       # bar sums straight from the minutes
    names = ('atr_slot', 'delta60', 'r1', 'r5', 'r20', 'datr_ratio', 'pos20', 'd_onl', 'd_pwh', 'd_pwl', 'to_eom', 'to_opex'); okv = {k: True for k in names}; nfin = {k: 0 for k in names}; rg = np.random.default_rng(1)
    for i in np.unique(np.r_[rg.integers(64, nq, 60), rg.integers(int(nq * 0.9), nq, 40)]):
        si = int(np.searchsorted(so, gm[i], 'right') - 1); a_ = atr[i]; e = {}; js = np.flatnonzero(ms[:i] == ms[i])[-20:]; f = atr[js]; f = f[np.isfinite(f)]; e['atr_slot'] = a_ / f.mean() if len(f) >= 10 else np.nan
        lo_ = max(0, i - 59); d_, p_, v_ = (ba[lo_:i + 1] - bb[lo_:i + 1]).sum(), (ba[lo_:i + 1] + bb[lo_:i + 1]).sum(), bv[lo_:i + 1].sum(); e['delta60'] = d_ / p_ if (i + 1 - lo_ >= 30 and p_ > 0 and p_ >= 0.5 * v_) else np.nan
        r1, r5, r20, ratio, csp, pc, l20, h20 = brute_daily(T, si); e.update(r1=r1, r5=r5, r20=r20, datr_ratio=ratio); e['pos20'] = (csp + px[i] - pc - l20) / (h20 - l20) if (si >= 20 and h20 > l20) else np.nan
        e['d_onl'] = (px[i] - brute_levels(M, S, T, si, int(gm[i]) + 59)[1]) / a_; e['d_pwh'] = (px[i] - Dd['pwh'][si]) / a_; e['d_pwl'] = (px[i] - Dd['pwl'][si]) / a_; eom, opx, weekday = brute_calendar(P['dm'][i])
        if weekday:
            e['to_eom'], e['to_opex'] = float(eom), float(opx)
        for k, v in e.items():
            got = float(X[i, CI[k]]); okv[k] &= bool((np.isnan(v) and np.isnan(got)) or abs(got - v) <= 1e-4 * max(1.0, abs(v))); nfin[k] += int(np.isfinite(v))
    chk(f'bar context values vs an independent loop on the minute / session tables at ~100 random NQ bars: ATR vs the same clock slot of the prior 20 sessions, 60-bar delta share (bar sums rebuilt from the minutes), 1 / 5 / 20-day returns '
        f'and the daily ATR ratio and 20-day position (session loop), distance to the overnight low and the prior-week high / low, weekdays to month-end / option expiry (date loop, weekday dates). Finite cases per column {nfin}; failing {[k for k, v in okv.items() if not v]}',
        all(okv.values()) and min(nfin.values()) >= 10)
    # --- dead-column rule: RTY enters at session 85, so its rows and every finite x_RTY_* value fall after the fit set (fit = sessions before the early-stop tail, which starts near session 76)
    wl = synth_world(specs=(('NQ', 5, None), ('ES', 6, None), ('RTY', 8, 85))); Pl, _ = synth_pool(wl); ml, sl = (lambda r: wl[r][0]), (lambda r: wl[r][1]); selL, rankL = A.sample_set(Pl, 1, fc['calib'][0]); RL = pool_outcomes(Pl, selL, ml, sl)
    posL = np.full(len(Pl['c']), -1, np.int64); posL[selL] = np.arange(len(selL)); cols = cols_for(False); xr = [CI[f'x_RTY_{k}'] for k in XH]; late = Pl['dm'] >= days[90]; P2 = dict(Pl); X2 = Pl['X'].copy()
    X2[np.ix_(late, xr)] = np.random.default_rng(4).normal(0, 1, (int(late.sum()), 3)).astype(np.float32); P2['X'] = X2; roots3 = ['NQ', 'ES', 'RTY']; cn = [CTX[i][0] for i in cols]
    same = lambda r1, r2: all('skipped' not in r1[r] and r1[r]['tau'] == r2[r]['tau'] and all(np.array_equal(r1[r][k], r2[r][k]) for k in ('conf', 'd', 'te')) and np.array_equal(A.fires_of(r1[r])[0], A.fires_of(r2[r])[0]) for r in roots3)
    rA1, aA1 = run_fold_ctx(Pl, RL, posL, rankL, 1, fc, lgb_learner(cols), roots3); rA2, _ = run_fold_ctx(P2, RL, posL, rankL, 1, fc, lgb_learner(cols), roots3); dl = rA1['NQ']['info']['dead']; dd = np.isin(cn, dl); te = rA1['NQ']['te']
    nfire = {r: int(A.fires_of(rA1[r])[0].sum()) for r in roots3}; fin_te = float(np.isfinite(Pl['X'][te][:, xr]).mean())
    chk(f'dead-column rule, learner A: RTY starts at session 85 -> no RTY row and no finite x_RTY_* value in the fit set (RTY fit rows {rA1["RTY"]["n"]["fit_own"]}, early-stop rows {rA1["RTY"]["n"]["es_own"]}), x_RTY_1 / 4 / 24 are in the fold\'s dead list '
        f'(with the absent markets\' and VX columns; a live column such as x_ES_1 or d_vwap is not); {fin_te:.0%} of the NQ test rows carry real x_RTY values, and replacing them by unit-scale random numbers from the calibration window on moves no '
        f'confidence, direction, tau or fire of NQ / ES / RTY (fires {nfire}); the masked design matrices are identical, the unmasked ones differ',
        rA1['RTY']['n']['fit_own'] == 0 and {'x_RTY_1', 'x_RTY_4', 'x_RTY_24', 'x_ZN_1', 'vx_level'} <= set(dl) and not {'x_ES_1', 'x_NQ_1', 'd_vwap', 'atr_slot'} & set(dl) and fin_te > 0.9 and same(rA1, rA2) and sum(nfire.values()) > 0
        and eq(design_ctx(Pl, te, cols, dd), design_ctx(P2, te, cols, dd)) and not eq(design_ctx(Pl, te, cols), design_ctx(P2, te, cols)) and np.isnan(design_ctx(P2, te, cols, dd)[:, W * NF + 3 + np.flatnonzero(dd)]).all())
    rB1, aB1 = run_fold_ctx(Pl, RL, posL, rankL, 1, fc, nn_learner(cols), roots3); rB2, _ = run_fold_ctx(P2, RL, posL, rankL, 1, fc, nn_learner(cols), roots3); ds0 = functools.partial(CtxWindowSet, cols=cols); wmk = aB1[0].mk.weight.detach().numpy()
    moved = float(np.abs(NN.predict_logits(aB1[0], Pl, te, ds_fn=ds0) - NN.predict_logits(aB1[0], P2, te, ds_fn=ds0)).max()); nfb = {r: int(A.fires_of(rB1[r])[0].sum()) for r in roots3}
    chk(f'dead-column rule, learner B (the net that had random weights on never-trained inputs): same world, same replacement -> no confidence, direction, tau or fire of NQ / ES / RTY moves (fires {nfb}); control: the SAME fitted net fed the '
        f'unmasked rows moves its logits by up to {moved:.3f}; the dead list equals learner A\'s; the market embedding of RTY (no fit row) and of the absent markets is exactly zero after training, NQ\'s and ES\'s are not',
        same(rB1, rB2) and moved > 1e-3 and rB1['NQ']['info']['dead'] == dl and (wmk[[MARKETS.index(m) for m in MARKETS if m not in ('NQ', 'ES')]] == 0).all() and np.abs(wmk[0]).max() > 0 and np.abs(wmk[1]).max() > 0 and sum(nfb.values()) > 0)
    pn = powered_note('RTY', [rA1['RTY']], {2017: 'too thin'}); pq_ = powered_note('NQ', [rA1['NQ']], {})
    chk('powered note (review finding 2): a market whose fold has no fit row of its own is listed as zero-shot with its per-fold counts; a market with fit rows is not; the years rule text is marked AMBIG',
        pn['zero_shot_folds'] == [int(rA1['RTY']['year'])] and pn['by_fold'][int(rA1['RTY']['year'])]['fit_rows_this_market'] == 0 and pn['folds_skipped'] == [2017] and pq_['zero_shot_folds'] == []
        and pq_['by_fold'][int(rA1['NQ']['year'])]['fit_rows_this_market'] == rA1['NQ']['n']['fit_own'] > 0 and YEARS_RULE.startswith('AMBIG:'))
    # --- cache integrity and the label-cache key
    mins, sess = (lambda r: world[r][0]), (lambda r: world[r][1]); sel = np.flatnonzero(pos >= 0); key0 = cache_key(P, sel, mins, sess); wp = lambda **kw: dict(P, **kw); g0 = int(P['gm'][700]) + 59; swap = lambda Mx: (lambda r: Mx if r == 'NQ' else mins(r))
    Mc = dict(M); Mc['c'] = M['c'].copy(); Mc['c'][g0] += 0.25; Mh = dict(M); Mh['h'] = M['h'].copy(); Mh['h'][g0 + 1] += 50.0; Ms, Ss = subset_sessions(M, S, np.r_[False, np.ones(len(S) - 1, bool)])
    bad = dict(close=raises(lambda: cache_key(P, sel, swap(Mc), sess), "'close': 1"), close_in_walk=raises(lambda: pool_outcomes(P, sel, swap(Mc), sess), "'close': 1"),
               shorter_table=raises(lambda: cache_key(P, sel, swap(Ms), lambda r: Ss if r == 'NQ' else sess(r)), 'NQ: the pool does not fit'), sess_last=raises(lambda: cache_key(wp(sess_last=P['sess_last'] + 1), sel, mins, sess), 'sess_last'),
               dm=raises(lambda: cache_key(wp(dm=P['dm'] + 1), sel, mins, sess), "'dm'"), m_start=raises(lambda: cache_key(wp(m_start=P['m_start'] + 60), sel, mins, sess), 'm_start'), m_end=raises(lambda: cache_key(wp(m_end=P['m_end'] + 1), sel, mins, sess), 'm_end'))
    keys = dict(same=cache_key(P, sel, mins, sess) == key0, atr=cache_key(wp(atr=P['atr'] * np.float32(1.001)), sel, mins, sess) != key0, minute_high=cache_key(P, sel, swap(Mh), sess) != key0, sample_set=cache_key(P, sel[:-1], mins, sess) != key0)
    chk(f'cache integrity (review fix 4): before a label walk every market\'s bars must agree with its minute / session cache; each of these is refused with a message naming it: {list(bad)}; the label-cache key is stable for the same '
        f'arrays and changes with the pool\'s ATR, a minute high (closes intact) or the sample set; failing {[k for k, v in {**bad, **keys}.items() if not v]}', all(bad.values()) and all(keys.values()) and len(key0) == 64)
    tmp = tempfile.mkdtemp(prefix='ctxm_selftest_')
    try:
        return selftest4(res, chk, world, P, R, sel, mins, sess, swap(Mh), wp, resA, resB, tmp, t_all)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def selftest4(res, chk, world, P, R, sel, mins, sess, mins_h, wp, resA, resB, tmp, t_all):
    f = os.path.join(tmp, 'lab_1h.npz'); R1 = pool_cell_outcomes('1h', P, sel, mins, sess, outd=tmp); z = dict(np.load(f)); poison = lambda keep_key: np.savez(f, **{k: (v * 0 + 7 if k == 'cls' else v) for k, v in z.items() if keep_key or k != 'key'})
    poison(True); Rp = pool_cell_outcomes('1h', P, sel, mins, sess, outd=tmp); Rh = pool_cell_outcomes('1h', P, sel, mins_h, sess, outd=tmp); poison(True); Ra = pool_cell_outcomes('1h', wp(atr=P['atr'] * np.float32(1.001)), sel, mins, sess, outd=tmp)
    poison(False); Rl = pool_cell_outcomes('1h', P, sel, mins, sess, outd=tmp); z2 = np.load(f)
    chk('label cache: written with its key and equal to the direct walk; a file with the SAME key is reused (a poisoned copy comes back, which proves the reuse); other minute arrays, another pool ATR or a legacy file without a key are '
        'recomputed, never reused; the recomputed file carries the new key', all(np.array_equal(R1[k], R[k]) for k in R) and set(R1) == set(R) and (Rp['cls'] == 7).all() and not (Rh['cls'] == 7).any() and not (Ra['cls'] == 7).any()
        and all(np.array_equal(Rl[k], R[k]) for k in R) and 'key' in z2.files and str(z2['key']) == str(z['key']) and np.array_equal(z2['sel'], sel))
    # --- look guard (file existence only) and argv
    d1 = os.path.join(tmp, 'look'); os.makedirs(d1); touch = lambda n, s='{}': open(os.path.join(d1, n), 'w').write(s); a0, a0r = look_decision(d1), look_decision(d1, 'x'); touch('look.json', '{"id": 7}'); a1 = look_decision(d1)
    touch('result_partial.json'); a2, a2r = look_decision(d1), look_decision(d1, 'why'); touch('result.json'); a3 = look_decision(d1); calls = []; g = globals(); old_outd, old_log = g['OUTD'], A.log_look; g['OUTD'] = d1; A.log_look = lambda *a, **k: calls.append(a) or 99
    try:
        try:
            run_stage(); refused = ''
        except SystemExit as e:
            refused = str(e.code)
    finally:
        g['OUTD'], A.log_look = old_outd, old_log
    os.makedirs(os.path.join(d1, 'frozen')); mv = archive_results(d1, 7); a4 = look_decision(d1); touch('result.json'); mv2 = archive_results(d1, 7)

    def bad_args(*a):
        try:
            parse_args(list(a)); return False
        except ValueError as e:
            return 'usage' in str(e)
    chk('look guard (review fix 10): no file -> a new look; look.json alone -> the logged look is reused; once result_partial.json or result.json exists a plain run is REFUSED (run_stage exits before logging a look or reading anything) and '
        'only --rerun-look "<label>" goes on, as a new look; the earlier result / look / frozen files are renamed with the earlier look id, never overwritten; argv: an unknown stage, --help, a missing / empty / flag-like label or any '
        'extra argument prints the usage and runs nothing',
        a0 == ('new', []) and a0r == ('rerun', []) and a1 == ('reuse', []) and a2 == ('refuse', ['result_partial.json']) and a2r == ('rerun', ['result_partial.json']) and a3 == ('refuse', ['result_partial.json', 'result.json'])
        and refused.startswith('REFUSED') and not calls and A.log_look is old_log and OUTD == old_outd and sorted(mv) == ['frozen.look7', 'look.look7.json', 'result.look7.json', 'result_partial.look7.json'] and a4 == ('new', [])
        and mv2 == ['result.look7_2.json'] and sorted(os.listdir(d1)) == ['frozen.look7', 'look.look7.json', 'result.look7.json', 'result.look7_2.json', 'result_partial.look7.json']
        and parse_args(['selftest']) == ('selftest', None) and parse_args(['run']) == ('run', None) and parse_args(['check']) == ('check', None) and parse_args(['run', '--rerun-look', ' dead-column fix ']) == ('run', 'dead-column fix')
        and all(bad_args(*a) for a in ((), ('--help',), ('train',), ('run', '--help'), ('run', '--rerun-look'), ('run', '--rerun-look', ' '), ('run', '--rerun-look', '--force'), ('run', '--rerun-look', 'a', 'b'), ('selftest', 'x'),
                                        ('build', '--rerun-look', 'a'), ('run', 'now'))))
    # --- frozen model: manifest, golden rows, reload from the files alone
    fz = os.path.join(tmp, 'frozen'); cols = cols_for(False); (out, art), (outb, artb) = resA, resB; bA = freeze('1h', 'A', 2020, art[0], art[1], cols, out['NQ'], P, outd=fz); vA = verify_frozen(bA, P)
    bB = freeze('1h', 'B', 2020, artb[0], artb[1], cols, outb['NQ'], P, outd=fz); vB = verify_frozen(bB, P); mA, mB = json.load(open(bA + '.json')), json.load(open(bB + '.json')); gA = np.load(bA + '.golden.npz')
    chk(f'frozen model (review fix 8): both learners reload from their FILES (model, calibrator thresholds, manifest) and reproduce {vA["rows"]} golden NQ test rows: raw probabilities, calibrated confidence, direction, fire at tau; the golden inputs '
        f'rebuild from the pool; the manifest constants equal this script\'s. Golden rows scored alone vs the fold\'s own test predictions: learner A max |conf diff| {vA["max_abs_conf_vs_run"]:.1e}, learner B {vB["max_abs_conf_vs_run"]:.1e}',
        vA['ok'] and vB['ok'] and vA['rows'] == GOLDEN_N == vB['rows'] and vA['inputs_rebuilt_equal'] and vB['inputs_rebuilt_equal'] and vA['max_abs_conf_vs_run'] <= 1e-12 and vA['direction_equal_run'] and vB['max_abs_conf_vs_run'] <= 1e-4
        and vB['direction_equal_run'] and all(vA['scripts_unchanged'].values()) and np.array_equal(gA['pool_idx'], out['NQ']['te'][np.unique(np.linspace(0, len(out['NQ']['te']) - 1, GOLDEN_N).astype(np.int64))]))
    chk('frozen manifest: LightGBM column names in design order (one per model feature), the net\'s input order, per-market tick and 4-tick ATR floor, cross-market lags, the net\'s centring / clip, hyper-parameters, seed, sha256 of the '
        'four scripts, the fold\'s dead columns, costs, golden-row block',
        len(mA['design_names']) == art[0].num_feature() == W * NF + 3 + len(cols) and mA['design_names'][0] == 't-63_ret' and mA['design_names'][W * NF - 1] == 't-0_volz' and mA['design_names'][W * NF:W * NF + 4] == ['m_end_hours', 'dow', 'market_id', 'd_pdh']
        and mB['net_inputs'] == list(NN_IN) and mB['design_names'] is None and mA['tick'] == {r: TICK[r] for r in MARKETS} and mA['atr_floor_pts']['NQ'] == 1.0 and abs(mA['atr_floor_pts']['RTY'] - 0.4) < 1e-12 and mA['cross_lags_bars'] == [1, 4, 24]
        and mB['nn']['clip'] == 6.0 and mB['nn']['center'] == NN.CENTER.tolist() and mB['ctx_center'] == CTX_CENTER.tolist() and mA['lgb']['hp']['num_leaves'] == A.HP['num_leaves'] and mA['seed'] == A.SEED and mA['top'] == A.TOP
        and mA['sha256']['context_model.py'] == sha256_file(os.path.abspath(__file__)) and set(mA['sha256']) == set(SCRIPTS) and mA['dead'] == out['NQ']['info']['dead'] and mB['dead'] == outb['NQ']['info']['dead'] and len(mA['dead']) > 0
        and mA['cost_usd_round_trip'] == COST['NQ'] and mA['golden']['rows'] == GOLDEN_N and mA['tau'] == out['NQ']['tau'] and mA['n'] == out['NQ']['n'])
    th = dict(np.load(bA + '.calibrator.npz')); np.savez(bA + '.calibrator.npz', **dict(th, y_0=th['y_0'] * 0.5, y_1=th['y_1'] * 0.25)); tA = verify_frozen(bA); np.savez(bA + '.calibrator.npz', **th); backA = verify_frozen(bA)
    sd = torch.load(bB + '.pt'); sd2 = {k: v.clone() for k, v in sd.items()}; sd2['head.3.bias'][0] += 0.5; torch.save(sd2, bB + '.pt'); tB = verify_frozen(bB); torch.save(sd, bB + '.pt')
    json.dump(dict(mB, cross_lags_bars=[1, 4, 12]), open(bB + '.json', 'w')); tC = verify_frozen(bB)
    chk('verify_frozen can fail: changed calibrator thresholds (learner A: confidence no longer reproduces; restored -> ok again), a changed weight (learner B: raw probabilities differ), a manifest constant that differs from the script (cross-market lags)',
        not tA['ok'] and tA['max_abs_conf'] > 1e-6 and tA['max_abs_raw'] <= 1e-12 and backA['ok'] and not tB['ok'] and tB['max_abs_raw'] > 1e-6 and not tC['ok'] and tC['constants_differ'] == ['cross_lags'] and tC['max_abs_raw'] <= 1e-6)
    print(f'{sum(res)}/{len(res)} checks passed in {time.time() - t_all:.0f} s'); sys.exit(0 if all(res) else 1)


if __name__ == '__main__':
    try:
        stage, rerun = parse_args(sys.argv[1:])
    except ValueError as e:
        sys.exit(str(e))
    {'selftest': selftest, 'build': build_stage, 'check': check_stage}[stage]() if stage != 'run' else run_stage(rerun)
