"""Lookahead tests for the setup selector (prereg docs/SETUP_SELECTOR_WALKFORWARD_PREREG_20261124.md step 1). Uses RANDOM synthetic labels only, never the real outcomes.
Run alone before --run: scratch/.venv/bin/python scripts/setup_selector/test_selector.py"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import data as D, run as R

fails = 0
def ok(name, cond, extra=''):
    global fails; print(('PASS' if cond else 'FAIL'), name, extra); fails += 0 if cond else 1

rows = D.load_rows(False); b1, b5 = D.load_1m(), D.load_5m()
rg = np.random.default_rng(5)
rows['net'] = rg.normal(-4, 30, len(rows)) + rows.setup_type.map(lambda s: (hash(s) % 7) - 3)    # synthetic labels with a little per-type structure
rows = pd.concat([rows, D.features(rows, b1, b5)], axis=1)
base, _ = R.walk_forward(rows.copy())

# 1) label poison: every label of a row RESOLVED on/after the cutoff replaced; predictions for weeks starting on/before the cutoff unchanged
cut = pd.Timestamp('2026-09-14')
p = rows.copy(); m = (p.resolved_at >= cut).values; p.loc[m, 'net'] = rg.normal(50, 100, m.sum())
pz, _ = R.walk_forward(p)
wk = base.week <= '2026-09-14'
ok('label poison: Arm A predictions unchanged for weeks starting <= cutoff', np.allclose(base.pa[wk], pz.pa[wk]), f'({wk.sum()} rows)')
ok('label poison: Arm B predictions unchanged for weeks starting <= cutoff', np.allclose(base.pb[wk], pz.pb[wk]))
ok('label poison: later weeks DO change (test not vacuous)', not np.allclose(base.pa[~wk], pz.pa[~wk]))

# 2) feature poison: 1-minute and 5-minute bars from T on scrambled; features of fires at or before T unchanged
T = pd.Timestamp('2026-10-01 12:00')
b1p = b1.copy(); b1p.loc[b1p.index >= T, ['h', 'l', 'c', 'tr']] *= 1.5
b5p = b5.copy(); b5p.loc[b5p.index >= T - pd.Timedelta(minutes=5) + pd.Timedelta(seconds=1), ['c', 'poc', 'vah', 'val', 'h', 'l', 'tr']] *= 1.5
f0, f1 = D.features(rows, b1, b5), D.features(rows, b1p, b5p)
early = (rows.fired_at.dt.floor('min') <= T).values
same = np.allclose(f0[early].values, f1[early].values, equal_nan=True)
ok('feature poison: features of fires at or before T unchanged', same, f'({early.sum()} fires)')
ok('feature poison: later fires DO change (not vacuous)', not np.allclose(f0[~early].values, f1[~early].values, equal_nan=True))

# 3) EB sanity on a realistic book: 200 zero-skill cells (mean -4, sd 30, 30 fires each), one real cell (+6, 400 fires), one 3-fire lucky cell at +25 (about 1.7 SE above zero skill)
cells = []
for c in range(200): cells += [(f'z{c}', x) for x in rg.normal(-4, 30, 30)]
cells += [('real', x) for x in rg.normal(6, 30, 400)] + [('lucky', 25.0)] * 3
mdl = R.M.fit_eb(pd.DataFrame(cells, columns=['cell', 'net']))
ok('EB: the 3-fire lucky cell is shrunk close to -4 (below $0)', mdl['cells']['lucky'] < 0, f"(lucky {mdl['cells']['lucky']:.1f}, kappa {mdl['kappa']:.0f})")
ok('EB: the 400-fire real cell keeps most of its edge (> $0)', mdl['cells']['real'] > 0, f"(real {mdl['cells']['real']:.1f})")
print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
