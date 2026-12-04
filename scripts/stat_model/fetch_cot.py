"""CFTC Traders in Financial Futures (TFF) refresh for the Statistical Edge Model (scratch/stat_model/COT_README.md).
Downloads https://www.cftc.gov/files/dea/history/fut_fin_txt_<year>.zip for the current year (and the previous one in January) into
scratch/stat_model/cot_raw/, extracts to cot_raw/extracted/<year>/, then rebuilds cot_tff_2016_2026.parquet from ALL extracted years:
the seven series below, the same columns as the original file, availability = as_of + 7 days 18:00 ET (the CFTC keeps no historical release list;
the standard release is Friday 15:30 ET), reports dated in a government-shutdown window available only from shutdown end + 8 weeks.
--check: rebuild from the files on disk WITHOUT downloading and compare with the existing parquet (parity), writing nothing.
MF-C (Opus final review 2026-12-01): the cftc.gov zip download answers HTTP 403 to scripts, so reports newer than the newest zip come from the CFTC's
public reporting API (publicreporting.cftc.gov, dataset gpe5-46if = TFF futures only). API rows are added ONLY when, on every (series, report) they
share with the zip history, the positions columns the model reads are identical (else nothing is added and the run says why). A "COT STALE" line is
printed when the newest report is more than 10 days old.
--api-check: fetch the API from 2016 and print the parity against the zip history, writing nothing.
Usage: scratch/.venv/bin/python scripts/stat_model/fetch_cot.py [--check | --api-check]"""
import argparse
import glob
import io
import json
import os
import urllib.parse
import urllib.request
import zipfile

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
RAW = os.path.join(SM, 'cot_raw')
OUT = os.path.join(SM, 'cot_tff_2016_2026.parquet')
URL = 'https://www.cftc.gov/files/dea/history/fut_fin_txt_{y}.zip'
SERIES = {'20974+': 'NQ_CONSOL', '209742': 'NQ_EMINI', '209747': 'NQ_MICRO', '13874+': 'ES_CONSOL', '13874A': 'ES_EMINI', '13874U': 'ES_MICRO', '1170E1': 'VX'}
SHUTDOWNS = [('2018-12-22', '2019-01-25'), ('2025-10-01', '2025-11-12')]
API = 'https://publicreporting.cftc.gov/resource/gpe5-46if.json'
CORE = ['Open_Interest_All', 'Lev_Money_Positions_Long_All', 'Lev_Money_Positions_Short_All', 'Asset_Mgr_Positions_Long_All',
        'Asset_Mgr_Positions_Short_All', 'Dealer_Positions_Long_All', 'Dealer_Positions_Short_All']          # what features_bars.f_cot reads
STALE_DAYS = 10
RULE = 'as_of+7d 18:00 ET; shutdown-window reports as shutdown_end+8w (shutdown dates to verify, CFTC keeps no historical release list)'


def download(year):
    data = urllib.request.urlopen(URL.format(y=year), timeout=120).read()
    zipfile.ZipFile(io.BytesIO(data))                                  # must be a valid zip before anything is replaced
    p = os.path.join(RAW, f'fut_fin_txt_{year}.zip')
    with open(p + '.tmp', 'wb') as fh:
        fh.write(data)
    os.replace(p + '.tmp', p)
    return extract(p, year)


def extract(p, year):
    d = os.path.join(RAW, 'extracted', str(year))
    os.makedirs(d, exist_ok=True)
    with zipfile.ZipFile(p) as z:
        for m in z.namelist():
            if os.path.basename(m) != m or m.startswith('.'):
                raise SystemExit(f'unexpected member name in {p}: {m}')
            z.extract(m, d)
    return p


def _norm(c):
    c = c.lower()
    return c[:-4] if c.endswith('_all') else c


def fetch_api(since='2016-01-01'):
    """Every TFF row of the seven series from `since`, mapped to the zip's column names (columns the API lacks stay NaN)."""
    codes = ','.join(f"'{c}'" for c in SERIES)
    q = {'$where': f"cftc_contract_market_code in({codes}) AND report_date_as_yyyy_mm_dd >= '{since}T00:00:00'",
         '$order': 'report_date_as_yyyy_mm_dd', '$limit': '50000'}
    rows = json.loads(urllib.request.urlopen(API + '?' + urllib.parse.urlencode(q), timeout=120).read())
    a = pd.DataFrame(rows)
    out = pd.DataFrame({'code': a.cftc_contract_market_code.str.strip(), 'as_of_date': a.report_date_as_yyyy_mm_dd.str.slice(0, 10),
                        'Market_and_Exchange_Names': a.market_and_exchange_names})
    return out, a


