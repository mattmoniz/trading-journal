"""Regression test (2026-12-03): sidecar.LiveTail must not freeze an empty calendar day at price scale 1.0.
Built at 18:00 for trade date d, day d (after ET midnight) had no ticks; price_scale() returned 1.0 for it and every
post-midnight NQZ26 tick came out at 1/100 (t5a-live 00:01 low 275.75). Uses the live NQ .scid (skips if absent).
Run: scratch/.venv/bin/python -I scripts/msm/test_livetail_scale.py"""
import sys, os, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import sidecar as SC

def main():
    p = SC.scid_path(SC.front_contracts(datetime.date.today().isoformat())['NQ'])
    if not p or not os.path.exists(p):
        print('SKIP: no live NQ .scid'); return 0
    today = datetime.date.today()
    future = (today + datetime.timedelta(days=1)).isoformat()            # day 2 has no ticks yet: the 18:00 case
    t = SC.LiveTail(p, future)
    assert t.days[1] not in t.scale, 'an empty day must not get a sampled scale'
    assert t.file_scale is not None and t._scale_of(t.days[1]) == t.file_scale, (t.scale, t.file_scale)
    t2 = SC.LiveTail(p, today.isoformat()); t2.scale, t2.file_scale = {}, None   # built when neither day had ticks
    t2.refresh()
    for d in t2.days:
        px = t2.arrays(d)[1]
        if len(px):
            assert 1000 < np.median(px) < 100000, (d, float(np.median(px)))
    print('PASS LiveTail scale: empty day inherits file scale', t.file_scale, '; lazy scale', t2.scale)
    return 0

if __name__ == '__main__':
    sys.exit(main())
