"""Row 252 T3 (docs/BREADTH_LEADS_FORWARD_PREREG_20261202.md section 3): advance-decline speed -> T5A 2-hour move residual, FORWARD.

Definitions reuse the explore script (breadth_t5a_residual.py: scid loader, causal as-of, the ABV feature, 20-session rolling rank) and
the model's own target (t5_size.build_targets: y = log next-120-min range / ADR20). Forecast = the forward T5A log's `forecast`.
- default (nightly): COUNTS ONLY, never builds y: forward RTH points with a finite forecast and ABV, split by tercile.
- --read --look-id N: refuses unless look N is a FORWARD look of family breadth_leads_forward_20261202 (outcome_gate ledger check);
  then residual = y - forecast, one-sided 5-day block bootstrap of top-minus-bottom tercile mean > 0; writes
  scratch/breadth_forward/t3_read.json {rawP, diff, ...} for breadth_forward.mjs --read (Holm m = 3 there).
"""
import argparse, json, os, sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'mining'))
import breadth_t5a_residual as B  # noqa: E402
import t5_size as T5  # noqa: E402

FAMILY = 'breadth_leads_forward_20261202'
FWD_START = '2026-12-03'
RANK_FROM = '2026-10-15'                 # rank warm-up uses breadth at past decision times only (no outcomes)
OUT = os.path.join(ROOT, 'scratch', 'breadth_forward')
T5A_LOG = os.path.join(ROOT, 'scratch', 'stat_model', 'v3', 'forward', 'NQ_t5a_forecast.parquet')
PREREG = os.path.join(ROOT, 'docs', 'BREADTH_LEADS_FORWARD_PREREG_20261202.md')
READ_DATE = '2027-06-03'
MIN_N = 60


def features():
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/events_NQ.parquet'))
    ev = ev.reset_index().rename(columns={'index': 'eid'}) if 'eid' not in ev.columns else ev
    ev = ev[(ev.session == 'RTH') & (ev.trade_date >= RANK_FROM)].sort_values('decision_ts').copy()
    t = pd.DatetimeIndex(ev.decision_ts)
    abv = B.load_scid('ABVDIFF-NQ', pd.Timestamp(RANK_FROM, tz='UTC') - pd.Timedelta(days=2))
    a_now, a_ts = B.asof(abv, t)
    a_prev, p_ts = B.asof(abv, t - pd.Timedelta(minutes=15))
    etd = t.tz_convert('America/New_York').date
    same = (pd.DatetimeIndex(a_ts).tz_localize('UTC').tz_convert('America/New_York').date == etd) & \
           (pd.DatetimeIndex(p_ts).tz_localize('UTC').tz_convert('America/New_York').date == etd)
    ev['ABV'] = np.where(same, np.abs(a_now - a_prev), np.nan)
    days = sorted(ev.trade_date.unique())
    rk = np.full(len(ev), np.nan)
    vals, td = ev.ABV.values, ev.trade_date.values
    for i, day in enumerate(days):
        if i < 20:
            continue
        ref = vals[np.isin(td, days[i - 20:i])]
        ref = ref[np.isfinite(ref)]
        if len(ref) < 50:
            continue
        m = td == day
        rk[m] = np.searchsorted(np.sort(ref), vals[m]) / len(ref)
    ev['rA'] = rk
    return ev


def forward_points():
    if not os.path.exists(T5A_LOG):
        return pd.DataFrame()
    lg = pd.read_parquet(T5A_LOG, columns=['trade_date', 'decision_ts', 'forecast'])
    ev = features()
    # J205 fix 3: join on the decision TIME, never on eid (a row position in events_NQ.parquet, which is rebuilt nightly); eid is
    # taken from the current events file only to build the target with the model's own code
    lg['k'] = pd.to_datetime(lg.decision_ts, utc=True)
    ev['k'] = pd.to_datetime(ev.decision_ts, utc=True)
    if ev.k.duplicated().any():
        sys.exit('REFUSED: duplicate decision times in events_NQ')
    d = lg.merge(ev[['k', 'eid', 'rA', 'session']], on='k', how='inner')
    d = d[(d.session == 'RTH') & (pd.to_datetime(d.trade_date) >= pd.Timestamp(FWD_START)) & np.isfinite(d.forecast) & np.isfinite(d.rA)]
    return d


