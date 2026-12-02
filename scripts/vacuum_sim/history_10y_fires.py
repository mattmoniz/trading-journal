"""VACUUM_EXP (expansion) and VACUUM_EXP_TURN (turn signal) fires over the 10-year 500V cache, OUTCOME-BLIND (J184 build order step 4).

Runs the LIVE detector's own methods unchanged (hr-022): scripts/vacuum_live/shadow.py Live.load_history / Live.analyse / Live.evaluate_turn, called on
a stand-in object (Live.__new__, no tick tailer, no DB) whose attributes are the ones those methods read. The live file is not edited (VACUUM_EXP orders
are driven from its rows). Batch-only inputs:
  - shadow.PRI (the priors folder load_history reads) -> the 10-year cache; history guard: the 24 prior files must span <= 50 calendar days (the
    sealed gap, missing files), else the date is skipped (counted).
  - features.EARLY (early-close dates, scratch/early_close_dates_20261108.json covers 2023-07..2026-12 only) is extended IN MEMORY with the NYSE early
    closes from pandas_market_calendars for earlier dates; the rule reproduces the JSON exactly on its own range (checked 2026-12-02, 10 / 10).
  - ext_cut (the turn signal's top-tercile extension cut, live: the rolling 67th percentile of the last 600 prior-session Stage-1 extensions of the
    track in turn_signal_events, the explore prior below 60) is fed the replay's OWN prior Stage-1 events under that same rule.
  - ls.bar_end_utc (only used for the fired_at timestamp before the dry branch) is rebuilt from the session open + each bar's end second.
Stored fields are decision fields only (date, track, bar, direction, taken / qualified, z values, ext): no entry open, exit, P&L, MFE / MAE.
Parity: vacuum_live_events and turn_signal_events on the overlapping dates (turn 'qualified' / 'taken' can differ where the live table's short
history gives another cut than the replay's 10-year one; reported separately).
Usage: scratch/.venv/bin/python -W ignore scripts/vacuum_sim/history_10y_fires.py [--bars-dir scratch/volbars500_10y] [--to 2026-12-01]"""
import argparse
import datetime
import glob
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
spec = importlib.util.spec_from_file_location('vac_shadow_batch', os.path.join(ROOT, 'scripts', 'vacuum_live', 'shadow.py'))
SH = importlib.util.module_from_spec(spec)
sys.modules['vac_shadow_batch'] = SH
spec.loader.exec_module(SH)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import store  # noqa: E402

Fm = SH.Fm
MAX_HISTORY_SPAN_DAYS = 50


class _JsonNumpySafe:
    """LIVE BUG (found 2026-12-02): evaluate_turn's decision hash json.dumps a numpy bool whenever a Globex turn event qualifies
    (`TS.qualifies(...) and (tr == 'RTH' or en[a] >= 1800.0)` returns np.bool_), so live crashes there on every pass for the rest of that session
    (shadow.log TURN_ERROR; 0 qualified GBX rows ever). The batch runs the rule as intended: this shim, bound only to the batch's copy of shadow.py,
    converts numpy scalars inside the hash (the hash is not stored). Live is unchanged until the user's go on the one-word fix."""
    @staticmethod
    def dumps(o, **k):
        return json.dumps(o, default=lambda x: x.item() if hasattr(x, 'item') else str(x), **k)


SH.json = _JsonNumpySafe
OUT_DIR = os.path.join(ROOT, 'scratch', 'vacuum_10y')


def nyse_early_closes(start, end):
    import pandas_market_calendars as pmc
    s = pmc.get_calendar('NYSE').schedule(start_date=start, end_date=end)
    cl = s.market_close.dt.tz_convert('America/New_York')
    return {d.date().isoformat() for d, c in cl.items() if (c.hour, c.minute) < (16, 0)}


class _LS:
    def __init__(self, bar_end_utc):
        self.bar_end_utc = bar_end_utc


