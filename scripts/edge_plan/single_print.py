"""Register row 369 (docs/SINGLE_PRINT_PREREG_20261207.md): the single print as a zone that is defended the same day, and the range that forms beside it.
The user, 2026-12-07: "single prints ... you tend to see them in four-hour charts or in larger timeframe charts where the next sort of bar from the previous one
kind of breaks away ... it just prints a bar with a gap in between and that gap is called a single print and very often on that day the single print is going to
be defended ... This morning there's been a few kind of upwards touches of the range that hit the bottom side of that single print and then they've been forced
down. Those would also be good places to short from. Because not only is it the top part of a range, an arbitrary range, it now has a single print above it and
it's been defended to a three times".

The rules, causal, all hours (Globex and cash alike). Written for a strip ABOVE price after a drop; a pop is the mirror.
  letter  a 30-minute period of the trade date (18:00 to 17:00 ET), the TPO convention.
  strip   after a fast letter P: the prices that neither the 8 letters before P (four hours, the user's chart) nor the 2 letters after P traded, at least 0.05 of
          ADR20 tall. Only P traded them: single prints. KNOWN when the second letter after P ends (one hour after the fast half-hour).
  edge    the strip's side nearest to price, fixed at that moment (the highest price of the two letters after P = the strip's bottom).
  P1      THE ZONE ITSELF: row 366's numbered test of the edge (edge_retest.tests, imported, hr-022): a poke into the strip that closes back out within 30
          minutes; a new test needs price to have left by 0.10 of ADR20; a poke not reclaimed in time ends the sequence (the strip is being filled). Fade it.
  P2      THE RANGE UNDER THE ZONE (the user's own example): once the strip is known, the first STANDING TOP = the highest price since, once price has pulled
          back 0.10 of ADR20 from it. If that top is below the strip, numbered tests of it (the same rule) are faded while the strip is still untouched.
  P2x     the same rule at the OTHER side of that range (its standing bottom; no strip behind it): described, the yardstick for "does the strip add anything".
  trade   in at the open of the minute after the reclaim, by 15:30; first passage to 0.15 of ADR20 either way, else the 15:59 open.
Counted (family single_print_20261207, TWO tests, x2): P1 and P2, each the fade above zero after costs.
Stages: selftest | count (OUTCOME-BLIND) | null <lo> <hi> | dryrun | run (logs ONE look first, hr-023) | audit.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/single_print.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edge_defence as ED  # noqa: E402

ER, TV, FB, GS, L, V, M = ED.ER, ED.TV, ED.FB, ED.GS, ED.L, ED.V, ED.M
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'single_print')
LET, BACK, AFTER, MIN_H, MIN_BARS, NLET = 30, 8, 2, 0.05, 20, 46
SEP, DSH, ALPHA, FAMILY_TESTS, T_POKE, BIG, KINDS = ER.SEP, ER.DSH, 0.10, 2, 900, 10 ** 12, ('P1', 'P2', 'P2x')
NAME = {'P1': 'the zone itself', 'P2': 'the range edge beside the zone', 'P2x': 'the other side of that range'}


def rel_min(et):
    """Minutes from the trade date's own midnight: the evening (18:00-23:59) is negative, so 15:59 stays 959 and the shared reclaim / exit code works unchanged."""
    et = np.asarray(et); return np.where(et >= 1080, et - 1440, et)


def strips(m, H, Lo, adr, back=BACK, after=AFTER, min_h=MIN_H, min_bars=MIN_BARS):
    """Pure, long frame, one trade date's bars in time order. A strip BELOW price left by a fast letter up: [(p, i_known, edge, far)], p the fast letter (0 = 18:00),
    i_known the first bar after the second letter after P, edge the strip's top (the lowest low of the `after` letters after P), far its bottom (the highest high of
    the `back` letters before P). Every one of those letters needs `min_bars` bars."""
    let = (m + 360) // LET; assert let.min() >= 0 and let.max() < NLET and (np.diff(m) > 0).all()
    cnt = np.bincount(let, minlength=NLET); hi, lo = np.full(NLET, -BIG), np.full(NLET, BIG); np.maximum.at(hi, let, H); np.minimum.at(lo, let, Lo)
    start = np.searchsorted(let, np.arange(NLET + 1)); out = []
    for p in range(back, NLET - after):
        if cnt[p - back:p + after + 1].min() < min_bars:
            continue
        far, edge, k = int(hi[p - back:p].max()), int(lo[p + 1:p + after + 1].min()), int(start[p + after + 1])
        if edge - far >= min_h * adr and k < len(m):
            out.append((p, k, edge, far))
    return out


