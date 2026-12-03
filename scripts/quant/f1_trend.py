"""F1 trend (time-series momentum) rule + scoring for docs/F1_TREND_PREREG_20261203.md (quant toolkit step 4, register row 261).
Library only until the prereg is FROZEN: there is deliberately no main() that reads the panel. At the freeze a runner is added that
logs the look first (hr-023), loads markets via panel.load() and calls these functions. Synthetic checks: scripts/quant/test_f1_trend.py.
Revised 2026-12-03 ~11:50 ET after J214 (Hydrogen High, Claude-audited): demean is DIAGNOSTIC only (biased: noise SR -0.27, confirmed),
primary gate PSR (n_trials 1) with DSR reported, ret_break / missing-mark handling, NaN-masked overrides, NET placebo with sleeve
re-normalization, 2-of-3 windows, second futility stop, L=5 out of the primary ensemble, per-sleeve day-weighted transition matrix.

Input per market: a frame indexed by trade_date (sorted; ONE window only) with px_ratio, ret, mark, roll, ret_break (panel daily columns;
panel.py forward-fills px_ratio across missing marks; ret is NaN on ret_break rows).
Rule: s_L = sign(log px_ratio(t) - log px_ratio(t-L rows)), inside the window only; ensemble = mean of available s_L over PRIMARY_LOOKBACKS;
raw weight = ensemble x sleeve target / annualized EWMA sigma (com 60, >= 60 returns), capped at LEV_CAP notional; on a row with no mark
the weight is HELD (no trade possible). Equities (NQ / ES / RTY) are ONE sleeve: each member's raw weight / members available that day.
Each sleeve targets TARGET / sqrt(3). Net return of the weight held from mark t-1 to mark t: w(t-1) x ret(t) - |w(t) - w(t-1)| x c(t) -
(roll at t) |w(t-1)| x 2 c(t-1); c = PERSONAL side cost (fee / 2 + slip ticks x tick x $/pt) / (mark x $/pt) of the micro. A held row
whose ret is NaN is UNPRICED: net NaN (excluded from scoring, counted)."""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import evaluate as E  # noqa: E402
import validate as V  # noqa: E402

PRIMARY_LOOKBACKS = (20, 60, 120, 250)          # MOP 2012: 1-12 months (J214 edit 7: L=5 only as a secondary cell)
ALL_LOOKBACKS = (5, 20, 60, 120, 250)
SLEEVES = {'EQUITIES': ('NQ', 'ES', 'RTY'), 'ZN': ('ZN',), '6E': ('6E',)}
TARGET, LEV_CAP, SIGMA_COM, SIGMA_MIN = 0.10, 3.0, 60, 60
YEAR = 252
DEMEAN_MIN = 250


def lookback_signals(px_ratio, lookbacks=ALL_LOOKBACKS):
    """Columns s_<L>: sign of the L-row log change of px_ratio (NaN until L earlier rows exist in this window)."""
    lp = np.log(px_ratio.astype(float))
    return pd.DataFrame({f's_{L}': np.sign(lp - lp.shift(L)) for L in lookbacks}, index=px_ratio.index)


def ex_ante_sigma(ret):
    """Annualized EWMA sigma of daily ret using rows up to and including t (ret(t) is known at mark t); NaN until SIGMA_MIN returns."""
    r = ret.astype(float)
    sd = r.ewm(com=SIGMA_COM, min_periods=SIGMA_MIN, ignore_na=True).std()
    return sd.where(r.notna().cumsum() >= SIGMA_MIN) * np.sqrt(YEAR)


def raw_weight(df, which='ensemble', sigma_mode='ewma'):
    """Un-split weight of one market (before dividing among sleeve members) and its availability mask.
    which = 'ensemble' (PRIMARY_LOOKBACKS) or one lookback L (int). sigma_mode 'first' = the sign-only SENSITIVITY: a constant scale from
    the first available EWMA sigma in the window (causal), no daily volatility scaling."""
    sig = lookback_signals(df['px_ratio'], ALL_LOOKBACKS)
    if which == 'ensemble':
        s = sig[[f's_{L}' for L in PRIMARY_LOOKBACKS]].mean(axis=1, skipna=True)
    else:
        s = sig[f's_{which}']
    sigma = ex_ante_sigma(df['ret'])
    if sigma_mode == 'first':
        first = sigma.dropna()
        sigma = sigma.notna().map({True: first.iloc[0] if len(first) else np.nan, False: np.nan})
    avail = sigma.notna() & df['px_ratio'].notna()
    w = (s.fillna(0.0) * (TARGET / np.sqrt(len(SLEEVES))) / sigma).clip(-LEV_CAP, LEV_CAP)
    w = w.where(df['mark'].notna()).ffill().fillna(0.0)          # no mark today: hold yesterday's weight
    return w.where(avail, 0.0), avail


