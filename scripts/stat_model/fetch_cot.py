"""CFTC Traders in Financial Futures (TFF) refresh for the Statistical Edge Model (scratch/stat_model/COT_README.md).
Downloads https://www.cftc.gov/files/dea/history/fut_fin_txt_<year>.zip for the current year (and the previous one in January) into
scratch/stat_model/cot_raw/, extracts to cot_raw/extracted/<year>/, then rebuilds cot_tff_2016_2026.parquet from ALL extracted years:
the seven series below, the same columns as the original file, availability = as_of + 7 days 18:00 ET (the CFTC keeps no historical release list;
the standard release is Friday 15:30 ET), reports dated in a government-shutdown window available only from shutdown end + 8 weeks.
--check: rebuild from the files on disk WITHOUT downloading and compare with the existing parquet (parity), writing nothing.
Usage: scratch/.venv/bin/python scripts/stat_model/fetch_cot.py [--check]"""
import argparse
import glob
import io
import os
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


def rebuild(cols):
    frames = []
    for f in sorted(glob.glob(os.path.join(RAW, 'extracted', '*', '*.txt'))):
        d = pd.read_csv(f, low_memory=False, dtype={'CFTC_Contract_Market_Code': str})
        d['code'] = d.CFTC_Contract_Market_Code.astype(str).str.strip()
        frames.append(d[d.code.isin(SERIES)])
    t = pd.concat(frames, ignore_index=True)
    t['series'] = t.code.map(SERIES)
    t['as_of_date'] = pd.to_datetime(t['Report_Date_as_YYYY-MM-DD']).dt.strftime('%Y-%m-%d')
    t = t.drop_duplicates(['series', 'as_of_date'], keep='last')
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
    a = ap.parse_args()
    old = pd.read_parquet(OUT)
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
    new = rebuild(list(old.columns))
    new.to_parquet(OUT + '.tmp', index=False)
    os.replace(OUT + '.tmp', OUT)
    print('cot rows', len(new), 'latest as_of', new.as_of_date.max(), 'available from', new.available_from_et.max())


if __name__ == '__main__':
    main()