def _strips_second(B1, adr, floor):
    """Second method on REAL prices: a per-letter table by clock time and pandas shifts, the two sides written out. Returns [(p, edge, far)]."""
    t = pd.to_datetime(B1.ns.to_numpy(), utc=True).tz_convert('America/New_York'); mins = (t.hour * 60 + t.minute - 1080) % 1440
    G = pd.DataFrame({'p': mins // 30, 'h': B1.high.to_numpy(), 'l': B1.low.to_numpy()}).groupby('p').agg(h=('h', 'max'), l=('l', 'min'), n=('h', 'size')).reindex(range(NLET))
    good = (G.n.fillna(0) >= MIN_BARS).astype(float); okw = good.rolling(BACK + AFTER + 1, min_periods=BACK + AFTER + 1).min().shift(-AFTER) == 1; out = []   # letters p-8 .. p+2 all present
    if floor:
        far = G.h.shift(1).rolling(BACK, min_periods=BACK).max(); edge = pd.concat([G.l.shift(-i) for i in range(1, AFTER + 1)], axis=1).min(axis=1, skipna=False); gap = edge - far
    else:
        far = G.l.shift(1).rolling(BACK, min_periods=BACK).min(); edge = pd.concat([G.h.shift(-i) for i in range(1, AFTER + 1)], axis=1).max(axis=1, skipna=False); gap = far - edge
    last_p = int(mins.max()) // 30
    for p in G.index[okw & (gap >= MIN_H * adr)]:
        if p + AFTER + 1 <= last_p:
            out.append((int(p), int(edge[p]), int(far[p])))
    return out


def standing(H, Lo, k, sep):
    """Pure, long frame. From bar k: the first STANDING LOW = the lowest low so far, once a later bar has traded `sep` above it without making a new low.
    Returns (level, c), c the bar that confirms it, or None."""
    m = int(Lo[k])
    for q in range(k + 1, len(Lo)):
        if Lo[q] < m:
            m = int(Lo[q])
        elif H[q] - m >= sep:
            return m, q
    return None


def _standing_second(h, l, k, sep, floor):
    """Second method on REAL prices, vectorised, the two sides written out."""
    if len(h) - k < 2:
        return None
    if floor:
        pm = np.minimum.accumulate(l[k:])[:-1]; ok = (l[k + 1:] >= pm) & (h[k + 1:] - pm >= sep)
    else:
        pm = np.maximum.accumulate(h[k:])[:-1]; ok = (h[k + 1:] <= pm) & (pm - l[k + 1:] >= sep)
    if not ok.any():
        return None
    i = int(np.argmax(ok)); return int(pm[i]), k + 1 + i


def find_all(B, T, check=True):
    """OUTCOME-BLIND: every strip of every usable trade date and every numbered test (P1 the strip's edge, P2 the range edge beside it, P2x the range's other side)
    whose entry comes by 15:30. With `check`, the strips, the standing levels and the test sequences are rebuilt by second methods on real prices."""
    fr = FB.frames(B); m_all = rel_min(B.et.to_numpy()); td = B.trade_date.to_numpy(); o, h, l, c = (B[x].to_numpy() for x in ('open', 'high', 'low', 'close'))
    ok = set(T.index[T.usable & T.adr.notna()]); cut = np.flatnonzero(np.r_[True, td[1:] != td[:-1], True]); one = B.groupby('trade_date').contract.nunique(); S, X, chk = [], [], [0, 0]

    def seq(kind, f, start, level, sid, base, strip, m, sl, sep, a):
        """Numbered tests of `level` in frame f from bar `start`; rows while the entry is in time and (P2 / P2x) the strip is still untouched."""
        O, H, Lo, C = (x[sl] for x in fr[f]); ts = ER.tests(m[start:], O[start:], H[start:], Lo[start:], C[start:], level, BIG, int(m[start]), T_POKE, sep); n = 0
        if check:
            chk[0] += 1; chk[1] += [t[:3] for t in ts] != ER._tests_second(m[start:], o[sl][start:], h[sl][start:], l[sl][start:], c[sl][start:], f * level, f * BIG, int(m[start]), T_POKE, sep, f == 1)
        for num, kk, j, away in ts:
            ie = start + j + 1
            if ie >= len(m) or m[ie] > FB.LAST_ENTRY or (kind != 'P1' and strip[0][strip[1]:ie].min() <= strip[2]):
                break
            X.append(dict(base, sid=sid, kind=kind, f=f, level=level, num=num, ik=a + start + kk, ij=a + start + j, ie=a + ie, m_k=int(m[start + kk]), m_e=int(m[ie]), depth=int(level - Lo[start + kk:start + j + 1].min()))); n += 1
        return n

    for a, b in zip(cut[:-1], cut[1:]):
        d = td[a]
        if d not in ok or one[d] != 1:
            continue
        adr = float(T.adr[d]); m = m_all[a:b]; sl = slice(a, b); sep = SEP * adr
        for f in (1, -1):
            O, H, Lo, C = (x[sl] for x in fr[f]); H2, Lo2 = fr[-f][1][sl], fr[-f][2][sl]; st = strips(m, H, Lo, adr)
            if check:
                chk[0] += 1; chk[1] += [(p, f * e, f * fa) for p, k, e, fa in st] != _strips_second(B.iloc[a:b], adr, f == 1)
            for p, k, edge, far in st:
                sid = len(S); base = dict(strip_f=f, trade_date=d, adr=adr, edge=edge, height_adr=(edge - far) / adr, p=p, known_m=int(m[k])); n1 = seq('P1', f, k, edge, sid, base, None, m, sl, sep, a); n2 = n3 = 0
                sv, sx = standing(H, Lo, k, sep), standing(H2, Lo2, k, sep)
                if check:
                    chk[0] += 2; r1, r2 = _standing_second(h[sl], l[sl], k, sep, f == 1), _standing_second(h[sl], l[sl], k, sep, f != 1)
                    chk[1] += (None if sv is None else (f * sv[0], sv[1])) != r1; chk[1] += (None if sx is None else (-f * sx[0], sx[1])) != r2
                if sv is not None and sv[0] > edge and sv[1] + 1 < len(m):
                    n2 = seq('P2', f, sv[1] + 1, sv[0], sid, dict(base, gap_adr=(sv[0] - edge) / adr), (Lo, k, edge), m, sl, sep, a)
                if sx is not None and sx[1] + 1 < len(m) and Lo[k:sx[1] + 1].min() > edge:
                    n3 = seq('P2x', -f, sx[1] + 1, sx[0], sid, dict(base, gap_adr=(-sx[0] - edge) / adr), (Lo, k, edge), m, sl, sep, a)
                S.append(dict(base, sid=sid, n_p1=n1, n_p2=n2, n_p2x=n3, has_top=sv is not None and sv[0] > edge))
    assert chk[1] == 0, f'second method: {chk[1]} of {chk[0]} differ'
    S, X = pd.DataFrame(S), pd.DataFrame(X); X.attrs['checked'] = chk[0]
    if len(X):
        X['cash'] = (X.m_e >= FB.C0) & (X.m_e <= FB.LAST_ENTRY); X['fast_cash'] = (X.p >= 31) & (X.p <= 43); X['depth_adr'] = X.depth / X.adr; X['hours_known'] = (X.m_k - X.known_m) / 60.0
    return S, X


def uniq(Y):
    """One entry bar and side counts once (P1, then P2, then P2x; the earliest strip of the day first)."""
    return Y.assign(_p=Y.kind.map({k: i for i, k in enumerate(KINDS)})).sort_values(['trade_date', 'f', 'ie', '_p', 'sid'], kind='stable').drop_duplicates(['trade_date', 'f', 'ie']).drop(columns='_p')


def score(B, X):
    """Row 366's yardstick on the all-hours bars: the fade and the same entry taken the other way."""
    fr, m, td = FB.frames(B), rel_min(B.et.to_numpy()), B.trade_date.to_numpy(); rows = []
    for r in X.itertuples():
        d = M.dist('adr', DSH, r.adr); res = dict(d=d)
        for name, f in (('', r.f), ('m_', -r.f)):
            O, H, Lo, C = fr[f]; e = int(O[r.ie]); px, why, q = GS._exit(O, H, Lo, C, m, td, r.ie, e - d, e + d); res.update({name + 'pnl': int(px - e), name + 'why': why, name + 'q': int(q)})
        rows.append(res)
    Y = pd.concat([X.reset_index(drop=True), pd.DataFrame(rows)], axis=1); Y['gross'], Y['m_gross'] = Y.pnl / Y.adr, Y.m_pnl / Y.adr; Y['adv'] = ED.adverse(B, Y)
    return Y


def audit_frame(B, Y):
    """Second method on REAL prices (edge_retest._exit_second, the two sides written out). Returns (mismatches, results rebuilt)."""
    o, h, l, c = (B[x].to_numpy() for x in ('open', 'high', 'low', 'close')); m, td = rel_min(B.et.to_numpy()), B.trade_date.to_numpy(); bad = 0
    for r in Y.itertuples():
        a = ER._exit_second(o, h, l, c, m, td, int(r.ie), int(r.d), r.f == 1); b = ER._exit_second(o, h, l, c, m, td, int(r.ie), int(r.d), r.f != 1)
        bad += (a != (int(r.pnl), r.why)) + (b != (int(r.m_pnl), r.m_why))
    return int(bad), 2 * len(Y)


def _load():
    B, Vv = TV.load_all()[:2]; B = B[(B.et < 1020) | (B.et >= 1080)].reset_index(drop=True)   # one stray 17:00 bar (2016-11-02) is outside the 18:00-17:00 trade date
    assert pd.Timestamp(B.trade_date.max()) <= pd.Timestamp(TV.HI) and pd.Timestamp(B.trade_date.min()) >= pd.Timestamp(TV.LO)
    assert (B.open.to_numpy() % 1 == 0).all()                                      # ticks
    return B, L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300)


def count():
    B, T = _load(); S, X = find_all(B, T); os.makedirs(OUT, exist_ok=True); S.to_parquet(os.path.join(OUT, 'strips.parquet')); X.to_parquet(os.path.join(OUT, 'tests.parquet'))
    U = uniq(X); yrs = (pd.Timestamp(TV.HI) - pd.Timestamp(TV.LO)).days / 365.25; out = dict(second_method_checks=int(X.attrs['checked']))
    from scipy.stats import norm
    z = norm.ppf(1 - ALPHA / FAMILY_TESTS) + norm.ppf(0.80)
    def line(lab, G):                                                              # noqa: E306
        d = int(G.trade_date.nunique()); out[lab] = dict(n=len(G), days=d, a_year=round(len(G) / yrs, 1)); print(f"{lab:66s} n {len(G):5d}  days {d:4d}  a year {len(G) / yrs:6.1f}")
    print('second-method checks (strips, standing levels, test sequences rebuilt):', out['second_method_checks'], 'mismatches 0')
    line('strips at least 0.05 of ADR20 tall', S); line('  left by a drop (sellers above)', S[S.strip_f == -1]); line('  left by a pop (buyers below)', S[S.strip_f == 1]); line('  fast letter in Globex', S[(S.p < 31) | (S.p > 43)]); line('  fast letter in cash hours', S[(S.p >= 31) & (S.p <= 43)])
    line('  the zone tested the same trade date', S[S.n_p1 > 0]); line('  a standing range edge formed beside the zone', S[S.has_top]); line('  that range edge tested', S[S.n_p2 > 0]); print('  strip height, share of ADR20: median', round(float(S.height_adr.median()), 3), 'p90', round(float(S.height_adr.quantile(0.9)), 3))
    for k in KINDS:
        G = U[U.kind == k]; line(f'{k} {NAME[k]}: tests, one entry bar once', G); line('    entry in cash hours 09:30-15:30', G[G.cash]); line('    entry in Globex', G[~G.cash]); line('    1st / 2nd / 3rd or later: ' + ' / '.join(str(int(x)) for x in ((G.num == 1).sum(), (G.num == 2).sum(), (G.num >= 3).sum())), G)
        line('    the fade is a short / a long: ' + ' / '.join(str(int(x)) for x in ((G.f == -1).sum(), (G.f == 1).sum())), G)
    G = U[U.kind == 'P2']; print('  P2: the range edge sits this far from the zone, share of ADR20: median', round(float(G.gap_adr.median()), 3), 'p90', round(float(G.gap_adr.quantile(0.9)), 3))
    for k in ('P1', 'P2'):
        mde = float(z * DSH * (1 / max(1, U[U.kind == k].trade_date.nunique())) ** 0.5); out[k] = dict(mde_adr=round(mde, 4), hold_rate_from=round(50 + 100 * mde / (2 * DSH), 1)); print(f"{k} smallest findable {mde:.4f} of ADR20 = a hold rate from {50 + 100 * mde / (2 * DSH):.1f} in 100")
    json.dump(out, open(os.path.join(OUT, 'count.json'), 'w'), indent=1)


def stats(Y):
    U = uniq(Y); K = {k: U[U.kind == k] for k in KINDS}; res = dict(P1=ED._arm(K['P1'], FAMILY_TESTS), P2=ED._arm(K['P2'], FAMILY_TESTS)); D_ = {}
    g = ED._gap(K['P2'], K['P2x'], n_tests=1); g['verdict'] = 'described only'; g.pop('family_p'); res['described_gap_P2_minus_P2x'] = g
    for k in KINDS:
        G = K[k]; D_[f'{k} all'] = ED._desc(G)
        for lab, q in (('entry in cash hours', G.cash), ('entry in Globex', ~G.cash), ('fast letter in cash hours', G.fast_cash), ('fast letter in Globex', ~G.fast_cash), ('1st test', G.num == 1), ('2nd test', G.num == 2), ('3rd or later', G.num >= 3),
                       ('the fade is a short', G.f == -1), ('the fade is a long', G.f == 1), ('within 2 hours of the strip being known', G.hours_known <= 2), ('later than 2 hours', G.hours_known > 2)):
            D_[f'{k} {lab}'] = ED._desc(G[q])
        D_[f'{k} by era'] = ED._eras(G)
    G = K['P1']; fs = G.depth_adr / G.height_adr; hq = G.height_adr.quantile([1 / 3, 2 / 3]).to_numpy()
    for lab, q in (('shallow poke (under a quarter of the strip)', fs < 0.25), ('deep poke (half the strip or more)', fs >= 0.5), ('short strip (lowest third of heights)', G.height_adr <= hq[0]), ('tall strip (highest third)', G.height_adr > hq[1])):
        D_[f'P1 {lab}'] = ED._desc(G[q])
    G = K['P2']
    for lab, q in (('range edge within 0.10 of ADR20 of the zone', G.gap_adr <= 0.10), ('range edge farther from the zone', G.gap_adr > 0.10)):
        D_[f'P2 {lab}'] = ED._desc(G[q])
    res['described'] = D_
    return res


def show(res):
    for t in ('P1', 'P2', 'described_gap_P2_minus_P2x'):
        print(t, json.dumps(res[t]))
    for k, v in res['described'].items():
        print(f'  {k}:', json.dumps(v))


def _syn(seed):
    B = M._fine(seed).reset_index(drop=True); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300)
    return B, find_all(B, T)[1]


