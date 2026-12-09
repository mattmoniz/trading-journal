"""Register row 426: ONE PLANNED TRADE A DAY from the daily lean. FROZEN prereg docs/ONE_TRADE_A_DAY_PREREG_20261209.md; family / claim one_trade_a_day_20261209.
Rule (NQ, 1 MNQ, $2/pt, $4 round trip): side = sign(s_lean of the last daily-lean block with decision_ts <= 16:00 ET of the PRIOR trading day); entry = open of the
10:00 ET one-minute bar; protective stop 0.35 ADR20 from entry (fill = stop -/+ 1 tick, or the bar's open if it opens beyond the stop, cv-030); no target; exit =
close of the 15:55 ET bar (close_clock - 5 on early-close days). ONE look, history 2020-01-02..2025-05-16; nothing later is read for outcomes (asserted).

Stages (scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/one_trade_a_day.py <stage> [--date YYYY-MM-DD]):
  dry   OUTCOME-BLIND counts (days with a lean, missing, ADR20 missing, side counts, bar existence); no price after a decision is read.
  run   logs ONE ledger look first, then the history test per the prereg; writes result.json + trades_history.parquet.
  plan  forward, no look: the morning plan JSON for --date (default next trading day).
  log   forward, no look: scores completed days from 2026-12-10 on into forward_log.parquet; refuses 2025-05-17..2026-06-14.
Causality (cv-118): bars are stamped at their START; the '10:00 open' is the open of the bar stamped 10:00, the '15:55 close' the close of the bar stamped 15:55."""
import json
import os
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(REPO, 'scripts', 'quant'), os.path.join(REPO, 'scripts', 'fire_sim')):
    sys.path.insert(0, p)
import breadth_features as BF  # noqa: E402
import breadth_xray as X  # noqa: E402
import daily_lean_skip as DL  # noqa: E402
import validate as V  # noqa: E402

FAMILY, PREREG = 'one_trade_a_day_20261209', 'docs/ONE_TRADE_A_DAY_PREREG_20261209.md'
OUTD = os.path.join(REPO, 'scratch', 'edge_plan', 'one_trade_a_day')
STITCHED = os.path.join(REPO, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet')
IV = os.path.join(REPO, 'scratch', 'iv', 'iv_daily_history.parquet')
W0, W1 = pd.Timestamp('2020-01-02'), pd.Timestamp('2025-05-16')
BLOCK0, BLOCK1 = pd.Timestamp('2025-05-17'), pd.Timestamp('2026-06-14')     # held-back months: no outcome is ever read here
FWD_START = pd.Timestamp('2026-12-10')
G0, NB = 570, 390                      # grid columns = clock 570..959
ENTRY_I = 600 - G0                     # the bar stamped 10:00
USD_PT, COST, TICK, STOP_K = 2.0, 4.0, 0.25, 0.35
PCT_WIN, PCT_MIN = 250, 50             # strength percentile: prior 250 blocks (needs >= 50 to be defined)
IV_LOOK = 60                           # odteOrbOrders ODTE_ORB_ORDERS.lookbackIvDays; topThirdQuantile = 2/3
SEEDS = 200
ET = ZoneInfo('America/New_York')


def log_look(tests, label, window):
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': 'scripts/edge_plan/one_trade_a_day.py',
               'prereg': PREREG, 'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def jd(o):
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.floating,)): return None if not np.isfinite(o) else float(o)
    if isinstance(o, (pd.Timestamp,)): return str(o)
    if isinstance(o, np.bool_): return bool(o)
    return str(o)


# ------------------------------------------------------------------ calendar, lean, VIX bucket
_CAL = None


def sessions():
    global _CAL
    if _CAL is None:
        import exchange_calendars as xc
        _CAL = xc.get_calendar('XNYS').sessions
    return _CAL


def prior_session(d):
    """Previous XNYS trading day of calendar date d."""
    s = sessions(); k = s.searchsorted(pd.Timestamp(d)); assert k > 0
    return s[k - 1]


