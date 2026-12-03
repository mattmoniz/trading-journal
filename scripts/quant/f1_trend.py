"""F1 trend (time-series momentum) rule + scoring for docs/F1_TREND_PREREG_DRAFT_20261203.md (quant toolkit step 4, register row 261).
Library only until the prereg is FROZEN: there is deliberately no main() that reads the panel. At the freeze a runner is added that
logs the look first (hr-023), loads markets via panel.load() and calls score_window(). Synthetic checks: scripts/quant/test_f1_trend.py.

Input per market: a frame indexed by trade_date (sorted; one window only) with px_ratio, ret, mark, roll, ret_break (panel daily columns).
Rule (frozen at the freeze): s_L = sign(log px_ratio(t) - log px_ratio(t-L rows)), L in LOOKBACKS, inside the window only; ensemble =
mean of available s_L; weight = ensemble x sleeve target / annualized EWMA sigma (com 60, >= 60 returns), capped at LEV_CAP notional;
equities (NQ / ES / RTY) are ONE sleeve (members split its risk equally); ZN, 6E one sleeve each; each sleeve targets TARGET / sqrt(3).
Net return of the weight held from mark t to mark t+1: w(t) x ret(t+1) - |w(t) - w(t-1)| x c(t) - (roll at t+1) |w(t)| x 2 c(t),
c = PERSONAL side cost (fee / 2 + slip ticks x tick x $/pt) / (mark x $/pt) of the micro (evaluate.instrument)."""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import evaluate as E  # noqa: E402
import validate as V  # noqa: E402

LOOKBACKS = (5, 20, 60, 120, 250)
SLEEVES = {'EQUITIES': ('NQ', 'ES', 'RTY'), 'ZN': ('ZN',), '6E': ('6E',)}
TARGET, LEV_CAP, SIGMA_COM, SIGMA_MIN = 0.10, 3.0, 60, 60
YEAR = 252


def lookback_signals(px_ratio, lookbacks=LOOKBACKS):
    """Columns s_<L>: sign of the L-row log change of px_ratio (NaN until L earlier rows exist in this window or when a value is NaN)."""
    lp = np.log(px_ratio.astype(float))
    return pd.DataFrame({f's_{L}': np.sign(lp - lp.shift(L)) for L in lookbacks}, index=px_ratio.index)


def ensemble(sig):
    return sig.mean(axis=1, skipna=True).fillna(0.0)


def ex_ante_sigma(ret):
    """Annualized EWMA sigma of daily ret using rows up to and including t (ret(t) is known at mark t); NaN until SIGMA_MIN returns."""
    r = ret.astype(float)
    sd = r.ewm(com=SIGMA_COM, min_periods=SIGMA_MIN, ignore_na=True).std()
    return sd.where(r.notna().cumsum() >= SIGMA_MIN) * np.sqrt(YEAR)


def market_weights(df, sleeve_members_available, lookbacks=LOOKBACKS, which='ensemble'):
    """Notional weight per row (fraction of capital) for one market. `which` = 'ensemble' or one lookback L (int).
    sleeve_members_available: Series (same index) = number of members of this market's sleeve with a weight that day (>= 1)."""
    sig = lookback_signals(df['px_ratio'], lookbacks)
    s = ensemble(sig) if which == 'ensemble' else sig[f's_{which}'].fillna(0.0)
    sig_a = ex_ante_sigma(df['ret'])
    sleeve_tgt = TARGET / np.sqrt(len(SLEEVES))
    w = s * sleeve_tgt / sig_a / sleeve_members_available.clip(lower=1)
    return w.clip(-LEV_CAP, LEV_CAP).fillna(0.0)


def cost_per_unit(df, root, slip_ticks=1.0):
    usd, tick, fee = E.instrument(root, 'PERSONAL')
    return (fee / 2.0 + slip_ticks * tick * usd) / (df['mark'].astype(float) * usd)


def market_net(df, w, root, slip_ticks=1.0, lag=0):
    """Daily net return contribution of one market (indexed by trade_date). lag=1 executes one day later (sensitivity).
    Returns frame: gross, cost, net, unpriced (held with no ret: counted 0)."""
    w = w.shift(lag).fillna(0.0) if lag else w
    c = cost_per_unit(df, root, slip_ticks).ffill()
    held = w.shift(1).fillna(0.0)
    r = df['ret'].astype(float)
    gross = (held * r).fillna(0.0)
    turn = (w - held).abs() * c
    roll = df['roll'].fillna(False).astype(bool) & (held != 0)
    rollc = np.where(roll, held.abs() * 2.0 * c.shift(1), 0.0)
    cost = (turn.fillna(0.0) + np.nan_to_num(rollc)).astype(float)
    return pd.DataFrame({'gross': gross, 'cost': cost, 'net': gross - cost, 'w': w, 'unpriced': (held != 0) & r.isna()})


def build(markets, which='ensemble', slip_ticks=1.0, lag=0, returns_override=None):
    """markets: {root: frame}. Returns (per-market nets {root: frame}, portfolio daily net Series on the union of trade dates).
    returns_override: {root: Series} replacing `ret` (the causally demeaned control); weights stay those of the real returns."""
    weights = {}
    for sleeve, members in SLEEVES.items():
        have = [m for m in members if m in markets]
        if not have:
            continue
        raw = {m: market_weights(markets[m], pd.Series(1, index=markets[m].index), which=which) for m in have}
        idx = sorted(set().union(*[markets[m].index for m in have]))
        avail = {m: ex_ante_sigma(markets[m]['ret']).notna() & markets[m]['px_ratio'].notna() for m in have}   # sigma known, not 'nonzero'
        n_av = sum(avail[m].reindex(idx, fill_value=False).astype(int) for m in have)
        for m in have:
            weights[m] = (raw[m] / n_av.reindex(markets[m].index).clip(lower=1)).fillna(0.0)
    nets = {}
    for m, w in weights.items():
        df = markets[m] if returns_override is None else markets[m].assign(ret=returns_override[m])
        nets[m] = market_net(df, w, m, slip_ticks, lag)
    port = pd.concat({m: f['net'] for m, f in nets.items()}, axis=1).fillna(0.0).sum(axis=1).sort_index()
    return nets, port