def null(lo, hi):
    """No-skill check on exact random walks: every arm should read about zero before costs."""
    YS, bad, n = [], 0, 0
    for seed in range(lo, hi):
        B, X = _syn(seed)
        if not len(X):
            continue
        Y = score(B, X); b, k = audit_frame(B, Y); bad += b; n += k; Y['seed'] = seed; YS.append(Y)
    Y = pd.concat(YS, ignore_index=True); print('seeds', hi - lo, 'tests', len(Y), '| second method: results rebuilt', n, 'mismatches', bad)
    for lab, A in tuple((f'{k} {NAME[k]}', Y[Y.kind == k]) for k in KINDS) + (('P1 entry in cash hours', Y[(Y.kind == 'P1') & Y.cash]), ('P2 entry in cash hours', Y[(Y.kind == 'P2') & Y.cash]), ('P2 later tests', Y[(Y.kind == 'P2') & (Y.num >= 2)])):
        R = A.pnl / A.d; per = R.groupby(A.seed).mean(); print(f"{lab:36s} n {len(A):6d} | mean {R.mean():+.4f} of the distance (se over seeds {per.std(ddof=1) / np.sqrt(len(per)):.4f}) | held {np.mean(A.why == 'target'):.3f} broke {np.mean(A.why == 'stop'):.3f}")
    assert bad == 0


