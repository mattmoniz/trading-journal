"""Register row 488, part 2: runs the user's VERBATIM bidirectional script (scripts/mining/absorption_backtest_user_v2_20261213.py) on our NQ
1-minute bars with delta. PREREG docs/ABSORPTION_USER_SCRIPT_PREREG_20261213.md, Addendum B (13:23 ET 2026-12-13, before any result).

Counted: the --side both run; gates G1-G4 on MAIN overall and per side (per-side G2/G3 = MAIN::side vs the SAME side of each control);
G1 per side = day-blocked 95% CI lower bound > 0 AND Holm-over-2 adjusted one-sided p < 0.025 (the 95% CI's one-sided tail).
Described: isolated --side long / --side short runs (positions do not block across sides there), as the author advises.
Bars / roll / cost plumbing is the v1 driver's (scripts/mining/absorption_backtest_run.py): one calendar year per segment, pooled.
--bars vol500 (Addendum C, 13:36 ET): the same script on 500-contract bars built from every trade (scratch/volbars500_10y, the live sidecar's bar rule via
scripts/fire_sim/build_volbars_500.py); delta = at-ask minus at-bid volume; timestamp = the bar's END. Outputs carry the prefix v2_vol500_.

  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/absorption_backtest_run_v2.py [--bars min1|vol500]
"""
import os, sys, json, subprocess, dataclasses, time, argparse
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path[:0] = [HERE, os.path.join(REPO, 'scripts', 'quant')]
import absorption_backtest_user_v2_20261213 as U2  # noqa: E402  (the user's v2 script, unmodified)
import absorption_backtest_run as R1                # noqa: E402  (v1 driver: front_bars, segments, windows)
import validate as V                                # noqa: E402

OUT = R1.OUT; PREREG = R1.PREREG; HOUSE_RT = R1.HOUSE_RT
MODES = ('MAIN', 'PLACEBO_LOCATION', 'CONTROL_DELTA_BLIND')
SIDES = ('both', 'long', 'short')
G4_MIN = 1.2
VOL500 = os.path.join(REPO, 'scratch', 'volbars500_10y')
BAR_COLS = ['idx', 'start', 'end', 'open', 'high', 'low', 'close', 'volume', 'bid', 'ask', 'ntrades', 'complete']


def vol500_bars(lo, hi):
    """500-contract bars for trade dates lo..hi from the tick-built cache. Seconds count from the 18:00 ET open of the previous calendar day (cv-119);
    timestamp = bar END (the moment the bar is known). delta = volume at the ask - volume at the bid (aggressor side of every trade)."""
    man = pd.read_csv(os.path.join(VOL500, 'manifest.csv'), usecols=['date', 'code']).drop_duplicates('date', keep='last').set_index('date')['code']
    parts = []
    for d in pd.date_range(lo, hi, freq='D'):
        ds = d.date().isoformat(); f = os.path.join(VOL500, f'{ds}.bars.tsv')
        if not os.path.exists(f) or os.path.getsize(f) == 0:
            continue
        assert not (R1.EXPLORE[1] < ds < R1.RECENT[0]), f'sealed date {ds}'
        b = pd.read_csv(f, sep='\t', header=None, names=BAR_COLS)
        assert b.end.between(0, 24 * 3600).all() and (b.end >= b.start).all(), f'session seconds out of range {ds}'
        open_et = pd.Timestamp(ds).tz_localize('America/New_York') - pd.Timedelta(days=1) + pd.Timedelta(hours=18)
        parts.append(pd.DataFrame({'timestamp': open_et + pd.to_timedelta(b.end.to_numpy(), unit='s'), 'open': b.open.to_numpy(float), 'high': b.high.to_numpy(float),
                                   'low': b.low.to_numpy(float), 'close': b.close.to_numpy(float), 'volume': b.volume.to_numpy(float),
                                   'delta': (b.ask - b.bid).to_numpy(float), 'contract': man.get(ds, '?')}))
    df = pd.concat(parts, ignore_index=True)
    df['timestamp'] = df.timestamp.dt.tz_convert('America/New_York')
    assert df.timestamp.is_monotonic_increasing, 'bars out of time order'
    return df


