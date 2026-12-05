"""Touches of the plain price levels on 15 years, and fades with vs against a strong open (register row 308; FROZEN spec
docs/STRONG_OPEN_NEXT_TESTS_PREREG_20261205.md section 5; family / claim level_touches_20261205). A raw-bar test of the level IDEA
(hr-057), not a replay of the live detectors. Levels known before the touch: prior-day cash high / low (PD) and close (PDC), overnight
high / low 18:00-09:29 (ON), initial-balance high / low 09:30-10:29 (IB, from 10:30), running cash VWAP (after price was 0.10 ADR20 away).
Event: the first cash bar from 09:35 whose range (with the gap from the prior close) reaches the level; one event per level per session;
no event if it was reached 09:30-09:34. Trade: FADE at the next bar's open, +-0.25 ADR20, 120 minutes (opening_half_hour_vault.rides).
Stages: selftest | describe (outcome-free counts, no look) | screen (2016-2025, 9 cells two-sided Holm 0.10 + the strong-open split) |
        confirm (2011-02..2016-09-08, survivors only, one look, needs --user-go).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/level_touches.py <stage>"""
import argparse
import gc
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clock_times as C  # noqa: E402

OV, Q = C.OV, C.Q
FAMILY = CLAIM = 'level_touches_20261205'
OUT = os.path.join(OV.ROOT, 'scratch', 'edge_plan', 'level_touches')
K, HORIZON, NS, AWAY, MIN_N = 0.25, 120, OV.NS, 0.10, 300
RTH0, RTH1, FIRST, IB_END, LAST, NOON_SPLIT = 570, 960, 575, 630, 929, 660          # start minutes, New York
CELLS = ['PD_AM', 'PD_PM', 'PDC_AM', 'PDC_PM', 'ON_AM', 'ON_PM', 'VWAP_AM', 'VWAP_PM', 'IB']
SPLIT_FROM, SPLIT_TO = 598, 718                                                    # touch bars 09:58..11:58 = entries 09:59..11:59


# ---------------------------------------------------------------- levels and touches (no outcome)
def level_events(B):
    """One row per (session, level) first touch: ns of the touch bar, the fade's side, the level's family and the cell."""
    sm = (B.clock.to_numpy() - 1) % 1440; ns = B.ns.to_numpy(); kk = B.contract.to_numpy(); thin = B.thin.to_numpy(bool); td = B.trade_date.to_numpy()
    o, h, l, c, v = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close', 'volume')); adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float)))
    cuts = np.flatnonzero(np.r_[True, td[1:] != td[:-1], True]); rows = []; prev = None
    for a, b in zip(cuts[:-1], cuts[1:]):
        m = sm[a:b]; r = np.flatnonzero((m >= RTH0) & (m < RTH1)) + a; on = np.flatnonzero((m >= 1080) | (m < RTH0)) + a
        one = bool((kk[a:b] == kk[a]).all()); A = adr.get(td[a], np.nan); okday = len(r) >= 60 and one
        if okday and not thin[a] and np.isfinite(A) and A > 0 and r[0] > a:
            mr = sm[r]; pc = np.r_[c[r[0] - 1], c[r[:-1]]]; lo2, hi2 = np.fmin(l[r], pc), np.fmax(h[r], pc)

            def touch(L, start, early=True):
                inb = (lo2 <= L) & (L <= hi2)
                if early and inb[mr < FIRST].any():
                    return None
                j = np.flatnonzero(inb & (mr >= start) & (mr <= LAST))
                return None if (not len(j) or pc[j[0]] == L) else (int(j[0]), -1 if pc[j[0]] < L else 1)
            lv = []
            if prev is not None and prev[0] == kk[a]:
                lv += [('PDH', 'PD', prev[1], FIRST, True), ('PDL', 'PD', prev[2], FIRST, True), ('PDC', 'PDC', prev[3], FIRST, True)]
            if len(on) >= 60:
                lv += [('ONH', 'ON', h[on].max(), FIRST, True), ('ONL', 'ON', l[on].min(), FIRST, True)]
            ib = r[mr < IB_END]
            if len(ib) >= 50:
                lv += [('IBH', 'IB', h[ib].max(), IB_END, False), ('IBL', 'IB', l[ib].min(), IB_END, False)]
            for name, fam, L, start, early in lv:
                t = touch(L, start, early)
                if t:
                    rows.append((ns[r[t[0]]], td[a], kk[a], A, t[1], name, fam, int(mr[t[0]])))
            # running VWAP through the previous bar; armed once a close has been AWAY x ADR20 from the VWAP through that bar
            tp = (h[r] + l[r] + c[r]) / 3.0; cv = np.cumsum(v[r]); vw = np.where(cv > 0, np.cumsum(tp * v[r]) / np.where(cv > 0, cv, 1.0), np.nan)
            far = np.flatnonzero(np.abs(c[r] - vw) >= AWAY * A)
            if len(far):
                vp = np.r_[np.nan, vw[:-1]]; j = np.flatnonzero((lo2 <= vp) & (vp <= hi2) & (mr >= FIRST) & (mr <= LAST) & (np.arange(len(r)) > far[0]))
                if len(j) and pc[j[0]] != vp[j[0]]:
                    rows.append((ns[r[j[0]]], td[a], kk[a], A, -1 if pc[j[0]] < vp[j[0]] else 1, 'VWAP', 'VWAP', int(mr[j[0]])))
        prev = (kk[a], h[r].max(), l[r].min(), c[r[-1]]) if okday else None
    E = pd.DataFrame(rows, columns=['ns', 'trade_date', 'contract', 'adr', 's', 'level', 'fam', 'minute']).sort_values('ns').reset_index(drop=True)
    E['trade_date'] = pd.to_datetime(E.trade_date); E['cell'] = np.where(E.fam == 'IB', 'IB', E.fam + np.where(E.minute < NOON_SPLIT, '_AM', '_PM'))
    return E


