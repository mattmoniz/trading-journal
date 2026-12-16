#!/usr/bin/env python3
"""Row 532 (docs/SEAT_BOOK_GUARD_PREREG_20261214.md): drawdown guard for the 50K race — skip forecast-big days when cushion < $1,000.
In-sample, described only (0 counted tests). Stages: selftest (synthetic only) | run.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/seat_book_guard.py selftest|run"""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'quant'))

import seat_book_today as SB  # noqa: E402
import seat_book_gap as SG  # noqa: E402
import noise_band_prop as NP  # noqa: E402
import opening_half_hour_prop as PR  # noqa: E402
import authors_gap_preopen as GP  # noqa: E402
import authors_gap_reversal as AG  # noqa: E402
import noise_band_momentum as NB  # noqa: E402

FAMILY = CLAIM = 'seat_book_guard_20261214'
PREREG = 'docs/SEAT_BOOK_GUARD_PREREG_20261214.md'
SCRIPT = 'scripts/edge_plan/seat_book_guard.py'
REF = 'seat book guard 20261214'
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'seat_book_guard')
NQ_PARQUET = os.path.join(REPO, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet')
VXN_CSV = os.path.join(REPO, 'scratch', 'iv', 'iv_daily_VXN.csv')

MAX_READ = pd.Timestamp('2025-05-16')
HORIZON = 63
PATHS = NP.PATHS
BLOCK = NP.BLOCK
SEED = NP.SEED
LIMIT = PR.LIMIT
TARGET = PR.TARGET
CUSHION_CUTOFF = 1000.0
WIN_MAX = 250
WIN_MIN = 120
PCT = 80.0
PLACEBO_DRAWS = 500
PLACEBO_SEED = 7


def causal_top_quintile(ratios, win_max=WIN_MAX, win_min=WIN_MIN, pct=PCT):
    """Causal rolling percentile flag: True iff ratios[i] > pct-th percentile of previous win_max sessions (at least win_min)."""
    r = np.asarray(ratios, float)
    n = len(r)
    flags = np.zeros(n, dtype=bool)
    for i in range(win_min, n):
        prev = r[max(0, i - win_max):i]
        prev = prev[np.isfinite(prev)]
        if len(prev) >= win_min and np.isfinite(r[i]):
            flags[i] = bool(r[i] > np.percentile(prev, pct))
    return flags


def run_path_guarded(pnl, big_seq, cushion_cutoff=CUSHION_CUTOFF):
    """Line-for-line mirror of PR.run_path(pnl, 0.0, False) that checks the guard before each session.
    If cushion_cutoff is not None: fires when cushion < cushion_cutoff AND big_seq[i].
    If cushion_cutoff is None: fires whenever big_seq[i] is True (no cushion condition).
    Returns (outcome, used, path_fired, guarded_base_list)."""
    bal, best = 0.0, 0.0
    path_fired = False
    guarded_base = []
    for i, (x, big) in enumerate(zip(pnl, big_seq)):
        cushion = bal - (best - LIMIT)
        if big and (cushion_cutoff is None or cushion < cushion_cutoff):
            path_fired = True
            guarded_base.append(float(x))
            x_eff = 0.0
        else:
            x_eff = float(x)
        bal += x_eff
        if bal <= best - LIMIT:
            return -1, i + 1, path_fired, guarded_base
        if bal >= TARGET:
            return 1, i + 1, path_fired, guarded_base
        best = max(best, bal)
    return 0, len(pnl), path_fired, guarded_base


def race_guarded(x, big_flag, horizon=HORIZON, rng=None, cushion_cutoff=CUSHION_CUTOFF, guard_on=True):
    """Line-for-line mirror of NP.race(x, horizon, rng) carrying each drawn session's big-day flag and applying the guard."""
    if rng is None:
        rng = np.random.default_rng(SEED)
    x = np.asarray(x, float)
    big = np.asarray(big_flag, bool)
    assert len(x) == len(big)
    L = len(x)
    nb = -(-horizon // BLOCK)
    out = np.zeros(PATHS)
    used = np.zeros(PATHS)
    fired = np.zeros(PATHS, dtype=bool)
    g_sum = 0.0
    g_cnt = 0
    for k in range(PATHS):
        st = rng.integers(0, L - BLOCK + 1, nb)
        seq = np.concatenate([x[s:s + BLOCK] for s in st])[:horizon]
        if guard_on:
            bseq = np.concatenate([big[s:s + BLOCK] for s in st])[:horizon]
            o, u, pf, gb = run_path_guarded(seq, bseq, cushion_cutoff=cushion_cutoff)
            out[k], used[k], fired[k] = o, u, pf
            if gb:
                g_sum += sum(gb)
                g_cnt += len(gb)
        else:
            out[k], used[k] = PR.run_path(seq, 0.0, False)
    return dict(
        passed=round(float((out == 1).mean()), 4),
        failed=round(float((out == -1).mean()), 4),
        undecided=round(float((out == 0).mean()), 4),
        passed_raw=float((out == 1).mean()),
        failed_raw=float((out == -1).mean()),
        undecided_raw=float((out == 0).mean()),
        fired_share=float(fired.mean()),
        guarded_days_count=int(g_cnt),
        guarded_days_mean_usd=float(g_sum / g_cnt) if g_cnt > 0 else None,
        median_sessions_to_pass=float(np.median(used[out == 1])) if (out == 1).any() else None,
    )


def world_series(ser):
    """Build measured, quarter, and no-edge session dollar arrays from per-seat arrays (matching SB.book_rows)."""
    meas = sum(ser.values())
    q = sum(SB.quarter(v) for v in ser.values())
    ne = sum(SB.no_edge(v) for v in ser.values())
    return dict(measured=meas, quarter=q, no_edge=ne)


def eval_book(worlds, big_flag, cushion_cutoff=CUSHION_CUTOFF, guard_on=True):
    """Run race_guarded on measured, quarter, and no_edge worlds with identical NP.SEED."""
    res = {}
    for wname in ('measured', 'quarter', 'no_edge'):
        res[wname] = race_guarded(
            worlds[wname], big_flag, HORIZON, np.random.default_rng(SEED),
            cushion_cutoff=cushion_cutoff, guard_on=guard_on,
        )
    return res


def load_nq_overnight_and_prior_close(days):
    """Read stitched_1m_NQ.parquet in yearly chunks with parquet filters (nothing after MAX_READ).
    Returns DataFrame indexed by days with columns: on_range, prior_close."""
    lo_read = days.min() - pd.Timedelta(days=10)
    hi_read = min(days.max(), MAX_READ)
    assert hi_read <= MAX_READ
    chunks_on, chunks_rth = [], []
    for y in range(lo_read.year, hi_read.year + 1):
        ylo = max(lo_read, pd.Timestamp(f'{y}-01-01'))
        yhi = min(hi_read, pd.Timestamp(f'{y}-12-31'))
        if ylo > yhi:
            continue
        d = pd.read_parquet(
            NQ_PARQUET,
            columns=['high', 'low', 'close', 'trade_date'],
            filters=[('trade_date', '>=', ylo), ('trade_date', '<=', yhi)],
        )
        et = d.index.tz_convert('America/New_York')
        hm = et.hour * 60 + et.minute
        on = d[(hm >= 18 * 60) | (hm < 9 * 60 + 30)]
        chunks_on.append(on.groupby('trade_date').agg(on_hi=('high', 'max'), on_lo=('low', 'min')))
        rth = d[(hm >= 9 * 60 + 30) & (hm < 16 * 60)]
        chunks_rth.append(rth.groupby('trade_date').agg(rth_close=('close', 'last')))
    on_df = pd.concat(chunks_on).sort_index()
    on_df = on_df[~on_df.index.duplicated(keep='last')]
    on_df['on_range'] = on_df['on_hi'] - on_df['on_lo']

    rth_df = pd.concat(chunks_rth).sort_index()
    rth_df = rth_df[~rth_df.index.duplicated(keep='last')]
    prior_close_df = pd.merge_asof(
        pd.DataFrame({'day': days}),
        rth_df.reset_index().rename(columns={'trade_date': 'c_date', 'rth_close': 'prior_close'}),
        left_on='day', right_on='c_date', direction='backward', allow_exact_matches=False,
    ).set_index('day')

    out = pd.DataFrame(index=days)
    out['on_range'] = on_df.reindex(days)['on_range'].to_numpy(float)
    out['prior_close'] = prior_close_df['prior_close'].to_numpy(float)
    return out


def load_prior_vxn(days):
    """Load strictly prior VXN close from scratch/iv/iv_daily_VXN.csv (filtered <= MAX_READ)."""
    vxn = pd.read_csv(VXN_CSV)
    vxn['trade_date'] = pd.to_datetime(vxn['trade_date'])
    vxn = vxn[vxn['trade_date'] <= MAX_READ].sort_values('trade_date')
    m = pd.merge_asof(
        pd.DataFrame({'day': days}),
        vxn[['trade_date', 'close']].rename(columns={'trade_date': 'v_date', 'close': 'prior_vxn'}),
        left_on='day', right_on='v_date', direction='backward', allow_exact_matches=False,
    )
    return m['prior_vxn'].to_numpy(float)


def log_look():
    mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk):
        lk = dict(
            family=FAMILY,
            dataWindow='2016-10-10..2025-05-05 NQ (+ ES closes for close rule, VXN for beside variant); nothing after 2025-05-16',
            kind='EXPLORE',
            tests=0,
            script=SCRIPT,
            prereg=PREREG,
            claimSlug=CLAIM,
            ref=REF,
            label='Row 532: drawdown guard (cushion < $1,000 and overnight range/ADR > 80th pct) on the 5-seat 50K race, in-sample (0 counted tests)',
        )
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged: ' + r.stderr[-300:]
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    return int(open(mk).read().strip())


def run():
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'result.json')
    assert not os.path.exists(rp), 'already run'
    look = log_look()
    print('look', look)

    # 1. Load book (row 509 plain 4 seats) + gap seat (exactly as seat_book_gap.py builds it)
    sv = pd.read_parquet(os.path.join(SB.OUT, 'sessions.parquet'))
    ref_cb = json.load(open(os.path.join(SB.CB_OUT, 'result.json')))
    ref_gap = json.load(open(os.path.join(SB.OUT.replace('seat_book_today', 'seat_book_gap'), 'result.json')))
    now = float(ref_cb['rth_adr20_next'])
    days = pd.DatetimeIndex(pd.to_datetime(sv['day']))
    adr_s = sv['adr'].to_numpy(float)
    sess_set = set(days)
    assert days.max() <= MAX_READ and len(days) == 2132

    g, F, idx, gdays, sp = AG.setup('NQ')
    A = NB.adr20(g, F)
    z, cut = AG.pct_cut(g, idx, A)
    O, C, K = GP.preopen('NQ', g['days'][idx])
    b = GP.book(g, idx, A, O, C, 570, 'T3', cut)
    b = b[b['day'].isin(sess_set)].reset_index(drop=True)
    tr = SG.gap_trades(g, idx, A, b, sp['tick'])
    gap = SG.usd_series(tr, days, adr_s, now)

    ser = {k: sv[f'{k}_usd_plain'].to_numpy(float) for k in SB.SEATS}
    ser['gap'] = gap
    worlds = world_series(ser)

    # 2. Gate 1: guard OFF must reproduce row 509 + gap to 4 decimals in measured and quarter
    base = eval_book(worlds, np.zeros(len(days), dtype=bool), guard_on=False)
    pub_plain = ref_gap['books']['plain']['book_gap']
    for wname, rkey in (('measured', 'race_measured'), ('quarter', 'race_quarter'), ('no_edge', 'race_no_edge')):
        got = [base[wname]['passed'], base[wname]['failed'], base[wname]['undecided']]
        pub = [round(v, 4) for v in pub_plain[rkey]]
        diff = max(abs(a - b_) for a, b_ in zip(got, pub))
        ok = diff <= 1e-4
        print(f"GATE 1 ({wname}): {'PASS' if ok else 'FAIL'} got={got} pub={pub} max_diff={diff:.6f}")
        if not ok and wname in ('measured', 'quarter'):
            sys.exit(f'hard stop: Gate 1 failed on {wname}')

    # 3. Big-day flag: overnight range / adr > 80th pct of previous 250 sessions (at least 120)
    nq = load_nq_overnight_and_prior_close(days)
    assert not nq['on_range'].isna().any() and not nq['prior_close'].isna().any()
    on_ratio = nq['on_range'].to_numpy(float) / adr_s
    big_flag = causal_top_quintile(on_ratio)
    flag_rate = float(big_flag.mean())
    print(f"Big-day flag: {int(big_flag.sum())} / {len(big_flag)} ({flag_rate:.4%})")

    # 4. Main guard run
    guard = eval_book(worlds, big_flag, cushion_cutoff=CUSHION_CUTOFF, guard_on=True)
    for wname in ('measured', 'quarter', 'no_edge'):
        b_ = base[wname]
        g_ = guard[wname]
        print(
            f"  {wname:8s} | base {b_['passed']:.4f}/{b_['failed']:.4f}/{b_['undecided']:.4f} "
            f"| guard {g_['passed']:.4f}/{g_['failed']:.4f}/{g_['undecided']:.4f} "
            f"| fired_paths {g_['fired_share']:.2%} | guarded_mean ${g_['guarded_days_mean_usd']:+.2f}"
        )

    # 5. Reading rule (a)
    verdict_a, nums_a = SB.reading(
        dict(
            measured=[base['measured']['passed_raw'], base['measured']['failed_raw'], base['measured']['undecided_raw']],
            quarter=[base['quarter']['passed_raw'], base['quarter']['failed_raw'], base['quarter']['undecided_raw']],
        ),
        dict(
            measured=[guard['measured']['passed_raw'], guard['measured']['failed_raw'], guard['measured']['undecided_raw']],
            quarter=[guard['quarter']['passed_raw'], guard['quarter']['failed_raw'], guard['quarter']['undecided_raw']],
        ),
    )
    print(f"Reading (a): {verdict_a} {nums_a}")

    # 6. Placebo (b): 500 draws, seed 7, random flag at the same rate
    rng_p = np.random.default_rng(PLACEBO_SEED)
    placebo_pass = np.zeros(PLACEBO_DRAWS)
    for d in range(PLACEBO_DRAWS):
        rf = rng_p.permutation(big_flag)
        pr = race_guarded(worlds['measured'], rf, HORIZON, np.random.default_rng(SEED), cushion_cutoff=CUSHION_CUTOFF, guard_on=True)
        placebo_pass[d] = pr['passed_raw']
    placebo_share = float((guard['measured']['passed_raw'] >= placebo_pass).mean())
    ok_b = placebo_share >= 0.90
    final_verdict = 'SUPPORTED ON PAPER' if (verdict_a == 'SUPPORTED ON PAPER' and ok_b) else 'NOT SUPPORTED'
    print(f"Placebo (b): guard {guard['measured']['passed_raw']:.4f} >= {placebo_share:.2%} of 500 draws (p50={np.median(placebo_pass):.4f}, p90={np.quantile(placebo_pass, 0.9):.4f}) -> {final_verdict}")

    # 7. Beside variants (not judged)
    prior_vxn = load_prior_vxn(days)
    assert not np.isnan(prior_vxn).any()
    implied_ratio = (prior_vxn / 100.0 / np.sqrt(252.0)) * nq['prior_close'].to_numpy(float) / adr_s
    implied_flag = causal_top_quintile(implied_ratio)

    beside = {
        'cushion_750': eval_book(worlds, big_flag, cushion_cutoff=750.0, guard_on=True),
        'cushion_1250': eval_book(worlds, big_flag, cushion_cutoff=1250.0, guard_on=True),
        'big_day_no_cushion': eval_book(worlds, big_flag, cushion_cutoff=None, guard_on=True),
        'implied_move_vxn': eval_book(worlds, implied_flag, cushion_cutoff=CUSHION_CUTOFF, guard_on=True),
    }
    for nm, br in beside.items():
        m_ = br['measured']
        q_ = br['quarter']
        print(f"Beside {nm:20s}: meas {m_['passed']:.4f}/{m_['failed']:.4f}/{m_['undecided']:.4f} (fired {m_['fired_share']:.2%}, mean ${m_['guarded_days_mean_usd']:+.2f}) | qtr {q_['passed']:.4f}/{q_['failed']:.4f}/{q_['undecided']:.4f}")

    script_sha = hashlib.sha256(open(os.path.join(REPO, SCRIPT), 'rb').read()).hexdigest()[:16]
    res = dict(
        look=look,
        script=SCRIPT,
        script_sha256_16=script_sha,
        sessions=int(len(days)),
        big_day_count=int(big_flag.sum()),
        big_day_rate=flag_rate,
        implied_flag_count=int(implied_flag.sum()),
        implied_flag_rate=float(implied_flag.mean()),
        gate1_pub_plain=pub_plain,
        base=base,
        guard=guard,
        reading_a=dict(verdict=verdict_a, **nums_a),
        placebo=dict(
            draws=PLACEBO_DRAWS,
            seed=PLACEBO_SEED,
            share_ge=placebo_share,
            median=float(np.median(placebo_pass)),
            p90=float(np.quantile(placebo_pass, 0.90)),
            max=float(placebo_pass.max()),
            min=float(placebo_pass.min()),
        ),
        final_verdict=final_verdict,
        beside=beside,
    )
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    print('saved', rp, 'script_sha256_16', script_sha)


