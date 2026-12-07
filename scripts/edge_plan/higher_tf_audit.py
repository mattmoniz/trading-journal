"""AUDIT of register rows 377 / 378 (look 1037), asked by the user 2026-12-07: "Can you review this test you just told me was negative? Just double check it all".
Described only, 0 counted tests, no verdict changes; logs its own look first (hr-023). Nothing here may be promoted to a claim (plan section 4: no re-cuts).
  A  every day rebuilt a second way (pivot tables, own ADR20 loop, zoneinfo clock, a hand-typed 2016-2020 UK holiday list) against the saved tables
  B  the p-values a second way (own month-block bootstrap, sign flips), Holm, and what four tests do by chance together (joint sign flips)
  C  controls: the clock-gap control's own standard error; the same measure at other clocks; NQ-against-ES versus NQ's own first-hour move
  D  dollars on the right range (the tests divide by the CASH-session ADR20; the house 910.4 is a FULL-session ADR20)
  E  per-trade spread, win share, and the power of a 2010-2016 or held-back look
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/higher_tf_audit.py"""
import datetime as dt
import json
import os
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import higher_tf as HT  # noqa: E402

L = HT.L
OUT = HT.OUT
UK_2016_20 = ['2016-01-01', '2016-03-25', '2016-03-28', '2016-05-02', '2016-05-30', '2016-08-29', '2016-12-26', '2016-12-27', '2017-01-02', '2017-04-14', '2017-04-17', '2017-05-01',
              '2017-05-29', '2017-08-28', '2017-12-25', '2017-12-26', '2018-01-01', '2018-03-30', '2018-04-02', '2018-05-07', '2018-05-28', '2018-08-27', '2018-12-25', '2018-12-26',
              '2019-01-01', '2019-04-19', '2019-04-22', '2019-05-06', '2019-05-27', '2019-08-26', '2019-12-25', '2019-12-26', '2020-01-01', '2020-04-10', '2020-04-13', '2020-05-08',
              '2020-05-25', '2020-08-31', '2020-12-25', '2020-12-28']          # typed from the published England and Wales lists, not from the rules in higher_tf.py
SHUT = set(pd.to_datetime(UK_2016_20 + HT.OFFICIAL_2021_25).date)
J = {}


def say(k, v):
    J[k] = v; print(k, '|', json.dumps(v, default=str), flush=True)


