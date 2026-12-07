"""Register row 373 (DESCRIBE ONLY; the user 2026-12-07: "I thought you could forecast the single prints", after row 371 found that a single print cannot be
called ahead better than about 1 in 5): the minute-level version. ONCE IT HAS STARTED: the minute price has closed a strip's height clear of the last four
hours' range, how often does it stay out for the next hour (a single print in rolling terms), and what does the market add to a random walk with no memory?
Plan: docs/SINGLE_PRINT_ONSET_PREREG_20261207.md. NQ, all hours, 2016-09-09..2025-05-16. NO counted test, no verdict word (the look is logged with 0 tests,
family single_print_20261207).

A LEAVE (up; down is the mirror), on one-minute bars of one trade date, minutes on a full grid:
  range = the high / low of the 240 minutes before the minute (at least 160 bars there, all inside the trade date);
  the minute's close is at or beyond the range's high by MIN_H of ADR20 and the minute before was not (a fresh cross); 60 minutes since the last leave.
It STAYED OUT when no bar of the next 60 minutes trades back to the old range's edge (frozen at the leave), with at least 40 bars there.
Readings known at the leave: the clock; how tight the four hours were; the push so far (from the lowest low of the last 30 minutes): its size, minutes, and the
worst pullback inside it as a share of it. Described trade: in at the next minute's open with the leave (entries to 15:30), first passage to 0.15 of ADR20
either way, else the 15:59 open, costs taken (the imported audited exit).
Stages: selftest | walks [n] | run"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import single_print as SP  # noqa: E402

ER, TV, FB, GS, L, M = SP.ER, SP.TV, SP.FB, SP.GS, SP.L, SP.M
OUT = os.path.join(SP.OUT, 'onset')
WIN, MIN_WIN, MIN_H, COOL, HOLD, MIN_HOLD, LEG, G0, NG, SEED = 240, 160, SP.MIN_H, 60, 60, 40, 30, -360, 1380, 373


def leaves(m, O, H, Lo, C, adr):
    """Pure. One trade date's bars in time order (m = minutes from the date's midnight, the evening negative). Every leave: dict(k = bar index, side, edge = the
    old range's edge frozen, out = stayed out for the next hour (None when that hour cannot be judged), and the readings known at the leave)."""
    g = (m - G0).astype(int); assert g.min() >= 0 and g.max() < NG and (np.diff(g) > 0).all(); idx = np.full(NG, -1); idx[g] = np.arange(len(m))
    hi, lo, cl = (pd.Series(np.full(NG, np.nan)) for _ in range(3)); hi[g], lo[g], cl[g] = H, Lo, C; cnt = hi.notna().astype(float).rolling(WIN).sum().shift(1)
    rh, rl = hi.rolling(WIN, min_periods=1).max().shift(1).to_numpy(), lo.rolling(WIN, min_periods=1).min().shift(1).to_numpy(); ok = (cnt >= MIN_WIN).to_numpy() & (np.arange(NG) >= WIN)
    hi, lo, cl = hi.to_numpy(), lo.to_numpy(), cl.to_numpy(); h = MIN_H * adr; out, last = [], -10 ** 9
    with np.errstate(invalid='ignore'):
        up, dn = ok & (cl >= rh + h), ok & (cl <= rl - h)
    for t in np.flatnonzero(up | dn):
        s = 1 if up[t] else -1; was = (up if s == 1 else dn)[t - 1] if t > 0 else False
        if was or t - last < COOL:
            continue
        last = t; edge = rh[t] if s == 1 else rl[t]; a, b = t + 1, min(NG, t + 1 + HOLD); nxt = np.isfinite(lo[a:b]); judged = b - a == HOLD and nxt.sum() >= MIN_HOLD
        stayed = (bool(np.nanmin(lo[a:b]) > edge) if s == 1 else bool(np.nanmax(hi[a:b]) < edge)) if judged else None
        w0 = max(0, t - LEG); seg_h, seg_l = (hi[w0:t + 1], lo[w0:t + 1]) if s == 1 else (-lo[w0:t + 1], -hi[w0:t + 1]); j = int(np.nanargmin(seg_l)); leg = s * cl[t] - seg_l[j]
        pb = float(np.nanmax(np.fmax.accumulate(np.where(np.isfinite(seg_h[j:-1]), seg_h[j:-1], -np.inf)) - seg_l[j + 1:])) if len(seg_l) - j > 1 else 0.0   # a low AFTER an earlier bar's high
        out.append(dict(k=int(idx[t]), m=int(t + G0), side=s, edge=float(edge), out=stayed, r4=float((rh[t] - rl[t]) / adr), beyond=float((s * cl[t] - s * edge) / adr), leg=float(leg / adr), leg_min=int(t - w0 - j),
                        pullback=float(min(1.0, pb / leg)) if leg > 0 else 1.0))
    return out


def _second(m, H, Lo, C, adr, ev):
    """Second method for one leave: plain minute windows on a DataFrame."""
    F = pd.DataFrame(dict(m=m, h=H, l=Lo, c=C)); t = ev['m']; A, N = F[(F.m >= t - WIN) & (F.m < t)], F[(F.m > t) & (F.m <= t + HOLD)]; edge = A.h.max() if ev['side'] == 1 else A.l.min()
    cross = (F.c[F.m == t].iloc[0] >= edge + MIN_H * adr) if ev['side'] == 1 else (F.c[F.m == t].iloc[0] <= edge - MIN_H * adr); judged = len(N) >= MIN_HOLD and t + HOLD <= G0 + NG - 1
    stayed = (bool(N.l.min() > edge) if ev['side'] == 1 else bool(N.h.max() < edge)) if judged else None
    return bool(len(A) >= MIN_WIN and cross and np.isclose(edge, ev['edge']) and stayed == ev['out'])


def table(B, T, check=0):
    m_all = SP.rel_min(B.et.to_numpy()); td = pd.to_datetime(B.trade_date).to_numpy(); o, h, l, c = (B[x].to_numpy() for x in ('open', 'high', 'low', 'close'))
    Tt = T.copy(); Tt.index = pd.to_datetime(Tt.index); ok = set(Tt.index[Tt.usable & Tt.adr.notna()]); cut = np.flatnonzero(np.r_[True, td[1:] != td[:-1], True]); one = B.groupby(pd.to_datetime(B.trade_date)).contract.nunique()
    rows, bad, n_chk, rng = [], 0, 0, np.random.default_rng(SEED)
    for a, b in zip(cut[:-1], cut[1:]):
        d = pd.Timestamp(td[a])
        if d not in ok or one[d] != 1:
            continue
        adr = float(Tt.adr[d]); ev = leaves(m_all[a:b], o[a:b], h[a:b], l[a:b], c[a:b], adr); dist = int(round(ER.DSH * adr))
        for e in ev:
            ie = a + e['k'] + 1; e.update(trade_date=d, adr=adr, gross=np.nan, why='')
            if ie < b and m_all[ie] <= FB.LAST_ENTRY and m_all[ie] - e['m'] <= 2:
                pnl, why = ER._exit_second(o, h, l, c, m_all, td, ie, dist, e['side'] == 1); e.update(gross=pnl / adr, why=why)
            if check and rng.random() < check:
                n_chk += 1; bad += int(not _second(m_all[a:b], h[a:b], l[a:b], c[a:b], adr, e))
            e['k'] = a + e['k']; rows.append(e)
    X = pd.DataFrame(rows); X.attrs['checked'], X.attrs['bad'] = n_chk, bad
    return X


def _rate(x):
    x = np.asarray([v for v in x if v is not None], float)
    return dict(n=int(len(x)), stayed_out_in_100=round(100 * float(x.mean()), 1), band=round(100 * 1.645 * float(np.sqrt(x.mean() * (1 - x.mean()) / len(x))), 1)) if len(x) >= 30 else dict(n=int(len(x)), note='too few')


def _trade(g):
    g = g[np.isfinite(g.gross)]
    if len(g) < 30:
        return dict(n=int(len(g)), note='too few')
    se = float(g.gross.std(ddof=1) / np.sqrt(len(g)))
    return dict(n=int(len(g)), held_in_100=round(100 * float((g.why == 'target').mean()), 1), broke_in_100=round(100 * float((g.why == 'stop').mean()), 1), usd_after_costs=round(float(ER.usd(g.gross.mean() - FB.COST_NOW)), 2),
                usd_90=[round(float(ER.usd(g.gross.mean() + z * 1.645 * se - FB.COST_NOW))) for z in (-1, 1)])


def describe(X, groups=True):
    res = {'all leaves': dict(stayed=_rate(X.out), trade=_trade(X))}
    if groups:
        X = X.copy(); X['when'] = np.where((X.m >= 570) & (X.m < 660), '09:30-10:59', np.where((X.m >= 660) & (X.m <= 959), 'rest of cash hours', 'Globex')); X['era'] = np.where(X.trade_date.dt.year <= 2019, '2016-19', np.where(X.trade_date.dt.year <= 2022, '2020-22', '2023-25'))
        cuts = {'the four hours before': ('r4', ['tight', 'middling', 'wide']), 'the push so far': ('leg', ['small', 'middling', 'big']), 'how far beyond the range': ('beyond', ['just out', 'middling', 'well out'])}
        for lab, (col, names) in cuts.items():
            X[lab] = pd.qcut(X[col].rank(method='first'), 3, labels=names).astype(str)
        X['pullback so far'] = np.where(X.pullback < 0.25, 'under a quarter of the push', np.where(X.pullback < 0.5, 'a quarter to a half', 'half or more')); X['side'] = np.where(X.side == 1, 'up', 'down')
        for lab in ['when', 'side', 'era', 'pullback so far'] + list(cuts):
            res[lab] = {str(k): dict(stayed=_rate(g.out), trade=_trade(g)) for k, g in X.groupby(lab)}
        q = X[(X['pullback so far'] == 'under a quarter of the push')]; res['small pullback, by when'] = {str(k): dict(stayed=_rate(g.out), trade=_trade(g)) for k, g in q.groupby('when')}
    return res


def show(res):
    for k, v in res.items():
        if 'stayed' in v:
            print(k, json.dumps(v))
        else:
            print(k); [print('   ', a, json.dumps(b)) for a, b in v.items()]


def walks(n=20):
    """A market with no memory: the same rules on exact random walks. Nothing saved but the summary."""
    Xs = []
    for i, seed in enumerate(range(900, 900 + n)):
        B = M._fine(seed).reset_index(drop=True); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); X = table(B, T, check=0.02); assert X.attrs['bad'] == 0, X.attrs; X['seed'] = seed; Xs.append(X)
    X = pd.concat(Xs, ignore_index=True); res = describe(X, groups=False)['all leaves']; res['leaves_a_day'] = round(len(X) / (n * 280), 2); X['pb'] = np.where(X.pullback < 0.25, 'small', 'larger')
    res['by_pullback'] = {k: _rate(g.out) for k, g in X.groupby('pb')}; res['tight_third'] = _rate(X.out[X.r4 <= X.r4.quantile(1 / 3)]); res['wide_third'] = _rate(X.out[X.r4 >= X.r4.quantile(2 / 3)])
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'walks.json'), 'w'), indent=1); print('walks', n, json.dumps(res))


