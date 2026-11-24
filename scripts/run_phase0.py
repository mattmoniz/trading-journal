"""
Execute Phase 0 (outcome-blind, tests=0) of docs/DELTA_ABSORPTION_SWEEP_REVERSAL_PREREG_20261124.md.
Prints progress and writes summary JSON to ../scratch/phase0_summary.json.
"""
from __future__ import annotations

import glob
import json
import math
import os
import sys
from collections import Counter
from typing import Dict, List

import numpy as np
import psycopg2

sys.path.insert(0, os.path.dirname(__file__))
import delta_absorption_p0 as p0

MAIN_ROOT = "/home/mmoniz/trading-journal"
EARLY_CLOSE_PATH = os.path.join(MAIN_ROOT, "scratch", "early_close_dates_20261108.json")
EXPLORE_DIR = os.path.join(MAIN_ROOT, "scratch", "volbars500_full_20261028")
FORWARD_DIR = os.path.join(MAIN_ROOT, "scratch", "volbars500_forward_20261116")
J33_FIRES_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scratch", "j33_sweep_fires_explore.json"))
OUT_JSON = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scratch", "phase0_summary.json"))

DB_DSN = "host=localhost port=5432 dbname=trading_journal user=gemini_readonly password=gemini_ro_2026"
PPT = 2.0  # $2 / point for 1 MNQ


def load_rth_sessions(paths: List[str], early_close_dates: set[str], label: str) -> List[Dict[str, object]]:
    sessions: List[Dict[str, object]] = []
    skipped_roll = 0
    skipped_short = 0
    for idx, path in enumerate(sorted(paths)):
        d = os.path.basename(path)[:10]
        p0.assert_no_sealed([d], f"load_rth_sessions({label})")
        if p0.is_inside_nq_roll_week(d):
            skipped_roll += 1
            continue
        raw = p0.load_bars_500v(path)
        if raw is None:
            skipped_short += 1
            continue
        sess = p0.extract_rth_session(raw, early_close_dates)
        if sess is None:
            skipped_short += 1
            continue
        sessions.append(sess)
        if (idx + 1) % 100 == 0:
            print(f"[{label}] loaded {idx + 1}/{len(paths)} files -> {len(sessions)} RTH sessions", flush=True)
    print(f"[{label}] total={len(paths)}, kept_rth={len(sessions)}, skipped_roll={skipped_roll}, skipped_short={skipped_short}", flush=True)
    return sessions


def compute_mde80(triggers: List[Dict[str, object]]) -> Dict[str, object]:
    """
    Outcome-blind MDE80 from unconditional stop_dist geometry.
    Method: under 2R target / 1R stop with fair-odds null win rate p=1/3,
      Var(R) = (1/3)*(+2)^2 + (2/3)*(-1)^2 = 2.0 -> SD(R) = sqrt(2) = 1.4142 R.
      RMS(stop_dist) = sqrt(mean(stop_dist_pts^2)).
      SD($) = RMS(stop_dist) * $2/pt * SD(R).
      One-sided MDE80 at alpha=0.025 (C5): z = 1.9600 + 0.8416 = 2.8016.
      One-sided MDE80 at alpha=0.05 (std): z = 1.6449 + 0.8416 = 2.4865.
    """
    n = len(triggers)
    if n == 0:
        return {"n": 0}
    days = len({t["date"] for t in triggers})
    sd_pts = np.array([t["stop_dist_pts"] for t in triggers], dtype=np.float64)
    adr_arr = np.array([t["adr20"] for t in triggers], dtype=np.float64)
    rms_stop = float(np.sqrt(np.mean(sd_pts ** 2)))
    med_adr = float(np.median(adr_arr))
    sd_r = math.sqrt(2.0)
    sd_usd = rms_stop * PPT * sd_r
    z_025 = 1.959964 + 0.841621
    z_05 = 1.644854 + 0.841621
    mde_usd_025 = z_025 * sd_usd / math.sqrt(n)
    mde_usd_05 = z_05 * sd_usd / math.sqrt(n)
    mde_usd_025_day = z_025 * sd_usd / math.sqrt(days)
    return {
        "n": n,
        "active_days": days,
        "rms_stop_pts": round(rms_stop, 2),
        "median_adr20_pts": round(med_adr, 2),
        "sd_r_null": round(sd_r, 4),
        "sd_usd_null": round(sd_usd, 2),
        "mde80_alpha025_usd": round(mde_usd_025, 2),
        "mde80_alpha025_pts": round(mde_usd_025 / PPT, 2),
        "mde80_alpha025_r": round(z_025 * sd_r / math.sqrt(n), 3),
        "mde80_alpha025_adr20": round((mde_usd_025 / PPT) / med_adr, 4),
        "mde80_alpha05_usd": round(mde_usd_05, 2),
        "mde80_alpha025_day_clustered_usd": round(mde_usd_025_day, 2),
    }


