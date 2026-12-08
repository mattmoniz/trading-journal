"""Gold / crude oil STAGE E: the ONE confirm look on 2019-01-01..2025-05-16 (register row 392; prereg docs/GOLD_CRUDE_STAGE_E_PREREG_20261208.md).
The rule is stage H's lead, unchanged, computed by stage H's OWN function (stage_h.process_market; hr-022): the first pit-hours touch in a calendar
month of one of that month's seven levels, kept when the level had not traded at any hour earlier in the month; trade WITH the move, entry at the touch
minute's close, exit at the last pit minute's close, one micro, net of cost. Only the dates differ between `check` (discovery) and `run` (confirm).
Stages:
  selftest          synthetic: the scoring arithmetic (with-the-move sign, cost, the fresh cut, day sums, Holm)
  check             DISCOVERY 2011-03-01..2018-12-31 through this file's path: must reproduce stage H's saved rows (gold 130 trades, crude 182); prints
                    the power table; stores the code hash. Reads no bar after 2018-12-31. A separate command that must pass before `run` (cv-111).
  run --user-go W   the spend, ONCE: refused without the user's words, without a passing check of this exact code, or if a result exists. The SEALED
                    look is logged first (one per family + window, database-enforced). Nothing after 2025-05-16 is read.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_e.py <selftest|check|run> [--user-go "..."]"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from math import erf, sqrt

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import stage_ab, stage_c, stage_h  # noqa: E402
import validate as VAL  # noqa: E402

FAMILY = CLAIM = 'gold_crude_study_20261208'
SCRIPT, PREREG = 'scripts/gold_crude/stage_e.py', 'docs/GOLD_CRUDE_STAGE_E_PREREG_20261208.md'
OUT = f'{REPO}/scratch/gold_crude/stage_e'
CHECK, RESULT = f'{OUT}/check.json', f'{OUT}/result.json'
SAVED_H = f'{REPO}/reports/gold_crude_stage_h_2026-12-08.json'
# CONFIRM window. D0 = warm-up for the 20-day range only (levels come from each contract's own bars of the prior month).
C_D0, C_REP, C_D1 = pd.Timestamp('2018-10-01'), pd.Timestamp('2019-01-01'), pd.Timestamp('2025-05-16')
C_TS_MAX = pd.Timestamp('2025-05-17', tz='UTC')            # 2025-05-16 is a Friday: nothing trades between its 17:00 ET close and this
DISC = ('2011-03-01', '2018-12-31'); CONF = (str(C_REP.date()), str(C_D1.date()))
ALPHA, ROOTS, NAME = 0.10, ('GC', 'CL'), {'GC': 'gold (MGC)', 'CL': 'crude (MCL)'}
CODE = [f'{REPO}/scripts/gold_crude/{f}' for f in ('stage_e.py', 'stage_h.py', 'stage_d.py', 'stage_c.py', 'stage_ab.py')] + [f'{REPO}/scripts/quant/validate.py', f'{REPO}/scripts/quant/contract_specs.json']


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


def contracts_daily_confirm(contracts, settle_off):
    """stage_h.load_contracts_daily for the confirm window: the same per-contract daily table (stage_h.daily_from_bars), the file read capped at 2025-05-16."""
    out = {}
    for con in sorted(set(contracts)):
        assert 18 <= int(con[-2:]) <= 25, f'contract out of the confirm range: {con}'
        b = pd.read_parquet(f'{stage_h.MAIN_SC}/bars_1m/{con}.parquet', columns=['high', 'low', 'close'], filters=[('ts_utc', '<', C_TS_MAX)])
        assert b.index.max() < C_TS_MAX, f'{con}: a bar after 2025-05-16 was read'
        out[con] = stage_h.daily_from_bars(b, settle_off)
    return out


def preflight_confirm():
    """Before any spend: the confirm window's front contracts by NAME only (the roll file's contract column; no bar, no price). Every name must pass
    contracts_daily_confirm's own checks and its bar file must exist, and the frozen dollars / cost must be the ones the plan states."""
    out = {}
    for root in ROOTS:
        r = pd.read_parquet(f'{stage_h.MAIN_SC}/roll_{root}.parquet', columns=['trade_date', 'contract'], filters=[('trade_date', '>=', C_REP), ('trade_date', '<=', C_D1)])
        assert len(r) and r.trade_date.max() <= C_D1 and r.trade_date.min() >= C_REP, f'{root}: roll rows outside the confirm window'
        cons = sorted(set(r.contract)); bad = [c for c in cons if not 18 <= int(c[-2:]) <= 25]; gone = [c for c in cons if not os.path.exists(f'{stage_h.MAIN_SC}/bars_1m/{c}.parquet')]
        assert not bad and not gone, f'{root}: contracts out of range {bad}, bar files missing {gone}'
        sp = stage_ab.spec(root); assert sp['cost'] == {'GC': 3.6, 'CL': 3.0}[root] and sp['usd'] == {'GC': 10, 'CL': 100}[root], f'{root}: dollars a point / cost are not the frozen ones: {sp}'
        out[root] = dict(sessions=int(len(r)), contracts=len(cons))
    return out