def with_open(B, E):
    """Adds the 09:59 rule's event side of the day (s0, NaN if not an event day) and the split's window flag. No outcome."""
    T = OV.table(B, OV.RULES['IN_BEFORE']['clock'], OV.RULES['IN_BEFORE']['reading']); T = T[T.fifth][['trade_date', 's']].rename(columns={'s': 's0'})
    E = E.merge(T, on='trade_date', how='left'); E['split'] = E.s0.notna() & (E.minute >= SPLIT_FROM) & (E.minute <= SPLIT_TO); E['with_open'] = E.split & (E.s == E.s0)
    return E


# ---------------------------------------------------------------- statistics
def cstat(Z, Zy, stage, d=None, late=None):
    eff = float(Z.ride.mean()); h = pd.Timestamp(OV.HALVES_AT[stage]); dd = (1 if eff >= 0 else -1) if d is None else d
    p, ci, mde = C.p_two(Z.ride, Z.trade_date) if d is None else OV.p_one(d * Z.ride.to_numpy(float), Z.trade_date)
    rng = np.random.default_rng(308_007); pl = np.array([(Z.ride.to_numpy() * rng.choice([-1.0, 1.0], len(Z))).mean() for _ in range(2000)])
    best = Z.assign(g=dd * Z.gross).groupby('trade_date').g.sum().sort_values(ascending=False).index[:5]
    m = lambda q: [int(len(q)), float(q.ride.mean()) if len(q) else float('nan')]  # noqa: E731
    return dict(effect=eff, direction=dd, p=float(p), ci90=ci, mde=mde, n=int(len(Z)), days=int(Z.trade_date.nunique()), barriers=[int((Z.ride > 0).sum()), int((Z.ride < 0).sum()), int((Z.ride == 0).sum())],
                halves=[m(Z[Z.trade_date <= h]), m(Z[Z.trade_date > h])], es=m(Zy), usd=C.usd(Z, dd), placebo=float((np.abs(pl) >= abs(eff)).mean() if d is None else (dd * pl >= dd * eff).mean()),
                by_side={'long': m(Z[Z.s == 1]), 'short': m(Z[Z.s == -1])}, by_level={k: m(q) for k, q in Z.groupby('level')}, by_year={str(y): m(q) for y, q in Z.groupby(Z.trade_date.dt.year)},
                without_5_best_days=m(Z[~Z.trade_date.isin(best)]), late=late or {})


