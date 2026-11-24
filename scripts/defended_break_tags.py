"""Defended-break CONTEXT TAG for Globex setup fires (register row 150, docs/DEFENDED_BREAK_CONTEXT_TAG_PREREG_20261124.md).
For each fire (id, fired_at, direction) read from a JSON file, compute from 1-minute bars (price_bars_primary, bars closed by the fire: ts <= floor(fired_at) - 1 min, cv-118)
whether a prior-day high / low broke during the current Globex session within the 45 minutes before the fire, and whether it had been defended first.
Level logic = crowded_level_breakout.Level / atr15 (the same code as looks 498 / 499, hr-022). Reads NO outcome. Prints one JSON object per fire.
Usage: scratch/.venv/bin/python scripts/defended_break_tags.py <fires.json>"""
import os, sys, json, datetime
import numpy as np, psycopg2
sys.path.insert(0, os.path.dirname(__file__))
import crowded_level_breakout as CL
DSN = "host=localhost port=5432 dbname=trading_journal user=gemini_readonly password=gemini_ro_2026"
WINDOW_MIN = 45


def sec18(ts, trade_date):
    """seconds since 18:00 ET of the day before trade_date"""
    d0 = datetime.datetime.combine(datetime.date.fromisoformat(trade_date) - datetime.timedelta(days=1), datetime.time(18, 0))
    return int((ts - d0).total_seconds())


def prior_rth(cur, trade_date):
    """prior session's RTH high / low from the RTH bars themselves (cv-016: pick the date from RTH bars)"""
    cur.execute("""SELECT ts::date d, max(high)::float, min(low)::float FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s::date - 7 AND ts < %s::date
                   AND ts::time >= '09:30' AND ts::time < '16:00' GROUP BY 1 HAVING count(*) >= 300 ORDER BY 1 DESC LIMIT 1""", (trade_date, trade_date))
    r = cur.fetchone(); return (r[1], r[2]) if r else None


def tag(cur, f):
    td = f['trade_date']; fired = datetime.datetime.fromisoformat(f['fired_at'][:19]); cut = fired.replace(second=0, microsecond=0) - datetime.timedelta(minutes=1)
    start = datetime.datetime.combine(datetime.date.fromisoformat(td) - datetime.timedelta(days=1), datetime.time(18, 0))
    out = dict(id=f['id'], status='OK', relation='NONE', break_level=None, break_dir=None, break_age_min=None, defended_count=None)
    pr = prior_rth(cur, td)
    if pr is None: out['status'] = 'NO_PRIOR_RTH'; return out
    cur.execute("SELECT ts, open::float, high::float, low::float, close::float FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s AND ts <= %s ORDER BY ts", (start, cut))
    rows = cur.fetchall()
    if len(rows) < 20: out['status'] = 'FEW_BARS'; return out
    h = np.array([r[2] for r in rows]); l = np.array([r[3] for r in rows]); c = np.array([r[4] for r in rows]); atr = CL.atr15(h, l, c)
    lv = {'PD_HIGH': CL.Level('PD_HIGH', pr[0]), 'PD_LOW': CL.Level('PD_LOW', pr[1])}; last = None
    for i, r in enumerate(rows):
        for nm in ('PD_HIGH', 'PD_LOW'):
            cnt_before = lv[nm].count; s = lv[nm].step(h[i], l[i], c[i], atr[i])
            if s: last = (nm, s, cnt_before, r[0] + datetime.timedelta(minutes=1))   # breach known at the bar's close
    if last is None: return out
    nm, s, cnt, at = last; age = (fired - at).total_seconds() / 60.0
    out.update(break_level=nm, break_dir=int(s), break_age_min=round(age, 1), defended_count=int(cnt))
    if age <= WINDOW_MIN:
        same = (s == f['direction'])
        out['relation'] = ('WITH' if same else 'AGAINST') if cnt >= 1 else ('FRESH_WITH' if same else 'FRESH_AGAINST')
    return out


def main():
    fires = json.load(open(sys.argv[1])); conn = psycopg2.connect(DSN); res = []
    try:
        cur = conn.cursor()
        for f in fires: res.append(tag(cur, f))
    finally:
        conn.close()
    print(json.dumps(res))


if __name__ == '__main__':
    main()
