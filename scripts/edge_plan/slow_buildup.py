"""Slow build-up: does the ease-of-movement ratio over the last day(s) say which way the next session breaks? (register row 292, FROZEN
prereg docs/SLOW_BUILDUP_PREREG_20261204.md, family / claim slow_buildup_20261204). User 2026-12-04: "It was a huge break, so I don't
understand how huge breaks like that just sort of come out of nowhere"; "I do think that the ratio makes sense and we should keep that lead
warm because it might be cumulative to the next one"; "Do the slow build up. It might be related".
Rows 285 C / 289 C: a break is not visible 15-45 minutes ahead in bars or trades. This row moves the lens out to HOURS AND DAYS and uses the
user's ratio as the build-up reading.
Decisions: one per session part. RTH: read at 09:30 everything from 09:30 the day before; enter at the 09:35 open, exit at the 16:00 close.
Globex: read at the 18:00 reopen the whole previous trade date; enter at the 18:05 open, exit at the 09:30 close. Flat by 16:59 either way.
Readings over the window (per-minute by-side sums of every trade, row 290's cache):
  ER  = log((up movement / contracts bought at the ask) / (down movement / contracts sold at the bid))   the user's ratio (ER1 = 1 day, ER3 = 3 days)
  EFF = (up movement - down movement) / (up + down)        how straight price went        }  ER is almost exactly 2 x (EFF - IMB):
  IMB = (bought at ask - sold at bid) / (both)              who was the aggressor          }  reported so we can see which half speaks
  TR  = price change over the window / ADR20                plain trend (comparison)
Each reading is judged against its own prior 60 sessions (same part): above / below the median, and top / bottom fifth (hr-003).
T1 (the claim): on BIG sessions (|move| in the top fifth of the prior 250), did ER1's side match the direction of the move?
T2 (the money): when ER1 is in its top / bottom fifth, trade its side for the session part; mean return in ADR20, dollars after costs.
T3 (the stack): row 290's intraday ratio events ride better on days when the slow ratio agrees with them than when it disagrees?
Stages: selftest | count (decisions only) | run (logs ONE look first, hr-023). Needs row 290's `agg` cache.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/slow_buildup.py <stage>"""
import argparse
import gc
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), HERE, os.path.join(ROOT, 'scripts', 'fable_review_20261112'), os.path.join(ROOT, 'scripts', 'vacuum_sim')):
    sys.path.insert(0, p)
import validate as V  # noqa: E402
import drop_anticipation as DA  # noqa: E402
import quiet_wakeup as Q  # noqa: E402
import wakeup_science as W  # noqa: E402
import ease_asym as EA  # noqa: E402

FAMILY = 'slow_buildup_20261204'
PREREG = 'docs/SLOW_BUILDUP_PREREG_20261204.md'
EXPLORE, ERAS = Q.EXPLORE, W.ERAS
REF_N, REF_MIN, BIG_N, BIG_MIN, BIG_PCT, EXT_LO, EXT_HI = 60, 30, 250, 100, 0.80, 0.20, 0.80
MIN_VALID = {1: 600, 3: 1800}                     # minutes with trade sums a 1-day / 3-day window needs
HIT_FLOOR, SEED = 0.03, 292_001
READS = ['ER1', 'ER3', 'EFF1', 'IMB1', 'TR1']
SM = {'glx_entry': (5, 20), 'glx_exit': (800, 929), 'rth_read': (800, 929), 'rth_entry': (935, 945), 'rth_exit': (1110, 1319)}   # minutes since 18:00 ET
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'slow_buildup')
EVENTS_290 = os.path.join(ROOT, 'scratch', 'edge_plan', 'ease_asym', 'events_{}.parquet')


# ---------------------------------------------------------------- decisions and readings (no outcome unless asked)
def pick(sm, lo, hi, first):
    """Index (within one trade date's rows, sm increasing) of the first row with sm >= lo (first=True) or the last with sm <= hi; -1 if it
    falls outside [lo, hi]."""
    if first:
        i = int(np.searchsorted(sm, lo, 'left'))
        return i if i < len(sm) and sm[i] <= hi else -1
    i = int(np.searchsorted(sm, hi, 'right')) - 1
    return i if i >= 0 and sm[i] >= lo else -1


