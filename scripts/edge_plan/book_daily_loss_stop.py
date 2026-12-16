#!/usr/bin/env python3
"""Row 580 (docs/BOOK_DAILY_LOSS_STOP_PREREG_20261215.md): a whole-book realized daily loss stop in the 50K race, under the live one-MNQ-position rule.
Described, in-sample, 0 counted tests. Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/book_daily_loss_stop.py"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import one_position_rule_book as OP  # noqa: E402  (row 579: build, walk(cap=), cands_of, seat_sums, race)
import trimmed_book as TB  # noqa: E402
LOOK = 1552; OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'book_daily_loss_stop'); KS = (0.5, 1.0, 1.5); LIVE_CAP = 1000.0


def book(days, sess, gap, cap):
    n = len(days); seats = TB.SEATS; ser = {k: np.zeros(n) for k in seats}; bite = np.zeros(n, bool); sk_win = sk_loss = 0.0; sk_n = 0
    for i, S in enumerate(sess):
        c = OP.cands_of(S, gap.get(days[i])); kf = OP.walk(c, 'one', (), cap); k0 = OP.walk(c, 'one')
        for k, v in OP.seat_sums(c, kf, seats).items(): ser[k][i] = v
        lost = [cc for cc, a, b in zip(c, k0, kf) if a and not b]   # kept without the cap, skipped with it
        if lost: bite[i] = True; sk_n += len(lost); sk_win += sum(x[4] for x in lost if x[4] > 0); sk_loss += sum(x[4] for x in lost if x[4] <= 0)
    r = OP.race(ser); r.update(bite_sessions=int(bite.sum()), skipped_trades=sk_n, skipped_winners_usd=float(sk_win), skipped_losers_usd=float(sk_loss)); return r, bite


def main():
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    days, sess, gap, now = OP.build()
    r579 = json.load(open(os.path.join(OP.OUT, 'result.json')))['books']['B LIVE one MNQ position']
    base, _ = book(days, sess, gap, None); ok = np.allclose(base['race_fresh'], r579['race_fresh']) and abs(base['mean'] - r579['mean']) < 1e-6
    print('GATE no cap == row 579 book B:', 'PASS' if ok else 'FAIL', base['race_fresh'], r579['race_fresh']); assert ok
    sd = float(base['sd']); rows = {'none': base}; bites = {}
    for k in KS: rows[f'{k} sd (${k * sd:,.0f})'], bites[k] = book(days, sess, gap, k * sd)
    rows[f'live ${LIVE_CAP:,.0f}'], bites['live'] = book(days, sess, gap, LIVE_CAP)
    for nm, r in rows.items():
        print(f"{nm:18s} $/sess {r['mean']:+7.2f} sd {r['sd']:4.0f} fall {r['fall']:7.0f} | FRESH {r['fresh_mean']:+6.2f} pass/fail {r['race_fresh'][0]:.1%}/{r['race_fresh'][1]:.1%}"
              f" | bites {r['bite_sessions']:4d} sessions, skipped {r['skipped_trades']:4d} trades (winners {r['skipped_winners_usd']:+,.0f} losers {r['skipped_losers_usd']:+,.0f})")
    helps = {nm: r for nm, r in rows.items() if nm != 'none' and r['race_fresh'][0] >= base['race_fresh'][0] and base['race_fresh'][1] - r['race_fresh'][1] >= 0.02}
    best = max(helps, key=lambda n: base['race_fresh'][1] - helps[n]['race_fresh'][1]) if helps else None
    print('READING:', f'HELPS: {best} (pass {helps[best]["race_fresh"][0]:.1%} fail {helps[best]["race_fresh"][1]:.1%}); neighbours above' if best else 'no cap lowers fail by 2 points without losing pass share')
    try:
        import zn_auction_concession as ZN  # noqa: E402
        v = ZN.iv_close('VXN'); vx = pd.Series(np.asarray(v.reindex(days - pd.Timedelta(days=1), method='ffill'), float), index=days)
        t = pd.qcut(vx.rank(method='first'), 3, labels=['low', 'mid', 'high']); ctx = {f'{k}': {str(q): float(b[(t == q).to_numpy()].mean()) for q in ['low', 'mid', 'high']} for k, b in bites.items()}
    except Exception as ex:  # noqa: BLE001
        ctx = dict(error=str(ex)[:200])
    print('bite share by prior VXN tercile:', ctx)
    json.dump(dict(look=LOOK, sd=sd, rows=rows, helps=list(helps), best=best, bite_by_vxn=ctx), open(rp, 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
