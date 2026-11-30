"""Globex high / low validation for D-GLX (Opus critique S12). OUTCOME-BLIND.
Per session date d: the tick-store Globex high / low (minute bars 18:00-09:29 ET, sec < 55800) vs price_bars_primary over
the same clock window (ts >= d-1 18:00 and < d 09:30; both bounds, cv-009), plus the DB contract. A session is flagged
when the two disagree by more than 2 points on either side, or the contracts differ (the June-roll mismatch class found
by audit_value_area.py). Also lists holiday-adjacent sessions (event_calendar HOLIDAY_SHORT / EARLY_CLOSE on d or on
the prior trade date). Output: scratch/msm/dir/globex_exclusions.csv (date, reason)
Usage: scratch/.venv/bin/python scripts/msm/audit_globex_hl.py [--to 2026-06-14]"""
import argparse
import datetime
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'ml_meta_labeling'))
import store  # noqa: E402
from db import get_connection  # noqa: E402

TOL = 2.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--to', default='2026-06-14')
    a = ap.parse_args()
    mn = pd.read_parquet(os.path.join(store.ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'h', 'l', 'code'])
    mn = mn[(mn.date <= a.to) & (mn.sec < store.RTH_OPEN_S)]
    t = mn.groupby('date').agg(h_t=('h', 'max'), l_t=('l', 'min'), code_t=('code', 'first'))
    dates = list(t.index)
    c = get_connection()
    cur = c.cursor()
    cur.execute("""SELECT (ts + interval '6 hours')::date::text AS d, max(high)::float, min(low)::float, max(contract), min(contract)
                   FROM price_bars_primary
                   WHERE contract LIKE 'NQ%%' AND ts >= %s AND ts < %s AND (ts::time >= '18:00' OR ts::time < '09:30')
                   GROUP BY 1""", (f'{min(dates)} 00:00', f'{a.to} 09:30'))
    db = pd.DataFrame(cur.fetchall(), columns=['date', 'h_db', 'l_db', 'code_db_max', 'code_db_min']).set_index('date')
    cur.execute("SELECT event_date::text, event_type FROM event_calendar WHERE event_type IN ('HOLIDAY_SHORT', 'EARLY_CLOSE')")
    hol = {r[0] for r in cur.fetchall()}
    c.close()
    df = t.join(db, how='left')
    short = lambda s: (s[:3] + s[-1]) if isinstance(s, str) else s   # NQM3 / NQM23 -> NQM3 (root + month + last year digit)
    df['code_mismatch'] = [isinstance(x, str) and isinstance(y, str) and (short(x) != short(y) or short(x) != short(z))
                           for x, y, z in zip(df.code_t, df.code_db_max, df.code_db_min)]
    df['hl_bad'] = (df.h_t - df.h_db).abs().gt(TOL) | (df.l_t - df.l_db).abs().gt(TOL)
    rows = []
    for i, d in enumerate(dates):
        r = df.loc[d]
        prev = dates[i - 1] if i else None
        if d in hol or (prev in hol):
            rows.append((d, 'holiday_adjacent'))
        if pd.isna(r.h_db):
            rows.append((d, 'no_db_bars'))
        elif r.hl_bad:
            rows.append((d, f'hl_diff h {r.h_t - r.h_db:+.2f} l {r.l_t - r.l_db:+.2f}'))
        if r.code_mismatch:
            rows.append((d, f'contract tick {r.code_t} db {r.code_db_min}/{r.code_db_max}'))
    out = pd.DataFrame(rows, columns=['date', 'reason'])
    p = os.path.join(store.ROOT, 'scratch', 'msm', 'dir', 'globex_exclusions.csv')
    out.to_csv(p, index=False)
    print(f'{len(dates)} sessions; flagged {out.date.nunique()} ->', p)
    print(out.assign(kind=out.reason.str.split().str[0]).groupby('kind').size().to_dict())
    print(out.head(25).to_string(index=False))


if __name__ == '__main__':
    main()
