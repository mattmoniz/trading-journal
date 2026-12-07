"""Row 347 addendum 5 (docs/SIZE_ON_PROVEN_TRADES_PREREG_20261206.md section 15): the whole prop program over three years, the break trade against
the strong open. Buy an evaluation; when it fails buy another; when it passes trade the funded account and request payouts by the rule; when the funded
account is lost buy another evaluation. PLANNING ARITHMETIC: no counted test, in-sample earnings, help-page rules (unconfirmed by the user).
The evaluation is opening_half_hour_prop.run_path's race and the funded account is funded_payouts.run's, both re-used as the audit's reference.
Stages:  selftest  made-up numbers only.     run  logs the look FIRST, then the table.     audit  plain recounts.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/prop_program.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    sys.path.insert(0, _p)
import funded_payouts as FP  # noqa: E402               the funded account's rules and plan sizes (section 14)
import opening_half_hour_prop as PR  # noqa: E402        the evaluation race (audit reference)
import opening_half_hour_prop_plans as PP  # noqa: E402  loss limit and target by plan
import opening_half_hour_sealed as S  # noqa: E402       log_look
import size_on_proven as SP  # noqa: E402                the session table of the two saved books

OUT, FAMILY, PREREG, SCRIPT = FP.OUT, FP.FAMILY, SP.PREREG, 'scripts/edge_plan/prop_program.py'
H, PATHS, BLOCK, SEED = 756, 4000, 20, 347_505
ARMS = {'strong open': ((1, 0), (1, 0)), 'break and run': ((0, 1), (0, 1)), 'both': ((1, 1), (1, 1)), 'strong open, then both once funded': ((1, 0), (1, 1))}   # (evaluation, funded) contracts
RULES = (('pro', 1.0), ('pro', 1.5), ('flex', 1.0)); SIZES = ('50K', '100K', '150K')
WORLDS = (('edge as on 2016-2025', 'all', 0.0), ('sessions of 2023-25 only', 'late', 0.0), ('half the edge', 'all', 0.5), ('no edge', 'all', 1.0))


def program(XE, XF, stop_e, stop_f, size, plan, mult, strict, rebuy=True, start_funded=False):
    """XE / XF: paths x sessions of dollars while in an evaluation / while funded. Returns per-path totals."""
    P = FP.SIZES[size]; start, limit = P['start'], P['limit']; target = PP.PLANS[size][1]; assert PP.PLANS[size][0] == limit
    trail_end, lock_at, cushion = start + limit + 100.0, start + 100.0, mult * limit; n, T = XE.shape; no = np.zeros(n, bool)
    fu = np.full(n, bool(start_funded)); alive = np.ones(n, bool); eb = np.zeros(n); ebest = np.zeros(n)
    bal = np.full(n, start); best = bal.copy(); floor = np.full(n, start - limit); locked = np.zeros(n, bool); q = np.zeros(n); cyc = np.zeros(n); big = np.zeros(n); npay = np.zeros(n, int)
    tot = np.zeros(n); paid_1y = np.zeros(n); evals = np.where(fu, 0, 1); passes = np.zeros(n, int); lostf = np.zeros(n, int); live = np.zeros(n, int); pays = np.zeros(n, int)
    nfirst = ~fu; first_out = np.zeros(n, int); first_end = np.full(n, -1); f_lost = np.full(n, -1); f_pay = np.full(n, -1); f_live = np.full(n, -1)
    for t in range(T):
        ev = alive & ~fu; fd = alive & fu
        edead = ev & (eb - (ebest - limit) < stop_e) if strict else no                                 # the evaluation: no room for the day's stop
        ea = ev & ~edead; eb = np.where(ea, eb + XE[:, t], eb); efail = edead | (ea & (eb <= ebest - limit)); epass = ea & ~efail & (eb >= target)
        ebest = np.where(ea & ~efail & ~epass, np.maximum(ebest, eb), ebest)
        fdead = fd & (bal - floor < stop_f) if strict else no                                          # the funded account, as funded_payouts.run
        on = fd & ~fdead; x = np.where(on, XF[:, t], 0.0); bal = bal + x; d2 = on & (bal <= floor); on = on & ~d2; flost = fdead | d2
        best = np.where(on, np.maximum(best, bal), best); locked = locked | (on & ~locked & (best > trail_end)); floor = np.where(fd, np.where(locked, lock_at, best - limit), floor)
        q = q + (on & (x >= P['day_min'])); cyc = cyc + x; big = np.maximum(big, x)
        if plan == 'flex':
            amt = np.minimum(np.minimum(P['flex_cap'], FP.FLEX_SHARE * (bal - start)), bal - lock_at - cushion); ok = on & (q >= FP.FLEX_DAYS) & (cyc > 0) & (amt >= FP.MIN_PAY)
        else:
            amt = np.minimum(np.where(npay == 0, P['cap1'], P['cap2']), bal - np.maximum(trail_end, lock_at + cushion)); ok = on & (cyc >= P['goal']) & (big <= FP.PRO_BIG * cyc) & (amt >= FP.MIN_PAY)
        a = np.where(ok, amt, 0.0); bal = bal - a; tot = tot + FP.SPLIT * a; npay = npay + ok; pays = pays + ok; locked = locked | ok; floor = np.where(fd & locked, lock_at, floor)
        q[ok] = 0; cyc[ok] = 0; big[ok] = 0; moved = (ok & (npay >= FP.FLEX_MAX)) if plan == 'flex' else no
        f_pay[ok & (f_pay < 0)] = t; f_lost[flost & (f_lost < 0)] = t; f_live[moved & (f_live < 0)] = t
        first_out[nfirst & efail] = -1; first_out[nfirst & epass] = 1; first_end[nfirst & (efail | epass)] = t; nfirst = nfirst & ~(efail | epass)
        passes = passes + epass; lostf = lostf + flost; live = live + moved
        bal = np.where(epass, start, bal); best = np.where(epass, start, best); floor = np.where(epass, start - limit, floor); locked = locked & ~epass      # a new funded account
        q[epass] = 0; cyc[epass] = 0; big[epass] = 0; npay[epass] = 0
        back = efail | flost | moved; fu = (fu | epass) & ~back                                        # the account ended: a new evaluation the next session
        if rebuy:
            evals = evals + (back & (t < T - 1)); eb[back] = 0.0; ebest[back] = 0.0
        else:
            alive = alive & ~back
        if t == 251:
            paid_1y = tot.copy()
    return dict(paid_1y=paid_1y, paid_end=tot, evals=evals, passes=passes, lostf=lostf, live=live, pays=pays, first_out=first_out, first_end=first_end, f_lost=f_lost, f_pay=f_pay, f_live=f_live)


def plain(xe, xf, stop_e, stop_f, size, plan, mult, strict):
    """ONE path, written from section 15's words (not from program). Returns (dollars to the trader, evaluations bought, passed, funded accounts lost)."""
    P = FP.SIZES[size]; limit, target = PP.PLANS[size]; start = P['start']; T = len(xe); paid = 0.0; evals = 1; passed = 0; lost = 0; funded = False; bal = best = 0.0
    for t in range(T):
        ended = False
        if not funded:
            if strict and bal - (best - limit) < stop_e:
                ended = True
            else:
                bal += xe[t]
                if bal <= best - limit:
                    ended = True
                elif bal >= target:
                    passed += 1; funded = True; fbal = fbest = start; floor = start - limit; locked = False; q = 0; cyc = 0.0; big = 0.0; npay = 0
                    continue
                else:
                    best = max(best, bal)
        elif strict and fbal - floor < stop_f:
            ended = True; lost += 1
        else:
            x = xf[t]; fbal += x
            if fbal <= floor:
                ended = True; lost += 1
            else:
                fbest = max(fbest, fbal); locked = locked or fbest > start + limit + 100.0; floor = start + 100.0 if locked else fbest - limit
                q += int(x >= P['day_min']); cyc += x; big = max(big, x)
                if plan == 'flex':
                    amt = min(P['flex_cap'], 0.5 * (fbal - start), fbal - (start + 100.0) - mult * limit); ok = q >= 5 and cyc > 0 and amt >= 500.0
                else:
                    amt = min(P['cap1'] if npay == 0 else P['cap2'], fbal - max(start + limit + 100.0, start + 100.0 + mult * limit)); ok = cyc >= P['goal'] and big <= 0.4 * cyc and amt >= 500.0
                if ok:
                    fbal -= amt; paid += 0.9 * amt; npay += 1; locked = True; floor = start + 100.0; q = 0; cyc = 0.0; big = 0.0; ended = plan == 'flex' and npay >= 5
        if ended:
            funded = False; bal = best = 0.0; evals += int(t < T - 1)
    return paid, evals, passed, lost