def cost_per_unit(df, root, slip_ticks=1.0):
    usd, tick, fee = E.instrument(root, 'PERSONAL')
    return ((fee / 2.0 + slip_ticks * tick * usd) / (df['mark'].astype(float) * usd)).ffill()


def market_net(df, w, root, slip_ticks=1.0, lag=0):
    """Daily net return of one market (indexed by trade_date). lag=1 executes one day later (sensitivity).
    Returns frame: gross, cost, net (NaN when held with no return), w, unpriced."""
    w = w.shift(lag).fillna(0.0) if lag else w
    c = cost_per_unit(df, root, slip_ticks)
    held = w.shift(1).fillna(0.0)
    r = df['ret'].astype(float)
    unpriced = (held != 0) & r.isna()
    gross = (held * r).fillna(0.0)
    roll = df['roll'].fillna(False).astype(bool) & (held != 0)
    cost = ((w - held).abs() * c).fillna(0.0) + np.nan_to_num(np.where(roll, held.abs() * 2.0 * c.shift(1), 0.0))
    net = (gross - cost).where(~unpriced)
    return pd.DataFrame({'gross': gross, 'cost': cost, 'net': net, 'w': w, 'unpriced': unpriced})


def split_weights(markets, which='ensemble', sigma_mode='ewma'):
    """{root: final weight}: equity members divide their raw weight by the members available that day."""
    out = {}
    for sleeve, members in SLEEVES.items():
        have = [m for m in members if m in markets]
        if not have:
            continue
        rw = {m: raw_weight(markets[m], which, sigma_mode) for m in have}
        idx = sorted(set().union(*[markets[m].index for m in have]))
        n_av = sum(rw[m][1].reindex(idx, fill_value=False).astype(int) for m in have)
        for m in have:
            out[m] = (rw[m][0] / n_av.reindex(markets[m].index).clip(lower=1)).fillna(0.0)
    return out


def build(markets, which='ensemble', slip_ticks=1.0, lag=0, returns_override=None, sigma_mode='ewma'):
    """markets: {root: frame} for ONE window. Returns (per-market nets {root: frame}, portfolio daily net Series on the union of dates;
    a day is NaN only if every held market is unpriced). returns_override: {root: Series} replacing `ret` for SCORING only (the
    diagnostic demeaned control); weights stay those of the real returns; NaN override rows are unpriced, never 0 - cost (J214 edit 4)."""
    weights = split_weights(markets, which, sigma_mode)
    nets = {}
    for m, w in weights.items():
        df = markets[m] if returns_override is None else markets[m].assign(ret=returns_override[m])
        nets[m] = market_net(df, w, m, slip_ticks, lag)
        if returns_override is not None:                         # no override value = not scored, even when flat
            nets[m]['net'] = nets[m]['net'].where(returns_override[m].reindex(nets[m].index).notna())
    port = pd.concat({m: f['net'] for m, f in nets.items()}, axis=1).sort_index().sum(axis=1, min_count=1)
    return nets, port


def demeaned_returns(markets, window=None):
    """DIAGNOSTIC control (J214 edit 1: NOT in the PASS rule). ret minus the mean of earlier in-window returns (expanding, >= DEMEAN_MIN).
    Known bias: trend weights correlate with the in-window mean so far, so this understates real skill (noise: SR -0.27 vs raw, 30
    seeds, audit 12-03); a 252-day trailing mean erases a real ~120-day trend outright. Reported, never gating."""
    w = 10 ** 9 if window is None else window
    return {m: pd.Series(V.causal_demean(df['ret'].to_numpy(float), window=w, min_periods=DEMEAN_MIN), index=df.index) for m, df in markets.items()}


