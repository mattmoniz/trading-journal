"""Row 347 addendum (docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md section 11): the anatomy of the break book's drawdowns, NQ 2016-11-18..2025-05-16, one MNQ."""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import size_on_proven as SP  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'size_on_proven'); FAMILY = 'size_on_proven_20261206'; N_SHUF = 10000


def episodes(x, idx):
    """Every stretch below the running high: (depth, first session under, session of the low, session back at a new high or None, sessions to the low, sessions under)."""
    eq = np.cumsum(x); peak = np.maximum.accumulate(np.maximum(eq, 0.0)); under = peak - eq; out = []; start = None
    for t in range(len(x)):
        if under[t] > 0 and start is None:
            start = t
        if under[t] == 0 and start is not None:
            seg = under[start:t]; k = start + int(np.argmax(seg)); out.append((float(seg.max()), idx[start], idx[k], idx[t], k - start + 1, t - start)); start = None
    if start is not None:
        seg = under[start:]; k = start + int(np.argmax(seg)); out.append((float(seg.max()), idx[start], idx[k], None, k - start + 1, len(x) - start))
    return under, sorted(out, key=lambda r: -r[0])


def deepest_many(X):
    eq = np.cumsum(X, axis=1); peak = np.maximum.accumulate(np.maximum(eq, 0.0), axis=1); return (peak - eq).max(axis=1)


def blocks(x, k):
    n = len(x) // k; s = x[:n * k].reshape(n, k).sum(axis=1); a, b = s[:-1], s[1:]
    return dict(corr=float(np.corrcoef(a, b)[0, 1]), after_losing=[int((a < 0).sum()), float(b[a < 0].mean())], after_winning=[int((a >= 0).sum()), float(b[a >= 0].mean())])


def main():
    mk = os.path.join(OUT, 'look_anatomy.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-11-18..2025-05-16 NQ, the saved break book and strong-open book (P&L a session)', kind='EXPLORE', tests=1,
                                                 label='row 347 addendum: the anatomy of the break book drawdown; one comparison (deepest drawdown against 10,000 shuffles of whole sessions)',
                                                 script='scripts/edge_plan/drawdown_anatomy.py', prereg='docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md', claimSlug=FAMILY, ref=f'{FAMILY}_anatomy', notes='described; no pause rule tested'))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    D, info = SP.days(); idx = [str(d)[:10] for d in D.index]; res = {}
    for name, x in (('break', D.br.to_numpy(float)), ('strong open', D.so.to_numpy(float)), ('both', (D.br + D.so).to_numpy(float))):
        under, ep = episodes(x, idx); r = dict(usd_session=float(x.mean()), usd_year=float(252 * x.mean()), deepest=ep[0][0], house_deepest=float(SP.deepest(x)), top5=ep[:5],
                                              share_under={str(v): float((under > v).mean()) for v in (2000, 3500, 7000)}, sessions=len(x), longest_under=max(e[5] for e in ep))
        print(f"{name}: {r['usd_session']:+.1f} a session, {r['usd_year']:,.0f} a year; deepest {r['deepest']:,.0f} (house {r['house_deepest']:,.0f}); longest stretch under the high {r['longest_under']} sessions; "
              f"share of sessions more than 2,000 / 3,500 / 7,000 under: " + ' / '.join(f"{100 * r['share_under'][k]:.0f}%" for k in ('2000', '3500', '7000')))
        for e in ep[:5]:
            print(f"   {e[0]:>7,.0f}  from {e[1]}  low {e[2]}  new high {e[3]}  ({e[4]} sessions down, {e[5]} under)")
        if name == 'break':
            rng = np.random.default_rng(347); deep = np.concatenate([deepest_many(np.stack([rng.permutation(x) for _ in range(500)])) for _ in range(N_SHUF // 500)])
            r['shuffle'] = dict(p_deeper=float((deep >= r['deepest']).mean()), median=float(np.median(deep)), p5=float(np.percentile(deep, 5)), p95=float(np.percentile(deep, 95)))
            print(f"   shuffled order ({N_SHUF}): deepest drawdown median {r['shuffle']['median']:,.0f}, 5th to 95th {r['shuffle']['p5']:,.0f} to {r['shuffle']['p95']:,.0f}; share at least as deep as the real {r['deepest']:,.0f}: {100 * r['shuffle']['p_deeper']:.1f}%")
            prev = np.concatenate([[0.0], under[:-1]]); r['start_under'] = {}
            for v in (3500, 7000):
                a, b = x[prev > v], x[prev <= v]; r['start_under'][str(v)] = dict(n=int(len(a)), usd=float(a.mean()), se=float(a.std() / np.sqrt(len(a))), others_n=int(len(b)), others_usd=float(b.mean()))
                print(f"   sessions that START more than {v:,} under the high: {len(a)} sessions, {a.mean():+.1f} a session (se {a.std() / np.sqrt(len(a)):.1f}); all others {len(b)}, {b.mean():+.1f}")
            for k in (20, 60):
                r[f'blocks_{k}'] = blocks(x, k); q = r[f'blocks_{k}']
                print(f"   last {k} sessions against the next {k}: link {q['corr']:+.2f}; after a losing {k} ({q['after_losing'][0]}): next {q['after_losing'][1]:+,.0f}; after a winning {k} ({q['after_winning'][0]}): next {q['after_winning'][1]:+,.0f}")
        res[name] = r
    json.dump(res, open(os.path.join(OUT, 'anatomy.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
