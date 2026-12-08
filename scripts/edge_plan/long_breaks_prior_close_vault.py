"""Register row 391 (family long_breaks_prior_close_vault_20261208; plan docs/LONG_BREAKS_PRIOR_CLOSE_VAULT_PREREG_20261208.md). The user 2026-12-08: "Do the 2010 look",
choosing row 390's lead (break and run's LONG breaks by where the broken high sits against yesterday's close), and approving it as a recorded exception to row 325's
"no gate is read on 2010-2016 afterwards". ONE counted test on 2010-03-11..2016-09-08 NQ: long breaks in the upper two thirds minus the lowest third, cut-offs frozen from 2016-2025.
Stages: selftest | power (2016-2025 only, already read in look 1055) | vault --user-go '<words>' (logs ONE look first, hr-023; refuses a second run)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/long_breaks_prior_close_vault.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import expand_retest as X  # noqa: E402
import opening_half_hour_vault as OV  # noqa: E402

ER, L = X.ER, X.L
OUT = os.path.join(ER.EP, 'long_breaks_prior_close_vault'); FAMILY = CLAIM = 'long_breaks_prior_close_vault_20261208'; PREREG = 'docs/LONG_BREAKS_PRIOR_CLOSE_VAULT_PREREG_20261208.md'
VAULT_TRADES = os.path.join(ER.EP, 'older_years_checks', 'vault_trades_{}.parquet'); CALIB_TRADES = os.path.join(ER.EP, 'break_more_trades', 'trades_{}_BASE_with.parquet')
HALF = {'vault': '2013-06-10', 'calib': '2021-01-01'}; ALPHA = 0.05


def place(E, B):
    """(broken high - the last close of the trade date before) / ADR20, for each break; NaN on the first date of the frame."""
    dc = B.groupby('trade_date').close.last(); dc.index = pd.to_datetime(dc.index); pos = dc.index.searchsorted(pd.to_datetime(E.trade_date).values)
    assert (dc.index[pos] == pd.to_datetime(E.trade_date).values).all(), 'a break date has no bars'
    prev = np.where(pos >= 1, dc.to_numpy()[np.clip(pos - 1, 0, None)], np.nan)
    return (E.H.to_numpy(float) - prev) / E.adr.to_numpy(float)


def longs(root, stage):
    E = pd.read_parquet((VAULT_TRADES if stage == 'vault' else CALIB_TRADES).format(root)); E = E[E.cell.isin(['IB_BO', 'ON_BO']) & (E.side == 1)].sort_values('ns').reset_index(drop=True)
    B = OV.frame(root, stage) if stage == 'vault' else X.V.frame(root, 'calib'); p = place(E, B); del B
    return E.assign(place=p, usd=E.gross.to_numpy(float) / E.adr.to_numpy(float) * X.MULT - X.COST)


def split(E, q1, half, seed):
    days = pd.DatetimeIndex(sorted(E.trade_date.unique())); di = np.searchsorted(days.values, E.trade_date.to_numpy()); T = len(days); u = E.usd.to_numpy(); p = E.place.to_numpy()
    lo, up = np.isfinite(p) & (p <= q1), np.isfinite(p) & (p > q1); r = X.day_diff(X.per_day(di, T, u, up), X.per_day(di, T, u, lo), seed=seed, days=days, split=half)
    r['p_one'] = round(r['p_two'] / 2 if r['diff'] > 0 else 1 - r['p_two'] / 2, 4)
    r.update(upper_usd=round(float(u[up].mean()), 2), lowest_usd=round(float(u[lo].mean()), 2), n_upper=int(up.sum()), n_lowest=int(lo.sum()), upper_win=round(float((E.gross[up] > 0).mean()), 3), lowest_win=round(float((E.gross[lo] > 0).mean()), 3))
    return r


def cutoffs():
    E = longs('NQ', 'calib'); q1, q2 = np.nanquantile(E.place, [1 / 3, 2 / 3]); return E, float(q1), float(q2)


def selftest():
    ok = []; B = pd.DataFrame({'trade_date': pd.to_datetime(['2020-01-02'] * 2 + ['2020-01-03'] * 2), 'close': [10.0, 12.0, 13.0, 15.0]})
    E = pd.DataFrame({'trade_date': pd.to_datetime(['2020-01-02', '2020-01-03']), 'H': [11.0, 20.0], 'adr': [4.0, 4.0]}); p = place(E, B)
    ok.append(('first date: no prior close', bool(np.isnan(p[0])))); ok.append(('place = (high - the prior date\'s LAST close) / ADR', bool(np.isclose(p[1], 2.0))))
    for n_, g_ in ok:
        print('PASS' if g_ else 'FAIL', n_)
    sys.exit(0 if all(g_ for _, g_ in ok) else 1)


def power():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'power_look.txt')
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=FAMILY, dataWindow=f'{ER.LO}..{ER.HI} NQ saved break and run long breaks (already read in look 1055)', kind='EXPLORE', tests=0, script='scripts/edge_plan/long_breaks_prior_close_vault.py', prereg=PREREG,
                             claimSlug=CLAIM, ref='register row 391', label='row 391 power: the frozen cut-offs and the 2016-2025 standard error, before the 2010-2016 look', notes={'stage': 'power'}))
        assert lk is not None, 'the look was not logged'; open(mk, 'w').write(str(lk))
    E, q1, q2 = cutoffs(); r = split(E, q1, HALF['calib'], 391_001); n_v = 2987 * len(E) / len(pd.read_parquet(CALIB_TRADES.format('NQ'), columns=['cell']).query("cell in ['IB_BO','ON_BO']"))
    se_v = r['se'] * np.sqrt(len(E) / n_v); z = 1.645
    from math import erf, sqrt
    pw = {f'{f:.0%} of the 2016-2025 gap': round(0.5 * (1 + erf((f * r['diff'] / se_v - z) / sqrt(2))), 2) for f in (1.0, 0.75, 0.5, 0.25)}
    out = dict(q1=q1, q2=q2, calib=r, vault_longs_estimate=int(n_v), se_vault_estimate=round(float(se_v), 2), power=pw); json.dump(out, open(os.path.join(OUT, 'power.json'), 'w'), indent=1); print(json.dumps(out, indent=1))


def vault(user_go):
    rp = os.path.join(OUT, 'vault_result.json'); mk = os.path.join(OUT, 'vault_look.txt'); assert not os.path.exists(rp), '2010-2016 was already read for this question'; pw = json.load(open(os.path.join(OUT, 'power.json')))
    if not os.path.exists(mk):
        a, b = OV.WINDOWS['vault']
        lk = L.log_look(dict(family=FAMILY, dataWindow=f'VAULT {a}..{b} NQ (+ ES described): row 325\'s saved break and run trades, long breaks, + vault 1-min bars for the prior close', kind='EXPLORE', tests=1,
                             script='scripts/edge_plan/long_breaks_prior_close_vault.py', prereg=PREREG, claimSlug=CLAIM, ref='register row 391 vault',
                             label="row 391: the ONE 2010-2016 look at break and run's long breaks by the broken high against yesterday's close (upper two thirds minus lowest third, cut-offs frozen from 2016-2025); a recorded exception to row 325's no-gate rule, on the user's go",
                             notes={'user_go': user_go, 'vault': True, 'exception_to': 'row 325 prereg line 78'}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(mk, 'w').write(str(lk))
    E = longs('NQ', 'vault'); r = split(E, pw['q1'], HALF['vault'], 391_010)
    ok = r['p_one'] <= ALPHA and r['diff'] > 0 and all(h > 0 for h in r['halves'])
    r['verdict'] = 'CONFIRMED' if ok else ('UNDER THE BAR' if r['diff'] > 0 else 'NOT SUPPORTED')
    p = E.place.to_numpy(); u = E.usd.to_numpy(); hi = np.isfinite(p) & (p >= pw['q2']); mid = np.isfinite(p) & (p > pw['q1']) & (p < pw['q2'])
    d = dict(all_longs=dict(n=int(len(E)), usd=round(float(u.mean()), 2)), frozen_thirds=dict(high=round(float(u[hi].mean()), 2), n_high=int(hi.sum()), middle=round(float(u[mid].mean()), 2), n_middle=int(mid.sum())),
             vault_own_q=[round(float(x), 3) for x in np.nanquantile(p, [1 / 3, 2 / 3])], frozen_q=[round(pw['q1'], 3), round(pw['q2'], 3)])
    qv = np.nanquantile(p, 1 / 3); d['vault_own_lowest_third'] = split(E, qv, HALF['vault'], 391_011)
    for c in ('IB_BO', 'ON_BO'):
        d[c] = split(E[E.cell == c].reset_index(drop=True), pw['q1'], HALF['vault'], 391_020 + len(d))
    Ee = longs('ES', 'vault'); qe = np.nanquantile(Ee.place, 1 / 3); d['ES, own lowest third'] = split(Ee, qe, HALF['vault'], 391_030)
    res = dict(look=open(mk).read().strip(), counted=r, described=d); json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'vault':
        assert len(sys.argv) == 4 and sys.argv[2] == '--user-go' and sys.argv[3].strip(), "usage: vault --user-go '<the user's words>'"
        vault(sys.argv[3])
    else:
        {'selftest': selftest, 'power': power}.get(st, lambda: sys.exit(__doc__))()
