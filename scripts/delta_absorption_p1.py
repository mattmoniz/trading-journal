"""
Phase 1 (ONE counted test, tests=1) of docs/DELTA_ABSORPTION_SWEEP_REVERSAL_PREREG_20261124.md.
Variant: C4 FALLBACK (P85 delta / P33 pace), chosen outcome-blind from the Phase 0 report (look 489); user go 2026-11-24.
Detector = the audited Phase 0 function scripts/delta_absorption_p0.py#detect_session_triggers (hr-022), called with
its per-trigger cooldown disabled so that the cooldown and max-1-open are applied to ENTRIES here (prereg section 1).

PASS RULE (frozen in this header BEFORE any outcome is computed; prereg sections 2 + C5):
  P1  day-block bootstrap (B 10,000, seed 20261124) 2.5th percentile of net $/trade > 0  (alpha 0.025 one-sided)
  P2  chronological halves A 2023-03-07..2024-04-12 and B 2024-04-15..2025-05-16: net $/trade > 0 in BOTH
  P3  Placebo 1 (cv-029): the same entries traded WITH the pierce (breakout), same stop distance, 2R target:
      paired fade-minus-breakout $/trade > 0 (point estimate; day-block CI reported)
  P4  Placebo 2: the same D3 + stall + pace + delta-flip pattern with its 3-bar range more than 0.05 x ADR20 from every
      level (same stop / target / cap / cooldown / max-1-open): at-level minus mid-range $/trade > 0 (point; CI reported)
  PASS = P1 and P2 and P3 and P4. Anything else = FAIL. FAIL with MDE80 <= 0.015 ADR20 = powered null #1 (co-025);
  otherwise PARKED (thin). No post-hoc parameter change.
Reported, not gating: [C6] result without triggers within +-5 min of a J33 STOP_SWEEP / FAILED_SWEEP_REVERSAL fire,
win rate, mean R, long / short, per level (descriptive), MDE80 on the taken trades.
Exits: entry market at Open[m+1]; stop = entry +/- stop_dist (structural, floored at 1.25 x EMA10(TR)[m], skip if > 0.12 ADR20);
target 2 x stop_dist; stop wins a same-bar tie; a gap through the stop fills at the bar open + 1 tick adverse; a gap through the
target fills at the open (flushStudyLib realistic() semantics); hard flat at the close of the last bar ending <= 15:55 ET
(early-close days: close - 5 min). $2/pt, $2.00 round trip (server/config/instruments.js). Sealed window never read.
"""
from __future__ import annotations
import glob, json, math, os, sys
from collections import Counter, defaultdict
import numpy as np
import psycopg2

sys.path.insert(0, os.path.dirname(__file__))
import delta_absorption_p0 as p0
import run_phase0 as r0

ROOT = "/home/mmoniz/trading-journal"
OUT_DIR = os.path.join(ROOT, "scratch", "delta_absorption_20261124")
J33 = os.path.join(OUT_DIR, "j33_sweep_fires_explore.json")
Q_HI, Q_DUR = 0.85, 0.33
PPT, COMM, TICK = 2.0, 2.0, 0.25
B, SEED = 10000, 20261124
HALF_A_END, HALF_B_START = "2024-04-12", "2024-04-15"
LEVEL_ORDER = {n: i for i, n in enumerate(p0.ALL_LEVELS)}


def flat_sec(sess):
    return float(sess["close_sec"]) - 300.0