def compute_overlap(triggers: List[Dict[str, object]], j33_fires: Dict[str, list]) -> Dict[str, object]:
    """Compute share of triggers within +-5 minutes (300s) of J33 STOP_SWEEP or FAILED_SWEEP_REVERSAL fires."""
    def ts_to_sec_on_date(ts_str: str) -> float:
        hh = int(ts_str[11:13])
        mm = int(ts_str[14:16])
        ss = int(ts_str[17:19])
        return hh * 3600.0 + mm * 60.0 + ss

    by_date_ss: Dict[str, List[float]] = {}
    for ev in j33_fires["stop_sweep"]:
        by_date_ss.setdefault(ev["sessionDate"], []).append(ts_to_sec_on_date(ev["entryTs"]))
    by_date_fsr: Dict[str, List[float]] = {}
    for ev in j33_fires["failed_sweep_reversal"]:
        by_date_fsr.setdefault(ev["sessionDate"], []).append(ts_to_sec_on_date(ev["entryTs"]))

    n = len(triggers)
    hit_ss = 0
    hit_fsr = 0
    hit_either = 0
    for t in triggers:
        d = t["date"]
        t_sec = (18 * 3600.0 + float(t["en_sec"])) % 86400.0
        in_ss = any(abs(t_sec - s) <= 300.0 for s in by_date_ss.get(d, ()))
        in_fsr = any(abs(t_sec - s) <= 300.0 for s in by_date_fsr.get(d, ()))
        if in_ss:
            hit_ss += 1
        if in_fsr:
            hit_fsr += 1
        if in_ss or in_fsr:
            hit_either += 1
    return {
        "n": n,
        "within_5m_stop_sweep": hit_ss,
        "within_5m_stop_sweep_pct": round(100.0 * hit_ss / n, 2) if n else 0.0,
        "within_5m_failed_sweep_reversal": hit_fsr,
        "within_5m_failed_sweep_reversal_pct": round(100.0 * hit_fsr / n, 2) if n else 0.0,
        "within_5m_either": hit_either,
        "within_5m_either_pct": round(100.0 * hit_either / n, 2) if n else 0.0,
        "j33_stop_sweep_total": len(j33_fires["stop_sweep"]),
        "j33_failed_sweep_total": len(j33_fires["failed_sweep_reversal"]),
    }


def summarize_variant(
    sessions: List[Dict[str, object]],
    levels_by_date: Dict[str, Dict[str, float]],
    d3_q_hi: float,
    dur3_q: float,
    start_idx: int = p0.WARMUP_SESSIONS,
    date_filter_min: str | None = None,
) -> Dict[str, object]:
    agg_funnel = Counter()
    triggers: List[Dict[str, object]] = []
    for i in range(start_idx, len(sessions)):
        sess = sessions[i]
        if date_filter_min and sess["date"] < date_filter_min:
            continue
        prior_idx = p0.PriorWindowIndex(sessions[i - p0.WARMUP_SESSIONS : i])
        trigs, fun = p0.detect_session_triggers(
            sess,
            levels_by_date[sess["date"]],
            prior_idx,
            d3_q_hi=d3_q_hi,
            dur3_q=dur3_q,
        )
        agg_funnel.update(fun)
        triggers.extend(trigs)

    sd_pts = np.array([t["stop_dist_pts"] for t in triggers], dtype=np.float64) if triggers else np.array([])
    sd_adr = np.array([t["stop_dist_adr20"] for t in triggers], dtype=np.float64) if triggers else np.array([])
    qs = [10, 25, 50, 75, 90]
    return {
        "d3_q_hi": d3_q_hi,
        "dur3_q": dur3_q,
        "sessions_evaluated": sum(
            1 for i in range(start_idx, len(sessions))
            if not date_filter_min or sessions[i]["date"] >= date_filter_min
        ),
        "funnel": dict(agg_funnel),
        "n": len(triggers),
        "active_days": len({t["date"] for t in triggers}),
        "long": sum(1 for t in triggers if t["side"] == "LONG"),
        "short": sum(1 for t in triggers if t["side"] == "SHORT"),
        "per_level": dict(Counter(t["level"] for t in triggers)),
        "stop_dist_pts_quantiles": (
            {f"p{q}": round(float(np.percentile(sd_pts, q)), 2) for q in qs} if len(sd_pts) else {}
        ),
        "stop_dist_adr20_quantiles": (
            {f"p{q}": round(float(np.percentile(sd_adr, q)), 4) for q in qs} if len(sd_adr) else {}
        ),
        "mde80": compute_mde80(triggers),
        "triggers": triggers,
    }


