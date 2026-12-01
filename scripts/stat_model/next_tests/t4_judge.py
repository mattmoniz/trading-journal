"""T4 B (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md section T4 + Amendment 1 M7 / S5; register row 232): v2's score as a judge of the real
Globex setup fires.
Fires: the B0 fire universe of the card's own engine (scripts/fire_sim/unified_account.build: the clean leaderboard filter + the live-like
roster; hr-022), Globex only, DEMOTED setups dropped, 16:00-17:00 ET dropped, LIVE-band dollars (the card's pnl column). Gates downstream of
eligibility (day switch, off-for-day, DLL, busy) do NOT remove a fire here: the question is which fires a judge would pick.
Score: v2's walk-forward s (fold 2026 NQ model) of the LATEST scored event at or before the fire time, at most 15 min earlier, same trade date.
AGREE = sign(s) equals the fire's side.
PRIMARY (Holm key 'primary'): a STRATIFIED difference, within each setup_type x direction: mean AGREE minus mean DISAGREE dollars, strata
weighted by the harmonic mean of their two counts, strata missing an arm dropped; 5-day moving-block bootstrap over session dates; one-sided > 0.
Reported: the raw split, AGREE / DISAGREE shares by strategy_family, dollars per point of initial risk, halves at the hr-061 boundary
(<= 2026-10-10 / >= 2026-10-13), the monthly setup mix. Blind SIM_FORWARD_TEST streams are excluded from every dollar figure (counts only).
v2 scores exist only after the nightly batch: a PASS earns an after-the-fact forward tag; live use would need a live sidecar + parity first.
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/t4_judge.py [--dry]   (--dry: coverage only, reads no dollars)"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

WINDOW_MIN = 15


def load():
    sys.path.insert(0, os.path.join(C.ROOT, 'scripts', 'fire_sim'))
    import unified_account as UA
    f, _ = UA.build('2026-12-01')
    f = f[(f.session == 'GLOBEX') & (f.b0_reason != 'DEMOTED') & f.direction.isin(['LONG', 'SHORT'])].copy()
    t_et = pd.to_datetime(f.fired_at, format='ISO8601')
    f = f[t_et.dt.hour != 16].copy()
    f['t'] = pd.to_datetime(f.fired_at, format='ISO8601').dt.tz_localize('America/New_York').dt.tz_convert('UTC').dt.as_unit('us')
    f['side'] = np.where(f.direction == 'LONG', 1, -1)
    f['sd'] = f.eff_session_date.astype(str)
    blind = json.load(open(os.path.join(C.ROOT, 'scratch', 'onoff_journal', 'unified_account.json'))).get('blindTypes', {})
    f['blind'] = [st in blind and d >= blind[st] for st, d in zip(f.setup_type, f.sd)]
    need = [c for c in ('entry_zone_low', 'entry_zone_high', 'stop_level') if c not in f.columns]
    if need:
        fz = pd.read_parquet(os.path.join(C.ROOT, 'scratch', 'fire_sim', 'fires.parquet'), columns=['id'] + need)
        f = f.merge(fz, on='id', how='left')
    f['risk_pts'] = ((f.entry_zone_low + f.entry_zone_high) / 2 - f.stop_level).abs()
    p = pd.read_parquet(os.path.join(C.SM, 'v2_preds_NQ_describe.parquet'), columns=['trade_date', 'decision_ts', 's', 'fold'])
    p = p[(p.fold.astype(str) == '2026') & (p.decision_ts >= pd.Timestamp('2026-07-01', tz='UTC'))].sort_values('decision_ts')
    p['t_ev'] = p.decision_ts.dt.as_unit('us')
    f = f.sort_values('t')
    m = pd.merge_asof(f, p[['t_ev', 's', 'trade_date']].rename(columns={'trade_date': 'ev_td'}), left_on='t', right_on='t_ev',
                      direction='backward', tolerance=pd.Timedelta(minutes=WINDOW_MIN))
    same = pd.to_datetime(m.ev_td).dt.strftime('%Y-%m-%d') == m.sd
    m.loc[~same.to_numpy(), 's'] = np.nan
    m['scored'] = m.s.notna()
    m['agree'] = np.where(m.scored, (np.sign(m.s) == m.side).astype(float), np.nan)
    m['stratum'] = m.setup_type.astype(str) + '|' + m.direction.astype(str)
    return m


def stratified(v, col='usd', n=C.N_BOOT, seed=C.SEED):
    """Harmonic-weighted within-stratum AGREE - DISAGREE, moving-block bootstrap over session dates."""
    days = np.array(sorted(v.sd.unique())); di = {d: i for i, d in enumerate(days)}
    strata = sorted(v.stratum.unique()); si = {s: i for i, s in enumerate(strata)}
    S = np.zeros((len(strata), 2, len(days))); N = np.zeros_like(S)
    for st, ag, d, x in zip(v.stratum, v.agree.astype(int), v.sd, v[col]):
        S[si[st], ag, di[d]] += x; N[si[st], ag, di[d]] += 1

    def stat(s, c):
        with np.errstate(invalid='ignore', divide='ignore'):
            ma, md = s[:, 1] / c[:, 1], s[:, 0] / c[:, 0]
            w = 2 * c[:, 1] * c[:, 0] / (c[:, 1] + c[:, 0])
        ok = (c[:, 1] > 0) & (c[:, 0] > 0)
        return float(np.sum(w[ok] * (ma[ok] - md[ok])) / np.sum(w[ok])) if ok.any() else np.nan, int(ok.sum())
    obs, n_strata = stat(S.sum(2), N.sum(2))
    idx = C._block_index(len(days), n, C.BLOCK, np.random.default_rng(seed))
    boots = np.array([stat(S[:, :, r].sum(2), N[:, :, r].sum(2))[0] for r in idx])
    return dict(diff=obs, strata_used=n_strata, strata=len(strata), fires=len(v), **C._p_and_bounds(boots, obs))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--dry', action='store_true'); a = ap.parse_args()
    m = load()
    sc = m[m.scored & ~m.blind]
    cov = dict(fires=len(m), scored=int(m.scored.sum()), scored_visible=len(sc), agree=int((sc.agree == 1).sum()), disagree=int((sc.agree == 0).sum()),
               blind=int(m.blind.sum()), sessions=int(m.sd.nunique()),
               strata_with_both=int((sc.groupby('stratum').agree.agg(lambda x: x.nunique()) == 2).sum()))
    print('coverage', json.dumps(cov))
    if a.dry:
        return
    look = C.log_look('T4', 'B (Amendment 1): v2 score as judge of B0-universe Globex fires, stratified by setup_type x direction', '2026-07-09..2026-11-30', tests=1)
    m['usd'] = m.pnl.astype(float)
    m['usd_per_pt'] = m.usd / m.risk_pts.where(m.risk_pts > 0)
    v = m[m.scored & ~m.blind].copy()
    A, D = v[v.agree == 1], v[v.agree == 0]
    res = dict(look=look, coverage=cov, primary=stratified(v),
               per_point_risk=stratified(v.dropna(subset=['usd_per_pt']), 'usd_per_pt'),
               raw=C.diff_ci((A.usd, A.sd, None), (D.usd, D.sd, None)),
               family_share={str(k): dict(agree=int(((v.strategy_family == k) & (v.agree == 1)).sum()), disagree=int(((v.strategy_family == k) & (v.agree == 0)).sum()))
                             for k in v.strategy_family.dropna().unique()},
               halves_hr061={h: stratified(x)['diff'] for h, x in (('to_1010', v[v.sd <= '2026-10-10']), ('from_1013', v[v.sd >= '2026-10-13']))},
               fill_rate={'agree': float(A.filled_LIVE.fillna(False).astype(bool).mean()), 'disagree': float(D.filled_LIVE.fillna(False).astype(bool).mean())},
               filled_only=stratified(v[v.filled_LIVE.fillna(False).astype(bool)]),
               by_month={mo: stratified(g)['diff'] for mo, g in v.groupby(v.sd.str.slice(0, 7)) if g.agree.nunique() == 2},
               monthly_mix={str(k): g.setup_type.value_counts().head(5).to_dict() for k, g in v.groupby(v.sd.str.slice(0, 7))})
    os.makedirs(C.OUT, exist_ok=True)
    out = os.path.join(C.OUT, 't4_judge.json')
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print('wrote', out, 'look', look)


if __name__ == '__main__':
    main()
