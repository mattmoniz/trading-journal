#!/usr/bin/env python3
"""regime_sidecar VA-staleness check (J162 should-fix 2026-11-29): dropping the latest developing_value_log row must give fresh=false. Read-only DB."""
import sys, pandas as pd
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__))); sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', 'msm')); sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..'))
import regime_sidecar as RS
from ml_meta_labeling.db import get_connection
real = pd.read_sql
def drop_last_va(sql, conn, params=None):
    df = real(sql, conn, params=params)
    return df.iloc[:-1] if 'developing_value_log' in sql else df
conn = get_connection()
ok = RS.regime_at(conn, '2026-11-25 12:09:00', 'RTH')
RS.pd.read_sql = drop_last_va
st = RS.regime_at(conn, '2026-11-25 12:09:00', 'RTH')
print('normal', ok['fresh'], ok['va_stale'], ok['prior_va_date']); print('stale ', st['fresh'], st['va_stale'], st['prior_va_date'])
assert ok['fresh'] and not ok['va_stale'] and st['va_stale'] and not st['fresh']
print('VA STALE CHECK OK')