def next_session(d):
    s = sessions(); k = s.searchsorted(pd.Timestamp(d), side='right'); return s[k]


def lean_for(date, lean):
    """The lean a morning card can know on `date`: the last block with decision_ts <= 16:00 ET of the prior trading day (hr-020).
    Returns dict(s, ts, prior, age_h, pct): pct = share of the prior PCT_WIN blocks (before this one) with smaller |s_lean| (NaN under PCT_MIN blocks)."""
    pr = prior_session(date); cut = pd.Timestamp(f'{pr.date()} 16:00', tz='America/New_York').tz_convert('UTC').tz_localize(None)    # naive UTC
    ts = lean.decision_ts.to_numpy(); k = np.searchsorted(ts, np.datetime64(cut), side='right')
    if k == 0:
        return dict(s=np.nan, ts=None, prior=pr, age_h=np.nan, pct=np.nan)
    s = float(lean.s_lean.iloc[k - 1]); prev = np.abs(lean.s_lean.to_numpy()[max(0, k - 1 - PCT_WIN):k - 1])
    pct = float(np.mean(prev < abs(s))) if len(prev) >= PCT_MIN else np.nan
    return dict(s=s, ts=lean.decision_ts.iloc[k - 1], prior=pr, age_h=(cut - lean.decision_ts.iloc[k - 1]).total_seconds() / 3600, pct=pct)


def lean_table():
    L = DL.lean_series(); L['decision_ts'] = pd.to_datetime(L.decision_ts, utc=True).dt.tz_convert('UTC')
    L['decision_ts'] = L.decision_ts.dt.tz_localize(None).astype('datetime64[ns]')   # naive UTC ns, to match the searchsorted above
    return L


def iv_series():
    d = pd.read_parquet(IV, columns=['trade_date', 'symbol', 'close']); d['trade_date'] = pd.to_datetime(d.trade_date)
    p = d[d.symbol.isin(['VIX1D', 'VIX'])].pivot_table(index='trade_date', columns='symbol', values='close', aggfunc='last').dropna().sort_index()
    p = p[(p.VIX1D > 0) & (p.VIX > 0)]
    return p.index.to_numpy(), (p.VIX1D / p.VIX).to_numpy()


def day_flag(ivs, prior):
    """Python port of odteOrbOrders.computeDayFlag: needs the prior trading day's own VIX1D/VIX row and 60 valid dates before it; pct = share of those 60
    ratios strictly below the prior day's ratio. Bucket cut as getDayOutlook: pct >= 2/3 WIDE_RANGE, < 1/3 CALM, else NORMAL. Not ok -> (None, None)."""
    dates, ratio = ivs; k = np.searchsorted(dates, np.datetime64(pd.Timestamp(prior)), side='right') - 1
    if k < IV_LOOK or dates[k] != np.datetime64(pd.Timestamp(prior)):
        return None, None
    pct = float(np.mean(ratio[k - IV_LOOK:k] < ratio[k]))
    return ('WIDE_RANGE' if pct >= 2 / 3 else ('CALM' if pct < 1 / 3 else 'NORMAL')), pct


# ------------------------------------------------------------------ bars and the one-day simulation
def grid_from(st):
    """Cash-session minute rows (X.nq_minutes layout: minute_et, clock, trade_date, open..close, close_clock) -> day grids (row = session, col = clock - 570)."""
    dates = pd.DatetimeIndex(sorted(st.trade_date.unique())); di = pd.Series(np.arange(len(dates)), index=dates)
    si, ci = di.reindex(st.trade_date).to_numpy(), st.clock.to_numpy() - G0
    g = {}
    for k in ('open', 'high', 'low', 'close'):
        a = np.full((len(dates), NB), np.nan); a[si, ci] = st[k].to_numpy(float); g[k] = a
    cc = st.groupby('trade_date').close_clock.first().reindex(dates).to_numpy(float)
    n = st.groupby('trade_date').size().reindex(dates).to_numpy(int)
    return dict(dates=dates, O=g['open'], H=g['high'], L=g['low'], C=g['close'], cc=cc, n=n)