def world_xy(D, info, which, cut):
    m = np.asarray(D.index >= pd.Timestamp(SP.LATE)) if which == 'late' else np.ones(len(D), bool)
    return (D.so.to_numpy(float) - cut * info['so_usd'] * D.n_so.to_numpy(float))[m], (D.br.to_numpy(float) - cut * info['br_usd'] * D.n_br.to_numpy(float))[m]


def draw(L, rng, paths=PATHS):
    nb = -(-H // BLOCK); st = rng.integers(0, L - BLOCK + 1, (paths, nb)); return (st[:, :, None] + np.arange(BLOCK)[None, None, :]).reshape(paths, -1)[:, :H]


def arm_x(so, br, ix, info, arm):
    (es, eb), (fs, fb) = ARMS[arm]; sx, bx = so[ix], br[ix]
    return es * sx + eb * bx, fs * sx + fb * bx, es * SP.SO_STOP + eb * info['br_stop_day'], fs * SP.SO_STOP + fb * info['br_stop_day']


def summ(r):
    p = r['paid_end']; ev = float(r['evals'].mean())
    return dict(paid_1y=float(r['paid_1y'].mean()), paid_3y=float(p.mean()), paid_3y_median=float(np.median(p)), paid_any=float((p > 0).mean()), evals=ev, passes=float(r['passes'].mean()),
                funded_lost=float(r['lostf'].mean()), live=float(r['live'].mean()), payouts=float(r['pays'].mean()), per_eval=float(p.mean()) / ev, first_pass=float((r['first_out'] == 1).mean()),
                first_undecided=float((r['first_out'] == 0).mean()))


def tie(pa, ea, ps, es):
    """The evaluation price at which arm a (paid pa, evaluations ea) nets the same as arm s. Returns (text, price or None)."""
    if pa >= ps and ea <= es:
        return 'nets more at any price', None
    if pa <= ps and ea >= es:
        return 'nets less at any price', None
    f = (pa - ps) / (ea - es); return (f'nets more while an evaluation costs under {f:,.0f}' if pa > ps else f'nets more only if an evaluation costs over {f:,.0f}'), f


def key(*a):
    return '|'.join(str(v) for v in a)


def look():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_program.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{SP.LO}..{SP.HI} NQ, session dollars of the saved strong-open and break books (bootstrap)', kind='EXPLORE', tests=0,
                                                 label='row 347 addendum 5: the whole prop program over three years, the break trade against the strong open (planning arithmetic)', script=SCRIPT, prereg=PREREG,
                                                 claimSlug=FAMILY, ref=f'{FAMILY}_program', notes='4 arms x 3 sizes x 3 payout rules x 4 worlds; help-page rules, unconfirmed by the user; no significance claimed'))) + '\n')
    print('look', open(mk).read().strip(), flush=True)