SPLIT_FAMS = ['IB', 'ON', 'PD', 'PDC']                                             # amendment A1 (outcome-free): VWAP has no against-side (441 vs 15), reported only


def split_stat(Z):
    """Amendment A1: fades on the open's side minus fades against it WITHIN each level family (IB, ON, PD, PDC), combined with weights fixed
    from the counts (n_with x n_against / their sum). Day-block and month-block bootstrap with the weights held fixed (the harder p)."""
    S = Z[Z.split]; cols, wts, parts = [], [], {}
    for f in SPLIT_FAMS + ['VWAP']:
        q = S[S.fam == f]; w, a = q[q.with_open], q[~q.with_open]; parts[f] = [int(len(w)), float(w.ride.mean()) if len(w) else float('nan'), int(len(a)), float(a.ride.mean()) if len(a) else float('nan')]
        if f in SPLIT_FAMS and len(w) >= 10 and len(a) >= 10:
            wts.append(len(w) * len(a) / (len(w) + len(a))); m = (S.fam == f).to_numpy(); wo = S.with_open.to_numpy()
            cols += [np.where(m & wo, S.ride, 0.0), (m & wo).astype(float), np.where(m & ~wo, S.ride, 0.0), (m & ~wo).astype(float)]
    wts = np.array(wts) / np.sum(wts); M = np.column_stack(cols); nf = len(wts)

    def comb(T):
        with np.errstate(invalid='ignore', divide='ignore'):
            return sum(wts[k] * (T[..., 4 * k] / T[..., 4 * k + 1] - T[..., 4 * k + 2] / T[..., 4 * k + 3]) for k in range(nf))
    diff = float(comb(M.sum(axis=0))); out = []
    for key in (S.trade_date.to_numpy(), S.trade_date.dt.to_period('M').astype(str).to_numpy()):
        G = pd.DataFrame(M).groupby(key).sum().to_numpy(); rng = np.random.default_rng(308_101); x = comb(G[rng.integers(0, len(G), (4000, len(G)))].sum(axis=1)); out.append(x[np.isfinite(x)])
    p = max(min(1.0, 2 * min((x <= 0).mean(), (x >= 0).mean())) for x in out); sd = max(np.std(x) for x in out); x = out[0]; pw, pa = S[S.with_open], S[~S.with_open]
    return dict(diff=diff, p=float(p), ci90=[float(np.percentile(x, 5)), float(np.percentile(x, 95))], mde=float(2.80 * sd), with_=[int(len(pw)), float(pw.ride.mean())], against=[int(len(pa)), float(pa.ride.mean())],
                pooled_raw_diff=float(pw.ride.mean() - pa.ride.mean()), days=int(S.trade_date.nunique()), weights={f: float(w) for f, w in zip(SPLIT_FAMS, wts)}, by_fam=parts)


def evaluate(stage, first=None):
    X, late = {}, {}
    for root in ('NQ', 'ES'):
        B = OV.frame(root, stage); E = with_open(B, level_events(B)); E = E[E.trade_date >= pd.Timestamp(first)].reset_index(drop=True) if first else E
        X[root] = OV.rides(B, E, 0, K, HORIZON)
        if root == 'NQ':
            for d in (1, 2):
                Zl = OV.rides(B, E, d, K, HORIZON); late[d] = {cn: float(q.ride.mean()) for cn, q in Zl.groupby('cell')}
        del B; gc.collect()
    return X, late


def show(n, r, extra=''):
    print(f"{n}: n {r['n']} on {r['days']} days, targets minus stops {r['effect']:+.4f} [90% {r['ci90'][0]:+.4f}, {r['ci90'][1]:+.4f}], p {r['p']:.4f}{extra}, target / stop / neither {r['barriers']}, MDE {r['mde']:.3f}")
    print(f"   halves {r['halves'][0][1]:+.4f} ({r['halves'][0][0]}) / {r['halves'][1][1]:+.4f} ({r['halves'][1][0]}); ES {r['es'][1]:+.4f} ({r['es'][0]}); dollars in its direction ({'fade' if r['direction'] > 0 else 'break'}) {r['usd']:+.2f}; "
          f"placebo {r['placebo']:.4f}; without 5 best days {r['without_5_best_days'][1]:+.4f}; late " + ', '.join(f'{d}m {v:+.4f}' for d, v in r['late'].items()))
    print(f"   long fades {r['by_side']['long'][1]:+.4f} ({r['by_side']['long'][0]}) / short fades {r['by_side']['short'][1]:+.4f} ({r['by_side']['short'][0]}); by level " + ', '.join(f"{k} {v[1]:+.4f} ({v[0]})" for k, v in r['by_level'].items()))
    print('   by year: ' + ', '.join(f"{y} {v[1]:+.3f} ({v[0]})" for y, v in r['by_year'].items()), flush=True)


