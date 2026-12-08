"""Statistical Edge Model, Phase 1a: causal front-month roll and the stitched 1-minute series per root.

Plan: docs/NQ_STAT_MODEL_PHASE0_AUDIT_20261130.md section 9 item 5 (Opus final review):
  * Trade date: a Globex session runs 18:00 ET to 17:00 ET the next day and belongs to that next day.
  * Front month for trade date D = the contract with the most volume over the PRIOR full session (D-1),
    LATCHED: once the front moves to a later contract it never moves back. The very first session uses
    its own prior session if available, else the earliest-expiring contract with data.
  * No back-adjustment: prices stay raw per contract (section 8 item 4). The stitched series carries a
    `contract` column and a `roll` flag on the first session of each new contract, so anything that
    spans a roll can be excluded or handled.
Reads scratch/stat_model/bars_1m/<contract>.parquet (scripts/stat_model/ingest_scid.py).
Writes scratch/stat_model/roll_<ROOT>.parquet (trade_date -> contract, prior-session volumes) and
       scratch/stat_model/stitched_1m_<ROOT>.parquet (front-month minute bars, ts_utc index, trade_date, contract, roll).
Usage: python3 -I scripts/stat_model/roll.py --root NQ [--root ES]   (GC / CL: add --skip-thin-prior)
"""
import argparse
import glob
import json
import os

import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
BARS = os.path.join(REPO, 'scratch', 'stat_model', 'bars_1m')
OUT = os.path.join(REPO, 'scratch', 'stat_model')
MONTH_CODE = {'F': 1, 'G': 2, 'H': 3, 'J': 4, 'K': 5, 'M': 6, 'N': 7, 'Q': 8, 'U': 9, 'V': 10, 'X': 11, 'Z': 12}   # all twelve since 2026-12-08 (GC, CL trade serial months)


def expiry_key(contract, root):
    code = contract[len(root)]
    yy = int(contract[len(root) + 1:len(root) + 3])
    return (2000 + yy, MONTH_CODE[code])


def _is_root_contract_file(fname, root):
    if not fname.endswith('.parquet'):
        return False
    stem = fname[:-8]
    if not stem.startswith(root) or len(stem) < len(root) + 3:
        return False
    if stem[len(root)] not in MONTH_CODE:
        return False
    rest = stem[len(root) + 1:]
    if rest.isdigit():
        return True
    # Allow ICE / exchange suffix (e.g. DXZ16_FUT_ICE.parquet or DXZ16-ICE.parquet)
    return len(rest) > 2 and rest[:2].isdigit() and rest[2] in ('_', '-')