def run():
    look(); D, info = SP.days(); res = {}; so_name = 'strong open'
    print(f"{len(D)} sessions; strong open {info['so_trades']} trades {info['so_usd']:+.2f}; break book {info['br_trades']} trades {info['br_usd']:+.2f}, median stop a day {info['br_stop_day']:.0f}; {PATHS} paths of {H} sessions", flush=True)
    for world, which, cut in WORLDS:
        so, br = world_xy(D, info, which, cut); ix = draw(len(so), np.random.default_rng(SEED + (1 if which == 'late' else 0)))
        for arm in ARMS:
            XE, XF, se, sf = arm_x(so, br, ix, info, arm)
            for size in SIZES:
                for plan, mult in RULES:
                    for strict in (False, True):
                        res[key(world, arm, size, plan, mult, strict)] = summ(program(XE, XF, se, sf, size, plan, mult, strict))
                bp, bm = max(RULES, key=lambda pm: res[key(world, arm, size, pm[0], pm[1], True)]['paid_3y']); a, b = res[key(world, arm, size, bp, bm, True)], res[key(world, arm, size, bp, bm, False)]
                print(f"{world} | {arm} | {size} | {bp} keep {bm}x: to the trader 3y {a['paid_3y']:,.0f} (plain {b['paid_3y']:,.0f}), median {a['paid_3y_median']:,.0f}, any {100 * a['paid_any']:.0f}%, year 1 {a['paid_1y']:,.0f} | "
                      f"evaluations {a['evals']:.1f} ({b['evals']:.1f}), passed {a['passes']:.1f}, first passed {100 * a['first_pass']:.0f}% | per evaluation {a['per_eval']:,.0f} ({b['per_eval']:,.0f})", flush=True)
    two = (WORLDS[0][0], WORLDS[1][0]); cf = [(s, p, m) for s in SIZES for p, m in RULES]; verdict = {}
    top = {w: (max(res[key(w, so_name, *c, True)]['paid_3y'] for c in cf), max(res[key(w, so_name, *c, True)]['per_eval'] for c in cf)) for w in two}
    for arm in list(ARMS)[1:]:
        good = [c for c in cf if all(res[key(w, arm, *c, True)]['paid_3y'] > top[w][0] and res[key(w, arm, *c, True)]['per_eval'] > top[w][1] for w in two)]
        more = [c for c in cf if all(res[key(w, arm, *c, True)]['paid_3y'] > top[w][0] for w in two)]
        verdict[arm] = 'CLEARLY BELONGS' if good else ('PAYS MORE, BUYS MORE (price decides)' if more else 'STRONG OPEN STAYS BEST'); print(f'reading rule (strict): {arm}: {verdict[arm]}; configs clearing both bars {good}', flush=True)
        for w in two:
            for size in SIZES:
                best = lambda nm: max((res[key(w, nm, size, p, m, True)] for p, m in RULES), key=lambda r: r['paid_3y'])  # noqa: E731
                a, s = best(arm), best(so_name); print(f"  {w} | {size} | {arm} {a['paid_3y']:,.0f} with {a['evals']:.1f} evaluations against the strong open {s['paid_3y']:,.0f} with {s['evals']:.1f}: {tie(a['paid_3y'], a['evals'], s['paid_3y'], s['evals'])[0]}", flush=True)
    res['_verdict'] = verdict; res['_top_strong_open'] = top; json.dump(res, open(os.path.join(OUT, 'prop_program.json'), 'w'), indent=1, default=float)


def audit(n_plain=150, n_eval=300):
    look(); D, info = SP.days(); so, br = world_xy(D, info, 'all', 0.0); ix = draw(len(so), np.random.default_rng(SEED)); bad = tot = 0
    for arm in ARMS:                                                                                    # (a) the whole chain against the plain per-path loop
        XE, XF, se, sf = arm_x(so, br, ix[:n_plain], info, arm)
        for size in SIZES:
            for plan, mult in RULES:
                for strict in (False, True):
                    r = program(XE, XF, se, sf, size, plan, mult, strict)
                    for i in range(n_plain):
                        p = plain(XE[i], XF[i], se, sf, size, plan, mult, strict); tot += 1
                        bad += not (abs(p[0] - r['paid_end'][i]) < 1e-6 and p[1] == r['evals'][i] and p[2] == r['passes'][i] and p[3] == r['lostf'][i])
    print(f'(a) whole chain, plain per-path loop: {tot - bad} of {tot} path-by-rule results equal', flush=True); bad = tot = 0
    for arm in ('strong open', 'break and run'):                                                        # (b) the funded stage against funded_payouts.run, every path
        _, XF, _, sf = arm_x(so, br, ix, info, arm)
        for size in SIZES:
            for plan, mult in RULES:
                for strict in (False, True):
                    r = program(XF, XF, sf, sf, size, plan, mult, strict, rebuy=False, start_funded=True); paid, npay, lost, first, live = FP.run(XF, sf, size, plan, mult * FP.SIZES[size]['limit'], 'total', strict)
                    eq = (np.abs(paid[:, -1] - r['paid_end']) < 1e-6) & (np.abs(paid[:, 251] - r['paid_1y']) < 1e-6) & (lost == r['f_lost']) & (first == r['f_pay']) & (live == r['f_live']) & (npay == r['pays'])
                    tot += len(eq); bad += int((~eq).sum())
    print(f'(b) funded stage against funded_payouts.run: {tot - bad} of {tot} equal', flush=True); bad = tot = 0
    for arm in ('strong open', 'break and run', 'both'):                                                # (c) the first evaluation against opening_half_hour_prop.run_path
        XE, XF, se, sf = arm_x(so, br, ix[:n_eval], info, arm)
        for size in SIZES:
            PR.LIMIT, PR.TARGET = PP.PLANS[size]
            for strict in (False, True):
                r = program(XE, XF, se, sf, size, 'pro', 1.0, strict)
                for i in range(n_eval):
                    o, n = PR.run_path(XE[i], se, strict); tot += 1
                    bad += not (o == r['first_out'][i] and (o == 0 or (o == 1 and r['first_end'][i] == n - 1) or (o == -1 and r['first_end'][i] in (n - 1, n))))
    print(f'(c) first evaluation against run_path: {tot - bad} of {tot} equal', flush=True)


