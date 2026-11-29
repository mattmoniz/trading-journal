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
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim')) else os.path.abspath(os.path.join(ROOT, '..', 'trading-journal'))
OUT = os.path.join(ROOT, 'scratch', 'onoff_journal', 'unified_account.json')
FORWARD_START = '2026-11-25'


def load_exit_variants(fire_ids):
    """Load causal, already-simulated Model T per-fire exit variants (no frozen forward tests, no sealed window)."""
    import pandas as pd
    variants = []
    fdir = os.path.join(DATA_ROOT, 'scratch', 'fire_sim')
    live = pd.read_parquet(os.path.join(fdir, 'fire_sim_outcomes.parquet'), columns=['id', 'dollars_LIVE'])
    live = {int(i): float(v) for i, v in zip(live['id'], live['dollars_LIVE'])}
    p_2c = os.path.join(fdir, 'vix1d_exit_width_rows_amend1.parquet')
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
    p_2d = os.path.join(fdir, 'vix1d_target_only_rows.parquet')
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


def build(window_end):
    """B0 = exactly what Sim1 trades (user 2026-11-27: one account = the best current model live, chart == Sim1).
    Since 2026-11-28 on the VERIFIED live-like engine (j146 / flip_stale_engine: S2 day switch, off-for-the-day, $1k DLL,
    NO opposite-direction stacking, OVN SHORT profit lock, OVN LONG + VACUUM_EXP demoted) and, when the live flag
    SIM1_EXPANSION_FADE_GATE is on, the L1 gate (shared predicate setup_capture_arming.lead_l1_stand_down, reason
    GUARD_EXPANSION_FADE). The old tournament.simulate_book path lacked the opposite-direction block (card -$4,918 vs
    verified -$1,519.95 on 07-09..11-25)."""
    SD.WINDOW_END = window_end
    FT.WINDOW_END = window_end
    import ovn_orderflow_full_review as OVN
    import j146_ovn_combined_replay as J146
    fires, all_days, us, bm, scm = OVN.load_fire_sim_universe(window_end=window_end, allow_forward=True)
    C = J146.live_like_context_from_universe({'fires': fires, 'all_days': all_days, 'us': us, 'bm': bm, 'scm': scm})
    fires = C['fires']
    l1_on = _live_flag('SIM1_EXPANSION_FADE_GATE')
    l1_mask = None
    import pandas as pd
    import setup_capture_landing as SCL
    import beta_split as BS
    ctx = SCL.load_causal_tables(forward_cutoff=None)
    nq_moves = BS.nq_session_moves(ctx['bars_by_day'])   # E1 up/down-day split for the card
    if l1_on:
        import setup_capture_arming as SCA
        ds = pd.DataFrame({'eff_session_date': sorted(fires['eff_session_date'].astype(str).unique()),
                           't0_pred': np.nan, 't0_tercile': np.nan, 't1_pred': np.nan, 't1_tercile': np.nan})
        tagged = SCA.tag_fires_causal(fires, ctx, ds)
        l1_mask = SCA.live_l1_gate_stand_down(tagged)   # the live gate: L1 on GLOBEX fires only
    a = J146.run_live_like_book(C, stand_down_mask=l1_mask, stand_down_reason='GUARD_EXPANSION_FADE')

    f = fires.copy()
    lock_y = {int(k): float(v[0]) for k, v in C['ovn_override_map'].items()}
    f['pnl'] = [lock_y.get(int(i), float(y) if y == y else 0.0) for i, y in zip(f['id'].values, f['dollars_LIVE'].astype(float).values)]
    f['b0_reason'] = a['reasons']
    f['taken'] = np.asarray(a['taken'], dtype=bool)
    f['day_on'] = f['b0_reason'] != 'DAY_BENCHED'
    f['off_for_day'] = f['b0_reason'] == 'OFF_FOR_DAY'
    f['dll_1k'] = f['b0_reason'] == 'DLL_1K'
    f['demoted'] = f['b0_reason'] == 'DEMOTED'
    f['decision'] = f['b0_reason']
    if 'style_group' not in f.columns:
        f['style_group'] = np.where(f['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT')

    # Phase 2 per-signal skip model (shadow, walk-forward OOS + forward shadow tags)
    p2_ids = T.load_p2_skip_set()
    f['p2_skip'] = f['id'].astype(int).isin(p2_ids)
    f['pnl_unified'] = np.where(f['taken'], np.asarray(a['eff_pnl'], dtype=float), 0.0)
    f.attrs['b0_engine'] = 'verified live-like (j146/flip_stale_engine)'
    f.attrs['l1_gate'] = bool(l1_on)
    f.attrs['nq_moves'] = nq_moves
    return f, all_days


TAKEN_REASONS = ('TAKEN', 'EXEMPT_FROZEN')


def decision_bits(reason, p2_skip):
    """Per-fire layer bits for the card's client-side 'taken' (KEEP IN SYNC with UNIFIED_LAYER_META in
    src/components/dashboard/UnifiedAccountSection.jsx and server/public/quick-check.html):
    1 DAY_BENCHED, 2 OFF_FOR_DAY, 4 Phase-2 skip (tested layer), 8 DLL_1K, 16 DEMOTED, 32 BUSY_OPPOSITE (live opposite-position
    block), 64 GUARD_EXPANSION_FADE (live L1 gate), 128 any other live block (PROP_RISK_CAP, MASKED_BLIND, ...). With every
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


def summarise(f, all_days):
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
    dec_path = os.path.join(DATA_ROOT, 'scratch', 'onoff_journal', 'decisions_by_direction.jsonl')
    today_dec, today_sess = {}, None
    if os.path.exists(dec_path):
        recs = [json.loads(l) for l in open(dec_path) if l.strip()]
        if recs:
            today_sess = max(r['session_date'] for r in recs)
            today_dec = {r['unit']: r['state'] for r in recs if r['session_date'] == today_sess}
    return {
        'typeUnit': tu,
        'todayDecisions': {'session': today_sess, 'states': today_dec},
        # Blind forward-test start dates for the cards (single source: setupEligibility.js SIM_FORWARD_TEST + ODTE_ORB), so a newly added
        # stream is masked without a page edit (J109 finding 2026-11-26: PD_LOW_FADE_SHORT, the 13th, was missing from both cards).
        'blindTypes': {**{st: str(meta.get('addedDate'))[:10] for st, meta in dict(T.LB.load_sim_forward_test()).items() if isinstance(meta, dict) and meta.get('addedDate')},
                       'ODTE_ORB_LONG': '2026-11-25', 'ODTE_ORB_SHORT': '2026-11-25'},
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
            'Sim1 exemptions/demotions: AMT_TELL_* EXEMPT_FROZEN (under DLL); VACUUM_EXP_* DEMOTED',
            'No opposite-direction stacking (live checkEntryGates): BUSY_OPPOSITE',
            'L1 no level fades while price holds outside value (GUARD_EXPANSION_FADE) when SIM1_EXPANSION_FADE_GATE is on',
        ],
        'pending': ['Phase 2 per-signal skip model: audited 2026-11-25, stacked on top it added +$502 (noise level), queued in tournament'],
        'forwardStart': FORWARD_START,
        'window': f'{all_days[0]}..{last}',
        'replay': tot(f[s < FORWARD_START]),
        'forward': tot(fwd),
        'curve': curve,
        'byFamily': fam_table(f),
        'byFamilyForward': fam_table(fwd) if len(fwd) else [],
        'lastSession': {'date': last, 'rows': last_rows, **tot(lf)},
        'note': 'Paper account = today\'s live Sim1 rules replayed over the whole window (L1 included before it went live on 2026-11-27 23:46; 1 MNQ per fire, fire_sim LIVE fills, $2 round trip, $1k DLL, AMT_TELL_* exempt, VACUUM_EXP_* demoted). '
                f'Before {FORWARD_START} is a replay; from {FORWARD_START} it is forward.',
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--window-end', default=(dt.date.today() + dt.timedelta(days=1)).isoformat())
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    f, days = build(a.window_end)
    out = summarise(f, days)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, 'w') as fh:
        json.dump(out, fh, separators=(',', ':'))
    print(f"unified_account: {out['window']} replay={out['replay']} forward={out['forward']} -> {a.out}")
    if os.path.abspath(a.out) == os.path.abspath(OUT):
        # 2026-11-29: also refresh the card's copy in public/learning_monitor.json (only the nightly did; the phone card showed a
        # stale weekday snapshot all weekend). Never fails this run.
        import subprocess
        try:
            subprocess.run(['node', os.path.join(ROOT, 'scripts', 'refresh_onoff_monitor.mjs')], cwd=ROOT, timeout=120, check=False)
        except Exception as e:  # noqa: BLE001
            print(f'unified_account: monitor refresh skipped: {e}')


if __name__ == '__main__':
    main()
