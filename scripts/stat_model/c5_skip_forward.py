"""Row 258 / mining C5 FORWARD paper arm: SKIP fires whose fresh same-hour T5A forecast is top-tercile (prereg
docs/SIZE_SKIP_FORWARD_PREREG_20261203.md). NO ORDERS, ever: a paper replay of the live-parity B0 book.

Each night (stat-forward, after forward_size_t5a appends NQ_t5a_forecast.parquet):
  1. Forecast table = the T5A walk-forward predictions to 2026-11-30 (t5a_preds_NQ fold 2026) + the nightly forward forecasts
     (v3/forward/NQ_t5a_forecast.parquet); identical on overlap (replay parity 0.0, 2026-12-03). Structural / short-session NaN skipped.
  2. pct_hour of each forecast = its share above the same-ET-hour forecasts of the prior 60 trade dates (>= 30 of them), the
     setup_size_forecast.py (row 241) definition, re-derived here and checked against it by --parity.
  3. Fires = unified_account.build (the B0 card engine, every live gate). A fire's forecast = the latest event with
     decision_ts <= floor(fired_at, 1 min) of the SAME trade date and at most 60 min old (fresh). Pool = forward fires not DEMOTED /
     SIM1_REFUSED / GUARD_EXPANSION_FADE / blind-masked, with a fresh forecast and a pct_hour.
  4. SKIP = pool fires with pct_hour >= 2/3; BASE = the card book; 20 TWINS = block permutations of the rule's per-session skip counts
     over consecutive 5-session blocks from FORWARD_START (same count per block, same clustering shape, random day; see twin_ids).
     Skips run through build's default-off extra_stand_down_ids hook (after every live gate).
  5. Per session s: y_s = mean_k |TWIN_k,s| - |SKIP_s| (the swing the rule removes BEYOND random skipping of the same number of
     fires; |BASE| - |SKIP| alone is positive for ANY skip, design fix 2026-12-03). outcome_gate.score_arm(y, SHAPE, bar=80, n_max):
     PASS at e >= 80 (class B in a K = 8 cohort at q 0.10). The e-path goes to the hidden store; only the verdict and counts come out.
  6. At PASS or at N_max (the read): mean(SKIP - BASE) per session with a 5-session block bootstrap 90% interval; the rule fails the
     'same mean' condition if the whole interval is below 0.

Outputs: scratch/stat_model/c5_skip_forward/series.parquet (chmod 600, never printed: blind until the verdict),
         scratch/stat_model/c5_skip_forward/summary.json (COUNTS ONLY: sessions, fires, skips, pool, verdict).
Usage: scratch/.venv/bin/python -W ignore scripts/stat_model/c5_skip_forward.py [--dry] [--parity] [--as-of YYYY-MM-DD]
  --dry     counts only, no scoring (works before the first forward session)
  --parity  re-derives row 241's pct_hour on the history window and asserts equality (no outcomes read)"""
import argparse, datetime, json, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
OUT_DIR = os.path.join(SM, 'c5_skip_forward')
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'mining'))

FAMILY = 'size_skip_forward_20261203'
PREREG = 'docs/SIZE_SKIP_FORWARD_PREREG_20261203.md'
FORWARD_START = '2026-12-04'           # first session wholly after the freeze (Globex opens 2026-12-03 18:00 ET)
LOOK_ID = None                         # set at freeze: the registration look (one ledger look, reused nightly; anytime-valid)
N_MAX = None                           # set at freeze from size_skip_design_series (p80 sessions to the bar)
BAR = 80.0
SHAPE = None                           # set at freeze from size_skip_power.py (the faster CALIBRATED registered shape)
REF_SESSIONS, MIN_REF, MAX_AGE_MIN, TOP = 60, 30, 60, 2 / 3
N_TWINS, TWIN_SEED, TWIN_BLOCK = 20, 3000, 5
GATED = ('DEMOTED', 'SIM1_REFUSED', 'GUARD_EXPANSION_FADE')
ET = 'America/New_York'


