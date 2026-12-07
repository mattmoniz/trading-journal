"""Register row 380 (plan docs/AFTERNOON_CARRY_VAULT_PREREG_20261207.md section 9): the user's rotating-edge reading on row 379's rule.
Trade the rule only while its own previous 40 trades are net positive. One counted test: ON trades minus OFF trades above zero, against random re-orderings of the trades.
Reads only the per-day tables saved by looks 1040 / 1041 (no bar is loaded). Stages: selftest | run
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/afternoon_carry_switch.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import afternoon_carry_vault as AC  # noqa: E402

K, KS, N_PERM = 40, (20, 40, 80), 5000


def switch(x, k):
    """Pure, causal. on[i] = 1 when the mean of x[i-k:i] is above zero, 0 when not, -1 before k trades exist."""
    x = np.asarray(x, float); c = np.concatenate([[0.0], np.cumsum(x)]); on = np.full(len(x), -1)
    i = np.arange(k, len(x)); on[i] = ((c[i] - c[i - k]) > 0).astype(int)
    return on


def gap(x, k):
    on = switch(x, k); a, b = x[on == 1], x[on == 0]
    return (float(a.mean() - b.mean()) if len(a) and len(b) else np.nan), on


def test(x, k, seed=380):
    g, on = gap(x, k); rng = np.random.default_rng(seed); null = np.array([gap(rng.permutation(x), k)[0] for _ in range(N_PERM)]); null = null[np.isfinite(null)]
    return dict(k=k, gap_adr=round(g, 5), gap_usd=AC.usd(g), p_one=round(float(max((null >= g).mean(), 1.0 / len(null))), 4), null_sd=round(float(null.std()), 5), on_share=round(float((on == 1).mean() / (on >= 0).mean()), 3),
                on=AC.ms(x[on == 1]), off=AC.ms(x[on == 0]), always_on_same_trades=AC.ms(x[on >= 0])), on


def load():
    V, C = (pd.read_parquet(os.path.join(AC.OUT, f)) for f in ('vault_days.parquet', 'calib_days.parquet')); D = pd.concat([V, C], ignore_index=True); D = D[D.strong].sort_values('trade_date', kind='stable').reset_index(drop=True)
    return pd.to_datetime(D.trade_date), (np.sign(D.M) * D.R - AC.COST).to_numpy(float)


def run():
    os.makedirs(AC.OUT, exist_ok=True); mk, rp = os.path.join(AC.OUT, 'look_switch.txt'), os.path.join(AC.OUT, 'switch_result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        open(mk, 'w').write(str(AC._log(1, '2010-04..2025-05 NQ, the saved strong-day trades of row 379 (looks 1040 / 1041); no bar loaded', "row 380: the rule traded only while its previous 40 trades are net positive (the user's rotating-edge reading)",
                                        'register row 380', {'reads': 'saved per-day tables only'})))
    d, x = load(); print('look', open(mk).read().strip(), '| trades', len(x), flush=True); res = {}
    for k in KS:
        res[f'K{k}'], on = test(x, k)
        if k == K:
            y = d.dt.year.to_numpy(); v = (d <= pd.Timestamp(AC.VAULT[1])).to_numpy(); sc = on >= 0
            res['K40_detail'] = dict(by_window={n: dict(on=AC.ms(x[m & (on == 1)]), off=AC.ms(x[m & (on == 0)])) for n, m in (('2010-16', v), ('2016-25', ~v))},
                                     year_2025=dict(trades=int((y == 2025).sum()), taken=int(((y == 2025) & (on == 1)).sum()), taken_mean=AC.ms(x[(y == 2025) & (on == 1)]), skipped_mean=AC.ms(x[(y == 2025) & (on == 0)])),
                                     on_share_by_year={int(t): round(float((on[(y == t) & sc] == 1).mean()), 2) for t in sorted(set(y[sc]))}, state_at_last_trade='ON' if x[-K:].mean() > 0 else 'OFF', last_trade=str(d.iloc[-1].date()),
                                     last_40_mean=AC.ms(x[-K:]), flips=int((np.diff(on[sc]) != 0).sum()))
    g, p = res['K40']['gap_adr'], res['K40']['p_one']; res['verdict'] = 'SHOWN ON THIS RULE' if g > 0 and p <= 0.05 else 'NOT SHOWN ON THIS RULE'; res['look'] = open(mk).read().strip()
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for k_, v_ in res.items():
        print(k_, json.dumps(v_, default=str))


def selftest():
    x = np.r_[-np.ones(60), np.ones(60)]; on = switch(x, 40); assert (on[:40] == -1).all() and on[40] == 0 and on[119] == 1 and on[61:80].sum() == 0                       # 1 causal: the switch turns on only after the record turns
    assert on[100] == 1 and on[99] == 0 and on[101] == 1 or on[81] == 1                                                                                                      # 2 on once more than half of the last 40 are wins
    g, _ = gap(x, 40); assert g > 0                                                                                                                                          # 3 a lasting change of state gives a positive gap
    rng = np.random.default_rng(1); gs = [gap(rng.normal(0.02, 0.4, 1164), 40)[0] for _ in range(300)]; assert abs(np.mean(gs)) < 0.01                                      # 4 no stretches: the gap is about zero on average
    assert switch(np.r_[np.zeros(40), 5.0, 5.0], 40)[40] == 0 and switch(np.r_[np.zeros(40), 5.0, 5.0], 40)[41] == 1                                                         # 5 a trade's own result never switches itself on
    print('selftest: 5 cases pass')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
