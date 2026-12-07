"""Register row 379 (family afternoon_carry_20261207, ONE counted test; plan docs/AFTERNOON_CARRY_VAULT_PREREG_20261207.md). The user 2026-12-07: "Yes test it".
THE AFTERNOON CARRY-ON: when NQ has moved a long way from the 09:30 open by 13:30 (up or down), does the rest of the cash session keep going that way?
Seen on 2016-2025 four ways (rows 63, 300, 320, and the audit of rows 377 / 378, look 1039) and never on years it was not found on. This is ONE look at 2010-2016.
  The rule (fixed before the look; minute bars are stamped at their START, cv-118):
    M      = close of the 13:29 bar minus the open of the 09:30 bar, per the cash-session ADR20 known before the day
    strong = |M| in the top third of the prior 250 sessions (at least 100), causal
    trade  = on strong days, the open of the 13:30 bar, in M's direction, out at the open of the 15:55 bar; one trade a day
    counted: the mean after today's cost (1.5 points on today's cash-session ADR20, 698.2 points), above zero, one-sided, the larger of the day-block and month-block bootstrap p
  Verdict (frozen, as row 375): HELD ON 2010-2016 = mean > 0 and p <= 0.05 and both halves > 0 | POSITIVE, NOT CLEAR = mean > 0 otherwise | NOT SHOWN = mean <= 0
Stages: selftest | walks [n] | check (2016-25, outcomes already read by look 1039; writes this file's hash) | vault --user-go "<words>" (ONCE; refuses unless the check ran on this exact file)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/afternoon_carry_vault.py <stage>"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import higher_tf as HT  # noqa: E402  (rank_top, cash_index, _at: the pieces rows 377 / 378 were built and audited with)

L = HT.L
OUT = os.path.join(L.V.ROOT, 'scratch', 'edge_plan', 'afternoon_carry')
FAMILY, PREREG, CLAIM = 'afternoon_carry_20261207', 'docs/AFTERNOON_CARRY_VAULT_PREREG_20261207.md', 'afternoon_carry_20261207'
CALIB, VAULT = (HT.LO, HT.HI), ('2010-03-11', '2016-09-08')
HALF = {'calib': HT.HALF, 'vault': '2013-06-01'}
ERAS = {'calib': list(HT.ERAS), 'vault': [('2010-11', '2010-01-01', '2011-12-31'), ('2012-13', '2012-01-01', '2013-12-31'), ('2014-16', '2014-01-01', '2016-12-31')]}
C0, T_DEC, T_EXIT, ALPHA, Z80 = 570, 810, 955, 0.05, 0.8416
ADR_CASH_NOW, COST_PTS = 698.2, 1.5                                 # the cash-session ADR20 for the next session, nightly store through 2026-12-04 (look 1039); NOT the full-session 910.4
COST = COST_PTS / ADR_CASH_NOW
usd = lambda v: round(float(v) * ADR_CASH_NOW * 2, 2)               # noqa: E731  (cash-ADR20 units -> dollars on one MNQ today)


def file_hash():
    """This file and the modules its build and statistics run through (J238 optional 1)."""
    h = hashlib.sha256()
    for f in (os.path.abspath(__file__), *(os.path.join(HERE, n) for n in ('higher_tf.py', 'higher_tf_audit.py', 'screen_lib.py', 'other_markets_raw_move.py', 'opening_half_hour_vault.py'))):
        h.update(open(f, 'rb').read())
    return h.hexdigest()


# ---------------------------------------------------------------- pure pieces
def table(B, T):
    """One row a usable cash session: M (the day so far at 13:29's close), R (13:30 open to 15:55 open), R120 (to 15:30), all per ADR20; the causal rank of |M|."""
    D = T[T.usable & T.adr.notna()].reset_index()[['trade_date', 'adr']]; I = HT.cash_index(B); f = lambda m: np.full(len(D), m)   # noqa: E731
    o, pre, e, x, x2 = (HT._at(I, D.trade_date, f(m), c) for m, c in ((C0, 'open'), (T_DEC - 1, 'close'), (T_DEC, 'open'), (T_EXIT, 'open'), (T_DEC + 120, 'open')))
    D['M'], D['R'], D['R120'] = (pre - o) / D.adr, (x - e) / D.adr, (x2 - e) / D.adr
    D = D[np.isfinite(D.M) & np.isfinite(D.R) & (D.M != 0)].reset_index(drop=True); D['rank'] = HT.rank_top(D.M.to_numpy()); D['strong'] = D['rank'] >= 2 / 3
    return D


def verdict(mean, p, halves):
    if mean > 0 and p <= ALPHA and all(h is not None and h > 0 for h in halves):
        return 'HELD ON 2010-2016'
    return 'POSITIVE, NOT CLEAR' if mean > 0 else 'NOT SHOWN'


def ms(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return dict(n=int(len(x)), mean_adr=round(float(x.mean()), 5), se=round(float(x.std(ddof=1) / np.sqrt(len(x))), 5), usd=usd(x.mean())) if len(x) > 1 else dict(n=int(len(x)))


def second(B):
    """The second build, from pivot tables and an explicit ADR20 loop (higher_tf_audit's pieces, which share no code with `table`)."""
    import higher_tf_audit as HA
    T2, PO, PC = HA.my_sessions(B); rows = []
    for d in T2.index[T2.ok & T2.adr.notna()]:
        a = T2.adr.at[d]
        try:
            m = (PC.at[d, T_DEC - 1] - PO.at[d, C0]) / a; r = (PO.at[d, T_EXIT] - PO.at[d, T_DEC]) / a
        except KeyError:
            continue
        if np.isfinite(m) and np.isfinite(r) and m != 0:
            rows.append((d, m, r))
    S = pd.DataFrame(rows, columns=['trade_date', 'M', 'R']); S['rank'] = HA.my_rank(S.M)
    return S


def compare(D, S):
    a, b = S.set_index('trade_date'), D.set_index(pd.to_datetime(D.trade_date)); same = a.index.equals(b.index)
    bad = (0 if same else 1) + (int((~np.isclose(a.M, b.M)).sum() + (~np.isclose(a.R, b.R)).sum() + (np.nan_to_num(a['rank'], nan=-1) != np.nan_to_num(b['rank'], nan=-1)).sum()) if same else 0)
    return dict(days=len(b), rebuilt=len(a), same_days=bool(same), mismatches=int(bad))


def stats(D, win):
    s = np.sign(D.M).to_numpy(); g = s * D.R.to_numpy(); st = D.strong.to_numpy(); d = pd.to_datetime(D.trade_date); x = (g - COST)[st]; dx = d[st]
    r = L.one(x, dx.to_numpy(), HALF[win]); m = float(r['mean']); yr = dx.dt.year.to_numpy(); ranked = D['rank'].notna().to_numpy()
    res = dict(window=win, n=int(r['n']), mean_adr=round(m, 5), usd_today=usd(m), p_one=round(float(r['p_one']), 4), ci90_adr=[round(float(v), 5) for v in r['ci90']],
               halves=[None if h is None else round(float(h), 5) for h in r['halves']], found_80pct_adr=round(float(r['found_80pct']), 5), sd_adr=round(float(x.std(ddof=1)), 4),
               win_share=round(float((x > 0).mean()), 3), median_adr=round(float(np.median(x)), 5), verdict=verdict(m, float(r['p_one']), r['halves']) if win == 'vault' else 'in-sample reference (already seen; the frozen rule would read: ' + verdict(m, float(r['p_one']), r['halves']) + ')',
               eras=[dict(era=n_, **ms(x[((dx >= a) & (dx <= b)).to_numpy()])) for n_, a, b in ERAS[win]], by_year={int(y): [int((yr == y).sum()), round(float(x[yr == y].mean()), 4)] for y in sorted(set(yr))})
    o = (g - COST)[ranked & ~st]; e1, e2 = ms(x), ms(o); rng = np.random.default_rng(379)
    res['described'] = {
        'all ranked days (strong or not)': ms((g - COST)[ranked]), 'ordinary days (not strong), same clock': e2,
        'strong minus ordinary': dict(diff_adr=round(e1['mean_adr'] - e2['mean_adr'], 5), se=round(float(np.hypot(e1['se'], e2['se'])), 5)) if e2['n'] > 1 else None,
        'strong, held 120 minutes (to 15:30)': ms((s * D.R120.to_numpy() - COST)[st]), 'strong UP days (long)': ms((g - COST)[st & (s > 0)]), 'strong DOWN days (short)': ms((g - COST)[st & (s < 0)]),
        "NQ's plain move 13:30 to 15:55, all days (drift)": ms(D.R.to_numpy()), 'strong, at the cost THEN (1.5 points on that day\'s own ADR20)': ms((g - 6.0 / D.adr.to_numpy())[st]),
        'strong, before any cost': ms(g[st]), 'strong, without the best 20 trades': ms(np.sort(x)[:-20]) if len(x) > 40 else None,
        'strong days, a random side instead (mean of 400 draws)': round(float(np.mean([(rng.choice([-1.0, 1.0], st.sum()) * D.R.to_numpy()[st] - COST).mean() for _ in range(400)])), 5)}
    return res


def show(res):
    print(json.dumps({k: v for k, v in res.items() if k != 'described'}))
    for k, v in res['described'].items():
        print('  ', k, json.dumps(v))


# ---------------------------------------------------------------- stages
def load(win):
    a, b = CALIB if win == 'calib' else VAULT; B = L.load('NQ', a, b, vault=(win == 'vault')); td = pd.to_datetime(B.trade_date)
    assert td.min() >= pd.Timestamp(a) and td.max() <= pd.Timestamp(b) and td.max() <= pd.Timestamp(HT.HI)
    return B, L.sessions(B, mask=(B.et >= C0) & (B.et <= 959), min_bars=300)


def _log(tests, window, label, ref, notes):
    lk = L.log_look(dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/afternoon_carry_vault.py', prereg=PREREG, claimSlug=CLAIM, ref=ref, notes=notes))
    assert lk is not None, 'the look was not logged: nothing is read'
    return lk


def walks(n=60):
    """Memoryless random walks: the rule should read about minus the cost."""
    import tpo_value_edge_managed as M_
    per = []
    for sd in range(1300, 1300 + n):
        B = M_._fine(sd).reset_index(drop=True); D = table(B, L.sessions(B, mask=(B.et >= C0) & (B.et <= 959), min_bars=300)); st = D.strong.to_numpy()
        per.append(float((np.sign(D.M) * D.R)[st].mean()) if st.any() else np.nan)
    per = np.array(per); per = per[np.isfinite(per)]; print(f'walks {len(per)}: strong-day carry before cost, mean {per.mean():+.5f} ADR20, se over walks {per.std(ddof=1) / np.sqrt(len(per)):.5f}')


def check():
    """cv-111: the spend's own code path, end to end, on 2016-09..2025-05 (the outcomes the idea was found on, look 1039); the reference size; the power of the 2010-2016 look."""
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(_log(0, f'{CALIB[0]}..{CALIB[1]} NQ 1-min bars (already read by look 1039)', 'row 379 check (cv-111): the 2010-2016 code path end to end on 2016-2025, the reference size and the power',
                                     'register row 379 check', {'in_sample': True})))
    print('look', open(mk).read().strip(), flush=True)
    B, T = load('calib'); D = table(B, T); cmp_ = compare(D, second(B)); print('second method:', json.dumps(cmp_), flush=True); assert cmp_['mismatches'] == 0
    res = stats(D, 'calib'); show(res); D.to_parquet(os.path.join(OUT, 'calib_days.parquet'))                         # J238 optional 2: the verdict and the parquet write run here too
    cal = pd.read_parquet(os.path.join(L.V.STITCHED, 'roll_NQ.parquet'), columns=['trade_date', 'thin_front']); cd = pd.to_datetime(cal.trade_date)
    nv = int(((cd >= VAULT[0]) & (cd <= VAULT[1]) & ~cal.thin_front.astype(bool)).sum()); n_est = max(1, round((nv - 120) / 3)); se = res['sd_adr'] / np.sqrt(n_est); mu = res['mean_adr']
    from scipy.stats import norm
    zc = norm.ppf(1 - ALPHA); pw = dict(vault_sessions_in_the_calendar=nv, strong_trades_est=int(n_est), se_adr_est=round(float(se), 5), finds_80pct_adr=round(float((zc + Z80) * se), 5), finds_80pct_usd=usd((zc + Z80) * se),
                                        chance_p_under_005_if_as_seen=round(float(1 - norm.cdf(zc - mu / se)), 3), if_half=round(float(1 - norm.cdf(zc - mu / 2 / se)), 3), if_a_third=round(float(1 - norm.cdf(zc - mu / 3 / se)), 3),
                                        chance_positive_if_nothing_is_there=0.5, note='HELD also needs both halves positive: these odds are a little high')
    print('POWER on 2010-2016:', json.dumps(pw))
    json.dump(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), second=cmp_, calib=res, power=pw, look=open(mk).read().strip()), open(os.path.join(OUT, 'check.json'), 'w'), indent=1, default=str)


