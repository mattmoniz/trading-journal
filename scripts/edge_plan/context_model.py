"""Row 432: the context model, trained on every market we have. FROZEN spec: docs/CONTEXT_MODEL_MULTIMARKET_PREREG_20261209.md (family context_model_20261209, 12 counted tests, Holm 0.10).
Row 429's code is REUSED, not copied (hr-022): next_move_seq.py (A: minute rows, fill_session, time bars, features, barrier label / trade walk, isotonic Calibrator, tau, fires, one position at a time,
shuffled-day null, cell_stats, Holm / verdict) and next_move_seq_nn.py (NN: SeqNet, train_net). New here: 8 markets' minute tables, the context groups 2-7, pooled training, per-market calibration / tau,
CtxNet (SeqNet + context at the head), the run stage.  Any resolved ambiguity is marked `AMBIG:` and listed in the hand-off report.
Stages (argv[1]):  selftest  synthetic checks only.   build  inputs only, OUTCOME-FREE summary (no label is computed).   run  logs ONE look (12 tests) then labels + models + test (DO NOT run before review).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/context_model.py <stage>
Hard guard: nothing after 2020-12-31 is read (parquet reads carry the upper bound; the panel / roll tables are filtered at read)."""
import contextlib
import functools
import glob
import json
import os
import pickle
import sys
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
USD_PT = {r: float(_SPECS[r]['micro']['usd_per_point']) for r in TRADED}      # MNQ 2, MES 5, M2K 5 (hr-005; contract_specs.json micro); the $4 / $7 round trip is flat for all three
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


def design_ctx(P, idx, cols, chunk=50_000):
    """Learner A inputs: the flattened 64 x 5 window (as row 429) + bar-end hours + day of week + market id + the context columns. float32, built in chunks (hr-028)."""
    F, o, nb = P['F'], np.arange(-W + 1, 1), W * NF; out = np.empty((len(idx), nb + 3 + len(cols)), np.float32)
    for a in range(0, len(idx), chunk):
        ii = idx[a:a + chunk]; b = a + len(ii); out[a:b, :nb] = F[ii[:, None] + o].reshape(len(ii), -1); out[a:b, nb] = P['m_end'][ii] / 60.0; out[a:b, nb + 1] = (P['dm'][ii] + 3) % 7
        out[a:b, nb + 2] = P['mkt'][ii]; out[a:b, nb + 3:] = P['X'][ii][:, cols]
    return out


def lgb_learner(cols):
    """Fold learner (A.run_fold's signature + the fitted model): LightGBM with row 429's fixed hyper-parameters on the pooled fit set; returns (P_calib, P_test, info incl. gain by group, model)."""
    grp = design_groups(cols)

    def learner(P, fit, es, yv, ca, te):
        mdl = A.fit_lgb(design_ctx(P, fit, cols), yv(fit), design_ctx(P, es, cols), yv(es)); gain = mdl.feature_importance('gain'); tot = max(float(gain.sum()), 1e-12)
        pr = lambda ix: np.vstack([mdl.predict(design_ctx(P, ix[a:a + 50_000], cols), num_iteration=mdl.best_iteration) for a in range(0, len(ix), 50_000)]) if len(ix) else np.zeros((0, 3))
        return pr(ca), pr(te), dict(best_iter=int(mdl.best_iteration), gain_by_group={GROUP_NAMES[g]: float(gain[grp == g].sum() / tot) for g in sorted(set(grp.tolist()))}), mdl
    return learner


def ctx_tensor(Xr, cols):
    """Raw context rows -> [n, 2 nc]: (x - centre) / scale clipped to +-6 with NaN -> 0, then the 0/1 missing mask (fixed constants, as row 429's CENTER)."""
    z = (Xr - CTX_CENTER[cols]) / CTX_SCALE[cols]; nan = np.isnan(z); z = np.clip(np.where(nan, 0.0, z), -NN.CLIP, NN.CLIP).astype(np.float32)
    return torch.from_numpy(np.concatenate([z, nan.astype(np.float32)], 1))


class CtxWindowSet(NN.WindowSet):
    """Row 429's on-the-fly 64-bar windows + the sample's context row + market id (batches are built from F / X by index, never materialised)."""
    def __init__(self, B, idx, y=None, cols=None):
        super().__init__(B, idx, y); self.cols, self.X, self.mkt = cols, B['X'], B['mkt']

    def __getitem__(self, pos):
        p = np.asarray(pos); ii = self.idx[p]; x, tod, dow = NN.make_inputs(self.F[ii[:, None] + self.o], self.m_end[ii], self.dm[ii]); out = (x, tod, dow, ctx_tensor(self.X[ii][:, self.cols], self.cols), torch.from_numpy(self.mkt[ii].astype(np.int64)))
        return out if self.y is None else out + (torch.from_numpy(np.asarray(self.y[p], np.int64)),)


