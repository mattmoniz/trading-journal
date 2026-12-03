"""Unit tests for c5_skip_forward.twin_ids (pure; no data). Run: scratch/.venv/bin/python -m unittest scripts/stat_model/test_c5_skip_forward.py"""
import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c5_skip_forward as F


def setup(n_sess=12, seed=1):
    rng = np.random.default_rng(seed)
    sess = [f'2026-12-{d:02d}' for d in range(1, n_sess + 1)]
    pool = {s: np.arange(i * 1000, i * 1000 + int(rng.integers(5, 40))) for i, s in enumerate(sess)}
    cnt = {s: (len(pool[s]) if rng.random() < 0.25 else 0) for s in sess}     # clustered: some sessions all, most none
    return sess, pool, cnt


class TwinTests(unittest.TestCase):
    def test_block_counts_match(self):
        sess, pool, cnt = setup()
        for k in range(20):
            ids = set(F.twin_ids(sess, pool, cnt, k))
            for b0 in range(0, len(sess), F.TWIN_BLOCK):
                blk = sess[b0:b0 + F.TWIN_BLOCK]
                tw = sum(len(ids & set(pool[s].tolist())) for s in blk)
                self.assertEqual(tw, sum(cnt[s] for s in blk))

    def test_caps_and_subset(self):
        sess, pool, cnt = setup(seed=3)
        ids = F.twin_ids(sess, pool, cnt, 0)
        self.assertEqual(len(ids), len(set(ids)))
        allp = set(np.concatenate(list(pool.values())).tolist())
        self.assertTrue(set(ids) <= allp)

    def test_complete_block_stable_when_sessions_added(self):
        sess, pool, cnt = setup(n_sess=12)
        a = set(F.twin_ids(sess[:10], pool, cnt, 4))
        b = set(F.twin_ids(sess, pool, cnt, 4))
        first10 = set(np.concatenate([pool[s] for s in sess[:10]]).tolist())
        self.assertEqual(a, b & first10)

    def test_days_permuted(self):
        sess, pool, cnt = setup(n_sess=5, seed=7)
        cnt = {s: 0 for s in sess}; cnt[sess[0]] = 3
        days = set()
        for k in range(30):
            ids = set(F.twin_ids(sess, pool, cnt, k))
            days |= {s for s in sess if ids & set(pool[s].tolist())}
        self.assertGreater(len(days), 2)


if __name__ == '__main__':
    unittest.main()
