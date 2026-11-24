"""
Phase 0 (outcome-blind, tests=0) for 500V delta-absorption sweep reversal at major structural levels.
Spec: docs/DELTA_ABSORPTION_SWEEP_REVERSAL_PREREG_20261124.md (frozen with Claude's audit C1-C6).

STRICT INVARIANTS:
- Sealed window 2025-05-17..2026-06-14 is NEVER read (asserted in every loader).
- No price after the trigger bar's entry bar Open[m+1] is ever read or used.
- No P&L or outcome of any trigger is computed.
"""
from __future__ import annotations

import datetime
import json
import os
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

SEALED_START = "2025-05-17"
SEALED_END = "2026-06-14"

OPEN_SEC = 55800.0          # 09:30:00 ET (seconds since 18:00 ET)
IB_END_SEC = 59400.0        # 10:30:00 ET
TRIG_START_SEC = 56100.0    # 09:35:00 ET
TRIG_END_SEC = 78000.0      # 15:40:00 ET
CLOSE_SEC = 79200.0         # 16:00:00 ET
EARLY_CLOSE_SEC = 69300.0   # 13:15:00 ET
TOD_HALF_WIN_SEC = 900.0    # +-15 minutes
COOLDOWN_SEC = 1800.0       # 30 minutes per (level, side)
WARMUP_SESSIONS = 20

PREOPEN_LEVELS = (
    "PD_HIGH", "PD_LOW", "PD_VAH", "PD_VAL",
    "ONH", "ONL", "PW_HIGH", "PW_LOW",
)
IB_LEVELS = ("IB_HIGH", "IB_LOW")
ALL_LEVELS = PREOPEN_LEVELS + IB_LEVELS


def assert_no_sealed(dates: Sequence[str], context: str) -> None:
    """Assert no date falls inside the sealed window 2025-05-17..2026-06-14."""
    for d in dates:
        if SEALED_START <= d <= SEALED_END:
            raise AssertionError(f"SEALED WINDOW VIOLATION in {context}: {d}")


def _nq_roll_week_dates(year: int) -> set[str]:
    """Exact port of server/services/acdShared.js#getNqRollWeekDates."""
    excluded: set[str] = set()
    for month in (3, 6, 9, 12):
        thursdays: List[datetime.date] = []
        fridays: List[datetime.date] = []
        cur = datetime.date(year, month, 1)
        while cur.month == month:
            wd = cur.weekday()  # Mon=0 .. Sun=6; Thu=3, Fri=4
            if wd == 3:
                thursdays.append(cur)
            elif wd == 4:
                fridays.append(cur)
            cur += datetime.timedelta(days=1)
        second_thu = thursdays[1]
        third_fri = fridays[2]
        monday_before = third_fri - datetime.timedelta(days=4)
        d = second_thu
        while d <= monday_before:
            excluded.add(d.isoformat())
            d += datetime.timedelta(days=1)
    return excluded


_ROLL_CACHE: Dict[int, set[str]] = {}


def is_inside_nq_roll_week(date_str: str) -> bool:
    """Exact port of server/services/acdShared.js#isInsideNqRollWeek."""
    year = int(date_str[:4])
    if year not in _ROLL_CACHE:
        _ROLL_CACHE[year] = _nq_roll_week_dates(year)
    return date_str in _ROLL_CACHE[year]


def sec_since_18_to_et_str(sec: float) -> str:
    """Convert seconds since 18:00 ET to HH:MM:SS ET string."""
    total_sec = int(round((18 * 3600 + sec) % 86400))
    hh = total_sec // 3600
    mm = (total_sec % 3600) // 60
    ss = total_sec % 60
    return f"{hh:02d}:{mm:02d}:{ss:02d}"


def ema(x: np.ndarray, length: int = 10) -> np.ndarray:
    """Exponential moving average matching scripts/vacuum_sim/features.py."""
    alpha = 2.0 / (length + 1.0)
    out = np.empty(len(x), dtype=np.float64)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = alpha * x[i] + (1.0 - alpha) * out[i - 1]
    return out


