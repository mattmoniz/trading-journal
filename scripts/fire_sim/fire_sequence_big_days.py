#!/usr/bin/env python3
"""Register row 342 (docs/FIRE_SEQUENCE_BIG_DAYS_PREREG_20261206.md): does the order of the fires, or the day or week before, raise the
odds of a very good day for the all-on paper account? Stages: selftest | probe (counts only, no outcome) | run | audit.
Parts A, A2, B read row 341's saved fire table (blind streams already without dollars). Part C reads NQ bars to 2025-05-16 only."""
import bisect
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'grind_up'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))

FAMILY, FAMILY_C = 'fire_sequence_big_days_20261206', 'day_after_day_shape_10y_20261206'
PREREG = 'docs/FIRE_SEQUENCE_BIG_DAYS_PREREG_20261206.md'
SRC = os.path.join(ROOT, 'scratch', 'fire_sim', 'big_days_anatomy')
OUT = os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sequence')
MIN_SESS, MIN_STRATA, PERMS, TOP, ZCAP, MIN_LEVELS = 15, 3, 1000, 0.2, 3.0, 5
BOUNDARY, HI, C_FROM, RECENT = '2026-10-12', '2025-05-16', '2016-10-03', '2023-01-03'
ROLL_DAYS = {'2026-06-16', '2026-09-14', '2026-09-15'}


