"""Daily cumulative simulated P&L series (LIVE headline, plus REALISTIC fast-fill and STRESS slow-fill, 1 MNQ)
for all simulable fires. Uses the exact same filters and blind SIM_FORWARD_TEST masking as leaderboard.py.

Output: scratch/fire_sim/cum_pnl.json (compact date-aligned arrays):
  - headline_band: 'live' (or 'realistic' if dollars_LIVE absent)
  - dates: sorted session_date list
  - live / realistic / stress:
      all: cumulative $ array across all simulable fires
      kinds: { MARKET_MECHANICS, LEVEL, STRUCTURE }
      families: { <mm_family>: [...] }
      setups: { <setup_type>: [...] }

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/cum_pnl.py
"""
import os
import sys
import json
import datetime
import argparse
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
FS_DIR = os.path.dirname(os.path.abspath(__file__))
for d in (MSM_DIR, FS_DIR):
    if d not in sys.path:
        sys.path.insert(0, d)

import store
from leaderboard import load_clean_sim_data


def _cum_series(df_sub, dates, col):
    if len(dates) == 0:
        return []
    if len(df_sub) == 0:
        return [0.0] * len(dates)
    daily = df_sub.groupby(df_sub['session_date'].astype(str))[col].sum()
    aligned = daily.reindex(dates, fill_value=0.0).astype(float).cumsum()
    return [round(float(v), 2) for v in aligned.values]


def _band_payload(sdf, mm_df, dates, col):
    kinds = {
        k: _cum_series(sdf[sdf['kind'] == k], dates, col)
        for k in ('MARKET_MECHANICS', 'LEVEL', 'STRUCTURE')
    }
    families = {}
    if len(mm_df) > 0:
        for fam, g in mm_df.groupby('mm_fam', sort=True):
            families[str(fam)] = _cum_series(g, dates, col)
    setups = {}
    if len(sdf) > 0:
        for st, g in sdf.groupby('setup_type', sort=True):
            setups[str(st)] = _cum_series(g, dates, col)
    return {
        'all': _cum_series(sdf, dates, col),
        'kinds': kinds,
        'families': families,
        'setups': setups,
    }


def build_cum_pnl(sim_path, out_path=None, fires_path=None):
    loaded = load_clean_sim_data(sim_path, fires_path=fires_path)
    sdf = loaded['simulable_df'].copy()
    dates = sorted(sdf['session_date'].astype(str).unique().tolist()) if len(sdf) > 0 else []

    mm_df = sdf[sdf['kind'] == 'MARKET_MECHANICS'].copy()
    if len(mm_df) > 0:
        mm_df['mm_fam'] = mm_df['mm_family'].where(mm_df['mm_family'].notna(), mm_df['setup_type']).astype(str)

    has_live = 'dollars_LIVE' in sdf.columns and bool(sdf['dollars_LIVE'].notna().any())
    live = _band_payload(sdf, mm_df, dates, 'dollars_LIVE') if has_live else None
    realistic = _band_payload(sdf, mm_df, dates, 'dollars_R')
    stress_col = 'dollars_S' if 'dollars_S' in sdf.columns else 'dollars_R'
    stress = _band_payload(sdf, mm_df, dates, stress_col)

    setup_counts = {str(st): int(cnt) for st, cnt in sdf['setup_type'].value_counts().items()} if len(sdf) > 0 else {}
    family_counts = {str(f): int(cnt) for f, cnt in mm_df['mm_fam'].value_counts().items()} if len(mm_df) > 0 else {}

    out = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'headline_band': 'live' if has_live else 'realistic',
        'unit': '$ cumulative, 1 MNQ',
        'dates': dates,
        'counts': {
            'n_fires': int(len(sdf)),
            'n_setups': int(sdf['setup_type'].nunique()) if len(sdf) > 0 else 0,
            'n_families': int(len(family_counts)),
            'blind_masked': int(len(loaded['blind_df'])),
            'excluded_non_simulable': int(len(loaded['non_simulable_df'])),
            'days': len(dates),
        },
        'setup_counts': setup_counts,
        'family_counts': family_counts,
        'realistic': realistic,
        'stress': stress,
    }
    if live is not None:
        out['live'] = live

    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        store.atomic_write(out_path, lambda t: json.dump(out, open(t, 'w'), separators=(',', ':')))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'cum_pnl.json'))
    args = ap.parse_args()
    out = build_cum_pnl(args.sim, args.out, fires_path=args.fires)
    l_all = out['live']['all'][-1] if out.get('live') and out['live']['all'] else None
    r_all = out['realistic']['all'][-1] if out['realistic']['all'] else None
    s_all = out['stress']['all'][-1] if out['stress']['all'] else None
    print(f"Wrote {args.out}: days={out['counts']['days']}, n_fires={out['counts']['n_fires']}, setups={out['counts']['n_setups']}, families={out['counts']['n_families']}, blind_masked={out['counts']['blind_masked']}, headline={out['headline_band']}, final_LIVE={l_all}, final_R={r_all}, final_S={s_all}")


if __name__ == '__main__':
    main()
