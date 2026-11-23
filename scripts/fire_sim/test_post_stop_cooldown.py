"""Unit tests for sequential one-position-at-a-time cooldown/halt simulator (J37)."""
import os
import sys
import pandas as pd
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import post_stop_cooldown as psc


def _ev(entry_s, exit_s, dollars, stopped, seq_id=0):
    return dict(entry_s=float(entry_s), exit_s=float(exit_s), dollars=float(dollars), stopped=bool(stopped), seq_id=seq_id)


def run_tests():
    # 1. Skipped event frees the slot so a later event can be taken
    # Event 0: 0..600s (10 min), stops out (-$50). Cooldown M=10m -> cool_until = 600 + 600 = 1200s.
    # Event 1: 700..1500s -> skipped by COOL_1 (<1200s). Because it's skipped, it does NOT occupy [700, 1500].
    # Event 2: 1250..1800s -> in BASE, Event 1 would have occupied [700, 1500] and blocked Event 2!
    # In COOL_1, Event 1 was skipped, so the slot is free at 1250s and Event 2 IS taken!
    evs = [_ev(0, 600, -50.0, True, 1), _ev(700, 1500, -50.0, True, 2), _ev(1250, 1800, 100.0, False, 3)]
    base_taken, _, _ = psc.simulate_session_track(evs, 'BASE')
    cool_taken, _, _ = psc.simulate_session_track(evs, 'COOL_1', m_min=10.0)
    assert [e['seq_id'] for e in base_taken] == [1, 2], f'BASE expected [1,2], got {base_taken}'
    assert [e['seq_id'] for e in cool_taken] == [1, 3], f'COOL_1 expected [1,3] (slot freed!), got {cool_taken}'

    # 2. Stop-out starts cooldown at STOP time (exit_s), NOT entry time (entry_s)
    # Event 0: entry=0, exit=1800 (30 min), stopped. M=10 min -> cool_until = 1800 + 600 = 2400s (NOT 0 + 600 = 600s).
    # Event 1: entry=2000 (< 2400) -> MUST be skipped. Event 2: entry=2400 -> MUST be taken.
    evs2 = [_ev(0, 1800, -50.0, True, 1), _ev(2000, 2200, 40.0, False, 2), _ev(2400, 2600, 40.0, False, 3)]
    c2, _, _ = psc.simulate_session_track(evs2, 'COOL_1', m_min=10.0)
    assert [e['seq_id'] for e in c2] == [1, 3], f'Cooldown must start at exit_s=1800, got {[e["seq_id"] for e in c2]}'

    # 3. Winners never trigger a brake & reset consecutive stop streak
    evs3 = [
        _ev(0, 100, -50.0, True, 1),    # stop 1
        _ev(200, 300, 80.0, False, 2),  # win -> resets streak to 0, no cooldown
        _ev(350, 450, -50.0, True, 3),  # stop 1 (streak=1)
        _ev(500, 600, 80.0, False, 4),  # taken because streak < 2
    ]
    h3, _, _ = psc.simulate_session_track(evs3, 'HALT_2')
    assert [e['seq_id'] for e in h3] == [1, 2, 3, 4], f'Win should reset streak, got {[e["seq_id"] for e in h3]}'

    # 4. HALT_2 halts after 2 consecutive stop-outs and resets each session
    rows = []
    for d_idx in range(62):
        d = f'2024-01-{d_idx+1:02d}' if d_idx < 31 else f'2024-02-{d_idx-30:02d}'
        # 3 stops in RTH, 1 win in GBX
        rows.append(dict(session_date=d, family='FAM', track='RTH', entry_s=100, exit_s=200, dollars=-50.0, stopped=True, seq_id=1))
        rows.append(dict(session_date=d, family='FAM', track='RTH', entry_s=300, exit_s=400, dollars=-50.0, stopped=True, seq_id=2))
        rows.append(dict(session_date=d, family='FAM', track='RTH', entry_s=500, exit_s=600, dollars=200.0, stopped=False, seq_id=3))
        rows.append(dict(session_date=d, family='FAM', track='GBX', entry_s=100, exit_s=200, dollars=30.0, stopped=False, seq_id=4))
    df = pd.DataFrame(rows)
    daily_h, track_h, _, meta_h = psc.run_population(df, 'HALT_2', warmup_sessions=60)
    assert meta_h['n_sessions_post'] == 2, meta_h
    for d, pnl in daily_h.items():
        # RTH halted after 2 stops (-100), skipped +200; GBX independent (+30) -> net -70
        assert abs(pnl - (-70.0)) < 1e-9, f'Expected -70.0 on {d}, got {pnl}'
        assert abs(track_h[(d, 'RTH')] - (-100.0)) < 1e-9
        assert abs(track_h[(d, 'GBX')] - 30.0) < 1e-9

    # 5. M uses ONLY the 60 prior sessions (causal, no look at current day)
    # Build 61 sessions: sessions 0..59 have RTH stop held=10 min; session 60 has RTH stop held=100 min (current day!),
    # followed by an event 15 min after exit. If current day leaked into M, M would be >10 min; since causal, M=10 min -> 15 min > 10 min -> taken!
    rows5 = []
    for d_idx in range(61):
        d = f'2024-03-{d_idx+1:02d}' if d_idx < 31 else f'2024-04-{d_idx-30:02d}'
        if d_idx < 60:
            rows5.append(dict(session_date=d, family='FAM', track='RTH', entry_s=0, exit_s=600, dollars=-50.0, stopped=True, seq_id=1))
        else:
            rows5.append(dict(session_date=d, family='FAM', track='RTH', entry_s=0, exit_s=6000, dollars=-50.0, stopped=True, seq_id=1))
            rows5.append(dict(session_date=d, family='FAM', track='RTH', entry_s=6900, exit_s=7200, dollars=100.0, stopped=False, seq_id=2))
    df5 = pd.DataFrame(rows5)
    daily_c1, _, _, _ = psc.run_population(df5, 'COOL_1', warmup_sessions=60)
    d_last = sorted(daily_c1.keys())[0]
    assert abs(daily_c1[d_last] - 50.0) < 1e-9, f'Causal M=10m should allow entry at +15m, got {daily_c1[d_last]}'

    # 6. Sealed window assertion
    assert psc.is_sealed('2025-05-17') and psc.is_sealed('2026-06-14') and not psc.is_sealed('2025-05-16') and not psc.is_sealed('2026-06-15')

    print('ALL UNIT TESTS PASS (6/6)')


if __name__ == '__main__':
    run_tests()
