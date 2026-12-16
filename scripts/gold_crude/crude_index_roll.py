"""Crude oil during the commodity-index roll (register row 515, prereg docs/CRUDE_INDEX_ROLL_PREREG_20261214.md; sections 2-5 are the spec).
Trade = SELL the front contract F, BUY the second N (one MCL each). Gain x = -(change in S) x 100 dollars, S = P(F) - P(N).
Counted (2, Holm 0.10, one-sided): T1 13:30 -> 14:30 ET on GSCI business days 5-9; T2 14:30 day 4 -> 14:30 day 9. Confirm = roll months 2015-01..2025-04 (ONE look).
Discovery 2009-01..2014-12 is described, not counted. Held back 2025-05-17 onward: never loaded (month 2025-05 and later are not built).
Stages: counts (availability only, NO outcome number), selftest (synthetic), run (the one real look; executed by the owner).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_index_roll.py <counts|selftest|run>"""
import json, os, subprocess, sys, glob
import numpy as np, pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'crude_index_roll_20261214'
PREREG, SCRIPT = 'docs/CRUDE_INDEX_ROLL_PREREG_20261214.md', 'scripts/gold_crude/crude_index_roll.py'
BARS = os.path.join(ROOT, 'scratch', 'stat_model', 'bars_1m')
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'index_roll')
ET = 'America/New_York'
MULT = 100.0                      # MCL: 100 barrels, dollars = $/bbl change x 100
COST, COST2 = 4.00, 6.00          # 2 legs x (2 x 0.50 commission + 1 tick 1.00); 2-tick-per-leg variant
STALE_MIN = 5                     # price older than this (minutes) -> day dropped
CONF = ('2015-01', '2025-04')     # counted roll months (whole months before 2025-05-17)
DISC = ('2009-01', '2014-12')     # described only
HALF = '2020-03'                  # confirm halves: 2015-01..2020-02 (62 months) | 2020-03..2025-04 (62 months)
TIMES = {'1330': (13, 30), '1427': (14, 27), '1430': (14, 30), '1431': (14, 31)}
MCODE = {'F': 1, 'G': 2, 'H': 3, 'J': 4, 'K': 5, 'M': 6, 'N': 7, 'Q': 8, 'U': 9, 'V': 10, 'X': 11, 'Z': 12}
KMAX = 16
SEC = 1_000_000_000


class Series:
    """One contract's closes inside 09:00-15:00 ET: bar END times (start + 1 min, cv-118), closes, and the ET dates with a bar in 09:00-14:30."""
    def __init__(self, idx_utc, close):
        et = pd.DatetimeIndex(idx_utc).tz_convert(ET); mod = et.hour * 60 + et.minute; keep = (mod >= 540) & (mod < 900)
        self.end = (pd.DatetimeIndex(idx_utc[keep]).as_unit('ns').asi8 + 60 * SEC); self.close = np.asarray(close, float)[keep]
        ok = (mod >= 540) & (mod < 870); self.days = np.unique(np.array(et[ok].tz_localize(None).normalize(), dtype='datetime64[D]'))


def price_at(s, when_ns):
    """Price at instant t = close of the bar STARTING at t-1min (END <= t), at most STALE_MIN old, else NaN."""
    when_ns = np.asarray(when_ns, np.int64); j = np.searchsorted(s.end, when_ns, side='right') - 1; jj = np.clip(j, 0, None)
    ok = (j >= 0) & (when_ns - s.end[jj] <= STALE_MIN * 60 * SEC)
    return np.where(ok, s.close[jj], np.nan)


def instants(dates, hh, mm):
    """ET wall-clock instants for each date -> UTC ns (zoneinfo via pandas tz; DST-correct)."""
    return np.array([pd.Timestamp(f'{str(d)[:10]} {hh:02d}:{mm:02d}').tz_localize(ET).tz_convert('UTC').as_unit('ns').value for d in dates], np.int64)


