#!/usr/bin/env python3
"""Row 508 (docs/COMBINED_BOOK_NB_OOB_PREREG_20261213.md): paired-seat replay of the noise-band trend seat (0.25 ADR20 stop, 2-stop cap)
and the OOB_ORB 2R seat under the shared-account busy rule on NQ, 2016-10-10..2025-05-05 (described only, 0 counted tests).
Stages: selftest (synthetic only) | run (logs look first, parity checks, full replay)."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(REPO, 'scripts', 'statbook'), os.path.join(REPO, 'scripts', 'quant')):
    sys.path.insert(0, _p)

import context_exits as CE  # noqa: E402
import lean_test2 as LT2  # noqa: E402
import noise_band_momentum as NB  # noqa: E402
import noise_band_prop as NP  # noqa: E402
import noise_band_stop as NS  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'combined_book_nb_oob_20261213'; PREREG = 'docs/COMBINED_BOOK_NB_OOB_PREREG_20261213.md'; SCRIPT = 'scripts/edge_plan/combined_book_nb_oob.py'
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'combined_book_nb_oob')
LO_DAY, HI_DAY, MAX_READ = pd.Timestamp('2016-10-10'), pd.Timestamp('2025-05-05'), pd.Timestamp('2025-05-16')
USD_PT, COST, NB_SHARE, NB_CAP, OOB_CAP_USD = 2.0, 2.0, 0.25, 2, 200.0


def pair_day(nb_walk_fn, oob):
    """Per-session shared-account busy rule.
    nb_walk_fn(busy=None, skipped=None) -> list of (side, em, epx, xm, xpx, why).
    oob is None or dict(side, ao, xo). Returns (nb_trades, oob_kept, info)."""
    nb0 = nb_walk_fn(None, None)
    if oob is None:
        return nb0, False, dict(oob_present=False, oob_yielded=False, nb_state_at_ao=None,
                                tie_em_eq_ao=0, tie_xm_eq_ao=0, nb_skipped=0, skipped=[])
    ao, xo, oob_side = int(oob['ao']), int(oob['xo']), int(oob['side'])
    tie_em = int(any(em == ao for _, em, _, _, _, _ in nb0))
    tie_xm = int(any(xm == ao for _, _, _, xm, _, _ in nb0))
    held = [s for s, em, _, xm, _, _ in nb0 if em < ao <= xm]
    nb_state = int(held[0]) if held else 0
    if nb_state == -oob_side:
        return nb0, False, dict(oob_present=True, oob_yielded=True, nb_state_at_ao=nb_state,
                                tie_em_eq_ao=tie_em, tie_xm_eq_ao=tie_xm, nb_skipped=0, skipped=[])
    sk = []
    nb1 = nb_walk_fn(lambda _d, k, side: (side == -oob_side) and (ao <= k <= xo), sk)
    return nb1, True, dict(oob_present=True, oob_yielded=False, nb_state_at_ao=nb_state,
                           tie_em_eq_ao=tie_em, tie_xm_eq_ao=tie_xm, nb_skipped=len(sk), skipped=sk)


def series_stats(x):
    x = np.asarray(x, float)
    eq = np.cumsum(x)
    fall = float((np.maximum.accumulate(np.r_[0.0, eq])[1:] - eq).max())
    t_val = float(QV.hac_mean_test(x)['t']) if x.std() > 0 else 0.0
    return dict(mean=float(x.mean()), t=t_val, sd=float(x.std(ddof=1)), worst=float(x.min()), fall=fall)


def run_race(y):
    z = NP.race(np.asarray(y, float), 63, np.random.default_rng(NP.SEED))
    return [round(z['passed'], 4), round(z['failed'], 4), round(z['undecided'], 4)]


def replay_version(sess_days, sess_idx, g, F, adr, now, oob_by_day, apply_cap):
    rows = []
    for pos, (day, d_idx) in enumerate(zip(sess_days, sess_idx)):
        a_d = float(adr[d_idx])
        oob = oob_by_day.get(day)
        if apply_cap and oob is not None and oob['or_range'] * now / a_d * USD_PT > OOB_CAP_USD:
            oob = None
        nb_fn = lambda busy=None, skipped=None, _d=int(d_idx): NS.walk_stop(
            g, F, _d, NB_SHARE * a_d, NB_CAP, busy=busy, skipped=skipped)
        nb0 = nb_fn(None, None)
        nb1, oob_kept, info = pair_day(nb_fn, oob)
        pts_nb0 = float(sum(s * (xp - ep) for s, _, ep, _, xp, _ in nb0))
        pts_nb1 = float(sum(s * (xp - ep) for s, _, ep, _, xp, _ in nb1))
        pts_oob0 = float(oob['pts']) if oob is not None else 0.0
        pts_oob1 = float(oob['pts']) if oob_kept else 0.0
        both_same_open = bool(oob_kept and any(
            s == oob['side'] and em <= oob['xo'] and xm >= oob['ao'] for s, em, _, xm, _, _ in nb1))
        rows.append(dict(
            day=day, adr=a_d, oob_side=int(oob['side']) if oob is not None else 0,
            oob_ao=int(oob['ao']) if oob is not None else -1, oob_xo=int(oob['xo']) if oob is not None else -1,
            oob_present=info['oob_present'], oob_kept=oob_kept, oob_yielded=info['oob_yielded'],
            nb_state_at_ao=0 if info['nb_state_at_ao'] is None else int(info['nb_state_at_ao']),
            tie_em_eq_ao=info['tie_em_eq_ao'], tie_xm_eq_ao=info['tie_xm_eq_ao'],
            nb_skipped=info['nb_skipped'], both_same_open=both_same_open,
            oob_pts_alone=pts_oob0, oob_pts_rule=pts_oob1, nb_pts_alone=pts_nb0, nb_pts_rule=pts_nb1,
            oob_n_alone=1 if oob is not None else 0, oob_n_rule=1 if oob_kept else 0,
            nb_n_alone=len(nb0), nb_n_rule=len(nb1),
        ))
    df = pd.DataFrame(rows)
    scale = now / df['adr'].to_numpy()

    def usd(pts_col, n_col, today):
        pts = df[pts_col].to_numpy() * (scale if today else 1.0)
        return pts * USD_PT - COST * df[n_col].to_numpy()

    oob_r, oob_t = usd('oob_pts_alone', 'oob_n_alone', False), usd('oob_pts_alone', 'oob_n_alone', True)
    nb_r, nb_t = usd('nb_pts_alone', 'nb_n_alone', False), usd('nb_pts_alone', 'nb_n_alone', True)
    oob_rr, oob_rt = usd('oob_pts_rule', 'oob_n_rule', False), usd('oob_pts_rule', 'oob_n_rule', True)
    nb_rr, nb_rt = usd('nb_pts_rule', 'nb_n_rule', False), usd('nb_pts_rule', 'nb_n_rule', True)

    s_raw = dict(oob_alone=oob_r, nb_alone=nb_r, plain_sum=oob_r + nb_r, busy_book=oob_rr + nb_rr)
    s_tod = dict(oob_alone=oob_t, nb_alone=nb_t, plain_sum=oob_t + nb_t, busy_book=oob_rt + nb_rt)
    s_q = dict(oob_alone=oob_t, nb_alone=nb_t - 0.75 * nb_t.mean(),
               plain_sum=oob_t + (nb_t - 0.75 * nb_t.mean()),
               busy_book=oob_rt + (nb_rt - 0.75 * nb_rt.mean()))

    pres = df['oob_present'].to_numpy()
    lost_mask = df['oob_yielded'].to_numpy()
    sk_mask = df['nb_skipped'].to_numpy() > 0
    out = dict(
        counts=dict(
            sessions=int(len(df)), oob_sessions=int(pres.sum()),
            nb_sessions=int((df['nb_n_alone'] > 0).sum()), both_sessions=int((pres & (df['nb_n_alone'] > 0)).sum()),
            at_oob_arrival=dict(
                nb_flat=int((pres & (df['nb_state_at_ao'] == 0)).sum()),
                nb_same_side=int((pres & (df['nb_state_at_ao'] == df['oob_side'])).sum()),
                nb_opp_yielded=int(lost_mask.sum()), tie_em_eq_ao=int(df['tie_em_eq_ao'].sum()), tie_xm_eq_ao=int(df['tie_xm_eq_ao'].sum()),
            ),
            oob_lost_usd_today_total=float(oob_t[lost_mask].sum()),
            oob_lost_usd_today_mean=float(oob_t[lost_mask].mean()) if lost_mask.any() else 0.0,
            nb_legs_yielded=int(df['nb_skipped'].sum()), nb_yield_sessions=int(sk_mask.sum()),
            nb_yield_sess_usd_today_alone=float(nb_t[sk_mask].sum()), nb_yield_sess_usd_today_rule=float(nb_rt[sk_mask].sum()),
        ),
        corr_today=float(np.corrcoef(oob_t, nb_t)[0, 1]), corr_as_traded=float(np.corrcoef(oob_r, nb_r)[0, 1]),
        share_both_same_open=float(df['both_same_open'].mean()),
        as_traded={k: series_stats(v) for k, v in s_raw.items()},
        today={k: dict(**series_stats(v), race_measured=run_race(v), race_no_edge=run_race(v - v.mean())) for k, v in s_tod.items()},
        today_nb_quarter={k: dict(mean=float(v.mean()), race=run_race(v)) for k, v in s_q.items()},
    )
    return out, df


def print_summary(tag, r):
    c = r['counts']; a = c['at_oob_arrival']
    print(f"\n=== {tag} ===")
    print(f"1) sessions {c['sessions']} | OOB {c['oob_sessions']} | NB {c['nb_sessions']} | both {c['both_sessions']}")
    print(f"2) at OOB arrival: flat {a['nb_flat']} | same {a['nb_same_side']} | opp(yielded) {a['nb_opp_yielded']} | "
          f"ties em==ao {a['tie_em_eq_ao']}, xm==ao {a['tie_xm_eq_ao']} | OOB lost today ${c['oob_lost_usd_today_total']:+.0f} (${c['oob_lost_usd_today_mean']:+.1f}/tr)")
    print(f"3) NB legs yielded {c['nb_legs_yielded']} on {c['nb_yield_sessions']} sessions | NB today$ on those: alone ${c['nb_yield_sess_usd_today_alone']:+.0f} -> rule ${c['nb_yield_sess_usd_today_rule']:+.0f}")
    print(f"4) corr(today) {r['corr_today']:+.3f} | share both open same side {r['share_both_same_open']:.3%}")
    for k in ('oob_alone', 'nb_alone', 'plain_sum', 'busy_book'):
        ar, td, q = r['as_traded'][k], r['today'][k], r['today_nb_quarter'][k]
        print(f"   {k:10s} raw ${ar['mean']:+6.2f} (t {ar['t']:+.2f}, sd {ar['sd']:.0f}, min {ar['worst']:+.0f}, fall {ar['fall']:.0f}) | "
              f"today ${td['mean']:+6.2f} (t {td['t']:+.2f}, sd {td['sd']:.0f}, min {td['worst']:+.0f}, fall {td['fall']:.0f}) | "
              f"race {td['race_measured'][0]:.1%}/{td['race_measured'][1]:.1%} | no-edge {td['race_no_edge'][0]:.1%}/{td['race_no_edge'][1]:.1%} | "
              f"qNB ${q['mean']:+6.2f} race {q['race'][0]:.1%}/{q['race'][1]:.1%}")


def run():
    os.makedirs(OUT, exist_ok=True)
    mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        lk = dict(
            family=FAMILY, dataWindow='2016-10-10..2025-05-05 NQ; nothing later', kind='EXPLORE', tests=0,
            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
            label='Row 508: paired-seat replay of noise-band trend (0.25 ADR20 stop, 2-stop cap) and OOB_ORB 2R under the house busy rule, 2016-10-10..2025-05-05 NQ (0 counted tests)'
        )
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged: ' + r.stderr[-300:]
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))

    g = NB.load('NQ'); F = NB.features(g); adr = NB.adr20(g, F)
    nb_idx = np.flatnonzero(F['ok'] & np.isfinite(adr)); nb_days = pd.DatetimeIndex(g['days'][nb_idx])
    Q_all, _, _ = LT2.oob_all(); oob_dates = pd.DatetimeIndex(pd.to_datetime(Q_all['trade_date']).unique())
    assert nb_days.max() <= MAX_READ and oob_dates.max() <= MAX_READ, 'date past 2025-05-16'
    sess_days = nb_days.intersection(oob_dates); sess_days = sess_days[(sess_days >= LO_DAY) & (sess_days <= HI_DAY)].sort_values()
    assert len(sess_days) > 0 and sess_days.max() <= MAX_READ
    day_to_d = {pd.Timestamp(x): i for i, x in enumerate(g['days'])}; sess_idx = np.array([day_to_d[d] for d in sess_days], dtype=int); sess_set = set(sess_days)

    # Parity (a): NB walked with hook off equals saved trades_NQ_s025_cap2.parquet
    T_nb = NS.trades(g, F, sess_idx, NB_SHARE, adr, NB_CAP)
    S = pd.read_parquet(os.path.join(NS.OUT, 'trades_NQ_s025_cap2.parquet'))
    S = S[pd.to_datetime(S.day).isin(sess_set)].reset_index(drop=True)
    nb_ok = (len(T_nb) == len(S)
             and (pd.to_datetime(T_nb.day).to_numpy() == pd.to_datetime(S.day).to_numpy()).all()
             and (T_nb.side.to_numpy() == S.side.to_numpy()).all()
             and np.allclose(T_nb.entry, S.entry) and np.allclose(T_nb.exit, S.exit)
             and (T_nb.entry_min.to_numpy() == S.entry_min.to_numpy()).all())
    assert nb_ok, 'refused: NB walk does not match trades_NQ_s025_cap2.parquet'

    # Parity (b): OOB context_exits.walk equals oob_all() pts on every trade
    X = CE.Ctx()
    ce_rows, _ = CE.trades(X)
    or_map = {pd.Timestamp(r.trade_date): float(r.or_range) for r in Q_all[Q_all.state == 'OK'].itertuples()}
    oob_by_day = {}
    for t in ce_rows:
        if t['setup'] != 'OOB' or t['day'] not in sess_set:
            continue
        g_pts, xo, _ = CE.walk(t, X.arrays(t['i']))
        assert np.isfinite(g_pts) and abs(g_pts - t['book']) < 1e-6, f"OOB parity fail on {t['day'].date()}"
        oob_by_day[t['day']] = dict(side=int(t['side']), ao=int(t['a']), xo=int(xo),
                                    pts=float(g_pts), or_range=or_map[t['day']])

    now, last_dt, _, _ = NS.rth_adr_next()
    res_all, df_all = replay_version(sess_days, sess_idx, g, F, adr, now, oob_by_day, False)
    res_cap, df_cap = replay_version(sess_days, sess_idx, g, F, adr, now, oob_by_day, True)
    for col in ('oob_present', 'oob_kept', 'oob_yielded', 'nb_skipped', 'oob_pts_alone', 'oob_pts_rule', 'nb_pts_rule'):
        df_all[f'cap_{col}'] = df_cap[col]
    df_all.to_parquet(os.path.join(OUT, 'sessions.parquet'), index=False)

    out = dict(look=int(open(mk).read().strip()), rth_adr20_next=now, adr_as_of=str(last_dt.date()),
               parity=dict(nb_trades=int(len(T_nb)), oob_trades=int(len(oob_by_day)), oob_ok_rows_in_sessions=int(sum(d in sess_set for d in or_map)),
                           note='points x 2 dollars minus 2 dollars a round trip on both seats; no slippage on either'),
               all_oob=res_all, capped_oob=res_cap)
    json.dump(out, open(rp, 'w'), indent=1, default=str)
    print_summary('ALL OOB TRADES', res_all)
    print_summary('TODAY RANGE CAP (<= $200 1R)', res_cap)


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    rng = np.random.default_rng(4); nd = 40; days = pd.bdate_range('2020-01-02', periods=nd)
    A = {k: np.full((nd, NB.NB), np.nan) for k in ('open', 'high', 'low', 'close', 'volume')}; px = 10000.0
    for d in range(nd):
        path = px + np.cumsum(rng.normal(0, 2.0, NB.NB))
        if d == 30: path = px + np.linspace(0, 300, NB.NB)
        if d == 33: path = px + np.r_[np.linspace(0, 200, 60), np.linspace(200, -300, 30), np.linspace(-300, -400, 300)]
        for k, v in zip(('open', 'high', 'low', 'close', 'volume'), NB.synth_day(path)): A[k][d] = v
        px = path[-1]
    g = dict(days=days, contract=np.array(['X'] * nd), nbars=np.full(nd, NB.NB), **A); F = NB.features(g)

    fn30 = lambda busy=None, skipped=None: NS.walk_stop(g, F, 30, 30.0, 2, busy=busy, skipped=skipped)
    base30 = fn30()
    em30, s30 = base30[0][1], base30[0][0]
    chk('synth day 30 enters once and holds to close', len(base30) == 1 and s30 == 1 and base30[0][3] == NB.NB)

    t1, k1, i1 = pair_day(fn30, None)
    chk('OOB absent -> NB unchanged, oob_kept False', t1 == base30 and not k1 and not i1['oob_present'])

    t2, k2, _ = pair_day(fn30, dict(side=s30, ao=em30 + 15, xo=300))
    chk('OOB same side -> both kept, NB unchanged', k2 and t2 == base30)

    t3, k3, i3 = pair_day(fn30, dict(side=-s30, ao=em30 + 15, xo=300))
    chk('OOB arrives while NB holds opposite -> OOB dropped, NB unchanged', not k3 and i3['oob_yielded'] and t3 == base30)

    t4, k4, i4 = pair_day(fn30, dict(side=-s30, ao=em30 - 5, xo=em30 + 10))
    chk('OOB first, NB wants opp while OOB open -> skipped, enters after xo',
        k4 and i4['nb_skipped'] == 1 and len(t4) == 1 and t4[0][1] > em30 + 10 and t4[0][1] == em30 + 30)

    t5, k5, i5 = pair_day(fn30, dict(side=-s30, ao=em30, xo=em30 + 10))
    chk('tie em == ao -> OOB first, NB leg at ao skipped', k5 and i5['tie_em_eq_ao'] == 1 and i5['nb_skipped'] == 1 and t5[0][1] > em30)

    fn33 = lambda busy=None, skipped=None: NS.walk_stop(g, F, 33, np.inf, 2, busy=busy, skipped=skipped)
    base33 = fn33(); xm33 = base33[0][3]; s33 = base33[0][0]
    t6, k6, i6 = pair_day(fn33, dict(side=-s33, ao=xm33, xo=300))
    chk('tie xm == ao -> OOB yields, NB unchanged', not k6 and i6['tie_xm_eq_ao'] == 1 and i6['oob_yielded'] and t6 == base33)

    print(f'{sum(ok)}/{len(ok)}')
    sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