def load_bars_500v(path: str) -> Optional[Dict[str, object]]:
    """Load complete 500V bars from a .bars.tsv file (columns as in features.py / depth_cache2.py)."""
    date_str = os.path.basename(path)[:10]
    assert_no_sealed([date_str], f"load_bars_500v({path})")
    rows = []
    with open(path, "r") as fh:
        for ln in fh:
            p = ln.rstrip("\n").split("\t")
            if len(p) < 12 or p[11] != "1":
                continue
            v = float(p[7])
            if v != 500.0:
                continue
            rows.append([
                float(p[1]), float(p[2]), float(p[3]), float(p[4]),
                float(p[5]), float(p[6]), v, float(p[8]), float(p[9]), float(p[10]),
            ])
    if not rows:
        return None
    a = np.array(rows, dtype=np.float64).T
    return {
        "date": date_str,
        "st": a[0],
        "en": a[1],
        "o": a[2],
        "h": a[3],
        "l": a[4],
        "c": a[5],
        "v": a[6],
        "bid": a[7],
        "ask": a[8],
        "ntr": a[9],
    }


def extract_rth_session(raw: Dict[str, object], early_close_dates: set[str]) -> Optional[Dict[str, object]]:
    """Extract RTH track (09:30..close) and compute causal per-bar TR, EMA10(TR), D3, dur3."""
    d = str(raw["date"])
    assert_no_sealed([d], "extract_rth_session")
    close_sec = EARLY_CLOSE_SEC if d in early_close_dates else CLOSE_SEC
    st = raw["st"]
    en = raw["en"]
    mask = (st >= OPEN_SEC) & (en <= close_sec)
    n = int(mask.sum())
    if n < 30:
        return None

    o = raw["o"][mask]
    h = raw["h"][mask]
    l = raw["l"][mask]
    c = raw["c"][mask]
    bid = raw["bid"][mask]
    ask = raw["ask"][mask]
    st_r = st[mask]
    en_r = en[mask]

    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    tr[0] = h[0] - l[0]
    ema10_tr = ema(tr, 10)

    delta = ask - bid
    d3 = np.full(n, np.nan, dtype=np.float64)
    d3[2:] = (delta[2:] + delta[1:-1] + delta[:-2]) / 1500.0

    dur3 = np.full(n, np.nan, dtype=np.float64)
    dur3[2:] = en_r[2:] - st_r[:-2]

    return {
        "date": d,
        "n": n,
        "close_sec": close_sec,
        "st": st_r,
        "en": en_r,
        "o": o,
        "h": h,
        "l": l,
        "c": c,
        "bid": bid,
        "ask": ask,
        "tr": tr,
        "ema10_tr": ema10_tr,
        "d3": d3,
        "dur3": dur3,
    }


def compute_ib_levels(sess: Dict[str, object]) -> Tuple[Optional[float], Optional[float]]:
    """Compute IB_HIGH and IB_LOW strictly from 09:30-10:30 RTH bars."""
    m = (sess["st"] >= OPEN_SEC) & (sess["en"] <= IB_END_SEC)
    if not m.any():
        return None, None
    return float(sess["h"][m].max()), float(sess["l"][m].min())


def load_levels_from_db(dates: Sequence[str], conn) -> Tuple[Dict[str, Dict[str, float]], List[str]]:
    """Load pre-open levels from level_prices; assert no sealed and return dates missing ONH/ONL."""
    assert_no_sealed(dates, "load_levels_from_db_args")
    if not dates:
        return {}, []
    cur = conn.cursor()
    cur.execute(
        """
        SELECT trade_date::text, level_name, price::float
        FROM level_prices
        WHERE trade_date = ANY(%s::date[])
          AND (trade_date < '2025-05-17'::date OR trade_date > '2026-06-14'::date)
          AND level_name = ANY(%s::text[])
        ORDER BY trade_date ASC
        """,
        (list(dates), list(PREOPEN_LEVELS)),
    )
    out: Dict[str, Dict[str, float]] = {}
    for td, name, price in cur.fetchall():
        assert_no_sealed([td], "level_prices_row")
        out.setdefault(td, {})[name] = float(price)
    missing_on: List[str] = []
    for d in dates:
        lv = out.get(d, {})
        if "ONH" not in lv or "ONL" not in lv:
            missing_on.append(d)
    return out, missing_on


