"""Row 598: the ONE held-back read (2025-05-17..2026-12-14) of the pre-CPI NQ long and the retail day-before long (NQ / ES / RTY).
User's go 2026-12-15 evening ("Yes, spend the held-back look"). Prereg docs/RELEASE_HELD_BACK_PREREG_20261215.md.
Reuses release_grid (build_calendar, Bars, adr20, SPECS) and release_windows (window_values, xs, weekday_pool) exactly (hr-022).
  explore-check            the exact pipeline on 2022-01-01..2025-05-16; must reproduce row 595 (CPI/NQ PRE_2H +27.91 n 41; RETAIL DAY_BEFORE NQ +133.96 / ES +58.94 / RTY +26.07, n 45)
  sealed --look-id N       the one held-back read, after spendSealedLook() returned N (separate command, cv-111)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_held_back.py <stage>"""
import json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan'))
import release_grid as RG  # noqa: E402
import release_windows as RW  # noqa: E402

SETS = {   # set -> (cells, expected CHECK $ / n from row 595, output folder)
    'cpi_retail': ([('CPI', 'NQ', 'PRE_2H', +1), ('RETAIL', 'NQ', 'DAY_BEFORE', +1), ('RETAIL', 'ES', 'DAY_BEFORE', +1), ('RETAIL', 'RTY', 'DAY_BEFORE', +1)],
                   {'CPI/NQ/PRE_2H': (27.91, 41), 'RETAIL/NQ/DAY_BEFORE': (133.96, 45), 'RETAIL/ES/DAY_BEFORE': (58.94, 45), 'RETAIL/RTY/DAY_BEFORE': (26.07, 45)}, 'release_held_back'),
    # row 599b (user 'Spend it' 2026-12-15): the payrolls seat as built = AGAINST the first 5 minutes, NQ / RTY out 09:30, ES out 10:30 (d = -1 on the WITH-signed points)
    'payrolls': ([('NFP', 'NQ', 'AFTER_1H', -1), ('NFP', 'ES', 'AFTER_2H', -1), ('NFP', 'RTY', 'AFTER_1H', -1)],
                 {'NFP/NQ/AFTER_1H': (43.81, 40), 'NFP/ES/AFTER_2H': (39.28, 40), 'NFP/RTY/AFTER_1H': (13.73, 40)}, 'release_held_back_payrolls')}
SET = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--set=')), 'cpi_retail')
CELLS, EXPECT, OUT_NAME = SETS[SET]
STOP_ADR = 0.25   # the seat's safety stop, 0.25 full-session ADR20 from the fill (reported beside, payrolls only)
SEALED = (pd.Timestamp('2025-05-17'), pd.Timestamp('2026-12-14'))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', OUT_NAME); os.makedirs(OUT, exist_ok=True)


def load_sealed(root, cols, d0, d1):
    df = pd.read_parquet(f'{RG.SC}/stitched_1m_{root}.parquet', columns=list(cols) + ['trade_date'], filters=[('trade_date', '>=', d0), ('trade_date', '<=', d1)])
    assert df.index.is_monotonic_increasing and df.index.tz is not None and pd.Timestamp(df.trade_date.max()) <= d1
    return df