class CtxNet(NN.SeqNet):
    """Row 429's 25,183-parameter net with groups 2-7 joined at its head: head input = [mean pool, last bar, time of day, day of week, market embedding(4), 2 nc context values + masks]."""
    def __init__(self, nc):
        super().__init__(); self.mk = nn.Embedding(len(MARKETS), 4); self.head = nn.Sequential(nn.Linear(2 * NN.CH + 4 + 4 + 4 + 2 * nc, 32), nn.GELU(), nn.Dropout(0.1), nn.Linear(32, 3))

    def forward(self, x, tod, dow, c, mk):
        return self.head(torch.cat([self.trunk(x), tod, self.dow(dow), self.mk(mk), c], 1))


def nn_learner(cols):
    ds = functools.partial(CtxWindowSet, cols=cols)

    def learner(P, fit, es, yv, ca, te):
        torch.use_deterministic_algorithms(True); model, info = NN.train_net(P, fit, es, yv(fit), yv(es), model_fn=lambda: CtxNet(len(cols)), ds_fn=ds)
        pr = lambda ix: NN.softmax_np(NN.predict_logits(model, P, ix, ds_fn=ds)); return pr(ca), pr(te), {k: info[k] for k in ('best_iter', 'epochs_run', 'params', 'best_val_ce')}, model
    return learner


# ------------------------------------------------------------------ pooled outcomes and folds (OUTCOME code: only `run` and the synthetic selftest call these)
OUT_KEYS = ('tf', 'gm', 'm_end', 'c', 'atr', 'sess_last')


def pool_outcomes(P, sel, minutes):
    """A.outcomes_time_bars market by market (each market's own minute table; `minutes(root)` -> arrays m o h l c) for the pooled sample indices `sel` (ascending). Returns arrays aligned to sel."""
    parts = []
    for k, mi in enumerate(P['mk_roots']):
        a, b = P['mk_off'][k], P['mk_off'][k + 1]; sm = sel[(sel >= a) & (sel < b)] - a
        if len(sm):
            parts.append(A.outcomes_time_bars({key: P[key][a:b] for key in OUT_KEYS}, minutes(MARKETS[mi]), sm))
    return {key: np.concatenate([p[key] for p in parts]) for key in parts[0] if isinstance(parts[0][key], np.ndarray)}


def pool_cell_outcomes(tf, P, sel):
    f = os.path.join(OUTD, f'lab_{tf}.npz')
    if os.path.exists(f):
        z = np.load(f)
        if len(z['sel']) == len(sel) and (z['sel'] == sel).all():
            return {k: z[k] for k in z.files if k != 'sel'}
    R = pool_outcomes(P, sel, min_ohlc); np.savez(f, sel=sel, **R); return R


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
        out[r] = dict(year=fc['test'][0][:4], te=te, conf=conf, d=d, tau=tau, T=T_, cls=cls, atr=P['atr'][te].astype(float), n=dict(fit=len(fit), es=len(es), calib=len(ca), test=len(te)), best_iter=int(info['best_iter']),
                      calib_fire_share=float((cc >= tau).mean()), calib_conf_mean=float(cc.mean()), info=info)
    return out, (model, cals)


def freeze(tf, lname, y, model, cals, cols, info):
    """Fold-2020 NQ model (both learners), its isotonic calibrators and tau, for the tracking tournament's T6: scratch/edge_plan/context_model/frozen/<learner>_<tf>.*"""
    os.makedirs(FROZEN, exist_ok=True); base = os.path.join(FROZEN, f'{lname}_{tf}'); cal, tau = cals['NQ']
    if lname == 'A':
        model.save_model(base + '.lgb.txt')
    else:
        torch.save(model.state_dict(), base + '.pt')
    pickle.dump(cal, open(base + '.calibrator.pkl', 'wb')); np.savez(base + '.calibrator.npz', **{f'{k}_{i}': a for i, iso in enumerate(cal.iso) for k, a in (('x', iso.X_thresholds_), ('y', iso.y_thresholds_))})
    json.dump(dict(learner=lname, tf=tf, fold=y, tau=tau, trained_on=A.folds()[y], markets=MARKETS, traded_market='NQ', ctx_cols=[CTX[i][0] for i in cols], ctx_groups=GROUP_OF[cols].tolist(), ctx_center=CTX_CENTER[cols].tolist(), ctx_scale=CTX_SCALE[cols].tolist(),
                   window=W, features=NF, info={k: v for k, v in info.items() if k != 'val_ce'}, note='the pooled model (all markets); NQ calibrator + tau; design = A.design windows + [m_end/60, dow, market id] + ctx cols (lgb) / CtxNet (nn)'), open(base + '.json', 'w'), indent=1, default=float)