def sim(sess, m, short, stop_dist, tmult=2.0):
    """Walk bars m+1.. ; returns (pnl $, exit_idx, R)."""
    o, h, l, c, en = sess["o"], sess["h"], sess["l"], sess["c"], sess["en"]
    n = len(o); entry = float(o[m + 1]); fs = flat_sec(sess)
    stop = entry + stop_dist if short else entry - stop_dist
    tgt = entry - tmult * stop_dist if short else entry + tmult * stop_dist
    ex, ei = None, None
    last = m + 1
    for i in range(m + 1, n):
        if i > m + 1 and en[i] > fs:
            break
        last = i
        if short:
            if h[i] >= stop:
                ex = max(stop, o[i]) + (TICK if o[i] > stop else 0.0); ei = i; break
            if l[i] <= tgt:
                ex = min(tgt, o[i]); ei = i; break
        else:
            if l[i] <= stop:
                ex = min(stop, o[i]) - (TICK if o[i] < stop else 0.0); ei = i; break
            if h[i] >= tgt:
                ex = max(tgt, o[i]); ei = i; break
    if ex is None:
        ex, ei = float(c[last]), last
    pts = (entry - ex) if short else (ex - entry)
    return pts * PPT - COMM, ei, pts / stop_dist


def take(cands, sess, side_key, tmult=2.0):
    """Apply max-1-open and 30-min cooldown per key on ENTRIES, chronological. cands carry k, m, stop_dist, short."""
    cands = sorted(cands, key=lambda t: (t["m"], t["k"], LEVEL_ORDER.get(t.get("level"), 99), t["side"]))
    out, busy_until, last = [], -1, {}
    for t in cands:
        if t["m"] + 1 <= busy_until:
            continue
        key = side_key(t)
        tm = float(sess["en"][t["m"]])
        if key in last and tm - last[key] < p0.COOLDOWN_SEC:
            continue
        short = t["side"] == "SHORT"
        pnl, ei, r = sim(sess, t["m"], short, t["stop_dist_pts"], tmult)
        bpnl, _, _ = sim(sess, t["m"], not short, t["stop_dist_pts"], tmult)  # Placebo 1: same entry WITH the pierce
        last[key] = tm; busy_until = ei
        out.append({**t, "pnl": pnl, "r": r, "breakout_pnl": bpnl})
    return out


def midrange_cands(sess, levels, prior):
    """Placebo 2: D3 + stall + pace + delta flip, 3-bar range > 0.05 ADR20 from every level (no pierce / snap-inside)."""
    o, h, l, c, en, st = sess["o"], sess["h"], sess["l"], sess["c"], sess["en"], sess["st"]
    ask, bid, etr, d3, dur3 = sess["ask"], sess["bid"], sess["ema10_tr"], sess["d3"], sess["dur3"]
    n = sess["n"]; adr = prior.adr20; tend = min(p0.TRIG_END_SEC, float(sess["close_sec"]) - 1200.0)
    ibh, ibl = p0.compute_ib_levels(sess)
    out = []
    for k in range(2, n - 1):
        if en[k] < p0.TRIG_START_SEC or en[k] > tend:
            continue
        th = prior.thresholds_at(float(en[k]), d3_q_hi=Q_HI, dur3_q=Q_DUR)
        if th is None:
            continue
        hi, lo, pdur = th[0], th[1], th[2]
        lv = [v for kname, v in levels.items() if kname in p0.PREOPEN_LEVELS]
        if st[k - 2] >= p0.IB_END_SEC and ibh is not None:
            lv += [ibh, ibl]
        h3, l3 = float(h[k - 2:k + 1].max()), float(l[k - 2:k + 1].min())
        dist = min((0.0 if l3 <= L <= h3 else min(abs(L - h3), abs(L - l3))) for L in lv)
        if dist <= 0.05 * adr:
            continue
        for side in ("SHORT", "LONG"):
            if side == "SHORT" and not d3[k] >= hi: continue
            if side == "LONG" and not d3[k] <= lo: continue
            prog = (c[k] - o[k - 2]) if side == "SHORT" else (o[k - 2] - c[k])
            if not prog <= 0.25 * etr[k] or not dur3[k] <= pdur: continue
            m = None
            for mc in (k, k + 1):
                if mc + 1 >= n or en[mc] < p0.TRIG_START_SEC or en[mc] > tend: continue
                if (side == "SHORT" and ask[mc] < bid[mc]) or (side == "LONG" and ask[mc] > bid[mc]): m = mc; break
            if m is None: continue
            entry = float(o[m + 1])
            if side == "SHORT": raw = float(h[k - 2:m + 1].max()) + 0.5 * etr[m] - entry
            else: raw = entry - (float(l[k - 2:m + 1].min()) - 0.5 * etr[m])
            sd = max(raw, 1.25 * float(etr[m]))
            if sd > 0.12 * adr: continue
            out.append({"date": sess["date"], "k": k, "m": m, "side": side, "level": None, "stop_dist_pts": sd,
                        "en_sec": float(en[m])})
    return out


