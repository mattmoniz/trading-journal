"""Row 438: Poor session highs / lows — touch-and-extend (H1) and approach-to-target (H2).

FROZEN preregistration: docs/POOR_EXTREMES_TOUCH_AND_TARGET_PREREG_20261210.md
Family: poor_extremes_touch_target_20261210

Strict invariants:
- Pyarrow filter prevents loading any bar after 2023-03-06 23:59 ET (asserted on every array).
- Discovery = 2016-10-03..2020-12-31; Confirmation = 2021-01-01..2023-03-06.
- Sealed window 2025-05-17..2026-06-14 is never loaded or touched.
- Roll days, post-roll sessions, and half-days (RTH < 6.5h) are excluded.
- Reuses row 82's classify_rth_tpo from scratch/tpo_poor_extremes_20261124/tpo_poor_extremes.py.
- Uses scripts/quant/validate.py holm for Holm adjustment.
- `dry` is strictly outcome-free (never inspects any price path after a touch or trigger).
- `run` logs the look ledger entry BEFORE reading outcomes and refuses a second run.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.stats import binom, norm

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))

sys.path.insert(0, os.path.join(REPO, "scratch", "tpo_poor_extremes_20261124"))
from tpo_poor_extremes import classify_rth_tpo  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "scripts", "quant"))
from validate import holm  # noqa: E402

FAMILY = "poor_extremes_touch_target_20261210"
PREREG = "docs/POOR_EXTREMES_TOUCH_AND_TARGET_PREREG_20261210.md"
SCRIPT_REL = "scripts/edge_plan/poor_extremes_touch_target.py"
OUT_DIR = os.path.join(REPO, "scratch", "edge_plan", "poor_extremes_touch_target")
DRY_JSON = os.path.join(OUT_DIR, "dry_counts.json")
DISC_JSON = os.path.join(OUT_DIR, "discovery_result.json")
CONF_JSON = os.path.join(OUT_DIR, "confirm_result.json")

MARKETS = ("NQ", "ES", "RTY")  # addendum 2: Russell added (stitched from 2017-06-08, CME tick 0.10)
TICK_SIZE = {"NQ": 0.25, "ES": 0.25, "RTY": 0.10}

# Hard date bounds
MAX_LOAD_ET_STR = "2023-03-06 23:59:00"
CUTOFF_UTC = pd.Timestamp(MAX_LOAD_ET_STR, tz="America/New_York").tz_convert("UTC")

DISC_START = "2016-10-03"
DISC_END = "2020-12-31"
DISC_HALF_SPLIT = "2018-11-30"
CONF_START = "2021-01-01"
CONF_END = "2023-03-06"

# Session seconds from 18:00 ET
RTH_OPEN_SEC = 55800      # 09:30 ET
OR_END_SEC = 57600        # 10:00 ET
H2_END_SEC = 72000        # 14:00 ET
H1_LAST_SEC = 77400       # 15:30 ET
RTH_CLOSE_SEC = 79200     # 16:00 ET
RTH_1615_SEC = 80100      # 16:15 ET
PERIOD_SEC = 1800
OV_ACTIVE_PERIOD_IDXS = tuple(list(range(0, 6)) + list(range(18, 31)))  # 18:00-21:00 (6) + 03:00-09:30 (13) = 19 periods

ADR_WIN = 20
PRIMARY_TOL_ADR = 0.010
ALT_TOL_ADR = 0.005
CLEAN_TAIL_ADR = 0.020
H1_K_ADR = 0.15
H1_MAX_AGE = 5
H2_D_MIN_ADR = 0.15
H2_D_MAX_ADR = 0.50
H2_OVERSHOOT_ADR = 0.02
PLACEBO_OFFSET_ADR = 0.10

BOOT_B = 10000
BOOT_SEED = 20261210
FAMILY_ALPHA = 0.10
POWER_ALPHA = 0.05
MDE_GATE_R = 0.25
NQ_RT_COST_PTS = 2.0  # $4 round-trip on 1 MNQ ($2/pt)

USAGE = (
    "usage: poor_extremes_touch_target.py <selftest | dry | run --window <discovery|confirm> [--trader-go]>\n"
    "  selftest                         synthetic unit & calibration tests only\n"
    "  dry                              outcome-free counts, ticks, and power gate\n"
    "  run --window discovery           logs EXPLORE look first, runs discovery (refuses 2nd run)\n"
    "  run --window confirm --trader-go logs CONFIRM look first, runs confirmation (requires discovery_result.json)"
)


# ------------------------------------------------------------------ CLI & Guards
def parse_cli(argv: Sequence[str]) -> dict:
    """Strict argv parser: unknown stage or extra arguments print usage and exit 2."""
    if not argv:
        print(USAGE, file=sys.stderr)
        sys.exit(2)
    stage = argv[0]
    if stage in ("selftest", "dry"):
        if len(argv) != 1:
            print(USAGE, file=sys.stderr)
            sys.exit(2)
        return {"stage": stage, "window": None, "trader_go": False}
    if stage == "run":
        window = None
        trader_go = False
        i = 1
        while i < len(argv):
            tok = argv[i]
            if tok == "--window":
                if i + 1 >= len(argv) or window is not None:
                    print(USAGE, file=sys.stderr)
                    sys.exit(2)
                window = argv[i + 1]
                i += 2
            elif tok == "--trader-go":
                if trader_go:
                    print(USAGE, file=sys.stderr)
                    sys.exit(2)
                trader_go = True
                i += 1
            else:
                print(USAGE, file=sys.stderr)
                sys.exit(2)
        if window not in ("discovery", "confirm"):
            print(USAGE, file=sys.stderr)
            sys.exit(2)
        if window == "discovery" and trader_go:
            print(USAGE, file=sys.stderr)
            sys.exit(2)
        return {"stage": "run", "window": window, "trader_go": trader_go}
    print(USAGE, file=sys.stderr)
    sys.exit(2)


def assert_cutoff_utc(ts_index: pd.DatetimeIndex, context: str) -> None:
    """Refuse any bar with timestamp after 2023-03-06 23:59 ET."""
    if len(ts_index) == 0:
        return
    max_ts = ts_index.max()
    if max_ts.tzinfo is None:
        max_ts = max_ts.tz_localize("UTC")
    if max_ts > CUTOFF_UTC:
        raise AssertionError(f"DATE GUARD VIOLATION in {context}: max_ts={max_ts} > {CUTOFF_UTC}")


def load_market_sessions(market: str, max_session_date: str = CONF_END) -> Dict[str, dict]:
    """Load stitched_1m_<market>.parquet with pyarrow filter <= 2023-03-06 23:59 ET."""
    path = os.path.join(REPO, "scratch", "stat_model", f"stitched_1m_{market}.parquet")
    cols = ["contract", "open", "high", "low", "close", "trade_date", "roll"]
    df = pd.read_parquet(path, columns=cols, filters=[("ts_utc", "<=", CUTOFF_UTC)])
    assert_cutoff_utc(df.index, f"load_market_sessions({market})")

    et = df.index.tz_convert("America/New_York")
    sec = (et.hour * 3600 + et.minute * 60 + et.second) + np.where(et.hour >= 18, 0, 86400) - 64800
    td_str = df["trade_date"].dt.strftime("%Y-%m-%d").to_numpy()

    # Exclude any partial 18:00-23:59 bars belonging to sessions after max_session_date
    keep = td_str <= max_session_date
    df = df.iloc[keep]
    sec = sec[keep]
    td_str = td_str[keep]
    assert_cutoff_utc(df.index, f"load_market_sessions_filtered({market})")

    # Build lightweight numpy-backed session dicts sorted by (trade_date, sec)
    work = pd.DataFrame({
        "td": td_str,
        "sec": sec.astype(np.int32),
        "o": df["open"].to_numpy(dtype=np.float64),
        "h": df["high"].to_numpy(dtype=np.float64),
        "l": df["low"].to_numpy(dtype=np.float64),
        "c": df["close"].to_numpy(dtype=np.float64),
        "roll": df["roll"].to_numpy(dtype=bool),
        "contract": df["contract"].astype(str).to_numpy(),
    })
    work = work.sort_values(["td", "sec"], kind="mergesort").reset_index(drop=True)

    sessions: Dict[str, dict] = {}
    td_arr = work["td"].to_numpy()
    splits = np.flatnonzero(td_arr[1:] != td_arr[:-1]) + 1
    starts = np.concatenate(([0], splits))
    ends = np.concatenate((splits, [len(work)]))
    for s, e in zip(starts, ends):
        d = str(td_arr[s])
        sessions[d] = {
            "date": d,
            "sec": work["sec"].to_numpy()[s:e],
            "o": work["o"].to_numpy()[s:e],
            "h": work["h"].to_numpy()[s:e],
            "l": work["l"].to_numpy()[s:e],
            "c": work["c"].to_numpy()[s:e],
            "is_roll": bool(work["roll"].to_numpy()[s:e].any()),
            "contract": str(work["contract"].to_numpy()[s]),
        }
    return sessions


# ------------------------------------------------------------------ TPO Classifier Adapter
def classify_session_tpo(
    sess: dict,
    adr20: float,
    tick: float,
    poor_tol_adr: float,
    end_sec: int = RTH_CLOSE_SEC,
) -> Optional[dict]:
    """Classify RTH TPO profile.

    For end_sec == RTH_CLOSE_SEC (16:00 ET, 13 periods A..M), delegates directly to row 82's
    classify_rth_tpo without modifying its logic.
    For end_sec == RTH_1615_SEC (16:15 ET, 14 periods A..N sensitivity), uses identical rules over 14 periods.
    """
    sec = sess["sec"]
    m = (sec >= RTH_OPEN_SEC) & (sec < end_sec)
    if end_sec == RTH_CLOSE_SEC:
        rth_df = pd.DataFrame({
            "sec": sec[m],
            "h": sess["h"][m],
            "l": sess["l"][m],
        })
        return classify_rth_tpo(
            rth_df,
            adr20=adr20,
            tick_tol=tick,
            poor_tol_adr=poor_tol_adr,
            clean_tail_adr=CLEAN_TAIL_ADR,
        )

    # 16:15 ET sensitivity (14 periods: A..M 30-min + N 15-min 16:00-16:15)
    rth_sec = sec[m]
    rth_h = sess["h"][m]
    rth_l = sess["l"][m]
    if len(rth_sec) < 390 or not np.isfinite(adr20) or adr20 <= 0:
        return None
    eff_tol = max(tick, poor_tol_adr * adr20)
    n_per = 14
    letters = "ABCDEFGHIJKLMN"
    p_highs = np.full(n_per, np.nan)
    p_lows = np.full(n_per, np.nan)
    for p in range(n_per):
        s0 = RTH_OPEN_SEC + p * PERIOD_SEC
        s1 = min(end_sec, s0 + PERIOD_SEC)
        pm = (rth_sec >= s0) & (rth_sec < s1)
        if not np.any(pm):
            return None
        p_highs[p] = float(np.max(rth_h[pm]))
        p_lows[p] = float(np.min(rth_l[pm]))

    h_d = float(np.max(p_highs))
    l_d = float(np.min(p_lows))

    idx_h_poor = np.where(p_highs >= h_d - eff_tol - 1e-9)[0]
    if len(idx_h_poor) >= 2:
        cls_h = "POOR"
        h_second = float(np.sort(p_highs)[-2])
        h_consec = bool(np.any(np.diff(idx_h_poor) == 1))
    else:
        others_h = np.delete(p_highs, int(np.argmax(p_highs)))
        h_second = float(np.max(others_h))
        cls_h = "CLEAN" if (h_d - h_second) >= CLEAN_TAIL_ADR * adr20 - 1e-9 else "AMBIG"
        h_consec = False

    idx_l_poor = np.where(p_lows <= l_d + eff_tol + 1e-9)[0]
    if len(idx_l_poor) >= 2:
        cls_l = "POOR"
        l_second = float(np.sort(p_lows)[1])
        l_consec = bool(np.any(np.diff(idx_l_poor) == 1))
    else:
        others_l = np.delete(p_lows, int(np.argmin(p_lows)))
        l_second = float(np.min(others_l))
        cls_l = "CLEAN" if (l_second - l_d) >= CLEAN_TAIL_ADR * adr20 - 1e-9 else "AMBIG"
        l_consec = False

    return {
        "h_d": h_d, "l_d": l_d, "range_d": h_d - l_d,
        "cls_h": cls_h, "cls_l": cls_l,
        "h_second": h_second, "l_second": l_second,
        "h_periods": "".join(letters[i] for i in idx_h_poor),
        "l_periods": "".join(letters[i] for i in idx_l_poor),
        "h_consec": h_consec, "l_consec": l_consec,
    }


def classify_overnight_tpo(
    sess: dict,
    adr20: float,
    tick: float,
    poor_tol_adr: float = PRIMARY_TOL_ADR,
) -> Optional[dict]:
    """Classify overnight (18:00-09:30 ET) TPO profile using active periods only.

    Active periods: 18:00-21:00 (6 periods) and 03:00-09:30 ET (13 periods) = 19 periods.
    Overnight extreme is max/min over ALL overnight minutes; if it printed outside active periods,
    that side is marked OUTSIDE_ACTIVE (not a candidate). Session must pass resolvable(adr20, tick).
    # AMBIG: Empty active periods (e.g. thin Globex hours) are skipped; requires >= 2 populated active periods.
    """
    if not resolvable(adr20, tick):
        return None
    sec = sess["sec"]
    ov_m = (sec >= 0) & (sec < RTH_OPEN_SEC)
    if not np.any(ov_m):
        return None

    ov_sec = sec[ov_m]
    ov_h_arr = sess["h"][ov_m]
    ov_l_arr = sess["l"][ov_m]
    ov_high = float(np.max(ov_h_arr))
    ov_low = float(np.min(ov_l_arr))

    act_highs_list: List[float] = []
    act_lows_list: List[float] = []
    for p in OV_ACTIVE_PERIOD_IDXS:
        s0 = p * PERIOD_SEC
        s1 = s0 + PERIOD_SEC
        pm = (ov_sec >= s0) & (ov_sec < s1)
        if np.any(pm):
            act_highs_list.append(float(np.max(ov_h_arr[pm])))
            act_lows_list.append(float(np.min(ov_l_arr[pm])))

    if len(act_highs_list) < 2:
        return None

    act_highs = np.array(act_highs_list, dtype=np.float64)
    act_lows = np.array(act_lows_list, dtype=np.float64)
    eff_tol = max(tick, poor_tol_adr * adr20)

    if float(np.max(act_highs)) < ov_high - 1e-9:
        cls_h = "OUTSIDE_ACTIVE"
        h_second = float("nan")
    else:
        idx_h_poor = np.where(act_highs >= ov_high - eff_tol - 1e-9)[0]
        if len(idx_h_poor) >= 2:
            cls_h = "POOR"
            h_second = float(np.sort(act_highs)[-2])
        else:
            others_h = np.delete(act_highs, int(np.argmax(act_highs)))
            h_second = float(np.max(others_h))
            cls_h = "CLEAN" if (ov_high - h_second) >= CLEAN_TAIL_ADR * adr20 - 1e-9 else "AMBIG"

    if float(np.min(act_lows)) > ov_low + 1e-9:
        cls_l = "OUTSIDE_ACTIVE"
        l_second = float("nan")
    else:
        idx_l_poor = np.where(act_lows <= ov_low + eff_tol + 1e-9)[0]
        if len(idx_l_poor) >= 2:
            cls_l = "POOR"
            l_second = float(np.sort(act_lows)[1])
        else:
            others_l = np.delete(act_lows, int(np.argmin(act_lows)))
            l_second = float(np.min(others_l))
            cls_l = "CLEAN" if (l_second - ov_low) >= CLEAN_TAIL_ADR * adr20 - 1e-9 else "AMBIG"

    return {
        "h_ov": ov_high,
        "l_ov": ov_low,
        "cls_h": cls_h,
        "cls_l": cls_l,
        "h_second": h_second,
        "l_second": l_second,
        "n_active_periods": len(act_highs_list),
    }


# ------------------------------------------------------------------ Session Eligibility & ADR20
def prepare_session_metadata(
    sessions: Dict[str, dict],
    market: str,
    win_start: str,
    win_end: str,
    poor_tol_adr: float = PRIMARY_TOL_ADR,
    end_sec: int = RTH_CLOSE_SEC,
) -> Tuple[List[str], Dict[str, dict], dict]:
    """Compute causal ADR20 and TPO classifications for sessions in [win_start, win_end].

    Excludes roll days, the session immediately after each roll, and half-days (RTH < 6.5h).
    # AMBIG: Half-days, roll days, and post-roll sessions are also excluded from the 20-day ADR20
    # rolling window so truncated half-day ranges or roll artifacts do not distort ADR20.
    """
    tick = TICK_SIZE[market]
    all_dates = sorted(sessions.keys())
    prior_ranges: List[float] = []
    meta: Dict[str, dict] = {}
    prev_was_roll = False

    excl_by_year: Dict[str, Dict[str, int]] = {}

    def _inc_excl(yr: str, reason: str) -> None:
        if yr not in excl_by_year:
            excl_by_year[yr] = {"roll": 0, "post_roll": 0, "half_day": 0, "warmup": 0, "incomplete_tpo": 0}
        excl_by_year[yr][reason] += 1

    for d in all_dates:
        sess = sessions[d]
        in_win = (win_start <= d <= win_end)
        yr = d[:4]

        is_roll = sess["is_roll"]
        is_post_roll = prev_was_roll
        prev_was_roll = is_roll

        rth_m = (sess["sec"] >= RTH_OPEN_SEC) & (sess["sec"] < RTH_CLOSE_SEC)
        n_rth = int(np.sum(rth_m))
        # Half-day check: RTH shorter than 6.5h (380+ bars required by classify_rth_tpo; full day is 390)
        is_half_day = n_rth < 380

        if is_roll:
            if in_win:
                _inc_excl(yr, "roll")
            continue
        if is_post_roll:
            if in_win:
                _inc_excl(yr, "post_roll")
            continue
        if is_half_day:
            if in_win:
                _inc_excl(yr, "half_day")
            continue

        rth_h = float(np.max(sess["h"][rth_m]))
        rth_l = float(np.min(sess["l"][rth_m]))
        rth_range = rth_h - rth_l

        if len(prior_ranges) < ADR_WIN:
            if in_win:
                _inc_excl(yr, "warmup")
            prior_ranges.append(rth_range)
            continue

        adr20 = float(np.mean(prior_ranges[-ADR_WIN:]))
        prior_ranges.append(rth_range)

        tpo = classify_session_tpo(sess, adr20, tick, poor_tol_adr, end_sec=end_sec)
        if tpo is None:
            if in_win:
                _inc_excl(yr, "incomplete_tpo")
            continue

        # Close of RTH (last bar < 16:00 ET) and open of RTH (first bar >= 09:30 ET)
        rth_open_px = float(sess["o"][rth_m][0])
        rth_close_px = float(sess["c"][rth_m][-1])

        ov_tpo = classify_overnight_tpo(sess, adr20, tick, poor_tol_adr)

        meta[d] = {
            "date": d,
            "market": market,
            "adr20": adr20,
            "tpo": tpo,
            "ov_tpo": ov_tpo,
            "rth_open": rth_open_px,
            "rth_close": rth_close_px,
            "contract": sess["contract"],
        }

    win_dates = [d for d in all_dates if win_start <= d <= win_end]
    return win_dates, meta, excl_by_year


# ------------------------------------------------------------------ Score Helpers
def _score_h1_outcome(
    sess: dict,
    touch_idx: int,
    side: str,
    ref_px: float,
    k: float,
) -> Tuple[float, str]:
    """Walk strictly from touch_idx + 1 through 15:59 ET of the same session.

    Returns (r_score, outcome_label).
    Same-bar both = REJECT (-1.0). Neither by 15:59 = MTM capped +-1.0.
    """
    sec = sess["sec"]
    hi = sess["h"]
    lo = sess["l"]
    cl = sess["c"]
    is_high = side == "HIGH"

    last_rth_idx = -1
    for i in range(touch_idx + 1, len(sec)):
        if sec[i] >= RTH_CLOSE_SEC:
            break
        last_rth_idx = i
        if is_high:
            hit_ext = hi[i] >= ref_px + k - 1e-9
            hit_rej = lo[i] <= ref_px - k + 1e-9
        else:
            hit_ext = lo[i] <= ref_px - k + 1e-9
            hit_rej = hi[i] >= ref_px + k + 1e-9
        if hit_ext and hit_rej:
            return -1.0, "SAME_BAR_REJECT"
        if hit_rej:
            return -1.0, "REJECT"
        if hit_ext:
            return 1.0, "EXTEND"

    # Neither by 15:59 (or touch was last bar before 16:00)
    mtm_idx = last_rth_idx if last_rth_idx >= 0 else touch_idx
    close_1559 = float(cl[mtm_idx])
    raw_r = ((close_1559 - ref_px) / k) if is_high else ((ref_px - close_1559) / k)
    capped_r = float(np.clip(raw_r, -1.0, 1.0))
    return capped_r, "MTM"


def _score_h2_outcome(
    sess: dict,
    entry_idx: int,
    side: str,
    ext: float,
    d_pts: float,
    adr20: float,
) -> Tuple[float, str]:
    """Walk from entry_idx (next bar's open after trigger) through 15:59 ET.

    TARGET = extreme + 0.02 * ADR20 (mirror for LOW). STOP = entry_open - d (mirror for LOW).
    Same bar both = STOP (-1.0). Neither by 15:59 = MTM R capped +-1.0.
    """
    sec = sess["sec"]
    hi = sess["h"]
    lo = sess["l"]
    cl = sess["c"]
    entry_open = float(sess["o"][entry_idx])
    is_high = side == "HIGH"
    overshoot = H2_OVERSHOOT_ADR * adr20
    target_px = (ext + overshoot) if is_high else (ext - overshoot)
    stop_px = (entry_open - d_pts) if is_high else (entry_open + d_pts)
    target_r = (d_pts + overshoot) / d_pts

    last_rth_idx = entry_idx
    for i in range(entry_idx, len(sec)):
        if sec[i] >= RTH_CLOSE_SEC:
            break
        last_rth_idx = i
        if is_high:
            hit_tgt = hi[i] >= target_px - 1e-9
            hit_stp = lo[i] <= stop_px + 1e-9
        else:
            hit_tgt = lo[i] <= target_px + 1e-9
            hit_stp = hi[i] >= stop_px - 1e-9
        if hit_tgt and hit_stp:
            return -1.0, "SAME_BAR_STOP"
        if hit_stp:
            return -1.0, "STOP"
        if hit_tgt:
            return float(target_r), "TARGET"

    close_1559 = float(cl[last_rth_idx])
    raw_r = ((close_1559 - entry_open) / d_pts) if is_high else ((entry_open - close_1559) / d_pts)
    return float(np.clip(raw_r, -1.0, 1.0)), "MTM"


# ------------------------------------------------------------------ Event Extraction (Dry & Run)
def extract_market_events(
    sessions: Dict[str, dict],
    market: str,
    win_start: str,
    win_end: str,
    compute_outcomes: bool,
    poor_tol_adr: float = PRIMARY_TOL_ADR,
    end_sec: int = RTH_CLOSE_SEC,
    include_gap_through: bool = False,
    placebo: bool = False,
) -> dict:
    """Extract H1 and H2 events for one market in [win_start, win_end].

    When compute_outcomes is False (dry mode), NEVER reads any bar after a touch or trigger
    and NEVER computes R, EXTEND/REJECT, TARGET/STOP, or MTM.
    """
    tick = TICK_SIZE[market]
    all_dates = sorted(sessions.keys())
    date_to_idx = {d: i for i, d in enumerate(all_dates)}
    win_dates, meta, excl_by_year = prepare_session_metadata(
        sessions, market, win_start, win_end, poor_tol_adr=poor_tol_adr, end_sec=end_sec
    )

    # Yearly summary stats (outcome-free)
    yearly: Dict[str, dict] = {}
    for d in win_dates:
        yr = d[:4]
        if yr not in yearly:
            ex = excl_by_year.get(yr, {"roll": 0, "post_roll": 0, "half_day": 0, "warmup": 0, "incomplete_tpo": 0})
            yearly[yr] = {
                "sessions_used": 0,
                "excluded": ex,
                "HIGH": {"POOR": 0, "CLEAN": 0, "AMBIG": 0},
                "LOW": {"POOR": 0, "CLEAN": 0, "AMBIG": 0},
                "tol_010_ticks": [],
                "tol_005_ticks": [],
                "floor_binds_010": 0,
                "floor_binds_005": 0,
                "overnight_repaired": 0,
                "overnight_eligible": 0,
                "late_poor": 0,
                "early_poor": 0,
                "p3plus_poor": 0,
                "p2_poor": 0,
                "overnight": {
                    "unresolvable": 0,
                    "HIGH": {"POOR": 0, "CLEAN": 0, "AMBIG": 0, "OUTSIDE_ACTIVE": 0},
                    "LOW": {"POOR": 0, "CLEAN": 0, "AMBIG": 0, "OUTSIDE_ACTIVE": 0},
                },
            }
        if d not in meta:
            continue
        m = meta[d]
        tpo = m["tpo"]
        adr20 = m["adr20"]
        yrec = yearly[yr]
        yrec["sessions_used"] += 1
        yrec["HIGH"][tpo["cls_h"]] += 1
        yrec["LOW"][tpo["cls_l"]] += 1

        ov_tpo = m.get("ov_tpo")
        if ov_tpo is None:
            yrec["overnight"]["unresolvable"] += 1
        else:
            yrec["overnight"]["HIGH"][ov_tpo["cls_h"]] += 1
            yrec["overnight"]["LOW"][ov_tpo["cls_l"]] += 1

        raw_010 = PRIMARY_TOL_ADR * adr20
        raw_005 = ALT_TOL_ADR * adr20
        eff_010 = max(tick, raw_010)
        eff_005 = max(tick, raw_005)
        yrec["tol_010_ticks"].append(eff_010 / tick)
        yrec["tol_005_ticks"].append(eff_005 / tick)
        if raw_010 <= tick + 1e-12:
            yrec["floor_binds_010"] += 1
        if raw_005 <= tick + 1e-12:
            yrec["floor_binds_005"] += 1

        for side, cls_k, per_k in (("HIGH", "cls_h", "h_periods"), ("LOW", "cls_l", "l_periods")):
            if tpo[cls_k] == "POOR":
                pers = tpo[per_k]
                if any(c in pers for c in ("K", "L", "M", "N")):
                    yrec["late_poor"] += 1
                else:
                    yrec["early_poor"] += 1
                if len(pers) >= 3:
                    yrec["p3plus_poor"] += 1
                else:
                    yrec["p2_poor"] += 1

        # Overnight repair rate on D+1 (if D+1 is eligible and same contract)
        di = date_to_idx[d]
        if di + 1 < len(all_dates):
            d1 = all_dates[di + 1]
            if d1 in meta and meta[d1]["contract"] == m["contract"]:
                s1 = sessions[d1]
                gbx_m = s1["sec"] < RTH_OPEN_SEC
                if np.any(gbx_m):
                    gbx_h = float(np.max(s1["h"][gbx_m]))
                    gbx_l = float(np.min(s1["l"][gbx_m]))
                    for side, cls_k, ext_k in (("HIGH", "cls_h", "h_d"), ("LOW", "cls_l", "l_d")):
                        if tpo[cls_k] in ("POOR", "CLEAN"):
                            yrec["overnight_eligible"] += 1
                            ext = tpo[ext_k]
                            rep = (gbx_h >= ext + tick - 1e-9) if side == "HIGH" else (gbx_l <= ext - tick + 1e-9)
                            if rep:
                                yrec["overnight_repaired"] += 1

    # H1 Touch-and-Extend events (followed D+1..D+5 while unrepaired)
    h1_events: List[dict] = []
    h1_dropped = {"after_1530": 0, "gap_16_18": 0, "gap_through": 0}

    for d in win_dates:
        if d not in meta:
            continue
        m_d = meta[d]
        tpo = m_d["tpo"]
        di = date_to_idx[d]

        for side, cls_k, ext_k in (("HIGH", "cls_h", "h_d"), ("LOW", "cls_l", "l_d")):
            cls = tpo[cls_k]
            if cls not in ("POOR", "CLEAN"):
                continue
            if not resolvable(m_d["adr20"], tick):  # addendum 1: resolution floor (hr-044)
                continue
            ext = tpo[ext_k]
            if placebo:
                # Random-level placebo: 0.10 * ADR20 inside D's range from the extreme
                offset = PLACEBO_OFFSET_ADR * m_d["adr20"]
                ext = (ext - offset) if side == "HIGH" else (ext + offset)
                if ext <= tpo["l_d"] + 1e-9 or ext >= tpo["h_d"] - 1e-9:
                    continue

            is_high = side == "HIGH"
            # AMBIG: 16:00-17:00 bars on session D itself are in the 16:00-18:00 gap;
            # if touched there, candidate dies and is counted in dropped gap_16_18.
            s_d = sessions[d]
            post_d = (s_d["sec"] >= end_sec)
            if np.any(post_d):
                if is_high and np.any(s_d["h"][post_d] >= ext - 1e-9):
                    h1_dropped["gap_16_18"] += 1
                    continue
                if (not is_high) and np.any(s_d["l"][post_d] <= ext + 1e-9):
                    h1_dropped["gap_16_18"] += 1
                    continue

            # Walk D+1..D+5
            # AMBIG: stop following candidate if a roll day, contract change, or half-day occurs in D+1..D+5.
            for age in range(1, H1_MAX_AGE + 1):
                if di + age >= len(all_dates):
                    break
                dn = all_dates[di + age]
                if dn > win_end:
                    break
                if dn not in meta:
                    break
                m_n = meta[dn]
                if m_n["contract"] != m_d["contract"]:
                    break
                sn = sessions[dn]
                hi = sn["h"]
                lo = sn["l"]
                sec = sn["sec"]

                if is_high:
                    hits = np.flatnonzero(hi >= ext - 1e-9)
                else:
                    hits = np.flatnonzero(lo <= ext + 1e-9)

                if len(hits) == 0:
                    continue

                t_idx = int(hits[0])
                t_sec = int(sec[t_idx])
                # Candidate dies at its first touch whatever happens
                if t_sec >= RTH_CLOSE_SEC:
                    h1_dropped["gap_16_18"] += 1
                    break
                if t_sec > H1_LAST_SEC:
                    h1_dropped["after_1530"] += 1
                    break

                t_open = float(sn["o"][t_idx])
                is_gap_through = (t_open > ext + 1e-9) if is_high else (t_open < ext - 1e-9)
                if is_gap_through and not include_gap_through:
                    h1_dropped["gap_through"] += 1
                    break

                age_stratum = "age1" if age == 1 else "age2_5"
                time_stratum = "overnight" if t_sec < RTH_OPEN_SEC else "rth"
                stratum_key = f"{side}|{age_stratum}|{time_stratum}"

                ev = {
                    "market": market,
                    "cand_date": d,
                    "event_date": dn,
                    "side": side,
                    "cls": cls,
                    "is_poor": int(cls == "POOR"),
                    "age": age,
                    "stratum": stratum_key,
                    "adr20_n": m_n["adr20"],
                    "k_pts": H1_K_ADR * m_n["adr20"],
                    "gap_through": int(is_gap_through),
                }
                if compute_outcomes:
                    ref_px = t_open if is_gap_through else ext
                    r_val, out_lbl = _score_h1_outcome(sn, t_idx, side, ref_px, ev["k_pts"])
                    ev["r"] = r_val
                    ev["outcome"] = out_lbl
                h1_events.append(ev)
                break

    # H2 Approach-to-Target events (session D-1's RTH extremes, untouched through trigger on D)
    h2_events: List[dict] = []
    h2_dropped = {"touched_before_1000": 0, "no_or_break": 0, "outside_d_band": 0, "touched_no_entry": 0}

    for d in win_dates:
        if d not in meta:
            continue
        di = date_to_idx[d]
        if di - 1 < 0:
            continue
        d_prev = all_dates[di - 1]
        if d_prev not in meta:
            continue
        m_prev = meta[d_prev]
        m_cur = meta[d]
        if m_cur["contract"] != m_prev["contract"]:
            continue

        s_cur = sessions[d]
        sec = s_cur["sec"]
        hi = s_cur["h"]
        lo = s_cur["l"]
        cl = s_cur["c"]

        or_m = (sec >= RTH_OPEN_SEC) & (sec < OR_END_SEC)
        if not np.any(or_m):
            continue
        or_h = float(np.max(hi[or_m]))
        or_l = float(np.min(lo[or_m]))
        adr20_cur = m_cur["adr20"]
        ov_ret = m_cur["rth_open"] - m_prev["rth_close"]

        # Check untouched from 18:00 of D through 09:59 ET
        pre_1000_m = sec < OR_END_SEC
        pre_h = float(np.max(hi[pre_1000_m])) if np.any(pre_1000_m) else -np.inf
        pre_l = float(np.min(lo[pre_1000_m])) if np.any(pre_1000_m) else np.inf

        tpo_prev = m_prev["tpo"]
        for side, cls_k, ext_k in (("HIGH", "cls_h", "h_d"), ("LOW", "cls_l", "l_d")):
            cls = tpo_prev[cls_k]
            if cls not in ("POOR", "CLEAN"):
                continue
            if not resolvable(m_prev["adr20"], tick):  # addendum 1: resolution floor (hr-044)
                continue
            ext = tpo_prev[ext_k]
            is_high = side == "HIGH"

            # Also check post-RTH 16:00-17:00 on D-1
            s_prev = sessions[d_prev]
            post_prev = s_prev["sec"] >= end_sec
            touched_post_prev = (
                (np.any(s_prev["h"][post_prev] >= ext - 1e-9) if is_high else np.any(s_prev["l"][post_prev] <= ext + 1e-9))
                if np.any(post_prev) else False
            )
            touched_pre_1000 = (pre_h >= ext - 1e-9) if is_high else (pre_l <= ext + 1e-9)
            if touched_post_prev or touched_pre_1000:
                h2_dropped["touched_before_1000"] += 1
                continue

            # Walk 10:00-14:00 ET while untouched
            # AMBIG: first bar in [10:00, 14:00) whose close is beyond OR AND d in [0.15, 0.50]*ADR20
            # while still untouched through the trigger bar.
            win_idxs = np.flatnonzero((sec >= OR_END_SEC) & (sec < H2_END_SEC))
            saw_or_break = False
            trig_idx = -1
            d_pts = 0.0
            for idx in win_idxs:
                if is_high:
                    if hi[idx] >= ext - 1e-9:
                        break  # touched before/at trigger -> no longer untouched
                    if cl[idx] > or_h + 1e-9:
                        saw_or_break = True
                        dist = ext - float(cl[idx])
                        if H2_D_MIN_ADR * adr20_cur - 1e-9 <= dist <= H2_D_MAX_ADR * adr20_cur + 1e-9:
                            trig_idx = int(idx)
                            d_pts = dist
                            break
                else:
                    if lo[idx] <= ext + 1e-9:
                        break
                    if cl[idx] < or_l - 1e-9:
                        saw_or_break = True
                        dist = float(cl[idx]) - ext
                        if H2_D_MIN_ADR * adr20_cur - 1e-9 <= dist <= H2_D_MAX_ADR * adr20_cur + 1e-9:
                            trig_idx = int(idx)
                            d_pts = dist
                            break

            if trig_idx < 0:
                if saw_or_break:
                    h2_dropped["outside_d_band"] += 1
                else:
                    h2_dropped["no_or_break"] += 1
                continue

            entry_idx = trig_idx + 1
            if entry_idx >= len(sec) or sec[entry_idx] >= RTH_CLOSE_SEC:
                h2_dropped["touched_no_entry"] += 1
                continue

            d_adr = d_pts / adr20_cur
            d_band = "0.15_0.30" if d_adr < 0.30 else "0.30_0.50"
            ov_toward = (ov_ret >= 0.0) if is_high else (ov_ret <= 0.0)
            ov_str = "toward" if ov_toward else "away"
            stratum_key = f"{side}|{d_band}|{ov_str}"

            ev = {
                "market": market,
                "cand_date": d_prev,
                "event_date": d,
                "side": side,
                "cls": cls,
                "is_poor": int(cls == "POOR"),
                "stratum": stratum_key,
                "adr20_n": adr20_cur,
                "d_pts": d_pts,
                "d_adr": d_adr,
            }
            if compute_outcomes:
                r_val, out_lbl = _score_h2_outcome(s_cur, entry_idx, side, ext, d_pts, adr20_cur)
                ev["r"] = r_val
                ev["outcome"] = out_lbl
            h2_events.append(ev)

    # Overnight Arm (reported-only, addendum 2 pt 5): same H1 touch/outcome machinery from 09:30 of D through D+5
    ov_events: List[dict] = []
    ov_dropped = {"outside_active": 0, "after_1530": 0, "gap_16_18": 0, "gap_through": 0}

    for d in win_dates:
        if d not in meta:
            continue
        m_d = meta[d]
        ov_tpo = m_d.get("ov_tpo")
        if ov_tpo is None:
            continue
        di = date_to_idx[d]

        for side, cls_k, ext_k in (("HIGH", "cls_h", "h_ov"), ("LOW", "cls_l", "l_ov")):
            cls = ov_tpo[cls_k]
            if cls == "OUTSIDE_ACTIVE":
                ov_dropped["outside_active"] += 1
                continue
            if cls not in ("POOR", "CLEAN"):
                continue
            ext = ov_tpo[ext_k]
            is_high = side == "HIGH"

            # Walk age 0 (same session D, strictly from 09:30 ET onward) through D+5
            # AMBIG: age == 0 uses stratum "age0" (always "rth"); age == 1 uses "age1"; age 2..5 uses "age2_5".
            for age in range(0, H1_MAX_AGE + 1):
                if di + age >= len(all_dates):
                    break
                dn = all_dates[di + age]
                if dn > win_end:
                    break
                if dn not in meta:
                    break
                m_n = meta[dn]
                if m_n["contract"] != m_d["contract"]:
                    break
                sn = sessions[dn]
                hi = sn["h"]
                lo = sn["l"]
                sec = sn["sec"]

                if age == 0:
                    if is_high:
                        hits = np.flatnonzero((sec >= RTH_OPEN_SEC) & (hi >= ext - 1e-9))
                    else:
                        hits = np.flatnonzero((sec >= RTH_OPEN_SEC) & (lo <= ext + 1e-9))
                else:
                    if is_high:
                        hits = np.flatnonzero(hi >= ext - 1e-9)
                    else:
                        hits = np.flatnonzero(lo <= ext + 1e-9)

                if len(hits) == 0:
                    continue

                t_idx = int(hits[0])
                t_sec = int(sec[t_idx])
                if t_sec >= RTH_CLOSE_SEC:
                    ov_dropped["gap_16_18"] += 1
                    break
                if t_sec > H1_LAST_SEC:
                    ov_dropped["after_1530"] += 1
                    break

                t_open = float(sn["o"][t_idx])
                is_gap_through = (t_open > ext + 1e-9) if is_high else (t_open < ext - 1e-9)
                if is_gap_through and not include_gap_through:
                    ov_dropped["gap_through"] += 1
                    break

                age_stratum = "age0" if age == 0 else ("age1" if age == 1 else "age2_5")
                time_stratum = "overnight" if t_sec < RTH_OPEN_SEC else "rth"
                stratum_key = f"{side}|{age_stratum}|{time_stratum}"

                ev = {
                    "arm": "OVERNIGHT",
                    "market": market,
                    "cand_date": d,
                    "event_date": dn,
                    "side": side,
                    "cls": cls,
                    "is_poor": int(cls == "POOR"),
                    "age": age,
                    "stratum": stratum_key,
                    "adr20_n": m_n["adr20"],
                    "k_pts": H1_K_ADR * m_n["adr20"],
                    "gap_through": int(is_gap_through),
                }
                if compute_outcomes:
                    ref_px = t_open if is_gap_through else ext
                    r_val, out_lbl = _score_h1_outcome(sn, t_idx, side, ref_px, ev["k_pts"])
                    ev["r"] = r_val
                    ev["outcome"] = out_lbl
                ov_events.append(ev)
                break

    return {
        "market": market,
        "yearly": yearly,
        "h1_events": h1_events,
        "h1_dropped": h1_dropped,
        "h2_events": h2_events,
        "h2_dropped": h2_dropped,
        "ov_events": ov_events,
        "ov_dropped": ov_dropped,
        "win_dates": win_dates,
    }


# ------------------------------------------------------------------ Power & Block Bootstrap
def assign_calendar_blocks(all_win_dates: Sequence[str]) -> Dict[str, int]:
    """Map sorted unique trading dates to 5-trading-day calendar block IDs (shared by NQ and ES)."""
    uniq = sorted(set(all_win_dates))
    return {d: i // 5 for i, d in enumerate(uniq)}


RES_FLOOR_TICKS = 2  # addendum 1 (Claude, before any look): the 'flat' band 0.010 x ADR20 must span >= 2 ticks (so the clean tail >= 4 ticks)


def resolvable(adr20, tick):
    """Addendum 1: a session's extremes are candidates only when the primary tolerance is resolvable on the tick grid (hr-044)."""
    return bool(np.isfinite(adr20)) and PRIMARY_TOL_ADR * float(adr20) >= RES_FLOOR_TICKS * tick - 1e-12


def compute_mde80_r(events: Sequence[dict], date_to_block: Dict[str, int], alpha_one: float = POWER_ALPHA) -> dict:
    """Compute blind MDE80 in R using per-observation variance <= 1, deflated by 5-day block ratio.

    Formula:
      Within each side s in {HIGH, LOW} and non-empty stratum k:
        var(diff_{s,k}) <= 1/n_poor(s,k) + 1/n_clean(s,k)
        var(diff_s)     = sum_k w_{s,k}^2 * var(diff_{s,k}),  w_{s,k} = n_poor(s,k) / sum_j n_poor(s,j)
      Pooled 50/50 side estimator:
        var_iid         = 0.25 * (var(diff_HIGH) + var(diff_LOW))
      5-day block deflation:
        eff_ratio       = n_distinct_blocks_with_event / n_total_events
        var_eff         = var_iid / eff_ratio
      MDE80             = (z_{1-alpha} + z_{0.80}) * sqrt(var_eff)
    """
    if not events:
        return {"mde80_r": float("inf"), "gate": "FAIL", "n_events": 0, "n_blocks": 0, "eff_ratio": 0.0}

    by_side_strat: Dict[str, Dict[str, List[int]]] = {"HIGH": {}, "LOW": {}}
    blocks_seen = set()
    for ev in events:
        blocks_seen.add(date_to_block[ev["event_date"]])
        s = ev["side"]
        st = ev["stratum"]
        if st not in by_side_strat[s]:
            by_side_strat[s][st] = [0, 0]
        if ev["is_poor"]:
            by_side_strat[s][st][0] += 1
        else:
            by_side_strat[s][st][1] += 1

    side_vars = {}
    empty_strata = 0
    for s in ("HIGH", "LOW"):
        non_empty = {st: cnt for st, cnt in by_side_strat[s].items() if cnt[0] > 0 and cnt[1] > 0}
        empty_strata += len(by_side_strat[s]) - len(non_empty)
        tot_p = sum(cnt[0] for cnt in non_empty.values())
        if tot_p == 0:
            side_vars[s] = float("inf")
            continue
        v = 0.0
        for np_s, nc_s in non_empty.values():
            w = np_s / tot_p
            v += (w ** 2) * (1.0 / np_s + 1.0 / nc_s)
        side_vars[s] = v

    if not np.isfinite(side_vars["HIGH"]) or not np.isfinite(side_vars["LOW"]):
        return {
            "mde80_r": float("inf"),
            "gate": "FAIL",
            "n_events": len(events),
            "n_blocks": len(blocks_seen),
            "eff_ratio": len(blocks_seen) / len(events),
            "empty_strata": empty_strata,
        }

    var_iid = 0.25 * (side_vars["HIGH"] + side_vars["LOW"])
    # addendum 1 (Claude): the original n_blocks / n_events deflation treated every event in a 5-day block as ONE
    # observation (2056 events -> 218), far harsher than the bootstrap it forecasts. Outcome-free replacement: events that
    # share a date, side and arm (NQ and ES on the same day) count once; different days are separate events.
    eff_ratio = len({(ev["event_date"], ev["side"], ev["is_poor"]) for ev in events}) / len(events)
    var_eff = var_iid / eff_ratio
    se_eff = math.sqrt(var_eff)
    mde80 = float((norm.ppf(1.0 - alpha_one) + norm.ppf(0.80)) * se_eff)
    return {
        "mde80_r": mde80,
        "gate": "PASS" if mde80 <= MDE_GATE_R else "FAIL",
        "n_events": len(events),
        "n_poor": sum(ev["is_poor"] for ev in events),
        "n_clean": sum(1 - ev["is_poor"] for ev in events),
        "n_blocks": len(blocks_seen),
        "eff_ratio": eff_ratio,
        "se_eff": se_eff,
        "empty_strata": empty_strata,
    }


def _stratified_5050_stat(
    side_arr: np.ndarray,
    strat_arr: np.ndarray,
    poor_arr: np.ndarray,
    r_arr: np.ndarray,
    n_strata_per_side: int,
) -> Tuple[float, float, float, int]:
    """Compute within-side POOR-weighted stratified diff, pooled 50/50 across HIGH & LOW.

    Returns (pooled_diff, high_diff, low_diff, empty_strata_dropped).
    """
    side_diffs = [np.nan, np.nan]
    empty_dropped = 0
    for s_idx in (0, 1):
        w_sum = 0.0
        d_acc = 0.0
        for k in range(n_strata_per_side):
            m = (side_arr == s_idx) & (strat_arr == k)
            mp = m & (poor_arr == 1)
            mc = m & (poor_arr == 0)
            np_k = int(np.sum(mp))
            nc_k = int(np.sum(mc))
            if np_k == 0 or nc_k == 0:
                empty_dropped += 1
                continue
            diff_k = float(np.mean(r_arr[mp]) - np.mean(r_arr[mc]))
            w_sum += float(np_k)
            d_acc += float(np_k) * diff_k
        if w_sum > 0:
            side_diffs[s_idx] = d_acc / w_sum
    if np.isfinite(side_diffs[0]) and np.isfinite(side_diffs[1]):
        pooled = 0.5 * (side_diffs[0] + side_diffs[1])
    else:
        pooled = float("nan")
    return pooled, float(side_diffs[0]), float(side_diffs[1]), empty_dropped


def block_bootstrap_stratified(
    events: Sequence[dict],
    date_to_block: Dict[str, int],
    B: int = BOOT_B,
    seed: int = BOOT_SEED,
) -> dict:
    """Stratified 5-trading-day calendar-block bootstrap (shared by NQ & ES).

    Resamples 5-day calendar blocks with replacement; computes centered one-sided p for POOR > CLEAN.
    """
    if not events:
        return {"diff": float("nan"), "p_one": float("nan"), "n_events": 0}

    strata_by_side = {"HIGH": sorted({ev["stratum"] for ev in events if ev["side"] == "HIGH"}),
                      "LOW": sorted({ev["stratum"] for ev in events if ev["side"] == "LOW"})}
    # Ensure consistent stratum indexing per side
    all_strat_suffixes = sorted({ev["stratum"].split("|", 1)[1] for ev in events})
    suf_to_idx = {s: i for i, s in enumerate(all_strat_suffixes)}
    S = len(all_strat_suffixes)

    n = len(events)
    side_arr = np.array([0 if ev["side"] == "HIGH" else 1 for ev in events], dtype=np.int8)
    strat_arr = np.array([suf_to_idx[ev["stratum"].split("|", 1)[1]] for ev in events], dtype=np.int16)
    poor_arr = np.array([ev["is_poor"] for ev in events], dtype=np.int8)
    r_arr = np.array([ev["r"] for ev in events], dtype=np.float64)
    blk_arr = np.array([date_to_block[ev["event_date"]] for ev in events], dtype=np.int32)

    obs_pooled, obs_hi, obs_lo, empty_dropped = _stratified_5050_stat(
        side_arr, strat_arr, poor_arr, r_arr, S
    )

    # All calendar blocks present in the window
    max_blk = max(date_to_block.values())
    min_blk = min(date_to_block.values())
    n_blks = max_blk - min_blk + 1
    blk_offset = blk_arr - min_blk

    # Aggregate (n_poor, sum_r_poor, n_clean, sum_r_clean) per (block, side, stratum)
    # Shape: (n_blks, 2, S)
    bp_n = np.zeros((n_blks, 2, S), dtype=np.float64)
    bp_y = np.zeros((n_blks, 2, S), dtype=np.float64)
    bc_n = np.zeros((n_blks, 2, S), dtype=np.float64)
    bc_y = np.zeros((n_blks, 2, S), dtype=np.float64)

    for b_i, s_i, st_i, ip, rv in zip(blk_offset, side_arr, strat_arr, poor_arr, r_arr):
        if ip == 1:
            bp_n[b_i, s_i, st_i] += 1.0
            bp_y[b_i, s_i, st_i] += rv
        else:
            bc_n[b_i, s_i, st_i] += 1.0
            bc_y[b_i, s_i, st_i] += rv

    rng = np.random.default_rng(seed)
    # Process in chunks to keep memory well under guard limit
    chunk = 2000
    boot_diffs = np.empty(B, dtype=np.float64)
    for start in range(0, B, chunk):
        end = min(B, start + chunk)
        csize = end - start
        draws = rng.integers(0, n_blks, size=(csize, n_blks))
        pn = bp_n[draws].sum(axis=1)  # (csize, 2, S)
        py = bp_y[draws].sum(axis=1)
        cn = bc_n[draws].sum(axis=1)
        cy = bc_y[draws].sum(axis=1)

        valid = (pn > 0) & (cn > 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            d_st = np.where(valid, (py / pn) - (cy / cn), 0.0)
            w_st = np.where(valid, pn, 0.0)
            w_side = w_st.sum(axis=2)  # (csize, 2)
            d_side = np.where(w_side > 0, (w_st * d_st).sum(axis=2) / w_side, np.nan)
            both_sides = np.isfinite(d_side[:, 0]) & np.isfinite(d_side[:, 1])
            boot_diffs[start:end] = np.where(both_sides, 0.5 * (d_side[:, 0] + d_side[:, 1]), np.nan)

    valid_b = boot_diffs[np.isfinite(boot_diffs)]
    se = float(np.std(valid_b, ddof=1)) if len(valid_b) > 1 else float("nan")
    ci95 = [float(x) for x in np.quantile(valid_b, [0.025, 0.975])] if len(valid_b) > 1 else [float("nan"), float("nan")]
    # Centered one-sided p-value for POOR > CLEAN
    p_one = float((1.0 + np.sum((valid_b - obs_pooled) >= obs_pooled)) / (len(valid_b) + 1.0)) if len(valid_b) > 0 and np.isfinite(obs_pooled) else float("nan")

    return {
        "n_events": n,
        "n_poor": int(np.sum(poor_arr == 1)),
        "n_clean": int(np.sum(poor_arr == 0)),
        "diff": obs_pooled,
        "diff_high": obs_hi,
        "diff_low": obs_lo,
        "empty_strata_dropped": empty_dropped,
        "se": se,
        "ci95": ci95,
        "p_one": p_one,
        "valid_draws": int(len(valid_b)),
    }


# ------------------------------------------------------------------ Ledger
def log_look(kind: str, tests: int, window: str, label: str) -> str:
    """Log EXPLORE or CONFIRM look via scripts/msm/log_look.mjs BEFORE reading outcomes."""
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True
    ).stdout.strip()
    payload = {
        "family": FAMILY,
        "dataWindow": window,
        "kind": kind,
        "tests": tests,
        "label": label,
        "script": SCRIPT_REL,
        "prereg": PREREG,
        "commit": commit,
    }
    r = subprocess.run(
        ["node", os.path.join(REPO, "scripts", "msm", "log_look.mjs"), json.dumps(payload)],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        sys.exit(f"look not logged: {r.stderr}")
    return json.loads(r.stdout.strip().splitlines()[-1])["id"]


# ------------------------------------------------------------------ Dry & Run Pipelines
def run_dry(win_start: str = DISC_START, win_end: str = DISC_END, write_json: bool = True) -> dict:
    """Outcome-free dry run: counts, tolerances in ticks, floor binds, strata, MDE80, gate."""
    per_market = {}
    all_win_dates: List[str] = []
    h1_all: List[dict] = []
    h2_all: List[dict] = []
    ov_all: List[dict] = []

    for mkt in MARKETS:
        sessions = load_market_sessions(mkt, max_session_date=CONF_END)
        res_010 = extract_market_events(
            sessions, mkt, win_start, win_end, compute_outcomes=False, poor_tol_adr=PRIMARY_TOL_ADR
        )
        res_005 = extract_market_events(
            sessions, mkt, win_start, win_end, compute_outcomes=False, poor_tol_adr=ALT_TOL_ADR
        )
        all_win_dates.extend(res_010["win_dates"])
        h1_all.extend(res_010["h1_events"])
        h2_all.extend(res_010["h2_events"])
        ov_all.extend(res_010["ov_events"])

        yearly_out = {}
        for yr in sorted(res_010["yearly"].keys()):
            y10 = res_010["yearly"][yr]
            y05 = res_005["yearly"][yr]
            n_used = max(y10["sessions_used"], 1)
            ov_el = max(y10["overnight_eligible"], 1)
            yearly_out[yr] = {
                "sessions_used": y10["sessions_used"],
                "excluded": y10["excluded"],
                "tol_010": {"HIGH": y10["HIGH"], "LOW": y10["LOW"]},
                "tol_005": {"HIGH": y05["HIGH"], "LOW": y05["LOW"]},
                "med_ticks_010": float(np.median(y10["tol_010_ticks"])) if y10["tol_010_ticks"] else 0.0,
                "med_ticks_005": float(np.median(y10["tol_005_ticks"])) if y10["tol_005_ticks"] else 0.0,
                "floor_binds_010": y10["floor_binds_010"],
                "floor_binds_010_pct": 100.0 * y10["floor_binds_010"] / n_used,
                "floor_binds_005": y10["floor_binds_005"],
                "floor_binds_005_pct": 100.0 * y10["floor_binds_005"] / n_used,
                "overnight_repaired": y10["overnight_repaired"],
                "overnight_eligible": y10["overnight_eligible"],
                "overnight_repair_pct": 100.0 * y10["overnight_repaired"] / ov_el,
                "descriptive_poor_010": {
                    "late": y10["late_poor"],
                    "early": y10["early_poor"],
                    "p3plus": y10["p3plus_poor"],
                    "p2": y10["p2_poor"],
                },
                "overnight": y10["overnight"],
            }

        per_market[mkt] = {
            "yearly": yearly_out,
            "h1_dropped": res_010["h1_dropped"],
            "h2_dropped": res_010["h2_dropped"],
            "ov_dropped": res_010["ov_dropped"],
        }
        del sessions  # free memory before loading next market

    date_to_block = assign_calendar_blocks(all_win_dates)
    mde_h1 = compute_mde80_r(h1_all, date_to_block, alpha_one=FAMILY_ALPHA)  # addendum 2: H2 dropped, H1 is a family of one
    mde_h2 = compute_mde80_r(h2_all, date_to_block, alpha_one=POWER_ALPHA)

    def _strata_counts(evs: Sequence[dict]) -> dict:
        out: Dict[str, Dict[str, int]] = {}
        for ev in evs:
            st = ev["stratum"]
            if st not in out:
                out[st] = {"POOR": 0, "CLEAN": 0}
            out[st][ev["cls"]] += 1
        return dict(sorted(out.items()))

    summary = {
        "window": f"{win_start}..{win_end}",
        "per_market": per_market,
        "h1_strata_counts": _strata_counts(h1_all),
        "h2_strata_counts": _strata_counts(h2_all),
        "ov_strata_counts": _strata_counts(ov_all),
        "ov_total_touches": len(ov_all),
        "ov_total_poor": sum(ev["is_poor"] for ev in ov_all),
        "ov_total_clean": sum(1 - ev["is_poor"] for ev in ov_all),
        "power_gate": {
            "mde_gate_r": MDE_GATE_R,
            "alpha_one_h1": FAMILY_ALPHA, "alpha_one_h2": POWER_ALPHA,
            "H1": mde_h1,
            "H2": mde_h2,
        },
    }

    if write_json:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(DRY_JSON, "w") as f:
            json.dump(summary, f, indent=2)
    return summary


def _print_dry_summary(summary: dict) -> None:
    print(f"=== DRY (OUTCOME-FREE) {summary['window']} ===")
    for mkt, md in summary["per_market"].items():
        print(f"\n[{mkt}] Yearly counts & tick tolerances:")
        print("Year | Used | Excl(R/PR/HD/W) | H_010(P/C/A) | L_010(P/C/A) | H_005(P/C/A) | L_005(P/C/A) | Ticks(010/005) | Floor(010/005) | ON_Rep% | Late/Early | 3+/2")
        for yr, y in md["yearly"].items():
            ex = y["excluded"]
            ex_s = f"{ex['roll']}/{ex['post_roll']}/{ex['half_day']}/{ex['warmup']}"
            h10 = y["tol_010"]["HIGH"]; l10 = y["tol_010"]["LOW"]
            h05 = y["tol_005"]["HIGH"]; l05 = y["tol_005"]["LOW"]
            dp = y["descriptive_poor_010"]
            print(
                f"{yr} | {y['sessions_used']:4d} | {ex_s:15s} | "
                f"{h10['POOR']:2d}/{h10['CLEAN']:3d}/{h10['AMBIG']:3d} | "
                f"{l10['POOR']:2d}/{l10['CLEAN']:3d}/{l10['AMBIG']:3d} | "
                f"{h05['POOR']:2d}/{h05['CLEAN']:3d}/{h05['AMBIG']:3d} | "
                f"{l05['POOR']:2d}/{l05['CLEAN']:3d}/{l05['AMBIG']:3d} | "
                f"{y['med_ticks_010']:5.1f}/{y['med_ticks_005']:5.1f}  | "
                f"{y['floor_binds_010']:3d}/{y['floor_binds_005']:3d}       | "
                f"{y['overnight_repair_pct']:6.1f}% | "
                f"{dp['late']:3d}/{dp['early']:3d}    | {dp['p3plus']:3d}/{dp['p2']:3d}"
            )
        print(f"[{mkt}] H1 dropped: {md['h1_dropped']}")
        print(f"[{mkt}] H2 dropped: {md['h2_dropped']}")
        print(f"[{mkt}] Overnight (reported-only) yearly:")
        print("Year | Unres | H_OV(P/C/A/Out)   | L_OV(P/C/A/Out)")
        for yr, y in md["yearly"].items():
            ov = y["overnight"]
            ho = ov["HIGH"]; lo = ov["LOW"]
            print(
                f"{yr} | {ov['unresolvable']:5d} | "
                f"{ho['POOR']:3d}/{ho['CLEAN']:3d}/{ho['AMBIG']:3d}/{ho['OUTSIDE_ACTIVE']:3d} | "
                f"{lo['POOR']:3d}/{lo['CLEAN']:3d}/{lo['AMBIG']:3d}/{lo['OUTSIDE_ACTIVE']:3d}"
            )
        print(f"[{mkt}] OV dropped: {md['ov_dropped']}")

    print("\nH1 strata counts (POOR / CLEAN):", json.dumps(summary["h1_strata_counts"]))
    print("H2 strata counts (POOR / CLEAN):", json.dumps(summary["h2_strata_counts"]))
    print(
        f"OV strata counts (n={summary['ov_total_touches']}, POOR={summary['ov_total_poor']}, "
        f"CLEAN={summary['ov_total_clean']}):",
        json.dumps(summary["ov_strata_counts"]),
    )
    for k in ("H1", "H2"):
        g = summary["power_gate"][k]
        print(
            f"Power {k}: n={g['n_events']} (POOR={g.get('n_poor', 0)}, CLEAN={g.get('n_clean', 0)}), "
            f"blocks={g['n_blocks']}, eff_ratio={g['eff_ratio']:.3f}, "
            f"MDE80={g['mde80_r']:.4f} R -> {g['gate']}"
        )


def _net_r_summary(events: Sequence[dict], latest_nq_adr20: float, is_h1: bool) -> dict:
    """Compute gross and net R on NQ at historical $4 RT and at latest discovery ADR20."""
    nq_evs = [ev for ev in events if ev["market"] == "NQ"]
    if not nq_evs:
        return {"n_nq": 0}
    scale = H1_K_ADR if is_h1 else None
    hist_costs = [NQ_RT_COST_PTS / (ev["k_pts"] if is_h1 else ev["d_pts"]) for ev in nq_evs]
    latest_costs = [
        NQ_RT_COST_PTS / ((scale * latest_nq_adr20) if is_h1 else (ev["d_adr"] * latest_nq_adr20))
        for ev in nq_evs
    ]
    poor_mask = np.array([ev["is_poor"] == 1 for ev in nq_evs])
    r_arr = np.array([ev["r"] for ev in nq_evs])
    hc_arr = np.array(hist_costs)
    lc_arr = np.array(latest_costs)
    return {
        "n_nq": len(nq_evs),
        "poor_gross_r": float(np.mean(r_arr[poor_mask])) if np.any(poor_mask) else float("nan"),
        "poor_net_hist_r": float(np.mean(r_arr[poor_mask] - hc_arr[poor_mask])) if np.any(poor_mask) else float("nan"),
        "poor_net_latest_r": float(np.mean(r_arr[poor_mask] - lc_arr[poor_mask])) if np.any(poor_mask) else float("nan"),
        "mean_hist_cost_r": float(np.mean(hc_arr)),
        "mean_latest_cost_r": float(np.mean(lc_arr)),
        "latest_nq_adr20": latest_nq_adr20,
    }


def _verdict_words(passed: bool, mde80: float, diff: float) -> str:
    if mde80 > MDE_GATE_R:
        return "cannot be resolved on this data"
    if passed:
        return "LEAN, discovery only"
    if np.isfinite(diff) and diff > 0:
        return "NOT SHOWN, right sign (lean)"
    return f"NOT SHOWN at the size we could see (MDE {mde80:.3f} R)"


def run_outcomes(window: str, trader_go: bool) -> dict:
    """Execute discovery or confirm outcome analysis after power gate and ledger logging."""
    if window == "discovery":
        if os.path.exists(DISC_JSON):
            sys.exit(f"REFUSED: {DISC_JSON} already exists (second run prohibited).")
        win_start, win_end = DISC_START, DISC_END
        out_path = DISC_JSON
        kind = "EXPLORE"
        win_label = "2016-10-03..2020-12-31 NQ+ES+RTY"
        look_label = "row 438 H1 discovery (addendum 2)"
    else:
        if not os.path.exists(DISC_JSON):
            sys.exit(f"REFUSED: {DISC_JSON} does not exist. Run discovery first.")
        if not trader_go:
            sys.exit("REFUSED: confirm requires --trader-go.")
        if os.path.exists(CONF_JSON):
            sys.exit(f"REFUSED: {CONF_JSON} already exists (second run prohibited).")
        win_start, win_end = CONF_START, CONF_END
        out_path = CONF_JSON
        kind = "CONFIRM"
        win_label = "2021-01-01..2023-03-06 NQ+ES+RTY"
        look_label = "row 438 H1 confirm (addendum 2)"

    # 1. Outcome-free power gate check
    dry_sum = run_dry(win_start, win_end, write_json=False)
    gate_h1 = dry_sum["power_gate"]["H1"]["gate"] == "PASS"
    gate_h2 = False  # addendum 2: H2 dropped before any look (MDE 0.56 R), reported as cannot be resolved
    if not gate_h1 and not gate_h2:
        sys.exit("POWER GATE FAILED FOR H1 (H2 dropped by addendum 2) (> 0.25 R). No look spent.")

    # 2. Log look FIRST before reading any outcomes
    look_id = log_look(kind=kind, tests=1, window=win_label, label=look_label)

    # 3. Extract outcomes one market at a time
    h1_prim, h2_prim = [], []
    ov_prim = []
    h1_005, h2_005 = [], []
    h1_1615, h2_1615 = [], []
    h1_gap_incl, h1_placebo = [], []
    all_win_dates: List[str] = []
    latest_nq_adr20 = float("nan")

    for mkt in MARKETS:
        sessions = load_market_sessions(mkt, max_session_date=CONF_END)
        r_p = extract_market_events(sessions, mkt, win_start, win_end, compute_outcomes=True, poor_tol_adr=PRIMARY_TOL_ADR)
        r_005 = extract_market_events(sessions, mkt, win_start, win_end, compute_outcomes=True, poor_tol_adr=ALT_TOL_ADR)
        r_1615 = extract_market_events(sessions, mkt, win_start, win_end, compute_outcomes=True, poor_tol_adr=PRIMARY_TOL_ADR, end_sec=RTH_1615_SEC)
        r_gap = extract_market_events(sessions, mkt, win_start, win_end, compute_outcomes=True, poor_tol_adr=PRIMARY_TOL_ADR, include_gap_through=True)
        r_plc = extract_market_events(sessions, mkt, win_start, win_end, compute_outcomes=True, poor_tol_adr=PRIMARY_TOL_ADR, placebo=True)

        all_win_dates.extend(r_p["win_dates"])
        h1_prim.extend(r_p["h1_events"])
        h2_prim.extend(r_p["h2_events"])
        ov_prim.extend(r_p["ov_events"])
        h1_005.extend(r_005["h1_events"])
        h2_005.extend(r_005["h2_events"])
        h1_1615.extend(r_1615["h1_events"])
        h2_1615.extend(r_1615["h2_events"])
        h1_gap_incl.extend(r_gap["h1_events"])
        h1_placebo.extend(r_plc["h1_events"])

        if mkt == "NQ":
            _, meta_nq, _ = prepare_session_metadata(sessions, "NQ", DISC_START, DISC_END)
            if meta_nq:
                latest_nq_adr20 = meta_nq[sorted(meta_nq.keys())[-1]]["adr20"]
        del sessions

    d2b = assign_calendar_blocks(all_win_dates)

    def _eval_test(evs: Sequence[dict], is_gate_pass: bool, mde: float, is_h1: bool) -> dict:
        if not is_gate_pass:
            return {"skipped": True, "mde80_r": mde, "verdict": "cannot be resolved on this data"}
        main = block_bootstrap_stratified(evs, d2b, B=BOOT_B, seed=BOOT_SEED)
        ha = block_bootstrap_stratified([e for e in evs if e["event_date"] <= DISC_HALF_SPLIT], d2b, B=2000, seed=BOOT_SEED + 1)
        hb = block_bootstrap_stratified([e for e in evs if e["event_date"] > DISC_HALF_SPLIT], d2b, B=2000, seed=BOOT_SEED + 2)
        nq = block_bootstrap_stratified([e for e in evs if e["market"] == "NQ"], d2b, B=2000, seed=BOOT_SEED + 3)
        net = _net_r_summary(evs, latest_nq_adr20, is_h1=is_h1)
        return {
            "skipped": False,
            "mde80_r": mde,
            "main": main,
            "half_a": ha,
            "half_b": hb,
            "nq_alone": nq,
            "net_r": net,
        }

    res_h1 = _eval_test(h1_prim, gate_h1, dry_sum["power_gate"]["H1"]["mde80_r"], is_h1=True)
    res_h2 = _eval_test(h2_prim, gate_h2, dry_sum["power_gate"]["H2"]["mde80_r"], is_h1=False)

    # Holm adjustment over active tests
    pvals = []
    idx_map = []
    for name, res in (("H1", res_h1), ("H2", res_h2)):
        if not res["skipped"] and np.isfinite(res["main"]["p_one"]):
            pvals.append(res["main"]["p_one"])
            idx_map.append(name)
    if pvals:
        adj = holm(pvals)
        for name, ap in zip(idx_map, adj):
            target = res_h1 if name == "H1" else res_h2
            target["holm_p"] = float(ap)
            if window == "discovery":
                passed = (
                    ap < FAMILY_ALPHA
                    and target["half_a"]["diff"] > 0
                    and target["half_b"]["diff"] > 0
                    and target["nq_alone"]["diff"] > 0
                )
            else:
                passed = ap < FAMILY_ALPHA
            target["passed"] = bool(passed)
            target["verdict"] = _verdict_words(passed, target["mde80_r"], target["main"]["diff"])

    # Reported sensitivities
    sens = {
        "H1_005": block_bootstrap_stratified(h1_005, d2b, B=2000, seed=BOOT_SEED + 10) if gate_h1 else None,
        "H2_005": block_bootstrap_stratified(h2_005, d2b, B=2000, seed=BOOT_SEED + 11) if gate_h2 else None,
        "H1_1615": block_bootstrap_stratified(h1_1615, d2b, B=2000, seed=BOOT_SEED + 12) if gate_h1 else None,
        "H2_1615": block_bootstrap_stratified(h2_1615, d2b, B=2000, seed=BOOT_SEED + 13) if gate_h2 else None,
        "H1_gap_through_included": block_bootstrap_stratified(h1_gap_incl, d2b, B=2000, seed=BOOT_SEED + 14) if gate_h1 else None,
        "H1_random_level_placebo": block_bootstrap_stratified(h1_placebo, d2b, B=2000, seed=BOOT_SEED + 15) if gate_h1 else None,
    }

    # Reported-only overnight arm (addendum 2 pt 5): never enters Holm, gate, or verdict; look stays tests=1.
    ov_main = block_bootstrap_stratified(ov_prim, d2b, B=BOOT_B, seed=BOOT_SEED + 20)
    ov_by_market = {
        mkt: block_bootstrap_stratified(
            [e for e in ov_prim if e["market"] == mkt],
            d2b,
            B=2000,
            seed=BOOT_SEED + 21 + idx,
        )
        for idx, mkt in enumerate(MARKETS)
    }
    overnight_arm = {
        "reported_only": True,
        "counts": {
            "n_events": ov_main["n_events"],
            "n_poor": ov_main.get("n_poor", 0),
            "n_clean": ov_main.get("n_clean", 0),
            "by_market": {
                mkt: {
                    "n_events": ov_by_market[mkt]["n_events"],
                    "n_poor": ov_by_market[mkt].get("n_poor", 0),
                    "n_clean": ov_by_market[mkt].get("n_clean", 0),
                }
                for mkt in MARKETS
            },
        },
        "main": ov_main,
        "by_market": ov_by_market,
    }

    out = {
        "look_id": look_id,
        "window": win_label,
        "H1": res_h1,
        "H2": res_h2,
        "overnight_arm": overnight_arm,
        "sensitivities": sens,
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    return out


# ------------------------------------------------------------------ Selftest
def _make_synthetic_session(
    date_str: str,
    period_highs: Sequence[float],
    period_lows: Sequence[float],
    base_open: float = 10000.0,
    contract: str = "NQZ20",
    is_roll: bool = False,
) -> dict:
    """Create a 390-bar RTH + 60-bar Globex synthetic session for unit testing."""
    assert len(period_highs) == 13 and len(period_lows) == 13
    secs = []
    o, h, l, c = [], [], [], []
    # 18:00-18:59 Globex (60 bars)
    for m in range(60):
        secs.append(m * 60)
        o.append(base_open); h.append(base_open + 1.0); l.append(base_open - 1.0); c.append(base_open)
    # 09:30-15:59 RTH (13 periods * 30 bars)
    for p in range(13):
        s0 = RTH_OPEN_SEC + p * PERIOD_SEC
        for b in range(30):
            secs.append(s0 + b * 60)
            mid = 0.5 * (period_highs[p] + period_lows[p])
            o.append(mid); c.append(mid)
            h.append(period_highs[p] if b == 0 else mid + 0.25)
            l.append(period_lows[p] if b == 0 else mid - 0.25)
    return {
        "date": date_str,
        "sec": np.array(secs, dtype=np.int32),
        "o": np.array(o, dtype=np.float64),
        "h": np.array(h, dtype=np.float64),
        "l": np.array(l, dtype=np.float64),
        "c": np.array(c, dtype=np.float64),
        "is_roll": is_roll,
        "contract": contract,
    }


def run_selftest() -> None:
    """Comprehensive synthetic selftest suite. Exits non-zero if any check fails."""
    results: List[Tuple[str, bool, str]] = []

    def _rec(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, ok, detail))
        status = "PASS" if ok else "FAIL"
        print(f"  [{status}] {name}" + (f" ({detail})" if detail else ""))

    # 1. Date guard: 2023-03-07 bar refused; 2016-09-30 session excluded from discovery
    bad_idx = pd.DatetimeIndex([pd.Timestamp("2023-03-07 09:30:00", tz="America/New_York").tz_convert("UTC")])
    refused = False
    try:
        assert_cutoff_utc(bad_idx, "selftest")
    except AssertionError:
        refused = True
    _rec("date_guard_2023_03_07_refused", refused)

    # 2016-09-30 excluded from discovery window
    sess_pre = _make_synthetic_session("2016-09-30", [10010.0] * 13, [9990.0] * 13)
    win_d, _, _ = prepare_session_metadata({"2016-09-30": sess_pre}, "NQ", DISC_START, DISC_END)
    _rec("date_guard_2016_09_30_excluded", "2016-09-30" not in win_d)

    # 2. Classify parity with row 82 (poor, clean, ambiguous, 1-tick floor)
    adr = 20.0  # 0.010*20 = 0.20 < 0.25 tick -> 1-tick floor binds!
    # Poor high (two periods at 10010.0), Clean low (one period at 9990.0, others >= 9991.0 -> tail 1.0 >= 0.40)
    ph_poor = [10010.0, 10010.0] + [10005.0] * 11
    pl_clean = [9990.0] + [9991.0] * 12
    s_p = _make_synthetic_session("2017-01-03", ph_poor, pl_clean)
    rth_m = (s_p["sec"] >= RTH_OPEN_SEC) & (s_p["sec"] < RTH_CLOSE_SEC)
    df_rth = pd.DataFrame({"sec": s_p["sec"][rth_m], "h": s_p["h"][rth_m], "l": s_p["l"][rth_m]})
    ref_out = classify_rth_tpo(df_rth, adr20=adr, tick_tol=0.25, poor_tol_adr=0.010, clean_tail_adr=0.020)
    adp_out = classify_session_tpo(s_p, adr20=adr, tick=0.25, poor_tol_adr=0.010)
    _rec(
        "classify_parity_poor_clean_floor",
        ref_out == adp_out and adp_out["cls_h"] == "POOR" and adp_out["cls_l"] == "CLEAN",
        f"cls_h={adp_out['cls_h']}, cls_l={adp_out['cls_l']}",
    )
    # Ambiguous profile: 1 period at 10010.0, second at 10009.75 (tail 0.25 < 0.02*20=0.40, > 0.25? wait: 10009.75 is within 0.25 -> POOR; 10009.70 -> tail 0.30 < 0.40 -> AMBIG)
    ph_amb = [10010.0] + [10009.70] * 12
    s_a = _make_synthetic_session("2017-01-04", ph_amb, pl_clean)
    adp_amb = classify_session_tpo(s_a, adr20=adr, tick=0.25, poor_tol_adr=0.010)
    _rec("classify_ambiguous", adp_amb["cls_h"] == "AMBIG")

    # 3. Repair / first-touch logic: candidate dies at first touch; 1-tick-through bar repairs it
    # addendum 1: the resolution floor itself (ADR20 20 -> 0.20 pt < 2 ticks: refused; ADR20 50 -> 0.50 pt: kept)
    _rec("resolution_floor", (not resolvable(20.0, 0.25)) and resolvable(50.0, 0.25) and not resolvable(float("nan"), 0.25))
    _saved_floor = globals()["RES_FLOOR_TICKS"]; globals()["RES_FLOOR_TICKS"] = 0  # the synthetic sessions below use ADR20 20
    # Build 21 warmup + D + D+1 + D+2
    synth_sess = {}
    for k in range(21):
        dt = f"2017-01-{k+1:02d}"
        synth_sess[dt] = _make_synthetic_session(dt, [10010.0] * 13, [9990.0] * 13)
    # Day 22 (D): POOR high at 10010.0
    synth_sess["2017-01-22"] = _make_synthetic_session("2017-01-22", [10010.0, 10010.0] + [10005.0] * 11, [9990.0] + [9991.0] * 12)
    # Day 23 (D+1): touches 10010.25 (1 tick through) at 10:00, then extends +3.0 (k=0.15*20=3.0)
    s23 = _make_synthetic_session("2017-01-23", [10008.0] * 13, [10007.5] * 13)
    idx_1000 = int(np.flatnonzero(s23["sec"] == OR_END_SEC)[0])
    s23["h"][idx_1000] = 10010.25   # touch bar (1 tick through)
    s23["h"][idx_1000 + 1] = 10013.5  # next bar extends
    synth_sess["2017-01-23"] = s23
    # Day 24 (D+2): also touches 10010.0 -> must NOT generate a second touch for D=2017-01-22
    s24 = _make_synthetic_session("2017-01-24", [10010.0] * 13, [9992.0] * 13)
    synth_sess["2017-01-24"] = s24
    ev_res = extract_market_events(synth_sess, "NQ", "2017-01-22", "2017-01-24", compute_outcomes=True)
    d22_h1 = [e for e in ev_res["h1_events"] if e["cand_date"] == "2017-01-22" and e["side"] == "HIGH"]
    _rec("first_touch_dies_and_repairs", len(d22_h1) == 1 and d22_h1[0]["event_date"] == "2017-01-23" and d22_h1[0]["r"] == 1.0)

    # 4. Touch-bar exclusion (walk starts next bar): if touch bar ITSELF hits both +k and -k, walk ignores touch bar
    s_tb = _make_synthetic_session("2017-01-23", [10009.5] * 13, [10008.5] * 13)
    s_tb["o"][idx_1000] = 10009.0
    s_tb["h"][idx_1000] = 10015.0  # hits +k on touch bar
    s_tb["l"][idx_1000] = 10005.0  # hits -k on touch bar
    s_tb["h"][idx_1000 + 1] = 10013.5  # next bar hits +k cleanly
    r_tb, lbl_tb = _score_h1_outcome(s_tb, idx_1000, "HIGH", 10010.0, 3.0)
    _rec("touch_bar_excluded_from_walk", r_tb == 1.0 and lbl_tb == "EXTEND")

    # 5. Same-bar both = against (-1.0)
    s_sb = _make_synthetic_session("2017-01-23", [10009.5] * 13, [10008.5] * 13)
    s_sb["h"][idx_1000 + 1] = 10013.5
    s_sb["l"][idx_1000 + 1] = 10006.5
    r_sb, lbl_sb = _score_h1_outcome(s_sb, idx_1000, "HIGH", 10010.0, 3.0)
    _rec("same_bar_both_against", r_sb == -1.0 and lbl_sb == "SAME_BAR_REJECT")

    # 6. MTM cap +-1.0
    s_mtm = _make_synthetic_session("2017-01-23", [10009.5] * 13, [10008.5] * 13)
    last_rth = int(np.flatnonzero(s_mtm["sec"] < RTH_CLOSE_SEC)[-1])
    s_mtm["c"][last_rth] = 10020.0  # +10 pts / 3.0 k = +3.33 -> capped at +1.0
    r_mtm, lbl_mtm = _score_h1_outcome(s_mtm, idx_1000, "HIGH", 10010.0, 3.0)
    _rec("mtm_cap_plus_one", r_mtm == 1.0 and lbl_mtm == "MTM")

    # 7. H2 trigger (one per extreme, 10:00-14:00 only, d band)
    # Use D-1 = 2017-01-22 (HIGH=10010), D = 2017-01-23 (OR high=10004, ADR20=20 -> d in [3.0, 10.0])
    s23_h2 = _make_synthetic_session("2017-01-23", [10004.0] * 13, [10002.0] * 13)
    # Break OR at 10:05 with close=10005.0 -> d = 10010 - 10005 = 5.0 (0.25 ADR20, inside [0.15, 0.50])
    idx_1005 = idx_1000 + 5
    s23_h2["c"][idx_1005] = 10005.0
    s23_h2["o"][idx_1005 + 1] = 10005.0
    s23_h2["l"][idx_1005 + 1] = 10004.5
    s23_h2["h"][idx_1005 + 2] = 10010.5  # hits target = 10010 + 0.02*20 = 10010.4
    synth_h2 = dict(synth_sess)
    synth_h2["2017-01-23"] = s23_h2
    synth_h2.pop("2017-01-24", None)
    ev_h2 = extract_market_events(synth_h2, "NQ", "2017-01-22", "2017-01-23", compute_outcomes=True)
    h2_d23 = [e for e in ev_h2["h2_events"] if e["event_date"] == "2017-01-23" and e["side"] == "HIGH"]
    _rec("h2_trigger_one_per_extreme", len(h2_d23) == 1 and h2_d23[0]["outcome"] == "TARGET")
    globals()["RES_FLOOR_TICKS"] = _saved_floor

    # 8. Bootstrap: planted +0.3 R POOR effect detected AND negative control (effect removed) NOT detected
    def _gen_boot_events(effect_r: float, seed_val: int) -> Tuple[List[dict], Dict[str, int]]:
        rng = np.random.default_rng(seed_val)
        dates = [f"2018-{(i // 20) + 1:02d}-{(i % 20) + 1:02d}" for i in range(100)]
        d2b = assign_calendar_blocks(dates)
        evs = []
        for dt in dates:
            for side in ("HIGH", "LOW"):
                for cls, ip in (("POOR", 1), ("CLEAN", 0)):
                    r_val = float(rng.normal(effect_r if ip else 0.0, 0.5))
                    evs.append({
                        "event_date": dt, "side": side, "stratum": f"{side}|age1|rth",
                        "is_poor": ip, "r": r_val,
                    })
        return evs, d2b

    evs_plant, d2b_plant = _gen_boot_events(0.30, 42)
    b_plant = block_bootstrap_stratified(evs_plant, d2b_plant, B=1000, seed=1)
    evs_zero, d2b_zero = _gen_boot_events(0.0, 42)
    b_zero = block_bootstrap_stratified(evs_zero, d2b_zero, B=1000, seed=1)
    _rec("bootstrap_planted_0.3R_detected", b_plant["p_one"] < 0.05 and b_zero["p_one"] > 0.10,
         f"planted_p={b_plant['p_one']:.4f}, removed_p={b_zero['p_one']:.4f}")

    # 9. Null calibration over 200 seeds (cv-120 binomial bound at alpha=0.05)
    n_seeds = 200
    fp = 0
    for sd in range(n_seeds):
        evs_n, d2b_n = _gen_boot_events(0.0, 1000 + sd)
        bn = block_bootstrap_stratified(evs_n, d2b_n, B=400, seed=2000 + sd)
        if bn["p_one"] < 0.05:
            fp += 1
    p_binom = float(binom.cdf(fp, n_seeds, 0.05))
    # Expect fp around 10 (5%); binomial two-sided 99.9% bound is ~[1, 22]
    _rec("bootstrap_null_200_seeds_cv120", 1 <= fp <= 22, f"fp={fp}/{n_seeds} (cdf={p_binom:.3f})")

    # 10. Second-run refusal, confirm refusal without --trader-go, argv refusal
    with tempfile.TemporaryDirectory() as td:
        fake_disc = os.path.join(td, "discovery_result.json")
        with open(fake_disc, "w") as f:
            f.write("{}")
        # Test subprocess argv refusal (exit 2)
        p_argv = subprocess.run(
            [sys.executable, os.path.abspath(__file__), "bogus"],
            capture_output=True, text=True,
        )
        _rec("argv_refusal_exit_2", p_argv.returncode == 2)

        # Confirm refusal without --trader-go
        p_conf = subprocess.run(
            [sys.executable, os.path.abspath(__file__), "run", "--window", "confirm"],
            capture_output=True, text=True,
        )
        _rec("confirm_refusal_without_go", p_conf.returncode != 0)

        # Second-run refusal: temporarily point DISC_JSON to existing fake_disc and verify SystemExit
        global DISC_JSON
        orig_disc = DISC_JSON
        DISC_JSON = fake_disc
        refused_2nd = False
        try:
            run_outcomes("discovery", False)
        except SystemExit:
            refused_2nd = True
        finally:
            DISC_JSON = orig_disc
        _rec("second_run_refusal", refused_2nd)

    # 11. Overnight arm selftests (each failable)
    def _make_full_ov_session(
        date_str: str,
        ov_highs_31: Sequence[float],
        ov_lows_31: Sequence[float],
        rth_high: float = 10005.0,
        rth_low: float = 9955.0,
    ) -> dict:
        assert len(ov_highs_31) == 31 and len(ov_lows_31) == 31
        secs, o, h, l, c = [], [], [], [], []
        for p in range(31):
            s0 = p * PERIOD_SEC
            mid = 0.5 * (ov_highs_31[p] + ov_lows_31[p])
            for b in range(30):
                secs.append(s0 + b * 60)
                o.append(mid); c.append(mid)
                h.append(ov_highs_31[p] if b == 0 else mid + 0.25)
                l.append(ov_lows_31[p] if b == 0 else mid - 0.25)
        for p in range(13):
            s0 = RTH_OPEN_SEC + p * PERIOD_SEC
            mid = 0.5 * (rth_high + rth_low)
            for b in range(30):
                secs.append(s0 + b * 60)
                o.append(mid); c.append(mid)
                h.append(rth_high if b == 0 else mid + 0.25)
                l.append(rth_low if b == 0 else mid - 0.25)
        return {
            "date": date_str,
            "sec": np.array(secs, dtype=np.int32),
            "o": np.array(o, dtype=np.float64),
            "h": np.array(h, dtype=np.float64),
            "l": np.array(l, dtype=np.float64),
            "c": np.array(c, dtype=np.float64),
            "is_roll": False,
            "contract": "NQZ20",
        }

    # 11a. Active-period masking: flat top in 22:00-02:59 (indices 8, 14) + 1 active (idx 0) -> CLEAN (not POOR);
    # flat top in 18:30 + 19:00 (indices 1, 2) -> POOR. (adr20=50.0 -> tol=0.50, clean_tail=1.0, resolvable=True)
    ov_h_mask = [10005.0] * 31
    ov_l_mask = [9995.0] * 31
    ov_h_mask[0] = 10010.0   # 18:00 active
    ov_h_mask[8] = 10010.0   # 22:00 inactive
    ov_h_mask[14] = 10010.0  # 01:00 inactive
    s_ov_mask = _make_full_ov_session("2020-01-10", ov_h_mask, ov_l_mask)
    c_mask = classify_overnight_tpo(s_ov_mask, adr20=50.0, tick=0.25)

    ov_h_poor = [10005.0] * 31
    ov_h_poor[1] = 10010.0   # 18:30 active
    ov_h_poor[2] = 10010.0   # 19:00 active
    s_ov_poor = _make_full_ov_session("2020-01-11", ov_h_poor, ov_l_mask)
    c_poor = classify_overnight_tpo(s_ov_poor, adr20=50.0, tick=0.25)
    _rec(
        "ov_active_period_masking",
        (c_mask is not None and c_mask["cls_h"] == "CLEAN")
        and (c_poor is not None and c_poor["cls_h"] == "POOR"),
        f"inactive_flat={c_mask['cls_h'] if c_mask else None}, active_flat={c_poor['cls_h'] if c_poor else None}",
    )

    # 11b. Extreme outside active hours -> OUTSIDE_ACTIVE and not a candidate
    ov_h_out = [10005.0] * 31
    ov_h_out[10] = 10020.0   # 23:00 inactive
    ov_h_out[1] = 10010.0    # 18:30 active
    ov_h_out[2] = 10010.0    # 19:00 active
    s_ov_out = _make_full_ov_session("2020-01-22", ov_h_out, ov_l_mask)
    c_out = classify_overnight_tpo(s_ov_out, adr20=50.0, tick=0.25)

    ov_synth = {}
    for k in range(21):
        dt = f"2020-01-{k+1:02d}"
        ov_synth[dt] = _make_full_ov_session(dt, [10005.0] * 31, [9995.0] * 31, rth_high=10025.0, rth_low=9975.0)
    ov_synth["2020-01-22"] = s_ov_out
    ov_synth["2020-01-23"] = _make_full_ov_session("2020-01-23", [10022.0] * 31, [9995.0] * 31, rth_high=10022.0, rth_low=9975.0)
    ev_out = extract_market_events(ov_synth, "NQ", "2020-01-22", "2020-01-23", compute_outcomes=False)
    out_hi_evs = [e for e in ev_out["ov_events"] if e["cand_date"] == "2020-01-22" and e["side"] == "HIGH"]
    _rec(
        "ov_extreme_outside_active_not_candidate",
        c_out is not None and c_out["cls_h"] == "OUTSIDE_ACTIVE" and len(out_hi_evs) == 0,
    )

    # 11c. Overnight candidate's walk starts at 09:30 (no earlier touch on 09:00 active period; first touch on D+1 at 10:00)
    ov_h_walk = [10005.0] * 31
    ov_h_walk[1] = 10010.0   # 18:30 active
    ov_h_walk[2] = 10010.0   # 19:00 active
    ov_h_walk[30] = 10010.0  # 09:00 active (must NOT trigger a touch before 09:30)
    ov_synth_w = dict(ov_synth)
    ov_synth_w["2020-01-22"] = _make_full_ov_session("2020-01-22", ov_h_walk, ov_l_mask, rth_high=10008.0, rth_low=9975.0)
    s23_ov = _make_full_ov_session("2020-01-23", [10005.0] * 31, [9995.0] * 31, rth_high=10009.0, rth_low=10007.0)
    idx_1000_ov = int(np.flatnonzero(s23_ov["sec"] == OR_END_SEC)[0])
    s23_ov["h"][idx_1000_ov] = 10010.25      # first touch on D+1 at 10:00
    s23_ov["h"][idx_1000_ov + 1] = 10018.5   # extends +7.5 (k = 0.15 * 50 = 7.5)
    ov_synth_w["2020-01-23"] = s23_ov
    ev_w = extract_market_events(ov_synth_w, "NQ", "2020-01-22", "2020-01-23", compute_outcomes=True)
    w_hi_evs = [e for e in ev_w["ov_events"] if e["cand_date"] == "2020-01-22" and e["side"] == "HIGH"]
    _rec(
        "ov_walk_starts_at_0930",
        len(w_hi_evs) == 1
        and w_hi_evs[0]["event_date"] == "2020-01-23"
        and w_hi_evs[0]["age"] == 1
        and w_hi_evs[0]["arm"] == "OVERNIGHT"
        and w_hi_evs[0]["r"] == 1.0,
    )

    # 11d. RTH H1 events unchanged on existing synthetic sessions (ev_res from test 3)
    _rec(
        "rth_h1_unchanged_on_synth",
        len(d22_h1) == 1
        and d22_h1[0]["event_date"] == "2017-01-23"
        and d22_h1[0]["stratum"] == "HIGH|age1|rth"
        and d22_h1[0]["r"] == 1.0
        and "arm" not in d22_h1[0],
    )

    n_pass = sum(1 for _, ok, _ in results if ok)
    n_fail = len(results) - n_pass
    print(f"\nSELFTEST SUMMARY: {n_pass}/{len(results)} passed, {n_fail} failed.")
    if n_fail > 0:
        sys.exit(1)


def main() -> None:
    args = parse_cli(sys.argv[1:])
    if args["stage"] == "selftest":
        run_selftest()
    elif args["stage"] == "dry":
        summary = run_dry(DISC_START, DISC_END, write_json=True)
        _print_dry_summary(summary)
    elif args["stage"] == "run":
        out = run_outcomes(args["window"], args["trader_go"])
        print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
