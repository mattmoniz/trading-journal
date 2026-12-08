"""J242: Quoted bid-ask spread at trade times for GC and CL from .scid tick files."""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'stat_model'))
from ingest_scid import EPOCH_SHIFT_US, detect_scale, open_records  # noqa: E402

SCID_DIR = '/mnt/c/SierraChart-DTC/Data'
META_DIR = os.path.join(REPO, 'scratch', 'stat_model', 'bars_1m')
SPECS_PATH = os.path.join(REPO, 'scripts', 'quant', 'contract_specs.json')
OUT_JSON = os.path.join(REPO, 'reports', 'gold_crude_spread_2026-12-08.json')
OUT_MD = os.path.join(REPO, 'reports', 'gold_crude_spread_2026-12-08.md')
ET = ZoneInfo('America/New_York')
DAY_US = 86_400 * 1_000_000
CHUNK = 2_000_000
MAX_TICKS = 50

# 2011-2013 (and 2014 GC) have non_tick_records > 0; GCQ15 (12) and GCQ18 (67) > 0 -> nearest clean.
CONTRACTS = {
    'GC': [('GCJ15', 'requested'), ('GCM15', 'nearest clean 2015 for GCQ15 (non_tick=12)'),
           ('GCQ16', '2016 sub (2012 has 0 clean)'), ('GCZ17', '2017 sub (2012 has 0 clean)'),
           ('GCJ18', 'requested'), ('GCM18', 'nearest clean 2018 for GCQ18 (non_tick=67)')],
    'CL': [('CLZ14', '2014 sub (2012 has 0 clean)'), ('CLH15', 'requested'), ('CLU15', 'requested'),
           ('CLH17', '2017 sub (2012 has 0 clean)'), ('CLH18', 'requested'), ('CLU18', 'requested')],
}


def compute_spread_stats(ask, bid, tick):
    """Return valid spread_ticks (int64 in 0..MAX_TICKS), drop counts, and valid mask."""
    spread_int = np.rint((ask - bid) / tick).astype(np.int64)
    bad_order = ask <= bid
    too_wide = (~bad_order) & (spread_int > MAX_TICKS)
    valid = (~bad_order) & (~too_wide)
    return spread_int[valid], int(bad_order.sum()), int(too_wide.sum()), valid


def unix_us_to_et_hm(unix_us):
    """Vectorized conversion of Unix microseconds to ET hour (0..23) and minute-of-day (0..1439)."""
    mins = unix_us // 60_000_000
    uniq_m, inv = np.unique(mins, return_inverse=True)
    hrs = np.empty(len(uniq_m), dtype=np.int32)
    mods = np.empty(len(uniq_m), dtype=np.int32)
    for i, m in enumerate(uniq_m):
        dt = datetime.fromtimestamp(int(m) * 60, tz=timezone.utc).astimezone(ET)
        hrs[i] = dt.hour
        mods[i] = dt.hour * 60 + dt.minute
    return hrs[inv], mods[inv]


def hist_summary(hist):
    """Compute count, median, p75, p95, share_le_1, share_ge_3 from bincount(0..50)."""
    n = int(hist.sum())
    if n == 0:
        return {'records': 0, 'median': None, 'p75': None, 'p95': None, 'share_le_1': None, 'share_ge_3': None}
    cdf = np.cumsum(hist)
    def pct(q):
        pos = q * (n - 1)
        lo = int(np.floor(pos))
        hi = int(np.ceil(pos))
        v_lo = int(np.searchsorted(cdf, lo + 1, side='left'))
        v_hi = int(np.searchsorted(cdf, hi + 1, side='left'))
        return round(v_lo + (pos - lo) * (v_hi - v_lo), 4)
    return {
        'records': n,
        'median': pct(0.50),
        'p75': pct(0.75),
        'p95': pct(0.95),
        'share_le_1': round(int(hist[:2].sum()) / n, 6),
        'share_ge_3': round(int(hist[3:].sum()) / n, 6),
    }


