"""Row 277: CONFIRM the REVERSED regime switch on never-read data (prereg docs/REGIME_CONFIRM_PREREG_20261204.md; family regime_confirm_20261204).
Row 276 (look 834) came out backwards: at the stat model's RTH CUSUM events, busy (T5A expansion high) + persistent (VR high) moves REVERTED
over 120 minutes and quiet + choppy moves CONTINUED, in NQ and ES. Post hoc, the reversed switch earned ~+0.008 ADR20 gross per NQ event.
The user (2026-12-04): "Test it". Reversed rule (exactly row 276's readings and references, sign flipped): FADE the move when E high AND
P high; FOLLOW it when E low AND P low; else no trade. Window 2026-06-15..2026-11-30 (after the sealed year; never read for this question).
Everything else is row 276's code (regime_switch.py: load_events, vr_prices, finish, add_outcomes, placebo, prop_form, cells; hr-022).
The sealed year 2025-05-17..2026-06-14 never loads (asserted in load_events and F2.load_minutes): the rolling references simply skip it,
and the VR lookback restarts at 2026-06-15 (the first 5 sessions get no reading, no trade).
--counts (outcome-blind) | --selftest | --run --user-go "<words>"."""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import f2_pre_fomc as F2  # noqa: E402
import regime_switch as RS  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'regime_confirm_20261204'
PREREG = 'docs/REGIME_CONFIRM_PREREG_20261204.md'
OUTD = os.path.join(ROOT, 'scratch', 'quant', 'regconfirm')
WINDOW = ('2026-06-15', '2026-11-30')
SEED = 277_001
BLOCK = RS.BLOCK


def build(root, counts_only=False):
    P = RS.load_events(root, upto=WINDOW[1])
    P = P[(P['mod'] >= 9 * 60 + 30) & (P['mod'] < 16 * 60)].reset_index(drop=True)
    assert not ((P.trade_date >= RS.SEALED[0]) & (P.trade_date <= RS.SEALED[1])).any()
    A = P[P.trade_date <= pd.Timestamp(RS.STAGE[1])]
    B = P[P.trade_date >= pd.Timestamp(WINDOW[0])]
    assert len(A) + len(B) == len(P)
    a = (A.et_date.min() - pd.Timedelta(days=15)).strftime('%Y-%m-%d')
    A = RS.vr_prices(A, root, a, RS.STAGE[1])
    B = RS.vr_prices(B, root, (pd.Timestamp(WINDOW[0]) + pd.Timedelta(days=15)).strftime('%Y-%m-%d'), WINDOW[1])  # grid starts 06-15
    T = RS.finish(pd.concat([A, B], ignore_index=True), True, root, window=WINDOW)
    T['s_276'] = T['s']
    T['s'] = -T['s_276']                                   # THE REVERSED RULE: fade when both high, follow when both low
    if counts_only:
        return T
    return RS.add_outcomes(T, root)


def gross_day_series(T):
    t = T[T.in_stage & (T.s != 0)]
    return (t.s * t.g).groupby(t.trade_date).mean()


def result_root(root, seed):
    T = build(root)
    dx = RS.day_series(T)
    real, draws = RS.placebo(T, seed=seed)
    st = T[T.in_stage]; tr = st[st.s != 0]
    gd = gross_day_series(T)
    return T, {'days_net': F2.summ(dx), 'p_boot_block5_net': V.stationary_boot_p(dx.to_numpy(float), mean_block=BLOCK, reps=10000, seed=seed),
               'days_gross': F2.summ(gd), 'event_mean_x': real, 'placebo': {'median': float(np.median(draws)), 'p': RS.p_one(real, draws)},
               'traded_events': int(len(tr)), 'fade_events (both high)': int((st.s == -1).sum()), 'follow_events (both low)': int((st.s == 1).sum()),
               'fade_side_x': float(st[st.s == -1].x.mean()), 'follow_side_x': float(st[st.s == 1].x.mean()),
               'event_mean_gross': float((tr.s * tr.g).mean()), 'mean_cost_adr20': float(tr.cs.mean()),
               'usd_per_traded_event': float(tr.usd.mean()), 'cells': RS.cells(T),
               'prop_form_1_mnq' if root == 'NQ' else 'prop_form_1_mes': RS.prop_form(T, root),
               'by_month': {str(k)[:7]: {'days': int(len(v)), 'mean_x': float(v.mean())} for k, v in dx.groupby(dx.index.to_period('M'))}}