def look(family, window, tests, label, script='scripts/fire_sim/fire_sequence_big_days.py', out=None, prereg=None, user_words=None):
    """Log one ledger look for a family (hr-023), once: the look id is kept beside the outputs. Shared by rows 342, 343, 344."""
    out = out or OUT
    os.makedirs(out, exist_ok=True)
    mk = os.path.join(out, f'look_{family}.txt')
    if os.path.exists(mk) and open(mk).read().strip().isdigit():
        return int(open(mk).read().strip())
    code = hashlib.sha256(open(os.path.join(ROOT, script), 'rb').read()).hexdigest()[:16]
    lk = dict(family=family, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script=script, prereg=prereg or PREREG, claimSlug=family,
              notes={'user_words': user_words or 'one set up fires and then a particular second set up fires ... following another type of day, maybe or type of week', 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    open(mk, 'w').write(str(lid))
    return int(lid)


def load():
    F = pd.read_parquet(os.path.join(SRC, 'fires_masked.parquet')).rename(columns={'eff_session_date': 'day'})
    D = pd.read_parquet(os.path.join(SRC, 'days.parquet')).sort_values('day').reset_index(drop=True)
    F['clock'] = (F.fired_ts - (pd.to_datetime(F.day) - pd.Timedelta(hours=6))).dt.total_seconds()   # seconds since the 18:00 ET open
    F['side'] = np.where(F.direction == 'LONG', 1, -1)
    F['tok'] = F.fam + ':' + F.direction.str[0]
    F['y'] = F.y.fillna(0.0)
    F = F.sort_values(['day', 'clock', 'id']).reset_index(drop=True)
    D['stratum'] = D.day.str[:7].replace({'2026-12': '2026-11'})
    F['stratum'] = F.day.str[:7].replace({'2026-12': '2026-11'})
    return F, D


def loo_z(R):
    """Each row against the other rows of the same column (their mean and spread), capped."""
    n = R.shape[0]
    mu = (R.sum(0)[None, :] - R) / (n - 1)
    var = (((R ** 2).sum(0)[None, :] - R ** 2) / (n - 1) - mu ** 2) * (n - 1) / (n - 2)
    sd = np.sqrt(np.clip(var, 0, None))
    ok = sd > 1e-9
    return np.clip(np.where(ok, (R - mu) / np.where(ok, sd, 1.0), 0.0), -ZCAP, ZCAP)


def fifths(R):
    """Strictly inside the top / bottom fifth of the column (ties at the edge are not counted)."""
    n = R.shape[0]
    k = int(round(TOP * n))
    srt = np.sort(R, axis=0)
    return R > srt[n - k - 1][None, :], R < srt[k][None, :]


def curves(F, D):
    """Per month: sessions, every fire clock time, and the dollars from that clock time to the session end for every session."""
    out = {}
    for s, g in D.groupby('stratum', sort=True):
        days = list(g.day)
        sub = F[F.day.isin(days)]
        taus = np.unique(sub.clock.to_numpy())
        R = np.zeros((len(days), len(taus)))
        for i, d in enumerate(days):
            x = sub[sub.day == d]
            c, y = x.clock.to_numpy(), x.y.to_numpy()
            tail = np.concatenate([np.cumsum(y[::-1])[::-1], [0.0]])
            R[i] = tail[np.searchsorted(c, taus, side='left')]
        top, bot = fifths(R)
        out[s] = dict(days=days, taus=taus, R=R, Z=loo_z(R), top=top, bot=bot)
    return out


def session_chains(by, toks):
    """Yield (chain, completion clock) for one session: earliest completion, strict time order, different names."""
    for a in toks:
        ta = by[a][0]
        yield (a,), ta
        for b in toks:
            if b == a:
                continue
            i = bisect.bisect_right(by[b], ta)
            if i == len(by[b]):
                continue
            tb = by[b][i]
            yield (a, b), tb
            for c in toks:
                if c == a or c == b:
                    continue
                j = bisect.bisect_right(by[c], tb)
                if j < len(by[c]):
                    yield (a, b, c), by[c][j]


def chains(F):
    """Kept chains -> events (day, completion clock). Two passes so only kept chains are stored."""
    strata = sorted(F.stratum.unique())
    si = {s: i for i, s in enumerate(strata)}
    tk = F.groupby('tok').agg(n=('day', 'nunique'), m=('stratum', 'nunique'))
    keep_tok = set(tk[(tk.n >= MIN_SESS) & (tk.m >= MIN_STRATA)].index)
    sess = []
    for d, g in F[F.tok.isin(keep_tok)].groupby('day', sort=True):
        by = {t: x.clock.tolist() for t, x in g.groupby('tok')}
        sess.append((d, si[g.stratum.iloc[0]], by, sorted(by)))
    cnt = {}
    for d, s, by, toks in sess:
        for ch, _ in session_chains(by, toks):
            v = cnt.get(ch)
            if v is None:
                v = cnt[ch] = [0] * len(strata)
            v[s] += 1
    kept = {ch for ch, v in cnt.items() if sum(v) >= MIN_SESS and sum(1 for x in v if x > 0) >= MIN_STRATA}
    ev = {ch: [] for ch in kept}
    for d, s, by, toks in sess:
        for ch, t in session_chains(by, toks):
            if ch in kept:
                ev[ch].append((d, t))
    return ev, len(keep_tok), len(cnt)


def index_events(ev, C):
    """Flat arrays: chain index, month, session row in the month, clock column."""
    pats = sorted(ev, key=lambda p: (len(p), p))
    where = {d: (s, i) for s, c in C.items() for i, d in enumerate(c['days'])}
    P, S, I, J = [], [], [], []
    skeys = sorted(C)
    for k, p in enumerate(pats):
        for d, t in ev[p]:
            s, i = where[d]
            j = int(np.searchsorted(C[s]['taus'], t))
            assert C[s]['taus'][j] == t
            P.append(k); S.append(skeys.index(s)); I.append(i); J.append(j)
    return pats, skeys, np.array(P), np.array(S), np.array(I), np.array(J)


def chain_stats(pats, skeys, P, S, I, J, C, D):
    n = np.bincount(P, minlength=len(pats)).astype(float)
    z = np.zeros(len(P)); tp = np.zeros(len(P)); bt = np.zeros(len(P)); etp = np.zeros(len(P)); ebt = np.zeros(len(P))
    for q, s in enumerate(skeys):
        m = S == q
        c = C[s]
        z[m], tp[m], bt[m] = c['Z'][I[m], J[m]], c['top'][I[m], J[m]], c['bot'][I[m], J[m]]
        etp[m], ebt[m] = c['top'].mean(0)[J[m]], c['bot'].mean(0)[J[m]]
    agg = lambda v: np.bincount(P, weights=v, minlength=len(pats)) / n
    return n, agg(z), agg(z) * np.sqrt(n), agg(tp), agg(bt), agg(etp), agg(ebt), z


def null_max(pats, skeys, P, S, I, J, C, n, lens, seed=11):
    """Largest and smallest T over all chains under the two yardsticks, and the count of chains past +-2.5."""
    rng = np.random.default_rng(seed)
    masks = [S == q for q in range(len(skeys))]
    out = {k: dict(mx=[], mn=[], hi=[], lo=[], mx3=[]) for k in ('swap', 'flip')}
    for _ in range(PERMS):
        for kind in ('swap', 'flip'):
            z = np.zeros(len(P))
            for q, s in enumerate(skeys):
                m, Z = masks[q], C[s]['Z']
                if kind == 'swap':
                    z[m] = Z[rng.permutation(Z.shape[0])[I[m]], J[m]]
                else:
                    z[m] = rng.choice([-1.0, 1.0], Z.shape[0])[I[m]] * Z[I[m], J[m]]
            T = np.bincount(P, weights=z, minlength=len(pats)) / np.sqrt(n)
            o = out[kind]
            o['mx'].append(T.max()); o['mn'].append(T.min()); o['hi'].append(int((T >= 2.5).sum())); o['lo'].append(int((T <= -2.5).sum()))
            o['mx3'].append(T[lens == 3].max() if (lens == 3).any() else np.nan)
    return {k: {a: np.array(b) for a, b in v.items()} for k, v in out.items()}


def clock_str(sec):
    h = (18 * 3600 + int(sec)) // 3600 % 24
    return f'{h:02d}:{int(sec) % 3600 // 60:02d}'


def part_a(F, D, C):
    ev, n_tok, n_seen = chains(F)
    pats, skeys, P, S, I, J = index_events(ev, C)
    lens = np.array([len(p) for p in pats])
    n, mz, T, tp, bt, etp, ebt, z = chain_stats(pats, skeys, P, S, I, J, C, D)
    nul = null_max(pats, skeys, P, S, I, J, C, n, lens)
    day_top = dict(zip(D.day, D.top5))
    days_of = {p: [d for d, _ in ev[p]] for p in pats}
    med_t = {p: float(np.median([t for _, t in ev[p]])) for p in pats}

    def row(k):
        p = pats[k]
        ds = np.array(days_of[p]); zz = z[P == k]
        pre = ds < BOUNDARY
        return dict(chain=' > '.join(p), n=int(n[k]), z=round(float(mz[k]), 2), T=round(float(T[k]), 2), top=round(float(tp[k]), 2), bottom=round(float(bt[k]), 2),
                    top_expected=round(float(etp[k]), 2), bottom_expected=round(float(ebt[k]), 2), whole_day_top=round(float(np.mean([day_top[d] for d in ds])), 2),
                    median_time=clock_str(med_t[p]), before=[int(pre.sum()), round(float(zz[pre].mean()), 2) if pre.any() else None],
                    after=[int((~pre).sum()), round(float(zz[~pre].mean()), 2) if (~pre).any() else None])

    order = np.argsort(-T)
    k_best = int(order[0])
    p_of = lambda arr, obs: float((1 + (arr >= obs).sum()) / (len(arr) + 1))
    res = dict(names_kept=n_tok, chains_seen=n_seen, chains_kept=int(len(pats)), by_length={int(L): int((lens == L).sum()) for L in (1, 2, 3)},
               best=row(k_best), p_search_swap=p_of(nul['swap']['mx'], T[k_best]), p_search_flip=p_of(nul['flip']['mx'], T[k_best]),
               bar95={k: round(float(np.quantile(v['mx'], 0.95)), 2) for k, v in nul.items()}, bar95_low={k: round(float(np.quantile(v['mn'], 0.05)), 2) for k, v in nul.items()},
               worst=row(int(order[-1])), p_search_low={k: float((1 + (v['mn'] <= T[order[-1]]).sum()) / (PERMS + 1)) for k, v in nul.items()},
               count_hi=int((T >= 2.5).sum()), count_lo=int((T <= -2.5).sum()),
               count_hi_null={k: [float(np.median(v['hi'])), float(np.quantile(v['hi'], 0.95)), p_of(v['hi'], int((T >= 2.5).sum()))] for k, v in nul.items()},
               count_lo_null={k: [float(np.median(v['lo'])), float(np.quantile(v['lo'], 0.95)), p_of(v['lo'], int((T <= -2.5).sum()))] for k, v in nul.items()},
               top8=[row(int(k)) for k in order[:8]], bottom5=[row(int(k)) for k in order[::-1][:5]])
    res['pass'] = bool(max(res['p_search_swap'], res['p_search_flip']) < 0.05)
    idx = {p: k for k, p in enumerate(pats)}
    lad = []
    for k in [int(k) for k in order if lens[k] == 3][:5]:
        p = pats[k]
        lad.append([row(idx[q]) for q in (p[:1], p[:2], p) if q in idx])
    res['ladders'] = lad
    tri = [k for k in range(len(pats)) if lens[k] == 3 and pats[k][:1] in idx and pats[k][:2] in idx]
    up = [mz[idx[pats[k][:1]]] < mz[idx[pats[k][:2]]] < mz[k] for k in tri]
    res['ladder_share_rising'] = [int(np.sum(up)), len(tri)]          # by luck about 1 in 6
    return res


def day_scores(D):
    """Each session's dollars against the other sessions of its month, and the month's top / bottom fifth."""
    D = D.copy()
    D['zday'], D['top5'], D['bot5'] = np.nan, False, False
    for _, g in D.groupby('stratum'):
        R = g.usd.to_numpy(float)[:, None]
        t, b = fifths(R)
        D.loc[g.index, 'zday'], D.loc[g.index, 'top5'], D.loc[g.index, 'bot5'] = loo_z(R)[:, 0], t[:, 0], b[:, 0]
    return D


def staircase(F):
    """Before each fire (earlier clock times only): lean of the levels reached going up vs going down so far in the session."""
    lean, tot = np.full(len(F), np.nan), np.zeros(len(F), int)
    clock, side, fade, lvl, day = F.clock.to_numpy(), F.side.to_numpy(), F.is_fade.to_numpy(), F.base_level.to_numpy(), F.day.to_numpy()
    i, n = 0, len(F)
    while i < n:
        j, up, dn = i, set(), set()
        while j < n and day[j] == day[i]:
            k = j
            while k < n and day[k] == day[i] and clock[k] == clock[j]:
                k += 1
            t = len(up) + len(dn)
            tot[j:k] = t
            if t >= MIN_LEVELS:
                lean[j:k] = (len(up) - len(dn)) / t
            for q in range(j, k):
                (up if (-side[q] if fade[q] == 1 else side[q]) > 0 else dn).add(lvl[q])
            j = k
        i = j
    return lean, tot


def boot_two(y, a, b, unit, iid=False, reps=2000, seed=5):
    """Pooled mean(y | a) - mean(y | b); units resampled (sessions in blocks by the kit's stationary index, or whole weeks at random)."""
    import validate as V
    y0 = np.asarray(y, float)
    fin = np.isfinite(y0)
    a, b, y0 = np.asarray(a, bool) & fin, np.asarray(b, bool) & fin, np.nan_to_num(y0)
    u, inv = np.unique(np.asarray(unit), return_inverse=True)
    f = lambda w: np.bincount(inv, weights=w, minlength=len(u))
    sa, na, sb, nb = f(y0 * a), f(a.astype(float)), f(y0 * b), f(b.astype(float))
    if na.sum() < 5 or nb.sum() < 5:
        return dict(n_a=int(na.sum()), n_b=int(nb.sum()))
    d = sa.sum() / na.sum() - sb.sum() / nb.sum()
    rng = np.random.default_rng(seed)
    if iid:
        idx = rng.integers(0, len(u), (reps, len(u)))
    else:
        try:
            blk = V.optimal_block(sa - sb)
        except Exception:
            blk = 3
        idx = V._stationary_idx(len(u), blk, reps, rng)
    with np.errstate(divide='ignore', invalid='ignore'):
        bd = sa[idx].sum(1) / na[idx].sum(1) - sb[idx].sum(1) / nb[idx].sum(1)
    bd = bd[np.isfinite(bd)]
    return dict(diff=round(float(d), 3), mean_a=round(float(sa.sum() / na.sum()), 3), mean_b=round(float(sb.sum() / nb.sum()), 3), n_a=int(na.sum()), n_b=int(nb.sum()),
                p_one=float((1 + (bd - d >= d).sum()) / (len(bd) + 1)), p_two=float(min(1.0, 2 * min(1 + (bd <= 0).sum(), 1 + (bd >= 0).sum()) / (len(bd) + 1))),
                band90=[round(float(np.quantile(bd, 0.05)), 3), round(float(np.quantile(bd, 0.95)), 3)])


def stair_frame(F):
    lean, tot = staircase(F)
    G = F.assign(lean=lean, tot=tot)
    G = G[np.isfinite(G.lean) & (G.lean != 0)].copy()
    G['withs'] = G.side.to_numpy() == np.sign(G.lean.to_numpy())
    G['state'] = np.where(G.lean.abs() >= 2 / 3, 'one-sided', np.where(G.lean.abs() < 1 / 3, 'mixed', 'leaning'))
    return G


def part_a2(F):
    G = stair_frame(F)
    cell = lambda g: boot_two(g.y.to_numpy(), g.withs.to_numpy(), ~g.withs.to_numpy(), g.day.to_numpy())
    one = G[G.state != 'mixed']          # amendment 1: lean of 1/3 or more either way (the 2/3 state holds 74 fires on 15 sessions)
    res = dict(test=cell(one), sessions=int(one.day.nunique()), by_state={s: cell(G[G.state == s]) for s in ('mixed', 'leaning', 'one-sided')},
               fades=cell(one[one.is_fade == 1]), other=cell(one[one.is_fade != 1]), before=cell(one[one.day < BOUNDARY]), after=cell(one[one.day >= BOUNDARY]),
               rth=cell(one[one.sess == 'RTH']))
    res['pass'] = bool(res['test'].get('p_one', 1) < 0.05 and res['test'].get('diff', 0) > 0)
    return res


def week_table(T, zcol=None):
    """Per calendar week: sessions, net move (gaps on roll days left out), one-way share of the week, mean daily range; then the week before."""
    T = T.copy()
    T['week'] = pd.to_datetime(T.day).dt.strftime('%G-%V')
    T['cc'] = T.gap_adj + T.move
    W = T.groupby('week', sort=True).agg(n=('day', 'size'), net=('cc', 'sum'), path=('cc', lambda v: v.abs().sum()), msize=('size', 'mean'))
    W['eff'] = W.net.abs() / W.path
    if zcol:
        W['acct'] = T.groupby('week')[zcol].sum()
    P = W.shift(1)
    P.loc[P.n < 4] = np.nan
    return T.week, P


def with_shares(r, a, b, top, bot=None):
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    r['top_a'], r['top_b'] = round(float(top[a].mean()), 3) if a.any() else None, round(float(top[b].mean()), 3) if b.any() else None
    if bot is not None:
        r['bot_a'], r['bot_b'] = round(float(bot[a].mean()), 3) if a.any() else None, round(float(bot[b].mean()), 3) if b.any() else None
    return r


def day_splits(p):
    hi3, lo3 = lambda v: v >= v.quantile(2 / 3), lambda v: v <= v.quantile(1 / 3)
    return {'prior session kept going vs came back': (hi3(p.one_way), lo3(p.one_way)), 'prior session up vs down': (p.move > 0, p.move < 0),
            'prior session large vs small range': (hi3(p['size']), lo3(p['size'])), 'prior session balanced (D) vs lopsided (P or b)': (p['shape'] == 'D', p['shape'].isin(['P', 'b']))}


def week_splits(pw):
    return {'prior week up vs down': (pw.net > 0, pw.net < 0), 'prior week one-way vs back and forth': (pw.eff >= pw.eff.median(), pw.eff < pw.eff.median()),
            'prior week large vs small ranges': (pw.msize >= pw.msize.median(), pw.msize < pw.msize.median())}


def part_b(D):
    import validate as V
    D = D.copy()
    D['gap_adj'] = np.where(D.day.isin(ROLL_DAYS), 0.0, D.gap.fillna(0.0))
    p = D.shift(1)
    S = dict(day_splits(p))
    S['account up vs down the session before'] = (p.zday > 0, p.zday < 0)
    S['after a top-fifth session vs the rest'] = (p.top5 == True, p.top5 == False)       # noqa: E712
    S['after a bottom-fifth session vs the rest'] = (p.bot5 == True, p.bot5 == False)    # noqa: E712
    wk, P = week_table(D, 'zday')
    pw = P.reindex(wk.to_numpy()).reset_index(drop=True)
    WS = dict(week_splits(P))
    WS['account up vs down the week before'] = (P.acct > 0, P.acct < 0)
    y, top, bot = D.zday.to_numpy(), D.top5.to_numpy(bool), D.bot5.to_numpy(bool)
    out = {}
    for k, (a, b) in S.items():
        out[k] = with_shares(boot_two(y, a.to_numpy(bool), b.to_numpy(bool), D.day.to_numpy()), a.to_numpy(bool), b.to_numpy(bool), top, bot)
    for k, (a, b) in WS.items():
        a2, b2 = a.reindex(wk.to_numpy()).fillna(False).to_numpy(bool), b.reindex(wk.to_numpy()).fillna(False).to_numpy(bool)
        out[k] = with_shares(boot_two(y, a2, b2, wk.to_numpy(), iid=True), a2, b2, top, bot)
        out[k]['weeks'] = [int(a.sum()), int(b.sum())]
    ps = [v.get('p_two', 1.0) for v in out.values()]
    for v, h in zip(out.values(), np.asarray(V.holm(ps), float)):
        v['holm'] = round(float(h), 3)
    return dict(splits=out, any_pass=bool(min(v['holm'] for v in out.values()) < 0.10), weeks_with_prior=int(P.n.notna().sum()), pw_missing=int(pw.n.isna().sum()))


def bars_10y():
    import history_10y as H
    mn, _ = H.minutes_from_stitch(HI)
    assert mn.date.max() <= HI, 'a bar after the explore end was loaded'
    st = pd.read_parquet(H.STITCH, columns=['open', 'trade_date'])
    st = st[pd.DatetimeIndex(st['trade_date']).strftime('%Y-%m-%d') <= HI]
    ov = pd.DataFrame({'t_start': st.index.as_unit('s').asi8.astype(np.int64), 'o': st['open'].to_numpy(float)}).drop_duplicates('t_start')
    mn = mn.merge(ov, on='t_start', how='left')
    assert mn.o.notna().all(), 'open join lost bars'
    mn = mn[mn.date.isin(set(H.store.trading_days('2016-09-01', HI)))].sort_values(['date', 'sec'])
    mn['et_min'] = 570 + (mn.sec - 55800) // 60
    bars = {d: dict(et_min=g.et_min.to_numpy(), open=g.o.to_numpy(), high=g.h.to_numpy(), low=g.l.to_numpy(), close=g.c.to_numpy()) for d, g in mn.groupby('date', sort=True)}
    return bars, mn.groupby('date').code.first()


def part_c():
    import validate as V
    import big_days_anatomy as B
    bars, code = bars_10y()
    T = B.day_table(bars, sorted(bars), since='2016-09-01').reset_index()
    T['roll'] = T.day.map(code).ne(T.day.map(code).shift(1))
    T['gap_adj'] = np.where(T.roll, 0.0, T.gap.fillna(0.0))
    T['abs_move'] = T.move.abs()
    p1, p21 = T.shift(1), T.shift(21)
    wk, P = week_table(T)
    keep = ((T.day >= C_FROM) & T.adr.notna() & T.one_way.notna()).to_numpy()
    eras = {'pooled': keep, '2016-2022': keep & (T.day < RECENT).to_numpy(), '2023-2025': keep & (T.day >= RECENT).to_numpy()}
    y, am, day = T.one_way.to_numpy(), T.abs_move.to_numpy(), T.day.to_numpy()
    out = {}

    def read(a, b, unit, iid):
        r = {}
        for e, m in eras.items():
            top = y >= np.nanquantile(y[m], 0.8)
            x = with_shares(boot_two(y[m], a[m], b[m], unit[m], iid=iid), a[m], b[m], top[m])
            x['abs_move_a'], x['abs_move_b'] = round(float(np.nanmean(am[m & a])), 3), round(float(np.nanmean(am[m & b])), 3)
            r[e] = x
        return r

    for k in day_splits(p1):
        a, b = [v.to_numpy(bool) for v in day_splits(p1[keep].reindex(T.index))[k]]
        out[k] = read(a, b, day, False)
        a2, b2 = [v.to_numpy(bool) for v in day_splits(p21[keep].reindex(T.index))[k]]
        out[k]['placebo_21_sessions_earlier'] = boot_two(y[keep], a2[keep], b2[keep], day[keep])
    for k, (a, b) in week_splits(P).items():
        a2, b2 = a.reindex(wk.to_numpy()).fillna(False).to_numpy(bool), b.reindex(wk.to_numpy()).fillna(False).to_numpy(bool)
        out[k] = read(a2, b2, wk.to_numpy(), True)
    ps = [v['pooled'].get('p_two', 1.0) for v in out.values()]
    for v, h in zip(out.values(), np.asarray(V.holm(ps), float)):
        v['holm'] = round(float(h), 3)
        far = lambda e, g: v[e].get('top_' + g) is not None and (v[e]['top_' + g] >= 0.27 or v[e]['top_' + g] <= 0.13)
        v['useful'] = bool(h < 0.10 and any(far('2016-2022', g) and far('2023-2025', g) and (v['2016-2022']['top_' + g] > 0.2) == (v['2023-2025']['top_' + g] > 0.2) for g in 'ab'))
    return dict(splits=out, sessions={e: int(m.sum()) for e, m in eras.items()}, first=str(day[keep][0]), last=str(day[keep][-1]),
                any_holm=bool(min(v['holm'] for v in out.values()) < 0.10), any_useful=bool(any(v['useful'] for v in out.values())))


def selftest():
    by = {'A': [1, 5], 'B': [1, 3], 'C': [2, 4]}
    got = dict(session_chains(by, sorted(by)))
    assert got[('A',)] == 1 and got[('A', 'B')] == 3 and got[('A', 'B', 'C')] == 4 and got[('B', 'A')] == 5 and got[('B', 'C')] == 2
    assert got[('C', 'B', 'A')] == 5 and ('B', 'A', 'C') not in got and got[('A', 'C', 'B')] == 3
    R = np.array([[1.0], [2.0], [3.0], [4.0], [10.0]])
    z = loo_z(R)
    assert abs(z[4, 0] - min(ZCAP, (10 - 2.5) / np.std([1, 2, 3, 4], ddof=1))) < 1e-9
    t, b = fifths(R)
    assert t[:, 0].tolist() == [False] * 4 + [True] and b[:, 0].tolist() == [True] + [False] * 4
    f = pd.DataFrame(dict(day='d', clock=[1, 2, 3, 4, 5, 6, 6], side=[1, 1, 1, 1, 1, -1, 1], is_fade=[1.0] * 6 + [0.0], base_level=list('abcdefg')))
    lean, tot = staircase(f)
    assert np.isnan(lean[:5]).all() and lean[5] == -1.0 and lean[6] == -1.0 and tot[5] == 5
    import validate as V
    print('selftest ok; holm([0.01, 0.5, 0.04]) =', V.holm([0.01, 0.5, 0.04]))


def probe():
    """Counts only: no dollar figure is read."""
    F, D = load()
    ev, n_tok, n_seen = chains(F)
    L = pd.Series([len(p) for p in ev]).value_counts().sort_index().to_dict()
    G = stair_frame(F)
    print(json.dumps(dict(sessions=int(D.day.nunique()), fires=int(len(F)), clock_range=[float(F.clock.min()), float(F.clock.max())], months=D.stratum.value_counts().sort_index().to_dict(),
                          names_kept=n_tok, chains_seen=n_seen, chains_kept=L, events=int(sum(len(v) for v in ev.values())),
                          staircase={s: [int((g.withs).sum()), int((~g.withs).sum()), int(g.day.nunique())] for s, g in G.groupby('state')})))


def run():
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('result.json exists: this look was already taken')
    lk = look(FAMILY, 'all-on paper account 2026-07-09..2026-12-04 (row 341 fire table: real fires, fire_sim dollars, blind streams without dollars)', 13,
              'Fire sequences (search-wide yardstick), the staircase of levels (1 test), the day and week before (11 splits, Holm)')
    lkc = look(FAMILY_C, 'NQ stitched 1-minute bars 2016-09..2025-05-16 (explore), NYSE sessions', 7, 'What kind of day or week comes before a one-way day (7 splits, Holm)')
    F, D = load()
    D = day_scores(D)
    C = curves(F, D)
    res = dict(look=lk, look_c=lkc, A=part_a(F, D, C), A2=part_a2(F), B=part_b(D), C=part_c())
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('look', 'look_c')}), 'written', rp)


