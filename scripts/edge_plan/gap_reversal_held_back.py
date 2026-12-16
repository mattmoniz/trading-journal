#!/usr/bin/env python3
"""The ONE look at the gap reversal (rows 519 / 521, the live Sim1 seat's rule) on the months it was never checked on: 2025-05-17..2026-12-11
(FROZEN plan: docs/GAP_REVERSAL_HELD_BACK_PREREG_20261214.md; family gap_reversal_held_back_20261214; the user's go 2026-12-14: "Go ahead on the heldback looks").
The rule is the seat's: row 519's T3 (|gap points| / ADR20 above its trailing 95th percentile) OR T1 (|gap| > 2%), against the gap, in at the 09:30 open, out at the
10:00 price (close of the 09:59 bar), no stop (the seat's 0.75 x ADR20 safety stop is 300+ points on a 30-minute hold). Every piece is row 519's own function
(authors_gap_reversal.build / pct_cut / one / net_trade, noise_band_momentum.features / adr20 / spec); the held-back months are loaded by row 502's audited loader
(noise_band_held_back.bars, end pinned at 2026-12-11). Context flags are context_pass's (vix_flags / gap_rv). Nothing is re-implemented.
Stages:
  selftest       made-up numbers only.
  check          cv-111: this exact code path on OLD data (2023-10-25..2025-05-16): every T1 trade == row 519's saved trades, every T1 / T3 trade == row 519's
                 functions on its own full-history load, power printed. Records the code hash.
  run --user-go  the spend: refused without the user's words, without a passing check of this exact code, or if a result exists. Looks are logged first.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gap_reversal_held_back.py <stage>"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from math import erf, sqrt

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import authors_gap_reversal as AG  # noqa: E402     row 519's frozen rule
import context_pass as CP  # noqa: E402            context flags (row 529)
import noise_band_held_back as NH  # noqa: E402    row 502's loader for the held-back months (end pinned 2026-12-11)
import noise_band_momentum as NB  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'gap_reversal_held_back_20261214'; PREREG = 'docs/GAP_REVERSAL_HELD_BACK_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/gap_reversal_held_back.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'gap_reversal_held_back'); CHECK = os.path.join(OUT, 'check.json')
SEALED, HELD, WARM, SPLIT = NH.SEALED, NH.HELD, '2024-03-01', '2026-06-15'
CHECK_WIN, CHECK_WARM = ('2023-10-25', '2025-05-16'), '2022-08-01'
ALPHA, ROOTS = 0.05, ('NQ', 'ES')
HASHED = ('gap_reversal_held_back.py', 'authors_gap_reversal.py', 'noise_band_held_back.py', 'noise_band_momentum.py', 'context_pass.py', 'screen_lib.py', os.path.join('..', 'quant', 'validate.py'))
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def file_hash():
    h = hashlib.sha256()
    for f in HASHED: h.update(open(os.path.join(HERE, f), 'rb').read())
    return h.hexdigest()


def union(T1, T3):
    """The seat fires when T1 OR T3 fires; both give the same trade (same entry, exit, side) on a shared day, so keep one row a day."""
    U = pd.concat([T1.assign(rule='T1'), T3.assign(rule='T3')], ignore_index=True)
    both = U.groupby('day').rule.transform('nunique') > 1; U.loc[both, 'rule'] = 'T1+T3'
    return U.drop_duplicates('day').sort_values('day').reset_index(drop=True)


def book(root, warm, lo, hi, held, entry=AG.E0):
    """The seat's trades on usable sessions inside [lo, hi] (bars from `warm` serve ADR20 and the trailing cut only), plus the sessions and ADR20."""
    g, n_thin = NH.bars(root, warm, hi, held); F = NB.features(g); idx = np.flatnonzero(F['ok']); A = NB.adr20(g, F); lo, hi = pd.Timestamp(lo), pd.Timestamp(hi)
    T1, d1 = AG.build(g, idx, entry=entry); T3, d3 = AG.build(g, idx, pct=AG.pct_cut(g, idx, A), entry=entry)
    inw = lambda T: T[(pd.DatetimeIndex(T.day) >= lo) & (pd.DatetimeIndex(T.day) <= hi)].reset_index(drop=True)   # noqa: E731
    days = g['days'][idx]; days = days[(days >= lo) & (days <= hi)]
    adr = pd.Series(np.asarray(A, float), index=g['days']).reindex(days)
    return dict(T1=inw(T1), T3=inw(T3), U=union(inw(T1), inw(T3)), days=days, adr=adr, n_thin=n_thin, drops=dict(T1=d1, T3=d3))