def boot_days(rows, stat, rng):
    by = defaultdict(list)
    for r in rows: by[r["date"]].append(r)
    days = list(by); vals = []
    for _ in range(B):
        pick = rng.integers(0, len(days), len(days))
        sample = [x for i in pick for x in by[days[i]]]
        vals.append(stat(sample))
    return np.array(vals)


def mean_pnl(rows, f="pnl"):
    return sum(r[f] for r in rows) / len(rows) if rows else float("nan")


def main():
    look_id = os.environ.get("LOOK_ID")
    assert look_id, "log the look first (scripts/log_look_delta_absorption_p1.mjs) and pass LOOK_ID (hr-023)"
    early = set(json.load(open(r0.EARLY_CLOSE_PATH)))
    paths = [p for p in sorted(glob.glob(os.path.join(r0.EXPLORE_DIR, "*.bars.tsv"))) if "2023-03-07" <= os.path.basename(p)[:10] <= "2025-05-16"]
    sessions = r0.load_rth_sessions(paths, early, "EXPLORE")
    conn = psycopg2.connect(r0.DB_DSN)
    try:
        levels, missing = p0.load_levels_from_db([s["date"] for s in sessions], conn)
    finally:
        conn.close()
    sessions = [s for s in sessions if s["date"] not in set(missing)]
    p0.assert_no_sealed([s["date"] for s in sessions], "p1")
    p0.COOLDOWN_SEC_ORIG = p0.COOLDOWN_SEC
    trades, mids, raw_n = [], [], 0
    for i in range(p0.WARMUP_SESSIONS, len(sessions)):
        s = sessions[i]; prior = p0.PriorWindowIndex(sessions[i - p0.WARMUP_SESSIONS:i])
        p0.COOLDOWN_SEC = 0.0   # disable the detector's per-trigger cooldown; applied to entries in take()
        cands, _ = p0.detect_session_triggers(s, levels[s["date"]], prior, d3_q_hi=Q_HI, dur3_q=Q_DUR)
        p0.COOLDOWN_SEC = p0.COOLDOWN_SEC_ORIG
        raw_n += len(cands)
        trades += take(cands, s, lambda t: (t["level"], t["side"]))
        mids += take(midrange_cands(s, levels[s["date"]], prior), s, lambda t: t["side"])
    rng = np.random.default_rng(SEED)
    n = len(trades); days = len({t["date"] for t in trades})
    mean = mean_pnl(trades); bt = boot_days(trades, mean_pnl, rng)
    lo25, hi975 = float(np.percentile(bt, 2.5)), float(np.percentile(bt, 97.5))
    p_one = float(np.mean(bt <= 0))
    A = [t for t in trades if t["date"] <= HALF_A_END]; Bh = [t for t in trades if t["date"] >= HALF_B_START]
    diff = lambda rows: sum(r["pnl"] - r["breakout_pnl"] for r in rows) / len(rows)
    bdiff = boot_days(trades, diff, rng)
    mid_mean = mean_pnl(mids)
    bm = boot_days(trades, mean_pnl, rng) - boot_days(mids, mean_pnl, rng)
    j33 = json.load(open(J33))
    def secs(ts): return int(ts[11:13]) * 3600 + int(ts[14:16]) * 60 + int(ts[17:19])
    fires = defaultdict(list)
    for key in ("stop_sweep", "failed_sweep_reversal"):
        for ev in j33[key]: fires[ev["sessionDate"]].append(secs(ev["entryTs"]))
    nonco = [t for t in trades if not any(abs((18 * 3600 + t["en_sec"]) % 86400 - f) <= 300 for f in fires.get(t["date"], ()))]
    sd = np.array([t["stop_dist_pts"] for t in trades]); adr_med = float(np.median([t["adr20"] for t in trades]))
    mde = 2.8016 * math.sqrt(float(np.mean(sd ** 2))) * PPT * math.sqrt(2) / math.sqrt(n)
    P1 = lo25 > 0; P2 = mean_pnl(A) > 0 and mean_pnl(Bh) > 0; P3 = diff(trades) > 0; P4 = mean - mid_mean > 0
    res = {
        "look_id": int(look_id), "variant": "C4 fallback P85/P33", "raw_candidates": raw_n,
        "n": n, "active_days": days, "long": sum(t["side"] == "LONG" for t in trades), "short": sum(t["side"] == "SHORT" for t in trades),
        "net_per_trade": round(mean, 2), "ci95_day_block": [round(lo25, 2), round(hi975, 2)], "p_one_sided": round(p_one, 4),
        "win_rate": round(sum(t["pnl"] > 0 for t in trades) / n, 3), "mean_R": round(float(np.mean([t["r"] for t in trades])), 3),
        "total_net": round(sum(t["pnl"] for t in trades), 2),
        "half_A": {"n": len(A), "net_per_trade": round(mean_pnl(A), 2)}, "half_B": {"n": len(Bh), "net_per_trade": round(mean_pnl(Bh), 2)},
        "placebo1_breakout_per_trade": round(mean_pnl(trades, "breakout_pnl"), 2), "fade_minus_breakout": round(diff(trades), 2),
        "fade_minus_breakout_ci95": [round(float(np.percentile(bdiff, 2.5)), 2), round(float(np.percentile(bdiff, 97.5)), 2)],
        "placebo2_midrange": {"n": len(mids), "days": len({t["date"] for t in mids}), "net_per_trade": round(mid_mean, 2)},
        "at_level_minus_midrange": round(mean - mid_mean, 2),
        "at_level_minus_midrange_ci95": [round(float(np.percentile(bm, 2.5)), 2), round(float(np.percentile(bm, 97.5)), 2)],
        "c6_without_coincident": {"n": len(nonco), "net_per_trade": round(mean_pnl(nonco), 2)},
        "mde80_usd": round(mde, 2), "mde80_adr20": round(mde / PPT / adr_med, 4),
        "by_side": {sd_: {"n": len(x), "net": round(mean_pnl(x), 2)} for sd_ in ("LONG", "SHORT") for x in [[t for t in trades if t["side"] == sd_]]},
        "by_level": {lv: {"n": len(x), "net": round(mean_pnl(x), 2)} for lv in p0.ALL_LEVELS for x in [[t for t in trades if t["level"] == lv]] if x},
        "gates": {"P1_ci_lower_gt0": P1, "P2_both_halves": P2, "P3_beats_breakout": P3, "P4_beats_midrange": P4},
        "verdict": "PASS" if (P1 and P2 and P3 and P4) else ("FAIL_POWERED_NULL" if mde / PPT / adr_med <= 0.015 else "FAIL_PARKED_THIN"),
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    json.dump(res, open(os.path.join(OUT_DIR, "phase1_result.json"), "w"), indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x))
    json.dump([{k: v for k, v in t.items()} for t in trades], open(os.path.join(OUT_DIR, "phase1_trades.json"), "w"), default=lambda x: x.item() if hasattr(x, "item") else str(x))
    print(json.dumps(res, indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x)))


if __name__ == "__main__":
    main()