def sim_day(o, h, l, c, exit_i, adr, side):
    """One day, side +1 / -1. Returns dict(entry, exit, stop, kind, pts, net) or None when the 10:00 open / the exit-bar close / ADR20 is missing.
    Stop: long hit when low <= stop (short: high >= stop); a bar after the entry that OPENS beyond the stop fills at its open, else stop -/+ 1 tick (cv-030).
    The entry bar itself can stop out (it opens at the entry, never beyond). The exit bar's own range counts. No re-entry."""
    e, x = o[ENTRY_I], c[exit_i]
    if not (np.isfinite(e) and np.isfinite(x) and np.isfinite(adr) and adr > 0):
        return None
    stop = e - side * STOP_K * adr
    sl = slice(ENTRY_I, exit_i + 1)
    with np.errstate(invalid='ignore'):
        hit = (l[sl] <= stop) if side > 0 else (h[sl] >= stop)
    if hit.any():
        j = int(np.argmax(hit)); op = o[ENTRY_I + j]
        beyond = j > 0 and np.isfinite(op) and ((op <= stop) if side > 0 else (op >= stop))
        fill, kind = (op, 'gap_stop') if beyond else (stop - side * TICK, 'stop')
    else:
        fill, kind = x, 'time'
    pts = side * (fill - e)
    return dict(entry=float(e), exit=float(fill), stop=float(stop), kind=kind, pts=float(pts), net=float(pts * USD_PT - COST))


def check_range(lo, hi):
    lo, hi = pd.Timestamp(lo), pd.Timestamp(hi)
    if lo <= BLOCK1 and hi >= BLOCK0:
        sys.exit(f'refused: {lo.date()}..{hi.date()} overlaps the held-back months {BLOCK0.date()}..{BLOCK1.date()}')


def history_world():
    """Bars 2016-10-03..2025-05-16 (nq_raw is capped there); the ADR20 / session range of breadth_xray.session_levels (prior 20 sessions, shifted one)."""
    raw = X.nq_raw(); raw = raw[raw.trade_date <= W1].copy()
    L = X.session_levels(raw); st = X.nq_minutes(raw); del raw
    st = st[(st.trade_date >= W0) & (st.trade_date <= W1)]
    G = grid_from(st); assert G['dates'].max() <= W1 and G['dates'].min() >= W0
    G['adr'] = L.adr20.reindex(G['dates']).to_numpy(float); G['rng'] = (L.rth_hi - L.rth_lo).reindex(G['dates']).to_numpy(float)
    return G


