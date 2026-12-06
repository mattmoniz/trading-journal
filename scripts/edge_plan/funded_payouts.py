"""Row 347 addendum 4 (docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md section 14): payouts from a 50K funded account, LucidFlex against LucidPro. Planning arithmetic."""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import opening_half_hour_sealed as S  # noqa: E402
import size_on_proven as SP  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'size_on_proven'); FAMILY = 'size_on_proven_20261206'
START, LIMIT, TRAIL_END, LOCKED, SPLIT, MIN_PAY, PATHS, DAYS, BLOCK, MONTH = 50_000.0, 2_000.0, 52_100.0, 50_100.0, 0.9, 500.0, 4000, 504, 20, 21
FLEX = dict(days=5, day_min=150.0, cap=2_000.0, share=0.5, max_pay=5); PRO = dict(goal=500.0, big_day=0.4, buffer=52_100.0, cap1=2_000.0, cap2=2_500.0)


def run(X, stop, plan, cushion, flex_profit='total'):
    """X: paths x days of session dollars. Returns per path: paid to the trader by day (cumulative), number of payouts, day lost (-1), day of the first payout (-1), day moved to live (-1)."""
    n, T = X.shape; bal = np.full(n, START); best = bal.copy(); floor = np.full(n, START - LIMIT); locked = np.zeros(n, bool); on = np.ones(n, bool)
    q = np.zeros(n); cyc = np.zeros(n); big = np.zeros(n); npay = np.zeros(n, int); paid = np.zeros((n, T)); tot = np.zeros(n); lost = np.full(n, -1); first = np.full(n, -1); live = np.full(n, -1)
    for t in range(T):
        dead = on & (bal - floor < stop); lost[dead] = t; on &= ~dead                                    # strict: no room for the day's stop
        x = np.where(on, X[:, t], 0.0); bal += x; dead = on & (bal <= floor); lost[dead] = t; on &= ~dead
        best = np.where(on, np.maximum(best, bal), best); lk = on & ~locked & (best > TRAIL_END); locked |= lk; floor = np.where(locked, LOCKED, best - LIMIT)
        q += on & (x >= FLEX['day_min']); cyc += x; big = np.maximum(big, x)
        if plan == 'flex':
            prof = bal - START if flex_profit == 'total' else cyc
            amt = np.minimum(np.minimum(FLEX['cap'], FLEX['share'] * prof), bal - LOCKED - cushion); ok = on & (q >= FLEX['days']) & (cyc > 0) & (amt >= MIN_PAY)
        else:
            amt = np.minimum(np.where(npay == 0, PRO['cap1'], PRO['cap2']), bal - np.maximum(PRO['buffer'], LOCKED + cushion)); ok = on & (cyc >= PRO['goal']) & (big <= PRO['big_day'] * cyc) & (amt >= MIN_PAY)
        a = np.where(ok, amt, 0.0); bal -= a; tot += SPLIT * a; npay += ok; first[ok & (first < 0)] = t; locked |= ok; floor = np.where(locked, LOCKED, floor); q[ok] = 0; cyc[ok] = 0; big[ok] = 0
        if plan == 'flex':
            mv = ok & (npay >= FLEX['max_pay']); live[mv] = t; on &= ~mv
        paid[:, t] = tot
    return paid, npay, lost, first, live


def summ(r):
    paid, npay, lost, first, live = r; got = first >= 0
    return dict(first_within_2y=float(got.mean()), months_to_first=float(np.median(first[got] + 1) / MONTH) if got.any() else float('nan'), paid_12m=float(paid[:, 251].mean()), paid_24m=float(paid[:, -1].mean()),
                paid_24m_median=float(np.median(paid[:, -1])), payouts=float(npay.mean()), lost_12m=float(((lost >= 0) & (lost < 252)).mean()), lost_24m=float((lost >= 0).mean()), lost_before_first=float(((lost >= 0) & ~got).mean()),
                moved_live=float((live >= 0).mean()))


