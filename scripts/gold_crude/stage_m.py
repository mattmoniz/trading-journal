"""Row 482: GOLD'S FROZEN MONTHLY-LEVEL RULE, UNCHANGED, ON FIVE OTHER MARKETS (NQ, ES, RTY, ZN, 6E). Prereg docs/GOLD_RULE_OTHER_MARKETS_PREREG_20261213.md.
The rule is row 392 stage E's (stage H's lead): the first pit-hours touch in a calendar month of one of that month's seven levels (monthly pivot, R1/S1, R2/S2,
prior month high / low, from the front contract's own prior-month bars), kept when the level had not traded at any hour earlier in the month; trade WITH the move,
entry at the touch minute's close, exit at the last pit minute's close, one micro, net of cost. Built from stage H's OWN functions (calc_seven, period_hlc,
scan_touches, daily_from_bars; stage C's build_grid; stage E's to_trades / test / beside / describe) (hr-022). Only the per-market session, settlement minute,
dollars and dates are new, all frozen in the prereg.
Stages:
  selftest          synthetic: spec / cost arithmetic, the tick snap, the session flags, Holm over five, a +30 market passes and zeros do not
  check             ALREADY-READ GOLD / CRUDE YEARS ONLY: this file's composer must reproduce stage H's saved discovery rows (gold 130 / 81 fresh..., crude)
                    and stage E's saved confirm trades row for row; then the PRECISION AUDIT of row 392 (bars snapped to the tick grid, described);
                    pre-flight of the five new markets by contract NAME only (no bar read); power from gold's confirm day sums. Stores the code hash (cv-111).
  run --user-go W   the ONE look on the five markets (EXPLORE window, 5 counted tests, Holm 0.10), refused without the user's words, without a passing check of
                    this exact code, or if a result exists. Also DESCRIBES the months after the sealed window (2026-08..latest, all seven markets, no test).
Never reads: the sealed window 2025-05-17..2026-06-14, any bar before each market's vault date.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_m.py <selftest|check|run> [--user-go "..."]"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from math import sqrt

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import stage_ab, stage_c, stage_e, stage_h  # noqa: E402
import validate as VAL  # noqa: E402
from stage_ab import clock, off  # noqa: E402
from stage_c import build_grid  # noqa: E402
from stage_d import round_tick  # noqa: E402
from stage_h import M_LEVELS, calc_seven, daily_from_bars, period_hlc, scan_touches  # noqa: E402

FAMILY = CLAIM = 'gold_rule_other_markets_20261213'
SCRIPT, PREREG = 'scripts/gold_crude/stage_m.py', 'docs/GOLD_RULE_OTHER_MARKETS_PREREG_20261213.md'
SC, ET = stage_h.MAIN_SC, 'America/New_York'
OUT = f'{REPO}/scratch/gold_crude/stage_m'
CHECK, RESULT = f'{OUT}/check.json', f'{OUT}/result.json'
SAVED_H, SAVED_E = f'{REPO}/reports/gold_crude_stage_h_2026-12-08.json', f'{REPO}/scratch/gold_crude/stage_e'
ALPHA = 0.10
ROOTS = ('NQ', 'ES', 'RTY', 'ZN', '6E')
NAME = {'NQ': 'Nasdaq (MNQ)', 'ES': 'S&P (MES)', 'RTY': 'Russell (M2K)', 'ZN': '10-year note (1/10 ZN)', '6E': 'euro (M6E)', 'GC': 'gold (MGC)', 'CL': 'crude (MCL)'}
# Frozen per market (prereg section 2): pit session = the old open-outcry / cash hours, ET; the settlement minute = the pit end; vault date (panel.py VAULT_BEFORE);
# first counted month = the month after the first full calendar month on or after the vault date.
CFG = {'NQ': dict(pit=((9, 30), (16, 0)), vault='2016-09-09', rep='2016-11-01'), 'ES': dict(pit=((9, 30), (16, 0)), vault='2016-09-09', rep='2016-11-01'),
       'RTY': dict(pit=((9, 30), (16, 0)), vault='2017-06-08', rep='2017-08-01'), 'ZN': dict(pit=((8, 20), (15, 0)), vault='2016-08-26', rep='2016-10-01'),
       '6E': dict(pit=((8, 20), (15, 0)), vault='2016-09-16', rep='2016-11-01')}
MAIN_END = pd.Timestamp('2025-05-16')                       # the day before the sealed window
MAIN_TS_HI = pd.Timestamp('2025-05-17', tz='UTC')           # 2025-05-16 is a Friday; nothing trades between its 17:00 ET close and this
RECENT_D0, RECENT_REP = pd.Timestamp('2026-06-15'), pd.Timestamp('2026-08-01')   # after the sealed window; August = first month whose levels use no sealed bar
SEALED = (pd.Timestamp('2025-05-17'), pd.Timestamp('2026-06-14'))
FROZEN_COST = {'NQ': 3.0, 'ES': 4.5, 'RTY': 3.0, 'ZN': 5.125, '6E': 4.5}
CODE = [f'{REPO}/scripts/gold_crude/{f}' for f in ('stage_m.py', 'stage_e.py', 'stage_h.py', 'stage_d.py', 'stage_c.py', 'stage_ab.py')] + [f'{REPO}/scripts/quant/validate.py', f'{REPO}/scripts/quant/contract_specs.json']


def file_hash():
    h = hashlib.sha256()
    for p in CODE:
        h.update(open(p, 'rb').read())
    return h.hexdigest()


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def session_start_utc(day):
    """The first instant of trade date `day` (18:00 ET the evening before), in UTC."""
    return (pd.Timestamp(day).tz_localize(ET) - pd.Timedelta(hours=6)).tz_convert('UTC')


def spec_m(root):
    """Dollars and cost for the new markets (prereg 2.4): the micro's dollars a point on the full contract's prices; cost = 2 micro ticks + the micro's $2 round
    trip (contract_specs.json `commission_rt_usd`; the house MNQ convention, hr-005). ZN has no micro: 1/10 of ZN's dollars. Levels round to the full contract's tick."""
    if root in ('GC', 'CL'):
        return stage_ab.spec(root)
    r = stage_ab.SPEC['roots'][root]; mi = r['micro']
    usd = r['full']['usd_per_point'] / 10 if root == 'ZN' else mi['usd_per_point']
    tick_usd = (r['full']['tick'] if root == 'ZN' else mi['tick']) * usd
    return dict(tick=r['full']['tick'], usd=usd, tick_usd=tick_usd, cost=round(2 * tick_usd + mi['commission_rt_usd'], 6))


def pit_and_settle(root):
    if root in ('GC', 'CL'):
        p0, p1 = next((a, b) for name, a, b in stage_c.C2_BLOCKS[root] if name == 'pit')
        return p0, p1, (off(13, 30) if root == 'GC' else off(14, 30))       # stage H's own settle minutes
    (h0, m0), (h1, m1) = CFG[root]['pit']
    return off(h0, m0), off(h1, m1), off(h1, m1)


def sessions_m(root, d, d0, d1):
    """stage_ab.sessions, unchanged in its flags, with the roll rows limited to [d0, d1] BEFORE the per-year median of bars (stage_ab.sessions takes the median over
    every roll row up to its CUT, so years partly outside the loaded bars got a median near zero; it touched only stage H's warm-up month)."""
    r = pd.read_parquet(f'{SC}/roll_{root}.parquet', filters=[('trade_date', '>=', d0), ('trade_date', '<=', d1)])
    assert r.trade_date.min() >= d0 and r.trade_date.max() <= d1
    r['year'] = r.trade_date.dt.year; r['bars'] = r.trade_date.map(d.trade_date.value_counts()).fillna(0).astype(int)
    r['med'] = r.groupby('year').bars.transform('median'); r['low_bars'] = r.bars < r.med / 2
    r['usable'] = ~r.thin_front & r.front_has_bars & ~r.roll & ~r.low_bars
    return r


def snap(df, tick, cols):
    for k in cols:
        df[k] = round_tick(df[k].to_numpy(np.float64), tick)
    return df


def contracts_daily(contracts, settle_off, ts_lo, ts_hi, tick, snapped):
    """stage_h.load_contracts_daily for any window: the same per-contract daily table (stage_h.daily_from_bars), the read bounded on both sides."""
    out = {}
    for con in sorted(set(contracts)):
        f = [('ts_utc', '<', ts_hi)] + ([('ts_utc', '>=', ts_lo)] if ts_lo is not None else [])
        b = pd.read_parquet(f'{SC}/bars_1m/{con}.parquet', columns=['high', 'low', 'close'], filters=f)
        assert b.index.max() < ts_hi and (ts_lo is None or b.index.min() >= ts_lo), f'{con}: a bar outside the read window'
        out[con] = daily_from_bars(snap(b, tick, ('high', 'low', 'close')) if snapped else b, settle_off)
    return out


def first_touches(root, d0, rep, d1, ts_lo, ts_hi, snapped):
    """Stage H's monthly first touches (its process_market, monthly family, real levels only; no pseudo levels, no summary tables) for any market and window.
    Returns stage H's row frame (u, level, k, s, tbp, rej_close, ...), the grid dates, the 20-day range, counts."""
    sp = spec_m(root); pit0, pit1, settle_off = pit_and_settle(root)
    cols = ['open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date']
    d = pd.read_parquet(f'{SC}/stitched_1m_{root}.parquet', columns=cols, filters=[('trade_date', '>=', d0), ('trade_date', '<=', d1)])
    assert d.trade_date.min() >= d0 and d.trade_date.max() <= d1
    assert not ((d.trade_date >= SEALED[0]) & (d.trade_date <= SEALED[1])).any(), 'a sealed-window bar was loaded'
    if ts_lo is not None:
        assert d.index.min() >= ts_lo, f'{root}: a bar before the vault boundary'
    if snapped:
        d = snap(d, sp['tick'], ('open', 'high', 'low', 'close'))
    r = sessions_m(root, d, d0, d1)
    _, of = clock(d.index)
    sel = d.trade_date.isin(r.trade_date[r.usable]).to_numpy() & (of < 1380)
    g = build_grid(d.trade_date.to_numpy('datetime64[D]')[sel], of[sel], *(d[k].to_numpy()[sel] for k in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')))
    del d, sel, of
    dates = g['dates']; rmap = r.set_index('trade_date')['contract']; contracts = [rmap[dt] for dt in dates]
    cdaily = contracts_daily([contracts[u] for u, dt in enumerate(dates) if dt >= rep], settle_off, ts_lo, ts_hi, sp['tick'], snapped)
    groups = {}
    for u, dt in enumerate(dates):
        if dt >= rep:
            groups.setdefault((dt.year, dt.month, contracts[u]), []).append(u)
    counts = dict(groups=0, with_levels=0, lt_min_days=0, missing_settle_close=0, nan_adr20=0)
    rows = []
    for gk, u_list in groups.items():
        counts['groups'] += 1
        hlc, why = period_hlc(cdaily[gk[2]], dates[u_list[0]], False, 12)
        if why:
            counts[why] += 1; continue
        if np.isnan(g['adr20'][u_list[0]]) or g['adr20'][u_list[0]] <= 0:
            counts['nan_adr20'] += 1; continue
        counts['with_levels'] += 1
        piv = calc_seven(*hlc, sp['tick'], 'M')
        for lname in M_LEVELS:
            f_row, _ = scan_touches(u_list, piv[lname], g, pit0, pit1, len(dates), contracts, lname)
            if f_row is not None:
                rows.append(f_row)
    df = pd.DataFrame(rows).sort_values(['u', 'k', 'level']).reset_index(drop=True) if rows else pd.DataFrame(columns=['u', 'level', 'k', 's', 'tbp', 'rej_close'])
    return df, dates, g['adr20'], sp, counts


def trades_for(root, d0, rep, d1, ts_lo, ts_hi, snapped):
    rows, dates, adr20, sp, counts = first_touches(root, d0, rep, d1, ts_lo, ts_hi, snapped)
    T = stage_e.to_trades(rows, dates, sp, rep, d1)
    if len(T):
        T['adr_share'] = T.pts.to_numpy() / adr20[rows.sort_values(['u', 'k', 'level'])['u'].to_numpy()]   # pts in the day's 20-day range (described pooling only)
    return T, sp, counts


def main_window(root):
    c = CFG[root]; vault = pd.Timestamp(c['vault'])
    return dict(d0=vault, rep=pd.Timestamp(c['rep']), d1=MAIN_END, ts_lo=session_start_utc(vault), ts_hi=MAIN_TS_HI)


def recent_window(root):
    return dict(d0=RECENT_D0, rep=RECENT_REP, d1=pd.Timestamp('2026-12-31'), ts_lo=session_start_utc(RECENT_D0), ts_hi=pd.Timestamp('2027-01-01', tz='UTC'))


def evaluate_m(trades):
    """The five counted tests (fresh levels; stage E's own test / beside / describe), Holm at 0.10; FRAGILE as in stage E."""
    out = {}
    for root in ROOTS:
        T = trades[root]; F = T[T.fresh].reset_index(drop=True)
        out[root] = dict(test=stage_e.test(F), beside=stage_e.beside(F), fresh=stage_e.describe(F), not_fresh=stage_e.describe(T[~T.fresh].reset_index(drop=True)))
    ps = [out[r]['test']['p'] for r in ROOTS]; adj = VAL.holm(ps) if all(np.isfinite(ps)) else [float('nan')] * len(ROOTS)
    for r, a in zip(ROOTS, adj):
        t = out[r]['test']; t['holm_p'] = float(a); t['confirmed'] = bool(np.isfinite(a) and a <= ALPHA)
        t['fragile'] = bool(t['confirmed'] and not out[r]['fresh'].get('net_a_day_without_3_best_days', float('nan')) > 0)
        t['verdict'] = ('CONFIRMED, FRAGILE' if t['fragile'] else 'CONFIRMED') if t['confirmed'] else 'NOT CONFIRMED'
    return out


def pooled_described(trades, roots):
    """DESCRIBED only: every market's fresh trades in units of that day's 20-day range, summed per day across markets."""
    P = pd.concat([trades[r].loc[trades[r].fresh, ['date', 'adr_share']].assign(root=r) for r in roots if len(trades[r])], ignore_index=True)
    if not len(P):
        return {}
    x = P.groupby('date').adr_share.sum().to_numpy(float)
    return dict(markets=list(roots), trades=int(len(P)), days=int(len(x)), mean_trade_adr=float(P.adr_share.mean()), mean_day_adr=float(x.mean()),
                p_described=VAL.stationary_boot_p(x) if len(x) >= 10 else float('nan'), ci90=VAL.block_ci(x, 0.90) if len(x) >= 10 else [float('nan')] * 2)


def show(res, roots, title):
    print(f'\n=== {title} ===')
    for r in roots:
        t, d = res[r]['test'], res[r]['fresh']
        if not d['trades']:
            print(f'{NAME[r]}: no trades'); continue
        print(f"{NAME[r]}: {d['trades']} trades on {d['days']} days ({d.get('trades_a_year')} a year) | gross {d['gross_a_trade']:+.2f}, NET {d['net_a_trade']:+.2f} a trade | "
              f"day-sum mean {t['mean_day']:+.2f}, 90% {t['ci90'][0]:+.2f}..{t['ci90'][1]:+.2f}, one-sided p {t['p']:.4f}, Holm {t.get('holm_p', float('nan')):.4f} -> {t.get('verdict', 'described')}")
        print(f"   median {d['median_net']:+.1f}, winners {d['winners']:.0%}, sd {d['sd']:.0f}; halves {d['first_half']['net']:+.1f} ({d['first_half']['n']}) / {d['second_half']['net']:+.1f} ({d['second_half']['n']}); "
              f"longs {d['longs']['net']:+.1f} ({d['longs']['n']}), shorts {d['shorts']['net']:+.1f} ({d['shorts']['n']}); best {d['best']:+.0f}, worst {d['worst']:+.0f}; "
              f"without the 3 best trades {d['net_without_3_best_trades']:+.1f}, without the 3 best days {d['net_a_day_without_3_best_days']:+.1f} a day; deepest drop {d['deepest_drop']:+.0f}")
        print('   by year: ' + ', '.join(f"{y} {v['net']:+.0f} ({v['n']})" for y, v in d['by_year'].items()))
        b = res[r].get('beside') or {}
        if b:
            print(f"   beside the test (described): HAC t {b['hac_t']:+.2f} (p {b['hac_p']:.4f}); positive days {b['positive_days']} of {b['days']} (sign p {b['sign_p']:.4f}); Wilcoxon p {b['wilcoxon_p']:.4f}; "
                  f"{b['months']} months, mean {b['month_sum_mean']:+.1f} a month (t p {b['month_t_p']:.4f}); biggest day = {b['biggest_day_share']:.0%} of the total")
        nf = res[r]['not_fresh']
        print(f"   level already traded that month: {nf['trades']} trades, net {nf.get('net_a_trade', float('nan')):+.2f}")


def selftest():
    assert {r: spec_m(r)['cost'] for r in ROOTS} == FROZEN_COST, {r: spec_m(r)['cost'] for r in ROOTS}
    assert spec_m('NQ')['usd'] == 2 and spec_m('ES')['usd'] == 5 and spec_m('RTY')['usd'] == 5 and spec_m('ZN')['usd'] == 100 and spec_m('6E')['usd'] == 12500
    assert spec_m('GC')['cost'] == 3.6 and spec_m('CL')['cost'] == 3.0
    assert pit_and_settle('NQ') == (off(9, 30), off(16, 0), off(16, 0)) == (930, 1320, 1320) and pit_and_settle('ZN') == (860, 1260, 1260)
    assert pit_and_settle('GC') == (off(8, 20), off(13, 30), off(13, 30)) and pit_and_settle('CL') == (off(9, 0), off(14, 30), off(14, 30))
    assert str(session_start_utc('2016-09-09')) == '2016-09-08 22:00:00+00:00' and str(session_start_utc('2026-06-15')) == '2026-06-14 22:00:00+00:00'
    h = pd.DataFrame({'high': np.float32([1300.1, 1.0438]).astype(np.float64)})
    assert h.high.iloc[0] < 1300.1 and snap(h.copy(), 0.1, ('high',)).high.iloc[0] == 1300.1, 'a float32 high one hair under the level reaches it once snapped'
    assert snap(h.copy(), 0.00005, ('high',)).high.iloc[1] == 1.0438
    for r in ROOTS:
        w = main_window(r); assert w['ts_lo'] == session_start_utc(CFG[r]['vault']) and w['rep'] >= w['d0'] + pd.Timedelta(days=35) and w['d1'] < SEALED[0]
    assert RECENT_D0 > SEALED[1] and RECENT_REP.month == RECENT_D0.month + 2
    rng = np.random.default_rng(7); d = pd.bdate_range('2017-01-02', periods=500)
    mk = lambda mu: pd.DataFrame(dict(date=d, level='MP', side=1, fresh=True, k=900, pts=0.0, gross=rng.normal(mu + 3.0, 80, 500))).assign(net=lambda t: t.gross - 3.0)
    res = evaluate_m({'NQ': mk(30.0), 'ES': mk(0.0), 'RTY': mk(0.0), 'ZN': mk(0.0), '6E': mk(0.0)})
    assert res['NQ']['test']['confirmed'] and not any(res[r]['test']['confirmed'] for r in ('ES', 'RTY', 'ZN', '6E')), 'a +30 market passes Holm over five, zeros do not'
    assert np.allclose(VAL.holm([0.01, 0.5, 0.5, 0.5, 0.5]), [0.05, 1, 1, 1, 1]) or VAL.holm([0.01, 0.5, 0.5, 0.5, 0.5])[0] == 0.05
    print('stage_m selftest PASSED')


def preflight_new():
    """The five markets' windows by contract NAME only (roll file, no bar, no price): every front contract's bar file exists, the dollars / costs are the frozen ones."""
    out = {}
    for root in ROOTS:
        w = main_window(root)
        r = pd.read_parquet(f'{SC}/roll_{root}.parquet', columns=['trade_date', 'contract'], filters=[('trade_date', '>=', w['d0']), ('trade_date', '<=', w['d1'])])
        cons = sorted(set(r.contract)); gone = [c for c in cons if not os.path.exists(f'{SC}/bars_1m/{c}.parquet')]
        assert not gone and r.trade_date.max() <= MAIN_END, f'{root}: bar files missing {gone}'
        rr = pd.read_parquet(f'{SC}/roll_{root}.parquet', columns=['trade_date', 'contract'], filters=[('trade_date', '>=', RECENT_D0)])
        out[root] = dict(sessions=int(len(r)), contracts=len(cons), first=str(w['rep'].date()), recent_sessions=int(len(rr)), recent_last=str(rr.trade_date.max().date()), cost=spec_m(root)['cost'])
    return out


def check():
    os.makedirs(OUT, exist_ok=True); mk = f'{OUT}/look_check.txt'
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(dict(family=FAMILY, dataWindow='GC + CL 2010-12..2025-05-16 stitched 1-min bars (row 392 discovery + confirm, both already read)', kind='EXPLORE', tests=0,
                                              label='Row 482 check (cv-111): the stage M composer reproduces stage H discovery + stage E confirm rows; precision audit of row 392 (tick-snapped bars, described)',
                                              script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_check1', notes={'equality_check': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    print('pre-flight of the five markets (contract names only, no bar read):', json.dumps(preflight_new()), flush=True)
    saved = json.load(open(SAVED_H)); ok = True; audit = {}
    disc = dict(d0=stage_c.D0, rep=stage_c.D_REP, d1=stage_c.D1, ts_lo=None, ts_hi=stage_h.TS_MAX)
    conf = dict(d0=stage_e.C_D0, rep=stage_e.C_REP, d1=stage_e.C_D1, ts_lo=None, ts_hi=stage_e.C_TS_MAX)
    for root in ('GC', 'CL'):
        T, sp, _ = trades_for(root, snapped=False, **disc); F = T[T.fresh]
        want = {r['cut']: r for r in saved['markets'][root]['h2'] if r['h'] == 'close'}
        for cut, sub in (('all_7_pooled', T), ('no_outside_pit_before', F)):
            w = want[cut]; same = len(sub) == w['raw_real_events'] and abs(-sub.gross.mean() - w['raw_real_usd']) < 1e-6; ok &= same
            print(f"{root} discovery {cut}: {len(sub)} trades, with the move {sub.gross.mean():+.3f} | stage H saved {w['raw_real_events']}, {-w['raw_real_usd']:+.3f}: {same}", flush=True)
        C, _, _ = trades_for(root, snapped=False, **conf); E = pd.read_parquet(f'{SAVED_E}/trades_{root}.parquet')
        cols = ['date', 'level', 'side', 'fresh', 'k', 'pts']
        same = len(C) == len(E) and all(np.array_equal(C[c].to_numpy(), E[c].to_numpy()) if c != 'pts' else np.allclose(C[c], E[c], atol=1e-9) for c in cols); ok &= same
        print(f'{root} confirm 2019-01..2025-05-16: {len(C)} trades vs stage E saved {len(E)}, row for row equal: {same}', flush=True)
        # PRECISION AUDIT (described): the same rule with the bars snapped to the tick grid, both windows (already read)
        for wname, w, base in (('discovery', disc, F), ('confirm', conf, C[C.fresh])):
            S, _, _ = trades_for(root, snapped=True, **w); SF = S[S.fresh].reset_index(drop=True)
            te = stage_e.test(SF); key = ['date', 'level']
            lost = base.merge(SF[key], on=key, how='left', indicator=True).query("_merge == 'left_only'"); new = SF.merge(base[key], on=key, how='left', indicator=True).query("_merge == 'left_only'")
            audit[f'{root}_{wname}'] = dict(raw_trades=int(len(base)), raw_net=float(base.net.mean()), snapped_trades=int(len(SF)), snapped_net=float(SF.net.mean()),
                                            snapped_mean_day=te['mean_day'], snapped_p=te['p'], snapped_ci90=te['ci90'], dropped=int(len(lost)), dropped_net=float(lost.net.mean()) if len(lost) else float('nan'),
                                            added=int(len(new)), added_net=float(new.net.mean()) if len(new) else float('nan'))
            a = audit[f'{root}_{wname}']
            print(f"   PRECISION AUDIT {root} {wname} fresh: raw {a['raw_trades']} trades net {a['raw_net']:+.2f} | snapped {a['snapped_trades']} net {a['snapped_net']:+.2f} "
                  f"(day mean {te['mean_day']:+.2f}, p {te['p']:.4f}) | trades only in raw {a['dropped']} (net {a['dropped_net']:+.2f}), only in snapped {a['added']} (net {a['added_net']:+.2f})", flush=True)
    # power for the five, from gold's CONFIRM day sums (raw rule, the confirmed figure), at 18 event days a year
    x = stage_e.day_sums(pd.read_parquet(f'{SAVED_E}/trades_GC.parquet').query('fresh')).to_numpy(float); es = x.mean() / x.std(ddof=1); power = {}
    from scipy.stats import norm
    for root in ROOTS:
        w = main_window(root); n = 18 * (w['d1'] - w['rep']).days / 365.25; z = es * sqrt(n)
        power[root] = dict(days_expected=round(n), effect_sd=es, **{f'pass_{lab}_{a}': float(norm.cdf(f * z - norm.ppf(1 - a))) for lab, f in (('gold', 1.0), ('half', 0.5)) for a in (0.02, 0.10)})
        print(f"power {root}: ~{n:.0f} event days; if the effect (in sd) equals gold's confirmed {es:.3f}: pass at 0.02 (Holm's first) {power[root]['pass_gold_0.02']:.0%}, at 0.10 {power[root]['pass_gold_0.1']:.0%}; "
              f"if half: {power[root]['pass_half_0.02']:.0%} / {power[root]['pass_half_0.1']:.0%}", flush=True)
    print('check', 'PASSED (equality on already-read gold / crude years)' if ok else 'FAILED', flush=True)
    json.dump(dict(passed=bool(ok), hash=file_hash() if ok else None, at=pd.Timestamp.now().isoformat(), audit=audit, power=power), open(CHECK, 'w'), indent=1, default=float)
    sys.exit(0 if ok else 1)


def run(user_go):
    os.makedirs(OUT, exist_ok=True); mk = f'{OUT}/look_run.txt'
    if os.path.exists(RESULT):
        sys.exit('refused: the look was already taken (' + RESULT + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    ok = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if not ok.get('passed') or ok.get('hash') != file_hash():
        sys.exit('refused: run the separate `check` stage on this exact code first (cv-111)')
    print('pre-flight (contract names only):', json.dumps(preflight_new()), flush=True)
    if os.path.exists(mk):
        print('resuming under', open(mk).read().strip(), flush=True)
    else:
        a = log_look(dict(family=FAMILY, dataWindow='NQ/ES/6E 2016-09..2025-05-16, ZN 2016-08.., RTY 2017-06..; plus 2026-06-15..latest described (all 7 markets); stitched 1-min bars',
                          kind='EXPLORE', tests=5, label="Row 482: gold's frozen fresh monthly level, with the move to the pit close, on NQ/ES/RTY/ZN/6E; 5 one-sided tests, Holm 0.10",
                          script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes={'user_go': user_go, 'code_sha256': file_hash(), 'alpha': ALPHA}))
        open(mk, 'w').write(f'look {a}\n'); print(open(mk).read().strip(), flush=True)
    trades, counts = {}, {}
    for root in ROOTS:
        trades[root], _, counts[root] = trades_for(root, snapped=True, **main_window(root)); trades[root].to_parquet(f'{OUT}/trades_{root}.parquet', index=False)
    res = evaluate_m(trades); show(res, ROOTS, 'THE LOOK: main window, each market from its first clean month to 2025-05-16')
    pooled = dict(all_five=pooled_described(trades, ROOTS), equity_three=pooled_described(trades, ('NQ', 'ES', 'RTY')))
    print('\npooled, described (20-day-range units):', json.dumps(pooled, default=float))
    recent, rcounts = {}, {}
    for root in ROOTS + ('GC', 'CL'):
        T, _, rcounts[root] = trades_for(root, snapped=True, **recent_window(root)); T.to_parquet(f'{OUT}/recent_{root}.parquet', index=False)
        F = T[T.fresh].reset_index(drop=True); recent[root] = dict(fresh=stage_e.describe(F), test=dict(mean_day=float(stage_e.day_sums(F).mean()) if len(F) else float('nan'), ci90=[float('nan')] * 2, p=float('nan')), not_fresh=stage_e.describe(T[~T.fresh].reset_index(drop=True)))
    show(recent, ROOTS + ('GC', 'CL'), 'DESCRIBED: after the sealed window, 2026-08..latest (no test; too few)')
    out = dict(look=open(mk).read().strip(), user_go=user_go, code_sha256=file_hash(), alpha=ALPHA, at=pd.Timestamp.now().isoformat(), counts=counts, markets=res, pooled=pooled,
               recent=recent, recent_counts=rcounts, windows={r: {k: str(v) for k, v in main_window(r).items()} for r in ROOTS})
    open(RESULT, 'w').write(json.dumps(out, indent=1, default=float)); print('wrote', RESULT)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'check', 'run']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    {'selftest': selftest, 'check': check, 'run': lambda: run(a.user_go)}[a.stage]()