def show_split(tag, s):
    print(f"{tag}: within level family, fades on the open's side minus against it = {s['diff']:+.4f} [90% {s['ci90'][0]:+.4f}, {s['ci90'][1]:+.4f}] (pooled raw: {s['with_'][1]:+.4f} n {s['with_'][0]} minus {s['against'][1]:+.4f} n {s['against'][0]} = {s['pooled_raw_diff']:+.4f}), "
          f"two-sided p {s['p']:.4f}, MDE {s['mde']:.3f}, {s['days']} event days")
    print('   by level family (with n, with, against n, against): ' + ', '.join(f"{f} {v[0]} {v[1]:+.3f} / {v[2]} {v[3]:+.3f}" for f, v in s['by_fam'].items()), flush=True)


# ---------------------------------------------------------------- stages
def describe():
    for root in ('NQ', 'ES'):
        B = OV.frame(root, 'calib'); E = with_open(B, level_events(B)); has = pd.Series(B.ns.to_numpy()).isin(E.ns.to_numpy() + NS).sum()
        print(f'{root}: sessions {B.trade_date.nunique()}, touches {len(E)}, entry bar present {has / len(E):.4f}')
        print('   by cell (events / days): ' + ', '.join(f"{cn} {int((E.cell == cn).sum())} / {E[E.cell == cn].trade_date.nunique()}" for cn in CELLS))
        print('   by level: ' + ', '.join(f'{k} {n}' for k, n in E.level.value_counts().items()) + f"; long fades {int((E.s == 1).sum())} / short fades {int((E.s == -1).sum())}")
        S = E[E.split]; print(f"   strong-open split: {len(S)} touches on {S.trade_date.nunique()} event days: on the open's side {int(S.with_open.sum())}, against {int((~S.with_open).sum())}; by family "
                              + ', '.join(f"{f} {int(q.with_open.sum())} / {int((~q.with_open).sum())}" for f, q in S.groupby('fam')))
        del B; gc.collect()


def screen():
    look_once('calib', 10, 'Row 308 screen: first cash-session touches of prior-day high / low / close, overnight high / low, initial-balance high / low and the running VWAP, faded at the next bar open, 2016-2025 NQ: 9 cells two-sided Holm 0.10 + the strong-open split (fades with minus against the 09:59 side)', {'cells': CELLS, 'k': K, 'horizon': HORIZON, 'away': AWAY})
    X, late = evaluate('calib'); Z, Zy = X['NQ'], X['ES']; res = {cn: cstat(Z[Z.cell == cn], Zy[Zy.cell == cn], 'calib', late={d: late[d].get(cn, float('nan')) for d in late}) for cn in CELLS}
    for cn, a in zip(CELLS, C.holm([res[cn]['p'] for cn in CELLS])):
        r = res[cn]; r['p_holm'] = a; d = r['direction']
        r['survives'] = bool(a < C.A_SCREEN and abs(r['effect']) >= C.FLOOR and r['n'] >= MIN_N and d * r['halves'][0][1] > 0 and d * r['halves'][1][1] > 0 and d * r['es'][1] > 0)
        show(cn, r, f" (Holm {a:.4f})"); print(f"   -> {'SURVIVES the screen (' + ('the fade works' if d > 0 else 'the break works') + ')' if r['survives'] else 'does not survive'}")
    sp, spy = split_stat(Z), split_stat(Zy); show_split('STRONG-OPEN SPLIT NQ', sp); show_split('STRONG-OPEN SPLIT ES', spy); h = pd.Timestamp(OV.HALVES_AT['calib'])
    hv = [split_stat(Z[Z.trade_date <= h])['diff'], split_stat(Z[Z.trade_date > h])['diff']]; sgn = 1 if sp['diff'] >= 0 else -1
    sp['halves'] = hv; sp['es_diff'] = spy['diff']; sp['shown'] = bool(sp['p'] < 0.05 and sgn * hv[0] > 0 and sgn * hv[1] > 0 and sgn * spy['diff'] > 0)
    print(f"   halves {hv[0]:+.4f} / {hv[1]:+.4f}; ES {spy['diff']:+.4f} -> {'SHOWN on this history' if sp['shown'] else 'NOT SHOWN'}")
    surv = {cn: res[cn]['direction'] for cn in CELLS if res[cn]['survives']}
    print('SURVIVORS: ' + (json.dumps(surv) if surv else 'no cell') + ('; the split goes to 2011-2016 too' if sp['shown'] else '; the split does not'))
    Z.to_parquet(os.path.join(OUT, 'calib_NQ.parquet')); Zy.to_parquet(os.path.join(OUT, 'calib_ES.parquet'))
    json.dump({'cells': res, 'split': sp, 'split_es': spy, 'survivors': surv, 'split_direction': sgn if sp['shown'] else 0}, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=str)