def stand_in(prior67):
    o = SH.Live.__new__(SH.Live)
    o.once_date = None            # live's prior requirement (K_PRIOR sessions), not the 15-session replay-test allowance
    o.dry_out = 'batch'
    o.dry = []
    o.conn = None
    o.tstored, o.tqual, o.stored3 = {}, set(), {}
    o.prior67 = prior67
    o.first_eval = True
    return o


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bars-dir', default=os.path.join(ROOT, 'scratch', 'volbars500_10y'))
    ap.add_argument('--to', default='2026-12-01')
    ap.add_argument('--out-dir', default=OUT_DIR)
    a = ap.parse_args()
    SH.PRI = a.bars_dir
    first_json = min(Fm.EARLY) if Fm.EARLY else '9999'
    added = {d for d in nyse_early_closes('2016-01-01', a.to) if d < first_json}
    Fm.EARLY |= added
    prior67 = json.load(open(os.path.join(ROOT, 'scratch', 'vacuum_sim_20261108', 'turn_ext_prior.json')))['pct67']
    man = pd.read_csv(os.path.join(a.bars_dir, 'manifest.csv')) if os.path.exists(os.path.join(a.bars_dir, 'manifest.csv')) else pd.DataFrame(columns=['date', 'live_comparable'])
    comparable = dict(zip(man['date'], man['live_comparable'].astype(bool)))
    files = sorted(glob.glob(os.path.join(a.bars_dir, '*.bars.tsv')))
    dates = [os.path.basename(f)[:10] for f in files if os.path.basename(f)[:10] <= a.to]
    s1_hist = {'RTH': [], 'GBX': []}
    exp_rows, turn_rows = [], []
    skipped = dict(history_gap=0, no_priors=0, empty=0)
    o = stand_in(prior67)
    o.ext_cut = lambda tr: ((float(np.percentile(s1_hist[tr][-600:], 67)), 'rolling') if len(s1_hist[tr]) >= 60 else (o.prior67.get(tr), 'explore-prior'))
    for k, d in enumerate(dates):
        prior_files = [x for x in files if os.path.basename(x)[:10] < d][-24:]
        if len(prior_files) < 24 or (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(os.path.basename(prior_files[0])[:10])).days > MAX_HISTORY_SPAN_DAYS:
            skipped['history_gap'] += 1
            continue
        S = Fm.load_full(os.path.join(a.bars_dir, f'{d}.bars.tsv'))
        if S is None:
            skipped['empty'] += 1
            continue
        o.d = d
        o.tstored, o.tqual, o.dry = {}, set(), []
        SH.Live.load_history(o, d)
        o.arrays = (lambda S_=S: S_)
        r = SH.Live.analyse(o)
        if r is None:
            skipped['no_priors'] += 1
            continue
        P, F, n0 = r['P'], r['F'], r['n0']
        for e in r['ev']:
            i = e['a']
            exp_rows.append(dict(date=d, track=e['tr'], bar_idx=e['k'], dir=e['dr'], taken=bool(e['taken']), bar_end_sec=float(P['en'][i]), signal_close=float(P['c'][i]),
                                 zroc=float(F['zroc'][i]), roc10=float(F['roc'][i]), etr=float(r['etr'][i]), **{f'ctx_{x}': v for x, v in e['ctx'].items()}))
        open_s = store.session_open_utc_us(d) / 1e6
        o.ls = _LS([datetime.datetime.fromtimestamp(open_s + float(x), tz=datetime.timezone.utc) for x in S['en']])
        cuts = {tr: o.ext_cut(tr)[0] for tr in ('RTH', 'GBX')}
        SH.Live.evaluate_turn(o, r)
        for t in o.dry:
            if not t.get('turn'):
                continue
            turn_rows.append(dict(date=d, track=t['track'], bar_idx=t['bar'], kind=t['kind'], dir=t['dir'], t=t['t'], ext_adr=t['ext'], linked=t['linked'], held=t['held'],
                                  qualified=bool(t['qualified']), taken=bool(t['taken']), ext_cut=cuts[t['track']]))
            if t['kind'] in ('S1_CLUSTER', 'S1_SPIKE') and t['ext'] is not None:
                s1_hist[t['track']].append(float(t['ext']))
        if (k + 1) % 250 == 0:
            print(f'  {k + 1}/{len(dates)} ({d}) expansion {len(exp_rows)} turn {len(turn_rows)}', flush=True)
    os.makedirs(a.out_dir, exist_ok=True)
    ex = pd.DataFrame(exp_rows)
    tu = pd.DataFrame(turn_rows)
    for df in (ex, tu):
        if len(df):
            df['live_comparable'] = df['date'].map(comparable).fillna(False).astype(bool)
    for name, df in (('expansion_fires.parquet', ex), ('turn_fires.parquet', tu)):
        p = os.path.join(a.out_dir, name)
        df.to_parquet(p + '.tmp', index=False)
        os.replace(p + '.tmp', p)
    print(f'{len(dates)} dates; skipped {skipped}; early closes added in memory: {len(added)}; expansion {len(ex)} turn {len(tu)} -> {a.out_dir}')
    print('COUNTS ONLY (no outcomes):')
    if len(ex):
        print(ex.assign(year=ex.date.str.slice(0, 4)).groupby(['year', 'track']).agg(n=('dir', 'size'), taken=('taken', 'sum'), sessions=('date', 'nunique'),
                                                                                    long=('dir', lambda x: int((x == 1).sum()))).to_string())
    if len(tu):
        print(tu.assign(year=tu.date.str.slice(0, 4)).groupby(['year', 'track']).agg(n=('dir', 'size'), qualified=('qualified', 'sum'), taken=('taken', 'sum')).to_string())
    print('LIVE PARITY:')
    print(json.dumps(parity(ex, tu), indent=1, default=str))


