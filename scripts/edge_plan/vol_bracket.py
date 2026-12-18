"""Row 609: the volatility bracket (FROZEN prereg docs/VOL_BRACKET_PREREG_20261216.md). Usage:
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_bracket.py selftest | pick | check"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ceiling_failed_poke as CF  # noqa: E402
import screen_lib as L  # noqa: E402

FAMILY = CLAIM = 'vol_bracket_20261216'; PREREG = 'docs/VOL_BRACKET_PREREG_20261216.md'; ROOT = CF.ROOT if hasattr(CF, 'ROOT') else os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'vol_bracket'); WIN = {'pick': ('2016-09-09', '2020-12-31'), 'check': ('2021-01-04', '2025-05-16')}
LOOK_BACK, WORK, HOLD, K, COST, EXIT_ET, FIRST, LAST_RTH = 30, 30, 60, 0.5, 6, 1014, 1110, 930     # EXIT_ET 16:54 bar; FIRST 18:30; last decision 15:30
NREF, MINREF, NPCT, MINPCT, FAST, CALM = 20, 10, 60, 30, 0.80, 0.20


def decisions(B):
    """Decision bars (start minute :00 / :30, 18:30..15:30, 30 prior bars of the same session) with R (ticks), slot, part. No outcome."""
    et = B.et.to_numpy(); td = B.trade_date.to_numpy(); h, l = B.high.to_numpy(), B.low.to_numpy(); kk = B.contract.to_numpy()
    first = np.r_[0, np.flatnonzero(td[1:] != td[:-1]) + 1]; start = np.zeros(len(td), np.int64)
    for a, b in zip(first, np.r_[first[1:], len(td)]):
        start[a:b] = a
    ok = (et % 30 == 0) & ((et >= FIRST) | (et <= LAST_RTH)) & ~((et > LAST_RTH) & (et < FIRST)) & (np.arange(len(et)) - start >= LOOK_BACK)
    idx = np.flatnonzero(ok); rows = []
    for i in idx:
        if kk[i - LOOK_BACK] != kk[i]:
            continue
        rows.append((i, pd.Timestamp(td[i]), int(et[i]), int(h[i - LOOK_BACK:i].max() - l[i - LOOK_BACK:i].min())))
    D = pd.DataFrame(rows, columns=['i', 'td', 'et', 'R']); D['part'] = np.where((D.et >= 570) & (D.et <= LAST_RTH), 'RTH', 'Globex')
    return D


def classify(D):
    """ratio = R / median R at the same clock over the prior 20 sessions; pct = rank of ratio among the same clock's prior 60 sessions. Causal (shifted)."""
    D = D.sort_values(['et', 'td']).copy(); g = D.groupby('et')
    D['med'] = g.R.transform(lambda s: s.shift(1).rolling(NREF, min_periods=MINREF).median()); D['ratio'] = D.R / D.med
    def pr(s):
        v = s.to_numpy(float); out = np.full(len(v), np.nan)
        for k in range(len(v)):
            ref = v[max(0, k - NPCT):k]; ref = ref[np.isfinite(ref)]
            if len(ref) >= MINPCT and np.isfinite(v[k]):
                out[k] = (ref < v[k]).mean()
        return pd.Series(out, index=s.index)
    D['pct'] = g.ratio.transform(pr); D['state'] = np.where(D.pct >= FAST, 'FAST', np.where(D.pct < CALM, 'CALM', np.where(D.pct.notna(), 'ORDINARY', None)))
    return D.sort_values('i').reset_index(drop=True)


def bracket(o, h, l, c, et, td, i, R):
    """One bracket from bar i. Returns (side, entry, exit, how, pnl_ticks) or None if neither side traded within WORK bars of the session."""
    d = int(round(K * R)); P = o[i]; up, dn = P + d, P - d; n = len(o)
    for q in range(i, min(i + WORK, n)):
        if td[q] != td[i] or et[q] > EXIT_ET:
            return None
        hu, hd = h[q] >= up, l[q] <= dn
        if hu and hd:
            return (0, P, P, 'BOTH_ONE_BAR', -2 * d)
        if hu or hd:
            s = 1 if hu else -1; e = (max(up, o[q]) if s > 0 else min(dn, o[q])); stop = e - s * 2 * d; tgt = e + s * 2 * d
            # the entry bar: after the fill, the stop / target can be hit within the same bar only if the bar's range covers them
            for r in range(q, min(q + HOLD, n)):
                if td[r] != td[i] or et[r] > EXIT_ET:
                    return (s, e, c[r - 1], 'CLOCK', s * (c[r - 1] - e))
                hs = (l[r] <= stop) if s > 0 else (h[r] >= stop); ht = (h[r] >= tgt) if s > 0 else (l[r] <= tgt)
                if r == q:
                    hs = hs and ((l[r] <= stop) if s > 0 else (h[r] >= stop)); ht = ht and (c[r] * s >= tgt * s)     # on the fill bar a target counts only if the bar CLOSED beyond it
                if hs:
                    x = (min(stop, o[r]) if s > 0 else max(stop, o[r])) if r > q else stop
                    return (s, e, x, 'STOP', s * (x - e))
                if ht:
                    return (s, e, tgt, 'TARGET', s * (tgt - e))
            r = min(q + HOLD, n) - 1
            return (s, e, c[r], 'CLOCK', s * (c[r] - e))
    return None


