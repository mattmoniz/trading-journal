"""
Unit tests for Phase 0 delta-absorption sweep reversal (J60).
Covers:
1. Causality: poisoning any future bar (> m+1) or future session never changes a trigger.
2. 3-bar pierce & snap logic on synthetic bars (both SHORT and mirrored LONG).
3. D3 / dur3 percentile windows strictly prior-session (current session edits do not shift thresholds).
4. Sealed window assertion (2025-05-17..2026-06-14 raises AssertionError).
5. Roll-week parity check on known dates.
"""
import os
import sys
import unittest
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import delta_absorption_p0 as p0


def _make_synthetic_session(
    date: str,
    n_bars: int = 80,
    base_price: float = 20000.0,
    d3_fill: float = 0.0,
    dur_sec: float = 30.0,
) -> dict:
    """Build a synthetic RTH session with flat/quiet bars for prior-window or trigger testing."""
    st = np.arange(n_bars, dtype=np.float64) * dur_sec + 56000.0
    en = st + dur_sec
    o = np.full(n_bars, base_price, dtype=np.float64)
    h = np.full(n_bars, base_price + 1.0, dtype=np.float64)
    l = np.full(n_bars, base_price - 1.0, dtype=np.float64)
    c = np.full(n_bars, base_price, dtype=np.float64)
    # Split 500 contracts according to d3_fill in [-1, 1] -> per-bar delta = 500 * d3_fill
    ask = np.full(n_bars, 250.0 + 250.0 * d3_fill, dtype=np.float64)
    bid = 500.0 - ask
    raw = {
        "date": date,
        "st": st,
        "en": en,
        "o": o,
        "h": h,
        "l": l,
        "c": c,
        "v": np.full(n_bars, 500.0),
        "bid": bid,
        "ask": ask,
        "ntr": np.full(n_bars, 200.0),
    }
    sess = p0.extract_rth_session(raw, set())
    assert sess is not None
    return sess


def _make_20_priors() -> list:
    priors = []
    for i in range(20):
        # Mix of d3_fill in [-0.4, +0.4] and dur_sec in [10, 60] across sessions
        d3_f = -0.3 + 0.6 * (i / 19.0)
        dur = 10.0 + 50.0 * (i / 19.0)
        s = _make_synthetic_session(f"2023-03-{i+1:02d}", n_bars=80, base_price=20000.0, d3_fill=d3_f, dur_sec=dur)
        # Give realistic RTH range (~200 pts) so adr20=200
        s["h"][0] = 20100.0
        s["l"][0] = 19900.0
        priors.append(s)
    return priors


