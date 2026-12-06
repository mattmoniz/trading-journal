"""Row 347 addendum 3 (docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md section 13): paying yourself from the two proven trades. Planning arithmetic."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import opening_half_hour_sealed as S  # noqa: E402
import size_on_proven as SP  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'size_on_proven'); FAMILY = 'size_on_proven_20261206'; SHARES, SHUF = (0.0, 0.5, 1.0), 2000


def calendar(x, ends, share):
    """At each month end pay `share` of the gain over the highest earlier month-end total. lowest = the account's lowest point against the starting stake."""
    eq = np.cumsum(x); mark = out = low = 0.0; high = []; pays = []; j0 = 0
    for j in ends:
        low = min(low, float((eq[j0:j + 1] - out).min())); new = eq[j] > mark; p = share * (eq[j] - mark) if new else 0.0; mark = max(mark, eq[j]); out += p; low = min(low, float(eq[j] - out)); high.append(new); pays.append(p); j0 = j + 1
    gap = run = 0
    for h in high:
        run = 0 if h else run + 1; gap = max(gap, run)
    pp = [p for p in pays if p > 0]
    return dict(months=len(ends), pay_months=int(sum(high)), longest_gap=int(gap), paid=float(out), left=float(eq[-1] - out), lowest=float(low), pay_median=float(np.median(pp)) if pp else 0.0, pay_month_all=float(out / len(ends)))


def main():
    mk = os.path.join(OUT, 'look_payout.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{SP.LO}..{SP.HI} NQ, session dollars of the two saved books in order', kind='EXPLORE', tests=0, label='row 347 addendum 3: paying yourself from the two trades (planning arithmetic, no significance claim)',
                                                 script='scripts/edge_plan/payout_calendar.py', prereg='docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md', claimSlug=FAMILY, ref=f'{FAMILY}_payout', notes='month-end payouts over the high-water mark; real order and shuffled sessions'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); D, _ = SP.days(); m = D.index.to_period('M').asi8; ends = np.flatnonzero(np.r_[m[1:] != m[:-1], True]); rng = np.random.default_rng(3473); res = {}
    books = {'break and run': D.br.to_numpy(float), 'strong open': D.so.to_numpy(float), 'both': (D.br + D.so).to_numpy(float)}; print(f'{len(D)} sessions, {len(ends)} months', flush=True)
    for name, x in books.items():
        real = {f'{s:g}': calendar(x, ends, s) for s in SHARES}; sh = {f'{s:g}': [] for s in SHARES}
        for _ in range(SHUF):
            p = rng.permutation(x)
            for s in SHARES:
                sh[f'{s:g}'].append(calendar(p, ends, s))
        q = lambda key, s: [float(np.quantile([r[key] for r in sh[s]], v)) for v in (0.05, 0.5, 0.95)]  # noqa: E731
        res[name] = dict(total=float(x.sum()), real=real, shuffled={s: {k: q(k, s) for k in ('pay_months', 'longest_gap', 'lowest', 'pay_median')} for s in sh})
        r0 = real['0']; z = res[name]['shuffled']
        print(f"{name}: made {x.sum():,.0f} in all. Months ending at a new high: {r0['pay_months']} of {r0['months']} ({100 * r0['pay_months'] / r0['months']:.0f}%); longest run with no new high {r0['longest_gap']} months. "
              f"Shuffled order: paying months {z['0']['pay_months'][1]:.0f} ({z['0']['pay_months'][0]:.0f} to {z['0']['pay_months'][2]:.0f}), longest gap {z['0']['longest_gap'][1]:.0f} months ({z['0']['longest_gap'][0]:.0f} to {z['0']['longest_gap'][2]:.0f})")
        for s in ('0', '0.5', '1'):
            r = real[s]; print(f"   pay out {float(s):.0%} of new highs: paid {r['paid']:,.0f} (a paying month {r['pay_median']:,.0f}; a month over all months {r['pay_month_all']:,.0f}), left in the account {r['left']:,.0f}, "
                               f"lowest point against the starting stake {r['lowest']:,.0f}; shuffled lowest {z[s]['lowest'][1]:,.0f} ({z[s]['lowest'][0]:,.0f} to {z[s]['lowest'][2]:,.0f})")
    json.dump(res, open(os.path.join(OUT, 'payout.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