def run(B, T):
    D = classify(decisions(B)); o, h, l, c, et, td = (B[x].to_numpy() for x in ('open', 'high', 'low', 'close', 'et', 'trade_date'))
    adr = T.adr.to_dict(); rows = []
    for r in D[D.state.notna()].itertuples():
        a = adr.get(r.td, np.nan)
        if not np.isfinite(a) or r.R <= 0:
            continue
        x = bracket(o, h, l, c, et, td, r.i, r.R)
        if x is None:
            continue
        s, e, xp, how, pnl = x
        rows.append(dict(td=r.td, et=r.et, part=r.part, state=r.state, R=r.R, d=int(round(K * r.R)), side=s, how=how, pnl_ticks=pnl, adr=a, net=(pnl - COST) / a, gross=pnl / a))
    return pd.DataFrame(rows)


def stats(Z, half):
    x = Z.net.to_numpy(); return L.one(x, Z.td.to_numpy(), half) if len(x) > 30 else dict(n=len(x))


def read(win, look):
    a, b = WIN[win]; B, T = CF.load('NQ', win); Z = run(B, T); Z.to_parquet(os.path.join(OUT, f'{win}_trades.parquet'))
    half = str((pd.Timestamp(a) + (pd.Timestamp(b) - pd.Timestamp(a)) / 2).date()); adr_now = CF.today_adr()['NQ']['full_adr20_pts']; res = {}
    for part in ('RTH', 'Globex'):
        P = Z[Z.part == part]; F, O, C = P[P.state == 'FAST'], P[P.state == 'ORDINARY'], P[P.state == 'CALM']
        f = stats(F, half); dp, dci, dd = L.diff_boot(F.net, F.td, O.net, O.td)
        res[part] = dict(fast=f, excess=dict(diff=float(dd), p=float(dp), ci90=dci), ordinary=CF.ms(O.net, adr_now, 'NQ'), calm=CF.ms(C.net, adr_now, 'NQ'),
                         fast_usd_today=round(f.get('mean', np.nan) * adr_now * 2, 2), gross_fast=CF.ms(F.gross, adr_now, 'NQ'), exits=F.how.value_counts().to_dict(),
                         both_one_bar=float((F.how == 'BOTH_ONE_BAR').mean()), without_best10=CF.ms(np.sort(F.net.to_numpy())[:-10], adr_now, 'NQ') if len(F) > 30 else None,
                         d_pts_median_today=round(float((F.d / F.adr).median() * adr_now), 1))
    ps = [res[p]['fast'].get('p_one', 1.0) for p in ('RTH', 'Globex')]; holm = sorted(range(2), key=lambda k: ps[k]); adj = [None, None]; run_max = 0
    for rank, k in enumerate(holm):
        run_max = max(run_max, min(1.0, ps[k] * (2 - rank))); adj[k] = run_max
    for k, p in enumerate(('RTH', 'Globex')):
        r = res[p]; f = r['fast']; r['p_holm'] = adj[k]
        ok = f.get('mean', -1) > 0 and adj[k] <= 0.05 and r['excess']['diff'] > 0 and r['excess']['p'] <= 0.05 and all(v is not None and v > 0 for v in f.get('halves', [None]))
        r['verdict'] = 'PASS' if ok else 'NOT SHOWN'
    out = dict(window=win, look=look, adr_now=adr_now, trades=len(Z), results=res); L.jd(out, os.path.join(OUT, f'{win}_read.json')); return out