def counts():
    d = forward_points()
    out = dict(family=FAMILY, test='T3', points=int(len(d)), sessions=int(d.trade_date.nunique()) if len(d) else 0,
               top=int((d.rA >= 2 / 3).sum()) if len(d) else 0, bottom=int((d.rA <= 1 / 3).sum()) if len(d) else 0)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, 't3_summary.json'), 'w') as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out))


def one_sided_block_p(r, top, bot, days, n=3000, block=5, seed=252003):
    ud = np.array(sorted(set(days)))
    pos = {x: i for i, x in enumerate(ud)}
    di = np.array([pos[x] for x in days])
    obs = r[top].mean() - r[bot].mean()
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(len(ud) / block))
    st = []
    for _ in range(n):
        s = rng.integers(0, max(1, len(ud) - block + 1), size=nb)
        sel = np.concatenate([np.arange(x, min(x + block, len(ud))) for x in s])[:len(ud)]
        w = np.bincount(sel, minlength=len(ud))[di]
        a, b = (w * top).sum(), (w * bot).sum()
        if a and b:
            st.append((w * top * r).sum() / a - (w * bot * r).sum() / b)
    st = np.array(st)
    return float(obs), float(np.mean((st - st.mean()) >= obs)), [float(np.percentile(st, 5)), float(np.percentile(st, 95))]


def read(look_id):
    import outcome_gate as G
    today = pd.Timestamp.now(tz='America/New_York').date().isoformat()
    if today < READ_DATE:
        sys.exit(f'REFUSED: read date {READ_DATE} not reached ({today})')
    with open(PREREG) as f:
        if not any(l.startswith('Status: FROZEN') for l in f):
            sys.exit('REFUSED: prereg is not Status: FROZEN')
    row = G._db_look(look_id)
    if row is None or row['family'] != FAMILY or row['kind'] != 'FORWARD':
        sys.exit(f'REFUSED: look {look_id} is not a FORWARD look of {FAMILY}')
    d = forward_points()
    if not len(d):
        sys.exit('REFUSED: no forward T3 points')
    ev = pd.read_parquet(os.path.join(ROOT, 'scratch/stat_model/events_NQ.parquet'))
    ev = ev.reset_index().rename(columns={'index': 'eid'}) if 'eid' not in ev.columns else ev
    # the model's own target code (hr-022); bounded to recent dates (y needs only the forward window's next-120-min range)
    y = T5._build_grid_features('NQ', ev[ev.eid.isin(d.eid)], include_y=True, min_date=pd.Timestamp(FWD_START) - pd.Timedelta(days=10))
    d = d.merge(y[['eid', 'y']], on='eid', how='left')
    d = d[np.isfinite(d.y)]
    d['res'] = d.y - d.forecast
    top, bot = (d.rA >= 2 / 3).values, (d.rA <= 1 / 3).values
    if top.sum() < MIN_N or bot.sum() < MIN_N:
        sys.exit(f'REFUSED: T3 groups below {MIN_N} (top {int(top.sum())}, bottom {int(bot.sum())})')
    diff, p, ci90 = one_sided_block_p(d.res.values, top, bot, list(d.trade_date.astype(str)))
    out = dict(id='T3_ABV_T5A_RESIDUAL', look_id=int(look_id), diff=diff, rawP=p, ci90=ci90, n_top=int(top.sum()), n_bottom=int(bot.sum()),
               sessions=int(d.trade_date.nunique()), mean_res_top=float(d.res[top].mean()), mean_res_bottom=float(d.res[bot].mean()))
    with open(os.path.join(OUT, 't3_read.json'), 'w') as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--read', action='store_true')
    ap.add_argument('--look-id', type=int)
    a = ap.parse_args()
    if a.read:
        if not a.look_id:
            sys.exit('REFUSED: --read needs --look-id (logged by breadth_forward.mjs --read)')
        read(a.look_id)
    else:
        counts()
