#!/usr/bin/env python3
"""Unified paper account (2026-11-25, user: "see the models' unified approach on a chart if they collectively were
working together on a single account ... which setups make it through ... a live pnl chart").

ONE account, EVERY real setup fire (fire_sim LIVE dollars, 1 MNQ, $2 round trip already in dollars_LIVE), and the
switching layers stacked in the order they would run live:
  1. Day switch (S2 rate-scaled W5/C5/U7 k=0.75 cap 15/20, per family x direction x session; switch_day_replay.simulate_day_switch) -> BENCHED today
  2. Off-for-the-day (1 run-over OR 2 losses OR 1 big loss, only losses CLOSED before the fire;
     first_two_tell.simulate_unit_session_arms arm BASE_PLUS_RO1, the same code the nightly shadow journal uses)
Phase 2 per-signal skip model: audited 2026-11-25 (look 548); stacked on the off-for-the-day rule it added +$502 at the 71st pct of
random, so it is NOT a layer; it runs in shadow (signal_skip_tags.jsonl) and joins only if it earns it forward.

Reuses the audited functions (hr-022); computes nothing new about edge. History before 2026-11-25 is a REPLAY (the
rules are causal, but they were designed after seeing part of this window); from 2026-11-25 on it is forward.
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

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim')) else os.path.abspath(os.path.join(ROOT, '..', 'trading-journal'))
OUT = os.path.join(ROOT, 'scratch', 'onoff_journal', 'unified_account.json')
FORWARD_START = '2026-11-25'


def load_exit_variants(fire_ids):
    """Load causal, already-simulated Model T per-fire exit variants (no frozen forward tests, no sealed window)."""
    import pandas as pd
    variants = []
    fdir = os.path.join(DATA_ROOT, 'scratch', 'fire_sim')
    # Claude audit 2026-11-25: apply only the EXIT CHANGE (variant - the study's own baseline A0) on top of the current fire_sim LIVE $,
    # so a simulator-version difference between the study and today's outcomes (988 fires, up to $19.5) never leaks into the chip.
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


def build(window_end):
    SD.WINDOW_END = window_end
    FT.WINDOW_END = window_end
    fires = EB.prepare_all_fires(window_end=window_end)
    all_days = sorted(fires['eff_session_date'].astype(str).unique())

    # 1. day switch per unit_dir (S2 rate-scaled, causal: prior days' closed fires only)
    on_map = {}
    for udir, g in fires.groupby('unit_dir', sort=False):
        day_df, _ = SD.simulate_day_switch(
            g.reset_index(drop=True),
            w_down=5,
            c_min=5,
            w_up=7,
            all_trading_days=all_days,
            rate_scaled=True,
            k_scale=SD.S2_K_SCALE,
            cap_at_s1=SD.S2_CAP_AT_S1,
        )
        for r in day_df.itertuples():
            on_map[(udir, str(r.eff_session_date))] = bool(r.on)

    # 2. off-for-the-day, same construction as engine_b_ml.compute_comparators / onoff_shadow_journal addition 2
    e = FT.classify_signals_causally(FT.load_enriched_fires())
    e['unit_dir'] = unit_dir_of(e)
    e = e.sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)
    e['is_loss'] = e['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT'])
    big = np.zeros(len(e), dtype=bool)
    for _, g in e.groupby('dist_pool'):
        for sd_ in sorted(g['eff_session_date'].astype(str).unique()):
            prior = g[(g['eff_session_date'].astype(str) < sd_) & g['is_loss']]['y']
            if len(prior) < 15:
                continue
            thr = np.quantile(-prior.values, 0.90)
            idx = g.index[(g['eff_session_date'].astype(str) == sd_) & g['is_loss'] & (-g['y'] > thr)]
            big[idx] = True
    e['sig_class_mix'] = np.where(big, 'RUN_OVER', e['sig_class_2d'])
    e['unit_session_dir'] = e['unit_dir'] + '|' + e['eff_session_date'].astype(str)
    sim = FT.simulate_unit_session_arms(e, 'unit_session_dir', sig_class_col='sig_class_mix')
    off_ids = set(sim.loc[sim['blocked_BASE_PLUS_RO1'].astype(bool), 'id'].astype(int))

    f = fires.copy()
    f['day_on'] = [on_map.get((u, str(s)), True) for u, s in zip(f['unit_dir'], f['eff_session_date'])]
    f['off_for_day'] = f['id'].astype(int).isin(off_ids)
    f['decision'] = np.where(~f['day_on'], 'BENCHED_TODAY', np.where(f['off_for_day'], 'OFF_FOR_DAY', 'TAKEN'))
    f['taken'] = f['decision'] == 'TAKEN'
    # Phase 2 per-signal skip model (shadow, walk-forward OOS 2026-09-03..; audited look 548): per-fire skip flag where scored.
    p2 = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'signal_skip_oos_rows.parquet')
    f['p2_skip'] = False
    if os.path.exists(p2):
        import pandas as pd
        o = pd.read_parquet(p2, columns=['id', 'skip_P2_GBM'])
        sk = set(o.loc[o['skip_P2_GBM'].astype(bool), 'id'].astype(int))
        f['p2_skip'] = f['id'].astype(int).isin(sk)
    f['pnl'] = f['dollars_LIVE'].astype(float)
    f['pnl_unified'] = np.where(f['taken'], f['pnl'], 0.0)
    return f, all_days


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
    last_rows = [{'id': int(r.id), 'time': str(r.fired_ts)[11:16], 'setup': r.setup_type, 'unit': r.unit_dir,
                  'decision': r.decision, 'pnl': round(float(r.pnl), 2)} for r in lf.itertuples()]
    fwd = f[s >= FORWARD_START]
    tot = lambda g: {'fires': int(len(g)), 'taken': int(g['taken'].sum()),  # noqa: E731
                     'allOn': round(float(g['pnl'].sum()), 2), 'unified': round(float(g['pnl_unified'].sum()), 2),
                     'days': int(g['eff_session_date'].nunique())}
    # Compact per-fire rows so the Models tab card can follow the tab's range + stream toggles (user 2026-11-25 "Can you add these toggles to it").
    # Row: [session date, HH:MM, setup-type index, decision bits (1 day-benched | 2 off-for-day | 4 phase-2 skip), pnl, unit index]
    types = sorted(f['setup_type'].astype(str).unique().tolist())
    units = sorted(f['unit_dir'].astype(str).unique().tolist())
    ti = {t: i for i, t in enumerate(types)}
    ui = {u: i for i, u in enumerate(units)}
    # decision bits: 1 = day switch benched, 2 = off for the day, 4 = phase 2 skip (the card ORs the bits of the models the user toggles on)
    fs = f.sort_values(['eff_session_date', 'fired_ts', 'id'])
    fire_rows = [[str(r.eff_session_date), str(r.fired_ts)[11:16], ti[str(r.setup_type)], int((not r.day_on)) | (2 if r.off_for_day else 0) | (4 if r.p2_skip else 0), round(float(r.pnl), 1), ui[str(r.unit_dir)]]
                 for r in fs.itertuples()]
    fids = set(fs['id'].astype(int))
    exit_variants = load_exit_variants(fids)
    exit_models = [{'key': v['key'], 'label': v['label'], 'note': v['note'], 'covered': len(v['map'])} for v in exit_variants]
    exit_pnl = {v['key']: [v['map'].get(int(fid), None) for fid in fs['id']] for v in exit_variants}
    # Live "today" support for the Models tab card (user 2026-11-25 "I cant see the fires live"): setup_type|session -> unit, and the
    # latest day-switch calls (decisions_by_direction.jsonl, written each morning / evening for the coming session).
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
        'p2Window': '2026-09-03..' + (str(f.loc[f['p2_skip'], 'eff_session_date'].max()) if f['p2_skip'].any() else ''),
        'types': types,
        'units': units,
        'fires': fire_rows,
        'exitModels': exit_models,
        'exitPnl': exit_pnl,
        'generatedAt': dt.datetime.now().isoformat(timespec='seconds'),
        'layers': [f'Day switch (S2 rate-scaled W5/C5/U7 k={SD.S2_K_SCALE} cap 15/20, family x direction x session)',
                   'Off for the day (1 run-over OR 2 losses OR 1 big loss; closed losses only)'],
        'pending': ['Phase 2 per-signal skip model: audited 2026-11-25, stacked on top it added +$502 (noise level), so it runs in shadow and is not a layer yet'],
        'forwardStart': FORWARD_START,
        'window': f'{all_days[0]}..{last}',
        'replay': tot(f[s < FORWARD_START]),
        'forward': tot(fwd),
        'curve': curve,
        'byFamily': fam_table(f),
        'byFamilyForward': fam_table(fwd) if len(fwd) else [],
        'lastSession': {'date': last, 'rows': last_rows, **tot(lf)},
        'note': 'Paper account: 1 MNQ per fire, fire_sim LIVE fills, $2 round trip included. Before '
                f'{FORWARD_START} is a replay of rules designed on part of this window; from {FORWARD_START} it is forward. '
                'Real cluster siblings and overlapping fires all count, so it can hold several positions at once.',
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


if __name__ == '__main__':
    main()
