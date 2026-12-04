"""Row 238: does the bigger picture (4-hour / multi-day) tell which way the market leans next? (docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md,
DRAFT v2: Opus Part B replacement text merged with Gemini's measured revision; family `stat_htf_direction_20261201`). NO ORDERS, ever.

Pieces (each a separate command; nothing here touches ES outcomes before the ES phase, which is not implemented until the prereg is frozen):
  --build ROOT     block grid + INPUTS (outcome-free): a block ends every 240 traded 1-min bars counted from each week's first bar (the Sunday
                   18:00 ET reopen; halts / weekends skipped), inputs at the block-end bar (bars with start <= block end, cv-118).
                   -> scratch/stat_model/htf_dir/blocks_<ROOT>.parquet
  --targets ROOT   the future move (an OUTCOME, written to its own file so the inputs stay outcome-free): y = adjusted close 1,380 traded bars
                   after the block end minus at the block end, / ADR20 at the block end; y_4h the same over 240 bars; a window crossing a roll
                   without a measured offset is dropped. Building it reads future prices: logs a tests = 0 look. -> targets_<ROOT>.parquet
  --rwcheck        synthetic random walks (drift 0 and +0.032 ADR20/day, SD 0.59, ~1,750 test days) through the SAME grid / target / centring /
                   gate code: always-long, 65 %-long noise, pure noise and the rule family R1-R5 through the PRIMARY gates; ACCEPT iff every
                   false-pass rate <= 10 %. No real data.
  --selftest       the generic hour-cell rank IC equals train_v2.rank_ic on random data; centring is causal.
Gates (prereg section 5): unit = trading day; daily return of a score = mean over that day's blocks of sign(score) x y_c; one-sided 20-day
moving-block bootstrap. PRIMARY = MODEL daily return > 0 at p < 0.10 AND rank IC of s_lean vs y_c (ET-hour-of-block cells) > 0 at p < 0.05.
Usage: scratch/.venv/bin/python scripts/stat_model/htf_direction.py --build NQ | --targets NQ | --rwcheck | --selftest"""
import argparse
import json
import os
import sys
import zoneinfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import features_bars as FB  # noqa: E402
import features_htf as HTF  # noqa: E402

ET = zoneinfo.ZoneInfo('America/New_York')
H4, D1 = HTF.H4, HTF.D1
BLOCK_DAYS = 20                  # bootstrap / shuffle block, trading days (Opus B-M6)
CENTRE_SESS = 250                # y_c: minus the mean y of blocks whose windows ENDED before this block, previous 250 sessions
CENTRE_MIN_SESS = 60             # fewer sessions of history -> y_c NaN
LEAN_SESS = 60                   # s_lean: prediction minus its mean over the previous 60 sessions
OUT = os.path.join(FB.SM, 'htf_dir')
FAMILY = 'stat_htf_direction_20261201'
PREREG = 'docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md'
LEVEL_COLS = ['d_week_open', 'd_month_open', 'd_pw_high', 'd_pw_low']
VOL_COLS = ['adr_regime']


# ---------------------------------------------------------------- grid + target (shared by real data and the synthetic check)
def block_ends(st):
    """Positions (into st) of block-end bars: every 240th traded bar of each week, the week starting at its first bar (Sunday 18:00 ET reopen;
    week key = the Monday of the bar's trade date). A missing bar shifts blocks only until the next reopen (Gemini / Opus B-M5)."""
    td = pd.DatetimeIndex(st.trade_date)
    wk = (td - pd.to_timedelta(td.dayofweek, unit='D')).asi8
    pos = pd.Series(np.arange(len(st))).groupby(wk).cumcount().to_numpy()
    return np.flatnonzero((pos + 1) % H4 == 0)


def unmeasured_switches(st, offs):
    ct = st.contract.to_numpy()
    sw = np.flatnonzero(ct[1:] != ct[:-1]) + 1
    return np.array(sorted(i for i in sw if (offs or {}).get(int(i)) is None), dtype=np.int64)


def targets_at(st, ends, offs):
    """y (next 1,380 bars) and y_4h (next 240 bars) in ADR20 units of the block end; NaN when the window runs past the data or crosses a roll
    switch without a measured offset. t_end_us = close time of the window's last bar."""
    adj_c, _, _ = HTF.adjusted(st, offs)
    a = st.adr20.to_numpy(float)
    n = len(st)
    bad = unmeasured_switches(st, offs)
    ts_us = st.index.as_unit('us').asi8
    out = {}
    for name, k in (('y', D1), ('y_4h', H4)):
        j = ends + k
        ok = j < n
        jj = np.where(ok, j, 0)
        v = np.where(ok, (adj_c[jj] - adj_c[ends]) / a[ends], np.nan)
        if len(bad):                                   # any unmeasured switch in (end, end + k] -> drop
            first_bad_after = np.searchsorted(bad, ends, side='right')
            nxt = np.where(first_bad_after < len(bad), bad[np.minimum(first_bad_after, len(bad) - 1)], n + 1)
            v = np.where(nxt <= ends + k, np.nan, v)
        out[name] = v
        if name == 'y':
            out['t_end_us'] = np.where(ok, ts_us[jj] + 60_000_000, -1)
    return out


