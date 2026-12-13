"""Register row 470: inside-the-tussle entries after a tape-defined news shock minute vs on quiet tape (prereg docs/TUSSLE_NEWS_MINUTE_PREREG_20261212.md, A1).
Shock minute = an RTH minute starting :00 / :30 (09:30..15:30) whose NQ volume (all contracts summed, stat_model 1-minute bar cache) is >= the 95th
percentile of that same clock minute over the prior 250 sessions (>= 120 needed; the session is never in its own reference). An entry is AFTER NEWS
if a shock minute ENDED within the 60 minutes before its signal minute began and started no earlier than the box's first minute minus 30.
Trades: the explorer's row-467 inside set (313, NQ RTH, sealed + picker days out) exactly as published; the row-466 breakout set described only.
Look 1315 was logged at registration (one look; this script refuses a second run unless --force, which is logged as a new look).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_news_minute.py [--selftest] [--stampcheck]"""
import os, sys, re, glob, json, argparse, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'msm')): sys.path.insert(0, p)
import tug_of_war as T, tussle_scaled_bracket as TS, tussle_inside_losers_export as IL, backtest_explorer_export as BE, validate as V, store  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_news_minute')
SHOCK_MODS = list(range(570, 931, 30)); RTH0, RTH1 = 570, 960; REF, MINREF, PCT, LOOKBACK, PRE_BOX = 250, 120, 0.95, 60, 30
LOOK_ID = 1315; SEED = 20261212