def selftest():
    """Synthetic checks: tick rounding, drop rules, and DST-aware ET hour conversion."""
    ask = np.array([1200.1, 1200.2, 1200.0, 1199.9, 1206.0], dtype=np.float64)
    bid = np.array([1200.0, 1200.0, 1200.0, 1200.0, 1200.0], dtype=np.float64)
    sp, n_le, n_wide, _ = compute_spread_stats(ask, bid, 0.10)
    assert list(sp) == [1, 2] and n_le == 2 and n_wide == 1, (sp, n_le, n_wide)
    # 2018-03-11 06:30 UTC (EST, UTC-5 -> 01:30 ET) and 07:30 UTC (EDT, UTC-4 -> 03:30 ET)
    t_est = int(datetime(2018, 3, 11, 6, 30, tzinfo=timezone.utc).timestamp() * 1_000_000)
    t_edt = int(datetime(2018, 3, 11, 7, 30, tzinfo=timezone.utc).timestamp() * 1_000_000)
    hrs, mods = unix_us_to_et_hm(np.array([t_est, t_edt], dtype=np.int64))
    assert list(hrs) == [1, 3] and list(mods) == [90, 210], (hrs, mods)
    h = np.zeros(MAX_TICKS + 1, dtype=np.int64)
    h[1], h[2], h[4] = 5, 3, 2
    s = hist_summary(h)
    assert s['records'] == 10 and s['share_le_1'] == 0.5 and s['share_ge_3'] == 0.2, s
    print('SELFTEST PASS')


def process_contract(root, contract, note, tick):
    meta = json.load(open(os.path.join(META_DIR, f'{contract}.meta.json')))
    if meta.get('non_tick_records', -1) != 0:
        raise ValueError(f'{contract}: non_tick_records={meta.get("non_tick_records")} != 0')
    recs, _ = open_records(os.path.join(SCID_DIR, f'{contract}.scid'))
    scale = detect_scale(recs, root)
    assert abs(scale - meta['price_scale']) < 1e-9
    end_us = int(recs[-1]['dt']) - EPOCH_SHIFT_US - 20 * DAY_US
    start_us = end_us - 30 * DAY_US
    hr_hist = np.zeros((24, MAX_TICKS + 1), dtype=np.int64)
    blk_hist = {k: np.zeros(MAX_TICKS + 1, dtype=np.int64) for k in ('asia', 'europe', 'ny_pit')}
    ny0, ny1 = (500, 810) if root == 'GC' else (540, 870)
    counts = dict.fromkeys(('window_records', 'non_single', 'single_trades', 'drop_ask_le_bid', 'drop_gt_50'), 0)
    for i in range(0, len(recs), CHUNK):
        c = recs[i:i + CHUNK]
        dt_us = c['dt'] - EPOCH_SHIFT_US
        in_win = (dt_us >= start_us) & (dt_us <= end_us)
        if not in_win.any():
            continue
        cw, dt_w = c[in_win], dt_us[in_win]
        counts['window_records'] += len(cw)
        is_single = cw['o'] == 0.0
        counts['non_single'] += int((~is_single).sum())
        counts['single_trades'] += int(is_single.sum())
        if not is_single.any():
            continue
        sp, n_le, n_wide, valid = compute_spread_stats(
            cw['h'][is_single].astype(np.float64) / scale, cw['l'][is_single].astype(np.float64) / scale, tick)
        counts['drop_ask_le_bid'] += n_le
        counts['drop_gt_50'] += n_wide
        if not valid.any():
            continue
        hrs, mods = unix_us_to_et_hm(dt_w[is_single][valid])
        for h in range(24):
            m = hrs == h
            if m.any():
                hr_hist[h] += np.bincount(sp[m], minlength=MAX_TICKS + 1)
        for name, mask in (('asia', (mods >= 1080) | (mods < 180)),
                           ('europe', (mods >= 180) & (mods < 500)),
                           ('ny_pit', (mods >= ny0) & (mods < ny1))):
            if mask.any():
                blk_hist[name] += np.bincount(sp[mask], minlength=MAX_TICKS + 1)
    return {
        'contract': contract, 'note': note, 'scale': scale,
        'window_start_utc': datetime.fromtimestamp(start_us / 1e6, tz=timezone.utc).isoformat(),
        'window_end_utc': datetime.fromtimestamp(end_us / 1e6, tz=timezone.utc).isoformat(),
        'counts': counts, 'by_hour': {str(h): hist_summary(hr_hist[h]) for h in range(24)},
        'by_block': {k: hist_summary(v) for k, v in blk_hist.items()},
    }, hr_hist, blk_hist