def centre(dec_us, t_end_us, y, sess_idx):
    """Causal centring: y_c[i] = y[i] - mean(y[j] : t_end[j] <= dec[i], sess[j] >= sess[i] - CENTRE_SESS). Rows must be in decision order;
    t_end is then monotone (fixed-length windows), so both bounds are searchsorted prefixes."""
    order_ok = np.all(np.diff(dec_us) >= 0)
    assert order_ok, 'rows must be sorted by decision time'
    yy = np.where(np.isfinite(y), y, 0.0)
    cnt = np.concatenate([[0], np.cumsum(np.isfinite(y))])
    cs = np.concatenate([[0.0], np.cumsum(yy)])
    te = np.where(t_end_us > 0, t_end_us, np.iinfo(np.int64).max)
    te_mono = np.maximum.accumulate(te)
    hi = np.searchsorted(te_mono, dec_us, side='right')            # rows [0, hi) have windows ended by this decision
    lo = np.searchsorted(sess_idx, sess_idx - CENTRE_SESS, side='left')
    lo = np.minimum(lo, hi)
    n = cnt[hi] - cnt[lo]
    m = np.where(n > 0, (cs[hi] - cs[lo]) / np.maximum(n, 1), np.nan)
    enough = (sess_idx - sess_idx[np.minimum(lo, len(sess_idx) - 1)]) >= CENTRE_MIN_SESS
    return np.where(enough & (n > 0), y - m, np.nan)


def lean(pred, sess_idx):
    """s_lean = pred - mean(pred of earlier blocks in the previous LEAN_SESS sessions) (causal, current block excluded)."""
    p = np.where(np.isfinite(pred), pred, 0.0)
    cnt = np.concatenate([[0], np.cumsum(np.isfinite(pred))])
    cs = np.concatenate([[0.0], np.cumsum(p)])
    i = np.arange(len(pred))
    lo = np.searchsorted(sess_idx, sess_idx - LEAN_SESS, side='left')
    n = cnt[i] - cnt[lo]
    return np.where(n > 0, pred - (cs[i] - cs[lo]) / np.maximum(n, 1), np.nan)


# ---------------------------------------------------------------- gates
def _block_boot_p(daily, block=BLOCK_DAYS, n=10000, seed=7):
    d = np.asarray(daily, float)
    d = d[np.isfinite(d)]
    if len(d) < 2 * block:
        return float('nan')
    rng = np.random.default_rng(seed)
    k = int(np.ceil(len(d) / block))
    st = rng.integers(0, len(d) - block + 1, size=(n, k))
    idx = (st[:, :, None] + np.arange(block)).reshape(n, -1)[:, :len(d)]
    bm = (d - d.mean())[idx].mean(1)
    return float((np.sum(bm >= d.mean()) + 1) / (n + 1))


def daily_return(score, y_c, days):
    """Per trading day: mean over its blocks of sign(score) x y_c (a flat block, sign 0, counts as 0)."""
    ok = np.isfinite(y_c) & np.isfinite(score)
    r = pd.Series(np.sign(score[ok]) * y_c[ok]).groupby(np.asarray(days)[ok]).mean().sort_index()
    return r


def rank_ic_daily(s, y, days, cells):
    """The hour-cell rank IC and its per-day contributions (mean of the daily series = the IC); None, None when degenerate.
    Split out of rank_ic_cells 2026-12-04 (row 279 pools NQ + ES per day); rank_ic_cells' numbers are unchanged."""
    s, y = np.asarray(s, float), np.asarray(y, float)
    ok = np.isfinite(s) & np.isfinite(y)
    s_, y_, g_sess, g = s[ok], y[ok], np.asarray(days)[ok], np.asarray(cells)[ok]
    a = pd.Series(s_).groupby(g).rank(pct=True); b = pd.Series(y_).groupby(g).rank(pct=True)
    a = a - a.groupby(g).transform('mean'); b = b - b.groupby(g).transform('mean')
    xp = a * b
    den = np.sqrt((a * a).sum() * (b * b).sum())
    if not den > 0:
        return None, None
    return float(xp.sum() / den), (xp.groupby(g_sess).sum() / den * len(np.unique(g_sess))).sort_index()


def rank_ic_cells(s, y, days, cells, block=BLOCK_DAYS, n=10000, seed=7):
    """train_v2.rank_ic's statistic on plain arrays (ranks demeaned within cells; per-day contributions; one-sided moving-block p)."""
    ic, d = rank_ic_daily(s, y, days, cells)
    if ic is None:
        return 0.0, 1.0
    daily = d.to_numpy()
    rng = np.random.default_rng(seed)
    m = len(daily); k = int(np.ceil(m / block)); dc = daily - daily.mean()
    st = rng.integers(0, m - block + 1, size=(n, k)); idx = (st[:, :, None] + np.arange(block)).reshape(n, -1)[:, :m]
    bm = dc[idx].mean(1)
    return ic, float((np.sum(bm >= daily.mean()) + 1) / (n + 1))


def primary(score, y_c, days, cells, n=10000):
    """PRIMARY gates for one score: daily return > 0 at p < 0.10 AND hour-cell rank IC > 0 at p < 0.05."""
    r = daily_return(score, y_c, days)
    p_ret = _block_boot_p(r.to_numpy(), n=n)
    ic, p_ic = rank_ic_cells(score, y_c, days, cells, n=n)
    return dict(days=int(len(r)), mean_daily=float(r.mean()), p_ret=p_ret, ic=ic, p_ic=p_ic,
                ret_pass=bool(r.mean() > 0 and p_ret < 0.10), ic_pass=bool(ic > 0 and p_ic < 0.05),
                PASS=bool(r.mean() > 0 and p_ret < 0.10 and ic > 0 and p_ic < 0.05))


# ---------------------------------------------------------------- rule family (fixed signs, no fitting; prereg 4 ii)
R5_WINDOW_BLOCKS = 1438          # trailing 250 sessions x 5.75 blocks a session: R5's coil tercile reference (previous blocks only)