def selftest():
    ok = []

    def chk(nm, c):
        ok.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + nm)

    # 1. Guard-off mirror equals NP.race on a random series
    rng_s = np.random.default_rng(123)
    x = rng_s.normal(50.0, 400.0, size=500)
    ref = NP.race(x, HORIZON, np.random.default_rng(SEED))
    got = race_guarded(x, np.ones(len(x), dtype=bool), HORIZON, np.random.default_rng(SEED), guard_on=False)
    chk(
        'guard-off mirror equals NP.race',
        abs(got['passed_raw'] - ref['passed']) < 1e-12
        and abs(got['failed_raw'] - ref['failed']) < 1e-12
        and abs(got['undecided_raw'] - ref['undecided']) < 1e-12,
    )

    # 2. Cushion is computed before the session (starts at 2000; after -1200 loss, cushion is 800 < 1000 so next big day is guarded)
    pnl = np.array([-1200.0, -900.0, 100.0])
    big = np.array([True, True, False])
    # Day 0: cushion=2000 >= 1000 -> NOT guarded -> bal=-1200, best=0, cushion becomes 800.
    # Day 1: cushion=800 < 1000 AND big=True -> GUARDED -> x_eff=0, bal stays -1200 (would have failed at -2100!).
    # Day 2: bal=-1100 -> undecided (0), 3 sessions used, guarded_base=[-900.0].
    o, u, pf, gb = run_path_guarded(pnl, big, cushion_cutoff=1000.0)
    chk('cushion computed before session (day 0 not guarded, day 1 guarded saves path)', o == 0 and u == 3 and pf and gb == [-900.0])

    # 3. Big-day flag is causal (current session excluded from its own percentile)
    ratios = np.ones(130)
    ratios[120] = 100.0  # spike at 120: prior 120 values are all 1.0 -> 80th pct is 1.0 -> 120 IS flagged
    ratios[121] = 2.0    # at 121: prior 121 values have 120 ones and 1 hundred -> 80th pct is still 1.0 -> 2.0 > 1.0 flagged
    # Now test: if 120's own 100.0 were included in its own window, 80th pct of [1]*120 + [100] is still 1.0;
    # better test: 120 values where 97 are 1.0 and 23 are 10.0 (80th pct of 120 values is ~1.0; if 120th value 10.0 is excluded vs included):
    r_test = np.array([1.0] * 96 + [10.0] * 24 + [10.0])  # 120 prior: 96 ones (80%), 24 tens -> np.percentile(120, 80) = 1.0 + 0.8*(1-1)... wait: index 0.8*119 = 95.2 -> 1.0 + 0.2*(10-1) = 2.8!
    # Put 97 ones, 23 tens -> 0.8*119 = 95.2 -> 1.0; if current (10.0) were included: 97 ones, 24 tens (121 items, 0.8*120 = 96 -> 1.0).
    # Simplest exact test: 120 prior values = [1.0]*120, current = 1.0 -> NOT > 1.0. Change current to 10.0 -> flagged, AND changing current from 1.0 to 1e9 does not change any other day's threshold beyond its own inclusion in future windows.
    r_a = np.concatenate([np.ones(120), [5.0], np.ones(10)])
    r_b = np.concatenate([np.ones(120), [500.0], np.ones(10)])
    f_a = causal_top_quintile(r_a)
    f_b = causal_top_quintile(r_b)
    chk('big-day flag is causal (current excluded from own percentile)', bool(f_a[120]) is True and bool(f_b[120]) is True and np.array_equal(f_a[:120], np.zeros(120, bool)))
    # Even sharper: 96 ones, 24 tens, then 2.81 at index 120: prior 80th pct is 2.80 -> 2.81 > 2.80 (True). If 2.81 were included, 80th pct of 121 items (96 ones, 1 at 2.81, 24 tens) at idx 96.0 is 2.81 -> 2.81 > 2.81 would be False!
    r_sharp = np.array([1.0] * 96 + [10.0] * 24 + [2.81])
    chk('big-day flag strictly excludes current session from own 80th pct', bool(causal_top_quintile(r_sharp)[120]) is True)

    # 4. Guard zeroes every seat on a guarded day (combined sum of 5 seats becomes 0, not e.g. only 1 seat zeroed)
    s1 = np.array([-1500.0, -300.0])
    s2 = np.array([0.0, -400.0])
    s3 = np.array([0.0, -500.0])
    # Day 0: -1500 -> cushion=500 < 1000. Day 1: total base = -1200; if all zeroed -> bal=-1500 (undecided).
    o4, _, pf4, gb4 = run_path_guarded(s1 + s2 + s3, np.array([False, True]), cushion_cutoff=1000.0)
    chk('guard zeroes every seat on a guarded day', o4 == 0 and pf4 and gb4 == [-1200.0])

    # 5. Placebo permutation keeps the exact flag rate
    bf = np.array([True] * 37 + [False] * 163)
    rf = np.random.default_rng(PLACEBO_SEED).permutation(bf)
    chk('placebo keeps exact flag rate', int(rf.sum()) == int(bf.sum()) and abs(rf.mean() - bf.mean()) < 1e-12)

    print(f'{sum(ok)} of {len(ok)} pass')
    sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
