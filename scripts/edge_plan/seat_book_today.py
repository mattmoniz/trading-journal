#!/usr/bin/env python3
"""Row 509 (docs/SEAT_BOOK_TODAY_PREREG_20261213.md): the whole seat book (trend NB, strong open SO, close rule VCC, opening-range break OOB) at today's
range with range-scaled stops, NQ 2016-10-10..2025-05-05, in-sample only (described, 0 counted tests). Stages: selftest (synthetic only) | run.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/seat_book_today.py selftest|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import combined_book_nb_oob as CB  # noqa: E402  (also puts statbook / quant on sys.path)
import context_exits as CE  # noqa: E402
import vol_control_held as VH  # noqa: E402
import vol_control_selling as VC  # noqa: E402

NB, NS, QV = CB.NB, CB.NS, CB.QV
FAMILY = CLAIM = 'seat_book_today_20261213'; PREREG = 'docs/SEAT_BOOK_TODAY_PREREG_20261213.md'; SCRIPT = 'scripts/edge_plan/seat_book_today.py'
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'seat_book_today'); CB_OUT = CB.OUT
VCC_BAR, VCC_OUT, USD_PT, COST, STOP_AGAINST = 380, 389, CB.USD_PT, CB.COST, -0.15   # 15:50 entry, last bar 15:59 (bars indexed from 09:30)
SEATS = ('nb', 'so', 'vcc', 'oob')


# ---------------------------------------------------------------- pure logic (selftest calls exactly these)
def holds(kind, e, x, b):
    """Is a position open at bar b? NB / OOB / VCC: row 508's convention e < b <= x. SO (enters before the first check): e <= b <= x."""
    return (e <= b <= x) if kind == 'so' else (e < b <= x)


def usd_of(pts, adr, now, n=1):
    """ONE conversion (row 508's usd()): points x today's range / the session's own adr x 2 dollars a point, minus the per-trade cost times the trade count."""
    return pts * (now / adr) * USD_PT - COST * n


def vcc_points(side, last10, adr):
    """Close rule: side x last10 (ADR20 units) x the rule's own adr = points."""
    return side * last10 * adr


def quarter(x):
    """Row 508's 'quarter' (CB.replay_version s_q): the seat's average cut to a quarter = series minus 0.75 x its own mean (applied here to every seat)."""
    x = np.asarray(x, float); return x - 0.75 * x.mean()


def no_edge(x):
    """Row 508's 'no edge' (CB.run_race(v - v.mean())): the seat's average removed."""
    x = np.asarray(x, float); return x - x.mean()


def keep_flags(S, active):
    """S: dict(nb=[(side,e,x,usd)], so/oob/vcc=(side,e,x,usd) or None). Only seats in `active` exist. Section 4: an NB leg / OOB trade that starts while SO
    holds the opposite side is dropped; a VCC trade is dropped when a (kept) NB / OOB / SO position holds the opposite side at bar 380.
    Returns (nb_keep list, oob_keep, vcc_keep, so_keep)."""
    so = S['so'] if 'so' in active else None
    opp_so = lambda side, b: so is not None and so[0] == -side and holds('so', so[1], so[2], b)  # noqa: E731
    nbk = [not opp_so(l[0], l[1]) for l in S['nb']] if 'nb' in active else []
    oo = S['oob'] if 'oob' in active else None
    ook = oo is not None and not opp_so(oo[0], oo[1])
    vc = S['vcc'] if 'vcc' in active else None
    vk = vc is not None
    if vk:
        h = [(l[0], 'nb', l[1], l[2]) for l, k in zip(S['nb'] if 'nb' in active else [], nbk) if k]
        if ook: h.append((oo[0], 'oob', oo[1], oo[2]))
        if so is not None: h.append((so[0], 'so', so[1], so[2]))
        vk = not any(s == -vc[0] and holds(kd, e, x, vc[1]) for s, kd, e, x in h)
    return nbk, bool(ook), bool(vk), so is not None