def rules(B):
    """R1 trend, R2 short-term reversal, R3 stretch, R4 structure, R5 coil break; each a sign per block (0 = no position)."""
    r = {}
    r['R1_trend'] = np.sign(B.htf_ret_20d.to_numpy(float))
    r['R2_reversal'] = -np.sign(B.htf_ret_5d.to_numpy(float))
    r['R3_stretch'] = -np.sign(B.htf_z_vwap20d.to_numpy(float))
    r['R4_structure'] = np.sign((B.htf_hh_hl - B.htf_lh_ll).to_numpy(float))
    rng_ = B.htf_range_5d_20d.astype(float)
    q = rng_.rolling(R5_WINDOW_BLOCKS, min_periods=R5_WINDOW_BLOCKS // 4).quantile(1 / 3).shift(1).to_numpy()
    coil = (rng_.to_numpy() <= q)
    r['R5_coil_break'] = np.where(np.isfinite(q), np.where(coil, np.sign(B.htf_ret_4h.to_numpy(float)), 0.0), np.nan)
    return r


SLOW_COLS = ['rebal_gap_20d', 'vrp_20d']     # added 2026-12-01 23:45 ET before any target was built (user's input ideas #2 / #3)


def _daily_adj_close(root):
    st = FB.load_stitched(root)
    c, _, _ = HTF.adjusted(st, HTF.roll_offsets(st))
    return pd.Series(c, index=st.index).groupby(st.trade_date.to_numpy()).last(), st.close.groupby(st.trade_date.to_numpy()).last()


def slow_extra(root):
    """Per trade date, values known BEFORE its session (prior session close): rebal_gap_20d = ES 20-session % return minus ZN 20-session %
    return (the stock-vs-bond gap that month-end pension rebalancing leans against); vrp_20d = implied vol (VXN for NQ, VIX for ES; prior
    close) minus the root's realised 20-session vol (annualised %, daily log returns of the roll-adjusted close)."""
    out = {}
    for r in ('ES', 'ZN'):
        adj, raw = _daily_adj_close(r)
        out[r] = (adj - adj.shift(20)) / raw.shift(20) * 100.0           # % move on the roll-adjusted series, scaled by the raw level then
    gap = (out['ES'] - out['ZN']).rename('rebal_gap_20d')
    adj, raw = _daily_adj_close(root)
    lr = np.log(raw / (raw - (adj - adj.shift(1))))                        # adjusted daily change as a log return on the raw level
    rv = (lr.rolling(20, min_periods=15).std() * np.sqrt(252) * 100.0)
    iv = pd.read_csv(os.path.join(FB.ROOT, 'scratch', 'iv', f'iv_daily_{"VXN" if root == "NQ" else "VIX"}.csv'), usecols=['trade_date', 'close'])
    iv = iv.set_index(pd.to_datetime(iv.trade_date)).close.astype(float).sort_index()
    D = pd.concat([gap, rv.rename('rv'), iv.rename('iv')], axis=1).sort_index()
    D['iv'] = D.iv.ffill()
    D['vrp_20d'] = D.iv - D.rv
    D = D.reindex(rv.index)                                                # the root's own trade dates, then shift one session
    return D[SLOW_COLS].shift(1)                                           # known before the session: the PRIOR session's values



def block_frame(st, offs, ends, extra=None):
    """Inputs at the block-end bars (outcome-free) + block metadata."""
    F = HTF.compute(st, offs).iloc[ends].reset_index(drop=True)
    bar_ts = st.index[ends]
    B = pd.DataFrame({'pos': ends, 'bar_ts': bar_ts, 'decision_ts': bar_ts + pd.Timedelta(minutes=1),
                      'trade_date': pd.DatetimeIndex(st.trade_date.to_numpy()[ends]), 'contract': st.contract.to_numpy()[ends],
                      'adr20': st.adr20.to_numpy(float)[ends]})
    B['et_hour'] = B.decision_ts.dt.tz_convert(ET).dt.hour.astype(int)
    B = pd.concat([B, F.astype('float32')], axis=1)
    if extra:                                          # extra = the root name for real data; None for the synthetic check
        B = pd.concat([B, FB.f_levels(st)[LEVEL_COLS].iloc[ends].reset_index(drop=True).astype('float32'),
                       FB.f_volatility(st)[VOL_COLS].iloc[ends].reset_index(drop=True).astype('float32')], axis=1)
        B = B.join(FB.f_vix_daily(B.trade_date).astype('float32'), on='trade_date')
        import features_v3_fix as FX
        B = pd.concat([B, FX.f_cot_v3(B[['decision_ts', 'trade_date']]).reset_index(drop=True).astype('float32')], axis=1)
        B = B.join(slow_extra(extra).astype('float32'), on='trade_date')
    sess = np.array(sorted(B.trade_date.unique()))
    B['sess_idx'] = np.searchsorted(sess, B.trade_date.to_numpy())
    return B


def input_columns(B):
    meta = {'pos', 'bar_ts', 'decision_ts', 'trade_date', 'contract', 'adr20', 'et_hour', 'sess_idx'}
    return [c for c in B.columns if c not in meta]


def build(root):
    st = FB.load_stitched(root)
    offs = HTF.roll_offsets(st)
    ends = block_ends(st)
    B = block_frame(st, offs, ends, extra=root)
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, f'blocks_{root}.parquet')
    assert not os.path.islink(p)
    B.to_parquet(p, index=False)
    per = B.groupby('trade_date').size()
    print(root, 'blocks', len(B), '| sessions', B.trade_date.nunique(), '| blocks/session median %.2f' % per.median(),
          '| blocks per ET hour min/max', B.et_hour.value_counts().min(), B.et_hour.value_counts().max(),
          '| inputs', len(input_columns(B)), '| most missing', B[input_columns(B)].isna().mean().sort_values().tail(5).round(3).to_dict(), flush=True)


