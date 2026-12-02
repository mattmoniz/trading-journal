"""Statistical Edge Model v3-only bar features (docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md section 9).
Reads features_bars_<root>_v2.parquet + stitched_1m_<root>.parquet + events_<root>.parquet + cot_tff_2016_2026.parquet,
applies the pre-ES input bug fixes ONLY to features_bars_<root>_v3.parquet (leaving v2 files and fetch_cot.py untouched):
  1. gap_adr and open_vs_prior_value: same-contract mask on roll days (pd_rth_contract == contract)
  2. vwap_sess_slope_15: same-session & same-contract mask over the 15-bar diff
  3. COT 2023 ION Markets cyberattack delay: per-report availability overrides using CFTC actual release dates (no mask)
Usage: scratch/.venv/bin/python scripts/stat_model/features_v3_fix.py --root NQ"""
import argparse
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import features_bars as FB  # noqa: E402

# CFTC Historical Special Announcements for the Feb-Mar 2023 ION Markets ransomware delay (as_of_date -> actual release date)
ACTUAL_RELEASE_2023 = {
    '2023-01-31': '2023-02-24',
    '2023-02-07': '2023-03-03',
    '2023-02-14': '2023-03-08',
    '2023-02-21': '2023-03-10',
    '2023-02-28': '2023-03-14',
    '2023-03-07': '2023-03-16',
    '2023-03-14': '2023-03-21',
}


def f_cot_v3(ev):
    """Recompute COT features with 2023 ION per-report actual release dates (avail = max(rule, release 18:00 ET); no mask)."""
    c = pd.read_parquet(os.path.join(FB.SM, 'cot_tff_2016_2026.parquet'))
    out = pd.DataFrame(index=ev.index)
    t = ev.decision_ts.dt.tz_convert(FB.ET).dt.tz_localize(None)
    for ser, tag in (('NQ_CONSOL', 'nq'), ('ES_CONSOL', 'es'), ('VX', 'vx')):
        g = c[c.series == ser].sort_values('as_of_date').copy()
        oi = g.Open_Interest_All.astype(float)
        g['lev'] = (g.Lev_Money_Positions_Long_All - g.Lev_Money_Positions_Short_All) / oi
        g['am'] = (g.Asset_Mgr_Positions_Long_All - g.Asset_Mgr_Positions_Short_All) / oi
        g['dl'] = (g.Dealer_Positions_Long_All - g.Dealer_Positions_Short_All) / oi
        for k in ('lev', 'am', 'dl'):
            g[f'{k}_pct'] = g[k].rolling(156, min_periods=52).apply(lambda x: (x[:-1] < x[-1]).mean(), raw=True)
        g['lev_chg'] = g.lev.diff()
        g['avail'] = pd.to_datetime(g.available_from_et)
        asof_str = g.as_of_date.astype(str).str[:10]
        for asof_d, rel_d in ACTUAL_RELEASE_2023.items():
            m = asof_str == asof_d
            if m.any():
                g.loc[m, 'avail'] = np.maximum(g.loc[m, 'avail'], pd.Timestamp(f'{rel_d} 18:00:00'))
        g['asof_dt'] = pd.to_datetime(g.as_of_date)
        g = g.sort_values(['avail', 'asof_dt'], kind='mergesort')
        g = g[g['asof_dt'] >= g['asof_dt'].cummax()]
        m = pd.merge_asof(
            pd.DataFrame({'t': t.values, 'i': np.arange(len(t))}).sort_values('t'),
            g[['avail', 'lev', 'lev_pct', 'am_pct', 'dl_pct', 'lev_chg']],
            left_on='t', right_on='avail', direction='backward',
        ).sort_values('i')
        for k in ('lev', 'lev_pct', 'am_pct', 'dl_pct', 'lev_chg'):
            out[f'cot_{tag}_{k}'] = m[k].to_numpy()
    d = ev.trade_date.reset_index(drop=True)
    shut = ((d >= '2018-12-22') & (d <= '2019-03-22')) | ((d >= '2025-10-01') & (d <= '2026-01-13'))
    out.loc[shut.to_numpy(), :] = np.nan
    return out


def build(root):
    ev = pd.read_parquet(os.path.join(FB.SM, f'events_{root}.parquet'))
    fb = pd.read_parquet(os.path.join(FB.SM, f'features_bars_{root}_v2.parquet')).copy()
    if len(fb) != len(ev) or not (fb.decision_ts.values == ev.decision_ts.values).all():
        sys.exit(f'features_bars_{root}_v2 is not aligned with events_{root}')

    st = FB.load_stitched(root)
    lv = FB.prior_rth_levels(st)
    L = st[['trade_date']].join(lv, on='trade_date')
    same_pd = (L.pd_rth_contract == st.contract)
    same_s15 = st.trade_date.eq(st.trade_date.shift(15)) & st.contract.eq(st.contract.shift(15))

    ts = pd.DatetimeIndex(ev.bar_ts)
    masks = FB.at(pd.DataFrame({'same_pd': same_pd.astype(float), 'same_s15': same_s15.astype(float)}, index=st.index), ts)
    sp_ev = masks.same_pd.fillna(0.0).to_numpy() > 0.5
    s15_ev = masks.same_s15.fillna(0.0).to_numpy() > 0.5

    n_gap = int((fb['gap_adr'].notna() & ~sp_ev).sum())
    n_opv = int((fb['open_vs_prior_value'].notna() & ~sp_ev).sum())
    n_vwap = int((fb['vwap_sess_slope_15'].notna() & ~s15_ev).sum())
    fb.loc[~sp_ev, 'gap_adr'] = np.nan
    fb.loc[~sp_ev, 'open_vs_prior_value'] = np.nan
    fb.loc[~s15_ev, 'vwap_sess_slope_15'] = np.nan

    cot = f_cot_v3(ev)
    n_cot = 0
    for col in cot.columns:
        old_v = fb[col].to_numpy()
        new_v = cot[col].to_numpy(dtype=fb[col].dtype)
        n_cot = max(n_cot, int((np.nan_to_num(old_v, nan=-9999.0) != np.nan_to_num(new_v, nan=-9999.0)).sum()))
        fb[col] = new_v

    out_p = os.path.join(FB.SM, f'features_bars_{root}_v3.parquet')
    assert not os.path.islink(out_p), f'refusing to write through symlink: {out_p}'
    tmp_p = out_p + '.tmp'
    fb.to_parquet(tmp_p, index=False)
    os.replace(tmp_p, out_p)
    print(f'{root} features_bars_{root}_v3.parquet ({len(fb)} rows, {fb.shape[1]} cols): '
          f'masked gap_adr={n_gap}, open_vs_prior_value={n_opv}, vwap_sess_slope_15={n_vwap}, cot_rows_changed={n_cot}')
    return fb


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', required=True, choices=['NQ', 'ES'])
    build(ap.parse_args().root)
