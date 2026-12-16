"""Register row 496: THE S&P 500 DYNAMIC INTRADAY TCA INDEX (annuity index, launched 2023-08-14): up to 13 forced ES rebalances a day at written clock times.
Prereg docs/SP_INTRADAY_TCA_PREREG_20261213.md. Rulebook (S&P DJI methodology, supplied by the user 2026-12-13, read first-hand), New York time:
  reference averages 09:50-09:55, 10:20-10:25 ... 15:20-15:25 (12 of them) and 15:30-15:45; executions 10:00-10:15, 10:30-10:45 ... 15:30-15:45 and 15:50-16:05.
  weight = min(250%, 15% / max(vol64, vol260) x TrendFactor); TrendFactor moves up to +-33% a window WITH the move since yesterday's last execution once that move passes
  0.8% + a decayed 22-day spread, lives in [0, 2], and is set back to 1 at the last window; a trade happens only if units would change by more than 10%, at most 10% of
  the index a window (60% at the last). So: on trend days the hedger trades WITH the day in the half-hour windows and UNWINDS it 15:50-16:05.
The index is rebuilt window by window from ES minute bars; the dose (share of the index traded, signed) is known 5 minutes before each execution starts.
Approximations (in the prereg): variance adjustment factor = 1, fees ignored, roll days carry no trend signal, gearing read as (|move| / threshold - 1) / 1.5%.
Stages: selftest | counts (no outcome) | run (ONE look, logged first).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/sp_intraday_tca.py selftest|counts|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import merqube_friday_reset as MR  # noqa: E402
VH, MP = MR.VH, MR.MP
ROOT = MR.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'sp_intraday_tca'); FAMILY = CLAIM = 'sp_intraday_tca_20261213'
LO, HI, LIVE = '2017-06-01', '2025-05-16', '2023-08-14'
REF = [(590 + 30 * k, 5) for k in range(12)] + [(930, 15)]; EXE = [(600 + 30 * k, 15) for k in range(12)] + [(950, 15)]      # (start minute, minutes), New York
TVOL, WMAX, LAM, BASE, STEP, GEAR, BAND, TURN, TURN_LAST = 0.15, 2.5, 0.5 ** (3 / 22), 0.008, 0.33, 0.015, 0.10, 0.10, 0.60
USD_PT, COST, MIN_DOSE = 5.0, 3.0, 0.05      # one MES; money read on executions of at least 5% of the index


def windows(B):
    """Per session: reference mean, execution mean, execution first open / last close, for the 13 windows. NaN where a window is not fully there."""
    td = pd.to_datetime(B.trade_date).to_numpy(); days = np.unique(td); pos = pd.Series(np.arange(len(days)), index=days); di = pos.reindex(td).to_numpy()
    clk, o, c = B.clock.to_numpy(), B.open.to_numpy(float), B.close.to_numpy(float); n = len(days)
    R, E, EO, EC = (np.full((n, 13), np.nan) for _ in range(4))
    for k in range(13):
        for arr, (s, m), full in ((R, REF[k], False), (E, EXE[k], True)):
            sel = (clk >= s + 1) & (clk <= s + m); g = pd.DataFrame(dict(d=di[sel], c=c[sel], o=o[sel])).groupby('d'); cnt = g.c.size(); good = cnt[cnt >= max(1, int(m * 0.8))].index
            arr[good, k] = g.c.mean().loc[good].to_numpy()
            if full:
                EO[good, k] = g.o.first().loc[good].to_numpy(); EC[good, k] = g.c.last().loc[good].to_numpy()
    k1 = B.groupby('trade_date').contract.last(); k1.index = pd.to_datetime(k1.index)
    return pd.DatetimeIndex(days), R, E, EO, EC, k1.reindex(days).to_numpy()


def rebuild(days, R, E, ctr):
    """Walk the index. Returns dose[d, 13] (share of the index traded, + = buy), trend[d, 13], weight[d, 13]."""
    n = len(days); dose, TF, Wt = np.zeros((n, 13)), np.ones((n, 13)), np.full((n, 13), np.nan)
    index, units, last_exec, prev_ref, tf = 100.0, 0.0, np.nan, np.nan, 1.0; lr = []; sq = np.full((n, 13), np.nan)
    for d in range(n):
        full = np.isfinite(R[d]).all() and np.isfinite(E[d]).all(); roll = d > 0 and ctr[d] != ctr[d - 1]
        if not full:      # early close / hole: no rebalance, units stand, the chain restarts
            last_exec, prev_ref = np.nan, np.nan; continue
        idx0, pe = index, (E[d, 0] if (roll or not np.isfinite(last_exec)) else last_exec); pnl = 0.0
        for i in range(13):
            ref = R[d, i]
            if np.isfinite(prev_ref) and not (roll and i == 0):
                lr.append(np.log(ref / prev_ref))
            prev_ref = ref
            ir = (ref / last_exec - 1) if (np.isfinite(last_exec) and not roll) else np.nan; sq[d, i] = np.log1p(ir) ** 2 if np.isfinite(ir) else np.nan
            hist = sq[max(0, d - 22):d, i][::-1]; hist = hist[np.isfinite(hist)]
            thr = BASE + np.sqrt(np.sum(hist * LAM ** np.arange(len(hist)) * (1 - LAM))) if len(hist) >= 10 else np.inf
            if i == 12:
                tf = 1.0
            elif np.isfinite(ir) and abs(ir) >= thr:
                g = min(1.0, max(0.0, (abs(ir) / thr - 1) / GEAR)); tf = min(2.0, max(0.0, tf + min(STEP, max(-STEP, 15 * g * ir))))
            TF[d, i] = tf
            if len(lr) < 260:
                pnl += units * (E[d, i] - pe); pe = E[d, i]; continue
            a = np.asarray(lr[-260:]); vol = np.sqrt(252 * 13) * max(a[-64:].std(ddof=1), a.std(ddof=1)); w = min(WMAX, TVOL / vol * tf); Wt[d, i] = w
            tgt = w * idx0 / ref; cap = (TURN_LAST if i == 12 else TURN) * idx0 / ref
            new = units + min(cap, max(-cap, tgt - units)) if (units == 0 or abs(tgt - units) / abs(units) > BAND) else units
            dose[d, i] = (new - units) * ref / idx0
            pnl += units * (E[d, i] - pe); pe = E[d, i]; units = new
        index = idx0 + pnl; last_exec = E[d, 12]
    return dose, TF, Wt


def frame(B):
    days, R, E, EO, EC, ctr = windows(B); dose, TF, Wt = rebuild(days, R, E, ctr); A = pd.Series(MP.adr20_table(B)); A.index = pd.to_datetime(A.index); adr = A.reindex(days).to_numpy()
    rows = []
    for k in range(13):
        rows.append(pd.DataFrame(dict(day=days, win=k + 1, dose=dose[:, k], trend=TF[:, k], weight=Wt[:, k], y=(EC[:, k] - EO[:, k]) / adr, pts=EC[:, k] - EO[:, k], adr=adr)))
    return pd.concat(rows, ignore_index=True)


def day_stats(Z):
    """x = (dose / 10%) x the execution-window move; summed per day, tested on days (one-sided, with the flow)."""
    Z = Z[(Z.dose != 0) & np.isfinite(Z.y)]
    if len(Z) < 8:
        return dict(events=int(len(Z)))
    x = Z.dose / TURN * Z.y; s = x.groupby(Z.day).sum(); r = MR.stats(s.to_numpy()); m = Z[Z.dose.abs() >= MIN_DOSE]; u = np.sign(m.dose) * m.pts * USD_PT - COST
    return dict(events=int(len(Z)), per_event=round(float(x.mean()), 5), buys=int((Z.dose > 0).sum()), sells=int((Z.dose < 0).sum()), days=r,
                money_one_MES=dict(n=int(len(m)), usd=round(float(u.mean()), 2) if len(m) else None, pts=round(float((np.sign(m.dose) * m.pts).mean()), 2) if len(m) else None, win=round(float((u > 0).mean()), 3) if len(m) else None))


def measure(F):
    F = F[(F.day >= pd.Timestamp(LO)) & (F.day <= pd.Timestamp(HI))]; live = F.day >= pd.Timestamp(LIVE); mid, last = F.win <= 12, F.win == 13; R = {}
    for nm, m in (('half_hour_windows', mid), ('closing_window_1550_1605', last)):
        R[nm] = dict(live=day_stats(F[live & m]), before_the_product=day_stats(F[~live & m]))
        a = F[live & m & (F.dose != 0)]; b = F[~live & m & (F.dose != 0)]
        R[nm]['live_minus_before'] = MR.diff_p((a.dose / TURN * a.y).groupby(a.day).sum().to_numpy(), (b.dose / TURN * b.y).groupby(b.day).sum().to_numpy(), np.random.default_rng(3)) if len(a) > 8 and len(b) > 8 else {}
    c = F[live & last & (F.dose != 0)]; R['closing_live_by_side'] = dict(unwind_sells_after_up_days=day_stats(c[c.dose < 0]), unwind_buys_after_down_days=day_stats(c[c.dose > 0]))
    R['closing_live_big_unwinds'] = day_stats(c[c.dose.abs() >= 0.20])
    ps = sorted([(nm, R[nm]['live'].get('days', {}).get('p_one', 1.0)) for nm in ('half_hour_windows', 'closing_window_1550_1605')], key=lambda t: t[1])
    R['holm'] = {ps[0][0]: round(min(1.0, 2 * ps[0][1]), 4), ps[1][0]: round(min(1.0, max(2 * ps[0][1], ps[1][1])), 4)}
    R['verdict'] = {nm: ('SHOWN' if R['holm'][nm] <= 0.05 and (R[nm]['live']['money_one_MES'].get('usd') or -1) > 0 else 'LEAN' if R[nm]['live'].get('days', {}).get('p_one', 1) <= 0.20 and (R[nm]['live']['money_one_MES'].get('usd') or -1) > 0 else 'NOT SHOWN') for nm in R['holm']}
    return R


def load():
    return VH.S.load('ES', '2016-10-01', HI, held=False)


def counts():
    os.makedirs(OUT, exist_ok=True); F = frame(load()); F = F[(F.day >= pd.Timestamp(LO)) & (F.day <= pd.Timestamp(HI))]; res = {}
    for nm, m in (('live', F.day >= pd.Timestamp(LIVE)), ('before', F.day < pd.Timestamp(LIVE))):
        Z = F[m]; ev = Z[Z.dose != 0]; mid, last = ev[ev.win <= 12], ev[ev.win == 13]; nd = Z.day.nunique()
        res[nm] = dict(days=int(nd), half_hour_events=int(len(mid)), half_hour_days=int(mid.day.nunique()), half_hour_buy_share=round(float((mid.dose > 0).mean()), 3), closing_events=int(len(last)), closing_buy_share=round(float((last.dose > 0).mean()), 3),
                       closing_abs_dose_quartiles=[round(float(v), 3) for v in last.dose.abs().quantile([.25, .5, .75])], trend_days=int((Z.groupby('day').trend.apply(lambda s: (s != 1).any())).sum()),
                       weight_median=round(float(Z.weight.median()), 2), weight_range=[round(float(Z.weight.min()), 2), round(float(Z.weight.max()), 2)],
                       sd_day_sum_half_hour=round(float((mid.dose / TURN * mid.y).groupby(mid.day).sum().std()), 4), sd_day_closing=round(float((last.dose / TURN * last.y).std()), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-10..2025-05-16 ES 1-minute bars; nothing later', kind='EXPLORE', tests=2, script='scripts/edge_plan/sp_intraday_tca.py',
                            prereg='docs/SP_INTRADAY_TCA_PREREG_20261213.md', claimSlug=CLAIM, ref='sp intraday tca 20261213', label='Row 496: the S&P 500 Dynamic Intraday TCA index rebuilt window by window; ES move with its forced trades, half-hour windows and the closing unwind, live years vs before', notes={}))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    F = frame(load()); res = dict(look=int(open(mk).read().strip()), **measure(F)); F.to_parquet(os.path.join(OUT, 'windows.parquet')); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def selftest():
    ok = []; n = 400; days = pd.bdate_range('2020-01-01', periods=n); rng = np.random.default_rng(4); R = np.empty((n, 13)); px = 3000.0
    for d in range(n):
        for i in range(13):
            px *= np.exp(rng.normal(0, 0.0005)); R[d, i] = px
        px *= np.exp(rng.normal(0, 0.001))      # a quiet market: no move near the 0.8% floor
    E = R * 1.0; ctr = np.array(['A'] * n, dtype=object); dose, TF, Wt = rebuild(days, R, E, ctr)
    ok.append(('quiet path: trend factor stays 1 and the last window never trades for trend', bool((TF == 1).all())))
    ok.append(('weights sit in (0, 250%]', bool(np.nanmax(Wt) <= WMAX and np.nanmin(Wt) > 0)))
    ok.append(('no single half-hour trade above 10% of the index, none above 60% at the close', bool(np.abs(dose[:, :12]).max() <= TURN + 1e-9 and np.abs(dose[:, 12]).max() <= TURN_LAST + 1e-9)))
    R2 = R.copy(); d = 350; R2[d, 3:] *= 1.03; R2[d + 1:] *= 1.03; E2 = R2.copy(); dose2, TF2, _ = rebuild(days, R2, E2, ctr)
    ok.append(('a +3% jump mid-morning: the trend factor rises by the 33% step and keeps rising to its cap of 2', bool(abs(TF2[d, 3] - 1.33) < 1e-9 and TF2[d, 11] == 2.0)))
    ok.append(('...and is set back to 1 at the closing window, where the hedger sells', bool(TF2[d, 12] == 1 and dose2[d, 12] < 0)))
    ok.append(('nothing before the jump changes', bool(np.allclose(dose2[:d], dose[:d]) and np.allclose(dose2[d, :3], dose[d, :3]))))
    R3 = R.copy(); R3[d, 3:] *= 0.97; R3[d + 1:] *= 0.97; dose3, TF3, _ = rebuild(days, R3, R3.copy(), ctr)
    ok.append(('a -3% drop: the trend factor falls to 0 and the hedger sells in the windows', bool(abs(TF3[d, 3] - 0.67) < 1e-9 and TF3[d, 11] == 0.0 and dose3[d, 3:12].sum() < 0)))
    ok.append(('...and the trend factor is back to 1 at the close', bool(TF3[d, 12] == 1)))
    for nm, v in ok:
        print('PASS' if v else 'FAIL', nm)
    print(f'{sum(bool(v) for _, v in ok)} of {len(ok)} passed'); sys.exit(0 if all(bool(v) for _, v in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
