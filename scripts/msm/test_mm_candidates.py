"""Synthetic bar unit tests + cv-118 future-bar poisoning causality tests for MM1..MM6."""
import os
import sys
import unittest
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import mm_candidates as MM


def make_base_session(start_sec=55800, n_bars=400, base_px=20000.0):
    sec = np.arange(n_bars, dtype=np.int64) * 60 + start_sec
    o = np.full(n_bars, base_px, dtype=float)
    h = np.full(n_bars, base_px + 2.0, dtype=float)
    l = np.full(n_bars, base_px - 2.0, dtype=float)
    c = np.full(n_bars, base_px, dtype=float)
    v = np.full(n_bars, 500.0, dtype=float)
    buy = np.full(n_bars, 250.0, dtype=float)
    sell = np.full(n_bars, 250.0, dtype=float)
    return sec, o, h, l, c, v, buy, sell


def make_arr(sec, o, h, l, c, v, buy, sell):
    return dict(
        sec=sec, o=o, h=h, l=l, c=c, v=v, buy=buy, sell=sell,
        atr15=MM.compute_atr15(h, l, c), cb=sec // 1800,
    )


def poison_future(arr, i_cut):
    """Poison all bars strictly after i_cut with extreme values."""
    out = {}
    for k in ('sec', 'o', 'h', 'l', 'c', 'v', 'buy', 'sell'):
        a = arr[k].copy()
        if k != 'sec':
            a[i_cut + 1:] = 999999.0 if k in ('h', 'v', 'buy') else 1.0
        out[k] = a
    out['atr15'] = MM.compute_atr15(out['h'], out['l'], out['c'])
    out['cb'] = out['sec'] // 1800
    return out


def make_qstore():
    qs = MM.ClockQuantileStore(window_sessions=20, min_sessions=1, min_obs=1)
    cbs = np.arange(0, 48, dtype=np.int64)
    for d in range(5):
        ds = f'2024-01-0{d+1}'
        qs.add_session_metric('vol1', ds, cbs, np.full(len(cbs), 500.0))
        qs.add_session_metric('range15', ds, cbs, np.full(len(cbs), 20.0))
        qs.add_session_metric('disp930', ds, cbs, np.full(len(cbs), 20.0))
        qs.add_session_metric('rth_range', ds, cbs, np.full(len(cbs), 40.0))
        qs.add_session_metric('bar_range', ds, cbs, np.full(len(cbs), 4.0))
        qs.add_session_metric('absdelta3', ds, cbs, np.full(len(cbs), 400.0))
        qs.add_session_metric('vol3', ds, cbs, np.full(len(cbs), 1200.0))
    return qs