def second_method_daily():
    """A second path for audits: daily cash open / high / low / close cut straight from the stitched file by New York clock time, the
    week's net change in points (roll days: open to close only) and the prior week's net (4+ sessions)."""
    import history_10y as H
    st = pd.read_parquet(H.STITCH, columns=['open', 'high', 'low', 'close', 'trade_date', 'contract'])
    st = st[pd.DatetimeIndex(st['trade_date']).strftime('%Y-%m-%d') <= HI]
    st = st[~st.index.duplicated(keep='first')]
    ix = st.index if st.index.tz is not None else st.index.tz_localize('UTC')
    et = ix.tz_convert('America/New_York')
    mm = et.hour * 60 + et.minute
    r = st[(mm >= 570) & (mm <= 959)].copy()
    r['d'] = et[(mm >= 570) & (mm <= 959)].strftime('%Y-%m-%d')
    assert r.d.max() <= HI
    G = r.groupby('d').agg(o=('open', 'first'), c=('close', 'last'), hi=('high', 'max'), lo=('low', 'min'), code=('contract', 'first'), n=('close', 'size'))
    G = G[G.index.isin(set(H.store.trading_days('2016-09-01', HI))) & (G.n >= 60)]
    G['one_way'] = (G.c - G.o).abs() / (G.hi - G.lo)
    G['chg'] = np.where(G.code.ne(G.code.shift(1)), G.c - G.o, G.c - G.c.shift(1))
    G['week'] = pd.to_datetime(G.index).strftime('%G-%V')
    W = G.groupby('week', sort=True).agg(n=('chg', 'size'), net=('chg', 'sum'))
    Pw = W.shift(1)
    Pw.loc[Pw.n < 4] = np.nan
    G['pnet'] = Pw.net.reindex(G.week.to_numpy()).to_numpy()
    return G


