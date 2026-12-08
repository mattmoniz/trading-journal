"""The 56 saved rule books of edge_rotation.library(), REBUILT FROM ONE-MINUTE BARS by the builders' own functions (nothing re-implemented), so the same books can be made
for another window (the 2010-2016 vault) with the same code. Look 1044 (the parity check of the rebuild on the saved window; no new outcome is read).
  build(stage)      stage 'calib' (2016-09-09..2025-05-16 bars, library window 2016-10-07..2025-05-16) | 'vault' (2010-03-11..2016-09-08; refuses unless
                    scratch/edge_plan/edge_rotation_vault/look_vault.txt exists; this file never creates it)
  raw_frames(stage) bars -> the raw per-family frames, keyed like the saved files (family dir / file stem), NQ only, one family at a time
  library_from(raw) raw frames -> rule -> DataFrame(trade_date, e, end, x, mult); mirrors edge_rotation.library()'s `add` (that one is nested, so it cannot be imported)
Stages: selftest (no bars) | check (rebuilds the calib books from bars, compares all rules with the saved ones, writes check_books.json)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_rotation_books.py check"""
import contextlib
import gc
import glob
import hashlib
import json
import os
import resource
import shutil
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import afternoon_carry_vault as AC  # noqa: E402
import break_more_trades as BMT  # noqa: E402
import edge_rotation as ER  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import good_list as G  # noqa: E402
import good_list_r2 as R2  # noqa: E402
import good_list_r2b as R2B  # noqa: E402
import good_list_r2b_mpdb_audit as AUD  # noqa: E402
import older_years_checks as OYC  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402

ROOT = V.ROOT
EP = os.path.join(ROOT, 'scratch', 'edge_plan')
OUT = os.path.join(EP, 'edge_rotation_vault')
MARKER = os.path.join(OUT, 'look_vault.txt')
LOOK = 1044
TOL = 1e-9
STAGES = ('calib', 'vault')
MIN_RULE_N = {'calib': 300, 'vault': 300}                        # row 381's floor, and the same floor on the older years (docs/EDGE_ROTATION_VAULT_PREREG_20261207.md section 2)


def window(stage):
    """(first, last trade date kept, minimum trades per rule). calib = edge_rotation's own window; vault = the stage's own window, no calib filter."""
    if stage == 'calib':
        return ER.LO, ER.HI, MIN_RULE_N[stage]
    a, b = V.WINDOWS[stage]
    return a, b, MIN_RULE_N[stage]


def gate(stage):
    if stage not in STAGES:
        raise SystemExit(f'refused: unknown stage {stage!r}')
    if stage == 'vault' and not os.path.exists(MARKER):
        raise SystemExit(f'refused: the vault stage needs {MARKER} (not created by this file)')


# ---------------------------------------------------------------- raw frames (bars -> the builders' own outputs)
def _frame(stage):
    return V.frame('NQ', stage)


def _rides(B, E, cells, k, hz, prefix, raw):
    for c in cells:
        raw[f'{prefix}/rides_{c}'] = V.rides(B, E[E.cell == c].sort_values('ns').reset_index(drop=True), 0, k, hz)    # good_list_r2.screen's own call


@contextlib.contextmanager
def _scratch_out(stage):
    """good_list_r2b writes its node-worker files under its module-level OUT (existing saved files live there): point it at a scratch dir of ours for the call."""
    tmp = os.path.join(OUT, f'tmp_{stage}'); os.makedirs(tmp, exist_ok=True); old = R2B.OUT; R2B.OUT = tmp
    try:
        yield
    finally:
        R2B.OUT = old
        shutil.rmtree(tmp, ignore_errors=True)


def fam_gl1(stage, raw):
    B = _frame(stage); raw['good_list/calib_NQ'] = V.rides(B, G.events(B), 0, G.K, G.HORIZON)          # good_list.evaluate: events(B), then OV.rides(B, E, 0, K, HORIZON)
    del B; gc.collect()


def fam_gl2(stage, raw):
    B = _frame(stage)
    _rides(B, R2.events(B), R2.CELLS_A, R2.K, R2.HZ, 'good_list_r2', raw)                              # screenA
    _rides(B, R2.events_b(B), R2.CELLS_B, R2.K, R2.HZ, 'good_list_r2', raw)                            # screenB
    _rides(B, R2.events_c(B), R2.CELLS_C, R2.K, R2.HZ, 'good_list_r2', raw)                            # screenC
    del B; gc.collect()