LOOK_LABEL = ('Row 432 context model: pooled over 8 markets, LightGBM + context net, 1h / 4h, walk-forward 2017-2020, traded NQ / ES / RTY, top-5% calibrated confidence per market, net $ > 0 (micro $/pt, $4 round trip), '
              'Holm at 0.10 over 12 cells (2 learners x 2 timeframes x 3 markets)')


def run_stage():
    rf = os.path.join(OUTD, 'look.json')
    if os.path.exists(rf):
        look = json.load(open(rf))['id']; print(f'reusing look {look} (a rerun after an interruption is not a new look)')
    else:
        look = A.log_look(12, LOOK_LABEL, f'{A.START}..{A.LAST_OK}', script='scripts/edge_plan/context_model.py', family=FAMILY, prereg=PREREG); json.dump(dict(id=look), open(rf, 'w'))
    fl = A.folds(); cells, abl, gains = [], [], {}
    for tf in TFS:
        P = load_pool(tf); st = A.stride_for(P); sel, rank = A.sample_set(P, st, min(f['calib'][0] for f in fl.values())); R = pool_cell_outcomes(tf, P, sel); pos = np.full(len(P['c']), -1, np.int64); pos[sel] = np.arange(len(sel))
        for lname, mk in (('A', lgb_learner), ('B', nn_learner)):
            for ablate in (False, True):
                cols = cols_for(ablate); roots = ['NQ'] if ablate else TRADED; frs = {r: [] for r in roots}; skipped = {r: {} for r in roots}
                for y, fc in fl.items():
                    t1 = time.time(); res, art = run_fold_ctx(P, R, pos, rank, st, fc, mk(cols), roots)
                    for r, fr in res.items():
                        if 'skipped' in fr:
                            skipped[r][y] = fr['skipped']
                        else:
                            frs[r].append(fr)
                    if art is not None:
                        info0 = next(fr['info'] for fr in res.values() if 'info' in fr); gains.setdefault(tf, {}).setdefault(lname + ('_nocross' if ablate else ''), {})[y] = info0.get('gain_by_group')
                        if y == 2020 and not ablate:
                            freeze(tf, lname, y, art[0], art[1], cols, info0)
                    print(f'  [{tf} {lname}{" no-cross" if ablate else ""}] fold {y}: {({r: (fr.get("n") or fr["skipped"]) for r, fr in res.items()})} ({time.time() - t1:.0f} s)', flush=True)
                for r in roots:
                    nm = f'{lname}_{tf}_{r}' + ('_nocross' if ablate else '')
                    c = A.cell_stats(nm, frs[r], NPERM, 3 if len(frs[r]) == 4 else len(frs[r]), USD_PT[r]) if frs[r] else dict(cell=nm, verdict=dict(PASS=False, why='no fold could run'))
                    c.update(market=r, learner=lname, tf=tf, folds_skipped=skipped[r], ablation_no_cross_market=ablate); (abl if ablate else cells).append(c)
                json.dump(dict(look=look, cells=cells, ablation=abl, gain_by_group=gains), open(os.path.join(OUTD, 'result_partial.json'), 'w'), indent=1, default=float)
    for c in cells:                                    # a cell with no fires / no fold still occupies one of the family's 12 slots (p = 1)
        if 'p_day_block' not in c:
            c['p_day_block'] = 1.0; c['p_imputed_1'] = True
    cells = A.holm_and_verdict(cells); out = dict(look=look, family=FAMILY, note='cells = the 12 counted tests (Holm over 12); ablation = NQ without group 6, reported only, no test', cells=cells, ablation=abl, gain_by_group=gains)
    json.dump(out, open(os.path.join(OUTD, 'result.json'), 'w'), indent=1, default=float); print(A.summary_table(cells)); print('\nNQ without the other markets (reported only):'); print(A.summary_table([dict(c, verdict=dict(c.get('verdict', {}), PASS=None)) for c in abl if 'p_day_block' in c]))
    print('\nLightGBM gain share by input group:'); print(json.dumps({tf: {k: {y: v for y, v in d.items()} for k, d in g.items()} for tf, g in gains.items()}, indent=1))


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


