"""Register row 376: the FORWARD check of row 375's 'with the break' lean, pooled (plan docs/BREAK_LEAN_VAULT_PREREG_20261207.md section 11).
It replaces the single forward read of row 367 (docs/TPO_VALUE_EDGE_PREREG_20261207.md 13.4: row 366's 4th-test-on alone at 670) with ONE pooled read;
nothing had been scored when it was replaced (the log held 3 rows, all late, from 2026-12-07).
Entries from trade date FWD_FROM on, OUTCOME-BLIND until the read:
  A1 row 366  the live watch flag's log (edge_test_log): TEST rows, number 4 or more, on time
  A2 row 83   the same log: TEST rows, number 2 or more, on time, when a TEST row of the SAME edge's other side that day was reclaimed before this poke
  A3 row 369  rebuilt from the nightly stitched minutes with single_print's own functions (not logged live): the far side of the range beside a strip (P2x)
  The trade: the entry bar's open, WITH the break (the logged side reversed), first passage 0.15 of ADR20 each way. One entry bar and side once (A1, A2, A3).
  Days used for A1 / A2: edge_test_days state OK, at least 300 cash bars, no rebuild mismatch.
Stages: selftest | counts (blind, for the Saturday reviews) | read (refused before READ_N pooled entries)
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_lean_forward.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edge_test_watch as W  # noqa: E402  (row 367: connect(), stitched(), LATE_MIN; import only)
import single_print as SP  # noqa: E402

ER, FB, L = W.ER, W.FB, W.L
FWD_FROM, READ_N, WARM_DAYS = '2026-12-08', 930, 45
LOG_SQL = """SELECT l.trade_date, l.kind, l.side, l.num, l.poke_ts, l.reclaim_ts, l.entry_ts, l.late_min,
                    (d.state = 'OK' AND COALESCE(d.n_mismatch, 0) = 0 AND COALESCE(d.cash_bars, 390) >= 300) AS day_ok
             FROM edge_test_log l LEFT JOIN edge_test_days d ON d.root = l.root AND d.trade_date = l.trade_date
             WHERE l.root = %s AND l.event = 'TEST' AND l.trade_date >= %s ORDER BY l.trade_date, l.entry_ts"""


def other_held(G):
    """Pure. G: one trade date's TEST rows. For each row: was a test of the same edge's OTHER side reclaimed before this row's poke (edge_balance.other_edge_held)."""
    out = []
    for r in G.itertuples():
        o = G[(G.kind == r.kind) & (G.side == -r.side)]
        out.append(bool((o.reclaim_ts < r.poke_ts).any()))
    return np.array(out, bool)


def from_log(Lg):
    """Pure. The logged rows -> A1 / A2 entries (with-break side), on time and on good days only; a held test of the other side counts whenever it was logged."""
    if not len(Lg):
        return pd.DataFrame(columns=['trade_date', 'entry_ts', 'side', 'arm', 'kind', 'num'])
    Lg = Lg.sort_values('trade_date', kind='stable').reset_index(drop=True); Lg['oh'] = np.concatenate([other_held(g) for _, g in Lg.groupby('trade_date', sort=True)])
    ok = (Lg.late_min <= W.LATE_MIN) & Lg.day_ok.fillna(False).astype(bool) & Lg.entry_ts.notna()
    A1 = Lg[ok & (Lg.num >= 4)].assign(arm='A1'); A2 = Lg[ok & (Lg.num >= 2) & Lg.oh].assign(arm='A2')
    return pd.concat([A1, A2], ignore_index=True).assign(side=lambda q: -q.side)[['trade_date', 'entry_ts', 'side', 'arm', 'kind', 'num']]


def pool(E):
    """Pure. One entry bar and side once, A1 then A2 then A3."""
    o = {'A1': 0, 'A2': 1, 'A3': 2}
    return E.assign(_o=E.arm.map(o)).sort_values(['_o', 'trade_date', 'entry_ts'], kind='stable').drop_duplicates(['trade_date', 'entry_ts', 'side']).drop(columns='_o').sort_values(['trade_date', 'entry_ts'], kind='stable').reset_index(drop=True)


def a3_entries(last_day):
    """OUTCOME-BLIND. Row 369's P2x entries from FWD_FROM to last_day, rebuilt from the stitched minutes (single_print's own find_all / uniq; the 17:00 bar filter)."""
    back = (pd.Timestamp(last_day) - pd.Timestamp(FWD_FROM)).days + WARM_DAYS; d, _ = W.stitched(last_day, back)
    B = L.frame(d.sort_index(kind='stable'), W.SYM); B = B[(B.et < 1020) | (B.et >= 1080)].reset_index(drop=True); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300)
    S, X = SP.find_all(B, T, check=True); U = SP.uniq(X) if len(X) else X
    if not len(U):
        return pd.DataFrame(columns=['trade_date', 'entry_ts', 'side', 'arm', 'kind', 'num'])
    U = U[(U.kind == 'P2x') & (pd.to_datetime(U.trade_date) >= pd.Timestamp(FWD_FROM))]
    ts = pd.to_datetime(B.ns.to_numpy()[U.ie.to_numpy()], utc=True).tz_convert('America/New_York').tz_localize(None)
    return pd.DataFrame({'trade_date': pd.to_datetime(U.trade_date).dt.date.to_numpy(), 'entry_ts': ts, 'side': -U.f.to_numpy(), 'arm': 'A3', 'kind': 'P2x', 'num': U.num.to_numpy()})


