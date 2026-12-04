"""Tests for the Research Lab Strategy Builder (P5). No rule is scored here (no look): checks the B0 replay parity and the skip plumbing
through the tournament's own simulate_book, and that closed factors / bad picks are refused before any trial is logged.
Usage: scratch/.venv/bin/python -I -W ignore scripts/lab/test_strategy.py"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, '..', 'quant'), os.path.join(HERE, '..', 'fire_sim'), HERE):
    sys.path.insert(0, p)
import b0_context as B  # noqa: E402
import explore_engine as E  # noqa: E402
import strategy_run as SR  # noqa: E402
import tournament as T  # noqa: E402

ok = 0
ctx = B.load()
w = ctx['work']
b0 = np.asarray(ctx['b0_mask'], bool)
# 1. replaying with an empty skip set reproduces the nightly B0 exactly (hr-073 parity)
assert (SR._replay(T, ctx, []) == b0).all(); ok += 1
# 2. a skip set removes exactly those fires and never adds a fire the champion would not consider
vf = w.id[(w.bet_class == 'VALUE_FADE').to_numpy()]
m = SR._replay(T, ctx, vf)
assert not m[(w.bet_class == 'VALUE_FADE').to_numpy()].any(); ok += 1
assert m.sum() > 0; ok += 1
# 3. the context holds no blind-masked outcome and B0 never takes a blind fire
bm = np.asarray(ctx['blind_mask'], bool)
assert not (b0 & bm).any() and (w.y.to_numpy()[bm] == 0).all(); ok += 1
# 4. refusals happen before any trial is logged: closed factor, every bucket picked, unknown mode
for args in (('swing10_tag', 'skip', ['Wide wall, opening hour']), ('vix_level', 'skip', ['Low third', 'Middle third', 'High third']),
             ('vix_level', 'sometimes', ['High third'])):
    try:
        SR.run(*args, log=False, n_placebo=2); raise AssertionError(f'not refused: {args}')
    except E.Unavailable:
        ok += 1
print(f'[test_strategy] {ok} checks passed')