def monthly_first_touches(root, confirm):
    """Run stage H's own process_market and take its table of monthly first touches (the frame it hands to its 'H2_monthly' summary). The summary tables
    themselves are skipped (their half-periods are discovery's); nothing else is changed. confirm=True swaps the dates and the per-contract reader only."""
    cap = {}

    def hook(df_r, df_p, cuts, horizons, dates, sp, adr20, counts, family, min_events=1):
        if family == 'H2_monthly' and 'rows' not in cap:
            cap.update(rows=df_r.copy(), dates=pd.DatetimeIndex(dates), sp=dict(sp))
        return []

    saved = (stage_c.D0, stage_c.D1, stage_h.D_REP, stage_h.load_contracts_daily, stage_h.excess_table)
    try:
        stage_h.excess_table = hook
        if confirm:
            stage_c.D0, stage_c.D1, stage_h.D_REP, stage_h.load_contracts_daily = C_D0, C_D1, C_REP, contracts_daily_confirm
        res = stage_h.process_market(root)
    finally:
        stage_c.D0, stage_c.D1, stage_h.D_REP, stage_h.load_contracts_daily, stage_h.excess_table = saved
    assert 'rows' in cap, 'stage H produced no monthly table'
    lo, hi = (C_REP, C_D1) if confirm else (pd.Timestamp(DISC[0]), pd.Timestamp(DISC[1]))
    assert cap['dates'].max() <= hi, f"a session after {hi.date()} was loaded: {cap['dates'].max()}"
    return cap['rows'], cap['dates'], cap['sp'], res['counts'], lo, hi


def to_trades(rows, dates, sp, lo, hi):
    """Stage H's first-touch rows -> one trade a row WITH the move. rej_close = the move back AWAY from the level (stage H's frozen outcome), so with the
    move = -rej_close. fresh = the level had not traded earlier in the month at any hour (stage H's `no_outside_pit_before` = ~tbp)."""
    if not len(rows):
        return pd.DataFrame(columns=['date', 'level', 'side', 'fresh', 'pts', 'gross', 'net'])
    T = pd.DataFrame({'date': dates[rows['u'].to_numpy()], 'level': rows['level'].to_numpy(), 'side': rows['s'].to_numpy().astype(int),
                      'fresh': ~rows['tbp'].to_numpy().astype(bool), 'k': rows['k'].to_numpy(), 'pts': -rows['rej_close'].to_numpy(float)})
    T['gross'] = T.pts * sp['usd']; T['net'] = T.gross - sp['cost']
    assert T.date.min() >= lo and T.date.max() <= hi, 'a trade outside the window'
    return T.sort_values(['date', 'k', 'level']).reset_index(drop=True)


def day_sums(T, col='net'):
    return T.groupby('date', sort=True)[col].sum()


def describe(T):
    if not len(T):
        return dict(trades=0, days=0)
    x = day_sums(T); eq = T.net.cumsum(); n = len(T); yrs = (T.date.max() - T.date.min()).days / 365.25 or float('nan')
    mid = T.date.min() + (T.date.max() - T.date.min()) / 2
    top3 = T.net.nlargest(min(3, n)).index; top3d = x.nlargest(min(3, len(x))).index
    return dict(trades=n, days=int(len(x)), trades_a_year=round(n / yrs, 1), gross_a_trade=float(T.gross.mean()), net_a_trade=float(T.net.mean()), net_a_day=float(x.mean()),
                median_net=float(T.net.median()), winners=float((T.net > 0).mean()), sd=float(T.net.std(ddof=1)) if n > 1 else float('nan'),
                first_half=dict(n=int((T.date <= mid).sum()), net=float(T.net[T.date <= mid].mean())), second_half=dict(n=int((T.date > mid).sum()), net=float(T.net[T.date > mid].mean())),
                by_year={int(y): dict(n=int(len(g)), net=round(float(g.net.mean()), 2)) for y, g in T.groupby(T.date.dt.year)},
                longs=dict(n=int((T.side == 1).sum()), net=float(T.net[T.side == 1].mean())), shorts=dict(n=int((T.side == -1).sum()), net=float(T.net[T.side == -1].mean())),
                best=float(T.net.max()), worst=float(T.net.min()), net_without_3_best_trades=float(T.net.drop(top3).mean()) if n > 3 else float('nan'),
                net_a_day_without_3_best_days=float(x.drop(top3d).mean()) if len(x) > 3 else float('nan'), deepest_drop=float((eq - eq.cummax()).min()))