def api_frame(cols, since='2016-01-01'):
    out, a = fetch_api(since)
    by = {_norm(c): c for c in cols}
    for k in a.columns:
        c = by.get(_norm(k))
        if c and c not in out.columns:
            out[c] = pd.to_numeric(a[k], errors='coerce')
    out['series'] = out.code.map(SERIES)
    return out


def api_parity(t, api):
    """Rows the zip history and the API share must agree on the CORE columns; returns (shared rows, mismatching rows)."""
    m = t.merge(api, on=['series', 'as_of_date'], suffixes=('', '_api'))
    bad = pd.Series(False, index=m.index)
    for c in CORE:
        bad |= pd.to_numeric(m[c], errors='coerce').astype(float).to_numpy() != m[c + '_api'].astype(float).to_numpy()
    return len(m), int(bad.sum())


def rebuild(cols, api=None):
    frames = []
    for f in sorted(glob.glob(os.path.join(RAW, 'extracted', '*', '*.txt'))):
        d = pd.read_csv(f, low_memory=False, dtype={'CFTC_Contract_Market_Code': str})
        d['code'] = d.CFTC_Contract_Market_Code.astype(str).str.strip()
        frames.append(d[d.code.isin(SERIES)])
    t = pd.concat(frames, ignore_index=True)
    t['series'] = t.code.map(SERIES)
    t['as_of_date'] = pd.to_datetime(t['Report_Date_as_YYYY-MM-DD']).dt.strftime('%Y-%m-%d')
    t = t.drop_duplicates(['series', 'as_of_date'], keep='last')
    if api is not None:                                              # MF-C: reports the zip does not have yet
        n_shared, n_bad = api_parity(t, api)
        if n_shared < 100 or n_bad:
            print(f'COT API NOT USED: {n_bad} of {n_shared} shared rows differ from the zip history on {CORE}')
        else:
            new = api.merge(t[['series', 'as_of_date']], on=['series', 'as_of_date'], how='left', indicator=True)
            new = new[(new._merge == 'left_only') & new.series.notna()].drop(columns='_merge')
            new = new[new.as_of_date > t.as_of_date.min()]
            print(f'COT API parity {n_shared} shared rows identical; adding {len(new)} newer rows')
            t = pd.concat([t, new], ignore_index=True)
    asof = pd.to_datetime(t.as_of_date)
    avail = asof + pd.Timedelta(days=7) + pd.Timedelta(hours=18)
    for a, b in SHUTDOWNS:
        m = (asof + pd.Timedelta(days=7) >= a) & (asof <= b)          # its normal release would fall in or after the shutdown start
        avail[m] = pd.Timestamp(b) + pd.Timedelta(weeks=8) + pd.Timedelta(hours=18)
    t['available_from_et'] = avail
    t['availability_rule'] = RULE
    t = t[[c for c in cols]] if cols else t
    return t.sort_values(['series', 'as_of_date']).reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--api-check', action='store_true')
    a = ap.parse_args()
    old = pd.read_parquet(OUT)
    if a.api_check:
        base = rebuild(list(old.columns))
        print('shared rows, mismatches:', api_parity(base, api_frame(list(old.columns))))
        return
    if a.check:
        new = rebuild(list(old.columns))
        o = old.sort_values(['series', 'as_of_date']).reset_index(drop=True)
        same = len(o) == len(new) and all((o[c].astype(str) == new[c].astype(str)).all() for c in o.columns)
        print('rows old', len(o), 'new', len(new), 'IDENTICAL' if same else 'DIFFERENT')
        if not same:
            diff = [c for c in o.columns if len(o) == len(new) and not (o[c].astype(str) == new[c].astype(str)).all()]
            print('differing columns:', diff[:10])
        return
    now = pd.Timestamp.now(tz='America/New_York')
    for y in sorted({now.year, (now - pd.Timedelta(days=21)).year}):
        try:
            print('downloaded', download(y))
        except Exception as e:                                         # the CFTC site refuses this script (HTTP 403, 2026-12-01): use a hand-saved zip
            p = os.path.join(RAW, f'fut_fin_txt_{y}.zip')
            print(f'download of {y} refused ({e}); using the zip on disk' + ('' if os.path.exists(p) else ' (none: save it from cftc.gov into cot_raw/)'))
            if os.path.exists(p):
                extract(p, y)
    try:
        api = api_frame(list(old.columns))
    except Exception as e:
        api = None
        print(f'COT API fetch failed ({e})')
    new = rebuild(list(old.columns), api)
    new.to_parquet(OUT + '.tmp', index=False)
    os.replace(OUT + '.tmp', OUT)
    age = (now.tz_localize(None).normalize() - pd.Timestamp(new.as_of_date.max())).days
    print(('COT STALE: ' if age > STALE_DAYS else '') + f'cot rows {len(new)} latest as_of {new.as_of_date.max()} ({age} days old) available from {new.available_from_et.max()}')


if __name__ == '__main__':
    main()
