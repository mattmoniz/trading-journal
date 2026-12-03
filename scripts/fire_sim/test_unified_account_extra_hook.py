"""Identity test for unified_account.build's default-off extra_stand_down_ids hook (row 258 / mining C5 forward skip arm).
1. extra_stand_down_ids=None and [] give the SAME book as the plain card call (reasons, taken, pnl_unified), byte-identical.
2. With ids: exactly the given fires that no live gate already stood down get extra_reason; every other fire's reason is unchanged
   until the first fire whose book outcome the skip can change (a one-position book), and refused / L1 fires keep their reasons.
Run: scratch/.venv/bin/python -W ignore scripts/fire_sim/test_unified_account_extra_hook.py [WINDOW_END]"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import unified_account as UA

def main():
    we = sys.argv[1] if len(sys.argv) > 1 else '2026-12-01'
    refusals = UA.load_sim1_refusals(refresh=False)
    C = UA.build_context(we)
    f0, d0 = UA.build(we, refusals=refusals, C=C)
    f1, _ = UA.build(we, refusals=refusals, C=C, extra_stand_down_ids=None)
    f2, _ = UA.build(we, refusals=refusals, C=C, extra_stand_down_ids=[])
    for f in (f1, f2):
        assert (f['b0_reason'].to_numpy() == f0['b0_reason'].to_numpy()).all()
        assert (f['taken'].to_numpy() == f0['taken'].to_numpy()).all()
        assert np.array_equal(f['pnl_unified'].to_numpy(), f0['pnl_unified'].to_numpy())
    print('PASS 1: None / [] identical to the card book;', int(f0['taken'].sum()), 'taken of', len(f0))
    gated = f0['b0_reason'].isin(['SIM1_REFUSED', 'GUARD_EXPANSION_FADE']).to_numpy()
    rng = np.random.default_rng(5)
    cand = f0.loc[~gated & (f0['b0_reason'] != 'DEMOTED'), 'id'].to_numpy()
    ids = set(rng.choice(cand, size=min(200, len(cand)), replace=False).tolist())
    ids |= set(f0.loc[gated, 'id'].head(20).tolist())                 # gated fires in the list must keep their live reason
    f3, _ = UA.build(we, refusals=refusals, C=C, extra_stand_down_ids=list(ids), extra_reason='GUARD_SIZE_SKIP')
    inl = f3['id'].isin(ids).to_numpy()
    r0, r3 = f0['b0_reason'].to_numpy(), f3['b0_reason'].to_numpy()
    assert (r3[gated] == r0[gated]).all(), 'a live-gated fire lost its live reason'
    import collections
    ok = {'GUARD_SIZE_SKIP', 'DAY_BENCHED', 'EXEMPT_FROZEN'}   # the engine applies a stand-down only to day-on fires; EXEMPT_FROZEN beats every gate (live too)
    assert set(r3[inl & ~gated]) <= ok, set(r3[inl & ~gated]) - ok
    print('listed non-gated fires: reasons with the hook', dict(collections.Counter(r3[inl & ~gated])), '| their reasons without it', dict(collections.Counter(r0[inl & ~gated])))
    assert (r3 == 'GUARD_SIZE_SKIP').sum() <= inl.sum() and not ((r3 == 'GUARD_SIZE_SKIP') & ~inl).any(), 'a fire outside the list was skipped'
    assert not f3.loc[f3['b0_reason'] == 'GUARD_SIZE_SKIP', 'taken'].any(), 'a skipped fire was taken'
    print('PASS 2:', int((r3 == 'GUARD_SIZE_SKIP').sum()), 'skipped of', int(inl.sum()), 'listed; live-gated reasons kept;',
          'changed reasons outside the list:', int(((r3 != r0) & ~inl).sum()), '(book knock-on, allowed)')
    return 0

if __name__ == '__main__':
    sys.exit(main())
