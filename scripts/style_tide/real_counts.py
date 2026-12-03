"""Outcome-blind real-bar trade counts per style / root / session / year (2016-09..2022-12).

HARD: computes NO returns, NO P&L, NO autocorrelation, logs NO look, never touches 2023+ or sealed window.
Processes one root at a time to keep memory bounded.
"""
from __future__ import annotations

import gc
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import styles as S  # noqa: E402


def main() -> None:
    parts = []
    for root in S.ALL_ROOTS:
        bars = S.load_root_bars(root, S.DEFAULT_DATE_FROM, S.DEFAULT_DATE_TO)
        cnt = S.compute_styles_for_bars(bars, root=root, count_only=True)
        del bars
        gc.collect()
        cnt['year'] = pd.to_datetime(cnt['trade_date']).dt.year
        parts.append(cnt)

    all_cnt = pd.concat(parts, ignore_index=True)
    summary = (
        all_cnt.groupby(['root', 'session', 'style', 'year'], as_index=False)
        .agg(n_days=('trade_date', 'nunique'), trade_days=('n_trades', lambda x: int((x > 0).sum())), total_trades=('n_trades', 'sum'))
        .sort_values(['root', 'session', 'style', 'year'])
    )
    print(summary.to_string(index=False))

    totals = (
        all_cnt.groupby(['root', 'session', 'style'], as_index=False)
        .agg(n_days=('trade_date', 'nunique'), trade_days=('n_trades', lambda x: int((x > 0).sum())), total_trades=('n_trades', 'sum'))
        .sort_values(['root', 'session', 'style'])
    )
    print('\n=== TOTALS (2016-09..2022-12) ===')
    print(totals.to_string(index=False))


if __name__ == '__main__':
    main()
