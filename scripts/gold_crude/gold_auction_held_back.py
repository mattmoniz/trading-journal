#!/usr/bin/env python3
"""The ONE look at row 514's gold lead (short 1 MGC 10:25 -> 10:30 London, the last five minutes before the London morning auction) on the held-back months
2025-05-17..2026-12-11 (the study's gold store ends 2026-12-08). FROZEN plan: docs/GOLD_AUCTION_HELD_BACK_PREREG_20261214.md (section 5 of
docs/GOLD_AUCTION_LAST5_FORWARD_PREREG_20261214.md); family gold_auction_last5_held_back_20261214; the user's go 2026-12-14: "Go ahead on the heldback looks".
Every piece is the forward logger's / row 497's own function (gold_auction_forward.build_rows / day_spread, gold_clock_times.adr20 / table, stage_ab.spec).
Counted (1 test): mean of x = (price 10:25 - price 10:30) / ADR20 above zero, one-sided stationary-bootstrap p <= 0.05 (validate.stationary_boot_p).
Stages:
  selftest       made-up numbers only.
  check          cv-111: this exact code path on the confirm years already read (2019-01-01..2025-05-16): n and mean x must equal row 513's saved profile step
                 (1,645 days, 0.00443); power printed. Records the code hash.
  run --user-go  the spend: refused without the user's words, without a passing check of this exact code, or if a result exists. Looks are logged first.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_auction_held_back.py <stage>"""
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
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'edge_plan')): sys.path.insert(0, p)
import context_pass as CP  # noqa: E402
import gold_auction_forward as GF  # noqa: E402
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'gold_auction_last5_held_back_20261214'; PREREG = 'docs/GOLD_AUCTION_HELD_BACK_PREREG_20261214.md'; SCRIPT = 'scripts/gold_crude/gold_auction_held_back.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'auction_held_back'); CHECK = os.path.join(OUT, 'check.json')
SEALED, HELD, WARM, SPLIT = ('2025-05-17', '2026-06-14'), ('2025-05-17', '2026-12-11'), '2025-03-01', '2026-06-15'
CHECK_WIN, CHECK_WARM, OLD_END = ('2019-01-01', '2025-05-16'), '2018-10-01', '2025-05-16'
ALPHA, HIST_X = 0.05, None      # HIST_X is read from row 513's saved result (hr-019), never typed
HASHED = ('gold_auction_held_back.py', 'gold_auction_forward.py', 'gold_clock_times.py', 'stage_ab.py', os.path.join('..', 'quant', 'validate.py'), os.path.join('..', 'edge_plan', 'context_pass.py'))
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def file_hash():
    h = hashlib.sha256()
    for f in HASHED: h.update(open(os.path.join(HERE, f), 'rb').read())
    return h.hexdigest()


def hist_x():
    """Row 513's saved 10:30 London last-step mean (2019-01..2025-05-16), sign flipped to x's convention (positive = gold slipped)."""
    r = json.load(open(os.path.join(ROOT, 'scratch', 'gold_crude', 'clock_confirm', 'result.json')))['described']['london_am_1030']
    return -float(r['profile']['0']['mean']), int(r['n_days'])


def guard(a, b, held):
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    assert held or b <= pd.Timestamp(OLD_END), 'refused: only the spend may load bars after 2025-05-16'
    assert b <= pd.Timestamp(HELD[1]), 'refused: the end is pinned at ' + HELD[1]
    return a, b


def load(a, b, held):
    a, b = guard(a, b, held)
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_GC.parquet', columns=['high', 'low', 'close', 'volume', 'trade_date', 'contract'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert len(d) and td.min() >= a and td.max() <= b and d.index.is_monotonic_increasing
    d.index = d.index.as_unit('ns'); return d


def rows(a_warm, lo, hi, held):
    """The forward logger's rows (row 497's table / adr20) for trade dates in [lo, hi]; bars from a_warm serve ADR20 only."""
    d = load(a_warm, hi, held); A = G.adr20(d); R = GF.build_rows(d, A, forward_from=pd.Timestamp(lo)); R = R[(R.date >= pd.Timestamp(lo)) & (R.date <= pd.Timestamp(hi))].reset_index(drop=True)
    return d, R


def count_stat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; h = QV.hac_mean_test(x)
    return dict(n=int(len(x)), mean=float(x.mean()), p_one=float(QV.stationary_boot_p(x)), p_hac=float(h['p_one']), t=float(h['t']), ci90=[float(v) for v in QV.block_ci(x)], win=float((x > 0).mean()))


def verdict(c, hist):
    if c['p_one'] <= ALPHA and c['mean'] > 0: return 'HELD UP ON ITS OWN'
    if c['ci90'][1] < 0: return 'CLEARLY NEGATIVE'
    if c['ci90'][1] < hist: return 'WEAKER THAN ITS HISTORY'
    return 'NOT TOLD APART'