def log_look(bars):
    if bars == 'vol500':
        win = f'NQ 500-contract bars built from every trade {R1.EXPLORE[0]}..{R1.EXPLORE[1]} + {R1.RECENT[0]}..{R1.RECENT[1]} (sealed out, vault not read)'
        label, ref = "Row 488 v2 on tick-built 500-contract bars (prereg Addendum C): side=both, gates per side, Holm over 2 sides", 'absorption_user_script_20261213 run 3 (v2 on 500V bars from ticks)'
    else:
        win = f'NQ 1-min bars with delta {R1.EXPLORE[0]}..{R1.EXPLORE[1]} + {R1.RECENT[0]}..{R1.RECENT[1]} (sealed out, vault not read)'
        label, ref = "Row 488 v2: the user's bidirectional absorption script, side=both, gates per side, Holm over 2 sides", 'absorption_user_script_20261213 run 2 (v2 bidirectional)'
    lk = dict(family='absorption_user_script_20261213', dataWindow=win, kind='EXPLORE', tests=2, script='scripts/mining/absorption_backtest_run_v2.py', prereg=PREREG,
              claimSlug='absorption_user_script_20261213', label=label, ref=ref)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def house(trades):
    """Same trades at the house $2.00 round trip (the script charges $1.24): pnl_usd - 0.76, r recomputed."""
    c = U2.Config(); out = []
    for t in trades:
        pnl = t.pnl_usd - (HOUSE_RT - c.commission_rt)
        out.append(dataclasses.replace(t, pnl_usd=pnl, r_mult=pnl / (t.risk_pts * c.point_value) if t.risk_pts > 0 else 0.0))
    return out


def daily(trades):
    s = pd.Series([t.pnl_usd for t in trades], index=pd.to_datetime([t.trading_day for t in trades]))
    return s.groupby(level=0).sum().sort_index()


def gates(main, plc, blind, alld, cfg):
    st = U2.summarize_trades(main, cfg)
    if st['n_trades'] == 0:
        return dict(n=0)
    g2 = U2.paired_day_bootstrap(main, plc, alld, cfg); g3 = U2.paired_day_bootstrap(main, blind, alld, cfg)
    r5 = st['mfe5'] / abs(st['mae5']) if st['mae5'] else np.inf; r15 = st['mfe15'] / abs(st['mae15']) if st['mae15'] else np.inf
    dm = daily(main)
    return dict(n=st['n_trades'], win=st['win_rate'], mean_r=st['mean_r'], ci_lo=st['ci95_lo_r'], ci_hi=st['ci95_hi_r'], p=st['p_val_r'],
                total=st['total_usd'], pf=st['profit_factor'], max_dd=st['max_dd_usd'],
                g2=g2, g3=g3, r5=r5, r15=r15, n_plc=len(plc), n_blind=len(blind),
                plc_mean_r=float(np.mean([t.r_mult for t in plc])) if plc else None, blind_mean_r=float(np.mean([t.r_mult for t in blind])) if blind else None,
                vp=V.stationary_boot_p(dm.to_numpy()), vci=V.block_ci(dm.to_numpy()), trade_days=len(dm), usd_day=float(dm.mean()))


def verdict(g, holm_p=None):
    if not g.get('n'):
        return dict(G1=False, G2=False, G3=False, G4=False, ALL=False)
    g1 = g['ci_lo'] > 0 and (holm_p is None or holm_p < 0.025)
    v = dict(G1=bool(g1), G2=bool(g['g2'][0] > 0 and g['g2'][3] < 0.05), G3=bool(g['g3'][0] > 0), G4=bool(g['r5'] >= G4_MIN and g['r15'] >= G4_MIN))
    v['ALL'] = all(v.values()); return v