class RealBars:
    """Metadata for the per-contract parquet files; a contract's series is loaded on first use and cached (each file is small)."""
    def __init__(self):
        self.meta = {}
        for mp in sorted(glob.glob(os.path.join(BARS, 'CL*.meta.json'))):
            m = json.load(open(mp)); nm = os.path.basename(mp)[:-10]
            if m.get('status') != 'OK' or len(nm) != 5 or nm[2] not in MCODE or not os.path.exists(os.path.join(BARS, nm + '.parquet')): continue
            last = pd.Timestamp(m['last_utc']).tz_convert(ET).tz_localize(None).normalize()
            self.meta[nm] = dict(dm=(2000 + int(nm[3:]), MCODE[nm[2]]), last=np.datetime64(last.date(), 'D'))
        self.cache = {}

    def series(self, nm):
        if nm not in self.cache:
            d = pd.read_parquet(os.path.join(BARS, nm + '.parquet'), columns=['close']); self.cache[nm] = Series(d.index, d.close.to_numpy(float)); del d
        return self.cache[nm]


def nxt(dm): return (dm[0] + (dm[1] == 12), dm[1] % 12 + 1)


def select_month(bars, y, m):
    """F = nearest contract (by delivery) whose last bar is AFTER the 9th business day of month M, N = next delivery month. Business day = ET date in M with bars
    from BOTH contracts in 09:00-14:30. Returns (dict, None) or (None, reason)."""
    first = np.datetime64(f'{y:04d}-{m:02d}-01', 'D'); nxm = np.datetime64(f'{y + (m == 12):04d}-{m % 12 + 1:02d}-01', 'D')
    by_dm = {v['dm']: k for k, v in bars.meta.items()}
    cands = sorted((v['dm'], k) for k, v in bars.meta.items() if v['last'] >= first)[:4]
    if not cands: return None, 'no_contract'
    for dm, F in cands:
        N = by_dm.get(nxt(dm))
        if N is None: return None, 'N_missing'
        sF, sN = bars.series(F), bars.series(N); common = np.intersect1d(sF.days, sN.days); common = common[(common >= first) & (common < nxm)]
        if len(common) < 9: continue
        if bars.meta[F]['last'] > common[8]: return dict(month=f'{y:04d}-{m:02d}', F=F, N=N, dmF=dm, bdays=common), None
    return None, 'no_F'


def build_month(bars, y, m):
    """Select F/N and read S at 13:30, 14:27, 14:30, 14:31 ET for business days 1..KMAX (NaN where the day does not exist or the price is stale). Only prices, no differences."""
    mo, why = select_month(bars, y, m)
    if mo is None: return None, why
    sF, sN = bars.series(mo['F']), bars.series(mo['N']); bd = mo['bdays'][:KMAX]; P = {}
    for t, (hh, mm) in TIMES.items():
        w = instants(bd, hh, mm); fF = np.full(KMAX, np.nan); fN = np.full(KMAX, np.nan); fF[:len(bd)] = price_at(sF, w); fN[:len(bd)] = price_at(sN, w); P[t] = (fF, fN)
    mo['P'] = P; mo['nb'] = len(mo['bdays']); return mo, None


def month_range(a, b):
    y, m = int(a[:4]), int(a[5:])
    while f'{y:04d}-{m:02d}' <= b:
        yield y, m; y, m = (y + (m == 12), m % 12 + 1)


def build_all(bars, lo, hi):
    out, bad = [], {}
    for y, m in month_range(lo, hi):
        mo, why = build_month(bars, y, m)
        if mo is None: bad[f'{y:04d}-{m:02d}'] = why
        else: out.append(mo)
    return out, bad


def control_day(k, nb):
    """AMENDED 2026-12-14 before the look (prereg section 4a): control = the month's NON-roll business days, 1-4 and 10 onward, minus F's last 3 business days
    (expiry days, e.g. 2020-04-20 at -37 dollars, would dominate any average). Days 1-4 may carry front-running of the roll (works AGAINST a pass)."""
    return (k <= 4 or k >= 10) and k <= nb - 3


def t2_control(s1430, nb):
    """T2 control: 5 x the mean 14:30 -> 14:30 one-day x over consecutive control-day pairs (k -> k+1, both control days, both prices); NaN under 3 pairs."""
    v = [-(s1430[k] - s1430[k - 1]) * MULT for k in range(1, min(nb, KMAX)) if control_day(k, nb) and control_day(k + 1, nb) and np.isfinite(s1430[k]) and np.isfinite(s1430[k - 1])]
    return float(5 * np.mean(v)) if len(v) >= 3 else float('nan')