def seat_usd(S, active, drops):
    """Per-seat dollars and trade counts of one session -> dict(seat -> (usd, n))."""
    nbk, ook, vk, _ = keep_flags(S, active) if drops else ([True] * len(S['nb']), S['oob'] is not None, S['vcc'] is not None, True)
    r = {}
    if 'nb' in active: r['nb'] = (sum(l[3] for l, k in zip(S['nb'], nbk) if k), int(sum(nbk)))
    if 'so' in active: r['so'] = (S['so'][3], 1) if S['so'] else (0.0, 0)
    if 'vcc' in active: r['vcc'] = (S['vcc'][3], 1) if (S['vcc'] and vk) else (0.0, 0)
    if 'oob' in active: r['oob'] = (S['oob'][3], 1) if (S['oob'] and ook) else (0.0, 0)
    return r


def book_series(sess, active, drops):
    """Per-seat session dollar arrays for a set of active seats: dict(seat -> (usd array, n array))."""
    rows = [seat_usd(S, active, drops) for S in sess]
    return {k: (np.array([r[k][0] for r in rows], float), np.array([r[k][1] for r in rows], int)) for k in active}


def same_side_open(S, active, drops):
    """True when two or more DIFFERENT seats hold the same side at the same bar (intervals inclusive of both ends)."""
    nbk, ook, vk, _ = keep_flags(S, active) if drops else ([True] * len(S['nb']), True, True, True)
    iv = []
    if 'nb' in active: iv += [('nb', l[0], l[1], l[2]) for l, k in zip(S['nb'], nbk) if k]
    if 'so' in active and S['so']: iv.append(('so',) + tuple(S['so'][:3]))
    if 'oob' in active and S['oob'] and ook: iv.append(('oob',) + tuple(S['oob'][:3]))
    if 'vcc' in active and S['vcc'] and vk: iv.append(('vcc',) + tuple(S['vcc'][:3]))
    return any(a[0] != b[0] and a[1] == b[1] and max(a[2], b[2]) <= min(a[3], b[3]) for i, a in enumerate(iv) for b in iv[i + 1:])


def reading(base, plus):
    """Section 6. base / plus: dict(measured=[pass,fail,undec], quarter=[...]). SUPPORTED ON PAPER only if the pass share rises in BOTH rows and in both
    rows the pass share rises by more than the fail share rises. Returns (verdict, the four numbers)."""
    d = {r: (plus[r][0] - base[r][0], plus[r][1] - base[r][1]) for r in ('measured', 'quarter')}
    ok = all(d[r][0] > 0 and d[r][0] > d[r][1] for r in d)
    return ('SUPPORTED ON PAPER' if ok else 'NOT SUPPORTED'), dict(dpass_measured=d['measured'][0], dfail_measured=d['measured'][1], dpass_quarter=d['quarter'][0], dfail_quarter=d['quarter'][1])


def book_rows(ser, mult=1.0):
    """ser: dict(seat -> usd array). Book stats + races: measured, every seat's average cut to a quarter, no edge."""
    meas = sum(ser.values()) * mult; q = sum(quarter(v) for v in ser.values()) * mult; ne = sum(no_edge(v) for v in ser.values()) * mult
    r = CB.series_stats(meas); r.update(race_measured=CB.run_race(meas), race_quarter=CB.run_race(q), race_no_edge=CB.run_race(ne), quarter_mean=float(q.mean()))
    return r


def gate(name, ok, detail):
    print(f"GATE {name}: {'PASS' if ok else 'FAIL'} {detail}")
    if not ok: sys.exit(f'hard stop: gate {name}')


def log_look():
    mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk):
        lk = dict(family=FAMILY, dataWindow='2016-10-10..2025-05-05 NQ (+ ES closes for the close rule); nothing later', kind='EXPLORE', tests=0, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                  label='Row 509: the whole seat book (trend, strong open, close rule, opening-range break) at today\'s range with range-scaled stops, in-sample (0 counted tests)')
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged: ' + r.stderr[-300:]
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    return int(open(mk).read().strip())