def show(label, g, v, holm_p=None):
    if not g.get('n'):
        print(f'  {label}: no trades'); return
    hp = f' | Holm p {holm_p:.4f}' if holm_p is not None else ''
    print(f"  {label}: n {g['n']} win {g['win']:.1%} mean R {g['mean_r']:+.3f} CI95 [{g['ci_lo']:+.3f}, {g['ci_hi']:+.3f}] p {g['p']:.4f}{hp} | total ${g['total']:+.0f} PF {g['pf']:.2f} maxDD ${g['max_dd']:+.0f}")
    print(f"     G1 edge {'PASS' if v['G1'] else 'fail'} | G2 vs placebo {g['g2'][0]:+.2f}/day CI [{g['g2'][1]:+.2f}, {g['g2'][2]:+.2f}] p {g['g2'][3]:.4f} {'PASS' if v['G2'] else 'fail'}"
          f" (placebo n {g['n_plc']}, mean R {g['plc_mean_r'] if g['plc_mean_r'] is None else round(g['plc_mean_r'], 3)})")
    print(f"     G3 vs delta-blind {g['g3'][0]:+.2f}/day CI [{g['g3'][1]:+.2f}, {g['g3'][2]:+.2f}] p {g['g3'][3]:.4f} {'PASS' if v['G3'] else 'fail'}"
          f" (blind n {g['n_blind']}, mean R {g['blind_mean_r'] if g['blind_mean_r'] is None else round(g['blind_mean_r'], 3)})"
          f" | G4 MFE/|MAE| +5b {g['r5']:.2f} +15b {g['r15']:.2f} {'PASS' if v['G4'] else 'fail'} | ALL {'PASS' if v['ALL'] else 'fail'}")
    print(f"     validate.py daily net ({g['trade_days']} trade days): ${g['usd_day']:+.2f}/day, stationary p {g['vp']:.4f}, 90% block CI [{g['vci'][0]:+.2f}, {g['vci'][1]:+.2f}]")