def run(user_go):
    os.makedirs(OUTD, exist_ok=True)
    out_p = os.path.join(OUTD, 'confirm.json')
    if os.path.exists(out_p):
        sys.exit(f'already opened ({out_p})')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    code = {p: F2.sha(p) for p in ('scripts/quant/regime_confirm.py', 'scripts/quant/regime_switch.py', 'scripts/quant/f2_pre_fomc.py', PREREG)}
    import subprocess
    lk = dict(family=FAMILY, dataWindow=f'{WINDOW[0]}..{WINDOW[1]} NQ+ES RTH stat-model events (after the sealed year; unread for this question)',
              kind='EXPLORE', tests=1, label='Row 277 confirm: REVERSED regime switch (fade busy+persistent, follow quiet+choppy), 120-min MNQ',
              script='scripts/quant/regime_confirm.py', prereg=PREREG, claimSlug=FAMILY, notes={'code_sha256_16': code, 'user_go': user_go})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    res = {'look_id': json.loads(r.stdout.strip().splitlines()[-1])['id'], 'window': WINDOW, 'code_sha256_16': code}
    T, res['NQ'] = result_root('NQ', SEED)
    T[T.in_stage].to_parquet(os.path.join(OUTD, 'confirm_events_NQ.parquet'))
    TE, res['ES_replication'] = result_root('ES', SEED + 7)
    nq = res['NQ']
    res['PASS'] = bool(nq['days_net'].get('mean', 0) > 0 and nq['p_boot_block5_net'] <= 0.05 and nq['placebo']['p'] <= 0.05
                       and res['ES_replication']['days_gross'].get('mean', 0) > 0)
    dx = T[T.in_stage & (T.s != 0)].x.dropna().to_numpy(float)
    res['deflated_sharpe_reported'] = {'n1': V.deflated_sharpe(dx, 1), 'domain_looks': V.deflated_sharpe(dx, V.trial_count('post_sealed_2026_06_11'))}
    json.dump(res, open(out_p, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


def counts():
    out = {}
    for root in ('NQ', 'ES'):
        T = build(root, counts_only=True); st = T[T.in_stage]
        win = T[T.trade_date >= pd.Timestamp(WINDOW[0])]
        out[root] = {'window_events_0935_1359_eligible': int(len(st)), 'window_days': int(st.trade_date.nunique()),
                     'traded': int((st.s != 0).sum()), 'fade_both_high': int((st.s == -1).sum()), 'follow_both_low': int((st.s == 1).sum()),
                     'traded_days': int(st[st.s != 0].trade_date.nunique()),
                     'no_vr_yet (first 5 sessions)': int(win.vr.isna().sum()), 'first_traded_day': str(st[st.s != 0].trade_date.min())[:10],
                     'E_hi_share': float(st.E_hi.mean()), 'P_hi_share': float(st.P_hi.mean()),
                     'E_hi_share_first_20_days': float(st[st.trade_date < st.trade_date.drop_duplicates().nsmallest(20).max()].E_hi.mean()),
                     'corr_E_P': float(st[['E_hi', 'P_hi']].astype(float).corr().iloc[0, 1]), 'vr_median': float(st.vr.median()),
                     'events_per_traded_day_median': float(st[st.s != 0].groupby('trade_date').size().median()),
                     'adr20_median_pts': float(st.adr20.median()), 'cost_adr20_median': float((1.0 / st.adr20).median())}
    print(json.dumps(out, indent=1, default=str))
    return out


def selftest(reps=300, power_reps=300):
    res = []
    T = build('NQ', counts_only=True)
    res.append(('no sealed-year row; window rows only 2026-06-15..11-30 in stage',
                not ((T.trade_date >= RS.SEALED[0]) & (T.trade_date <= RS.SEALED[1])).any()
                and T[T.in_stage].trade_date.between(pd.Timestamp(WINDOW[0]), pd.Timestamp(WINDOW[1])).all(), None))
    st = T[T.in_stage]
    res.append(('reversed: s = -s_276; fade (s=-1) only when E high AND P high, follow only when both low',
                bool((st.s == -st.s_276).all() and ((st.s == -1) == ((st.E_hi == 1) & (st.P_hi == 1))).all()
                     and ((st.s == 1) == ((st.E_hi == 0) & (st.P_hi == 0))).all()), None))
    w = T[T.trade_date >= pd.Timestamp(WINDOW[0])]
    M = F2.load_minutes('NQ', (pd.Timestamp(WINDOW[0]) + pd.Timedelta(days=15)).strftime('%Y-%m-%d'), '2026-06-30')
    rth_n = M[M['mod'].isin(RS.RTH_MARKS)].groupby('d').size()
    sess = [d for d, n in rth_n.items() if n >= 40]                 # RTH sessions as vr_prices counts them (06-19 half day included)
    first_ok = sess[RS.LOOKBACK_SESS]                               # the 6th session: first day with 5 completed sessions before it
    before = w[w.et_date < first_ok]; on = w[w.et_date == first_ok]
    res.append(('VR lookback restarts at 06-15: no VR before the 6th window RTH session, VR present on it (no sealed bars used)',
                bool(before.vr.isna().all() and on.vr.notna().any() and min(sess) >= pd.Timestamp(WINDOW[0])),
                {'sessions': [str(d)[:10] for d in sess[:7]], 'first_with_vr': str(first_ok)[:10]}))
    # stage part reproduces row 276 exactly (same s_276 on the stage events)
    T276 = RS.build('NQ', counts_only=True)
    a = T276[T276.in_stage].set_index('eid').s
    b = T.set_index('eid').s_276.reindex(a.index)
    res.append(('stage events: s_276 identical to row 276 (the reference history is the same)', bool((a == b).all()), int(len(a))))
    fk = pd.DataFrame({'s': [-1, 1], 'd': [1, 1], 'px_in': [20000.0] * 2, 'px_out': [19990.0, 20010.0], 'adr20': [400.0] * 2})
    fk = RS.add_outcomes(fk, 'NQ')
    res.append(('x / $ by hand: fade an up-move that falls 10 pt = (10 - 1) / 400, $18; follow an up-move that rises 10 = same',
                abs(fk.x[0] - 9 / 400) < 1e-12 and abs(fk.x[1] - 9 / 400) < 1e-12 and abs(fk.usd[0] - 18.0) < 1e-9, fk[['x', 'usd']].to_dict('list')))
    rng = np.random.default_rng(77)
    st = st[st.E_hi.notna() & st.P_hi.notna() & st.vr.notna()].copy(); st['cs'] = 1.0 / st.adr20
    pl, bt = [], []
    for s_ in range(reps):
        st['g'] = RS._synthetic_g(st, rng); st['x'] = np.where(st.s != 0, st.s * st.g - st.cs, np.nan)
        real, dr = RS.placebo(st.assign(in_stage=True), n=1000, seed=s_); pl.append(RS.p_one(real, dr) <= 0.05)
        dx = st[st.s != 0].groupby('trade_date').x.mean() + st[st.s != 0].groupby('trade_date').cs.mean()
        bt.append(V.stationary_boot_p(dx.to_numpy(float), mean_block=BLOCK, reps=1000, seed=s_) <= 0.05)
    res.append((f'placebo calibrated on the null: p<=0.05 in <= 8% of {reps}', np.mean(pl) <= 0.08, float(np.mean(pl))))
    res.append((f'day bootstrap calibrated on the null: <= 8% of {reps}', np.mean(bt) <= 0.08, float(np.mean(bt))))
    power = {}
    for eff in (0.006, 0.008, 0.010, 0.012, 0.015, 0.020):
        ok = 0
        for s_ in range(power_reps):
            st['g'] = RS._synthetic_g(st, rng, eff=eff)
            st['x'] = np.where(st.s != 0, st.s * st.g - st.cs, np.nan)
            dx = st[st.s != 0].groupby('trade_date').x.mean()
            if not (dx.mean() > 0 and V.stationary_boot_p(dx.to_numpy(float), mean_block=BLOCK, reps=500, seed=s_) <= 0.05):
                continue
            real, dr = RS.placebo(st.assign(in_stage=True), n=500, seed=s_)
            ok += int(RS.p_one(real, dr) <= 0.05)
        power[eff] = ok / power_reps
    res.append(('power (GROSS ADR20 per traded event; the full NQ pass rule incl. the real Lucid cost; ES leg not simulated)', True, power))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', action='store_true'); ap.add_argument('--user-go', default=None)
    ap.add_argument('--counts', action='store_true'); ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    os.makedirs(OUTD, exist_ok=True)
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    if a.counts:
        json.dump(counts(), open(os.path.join(OUTD, 'counts.json'), 'w'), indent=1, default=str); sys.exit(0)
    if not a.run:
        ap.error('give --run, --counts or --selftest')
    run(a.user_go)