def stats(T, days, sp, adr=None):
    r = AG.one(T, days, sp); x = AG.net_trade(T, sp)
    if len(x) >= 8: r['ci90_usd'] = [float(v) for v in QV.block_ci(x)]          # the block length estimate needs a few points
    if adr is not None and len(T):
        a = adr.reindex(pd.DatetimeIndex(T.day)).to_numpy(float); z = T.pts.to_numpy(float) / a; z = z[np.isfinite(z)]
        r['gross_adr'] = float(z.mean()) if len(z) else None
        if len(z) >= 8: r['ci90_gross_adr'] = [float(v) for v in QV.block_ci(z)]
    if len(x): r.update(win_share=float((x > 0).mean()), best=float(x.max()), worst=float(x.min()), long_n=int((T.side > 0).sum()), short_n=int((T.side < 0).sum()))
    return r


def verdict(r, hist_adr):
    if r.get('p_one', 1.0) <= ALPHA and (r.get('mean') or 0) > 0: return 'HELD UP ON ITS OWN'
    if 'ci90_usd' in r and r['ci90_usd'][1] < 0: return 'CLEARLY NEGATIVE'
    if 'ci90_gross_adr' in r and r['ci90_gross_adr'][1] < hist_adr: return 'WEAKER THAN ITS HISTORY'
    return 'NOT TOLD APART'


def odds(se, truths):
    cdf = lambda v: 0.5 * (1 + erf(v / sqrt(2))); return {f'{m:.1f}': float(1 - cdf(1.6449 - m / se)) for m in truths}      # noqa: E731


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def check():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt'); ok = True
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(dict(family=FAMILY, dataWindow=f'{CHECK_WIN[0]}..{CHECK_WIN[1]} NQ + ES 1-min bars (old data already read; end-to-end check of the held-back code path)', kind='EXPLORE', tests=0,
                                              label="Row 535 check (cv-111): the held-back code path end to end on old data; equality with row 519's saved trades and its own functions", script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                                              ref=f'{FAMILY}_check1', notes={'equality_check': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True); out = {}
    for root in ROOTS:
        sp = NB.spec(root); b = book(root, CHECK_WARM, *CHECK_WIN, held=False)
        g, F, idx, days_all, _ = AG.setup(root); A = NB.adr20(g, F)                      # row 519's own full-history load (old data)
        R1 = AG.build(g, idx)[0]; R3 = AG.build(g, idx, pct=AG.pct_cut(g, idx, A))[0]
        w = lambda T: T[(pd.DatetimeIndex(T.day) >= CHECK_WIN[0]) & (pd.DatetimeIndex(T.day) <= CHECK_WIN[1])].reset_index(drop=True)   # noqa: E731
        R1, R3 = w(R1), w(R3)
        eq = lambda P, Q: bool(len(P) == len(Q) and (pd.DatetimeIndex(P.day) == pd.DatetimeIndex(Q.day)).all() and np.allclose(P[['side', 'entry', 'exit', 'pts']].to_numpy(float), Q[['side', 'entry', 'exit', 'pts']].to_numpy(float)))   # noqa: E731
        s1, s3 = eq(b['T1'], R1), eq(b['T3'], R3); ok &= s1 and s3
        print(f'{root}: T1 {len(b["T1"])} vs full-history {len(R1)} equal {s1} | T3 {len(b["T3"])} vs {len(R3)} equal {s3} | union {len(b["U"])} | sessions {len(b["days"])}')
        ev, _ = evaluate(root, CHECK_WARM, *CHECK_WIN, False, 0.0, '2024-08-01')     # the spend's whole path on old data (cv-111); figures are years already read
        print(f"{root}: full spend path on old data ran: verdict field {ev['verdict']!r}, counted n {ev['counted']['n']}, context keys {list(ev['beside']['context_described_no_verdict'])}")
        if root == 'NQ':
            S = pd.read_parquet(os.path.join(AG.OUT, 'trades_NQ.parquet')); S = w(S); ss = eq(b['T1'], S); ok &= ss; print(f'NQ: T1 equal to row 519 saved trades_NQ.parquet in the window ({len(S)}): {ss}')
        U_all = union(AG.build(g, idx)[0], AG.build(g, idx, pct=AG.pct_cut(g, idx, A))[0])          # history of the union, all of 2016-09..2025-05 (already read)
        a = pd.Series(np.asarray(A, float), index=g['days']).reindex(pd.DatetimeIndex(U_all.day)).to_numpy(float); z = U_all.pts.to_numpy(float) / a; z = z[np.isfinite(z)]
        x = AG.net_trade(U_all, sp); rate = len(U_all) / len(days_all); n_held = rate * len(pd.bdate_range(*HELD)) * 0.97
        se = float(x.std(ddof=1)) / sqrt(n_held)
        out[root] = dict(hist_union_n=int(len(U_all)), hist_union_rate_per_session=rate, hist_gross_adr=float(z.mean()), hist_mean_net_usd=float(x.mean()), hist_sd_net_usd=float(x.std(ddof=1)),
                         expected_held_trades=round(n_held, 1), se_usd_expected=se, odds_held_up=odds(se, (float(x.mean()), float(x.mean()) / 2, 0.0)))
        print(f"{root}: history union {len(U_all)} trades ({rate:.3f} a session), mean net ${x.mean():.2f} a trade, sd ${x.std(ddof=1):.2f}, gross {z.mean():.4f} ADR20 | held-back window: about {n_held:.0f} trades, "
              f"se ${se:.2f}; chance of HELD UP if the edge is as measured / half / none: " + ' / '.join(f'{v:.0%}' for v in out[root]['odds_held_up'].values()))
    print('check', 'PASSED on old data (figures above are years already read)' if ok else 'FAILED', flush=True)
    if ok: open(CHECK, 'w').write(jd(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), **out)))
    sys.exit(0 if ok else 1)


