#!/usr/bin/env python3
"""Edge machine build item 4: layer C book alarm, REPORT-ONLY (docs/EDGE_MACHINE_BOOK_ALARM_PREREG_20261218.md).
Pooled live Sim1 NQ book day sums -> replay.alarm (evidence.cusum_vs_zero, the replay's delta / h1 / h2 / SD warm-up) -> one word.
Prints only the word, S and counts (blind seats' results stay inside the job). Writes reports/edge_machine/book_alarm_latest.json + live_attestations
'edge_machine_book_alarm'. Cuts nothing.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/book_alarm.py [--dry]"""
import datetime, json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import replay as RP  # noqa: E402
START = '2026-12-03'; OUTF = os.path.join(REPO, 'reports', 'edge_machine', 'book_alarm_latest.json')
TYPES_SQL = ("(setup_type LIKE 'NOISE\\_BAND\\_%%' OR setup_type LIKE 'STRONG\\_OPEN\\_%%' OR setup_type IN ('VOL_CONTROL_CLOSE_LONG','VOL_CONTROL_CLOSE_SHORT','OOB_ORB_LONG','OOB_ORB_SHORT') "
             "OR setup_type LIKE 'GAP\\_REVERSAL\\_%%' OR setup_type LIKE 'BREAK\\_RUN\\_%%')")


def conn():
    import psycopg2
    e = {}
    for line in open(os.path.join(REPO, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); e[k.strip()] = v.strip().strip('"').strip("'")
    return psycopg2.connect(host=e['DB_HOST'], port=int(e['DB_PORT']), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])


def day_sums(c):
    cur = c.cursor()
    cur.execute("SELECT DISTINCT ts::date FROM price_bars_primary WHERE ts >= %s::date AND ts < CURRENT_DATE AND ts::time >= '09:30' AND ts::time < '16:00' ORDER BY 1", (START,))
    sessions = [r[0] for r in cur.fetchall()]
    cur.execute(f"""SELECT trade_date, SUM(actual_pnl)::float, COUNT(*)::int, COUNT(DISTINCT setup_type)::int FROM active_setups
                    WHERE {TYPES_SQL} AND origin_status = 'ACTIVE' AND actual_pnl IS NOT NULL AND status NOT IN ('ACTIVE', 'PENDING', 'OPEN')
                      AND trade_date >= %s::date AND trade_date < CURRENT_DATE GROUP BY 1 ORDER BY 1""", (START,))
    got = {r[0]: (r[1], r[2], r[3]) for r in cur.fetchall()}
    x = np.array([got.get(d, (0.0, 0, 0))[0] for d in sessions], float)
    return sessions, x, sum(v[1] for v in got.values()), len(got)


def main(dry=False):
    cal = json.load(open(os.path.join(RP.OUT, 'calibration.json'))); days, full, _ = RP.load(); warm = RP.warmup(days, full)
    c = conn(); sessions, x, n_trades, n_days = day_sums(c)
    if len(x) == 0:
        word, s_last = 'NO DATA', None
    else:
        S = RP.alarm(x[None, :], cal['delta'], warm)[0]; s_last = float(S[-1])
        word = 'FADING-2' if s_last >= cal['h2'] else ('FADING-1' if s_last >= cal['h1'] else 'HOLDING')
    out = dict(word=word, S=s_last, h1=cal['h1'], h2=cal['h2'], sessions=len(sessions), trade_days=n_days, trades=n_trades, since=START,
               note='Report-only. Row 687: it cannot act inside an evaluation (the race is decided first); funded, it saves money only on a real break.',
               updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
    print(json.dumps(out))
    if dry: return
    tmp = OUTF + '.tmp'; json.dump(out, open(tmp, 'w'), indent=1); os.replace(tmp, OUTF)
    cur = c.cursor(); cur.execute("""INSERT INTO live_attestations (trade_date, check_name, status, detail) VALUES (CURRENT_DATE, 'edge_machine_book_alarm', %s, %s::jsonb)
                                    ON CONFLICT (trade_date, check_name) DO UPDATE SET status = EXCLUDED.status, detail = EXCLUDED.detail, checked_at = now()""",
                                 ('OK' if word in ('HOLDING', 'NO DATA') else 'DIVERGENCE', json.dumps(dict(word=word, S=s_last, sessions=len(sessions)))))
    c.commit(); c.close()


if __name__ == '__main__':
    main(dry='--dry' in sys.argv)
