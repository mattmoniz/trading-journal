#!/usr/bin/env python3
"""Unified paper account (2026-11-25, user: "see the models' unified approach on a chart if they collectively were
working together on a single account ... which setups make it through ... a live pnl chart").

Updated J106 (2026-11-26): Uses tournament.py's B0 Champion (`simulate_book` with `DEFAULT_CHAMPION_SPEC`) as
the single source of truth (`hr-022`), so the unified account matches Champion B0 identically:
  1. Exempt/Demoted parity: AMT_TELL_* exempt from switch/off-day (`EXEMPT_FROZEN`, still under $1k DLL);
     VACUUM_EXP_* / VACUUM_EXP_TURN_* demoted (`DEMOTED`, not taken); ODTE_ORB_* & A30 blind-masked.
  2. Day switch (S2 rate-scaled W5/C5/U7 k=0.75 cap 15/20, per family x direction x session) -> `DAY_BENCHED`
  3. Off-for-the-day (1 run-over OR 2 losses OR 1 big loss, only losses CLOSED before the fire) -> `OFF_FOR_DAY`
  4. $1,000 intraday daily loss limit (DLL) -> `DLL_1K`
Phase 2 per-signal skip model: audited 2026-11-25 (look 548); runs in shadow (`signal_skip_tags.jsonl` /
`signal_skip_oos_rows.parquet`) and is available as a toggle / queued challenger.

Writes scratch/onoff_journal/unified_account.json (read by scripts/lib/onoffShadowSummary.mjs).
"""
import argparse
import datetime as dt
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import switch_day_replay as SD  # noqa: E402
import first_two_tell as FT  # noqa: E402
import engine_b_ml as EB  # noqa: E402
import tournament as T  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'scratch', 'onoff_journal', 'unified_account.json')
REFUSALS_PATH = os.path.join(ROOT, 'scratch', 'fire_sim', 'sim1_refusals.json')
PARITY_PATH = os.path.join(ROOT, 'scratch', 'fire_sim', 'b0_sim1_parity.json')
FORWARD_START = '2026-11-25'