def run(user_go):
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); mk = os.path.join(OUT, 'look_held.txt')
    if os.path.exists(rp): sys.exit('refused: the held-back months were already opened for this rule (' + rp + ')')
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    ck = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if ck.get('hash') != file_hash(): sys.exit('refused: run the separate `check` stage on this exact code first (cv-111)')
    if os.path.exists(mk): print('resuming under', open(mk).read().strip(), flush=True)
    else:
        notes = {'user_go': user_go, 'code_sha256': file_hash(), 'rule': 'the seat: row 519 T3 OR T1, 09:30 open -> 10:00, no stop; counted NQ mean net $ a trade on 1 MNQ, one-sided HAC', 'alpha': ALPHA}
        a = log_look(dict(family=FAMILY, dataWindow=f'{SEALED[0]}..{SEALED[1]} NQ + ES 1-min bars', kind='SEALED', tests=1, label='Row 535: the gap reversal seat rule (rows 519 / 521, unchanged) on the held-back year; NQ on 1 MNQ counted, ES beside',
                          script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}\n')                       # written at once: a failure below must not strand a spent window
        b = log_look(dict(family=FAMILY, dataWindow=f'{SPLIT}..{HELD[1]} NQ + ES 1-min bars (the months after the sealed year)', kind='EXPLORE', tests=0, label='Row 535: the same look, the months after the sealed year (read together with it, one result)',
                          script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_post_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n'); print(open(mk).read().strip(), flush=True)
    res = dict(user_go=user_go, code_sha256=file_hash(), window=HELD, looks=open(mk).read().strip(), at=pd.Timestamp.now().isoformat())
    for root in ROOTS:
        res[root], U = evaluate(root, WARM, *HELD, True, ck[root]['hist_gross_adr'], SPLIT); U.to_parquet(os.path.join(OUT, f'trades_{root}.parquet'))
    res['verdict_counted_NQ'] = res['NQ']['verdict']
    open(rp, 'w').write(jd(res)); show(res)


def show(res):
    print(jd({k: (v if k not in ROOTS else {kk: vv for kk, vv in v.items() if kk != 'beside'}) for k, v in res.items()}))
    for root in ROOTS: print(root, 'beside', jd({k: v for k, v in res[root]['beside'].items() if k != 'trades'}))


def evaluate(root, warm, lo, hi, held, hist, split):
    """EVERYTHING the spend computes for one root, as one function, so the `check` stage runs this same path on old data (cv-111)."""
    sp = NB.spec(root); b = book(root, warm, lo, hi, held); U = b['U']; r = stats(U, b['days'], sp, b['adr'])
    e5 = book(root, warm, lo, hi, held, entry=AG.E5)['U']; sealed = U[pd.DatetimeIndex(U.day) < pd.Timestamp(split)]; post = U[pd.DatetimeIndex(U.day) >= pd.Timestamp(split)]
    rng = np.random.default_rng(20261214); pts = (U.exit - U.entry).to_numpy(float); pm = (rng.choice([-1.0, 1.0], size=(2000, len(pts))) * pts).mean(axis=1) * sp['usd'] - sp['cost'] if len(pts) else np.array([0.0])
    wa, wb = NH.guard(warm, hi, held)                                   # load_vol has no date guard of its own; Timestamps, not strings (pyarrow filter)
    st, iv = CP.vix_flags(pd.DatetimeIndex(U.day), 'VXN' if root == 'NQ' else 'VIX'); rv = CP.gap_rv(CP.load_vol(root, wa, wb), U.day, wa, wb)
    x = AG.net_trade(U, sp); ctx = {k: {nm: dict(n=int((f == v).sum()), mean_net_usd=float(x[f == v].mean()) if (f == v).any() else None) for nm, v in (('high', 1.0), ('low', 0.0))} for k, f in (('stress', st), ('iv_level', iv), ('rel_volume_preopen', rv))}
    out = dict(counted=r, verdict=verdict(r, hist), hist_gross_adr=hist, sessions=int(len(b['days'])), thin_front_days_dropped=b['n_thin'], drops=b['drops'],
               beside=dict(T1_only=stats(b['T1'], b['days'], sp), T3_only=stats(b['T3'], b['days'], sp), entry_0935=stats(e5, b['days'], sp),
                           sealed_year=stats(sealed, b['days'], sp), months_after=stats(post, b['days'], sp),
                           placebo=dict(draws=2000, share_placebo_ge_real=float((pm >= x.mean()).mean()) if len(x) else None),
                           context_described_no_verdict=ctx,
                           trades=[dict(day=str(pd.Timestamp(t.day).date()), rule=t.rule, side=int(t.side), gap=round(float(t.gap), 4), pts=round(float(t.pts), 2), net=round(float(t.pts * sp['usd'] - sp['cost']), 2)) for t in U.itertuples()]))
    return json.loads(jd(out)), U


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    T1 = pd.DataFrame(dict(day=pd.to_datetime(['2025-06-02', '2025-07-01']), side=[1, -1], gap=[-0.03, 0.025], entry=[100.0, 200.0], exit=[110.0, 190.0], pts=[10.0, 10.0], pc=[103.0, 195.0]))
    T3 = pd.DataFrame(dict(day=pd.to_datetime(['2025-07-01', '2025-08-04']), side=[-1, 1], gap=[0.025, -0.012], entry=[200.0, 300.0], exit=[190.0, 295.0], pts=[10.0, -5.0], pc=[195.0, 303.0]))
    U = union(T1, T3); chk('union: one row a day, shared day tagged T1+T3, 3 trades', len(U) == 3 and list(U.rule) == ['T1', 'T1+T3', 'T3'])
    sp = dict(usd=2.0, cost=2.0); r = stats(U, pd.DatetimeIndex(pd.bdate_range('2025-06-01', '2025-08-31')), sp)
    chk('stats: mean net = mean(pts) x 2 - 2 = (10+10-5)/3 x 2 - 2 = 8', abs(r['mean'] - 8.0) < 1e-9 and r['long_n'] == 2 and r['short_n'] == 1)
    chk('verdict: p .03 mean>0 = HELD UP', verdict(dict(p_one=0.03, mean=5.0), 0.05) == 'HELD UP ON ITS OWN')
    chk('verdict: CI wholly below 0 = CLEARLY NEGATIVE', verdict(dict(p_one=0.9, mean=-50.0, ci90_usd=[-90.0, -5.0]), 0.05) == 'CLEARLY NEGATIVE')
    chk('verdict: gross ADR CI below history = WEAKER', verdict(dict(p_one=0.4, mean=5.0, ci90_usd=[-30.0, 40.0], ci90_gross_adr=[-0.02, 0.03]), 0.05) == 'WEAKER THAN ITS HISTORY')
    chk('verdict: else NOT TOLD APART', verdict(dict(p_one=0.2, mean=5.0, ci90_usd=[-30.0, 40.0], ci90_gross_adr=[-0.02, 0.08]), 0.05) == 'NOT TOLD APART')
    chk('held window pinned 2025-05-17..2026-12-11; sealed year 2025-05-17..2026-06-14; split = the day after the sealed year', HELD == ('2025-05-17', '2026-12-11') and tuple(SEALED) == ('2025-05-17', '2026-06-14') and SPLIT == '2026-06-15')
    for nm, fn in (('loader refuses bars after 2025-05-16 outside the spend', lambda: NH.guard('2024-03-01', '2025-05-17', False)), ('loader refuses past the pinned end even in the spend', lambda: NH.guard('2024-03-01', '2026-12-12', True))):
        try: fn(); bad = False
        except AssertionError: bad = True
        chk(nm, bad)
    chk('run refuses without the user go', _refuses(lambda: run('')))
    print(f'{sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


def _refuses(fn):
    try: fn(); return False
    except SystemExit as e: return 'refused' in str(e) or 'already opened' in str(e)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'check', 'run']); ap.add_argument('--user-go', default='')
    a = ap.parse_args(); {'selftest': selftest, 'check': check, 'run': lambda: run(a.user_go)}[a.stage]()