class TestMMCandidates(unittest.TestCase):
    def test_mm1_trigger_and_causality(self):
        # Overnight bars 0..50 (sec 50000..53000) then RTH 55800..
        sec_on = np.arange(50000, 53000, 60, dtype=np.int64)
        sec_rth = np.arange(55800, 62000, 60, dtype=np.int64)
        sec = np.concatenate([sec_on, sec_rth])
        n = len(sec)
        o = np.full(n, 20000.0)
        h = np.full(n, 20002.0)
        l = np.full(n, 19998.0)
        c = np.full(n, 20000.0)
        v = np.full(n, 500.0)
        buy = np.full(n, 250.0)
        sell = np.full(n, 250.0)
        # ONH = 20002.0. At RTH 09:38 (sec=56280):
        i = int(np.flatnonzero(sec == 56280)[0])
        c[i - 2] = 20001.0
        c[i - 1] = 20004.0
        h[i - 1] = 20005.0
        c[i] = 20007.0
        h[i] = 20008.0
        v[i - 1] = 700.0
        v[i] = 700.0
        arr = make_arr(sec, o, h, l, c, v, buy, sell)
        qs = make_qstore()
        trigs, _ = MM.detect_mm1_triggers(arr, qs, evening_missing=False, mode='RTH')
        self.assertTrue(any(t['i'] == i and t['side'] == 1 and t['boundary'] == 'ONH' for t in trigs))
        # Causality: poison bars > i
        trigs_p, _ = MM.detect_mm1_triggers(poison_future(arr, i), qs, evening_missing=False, mode='RTH')
        self.assertEqual([t for t in trigs if t['i'] <= i], [t for t in trigs_p if t['i'] <= i])

    def test_mm2_trigger_and_causality(self):
        sec, o, h, l, c, v, buy, sell = make_base_session(55800, 100, 20000.0)
        # SH = 20002.0 set at bar 0, unbroken for > 20 bars
        i = 60  # sec = 59400 (10:30 ET)
        h[i - 1] = 20010.0  # sweep > 20002 + 0.15 * 4
        c[i - 1] = 20004.0
        h[i] = 20006.0
        l[i] = 19998.0
        c[i] = 19999.0  # reclaims < 20002, upper wick (20006-19999)/8 >= 0.50
        arr = make_arr(sec, o, h, l, c, v, buy, sell)
        trigs, _ = MM.detect_mm2_triggers(arr, mode='RTH')
        self.assertTrue(any(t['i'] == i and t['side'] == -1 for t in trigs))
        trigs_p, _ = MM.detect_mm2_triggers(poison_future(arr, i), mode='RTH')
        self.assertEqual([t for t in trigs if t['i'] <= i], [t for t in trigs_p if t['i'] <= i])

    def test_mm3_trigger_and_causality(self):
        sec, o, h, l, c, v, buy, sell = make_base_session(55800, 100, 20000.0)
        i = 40  # sec = 58200
        # Prior 15 bars have range 4.0 <= P15(20.0)
        h[i] = 20010.0
        l[i] = 20000.0
        c[i] = 20009.0  # clv = 0.9 >= 0.70, > box_hi(20002)
        v[i] = 900.0    # >= P75(500)
        arr = make_arr(sec, o, h, l, c, v, buy, sell)
        qs = make_qstore()
        trigs, _ = MM.detect_mm3_triggers(arr, qs, mode='RTH')
        self.assertTrue(any(t['i'] == i and t['side'] == 1 for t in trigs))
        trigs_p, _ = MM.detect_mm3_triggers(poison_future(arr, i), qs, mode='RTH')
        self.assertEqual([t for t in trigs if t['i'] <= i], [t for t in trigs_p if t['i'] <= i])

    def test_mm4_trigger_and_causality(self):
        sec, o, h, l, c, v, buy, sell = make_base_session(55800, 100, 20000.0)
        # Impulse up to 20040 at bar 20, pullback to 20020 at bar 25, resume at bar 26
        h[20] = 20040.0
        c[20] = 20038.0
        l[25] = 20018.0
        c[25] = 20020.0  # retrace = (20040-20020)/(20040-20000) = 0.50 in [0.25, 0.70]
        h[25] = 20024.0
        i = 26
        c[i] = 20026.0   # > h[25] and > O_0 (20000)
        h[i] = 20027.0
        arr = make_arr(sec, o, h, l, c, v, buy, sell)
        qs = make_qstore()
        trigs, _ = MM.detect_mm4_triggers(arr, qs)
        self.assertTrue(any(t['i'] == i and t['side'] == 1 for t in trigs))
        trigs_p, _ = MM.detect_mm4_triggers(poison_future(arr, i), qs)
        self.assertEqual([t for t in trigs if t['i'] <= i], [t for t in trigs_p if t['i'] <= i])

    def test_mm5_trigger_and_causality(self):
        sec, o, h, l, c, v, buy, sell = make_base_session(55800, 300, 20000.0)
        # Expand session range >= P60(40) at bar 100
        h[100] = 20050.0
        i = 250  # sec = 70800 (13:40 ET)
        h[i] = 20060.0  # > hi30 (20002)
        o[i] = 20050.0
        c[i] = 20040.0  # < c[i-1] (20000? wait: set c[i-1]=20045)
        c[i - 1] = 20045.0
        l[i] = 20038.0  # rng_i = 22 >= P50(4), up_wick = 10/22 = 0.45 >= 0.35
        arr = make_arr(sec, o, h, l, c, v, buy, sell)
        qs = make_qstore()
        trigs, _ = MM.detect_mm5_triggers(arr, qs, mode='RTH')
        self.assertTrue(any(t['i'] == i and t['side'] == -1 for t in trigs))
        trigs_p, _ = MM.detect_mm5_triggers(poison_future(arr, i), qs, mode='RTH')
        self.assertEqual([t for t in trigs if t['i'] <= i], [t for t in trigs_p if t['i'] <= i])

    def test_mm6_trigger_and_causality(self):
        sec, o, h, l, c, v, buy, sell = make_base_session(55800, 100, 20000.0)
        i = 30  # sec = 57600
        # 3-bar window [28, 29, 30]
        o[28] = 20000.0
        h[28:31] = 20010.0
        l[28:31] = 19998.0
        c[i] = 19999.0  # net3 = -1.0 <= 0.15*ATR15, < hi3 - 0.5*rng3 (20004)
        buy[28:31] = 500.0
        sell[28:31] = 100.0  # delta3 = +1200 >= P80(400), vol3 = 1800 >= P67(1200)
        v[28:31] = 600.0
        arr = make_arr(sec, o, h, l, c, v, buy, sell)
        qs = make_qstore()
        trigs, _ = MM.detect_mm6_triggers(arr, qs, mode='RTH')
        self.assertTrue(any(t['i'] == i and t['side'] == -1 for t in trigs))
        trigs_p, _ = MM.detect_mm6_triggers(poison_future(arr, i), qs, mode='RTH')
        self.assertEqual([t for t in trigs if t['i'] <= i], [t for t in trigs_p if t['i'] <= i])


if __name__ == '__main__':
    unittest.main(verbosity=2)