def dryrun():
    YS = []
    for seed in (900, 901, 902, 903):
        B, X = _syn(seed); Y = score(B, X); assert audit_frame(B, Y)[0] == 0; Y['trade_date'] = Y.trade_date + pd.Timedelta(days=200 * (seed - 900)); YS.append(Y)
    res = stats(pd.concat(YS, ignore_index=True)); show(res); json.dumps(res); print('dryrun ok (made-up walks; nothing saved)')


def run():
    lk, fx = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'tests.parquet'); assert os.path.exists(fx), 'run the count stage first'; assert not os.path.exists(os.path.join(OUT, 'result.json')), 'the look is spent'
    B, T = _load(); X = pd.read_parquet(fx); assert pd.to_datetime(X.trade_date).max() <= pd.Timestamp(TV.HI)
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family='single_print_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=2,
                           label="row 369: the single print as a zone defended the same day (P1 the fade of numbered tests of the zone's edge) and the range that forms beside it (P2 the fade of numbered tests of the range edge on the zone's side), all hours",
                           script='scripts/edge_plan/single_print.py', prereg='docs/SINGLE_PRINT_PREREG_20261207.md', claimSlug='single_print_20261207', ref='register row 369',
                           notes="two counted tests (x2); the numbered test and the first-passage yardstick of row 366 (0.15 ADR20 each way), on the all-hours bars; NQ only; Globex and cash entries together, split described; the range's other side described"))
    if look is None:
        sys.exit('look not logged (the ledger keeps one row per ref), nothing read')
    open(lk, 'w').write(str(look)); print('look', look); Y = score(B, X); Y.to_parquet(os.path.join(OUT, 'scored.parquet')); res = stats(Y); res['look'] = str(look)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str); show(res)


