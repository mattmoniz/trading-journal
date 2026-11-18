"""Descriptive report card: MARKET_MECHANICS simulated REALISTIC $/trade split by causal level context.

Logs ONE EXPLORE look via scripts/msm/log_look.mjs (family='level_conviction_reportcard_20261118', tests=0)
BEFORE reading or joining fire_sim_outcomes.parquet. Refuses to run if look logging fails.

Reuses scripts/fire_sim/leaderboard.py (load_clean_sim_data: cluster primary, REAL_TRADE_FILTER,
create_lag_min <= 5m, valid_geometry, SIMULABLE_MODELS, blind SIM_FORWARD_TEST masking).
Conviction use is SKIP-ONLY (hypotheses only, never tuned/selected here).

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/level_reportcard.py
"""
import os
import sys
import json
import math
import datetime
import argparse
import subprocess
import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
FS_DIR = os.path.join(ROOT, 'scripts', 'fire_sim')
for d in (MSM_DIR, FS_DIR):
    if d not in sys.path:
        sys.path.insert(0, d)

import store
from leaderboard import load_clean_sim_data, APPROXIMATE_FAMILIES

THIN_N = 20
PROX_KEYS = ['AT_LEVEL', 'NEAR', 'OPEN']
CONF_KEYS = ['0', '1', '2+']
AGREE_KEYS = ['YES', 'NO', 'NONE']
SIDE_KEYS = ['TOWARD', 'AWAY', 'AT']


