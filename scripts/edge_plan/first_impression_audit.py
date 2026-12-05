"""Audit of register row 312's screen survivor T5 BEFORE the confirm years are read (screen years only): the day label and the 'later first
test' membership recounted by plain loops, 400 fades recounted trade by trade with pandas / python loops (not the runner's numpy path), the
statistic recomputed from the saved rows, and a day-label permutation placebo. Logs its own look first.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/first_impression_audit.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import first_impression as F  # noqa: E402

US = 1_000_000


def slow_fade(T, bar_us, L, a, A):
    """Touch trade, entry 30 s later (within 5 s), first passage +-0.10 ADR20 within 30 min, by python loops over the day's trades."""
    ts, px = T.ts_us.tolist(), T.price.tolist(); i = next((n for n in range(len(ts)) if bar_us <= ts[n] < bar_us + 60 * US and ((px[n] >= L) if a == -1 else (px[n] <= L))), None)
    if i is None:
        return None
    te = ts[i] + 30 * US; j = next((n for n in range(i, len(ts)) if ts[n] >= te), None)
    if j is None or ts[j] - te > 5 * US:
        return None
    e = px[j]; tgt, stp = (e - 0.10 * A, e + 0.10 * A) if a == -1 else (e + 0.10 * A, e - 0.10 * A)
    for n in range(j, len(ts)):
        if ts[n] >= te + 30 * 60 * US:
            break
        hit_t = px[n] <= tgt if a == -1 else px[n] >= tgt; hit_s = px[n] >= stp if a == -1 else px[n] <= stp
        if hit_t or hit_s:
            return 1.0 if hit_t else -1.0
    return 0.0


def main():
    os.makedirs(F.OUT, exist_ok=True); mk = os.path.join(F.OUT, 'look_audit.txt')
    if not os.path.exists(mk):
        lk = dict(family=F.FAMILY, dataWindow=f'2016-09-09..{F.SCREEN_TO} NQ cash session (screen years only; rows of look 902 recounted)', kind='EXPLORE', tests=0, label='Row 312 audit before the confirm years: T5 (the day label carried to other levels) recounted by plain loops, 400 fades trade by trade, and a day-label permutation placebo',
                  script='scripts/edge_plan/first_impression_audit.py', prereg=F.PREREG, claimSlug=F.CLAIM, ref='first_impression_20261205_audit1', notes={'audit': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=F.OV.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged: ' + r.stderr[-300:])
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']) + '\n')
    print('look', open(mk).read().strip(), flush=True); good = []
    E = pd.read_parquet(os.path.join(F.OUT, 'events.parquet')); E = E[E.trade_date <= F.SCREEN_TO].reset_index(drop=True)
    # 1. the day label and the membership, by loops over each day's rows
    lab, bar = {}, {}
    for td, q in E.groupby('trade_date'):
        best, vals = None, set()
        for res, rb in zip(q.res, q.res_bar):
            if isinstance(res, str):
                if best is None or rb < best:
                    best, vals = rb, {res}
                elif rb == best:
                    vals.add(res)
        bar[td] = best; lab[td] = (next(iter(vals)) if len(vals) == 1 else None)
    my_lab = E.trade_date.map(lab); my_bar = E.trade_date.map(bar); same_lab = ((my_lab == E.day_res) | (my_lab.isna() & E.day_res.isna())).all() and ((my_bar == E.day_bar) | (my_bar.isna() & E.day_bar.isna())).all()
    later = np.array([(b is not None and not pd.isna(b)) and (lb is not None) and t1 > b for b, lb, t1 in zip(my_bar, my_lab, E.t1_bar)])
    good.append(bool(same_lab)); print(f'A1 day label and its bar recounted for {E.trade_date.nunique()} days by a loop: {"EQUAL" if same_lab else "MISMATCH"}; later first tests {int(later.sum())}')
    # 2. the statistic from the saved rows, plain means
    Z = E[later & E.ride1.notna().to_numpy()]; zl = my_lab[later & E.ride1.notna().to_numpy()]; d, r = float(Z.ride1[(zl == 'D').to_numpy()].mean()), float(Z.ride1[(zl == 'R').to_numpy()].mean())
    t = abs(d - 0.0341) < 6e-5 and abs(r + 0.0618) < 6e-5; good.append(bool(t)); print(f"A2 plain means: DEFENDED days {d:+.4f} (n {int((zl == 'D').sum())}), RUN OVER days {r:+.4f} (n {int((zl == 'R').sum())}), difference {d - r:+.4f}: {'EQUAL to the screen' if t else 'MISMATCH'}")
    # 3. 400 fades recounted from the raw trades
    S = Z.sample(400, random_state=312); bad = 0
    for td, q in S.groupby('trade_date'):
        T = pd.read_parquet(os.path.join(F.TICKS, td.strftime('%Y-%m-%d') + '.parquet'), columns=['ts_us', 'price']).sort_values('ts_us', kind='stable')
        for x in q.itertuples():
            bad += int(slow_fade(T, int(x.t1_bar) // 1000, float(x.L), int(x.a1), float(x.adr)) != float(x.ride1))
    good.append(bad == 0); print(f'A3 400 first-test fades recounted trade by trade with python loops: {"ALL EQUAL" if bad == 0 else str(bad) + " MISMATCH"}')
    # 4. placebo: shuffle the labels across the labelled days
    days = np.array(sorted({td for td, lb in lab.items() if lb is not None})); labs = np.array([lab[td] for td in days]); g = Z.groupby('trade_date').ride1.agg(['sum', 'count']).reindex(days).fillna(0.0).to_numpy(); rng = np.random.default_rng(312_900)
    st = lambda lb: g[lb == 'D', 0].sum() / g[lb == 'D', 1].sum() - g[lb == 'R', 0].sum() / g[lb == 'R', 1].sum()  # noqa: E731
    obs = st(labs); pl = np.array([st(rng.permutation(labs)) for _ in range(4000)]); p = float((np.abs(pl) >= abs(obs)).mean())
    print(f'A4 placebo, day labels shuffled across days 4,000 times: observed {obs:+.4f}, shuffled 95th pct of |difference| {np.percentile(np.abs(pl), 95):.4f}, share at least as large {p:.4f}')
    # 5. what the label is made of (described): the side of later tests against the day's first break, and time of day
    print(f"A5 described: later first tests come {float(Z.t1_us.notna().mean()):.2f} with a touch second; median clock minute on DEFENDED days {int(((Z.t1_bar[(zl == 'D').to_numpy()] // F.NSM) % 1440).median())} UTC-min, RUN OVER days {int(((Z.t1_bar[(zl == 'R').to_numpy()] // F.NSM) % 1440).median())} UTC-min")
    print('AUDIT ' + ('PASS' if all(good) else 'FAIL') + f' ({sum(good)}/{len(good)})'); sys.exit(0 if all(good) else 1)


if __name__ == '__main__':
    main()