def holm2(pl, ps):
    """Holm step-down adjusted p for two hypotheses."""
    (a, pa), (b, pb) = sorted([('LONG', pl), ('SHORT', ps)], key=lambda x: x[1])
    adj_a = min(1.0, 2 * pa); adj_b = min(1.0, max(adj_a, pb))
    return {a: adj_a, b: adj_b}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--bars', choices=['min1', 'vol500'], default='min1'); a = ap.parse_args()
    pre = 'v2_vol500_' if a.bars == 'vol500' else 'v2_'
    lid = log_look(a.bars); print('look', lid, 'bars', a.bars, flush=True)
    roll = pd.read_parquet(os.path.join(REPO, 'scratch', 'stat_model', 'roll_NQ.parquet'), columns=['trade_date', 'contract'])
    roll['trade_date'] = pd.to_datetime(roll.trade_date)
    cfgs = {s: U2.Config(side_mode=s) for s in SIDES}
    res = {w: {s: {m: [] for m in MODES} for s in SIDES} for w in ('explore', 'recent')}
    days = {'explore': [], 'recent': []}; rows = []
    for win, lab, lo, hi in R1.segments():
        t0 = time.time(); df = vol500_bars(lo, hi) if a.bars == 'vol500' else R1.front_bars(lo, hi, roll)
        data = U2.prepare_causal_arrays(df, cfgs['both'])   # prep does not read side_mode
        days[win].append(data['day']); ts = data['ts']
        for s in SIDES:
            for m in MODES:
                tr = U2.run_backtest(data, cfgs[s], m); res[win][s][m] += tr
                rows += [dict(window=win, seg=lab, side_mode=s, **t.__dict__, signal_ts=str(ts[t.signal_idx]), entry_ts=str(ts[t.entry_idx]),
                              exit_ts=str(ts[t.exit_idx]), contract=df.contract.iat[t.entry_idx]) for t in tr]
        nb = len(res[win]['both']['MAIN'])
        print(f"{lab} {lo}..{hi}: {len(df)} bars, MAIN(both) so far {nb} ({time.time() - t0:.0f}s)", flush=True)
    tdf = pd.DataFrame(rows); tdf.to_parquet(os.path.join(OUT, f'{pre}trades.parquet'))
    for win in ('explore', 'recent'):
        ex = tdf[(tdf.window == win) & (tdf.side_mode == 'both') & (tdf['mode'] == 'MAIN')].drop(columns=['window', 'side_mode'])
        ex.to_csv(os.path.join(OUT, f'{pre}main_trades_{win}.csv'), index=False)
    summary = {'look': lid}
    for win in ('explore', 'recent'):
        alld = np.concatenate(days[win]); summary[win] = {}
        for cost, conv in (('as written ($1.24 RT)', lambda x: x), ('HOUSE ($2.00 RT)', house)):
            print(f'\n######## {win.upper()} | cost {cost}')
            B = {m: conv(res[win]['both'][m]) for m in MODES}
            U2.print_report(B, alld, cfgs['both'])
            if not cost.startswith('HOUSE'):
                continue
            c = cfgs['both']
            print(f'  ---- GATES (counted run, side=both, house cost{"" if win == "explore" else "; recent is not a gate"})')
            g_all = gates(B['MAIN'], B['PLACEBO_LOCATION'], B['CONTROL_DELTA_BLIND'], alld, c); v_all = verdict(g_all); show('MAIN overall', g_all, v_all)
            sub = {S: {m: [t for t in B[m] if t.side == S] for m in MODES} for S in ('LONG', 'SHORT')}
            gs = {S: gates(sub[S]['MAIN'], sub[S]['PLACEBO_LOCATION'], sub[S]['CONTROL_DELTA_BLIND'], alld, c) for S in sub}
            hp = holm2(gs['LONG'].get('p', 1.0), gs['SHORT'].get('p', 1.0))
            vs = {S: verdict(gs[S], hp[S]) for S in gs}
            for S in ('LONG', 'SHORT'):
                show(f'MAIN::{S}', gs[S], vs[S], hp[S])
            print('  ---- isolated side runs (described, confirming only)')
            for s in ('long', 'short'):
                I = {m: conv(res[win][s][m]) for m in MODES}
                gi = gates(I['MAIN'], I['PLACEBO_LOCATION'], I['CONTROL_DELTA_BLIND'], alld, cfgs[s]); show(f'--side {s}', gi, verdict(gi))
            for S in ('LONG', 'SHORT'):
                m = pd.DataFrame([t.__dict__ for t in sub[S]['MAIN']])
                if len(m):
                    m['year'] = pd.to_datetime(m.trading_day).dt.year
                    print(f'  MAIN::{S} by level:', m.groupby('level_name').agg(n=('r_mult', 'size'), mean_r=('r_mult', 'mean')).round(3).to_dict('index'))
                    print(f'  MAIN::{S} by year:', m.groupby('year').agg(n=('r_mult', 'size'), mean_r=('r_mult', 'mean'), tot=('pnl_usd', 'sum')).round(2).to_dict('index'))
                    print(f'  MAIN::{S} exits:', m.exit_reason.value_counts().to_dict(), '| median risk pts', round(float(m.risk_pts.median()), 2))
            strip = lambda g: {k: v for k, v in g.items()}
            summary[win] = dict(overall=dict(g=strip(g_all), v=v_all), LONG=dict(g=strip(gs['LONG']), v=vs['LONG'], holm_p=hp['LONG']),
                                SHORT=dict(g=strip(gs['SHORT']), v=vs['SHORT'], holm_p=hp['SHORT']))
    json.dump(summary, open(os.path.join(OUT, f'{pre}summary.json'), 'w'), indent=1, default=str)
    print('\nwrote', OUT, f'({pre}trades.parquet, {pre}main_trades_{{explore,recent}}.csv, {pre}summary.json)')


if __name__ == '__main__':
    main()