def tables(months):
    """Per-day (k = 5..16) and per-month tables. x = -(change in S) x 100: positive = the front weakened against the second."""
    D, M = [], []
    for mo in months:
        P = mo['P']; S = {t: P[t][0] - P[t][1] for t in P}; c4 = bool(S['1430'][3] < 0) if np.isfinite(S['1430'][3]) else None
        for k in range(1, KMAX + 1):
            i = k - 1
            D.append(dict(month=mo['month'], k=k, x30=-(S['1430'][i] - S['1330'][i]) * MULT, x27=-(S['1427'][i] - S['1330'][i]) * MULT, x31=-(S['1431'][i] - S['1330'][i]) * MULT,
                          f30=-(P['1430'][0][i] - P['1330'][0][i]) * MULT, exists=k <= mo['nb'], nb=mo['nb'], has_px=bool(np.all(np.isfinite([S['1330'][i], S['1430'][i]]))), odd=mo['dmF'][1] % 2 == 1, contango=c4))
        M.append(dict(month=mo['month'], F=mo['F'], N=mo['N'], nb=mo['nb'], t2=-(S['1430'][8] - S['1430'][3]) * MULT, t2c=t2_control(S['1430'], mo['nb']),
                      f_t2=-(P['1430'][0][8] - P['1430'][0][3]) * MULT, contango=c4, odd=mo['dmF'][1] % 2 == 1))
    return pd.DataFrame(D), pd.DataFrame(M)


def boot_p(v):
    v = np.asarray(v, float); return QV.stationary_boot_p(v) if len(v) >= 10 else float('nan')


def stat(mm, day_vals=None, half=HALF):
    """mm = one value per month (the unit of the bootstrap: days of one month are correlated, so T1 is aggregated to one mean per month before resampling; simpler than
    per-block lengths and keeps the one-sided p honest). day_vals = the day-level series (index = month) for the pooled mean x, the cost comparison and the halves;
    None for month-level tests."""
    mm = mm.dropna(); dv = mm if day_vals is None else day_vals.dropna(); v = mm.to_numpy(float)
    if len(v) == 0: return dict(n_months=0, n_days=0, mean=float('nan'), p_one=float('nan'), halves=[None, None])
    a, b = dv[dv.index < half], dv[dv.index >= half]; ci = QV.block_ci(v) if len(v) >= 10 else [None, None]
    return dict(n_months=int(len(v)), n_days=int(len(dv)), mean=float(dv.mean()), mean_month=float(v.mean()), p_one=boot_p(v), ci90=ci,
                halves=[float(a.mean()) if len(a) else None, float(b.mean()) if len(b) else None], n_halves=[int(len(a)), int(len(b))],
                by_year={int(y): round(float(g.mean()), 3) for y, g in dv.groupby(dv.index.str[:4])}, win=float((dv > 0).mean()),
                after_cost4=float(dv.mean() - COST), after_cost6=float(dv.mean() - COST2))


def diff_stat(a, c):
    """Event minus control per month on the months where both exist: one-sided p that the event beats its control."""
    d = (a.groupby(level=0).mean() - c.groupby(level=0).mean()).dropna(); v = d.to_numpy(float)
    return dict(n_months=int(len(v)), diff=float(v.mean()) if len(v) else None, p_one=boot_p(v))