def counts():
    conn = W.connect(); Lg = pd.read_sql(LOG_SQL, conn, params=(W.SYM, FWD_FROM)); E1 = from_log(Lg)
    last = pd.read_parquet(os.path.join(W.V.STITCHED, f'roll_{W.SYM}.parquet'), columns=['trade_date']).trade_date.max()
    E3 = a3_entries(last) if pd.Timestamp(last) >= pd.Timestamp(FWD_FROM) else pd.DataFrame(columns=E1.columns)
    P = pool(pd.concat([E1, E3], ignore_index=True)) if len(E1) + len(E3) else E1
    days = int(pd.Series(Lg.trade_date).nunique()) if len(Lg) else 0
    out = dict(since=FWD_FROM, stitched_through=str(pd.Timestamp(last).date()), log_days=days, pooled=int(len(P)), A1=int((P.arm == 'A1').sum()) if len(P) else 0, A2=int((P.arm == 'A2').sum()) if len(P) else 0,
               A3=int((P.arm == 'A3').sum()) if len(P) else 0, late_or_bad_day_rows=int(len(Lg) - ((Lg.late_min <= W.LATE_MIN) & Lg.day_ok.fillna(False)).sum()) if len(Lg) else 0,
               expected_a_day=1.5, read_at=READ_N, note='counts only: no outcome is computed before the read')
    print(json.dumps(out)); return out


def read():
    c = counts(); assert c['pooled'] >= READ_N, f"refused: the one pooled read needs {READ_N} entries, the forward record holds {c['pooled']} (plan section 11)"
    raise SystemExit('the read is due: log a FORWARD look first (family break_lean_forward_20261207, tests 1), then score each pooled entry on the stitched minutes with '
                     'edge_retest.score (A1 / A2, cash bars) and single_print.score (A3, all-hours bars) taken WITH the break, costs at FB.COST_NOW; verdict per plan section 11')


def selftest():
    t = lambda h, m: pd.Timestamp(2026, 12, 8, h, m)                                                    # noqa: E731
    G = pd.DataFrame({'kind': ['S3', 'S3', 'S3', 'S1'], 'side': [1, -1, 1, -1], 'poke_ts': [t(10, 40), t(11, 0), t(10, 50), t(9, 40)], 'reclaim_ts': [t(10, 45), t(11, 5), t(10, 55), t(9, 45)]})
    assert other_held(G).tolist() == [False, True, False, False]                                         # 1 the ceiling at 11:00 follows the floor's 10:45 reclaim; the floor's own pokes come before the ceiling's reclaim; another kind never counts
    Lg = pd.DataFrame({'trade_date': [pd.Timestamp('2026-12-08').date()] * 5, 'kind': ['S3', 'S3', 'S3', 'S3', 'V5'], 'side': [1, 1, -1, 1, 1], 'num': [1, 2, 1, 4, 5],
                       'poke_ts': [t(10, 40), t(11, 30), t(11, 0), t(12, 0), t(13, 0)], 'reclaim_ts': [t(10, 45), t(11, 35), t(11, 5), t(12, 5), t(13, 5)],
                       'entry_ts': [t(10, 46), t(11, 36), t(11, 6), t(12, 6), t(13, 6)], 'late_min': [0.5, 0.5, 0.5, 0.5, 9.0], 'day_ok': [True] * 5})
    E = from_log(Lg); assert sorted(zip(E.arm, E.num)) == [('A1', 4), ('A2', 2), ('A2', 4)], E                  # 2 the 4th test is A1 and A2; the 2nd after the other side held is A2; a late row never enters
    assert (E.side == -1).all()                                                                           # 3 a floor's with-break trade is a short
    P = pool(E); assert len(P) == 2 and P[P.num == 4].arm.tolist() == ['A1']                              # 4 one entry once, A1 keeps it
    Lg2 = Lg.assign(day_ok=[True, True, True, False, True]); assert sorted(zip(from_log(Lg2).arm, from_log(Lg2).num)) == [('A2', 2)]   # 5 a bad day's row never enters
    E3 = pd.DataFrame({'trade_date': [Lg.trade_date[0]], 'entry_ts': [t(11, 36)], 'side': [-1], 'arm': ['A3'], 'kind': ['P2x'], 'num': [1]})
    assert pool(pd.concat([E, E3], ignore_index=True)).arm.tolist() == ['A2', 'A1']                       # 6 an A3 entry on an A2 bar and side counts once, as A2
    assert len(from_log(Lg.iloc[:0])) == 0                                                                # 7 an empty log
    print('selftest: 7 cases pass')


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'read': read}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