def parity(ex, tu):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'amt_tell_live'))
    import persist
    cur = persist.connect().cursor()
    cur.execute("SELECT trade_date::text, track, bar_idx, direction, taken FROM vacuum_live_events ORDER BY 1, 2, 3")
    le = pd.DataFrame(cur.fetchall(), columns=['date', 'track', 'bar_idx', 'dir', 'taken_live'])
    cur.execute("SELECT trade_date::text, track, bar_idx, kind, direction, qualified, taken, ext_cut::float FROM turn_signal_events ORDER BY 1, 2, 3")
    lt = pd.DataFrame(cur.fetchall(), columns=['date', 'track', 'bar_idx', 'kind', 'dir', 'qualified_live', 'taken_live', 'ext_cut_live'])
    out = {}
    for name, rep, live, key in (('expansion', ex, le, ['date', 'track', 'bar_idx', 'dir']), ('turn', tu, lt, ['date', 'track', 'bar_idx', 'kind', 'dir'])):
        if not len(rep) or not len(live):
            out[name] = 'no rows'
            continue
        days = sorted(set(rep['date']) & set(live['date']))
        x, y = rep[rep['date'].isin(days)], live[live['date'].isin(days)]
        m = x.merge(y, on=key, how='outer', indicator=True)
        both = m[m['_merge'] == 'both']
        o = dict(days=len(days), replay=int(len(x)), live=int(len(y)), matched=int(len(both)), only_replay=int((m['_merge'] == 'left_only').sum()),
                 only_live=int((m['_merge'] == 'right_only').sum()), taken_equal=float((both['taken'] == both['taken_live']).mean()) if len(both) else None,
                 mismatch_days=m[m['_merge'] != 'both']['date'].value_counts().head(10).to_dict())
        if name == 'turn' and len(both):
            o['qualified_equal'] = float((both['qualified'] == both['qualified_live']).mean())
        out[name] = o
    return out


if __name__ == '__main__':
    main()
