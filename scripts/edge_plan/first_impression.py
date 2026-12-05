"""First impression of the day (register row 312; FROZEN prereg docs/FIRST_IMPRESSION_PREREG_20261205.md; family / claim
first_impression_20261205). Is a level being defended TODAY? Its first cash-session test either holds (a close 0.10 ADR20 back on the side
price came from = DEFENDED) or gives way (a close 0.10 ADR20 beyond = RUN OVER). At its NEXT test the fade is entered 30 seconds after the
touch, once the trade-by-trade signature of those 30 seconds is known (`into` = net aggressor volume pushing into the level / volume;
`hold` = back on the approach side; ABSORBED = into > 0 and hold). Minute bars only find the touch minute and the first impression; the touch
second, the signature, the entry and the path to the stop / target come from every trade (scratch/stat_model/ticks/NQ).
Stages: selftest | describe (no outcome: counts, signature shares, a slow recount of the sequences) | screen (to 2021-12-31, 5 tests, Holm
0.05, logs its look first) | confirm (2022-01..2025-05-16, survivors only, its own look).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/first_impression.py <stage>"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import good_list as G  # noqa: E402
import opening_half_hour_why as WHY  # noqa: E402

C, OV, Q = G.C, G.OV, G.Q
FAMILY = CLAIM = 'first_impression_20261205'
PREREG = 'docs/FIRST_IMPRESSION_PREREG_20261205.md'
OUT = os.path.join(OV.ROOT, 'scratch', 'edge_plan', 'first_impression')
TICKS = os.path.join(WHY.TICKS, 'NQ')
K, HZ_MIN, AWAY, SIG_S, US, NSM = 0.10, 30, 0.10, 30, 1_000_000, OV.NS
FIRST, LAST = 575, 929
SCREEN_TO, CONFIRM_FROM, END = '2021-12-31', '2022-01-01', '2025-05-16'
ALPHA, FLOOR = 0.05, 0.05
TESTS = ['T1', 'T2', 'T3', 'T4', 'T5']


# ---------------------------------------------------------------- minute bars: first test, first impression, next test (no outcome)
def sequence(L, A, mr, pc, lo2, hi2, cl):
    """One level, one cash session. Returns None, or (j1, a1, res, jres, j2, a2): first-test bar, its approach side (-1 from below, +1 from
    above), 'D' / 'R' / None, the resolving bar, the next-test bar and its approach side (j2 = -1 when there is none)."""
    inb = (lo2 <= L) & (L <= hi2); t = np.flatnonzero(inb)
    if not len(t) or mr[t[0]] < FIRST or mr[t[0]] > LAST or pc[t[0]] == L:
        return None
    j1 = int(t[0]); a1 = -1 if pc[j1] < L else 1; x = a1 * (cl[j1:] - L); d, r = np.flatnonzero(x >= AWAY * A), np.flatnonzero(x <= -AWAY * A)
    if not len(d) and not len(r):
        return (j1, a1, None, -1, -1, 0)
    fd, fr = (d[0] if len(d) else 10**9), (r[0] if len(r) else 10**9); res = 'D' if fd < fr else 'R'; jres = j1 + int(min(fd, fr)); n = t[t > jres]
    if not len(n) or mr[n[0]] > LAST or pc[n[0]] == L:
        return (j1, a1, res, jres, -1, 0)
    return (j1, a1, res, jres, int(n[0]), -1 if pc[n[0]] < L else 1)


def sequences(B):
    sm, S = G.sessions(B); P, W, wk = G.profiles(B, S); ns = B.ns.to_numpy(); h, l, c = (B[x].to_numpy(float) for x in ('high', 'low', 'close'))
    adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); rows = []
    for i, s in enumerate(S):
        A = adr.get(s['td'], np.nan); r, on = s['r'], s['on']
        if not (s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and len(r) and r[0] > s['a']):
            continue
        lv = G.levels_for(i, S, P, W, wk, h, l, c) + ([('ONH', 'EXT_ON', float(h[on].max())), ('ONL', 'EXT_ON', float(l[on].min()))] if len(on) >= 60 else [])
        mr = sm[r]; pc = np.r_[c[r[0] - 1], c[r[:-1]]]; lo2, hi2 = np.fmin(l[r], pc), np.fmax(h[r], pc)
        for name, fam, L in lv:
            q = sequence(L, A, mr, pc, lo2, hi2, c[r])
            if q:
                j1, a1, res, jres, j2, a2 = q
                rows.append((s['td'], s['k'], name, fam, L, A, ns[r[j1]], a1, res, ns[r[jres]] if res else -1, ns[r[j2]] if j2 >= 0 else -1, a2))
    E = pd.DataFrame(rows, columns=['trade_date', 'contract', 'level', 'fam', 'L', 'adr', 't1_bar', 'a1', 'res', 'res_bar', 't2_bar', 'a2']); E['trade_date'] = pd.to_datetime(E.trade_date)
    # the day's first impression: the earliest resolving bar of the day (ties: defended and run over at the same bar -> no label)
    R = E[E.res.notna()]; first = R.groupby('trade_date').res_bar.min().rename('day_bar'); E = E.merge(first, on='trade_date', how='left')
    lab = R.merge(first, on='trade_date'); lab = lab[lab.res_bar == lab.day_bar].groupby('trade_date').res.agg(lambda v: v.iloc[0] if v.nunique() == 1 else None).rename('day_res')
    return E.merge(lab, on='trade_date', how='left')


# ---------------------------------------------------------------- every trade: touch second, signature, the fade
def touch_time(ts, px, bar_us, L, a):
    """First trade at or through L inside the touch minute (a = -1: price came from below)."""
    i0, i1 = np.searchsorted(ts, bar_us, 'left'), np.searchsorted(ts, bar_us + 60 * US, 'left'); seg = px[i0:i1]; hit = (seg >= L) if a == -1 else (seg <= L)
    return int(i0 + np.argmax(hit)) if hit.any() else -1


def signature(ts, px, sz, sd, i, L, a):
    """Trades from the touch trade to 30 seconds later: (into, hold, volume). into > 0 = aggressors pushing INTO the level."""
    j = int(np.searchsorted(ts, ts[i] + SIG_S * US, 'left')); v = float(sz[i:j].sum())
    if j - i < 2 or v <= 0:
        return (np.nan, False, v)
    return (float(-a * (sz[i:j] * sd[i:j]).sum() / v), bool(-a * (px[j - 1] - L) < 0), v)


def fade(ts, px, i, a, A, with_outcome):
    """The fade of approach side a, entered at the first trade at or after touch + 30 s (within 5 s of it): (ride, gross points) by exact first passage."""
    te = int(ts[i] + SIG_S * US); i0 = int(np.searchsorted(ts, te, 'left'))
    if not with_outcome or i0 >= len(ts) or ts[i0] - te > 5 * US:
        return (np.nan, np.nan)
    f = WHY.fp_ticks(ts, px, i0, te, A, K, horizon_us=HZ_MIN * 60 * US)
    return (f[2], f[3]) if a == -1 else (f[0], f[1])                               # from below -> short; from above -> long


def day_worker(args):
    d, con, rows, with_outcome = args; f = os.path.join(TICKS, d + '.parquet')
    if not os.path.exists(f) or json.load(open(f.replace('.parquet', '.meta.json'))).get('code') != con:
        return []
    X = pd.read_parquet(f, columns=['ts_us', 'price', 'size', 'side']); ts, px, sz, sd = X.ts_us.to_numpy(), X.price.to_numpy(float), X['size'].to_numpy(float), X.side.to_numpy(float)
    if not (np.diff(ts) >= 0).all():
        o = np.argsort(ts, kind='stable'); ts, px, sz, sd = ts[o], px[o], sz[o], sd[o]
    out = []
    for key, L, A, t1, a1, t2, a2 in rows:
        r = dict(key=key); i1 = touch_time(ts, px, t1 // 1000, L, a1)
        if i1 >= 0:
            r['into1'], r['hold1'], r['vol1'] = signature(ts, px, sz, sd, i1, L, a1); r['ride1'], r['pts1'] = fade(ts, px, i1, a1, A, with_outcome); r['t1_us'] = int(ts[i1])
        if t2 > 0:
            i2 = touch_time(ts, px, t2 // 1000, L, a2)
            if i2 >= 0:
                r['into2'], r['hold2'], r['vol2'] = signature(ts, px, sz, sd, i2, L, a2); r['ride2'], r['pts2'] = fade(ts, px, i2, a2, A, with_outcome); r['t2_us'] = int(ts[i2])
        out.append(r)
    return out


def build(with_outcome):
    from multiprocessing import Pool
    B = OV.frame('NQ', 'calib'); E = sequences(B); del B; E['key'] = np.arange(len(E)); tasks = []
    for (td, con), q in E.groupby(['trade_date', 'contract']):
        tasks.append((td.strftime('%Y-%m-%d'), con, list(zip(q.key, q.L, q.adr, q.t1_bar, q.a1, q.t2_bar, q.a2)), with_outcome))
    with Pool(3) as pool:
        R = [r for day in pool.imap(day_worker, tasks, chunksize=8) for r in day]
    T = pd.DataFrame(R); E = E.merge(T, on='key', how='left')
    for k in (1, 2):
        E[f'abs{k}'] = np.where(E[f'into{k}'].notna(), (E[f'into{k}'] > 0) & E[f'hold{k}'].fillna(False).astype(bool), np.nan)
    return E


# ---------------------------------------------------------------- statistics
def rides(E, m, k):
    Z = E[m & E[f'ride{k}'].notna()]; return pd.DataFrame({'trade_date': Z.trade_date.to_numpy(), 'ride': Z[f'ride{k}'].to_numpy(float), 'gross': Z[f'pts{k}'].to_numpy(float), 'adr': Z.adr.to_numpy(float)})


def one(Z, split):
    if len(Z) < 50:
        return dict(n=int(len(Z)))
    p, ci, mde = C.p_two(Z.ride, Z.trade_date); h = pd.Timestamp(split)
    return dict(n=int(len(Z)), days=int(Z.trade_date.nunique()), effect=float(Z.ride.mean()), p=float(p), ci90=list(ci), mde=float(mde), usd=C.usd(Z, 1), halves=[float(Z[Z.trade_date <= h].ride.mean()), float(Z[Z.trade_date > h].ride.mean())],
                barriers=[int((Z.ride > 0).sum()), int((Z.ride < 0).sum()), int((Z.ride == 0).sum())])


def diff(Za, Zb, split, seed):
    """Mean ride of Za minus Zb, days resampled together (day-block bootstrap, two-sided)."""
    if len(Za) < 50 or len(Zb) < 50:
        return dict(n=int(len(Za)), n_b=int(len(Zb)))
    D = pd.concat([Za.assign(g=1), Zb.assign(g=0)]); G_ = D.groupby(['trade_date', 'g']).ride.agg(['sum', 'count']).unstack(fill_value=0.0); M = G_.to_numpy(float)   # cols: sum g0, sum g1, count g0, count g1
    st = lambda X: X[:, 1].sum() / max(X[:, 3].sum(), 1.0) - X[:, 0].sum() / max(X[:, 2].sum(), 1.0)                                                            # noqa: E731
    rng = np.random.default_rng(seed); bs = np.array([st(M[rng.integers(0, len(M), len(M))]) for _ in range(4000)]); obs = float(st(M)); h = pd.Timestamp(split)
    hv = [float(Za[Za.trade_date <= h].ride.mean() - Zb[Zb.trade_date <= h].ride.mean()), float(Za[Za.trade_date > h].ride.mean() - Zb[Zb.trade_date > h].ride.mean())]
    return dict(n=int(len(Za)), n_b=int(len(Zb)), effect=obs, a=float(Za.ride.mean()), b=float(Zb.ride.mean()), p=float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean()))), ci90=[float(np.percentile(bs, 5)), float(np.percentile(bs, 95))], halves=hv)


def analyse(E, lo, hi, which=TESTS):
    W = E[(E.trade_date >= pd.Timestamp(lo)) & (E.trade_date <= pd.Timestamp(hi))]; mid = W.trade_date.sort_values().iloc[len(W) // 2]; D, R = (W.res == 'D').to_numpy(), (W.res == 'R').to_numpy()
    same = (W.abs1 == W.abs2).to_numpy() & W.abs1.notna().to_numpy() & W.abs2.notna().to_numpy(); differ = (W.abs1 != W.abs2).to_numpy() & W.abs1.notna().to_numpy() & W.abs2.notna().to_numpy()
    later = (W.t1_bar > W.day_bar).to_numpy() & W.day_res.notna().to_numpy()                 # first tests of OTHER levels after the day got its label
    res = {}
    if 'T1' in which: res['T1'] = one(rides(W, D, 2), mid)
    if 'T2' in which: res['T2'] = diff(rides(W, D, 2), rides(W, R, 2), mid, 312_002)
    if 'T3' in which: res['T3'] = diff(rides(W, D & same, 2), rides(W, D & differ, 2), mid, 312_003)
    if 'T4' in which: res['T4'] = one(rides(W, D & (W.abs1 == 1).to_numpy() & (W.abs2 == 1).to_numpy(), 2), mid)
    if 'T5' in which: res['T5'] = diff(rides(W, later & (W.day_res == 'D').to_numpy(), 1), rides(W, later & (W.day_res == 'R').to_numpy(), 1), mid, 312_005)
    desc = dict(first_test_fade=one(rides(W, np.ones(len(W), bool), 1), mid), next_after_run_over=one(rides(W, R, 2), mid))
    desc['pairs'] = {f'{"ABS" if a else "NOT"}->{"ABS" if b else "NOT"}': [int(len(z)), float(z.ride.mean()) if len(z) else float('nan')] for a in (1, 0) for b in (1, 0) for z in [rides(W, D & (W.abs1 == a).to_numpy() & (W.abs2 == b).to_numpy(), 2)]}
    Zd = W[D & W.ride2.notna().to_numpy() & W.into2.notna().to_numpy()]; q = Zd.into2.quantile([1 / 3, 2 / 3]).to_numpy() if len(Zd) > 30 else [0, 0]
    desc['into_thirds'] = [float(Zd[Zd.into2 <= q[0]].ride2.mean()), float(Zd[(Zd.into2 > q[0]) & (Zd.into2 <= q[1])].ride2.mean()), float(Zd[Zd.into2 > q[1]].ride2.mean())] if len(Zd) > 30 else []
    desc['by_family'] = {f: [int(len(z)), float(z.ride.mean())] for f, g in W[D].groupby('fam') for z in [rides(g, np.ones(len(g), bool), 2)] if len(z)}
    desc['gap_min'] = float(((W.t2_bar - W.t1_bar)[D & (W.t2_bar > 0).to_numpy()] / NSM).median()) if (D & (W.t2_bar > 0).to_numpy()).any() else float('nan')
    return res, desc


def show(k, r, extra=''):
    if 'effect' not in r:
        print(f'{k}: too few ({r})'); return
    if 'a' in r:
        print(f"{k}: {r['a']:+.4f} (n {r['n']}) minus {r['b']:+.4f} (n {r['n_b']}) = {r['effect']:+.4f} [90% {r['ci90'][0]:+.4f}, {r['ci90'][1]:+.4f}], p {r['p']:.4f}{extra}, halves {r['halves'][0]:+.4f} / {r['halves'][1]:+.4f}")
    else:
        print(f"{k}: n {r['n']} on {r['days']} days, targets minus stops {r['effect']:+.4f} [90% {r['ci90'][0]:+.4f}, {r['ci90'][1]:+.4f}], p {r['p']:.4f}{extra}, MDE {r['mde']:.3f}, halves {r['halves'][0]:+.4f} / {r['halves'][1]:+.4f}, target / stop / neither {r['barriers']}, dollars {r['usd']:+.2f}")
    sys.stdout.flush()


def look_once(stage, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{stage}.txt')
    if not os.path.exists(mk):
        win = f'2016-09-09..{SCREEN_TO}' if stage.startswith('screen') else f'{CONFIRM_FROM}..{END}'
        lk = dict(family=FAMILY, dataWindow=f'{win} NQ cash session: level first / next tests from 1-min bars, touch second + signature + trade path from every trade (tick store)', kind='EXPLORE', tests=tests, label=label,
                  script='scripts/edge_plan/first_impression.py', prereg=PREREG, claimSlug=CLAIM, ref=f'first_impression_20261205_{stage}1', notes=notes)
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=OV.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']) + '\n')
    print('look', open(mk).read().strip(), flush=True)


# ---------------------------------------------------------------- stages
def slow_sequence(B, td, L, A):
    """The same sequence by a bar-by-bar loop written from the prereg text."""
    D = B[B.trade_date == td]; m = (D.clock.to_numpy() - 1) % 1440; cash = D[(m >= 570) & (m < 960)]; mm = m[(m >= 570) & (m < 960)]; g0 = cash.index[0]; pc = float(B.close.iloc[g0 - 1]); state = 'wait1'; out = [None, 0, None, -1, -1, 0]
    for n in range(len(cash)):
        row = cash.iloc[n]; touch = min(row.low, pc) <= L <= max(row.high, pc)
        if state == 'wait1' and touch:
            if mm[n] < 575 or mm[n] > 929 or pc == L:
                return None
            out[0], out[1] = int(row.ns), (-1 if pc < L else 1); state = 'resolve'
        if state == 'resolve':
            x = out[1] * (row.close - L)
            if x >= 0.10 * A or x <= -0.10 * A:
                out[2], out[3] = ('D' if x >= 0.10 * A else 'R'), int(row.ns); state = 'wait2'; pc = float(row.close); continue
        if state == 'wait2' and touch:
            if mm[n] <= 929 and pc != L:
                out[4], out[5] = int(row.ns), (-1 if pc < L else 1)
            break
        pc = float(row.close)
    return tuple(out) if out[0] is not None else None


def describe():
    E = build(False); E.to_parquet(os.path.join(OUT, 'describe.parquet')) if os.path.isdir(OUT) or not os.makedirs(OUT, exist_ok=True) else None
    for nm, W in (('screen years', E[E.trade_date <= SCREEN_TO]), ('confirm years', E[E.trade_date >= CONFIRM_FROM])):
        D, R = W[W.res == 'D'], W[W.res == 'R']; lat = W[(W.t1_bar > W.day_bar) & W.day_res.notna()]
        print(f"{nm}: {W.trade_date.nunique()} days; first tests {len(W)} (touch second found {int(W.into1.notna().sum())}); DEFENDED {len(D)}, RUN OVER {len(R)}, unresolved {int(W.res.isna().sum())}; next test after DEFENDED {int((D.t2_bar > 0).sum())} "
              f"(signature found {int(D.into2.notna().sum())}), after RUN OVER {int((R.t2_bar > 0).sum())}")
        print(f"   ABSORBED at the first test {float(W.abs1.mean()):.3f}, at the next test of a defended level {float(D.abs2.mean()):.3f}; same class at both {float((D.abs1 == D.abs2)[D.abs1.notna() & D.abs2.notna()].mean()):.3f}; ABSORBED at both {int(((D.abs1 == 1) & (D.abs2 == 1)).sum())}; "
              f"day labels DEFENDED {int((W.groupby('trade_date').day_res.first() == 'D').sum())} / RUN OVER {int((W.groupby('trade_date').day_res.first() == 'R').sum())}; later first tests on DEFENDED days {int((lat.day_res == 'D').sum())}, on RUN OVER days {int((lat.day_res == 'R').sum())}")
    B = OV.frame('NQ', 'calib'); S = E.sample(300, random_state=312); bad = 0
    for r in S.itertuples():
        q = slow_sequence(B, r.trade_date, r.L, r.adr); mine = (int(r.t1_bar), int(r.a1), r.res if isinstance(r.res, str) else None, int(r.res_bar), int(r.t2_bar), int(r.a2)); bad += int(q != mine)
    print(f'RECOUNT of 300 random level-days by a bar-by-bar loop (first test, side, first impression, resolving bar, next test, side): {"ALL EQUAL" if bad == 0 else str(bad) + " MISMATCH"}')


def screen():
    look_once('screen', len(TESTS), 'Row 312 screen: first impression of the day. Fade at the next test of a level defended on its first test (entry 30 s after the touch, +-0.10 ADR20, 30 min, exact first passage on trades), vs run-over levels, by the 30-second aggressor signature, and the day label carried to other levels; to 2021-12-31: 5 tests two-sided Holm 0.05',
              {'tests': TESTS, 'k': K, 'horizon_min': HZ_MIN, 'away': AWAY, 'signature_s': SIG_S})
    E = build(True); E.to_parquet(os.path.join(OUT, 'events.parquet')); res, desc = analyse(E, '2016-01-01', SCREEN_TO); keys = [t for t in TESTS if 'p' in res[t]]
    for t, a in zip(keys, C.holm([res[t]['p'] for t in keys])):
        r = res[t]; r['p_holm'] = a; r['survives'] = bool(a < ALPHA and abs(r['effect']) >= FLOOR and r['halves'][0] * r['effect'] > 0 and r['halves'][1] * r['effect'] > 0 and (t not in ('T1', 'T4') or r['effect'] < 0 or r['usd'] > 0))
    for t in TESTS:
        show(t, res[t], f" (Holm {res[t]['p_holm']:.4f})" if 'p_holm' in res[t] else ''); print(f"   -> {'SURVIVES the screen' if res[t].get('survives') else 'does not survive'}")
    show('described: fade at EVERY first test', desc['first_test_fade']); show('described: fade at the next test of a RUN-OVER level', desc['next_after_run_over'])
    print('described: next-test fade of a defended level by signature pair (first -> next): ' + ', '.join(f'{k} {v[1]:+.4f} (n {v[0]})' for k, v in desc['pairs'].items()))
    print('described: by thirds of the push into the level at the next test (least -> most): ' + ' / '.join(f'{x:+.4f}' for x in desc['into_thirds']) + f"; median minutes from the first test to the next {desc['gap_min']:.0f}")
    print('described: by level family: ' + ', '.join(f'{k} {v[1]:+.4f} ({v[0]})' for k, v in desc['by_family'].items()))
    surv = {t: (1 if res[t]['effect'] > 0 else -1) for t in keys if res[t]['survives']}; print('SURVIVORS: ' + (json.dumps(surv) if surv else 'none'))
    json.dump({'tests': res, 'described': desc, 'survivors': surv}, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=str)


def confirm(dry=False):
    """dry = the same code on the screen years (already read): the cv-111 check, a separate command before the confirm years are read."""
    S = json.load(open(os.path.join(OUT, 'screen.json'))); surv = S['survivors']
    if not surv or (not dry and os.path.exists(os.path.join(OUT, 'confirm.json'))):
        sys.exit('refused: nothing survived the screen, or the confirm years were already read')
    if not dry:
        look_once('confirm', len(surv), f'Row 312 confirm: screen survivors {sorted(surv)} on {CONFIRM_FROM}..{END}, one-sided, Holm 0.05', {'survivors': surv})
    E = pd.read_parquet(os.path.join(OUT, 'events.parquet')); res, desc = analyse(E, *(('2016-01-01', SCREEN_TO) if dry else (CONFIRM_FROM, END)), list(surv)); ps = []
    for t, d in surv.items():
        r = res[t]; r['p_one'] = r['p'] / 2 if d * r['effect'] > 0 else 1 - r['p'] / 2; ps.append(r['p_one'])
    for (t, d), a in zip(surv.items(), C.holm(ps)):
        r = res[t]; r['p_holm'] = a; ok = a < ALPHA and d * r['effect'] >= FLOOR and (t not in ('T1', 'T4') or d < 0 or r['usd'] > 0)
        r['verdict'] = 'CONFIRMED' if ok else ('NOT SUPPORTED' if d * r['effect'] <= 0 else 'SAME DIRECTION, UNDER THE BAR'); show(t, r, f" (one-sided Holm {a:.4f})"); print(f"   -> {r['verdict']} " + ('(screen years: a code check, not a verdict)' if dry else f'on {CONFIRM_FROM[:4]}-{END[:4]}'))
    show('described: fade at EVERY first test', desc['first_test_fade'])
    if not dry:
        json.dump({'tests': res, 'described': desc}, open(os.path.join(OUT, 'confirm.json'), 'w'), indent=1, default=str)


def selftest():
    good = []; A = 100.0; mr = np.arange(570, 600); cl = np.r_[np.full(8, 990.0), 999.0, 1001.0, 995.0, 985.0, 992.0, 1000.5, 1003.0, np.full(15, 1004.0)]; pc = np.r_[990.0, cl[:-1]]; lo2, hi2 = np.fmin(cl - 0.5, pc), np.fmax(cl + 0.5, pc)
    q = sequence(1000.0, A, mr, pc, lo2, hi2, cl); t1 = q == (9, -1, 'D', 11, 13, -1)                      # touch at bar 9 from below, close 985 = 15 below -> defended at bar 11, next test bar 13 from below
    cl2 = np.r_[np.full(8, 990.0), 999.0, 1001.0, 1012.0, 1015.0, 1005.0, 999.5, np.full(16, 998.0)]; pc2 = np.r_[990.0, cl2[:-1]]; q2 = sequence(1000.0, A, mr, pc2, np.fmin(cl2 - 0.5, pc2), np.fmax(cl2 + 0.5, pc2), cl2)
    t1 &= q2 == (9, -1, 'R', 10, 13, 1) and sequence(1000.0, A, mr, np.r_[999.9, cl[:-1]], np.fmin(cl - 0.5, 999.9), np.fmax(cl + 0.5, 1000.2), cl) is None
    good.append(bool(t1)); print(f'S1 sequence hand cases (defended then retested from the same side; run over then retested from the other side; a touch before 09:35 voids the level): {"PASS" if t1 else "FAIL"}')
    ts = (np.arange(0, 400) * US).astype(np.int64); px = np.r_[np.linspace(98, 100, 11), np.linspace(100, 99.2, 30), np.linspace(99.2, 97.0, 359)]; sz = np.ones(400); sd = np.r_[np.ones(25), -np.ones(375)]
    i = touch_time(ts, px, 0, 100.0, -1); into, hold, v = signature(ts, px, sz, sd, i, 100.0, -1); ride, pts = fade(ts, px, i, -1, 10.0, True)
    t2 = bool(i == 10 and abs(into - (15 - 15) / 30) < 1e-9 and hold and v == 30 and ride == 1.0 and abs(pts - 1.0) < 1e-9)
    sd2 = np.r_[np.ones(31), -np.ones(369)]; into2 = signature(ts, px, sz, sd2, i, 100.0, -1)[0]; t2 &= bool(abs(into2 - (21 - 9) / 30) < 1e-9)
    good.append(t2); print(f'S2 trades: the touch trade is the first at the level, the signature covers 30 s from it (push into the level, back below = held), the short entered 30 s later reaches its target: {"PASS" if t2 else "FAIL"}')
    rng = np.random.default_rng(1); d = pd.to_datetime('2020-01-01') + pd.to_timedelta(rng.integers(0, 400, 6000), 'D'); mk = lambda mu: pd.DataFrame({'trade_date': d[:3000], 'ride': rng.choice([-1.0, 1.0], 3000) * 1.0 + mu, 'gross': 0.0, 'adr': 1.0})  # noqa: E731
    a, b, c_ = mk(0.2), mk(0.0), mk(0.0); t3 = bool(diff(a, b, '2020-06-01', 1)['p'] < 0.01 and diff(c_, b, '2020-06-01', 2)['p'] > 0.05)
    good.append(t3); print(f'S3 the difference test sees a planted +0.2 gap and passes two equal groups: {"PASS" if t3 else "FAIL"}')
    print('SELFTEST ' + ('PASS' if all(good) else 'FAIL') + f' ({sum(good)}/{len(good)})'); sys.exit(0 if all(good) else 1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'describe', 'screen', 'check', 'confirm']); a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True); {'selftest': selftest, 'describe': describe, 'screen': screen, 'check': lambda: confirm(True), 'confirm': confirm}[a.stage]()
