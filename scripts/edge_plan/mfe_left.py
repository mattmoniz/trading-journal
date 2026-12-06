"""Row 349 addendum (docs/TARGET_RATIO_SWEEP_PREREG_20261206.md section 11): what is left after the target is taken, on the two proven trades. A description."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import opening_half_hour_sealed as S  # noqa: E402
import target_extender as TE  # noqa: E402
import target_ratio_sweep as TR  # noqa: E402
import roster_priority as RP  # noqa: E402
import level_target as LT  # noqa: E402              br_table(), so_table(): the two books as (a, e, side, entry, stop, dist, tgt)

OUT = TR.OUT; FAMILY = TR.FAMILY; CLAIM = 'mfe_left_after_target_20261206'; U = 2 * RP.ADR_NOW


def walk_ix(o, h, l, c, a, e, side, stop, target):
    """TR.walk with the exit bar returned as well (checked against TR.walk on every trade)."""
    up = side == 1
    for j in range(a, e + 1):
        if (l[j] <= stop) if up else (h[j] >= stop):
            return (min(stop, o[j]) if up else max(stop, o[j])), -1, j
        if (h[j] >= target) if up else (l[j] <= target):
            return (max(target, o[j]) if up else min(target, o[j])), 1, j
    return c[e], 0, e


def rows_for(B, T):
    o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); kk = B.contract.to_numpy(); sm = (B.clock.to_numpy() - 1) % 1440; td = pd.to_datetime(B.trade_date).to_numpy()
    cash = np.flatnonzero((sm >= 570) & (sm < 960)); first = {}; last = {}
    for i in cash:
        first.setdefault(td[i], i); last[td[i]] = i
    out = []; par = 0
    for r in T.itertuples():
        px, cd, j = walk_ix(o, h, l, c, r.a, r.e, r.side, r.stop, r.tgt); p2, c2 = TR.walk(o, h, l, c, r.a, r.e, r.side, r.stop, r.tgt); par += int(px == p2 and cd == c2 and abs(r.side * (px - r.entry) - r.gross) < 1e-9)
        if cd != 1:
            continue
        d = np.datetime64(r.day); i0, i1 = first[d], last[d]; s = r.side; same = bool((kk[i0:i1 + 1] == kk[r.a]).all()) and i1 >= r.e
        best = lambda a, b: max(0.0, float((h[a:b + 1].max() - px) if s == 1 else (px - l[a:b + 1].min())))  # noqa: E731
        back = lambda a, b: bool(a <= b and ((l[a:b + 1].min() <= r.entry) if s == 1 else (h[a:b + 1].max() >= r.entry)))  # noqa: E731
        hold = s * ((TR.walk(o, h, l, c, j + 1, r.e, s, r.stop, None)[0] if j < r.e else c[r.e]) - px); k = U / r.adr; row = dict(day=r.day, gain=s * (px - r.entry) * k, left_own=best(j, r.e) * k, close_own=s * (c[r.e] - px) * k,
                                                                                                                         hold_stop=hold * k, back_own=back(j + 1, r.e), mins=int(j - r.a + 1), dist=r.dist * k)
        if same:
            H, L = float(h[i0:i1 + 1].max()), float(l[i0:i1 + 1].min()); R = H - L; ld = best(j, i1); g = s * (px - r.entry)
            row.update(left_day=ld * k, close_day=s * (c[i1] - px) * k, back_day=back(j + 1, i1), rng=R * k, pos=float((px - L) / R if s == 1 else (H - px) / R), gain_rng=g / R, left_rng=ld / R, captured=g / (g + ld) if g + ld > 0 else np.nan)
        out.append(row)
    return pd.DataFrame(out), par / len(T)


def summ(W):
    q = lambda x: [float(v) for v in np.nanquantile(np.asarray(x, float), (0.25, 0.5, 0.75))] + [float(np.nanmean(np.asarray(x, float)))]  # noqa: E731   quartiles + mean
    return dict(n=int(len(W)), gain=q(W.gain), left_own=q(W.left_own), left_day=q(W.left_day), left_own_x=q(W.left_own / W.gain), left_day_x=q(W.left_day / W.gain),
                more_half=float((W.left_own >= 0.5 * W.gain).mean()), more_full=float((W.left_own >= W.gain).mean()), day_more_full=float((W.left_day >= W.gain).mean()), none_left=float((W.left_own <= 0.05 * W.gain).mean()),
                close_own=q(W.close_own), close_own_up=float((W.close_own > 0).mean()), close_day=q(W.close_day), close_day_up=float((W.close_day > 0).mean()), hold_stop=q(W.hold_stop), back_own=float(W.back_own.mean()), back_day=float(W.back_day.mean()),
                rng=q(W.rng), pos=q(W.pos), gain_rng=q(W.gain_rng), left_rng=q(W.left_rng), captured=q(W.captured), mins=q(W.mins), with_day=int(W.left_day.notna().sum()))


def show(tag, R):
    f = lambda v: f"{v[1]:,.0f} (quartiles {v[0]:,.0f} / {v[2]:,.0f}; mean {v[3]:,.0f})"  # noqa: E731
    p = lambda v: f"{100 * v[1]:.0f}% ({100 * v[0]:.0f}% / {100 * v[2]:.0f}%)"  # noqa: E731
    print(f"{tag}: {R['n']} trades ended at the target; minutes to the target {R['mins'][1]:.0f}; gain {f(R['gain'])}")
    print(f"   best point afterwards, to the trade's own time exit: {f(R['left_own'])} = {R['left_own_x'][1]:.2f} x the gain (mean {R['left_own_x'][3]:.2f}); to the cash close: {f(R['left_day'])} = {R['left_day_x'][1]:.2f} x (mean {R['left_day_x'][3]:.2f})")
    print(f"   went at least half the gain further {100 * R['more_half']:.0f}%, at least the whole gain further {100 * R['more_full']:.0f}% (by the cash close {100 * R['day_more_full']:.0f}%); almost nothing further (under 5% of the gain) {100 * R['none_left']:.0f}%")
    print(f"   holding instead, no hindsight: price at the own time exit minus the fill {f(R['close_own'])}, above the fill {100 * R['close_own_up']:.0f}%; at the cash close {f(R['close_day'])}, above {100 * R['close_day_up']:.0f}%; "
          f"with the original stop kept {f(R['hold_stop'])}; came back to the entry price {100 * R['back_own']:.0f}% (by the cash close {100 * R['back_day']:.0f}%)")
    print(f"   the day: cash range {f(R['rng'])}; the gain is {p(R['gain_rng'])} of the day's range, what was left {p(R['left_rng'])}; the fill sat at {p(R['pos'])} of the day's final range; "
          f"the gain is {p(R['captured'])} of the whole run from the entry to the day's best point")


def main():
    mk = os.path.join(OUT, 'look_mfe_left.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{TE.LO}..{TE.HI} NQ 1-min bars + the two saved books (target-hit trades)', kind='EXPLORE', tests=0, label='row 349 addendum: what is left after the target is taken, and against the day (a description)',
                                                 script='scripts/edge_plan/mfe_left.py', prereg='docs/TARGET_RATIO_SWEEP_PREREG_20261206.md', claimSlug=CLAIM, ref=f'{CLAIM}_run', notes='hindsight best point + what holding paid; in-sample window'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); B = RP.bars(); res = {}
    for typ, name in (('SO', 'strong open'), ('BR', 'break and run')):
        T = LT.TABLES[typ](B, {}); W, par = rows_for(B, T); assert par == 1.0, f'{name}: the walk reproduces the book on {par:.4f} only'
        late = W[W.day >= pd.Timestamp(TE.LATE)]; res[typ] = dict(trades=int(len(T)), all=summ(W), late=summ(late)); W.to_parquet(os.path.join(OUT, f'mfe_left_{typ}.parquet'))
        print(f'{name}: {len(T)} trades, the walk equals the book on 100%'); show(f'{name}, 2016-2025', res[typ]['all']); show(f'{name}, 2023-25', res[typ]['late'])
        if typ == 'BR':
            cell = pd.read_parquet(RP.BR_BOOK); cell = cell[(pd.to_datetime(cell.trade_date) >= TE.LO) & (pd.to_datetime(cell.trade_date) <= TE.HI)].reset_index(drop=True); assert len(cell) == len(T)
    json.dump(res, open(os.path.join(OUT, 'mfe_left.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
