"""Register row 375: ONE look at the 2010-2016 history (the vault) for the 'with the break' lean (user's go 2026-12-07 15:12: "Do the look").
Three described leans from 2016-09..2025-05, each the SAME entry as a fade of a tested edge, taken the OTHER way (with the break), first passage 0.15 of
ADR20 each way, one micro, costs taken (rows 366 / 83 / 369; their own code, imported, not rewritten, hr-022):
  A1 row 366: later tests of a known edge, the 4th test on (edge_retest: uniq(num >= 4))                  2016-25 +$19.85 on 1,207
  A2 row 83:  later tests after the OTHER edge of the same range was tested and held (edge_balance 'both')   2016-25 +$24.94 on 868
  A3 row 369: the far side of the range beside a same-day single print (single_print P2x)                   2016-25 +$21.04 on 1,484
POOLED (the one counted test): A1, A2, A3 together, one entry bar and side once (A1 first, then A2, then A3). Plan: docs/BREAK_LEAN_VAULT_PREREG_20261207.md.
Stages: selftest | dryrun | check (2016-25, outcomes already read; must reproduce the three saved sets exactly) | vault --user-go "<words>" (ONCE)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_lean_vault.py <stage>"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edge_balance as EB  # noqa: E402
import single_print as SP  # noqa: E402

ER, TV, FB, GS, L, V, M = EB.ER, EB.TV, EB.FB, EB.GS, EB.L, EB.V, EB.M
sys.path.insert(0, os.path.join(V.ROOT, 'scripts', 'quant'))
import validate as VAL  # noqa: E402

OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'break_lean_vault')
FAMILY, PREREG, CLAIM = 'break_lean_vault_20261207', 'docs/BREAK_LEAN_VAULT_PREREG_20261207.md', 'break_lean_vault_20261207'
CALIB, VAULT = (TV.LO, TV.HI), ('2010-03-11', '2016-09-08')
HALF = {'calib': TV.HALF, 'vault': '2013-06-01'}
ERAS = {'calib': [(e[0], e[1], e[2]) for e in FB.ERAS], 'vault': [('2010-11', '2010-01-01', '2011-12-31'), ('2012-13', '2012-01-01', '2013-12-31'), ('2014-16', '2014-01-01', '2016-12-31')]}
ARMS = ('A1', 'A2', 'A3')
NAME = {'A1': 'row 366: 4th test on, with the break', 'A2': 'row 83: after the other edge held, with the break', 'A3': "row 369: the far side beside a single print, with the break"}
SAVED_USD = {'A1': 19.85, 'A2': 24.94, 'A3': 21.04}
SAVED_N = {'A1': 1207, 'A2': 868, 'A3': 1484}
ALPHA, Z80 = 0.05, 0.8416
COST_TICKS = FB.COST_PTS * 4                                                        # 1.5 points = 6 ticks: the cost as it was then, described only
usd = ER.usd


def file_hash():
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()


# ---------------------------------------------------------------- pure pieces
def pool(arms):
    """Pure. arms: {name: DataFrame with ns, side}. One entry bar and side once, the first arm in ARMS order keeps it."""
    P = pd.concat([arms[a].assign(arm=a, _o=i) for i, a in enumerate(ARMS) if a in arms and len(arms[a])], ignore_index=True)
    return P.sort_values(['_o', 'ns'], kind='stable').drop_duplicates(['ns', 'side'], keep='first').drop(columns='_o').sort_values('ns', kind='stable').reset_index(drop=True)


def verdict(r):
    """Frozen (prereg section 4). r: mean (after cost, ADR20 units), p_one, halves."""
    both = all(h is not None and h > 0 for h in r['halves'])
    if r['mean'] > 0 and r['p_one'] <= ALPHA and both:
        return 'HELD ON 2010-2016'
    if r['mean'] > 0:
        return 'POSITIVE, NOT CLEAR'
    return 'NOT SHOWN'


# ---------------------------------------------------------------- outcome-carrying build (only after a look is logged)
def load(win):
    a, b = CALIB if win == 'calib' else VAULT
    B = L.load('NQ', a, b, vault=(win == 'vault')); Vv = GS.volumes('NQ', a, b)
    td = pd.to_datetime(B.trade_date); assert td.min() >= pd.Timestamp(a) and td.max() <= pd.Timestamp(b) and td.max() <= pd.Timestamp(TV.HI)
    return B, Vv


def _with(Y, ns):
    """The 'with the break' side of each scored row: the other-way columns become the trade."""
    return Y.assign(ns=ns, side=-Y.f, gross=Y.m_gross, pnl=Y.m_pnl, why=Y.m_why, fade_gross=Y.gross)


def build(B, Vv, check=True):
    """Rows 366 / 83 (cash bars) and 369 (all-hours bars) exactly as their own scripts build them; returns the scored rows per arm and the frames for the audit."""
    Z = GS.cash(B, Vv); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); D = TV.day_table(Z, T); R = FB.refs(B, Z, T)
    X = ER.find_all(Z, D, R, T, check=check); Y = ER.score(Z, X); zns = Z.ns.to_numpy()
    A1 = ER.uniq(Y[Y.num >= 4]); Ys = EB.add_state(Z, D, Y); A2 = ER.uniq(Ys[Ys.both])
    B2 = B[(B.et < 1020) | (B.et >= 1080)].reset_index(drop=True); T2 = L.sessions(B2, mask=(B2.et >= FB.C0) & (B2.et <= FB.C1), min_bars=300)
    S, X3 = SP.find_all(B2, T2, check=check); Y3 = SP.score(B2, X3); U = SP.uniq(Y3); A3 = U[U.kind == 'P2x']
    arms = {'A1': _with(A1, zns[A1.ie.to_numpy()]), 'A2': _with(A2, zns[A2.ie.to_numpy()]), 'A3': _with(A3, B2.ns.to_numpy()[A3.ie.to_numpy()])}
    et_of = dict(zip(B.ns.to_numpy(), B.et.to_numpy()))
    for a in ARMS:
        e = np.array([et_of[n] for n in arms[a].ns.to_numpy()]); arms[a]['entry_et'] = e; arms[a]['cash'] = (e >= FB.C0) & (e <= FB.C1)
    return arms, dict(Z=Z, B2=B2, Y=Y, Y3=Y3, strips=len(S))


def audit_all(fr):
    """Rebuilds every result of the scored rows the arms come from (fade and with-break), by edge_retest._exit_second / single_print.audit_frame."""
    b1, n1 = ER.audit_frame(fr['Z'], fr['Y']); b3, n3 = SP.audit_frame(fr['B2'], fr['Y3'])
    return int(b1 + b3), int(n1 + n3)


# ---------------------------------------------------------------- statistics
def desc(A, win):
    if len(A) < 20:
        return dict(n=int(len(A)), note='under 20: count only')
    net = A.gross.to_numpy() - FB.COST_NOW; then = A.gross.to_numpy() - COST_TICKS / A.adr.to_numpy()
    return dict(n=int(len(A)), days=int(A.trade_date.nunique()), with_break_won=round(float((A.why == 'target').mean()), 3), with_break_lost=round(float((A.why == 'stop').mean()), 3),
                usd=usd(net.mean()), usd_at_the_cost_then=usd(then.mean()), fade_usd=usd((A.fade_gross - FB.COST_NOW).mean()))


def stats(arms, win):
    P = pool(arms); half = HALF[win]; d = pd.to_datetime(P.trade_date)
    r = L.summary(P.gross.to_numpy(), np.full(len(P), FB.COST_NOW), P.trade_date.to_numpy(), half, (), P.adr.to_numpy(), None)
    daily = (P.gross - FB.COST_NOW).groupby(d).sum().to_numpy()
    res = dict(window=list(CALIB if win == 'calib' else VAULT), pooled=dict(verdict=verdict(r), n=int(len(P)), days=int(d.nunique()), usd=usd(r['mean']), net_adr=round(float(r['mean']), 5), p=round(float(r['p_one']), 4),
                                                                      ci90_usd=[usd(x) for x in r['ci90']], halves_usd=[None if h is None else usd(h) for h in r['halves']], half_split=half,
                                                                      finds_80pct_usd=usd(r['found_80pct']), se_usd=usd(r['se']), cross_check_stationary_boot_p_daily_sums=round(VAL.stationary_boot_p(daily), 4),
                                                                      with_break_won=round(float((P.why == 'target').mean()), 3), usd_at_the_cost_then=usd((P.gross - COST_TICKS / P.adr).mean()),
                                                                      from_arm={a: int((P.arm == a).sum()) for a in ARMS}))
    D_ = {f'{a} {NAME[a]}': desc(arms[a], win) for a in ARMS}
    D_.update({f'pooled {e[0]}': desc(P[((d >= e[1]) & (d <= e[2])).to_numpy()], win) for e in ERAS[win]})
    for a in ARMS:
        y = pd.to_datetime(arms[a].trade_date); D_.update({f'{a} {e[0]}': desc(arms[a][((y >= e[1]) & (y <= e[2])).to_numpy()], win) for e in ERAS[win]})
    D_['pooled, entry in cash hours'] = desc(P[P.cash], win); D_['pooled, entry in Globex'] = desc(P[~P.cash], win)
    D_['pooled, with the break is a short'] = desc(P[P.side == -1], win); D_['pooled, with the break is a long'] = desc(P[P.side == 1], win)
    D_['pooled, by year'] = {str(k): [v[0], usd(v[1] - FB.COST_NOW)] for k, v in r['by_year'].items()}
    res['described'] = D_
    return res, P


def show(res):
    p = res['pooled']; print('POOLED', json.dumps(p))
    for k, v in res['described'].items():
        print(' ', k, json.dumps(v))


def pool_second(arms):
    """Second method for the pooling: a plain Python set walk in ARMS order. Returns the (ns, side, arm) kept."""
    seen, out = set(), []
    for a in ARMS:
        for n, s in zip(arms[a].ns.to_numpy(), arms[a].side.to_numpy()):
            if (int(n), int(s)) not in seen:
                seen.add((int(n), int(s))); out.append((int(n), int(s), a))
    return sorted(out)


def _check_pool(arms, P):
    a = sorted(zip(P.ns.astype(int), P.side.astype(int), P.arm)); b = pool_second(arms); assert a == b, 'pooling: the two methods differ'
    return len(b)


# ---------------------------------------------------------------- stages
def selftest():
    mk = lambda ns, side: pd.DataFrame({'ns': ns, 'side': side, 'x': range(len(ns))})               # noqa: E731
    arms = {'A1': mk([10, 20], [1, -1]), 'A2': mk([20, 20, 30], [-1, 1, 1]), 'A3': mk([30, 40, 10], [1, -1, -1])}
    P = pool(arms); assert len(P) == 6, len(P)                                                        # 1 (20,-1) in A1 and A2 counts once; (30,1) in A2 and A3 once; (10,-1) differs from (10,1)
    assert P[(P.ns == 20) & (P.side == -1)].arm.tolist() == ['A1'] and P[(P.ns == 30) & (P.side == 1)].arm.tolist() == ['A2']    # 2 the earlier arm keeps a shared entry
    assert _check_pool(arms, P) == 6                                                                  # 3 the second method agrees
    assert pool({'A1': mk([], []), 'A2': mk([5], [1]), 'A3': mk([5], [1])}).arm.tolist() == ['A2']    # 4 an empty arm is skipped
    assert verdict(dict(mean=0.01, p_one=0.04, halves=[0.01, 0.02])) == 'HELD ON 2010-2016'            # 5 the frozen verdict order
    assert verdict(dict(mean=0.01, p_one=0.04, halves=[0.01, -0.02])) == 'POSITIVE, NOT CLEAR'         # 6 a negative half stops a hold
    assert verdict(dict(mean=0.01, p_one=0.06, halves=[0.01, 0.02])) == 'POSITIVE, NOT CLEAR'          # 7 p above 0.05
    assert verdict(dict(mean=-0.001, p_one=0.9, halves=[0.01, -0.02])) == 'NOT SHOWN'                  # 8 below zero
    Y = pd.DataFrame({'f': [1, -1], 'm_gross': [0.1, -0.2], 'm_pnl': [5, -9], 'm_why': ['target', 'stop'], 'gross': [-0.1, 0.2]}); W = _with(Y, np.array([7, 8]))
    assert W.side.tolist() == [-1, 1] and W.gross.tolist() == [0.1, -0.2] and W.why.tolist() == ['target', 'stop'] and W.fade_gross.tolist() == [-0.1, 0.2]   # 9 the with-break side is the other-way columns
    print('selftest: 9 cases pass')


def dryrun():
    """Made-up random walks through the full build, pooling, audit and statistics (nothing saved). The with-break trade should read about zero before costs."""
    AR, bad, n = {a: [] for a in ARMS}, 0, 0
    for seed in (900, 901, 902, 903):
        B = M._fine(seed).reset_index(drop=True); rng = np.random.default_rng(seed); Vv = pd.DataFrame({'ns': B.ns, 'vol': rng.integers(50, 500, len(B)).astype(float)})
        arms, fr = build(B, Vv); b, k = audit_all(fr); bad += b; n += k
        for a in ARMS:
            AR[a].append(arms[a].assign(trade_date=arms[a].trade_date + pd.Timedelta(days=400 * (seed - 900)), ns=arms[a].ns + (seed - 900) * 10 ** 17))
    arms = {a: pd.concat(AR[a], ignore_index=True) for a in ARMS}; res, P = stats(arms, 'calib'); _check_pool(arms, P); show(res)
    print('second method: results rebuilt', n, 'mismatches', bad, '| gross before costs, share of the distance:', {a: round(float((arms[a].pnl / arms[a].d).mean()), 4) for a in ARMS}); assert bad == 0
    print('dryrun ok (made-up walks; nothing saved)')


def check():
    """cv-111: the spend's own code path on 2016-09..2025-05 (outcomes already read by rows 366 / 83 / 369): each arm must equal its saved set row for row."""
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=FAMILY, dataWindow=f'{CALIB[0]}..{CALIB[1]} NQ 1-min bars (already read by rows 366 / 83 / 369; end-to-end check of the vault code path)', kind='EXPLORE', tests=0,
                             label='row 375 check (cv-111): the 2010-2016 code path end to end on 2016-2025, equality with the saved sets of rows 366 / 83 / 369, and the pooled power',
                             script='scripts/edge_plan/break_lean_vault.py', prereg=PREREG, claimSlug=CLAIM, ref='register row 375 check', notes={'equality_check': True}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(mk, 'w').write(str(lk))
    print('look', open(mk).read().strip(), flush=True)
    B, Vv = load('calib'); arms, fr = build(B, Vv); b, n = audit_all(fr); print('second method: results rebuilt', n, 'mismatches', b, flush=True); assert b == 0
    saved = {'A1': ER.uniq((lambda S: S[S.num >= 4])(pd.read_parquet(os.path.join(ER.OUT, 'scored.parquet')))),
             'A2': ER.uniq((lambda S: S[S.both])(pd.read_parquet(os.path.join(EB.OUT, 'scored.parquet')))),
             'A3': (lambda U: U[U.kind == 'P2x'])(SP.uniq(pd.read_parquet(os.path.join(SP.OUT, 'scored.parquet'))))}
    key = ['trade_date', 'ie', 'f', 'num', 'kind']; eq = {}
    for a in ARMS:
        x = arms[a].sort_values(key, kind='stable').reset_index(drop=True); y = saved[a].sort_values(key, kind='stable').reset_index(drop=True)
        same = len(x) == len(y) == SAVED_N[a] and all((x[c].astype(str).to_numpy() == y[c].astype(str).to_numpy()).all() for c in key) and (x.pnl.to_numpy() == y.m_pnl.to_numpy()).all() and (x.why.to_numpy() == y.m_why.to_numpy()).all()
        u = usd((x.gross - FB.COST_NOW).mean()); eq[a] = dict(n=len(x), saved_n=len(y), identical=bool(same), usd=u, saved_usd=SAVED_USD[a]); print(a, eq[a], flush=True); assert same and abs(u - SAVED_USD[a]) < 0.006, a
    res, P = stats(arms, 'calib'); n_pool = _check_pool(arms, P); show(res)
    cy = (pd.Timestamp(CALIB[1]) - pd.Timestamp(CALIB[0])).days; vy = (pd.Timestamp(VAULT[1]) - pd.Timestamp(VAULT[0])).days; se_v = res['pooled']['se_usd'] * np.sqrt(cy / vy)
    from scipy.stats import norm
    zc = norm.ppf(1 - ALPHA); mu = res['pooled']['usd']
    pw = dict(se_usd_on_the_vault_est=round(float(se_v), 2), finds_80pct_usd=round(float((zc + Z80) * se_v), 2),
              chance_p_under_005_if_the_lead_is_true=round(float(1 - norm.cdf(zc - mu / se_v)), 3), if_half_the_lead=round(float(1 - norm.cdf(zc - mu / 2 / se_v)), 3),
              chance_positive_if_true=round(float(norm.cdf(mu / se_v)), 3), chance_positive_if_half=round(float(norm.cdf(mu / 2 / se_v)), 3), note='halves must also be positive for HELD: these odds are a little high')
    print('POWER on the vault (scaled by calendar length):', json.dumps(pw))
    json.dump(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), equal=eq, pooled_n=n_pool, calib=res, power=pw, look=open(mk).read().strip()), open(os.path.join(OUT, 'check.json'), 'w'), indent=1, default=str)