def audit():
    B, T = _load(); Y = pd.read_parquet(os.path.join(OUT, 'scored.parquet')); b, n = audit_frame(B, Y); S2, X2 = find_all(B, T); key = ['trade_date', 'f', 'sid', 'num', 'ie']
    same = len(X2) == len(Y) and bool((X2[key].to_numpy() == Y[key].to_numpy()).all()) and bool((X2.kind.to_numpy() == Y.kind.to_numpy()).all())
    print(f'results rebuilt by the second method: {n} mismatches {b} | the test list rebuilt equal: {same}'); assert b == 0 and same


def selftest():
    n = 0; assert rel_min(np.array([1080, 1439, 0, 570, 959, 1019])).tolist() == [-360, -1, 0, 570, 959, 1019]; n += 1   # 18:00 = -360; 15:59 stays 959
    # 12 letters of 30 one-minute bars from 18:00. Letters 0-7 trade 100-110; letter 8 (22:00) runs 105 -> 150; letters 9 and 10 trade 140-150; letter 11 trades 135-150.
    m = np.arange(-360, -360 + 12 * 30); let = (m + 360) // 30; H = np.where(let < 8, 110, 150); Lo = np.where(let < 8, 100, np.where(let == 8, 105, np.where(let == 11, 135, 140)))
    st = strips(m, H, Lo, adr=400.0); assert st == [(8, 330, 140, 110)], st; n += 1    # strip 110..140 (30 >= 0.05 x 400 = 20), known at the first bar of letter 11 (index 330), edge 140
    assert strips(m, H, Lo, adr=700.0) == []; n += 1                                 # 30 < 0.05 x 700 = 35: too thin
    Lo2 = Lo.copy(); Lo2[(let == 9) & (m % 30 == 5)] = 108; assert strips(m, H, Lo2, adr=400.0) == []; n += 1   # the letter after trades back through: no strip
    keep = ~((let == 10) & (m % 30 >= 15)); assert strips(m[keep], H[keep], Lo[keep], adr=400.0) == []; n += 1   # a letter with only 15 bars: not judged
    H3 = H.copy(); H3[let == 0] = 125; st3 = strips(m, H3, Lo, adr=400.0); assert st3 == [], st3; n += 1          # 125 traded four hours earlier: the strip 125..140 is 15 tall, under 20
    B1 = pd.DataFrame({'ns': (pd.Timestamp('2020-06-01 18:00', tz='America/New_York').value + (m + 360).astype(np.int64) * 60_000_000_000), 'high': H, 'low': Lo})
    assert _strips_second(B1, 400.0, True) == [(8, 140, 110)] and _strips_second(B1, 700.0, True) == []; n += 1  # the second method agrees on the hand case
    B2 = pd.DataFrame({'ns': B1.ns, 'high': -Lo, 'low': -H}); assert _strips_second(B2, 400.0, False) == [(8, -140, -110)]; n += 1   # and on its mirror (a drop)
    # the test rule on the strip's edge: after the strip is known (index 330) a poke to 138 closing back above 140 is test 1; entry the next bar.
    # (My first hand case here was wrong, fixed before any real number: letter 11's lows of 135 are themselves a poke at its first bar; they are set to 141 here.)
    O = np.full(len(m), 145); C = np.full(len(m), 145); Lo4 = Lo.copy(); Lo4[let == 11] = 141; Lo4[340] = 138; ts = ER.tests(m[330:], O[330:], H[330:], Lo4[330:], C[330:], 140, BIG, int(m[330]), T_POKE, 0.10 * 400)
    assert [t[:3] for t in ts] == [(1, 10, 10)], ts; n += 1
    # the standing low: lows 50, 48, 49, 47, 47, 52 and highs 2 above each low, sep 6. The low 47 (bar 3) stands once bar 5 trades 54 >= 47 + 6 without a new low.
    Ls = np.array([50, 48, 49, 47, 47, 52]); Hs = Ls + 2; assert standing(Hs, Ls, 0, 6) == (47, 5) and standing(Hs, Ls, 0, 8) is None; n += 1
    assert _standing_second(Hs, Ls, 0, 6, True) == (47, 5) and _standing_second(Hs, Ls, 0, 8, True) is None; n += 1
    assert _standing_second(-Ls, -Hs, 0, 6, False) == (-47, 5); n += 1               # the mirror: a standing top on real prices
    Hb = np.array([52, 60, 51]); Lb = np.array([50, 44, 45]); assert standing(Hb, Lb, 0, 6) == (44, 2) and _standing_second(Hb, Lb, 0, 6, True) == (44, 2); n += 1   # the bar that makes the low (bar 1, high 60) cannot confirm it; bar 2 does (51 - 44 = 7)
    print('selftest:', n, 'cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'null':
        null(int(sys.argv[2]), int(sys.argv[3]))
    else:
        {'selftest': selftest, 'count': count, 'dryrun': dryrun, 'run': run, 'audit': audit}.get(st, lambda: sys.exit(__doc__))()