def forecast_table():
    """All NQ T5A forecasts with decision_ts (UTC), trade date (str), ET hour, value. History fold 2026 + forward nightly file."""
    p = pd.read_parquet(os.path.join(SM, 'v3', 't5a_preds_NQ.parquet'), columns=['eid', 'trade_date', 'pred_model', 'fold'])
    p = p[p['fold'].astype(str) == '2026']
    ev = pd.read_parquet(os.path.join(SM, 'events_NQ.parquet'), columns=['decision_ts'])
    h = pd.DataFrame({'decision_ts': pd.to_datetime(ev.loc[p['eid'], 'decision_ts'].to_numpy(), utc=True),
                      'td': pd.to_datetime(p['trade_date']).dt.strftime('%Y-%m-%d').to_numpy(), 'f': p['pred_model'].to_numpy(float)})
    fp = os.path.join(SM, 'v3', 'forward', 'NQ_t5a_forecast.parquet')
    if os.path.exists(fp):
        w = pd.read_parquet(fp)
        w = w[w['forecast_reason'].isna() & np.isfinite(w['forecast'].astype(float))]
        w = pd.DataFrame({'decision_ts': pd.to_datetime(w['decision_ts'], utc=True),
                          'td': pd.to_datetime(w['trade_date']).dt.strftime('%Y-%m-%d'), 'f': w['forecast'].astype(float)})
        h = pd.concat([h, w[w['td'] > h['td'].max()]], ignore_index=True)   # forward rows only after the history ends
    h = h[np.isfinite(h['f'])].sort_values('decision_ts').reset_index(drop=True)
    h['decision_ts'] = h['decision_ts'].dt.as_unit('us')
    h['hour'] = h['decision_ts'].dt.tz_convert(ET).dt.hour.astype(int)
    return h


def add_pct_hour(h):
    """pct_hour per forecast: share of the same-hour forecasts of the prior REF_SESSIONS trade dates strictly below it (>= MIN_REF)."""
    tds = sorted(h['td'].unique()); pos = {d: i for i, d in enumerate(tds)}
    by = {k: g['f'].to_numpy(float) for k, g in h.groupby(['td', 'hour'])}
    out = np.full(len(h), np.nan); cache = {}
    for i, (td, hr, f) in enumerate(zip(h['td'].to_numpy(), h['hour'].to_numpy(), h['f'].to_numpy(float))):
        key = (td, hr)
        if key not in cache:
            j = pos[td]; parts = [by[(d, hr)] for d in tds[max(0, j - REF_SESSIONS):j] if (d, hr) in by]
            cache[key] = np.concatenate(parts) if parts else np.array([])
        ref = cache[key]
        if len(ref) >= MIN_REF:
            out[i] = float(np.sum(ref < f) / len(ref))
    h = h.copy(); h['pct_hour'] = out
    return h


def attach(fires, h):
    """Latest forecast with decision_ts <= floor(fired_at, 1 min), same trade date, <= MAX_AGE_MIN old (cv-010, hr-020)."""
    f = fires[['id', 'eff_session_date', 'fired_at']].copy()
    f['sd'] = f['eff_session_date'].astype(str)
    f['t_floor'] = pd.to_datetime(f['fired_at'], format='ISO8601').dt.tz_localize(ET).dt.tz_convert('UTC').dt.floor('1min').dt.as_unit('us')
    f = f.sort_values('t_floor')
    m = pd.merge_asof(f, h[['decision_ts', 'td', 'f', 'pct_hour']], left_on='t_floor', right_on='decision_ts', direction='backward',
                      tolerance=pd.Timedelta(minutes=MAX_AGE_MIN))
    ok = (m['td'] == m['sd']) & m['pct_hour'].notna()
    m.loc[~ok, ['f', 'pct_hour']] = np.nan
    return m.set_index('id').reindex(fires['id'].to_numpy())


def last_complete_session(now_et):
    d = now_et.date()
    return d.isoformat() if now_et.hour * 60 + now_et.minute >= 16 * 60 + 15 else (d - datetime.timedelta(days=1)).isoformat()


def twin_ids(sessions, pool_by_s, n_by_s, k, block=TWIN_BLOCK, seed=TWIN_SEED):
    """Twin k = BLOCK-PERMUTATION of the rule's per-session skip counts (2026-12-03 design, after two failed twins: day-matched twins
    skip nearly the same fires on the rule's big days; fraction-borrowed twins skipped 3x the rule's count in a calm week).
    `sessions` (ordered) is cut into consecutive blocks of `block` from its first session. In each block: shuffle which session gets
    which of the rule's counts, cap each at that session's pool, hand any excess to random sessions of the block with room, then skip
    that many random pool fires per session. So per block: the twin's total == the rule's total (exactly, whenever the block's pool
    allows), the rule's clustering shape is kept (most sessions none, some nearly all), only the CHOICE OF DAY (and of fires) is
    random. The evidence score sums 5- or 10-session blocks aligned to the same start, so its blocks are count-matched.
    Seed (seed + k, first session of the block as yyyymmdd): a complete block's draw never changes. Pure: no outcomes."""
    ids = []
    for b0 in range(0, len(sessions), block):
        blk = list(sessions[b0:b0 + block])
        rng = np.random.default_rng([seed + k, int(blk[0].replace('-', ''))])
        cnt = np.array([int(n_by_s.get(s, 0)) for s in blk])
        cap = np.array([len(pool_by_s.get(s, ())) for s in blk])
        t = cnt[rng.permutation(len(blk))]
        c = np.minimum(t, cap)
        rest = int(t.sum() - c.sum())
        while rest > 0 and (cap - c).sum() > 0:
            j = rng.choice(np.where(cap - c > 0)[0]); c[j] += 1; rest -= 1
        for s_, m in zip(blk, c):
            if m:
                ids += rng.choice(pool_by_s[s_], size=int(m), replace=False).tolist()
    return ids


