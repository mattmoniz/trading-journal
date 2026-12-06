#!/usr/bin/env python
"""Register row 340 (docs/GRIND_UP_DAY_SHAPE_PREREG_20261206.md): does the shape of the day at the signal minute pick the grind-up
entries that work, in the older years (2016-10..2022) as well as in 2023..2025-05?

Stages:  selftest  (synthetic, no market outcome)
         counts    (the five shape signs on the entries, counts only: which signs are kept; no price after the signal is read)
         run       (logs the look first, then reads the outcomes; one primary test)
Bars to 2025-05-16 only (history_10y.minutes_from_stitch drops everything later); events dated later are dropped before anything else.
Outcome = the family's own function read.attach_outcomes (hr-022). Statistics = scripts/quant/validate.py, sessions as the unit."""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import store  # noqa: E402
import validate as V  # noqa: E402

FAMILY, PREREG = 'grind_up_day_shape_20261206', 'docs/GRIND_UP_DAY_SHAPE_PREREG_20261206.md'
HI = '2025-05-16'
ERAS = {'older': ('2016-10-03', '2022-12-30'), 'recent': ('2023-01-03', '2025-05-16')}
SIGNS = ['OVN_UP', 'UP_ON_DAY', 'VALUE_HIGH', 'ABOVE_YDAY', 'RANGE_EXT_UP']
KEEP_LO, KEEP_HI, SLIDE, MIN_RIGHT = 0.15, 0.85, 20, 150
RTH0, RTH1 = store.RTH_OPEN_S, store.RTH_CLOSE_S
EVENTS = os.path.join(ROOT, 'scratch', 'grind_up', 'events_10y.parquet')
OUT = os.path.join(ROOT, 'scratch', 'grind_up', 'day_shape')


def _mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def bars():
    """The family's 10-year minutes (date, sec, h, l, c, ...) and sigma, plus each bar's open and volume from the same stitched file."""
    R = _mod('gu_read', os.path.join(HERE, 'read.py'))
    mn, sig = R.history_inputs(HI)
    assert mn.date.max() <= HI, 'a bar after the explore end was loaded'
    sg = pd.DataFrame({'date': mn.date.to_numpy(object), 'sec': mn.sec.to_numpy(np.int64), 'sigma': sig})
    H = _mod('gu_hist_ds', os.path.join(HERE, 'history_10y.py'))
    st = pd.read_parquet(H.STITCH, columns=['open', 'volume', 'trade_date'])
    st = st[pd.DatetimeIndex(st['trade_date']).strftime('%Y-%m-%d') <= HI]
    ov = pd.DataFrame({'t_start': st.index.as_unit('s').asi8.astype(np.int64), 'o': st['open'].to_numpy(float), 'v': st['volume'].to_numpy(float)})
    ov = ov.drop_duplicates('t_start')
    mn = mn.merge(ov, on='t_start', how='left')
    assert mn.o.notna().all() and len(mn) == len(sg), 'open / volume join lost bars'
    return R, mn, sg


def shape_table(mn, days):
    """One row per RTH bar of each NYSE session in `days`: the five signs as known at that bar's CLOSE. A bar that starts later is never
    used (the selftest cuts a day short and checks that nothing before the cut moves)."""
    out, prev_high = [], np.nan
    for d, g in mn[mn.date.isin(days)].groupby('date', sort=True):
        g = g.sort_values('sec')
        on, r = g[g.sec < RTH0], g[(g.sec >= RTH0) & (g.sec < RTH1)]
        if not len(r):
            continue
        c, h, l, v = (r[k].to_numpy(float) for k in ('c', 'h', 'l', 'v'))
        sec = r.sec.to_numpy(np.int64)
        cv = np.cumsum(v)
        vwap = np.where(cv > 0, np.cumsum((h + l + c) / 3.0 * v) / np.where(cv > 0, cv, 1.0), np.nan)
        hi, lo = np.maximum.accumulate(h), np.minimum.accumulate(l)
        med = pd.Series(c).expanding().median().to_numpy()
        rng = hi - lo
        loc = np.where(rng > 0, (med - lo) / np.where(rng > 0, rng, 1.0), np.nan)
        first_hour = sec < RTH0 + 3600
        ib_high = h[first_hour].max() if first_hour.any() else np.inf
        nan = np.full(len(c), np.nan)
        out.append(pd.DataFrame({
            'date': d, 'sec': sec,
            'OVN_UP': np.full(len(c), float(on.c.iloc[-1] > g.o.iloc[0])) if len(on) else nan,
            'UP_ON_DAY': np.where(np.isnan(vwap), np.nan, ((c > float(r.o.iloc[0])) & (c > vwap)).astype(float)),
            'VALUE_HIGH': np.where(np.isnan(loc), np.nan, (loc >= 2.0 / 3.0).astype(float)),
            'ABOVE_YDAY': (c > prev_high).astype(float) if prev_high == prev_high else nan,
            'RANGE_EXT_UP': ((sec >= RTH0 + 3600) & (c > ib_high)).astype(float)}))
        prev_high = float(h.max())
    return pd.concat(out, ignore_index=True)


