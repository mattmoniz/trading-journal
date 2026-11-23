"""Post-stop cooldown and consecutive-stop halt test (docs/POST_STOP_COOLDOWN_PREREG_20261123.md).

Implements the frozen preregistration:
  Populations:
    P1: Liquidity pull taken onsets with net_stop25 * $2 (1 MNQ):
        - Explore block: 9,116 taken onsets (2023-04-10..2025-05-16) from vacuum_sim
        - Forward-style table block: vacuum_live_events taken=true (2026-11-09..2026-11-20)
        - Sealed window 2025-05-17..2026-06-14 is strictly excluded / never read.
    P2: Pooled MARKET_MECHANICS fires from fire_sim_outcomes.parquet (LIVE band,
        2026-07-09..2026-11-20, leaderboard.load_clean_sim_data filters).
  Arms (sequential one-position-at-a-time per (session_date, family, track)):
    BASE, COOL_1 (1*M), COOL_2 (2*M), HALT_2 (2 consecutive stops in session).
    M = causal rolling median holding time (min) of stopped trades in the 60 prior
    sessions of the same (family, track). First 60 sessions are warm-up (excluded).
  Tests (6 total, Holm m=6, B=10,000, seed=20261123):
    COOL_1 - BASE, COOL_2 - BASE, HALT_2 - BASE on P1 and P2.
"""
import os
import sys
import json
import math
import subprocess
import collections
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'

SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
WARMUP_SESSIONS = 60
BOOT_B = 10000
BOOT_SEED = 20261123
ALPHA_ONE_SIDED = 0.025
MDE80_Z = 1.959963984540054 + 0.8416212335729143  # z_{0.975} + z_{0.80} = 2.801585


def is_sealed(date_str):
    return SEALED_START <= str(date_str)[:10] <= SEALED_END


def simulate_session_track(events, arm, m_min=None, random_skip_indices=None):
    """Simulate one (session_date, family, track) sequentially with 1 open position.

    events: list of dicts sorted by (entry_s, seq_id), each with:
      - entry_s: float (seconds since session open)
      - exit_s: float (seconds since session open)
      - dollars: float
      - stopped: bool
    arm: 'BASE' | 'COOL_1' | 'COOL_2' | 'HALT_2' | 'PLACEBO'
    m_min: float or None (median holding time in minutes of prior 60 sessions' stops)
    random_skip_indices: set of indices into slot-allowed events to skip (for PLACEBO)

    Returns (taken_list, n_slot_allowed, n_skipped_by_brake).
    """
    taken = []
    busy_until = -1e18
    cool_until = None
    consec_stops = 0
    n_slot_allowed = 0
    n_skipped_by_brake = 0

    for ev in events:
        if ev['entry_s'] < busy_until:
            continue
        slot_idx = n_slot_allowed
        n_slot_allowed += 1

        skip = False
        if arm == 'HALT_2' and consec_stops >= 2:
            skip = True
        elif arm in ('COOL_1', 'COOL_2') and cool_until is not None and ev['entry_s'] < cool_until:
            skip = True
        elif arm == 'PLACEBO' and random_skip_indices is not None and slot_idx in random_skip_indices:
            skip = True

        if skip:
            n_skipped_by_brake += 1
            continue

        # Event is taken -> occupies the single position slot until exit_s
        taken.append(ev)
        busy_until = ev['exit_s']
        if ev['stopped']:
            consec_stops += 1
            if arm in ('COOL_1', 'COOL_2') and m_min is not None:
                mult = 1.0 if arm == 'COOL_1' else 2.0
                cool_until = ev['exit_s'] + mult * m_min * 60.0
        else:
            consec_stops = 0

    return taken, n_slot_allowed, n_skipped_by_brake


