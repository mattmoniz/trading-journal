"""Row 347 addendum 4 (docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md section 14): payouts from a funded account, LucidFlex against LucidPro, 50K / 100K / 150K. Planning arithmetic."""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import opening_half_hour_sealed as S  # noqa: E402
import size_on_proven as SP  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'size_on_proven'); FAMILY = 'size_on_proven_20261206'; SPLIT, MIN_PAY, PATHS, DAYS, BLOCK, MONTH, FLEX_DAYS, FLEX_SHARE, FLEX_MAX, PRO_BIG = 0.9, 500.0, 4000, 504, 20, 21, 5, 0.5, 5, 0.4
SIZES = {'50K': dict(start=50_000.0, limit=2_000.0, day_min=150.0, flex_cap=2_000.0, goal=500.0, cap1=2_000.0, cap2=2_500.0, eval_pass=(0.56, 0.42)),       # Lucid help pages 2026-12-06, unconfirmed by the user
         '100K': dict(start=100_000.0, limit=3_000.0, day_min=200.0, flex_cap=2_500.0, goal=750.0, cap1=2_500.0, cap2=3_000.0, eval_pass=(0.59, 0.49)),
         '150K': dict(start=150_000.0, limit=4_500.0, day_min=250.0, flex_cap=3_000.0, goal=1_000.0, cap1=3_000.0, cap2=3_500.0, eval_pass=(0.77, 0.70))}     # eval_pass: section 10 (plain, strict)


def run(X, stop, size, plan, cushion, flex_profit='total', strict=True):
    """X: paths x days of session dollars. Per path: dollars paid to the trader by day (cumulative), payouts, day lost (-1), day of the first payout (-1), day moved to live (-1)."""
    P = SIZES[size]; start, limit = P['start'], P['limit']; trail_end, lock_at = start + limit + 100.0, start + 100.0
    n, T = X.shape; bal = np.full(n, start); best = bal.copy(); floor = np.full(n, start - limit); locked = np.zeros(n, bool); on = np.ones(n, bool)
    q = np.zeros(n); cyc = np.zeros(n); big = np.zeros(n); npay = np.zeros(n, int); paid = np.zeros((n, T)); tot = np.zeros(n); lost = np.full(n, -1); first = np.full(n, -1); live = np.full(n, -1)
    for t in range(T):
        if strict:
            dead = on & (bal - floor < stop); lost[dead] = t; on &= ~dead                               # no room for the day's stop
        x = np.where(on, X[:, t], 0.0); bal += x; dead = on & (bal <= floor); lost[dead] = t; on &= ~dead
        best = np.where(on, np.maximum(best, bal), best); lk = on & ~locked & (best > trail_end); locked |= lk; floor = np.where(locked, lock_at, best - limit)
        q += on & (x >= P['day_min']); cyc += x; big = np.maximum(big, x)
        if plan == 'flex':
            prof = bal - start if flex_profit == 'total' else cyc
            amt = np.minimum(np.minimum(P['flex_cap'], FLEX_SHARE * prof), bal - lock_at - cushion); ok = on & (q >= FLEX_DAYS) & (cyc > 0) & (amt >= MIN_PAY)
        else:
            amt = np.minimum(np.where(npay == 0, P['cap1'], P['cap2']), bal - np.maximum(trail_end, lock_at + cushion)); ok = on & (cyc >= P['goal']) & (big <= PRO_BIG * cyc) & (amt >= MIN_PAY)
        a = np.where(ok, amt, 0.0); bal -= a; tot += SPLIT * a; npay += ok; first[ok & (first < 0)] = t; locked |= ok; floor = np.where(locked, lock_at, floor); q[ok] = 0; cyc[ok] = 0; big[ok] = 0
        if plan == 'flex':
            mv = ok & (npay >= FLEX_MAX); live[mv] = t; on &= ~mv
        paid[:, t] = tot
    return paid, npay, lost, first, live


def summ(r):
    paid, npay, lost, first, live = r; got = first >= 0
    return dict(first_within_2y=float(got.mean()), months_to_first=float(np.median(first[got] + 1) / MONTH) if got.any() else float('nan'), paid_12m=float(paid[:, 251].mean()), paid_24m=float(paid[:, -1].mean()),
                paid_24m_median=float(np.median(paid[:, -1])), paid_24m_if_paid=float(paid[got, -1].mean()) if got.any() else 0.0, payouts=float(npay.mean()), lost_12m=float(((lost >= 0) & (lost < 252)).mean()), lost_24m=float((lost >= 0).mean()),
                lost_before_first=float(((lost >= 0) & ~got).mean()), moved_live=float((live >= 0).mean()))