def build(B, with_outcome=False):
    """One row per (trade date, part) decision with the slow readings; entry / exit / return only when with_outcome."""
    B = B.sort_values('ns', kind='stable').reset_index(drop=True)
    sm = ((B.clock.to_numpy() - 1081) % 1440).astype(int)
    con = B.contract.to_numpy(); close = B.close.to_numpy(float)
    r2 = np.r_[0.0, np.diff(close)]; r2[np.r_[True, con[1:] != con[:-1]]] = 0.0          # price change, a contract roll's jump left out
    val = B.askv.notna().to_numpy()
    cs = {c: np.r_[0.0, np.cumsum(np.where(val, B[c].to_numpy(float), 0.0))] for c in ('upm', 'dnm', 'askv', 'bidv')}
    cs['r'], cs['n'] = np.r_[0.0, np.cumsum(r2)], np.r_[0, np.cumsum(val)]
    adr = Q.adr20(B)
    dkey = B.trade_date.to_numpy(); days, first = np.unique(dkey, return_index=True); last = np.r_[first[1:], len(B)] - 1
    rng = pd.Series(B.high.to_numpy(float)).groupby(dkey).max().to_numpy() - pd.Series(B.low.to_numpy(float)).groupby(dkey).min().to_numpy()
    rth_read = np.full(len(days), -1)
    for k in range(len(days)):
        j = pick(sm[first[k]:last[k] + 1], *SM['rth_read'], first=False)
        rth_read[k] = first[k] + j if j >= 0 else -1

    def window(e, s, w):
        if e < 0 or s < 0:
            return dict.fromkeys(['ER', 'EFF', 'IMB', 'TR'], np.nan)
        S = {c: cs[c][e + 1] - cs[c][s + 1] for c in cs}
        if S['n'] < MIN_VALID[w] or min(S['upm'], S['dnm'], S['askv'], S['bidv']) <= 0:
            return dict.fromkeys(['ER', 'EFF', 'IMB', 'TR'], np.nan)
        return dict(ER=float(np.log((S['upm'] / S['askv']) / (S['dnm'] / S['bidv']))), EFF=float((S['upm'] - S['dnm']) / (S['upm'] + S['dnm'])),
                    IMB=float((S['askv'] - S['bidv']) / (S['askv'] + S['bidv'])), TR=float(S['r']))

    rows = []
    for k in range(4, len(days)):
        a = float(adr.get(pd.Timestamp(days[k]), np.nan)); seg = slice(first[k], last[k] + 1); s_k = sm[seg]
        for part in ('GLX', 'RTH'):
            if part == 'GLX':
                e, s1, s3 = last[k - 1], last[k - 2], last[k - 4]
                i_in, i_out = pick(s_k, *SM['glx_entry'], first=True), pick(s_k, *SM['glx_exit'], first=False)
            else:
                e, s1, s3 = rth_read[k], rth_read[k - 1], rth_read[k - 3]
                i_in, i_out = pick(s_k, *SM['rth_entry'], first=True), pick(s_k, *SM['rth_exit'], first=False)
            w1, w3 = window(e, s1, 1), window(e, s3, 3)
            row = dict(trade_date=pd.Timestamp(days[k]), part=part, adr=a, ER1=w1['ER'], ER3=w3['ER'], EFF1=w1['EFF'], IMB1=w1['IMB'],
                       TR1=w1['TR'] / a if a > 0 else np.nan, prange=rng[k - 1] / a if a > 0 else np.nan,
                       read_ns=int(B.ns.iloc[e]) if e >= 0 else -1, tradable=bool(i_in >= 0 and i_out > i_in and a > 0))
            if with_outcome:
                ok = row['tradable'] and con[first[k] + i_in] == con[first[k] + i_out]
                pts = float(close[first[k] + i_out] - B.open.iloc[first[k] + i_in]) if ok else np.nan
                row.update(entry_ns=int(B.ns.iloc[first[k] + i_in]) if ok else -1, pts=pts, ret=pts / a if ok else np.nan)
            rows.append(row)
    return refs(pd.DataFrame(rows), with_outcome)


