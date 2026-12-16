#!/usr/bin/env python3
"""Row 505 (docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md section 11): row 500's whole-day trend rule with a resting price stop added. The user 2026-12-13: "Can we
try a smaller stoploss? Does $200 work?" A 200-dollar stop on one MNQ is 100 points; at the next session's ADR20 (read from the stat book file) that is a fixed
share of the 20-day range, and the SAME share is applied in every past session, so the past stop is as tight relative to its day as 200 dollars is today.
  stop = entry fill -/+ share x ADR20(day); watched on every 1-minute bar from the entry bar on; filled at the stop, or at the bar's open when it opens beyond it
  (cv-030). A stop-out leaves the rule flat; at the next half-hour check the rule's own flat logic applies (it may re-enter). Everything else is row 500.
Bars, bands, VWAP, ADR20, costs and statistics are row 500's functions; the walk repeats its state machine with the stop scan added, and with no stop it must
reproduce row 500's saved trades exactly (asserted before anything is measured). Explore years only: 2016-09..2025-05-16.
Stages: selftest | run | daycap (section 11 addendum: done for the day after N stop-outs) | basis (section 11.2 erratum: the rule's own cash-hours range)."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_momentum as NB  # noqa: E402
import noise_band_prop as NP  # noqa: E402     race(): the 50K evaluation on a bootstrapped session series (hr-022)
import validate as QV  # noqa: E402

ROOT = NB.ROOT; FAMILY = CLAIM = 'noise_band_stop_20261213'; PREREG = 'docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md'; SCRIPT = 'scripts/edge_plan/noise_band_stop.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_stop'); CAP_USD, USD_PT = 200.0, 2.0
LADDER = (0.05, 0.075, 0.15, 0.20, 0.25, 0.35, 0.50)          # described beside the counted 200-dollar share
KS = [c - NB.M0 for c in NB.CHECKS] + [NB.NB]


def adr_now():
    """The stat book's ADR20 for the next NQ session (never typed)."""
    return float(json.load(open(os.path.join(ROOT, 'scratch', 'calendar_vault', 'forward', 'adr20_next.json')))['markets']['NQ']['adr20'])


def walk_stop(g, F, d, stop_pts, max_stops=None, tcheck=None, tthr=0.0, busy=None, skipped=None):
    """Row 500's walk with a resting stop stop_pts from each entry fill (inf = no stop). Returns (side, entry bar, entry px, exit bar, exit px, reason).
    busy(d, k, side) -> True makes the ENTRY leg at check bar k yield (the shared-account busy rule): a held position still exits, the seat is flat and the
    next check decides again from the flat logic. skipped (a list) collects (d, k, wanted side, side held before). Both default to off (row 505 unchanged)."""
    O, H, Lo, C = g['open'][d], g['high'][d], g['low'][d], g['close'][d]; pos, em, epx, out, last, ns = 0, -1, np.nan, [], 0, 0
    for i, k in enumerate(KS):
        if pos != 0:
            a = max(em, last); js, lvl = None, epx - pos * stop_pts
            if np.isfinite(stop_pts):
                with np.errstate(invalid='ignore'): hit = (Lo[a:k] <= lvl) if pos > 0 else (H[a:k] >= lvl)
                if hit.any(): js = a + int(np.argmax(hit))
            jt = em + tcheck if (tcheck is not None and a <= em + tcheck < k) else None                      # section 11.6: one look, T minutes after the entry bar
            if jt is not None and not (pos * (C[jt - 1] - epx) < -tthr): jt = None                              # not losing beyond the allowance (or no bar): stay
            if jt is not None and (js is None or js >= jt):
                out.append((pos, em, epx, jt, O[jt] if np.isfinite(O[jt]) else C[jt - 1], 'time_exit')); pos = 0
            elif js is not None:
                gap = js > em and np.isfinite(O[js]) and pos * (O[js] - lvl) < 0
                out.append((pos, em, epx, js, O[js] if gap else lvl, 'hard_stop')); pos = 0; ns += 1
        if i == len(NB.CHECKS): break
        p, ub, lb, vw, x = F['price'][d, i], F['UB'][d, i], F['LB'][d, i], F['vwap'][d, i], F['ex'][d, i]; want = pos
        if pos == 0: want = 0 if (max_stops is not None and ns >= max_stops) else 1 if p > ub else -1 if p < lb else 0      # addendum: done for the day after N stop-outs
        elif pos == 1: want = -1 if p < lb else 0 if p < max(ub, vw) else 1
        else: want = 1 if p > ub else 0 if p > min(lb, vw) else -1
        if want != 0 and want != pos and busy is not None and busy(d, k, want):
            if skipped is not None: skipped.append((d, k, want, pos))
            want = 0
        if want != pos:
            if pos != 0: out.append((pos, em, epx, k, x, 'reverse' if want != 0 else 'stop'))
            if want != 0: em, epx = k, x
            pos = want
        last = k
    if pos != 0: out.append((pos, em, epx, NB.NB, F['final'][d], 'close'))
    return out