def measure(months, lo, hi, half=HALF):
    """All counted and described lines for roll months lo..hi."""
    D, M = tables([mo for mo in months if lo <= mo['month'] <= hi]); res = dict(window=f'{lo}..{hi}', n_months=int(len(M)))
    ro, ct = D[D.k.between(5, 9)], D[[control_day(k, nb) for k, nb in zip(D.k, D.nb)]]; ser = lambda df, col: df.set_index('month')[col]; mg = lambda df, col: ser(df, col).groupby(level=0).mean()
    res['T1'] = stat(mg(ro, 'x30'), ser(ro, 'x30'), half); res['T1_control'] = stat(mg(ct, 'x30'), ser(ct, 'x30'), half); res['T1']['vs_control'] = diff_stat(ser(ro, 'x30'), ser(ct, 'x30'))
    Mi = M.set_index('month'); t2, t2c = Mi.t2, Mi.t2c
    res['T2'] = stat(t2, None, half); res['T2_control'] = stat(t2c, None, half); res['T2']['vs_control'] = diff_stat(t2, t2c)
    r = {}  # section 5, described only
    r['T1_exit_1427'] = stat(mg(ro, 'x27'), ser(ro, 'x27'), half); r['T1_exit_1431'] = stat(mg(ro, 'x31'), ser(ro, 'x31'), half)
    r['T1_per_day'] = {int(k): stat(mg(g, 'x30'), ser(g, 'x30'), half) for k, g in ro.groupby('k')}
    r['front_only_T1_flat_price'] = stat(mg(ro, 'f30'), ser(ro, 'f30'), half); r['front_only_T2_flat_price'] = stat(Mi.f_t2, None, half)
    bc = D[D.k.between(6, 10) & D.odd]; r['BCOM_days6_10_odd_delivery_T1'] = stat(mg(bc, 'x30'), ser(bc, 'x30'), half)
    for nm, flag in (('contango', True), ('backwardation', False)):
        g = ro[ro.contango == flag]; r[f'T1_{nm}_at_day4'] = stat(mg(g, 'x30'), ser(g, 'x30'), half); r[f'T2_{nm}_at_day4'] = stat(Mi[Mi.contango == flag].t2, None, half)
    res['described'] = r; return res


def judge(conf):
    """Prereg section 4/6. A test PASSES = Holm p <= 0.10, mean x > 0, both chronological halves > 0, AND beyond its control (diff > 0, p <= 0.10). PAYS = mean x > 4.00."""
    names = ['T1', 'T2']; hp = QV.holm([conf[n]['p_one'] if np.isfinite(conf[n]['p_one']) else 1.0 for n in names]); out = {}
    for n, h in zip(names, hp):
        r = conf[n]; vc = r['vs_control']; both = all(v is not None and v > 0 for v in r['halves'])
        beyond = bool(vc['diff'] is not None and vc['diff'] > 0 and np.isfinite(vc['p_one']) and vc['p_one'] <= 0.10)
        out[n] = dict(holm_p=float(h), mean_pos=bool(r['mean'] > 0), both_halves_pos=both, beyond_control=beyond, passes=bool(h <= 0.10 and r['mean'] > 0 and both and beyond),
                      pays_at_4=bool(r['mean'] > COST), pays_at_6=bool(r['mean'] > COST2))
    if out['T1']['passes']: out['reading'] = 'T1 PASSES AND PAYS (lead card, paper log, Sim1 MCL spread design note)' if out['T1']['pays_at_4'] else 'T1 PASSES, UNDER COST (parked as real; a resting-order version is next)'
    elif out['T2']['passes']: out['reading'] = 'T2 PASSES (personal-bucket lead only, paper log)'
    else: out['reading'] = 'NOT CONFIRMED (autopsy in the register; no rerun on other windows)'
    if out['T1']['passes'] and out['T2']['passes']: out['reading'] += ' | T2 ALSO PASSES (personal bucket lead)'
    return out