def refs(E, with_outcome):
    """Per part, against the prior 60 sessions: side of each reading vs its median (sg_*) and top / bottom fifth (ex_*); the prior session's
    range tercile; and, with outcomes, the BIG flag (|return| in the top fifth of the prior 250 sessions)."""
    out = []
    for _, X in E.groupby('part', sort=False):
        X = X.sort_values('trade_date').copy()
        roll = lambda s, q: s.rolling(REF_N, min_periods=REF_MIN).quantile(q).shift(1)   # noqa: E731
        for c in READS:
            med, lo, hi = roll(X[c], 0.5), roll(X[c], EXT_LO), roll(X[c], EXT_HI)
            X['sg_' + c] = np.where(X[c].notna() & med.notna(), np.sign(X[c] - med), 0.0)
            X['ex_' + c] = np.where(X[c] >= hi, 1.0, np.where(X[c] <= lo, -1.0, 0.0))
        t1, t2 = roll(X.prange, 1 / 3), roll(X.prange, 2 / 3)
        X['size3'] = np.where(X.prange >= t2, 'top', np.where(X.prange <= t1, 'bottom', np.where(t1.notna(), 'middle', 'none')))
        if with_outcome:
            a = X.ret.abs()
            X['big'] = a >= a.rolling(BIG_N, min_periods=BIG_MIN).quantile(BIG_PCT).shift(1)
        out.append(X)
    return pd.concat(out, ignore_index=True)


def counts(E):
    return {p: dict(decisions=int(len(X)), tradable=int(X.tradable.sum()), with_ER1=int(X.ER1.notna().sum()), with_ER3=int(X.ER3.notna().sum()),
                    ER1_top_fifth=int((X.ex_ER1 == 1).sum()), ER1_bottom_fifth=int((X.ex_ER1 == -1).sum()),
                    per_year={str(y): int(n) for y, n in X[X.ex_ER1 != 0].trade_date.dt.year.value_counts().sort_index().items()})
            for p, X in ((p, E[E.part == p]) for p in ('RTH', 'GLX'))}


def count_stage():
    out = {}
    for root in ('NQ', 'ES'):
        B = EA.frame(root); E = build(B)
        E.to_parquet(os.path.join(OUT, f'decisions_{root}.parquet'))
        out[root] = dict(with_ticks=float(B.askv.notna().mean()), **counts(E))
        del B; gc.collect()
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------- outcomes and tests
def log_look(notes):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES 1-min bars + per-minute by-side trade sums {EXPLORE[0]}..{EXPLORE[1]}; row 290 ER events (look 853) re-split', kind='EXPLORE', tests=5,
        label='Slow build-up: the ease ratio over the prior day as a direction call for the next session part (T1 side vs big moves, T2 trade its top / bottom fifth; RTH, Globex) and stacked with the intraday ratio of row 290 (T3); two-sided',
        script='scripts/edge_plan/slow_buildup.py', prereg=PREREG, claimSlug=FAMILY, ref='slow_buildup_20261204_run1', notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def boot_p(v, dates):
    """Two-sided p of mean(v) = 0: the larger of the day-block and the month-block bootstrap (slow readings overlap from day to day)."""
    d = pd.to_datetime(pd.Series(dates))
    m = Q.boot_mean(np.asarray(v, float), d.to_numpy(), seed=SEED)
    mm = Q.boot_mean(np.asarray(v, float), d.dt.to_period('M').astype(str).to_numpy(), seed=SEED)
    return max(EA.two_sided(m), EA.two_sided(mm)), [float(np.percentile(m, 5)), float(np.percentile(m, 95))], float(np.std(m))


def era_means(dates, v):
    d = pd.to_datetime(pd.Series(dates)).to_numpy(); v = np.asarray(v, float)
    return {k: (float(v[(d >= np.datetime64(lo)) & (d <= np.datetime64(hi))].mean()) if ((d >= np.datetime64(lo)) & (d <= np.datetime64(hi))).any() else float('nan')) for k, lo, hi in ERAS}


def big_hits(X, c):
    Z = X[X.big & (X['sg_' + c] != 0) & X.ret.notna() & (X.ret != 0)]
    return Z, (Z['sg_' + c] == np.sign(Z.ret)).to_numpy(float)


def t1(X, Y):
    Z, h = big_hits(X, 'ER1'); p, ci, sd = boot_p(h - 0.5, Z.trade_date)
    return dict(effect=float(h.mean() - 0.5), hit=float(h.mean()), ci90=ci, p=p, n=int(len(Z)), mde=2.80 * sd, eras=era_means(Z.trade_date, h - 0.5),
                es=float(big_hits(Y, 'ER1')[1].mean() - 0.5), big_sessions=int(X.big.sum()),
                other_readings={c: [int(len(big_hits(X, c)[0])), float(big_hits(X, c)[1].mean())] for c in READS},
                all_sessions_hit=float((X[(X.sg_ER1 != 0) & X.ret.notna() & (X.ret != 0)].sg_ER1 == np.sign(X[(X.sg_ER1 != 0) & X.ret.notna() & (X.ret != 0)].ret)).mean()))