def load_exit_variants(fire_ids):
    """Load causal, already-simulated Model T per-fire exit variants (no frozen forward tests, no sealed window)."""
    import pandas as pd
    variants = []
    live = pd.read_parquet(SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet'), columns=['id', 'dollars_LIVE'])
    live = {int(i): float(v) for i, v in zip(live['id'], live['dollars_LIVE'])}
    p_2c = SD.resolve_data_path('scratch/fire_sim/vix1d_exit_width_rows_amend1.parquet')
    if os.path.exists(p_2c):
        df = pd.read_parquet(p_2c, columns=['id', 'A0', 'W']).dropna(subset=['id', 'W', 'A0'])
        mp = {int(r.id): round(live[int(r.id)] + float(r.W) - float(r.A0), 1) for r in df.itertuples() if int(r.id) in fire_ids and int(r.id) in live}
        if mp:
            variants.append({
                'key': 'vix1d_width',
                'label': '0DTE exit width (2C)',
                'note': 'Stop & target width scaled by prior-close VIX1D/VIX tercile (trailing 250d, causal; history 2026-07-09..11-20 only, not updated nightly; failed its prereg: look 535)',
                'map': mp,
            })
    p_2d = SD.resolve_data_path('scratch/fire_sim/vix1d_target_only_rows.parquet')
    if os.path.exists(p_2d):
        df = pd.read_parquet(p_2d, columns=['id', 'terc', 'A0', 'TW']).dropna(subset=['id', 'TW', 'A0'])
        df = df[df['terc'] == 'HIGH']
        mp = {int(r.id): round(live[int(r.id)] + float(r.TW) - float(r.A0), 1) for r in df.itertuples() if int(r.id) in fire_ids and int(r.id) in live}
        if mp:
            variants.append({
                'key': 'vix1d_target',
                'label': '0DTE target widen (2D)',
                'note': 'Target widened on high VIX1D/VIX days, designed stop kept (trailing 250d, causal; history 2026-07-09..11-20 only; failed its prereg: look 536)',
                'map': mp,
            })
    return variants


def unit_dir_of(df):
    d = np.where(df['setup_type'].astype(str).str.contains('_LONG'), 'LONG',
                 np.where(df['setup_type'].astype(str).str.contains('_SHORT'), 'SHORT', 'NA'))
    return df['switching_family'].astype(str) + '|' + d + '|' + df['sess'].astype(str)


def _live_flag(name):
    """A live .env flag (the B0 card mirrors exactly what Sim1 runs). Process env wins, else the repo .env."""
    v = os.environ.get(name)
    if v is None:
        try:
            with open(os.path.join(ROOT, '.env'), encoding='utf-8') as fh:
                for line in fh:
                    if line.strip().startswith(name + '='):
                        v = line.split('=', 1)[1].strip().strip('"').strip("'")
        except OSError:
            v = None
    return str(v).lower() == 'true'


def load_sim1_refusals(path=None, refresh=False):
    """Load scratch/fire_sim/sim1_refusals.json (exported from live JS eligibility via export_sim1_refusals.mjs)."""
    target = path or REFUSALS_PATH
    if refresh:
        import subprocess
        try:
            subprocess.run(
                ['node', os.path.join(HERE, 'export_sim1_refusals.mjs'), '--out', target],
                cwd=ROOT, timeout=60, check=True,
            )
        except Exception as e:  # noqa: BLE001
            print(f'unified_account: export_sim1_refusals skipped ({e})')
    resolved = target if (path is not None or os.path.exists(target)) else SD.resolve_data_path('scratch/fire_sim/sim1_refusals.json')
    if not os.path.exists(resolved):
        return None
    with open(resolved, encoding='utf-8') as fh:
        return json.load(fh)


ROSTER_REASON = 'GUARD_SIM1_ROSTER'   # setupEligibility.SIM1_TRADE_ROSTER.reason (exported per type by export_sim1_refusals.mjs)


def compute_sim1_refused_mask(fires, refusals, mode='today'):
    """Return boolean mask of fires whose setup_type is refused by Sim1's live order path.
    mode='today': today's refusal set applied over the whole window (main card line).
    mode='as_of': each type refused only from the date its refusal took effect (causal second line)."""
    n = len(fires)
    if not refusals or n == 0:
        return np.zeros(n, dtype=bool)
    sts = fires['setup_type'].astype(str).to_numpy()
    prefixes = refusals.get('prefixes', [])
    if mode == 'today':
        # 2026-12-05 Sim1 trade roster (register row 319): NOT part of the main line. The main line is the main model on paper; with the roster in it the line would hold
        # one hidden-result setup over the whole window. The roster is honoured in the as-of line below, from its date.
        refused_types = {st for st, meta in refusals.get('types', {}).items() if meta.get('refused') and meta.get('reason') != ROSTER_REASON}
        pref_tup = tuple(p['prefix'] for p in prefixes if p.get('prefix'))
        return np.array([
            (st in refused_types) or (bool(pref_tup) and st.startswith(pref_tup))
            for st in sts
        ], dtype=bool)
    if mode == 'as_of':
        dates = fires['eff_session_date'].astype(str).to_numpy()
        cap_ovr = {c['setupType']: c.get('addedDate') for c in refusals.get('capitalExposureOverrides', []) if c.get('addedDate')}
        timeline = refusals.get('stepdownTimeline', {})
        types_meta = refusals.get('types', {})
        # Precompute sorted run_dates and recommendations per type in timeline
        tl_parsed = {
            st: [(row['runDate'], row['recommendation']) for row in rows if row.get('runDate')]
            for st, rows in timeline.items()
        }
        out = np.zeros(n, dtype=bool)
        for i, (st, d) in enumerate(zip(sts, dates)):
            if any(st.startswith(p['prefix']) and p.get('addedDate') and d >= p['addedDate'] for p in prefixes):
                out[i] = True
                continue
            if st in cap_ovr and d >= cap_ovr[st]:
                out[i] = True
                continue
            if st in tl_parsed:
                # Causal: latest SIM1_STEPDOWN row with run_date < eff_session_date
                latest_rec = None
                for rd, rec in tl_parsed[st]:
                    if rd < d:
                        latest_rec = rec
                    else:
                        break
                if latest_rec == 'DEMOTED':
                    out[i] = True
                    continue
            meta = types_meta.get(st)
            # 2026-12-05 (review of the fade log-only gate): GUARD_FADE_LOG_ONLY is refused from its effective date too, or the as-of line would keep taking fades live refuses
            if meta and meta.get('refused') and meta.get('reason') in ('SIM_FORWARD_TEST_DISABLED', 'GUARD_FADE_LOG_ONLY', ROSTER_REASON):
                eff = meta.get('effectiveDate')
                if eff and d >= eff:
                    out[i] = True
                    continue
        return out
    raise ValueError(f'Unknown refusal mode: {mode}')


def build_context(window_end):
    import j146_ovn_combined_replay as J146
    return J146.build_context(window_end=window_end, allow_forward=True)


def build(window_end, refusals='auto', refusal_mode='today', C=None, day_gate=None, allow_types=None, override_tell_exempt=False,
          extra_stand_down_ids=None, extra_reason='GUARD_SIZE_SKIP', dll=None):
    """B0 = exactly what Sim1 trades (user 2026-11-27: one account = the best current model live, chart == Sim1).
    Since 2026-11-28 on the VERIFIED live-like engine (j146 / flip_stale_engine: S2 day switch, off-for-the-day, $1k DLL,
    NO opposite-direction stacking, OVN SHORT profit lock, OVN LONG + VACUUM_EXP demoted), plus SIM1_REFUSED
    (SIM1_STEPDOWN, MARKET_MECHANICS_SIM1_EXCLUDED, CAPITAL_EXPOSURE_OVERRIDE from live eligibility) and, when the live flag
    SIM1_EXPANSION_FADE_GATE is on, the L1 gate (shared predicate setup_capture_arming.lead_l1_stand_down, reason
    GUARD_EXPANSION_FADE)."""
    SD.WINDOW_END = window_end
    FT.WINDOW_END = window_end
    import pandas as pd
    import ovn_orderflow_full_review as OVN
    import j146_ovn_combined_replay as J146
    import setup_capture_landing as SCL
    import beta_split as BS

    if C is None:
        C = build_context(window_end)
    fires = C['fires']
    all_days = C['data']['all_days']

    if refusals == 'auto':
        refusals_obj = load_sim1_refusals(refresh=False)
    else:
        refusals_obj = refusals

    l1_on = _live_flag('SIM1_EXPANSION_FADE_GATE')
    l1_mask = np.zeros(len(fires), dtype=bool)
    ctx = SCL.load_causal_tables(forward_cutoff=None)
    nq_moves = BS.nq_session_moves(ctx['bars_by_day'])   # E1 up/down-day split for the card
    if l1_on:
        import setup_capture_arming as SCA
        ds = pd.DataFrame({'eff_session_date': sorted(fires['eff_session_date'].astype(str).unique()),
                           't0_pred': np.nan, 't0_tercile': np.nan, 't1_pred': np.nan, 't1_tercile': np.nan})
        tagged = SCA.tag_fires_causal(fires, ctx, ds)
        l1_mask = np.asarray(SCA.live_l1_gate_stand_down(tagged), dtype=bool)   # the live gate: L1 on GLOBEX fires only

    refused_mask = compute_sim1_refused_mask(fires, refusals_obj, mode=refusal_mode)
    if allow_types:
        parsed_allow = T.parse_allow_types(allow_types)
        allowed_m = np.array([T.is_type_allowed(st, parsed_allow) for st in fires['setup_type'].astype(str).to_numpy()], dtype=bool)
        refused_mask = refused_mask & ~allowed_m
    # Combined stand-down mask inside live-like engine (never alters C['day_mask'] S2 inputs; refused fires never occupy book or DLL).
    # Precedence matches live order path: orderEligibility (SIM1_REFUSED) runs before L1 (GUARD_EXPANSION_FADE).
    if l1_mask.any() and refused_mask.any():
        stand_down_mask = l1_mask | refused_mask
        stand_down_reason = np.where(refused_mask, 'SIM1_REFUSED', 'GUARD_EXPANSION_FADE')
    elif refused_mask.any():
        stand_down_mask = refused_mask
        stand_down_reason = 'SIM1_REFUSED'
    elif l1_mask.any():
        stand_down_mask = l1_mask
        stand_down_reason = 'GUARD_EXPANSION_FADE'
    else:
        stand_down_mask = None
        stand_down_reason = 'GUARD_EXPANSION_FADE'

    # Default-off PAPER hook (row 258 / mining C5 forward skip arm, J211 must-fix: the live-parity engine, not tournament.simulate_book):
    # stand down these fire ids AFTER every live gate (lowest precedence: a fire already refused / L1-gated keeps that reason).
    # None (the default, and every live / card caller) leaves the book byte-identical (scripts/fire_sim/test_unified_account_extra_hook.py).
    if extra_stand_down_ids is not None and len(extra_stand_down_ids):
        ex = fires['id'].isin(list(extra_stand_down_ids)).to_numpy(dtype=bool)
        if ex.any():
            base_m = stand_down_mask if stand_down_mask is not None else np.zeros(len(fires), dtype=bool)
            base_r = np.broadcast_to(np.asarray(stand_down_reason, dtype=object), (len(fires),))
            stand_down_reason = np.where(base_m, base_r, extra_reason).astype(object)
            stand_down_mask = base_m | ex

    a = J146.run_live_like_book(
        C,
        stand_down_mask=stand_down_mask,
        stand_down_reason=stand_down_reason,
        day_gate=day_gate,
        allow_types=allow_types,
        override_tell_exempt=override_tell_exempt,
        dll=dll,                                   # None = the live $1k DLL (row 243 E1 / E2 pass $400 / $250)
    )

    f = fires.copy()
    lock_y = {int(k): float(v[0]) for k, v in C['ovn_override_map'].items()}
    f['pnl'] = [lock_y.get(int(i), float(y) if y == y else 0.0) for i, y in zip(f['id'].values, f['dollars_LIVE'].astype(float).values)]
    f['b0_reason'] = a['reasons']
    f['taken'] = np.asarray(a['taken'], dtype=bool)
    f['day_on'] = f['b0_reason'] != 'DAY_BENCHED'
    f['off_for_day'] = f['b0_reason'] == 'OFF_FOR_DAY'
    f['dll_1k'] = f['b0_reason'] == 'DLL_1K'
    f['demoted'] = f['b0_reason'] == 'DEMOTED'
    f['sim1_refused'] = f['b0_reason'] == 'SIM1_REFUSED'
    f['decision'] = f['b0_reason']
    if 'style_group' not in f.columns:
        f['style_group'] = np.where(f['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT')

    # Phase 2 per-signal skip model (shadow, walk-forward OOS + forward shadow tags)
    p2_ids = T.load_p2_skip_set()
    f['p2_skip'] = f['id'].astype(int).isin(p2_ids)
    f['pnl_unified'] = np.where(f['taken'], np.asarray(a['eff_pnl'], dtype=float), 0.0)
    f['eff_exit_et'] = np.asarray(a['eff_exit_et'], dtype=np.int64)   # the engine's own exit time (ns, ET wall clock; flip / stale / OVN lock exits), row 243 export
    f.attrs['b0_engine'] = 'verified live-like (j146/flip_stale_engine)'
    f.attrs['l1_gate'] = bool(l1_on)
    f.attrs['nq_moves'] = nq_moves
    f.attrs['refusal_mode'] = refusal_mode
    f.attrs['refusals_loaded'] = refusals_obj is not None
    return f, all_days


TAKEN_REASONS = ('TAKEN', 'EXEMPT_FROZEN')


def decision_bits(reason, p2_skip):
    """Per-fire layer bits for the card's client-side 'taken' (KEEP IN SYNC with UNIFIED_LAYER_META in
    src/components/dashboard/UnifiedAccountSection.jsx and server/public/quick-check.html):
    1 DAY_BENCHED, 2 OFF_FOR_DAY, 4 Phase-2 skip (tested layer), 8 DLL_1K, 16 DEMOTED, 32 BUSY_OPPOSITE (live opposite-position
    block), 64 GUARD_EXPANSION_FADE (live L1 gate), 128 SIM1_REFUSED / other live blocks (PROP_RISK_CAP, MASKED_BLIND, ...). With every
    live layer on, the card's taken set == the verified live-like engine's taken set (checked by test_unified_account_bits)."""
    r = str(reason)
    b = (1 if r == 'DAY_BENCHED' else 0) | (2 if r == 'OFF_FOR_DAY' else 0) | (4 if p2_skip else 0) | (8 if r == 'DLL_1K' else 0) \
        | (16 if r == 'DEMOTED' else 0) | (32 if r == 'BUSY_OPPOSITE' else 0) | (64 if r == 'GUARD_EXPANSION_FADE' else 0)
    if r not in TAKEN_REASONS and r not in ('DAY_BENCHED', 'OFF_FOR_DAY', 'DLL_1K', 'DEMOTED', 'BUSY_OPPOSITE', 'GUARD_EXPANSION_FADE'):
        b |= 128
    return b


def _BS():
    import beta_split as BS
    return BS


def compute_book_metrics(f, all_days):
    """Total P&L, trades, max EOD drawdown, worst day, first $2k EOD trailing breach, and strategy_family breakdown."""
    s = f['eff_session_date'].astype(str)
    daily = f.groupby(s)['pnl_unified'].sum().reindex(all_days, fill_value=0.0)
    cum = daily.cumsum()
    peak = cum.cummax().clip(lower=0.0)
    dd = cum - peak
    max_dd = round(float(dd.min()), 2) if len(dd) else 0.0
    worst_idx = daily.idxmin() if len(daily) else None
    worst_day = {'date': str(worst_idx), 'pnl': round(float(daily.loc[worst_idx]), 2)} if worst_idx is not None else None
    breach_dates = cum.index[dd <= -2000.0]
    first_2k_breach = str(breach_dates[0]) if len(breach_dates) else None
    strat_fam = {}
    if 'strategy_family' in f.columns:
        for sf, g in f.groupby(f['strategy_family'].fillna('UNKNOWN').astype(str)):
            strat_fam[sf] = {
                'fires': int(len(g)),
                'taken': int(g['taken'].sum()),
                'allOn': round(float(g['pnl'].sum()), 2),
                'unified': round(float(g['pnl_unified'].sum()), 2),
            }
    return {
        'total': round(float(f['pnl_unified'].sum()), 2),
        'trades': int(f['taken'].sum()),
        'fires': int(len(f)),
        'days': int(len(all_days)),
        'maxDrawdown': max_dd,
        'worstDay': worst_day,
        'first2kBreach': first_2k_breach,
        'byStrategyFamily': strat_fam,
    }


def summarise(f, all_days, as_of_summary=None, parity_summary=None, refusals_meta=None):
    s = f['eff_session_date'].astype(str)
    daily = f.groupby(s).agg(all_on=('pnl', 'sum'), unified=('pnl_unified', 'sum'),
                             fires=('id', 'size'), taken=('taken', 'sum')).reindex(all_days, fill_value=0.0)
    curve = [{'date': d, 'allOn': round(float(a), 2), 'unified': round(float(u), 2), 'fires': int(n), 'taken': int(t)}
             for d, a, u, n, t in zip(daily.index, daily['all_on'].cumsum(), daily['unified'].cumsum(),
                                      daily['fires'], daily['taken'])]

    def fam_table(sub):
        rows = []
        for udir, g in sub.groupby('unit_dir'):
            rows.append({'unit': udir, 'fires': int(len(g)), 'taken': int(g['taken'].sum()),
                         'pnlAllOn': round(float(g['pnl'].sum()), 2), 'pnlUnified': round(float(g['pnl_unified'].sum()), 2)})
        return sorted(rows, key=lambda r: -r['pnlUnified'])

    last = all_days[-1]
    lf = f[s == last].sort_values('fired_ts')
    last_rows = [{
        'id': int(r.id),
        'time': str(r.fired_ts)[11:16],
        'setup': r.setup_type,
        'unit': r.unit_dir,
        'decision': r.decision,
        'b0Reason': str(r.b0_reason),
        'pnl': round(float(r.pnl), 2),
    } for r in lf.itertuples()]
    fwd = f[s >= FORWARD_START]
    tot = lambda g: {'fires': int(len(g)), 'taken': int(g['taken'].sum()),  # noqa: E731
                     'allOn': round(float(g['pnl'].sum()), 2), 'unified': round(float(g['pnl_unified'].sum()), 2),
                     'days': int(g['eff_session_date'].nunique())}
    types = sorted(f['setup_type'].astype(str).unique().tolist())
    units = sorted(f['unit_dir'].astype(str).unique().tolist())
    ti = {t: i for i, t in enumerate(types)}
    ui = {u: i for i, u in enumerate(units)}
    # decision bits: see decision_bits() (KEEP IN SYNC with UNIFIED_LAYER_META in UnifiedAccountSection.jsx and quick-check.html)
    fs = f.sort_values(['eff_session_date', 'fired_ts', 'id'])
    fire_rows = [
        [
            str(r.eff_session_date),
            str(r.fired_ts)[11:16],
            ti[str(r.setup_type)],
            decision_bits(r.b0_reason, r.p2_skip),
            round(float(r.pnl), 1),
            ui[str(r.unit_dir)],
            int(T.REASON_TO_IDX.get(str(r.b0_reason), 0)),
        ]
        for r in fs.itertuples()
    ]
    fids = set(fs['id'].astype(int))
    exit_variants = load_exit_variants(fids)
    exit_models = [{'key': v['key'], 'label': v['label'], 'note': v['note'], 'covered': len(v['map'])} for v in exit_variants]
    exit_pnl = {v['key']: [v['map'].get(int(fid), None) for fid in fs['id']] for v in exit_variants}

    tu = {}
    for (t, ss), g in f.groupby([f['setup_type'].astype(str), f['sess'].astype(str)]):
        tu[t + '|' + ss] = g['unit_dir'].astype(str).mode().iloc[0]
    dec_path = SD.resolve_data_path('scratch/onoff_journal/decisions_by_direction.jsonl')
    today_dec, today_sess = {}, None
    if os.path.exists(dec_path):
        recs = [json.loads(l) for l in open(dec_path) if l.strip()]
        if recs:
            today_sess = max(r['session_date'] for r in recs)
            today_dec = {r['unit']: r['state'] for r in recs if r['session_date'] == today_sess}
    main_metrics = compute_book_metrics(f, all_days)
    return {
        'typeUnit': tu,
        'todayDecisions': {'session': today_sess, 'states': today_dec},
        # Blind forward-test start dates for the cards (single source: setupEligibility.js SIM_FORWARD_TEST + ODTE_ORB), so a newly added
        # stream is masked without a page edit (J109 finding 2026-11-26: PD_LOW_FADE_SHORT, the 13th, was missing from both cards).
        'blindTypes': {**{st: str(meta.get('addedDate'))[:10] for st, meta in dict(T.LB.load_sim_forward_test()).items() if isinstance(meta, dict) and meta.get('addedDate')},
                       'ODTE_ORB_LONG': '2026-11-25', 'ODTE_ORB_SHORT': '2026-11-25',
                       'STRONG_OPEN_LONG': '2026-12-05', 'STRONG_OPEN_SHORT': '2026-12-05',
                       'VOL_CONTROL_CLOSE_LONG': '2026-12-09', 'VOL_CONTROL_CLOSE_SHORT': '2026-12-09',   # the 15:50 vol-control close rule on Sim1 (register row 400)
                       'VOL_CONTROL_CLOSE_MES_LONG': '2026-12-09', 'VOL_CONTROL_CLOSE_MES_SHORT': '2026-12-09',
                       'BREAK_RUN_ON_LONG': '2026-12-05', 'BREAK_RUN_ON_SHORT': '2026-12-05', 'BREAK_RUN_IB_LONG': '2026-12-05', 'BREAK_RUN_IB_SHORT': '2026-12-05',   # the cash-hours break trade on Sim1 (register row 328)
                       'GRIND_UP_LONG': '2026-11-30',   # the grind-up Sim1 trial (register row 336): hidden from its first logged day
                       'GOLD_MONTH_LONG': '2026-12-13', 'GOLD_MONTH_SHORT': '2026-12-13',   # gold month levels on Sim1 (MGC, row 392, goldMonthOrders.js): blind counts / entry time / fill gap only; NOT in SIM_FORWARD_TEST (that map feeds NQ-centric consumers)
                       'EXPIRY_WEEK_AM_LONG': '2026-12-14', 'EXPIRY_WEEK_AM_MES_LONG': '2026-12-14', 'EXPIRY_FRIDAY_SHORT': '2026-12-14', 'EXPIRY_FRIDAY_MES_SHORT': '2026-12-14', 'NOISE_BAND_LONG': '2026-12-14', 'NOISE_BAND_SHORT': '2026-12-14', 'GAP_REVERSAL_LONG': '2026-12-14', 'GAP_REVERSAL_SHORT': '2026-12-14', 'GOLD_AUCTION_SHORT': '2026-12-14', 'CRUDE_API_LONG': '2026-12-14', 'CRUDE_API_SHORT': '2026-12-14',
                       'PAYROLLS_AM_NQ_LONG': '2026-12-15', 'PAYROLLS_AM_NQ_SHORT': '2026-12-15', 'PAYROLLS_AM_MES_LONG': '2026-12-15', 'PAYROLLS_AM_MES_SHORT': '2026-12-15', 'PAYROLLS_AM_M2K_LONG': '2026-12-15', 'PAYROLLS_AM_M2K_SHORT': '2026-12-15',
                       'RETAIL_EVE_NQ_LONG': '2026-12-15', 'RETAIL_EVE_MES_LONG': '2026-12-15'},   # retail-sales eve trial on Sim1 (row 598, retailEveOrders.js): blind counts / entry time / fill gap only
                       #   # payrolls-morning trial on Sim1 (row 593, payrollsAmOrders.js): blind counts / entry time / fill gap only   # expiry-week trades on Sim1 (row 487, expiryWeekOrders.js, seats ship off): counts / entry time / fill gap only; judged by row 485's paper log
                         # 2026-12-05: the 09:59 opening rule on Sim1 (register row 304); judged by the paper log's pre-registered reads (row 297)
        'p2Window': '2026-09-03..' + (str(f.loc[f['p2_skip'], 'eff_session_date'].max()) if f['p2_skip'].any() else ''),
        'types': types,
        'units': units,
        'reasons': T.REASON_CODES,
        'b0Parity': True,
        'b0Engine': f.attrs.get('b0_engine'),
        'l1Gate': f.attrs.get('l1_gate'),
        # E1 (Opus 3-day review): how much of the book is market direction. Replay window and forward apart.
        'upDown': {'replay': _BS().up_down_split(daily['unified'][[d < FORWARD_START for d in daily.index]], f.attrs.get('nq_moves', {})),
                   'all': _BS().up_down_split(daily['unified'], f.attrs.get('nq_moves', {}))},
        'fires': fire_rows,
        'exitModels': exit_models,
        'exitPnl': exit_pnl,
        'generatedAt': dt.datetime.now().isoformat(timespec='seconds'),
        'layers': [
            f'Day switch (S2 rate-scaled W5/C5/U7 k={SD.S2_K_SCALE} cap 15/20, family x direction x session)',
            'Off for the day (1 run-over OR 2 losses OR 1 big loss; closed losses only)',
            '$1,000 intraday daily loss limit (DLL_1K)',
            'Sim1 exemptions/demotions: AMT_TELL_* EXEMPT_FROZEN (under DLL); VACUUM_EXP_*, OVERNIGHT_ORDERFLOW_LONG, AMT_TELL_LONG, GRIND_UP_*, QUIET_WAKEUP_* DEMOTED',
            'Sim1 order refusals (SIM1_REFUSED): SIM1_STEPDOWN demoted types, MARKET_MECHANICS_SIM1_EXCLUDED (BRACKET_BREAKOUT_*), CAPITAL_EXPOSURE_OVERRIDE (GLOBEX_VWAP_FADE_LONG, IB_BULLISH)',
            'No opposite-direction stacking (live checkEntryGates): BUSY_OPPOSITE',
            'L1 no level fades while price holds outside value (GUARD_EXPANSION_FADE) when SIM1_EXPANSION_FADE_GATE is on',
        ],
        'pending': ['Phase 2 per-signal skip model: audited 2026-11-25, stacked on top it added +$502 (noise level), queued in tournament'],
        'forwardStart': FORWARD_START,
        'window': f'{all_days[0]}..{last}',
        'replay': tot(f[s < FORWARD_START]),
        'forward': tot(fwd),
        'mainMetrics': main_metrics,
        'asOf': as_of_summary,
        'sim1Refusals': refusals_meta,
        'parity': parity_summary,
        'curve': curve,
        'byFamily': fam_table(f),
        'byFamilyForward': fam_table(fwd) if len(fwd) else [],
        'lastSession': {'date': last, 'rows': last_rows, **tot(lf)},
        'note': 'Paper account = today\'s live Sim1 rules replayed over the whole window (L1 included before it went live on 2026-11-27 23:46; SIM1_REFUSED = today\'s SIM1_STEPDOWN + MARKET_MECHANICS_SIM1_EXCLUDED + CAPITAL_EXPOSURE_OVERRIDE applied over the whole window; 1 MNQ per fire, fire_sim LIVE fills, $2 round trip, $1k DLL, AMT_TELL_* exempt, VACUUM_EXP_* demoted). '
                f'Before {FORWARD_START} is a replay; from {FORWARD_START} it is forward.',
    }


def run_parity_check(f, window_end, parity_out=PARITY_PATH):
    """Run check_b0_sim1_parity.mjs on forward fires and return compact parity summary for the card."""
    import subprocess
    import tempfile
    s = f['eff_session_date'].astype(str)
    fwd = f[s >= FORWARD_START]
    if len(fwd) == 0:
        return None
    rows = [
        {
            'id': int(r.id),
            'eff_session_date': str(r.eff_session_date),
            'setup_type': str(r.setup_type),
            'fired_at': str(r.fired_ts),
            'b0_reason': str(r.b0_reason),
            'taken': bool(r.taken),
        }
        for r in fwd.itertuples()
    ]
    os.makedirs(os.path.dirname(parity_out), exist_ok=True)
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, dir=os.path.dirname(parity_out)) as tf:
        json.dump(rows, tf)
        tmp_fires = tf.name
    try:
        subprocess.run(
            ['node', os.path.join(HERE, 'check_b0_sim1_parity.mjs'),
             '--fires-json', tmp_fires, '--out', parity_out,
             '--forward-start', FORWARD_START, '--window-end', str(window_end)],
            cwd=ROOT, timeout=60, check=True,
        )
        with open(parity_out, encoding='utf-8') as fh:
            full = json.load(fh)
        return {
            'generatedAt': full.get('generatedAt'),
            'window': full.get('window'),
            'status': full.get('status'),
            'summary': full.get('summary'),
            'byDay': [
                {k: d[k] for k in ('date', 'cardTaken', 'sim1Orders', 'sim1OrdersNonBlind', 'matched', 'cardOnly', 'sim1Only', 'sim1Blind')}
                for d in full.get('byDay', [])
            ],
        }
    except Exception as e:  # noqa: BLE001
        print(f'unified_account: parity check skipped ({e})')
        return {'status': 'UNAVAILABLE', 'error': str(e)}
    finally:
        try:
            os.unlink(tmp_fires)
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--window-end', default=(dt.date.today() + dt.timedelta(days=1)).isoformat())
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--refusals-json', default=None)
    ap.add_argument('--no-refresh-refusals', action='store_true')
    ap.add_argument('--no-parity', action='store_true')
    ap.add_argument('--no-publish', action='store_true')
    a = ap.parse_args()

    refusals_obj = load_sim1_refusals(
        path=a.refusals_json,
        refresh=(a.refusals_json is None and not a.no_refresh_refusals),
    )
    C = build_context(a.window_end)
    f, days = build(a.window_end, refusals=refusals_obj, refusal_mode='today', C=C)
    f_asof, _ = build(a.window_end, refusals=refusals_obj, refusal_mode='as_of', C=C)

    s_asof = f_asof['eff_session_date'].astype(str)
    tot_asof = lambda g: {  # noqa: E731
        'fires': int(len(g)), 'taken': int(g['taken'].sum()),
        'allOn': round(float(g['pnl'].sum()), 2), 'unified': round(float(g['pnl_unified'].sum()), 2),
        'days': int(g['eff_session_date'].nunique()),
    }
    as_of_summary = {
        **compute_book_metrics(f_asof, days),
        'replay': tot_asof(f_asof[s_asof < FORWARD_START]),
        'forward': tot_asof(f_asof[s_asof >= FORWARD_START]),
    }
    refusals_meta = {
        'generatedAt': refusals_obj.get('generatedAt'),
        'counts': refusals_obj.get('counts'),
    } if refusals_obj else None
    # 2026-12-05 (register row 319): the parity check asks "did the paper account take exactly what Sim1 ordered", so it is fed the AS-OF line (each refusal from its own date,
    # the trade roster from 2026-12-05). Fed the main line it reported every newly refused type as a mismatch over its whole past, and from the roster on it would report the
    # main model's paper trades as missing Sim1 orders every night.
    parity_summary = None if a.no_parity else run_parity_check(f_asof, a.window_end)

    out = summarise(f, days, as_of_summary=as_of_summary, parity_summary=parity_summary, refusals_meta=refusals_meta)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, 'w') as fh:
        json.dump(out, fh, separators=(',', ':'))
    print(f"unified_account: {out['window']} replay={out['replay']} forward={out['forward']} -> {a.out}")
    print(f"unified_account: main={out['mainMetrics']['total']} ({out['mainMetrics']['trades']} tr, maxDD={out['mainMetrics']['maxDrawdown']}) | asOf={as_of_summary['total']} ({as_of_summary['trades']} tr, maxDD={as_of_summary['maxDrawdown']})")
    if os.path.abspath(a.out) == os.path.abspath(OUT) and not a.no_publish:
        # 2026-11-29: also refresh the card's copy in public/learning_monitor.json (only the nightly did; the phone card showed a
        # stale weekday snapshot all weekend). Never fails this run.
        import subprocess
        try:
            subprocess.run(['node', os.path.join(ROOT, 'scripts', 'refresh_onoff_monitor.mjs')], cwd=ROOT, timeout=120, check=False)
        except Exception as e:  # noqa: BLE001
            print(f'unified_account: monitor refresh skipped: {e}')


if __name__ == '__main__':
    main()