def show(o):
    print(f"\n== {o['window']} (look {o['look']}), {o['trades']} brackets, today's ADR20 {o['adr_now']} pts ==")
    for p, r in o['results'].items():
        f = r['fast']
        print(f"\n{p}: FAST n {f.get('n')} days {f.get('days')}  net {f.get('mean', float('nan')):+.4f} ADR20 = ${r['fast_usd_today']:+.2f}/trade today (MNQ)  p {f.get('p_one', float('nan')):.3f} Holm {r['p_holm']:.3f}"
              f"  halves {[round(h, 4) if h is not None else None for h in f.get('halves', [])]}  above zero {f.get('above_zero', float('nan')):.1%}  -> {r['verdict']}")
        print(f"   vs ORDINARY: diff {r['excess']['diff']:+.4f} (p {r['excess']['p']:.3f}); ordinary {r['ordinary']}; calm {r['calm']}")
        print(f"   gross FAST {r['gross_fast']}; exits {r['exits']}; both sides in one bar {r['both_one_bar']:.1%}; bracket half-width median today ~{r['d_pts_median_today']} pts; without best 10 {r['without_best10']}")


def selftest():
    T0 = 18 * 60
    def mk(bars_):
        o = np.array([b[0] for b in bars_]); h = np.array([b[1] for b in bars_]); l = np.array([b[2] for b in bars_]); c = np.array([b[3] for b in bars_])
        return o, h, l, c, np.full(len(o), 600), np.zeros(len(o), int)
    flat = [(100, 101, 99, 100)] * 5
    o, h, l, c, et, td = mk(flat + [(100, 111, 100, 110), (110, 125, 109, 124)] + [(124, 124, 124, 124)] * 70)   # R=10 -> d=5: buy at 105, stop 95, target 115 -> hit on bar 6
    x = bracket(o, h, l, c, et, td, 5, 10); assert x[0] == 1 and x[1] == 105 and x[3] == 'TARGET' and x[4] == 10, x
    o, h, l, c, et, td = mk(flat + [(100, 106, 94, 100)] + [(100, 100, 100, 100)] * 70); x = bracket(o, h, l, c, et, td, 5, 10); assert x[3] == 'BOTH_ONE_BAR' and x[4] == -10, x
    o, h, l, c, et, td = mk(flat + [(100, 106, 100, 106), (90, 91, 80, 85)] + [(85, 85, 85, 85)] * 70); x = bracket(o, h, l, c, et, td, 5, 10)
    assert x[3] == 'STOP' and x[2] == 90 and x[4] == -15, x                                        # gap through the stop fills at the open (cv-030)
    o, h, l, c, et, td = mk(flat + [(100, 101, 99, 100)] * 80); assert bracket(o, h, l, c, et, td, 5, 10) is None
    o, h, l, c, et, td = mk(flat + [(100, 106, 100, 104)] + [(104, 104, 104, 104)] * 70); x = bracket(o, h, l, c, et, td, 5, 10); assert x[3] == 'CLOCK' and x[4] == -1, x
    o, h, l, c, et, td = mk(flat + [(100, 101, 99, 100), (108, 109, 107, 108)] + [(108, 108, 108, 108)] * 70); x = bracket(o, h, l, c, et, td, 5, 10)
    assert x[1] == 108 and x[0] == 1, x                                                           # opens beyond the buy stop: fills at the open
    D = pd.DataFrame({'i': range(200), 'td': pd.date_range('2020-01-01', periods=200), 'et': 600, 'R': np.r_[np.full(100, 10), np.full(100, 10)], 'part': 'RTH'}); D.loc[150, 'R'] = 40
    C = classify(D); assert C.loc[150, 'state'] == 'FAST' and C.loc[149, 'state'] in ('CALM', 'ORDINARY') and np.isnan(C.loc[5, 'pct']), C.loc[148:151]
    assert C.loc[151, 'ratio'] == 1.0                                                            # the outlier does not move the next session's median
    print('selftest OK (7 cases)')


def main(stage):
    os.makedirs(OUT, exist_ok=True)
    if stage == 'selftest':
        return selftest()
    if stage == 'check':
        assert os.path.exists(os.path.join(OUT, 'check_ok.txt')), 'CHECK needs the user word, recorded in check_ok.txt'
    lk = L.log_look(dict(family=FAMILY, dataWindow=f'{WIN[stage][0]}..{WIN[stage][1]} NQ 1-min bars ({stage.upper()})', kind='EXPLORE', tests=2,
                         label=f'Row 609 {stage.upper()}: FAST-market bracket (RTH, Globex; Holm 2) vs the same bracket at ordinary moments', script='scripts/edge_plan/vol_bracket.py',
                         prereg=PREREG, claimSlug=CLAIM, ref=f'register row 609 {stage}', notes={}))
    assert lk is not None, 'look not logged: nothing is read'
    print('look', lk, flush=True); show(read(stage, lk))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'selftest')