def nb_legs_and_oob(df, g, F, adr, day_to_d):
    """Re-run row 508's pair rule (CB.pair_day, no cap) per session to get the per-leg NB trades. Gate 2b checks them against the saved file."""
    legs, oobs = [], []
    for r in df.itertuples():
        d = day_to_d[pd.Timestamp(r.day)]; a_d = float(adr[d])
        oob = dict(side=int(r.oob_side), ao=int(r.oob_ao), xo=int(r.oob_xo)) if r.oob_present else None
        fn = lambda busy=None, skipped=None, _d=int(d): NS.walk_stop(g, F, _d, CB.NB_SHARE * a_d, CB.NB_CAP, busy=busy, skipped=skipped)  # noqa: E731
        nb1, kept, _ = CB.pair_day(fn, oob)
        legs.append([(int(s), int(em), int(xm), float(s * (xp - ep))) for s, em, ep, xm, xp, _ in nb1]); oobs.append(bool(kept))
    return legs, np.array(oobs)


def vcc_table():
    """Close rule exactly as VH.check() loads it (ES held=False). Returns (days, side, tr, last10, adr) aligned on the rule's own days + the summary gate."""
    Bn = VH.BRM.V.frame('NQ', 'calib'); Bn = Bn[Bn.ns <= VH.BRM.CUTOFF_NS].reset_index(drop=True)
    E = VH.es_daily(VH.S.load('ES', VH.EXP[0], VH.EXP[1], held=False))
    out = VH.rule(E, Bn, VH.EXP[0], VH.EXP[1]); r = VH.summary(*out)
    A = json.load(open(os.path.join(VH.OUT, 'audit.json')))['trade_all']
    gate('2d close rule reproduces audit.json trade_all', r['n'] == A['n'] and abs(r['usd'] - A['usd']) < 0.06, f"n {r['n']} vs {A['n']}, usd within 0.06 (diff {abs(r['usd'] - A['usd']):.3f})")
    W = VC.windows(Bn, VH.MP.adr20_table(Bn)); W = W[(W.index >= pd.Timestamp(VH.EXP[0])) & np.isfinite(W.adr)]
    days, side, _, tr, _, _, _ = out
    assert len(W) == len(days) and (W.index == days).all(), 'close-rule windows not aligned with rule days'
    return days, side, tr, W.last10.to_numpy(float), W.adr.to_numpy(float)


def fmt(r):
    return f"mean ${r['mean']:+7.2f} sd {r['sd']:6.0f} worst {r['worst']:+7.0f} fall {r['fall']:6.0f} | race pass/fail: meas {r['race_measured'][0]:.1%}/{r['race_measured'][1]:.1%} qtr {r['race_quarter'][0]:.1%}/{r['race_quarter'][1]:.1%} none {r['race_no_edge'][0]:.1%}/{r['race_no_edge'][1]:.1%}"