def ms(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return dict(n=int(len(x)), mean=round(float(x.mean()), 5), se=round(float(x.std(ddof=1) / np.sqrt(len(x))), 5)) if len(x) > 1 else dict(n=int(len(x)))


# ---------------------------------------------------------------- A: the second build
def my_sessions(B):
    C = B[(B.et >= 570) & (B.et <= 959)]; g = C.groupby('trade_date', sort=True)
    T = pd.DataFrame({'bars': g.size(), 'nc': g.contract.nunique(), 'rng': (g.high.max() - g.low.min()).astype(float)}); T['ok'] = (T.bars >= 300) & (T.nc == 1)
    r, ok, adr = T.rng.to_numpy(), T.ok.to_numpy(), np.full(len(T), np.nan)
    for i in range(len(T)):
        w = [r[j] for j in range(max(0, i - 20), i) if ok[j]]
        if len(w) >= 15:
            adr[i] = float(np.mean(w))
    T['adr'] = adr
    return T, C.pivot(index='trade_date', columns='et', values='open'), C.pivot(index='trade_date', columns='et', values='close')


def my_rank(v):
    a, out = np.abs(np.asarray(v, float)), np.full(len(v), np.nan)
    for i in range(len(a)):
        if i >= 100:
            out[i] = float(np.mean(a[max(0, i - 250):i] < a[i]))
    return out


def my_london(d):
    d = pd.Timestamp(d); t = dt.datetime(d.year, d.month, d.day, 16, 30, tzinfo=ZoneInfo('Europe/London')).astimezone(ZoneInfo('America/New_York'))
    return t.hour * 60 + t.minute


def my_lc(T, PO, PC, clock=None, hold=120):
    """clock=None: London's own close. clock=m: the same measure at New York minute m on every day (placebo clocks)."""
    rows = []
    for d in T.index[T.ok & T.adr.notna()]:
        dd = d.date()
        if dd in SHUT or (dd.month == 12 and dd.day in (24, 31)):
            continue
        tl = my_london(d); t = tl if clock is None else clock; a = T.adr.at[d]
        try:
            m = (PC.at[d, t - 1] - PO.at[d, 570]) / a; r = (PO.at[d, t + hold] - PO.at[d, t]) / a; rc = (PO.at[d, 955] - PO.at[d, t]) / a
        except KeyError:
            continue
        if np.isfinite(m) and np.isfinite(r) and m != 0:
            rows.append((d, a, tl, m, r, rc))
    D = pd.DataFrame(rows, columns=['trade_date', 'adr', 't_london', 'M', 'R', 'Rcl']); D['rank'] = my_rank(D.M); D['mismatch'] = D.t_london != 690
    return D


def my_rs(TN, PON, PCN, TE, POE, PCE):
    rows = []
    for d in TN.index[TN.ok & TN.adr.notna()]:
        if d not in TE.index or not (TE.ok.at[d] and np.isfinite(TE.adr.at[d])):
            continue
        an, ae = TN.adr.at[d], TE.adr.at[d]
        try:
            zn = (PCN.at[d, 629] - PON.at[d, 570]) / an; ze = (PCE.at[d, 629] - POE.at[d, 570]) / ae
            rn = (PON.at[d, 955] - PON.at[d, 630]) / an; re = (POE.at[d, 955] - POE.at[d, 630]) / ae
        except KeyError:
            continue
        if all(np.isfinite(v) for v in (zn, ze, rn, re)) and zn != ze:
            rows.append((d, an, ae, zn, ze, rn, re))
    D = pd.DataFrame(rows, columns=['trade_date', 'adr_nq', 'adr_es', 'z_nq', 'z_es', 'R_nq', 'R_es']); D['RS'] = D.z_nq - D.z_es; D['rank'] = my_rank(D.RS)
    return D


def part_a(LC, RS, S_lc, S_rs):
    rules = set().union(*[HT.uk_bank_holidays(y) for y in range(2016, 2021)]); typed = set(pd.to_datetime(UK_2016_20).date)
    say('A1 UK holidays 2016-2020: rules in higher_tf.py against the typed list', dict(rules=len(rules), typed=len(typed), differ=sorted(str(x) for x in rules ^ typed)))
    a, b = S_lc.set_index('trade_date'), LC.set_index(pd.to_datetime(LC.trade_date))
    say('A2 London close: all days rebuilt', dict(saved=len(b), rebuilt=len(a), same_days=bool(a.index.equals(b.index)), clock_differs=int((a.t_london != b.t).sum()) if a.index.equals(b.index) else None,
                                                 max_abs_diff_M=float(np.abs(a.M - b.M).max()), max_abs_diff_R=float(np.abs(a.R - b.R).max()),
                                                 rank_differs=int((np.nan_to_num(a['rank'], nan=-1) != np.nan_to_num(b['rank'], nan=-1)).sum())))
    a, b = S_rs.set_index('trade_date'), RS.set_index(pd.to_datetime(RS.trade_date))
    say('A3 NQ against ES: all days rebuilt', dict(saved=len(b), rebuilt=len(a), same_days=bool(a.index.equals(b.index)), max_abs_diff_RS=float(np.abs(a.RS - b.RS).max()),
                                                  max_abs_diff_Rnq=float(np.abs(a.R_nq - b.R_nq).max()), max_abs_diff_Res=float(np.abs(a.R_es - b.R_es).max()),
                                                  rank_differs=int((np.nan_to_num(a['rank'], nan=-1) != np.nan_to_num(b['rank'], nan=-1)).sum())))


# ---------------------------------------------------------------- B: the statistics a second way
def month_boot(x, d, n=20000, seed=11):
    m = pd.to_datetime(pd.Series(np.asarray(d))).dt.to_period('M').astype(str).to_numpy(); A = pd.DataFrame({'x': np.asarray(x, float)}).groupby(m).x.agg(['sum', 'count']).to_numpy()
    pick = np.random.default_rng(seed).integers(0, len(A), size=(n, len(A))); mu = A[pick, 0].sum(1) / A[pick, 1].sum(1)
    return float(min(1.0, 2 * min((mu <= 0).mean(), (mu >= 0).mean())))


def part_b(T4):
    obs = {}
    for k, (x, d) in T4.items():
        x = np.asarray(x, float); z = x.mean() / (x.std(ddof=1) / np.sqrt(len(x))); obs[k] = dict(n=len(x), mean=round(float(x.mean()), 5), z=round(float(z), 3), p_normal=round(float(2 * norm.sf(abs(z))), 4),
                                                                                                 p_month_boot=round(month_boot(x, d), 4), win=round(float((x > 0).mean()), 3), sd=round(float(x.std(ddof=1)), 4))
    say('B1 p-values a second way (reported: LC1 0.2024, LC2 0.0716, RS1 0.0948, RS2 0.0866)', obs)
    days = sorted(set().union(*[set(pd.to_datetime(pd.Series(np.asarray(d)))) for _, d in T4.values()])); ix = {t: i for i, t in enumerate(days)}; X = np.zeros((len(days), 4))
    for c, (x, d) in enumerate(T4.values()):
        X[[ix[t] for t in pd.to_datetime(pd.Series(np.asarray(d)))], c] = np.asarray(x, float)
    den = np.sqrt((X ** 2).sum(0)); t0 = X.sum(0) / den; p0 = 2 * norm.sf(np.abs(t0)); rng = np.random.default_rng(5); out = {}
    months = pd.Series(days).dt.to_period('M').astype(str).to_numpy(); mi = pd.factorize(months)[0]
    for lab, draw in (('day flips', lambda k: rng.choice([-1.0, 1.0], size=(k, len(days)))), ('month flips', lambda k: rng.choice([-1.0, 1.0], size=(k, mi.max() + 1))[:, mi])):
        P = []
        for _ in range(10):
            E = draw(4000); P.append(2 * norm.sf(np.abs(E @ X / den)))
        P = np.vstack(P)
        out[lab] = dict(best_of_four_this_small=round(float((P.min(1) <= p0.min()).mean()), 4), three_or_more_under_010=round(float(((P <= 0.10).sum(1) >= 3).mean()), 4),
                        all_four_combined_fisher=round(float(((-2 * np.log(P)).sum(1) >= (-2 * np.log(p0)).sum()).mean()), 4),
                        lc2_and_rs2_both_this_small=round(float(((P[:, 1] <= p0[1]) & (P[:, 3] <= p0[3])).mean()), 4))
    say('B2 chance alone, the four tests together (joint sign flips of each day; self-normalised t)', dict(observed_p=[round(float(v), 4) for v in p0], **out))


# ---------------------------------------------------------------- C: controls
def part_c(S_lc, S_rs, T, PO, PC):
    s = np.sign(S_lc.M); top = S_lc['rank'] >= 2 / 3; mm = S_lc.mismatch
    say('C1 the clock-gap weeks: how well can 152 days tell?', dict(london_close_all=ms((s * S_lc.R)[mm]), london_close_strong=ms((s * S_lc.R)[mm & top]), ordinary_all=ms((s * S_lc.R)[~mm]),
                                                                      ordinary_strong=ms((s * S_lc.R)[~mm & top])))
    out = {}
    for c in (630, 660, 690, 720, 750, 780, 810):
        P = my_lc(T, PO, PC, clock=c); P = P[~P.mismatch.to_numpy() | True]; sg = np.sign(P.M); tp = P['rank'] >= 2 / 3; o = ~P.mismatch
        out[f'{c // 60}:{c % 60:02d}'] = dict(all=ms((sg * P.R)[o]), strong=ms((sg * P.R)[o & tp]), strong_to_close=ms((sg * P.Rcl)[o & tp]), strong_gapweeks=ms((sg * P.R)[~o & tp]))
    say('C2 the same measure at other New York clocks (ordinary weeks; 120-minute hold; strong = top third of that clock\'s own morning move)', out)
    t = np.sign(S_rs.RS); own = np.sign(S_rs.z_nq); rt = S_rs['rank'] >= 2 / 3; ag = (t == own); otop = my_rank(S_rs.z_nq) >= 2 / 3
    era = lambda q: [ms((own * S_rs.R_nq)[q & (S_rs.trade_date >= a) & (S_rs.trade_date <= b)]) for _, a, b in HT.ERAS]   # noqa: E731
    say('C3 NQ against ES versus NQ\'s own first hour', dict(
        strong_rs_days=int(rt.sum()), rs_agrees_with_nq_own_move=ms((t * S_rs.R_nq)[rt & ag]), rs_against_nq_own_move=ms((t * S_rs.R_nq)[rt & ~ag]),
        own_move_all_days=ms(own * S_rs.R_nq), own_move_top_third=ms((own * S_rs.R_nq)[otop]), own_move_top_third_by_era=era(otop), own_move_on_strong_rs_days=ms((own * S_rs.R_nq)[rt]),
        es_own_move_top_third=ms((np.sign(S_rs.z_es) * S_rs.R_es)[my_rank(S_rs.z_es) >= 2 / 3]),
        rs_strong_but_own_move_not_strong=ms((t * S_rs.R_nq)[rt & ~otop]), own_strong_but_rs_not=ms((own * S_rs.R_nq)[otop & ~rt]), both_strong_and_agree=ms((t * S_rs.R_nq)[rt & otop & ag])))
    y = S_rs.R_nq.to_numpy(float); res = {}
    for lab, cols in (('R_nq ~ z_nq + RS', ['z_nq', 'RS']), ('R_nq ~ z_nq', ['z_nq']), ('R_nq ~ RS', ['RS']), ('spread ~ z_nq + RS', ['z_nq', 'RS'])):
        yy = (S_rs.R_nq - S_rs.R_es).to_numpy(float) if lab.startswith('spread') else y
        A = np.column_stack([np.ones(len(S_rs))] + [S_rs[c].to_numpy(float) for c in cols]); b = np.linalg.lstsq(A, yy, rcond=None)[0]; e = yy - A @ b
        Vb = np.linalg.inv(A.T @ A) @ (A.T * e ** 2) @ A @ np.linalg.inv(A.T @ A); res[lab] = {c: dict(b=round(float(b[i + 1]), 4), t=round(float(b[i + 1] / np.sqrt(Vb[i + 1, i + 1])), 2)) for i, c in enumerate(cols)}
    say('C4 regressions on all days (robust t)', res)
    a = pd.Series((s * S_lc.R)[top].to_numpy(), index=S_lc.trade_date[top]); b = pd.Series((t * S_rs.R_nq)[rt].to_numpy(), index=S_rs.trade_date[rt]); both = a.index.intersection(b.index)
    say('C5 the two leans share days?', dict(lc2_days=len(a), rs2_days=len(b), both=len(both), same_side_on_shared=round(float((np.sign(S_lc.set_index('trade_date').M[both]) == np.sign(S_rs.set_index('trade_date').RS[both])).mean()), 3),
                                              corr_of_results_on_shared=round(float(np.corrcoef(a[both], b[both])[0, 1]), 3)))


# ---------------------------------------------------------------- D / E: dollars and power
def part_de(BN, S_lc, S_rs, T4):
    F = L.sessions(BN, mask=None, min_bars=900); C = L.sessions(BN, mask=(BN.et >= 570) & (BN.et <= 959), min_bars=300); r = (C.adr / F.adr).dropna()
    say('D1 cash-session ADR20 as a share of the full-session ADR20, 2016-2025', dict(median=round(float(r.median()), 3), p10=round(float(r.quantile(0.1)), 3), p90=round(float(r.quantile(0.9)), 3), last=round(float(r.iloc[-1]), 3)))
    import edge_test_watch as W
    last = pd.read_parquet(os.path.join(W.V.STITCHED, f'roll_{W.SYM}.parquet'), columns=['trade_date']).trade_date.max(); d, _ = W.stitched(last, 60); Bn = L.frame(d.sort_index(kind='stable'), W.SYM)
    Fn = L.sessions(Bn, mask=None, min_bars=900); Cn = L.sessions(Bn, mask=(Bn.et >= 570) & (Bn.et <= 959), min_bars=300)
    nxt = lambda Tt: float(Tt.rng.where(Tt.usable).dropna().tail(20).mean()) / 4                                                     # noqa: E731  (points; the ADR20 the next session will use)
    cash_now, full_now = nxt(Cn), nxt(Fn)
    say('D2 ADR20 for the next session, from the nightly store (points)', dict(store_through=str(pd.Timestamp(last).date()), cash_session=round(cash_now, 1), full_session=round(full_now, 1), house_figure=HT.ADR_NOW))
    Fa = F.adr.reindex(pd.to_datetime(S_rs.trade_date)).to_numpy(); t = np.sign(S_rs.RS); rt = (S_rs['rank'] >= 2 / 3).to_numpy(); xf = (t * S_rs.R_nq * S_rs.adr_nq / Fa).to_numpy()[rt]
    Fl = F.adr.reindex(pd.to_datetime(S_lc.trade_date)).to_numpy(); s = np.sign(S_lc.M); tp = (S_lc['rank'] >= 2 / 3).to_numpy(); xl = (s * S_lc.R * S_lc.adr / Fl).to_numpy()
    usd = {}
    for k, cash_units, full_units in (('LC1', np.asarray(T4['LC1'][0], float), xl), ('LC2', np.asarray(T4['LC2'][0], float), xl[tp]), ('RS2', np.asarray(T4['RS2'][0], float), xf)):
        usd[k] = dict(reported_at_910=round(2 * HT.ADR_NOW * cash_units.mean() - 3, 2), right_basis_full_session_910=round(2 * HT.ADR_NOW * np.nanmean(full_units) - 3, 2),
                      today_cash_session=round(2 * cash_now * cash_units.mean() - 3, 2), sd_a_trade_today=round(2 * cash_now * cash_units.std(ddof=1), 0))
    say('D3 dollars a trade on one MNQ after 1.5 points', usd)
    x = np.asarray(T4['RS2'][0], float); sd = x.std(ddof=1); eff = x.mean(); out = {}
    for lab, n in (('held-back year, about 270 sessions', 90), ('2010-2016, about 1,600 sessions less 100 warm-up', 500), ('20 prop trades', 20), ('60 trades', 60)):
        se = sd / np.sqrt(n); out[lab] = dict(n=n, se_adr=round(float(se), 4), chance_p05_if_true_effect_is_as_seen=round(float(norm.cdf(eff / se - 1.645)), 2), if_half=round(float(norm.cdf(0.5 * eff / se - 1.645)), 2),
                                              chance_of_a_losing_run_if_as_seen=round(float(norm.cdf(-eff / se)), 2))
    say('E1 NQ leg alone: what another look can see (one-sided 0.05, same spread a trade)', dict(effect=round(float(eff), 4), sd=round(float(sd), 3), trades_a_year=round(len(x) / 8.68, 1), looks=out))


def main():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_audit.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(HT._log(0, 'rows 377 / 378 AUDIT (the user: double check it all): second build of every day, second p-values, clock and own-move controls, dollars on the right range; described, no verdict',
                                        'register rows 377-378 audit', {'audit_of_look': 1037})))
    print('audit look', open(mk).read().strip(), flush=True)
    BN, BE = L.load('NQ', HT.LO, HT.HI), L.load('ES', HT.LO, HT.HI); TN, PON, PCN = my_sessions(BN); TE, POE, PCE = my_sessions(BE)
    LC, RS = pd.read_parquet(os.path.join(OUT, 'lc.parquet')), pd.read_parquet(os.path.join(OUT, 'rs.parquet')); S_lc, S_rs = my_lc(TN, PON, PCN), my_rs(TN, PON, PCN, TE, POE, PCE)
    part_a(LC, RS, S_lc, S_rs); T4 = HT.tests_of(LC, RS); part_b(T4); part_c(S_lc, S_rs, TN, PON, PCN); part_de(BN, S_lc, S_rs, T4)
    json.dump(J, open(os.path.join(OUT, 'audit.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
