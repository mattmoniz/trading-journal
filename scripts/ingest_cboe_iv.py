"""Tier 1 CBOE daily IV history ingester (MODEL_SPEC_V3 section 6).

Fetches daily historical CSVs from CBOE for VXN, VIX1D, VIX9D, VIX, and VVIX,
inspects and normalizes per-symbol schemas, validates monotonicity / duplicates /
OHLC sanity, and writes per-symbol CSVs plus a combined Parquet file under
scratch/iv/. Optional --db flag upserts into iv_daily_history (do not run
before Claude audits and applies scripts/migrations/create_iv_daily_history_20261122.sql).

Usage:
  scratch/.venv/bin/python scripts/ingest_cboe_iv.py
  scratch/.venv/bin/python scripts/ingest_cboe_iv.py --db
"""
from __future__ import annotations

import argparse
import io
import os
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = ROOT / 'scratch' / 'iv'
DEFAULT_FIRES_PARQUET = ROOT / 'scratch' / 'fire_sim' / 'fires.parquet'

SYMBOLS = ('VXN', 'VIX1D', 'VIX9D', 'VIX', 'VVIX')
URL_TEMPLATE = 'https://cdn.cboe.com/api/global/us_indices/daily_prices/{symbol}_History.csv'
SOURCE_TAG = 'cboe_csv'
CANONICAL_COLS = ['trade_date', 'symbol', 'open', 'high', 'low', 'close', 'source']


