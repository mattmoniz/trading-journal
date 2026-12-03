"""Row 258 / C5 forward-arm N_max and calibration from the design day series (size_skip_design_series.parquet; spent window,
0 tests; reads outcomes already read under the design look, logs its own 0-test look first, hr-023).

Block-resamples whole sessions (5-session blocks) into long forward paths and scores them exactly as the forward scorer will:
y = mean of 20 twins' |day| (a fresh random 20 of the 100 per path) - |SKIP day|, e = evidence.score_for_payoff(y, shape);
PASS at the first session where e >= 80. Both registered shapes are run, each with its own null false-pass rate.
  - ALT: the history effect as observed -> median / p80 sessions to PASS (N_max = p80, rounded up to 10).
  - NULL: a random twin plays the rule (x' = |BASE| - |TWIN_j|, placebo from 20 OTHER twins) -> false-PASS share within N_max.
Output: scratch/stat_model/next_tests/size_skip_power.json"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'mining'))
import evidence as E
SRC = os.path.join(ROOT, 'scratch/stat_model/next_tests/size_skip_design_series_v3.parquet')
OUT = os.path.join(ROOT, 'scratch/stat_model/next_tests/size_skip_power.json')
BAR, HORIZON, NPATH, BLOCK = 80.0, 1500, 600, 5


def first_pass(y, shape='left'):
    """y_s = mean_k |TWIN_k,s| - |SKIP_s|: the rule's swing cut BEYOND random skipping of the same number of fires (design fix
    2026-12-03: |BASE| - |SKIP| is positive for ANY skip, so scoring it with a bar-5 placebo let random twins pass 11-22%)."""
    e, blk = E.score_for_payoff(y, shape)
    a = E.first_crossing(e, BAR)
    return -1 if a < 0 else int((a + 1) * blk)


def main():
    lk = dict(family='setup_size_forecast_20261202', dataWindow='2026-07-09..2026-11-30 (spent; 0-test design)', kind='EXPLORE', tests=0,
              label='C5 forward-arm power / N_max and null calibration from the design day series',
              script='scripts/stat_model/next_tests/size_skip_power.py', prereg='docs/SIZE_SKIP_FORWARD_PREREG_20261203.md')
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit(r.stderr[-300:])
    look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    D = pd.read_parquet(SRC)
    tw = [c for c in D if c.startswith('TWIN_')]
    B, K, T = D['BASE'].to_numpy(float), D['SKIP'].to_numpy(float), D[tw].to_numpy(float)
    n = len(D); rng = np.random.default_rng(803)
    starts = np.arange(0, n - BLOCK + 1, BLOCK)       # ALIGNED 5-session blocks = the twins' permutation blocks (count-matched)
    res = {}
    paths = []
    for _ in range(NPATH):
        idx = np.concatenate([np.arange(s, s + BLOCK) for s in rng.choice(starts, size=HORIZON // BLOCK)])
        paths.append((idx, rng.choice(T.shape[1], size=21, replace=False)))
    for shape in ('left', 'symmetric_or_right'):
        alt, null = [], []
        for idx, cols in paths:
            Tp = np.abs(T[idx][:, cols[:20]]).mean(axis=1)
            alt.append(first_pass(Tp - np.abs(K[idx]), shape))
            # NULL: a random twin plays the rule, REDRAWN per 5-session block (a fixed twin would carry its chance advantage in these
            # 104 days into every resampled path and look like a real effect); yardstick = 20 other twins, also redrawn per block.
            nb = len(idx) // BLOCK
            pick = np.array([rng.choice(T.shape[1], size=21, replace=False) for _ in range(nb)])
            Ti = np.abs(T[idx]).reshape(nb, BLOCK, T.shape[1])
            fake = np.take_along_axis(Ti, pick[:, None, 20:21].repeat(BLOCK, 1), axis=2)[..., 0].ravel()
            yard = np.take_along_axis(Ti, pick[:, None, :20].repeat(BLOCK, 1), axis=2).mean(axis=2).ravel()
            null.append(first_pass(yard - fake, shape))
        res[shape] = (np.array(alt), np.array(null))
    out_shapes = {}
    for shape, (alt, null) in res.items():
        reached = alt[alt >= 0]
        p80 = float(np.percentile(np.where(alt >= 0, alt, HORIZON + 1), 80))
        n_max = int(np.ceil(min(p80, HORIZON) / 10) * 10)
        out_shapes[shape] = dict(alt_pass_share_by_horizon=round(float((alt >= 0).mean()), 3),
                                 alt_median_sessions=None if not len(reached) else int(np.median(reached)),
                                 alt_p80_sessions=None if p80 > HORIZON else int(p80), n_max_sessions=n_max,
                                 null_false_pass_within_n_max=round(float(((null >= 0) & (null <= n_max)).mean()), 4),
                                 null_false_pass_by_horizon=round(float((null >= 0).mean()), 4))
    out = dict(look_id=look, sessions_in_design=n, paths=NPATH, horizon=HORIZON, shapes=out_shapes,
               per_session_means=dict(x=round(float((np.abs(B) - np.abs(K)).mean()), 2),
                                      y=round(float((np.abs(T).mean(axis=1) - np.abs(K)).mean()), 2)))
    json.dump(out, open(OUT, 'w'), indent=1); print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