def fam_gl2b(stage, raw):
    B = _frame(stage)
    with _scratch_out(stage):
        E = pd.concat([R2B.poc_events(B), R2B.fsr_events(B)], ignore_index=True)                       # screen_a
        _rides(B, E, R2B.CELLS_A, R2.K, R2.HZ, 'good_list_r2b', raw)
        M0 = R2B.mpdb_events(B, clean=True)                                                            # the corrected path (good_list_r2b_mpdb_audit.corrected)
    sm, Ss = G.sessions(B); D = (B.ns.to_numpy(), *(B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')), B.contract.to_numpy(), B.trade_date.to_numpy(), sm)   # AUD.frame()'s D (its own hardcodes 'calib')
    E = pd.concat([AUD.one_open(D, M0).assign(cell='MPDB_C'), R2B.fa_events(B, 660, '_11')], ignore_index=True)
    _rides(B, E, ('MPDB_C', 'FA_GLINE_11', 'FA_PWH_11', 'FA_PWL_11'), R2.K, R2.HZ, 'good_list_r2b', raw)
    del B, D; gc.collect()


def fam_brk(stage, raw):
    B = _frame(stage); _, Z, _, _, _ = OYC.book(B); ev, _ = BMT.all_events(B, Z)                      # break_more_trades.run, NQ
    raw['break_more_trades/trades_NQ_BASE_with'] = Z
    for k, e in ev.items():
        raw[f'break_more_trades/trades_NQ_{k}_with'] = GBR.trades(B, e, OYC.F, True)
    del B; gc.collect()


def fam_gbx(stage, raw):
    B = _frame(stage); E, _ = GBR.events(B)                                                            # globex_break_run.describe + screen (tag() only adds rank columns, unused here)
    for cell in GBR.RANGES:
        raw[f'globex_break_run/trades_NQ_{cell}_with'] = GBR.trades(B, E[E.cell == cell])
    del B; gc.collect()


def fam_strong_open(stage, raw):
    B = _frame(stage); raw['opening_half_hour_vault/calib_NQ_IN_BEFORE'] = V.rule_events(B, V.RULES['IN_BEFORE'])     # opening_half_hour_prop.sequences
    del B; gc.collect()


def fam_afternoon(stage, raw):
    B, T = AC.load(stage); raw['afternoon_carry/calib_days'] = AC.table(B, T)                          # afternoon_carry_vault.check / vault: load(win), table(B, T)
    del B, T; gc.collect()


FAMILIES = (fam_gl1, fam_gl2, fam_gl2b, fam_brk, fam_gbx, fam_strong_open, fam_afternoon)


def raw_frames(stage):
    gate(stage); raw = {}
    for fam in FAMILIES:
        t = time.time(); fam(stage, raw); print(f'  {fam.__name__}: {time.time() - t:.0f}s', flush=True)
    return raw


# ---------------------------------------------------------------- raw frames -> the library (mirrors edge_rotation.library)
def library_from(raw, lo=ER.LO, hi=ER.HI, min_n=300):
    """Same construction as edge_rotation.library() (names, columns, filters, sort order), reading the frames in `raw` where it reads the saved parquet files."""
    out = {}

    def add(name, D, e, end=None, x=None, mult=2 * ER.ADR_FULL_NOW):
        e = np.asarray(e, np.int64); F = pd.DataFrame({'trade_date': pd.to_datetime(D.trade_date).to_numpy(), 'e': e, 'end': (e + ER.MIN120) if end is None else np.asarray(end, np.int64),
                                                       'x': (D.gross / D.adr).to_numpy(float) if x is None else np.asarray(x, float), 'mult': mult})
        F = F[np.isfinite(F.x) & (F.trade_date >= pd.Timestamp(lo)) & (F.trade_date <= pd.Timestamp(hi))].sort_values(['trade_date', 'e'], kind='stable').reset_index(drop=True)
        assert name not in out
        if len(F) >= min_n:
            out[name] = F
    under = lambda d: [raw[k] for k in sorted(k for k in raw if k.startswith(d + '/'))]               # noqa: E731  (the saved files of one family dir, in file-name order)
    G1 = raw['good_list/calib_NQ']
    for c, D in G1.groupby('cell', sort=True):
        add('GL1:' + c, D, D.start_ns)
    skip = {'FA_GLINE', 'MPDB'}
    for D in under('good_list_r2') + under('good_list_r2b'):
        for c, d in D.groupby('cell', sort=True):
            if c not in skip:
                add('GL2:' + c, d, d.start_ns)
    for f in ('BASE', 'MID', 'OPP', 'RE'):
        D = raw[f'break_more_trades/trades_NQ_{f}_with']
        for c, d in D.groupby('cell', sort=True):
            add('BRK:' + c, d, d.ns, d.end_ns)
    for f in ('EVE', 'GIB'):
        D = raw[f'globex_break_run/trades_NQ_{f}_with']
        for c, d in D.groupby('cell', sort=True):
            add('GBX:' + c, d, d.ns, d.end_ns)
    S = raw['opening_half_hour_vault/calib_NQ_IN_BEFORE']; S = S[S.fifth.astype(bool)]; add('STRONG_OPEN', S, S.start_ns)
    A = raw['afternoon_carry/calib_days']; A = A[A.strong]
    e = (pd.to_datetime(A.trade_date).dt.tz_localize('America/New_York') + pd.Timedelta(minutes=AC.T_DEC)).dt.tz_convert('UTC').dt.tz_localize(None).astype('datetime64[ns]').astype('int64').to_numpy()
    add('AFTERNOON_CARRY', A, e, e + (AC.T_EXIT - AC.T_DEC) * 60_000_000_000, x=np.sign(A.M) * A.R, mult=2 * AC.ADR_CASH_NOW)
    return out


def build(stage):
    gate(stage)                                                  # first: nothing is loaded for a vault without the marker
    lo, hi, min_n = window(stage)
    return library_from(raw_frames(stage), lo, hi, min_n)


# ---------------------------------------------------------------- the saved files as raw frames (selftest and nothing else)
def saved_raw():
    raw = {'good_list/calib_NQ': pd.read_parquet(os.path.join(EP, 'good_list', 'calib_NQ.parquet'))}
    for d in ('good_list_r2', 'good_list_r2b'):
        for f in sorted(glob.glob(os.path.join(EP, d, 'rides_*.parquet'))):
            raw[f'{d}/{os.path.basename(f)[:-8]}'] = pd.read_parquet(f)
    for f in ('BASE', 'MID', 'OPP', 'RE'):
        raw[f'break_more_trades/trades_NQ_{f}_with'] = pd.read_parquet(os.path.join(EP, 'break_more_trades', f'trades_NQ_{f}_with.parquet'))
    for f in ('EVE', 'GIB'):
        raw[f'globex_break_run/trades_NQ_{f}_with'] = pd.read_parquet(os.path.join(EP, 'globex_break_run', f'trades_NQ_{f}_with.parquet'))
    raw['opening_half_hour_vault/calib_NQ_IN_BEFORE'] = pd.read_parquet(os.path.join(EP, 'opening_half_hour_vault', 'calib_NQ_IN_BEFORE.parquet'))
    raw['afternoon_carry/calib_days'] = pd.read_parquet(os.path.join(AC.OUT, 'calib_days.parquet'))
    return raw


# ---------------------------------------------------------------- comparison
def compare_one(o, n):
    """Counts and equality only."""
    r = dict(saved_n=int(len(o)), rebuilt_n=None if n is None else int(len(n)))
    if n is None:
        return dict(r, max_abs_dx=None, ok=False, why='rule missing from the rebuild')
    r['dtypes_equal'] = bool(list(o.columns) == list(n.columns) and all(o[c].dtype == n[c].dtype for c in o.columns))
    if len(o) != len(n):
        return dict(r, max_abs_dx=None, ok=False, why='different number of trades', entries_in_both=int(len(set(o.e.tolist()) & set(n.e.tolist()))), dates_in_both=int(len(set(o.trade_date) & set(n.trade_date))))
    dx = float(np.max(np.abs(o.x.to_numpy(float) - n.x.to_numpy(float)))) if len(o) else 0.0
    r.update(trade_date_equal=bool(np.array_equal(o.trade_date.to_numpy(), n.trade_date.to_numpy())), e_equal=bool(np.array_equal(o.e.to_numpy(np.int64), n.e.to_numpy(np.int64))),
             end_equal=bool(np.array_equal(o.end.to_numpy(np.int64), n.end.to_numpy(np.int64))), mult_equal=bool(np.array_equal(o.mult.to_numpy(float), n.mult.to_numpy(float))), max_abs_dx=dx)
    r['ok'] = bool(r['dtypes_equal'] and r['trade_date_equal'] and r['e_equal'] and r['end_equal'] and r['mult_equal'] and dx <= TOL)
    return r


def code_hash():
    """sha256 over this file and every scripts/edge_plan .py / .mjs it imports or shells out to; the other repo scripts it imported are hashed separately."""
    mods = sorted({os.path.abspath(m.__file__) for m in sys.modules.values() if getattr(m, '__file__', None)})
    ep = sorted({f for f in mods if os.path.dirname(f) == HERE} | {os.path.abspath(__file__), os.path.join(HERE, 'r2b_js_events.mjs')})
    other = sorted([f for f in mods if f.startswith(os.path.join(ROOT, 'scripts') + os.sep) and os.path.dirname(f) != HERE] + [os.path.join(ROOT, 'scripts', 'lab', 'va_profile_worker.mjs')])
    one = lambda files: hashlib.sha256(b''.join(os.path.basename(f).encode() + b'\0' + open(f, 'rb').read() for f in files)).hexdigest()    # noqa: E731
    rel = lambda f: os.path.relpath(f, ROOT)                                                                                              # noqa: E731
    return dict(sha256=one(ep), files=[rel(f) for f in ep], sha256_other_scripts=one(other), other_files=[rel(f) for f in other])


# ---------------------------------------------------------------- stages
def check():
    os.makedirs(OUT, exist_ok=True); t0 = time.time(); print(f'check: rebuilding the calib books from bars (look {LOOK})', flush=True)
    new = build('calib'); old = ER.library(); res = {name: compare_one(old[name], new.get(name)) for name in old}; extra = sorted(set(new) - set(old))
    print(f"{'rule':24s} {'saved n':>8s} {'rebuilt n':>9s} {'max |dx|':>10s}  result")
    for name, r in res.items():
        print(f"{name:24s} {r['saved_n']:8d} {'-' if r['rebuilt_n'] is None else r['rebuilt_n']:>9} {'n/a' if r['max_abs_dx'] is None else format(r['max_abs_dx'], '.2e'):>10s}  {'PASS' if r['ok'] else 'FAIL'}"
              + ('' if r['ok'] else f"  ({r.get('why', 'a column differs')}: {json.dumps({k: v for k, v in r.items() if k not in ('saved_n', 'rebuilt_n', 'ok', 'why')})})"))
    k = sum(r['ok'] for r in res.values())
    if extra:
        print('RULES ONLY IN THE REBUILD (not in the saved library):', extra)
    print(f'PARITY: {k} of {len(old)} rules identical', flush=True)
    h = code_hash(); json.dump(dict(look=LOOK, stage='calib', rules=res, rules_saved=len(old), rules_rebuilt=len(new), rules_only_in_rebuild=extra, identical=k, tolerance_x=TOL, code=h,
                                     seconds=round(time.time() - t0), peak_rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)), open(os.path.join(OUT, 'check_books.json'), 'w'), indent=1)
    print(f"wall {time.time() - t0:.0f}s, peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB; sha256 {h['sha256']}")
    sys.exit(0 if k == len(old) and not extra else 1)


def selftest():
    assert not os.path.exists(MARKER), f'selftest stops: {MARKER} exists, so build("vault") would load bars; this check is for the refusing case'
    for st in ('vault', 'nonsense'):
        try:
            build(st); raise AssertionError('build did not refuse')
        except SystemExit as e:
            assert 'refused' in str(e), e
        try:
            raw_frames(st); raise AssertionError('raw_frames did not refuse')
        except SystemExit:
            pass
    print('1 build / raw_frames refuse the vault without the marker (and an unknown stage), before anything is loaded')
    saved = ER.library(); mine = library_from(saved_raw())
    assert list(mine) == list(saved) and len(saved) > 0, (list(mine), list(saved))
    for name in saved:
        pd.testing.assert_frame_equal(mine[name], saved[name], check_exact=True)
    print(f'2 library_from(the saved parquet files) equals edge_rotation.library() exactly: {len(saved)} rules, same names and order, same columns / dtypes / values')
    d = pd.Timestamp('2012-05-01'); R = pd.DataFrame({'trade_date': [d, d + pd.Timedelta(days=1)], 'gross': [1.0, 2.0], 'adr': [1.0, 1.0], 'start_ns': [10, 20], 'cell': 'X'})
    raw = {k: v for k, v in saved_raw().items()}; raw = {k: v.iloc[0:0] for k, v in raw.items()}; raw['good_list/calib_NQ'] = R
    assert len(library_from(raw, *window('calib')[:2], 1)) == 0 and list(library_from(raw, *window('vault')[:2], 1)) == ['GL1:X'] and window('vault')[2] == 300
    print('3 the calib window drops 2012 rows and the vault window (its own dates, no calib filter) keeps them')
    print('selftest: 3 checks pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'check': check}.get(st, lambda: sys.exit('stage: selftest | check'))()