def run_population(events_df, arm, warmup_sessions=WARMUP_SESSIONS):
    """Run sequential simulation across all sessions in events_df for a given arm.

    events_df columns required:
      session_date, family, track, entry_s, exit_s, dollars, stopped
    Returns:
      daily_pnl: dict {session_date: float} for post-warmup sessions
      track_daily_pnl: dict {(session_date, track): float} for post-warmup sessions
      skip_counts: dict {(session_date, family, track): (n_slot_allowed, n_skipped)}
      meta: dict with n_sessions_total, n_sessions_post, n_taken, n_stops, missing_m_stops
    """
    if len(events_df) == 0:
        return {}, {}, {}, dict(n_sessions_total=0, n_sessions_post=0, n_taken=0, n_stops=0, missing_m_stops=0)

    sessions = sorted(events_df['session_date'].unique())
    # Verify no sealed dates leaked in
    for d in sessions:
        if is_sealed(d):
            raise ValueError(f'Sealed date encountered: {d}')

    # Group events by (session_date, family, track)
    grouped = collections.defaultdict(list)
    fam_tracks = sorted({(r['family'], r['track']) for _, r in events_df[['family', 'track']].drop_duplicates().iterrows()})
    for idx, r in events_df.sort_values(['session_date', 'family', 'track', 'entry_s', 'seq_id']).iterrows():
        grouped[(r['session_date'], r['family'], r['track'])].append(dict(
            entry_s=float(r['entry_s']),
            exit_s=float(r['exit_s']),
            dollars=float(r['dollars']),
            stopped=bool(r['stopped']),
        ))

    # Rolling 60-session history of stopped holding times (minutes) per (family, track)
    stop_hist = {ft: collections.deque(maxlen=warmup_sessions) for ft in fam_tracks}
    daily_pnl = {}
    track_daily_pnl = {}
    skip_counts = {}
    n_taken_post = 0
    n_stops_post = 0
    missing_m_stops = 0

    for s_idx, d in enumerate(sessions):
        is_post = s_idx >= warmup_sessions
        if is_post:
            daily_pnl[d] = 0.0
            for tr in sorted({ft[1] for ft in fam_tracks}):
                track_daily_pnl[(d, tr)] = 0.0

        for fam, tr in fam_tracks:
            evs = grouped.get((d, fam, tr), [])
            # Compute causal M from up to 60 prior sessions ONLY (never current day)
            prior_stops = [hm for sess_stops in stop_hist[(fam, tr)] for hm in sess_stops]
            m_min = float(np.median(prior_stops)) if prior_stops else None

            if is_post and arm in ('COOL_1', 'COOL_2') and m_min is None:
                missing_m_stops += sum(1 for e in evs if e['stopped'])

            taken, n_slot, n_skip = simulate_session_track(evs, arm, m_min=m_min)
            sess_stop_mins = [(e['exit_s'] - e['entry_s']) / 60.0 for e in taken if e['stopped']]
            stop_hist[(fam, tr)].append(sess_stop_mins)

            if is_post:
                pnl = sum(e['dollars'] for e in taken)
                daily_pnl[d] += pnl
                track_daily_pnl[(d, tr)] += pnl
                skip_counts[(d, fam, tr)] = (n_slot, n_skip)
                n_taken_post += len(taken)
                n_stops_post += len(sess_stop_mins)

    meta = dict(
        n_sessions_total=len(sessions),
        n_sessions_post=max(0, len(sessions) - warmup_sessions),
        n_taken=n_taken_post,
        n_stops=n_stops_post,
        missing_m_stops=missing_m_stops,
    )
    return daily_pnl, track_daily_pnl, skip_counts, meta


def run_placebo(events_df, skip_counts, warmup_sessions=WARMUP_SESSIONS, reps=200, seed=BOOT_SEED):
    """Day-block placebo (cv-007): skip the exact same number of slot-allowed events
    per (session_date, family, track) at random, averaged over `reps` realizations."""
    sessions = sorted(events_df['session_date'].unique())
    post_sessions = sessions[warmup_sessions:]
    if not post_sessions:
        return {}

    grouped = collections.defaultdict(list)
    fam_tracks = sorted({(r['family'], r['track']) for _, r in events_df[['family', 'track']].drop_duplicates().iterrows()})
    for _, r in events_df.sort_values(['session_date', 'family', 'track', 'entry_s', 'seq_id']).iterrows():
        if r['session_date'] in post_sessions:
            grouped[(r['session_date'], r['family'], r['track'])].append(dict(
                entry_s=float(r['entry_s']),
                exit_s=float(r['exit_s']),
                dollars=float(r['dollars']),
                stopped=bool(r['stopped']),
            ))

    rng = np.random.default_rng(seed)
    placebo_daily = {d: 0.0 for d in post_sessions}
    for d in post_sessions:
        for fam, tr in fam_tracks:
            evs = grouped.get((d, fam, tr), [])
            n_slot, n_skip = skip_counts.get((d, fam, tr), (0, 0))
            if not evs:
                continue
            if n_skip == 0:
                taken, _, _ = simulate_session_track(evs, 'BASE')
                placebo_daily[d] += sum(e['dollars'] for e in taken)
                continue
            tot = 0.0
            for _ in range(reps):
                # Choose n_skip indices from [0, n_slot) at random
                k = min(n_skip, n_slot)
                chosen = set(rng.choice(n_slot, size=k, replace=False).tolist()) if k > 0 else set()
                taken, _, _ = simulate_session_track(evs, 'PLACEBO', random_skip_indices=chosen)
                tot += sum(e['dollars'] for e in taken)
            placebo_daily[d] += tot / reps
    return placebo_daily