def traded(X, c):
    Z = X[(X['ex_' + c] != 0) & X.ret.notna()]
    s = Z['ex_' + c].to_numpy(float)
    return Z.assign(s=s, v=s * Z.ret.to_numpy(float), usd=2 * (s * Z.pts.to_numpy(float) - Q.COST), usd_rev=2 * (-s * Z.pts.to_numpy(float) - Q.COST))


def trio(Z):
    return [int(len(Z)), float(Z.v.mean()) if len(Z) else float('nan'), float(Z.usd.mean()) if len(Z) else float('nan')]


def t2(X, Y):
    Z = traded(X, 'ER1'); p, ci, sd = boot_p(Z.v, Z.trade_date)
    return dict(effect=float(Z.v.mean()), ci90=ci, p=p, n=int(len(Z)), usd=float(Z.usd.mean()), usd_rev=float(Z.usd_rev.mean()), mde=2.80 * sd,
                eras=era_means(Z.trade_date, Z.v), es=float(traded(Y, 'ER1').v.mean()), median_pts=float((Z.s * Z.pts).median()),
                by_side={'ratio says up (long)': trio(Z[Z.s == 1]), 'ratio says down (short)': trio(Z[Z.s == -1])},
                by_big={'big sessions': trio(Z[Z.big]), 'other sessions': trio(Z[~Z.big])},
                by_prior_range={k: trio(Z[Z.size3 == k]) for k in ('top', 'middle', 'bottom')},
                other_readings={c: trio(traded(X, c)) for c in READS},
                rank_corr_with_ER1={c: float(X[['ER1', c]].corr(method='spearman').iloc[0, 1]) for c in ('EFF1', 'IMB1', 'TR1', 'ER3')})


def stack_split(ev, slow):
    """Row 290's ER RTH events with the slow ratio's side for their trade date (as read at 09:30): agree / disagree arms."""
    ev = ev[(ev.kind == 'ER') & (ev.part == 'RTH') & ev.ride_a.notna()].copy()
    ev['slow'] = slow.reindex(ev.trade_date).to_numpy(float)
    ev = ev[ev.slow.notna() & (ev.slow != 0)]
    return ev[ev.slow == ev.s], ev[ev.slow != ev.s]


def t3(Ex, Ey, evx, evy):
    from zlookback import boot_diff
    slow = lambda E: E[E.part == 'RTH'].set_index('trade_date').sg_ER1                  # noqa: E731
    A, D = stack_split(evx, slow(Ex)); Ay, Dy = stack_split(evy, slow(Ey))
    dd = boot_diff(A.trade_date.to_numpy(), A.ride_a.to_numpy(float), D.trade_date.to_numpy(), D.ride_a.to_numpy(float), seed=SEED)
    arm = lambda Z: [int(len(Z)), float(Z.ride_a.mean()), float(Z.usd.mean())]          # noqa: E731
    era = lambda lo, hi: float(A[(A.trade_date >= lo) & (A.trade_date <= hi)].ride_a.mean() - D[(D.trade_date >= lo) & (D.trade_date <= hi)].ride_a.mean())   # noqa: E731
    return dict(effect=float(A.ride_a.mean() - D.ride_a.mean()), ci90=[float(np.percentile(dd, 5)), float(np.percentile(dd, 95))], p=EA.two_sided(dd),
                mde=2.80 * float(np.std(dd)), agree=arm(A), disagree=arm(D), eras={k: era(lo, hi) for k, lo, hi in ERAS},
                es=float(Ay.ride_a.mean() - Dy.ride_a.mean()))


def tests(Ex, Ey, evx, evy):
    res = {}
    for p in ('RTH', 'GLX'):
        X, Y = Ex[Ex.part == p], Ey[Ey.part == p]
        res[f'T1_{p}'], res[f'T2_{p}'] = t1(X, Y), t2(X, Y)
    res['T3_STACK'] = t3(Ex, Ey, evx, evy)
    for (k, r), a in zip(res.items(), V.holm([r['p'] for r in res.values()])):
        sg = np.sign(r['effect']); same = all(np.sign(v) == sg for v in r['eras'].values()) and np.sign(r['es']) == sg
        r['holm'] = float(a)
        if k[:2] == 'T1':
            r['pass'] = bool(a < 0.10 and abs(r['effect']) >= HIT_FLOOR and same)
        elif k[:2] == 'T2':
            r['lead'] = bool(a < 0.10 and same and (r['usd'] if sg > 0 else r['usd_rev']) > 0)
            r['direction'] = 'with the ratio' if sg > 0 else 'against the ratio'
        else:
            r['pass'] = bool(a < 0.10 and same)
    return res