def selftest():
    ok = []; one = lambda v, T: np.full((1, T), float(v))  # noqa: E731
    r = program(one(500, 12), one(500, 12), 457.0, 457.0, '50K', 'pro', 1.0, False)
    ok.append(('+500 a day, 50K: passes on day 6; funded Pro pays 900 (810 to the trader) on funded day 6', r['passes'][0] == 1 and r['first_end'][0] == 5 and r['f_pay'][0] == 11 and abs(r['paid_end'][0] - 810.0) < 1e-9 and r['evals'][0] == 1))
    r = program(one(-500, 12), one(-500, 12), 457.0, 457.0, '50K', 'pro', 1.0, False)
    ok.append(('-500 a day, plain: an evaluation fails every 4 days; 3 bought in 12 days (the one that would start after the last day is not counted)', r['evals'][0] == 3 and r['passes'][0] == 0 and r['paid_end'][0] == 0 and r['first_end'][0] == 3))
    r = program(one(-457, 6), one(-457, 6), 457.0, 457.0, '50K', 'pro', 1.0, True)
    ok.append(('-457 a day, strict: after four stops 172 of room is left; failed at the start of day 5; the second evaluation starts on day 6', r['first_end'][0] == 4 and r['evals'][0] == 2))
    r = program(one(455, 30), one(455, 30), 457.0, 457.0, '50K', 'flex', 1.0, False, start_funded=True)
    ok.append(('Flex funded, +455 a day, keep 2,000: first payout 630 on day 6; the fifth payout (day 26) moves it to live and a new evaluation is bought; 7,767 to the trader',
               r['f_pay'][0] == 5 and r['pays'][0] == 5 and r['live'][0] == 1 and r['f_live'][0] == 25 and r['evals'][0] == 1 and abs(r['paid_end'][0] - 0.9 * 8630.0) < 1e-9))
    r = program(one(500, 14), one(-500, 14), 457.0, 874.0, '50K', 'pro', 1.0, False)
    ok.append(('arm 4 shape: +500 in the evaluation, -500 once funded: passed day 6, funded account lost 4 days later, a second evaluation bought', r['passes'][0] == 1 and r['lostf'][0] == 1 and r['f_lost'][0] == 9 and r['evals'][0] == 2))
    rg = np.random.default_rng(5); X = rg.normal(20.0, 400.0, (300, 400)); bad = 0
    for size in SIZES:
        for plan, mult in RULES:
            for strict in (False, True):
                r = program(X, X, 457.0, 457.0, size, plan, mult, strict)
                bad += sum(1 for i in range(300) if not (lambda p: abs(p[0] - r['paid_end'][i]) < 1e-6 and p[1] == r['evals'][i] and p[2] == r['passes'][i] and p[3] == r['lostf'][i])(plain(X[i], X[i], 457.0, 457.0, size, plan, mult, strict)))
    ok.append((f'made-up noise, 300 paths x 18 rules: the fast version equals the plain loop ({bad} mismatches)', bad == 0))
    r1 = summ(program(X + 60.0, X + 60.0, 457.0, 457.0, '150K', 'pro', 1.0, True)); r0 = summ(program(X - 20.0, X - 20.0, 457.0, 457.0, '150K', 'pro', 1.0, True))
    ok.append((f"a planted edge pays more and buys fewer evaluations than none ({r1['paid_3y']:,.0f} / {r1['evals']:.1f} against {r0['paid_3y']:,.0f} / {r0['evals']:.1f})", r1['paid_3y'] > r0['paid_3y'] and r1['evals'] < r0['evals']))
    t = tie(10_000.0, 5.0, 6_000.0, 2.0); ok.append(('tie price by hand: 10,000 with 5 evaluations against 6,000 with 2 = 1,333', abs(t[1] - 4000.0 / 3.0) < 1e-9 and 'under' in t[0]))
    ok.append(('tie price: pays more and buys no more = better at any price', tie(9.0, 2.0, 8.0, 2.0)[1] is None and 'more at any' in tie(9.0, 2.0, 8.0, 2.0)[0]))
    for nme, good in ok:
        print('PASS' if good else 'FAIL', nme)
    print(f'self-test {sum(bool(g) for _, g in ok)} of {len(ok)}', flush=True)


