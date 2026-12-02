#!/usr/bin/env python3
"""B0 card == Sim1 (user 2026-11-27): the card's per-fire bits, with every LIVE layer on (the UI default), must give
exactly the verified live-like engine's taken set and book; on 2026-07-09..2026-11-25 the book must equal the J146
live-like book with tell longs paused (+857.55, look 622), and with the live L1 gate (Globex; SIM_FORWARD_TEST exempt as live, J162) +2,182.05 (was +2,017.55, look 623).
Since the 2026-12-01 fill fix (a fill already through t1 gets no target exit, as live): -1,592.95 / -268.45.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/test_unified_account_bits.py"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unified_account as UA  # noqa: E402

LIVE_ON = 1 | 2 | 8 | 16 | 32 | 64 | 128   # UI default: every layer on except the tested Phase-2 skip (4)


def check(l1, refusals=None):
    os.environ['SIM1_EXPANSION_FADE_GATE'] = 'true' if l1 else 'false'
    f, days = UA.build('2026-11-26', refusals=refusals)
    bits = np.array([UA.decision_bits(r, p) for r, p in zip(f['b0_reason'], f['p2_skip'])])
    client_taken = (bits & LIVE_ON) == 0
    eng_taken = f['taken'].to_numpy(dtype=bool)
    assert (client_taken == eng_taken).all(), f'client vs engine taken differ on {int((client_taken != eng_taken).sum())} fires'
    m = (f['eff_session_date'].astype(str) <= '2026-11-25').to_numpy()
    book = round(float(np.where(eng_taken & m, f['pnl'].astype(float), 0.0).sum()), 2)
    book_u = round(float(f.loc[m, 'pnl_unified'].sum()), 2)
    print(f'L1={l1} refusals={refusals is not None}: replay 07-09..11-25 book {book} (pnl_unified {book_u}), taken {int((eng_taken & m).sum())}')
    return book, book_u, f


b0, u0, _ = check(False, refusals=None)
assert abs(b0 - -1592.95) < 0.01 and abs(u0 - -1592.95) < 0.01, b0   # identity test: empty refusal set == prior card
b1, u1, _ = check(True, refusals=None)
assert abs(b1 - -268.45) < 0.01 and abs(u1 - -268.45) < 0.01, b1   # identity test: empty refusal set == prior card

ref = UA.load_sim1_refusals(refresh=False)
assert ref is not None, 'sim1_refusals.json must exist for parity bits check'
_, _, f_ref = check(True, refusals=ref)
assert not (f_ref['sim1_refused'] & f_ref['taken']).any(), 'SIM1_REFUSED fire was taken!'
print('UNIFIED ACCOUNT BITS OK: identity (empty refusals) + card == verified live-like engine with SIM1_REFUSED')