def log_reportcard_look(data_window='2026-06-15..2026-11-17 (fire_sim_outcomes MARKET_MECHANICS, blind excluded)'):
    """Log ONE EXPLORE look (tests=0) BEFORE joining outcomes; raises on failure."""
    payload = {
        'family': 'level_conviction_reportcard_20261118',
        'dataWindow': data_window,
        'kind': 'EXPLORE',
        'tests': 0,
        'label': 'Descriptive level-context report card for MARKET_MECHANICS fires (no rule selected)',
        'script': 'scripts/fire_sim/level_reportcard.py',
        'ref': 'level_conviction_reportcard_20261118_explore_v1',
    }
    r = subprocess.run(
        ['node', os.path.join(MSM_DIR, 'log_look.mjs'), json.dumps(payload)],
        capture_output=True, text=True, cwd=ROOT,
    )
    if r.returncode != 0:
        raise RuntimeError(f'log_look failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1]).get('id')


def day_block_ci80(df_cell, col='dollars_R', reps=2000, seed=20261118):
    """80% day-block bootstrap CI (10th..90th percentile) clustered by session_date."""
    if len(df_cell) == 0:
        return None
    day_arrays = [g[col].astype(float).values for _, g in df_cell.groupby('session_date', sort=True)]
    g_days = len(day_arrays)
    if g_days < 2:
        return None
    rng = np.random.default_rng(seed)
    sums = np.array([float(a.sum()) for a in day_arrays], dtype=float)
    cnts = np.array([len(a) for a in day_arrays], dtype=float)
    idx = rng.integers(0, g_days, size=(reps, g_days))
    boot_means = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    lo, hi = np.quantile(boot_means, [0.10, 0.90])
    return [round(float(lo), 2), round(float(hi), 2)]


def cell_stats(df_cell, col='dollars_R'):
    n = int(len(df_cell))
    if n == 0:
        return {'n': 0, 'days': 0, 'mean': None, 'ci80': None, 'thin': True}
    days = int(df_cell['session_date'].nunique())
    mean = round(float(df_cell[col].astype(float).mean()), 2)
    ci80 = day_block_ci80(df_cell, col=col)
    return {
        'n': n,
        'days': days,
        'mean': mean,
        'ci80': ci80,
        'thin': bool(n < THIN_N),
    }


def _split_dict(df_grp, col_name, keys):
    out = {}
    for k in keys:
        sub = df_grp[df_grp[col_name] == k]
        out[k] = cell_stats(sub)
    return out


def _summarize_group(name, df_grp, approximate=False):
    at_lvl = df_grp[df_grp['proximity_bucket'] == 'AT_LEVEL']
    return {
        'family': name,
        'approximate': bool(approximate),
        'overall': cell_stats(df_grp),
        'proximity': _split_dict(df_grp, 'proximity_bucket', PROX_KEYS),
        'confluence': _split_dict(df_grp, 'confluence_bucket', CONF_KEYS),
        'level_fade_agree': _split_dict(df_grp, 'prior_level_fire_agree', AGREE_KEYS),
        'side': _split_dict(df_grp, 'side', SIDE_KEYS),
        'at_level_side': _split_dict(at_lvl, 'side', ['TOWARD', 'AWAY']),
    }


def _fmt_h_cell(c):
    if not c or c.get('mean') is None:
        return 'n/a'
    ci = f"[{c['ci80'][0]:+.2f}, {c['ci80'][1]:+.2f}]" if c.get('ci80') else '[n/a]'
    return f"{c['mean']:+.2f}/tr 80% CI {ci} (n={c['n']}, {c['days']}d)"


def derive_hypotheses(pooled, families):
    """Return at most 3 descriptive SKIP-ONLY candidate hypotheses (one line each) based on non-thin pooled cells."""
    prox = pooled.get('proximity', {})
    conf = pooled.get('confluence', {})
    agr = pooled.get('level_fade_agree', {})
    hyps = []

    near_c, at_c = prox.get('NEAR'), prox.get('AT_LEVEL')
    if near_c and not near_c.get('thin') and at_c and not at_c.get('thin'):
        hyps.append(
            f"Skip MARKET_MECHANICS fires in the NEAR zone (0.1 < |dist|/range <= 0.3): {_fmt_h_cell(near_c)} vs {_fmt_h_cell(at_c)} at a key level."
        )

    no_a, yes_a = agr.get('NO'), agr.get('YES')
    if no_a and not no_a.get('thin') and yes_a and not yes_a.get('thin'):
        hyps.append(
            f"Skip MARKET_MECHANICS fires when a prior-30m causal LEVEL-kind fire within 0.1 x range disagreed in direction: {_fmt_h_cell(no_a)} vs {_fmt_h_cell(yes_a)} when agreeing."
        )

    c0, c2 = conf.get('0'), conf.get('2+')
    if c0 and not c0.get('thin') and c2 and not c2.get('thin'):
        hyps.append(
            f"Skip MARKET_MECHANICS fires with 0 confluent key levels within 0.1 x range: {_fmt_h_cell(c0)} vs {_fmt_h_cell(c2)} with 2+ confluent levels."
        )

    return hyps[:3]


def _fmt_cell(c):
    if not c or c['n'] == 0:
        return 'n=0 (thin)'
    ci = f"[{c['ci80'][0]:+.2f}, {c['ci80'][1]:+.2f}]" if c.get('ci80') else '[n/a]'
    flag = ' thin' if c.get('thin') else ''
    return f"{c['mean']:+.2f} {ci} (n={c['n']}, {c['days']}d{flag})"


def render_markdown(card):
    lines = [
        '# Market-Mechanics Level Conviction Report Card',
        '',
        f"- Generated: `{card['generatedAt']}`",
        f"- Window: `{card['window'][0]} .. {card['window'][1]}` | Scale: Head 1 `forecast_range_pts` where causal else 20d rolling 60m ATR (`RTH`/`GBX`)",
        f"- Population: `MARKET_MECHANICS` clean simulable (`n={card['counts']['n_mm']}` across `{card['counts']['days']}` sessions; `{card['counts']['blind_masked_mm']}` blind forward fires excluded, zero P&L shown)",
        f"- Look ledger: family `{card['look']['family']}` (`EXPLORE`, `tests=0`, look_id=`{card['look']['id']}`)",
        f"- Note: **{card['label']}** (skip-only conviction framing; no rule selected or tuned here).",
        '',
        '## Pooled Summary',
        '',
        f"- **POOLED** (`n={card['pooled']['overall']['n']}`, `{card['pooled']['overall']['days']}d`): mean `{card['pooled']['overall']['mean']:+.2f}`/tr, 80% CI `{card['pooled']['overall']['ci80']}`",
        '',
    ]

    for title, sec_key, keys in [
        ('By Proximity (`AT_LEVEL <= 0.1 range`, `NEAR <= 0.3`, `OPEN > 0.3`)', 'proximity', PROX_KEYS),
        ('By Confluence (`0 / 1 / 2+` causal key levels within `0.1 x range`)', 'confluence', CONF_KEYS),
        ('By Prior-30m LEVEL-Kind Fire Agreement (`YES / NO / NONE` within `0.1 x range`)', 'level_fade_agree', AGREE_KEYS),
    ]:
        lines.append(f'### {title}')
        lines.append('')
        lines.append('| Family | Overall | ' + ' | '.join(keys) + ' |')
        lines.append('| --- | --- | ' + ' | '.join(['---'] * len(keys)) + ' |')
        all_rows = [card['pooled']] + card['families']
        for r in all_rows:
            nm = f"**{r['family']}**" if r['family'] == 'POOLED' else (f"{r['family']} [approx]" if r.get('approximate') else r['family'])
            cells = [_fmt_cell(r['overall'])] + [_fmt_cell(r[sec_key].get(k)) for k in keys]
            lines.append(f"| {nm} | " + ' | '.join(cells) + ' |')
        lines.append('')

    lines.append('## Candidate Skip-Only Hypotheses (max 3, descriptive only)')
    lines.append('')
    if card['hypotheses']:
        for i, h in enumerate(card['hypotheses'], 1):
            lines.append(f'{i}. {h}')
    else:
        lines.append('_None listed._')
    lines.append('')
    return '\n'.join(lines)


def build_reportcard(
    sim_path,
    ctx_path,
    fires_path=None,
    out_json=None,
    out_md=None,
    require_look=True,
    look_fn=None,
):
    """Build descriptive level-conviction report card. Logs look BEFORE joining outcomes."""
    look_id = None
    if require_look:
        fn = look_fn or log_reportcard_look
        look_id = fn()

    # Load outcomes ONLY AFTER look logging succeeded
    loaded = load_clean_sim_data(sim_path, fires_path=fires_path)
    sim_df = loaded['simulable_df']
    blind_df = loaded['blind_df']

    mm_sim = sim_df[sim_df['kind'] == 'MARKET_MECHANICS'].copy()
    blind_mm_n = int((blind_df['kind'] == 'MARKET_MECHANICS').sum()) if len(blind_df) > 0 else 0

    ctx = pd.read_parquet(ctx_path)
    ctx_cols = [
        'id', 'range_scale_pts', 'range_scale_source', 'level_found',
        'nearest_level_name', 'nearest_level_formation', 'abs_dist_pts', 'abs_dist_range',
        'proximity_bucket', 'side', 'toward_dist_range',
        'confluence_count', 'confluence_bucket',
        'prior_level_fire_30m', 'prior_level_fire_agree',
    ]
    merged = mm_sim.merge(ctx[ctx_cols], on='id', how='inner')
    assert len(merged) == len(mm_sim), f'level_context missing {len(mm_sim) - len(merged)} MARKET_MECHANICS rows'

    pooled = _summarize_group('POOLED', merged)
    fam_rows = []
    for fam, g in merged.groupby('mm_family', sort=True):
        fam_rows.append(_summarize_group(str(fam), g, approximate=(str(fam) in APPROXIMATE_FAMILIES)))
    fam_rows.sort(key=lambda r: (-r['overall']['n'], r['family']))

    hyps = derive_hypotheses(pooled, fam_rows)[:3]

    card = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'label': 'history: hypotheses only, judged forward',
        'look': {
            'id': look_id,
            'family': 'level_conviction_reportcard_20261118',
            'kind': 'EXPLORE',
            'tests': 0,
        },
        'window': [
            str(merged['session_date'].min()) if len(merged) else None,
            str(merged['session_date'].max()) if len(merged) else None,
        ],
        'counts': {
            'n_mm': int(len(merged)),
            'days': int(merged['session_date'].nunique()) if len(merged) else 0,
            'blind_masked_mm': blind_mm_n,
            'thin_threshold': THIN_N,
        },
        'pooled': pooled,
        'families': fam_rows,
        'hypotheses': hyps,
    }

    if out_json:
        os.makedirs(os.path.dirname(out_json), exist_ok=True)
        store.atomic_write(out_json, lambda t: json.dump(card, open(t, 'w'), indent=2))
    if out_md:
        os.makedirs(os.path.dirname(out_md), exist_ok=True)
        md_text = render_markdown(card)
        store.atomic_write(out_md, lambda t: open(t, 'w').write(md_text))
    return card


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--ctx', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'level_context.parquet'))
    ap.add_argument('--fires', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'level_reportcard.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'level_reportcard.md'))
    ap.add_argument('--no-log-look', action='store_true')
    args = ap.parse_args()

    card = build_reportcard(
        args.sim,
        args.ctx,
        fires_path=args.fires,
        out_json=args.out_json,
        out_md=args.out_md,
        require_look=not args.no_log_look,
    )
    print(f"Wrote {args.out_json} and {args.out_md}: n_mm={card['counts']['n_mm']}, blind_masked_mm={card['counts']['blind_masked_mm']}, look_id={card['look']['id']}")
    print(render_markdown(card))


if __name__ == '__main__':
    main()