# ------------------------------------------------------------------ LucidDirect (section 16): straight to funded, no evaluation; help pages read 2026-12-06, unconfirmed by the user
DIRECT = {'50K': dict(start=50_000.0, limit=2_000.0, trail_end=52_100.0, goal1=3_000.0, goal2=2_500.0, cap1=2_000.0, cap2=2_500.0),
          '100K': dict(start=100_000.0, limit=3_500.0, trail_end=103_600.0, goal1=6_000.0, goal2=3_500.0, cap1=2_500.0, cap2=3_000.0),
          '150K': dict(start=150_000.0, limit=5_000.0, trail_end=155_100.0, goal1=9_000.0, goal2=4_500.0, cap1=3_000.0, cap2=3_500.0)}
D_CONS, D_MAX, D_MULTS, D_ARMS = 0.20, 6, (0.5, 1.0, 1.5), ('strong open', 'break and run', 'both')


def direct(X, stop, size, mult, strict):
    """X: paths x sessions of dollars. A LucidDirect account from day one; a new one the session after it is lost or after its sixth payout."""
    P = DIRECT[size]; start, limit = P['start'], P['limit']; lock_at, cushion = start + 100.0, mult * limit; n, T = X.shape; no = np.zeros(n, bool)
    bal = np.full(n, start); best = bal.copy(); floor = np.full(n, start - limit); locked = np.zeros(n, bool); cyc = np.zeros(n); big = np.zeros(n); npay = np.zeros(n, int)
    tot = np.zeros(n); paid_1y = np.zeros(n); bought = np.ones(n, int); lost = np.zeros(n, int); live = np.zeros(n, int); pays = np.zeros(n, int); f_pay = np.full(n, -1); f_lost = np.full(n, -1)
    for t in range(T):
        dead = (bal - floor < stop) if strict else no
        on = ~dead; x = np.where(on, X[:, t], 0.0); bal = bal + x; d2 = on & (bal <= floor); on = on & ~d2; gone = dead | d2
        best = np.where(on, np.maximum(best, bal), best); locked = locked | (on & (best > P['trail_end'])); floor = np.where(locked, lock_at, best - limit)
        cyc = cyc + x; big = np.maximum(big, x); amt = np.minimum(np.where(npay < 3, P['cap1'], P['cap2']), bal - lock_at - cushion)
        ok = on & (cyc >= np.where(npay == 0, P['goal1'], P['goal2'])) & (big <= D_CONS * cyc) & (amt >= FP.MIN_PAY)
        a = np.where(ok, amt, 0.0); bal = bal - a; tot = tot + FP.SPLIT * a; npay = npay + ok; pays = pays + ok; cyc[ok] = 0; big[ok] = 0; moved = ok & (npay >= D_MAX)
        f_pay[ok & (f_pay < 0)] = t; f_lost[gone & (f_lost < 0)] = t; lost = lost + gone; live = live + moved; new = gone | moved
        bought = bought + (new & (t < T - 1)); bal = np.where(new, start, bal); best = np.where(new, start, best); floor = np.where(new, start - limit, floor); locked = locked & ~new
        cyc[new] = 0; big[new] = 0; npay[new] = 0
        if t == 251:
            paid_1y = tot.copy()
    return dict(paid_1y=paid_1y, paid_end=tot, evals=bought, passes=np.zeros(n, int), lostf=lost, live=live, pays=pays, first_out=np.zeros(n, int), f_pay=f_pay, f_lost=f_lost)


def direct_plain(x, stop, size, mult, strict):
    """ONE path, written from section 16's words (not from direct). Returns (dollars to the trader, accounts bought, accounts lost, payouts)."""
    P = DIRECT[size]; start, limit = P['start'], P['limit']; T = len(x); paid = 0.0; bought = 1; lost = 0; pays = 0; bal = best = start; floor = start - limit; locked = False; cyc = 0.0; big = 0.0; npay = 0
    for t in range(T):
        ended = False
        if strict and bal - floor < stop:
            ended = True; lost += 1
        else:
            bal += x[t]
            if bal <= floor:
                ended = True; lost += 1
            else:
                best = max(best, bal); locked = locked or best > P['trail_end']; floor = start + 100.0 if locked else best - limit; cyc += x[t]; big = max(big, x[t])
                amt = min(P['cap1'] if npay < 3 else P['cap2'], bal - (start + 100.0) - mult * limit)
                if cyc >= (P['goal1'] if npay == 0 else P['goal2']) and big <= 0.20 * cyc and amt >= 500.0:
                    bal -= amt; paid += 0.9 * amt; npay += 1; pays += 1; cyc = 0.0; big = 0.0; ended = npay >= 6
        if ended:
            bal = best = start; floor = start - limit; locked = False; cyc = 0.0; big = 0.0; npay = 0; bought += int(t < T - 1)
    return paid, bought, lost, pays


def direct_setup():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_direct.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{SP.LO}..{SP.HI} NQ, session dollars of the saved strong-open and break books (bootstrap)', kind='EXPLORE', tests=0,
                                                 label='row 347 addendum 6: the prop program on LucidDirect, straight to funded (planning arithmetic)', script=SCRIPT, prereg=PREREG, claimSlug=FAMILY,
                                                 ref=f'{FAMILY}_direct', notes='3 arms x 3 sizes x 3 cushions x 4 worlds; help-page rules, unconfirmed by the user; no significance claimed'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return SP.days()