# ---------------------------------------------------------------- placebo (J214 edit 5: net of costs, sleeve re-normalized, per window)
def placebo_inputs(markets, which='ensemble', slip_ticks=1.0):
    """Matrices on ONE window's union of dates: raw weights, availability, returns (NaN -> 0 for both real and placebo), cost per unit,
    rolls, and the sleeve column groups."""
    roots = list(markets)
    idx = sorted(set().union(*[markets[m].index for m in roots]))
    T, K = len(idx), len(roots)
    RAW, AV, R, C, RL = np.zeros((T, K)), np.zeros((T, K), bool), np.zeros((T, K)), np.zeros((T, K)), np.zeros((T, K), bool)
    for j, m in enumerate(roots):
        raw, av = raw_weight(markets[m], which)
        RAW[:, j] = raw.reindex(idx).fillna(0.0).to_numpy()
        AV[:, j] = av.reindex(idx, fill_value=False).to_numpy(bool)
        R[:, j] = markets[m]['ret'].astype(float).reindex(idx).fillna(0.0).to_numpy()
        C[:, j] = cost_per_unit(markets[m], m, slip_ticks).reindex(idx).ffill().fillna(0.0).to_numpy()
        RL[:, j] = markets[m]['roll'].fillna(False).astype(bool).reindex(idx, fill_value=False).to_numpy(bool)
    groups = [[roots.index(m) for m in mem if m in roots] for mem in SLEEVES.values()]
    return {'RAW': RAW, 'AV': AV, 'R': R, 'C': C, 'RL': RL, 'groups': [g for g in groups if g], 'T': T}


def _net_sum(P, rot):
    """Sum of daily portfolio net returns when every market's raw weight / availability is taken from row rot[t] (same offset for all
    markets) and applied at row t; members are re-split among those available at BOTH the source and the target row."""
    eff = P['AV'][rot] & P['AV']
    raws = P['RAW'][rot] * eff
    W = np.zeros_like(raws)
    for g in P['groups']:
        n = eff[:, g].sum(axis=1, keepdims=True)
        W[:, g] = raws[:, g] / np.maximum(n, 1)
    held = np.vstack([np.zeros((1, W.shape[1])), W[:-1]])
    Cp = np.vstack([P['C'][:1], P['C'][:-1]])
    net = held * P['R'] - np.abs(W - held) * P['C'] - P['RL'] * np.abs(held) * 2.0 * Cp
    return float(net.sum()), P['T']


def placebo_p(window_inputs, n=1000, seed=0):
    """Pooled circular-shift placebo over the opened windows (each window rotated on its own; pooled = day-weighted mean).
    Returns (p, real pooled mean, placebo 95th percentile). Real and placebo go through the SAME function (hr-041)."""
    real = [_net_sum(P, np.arange(P['T'])) for P in window_inputs]
    real_mean = sum(s for s, _ in real) / sum(t for _, t in real)
    rots = [V.circular_shift_placebo(np.arange(P['T']), n=n, seed=seed + 17 * k).astype(int) for k, P in enumerate(window_inputs)]
    pl = np.empty(n)
    for i in range(n):
        parts = [_net_sum(P, rots[k][i]) for k, P in enumerate(window_inputs)]
        pl[i] = sum(s for s, _ in parts) / sum(t for _, t in parts)
    return float((1 + np.sum(pl >= real_mean)) / (n + 1)), float(real_mean), float(np.quantile(pl, 0.95))


# ---------------------------------------------------------------- verdict + futility
def tstat(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))))


def futility(ports):
    """Futility stop over the windows opened so far (list of daily net Series): mean < 0 and t <= -1.0. Run after the Screen, and again on
    Screen + Confirm before the Vault (J214 edit 6). A stop also blocks every secondary read of the later windows."""
    x = pd.concat(ports).dropna().to_numpy(float)
    t = tstat(x)
    return {'t': t, 'mean': float(x.mean()), 'STOP': bool(x.mean() < 0 and t <= -1.0)}


def primary_verdict(window_ports, placebo, dsr_trials, window_ports_demeaned=None):
    """window_ports: {'screen': Series, 'confirm': ..., 'vault': ...} daily portfolio net. placebo: placebo_p() tuple.
    PASS (all): three windows opened; stationary-bootstrap p(mean > 0) <= 0.05; placebo p <= 0.05; mean > 0 in >= 2 of 3 windows;
    PSR (deflated Sharpe at n_trials 1) >= 0.95. dsr_trials: {label: n} REPORTED deflated Sharpes (e.g. families 14, domain looks)."""
    x = pd.concat(window_ports.values()).dropna().to_numpy(float)
    means = {k: float(v.dropna().mean()) for k, v in window_ports.items()}
    out = {'days': int(len(x)), 'mean_daily': float(x.mean()), 'sharpe_annual': float(x.mean() / x.std(ddof=1) * np.sqrt(YEAR)),
           'window_means': means, 'windows_positive': int(sum(m > 0 for m in means.values())),
           'boot_p': V.stationary_boot_p(x), 'placebo_p': placebo[0], 'placebo_real_mean': placebo[1], 'placebo_q95': placebo[2],
           'psr': V.deflated_sharpe(x, 1), 'dsr_reported': {k: V.deflated_sharpe(x, n) for k, n in dsr_trials.items()}}
    if window_ports_demeaned:
        xd = pd.concat(window_ports_demeaned.values()).dropna().to_numpy(float)
        out['demeaned_DIAGNOSTIC'] = {'mean': float(xd.mean()), 'boot_p': V.stationary_boot_p(xd), 'note': 'biased low; gates nothing'}
    out['PASS'] = bool(len(window_ports) == 3 and out['boot_p'] <= 0.05 and out['placebo_p'] <= 0.05 and out['windows_positive'] >= 2
                       and out['psr'] >= 0.95)
    return out