def _targets_frame(st, offs, B):
    ends = B.pos.to_numpy()
    assert (st.index[ends] + pd.Timedelta(minutes=1) == pd.DatetimeIndex(B.decision_ts)).all(), 'block grid drifted from the stitched bars'
    T = targets_at(st, ends, offs)
    dec_us = pd.DatetimeIndex(B.decision_ts).as_unit('us').asi8
    Y = pd.DataFrame({'decision_ts': B.decision_ts.to_numpy(), 'y': T['y'], 'y_4h': T['y_4h'], 't_end_us': T['t_end_us']})
    Y['y_c'] = centre(dec_us, T['t_end_us'], T['y'], B.sess_idx.to_numpy())
    Y['y_late'] = targets_at(st, np.minimum(ends + 1, len(st) - 1), offs)['y']        # entry one bar later (reported, section 8 D)
    return Y


def targets(root):
    """NQ only (section 8 A): ES targets are built ONLY inside look('ES'), after its look is logged."""
    if root != 'NQ':
        sys.exit('--targets runs on NQ only; ES targets are built inside the ES look')
    sys.path.insert(0, os.path.join(HERE, 'next_tests'))
    import common as NC
    look = NC.log_look('htf_direction', f'{root} next-day / next-4h move targets built (no statistic)', 'build', tests=0,
                       extra={'family': FAMILY, 'prereg': PREREG})
    st = FB.load_stitched(root)
    offs = HTF.roll_offsets(st)
    B = pd.read_parquet(os.path.join(OUT, f'blocks_{root}.parquet'), columns=['pos', 'decision_ts', 'trade_date', 'sess_idx'])
    Y = _targets_frame(st, offs, B)
    p = os.path.join(OUT, f'targets_{root}.parquet')
    assert not os.path.islink(p)
    Y.to_parquet(p, index=False)
    print(root, 'look', look, '| targets', int(np.isfinite(Y.y).sum()), 'of', len(Y), '| centred', int(np.isfinite(Y.y_c).sum()), flush=True)


FROZEN = os.path.join(OUT, 'feature_list_frozen.json')


def freeze_inputs():
    """Section 8 B: the 55 input names, in order, from blocks_NQ; both roots must match exactly."""
    cols = {r: input_columns(pd.read_parquet(os.path.join(OUT, f'blocks_{r}.parquet'))) for r in ('NQ', 'ES')}
    assert cols['NQ'] == cols['ES'] and len(cols['NQ']) == 55, (len(cols['NQ']), len(cols['ES']))
    if os.path.exists(FROZEN):
        assert json.load(open(FROZEN))['columns'] == cols['NQ'], 'frozen list differs'
        print('frozen list already written; matches both roots'); return
    json.dump(dict(columns=cols['NQ'], prereg=PREREG, frozen_at=pd.Timestamp.now(tz=ET).isoformat()), open(FROZEN, 'w'), indent=1)
    print('wrote', FROZEN, len(cols['NQ']), 'inputs')


