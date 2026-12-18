"""Register row 605 (family nq_leads_es_1000_20261215, ONE counted test; plan docs/NQ_LEADS_ES_1000_VAULT_PREREG_20261215.md). The user 2026-12-15 ~22:20 ET, asked
"pre-register the NQ-leads-ES long and spend one look on the 2010-16 vault?": "Dont wait on me please work through all of this".
NQ LEADS ES AT 10:00: when NQ is up from the 09:30 open at 10:00 while ES is down, is long NQ from 10:00 to 15:55 better than on days both were up?
Found by Gemini's 10-year scan (research_notes/gemini_es_nq_intraday_microstructure_handoff_20261215.md, about 500 scans, retro look 1620) and re-derived by Claude
on repo bars 2016-06..2025-05 (look 1621: NQ 10:00-16:00 green 62.2% on 241 such days against 55.2% on all days). Never read on 2010-03-11..2016-05-30.
  The rule (fixed before the look; minute bars are stamped at their START, cv-118; prices in integer ticks, screen_lib):
    sN, sE = close of the 09:59 bar minus open of the 09:30 bar, NQ and ES (same trade date, both sessions usable)
    DIV    = sN > 0 and sE < 0 ;  AGR (the control) = sN > 0 and sE > 0
    R      = open of the 15:55 bar minus open of the 10:00 bar, NQ, per NQ cash-session ADR20 known before the day (long)
    counted: diff = mean R on DIV minus mean R on AGR, one-sided month-block bootstrap p (screen_lib.diff_boot); the trade = mean (R - cost) on DIV
  Verdict (frozen): HELD ON 2010-2016 = trade > 0 and diff > 0 and diff p <= 0.05 and diff > 0 in both halves | POSITIVE, NOT CLEAR = trade > 0 and diff > 0 | NOT SHOWN otherwise
Stages: selftest | walks [n] | check (2016-09-09..2025-05-16, already read; writes this file's hash) | vault --user-go "<words>" (ONCE; refuses unless the check ran on this exact file)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nq_leads_es_vault.py <stage>"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import higher_tf as HT  # noqa: E402  (cash_index, _at: the audited pieces of rows 377 / 378 / 379)

L = HT.L
OUT = os.path.join(L.V.ROOT, 'scratch', 'edge_plan', 'nq_leads_es')
FAMILY = CLAIM = 'nq_leads_es_1000_20261215'
PREREG = 'docs/NQ_LEADS_ES_1000_VAULT_PREREG_20261215.md'
CALIB, VAULT = ('2016-09-09', '2025-05-16'), ('2010-03-11', '2016-05-30')    # vault ends the day before Gemini's first session (2016-05-31): nothing seen is re-read
HALF = {'calib': '2021-01-01', 'vault': '2013-06-01'}
ERAS = {'calib': [('2016-19', '2016-01-01', '2019-12-31'), ('2020-22', '2020-01-01', '2022-12-31'), ('2023-25', '2023-01-01', '2025-12-31')],
        'vault': [('2010-11', '2010-01-01', '2011-12-31'), ('2012-13', '2012-01-01', '2013-12-31'), ('2014-16', '2014-01-01', '2016-12-31')]}
C0, T_DEC, T_EXIT, ALPHA, Z80 = 570, 600, 955, 0.05, 0.8416
COST_PTS = 1.5
CFG_P = os.path.join(OUT, 'today_adr.json')                                   # written by the check stage (outcome-free range read through 2026-12-15)


def adr_now():
    return float(json.load(open(CFG_P))['cash_adr20_pts']) if os.path.exists(CFG_P) else float('nan')


def cost():
    return COST_PTS / adr_now()


def usd(v):
    return round(float(v) * adr_now() * 2, 2)                                # cash-ADR20 units -> dollars on one MNQ today


def file_hash():
    h = hashlib.sha256()
    for f in (os.path.abspath(__file__), *(os.path.join(HERE, n) for n in ('higher_tf.py', 'screen_lib.py', 'other_markets_raw_move.py', 'opening_half_hour_vault.py'))):
        h.update(open(f, 'rb').read())
    return h.hexdigest()


# ---------------------------------------------------------------- pure pieces
def table(Bn, Tn, Be, Te):
    """One row a trade date where both NQ and ES cash sessions are usable and NQ has its ADR20: sN, sE (ticks), R and R120 (NQ, per ADR20), the group."""
    ok = Tn.usable & Tn.adr.notna(); ok = ok[ok].index.intersection(Te[Te.usable].index)
    D = pd.DataFrame({'trade_date': ok, 'adr': Tn.adr.reindex(ok).to_numpy()}); In, Ie = HT.cash_index(Bn), HT.cash_index(Be); f = lambda m: np.full(len(D), m)   # noqa: E731
    no, nc, ne, nx, n2 = (HT._at(In, D.trade_date, f(m), c) for m, c in ((C0, 'open'), (T_DEC - 1, 'close'), (T_DEC, 'open'), (T_EXIT, 'open'), (T_DEC + 120, 'open')))
    eo, ec = (HT._at(Ie, D.trade_date, f(m), c) for m, c in ((C0, 'open'), (T_DEC - 1, 'close')))
    D['sN'], D['sE'], D['R'], D['R120'] = nc - no, ec - eo, (nx - ne) / D.adr, (n2 - ne) / D.adr
    D = D[np.isfinite(D.sN) & np.isfinite(D.sE) & np.isfinite(D.R)].reset_index(drop=True)
    D['grp'] = np.select([(D.sN > 0) & (D.sE < 0), (D.sN > 0) & (D.sE > 0), (D.sN < 0) & (D.sE > 0), (D.sN < 0) & (D.sE < 0)], ['DIV', 'AGR', 'REV', 'DN'], 'ZERO')
    return D


def verdict(trade, diff, p, halves):
    if trade > 0 and diff > 0 and p <= ALPHA and all(h is not None and h > 0 for h in halves):
        return 'HELD ON 2010-2016'
    return 'POSITIVE, NOT CLEAR' if (trade > 0 and diff > 0) else 'NOT SHOWN'


def ms(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return dict(n=int(len(x)), mean_adr=round(float(x.mean()), 5), se=round(float(x.std(ddof=1) / np.sqrt(len(x))), 5), usd=usd(x.mean()), up_share=round(float((x > 0).mean()), 3)) if len(x) > 1 else dict(n=int(len(x)))


def half_diffs(D, half):
    out = []
    for k in (D.trade_date < pd.Timestamp(half), D.trade_date >= pd.Timestamp(half)):
        a, b = D.R[k & (D.grp == 'DIV')], D.R[k & (D.grp == 'AGR')]
        out.append(round(float(a.mean() - b.mean()), 5) if len(a) and len(b) else None)
    return out


# ---------------------------------------------------------------- the second build (no screen_lib / higher_tf code: raw float prices, own ADR loop)
def second(root_frames):
    def per_day(d):
        ts = pd.DatetimeIndex(d.index).tz_convert('America/New_York'); m = ts.hour * 60 + ts.minute; d = d.assign(m=np.asarray(m), td=pd.to_datetime(d.trade_date).to_numpy())
        c = d[(d.m >= C0) & (d.m <= 959)]; rows = {}
        for td, g in c.groupby('td', sort=True):
            gi = g.set_index('m'); rows[td] = dict(n=len(g), k=g.contract.nunique(), rng=g.high.max() - g.low.min(), o=gi.open.get(C0), c9=gi.close.get(T_DEC - 1), e=gi.open.get(T_DEC), x=gi.open.get(T_EXIT))
        P = pd.DataFrame.from_dict(rows, orient='index').sort_index(); P['use'] = (P.n >= 300) & (P.k == 1); adr = []
        hist = []                                                              # one entry per prior session: its range if usable, else None
        for td in P.index:                                                     # the prior 20 SESSIONS, mean over the usable ones, at least 15 usable (the rule's definition)
            w = [h for h in hist[-20:] if h is not None]
            adr.append(float(np.mean(w)) if len(w) >= 15 else np.nan)
            hist.append(P.at[td, 'rng'] if P.at[td, 'use'] else None)
        P['adr'] = adr
        return P
    N, E = (per_day(root_frames[r]) for r in ('NQ', 'ES')); rows = []
    for td in N.index:
        if td not in E.index or not (N.at[td, 'use'] and E.at[td, 'use']) or not np.isfinite(N.at[td, 'adr']):
            continue
        vals = [N.at[td, k] for k in ('o', 'c9', 'e', 'x')] + [E.at[td, k] for k in ('o', 'c9')]
        if any(v is None or not np.isfinite(v) for v in vals):
            continue
        rows.append((td, N.at[td, 'c9'] - N.at[td, 'o'], E.at[td, 'c9'] - E.at[td, 'o'], (N.at[td, 'x'] - N.at[td, 'e']) / N.at[td, 'adr']))
    return pd.DataFrame(rows, columns=['trade_date', 'sN', 'sE', 'R'])


def raw(root, a, b):
    """Raw stitched rows for the second build (thin-front days dropped, as screen_lib.load does)."""
    d = pd.read_parquet(os.path.join(L.V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'],
                        filters=[('trade_date', '>=', pd.Timestamp(a)), ('trade_date', '<=', pd.Timestamp(b))])
    cal = pd.read_parquet(os.path.join(L.V.STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date))
    d.index = pd.DatetimeIndex(d.index).tz_localize('UTC') if pd.DatetimeIndex(d.index).tz is None else d.index
    return d[~pd.to_datetime(d.trade_date).isin(thin)]


def compare(D, S):
    a = S.set_index(pd.to_datetime(S.trade_date)); b = D.set_index(pd.to_datetime(D.trade_date)); same = a.index.equals(b.index)
    if not same:
        return dict(days=len(b), rebuilt=len(a), same_days=False, only_first=len(b.index.difference(a.index)), only_second=len(a.index.difference(b.index)), mismatches=1)
    t = {'NQ': 0.25, 'ES': 0.25}
    bad = int((np.sign(a.sN) != np.sign(b.sN)).sum() + (np.sign(a.sE) != np.sign(b.sE)).sum() + (~np.isclose(a.R, b.R, atol=1e-9)).sum()
              + (~np.isclose(a.sN / t['NQ'], b.sN)).sum() + (~np.isclose(a.sE / t['ES'], b.sE)).sum())
    return dict(days=len(b), rebuilt=len(a), same_days=True, mismatches=bad)


# ---------------------------------------------------------------- statistics (counted test + described rows)
def stats(D, win):
    c = cost(); d = pd.to_datetime(D.trade_date); div, agr = (D.grp == 'DIV').to_numpy(), (D.grp == 'AGR').to_numpy(); R = D.R.to_numpy()
    x = R[div] - c; dx = d[div].to_numpy(); r = L.one(x, dx, HALF[win])
    p, ci, diff = L.diff_boot(R[div], d[div].to_numpy(), R[agr], d[agr].to_numpy()); hd = half_diffs(D, HALF[win]); yr = d.dt.year.to_numpy()
    res = dict(window=win, n_div=int(div.sum()), n_agr=int(agr.sum()), trade_mean_adr=round(float(r['mean']), 5), trade_usd=usd(r['mean']), trade_p_one=round(float(r['p_one']), 4),
               trade_ci90=[round(float(v), 5) for v in r['ci90']], trade_halves=[None if h is None else round(float(h), 5) for h in r['halves']], trade_up_share=round(float((x > 0).mean()), 3),
               diff_adr=round(float(diff), 5), diff_usd=usd(diff), diff_p_one=round(float(p), 4), diff_ci90=[round(float(v), 5) for v in ci], diff_halves=hd,
               sd_div=round(float(R[div].std(ddof=1)), 4), sd_agr=round(float(R[agr].std(ddof=1)), 4), cost_adr=round(c, 5), adr_now_pts=adr_now())
    v = verdict(res['trade_mean_adr'], res['diff_adr'], res['diff_p_one'], hd)
    res['verdict'] = v if win == 'vault' else f'in-sample reference (already seen; the frozen rule would read: {v})'
    res['eras'] = []
    for n_, a, b in ERAS[win]:
        k = ((d >= a) & (d <= b)).to_numpy()
        res['eras'].append(dict(era=n_, div=ms(R[div & k] - c), agr=ms(R[agr & k] - c)))
    res['by_year'] = {int(y): dict(n_div=int((div & (yr == y)).sum()), div=round(float(R[div & (yr == y)].mean()), 4) if (div & (yr == y)).any() else None,
                                   agr=round(float(R[agr & (yr == y)].mean()), 4) if (agr & (yr == y)).any() else None) for y in sorted(set(yr))}
    rng = np.random.default_rng(605); dn_, rev = (D.grp == 'DN').to_numpy(), (D.grp == 'REV').to_numpy()
    res['described'] = {
        'AGR (control) long after cost': ms(R[agr] - c), 'all NQ-up days long after cost': ms(R[div | agr] - c), "NQ's plain 10:00-15:55 move, all days (drift)": ms(R),
        'DIV held 120 minutes (to 12:00) after cost': ms(D.R120.to_numpy()[div] - c), 'DIV before any cost': ms(R[div]),
        "DIV at the cost THEN (6 ticks on that day's own ADR20)": ms(R[div] - 6.0 / D.adr.to_numpy()[div]),
        'DIV without the best 20 days': ms(np.sort(R[div] - c)[:-20]) if div.sum() > 40 else None,
        'REV (ES up, NQ down): SHORT NQ after cost': ms(-R[rev] - c), 'DN (both down): short NQ after cost': ms(-R[dn_] - c),
        'DIV days, a random side instead (mean of 400 draws)': round(float(np.mean([(rng.choice([-1.0, 1.0], div.sum()) * R[div] - c).mean() for _ in range(400)])), 5)}
    return res


def show(res):
    print(json.dumps({k: v for k, v in res.items() if k not in ('described', 'context', 'by_year')}))
    print('   by year:', json.dumps(res['by_year']))
    for k, v in res['described'].items():
        print('  ', k, json.dumps(v))
    for k, v in res.get('context', {}).items():
        print('   context', k, json.dumps(v))


# ---------------------------------------------------------------- context splits (described only; the user's rule of 2026-12-14: VIX9D/VIX, VXN/VIX, relative volume)
def _iv():
    import psycopg2
    e = {}
    for line in open(os.path.join(L.V.ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); e[k.strip()] = v.strip().strip('"').strip("'")
    con = psycopg2.connect(host=e['DB_HOST'], port=int(e['DB_PORT']), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    q = pd.read_sql("SELECT trade_date, symbol, close::float AS close FROM iv_daily_history WHERE symbol IN ('VIX','VIX9D','VXN') AND trade_date <= '2025-05-16'", con); con.close()
    W = q.pivot(index='trade_date', columns='symbol', values='close').sort_index(); W.index = pd.to_datetime(W.index)
    W['r9'], W['rn'] = W.VIX9D / W.VIX, W.VXN / W.VIX
    return W[['r9', 'rn']].shift(1)                                             # the PRIOR day's close: known before 09:30


def _relvol(win):
    a, b = CALIB if win == 'calib' else VAULT
    d = pd.read_parquet(os.path.join(L.V.STITCHED, 'stitched_1m_NQ.parquet'), columns=['volume', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(a)), ('trade_date', '<=', pd.Timestamp(b))])
    ts = pd.DatetimeIndex(d.index).tz_convert('America/New_York'); m = ts.hour * 60 + ts.minute; d = d[(m >= C0) & (m < T_DEC)]
    v = d.groupby(pd.to_datetime(d.trade_date)).volume.sum().sort_index(); ratio = v / v.shift(1).rolling(20, min_periods=15).mean()
    return pd.Series(L.prior_rank(ratio.to_numpy()), index=ratio.index)          # rank among the prior 60 sessions (at least 40)


def context(D, win):
    out = {}
    try:
        W = _iv(); idx = pd.to_datetime(D.trade_date)
        for nm, col in (('VIX9D/VIX prior day', 'r9'), ('VXN/VIX prior day', 'rn')):
            s = W[col].dropna(); rk = pd.Series(L.prior_rank(s.to_numpy(), ref=250, min_ref=100), index=s.index).reindex(idx).to_numpy(); out[nm] = _terciles(D, rk)
        rv = _relvol(win).reindex(idx).to_numpy(); out['NQ 09:30-09:59 volume vs prior 20 days'] = _terciles(D, rv)
    except Exception as e:                                                       # described only: a failure is printed, never hides the counted result
        out['error'] = repr(e)
    return out


def _terciles(D, rk):
    c = cost(); res = {}
    for nm, lo, hi in (('low third', 0, 1 / 3), ('middle third', 1 / 3, 2 / 3), ('top third', 2 / 3, 1.01)):
        k = np.isfinite(rk) & (rk >= lo) & (rk < hi)
        res[nm] = dict(div=ms(D.R.to_numpy()[k & (D.grp == 'DIV').to_numpy()] - c), agr=ms(D.R.to_numpy()[k & (D.grp == 'AGR').to_numpy()] - c))
    return res


# ---------------------------------------------------------------- stages
def load(win):
    a, b = CALIB if win == 'calib' else VAULT; vt = win == 'vault'; out = {}
    for root in ('NQ', 'ES'):
        B = L.load(root, a, b, vault=vt); td = pd.to_datetime(B.trade_date); assert td.min() >= pd.Timestamp(a) and td.max() <= pd.Timestamp(b)
        out[root] = (B, L.sessions(B, mask=(B.et >= C0) & (B.et <= 959), min_bars=300))
    return out


def build(win):
    F = load(win); D = table(F['NQ'][0], F['NQ'][1], F['ES'][0], F['ES'][1]); a, b = CALIB if win == 'calib' else VAULT
    return D, compare(D, second({r: raw(r, a, b) for r in ('NQ', 'ES')}))


def today_adr():
    """Outcome-free: NQ's cash-session ADR20 (the rule's own range function, screen_lib.sessions) and the full-session one, for the next session."""
    d = pd.read_parquet(os.path.join(L.V.STITCHED, 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp('2026-10-01'))])
    B = L.frame(d, 'NQ'); Tc = L.sessions(B, mask=(B.et >= C0) & (B.et <= 959), min_bars=300); Tf = L.sessions(B, min_bars=900)
    nxt = lambda T: float(T.rng.where(T.usable).dropna().iloc[-20:].mean() * L.TICK['NQ'])   # noqa: E731
    o = dict(cash_adr20_pts=round(nxt(Tc), 1), full_session_adr20_pts=round(nxt(Tf), 1), last_session=str(Tc.index.max().date()), usable_cash_sessions_used=int(min(20, Tc.usable.sum())))
    os.makedirs(OUT, exist_ok=True); json.dump(o, open(CFG_P, 'w'), indent=1); print('today ADR20 (NQ):', json.dumps(o))


def _log(tests, window, label, ref, notes):
    lk = L.log_look(dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/nq_leads_es_vault.py', prereg=PREREG, claimSlug=CLAIM, ref=ref, notes=notes))
    assert lk is not None, 'the look was not logged: nothing is read'
    return lk


def walks(n=60):
    """Independent memoryless walks for NQ and ES: DIV minus AGR should be about zero (the rule has no built-in lean)."""
    per = []
    for sd in range(6050, 6050 + n):
        Bn, Be = L.synthetic('NQ', 220, sd), L.synthetic('ES', 220, sd + 100000); mk = lambda B: L.sessions(B, mask=(B.et >= C0) & (B.et <= 959), min_bars=300)   # noqa: E731
        D = table(Bn, mk(Bn), Be, mk(Be)); a, b = D.R[D.grp == 'DIV'], D.R[D.grp == 'AGR']
        if len(a) > 5 and len(b) > 5:
            per.append(float(a.mean() - b.mean()))
    per = np.array(per); print(f'walks {len(per)}: DIV minus AGR {per.mean():+.5f} ADR20, se over walks {per.std(ddof=1) / np.sqrt(len(per)):.5f}')


def check():
    """cv-111: the spend's own code path end to end on 2016-09-09..2025-05-16 (already read: Gemini's scan, look 1620, and look 1621); the reference size; the power of the vault look."""
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(_log(0, f'{CALIB[0]}..{CALIB[1]} NQ + ES 1-min bars (already read by looks 1620 / 1621)', 'row 605 check (cv-111): the vault code path end to end on 2016-2025, the reference size and the power',
                                     'register row 605 check', {'in_sample': True})))
    print('look', open(mk).read().strip(), flush=True)
    today_adr(); D, cmp_ = build('calib'); print('second method:', json.dumps(cmp_), flush=True); assert cmp_['mismatches'] == 0
    res = stats(D, 'calib'); res['context'] = context(D, 'calib'); show(res); D.to_parquet(os.path.join(OUT, 'calib_days.parquet'))
    cal = pd.read_parquet(os.path.join(L.V.STITCHED, 'roll_NQ.parquet'), columns=['trade_date', 'thin_front']); cd = pd.to_datetime(cal.trade_date)
    ncal = int(((cd >= CALIB[0]) & (cd <= CALIB[1]) & ~cal.thin_front.astype(bool)).sum()); nv = int(((cd >= VAULT[0]) & (cd <= VAULT[1]) & ~cal.thin_front.astype(bool)).sum())
    k = nv / ncal; nd, na = res['n_div'] * k, res['n_agr'] * k; se_d = float(np.sqrt(res['sd_div'] ** 2 / nd + res['sd_agr'] ** 2 / na)); se_t = res['sd_div'] / np.sqrt(nd)
    from scipy.stats import norm
    zc, mu = norm.ppf(1 - ALPHA), res['diff_adr']; ch = lambda m: round(float(1 - norm.cdf(zc - m / se_d)), 3)   # noqa: E731
    pw = dict(vault_sessions_in_the_calendar=nv, div_days_est=int(nd), agr_days_est=int(na), se_diff_adr_est=round(se_d, 5), se_trade_adr_est=round(float(se_t), 5),
              diff_found_80pct_adr=round(float((zc + Z80) * se_d), 5), diff_found_80pct_usd=usd((zc + Z80) * se_d), chance_diff_p_under_005_if_as_seen=ch(mu), if_half=ch(mu / 2), if_a_third=ch(mu / 3),
              chance_if_nothing_is_there=ALPHA, note='HELD also needs the trade > 0 and the difference > 0 in both halves: these odds are a little high')
    print('POWER on 2010-03-11..2016-05-30:', json.dumps(pw))
    json.dump(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), second=cmp_, calib=res, power=pw, look=open(mk).read().strip()), open(os.path.join(OUT, 'check.json'), 'w'), indent=1, default=str)


def vault(user_go):
    """2010-03-11..2016-05-30, ONCE: the look is logged before a single vault bar is loaded."""
    os.makedirs(OUT, exist_ok=True); rp, lk, ck = os.path.join(OUT, 'vault_result.json'), os.path.join(OUT, 'look_vault.txt'), os.path.join(OUT, 'check.json')
    if os.path.exists(rp):
        sys.exit('the 2010-2016 history was already opened for NQ leads ES (' + rp + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if not os.path.exists(ck) or json.load(open(ck))['hash'] != file_hash():
        sys.exit('refused: run the check stage on this exact file first (cv-111)')
    assert VAULT[1] < '2016-05-31', 'the vault must end before the first session Gemini read'
    look = int(open(lk).read()) if os.path.exists(lk) else _log(1, f'{VAULT[0]}..{VAULT[1]} NQ + ES 1-min bars (vault)', 'row 605: NQ up / ES down at 10:00, long NQ 10:00-15:55 vs both-up days, on the 2010-2016 vault, ONE look',
                                                                'register row 605 vault', {'user_go': user_go, 'vault': True})
    open(lk, 'w').write(str(look)); print('look', look, flush=True)
    D, cmp_ = build('vault'); print('second method:', json.dumps(cmp_), flush=True); assert cmp_['mismatches'] == 0, 'the two builds differ: no result is computed'
    res = stats(D, 'vault'); res['context'] = context(D, 'vault'); res.update(look=look, user_go=user_go, second=cmp_); D.to_parquet(os.path.join(OUT, 'vault_days.parquet'))
    L.jd(res, rp); show(res)


# ---------------------------------------------------------------- selftest
def _raw(dates, path_fn, seed=0):
    """Float minute rows like stitched_1m (UTC index), 09:00-16:30 ET, price = path_fn(minute) on the 0.25 grid."""
    parts = []
    for i, d in enumerate(dates):
        idx = pd.date_range(pd.Timestamp(d).replace(hour=9).tz_localize('America/New_York'), periods=450, freq='min').tz_convert('UTC'); m = np.arange(540, 990)
        c = np.round(path_fn(m, i) * 4) / 4; o = np.r_[c[0], c[:-1]]
        parts.append(pd.DataFrame({'contract': 'SYN', 'open': o, 'high': np.maximum(o, c) + 0.25, 'low': np.minimum(o, c) - 0.25, 'close': c, 'trade_date': pd.Timestamp(d)}, index=idx))
    return pd.concat(parts)


def selftest():
    dates = pd.bdate_range('2014-01-02', periods=40); rng = np.random.default_rng(3); slope = rng.normal(0, 1, 40)
    rn = _raw(dates, lambda m, i: 4000 + slope[i] * (m - 540) / 10 + 5 * np.sin(m / 7.0))
    re_ = _raw(dates, lambda m, i: 1800 - np.sign(slope[i]) * (m - 540) / 20 * (1 if i % 2 else -1))
    Bn, Be = L.frame(rn, 'NQ'), L.frame(re_, 'ES'); mk = lambda B: L.sessions(B, mask=(B.et >= C0) & (B.et <= 959), min_bars=300)   # noqa: E731
    Tn, Te = mk(Bn), mk(Be); D = table(Bn, Tn, Be, Te)
    assert len(D) == 40 - 15 and set(D.grp) <= {'DIV', 'AGR', 'REV', 'DN', 'ZERO'}                                                                # 1 days start when the ADR20 exists (15 prior)
    g = rn[pd.to_datetime(rn.trade_date) == D.trade_date[0]]; m = pd.DatetimeIndex(g.index).tz_convert('America/New_York'); mm = m.hour * 60 + m.minute
    sN = g.close[mm == 599].iloc[0] - g.open[mm == 570].iloc[0]; R = (g.open[mm == 955].iloc[0] - g.open[mm == 600].iloc[0]) / (Tn.adr.loc[D.trade_date[0]] * 0.25)
    assert np.isclose(D.sN[0], sN / 0.25) and np.isclose(D.R[0], R)                                                                          # 2 sN = 09:59 close - 09:30 open; R = 10:00 open -> 15:55 open per ADR20
    assert ((D.grp == 'DIV') == ((D.sN > 0) & (D.sE < 0))).all() and ((D.grp == 'AGR') == ((D.sN > 0) & (D.sE > 0))).all()                  # 3 the groups
    Be2 = Be[~((Be.trade_date == D.trade_date[3]) & (Be.et == 599))]; assert D.trade_date[3] not in set(table(Bn, Tn, Be2, mk(Be2)).trade_date)   # 4 a missing ES 09:59 bar drops the day
    Te2 = Te.copy(); Te2.loc[D.trade_date[4], 'usable'] = False; assert D.trade_date[4] not in set(table(Bn, Tn, Be, Te2).trade_date)       # 5 an unusable ES session drops the day
    assert verdict(0.01, 0.03, 0.04, [0.01, 0.02]) == 'HELD ON 2010-2016' and verdict(0.01, 0.03, 0.06, [0.01, 0.02]) == 'POSITIVE, NOT CLEAR' \
        and verdict(0.01, 0.03, 0.04, [-0.01, 0.02]) == 'POSITIVE, NOT CLEAR' and verdict(-0.01, 0.03, 0.01, [0.01, 0.02]) == 'NOT SHOWN' and verdict(0.01, -0.01, 0.9, [0.01, 0.02]) == 'NOT SHOWN'   # 6 frozen verdict
    cmp_ = compare(D, second({'NQ': rn, 'ES': re_})); assert cmp_['mismatches'] == 0 and cmp_['same_days'], cmp_                         # 7 the second build agrees day by day
    assert VAULT[1] < '2016-05-31' and CALIB[0] >= '2016-09-09' and COST_PTS == 1.5                                                         # 8 windows and the cost
    print('selftest: 8 cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if st == 'vault':
        vault(sys.argv[sys.argv.index('--user-go') + 1] if '--user-go' in sys.argv else '')
    elif st == 'walks':
        walks(int(sys.argv[2]) if len(sys.argv) > 2 else 60)
    else:
        {'selftest': selftest, 'check': check}[st]()