# ---------------------------------------------------------------- descriptive regime transition matrix (J214 edit 9)
def regime_days(markets, nets):
    """ONE window -> per trade date: month, state (CALM / STRESSED for the month, causal: the equity sleeve's mean ex-ante sigma at the
    previous month's end vs the median of the 12 month-ends before that), portfolio net and per-sleeve net. DESCRIPTIVE ONLY."""
    eq = [m for m in SLEEVES['EQUITIES'] if m in markets]
    sig = pd.concat({m: ex_ante_sigma(markets[m]['ret']) for m in eq}, axis=1).mean(axis=1)
    sig.index = pd.to_datetime(sig.index)
    me = sig.resample('ME').last()
    med = me.shift(1).rolling(12, min_periods=12).median()
    lab = pd.Series(np.where(me > med, 'STRESSED', 'CALM'), index=me.index).where(me.notna() & med.notna())
    state = lab.shift(1); state.index = state.index.to_period('M')
    sleeve_net = {s: pd.concat([nets[m]['net'] for m in mem if m in nets], axis=1).sum(axis=1, min_count=1)
                  for s, mem in SLEEVES.items() if any(m in nets for m in mem)}
    d = pd.DataFrame(sleeve_net)
    d['PORTFOLIO'] = d.sum(axis=1, min_count=1)
    d.index = pd.to_datetime(d.index)
    d['month'] = d.index.to_period('M')
    d['state'] = d['month'].map(state)
    ms = d.groupby('month')['state'].first()
    d['prev_state'] = d['month'].map(ms.shift(1))
    return d.dropna(subset=['state'])


def transition_summary(day_frames):
    """Pool per-window regime_days frames: month-to-month transition counts and DAY-weighted mean net / hit rate per state and per
    transition, for the portfolio and each sleeve. Cells under 20 months are flagged thin (hr-008)."""
    d = pd.concat(day_frames)
    cols = [c for c in d.columns if c not in ('month', 'state', 'prev_state')]
    out = {'label': 'DESCRIPTIVE ONLY (gates nothing)', 'months': int(d['month'].nunique()), 'by_state': [], 'transitions': []}
    for keys, name in ((['state'], 'by_state'), (['prev_state', 'state'], 'transitions')):
        g = d.dropna(subset=keys).groupby(keys)
        for k, grp in g:
            k = k if isinstance(k, tuple) else (k,)
            row = {'cell': ' -> '.join(k), 'months': int(grp['month'].nunique()), 'days': int(len(grp))}
            row['thin'] = row['months'] < 20
            for c in cols:
                v = grp[c].dropna()
                row[f'{c}_mean'] = float(v.mean()) if len(v) else None
                row[f'{c}_hit'] = float((v > 0).mean()) if len(v) else None
            out[name].append(row)
    return out


# ---------------------------------------------------------------- PERSONAL feasibility (J214 edit 8)
def micro_rounding(markets, weights, capitals=(4000, 10000, 25000, 50000, 100000, 250000, 400000)):
    """Whole micros the vol-scaled weight asks for at each capital: share of days with >= 1 micro, median |micros| on those days, and the
    1-micro daily $ swing (sd of ret x median mark x $/pt) with its implied annual vol as a share of capital. ZN is MTN (about 1.4x ZN's
    duration: the $ swing is understated), 6E is M6E. Descriptive: says what capital the rule needs."""
    rows = []
    for m, w in weights.items():
        usd, _, _ = E.instrument(m, 'PERSONAL')
        df = markets[m]
        notional = df['mark'].astype(float).ffill() * usd
        swing = float(df['ret'].std() * df['mark'].median() * usd)
        for cap in capitals:
            n = (w * cap / notional).round()
            on = n[n != 0].abs()
            rows.append({'root': m, 'capital': cap, 'share_days_with_micro': float((n != 0).mean()),
                         'median_micros_when_on': float(on.median()) if len(on) else 0.0,
                         'one_micro_daily_usd_sd': swing, 'one_micro_annual_vol_of_capital': swing * np.sqrt(YEAR) / cap})
    return pd.DataFrame(rows)