def test(T):
    """The counted test: mean of the day-summed net dollars over event days, one-sided above zero (validate.py)."""
    x = day_sums(T).to_numpy(float)
    if len(x) < 10:
        return dict(days=int(len(x)), p=float('nan'), ci90=[float('nan')] * 2, mean_day=float(np.mean(x)) if len(x) else float('nan'))
    return dict(days=int(len(x)), mean_day=float(x.mean()), p=VAL.stationary_boot_p(x), ci90=VAL.block_ci(x, 0.90))


def beside(T):
    """DESCRIBED beside the counted test, never instead of it: the same day sums by three other yardsticks (all one-sided, above zero)."""
    from scipy import stats
    d = day_sums(T); x = d.to_numpy(float)
    if len(x) < 10:
        return {}
    mo = d.groupby([d.index.year, d.index.month]).sum().to_numpy(float); h = VAL.hac_mean_test(x); pos = int((x > 0).sum()); nz = int((x != 0).sum())
    return dict(hac_t=h['t'], hac_p=h['p_one'], positive_days=pos, days=int(len(x)), sign_p=float(stats.binomtest(pos, nz, 0.5, alternative='greater').pvalue),
                wilcoxon_p=float(stats.wilcoxon(x, alternative='greater').pvalue), months=int(len(mo)), month_sum_mean=float(mo.mean()),
                month_t_p=float(stats.ttest_1samp(mo, 0.0, alternative='greater').pvalue), biggest_day_share=float(x.max() / x.sum()) if x.sum() > 0 else float('nan'))


def evaluate(trades):
    """trades = {root: all monthly first-touch trades}. Returns the two counted tests (fresh levels) with Holm, and the described tables."""
    out = {}
    for root in ROOTS:
        T = trades[root]; F = T[T.fresh].reset_index(drop=True)
        out[root] = dict(test=test(F), beside=beside(F), fresh=describe(F), not_fresh=describe(T[~T.fresh].reset_index(drop=True)))
        if root == 'CL':
            m = (F.date >= '2020-03-01') & (F.date <= '2020-05-31'); G = F[~m].reset_index(drop=True)
            out[root]['without_2020_03_to_05'] = dict(dropped_trades=int(m.sum()), **describe(G), p_described=test(G)['p'])
    ps = [out[r]['test']['p'] for r in ROOTS]; adj = VAL.holm(ps) if all(np.isfinite(ps)) else [float('nan')] * 2
    for r, a in zip(ROOTS, adj):
        t = out[r]['test']; t['holm_p'] = float(a); t['confirmed'] = bool(np.isfinite(a) and a <= ALPHA)
        t['fragile'] = bool(t['confirmed'] and not out[r]['fresh'].get('net_a_day_without_3_best_days', float('nan')) > 0)
        t['verdict'] = ('CONFIRMED, FRAGILE' if t['fragile'] else 'CONFIRMED') if t['confirmed'] else 'NOT CONFIRMED'
    return out