def recent_world(lo, hi):
    """Bars with trade_date in [lo, hi] straight from the stitched file (both bounds: cv-009 spirit); session_levels / cash_rth need BF.START / END / _CLOSE moved."""
    lo, hi = pd.Timestamp(lo), pd.Timestamp(hi); check_range(lo, hi)
    st = pd.read_parquet(STITCHED, columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', lo), ('trade_date', '<=', hi)])
    et = st.index.tz_convert('America/New_York').tz_localize(None)
    raw = st.assign(minute_et=et, clock=et.hour * 60 + et.minute); raw['trade_date'] = pd.to_datetime(raw['trade_date'])
    BF.START, BF.END, BF._CLOSE = lo, hi + pd.Timedelta(days=1) - pd.Timedelta(seconds=1), None
    raw = raw[(raw.minute_et >= BF.START) & (raw.minute_et <= BF.END)]
    L = X.session_levels(raw); cash = X.nq_minutes(raw)
    return grid_from(cash), L


def adr_before(L, date):
    """ADR20 for `date` = mean RTH range of the 20 sessions before it (>= 10), the same definition as session_levels.adr20."""
    r = (L.rth_hi - L.rth_lo)[L.index < pd.Timestamp(date)].dropna().tail(20)
    return float(r.mean()) if len(r) >= 10 else np.nan


def exit_index(cc):
    return int(cc - 5 - G0)               # 15:55 bar on a normal day (close 960); the bar 5 minutes before the close on early-close days


def day_table(G, lean, ivs):
    """One row per session: lean, side, strength percentile, VIX1D/VIX bucket, ADR20, bar existence. Reads no price except the existence of the entry / exit bars."""
    rows = []
    for s, d in enumerate(G['dates']):
        ln = lean_for(d, lean); xi = exit_index(G['cc'][s]); b, pct = day_flag(ivs, ln['prior'])
        rows.append(dict(date=d, s=s, xi=xi, lean=ln['s'], lean_ts=ln['ts'], age_h=ln['age_h'], strength=ln['pct'], bucket=b, iv_pct=pct, adr=G['adr'][s] if 'adr' in G else np.nan,
                         has_entry=bool(np.isfinite(G['O'][s, ENTRY_I])), has_exit=bool(0 <= xi < NB and np.isfinite(G['C'][s, xi]))))
    T = pd.DataFrame(rows); T['side'] = np.where(T.lean.isna(), 0, np.sign(T.lean).fillna(0)).astype(int)
    return T


def dry():
    G = history_world(); T = day_table(G, lean_table(), iv_series())
    out = dict(sessions=len(T), lean_missing=int(T.lean.isna().sum()), lean_zero=int((T.lean == 0).sum()), adr20_missing=int(T.adr.isna().sum()), long=int((T.side > 0).sum()), short=int((T.side < 0).sum()),
               missing_10_00_bar=int((~T.has_entry).sum()), missing_exit_bar=int((~T.has_exit).sum()), early_close_sessions=int((G['cc'] < 960).sum()), age_h_max=float(T.age_h.max()), age_h_gt24=int((T.age_h > 24).sum()),
               strength_defined=int(T.strength.notna().sum()), bucket_counts=T.bucket.fillna('none').value_counts().to_dict(), first=str(T.date.min().date()), last=str(T.date.max().date()))
    tr = T[(T.side != 0) & T.adr.notna() & T.has_entry & T.has_exit]; out['tradable_days'] = len(tr); out['by_year'] = tr.groupby(tr.date.dt.year).size().to_dict()
    print(json.dumps(out, indent=1, default=jd))


def summ(D):
    if len(D) == 0:
        return dict(n=0)
    return dict(n=int(len(D)), net_mean=round(float(D.net.mean()), 3), net_median=round(float(D.net.median()), 3), accuracy_pct=round(100 * float(D.correct.mean()), 2),
                winners_pct=round(100 * float((D.net > 0).mean()), 2), stop_outs=int(D.kind.isin(['stop', 'gap_stop']).sum()))


def run():
    path = os.path.join(OUTD, 'result.json')
    if os.path.exists(path):
        sys.exit('the one look is spent: result.json exists')
    os.makedirs(OUTD, exist_ok=True)
    look = log_look(1, 'row 426 one trade a day history', '2020-01-02..2025-05-16 NQ cash')                 # BEFORE any outcome is read (hr-023)
    G = history_world(); T = day_table(G, lean_table(), iv_series()); assert G['dates'].max() <= W1
    T = T[(T.side != 0) & T.adr.notna() & T.has_entry & T.has_exit].reset_index(drop=True)
    L_, S_, mv = [], [], []
    for r in T.itertuples():
        o, h, l, c = (G[k][r.s] for k in ('O', 'H', 'L', 'C'))
        a, b = sim_day(o, h, l, c, r.xi, r.adr, +1), sim_day(o, h, l, c, r.xi, r.adr, -1); L_.append(a); S_.append(b); mv.append(c[r.xi] - o[ENTRY_I])
    T['move'] = mv; T['net_long'] = [x['net'] for x in L_]; T['net_short'] = [x['net'] for x in S_]
    ch = [(a if sd > 0 else b) for a, b, sd in zip(L_, S_, T.side)]
    for k in ('entry', 'exit', 'stop', 'kind', 'pts', 'net'):
        T[k] = [x[k] for x in ch]
    T['correct'] = (T.side * T.move > 0); T['stop_pts'] = STOP_K * T.adr; T['stop_usd'] = T.stop_pts * USD_PT
    assert T.date.max() <= W1
    T = T.sort_values('date').reset_index(drop=True); hac = V.hac_mean_test(T.net.to_numpy())
    pos = float(T.net[T.net > 0].sum()); top5 = float(T.net.nlargest(5).sum()); tot = float(T.net.sum())
    res = dict(look=look, window=[str(T.date.min().date()), str(T.date.max().date())], n=len(T), sessions=int(T.date.nunique()), net_mean=float(T.net.mean()), net_median=float(T.net.median()),
               gross_mean_before_cost=float(T.net.mean() + COST), accuracy_pct=100 * float(T.correct.mean()), ties=int((T.move == 0).sum()), winners_pct=100 * float((T.net > 0).mean()),
               stop_outs=int(T.kind.isin(['stop', 'gap_stop']).sum()), gap_stops=int((T.kind == 'gap_stop').sum()), worst_day=float(T.net.min()), best_day=float(T.net.max()),
               t_hac=hac['t'], p_one=hac['p_one'], T1_pass=bool(T.net.mean() > 0 and hac['p_one'] <= 0.05), top5_share_of_gross_profit=top5 / pos if pos > 0 else None, top5_share_of_net=top5 / tot if tot > 0 else None,
               by_year={str(y): summ(g) for y, g in T.groupby(T.date.dt.year)})
    st = T[T.strength.notna()]; res['strength_defined_n'] = len(st)
    res['by_strength_half'] = {'top_half(pct>=0.5)': summ(st[st.strength >= 0.5]), 'bottom_half(pct<0.5)': summ(st[st.strength < 0.5])}
    res['by_vix_bucket'] = {b: summ(g) for b, g in T.groupby(T.bucket.fillna('no_bucket'))}
    # bucket median RTH range ratio (range / ADR20), full sessions only, the dayRanges logic; used by the plan's expected range
    full = pd.DataFrame(dict(date=G['dates'], rng=G['rng'], adr=G['adr'], n=G['n'])); full = full[(full.n >= 380) & (full.rng > 0) & (full.adr > 0)]
    ivs = iv_series(); full['bucket'] = [day_flag(ivs, prior_session(d))[0] for d in full.date]; full['ratio'] = full.rng / full.adr
    res['range_ratio_by_bucket'] = {b: dict(n=int(len(g)), median=float(g.ratio.median())) for b, g in full.dropna(subset=['bucket']).groupby('bucket')}
    pm, ps = [], 0
    for sd in range(SEEDS):
        side = np.random.default_rng(sd).integers(0, 2, len(T)) * 2 - 1; net = np.where(side > 0, T.net_long, T.net_short)
        pm.append(float(net.mean())); ps += int(V.hac_mean_test(net)['p_one'] <= 0.05)
    res['placebo_coin_flip'] = dict(seeds=SEEDS, mean_net_across_seeds=float(np.mean(pm)), sd_of_means=float(np.std(pm)), share_seeds_p_le_0_05=ps / SEEDS)
    T.to_parquet(os.path.join(OUTD, 'trades_history.parquet'), index=False); json.dump(res, open(path, 'w'), indent=1, default=jd); print(json.dumps(res, indent=1, default=jd))


# ------------------------------------------------------------------ forward: plan and log (no look)
def plan_row(date, lean, ivs, adr, ratios, hist):
    """The morning plan for `date`: lean, strength, stop, expected range, history numbers. Prices used: ADR20 only (sessions before `date`)."""
    ln = lean_for(date, lean); b, pct = day_flag(ivs, ln['prior']); side = 0 if (not np.isfinite(ln['s']) or ln['s'] == 0) else int(np.sign(ln['s']))
    med = (ratios.get(b) or {}).get('median') if b else None
    lean_day = None if ln['ts'] is None else str(pd.Timestamp(ln['ts']).tz_localize('UTC').tz_convert('America/New_York'))
    out = dict(date=str(pd.Timestamp(date).date()), side=('LONG' if side > 0 else 'SHORT' if side < 0 else 'NO TRADE'), lean=ln['s'], lean_block_et=lean_day,
               lean_block_age_h_before_prior_1600=ln['age_h'], lean_block_is_from_prior_session=bool(ln['ts'] is not None and pd.Timestamp(ln['ts']).date() == ln['prior'].date()),
               strength_pct_vs_prior_250_blocks=ln['pct'], entry='open of the 10:00 ET one-minute bar', exit='close of the 15:55 ET bar', stop_k_adr20=STOP_K, adr20_pts=adr,
               stop_pts=STOP_K * adr if np.isfinite(adr) else None, stop_usd=STOP_K * adr * USD_PT if np.isfinite(adr) else None,
               vix1d_over_vix_bucket=b if b else 'PENDING (prior close VIX1D/VIX not ingested, or < 61 days)', vix_pct=pct, bucket_median_range_ratio=med,
               expected_range_pts=(adr * med) if (med and np.isfinite(adr)) else None, history_foreseen=hist)
    return out, side


def load_hist():
    p = os.path.join(OUTD, 'result.json')
    if not os.path.exists(p):
        return {}, {}
    r = json.load(open(p))
    return dict(n=r['n'], hit_rate_pct=r['accuracy_pct'], avg_net=r['net_mean'], median_net=r['net_median'], worst_day=r['worst_day'], winners_pct=r['winners_pct'], stop_outs=r['stop_outs'], window=r['window']), r.get('range_ratio_by_bucket', {})


def today_et():
    return pd.Timestamp(datetime.now(ET).date())


def plan(date):
    date = pd.Timestamp(date); check_range(date, date)
    _, L = recent_world(date - pd.Timedelta(days=80), date - pd.Timedelta(days=1))
    hist, ratios = load_hist(); out, _ = plan_row(date, lean_table(), iv_series(), adr_before(L, date), ratios, hist)
    print(json.dumps(out, indent=1, default=jd))


def log_forward():
    today = today_et(); path = os.path.join(OUTD, 'forward_log.parquet'); os.makedirs(OUTD, exist_ok=True)
    if today < FWD_START:
        print(f'no forward days yet: first forward trading day is {FWD_START.date()}, today is {today.date()}'); return
    check_range(FWD_START - pd.Timedelta(days=80), today)
    G, L = recent_world(FWD_START - pd.Timedelta(days=80), today); done = set(pd.read_parquet(path).date.astype(str)) if os.path.exists(path) else set()
    lean, ivs = lean_table(), iv_series(); hist, ratios = load_hist(); new = []
    for s, d in enumerate(G['dates']):
        if d < FWD_START or str(d.date()) in done:
            continue
        xi = exit_index(G['cc'][s])
        if not (0 <= xi < NB and np.isfinite(G['C'][s, xi])):
            continue                                          # the day is not complete yet
        pr, side = plan_row(d, lean, ivs, adr_before(L, d), ratios, hist); pr.pop('history_foreseen'); row = dict(pr, date=str(d.date()))
        if side != 0:
            r = sim_day(G['O'][s], G['H'][s], G['L'][s], G['C'][s], xi, pr['adr20_pts'], side)
            if r:
                mv = G['C'][s, xi] - G['O'][s, ENTRY_I]; row.update(r, move=float(mv), correct=bool(side * mv > 0))
        new.append(row)
    if new:
        df = pd.concat([pd.read_parquet(path), pd.DataFrame(new)], ignore_index=True) if os.path.exists(path) else pd.DataFrame(new); df.to_parquet(path, index=False)
    tot = pd.read_parquet(path) if os.path.exists(path) else pd.DataFrame()
    print(json.dumps(dict(new_days_logged=len(new), total_days=len(tot), dates=[r['date'] for r in new]), indent=1))


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    arg = sys.argv[sys.argv.index('--date') + 1] if '--date' in sys.argv else None
    if stage == 'dry':
        dry()
    elif stage == 'run':
        run()
    elif stage == 'plan':
        plan(arg or next_session(today_et()))
    elif stage == 'log':
        log_forward()
    else:
        sys.exit('usage: one_trade_a_day.py dry | run | plan [--date YYYY-MM-DD] | log')