def bootstrap_diff(diff_series, B=BOOT_B, seed=BOOT_SEED):
    """Day-block bootstrap of mean daily $ difference (arm - BASE)."""
    x = np.asarray(diff_series, dtype=float)
    n = len(x)
    if n < 2:
        return dict(n_days=n, mean=float(np.mean(x)) if n else 0.0, se=float('nan'), mde80=float('nan'),
                    p_one_sided=1.0, ci95_lo=float('nan'), ci95_hi=float('nan'), boot_means=np.zeros(B))
    mean = float(np.mean(x))
    se = float(np.std(x, ddof=1) / math.sqrt(n))
    mde80 = MDE80_Z * se
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(B, n))
    boot_means = x[idx].mean(axis=1)
    p_one = float((1 + np.sum(boot_means <= 0.0)) / (B + 1))
    ci95_lo = float(np.percentile(boot_means, 2.5))
    ci95_hi = float(np.percentile(boot_means, 97.5))
    return dict(n_days=n, mean=mean, se=se, mde80=mde80, p_one_sided=p_one,
                ci95_lo=ci95_lo, ci95_hi=ci95_hi, boot_means=boot_means)


def holm_adjust(tests, alpha=ALPHA_ONE_SIDED):
    """Apply Holm step-down procedure across `m` tests (one-sided alpha=0.025)."""
    m = len(tests)
    order = sorted(range(m), key=lambda i: tests[i]['p_one_sided'])
    passed_all_prev = True
    for rank, idx in enumerate(order):
        adj_alpha = alpha / (m - rank)
        holm_p = min(1.0, tests[idx]['p_one_sided'] * (m - rank))
        # Ensure monotonicity of Holm-adjusted p-values
        if rank > 0:
            prev_idx = order[rank - 1]
            holm_p = max(holm_p, tests[prev_idx]['holm_p'])
        tests[idx]['holm_alpha'] = adj_alpha
        tests[idx]['holm_p'] = holm_p
        bm = tests[idx]['boot_means']
        tests[idx]['holm_lo'] = float(np.percentile(bm, 100.0 * adj_alpha))
        is_sig = passed_all_prev and (tests[idx]['p_one_sided'] <= adj_alpha)
        passed_all_prev = is_sig
        tests[idx]['holm_pass'] = is_sig


def top5_share(diff_series):
    x = np.abs(np.asarray(diff_series, dtype=float))
    tot = float(np.sum(x))
    if tot <= 1e-12:
        return 0.0
    return float(np.sum(np.sort(x)[::-1][:5]) / tot)


def load_p1_explore():
    """Load the 9,116 taken explore liquidity-pull onsets (2023-04-10..2025-05-16)."""
    vac_dir = os.path.join(MAIN_ROOT, 'scripts', 'vacuum_sim')
    if vac_dir not in sys.path:
        sys.path.insert(0, vac_dir)
    import unified_exit_lock as U

    rows = []
    for seq_id, e in enumerate(U.vacuum_onsets(apply_lock=True)):
        d = e['date']
        if is_sealed(d):
            continue
        net_pts, stopped, _, ex_bar = U.sim_exit_at(
            e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None, with_bar=True
        )
        entry_s = float(e['en'][e['a']])
        exit_s = float(e['en'][ex_bar])
        tr = 'RTH' if e['pop'] == 'V_RTH' else 'GBX'
        rows.append(dict(
            session_date=d,
            family='VACUUM',
            track=tr,
            entry_s=entry_s,
            exit_s=exit_s,
            dollars=2.0 * float(net_pts),
            stopped=bool(stopped),
            seq_id=seq_id,
        ))
    return pd.DataFrame(rows)