def show(res, title):
    print(f'\n=== {title} ===')
    for r in ROOTS:
        t, d = res[r]['test'], res[r]['fresh']
        print(f"{NAME[r]}: {d['trades']} trades on {d['days']} days ({d.get('trades_a_year')} a year) | gross {d.get('gross_a_trade', float('nan')):+.2f}, NET {d.get('net_a_trade', float('nan')):+.2f} a trade | "
              f"day-sum mean {t['mean_day']:+.2f}, 90% {t['ci90'][0]:+.2f}..{t['ci90'][1]:+.2f}, one-sided p {t['p']:.4f}, Holm {t.get('holm_p', float('nan')):.4f} -> {t.get('verdict')}")
        if d['trades']:
            print(f"   median {d['median_net']:+.1f}, winners {d['winners']:.0%}, sd {d['sd']:.0f}; halves {d['first_half']['net']:+.1f} ({d['first_half']['n']}) / {d['second_half']['net']:+.1f} ({d['second_half']['n']}); "
                  f"longs {d['longs']['net']:+.1f} ({d['longs']['n']}), shorts {d['shorts']['net']:+.1f} ({d['shorts']['n']}); best {d['best']:+.0f}, worst {d['worst']:+.0f}; "
                  f"without the 3 best trades {d['net_without_3_best_trades']:+.1f}, without the 3 best days {d['net_a_day_without_3_best_days']:+.1f} a day; deepest drop {d['deepest_drop']:+.0f}")
            print('   by year: ' + ', '.join(f"{y} {v['net']:+.0f} ({v['n']})" for y, v in d['by_year'].items()))
        b = res[r].get('beside') or {}
        if b:
            print(f"   beside the test (described): HAC t {b['hac_t']:+.2f} (p {b['hac_p']:.4f}); positive days {b['positive_days']} of {b['days']} (sign p {b['sign_p']:.4f}); Wilcoxon p {b['wilcoxon_p']:.4f}; "
                  f"{b['months']} calendar months, mean {b['month_sum_mean']:+.1f} a month (t p {b['month_t_p']:.4f}); biggest day = {b['biggest_day_share']:.0%} of the total")
        nf = res[r]['not_fresh']
        print(f"   level already traded that month: {nf['trades']} trades, net {nf.get('net_a_trade', float('nan')):+.2f}")
        if 'without_2020_03_to_05' in res[r]:
            w = res[r]['without_2020_03_to_05']
            print(f"   without 2020-03..05 ({w['dropped_trades']} trades dropped): {w['trades']} trades, net {w.get('net_a_trade', float('nan')):+.2f} a trade, p (described) {w['p_described']:.4f}")


def norm_cdf(z):
    return 0.5 * (1 + erf(z / sqrt(2)))


def selftest():
    dates = pd.DatetimeIndex(['2020-01-02', '2020-01-03', '2020-01-06'])
    rows = pd.DataFrame(dict(u=[0, 0, 1, 2], level=['MP', 'MR1', 'PMH', 'MS1'], k=[900, 950, 910, 905], s=[1, 1, -1, 1], tbp=[False, False, True, False], rej_close=[-2.0, -1.0, 3.0, 4.0]))
    T = to_trades(rows, dates, dict(usd=10, cost=3.6), pd.Timestamp('2020-01-01'), pd.Timestamp('2020-12-31'))
    assert list(T.pts) == [2.0, 1.0, -3.0, -4.0] and list(T.gross) == [20.0, 10.0, -30.0, -40.0], 'with the move = minus the move back from the level'
    assert np.allclose(T.net, [16.4, 6.4, -33.6, -43.6]) and list(T.fresh) == [True, True, False, True]
    F = T[T.fresh]; x = day_sums(F); assert len(x) == 2 and np.allclose(x.to_numpy(), [22.8, -43.6]), 'two trades on one day are one day sum'
    assert np.allclose(VAL.holm([0.04, 0.2]), [0.08, 0.2]) and np.allclose(VAL.holm([0.06, 0.03]), [0.06, 0.06])
    try:
        to_trades(rows, dates, dict(usd=10, cost=3.6), pd.Timestamp('2020-01-03'), pd.Timestamp('2020-12-31')); raise SystemExit('a trade outside the window was accepted')
    except AssertionError:
        pass
    rng = np.random.default_rng(7); d = pd.bdate_range('2019-01-02', periods=400)
    mk = lambda mu: pd.DataFrame(dict(date=d, level='MP', side=1, fresh=True, k=900, pts=0.0, gross=rng.normal(mu + 3.6, 80, 400))).assign(net=lambda t: t.gross - 3.6)
    res = evaluate({'GC': mk(30.0), 'CL': mk(0.0)}); assert res['GC']['test']['confirmed'] and not res['CL']['test']['confirmed'], 'a +30 market passes, a zero market does not'
    print('stage_e selftest PASSED')