def run():
    os.makedirs(OUT, exist_ok=True); lk = os.path.join(OUT, 'look.txt'); assert not os.path.exists(os.path.join(OUT, 'result.json')), 'the look is spent'; assert os.path.exists(os.path.join(OUT, 'walks.json')), 'run the walks first'
    B, T = SP._load()
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family='single_print_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=0,
                           label='row 373 (describe only): once price has closed a strip\'s height clear of the last four hours\' range, how often it stays out for the next hour, against random walks; readings at the leave; the with-the-leave trade described',
                           script='scripts/edge_plan/single_print_onset.py', prereg='docs/SINGLE_PRINT_ONSET_PREREG_20261207.md', claimSlug='single_print_onset_20261207', ref='register row 373'))
    assert look is not None, 'the look was not logged: nothing is read'; open(lk, 'w').write(str(look)); print('look', look, flush=True)
    X = table(B, T, check=0.05); assert X.attrs['bad'] == 0, X.attrs; X.to_parquet(os.path.join(OUT, 'leaves.parquet')); res = describe(X); res['look'] = int(look); res['second_method'] = dict(checked=X.attrs['checked'], mismatches=X.attrs['bad'])
    res['leaves_a_day'] = round(len(X) / X.trade_date.nunique(), 2); json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); show({k: v for k, v in res.items() if isinstance(v, dict) and k != 'second_method'}); print('second method', res['second_method'], '| leaves a day', res['leaves_a_day'])