def counts_of(months, bad, lo, hi):
    """Availability only. No spread change, mean or p is computed or printed."""
    rows = {}
    for y in sorted({mo['month'][:4] for mo in months} | {k[:4] for k in bad}):
        ms = [mo for mo in months if mo['month'][:4] == y and lo <= mo['month'] <= hi]; bm = [k for k in bad if k[:4] == y and lo <= k <= hi]
        if not ms and not bm: continue
        r = dict(months_selected=len(ms), months_dropped=len(bm), dropped_reasons=sorted(set(bad[k] for k in bm)), t1_days_existing=0, t1_days_usable=0, t1_stale_dropped=0, t1_months_usable=0,
                 ctl_days_existing=0, ctl_days_usable=0, t2_months_usable=0, t2_ctl_months_usable=0, months_with_16_bdays=0)
        for mo in ms:
            P = mo['P']; ok = lambda k: bool(np.all([np.isfinite(P[t][j][k - 1]) for t in ('1330', '1430') for j in (0, 1)]))
            for k in range(5, 10): r['t1_days_existing'] += k <= mo['nb']; r['t1_days_usable'] += k <= mo['nb'] and ok(k); r['t1_stale_dropped'] += k <= mo['nb'] and not ok(k)
            for k in range(1, KMAX + 1):
                if k <= mo['nb'] and control_day(k, mo['nb']): r['ctl_days_existing'] += 1; r['ctl_days_usable'] += ok(k)
            r['t1_months_usable'] += any(k <= mo['nb'] and ok(k) for k in range(5, 10)); r['months_with_16_bdays'] += mo['nb'] >= 16
            r['t2_months_usable'] += bool(np.all([np.isfinite(P['1430'][j][i]) for j in (0, 1) for i in (3, 8)])); r['t2_ctl_months_usable'] += bool(np.isfinite(t2_control(P['1430'][0] - P['1430'][1], mo['nb'])))
        rows[y] = r
    return rows


def counts():
    bars = RealBars(); months, bad = build_all(bars, DISC[0], CONF[1]); res = dict(contracts_usable=len(bars.meta), discovery=counts_of(months, bad, *DISC), confirm=counts_of(months, bad, *CONF))
    res['total_months_selected'] = len(months); res['months_dropped'] = bad
    res['sample_pairs'] = {mo['month']: dict(F=mo['F'], N=mo['N'], business_days_in_month=mo['nb'], day9=str(mo['bdays'][8])) for mo in months if mo['month'] in ('2009-03', '2012-07', '2015-01', '2018-06', '2020-04', '2023-11', '2025-04')}
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run: the confirm months are spent once'
    assert CONF == ('2015-01', '2025-04') and DISC == ('2009-01', '2014-12') and HALF == '2020-03', 'window constants changed: nothing logged, nothing read'
    assert abs(COST - 4.00) < 1e-9 and abs(COST2 - 6.00) < 1e-9 and MULT == 100.0 and STALE_MIN == 5, 'cost / multiplier constants changed: nothing logged, nothing read'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2009-01..2025-04 (confirm 2015-01..2025-04 counted)', kind='EXPLORE', tests=2, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='crude index roll 20261214', label='Row 515: crude front-minus-second spread during the GSCI roll (business days 5-9): T1 13:30->14:30 ET on roll days, T2 14:30 day 4 -> 14:30 day 9; sell front buy second; 2 counted tests, Holm 0.10, one-sided; confirm 2015-01..2025-04'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged (the ref exists already): nothing read'; open(mk, 'w').write(str(lid))
    bars = RealBars(); months, bad = build_all(bars, DISC[0], CONF[1]); assert max(mo['month'] for mo in months) <= CONF[1]
    res = dict(look=int(open(mk).read().strip()), dropped_months=bad, discovery=measure(months, *DISC), confirm=measure(months, *CONF))
    json.dump(res, open(rp, 'w'), indent=1, default=str)  # saved BEFORE judging: from here the confirm months are spent
    res['verdict'] = judge(res['confirm']); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))
    for n in ('T1', 'T2'):
        v = res['verdict'][n]; print(f"VERDICT {n}: passes={v['passes']} holm_p={v['holm_p']:.4f} halves_pos={v['both_halves_pos']} beyond_control={v['beyond_control']} pays_at_4.00={v['pays_at_4']} pays_at_6.00={v['pays_at_6']}")
    print('READING: ' + res['verdict']['reading'])