def portfolio_placebo_p(nets, markets, n=1000, seed=0):
    """Circular-shift placebo on the portfolio: every market's weights are rotated by the SAME offset along the union date axis (keeps
    each market's long / short / flat shares, persistence and the cross-market structure); gross returns only (costs are shift-invariant
    up to the wrap). p = share of placebo means >= the real mean (plus-one rule)."""
    idx = sorted(set().union(*[f.index for f in nets.values()]))
    W = pd.concat({m: f['w'].shift(1) for m, f in nets.items()}, axis=1).reindex(idx).fillna(0.0).to_numpy()
    R = pd.concat({m: markets[m]['ret'] for m in nets}, axis=1).reindex(idx).fillna(0.0).to_numpy()
    real = float((W * R).sum(axis=1).mean())
    rot = V.circular_shift_placebo(np.arange(len(idx)), n=n, seed=seed).astype(int)
    pl = np.array([(W[r] * R).sum(axis=1).mean() for r in rot])
    return float((1 + np.sum(pl >= real)) / (n + 1)), real


DEMEAN_MIN = 250


def demeaned_returns(markets, window=None):
    """Causal demeaning control: ret minus the mean of ALL earlier in-window returns (expanding, >= DEMEAN_MIN). A 252-day trailing mean
    was the draft's choice and FAILED the synthetic plant (it also removes a real ~120-day trend: test_f1_trend 12-03 11:3x); an
    expanding mean removes only the steady drift, which is the trap being controlled."""
    w = 10 ** 9 if window is None else window
    return {m: pd.Series(V.causal_demean(df['ret'].to_numpy(float), window=w, min_periods=DEMEAN_MIN), index=df.index) for m, df in markets.items()}


def transition_matrix(markets, port):
    """DESCRIPTIVE: monthly CALM / STRESSED state of the equity sleeve, causal (state for month M = last ex-ante sigma of month M-1 vs the
    median of the 12 month-ends before it); 2 x 2 transition counts; portfolio mean net / hit rate per state and per transition."""
    eq = [m for m in SLEEVES['EQUITIES'] if m in markets]
    if not eq:
        return None
    sig = pd.concat({m: ex_ante_sigma(markets[m]['ret']) for m in eq}, axis=1).mean(axis=1)
    sig.index = pd.to_datetime(sig.index)
    me = sig.resample('ME').last()
    med = me.shift(1).rolling(12, min_periods=12).median()
    state_prev_end = np.where(me.isna() | med.isna(), None, np.where(me > med, 'STRESSED', 'CALM'))
    st = pd.Series(state_prev_end, index=me.index).shift(1)               # applies to the NEXT month
    p = port.copy(); p.index = pd.to_datetime(p.index)
    mon = p.groupby(p.index.to_period('M'))
    st.index = st.index.to_period('M')
    rows = []
    for per, g in mon:
        s = st.get(per)
        if s is None or (isinstance(s, float) and np.isnan(s)):
            continue
        rows.append({'month': str(per), 'state': s, 'mean_net': float(g.mean()), 'hit': float((g > 0).mean()), 'days': len(g)})
    t = pd.DataFrame(rows)
    if t.empty:
        return {'months': 0}
    t['prev'] = t['state'].shift(1)
    trans = t.dropna(subset=['prev']).groupby(['prev', 'state']).agg(months=('month', 'size'), mean_net=('mean_net', 'mean'), hit=('hit', 'mean'))
    by_state = t.groupby('state').agg(months=('month', 'size'), mean_net=('mean_net', 'mean'), hit=('hit', 'mean'))
    return {'label': 'DESCRIPTIVE ONLY (gates nothing)', 'months': len(t),
            'by_state': by_state.reset_index().to_dict('records'),
            'transitions': trans.reset_index().to_dict('records')}


def primary_verdict(port, port_demeaned, placebo_p, n_trials):
    """The frozen PASS rule (prereg 'Primary test'); per-window sign agreement is checked by the runner."""
    x = port.to_numpy(float)
    xd = port_demeaned.dropna().to_numpy(float)
    out = {'days': len(x), 'mean_daily': float(x.mean()), 'sharpe_annual': float(x.mean() / x.std(ddof=1) * np.sqrt(YEAR)),
           'boot_p': V.stationary_boot_p(x), 'placebo_p': placebo_p,
           'demeaned_mean': float(xd.mean()) if len(xd) else float('nan'),
           'demeaned_boot_p': V.stationary_boot_p(xd) if len(xd) > 10 else float('nan'),
           'deflated_sharpe': V.deflated_sharpe(x, n_trials), 'n_trials': n_trials}
    out['PASS'] = bool(out['boot_p'] <= 0.05 and placebo_p <= 0.05 and out['demeaned_mean'] > 0 and out['demeaned_boot_p'] <= 0.10
                       and out['deflated_sharpe'] >= 0.95)
    return out


def futility(port_screen):
    """Screen futility stop: mean negative with t <= -1.0 (plain t on daily net; the bootstrap is for the verdict)."""
    x = port_screen.to_numpy(float)
    t = x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))
    return {'t': float(t), 'STOP': bool(x.mean() < 0 and t <= -1.0)}
