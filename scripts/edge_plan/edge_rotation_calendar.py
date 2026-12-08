"""Register row 382 (family edge_rotation_calendar_20261207, three counted tests; plan docs/EDGE_ROTATION_CALENDAR_PREREG_20261207.md). The user 2026-12-07, after row 381:
"Times of day at times of year". DO A RULE'S RESULTS DEPEND ON THE TIME OF DAY, THE TIME OF YEAR, OR THE TIME OF DAY AT A TIME OF YEAR, IN A WAY ITS OWN PAST SHOWS BEFOREHAND?
Row 381's library unchanged (56 saved per-trade books, NQ 2016-10..2025-05; no bar is loaded, no rule is re-run).
  result  z = a trade's gross move per ADR20 divided by its rule's own standard deviation
  blocks  the New York clock of the entry: 18:00-01:59 | 02:00-09:29 | 09:30-11:29 | 11:30-13:29 | 13:30-17:59
  TD   time of day: a block is ON for a day when the rule's mean in that block over every day before is above the rule's own mean over everything before; OFF when below
  TY   time of year: a calendar month is ON for a year when the rule's mean in that month over every EARLIER calendar year is above its mean over all its trades in earlier years
  TDY  time of day at time of year: a block-and-quarter is ON for a year when the rule's mean there over every earlier year is above its mean in that SAME BLOCK over earlier years
  gap  per rule, mean z of ON trades minus OFF trades; pooled with weight n_on n_off / (n_on + n_off); TWO-SIDED, block bootstrap over time (63 trading days), Holm 0.10 over three
Stages: selftest | run (logs ONE look first, hr-023) | audit (a trade-by-trade second method, no new outcome)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_rotation_calendar.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edge_rotation as ER  # noqa: E402

L = ER.L
OUT = os.path.join(ER.EP, 'edge_rotation_calendar')
FAMILY = CLAIM = 'edge_rotation_calendar_20261207'; PREREG = 'docs/EDGE_ROTATION_CALENDAR_PREREG_20261207.md'
NB_, BLOCK_NAMES = 5, ['18:00-01:59', '02:00-09:29', '09:30-11:29', '11:30-13:29', '13:30-17:59']
TD_SLOT, TD_ELIG, HIST, RULE_MIN = 30, 100, 126, ER.MIN_EXP          # TD: earlier trades in the block; two blocks of at least 100 trades to enter; days of history; earlier trades in the rule
YR_MIN, YR_SLOT = 2, 15                                              # TY / TDY: earlier calendar years holding the slot; earlier trades in the slot
BLOCK_DAYS, N_PERM = 63, 200
TESTS = ('TD', 'TY', 'TDY')


# ---------------------------------------------------------------- pure pieces
def block_of(e_ns):
    """Entry time (ns, UTC) -> block 0..4 by the New York clock."""
    et = pd.to_datetime(np.asarray(e_ns, np.int64), utc=True).tz_convert('America/New_York'); m = np.asarray(et.hour * 60 + et.minute)
    return np.select([(m >= 1080) | (m < 120), m < 570, m < 690, m < 810], [0, 1, 2, 3], default=4)


def panel(lib):
    """names, days, ZB / NB / UB (rule x block x day): sums of z, counts, dollars on one MNQ today after 3 dollars; and the trades for the second method."""
    days = pd.DatetimeIndex(sorted(set().union(*[set(F.trade_date) for F in lib.values()]))); ix = {d: i for i, d in enumerate(days)}; names = list(lib); R, T = len(names), len(days)
    ZB, NB, UB = (np.zeros((R, NB_, T)) for _ in range(3)); tr = {}
    for r, n in enumerate(names):
        F = lib[n]; sd = F.x.std(ddof=1); t = F.trade_date.map(ix).to_numpy(); z = (F.x / sd).to_numpy(); b = block_of(F.e.to_numpy())
        np.add.at(ZB[r], (b, t), z); np.add.at(NB[r], (b, t), 1.0); np.add.at(UB[r], (b, t), (F.x * F.mult - 3.0).to_numpy()); tr[n] = (t, z, b)
    return names, days, ZB, NB, UB, tr


def _excl(a, axis):
    """Cumulative sum over `axis`, EXCLUDING the current position (what was known before it)."""
    c = np.cumsum(a, axis); return c - a


def td_masks(ZB, NB):
    """Rule x block x day, causal: the block's mean over every day before against the rule's own mean over everything before."""
    R, _, T = ZB.shape; cZB, cNB = _excl(ZB, 2), _excl(NB, 2); cZ, cN = cZB.sum(1), cNB.sum(1); N = NB.sum(1); t = np.arange(T)
    first = np.where((N > 0).any(1), (N > 0).argmax(1), T); hist = (t[None, :] - first[:, None]) >= HIST; elig = (NB.sum(2) >= TD_ELIG).sum(1) >= 2
    with np.errstate(invalid='ignore', divide='ignore'):
        tm, em = cZB / cNB, (cZ / cN)[:, None, :]
    ok = (cNB >= TD_SLOT) & (cN >= RULE_MIN)[:, None, :] & hist[:, None, :] & elig[:, None, None]
    return ok & (tm > em), ok & (tm < em)


def _years(days):
    y = np.asarray(days.year); return y - y.min(), int(y.max() - y.min() + 1)


def ty_masks(ZB, NB, days, slot=None, nslot=12):
    """Rule x 1 x day: the calendar month's mean over EARLIER calendar years against the rule's mean over all its trades in earlier years."""
    Z, N = ZB.sum(1), NB.sum(1); R, T = Z.shape; yr, Y = _years(days); s = (np.asarray(days.month) - 1) if slot is None else np.asarray(slot)
    S, C = np.zeros((R, Y, nslot)), np.zeros((R, Y, nslot))
    for r in range(R):
        np.add.at(S[r], (yr, s), Z[r]); np.add.at(C[r], (yr, s), N[r])
    PS, PC, PY = _excl(S, 1), _excl(C, 1), _excl((C > 0).astype(float), 1); RS, RC = _excl(S.sum(2), 1), _excl(C.sum(2), 1)
    with np.errstate(invalid='ignore', divide='ignore'):
        sm, rm = PS / PC, (RS / RC)[:, :, None]
    ok = (PY >= YR_MIN) & (PC >= YR_SLOT) & (RC >= RULE_MIN)[:, :, None]; on, off = ok & (sm > rm), ok & (sm < rm)
    return on[:, yr, s][:, None, :], off[:, yr, s][:, None, :]


def tdy_masks(ZB, NB, days, slot=None, nslot=4):
    """Rule x block x day: the block-and-quarter's mean over earlier calendar years against the rule's mean in that SAME BLOCK over earlier years (every quarter)."""
    R, B, T = ZB.shape; yr, Y = _years(days); q = (np.asarray(days.quarter) - 1) if slot is None else np.asarray(slot)
    S, C = np.zeros((R, B, Y, nslot)), np.zeros((R, B, Y, nslot))
    for r in range(R):
        for b in range(B):
            np.add.at(S[r, b], (yr, q), ZB[r, b]); np.add.at(C[r, b], (yr, q), NB[r, b])
    PS, PC, PY = _excl(S, 2), _excl(C, 2), _excl((C > 0).astype(float), 2); BS, BC = _excl(S.sum(3), 2), _excl(C.sum(3), 2)
    with np.errstate(invalid='ignore', divide='ignore'):
        sm, rm = PS / PC, (BS / BC)[..., None]
    ok = (PY >= YR_MIN) & (PC >= YR_SLOT) & (BC >= RULE_MIN)[..., None]; on, off = ok & (sm > rm), ok & (sm < rm)
    return on[:, :, yr, q], off[:, :, yr, q]


def arrays(ZB, NB, masks):
    on, off = masks
    return (ZB * on).sum(1), (NB * on).sum(1), (ZB * off).sum(1), (NB * off).sum(1)


def all_masks(ZB, NB, days):
    return {'TD': td_masks(ZB, NB), 'TY': ty_masks(ZB, NB, days), 'TDY': tdy_masks(ZB, NB, days)}


def dollars(UB, NB, masks):
    on, off = masks; both = on | off; f = lambda m: round(float((UB * m).sum() / max((NB * m).sum(), 1)), 2)   # noqa: E731
    return dict(on_usd=f(on), on_trades=int((NB * on).sum()), off_usd=f(off), off_trades=int((NB * off).sum()), scored_usd=f(both))


def by_rule(arr):
    so, no, sf, nf = (a.sum(1) for a in arr); use = (no >= ER.MIN_STATE) & (nf >= ER.MIN_STATE); g = so[use] / no[use] - sf[use] / nf[use]
    return dict(rules=int(use.sum()), above_zero=int((g > 0).sum()), below_zero=int((g < 0).sum()))


def null_gaps(ZB, NB, days, n, seed):
    """What no calendar structure gives, with the machinery unchanged: TD with each day's blocks relabelled at random; TY / TDY with each year's months / quarters relabelled at random."""
    rng = np.random.default_rng(seed); T = ZB.shape[2]; yr, Y = _years(days); mo, qu = np.asarray(days.month) - 1, np.asarray(days.quarter) - 1; out = {k: [] for k in TESTS}
    for _ in range(n):
        p = rng.permuted(np.tile(np.arange(NB_), (T, 1)), axis=1).T[None, :, :]; Zp, Np = np.take_along_axis(ZB, p, 1), np.take_along_axis(NB, p, 1)
        out['TD'].append(ER.gap(*arrays(Zp, Np, td_masks(Zp, Np)))[0])
        pm = np.array([rng.permutation(12) for _ in range(Y)]); pq = np.array([rng.permutation(4) for _ in range(Y)])
        out['TY'].append(ER.gap(*arrays(ZB, NB, ty_masks(ZB, NB, days, slot=pm[yr, mo])))[0]); out['TDY'].append(ER.gap(*arrays(ZB, NB, tdy_masks(ZB, NB, days, slot=pq[yr, qu])))[0])
    res = {}
    for k, v in out.items():
        v = np.array(v); v = v[np.isfinite(v)]; res[k] = dict(mean=round(float(v.mean()), 5), sd=round(float(v.std()), 5))
    return res


# ---------------------------------------------------------------- stages
def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=FAMILY, dataWindow=f'{ER.LO}..{ER.HI} NQ, saved per-trade books only (no bar loaded)', kind='EXPLORE', tests=3, script='scripts/edge_plan/edge_rotation_calendar.py', prereg=PREREG, claimSlug=CLAIM,
                             label="row 382: do a rule's results depend on the time of day, the time of year, or the time of day at a time of year, as its own past shows beforehand (the user's idea); two-sided, Holm 0.10 over three",
                             ref='register row 382', notes={'reads': 'the saved books of row 381'}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(mk, 'w').write(str(lk))
    lib = ER.library(); names, days, ZB, NB, UB, tr = panel(lib); T = len(days); M = all_masks(ZB, NB, days)
    print('look', open(mk).read().strip(), '| rules', len(names), '| trades', int(NB.sum()), '| days', T, '| trades by block', dict(zip(BLOCK_NAMES, NB.sum((0, 2)).astype(int).tolist())), flush=True)
    res = {'counted': {}, 'described': {}, 'trades_by_block': dict(zip(BLOCK_NAMES, NB.sum((0, 2)).astype(int).tolist())), 'rules_in_two_blocks': int(((NB.sum(2) >= TD_ELIG).sum(1) >= 2).sum())}
    for i, k in enumerate(TESTS):
        arr = arrays(ZB, NB, M[k]); res['counted'][k] = ER.test(arr, T, BLOCK_DAYS, days, 382 + i); res['described'][k] = dict(dollars=dollars(UB, NB, M[k]), by_rule=by_rule(arr))
    order = sorted(TESTS, key=lambda k: res['counted'][k]['p_two']); runp = 0.0
    for i, k in enumerate(order):
        runp = max(runp, min(1.0, (len(TESTS) - i) * res['counted'][k]['p_two'])); res['counted'][k]['p_holm'] = round(runp, 4)
    for k, c in res['counted'].items():
        c['verdict'] = ER.verdict(c['gap_sd_units'], c['p_two'], c['p_holm'], c['halves']); c['direction'] = 'its past shows it' if c['gap_sd_units'] > 0 else 'the opposite of its past'
    qs = np.asarray(days.quarter) - 1; res['described']['TY by quarter'] = ER.test(arrays(ZB, NB, ty_masks(ZB, NB, days, slot=qs, nslot=4)), T, BLOCK_DAYS, days, 390)
    res['described']['no_calendar_structure'] = null_gaps(ZB, NB, days, N_PERM, 391); res['look'] = open(mk).read().strip()
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for k in TESTS:
        print(k, json.dumps(res['counted'][k])); print('   ', json.dumps(res['described'][k]))
    print('TY by quarter (described)', json.dumps(res['described']['TY by quarter'])); print('no calendar structure', json.dumps(res['described']['no_calendar_structure']))


def _second(tr, names, days):
    """Trade by trade with explicit sets (no cumulative sums): the three pooled gaps."""
    yr_of, mo_of, q_of = np.asarray(days.year), np.asarray(days.month), np.asarray(days.quarter); out = {}
    for k in TESTS:
        num = den = 0.0; nr = 0
        for n in names:
            t, z, b = tr[n]; y, m, q = yr_of[t], mo_of[t], q_of[t]; first = t.min(); on, off = [], []
            if k == 'TD':
                if sum((b == j).sum() >= TD_ELIG for j in range(NB_)) < 2:
                    continue
                for d in np.unique(t):
                    prev = t < d
                    if d - first < HIST or prev.sum() < RULE_MIN:
                        continue
                    ref = z[prev].mean()
                    for j in np.unique(b[t == d]):
                        h = prev & (b == j)
                        if h.sum() >= TD_SLOT:
                            a = z[h].mean(); (on if a > ref else off if a < ref else []).extend(z[(t == d) & (b == j)])
            else:
                slot = m if k == 'TY' else q
                for (yy, ss, jj) in sorted(set(zip(y, slot, b if k == 'TDY' else np.zeros_like(b)))):
                    cell = (y == yy) & (slot == ss) & ((b == jj) if k == 'TDY' else True); h = (y < yy) & (slot == ss) & ((b == jj) if k == 'TDY' else True)
                    refm = (y < yy) & ((b == jj) if k == 'TDY' else True)
                    if len(np.unique(y[h])) < YR_MIN or h.sum() < YR_SLOT or refm.sum() < RULE_MIN:
                        continue
                    a, ref = z[h].mean(), z[refm].mean(); (on if a > ref else off if a < ref else []).extend(z[cell])
            if len(on) >= ER.MIN_STATE and len(off) >= ER.MIN_STATE:
                w = len(on) * len(off) / (len(on) + len(off)); num += w * (np.mean(on) - np.mean(off)); den += w; nr += 1
        out[k] = (num / den if den else float('nan'), nr)
    return out


def audit():
    lib = ER.library(); names, days, ZB, NB, UB, tr = panel(lib); saved = json.load(open(os.path.join(OUT, 'result.json')))['counted']; sec = _second(tr, names, days)
    for k in TESTS:
        g, nr = sec[k]; print(f'{k}: second method {g:+.5f} on {nr} rules | saved {saved[k]["gap_sd_units"]:+.5f} on {saved[k]["rules"]}'); assert abs(g - saved[k]['gap_sd_units']) < 2e-5 and nr == saved[k]['rules'], k
    print('audit: the three gaps equal the saved gaps')


def _synth(rng, eff, n_rules=6):
    """Business days 2016-10..2025-05, one trade a day in each of blocks 2 and 4. eff(block, month, quarter) -> the planted mean."""
    days = pd.bdate_range('2016-10-07', '2025-05-16'); T = len(days); ZB, NB = np.zeros((n_rules, NB_, T)), np.zeros((n_rules, NB_, T)); mo, qu = np.asarray(days.month), np.asarray(days.quarter)
    for b in (2, 4):
        NB[:, b, :] = 1.0; ZB[:, b, :] = rng.normal(0, 1, (n_rules, T)) + np.array([eff(b, m, q) for m, q in zip(mo, qu)])[None, :]
    return days, ZB, NB


def selftest():
    rng = np.random.default_rng(382)
    def gaps(days, ZB, NB):                                                                                                # noqa: E306
        M = all_masks(ZB, NB, days); return {k: ER.gap(*arrays(ZB, NB, M[k]))[0] for k in TESTS}
    g0 = [gaps(*_synth(rng, lambda b, m, q: 0.0)) for _ in range(12)]; assert all(abs(np.mean([g[k] for g in g0])) < 0.03 for k in TESTS)                    # 1 no structure: every gap about zero on average
    g = gaps(*_synth(rng, lambda b, m, q: 0.5 if b == 2 else -0.5)); assert g['TD'] > 0.8 and abs(g['TY']) < 0.1 and abs(g['TDY']) < 0.1                    # 2 a time-of-day effect is seen by TD only
    g = gaps(*_synth(rng, lambda b, m, q: 0.5 if m <= 6 else -0.5)); assert g['TY'] > 0.8 and abs(g['TD']) < 0.1                                            # 3 a time-of-year effect is seen by TY (TDY sees it too: the season inside a block)
    g = gaps(*_synth(rng, lambda b, m, q: (0.5 if q in (1, 3) else -0.5) * (1 if b == 2 else -1))); assert g['TDY'] > 0.8 and abs(g['TD']) < 0.1 and abs(g['TY']) < 0.1   # 4 a time of day AT a time of year: TDY only
    days, ZB, NB = _synth(rng, lambda b, m, q: 0.0); M = all_masks(ZB, NB, days); Z2 = ZB.copy(); y21 = np.asarray(days.year) == 2021; Z2[:, :, y21] += 9.0; M2 = all_masks(Z2, NB, days)
    for k in ('TY', 'TDY'):
        assert all((a[..., y21] == c[..., y21]).all() and (a[..., np.asarray(days.year) < 2021] == c[..., np.asarray(days.year) < 2021]).all() for a, c in zip(M[k], M2[k]))    # 5 causal: a year's own results never enter its own labels
        assert not M[k][0][..., np.asarray(days.year) <= 2017].any()                                                      #   and nothing is labelled before two earlier years exist
    Z3 = ZB.copy(); Z3[:, :, 1500] += 50.0; a, c = td_masks(ZB, NB), td_masks(Z3, NB); assert (a[0][..., :1501] == c[0][..., :1501]).all() and not a[0][..., :HIST].any()   # 6 causal: a day's own result never enters its own TD label
    N1 = np.zeros_like(NB); N1[:, 2, :] = 1.0; Z1 = ZB * N1; assert not td_masks(Z1, N1)[0].any() and not td_masks(Z1, N1)[1].any()                         # 7 a rule living in one block says nothing about time of day
    def ns(s):                                                                                                             # noqa: E306
        return pd.Timestamp(s, tz='America/New_York').tz_convert('UTC').tz_localize(None).value
    want = {'2020-01-15 18:00': 0, '2020-01-15 01:59': 0, '2020-07-15 02:00': 1, '2020-07-15 09:29': 1, '2020-01-15 09:30': 2, '2020-07-15 11:29': 2, '2020-01-15 11:30': 3, '2020-07-15 13:29': 3, '2020-01-15 13:30': 4, '2020-07-15 16:30': 4}
    assert block_of([ns(k) for k in want]).tolist() == list(want.values())                                                # 8 the New York clock, winter and summer
    lib = {'r': pd.DataFrame({'trade_date': pd.to_datetime(['2020-01-15'] * 3 + ['2020-01-16']), 'e': [ns('2020-01-15 10:00'), ns('2020-01-15 14:00'), ns('2020-01-14 19:00'), ns('2020-01-16 10:00')], 'x': [1.0, -1.0, 2.0, 0.5], 'mult': 100.0})}
    names, d2, ZB2, NB2, UB2, tr2 = panel(lib); assert NB2[0, :, 0].tolist() == [1, 0, 1, 0, 1] and NB2[0, 2, 1] == 1 and abs(UB2[0, 2, 0] - 97.0) < 1e-9   # 9 the panel puts each trade in its block and day
    print('selftest: 9 cases pass')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run, 'audit': audit}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