def vault(user_go):
    """The 2010-2016 history, ONCE: the look is logged before a single vault bar is loaded."""
    os.makedirs(OUT, exist_ok=True); rp, lk = os.path.join(OUT, 'vault_result.json'), os.path.join(OUT, 'look_vault.txt')
    if os.path.exists(rp):
        sys.exit('the 2010-2016 history was already opened for this lean (' + rp + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    ck = os.path.join(OUT, 'check.json')
    if not os.path.exists(ck) or json.load(open(ck))['hash'] != file_hash():
        sys.exit('refused: run the check stage on this exact file first (cv-111)')
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family=FAMILY, dataWindow=f'{VAULT[0]}..{VAULT[1]} NQ 1-min bars (vault)', kind='EXPLORE', tests=1,
                           label="row 375: the 'with the break' lean (rows 366 / 83 / 369 pooled) on the 2010-2016 vault, ONE look", script='scripts/edge_plan/break_lean_vault.py',
                           prereg=PREREG, claimSlug=CLAIM, ref='register row 375 vault', notes={'user_go': user_go, 'vault': True}))
    assert look is not None, 'the look was not logged: nothing is read'; open(lk, 'w').write(str(look)); print('look', look, flush=True)
    B, Vv = load('vault'); arms, fr = build(B, Vv); b, n = audit_all(fr); print('second method: results rebuilt', n, 'mismatches', b, flush=True)
    res, P = stats(arms, 'vault'); res['pool_second_method'] = _check_pool(arms, P); res['audit'] = dict(results_rebuilt=n, mismatches=b); res['look'] = look; res['user_go'] = user_go; res['strips'] = fr['strips']
    P.to_parquet(os.path.join(OUT, 'vault_pooled.parquet')); json.dump(res, open(rp, 'w'), indent=1, default=str); show(res); assert b == 0


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if st == 'vault':
        go = sys.argv[sys.argv.index('--user-go') + 1] if '--user-go' in sys.argv else ''
        vault(go)
    else:
        {'selftest': selftest, 'dryrun': dryrun, 'check': check}[st]()