class PriorWindowIndex:
    """Sorted pooled 3-bar (d3, dur3) index over the strictly prior 20 RTH sessions."""

    def __init__(self, prior_sessions: Sequence[Dict[str, object]]) -> None:
        if len(prior_sessions) < WARMUP_SESSIONS:
            raise ValueError(f"Need {WARMUP_SESSIONS} prior sessions, got {len(prior_sessions)}")
        ens, d3s, dur3s = [], [], []
        for p in prior_sessions[-WARMUP_SESSIONS:]:
            ens.append(p["en"][2:])
            d3s.append(p["d3"][2:])
            dur3s.append(p["dur3"][2:])
        en_all = np.concatenate(ens)
        d3_all = np.concatenate(d3s)
        dur3_all = np.concatenate(dur3s)
        order = np.argsort(en_all, kind="stable")
        self.en_sorted = en_all[order]
        self.d3_sorted = d3_all[order]
        self.dur3_sorted = dur3_all[order]
        self.adr20 = float(np.mean([p["h"].max() - p["l"].min() for p in prior_sessions[-WARMUP_SESSIONS:]]))

    def thresholds_at(
        self,
        t_sec: float,
        d3_q_hi: float = 0.90,
        dur3_q: float = 0.25,
    ) -> Optional[Tuple[float, float, float, np.ndarray, np.ndarray]]:
        """Return (p_d3_hi, p_d3_lo, p_dur3, d3_slice, dur3_slice) for [t_sec-900, t_sec+900]."""
        lo = int(np.searchsorted(self.en_sorted, t_sec - TOD_HALF_WIN_SEC, side="left"))
        hi = int(np.searchsorted(self.en_sorted, t_sec + TOD_HALF_WIN_SEC, side="right"))
        if hi - lo < 10:
            return None
        d3_sl = self.d3_sorted[lo:hi]
        dur3_sl = self.dur3_sorted[lo:hi]
        p_d3_hi = float(np.quantile(d3_sl, d3_q_hi))
        p_d3_lo = float(np.quantile(d3_sl, 1.0 - d3_q_hi))
        p_dur3 = float(np.quantile(dur3_sl, dur3_q))
        return p_d3_hi, p_d3_lo, p_dur3, d3_sl, dur3_sl


