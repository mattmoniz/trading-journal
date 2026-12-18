#!/usr/bin/env python3
"""Register row 654 (described, in-sample, 0 counted tests; prereg docs/DOUBLE_SIZE_BY_SEAT_RACE_PREREG_20261217.md, look 1738): double size on ONE seat or
time slot at a time in the 50K race (row 651's Q1 book = live config), each beside a variance-only control (the doubled seat's edge removed, FRESH 0).
Noise band split by entry time: nb_am (entry bar before 12:00), nb_pm (12:00 or later).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/double_size_by_seat_race.py run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'double_size_by_seat_race')
NOON = 150   # entry bar index from 09:30: 150 = 12:00
ARMS = ('gap', 'so', 'oob', 'brk', 'nb', 'nb_am', 'nb_pm', 'vcc')


def series():
    import prop_book_brk_stack_winners as PB
    OP, SB, NB = PB.OP, PB.SB, PB.NB
    days, sess, gap, now = OP.build(); n = len(days)
    df = pd.read_parquet(os.path.join(SB.CB_OUT, 'sessions.parquet')).reset_index(drop=True); adr_s = df.adr.to_numpy(float)
    g = NB.load('NQ'); dmap = {pd.Timestamp(x): i for i, x in enumerate(g['days'])}; O, Hh, Ll = g['open'], g['high'], g['low']; C = pd.DataFrame(g['close']).ffill(axis=1).to_numpy()
    brk, _, _ = PB.brk_trades(days, adr_s, now)
    ser = {s: np.zeros(n) for s in ('gap', 'so', 'oob', 'brk', 'nb_am', 'nb_pm', 'vcc')}; cnt = {s: 0 for s in ser}
    for i, S in enumerate(sess):
        c = OP.cands_of(S, gap.get(days[i])) + [('brk', s, e, x, u) for s, e, x, u, dn in brk[i] if dn == 1]
        d = dmap.get(days[i])
        px = (lambda b, _d=d: float(O[_d, b]) if _d is not None and 0 <= b < O.shape[1] and np.isfinite(O[_d, b]) else (float(C[_d, b - 1]) if _d is not None and 0 < b <= O.shape[1] else np.nan))
        lo = Ll[d] if d is not None else np.full(390, np.nan); hi = Hh[d] if d is not None else np.full(390, np.nan)
        kf, us, _ = PB.walk(c, 'one', px, adr_s[i], None, None, lo, hi, lambda pts, _i=i: float(SB.usd_of(pts, adr_s[_i], now)))
        for cc, f, u in zip(c, kf, us):
            if not f: continue
            k = cc[0] if cc[0] != 'nb' else ('nb_am' if cc[2] < NOON else 'nb_pm')
            ser[k][i] += u; cnt[k] += 1
    return days, ser, cnt, PB


def fresh_of(PB):
    F = dict(PB.FRESH); F['nb_am'] = F['nb_pm'] = F['nb']; return F


def race(ser, F, PB):
    tot = sum(PB.TB.cut(v, F[k]) for k, v in ser.items()); raw = sum(ser.values())
    eq = np.r_[0.0, np.cumsum(raw)]; fall20 = float(min(eq[j] - eq[max(0, j - 20):j + 1].max() for j in range(len(eq))))   # worst drop from a high inside any 20-session stretch
    return dict(race=[float(z) for z in PB.CB.run_race(tot)], mean=float(raw.mean()), worst=float(raw.min()), fall20=fall20)


def arm_keys(a):
    return ('nb_am', 'nb_pm') if a == 'nb' else (a,)


def run():
    os.makedirs(OUT, exist_ok=True)
    days, ser, cnt, PB = series(); F = fresh_of(PB)
    print(f'sessions {len(days)}; trades kept {cnt}')
    base = race(ser, F, PB); assert abs(base['race'][0] - 0.307) < 0.006 and abs(base['race'][1] - 0.688) < 0.006, f"GATE: BASE must reproduce row 651 Q1 30.7 / 68.8, got {base['race']}"
    print(f"GATE: BASE reproduces row 651 Q1 PASS\nBASE        pass {base['race'][0]:.1%} fail {base['race'][1]:.1%} | $/sess {base['mean']:+.2f} worst day {base['worst']:+.0f} worst 20-session fall {base['fall20']:+.0f}")
    out = dict(base=base, arms={})
    for a in ARMS:
        K = arm_keys(a); s2 = {k: (v * 2 if k in K else v) for k, v in ser.items()}
        r = race(s2, F, PB); Fv = {k: (0.0 if k in K else F[k]) for k in F}; v = race(s2, Fv, PB)
        dp, df_ = r['race'][0] - base['race'][0], r['race'][1] - base['race'][1]; edge = r['race'][0] - v['race'][0]
        worth = dp >= 0.01 and df_ <= 0 and edge >= 0.01
        seat_mean = float(sum(ser[k] for k in K).sum() / max(1, sum(cnt[k] for k in K)))
        out['arms'][a] = dict(r=r, variance_only=v, d_pass=dp, d_fail=df_, edge_over_variance=edge, worth=bool(worth), usd_per_trade=seat_mean, trades=int(sum(cnt[k] for k in K)))
        print(f"2x {a:6s} ({out['arms'][a]['trades']:4d} trades, ${seat_mean:+6.1f}/trade) pass {r['race'][0]:.1%} ({dp:+.1%}) fail {r['race'][1]:.1%} ({df_:+.1%}) | "
              f"variance-only pass {v['race'][0]:.1%} -> edge {edge:+.1%} | worst day {r['worst']:+.0f} fall20 {r['fall20']:+.0f} -> {'WORTH OFFERING' if worth else '-'}")
    json.dump(out, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps({a: out['arms'][a]['worth'] for a in ARMS}))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: print(__doc__)
