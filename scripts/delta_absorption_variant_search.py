"""
Variant search + one forward confirmation, docs/DELTA_ABSORPTION_VARIANT_SEARCH_PREREG_20261124.md.
  LOOK_ID=<id> python delta_absorption_variant_search.py search     (Stage A, explore, 192 cells, leads only)
  LOOK_ID=<id> python delta_absorption_variant_search.py confirm    (Stage B, forward, the winner from Stage A's JSON only)
Reuses the audited detector (delta_absorption_p0) and exits (delta_absorption_p1); nothing re-implemented (hr-022).
"""
import glob, json, math, os, sys
from collections import defaultdict
import numpy as np
import psycopg2

sys.path.insert(0, os.path.dirname(__file__))
import delta_absorption_p0 as p0
import delta_absorption_p1 as p1
import run_phase0 as r0

OUT = p1.OUT_DIR
QS, DQS, TMS, SIDES = (0.80, 0.85, 0.90, 0.95), (0.25, 0.33, 0.50, 1.00), (1.0, 1.5, 2.0, 3.0), ("BOTH", "SHORT", "LONG")
FWD_DIR = r0.FORWARD_DIR


def load(paths, label):
    early = set(json.load(open(r0.EARLY_CLOSE_PATH)))
    sess = r0.load_rth_sessions(paths, early, label)
    conn = psycopg2.connect(r0.DB_DSN)
    try:
        lv, missing = p0.load_levels_from_db([s["date"] for s in sess], conn)
    finally:
        conn.close()
    sess = [s for s in sess if s["date"] not in set(missing)]
    p0.assert_no_sealed([s["date"] for s in sess], label)
    return sess, lv


def candidates(sessions, levels, q, dq):
    """Per session index: detector output with its own cooldown disabled (entries get cooldown in take())."""
    out = {}
    for i in range(p0.WARMUP_SESSIONS, len(sessions)):
        s = sessions[i]; prior = p0.PriorWindowIndex(sessions[i - p0.WARMUP_SESSIONS:i])
        orig = p0.COOLDOWN_SEC; p0.COOLDOWN_SEC = 0.0
        try:
            c, _ = p0.detect_session_triggers(s, levels[s["date"]], prior, d3_q_hi=q, dur3_q=dq)
        finally:
            p0.COOLDOWN_SEC = orig
        out[i] = c
    return out


def run_cell(sessions, cands, tm, side):
    trades = []
    for i, c in cands.items():
        if side != "BOTH":
            c = [t for t in c if t["side"] == side]
        trades += p1.take(c, sessions[i], lambda t: (t["level"], t["side"]), tm)
    return trades


def stats(trades):
    n = len(trades)
    if not n:
        return {"n": 0}
    pn = np.array([t["pnl"] for t in trades])
    A = [t["pnl"] for t in trades if t["date"] <= p1.HALF_A_END]; Bh = [t["pnl"] for t in trades if t["date"] >= p1.HALF_B_START]
    byd = defaultdict(float)
    for t in trades: byd[t["date"]] += t["pnl"]
    top5 = sum(sorted(byd.values(), reverse=True)[:5])
    return {"n": n, "days": len(byd), "net": round(float(pn.mean()), 2), "median": round(float(np.median(pn)), 2),
            "wr": round(float((pn > 0).mean()), 3), "halfA": round(float(np.mean(A)), 2) if A else None,
            "halfB": round(float(np.mean(Bh)), 2) if Bh else None,
            "breakout": round(float(np.mean([t["breakout_pnl"] for t in trades])), 2),
            "top5_days_share_of_total": round(top5 / pn.sum(), 2) if pn.sum() > 0 else None}


def search():
    assert os.environ.get("LOOK_ID"), "log the look first (hr-023)"
    paths = [p for p in sorted(glob.glob(os.path.join(r0.EXPLORE_DIR, "*.bars.tsv"))) if "2023-03-07" <= os.path.basename(p)[:10] <= "2025-05-16"]
    sessions, levels = load(paths, "EXPLORE")
    cells = []
    for q in QS:
        for dq in DQS:
            cands = candidates(sessions, levels, q, dq)
            for tm in TMS:
                for side in SIDES:
                    st = stats(run_cell(sessions, cands, tm, side))
                    cells.append({"q": q, "dq": dq, "tm": tm, "side": side, **st})
            print(f"done q={q} dq={dq}", flush=True)
    ok = [c for c in cells if c["n"] >= 60 and c["days"] >= 30 and (c["halfA"] or -1) > 0 and (c["halfB"] or -1) > 0]
    win = max(ok, key=lambda c: c["net"]) if ok else None
    res = {"look_id": int(os.environ["LOOK_ID"]), "cells": cells, "n_qualifying": len(ok), "winner": win,
           "share_cells_positive": round(sum(c["n"] > 0 and c["net"] > 0 for c in cells) / len(cells), 3)}
    json.dump(res, open(os.path.join(OUT, "variant_search_explore.json"), "w"), indent=1)
    top = sorted([c for c in cells if c["n"] >= 60], key=lambda c: -c["net"])[:12]
    print(json.dumps({k: v for k, v in res.items() if k != "cells"}, indent=1))
    print("TOP 12 cells with N>=60:")
    for c in top: print(c)


def confirm():
    assert os.environ.get("LOOK_ID"), "log the look first (hr-023)"
    win = json.load(open(os.path.join(OUT, "variant_search_explore.json")))["winner"]
    assert win, "Stage A selected no cell: no forward read (prereg)"
    paths = [p for p in sorted(glob.glob(os.path.join(FWD_DIR, "*.bars.tsv"))) if "2026-06-15" <= os.path.basename(p)[:10] <= "2026-11-13"]
    sessions, levels = load(paths, "FORWARD")
    trades = run_cell(sessions, candidates(sessions, levels, win["q"], win["dq"]), win["tm"], win["side"])
    st = stats(trades)
    rng = np.random.default_rng(p1.SEED)
    res = {"look_id": int(os.environ["LOOK_ID"]), "cell": {k: win[k] for k in ("q", "dq", "tm", "side")}, "explore": win, "forward": st}
    if trades:
        bt = p1.boot_days(trades, p1.mean_pnl, rng)
        sd = np.array([t["stop_dist_pts"] for t in trades])
        res["forward"]["p_one_sided"] = round(float(np.mean(bt <= 0)), 4)
        res["forward"]["ci95"] = [round(float(np.percentile(bt, 2.5)), 2), round(float(np.percentile(bt, 97.5)), 2)]
        res["forward"]["mde80_usd_alpha05"] = round(2.4865 * math.sqrt(float(np.mean(sd ** 2))) * 2 * math.sqrt(win["tm"]) / math.sqrt(len(trades)), 2)
        res["PASS"] = bool(st["net"] > 0 and res["forward"]["p_one_sided"] < 0.05 and st["net"] > st["breakout"])
    else:
        res["PASS"] = False
    json.dump(res, open(os.path.join(OUT, "variant_search_forward.json"), "w"), indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x))
    print(json.dumps(res, indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x)))


if __name__ == "__main__":
    {"search": search, "confirm": confirm}[sys.argv[1]]()