def load_p1_live_table():
    """Read-only SELECT of vacuum_live_events (taken=true, outside sealed, <= 2026-11-20)."""
    tell_dir = os.path.join(MAIN_ROOT, 'scripts', 'amt_tell_live')
    if tell_dir not in sys.path:
        sys.path.insert(0, tell_dir)
    import persist
    conn = persist.connect()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, trade_date::text, track, bar_end_sec::float, net_stop25::float, exit_note, sh_held_min::float
        FROM vacuum_live_events
        WHERE taken = true
          AND trade_date <= '2026-11-20'
          AND NOT (trade_date BETWEEN '2025-05-17' AND '2026-06-14')
        ORDER BY trade_date, bar_end_sec, id
    """)
    rows = cur.fetchall()
    conn.close()
    return rows


def load_p2_mm():
    """Load P2 pooled MARKET_MECHANICS fires via leaderboard.load_clean_sim_data."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import leaderboard as lb

    # Populate SIM_FORWARD_TEST cache from MAIN_ROOT where node_modules lives (cv-038)
    r = subprocess.check_output(
        ['node', '--input-type=module', '-e',
         "import { SIM_FORWARD_TEST } from './server/services/setupEligibility.js'; console.log(JSON.stringify([...SIM_FORWARD_TEST.entries()]));"],
        cwd=MAIN_ROOT, text=True
    )
    lb._SIM_FORWARD_CACHE = json.loads(r.strip().splitlines()[-1])

    sim_path = os.path.join(MAIN_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
    fires_path = os.path.join(MAIN_ROOT, 'scratch', 'fire_sim', 'fires.parquet')
    d = lb.load_clean_sim_data(sim_path, fires_path)
    df = d['simulable_df']
    mm = df[(df['kind'] == 'MARKET_MECHANICS') & (df['session_date'].astype(str) >= '2026-07-09') & (df['session_date'].astype(str) <= '2026-11-20')].copy()
    mm = mm[~mm['session_date'].astype(str).apply(is_sealed)].copy()

    # Keep filled fires for sequential slot simulation; unfilled fires contribute $0 and never open a slot
    filled = mm[mm['filled_LIVE'] == True].copy()
    all_sessions = sorted(mm['session_date'].astype(str).unique())

    rows = []
    for _, row in filled.iterrows():
        rows.append(dict(
            session_date=str(row['session_date']),
            family=str(row['mm_family'] or row['bet_class'] or 'UNKNOWN'),
            track=str(row['session']),
            entry_s=float(row['t_entry_LIVE']),
            exit_s=float(row['t_exit_LIVE']),
            dollars=float(row['dollars_LIVE']),
            stopped=(str(row['outcome_LIVE']) == 'STOP_HIT'),
            seq_id=int(row['id']),
        ))
    return pd.DataFrame(rows), all_sessions, len(mm), len(filled)


def main():
    print('=== POST-STOP COOLDOWN & CONSECUTIVE-STOP HALT (J37) ===')
    print('Prereg: docs/POST_STOP_COOLDOWN_PREREG_20261123.md | Sealed: 2025-05-17..2026-06-14 (excluded)')

    # 1. Load data
    p1_df = load_p1_explore()
    p1_live_rows = load_p1_live_table()
    p2_df, p2_all_sessions, p2_n_total, p2_n_filled = load_p2_mm()

    print(f'\n[Data Sources]')
    print(f'  P1 explore (vacuum_onsets apply_lock=True): {len(p1_df)} taken onsets, '
          f'{p1_df["session_date"].min()}..{p1_df["session_date"].max()} ({p1_df["session_date"].nunique()} sessions)')
    if p1_live_rows:
        live_dates = sorted({r[1] for r in p1_live_rows})
        print(f'  P1 live table (vacuum_live_events taken=true, <=2026-11-20): {len(p1_live_rows)} rows, '
              f'{live_dates[0]}..{live_dates[-1]} ({len(live_dates)} sessions; < 60-session warmup -> 0 post-warmup sessions)')
    print(f'  P2 MM (fire_sim_outcomes LIVE band): {p2_n_total} clean simulable fires ({p2_n_filled} filled), '
          f'{p2_all_sessions[0]}..{p2_all_sessions[-1]} ({len(p2_all_sessions)} sessions)')

    # 2. Run arms on P1 and P2
    arms = ('BASE', 'COOL_1', 'COOL_2', 'HALT_2')
    pops = {'P1': p1_df, 'P2': p2_df}
    results = {}
    for pop_name, df in pops.items():
        results[pop_name] = {}
        for arm in arms:
            daily, track_daily, skips, meta = run_population(df, arm, warmup_sessions=WARMUP_SESSIONS)
            results[pop_name][arm] = dict(daily=daily, track_daily=track_daily, skips=skips, meta=meta)
        bmeta = results[pop_name]['BASE']['meta']
        print(f'\n[{pop_name} Post-Warmup Summary] total_sessions={bmeta["n_sessions_total"]}, '
              f'warmup={WARMUP_SESSIONS}, post_warmup_sessions={bmeta["n_sessions_post"]}, '
              f'BASE taken={bmeta["n_taken"]}, stops={bmeta["n_stops"]}')
        for arm in ('COOL_1', 'COOL_2', 'HALT_2'):
            am = results[pop_name][arm]['meta']
            print(f'  {arm:6s}: taken={am["n_taken"]}, stops={am["n_stops"]}, missing_M_stops={am["missing_m_stops"]}')

    # 3. Compute the 6 pre-registered tests (MDE80 printed BEFORE result)
    tests = []
    for idx, (pop_name, arm) in enumerate([
        ('P1', 'COOL_1'), ('P1', 'COOL_2'), ('P1', 'HALT_2'),
        ('P2', 'COOL_1'), ('P2', 'COOL_2'), ('P2', 'HALT_2'),
    ]):
        base_d = results[pop_name]['BASE']['daily']
        arm_d = results[pop_name][arm]['daily']
        dates = sorted(base_d.keys())
        diffs = np.array([arm_d[d] - base_d[d] for d in dates], dtype=float)
        half = len(dates) // 2
        h1_mean = float(np.mean(diffs[:half]))
        h2_mean = float(np.mean(diffs[half:]))

        boot = bootstrap_diff(diffs, B=BOOT_B, seed=BOOT_SEED + idx)
        plac_d = run_placebo(pops[pop_name], results[pop_name][arm]['skips'], warmup_sessions=WARMUP_SESSIONS, reps=200, seed=BOOT_SEED + 100 + idx)
        plac_diffs = np.array([plac_d[d] - base_d[d] for d in dates], dtype=float)
        plac_mean = float(np.mean(plac_diffs))

        tests.append(dict(
            pop=pop_name,
            arm=arm,
            dates=dates,
            diffs=diffs,
            h1_mean=h1_mean,
            h2_mean=h2_mean,
            plac_mean=plac_mean,
            beats_placebo=bool(boot['mean'] > plac_mean),
            top5=top5_share(diffs),
            **boot,
        ))

    holm_adjust(tests, alpha=ALPHA_ONE_SIDED)

    print('\n=== PRIMARY 6 TESTS (Holm m=6, B=10,000, seed=20261123, one-sided alpha=0.025) ===')
    print('  Note: MDE80 is printed BEFORE the observed mean difference for each test.')
    for t in tests:
        holds = (t['h1_mean'] > 0 and t['h2_mean'] > 0 and t['holm_pass'] and t['beats_placebo'])
        print(f"  {t['pop']} {t['arm']:6s} (days={t['n_days']:3d}): MDE80=${t['mde80']:6.2f}/day | "
              f"mean=${t['mean']:+7.2f}/day [{t['ci95_lo']:+7.2f}, {t['ci95_hi']:+7.2f}] | "
              f"p={t['p_one_sided']:.4f} holm_p={t['holm_p']:.4f} holm_lo=${t['holm_lo']:+7.2f} | "
              f"H1=${t['h1_mean']:+6.2f} H2=${t['h2_mean']:+6.2f} | "
              f"placebo=${t['plac_mean']:+6.2f} (beats={t['beats_placebo']}) | "
              f"top5={t['top5']:.2f} | HOLDS_UP={holds}")

    # 4. Per-track informational breakdown
    print('\n=== INFORMATIONAL: PER-TRACK (RTH / GBX) DAILY $ DIFF vs BASE ===')
    for pop_name in ('P1', 'P2'):
        tracks = sorted({tr for (_, tr) in results[pop_name]['BASE']['track_daily'].keys()})
        dates = sorted(results[pop_name]['BASE']['daily'].keys())
        for tr in tracks:
            for arm in ('COOL_1', 'COOL_2', 'HALT_2'):
                base_t = results[pop_name]['BASE']['track_daily']
                arm_t = results[pop_name][arm]['track_daily']
                diffs = np.array([arm_t[(d, tr)] - base_t[(d, tr)] for d in dates], dtype=float)
                boot = bootstrap_diff(diffs, B=2000, seed=BOOT_SEED)
                base_mean = float(np.mean([base_t[(d, tr)] for d in dates]))
                print(f"  {pop_name} {tr:6s} {arm:6s}: base=${base_mean:+7.2f}/day | "
                      f"diff=${boot['mean']:+7.2f}/day [{boot['ci95_lo']:+7.2f}, {boot['ci95_hi']:+7.2f}] | MDE80=${boot['mde80']:6.2f}")


if __name__ == '__main__':
    main()
