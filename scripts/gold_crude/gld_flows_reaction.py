#!/usr/bin/env python3
"""Gold the London morning after a big gold-ETF (GLD) holdings change (register row 552, prereg docs/GLD_FLOWS_PREREG_20261214.md).
Day t: pct change in ounces held in the trust vs the previous business day. Event: |change| above the trailing-250-day 90th percentile (t excluded).
Trade 1 MGC in the sign of the change from P[03:00 NY on t+1] to P[10:30 NY on t+1]. PICK 2011-03..2018 sets with / against; CHECK 2019..2025-05-16 counted.
Beside: 18:05 on t -> 03:00, and 10:30 -> 13:30; non-event days with the same sign rule (control). Data: the sponsor's xlsx, read with scripts/edge_plan/xlsx_min.py.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gld_flows_reaction.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'edge_plan')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import clock_step as CS  # noqa: E402
import xlsx_min  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'gld_flows_reaction_20261214'; PREREG, SCRIPT = 'docs/GLD_FLOWS_PREREG_20261214.md', 'scripts/gold_crude/gld_flows_reaction.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'gld_flows'); NY = 'America/New_York'; ALPHA = 0.05
XLSX = os.path.join(ROOT, 'scratch', 'edge_plan', 'gld_flows', 'dl', 'gld.xlsx')
WARM, PICK, CHECK = '2010-01-01', ('2011-03-01', '2018-12-31'), ('2019-01-01', '2025-05-16')
LOOK_DAYS, PCTL, MAX_GAP_DAYS = 250, 0.90, 4
# minutes from 03:00 NY on the target day u = t+1: 0 = 03:00 entry, 450 = 10:30 exit, 630 = 13:30
OFFS = (0, 450, 630); ENTRY, EXIT, LATE = 0, 450, 630
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def load_holdings(path=XLSX):
    """Ounces in the trust per business day (the sponsor's 'Total Ounces of Gold in the Trust', trade-date basis). Holiday rows are text and dropped."""
    rows = xlsx_min.read(path)['US GLD Historical Archive']; hdr = rows[0]; ic = hdr.index('Total Ounces of Gold in the Trust')
    out = {pd.to_datetime(r[0], format='%d-%b-%Y'): r[ic] for r in rows[1:] if r and isinstance(r[0], str) and len(r) > ic and isinstance(r[ic], float)}
    return pd.Series(out).sort_index().astype(float)


def events(oz, look=LOOK_DAYS, q=PCTL):
    """Per holdings day t: chg = oz_t / oz_{t-1} - 1, thr = q-quantile of |chg| over the `look` days BEFORE t (t excluded), event = |chg| > thr and chg != 0.
    nxt = the next holdings day (the target day u), None if more than MAX_GAP_DAYS calendar days later."""
    chg = oz.pct_change(); a = chg.abs()
    thr = a.shift(1).rolling(look, min_periods=look).quantile(q)
    df = pd.DataFrame(dict(chg=chg, thr=thr)); df['event'] = (a > thr) & (chg != 0); df['sign'] = np.sign(chg)
    nx = pd.Series(oz.index[1:].tolist() + [pd.NaT], index=oz.index); df['u'] = nx.where((nx - nx.index).dt.days <= MAX_GAP_DAYS)
    return df.dropna(subset=['thr', 'u'])


def build(d, A, df, lo, hi, drop_event):
    """Rows keyed by the target day u in [lo, hi], with the sign of the change published on t. drop_event: True keeps events, False keeps non-event days."""
    sel = df[(df.event == drop_event) & (df.sign != 0) & (df.u >= pd.Timestamp(lo)) & (df.u <= pd.Timestamp(hi))]
    sel = sel.reset_index().rename(columns={'index': 't'}).set_index('u')
    Au = A.reindex(sel.index)
    T = CS.table(d, Au, NY, 3, 0, lo, hi, OFFS, fire_off=-1)
    # evening price on t at 18:05 NY (after the 18:00 publication assumption), read on t's own calendar date
    tt = pd.DatetimeIndex(sel.loc[T.index, 't']);
    base = (tt.tz_localize(NY) + pd.Timedelta(hours=18, minutes=5)).tz_convert('UTC'); T['eve'] = G.price_at(d, base)
    T['sign'] = sel.loc[T.index, 'sign'].to_numpy(); T['chg'] = sel.loc[T.index, 'chg'].to_numpy(); T['t'] = tt
    return T


def outcome(T, d_sign=1.0, a=ENTRY, b=EXIT):
    return d_sign * T.sign * (T[b] - T[a]) / T.adr


def outcome_eve(T, d_sign=1.0):
    ok = T.eve.notna(); return (d_sign * T.sign * (T[0] - T.eve) / T.adr)[ok]


def load_bars(a=WARM, b=CHECK[1]): return CS.load('GC', a, b)


def counts():
    os.makedirs(OUT, exist_ok=True); d = load_bars(); A = G.adr20(d); sp = stage_ab.spec('GC'); df = events(load_holdings()); res = dict(cost_usd=sp['cost'], usd_per_pt=sp['usd'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        T = build(d, A, df, lo, hi, True); Tn = build(d, A, df, lo, hi, False); pass
        raw = (T[EXIT] - T[ENTRY]) / T.adr; sd = float(raw.std()); mde = 2.49 * sd / np.sqrt(len(T)); adr_med = float(T.adr.median())
        res[nm] = dict(events=int(len(T)), non_event_days=int(len(Tn)), event_rate=round(len(T) / max(1, len(T) + len(Tn)), 4),
                       hold_sd_adr=round(sd, 4), mde80_one_sided_05_adr=round(mde, 4), mde_usd_per_mgc=round(mde * adr_med * sp['usd'], 2), adr_median_pts=round(adr_med, 2),
                       cost_adr=round(float(sp['cost'] / sp['usd'] / adr_med), 4), median_abs_chg_pct=round(float(T.chg.abs().median() * 100), 3),
                       by_year={str(y): int(n) for y, n in pd.Series(1, index=T.index).groupby(pd.DatetimeIndex(T.index).year).sum().items()})
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp, cp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'), os.path.join(OUT, 'counts.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(cp): sys.exit('refused: run counts first')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} GC 1-min bars + GLD holdings (pick {PICK[0]}..{PICK[1]} described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label="Row 552: gold 03:00 -> 10:30 NY the morning after a big GLD holdings change (published after the close), side picked on 2011-18, 1 counted test on 2019-2025-05"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = load_bars(); A = G.adr20(d); sp = stage_ab.spec('GC'); df = events(load_holdings())
    Tp = build(d, A, df, *PICK, True); yp = outcome(Tp); D = 1.0 if yp.mean() > 0 else -1.0
    Tc = build(d, A, df, *CHECK, True); x = outcome(Tc, D); c = CS.stat(x)
    pts = x * Tc.adr; usd = pts * sp['usd']; net = usd - sp['cost']; ok = c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0
    Tn = build(d, A, df, *CHECK, False); xn = outcome(Tn, D); pn = CS.stat(xn)
    diff = float(x.mean() - xn.mean()); se = float(np.sqrt(x.var() / len(x) + xn.var() / len(xn)))
    q1, q2 = [float(v) for v in Tp.chg.abs().quantile([1 / 3, 2 / 3])]; ac = Tc.chg.abs()
    thirds = {nm: CS.stat(x[m]) for nm, m in (('small', ac <= q1), ('mid', (ac > q1) & (ac <= q2)), ('big', ac > q2))}
    yr = {str(y): dict(n=int(len(g)), mean=round(float(g.mean()), 4)) for y, g in x.groupby(pd.DatetimeIndex(x.index).year)}
    res = dict(look=int(open(mk).read().strip()), direction='WITH the change' if D > 0 else 'AGAINST the change', pick=dict(CS.stat(D * yp), raw_mean_with=float(yp.mean())), counted=c,
               verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(non_event_control_same_sign_rule=pn, event_minus_control=dict(diff=diff, welch_t=diff / se if se > 0 else None),
                           evening_18_05_to_03_00=CS.stat(outcome_eve(Tc, D)), late_10_30_to_13_30=CS.stat(outcome(Tc, D, EXIT, LATE)), change_size_thirds_pick_cutoffs=dict(cut=[q1, q2], **thirds),
                           usd_per_mgc=dict(gross=float(usd.mean()), net=float(net.mean()), cost=sp['cost'], t_net=float(QV.hac_mean_test(net.to_numpy(float))['t'])),
                           by_year=yr, context_described_no_verdict=CS.context(d, Tc, x, 'VIX')))
    Tc.assign(x=x, net=net).drop(columns=['t_fire']).to_parquet(os.path.join(OUT, 'days.parquet')); open(rp, 'w').write(jd(res)); print(jd(res))


def synthetic(seed=0, plant=0.0):
    """Random-walk gold, one 23h session per business day starting 18:00 the evening before, plus a holdings series on the same days: small noise changes, 7% big ones
    (3-4%). On the session of the day AFTER a big change, `plant` points x sign are added over the bars starting 03:00..10:29 New York."""
    rng = np.random.default_rng(seed); days = pd.bdate_range('2009-01-05', '2012-12-31'); oz = [1e6]; sg = {}
    for i in range(1, len(days)):
        big = rng.random() < 0.07; ch = rng.choice([-1, 1]) * rng.uniform(0.03, 0.04) if big else rng.normal(0, 0.002); oz.append(oz[-1] * (1 + ch)); sg[days[i]] = np.sign(ch) if big else 0.0
    oz = pd.Series(oz, index=days); rows = []; px = 1500.0
    for i, dy in enumerate(days):
        idx = pd.date_range(dy.tz_localize(NY) - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC'); step = rng.normal(0, 0.02, 1380)
        s = sg.get(days[i - 1], 0.0) if i else 0.0
        if s: step[540:990] += plant * s / 450      # minutes from 18:00 to 03:00 = 540; to 10:30 = 990
        c = px + np.cumsum(step); px = c[-1]
        rows.append(pd.DataFrame({'high': c + 0.01, 'low': c - 0.01, 'close': c, 'volume': 10.0, 'trade_date': dy}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ns'); return d, oz


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    lo, hi = '2011-03-01', '2012-12-31'; m1 = pd.Timedelta(minutes=1)
    d, oz = synthetic(1, 0.0); A = G.adr20(d); df = events(oz); T = build(d, A, df, lo, hi, True)
    # causal threshold: day t excluded, only the 250 days before
    t0 = df.index[400]; a = oz.pct_change().abs(); manual = a.loc[:t0].iloc[-251:-1].quantile(PCTL)
    chk('threshold on day t = 90th pct of the 250 days BEFORE t', abs(df.loc[t0, 'thr'] - manual) < 1e-12)
    oz2 = oz.copy(); oz2.loc[t0] = oz2.loc[:t0].iloc[-2] * 1.5; df2 = events(oz2)
    chk('threshold on day t does not move when day t changes', abs(df2.loc[t0, 'thr'] - df.loc[t0, 'thr']) < 1e-15 and bool(df2.loc[t0, 'event']))
    chk('the signal on t is used only on t+1 or later (t < u for every row)', (T.t.to_numpy() < T.index.to_numpy()).all() and len(T) > 40)
    chk('u is the next holdings day (<= 4 calendar days after t)', ((T.index.to_numpy() - T.t.to_numpy()) <= np.timedelta64(MAX_GAP_DAYS, 'D')).all())
    # clocks across DST: every row, 03:00 / 10:30 / 13:30 / 18:05 equal the closes of the bars that started a minute earlier, in New York time
    bad = 0; dst_rows = 0
    for u, r in T.iterrows():
        for k, hm in ((0, (3, 0)), (450, (10, 30)), (630, (13, 30))):
            at = (u.tz_localize(NY) + pd.Timedelta(hours=hm[0], minutes=hm[1])).tz_convert('UTC')
            bad += abs(r[k] - d.close[at - m1]) > 1e-12
        if not np.isnan(r.eve):
            at = (r.t.tz_localize(NY) + pd.Timedelta(hours=18, minutes=5)).tz_convert('UTC'); bad += abs(r.eve - d.close[at - m1]) > 1e-12
        dst_rows += abs((u.tz_localize(NY) + pd.Timedelta(hours=3)).utcoffset() - pd.Timedelta(hours=-5)) > pd.Timedelta(0)
    chk(f'all {len(T)} rows: P[03:00], P[10:30], P[13:30], P[18:05 on t] = close of the bar that started 1 min earlier NY time (EDT {int(dst_rows)} rows, EST {len(T) - int(dst_rows)})', bad == 0 and 0 < dst_rows < len(T))
    Tall = pd.concat([T, build(d, A, df, lo, hi, False)]); ua = pd.DatetimeIndex(Tall.index); ud = pd.DatetimeIndex(T.index)
    bad2 = 0
    for u, r in Tall.iterrows():   # the same check on event AND non-event rows, so the DST weeks are covered
        for k, hm in ((0, (3, 0)), (450, (10, 30)), (630, (13, 30))):
            bad2 += abs(r[k] - d.close[(u.tz_localize(NY) + pd.Timedelta(hours=hm[0], minutes=hm[1])).tz_convert('UTC') - m1]) > 1e-12
    chk(f'same check on all {len(Tall)} event + non-event rows, covering the weeks after 2011-03-13 and 2011-11-06', bad2 == 0 and ((ua > '2011-03-13') & (ua < '2011-03-20')).any() and ((ua > '2011-11-06') & (ua < '2011-11-13')).any())
    chk('Monday targets have no Friday 18:05 price (NaN) and stay in the main arm', T.eve[ud.weekday == 0].isna().all() and (ud.weekday == 0).any())
    x0 = outcome(T); chk('no plant: |t| < 3', abs(CS.stat(x0)['t']) < 3)
    d2, oz2 = synthetic(1, 0.5); A2 = G.adr20(d2); df2 = events(oz2); T2 = build(d2, A2, df2, lo, hi, True); s2 = CS.stat(outcome(T2))
    chk('planted continuation after a planted big change found (t > 3)', s2['t'] > 3 and s2['p_one'] < 0.01)
    d3, oz3 = synthetic(1, -0.5); T3 = build(d3, G.adr20(d3), events(oz3), lo, hi, True); D3 = 1.0 if outcome(T3).mean() > 0 else -1.0
    chk('planted give-back picks AGAINST and is found (t > 3)', D3 < 0 and CS.stat(outcome(T3, D3))['t'] > 3)
    Tn = build(d2, A2, df2, lo, hi, False); chk('non-event control shows no plant', abs(CS.stat(outcome(Tn))['t']) < 3 and len(Tn) > 100)
    chk('events and non-events are disjoint days', len(set(T2.t) & set(Tn.t)) == 0)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