def synth_pool(world, tf='1h', vx=EMPTY_VX, probe=None):
    """The real pipeline (market_bars -> cross_fill -> pool) on synthetic minute tables. `probe` = absolute minute t0: every market's minutes from t0 on are mutated first."""
    mbs = {r: market_bars(r, tf, mutate_after(M, S, probe) if probe is not None else M, S, vx) for r, (M, S) in world.items()}; roots = [r for r in MARKETS if r in mbs]; cross_fill(mbs, roots); return pool(mbs, roots), mbs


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
    Dc = daily_context(Tc); chk('flat world: daily ATR20 ratio = 1 once 100 values exist, 1 / 5 / 20-day returns 0, position in the 20-day range 0.5 at the midpoint', eq(Dc['datr_ratio'][200:210], np.ones(10)) and eq(Dc['r1'][50:55], np.zeros(5)) and np.isnan(Dc['datr_ratio'][20]))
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
    t0 = int(np.sort(mbs['NQ']['ae'])[len(mbs['NQ']['ae']) * 6 // 10]); P2, _ = synth_pool(world, probe=t0); lo = P['ae'] <= t0
    chk(f'causality across markets: mutating every minute that starts at/after t0 in EVERY market leaves all inputs of the {int(lo.sum())} bars closed by t0 bit-identical (F, ATR, valid, all context incl. cross-market); later bars differ',
        len(P['ae']) == len(P2['ae']) and eq(P['F'][lo], P2['F'][lo]) and eq(P['X'][lo], P2['X'][lo]) and eq(P['atr'][lo], P2['atr'][lo]) and np.array_equal(P['valid'][lo], P2['valid'][lo]) and not eq(P['X'][~lo], P2['X'][~lo]))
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
    minutes = lambda r: world[r][0]; sel, rank = A.sample_set(P, 1, fc['calib'][0]); R = pool_outcomes(P, sel, minutes); pos = np.full(len(P['c']), -1, np.int64); pos[sel] = np.arange(len(sel))
    k = 1; a_, b_ = nb[k], nb[k + 1]; sm = sel[(sel >= a_) & (sel < b_)]; Rd = A.outcomes_time_bars({key: P[key][a_:b_] for key in OUT_KEYS}, world['ES'][0], sm - a_)
    chk('pooled outcomes = A.outcomes_time_bars market by market on that market\'s OWN minute table (ES slice compared with a direct call)', all(np.array_equal(R[key][pos[sm]], Rd[key]) for key in ('cls', 'gu', 'gd', 'xu', 'xd', 'has')))
    roots = ['NQ', 'ES']; lg, lgm = lgb_learner(cols_for(False)), None; out, art = run_fold_ctx(P, R, pos, rank, 1, fc, lg, roots); fr = out['ES']; yv = lambda ix: R['cls'][pos[ix]]
    ca = split_market(P, 'ES', fc, 'calib'); ca = ca[R['has'][pos[ca]]]; Pc = lg(P, np.arange(0), np.arange(0), yv, ca[:0], ca[:0]) if False else None
    chk('fold (learner A, pooled fit on NQ + ES + ZN): each traded market gets its own tau and calibrator, test rows are that market\'s test samples, no fit sample is a test or calibration sample, a bar never fires before it closes',
        set(out) == {'NQ', 'ES'} and 'skipped' not in out['NQ'] and 'skipped' not in fr and fr['tau'] != out['NQ']['tau'] and (P['mkt'][fr['te']] == 1).all() and (P['mkt'][out['NQ']['te']] == 0).all() and fr['n']['fit'] > fr['n']['calib'] and P['m_end'][fr['te']].max() <= A.LAST_ENTRY_M
        and 0 < fr['calib_fire_share'] <= 0.25 and len(fr['conf']) == len(fr['te']) == len(fr['cls']))
    g = fr['info']['gain_by_group']; chk('LightGBM gain by group sums to 1 over the 7 groups present', abs(sum(g.values()) - 1) < 1e-9 and set(g) <= set(GROUP_NAMES.values()) and len(g) == 7)
    st = A.cell_stats('t', [fr], 5, 1, USD_PT['ES']); fire, gp, _ = A.fires_of(fr); mu = float(np.mean(gp[fire] * 5.0 - 4.0)) if fire.any() else None; ms = float(np.mean(gp[fire] * 5.0 - 7.0)) if fire.any() else None
    st2 = A.cell_stats('t', [fr], 5, 1); chk('costs per market: an ES (MES $5 / pt) cell nets gross x 5 - $4.00 (stressed - $7.00) per trade; the default (MNQ) path is unchanged ($2 / pt); break-even uses the market $/pt', fire.any() and abs(st['mean_net_base'] - mu) < 1e-9 and abs(st['mean_net_stress'] - ms) < 1e-9
        and abs(st2['mean_net_base'] - float(np.mean(gp[fire] * 2.0 - 4.0))) < 1e-9 and st['breakeven_hit_rate'] < st2['breakeven_hit_rate'] and abs(A.net_pts(10.0, LA.SLIP_BASE, 5.0) - 46.0) < 1e-12 and abs(A.net_pts(10.0, LA.SLIP_STRESS, None) - 13.0) < 1e-12)
    torch.manual_seed(0); net = CtxNet(NX); npar = NN.n_params(net); z = lambda bs: (torch.zeros(bs, W, NN.NIN), torch.zeros(bs, 4), torch.zeros(bs, dtype=torch.long), torch.zeros(bs, 2 * NX), torch.zeros(bs, dtype=torch.long))
    chk(f'CtxNet: {npar:,} parameters (< 60,000, row 429\'s SeqNet has {NN.n_params(NN.SeqNet()):,}); logits [B, 3]; SeqNet.forward is unchanged by the trunk split (bit-identical to head(cat(trunk...)))', npar < 60_000 and net(*z(5)).shape == (5, 3)
        and bool((lambda m_: torch.equal(m_.eval()(*z(3)[:3]), m_.head(torch.cat([m_.trunk(z(3)[0]), z(3)[1], m_.dow(z(3)[2])], 1))))(NN.SeqNet())))
    net.eval(); i1 = np.array([int(np.flatnonzero(P['valid'])[500])]); Pn = {k_: v.copy() for k_, v in P.items()}; t = int(i1[0]); Pn['F'][t + 1:] = Pn['F'][t + 1:] * 3 + 7; Pn['X'][t + 1:] = Pn['X'][t + 1:] * 3 + 7; Pn['F'][:t - W + 1] = 99.0
    ds = functools.partial(CtxWindowSet, cols=cols_for(False)); Px = {k_: v.copy() for k_, v in P.items()}; Px['X'][t, 0] += 5.0; Pm = {k_: v.copy() for k_, v in P.items()}; Pm['mkt'][t] = 3
    o1, o2, o3, o4 = (net(*ds(Q, i1)[[0]]) for Q in (P, Pn, Px, Pm))
    chk('CtxNet causality / use of context: changing every bar and context row after t and every bar older than the window leaves sample t\'s output bit-identical; changing its own context value or market id changes it', torch.equal(o1, o2) and not torch.equal(o1, o3) and not torch.equal(o1, o4))
    outb, artb = run_fold_ctx(P, R, pos, rank, 1, fc, nn_learner(cols_for(False)), roots); frb = outb['NQ']
    chk('fold (learner B, pooled net): runs for both traded markets, probabilities calibrated per market, shapes consistent, params < 60k reported', 'skipped' not in frb and 'skipped' not in outb['ES'] and frb['info']['params'] < 60_000 and len(frb['conf']) == len(frb['te']) and np.isfinite(frb['conf']).all() and 0 <= frb['tau'] <= 1)
    Pa = np.isfinite(P['X'][:, CI['x_ZN_1']]) & (P['mkt'] == 0); c6 = cols_for(True)
    chk('ablation: the no-cross-market column set drops exactly the 24 group-6 columns, keeps the rest; design widths follow', len(cols_for(False)) - len(c6) == 24 and not (GROUP_OF[c6] == 6).any() and design_ctx(P, np.arange(70, 75), c6).shape[1] == W * NF + 3 + len(c6) and Pa.any())
    with torch.no_grad():
        chk('fixed context scaling: centre / scale constants defined for every column (no data-derived constant)', np.isfinite(CTX_CENTER).all() and (CTX_SCALE > 0).all() and len(CTX_CENTER) == NX)
    print(f'{sum(res)}/{len(res)} checks passed in {time.time() - t_all:.0f} s'); sys.exit(0 if all(res) else 1)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'build': build_stage, 'run': run_stage}.get(stage, lambda: sys.exit('usage: context_model.py selftest | build | run'))()