def detect_session_triggers(
    sess: Dict[str, object],
    preopen_levels: Dict[str, float],
    prior_idx: PriorWindowIndex,
    d3_q_hi: float = 0.90,
    dur3_q: float = 0.25,
) -> Tuple[List[Dict[str, object]], Dict[str, int]]:
    """
    Run outcome-blind Phase 0 trigger detection on a single RTH session.
    Strictly never reads any price after Open[m+1].
    """
    n = sess["n"]
    st = sess["st"]
    en = sess["en"]
    o = sess["o"]
    h = sess["h"]
    l = sess["l"]
    c = sess["c"]
    bid = sess["bid"]
    ask = sess["ask"]
    ema10_tr = sess["ema10_tr"]
    d3 = sess["d3"]
    dur3 = sess["dur3"]
    adr20 = prior_idx.adr20
    trig_end = min(TRIG_END_SEC, float(sess["close_sec"]) - 1200.0)

    ib_high, ib_low = compute_ib_levels(sess)

    funnel = {
        "cand_eval": 0,
        "step1_pierce": 0,
        "step2_delta": 0,
        "step3_stall": 0,
        "step4_pace": 0,
        "step5_snap": 0,
        "step6_stop_cap": 0,
        "step7_cooldown": 0,
    }
    triggers: List[Dict[str, object]] = []
    last_entry_en: Dict[Tuple[str, str], float] = {}

    for k in range(2, n - 1):
        if en[k] < TRIG_START_SEC or en[k] > trig_end:
            continue
        th = prior_idx.thresholds_at(float(en[k]), d3_q_hi=d3_q_hi, dur3_q=dur3_q)
        if th is None:
            continue
        p_d3_hi, p_d3_lo, p_dur3, d3_sl, dur3_sl = th

        # Active levels strictly known at bar k (IB usable only from 10:30:00 ET, i.e., st[k-2] >= 10:30)
        cand_levels: List[Tuple[str, float]] = []
        for lname in PREOPEN_LEVELS:
            if lname in preopen_levels:
                cand_levels.append((lname, preopen_levels[lname]))
        if st[k - 2] >= IB_END_SEC:
            if ib_high is not None:
                cand_levels.append(("IB_HIGH", ib_high))
            if ib_low is not None:
                cand_levels.append(("IB_LOW", ib_low))

        h3_max = float(max(h[k - 2], h[k - 1], h[k]))
        l3_min = float(min(l[k - 2], l[k - 1], l[k]))
        o_k2 = float(o[k - 2])
        c_k = float(c[k])
        etr_k = float(ema10_tr[k])
        d3_k = float(d3[k])
        dur3_k = float(dur3[k])

        for lname, lvl_px in cand_levels:
            for side in ("SHORT", "LONG"):
                funnel["cand_eval"] += 1
                # Step 1: 3-bar pierce with C3 approach convention
                if side == "SHORT":
                    if not (o_k2 <= lvl_px and h3_max > lvl_px):
                        continue
                else:
                    if not (o_k2 >= lvl_px and l3_min < lvl_px):
                        continue
                funnel["step1_pierce"] += 1

                # Step 2: D3 percentile
                if side == "SHORT":
                    if not (d3_k >= p_d3_hi):
                        continue
                else:
                    if not (d3_k <= p_d3_lo):
                        continue
                funnel["step2_delta"] += 1

                # Step 3: stalled progress
                prog = (c_k - o_k2) if side == "SHORT" else (o_k2 - c_k)
                if not (prog <= 0.25 * etr_k):
                    continue
                funnel["step3_stall"] += 1

                # Step 4: urgent pace
                if not (dur3_k <= p_dur3):
                    continue
                funnel["step4_pace"] += 1

                # Step 5: snap at m = k or m = k + 1
                m_snap: Optional[int] = None
                for m_cand in (k, k + 1):
                    if m_cand + 1 >= n:
                        continue
                    if en[m_cand] < TRIG_START_SEC or en[m_cand] > trig_end:
                        continue
                    if side == "SHORT":
                        if c[m_cand] < lvl_px and ask[m_cand] < bid[m_cand]:
                            m_snap = m_cand
                            break
                    else:
                        if c[m_cand] > lvl_px and ask[m_cand] > bid[m_cand]:
                            m_snap = m_cand
                            break
                if m_snap is None:
                    continue
                funnel["step5_snap"] += 1

                # Step 6: structural stop distance & ADR20 cap (reads ONLY o[m_snap + 1], never any later price)
                entry_px = float(o[m_snap + 1])
                etr_m = float(ema10_tr[m_snap])
                if side == "SHORT":
                    stop_px = float(h[k - 2 : m_snap + 1].max()) + 0.5 * etr_m
                    raw_dist = stop_px - entry_px
                else:
                    stop_px = float(l[k - 2 : m_snap + 1].min()) - 0.5 * etr_m
                    raw_dist = entry_px - stop_px
                stop_dist = max(raw_dist, 1.25 * etr_m)
                if stop_dist > 0.12 * adr20:
                    continue
                funnel["step6_stop_cap"] += 1

                # Step 7: 30-min cooldown per (level, side)
                key = (lname, side)
                if key in last_entry_en and (float(en[m_snap]) - last_entry_en[key]) < COOLDOWN_SEC:
                    continue
                last_entry_en[key] = float(en[m_snap])
                funnel["step7_cooldown"] += 1

                d3_pct = float(np.mean(d3_sl <= d3_k) * 100.0)
                dur3_pct = float(np.mean(dur3_sl <= dur3_k) * 100.0)
                triggers.append({
                    "date": sess["date"],
                    "et_time": sec_since_18_to_et_str(float(en[m_snap])),
                    "en_sec": float(en[m_snap]),
                    "k": int(k),
                    "m": int(m_snap),
                    "level": lname,
                    "side": side,
                    "stop_dist_pts": float(stop_dist),
                    "stop_dist_adr20": float(stop_dist / adr20),
                    "adr20": float(adr20),
                    "d3_pct": d3_pct,
                    "dur3_pct": dur3_pct,
                })

    return triggers, funnel