def run():
    selftest()
    specs = json.load(open(SPECS_PATH))['outside_panel_specs']
    out = {'roots': {}, 'caution': 'Spreads measured at trade times in full-size GC/CL; MGC/MCL books are thinner and not estimated.'}
    md = ['# Gold (GC) & Crude (CL) Quoted Spread at Trade Times', '',
          'Caution: spreads are measured at trade times in full-size GC/CL contracts (2014-2018 clean tick files). Micro contracts (MGC, MCL) did not exist in most of these years and have thinner books; micro spreads are not estimated.',
          '', '2011-2013 (and 2014 GC) have `non_tick_records > 0`; `GCQ15` (12) and `GCQ18` (67) also > 0, so nearest clean contracts in 2014-2018 were used.', '']
    for root in ('GC', 'CL'):
        tick = float(specs[root]['full']['tick'])
        pool_hr = np.zeros((24, MAX_TICKS + 1), dtype=np.int64)
        pool_blk = {k: np.zeros(MAX_TICKS + 1, dtype=np.int64) for k in ('asia', 'europe', 'ny_pit')}
        c_list = []
        for contract, note in CONTRACTS[root]:
            res, hr_h, blk_h = process_contract(root, contract, note, tick)
            c_list.append(res)
            pool_hr += hr_h
            for k in pool_blk:
                pool_blk[k] += blk_h[k]
        tot_s = sum(c['counts']['single_trades'] for c in c_list)
        tot_le = sum(c['counts']['drop_ask_le_bid'] for c in c_list)
        tot_w = sum(c['counts']['drop_gt_50'] for c in c_list)
        out['roots'][root] = {
            'tick': tick, 'contracts': c_list,
            'pooled_drops': {'single_trades': tot_s, 'drop_ask_le_bid': tot_le, 'share_ask_le_bid': round(tot_le / tot_s, 6),
                             'drop_gt_50': tot_w, 'share_gt_50': round(tot_w / tot_s, 6)},
            'pooled_by_hour': {str(h): hist_summary(pool_hr[h]) for h in range(24)},
            'pooled_by_block': {k: hist_summary(v) for k, v in pool_blk.items()},
        }
        md += [f'## {root} (tick={tick}, single_trades={tot_s:,}, dropped ask<=bid={tot_le:,} [{tot_le/tot_s:.3%}], >50t={tot_w:,} [{tot_w/tot_s:.3%}])',
               '', '| Contract | Window (UTC) | Single Trades | Dropped <=0 | Dropped >50t | Note |', '|---|---|---:|---:|---:|---|']
        for c in c_list:
            cc = c['counts']
            md.append(f"| {c['contract']} | {c['window_start_utc'][:10]}..{c['window_end_utc'][:10]} | {cc['single_trades']:,} | {cc['drop_ask_le_bid']:,} | {cc['drop_gt_50']:,} | {c['note']} |")
        md += ['', '### Pooled by Block (ET)', '| Block | Records | Median | P75 | P95 | <=1 tick | >=3 ticks |', '|---|---:|---:|---:|---:|---:|---:|']
        for b, s in out['roots'][root]['pooled_by_block'].items():
            md.append(f"| {b} | {s['records']:,} | {s['median']} | {s['p75']} | {s['p95']} | {s['share_le_1']:.3%} | {s['share_ge_3']:.3%} |")
        md += ['', '### Pooled by ET Hour', '| Hour | Records | Median | P75 | P95 | <=1 tick | >=3 ticks |', '|---:|---:|---:|---:|---:|---:|---:|']
        for h in range(24):
            s = out['roots'][root]['pooled_by_hour'][str(h)]
            md.append(f"| {h:02d} | {s['records']:,} | {s['median']} | {s['p75']} | {s['p95']} | {s['share_le_1']:.3%} | {s['share_ge_3']:.3%} |")
        md.append('')
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    json.dump(out, open(OUT_JSON, 'w'), indent=2)
    open(OUT_MD, 'w').write('\n'.join(md))
    print(f'WROTE {OUT_JSON} and {OUT_MD}')
if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['selftest', 'run'])
    args = p.parse_args()
    selftest() if args.stage == 'selftest' else run()