def look_once(stage, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{stage}.txt')
    if not os.path.exists(mk):
        a, b = OV.WINDOWS[stage]
        lk = dict(family=FAMILY, dataWindow=('VAULT ' if stage == 'vault' else '') + f'{a}..{b} NQ+ES 1-min bars (full-history stitched series)', kind='EXPLORE', tests=tests, label=label,
                  script='scripts/edge_plan/level_touches.py', prereg=C.PREREG, claimSlug=CLAIM, ref=f'level_touches_20261205_{stage}1', notes=notes)
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=OV.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']) + '\n')
    print('look', open(mk).read().strip(), flush=True)


def confirm(user_go):
    rp, sp = os.path.join(OUT, 'confirm.json'), os.path.join(OUT, 'screen.json')
    if os.path.exists(rp):
        sys.exit('2011-2016 was already opened for this family (' + rp + ')')
    if not user_go or not os.path.exists(sp):
        sys.exit("refused: needs the screen's result and --user-go with the user's words")
    S = json.load(open(sp)); surv, sd = S['survivors'], int(S['split_direction'])
    if not surv and not sd:
        sys.exit('refused: nothing survived the screen; 2011-2016 stays closed')
    look_once('vault', len(surv) + (1 if sd else 0), f'Row 308 confirm: screen survivors {sorted(surv)}' + (' + the strong-open split' if sd else '') + ' on 2011-02..2016-09-08, one-sided in the found direction, Holm 0.05', {'user_go': user_go, 'vault': True, 'survivors': surv, 'split_direction': sd})
    X, late = evaluate('vault', C.VAULT_FROM); Z, Zy = X['NQ'], X['ES']; Z.to_parquet(os.path.join(OUT, 'vault_NQ.parquet')); Zy.to_parquet(os.path.join(OUT, 'vault_ES.parquet'))
    res = {cn: cstat(Z[Z.cell == cn], Zy[Zy.cell == cn], 'vault', d=int(surv[cn]), late={d: late[d].get(cn, float('nan')) for d in late}) for cn in surv}; ps = [res[cn]['p'] for cn in surv]; out = {'cells': res, 'user_go': user_go}
    if sd:
        s, sy = split_stat(Z), split_stat(Zy); h = pd.Timestamp(OV.HALVES_AT['vault']); hv = [split_stat(Z[Z.trade_date <= h])['diff'], split_stat(Z[Z.trade_date > h])['diff']]
        s['p_one'] = s['p'] / 2 if sd * s['diff'] > 0 else 1 - s['p'] / 2; s['halves'] = hv; s['es_diff'] = sy['diff']; ps.append(s['p_one']); out['split'] = s
    adj = C.holm(ps)
    for cn, a in zip(surv, adj):
        r = res[cn]; d = int(surv[cn]); r['p_holm'] = a
        r['checks'] = dict(p=a < C.A_CONFIRM, floor=d * r['effect'] >= C.FLOOR, halves=d * r['halves'][0][1] > 0 and d * r['halves'][1][1] > 0, es=d * r['es'][1] > 0, usd=r['usd'] > 0, placebo=r['placebo'] < 0.05)
        r['verdict'] = 'CONFIRMED' if all(r['checks'].values()) else ('NOT SUPPORTED' if d * r['effect'] <= 0 else 'SAME DIRECTION, UNDER THE BAR'); show(cn, r, f" (Holm {a:.4f}, one-sided)"); print(f"   BAR {r['checks']} -> {r['verdict']}")
    if sd:
        s = out['split']; s['p_holm'] = adj[-1]; s['confirmed'] = bool(adj[-1] < C.A_CONFIRM and sd * s['halves'][0] > 0 and sd * s['halves'][1] > 0 and sd * s['es_diff'] > 0)
        show_split('STRONG-OPEN SPLIT NQ', s); print(f"   one-sided p {s['p_one']:.4f} (Holm {adj[-1]:.4f}); halves {s['halves'][0]:+.4f} / {s['halves'][1]:+.4f}; ES {s['es_diff']:+.4f} -> {'CONFIRMED' if s['confirmed'] else 'NOT CONFIRMED'}")
    json.dump(out, open(rp, 'w'), indent=1, default=str)


# ---------------------------------------------------------------- selftest (synthetic only)
def synth(n_days, seed, plant=0.0):
    """Random-walk minute bars 18:00-16:59 New York; plant > 0: after the first cash touch (from 09:35) of the prior day's high or low, drift back for 120 bars."""
    rng = np.random.default_rng(seed); days = pd.bdate_range('2018-01-02', periods=n_days); parts = []; px = 5000.0; pd_hl = None
    for d in days:
        t = pd.date_range(pd.Timestamp(d, tz='America/New_York') - pd.Timedelta(hours=6), periods=1380, freq='min'); r = rng.normal(0, 1.0, 1380); mn = np.asarray(t.hour * 60 + t.minute)
        if plant and pd_hl:
            c = px + np.cumsum(r)
            for i in np.flatnonzero((mn >= FIRST) & (mn <= LAST)):
                hit = [L for L in pd_hl if min(c[i - 1], c[i]) - 0.25 <= L <= max(c[i - 1], c[i]) + 0.25]
                if hit:
                    r[i + 1:i + 121] += plant * (-1 if c[i - 1] < hit[0] else 1); break
        c = px + np.cumsum(r); o = np.r_[px, c[:-1]]; px = c[-1]; hi, lo = np.maximum(o, c) + 0.25, np.minimum(o, c) - 0.25; cash = (mn >= RTH0) & (mn < RTH1); pd_hl = (hi[cash].max(), lo[cash].min())
        parts.append(pd.DataFrame({'contract': 'X', 'open': o, 'high': hi, 'low': lo, 'close': c, 'volume': 100.0, 'bid_volume': 50.0, 'ask_volume': 50.0, 'trade_date': d}, index=t.tz_convert('UTC')))
    d = pd.concat(parts); d.index.name = 'ts_utc'
    return OV.frame_from(d.reset_index())


def recount_ok(B, E, n, seed=1):
    """Slow, separate recount of n sampled events (outcome-free): the level from bars before the touch, the touch bar reaches it (with the
    gap from the prior close), no earlier cash bar does, the side is the fade, the entry bar is the next bar."""
    sm = (B.clock.to_numpy() - 1) % 1440; good = True; dates = np.sort(B.trade_date.unique())
    for _, e in E.sample(min(n, len(E)), random_state=seed).iterrows():
        D = B[B.trade_date == e.trade_date]; m = sm[D.index]; P = B[B.trade_date == dates[np.searchsorted(dates, np.datetime64(e.trade_date)) - 1]]; pm = sm[P.index]; pr = P[(pm >= RTH0) & (pm < RTH1)]
        on = D[(m >= 1080) | (m < RTH0)]; ibb = D[(m >= RTH0) & (m < IB_END)]
        L = {'PDH': pr.high.max(), 'PDL': pr.low.min(), 'PDC': pr.close.iloc[-1] if len(pr) else np.nan, 'ONH': on.high.max(), 'ONL': on.low.min(), 'IBH': ibb.high.max(), 'IBL': ibb.low.min()}.get(e.level)
        t = D[D.ns == e.ns].iloc[0]; pc = B.close[t.name - 1]
        if L is None:                                                            # VWAP: recount through the previous bar
            q = D[(m >= RTH0) & (m < RTH1) & (D.ns < e.ns)]; L = float((((q.high + q.low + q.close) / 3) * q.volume).sum() / q.volume.sum())
        good &= bool(min(t.low, pc) <= L <= max(t.high, pc)) and e.s == (-1 if pc < L else 1) and FIRST <= e.minute <= LAST and B.trade_date[t.name - 1] == e.trade_date
        if e.level in ('PDH', 'PDL', 'PDC', 'ONH', 'ONL'):
            q = D[(m >= RTH0) & (m < RTH1) & (D.ns < e.ns)]; pq = B.close[q.index - 1].to_numpy(); good &= not ((np.minimum(q.low.to_numpy(), pq) <= L) & (L <= np.maximum(q.high.to_numpy(), pq))).any()
    return bool(good)


def recount():
    """Outcome-free check on the real bars: 400 sampled touches of each root recounted the slow way."""
    for root in ('NQ', 'ES'):
        B = OV.frame(root, 'calib'); E = level_events(B); print(f'{root}: 400 of {len(E)} real touches recounted the slow way: {"ALL EQUAL" if recount_ok(B, E, 400, seed=308) else "MISMATCH"}', flush=True); del B; gc.collect()


def selftest():
    ok = []; B = synth(60, 3); E = level_events(B); sm = (B.clock.to_numpy() - 1) % 1440
    # S1: every level equals a slow recount from bars BEFORE the touch, the touch bar really reaches it, nothing earlier from 09:35 does, the side is the fade
    good = len(E) > 100 and recount_ok(B, E, 60)
    ok.append((f'S1 levels, touch bar and side recounted on 60 sampled events of {len(E)}', bool(good)))
    # S2: no lookahead: scrambling every bar after a touch bar leaves that event unchanged
    e = E.iloc[len(E) // 2]; B2 = B.copy(); mk = (B2.ns > e.ns) & (B2.trade_date == e.trade_date); B2.loc[mk, ['open', 'high', 'low', 'close']] = B2.loc[mk, ['open', 'high', 'low', 'close']] + 300.0
    E2 = level_events(B2); f = E2[(E2.trade_date == e.trade_date) & (E2.level == e.level)]
    ok.append(('S2 an event does not depend on any bar after its touch bar', bool(len(f) == 1 and f.ns.iloc[0] == e.ns and f.s.iloc[0] == e.s)))
    # S3: a random walk has no fade edge (5 families of 9 cells at Holm 0.10: at most 2 with a survivor, cv-120); S4: a planted reversal at PD is found
    fam = 0
    for seed in range(5):
        Bn = synth(260, 200 + seed); Zn = OV.rides(Bn, level_events(Bn), 0, K, HORIZON); ps, es = [], []
        for cn in CELLS:
            q = Zn[Zn.cell == cn]; ps.append(C.p_two(q.ride, q.trade_date)[0] if len(q) > 30 else 1.0); es.append(abs(q.ride.mean()) if len(q) > 30 else 0.0)
        fam += int(any(a < C.A_SCREEN and x >= C.FLOOR for a, x in zip(C.holm(ps), es)))
    ok.append((f'S3 random walk: families with a survivor {fam} of 5 (allowed up to 2)', fam <= 2))
    Bp = synth(400, 9, plant=0.15); Zp = OV.rides(Bp, level_events(Bp), 0, K, HORIZON); q = Zp[Zp.fam == 'PD']; pp = C.p_two(q.ride, q.trade_date)[0]
    ok.append((f'S4 planted reversal at the prior-day extremes: n {len(q)}, effect {q.ride.mean():+.3f}, p {pp:.4f}', bool(q.ride.mean() > 0.1 and pp < 0.01)))
    for name, g in ok:
        print(('PASS  ' if g else 'FAIL  ') + name)
    sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'describe', 'recount', 'screen', 'confirm']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    {'selftest': selftest, 'describe': describe, 'recount': recount, 'screen': screen, 'confirm': lambda: confirm(a.user_go)}[a.stage]()