def evaluate(w0, w1, sealed):
    if sealed: RG.CUT = w1                     # build_calendar reads the module CUT: extend it ONLY in the sealed read
    cal = RG.with_shared(RG.build_calendar()); listed = RG.listed_by_clock(cal)
    load0 = w0 - pd.Timedelta(days=60); out = {}
    for rep, root, win, d in CELLS:
        clock = RG.CLOCK[rep]
        df = load_sealed(root, ['open', 'high', 'low', 'close'], load0, w1) if sealed else RG.load_bars(root, ['open', 'high', 'low', 'close'], load0, w1)
        A = RG.adr20(df); B = RG.Bars(df); sess = pd.DatetimeIndex(sorted(df.trade_date.unique())); sess = sess[sess.dayofweek < 5]
        sig, en, ex, adr = RW.window_values(B, A, sess, clock, sess)[win]; x, pts = RW.xs(sig, en, ex, adr)
        S = RG.SPECS[root]; usd = pd.Series(d * pts * S['usd'] - S['cost'], index=sess); ok = pd.Series(np.isfinite(x), index=sess)
        inwin = (sess >= w0) & (sess <= w1)
        rdates = set(cal.date[cal.report == rep]); isrep = sess.isin(rdates) & inwin & ok.to_numpy()
        wd = pd.Series(sess[isrep].dayofweek).value_counts(normalize=True); use = set(wd[wd >= 0.10].index)
        isord = inwin & ok.to_numpy() & ~sess.isin(listed[clock]) & np.isin(sess.dayofweek, list(use))
        r, o = usd[isrep].to_numpy(), usd[isord].to_numpy(); n = len(r)
        stop_usd = None
        if SET == 'payrolls':
            c0 = RW.mins(clock); o5, o1, o2 = RG.offsets(clock); xm = c0 + (o1 if win == 'AFTER_1H' else o2); side = d * np.sign(sig); sv = []
            for j in np.where(isrep)[0]:
                t_in = RW.at(pd.DatetimeIndex([sess[j]]), c0 + 5)[0]; t_out = RW.at(pd.DatetimeIndex([sess[j]]), xm)[0]
                i0 = np.searchsorted(B.st, t_in); i1 = np.searchsorted(B.st, t_out - RG.MIN, side='right')
                s_, e_ = float(side[j]), float(en[j]); lvl = e_ - s_ * STOP_ADR * float(adr[j]); px = float(ex[j])
                for q in range(i0, i1):
                    if (s_ > 0 and B.low[q] <= lvl) or (s_ < 0 and B.high[q] >= lvl):
                        px = min(B.open[q], lvl) if s_ > 0 else max(B.open[q], lvl); break   # cv-030: past the stop at the open -> fill at the open
                sv.append(s_ * (px - e_) * S['usd'] - S['cost'])
            stop_usd = round(float(np.mean(sv)), 2) if sv else None
        t0 = float(r.mean() / (r.std(ddof=1) / np.sqrt(n))) if n > 2 else float('nan')
        tw = float((r.mean() - o.mean()) / np.sqrt(r.var(ddof=1) / n + o.var(ddof=1) / len(o))) if n > 2 else float('nan')
        out[f'{rep}/{root}/{win}'] = dict(n=n, usd_trade=round(float(r.mean()), 2), win=round(float(np.mean(r > 0)), 3), sd=round(float(r.std(ddof=1)), 2), t_vs_zero=round(t0, 3),
                                          ordinary_usd=round(float(o.mean()), 2), stop_usd=stop_usd, n_ordinary=int(len(o)), t_vs_ordinary=round(tw, 3),
                                          dates=[str(x.date()) for x in sess[isrep]], per_trade=[round(float(v), 2) for v in r])
        del df, B
    return out


def verdict(c):
    if not c['n']: return 'NO_DATA'
    if c['usd_trade'] > 0 and c['t_vs_zero'] >= 1.645: return 'CONFIRMED'
    return 'LEAN' if c['usd_trade'] > 0 else 'NOT_CONFIRMED'


def explore_check():
    res = evaluate(pd.Timestamp('2022-01-01'), RG.CUT, False); bad = 0
    for k, c in res.items():
        e, n = EXPECT[k]; good = abs(c['usd_trade'] - e) < 0.01 and c['n'] == n; bad += not good
        z18 = c['usd_trade'] / (c['sd'] / np.sqrt(18)) if c['sd'] else float('nan')
        print(f"{'OK  ' if good else 'FAIL'} {k:22s} n {c['n']:3d} $ {c['usd_trade']:+8.2f} (expect {e:+.2f} n {n}) stop arm {c['stop_usd']}  sd {c['sd']:.1f}  -> at this mean, n 18 gives t {z18:.2f}")
    sys.exit(1 if bad else 0)


def sealed(look):
    res = evaluate(*SEALED, True)
    for k, c in res.items():
        c['verdict'] = verdict(c)
        print(f"{k:22s} {c['verdict']:13s} n {c['n']:3d}  $ a trade {c['usd_trade']:+8.2f}  win {c['win']:.0%}  t vs 0 {c['t_vs_zero']:+.2f}  | ordinary days {c['ordinary_usd']:+.2f} (n {c['n_ordinary']}), t vs ordinary {c['t_vs_ordinary']:+.2f}  | with the 0.25 ADR20 stop {c['stop_usd']}")
    json.dump(dict(look_id=look, window=[str(SEALED[0].date()), str(SEALED[1].date())], cells=res), open(os.path.join(OUT, 'result.json'), 'w'), indent=1)


if __name__ == '__main__':
    if sys.argv[1] == 'explore-check': explore_check()
    elif sys.argv[1] == 'sealed':
        if '--look-id' not in sys.argv: sys.exit('refusing: sealed needs --look-id from spendSealedLook() (hr-023)')
        sealed(sys.argv[sys.argv.index('--look-id') + 1])
    else: sys.exit(__doc__)