# ------------------------------------------------------------------ synthetic world for the self-test
class SynthBars:
    """Monthly contracts (delivery month dm expires on the `exp_day`-th of the month before delivery); minute bars 09:00-14:59 ET on weekdays for the 3 months before expiry.
    Independent random walks per contract. Planted effect: the contract acting as F (dates in its expiry month) drifts down by roll_eff $/bbl over 13:30-14:30 on business days
    5-9 and ctl_eff on the non-roll days 1-4 and 10 on (the amended control) (the drift persists afterwards, so T2 sees the sum). only_before limits the planting to dates before that date (one-half-only effect)."""
    def __init__(self, lo=(2014, 8), hi=(2018, 3), roll_eff=0.0, ctl_eff=0.0, only_before=None, early_expiry=None, holes=(), drop_f=None, seed=5, exp_day=25, sd=0.004):
        rng = np.random.default_rng(seed); self.meta, self._s, early_expiry, y, m = {}, {}, early_expiry or {}, lo[0], lo[1]
        while (y, m) <= hi:
            ey, em = (y - (m == 1), (m - 2) % 12 + 1); exp = np.datetime64(f'{ey:04d}-{em:02d}-{exp_day:02d}', 'D'); exp = early_expiry.get((y, m), exp)
            self.meta[f'S{y}{m:02d}'] = dict(dm=(y, m), last=exp); y, m = nxt((y, m))
        for nm, v in self.meta.items():
            ey, em = (v['dm'][0] - (v['dm'][1] == 1), (v['dm'][1] - 2) % 12 + 1); t0 = np.datetime64(f'{ey:04d}-{em:02d}-01', 'D') - np.timedelta64(62, 'D'); days = pd.bdate_range(str(t0), str(v['last']))
            days = [d for d in days if np.datetime64(d.date(), 'D') not in holes]; idx_l, cl_l = [], []; walk = 60.0 + 0.05 * (v['dm'][0] * 12 + v['dm'][1] - 24000); cum = 0.0
            for d in days:
                dm = np.datetime64(d.date(), 'D'); k = 1 + len([x for x in pd.bdate_range(d.replace(day=1), d) if np.datetime64(x.date(), 'D') not in holes and x.month == d.month]) - 1
                st = pd.Timestamp(d.date()).tz_localize(ET) + pd.Timedelta(hours=9); idx = pd.date_range(st.tz_convert('UTC'), periods=360, freq='min'); step = rng.normal(0, sd, 360)
                inexp = (d.year, d.month) == (ey, em) and (only_before is None or dm < np.datetime64(only_before, 'D')); e = (roll_eff if 5 <= k <= 9 else ctl_eff if (k <= 4 or k >= 10) else 0.0) if inexp else 0.0
                prog = np.clip((np.arange(360) + 1 - 270) / 60.0, 0, 1); off = -(cum + e * prog) if inexp else 0.0; walk += step.sum(); path = walk - step.sum() + np.cumsum(step) + off; cum += e
                keep = np.ones(360, bool)
                if drop_f and nm == drop_f[0] and dm == np.datetime64(drop_f[1], 'D'): keep[(np.arange(360) >= 320) & (np.arange(360) < 345)] = False  # 14:20-14:44 start stamps missing
                idx_l.append(idx[keep]); cl_l.append(path[keep])
            self._s[nm] = Series(pd.DatetimeIndex(np.concatenate([i.as_unit("ns").asi8 for i in idx_l]).astype('datetime64[ns]')).tz_localize('UTC'), np.concatenate(cl_l))

    def series(self, nm): return self._s[nm]


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    lo, hi, half = '2015-01', '2017-12', '2016-07'
    chk('constants: cost 4.00 (and 6.00), 100 barrels, confirm 2015-01..2025-04, discovery 2009-01..2014-12, halves at 2020-03, stale limit 5 min',
        COST == 4.00 and COST2 == 6.00 and MULT == 100.0 and CONF == ('2015-01', '2025-04') and DISC == ('2009-01', '2014-12') and HALF == '2020-03' and STALE_MIN == 5)
    # money conversion through tables(): S falls 1.00 -> 0.95 over the hour = +5 dollars on the spread trade
    nan16 = np.full(KMAX, np.nan); P = {t: (nan16.copy(), nan16.copy()) for t in TIMES}; P['1330'][0][4], P['1330'][1][4] = 60.0, 59.0; P['1430'][0][4], P['1430'][1][4] = 59.95, 59.0
    Dm, _ = tables([dict(month='2016-04', F='a', N='b', nb=16, dmF=(2016, 5), P=P)]); chk('money: a 0.05 $/bbl fall of the spread = +5 dollars (x = -dS x 100); a 0.05 rise = -5', abs(Dm[Dm.k == 5].x30.iloc[0] - 5.0) < 1e-9)
    # bar-stamp pin (cv-118): the jump sits in the bar STARTING 14:30; the 14:30 price is the close of the bar starting 14:29
    idx = pd.date_range(pd.Timestamp('2016-03-07 09:00').tz_localize(ET).tz_convert('UTC'), periods=360, freq='min'); cl = np.full(360, 50.0); cl[330 - 0] = 99.0  # offset 330 = 14:30 start
    s = Series(idx, cl); w1430, w1431 = instants([np.datetime64('2016-03-07')], 14, 30), instants([np.datetime64('2016-03-07')], 14, 31)
    chk('bar stamp: a planted jump in the bar starting 14:30 is NOT in the 14:30 price (50) and IS in the 14:31 price (99)', price_at(s, w1430)[0] == 50.0 and price_at(s, w1431)[0] == 99.0)
    cl2 = cl.copy(); keep = np.ones(360, bool); keep[320:345] = False; s2 = Series(idx[keep], cl2[keep])
    chk('stale price: a last bar more than 5 minutes old gives NaN (14:30 with bars missing 14:20-14:44), a 4-minute-old price is kept (14:24)', np.isnan(price_at(s2, w1430)[0]) and np.isfinite(price_at(s2, instants([np.datetime64('2016-03-07')], 14, 24))[0]))
    W0 = SynthBars(); m0, bad0 = build_all(W0, lo, hi); sel = {mo['month']: mo for mo in m0}
    chk('F/N: in 2016-04 F = the contract delivering 2016-05 (expires 25 Mar..Apr after day 9), N = the next month', len(bad0) == 0 and sel['2016-04']['F'] == 'S201605' and sel['2016-04']['N'] == 'S201606' and sel['2016-04']['dmF'] == (2016, 5))
    We = SynthBars(early_expiry={(2016, 5): np.datetime64('2016-04-06', 'D')}); me, _ = build_all(We, '2016-04', '2016-04')
    chk('F/N: a contract whose last bar is BEFORE the 9th business day is skipped (April picks the following contract, F = 2016-06 delivery, N = 2016-07)', len(me) == 1 and me[0]['F'] == 'S201606' and me[0]['N'] == 'S201607')
    Wh = SynthBars(holes=(np.datetime64('2016-04-06', 'D'),)); mh, _ = build_all(Wh, '2016-04', '2016-04')
    chk('business days: a date with no bars from either contract is not counted (Apr 6 missing: day 5 = Apr 8, day 9 = Apr 14; without the hole day 5 = Apr 7)',
        str(mh[0]['bdays'][4]) == '2016-04-08' and str(mh[0]['bdays'][8]) == '2016-04-14' and str(sel['2016-04']['bdays'][4]) == '2016-04-07' and str(sel['2016-04']['bdays'][8]) == '2016-04-13')
    c0 = counts_of(m0, bad0, lo, hi); Wd = SynthBars(drop_f=('S201604', '2016-03-07')); md, _ = build_all(Wd, lo, hi); cd = counts_of(md, {}, lo, hi)
    chk('stale-price drop: one roll day with the front bars missing 14:20-14:44 is dropped and counted (usable days -1, stale-dropped 1 in 2016)',
        cd['2016']['t1_stale_dropped'] == 1 and cd['2016']['t1_days_usable'] == c0['2016']['t1_days_usable'] - 1 and c0['2016']['t1_stale_dropped'] == 0)
    R = SynthBars(roll_eff=0.05); mr, _ = build_all(R, lo, hi); rr = measure(mr, lo, hi, half); jr = judge(rr)
    chk('planted roll effect (front -0.05 $/bbl per roll day): T1 found with the POSITIVE sign (~+5 dollars, p <= 0.01) and beyond its control', rr['T1']['mean'] > 3 and rr['T1']['p_one'] <= 0.01 and rr['T1']['vs_control']['p_one'] <= 0.01 and rr['T1']['vs_control']['diff'] > 3)
    chk('planted roll effect: T2 found with the POSITIVE sign (~+25 dollars, p <= 0.01) and both halves positive', rr['T2']['mean'] > 15 and rr['T2']['p_one'] <= 0.01 and all(h > 0 for h in rr['T2']['halves']) and all(h > 0 for h in rr['T1']['halves']))
    chk('planted roll effect: judge says T1 PASSES, and PAYS only if mean > 4.00 (consistent with the printed mean)', jr['T1']['passes'] and jr['T1']['pays_at_4'] == (rr['T1']['mean'] > 4.0) and jr['T2']['passes'])
    N0 = measure(m0, lo, hi, half); jn = judge(N0)
    chk('no effect planted: neither test is significant (p > 0.05) and neither passes', N0['T1']['p_one'] > 0.05 and N0['T2']['p_one'] > 0.05 and not jn['T1']['passes'] and not jn['T2']['passes'] and 'NOT CONFIRMED' in jn['reading'])
    A = SynthBars(roll_eff=0.05, ctl_eff=0.05); ma, _ = build_all(A, lo, hi); ra = measure(ma, lo, hi, half); ja = judge(ra)
    chk('same effect on the control days too: T1 itself is significant but NOT beyond its control (diff p > 0.10), so it fails', ra['T1']['p_one'] <= 0.01 and ra['T1']['vs_control']['p_one'] > 0.10 and not ja['T1']['beyond_control'] and not ja['T1']['passes'] and not ja['T2']['passes'])
    C = SynthBars(roll_eff=0.0, ctl_eff=0.05); mc, _ = build_all(C, lo, hi); rc = measure(mc, lo, hi, half); jc = judge(rc)
    chk('effect only on the control days: the roll windows show nothing (T1/T2 p > 0.05), the control is large, nothing passes', rc['T1']['p_one'] > 0.05 and rc['T1_control']['mean'] > 3 and rc['T1']['vs_control']['diff'] < 0 and not jc['T1']['passes'] and not jc['T2']['passes'])
    chk('amended control days: 1-4 and 10 on, never 5-9, never the last 3 business days of the front contract (nb 15: day 12 in, 13 out)', [control_day(k, 15) for k in (1, 4, 5, 9, 10, 12, 13, 15)] == [True, True, False, False, True, True, False, False])
    H = SynthBars(roll_eff=0.05, only_before='2016-07-01'); mh2, _ = build_all(H, lo, hi); rh = measure(mh2, lo, hi, half); jh = judge(rh)
    chk('effect in the first half only: pooled mean positive and significant, second half ~0, so the halves rule fails T1 (T2 second half is pure noise, only checked smaller than the first)', rh['T1']['mean'] > 1 and rh['T1']['halves'][0] > 4 and abs(rh['T1']['halves'][1]) < 2.5 and not jh['T1']['both_halves_pos'] and not jh['T1']['passes'] and rh['T2']['halves'][0] > 2 * rh['T2']['halves'][1])
    fake = lambda mean, p, halves, dp, dd: dict(mean=mean, p_one=p, halves=halves, vs_control=dict(diff=dd, p_one=dp))
    j2 = judge(dict(T1=fake(3.0, 0.01, [3, 3], 0.02, 3.0), T2=fake(20.0, 0.30, [20, 20], 0.02, 5.0))); j3 = judge(dict(T1=fake(6.0, 0.01, [3, 3], 0.02, 3.0), T2=fake(20.0, 0.30, [20, -1], 0.02, 5.0)))
    chk('reading rule: T1 passing under 4.00 = parked under cost; T1 over 4.00 = passes and pays; Holm doubles the smaller p (0.01 -> 0.02)', 'UNDER COST' in j2['reading'] and 'AND PAYS' in j3['reading'] and abs(j2['T1']['holm_p'] - 0.02) < 1e-12 and not j2['T1']['pays_at_4'] and j3['T1']['pays_at_4'])
    chk('windows: no month after 2025-04 is ever built by the real stages (held back from 2025-05-17), and the confirm halves are 62 + 62 months', CONF[1] == '2025-04' and len(list(month_range(CONF[0], HALF))) - 1 == 62 and len(list(month_range(HALF, CONF[1]))) == 62)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