def run():
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    look = log_look(); print('look', look)
    df = pd.read_parquet(os.path.join(CB_OUT, 'sessions.parquet')).reset_index(drop=True); ref = json.load(open(os.path.join(CB_OUT, 'result.json')))
    now = float(ref['rth_adr20_next']); days = pd.DatetimeIndex(pd.to_datetime(df.day)); sess_set = set(days); adr_s = df.adr.to_numpy(float); n_s = len(df)
    assert days.max() <= CB.MAX_READ and n_s == len(sess_set)
    # 2a: the two row-508 seats alone, rebuilt from its saved points with the one conversion, equal its saved today figures
    for k, pc, nc in (('nb_alone', 'nb_pts_alone', 'nb_n_alone'), ('oob_alone', 'oob_pts_alone', 'oob_n_alone')):
        v = usd_of(df[pc].to_numpy(float), adr_s, now, df[nc].to_numpy(float)); st = CB.series_stats(v)
        gate(f'2a {k}', abs(st['mean'] - ref['all_oob']['today'][k]['mean']) < 0.005 and abs(st['sd'] - ref['all_oob']['today'][k]['sd']) < 0.005, f"mean {st['mean']:.4f} vs {ref['all_oob']['today'][k]['mean']:.4f}")
    bb = usd_of(df.oob_pts_rule.to_numpy(float), adr_s, now, df.oob_n_rule.to_numpy(float)) + usd_of(df.nb_pts_rule.to_numpy(float), adr_s, now, df.nb_n_rule.to_numpy(float))
    gate('2a busy_book (rule series)', abs(bb.mean() - ref['all_oob']['today']['busy_book']['mean']) < 0.005, f"mean {bb.mean():.4f} vs {ref['all_oob']['today']['busy_book']['mean']:.4f}")
    # 2b: per-leg NB under row 508's pair rule sums to nb_pts_rule on every session
    g = NB.load('NQ'); F = NB.features(g); adr = NB.adr20(g, F); day_to_d = {pd.Timestamp(x): i for i, x in enumerate(g['days'])}
    legs, kept = nb_legs_and_oob(df, g, F, adr, day_to_d)
    dif = max(abs(sum(l[3] for l in lg) - p) for lg, p in zip(legs, df.nb_pts_rule)); nleg = np.array([len(lg) for lg in legs])
    gate('2b NB legs sum to nb_pts_rule', dif < 1e-6 and (nleg == df.nb_n_rule.to_numpy()).all() and (kept == df.oob_kept.to_numpy()).all() and np.allclose([adr[day_to_d[d]] for d in days], adr_s),
         f"{n_s} sessions, max abs diff {dif:.2e}, legs {int(nleg.sum())}")
    # 2c: strong open re-walk reproduces each saved row
    X = CE.Ctx(); rows, _ = CE.trades(X); so_all = [t for t in rows if t['setup'] == 'SO']; so, match, outside = {}, 0, 0
    for t in so_all:
        if t['day'] not in sess_set: outside += 1; continue
        pts, xo, _ = CE.walk(t, X.arrays(t['i'])); match += int(np.isfinite(pts) and abs(pts - t['book']) < 1e-6)
        assert t['day'] not in so, 'two SO rows on one day'; so[t['day']] = (int(t['side']), int(t['a']), int(xo), float(pts))
    gate('2c strong open walk == saved book', match == len(so), f"{match} of {len(so)} match; {outside} rows outside the sessions dropped")
    vd, vside, vtr, vl10, vadr = vcc_table(); vcc = {}
    for d, s_, t_, l_, a_ in zip(vd, vside, vtr, vl10, vadr):
        if t_ and pd.Timestamp(d) in sess_set: vcc[pd.Timestamp(d)] = (int(s_), VCC_BAR, VCC_OUT, vcc_points(int(s_), float(l_), float(a_)))
    first = next((i for i, d in enumerate(days) if d >= vd[(vside != 0)][0]), n_s)
    insess = np.array([pd.Timestamp(d) in sess_set for d in vd]); unmod = int(((vside * vl10 < STOP_AGAINST) & vtr & insess).sum())   # the close rule's unmodelled 0.15 ADR20 stop
    # 3: ONE conversion for every leg
    sess = []
    for i, d in enumerate(days):
        cv = lambda pts, n=1, _i=i: usd_of(pts, adr_s[_i], now, n)  # noqa: E731
        o = (int(df.oob_side[i]), int(df.oob_ao[i]), int(df.oob_xo[i]), cv(float(df.oob_pts_alone[i]))) if kept[i] else None
        sess.append(dict(nb=[(s, e, x, cv(p)) for s, e, x, p in legs[i]], so=(so[d][:3] + (cv(so[d][3]),)) if d in so else None, vcc=(vcc[d][:3] + (cv(vcc[d][3]),)) if d in vcc else None, oob=o))
    # 4: counts of the busy approximation (all four seats active)
    cnt = dict(nb_legs=sum(len(S['nb']) for S in sess), so_trades=len(so), vcc_trades=len(vcc), oob_trades=int(kept.sum()), vcc_sessions_leading_zero=first, vcc_unmodelled_stop_sessions=unmod)
    F4 = [keep_flags(S, SEATS) for S in sess]
    cnt['nb_legs_dropped'] = sum(len(S['nb']) - sum(f[0]) for S, f in zip(sess, F4)); cnt['oob_dropped'] = sum(1 for S, f in zip(sess, F4) if S['oob'] and not f[1]); cnt['vcc_dropped'] = sum(1 for S, f in zip(sess, F4) if S['vcc'] and not f[2])
    cnt['dropped_usd'] = dict(nb=float(sum(l[3] for S, f in zip(sess, F4) for l, k in zip(S['nb'], f[0]) if not k)), oob=float(sum(S['oob'][3] for S, f in zip(sess, F4) if S['oob'] and not f[1])), vcc=float(sum(S['vcc'][3] for S, f in zip(sess, F4) if S['vcc'] and not f[2])))
    print('4) busy approximation counts', json.dumps(cnt))
    # 5: per seat, correlations, overlap, books
    plain = book_series(sess, SEATS, False); drop = book_series(sess, SEATS, True); half = n_s // 2; seat = {}
    for k in SEATS:
        x, n = plain[k]; st = CB.series_stats(x); seat[k] = dict(sessions_with_trade=int((n > 0).sum()), **st, h1=float(x[:half].mean()), h2=float(x[half:].mean()), mean_with_drops=float(drop[k][0].mean()))
        print(f"5) {k:3s} trades-sessions {seat[k]['sessions_with_trade']:4d} mean ${st['mean']:+7.2f} t {st['t']:+.2f} halves {seat[k]['h1']:+.2f}/{seat[k]['h2']:+.2f} sd {st['sd']:.0f} worst {st['worst']:+.0f} (with drops mean {seat[k]['mean_with_drops']:+.2f})")
    cm = np.corrcoef([plain[k][0] for k in SEATS]); share = {m: float(np.mean([same_side_open(S, SEATS, m) for S in sess])) for m in (False, True)}
    print('   corr (nb, so, vcc, oob):', np.round(cm, 3).tolist(), '| share >=2 seats same side: plain', f"{share[False]:.3%}", 'with drops', f"{share[True]:.3%}")
    BOOKS = {'NB': ('nb',), 'MIRROR3': ('so', 'vcc', 'oob'), 'ALL4': SEATS, 'NB+SO': ('nb', 'so'), 'NB+VCC': ('nb', 'vcc'), 'NB+OOB': ('nb', 'oob')}; books = {}
    for nm, act in BOOKS.items():
        for m, lab in ((False, 'plain'), (True, 'drops')):
            ser = {k: v[0] for k, v in book_series(sess, act, m).items()}; books[f'{nm}|{lab}'] = book_rows(ser)
            print(f"6) {nm:8s} {lab:5s} {fmt(books[f'{nm}|{lab}'])}")
    two = {m: book_rows({k: v[0] for k, v in book_series(sess, SEATS, m).items()}, 2.0) for m in (False, True)}
    for m, r in two.items(): print(f"   ALL4 at 2 MNQ a seat ({'drops' if m else 'plain'}) {fmt(r)}")
    # 7: reading rule, mechanically (verdict on the with-drops book; plain printed beside it)
    verdict = {}
    for nm, other in (('SO', 'NB+SO'), ('VCC', 'NB+VCC'), ('OOB', 'NB+OOB'), ('THREE', 'ALL4')):
        for lab in ('drops', 'plain'):
            b, p = books[f'NB|{lab}'], books[f'{other}|{lab}']
            v, nums = reading(dict(measured=b['race_measured'], quarter=b['race_quarter']), dict(measured=p['race_measured'], quarter=p['race_quarter'])); verdict[f'{nm}|{lab}'] = dict(verdict=v, **nums)
            print(f"7) {nm:5s} {lab:5s} {v:18s} " + ' '.join(f'{a}={b_:+.4f}' for a, b_ in nums.items()))
    res = dict(look=look, now=now, counts=cnt, share_same_side=share, seat=seat, corr=cm.tolist(), books=books, two_mnq=dict(plain=two[False], drops=two[True]), reading=verdict)
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    out = pd.DataFrame(dict(day=days, adr=adr_s))
    for k in SEATS:
        out[f'{k}_usd_plain'], out[f'{k}_n_plain'] = plain[k]; out[f'{k}_usd_drops'], out[f'{k}_n_drops'] = drop[k]
    out['nb_legs_dropped'] = [len(S['nb']) - sum(f[0]) for S, f in zip(sess, F4)]; out['oob_dropped'] = [int(bool(S['oob']) and not f[1]) for S, f in zip(sess, F4)]; out['vcc_dropped'] = [int(bool(S['vcc']) and not f[2]) for S, f in zip(sess, F4)]
    out.to_parquet(os.path.join(OUT, 'sessions.parquet'), index=False)


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    # holds-at-bar: NB/OOB leg (e=10, x=20): open at 11 and 20, not at 10 or 21; SO (a=10, x=20): open at 10 and 20, not 9 or 21
    chk('holds NB/OOB: e < b <= x', [holds('nb', 10, 20, b) for b in (10, 11, 20, 21)] == [False, True, True, False])
    chk('holds SO: a <= b <= x', [holds('so', 10, 20, b) for b in (9, 10, 20, 21)] == [False, True, True, False])
    SO = (1, 10, 100, 0.0)                                              # SO long, bars 10..100
    S = dict(nb=[(-1, 50, 60, 1.0), (1, 70, 80, 2.0), (-1, 101, 120, 4.0)], so=SO, oob=None, vcc=None)
    nbk, _, _, _ = keep_flags(S, SEATS)                                  # leg1 opposite while SO holds -> dropped; leg2 same side -> kept; leg3 starts at 101 > 100 -> kept
    chk('NB leg opposite a held SO dropped', nbk[0] is False)
    chk('NB leg same side as SO kept', nbk[1] is True)
    chk('NB leg starting after SO exit kept', nbk[2] is True)
    chk('NB leg starting exactly at SO entry bar, opposite -> dropped (SO is first)', keep_flags(dict(nb=[(-1, 10, 12, 0.0)], so=SO, oob=None, vcc=None), SEATS)[0] == [False])
    ok_o = keep_flags(dict(nb=[], so=SO, oob=(-1, 40, 90, 5.0), vcc=None), SEATS)[1]; ok_s = keep_flags(dict(nb=[], so=SO, oob=(1, 40, 90, 5.0), vcc=None), SEATS)[1]
    chk('OOB trade opposite a held SO dropped, same side kept', ok_o is False and ok_s is True)
    # VCC at bar 380 (long): NB leg short (370, 385] holds -> dropped; NB short leg (300, 380] holds at 380 -> dropped; NB short leg exit 379 -> kept; same side kept
    V = (1, 380, 389, 7.0)
    vk = lambda **kw: keep_flags(dict(nb=kw.get('nb', []), so=kw.get('so'), oob=kw.get('oob'), vcc=V), SEATS)[2]
    chk('VCC dropped vs opposite NB holder (also at exit bar 380)', vk(nb=[(-1, 370, 385, 0.0)]) is False and vk(nb=[(-1, 300, 380, 0.0)]) is False)
    chk('VCC kept vs NB that exited earlier, entered at 380, or is same side', vk(nb=[(-1, 300, 379, 0.0)]) and vk(nb=[(-1, 380, 385, 0.0)]) and vk(nb=[(1, 370, 385, 0.0)]))
    chk('VCC dropped vs opposite OOB; kept vs same side', vk(oob=(-1, 300, 390, 0.0)) is False and vk(oob=(1, 300, 390, 0.0)) is True)
    chk('VCC vs SO: opposite held at 380 dropped, SO ended at 379 kept', vk(so=(-1, 100, 380, 0.0)) is False and vk(so=(-1, 100, 379, 0.0)) is True)
    # VCC holder that was itself dropped by SO does not block: SO long holds 10..100, NB short (50, 500]: dropped by SO; VCC short?? use VCC long vs the dropped NB short -> kept
    chk('a dropped NB leg no longer holds against VCC', keep_flags(dict(nb=[(-1, 50, 385, 0.0)], so=SO, oob=None, vcc=V), SEATS)[2] is True)
    # dollars: 10 pts, adr 500, now 650 -> 10*1.3*2 = 26 - 2*3 trades = 20
    chk('usd conversion with cost times trade count', abs(usd_of(10.0, 500.0, 650.0, 3) - 20.0) < 1e-9)
    # aggregation: legs of 4 and -1 usd with one dropped (-1) -> NB session usd 4 kept legs only; n counts kept
    S2 = dict(nb=[(1, 70, 80, 4.0), (-1, 50, 60, -1.0)], so=SO, oob=None, vcc=None)
    chk('per-session aggregation sums kept legs, drops flagged', seat_usd(S2, SEATS, True)['nb'] == (4.0, 1) and seat_usd(S2, SEATS, False)['nb'] == (3.0, 2))
    x = np.array([10.0, -2.0, 4.0, 0.0])
    chk('quarter keeps 0.25x the mean, no-edge removes it', abs(quarter(x).mean() - 0.25 * x.mean()) < 1e-12 and abs(no_edge(x).mean()) < 1e-12 and np.allclose(no_edge(x), x - x.mean()))
    chk('quarter is applied per seat then summed', abs(sum(quarter(v) for v in (x, 2 * x)).mean() - 0.25 * 3 * x.mean()) < 1e-12)
    base = dict(measured=[.4, .2, .4], quarter=[.1, .1, .8])
    mk = lambda m, q: dict(measured=m, quarter=q)
    chk('reading: supported', reading(base, mk([.5, .25, .25], [.2, .15, .65]))[0] == 'SUPPORTED ON PAPER')
    chk('reading: fails when measured pass does not rise', reading(base, mk([.4, .2, .4], [.2, .1, .7]))[0] == 'NOT SUPPORTED')
    chk('reading: fails when quarter pass does not rise', reading(base, mk([.5, .2, .3], [.1, .1, .8]))[0] == 'NOT SUPPORTED')
    chk('reading: fails when fail rises more than pass (quarter row)', reading(base, mk([.5, .2, .3], [.2, .3, .5]))[0] == 'NOT SUPPORTED')
    chk('reading: fails when fail rises more than pass (measured row)', reading(base, mk([.45, .4, .15], [.2, .1, .7]))[0] == 'NOT SUPPORTED')
    chk('close-rule points = side x last10 x adr', abs(vcc_points(-1, 0.05, 600.0) + 30.0) < 1e-9 and vcc_points(1, -0.1, 500.0) == -50.0)
    xl = np.random.default_rng(3).normal(5.0, 80.0, 400); ser = dict(a=xl, b=2 * xl)   # race needs a long series
    b1 = book_rows(ser); b2 = book_rows(ser, 2.0)
    chk('2 MNQ doubling: mean, sd, worst x2 (costs are inside the dollars)', abs(b2['mean'] - 2 * b1['mean']) < 1e-9 and abs(b2['sd'] - 2 * b1['sd']) < 1e-9 and abs(b2['worst'] - 2 * b1['worst']) < 1e-9)
    c = dict(nb=[(1, 10, 20, 1.0)], so=(1, 15, 30, 1.0), oob=None, vcc=None)
    chk('same-side overlap detected; opposite or disjoint is not', same_side_open(c, SEATS, False) and not same_side_open(dict(c, so=(-1, 15, 30, 1.0)), SEATS, False) and not same_side_open(dict(c, so=(1, 21, 30, 1.0)), SEATS, False))
    print(f'{sum(ok)} of {len(ok)} pass'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
