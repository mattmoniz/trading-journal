"""Row 256 descriptive breakdown of the P2 (week-to-week) result, under look 799 (prereg section 4 descriptives: per style, per root,
halves). 0 counted tests. Also saves the style panel for reuse (scratch/style_tide/style_panel.parquet)."""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import styles as S, premise as P
out_p = os.path.join(P.ROOT_DIR, 'scratch', 'style_tide', 'style_panel.parquet')
if os.path.exists(out_p):
    df = pd.read_parquet(out_p)
else:
    dfs = []
    for root in S.ALL_ROOTS:
        bars = S.load_root_bars(root, S.DEFAULT_DATE_FROM, S.DEFAULT_DATE_TO)
        dfs.append(S.compute_styles_for_bars(bars, root=root, count_only=False)); del bars
    df = pd.concat(dfs, ignore_index=True); df.to_parquet(out_p)
ctrl = P.rolling_market_control(df, window=250)
rth = ctrl[ctrl.session == 'RTH']
res = {}
def p2(sub, nb=1000):
    _, _, E, T = P._panel_matrices(sub)
    if E.shape[0] < 40 or E.shape[1] == 0:
        return None
    r = P.joint_block_bootstrap(E, T, block_len=20, n_boot=nb, seed=256)
    return dict(rho=round(r['P2']['rho'], 4), p=round(r['P2']['p_raw'], 4), n_pairs=r['P2']['n_pairs'])
dcol = 'date' if 'date' in rth.columns else [c for c in rth.columns if 'date' in c][0]
res['rth_all'] = p2(rth)
for st in sorted(rth['style'].unique()):
    res[f'style_{st}'] = p2(rth[rth['style'] == st])
for rt in sorted(rth['root'].unique()):
    res[f'root_{rt}'] = p2(rth[rth['root'] == rt])
d = pd.to_datetime(rth[dcol])
res['half_2016_2019'] = p2(rth[d < '2020-01-01'])
res['half_2020_2022'] = p2(rth[d >= '2020-01-01'])
res['fade_styles_S1_S4_S5'] = p2(rth[rth['style'].isin(['S1', 'S4', 'S5'])])
res['follow_styles_S2_S3_S6'] = p2(rth[rth['style'].isin(['S2', 'S3', 'S6'])])
print(json.dumps(res, indent=1))
json.dump(res, open(os.path.join(P.ROOT_DIR, 'scratch', 'style_tide', 'p2_breakdown.json'), 'w'), indent=1)