class TestDeltaAbsorptionP0(unittest.TestCase):
    def test_sealed_window_asserted(self):
        with self.assertRaises(AssertionError):
            p0.assert_no_sealed(["2025-05-17"], "unit_test")
        with self.assertRaises(AssertionError):
            p0.assert_no_sealed(["2026-06-14"], "unit_test")
        with self.assertRaises(AssertionError):
            p0.load_bars_500v("/tmp/2025-06-01.bars.tsv")
        p0.assert_no_sealed(["2025-05-16", "2026-06-15"], "unit_test_ok")

    def test_synthetic_short_and_mirrored_long(self):
        priors = _make_20_priors()
        prior_idx = p0.PriorWindowIndex(priors)
        lvl = 20050.0
        preopen = {"ONH": lvl}

        # 1. SHORT: approach from below (O[k-2] <= L), pierce above, high D3 (>=P90), stalled, urgent pace, snap at m=k+1
        sess_s = _make_synthetic_session("2023-04-03", n_bars=80, base_price=20045.0, d3_fill=0.0, dur_sec=5.0)
        k = 20
        # k-2..k: O[k-2]=20045 <= 20050, H[k-1]=20054 > 20050, C[k]=20045 (stalled), D3 very positive
        sess_s["o"][k - 2] = 20045.0
        sess_s["h"][k - 1] = 20054.0
        sess_s["c"][k] = 20045.5
        sess_s["ask"][k - 2 : k + 1] = 480.0
        sess_s["bid"][k - 2 : k + 1] = 20.0
        # At k, keep ask > bid so snap does NOT fire at k; snap fires at m = k+1 with C[k+1] < L and ask < bid
        sess_s["c"][k + 1] = 20044.0
        sess_s["ask"][k + 1] = 100.0
        sess_s["bid"][k + 1] = 400.0
        sess_s["d3"][2:] = (sess_s["ask"][2:] - sess_s["bid"][2:] + sess_s["ask"][1:-1] - sess_s["bid"][1:-1] + sess_s["ask"][:-2] - sess_s["bid"][:-2]) / 1500.0

        trigs_s, _ = p0.detect_session_triggers(sess_s, preopen, prior_idx)
        short_hits = [t for t in trigs_s if t["level"] == "ONH" and t["side"] == "SHORT"]
        self.assertEqual(len(short_hits), 1)
        self.assertEqual(short_hits[0]["k"], k)
        self.assertEqual(short_hits[0]["m"], k + 1)

        # 2. Mirrored LONG: approach from above (O[k-2] >= L), pierce below at bar k, low D3 (<=P10), stalled, urgent pace, snap at m=k
        sess_l = _make_synthetic_session("2023-04-03", n_bars=80, base_price=20055.0, d3_fill=0.0, dur_sec=5.0)
        sess_l["o"][k - 2] = 20055.0
        sess_l["l"][k] = 20046.0
        sess_l["c"][k] = 20054.5
        sess_l["ask"][k - 2 : k] = 20.0
        sess_l["bid"][k - 2 : k] = 480.0
        # At k: snap immediately (C[k] > L and ask[k] > bid[k]) while D3[k] still <= P10
        sess_l["ask"][k] = 260.0
        sess_l["bid"][k] = 240.0
        sess_l["d3"][2:] = (sess_l["ask"][2:] - sess_l["bid"][2:] + sess_l["ask"][1:-1] - sess_l["bid"][1:-1] + sess_l["ask"][:-2] - sess_l["bid"][:-2]) / 1500.0

        trigs_l, _ = p0.detect_session_triggers(sess_l, {"ONL": lvl}, prior_idx)
        long_hits = [t for t in trigs_l if t["level"] == "ONL" and t["side"] == "LONG"]
        self.assertEqual(len(long_hits), 1)
        self.assertEqual(long_hits[0]["k"], k)
        self.assertEqual(long_hits[0]["m"], k)

    def test_causality_poisoned_future_bar(self):
        priors = _make_20_priors()
        prior_idx = p0.PriorWindowIndex(priors)
        preopen = {"ONH": 20050.0}
        sess = _make_synthetic_session("2023-04-03", n_bars=80, base_price=20045.0, d3_fill=0.0, dur_sec=5.0)
        k = 20
        sess["o"][k - 2] = 20045.0
        sess["h"][k - 1] = 20054.0
        sess["c"][k] = 20045.5
        sess["ask"][k - 2 : k + 1] = 480.0
        sess["bid"][k - 2 : k + 1] = 20.0
        sess["c"][k + 1] = 20044.0
        sess["ask"][k + 1] = 100.0
        sess["bid"][k + 1] = 400.0
        sess["d3"][2:] = (sess["ask"][2:] - sess["bid"][2:] + sess["ask"][1:-1] - sess["bid"][1:-1] + sess["ask"][:-2] - sess["bid"][:-2]) / 1500.0

        base_trigs, _ = p0.detect_session_triggers(sess, preopen, prior_idx)
        self.assertEqual(len(base_trigs), 1)
        m = base_trigs[0]["m"]

        # Poison all bars strictly after entry bar m+1 (and even H/L/C/vol of m+1 itself)
        sess_poison = {k_: (v.copy() if isinstance(v, np.ndarray) else v) for k_, v in sess.items()}
        sess_poison["h"][m + 1 :] = 99999.0
        sess_poison["l"][m + 1 :] = 1.0
        sess_poison["c"][m + 1 :] = 99999.0
        sess_poison["o"][m + 2 :] = 99999.0
        sess_poison["ask"][m + 1 :] = 500.0
        sess_poison["bid"][m + 1 :] = 0.0

        poison_trigs, _ = p0.detect_session_triggers(sess_poison, preopen, prior_idx)
        self.assertEqual(base_trigs[0], poison_trigs[0])

    def test_percentiles_strictly_prior_session(self):
        priors = _make_20_priors()
        prior_idx = p0.PriorWindowIndex(priors)
        preopen = {"ONH": 20050.0}
        sess1 = _make_synthetic_session("2023-04-03", n_bars=80, base_price=20045.0, d3_fill=0.0, dur_sec=5.0)
        k = 20
        sess1["o"][k - 2] = 20045.0
        sess1["h"][k - 1] = 20054.0
        sess1["c"][k] = 20045.5
        sess1["ask"][k - 2 : k + 1] = 480.0
        sess1["bid"][k - 2 : k + 1] = 20.0
        sess1["c"][k + 1] = 20044.0
        sess1["ask"][k + 1] = 100.0
        sess1["bid"][k + 1] = 400.0
        sess1["d3"][2:] = (sess1["ask"][2:] - sess1["bid"][2:] + sess1["ask"][1:-1] - sess1["bid"][1:-1] + sess1["ask"][:-2] - sess1["bid"][:-2]) / 1500.0

        # Mutate other bars in sess1 (e.g. bar 5..15 and bar 50..70) with extreme D3 and dur3
        sess2 = {k_: (v.copy() if isinstance(v, np.ndarray) else v) for k_, v in sess1.items()}
        sess2["d3"][5:15] = 0.99
        sess2["dur3"][5:15] = 0.1
        sess2["d3"][50:70] = 0.99
        sess2["dur3"][50:70] = 0.1

        t1, _ = p0.detect_session_triggers(sess1, preopen, prior_idx)
        t2, _ = p0.detect_session_triggers(sess2, preopen, prior_idx)
        self.assertEqual(t1, t2)

    def test_roll_week_known_dates(self):
        # 2024-03: 2nd Thu = 2024-03-14, 3rd Fri = 2024-03-15, Mon before = 2024-03-11 -> wait: 1st Fri is 2024-03-01!
        # Let's check 2024-03: Mar 1=Fri, Mar 7=Thu(1st), Mar 8=Fri(2nd), Mar 14=Thu(2nd), Mar 15=Fri(3rd), Mon before=Mar 11.
        # In acdShared.js: while (curr <= mondayBefore), so when 2nd Thu (Mar 14) > Mon before (Mar 11), loop is empty.
        # When 2nd Thu < Mon before, e.g. 2024-06: Jun 1=Sat, Jun 6=Thu(1st), Jun 13=Thu(2nd), Jun 21=Fri(3rd), Mon before=Jun 17 -> Jun 13..17.
        self.assertTrue(p0.is_inside_nq_roll_week("2024-06-13"))
        self.assertTrue(p0.is_inside_nq_roll_week("2024-06-17"))
        self.assertFalse(p0.is_inside_nq_roll_week("2024-06-18"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