def selftest():
    m = np.arange(-360, 1020); n = len(m); H = np.full(n, 102.); Lo = np.full(n, 98.); O = np.full(n, 100.); C = np.full(n, 100.); t = 600           # 04:00; ADR 400 so a strip's height is 20
    H[t:] = 142; Lo[t:] = 138; O[t:] = 140; C[t:] = 140; Lo[t] = 99; O[t] = 100                                                                 # one minute from 100 to 140, then flat up there
    ev = leaves(m, O, H, Lo, C, 400.0); assert len(ev) == 1 and ev[0]['side'] == 1 and ev[0]['k'] == t and ev[0]['edge'] == 102 and ev[0]['out'] is True, ev   # 1 one leave, frozen edge, stayed out
    assert np.isclose(ev[0]['r4'], 4 / 400) and np.isclose(ev[0]['beyond'], 38 / 400) and np.isclose(ev[0]['leg'], 42 / 400) and ev[0]['pullback'] <= 0.1   # 2 readings: the range, how far out, the push from the last 30 minutes' low
    L2 = Lo.copy(); L2[t + 30] = 101; ev2 = leaves(m, O, H, L2, C, 400.0); assert ev2[0]['out'] is False                                          # 3 a trade back to the old edge inside the hour: not stayed out
    L3 = Lo.copy(); L3[t + 61] = 101; assert leaves(m, O, H, L3, C, 400.0)[0]['out'] is True                                                     # 4 the same one minute after the hour: stayed out
    ev5 = leaves(m, -O, -Lo, -H, -C, 400.0); assert len(ev5) == 1 and ev5[0]['side'] == -1 and ev5[0]['edge'] == -102 and ev5[0]['out'] is True   # 5 the mirror
    C6 = C.copy(); H6 = H.copy(); C6[t:] = 119; H6[t:] = 120; Lo6 = Lo.copy(); Lo6[t:] = 117; assert leaves(m, O, H6, Lo6, C6, 400.0) == []        # 6 a close 17 beyond the range is under a strip's height: no leave
    assert leaves(m[:t + 20], O[:t + 20], H[:t + 20], Lo[:t + 20], C[:t + 20], 400.0)[0]['out'] is None                                          # 7 the next hour is missing: not judged
    early = leaves(m, O, np.r_[np.full(100, 102.), np.full(n - 100, 142.)], np.r_[np.full(100, 98.), np.full(n - 100, 138.)], np.r_[np.full(100, 100.), np.full(n - 100, 140.)], 400.0); assert early == []   # 8 a jump before four hours of the trade date exist is not judged, and later the range holds it
    assert all(_second(m, H, x, C, 400.0, e) for x, e in ((Lo, ev[0]), (L2, ev2[0])))                                                              # 9 the second method agrees on cases 1 and 3
    print('selftest: 9 cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    {'selftest': selftest, 'walks': lambda: walks(int(sys.argv[2]) if len(sys.argv) > 2 else 20), 'run': run}[st]()
