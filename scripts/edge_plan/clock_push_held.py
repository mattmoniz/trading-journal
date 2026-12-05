"""Row 314, Amendment A4: the clock-push cells on the HELD-BACK period 2025-05-17..2026-12-04 (the sealed year + the months after it).
One read, on the user's go, after `check` has passed on this exact code (cv-111). Readings and verdict words: section 11 of
docs/CLOCK_PUSH_SCALP_PREREG_20261205.md. Dollars are as traded: 2 x (points between the fills - 1.0) per MNQ.
Stages: check (the whole path on already-read rows 2024-07-01..2025-05-16; must equal the saved rows) | run --user-go "<words>".
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/clock_push_held.py <stage> [--user-go "..."]"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import clock_push as C  # noqa: E402
import clock_push_controls as K  # noqa: E402
import clock_push_fills as F  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402

V = C.V; HELD, SPLIT, SHIFTS = S.HELD, S.SPLIT, (0, 433, -167); CHK = ('2024-07-01', '2025-05-16'); HIST = ('2020-01-01', '2025-05-16')
CHECK, RES = os.path.join(C.OUT, 'held_check_ok.json'), os.path.join(C.OUT, 'held_result.json'); TWO = ['C0945', 'F1600']
READ = (('EFFECT', 'NEXT', 0, None, 'x'), ('PAYS AT AN AVERAGE FILL', 'MID', 250, None, 'usd'), ('PAYS AT THE HARSH FILL', 'WORSE', 250, TWO, 'usd'))


def file_hash():
    h = hashlib.sha256()
    for n in ('clock_push_held.py', 'clock_push.py', 'clock_push_controls.py', 'clock_push_fills.py'):
        h.update(open(os.path.join(HERE, n), 'rb').read())
    return h.hexdigest()


def reference(before, days=150):
    """Already-read rows that only feed the rolling 60-day reference (signals; their outcomes are never scored here)."""
    A = pd.concat([pd.read_parquet(os.path.join(C.OUT, 'rows_fills.parquet')), pd.read_parquet(os.path.join(C.OUT, 'rows_controls.parquet')).query("shift != 0 and cell != 'SIDES'")], ignore_index=True)
    lo = (pd.Timestamp(before) - pd.Timedelta(days=days)).strftime('%Y-%m-%d'); return A[(A.date < before) & (A.date >= lo)]


def build(E):
    from multiprocessing import Pool
    with Pool(3) as pool:
        R = [r for day in pool.imap(F.day_worker, [(d, c, SHIFTS) for d, c in zip(E.date, E.contract)], chunksize=8) for r in day]
    return pd.DataFrame(R).merge(E[['date', 'trade_date', 'adr', 's', 'fifth']], on='date', how='left')


def trades(Z, lo, hi):
    """Every cell / shift / fill model as one long table of scored trades inside [lo, hi]."""
    parts = []
    for (name, sh), (q, sd) in K.events(Z).items():
        s = np.asarray(sd, float); keep = ((q.date >= lo) & (q.date <= hi)).to_numpy()
        for m, g in (('NEXT', 0), ('MID', 250), ('WORSE', 250)):
            eb, es, xl, xs = F.fills(q, g, m); gp = np.where(s > 0, xl - eb, es - xs); ok = keep & np.isfinite(gp)
            parts.append(pd.DataFrame({'date': q.date.to_numpy()[ok], 'trade_date': pd.to_datetime(q.date.to_numpy()[ok]), 'cell': name, 'shift': sh, 'model': m, 'b': K.NAMED[name][0],
                                       'x': gp[ok] / q.adr.to_numpy(float)[ok], 'usd': 2 * (gp[ok] - C.COMM), 'adr': q.adr.to_numpy(float)[ok]}))
    return pd.concat(parts, ignore_index=True)


def one(T, col):
    v = T[col].to_numpy(float); p, ci, _ = V.p_one(v, T.trade_date.to_numpy())
    return dict(n=int(len(T)), mean=float(v.mean()), ci90=ci, p=p, won=int((T.x > 0).sum()), lost=int((T.x < 0).sum()), x_pct=float(100 * T.x.mean()), usd=float(T.usd.mean()), sd_usd=float(T.usd.std()))


def evaluate(T, hist, split, n_days):
    res = {'readings': {}}; alive = True; T0 = T[T['shift'] == 0]
    for name, m, _, cells, col in READ:
        q = T0[(T0.model == m) & (T0.cell.isin(cells) if cells else True)]; h = hist[(hist.model == m) & (hist.cell.isin(cells) if cells else True)]
        r = one(q, col); xr = one(q, 'x'); r['hist_x_pct'] = float(100 * h.x.mean()); r['weaker'] = bool(100 * xr['ci90'][1] < r['hist_x_pct'])
        r['passes'] = bool(alive and r['p'] < 0.05 and r['mean'] > 0 and (name != 'PAYS AT THE HARSH FILL' or r['mean'] >= 3.0)); alive = r['passes']; res['readings'][name] = r
        unit = '% of ADR20' if col == 'x' else 'USD per MNQ a trade, as traded'
        print(f"{name}: n {r['n']} | {(100 * r['mean'] if col == 'x' else r['mean']):+.3f} {unit} [90% {(100 if col == 'x' else 1) * r['ci90'][0]:+.3f}, {(100 if col == 'x' else 1) * r['ci90'][1]:+.3f}] one-sided p {r['p']:.4f} | won / lost {r['won']} / {r['lost']} | "
              f"between the fills {r['x_pct']:+.3f}% of ADR20 against {r['hist_x_pct']:+.3f}% on 2020-01..2025-05{' = WEAKER THAN ITS HISTORY' if r['weaker'] else ''} | ${r['usd']:+.2f} a trade (SD ${r['sd_usd']:.0f}) -> {'PASSES' if r['passes'] else 'does not pass'}", flush=True)
    k = [r['passes'] for r in res['readings'].values()]; res['verdict'] = 'HOLDS' if all(k) else 'HOLDS AT AN AVERAGE FILL (execution decides)' if k[0] and k[1] else 'THE EFFECT IS ALIVE BUT DOES NOT PAY' if k[0] else 'NOT SUPPORTED on 2025-2026'
    print('VERDICT:', res['verdict']); print(f'--- described: mean ADR20 of the period {T0.adr.mean():.0f} points; sessions {n_days}')
    for c in K.NAMED:
        row = []
        for m in ('NEXT', 'MID', 'WORSE'):
            q = T0[(T0.cell == c) & (T0.model == m)]; row.append(f"{m} {100 * q.x.mean():+.3f}% ${q.usd.mean():+.2f}")
        q = T0[(T0.cell == c) & (T0.model == 'NEXT')]; a, b = q[q.date <= split], q[q.date > split]
        pl = ' / '.join(f"{100 * T[(T['shift'] == sh) & (T.cell == c) & (T.model == 'NEXT')].x.mean():+.3f}%" for sh in SHIFTS[1:])
        print(f"   {c}: n {len(q)}, won / lost {int((q.x > 0).sum())} / {int((q.x < 0).sum())} | " + ' | '.join(row) + f" | to {split}: {len(a)}, {100 * a.x.mean():+.3f}%; after: {len(b)}, {100 * b.x.mean():+.3f}% | placebo +433 s / -167 s {pl}")
    days = sorted(T0.date.unique())
    for label, m, cells in (('six cells, average fill', 'MID', list(K.NAMED)), ('six cells, harsh fill', 'WORSE', list(K.NAMED)), ('two cells, harsh fill', 'WORSE', TWO)):
        q = T0[(T0.model == m) & T0.cell.isin(cells)]; d = q.groupby('date').usd.sum(); zero = n_days - len(d); dd = np.r_[d.to_numpy(), np.zeros(max(zero, 0))]; a, b = q[q.date <= split], q[q.date > split]
        by = {k: v.to_numpy() for k, v in q.groupby('date').usd}; seq = list(by.values()) + [np.zeros(1)] * max(zero, 0); odds = []
        for plan, target, limit, n in (('50K', 3000, 2000, 5), ('150K', 9000, 4500, 5), ('150K', 9000, 4500, 10)):
            r = F.plan_odds(seq, len(seq), n, target, limit, 314_004 + n, sims=2000); odds.append(f"{plan} {n} MNQ ${dd.mean() * n:+.0f} a session, passes {r[0]:.2f} / busts {r[1]:.2f} / open {r[2]:.2f}")
        res[label] = dict(trades=int(len(q)), per_trade=float(q.usd.mean()), per_session=float(dd.mean()), sd_session=float(dd.std()), worst=float(dd.min()))
        print(f"   BOOK {label}, as traded per MNQ: {len(q)} trades = {len(q) / n_days:.2f} a session, ${q.usd.mean():+.2f} a trade, ${dd.mean():+.2f} a session (SD ${dd.std():.0f}), sessions up {float((dd > 0).mean()):.2f} / down {float((dd < 0).mean()):.2f}, worst ${dd.min():+.0f} | "
              f"to {split}: ${a.usd.mean():+.2f} a trade (n {len(a)}); after: ${b.usd.mean():+.2f} (n {len(b)}) | " + ' | '.join(odds), flush=True)
    return res


def history():
    Z = pd.read_parquet(os.path.join(C.OUT, 'rows_fills.parquet')); return trades(Z, *HIST)


def check():
    lk = dict(family=C.FAMILY, dataWindow=f'{CHK[0]}..{CHK[1]} NQ trades (already read; end-to-end check of the held-back code path)', kind='EXPLORE', tests=0, label='Row 314 check (cv-111): the held-back code path end to end on read rows, equality with the saved rows',
              script='scripts/edge_plan/clock_push_held.py', prereg=C.PREREG, claimSlug=C.CLAIM, ref=f'{C.FAMILY}_held_check1', notes={'equality_check': True})
    mk = os.path.join(C.OUT, 'look_held_check.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(S.log_look(lk)) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    B = V.frame('NQ', 'calib'); E = V.table(B, 599, 'er'); del B; E['date'] = E.trade_date.dt.strftime('%Y-%m-%d'); E = E[(E.date >= CHK[0]) & (E.date <= CHK[1])]
    Z = pd.concat([reference(CHK[0]), build(E)], ignore_index=True); T = trades(Z, *CHK); full = trades(pd.read_parquet(os.path.join(C.OUT, 'rows_fills.parquet')), *CHK)
    a = T[T['shift'] == 0].groupby(['cell', 'model']).x.agg(['size', 'mean']); b = full.groupby(['cell', 'model']).x.agg(['size', 'mean'])
    same = bool(a.index.equals(b.index) and (a['size'].to_numpy() == b['size'].to_numpy()).all() and np.allclose(a['mean'].to_numpy(), b['mean'].to_numpy(), rtol=0, atol=1e-12))
    print(f'window path against the saved full-history rows, {len(a)} cell x fill groups: counts and means equal: {same}'); assert same, 'CHECK FAILED'
    res = evaluate(T, history(), '2024-12-31', E.date.nunique()); assert res['readings']['EFFECT']['n'] > 300
    json.dump(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), n=res['readings']['EFFECT']['n']), open(CHECK, 'w'))
    print('check PASSED on read rows (the numbers above are already-read history, not the held-back data); script hash recorded')


def run(user_go):
    mk = os.path.join(C.OUT, 'look_held.txt')
    if os.path.exists(RES):
        sys.exit('refused: the held-back period was already opened for this family (' + RES + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(CHECK)) if os.path.exists(CHECK) else {}).get('hash') != file_hash():
        sys.exit('refused: run the separate `check` stage on this exact code first (cv-111)')
    if os.path.exists(mk):
        print('resuming under', open(mk).read().strip(), flush=True)
    else:
        notes = {'user_go': user_go, 'code_sha256': file_hash(), 'readings': [r[0] for r in READ], 'amendment': 'A4'}
        a = S.log_look(dict(family=C.FAMILY, dataWindow=f'{V.SEALED[0]}..{V.SEALED[1]}', kind='SEALED', tests=3, label='Row 314 A4: the six clock-push cells on the sealed year (three readings in a fixed order: effect, pays at an average fill, pays at the harsh fill)',
                            script='scripts/edge_plan/clock_push_held.py', prereg=C.PREREG, claimSlug=C.CLAIM, ref=f'{C.FAMILY}_sealed', notes=notes))
        b = S.log_look(dict(family=C.FAMILY, dataWindow=f'2026-06-15..{HELD[1]} NQ trades (the months after the sealed year)', kind='EXPLORE', tests=0, label='Row 314 A4: the same read, the months after the sealed year (one result)',
                            script='scripts/edge_plan/clock_push_held.py', prereg=C.PREREG, claimSlug=C.CLAIM, ref=f'{C.FAMILY}_post_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n'); print(open(mk).read().strip(), flush=True)
    E = pd.read_parquet(os.path.join(S.OUT, 'sealed_NQ.parquet'))[['trade_date', 'contract', 'adr', 's', 'fifth']].drop_duplicates('trade_date'); E['date'] = pd.to_datetime(E.trade_date).dt.strftime('%Y-%m-%d')
    E = E[(E.date >= HELD[0]) & (E.date <= HELD[1])]; N = build(E); N.to_parquet(os.path.join(C.OUT, 'rows_held.parquet'))
    print(f'held-back sessions {len(E)}, with a trade file {N.date.nunique()}, rows {len(N)}', flush=True)
    T = trades(pd.concat([reference(HELD[0]), N], ignore_index=True), *HELD); T.to_parquet(os.path.join(C.OUT, 'trades_held.parquet'))
    res = evaluate(T, history(), SPLIT, N.date.nunique()); res.update(user_go=user_go, code_sha256=file_hash(), window=HELD); json.dump(res, open(RES, 'w'), indent=1, default=float)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['check', 'run']); ap.add_argument('--user-go', default=''); a = ap.parse_args()
    check() if a.stage == 'check' else run(a.user_go)