def main_run():
    mk = os.path.join(OUT, 'look.txt')
    if os.path.exists(mk) and not os.path.exists(os.path.join(OUT, 'result.json')):
        print('resuming under', open(mk).read().strip(), flush=True)           # the look is in the ledger and no outcome was saved: no second look
    else:
        look = log_look(json.load(open(os.path.join(OUT, 'counts.json')))); open(mk, 'w').write(look + '\n'); print(look, flush=True)
    Es = {}
    for root in ('NQ', 'ES'):
        B = EA.frame(root); Es[root] = build(B, with_outcome=True); Es[root].to_parquet(os.path.join(OUT, f'outcomes_{root}.parquet'))
        del B; gc.collect()
    res = tests(Es['NQ'], Es['ES'], pd.read_parquet(EVENTS_290.format('NQ')), pd.read_parquet(EVENTS_290.format('ES')))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    e3 = lambda d, n=3: json.dumps({k: round(v, n) for k, v in d.items()})              # noqa: E731
    for k, r in res.items():
        if k[:2] == 'T1':
            print(f"{k}: on big sessions the slow ratio's side matched the move {r['hit']:.3f} ({r['effect']:+.3f} vs a coin) [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} "
                  f"n {r['n']} MDE {r['mde']:.3f} eras {e3(r['eras'])} ES {r['es']:+.3f} | all sessions {r['all_sessions_hit']:.3f} | other readings [n, hit] {r['other_readings']} | PASS {r['pass']}")
        elif k[:2] == 'T2':
            print(f"{k}: {r['effect']:+.4f} ADR20 [90% {r['ci90'][0]:+.4f}, {r['ci90'][1]:+.4f}] p {r['p']:.4f} Holm {r['holm']:.3f} n {r['n']} $ with {r['usd']:+.2f} / against {r['usd_rev']:+.2f} median pts {r['median_pts']:+.1f} "
                  f"MDE {r['mde']:.4f} eras {e3(r['eras'], 4)} ES {r['es']:+.4f} | {r['by_side']} | {r['by_big']} | prior range {r['by_prior_range']} | other readings [n, ADR20, $] {r['other_readings']} | "
                  f"rank corr with ER1 {e3(r['rank_corr_with_ER1'], 2)} | LEAD {r['lead']} ({r['direction']})")
        else:
            print(f"{k}: agree minus disagree {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} MDE {r['mde']:.3f} | agree [n, ride, $] {r['agree']} | "
                  f"disagree {r['disagree']} | eras {e3(r['eras'])} ES {r['es']:+.3f} | PASS {r['pass']}")


# ---------------------------------------------------------------- selftest (synthetic only)
def ssynth(n_days, seed, plant=False):
    """Full sessions (18:00 -> 16:59, 1,380 minutes). plant: each day has a side h; the day BEFORE, the other side is the aggressor without
    moving price (so the ratio reads h), and on the day itself price drifts h's way."""
    rng = np.random.default_rng(seed); days = pd.bdate_range('2024-01-02', periods=n_days); n = 1380; i = np.arange(n)
    h = rng.choice([-1.0, 1.0], n_days); px = 20000.0; fr = []
    for k, d in enumerate(days):
        sv = rng.normal(0, 30, n); r = 0.02 * sv + rng.normal(0, 0.8, n)
        if plant:
            sv = sv - (h[k + 1] * 6 if k + 1 < n_days else 0.0); r = r + h[k] * 0.03
        path = np.abs(r) + np.abs(rng.normal(0, 1.5, n)); vol = np.abs(sv) + 100
        c = px + np.cumsum(r); o = np.r_[px, c[:-1]]; px = c[-1]
        t0 = (pd.Timestamp(d.strftime('%Y-%m-%d') + ' 18:00', tz=DA.ET) - pd.Timedelta(days=1)).tz_convert('UTC').as_unit('ns').value
        fr.append(pd.DataFrame({'ns': t0 + i * DA.NS_MIN, 'trade_date': d, 'clock': ((1080 + i) % 1440) + 1, 'contract': 'NQH24', 'open': o,
                                'high': np.maximum(o, c) + 0.25, 'low': np.minimum(o, c) - 0.25, 'close': c, 'volume': vol,
                                'upm': (path + r) / 2, 'dnm': (path - r) / 2, 'askv': (vol + sv) / 2, 'bidv': (vol - sv) / 2}))
    return pd.concat(fr, ignore_index=True)