def main() -> None:
    early_close_dates = set(json.load(open(EARLY_CLOSE_PATH)))
    j33_fires = json.load(open(J33_FIRES_PATH))

    # 1. Explore window: 2023-03-07..2025-05-16
    explore_paths = sorted(glob.glob(os.path.join(EXPLORE_DIR, "*.bars.tsv")))
    explore_paths = [p for p in explore_paths if "2023-03-07" <= os.path.basename(p)[:10] <= "2025-05-16"]
    print(f"Explore bar files found: {len(explore_paths)}", flush=True)
    explore_sessions = load_rth_sessions(explore_paths, early_close_dates, "EXPLORE")

    # 2. 2026-09..11 forward bar files (for 20-session warmup + 2026-10..11 timestamps ONLY)
    fwd_paths = sorted(glob.glob(os.path.join(FORWARD_DIR, "*.bars.tsv")))
    fwd_paths = [p for p in fwd_paths if "2026-09-01" <= os.path.basename(p)[:10] <= "2026-11-23"]
    print(f"2026-09..11 bar files found: {len(fwd_paths)}", flush=True)
    fwd_sessions = load_rth_sessions(fwd_paths, early_close_dates, "FWD_2026")

    all_dates = [s["date"] for s in explore_sessions] + [s["date"] for s in fwd_sessions]
    p0.assert_no_sealed(all_dates, "main_all_dates")

    conn = psycopg2.connect(DB_DSN)
    try:
        levels_by_date, missing_on = p0.load_levels_from_db(all_dates, conn)
    finally:
        conn.close()
    if missing_on:
        print(f"Skipping {len(missing_on)} holiday/early-close dates without ONH/ONL in level_prices: {missing_on}", flush=True)
        missing_set = set(missing_on)
        explore_sessions = [s for s in explore_sessions if s["date"] not in missing_set]
        fwd_sessions = [s for s in fwd_sessions if s["date"] not in missing_set]
    for s in explore_sessions + fwd_sessions:
        lv = levels_by_date[s["date"]]
        assert "ONH" in lv and "ONL" in lv, f"Missing ONH/ONL for {s['date']}"
    print(f"Loaded level_prices for {len(levels_by_date)} dates (ONH/ONL verified on all {len(explore_sessions)} explore + {len(fwd_sessions)} fwd sessions).", flush=True)

    # Check missing non-ONH/ONL levels on explore dates
    missing_counts = Counter()
    for s in explore_sessions[p0.WARMUP_SESSIONS:]:
        lv = levels_by_date[s["date"]]
        for k in p0.PREOPEN_LEVELS:
            if k not in lv:
                missing_counts[k] += 1
    if missing_counts:
        print(f"Non-ONH/ONL missing pre-open level counts in explore: {dict(missing_counts)}", flush=True)

    print("Running Primary (P90 D3 / P25 dur3) on Explore...", flush=True)
    primary = summarize_variant(explore_sessions, levels_by_date, d3_q_hi=0.90, dur3_q=0.25)
    primary["overlap"] = compute_overlap(primary["triggers"], j33_fires)

    print("Running C4 Fallback (P85 D3 / P33 dur3) on Explore...", flush=True)
    c4_fallback = summarize_variant(explore_sessions, levels_by_date, d3_q_hi=0.85, dur3_q=0.33)
    c4_fallback["overlap"] = compute_overlap(c4_fallback["triggers"], j33_fires)

    print("Running 2026-10..11 trigger timestamp extraction (timestamps/percentiles ONLY)...", flush=True)
    fwd_primary = summarize_variant(
        fwd_sessions, levels_by_date, d3_q_hi=0.90, dur3_q=0.25, date_filter_min="2026-10-01"
    )
    fwd_c4 = summarize_variant(
        fwd_sessions, levels_by_date, d3_q_hi=0.85, dur3_q=0.33, date_filter_min="2026-10-01"
    )

    def strip_trigger_fields(trigs: List[Dict[str, object]]) -> List[Dict[str, object]]:
        return [
            {
                "date": t["date"],
                "et_time": t["et_time"],
                "level": t["level"],
                "side": t["side"],
                "d3_pct": round(t["d3_pct"], 1),
                "dur3_pct": round(t["dur3_pct"], 1),
            }
            for t in trigs[-12:]
        ]

    # Remove per-trigger list from primary/c4 before saving JSON
    primary_out = {k: v for k, v in primary.items() if k != "triggers"}
    c4_out = {k: v for k, v in c4_fallback.items() if k != "triggers"}

    summary = {
        "explore_window": f"{explore_sessions[p0.WARMUP_SESSIONS]['date']}..{explore_sessions[-1]['date']}",
        "warmup_sessions": p0.WARMUP_SESSIONS,
        "explore_sessions_total": len(explore_sessions),
        "explore_sessions_eval": len(explore_sessions) - p0.WARMUP_SESSIONS,
        "missing_preopen_levels": dict(missing_counts),
        "primary_p90_p25": primary_out,
        "c4_fallback_p85_p33": c4_out,
        "recent_2026_10_11_primary_total": fwd_primary["n"],
        "recent_2026_10_11_primary_last12": strip_trigger_fields(fwd_primary["triggers"]),
        "recent_2026_10_11_c4_total": fwd_c4["n"],
        "recent_2026_10_11_c4_last12": strip_trigger_fields(fwd_c4["triggers"]),
    }

    with open(OUT_JSON, "w") as fh:
        json.dump(summary, fh, indent=2)
    print(f"Saved Phase 0 summary to {OUT_JSON}", flush=True)
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
