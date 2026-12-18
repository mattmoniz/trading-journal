#!/usr/bin/env python3
"""Register row 650 (described, in-sample, 0 counted tests): the user 2026-12-17 'what if we don't stack if the first trade is very negative?'. Row 579's five-seat
book in the 50K race (FRESH haircuts), with a third stacking rule: a same-side entry may stack onto another seat's open MNQ position UNLESS that position is
losing more than thr x the session's ADR20 at the new entry bar's open (opposite side always skipped, one account nets). B (one position, live) and C (always
stack) are recomputed in the same pass (hr-041). thr in {0 (any loss blocks), 0.05, 0.10, 0.20}. Reading (frozen before the run): a variant HELPS if its pass
share is >= B's + 2.0 points AND its fail share is not above B's, and the neighbouring thresholds point the same way; otherwise the live one-position rule stays.
Prices: row 579's own sessions (one_position_rule_book.build) + noise_band_momentum.load('NQ') minute arrays from 09:30; entry = open of the entry bar.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/stack_unless_losing_book.py run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import one_position_rule_book as OP  # noqa: E402
SB, TB, NB = OP.SB, OP.TB, OP.NB
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'stack_unless_losing_book'); THRS = (0.0, 0.05, 0.10, 0.20)


def walk_cond(cands, thr, open_px, adr):
    """'same' walk (row 579) plus: a SAME-side holder blocks the new entry when its open result at the new entry bar's open is <= -thr x adr (points)."""
    idx = sorted(range(len(cands)), key=lambda i: (cands[i][2], OP.ORDER.index(cands[i][0])))
    kept = [False] * len(cands); live = []
    for i in idx:
        s, side, e, x, _ = cands[i]; blk = False
        for h in live:
            if h[0] == s or not OP.held(h[0], h[2], h[3], e): continue
            if h[1] == -side: blk = True; break
            pnl = h[1] * (open_px(e) - open_px(h[2]))
            if np.isfinite(pnl) and pnl <= -thr * adr: blk = True; break
        if not blk: kept[i] = True; live.append(cands[i])
    return kept


def run():
    os.makedirs(OUT, exist_ok=True)
    days, sess, gap, now = OP.build(); n = len(days); seats = TB.SEATS
    df = pd.read_parquet(os.path.join(SB.CB_OUT, 'sessions.parquet')).reset_index(drop=True); adr_s = df.adr.to_numpy(float)
    g = NB.load('NQ'); dmap = {pd.Timestamp(x): i for i, x in enumerate(g['days'])}; O, C = g['open'], pd.DataFrame(g['close']).ffill(axis=1).to_numpy()
    half = days < pd.Timestamp('2021-01-01'); books = {}; stack_n = {}
    rules = [('B LIVE one MNQ position', 'one', None), ('C always stack same side', 'same', None)] + [(f'D stack unless losing > {t:.2f} ADR', 'cond', t) for t in THRS]
    for lab, mode, thr in rules:
        ser = {k: np.zeros(n) for k in seats}; cnt = {k: 0 for k in seats}; stacked = 0
        for i, S in enumerate(sess):
            c = OP.cands_of(S, gap.get(days[i])); d = dmap.get(days[i])
            px = (lambda b, _d=d: float(O[_d, b]) if _d is not None and b < O.shape[1] and np.isfinite(O[_d, b]) else (float(C[_d, b - 1]) if _d is not None and b > 0 else np.nan))
            kf = walk_cond(c, thr, px, adr_s[i]) if mode == 'cond' else OP.walk(c, mode)
            for k, v in OP.seat_sums(c, kf, seats).items(): ser[k][i] = v
            for cc, f in zip(c, kf):
                if not f: cnt[cc[0]] += 1
            stacked += sum(1 for a, fa in zip(c, kf) if fa and any(fb and b[0] != a[0] and b[1] == a[1] and OP.held(b[0], b[2], b[3], a[2]) and (b[2], OP.ORDER.index(b[0])) < (a[2], OP.ORDER.index(a[0])) for b, fb in zip(c, kf)))
        r = OP.race(ser); tot = sum(ser.values()); r.update(skipped=cnt, stacked_entries=stacked, halves=[float(tot[half].mean()), float(tot[~half].mean())]); books[lab] = r
    b = books['B LIVE one MNQ position']
    for k, r in books.items():
        print(f"{k:38s} $/sess {r['mean']:+7.2f} [{r['halves'][0]:+.2f} / {r['halves'][1]:+.2f}] sd {r['sd']:5.0f} fall {r['fall']:7.0f} | FRESH pass/fail {r['race_fresh'][0]:.1%}/{r['race_fresh'][1]:.1%} "
              f"(vs B {r['race_fresh'][0] - b['race_fresh'][0]:+.1%} / {r['race_fresh'][1] - b['race_fresh'][1]:+.1%}) | stacked {r['stacked_entries']} skipped {sum(r['skipped'].values())}")
    helps = {k: bool(r['race_fresh'][0] - b['race_fresh'][0] >= 0.02 and r['race_fresh'][1] <= b['race_fresh'][1]) for k, r in books.items() if k.startswith('D')}
    print('HELPS (pass >= B + 2 pts and fail not above B):', helps)
    json.dump(dict(now=now, sessions=n, books=books, helps=helps), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    px = lambda b: {29: 100.0, 30: 100.0, 60: 80.0, 90: 130.0}.get(b, np.nan)  # noqa: E731
    so = ('so', 1, 29, 120, 0.0)
    chk('losing 20 pts with thr 0.01 x adr 1000 (10 pts): stack blocked', walk_cond([so, ('nb', 1, 60, 200, 0.0)], 0.01, px, 1000) == [True, False])
    chk('losing 20 pts with thr 0.05 x 1000 (50 pts): stack allowed', walk_cond([so, ('nb', 1, 60, 200, 0.0)], 0.05, px, 1000) == [True, True])
    chk('winning: stack allowed at thr 0', walk_cond([so, ('nb', 1, 90, 200, 0.0)], 0.0, px, 1000) == [True, True])
    chk('opposite side always blocked', walk_cond([so, ('nb', -1, 90, 200, 0.0)], 0.2, px, 1000) == [True, False])
    chk('flat (0) at thr 0 blocks (<= -0)', walk_cond([so, ('nb', 1, 30, 200, 0.0)], 0.0, px, 1000) == [True, False])
    chk('no holder: kept', walk_cond([('nb', 1, 60, 200, 0.0)], 0.0, px, 1000) == [True])
    print(f'{sum(ok)}/{len(ok)} checks passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