def selftest():
    B = ssynth(120, 1); E = build(B, with_outcome=True); d = sorted(B.trade_date.unique())[80]; prev = sorted(B.trade_date.unique())[79]
    sm = (B.clock - 1081) % 1440
    def er(M):
        return float(np.log((B.upm[M].sum() / B.askv[M].sum()) / (B.dnm[M].sum() / B.bidv[M].sum())))
    row = lambda p: E[(E.trade_date == d) & (E.part == p)].iloc[0]                     # noqa: E731
    D_, P_ = B.trade_date == d, B.trade_date == prev
    assert abs(row('GLX').ER1 - er(P_)) < 1e-9 and abs(row('RTH').ER1 - er((P_ & (sm >= 930)) | (D_ & (sm <= 929)))) < 1e-9
    px = lambda c, col: float(B[D_ & (B.clock == c)][col].iloc[0])                      # noqa: E731
    assert abs(row('RTH').pts - (px(960, 'close') - px(576, 'open'))) < 1e-9 and abs(row('GLX').pts - (px(570, 'close') - px(1086, 'open'))) < 1e-9
    assert row('RTH').read_ns == int(B[D_ & (B.clock == 570)].ns.iloc[0]) and row('GLX').read_ns == int(B[P_].ns.max())
    print('S1 windows, entries and exits exact (RTH: 09:30 yesterday to 09:29, in 09:35, out 16:00; Globex: the whole previous trade date, in 18:05, out 09:30)')
    t0 = int(row('RTH').read_ns); B2 = B.copy(); late = B2.ns > t0
    B2.loc[late, ['upm', 'askv']] *= 3; B2.loc[late, ['open', 'high', 'low', 'close']] += 50
    E0, E2 = build(B), build(B2); keep = (E0.read_ns <= t0).to_numpy()
    cols = READS + ['sg_' + c for c in READS] + ['ex_' + c for c in READS]
    assert keep.sum() > 100 and np.allclose(E0[cols][keep].to_numpy(float), E2[cols][keep].to_numpy(float), equal_nan=True)
    print('S2 causal ok (%d decisions read before the change are identical)' % keep.sum())
    N = build(ssynth(420, 2), with_outcome=True); txt = []
    for p in ('RTH', 'GLX'):
        X = N[N.part == p]; Z, hh = big_hits(X, 'ER1'); T = traded(X, 'ER1')
        txt.append('%s hit %.3f (n %d), trade %+.4f (n %d)' % (p, hh.mean(), len(Z), T.v.mean(), len(T)))
        assert len(Z) > 25 and abs(hh.mean() - 0.5) < 3.5 * 0.5 / np.sqrt(len(Z)) and abs(T.v.mean()) < 3.5 * T.v.std() / np.sqrt(len(T))
    print('S3 null: ' + '; '.join(txt))
    P = build(ssynth(420, 3, plant=True), with_outcome=True); txt = []
    for p in ('RTH', 'GLX'):
        X = P[P.part == p]; Z, hh = big_hits(X, 'ER1'); T = traded(X, 'ER1'); pv = boot_p(T.v, T.trade_date)[0]
        txt.append('%s hit %.3f (n %d), trade %+.4f ADR20 p %.4f (n %d)' % (p, hh.mean(), len(Z), T.v.mean(), pv, len(T)))
        assert hh.mean() > 0.6 and T.v.mean() > 0 and pv < 0.01
    print('S4 planted (yesterday the other side pushed and got nowhere, today breaks this side): ' + '; '.join(txt))
    dts = pd.to_datetime(['2024-01-02', '2024-01-02', '2024-01-03', '2024-01-03'])
    ev = pd.DataFrame({'kind': 'ER', 'part': 'RTH', 'trade_date': dts, 's': [1, -1, 1, -1], 'ride_a': [1.0, -1.0, 0.0, 1.0], 'usd': 0.0})
    A, D = stack_split(ev, pd.Series([1.0, -1.0], index=pd.to_datetime(['2024-01-02', '2024-01-03'])))
    assert list(A.ride_a) == [1.0, 1.0] and list(D.ride_a) == [-1.0, 0.0]
    print('S5 stack split ok (an intraday event agrees when the slow ratio read the same side that morning)')
    print('selftest: 5/5 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'run'])
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    {'selftest': selftest, 'count': count_stage, 'run': main_run}[a.stage]()


if __name__ == '__main__':
    main()
