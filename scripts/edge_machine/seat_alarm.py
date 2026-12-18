#!/usr/bin/env python3
"""Edge machine build item 6: layer D seat alarm, REPORT-ONLY (plan sections 4, 5: 'a harm detector, not a weaker-than-the-backtest detector').
Per live Sim1 seat family (setup_type without _LONG / _SHORT), real trades only, in time order:
  y = -(pnl + COST)  ->  evidence.betting_eprocess (anytime-valid; null = the seat earns at least what a zero-edge seat does after costs)
  HARM  = e ever >= E_BAR AND the 90% stationary-bootstrap upper bound of (pnl + COST) < 0 (two methods; symmetric clipping can bias skewed nulls, J202)
  THIN  = fewer than the e-process's own history + warm-up (it cannot bet before then)
Words and counts only (blind seats' results stay inside the job, plan section 10). Writes reports/edge_machine/seat_alarm_latest.json and live_attestations
'edge_machine_seat_alarm'. Changes nothing.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/seat_alarm.py [--dry]"""
import datetime, json, os, re, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(REPO, 'scripts', 'mining'), os.path.join(REPO, 'scripts', 'quant')):
    sys.path.insert(0, _p)
import book_alarm as BA  # noqa: E402  (the DB connection helper)
START, COST, E_BAR = '2026-12-03', 3.0, 20.0
OUTF = os.path.join(REPO, 'reports', 'edge_machine', 'seat_alarm_latest.json')


def family(t):
    return re.sub(r'_(LONG|SHORT)$', '', t)


def judge(pnl):
    import evidence as E, validate as QV
    x = np.asarray(pnl, float); need = E.MIN_HISTORY + 5
    if len(x) < need: return 'THIN', None, need
    e = E.betting_eprocess(-(x + COST)); emax = float(np.max(e)); hi = QV.block_ci(x + COST, level=0.90)[1]
    return ('HARM' if (emax >= E_BAR and hi < 0) else 'OK'), emax, need


def selftest():
    rng = np.random.default_rng(6); ok = True; chk = lambda c, m: print(('ok   ' if c else 'FAIL ') + m) or c
    ok &= chk(judge(rng.normal(-3, 80, 10))[0] == 'THIN', 'under the warm-up -> THIN')
    fp = np.mean([judge(rng.normal(-3, 80, 120))[0] == 'HARM' for _ in range(200)]); ok &= chk(fp <= 0.05, f'zero-edge seat after costs: HARM {fp:.1%} of 200 (<= 5%)')
    tp = np.mean([judge(rng.normal(-45, 80, 120))[0] == 'HARM' for _ in range(200)]); ok &= chk(tp >= 0.8, f'seat losing $42 a trade beyond costs: HARM {tp:.0%}')
    sk = np.where(rng.random((200, 120)) < 0.3, 150.0, -60.0) - 3.0 + 0.0; sk = sk - sk.mean(axis=1, keepdims=True) - 3.0   # right-skewed, zero edge after cost
    fs = np.mean([judge(r)[0] == 'HARM' for r in sk]); ok &= chk(fs <= 0.05, f'right-skewed zero-edge seat: HARM {fs:.1%} (<= 5%)')
    print('SELFTEST', 'PASS' if ok else 'FAIL'); return ok


def main(dry=False):
    c = BA.conn(); cur = c.cursor()
    cur.execute("""SELECT setup_type, actual_pnl::float FROM active_setups WHERE origin_status = 'ACTIVE' AND actual_pnl IS NOT NULL
                   AND status NOT IN ('ACTIVE', 'PENDING', 'OPEN') AND trade_date >= %s::date ORDER BY COALESCE(resolved_at, fired_at), id""", (START,))
    by = {}
    for t, p in cur.fetchall(): by.setdefault(family(t), []).append(p)
    seats = {}
    for f, x in sorted(by.items()):
        w, emax, need = judge(x); seats[f] = dict(word=w, trades=len(x), needs=need)   # e-value kept out of the output (blind: words and counts only)
    harm = [f for f, v in seats.items() if v['word'] == 'HARM']
    out = dict(seats=seats, harm=harm, since=START, cost=COST, e_bar=E_BAR, note='Report-only harm detector: HARM = losing clearly more than a zero-edge seat after costs (two methods).',
               updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
    print(json.dumps(out))
    if dry: return
    tmp = OUTF + '.tmp'; json.dump(out, open(tmp, 'w'), indent=1); os.replace(tmp, OUTF)
    cur.execute("""INSERT INTO live_attestations (trade_date, check_name, status, detail) VALUES (CURRENT_DATE, 'edge_machine_seat_alarm', %s, %s::jsonb)
                   ON CONFLICT (trade_date, check_name) DO UPDATE SET status = EXCLUDED.status, detail = EXCLUDED.detail, checked_at = now()""",
                ('DIVERGENCE' if harm else 'OK', json.dumps(dict(harm=harm, seats=len(seats)))))
    c.commit(); c.close()


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']: sys.exit(0 if selftest() else 1)
    main(dry='--dry' in sys.argv)