def atomic_write_bytes(path: Path, writer) -> None:
    """Write via temp file and atomic rename to avoid truncated outputs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    writer(tmp)
    os.replace(tmp, path)


def fetch_cboe_csv(symbol: str, timeout_s: int = 30) -> str:
    """Download raw CSV text for one CBOE volatility index symbol."""
    url = URL_TEMPLATE.format(symbol=symbol)
    resp = requests.get(url, timeout=timeout_s)
    resp.raise_for_status()
    return resp.text


def parse_cboe_csv(symbol: str, csv_text: str, verbose: bool = True) -> pd.DataFrame:
    """Parse raw CBOE CSV text using inspected per-symbol schemas."""
    lines = [ln for ln in csv_text.strip().splitlines() if ln.strip()]
    if len(lines) < 2:
        raise ValueError(f'{symbol}: CSV has fewer than 2 non-empty lines')

    if verbose:
        print(f'=== {symbol} (data_rows={len(lines) - 1}) ===')
        print(f'  HEADER: {lines[0]}')
        print(f'  FIRST : {lines[1]}')
        print(f'  LAST  : {lines[-1]}')

    raw = pd.read_csv(io.StringIO(csv_text))
    raw.columns = [str(c).strip().upper() for c in raw.columns]
    cols = list(raw.columns)

    if cols == ['DATE', 'OPEN', 'HIGH', 'LOW', 'CLOSE']:
        out = pd.DataFrame({
            'trade_date': raw['DATE'],
            'symbol': symbol,
            'open': pd.to_numeric(raw['OPEN'], errors='raise').astype(float),
            'high': pd.to_numeric(raw['HIGH'], errors='raise').astype(float),
            'low': pd.to_numeric(raw['LOW'], errors='raise').astype(float),
            'close': pd.to_numeric(raw['CLOSE'], errors='raise').astype(float),
            'source': SOURCE_TAG,
        })
    elif cols == ['DATE', 'VVIX']:
        out = pd.DataFrame({
            'trade_date': raw['DATE'],
            'symbol': symbol,
            'open': np.nan,
            'high': np.nan,
            'low': np.nan,
            'close': pd.to_numeric(raw['VVIX'], errors='raise').astype(float),
            'source': SOURCE_TAG,
        })
    else:
        raise ValueError(f'{symbol}: unexpected CSV columns {cols}; inspect before parsing')

    parsed_dates = pd.to_datetime(out['trade_date'], format='%m/%d/%Y', errors='coerce')
    if parsed_dates.isna().any():
        bad = out.loc[parsed_dates.isna(), 'trade_date'].head(5).tolist()
        raise ValueError(f'{symbol}: unparseable DATE values (sample={bad})')

    out['trade_date'] = parsed_dates.dt.strftime('%Y-%m-%d')
    return out[CANONICAL_COLS].copy()


def validate_symbol_df(
    symbol: str,
    df: pd.DataFrame,
    strict_open: bool = False,
) -> tuple[pd.DataFrame, dict]:
    """Validate monotonicity, uniqueness, positivity, and OHLC sanity.

    For historical upstream CBOE anomalies where only OPEN lies outside [LOW, HIGH]
    (observed on 47 pre-2007 VIX rows while LOW <= CLOSE <= HIGH holds), nulls the
    corrupted OPEN when <= 1% of rows unless strict_open=True.
    """
    if df.empty:
        raise ValueError(f'{symbol}: empty dataframe')

    dates = pd.to_datetime(df['trade_date'], format='%Y-%m-%d')
    if not dates.is_monotonic_increasing:
        raise ValueError(f'{symbol}: trade_date is not monotonically increasing')
    if dates.duplicated().any():
        dups = df.loc[dates.duplicated(), 'trade_date'].head(5).tolist()
        raise ValueError(f'{symbol}: duplicate trade_date values (sample={dups})')

    if df['close'].isna().any():
        raise ValueError(f'{symbol}: NaN values in close')

    for col in ('open', 'high', 'low', 'close'):
        vals = df[col].dropna()
        if not np.isfinite(vals).all():
            raise ValueError(f'{symbol}: non-finite values in {col}')
        if (vals <= 0).any():
            bad_rows = df.loc[df[col] <= 0, ['trade_date', col]].head(5).to_dict('records')
            raise ValueError(f'{symbol}: non-positive values in {col} (sample={bad_rows})')

    out = df.copy()
    has_hl = out['low'].notna() & out['high'].notna()
    bad_hl = has_hl & (out['low'] > out['high'])
    if bad_hl.any():
        raise ValueError(f'{symbol}: {int(bad_hl.sum())} rows have low > high')

    bad_close = has_hl & ((out['close'] < out['low']) | (out['close'] > out['high']))
    if bad_close.any():
        raise ValueError(f'{symbol}: {int(bad_close.sum())} rows have close outside [low, high]')

    has_ohl = has_hl & out['open'].notna()
    bad_open = has_ohl & ((out['open'] < out['low']) | (out['open'] > out['high']))
    open_anomaly_count = int(bad_open.sum())
    open_anomaly_range = None
    if open_anomaly_count > 0:
        bad_dates = out.loc[bad_open, 'trade_date']
        open_anomaly_range = (str(bad_dates.iloc[0]), str(bad_dates.iloc[-1]))
        msg = (
            f'{symbol}: {open_anomaly_count} rows ({open_anomaly_range[0]}..{open_anomaly_range[1]}) '
            f'have upstream OPEN outside [LOW, HIGH]'
        )
        if strict_open or (open_anomaly_count / len(out)) > 0.01:
            raise ValueError(msg)
        print(f'  WARN {msg}; setting corrupted OPEN to NaN/NULL')
        out.loc[bad_open, 'open'] = np.nan

    # Final invariant check on all non-null OHLC rows
    rem_ohl = out['low'].notna() & out['high'].notna() & out['open'].notna()
    assert ((out.loc[rem_ohl, 'low'] <= out.loc[rem_ohl, 'open']) & (out.loc[rem_ohl, 'open'] <= out.loc[rem_ohl, 'high'])).all()

    meta = {
        'symbol': symbol,
        'rows': int(len(out)),
        'first_date': str(out['trade_date'].iloc[0]),
        'last_date': str(out['trade_date'].iloc[-1]),
        'open_anomalies_nulled': open_anomaly_count,
        'open_anomaly_range': open_anomaly_range,
    }
    return out, meta


def load_env(env_path: Path) -> dict[str, str]:
    """Parse KEY=VALUE pairs from .env without mutating os.environ."""
    env_vars: dict[str, str] = {}
    if not env_path.exists():
        return env_vars
    with open(env_path, 'r', encoding='utf-8') as fh:
        for line in fh:
            s = line.strip()
            if not s or s.startswith('#') or '=' not in s:
                continue
            k, v = s.split('=', 1)
            env_vars[k.strip()] = v.strip().strip('"').strip("'")
    return env_vars


def upsert_to_db(combined_df: pd.DataFrame, env_path: Path | None = None) -> int:
    """Upsert combined IV rows into iv_daily_history using psycopg2.extras.execute_values."""
    import psycopg2
    import psycopg2.extras

    if env_path is None:
        env_path = ROOT / '.env'
        if not env_path.exists():
            env_path = Path('/home/mmoniz/trading-journal/.env')
    env_vars = load_env(env_path)

    conn = psycopg2.connect(
        host=env_vars.get('DB_HOST', os.environ.get('DB_HOST', 'localhost')),
        port=int(env_vars.get('DB_PORT', os.environ.get('DB_PORT', '5432'))),
        dbname=env_vars.get('DB_NAME', os.environ.get('DB_NAME', 'trading_journal')),
        user=env_vars.get('DB_USER', os.environ.get('DB_USER', 'trader')),
        password=env_vars.get('DB_PASSWORD', os.environ.get('DB_PASSWORD', '')),
        connect_timeout=10,
    )

    def _opt_float(val):
        return None if pd.isna(val) else float(val)

    rows = [
        (
            r.trade_date,
            r.symbol,
            _opt_float(r.open),
            _opt_float(r.high),
            _opt_float(r.low),
            float(r.close),
            str(r.source),
        )
        for r in combined_df.itertuples(index=False)
    ]

    sql = """
        INSERT INTO iv_daily_history (trade_date, symbol, open, high, low, close, source)
        VALUES %s
        ON CONFLICT (trade_date, symbol) DO UPDATE SET
          open        = EXCLUDED.open,
          high        = EXCLUDED.high,
          low         = EXCLUDED.low,
          close       = EXCLUDED.close,
          source      = EXCLUDED.source,
          ingested_at = NOW()
        WHERE (iv_daily_history.open, iv_daily_history.high, iv_daily_history.low, iv_daily_history.close, iv_daily_history.source)
              IS DISTINCT FROM (EXCLUDED.open, EXCLUDED.high, EXCLUDED.low, EXCLUDED.close, EXCLUDED.source)
    """
    try:
        with conn:
            with conn.cursor() as cur:
                psycopg2.extras.execute_values(cur, sql, rows, page_size=1000)
        return len(rows)
    finally:
        conn.close()


def report_coverage(combined_df: pd.DataFrame, fires_parquet: Path | None = None) -> None:
    """Print coverage summary vs NYSE trading calendar, weekday calendar, and fires.parquet."""
    import pandas_market_calendars as pmc

    nyse = pmc.get_calendar('NYSE')
    fires_dates: list[str] = []
    if fires_parquet is not None and fires_parquet.exists():
        fdf = pd.read_parquet(fires_parquet, columns=['trade_date'])
        fires_dates = sorted(fdf['trade_date'].dropna().astype(str).unique())

    print('\n=== COVERAGE SUMMARY ===')
    for sym in SYMBOLS:
        sub = combined_df[combined_df['symbol'] == sym]
        dates_set = set(sub['trade_date'].astype(str))
        d0, d1 = str(sub['trade_date'].iloc[0]), str(sub['trade_date'].iloc[-1])

        weekdays = [d.strftime('%Y-%m-%d') for d in pd.bdate_range(d0, d1)]
        weekday_gaps = [d for d in weekdays if d not in dates_set]

        nyse_days = [d.date().isoformat() for d in nyse.schedule(start_date=d0, end_date=d1).index]
        nyse_gaps = [d for d in nyse_days if d not in dates_set]
        extra_non_nyse = sorted(dates_set - set(nyse_days))

        fires_in_span = [d for d in fires_dates if d0 <= d <= d1]
        fires_gaps = [d for d in fires_in_span if d not in dates_set]

        print(
            f'  {sym:5s}: rows={len(sub):5d}  first={d0}  last={d1}  '
            f'weekday_gaps={len(weekday_gaps):4d}  nyse_gaps={len(nyse_gaps):2d} {nyse_gaps[:10]}  '
            f'extra_non_nyse={len(extra_non_nyse)}  fires_gaps={len(fires_gaps)} {fires_gaps[:10]}'
        )


def run_ingest(
    out_dir: Path = DEFAULT_OUT_DIR,
    fires_parquet: Path | None = DEFAULT_FIRES_PARQUET,
    strict_open: bool = False,
    to_db: bool = False,
) -> pd.DataFrame:
    """Fetch, parse, validate, write CSV/Parquet outputs, and optionally upsert to DB."""
    frames: list[pd.DataFrame] = []
    for sym in SYMBOLS:
        csv_text = fetch_cboe_csv(sym)
        parsed = parse_cboe_csv(sym, csv_text, verbose=True)
        validated, meta = validate_symbol_df(sym, parsed, strict_open=strict_open)
        csv_path = out_dir / f'iv_daily_{sym}.csv'
        atomic_write_bytes(csv_path, lambda tmp, df=validated: df.to_csv(tmp, index=False))
        print(f'  Wrote {csv_path} ({meta["rows"]} rows, {meta["first_date"]}..{meta["last_date"]})')
        frames.append(validated)

    combined = pd.concat(frames, ignore_index=True).sort_values(['symbol', 'trade_date']).reset_index(drop=True)
    parquet_path = out_dir / 'iv_daily_history.parquet'
    atomic_write_bytes(parquet_path, lambda tmp: combined.to_parquet(tmp, index=False))
    print(f'Wrote {parquet_path} ({len(combined)} total rows)')

    report_coverage(combined, fires_parquet=fires_parquet)

    if to_db:
        n_upserted = upsert_to_db(combined)
        print(f'Upserted {n_upserted} rows into iv_daily_history')

    return combined


def main() -> None:
    parser = argparse.ArgumentParser(description='Ingest CBOE daily IV history CSVs (Tier 1).')
    parser.add_argument('--out-dir', type=Path, default=DEFAULT_OUT_DIR, help='Output directory for CSV/Parquet')
    parser.add_argument('--fires-parquet', type=Path, default=DEFAULT_FIRES_PARQUET, help='Path to fires.parquet for trade_date coverage check')
    parser.add_argument('--strict-open', action='store_true', help='Fail hard on any upstream OPEN outside [LOW, HIGH]')
    parser.add_argument('--db', action='store_true', help='Upsert into PostgreSQL iv_daily_history (requires migration)')
    args = parser.parse_args()

    run_ingest(
        out_dir=args.out_dir,
        fires_parquet=args.fires_parquet,
        strict_open=args.strict_open,
        to_db=args.db,
    )


if __name__ == '__main__':
    main()