def entries(S):
    """The family's entries (long, second or later higher low, quiet) to the explore end, each with the signs of its own signal bar."""
    E = pd.read_parquet(EVENTS)
    E = E[E.date <= HI]                                    # held-back rows dropped before anything else
    E = E[(E.side == 1) & (E.k >= 2) & E.quiet.notna()]
    E = E[E.quiet.astype(bool)].copy()
    E['sec'] = E['T'].astype(np.int64) - 60                # the signal bar starts at T - 60 and closes at T
    E = E.merge(S, on=['date', 'sec'], how='left')
    E['era'] = ''
    for era, (a, b) in ERAS.items():
        E.loc[(E.date >= a) & (E.date <= b), 'era'] = era
    return E[E.era != ''].reset_index(drop=True)


def kept_signs(E):
    share = {s: float(E[s].mean()) for s in SIGNS}
    return [s for s in SIGNS if KEEP_LO <= share[s] <= KEEP_HI], share


def right_shape(df, kept):
    """1.0 when more than half of the kept signs are true, 0.0 when not, NaN when a kept sign is unknown."""
    n = df[kept].sum(axis=1, skipna=False)
    return n, pd.Series(np.where(n.isna(), np.nan, (n > len(kept) / 2.0).astype(float)), index=df.index)


def sess_stat(v, day):
    """Entry mean with sessions as the unit: one-sided p (mean > 0) from the kit on the per-session sums, 90% band of the entry mean."""
    g = pd.DataFrame({'v': np.asarray(v, float), 'd': np.asarray(day, object)}).groupby('d', sort=True).v.agg(['sum', 'count'])
    s, n = g['sum'].to_numpy(float), g['count'].to_numpy(float)
    out = dict(n=int(n.sum()), sessions=int(len(s)), mean=float(s.sum() / n.sum()) if n.sum() else None)
    if len(s) >= 20:
        idx = V._stationary_idx(len(s), V.optimal_block(s), 2000, np.random.default_rng(1))
        bm = s[idx].sum(axis=1) / n[idx].sum(axis=1)
        out.update(p=float(V.stationary_boot_p(s)), band90=[float(np.quantile(bm, 0.05)), float(np.quantile(bm, 0.95))])
    return out


def sess_diff(va, da, vb, db):
    """Entry mean of a minus entry mean of b, sessions resampled together (a session keeps both its a and its b entries)."""
    A = pd.DataFrame({'v': np.asarray(va, float), 'd': np.asarray(da, object)}).groupby('d').v.agg(['sum', 'count'])
    B = pd.DataFrame({'v': np.asarray(vb, float), 'd': np.asarray(db, object)}).groupby('d').v.agg(['sum', 'count'])
    days = sorted(set(A.index) | set(B.index))
    sa, na = A['sum'].reindex(days).fillna(0).to_numpy(), A['count'].reindex(days).fillna(0).to_numpy()
    sb, nb = B['sum'].reindex(days).fillna(0).to_numpy(), B['count'].reindex(days).fillna(0).to_numpy()
    if na.sum() == 0 or nb.sum() == 0 or len(days) < 20:
        return dict(diff=None)
    idx = V._stationary_idx(len(days), V.optimal_block(sa + sb), 2000, np.random.default_rng(2))
    with np.errstate(invalid='ignore', divide='ignore'):
        d = sa[idx].sum(axis=1) / na[idx].sum(axis=1) - sb[idx].sum(axis=1) / nb[idx].sum(axis=1)
    d = d[np.isfinite(d)]
    return dict(diff=float(sa.sum() / na.sum() - sb.sum() / nb.sum()), band90=[float(np.quantile(d, 0.05)), float(np.quantile(d, 0.95))], p=float((d <= 0).mean()))