def check():
    os.makedirs(OUT, exist_ok=True); mk = f'{OUT}/look_check.txt'
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(dict(family=FAMILY, dataWindow=f'{DISC[0]}..{DISC[1]} GC + CL stitched 1-min bars (discovery, already read; end-to-end check of the stage E code path)', kind='EXPLORE', tests=0,
                                              label='Row 392 stage E check (cv-111): the confirm code path on discovery, equality with stage H\'s saved rows; power table', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                                              ref=f'{FAMILY}_stage_e_check1', notes={'equality_check': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    print('confirm pre-flight (contract names only, no bar read):', preflight_confirm(), flush=True)
    saved = json.load(open(SAVED_H)); ok = True; trades = {}; power = {}
    for root in ROOTS:
        rows, dates, sp, counts, lo, hi = monthly_first_touches(root, confirm=False); T = trades[root] = to_trades(rows, dates, sp, lo, hi); F = T[T.fresh]
        want = {r['cut']: r for r in saved['markets'][root]['h2'] if r['h'] == 'close'}
        for cut, sub in (('all_7_pooled', T), ('no_outside_pit_before', F)):
            w = want[cut]; same = len(sub) == w['raw_real_events'] and abs(-sub.gross.mean() - w['raw_real_usd']) < 1e-6; ok &= same
            print(f"{root} {cut}: {len(sub)} trades, with the move {sub.gross.mean():+.3f} gross | stage H saved {w['raw_real_events']} trades, {-w['raw_real_usd']:+.3f}: {same}")
        same = sp['cost'] == {'GC': 3.6, 'CL': 3.0}[root] and sp['usd'] == {'GC': 10, 'CL': 100}[root]; ok &= same; print(f"{root} dollars a point {sp['usd']}, cost {sp['cost']}: {same}")
        x = day_sums(F).to_numpy(float); yrs_d = (pd.Timestamp(DISC[1]) - pd.Timestamp(DISC[0])).days / 365.25; yrs_c = (C_D1 - C_REP).days / 365.25
        n_c = len(x) * yrs_c / yrs_d; se = x.std(ddof=1) / sqrt(n_c); full = x.mean(); power[root] = dict(days_expected=round(n_c), se_day=se, full_effect_day=full)
        print(f"{root} power: discovery {len(x)} event days, net day-sum mean {full:+.2f}, sd {x.std(ddof=1):.1f}; confirm expects about {n_c:.0f} event days, standard error {se:.2f}; "
              + '; '.join(f"true effect {lab}: pass at 0.05 {norm_cdf(mu / se - 1.6449):.0%}, at 0.10 {norm_cdf(mu / se - 1.2816):.0%}" for lab, mu in (('= discovery', full), ('= half', full / 2), ('= zero', 0.0))))
    res = evaluate(trades); show(res, f'DISCOVERY {DISC[0]}..{DISC[1]} (already read; NOT the confirm window)')
    print('check', 'PASSED on discovery (the figures above are years already read)' if ok else 'FAILED', flush=True)
    if ok:
        open(CHECK, 'w').write(json.dumps(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), power=power), indent=1))
    sys.exit(0 if ok else 1)


def run(user_go):
    os.makedirs(OUT, exist_ok=True); mk = f'{OUT}/look_sealed.txt'
    if os.path.exists(RESULT):
        sys.exit('refused: the confirm window was already opened for this study (' + RESULT + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    ok = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if ok.get('hash') != file_hash():
        sys.exit('refused: run the separate `check` stage on this exact code first (cv-111)')
    print('confirm pre-flight (contract names only, no bar read):', preflight_confirm(), flush=True)
    if os.path.exists(mk):
        print('resuming under', open(mk).read().strip(), flush=True)            # spent, crashed before a result was saved: no second look
    else:
        a = log_look(dict(family=FAMILY, dataWindow=f'{CONF[0]}..{CONF[1]} GC + CL stitched 1-min bars (CONFIRM)', kind='SEALED', tests=2,
                          label='Row 392 stage E: the fresh monthly level, with the move to the pit close, one micro net of cost; T1 gold, T2 crude, one-sided, Holm 0.10',
                          script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_stage_e_confirm', notes={'user_go': user_go, 'code_sha256': file_hash(), 'alpha': ALPHA}))
        open(mk, 'w').write(f'sealed look {a}\n'); print(open(mk).read().strip(), flush=True)
    trades, counts = {}, {}
    for root in ROOTS:
        rows, dates, sp, cnt, lo, hi = monthly_first_touches(root, confirm=True); trades[root] = to_trades(rows, dates, sp, lo, hi); counts[root] = {k: v for k, v in cnt.items() if k.startswith('m_') and not k.startswith('m_pseudo')}
        trades[root].to_parquet(f'{OUT}/trades_{root}.parquet', index=False)
    res = evaluate(trades); show(res, f'CONFIRM {CONF[0]}..{CONF[1]} (the one look)')
    out = dict(look=open(mk).read().strip(), window=CONF, user_go=user_go, code_sha256=file_hash(), alpha=ALPHA, at=pd.Timestamp.now().isoformat(), counts=counts, markets=res)
    open(RESULT, 'w').write(json.dumps(out, indent=1, default=float)); print('wrote', RESULT)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'check', 'run']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    {'selftest': selftest, 'check': check, 'run': lambda: run(a.user_go)}[a.stage]()
