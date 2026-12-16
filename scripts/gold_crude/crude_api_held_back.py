#!/usr/bin/env python3
"""The ONE look at row 542 (crude after the Tuesday 16:30 API report: WITH the 16:30-17:00 reaction, 1 MCL Tue 18:05 -> Wed 10:25) on the held-back months
2025-05-17..2026-12-11 (CL store ends 2026-12-08). FROZEN plan: 'Held-back look' section of docs/CRUDE_API_OVERNIGHT_PREREG_20261214.md; the user's go 2026-12-14 13:21: "Yes look".
Every piece is row 542's own function (crude_api_overnight.table / outcome, clock_step.stat / context; hr-022). Direction fixed WITH (row 542's pick), not re-picked.
Stages:
  check          cv-111: this exact code path on 2019-01-01..2025-05-16 (already read by look 1458) must reproduce n 276 / mean 0.05403 from row 542's saved result; records the code hash.
  run --user-go  the spend: refused without the user's words, a passing check of this exact code, or if a result exists. Looks are logged first.
  selftest       made-up bars only.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_api_held_back.py <stage> [--user-go "..."]"""
import argparse, hashlib, json, os, subprocess, sys
from math import erf, sqrt
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'edge_plan')): sys.path.insert(0, p)
import crude_api_overnight as API  # noqa: E402   row 542's functions, unchanged
import clock_step as CS  # noqa: E402
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'crude_api_overnight_held_back_20261214'; PREREG = 'docs/CRUDE_API_OVERNIGHT_PREREG_20261214.md'; SCRIPT = 'scripts/gold_crude/crude_api_held_back.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'crude_api_held_back'); CHECK = os.path.join(OUT, 'check.json'); RES542 = os.path.join(ROOT, 'scratch', 'gold_crude', 'crude_api_overnight', 'result.json')
SEALED, HELD, WARM, SPLIT = ('2025-05-17', '2026-06-14'), ('2025-05-17', '2026-12-11'), '2025-03-01', '2026-06-15'
CHECK_WIN, CHECK_WARM, OLD_END, ALPHA, D = ('2019-01-01', '2025-05-16'), '2018-10-01', '2025-05-16', 0.05, 1.0
HASHED = ('crude_api_held_back.py', 'crude_api_overnight.py', 'gold_clock_times.py', 'stage_ab.py', os.path.join('..', 'edge_plan', 'clock_step.py'), os.path.join('..', 'quant', 'validate.py'))
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def file_hash():
    h = hashlib.sha256()
    for f in HASHED: h.update(open(os.path.join(HERE, f), 'rb').read())
    return h.hexdigest()


def hist():
    r = json.load(open(RES542)); assert r['direction'].startswith('WITH'); return float(r['counted']['mean']), int(r['counted']['n'])


def load(a, b, held):
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    assert held or b <= pd.Timestamp(OLD_END), 'refused: only the spend may load bars after 2025-05-16'
    assert b <= pd.Timestamp(HELD[1]), 'refused: the end is pinned at ' + HELD[1]
    d = CS.load('CL', a, b); assert pd.Timestamp(d.trade_date.max()) <= b; return d


def count_stat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    if len(x) < 8: return dict(n=int(len(x)))
    h = QV.hac_mean_test(x)
    return dict(n=int(len(x)), mean=float(x.mean()), p_one=float(QV.stationary_boot_p(x)), t=float(h['t']), ci90=[float(v) for v in QV.block_ci(x)], win=float((x > 0).mean()))


def verdict(c, hx):
    if c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0: return 'HELD UP ON ITS OWN'
    if c['ci90'][1] < 0: return 'CLEARLY NEGATIVE'
    if c['ci90'][1] < hx: return 'WEAKER THAN ITS HISTORY'
    return 'NOT TOLD APART'


def odds(se, truths):
    cdf = lambda v: 0.5 * (1 + erf(v / sqrt(2))); return {f'{m:.5f}': float(1 - cdf(1.6449 - m / se)) for m in truths}      # noqa: E731


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def evaluate(warm, lo, hi, held, hx, split):
    """Everything the spend computes, as one function, so `check` runs this same path on old data (cv-111)."""
    d = load(warm, hi, held); A = G.adr20(d); sp = stage_ab.spec('CL')
    T = API.table(d, A, 1, lo, hi); x, k = API.outcome(T, D); Tk = T[k]; c = count_stat(x)
    usd = x * Tk.adr * sp['usd']; net = usd - sp['cost']
    Tm = API.table(d, A, 0, lo, hi); xm, _ = API.outcome(Tm, D)
    days = pd.DatetimeIndex(x.index); half = days < pd.Timestamp(split)
    out = dict(store_ends=str(pd.Timestamp(d.trade_date.max()).date()), last_event=str(days.max().date()) if len(days) else None, counted=c, verdict=verdict(c, hx), hist_x=hx,
               beside=dict(sealed_year=count_stat(x[half]), months_after=count_stat(x[~half]), placebo_monday=count_stat(xm),
                           exits={f'exit_{e}': count_stat(API.outcome(T, D, e)[0]) for e in (630, 1020, 1095)},
                           usd_per_mcl=dict(gross=float(usd.mean()), net=float(net.mean()), cost=sp['cost'], adr20_median_pts=float(Tk.adr.median()),
                                            t_net=float(QV.hac_mean_test(net.to_numpy(float))['t']) if len(net) > 8 else None),
                           by_quarter={str(q): dict(n=int(len(g)), mean_x=round(float(g.mean()), 4)) for q, g in x.groupby(days.to_period('Q'))},
                           context_described_no_verdict=CS.context(d, Tk, x, 'VIX')))
    return json.loads(jd(out)), Tk.assign(x=x, net=net).drop(columns=['t_fire'])