def run_direct():
    (D, info), res = direct_setup(), {}
    for world, which, cut in WORLDS:
        so, br = world_xy(D, info, which, cut); ix = draw(len(so), np.random.default_rng(SEED + (1 if which == 'late' else 0)))
        for arm in D_ARMS:
            _, X, _, stop = arm_x(so, br, ix, info, arm)
            for size in SIZES:
                for mult in D_MULTS:
                    for strict in (False, True):
                        res[key(world, arm, size, mult, strict)] = summ(direct(X, stop, size, mult, strict))
                bm = max(D_MULTS, key=lambda m: res[key(world, arm, size, m, True)]['paid_3y']); a, b = res[key(world, arm, size, bm, True)], res[key(world, arm, size, bm, False)]
                print(f"{world} | {arm} | {size} | keep {bm}x: 3y {a['paid_3y']:,.0f} (plain {b['paid_3y']:,.0f}), median {a['paid_3y_median']:,.0f}, any {100 * a['paid_any']:.0f}%, year 1 {a['paid_1y']:,.0f} | "
                      f"accounts {a['evals']:.1f} ({b['evals']:.1f}), lost {a['funded_lost']:.1f}, live {a['live']:.2f}, payouts {a['payouts']:.1f} | per account {a['per_eval']:,.0f} ({b['per_eval']:,.0f})", flush=True)
    json.dump(res, open(os.path.join(OUT, 'prop_direct.json'), 'w'), indent=1, default=float)


def direct_audit(n_plain=150):
    D, info = direct_setup(); so, br = world_xy(D, info, 'all', 0.0); ix = draw(len(so), np.random.default_rng(SEED))[:n_plain]; bad = tot = 0
    for arm in D_ARMS:
        _, X, _, stop = arm_x(so, br, ix, info, arm)
        for size in SIZES:
            for mult in D_MULTS:
                for strict in (False, True):
                    r = direct(X, stop, size, mult, strict)
                    for i in range(n_plain):
                        p = direct_plain(X[i], stop, size, mult, strict); tot += 1; bad += not (abs(p[0] - r['paid_end'][i]) < 1e-6 and p[1] == r['evals'][i] and p[2] == r['lostf'][i] and p[3] == r['pays'][i])
    print(f'LucidDirect, plain per-path loop: {tot - bad} of {tot} path-by-rule results equal', flush=True)


def direct_selftest():
    ok = []; one = lambda v, T: np.full((1, T), float(v))  # noqa: E731
    r = direct(one(455, 40), 457.0, '50K', 1.0, False)
    ok.append(('+455 a day, 50K, keep 2,000: first payout day 7 (1,085), then 2,000, 2,000, 2,500 x 3; live after the sixth; 11,326.50 to the trader; a second account bought',
               r['f_pay'][0] == 6 and r['pays'][0] == 6 and r['live'][0] == 1 and r['evals'][0] == 2 and abs(r['paid_end'][0] - 0.9 * 12585.0) < 1e-9))
    x = np.array([[2000.0] + [455.0] * 30]); r = direct(x, 457.0, '50K', 1.0, False)
    ok.append(('the 20% rule: one 2,000 day holds the first payout until the cycle has made 10,000 (day 19), not 3,000 (day 4)', r['f_pay'][0] == 18))
    r = direct(one(-500, 12), 457.0, '50K', 1.0, False); ok.append(('-500 a day, plain: an account is lost every 4 days; 3 bought in 12 days', r['evals'][0] == 3 and r['lostf'][0] == 3 and r['paid_end'][0] == 0))
    r = direct(one(-457, 6), 457.0, '50K', 1.0, True); ok.append(('-457 a day, strict: lost at the start of day 5 with 172 of room', r['f_lost'][0] == 4 and r['evals'][0] == 2))
    r = direct(one(455, 40), 457.0, '150K', 1.0, False); ok.append(('150K: the first payout waits for 9,000 (day 20: 9,100 made, 3,000 paid, the cap); later ones every 10 days (4,550 made): days 30 and 40',
               r['f_pay'][0] == 19 and r['pays'][0] == 3 and abs(r['paid_end'][0] - 0.9 * 9000.0) < 1e-9))
    rg = np.random.default_rng(6); X = rg.normal(25.0, 400.0, (300, 500)); bad = 0
    for size in SIZES:
        for mult in D_MULTS:
            for strict in (False, True):
                r = direct(X, 457.0, size, mult, strict)
                for i in range(300):
                    p = direct_plain(X[i], 457.0, size, mult, strict); bad += not (abs(p[0] - r['paid_end'][i]) < 1e-6 and p[1] == r['evals'][i] and p[2] == r['lostf'][i] and p[3] == r['pays'][i])
    ok.append((f'made-up noise, 300 paths x 18 rules: the fast version equals the plain loop ({bad} mismatches)', bad == 0))
    r1 = summ(direct(X + 60.0, 457.0, '50K', 1.0, True)); r0 = summ(direct(X - 25.0, 457.0, '50K', 1.0, True))
    ok.append((f"a planted edge pays more and buys fewer accounts than none ({r1['paid_3y']:,.0f} / {r1['evals']:.1f} against {r0['paid_3y']:,.0f} / {r0['evals']:.1f})", r1['paid_3y'] > r0['paid_3y'] and r1['evals'] < r0['evals']))
    for nme, good in ok:
        print('PASS' if good else 'FAIL', nme)
    print(f'self-test {sum(bool(g) for _, g in ok)} of {len(ok)}', flush=True)


