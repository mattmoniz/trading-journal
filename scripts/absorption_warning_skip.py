"""
docs/ABSORPTION_WARNING_LONG_FADE_SKIP_PREREG_20261124.md: does a downside delta-absorption warning mark long level fades to skip?
Run AFTER scripts/absorption_warning_export.mjs (which logs both looks before reading outcomes).
Detector and session loading reused from delta_absorption_p0 / delta_absorption_variant_search (hr-022).
"""
import glob, json, math, os, sys
from collections import defaultdict
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import delta_absorption_p0 as p0
import delta_absorption_p1 as p1
import delta_absorption_variant_search as vs
import run_phase0 as r0

OUT = p1.OUT_DIR
WIN = 1800.0
Q, DQ = 0.85, 0.33


def fired_sec(s):
    hh, mm, ss = int(s[11:13]), int(s[14:16]), int(s[17:19])
    return (hh * 3600 + mm * 60 + ss - 64800) % 86400


def warnings(paths, label):
    sessions, levels = vs.load(paths, label)
    cands = vs.candidates(sessions, levels, Q, DQ)
    w = {}
    for i, c in cands.items():
        w[sessions[i]["date"]] = [(float(sessions[i]["en"][t["m"]]), t["side"], t["level"]) for t in c]
    return w   # dates present = sessions with a warmed-up detector


def flag(rows, w):
    out, dropped = [], 0
    for r in rows:
        if r["d"] not in w:
            dropped += 1; continue
        f = fired_sec(r["fired"])
        lvl = r["setup_type"].split("_FADE_")[0]
        hit = lambda side, same=False: any(side == s and e <= f < e + WIN and (not same or L == lvl) for e, s, L in w[r["d"]])
        out.append({**r, "warned": hit("LONG"), "mirror": hit("SHORT"), "same_level": hit("LONG", True)})
    return out, dropped


def compare(rows, key, rng):
    W = [r for r in rows if r[key]]; U = [r for r in rows if not r[key]]
    if not W or not U:
        return {"n_warned": len(W), "n_unwarned": len(U)}
    by = defaultdict(list)
    for r in rows: by[r["d"]].append(r)
    days = list(by); vals = []
    for _ in range(p1.B):
        pick = rng.integers(0, len(days), len(days))
        smp = [x for i in pick for x in by[days[i]]]
        a = [x["pnl"] for x in smp if x[key]]; b = [x["pnl"] for x in smp if not x[key]]
        if a and b: vals.append(np.mean(a) - np.mean(b))
    vals = np.array(vals)
    mw, mu = float(np.mean([r["pnl"] for r in W])), float(np.mean([r["pnl"] for r in U]))
    sd_w, sd_u = np.std([r["pnl"] for r in W], ddof=1) if len(W) > 1 else 0, np.std([r["pnl"] for r in U], ddof=1)
    mde = 2.4865 * math.sqrt(sd_w ** 2 / len(W) + sd_u ** 2 / len(U))
    return {"n_warned": len(W), "warned_days": len({r["d"] for r in W}), "n_unwarned": len(U),
            "warned_mean": round(mw, 2), "unwarned_mean": round(mu, 2), "diff": round(mw - mu, 2),
            "diff_ci95": [round(float(np.percentile(vals, 2.5)), 2), round(float(np.percentile(vals, 97.5)), 2)],
            "p_one_sided": round(float(np.mean(vals >= 0)), 4), "mde80_diff_naive": round(mde, 2),
            "skip_value_per_book_trade": round(-sum(r["pnl"] for r in W) / len(rows), 2)}


def main():
    data = json.load(open(os.path.join(OUT, "absorption_warning_rows.json")))
    ex_paths = [p for p in sorted(glob.glob(os.path.join(r0.EXPLORE_DIR, "*.bars.tsv"))) if "2023-03-07" <= os.path.basename(p)[:10] <= "2025-05-16"]
    fw_paths = [p for p in sorted(glob.glob(os.path.join(r0.FORWARD_DIR, "*.bars.tsv"))) if "2026-06-15" <= os.path.basename(p)[:10] <= "2026-11-13"]
    res = {"looks": data["looks"]}
    for name, paths, rows in (("explore", ex_paths, data["explore"]), ("forward", fw_paths, data["forward"])):
        w = warnings(paths, name.upper())
        fl, dropped = flag(rows, w)
        rng = np.random.default_rng(p1.SEED)
        r = {"rows_in": len(rows), "rows_no_detector_session": dropped, "rows": len(fl),
             "book_mean": round(float(np.mean([x["pnl"] for x in fl])), 2),
             "PRIMARY": compare(fl, "warned", rng), "mirror_placebo": compare(fl, "mirror", rng),
             "same_level_only": compare(fl, "same_level", rng)}
        if name == "forward":
            for lab, sub in (("ACTIVE", [x for x in fl if x["origin_status"] == "ACTIVE"]), ("SHADOW", [x for x in fl if x["origin_status"] == "SHADOW"]),
                             ("before_2026-10-11", [x for x in fl if x["d"] < "2026-10-11"]), ("from_2026-10-13", [x for x in fl if x["d"] >= "2026-10-13"])):
                W = [x["pnl"] for x in sub if x["warned"]]; U = [x["pnl"] for x in sub if not x["warned"]]
                r[lab] = {"n_warned": len(W), "warned_mean": round(float(np.mean(W)), 2) if W else None, "unwarned_mean": round(float(np.mean(U)), 2) if U else None}
        res[name] = r
        json.dump(fl, open(os.path.join(OUT, f"absorption_warning_flagged_{name}.json"), "w"))
    P, E = res["forward"]["PRIMARY"], res["explore"]["PRIMARY"]
    res["PASS"] = bool(P.get("warned_mean", 0) < 0 and P.get("diff", 0) < 0 and P.get("p_one_sided", 1) < 0.05 and E.get("diff", 0) < 0)
    json.dump(res, open(os.path.join(OUT, "absorption_warning_result.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