# ---------------------------------------------------------------- synthetic random-walk check (prereg 5; Opus B-M1)
def synthetic_st(seed, n_sess, mu_day, sd_day=0.59):
    """A one-contract minute random walk in ADR20 units (adr20 = 1): 1,380 bars per weekday session from 18:00 ET (prior day) to 17:00 ET."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range('2012-01-02', periods=n_sess)
    starts = pd.DatetimeIndex([d - pd.Timedelta(hours=6) for d in days]).tz_localize(ET)
    idx = pd.DatetimeIndex((starts.as_unit('ns').asi8[:, None] + np.arange(D1)[None, :] * 60_000_000_000).ravel()).tz_localize('UTC')
    n = len(idx)
    step = rng.normal(mu_day / D1, sd_day / np.sqrt(D1), n)
    c = 100.0 + np.cumsum(step)
    w = np.abs(rng.normal(0, sd_day / np.sqrt(D1), n))
    return pd.DataFrame({'close': c, 'high': c + w, 'low': c - w, 'volume': 1.0, 'ask_volume': 0.5, 'bid_volume': 0.5, 'contract': 'SYN',
                         'adr20': 1.0, 'trade_date': np.repeat(days.to_numpy(), D1)}, index=idx)


def rw_case(seed, mu_day, n_sess=2100, warm=350, n_boot=2000):
    st = synthetic_st(seed, n_sess, mu_day)
    ends = block_ends(st)
    B = block_frame(st, None, ends, extra=None)
    T = targets_at(st, ends, None)
    yc = centre(pd.DatetimeIndex(B.decision_ts).as_unit('us').asi8, T['t_end_us'], T['y'], B.sess_idx.to_numpy())
    te = (B.sess_idx >= warm).to_numpy()
    rng = np.random.default_rng(seed + 10_000)
    scores = {'always_long': np.ones(len(B)), 'long65_noise': np.where(rng.random(len(B)) < 0.65, 1.0, -1.0),
              'noise': rng.normal(size=len(B)), **rules(B)}
    days, cells = B.trade_date.to_numpy()[te], B.et_hour.to_numpy()[te]
    return {k: primary(np.asarray(v, float)[te], yc[te], days, cells, n=n_boot) for k, v in scores.items()}


def rwcheck(seeds=20):
    os.makedirs(OUT, exist_ok=True)
    res = {}
    for mu in (0.0, 0.032):
        rows = []
        for s in range(seeds):
            r = rw_case(1000 + s, mu)
            rows.append(r)
            print(f'  mu {mu} seed {s}: ' + ', '.join(f'{k} {"P" if v["PASS"] else "-"}{"r" if v["ret_pass"] else ""}{"i" if v["ic_pass"] else ""}'
                                                    for k, v in r.items()), flush=True)
        names = rows[0].keys()
        res[str(mu)] = {k: dict(PASS=float(np.mean([r[k]['PASS'] for r in rows])), ret_pass=float(np.mean([r[k]['ret_pass'] for r in rows])),
                                ic_pass=float(np.mean([r[k]['ic_pass'] for r in rows])),
                                mean_daily=float(np.mean([r[k]['mean_daily'] for r in rows]))) for k in names}
    res['ACCEPT'] = bool(all(v['PASS'] <= 0.10 for mu in ('0.0', '0.032') for v in res[mu].values()))
    res.update(seeds=seeds, prereg=PREREG, rule='PRIMARY false-pass rate <= 10 % for every null score at drift 0 and +0.032 ADR20/day')
    json.dump(res, open(os.path.join(OUT, 'rwcheck.json'), 'w'), indent=1)
    print(json.dumps({mu: {k: v['PASS'] for k, v in res[mu].items()} for mu in ('0.0', '0.032')}), '| ACCEPT', res['ACCEPT'])


# ---------------------------------------------------------------- model (prereg 4 i) + DRY (prereg 5)
LGB_HTF = dict(objective='regression', n_estimators=100, num_leaves=7, min_child_samples=400, reg_lambda=25.0, learning_rate=0.03,
               colsample_bytree=0.7, subsample=0.7, subsample_freq=1, random_state=20261201, verbose=-1, n_jobs=6)
# Deviation to state in the prereg check: LightGBM has no per-day bagging; rows are bagged (0.7) and weighted 1 / (blocks that day), which
# makes each day count once (the overlap correction) while the bagging stays row level.


def load_xy(root):
    B = pd.read_parquet(os.path.join(OUT, f'blocks_{root}.parquet'))
    Y = pd.read_parquet(os.path.join(OUT, f'targets_{root}.parquet'))
    assert (pd.DatetimeIndex(B.decision_ts) == pd.DatetimeIndex(Y.decision_ts)).all(), 'blocks / targets misaligned'
    return B, Y


def walk_forward(B, y, t_end_us, kind='lgb'):
    """Out-of-sample predictions per Dec 14 fold (train_v2.folds), plus the same fold model on the previous LEAN_SESS sessions (warm frame for
    s_lean). Purge: training blocks whose target ends at or after the fold start's open; one-session embargo."""
    import lightgbm as lgb
    import train_v2 as V2
    cols = input_columns(B)
    sess = np.array(sorted(B.trade_date.unique()))
    w = 1.0 / B.groupby('trade_date').trade_date.transform('size').to_numpy(float)
    parts = []
    for name, s0, e0 in V2.folds():
        i_s = int(np.searchsorted(sess, np.datetime64(s0), side='left'))
        if i_s == 0:
            continue
        emb = sess[i_s - 1]
        s_us = int(pd.Timestamp(s0).tz_localize('America/New_York').tz_convert('UTC').value // 1000) - 6 * 3600 * 1_000_000
        tr = ((B.trade_date < emb).to_numpy() & (t_end_us > 0) & (t_end_us < s_us) & np.isfinite(y))
        te = ((B.trade_date >= s0) & (B.trade_date <= e0)).to_numpy()
        warm = ((B.trade_date >= sess[max(0, i_s - 1 - LEAN_SESS)]) & (B.trade_date < s0)).to_numpy()
        if not te.any():
            continue
        Q = B.loc[te | warm, ['decision_ts', 'trade_date', 'et_hour', 'sess_idx']].copy()
        if kind == 'lgb':
            m = lgb.LGBMRegressor(**LGB_HTF).fit(B.loc[tr, cols], y[tr], sample_weight=w[tr])
            Q['pred'] = m.predict(B.loc[te | warm, cols])
        else:                                          # ridge comparator (section 8 D): standardised on training rows, NaN -> training median
            from sklearn.linear_model import Ridge
            Xt = B.loc[tr, cols].astype(float); med = Xt.median(); mu = Xt.fillna(med).mean(); sd = Xt.fillna(med).std().replace(0, 1.0)
            z = lambda X: ((X.astype(float).fillna(med) - mu) / sd).fillna(0.0).to_numpy()
            m = Ridge(alpha=2000.0).fit(z(Xt), y[tr], sample_weight=w[tr])
            Q['pred'] = m.predict(z(B.loc[te | warm, cols]))
        Q['s_lean'] = lean(Q.pred.to_numpy(), Q.sess_idx.to_numpy())
        Q['fold'], Q['is_test'] = name, te[te | warm]
        Q['row'] = np.flatnonzero(te | warm)
        parts.append(Q[Q.is_test])
    return pd.concat(parts, ignore_index=True)


def score_primary(P, y_c, n=10000):
    yc = y_c[P.row.to_numpy()]
    return primary(P.s_lean.to_numpy(float), yc, P.trade_date.to_numpy(), P.et_hour.to_numpy(), n=n)


def shuffle_days(B, Y, seed):
    """Move 20-trading-day chunks of (y, y_c, t_end) together: chunks of the session sequence are permuted; block k of day d takes the
    target of block min(k, n - 1) of the mapped day."""
    rng = np.random.default_rng(seed)
    sess = np.array(sorted(B.trade_date.unique()))
    chunks = [sess[i:i + BLOCK_DAYS] for i in range(0, len(sess), BLOCK_DAYS)]
    perm = rng.permutation(len(chunks))
    src = np.concatenate([chunks[j] for j in perm])          # same length as sess: day i takes source day src[i]
    td = pd.DatetimeIndex(B.trade_date)
    src_day = pd.Series(pd.DatetimeIndex(src), index=pd.DatetimeIndex(sess)).reindex(td).to_numpy()
    ordinal = B.groupby('trade_date').cumcount().to_numpy()
    first = B.reset_index(drop=True).reset_index().groupby('trade_date')['index'].agg(['first', 'size'])
    f0 = first.reindex(pd.DatetimeIndex(src_day))
    rows = f0['first'].to_numpy() + np.minimum(ordinal, f0['size'].to_numpy() - 1)
    return Y.y.to_numpy()[rows]


def plant(B, base_y, size, on):
    z = (B.htf_ret_5d - 0.25 * B.htf_ret_20d) if on == 'orth' else B.htf_z_vwap20d
    return base_y + size * np.sign(z.to_numpy(float))


def dry(root, rnd=1):
    sys.path.insert(0, os.path.join(HERE, 'next_tests'))
    import common as NC
    B, Y = load_xy(root)
    look = NC.log_look('htf_direction', f'DRY round {rnd} on {root} (shuffled / planted targets only)', 'dry', tests=0,
                       extra={'family': FAMILY, 'prereg': PREREG})
    dec_us = pd.DatetimeIndex(B.decision_ts).as_unit('us').asi8
    te_us, sx = Y.t_end_us.to_numpy(), B.sess_idx.to_numpy()
    res = dict(look=look, root=root, round=rnd, shuffles=[], plants={})

    def run(y):
        yc = centre(dec_us, te_us, y, sx)
        P = walk_forward(B, y, te_us)
        return P, yc
    for s in range(10):
        y = shuffle_days(B, Y, 500 + s)
        P, yc = run(y)
        r = score_primary(P, yc, n=2000); r['seed'] = 500 + s
        res['shuffles'].append(r); print('  shuffle', s, r['PASS'], round(r['ic'], 4), round(r['p_ic'], 3), round(r['p_ret'], 3), flush=True)
    for size, on, gate in ((0.10, 'orth', 'PRIMARY'), (0.08, 'orth', 'PRIMARY'), (0.05, 'orth', 'PRIMARY'), (0.10, 'vwap', 'ic')):
        key = f'{on}_{size:.2f}'; res['plants'][key] = []
        for s in range(5):
            y = plant(B, shuffle_days(B, Y, 600 + s), size, on)
            P, yc = run(y)
            r = score_primary(P, yc, n=2000); r['seed'] = 600 + s; r['judged_on'] = gate
            r['pass_judged'] = r['PASS'] if gate == 'PRIMARY' else r['ic_pass']
            res['plants'][key].append(r); print('  plant', key, s, r['pass_judged'], round(r['ic'], 4), round(r['mean_daily'], 4), flush=True)
    n_sh = sum(r['PASS'] for r in res['shuffles'])
    n_pl = sum(r['pass_judged'] for r in res['plants']['orth_0.10'])
    mde = next((k for k in ('orth_0.05', 'orth_0.08', 'orth_0.10') if sum(r['pass_judged'] for r in res['plants'][k]) >= 4), None)
    res.update(shuffle_passes=int(n_sh), plant_passes_010=int(n_pl), MDE=mde, ACCEPT=bool(n_sh <= 2 and n_pl >= 4),
               rule='<= 2 of 10 shuffles pass the PRIMARY and >= 4 of 5 +0.10 orthogonal plants pass it')
    p = os.path.join(OUT, f'dry_{root}_round{rnd}.json')
    json.dump(res, open(p, 'w'), indent=1, default=float)
    print('DRY', root, 'round', rnd, '| shuffles passing', n_sh, '/ 10 | +0.10 plants passing', n_pl, '/ 5 | MDE', mde, '| ACCEPT', res['ACCEPT'])


# ---------------------------------------------------------------- the look (prereg 5): ES = EXPLORE (tests 1 + 5 family); NQ = description
def _by(daily, key):
    return {str(k): dict(days=int(len(g)), mean=float(g.mean()), p=_block_boot_p(g.to_numpy(), n=2000)) for k, g in daily.groupby(key)}


def tradable(P, Y, B, root):
    """Report only: one position a day at the day's FIRST block, side sign(s_lean), held 1,380 traded bars; points = y x ADR20.
    Costs per round trip: REALISTIC 1 tick each side, STRESS 2 ticks each side, plus commission (MNQ $2; ES shown in MES-equivalent $)."""
    tick, usd_pt, comm = (0.25, 2.0, 2.0) if root == 'NQ' else (0.25, 5.0, 2.0)
    first = P.sort_values('decision_ts').groupby('trade_date').head(1)
    r = first.row.to_numpy()
    pts = np.sign(first.s_lean.to_numpy()) * Y.y.to_numpy()[r] * B.adr20.to_numpy()[r]
    ok = np.isfinite(pts)
    out = {}
    for band, k in (('REALISTIC', 1), ('STRESS', 2)):
        usd = (pts[ok] - 2 * k * tick) * usd_pt - comm
        out[band] = dict(days=int(ok.sum()), mean_usd=float(usd.mean()), total_usd=float(usd.sum()))
    return out


def _latest_dry():
    import glob, re
    fs = sorted(glob.glob(os.path.join(OUT, 'dry_NQ_round*.json')), key=lambda f: int(re.findall(r'round(\d+)', f)[0]))
    return json.load(open(fs[-1])) if fs else {}


def _slope_p(daily, n=2000, seed=7):
    """Decay check: OLS slope of the daily series on time (years); one-sided p for slope < 0 from a 20-day moving-block bootstrap of the
    de-trended residuals added back to the fitted line under slope 0."""
    d = daily.dropna()
    t = (pd.DatetimeIndex(d.index) - pd.DatetimeIndex(d.index)[0]).days.to_numpy() / 365.25
    v = d.to_numpy(); X = np.column_stack([np.ones(len(t)), t]); b = np.linalg.lstsq(X, v, rcond=None)[0]
    res = v - X @ b
    rng = np.random.default_rng(seed); k = int(np.ceil(len(v) / BLOCK_DAYS)); out = []
    for _ in range(n):
        st = rng.integers(0, len(v) - BLOCK_DAYS + 1, k); idx = (st[:, None] + np.arange(BLOCK_DAYS)).ravel()[:len(v)]
        out.append(np.linalg.lstsq(X, b[0] + res[idx], rcond=None)[0][1])
    return dict(slope_per_year=float(b[1]), p_decay=float((np.sum(np.array(out) <= b[1]) + 1) / (n + 1)))


def look(root):
    """ES: EXPLORE, tests 7 (two PRIMARY gates + five family rules; section 8 C). NQ: description. Section 8 A order: (re)build inputs and run
    the grid + frozen-input asserts BEFORE the look is logged; ES targets are built after, from the same stitched frame."""
    import re
    sys.path.insert(0, os.path.join(HERE, 'next_tests'))
    import common as NC
    frozen = json.load(open(FROZEN))['columns']
    if root == 'ES':
        if not (_latest_dry().get('ACCEPT') and json.load(open(os.path.join(OUT, 'rwcheck.json'))).get('ACCEPT')):
            sys.exit('the ES look needs an ACCEPTED random-walk check and the latest NQ DRY round ACCEPTED')
        if not re.search(r'^Status: FROZEN', open(os.path.join(FB.ROOT, PREREG)).read(), re.M):
            sys.exit('the ES look needs the prereg status line to start with "Status: FROZEN"')
        if os.path.exists(os.path.join(OUT, 'look_ES.json')) or os.path.exists(os.path.join(OUT, 'targets_ES.parquet')):
            sys.exit('the ES look was already spent (look_ES.json or targets_ES.parquet exists)')
    st = FB.load_stitched(root)
    offs = HTF.roll_offsets(st)
    if root == 'ES':
        B = block_frame(st, offs, block_ends(st), extra=root)
        pb = os.path.join(OUT, 'blocks_ES.parquet'); assert not os.path.islink(pb); B.to_parquet(pb, index=False)
    else:
        B = pd.read_parquet(os.path.join(OUT, 'blocks_NQ.parquet'))
    assert input_columns(B) == frozen, 'inputs differ from feature_list_frozen.json'
    assert (st.index[B.pos.to_numpy()] + pd.Timedelta(minutes=1) == pd.DatetimeIndex(B.decision_ts)).all(), 'block grid drifted'
    lk = NC.log_look('htf_direction', f'{root} {"ES look (EXPLORE): 2 PRIMARY gates + rule family R1-R5" if root == "ES" else "NQ description (spent)"}',
                     'look', tests=(7 if root == 'ES' else 0), extra={'family': FAMILY, 'prereg': PREREG})
    Y = _targets_frame(st, offs, B)
    if root == 'ES':
        pt = os.path.join(OUT, 'targets_ES.parquet'); assert not os.path.islink(pt); Y.to_parquet(pt, index=False)
    y, yc, te_us = Y.y.to_numpy(), Y.y_c.to_numpy(), Y.t_end_us.to_numpy()
    P = walk_forward(B, y, te_us)
    r = P.row.to_numpy()
    days, cells = P.trade_date.to_numpy(), P.et_hour.to_numpy()
    sl = P.s_lean.to_numpy()
    res = dict(look=lk, root=root, prereg=PREREG, blocks=int(len(P)), PRIMARY=primary(sl, yc[r], days, cells))
    R = rules(B)
    fam = {k: primary(np.asarray(v, float)[r], yc[r], days, cells) for k, v in R.items()}
    hl = NC.holm({k: (fam[k]['p_ret'] if fam[k]['mean_daily'] > 0 else 1.0) for k in R}, alpha=0.10)   # one-sided: daily return > 0
    res['FAMILY'] = {k: dict(**fam[k], p_holm=float(hl[k][1]), holm_reject=bool(hl[k][2])) for k in R}
    # ---- reported only (sections 5 and 8 D)
    dm = daily_return(sl, yc[r], days)
    rep = dict(always_long=float(daily_return(np.ones(len(r)), yc[r], days).mean()),
               raw_y=primary(sl, y[r], days, cells, n=2000), long_share=float((P.s_lean > 0).mean()),
               y_4h_ic=rank_ic_cells(sl, Y.y_4h.to_numpy()[r], days, cells, n=2000))
    for k in ('R1_trend', 'R2_reversal'):
        dr = daily_return(np.asarray(R[k], float)[r], yc[r], days)
        j = pd.concat([dm.rename('m'), dr.rename('b')], axis=1).dropna()
        rep[f'model_minus_{k}'] = dict(mean=float((j.m - j.b).mean()), p=_block_boot_p((j.m - j.b).to_numpy(), n=2000))
    Pr = walk_forward(B, y, te_us, kind='ridge')
    rep['ridge'] = primary(Pr.s_lean.to_numpy(), yc[Pr.row.to_numpy()], Pr.trade_date.to_numpy(), Pr.et_hour.to_numpy(), n=2000)
    dd = pd.DatetimeIndex(dm.index)
    rep['by_year'] = _by(dm, dd.year)
    rep['halves'] = _by(dm, np.where(dd < pd.Timestamp('2023-01-01'), '2020_2022', '2023_2026'))
    rep['weekday'] = _by(dm, dd.dayofweek)
    rep['month'] = _by(dm, dd.month)
    vday = B.groupby('trade_date').vix.first()
    cuts = np.nanquantile(vday[vday.index < pd.Timestamp('2019-12-14')].to_numpy(float), [1 / 3, 2 / 3])        # pre-test years (8 D)
    rep['vix_tercile_cuts_pretest'] = [float(c) for c in cuts]
    rep['vix_tercile'] = _by(dm, np.digitize(vday.reindex(dd).to_numpy(float), cuts).astype(str))
    rep['by_fold'] = {f: dict(mean=float(daily_return(g.s_lean.to_numpy(), yc[g.row.to_numpy()], g.trade_date.to_numpy()).mean()),
                              ic=rank_ic_cells(g.s_lean, yc[g.row.to_numpy()], g.trade_date.to_numpy(), g.et_hour.to_numpy(), n=500)[0])
                      for f, g in P.groupby('fold')}
    rep['decay'] = _slope_p(dm)
    fsi = P.groupby('fold').trade_date.rank(method='dense').to_numpy()
    rep['fold_session_1_60_vs_61plus'] = {lab: float(daily_return(sl[m_], yc[r][m_], days[m_]).mean()) for lab, m_ in (('1_60', fsi <= 60), ('61plus', fsi > 60))}
    trail = y[r] - yc[r]                                                    # the centring term
    ok = np.isfinite(yc[r]) & np.isfinite(sl)
    rep['centring_decomposition'] = dict(
        sign_x_raw_y=float(pd.Series(np.sign(sl[ok]) * y[r][ok]).groupby(days[ok]).mean().mean()),
        minus_sign_x_trailing_mean=float(pd.Series(-np.sign(sl[ok]) * trail[ok]).groupby(days[ok]).mean().mean()))
    yc_late = Y.y_late.to_numpy()[r] - trail
    rep['entry_one_bar_later'] = primary(sl, yc_late, days, cells, n=2000)
    rin = dict(htf_ret_20d=B.htf_ret_20d, htf_ret_5d=B.htf_ret_5d, htf_z_vwap20d=B.htf_z_vwap20d, structure=B.htf_hh_hl - B.htf_lh_ll, htf_ret_4h=B.htf_ret_4h)
    rep['rank_corr_s_lean_vs_rule_inputs'] = {k: float(pd.Series(sl).corr(pd.Series(v.to_numpy(float)[r]), method='spearman')) for k, v in rin.items()}
    rep['tradable_one_position_a_day'] = tradable(P, Y, B, root)
    res['reported'] = rep
    res['PASS'] = bool(res['PRIMARY']['PASS'])
    P.assign(y_c=yc[r]).to_parquet(os.path.join(OUT, f'preds_{root}.parquet'), index=False)
    p = os.path.join(OUT, f'look_{root}.json')
    assert not os.path.islink(p)
    json.dump(res, open(p, 'w'), indent=1, default=float)
    print(json.dumps(dict(look=lk, root=root, PRIMARY=res['PRIMARY'], FAMILY={k: (round(v['mean_daily'], 4), round(v['p_ret'], 4), v['holm_reject']) for k, v in res['FAMILY'].items()}), default=float))


# ---------------------------------------------------------------- selftest
def selftest():
    import train_v2 as V2
    rng = np.random.default_rng(3)
    n = 4000
    days = pd.bdate_range('2020-01-01', periods=400)
    dts = pd.DatetimeIndex(np.repeat(days, 10)) + pd.to_timedelta(np.tile(np.arange(10), 400) * 2, unit='h')
    dts = dts.tz_localize('UTC')
    P = pd.DataFrame({'eid': np.arange(n), 's': rng.normal(size=n), 'trade_date': np.repeat(days, 10), 'decision_ts': dts})
    L = pd.DataFrame({'eid': np.arange(n), 'band': 'STRESS', 'side': 1, 'R_gross': rng.normal(size=n) + 0.05 * P.s})
    cells = V2.cells_hour(P)
    a = V2.rank_ic(P, L, cells, n=2000, block=5, seed=11)
    b = rank_ic_cells(P.s, L.R_gross, P.trade_date.to_numpy(), cells, block=5, n=2000, seed=11)
    assert abs(a[0] - b[0]) < 1e-12 and abs(a[1] - b[1]) < 1e-12, (a, b)
    # centring is causal: changing y of a block whose window ends after decision i must not change y_c[i]
    dec = np.arange(100, dtype=np.int64) * 10
    tend = dec + 35
    y = rng.normal(size=100)
    sess = np.arange(100) // 1 + 0
    yc = centre(dec, tend, y, sess)
    y2 = y.copy(); y2[60] += 100.0                     # block 60's window ends at 635 > dec[60..62]; it may enter y_c only from row 64
    yc2 = centre(dec, tend, y2, sess)
    changed = np.flatnonzero(np.abs(np.nan_to_num(yc2 - yc)) > 1e-9)
    assert changed.min() == 60 and np.all((changed == 60) | (dec[changed] >= tend[60])), changed
    print('selftest OK (rank IC parity with train_v2.rank_ic; centring causal)')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--build'); ap.add_argument('--targets'); ap.add_argument('--rwcheck', action='store_true')
    ap.add_argument('--seeds', type=int, default=20); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--dry'); ap.add_argument('--round', type=int, default=1); ap.add_argument('--look'); ap.add_argument('--freeze', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        selftest()
    if a.build:
        build(a.build)
    if a.targets:
        targets(a.targets)
    if a.rwcheck:
        rwcheck(a.seeds)
    if a.dry:
        if a.dry != 'NQ':
            sys.exit('--dry runs on NQ only (section 8 A)')
        if not json.load(open(os.path.join(OUT, 'rwcheck.json'))).get('ACCEPT'):
            sys.exit('DRY needs an ACCEPTED random-walk check first')
        dry(a.dry, a.round)
    if a.freeze:
        freeze_inputs()
    if a.look:
        look(a.look)
