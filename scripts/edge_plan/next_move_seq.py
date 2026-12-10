"""Row 429: can a sequence model find moments when the next move is predictable? Learner A (LightGBM). FROZEN spec: docs/NEXT_MOVE_SEQUENCE_MODEL_PREREG_20261209.md
(family next_move_sequence_20261209) incl. Addendum 1 (train from 2010-10, time bars from MINUTE bars over the whole span) and Addendum 2 (walk-forward folds 2017-2020).
Any resolved ambiguity is marked `AMBIG:` and listed in the hand-off report. Learner B (next_move_seq_nn.py) reuses the cache this script writes:
scratch/edge_plan/next_move_seq/tf_<name>.npz (per-bar feature matrix F [n, 5] float32; a sample's 64-bar input tensor is F[i-63:i+1], see windows()), sessions / minutes caches.
Stages (argv[1]):  selftest  synthetic checks only.   build  inputs only, OUTCOME-FREE summary (no label is computed).   run  logs a look, then labels + models + test (DO NOT run before review).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/next_move_seq.py <stage>"""
import datetime
import json
import os
import subprocess
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(REPO, 'scripts', 'msm'), os.path.join(REPO, 'scripts', 'quant')):
    sys.path.insert(0, p)
import store as ST  # noqa: E402  (session_open_utc_us: the one session convention)
import validate as V  # noqa: E402
import level_absorb as LA  # noqa: E402  (net_usd / cost_usd / boot_p / day_vec / T: reused, hr-022)

FAMILY, PREREG = 'next_move_sequence_20261209', 'docs/NEXT_MOVE_SEQUENCE_MODEL_PREREG_20261209.md'
OUTD = os.path.join(REPO, 'scratch', 'edge_plan', 'next_move_seq')
SM = os.path.join(REPO, 'scratch', 'stat_model'); ROLL_NQ = os.path.join(REPO, 'scratch', 'quant', 'roll', 'roll_NQ.parquet')
BARS500 = os.path.join(REPO, 'scratch', 'tape_burst', 'bars500.parquet'); TICKS = os.path.join(SM, 'ticks', 'NQ')
START, LAST_OK, VAULT_END = '2010-10-01', '2020-12-31', '2016-10-02'        # first trade date / the hard guard / non-vault bars_1m is read only from the UTC day after this
TFS = {'1m': 1, '15m': 15, '1h': 60, '4h': 240}; CELLS = ['4h', '1h', '15m', '1m', '500v']
W, NF, H, ATR_N, VB = 64, 5, 12, 14, 500                                     # window bars, per-bar features, label horizon (bars), ATR length, volume-bar size
MIN_ATR_PTS = 1.0                                                            # AMBIG: data-resolution floor (4 ticks): a 1 ATR barrier finer than this is not resolvable (hr-044)
SES_MIN, RTH_OPEN_M, FLAT_RTH_M, FLAT_PROP_M = 1380, 930, 1310, 1379         # minutes since 18:00 ET: session end 17:00, RTH open 09:30, RTH flat 15:50, prop flat 16:59
LAST_ENTRY_M = FLAT_PROP_M - 1                                               # a bar closing after this has no minute left to trade in
YEARS = (2017, 2018, 2019, 2020); SEED = 20261209
COSTS = {'base': 4.0, 'stress': 7.0}                                         # $ round trip, 1 MNQ (LA.net_usd(.., 2) / (.., 5)); MNQ $2 / point (hr-005)
STRIDE_TARGET = 400_000                                                      # max training samples a fold feeds LightGBM (memory); calib / test are never strided


def guard_date(d):
    """Hard guard: no date after 2020-12-31 (and, outside smoke mode, none before the window start) is ever read."""
    d = str(d)[:10]
    if d > LAST_OK:
        sys.exit(f'date {d} is after {LAST_OK}: refused (2021+ is never read in this row without the user\'s go)')
    if d < START:
        sys.exit(f'date {d} is before {START}: refused')
    return d


def folds():
    """Addendum 2: for Y in 2017..2020 train = START..(Y-1)-06-30, calibrate on (Y-1)-H2, test on Y (trade dates, inclusive)."""
    return {y: dict(train=(START, f'{y - 1}-06-30'), calib=(f'{y - 1}-07-01', f'{y - 1}-12-31'), test=(f'{y}-01-01', f'{y}-12-31')) for y in YEARS}


def day_ord(d):
    return int((np.datetime64(str(d)[:10]) - np.datetime64('1970-01-01')).astype(np.int64))


def ord_range(rg):
    return day_ord(rg[0]), day_ord(rg[1])


def flat_minute(m_end):
    """Minute (since the 18:00 open) at which a position opened at a bar closing at m_end must be flat. AMBIG: entry before 15:50 ET and at/after 09:30 (RTH) -> 15:50; any other
    entry (overnight, or 15:50-16:59) -> 16:59 (the prop flat). Vectorised."""
    m = np.asarray(m_end)
    return np.where((m >= RTH_OPEN_M) & (m < FLAT_RTH_M), FLAT_RTH_M, FLAT_PROP_M)