def et_mod(sec):            # seconds since the 18:00 ET session open -> ET minute of day (cv-119)
    return (18 * 60 + np.asarray(sec) // 60) % 1440


# ---------------------------------------------------------------- volume per RTH minute, all NQ contracts summed (no outcome)
def load_volume(root='NQ'):
    cache = os.path.join(OUT, f'{root.lower()}_rth_minute_volume.parquet')     # NQ file name unchanged (row 470); ES added for row 472
    if os.path.exists(cache): return pd.read_parquet(cache)
    files = {}
    for d in ('bars_1m_vault', 'bars_1m'):                                   # bars_1m wins on a duplicate name
        for f in glob.glob(os.path.join(ROOT, 'scratch', 'stat_model', d, f'{root}*.parquet')):
            nm = os.path.basename(f)[:-8]
            if re.fullmatch(root + r'[HMUZ]\d\d', nm): files[nm] = f
    parts = []
    for nm, f in sorted(files.items()):
        x = pd.read_parquet(f, columns=['volume']); et = x.index.tz_convert('America/New_York'); mod = et.hour * 60 + et.minute
        k = np.asarray((mod >= RTH0) & (mod < RTH1) & (et.dayofweek < 5))
        if k.any(): parts.append(pd.DataFrame({'td': et[k].strftime('%Y-%m-%d'), 'mod': np.asarray(mod)[k], 'v': x.volume.to_numpy()[k]}))
    Vol = pd.concat(parts, ignore_index=True).groupby(['td', 'mod'], as_index=False).v.sum()
    os.makedirs(OUT, exist_ok=True); Vol.to_parquet(cache); return Vol


def stamp_check(Vol, n=12):
    """A1: cache minute stamps must be minute STARTS: lag-0 correlation with the tick store's start-stamped minute volume beats lag +-1."""
    store.TICKS = os.path.join(ROOT, 'scratch', 'msm', 'ticks')
    ds = sorted(f[:-8] for f in os.listdir(os.path.join(store.TICKS, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit() and '2023-04-01' <= f[:-8] <= '2026-11-30')
    ds = [d for d in ds if pd.Timestamp(d).dayofweek < 5]           # calendar-day files: a Sunday file holds only the evening, no session
    ds = [ds[i] for i in np.linspace(0, len(ds) - 1, n).astype(int)]; res = []
    for d in ds:
        s = store.load_session(d)
        if s is None: continue
        m = store.minute_bars(s); tv = pd.Series(m.v.to_numpy(float), index=et_mod(m.index.to_numpy())); tv = tv[(tv.index >= RTH0) & (tv.index < RTH1)]
        cv = Vol[Vol.td == d].set_index('mod').v.reindex(range(RTH0, RTH1)).astype(float); tv = tv.reindex(range(RTH0, RTH1))
        ok = cv.notna() & tv.notna()
        c = lambda lag: float(np.corrcoef(cv.shift(lag)[ok & cv.shift(lag).notna()], tv[ok & cv.shift(lag).notna()])[0, 1])  # noqa: E731
        res.append({'d': d, 'c0': c(0), 'c_next': c(-1), 'c_prev': c(1), 'ratio': float(cv[ok].sum() / tv[ok].sum())})
    R = pd.DataFrame(res); passed = bool(len(R) >= 8 and (R.c0 > 0.95).all() and (R.c0 > R.c_next).all() and (R.c0 > R.c_prev).all())
    return passed, R


def shock_table(Vol):
    X = Vol[Vol['mod'].isin(SHOCK_MODS)].pivot(index='td', columns='mod', values='v').reindex(columns=SHOCK_MODS).sort_index()
    sess = sorted(Vol.td.unique()); X = X.reindex(sess); A = X.to_numpy(float); thr = np.full(A.shape, np.nan)
    for j in range(A.shape[1]):
        for i in range(A.shape[0]):
            prior = A[max(0, i - REF):i, j]; prior = prior[np.isfinite(prior)]
            if len(prior) >= MINREF: thr[i, j] = np.quantile(prior, PCT)
    shock = np.isfinite(A) & np.isfinite(thr) & (A >= thr)
    rows = [{'td': sess[i], 'mod': SHOCK_MODS[j]} for i, j in zip(*np.nonzero(shock))]
    return pd.DataFrame(rows, columns=['td', 'mod']), {d: i for i, d in enumerate(sess)}


def flag(tm, wsm, shocks):
    """tm = signal minute (ET minute of day), wsm = box first minute; shocks = this session's shock-minute starts. A shock minute m ends at m + 1."""
    return any((m + 1 <= tm) and (m + 1 >= tm - LOOKBACK) and (m >= wsm - PRE_BOX) for m in shocks)


def boot_diff(td, x, g, reps=4000, seed=SEED):
    df = pd.DataFrame({'td': td, 'x': np.asarray(x, float), 'g': np.asarray(g, bool)})
    S1 = df[df.g].groupby('td').x.sum(); N1 = df[df.g].groupby('td').x.size(); S0 = df[~df.g].groupby('td').x.sum(); N0 = df[~df.g].groupby('td').x.size()
    days = sorted(df.td.unique()); S1, N1, S0, N0 = (s.reindex(days).fillna(0).to_numpy(float) for s in (S1, N1, S0, N0))
    obs = S1.sum() / N1.sum() - S0.sum() / N0.sum()
    idx = V._stationary_idx(len(days), 5, reps, np.random.default_rng(seed))
    with np.errstate(all='ignore'): bd = S1[idx].sum(1) / N1[idx].sum(1) - S0[idx].sum(1) / N0[idx].sum(1)
    bd = bd[np.isfinite(bd)]
    return {'diff': float(obs), 'p_one_sided': float(np.mean(bd <= 0)), 'ci90': [float(np.quantile(bd, 0.05)), float(np.quantile(bd, 0.95))]}


def describe(x, adr):
    x = np.asarray(x, float)
    return {'n': int(len(x)), 'mean': float(x.mean()) if len(x) else None, 'win': float((x > 0).mean()) if len(x) else None,
            'mean_adr': float(np.mean(x / np.asarray(adr, float))) if len(x) else None, 'total': float(x.sum())}


def trades(kind, shocks_by_day, sidx):
    q = IL.quantiles(); rp = BE.picker_days(); out = []
    for w in BE.WINS:
        R, Dd = BE.inside_rows(w, q) if kind == 'inside' else BE.breakout_rows(w)
        R = R[~R.td.isin(rp)]
        for r in R.itertuples():
            sec = Dd[r.td]['sec']; tm = int(et_mod(sec[int(r.e) - 1])); wsm = int(et_mod(int(r.ws) * 60))
            i = sidx.get(r.td)
            ref_ok = i is not None and i >= MINREF
            out.append({'win': w, 'td': r.td, 'tm': tm, 'em': tm + 1, 'net': float(r.ref), 'adr': float(r.adr), 'ref_ok': ref_ok,
                        'after': bool(ref_ok and flag(tm, wsm, shocks_by_day.get(r.td, []))),
                        'only930': bool(ref_ok and flag(tm, wsm, [m for m in shocks_by_day.get(r.td, []) if m == 570]) and not flag(tm, wsm, [m for m in shocks_by_day.get(r.td, []) if m != 570]))})
    return pd.DataFrame(out)


def report(A, with_test):
    B = A[A.ref_ok]; res = {'n_all': int(len(A)), 'n_no_reference': int((~A.ref_ok).sum()), 'n_after': int(B.after.sum()), 'n_quiet': int((~B.after).sum())}
    res['after'] = describe(B[B.after].net, B[B.after].adr); res['quiet'] = describe(B[~B.after].net, B[~B.after].adr)
    if with_test:
        res['P1'] = boot_diff(B.td, B.net, B.after); res['underpowered'] = res['n_after'] < 30
        res['verdict'] = 'UNDERPOWERED' if res['underpowered'] else ('PASS' if res['P1']['p_one_sided'] <= 0.05 else ('NOT SHOWN (gap > 0)' if res['P1']['diff'] > 0 else 'FAIL (gap <= 0)'))
    res['by_window'] = {w: {'after': describe(g[g.after].net, g[g.after].adr), 'quiet': describe(g[~g.after].net, g[~g.after].adr)} for w, g in B.groupby('win')}
    h = B[(B.em >= 600) & (B.em < 660)]
    res['hour_10'] = {'after': describe(h[h.after].net, h[h.after].adr), 'quiet': describe(h[~h.after].net, h[~h.after].adr)}
    res['flag_from_0930_only'] = describe(B[B.only930].net, B[B.only930].adr)
    res['after_not_0930_only'] = describe(B[B.after & ~B.only930].net, B[B.after & ~B.only930].adr)
    return res


def selftest():
    ok = []
    ok.append(('shock 10:00 ends 10:01, signal 10:30 -> flagged', flag(630, 600, [600])))
    ok.append(('shock in the signal minute itself -> not flagged', not flag(630, 600, [630])))
    ok.append(('shock ended 61 min before -> not flagged', not flag(662, 600, [600])))
    ok.append(('shock ended exactly 60 min before -> flagged', flag(661, 600, [600])))
    ok.append(('shock before box start - 30 -> not flagged', not flag(700, 680, [640])))
    ok.append(('et_mod: slot 930 = 09:30', int(et_mod(930 * 60)) == 570))
    rng = np.random.default_rng(1); td = np.repeat([f'd{i:03d}' for i in range(200)], 2); g = np.tile([True, False], 200); x = rng.normal(0, 1, 400) + np.where(g, 1.0, 0.0)
    b = boot_diff(td, x, g, reps=1000); ok.append(('boot_diff finds a +1 gap', abs(b['diff'] - 1) < 0.3 and b['p_one_sided'] < 0.01))
    b0 = boot_diff(td, rng.normal(0, 1, 400), g, reps=1000); ok.append(('boot_diff null p not tiny', b0['p_one_sided'] > 0.01))
    Vol = pd.DataFrame({'td': [f'x{i:04d}' for i in range(200)], 'mod': 600, 'v': np.r_[rng.uniform(90, 110, 199), 1000.0]})
    S, _ = shock_table(Vol); fl = set(S.td)
    ok.append(('shock_table: spike flagged, none before 120 sessions, ~5% of the rest', 'x0199' in fl and not any(int(t[1:]) < MINREF for t in fl) and len(fl - {'x0199'}) <= 12))
    for n, v in ok: print('PASS' if v else 'FAIL', n)
    print(f'{sum(v for _, v in ok)}/{len(ok)}'); return all(v for _, v in ok)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--selftest', action='store_true'); ap.add_argument('--stampcheck', action='store_true'); ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    if not selftest() or a.selftest: return
    os.makedirs(OUT, exist_ok=True); Vol = load_volume(); print('volume rows', len(Vol), 'sessions', Vol.td.nunique(), Vol.td.min(), Vol.td.max(), flush=True)
    passed, R = stamp_check(Vol); print(R.round(3).to_string(), '\nstamp check', 'PASS' if passed else 'FAIL', flush=True)
    if not passed: sys.exit('stamp check failed: cache minutes are not start-stamped as assumed; stop (prereg A1)')
    S, sidx = shock_table(Vol); print('shock minutes', len(S), 'by clock', S.groupby('mod').size().to_dict(), flush=True)
    if a.stampcheck: return
    resf = os.path.join(OUT, 'result.json')
    if os.path.exists(resf) and not a.force: sys.exit('result.json exists: the one look (1315) is spent; --force logs a new look')
    look = LOOK_ID
    if a.force:
        lk = {'family': 'tussle_news_minute_20261212', 'dataWindow': 'rows 466/467 NQ RTH trades minus sealed, minus picker days; tape shock-minute flag', 'kind': 'EXPLORE', 'tests': 1,
              'label': 'Row 470 rerun (--force)', 'script': 'scripts/tape_state/tussle_news_minute.py', 'prereg': 'docs/TUSSLE_NEWS_MINUTE_PREREG_20261212.md', 'claimSlug': 'tussle_news_minute_20261212'}
        look = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1]
    sbd = S.groupby('td')['mod'].apply(list).to_dict(); res = {'look': look, 'stamp_check': R.to_dict('records'), 'shock_by_clock': {int(k): int(v) for k, v in S.groupby('mod').size().items()}}
    for kind in ('inside', 'breakout'):
        A = trades(kind, sbd, sidx); A.to_parquet(os.path.join(OUT, f'{kind}_flags.parquet')); res[kind] = report(A, kind == 'inside')
    json.dump(res, open(resf, 'w'), indent=1, default=float); print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