def parity():
    """Row 241's pct_hour (setup_size_forecast.load_population_and_forecasts) vs this module's, on the history window. No outcomes."""
    sys.path.insert(0, os.path.join(HERE, 'next_tests'))
    import setup_size_forecast as S
    m, *_ = S.load_population_and_forecasts()
    h = add_pct_hour(forecast_table())
    a = attach(m[['id', 'eff_session_date', 'fired_at']], h)
    # row 241 joins within 120 min; compare on fires both call fresh (<= 60 min) and scored
    both = m.set_index('id')
    fresh = (both['age_min'] <= MAX_AGE_MIN) & both['pct_hour'].notna()
    x, y = both.loc[fresh, 'pct_hour'].to_numpy(float), a.loc[both.index[fresh], 'pct_hour'].to_numpy(float)
    ok = np.isfinite(y)
    diff = float(np.nanmax(np.abs(x[ok] - y[ok]))) if ok.any() else float('nan')
    print(json.dumps(dict(fires_fresh_scored=int(fresh.sum()), matched=int(ok.sum()), missing=int((~ok).sum()), max_abs_diff=diff)))
    assert ok.mean() > 0.99 and diff < 1e-12, 'pct_hour parity FAILED'
    print('PARITY PASS: pct_hour identical to row 241 on the history window')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); ap.add_argument('--parity', action='store_true')
    ap.add_argument('--as-of'); ap.add_argument('--test-start', help='--dry / --plumbing only: count from this session instead of FORWARD_START')
    ap.add_argument('--plumbing', help='LOOK_ID of a 0-test plumbing look (family size_skip_forward_20261203), pre-forward window only')
    a = ap.parse_args()
    global FORWARD_START, OUT_DIR, LOOK_ID, N_MAX, SHAPE
    hidden = None
    if a.test_start:
        if not (a.dry or a.plumbing): sys.exit('--test-start needs --dry (counts only) or --plumbing LOOK_ID')
        FORWARD_START = a.test_start
    if a.plumbing:                           # end-to-end plumbing on PRE-forward sessions only, own look, own dirs; verdict only
        if not a.test_start or not a.as_of or a.as_of >= '2026-12-04': sys.exit('--plumbing needs --test-start and --as-of before 2026-12-04')
        OUT_DIR = OUT_DIR + '_plumbing'; LOOK_ID, N_MAX, SHAPE = int(a.plumbing), 10, 'left'
        hidden = os.path.join(ROOT, 'scratch', 'mining', 'hidden_plumbing')
    if a.parity:
        return parity()
    import unified_account as UA
    now = pd.Timestamp.now(tz=ET)
    last = a.as_of or last_complete_session(now)
    os.makedirs(OUT_DIR, exist_ok=True)
    summ = dict(family=FAMILY, prereg=PREREG, forward_start=FORWARD_START, last_session=last, generated=now.isoformat(timespec='seconds'))
    if last < FORWARD_START:
        summ.update(state='WAITING', sessions=0)
        json.dump(summ, open(os.path.join(OUT_DIR, 'summary.json'), 'w'), indent=1); print(json.dumps(summ)); return 0
    h = add_pct_hour(forecast_table())
    we = (pd.Timestamp(last) + pd.Timedelta(days=1)).strftime('%Y-%m-%d')
    refusals = UA.load_sim1_refusals(refresh=False)
    C = UA.build_context(we)
    base, days = UA.build(we, refusals=refusals, C=C)
    fw = base['eff_session_date'].astype(str)
    fwd = (fw >= FORWARD_START) & (fw <= last)
    att = attach(base, h)
    t_et = pd.to_datetime(base['fired_at'], format='ISO8601')
    hm = t_et.dt.hour * 60 + t_et.dt.minute
    in_pool_all = (base['direction'].isin(['LONG', 'SHORT']) & base['session'].isin(['RTH', 'GLOBEX'])
               & ~base['b0_reason'].isin(GATED) & ~base['b0_reason'].astype(str).str.contains('BLIND')
               & ~t_et.dt.hour.isin([16, 17]) & ~((hm >= 570) & (hm < 575))).to_numpy() & att['pct_hour'].notna().to_numpy()
    allp = base.loc[in_pool_all, ['id']].assign(sd=fw[in_pool_all].to_numpy(), pct=att['pct_hour'].to_numpy()[in_pool_all])
    allp = allp[allp['sd'] <= last]
    in_pool = in_pool_all & fwd.to_numpy()
    pool = allp[allp['sd'] >= FORWARD_START]
    skip = pool[pool['pct'] >= TOP]
    n_by_s = skip.groupby('sd').size()
    pool_by_s = {s: np.sort(g['id'].to_numpy()) for s, g in pool.groupby('sd')}
    sess = [d for d in days if FORWARD_START <= str(d) <= last]
    sess_part = base.set_index('id')['session']
    summ['skips_by_part'] = {str(k): int(v) for k, v in sess_part.reindex(skip['id']).value_counts().items()}
    summ.update(state='COUNTING', sessions=len(sess), fires_forward=int(fwd.sum()), pool=int(len(pool)), skips=int(len(skip)),
                sessions_with_skips=int(len(n_by_s)), fires_without_fresh_forecast=int((fwd.to_numpy() & ~att['pct_hour'].notna().to_numpy()).sum()))
    if a.dry or LOOK_ID is None or N_MAX is None or SHAPE is None:
        summ['note'] = 'dry / not frozen: counts only, no scoring'
        json.dump(summ, open(os.path.join(OUT_DIR, 'summary.json'), 'w'), indent=1); print(json.dumps(summ)); return 0

    def daily(f):
        return f.groupby(f['eff_session_date'].astype(str))['pnl_unified'].sum().reindex([str(d) for d in sess], fill_value=0.0)
    B = daily(base)
    K = daily(UA.build(we, refusals=refusals, C=C, extra_stand_down_ids=skip['id'].tolist())[0])
    tw = {k: twin_ids([str(d) for d in sess], pool_by_s, n_by_s.to_dict(), k) for k in range(N_TWINS)}
    T = pd.DataFrame({k: daily(UA.build(we, refusals=refusals, C=C, extra_stand_down_ids=tw[k], extra_reason='GUARD_SIZE_SKIP_TWIN')[0])
                      for k in range(N_TWINS)})
    twin_mean_skips = float(np.mean([len(v) for v in tw.values()]))
    summ.update(rule_skips=int(len(skip)), twin_mean_skips=round(twin_mean_skips, 1),
                skip_count_ratio=None if twin_mean_skips == 0 else round(len(skip) / twin_mean_skips, 3))
    y = (T.abs().mean(axis=1) - K.abs()).to_numpy(float)        # swing the rule removes BEYOND random skipping of the same count
    ser = pd.DataFrame({'BASE': B, 'SKIP': K, 'y': y}).join(T.add_prefix('TWIN_'))
    sp = os.path.join(OUT_DIR, 'series.parquet'); ser.to_parquet(sp); os.chmod(sp, 0o600)
    import outcome_gate as OG
    fires_per_s = pool.groupby('sd').size().reindex(ser.index, fill_value=0).to_numpy()
    v = OG.score_arm(OG.OutcomeSeries(y, FAMILY, look_id=LOOK_ID, fires=fires_per_s), SHAPE, BAR, N_MAX,
                     **({'hidden_dir': hidden} if hidden else {}))
    summ.update(state='SCORED', verdict=v['verdict'], scored_sessions=v['sessions'], n_max_sessions=N_MAX, bar=BAR)
    if v['verdict'] == 'PASSED' and summ['skip_count_ratio'] is not None and summ['skip_count_ratio'] > 1.25:
        summ['verdict_note'] = 'HELD for the user: the rule skipped > 1.25 x the twins (possible skip-count effect, prereg section 9 item 4)'
    if v['verdict'] in ('PASSED', 'PARKED'):                       # the read: the same-mean condition, now revealed
        d = (K - B).to_numpy(float); n = len(d); rng = np.random.default_rng(258); bs = []
        for _ in range(4000):
            idx = np.concatenate([np.arange(s, min(s + 5, n)) for s in rng.integers(0, n, size=int(np.ceil(n / 5)))])[:n]
            bs.append(d[idx].mean())
        lo, hi = np.quantile(bs, [0.05, 0.95])
        summ['mean_diff_skip_minus_base'] = dict(mean=round(float(d.mean()), 2), ci90=[round(float(lo), 2), round(float(hi), 2)],
                                                 same_mean_ok=bool(hi >= 0))
    json.dump(summ, open(os.path.join(OUT_DIR, 'summary.json'), 'w'), indent=1); print(json.dumps(summ))
    return 0


if __name__ == '__main__':
    sys.exit(main())