def check():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(dict(family=FAMILY, dataWindow=f'{CHECK_WIN[0]}..{CHECK_WIN[1]} CL 1-min bars (already read by look 1458; end-to-end check of the held-back code path)', kind='EXPLORE', tests=0,
                                              label="Row 542 held-back check (cv-111): the spend's code path on the years look 1458 read; n and mean must equal its saved result", script=SCRIPT, prereg=PREREG,
                                              claimSlug=CLAIM, ref=f'{FAMILY}_check1', notes={'equality_check': True}))) + '\n')
    hx, hn = hist(); ev, R = evaluate(CHECK_WARM, *CHECK_WIN, False, hx, '2022-06-15'); m = ev['counted']['mean']
    ok = ev['counted']['n'] == hn and abs(round(m, 6) - round(hx, 6)) < 1e-12
    print(f"code path on {CHECK_WIN}: {ev['counted']['n']} trades, mean {m:.6f} | row 542 saved: {hn}, {hx:.6f} | equal: {ok}")
    sd = float(R.x.std(ddof=1)); n_held = 75; se = sd / sqrt(n_held); o = odds(se, (hx, hx / 2, 0.0))
    print(f'held-back: about {n_held} trades, se {se:.4f}; chance of HELD UP if the edge is as measured / half / none: ' + ' / '.join(f'{v:.0%}' for v in o.values()))
    print('context keys', list(ev['beside']['context_described_no_verdict']), '| placebo n', ev['beside']['placebo_monday']['n'])
    print('check', 'PASSED on old data' if ok else 'FAILED', flush=True)
    if ok: open(CHECK, 'w').write(jd(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), hist_x=hx, hist_n=hn, se=se, odds_held_up=o)))
    sys.exit(0 if ok else 1)


def run(user_go):
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); mk = os.path.join(OUT, 'look_held.txt')
    if os.path.exists(rp): sys.exit('refused: the held-back months were already opened for this lead (' + rp + ')')
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    ck = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if ck.get('hash') != file_hash(): sys.exit('refused: run the separate `check` stage on this exact code first (cv-111)')
    if os.path.exists(mk): print('resuming under', open(mk).read().strip(), flush=True)
    else:
        notes = {'user_go': user_go, 'code_sha256': file_hash(), 'rule': 'row 542: WITH the 16:30-17:00 reaction, 1 MCL Tue 18:05 -> Wed 10:25; counted mean x > 0, one-sided stationary-bootstrap p', 'alpha': ALPHA}
        a = log_look(dict(family=FAMILY, dataWindow=f'{SEALED[0]}..{SEALED[1]} CL 1-min bars', kind='SEALED', tests=1, label='Row 542 held-back: crude after the Tuesday 16:30 API report, held to Wed 10:25 (unchanged) on the held-back year',
                          script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}\n')
        b = log_look(dict(family=FAMILY, dataWindow=f'{SPLIT}..{HELD[1]} CL 1-min bars (the months after the sealed year; store ends 2026-12-08)', kind='EXPLORE', tests=0,
                          label='Row 542 held-back: the same look, the months after the sealed year (read together with it, one result)', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_post_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n'); print(open(mk).read().strip(), flush=True)
    res, R = evaluate(WARM, *HELD, True, ck['hist_x'], SPLIT)
    res = dict(user_go=user_go, code_sha256=file_hash(), window=HELD, looks=open(mk).read().strip(), at=pd.Timestamp.now().isoformat(), **res)
    R.to_parquet(os.path.join(OUT, 'days.parquet')); open(rp, 'w').write(jd(res)); print(jd(res))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    chk('windows: held 2025-05-17..2026-12-11, sealed year to 2026-06-14, split the next day', HELD == ('2025-05-17', '2026-12-11') and SEALED == ('2025-05-17', '2026-06-14') and SPLIT == '2026-06-15')
    chk('direction fixed WITH', D == 1.0)
    try: load('2025-01-01', '2025-06-01', False); chk('old-data load refuses held-back bars', False)
    except AssertionError: chk('old-data load refuses held-back bars', True)
    try: load('2026-01-01', '2026-12-31', True); chk('end pinned at 2026-12-11', False)
    except AssertionError: chk('end pinned at 2026-12-11', True)
    c = dict(p_one=0.01, mean=0.05, ci90=[0.01, 0.09]); chk('verdict HELD UP', verdict(c, 0.054) == 'HELD UP ON ITS OWN')
    chk('verdict CLEARLY NEGATIVE', verdict(dict(p_one=0.9, mean=-0.1, ci90=[-0.2, -0.01]), 0.054) == 'CLEARLY NEGATIVE')
    chk('verdict WEAKER', verdict(dict(p_one=0.4, mean=0.0, ci90=[-0.05, 0.04]), 0.054) == 'WEAKER THAN ITS HISTORY')
    chk('verdict NOT TOLD APART', verdict(dict(p_one=0.2, mean=0.03, ci90=[-0.05, 0.11]), 0.054) == 'NOT TOLD APART')
    o = odds(0.054, (0.054,)); chk('odds at a 1-se effect about 26%', abs(list(o.values())[0] - 0.26) < 0.01)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'check', 'run']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    {'selftest': selftest, 'check': check}.get(a.stage, lambda: run(a.user_go))()