def odds(se, truths):
    cdf = lambda v: 0.5 * (1 + erf(v / sqrt(2))); return {f'{m:.5f}': float(1 - cdf(1.6449 - m / se)) for m in truths}      # noqa: E731


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def check():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(dict(family=FAMILY, dataWindow=f'{CHECK_WIN[0]}..{CHECK_WIN[1]} GC 1-min bars (old data already read by row 513; end-to-end check of the held-back code path)', kind='EXPLORE', tests=0,
                                              label="Row 536 check (cv-111): the held-back code path on row 513's years; n and mean must equal row 513's saved step", script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                                              ref=f'{FAMILY}_check1', notes={'equality_check': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    _, R = rows(CHECK_WARM, *CHECK_WIN, held=False); hx, hn = hist_x(); m = float(R.x.mean())
    ok = len(R) == hn and abs(round(m, 5) - round(hx, 5)) < 1e-12
    print(f'code path on {CHECK_WIN}: {len(R)} days, mean x {m:.5f} | row 513 saved: {hn} days, {hx:.5f} | equal: {ok}')
    sd = float(R.x.std(ddof=1)); n_held = len(pd.bdate_range(HELD[0], '2026-12-08')) * len(R) / len(pd.bdate_range(*CHECK_WIN)); se = sd / sqrt(n_held)
    o = odds(se, (hx, hx / 2, 0.0)); print(f'held-back window: about {n_held:.0f} days, se {se:.5f} ADR20; chance of HELD UP if the step is as measured / half / none: ' + ' / '.join(f'{v:.0%}' for v in o.values()))
    ev, R2 = evaluate('2024-04-01', '2024-06-01', OLD_END, False, hx, '2024-12-01')     # the spend's whole path (spreads, context, result) on one old year (cv-111)
    print(f"full spend path on old data ran: {ev['counted']['n']} days, measured-cost days {ev['beside']['usd']['measured_days']}, median spread {ev['beside']['usd']['spread_ticks_median']} ticks, context keys {list(ev['beside']['context_described_no_verdict'])}")
    ok = ok and ev['beside']['usd']['measured_days'] > 0
    print('check', 'PASSED on old data' if ok else 'FAILED', flush=True)
    if ok: open(CHECK, 'w').write(jd(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), hist_x=hx, hist_n=hn, expected_days=n_held, se=se, odds_held_up=o)))
    sys.exit(0 if ok else 1)


def run(user_go):
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'result.json'); mk = os.path.join(OUT, 'look_held.txt')
    if os.path.exists(rp): sys.exit('refused: the held-back months were already opened for this lead (' + rp + ')')
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    ck = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if ck.get('hash') != file_hash(): sys.exit('refused: run the separate `check` stage on this exact code first (cv-111)')
    if os.path.exists(mk): print('resuming under', open(mk).read().strip(), flush=True)
    else:
        notes = {'user_go': user_go, 'code_sha256': file_hash(), 'rule': 'row 514: short 1 MGC 10:25 -> 10:30 London; counted mean x > 0, one-sided stationary-bootstrap p', 'alpha': ALPHA}
        a = log_look(dict(family=FAMILY, dataWindow=f'{SEALED[0]}..{SEALED[1]} GC 1-min bars', kind='SEALED', tests=1, label="Row 536: gold's last five minutes before the 10:30 London auction (row 514, unchanged) on the held-back year",
                          script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}\n')                       # written at once: a failure below must not strand a spent window
        b = log_look(dict(family=FAMILY, dataWindow=f'{SPLIT}..{HELD[1]} GC 1-min bars (the months after the sealed year; store ends 2026-12-08)', kind='EXPLORE', tests=0, label='Row 536: the same look, the months after the sealed year (read together with it, one result)',
                          script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_post_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n'); print(open(mk).read().strip(), flush=True)
    res, R = evaluate(WARM, *HELD, True, ck['hist_x'], SPLIT)
    res = dict(user_go=user_go, code_sha256=file_hash(), window=HELD, looks=open(mk).read().strip(), at=pd.Timestamp.now().isoformat(), **res)
    R.to_parquet(os.path.join(OUT, 'days.parquet')); open(rp, 'w').write(jd(res)); print(jd(res))


def evaluate(warm, lo, hi, held, hist, split):
    """EVERYTHING the spend computes, as one function, so the `check` stage runs this same path on old data (cv-111)."""
    d, R = rows(warm, lo, hi, held); c = count_stat(R.x)
    spread = [GF.day_spread(r.contract, r.date) if r.contract else None for r in R.itertuples()]
    R['spread_ticks'] = [np.nan if s is None else s for s in spread]
    R['net_measured'] = R.gross_usd - (R.spread_ticks * 1.0 + 1.0 + 1.60)     # the frozen cost (b): spread ticks x $1 + $1 slippage + $1.60 fees on one MGC
    days = pd.DatetimeIndex(R.date); st, iv = CP.vix_flags(days, 'VIX')
    t_fire = [GF.london_utc(x, G.CLOCKS['london_am_1030'][1] * 60 + G.CLOCKS['london_am_1030'][2] - 5) for x in R.date]
    rv = CP.sge_rv(d.volume.astype(float), pd.DatetimeIndex(t_fire), pd.DatetimeIndex(t_fire)) if len(R) else np.array([])
    ctx = {k: {nm: dict(n=int((f == v).sum()), mean_x=float(R.x[f == v].mean()) if (f == v).any() else None, mean_net_house=float(R.net_house[f == v].mean()) if (f == v).any() else None) for nm, v in (('high', 1.0), ('low', 0.0))}
           for k, f in (('stress', st), ('vix', iv), ('rel_volume_15min_before', rv))}
    half = days < pd.Timestamp(split)
    out = dict(store_ends=str(pd.Timestamp(d.trade_date.max()).date()), counted=c, verdict=verdict(c, hist), hist_x=hist,
               beside=dict(sealed_year=count_stat(R.x[half]) if half.sum() > 8 else None, months_after=count_stat(R.x[~half]) if (~half).sum() > 8 else None,
                           x10=count_stat(R.x10), pts_mean=float(R.last5_pts.mean()), adr20_median=float(R.adr20.median()),
                           usd=dict(gross=float(R.gross_usd.mean()), net_house_3_60=float(R.net_house.mean()), net_measured=float(R.net_measured.mean()) if R.net_measured.notna().any() else None,
                                    measured_days=int(R.net_measured.notna().sum()), spread_ticks_median=float(R.spread_ticks.median()) if R.spread_ticks.notna().any() else None,
                                    t_net_house=float(QV.hac_mean_test(R.net_house.to_numpy(float))['t'])),
                           by_quarter={str(k): dict(n=int(len(g)), mean_x=round(float(g.x.mean()), 5)) for k, g in R.groupby(days.to_period('Q'))},
                           context_described_no_verdict=ctx))
    return json.loads(jd(out)), R


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    chk('verdict: p .03 mean>0 = HELD UP', verdict(dict(p_one=0.03, mean=0.004, ci90=[0.001, 0.007]), 0.0044) == 'HELD UP ON ITS OWN')
    chk('verdict: CI below 0 = CLEARLY NEGATIVE', verdict(dict(p_one=0.99, mean=-0.004, ci90=[-0.007, -0.001]), 0.0044) == 'CLEARLY NEGATIVE')
    chk('verdict: CI below history = WEAKER', verdict(dict(p_one=0.4, mean=0.0005, ci90=[-0.002, 0.003]), 0.0044) == 'WEAKER THAN ITS HISTORY')
    chk('verdict: else NOT TOLD APART', verdict(dict(p_one=0.2, mean=0.002, ci90=[-0.001, 0.005]), 0.0044) == 'NOT TOLD APART')
    hx, hn = hist_x(); chk("history read from row 513's file: +0.00443 on 1,645 days (sign flipped to x)", abs(hx - 0.00443) < 1e-9 and hn == 1645)
    for nm, fn in (('loader refuses bars after 2025-05-16 outside the spend', lambda: guard('2025-03-01', '2025-05-17', False)), ('loader refuses past the pinned end even in the spend', lambda: guard('2025-03-01', '2026-12-12', True))):
        try: fn(); bad = False
        except AssertionError: bad = True
        chk(nm, bad)
    chk('windows: held 2025-05-17..2026-12-11, sealed year to 2026-06-14, split the next day', HELD == ('2025-05-17', '2026-12-11') and SEALED == ('2025-05-17', '2026-06-14') and SPLIT == '2026-06-15')
    try: run(''); refused = False
    except SystemExit as e: refused = 'refused' in str(e)
    chk('run refuses without the user go', refused)
    x = np.r_[np.full(50, 0.01), np.full(50, -0.002)]; c = count_stat(x); chk('count_stat: mean, n, bootstrap p in [0,1]', c['n'] == 100 and abs(c['mean'] - 0.004) < 1e-12 and 0 <= c['p_one'] <= 1)
    print(f'{sum(ok)}/{len(ok)} passed'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'check', 'run']); ap.add_argument('--user-go', default='')
    a = ap.parse_args(); {'selftest': selftest, 'check': check, 'run': lambda: run(a.user_go)}[a.stage]()