# ---------------------------------------------------------------- addendum 7 (section 17): the model's faults fixed, ONE re-run, the strong open alone
COST_USD = 2.0 * SP.COST                         # the 1-point round trip on one MNQ that is already inside the saved book's dollars
HELD_USD = 18.32                                 # register row 298: the strong open's held-back read at today's range (the published figure; no held-back row is read here)
WORLDS7 = (('A as on 2016-2025', 'all', None, 0.0), ('B sessions of 2023-25 only', 'late', None, 0.0), ('C at its held-back level', 'all', HELD_USD, 0.0),
           ('D half the edge before costs', 'all', 'half', 0.0), ('E no edge, pays the 1-point cost', 'all', 'none', 0.0), ('F no edge, pays 2.5 points', 'all', 'none', 3.0))
PRICES7 = {'direct': {'50K': (312, 549), '150K': (425, 899)}, 'pro': {'50K': (172, 215), '150K': (222, 370)}, 'flex': {'50K': (115, 150), '150K': (210, 420)}}   # third-party snapshots, low / high
PLANS7 = (('direct', 1.0), ('direct', 0.5), ('direct', 1.5), ('pro', 1.0), ('flex', 1.0))


def target7(mean, level):
    """The mean a trade after costs that a world aims at: the book's own (None), a given figure, half the edge BEFORE costs less the cost, or minus the cost."""
    return mean if level is None else (0.5 * (mean + COST_USD) - COST_USD if level == 'half' else (-COST_USD if level == 'none' else float(level)))


def world7(D, info, which, level, extra):
    """The strong open's session dollars with every trade shifted by one constant; extra = more cost in dollars a trade."""
    m = np.asarray(D.index >= pd.Timestamp(SP.LATE)) if which == 'late' else np.ones(len(D), bool); shift = info['so_usd'] - target7(info['so_usd'], level) + extra
    return (D.so.to_numpy(float) - shift * D.n_so.to_numpy(float))[m], float((D.so.to_numpy(float) - shift * D.n_so.to_numpy(float))[m].sum() / max(1, D.n_so.to_numpy(float)[m].sum()))


def run7():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_rerun7.txt'); rp = os.path.join(OUT, 'prop_rerun7.json')
    if os.path.exists(rp):
        sys.exit('refused: the one re-run of addendum 7 exists (' + rp + ')')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{SP.LO}..{SP.HI} NQ, session dollars of the saved strong-open book (bootstrap)', kind='EXPLORE', tests=0,
                                                 label='row 347 addendum 7: the prop program re-run once with the model\'s faults fixed, the strong open alone (planning arithmetic)', script=SCRIPT, prereg=PREREG, claimSlug=FAMILY,
                                                 ref=f'{FAMILY}_rerun7', notes='6 worlds x 3 sizes x 5 plans; costs in the no-edge worlds, the 52,100 floor as the base, the held-back level as a world; help-page rules, unconfirmed'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); D, info = SP.days(); res = {}; stop = SP.SO_STOP
    for world, which, level, extra in WORLDS7:
        so, mean = world7(D, info, which, level, extra); X = so[draw(len(so), np.random.default_rng(SEED + (1 if which == 'late' else 0)))]
        if which == 'all':
            assert abs(mean - (target7(info['so_usd'], level) - extra)) < 1e-9, 'the world misses its target mean'
        res[key(world, 'mean_a_trade')] = mean
        for size in SIZES:
            for plan, mult in PLANS7:
                res[key(world, plan, size, mult)] = summ(direct(X, stop, size, mult, True) if plan == 'direct' else program(X, X, stop, stop, size, plan, mult, True))
    old_d = json.load(open(os.path.join(OUT, 'prop_direct.json'))); old_p = json.load(open(os.path.join(OUT, 'prop_program.json'))); w0, o0 = WORLDS7[0][0], WORLDS[0][0]; same = True
    for size in SIZES:
        for plan, mult in PLANS7:
            a = res[key(w0, plan, size, mult)]; b = old_d[key(o0, 'strong open', size, mult, True)] if plan == 'direct' else old_p[key(o0, 'strong open', size, plan, mult, True)]
            same &= abs(a['paid_3y'] - b['paid_3y']) < 1e-6 and abs(a['evals'] - b['evals']) < 1e-9
    print(f'world A equals the saved figures of sections 15 / 16 on every plan and size: {same}'); assert same, 'the re-run does not reproduce the saved strong-open figures'
    for world, *_ in WORLDS7:
        print(f"{world} (mean a trade {res[key(world, 'mean_a_trade')]:+.2f})")
        for size in ('50K', '150K'):
            for plan, mult in PLANS7:
                r = res[key(world, plan, size, mult)]; lo, hi = PRICES7[plan][size]; net = [(r['paid_3y'] - r['evals'] * p) / 3 for p in (lo, hi)]
                print(f"   {size} {plan} keep {mult}x: paid 3y {r['paid_3y']:>8,.0f} (median {r['paid_3y_median']:>7,.0f}, any {100 * r['paid_any']:3.0f}%), bought {r['evals']:5.1f}, per bought {r['per_eval']:>6,.0f} | net a year at {lo} / {hi}: {net[0]:>+7,.0f} / {net[1]:>+7,.0f}", flush=True)
    flag = {f'{plan} {size}': (res[key(WORLDS7[4][0], plan, size, mult)]['paid_3y'] - res[key(WORLDS7[4][0], plan, size, mult)]['evals'] * PRICES7[plan][size][0]) / 3 for size in ('50K', '150K') for plan, mult in (('direct', 1.0), ('pro', 1.0), ('flex', 1.0))}
    print('coin-flip test (world E, net a year at the LOW price; a plan passes only below zero): ' + '; '.join(f"{k} {v:+,.0f} {'PASSES' if v < 0 else 'PAYS A COIN FLIP'}" for k, v in flag.items()), flush=True)
    res['_coin_flip_net_a_year_low_price'] = flag; json.dump(res, open(rp, 'w'), indent=1, default=float)