def paths(u, rng):
    nb = -(-DAYS // BLOCK); st = rng.integers(0, len(u) - BLOCK + 1, (PATHS, nb)); return st, (st[:, :, None] + np.arange(BLOCK)[None, None, :]).reshape(PATHS, -1)[:, :DAYS]


def selftest():
    ok = []; up = np.full((1, 30), 455.0); r = run(up, 457.0, 'flex', 1000.0)
    ok.append(('Flex, five +455 days: first payout on day 5 = half the 2,275 profit, 90% to the trader', r[3][0] == 4 and abs(r[0][0, 4] - 0.9 * 1137.5) < 1e-9))
    ok.append(('Flex stops at the fifth payout (moved to live)', r[1][0] == 5 and r[4][0] > 0 and r[0][0, -1] == r[0][0, r[4][0]]))
    r = run(up, 457.0, 'pro', 2000.0); ok.append(('Pro, all days equal: the largest day is under 40% of the gain from day 3, but the balance must clear 52,600: first payout on day 6 (52,730 -> 630 paid)', r[3][0] == 5 and abs(r[0][0, 5] - 0.9 * 630.0) < 1e-9))
    dn = np.full((1, 10), -457.0); r = run(dn, 457.0, 'pro', 2000.0); ok.append(('four stops leave 172 of room: lost at the start of day 5', r[2][0] == 4 and r[1][0] == 0))
    mix = np.array([[455.0] * 5 + [-457.0] * 10]); r = run(mix, 457.0, 'flex', 1000.0); ok.append(('Flex: after the payout the limit is 50,100; two stops later the room is gone', r[1][0] == 1 and r[2][0] == 7))
    r = run(np.array([[900.0, 100.0, 0.0, 0.0] * 10]), 457.0, 'pro', 2000.0); ok.append(('Pro: a 900 day is 90% of a 1,000 gain: no payout while the largest day is over 40%', r[3][0] == -1 or r[3][0] > 3))
    for nme, good in ok:
        print('PASS' if good else 'FAIL', nme)
    print(f'self-test {sum(bool(g) for _, g in ok)} of {len(ok)}', flush=True)


def main():
    mk = os.path.join(OUT, 'look_funded.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{SP.LO}..{SP.HI} NQ, session dollars of the saved strong-open book (bootstrap)', kind='EXPLORE', tests=0, label='row 347 addendum 4: payouts from a 50K funded account, LucidFlex against LucidPro (planning arithmetic)',
                                                 script='scripts/edge_plan/funded_payouts.py', prereg='docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md', claimSlug=FAMILY, ref=f'{FAMILY}_funded', notes='help-page rules, unconfirmed by the user; alive / half / no edge'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); D, _ = SP.days(); so = D.so.to_numpy(float); trade = D.n_so.to_numpy() > 0; mu = float(so[trade].mean()); rng = np.random.default_rng(3474); _, ix = paths(so, rng); res = {}
    print(f'{len(so)} sessions, {int(trade.sum())} trades, {mu:+.2f} a trade; {PATHS} paths of {DAYS} sessions', flush=True)
    for world, cut in (('edge as on these years', 0.0), ('half the edge', 0.5), ('no edge', 1.0)):
        base = (so - cut * mu * trade)[ix]
        for k in (1, 2):
            for plan, cushion, fp in (('flex', 1000.0, 'total'), ('flex', 2000.0, 'total'), ('flex', 3000.0, 'total'), ('flex', 2000.0, 'cycle'), ('pro', 2000.0, 'total'), ('pro', 3000.0, 'total')):
                r = summ(run(k * base, k * SP.SO_STOP, plan, cushion, fp)); key = f"{world}|{k}|{plan}|{cushion:.0f}|{fp}"; res[key] = r
                print(f"{world}, {k} MNQ, {plan} keep {cushion:,.0f}{' (Profit = gain since the last payout)' if fp == 'cycle' else ''}: first payout within 2y {100 * r['first_within_2y']:.0f}% (typically month {r['months_to_first']:.1f}); "
                      f"to the trader 12m {r['paid_12m']:,.0f}, 24m {r['paid_24m']:,.0f} (median {r['paid_24m_median']:,.0f}); payouts {r['payouts']:.1f}; lost 12m {100 * r['lost_12m']:.0f}%, 24m {100 * r['lost_24m']:.0f}% "
                      f"(before any payout {100 * r['lost_before_first']:.0f}%); moved to live {100 * r['moved_live']:.0f}%", flush=True)
    json.dump(res, open(os.path.join(OUT, 'funded_payouts.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    selftest() if (len(sys.argv) > 1 and sys.argv[1] == 'selftest') else main()