def paths(u, rng):
    nb = -(-DAYS // BLOCK); st = rng.integers(0, len(u) - BLOCK + 1, (PATHS, nb)); return st, (st[:, :, None] + np.arange(BLOCK)[None, None, :]).reshape(PATHS, -1)[:, :DAYS]


def selftest():
    ok = []; up = np.full((1, 30), 455.0); r = run(up, 457.0, '50K', 'flex', 1000.0)
    ok.append(('Flex 50K, five +455 days: first payout on day 5 = half the 2,275 profit, 90% to the trader', r[3][0] == 4 and abs(r[0][0, 4] - 0.9 * 1137.5) < 1e-9))
    ok.append(('Flex stops at the fifth payout (moved to live)', r[1][0] == 5 and r[4][0] > 0 and r[0][0, -1] == r[0][0, r[4][0]]))
    r = run(up, 457.0, '50K', 'pro', 2000.0); ok.append(('Pro 50K, equal days: the balance must clear 52,600: first payout on day 6 (52,730 -> 630 paid)', r[3][0] == 5 and abs(r[0][0, 5] - 0.9 * 630.0) < 1e-9))
    dn = np.full((1, 10), -457.0); r = run(dn, 457.0, '50K', 'pro', 2000.0); ok.append(('strict: four stops leave 172 of room: lost at the start of day 5', r[2][0] == 4 and r[1][0] == 0))
    r = run(dn, 457.0, '50K', 'pro', 2000.0, strict=False); ok.append(('plain: lost at the fifth stop (47,715 is under 48,000)', r[2][0] == 4))
    r = run(dn, 457.0, '150K', 'pro', 4500.0, strict=False); ok.append(('150K plain: 4,500 of room lasts nine stops, lost on the tenth', r[2][0] == 9))
    mix = np.array([[455.0] * 5 + [-457.0] * 10]); r = run(mix, 457.0, '50K', 'flex', 1000.0); ok.append(('Flex: after the payout the limit is 50,100; two stops later the room is gone', r[1][0] == 1 and r[2][0] == 7))
    r = run(np.array([[900.0, 100.0, 0.0, 0.0] * 10]), 457.0, '50K', 'pro', 2000.0); ok.append(('Pro: no payout while the largest day is over 40% of the gain', r[3][0] == -1 or r[3][0] > 3))
    r = run(np.full((1, 30), 455.0), 457.0, '150K', 'pro', 4500.0); ok.append(('Pro 150K: buffer 154,600, first payout when 500 clears it (day 12: 155,460 -> 860)', r[3][0] == 11 and abs(r[0][0, 11] - 0.9 * 860.0) < 1e-9))
    for nme, good in ok:
        print('PASS' if good else 'FAIL', nme)
    print(f'self-test {sum(bool(g) for _, g in ok)} of {len(ok)}', flush=True)


def main():
    mk = os.path.join(OUT, 'look_funded.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{SP.LO}..{SP.HI} NQ, session dollars of the saved strong-open book (bootstrap)', kind='EXPLORE', tests=0, label='row 347 addendum 4: payouts from a funded account, LucidFlex against LucidPro (planning arithmetic)',
                                                 script='scripts/edge_plan/funded_payouts.py', prereg='docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md', claimSlug=FAMILY, ref=f'{FAMILY}_funded', notes='help-page rules, unconfirmed by the user; alive / half / no edge'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); D, _ = SP.days(); so = D.so.to_numpy(float); trade = D.n_so.to_numpy() > 0; mu = float(so[trade].mean()); rng = np.random.default_rng(3474); _, ix = paths(so, rng); res = {}
    print(f'{len(so)} sessions, {int(trade.sum())} trades, {mu:+.2f} a trade; {PATHS} paths of {DAYS} sessions', flush=True)
    for world, cut in (('edge as on these years', 0.0), ('half the edge', 0.5), ('no edge', 1.0)):
        base = (so - cut * mu * trade)[ix]
        for k in (1, 2):
            for size, P in SIZES.items():
                never = {s: summ(run(k * base, k * SP.SO_STOP, size, 'flex', 1e12, strict=s)) for s in (False, True)}; res[f'{world}|{k}|{size}|never'] = never
                if k == 1:
                    print(f"{world}, {size}, 1 MNQ, no payout ever requested: account lost within 12m {100 * never[False]['lost_12m']:.0f}% (strict {100 * never[True]['lost_12m']:.0f}%), 24m {100 * never[False]['lost_24m']:.0f}% ({100 * never[True]['lost_24m']:.0f}%)")
                for plan, mult, fp in (('flex', 0.5, 'total'), ('flex', 1.0, 'total'), ('flex', 1.5, 'total'), ('flex', 1.0, 'cycle'), ('pro', 1.0, 'total'), ('pro', 1.5, 'total')):
                    r = {s: summ(run(k * base, k * SP.SO_STOP, size, plan, mult * P['limit'], fp, strict=s)) for s in (False, True)}; res[f'{world}|{k}|{size}|{plan}|{mult}|{fp}'] = r; a, b = r[False], r[True]
                    if k == 1 or world == 'edge as on these years':
                        print(f"{world}, {size}, {k} MNQ, {plan} keep {mult * P['limit']:,.0f}{' (cycle profit)' if fp == 'cycle' else ''}: first payout {100 * a['first_within_2y']:.0f}% ({100 * b['first_within_2y']:.0f}%), month {a['months_to_first']:.1f}; "
                              f"to the trader 12m {a['paid_12m']:,.0f} ({b['paid_12m']:,.0f}), 24m {a['paid_24m']:,.0f} ({b['paid_24m']:,.0f}), if paid at all {a['paid_24m_if_paid']:,.0f}; payouts {a['payouts']:.1f}; "
                              f"lost 24m {100 * a['lost_24m']:.0f}% ({100 * b['lost_24m']:.0f}%); live {100 * a['moved_live']:.0f}%; x evaluation pass = {P['eval_pass'][0] * a['paid_24m']:,.0f} ({P['eval_pass'][1] * b['paid_24m']:,.0f})", flush=True)
    json.dump(res, open(os.path.join(OUT, 'funded_payouts.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    selftest() if (len(sys.argv) > 1 and sys.argv[1] == 'selftest') else main()