def load_root(root):
    files = sorted(f for f in glob.glob(os.path.join(BARS, f'{root}*.parquet'))
                   if _is_root_contract_file(os.path.basename(f), root))
    frames = []
    for f in files:
        df = pd.read_parquet(f, columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trades'])
        et = df.index.tz_convert('America/New_York')
        df['trade_date'] = (et + pd.Timedelta(hours=6)).tz_localize(None).normalize()
        frames.append(df)
    return pd.concat(frames)


def build(root, skip_thin_prior=False):
    bars = load_root(root)
    if skip_thin_prior:
        # 2026-12-08 (GC / CL): a trade date can never be a Saturday or Sunday (18:00 ET Sunday belongs to Monday); the old tick files hold stray one-lot
        # weekend prints in back months, and one such "session" as the prior day moved the latch a contract too far for most of 2012.
        bars = bars[bars['trade_date'].dt.dayofweek < 5]
    vol = bars.groupby(['trade_date', 'contract'])['volume'].sum().unstack(fill_value=0)
    dates = sorted(vol.index)
    # Data-quality guard, opt-in so the existing roots stay byte-identical: a prior session only names the leader if it traded at least 5% of the median
    # total volume of the 20 sessions before it (a holiday with a few stray prints does not); otherwise the last session that did is used.
    tot = vol.sum(axis=1); ref_tot = tot.shift(1).rolling(20, min_periods=5).median()
    real = ((tot >= 0.05 * ref_tot) | ref_tot.isna()).to_numpy() if skip_thin_prior else None
    contracts = sorted(vol.columns, key=lambda c: expiry_key(c, root))
    order = {c: i for i, c in enumerate(contracts)}
    rows, front = [], None
    for i, d in enumerate(dates):
        j = i - 1
        while skip_thin_prior and j > 0 and not real[j]:
            j -= 1
        prior = vol.loc[dates[j]] if i > 0 else vol.loc[d]
        leader = prior.idxmax() if prior.max() > 0 else None
        if front is None:
            front = leader if leader is not None else contracts[0]
        elif leader is not None and order[leader] > order[front]:
            front = leader  # latched: only ever moves forward
        # the front contract must actually have bars on D; if it has none (data gap), keep the row but flag it
        has = vol.loc[d].get(front, 0) > 0
        rows.append({'trade_date': d, 'contract': front, 'front_has_bars': bool(has),
                     'prior_leader': leader, 'prior_front_vol': int(prior.get(front, 0)), 'prior_leader_vol': int(prior.max())})
    cal = pd.DataFrame(rows)
    # Data-quality guard (not a trading threshold): a missing contract file makes the latch fall through to a
    # thin back month (seen 2026-11-30: ESH26 absent -> ESM26 used Jan-Mar 2026). Flag a session whose front
    # traded under a quarter of the median front volume of the prior 20 sessions; downstream excludes it.
    front_vol = pd.Series([int(vol.loc[d].get(c, 0)) for d, c in zip(cal.trade_date, cal.contract)])
    ref = front_vol.shift(1).rolling(20, min_periods=5).median()
    cal['thin_front'] = (front_vol < 0.25 * ref).fillna(False).values
    # Data coverage (2026-11-30): the download starts at the Z16 contract, so before it becomes the real front (Sep 2016 for NQ / ES, end of Aug for ZN)
    # the latch can only pick a thin back month. Coverage starts at the first session on which the FIRST contract trades at least half of its own median
    # session volume while it is front. Availability only (which sessions have front-month data), never a trading input; sessions before it are dropped.
    first = cal.contract.iloc[0]
    fv = front_vol[cal.contract.values == first]
    covered_from = cal.trade_date[(cal.contract == first).values & (front_vol >= 0.5 * fv.median()).values].min()
    cal = cal[cal.trade_date >= covered_from].reset_index(drop=True)
    front_vol = front_vol.iloc[len(front_vol) - len(cal):].reset_index(drop=True)
    cal['roll'] = cal['contract'].ne(cal['contract'].shift())
    cal.loc[cal.index[0], 'roll'] = False
    cal.to_parquet(os.path.join(OUT, f'roll_{root}.parquet'), index=False)
    key = cal[['trade_date', 'contract', 'roll']]
    st = bars.reset_index().merge(key, on=['trade_date', 'contract'], how='inner').set_index('ts_utc').sort_index()
    st.to_parquet(os.path.join(OUT, f'stitched_1m_{root}.parquet'))
    summary = {'root': root, 'covered_from': str(covered_from.date()), 'sessions': len(cal), 'first': str(cal.trade_date.min().date()), 'last': str(cal.trade_date.max().date()),
               'rolls': int(cal.roll.sum()), 'thin_front_sessions': int(cal.thin_front.sum()), 'sessions_without_front_bars': int((~cal.front_has_bars).sum()), 'stitched_bars': len(st),
               'duplicate_ts': int(st.index.duplicated().sum())}
    json.dump(summary, open(os.path.join(OUT, f'roll_{root}.summary.json'), 'w'), indent=1)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', action='append', required=True)
    ap.add_argument('--skip-thin-prior', action='store_true', help='GC / CL: drop weekend trade dates and ignore near-empty prior sessions when choosing the front month')
    a = ap.parse_args()
    for r in a.root:
        print(json.dumps(build(r, a.skip_thin_prior)), flush=True)


if __name__ == '__main__':
    main()