def trades(g, F, idx, share, adr, max_stops=None, tcheck=None, tshare=0.0, busy=None, skipped=None):
    rows = []
    for d in idx:
        for side, em, epx, xm, xpx, why in walk_stop(g, F, d, np.inf if share is None else share * adr[d], max_stops, tcheck, tshare * adr[d], busy, skipped):
            rows.append((g['days'][d], side, NB.M0 + em, epx, NB.M0 + xm, xpx, why, side * (xpx - epx)))
    return pd.DataFrame(rows, columns=['day', 'side', 'entry_min', 'entry', 'exit_min', 'exit', 'why', 'pts'])


def one(T, days, A, sp, now, base=None):
    net = (T.pts * sp['usd'] - sp['cost']).groupby(T.day).sum().reindex(days).fillna(0.0); x = net.to_numpy(); r = NB.stats(x, days); n = T.groupby('day').size().reindex(days).fillna(0).to_numpy()
    gp = (T.pts.groupby(T.day).sum().reindex(days).fillna(0.0) / A).to_numpy(); today = sp['usd'] * gp * now - sp['cost'] * n; eq = np.cumsum(today); w, l = T.pts[T.pts > 0], T.pts[T.pts <= 0]
    r.update(trades=int(len(T)), trades_per_day=float(len(T) / len(days)), hit=float((T.pts > 0).mean()), avg_win_pts=float(w.mean()), avg_loss_pts=float(l.mean()), hard_stopped=float((T.why == 'hard_stop').mean()),
             mean_adr_day=float(gp.mean()), adr_t=QV.hac_mean_test(gp)['t'], today=dict(mean=float(today.mean()), sd=float(today.std(ddof=1)), worst=float(today.min()), best=float(today.max()),
             max_drawdown=float((np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max()), sharpe=float(today.mean() / today.std(ddof=1) * np.sqrt(252)), worst_trade=float((sp['usd'] * (T.pts / T.day.map(A)) * now).min())))
    for world, y in (('as measured', today), ('no edge', today - today.mean())):
        z = NP.race(y, 63, np.random.default_rng(NP.SEED)); r['today'][f'race 3 months, {world}'] = [round(z['passed'], 3), round(z['failed'], 3), round(z['undecided'], 3)]
    if base is not None:
        dlt = x - base; r['minus_no_stop'] = dict(mean=float(dlt.mean()), t=QV.hac_mean_test(dlt)['t'] if dlt.std() > 0 else 0.0)
    return r, x


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ 1-minute bars; nothing later', kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='noise band stop 20261213', label='Row 505: the noise-band trend rule with a resting stop worth 200 dollars on one MNQ at today\'s range (a fixed share of ADR20): mean net dollars a session, 1 counted one-sided test; a ladder of other stops described'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    g = NB.load('NQ'); F = NB.features(g); sp = NB.spec('NQ'); adr = NB.adr20(g, F); idx = np.flatnonzero(F['ok'] & np.isfinite(adr)); days = g['days'][idx]; A = pd.Series(adr, index=g['days']).reindex(days); now = adr_now(); share = CAP_USD / USD_PT / now
    T0 = trades(g, F, idx, None, adr); S = pd.read_parquet(os.path.join(NB.OUT, 'trades_NQ.parquet')); S = S[S.day.isin(days)].reset_index(drop=True)
    same = len(T0) == len(S) and (T0.day.to_numpy() == S.day.to_numpy()).all() and (T0.side.to_numpy() == S.side.to_numpy()).all() and np.allclose(T0.entry, S.entry) and np.allclose(T0.exit, S.exit) and (T0.entry_min.to_numpy() == S.entry_min.to_numpy()).all()
    assert same, 'refused: with no stop this walk does not reproduce row 500\'s saved trades'
    res = dict(look=int(open(mk).read().strip()), sessions=int(len(days)), adr_now=now, share_200=share, no_stop_equals_row_500=bool(same), trades_row_500=int(len(S))); res['no stop'], x0 = one(T0, days, A, sp, now)
    for name, s in [('200 dollars today', share)] + [(f'{s:g} ADR20', s) for s in LADDER]:
        T = trades(g, F, idx, s, adr); res[name], _ = one(T, days, A, sp, now, x0); res[name]['share'] = s; res[name]['stop_usd_today'] = round(s * now * USD_PT, 0)
        if name == '200 dollars today': T.to_parquet(os.path.join(OUT, 'trades_NQ_stop200.parquet'))
    r = res['200 dollars today']; both = all(h > 0 for h in r['halves']); r['verdict'] = 'PASS' if (r['p_one'] <= 0.05 and r['mean'] > 0 and both) else 'NOT SHOWN'
    json.dump(res, open(rp, 'w'), indent=1, default=str); print(f"sessions {res['sessions']} | ADR20 now {now:.1f} | 200 dollars = {share:.4f} x ADR20 | no stop reproduces row 500's {res['trades_row_500']} trades: {same}")
    for k in ['no stop', '200 dollars today'] + [f'{s:g} ADR20' for s in LADDER]:
        r = res[k]; t = r['today']
        print(f"{k:18s} stop ${r.get('stop_usd_today', float('nan')):>5.0f} | as traded ${r['mean']:+6.2f} a session (t {r['t']:+.2f}) halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | trades {r['trades']} wins {r['hit']:.0%} hard-stopped {r['hard_stopped']:.0%} | "
              f"TODAY'S RANGE: ${t['mean']:+.1f} a session, sd {t['sd']:.0f}, worst day {t['worst']:+.0f}, worst trade {t['worst_trade']:+.0f}, fall {t['max_drawdown']:.0f}, Sharpe {t['sharpe']:.2f} | 3-month race pass / fail: {t['race 3 months, as measured'][0]:.0%} / {t['race 3 months, as measured'][1]:.0%} "
              f"(no edge {t['race 3 months, no edge'][0]:.0%} / {t['race 3 months, no edge'][1]:.0%})" + (f" | minus no stop {r['minus_no_stop']['mean']:+.2f} (t {r['minus_no_stop']['t']:+.2f})" if 'minus_no_stop' in r else '') + (f" | {r['verdict']}" if 'verdict' in r else ''))


def daycap():
    """Section 11 addendum: the 200-dollar stop with 'done for the day after N stop-outs', N = 1, 2, 3. Described only."""
    rp = os.path.join(OUT, 'daycap.json'); assert os.path.exists(os.path.join(OUT, 'result.json')) and not os.path.exists(rp), 'run first / already run'
    R = json.load(open(os.path.join(OUT, 'result.json'))); share, now = R['share_200'], R['adr_now']
    g = NB.load('NQ'); F = NB.features(g); sp = NB.spec('NQ'); adr = NB.adr20(g, F); idx = np.flatnonzero(F['ok'] & np.isfinite(adr)); days = g['days'][idx]; A = pd.Series(adr, index=g['days']).reindex(days)
    pd.DataFrame(dict(day=days, adr20=A.to_numpy())).to_csv(os.path.join(OUT, 'adr20_by_day.csv'), index=False)          # an input for the blind audit, not an outcome
    _, x0 = one(trades(g, F, idx, None, adr), days, A, sp, now); ru, xu = one(trades(g, F, idx, share, adr), days, A, sp, now); assert abs(ru['mean'] - R['200 dollars today']['mean']) < 1e-9
    res = dict(share=share, adr_now=now, uncapped_mean=ru['mean'])
    for N in (1, 2, 3):
        T = trades(g, F, idx, share, adr, N); r, x = one(T, days, A, sp, now, xu); r['minus_uncapped'] = r.pop('minus_no_stop'); d0 = x - x0; r['minus_no_stop'] = dict(mean=float(d0.mean()), t=QV.hac_mean_test(d0)['t'])
        r['max_stop_outs_a_session'] = int(T[T.why == 'hard_stop'].groupby('day').size().max()); res[f'cap {N}'] = r; T.to_parquet(os.path.join(OUT, f'trades_NQ_stop200_cap{N}.parquet')); t = r['today']
        print(f"cap {N} stop-outs a day | as traded ${r['mean']:+6.2f} a session (t {r['t']:+.2f}) halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | trades {r['trades']} wins {r['hit']:.0%} | TODAY'S RANGE: ${t['mean']:+.1f} a session, sd {t['sd']:.0f}, worst day {t['worst']:+.0f}, "
              f"fall {t['max_drawdown']:.0f}, Sharpe {t['sharpe']:.2f} | 3-month race pass / fail: {t['race 3 months, as measured'][0]:.0%} / {t['race 3 months, as measured'][1]:.0%} (no edge {t['race 3 months, no edge'][0]:.0%} / {t['race 3 months, no edge'][1]:.0%}) | "
              f"minus uncapped {r['minus_uncapped']['mean']:+.2f} (t {r['minus_uncapped']['t']:+.2f}) | minus no stop {r['minus_no_stop']['mean']:+.2f} (t {r['minus_no_stop']['t']:+.2f})")
    json.dump(res, open(rp, 'w'), indent=1, default=str)


def rth_adr_next():
    """The rule's OWN range for the next session: noise_band_momentum.adr20's formula (20-session mean of the 09:30-16:00 high-low range, min 15) one row past the
    last stored session. Recent bars come through the forward log's loader (a range input, no outcome)."""
    import noise_band_forward as NF
    gw, last = NF.load_window('NQ', NF.HIST_FROM, pd.Timestamp.today().normalize()); Fw = NB.features(gw)
    r = pd.Series(np.nanmax(gw['high'], axis=1) - np.nanmin(gw['low'], axis=1)).where(Fw['usable']); ext = pd.concat([r, pd.Series([np.nan])], ignore_index=True)
    nxt = float(ext.shift(1).rolling(20, min_periods=15).mean().iloc[-1]); own = NB.adr20(gw, Fw); assert np.isfinite(nxt)
    return nxt, last, float(own[-1]), int(r.notna().sum())


def basis():
    """Section 11.2 (erratum): the counted run turned 200 dollars into a share with the stat book's FULL-SESSION ADR20, but the share multiplies this script's
    CASH-HOURS ADR20. Here: the same versions with (a) the share a real 200-dollar stop has on the rule's own range, (b) today's dollars on that same range."""
    rp, mk = os.path.join(OUT, 'basis.json'), os.path.join(OUT, 'look_basis.txt'); assert os.path.exists(os.path.join(OUT, 'result.json')) and not os.path.exists(rp), 'run first / already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ 1-minute bars; recent bars only for the current range', kind='EXPLORE', tests=0, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='noise band stop 20261213 basis', label='Row 505 erratum (section 11.2): the stop share and the today dollars recomputed on the cash-hours ADR20 the rule itself uses; described, no new test'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    R = json.load(open(os.path.join(OUT, 'result.json'))); now, last, own_last, n_use = rth_adr_next(); full = adr_now(); s_cnt = R['share_200']; s_true = CAP_USD / USD_PT / now
    g = NB.load('NQ'); F = NB.features(g); sp = NB.spec('NQ'); adr = NB.adr20(g, F); idx = np.flatnonzero(F['ok'] & np.isfinite(adr)); days = g['days'][idx]; A = pd.Series(adr, index=g['days']).reindex(days)
    res = dict(look=int(open(mk).read().strip()), rth_adr20_next=now, based_on=str(last.date()), rth_adr20_last_session=own_last, usable_recent_sessions=n_use, full_session_adr20=full, ratio_full_over_rth=full / now, counted_share=s_cnt,
               counted_share_usd_today=s_cnt * now * USD_PT, true_200_share=s_true, guard_075_usd_today=0.075 * now * USD_PT, guard_rth_adr20=CAP_USD / USD_PT / 0.075)
    print(f"cash-hours ADR20 for the next session {now:.1f} (through {last.date()}; full-session stat book {full:.1f}, ratio {full / now:.2f}) | the counted share {s_cnt:.4f} = ${s_cnt * now * USD_PT:.0f} today | a real $200 stop = {s_true:.4f} x ADR20")
    T0 = trades(g, F, idx, None, adr); r0, x0 = one(T0, days, A, sp, now); res['no stop'] = r0; rows = [('no stop', r0)]
    Tc = trades(g, F, idx, s_cnt, adr); rc, _ = one(Tc, days, A, sp, now, x0); assert abs(rc['mean'] - R['200 dollars today']['mean']) < 1e-9; res['counted share'] = rc; rows.append((f'counted {s_cnt:.4f}', rc))
    Tu = trades(g, F, idx, s_true, adr); ru, xu = one(Tu, days, A, sp, now, x0); so = Tu[Tu.why == 'hard_stop'].groupby('day').size().reindex(days).fillna(0)
    ru['stop_outs'] = {'0': int((so == 0).sum()), '1': int((so == 1).sum()), '2': int((so == 2).sum()), '3': int((so == 3).sum()), '4': int((so == 4).sum()), '5+': int((so >= 5).sum()), 'max': int(so.max()), 'max_day': str(so.idxmax().date())}
    res['true 200'] = ru; rows.append(('real $200', ru)); Tu.to_parquet(os.path.join(OUT, 'trades_NQ_true200.parquet'))
    for N in (1, 2, 3):
        T = trades(g, F, idx, s_true, adr, N); r, x = one(T, days, A, sp, now, xu); r['minus_uncapped'] = r.pop('minus_no_stop'); d0 = x - x0; r['minus_no_stop'] = dict(mean=float(d0.mean()), t=QV.hac_mean_test(d0)['t'])
        res[f'true 200 cap {N}'] = r; rows.append((f'real $200, cap {N}', r)); T.to_parquet(os.path.join(OUT, f'trades_NQ_true200_cap{N}.parquet'))
    for k, r in rows:
        t = r['today']; ex = ''.join(f" | minus {a} {r[b]['mean']:+.2f} (t {r[b]['t']:+.2f})" for a, b in (('no stop', 'minus_no_stop'), ('uncapped', 'minus_uncapped')) if b in r)
        print(f"{k:18s} as traded ${r['mean']:+6.2f} a session (t {r['t']:+.2f}) halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | trades {r['trades']} wins {r['hit']:.0%} stopped {r['hard_stopped']:.0%} | TODAY (cash-hours basis): ${t['mean']:+.1f} a session, sd {t['sd']:.0f}, "
              f"worst day {t['worst']:+.0f}, worst trade {t['worst_trade']:+.0f}, fall {t['max_drawdown']:.0f}, Sharpe {t['sharpe']:.2f} | race pass / fail {t['race 3 months, as measured'][0]:.0%} / {t['race 3 months, as measured'][1]:.0%} (no edge {t['race 3 months, no edge'][0]:.0%} / {t['race 3 months, no edge'][1]:.0%})" + ex)
    print('real $200 stop-outs a session:', res['true 200']['stop_outs']); json.dump(res, open(rp, 'w'), indent=1, default=str)


def stage2():
    """Sections 11.5 (the flat top of the ladder with daily caps) and 11.6 (one 'is it working' look T minutes after entry; 1 counted test at T = 15)."""
    rp, mk = os.path.join(OUT, 'stage2.json'), os.path.join(OUT, 'look_stage2.txt'); assert os.path.exists(os.path.join(OUT, 'basis.json')) and not os.path.exists(rp), 'basis first / already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ 1-minute bars; nothing later', kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='noise band stop 20261213 stage2', label='Row 505 sections 11.5 / 11.6: the stop at the flat top of the ladder with daily caps (described) and a one-time is-it-working check 15 minutes after entry (1 counted paired test)'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    now = json.load(open(os.path.join(OUT, 'basis.json')))['rth_adr20_next']; g = NB.load('NQ'); F = NB.features(g); sp = NB.spec('NQ'); adr = NB.adr20(g, F); idx = np.flatnonzero(F['ok'] & np.isfinite(adr)); days = g['days'][idx]
    A = pd.Series(adr, index=g['days']).reindex(days); dd = pd.DatetimeIndex(days); h1 = np.asarray(dd < pd.Timestamp(NB.HALF)); res = dict(look=int(open(mk).read().strip()), rth_adr20_next=now); _, x0 = one(trades(g, F, idx, None, adr), days, A, sp, now)

    def line(k, r, keys):
        t = r['today']; ex = ''.join(f" | minus {a} {r[b]['mean']:+.2f} (t {r[b]['t']:+.2f})" for a, b in keys if b in r)
        print(f"{k:22s} ${r['mean']:+6.2f} a session (t {r['t']:+.2f}) halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} | trades {r['trades']} wins {r['hit']:.0%} | TODAY ${t['mean']:+.1f}, sd {t['sd']:.0f}, worst day {t['worst']:+.0f}, worst trade {t['worst_trade']:+.0f}, "
              f"fall {t['max_drawdown']:.0f}, Sharpe {t['sharpe']:.2f}, race {t['race 3 months, as measured'][0]:.0%} / {t['race 3 months, as measured'][1]:.0%}" + ex, flush=True)
    for s in (0.20, 0.25, 0.30, 0.35):
        Tu = trades(g, F, idx, s, adr); ru, xu = one(Tu, days, A, sp, now, x0); so = Tu[Tu.why == 'hard_stop'].groupby('day').size().reindex(days).fillna(0); ru['stop_usd_today'] = s * now * USD_PT
        ru['stop_outs'] = {'0': int((so == 0).sum()), '1': int((so == 1).sum()), '2': int((so == 2).sum()), '3': int((so == 3).sum()), '4+': int((so >= 4).sum()), 'max': int(so.max())}
        if s == 0.25:
            yr = pd.Series(xu, index=dd); wk = yr.resample('W').sum(); wk = wk[wk != 0]; top = np.sort(xu)[::-1]
            ru['by_year'] = {int(k): float(v) for k, v in yr.groupby(yr.index.year).mean().items()}; ru['weekly_t'] = float(wk.mean() / wk.std(ddof=1) * np.sqrt(len(wk))); ru['top1pct_share'] = float(top[:max(1, len(xu) // 100)].sum() / xu.sum())
            Tu.to_parquet(os.path.join(OUT, 'trades_NQ_s025.parquet')); xb = xu
        res[f'{s:g}'] = ru; line(f'stop {s:g} (${s * now * USD_PT:.0f})', ru, (('no stop', 'minus_no_stop'),)); print('      stop-outs a session', ru['stop_outs'])
        for N in (1, 2, 3):
            T = trades(g, F, idx, s, adr, N); r, x = one(T, days, A, sp, now, xu); r['minus_uncapped'] = r.pop('minus_no_stop'); d0 = x - x0; r['minus_no_stop'] = dict(mean=float(d0.mean()), t=QV.hac_mean_test(d0)['t']); res[f'{s:g} cap {N}'] = r
            line(f'   cap {N}', r, (('uncapped', 'minus_uncapped'), ('no stop', 'minus_no_stop')))
            if s == 0.25: T.to_parquet(os.path.join(OUT, f'trades_NQ_s025_cap{N}.parquet'))
    for tm in (5, 10, 15, 20):
        for th in (0.0, 0.05):
            T = trades(g, F, idx, 0.25, adr, None, tm, th); r, x = one(T, days, A, sp, now, xb); r['minus_base'] = r.pop('minus_no_stop'); d = x - xb; h = QV.hac_mean_test(d)
            r['minus_base'].update(p_one=float(h['p_one']), halves=[float(d[h1].mean()), float(d[~h1].mean())]); r['time_exits'] = float((T.why == 'time_exit').mean()); res[f'time {tm} allow {th:g}'] = r
            line(f'time {tm:2d} allow {th:g}', r, (('base 0.25', 'minus_base'),)); print(f"      ended by the time check {r['time_exits']:.0%} | paired p {h['p_one']:.4f} halves of the difference {d[h1].mean():+.2f} / {d[~h1].mean():+.2f}")
            if tm == 15 and th == 0.0: T.to_parquet(os.path.join(OUT, 'trades_NQ_s025_t15.parquet'))
    T = trades(g, F, idx, None, adr, None, 15, 0.0); r, x = one(T, days, A, sp, now, x0); r['time_exits'] = float((T.why == 'time_exit').mean()); res['time 15, no price stop'] = r; line('time 15, no price stop', r, (('no stop', 'minus_no_stop'),))
    c = res['time 15 allow 0']['minus_base']; res['counted'] = dict(test='time 15 allow 0 minus base 0.25', mean=c['mean'], t=c['t'], p_one=c['p_one'], halves=c['halves'], verdict='PASS' if (c['p_one'] <= 0.05 and min(c['halves']) > 0) else 'NOT SHOWN')
    print('COUNTED (time 15, allowance 0, minus the 0.25 stop):', res['counted']); json.dump(res, open(rp, 'w'), indent=1, default=str)


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    rng = np.random.default_rng(4); nd = 40; days = pd.bdate_range('2020-01-02', periods=nd); A = {k: np.full((nd, NB.NB), np.nan) for k in ('open', 'high', 'low', 'close', 'volume')}; px = 10000.0
    for d in range(nd):
        path = px + np.cumsum(rng.normal(0, 2.0, NB.NB))
        if d == 30: path = px + np.linspace(0, 300, NB.NB)
        if d == 31: path = px + np.r_[np.linspace(0, 150, 120), np.linspace(150, -100, 270)]
        if d == 32: path = px + np.r_[np.linspace(0, 120, 40), np.linspace(120, 30, 10), np.linspace(30, 300, 340)]      # up, a sharp 90-point dip between checks, up again
        if d == 33: path = px + np.r_[np.linspace(0, 200, 60), np.linspace(200, -300, 30), np.linspace(-300, -400, 300)]   # up through 10:30, then far below the band by 11:00: a true reversal at one check
        for k, v in zip(('open', 'high', 'low', 'close', 'volume'), NB.synth_day(path)): A[k][d] = v
        px = path[-1]
    g = dict(days=days, contract=np.array(['X'] * nd), nbars=np.full(nd, NB.NB), **A); F = NB.features(g)
    same = all([(s, NB.M0 + em, e, x, w) for s, em, e, xm, x, w in walk_stop(g, F, d, np.inf)] == [(s, NB.CHECKS[ek], e, x, w) for s, ek, e, xk, x, w in NB.walk(F, d)] for d in np.flatnonzero(F['ok']))
    chk('with no stop the walk equals row 500\'s walk on every session', same)
    w = walk_stop(g, F, 32, 30.0); first = w[0]; chk('a dip of more than the stop between checks = stopped at the stop price', first[5] == 'hard_stop' and abs(first[4] - (first[2] - 30.0)) < 1e-9 and first[3] < 60)
    chk('after a stop-out the rule may re-enter at a later check', len(w) >= 2 and w[1][0] == 1 and w[1][1] > first[3])
    g2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in g.items()}; j = first[3]; g2['open'][32][j] = first[2] - 45.0; g2['low'][32][j] = first[2] - 46.0; g2['low'][32][first[1]:j] = first[2] - 5.0
    w2 = walk_stop(g2, NB.features(g2), 32, 30.0); chk('a bar that opens beyond the stop fills at its open', w2[0][5] == 'hard_stop' and abs(w2[0][4] - (first[2] - 45.0)) < 1e-9)
    w3 = walk_stop(g, F, 30, 1000.0); chk('a stop that is never reached changes nothing', [(a[0], a[4], a[5]) for a in w3] == [(a[0], a[4], a[5]) for a in NB.walk(F, 30)])
    wc = walk_stop(g, F, 32, 30.0, 1); chk('with a cap of one stop-out the rule is done for the day after it', len(wc) == 1 and wc[0][5] == 'hard_stop' and wc[0][:5] == w[0][:5])
    chk('a cap that is never reached changes nothing', walk_stop(g, F, 32, 30.0, 9) == w)
    e = w[0]; C32 = g['close'][32]; win12, lose18 = e[0] * (C32[e[1] + 11] - e[2]) > 0, e[0] * (C32[e[1] + 17] - e[2]) < 0; wt12, wt18 = walk_stop(g, F, 32, 1000.0, None, 12, 0.0), walk_stop(g, F, 32, 1000.0, None, 18, 0.0)
    chk('the made-up day is winning 12 minutes after entry and losing 18 minutes after', win12 and lose18)
    chk('the time check leaves a winning trade alone', wt12[0][5] != 'time_exit')
    chk('the time check exits a losing trade at the open of the bar T minutes after entry', wt18[0][5] == 'time_exit' and wt18[0][3] == e[1] + 18 and abs(wt18[0][4] - g['open'][32][e[1] + 18]) < 1e-9)
    chk('an allowance larger than the loss keeps the trade', walk_stop(g, F, 32, 1000.0, None, 18, 500.0)[0][5] != 'time_exit')
    w30 = walk_stop(g, F, 30, 1000.0, None, 15, 0.0); chk('on a steady one-way day the time check never fires', all(a[5] != 'time_exit' for a in w30) and [(a[0], a[4]) for a in w30] == [(a[0], a[4]) for a in NB.walk(F, 30)])
    wb = walk_stop(g, F, 32, 30.0, None, 25, 0.0); chk('a price stop hit before the time check comes first', wb[0][5] == 'hard_stop' and wb[0][:5] == w[0][:5])
    okd = np.flatnonzero(F['ok']); never, always = (lambda d, k, sd: False), (lambda d, k, sd: True)
    chk('a busy hook that never blocks changes nothing', all(walk_stop(g, F, d, 30.0, 2, None, 0.0, never) == walk_stop(g, F, d, 30.0, 2) for d in okd))
    sk = []; chk('a busy hook that always blocks leaves no trade and records each skipped entry', all(walk_stop(g, F, d, 30.0, None, None, 0.0, always, sk) == [] for d in okd) and len(sk) > 0 and all(x[3] == 0 for x in sk))
    base33 = walk_stop(g, F, 33, np.inf); sk2 = []; blk = walk_stop(g, F, 33, np.inf, None, None, 0.0, (lambda d, k, sd: sd < 0), sk2)
    chk('the made-up reversal day flips long to short at one check with no hook', [a[0] for a in base33][:2] == [1, -1] and base33[0][5] == 'reverse' and base33[1][1] == base33[0][3])
    chk('blocking the short side: the long still exits at the same check and price, the short leg is skipped', len(blk) >= 1 and blk[0][:5] == base33[0][:5] and blk[0][5] == 'stop' and all(a[0] == 1 for a in blk) and any(x[2] == -1 and x[3] == 1 for x in sk2))
    once = {'n': 0}
    def first_only(d, k, sd):
        once['n'] += 1; return once['n'] == 1
    w30b = walk_stop(g, F, 30, np.inf, None, None, 0.0, first_only); b30 = walk_stop(g, F, 30, np.inf)
    chk('an entry blocked at one check is taken at the next check if the rule still says so', len(w30b) == 1 and w30b[0][0] == b30[0][0] and w30b[0][1] == b30[0][1] + 30 and w30b[0][3] == b30[0][3])
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run, 'daycap': daycap, 'basis': basis, 'stage2': stage2}[sys.argv[1]]()