def split(ev, flag, col='ex'):
    a, b = ev[ev[flag] == 1], ev[ev[flag] == 0]
    return dict(true=sess_stat(a[col], a.date), false=sess_stat(b[col], b.date), diff=sess_diff(a[col], a.date, b[col], b.date))


def log_look():
    code = hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16]
    lk = dict(family=FAMILY, dataWindow=f'NQ 1m stitched bars 2016-10-03..{HI} (explore; held-back year and 2010-2016 not loaded); grind-up events_10y to {HI}',
              kind='EXPLORE', tests=1, label='Grind-up entries on the right day shape (majority of the kept shape signs): excess above zero on 2016-10..2022? One primary test',
              script='scripts/grind_up/day_shape.py', prereg=PREREG, claimSlug=FAMILY, notes={'user_words': 'Should we change it to make it more affective against the right shape?', 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def prepare():
    R, mn, sg = bars()
    days = set(store.trading_days('2016-09-01', HI))
    S = shape_table(mn, days)
    E = entries(S)
    kept, share = kept_signs(E)
    E['n_true'], E['right'] = right_shape(E, kept)
    S['n_true'], S['right'] = right_shape(S, kept)
    return R, mn, sg, S, E, kept, share


def counts():
    """Counts only: no price after the signal bar's close is read here."""
    _, _, _, S, E, kept, share = prepare()
    out = dict(kept=kept, share_true={k: round(v, 4) for k, v in share.items()}, entries={}, right_share={}, unknown_shape=int(E.right.isna().sum()),
               all_minutes_right_share=round(float(S[(S.sec >= 57540) & (S.sec <= 75540)].right.mean()), 4))
    for era in ERAS:
        e = E[E.era == era]
        out['entries'][era] = dict(n=int(len(e)), sessions=int(e.date.nunique()), right=int((e.right == 1).sum()), other=int((e.right == 0).sum()),
                                   share_true={s: round(float(e[s].mean()), 3) for s in SIGNS})
        out['right_share'][era] = round(float(e.right.mean()), 4)
    os.makedirs(OUT, exist_ok=True)
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    E[['date', 'T', 'era'] + SIGNS + ['n_true', 'right']].to_parquet(os.path.join(OUT, 'entry_signs.parquet'))     # signs only, for the independent re-derivation
    print(json.dumps(out, indent=1))


def sim1_form(E_right, E_all):
    """The form Sim1 would trade: the day's first RIGHT SHAPE signal, out 15:55, stop 4 U, one MNQ at today's ADR20, cost 1 point (row 337's builder)."""
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan'))
    import roster_priority as RP
    B = RP.bars()
    so, _ = RP.so_trades(B)
    br, _ = RP.br_trades(B)
    adr = pd.concat([so[['day', 'adr']], br[['day', 'adr']]]).drop_duplicates('day').set_index('day').adr
    cols, out = ['date', 'T', 'side', 'k', 'quiet', 'px_T', 'u_T'], {}
    for name, G in (('right_shape', E_right), ('plain', E_all)):
        T, parity = RP.gu_trades(B, adr, book=G[cols].copy())
        usd = RP.usd(T.gross / T.adr - RP.COST / RP.ADR_NOW)
        out[name] = dict(parity=round(parity, 4))
        for era, (a, b) in ERAS.items():
            m = ((T.day >= a) & (T.day <= b)).to_numpy()
            u = usd[m]
            yrs = (pd.Timestamp(b) - max(pd.Timestamp(a), pd.Timestamp(RP.LO))).days / 365.25
            out[name][era] = dict(trades=int(m.sum()), a_year=round(m.sum() / yrs, 1), usd_a_trade=round(float(u.mean()), 2), usd_a_year=round(float(u.sum()) / yrs, 0),
                                  win=round(float((u > 0).mean()), 3), median=round(float(u.median()), 2), worst=round(float(u.min()), 0), spread=round(float(u.std()), 0))
    return out


def run():
    cpath = os.path.join(OUT, 'counts.json')
    if not os.path.exists(cpath):
        sys.exit('run the counts stage first (the kept signs are frozen before the look)')
    if os.path.exists(os.path.join(OUT, 'result.json')):
        sys.exit('result.json exists: this look was already taken')
    R, mn, sg, S, E, kept, _ = prepare()
    assert kept == json.load(open(cpath))['kept'], 'kept signs differ from the frozen counts step'
    P = S.pivot_table(index='date', columns='sec', values='right', aggfunc='first').sort_index()
    slid = P.shift(SLIDE).stack().rename('right_slid').reset_index()            # the shape of the session 20 sessions earlier, same minute
    E = E.merge(slid, on=['date', 'sec'], how='left')
    look = log_look()
    print('look', look)
    res, parts = dict(look=look, kept=kept, eras={}), []
    for era, (D0, D1) in ERAS.items():
        ev, fr = E[E.era == era].copy().reset_index(drop=True), {}
        ev = R.attach_outcomes(ev, D0, D1, sigma_df=sg, minutes=mn, clean=True, frames=fr)
        ev['ex'] = ev.m_day - ev.base_day
        px_ok = float((ev.px_check < 1e-6).mean())
        ev = ev[np.isfinite(ev.ex) & ev.right.notna()].copy()
        M = fr['mday']
        SR = P.reindex(index=M.index, columns=M.columns)
        base_r, base_o = M.where(SR == 1).mean(axis=0), M.where(SR == 0).mean(axis=0)
        ev['ex_matched'] = ev.m_day - np.where(ev.right == 1, ev.sec.map(base_r), ev.sec.map(base_o))
        rt, ot = ev[ev.right == 1], ev[ev.right == 0]
        ps = pd.DataFrame({'v': rt.ex.to_numpy(), 'd': rt.date.to_numpy(object)}).groupby('d').v.sum().sort_values(ascending=False)
        res['eras'][era] = dict(
            px_parity=round(px_ok, 4), all_entries=sess_stat(ev.ex, ev.date), right=sess_stat(rt.ex, rt.date), other=sess_stat(ot.ex, ot.date),
            right_minus_other=sess_diff(rt.ex, rt.date, ot.ex, ot.date), right_matched=sess_stat(rt.ex_matched, rt.date), other_matched=sess_stat(ot.ex_matched, ot.date),
            shape_alone=dict(extra_move_same_clock=float((base_r - M.mean(axis=0)).loc[57540:75540].mean()), minutes_right_share=float(np.nanmean(SR.loc[:, 57540:75540].to_numpy()))),
            signs={s: split(ev, s) for s in SIGNS}, ladder={int(k): dict(n=int(len(g)), mean=float(g.ex.mean())) for k, g in ev.groupby('n_true')},
            slid_placebo=split(ev[ev.right_slid.notna()], 'right_slid')['diff'],
            by_year={y: dict(right_n=int((g.right == 1).sum()), right=float(g.ex[g.right == 1].mean()), other_n=int((g.right == 0).sum()), other=float(g.ex[g.right == 0].mean()))
                     for y, g in ev.groupby(ev.date.str[:4])},
            top5_share=float(ps.head(5).sum() / ps.sum()) if ps.sum() > 0 else None)
        parts.append(ev[['date', 'T', 'era', 'px_T', 'u_T'] + SIGNS + ['n_true', 'right', 'right_slid', 'm_day', 'base_day', 'ex', 'ex_matched']])
    del mn
    allE = pd.concat(parts, ignore_index=True)
    allE.to_parquet(os.path.join(OUT, 'entries.parquet'))
    res['sim1_form'] = sim1_form(E[E.right == 1], E)
    o, r = res['eras']['older'], res['eras']['recent']
    c = dict(a=bool(o['right']['mean'] > 0 and o['right'].get('p', 1) < 0.05), a_sign=bool(o['right']['mean'] > 0), b=bool(r['right']['mean'] > 0),
             c=bool((o['right_minus_other']['diff'] or -1) > 0 and (r['right_minus_other']['diff'] or -1) > 0),
             d=bool(o['right_matched']['mean'] > 0 and r['right_matched']['mean'] > 0), e=bool(o['right']['n'] >= MIN_RIGHT and r['right']['n'] >= MIN_RIGHT))
    rest = c['b'] and c['c'] and c['d'] and c['e']
    res['conditions'], res['verdict'] = c, 'PASS' if (c['a'] and rest) else 'LEAN' if (c['a_sign'] and rest) else 'NOT SHOWN'
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('VERDICT', res['verdict'], c)
    for era in ERAS:
        x = res['eras'][era]
        print(era, 'parity', x['px_parity'], '| all', x['all_entries'], '\n  right', x['right'], '\n  other', x['other'], '\n  right-other', x['right_minus_other'],
              '\n  right matched', x['right_matched'], '| shape alone', x['shape_alone'], '\n  slid placebo', x['slid_placebo'], '| top5', x['top5_share'])
    print(json.dumps(res['sim1_form'], indent=0))


def selftest():
    """Synthetic day: every sign checked by hand at chosen bars; and a cut-short day must give the same signs up to the cut (no lookahead)."""
    rows = []
    for d, base in (('2020-01-06', 100.0), ('2020-01-07', 100.0)):
        for s in range(RTH0 - 600, RTH0 + 3 * 3600, 60):
            i = (s - RTH0) // 60
            c = base + (0.05 * i if d == '2020-01-07' else -0.02 * i)             # day 2 climbs all session, day 1 drifts down
            rows.append(dict(date=d, sec=s, o=c - 0.02, h=c + 0.5, l=c - 0.5, c=c, v=10.0))
    mn = pd.DataFrame(rows)
    S = shape_table(mn, {'2020-01-06', '2020-01-07'})
    a = S[(S.date == '2020-01-07') & (S.sec == RTH0 + 2 * 3600)].iloc[0]
    assert a.OVN_UP == 1 and a.UP_ON_DAY == 1 and a.RANGE_EXT_UP == 1 and a.ABOVE_YDAY == 1, a.to_dict()
    assert a.VALUE_HIGH == 0, 'a straight climb keeps its time median near the middle of the range'
    b = S[(S.date == '2020-01-06') & (S.sec == RTH0 + 2 * 3600)].iloc[0]
    assert b.OVN_UP == 0 and b.UP_ON_DAY == 0 and b.RANGE_EXT_UP == 0 and np.isnan(b.ABOVE_YDAY), b.to_dict()
    early = S[(S.date == '2020-01-07') & (S.sec == RTH0 + 1800)].iloc[0]
    assert early.RANGE_EXT_UP == 0, 'no range extension before 10:30'
    cut = RTH0 + 5400
    S2 = shape_table(mn[~((mn.date == '2020-01-07') & (mn.sec > cut))], {'2020-01-06', '2020-01-07'})
    x = S[(S.date == '2020-01-07') & (S.sec <= cut)].reset_index(drop=True)
    y = S2[S2.date == '2020-01-07'].reset_index(drop=True)
    pd.testing.assert_frame_equal(x, y)
    n, rt = right_shape(pd.DataFrame({'A': [1, 1, 0, np.nan], 'B': [1, 0, 0, 1], 'C': [1, 0, 0, 1]}), ['A', 'B', 'C'])
    assert rt.iloc[0] == 1 and rt.iloc[1] == 0 and rt.iloc[2] == 0 and np.isnan(rt.iloc[3])
    rng = np.random.default_rng(0)
    day = np.repeat(np.arange(300).astype(str), 3)
    st = sess_stat(rng.normal(0.3, 1, 900), day)
    assert st['p'] < 0.01 and st['band90'][0] < st['mean'] < st['band90'][1], st
    df = sess_diff(rng.normal(0.3, 1, 900), day, rng.normal(0.0, 1, 900), day)
    assert df['diff'] > 0 and df['p'] < 0.05, df
    print('selftest ok')


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'counts': counts, 'run': run}.get(stage, lambda: sys.exit('usage: day_shape.py selftest | counts | run'))()