def audit():
    """After the read: a brute-force recount of the two chain cores, their mirror images, rising vs falling ladders, what the core sessions
    looked like, and a second-method recount of the 10-year week-before split."""
    F, D = load()
    D = day_scores(D)
    out = {}

    def brute(chain):
        rows = []
        for d, g in F.groupby('day', sort=True):
            t = -1.0
            for name in chain:
                c = g.clock[(g.tok == name) & (g.clock > t)]
                if not len(c):
                    t = None
                    break
                t = float(c.iloc[0])
            if t is None:
                continue
            s = g.stratum.iloc[0]
            oth = F[(F.stratum == s) & (F.clock >= t)]
            rest = oth.groupby('day').y.sum().reindex(D.day[D.stratum == s].to_numpy()).fillna(0.0)
            k = int(round(TOP * len(rest)))
            srt = np.sort(rest.to_numpy())
            me = float(rest[d])
            g2 = g[g.clock >= t]
            rows.append(dict(day=d, t=t, rest=me, month_mean=float(rest.drop(d).mean()), top=me > srt[len(rest) - k - 1], bot=me < srt[k],
                             rest_long=float(g2.y[g2.side == 1].sum()), rest_short=float(g2.y[g2.side == -1].sum())))
        X = pd.DataFrame(rows)
        if len(X) < 5:
            return dict(n=int(len(X)))
        Dx = D.set_index('day').loc[X.day]
        pre = (X.day < BOUNDARY).to_numpy()
        return dict(n=int(len(X)), top=round(float(X.top.mean()), 2), bottom=round(float(X.bot.mean()), 2), rest_usd=round(float(X.rest.mean())), same_clock_month_usd=round(float(X.month_mean.mean())),
                    rest_long=round(float(X.rest_long.mean())), rest_short=round(float(X.rest_short.mean())), whole_day_top=round(float(Dx.top5.mean()), 2), whole_day_bottom=round(float(Dx.bot5.mean()), 2),
                    day_down=round(float((Dx.move < 0).mean()), 2), opened_lower=round(float((Dx.gap < -0.26).mean()), 2), opened_higher=round(float((Dx.gap > 0.31).mean()), 2),
                    one_way=round(float(Dx.one_way.mean()), 2), top_before_after=[int(X.top[pre].sum()), int(pre.sum()), int(X.top[~pre].sum()), int((~pre).sum())],
                    bottom_before_after=[int(X.bot[pre].sum()), int(pre.sum()), int(X.bot[~pre].sum()), int((~pre).sum())], months=X.day.str[:7].value_counts().sort_index().to_dict())

    flip = lambda ch: tuple(n[:-1] + ('L' if n.endswith('S') else 'S') for n in ch)
    for ch in [('OR15:S',), ('OR15:S', 'FAILED:S'), ('OR15:S', 'FAILED:S', 'IB:S'), ('GLOBEX:S', 'OR15:S', 'FAILED:S'), ('RTH:L', 'FLOOR:L'), ('PW:L', 'RTH:L', 'FLOOR:L'), ('FAILED:S',), ('FLOOR:L',), ('RTH:L',)]:
        out[' > '.join(ch)] = brute(ch)
        out['mirror ' + ' > '.join(flip(ch))] = brute(flip(ch))
    out['all_sessions'] = dict(day_down=round(float((D.move < 0).mean()), 2), opened_lower=round(float((D.gap < -0.26).mean()), 2), opened_higher=round(float((D.gap > 0.31).mean()), 2), one_way=round(float(D.one_way.mean()), 2))
    C = curves(F, D)
    ev, _, _ = chains(F)
    pats, skeys, P, S, I, J = index_events(ev, C)
    n, mz, T, tp, bt, etp, ebt, z = chain_stats(pats, skeys, P, S, I, J, C, D)
    idx = {p: k for k, p in enumerate(pats)}
    tri = [k for k, p in enumerate(pats) if len(p) == 3 and p[:1] in idx and p[:2] in idx]
    out['ladders'] = dict(three_step=len(tri), rising=int(sum(mz[idx[pats[k][:1]]] < mz[idx[pats[k][:2]]] < mz[k] for k in tri)), falling=int(sum(mz[idx[pats[k][:1]]] > mz[idx[pats[k][:2]]] > mz[k] for k in tri)))
    order = np.argsort(-T)
    out['sessions_behind_top8'] = int(len({d for k in order[:8] for d, _ in ev[pats[k]]}))
    out['sessions_behind_bottom5'] = int(len({d for k in order[::-1][:5] for d, _ in ev[pats[k]]}))
    # second method for Part C: daily cash-hours open / high / low / close straight from the stitched file by New York clock time
    G = second_method_daily()
    G = G[(G.index >= C_FROM) & G.pnet.notna() & (G.pnet != 0)]
    G['yr'] = G.index.str[:4]
    cmp = lambda g: [round(float(g.one_way[g.pnet > 0].mean()), 3), round(float(g.one_way[g.pnet < 0].mean()), 3), int((g.pnet > 0).sum()), int((g.pnet < 0).sum())]
    out['C_second_method_week_up_vs_down'] = dict(pooled=cmp(G), older=cmp(G[G.index < RECENT]), recent=cmp(G[G.index >= RECENT]), by_year={y: cmp(g)[:2] for y, g in G.groupby('yr')})
    G['prev_ow'] = G.one_way.shift(1)
    hi3, lo3 = G.prev_ow >= G.prev_ow.quantile(2 / 3), G.prev_ow <= G.prev_ow.quantile(1 / 3)
    out['C_second_method_prior_day_one_way'] = dict(pooled=[round(float(G.one_way[hi3].mean()), 3), round(float(G.one_way[lo3].mean()), 3)],
                                                    by_year={y: [round(float(g.one_way[hi3[g.index]].mean()), 3), round(float(g.one_way[lo3[g.index]].mean()), 3)] for y, g in G.groupby('yr')})
    json.dump(out, open(os.path.join(OUT, 'audit.json'), 'w'), indent=1, default=str)
    for k, v in out.items():
        print(k, json.dumps(v, default=str))


if __name__ == '__main__':
    {'selftest': selftest, 'probe': probe, 'run': run, 'audit': audit}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
