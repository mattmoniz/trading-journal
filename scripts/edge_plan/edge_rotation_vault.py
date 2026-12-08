"""Register row 383 (family edge_rotation_vault_20261207, two counted tests; plan docs/EDGE_ROTATION_VAULT_PREREG_20261207.md). The user's go 2026-12-07:
"Go ahead, run it, design it, and have sonic run it if you think it's capable".
ROW 381'S TWO FROZEN SWITCHES (a rule's results COME BACK after a better-than-usual day / week), ONE LOOK AT 2010-03-11..2016-09-08 ACROSS THE LIBRARY.
The rule books are rebuilt from bars by edge_rotation_books.build (each builder's own functions; trade-for-trade parity on 2016-2025 first). The switch, the gap and the pooling are
edge_rotation's own functions, unchanged. Counted: the pooled gap at 1 day and 1 week, ONE-SIDED (below zero), block bootstrap (21 days), Holm 0.05 over two; HELD needs both halves
(split 2013-06-01) below zero. No rule's own 2010-2016 average is printed or written to the result.
Stages: selftest | check (2016-2025 only: the rebuilt books must give row 381's six gaps; the look's code runs end to end; writes the hash lock) |
        vault --user-go "<words>" (ONE look, logged before any 2010-2016 bar is loaded) | audit (a trade-by-trade second count of the two counted gaps, no new outcome)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_rotation_vault.py <stage>"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edge_rotation as ER  # noqa: E402

L = ER.L
ROOT = L.V.ROOT
OUT = os.path.join(ER.EP, 'edge_rotation_vault')
FAMILY = CLAIM = 'edge_rotation_vault_20261207'; PREREG = 'docs/EDGE_ROTATION_VAULT_PREREG_20261207.md'; SCRIPT = 'scripts/edge_plan/edge_rotation_vault.py'
CALIB, VAULT, CSPLIT, VSPLIT = (ER.LO, ER.HI), ('2010-03-11', '2016-09-08'), ER.SPLIT, '2013-06-01'
COUNTED, ALPHA, N_BOOT, N_PERM = {'1 day': 1, '1 week': 5}, 0.05, 2000, 200
SEEN = ('BRK:IB_BO', 'BRK:ON_BO')                                   # their 2010-2016 day-after result was already seen (row 352)
JS = ['scripts/edge_plan/r2b_js_events.mjs', 'scripts/lab/va_profile_worker.mjs', 'server/services/developingValueService.js', 'server/services/pocRotationService.js', 'server/services/sweepReversalMerged.js', 'server/services/acdShared.js', 'server/services/swingPivots.js',
      'server/services/majorPivotDefendedBreakDetector.js']
VOLUME_RULES = ('STRONG_OPEN', 'GL2:BRACKET_BO', 'GL2:STOP_SWEEP', 'GL2:VWAP_RECLAIM')   # the builders that read the bars' bid / ask volume (opening_half_hour_vault.table; good_list_r2.events_b = its CELLS_B)
MARK, CHK, RES, BOOKS = (os.path.join(OUT, f) for f in ('look_vault.txt', 'check.json', 'vault_result.json', 'vault_books.parquet'))


# ---------------------------------------------------------------- pure pieces
def family_of(name):
    """Fixed lists (the plan, section 3): go-with-the-move rules; overnight fades and levels; cash fades and levels."""
    if name.startswith(('BRK:', 'GBX:', 'GL1:FLUSH_')) or name in ('STRONG_OPEN', 'AFTERNOON_CARRY', 'GL2:OD5_GO', 'GL2:OD15_GO', 'GL2:BRACKET_BO'):
        return 'with the move'
    return 'overnight fades and levels' if name.endswith('_O') else 'cash fades and levels'


def boot(arr, T, b, seed, n=N_BOOT):
    rng = np.random.default_rng(seed); bs = np.array([ER.gap(*arr, idx=ER.blocks(T, b, rng))[0] for _ in range(n)])
    return bs[np.isfinite(bs)]


def one_sided(arr, days, split, seed, n=N_BOOT):
    """The counted test: the pooled gap, p = the share of block-bootstrap gaps at or above zero (the direction found in row 381 is below zero)."""
    T = len(days); g, nr, n_on, n_off = ER.gap(*arr); bs = boot(arr, T, 21, seed, n); h = np.asarray(days < pd.Timestamp(split))
    return dict(gap_sd_units=round(g, 5), rules=nr, on_trades=n_on, off_trades=n_off, p_one=round(max(float((bs >= 0).mean()), 1.0 / len(bs)), 4), se=round(float(bs.std()), 5),
                ci90=[round(float(np.percentile(bs, 5)), 5), round(float(np.percentile(bs, 95)), 5)], halves=[round(ER.gap(*arr, idx=np.flatnonzero(h))[0], 5), round(ER.gap(*arr, idx=np.flatnonzero(~h))[0], 5)])


def holm2(p):
    """Holm over two, in the input order."""
    a, b = p; lo, hi = min(a, b), max(a, b); adj = {lo: min(1.0, 2 * lo)}; adj[hi] = min(1.0, max(adj[lo], hi))
    return [round(adj[a], 4), round(adj[b], 4)]


def verdict(g, p_holm, halves):
    if not g < 0:
        return 'NOT SHOWN'
    return 'HELD ON 2010-2016' if p_holm <= ALPHA and all(np.isfinite(h) and h < 0 for h in halves) else 'SAME SIDE, NOT CLEAR'


def power(se, effect, alpha):
    """Chance that a one-sided test at `alpha` clears, for a true effect of this size (normal approximation)."""
    from scipy.stats import norm
    return round(float(norm.cdf(abs(effect) / se - norm.ppf(1 - alpha))), 2)


def bars_by_year(B):
    """No outcome: bars a year and the share that carry bid / ask volume (the rules in VOLUME_RULES read it)."""
    y = pd.to_datetime(B.trade_date).dt.year.to_numpy(); has = ((B.askv.fillna(0) + B.bidv.fillna(0)) > 0).to_numpy()
    return {int(k): [int((y == k).sum()), round(float(has[y == k].mean()), 3)] for k in sorted(set(y))}


def file_list():
    """Every repo script loaded so far (after a build: the builders too) plus the node workers the builders call."""
    py = sorted({os.path.relpath(m.__file__, ROOT) for m in list(sys.modules.values()) if getattr(m, '__file__', None) and os.path.abspath(m.__file__).startswith(os.path.join(ROOT, 'scripts') + os.sep)})
    return py + [f for f in JS if os.path.exists(os.path.join(ROOT, f))]


def hash_of(files):
    h = hashlib.sha256()
    for f in files:
        h.update(f.encode()); h.update(open(os.path.join(ROOT, f), 'rb').read())
    return h.hexdigest()


def analyse(lib, window, split, seed0):
    """Everything the look reads, from a library dict. The same function serves the check (2016-2025) and the look (2010-2016)."""
    old = ER.SPLIT; ER.SPLIT = split
    try:
        names, days, Z, N, U, tr = ER.panel(lib); T = len(days); a, b = (pd.Timestamp(x) for x in window); assert days.min() >= a and days.max() <= b, 'a trade outside the window'
        res = {'window': list(window), 'rules': len(names), 'trades': int(N.sum()), 'days': T, 'library_counts': {n: int(len(lib[n])) for n in names}, 'counted': {}, 'described': {}}
        arrs = {k: ER.state_arrays(Z, N, W) for k, W in ER.SCALES.items()}
        for i, (k, W) in enumerate(COUNTED.items()):
            res['counted'][k] = one_sided(arrs[k], days, split, seed0 + i)
        for k, ph in zip(COUNTED, holm2([res['counted'][k]['p_one'] for k in COUNTED])):
            c = res['counted'][k]; c['p_holm'] = ph; c['verdict'] = verdict(c['gap_sd_units'], ph, c['halves'])
        D = res['described']; fam = np.array([family_of(n) for n in names]); keep = np.array([n not in SEEN for n in names]); yrs = np.asarray(days.year); novol = np.array([n not in VOLUME_RULES for n in names])
        D['all six scales, two-sided'] = {'same day': ER.test(ER.same_day(tr, names, T, Z, N), T, 21, days, seed0 + 10)}
        D['all six scales, two-sided'].update({k: ER.test(arrs[k], T, ER.BLOCK[W], days, seed0 + 11 + i) for i, (k, W) in enumerate(ER.SCALES.items())})
        for k, W in COUNTED.items():
            arr = arrs[k]; sub = lambda m: tuple(x[m] for x in arr)   # noqa: E731
            so, no, sf, nf = (x.sum(1) for x in arr); use = (no >= ER.MIN_STATE) & (nf >= ER.MIN_STATE); gr = so[use] / no[use] - sf[use] / nf[use]
            D[k] = {'without the two break books already seen (row 352)': one_sided(sub(keep), days, split, seed0 + 20 + W),
                    'without the rules that read bid / ask volume': one_sided(sub(novol), days, split, seed0 + 40 + W),
                    'by family': {f: dict(zip(('gap_sd_units', 'rules', 'on_trades', 'off_trades'), [round(ER.gap(*sub(fam == f))[0], 5)] + list(ER.gap(*sub(fam == f))[1:]))) for f in sorted(set(fam))},
                    'by year': {int(y): round(ER.gap(*arr, idx=np.flatnonzero(yrs == y))[0], 5) for y in sorted(set(yrs))},
                    'rules below / above zero': [int((gr < 0).sum()), int((gr > 0).sum())],
                    'order of the days shuffled': ER.shuffled(Z, N, W, N_PERM, seed0 + 30 + W),
                    'plain switch on the recent result, dollars a trade': {'with the move': ER.plain_switch(Z[fam == 'with the move'], N[fam == 'with the move'], U[fam == 'with the move'], W),
                                                                           'fades and levels': ER.plain_switch(Z[fam != 'with the move'], N[fam != 'with the move'], U[fam != 'with the move'], W),
                                                                           'whole library': ER.plain_switch(Z, N, U, W)}}
        return res, (names, days, Z, N, U, tr)
    finally:
        ER.SPLIT = old


def show(res):
    print(f"window {res['window'][0]}..{res['window'][1]} | rules {res['rules']} | trades {res['trades']} | days {res['days']}")
    for k in COUNTED:
        c = res['counted'][k]; d = res['described'][k]
        print(f"COUNTED {k}: gap {c['gap_sd_units']:+.5f} (se {c['se']}, 90% {c['ci90']}), one-sided p {c['p_one']}, Holm {c['p_holm']}, halves {c['halves']}, rules {c['rules']}, ON / OFF trades {c['on_trades']} / {c['off_trades']} -> {c['verdict']}")
        print('   without the two seen break books:', json.dumps(d['without the two break books already seen (row 352)'])); print('   without the rules that read bid / ask volume:', json.dumps(d['without the rules that read bid / ask volume']))
        print('   by family:', json.dumps(d['by family'])); print('   by year:', json.dumps(d['by year']))
        print('   rules below / above zero:', d['rules below / above zero'], '| shuffled days:', json.dumps(d['order of the days shuffled'])); print('   dollars:', json.dumps(d['plain switch on the recent result, dollars a trade']))
    for k, v in res['described']['all six scales, two-sided'].items():
        print(f"described {k}: gap {v['gap_sd_units']:+.5f}, two-sided p {v['p_two']}, halves {v['halves']}, rules {v['rules']}")


def second_count(lib):
    """Trade by trade with explicit windows (no cumulative sums): the two counted gaps."""
    names, days, Z, N, U, tr = ER.panel(lib); out = {}
    for k, W in COUNTED.items():
        num = den = 0.0; nr = 0
        for n in names:
            t, z, _, _ = tr[n]; first = t.min(); on, off = [], []
            for d in np.unique(t):
                if d < W or d - first < max(126, 2 * W):
                    continue
                prev = z[t < d]; win = z[(t >= d - W) & (t < d)]
                if len(prev) < ER.MIN_EXP or len(win) < ER.MIN_N[W]:
                    continue
                a, b = win.mean(), prev.mean(); (on if a > b else off if a < b else []).extend(z[t == d])
            if len(on) >= ER.MIN_STATE and len(off) >= ER.MIN_STATE:
                w = len(on) * len(off) / (len(on) + len(off)); num += w * (np.mean(on) - np.mean(off)); den += w; nr += 1
        out[k] = (num / den, nr)
    return out


def _look(tests, window, label, ref, notes):
    lk = L.log_look(dict(family=FAMILY, dataWindow=window, kind='EXPLORE', tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=ref, notes=notes))
    assert lk is not None, 'the look was not logged: nothing is read'
    return lk


# ---------------------------------------------------------------- stages
def check():
    """2016-2025 only. The rebuilt books must give row 381's six gaps; then the look's own code runs end to end on them (cv-111); then the hash lock."""
    import edge_rotation_books as BK
    os.makedirs(OUT, exist_ok=True); assert not os.path.exists(MARK) and not os.path.exists(RES), 'the look has been spent'
    lk = _look(0, f'{CALIB[0]}..{CALIB[1]} NQ 1-min bars (books rebuilt from bars; no 2010-2016 bar)', 'row 383 check: the rebuilt 2016-2025 books give row 381 again and the look code runs end to end (described, no new test)',
               'register row 383 check', {'reads': 'known results of look 1043, recomputed'})
    lib = BK.build('calib'); saved = json.load(open(os.path.join(ER.OUT, 'result.json'))); assert {n: int(len(F)) for n, F in lib.items()} == saved['library'], 'the rebuilt library differs from row 381 in rules or counts'
    res, (names, days, Z, N, U, tr) = analyse(lib, CALIB, CSPLIT, 383_000); T = len(days); ok = True
    six = {'same day': ER.gap(*ER.same_day(tr, names, T, Z, N))[0]}; six.update({k: ER.gap(*ER.state_arrays(Z, N, W))[0] for k, W in ER.SCALES.items()})
    for k, g in six.items():
        same = abs(g - saved['counted'][k]['gap_sd_units']) < 2e-5; ok &= same; print(f"{k}: rebuilt {g:+.5f} | row 381 {saved['counted'][k]['gap_sd_units']:+.5f} | {'equal' if same else 'DIFFERENT'}")
    assert ok, 'the rebuilt books do not reproduce row 381'
    sec = second_count(lib); assert all(abs(sec[k][0] - res['counted'][k]['gap_sd_units']) < 2e-5 and sec[k][1] == res['counted'][k]['rules'] for k in COUNTED), 'second count differs'
    fams = {}
    for n in names:
        fams.setdefault(family_of(n), []).append(n)
    show(res); print('families:', {f: len(v) for f, v in fams.items()})
    se = {k: res['counted'][k]['se'] * np.sqrt(T / 1640.0) for k in COUNTED}; eff = {k: saved['counted'][k]['gap_sd_units'] for k in COUNTED}
    pw = {k: {'se_expected': round(float(se[k]), 5), 'as large as 2016-2025': power(se[k], eff[k], 0.025), 'half': power(se[k], eff[k] / 2, 0.025), 'a seventh': power(se[k], eff[k] / 7, 0.025)} for k in COUNTED}
    print('power on about 1,640 days (one-sided 0.025, the first Holm step):', json.dumps(pw))
    files = file_list(); json.dump(dict(look=lk, files=files, hash=hash_of(files), six_gaps={k: round(float(v), 5) for k, v in six.items()}, calib=res, families=fams, power=pw), open(CHK, 'w'), indent=1, default=str)
    print(f'check passed (look {lk}); {len(files)} files hashed')


def vault(user_go):
    assert user_go and len(user_go.strip()) >= 5, "the user's own words are required"; assert os.path.exists(CHK), 'run the check first'; assert not os.path.exists(RES), 'already run: ONE look'
    import edge_rotation_books as BK
    C = json.load(open(CHK)); assert hash_of(C['files']) == C['hash'], 'a file changed after the check: run the check again'
    if not os.path.exists(MARK):
        lk = _look(2, f'VAULT {VAULT[0]}..{VAULT[1]} NQ 1-min bars (full-history stitched series), the library rebuilt from bars',
                   "row 383: row 381's two frozen switches (a rule's results come back after a better-than-usual day / week) on 2010-2016 across the library; one-sided, Holm 0.05 over two; ONE look",
                   'register row 383 vault look', {'user_go': user_go, 'check_look': C['look'], 'hash': C['hash']})
        open(MARK, 'w').write(str(lk))
    lk = open(MARK).read().strip(); print('look', lk, flush=True)
    res_bars = bars_by_year(BK._frame('vault')); print('bars by year [count, share carrying bid / ask volume]:', json.dumps(res_bars), flush=True)
    lib = BK.build('vault'); assert lib, 'no book was built'
    pd.concat([F.assign(rule=n) for n, F in lib.items()], ignore_index=True).to_parquet(BOOKS)                              # kept for the second count only; not to be opened for another question without a new go
    res, _ = analyse(lib, VAULT, VSPLIT, 383_100); res['look'] = lk; res['user_go'] = user_go; res['hash'] = C['hash']; res['bars_by_year'] = res_bars
    res['rules_of_row_381_not_here'] = sorted(set(C['calib']['library_counts']) - set(res['library_counts'])); res['calib_counted'] = C['calib']['counted']
    json.dump(res, open(RES, 'w'), indent=1, default=str); show(res); print('rules of row 381 with fewer than 300 trades here (or not buildable):', res['rules_of_row_381_not_here'])
    for k in COUNTED:
        print(f"{k}: 2016-2025 {C['calib']['counted'][k]['gap_sd_units']:+.5f} -> 2010-2016 {res['counted'][k]['gap_sd_units']:+.5f}: {res['counted'][k]['verdict']}")


def audit():
    R = json.load(open(RES)); B = pd.read_parquet(BOOKS); lib = {n: F.drop(columns='rule').reset_index(drop=True) for n, F in B.groupby('rule', sort=False)}; sec = second_count(lib)
    for k in COUNTED:
        g, nr = sec[k]; print(f"{k}: second count {g:+.5f} on {nr} rules | saved {R['counted'][k]['gap_sd_units']:+.5f} on {R['counted'][k]['rules']}"); assert abs(g - R['counted'][k]['gap_sd_units']) < 2e-5 and nr == R['counted'][k]['rules'], k
    print('audit: the two counted gaps equal the saved gaps')


def selftest():
    rng = np.random.default_rng(383); T = 1400; days = pd.bdate_range('2010-03-11', periods=T)
    alt = (np.where(np.arange(T) % 2 == 0, 1.0, -1.0) + rng.normal(0, 0.5, (8, T))); arr = ER.state_arrays(alt, np.ones_like(alt), 1); r = one_sided(arr, days, VSPLIT, 1, n=300)
    assert r['gap_sd_units'] < -1 and r['p_one'] <= 0.01 and all(h < 0 for h in r['halves'])                                                              # 1 a planted day-to-day flip-flop reads below zero, clearly
    flat = rng.normal(0, 1, (8, T)); ps = [one_sided(ER.state_arrays(rng.normal(0, 1, (8, T)), np.ones((8, T)), 1), days, VSPLIT, s, n=200)['p_one'] for s in range(30)]
    assert 0.25 < np.mean(ps) < 0.75 and np.mean(np.array(ps) <= 0.05) <= 0.2                                                                             # 2 no memory: the one-sided p is spread out, rarely small
    trend = np.cumsum(rng.normal(0, 0.05, (8, T)), 1) + flat; r3 = one_sided(ER.state_arrays(trend, np.ones_like(trend), 1), days, VSPLIT, 3, n=200); assert verdict(r3['gap_sd_units'], 1.0, r3['halves']) != 'HELD ON 2010-2016'   # 3 a carry-on never reads HELD
    assert holm2([0.01, 0.04]) == [0.02, 0.04] and holm2([0.04, 0.01]) == [0.04, 0.02] and holm2([0.03, 0.03]) == [0.06, 0.06] and holm2([0.6, 0.7]) == [1.0, 1.0]   # 4 Holm over two
    assert verdict(-0.03, 0.02, [-0.01, -0.04]) == 'HELD ON 2010-2016' and verdict(-0.03, 0.02, [0.01, -0.04]) == 'SAME SIDE, NOT CLEAR' and verdict(-0.03, 0.2, [-0.01, -0.04]) == 'SAME SIDE, NOT CLEAR' and verdict(0.01, 0.9, [0.0, 0.02]) == 'NOT SHOWN'   # 5 the frozen words
    names = list(json.load(open(os.path.join(ER.OUT, 'result.json')))['library']); f = [family_of(n) for n in names]
    assert len(names) == 56 and f.count('with the move') == 17 and f.count('overnight fades and levels') == 13 and f.count('cash fades and levels') == 26        # 6 the three fixed family lists split the 56 rules 17 / 13 / 26
    assert power(0.009, -0.0488, 0.025) >= 0.99 and 0.6 < power(0.009, -0.0244, 0.025) < 0.9 and power(0.009, -0.007, 0.025) < 0.2                        # 7 the power line
    try:
        vault(''); raise RuntimeError('the look ran without the user\'s words')
    except AssertionError:
        pass                                                                                                                                              # 8 no look without the user's words
    print('selftest: 8 cases pass')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'check', 'vault', 'audit']); ap.add_argument('--user-go', default=''); a = ap.parse_args()
    {'selftest': selftest, 'check': check, 'audit': audit}[a.stage]() if a.stage != 'vault' else vault(a.user_go)