def audit7(n_plain=120):
    """After the run: (a) the four new worlds, path by path, against the plain loops written from the rules' words; (b) each world's mean a trade by plain pandas; (c) the nets and the coin-flip flags again from the saved file."""
    D, info = SP.days(); stop = SP.SO_STOP; bad = tot = 0; res = json.load(open(os.path.join(OUT, 'prop_rerun7.json')))
    for world, which, level, extra in WORLDS7[2:]:
        so, _ = world7(D, info, which, level, extra); X = so[draw(len(so), np.random.default_rng(SEED))[:n_plain]]
        for size in SIZES:
            for plan, mult in PLANS7:
                r = direct(X, stop, size, mult, True) if plan == 'direct' else program(X, X, stop, stop, size, plan, mult, True)
                for i in range(n_plain):
                    q = direct_plain(X[i], stop, size, mult, True) if plan == 'direct' else plain(X[i], X[i], stop, stop, size, plan, mult, True); tot += 1
                    got = (r['paid_end'][i], r['evals'][i], r['lostf'][i], r['pays'][i]) if plan == 'direct' else (r['paid_end'][i], r['evals'][i], r['passes'][i], r['lostf'][i])
                    bad += not (abs(q[0] - got[0]) < 1e-6 and tuple(q[1:4]) == tuple(got[1:4]))
    print(f'(a) worlds C to F, plain per-path loops: {tot - bad} of {tot} path-by-rule results equal', flush=True)
    T = pd.DataFrame(dict(so=D.so.to_numpy(float), n=D.n_so.to_numpy(float)), index=D.index); base = T.so.sum() / T.n.sum(); want = {'C': HELD_USD, 'D': 0.5 * (base + 2.0) - 2.0, 'E': -2.0, 'F': -5.0}
    for world, which, level, extra in WORLDS7[2:]:
        x, _ = world7(D, info, which, level, extra); m = float(pd.Series(x).sum() / T.n.sum()); print(f"(b) {world}: mean a trade by plain pandas {m:+.4f} (wanted {want[world[0]]:+.4f}, saved {res[key(world, 'mean_a_trade')]:+.4f})"); bad += abs(m - want[world[0]]) > 1e-6
    print(f"(b) the book itself: {base:+.4f} a trade on {int(T.n.sum())} trades; sessions with a trade {int((T.n > 0).sum())} of {len(T)}")
    for size in ('50K', '150K'):
        for plan in ('direct', 'pro', 'flex'):
            lo = PRICES7[plan][size][0]; e = res[f'E no edge, pays the 1-point cost|{plan}|{size}|1.0']; n = (e['paid_3y'] - e['evals'] * lo) / 3.0; f = res['_coin_flip_net_a_year_low_price'][f'{plan} {size}']
            print(f"(c) {plan} {size}: no-edge net a year at {lo}: {n:+,.0f} (saved {f:+,.0f}) -> {'PASSES' if n < 0 else 'PAYS A COIN FLIP'}; break-even price for a no-edge trader {e['paid_3y'] / e['evals']:,.0f}"); bad += abs(n - f) > 1e-6
    print('AUDIT ' + ('PASSED' if bad == 0 else f'FAILED ({bad})'), flush=True); sys.exit(0 if bad == 0 else 1)


def selftest7():
    ok = [('targets: the book, a given level, half the edge before costs, none, with a 1-point cost of 2 dollars', COST_USD == 2.0 and target7(48.30, None) == 48.30 and target7(48.30, 18.32) == 18.32 and abs(target7(48.30, 'half') - 23.15) < 1e-9 and target7(48.30, 'none') == -2.0)]
    idx = pd.to_datetime(['2020-01-02', '2020-01-03', '2024-01-02', '2024-01-03']); D = pd.DataFrame(dict(so=[100.0, 0.0, -60.0, 104.0], n_so=[1, 0, 1, 1]), index=idx); info = dict(so_usd=48.0)
    x, m = world7(D, info, 'all', 'none', 3.0); ok.append(('a no-edge world with 3 dollars more cost: every trade shifted by 53, days without a trade untouched, mean -5', np.allclose(x, [47.0, 0.0, -113.0, 51.0]) and abs(m + 5.0) < 1e-9))
    x, m = world7(D, info, 'late', None, 0.0); ok.append(('the 2023-25 world keeps its own results unshifted', np.allclose(x, [-60.0, 104.0]) and abs(m - 22.0) < 1e-9))
    x, m = world7(D, info, 'all', None, 0.0); ok.append(('world A is the book itself', np.allclose(x, D.so.to_numpy())))
    for nme, good in ok:
        print('PASS' if good else 'FAIL', nme)
    print(f'self-test {sum(bool(g) for _, g in ok)} of {len(ok)}', flush=True); sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'run': run, 'audit': audit, 'direct_selftest': direct_selftest, 'direct': run_direct, 'direct_audit': direct_audit, 'selftest7': selftest7, 'rerun7': run7, 'audit7': audit7}.get(stage, lambda: print('stages: selftest | run | audit | direct_selftest | direct | direct_audit | selftest7 | rerun7 | audit7'))()