def vault(user_go):
    """The 2010-2016 history, ONCE: the look is logged before a single vault bar is loaded."""
    os.makedirs(OUT, exist_ok=True); rp, lk, ck = os.path.join(OUT, 'vault_result.json'), os.path.join(OUT, 'look_vault.txt'), os.path.join(OUT, 'check.json')
    if os.path.exists(rp):
        sys.exit('the 2010-2016 history was already opened for the afternoon carry-on (' + rp + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    if not os.path.exists(ck) or json.load(open(ck))['hash'] != file_hash():
        sys.exit('refused: run the check stage on this exact file first (cv-111)')
    look = int(open(lk).read()) if os.path.exists(lk) else _log(1, f'{VAULT[0]}..{VAULT[1]} NQ 1-min bars (vault)', 'row 379: the afternoon carry-on (a strong day so far at 13:30, held to 15:55) on the 2010-2016 vault, ONE look',
                                                                'register row 379 vault', {'user_go': user_go, 'vault': True})
    open(lk, 'w').write(str(look)); print('look', look, flush=True)
    B, T = load('vault'); D = table(B, T); cmp_ = compare(D, second(B)); print('second method:', json.dumps(cmp_), flush=True)
    assert cmp_['mismatches'] == 0, 'the two builds differ: no result is computed'
    res = stats(D, 'vault'); res.update(look=look, user_go=user_go, second=cmp_); D.to_parquet(os.path.join(OUT, 'vault_days.parquet')); json.dump(res, open(rp, 'w'), indent=1, default=str); show(res)


def selftest():
    d = pd.Timestamp('2014-07-10'); mins = np.arange(570, 960)
    B = pd.DataFrame({'trade_date': d, 'et': mins, 'open': 1000.0 + mins, 'close': 1001.0 + mins}); T = pd.DataFrame({'trade_date': [d], 'adr': [100.0], 'usable': [True]}).set_index('trade_date')
    D = table(B, T); assert len(D) == 1 and np.isclose(D.M[0], (1001 + 809 - 1570) / 100) and np.isclose(D.R[0], (955 - 810) / 100) and np.isclose(D.R120[0], 1.2)   # 1 the day so far ends at 13:29's close; 13:30 open to 15:55 open
    Bd = B.assign(open=3000.0 - mins, close=2999.0 - mins); Dd = table(Bd, T); assert Dd.M[0] < 0 and np.isclose(np.sign(Dd.M[0]) * Dd.R[0], 1.45)                     # 2 a falling day that keeps falling pays the short
    assert len(table(B[B.et != T_EXIT], T)) == 0 and len(table(B[B.et != T_DEC - 1], T)) == 0                                                                        # 3 a missing decision or exit bar drops the day
    assert len(table(B, T.assign(usable=False))) == 0 and np.isnan(D['rank'][0]) and not D.strong[0]                                                                  # 4 unusable sessions never enter; no rank before 100 sessions
    assert verdict(0.03, 0.04, [0.01, 0.05]) == 'HELD ON 2010-2016' and verdict(0.03, 0.04, [-0.01, 0.07]) == 'POSITIVE, NOT CLEAR' and verdict(0.03, 0.06, [0.01, 0.05]) == 'POSITIVE, NOT CLEAR' \
        and verdict(-0.001, 0.9, [0.01, -0.02]) == 'NOT SHOWN'                                                                                                           # 5 the frozen verdict
    assert abs(COST - 1.5 / 698.2) < 1e-12 and usd(COST) == 3.0                                                                                                        # 6 the cost is 3 dollars on one MNQ
    n = 130; dates = pd.bdate_range('2014-01-02', periods=n); rng = np.random.default_rng(1); mv = rng.normal(0, 40, n); mv[-1] = 500.0
    Bs = pd.concat([pd.DataFrame({'trade_date': dd, 'et': mins, 'open': 5000.0 + (mins - 570) * m_ / 240, 'close': 5000.0 + (mins - 569) * m_ / 240}) for dd, m_ in zip(dates, mv)], ignore_index=True)
    Ts = pd.DataFrame({'adr': 100.0, 'usable': True}, index=pd.Index(dates, name='trade_date')); Ds = table(Bs, Ts)
    assert len(Ds) == n and Ds['rank'].isna().sum() == 100 and Ds['rank'].iloc[-1] == 1.0 and bool(Ds.strong.iloc[-1])                                              # 7 the largest move ranks at the top, from the 101st session on
    print('selftest: 7 cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if st == 'vault':
        vault(sys.argv[sys.argv.index('--user-go') + 1] if '--user-go' in sys.argv else '')
    elif st == 'walks':
        walks(int(sys.argv[2]) if len(sys.argv) > 2 else 60)
    else:
        {'selftest': selftest, 'check': check}[st]()