def log_look(tests, label, window, script='scripts/edge_plan/next_move_seq.py', family=None, prereg=None):
    payload = {'family': family or FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': script, 'prereg': prereg or PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ------------------------------------------------------------------ minute bars (Addendum 1): front contract per trade date from the ONE full-history roll
def front_table():
    r = pd.read_parquet(ROLL_NQ, columns=['trade_date', 'contract', 'front_has_bars', 'thin_front'])
    return r[(r.trade_date >= START) & (r.trade_date <= guard_date(LAST_OK))].reset_index(drop=True)


def contract_path(c, vault_dates):
    """Vault file when the contract exists there (2010-2016 data), else the live-store file read ONLY from VAULT_END on (never its vault-year rows). Returns (path, filters, folder)."""
    v = os.path.join(SM, 'bars_1m_vault', c + '.parquet'); n = os.path.join(SM, 'bars_1m', c + '.parquet')
    if os.path.exists(v):
        return v, None, 'vault'
    if os.path.exists(n):
        return n, [('ts_utc', '>=', pd.Timestamp(VAULT_END + ' 23:59:59', tz='UTC'))], 'bars_1m'
    return None, None, None


def read_contract(c, dates):
    """Minute rows of contract c that fall on `dates` (its front trade dates): returns DataFrame with trade_date, m (minute since the 18:00 open), o h l c, v, ask, bid."""
    path, flt, _ = contract_path(c, None)
    if path is None:
        return None
    t = pq.read_table(path, columns=['open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'ts_utc'], filters=flt).to_pandas()
    return minute_rows(t, dates)


def minute_rows(t, dates):
    """The minute rows (open high low close volume bid_volume ask_volume + ts_utc, as column or index) of ONE contract that fall on `dates`: trade_date, m (minute since the 18:00 open), o h l c v ask bid.
    Split out of read_contract (row 431) so the live stitched minutes go through the same arithmetic."""
    t = t.reset_index() if 'ts_utc' not in t.columns else t
    et = t.ts_utc.dt.tz_convert('America/New_York'); td = (et + pd.Timedelta(hours=6)).dt.tz_localize(None).dt.normalize()
    keep = td.isin(dates); t, td = t[keep], td[keep]
    ts_us = ((t.ts_utc.dt.tz_convert('UTC').dt.tz_localize(None) - pd.Timestamp('1970-01-01')) // pd.Timedelta('1us')).to_numpy('int64')
    opn = {d: ST.session_open_utc_us(d.strftime('%Y-%m-%d')) for d in td.unique()}
    m = (ts_us - td.map(opn).to_numpy('int64')) // 60_000_000
    out = pd.DataFrame(dict(trade_date=td.to_numpy(), m=m, o=t.open.to_numpy(), h=t.high.to_numpy(), l=t.low.to_numpy(), c=t.close.to_numpy(), v=t.volume.to_numpy('int64'),
                            ask=t.ask_volume.to_numpy('int64'), bid=t.bid_volume.to_numpy('int64')))
    return out[(out.m >= 0) & (out.m < SES_MIN)].sort_values(['trade_date', 'm']).drop_duplicates(['trade_date', 'm'], keep='last')


def fill_session(g):
    """One session's minute rows -> a CONTIGUOUS run first..last present minute; an empty minute (no trade) is flat at the previous close with zero volume (AMBIG: time bars keep every minute).
    Returns (m, o, h, l, c, v, ask, bid, present)."""
    f, l = int(g.m.iloc[0]), int(g.m.iloc[-1]); n = l - f + 1; pos = g.m.to_numpy() - f; pres = np.zeros(n, bool); pres[pos] = True
    cc = np.full(n, np.nan); cc[pos] = g.c.to_numpy(); idx = np.maximum.accumulate(np.where(pres, np.arange(n), 0)); cc = cc[idx]
    o, h, lo = cc.copy(), cc.copy(), cc.copy(); o[pos], h[pos], lo[pos] = g.o.to_numpy(), g.h.to_numpy(), g.l.to_numpy()
    prev = np.r_[cc[0], cc[:-1]]; o[~pres], h[~pres], lo[~pres] = prev[~pres], prev[~pres], prev[~pres]
    v, ask, bid = np.zeros(n), np.zeros(n), np.zeros(n); v[pos], ask[pos], bid[pos] = g.v.to_numpy(), g.ask.to_numpy(), g.bid.to_numpy()
    return np.arange(f, l + 1), o, h, lo, cc, v, ask, bid, pres


def add_session(cols, sess, off, c, d, s):
    """Append one session's minute rows `s` (trade date d, front contract c) to the column lists / session list as a contiguous run (fill_session); returns the new offset. Shared by build_minutes and the
    row 431 live minute builder, so a forward session is laid out exactly like a history one."""
    m, o, h, l, cl, v, ask, bid, pres = fill_session(s); n = len(m); do = day_ord(d)
    for k, a in zip('dm m o h l c v ask bid pres'.split(), (np.full(n, do, np.int32), m.astype(np.int16), o, h, l, cl, v, ask, bid, pres)):
        cols[k].append(a)
    sess.append(dict(date=d.strftime('%Y-%m-%d'), ord=do, code=c, first_m=int(m[0]), last_m=int(m[-1]), off=off, n=n, present=int(pres.sum()), vol=float(v.sum()), popvol=float((ask + bid).sum())))
    return off + n


def order_sessions(cols, sess):
    """In place: reorder the per-session column pieces and the session list by trade date (ordinal) and recompute each session's offset. Per-session rows are unchanged, only their order."""
    o = sorted(range(len(sess)), key=lambda i: sess[i]['ord'])
    for k in cols:
        cols[k] = [cols[k][i] for i in o]
    sess[:] = [sess[i] for i in o]; off = 0
    for r in sess:
        r['off'] = off; off += r['n']


def finish_minutes(cols, sess):
    """Column lists + session list -> (M, S) with the per-minute contract id. Sessions are laid out in TRADE-DATE order (order_sessions): every rolling quantity downstream (ATR14, slot references,
    64-bar windows, searchsorted lookups) runs along the array, so an order by contract (the loop of build_minutes) made it see stale / future bars (found 2026-12-09 by the row 431 builder)."""
    order_sessions(cols, sess); M = {k: np.concatenate(a) for k, a in cols.items()}; S = pd.DataFrame(sess)
    M['code_id'] = np.repeat(pd.factorize(S.code)[0].astype(np.int16), S.n.to_numpy())
    return M, S


def build_minutes():
    """All sessions 2010-10..2020-12-31 as one contiguous-per-session minute table + a session table. Sessions dropped (counted, listed): thin front, or the front contract has no
    readable file (2016-09-12..30: front NQZ16 exists only in bars_1m, whose vault-year rows are never read)."""
    ft = front_table(); dropped = {'thin_front': 0, 'front_file_missing_or_vault_only_in_bars_1m': [], 'no_rows': 0}; cols = {k: [] for k in 'dm m o h l c v ask bid pres'.split()}; sess = []; off = 0
    for c, g in ft.groupby('contract', sort=True):
        g_ok = g[~g.thin_front & g.front_has_bars]; dropped['thin_front'] += int(len(g) - len(g_ok))
        dates = pd.DatetimeIndex(g_ok.trade_date)
        pth, _, folder = contract_path(c, None)
        if pth is None or (folder == 'bars_1m' and dates.min() < pd.Timestamp('2016-10-03')):
            late = dates[dates >= pd.Timestamp('2016-10-03')] if pth is not None else pd.DatetimeIndex([])
            dropped['front_file_missing_or_vault_only_in_bars_1m'] += [d.strftime('%Y-%m-%d') for d in dates[~dates.isin(late)]]; dates = late
        if not len(dates):
            continue
        t = read_contract(c, dates)
        for d, s in t.groupby('trade_date', sort=True):
            off = add_session(cols, sess, off, c, d, s)
        dropped['no_rows'] += int(len(dates) - t.trade_date.nunique())
    M, S = finish_minutes(cols, sess)
    assert S.date.max() <= LAST_OK, 'guard: a session after the last allowed date was read'
    os.makedirs(OUTD, exist_ok=True); np.savez(os.path.join(OUTD, 'minutes.npz'), **M); S.to_parquet(os.path.join(OUTD, 'sessions.parquet'), index=False)
    json.dump(dropped, open(os.path.join(OUTD, 'sessions_dropped.json'), 'w'), indent=1)
    return M, S, dropped


def load_minutes():
    f = os.path.join(OUTD, 'minutes.npz')
    if os.path.exists(f):
        z = np.load(f); return {k: z[k] for k in z.files}, pd.read_parquet(os.path.join(OUTD, 'sessions.parquet')), json.load(open(os.path.join(OUTD, 'sessions_dropped.json')))
    return build_minutes()


# ------------------------------------------------------------------ time bars from minute bars (every year built the same way)
def aggregate(M, tf):
    """Time bars of `tf` minutes aligned to the 18:00 ET session open (bar k = minutes [k tf, (k+1) tf) of a session). A bar exists only when ALL its minutes are inside the session's
    present run (so a bar never spans a session break or a contract roll: one front contract per session, one session per bar). Stamped at the bar START (cv-118); closes at m_start + tf.
    Returns a dict of arrays + 'gm' (global index of the bar's first minute) so a label / trade path can be walked on the minute table."""
    d, m = M['dm'], M['m'].astype(np.int64); key = d.astype(np.int64) * 10_000 + m // tf; first = np.r_[0, np.flatnonzero(np.diff(key)) + 1]; cnt = np.diff(np.r_[first, len(key)]); ok = cnt == tf
    f = first[ok]; ix = lambda a, fn: fn.reduceat(a, first)[ok]
    B = dict(dm=d[f], m_start=(m[f] // tf * tf).astype(np.int32), tf=np.full(len(f), tf, np.int32), o=M['o'][f], h=ix(M['h'], np.maximum), l=ix(M['l'], np.minimum),
             c=M['c'][np.minimum(f + tf - 1, len(m) - 1)], v=ix(M['v'], np.add), ask=ix(M['ask'], np.add), bid=ix(M['bid'], np.add), code_id=M['code_id'][f], gm=f.astype(np.int64))
    B['m_end'] = B['m_start'] + tf
    return B


def bars_500v(t=None):
    """500-volume bars of bars500.parquet (rows filtered by date FIRST; 2016-10-03.. only: the vault years have no tick-built bars). sec = bar END in seconds since the 18:00 open.
    `t` (row 431, tracking tournament): a ready frame of the same columns (date, sec, dur, o, h, l, c, buy) built by tape_burst.day_bars on live tick days; the same code turns it into the arrays."""
    if t is None:
        t = pq.read_table(BARS500, filters=[('date', '>=', max(START, '2016-10-03')), ('date', '<=', guard_date(LAST_OK))]).to_pandas()
    if not len(t):
        return None
    t = t.sort_values(['date', 'sec'], kind='stable'); assert t.date.max() <= LAST_OK
    ft = pd.read_parquet(ROLL_NQ, columns=['trade_date', 'contract']); cm = dict(zip(ft.trade_date.dt.strftime('%Y-%m-%d'), ft.contract)); cid = pd.factorize(t.date.map(lambda x: cm.get(x, 'UNK_' + x)))[0]
    dd = t.date.map(day_ord).to_numpy(np.int32)
    return dict(dm=dd, m_start=((t.sec - t.dur).to_numpy() / 60.0).astype(np.float32), m_end=(t.sec.to_numpy() / 60.0).astype(np.float32), sec_end=t.sec.to_numpy(), o=t.o.to_numpy(), h=t.h.to_numpy(), l=t.l.to_numpy(), c=t.c.to_numpy(),
                dur=t.dur.to_numpy(), buy=t.buy.to_numpy(), code_id=cid.astype(np.int16), tf=np.zeros(len(t), np.int32), v=np.full(len(t), float(VB)))


# ------------------------------------------------------------------ per-bar features (row j depends on bars <= j only; cv-118)
def atr_series(B):
    """ATR14 (simple mean of true range). prev close = the previous bar's close when it is the same contract, else the bar's own open (a roll gap is never a return)."""
    n = len(B['c']); same = np.r_[False, B['code_id'][1:] == B['code_id'][:-1]]; pc = np.where(same, np.r_[B['c'][:1], B['c'][:-1]], B['o'])
    tr = np.maximum.reduce([B['h'] - B['l'], np.abs(B['h'] - pc), np.abs(B['l'] - pc)])
    return pd.Series(tr).rolling(ATR_N).mean().to_numpy(), pc


def slot_vol_z(B):
    """Volume z vs the SAME clock slot (m_start) of the prior 20 sessions: z of ln(1 + volume), reference = prior sessions only (shift 1), >= 10 of them, else NaN. AMBIG: log volume."""
    lv = pd.Series(np.log1p(B['v'])); g = lv.groupby(B['m_start'], sort=False)
    mu = g.transform(lambda s: s.shift(1).rolling(20, min_periods=10).mean()); sd = g.transform(lambda s: s.shift(1).rolling(20, min_periods=10).std()).replace(0, np.nan)
    return ((lv - mu) / sd).to_numpy()


def dur_z(dur):
    """500V: z of ln(max(bar seconds, 0.1)) over the last 100 bars INCLUDING the current one (min 20); a continuous series. AMBIG: rolling over the whole series, not reset per session."""
    x = pd.Series(np.log(np.maximum(dur, 0.1))); sd = x.rolling(100, min_periods=20).std().replace(0, np.nan)
    return ((x - x.rolling(100, min_periods=20).mean()) / sd).to_numpy()


def features(B, delta, volz):
    """F [n, 5] float32: (c - prev close) / ATR14 [= log return / (ATR14 / price), AMBIG: unit-consistent reading], (h - l) / ATR14, close position (c - l) / (h - l), delta share, volume z.
    ATR in the features is floored at one tick (a flat stretch has ATR 0); the tradability floor MIN_ATR_PTS applies to the SAMPLE bar only (sample_flags). Returns F, atr, ok (ATR defined)."""
    atr, pc = atr_series(B); a = np.where(np.isfinite(atr), np.maximum(atr, LA.TICK), np.nan); rg = B['h'] - B['l']
    F = np.column_stack([np.log(B['c'] / pc) * B['c'] / a, rg / a, np.where(rg > 0, (B['c'] - B['l']) / np.where(rg > 0, rg, 1), 0.5), delta, volz]).astype(np.float32)
    return F, atr.astype(np.float32), np.isfinite(a)


def delta_time_bars(B, S):
    """(ask - bid) / (ask + bid) where the bar's ask + bid volume covers >= 50% of its volume (the vault years before ~2011 carry no side volume), else NaN; an empty bar in a populated
    session is 0. Coverage by year is printed in build."""
    pop = B['ask'] + B['bid']; v = B['v']; cov = dict(zip(S.ord, S.popvol / np.maximum(S.vol, 1))); sc = np.array([cov[x] for x in B['dm']]) if len(v) else v
    with np.errstate(invalid='ignore', divide='ignore'):
        d = np.where(pop >= 0.5 * np.maximum(v, 1), (B['ask'] - B['bid']) / np.maximum(pop, 1), np.nan)
    return np.where((v == 0) & (sc >= 0.5), 0.0, d)


def windows(F, idx, w=W):
    """Learner B / A entry point: the [len(idx), w, NF] float32 input tensor of samples idx (row j of F is bar j; the window of sample i is F[i-w+1 .. i])."""
    return np.stack([F[i - w + 1:i + 1] for i in idx]) if len(idx) else np.zeros((0, w, F.shape[1]), np.float32)


def sample_flags(B, F, ok, atr):
    """valid[i]: a 64-bar window exists with no gap > 4.5 days between consecutive bars, ATR / the first three features finite across it, ATR14 at the sample bar >= MIN_ATR_PTS (a 1 ATR barrier
    must be resolvable, hr-044), and the bar closes early enough to trade (m_end <= 16:58)."""
    n = len(ok); t0 = B['dm'].astype(np.int64) * 1440 + B['m_start'].astype(np.float64); t1 = B['dm'].astype(np.int64) * 1440 + B['m_end'].astype(np.float64)
    gap = np.r_[False, (t0[1:] - t1[:-1]) > 4.5 * 1440]; bad = (~ok | ~np.isfinite(F[:, :3]).all(1)).astype(np.int64); cb = np.r_[0, np.cumsum(bad)]; cg = np.r_[0, np.cumsum(gap.astype(np.int64))]
    i = np.arange(n); lo = np.maximum(i - W + 1, 0); clean = ((cb[i + 1] - cb[lo]) == 0) & ((cg[i + 1] - cg[np.minimum(lo + 1, n)]) == 0)
    return (i >= W - 1) & clean & (B['m_end'] <= LAST_ENTRY_M) & (np.nan_to_num(atr, nan=0.0) >= MIN_ATR_PTS)


def time_bars_full(name, M, S):
    """One time-bar timeframe's arrays (bars + F + atr + valid flag + sess_last) from a minute table; no file is written. Shared by make_tf and the row 431 live builder."""
    B = aggregate(M, TFS[name]); F, atr, ok = features(B, delta_time_bars(B, S), slot_vol_z(B))
    so = S.off.to_numpy(); si = np.searchsorted(so, B['gm'], 'right') - 1; B['sess_last'] = (so + S.n.to_numpy() - 1)[si].astype(np.int64)
    B['F'], B['atr'], B['valid'] = F, atr, sample_flags(B, F, ok, atr)
    return B


def make_tf(name, M, S):
    """One timeframe's cache: per-bar arrays + F + atr + valid flag. 1m / 15m / 1h / 4h from the minute table, 500v from bars500.parquet."""
    if name == '500v':
        B = bars_500v()
        if B is None:
            return None
        F, atr, ok = features(B, (2.0 * B['buy'] - VB) / VB, dur_z(B['dur'])); B['gm'] = np.full(len(F), -1, np.int64); B['sess_last'] = np.full(len(F), -1, np.int64)
        B['F'], B['atr'], B['valid'] = F, atr, sample_flags(B, F, ok, atr)
    else:
        B = time_bars_full(name, M, S)
    np.savez(os.path.join(OUTD, f'tf_{name}.npz'), **B); return B


def load_tf(name):
    f = os.path.join(OUTD, f'tf_{name}.npz')
    if not os.path.exists(f):
        return None
    z = np.load(f); return {k: z[k] for k in z.files}


def split_idx(B, rg):
    """Valid sample indices (ascending = chronological) whose trade date is in the inclusive range."""
    a, b = ord_range(rg); return np.flatnonzero(B['valid'] & (B['dm'] >= a) & (B['dm'] <= b))


def stride_for(B):
    """Training stride (cv-136 memory): the smallest k with (largest fold's train samples) / k <= STRIDE_TARGET; calib and test are never strided."""
    n = max(len(split_idx(B, f['train'])) for f in folds().values()); return int(max(1, -(-n // STRIDE_TARGET)))


def fmt_year_table(S):
    S = S.assign(year=S.date.str[:4]); g = S.groupby('year')
    return pd.DataFrame(dict(sessions=g.size(), delta_cov_vol=(g.popvol.sum() / g.vol.sum()).round(3), sessions_delta_ge50=g.apply(lambda x: float((x.popvol / x.vol.clip(lower=1) >= 0.5).mean())).round(3),
                             empty_minute_share=(1 - g.present.sum() / g.n.sum()).round(3)))


def build_stage():
    t0 = time.time(); os.makedirs(OUTD, exist_ok=True); M, S, dropped = build_minutes(); print(f'minute table: {len(S)} sessions {S.date.min()}..{S.date.max()}, {len(M["c"]):,} minutes, flat-filled '
          f'{1 - M["pres"].mean():.3f} of them; sessions dropped: thin front {dropped["thin_front"]}, no readable front file {len(dropped["front_file_missing_or_vault_only_in_bars_1m"])} '
          f'({dropped["front_file_missing_or_vault_only_in_bars_1m"][:1]}..{dropped["front_file_missing_or_vault_only_in_bars_1m"][-1:]}), no rows {dropped["no_rows"]}')
    print('\nside-volume (delta) coverage and empty-minute share by year (outcome-free):'); print(fmt_year_table(S).to_string())
    fl = folds(); mem = sum(a.nbytes for a in M.values()) / 1e6; res = {}
    for name in CELLS:
        B = make_tf(name, M, S)
        if B is None:
            print(f'\n[{name}] no bars'); continue
        n = len(B['c']); v = B['valid']; st = stride_for(B); atr_pts = B['atr'][v]; nan = np.isnan(B['F'][v]).sum(0)
        print(f'\n[{name}] bars {n:,}  valid samples {int(v.sum()):,}  (first {S.date.min() if name != "500v" else "2016-10-03"})  train stride {st}  F {B["F"].nbytes / 1e6:.0f} MB  total arrays {sum(a.nbytes for a in B.values()) / 1e6:.0f} MB')
        print('  ATR14 points at valid samples: ' + ' '.join(f'p{q}={np.percentile(atr_pts, q):.2f}' for q in (0, 5, 25, 50, 75, 95, 100)) + f'  mean ATR $ (2 $/pt) = {2 * atr_pts.mean():.1f}')
        print('  feature NaN counts at valid samples [ret, range, pos, delta, volz]: ' + str(nan.tolist()) + f' of {int(v.sum()):,}')
        rows = []
        for y, f in fl.items():
            ntr, nca, nte = (len(split_idx(B, f[k])) for k in ('train', 'calib', 'test')); days = len(np.unique(B['dm'][split_idx(B, f['test'])]))
            rows.append(dict(fold=y, train=ntr, train_strided=-(-ntr // st), calib=nca, test=nte, test_days=days, runnable='yes' if ntr // st >= 2000 else 'NO (train too thin)'))
        print(pd.DataFrame(rows).to_string(index=False)); res[name] = dict(bars=n, valid=int(v.sum()), stride=st, folds=rows)
        mem += sum(a.nbytes for a in B.values()) / 1e6
    print(f'\ncache dir {OUTD}; resident arrays about {mem:.0f} MB; {time.time() - t0:.0f} s'); json.dump(res, open(os.path.join(OUTD, 'build_summary.json'), 'w'), indent=1, default=int)


# ------------------------------------------------------------------ labels and trade paths (OUTCOME code: only `run` and the synthetic selftest call these)
import numba as nb  # noqa: E402

CLS_UP, CLS_DN, CLS_NONE = 0, 1, 2; X_NONE, X_STOP, X_TGT, X_TIME = 0, 1, 2, 3


@nb.njit(cache=False)
def label_min(h, l, i0, i1, ref, A):
    """Barrier label on minute bars: first minute reaching ref + A (up) or ref - A (down); BOTH inside one minute = tie, class NONE (the losing side for any direction, prereg); neither = NONE.
    Returns (class, tie)."""
    up, dn = ref + A, ref - A
    for j in range(i0, i1):
        hu, hd = h[j] >= up, l[j] <= dn
        if hu and hd:
            return CLS_NONE, 1
        if hu:
            return CLS_UP, 0
        if hd:
            return CLS_DN, 0
    return CLS_NONE, 0


@nb.njit(cache=False)
def trade_min(o, h, l, c, i0, i1, A, side):
    """A trade on minute bars: entry = open of minute i0 (bar close + ~2 s), stop / target = entry -/+ A in `side`'s direction, both in one minute = STOP (loss), a gap THROUGH the stop at a
    later minute's open fills at that open (cv-030), time exit at the close of minute i1-1 (12th bar / flat clock). Returns (gross points, exit minute index, exit code)."""
    if i1 <= i0:
        return 0.0, -1, X_NONE
    e = o[i0]; stop = e - side * A; tgt = e + side * A
    for j in range(i0, i1):
        if j > i0 and side * (o[j] - stop) <= 0:
            return side * (o[j] - e), j, X_STOP
        adv = l[j] if side == 1 else h[j]; fav = h[j] if side == 1 else l[j]
        if side * (adv - stop) <= 0:
            return -A, j, X_STOP
        if side * (fav - tgt) >= 0:
            return A, j, X_TGT
    return side * (c[i1 - 1] - e), i1 - 1, X_TIME


@nb.njit(cache=False)
def batch_min(o, h, l, c, i0, i1, ref, A, cls, tie, gu, ju, xu, gd, jd, xd):
    for k in range(len(i0)):
        cls[k], tie[k] = label_min(h, l, i0[k], i1[k], ref[k], A[k])
        gu[k], ju[k], xu[k] = trade_min(o, h, l, c, i0[k], i1[k], A[k], 1)
        gd[k], jd[k], xd[k] = trade_min(o, h, l, c, i0[k], i1[k], A[k], -1)


@nb.njit(cache=False)
def tick_label_trade(ts, px, e, hend, ref, A, lat, side):
    """500V on ticks. side 0 -> label from the first tick strictly after the bar end e (class UP / DN / NONE; a single tick cannot touch both barriers 2 ATR apart); side +-1 -> a trade:
    entry = first tick at/after e + lat (market), stop / target = entry -/+ A, a tick through the stop fills AT THAT TICK (cv-030), a resting target fills at the target, time exit at the last
    tick at/before hend. Returns (class or gross points, exit time seconds, exit code)."""
    n = len(ts)
    if side == 0:
        i = np.searchsorted(ts, e, side='right'); up, dn = ref + A, ref - A
        while i < n and ts[i] <= hend:
            if px[i] >= up:
                return float(CLS_UP), 0.0, 0
            if px[i] <= dn:
                return float(CLS_DN), 0.0, 0
            i += 1
        return float(CLS_NONE), 0.0, 0
    i0 = np.searchsorted(ts, e + lat, side='left')
    if i0 >= n or ts[i0] >= hend:
        return 0.0, -1.0, X_NONE
    en = px[i0]; stop = en - side * A; tgt = en + side * A; i = i0 + 1; last = i0
    while i < n and ts[i] <= hend:
        if side * (px[i] - stop) <= 0:
            return side * (px[i] - en), ts[i], X_STOP
        if side * (px[i] - tgt) >= 0:
            return A, ts[i], X_TGT
        last = i; i += 1
    return side * (px[last] - en), ts[last], X_TIME


@nb.njit(cache=False)
def batch_tick(ts, px, e, hend, ref, A, lat, cls, gu, tu, xu, gd, td, xd):
    for k in range(len(e)):
        cls[k] = tick_label_trade(ts, px, e[k], hend[k], ref[k], A[k], lat, 0)[0]
        gu[k], tu[k], xu[k] = tick_label_trade(ts, px, e[k], hend[k], ref[k], A[k], lat, 1)
        gd[k], td[k], xd[k] = tick_label_trade(ts, px, e[k], hend[k], ref[k], A[k], lat, -1)


def min_bounds(B, idx, sess_last):
    """Minute-table path bounds of time-bar samples: i0 = the minute starting at the bar close, i1 = exclusive end = min(12 bars, flat clock, session end). i1 <= i0 -> no path."""
    tf = int(B['tf'][0]); i0 = B['gm'][idx] + tf; n = np.minimum(H * tf, flat_minute(B['m_end'][idx]) - B['m_end'][idx]); i1 = np.minimum(i0 + n, sess_last + 1)
    return i0.astype(np.int64), i1.astype(np.int64)


def outcomes_time_bars(B, M, idx):
    """Label + both-direction trade outcomes for samples idx of a time-bar timeframe (minute-bar path for every timeframe, 1m included: Addendum 1 builds ALL time bars from minute bars,
    so no ticks exist before 2016-10 for them; AMBIG vs the prereg's 'ticks for 1-minute')."""
    i0, i1 = min_bounds(B, idx, B['sess_last'][idx]); k = len(idx); r = dict(cls=np.zeros(k, np.int8), tie=np.zeros(k, np.int8), gu=np.zeros(k), ju=np.zeros(k, np.int64), xu=np.zeros(k, np.int8), gd=np.zeros(k), jd=np.zeros(k, np.int64), xd=np.zeros(k, np.int8))
    batch_min(M['o'], M['h'], M['l'], M['c'], i0, i1, B['c'][idx], B['atr'][idx].astype(np.float64), r['cls'], r['tie'], r['gu'], r['ju'], r['xu'], r['gd'], r['jd'], r['xd'])
    r['has'] = i1 > i0; m = M['m'].astype(np.float64)
    r['exit_u'] = np.where(r['ju'] >= 0, m[np.maximum(r['ju'], 0)] + 1, -1.0); r['exit_d'] = np.where(r['jd'] >= 0, m[np.maximum(r['jd'], 0)] + 1, -1.0)   # exit clock, minutes since the open
    return r


def outcomes_500v(B, idx):
    """Same for 500V: day by day on ticks (streamed, hr-028); a day with no tick file leaves its samples without a path (counted by the caller)."""
    ST.TICKS = os.path.join(SM, 'ticks'); k = len(idx); r = dict(cls=np.full(k, CLS_NONE, np.int8), tie=np.zeros(k, np.int8), gu=np.zeros(k), xu=np.zeros(k, np.int8), gd=np.zeros(k), xd=np.zeros(k, np.int8),
                                                               exit_u=np.full(k, -1.0), exit_d=np.full(k, -1.0), has=np.zeros(k, bool)); dm = B['dm'][idx]; nofile = 0
    for d in np.unique(dm):
        sel = np.flatnonzero(dm == d); ds = (np.datetime64('1970-01-01') + int(d)).astype(str); guard_date(ds); s = ST.load_session(ds, 'NQ')
        if s is None or len(s) == 0:
            nofile += len(sel); continue
        ts = s.sec.to_numpy(float); px = s.price.to_numpy(float); ii = idx[sel]; e = B['sec_end'][ii]; flat = flat_minute(B['m_end'][ii]) * 60.0
        nxt = np.minimum(ii + H, len(B['c']) - 1); hend = np.where(B['dm'][nxt] == d, np.minimum(B['sec_end'][nxt], flat), flat); loc = {k_: np.zeros(len(sel)) for k_ in ('cls', 'gu', 'tu', 'gd', 'td')}
        xu, xd = np.zeros(len(sel), np.int8), np.zeros(len(sel), np.int8)
        batch_tick(ts, px, e, hend, B['c'][ii], B['atr'][ii].astype(np.float64), LA.LAT_PRIMARY, loc['cls'], loc['gu'], loc['tu'], xu, loc['gd'], loc['td'], xd)
        r['cls'][sel] = loc['cls'].astype(np.int8); r['gu'][sel], r['gd'][sel], r['xu'][sel], r['xd'][sel] = loc['gu'], loc['gd'], xu, xd
        r['exit_u'][sel] = np.where(xu > 0, loc['tu'] / 60.0, -1.0); r['exit_d'][sel] = np.where(xd > 0, loc['td'] / 60.0, -1.0); r['has'][sel] = e < hend
    r['nofile'] = nofile; return r


# ------------------------------------------------------------------ learner A: LightGBM, isotonic calibration, tau, fires, trades
HP = dict(objective='multiclass', num_class=3, learning_rate=0.05, num_leaves=15, feature_fraction=0.5, bagging_fraction=0.8, bagging_freq=1, lambda_l2=10.0, verbose=-1, seed=SEED,
          num_threads=4, deterministic=True, force_row_wise=True)       # fixed BEFORE any data was read; MAX_ROUNDS 400, early stop 30 rounds on the train-tail split
MAX_ROUNDS, ES_ROUNDS, ES_TAIL, TOP = 400, 30, 0.15, 0.05; N_PERM = 200


def design(B, idx, chunk=50_000):
    """Flattened learner-A inputs of samples idx: 64 bars x 5 features (oldest first) + bar-end hours since the 18:00 open + day of week of the trade date. float32, built in chunks."""
    F, o = B['F'], np.arange(-W + 1, 1); out = np.empty((len(idx), W * NF + 2), np.float32)
    for a in range(0, len(idx), chunk):
        ii = idx[a:a + chunk]; out[a:a + chunk, :W * NF] = F[ii[:, None] + o].reshape(len(ii), -1); out[a:a + chunk, W * NF] = B['m_end'][ii] / 60.0; out[a:a + chunk, W * NF + 1] = (B['dm'][ii] + 3) % 7
    return out


def fit_lgb(Xtr, ytr, Xes, yes):
    """LightGBM 3-class; min_child_samples = max(20, n / 1000) (a function of the sample size, fixed in advance); early stopping on the train-tail split only."""
    import lightgbm as lgb
    p = dict(HP, min_child_samples=int(max(20, len(ytr) // 1000))); return lgb.train(p, lgb.Dataset(Xtr, ytr), MAX_ROUNDS, valid_sets=[lgb.Dataset(Xes, yes)], callbacks=[lgb.early_stopping(ES_ROUNDS, verbose=False)])


def predict(mdl, B, idx, chunk=50_000):
    return np.vstack([mdl.predict(design(B, idx[a:a + chunk]), num_iteration=mdl.best_iteration) for a in range(0, len(idx), chunk)]) if len(idx) else np.zeros((0, 3))


class Calibrator:
    """One isotonic regression per class (one-vs-rest) fitted on the calibration window, probabilities renormalised to sum 1."""
    def __init__(self, P, y):
        from sklearn.isotonic import IsotonicRegression
        self.iso = [IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds='clip').fit(P[:, k], (y == k).astype(float)) for k in range(3)]

    def __call__(self, P):
        Q = np.column_stack([self.iso[k].predict(P[:, k]) for k in range(3)]); s = Q.sum(1, keepdims=True); return np.where(s > 0, Q / np.where(s > 0, s, 1), 1 / 3)


def conf_dir(Q):
    """Confidence = max(P up, P down); direction = the larger of the two (+1 up / -1 down)."""
    return np.maximum(Q[:, 0], Q[:, 1]), np.where(Q[:, 0] >= Q[:, 1], 1, -1)


@nb.njit(cache=False)
def sequence(cand, dm, m_end, exit_m):
    """One position at a time: a candidate fire is taken unless an earlier taken trade of the same session is still open at its bar close (exit clock > m_end). A sample with no path (exit_m < 0) is never taken."""
    out = np.zeros(len(cand), np.bool_); bd, bu = -1, -1.0
    for i in range(len(cand)):
        if not cand[i] or exit_m[i] < 0:
            continue
        if dm[i] == bd and m_end[i] < bu:
            continue
        out[i] = True; bd = dm[i]; bu = exit_m[i]
    return out


def pick_trades(conf, d, tau, T_):
    """Fires on test arrays T_ (dm, m_end, gu, gd, exit_u, exit_d, has) given per-sample confidence / direction. Returns the boolean fire mask and each fire's gross points."""
    ex = np.where(d == 1, T_['exit_u'], T_['exit_d']); ex = np.where(T_['has'], ex, -1.0); fire = sequence(conf >= tau, T_['dm'], T_['m_end'].astype(np.float64), ex)
    return fire, np.where(d == 1, T_['gu'], T_['gd'])


def reliability(conf, hit, bins=10):
    """Decile table of calibrated confidence vs realised hit rate (equal-count bins) and ECE."""
    o = np.argsort(conf); parts = np.array_split(o, bins); rows = [dict(n=len(p), pred=float(conf[p].mean()), real=float(hit[p].mean())) for p in parts if len(p)]
    return rows, float(sum(r['n'] * abs(r['pred'] - r['real']) for r in rows) / max(len(conf), 1))


def lgb_learner(B, fit, es, yv, ca, te):
    """Learner A as a pluggable fold learner: (B, fit idx, early-stop idx, label fn idx -> class, calibration idx, test idx) -> (P_calib [n, 3], P_test [n, 3], info incl. best_iter).
    Learner B (next_move_seq_nn.py) supplies the same signature; everything after the raw probabilities (isotonic, tau, fires, trades, null, stats) is shared."""
    mdl = fit_lgb(design(B, fit), yv(fit), design(B, es), yv(es)); return predict(mdl, B, ca), predict(mdl, B, te), dict(best_iter=int(mdl.best_iteration))


def run_fold(B, R, pos, y, rank, st, fc, years_note='', learner=None):
    """One walk-forward fold of one cell. R = outcome arrays aligned to `pos` (bar index -> row in R, -1 = none). `learner` = lgb_learner (default) or a same-signature callable.
    Returns the fold's test arrays + diagnostics, or {'skipped': why}."""
    has = lambda ix: ix[(pos[ix] >= 0) & R['has'][np.maximum(pos[ix], 0)]]
    tr = split_idx(B, fc['train']); tr = has(tr[(rank[tr] % st) == 0]); ca = has(split_idx(B, fc['calib'])); te_all = split_idx(B, fc['test'])
    if len(tr) < 2000 or len(ca) < 200 or len(te_all) == 0:
        return dict(skipped=f'too thin: train {len(tr)}, calib {len(ca)}, test {len(te_all)}')
    cut = np.quantile(B['dm'][tr], 1 - ES_TAIL); fit, es = tr[B['dm'][tr] < cut], tr[B['dm'][tr] >= cut]; yv = lambda ix: R['cls'][pos[ix]]
    te = te_all; Pca, Pte, info = (learner or lgb_learner)(B, fit, es, yv, ca, te); cal = Calibrator(Pca, yv(ca)); Qc = cal(Pca); cc, _ = conf_dir(Qc); tau = float(np.quantile(cc, 1 - TOP))
    Qt = cal(Pte); conf, d = conf_dir(Qt); pt = pos[te]; ok = pt >= 0
    T_ = {k: np.where(ok, R[k][np.maximum(pt, 0)], 0) for k in ('gu', 'gd', 'exit_u', 'exit_d', 'xu', 'xd')}; T_['has'] = ok & R['has'][np.maximum(pt, 0)]; T_['dm'] = B['dm'][te]; T_['m_end'] = B['m_end'][te]
    cls = np.where(ok, R['cls'][np.maximum(pt, 0)], CLS_NONE)
    return dict(year=fc['test'][0][:4], te=te, conf=conf, d=d, tau=tau, T=T_, cls=cls, atr=B['atr'][te].astype(float), n=dict(fit=len(fit), es=len(es), calib=len(ca), test=len(te)), best_iter=int(info['best_iter']),
                calib_fire_share=float((cc >= tau).mean()), calib_conf_mean=float(cc.mean()))


def fires_of(fr, conf=None, d=None):
    """Fire mask + gross points + exit codes for a fold result (real predictions unless a permuted conf / d is supplied)."""
    conf = fr['conf'] if conf is None else conf; d = fr['d'] if d is None else d; fire, g = pick_trades(conf, d, fr['tau'], fr['T']); return fire, g, np.where(d == 1, fr['T']['xu'], fr['T']['xd'])


def net_pts(g, slip, usd_pt=None):
    """Net $ of gross points `g` on 1 contract. Default = 1 MNQ (LA.net_usd, $2 a point). Row 432: another market passes its micro's $ a point with the SAME flat round-trip cost ($4 base / $7 stressed)."""
    return LA.net_usd(g, 1, slip) if usd_pt is None else g * usd_pt - LA.cost_usd(1, slip)


def perm_null(frs, nperm, seed, usd_pt=None):
    """Day-block null (cv-007): within each fold the per-day blocks of MODEL OUTPUT (confidence, direction) are shuffled across the fold's test days (the donor day's output at the same clock
    position, last bar at or before it), keeping tau, the one-position rule, costs and every price path; the label->day pairing is what is broken. Returns mean net $ a trade per run (base cost)."""
    rng = np.random.default_rng(seed); prep = []
    for fr in frs:
        dm = fr['T']['dm']; u, rk = np.unique(dm, return_inverse=True); key = rk * 1_000_000.0 + fr['T']['m_end'].astype(float); prep.append((u, rk, key))
    out = np.full(nperm, np.nan)
    for k in range(nperm):
        net, n = 0.0, 0
        for fr, (u, rk, key) in zip(frs, prep):
            pi = rng.permutation(len(u)); tgt = pi[rk] * 1_000_000.0 + fr['T']['m_end'].astype(float); j = np.searchsorted(key, tgt, 'right') - 1; okj = (j >= 0) & (rk[np.maximum(j, 0)] == pi[rk])
            jj = np.maximum(j, 0); conf = np.where(okj, fr['conf'][jj], 0.0); d = np.where(okj, fr['d'][jj], 1); fire, g, _ = fires_of(fr, conf, d); net += float(net_pts(g[fire], LA.SLIP_BASE, usd_pt).sum()); n += int(fire.sum())
        out[k] = net / n if n else np.nan
    return out


def cell_stats(name, frs, nperm, need_years, usd_pt=None):
    """Pooled 2017-2020 statistics of one cell + per-year, calibration, null. p = day-block bootstrap (LA.boot_p, validate.py's stationary index generator, block 1 = days) over ALL test days."""
    F_, G, X, C, H_, A, Y, D_, MEND, PC = [], [], [], [], [], [], [], [], [], []
    for fr in frs:
        f, g, x = fires_of(fr); F_.append(f); G.append(g[f]); X.append(x[f]); C.append(fr['conf'][f]); pc = np.where(fr['d'] == 1, CLS_UP, CLS_DN); H_.append((fr['cls'] == pc)[f]); A.append(fr['atr'][f])
        Y.append(np.full(f.sum(), int(fr['year']))); D_.append(fr['T']['dm'][f]); MEND.append(fr['T']['m_end'][f])
    cat = np.concatenate; g, x, c, hit, atr, yr, dmf = cat(G), cat(X), cat(C), cat(H_), cat(A), cat(Y), cat(D_)
    days = np.unique(cat([fr['T']['dm'] for fr in frs])); nd = len(days); weeks = nd / 5.0
    res = dict(cell=name, folds=[dict(year=fr['year'], tau=fr['tau'], best_iter=fr['best_iter'], n=fr['n'], calib_fire_share=fr['calib_fire_share'], fires=int(f.sum()))
                                 for fr, f in zip(frs, F_)], test_days=nd, fires=int(len(g)))
    if not len(g):
        res.update(verdict=dict(PASS=False, why='no fires')); return res
    net = {k: net_pts(g, s, usd_pt) for k, s in (('base', LA.SLIP_BASE), ('stress', LA.SLIP_STRESS))}
    s_, n_ = LA.day_vec(pd.DataFrame(dict(date=dmf, net=net['base'])), days); p = float(LA.boot_p(s_, n_, 1)); res['fires_per_week'] = len(g) / weeks
    be = float(np.mean(0.5 + COSTS['base'] / (2 * (usd_pt or 2.0) * atr))); res.update(mean_net_base=float(net['base'].mean()), mean_net_stress=float(net['stress'].mean()), p_day_block=p, hit_rate=float(hit.mean()), mean_pred_conf=float(c.mean()),
        breakeven_hit_rate=be, target_exit_share=float((x == X_TGT).mean()), exits={k: int((x == v).sum()) for k, v in (('stop', X_STOP), ('target', X_TGT), ('time', X_TIME))}, gross_R=float(np.mean(g / atr)), atr_pts_mean=float(atr.mean()))
    res['by_year'] = {int(y_): dict(n=int((yr == y_).sum()), mean_net_base=float(net['base'][yr == y_].mean()) if (yr == y_).any() else None, mean_net_stress=float(net['stress'][yr == y_].mean()) if (yr == y_).any() else None,
                                   hit_rate=float(hit[yr == y_].mean()) if (yr == y_).any() else None, gross_R=float(np.mean(g[yr == y_] / atr[yr == y_])) if (yr == y_).any() else None) for y_ in sorted(set(yr.tolist()))}
    mon = (np.datetime64('1970-01-01') + dmf.astype('timedelta64[D]')).astype('datetime64[M]').astype(int) % 12; res['by_half'] = {f'{y_}H{h_}': (float(net['base'][(yr == y_) & ((mon < 6) == (h_ == 1))].mean()) if ((yr == y_) & ((mon < 6) == (h_ == 1))).any() else None)
                                                   for y_ in sorted(set(yr.tolist())) for h_ in (1, 2)}
    conf_all, hit_all = cat([fr['conf'][fr['T']['has']] for fr in frs]), cat([(fr['cls'] == np.where(fr['d'] == 1, CLS_UP, CLS_DN))[fr['T']['has']] for fr in frs]); rel, ece = reliability(conf_all, hit_all); res['reliability_all_test_bars'] = rel; res['ECE'] = ece
    null = perm_null(frs, nperm, SEED, usd_pt); fin = null[np.isfinite(null)]; res['null'] = dict(runs=len(fin), mean=float(fin.mean()) if len(fin) else None, sd=float(fin.std()) if len(fin) else None, p_ge_observed=float((1 + (fin >= res['mean_net_base']).sum()) / (1 + len(fin))))
    pos_years = sum(1 for v in res['by_year'].values() if v['mean_net_base'] is not None and v['mean_net_base'] > 0)
    res['verdict'] = dict(years_positive=pos_years, years_needed=need_years, calibration_gap=abs(res['hit_rate'] - res['mean_pred_conf']), fires_ge_half_a_week=bool(res['fires_per_week'] >= 0.5), calibration_honest=bool(abs(res['hit_rate'] - res['mean_pred_conf']) <= 0.05),
                          positive_years_ok=bool(pos_years >= need_years)); return res


# ------------------------------------------------------------------ stage run (outcomes are read here, after the look is logged)
def sample_set(B, st, first_full):
    """Samples whose outcomes the run needs: every valid sample from `first_full` on (calibration + test years) and every `st`-th valid sample (global rank) before it."""
    v = B['valid']; rank = np.cumsum(v) - 1; sel = np.flatnonzero(v & (((rank % st) == 0) | (B['dm'] >= day_ord(first_full)))); return sel, rank


def cell_outcomes(name, B, M, sel):
    f = os.path.join(OUTD, f'lab_{name}.npz')
    if os.path.exists(f):
        z = np.load(f)
        if len(z['sel']) == len(sel) and (z['sel'] == sel).all():
            return {k: z[k] for k in z.files if k != 'sel'}
    R = outcomes_time_bars(B, M, sel) if name != '500v' else outcomes_500v(B, sel)
    np.savez(f, sel=sel, **{k: v for k, v in R.items() if isinstance(v, np.ndarray)}); return R


def run_cell(name, B, M, fl, nperm, outd=None, learner=None):
    t0 = time.time(); st = stride_for(B); sel, rank = sample_set(B, st, min(f['calib'][0] for f in fl.values()))
    R = cell_outcomes(name, B, M, sel); pos = np.full(len(B['c']), -1, np.int64); pos[sel] = np.arange(len(sel)); frs, skipped = [], {}
    for y, fc in fl.items():
        fr = run_fold(B, R, pos, y, rank, st, fc, learner=learner)
        if 'skipped' in fr:
            skipped[y] = fr['skipped']; continue
        frs.append(fr); print(f'  [{name}] fold {y}: {fr["n"]} best_iter {fr["best_iter"]} tau {fr["tau"]:.3f}', flush=True)
    if not frs:
        return dict(cell=name, skipped=skipped, verdict=dict(PASS=False, why='no fold could run'))
    res = cell_stats(name, frs, nperm, 3 if len(frs) == 4 else len(frs)); res.update(stride=st, folds_skipped=skipped, seconds=round(time.time() - t0, 1), no_tick_file_samples=int(R.get('nofile', 0)))
    return res


def holm_and_verdict(cells, other_p=None):
    """Holm over the cells that produced a p. Alone (learner A) this is 5 of the family's 10 tests, so these adjusted p are NOT the family's. With `other_p` (the other learner's p-values) the
    cells' `holm_p_family` is Holm over live + other_p (the counted family of 10) and the verdict's PASS uses it; `holm_p_over_cells_run` stays Holm over this learner's own cells."""
    live = [c for c in cells if 'p_day_block' in c]
    if live:
        own = V.holm([c['p_day_block'] for c in live]); fam = V.holm([c['p_day_block'] for c in live] + list(other_p))[:len(live)] if other_p else own
        for c, a, fa in zip(live, own, fam):
            c['holm_p_over_cells_run'] = float(a); v = c['verdict']
            if other_p:
                c['holm_p_family'] = float(fa)
            v['holm_lt_010'] = bool(fa < 0.10); v['PASS'] = bool(v['holm_lt_010'] and v['calibration_honest'] and v['fires_ge_half_a_week'] and v['positive_years_ok'])
    for c in cells:
        c.setdefault('verdict', {}).setdefault('PASS', False)
    return cells


def summary_table(cells):
    rows = [dict(cell=c['cell'], fires=c.get('fires'), per_wk=round(c.get('fires_per_week', 0), 2), net4=round(c.get('mean_net_base', np.nan), 2), net7=round(c.get('mean_net_stress', np.nan), 2), p=round(c.get('p_day_block', np.nan), 3),
                 holm=round(c.get('holm_p_over_cells_run', np.nan), 3), hit=round(c.get('hit_rate', np.nan), 3), pred=round(c.get('mean_pred_conf', np.nan), 3), be=round(c.get('breakeven_hit_rate', np.nan), 3),
                 grossR=round(c.get('gross_R', np.nan), 3), ECE=round(c.get('ECE', np.nan), 3), null_p=round(c.get('null', {}).get('p_ge_observed', np.nan), 3), PASS=c['verdict'].get('PASS')) for c in cells]
    return pd.DataFrame(rows).to_string(index=False)


def run_stage():
    rf = os.path.join(OUTD, 'look.json')
    if os.path.exists(rf):
        look = json.load(open(rf))['id']; print(f'reusing look {look} (a rerun after an interruption is not a new look)')
    else:
        look = log_look(5, 'row 429 learner A (LightGBM) walk-forward 2017-2020: 5 timeframes (4h, 1h, 15m, 1m, 500V), 3-class next move, tau = top-5% calibration confidence, pooled test fires net $ > 0, '
                        'Holm at 0.10 over the family of 10 (5 here)', f'{START}..{LAST_OK}'); json.dump(dict(id=look), open(rf, 'w'))
    M, S, _ = load_minutes(); fl = folds(); cells = []
    for name in CELLS:
        B = load_tf(name)
        if B is None:
            print(f'[{name}] no bars, skipped'); continue
        cells.append(run_cell(name, B, M, fl, N_PERM)); json.dump(dict(look=look, cells=cells), open(os.path.join(OUTD, 'result_partial.json'), 'w'), indent=1, default=float)
    cells = holm_and_verdict(cells); out = dict(look=look, family=FAMILY, note='Holm over the cells run here only (learner A, 5 of the family of 10); a PASS here is not the family verdict', cells=cells)
    json.dump(out, open(os.path.join(OUTD, 'result_learner_A.json'), 'w'), indent=1, default=float)
    print(summary_table(cells))


# ------------------------------------------------------------------ synthetic data for selftest / smoke (no market data, no outcomes)
def synth_minutes(nsess=100, seed=1, roll_every=40):
    """A synthetic minute table + session table (random walk, every minute present) in the same layout build_minutes writes; one 'contract' per `roll_every` sessions."""
    rg = np.random.default_rng(seed); cols = {k: [] for k in 'dm m o h l c v ask bid pres'.split()}; sess = []; px = 10000.0; off = 0
    for s in range(nsess):
        n = SES_MIN; r = np.cumsum(rg.normal(0, 0.6, n)); cl = px + r; op = np.r_[px, cl[:-1]]; hi = np.maximum(op, cl) + rg.exponential(0.3, n); lo = np.minimum(op, cl) - rg.exponential(0.3, n)
        v = rg.integers(1, 300, n).astype(float); ask = np.round(v * rg.uniform(0.3, 0.7, n)); bid = v - ask; px = cl[-1]; do = 14000 + s + (s // 5) * 2
        for k, a in zip('dm m o h l c v ask bid pres'.split(), (np.full(n, do, np.int32), np.arange(n, dtype=np.int16), op, hi, lo, cl, v, ask, bid, np.ones(n, bool))):
            cols[k].append(a)
        sess.append(dict(date=str(np.datetime64('1970-01-01') + do), ord=do, code=f'X{s // roll_every}', first_m=0, last_m=n - 1, off=off, n=n, present=n, vol=float(v.sum()), popvol=float(v.sum()))); off += n
    M = {k: np.concatenate(a) for k, a in cols.items()}; S = pd.DataFrame(sess); M['code_id'] = np.repeat(pd.factorize(S.code)[0].astype(np.int16), S.n.to_numpy()); return M, S


# ------------------------------------------------------------------ stage selftest: synthetic only, no market data, no outcomes
def selftest():
    res = []

    def chk(name, ok):
        res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name)
    try:
        guard_date('2021-01-04'); g1 = False
    except SystemExit:
        g1 = True
    try:
        guard_date('2020-12-31'); g2 = True
    except SystemExit:
        g2 = False
    chk('guard: refuses 2021-01-04, 2025-05-16 and pre-window dates, accepts 2020-12-31', g1 and g2 and all(_refuses(d) for d in ('2025-05-16', '2010-09-30')))
    fl = folds(); chk('folds (Addendum 2): train to (Y-1)-06-30, calibrate (Y-1)-H2, test Y; nothing after 2020-12-31', fl[2017] == dict(train=('2010-10-01', '2016-06-30'), calib=('2016-07-01', '2016-12-31'), test=('2017-01-01', '2017-12-31'))
        and fl[2020]['test'][1] == '2020-12-31' and max(f['test'][1] for f in fl.values()) <= LAST_OK and set(fl) == {2017, 2018, 2019, 2020})
    chk('flat clock: RTH entries 09:30-15:49 flat 15:50 (1310), overnight and 15:50+ flat 16:59 (1379)', list(flat_minute([100, 929, 930, 1309, 1310, 1378])) == [1379, 1379, 1310, 1310, 1379, 1379])
    # time-bar aggregation vs a hand-computed case: 2 sessions of 30 minutes, 15-minute bars; session 2 has a hole that makes its 2nd bar incomplete
    n = 30; o = np.arange(n) + 100.0; M = dict(dm=np.r_[np.full(n, 5), np.full(20, 6)].astype(np.int32), m=np.r_[np.arange(n), np.arange(20)].astype(np.int16), o=np.r_[o, o[:20] + 1000], h=np.r_[o + 2, o[:20] + 1002.0],
                                               l=np.r_[o - 1, o[:20] + 999.0], c=np.r_[o + 1, o[:20] + 1001.0], v=np.ones(n + 20), ask=np.full(n + 20, 0.75), bid=np.full(n + 20, 0.25), code_id=np.zeros(n + 20, np.int16))
    A = aggregate(M, 15); chk('aggregation: 15m bars aligned to the open, full bars only (2 + 1), o first / h max / l min / c last / v sum, start-stamped',
                              len(A['o']) == 3 and list(A['m_start']) == [0, 15, 0] and A['o'][0] == 100 and A['h'][0] == 116 and A['l'][0] == 99 and A['c'][0] == 115 and A['v'][0] == 15 and A['ask'][1] == 11.25 and A['o'][2] == 1100 and A['m_end'][1] == 30)
    # causality: recompute every feature after mutating all bars after t
    Ms, Ss = synth_minutes(30, seed=2); Bf = aggregate(Ms, 15); t = 1500
    F1, a1, _ = features(Bf, delta_time_bars(Bf, Ss), slot_vol_z(Bf)); B2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in Bf.items()}
    for k in ('o', 'h', 'l', 'c', 'v', 'ask', 'bid'):
        B2[k][t + 1:] = B2[k][t + 1:] * 1.37 + 5
    F2, a2, _ = features(B2, delta_time_bars(B2, Ss), slot_vol_z(B2)); chk('causality: mutating every bar after t leaves bar t\'s features and ATR (and all earlier ones) unchanged', np.array_equal(F1[:t + 1], F2[:t + 1], equal_nan=True) and np.array_equal(a1[:t + 1], a2[:t + 1], equal_nan=True) and not np.array_equal(F1[t + 1:], F2[t + 1:], equal_nan=True))
    chk('input window = F[i-63..i] (design() == windows() flattened) and sample flags need 64 bars', np.array_equal(design(dict(F=F1, m_end=Bf['m_end'], dm=Bf['dm']), np.array([200, 300]))[:, :W * NF], windows(F1, np.array([200, 300])).reshape(2, -1), equal_nan=True) and not sample_flags(Bf, F1, np.isfinite(a1), a1)[:70].any())
    d = dur_z(np.r_[np.full(30, 10.0), 40.0]); chk('500V seconds z uses the last 100 bars including the current; first 19 NaN', np.isnan(d[:19]).all() and d[30] > 3)
    # barrier labels on hand-built minute paths (ref 100, A 10): up 110, down 90
    hh = np.array([105, 111, 100, 100.]); ll = np.array([95, 99, 85, 95.]); oo = np.full(4, 100.0); cc = oo.copy()
    chk('label: up first (bar 1 reaches 111, down not yet)', label_min(hh, ll, 0, 4, 100.0, 10.0) == (CLS_UP, 0))
    chk('label: down first', label_min(np.array([105, 100, 100.]), np.array([95, 89, 100.]), 0, 3, 100.0, 10.0) == (CLS_DN, 0))
    chk('label: BOTH barriers inside one step = the losing side (class NONE, tie flagged)', label_min(np.array([105, 111.]), np.array([95, 89.]), 0, 2, 100.0, 10.0) == (CLS_NONE, 1))
    chk('label: neither within the path = no move; an up barrier after the path end is not seen', label_min(hh, ll, 0, 1, 100.0, 10.0) == (CLS_NONE, 0) and label_min(hh, ll, 3, 4, 100.0, 10.0) == (CLS_NONE, 0) and label_min(hh, ll, 2, 4, 100.0, 10.0) == (CLS_DN, 0))
    r = trade_min(oo, np.array([100, 111, 100, 100.]), np.array([100, 99, 100, 100.]), cc, 0, 4, 10.0, 1); chk('trade long: target at +A fills at the target', r == (10.0, 1, X_TGT))
    r = trade_min(oo, np.array([100, 111.]), np.array([100, 89.]), np.array([100, 100.]), 0, 2, 10.0, 1); chk('trade long: stop and target in one minute = STOP at -A', r[0] == -10.0 and r[2] == X_STOP)
    r = trade_min(np.array([100, 100, 80.]), np.array([100, 100, 82.]), np.array([100, 100, 78.]), np.array([100, 100, 80.]), 0, 3, 10.0, 1); chk('trade long: a gap through the stop at a later open fills at that open (-20), cv-030', r == (-20.0, 2, X_STOP))
    r = trade_min(np.array([100, 101, 102.]), np.array([102, 103, 104.]), np.array([99, 100, 101.]), np.array([101, 102, 103.]), 0, 3, 10.0, -1); chk('trade short: time exit at the last minute\'s close (103 vs entry 100 = -3)', r == (-3.0, 2, X_TIME))
    chk('trade: no path (i1 <= i0) -> no trade', trade_min(oo, hh, ll, cc, 2, 2, 10.0, 1)[2] == X_NONE)
    ts = np.array([0.0, 1.0, 3.0, 4.0, 5.0, 6.0, 9.0]); px = np.array([100, 100, 105, 111, 89, 100, 100.])
    chk('ticks label: up first (111 before 89); strictly after the bar end (a tick at e is ignored)', tick_label_trade(ts, px, 1.0, 9.0, 100.0, 10.0, 2.0, 0)[0] == CLS_UP and tick_label_trade(ts, px, 4.0, 9.0, 100.0, 10.0, 2.0, 0)[0] == CLS_DN)
    r = tick_label_trade(ts, px, 0.0, 9.0, 100.0, 10.0, 2.0, 1); chk('ticks trade long: entry at the first tick >= e + 2 s (105 at t=3, not the t=1 tick); 111 is no target (115); the 89 tick through the stop 95 fills at 89 (-16)', r == (-16.0, 5.0, X_STOP))
    r = tick_label_trade(ts, np.array([100, 100, 100, 100, 85, 100, 100.]), 0.0, 9.0, 100.0, 10.0, 2.0, 1); chk('ticks trade: a tick through the stop fills AT THAT TICK (85 -> -15), cv-030', r[2] == X_STOP and r[0] == -15.0 and r[1] == 5.0)
    chk('one position at a time: a fire inside an open trade is skipped, the next after its exit is taken; sessions are independent',
        list(sequence(np.array([1, 1, 1, 1, 1], bool), np.array([1, 1, 1, 1, 2], np.int32), np.array([10., 20., 40., 50., 5.]), np.array([30., 30., 60., 55., 9.]))) == [True, False, True, False, True])
    P = np.array([[0.1, 0.1, 0.8], [0.7, 0.1, 0.2], [0.2, 0.6, 0.2]]); cf, dr = conf_dir(P); chk('confidence = max(P up, P down), direction = the larger', np.allclose(cf, [0.1, 0.7, 0.6]) and list(dr) == [1, 1, -1])
    rg = np.random.default_rng(0); Pc = rg.dirichlet([2, 2, 2], 3000); yc = np.array([rg.choice(3, p=p) for p in Pc]); cal = Calibrator(Pc, yc); Q = cal(Pc[:50]); rel, ece = reliability(np.maximum(Q[:, 0], Q[:, 1]), np.ones(50)); chk('isotonic calibrator: rows sum to 1, within [0,1]', np.allclose(Q.sum(1), 1) and Q.min() >= 0 and len(rel) == 10)
    chk('costs: $4 base / $7 stressed; 10 points nets $16; ATR break-even = 50% + cost / (2 ATR$)', LA.net_usd(10, 1, LA.SLIP_BASE) == 16.0 and LA.net_usd(0.0, 1, LA.SLIP_STRESS) == -7.0 and abs(0.5 + 4.0 / (2 * 2.0 * 5.0) - 0.7) < 1e-12)
    cl = {'dm': [np.full(2, 7), np.full(2, 5), np.full(2, 6)], 'm': [np.arange(2)] * 3}; ss = [dict(ord=7, n=2, off=0), dict(ord=5, n=2, off=2), dict(ord=6, n=2, off=4)]; order_sessions(cl, ss)
    chk('sessions are laid out in trade-date order (build_minutes loops by contract; order_sessions fixes it): ords 5, 6, 7, offsets recomputed 0, 2, 4, pieces moved with them', [r['ord'] for r in ss] == [5, 6, 7] and [r['off'] for r in ss] == [0, 2, 4] and [int(a[0]) for a in cl['dm']] == [5, 6, 7])
    ok_smoke = smoke(quiet=True); chk('end-to-end plumbing on synthetic data (aggregation, outcomes, 1 fold of LightGBM, isotonic, tau, fires, p, null): runs, shapes consistent, no fire before its bar close', ok_smoke)
    print(f'{sum(res)}/{len(res)} checks passed'); sys.exit(0 if all(res) else 1)


def _refuses(d):
    try:
        guard_date(d); return False
    except SystemExit:
        return True


def smoke(quiet=False, learner=None):
    """Synthetic end-to-end: 130 sessions of synthetic minutes -> 15m bars -> outcomes -> ONE fold (train first 90 sessions, calibrate next 15, test last 25) -> stats with 5 null runs.
    Writes only to scratch/edge_plan/next_move_seq/smoke_*; reads no market data."""
    global OUTD
    M, S = synth_minutes(130, seed=5); Bf = aggregate(M, 15); F, atr, ok = features(Bf, delta_time_bars(Bf, S), slot_vol_z(Bf)); so = S.off.to_numpy(); si = np.searchsorted(so, Bf['gm'], 'right') - 1
    Bf['sess_last'] = (so + S.n.to_numpy() - 1)[si]; Bf['F'], Bf['atr'], Bf['valid'] = F, atr, sample_flags(Bf, F, ok, atr); d0 = int(M['dm'].min()); days = np.unique(M['dm'])
    D = lambda k: str(np.datetime64('1970-01-01') + int(days[k]))
    fc = dict(train=(D(0), D(89)), calib=(D(90), D(104)), test=(D(105), D(129))); old = globals()['START']; globals()['START'] = D(0)
    try:
        sel, rank = sample_set(Bf, 1, fc['calib'][0]); R = outcomes_time_bars(Bf, M, sel); pos = np.full(len(Bf['c']), -1, np.int64); pos[sel] = np.arange(len(sel))
        fr = run_fold(Bf, R, pos, 2020, rank, 1, dict(fc, test=(D(105), '2020-12-31') if False else fc['test']), learner=learner)
        if 'skipped' in fr:
            print(fr); return False
        st = cell_stats('smoke15m', [fr], 5, 1); te = fr['te']
        no_look = bool((Bf['m_end'][te] <= LAST_ENTRY_M).all()) and bool(np.isfinite(fr['conf']).all()) and 0 <= fr['tau'] <= 1
        good = no_look and st['fires'] >= 0 and 'ECE' in st and len(st['reliability_all_test_bars']) == 10 and np.isfinite(st['null']['mean']) and fr['conf'].shape == fr['d'].shape == fr['cls'].shape
        if not quiet:
            print(json.dumps({k: st[k] for k in ('fires', 'mean_net_base', 'p_day_block', 'ECE')}, default=float))
        return bool(good)
    finally:
        globals()['START'] = old


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'build': build_stage, 'run': run_stage, 'smoke': smoke}.get(stage, lambda: sys.exit('usage: next_move_seq.py selftest | build | run'))()
